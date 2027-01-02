import React,{useEffect,useState,useRef} from "react"
import {House,FolderSimple,Trash,Images,Camera,Sparkle,Plus,MagnifyingGlass,ArrowRight,
  MagicWand,ArrowClockwise,SortAscending,ClipboardText,FolderOpen,ArrowsClockwise,CheckCircle,
  DotsThree,PencilSimple,ArrowCounterClockwise,CaretLeft,CaretRight,ClockCounterClockwise,DownloadSimple,
  CameraPlus,Keyboard,Sun,SelectionBackground,CursorClick,Drop,Palette,Scissors,TShirt,ImageSquare,
  UserFocus,Crop,X,FolderPlus,SlidersHorizontal,ArrowsOutCardinal,Flag,Stack,BezierCurve,
  ImageBroken,Question,Eye,ArrowUpRight,Minus,Square,CopySimple,WarningCircle,Check} from "@phosphor-icons/react"
import {Button,Dialog,Busy,Tick} from "./shared"
import {call,readSaved,store} from "./bridge"

export const features=[
  ["AI 补光","portrait",Sun,"脸部提亮，柔化阴影","fill"],
  ["证件照换背景","image",SelectionBackground,"选择底色、透明背景或本地图片","backdrop"],
  ["AI 点修","pointer",CursorClick,"点选人脸、服装或背景"],
  ["质感磨皮","portrait",UserFocus,"保留纹理，柔化肤质","smooth"],
  ["局部追色","local",Drop,"给选区匹配参考色彩","match"],
  ["色彩风格","looks",Palette,"滤镜和参考图追色"],
  ["衣物美化","clothes",TShirt,"减轻衣物褶皱和杂色"],
  ["构图裁剪","crop",Crop,"调整比例、旋转与镜像"],
  ["智能挑图","gallery",Flag,"筛选相似、虚焦和闭眼照片"],
  ["曲线调色","color",BezierCurve,"精确控制明暗与通道","curves"],
  ["手动液化","liquify",ArrowsOutCardinal,"局部推移与塑形"],
  ["污点修复","heal",Scissors,"涂抹修复画面瑕疵"],
  ["创意排版","creative",Stack,"照片边框、图层和文字"],
  ["一键精修","portrait",MagicWand,"自动校色和人像修饰","auto"]
]

export function dateText(t) {
  const date=new Date(t)
  return date.getFullYear()+"."+String(date.getMonth()+1).padStart(2,"0")+"."+String(date.getDate()).padStart(2,"0")+" "+date.toTimeString().slice(0,5)
}
export function WindowControls({closeApp}) {
  const [maximized,setMax]=useState(true)
  const run=action=>call("window",{action}).then(setMax)
  const controls=useRef(null)
  useEffect(()=>{
    const button=controls.current.children[1]
    let raf,active=true
    function sync(){
      cancelAnimationFrame(raf)
      raf=requestAnimationFrame(()=>{
        const rect=button.getBoundingClientRect()
        const pixels=v=>Math.round(v*window.devicePixelRatio)
        call("window",{action:"geometry",width:pixels(innerWidth),
          left:pixels(rect.left),right:pixels(rect.right),top:pixels(rect.top),bottom:pixels(rect.bottom)
        }).then(value=>{if(active)setMax(value)}).catch(()=>{})
      })
    }
    const observer=new ResizeObserver(sync)
    observer.observe(button)
    window.addEventListener("resize",sync)
    window.addEventListener("focus",sync)
    sync()
    return ()=>{active=false;observer.disconnect();cancelAnimationFrame(raf)
      window.removeEventListener("resize",sync);window.removeEventListener("focus",sync)}
  },[])
  return <div ref={controls} className="window-controls row">
    <Button className="icon" icon={Minus} title="最小化" onClick={()=>run("minimize")}/>
    <Button className="icon" icon={maximized?CopySimple:Square} title={maximized?"向下还原":"最大化"} onClick={()=>run("maximize")}/>
    <Button className="icon close-app" icon={X} title="关闭窗口" onClick={closeApp}/>
  </div>
}

