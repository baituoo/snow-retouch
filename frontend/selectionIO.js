import {asStack,isReady,choices,tools,smart} from "./localMasks"
import {maskNames} from "./zones"

// Only photo-space parameters leave the project. Points are normalized to
// the uncropped source. Do not serialize derived mattes or model results.
const known=new Set([...Object.values(choices).flat(),...tools,...smart,"eyes","preset","clothTop","clothBottom","figure"])
const finite=n=>typeof n==="number"&&Number.isFinite(n)
const inside=(n,lo=0,hi=100)=>finite(n)&&n>=lo&&n<=hi
const limit=(n,init,lo=0,hi=100)=>inside(n,lo,hi)?n:init
const record=v=>!!v&&typeof v==="object"&&!Array.isArray(v)
const cleanName=s=>typeof s==="string"&&!/[\\/:\x00-\x1f]/.test(s)?s.trim().slice(0,40):""
const pair=pt=>Array.isArray(pt)&&pt.length===2&&pt.every(v=>inside(v,0,1))
const points=(list,min=1,max=16384)=>Array.isArray(list)&&list.length>=min&&list.length<=max&&list.every(pair)
function validatedPart(c){
  if(!record(c)||!known.has(c.type)||!isReady(c))return null
  const part={type:c.type,feather:limit(c.feather,0)}
  if(c.active===false)part.active=false
  if(c.subtract===true)part.subtract=true
  if(c.invert===true)part.invert=true
  if(inside(c.opacity))part.opacity=c.opacity
  if(c.person!=null){
    if(!Number.isInteger(c.person)||!inside(c.person,-1,127))return null
    part.person=c.person
  }
  if(c.type==="preset"){
    if(!Array.isArray(c.parts)||!c.parts.length||c.parts.length>12||!c.parts.every(v=>Number.isInteger(v)&&Object.hasOwn(maskNames,Math.abs(v))))return null
    part.parts=c.parts
  }else if(c.type==="linear"||c.type==="radial"){
    if(!points(c.points,2,2))return null
    part.points=c.points
  }else if(smart.includes(c.type)){
    if(!points(c.points,c.type==="free"?3:1))return null
    part.points=c.points
    if(["normal","expand","shrink"].includes(c.edge))part.edge=c.edge
    if(c.type==="quick")part.tolerance=limit(c.tolerance,22,2,48)
  }else if(c.type==="color"){
    if(!Array.isArray(c.sample)||c.sample.length!==3||!c.sample.every(v=>inside(v,0,255)))return null
    part.sample=c.sample
    part.tolerance=limit(c.tolerance,30)
  }else if(c.type==="luma"){
    if(!inside(c.lo)||!inside(c.hi)||c.hi<c.lo)return null
    part.lo=c.lo
    part.hi=c.hi
  }
  if(c.strokes!=null){
    if(!Array.isArray(c.strokes)||c.strokes.length>2048)return null
    const strokes=[]
    for(const v of c.strokes){
      if(!record(v)||!["paint","erase"].includes(v.mode)||!points(v.points)||!inside(v.radius,.000001,2))return null
      strokes.push({mode:v.mode,points:v.points,radius:v.radius,amount:limit(v.amount,100),
        density:limit(v.density,100),feather:limit(v.feather,part.feather)})
    }
    part.strokes=strokes
  }
  return part
}
export function selectionData(s){
  if(s?.type!=="stack"||!Array.isArray(s.components)||!s.components.length||s.components.length>128)return null
  const parts=s.components.map(validatedPart)
  // A missing subtraction must never turn a narrow correction into a broad one.
  if(parts.some(c=>!c)||parts[0].subtract)return null
  return {type:"stack",components:parts,feather:limit(s.feather,0),opacity:limit(s.opacity,100),invert:s.invert===true}
}
export function zoneMeta(values){
  if(!record(values))return {}
  const out={}
  if(values.selection!=null){
    const data=selectionData(values.selection)
    if(!data)return null
    out.selection=data
  }
  const name=cleanName(values.maskName)
  if(name)out.maskName=name
  return out
}
export function userMasks(rows,settings){
  if(!Array.isArray(rows)||rows.length>64)return []
  const result=[],seen=new Set()
  for(const m of rows){
    if(!record(m))continue
    const selection=selectionData(asStack({custom:true,values:m}))
    if(!selection)continue
    const values=settings(m)
    delete values.selection
    delete values.maskName
    let id=typeof m.id==="string"&&/^[0-9a-f-]{36}$/i.test(m.id)?m.id:"mask-"+result.length
    if(seen.has(id))id="mask-"+result.length
    seen.add(id)
    result.push({...values,...selection,id,active:m.active!==false,
      custom:!!m.custom,name:cleanName(m.name)||"自定义-"+(result.length+1)})
  }
  return result
}
export function numericReference(v){
  if(!record(v)||![["avg",3,-150,150],["std",3,0,256],["tone",7,0,255.001]].every(([k,n,a,b])=>
    Array.isArray(v[k])&&v[k].length===n&&v[k].every(x=>inside(x,a,b))))return null
  if(!v.tone.every((n,i)=>!i||n>=v.tone[i-1]))return null
  return {avg:v.avg,std:v.std,tone:v.tone}
}
