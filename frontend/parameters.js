import {shapeRows,wrinkleRows,pairRows,expandPairs} from "./faceSchema"
export const LOOKS={clean:"自然通透",cream:"柔光奶油",jade:"青橙电影",film:"暖调胶片",rose:"玫瑰柔雾",sea:"海盐蓝调",amber:"落日金棕",mono:"银盐黑白"}
// Each compound belongs to one group. A child value is a saved preference, not an independent effect.
export const nested={
  creaseTop:["topCoarse","topDetail"],creaseBottom:["bottomCoarse","bottomDetail"],
  bgClean:["bgCleanStrength","bgWall","bgFloor"],bgSmooth:["bgBalanceStrength","bgLevel"],
  clothEdge:["edgeProtect"],bgCrease:["bgCoarse","bgDetail"],
  repair:["repairAcne","repairSpot","repairDetail"],bags:["keepEyeRoll"],beard:["beardBlue","beardStubble"],
  denoise:["denoiseDetail"],vignette:["vignetteMid"],
  jawFix:["jawContour","jawLight"],symmetry:["symmetryFace","symmetryBody"],
  liftEyes:["liftEyesWarp","liftEyesSmooth"],liftMid:["liftMidWarp","liftMidSmooth"],liftMouth:["liftMouthWarp","liftMouthSmooth"],
  doubleChin:["chinDegree","chinShadow"],depth:["depthFeatures","depthContour"],
  faceFrequency:["fineSkin","lowSkin"],bodyFrequency:["bodyFine","bodyLow"],
  teeth:["teethBrightness","teethDesat"],eyes:["eyeWhite","eyePupil","eyeHighlight"],
  eyesRight:["eyeWhiteRight","eyePupilRight","eyeHighlightRight"],
  legLength:["legUpper","legLower"],plumpEyes:["plumpInner"],
  hairSmooth:["hairStrands"],bodySlim:["bodyFlow"],
  strayHair:["strayPerson","strayBackground"],plumpMid:["midFlat","midBright"],
  plumpForehead:["foreheadFlat","foreheadBright"],plumpNose:["noseFlat","noseBright"],plumpChin:["chinFlat","chinBright"],
  grain:["grainSize","grainSharp","grainColor","grainShadow","grainMid","grainHigh"]
}
export const parentOf=Object.fromEntries(Object.entries(nested).flatMap(([p,list])=>list.map(k=>[k,p])))
const child=(key,name,start,min=0)=>[key,name,min,100,"","",start]
export const portraitRows=[
  ["祛除瑕疵",[
    ["repair","祛斑祛痘"],["repairAcne","祛痘",0,100,"","",100],["repairSpot","祛斑",0,100,"","",100],["repairDetail","质感保留"],
    ["moles","祛痣",0,100,"toggle"],["shine","祛油光（脸部）"],["sweat","祛汗珠（脸部）"],
    ["dodge","祛黑眼圈"],["bags","祛眼袋"],["keepEyeRoll","保留卧蚕",0,100,"","",100],["noseMarks","祛鼻孔瑕疵"],["lipLine","唇纹修整"],
    ["doubleChin","祛双下巴"],child("chinDegree","祛除程度",90),child("chinShadow","阴影程度",80),["jawDefine","下颌线增强"],
    ["beard","祛胡须"],child("beardBlue","祛胡青",100),child("beardStubble","祛胡渣",100),
    ["neckLines","祛颈纹"],["beardGuard","胡型保护",0,100,"toggle"],["makeupGuard","妆容保护",0,100,"toggle"],
    ...pairRows(wrinkleRows)],"面部祛瑕疵"],
  ["皮肤调整",[
    ["flat","中性灰平整"],["depth","中性灰立体"],child("depthFeatures","五官",80),child("depthContour","轮廓",80),
    ["smooth","质感磨皮"],["faceFrequency","高低频磨皮（脸部）"],child("fineSkin","高频增强（脸部）",10,-100),child("lowSkin","低频平整（脸部）",50),
    ["bodyFrequency","高低频磨皮（身体）"],child("bodyFine","高频增强（身体）",10,-100),child("bodyLow","低频平整（身体）",50),
    ["moistSkin","水润磨皮（脸部）"],["body","水润磨皮（身体）"],["collarbone","锁骨增强"],
    ["plumpTotal","全脸丰盈"],["plumpMid","面中丰盈"],child("midFlat","面中平整程度",100),child("midBright","面中提亮程度",100),
    ["plumpForehead","额头丰盈"],child("foreheadFlat","额头平整程度",100),child("foreheadBright","额头提亮程度",100),
    ["plumpNose","鼻基底丰盈"],child("noseFlat","鼻基底平整程度",100),child("noseBright","鼻基底提亮程度",100),
    ["plumpChin","下巴丰盈"],child("chinFlat","下巴平整程度",100),child("chinBright","下巴提亮程度",100),
    ["plumpCheeks","面颊丰盈"],...pairRows([["plumpEyes","眼窝丰盈"]]),["plumpInner","眼头调整",0,100,"toggle"],["plumpBrows","眉弓丰盈"],["plumpMouth","嘴角丰盈"],
    ["skinGloss","光泽度",-100],["skinTexture","纹理度",-100],["skinDefinition","清晰度"],
    ["light","肤色透亮"],["whiteSkin","肤色美白"],["blush","皮肤红润"],
    ["even","AI肤色统一（脸部）"],["bodyEven","AI肤色统一（身体）"],["bodyMatch","肤色统一（身体）"],
    ["skinTone","肤色选择",0,8,"skinChoice"],["skinAmount","肤色程度"],
    ["skinTemp","肤色色温",-100,100,"temp"],["skinTint","肤色色调",-100,100,"magenta"],
    ["fill","AI 补光"],["softLight","柔化阴影"]],"磨皮质感"],
  ["面部重塑",shapeRows,"脸型预设"],
  ["表情管理",[["smile","微笑嘴角",-100]]],
  ["牙齿美化",[["teethClean","牙齿祛瑕疵"],["teethAlign","牙齿排齐",0,5],["teeth","牙齿美白"],child("teethBrightness","明度",70),child("teethDesat","祛黄",70),["teethLight","牙齿提亮"]]],
  ["眼睛增强",pairRows([["eyes","亮眼"],child("eyeWhite","眼白",80),child("eyePupil","眼瞳",80),child("eyeHighlight","眼睛高光",40),["iris","眼瞳增强"],["sclera","眼白净化"],["glint","眼神光"],["redEye","祛红血丝"],["glasses","眼镜祛反光"],["lidTape","祛双眼皮贴"]])],
  ["妆容调整",pairRows([
    ["contourLight","高光立体"],["contourShadow","阴影立体"],["browColor","眉毛增强",-100],
    ["eyeliner","眼妆增强",-100],["eyeMakeSat","眼妆饱和度",-100],["eyeMakeValue","眼妆明度",-100],["eyeMakeDepth","眼妆立体度"],
    ["lips","唇妆增强",-100],["lipSat","唇妆饱和度",-100],["lipValue","唇妆明度",-100],["lipDepth","唇妆立体度"],
    ["lipPaint","口红程度"],["cheekPaint","腮红程度"],["browPaint","眉色程度"],["lipTemp","唇色冷暖",-100],["cheekColor","自然腮红"]
  ])],
  ["身体皮肤",[["stretchMarks","祛妊娠纹"],["bodyRepair","身体祛瑕疵"],["babyRepair","身体祛瑕疵（婴幼儿）"],["bodyLight","身体提亮",-100],["bodyTone","身体肤色冷暖",-100]]],
  ["头发调整",[["hairDye","发色选择",0,13,"hairChoice"],["hairDyeAmount","发色程度"],["hairLight","发色明暗",-100],["hairColor","发色冷暖",-100],["hairGloss","头发光泽"],["hairSeam","发缝填充"],["crown","颅顶调整",-100],["crownTop","颅顶调整（头顶）",-100],["hairSmooth","头发柔顺"],child("hairStrands","发丝调整",100),["grayHair","祛白发"],["strayHair","祛碎发"],child("strayPerson","人物区域",100),child("strayBackground","背景区域",100)]],
  ["手部美化",[["handEven","手部中性灰"],["handVeins","祛青筋（手部）"],["handLight","手部提亮",-100],["handSlim","手部美型",-100]],null,"hands"],
  ["脚部美化",[["footEven","脚部中性灰"],["footVeins","祛青筋（脚部）"],["footLight","脚部提亮",-100]],null,"feet"],
  ["全身美型",pairRows([
    ["bodySlim","AI塑形",-100],child("bodyFlow","身型流畅",100),["torsoSlim","瘦身",-100],["height","增高"],
    ["headSize","小头",-100],["neckLength","脖子长度",-100],["neckSlim","瘦脖子",-100],["swanNeck","天鹅颈"],
    ["shoulderSlope","直角肩"],["shoulderWidth","肩膀宽度",-100],["armSlim","瘦手臂",-100],
    ["waist","瘦腰",-100],["underarm","祛副乳"],["chestLift","提胸"],["hipShape","美臀"],["torsoLength","上身长度",-100],
    ["thighSlim","瘦大腿",-100],["calfSlim","瘦小腿",-100],["legLength","长腿"],child("legUpper","大腿",80),child("legLower","小腿",100),
    ["thighLength","旧版大腿长度",-100],["calfLength","旧版小腿长度",-100],["shapeGuard","保护背景",0,100,"toggle"]
  ]),null,"pose"]
]
export const portraitStart=Object.fromEntries(portraitRows.flatMap(g=>g[1]).map(([key,,,,,,start=0])=>[key,start]))
// Older builds had two independent frequency sliders. Preserve their exact contributions at full strength.
export function upgradePortrait(input){
  if(!input||typeof input!=="object")return input
  const result={...input}
  if(input.faceFrequency==null&&(input.fineSkin!=null||input.lowSkin!=null)){
    result.faceFrequency=input.fineSkin||input.lowSkin?100:0
    result.fineSkin=input.fineSkin??0
    result.lowSkin=input.lowSkin??0
  }
  for(const section of ["faces","profiles"])if(input[section]){
    result[section]=Object.fromEntries(Object.entries(input[section]).map(([id,p])=>[id,upgradePortrait(p)]))
  }
  return result
}
export const colorRows=[
  ["白平衡",[["warmth","色温",-100,100,"temp"],["tint","色调",-100,100,"magenta"]]],
  ["影调",[["exposure","曝光",-500,500,"","ev"],["contrast","对比度",-100],["brightness","亮度",-100],["highlights","高光",-100],
    ["shadows","阴影",-100],["whites","白色",-100],["blacks","黑色",-100],["texture","纹理",-100],["clarity","清晰度",-100],
    ["vibrance","鲜艳度",-100],["dehaze","祛雾",-100],["saturation","饱和度",-100]]],
  ["细节",[["sharp","锐化",0,150],["denoise","噪点消除"],child("denoiseDetail","细节保留",50),["colorDenoise","减少杂色"]]],
  ["颗粒",[["grain","颗粒效果"],child("grainSize","颗粒大小",10),child("grainSharp","颗粒锐度",15),child("grainColor","彩色颗粒",10),child("grainShadow","阴影",30),child("grainMid","中间调",50),child("grainHigh","高光",15)]],
  ["创意色彩",[["sunset","夕阳光"],["glow","发光"],["vignette","暗角调节",-100],child("vignetteMid","中点",50)]]
]
// These values are meaningful when a region moves to a different photo.
// Source paths, thumbnails, global looks and AI tracks stay out of the mask.
export const zoneKeys=new Set([...colorRows.slice(0,3).flatMap(g=>g[1].map(row=>row[0])),"wbType","hsl","curves","levels","paramCurve","curveRanges","selective","grade","calibration","colorEditor","reference","match"])
export const clothRows=[
  ["creaseTop","上衣祛褶皱"],child("topCoarse","祛粗褶皱",100),child("topDetail","祛细褶皱",100),
  ["creaseBottom","下装祛褶皱"],child("bottomCoarse","祛粗褶皱",100),child("bottomDetail","祛细褶皱",100),
  ["clothEdge","衣服边缘平整"],["edgeProtect","道具保护",0,100,"toggle","",100],
  ["stain","衣服祛瑕疵"],["clothSweat","衣服祛汗渍"],
  ["clothLight","衣服明暗",-100],["clothSat","衣服饱和度",-100],["clothTemp","衣服色温",-100],
  ["crease","旧版 · 衣服祛细褶皱"],["fold","旧版 · 衣服祛粗褶皱"]
]
export const postRows=[["postExposure","曝光",-300,300,"","ev"],["postContrast","对比度",-100],
  ["postHighlights","高光",-100],["postShadows","阴影",-100],["postWhites","白色",-100],["postBlacks","黑色",-100],
  ["postWarmth","色温",-100,100,"temp"],["postTint","色调",-100,100,"magenta"],
  ["postVibrance","鲜艳度",-100],["postSaturation","饱和度",-100],["postFade","褪色"]]
