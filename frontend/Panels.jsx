import React,{useState,useEffect,useRef,useLayoutEffect} from "react"
import {X,Plus,CaretRight,CaretDown,Check,Trash,MagnifyingGlass,MagicWand,UserFocus,UserCircle,Smiley,ClockCounterClockwise,ImageSquare,Palette,Crop,SelectionBackground,
  TShirt,PawPrint,CirclesThree,Camera,Keyboard,ArrowsOut,ArrowCounterClockwise,Question,ArrowClockwise,LinkSimple,FloppyDisk,Sparkle,CursorClick,Stack,SlidersHorizontal,ArrowsIn,Eye,Star,SortAscending,GearSix} from "@phosphor-icons/react"
import {Button,Range,Section,Busy} from "./shared"
import {Group,MaskToggle,NavTabs,Segments,Controls} from "./Controls"
import {call} from "./bridge"
import {Manual,Creative} from "./Tools"
import {CropTools} from "./CropTools"
import {Background,ImageHeader} from "./ImagePanel"
import {imageSections} from "./parameters"
import {Color,Looks,ZoneBar} from "./Color"
import {zoneTabs} from "./zones"
import {SkinChoices,MakeupPalette} from "./PresetControls"
import {LOOKS,portraitRows,parentOf,clothRows,colorRows,groups,TRANSFER,syncParams,withFace} from "./parameters"
import {FacePanel,BlemishPanel,EyePanel,SkinPanel,MakeupPanel,SideSlider} from "./FacePanel"
import {mergeFace,pairedNames,rightKeys} from "./faceSchema"
import {Local,LocalTitle,HistogramHeader} from "./Local"

export const rail=[
  ["looks","AI 色彩",Sparkle,"AI 色彩","Ctrl+E"],["color","调色",Palette,"色彩调节","E"],
  ["local","局部",SelectionBackground,"局部调色","Ctrl+W"],["portrait","人像",Smiley,"人像美化","R"],
  ["image","图像",ImageSquare,"图像美化","T"],["clothes","衣物",TShirt,"衣物美化","Y"],
  ["pet","宠物",PawPrint,"宠物美化"],["post","后调色",CirclesThree,"后期调色","Ctrl+Shift+E"],
  ["crop","裁剪",Crop,"裁剪旋转","C"],["history","历史",ClockCounterClockwise,"历史记录","Shift+V"],
  ["link","联机",Camera,"联机拍摄"]
]
const sections={
  portrait:portraitRows.map(r=>r[0]),
  color:["AI 色彩","配置文件","滤镜","白平衡","影调","色阶","曲线","HSL","色彩编辑器","颜色分级","可选颜色","细节","颗粒","镜头调整","透视矫正","校准","创意色彩"],
  image:["背景调整","证件照换背景","换天空"],
  crop:["裁剪","旋转","扩展画布"],
  looks:["色彩风格","AI 追色","滤镜"],
  local:["蒙版调整",...zoneTabs,"局部追色"]
}
const alias={"曲线":"curves","证件照换背景":"backdrop","局部追色":"match"}
export {Presets} from "./Presets"

function Clothing({x,values,apply}){
  const sections=[["clothes","全部"],["clothTop","上衣"],["clothBottom","下装"]]
  const [mask,setMask]=useState("clothes")
  const rows=clothRows.filter(([k])=>!["crease","fold"].includes(k)||values[k]!=null)
  return <Group title="衣服调整" rows={rows} values={values} apply={apply}
    extra={<MaskToggle x={x} name={mask}/>}
    before={<>
      <div className="row cloth-preview">蒙版范围<span className="fill"/>
        <Segments value={mask} options={sections} change={id=>{setMask(id);x.showMask(id===x.mask?null:id)}}/>
      </div>
      {x.mask===mask&&x.photo.shown===mask&&x.photo.maskEmpty&&<p className="tools-tip" role="status">未识别到{mask==="clothBottom"?"下装":mask==="clothTop"?"上衣":"衣物"}区域，参数仍会保留。</p>}
      <h4>衣服祛褶皱</h4>
    </>}/>
}

