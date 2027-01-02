// Original, local colour values. Only catalogue names and order follow the reference UI.
export const backgrounds=[
  ["无"],["透明"],["登记红","#ce1725"],["司法蓝","#438edb"],
  ["白色","#ffffff"],["正红","#ff0000"],["经典蓝","#438bd7"],["经典红","#d42b34"],
  ["渐变蓝","#337ad0","#c2e6ff"],["浅蓝色","#9dcff1"],["豆沙红","#bd6970"],["石榴红","#ad2334"],
  ["毕业蓝","#2678c3"],["深蓝","#1e4a7d"],["蓝白渐变","#4e9adb","#f5fbff"],["高级灰","#b5b7b9","#e0dfdd"],
  ["简灰","#d5d5d5"],["奶茶","#e5c7ac"],["果绿","#bad87d"],["鹅黄色","#f5e69e"],
  ["粉蓝色","#b7dbe9"],["粉色","#f0b6c6"],["橄榄绿","#7f9277"],["蜜瓜橙","#f3b575"],
  ["浅灰色","#eeeeee"],["浅紫色","#c7bedd"],["深灰色","#505054"],["水蓝色","#68b8d4"],
  ["松绿色","#296c61"],["桃粉色","#f19e9a"],["午夜黑","#191c23"],["香槟色","#e8d3b8"]
]
export const skies=[["blue","蓝天",30,25],["bright","明亮蓝天",20,17],["sunset","霞光",35,29],["night","星空",11,10]]
export const skyChoices=Object.fromEntries(skies.map(([group,title,count,start])=>[group,
  Array.from({length:count},(_,i)=>{
    const n=(i+start-1)%count+1
    return [group+"-"+n,title+String(n).padStart(2,"0")]
  })]))
export const legacySkies={blue:"blue-25",sunset:"sunset-29",night:"night-10"}
export const builtInSky=new Set([...Object.keys(legacySkies),...Object.values(skyChoices).flat().map(([id])=>id)])
export const blendModes=[["normal","正常"],["multiply","正片叠底"],["screen","滤色"],["overlay","叠加"],["soft","柔光"]]
export const shadows=[
  ["","无"],["soft","软投影",40,100,60,50,4,-3,81,35],
  ["hard","硬投影",40,1,50,0,0,0,81,35],["silhouette","剪影",40,0,0,0,6,-2,0,0]]
export const castKeys=["shadowType","shadowBlend","shadowAmount","shadowBlur","shadowRange","shadowGradient","shadowX","shadowY","shadowDistance","shadowAngle"]
export const backgroundSource=["backdrop","backdropB","backImage","backName","backThumb","backTransparent"]
export const skySource=["sky","skyName","skyThumb"]
export const sceneTasks=[
  ["fill","创成式填充"],["stage","AI 布景"],["spring","春日樱花"],["summer","夏日晴空"],
  ["autumn","秋天落叶"],["winter","冬日雪景"],["passers","AI 祛路人"],["lawn","AI 补草地"],["props","智能道具修复"]]
export const imageTasks=Object.fromEntries([...sceneTasks,["master","大师级美化"],["clothes","证件照换衣服"],["sky","AI 换天空"]])
export function replaceKeys(params,keys,patch={}){
  const next={...params}
  for(const key of keys)delete next[key]
  return Object.assign(next,patch)
}
export function shadowRecipe([shadowType,,...values]){
  if(!shadowType)return {}
  return {shadowType,...Object.fromEntries(castKeys.slice(2).map((name,i)=>[name,values[i]]))}
}
export function backdropIndex(p){
  if(p.backTransparent)return 1
  if(p.backImage)return -1
  if(!p.backdrop)return 0
  return backgrounds.findIndex(([,color,bottom])=>color===p.backdrop&&bottom===(p.backdropB||undefined))
}

export function imageSummary(p){
  const summary=[]
  const index=backdropIndex(p)
  if(index>0)summary.push("证件照背景 · "+backgrounds[index][0])
  else if(p.backImage)summary.push("证件照背景 · 本地图片")
  else if(p.backdrop)summary.push("自定义背景 · "+p.backdrop+(p.backdropB?" → "+p.backdropB:""))
  const shadow=shadows.find(([id])=>id&&id===p.shadowType)
  if(shadow&&!p.backTransparent&&(p.backImage||p.backdrop))summary.push("增加阴影 · "+shadow[1])
  if(p.sky){
    const id=Object.hasOwn(legacySkies,p.sky)?legacySkies[p.sky]:p.sky
    const label=Object.values(skyChoices).flat().find(row=>row[0]===id)?.[1]
    summary.push("换天空 · "+(label||"本地图片"))
    if(p.skyTurn)summary.push("天空旋转 · "+p.skyTurn*90+"°")
    if(p.skyMirror)summary.push("天空水平翻转")
    if(p.skyFlip)summary.push("天空垂直翻转")
  }
  return summary
}