export const postFineKeys=["curves","levels","paramCurve","curveRanges","hsl","grade"]
export const sceneRows=[
  ["bgMistake","纯色背景祛穿帮",0,100,"toggle"],["bgClean","纯色背景祛瑕疵",0,100,"toggle"],
  child("bgCleanStrength","祛瑕疵程度",100),child("bgWall","背景",100),child("bgFloor","地面",100),
  ["bgSmooth","纯色背景光影均匀",0,100,"toggle"],child("bgBalanceStrength","程度",100),["bgLevel","明度",-100],
  ["bgDeband","纯色背景祛色彩断层",0,100,"toggle"],["bgEnhance","背景增强"],
  ["blur","镜头虚化"],["bgLight","背景明暗",-100],["bgSat","背景饱和度",-100],
  ["bgCrease","背景布祛褶皱"],child("bgCoarse","祛粗褶皱",100),child("bgDetail","祛细褶皱",100)]
export const backRows=[["backEdge","边缘调整",-100],child("backOpacity","不透明度",100),
  ["backSpill","祛背景色反光",0,100,"toggle"],["backShadow","原图阴影程度"],["shadowAmount","阴影不透明度"],
  ["shadowBlur","阴影虚化"],["shadowRange","虚化范围"],["shadowGradient","渐变"],
  ["shadowX","阴影水平位移",-100],["shadowY","阴影垂直位移",-100],
  child("shadowDistance","阴影纵深",20,-100),child("shadowAngle","投射方向",5,-100)]
