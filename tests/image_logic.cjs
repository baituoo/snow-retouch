// Pure desktop state transitions. No browser, user profile or external files.
const path=require("node:path")
const assert=require("node:assert/strict")
const root=path.resolve(__dirname,"..")
const outfile=path.join(root,"build","test-image-panel.cjs")
require("esbuild").buildSync({bundle:true,platform:"node",format:"cjs",outfile,stdin:{
  contents:['imageSchema','portraitScope','parameters','presetLogic','presetFiles','effects','transferLogic']
    .map(name=>'export * from "./frontend/'+name+'"').join(";"),resolveDir:root}})
const {backKeys,skyKeys,backgrounds,backdropIndex,skyChoices,builtInSky,shadowRecipe,shadows,castKeys,
  replaceKeys,templateFromCurrent,TRANSFER,sanitize,resetEffects,hasEdits,mixRecipe,defaultMix,
  portraitTarget,portraitSuggestions,scopedFacePatch,matchTransferredGroups,pasteEffects,syncParams,
  presetReference,imageSummary}=require(outfile)

const catalog=Object.values(skyChoices).flat()
assert.equal(backgrounds.length,32)
assert.equal(catalog.length,96)
assert.equal(new Set(catalog.map(([id])=>id)).size,96)
for(const [id] of catalog)assert.deepEqual(sanitize({sky:id}),{sky:id})
for(const sky of ["blue","sunset","night"]){
  assert.equal(builtInSky.has(sky),true)
  assert.deepEqual(sanitize({sky}),{sky})
}
for(const sky of ["blue-31","night-12","bright-00","sunset-0001","blue-1.jpg","file:///C:/test.png","D:/foo.jpg",[],null,0]){
  assert.deepEqual(sanitize({sky}),{})
}
for(const [i,[,backdrop,backdropB]] of backgrounds.entries())
  assert.equal(backdropIndex(i===1?{backTransparent:true}:{backdrop,backdropB}),i)
assert.equal(backdropIndex({backImage:"test.png"}),-1)
const p={bgMistake:100,bgClean:100,bgFloor:0,bgWall:50,bgLevel:-12,backdrop:"#438edb",backdropB:"#ffffff",
  backKeep:"person",backBlend:"multiply",shadowBlend:"soft",backRetain:true,backShadow:50,backOpacity:87,
  sky:"bright-19",skyTurn:3,skyMirror:true,skyFlip:false,skyAngle:-169,skyEdge:70,skyPerson:-63,skyReflect:20,
  ...shadowRecipe(shadows[1])}
assert.equal(p.shadowBlur,100)
assert.equal(p.shadowAngle,35)
assert.equal(p.shadowY,-3)
assert.equal(shadowRecipe(shadows[2]).shadowRange,50)
assert.equal(shadowRecipe(shadows[3]).shadowX,6)
const raw={...p,backName:"private",backThumb:"private",backImage:"C:/private.jpg",skyName:"private",skyThumb:"private",faceGroups:{0:"女"}}
const saved=templateFromCurrent(raw,[TRANSFER[2]])
assert.deepEqual(sanitize(saved),p)
const receipt=presetReference({recipe:{name:"test",params:raw,fields:[TRANSFER[2]]},scope:"所有人",face:-1,mix:defaultMix})
assert(!JSON.stringify(receipt).includes("private"))
assert.equal(receipt.recipe.params.sky,"bright-19")
assert(imageSummary(receipt.recipe.params).includes("换天空 · 明亮蓝天19"))
assert(!JSON.stringify(imageSummary({...raw,sky:"D:/private.jpg"})).includes("private"))
assert.deepEqual(sanitize({backdrop:"#ffffff",backTransparent:true,backdropB:"#000000"}),{backTransparent:true})
assert.deepEqual(sanitize({backBlend:"bogus",shadowType:"unknown",skyFlip:"1",skyAngle:999,skyTemp:-200,backKeep:"any"}),{skyAngle:180,skyTemp:-100})
assert.deepEqual(sanitize({sky:"C:/src.png",skyThumb:"private",backName:"private",backThumb:"private",backImage:"Z:/image.jpg"}),{})
const synced=syncParams(p,{backTransparent:true,skyName:"old",skyThumb:"old",slim:28},[TRANSFER[2]])
assert.deepEqual(synced,{...p,slim:28})
assert.equal(hasEdits({backTransparent:true}),true)
assert.equal(hasEdits({backTransparent:true,backOpacity:0}),false)
assert.equal(hasEdits({bgWall:50,bgClean:0,bgLevel:42,skyTurn:2,shadowBlur:50}),false)
assert.equal(hasEdits({sky:"blue-5",skyOpacity:0}),false)
assert.equal(hasEdits({sky:"blue-5"}),true)
const noSky=replaceKeys(synced,skyKeys)
assert(!noSky.sky&&!noSky.skyTurn&&!noSky.skyPerson&&noSky.backdrop)
const noShadow=replaceKeys(noSky,castKeys)
assert(!noShadow.shadowType&&!noShadow.shadowAmount&&noShadow.backShadow)
const noBack=replaceKeys(noShadow,backKeys)
assert(!noBack.backdrop&&!noBack.backOpacity&&!noBack.backRetain&&noBack.bgClean)
assert.equal(noBack.slim,28)
console.log("PASS sky and ID catalogues, reset isolation, source privacy, preset validation and sync")

