// Build an offline comparison from image-only crops. Whole desktop captures
// are never embedded in the report. The release archive has its own allowlist.
const path=require("node:path")
const fs=require("node:fs")
const assert=require("node:assert/strict")
const {spawnSync}=require("node:child_process")
const {createHash}=require("node:crypto")
const {pathToFileURL}=require("node:url")
const {chromium}=require("playwright-core")
const root=path.resolve(__dirname,"..")
const data=path.join(root,"build","preset-match")
const cache=path.join(data,"report")
const out=path.join(root,process.argv.includes("--review")?"build":"docs")
const report=path.join(out,"同图预设实测.html")
const poster=path.join(out,"同图预设对照.png")
const metrics=JSON.parse(fs.readFileSync(path.join(data,"compare-metrics.json"),"utf8"))
const labels=["像素蛋糕预览","旧版雪糕","新版雪糕"]

function addReadings(){
  const outfile=path.join(cache,"compare_details.cjs")
  require("esbuild").buildSync({entryPoints:[path.join(__dirname,"compare_details.js")],outfile,
    platform:"node",bundle:true,format:"cjs"})
  const {sectionsFor}=require(outfile)
  for(const group of metrics.groups){
    const file=group.id==="main"?"params.json":group.id+"Params.json"
    const configs=[2,3].map(i=>JSON.parse(fs.readFileSync(path.join(data,group.rows[0].files[i].split("/")[0],file),"utf8")))
    for(const row of group.rows){
      row.settings.forEach((s,i)=>{
        const p=configs[i][row.id]
        s.details=sectionsFor(p)
        assert(s.details.length>=s.layers+1)
        assert.equal(s.details[0].curves.length,s.curves.length)
      })
    }
  }
}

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


