// With no arguments this only needs npm and the study source archive.
// With a stage path, exercise the Python loader in the actual public build.
const {buildSync}=require("esbuild")
const fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict")
const {execFileSync}=require("node:child_process")
const staged=!!process.argv[2]
const stage=staged?path.resolve(process.argv[2]):path.resolve(__dirname,"..","build")
const root=staged?path.join(stage,"compiler"):path.dirname(stage)
const app=process.argv[3]?path.resolve(process.argv[3]):path.join(stage,"payload")
fs.mkdirSync(stage,{recursive:true})
const outfile=path.join(stage,"test-study-"+process.pid+".cjs")
buildSync({bundle:true,platform:"node",format:"cjs",outfile,stdin:{
  contents:'export * from "./frontend/parameters";export * from "./frontend/presetLogic";export * from "./frontend/effects";export {sanitize} from "./frontend/presetFiles";',
  resolveDir:root}})
const {studyEdition,withMeasuredPresets,defaultMix,mixRecipe,sanitize,hasEdits,filmNames,cameraNames,applicable,TRANSFER}=require(outfile)
fs.unlinkSync(outfile)
assert.equal(studyEdition,true)
const data=staged?JSON.parse(execFileSync(path.join(app,"runtime","python.exe"),["-B","-X","utf8","-c",
  "import pixparams,json; assert pixparams.STUDY_EDITION and not pixparams.saved_source(); print(json.dumps(pixparams.resolve_local({},include_catalog=True)))"],
  {cwd:app,windowsHide:true,encoding:"utf8",maxBuffer:8*1024*1024})):
  {presets:Object.entries(JSON.parse(fs.readFileSync(path.join(root,"app","preset_fixed.json"),"utf8")))
    .map(([name,row])=>({...row,name,verified:[name],key:name}))}
const groups=withMeasuredPresets(data.presets)
const rows=Object.values(groups).flat()
const applied={}
assert.equal(Object.keys(groups).length,11)
assert.equal(rows.length,50)
assert.equal(new Set(rows.map(r=>r.name)).size,50)
assert.equal(filmNames.size,6)
assert.equal(Object.keys(cameraNames).length,6)
for(const row of rows){
  assert(row.study&&!row.missing,row.name)
  const params=mixRecipe({},row,defaultMix)
  assert.equal(params.style,undefined,row.name)
  assert(hasEdits(params),row.name)
  assert.deepEqual(Object.keys(row.params).filter(k=>!(k in params)),[],row.name)
  if(row.cameraNo)assert.equal(sanitize(params).cameraLook,row.cameraNo,row.name)
  const previous={exposure:77,repair:23,style:"ft701",strength:85,faceGroups:{0:"男"}}
  const p=mixRecipe(previous,row,defaultMix)
  assert.deepEqual(p.faceGroups,previous.faceGroups)
  if(row.tag===1){
    assert.equal(p.exposure,77)
    assert.equal(p.style,"ft701")
    assert.deepEqual(applicable(row,"all"),[TRANSFER[0]])
  }else{
    assert.equal(p.style,undefined)
    if(row.tag===2)assert.equal(p.repair,23)
    if(row.tag===4){
      assert.equal(mixRecipe(previous,row,{...defaultMix,channel:"color"}).repair,23)
      assert.equal(mixRecipe(previous,row,{...defaultMix,channel:"portrait"}).exposure,77)
    }
  }
  applied[row.name]=params
}
if(staged)fs.writeFileSync(path.join(stage,"tested-recipes.json"),JSON.stringify(applied))
console.log("PASS",rows.length,"study presets with independent portrait/color, no accidental filter, camera round trip")
