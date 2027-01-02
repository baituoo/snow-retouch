import React from "react"
import {cropOverlay} from "./cropGeometry"
import {useCropRect} from "./useCrop"

export function CropSize({crop}){
  const {w,h}=useCropRect(crop)
  return <span>{w} × {h}</span>
}

export function CropFrame({crop}){
  const rect=useCropRect(crop)
  const {enabled,divisions,cross}=crop.grid
  const lines=enabled?Array.from({length:divisions-1},(_,i)=>(i+1)*100/divisions+"%"):[]
  return <div className="crop-grid" style={cropOverlay(rect)}>
    {lines.map(pos=><React.Fragment key={pos}>
      <span className="crop-v" style={{left:pos}}/><span className="crop-h" style={{top:pos}}/>
    </React.Fragment>)}
    {cross&&<><span className="crop-v center"/><span className="crop-h center"/></>}
    {["tl","tr","bl","br","t","r","b","l"].map(handle=>
      <i key={handle} data-handle={handle} className={handle}/>)}
  </div>
}

export function CropPhoto({src,params:p,width,height}){
  const turn=p.rotate||0,angle=p.angle||0
  const w=turn%2?height:width,h=turn%2?width:height
  const image={width:w,height:h,left:(width-w)/2,top:(height-h)/2,
    transform:"scale("+(p.mirror?-1:1)+","+(p.flipY?-1:1)+") rotate("+turn*90+"deg)"}
  // The engine rotates around the image centre and reflects out-of-frame
  // pixels. Tile the already decoded preview for a local, continuous scrub.
  const tiles=[[0,0]]
  if(angle){
    const sin=Math.abs(Math.sin(angle*Math.PI/180))
    const nx=Math.min(8,Math.ceil(sin*height/(2*width)))
    const ny=Math.min(8,Math.ceil(sin*width/(2*height)))
    for(let x=-nx;x<=nx;x++)for(let y=-ny;y<=ny;y++)if(x||y)tiles.push([x,y])
  }
  return <div className="crop-photo"><div style={{transform:"rotate("+angle+"deg)"}}>
    {tiles.map(([x,y])=><div key={x+","+y} style={{
      transform:"translate("+x*100+"%,"+y*100+"%) scale("+(x%2?-1:1)+","+(y%2?-1:1)+")"
    }}><img src={src} draggable={false} alt={x||y?"":"效果预览"} style={image}/></div>)}
  </div></div>
}
