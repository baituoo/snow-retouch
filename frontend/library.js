import {useCallback, useEffect, useRef, useState} from "react"
import {call, readSaved} from "./bridge"
import {editedRow} from "./effects"
import {upgradePortrait} from "./parameters"
import {useRangeGesture} from "./rangeGesture"

export const emptyDoc = {id:null,name:"",items:[],active:null,ids:[]}
export const uid = () => crypto.randomUUID()
export const stem = name => name.replace(/\.[^.]+$/,"")
const currentFile = doc => doc.items.find(row=>row.id===doc.active)
const normalize = path=>path.toLowerCase().replaceAll("/","\\")
export const lastPart = path=>path.split(/[\\/]/).pop()
const emptyHistory = () => ({undo:[],redo:[]})

export function useLibrary(notify) {
  const [doc,setDoc]=useState(emptyDoc)
  const [projects,setProjects]=useState([])
  const [config,setConfig]=useState(null)
  const [startup,setStartup]=useState("正在打开项目库")
  const [loading,setLoading]=useState("")
  const [saving,setSaving]=useState(false)
  const [saveError,setSaveError]=useState("")
  const state=useRef(emptyDoc)
  const history=useRef(emptyHistory())
  const pending=useRef(0)
  const busy=useRef(false)
  const cancelled=useRef(false)
  const queue=useRef(new Set())
  const failed=useRef([])
  const buffered=useRef(null)
  const range=useRangeGesture(drainRange)
  const refresh=useCallback(async()=>{
    const list=await call("projects")
    setProjects(list)
    return list
  },[])

  function send(data) {
    setSaving(true)
    pending.current++
    const task=call("saveProject",data).catch(err=>{
      failed.current.push(data)
      setSaveError(err.message)
      notify("未能保存项目，"+err.message)
    }).finally(()=>{
      queue.current.delete(task)
      if(!--pending.current&&!buffered.current)setSaving(false)
    })
    queue.current.add(task)
    return task
  }
  function drainRange(){
    const next=buffered.current
    if(!next)return
    clearTimeout(next.timer)
    buffered.current=null
    send(next.data)
  }
  function save(data,group){
    // A range edit supplies a complete replacement of the same photo row.
    // Never coalesce structural edits, thumbnails or writes across projects.
    const row=data.changes[0],prev=buffered.current
    const slider=group&&range.current!==null&&!data.removed.length&&
      data.changes.length===1&&row.id===data.active&&row.thumb===undefined
    if(prev&&(!slider||prev.data.project!==data.project||prev.data.active!==data.active||prev.group!==group))drainRange()
    if(!slider)return send(data)
    if(buffered.current)buffered.current.data=data
    else{
      setSaving(true)
      // Periodic checkpoint for a very long drag, even if pointerup is lost.
      buffered.current={data,group,timer:setTimeout(drainRange,700)}
    }
  }
  async function flush() {
    drainRange()
    await Promise.all([...queue.current])
    if(failed.current.length)throw new Error("请先重试保存项目，避免丢失调整")
  }
  function retry() {
    drainRange()
    const errors=failed.current.splice(0)
    setSaveError("")
    if(!errors.length)return
    const data=state.current
    // A later change may have superseded a failed write. Retry current values only.
    const ids=new Set(errors.flatMap(e=>[...e.removed,...e.changes.map(row=>row.id)]))
    const changes=data.items.filter(row=>ids.has(row.id))
    for(const row of changes)ids.delete(row.id)
    send({project:data.id,active:data.active,changes,removed:[...ids]})
  }
  function put(next) {
    state.current=next
    setDoc(next)
  }
  function switchDoc(next) {
    history.current=emptyHistory()
    put(next)
  }
  function update(next,label=null,group=null) {
    const prev=state.current
    if(!next.id||prev.id!==next.id)return
    const oldRows=new Map(prev.items.map(r=>[r.id,r]))
    const changes=[],undo=[]
    for(const row of next.items){
      const old=oldRows.get(row.id)
      if(row!==old){
        changes.push(old?.thumb===row.thumb?{...row,thumb:undefined}:row)
        undo.push({id:row.id,before:old,after:row})
      }
      oldRows.delete(row.id)
    }
    for(const [id,row] of oldRows)undo.push({id,before:row})
    if(label && undo.length){
      const h=history.current
      const last=h.undo.at(-1)
      const now=Date.now()
      const token=group && group+"|"+undo.map(r=>r.id).join("|")
      if(token && last?.token===token && now-last.time<700){
        last.changes.forEach((r,i)=>r.after=undo[i].after)
        last.time=now
        last.label=label
      }else {
        h.undo.push({label,token,time:now,changes:undo,oldActive:prev.active,newActive:next.active})
        if(h.undo.length>100)h.undo.shift()
      }
      h.redo=[]
    }
    put(next)
    if(undo.length||prev.active!==next.active){
      save({project:next.id,active:next.active,changes,removed:[...oldRows.keys()]},group)
    }
  }
  function travel(direction,global=false,until=null) {
    const prev=state.current,h=history.current
    const from=h[direction], to=h[direction==="undo"?"redo":"undo"]
    const rows=new Map(prev.items.map(r=>[r.id,r]))
    let active=prev.active, changed=false
    for(let i=from.length-1;i>=0;i--){
      const cmd=from[i]
      const structural=cmd.changes.some(r=>!r.before||!r.after)
      const applied=(global||structural)?cmd.changes:cmd.changes.filter(r=>r.id===prev.active)
      if(!applied.length)continue
      if(applied.length===cmd.changes.length)from.splice(i,1)
      else from[i]={...cmd,token:null,changes:cmd.changes.filter(r=>r.id!==prev.active)}
      to.push({...cmd,token:null,changes:applied})
      for(const change of applied) {
        const next=direction==="undo"?change.before:change.after
        if(next) {
          const current=rows.get(change.id)
          const keep=current&&current.modified===next.modified
          rows.set(change.id,keep?{...next,quality:current.quality,done:current.done&&next.params===current.params}:next)
        } else rows.delete(change.id)
      }
      if(structural)active=direction==="undo"?cmd.oldActive:cmd.newActive
      changed=true
      if(!until || cmd===until)break
    }
    if(!changed){notify(direction==="undo"?"没有可撤销的调整":"没有可重做的调整");return}
    const items=[...rows.values()].sort((a,b)=>a.position-b.position)
    if(!rows.has(active))active=items[0]?.id??null
    const ids=prev.ids.filter(id=>rows.has(id))
    if(active&&!ids.includes(active))ids.unshift(active)
    if(from.length)from.at(-1).token=null
    update({...prev,items,active,ids})
  }
  function amend(ids,mapper,label,group) {
    const data=state.current, chosen=new Set(ids)
    const items=data.items.map(r=>chosen.has(r.id)?mapper(r):r)
    update({...data,items},label,group)
  }
  function edit(value,group,label="调整参数",reference) {
    const data=state.current
    if(!data.active)return
    amend([data.active],row=>{
      const params=typeof value==="function"?value(row.params):{...row.params,...value}
      return editedRow(row,params,reference)
    },label,group)
  }
  function select(ids,active) {
    const prev=state.current
    if(prev.active===active&&prev.ids.length===ids.length&&ids.every((id,i)=>prev.ids[i]===id))return
    update({...prev,ids,active:active??null})
  }
  function remove(ids) {
    const data=state.current, picked=new Set(ids)
    if(!picked.size)return
    const index=data.items.findIndex(r=>r.id===data.active)
    const items=data.items.filter(r=>!picked.has(r.id))
    const active=(!picked.has(data.active)&&data.active)||items[Math.min(index,items.length-1)]?.id||null
    update({...data,items,active,ids:active?[active]:[]},"移除照片")
    notify("已移出项目，原文件保留，可撤销")
  }
  function duplicate(row) {
    const data=state.current
    const name=stem(row.name)+" 副本"+row.name.slice(stem(row.name).length)
    const copy={...row,id:uid(),name,done:false,position:(data.items.at(-1)?.position??-1)+1}
    update({...data,items:[...data.items,copy],active:copy.id,ids:[copy.id]},"创建副本")
    notify("已创建独立调整的虚拟副本")
  }
  async function relink(row) {
    const [path]=await call("pickReference")
    if(!path)return
    const fresh=await call("thumb",{path})
    const data=state.current
    if(!data.items.some(r=>r.id===row.id))return
    amend([row.id],r=>({...r,...fresh,quality:null,offline:"",done:false}),"重新链接")
    notify("已重新链接并保留调整参数")
  }
  async function load(id) {
    await flush()
    const next=await call("loadProject",{project:id})
    for(const row of next.items)row.params=upgradePortrait(row.params)
    switchDoc(next)
    return next
  }
  async function create(name,rows=[]) {
    await flush()
    const project=await call("createProject",{name,rows})
    return load(project)
  }
  async function change(ids,action,name) {
    await flush()
    setProjects(await call("changeProjects",{ids,action,name}))
    if(ids.includes(state.current.id)){
      if(action==="rename")put({...state.current,name})
      else if(action==="trash"||action==="purge")switchDoc(emptyDoc)
    }
  }
  async function importFiles(paths,{fresh=false,recursive=false,auto=false,quiet=false,first}={}) {
    if(!paths?.length||busy.current)return
    busy.current=true
    cancelled.current=false
    const errors=[]
    let count=0
    try{
      const incoming=await call("scan",{paths,recursive})
      const existing=new Map((fresh?[]:state.current.items).map(r=>[normalize(r.path),r.id]))
      const files=incoming.filter(p=>!existing.has(normalize(p)))
      if(!files.length){
        if(incoming.length){
          const id=existing.get(normalize(incoming[0]))
          select([id],id)
          if(!quiet)notify("照片已在项目中，已定位")
        }else if(!quiet)notify("未找到支持的照片")
        return
      }
      const defaultName=(paths.length===1&&normalize(paths[0])!==normalize(files[0])?lastPart(paths[0]):stem(lastPart(files[0])))||"新项目"
      for(const [index,path] of files.entries()){
        if(cancelled.current)break
        setLoading("导入 "+(index+1)+" / "+files.length)
        let info
        try{info=await call("thumb",{path})}catch(error){errors.push(lastPart(path)+" · "+error.message);continue}
        if(cancelled.current)break
        const data=state.current
        const isNew=!count&&(fresh||!data.id)
        const row={...info,id:uid(),params:auto?config.defaults:{},edited:auto,position:isNew?0:(data.items.at(-1)?.position??-1)+1}
        if(isNew)await create(defaultName,[row])
        else {
          const active=count?data.active:row.id
          update({...data,items:[...data.items,row],active,ids:count?data.ids:[active]})
        }
        if(!count)first?.(state.current)
        count++
      }
      if(errors.length)notify(errors.length+" 张未能导入，"+errors[0])
      else if(!quiet)notify((cancelled.current?"已停止，保留 ":"已导入 ")+count+" 张照片")
      return count
    }finally{
      busy.current=false
      setLoading("")
    }
  }
  async function init() {
    setStartup("正在打开项目库")
    try{
      const settings=await call("init")
      const result=await call("library",{previous:readSaved("snow.session",null)})
      setProjects(result)
      setConfig(settings)
      setStartup("")
    }catch(err){setStartup(err.message)}
  }
  useEffect(()=>{init()},[])
  return {doc,state,projects,config,loading,startup,init,history:history.current,saving,saveError,retry,flush,
    refresh,load,create,change,importFiles,cancel:()=>cancelled.current=true,busy,edit,amend,select,remove,duplicate,travel,relink}
}
