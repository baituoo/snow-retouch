export const zoneNames={all:"全图",subject:"人像",background:"背景"}
export const zoneOptions=Object.entries(zoneNames)
export const zoneTabs=["白平衡","影调","色阶","曲线","HSL","色彩编辑器","颜色分级","可选颜色","细节","校准"]
export const maskNames={1:"面部",2:"身体皮肤",3:"头发",5:"眼睛",6:"嘴唇",11:"面部皮肤",13:"全部皮肤",15:"全部人物",101:"天空",102:"水面",104:"山体",109:"全部背景",905:"服饰",910:"衣服",911:"配饰"}
export const maskLabel=parts=>{
  const ids=parts.join(",")
  if(["11,2","13,11","11,13"].includes(ids))return "皮肤"
  if(ids==="910,905,911")return "服饰"
  if(ids==="102,104")return "水面与山体"
  return parts.map((code,i)=>(i?(code<0?" − ":" + "):"")+(maskNames[Math.abs(code)]||"局部")).join("")
}
export function orderedMasks(p){
  const rows=[]
  for(const [k,label] of [["subject","全部人物"],["background","全部背景"]]){
    if(p.toneZones?.[k])rows.push({id:k,name:label,order:p.zoneOrder?.[k]??rows.length,ai:!!p.aiLook&&!p.fixedZones?.[k],values:p.toneZones[k]})
  }
  for(const [i,layer] of (p.toneLayers||[]).entries()){
    rows.push({id:"layer:"+i,name:maskLabel(layer.parts),order:layer.order??rows.length,values:{...layer.params,active:layer.active}})
  }
  const used=new Map()
  rows.sort((a,b)=>a.order-b.order)
  for(const row of rows){
    const n=used.get(row.name)||0
    used.set(row.name,n+1)
    if(n)row.name+="-"+n
  }
  return rows.reverse()
}
export const zoneValue=(p,zone)=>zone==="all"?p:zone.startsWith("layer:")?orderedMasks(p).find(row=>row.id===zone)?.values||{}:p.toneZones?.[zone]||{}
export const zoneLabel=(p,zone)=>zoneNames[zone]||orderedMasks(p).find(row=>row.id===zone)?.name||"局部"
export function changeZone(p,zone,changes){
  if(zone.startsWith("layer:")){
    const index=Number(zone.slice(6))
    if(!p.toneLayers?.[index])return p
    const toneLayers=p.toneLayers.map((layer,i)=>{
      if(index!==i)return layer
      const {active=layer.active,...fields}=changes||{}
      return {...layer,active:changes?active:true,params:changes?{...layer.params,...fields}:{}}
    })
    return {...p,toneLayers}
  }
  const updated={...p},parts={...p.toneZones}
  if(changes==null)delete parts[zone]
  else parts[zone]={...parts[zone],...changes}
  if(Object.keys(parts).length)updated.toneZones=parts
  else delete updated.toneZones
  return updated
}
