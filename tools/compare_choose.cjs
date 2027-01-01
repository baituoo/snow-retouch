// Apply the exact selection, mix and category reset operations used by the UI.
const fs=require("node:fs")
const path=require("node:path")
const {buildSync}=require("esbuild")
const root=path.resolve(__dirname,"..")
const outfile=path.join(root,"build","preset-match","choose-"+process.pid+".cjs")
buildSync({bundle:true,platform:"node",format:"cjs",outfile,stdin:{
  contents:'export * from "./frontend/presetLogic";export * from "./frontend/effects";',resolveDir:root
}})
const {withMeasuredPresets,mixRecipe,defaultMix,resetEffects}=require(outfile)
fs.unlinkSync(outfile)
const {presets,wanted}=JSON.parse(fs.readFileSync(0,"utf8"))
const catalog=Object.values(withMeasuredPresets(presets)).flat()
const result={neutral:{}}
for(const [id,label] of Object.entries(wanted)){
  const row=catalog.find(r=>r.name===label)
  if(!row||row.missing)throw new Error("Missing recipe "+label)
  const p=result[id]=mixRecipe({},row,defaultMix)
  result[id+"Tone"]=resetEffects(p,"portrait")
  result[id+"Face"]=resetEffects(p,"color")
}
process.stdout.write(JSON.stringify(result))

