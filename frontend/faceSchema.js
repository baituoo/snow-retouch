// Control order and slider domains transcribed from the desktop panel.
// A lone primary value represents a linked pair in older project files.
const signed=(key,label)=>[key,label,-100,100]
const sub=(key,label,initial)=>[key,label,0,100,"","",initial]
export const shapeTabs=[
  ["脸型",[
    ["slim","瘦脸"],signed("temple","太阳穴"),signed("cheek","颧骨"),signed("jaw","下颌"),
    ["outline","AI面部流畅"],["jawFix","颌面矫正"],sub("jawContour","轮廓塑形",100),sub("jawLight","光影矫正",100),
    signed("smallFace","小脸"),signed("vshape","V脸"),signed("shortFace","短脸"),signed("faceWidth","脸宽"),
    signed("hairline","发际线"),signed("foreheadWidth","额头宽度"),signed("foreheadHeight","额头高度"),
    signed("philtrum","人中"),signed("midFace","中庭"),signed("lowerFace","下庭"),signed("chin","下巴长短"),
    signed("chinPoint","尖下巴"),signed("chinIn","收下巴")
  ]],
  ["3D塑颜",[signed("pitch","上下"),signed("yaw","左右"),signed("roll","倾斜")]],
  ["眉毛",[
    signed("browIn","眉头长短"),signed("browOut","眉尾长短"),signed("browThick","粗细"),
    signed("browSpace","眉距"),signed("browTilt","倾斜"),signed("browArch","形状"),signed("browY","位置")
  ]],
  ["眼睛",[
    signed("enlarge","整体大小"),signed("pupilSize","眼瞳大小"),signed("eyeHeight","眼高"),
    signed("eyeWidth","眼宽"),signed("eyeSpace","眼距"),signed("eyeInner","内眼角"),
    signed("eyeOuter","外眼角"),signed("eyeLower","眼睑下至"),signed("eyeTilt","倾斜"),signed("eyeY","位置")
  ]],
  ["鼻子",[
    signed("nose","大小"),signed("noseHeight","鼻高"),signed("noseX","左右"),
    signed("noseBridge","鼻梁"),signed("noseWing","鼻翼"),signed("noseTip","鼻尖")
  ]],
  ["嘴巴",[
    signed("mouthSize","大小"),signed("mouthWidth","嘴宽"),signed("mouthY","上下"),
    signed("mouthX","左右"),["gum","露龈调整"],signed("mLip","M唇"),signed("lipTilt","倾斜"),
    signed("upperLip","丰上唇"),signed("lowerLip","丰下唇")
  ]]
]
export const pairedNames=["slim","temple","cheek","jaw","vshape","faceWidth","foreheadWidth","foreheadHeight","chinPoint",
  ...shapeTabs[2][1].map(r=>r[0]),...shapeTabs[3][1].map(r=>r[0]),"gum","folds","crow",
  "plumpEyes","lidTape","eyes","eyeWhite","eyePupil","eyeHighlight","browColor","eyeliner","eyeMakeSat","eyeMakeValue","eyeMakeDepth",
  "neckSlim","swanNeck","shoulderSlope","shoulderWidth"]
export const rightKeys=Object.fromEntries(pairedNames.map(k=>[k+"Right",k]))
export const mergeFace=(...sources)=>{
  const out={}
  for(const source of sources){
    if(!source)continue
    for(const key of pairedNames)if(source[key]!=null&&source[key+"Right"]==null)delete out[key+"Right"]
    Object.assign(out,source)
  }
  return out
}
export function expandPairs(source){
  const out={...source}
  for(const k of pairedNames)if(out[k]!=null&&out[k+"Right"]==null)out[k+"Right"]=out[k]
  return out
}
export function pairRows(rows){
  return rows.flatMap(row=>pairedNames.includes(row[0])?[row,[row[0]+"Right",row[1]+"（右）",...row.slice(2)]]:[row])
}

// The preset stores the eight adjusted regions alongside its master.
// Expand a new master on user input only. Never multiply saved regions again.
const plumpRatio={plumpForehead:.8,plumpMid:1,plumpNose:1,plumpChin:.8,plumpCheeks:.4,plumpEyes:.2,plumpBrows:.2,plumpMouth:.6}
export function plumpPatch(amount){
  const out={plumpTotal:amount}
  for(const [key,ratio] of Object.entries(plumpRatio))out[key]=Math.round(amount*ratio)
  return expandPairs(out)
}

const oldTabs={
  "脸型":["slim","temple","cheek","jaw","faceWidth","outline","smallFace","shortFace","hairline","chin"],
  "眉毛":["browThick","browSpace","browTilt","browArch","browY"],
  "眼睛":["pupilSize","eyeHeight","eyeWidth","eyeSpace","eyeTilt","eyeY"],
  "鼻子":["nose","noseHeight","noseBridge","noseWing","noseTip"],
  "嘴巴":["mouthSize","mouthWidth","mouthY","upperLip","lowerLip"]
}
export const legacyKey=k=>"legacy"+k[0].toUpperCase()+k.slice(1)
export const legacyTabs=shapeTabs.filter(([t])=>oldTabs[t]).map(([title,rows])=>[
  title,oldTabs[title].map(k=>{
    const row=rows.find(r=>r[0]===k)
    return pairedNames.includes(k)?[legacyKey(k),...row.slice(1)]:row
  })
])

export const liftZones=[["liftContour","轮廓"],["liftEyes","眼周"],["liftMid","面中"],["liftMouth","口周"]]
export const liftLevels=[[0,0,0,0],[30,45,50,45],[70,90,90,90]]
export const liftZonePatch=(k,value=k==="liftContour"?50:70)=>k==="liftContour"?{[k]:value}:
  {[k]:value,[k+"Warp"]:value?100:0,[k+"Smooth"]:value?(k==="liftMid"?85:100):0}
export function totalLift(level){
  const patch={liftTotal:level,lift:0}
  liftZones.forEach(([key],i)=>Object.assign(patch,liftZonePatch(key,liftLevels[level][i])))
  return patch
}
export const liftRows=[["liftTotal","全脸提拉",0,2],...liftZones.flatMap(([k,name])=>
  [[k,name+"提拉"],...(k==="liftContour"?[]:[[k+"Warp",name+"液化程度"],[k+"Smooth",name+"平整程度"]])]),["lift","旧版提拉"]]

export const shapeRows=[
  ...pairRows(shapeTabs.flatMap(([title,rows],i)=>rows.map(([key,label,...rest])=>
    [key,(i?title+" · ":"")+label,...rest]))),
  ["oldShape","使用旧版",0,100,"toggle"],
  ...legacyTabs.flatMap(([title,rows])=>rows.filter(r=>r[0].startsWith("legacy")).map(([key,label,...rest])=>[key,"旧版"+title+" · "+label,...rest])),
  ["symmetry","对称液化",0,100,"toggle"],sub("symmetryFace","五官对称",100),sub("symmetryBody","上半身对称",40),
  ...liftRows
]

export const wrinkleRows=[
  ["forehead","祛抬头纹"],["frown","祛川字纹"],["crow","祛眼周纹"],["noseLines","祛鼻背纹"],
  ["folds","祛法令纹"],["cheekLines","祛脸颊纹"],["marionette","祛木偶纹"],["smileLines","祛嘴周纹"]
]
