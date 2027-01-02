import {useState,useEffect,useRef,useMemo} from "react"
import {call} from "./bridge"
import {portraitSuggestions} from "./portraitScope"
import {useRangeGesture} from "./rangeGesture"

function cropKey(p){
  return [p?.ratio,p?.rotate,p?.mirror,p?.cropZoom,p?.cropX,p?.cropY,p?.angle,p?.customRatio,p?.flipY,
    p?.vertical,p?.horizontal,p?.tilt,p?.aspect,p?.scale,p?.moveX,p?.moveY,p?.lens,
    p?.extendTop,p?.extendLeft,p?.extendRight,p?.extendBottom,p?.extendMode,p?.extendColor].join("|")
}

// Keep only the latest outstanding slider request. A second pass replaces the fast
// interactive image with a higher resolution proof after the pointer settles.
export function useProof(item,mask,selectedFace,highRes,selectedGroup,renderOn,live=false,shapePreview) {
  const [photo,setPhoto] = useState({})
  const [retry,bump] = useState(0)
  const pending = useRef(null)
  const running = useRef(false)
  const lastCrop = useRef("")
  const version = useRef(0)
  const revision = useRef(0)
  const current = useRef({})
  const settle = useRef(null)
  const lastQuick = useRef(0)
  const interaction=useRangeGesture(()=>settle.current?.())
  const path = item?.path
  const source=path+"|"+item?.modified
  const baseParams=useMemo(()=>{
    if(!live)return item?.params
    const {layers,...base}=item?.params||{}
    return JSON.stringify(base)
  },[item?.params,live])
  current.current={path,mask,selectedFace}

  useEffect(()=>{
    const stamp=++version.current
    pending.current=null
    lastCrop.current=""
    setPhoto({path,source,stage:path?"载入原片":null})
    if (!item) return
    async function open() {
      const file = {path,modified:item.modified}
      try {
        const initial=await call("start",file)
        if(stamp!==version.current) return
        // Keep the untransformed source around for the crop workspace. The
        // normal preview replaces `before` with a transformed/cropped frame,
        // while crop editing needs a stable full frame under the crop box.
        setPhoto({path,source,...initial,sourcePreview:initial.before,stage:"识别人像与光线"})
        const analysis=await call("analysis",file)
        if(stamp!==version.current) return
        setPhoto(p=>({...p,analysis,stage:analysis.faces.length?"正在精修人像":"正在校正光影"}))
      } catch(error) {
        if(stamp===version.current) setPhoto(p=>({...p,failed:error.message,stage:null}))
      }
    }
    open()
    return ()=>{version.current++;pending.current=null}
  },[path,item?.modified,retry])

  async function flush() {
    if(running.current) return
    running.current=true
    try {
      while(pending.current){
        const {request,stamp,key,number,final,live,params}=pending.current
        pending.current=null
        try{
          const result=await call("preview",{...request,before:lastCrop.current!==key})
          function publish(){
            if(stamp!==version.current || request.show!==current.current.mask||
              (number!==revision.current&&(final||interaction.current===null)))return
            lastCrop.current=key
            const finished=number===revision.current && final
            setPhoto(old=>({...old,...result,ready:true,stage:null,failed:null,updating:!finished,shown:request.show,live,params}))
          }
          // A second drag may already be sampling the previous proof. Keep its
          // source stable until the gesture either commits or is cancelled.
          if(!shapePreview?.current?.defer(publish))publish()
        } catch(error) {
          if(stamp===version.current && number===revision.current){
            setPhoto(old=>({...old,stage:null,updating:false,failed:error.message}))
          }
        }
      }
    } finally {running.current=false}
  }

  const ready = !!(path && photo.source===source && photo.analysis)
  useEffect(()=>{
    if (!ready||!renderOn) return
    const stamp=version.current
    const params=live?JSON.parse(baseParams):baseParams
    const key=source+cropKey(params)
    const number=++revision.current
    const preview=(edge,final=true)=>{
      // A UI selection only changes per-person diagnostic overlays. Never
      // invalidate the normal proof or other masks when a suggestion arrives.
      const scoped=["skin","body","hair","hands","feet","neck","figure"].includes(mask)
      const previewParams={...params,selectedFace:scoped?selectedFace:-1,selectedGroup:scoped?selectedGroup:null}
      if(scoped&&selectedGroup)
        previewParams.faceGroups={...portraitSuggestions(photo.analysis.faces,params.faceGroups),...params.faceGroups}
      const request={path,modified:item.modified,params:previewParams,edge,show:mask}
      pending.current={stamp,key,request,number,final,live,params}
      flush()
    }
    const max=highRes?2048:1600
    if (photo.ready) setPhoto(old=>old.updating?old:{...old,updating:true})
    if (!photo.ready || mask || photo.shown || key!==lastCrop.current || interaction.current===null) {
      preview(max)
      return
    }
    // Throttle against the previous *dispatch*, never debounce against the
    // previous input. A continuous stream of 8–16 ms events must still paint.
    let quick,full
    const interactive=()=>{
      lastQuick.current=performance.now()
      preview(highRes?1220:808,false)
    }
    const finish=()=>{
      clearTimeout(quick);clearTimeout(full)
      settle.current=null
      preview(max)
    }
    settle.current=finish
    const wait=32-(performance.now()-lastQuick.current)
    if(wait<=0)interactive()
    else quick=setTimeout(interactive,wait)
    full=setTimeout(finish,190)
    return ()=>{clearTimeout(quick);clearTimeout(full);settle.current=null}
  },[ready,renderOn,path,item?.modified,baseParams,live,mask,mask?selectedFace:-1,mask?selectedGroup:null,highRes])
  return {...(photo.source===source?photo:{}),retry:()=>bump(n=>n+1)}
}


