import {GROUPS,TRANSFER,PRESET_FIELDS,PERSON,groups,LOOKS,portraitRows,colorRows,clothRows,sceneRows,backRows,skyRows,postRows,postFineKeys,perspectiveRows,zoneKeys} from "./parameters"
import {blendModes,builtInSky,shadows} from "./imageSchema"
import {uid} from "./library"
import {call} from "./bridge"
import {filmNames,aiSource,cameraNames} from "./presetLogic"
import {maskNames} from "./zones"
import {validMotion} from "./aiAmount"
import {zoneMeta,userMasks,numericReference} from "./selectionIO"

const allowed=new Set(PRESET_FIELDS.flatMap(group=>GROUPS[group]))
const bounds=Object.fromEntries([...portraitRows.flatMap(g=>g[1]),...colorRows.flatMap(g=>g[1]),...clothRows,...sceneRows,...postRows,...perspectiveRows,
  ["auto"],["awb"],["autoExposure"],["strength"],["match"],["wbType",null,0,8],["lens",null,-100],...backRows,...skyRows,["skyTurn",null,0,3],
  ["aiLook",null,1,999],["cameraLook",null,1,Math.max(14,...Object.keys(cameraNames).map(Number))],["aiAmount",null,0,200],["cameraAmount",null,0,200]
].map(([k,,lo=0,hi=100])=>[k,[lo,hi]]))
const numeric=n=>typeof n==="number"&&Number.isFinite(n)
const triplet=(row,min=-100,max=100)=>Array.isArray(row)&&row.length===3&&row.every(n=>numeric(n)&&n>=min&&n<=max)
const safeRecord=r=>!!r&&typeof r==="object"&&!Array.isArray(r)
const personal=new Set([...PERSON,"lipSwatch","browSwatch","cheekSwatch"])
const postKeys=new Set([...postRows.map(([k])=>k),"postFine"])
const subset=(v,keys)=>Object.fromEntries(Object.entries(v).filter(([k])=>keys.has(k)))
const stringColors=new Set(["lipSwatch","browSwatch","cheekSwatch","backdrop","backdropB"])
const truthyRecord=obj=>safeRecord(obj)&&Object.keys(obj).every(k=>/^[a-z0-9_-]{1,18}$/i.test(k)&&!["constructor","prototype","__proto__"].includes(k))
// AI ranges can contain global colour and the subject/background adjustments.
// Never copy paths, portrait data, filters or nested ranges from imported stops.
function sanitizeStop(values){
  const result=sanitize(values,false,true)
  for(const [name] of colorRows.slice(3).flatMap(g=>g[1])){
    if(numeric(values?.[name]))Object.assign(result,sanitize({[name]:values[name]}))
  }
  if(safeRecord(values?.toneZones))Object.assign(result,sanitize({toneZones:values.toneZones}))
  return result
}
export function sanitize(input,profile=false,zone=false){
  const result={}
  if(!safeRecord(input))return result
  for(const [k,v] of Object.entries(input)){
    if(!allowed.has(k)||profile&&!personal.has(k)||zone&&!zoneKeys.has(k))continue
    if(k==="postMasks"){
      const masks=userMasks(v,m=>sanitize(subset(m,postKeys)))
      if(masks.length)result.postMasks=masks
    }
    if(k==="postFine"&&safeRecord(v)){
      const fine=sanitize(subset(v,new Set(postFineKeys)),false,true)
      if(Object.keys(fine).length)result.postFine=fine
    }
    if(k==="cameraAuto"&&safeRecord(v)&&Number.isInteger(input.cameraLook)&&Object.hasOwn(cameraNames,input.cameraLook)){
      const fields=["exposure","warmth","tint"]
      if(fields.every(f=>Number.isInteger(v[f])&&Math.abs(v[f])<=(f==="exposure"?500:100))){
        result.cameraAuto=Object.fromEntries(fields.map(f=>[f,v[f]]))
      }
    }
    if(k==="masks"){
      const masks=userMasks(v,m=>sanitize(m,false,true))
      if(masks.length)result.masks=masks
    }
    if(k==="reference"){
      const reference=numericReference(v)
      if(reference)result.reference=reference
    }
    if(k==="curveRanges"&&triplet(v,1,99)&&v[0]<v[1]&&v[1]<v[2])result[k]=v
    if(k==="toneLayers"&&Array.isArray(v)){
      const layers=[]
      for(const layer of v.slice(0,64)){
        if(!Array.isArray(layer?.parts)||!layer.parts.length||layer.parts.length>12||
          !layer.parts.every(id=>Number.isInteger(id)&&Object.hasOwn(maskNames,Math.abs(id)))||layer.parts[0]<0)continue
        const order=Number.isInteger(layer.order)&&layer.order>=0&&layer.order<64?layer.order:layers.length
        const meta=zoneMeta(layer.params)
        if(meta)layers.push({order,parts:layer.parts,params:{...sanitize(layer.params,false,true),...meta},...(layer.active===false?{active:false}:{})})
      }
      if(layers.length)result[k]=layers
    }
    if((k==="zoneOrder"||k==="fixedZones")&&safeRecord(v)){
      result[k]=Object.fromEntries(["subject","background"].filter(zone=>Number.isInteger(v[zone])&&v[zone]>=0&&v[zone]<64).map(zone=>[zone,v[zone]]))
    }
    if(k==="aiRange"&&safeRecord(v)&&Number.isInteger(v.level)&&v.level>=0&&v.level<=200){
      const range={level:v.level}
      if(safeRecord(v.baseZones))range.baseZones=sanitize({toneZones:v.baseZones}).toneZones||{}
      const motion=validMotion(v.motion)
      if(motion){
        range.motion=motion
        if(safeRecord(v.unmixed))range.unmixed=sanitizeStop(v.unmixed)
      }
      for(const stop of ["low","origin","high"]){
        range[stop]=sanitizeStop(v[stop])
      }
      const recipe=aiSource(input)
      if(recipe){
        if(v.blends==null)range.recipe=recipe
        else if(Array.isArray(v.blends)&&v.blends.every(m=>safeRecord(m?.base)&&Number.isInteger(m.percent)&&m.percent>0&&m.percent<100)){
          range.recipe=recipe
          range.blends=v.blends.map(m=>({percent:m.percent,base:sanitizeStop(m.base)}))
        }
      }
      result[k]=range
    }
    if(k==="toneZones"&&safeRecord(v)){
      const parts={}
      for(const kind of ["subject","background"]){
        const values=v[kind]
        if(!safeRecord(values))continue
        const meta=zoneMeta(values)
        if(!meta)continue
        const part={...sanitize(values,false,true),...meta}
        if(typeof values.active==="boolean")part.active=values.active
        if(numeric(values.lookMix))part.lookMix=Math.round(Math.max(0,Math.min(100,values.lookMix)))
        parts[kind]=part
      }
      if(Object.keys(parts).length)result.toneZones=parts
    }
    if(Object.hasOwn(bounds,k)&&numeric(v)){
      const [min,max]=bounds[k]
      if(["cameraLook","aiLook"].includes(k)&&(!Number.isInteger(v)||v<min||v>max))continue
      if(k==="cameraLook"&&!Object.hasOwn(cameraNames,v))continue
      result[k]=Math.round(Math.max(min,Math.min(max,v)))
    }
    if(stringColors.has(k)&&typeof v==="string"&&/^#[0-9a-f]{6}$/i.test(v))result[k]=v
    if(k==="style"&&typeof v==="string"&&(Object.hasOwn(LOOKS,v)||filmNames.has(v)||["none","cube"].includes(v)))result.style=v
    if(k==="cube"&&typeof v==="string"&&/^[a-zA-Z0-9+/]+$/.test(v)&&v.length===143748)result.cube=v
    if(k==="sky"&&builtInSky.has(v))result.sky=v
    if(["backTransparent","backRetain","skyMirror","skyFlip"].includes(k)&&typeof v==="boolean")result[k]=v
    if(k==="backKeep"&&["all","person"].includes(v))result[k]=v
    if(k==="backFill"&&["cover","stretch"].includes(v))result[k]=v
    if(["backBlend","retainBlend","shadowBlend"].includes(k)&&blendModes.some(([id])=>v===id))result[k]=v
    if(k==="shadowType"&&shadows.some(([id])=>id&&v===id))result[k]=v
    if(k==="awb"&&typeof v==="boolean")result.awb=v
    if(k==="wbSample"&&triplet(v,0,255))result.wbSample=v
    if(k==="hsl"&&truthyRecord(v)&&Object.values(v).every(r=>triplet(r)))result.hsl=v
    if(k==="curves"&&truthyRecord(v)&&Object.entries(v).every(([channel,row])=>
        ["rgb","lum","r","g","b"].includes(channel)&&Array.isArray(row)&&row.length>=2&&row.length<=256&&
        row.every((pt,index)=>Array.isArray(pt)&&pt.length===2&&pt.every(n=>numeric(n)&&n>=0&&n<=255)&&(!index||pt[0]>row[index-1][0]))))result.curves=v
    if(k==="profiles"&&safeRecord(v))result.profiles=Object.fromEntries(groups.slice(0,5).filter(g=>v[g]).map(g=>[g,sanitize(v[g],true)]))
    if(["levels","grade","paramCurve","selective","calibration","colorEditor"].includes(k)&&truthyRecord(v)){
      const within=n=>numeric(n)&&Math.abs(n)<=500
      if(Object.entries(v).every(([key,o])=>within(o)||key==="sample"&&triplet(o,0,255)||k==="selective"&&key==="absolute"&&typeof o==="boolean"||truthyRecord(o)&&Object.values(o).every(within)))result[k]=v
    }
  }
  if(result.style==="cube"&&!result.cube)delete result.style
  if(result.backTransparent)delete result.backdrop
  if(!result.backdrop)delete result.backdropB
  return result
}

export async function importBook(files,presets,save,notify){
  const list=[]
  let rejected=0
  for(const file of files.slice(0,100)){
    try{
      if(file.size>12582912)throw Error("预设过大")
      const rows=await call("importBook",{name:file.name,text:await file.text()})
      for(const row of rows){
        const params=sanitize(row?.params)
        if(!Object.keys(params).length){rejected++;continue}
        const name=(typeof row?.name==="string"?row.name:file.name).trim().slice(0,40)||"导入预设"
        const fields=Array.isArray(row.fields)?PRESET_FIELDS.filter(g=>row.fields.includes(g)&&(g!=="局部调色"||params.masks?.length)):undefined
        const adaptive=row.adaptive===true&&!!aiSource(params)&&(!fields?.length||fields.includes(TRANSFER[1]))
        list.push({name,params,id:uid(),kind:"external",...(fields?.length?{fields}:{}),...(adaptive?{adaptive}:{} )})
      }
    }catch(e){rejected++}
  }
  if(!list.length){notify("没有可导入的参数，请检查文件格式和大小");return 0}
  if(save([...list,...presets])){
    notify("已导入 "+list.length+" 套预设"+(rejected?"，跳过 "+rejected+" 项":""))
    return list.length
  }
  return 0
}

export async function exportBook(presets,notify){
  const folder=await call("folder",{label:"选择备份位置"})
  if(!folder)return
  const rows=presets.map(({name,fields,params,adaptive})=>({name,fields,params:sanitize(params),...(adaptive&&aiSource(params)?{adaptive:true}:{})}))
  const result=await call("backupBook",{folder,rows})
  notify("已保存参数到 "+result+"，不包含原片与外部素材")
}
