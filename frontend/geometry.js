// Mirror app/geometry.py. Brush samples are always stored in uncropped source coordinates.
const bound=(x,a,b)=>Math.max(a,Math.min(b,x))
const reflect=v=>1-Math.abs((((v%2)+2)%2)-1)
// Match Python's round-to-even at half pixels, including odd dimensions.
const nearest=n=>n%1===.5?Math.round(n/2)*2:Math.round(n)
export function outputSize(item){
  const {width,height,params:p}=item
  const turn=(p.rotate||0)%2
  let w=turn?height:width,h=turn?width:height
  if(p.ratio&&p.ratio!=="original"){
    const [a,b]=p.ratio.split(":").map(x=>Math.max(1,Number(x)))
    const cw=Math.min(w,nearest(h*a/b)),ch=Math.min(h,nearest(w*b/a))
    w=cw;h=ch
  }
  const zoom=Math.max(1,(p.cropZoom??100)/100)
  w=Math.max(1,nearest(w/zoom));h=Math.max(1,nearest(h/zoom))
  const extra=k=>nearest(Math.min(w,h)*(p[k]||0)/100)
  const ow=w+extra("extendLeft")+extra("extendRight"),oh=h+extra("extendTop")+extra("extendBottom")
  return {width:ow,height:oh,family:ow===oh?"square":ow>oh?"landscape":"portrait"}
}
export function correctedPoint(x,y,w,h,p) {
  const zoom=Math.max(.1,(p.scale??100)/100)
  const aspect=Math.exp((p.aspect||0)*.0035)
  const angle=(p.tilt||0)*Math.PI/1800,c=Math.cos(angle),s=Math.sin(angle)
  const xx=(x-.5-(p.moveX||0)*.0025)/(zoom*aspect)
  const yy=(y-.5-(p.moveY||0)*.0025)*aspect/zoom
  let u=xx*c+yy*s*(h/w),v=yy*c-xx*s*(w/h)
  const den=bound(1+.005*((p.horizontal||0)*u+(p.vertical||0)*v),.35,1.75)
  u/=den;v/=den
  if(p.lens){
    const distance=(u*u*w*w+v*v*h*h)*4/(w*w+h*h)
    const factor=1+p.lens*.0021*distance/(.4+.6*distance)
    u*=factor;v*=factor
  }
  return [reflect(u+.5),reflect(v+.5)]
}

const grids=new WeakMap()
export function beforeBody(x,y,warp){
  if(!warp)return [x,y]
  let field=grids.get(warp)
  if(!field){
    const bytes=Uint8Array.from(atob(warp.offset),c=>c.charCodeAt(0))
    field=new Int16Array(bytes.buffer)
    grids.set(warp,field)
  }
  const {w,h}=warp,gx=bound(x*w-.5,0,w-1),gy=bound(y*h-.5,0,h-1)
  const a=Math.floor(gx),b=Math.floor(gy),u=gx-a,v=gy-b
  const i=2*(a+b*w),j=a<w-1?2:0,k=b<h-1?2*w:0
  function delta(d){
    return ((field[i+d]*(1-u)+field[i+d+j]*u)*(1-v)+(field[i+d+k]*(1-u)+field[i+d+k+j]*u)*v)/65536
  }
  return [reflect(x+delta(0)),reflect(y+delta(1))]
}

export function originalPosition(u,v,item,output) {
  const p=item.params,w=item.width,h=item.height
  const rotation=p.rotate||0
  const rw=rotation%2?h:w,rh=rotation%2?w:h
  const cw=output.cw||output.width||rw,ch=output.ch||output.height||rh
  if(p.extendTop||p.extendLeft||p.extendBottom||p.extendRight){
    const short=Math.min(cw,ch)
    u=bound((u*output.width-Math.round(short*(p.extendLeft||0)/100))/cw,0,1)
    v=bound((v*output.height-Math.round(short*(p.extendTop||0)/100))/ch,0,1)
  }
  const x=Math.round((rw-cw)*(p.cropX??50)/100)+u*cw-rw/2
  const y=Math.round((rh-ch)*(p.cropY??50)/100)+v*ch-rh/2
  const a=-(p.angle||0)*Math.PI/180
  let xx=(x*Math.cos(a)-y*Math.sin(a))/rw+.5,yy=(x*Math.sin(a)+y*Math.cos(a))/rh+.5
  if(p.mirror)xx=1-xx
  if(p.flipY)yy=1-yy
  const [ox,oy]=[[xx,yy],[yy,1-xx],[1-xx,1-yy],[1-yy,xx]][rotation]
  return beforeBody(...correctedPoint(reflect(ox),reflect(oy),w,h,p),output.warp)
}
