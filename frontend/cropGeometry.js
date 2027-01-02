const bound=(n,a,b)=>Math.max(a,Math.min(n,b))
// app/geometry.py uses Python round, including ties to the even pixel.
export const nearest=n=>n%1===.5?Math.round(n/2)*2:Math.round(n)
const size=(total,zoom)=>Math.max(1,nearest(total/zoom))
const pct=(x,room)=>room<=0?50:bound(100*x/room,0,100)

function fullFrame(params,width,height){
  let bw=width,bh=height
  if((params.rotate||0)%2)[bw,bh]=[bh,bw]
  let w=bw,h=bh
  if(params.ratio&&params.ratio!=="original"){
    const [a,b]=params.ratio.split(":").map(v=>Math.max(1,Number(v)||1))
    w=Math.min(bw,nearest(bh*a/b));h=Math.min(bh,nearest(bw*b/a))
  }
  return {w:Math.max(1,w),h:Math.max(1,h),bw,bh}
}

export function cropRect(params={},width=1,height=1){
  const full=fullFrame(params,width,height),{bw,bh}=full
  const zoom=Math.max(1,(params.cropZoom??100)/100)
  const w=size(full.w,zoom),h=size(full.h,zoom)
  return {x:nearest((bw-w)*(params.cropX??50)/100),y:nearest((bh-h)*(params.cropY??50)/100),w,h,bw,bh}
}

function position(x,y,w,h,bw,bh){
  return {cropX:pct(nearest(x),bw-w),cropY:pct(nearest(y),bh-h)}
}

// Free crops are stored as an exact integer ratio and a scale. This is also
// understood by older renderers and by the existing export / sync pipeline.
export function cropParamsFromRect(rect,params={},width=1,height=1){
  const full=fullFrame(params,width,height),{bw,bh}=full
  const w=bound(nearest(rect.w),1,bw),h=bound(nearest(rect.h),1,bh)
  const ratio=w===bw&&h===bh?"original":w+":"+h
  const zoom=params.cropFree?Math.min(bw/w,bh/h):Math.max(1,Math.min(full.w/w,full.h/h))
  const actual=params.cropFree?{w,h}:{w:size(full.w,zoom),h:size(full.h,zoom)}
  return {...position(rect.x,rect.y,actual.w,actual.h,bw,bh),cropZoom:zoom*100,...(params.cropFree?{ratio}:{})}
}

export function cropGesture(params,width,height,handle,displayWidth,displayHeight){
  const start=cropRect(params,width,height),full=fullFrame(params,width,height)
  return {params,width,height,handle,start,full,sx:start.bw/displayWidth,sy:start.bh/displayHeight}
}

// Deltas are always relative to pointerdown. Never integrate deltas from a
// rounded rectangle, or a long drag and a return to the start will drift.
export function dragCrop(gesture,mx,my){
  const {start:s,full,params,width,height,handle,sx,sy}=gesture
  const {x,y,w,h,bw,bh}=s
  const dx=mx*sx,dy=my*sy
  if(!handle){
    const nx=bound(nearest(x+dx),0,bw-w),ny=bound(nearest(y+dy),0,bh-h)
    return nx===x&&ny===y?null:position(nx,ny,w,h,bw,bh)
  }
  const left=handle.includes("l"),right=handle.includes("r")
  const top=handle.includes("t"),bottom=handle.includes("b")
  const dw=left?-dx:right?dx:0,dh=top?-dy:bottom?dy:0
  const maxW=left?x+w:right?bw-x:bw
  const maxH=top?y+h:bottom?bh-y:bh
  let nw=w,nh=h,cropZoom
  if(params.cropFree){
    nw=bound(nearest(w+dw),Math.min(w,Math.ceil(32*sx)),maxW)
    nh=bound(nearest(h+dh),Math.min(h,Math.ceil(32*sy)),maxH)
  }else{
    // An edge is driven by its own axis. At a corner either axis can
    // drive the change, including a purely horizontal or vertical drag.
    const fx=dw/full.w,fy=dh/full.h
    const delta=Math.abs(fx)>Math.abs(fy)?fx:fy
    const scale=100/Math.max(100,params.cropZoom??100)
    const min=Math.min(scale,Math.max(32*sx/full.w,32*sy/full.h))
    const max=Math.min(1,maxW/full.w,maxH/full.h)
    const next=bound(scale+delta,min,Math.max(scale,max))
    cropZoom=100/next
    nw=size(full.w,cropZoom/100);nh=size(full.h,cropZoom/100)
  }
  if(nw===w&&nh===h)return null
  // Lock the opposite edge or opposite corner. Keep the perpendicular
  // midpoint still, only shifting it when an image boundary is reached.
  const nx=left?x+w-nw:right?x:x+(w-nw)/2
  const ny=top?y+h-nh:bottom?y:y+(h-nh)/2
  if(params.cropFree)return cropParamsFromRect({x:nx,y:ny,w:nw,h:nh},params,width,height)
  return {...position(nx,ny,nw,nh,bw,bh),cropZoom}
}

// Transform the selection with the photo, including an off-centre selection.
export function turnCrop(p,direction){
  const clockwise=direction>0
  const {rotate=0,ratio="original",cropX=50,cropY=50}=p
  return {rotate:(rotate+direction+4)%4,ratio:ratio==="original"?ratio:ratio.split(":").reverse().join(":"),
    cropX:clockwise?100-cropY:cropY,cropY:clockwise?cropX:100-cropX,
    mirror:!!p.flipY,flipY:!!p.mirror}
}

export function cropOverlay({x,y,w,h,bw,bh}){
  return {left:(100*x/bw)+"%",top:(100*y/bh)+"%",width:(100*w/bw)+"%",height:(100*h/bh)+"%"}
}