function PortraitHeader({x}){
  const people=x.photo.analysis?.faces||[]
  return <>
    <div className="people-grid">
      {groups.map(label=><button key={label} className={x.scope===label?"chosen":""} disabled={!people.length&&label!=="所有人"}
        onClick={()=>x.chooseScope(label)}>{label}{label==="所有人"&&<LinkSimple size={14}/>}</button>)}
    </div>
    {x.scope==="单人"&&<div className="face-strip row scroll">{people.map((f,i)=>
      <button key={i} className={x.face===i?"chosen":""} title={"调整第 "+(i+1)+" 人"} onClick={()=>x.setFaceScope("单人",i)}>
        <img src={f.thumb} alt={"人物 "+(i+1)}/></button>)}</div>}
  </>
}
function BodyRows({x,kind,rows,values,apply}){
  const {links,setLinks}=x
  const [result,setResult]=useState(null)
  const [attempt,retry]=useState(0)
  const item=x.item
  useEffect(()=>{
    let alive=true
    if(!item||item.offline)return
    setResult(null)
    call("anatomy",{path:item.path,modified:item.modified,kind}).then(data=>{
      if(alive)setResult(data)
    }).catch(err=>{if(alive)setResult({error:err.message})})
    return ()=>{alive=false}
  },[item?.path,item?.modified,kind,attempt])
  if(!result)return <Busy>正在识别{kind==="hands"?"手部":"身体关键点"}</Busy>
  if(result.error)return <p className="tools-tip">{result.error}<button onClick={()=>retry(n=>n+1)}>重新识别</button></p>
  const {counts:c,keys}=result
  const message=kind==="hands"?(c.hands?"已识别 "+c.hands+" 只手":"未识别到清晰的手部，可用局部画笔精修"):
    kind==="feet"?(c.feet?"已识别 "+c.feet+" 只脚，仅调整裸露皮肤":"未识别到脚部，请使用包含腿脚的全身照"):
    c.shoulders?("已识别 "+c.shoulders+" 人 · "+(c.standing?"站立全身":c.torsos?"躯干":"头肩")+" · "+x.scope):"未识别到身体，请使用能看清肩膀的照片"
  return <>
    <div className="body-hint">{message}</div>
    {rows.filter(r=>!parentOf[r[0]]&&!rightKeys[r[0]]).map(row=>{
      if(["thighLength","calfLength"].includes(row[0])&&!values[row[0]])return null
      const available=row[0]==="shapeGuard"?c.shoulders>0:keys.includes(row[0])
      return <fieldset key={row[0]} disabled={!available} title={available?"":"画面中未识别到对应部位"}>
        {pairedNames.includes(row[0])?
          <SideSlider row={row} values={values} apply={apply} links={links} setLinks={setLinks} active={[available,available]}/>:
          <Controls rows={[row,...rows.filter(r=>parentOf[r[0]]===row[0])]} values={values} apply={apply}/>}
      </fieldset>
    })}
  </>
}
function BodyGroup({x,title,rows,kind,p}){
  const current=useRef(x)
  current.current=x
  const Body=React.useCallback(props=><BodyRows {...props} x={current.current} kind={kind}/>,[kind])
  return <Group title={title} rows={rows} values={p} open={rows.some(([key])=>p[key])}
    apply={(changes,key,label)=>{
      if(x.mask)x.showMask(null)
      const {shapeGuard,...personal}=changes
      if(Object.hasOwn(changes,"shapeGuard")&&!Object.keys(personal).length)return x.edit(changes,key,label)
      if(!Object.hasOwn(changes,"shapeGuard"))return x.faceEdit(personal,key,label)
      x.faceEdit(personal,key,label,{shapeGuard})
    }} Content={Body}
    extra={<MaskToggle x={x} name={kind==="pose"?"figure":kind}/>}/>
}
function Portrait({x}){
  const p=x.item?.params||{}
  const profile=x.scope==="单人"?(p.matchFaceGroups?x.hints[x.face]:p.faceGroups?.[x.face]):x.scope
  const values=mergeFace(p,p.profiles?.[profile],x.scope==="单人"?p.faces?.[x.face]:null)
  const {links,setLinks}=x
  const people=x.photo.analysis?.faces
  return <>
    {people&&!people.length&&<p className="tools-tip">没有检测到清晰人脸。可以继续调整身体、头发、背景和色彩。</p>}
    {portraitRows.map(([title,rows,sub,kind],i)=>kind?<BodyGroup key={kind+x.scope+x.face} {...{x,title,rows,kind}} p={values}/>:<fieldset key={title} disabled={!people||i<7&&people.length===0}>
      {i===2?<FacePanel key={x.scope+x.face} {...{x,rows,title,values,links,setLinks}}/>:
       i===0?<BlemishPanel key={x.scope+x.face} {...{x,rows,sub,title,values,links,setLinks}}/>:
       i===1?<SkinPanel key={x.scope+x.face} {...{x,rows,sub,title,values,links,setLinks}}><SkinChoices x={x} values={values}/></SkinPanel>:
       i===5?<EyePanel key={x.scope+x.face} {...{x,rows,title,values,links,setLinks}}/>:
       i===6?<MakeupPanel key={x.scope+x.face} {...{x,rows,title,values,links,setLinks}}><MakeupPalette x={x} values={values}/></MakeupPanel>:
       <Group key={x.scope+x.face} title={title} rows={rows} sub={sub} values={values} apply={x.faceEdit}
        extra={(i===7||i===8)&&<MaskToggle x={x} name={i===7?"body":"hair"}/>}/>}
    </fieldset>)}
  </>
}
function History({x}){
  const h=x.lib.history
  const own=cmd=>cmd.changes.some(r=>r.id===x.item?.id)
  const rows=h.undo.filter(own),future=h.redo.filter(own)
  return <div className="history-panel">
    <div className="row">
      <Button className="block full" icon={ArrowCounterClockwise} disabled={!rows.length} onClick={()=>x.travel("undo")}>撤销</Button>
      <Button className="block full" icon={ArrowClockwise} disabled={!future.length} onClick={()=>x.travel("redo")}>重做</Button>
    </div>
    {future.map((cmd,i)=><button key={i} className="history-entry redo" onClick={()=>x.travel("redo",false,cmd)}>{cmd.label}</button>)}
    {[...rows].reverse().map((cmd,i)=><button key={i} className={"history-entry "+(!i?"chosen":"")}
      onClick={()=>{if(i)x.travel("undo",false,rows[rows.length-i])}}>{cmd.label}<small>{new Date(cmd.time).toLocaleTimeString("zh-CN",{hour12:false})}</small></button>)}
    <button className="history-entry" disabled={!rows.length} onClick={()=>x.travel("undo",false,rows[0])}>打开时的状态</button>
    <p className="tools-tip">本次打开项目的调整记录。选择某一步可回到该状态，最后的调整参数保存在本机。</p>
  </div>
}
function Rail({x}){
  const [hover,setHover]=useState(null)
  const [menu,setMenu]=useState(null)
  const menuRef=useRef()
  const timeout=useRef()
  function show(name,target) {
    clearTimeout(timeout.current)
    if(menu)return
    const rect=target.getBoundingClientRect()
    if(!sections[name]){setHover(null);return}
    timeout.current=setTimeout(()=>setHover({name,y:Math.max(45,Math.min(innerHeight-30-sections[name].length*32,rect.y))}),280)
  }
  function leave(){clearTimeout(timeout.current);setHover(null)}
  useEffect(()=>()=>clearTimeout(timeout.current),[])
  function openMenu(e){
    e.preventDefault();e.stopPropagation();leave()
    const anchor=e.target.closest("button")||e.currentTarget
    const rect=anchor.getBoundingClientRect()
    const x0=e.clientX||rect.left,y0=e.clientY||rect.top
    setMenu({anchor,left:Math.max(4,Math.min(innerWidth-113,x0-108)),top:Math.max(4,Math.min(innerHeight-74,y0))})
  }
  useLayoutEffect(()=>{
    if(!menu)return
    const dismiss=()=>setMenu(null)
    const outside=e=>{if(!menuRef.current?.contains(e.target))dismiss()}
    const keys=e=>{
      if(!["Escape","ArrowUp","ArrowDown","Home","End","Tab"].includes(e.key))return
      e.stopPropagation()
      if(e.key==="Tab"){dismiss();return}
      e.preventDefault()
      if(e.key==="Escape"){dismiss();menu.anchor.focus({preventScroll:true});return}
      const buttons=menuRef.current.querySelectorAll("button")
      buttons[e.key==="Home"?0:e.key==="End"?1:document.activeElement===buttons[0]?1:0].focus()
    }
    menuRef.current.querySelector('[aria-checked="true"]')?.focus({preventScroll:true})
    window.addEventListener("pointerdown",outside,true);window.addEventListener("keydown",keys,true)
    window.addEventListener("resize",dismiss);window.addEventListener("blur",dismiss)
    return ()=>{
      window.removeEventListener("pointerdown",outside,true);window.removeEventListener("keydown",keys,true)
      window.removeEventListener("resize",dismiss);window.removeEventListener("blur",dismiss)
    }
  },[menu])
  return <nav className="rail-container" onMouseLeave={leave} onContextMenu={openMenu} aria-label="右侧功能栏">
    <div className="rail" onScroll={()=>{leave();setMenu(null)}}>{rail.map(([id,name,Icon,title,key])=>
      <button key={id} aria-label={name} title={title+(key?" · "+key:"")} className={"rail-item "+(x.tab===id&&(!x.compact||x.drawer)?"chosen ":"")+(id==="portrait"||id==="link"?"separated":"")}
        aria-expanded={x.compact&&id!=="link"?x.drawer&&x.tab===id:undefined}
        onMouseEnter={e=>!x.compact&&show(id,e.currentTarget)} onClick={()=>{leave();if(x.compact&&x.drawer&&x.tab===id)x.setDrawer(false);else x.panel(id)}}>
          <i><Icon size={20} weight={["history","crop","local"].includes(id)?"regular":"fill"}/></i><span>{name}</span>
      </button>)}
      <div className="fill"/>
      <Button title="手动工具" icon={CursorClick} className="icon" active={x.tab==="manual"} onClick={()=>x.panel("manual")}/>
      <Button title="使用帮助" icon={Question} className="icon" onClick={()=>x.open("help")}/>
    </div>
    {hover&&<div className="flyout hover-nav" style={{top:hover.y}}>{sections[hover.name].map(name=>
      <Button key={name} onClick={()=>{leave();x.panel(hover.name,alias[name]||name)}}>{name}</Button>)}</div>}
    {menu&&<div className="rail-options" ref={menuRef} role="menu" aria-label="功能栏显示方式" style={{left:menu.left,top:menu.top}}>
      {["图标和文本","仅图标"].map((label,i)=><button type="button" key={label} role="menuitemradio"
        aria-checked={x.railLabels===(i===0)} onClick={()=>{
          x.setPrefs("rail-labels",i===0);setMenu(null);menu.anchor.focus({preventScroll:true})
        }}><i>{x.railLabels===(i===0)&&<Check size={14}/>}</i>{label}</button>)}
    </div>}
  </nav>
}
export function Panel(x) {
  const {item,tab,panel,edit,jump}=x
  const [active,setActive]=useState("")
  const [links,setLinks]=useState({})
  const scroll=useRef()
  const lookScroll=useRef(0)
  const lookView=tab!=="looks"?null:jump?.section==="滤镜"?"滤镜":
    ["参考图追色","AI 追色"].includes(jump?.section)?"AI 追色":"色彩风格"
  const p=item?.params||{}
  const nav=rail.find(r=>r[0]===tab)
  const Icon=nav?.[2]||(tab==="creative"?Stack:CursorClick)
  const title=tab==="crop"?"裁剪工具":nav?.[3]||(tab==="manual"?"手动工具":"创意")
  const page=tab==="color"&&x.colorZone!=="all"?zoneTabs:tab==="local"?(x.local.editing?null:!x.local.current?["蒙版调整"]:sections.local):sections[tab]
  function go(key){
    const node=scroll.current
    if(!node||!key)return
    if(key.startsWith("curve-"))key="curves"
    if(key.startsWith("hue-"))key="HSL"
    const field=node.querySelector('[data-key="'+key+'"]')
    const titleKey=tab==="image"?imageSections.find(([,rows])=>rows.some(row=>row[0]===key))?.[0]||key:key
    const sectionKey=tab==="portrait"?portraitRows.find(([,rows])=>rows.some(row=>row[0]===key))?.[0]||key:alias[titleKey]||titleKey
    const section=field?.closest(".section")||node.querySelector('[data-section="'+sectionKey+'"]')
    if(!section)return
    const title=section.querySelector(".section-title")
    if(title?.getAttribute("aria-expanded")==="false")title.click()
    requestAnimationFrame(()=>{
      if(!node.isConnected)return
      const targetTab=section.querySelector('[data-controls~="'+key+'"]')
      if(!field&&targetTab&&!targetTab.matches(":disabled")&&targetTab.getAttribute("aria-selected")!=="true"){
        targetTab.click()
        requestAnimationFrame(()=>go(key))
        return
      }
      const parent=tab==="image"&&(parentOf[key]||(["shadowX","shadowY","shadowDistance","shadowAngle"].includes(key)?"shadowAmount":null))
      const el=field||section.querySelector('[data-key="'+key+'"]')||(parent&&section.querySelector('[data-key="'+parent+'"]'))||section
      node.scrollTop+=el.getBoundingClientRect().top-node.getBoundingClientRect().top-2
      setActive(Object.keys(alias).find(k=>alias[k]===section.dataset.section)||section.dataset.section)
      if(el!==section)el.animate([{backgroundColor:"#ffdd4c40"},{backgroundColor:"transparent"}],{duration:1100})
    })
  }
  useLayoutEffect(()=>{
    if(scroll.current)scroll.current.scrollTop=lookView==="色彩风格"?lookScroll.current:0
    setActive(page?.[0])
    if(jump&&!lookView&&jump.section!=="预设蒙版")go(jump.section)
  },[jump,tab,x.colorZone,tab==="local"&&x.local.editing])
  function detect(){
    const node=scroll.current
    if(!page||!node)return
    if(lookView){
      if(lookView==="色彩风格")lookScroll.current=node.scrollTop
      return
    }
    const top=node.getBoundingClientRect().top
    const current=[...node.querySelectorAll("[data-section]")].find(el=>el.getBoundingClientRect().bottom>top+20)
    if(current)setActive(Object.keys(alias).find(k=>alias[k]===current.dataset.section)||current.dataset.section)
  }
  return <>
    <aside className={"adjustments"+(tab==="local"?" roi-panel"+(x.local.editing?" editing":""):"")}>
      <div className={"panel-title row"+(tab==="image"?" image-header":"")}>{tab==="local"?<LocalTitle x={x}/>:<><Icon size={15} weight="fill"/>{title}
        <span className="fill"/></>}
        {x.compact&&<Button className="icon small fold-panel" icon={CaretRight} title="收起调节面板" onClick={()=>x.setDrawer(false)}/>}
        {lookView&&<button className="to-adjust row" onClick={()=>panel("color","AI 色彩")}>色彩调节<CaretRight size={12}/></button>}
        {tab==="portrait"&&<Button className="icon small" icon={UserFocus} title="人物分组 · Shift + A" onClick={()=>x.open("faces")}/>}
        {tab==="image"?<ImageHeader x={x}/>:tab!=="local"&&tab!=="post"&&tab!=="crop"&&<Button className="icon small" icon={MagicWand} title="一键精修" disabled={!item||!!item.offline} onClick={()=>x.auto()}/>}
      </div>
      {(tab==="local"||tab==="color"||tab==="post")&&<HistogramHeader x={x}/>}
      {tab==="portrait"&&<PortraitHeader x={x}/>}
      {tab==="color"&&<ZoneBar x={x}/>}
      {lookView?<div className="look-nav row">
        <Segments options={[["AI 追色","AI 追色"],["色彩风格","色彩风格"]]} value={lookView} change={section=>panel("looks",section)}/>
        <button className="look-filters" aria-pressed={lookView==="滤镜"} onClick={()=>panel("looks","滤镜")}>滤镜</button>
      </div>:page&&tab!=="image"&&tab!=="crop"&&<NavTabs active={active} list={page} go={name=>go(alias[name]||name)}/>}
      <div className="panel-scroll scroll" ref={scroll} key={lookView||tab} onScroll={detect}>
        <fieldset key={[item?.id,x.resetVersion.all,x.resetVersion[tab==="looks"?"color":tab]].join("-")} disabled={(!item||!!item.offline)&&tab!=="history"}>
          {tab==="portrait"&&<Portrait x={{...x,links,setLinks}}/>}
          {tab==="color"&&<Color x={x} key={x.colorZone}/>}
          {tab==="post"&&<Color x={x} post/>}
          {tab==="looks"&&<Looks x={x} view={lookView}/>}
          {tab==="local"&&<Local x={x}/>}
          {tab==="clothes"&&<Clothing x={x} values={p} apply={edit}/>}
          {tab==="manual"&&<Manual x={x}/>}
          {tab==="pet"&&<Manual x={x} pet/>}
          {tab==="creative"&&<Creative x={x}/>}
          {tab==="image"&&<Background x={x}/>}
          {x.crop&&<CropTools x={x}/>}
          {tab==="history"&&<History x={x}/>}
        </fieldset>
      </div>
      {x.crop?<div className="panel-footer row crop-actions">
        <Button className="block full" title="取消裁剪 · Esc" onClick={()=>x.finishCrop(false)}>取消</Button>
        <Button className="primary full" title="确认裁剪 · Enter" disabled={!item||!!item.offline} onClick={()=>x.finishCrop(true)}>确认</Button>
      </div>:<div className="panel-footer row">
        <Button className="block full" disabled={!item||!!item.offline} onClick={()=>x.open("preset")}>保存新预设</Button>
        <Button className="block full" disabled={!item||!!item.offline||x.doc.items.length<2} title="同步参数 · Ctrl + Shift + S" onClick={()=>x.open("sync")}>同步到选中图片</Button>
        <Button className="block icon" title="同步设置" icon={GearSix} disabled={!item||!!item.offline} onClick={()=>x.open("sync")}/>
      </div>}
    </aside>
    <Rail x={x}/>
  </>
}
