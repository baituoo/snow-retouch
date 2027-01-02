import {expandPairs,mergeFace,pairedNames} from "./faceSchema"
import {GROUPS,PERSON,TRANSFER,PRESET_FIELDS,syncParams,withFace,colorRows,parentOf,portraitStart,sceneStart,perspectiveRows} from "./parameters"
import recipes from "./recipes.json"
import catalog from "../app/preset_catalog.json"
import lookGroups from "../app/look_catalog.json"
import cameraControls from "../app/camera_controls.json"
import {measuredAt} from "./aiAmount"
import {transferParams} from "./transferLogic"
import {builtInSky} from "./imageSchema"

const [portrait,color,back,clothes,post]=TRANSFER
const geometry=new Set(["lens",...perspectiveRows.map(row=>row[0])])
const faceKeys=new Set([...PERSON,"lipSwatch","cheekSwatch","browSwatch"])
export const filmNames=new Map(Object.values(recipes.looks).flat().map(([id,name])=>[id,name]))
export const studyEdition=!!recipes.study
export const sourceNames={local:"原版参数",pending:"待读取",custom:"我的预设",external:"外部导入"}
export const channelNames=[["all","全部"],["portrait","仅人像"],["color","仅色彩"]]
export const tagNames={1:"人像",2:"色彩",3:"AI 色彩",4:"组合"}
export const presetTypes=[["","全部预设"],["1","人像预设"],["2","色彩预设"],studyEdition?["metered","自动测光"]:["3","AI色彩预设"],["4","组合预设"]]
export {lookGroups}
const lookRows=Object.values(lookGroups).flat()
const cameras=Object.fromEntries(lookRows.filter(r=>r.cameraNo).map(r=>[r.cameraNo,r]))
export const cameraNames=Object.fromEntries(Object.values(cameras).map(r=>[r.cameraNo,r.name]))
const aiNames=Object.fromEntries(lookRows.filter(r=>r.lookNo).map(r=>[r.lookNo,r.name]))
export const lookName=p=>p.cameraLook?cameraNames[p.cameraLook]||"相机模拟":p.aiLook?aiNames[p.aiLook]||"AI 调色 "+String(p.aiLook).padStart(2,"0"):"无"
export const basisText=r=>r.basis==="matched"?"原片缓存":r.basis==="sample"?"样本 "+String(r.sampleIndex).padStart(2,"0"):r.basis==="estimated"?"随图估算":r.basis==="aggregate"?"离线估算":"样本中值"
export const gallery=Object.fromEntries(Object.entries(catalog).map(([name,rows])=>[name,rows.map(row=>({
  ...row,id:"paired/"+row.name,kind:"pending",params:{},missing:true
}))]))

// Do not guess from an AI style id, another preset in the group, or its name.
// Rows without a verified pair remain discoverable and cannot mutate the image.
export function withMeasuredPresets(local=[]){
  const matches=new Map()
  for(const item of local){
    if(!item.params||item.verified?.length!==1)continue
    const label=item.verified[0]
    const prior=matches.get(label)
    matches.set(label,prior!==undefined&&prior?.key!==item.key?null:item)
  }
  return Object.fromEntries(Object.entries(gallery).map(([section,rows])=>[section,rows.map(r=>{
    const measured=matches.get(r.name)
    if(!measured||measured.tag!=null&&measured.tag!==r.tag)return r
    return {...measured,...r,params:measured.params,kind:"local",missing:false}
  })]))
}

export function applicable(recipe,channel){
  let fields=recipe.fields||PRESET_FIELDS.filter(group=>GROUPS[group].some(k=>recipe.params?.[k]!=null))
  if(recipe.tag===1)fields=[portrait]
  if(recipe.tag===2||recipe.tag===3)fields=[color]
  if(recipe.tag===4){
    fields=[portrait,color]
    for(const g of [back,clothes])if(GROUPS[g].some(k=>recipe.params[k]!=null))fields.push(g)
    if(GROUPS[post].some(k=>recipe.params[k]!=null))fields.push(post)
  }
  return fields.filter(g=>channel==="all"||(channel==="portrait"?g===portrait:g===color||g===post||g==="局部调色"))
}

