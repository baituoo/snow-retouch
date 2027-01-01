// Self-test the QA HWND and its WebView. No system input events.
const assert=require("node:assert/strict")
const {chromium}=require("playwright-core")
const {fileURLToPath}=require("node:url")
const path=require("node:path")
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms))
async function run(){
  let browser, page
  for(let i=0;i<65;i++){
    try{
      browser=await chromium.connectOverCDP("http://127.0.0.1:19765",{timeout:1200})
      page=browser.contexts()[0]?.pages().find(p=>p.url().includes("app/index.html"))
      if(page)break
      await browser.close()
    }catch{}
    await pause(200)
  }
  if(!page)throw Error("No QA WebView2")
  assert.equal(path.resolve(fileURLToPath(page.url())).toLowerCase(),path.resolve("app/index.html").toLowerCase())
  const send=(action,op="frameCheck")=>page.evaluate(({action,op})=>new Promise((resolve,reject)=>{
    const id=998877
    const host=window.chrome.webview
    const cb=({data})=>{
      if(data.id!==id)return
      host.removeEventListener("message",cb)
      if(data.error)reject(new Error(data.error));else resolve(data.data)
    }
    host.addEventListener("message",cb)
    host.postMessage({action,op,id})
    setTimeout(()=>reject(new Error("No response "+op)),2500)
  }),{action,op})
  try{
    await page.locator(".home .window-controls").waitFor()
    await pause(350)
    let saved
    for(const mode of ["normal","left","right","maximize","restore","maximize","restore","minimum"]){
      if(mode==="maximize"||mode==="restore")await send("maximize","window")
      else if(mode!=="normal")await send(mode)
      await pause(340)
      let r=await send("check")
      for(let i=0;i<16&&r.maxButton<24;i++){await pause(125);r=await send("check")}
      console.log(mode,JSON.stringify(r))
      const q=await page.evaluate(()=>[getComputedStyle(document.querySelector(".titlebar")).webkitAppRegion,
        document.querySelector(".window-controls").children[1].title,innerWidth,innerHeight,devicePixelRatio])
      console.log("css",q.join(" "))
      assert(r.nativeFrame&&!r.popup)
      assert.equal(q[0],"drag")
      assert.equal(q[1],mode==="maximize"?"向下还原":"最大化")
      assert(r.maxButton>=24,"hit test")
      if(mode==="maximize"){
        assert.equal(r.state,"Maximized")
        assert.deepEqual(r.browser,r.work)
      }else{
        assert.equal(r.edge,12)
        if(mode==="left"||mode==="right"){
          assert.equal(r.window[2],Math.floor(r.work[2]/2))
          assert.equal(r.window[0],r.work[0]+(mode==="left"?0:r.window[2]))
        }
        if(mode==="right")saved=r.window
        if(mode==="restore")assert.deepEqual(r.window,saved)
        if(mode==="minimum")assert(r.window[2]<=Math.ceil(465*r.dpi/96))
      }
    }
  }finally{
    await page.evaluate(()=>window.chrome.webview.postMessage({op:"window",action:"close",id:232381})).catch(()=>{})
    await browser.close()
  }
}
run().catch(err=>{console.error(err);process.exitCode=1})