const faces=[{group:"男",box:[0,.1,.2,.3]},{group:"女",box:[.3,.1,.8,.9]},{group:"儿童"}]
assert.deepEqual(portraitTarget([]),["所有人",-1])
assert.deepEqual(portraitTarget([{group:""}]),["单人",0])
assert.deepEqual(portraitTarget(faces.slice(0,2)),["女",-1])
assert.deepEqual(portraitTarget(faces,{0:"长辈男",2:""}),["长辈男",-1])
assert.deepEqual(portraitSuggestions(faces,{0:"长辈男",2:""}),{0:"长辈男",1:"女"})
assert.deepEqual(portraitTarget(faces,{0:"",1:"",2:""}),["单人",0])
const hints=portraitSuggestions(faces)
const base={faceGroups:{1:""},faces:{0:{crow:23},1:{crow:90}}}
const patch=scopedFacePatch(base,-1,"男",{crow:69},hints)
assert.deepEqual(patch.faceGroups,{0:"男",1:""})
assert.equal(patch.profiles.男.crow,69)
assert(!patch.faces[0].crow)
assert.equal(patch.faces[1].crow,90)
assert.equal(base.faces[0].crow,23)
const recipe={tag:1,params:{profiles:{"儿童":{babyRepair:75}}},sourceGroups:hints}
const child=mixRecipe(base,recipe,defaultMix)
assert.deepEqual(child.faceGroups,{1:"",2:"儿童"})
assert.equal(child.profiles.儿童.babyRepair,75)
assert.equal(mixRecipe(base,recipe,defaultMix,"男"),base)
assert.deepEqual(mixRecipe(base,recipe,{...defaultMix,portrait:0}).faceGroups,base.faceGroups)
const combined={tag:4,params:{repair:53,profiles:{"男":{repair:62}}},sourceGroups:hints}
const personal=mixRecipe({},combined,defaultMix,"单人",0)
assert.deepEqual(personal.faceGroups,{0:"男"})
assert.equal(personal.faces[0].repair,62)
assert.deepEqual(mixRecipe({},combined,defaultMix,"男").faceGroups,{0:"男"})
assert(!mixRecipe({},combined,{...defaultMix,channel:"color"}).faceGroups)
const pasted=matchTransferredGroups(pasteEffects({...patch,faceGroups:{0:"男"}},{faceGroups:{0:"",1:"长辈女"}}))
assert.equal(pasted.matchFaceGroups,true)
assert.deepEqual(pasted.faceGroups,{0:"",1:"长辈女"})
assert.deepEqual(resetEffects(pasted,"portrait"),{faceGroups:{0:"",1:"长辈女"}})
assert(!sanitize(pasted).matchFaceGroups)
console.log("PASS automatic portrait target, uncertain face, explicit opt-out, scoped presets and batch recipients")