function blendPointCurve(old={},next={},t){
  function sample(points,x){
    if(!points?.length)return x
    const right=points.findIndex(pt=>pt[0]>=x)
    if(right<0)return points.at(-1)[1]
    if(!right)return points[0][1]
    const [x1,y1]=points[right-1],[x2,y2]=points[right]
    return y1+(y2-y1)*(x-x1)/Math.max(1,x2-x1)
  }
  return Object.fromEntries(keysOf(old,next).map(k=>{
    const first=Math.round((old[k]?.[0]?.[0]??0)*(1-t)+(next[k]?.[0]?.[0]??0)*t)
    const last=Math.round((old[k]?.at(-1)?.[0]??255)*(1-t)+(next[k]?.at(-1)?.[0]??255)*t)
    const inner=[...(old[k]||[]).slice(1,-1),...(next[k]||[]).slice(1,-1)].map(p=>p[0]).filter(x=>first<x&&x<last)
    const xs=[...new Set([first,...inner,last])].sort((a,b)=>a-b)
    return [k,xs.map(x=>[x,Math.round(sample(old[k],x)*(1-t)+sample(next[k],x)*t)])]
  }))
}
function keysOf(a,b){
  return [...new Set([...Object.keys(a||{}),...Object.keys(b||{})])]
}
const colorDefaults=Object.fromEntries(colorRows.flatMap(g=>g[1]).map(([key,,,,,,start=0])=>[key,start]))
const colorBounds=Object.fromEntries(colorRows.flatMap(g=>g[1]).map(([key,,min=0,max=100])=>[key,[min,max]]))
const clamp=(v,lo,hi)=>Math.min(hi,Math.max(lo,v))
function amplify(v,t,key="",owner=""){
  if(["selection","components","reference","sample"].includes(key))return v
  if(key==="curves"){
    return Object.fromEntries(Object.entries(v).map(([c,pts])=>[c,pts.map(([x,y])=>[x,clamp(Math.round(x+(y-x)*t),0,255)])]))
  }
  if(["wbType","curveRanges","h","absolute","active","parts","order","zoneOrder","fixedZones","aiRange","cameraLook","aiLook","aiAmount","cameraAmount"].includes(key)||parentOf[key])return v
  if(Array.isArray(v))return v.map(x=>amplify(x,t,"",key))
  if(v&&typeof v==="object")return Object.fromEntries(Object.entries(v).map(([k,n])=>[k,amplify(n,t,k,key)]))
  if(typeof v!=="number")return v
  const d=key==="blend"?50:0
  const [min,max]=colorBounds[key]||(["blend","strength"].includes(key)?[0,100]:[-100,100])
  return clamp(Math.round(d+(v-d)*t),min,max)
}

// Preserve the stored stop. Old projects without raw tracks can still use
// their three saved stops. Never interpolate the already rounded new data.
function aiAt(range,n){
  const {low,high,origin,level}=range
  if(n===level)return origin
  if(n===0)return low
  if(n===200)return high
  if(range.motion){
    let v=measuredAt(range.unmixed??low,range.motion,n)
    for(const step of range.blends||[]){
      const next={}
      for(const key of keysOf(step.base,v)){
        const value=fade(step.base[key],v[key],step.percent/100,key)
        if(value!=null)next[key]=value
      }
      v=next
    }
    return v
  }
  return n<level?fade(low,origin,n/Math.max(level,1),"root"):
    fade(origin,high,(n-level)/Math.max(1,200-level),"root")
}

const aiKeys=new Set(Object.values(catalog).flat().filter(r=>r.tag===4).map(r=>r.name))
export function aiSource(p){
  if(p?.cameraAuto&&cameras[p.cameraLook]&&(p.awb||p.autoExposure))return "camera-"+p.cameraLook
  const name=p?.aiRange?.recipe
  if(!Number.isInteger(p?.aiLook)||p.aiLook<1||p.aiLook>999||typeof name!=="string")return ""
  return name==="ai-"+p.aiLook||aiKeys.has(name)?name:""
}

