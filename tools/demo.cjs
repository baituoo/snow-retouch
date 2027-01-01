// Record only the QA WebView with bundled sample pictures. No desktop, mic or personal library.
const fs=require("node:fs"),path=require("node:path")
const {spawn}=require("node:child_process")
const {once}=require("node:events")
const {chromium}=require("playwright-core")
const assert=require("node:assert/strict")
const wait=ms=>new Promise(r=>setTimeout(r,ms))
const run=process.env.SNOW_QA_RUN
assert(/^Demo\w+$/.test(run))
const out=path.resolve("build","StudioQA"+run)
const output=path.join(out,"导出")
fs.mkdirSync(output,{recursive:true})
fs.writeFileSync(path.join(out,"folder.txt"),output)
const presetDemo=process.argv.includes("--presets")
const frames=[]
const width=1440,height=810
async function record(){
  const browser=await chromium.connectOverCDP("http://127.0.0.1:19765")
  const p=browser.contexts()[0].pages().find(p=>p.url().includes("app/index.html"))
  const cdp=await p.context().newCDPSession(p)
  p.setDefaultTimeout(18000)
  const loc=s=>p.locator(s).first()
  const btn=t=>p.getByTitle(t,{exact:true}).first()
  const txt=t=>p.getByText(t,{exact:true}).first()
  const done=async()=>{
    await wait(340)
    await p.waitForFunction(()=>!!document.querySelector(".surface img")&&!document.querySelector(".stage-busy,.photo-hud .busy,.stage-error"))
  }
  const project=loc('article[aria-label="示例照片"]')
  try {
    await cdp.send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:false})
    await p.reload()
    await project.dblclick()
    await btn("lake.png").click()
    await done()
    if((await loc(".tool span").isVisible())===presetDemo)await p.keyboard.press("Shift+f")
    if(!await loc(".presets").count())await p.keyboard.press("Shift+s")
    await btn("主页 · Ctrl + Shift + 0").click()
    await project.waitFor()
    await p.evaluate(()=>{
      const cursor=document.createElement("div")
      cursor.id="demo-pointer"
      cursor.style.cssText="pointer-events:none;position:fixed;z-index:9900000;left:0;top:0;transform:translate(514px,438px);filter:drop-shadow(1px 2px 2px #0007)"
      cursor.innerHTML='<svg width="22" height="26" viewBox="0 0 22 26"><path d="M1 1L3 21L8 16L13 25L18 22L13 14L21 13Z" fill="white" stroke="#181818" stroke-width="1.4" stroke-linejoin="round"/></svg>'
      const label=document.createElement("div")
      label.id="demo-label"
      label.style.cssText="position:fixed;left:46%;bottom:23px;transform:translateX(-50%);z-index:9899999;background:rgba(38,38,38,.96);border-radius:9px;color:#f4f4f4;white-space:nowrap;padding:11px 19px;display:flex;gap:14px;align-items:center;font-size:16px;border:1px solid #515151;pointer-events:none;box-shadow:0 5px 14px #0004"
      label.innerHTML='<b style="font-size:14px;color:#ffdd4c;font-weight:500">像素雪糕</b><span></span>'
      document.body.append(cursor,label)
      document.addEventListener("pointermove",e=>{cursor.style.transform="translate("+e.clientX+"px,"+e.clientY+"px)"},true)
      document.addEventListener("pointerdown",e=>{
        const effect=document.createElement("i")
        effect.style.cssText="border-radius:50%;width:38px;height:38px;position:absolute;left:-19px;top:-19px;border:2px solid #ffe35d;background:#ffdd4c55"
        cursor.append(effect)
        effect.animate([{opacity:1,transform:"scale(.55)"},{opacity:0,transform:"scale(1.3)"}],{duration:430}).onfinish=()=>effect.remove()
      },true)
      new MutationObserver(()=>{
        const parent=document.querySelector("dialog[open]")||document.body
        if(cursor.parentNode!==parent)parent.appendChild(cursor)
        label.style.display=parent===document.body?"flex":"none"
      }).observe(document.body,{childList:true,subtree:true,attributes:true,attributeFilter:["open"]})
    })
    const caption=async s=>{console.log(s);await p.evaluate(s=>{document.querySelector("#demo-label span").textContent=s},s)}
    const move=async(x,y,steps=16)=>p.mouse.move(x,y,{steps})
    const mouse=async(el,double=false,post=300)=>{
      await el.scrollIntoViewIfNeeded()
      const b=await el.boundingBox()
      assert(b)
      const x=b.x+b.width*.5,y=b.y+b.height*.5
      await move(x,y);await wait(120)
      if(double)await p.mouse.dblclick(x,y)
      else await p.mouse.click(x,y)
      await wait(post)
    }
    const drag=async(el,from,to)=>{
      const b=await el.boundingBox()
      await move(b.x+b.width*from,b.y+b.height*.5)
      await p.mouse.down()
      await move(b.x+b.width*to,b.y+b.height*.5,34)
      await wait(120)
      await p.mouse.up()
    }
    await caption("双击项目，打开本地照片")
    await p.mouse.move(528,540)
    await wait(300)
    cdp.on("Page.screencastFrame",e=>{
      cdp.send("Page.screencastFrameAck",{sessionId:e.sessionId}).catch(()=>{})
      frames.push({stamp:e.metadata.timestamp,data:Buffer.from(e.data,"base64")})
    })
    await cdp.send("Page.startScreencast",{format:"jpeg",quality:95,maxWidth:width,maxHeight:height,everyNthFrame:1})
    await wait(1000)
    await mouse(project,true)
    await done()
    await wait(560)
    if(presetDemo){
      const preset=name=>p.locator(".preset-item").filter({hasText:name}).first()
      const setRow=k=>loc('[data-key="'+k+'"] input[type="range"]')
      await caption("清除示例照片的初始效果，从原图开始")
      await mouse(txt("无效果"));await done();await wait(620)
      await caption("点选旅拍预设，同时调整人像和色彩")
      await mouse(preset("旅拍-湖蓝微光"));await done();await wait(760)
      await mouse(btn("预设参数与应用范围"))
      await caption("分别控制人像和色彩强度")
      const mix=p.locator(".mix input[type=range]")
      await drag(mix.nth(0),.99,.6);await done()
      await drag(mix.nth(1),.99,.81);await done();await wait(580)
      await caption("方格对比，直接查看同一张照片的多种风格")
      await mouse(btn("预设对比"));await p.waitForFunction(()=>document.querySelectorAll(".recipe-grid img").length===12,null,{timeout:60000})
      await wait(750)
      await mouse(p.getByText("旅拍-华灯古韵",{exact:true}).and(p.locator(".grid-shot div")));await wait(680)
      await mouse(p.getByText("旅拍-湖蓝微光",{exact:true}).and(p.locator(".grid-shot div")));await wait(420)
      await mouse(p.getByText("旅拍-草原旷野",{exact:true}).and(p.locator(".grid-shot div")));await wait(520)
      await mouse(txt("应用预设"));await done()
      await caption("祛斑祛痘控制三个子项，单独调节后可以收起")
      await drag(setRow("repairAcne"),.99,.52)
      await drag(setRow("repairDetail"),.01,.72)
      await done()
      await mouse(btn("收起祛斑祛痘"));await wait(430)
      await mouse(btn("展开祛斑祛痘"));await wait(460)
      await caption("主项为零时子项置灰，重新调高会恢复之前的数值")
      await drag(setRow("repair"),.68,0);await done();await wait(680)
      assert(await setRow("repairAcne").isDisabled())
      await drag(setRow("repair"),.01,.84);await done();await wait(540)
      assert(!(await setRow("repairAcne").isDisabled()))
      await caption("拖动分割线，检查肤色和细节")
      await mouse(btn("切换视图"));await mouse(p.getByRole("menuitemradio",{name:"滑动对比",exact:true}))
      await drag(loc(".surface"),.5,.79);await wait(380)
      await drag(loc(".surface"),.79,.25);await wait(470)
      await mouse(btn("切换视图"));await mouse(p.getByRole("menuitemradio",{name:"单视图",exact:true}))
      await caption("把调整后的参数保存到「我的」")
      await mouse(txt("保存新预设"))
      await loc("dialog input").fill("湖畔人像")
      await wait(660);await mouse(txt("保存"));await mouse(txt("我的"))
      await loc(".saved-item").waitFor()
      await caption("在其他照片上，也可以一键应用这套参数")
      await mouse(btn("studio.png"));await done();await wait(330)
      await mouse(txt("湖畔人像"));await done();await move(605,103);await wait(1300)
    }else{
    await caption("在图库中选片，标记星级")
    await mouse(txt("图库"))
    await wait(300)
    await mouse(btn("5 星"))
    await wait(450)
    await mouse(loc('.grid-photo[title="lake.png"]'),true)
    await done()
    await caption("选择预设，保留皮肤纹理")
    await mouse(txt("无效果"))
    await done();await wait(540)
    await mouse(txt("质感肌"))
    await done();await wait(590)
    await caption("拖动分割线，对比原片和精修")
    await mouse(btn("切换视图"));await mouse(p.getByRole("menuitemradio",{name:"滑动对比",exact:true}))
    await drag(loc(".surface"),.5,.79);await wait(380)
    await drag(loc(".surface"),.79,.25);await wait(400)
    await mouse(btn("切换视图"));await mouse(p.getByRole("menuitemradio",{name:"单视图",exact:true}))
    await caption("调整肤色和面部亮度")
    await mouse(loc(".nav-tabs").getByText("皮肤调整",{exact:true}))
    const light=loc('[data-key="light"] input')
    await light.scrollIntoViewIfNeeded()
    await drag(light,.56,.77);await done();await wait(400)
    await caption("自动识别人像，替换背景")
    await mouse(loc('.rail-item[aria-label="图像"]'))
    await mouse(loc('[data-section="backdrop"] [title="蓝色"]'))
    await done();await wait(560)
    await mouse(txt("渐变"));await done();await wait(580)
    await caption("裁切成 4∶5 的人像构图")
    await mouse(loc('.rail-item[aria-label="裁剪"]'))
    await mouse(txt("4:5"))
    await done();await wait(630)
    await caption("添加相框和文字图层")
    await mouse(txt("创意"))
    await mouse(txt("相框"));await done()
    await mouse(txt("文字"))
    await done()
    await move(780,520);await wait(840)
    await caption("另存成片，保留原文件")
    await mouse(btn("导出设置 · Shift + E"))
    await mouse(txt("PNG"))
    await mouse(loc("dialog .folder"))
    await wait(620)
    await mouse(txt("导出 1 张"))
    await loc("dialog .success").waitFor({timeout:40000})
    assert.match(await loc("dialog .success").innerText(),/已导出 1 张/)
    await wait(750)
    await mouse(txt("完成"))
    await move(800,611);await wait(1050)
    }
    await cdp.send("Page.stopScreencast")
    console.log("captured frames",frames.length)
  }finally{await browser.close()}
}
async function encode(){
  frames.sort((a,b)=>a.stamp-b.stamp)
  assert(frames.length>80)
  const fps=25
  const duration=frames.at(-1).stamp-frames[0].stamp+.7
  console.log("seconds",duration,frames[0].data.length)
  for(const n of [0,5,10,15,20,25,30]){
    const frame=frames.find(e=>e.stamp-frames[0].stamp>=n)||frames.at(-1)
    fs.writeFileSync(path.join(out,"time"+n+".jpg"),frame.data)
  }
  const writer=spawn("ffmpeg",["-hide_banner","-loglevel","error","-y","-framerate",String(fps),"-c:v","mjpeg","-f","image2pipe","-i","pipe:0","-an","-vf","scale=1440:810:flags=lanczos,setsar=1","-c:v","libx264","-preset","fast","-threads","6","-crf","16","-pix_fmt","yuv420p","-movflags","+faststart",path.resolve("docs",presetDemo?"预设体验.mp4":"操作演示.mp4")],{stdio:["pipe","ignore","inherit"],windowsHide:true})
  let index=0
  for(let i=0;i<Math.round(duration*fps);i++){
    while(index+1<frames.length&&frames[index+1].stamp-frames[0].stamp<=i/fps)index++
    if(!writer.stdin.write(frames[index].data))await once(writer.stdin,"drain")
  }
  writer.stdin.end()
  const [code]=await once(writer,"exit")
  assert.equal(code,0)
}
record().then(encode).catch(e=>{console.error(e);process.exitCode=1})
