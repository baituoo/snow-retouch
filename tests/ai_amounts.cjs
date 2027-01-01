// Compare the browser's continuous slider with direct native parameter composition.
// Only the bundled, non-identifying median table is used.
const path=require("node:path")
const {execFileSync}=require("node:child_process")
const {isDeepStrictEqual}=require("node:util")
const assert=require("node:assert/strict")
const root=path.resolve(__dirname,"..")
const outfile=path.join(root,"build","test-slider.cjs")
require("esbuild").buildSync({bundle:true,platform:"node",format:"cjs",outfile,stdin:{
  contents:'export {retuneAI} from "./frontend/presetLogic";export {sanitize} from "./frontend/presetFiles";',resolveDir:root}})
const {retuneAI,sanitize}=require(outfile)
const code=`import json,pixparams as p
fixed,medians=p.bundled()
raw={r["name"]:r for r in fixed}
schema=p.read_schema()
catalog=p.resolve_local({},include_catalog=True)
levels=range(201) if ${process.argv.includes("--all")?"True":"False"} else [0,1,17,37,48,60,70,80,90,99,101,125,138,149,183,199,200]
for r in catalog["presets"]+catalog["styles"]:
 if "lookNo" not in r:continue
 original=raw.get(r["name"],{})
 base=medians[str(r["lookNo"])]
 expected={}
 for n in levels:
  tone=p.look_cache.merged(base,original.get("offsets",{}),n,schema,p.tone_params)
  for zone in original.get("params",{}).get("fixedZones",{}):
   if not original.get("offsets",{}).get(zone):
    tone.setdefault("toneZones",{})[zone]=original["params"]["toneZones"].get(zone,{})
  if "wbType" in original.get("params",{}):tone["wbType"]=original["params"]["wbType"]
  expected[n]=tone
 print(json.dumps([r["name"],r["params"],expected],separators=(",",":"),ensure_ascii=False))`
const lines=execFileSync(path.join(root,"runtime","python.exe"),["-B","-X","utf8","-c",code],
  {cwd:root,windowsHide:true,encoding:"utf8",maxBuffer:32*1024*1024}).trim().split(/\r?\n/)
let count=0,mismatched=0
const diff={}
const examples=[]
for(const line of lines){
  const [name,p,expected]=JSON.parse(line)
  const keys=new Set(Object.values(expected).flatMap(q=>Object.keys(q)))
  const backup=sanitize(p)
  assert.deepEqual(backup,p,name+" slider backup")
  for(const [n,tone] of Object.entries(expected)){
    const value=retuneAI(backup,+n)
    const wrong=[...keys].filter(k=>!isDeepStrictEqual(value[k],tone[k]))
    count++
    if(!wrong.length)continue
    mismatched++
    for(const k of wrong)diff[k]=(diff[k]||0)+1
    if(examples.length<3){
      const k=wrong[0]
      examples.push([name,n,k,String(JSON.stringify(value[k])).slice(0,85),String(JSON.stringify(tone[k])).slice(0,85)])
    }
  }
}
console.log("AI slider:",JSON.stringify({looks:lines.length,count,mismatched,diff,examples}))
assert.equal(lines.length,42)
assert.equal(mismatched,0)
