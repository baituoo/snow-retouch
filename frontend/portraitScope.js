import {groups,withFace} from "./parameters"

const personal=groups.slice(0,5)
export function portraitSuggestions(faces=[],assigned={}){
  const result={}
  for(const [id,f] of faces.entries()){
    const name=Object.hasOwn(assigned,id)?assigned[id]:f.group
    if(personal.includes(name))result[id]=name
  }
  return result
}

export function portraitTarget(faces=[],assigned={}){
  if(!faces.length)return ["所有人",-1]
  const labels=portraitSuggestions(faces,assigned)
  // Prefer an actual assignment, then the largest face. Array order breaks ties.
  let best=-1,rank=-1
  for(const [i,f] of faces.entries()){
    if(!labels[i])continue
    const [l,t,r,b]=f.box||[0,0,1,1]
    const score=(Object.hasOwn(assigned,i)?2:0)+(r-l)*(b-t)
    if(score>rank){rank=score;best=i}
  }
  return best<0?["单人",0]:[labels[best],-1]
}

// Merely inspecting the portrait panel must not change a photograph. Persist
// the recipients together with the first real edit so undo remains atomic.
export function scopedFacePatch(p,face,scope,changes,hints){
  if(!personal.includes(scope))return withFace(p,face,scope,changes)
  const additions=Object.entries(hints).filter(([id,name])=>name===scope&&!Object.hasOwn(p.faceGroups||{},id))
  const patch=additions.length?{faceGroups:{...Object.fromEntries(additions),...p.faceGroups}}:{}
  return {...patch,...withFace({...p,...patch},face,scope,changes)}
}

// A batch transfer must resolve profiles on the receiving photo, including
// one that has never been opened. Assignments are never copied from the source.
export function matchTransferredGroups(params){
  const next={...params}
  if(personal.some(name=>Object.keys(params.profiles?.[name]||{}).length))next.matchFaceGroups=true
  else delete next.matchFaceGroups
  return next
}