export function ProjectName({name="",save,close}) {
  const [value,setValue]=useState(name)
  const [error,setError]=useState("")
  const [busy,setBusy]=useState(false)
  async function submit(){
    if(busy||!value.trim())return
    setBusy(true)
    try{await save(value.trim());close()}catch(e){setError(e.message);setBusy(false)}
  }
  return <Dialog title={name?"重命名项目":"创建新项目"} close={close}>
    <div className="dialog-body"><div className="count-field"><input className="wide-input" placeholder="请输入项目名称" value={value}
      onChange={e=>setValue(e.target.value)} autoFocus maxLength={40} onFocus={e=>e.target.select()}
      onKeyDown={e=>{if(e.key==="Enter"&&!e.nativeEvent.isComposing)submit()}}/><small>{value.length}/40</small></div>
      {error&&<span className="failure">{error}</span>}
    </div>
    <footer><Button className="primary" disabled={busy||!value.trim()} onClick={submit}>保存</Button></footer>
  </Dialog>
}

function Cover({p}) {
  return <div className={"cover mosaic"+p.covers.length}>
    {p.covers.length?p.covers.map((url,i)=><img key={i} src={url} draggable={false} alt=""/>):<Images size={34} weight="light"/>}
    <span>{p.adjusted>0?"已修"+p.adjusted+"张，":""}共{p.count}张</span>
  </div>
}
const nav=[["home","主页",House],["box","AI 工具箱",MagicWand],["local","本地项目",FolderSimple],["link","联机拍摄",Camera],["delivery","选片交付",CheckCircle],["trash","回收站",Trash]]
const sorts=[["opened","上次打开时间"],["updated","更新时间"],["created","创建时间"],["name","项目名称"],["count","照片数量"]]

function FeatureStrip({run,images,showAll=false,search=""}){
  const ref=useRef(null)
  const [pos,setPos]=useState({left:false,right:true})
  function moved(){
    const node=ref.current
    if(!node?.isConnected)return
    setPos({left:node.scrollLeft>3,right:node.scrollLeft+node.clientWidth<node.scrollWidth-3})
  }
  useEffect(()=>{
    if(showAll)return
    const observer=new ResizeObserver(moved)
    observer.observe(ref.current)
    return ()=>observer.disconnect()
  },[showAll])
  function scroll(sign){ref.current?.scrollBy({left:sign*Math.max(244,ref.current.clientWidth*.68),behavior:"smooth"})}
  const rows=features.filter(r=>(r[0]+r[3]).toLowerCase().includes(search.toLowerCase()))
  return <div className="feature-wrap">
    <div ref={ref} className={"features "+(showAll?"feature-grid":"")} onScroll={moved} onWheel={e=>{
      if(!showAll&&Math.abs(e.deltaX)>Math.abs(e.deltaY))ref.current.scrollLeft+=e.deltaX
    }}>
      {rows.map((f,i)=>{
        const [label,target,Icon,desc]=f
        const image=images[[0,2,1,0,1,2,1,2,0][i]??i%3]
        return <button key={label} title={desc} className={"feature feature-"+i%6} onClick={()=>run(f)}>
          <Icon size={19} weight="light"/><span>{label}</span>{showAll&&<small>{desc}</small>}
          {image&&<div className="feature-art"><img alt="" src={image}/><img alt="" src={image}/></div>}
        </button>
      })}
      {!rows.length&&<div className="muted">没有匹配的工具</div>}
    </div>
    {!showAll&&pos.left&&<Button title="上一组" icon={CaretLeft} className="icon pager left" onClick={()=>scroll(-1)}/>}
    {!showAll&&pos.right&&<Button title="下一组" icon={CaretRight} className="icon pager" onClick={()=>scroll(1)}/>}
  </div>
}