async function asset(page,file,bounds,inset,reference){
  const buf=fs.readFileSync(path.join(data,file))
  const tag=createHash("sha256").update(buf).update(JSON.stringify({bounds,inset,reference})).digest("hex")
  const dest=path.join(cache,tag+".webp")
  if(!fs.existsSync(dest)){
    const png=await page.evaluate(async ({src,bounds,inset,reference})=>{
      const im=new Image()
      im.src=src
      await im.decode()
      const [x,y,w,h]=bounds,[dx,dy,rw,rh]=inset
      const c=document.createElement("canvas")
      c.width=rw;c.height=rh
      const ctx=c.getContext("2d",{alpha:false})
      ctx.imageSmoothingEnabled=true
      ctx.imageSmoothingQuality="high"
      if(reference){
        if(im.width!==2048||im.height!==1104||x<0||x+w>im.width||y+h>im.height)
          throw new Error("Check visible image boundaries")
        ctx.drawImage(im,x+dx,y+dy,rw,rh,0,0,rw,rh)
      } else{
        if(Math.abs(im.width/im.height-w/h)>.005)throw new Error("Unexpected photo aspect")
        ctx.drawImage(im,-dx,-dy,w,h)
      }
      return c.toDataURL("image/png").split(",")[1]
    },{src:"data:image/"+(reference?"jpeg":"png")+";base64,"+buf.toString("base64"),bounds,inset,reference})
    // Lossless WebP avoids adding a second layer of JPEG blocking or chroma subsampling.
    const r=spawnSync("ffmpeg",["-nostdin","-loglevel","error","-f","image2pipe","-vcodec","png","-i","-",
      "-vf","format=bgra","-c:v","libwebp","-lossless","1","-compression_level","2","-frames:v","1",
      "-f","webp","pipe:1"],{windowsHide:true,input:Buffer.from(png,"base64"),maxBuffer:16e6})
    if(r.error)throw r.error
    if(r.status||r.stdout.length<1000)throw new Error("WebP failed "+r.stderr)
    assert.equal(r.stdout.toString("ascii",12,16),"VP8L")
    fs.writeFileSync(dest,r.stdout)
  }
  return "data:image/webp;base64,"+fs.readFileSync(dest).toString("base64")
}
async function main(){
  fs.mkdirSync(cache,{recursive:true})
  addReadings()
  const browser=await chromium.launch({executablePath:shell(),headless:true,args:["--disable-gpu","--disable-background-networking","--disable-extensions"]})
  try{
    const context=await browser.newContext({offline:true,locale:"zh-CN",viewport:{width:1480,height:980}})
    const page=await context.newPage()
    const errors=[]
    page.on("pageerror",err=>errors.push(String(err)))
    const sources={},known=new Map()
    for(const group of metrics.groups){
      for(const row of group.rows){
        row.photos=[]
        for(const [i,file] of row.files.entries()){
          const id=group.id+"-"+row.id+"-"+(row.plain&&i===2?1:i)
          const digest=createHash("sha256").update(fs.readFileSync(path.join(data,file))).update(JSON.stringify([row.bounds,group.inset,i===0])).digest("hex")
          const reference=known.get(digest)
          if(reference){
            row.photos.push(reference)
          }else{
            sources[id]=await asset(page,file,row.bounds,group.inset,i===0)
            known.set(digest,id)
            row.photos.push(id)
          }
        }
        for(const [name,file] of Object.entries(row.heatmaps)){
          assert.equal(path.basename(file),file)
          const buf=fs.readFileSync(path.join(cache,"maps",file))
          assert.equal(buf.readUInt32BE(16),Math.ceil(group.inset[2]/2))
          assert.equal(buf.readUInt32BE(20),Math.ceil(group.inset[3]/2))
          const id="heat-"+group.id+"-"+row.id+"-"+name
          sources[id]="data:image/png;base64,"+buf.toString("base64")
          row.heatmaps[name]=id
        }
        delete row.files
      }
      console.log("Measured",group.id,group.rows.length,"comparisons")
    }
    if(process.argv.includes("--images-only"))return
    const template=fs.readFileSync(path.join(__dirname,"compare_report.html"),"utf8")
    const html=template.replace("/* DATA */null",()=>JSON.stringify({...metrics,sources,labelsUI:labels}))
    const staged=path.join(out,".compare-review.html")
    fs.writeFileSync(staged,html)
    await page.goto(pathToFileURL(staged).href)
    await page.waitForFunction(()=>document.body.dataset.ready==="true",{},{timeout:10000})
    await check(page)
    assert.deepEqual(errors,[])
    fs.renameSync(staged,report)
    console.log("Verified",known.size,"photo crops,",Object.keys(sources).length-known.size,"error maps,",Number(fs.statSync(report).size/1048576).toFixed(1),"MiB")
  }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})

