import {maskRows,codeMap,family} from "./localMasks"
import {selectionData,numericReference} from "./selectionIO"
import {TRANSFER,syncParams,zoneKeys} from "./parameters"

export const LOCAL="局部调色"
export const COLOR=TRANSFER[1]
export const POST=TRANSFER[4]
export const MAX_MASKS=64

// A preset may define a pair of complementary masks or an ordered stack of
// adjustments. A local-only transfer takes their current values, not the
// recipe's exposure meter, filter or AI strength tracks.
export function transferRows(params){
  return maskRows(params).map(row=>{
    const parts=row.selection.components
    const painted=parts.some(c=>c.type==="brush"||c.strokes?.length)
    const selection=selectionData(row.selection)
    let category=row.category
    if(!row.custom&&row.parts.length>1){
      const families=new Set(row.parts.map(k=>family(codeMap[Math.abs(k)])))
      if(families.size===1)category=[...families][0]
    }
    return {...row,selection,category,painted,individual:parts.some(c=>c.person>=0)}
  })
}

// Never drop just the brush from a mixed add/subtract mask. Doing so could
// expose a face or the sky to a correction that was deliberately masked out.
export function transferPlan(rows,groups,{paint=false,mode="append",excluded=[],replacePreset=false}={},postRows=[]){
  const color=groups.includes(COLOR)
  const local=groups.includes(LOCAL)
  const candidates=local?rows.filter(r=>r.custom||!color):[]
  const usable=r=>r.selection&&(paint||!r.painted)
  const permitted=candidates.filter(usable)
  const selected=permitted.filter(r=>!excluded.includes(r.id))
  const linked=color?rows.filter(r=>!r.custom):[]
  const skip=linked.filter(r=>!usable(r)).map(r=>r.id)
  const post=groups.includes(POST)?postRows:[]
  const postSkip=post.filter(r=>!usable(r)).map(r=>r.index)
  const affected=[...candidates,...linked,...post]
  return {color,local,candidates,permitted,selected,linked,skip,mode,paint,post,postSkip,
    replacePreset:local&&!color&&mode==="replace"&&replacePreset,
    painted:affected.filter(r=>r.painted&&r.selection).length,
    unfinished:affected.filter(r=>!r.selection).length,
    individual:selected.some(r=>r.individual)}
}

export function transferProblem(plan,targets=[]){
  if(!plan.local)return ""
  if(!plan.selected.length)return plan.permitted.length?"请至少选中一个蒙版。":
    plan.candidates.some(r=>r.selection&&r.painted)?"没有可直接使用的蒙版。可勾选「包含手动画笔」。":"没有可用的蒙版，请先完成选区。"
  const count=plan.selected.length
  if(count>MAX_MASKS)return "每张照片最多可有 64 个自建蒙版，请减少选择。"
  if(plan.mode==="append"){
    const blocked=targets.filter(t=>(t.params.masks?.length||0)+count>MAX_MASKS)
    if(blocked.length)return "叠加后有 "+blocked.length+" 张照片会超过 64 个自建蒙版，请减少选择或改用替换。"
  }
  return ""
}

function withoutSkipped(params,ids){
  if(!ids.length)return params
  const out={...params}
  if(out.toneLayers){
    out.toneLayers=out.toneLayers.filter((_,i)=>!ids.includes("layer:"+i))
    if(!out.toneLayers.length)delete out.toneLayers
  }
  for(const key of ["toneZones","zoneOrder","fixedZones"]){
    if(!out[key])continue
    const keep=Object.entries(out[key]).filter(([id])=>!ids.includes(id))
    if(keep.length)out[key]=Object.fromEntries(keep)
    else delete out[key]
  }
  return out
}

function uniqueName(label,names){
  const base=label.trim().slice(0,40)||"自定义"
  let name=base
  for(let n=2;names.has(name);n++){
    const suffix="-"+n
    name=base.slice(0,40-suffix.length)+suffix
  }
  names.add(name)
  return name
}

export function transferParams(source,target,groups,plan){
  if(!plan)return syncParams(source,target,groups)
  const out=syncParams(withoutSkipped(source,plan.skip),target,groups.filter(g=>g!==LOCAL))
  if(plan.post.length){
    const selected=source.postMasks.filter((_,i)=>!plan.postSkip.includes(i))
    if(selected.length)out.postMasks=structuredClone(selected)
    else if(target.postMasks)out.postMasks=target.postMasks
    else delete out.postMasks
  }
  if(!plan.local||!plan.selected.length)return out
  if(plan.replacePreset){
    for(const key of ["toneZones","zoneOrder","toneLayers","fixedZones"])delete out[key]
  }
  const kept=plan.mode==="append"?target.masks||[]:[]
  if(kept.length+plan.selected.length>MAX_MASKS)throw new RangeError("自建蒙版数量超过 64 个")
  const names=new Set(maskRows({...out,masks:kept}).map(m=>m.name))
  // The floating list shows the newest mask first. Preserve the original
  // order of composition when converting the selected entries to local masks.
  const added=plan.selected.slice().reverse().map(r=>{
    const values=Object.fromEntries(Object.entries(r.values).filter(([k])=>zoneKeys.has(k)))
    if("reference" in values){
      const reference=numericReference(values.reference)
      if(reference)values.reference=reference
      else {delete values.reference;delete values.match}
    }
    const entry={...values,...r.selection,active:r.values.active!==false,custom:r.category==="custom",
      name:uniqueName(r.name,names),id:crypto.randomUUID()}
    return structuredClone(entry)
  })
  return {...out,masks:[...kept,...added]}
}

export function pasteEffects(source,target){
  // Quick paste has no confirmation dialog. Use the safe defaults of Sync.
  const plan=transferPlan(transferRows(source),TRANSFER,{},transferRows({masks:source.postMasks}))
  return transferParams(source,target,TRANSFER,plan)
}
