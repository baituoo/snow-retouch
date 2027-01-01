// Synthetic test input for the local colour pipeline. No photographs are used.
const path=require("node:path")
const fs=require("node:fs")
const {chromium}=require("playwright-core")
const root=path.resolve(__dirname,"..")
function shell(){
  if(process.env.SNOW_HEADLESS_SHELL)return process.env.SNOW_HEADLESS_SHELL
  const cache=path.join(process.env.LOCALAPPDATA,"ms-playwright")
  for(const dir of fs.readdirSync(cache).filter(s=>s.startsWith("chromium_headless_shell-")).sort().reverse()){
    const base=path.join(cache,dir)
    for(const folder of fs.readdirSync(base)){
      const exe=path.join(base,folder,"chrome-headless-shell.exe")
      if(fs.existsSync(exe))return exe
    }
  }
  throw Error("Set SNOW_HEADLESS_SHELL")
}

async function main(){
  const out=path.join(root,"build","preset-match","targets")
  fs.mkdirSync(out,{recursive:true})
  const browser=await chromium.launch({executablePath:shell(),headless:true,args:["--disable-gpu","--disable-background-networking"]})
  try {
    const page=await browser.newPage()
    const chart=await page.evaluate(()=>{
      const side=12, cols=4*side, rows=3*side+4,pitch=40
      const c=document.createElement("canvas"),ctx=c.getContext("2d")
      c.width=cols*pitch
      c.height=rows*pitch
      const values=[]
      // Organize by hue-adjacent patches to limit chroma subsampling at preview resolution.
      for(let y=0;y<rows;y++)for(let x=0;x<cols;x++){
        const t=x/(cols-1)
        const block=Math.floor(x/side)+4*Math.floor(y/side)
        const v=y<36?[x%side,y%side,block].map(n=>Math.round(n*255/(side-1))):
          y===36?[1,1,1].map(u=>Math.round(255*t)):
          y===37?[32+t*223,18+t*201,14+t*180].map(Math.round):
          y===38?[11+t*190,20+t*215,23+t*222].map(Math.round):
          [0,1,2].map(i=>Math.round(128+42*Math.cos(t*Math.PI*2-i*2*Math.PI/3)))
        ctx.fillStyle="rgb("+v.join(",")+")"
        ctx.fillRect(x*pitch,y*pitch,pitch,pitch)
        values.push(v)
      }
      return {png:c.toDataURL().split(",")[1],values}
    })
    fs.writeFileSync(path.join(out,"01-RGB.png"),Buffer.from(chart.png,"base64"))
    fs.writeFileSync(path.join(out,"..","patches.json"),JSON.stringify(chart.values))
    console.log("Generated",chart.values.length,"patches")
  }finally {await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
