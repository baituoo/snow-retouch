// Pure editing logic. Use the exact modules that are bundled into the desktop editor.
const fs=require("node:fs")
const path=require("node:path")
const assert=require("node:assert/strict")
const esbuild=require("esbuild")
const root=path.resolve(__dirname,"..")
const outfile=path.join(root,"build","test-presets.cjs")
esbuild.buildSync({bundle:true,platform:"node",format:"cjs",outfile,stdin:{
  contents:'export * from "./frontend/parameters";export * from "./frontend/zones";export * from "./frontend/presetLogic";export * from "./frontend/effects";export {sanitize} from "./frontend/presetFiles";',
  resolveDir:root}})
const {clothRows,sceneRows,sceneStart,gallery,tagNames,presetTypes,filmNames,retuneAI,orderedMasks,changeZone,colorRows,applicable,defaultMix,mixRecipe,templateFromCurrent,nested,portraitStart,portraitRows,
  TRANSFER,GROUPS,hasEdits,resetEffects,upgradePortrait,withMeasuredPresets}=require(outfile)
const {execFileSync}=require("node:child_process")
const data=JSON.parse(execFileSync(path.join(root,"runtime","python.exe"),["-B","-X","utf8","-c",
  "import pixparams,json; print(json.dumps(pixparams.resolve_local({},include_catalog=True),ensure_ascii=False))"],{cwd:root,windowsHide:true,encoding:"utf8",maxBuffer:8*1024*1024}))
const catalog=withMeasuredPresets(data.presets)
const rows=Object.values(catalog).flat()
assert.equal(Object.keys(catalog).length,11)
assert.equal(rows.length,50)
assert.equal(rows.filter(r=>r.missing).length,0)
assert.deepEqual([1,2,3,4].map(n=>rows.filter(r=>r.tag===n).length),[10,2,0,38])
assert.equal(rows.filter(r=>r.ai).length,14)
assert.equal(filmNames.size,92)
assert.equal(data.styles.length,17)
for(const name of ["旅拍-湖蓝微光","旅拍-华灯古韵","旅拍-草原旷野","旅拍-苗寨银辉","旅拍-西域沙漠"]){
  const v=rows.find(r=>r.name===name).params
  assert.deepEqual([v.eyes,v.eyeWhite,v.eyeWhiteRight,v.eyePupil,v.eyePupilRight],[40,80,100,45,80],name)
}
for(const name of ["孕妇-自然通用","孕妇-身型美化"]){
  const v=rows.find(r=>r.name===name).params
  assert.deepEqual([v.legLength,v.legUpper,v.legLower],[17,80,80])
}
assert.equal(rows.find(r=>r.name==="全家福-自然").params.profiles.男.glasses,100)
const plump=rows.find(r=>r.name==="旅拍-华灯古韵").params
assert.deepEqual([plump.plumpTotal,plump.plumpForehead,plump.plumpInner],[25,20,100])
assert(hasEdits({masks:[{active:true,hsl:{2:[0,31,4]}}]}))
assert(hasEdits({masks:[{active:true,curves:{rgb:[[0,0],[89,101],[255,255]]}}]}))
assert(!hasEdits({masks:[{active:false,grade:{mid:{s:100}}}]}))
assert(!hasEdits({masks:[{type:"brush",strokes:[{mode:"paint"}]}]}))
assert.deepEqual(catalog["胶片"].map(r=>r.name),["胶片人像-富士NC","胶片人像-富士NN","胶片人像-徕卡M9","胶片人像-哈苏蓝","胶片人像-理光正片","胶片人像-理光负片","胶片人像-全能400","胶片-蓝冰","胶片-暖阳"])
assert.deepEqual(catalog["胶片"].slice(0,7).map(r=>r.params.cameraLook),[2,1,6,7,3,4,5])
assert.equal(catalog["胶片"][0].params.warmth,7)
assert.equal(catalog["胶片"][0].params.tint,-1)
assert.equal(catalog["胶片"][2].params.warmth,9)
assert.equal(catalog["胶片"][2].params.tint,3)
assert.deepEqual(rows.filter(r=>r.params.style).map(r=>[r.name,r.params.style,r.params.strength]),[["婚礼跟拍","ft19",80],["写真-清冷古风","ft43",50]])
assert.equal(rows.filter(r=>r.name.startsWith("旅拍-")&&!r.missing).length,13)
assert(!Object.keys(catalog).some(name=>/滤镜|本机|AI 调色/.test(name)))
assert.deepEqual(presetTypes.map(r=>r[1]),["全部预设","人像预设","色彩预设","AI色彩预设","组合预设"])
const fields=new Set(TRANSFER.flatMap(g=>GROUPS[g]))
const ids=new Set()
const byName=name=>rows.find(r=>r.name===name)
const selected=byName("旅拍-湖蓝微光")
const base={repair:40,repairAcne:26,repairSpot:17,bodyLight:15,teeth:38,eyes:17,
  exposure:-24,style:"cream",strength:34,highlights:11,hsl:{0:[10,10,-25]},
  postTint:5,ratio:"1:1",layers:[{mode:"text"}],strokes:[{mode:"protect"}],
  profiles:{"男":{repair:30,repairAcne:11}},faces:{1:{repair:80,teeth:55}},faceGroups:{0:"男",1:"男"}}
