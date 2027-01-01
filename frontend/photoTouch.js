import {useLayoutEffect,useRef} from "react"

// Pointer capture keeps two fingers in one gesture even when they cross a
// divider, a photo edge or a toolbar. Keep coordinates in CSS pixels; the
// photo renderer is responsible for rounding to physical pixels.
function measure(points,frame){
  const [a,b=a]=points.values()
  return {x:(a.x+b.x)/2-frame.x,y:(a.y+b.y)/2-frame.y,
    distance:Math.max(8,Math.hypot(a.x-b.x,a.y-b.y))}
}
const coords=e=>({x:e.clientX,y:e.clientY})
const zero=()=>0
export function usePhotoTouch({scope,enabled,position,limit,place,interrupt,offset=zero}){
  const state=useRef(null),recent=useRef(0)
  const cancel=useRef(interrupt)
  cancel.current=interrupt
  useLayoutEffect(()=>{
    function clear(){
      if(state.current)cancel.current()
      state.current=null
    }
    const hide=()=>{if(document.hidden)clear()}
    const escape=e=>{if(e.key==="Escape")clear()}
    window.addEventListener("blur",clear)
    window.addEventListener("keydown",escape,true)
    document.addEventListener("visibilitychange",hide)
    return ()=>{
      clear()
      window.removeEventListener("blur",clear)
      window.removeEventListener("keydown",escape,true)
      document.removeEventListener("visibilitychange",hide)
    }
  },[scope,enabled])
  function block(e){
    recent.current=performance.now()+400
    if(e.cancelable)e.preventDefault()
    e.stopPropagation()
  }
  function rebase(s){
    s.origin=measure(s.points,s.frame)
    s.start=s.last||position
  }
  function down(e){
    if(!enabled||e.pointerType!=="touch"||e.button!==0||e.target.closest(".btn,.flyout,.stage-error,.reference-tools"))return
    if(!state.current){
      const rect=e.currentTarget.getBoundingClientRect()
      state.current={frame:{x:rect.left+rect.width/2,y:rect.top+rect.height/2},points:new Map()}
    }
    const s=state.current
    s.points.set(e.pointerId,coords(e))
    // Let the first pointer use the normal brush, peek or drag path.
    // A second pointer cancels pending edits before taking over navigation.
    if(s.points.size===1)return
    if(!s.pinch){s.pinch=true;interrupt()}
    if(s.points.size===2)rebase(s)
    e.currentTarget.setPointerCapture(e.pointerId)
    block(e)
  }
  function move(e){
    const s=state.current
    if(e.pointerType!=="touch"||!s?.points.has(e.pointerId))return
    s.points.set(e.pointerId,coords(e))
    if(!s.pinch)return
    block(e)
    const now=measure(s.points,s.frame),a=s.origin,m=s.start
    const zoom=limit(m.zoom*now.distance/a.distance)
    const k=zoom/m.zoom
    // Keep the image point under the original midpoint under the moving
    // midpoint. This also pans when the separation is unchanged.
    s.last=place(zoom,now.x+(m.x+offset(m.zoom)-a.x)*k-offset(zoom),now.y+(m.y-a.y)*k)
  }
  function end(e){
    const s=state.current
    if(e.pointerType!=="touch"||!s?.points.has(e.pointerId))return
    // Capture can transfer between a child and its viewport while going down.
    if(e.type==="lostpointercapture"&&e.currentTarget.hasPointerCapture(e.pointerId))return
    s.points.delete(e.pointerId)
    if(!s.points.size)state.current=null
    if(!s.pinch)return
    block(e)
    // One remaining finger may continue panning but must not start painting.
    if(s.points.size)rebase(s)
  }
  return {
    onPointerDownCapture:down,onPointerMoveCapture:move,onPointerUpCapture:end,
    onPointerCancelCapture:end,onLostPointerCaptureCapture:end,
    onDoubleClickCapture:e=>{if(performance.now()<recent.current&&e.nativeEvent.sourceCapabilities?.firesTouchEvents)block(e)},
    onContextMenuCapture:e=>{if(e.nativeEvent.pointerType==="touch")e.preventDefault()}
  }
}