function rebaseControls(p,range,amount){
  const previous=aiAt(p.aiRange,p.aiAmount??p.aiRange.level)
  const next=aiAt(range,amount)
  const out={...p,aiAmount:amount,aiRange:range}
  function apply(current,old,now,parent){
    if(current===old||JSON.stringify(current)===JSON.stringify(old))return now
    if(current==null)return current
    if([current,old,now].some(Array.isArray)){
      // Keep a hand-edited channel or point curve intact. Each HSL
      // component is independent, including an explicit zero.
      if(parent==="hsl"&&Array.isArray(current)&&current.length===3){
        return current.map((n,i)=>n===(old?.[i]??0)?now?.[i]??0:n)
      }
      return current
    }
    if([current,old,now].some(a=>a&&typeof a==="object")){
      const merged={...current}
      for(const k of keysOf(old,now)){
        const value=apply(current?.[k],old?.[k],now?.[k],k==="hsl"?"hsl-group":parent==="hsl-group"?"hsl":k)
        if(value===undefined)delete merged[k]
        else merged[k]=value
      }
      return merged
    }
    return current
  }
  for(const key of keysOf(previous,next)){
    if(!GROUPS[color].includes(key))continue
    const v=apply(out[key],previous[key],next[key],key==="hsl"?"hsl-group":key)
    if(v==null)delete out[key];else out[key]=v
  }
  return out
}

export function retuneAI(p,amount){
  return p.aiRange&&p.aiLook?rebaseControls(p,p.aiRange,amount):p
}

// Replacing the AI base carries the signed changes of its own two masks.
// User masks and fixed masks are not offsets to a different AI model.
function keepZoneEdits(old,target={}){
  const zones={...target}
  const base=old.aiRange?.baseZones
  if(!base)return zones
  for(const key of ["subject","background"]){
    const prev=old.toneZones?.[key]
    if(!prev||old.fixedZones?.[key])continue
    const original=base[key]||{}
    const adjusted={...zones[key]}
    for(const field of keysOf(original,prev)){
      if(!colorBounds[field])continue
      const delta=(prev[field]??0)-(original[field]??0)
      if(!delta)continue
      adjusted[field]=clamp((adjusted[field]??0)+delta,...colorBounds[field])
    }
    if(prev.active===false)adjusted.active=false
    for(const field of ["selection","maskName","colorEditor","reference","referenceName","referenceThumb","match"]){
      if(prev[field]!=null)adjusted[field]=prev[field]
    }
    if(Object.keys(adjusted).length)zones[key]=adjusted
  }
  return zones
}

const meteredKeys=flag=>flag==="awb"?["warmth","tint"]:["exposure"]
const cameraStop=(n,amount)=>Math.round(n*Math.min(100,Math.max(0,amount))/100)
export function retuneCamera(p,amount){
  const profile=cameraControls[p.cameraLook]
  if(!profile)return p
  const out={...p,cameraAmount:amount}
  if(profile.grain!=null){
    const before=cameraStop(profile.grain,p.cameraAmount??100)
    // Keep a user's grain offset as the camera strength changes.
    out.grain=clamp((p.grain??before)-before+cameraStop(profile.grain,amount),0,100)
  }
  return out
}

export function toggleMeter(p,key,on){
  const patch={[key]:on?100:0}
  if(key==="awb")patch.wbSample=null
  if(p.cameraLook&&p.cameraAuto){
    const previous=p[key]===true?1:(p[key]||0)/100
    for(const k of meteredKeys(key)){
      const delta=Math.round((p.cameraAuto[k]||0)*((on?1:0)-previous))
      patch[k]=clamp((p[k]||0)+delta,...colorBounds[k])
    }
  }
  return patch
}

