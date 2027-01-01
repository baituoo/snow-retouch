import React,{useCallback,useEffect,useLayoutEffect,useRef,useState} from "react"
import {Check,Columns,Rectangle,Images,ArrowsOutLineHorizontal,FolderOpen,PushPin} from "@phosphor-icons/react"
import {Button,Busy} from "./shared"
import {call} from "./bridge"
import {usePhotoTouch} from "./photoTouch"

const modes=[
  ["single","单视图",Rectangle,"长按照片查看原图"],
  ["dual","对比视图",Columns,"并排查看原图与精修效果"],
  ["reference","参考视图",Images,"固定参考图，切换照片对照"],
  ["split","滑动对比",ArrowsOutLineHorizontal,"左右拖动分割线 · 反引号"]
]
const threshold=260
const clamp=(n,m)=>Math.min(m,Math.max(-m,n))

// The trigger owns the pointer until release. A drag before the deadline is a pan, not a peek.
export function useOriginalPress(setOriginal,scope){
  const pending=useRef(null)
  const consumed=useRef(false)
  const release=useCallback(e=>{
    const state=pending.current
    if(!state||e?.pointerId!=null&&state.id!==e.pointerId)return
    clearTimeout(state.timer)
    pending.current=null
    if(state.visible)setOriginal(false)
  },[setOriginal])
  useLayoutEffect(()=>{
    function cancel(){release()}
    function visibility(){if(document.hidden)cancel()}
    function escape(e){if(e.key==="Escape")cancel()}
    window.addEventListener("blur",cancel)
    window.addEventListener("keydown",escape,true)
    document.addEventListener("visibilitychange",visibility)
    return ()=>{
      window.removeEventListener("blur",cancel)
      window.removeEventListener("keydown",escape,true)
      document.removeEventListener("visibilitychange",visibility)
      cancel()
    }
  },[release,scope])
  function start(e,instant=false){
    if(e.button!==0||e.isPrimary===false)return
    release()
    consumed.current=false
    const state={id:e.pointerId,x:e.clientX,y:e.clientY,visible:false}
    pending.current=state
    function reveal(){
      if(pending.current!==state)return
      state.visible=true
      consumed.current=true
      setOriginal(true)
    }
    if(instant)reveal()
    else state.timer=setTimeout(reveal,threshold)
  }
  function move(e){
    const state=pending.current
    if(!state||state.id!==e.pointerId)return
    if(!state.visible&&Math.hypot(e.clientX-state.x,e.clientY-state.y)>5){
      consumed.current=true
      release(e)
    }
  }
  return {start,move,release,consumed}
}

function CompareIcon(){
  return <svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" aria-hidden="true">
    <rect x="2" y="3.8" width="16" height="12.4" rx="1.6"/><path d="M10 1.8v16.4"/>
  </svg>
}

export function ViewControls({view,chooseView,item,photo,original,setOriginal,held}){
  const [open,setOpen]=useState(false)
  const root=useRef(),toggle=useRef(),menu=useRef()
  const [focused,focus]=useState(null)
  const canPreview=!!item&&!item.offline&&photo.ready&&!!photo.before
  const hold=useOriginalPress(setOriginal,item?.id+"|"+view)
  const index=modes.findIndex(entry=>entry[0]===view)
  const [,label,Icon]=modes[index]
  function close(returnFocus=false){
    setOpen(false);focus(null)
    if(returnFocus)toggle.current?.focus({preventScroll:true})
  }
  useEffect(()=>{close()},[item?.id,view])
  useEffect(()=>{
    if(!open)return
    const outside=e=>{if(!root.current?.contains(e.target))close()}
    const blur=()=>close()
    window.addEventListener("pointerdown",outside,true)
    window.addEventListener("focusin",outside)
    window.addEventListener("blur",blur)
    return ()=>{
      window.removeEventListener("pointerdown",outside,true)
      window.removeEventListener("focusin",outside)
      window.removeEventListener("blur",blur)
    }
  },[open])
  useLayoutEffect(()=>{
    if(open&&focused!=null)menu.current?.children[focused]?.focus({preventScroll:true})
  },[open,focused])
  function keys(e){
    if(e.key==="Escape"&&open){
      close(true)
    }else if(e.key==="ArrowUp"||e.key==="ArrowDown"){
      const delta=e.key==="ArrowUp"?-1:1
      focus(open?((focused??index)+delta+modes.length)%modes.length:index)
      setOpen(true)
    }else if((e.key==="Home"||e.key==="End")&&open){
      focus(e.key==="Home"?0:modes.length-1)
    }else if(e.key==="Enter"||e.key===" "){
      e.stopPropagation()
      if(e.repeat)e.preventDefault()
      return
    }else{
      if(open)close()
      return
    }
    e.stopPropagation();e.preventDefault()
  }
  const releases={onPointerUp:hold.release,onPointerCancel:hold.release,onLostPointerCapture:hold.release}
  return <div className="film-views row" ref={root}>
    <div className="view-picker" onKeyDown={keys}>
      <button ref={toggle} className={"btn block view-switch"+(open?" active":"")} type="button"
        aria-label={"视图模式 · "+label} title="切换视图" aria-expanded={open} aria-haspopup="menu"
        disabled={!item} onPointerDown={e=>{
          if(e.button===0&&e.isPrimary){
            e.currentTarget.setPointerCapture(e.pointerId)
            hold.consumed.current=false
            if(canPreview&&view==="single"&&!open)hold.start(e)
          }
        }} onPointerMove={hold.move} {...releases}
        onClick={e=>{
          if(e.detail&&hold.consumed.current)return
          if(open)close()
          else{setOpen(true);focus(e.detail?null:index)}
        }}><Icon size={16}/><span>{label}</span></button>
      {open&&<div className="view-menu" ref={menu} role="menu" aria-label="视图模式">
        {modes.map(([id,name,icon,hint],i)=><button type="button" key={id} title={hint} role="menuitemradio"
          tabIndex={-1} aria-checked={id===view} onClick={e=>{close(!e.detail);chooseView(id)}}>
          <span>{id===view&&<Check size={13}/>}</span>{name}
        </button>)}
      </div>}
    </div>
    <i aria-hidden="true"/>
    <button className={"btn block icon original-btn"+(original||held?" active":"")} disabled={!canPreview}
      type="button" title="按住查看原图 · 空格" aria-label="按住查看原图" aria-pressed={original||held}
      onPointerDown={e=>{
        if(e.button!==0||!e.isPrimary)return
        close();e.currentTarget.setPointerCapture(e.pointerId);hold.start(e,true)
      }} {...releases} onKeyDown={e=>{
        if(e.key===" "||e.key==="Enter"){e.preventDefault();e.stopPropagation();setOriginal(true)}
      }} onKeyUp={e=>{if(e.key===" "||e.key==="Enter")setOriginal(false)}} onBlur={()=>setOriginal(false)}>
      <CompareIcon/>
    </button>
  </div>
}

