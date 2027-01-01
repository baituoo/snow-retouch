// Render the actual app output. Only a small crop of the original photo
// preview enters the local report. The portable poster uses Snow frames only.
const fs=require("node:fs")
const path=require("node:path")
const assert=require("node:assert/strict")
const {pathToFileURL}=require("node:url")
const {chromium}=require("playwright-core")
const root=path.resolve(__dirname,"..")
const dir=path.join(root,"build","preset-match")
const out=path.join(root,"docs")
const template=fs.readFileSync(path.join(__dirname,"blemish_report.html"),"utf8")
const metrics=JSON.parse(fs.readFileSync(path.join(dir,"compare-metrics.json"),"utf8"))
const [run=metrics.run,offline=metrics.groups[0].rows[0].files[3].split("/")[0],version=metrics.version]=process.argv.slice(2)
assert([run,offline].every(name=>/^[A-Za-z\d_-]+$/.test(name)))
assert(/^\d{4}\.\d{2}\.\d{2}\.\d{4}$/.test(version))
const cream=folder=>JSON.parse(fs.readFileSync(path.join(dir,folder,"params.json"),"utf8")).cream
assert.deepEqual(cream("delivery"),cream(run),"Use exactly the same preset for both releases")
assert.deepEqual(cream("blemLocal"),cream(run),"The previous release must use the same preset")
const file=folder=>path.join(dir,folder,"cream.png")
assert(fs.readFileSync(file(offline)).equals(fs.readFileSync(file(run))),"Offline and matched render must agree")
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
  const browser=await chromium.launch({executablePath:shell(),headless:true,
    args:["--disable-gpu","--disable-background-networking","--disable-extensions"]})
  try {
    const page=await browser.newPage({viewport:{width:1472,height:1140},deviceScaleFactor:1})
    const errors=[]
    page.on("pageerror",e=>errors.push(String(e)))
    await page.route(/^https?:/,route=>route.abort())
    // A small amount of breathing room around the selected cheek lets the
    // detail views pan without embedding other parts of a window capture.
    const sources=[]
    for (const [index,imagePath] of [path.join(root,"samples","lake.png"),file("delivery"),
             file(run),path.join(dir,"cream.raw"),file("blemLocal")].entries()){
      const reference=index===3
      const url="data:image/"+(reference?"jpeg":"png")+";base64,"+fs.readFileSync(imagePath).toString("base64")
      const source=await page.evaluate(async ({url,reference,index})=>{
        const img=new Image()
        img.src=url
        await img.decode()
        if(reference){
          if(img.width<1503||img.height<970)throw Error("Unexpected reference frame dimensions")
        }else if(img.width!==1536||img.height!==1024)throw Error("Unexpected fixture size")
        const canvas=document.createElement("canvas")
        const c=canvas.getContext("2d")
        const scale=reference?1303/1536:1
        const left=reference?200:0,top=reference?102:0
        const sx=Math.floor(732*scale),sy=Math.floor(276*scale)
        canvas.width=Math.ceil(281*scale)
        canvas.height=Math.ceil(318*scale)
        c.drawImage(img,left+sx,top+sy,canvas.width,canvas.height,0,0,canvas.width,canvas.height)
        // The untreated face has a slightly different size and position.
        // Translate the crop to keep the same eye and mouth in view.
        const xy=index===0?[766,308,206,258]:[764,306,202,252]
        return {url:canvas.toDataURL("image/png"),bounds:[xy[0]*scale-sx,xy[1]*scale-sy,
                xy[2]*scale,xy[3]*scale],scale,sx,sy}
      },{url,reference,index})
      sources.push(source)
    }
    const report=path.join(out,"祛痘局部对照.html")
    const staging=path.join(root,"build","spot-review")
    fs.mkdirSync(staging,{recursive:true})
    const testFile=path.join(staging,"report.html")
    fs.writeFileSync(testFile,template.replaceAll("@@version@@",version).replaceAll("@@short@@",version.slice(-4)).replace("@@frames@@",JSON.stringify(sources)))
    await page.goto(pathToFileURL(testFile).href)
    await page.waitForFunction(()=>document.body.dataset.ready==="yes")
    await page.locator("#poster").screenshot({path:path.join(out,"奶油肌祛痘对照.png")})
    await page.evaluate(()=>document.body.classList.add("portable"))
    await page.locator("#poster").screenshot({path:path.join(out,"新版祛痘局部对照.png")})
    await page.evaluate(()=>document.body.classList.remove("portable"))
    for(const width of [1472,910,390]){
      await page.setViewportSize({width,height:1070})
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
      for(const source of [0,3,4,1]){
        await page.locator("[data-source='"+source+"']").click()
        assert.equal(await page.locator("[data-source='"+source+"']").getAttribute("aria-pressed"),"true")
        for(const site of [1,2,3,4,0]){
          await page.locator("[data-zoom='"+site+"']").click()
          assert.equal(await page.locator("[data-zoom='"+site+"']").getAttribute("aria-pressed"),"true")
          for(const alpha of await page.evaluate(()=>["#new","#other"].map(key=>{
            const canvas=document.querySelector(key)
            const ctx=canvas.getContext("2d")
            return [[0,0],[canvas.width-1,canvas.height-1]].map(([x,y])=>ctx.getImageData(x,y,1,1).data[3])
          })))assert.deepEqual(alpha,[255,255])
        }
      }
      const slider=page.locator("#divide")
      await slider.focus()
      await page.keyboard.press("Home")
      assert.equal(await slider.inputValue(),"0")
      await page.keyboard.press("End")
      assert.equal(await slider.inputValue(),"100")
      await page.keyboard.press("ArrowLeft")
      assert.equal(await slider.inputValue(),"99")
    }
    assert.deepEqual(errors,[])
    fs.copyFileSync(testFile,report)
    console.log("Verified",version,"crop pairs, four comparison sources, five sites and keyboard at 3 widths")
  }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