function rebaseCamera(p,next){
  const out={...p,cameraAuto:next}
  for(const flag of ["awb","autoExposure"]){
    if(!p[flag]||flag==="awb"&&p.wbSample)continue
    const amount=p[flag]===true?1:p[flag]/100
    for(const k of meteredKeys(flag)){
      out[k]=clamp(Math.round((p[k]||0)+(next[k]-p.cameraAuto[k])*amount),...colorBounds[k])
    }
  }
  return out
}

export function applyLook(old,row){
  // A deliberate selection in AI 色彩 replaces the preceding global grade,
  // including an FT/LUT and automatic controls. Retouch and geometry survive.
  const out=syncParams(row.params,old,[color])
  for(const k of geometry)if(old[k]!=null)out[k]=old[k]
  if(old.aiLook&&out.aiLook&&old.aiRange?.baseZones){
    const zones=keepZoneEdits(old,out.toneZones)
    if(Object.keys(zones).length)out.toneZones=zones
  }
  return out
}

export function removeLook(old){
  const out={...retuneAI(old,0)}
  if(old.cameraLook){
    const linked={...cameraControls[old.cameraLook]}
    if(linked.grain!=null)linked.grain=cameraStop(linked.grain,old.cameraAmount??100)
    for(const [k,v] of Object.entries(linked)){
      if(old[k]===v||typeof v==="object"&&JSON.stringify(old[k])===JSON.stringify(v))delete out[k]
    }
    if(old.cameraAuto){
      for(const flag of ["awb","autoExposure"]){
        if(old[flag])for(const k of meteredKeys(flag)){
          if(old[k]===old.cameraAuto[k])delete out[k]
        }
      }
      if(!out.warmth&&!out.tint&&out.wbType===8)delete out.wbType
      delete out.cameraAuto
    }
  }
  if(old.aiLook&&old.aiRange?.baseZones){
    const zones=keepZoneEdits(old)
    for(const k of Object.keys(old.fixedZones||{}))if(old.toneZones?.[k])zones[k]=old.toneZones[k]
    if(Object.keys(zones).length)out.toneZones=zones
    else delete out.toneZones
  }
  for(const k of ["aiLook","aiAmount","aiRange","cameraLook","cameraAmount"])delete out[k]
  return out
}

export function retargetAI(p,target){
  const source=aiSource(p)
  if(source&&p.cameraLook&&target?.cameraLook===p.cameraLook&&target.cameraAuto)return rebaseCamera(p,target.cameraAuto)
  if(!source||target?.aiLook!==p.aiLook||target?.aiRange?.recipe!==source)return null
  let range=target.aiRange
  // Recreate the user's preset strength before comparing individual controls.
  // Only the controls blended with the AI base are retained at each step.
  for(const mix of p.aiRange.blends||[])range=mixedRange(mix.base,range,mix.percent/100)
  return rebaseControls(p,range,p.aiAmount??p.aiRange.level)
}

// Saved adaptive recipes transfer the measured base only. Never load another
// picture's face data, crop, local strokes or an inherited filter.
export function resolveSaved(recipe,library){
  if(!recipe.adaptive)return recipe
  const p=recipe.params,key=aiSource(p)
  if(key.startsWith("camera-")){
    const params=retargetAI(p,{cameraLook:p.cameraLook,cameraAuto:library?.cameraAuto})
    return params?{...recipe,params,cameraNo:p.cameraLook,lookAmount:p.cameraAmount,basis:"estimated"}:{...recipe,fixedFallback:true}
  }
  const rows=key.startsWith("ai-")?library?.styles:library?.presets
  const target=rows?.find(r=>r.params?.aiRange?.recipe===key&&r.params.aiLook===p.aiLook)
  const params=retargetAI(p,target?.params)
  if(!params)return {...recipe,fixedFallback:true}
  return {...recipe,params,lookNo:p.aiLook,lookAmount:params.aiAmount,basis:target.basis,samples:target.samples}
}