export function ReferencePane({reference,setReference,photo,item,mask,run}){
  const [busy,setBusy]=useState(false)
  const [position,move]=useState({zoom:1,x:0,y:0})
  const dragging=useRef(null)
  const area=useRef()
  const generation=useRef(0)
  const reset=()=>move({zoom:1,x:0,y:0})
  useEffect(()=>{reset();dragging.current=null},[reference])
  useEffect(()=>()=>{generation.current++},[])
  async function pick(){
    const token=++generation.current
    setBusy(true)
    try{
      await run(async()=>{
        const [path]=await call("pickReference")
        if(!path||token!==generation.current)return
        const image=await call("viewReference",{path})
        if(token===generation.current)setReference(image)
      })
    }finally{if(token===generation.current)setBusy(false)}
  }
  function pin(){
    if(photo.after&&item)setReference({src:photo.after,name:item.name})
  }
  function positionAt(zoom,x,y){
    const node=area.current
    const next={zoom,x:clamp(x,node.clientWidth*(zoom-1)*.5),y:clamp(y,node.clientHeight*(zoom-1)*.5)}
    move(next)
    return next
  }
  const limit=z=>Math.max(1,Math.min(6,z))
  const touch=usePhotoTouch({scope:reference,enabled:!!reference,position,limit,
    place:positionAt,interrupt:()=>{dragging.current=null}})
  function scroll(e){
    if(!reference)return
    const rect=area.current.getBoundingClientRect()
    const zoom=limit(position.zoom*Math.exp(-e.deltaY*.00135))
    const px=e.clientX-rect.left-rect.width/2,py=e.clientY-rect.top-rect.height/2
    positionAt(zoom,px+(position.x-px)*zoom/position.zoom,py+(position.y-py)*zoom/position.zoom)
  }
  return <div className="viewport twin reference-pane">
    <div className={"reference-frame "+(position.zoom>1?"can-pan":"")} ref={area} onWheel={scroll} {...touch}
      onDoubleClick={()=>{if(reference)position.zoom>1?reset():move({zoom:2,x:0,y:0})}}
      onPointerDown={e=>{
        if(e.button!==0||position.zoom<=1||!e.isPrimary)return
        e.currentTarget.setPointerCapture(e.pointerId)
        dragging.current={x:e.clientX-position.x,y:e.clientY-position.y,id:e.pointerId}
      }} onPointerMove={e=>{
        const d=dragging.current
        if(d?.id===e.pointerId)positionAt(position.zoom,e.clientX-d.x,e.clientY-d.y)
      }} onLostPointerCapture={()=>{dragging.current=null}}>
      {reference?<img src={reference.src} draggable={false} alt="固定参考图" style={{transform:"translate("+position.x+"px,"+position.y+"px) scale("+position.zoom+")"}}/>:
        <Button icon={FolderOpen} className="block" disabled={busy} onClick={pick}>选择参考图</Button>}
    </div>
    <div className="reference-tools row">
      <span className="ellipsis" title={reference?.name}>参考图{reference?" · "+reference.name:""}</span>
      <span className="fill"/>
      <Button className="icon small" icon={PushPin} disabled={busy||!photo.ready||photo.updating||mask||photo.shown||!photo.after||photo.live}
        title="将当前效果设为参考图" onClick={pin}/>
      <Button className="icon small" icon={FolderOpen} disabled={busy} title="更换参考图" onClick={pick}/>
    </div>
    {busy&&<div className="stage-busy"><Busy>载入参考图</Busy></div>}
  </div>
}
