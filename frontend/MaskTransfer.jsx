import React,{useMemo,useState} from "react"
import {CaretRight,Stack,PaintBrush,EyeSlash,Check,Minus} from "@phosphor-icons/react"
import {Tick} from "./shared"
import {Segments} from "./Controls"
import {titles} from "./localMasks"
import {LOCAL,COLOR,POST,transferRows,transferPlan,transferProblem} from "./transferLogic"
import {GROUPS,TRANSFER,PRESET_FIELDS} from "./parameters"
import "./maskTransfer.css"

export function useTransfer(item,local,targets,post=false){
  const saving=!targets
  const rows=useMemo(()=>transferRows(item.params),[item.params])
  const postRows=useMemo(()=>transferRows({masks:item.params.postMasks}),[item.params.postMasks])
  const own=rows.some(r=>r.custom)
  const [groups,setGroups]=useState(()=>post?[POST]:local?rows.length?saving&&own?PRESET_FIELDS:[LOCAL]:[]:TRANSFER)
  const [settings,set]=useState({mode:saving?"replace":"append",paint:false,excluded:[]})
  const options=saving?rows.length?PRESET_FIELDS:TRANSFER:Object.keys(GROUPS)
  const plan=transferPlan(rows,groups,settings,postRows)
  const problem=transferProblem(plan,targets)
  const change=patch=>set(old=>({...old,...patch}))
  function toggle(group){
    const on=groups.includes(group)
    let fields=on?groups.filter(g=>g!==group):[...groups,group]
    // When all the available masks belong to the preset, choose whether
    // to send its full colour settings or just the selected regions.
    if(!on&&!own&&[LOCAL,COLOR].includes(group))fields=fields.filter(g=>g!==(group===LOCAL?COLOR:LOCAL))
    setGroups(fields)
  }
  function choose(list){
    const ids=list.map(v=>v.id)
    const all=ids.every(id=>!settings.excluded.includes(id))
    change({excluded:all?[...settings.excluded,...ids]:settings.excluded.filter(id=>!ids.includes(id))})
  }
  return {groups,rows,saving,settings,plan,targets,options,toggle,choose,change,problem,local,
    onlyLocal:()=>setGroups([LOCAL]),defaults:()=>setGroups(TRANSFER),valid:!!groups.length&&!problem}
}

function MaskCheck({label,selected,all,onClick,disabled=false,children}){
  const state=selected>0&&selected===all?true:selected?"mixed":false
  return <button type="button" role="checkbox" aria-label={label} aria-checked={state} className="mask-check"
    disabled={disabled} onClick={onClick}>
    <i>{state===true?<Check size={12} weight="bold"/>:state==="mixed"?<Minus size={11} weight="bold"/>:null}</i>
    {children}
  </button>
}

function MaskFamily({id,title,scope}){
  const {plan,choose}=scope
  const [collapsed,fold]=useState(false)
  const rows=plan.candidates.filter(r=>r.category===id)
  if(!rows.length)return null
  const permitted=rows.filter(r=>plan.permitted.includes(r))
  const selected=permitted.filter(r=>plan.selected.includes(r)).length
  return <div className="transfer-family">
    <div className="row">
      <button className="fold-transfer" type="button" aria-expanded={!collapsed} aria-label={(collapsed?"展开":"折叠")+title+"蒙版"}
        onClick={()=>fold(!collapsed)}><CaretRight size={11} weight="fill"/></button>
      <MaskCheck label={title+"蒙版"} selected={selected} all={permitted.length} onClick={()=>choose(permitted)}
        disabled={!permitted.length}>{title}<small>{selected} / {rows.length}</small></MaskCheck>
    </div>
    {!collapsed&&rows.map(row=>{
      const enabled=permitted.includes(row)
      return <MaskCheck key={row.id} label={row.name} selected={Number(plan.selected.includes(row))} all={1}
        disabled={!enabled} onClick={()=>choose([row])}>
        <span className="ellipsis" title={row.name}>{row.name}</span>
        {!row.custom&&<em>预设</em>}
        {row.values.active===false&&<EyeSlash size={13} aria-label="已暂停"/>}
        {row.painted&&<PaintBrush size={13} aria-label="含画笔"/>}
        {!enabled&&<small>{row.selection?"已跳过":"未完成"}</small>}
      </MaskCheck>
    })}
  </div>
}