function fade(old,next,amount,key,parent){
  if(amount<=0)return old
  if(amount>=1)return next
  if(["selection","components","maskName"].includes(key))return next??old
  if(key==="masks"||key==="postMasks")return (next||[]).map(m=>({...m,opacity:Math.round((m.opacity??100)*amount)}))
  if(key==="toneLayers")return (next||[]).map(layer=>({...layer,params:fade({},layer.params,amount,"layer")}))
  if(["parts","order","fixedZones","zoneOrder","aiRange","cameraLook","cameraAuto","aiLook","curveRanges"].includes(key))return next
  if(key==="wbType"||key==="skinTone"||key==="hairDye")return next||old||0
  if(key==="h"&&["mid","all","high","shadow"].includes(parent)){
    if(old==null||next==null)return next??old
    return (Math.round(old+((next-old+540)%360-180)*amount)+360)%360
  }
  if(typeof old==="number"||typeof next==="number"){
    const d=portraitStart[key]??sceneStart[key]??colorDefaults[key]??({scale:100,strength:0,lookMix:100,blend:50,match:0,backOpacity:100,skyOpacity:85,gamma:100,white:255}[key]??0)
    return Math.round((old??d)*(1-amount)+(next??d)*amount)
  }
  if(key==="curves")return blendPointCurve(old||{},next||{},amount)
  if(["reference","referenceName","referenceThumb","wbSample","colorEditor","unify"].includes(key))return next??old
  if(Array.isArray(next)||Array.isArray(old))return (next||old).map((v,i)=>fade(old?.[i],next?.[i],amount,i))
  if((next&&typeof next==="object")||(old&&typeof old==="object")){
    return Object.fromEntries(keysOf(old,next).map(k=>[k,fade(old?.[k],next?.[k],amount,k,key)]))
  }
  if(key.endsWith?.("Swatch")&&old&&next){
    return "#"+[1,3,5].map(i=>fade(parseInt(old.slice(i,i+2),16),parseInt(next.slice(i,i+2),16),amount,"").toString(16).padStart(2,"0")).join("")
  }
  return next??old
}

// Blend effective group values first, then store differences so unedited faces continue to inherit.
function portraitBlend(old,next,keys,t,partial=false){
  const result={}
  old=expandPairs(old)
  next=expandPairs(next)
  for(const k of keys){
    if(k==="profiles"||partial&&!(k in next)||!(k in next)&&!(k in old))continue
    let part=t
    const parent=parentOf[k]
    if(parent){
      const from=Math.abs(old[parent]||0)*(1-t),to=Math.abs(next[parent]||0)*t
      if(from+to>0)part=to/(from+to)
    }
    const v=fade(old[k],next[k]??portraitStart[k]??sceneStart[k],part,k)
    result[k]=v
  }
  return result
}
function blendEveryone(base,source,out,level){
  const global=portraitBlend(base,source,GROUPS[portrait],level)
  Object.assign(out,global)
  const profiles={},faces={}
  function differences(merged,common){
    const diff=Object.fromEntries(Object.entries(merged).filter(([k,v])=>v!==(common[k]??portraitStart[k])))
    for(const key of pairedNames){
      const right=key+"Right"
      if(key in diff&&merged[right]!=null&&merged[right]!==diff[key])diff[right]=merged[right]
    }
    return diff
  }
  for(const name of keysOf(base.profiles,source.profiles)){
    const profile=portraitBlend(mergeFace(base,base.profiles?.[name]),mergeFace(source,source.profiles?.[name]),faceKeys,level)
    const diff=differences(profile,global)
    if(Object.keys(diff).length)profiles[name]=diff
  }
  for(const [id,values] of Object.entries(base.faces||{})){
    const name=base.faceGroups?.[id]
    const face=portraitBlend(mergeFace(base,base.profiles?.[name],values),mergeFace(source,source.profiles?.[name]),faceKeys,level)
    const diff=differences(face,expandPairs(mergeFace(global,profiles[name])))
    if(Object.keys(diff).length)faces[id]=diff
  }
  if(Object.keys(profiles).length)out.profiles=profiles
  else delete out.profiles
  if(Object.keys(faces).length)out.faces=faces
  else delete out.faces
}

