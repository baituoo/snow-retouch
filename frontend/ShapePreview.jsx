import React,{useLayoutEffect,useRef,useState} from "react"
import {call} from "./bridge"
import {createShapeRenderer} from "./shapeGL"

// This controller belongs to a single displayed proof. A late map, fallback
// JPEG or animation callback from a different photograph can never paint it.
export function ShapePreview({controller,image,photo,item}){
  const canvas=useRef(null),renderer=useRef()
  const [fallback,setFallback]=useState(null)
  useLayoutEffect(()=>{
    const node=canvas.current
    const lost=e=>{
      e.preventDefault()
      renderer.current=null
      controller.current?.lost()
    }
    const restored=()=>{
      renderer.current=undefined
      controller.current?.restored()
    }
    node.addEventListener("webglcontextlost",lost)
    node.addEventListener("webglcontextrestored",restored)
    return ()=>{
      node.removeEventListener("webglcontextlost",lost)
      node.removeEventListener("webglcontextrestored",restored)
      renderer.current?.dispose()
      renderer.current=undefined
    }
  },[])
  useLayoutEffect(()=>{
    const img=image.current,node=canvas.current
    const hide=()=>{
      node.style.visibility="hidden"
      setFallback(null)
    }
    // Retain the last live position until the new full proof can actually
    // be painted. Removing on pointerup would flash the unedited face.
    if(img.complete&&img.naturalWidth)hide()
    else img.addEventListener("load",hide,{once:true})
    let prepared=null,active=null,frame=0,timeout=0,fetching=false,deferred=null
    const file={path:item.path,modified:item.modified}
    function useCPU(){
      if(prepared)prepared.cpu=true
      if(active?.sample)previewCPU()
    }
    async function previewCPU(){
      if(fetching||!active?.sample)return
      const session=active,sample=session.sample
      fetching=true
      try{
        const result=await call("preview",{...file,params:sample.params,edge:photo.sourceEdge>1600?1220:808,before:false})
        if(active!==session||!prepared.cpu)return
        const next=new Image()
        next.src=result.after
        await next.decode()
        if(active!==session||!prepared.cpu)return
        setFallback(result.after)
        node.style.visibility="hidden"
      }catch{/* The final proof reports any real render error. */}
      finally{
        fetching=false
        if(active?.sample&&active.sample!==sample&&prepared?.cpu)previewCPU()
      }
    }
    function draw(){
      frame=0
      if(!active?.sample)return
      if(prepared.cpu){previewCPU();return}
      if(!prepared.ready)return
      const {amount}=active.sample
      const strength=active.curved&&amount<0?-amount*amount/10000:amount/100
      if(!renderer.current?.draw(strength)){useCPU();return}
      node.dataset.amount=String(amount)
      node.style.visibility="visible"
      setFallback(null)
    }
    function schedule(){
      if(!frame&&active?.sample)frame=requestAnimationFrame(draw)
    }
    function prepare(plan,background=false){
      if(active||prepared?.id===plan.id||background&&prepared)return
      const entry=prepared={id:plan.id,ready:false,cpu:plan.pending}
      if(entry.cpu)return
      try{
        if(renderer.current===undefined)renderer.current=createShapeRenderer(node)
      }catch{renderer.current=null}
      if(!renderer.current){entry.cpu=true;return}
      call("shapeMotion",{...file,params:photo.params,low:plan.low,high:plan.high,edge:photo.sourceEdge})
        .then(async fields=>{
          // A slow first upload may have started a worker preview. It can
          // still take over while the pointer is held; discard that JPEG.
          if(prepared!==entry)return
          if(!img.complete)await img.decode()
          if(prepared!==entry)return
          if(!fields.length||!renderer.current?.load(img,item,photo,fields))return useCPU()
          entry.cpu=false
          entry.ready=true
          clearTimeout(timeout)
          schedule()
        }).catch(()=>{if(prepared===entry)useCPU()})
    }
    function end(commit){
      clearTimeout(timeout)
      cancelAnimationFrame(frame)
      if(frame&&commit&&prepared?.ready&&!prepared.cpu)draw()
      frame=0
      active=null
      if(!commit){
        hide()
        deferred?.()
      }
      deferred=null
    }
    controller.current={
      prepare,lost:useCPU,end,
      restored(){if(!active)prepared=null},
      defer(publish){
        if(!active)return false
        deferred=publish
        return true
      },
      start(plan){
        prepare(plan)
        active={curved:plan.curved}
        if(!prepared.ready&&!prepared.cpu)timeout=setTimeout(useCPU,125)
      },
      move(amount,params){
        if(!active)return
        active.sample={amount,params}
        schedule()
      }
    }
    return ()=>{
      clearTimeout(timeout)
      cancelAnimationFrame(frame)
      img.removeEventListener("load",hide)
      controller.current=null
      active=prepared=null
      deferred?.()
      deferred=null
    }
  },[item.id,photo.params,photo.after,photo.failed])
  return <>
    <canvas ref={canvas} className="shape-motion" aria-hidden="true" style={{visibility:"hidden"}}/>
    {fallback&&<img src={fallback} className="shape-quick" alt="" aria-hidden="true" draggable={false}/>}
  </>
}