async function check(page){
  const wait=()=>page.waitForFunction(()=>document.body.dataset.ready==="true",null,{timeout:8000})
  const stamp=async id=>await page.screenshot({path:path.join(cache,id+".png")})
  await stamp("overview")
  const buttons=id=>page.locator("#"+id+" button")
  let count=0
  for(const [idx,g] of metrics.groups.entries()){
    await buttons("photos").nth(idx).click()
    await wait()
    for(const r of g.rows){
      await page.selectOption("#preset",r.id)
      await wait()
      assert.equal(await page.locator("#views canvas").count(),3)
      assert.equal(await page.locator(".stat").count(),6)
      assert.equal(await page.locator(".score b").first().textContent(),r.metrics.all.new.mae.toFixed(1))
      assert.equal(await page.locator("#params tr").count(),11)
      await buttons("modeSource").last().click();await wait()
      assert.equal(await page.locator(".score b").first().textContent(),r.metrics.all.offline.mae.toFixed(1))
      assert.equal(await page.locator("#summaryLabel").textContent(),"独立运行")
      await buttons("modeSource").first().click();await wait()
      count++
    }
    await page.selectOption("#preset","lake");await wait()
    await buttons("focus").nth(1).click();await wait()
    const lake=g.rows.find(r=>r.id==="lake")
    assert.equal(await page.locator("#zoomNew").textContent(),lake.windows.new[0].mae.toFixed(2))
    await stamp("faces-"+g.id)
    await buttons("mode").nth(4).click();await wait()
    await page.locator("#heatKey").waitFor()
    await stamp("errors-"+g.id)
    const readHeat=()=>page.locator("#views canvas").last().evaluate(canvas=>{
      const rgba=canvas.getContext("2d").getImageData(0,0,canvas.width,canvas.height).data
      let s=0
      for(let i=0;i<rgba.length;i+=32)s+=rgba[i]*3+rgba[i+1]*5+rgba[i+2]*7
      return s
    })
    const first=await readHeat()
    assert(first>0)
    for(const name of ["raw","direct","mae"]){
      await page.selectOption("#metric",name);await wait()
      assert.equal(await page.locator("#zoomNew").textContent(),lake.windows.new[0][name].toFixed(2))
      if(name==="raw")assert.notEqual(await readHeat(),first)
    }
    await buttons("modeSource").last().click();await wait()
    assert.equal(await page.locator("#zoomNew").textContent(),lake.windows.offline[0].mae.toFixed(2))
    await buttons("modeSource").first().click();await wait()
    await buttons("mode").first().click();await wait()
    assert(!await page.locator("#heatKey").isVisible())
    if(g.id==="main"){
      await page.selectOption("#preset","travel");await wait()
      for (const [caption,file] of [["眉眼","eyes"],["唇部","lips"]]) {
        await buttons("focus").filter({hasText:caption}).click();await wait()
        assert.equal(await page.locator("#views canvas").count(),3)
        await stamp(file)
      }
    }
  }
  await buttons("photos").first().click();await wait()
  await buttons("mode").nth(4).click();await wait()
  await buttons("focus").first().click();await wait()
  assert(!await page.locator("#zoomValues").isVisible())
  await stamp("errors-full")
  for(const i of [1,2,3]){
    await buttons("mode").nth(i).click();await wait()
    const input=page.locator(".glass")
    await input.press("Home")
    assert.equal(await input.inputValue(),"0")
    await input.press("End")
    assert.equal(await input.inputValue(),"100")
    await input.dblclick()
    assert.equal(await input.inputValue(),"50")
  }
  await buttons("mode").nth(1).click();await wait()
  await stamp("split")
  await page.locator("#config>summary").click()
  await page.locator("#config").screenshot({path:path.join(cache,"table.png")})
  await page.locator("#config>summary").click()
  await page.locator("#inspection>summary").click()
  const grid=page.locator("#inspectGrid")
  assert.equal(await buttons("inspectTabs").count(),9)
  assert.equal(await grid.locator("svg circle").count(),metrics.groups[0].rows[0].settings[0].details[0].curves[0].pts.length)
  await buttons("curves").last().click()
  assert((await grid.innerText()).includes("HSL"))
  await page.locator("#inspection").screenshot({path:path.join(cache,"controls.png")})
  await buttons("inspectTabs").filter({hasText:"人物 1"}).click()
  assert((await grid.innerText()).includes("祛斑祛痘"))
  assert((await grid.innerText()).includes("唇妆立体度"))
  await buttons("inspectTabs").filter({hasText:"嘴唇"}).click()
  assert((await grid.innerText()).includes("HSL"))
  await buttons("inspectTabs").first().click()
  await page.locator("#inspection>summary").click()
  await page.evaluate(()=>window.scrollTo(0,0))
  await page.selectOption("#metric","raw")
  assert.equal(await page.locator(".score b").first().textContent(),metrics.groups[0].rows[0].metrics.all.new.raw.toFixed(1))
  for(const width of [830,375]){
    await page.setViewportSize({width,height:820})
    await stamp("width-"+width)
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth))
  }
  await page.setViewportSize({width:1550,height:1050})
  await page.evaluate(()=>showPoster())
  await page.locator("#poster").screenshot({path:poster})
  console.log("PASS",count,"rows, zoom measurements, three heat layers, split slider, narrow layouts and comparison poster")
}
