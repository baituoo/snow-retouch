import React,{useState,useRef,useEffect} from "react"
import {ArrowClockwise,LockSimple,Warning} from "@phosphor-icons/react"
import {call} from "./bridge"
import {artwork} from "./art"

const clamp=(v,a,b)=>Math.min(b,Math.max(a,v))
const rounded=v=>Math.round(v*10)/10
const near=x=>Math.abs(x-50)<.9?50:x
const nameOf=l=>l.type==="text"?l.text:l.type==="frame"?"相框":l.name
function Asset({x,art,n,width,height,cancelLayer}){
  const saved=art.layers[n]
  const selected=n===art.i
  const [raster,setRaster]=useState(null)
  const [error,setError]=useState("")
  const [draft,setDraft]=useState(null)
  const action=useRef()
  const layer={...saved,...draft}
  const {color,type,text,path,font,stroke,strokeColor,cutout}=saved
  useEffect(()=>{
    if(type==="frame")return
    let stopped=false
    const timer=setTimeout(async()=>{
      try {
        const result=await call("layerAsset",{layer:{color,type,text,path,font,stroke,strokeColor,cutout}})
        if(!stopped){setRaster(result);setError("")}
      }catch(e){if(!stopped)setError(e.message)}
    },type==="photo"?0:50)
    return ()=>{stopped=true;clearTimeout(timer)}
  },[color,type,text,path,font,stroke,strokeColor,cutout])
  if(!layer.active)return null
  const style={opacity:layer.opacity/100,mixBlendMode:layer.blend||"normal"}
  if(layer.type==="frame"){
    return <div style={{...style,border:Math.max(1,Math.min(width,height)*layer.size/100)+"px solid "+layer.color}} className="art-frame"/>
  }
  if(error)return <button className="art-error row" title={error} onClick={()=>art.select(n)}><Warning size={14}/>{error}</button>
  if(!raster)return null
  const unit=(layer.type==="text"?Math.min(width,height):width)*layer.size/100/raster.unit
  const coords={
    width:raster.w*unit,height:raster.h*unit,left:layer.x+"%",top:layer.y+"%",
    transform:"translate(-50%,-50%) rotate("+layer.angle+"deg)"
  }
  function down(e) {
    if(e.button!==0||x.panKey)return
    e.preventDefault()
    e.stopPropagation()
    art.select(n)
    if(layer.locked)return
    const rect=e.currentTarget.parentElement.getBoundingClientRect()
    const cx=rect.left+width*layer.x/100,cy=rect.top+height*layer.y/100
    const tx=e.clientX-cx,ty=e.clientY-cy
    cancelLayer.current=()=>{action.current=null;setDraft(null);cancelLayer.current=null}
    action.current={mode:e.target.dataset.art||"move",x:e.clientX,y:e.clientY,layer,cx,cy,angle:Math.atan2(ty,tx),radius:Math.max(1,Math.hypot(tx,ty))}
    e.currentTarget.setPointerCapture(e.pointerId)
  }
  function move(e) {
    const a=action.current
    if(!a)return
    e.stopPropagation()
    let change
    const tx=e.clientX-a.cx,ty=e.clientY-a.cy
    if(a.mode==="angle"){
      const angle=(a.layer.angle+(Math.atan2(ty,tx)-a.angle)*180/Math.PI+540)%360-180
      change={angle:e.shiftKey?Math.round(angle/15)*15:Math.round(angle)}
    }else if(a.mode==="size"){
      const size=rounded(a.layer.size*Math.hypot(tx,ty)/a.radius)
      change={size:clamp(size,1,type==="photo"?160:45)}
    }else{
      change={x:near(rounded(clamp(a.layer.x+(e.clientX-a.x)*100/width,0,100))),
              y:near(rounded(clamp(a.layer.y+(e.clientY-a.y)*100/height,0,100)))}
    }
    a.change=change;setDraft(change)
  }
  function finish(e){
    const a=action.current
    if(!a)return
    e.stopPropagation()
    action.current=null
    cancelLayer.current=null
    if(a.change&&e.type!=="pointercancel")art.update(n,a.change,null,{move:"移动图层",angle:"旋转图层",size:"缩放图层"}[a.mode])
    setDraft(null)
  }
  return <>
    <div style={{...coords,...style}} className="art-image">
      <img style={{transform:layer.flip?"scaleX(-1)":""}} src={raster.url} alt=""/>
    </div>
    {x.moveLayer&&!x.focus&&!x.panKey&&<div style={coords}
      className={"layer-box "+(selected?"chosen ":"")+(layer.locked?"locked":"")} title={nameOf(layer)}
      onPointerDown={down} onPointerMove={move} onPointerUp={finish} onLostPointerCapture={finish} onPointerCancel={finish}
      onDoubleClick={e=>{e.stopPropagation();if(layer.type==="text"&&!layer.locked)document.querySelector('[aria-label="文字内容"]')?.select()}}>
      {selected&&!layer.locked&&<>
        {["lt","rt","lb","rb"].map(id=><i data-art="size" title="拖动缩放" key={id} className={id}/>)}
        <span data-art="angle" title="拖动旋转，按住 Shift 按 15° 对齐"><ArrowClockwise size={13}/></span>
      </>}
      {selected&&layer.locked&&<LockSimple size={15} weight="fill"/>}
    </div>}
    {draft&&layer.x===50&&<span className="snap-x"/>}
    {draft&&layer.y===50&&<span className="snap-y"/>}
  </>
}
export function LayerCanvas({x,width,height,cancelLayer}){
  const art=artwork(x)
  return <div className="layer-scene">{art.layers.map((l,n)=><Asset {...{art,x,n,width,height}} key={l.id}/>)}</div>
}
