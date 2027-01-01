// Put the two actual editor screenshots side by side at native resolution.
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
async function report(){
  const browser=await chromium.launch({executablePath:shell(),headless:true,args:["--disable-gpu","--disable-background-networking"]})
  try{
    const page=await browser.newPage({offline:true,viewport:{width:820,height:460}})
    const shot=(v,name)=>'<figure><img src="data:image/png;base64,'+fs.readFileSync(path.join(root,"build",v+"直方图-"+name+".png")).toString("base64")+'"/></figure>'
    const examples=[["原片","原片"],["调亮","+0.32 EV"],["调暗","−0.77 EV"]]
    await page.setContent(`<!DOCTYPE html><html lang="zh-CN"><meta charset="utf-8"><style>
    body{margin:0;background:#141414;color:#eee;font:15px/1.4 "Microsoft YaHei UI",sans-serif}
    main{display:grid;grid-template-columns:90px repeat(2,334px);gap:14px 10px;padding:20px 21px;align-items:center}
    figure{margin:0;background:#212121;display:grid;place-items:center;height:110px;border-radius:9px}
    h3,h4{margin:0;font-weight:500}h3{padding:3px 0;font-size:17px}h3:last-of-type{color:#ffdc44}
    h4{font:500 15px "Segoe UI","Microsoft YaHei UI",sans-serif;color:#bfbfbf}
    </style><main><h4>RGB 直方图</h4><h3>上个版本</h3><h3>新版</h3>${examples.map(([key,title])=>"<h4>"+title+"</h4>"+shot("旧",key)+shot("新",key)).join("")}</main></html>`)
    await page.evaluate(()=>Promise.all([...document.images].map(img=>img.decode())))
    await page.locator("main").screenshot({path:path.join(root,"docs","直方图新旧对照.png")})
  }finally{await browser.close()}
}
report().catch(e=>{console.error(e);process.exitCode=1})

