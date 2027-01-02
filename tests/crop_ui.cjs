const assert=require("node:assert/strict")
const esbuild=require("esbuild")
const path=require("node:path")
const fs=require("node:fs")
const {spawnSync}=require("node:child_process")
const root=path.resolve(__dirname,"..")
const build=esbuild.buildSync({stdin:{contents:'export * from "./frontend/cropGeometry"; export {outputSize} from "./frontend/geometry"',resolveDir:root},bundle:true,write:false,platform:"node",format:"cjs"})
const lib={exports:{}}
new Function("module","exports",build.outputFiles[0].text)(lib,lib.exports)
const {cropRect,cropGesture,dragCrop,cropParamsFromRect,turnCrop,cropOverlay,outputSize}=lib.exports
const p={ratio:"1:1",cropZoom:100,cropX:50,cropY:50}
assert.deepEqual(cropRect(p,1600,1000),{x:300,y:0,w:1000,h:1000,bw:1600,bh:1000})
assert.deepEqual(cropParamsFromRect({x:450,y:0,w:1000,h:1000},p,1600,1000),{cropX:75,cropY:50,cropZoom:100})
const zoomed=cropParamsFromRect({x:500,y:250,w:600,h:600},p,1600,1000)
assert.equal(Math.round(zoomed.cropZoom),167)
assert.deepEqual(cropRect({...p,...zoomed},1600,1000),{x:500,y:250,w:600,h:600,bw:1600,bh:1000})
assert.equal(cropOverlay(cropRect({...p,cropZoom:200},1600,1000)).width,"31.25%")
const check=[]
const cases=[[1536,1024],[1024,1536],[891,1389],[5441,3449],[8000,4500],[129,129]]
for(const [width,height] of cases)for(const rotate of [0,1,2,3]){
  for(const ratio of ["original","4:5","1:1","16:9","9:16","7:3"]){
    for(const cropFree of [false,true]){
      const param={rotate,ratio,cropFree}
      const start=cropRect(param,width,height)
      const scale=630/Math.max(width,height)
      for(const handle of ["t","r","b","l","tl","tr","bl","br"]){
        const g=cropGesture(param,width,height,handle,start.bw*scale,start.bh*scale)
        const dx=handle.includes("l")?30:handle.includes("r")?-30:8
        const dy=handle.includes("t")?28:handle.includes("b")?-28:-7
        const after={...param,...dragCrop(g,dx,dy)}
        const r=cropRect(after,width,height)
        assert.equal(dragCrop(g,0,0),null)
        if(handle.includes("t"))assert.equal(r.y+r.h,start.y+start.h)
        if(handle.includes("b"))assert.equal(r.y,start.y)
        if(handle.includes("l"))assert.equal(r.x+r.w,start.x+start.w)
        if(handle.includes("r"))assert.equal(r.x,start.x)
        if("tb".includes(handle)){
          assert(r.h<start.h)
          if(cropFree)assert.equal(r.w,start.w)
          else assert(Math.abs((2*r.x+r.w)-(2*start.x+start.w))<=1)
        }
        if("lr".includes(handle)){
          assert(r.w<start.w)
          if(cropFree)assert.equal(r.h,start.h)
          else assert(Math.abs((2*r.y+r.h)-(2*start.y+start.h))<=1)
        }
        if(!cropFree)assert(Math.abs(r.w*start.h-r.h*start.w)<=Math.max(start.w,start.h))
        const extreme=cropRect({...param,...dragCrop(g,dx*1e4,dy*1e4)},width,height)
        assert(extreme.w>0&&extreme.h>0&&extreme.x>=0&&extreme.y>=0)
        assert(extreme.x+extreme.w<=start.bw&&extreme.y+extreme.h<=start.bh)
        const turned={...after,...turnCrop(after,1)}
        const rr=cropRect(turned,width,height)
        assert.equal(rr.w,r.h);assert.equal(rr.h,r.w)
        assert(Math.abs(rr.x-(r.bh-r.y-r.h))<=1);assert(Math.abs(rr.y-r.x)<=1)
        const out=outputSize({width,height,params:after})
        assert.equal(out.width,r.w);assert.equal(out.height,r.h)
        check.push([width,height,after,[r.x,r.y,r.w,r.h]])
      }
    }
  }
}
// One-pixel motion on a high-resolution photo must not be rounded to 1%.
const g=cropGesture({},8000,6000,"t",8000,6000)
assert.equal(cropRect(dragCrop(g,0,1),8000,6000).y,1)
const moved=cropGesture({ratio:"1:1",cropZoom:300},8000,6000,null,8000,6000)
assert.equal(cropRect({...moved.params,...dragCrop(moved,1,0)},8000,6000).x,moved.start.x+1)
const py=process.env.SNOW_PYTHON||path.join(root,"runtime","python.exe")
if(fs.existsSync(py)){
  const result=spawnSync(py,["-B","-c",[
    "import sys,json","sys.path.insert(0,'app')","import geometry",
    "for w,h,params,expected in json.load(sys.stdin):",
    "    actual=list(geometry.crop_rect(w,h,params))",
    "    assert actual==expected,(w,h,params,actual,expected)"
  ].join("\n")],{cwd:root,input:JSON.stringify(check),encoding:"utf8",windowsHide:true})
  assert.equal(result.status,0,result.stderr)
  console.log("PASS",check.length,"crop rectangles exactly match Python")
}
console.log("PASS all edges and corners, anchors, ratios, bounds, odd sizes, quarter turns and pixel precision")
