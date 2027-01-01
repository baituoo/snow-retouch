import {changeZone,orderedMasks,maskLabel} from "./zones"

export const names={
  subject:"全部人物",pet:"全部宠物",background:"全部背景",allSkin:"全部皮肤",face:"面部",skin:"面部皮肤",
  neck:"脖子",body:"身体皮肤",brows:"眉毛",eyeWhite:"眼白",iris:"眼瞳",lips:"嘴唇",teeth:"牙齿",mouth:"口腔",ears:"耳朵",
  hair:"头发",eyes:"眼睛",hands:"手部",feet:"脚部",clothes:"全部衣服",top:"上衣",inner:"内搭",tie:"领结",
  dress:"连体衣（裙）",bottom:"下装",hat:"头纱/帽子",gloves:"手套",socks:"袜子",shoes:"鞋子",bag:"背包",jewelry:"首饰",other:"其他物品",
  sky:"天空",grass:"草地",water:"水面",ground:"地面",rocks:"礁石",beach:"沙滩",mountain:"山",building:"建筑物",
  smart:"智能选区",free:"自由选区",quick:"快速选区",brush:"画笔",linear:"线性渐变",radial:"径向渐变",color:"颜色范围",luma:"亮度范围"
}
export const faces=["subject","allSkin","face","skin","neck","body","brows","eyeWhite","iris","lips","teeth","mouth","ears","hair","hands","feet"]
export const clothes=["clothes","top","inner","tie","dress","bottom","hat","gloves","socks","shoes","bag","jewelry","other"]
export const choices={subject:[...faces,...clothes],pet:["pet"],background:["background","sky","grass","water","ground","rocks","beach","mountain","building"]}
export const common={subject:["subject","clothes","allSkin","skin","body","hair","brows","eyeWhite","iris","lips","teeth","mouth","other"],
  pet:["pet"],background:["background","sky","grass","water"]}
export const titles={subject:"主体",pet:"宠物",background:"背景",custom:"自定义"}
export const tools=["brush","linear","radial","color","luma"]
export const smart=["smart","free","quick"]
export const stageTools={brush:"paint",linear:"linear",radial:"radial",color:"pointColor",smart:"smart",free:"free",quick:"quick"}
export const family=t=>choices.background.includes(t)?"background":t==="pet"?"pet":choices.subject.includes(t)?"subject":"custom"
export const codeMap={1:"face",2:"body",3:"hair",5:"eyes",6:"lips",11:"skin",13:"allSkin",15:"subject",
  101:"sky",102:"water",104:"mountain",109:"background",905:"clothes",910:"clothes",911:"other"}
export const personText=(t,i)=>t==="subject"&&i>=0?"整个人":names[t]
export function label(c){
  if(!c)return "空选区"
  if(c.type==="preset")return maskLabel(c.parts)
  return (c.person>=0?"人物 "+(c.person+1)+"-":"")+personText(c.type,c.person)
}
export function component(type,person=-1,extra={}){
  const c={type,feather:0}
  if(choices[family(type)])c.person=person
  if(type==="brush")c.strokes=[]
  if(type==="color")Object.assign(c,{sample:[],tolerance:30,feather:35})
  if(type==="luma")Object.assign(c,{lo:35,hi:100,feather:35})
  if(smart.includes(type)||["linear","radial"].includes(type))Object.assign(c,{points:[],feather:type==="linear"?50:type==="radial"?40:0})
  if(type==="quick")c.tolerance=22
  return {...c,...extra}
}
export const stack=(components=[])=>({type:"stack",opacity:100,invert:false,feather:0,components})
export function asStack(row){
  const explicit=row.custom?row.values:row.values.selection
  if(explicit?.type==="stack")return {...stack(explicit.components||[]),feather:explicit.feather??0,opacity:explicit.opacity??100,invert:!!explicit.invert}
  if(!row.custom)return stack(row.parts.map(n=>({type:"preset",parts:[Math.abs(n)],subtract:n<0,feather:0})))
  // Earlier projects stored one selection and its painted corrections inline.
  const m=row.values,part={type:m.type,feather:m.feather??35}
  for(const k of ["strokes","sample","points","tolerance","lo","hi","person"])
    if(m[k]!=null)part[k]=m[k]
  return {...stack([part]),invert:!!m.invert,opacity:m.opacity??100}
}
export function maskRows(p){
  const original=orderedMasks(p).map(row=>{
    const parts=row.id==="subject"?[15]:row.id==="background"?[109]:p.toneLayers[+row.id.slice(6)].parts
    return {...row,parts,key:row.id,custom:false,name:row.values.maskName||row.name}
  })
  const extras=(p.masks||[]).map((m,index)=>({key:m.id||"local:"+index,id:"local:"+index,name:m.name||"自定义-"+(index+1),values:m,custom:true,index})).reverse()
  return [...extras,...original].map(row=>{
    const selection=asStack(row)
    const c=selection.components[0]
    // A hand-painted correction belongs to its base region. Keep "背景 → 水面"
    // pointing to that same row when coming back, even after subtraction.
    const semantic=c&&!c.subtract&&!c.invert&&(!row.parts||row.parts.length===1)
    const type=semantic&&(c.type==="preset"?codeMap[c.parts[0]]:c.type)
    return {...row,selection,category:!row.values.custom&&type?family(type):"custom",type,person:c?.person??-1}
  })
}
export function writeMask(p,row,updates){
  if(row.custom){
    const masks=[...(p.masks||[])]
    const index=masks.findIndex((v,i)=>(v.id||"local:"+i)===row.key)
    if(index<0)return p
    masks[index]={...masks[index],...updates}
    return {...p,masks}
  }
  return changeZone(p,row.id,updates)
}
export function deleteMask(p,row){
  if(row.custom)return {...p,masks:p.masks.filter((v,i)=>(v.id||"local:"+i)!==row.key)}
  if(row.id.startsWith("layer:"))return {...p,toneLayers:p.toneLayers.filter((_,i)=>i!==+row.id.slice(6))}
  const clean=changeZone(p,row.id,null)
  for(const name of ["fixedZones","zoneOrder"]){
    if(!p[name])continue
    clean[name]={...p[name]}
    delete clean[name][row.id]
  }
  return clean
}
export function createMask(type,person=-1,extra={},custom=false){
  const first=component(type,person,extra)
  return {id:crypto.randomUUID(),active:true,custom,name:label(first),...stack([first])}
}
export function isReady(c){
  if(!c)return false
  if(c.type==="color")return c.sample?.length===3
  if(c.type==="brush")return !!c.strokes?.length
  if(["radial","linear"].includes(c.type))return c.points?.length===2
  if(smart.includes(c.type))return c.points?.length>=(c.type==="free"?3:1)
  return true
}