const snapshot=JSON.stringify(base)
const failedPair=Object.values(withMeasuredPresets([])).flat().find(r=>r.name==="写真-清冷古风")
assert(failedPair.missing)
const mix=(row,extra={},start=base,scope,face)=>mixRecipe(start,row,{...defaultMix,...extra},scope,face)
assert.deepEqual(mix(failedPair),base)
{
  const recipe={...selected,sourceGroups:{0:"女",1:"男",2:"女",3:"男",4:"未知",abc:"男"}}
  const state={faceGroups:{1:"女",2:""}}
  const out=mix(recipe,{},state)
  assert.deepEqual(out.faceGroups,{0:"女",1:"女",2:"",3:"男"})
  assert.deepEqual(state.faceGroups,{1:"女",2:""})
  for(const change of [{channel:"color"},{portrait:0}])assert.deepEqual(mix(recipe,change,state).faceGroups,state.faceGroups)
  assert.deepEqual(mix(recipe,{},state,"单人",1).faceGroups,state.faceGroups)
  assert.deepEqual([out.crown,out.crownTop,out.shoulderWidth],[15,15,35])
  const male=out.profiles["男"]
  assert.deepEqual([male.shoulderWidth,male.shoulderWidthRight],[50,-63])
  const half=mix(recipe,{portrait:50},{})
  assert.equal(half.profiles["男"].shoulderWidth,25)
  assert(Math.abs(half.profiles["男"].shoulderWidthRight+31.5)<=.5)
  const removed=resetEffects(out,"portrait")
  assert.deepEqual(removed.faceGroups,out.faceGroups)
  for(const key of ["crown","crownTop","shoulderWidth","shoulderWidthRight","profiles"])assert.equal(removed[key],undefined)
}
for(const r of rows){
  assert(applicable(r,"all").length,r.name)
  for(const k of Object.keys(r.params))assert(fields.has(k),r.name+": "+k)
  const out=mix(r)
  if(r.missing)assert.deepEqual(out,base)
  assert.deepEqual(out.layers,base.layers)
  assert.deepEqual(out.strokes,base.strokes)
  assert.equal(out.ratio,base.ratio)
  assert.deepEqual(mix(r,{color:0,portrait:0}),base)
  assert.deepEqual(mix(r,{channel:"portrait"}).hsl,base.hsl)
  assert.deepEqual(mix(r,{channel:"color"}).faces,base.faces)
  assert.equal(mix(r,{channel:"color"}).repair,40)
  for(const level of [1,25,50,77,99]){
    const value=mix(r,{portrait:level,color:level})
    assert(!JSON.stringify(value).includes("null"),r.name)
  }
  ids.add(r.id)
}
assert.equal(snapshot,JSON.stringify(base))
const lutBase={...base,style:"cube",cube:"existing",strength:89,toneZones:{background:{lookMix:44,exposure:-19}}}
for(const r of rows.filter(r=>!r.missing&&r.tag!==1&&!r.params.style)){
  assert.equal(r.params.style,undefined,r.name)
  assert.equal(r.params.strength,undefined,r.name)
  for(const percent of [1,42,83,100]){
    for(const previous of [base,lutBase,{}]){
      const merged=mix(r,{color:percent,portrait:percent},previous)
      for(const k of ["style","strength","cube"])assert(!Object.hasOwn(merged,k),r.name+" "+k)
      const onlyPortrait=mix(r,{channel:"portrait",portrait:percent},previous)
      for(const k of ["style","strength","cube","toneZones","hsl","postTint"])assert.deepEqual(onlyPortrait[k],previous[k])
    }
  }
  assert.deepEqual(mix(r,{color:0,portrait:0},lutBase),lutBase)
}
const manual={kind:"external",partial:"film",params:{style:"ft19",strength:80}}
const applied=mix(manual,{color:45},lutBase)
assert.equal(applied.style,manual.params.style)
assert.equal(applied.strength,Math.round(manual.params.strength*.45))
assert.equal(applied.cube,undefined)
assert.equal(applied.repair,lutBase.repair)
const saved={kind:"custom",params:{style:"cube",cube:"user-file",strength:63}}
assert.equal(mix(saved,{},base).cube,"user-file")
assert.equal(mix(saved,{color:50},base).strength,32)
assert.equal(mix({kind:"external",params:{style:"none",strength:0}},{color:5},lutBase).cube,undefined)
assert.equal(mix({kind:"custom",fields:[TRANSFER[0]],params:{repair:51}}, {},lutBase).cube,"existing")
const measured=withMeasuredPresets([
  {key:"a",verified:["质感肌"],record:true,clearColor:true,params:{repair:80,repairAcne:100,repairSpot:100}},
  {key:"b",verified:["旅拍-锦绣"],look:"AI Look",params:{eyes:50}}
])
const skin=measured["肤质肤色"][0]
const source={...lutBase,tilt:19,vertical:13,masks:[{id:"user"}]}
const effect=mix(skin,{},source)
assert.equal(effect.repair,80)
assert.equal(effect.repairSpot,100)
for(const k of ["style","strength","cube","toneZones","exposure","hsl","postTint"])assert.deepEqual(effect[k],source[k],k)
for(const k of ["tilt","vertical","masks","ratio"])assert.deepEqual(effect[k],source[k])
assert.equal(mix(skin,{channel:"portrait"},source).cube,"existing")
assert.deepEqual(mix(skin,{portrait:0},source),source)
assert.deepEqual(measured["旅拍"].find(r=>r.name==="旅拍-锦绣").params,{eyes:50})
assert.equal(gallery["旅拍"].length,13)
assert.equal(mix(selected,{portrait:62,color:83},{}).repair,43)
const baby=mix(byName("新生儿"),{},{repair:38,profiles:{"男":{hairSeam:51}}})
assert.equal(baby.repair,38)
assert.equal(baby.profiles["男"].hairSeam,51)
assert.equal(baby.profiles["儿童"].babyRepair,80)
assert.equal(mix(byName("新生儿"),{},base,"男"),base)
const men=mix(selected,{},{},"男")
assert.equal(men.profiles["男"].beard,30)
assert.equal(men.profiles["男"].bodyRepair,30)
assert.equal(men.bodyRepair,undefined)
for(const name of ["富士NC","富士NN","理光正片","理光负片","全能400"]){
  const r=byName("胶片人像-"+name)
  const clean=mix(r,{},{})
  assert.equal(clean.chestLift,undefined)
  assert.equal(clean.crownTop,undefined)
  assert.equal(clean.style,undefined)
  const prior={chestLift:14,crownTop:-12,profiles:{"男":{chestLift:9,crownTop:0}},faces:{0:{crownTop:24,chestLift:0}}}
  for(const portrait of [40,100]){
    const next=mix(r,{portrait},prior)
    for(const k of ["chestLift","crownTop"]){
      assert.equal(next[k],prior[k])
      assert.equal(next.profiles["男"][k],prior.profiles["男"][k])
      assert.equal(next.faces[0][k],prior.faces[0][k])
    }
  }
}
const desert=mix(byName("旅拍-西域沙漠"),{},{})
assert.equal(desert.footVeins,100)
assert.equal(desert.profiles["男"].sweat,10)
for(const r of catalog["旅拍"].filter(item=>item.retain)){
  const clean=mix(r,{},{})
  assert.equal(clean.footVeins,undefined)
  assert.equal(clean.profiles["男"].sweat,undefined)
  const previous={...desert,faces:{0:{sweat:59,footVeins:0}}}
  for(const percent of [40,100]){
    const next=mix(r,{portrait:percent},previous)
    assert.equal(next.footVeins,100)
    assert.equal(next.profiles["男"].sweat,10)
    assert.deepEqual(next.faces[0],previous.faces[0])
  }
}
assert.equal(mix(byName("旅拍-湖蓝微光"),{},desert).footVeins,undefined)
const babyVisit=mix(byName("新生儿-爱婴上门"),{},{marionette:19,stain:71})
assert.equal(babyVisit.marionette,19)
assert.equal(babyVisit.stain,71)
assert.equal(mix(selected,{portrait:62,color:83},{}).strength,undefined)
assert.equal(mix(selected,{portrait:50}).profiles["男"].repair,40)
assert.equal(mix(selected,{portrait:50}).faces[1].repair,65)
assert.equal(mix(selected,{}).faces,undefined)
assert.equal(mix(selected,{}).faceGroups,base.faceGroups)
assert.equal(selected.params.profiles["男"].repair,50)
const migrated=mix(byName("胶片-蓝冰"),{},mix(selected))
assert.equal(migrated.repair,70)
assert.equal(migrated.aiLook,1)
assert.equal(migrated.highlights,-20)
const brocade={...byName("旅拍-锦绣").params,warmth:1,tint:1,wbType:8}
for(const name of ["胶片-暖阳","胶片-蓝冰","旅拍-薄雾","旅拍-远山","油画-浓郁"]){
  const kept=mix(byName(name),{},brocade)
  assert.deepEqual([kept.aiLook,kept.aiAmount,kept.warmth,kept.tint,kept.wbType],[12,70,1,1,8])
  assert.deepEqual(kept.toneZones,brocade.toneZones)
  const tuned=retuneAI(kept,21)
  for(const field of ["hsl","exposure","paramCurve","curves","contrast","highlights"])assert.deepEqual(tuned[field],kept[field])
  assert.equal(mix(byName(name),{},{}).warmth,undefined)
}
assert.equal(mix(byName("婚礼跟拍"),{},brocade).warmth,undefined)
assert.equal(mix(byName("胶片-蓝冰"),{color:150},{}).highlights,-30)
assert.deepEqual(migrated.hsl[1],[0,10,10])
assert.deepEqual(migrated.curves.g[1],[64,65])
assert.equal(orderedMasks(selected.params).length,7)
assert.deepEqual(orderedMasks(selected.params).map(m=>m.name),["嘴唇","衣服","天空","水面","皮肤","全部背景","全部人物"])
assert.equal(orderedMasks(byName("旅拍-西域沙漠").params).length,9)
const localEdit=changeZone(selected.params,"layer:2",{warmth:-44})
assert.equal(localEdit.toneLayers[2].params.warmth,-44)
assert.equal(localEdit.toneLayers[0],selected.params.toneLayers[0])
assert.notEqual(localEdit.toneLayers[2],selected.params.toneLayers[2])
assert.equal(mix(selected,{color:50},{}).toneLayers[0].params.warmth,4)
assert.deepEqual(mix(selected,{color:50},{}).toneLayers[0].parts,[11,2])
const withAI=retuneAI(selected.params,52)
assert.equal(withAI.aiAmount,52)
assert.deepEqual(retuneAI(withAI,100),selected.params)
assert.equal(retuneAI({...withAI,exposure:144},100).exposure,144)
assert.deepEqual(mix(byName("原生肌"),{},withAI).aiRange,withAI.aiRange)
assert.deepEqual(mix(byName("胶片人像-徕卡M9"),{},withAI).aiRange,undefined)
const graduated=mix(byName("毕业照"),{},withAI)
assert.equal(graduated.aiLook,1)
assert.deepEqual(graduated.toneZones,withAI.toneZones)
assert(!graduated.curves&&!graduated.hsl&&!graduated.style)
assert(!mix(byName("毕业照"),{},{}).aiLook)
const cold=mix(byName("写真-清冷古风"),{},{})
assert.equal(cold.style,"ft43")
assert.equal(cold.strength,50)
const summer=mix(byName("油画-夏日"),{},cold)
assert.equal(summer.aiLook,1)
assert.equal(summer.style,undefined)
assert.deepEqual(summer.toneZones,cold.toneZones)
assert.equal(Object.keys(summer.hsl).length,5)
const dark=mix(byName("油画-浓郁"),{},summer)
assert.equal(Object.keys(dark.hsl).length,8)
assert.deepEqual(Object.keys(dark.curves).sort(),["b","g","r","rgb"])
assert.equal(dark.grain,30)
assert.equal(dark.style,undefined)
for(const [key,children] of Object.entries(nested)){
  const group=[...portraitRows,...colorRows,['衣物',clothRows],['背景',sceneRows]].find(g=>g[1].some(r=>r[0]===key))
  assert(group)
  const inactive={}
  for(const name of children){
    assert(group[1].some(r=>r[0]===name))
    inactive[name]=(portraitStart[name]??sceneStart[name])?0:50
  }
  assert(!hasEdits(inactive),key)
  assert(hasEdits({...inactive,[key]:50}),key)
  assert(!hasEdits({profiles:{"男":inactive}}),key)
}
for(const name of ["婚纱-浅色内景","婚纱-深色内景"]){
  const dress=mix(byName(name),{},{crease:22,fold:21})
  assert.deepEqual(["creaseTop","topCoarse","topDetail","creaseBottom","bottomCoarse","bottomDetail","clothEdge","edgeProtect"].map(k=>dress[k]),[50,100,100,50,100,100,80,100])
  assert.equal(dress.crease,undefined)
  assert.equal(dress.fold,undefined)
  assert.equal(mix(byName(name),{channel:"color"},{creaseTop:13}).creaseTop,13)
  const partial=mix(byName(name),{portrait:50},{})
  assert.equal(partial.creaseTop,25)
  assert.equal(partial.topDetail,100)
  assert.equal(partial.clothEdge,40)
  assert.equal(partial.edgeProtect,100)
}
const grouped={params:{repair:100,repairAcne:100,repairDetail:100,profiles:{"男":{repair:50,repairAcne:51,repairSpot:51}}}}
const blank={faceGroups:{1:"男"}}
const item=mix(grouped,{portrait:50},blank,"单人",1)
assert.deepEqual(item.faces[1],{repair:25,repairAcne:51,repairSpot:51,repairDetail:100})
assert.deepEqual(templateFromCurrent(item,[TRANSFER[0]],true,"单人",1),item.faces[1])
const next=mix(selected,{},base,"单人",1)
assert.equal(next.faces[1].repairAcne,70)
assert.equal(next.faces[1].repairSpot,70)
assert.equal(next.faces[1].repair,50)
assert.equal(next.repair,base.repair)
const edit=mix(selected)
const {sanitize,aiSource,retargetAI,resolveSaved,presetReference,editedRow}=require(outfile)
const {lookGroups,applyLook,removeLook,lookName}=require(outfile)
assert.deepEqual(Object.keys(lookGroups),["自然","相机模拟","影调","质感","氛围","电影","胶片"])
assert.deepEqual(data.styles.map(r=>r.name),Object.values(lookGroups).flat().filter(r=>r.lookNo).map(r=>r.name))
for(const row of data.styles)assert.equal(lookName(row.params),row.name)
for(const {cameraNo,name} of lookGroups["相机模拟"]){
  const camera=sanitize({cameraLook:cameraNo,cameraAmount:100})
  assert.equal(lookName(camera),name)
}
for(const id of [0,8,15,10.5,"11"])assert(!sanitize({cameraLook:id}).cameraLook)
{
  const {retuneCamera,toggleMeter}=require(outfile)
  const profile=catalog["胶片"].find(item=>item.params.cameraLook===2).params
  assert.deepEqual([profile.awb,profile.autoExposure,profile.vignette,profile.grain],[100,100,-45,60])
  const meter={warmth:0,tint:-1,exposure:65}
  const applied={...profile,...meter,wbType:8,cameraAuto:meter}
  const target={warmth:-4,tint:-3,exposure:90}
  assert.equal(aiSource(applied),"camera-2")
  const tuned=retuneCamera(applied,48)
  assert.deepEqual([tuned.grain,tuned.vignette,tuned.cameraAmount],[29,-45,48])
  assert.equal(retuneCamera({...tuned,grain:34},200).grain,65)
  assert.equal(retuneCamera(retuneCamera(applied,0),100).grain,60)
  const delta={...tuned,exposure:38,warmth:3,tint:0}
  const current=retargetAI(delta,{cameraLook:2,cameraAuto:target})
  assert.deepEqual([current.warmth,current.tint,current.exposure,current.grain],[-1,-2,63,29])
  assert.equal(retargetAI(delta,{cameraLook:3,cameraAuto:target}),null)
  const saved=resolveSaved({adaptive:true,params:delta},{cameraAuto:target})
  assert.deepEqual(saved.params,current)
  const off={...applied,...toggleMeter(applied,"autoExposure",false)}
  assert.equal(off.exposure,0)
  assert.equal(toggleMeter(off,"autoExposure",true).exposure,65)
  assert.equal(retargetAI(off,{cameraLook:2,cameraAuto:target}).exposure,0)
  const free=removeLook(tuned)
  for(const field of ["cameraAuto","grain","cameraLook","vignette","vignetteMid","awb","autoExposure","exposure","warmth","tint","wbType"])assert.equal(free[field],undefined,field)
  assert.equal(removeLook(delta).exposure,38)
  assert.equal(removeLook(delta).warmth,3)
  assert.deepEqual(sanitize({...applied,cameraAuto:{...meter,path:"ignore"}}).cameraAuto,meter)
  for(const bad of [null,{...meter,exposure:1050},{...meter,tint:"1"},{exposure:12}]){
    assert.equal(sanitize({cameraLook:2,cameraAuto:bad}).cameraAuto,undefined)
  }
  assert.equal(sanitize({cameraAuto:meter}).cameraAuto,undefined)
}
const cc=applyLook({...lutBase,lens:45},{params:{cameraLook:11,cameraAmount:100,awb:100}})
assert.equal(cc.lens,45);assert.equal(cc.awb,100);assert.equal(cc.repair,base.repair)
for(const key of ["style","strength","cube","toneZones","autoExposure","exposure"])assert.equal(cc[key],undefined)
assert.equal(removeLook(cc).awb,undefined)
const natural=applyLook({...cc,style:"ft42",strength:70},data.styles[1])
assert.equal(natural.aiLook,2)
for(const key of ["style","cube","awb","autoExposure","cameraLook","cameraAmount"])assert.equal(natural[key],undefined)
assert.equal(natural.repair,base.repair)
const shifted=applyLook({...natural,toneZones:{...natural.toneZones,background:{highlights:(natural.aiRange.baseZones.background?.highlights||0)-1,exposure:(natural.aiRange.baseZones.background?.exposure||0)+5}}},data.styles[0])
assert.equal(shifted.toneZones.background.highlights,(data.styles[0].params.toneZones?.background?.highlights||0)-1)
assert.equal(shifted.toneZones.background.exposure,(data.styles[0].params.toneZones?.background?.exposure||0)+5)
assert.equal(removeLook(shifted).toneZones.background.exposure,5)
const savedReceipt=presetReference({recipe:{...selected,preview:"discard",params:{...selected.params,cube:"discard",backImage:"discard",referenceThumb:"discard"}},mix:defaultMix,scope:"所有人",face:-1})
assert.equal(JSON.stringify(savedReceipt).includes("discard"),false)
assert.equal(savedReceipt.recipe.params.aiRange,undefined)
assert.deepEqual(savedReceipt.recipe.params.toneLayers,selected.params.toneLayers)
const changedRow=editedRow({applied:savedReceipt},{contrast:39})
assert.equal(changedRow.applied.changed,true)
assert.equal(changedRow.applied.recipe.name,selected.name)
assert.equal(editedRow(changedRow,{},null).applied,undefined)
// Unlike ordinary copy/paste, adaptive use changes only matching AI controls.
// Intentionally-zero values must not be confused with unmodified sliders.
{
  const key=selected.name
  const v=selected.params
  assert.equal(aiSource(v),key)
  assert.equal(aiSource({aiLook:v.aiLook}),"")
  const changed=structuredClone(v)
  for(const stop of ["low","origin","high"]){
    const q=changed.aiRange[stop]
    q.exposure=(q.exposure||0)+35
    q.contrast=(q.contrast||0)+6
    q.toneZones.subject.exposure=(q.toneZones.subject.exposure||0)-8
    q.toneZones.background.exposure=(q.toneZones.background.exposure||0)+6
  }
  Object.assign(changed,changed.aiRange.origin)
  const from={...v,contrast:0,style:"ft19",strength:11,toneZones:{...v.toneZones,subject:{...v.toneZones.subject,exposure:84}}}
  const result=retargetAI(from,changed)
  assert.equal(result.contrast,0)
  assert.equal(result.exposure,changed.exposure)
  assert.equal(result.toneZones.subject.exposure,84)
  assert.equal(result.toneZones.background.exposure,changed.toneZones.background.exposure)
  assert.equal(result.style,"ft19");assert.equal(result.strength,11)
  assert.equal(retargetAI(v,{...changed,aiLook:9}),null)
  assert.equal(retargetAI(v,{...changed,aiRange:{...changed.aiRange,recipe:"ai-1"}}),null)
  const custom={name:"custom",params:from,adaptive:true}
  const library={presets:[{params:changed,basis:"matched"}]}
  assert.equal(resolveSaved(custom,{}).fixedFallback,true)
  assert.equal(resolveSaved(custom,library).basis,"matched")
  assert.equal(resolveSaved({...custom,adaptive:false},library).params,from)
  assert.deepEqual(resolveSaved(custom,library).params,result)
  const manual={...data.styles[0].params}
  assert.equal(aiSource(manual),"ai-"+manual.aiLook)
  assert.equal(resolveSaved({...custom,params:manual},data).fixedFallback,undefined)
  const previous={exposure:-50,reference:"ignore",style:"ft19",repair:50}
  const partial=mix(selected,{color:68},previous)
  const partialTarget=mix({...selected,params:changed},{color:68},previous)
  assert.equal(aiSource(partial),key)
  assert.deepEqual(partial.aiRange.blends,[{base:{exposure:-50},percent:68}])
  assert.deepEqual(sanitize(partial).aiRange,partial.aiRange)
  assert.deepEqual(retargetAI(partial,changed),partialTarget)
  const mod=retuneAI(partial,42)
  assert.deepEqual(retargetAI(mod,changed),retuneAI(partialTarget,42))
  const malformed={...v,aiRange:{...v.aiRange,recipe:"unexpected"}}
  assert.equal(aiSource(sanitize(malformed)),"")
  const hslSource={...from,aiRange:{...from.aiRange,origin:{hsl:{2:[10,5,0]}}},hsl:{2:[10,0,-8]}}
  const hslTarget={...changed,aiRange:{...changed.aiRange,origin:{hsl:{2:[11,9,-5]}}}}
  assert.deepEqual(retargetAI(hslSource,hslTarget).hsl,{2:[11,0,-8]})
  const zero={...v}
  delete zero.exposure
  assert.equal(retargetAI(zero,changed).exposure,undefined)
}
for(const r of rows.filter(r=>!r.missing)){
  const v=mix(r,{},{}),z=v.toneZones
  assert.deepEqual(sanitize(v),v,r.name+" backup round trip")
  assert.deepEqual(resetEffects(v,"portrait").toneZones,z)
  assert.equal(resetEffects(v,"color").toneZones,undefined)
  assert.equal(resetEffects(v,"color").toneLayers,undefined)
  assert.deepEqual(mix(r,{channel:"color"},{}).toneZones,z)
  assert.equal(mix(r,{channel:"portrait"},{}).toneZones,undefined)
  assert.deepEqual(templateFromCurrent(v,[TRANSFER[1]]).toneZones,z)
  if(v.aiRange)assert.deepEqual(retuneAI(retuneAI(v,32),v.aiAmount),v,r.name+" AI round trip")
  if(v.aiRange){
    const low=mix(r,{color:58},{exposure:30})
    assert.equal(low.aiAmount,v.aiAmount)
    assert.deepEqual(retuneAI(retuneAI(low,26),low.aiAmount),low,r.name+" AI at partial preset strength")
    const edited={...low,exposure:-156}
    assert.equal(retuneAI(edited,0).exposure,-156)
  }
}
assert.deepEqual(sanitize({toneLayers:[{parts:[999999],params:{exposure:14}},{parts:[11,2],params:{warmth:-155,repair:80}}]}),{toneLayers:[{parts:[11,2],order:0,params:{warmth:-100}}]})
assert.deepEqual(mix(selected,{}, {masks:[{id:"manual"}]}).masks,[{id:"manual"}])
assert.equal(hasEdits({toneZones:{subject:{active:false,warmth:70}}}),false)
assert(hasEdits({toneZones:{background:{exposure:6}}}))
assert.deepEqual(sanitize({toneZones:{subject:{warmth:105,lookMix:90,active:false,repair:80,toneZones:{}},test:{tint:2}}}),
  {toneZones:{subject:{warmth:100,lookMix:90,active:false}}})
