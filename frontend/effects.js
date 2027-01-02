import {portraitRows,colorRows,clothRows,sceneRows,postRows,perspectiveRows,expandRows,PERSON,GROUPS,parentOf} from "./parameters"

export const resetActions=[
  ["all","重置所有效果"],
  ["portrait","重置人像效果",[...GROUPS["人像精修"],"faces","matchFaceGroups"]],
  ["color","重置色彩调节效果",[...GROUPS["光影与色彩"],"lastLens"]],
  ["post","重置后期调色效果",GROUPS["后期调色"]]
]

// A face assignment describes the photo. Keep it when clearing any adjustment.
export function resetEffects(params,scope="all"){
  const action=resetActions.find(([id])=>id===scope)
  if(!action)return params
  const keys=action[2]||Object.keys(params).filter(k=>k!=="faceGroups")
  if(!keys.some(k=>Object.hasOwn(params,k)))return params
  const next={...params}
  for(const key of keys)delete next[key]
  return next
}

// Keep selection filters and completion badges in sync with the image, including neutral defaults.
const defaults=Object.fromEntries([
  ...portraitRows.flatMap(g=>g[1]),...colorRows.flatMap(g=>g[1]),...clothRows,...sceneRows,...postRows,
  ...perspectiveRows,...expandRows,["angle"],["rotate"],["mirror"],["flipY"],["auto"],["autoExposure"],["awb"],["lens"],["cropZoom",null,0,0,null,null,100]
].map(([key,,,,,,initial])=>[key,initial??0]))
export function hasEdits(p={}){
  if(p.postFine&&hasEdits(p.postFine))return true
  if(p.postMasks?.some(row=>row.active!==false&&(row.opacity??100)>0&&hasEdits(row)))return true
  if(p.cameraLook&&(p.cameraAmount??100)>0)return true
  if(p.toneLayers?.some(row=>row?.active!==false&&hasEdits(row.params)))return true
  if(Object.values(p.toneZones||{}).some(row=>row&&row.active!==false&&hasEdits(row)))return true
  for(const [key,start] of Object.entries(defaults)){
    if(parentOf[key]&&!p[parentOf[key]])continue
    if(p[key]!=null&&Number(p[key])!==start)return true
  }
  if((p.ratio&&p.ratio!=="original")||p.wbSample||p.style&&p.style!=="none"&&(p.strength??100)>0)return true
  if((p.backdrop||p.backImage||p.backTransparent)&&(p.backOpacity??100)>0||p.sky&&(p.skyOpacity??100)>0||p.reference&&p.match||p.unify?.amount)return true
  if((p.strokes||[]).some(s=>s.mode!=="protect"&&(s.amount??100)>0))return true
  if((p.layers||[]).some(l=>l.active&&(l.opacity??100)>0))return true
  for(const category of [p.faces,p.profiles]){
    if(Object.values(category||{}).some(row=>PERSON.some(k=>row[k]!=null&&row[k]!==defaults[k]&&
      (!parentOf[k]||(row[parentOf[k]]??p[parentOf[k]])))))return true
  }
  if(Object.values(p.hsl||{}).some(row=>row.some(Boolean)))return true
  if(Object.values(p.paramCurve||{}).some(Boolean))return true
  if(Object.values(p.curves||{}).some(r=>r.length&&(r[0][0]!==0||r.at(-1)[0]!==255||r.some(([a,b])=>a!==b))))return true
  if(Object.values(p.levels||{}).some(r=>r.black||r.white!=null&&r.white!==255||r.gamma!=null&&r.gamma!==100))return true
  if(Object.values(p.grade||{}).some(r=>r?.l||r?.s))return true
  if(Object.values(p.calibration||{}).some(r=>r.h||r.s))return true
  if(Object.values(p.selective||{}).some(r=>r?.c||r?.m||r?.y||r?.k))return true
  if(p.colorEditor?.h||p.colorEditor?.s||p.colorEditor?.l)return true
  return !!p.masks?.some(({active,opacity,strokes,components,...fields})=>
    active!==false&&(opacity??100)>0&&hasEdits(fields))
}
export function editedRow(row,params,reference) {
  const out={...row,params,done:false,edited:hasEdits(params)}
  if(reference===null)delete out.applied
  else if(reference)out.applied=reference
  else if(row.applied&&!row.applied.changed)out.applied={...row.applied,changed:true}
  return out
}
