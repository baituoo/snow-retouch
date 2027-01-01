import React,{useState} from "react"
import {Plus,Trash,Eye,EyeSlash,ArrowCounterClockwise} from "@phosphor-icons/react"
import {Button,Range,Tick,Section} from "./shared"
import {Group,MaskToggle,Segments} from "./Controls"
import {names,choices,createMask,titles} from "./localMasks"
import {postRows} from "./parameters"
import {MAX_MASKS,transferRows} from "./transferLogic"
import "./postPanel.css"

const scopes=[["all","全图调整"],["local","局部调整"]]
const quick=["subject","skin","background"]

function Sources({params,add}){
  const rows=transferRows(params).filter(row=>row.selection)
  const [source,choose]=useState("")
  const fresh=key=>add(createMask(key))
  function create(){
    choose("")
    if(!source.startsWith("@"))return fresh(source)
    const row=rows.find(v=>v.id===source.slice(1))
    if(row)add({...structuredClone(row.selection),name:row.name,id:crypto.randomUUID(),active:true,custom:true})
  }
  return <div className="post-add">
    <div className="post-quick">{quick.map(key=>
      <button key={key} type="button" onClick={()=>fresh(key)}><Plus size={11}/>{names[key]}</button>)}</div>
    <div className="row">
      <select className="dark-select" aria-label="后调色选区来源" value={source} onChange={e=>choose(e.target.value)}>
        <option value="" disabled>{rows.length?"更多区域或复用已有蒙版":"更多区域"}</option>
        {!!rows.length&&<optgroup label="已有蒙版 · 仅复制选区">{rows.map(row=>
          <option key={row.id} value={"@"+row.id}>{row.name}</option>)}</optgroup>}
        {Object.entries(choices).map(([id,list])=>
          <optgroup label={titles[id]} key={id}>{list.map(key=><option key={key} value={key}>{names[key]}</option>)}</optgroup>)}
      </select>
      <Button title="添加后调色蒙版" onClick={create} disabled={!source} icon={Plus} className="icon small"/>
    </div>
  </div>
}

export function PostPanel({x,children}){
  const params=x.item?.params||{},list=params.postMasks||[]
  const [tab,setTab]=useState("all")
  const [id,choose]=useState(null)
  const local=tab==="local"
  const selected=list.find(r=>r.id===id)||list.at(-1)
  const index=list.indexOf(selected)
  const values=local?selected:params
  function switchTo(next){
    if(next!==tab){setTab(next);x.showMask(null)}
  }
  function focus(row){
    choose(row.id)
    if(x.mask)x.showMask("post:"+list.indexOf(row))
  }
  function add(row){
    if(list.length>=MAX_MASKS)return x.notify("每张照片最多可有 64 个后调色蒙版")
    const used=new Set(list.map(m=>m.name)),base=row.name
    for(let i=2;used.has(row.name);i++){
      const suffix="-"+i
      row.name=base.slice(0,40-suffix.length)+suffix
    }
    x.edit({postMasks:[...list,row]},null,"后调色 · 新建"+row.name)
    choose(row.id)
    if(x.mask)x.showMask("post:"+list.length)
  }
  function remove(){
    const next=list.filter(r=>r.id!==selected.id)
    x.showMask(null);choose(next[Math.min(index,next.length-1)]?.id||null)
    x.edit(p=>{
      const out={...p}
      if(next.length)out.postMasks=next
      else delete out.postMasks
      return out
    },null,"后调色 · 删除"+selected.name)
  }
  function apply(changes,group,label){
    const key=local?selected.id:"all"
    x.edit(p=>local?{...p,postMasks:(p.postMasks||[]).map(r=>r.id===key?{...r,...changes}:r)}:{...p,...changes},
      group?"post-"+key+"-"+group:null,"后调色 · "+(local?selected.name+" · ":"")+(label||"调整"))
  }
  function fine(changes,group,label){
    apply({postFine:{...values.postFine,...changes}},group,label||"调整颜色")
  }
  function reset(){
    apply({...Object.fromEntries(postRows.map(([key])=>[key,0])),postFine:null},null,"重置本层调色")
  }
  return <div className="post-panel">
    <div className="post-head">
      <Segments options={scopes} value={tab} change={switchTo}/>
      {local&&<>
        <Sources {...{params,add}}/>
        <div className="post-list scroll">{list.slice().reverse().map(row=>
          <div key={row.id} className={"post-entry row"+(selected===row?" chosen":"")}>
            <button className="ellipsis" type="button" aria-pressed={row===selected} title={row.name}
              onClick={()=>focus(row)}>{row.name}</button>
            <Button icon={row.active===false?EyeSlash:Eye} className="icon small" title={(row.active===false?"启用":"暂停")+row.name+"后调色"}
              onClick={()=>x.edit({postMasks:list.map(v=>v===row?{...v,active:v.active===false}:v)},null,"后调色 · "+(row.active===false?"启用":"暂停")+row.name)}/>
          </div>)}</div>
        {!list.length&&<p className="hint">选择上方区域开始调整。复用已有蒙版时，只复制选区，保留原有调色。</p>}
      </>}
    </div>
    {local&&selected&&<Section title="蒙版调整" extra={<>
      <MaskToggle x={x} name={"post:"+index}/>
      <Button icon={ArrowCounterClockwise} className="icon small" title="重置本层调色" onClick={reset}/>
      <Button icon={Trash} className="icon small" title="删除后调色蒙版" onClick={remove}/>
    </>}>
      <div className="controls-card post-selection">
        <Tick checked={!!selected.invert} onClick={()=>apply({invert:!selected.invert},null,"反选")}>反选</Tick>
        <Range label="不透明度" format="percent" start={100} value={selected.opacity} onChange={opacity=>apply({opacity},"opacity","不透明度")}/>
        <Range label="羽化" value={selected.feather} onChange={feather=>apply({feather},"feather","羽化")}/>
      </div>
    </Section>}
    {values&&<fieldset key={local?selected.id:"all"} className="tone-body" disabled={local&&selected.active===false}>
      <Group title="影调" rows={postRows.slice(0,6)} values={values} apply={apply}/>
      <Group title="色彩" rows={postRows.slice(6)} values={values} apply={apply}/>
      {children(values.postFine||{},fine)}
    </fieldset>}
  </div>
}
