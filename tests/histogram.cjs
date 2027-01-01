// Test the exact display math in the editor, without modifying input counts.
const assert=require("node:assert/strict")
const fs=require("node:fs")
const path=require("node:path")
const root=path.resolve(__dirname,"..")
const out=path.join(root,"build","test-histogram.cjs")
require("esbuild").buildSync({bundle:true,entryPoints:[path.join(root,"frontend","histogram.js")],platform:"node",format:"cjs",outfile:out})
const {plotSeries,histogramPaths}=require(out)
const flat=Object.freeze(Array(256).fill(300))
assert.deepEqual(plotSeries(flat),flat)
const comb=flat.map((_,i)=>i>0&&i<255&&i%10===0?0:300)
const teeth=row=>row.slice(10,-10).reduce((a,v,i)=>a+Math.abs(row[i+9]+row[i+11]-2*v),0)
assert.ok(teeth(plotSeries(comb))/teeth(comb)<.04)
const white=[...flat]
white[255]=999999
assert.deepEqual(plotSeries(white).slice(0,255),flat.slice(0,255))
const black=[...flat]
black[0]=160000
assert.deepEqual(plotSeries(black).slice(1),flat.slice(1))
const trace=histogramPaths([flat,white,flat])
assert.equal(trace[0],trace[2])
assert.ok(trace.every(p=>p.startsWith("M0 0.75")&&!p.includes("NaN")))
assert.equal(histogramPaths([Array(256).fill(0)])[0].match(/Q/g).length,254)
for(let i=0;i<256;i++){
  const peak=flat.map((_,k)=>k===i?31000:0)
  const display=plotSeries(peak)
  assert.equal(display.indexOf(Math.max(...display)),i)
  assert.ok(display.every(v=>v>=0&&Number.isFinite(v)))
}
console.log("PASS 8-bit ramp, isolated peaks, shared RGB scale, 0/255 isolation and periodic gaps")
if(process.argv.includes("--measure")){
  const data=require(path.join(root,"build","hist-data.json"))
  let before=0,after=0,num=0
  for(const [key,rows] of Object.entries(data)){
    const raw=rows.flat().reduce((a,b)=>a+b,0)
    const a=rows.reduce((acc,row)=>acc+teeth(row),0)
    const b=rows.reduce((acc,row)=>acc+teeth(plotSeries(row)),0)
    before+=a/raw;after+=b/raw;num++
    if(key.endsWith("1"))console.log(key,(a/raw).toFixed(3),"→",(b/raw).toFixed(3))
  }
  console.log(num,"renders. Mean normalized curvature",before/num,after/num)
}
