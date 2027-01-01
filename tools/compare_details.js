// Build a compact, public subset of the controls that were sent to the renderer.
// Reuse the editor's side linking, labels, curve interpolation and mask order.
import {portraitRows,colorRows,clothRows} from "../frontend/parameters"
import {mergeFace,pairedNames,rightKeys} from "../frontend/faceSchema"
import {orderedMasks} from "../frontend/zones"
import {pointPath} from "../frontend/pointCurve"

const hues=["红","橙","黄","绿","青","蓝","紫","洋红"]
const channels={rgb:["RGB","#e3e4e8"],r:["红","#ff7378"],g:["绿","#5cd9a3"],b:["蓝","#65a9ff"],lum:["亮度","#ffdb56"]}
const ev=v=>(v>0?"+":"")+(v/100).toFixed(2)+" EV"
function sliders(p,panels){
  const result=[]
  for(const [group,rows] of panels){
    const readings=[]
    for(const [key,label,,,type,format] of rows){
      if(rightKeys[key])continue
      const left=p[key]??0,right=pairedNames.includes(key)?p[key+"Right"]??left:left
      if(!left&&!right)continue
      if(![left,right].every(Number.isFinite))continue
      const display=v=>format==="ev"?ev(v):type==="toggle"?v?"开":"关":String(v)
      readings.push([label,left===right?display(left):"左 "+display(left)+"　右 "+display(right)])
    }
    if(readings.length)result.push([group,readings])
  }
  return result
}

function color(name,p){
  const sections=sliders(p,colorRows)
  const curves=[]
  for(const [key,pts] of Object.entries(p.curves||{})){
    if(!channels[key]||!Array.isArray(pts)||!pts.length)continue
    if(!pts.every(v=>Array.isArray(v)&&v.length===2&&v.every(Number.isFinite)))continue
    curves.push({id:key,name:channels[key][0],color:channels[key][1],path:pointPath(pts),pts})
  }
  const hsl=Object.entries(p.hsl||{}).filter(([i,v])=>hues[i]&&Array.isArray(v)).map(([i,v])=>[hues[i],v.join(" / ")])
  if(hsl.length)sections.push(["HSL · 色相 / 饱和度 / 明亮度",hsl])
  const curve=[]
  if(p.paramCurve)curve.push(["高光 / 亮调 / 暗调 / 阴影",[0,1,2,3].map(i=>p.paramCurve[i]??0).join(" / ")])
  if(p.curveRanges)curve.push(["分区",p.curveRanges.join(" / ")])
  if(curve.length)sections.push(["参数曲线",curve])
  const calibration=Object.entries(p.calibration||{}).filter(([k])=>channels[k]).map(([k,v])=>[channels[k][0]+"原色",[v.h||0,v.s||0].join(" / ")])
  if(calibration.length)sections.push(["校准 · 色相 / 饱和度",calibration])
  const wheels={shadow:"阴影",mid:"中间调",high:"高光",all:"全局",global:"全局",balance:"平衡",blend:"混合"}
  const grade=Object.entries(p.grade||{}).filter(([k])=>wheels[k]).map(([k,v])=>[wheels[k],Number.isFinite(v)?String(v):[v.h||0,v.s||0,v.l||0].join(" / ")])
  if(grade.length)sections.push(["颜色分级 · 色相 / 饱和度 / 明度",grade])
  const ink=["红","黄","绿","青","蓝","洋红","白","中性","黑"]
  const selective=Object.entries(p.selective||{}).filter(([i])=>ink[i]).map(([i,v])=>[ink[i],["c","m","y","k"].map(k=>v[k]||0).join(" / ")])
  if(selective.length)sections.push(["可选颜色 · 青 / 洋红 / 黄 / 黑",selective])
  if(p.aiLook)sections.unshift(["AI 色彩",[["风格编号",String(p.aiLook)],["程度",(p.aiAmount??100)+"%"]]])
  if(p.cameraLook)sections.unshift(["相机模拟",[["风格编号",String(p.cameraLook)],["程度",(p.cameraAmount??100)+"%"]]])
  return {name,sections,curves,enabled:p.active!==false}
}

export function sectionsFor(p){
  const result=[color("全图",p)]
  for(const row of orderedMasks(p))result.push(color(row.name,row.values))
  const faces=Object.entries(p.faceGroups||{})
  if(!faces.length)faces.push(["",""])
  for(const [id,group] of faces){
    const q=mergeFace(p,p.profiles?.[group],p.faces?.[id])
    const sections=sliders(q,portraitRows)
    if(!sections.length)continue
    const label=group?"人物 "+(Number(id)+1)+" · "+group:"人像 · 通用"
    result.push({name:label,sections,curves:[],enabled:true})
  }
  const clothing=sliders(p,[["衣物调整",clothRows]])
  if(clothing.length)result.push({name:"衣物调整",sections:clothing,curves:[],enabled:true})
  return result
}