assert.deepEqual(mix({params:{grade:{mid:{h:240,s:50},blend:70}}},{color:50},{}).grade,
  {mid:{h:240,s:25},blend:60})
for(const [which,test,gone] of [["color","repair","warmth"],["portrait","warmth","repair"],["post","warmth","postFade"]]){
  const result=resetEffects(edit,which)
  assert.equal(result[test],edit[test])
  assert.equal(result[gone],undefined)
}
assert.deepEqual(resetEffects(edit),{faceGroups:base.faceGroups})
assert.deepEqual(upgradePortrait({fineSkin:34}),{faceFrequency:100,fineSkin:34,lowSkin:0})
const curve=mix({params:{curves:{rgb:[[0,0],[90,100],[255,255]]}}},{color:50},
  {curves:{rgb:[[0,0],[90,80],[255,255]],b:[[0,20],[255,255]]}}).curves
assert.deepEqual(curve.rgb[1],[90,90])
assert.deepEqual(curve.b[0],[0,10])
console.log("Preset tests passed",JSON.stringify({groups:Object.keys(gallery).length,entries:rows.length,unique:ids.size,compound:Object.keys(nested).length}))

// Selection geometry never fades or picks up external file references.
{
  const {sanitize}=require(outfile)
  const brush={type:"brush",subtract:true,feather:0,strokes:[{mode:"paint",amount:83,density:39,feather:30,radius:.032,points:[[.24,.4],[.31,.43]]}]}
  const stack={type:"stack",opacity:74,invert:false,feather:12,components:[{type:"preset",parts:[102],feather:0},brush]}
  const ref={avg:[45,6,-1],std:[7,4,8],tone:[1,26,45,92,123,180,245]}
  const settings={colorEditor:{sample:[118,87,63],soft:24,h:20},selection:stack,maskName:"浅水区",reference:ref,match:50}
  const params={toneLayers:[{parts:[102],order:0,params:settings}],toneZones:{subject:{selection:stack,exposure:33}},
    masks:[{...stack,id:"mask-0",active:true,custom:true,name:"自定义-1",contrast:53}]}
  assert.deepEqual(sanitize(params),params)
  const demo={fields:["局部调色",TRANSFER[1]],params}
  const stored=presetReference({recipe:demo,mix:defaultMix,scope:"所有人",face:-1})
  assert.equal(stored.recipe.params.masks[0].contrast,53)
  assert.equal(stored.recipe.params.toneLayers[0].params.selection.components[1].subtract,true)
  assert.doesNotMatch(JSON.stringify(stored),/strokes|points|referenceThumb|"reference"/)
  assert.equal(demo.params.masks[0].components[1].strokes[0].points.length,2)
  const halfway=mixRecipe({repair:39},demo,{...defaultMix,color:50})
  assert.equal(halfway.repair,39)
  assert.deepEqual(halfway.masks[0].components,stack.components)
  assert.equal(halfway.masks[0].opacity,37)
  assert.deepEqual(halfway.toneLayers[0].params.selection,stack)
  assert.deepEqual(halfway.toneZones.subject.selection,stack)
  assert.deepEqual(mixRecipe({repair:39},demo,{...defaultMix,channel:"portrait"}),{repair:39})
  const invalid={...stack,components:[...stack.components,{type:"unknown",subtract:true}]}
  assert.deepEqual(sanitize({masks:[invalid],toneLayers:[{parts:[102],params:{selection:invalid,contrast:100}}]}),{})
  const clean=sanitize({masks:[{...stack,name:"x:/folder/",external:"file",reference:{...ref,path:"secret"},referenceThumb:"data:image/fake",active:true}]})
  assert.deepEqual(clean.masks[0].reference,ref)
  assert(!JSON.stringify(clean).includes("secret")&&!JSON.stringify(clean).includes("fake")&&!JSON.stringify(clean).includes("folder"))
  console.log("Mask geometry and local grade round trip passed")
}