export function scaled(values,percent){
  return Object.fromEntries(Object.entries(values).map(([k,v])=>[k,fade(undefined,v,percent/100,k)]))
}

export const defaultMix={channel:"all",portrait:100,color:100}
export function exclusiveGroups(recipe){
  const p=recipe.params
  return recipe.tag===1&&p?.profiles&&Object.keys(p).length===1?Object.keys(p.profiles):[]
}
const aiStops=["low","origin","high"]
// The preset mix and the AI amount are separate sliders. Blend all three
// measured stops against the same photograph, so retuning can return to
// precisely the partially applied result, including manually edited curves.
function mixedRange(base,range,t){
  const next={level:range.level}
  if(range.baseZones)next.baseZones=range.baseZones
  if(range.motion&&range.recipe){
    next.motion=range.motion
    next.unmixed=range.unmixed??range.low
  }
  const keys=new Set(aiStops.flatMap(stop=>Object.keys(range[stop])))
  if(range.recipe){
    next.recipe=range.recipe
    const previous=Object.fromEntries([...keys].filter(k=>base[k]!=null).map(k=>[k,base[k]]))
    next.blends=[...(range.blends||[]),{percent:Math.round(t*100),base:previous}]
  }
  for(const stop of aiStops){
    const values={}
    for(const key of keys){
      const value=fade(base[key],range[stop][key],t,key)
      if(value!=null)values[key]=value
    }
    next[stop]=values
  }
  return next
}
function inheritBase(base,out,recipe){
  for(const k of ["cameraLook","cameraAmount","aiLook","aiAmount"]){
    if(base[k]!=null)out[k]=base[k]
  }
  if(!base.aiLook||!base.aiRange)return
  // Once another preset supplies absolute global controls the old AI
  // amount must no longer change them, even at coincident numerical values.
  const keep=new Set()
  if(!recipe.params.toneZones){
    keep.add("toneZones")
    for(const k of ["toneZones","zoneOrder","fixedZones"]){
      if(base[k]!=null)out[k]=base[k]
    }
  }
  if(recipe.inheritWB){
    for(const k of ["warmth","tint","wbType"]){
      keep.add(k)
      if(base[k]!=null)out[k]=base[k]
    }
  }
  const range={level:base.aiRange.level}
  for(const stop of aiStops){
    range[stop]=Object.fromEntries(Object.entries(base.aiRange[stop]).filter(([key])=>keep.has(key)))
  }
  out.aiRange=range
}
function restoreOmissions(base,out,keys){
  // Keep the original distinction between inherited, explicit zero and a
  // per-person override. Do not bake a previous operation into the new preset.
  const copy=(a,b)=>{
    const result={...b}
    for(const k of keys){
      if(Object.hasOwn(a||{},k))result[k]=a[k]
      else delete result[k]
    }
    return result
  }
  const result=copy(base,out)
  for(const key of ["profiles","faces"]){
    const entries={}
    for(const id of keysOf(base[key],out[key])){
      const row=copy(base[key]?.[id],out[key]?.[id])
      if(Object.keys(row).length)entries[id]=row
    }
    if(Object.keys(entries).length)result[key]=entries
    else delete result[key]
  }
  return result
}
export function mixRecipe(base,recipe,mix,scope="所有人",face=-1){
  if(recipe.missing||!recipe.params)return base
  const source=recipe.params
  const fields=applicable(recipe,mix.channel)
  const exclusive=exclusiveGroups(recipe)
  if(recipe.sourceGroups&&(source.profiles||!["单人","所有人"].includes(scope))&&
      fields.includes(portrait)&&mix.portrait>0){
    // Only add an unassigned match from this image. The empty string is a
    // deliberate "未指定" selection and must survive later preset changes.
    const additions=Object.entries(recipe.sourceGroups).filter(([id,name])=>
      /^\d{1,3}$/.test(id)&&["女","男","儿童","长辈女","长辈男"].includes(name)&&!Object.hasOwn(base.faceGroups||{},id)&&
      (!exclusive.length||exclusive.includes(name))&&
      (scope==="单人"?Number(id)===face:scope==="所有人"||scope===name))
    if(additions.length)base={...base,faceGroups:{...Object.fromEntries(additions),...base.faceGroups}}
  }
  let out={...base}
  if(exclusive.length&&fields.includes(portrait)&&mix.portrait>0){
    // A group-only recipe must not clear retouching on other people.
    const target=scope==="单人"?base.faceGroups?.[face]:scope
    if(scope!=="所有人"&&!exclusive.includes(target))return base
    for(const name of scope==="所有人"?exclusive:[target]){
      const current=mergeFace(base,base.profiles?.[name],scope==="单人"?base.faces?.[face]:null)
      const changes=portraitBlend(current,source.profiles[name],faceKeys,mix.portrait/100,true)
      out={...out,...withFace(out,face,scope==="单人"?scope:name,changes)}
    }
    if(!Object.keys(out.faces||{}).length)delete out.faces
    return out
  }
  const sceneKeys=["bgMistake","bgClean","bgCleanStrength","bgWall","bgFloor","bgSmooth","bgBalanceStrength","bgLevel","bgDeband","bgEnhance","bgCrease","bgCoarse","bgDetail","crease","fold","creaseTop","topCoarse","topDetail",
    "creaseBottom","bottomCoarse","bottomDetail","clothEdge","edgeProtect","stain","clothSweat"]
  if(recipe.tag===4&&mix.channel==="all"&&mix.portrait>0){
    const blended=portraitBlend(base,source,sceneKeys,mix.portrait/100)
    for(const k of sceneKeys){
      if(mix.portrait===100&&source[k]==null)delete out[k]
      else if(blended[k]!=null)out[k]=blended[k]
    }
  }
  for(const g of fields){
    if(recipe.tag===4&&(g===back||g===clothes))continue
    const level=(g===portrait?mix.portrait:g===color||g===post||g==="局部调色"?mix.color:100)/100
    if(!level)continue
    if(g===portrait&&(recipe.partial||scope!=="所有人")){
      const profile=scope==="单人"?base.faceGroups?.[face]:scope
      const values=mergeFace(base,base.profiles?.[profile],scope==="单人"?base.faces?.[face]:null)
      const target=mergeFace(source,source.profiles?.[profile])
      const next=portraitBlend(values,target,faceKeys,level,recipe.partial)
      out={...out,...withFace(out,face,scope,next)}
    }else if(g===color&&recipe.partial==="film"){
      out.style=source.style
      out.strength=Math.round(source.strength*level)
      delete out.cube
    }else if(level>1&&recipe.tag===2&&g===color){
      out=syncParams(amplify(source,level),out,[g])
    }else if(level===1){
      out=syncParams(source,out,[g])
    }else if(g===portrait){
      blendEveryone(base,source,out,level)
    }else{
      for(const key of GROUPS[g]){
        if(!(key in base)&&!(key in source))continue
        const val=fade(base[key],source[key],level,key)
        if(val!=null)out[key]=val
        else delete out[key]
      }
      if(g===color){
        if(source.style&&source.style!==base.style){
          out.strength=Math.round((source.strength??100)*level)
          if(!source.cube)delete out.cube
        }
      }
    }
  }
  if(fields.includes(color)&&mix.color>0){
    // Only a positively identified filter may replace an explicit FT selection.
    // Portrait-only actions never touch this channel, even at full intensity.
    if(!source.style||source.style==="none"||source.strength===0){
      delete out.style
      delete out.strength
      delete out.cube
    }
    if(source.aiLook&&source.aiRange&&mix.color<100){
      out.aiAmount=source.aiAmount??source.aiRange.level
      out.aiRange=mixedRange(base,source.aiRange,mix.color/100)
    }
    if(recipe.tag){
      for(const k of geometry)if(base[k]!=null&&source[k]==null)out[k]=base[k]
      if(!source.cameraLook){delete out.cameraLook;delete out.cameraAmount;delete out.cameraAuto}
      if(!source.aiLook){delete out.aiLook;delete out.aiAmount;delete out.aiRange}
      if(!source.aiLook&&!source.cameraLook){
        // Even an empty colour block (毕业照) retains the selected
        // AI/camera base in place. Never introduce a base that was absent.
        inheritBase(base,out,recipe)
      }
    }
  }
  if(recipe.retain?.length&&fields.includes(portrait)&&mix.portrait>0)return restoreOmissions(base,out,recipe.retain)
  return out
}

