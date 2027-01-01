// Local-only comparison report. The original app viewport stays out of the portable archive.
const fs = require("node:fs")
const path = require("node:path")
const {pathToFileURL} = require("node:url")
const assert = require("node:assert/strict")
const {chromium} = require("playwright-core")
const root = path.resolve(__dirname,"..")
const dir = path.join(root,"build","retouch-study")
const docs = path.join(root,"docs")
const file = path.join(docs,"祛痘与磨皮同图对照.html")
const read = (...parts)=>fs.readFileSync(path.join(dir,...parts))
const image = (...parts)=>"data:image/png;base64,"+read(...parts).toString("base64")
const older=JSON.parse(read("previous","results.json"))
const latest=JSON.parse(read("current","results.json"))
const cases=["mixRepair","repair100","smooth100","freq100","moist100","mix50"]
const finishLabels={
  smooth100:"质感磨皮 100",smooth50:"质感磨皮 50",freqzero:"高低频主项独开 100",freqzero50:"高低频主项独开 50",
  low100:"低频平整 100",low50:"低频平整 50",fine100:"高频增强 100",fineN100:"高频增强 −100",
  freq100:"高低频 100，默认子项",moist100:"水润磨皮 100",moist50:"水润磨皮 50",
  moistSmooth50:"质感、水润各 50",mixZero50:"三项各 50，子项归零",mix50:"三项各 50，默认子项",
  repair100:"祛斑祛痘 100",repairSmooth100:"祛斑祛痘、质感各 100",repairFreq100:"祛斑祛痘、高低频各 100",mixRepair:"祛斑祛痘 100，三项各 50"
}
const repairLabels={repair100:"祛斑祛痘 100",repair50:"祛斑祛痘 50",acne100:"单独祛痘 100",spot100:"单独祛斑 100",
  detail100:"质感保留 100",detail60:"质感保留 60",mole:"单独祛痣"}
function build(){
  assert.equal(latest.area_pixels,96617)
  assert.equal(older.area_pixels,latest.area_pixels)
  assert.deepEqual(Object.keys(finishLabels),Object.keys(latest.finish))
  for (const name in latest.finish) {
    assert.deepEqual(older.finish[name].settings,latest.finish[name].settings)
    assert.equal(older.finish[name].target_mae,latest.finish[name].target_mae)
  }
  assert(read("previous","base.png").equals(read("current","base.png")))
  const images={}
  for(const key of cases)images[key]=[image("previous",key+".png"),image("current",key+".png"),image("ref-"+key+".png")]
  const source=fs.readFileSync(path.join(__dirname,"finish_report.html"),"utf8")
  const build=JSON.parse(fs.readFileSync(path.join(docs,"人像模型核查.json"),"utf8")).result.snow_build
  assert(/^\d{4}\.\d{2}\.\d{2}\.\d{4}$/.test(build))
  const data={build,base:image("current","base.png"),images,older,latest,finishLabels,repairLabels}
  const page=source.replace("__REPORT__",()=>JSON.stringify(data).replace(/</g,"\\u003c"))
  fs.writeFileSync(file,page)
}
function shell(){
  if(process.env.SNOW_HEADLESS_SHELL)return process.env.SNOW_HEADLESS_SHELL
  const cache=path.join(process.env.LOCALAPPDATA,"ms-playwright")
  for(const entry of fs.readdirSync(cache).filter(s=>s.startsWith("chromium_headless_shell-")).sort().reverse()){
    const folder=path.join(cache,entry)
    for (const sub of fs.readdirSync(folder)) {
      const exe=path.join(folder,sub,"chrome-headless-shell.exe")
      if(fs.existsSync(exe))return exe
    }
  }
  throw Error("Set SNOW_HEADLESS_SHELL")
}
async function verify(){
  const browser=await chromium.launch({executablePath:shell(),headless:true,args:["--disable-gpu","--disable-background-networking","--disable-extensions"]})
  try {
    const page=await browser.newPage({viewport:{width:1472,height:840},deviceScaleFactor:1})
    const errors=[]
    page.on("pageerror",e=>errors.push(String(e)))
    await page.route(/^https?:/,route=>route.abort())
    await page.goto(pathToFileURL(file).href)
    await page.waitForFunction(()=>document.documentElement.dataset.ready==="mixRepair")
    const ready=()=>page.evaluate(()=>Array.from(document.querySelectorAll("canvas"),c=>c.getContext("2d").getImageData(0,0,1,1).data[3]))
    assert.deepEqual(await ready(),[255,255,255,255])
    await page.screenshot({path:path.join(docs,"湖边样片磨皮对照.png"),fullPage:true})
    for(let i=0;i<cases.length;i++){
      await page.locator("nav button").nth(i).click()
      await page.waitForFunction(k=>document.documentElement.dataset.ready===k,cases[i])
      assert.deepEqual(await ready(),[255,255,255,255])
    }
    await page.locator("nav button").first().click()
    await page.waitForFunction(()=>document.documentElement.dataset.ready==="mixRepair")
    await page.locator("#regions button").first().click()
    await page.screenshot({path:path.join(dir,"whole.png"),fullPage:true})
    await page.locator("canvas").nth(1).click()
    assert.equal(await page.locator("canvas.zoomed").count(),4)
    const c=await page.locator("canvas").nth(1).boundingBox()
    const before=await page.locator("canvas").first().screenshot()
    await page.mouse.move(c.x+110,c.y+120)
    await page.mouse.down()
    await page.mouse.move(c.x+155,c.y+162,{steps:6})
    await page.mouse.up()
    assert(!before.equals(await page.locator("canvas").first().screenshot()))
    await page.locator("summary").click()
    assert.equal(await page.locator("#finish tr").count(),19)
    assert.equal(await page.locator("#repair tr").count(),8)
    for(const width of [1440,1024,800,410,360]){
      await page.setViewportSize({width,height:850})
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),String(width))
    }
    assert.deepEqual(errors,[])
    console.log("Verified six local cases, synchronized zoom and pan, two tables, five viewport widths.")
  }finally{await browser.close()}
}
build()
verify().catch(e=>{console.error(e);process.exitCode=1})
