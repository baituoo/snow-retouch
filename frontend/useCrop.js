import {useLayoutEffect,useMemo,useRef,useState,useSyncExternalStore} from "react"
import {cropKeys} from "./parameters"
import {cropRect} from "./cropGeometry"

// Only the frame and its size readout subscribe to pointer movement. Keeping
// this out of the app state avoids re-rendering the filmstrip or photo engine.
function liveRect(){
  const listeners=new Set()
  let value=null
  return {
    read:()=>value,
    subscribe(fn){listeners.add(fn);return ()=>listeners.delete(fn)},
    set(next){
      if(value===next)return
      value=next
      for(const fn of listeners)fn()
    }
  }
}
export function useCropRect(crop){
  return useSyncExternalStore(crop.live.subscribe,crop.live.read)??crop.rect
}

function withoutCrop(p){
  if(!cropKeys.some(k=>p[k]!=null))return p
  const next={...p}
  for(const k of cropKeys)delete next[k]
  return next
}

export function useCrop(item,active,edit){
  const [saved,setSaved]=useState(null)
  const [grid,setGrid]=useState({enabled:true,divisions:3,cross:false})
  const start=useMemo(()=>{
    if(!active||!item)return null
    return {initial:item.params,base:withoutCrop(item.params),live:liveRect()}
  },[active,item?.id,item?.modified,item?.params])
  const current=useRef(null)
  useLayoutEffect(()=>{
    current.current=start
    if(!start)setSaved(null)
    return ()=>{current.current=null}
  },[start])
  if(!start)return null
  const fresh={start,params:start.initial,undo:[],redo:[]}
  const session=saved?.start===start?saved:fresh
  const {params,undo,redo}=session
  const rect=cropRect(params,item.width,item.height)
  function change(patch,group){
    // An automatic levelling request may finish after the user has left.
    if(current.current!==start)return
    const now=performance.now()
    setSaved(previous=>{
      const prev=previous?.start===start?previous:fresh
      const next={...prev.params,...patch}
      if(!cropKeys.some(k=>next[k]!==prev.params[k]))return prev
      const join=group&&group===prev.group&&now-prev.time<550
      return {start,params:next,undo:join?prev.undo:[...prev.undo.slice(-79),prev.params],redo:[],group,time:now}
    })
  }
  function travel(direction){
    const back=direction==="undo"
    const from=back?undo:redo,to=back?redo:undo
    if(!from.length)return
    setSaved({start,params:from.at(-1),[direction]:from.slice(0,-1),[back?"redo":"undo"]:[...to,params]})
  }
  const changed=cropKeys.filter(k=>params[k]!==start.initial[k])
  function commit(){
    if(!changed.length)return
    edit(p=>{
      const out={...p}
      for(const k of changed){
        if(params[k]===undefined)delete out[k]
        else out[k]=params[k]
      }
      return out
    },null,"裁剪")
  }
  return {params,rect,grid,setGrid,live:start.live,base:start.base,change,travel,commit,
    dirty:changed.length>0,canUndo:!!undo.length,canRedo:!!redo.length}
}
