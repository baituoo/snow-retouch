import {originalPosition} from "./geometry"

// Reproject the *displayed proof*, including its current retouch and grade.
// Positions follow the same top-left, pixel-centred convention as OpenCV.
const vertex=`#version 300 es
layout(location=0) in vec4 point;
out vec2 uv;
out vec2 source;
void main(){
  uv=point.xy;
  source=point.zw;
  gl_Position=vec4(2.*uv.x-1.,1.-2.*uv.y,0.,1.);
}`
const fragment=`#version 300 es
precision highp float;
precision highp sampler2D;
in vec2 uv;
in vec2 source;
out vec4 color;
uniform sampler2D photo;
uniform sampler2D reference;
uniform sampler2D motion;
uniform vec4 rect;
uniform vec2 span;
uniform vec2 limits;
uniform vec3 viewport;
uniform float strength;
uniform bool hasReference;
// Match portrait.limit_shape before applying paint protection.
vec2 limitShape(vec2 value){
  vec2 pixels=value*span;
  vec2 excess=max(abs(pixels)-limits.x,vec2(0.));
  if(all(equal(excess,vec2(0.))))return value;
  return (pixels-sign(pixels)*(excess-limits.y*tanh(excess/limits.y)))/span;
}
void main(){
  vec2 q=(source-rect.xy)/rect.zw;
  mat2 local=mat2(dFdx(q),-dFdy(q));
  if(any(lessThan(q,vec2(0.)))||any(greaterThan(q,vec2(1.)))||abs(determinant(local))<1e-10)discard;
  vec3 stepMap=texture(motion,q).rgb;
  vec4 pose=texture(reference,q);
  vec2 next=limitShape(pose.zw+stepMap.xy*strength)*stepMap.z;
  // Solve previous(p)=next(q). Subtracting two offsets at q alone drifts
  // when reversing a strong edit. Never resample the previous drag frame.
  vec2 move=next-pose.xy;
  if(dot(move,move)<1e-12)discard;
  if(hasReference){
    for(int i=0;i<5;i++)move=next-texture(reference,q+move).xy;
  }
  vec2 delta=inverse(local)*move;
  if(dot(delta,delta)<0.0001)discard;
  vec2 xy=uv+delta/viewport.xy;
  color=vec4(textureLod(photo,xy,viewport.z).rgb,1.);
}`

function programFor(gl){
  const program=gl.createProgram()
  for(const [type,code] of [[gl.VERTEX_SHADER,vertex],[gl.FRAGMENT_SHADER,fragment]]){
    const shader=gl.createShader(type)
    gl.shaderSource(shader,code)
    gl.compileShader(shader)
    gl.attachShader(program,shader)
    gl.deleteShader(shader)
  }
  gl.linkProgram(program)
  if(!gl.getProgramParameter(program,gl.LINK_STATUS)){
    const reason=gl.getProgramInfoLog(program)
    gl.deleteProgram(program)
    throw Error(reason||"WebGL2")
  }
  return program
}

// On an ordinary (including cropped, mirrored or quarter-turned) image the
// screen-to-face transform is affine. Subdivide only nonlinear corrections.
function geometry(item,photo){
  const p=item.params
  const n=photo.warp||p.angle||p.tilt||p.horizontal||p.vertical||p.lens||p.moveX||p.moveY||
    p.aspect||(p.scale??100)!==100||p.extendLeft||p.extendRight||p.extendTop||p.extendBottom?64:1
  const mesh=new Float32Array(n*n*24)
  let i=0
  const points=[]
  for(let y=0;y<=n;y++)for(let x=0;x<=n;x++){
    points.push([x/n,y/n,...originalPosition(x/n,y/n,item,photo)])
  }
  for(let y=0;y<n;y++)for(let x=0;x<n;x++){
    const a=y*(n+1)+x,b=a+n+1
    for(const id of [a,a+1,b,b,a+1,b+1]){
      mesh.set(points[id],i)
      i+=4
    }
  }
  return mesh
}

function halfFloats(encoded){
  if(!encoded)return new Uint16Array(4)
  const text=atob(encoded),bytes=new Uint8Array(text.length)
  for(let i=0;i<text.length;i++)bytes[i]=text.charCodeAt(i)
  return new Uint16Array(bytes.buffer)
}