// Keep a compact numeric reference alongside the project row. It represents
// the recipe at application time, even after a rescan or a manual change.
// Keep region names, mask operations and their adjustments. The project
// already owns the editable strokes, so never duplicate their geometry
// or imported reference photos in this read-only description.
const omittedFields=new Set(["cameraAuto","aiRange","cube","backImage","backName","backThumb","sky","skyName","skyThumb",
  "reference","referenceName","referenceThumb","unify","faces","faceGroups","strokes","points"])
function summaryValue(value){
  if(Array.isArray(value))return value.map(summaryValue)
  if(!value||typeof value!=="object")return value
  return Object.fromEntries(Object.entries(value).filter(([k,v])=>!omittedFields.has(k)||k==="sky"&&builtInSky.has(v)).map(([k,v])=>[k,summaryValue(v)]))
}
export function presetReference({recipe:r,scope,face,mix}){
  const keys=["name","id","kind","tag","ai","fields","basis","samples","sampleIndex","look","lookNo","cameraNo","lookAmount",
    "record","recordPortrait","inheritWB","retain","clearColor","fixedFallback","adjustment","adaptive","study"]
  const packed=Object.fromEntries(keys.filter(k=>r[k]!=null).map(k=>[k,r[k]]))
  const include=new Set(PRESET_FIELDS.flatMap(field=>GROUPS[field]))
  packed.params=summaryValue(Object.fromEntries(Object.entries(r.params).filter(([k])=>include.has(k))))
  if(packed.adjustment)packed.adjustment=summaryValue(packed.adjustment)
  return {recipe:packed,scope,face,mix,fields:applicable(r,mix.channel)}
}

