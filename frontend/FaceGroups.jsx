import React,{useEffect,useMemo,useRef,useState} from "react"
import {ArrowCounterClockwise,Eye,Users} from "@phosphor-icons/react"
import {call} from "./bridge"
import {Button,Busy,Dialog} from "./shared"
import {groups,LABELS} from "./parameters"
import {mergeFace,expandPairs} from "./faceSchema"
import "./faceGroups.css"

const options=groups.slice(0,5)
const keys=["repair","smooth","light","whiteSkin","even","bodyEven","bodyMatch","slim","neckSlim","bodySlim"]
const labels={repair:"祛斑祛痘",smooth:"磨皮",light:"提亮",whiteSkin:"美白",even:"面部匀肤",bodyEven:"身体匀肤",bodyMatch:"面身肤色",slim:"瘦脸",neckSlim:"瘦脖子",bodySlim:"瘦身"}

// Only the latest selection is queued while the worker is rendering.
// The dialog never commits a parameter just to get a new preview.
function useGroupProof(item,params,enabled){
  const [state,setState]=useState({})
  const [retry,retryNow]=useState(0)
  const queue=useRef(null),running=useRef(false)
  useEffect(()=>{
    if(!enabled)return
    let valid=true
    const request={params,valid:()=>valid}
    const run=async()=>{
      if(running.current)return
      running.current=true
      try{
        while(queue.current){
          const next=queue.current
          queue.current=null
          if(!next.valid())continue
          try{
            const src=await call("proof",{path:item.path,modified:item.modified,params:next.params,compare:true,groupPreview:true})
            if(next.valid())setState({params:next.params,src})
          }catch(error){
            if(next.valid())setState({params:next.params,error:error.message})
          }
        }
      }finally{running.current=false}
    }
    const delay=setTimeout(()=>{queue.current=request;run()},125)
    return ()=>{valid=false;clearTimeout(delay);if(queue.current===request)queue.current=null}
  },[item?.path,item?.modified,params,enabled,retry])
  return {src:state.src,error:params===state.params&&state.error,pending:enabled&&params!==state.params,
    retry:()=>{setState({});retryNow(v=>v+1)}}
}

function Changes({params,index,from,to}){
  const custom=params.faces?.[index]
  const values=name=>expandPairs(mergeFace(params,params.profiles?.[name],custom))
  const a=values(from),b=values(to)
  const fields=Array.from(new Set([...keys,...Object.keys(params.profiles?.[from]||{}),
    ...Object.keys(params.profiles?.[to]||{})])).filter(k=>
      (labels[k]||LABELS[k])&&typeof (a[k]??0)==="number"&&typeof (b[k]??0)==="number"&&(a[k]??0)!==(b[k]??0))
  if(!fields.length)return <p className="hint">{from===to?"单人调整优先于所在分组。":"当前分组的主要参数相同。单人调整保持不变。"}</p>
  return <div className="group-deltas">
    <div className="row"><span>人物 {index+1}</span><span className="fill"/><small>{from||"未指定"} → {to||"未指定"}</small></div>
    {fields.slice(0,4).map(k=><div className="row" key={k}><label>{labels[k]||LABELS[k]}</label><span className="fill"/><span>{a[k]??0}</span> → <b>{b[k]??0}</b></div>)}
  </div>
}