export const skyRows=[["skyPosition","垂直位置",-100],["skyX","水平位置",-100],["skyAngle","角度",-180,180],
  ["skyEdge","边缘过渡"],["skyFade","天空渐变"],["skyTemp","色温",-100,100,"temp"],["skyTint","色调",-100,100,"magenta"],
  ["skySat","饱和度",-100],["skyLight","亮度",-100],["skyBlur","虚化"],child("skyOpacity","不透明度",100),
  ["skyScene","景物色彩（偏向天空）",-100],["skyPerson","人物色彩（偏向天空）",-100],
  ["skyReflect","景物反射",-100],["skyWaterBlur","景物水效虚化"]]
export const imageSections=[["背景调整",sceneRows],["证件照换背景",backRows],["换天空",skyRows]]
export const backKeys=["backdrop","backImage","backName","backThumb","backdropB","backTransparent","backKeep","backBlend","backFill","backRetain","retainBlend","shadowType","shadowBlend",...backRows.map(r=>r[0])]
export const skyKeys=["sky","skyName","skyThumb","skyTurn","skyFlip","skyMirror",...skyRows.map(r=>r[0])]
export const sceneStart=Object.fromEntries([...clothRows,...sceneRows].map(([key,,,,,,start=0])=>[key,start]))
export const perspectiveRows=[["vertical","垂直",-100],["horizontal","水平",-100],["tilt","旋转",-100,100,"","tenths"],["aspect","长宽比",-100],["scale","缩放",50,200,"","percent",100],["moveX","水平偏移",-100],["moveY","垂直偏移",-100]]
export const expandRows=[["extendLeft","向左扩展",0,50,"","percent"],["extendRight","向右扩展",0,50,"","percent"],["extendTop","向上扩展",0,50,"","percent"],["extendBottom","向下扩展",0,50,"","percent"]]
export const cropKeys=["rotate","ratio","mirror","flipY","cropZoom","cropX","cropY","angle","customRatio","cropFree","extendMode","extendColor",...expandRows.map(r=>r[0])]
const keys=rows=>rows.map(x=>x[0])
export const PERSON=portraitRows.flatMap(g=>keys(g[1])).filter(k=>k!=="shapeGuard")
export const GROUPS={
  "人像精修":[...portraitRows.flatMap(g=>keys(g[1])),"profiles","lipSwatch","cheekSwatch","browSwatch"],
  "光影与色彩":[...colorRows.flatMap(g=>keys(g[1])),"style","strength","cube","auto","awb","autoExposure","aiLook","aiAmount","aiRange","cameraLook","cameraAmount","cameraAuto","curveRanges","toneLayers","zoneOrder","fixedZones","reference","referenceName","referenceThumb","match","curves","levels","hsl","grade","paramCurve","wbSample","selective","colorEditor","calibration","unify","wbType","toneZones","lens",...keys(perspectiveRows)],
  "背景调整":[...keys(sceneRows),...backKeys,...skyKeys],
  "衣物美化":keys(clothRows),
  "后期调色":[...keys(postRows),"postFine","postMasks"],
  "构图裁剪":cropKeys,
  "局部调色":["masks"],
  "创意图层":["layers"]
}
export const TRANSFER=Object.keys(GROUPS).slice(0,5)
export const PRESET_FIELDS=[...TRANSFER,"局部调色"]
export const LABELS=Object.fromEntries([...portraitRows.flatMap(g=>g[1]),...colorRows.flatMap(g=>g[1]),...clothRows,...postRows,...sceneRows,...perspectiveRows,...expandRows,
  ...backRows,...skyRows,["backTransparent","透明背景"],["shadowType","增加阴影"],["skyTurn","天空旋转"],
  ["postFine","后期调色"],["postMasks","后期局部调整"],
  ["cameraAmount","相机风格程度"],["aiAmount","AI 色彩程度"],["autoExposure","AI 校准曝光"],["awb","自动白平衡"],["toneLayers","预设蒙版"],["toneZones","分区调色"],["lookMix","滤镜保留"],["colorEditor","色彩编辑器"],["selective","可选颜色"],["calibration","原色校准"],["lens","畸变矫正"],["unify","多图色彩统一"],
  ["auto","AI 校准"],["style","滤镜"],["strength","滤镜程度"],["hsl","HSL"],["backdrop","证件照换背景"],["match","参考图追色"],["masks","局部调色"],["layers","创意图层"],["strokes","手动修图"],["curves","曲线"],["levels","色阶"],["grade","颜色分级"],["paramCurve","参数曲线"],["wbSample","吸管白平衡"],["cropZoom","裁剪"],["ratio","裁剪比例"],["rotate","旋转"],["angle","角度"],["mirror","镜像"],["flipY","垂直翻转"],["cropX","水平位置"],["cropY","垂直位置"],["profiles","人像分组"],["faces","单人精修"],["backImage","更换背景"],["sky","换天空"]
].map(([key,label])=>[key,label]))
export const groups=["女","男","儿童","长辈女","长辈男","单人","所有人"]
export function withFace(params,face,scope,changes) {
  changes=expandPairs(changes)
  if(scope==="单人"&&face>=0){
    return {faces:{...params.faces,[face]:{...params.faces?.[face],...changes}}}
  }
  function clear(sources,only){
    return Object.fromEntries(Object.entries(sources||{}).map(([id,v])=>{
      if(only&&params.faceGroups?.[id]!==only)return [id,v]
      const next={...v}
      Object.keys(changes).forEach(k=>delete next[k])
      return [id,next]
    }))
  }
  if(groups.slice(0,5).includes(scope)){
    return {profiles:{...params.profiles,[scope]:{...params.profiles?.[scope],...changes}},faces:clear(params.faces,scope)}
  }
  return {...changes,faces:clear(params.faces),profiles:clear(params.profiles)}
}
export function syncParams(source,target,groups){
  const params={...target}
  for(const group of groups){
    for(const key of GROUPS[group]){
      if(source[key]===undefined)delete params[key]
      else params[key]=source[key]
    }
    if(group==="人像精修"){
      delete params.faces
      delete params.matchFaceGroups
    }
  }
  return params
}
