import {useEffect,useRef} from "react"

// A range keeps focus after release. Track the actual input lifetime so a
// focused slider never delays the next undo, preset or final proof.
export function useRangeGesture(onFinish){
  const active=useRef(null),finish=useRef(onFinish)
  finish.current=onFinish
  useEffect(()=>{
    function down(e){
      if(e.target.type!=="range")return
      if(e.type==="keydown"&&!/^(Arrow|Page|Home|End)/.test(e.key))return
      if(e.type==="pointerdown"&&(e.button!==0||!e.isPrimary))return
      active.current=e.pointerId??e.key
    }
    function up(e){
      if(active.current===null)return
      if(e.type!=="blur"&&e.type!=="pagehide"&&active.current!==(e.pointerId??e.key))return
      active.current=null
      finish.current()
    }
    const events={pointerdown:down,keydown:down,pointerup:up,pointercancel:up,keyup:up,blur:up,pagehide:up}
    for(const [name,fn] of Object.entries(events))window.addEventListener(name,fn,name!=="blur")
    return ()=>{for(const [name,fn] of Object.entries(events))window.removeEventListener(name,fn,name!=="blur")}
  },[])
  return active
}