export function templateFromCurrent(p,fields,sourceFace,scope,face,plan){
  const selected=transferParams(p,{},fields,plan)
  if(sourceFace&&fields.includes(portrait)){
    const profile=scope==="单人"?p.faceGroups?.[face]:scope
    const merged=mergeFace(p.profiles?.[profile],scope==="单人"?p.faces?.[face]:null)
    Object.assign(selected,expandPairs(merged))
    delete selected.profiles
  }
  return selected
}

export function shapeScaled(params,amount){
  return Object.fromEntries(Object.entries(params).map(([key,value])=>[key,Math.trunc(value*amount/100)||0]))
}
export function shapeMatches(values,params){
  return Object.entries(params).every(([key,value])=>(values[key]??0)===value&&
    (!pairedNames.includes(key)||(values[key+"Right"]??value)===value))
}
export function shapeChoice(values){
  // Recover a scaled selection after undo, changing tabs, or reopening a project.
  const list=recipes.faces
  if(shapeMatches(values,list[0].params))return [0,100]
  for(let i=1;i<list.length;i++){
    const anchor=Object.keys(list[i].params).reduce((a,b)=>Math.abs(list[i].params[a])>Math.abs(list[i].params[b])?a:b)
    for(let amount=100;amount>0;amount--){
      if(Math.trunc(list[i].params[anchor]*amount/100)!==(values[anchor]??0))continue
      if(shapeMatches(values,shapeScaled(list[i].params,amount)))return [i,amount]
    }
  }
  return [-1,100]
}

export function matching(values,category){
  if(category==="faces")return recipes.faces.findIndex(r=>shapeMatches(values,r.params))
  return recipes[category].findIndex(r=>Object.entries(r.params).every(([key,v])=>(values[key]??0)===v))
}