export function Home({library:lib,open,openProject,projectName,pick,watch,runFeature,notify,closeApp,tab,setTab,dialog,run}) {
  const [search,setSearch]=useState("")
  const [sort,setSort]=useState(()=>readSaved("snow.order","opened"))
  const [group,setGroup]=useState(0)
  const [sel,setSel]=useState([])
  const [filter,setFilter]=useState("all")
  const [menu,setMenu]=useState(null)
  const searchBox=useRef(null)
  const anchor=useRef(null)
  const isTrash=tab==="trash"
  const isHome=tab==="home"
  const isTools=tab==="box"
  const demo=lib.projects.find(p=>p.demo&&!p.removed)
  const images=demo?.covers||lib.projects.find(p=>!p.removed&&p.covers.length)?.covers||[]
  const projects=lib.projects.filter(p=>!!p.removed===isTrash&&p.name.toLowerCase().includes(search.trim().toLowerCase())&&
    (!isHome||(!group||group===1&&!p.demo||group===2&&p.demo))&&
    (!isHome||filter==="all"||filter==="adjusted"&&p.adjusted||filter==="original"&&!p.adjusted))
    .sort((a,b)=>isTrash?b.removed-a.removed:sort==="name"?a.name.localeCompare(b.name,"zh-CN",{numeric:true}):b[sort]-a[sort])
  const selected=projects.filter(p=>sel.includes(p.id))
  const single=selected.length===1?selected[0]:null
  const selectTab=key=>{
    if(key==="link")return open("link")
    if(key==="delivery")return open("tasks")
    setTab(key);setSearch("");setSel([]);setMenu(null);setGroup(0);setFilter("all")
  }
  const change=(ids,action,name)=>run(async()=>{
    await lib.change(ids,action,name)
    setSel([]);setMenu(null)
    notify(action==="restore"?"项目已恢复":action==="trash"?"已移到回收站":"项目记录已清除")
  })
  function trash(list) {
    if(!list.length)return
    const ids=list.map(p=>p.id)
    setMenu(null)
    open({title:isTrash?"永久移除项目":"移到回收站",text:"将"+list.length+" 个项目"+(isTrash?"的编辑记录永久清除，无法恢复。":"移到回收站，随时可以恢复。")+"原始照片保留在磁盘上。",
      label:isTrash?"永久移除":"移到回收站",ok:()=>change(ids,isTrash?"purge":"trash")})
  }
  function choose(p,e) {
    if(e.shiftKey&&anchor.current){
      const ai=projects.findIndex(v=>v.id===anchor.current), bi=projects.indexOf(p)
      if(ai>=0){setSel(projects.slice(Math.min(ai,bi),Math.max(ai,bi)+1).map(p=>p.id));return}
    }
    anchor.current=p.id
    setSel(e.ctrlKey?(sel.includes(p.id)?sel.filter(v=>v!==p.id):[...sel,p.id]):[p.id])
  }
  function launch(p){if(isTrash)return change([p.id],"restore");openProject(p.id)}
  function context(e,p) {
    e.preventDefault()
    if(!sel.includes(p.id))setSel([p.id])
    setMenu({x:Math.min(innerWidth-180,e.clientX),y:Math.min(innerHeight-160,e.clientY)})
  }
  useEffect(()=>{
    function outside(e){if(!e.target.closest(".flyout"))setMenu(null)}
    function keys(e) {
      if(dialog||e.isComposing)return
      const key=e.key.toLowerCase()
      if(key==="escape"){setMenu(null);setSel([]);setSearch("");searchBox.current?.blur();return}
      if(key==="f"&&e.ctrlKey){e.preventDefault();searchBox.current?.focus();return}
      if(["INPUT","TEXTAREA","SELECT"].includes(e.target.tagName))return
      if(key==="n"&&e.ctrlKey)projectName()
      else if(key==="o"&&e.ctrlKey)single?launch(single):selectTab("local")
      else if(key==="a"&&e.ctrlKey)setSel(projects.map(p=>p.id))
      else if(key==="d"&&e.ctrlKey)setSel([])
      else if(key==="enter"&&single)launch(single)
      else if(key==="f2"&&single&&!isTrash)projectName(single)
      else if((key==="delete"||key==="backspace")&&selected.length)trash(selected)
      else if(e.ctrlKey&&key==="s")open("tasks")
      else return
      e.preventDefault()
    }
    window.addEventListener("pointerdown",outside)
    window.addEventListener("keydown",keys)
    return ()=>{window.removeEventListener("pointerdown",outside);window.removeEventListener("keydown",keys)}
  })
  const heading=nav.find(r=>r[0]===tab)?.[1]
  return <div className="home">
    <header className="titlebar row">
      <img src="./snow.ico" width="24" height="24" alt="像素雪糕"/>
      <div className="global-search row"><MagnifyingGlass size={17}/><input placeholder={isTools?"搜索工具":"搜索所有项目"} ref={searchBox} value={search} onChange={e=>{setSearch(e.target.value);setSel([])}} onKeyDown={e=>{if(e.key==="Enter"&&projects.length===1&&!isTools&&!isTrash)launch(projects[0])}}/>{search&&<button onClick={()=>setSearch("")}><X size={13}/></button>}</div>
      <div className="top-actions row"><Button title="创建新项目 · Ctrl + N" icon={FolderPlus} onClick={()=>projectName()}>新建项目</Button>
        <div className="button-group row"><Button title="导出列表 · Ctrl + S" icon={DownloadSimple} className="icon" onClick={()=>open("tasks")}/>
        <Button title="快捷键与帮助" icon={Keyboard} className="icon" onClick={()=>open("help")}/></div>
      </div>
      <WindowControls closeApp={closeApp}/>
    </header>
    <aside className="home-nav">
      <div className="brand row"><img src="./snow.ico" alt=""/>像素雪糕</div>
      <nav>{nav.map(([key,name,Icon])=><button key={key} onClick={()=>selectTab(key)} className={"row "+(key===tab?"active":"")}>
        <Icon weight={tab===key?"fill":"duotone"} size={16}/>{name}
        {key==="box"&&<small>AI</small>}{["box","delivery"].includes(key)&&<ArrowRight className="end" size={14}/>}
      </button>)}</nav>
      <div className="nav-foot">
        <button onClick={()=>open("help")} className="guide-link">使用帮助与快捷键</button>
        <button className="home-poster" onClick={()=>demo?launch(demo):runFeature(features[13])}>
          {images.length>0&&<img src={images[0]} alt=""/>}<span>{demo?"示例照片":"一键精修"}</span><b>{demo?"人像修图":"自然人像"}</b><ArrowUpRight size={17}/>
        </button>
      </div>
    </aside>
    <main className="home-body scroll" key={tab} onPointerDown={e=>{if(!e.target.closest("button,.project,select,.flyout"))setSel([])}}>
      <h1>{heading}</h1>
      {isHome&&!search&&<>
        <div className="launch-grid">
          <button className="import-tile" onClick={()=>pick("pick",true)}>
            <i><Plus size={29}/></i><strong>照片导入</strong><span>拖动或点击导入图片</span>
          </button>
          <button onClick={()=>open("link")}><i><Camera size={25} weight="light"/></i><strong>联机拍摄</strong><span>{watch?"正在监看文件夹":"相机文件夹联动"}</span></button>
          <button onClick={()=>selectTab("box")}><i><MagicWand size={26} weight="duotone"/></i><strong>AI 工具箱</strong><span>人像与色彩工具</span></button>
          <button onClick={()=>open("assistant")}><i><Sparkle size={26} weight="duotone"/></i><strong>像素助手</strong><span>查找修图功能</span></button>
        </div>
        <h3>快捷功能</h3><FeatureStrip images={images} run={runFeature}/>
      </>}
      {isTools?<FeatureStrip images={images} run={runFeature} search={search} showAll/>:<>
        <div className="project-controls row">
          {isHome&&<div className="tabs row">{["最近浏览","我创建的","示例项目"].map((label,i)=><button key={i} className={group===i?"chosen":""} onClick={()=>{setGroup(i);setSel([])}}>{label}</button>)}</div>}
          {!!selected.length&&<div className="row selection-actions">
            {single&&<Button onClick={()=>launch(single)}>{isTrash?"恢复":"打开"}</Button>}
            {single&&!isTrash&&<Button icon={PencilSimple} className="icon small" title="重命名" onClick={()=>projectName(single)}/>}
            {isTrash&&selected.length>1&&<Button onClick={()=>change(sel,"restore")}>恢复所选</Button>}
            <Button icon={Trash} className="icon small" title={isTrash?"永久移除":"移到回收站"} onClick={()=>trash(selected)}/></div>}
          <div className="fill"/>
          {isHome&&<label className="outline-select"><UserFocus size={14}/><select aria-label="项目筛选" value={filter} onChange={e=>{setFilter(e.target.value);setSel([])}}><option value="all">全部项目 {lib.projects.filter(v=>!v.removed).length}</option><option value="adjusted">已修图</option><option value="original">未修图</option></select></label>}
          {!isTrash&&<label className="outline-select"><SortAscending size={15}/><select aria-label="项目排序" value={sort} onChange={e=>{setSort(e.target.value);store("snow.order",e.target.value)}}>{sorts.map(([val,label])=><option key={val} value={val}>{label}</option>)}</select></label>}
          {isHome&&<Button icon={ArrowClockwise} className="outline" onClick={()=>run(async()=>{await lib.refresh();notify("已刷新项目")})}>刷新</Button>}
          {isTrash&&<small>这里仅保留项目记录，原片始终留在磁盘上</small>}
        </div>
        <div className="projects">
          {tab==="local"&&!search&&<button title="创建新项目" className="project create" onClick={()=>projectName()}><Plus size={56} weight="thin"/></button>}
          {projects.map(p=><article key={p.id} aria-label={p.name} role="button" tabIndex={0} title={isTrash?"双击恢复项目":"双击打开项目"}
            className={"project "+(sel.includes(p.id)?"chosen":"")} onClick={e=>choose(p,e)} onDoubleClick={()=>launch(p)}
            onKeyDown={e=>{if(e.key==="Enter"){e.stopPropagation();launch(p)}}} onContextMenu={e=>context(e,p)}>
            <Cover p={p}/><div className="project-info"><b>{p.name}</b><span>{isTrash?"移除于":"更新于"}{dateText(p.removed||p.updated)}</span></div>
            <button title="项目菜单" className="more" onClick={e=>{e.stopPropagation();context(e,p)}} onDoubleClick={e=>e.stopPropagation()}><DotsThree size={20} weight="bold"/></button>
          </article>)}
        </div>
        {!projects.length&&(tab!=="local"||search)&&<div className="empty-state"><FolderOpen size={42} weight="light"/>{isTrash?"回收站为空":search?"没有匹配的项目":"暂无项目"}{!isTrash&&<Button className="outline" icon={FolderOpen} onClick={()=>pick("folder",true)}>导入文件夹</Button>}</div>}
        {menu&&<div className="flyout fixed" style={{top:menu.y,left:menu.x}} onClick={()=>setMenu(null)}>
          {single&&!isTrash&&<><Button icon={FolderOpen} onClick={()=>launch(single)}>打开项目</Button>
            <Button icon={PencilSimple} onClick={()=>projectName(single)}>重命名</Button></>}
          {isTrash&&<Button icon={ArrowCounterClockwise} onClick={()=>change(sel,"restore")}>恢复项目</Button>}
          <Button icon={Trash} onClick={()=>trash(selected)}>{isTrash?"永久移除":"移到回收站"}</Button>
        </div>}
      </>}
      <div className="home-tools"><Button icon={FolderOpen} title="导入文件夹" className="icon" onClick={()=>pick("folder",true)}/><Button icon={Question} title="使用帮助" className="icon" onClick={()=>open("help")}/></div>
    </main>
  </div>
}