function BrushOption({scope}){
  const {change,plan}=scope
  return <div className="transfer-paint">
    <Tick checked={plan.paint} onClick={()=>change({paint:!plan.paint})}>包含手动画笔</Tick>
    <p>{plan.paint?"画笔按画面比例复制，请检查落点。":"跳过 "+plan.painted+" 个含画笔的蒙版，保留加减选区的完整性。"}</p>
  </div>
}

export function TransferGroups({scope}){
  const {groups,rows,plan,options,toggle,onlyLocal,defaults,saving}=scope
  return <>
    <div className="row transfer-heading">调整项目
      <span className="fill"/>
      {!!rows.length&&<button type="button" onClick={onlyLocal}>仅局部</button>}
      <button type="button" onClick={defaults}>恢复默认</button>
    </div>
    <div className="choices">{options.map(g=>
      <Tick key={g} disabled={g===LOCAL&&!rows.length} checked={groups.includes(g)} onClick={()=>toggle(g)}>{g}</Tick>)}</div>
    {scope.local&&!rows.length&&<p className="hint">当前没有局部蒙版。可先创建蒙版，或手动选择其他调整项目。</p>}
    {plan.color&&!!plan.linked.length&&<p className="hint transfer-linked">
      光影与色彩包含 {plan.linked.length-plan.skip.length} 个预设蒙版。只要部分蒙版时，请选「仅局部」。
    </p>}
    {!!plan.post.length&&<p className="hint transfer-linked">
      后期调色包含全图调整和 {plan.post.length-plan.postSkip.length} 个局部蒙版。{plan.post.length>plan.postSkip.length?"应用时会替换原有后调色蒙版。":"跳过的蒙版不会覆盖目标选区。"}
    </p>}
    {!plan.local&&!!plan.painted&&<BrushOption scope={scope}/>}
    {!plan.local&&!!plan.unfinished&&<p className="hint">{plan.unfinished} 个未完成的选区会被跳过。</p>}
    {!saving&&groups.includes(TRANSFER[0])&&<p className="hint">人像精修会覆盖目标照片的单人调整。手动修复笔触留在原图。</p>}
  </>
}

export function TransferMasks({scope}){
  const {plan,targets,saving,change,choose,problem}=scope
  if(!plan.local)return null
  const {selected,permitted,mode}=plan
  const count=targets?.filter(t=>t.params.masks?.length).length||0
  const linked=!saving&&!plan.color&&mode==="replace"?targets.filter(t=>t.params.toneLayers?.length||Object.keys(t.params.toneZones||{}).length).length:0
  return <section className="transfer-masks" aria-label="局部蒙版设置">
    <div className="row transfer-heading"><Stack size={16}/>局部调色<span className="fill"/>
      <small>已选 {selected.length} 个</small>
      <button disabled={!permitted.length} type="button" onClick={()=>choose(permitted)}>{selected.length===permitted.length&&permitted.length?"全不选":"全选"}</button>
    </div>
    {!saving&&<Segments options={[["append","叠加"],["replace","替换"]]} value={mode} change={mode=>change({mode})}/>}
    <p className={"hint"+(count&&mode==="replace"?" transfer-warning":"")}>
      {saving?"应用预设时替换目标照片的自建蒙版。":mode==="append"?"保留已有自建蒙版，在上方添加所选蒙版。":
        plan.replacePreset?"将替换全部自建和预设蒙版，保留全图调色。":
        count?"将替换 "+count+" 张照片的全部自建蒙版。":"所选蒙版将替换目标照片的自建蒙版。"}
    </p>
    {!!linked&&<Tick checked={plan.replacePreset} onClick={()=>change({replacePreset:!plan.replacePreset})}>
      同时替换预设蒙版（{linked} 张）
    </Tick>}
    <div className="transfer-tree scroll">{Object.entries(titles).map(([id,title])=>
      <MaskFamily key={id} {...{id,title,scope}}/>)}</div>
    {!!plan.painted&&<BrushOption scope={scope}/>}
    {plan.unfinished>0&&<p className="hint">{plan.unfinished} 个未完成的选区会被跳过。</p>}
    {problem?<p className="transfer-warning hint" role="alert">{problem}</p>:
      <p className="hint">{plan.individual?"单人按人物序号匹配，换图后请核对。":"主体、宠物与背景会在目标照片上重新识别。"}
      {selected.some(r=>!r.custom)?"所选预设区域按当前数值转为自建蒙版。":""}</p>}
  </section>
}