export function createShapeRenderer(canvas){
  const gl=canvas.getContext("webgl2",{alpha:true,depth:false,stencil:false,antialias:false,
    powerPreference:"default",preserveDrawingBuffer:false})
  if(!gl)return null
  const program=programFor(gl)
  gl.useProgram(program)
  const loc=name=>gl.getUniformLocation(program,name)
  const uniforms=Object.fromEntries(["rect","span","limits","strength","hasReference","viewport"].map(k=>[k,loc(k)]))
  for(const [i,k] of ["photo","reference","motion"].entries())gl.uniform1i(loc(k),i)
  const vertices=gl.createBuffer()
  gl.bindBuffer(gl.ARRAY_BUFFER,vertices)
  gl.enableVertexAttribArray(0)
  gl.vertexAttribPointer(0,4,gl.FLOAT,false,0,0)
  gl.pixelStorei(gl.UNPACK_ALIGNMENT,1)
  const bind=(slot,tex)=>{
    gl.activeTexture(gl.TEXTURE0+slot)
    gl.bindTexture(gl.TEXTURE_2D,tex)
  }
  const texture=slot=>{
    const tex=gl.createTexture()
    bind(slot,tex)
    for(const p of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(gl.TEXTURE_2D,p,gl.CLAMP_TO_EDGE)
    for(const p of [gl.TEXTURE_MIN_FILTER,gl.TEXTURE_MAG_FILTER])gl.texParameteri(gl.TEXTURE_2D,p,gl.LINEAR)
    return tex
  }
  const source=texture(0)
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR)
  let count=0,faces=[],lastProof=null
  function release(){
    for(const f of faces){
      gl.deleteTexture(f.ref)
      gl.deleteTexture(f.stepMap)
    }
    faces=[]
  }
  function load(img,item,photo,fields){
    release()
    if(!img.complete||!img.naturalWidth||gl.isContextLost())return false
    // A high-DPI fit view can be much smaller than a 2048 px proof. Match
    // the physical display size and filter before warping to avoid shimmer.
    const box=img.getBoundingClientRect(),dpr=window.devicePixelRatio||1
    const w=Math.max(1,Math.min(img.naturalWidth,Math.round(box.width*dpr)))
    const h=Math.max(1,Math.min(img.naturalHeight,Math.round(box.height*dpr)))
    if(canvas.width!==w)canvas.width=w
    if(canvas.height!==h)canvas.height=h
    gl.viewport(0,0,w,h)
    gl.uniform3f(uniforms.viewport,w,h,Math.log2(img.naturalWidth/w))
    if(lastProof!==photo.after){
      bind(0,source)
      gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,img)
      gl.generateMipmap(gl.TEXTURE_2D)
      lastProof=photo.after
    }
    const mesh=geometry(item,photo)
    count=mesh.length/4
    gl.bufferData(gl.ARRAY_BUFFER,mesh,gl.STATIC_DRAW)
    for(const {w,h,rect,width,span,reference,step} of fields){
      const ref=texture(1)
      gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA16F,reference?w:1,reference?h:1,0,gl.RGBA,gl.HALF_FLOAT,halfFloats(reference))
      const stepMap=texture(2)
      gl.texImage2D(gl.TEXTURE_2D,0,gl.RGB16F,w,h,0,gl.RGB,gl.HALF_FLOAT,halfFloats(step))
      faces.push({ref,stepMap,rect,width,span,hasReference:!!reference})
    }
    return faces.length>0&&gl.getError()===gl.NO_ERROR
  }
  function draw(strength){
    if(gl.isContextLost()||!faces.length)return false
    gl.clear(gl.COLOR_BUFFER_BIT)
    gl.uniform1f(uniforms.strength,strength)
    for(const f of faces){
      bind(1,f.ref)
      bind(2,f.stepMap)
      gl.uniform1i(uniforms.hasReference,f.hasReference)
      gl.uniform4fv(uniforms.rect,f.rect)
      gl.uniform2fv(uniforms.span,f.span)
      gl.uniform2f(uniforms.limits,Math.max(.7,f.width*.109),Math.max(.5,f.width*.072))
      gl.drawArrays(gl.TRIANGLES,0,count)
    }
    return true
  }
  function dispose(){
    release()
    lastProof=null
    gl.deleteTexture(source)
    gl.deleteBuffer(vertices)
    gl.deleteProgram(program)
    gl.getExtension("WEBGL_lose_context")?.loseContext()
  }
  return {load,draw,dispose}
}