export function FaceGroups({x,assign}){
  const {photo,item,close}=x
  const faces=photo.analysis?.faces||[]
  const base=item?.params||{}
  const initial=useMemo(()=>({...x.hints,...base.faceGroups}),[photo.analysis,base.faceGroups])
  const [changes,update]=useState({})
  const draft=useMemo(()=>({...initial,...changes}),[initial,changes])
  const [focus,select]=useState(Math.max(0,Math.min(faces.length-1,x.face??0)))
  const [held,hold]=useState(false)
  const incoming=useMemo(()=>{
    const changed=Object.entries(draft).filter(([i,name])=>name!==initial[i])
    if(!changed.length)return base
    return {...base,faceGroups:{...base.faceGroups,...Object.fromEntries(changed)}}
  },[draft,base,initial])
  const count=incoming!==base
  const current=photo.ready&&!photo.updating&&!photo.shown&&photo.params===base&&!photo.live?photo.after:null
  const proof=useGroupProof(item,incoming,!!faces.length&&(!!count||!current))
  const original=useGroupProof(item,base,!!faces.length&&!!count&&!current)
  const before=current||original.src
  const showBefore=held&&count&&!!before
  const display=showBefore?before:!count&&current?current:proof.src||current||item.thumb
  const optionsSet=faces.some((_,i)=>draft[i]===assign)
  const canCompare=!!count&&!!before&&!proof.pending&&!proof.error
  useEffect(()=>{
    const release=()=>hold(false)
    window.addEventListener("blur",release)
    return ()=>window.removeEventListener("blur",release)
  },[])
  const set=(index,name)=>{
    select(index)
    hold(false)
    update(prev=>({...prev,[index]:name}))
  }
  function done(){
    if(count)x.edit({faceGroups:incoming.faceGroups},null,"人物分组")
    if(assign&&optionsSet)x.setFaceScope(assign)
    else if(options.includes(x.scope)&&!faces.some((_,i)=>draft[i]===x.scope))x.setAutoScope(true)
    close()
  }
  const compare={
    onPointerDown:e=>{if(e.button===0&&canCompare){e.currentTarget.setPointerCapture(e.pointerId);hold(true)}},
    onPointerUp:()=>hold(false),onPointerCancel:()=>hold(false),onLostPointerCapture:()=>hold(false),
    onKeyDown:e=>{if(canCompare&&[" ","Enter"].includes(e.key)){e.preventDefault();hold(true)}},
    onKeyUp:()=>hold(false),onBlur:()=>hold(false)
  }
  if(!faces.length)return <Dialog title="人物分组" close={close}>
    <div className="dialog-body">{!item?<p>请先打开照片。</p>:!photo.analysis&&!photo.failed&&!item.offline?<Busy>正在识别人脸</Busy>:<p>当前照片未识别到可分组的人脸。</p>}</div>
    <footer><Button className="primary" onClick={close}>关闭</Button></footer>
  </Dialog>
  return <Dialog title="人物分组" close={close} className="face-groups">
    <div className="groups-main">
      <div className="groups-preview">
        <button className="groups-photo" disabled={!canCompare} aria-label="按住照片查看分组前效果" {...compare}>
          <img alt={showBefore?"分组前":"分组效果预览"} src={display}/>
        </button>
        <div className="groups-status row" aria-live="polite">
          {proof.pending?<Busy>正在更新预览</Busy>:proof.error?<><span className="failure" title={proof.error}>预览失败</span><Button onClick={proof.retry}>重试</Button></>:<span>{showBefore?"分组前":count?"分组后":"当前效果"}</span>}
          <span className="fill"/>
          <Button icon={Eye} disabled={!canCompare} className="compare-group" active={!!showBefore} {...compare}>按住对比</Button>
        </div>
      </div>
      <div className="groups-sidebar scroll">
        <h3 className="row"><Users size={17}/>已识别 {faces.length} 人</h3>
        <p className="hint">{assign?"请指定属于「"+assign+"」的人物。":"分组由本机估计，可手动更正。"}选择「未指定」可停用该人的自动分组。</p>
        <div className="group-list">
          {faces.map((f,i)=><div key={i} className={"group-person row"+(focus===i?" selected":"")}>
            <button className="row" aria-pressed={focus===i} onClick={()=>select(i)}>
              <img className="person" src={f.thumb} alt=""/>人物 {i+1}
            </button>
            <select aria-label={"人物 "+(i+1)+" 分组"} className="dark-select" value={draft[i]||""} onFocus={()=>select(i)} onChange={e=>set(i,e.target.value)}>
              <option value="">未指定</option>{options.map(g=><option key={g}>{g}</option>)}
            </select>
          </div>)}
        </div>
        <Changes params={base} index={focus} from={initial[focus]} to={draft[focus]}/>
      </div>
    </div>
    <footer>
      <Button icon={ArrowCounterClockwise} disabled={!count} onClick={()=>{update({});hold(false)}}>还原分组</Button>
      <span className="fill"/>
      <Button onClick={close}>取消</Button>
      <Button className="primary" disabled={!!assign&&!optionsSet} onClick={done}>完成</Button>
    </footer>
  </Dialog>
}
