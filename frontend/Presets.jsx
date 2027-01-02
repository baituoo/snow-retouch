import React,{useState,useRef,useEffect,useMemo} from "react"
import {X,Plus,CaretRight,CaretDown,Package,Trash,MagnifyingGlass,FloppyDisk,ArrowClockwise,Star,Question,GridFour,ArrowCounterClockwise,Eye,EyeSlash,SlidersHorizontal,FolderOpen,ArrowLineDown} from "@phosphor-icons/react"
import {Button,Range,Dialog,Busy} from "./shared"
import {Segments} from "./Controls"
import {readSaved,store,call} from "./bridge"
import {basisText,presetReference,resolveSaved,applicable,mixRecipe,sourceNames,withMeasuredPresets,defaultMix,channelNames,filmNames,presetTypes,tagNames,lookName,exclusiveGroups,studyEdition} from "./presetLogic"
import {GROUPS,TRANSFER,LABELS,groups as people,parentOf,LOOKS} from "./parameters"
import {maskRows,label as selectionLabel} from "./localMasks"
import {mergeFace} from "./faceSchema"
import {imageSummary} from "./imageSchema"

const sessions=new WeakMap()
const names=v=>[...new Set(v)]
const origin=r=>r.study?"雪糕原创配方":r.missing?"待读取":r.basis?basisText(r):r.cameraNo?"原版参数 · 相机色彩模拟":r.record?"原片记录":r.recordPortrait?"原片人像":sourceNames[r.kind]
const categoryList=(custom,local,presets)=>{
  if(!custom)return withMeasuredPresets(local.presets)
  const items=presets.map((r,i)=>({...resolveSaved(r,local),index:i,id:r.id||"custom/"+r.name+"/"+i,kind:r.kind||"custom"}))
  return {"我的预设":items}
}
const wheelNames={shadow:"阴影",mid:"中间调",high:"高光",all:"全局"}
function SettingsList({values,skip=[]}){
  const v=values||{}
  const images=imageSummary(v)
  const list=Object.entries(LABELS).filter(([k])=>k!=="skyTurn"&&!skip.includes(k)&&typeof v[k]==="number"&&(v[k]||parentOf[k]||k==="lookMix")&&(!parentOf[k]||v[parentOf[k]]))
  const complex=["hsl","paramCurve","curves","curveRanges","selective","grade","calibration","colorEditor"].some(k=>v[k])
  return <div className="recipe-readings">
    {!list.length&&!complex&&!images.length&&<span>无额外调整</span>}
    {images.map(label=><span key={label}>{label}</span>)}
    {v.colorEditor&&<span>色彩编辑器 · 色相 {v.colorEditor.h||0} / 饱和度 {v.colorEditor.s||0} / 明亮度 {v.colorEditor.l||0}</span>}
    {list.map(([k,label])=><span key={k}>{label} {["exposure","postExposure"].includes(k)?(v[k]/100).toFixed(2)+" EV":v[k]+(k==="lookMix"?"%":"")}</span>)}
    {v.hsl&&Object.entries(v.hsl).map(([i,triplet])=><span key={"hsl"+i}>{["红","橙","黄","绿","青","蓝","紫","洋红"][i]}色 HSL {triplet.join(" / ")}</span>)}
    {v.paramCurve&&<span>曲线 · 高光 / 亮调 / 暗调 / 阴影 {[0,1,2,3].map(i=>v.paramCurve[i]??0).join(" / ")}</span>}
    {v.curves&&Object.entries(v.curves).map(([k,pts])=><span key={"curve"+k}>{({lum:"亮度",rgb:"RGB",r:"红",g:"绿",b:"蓝"})[k]}曲线 · {pts.map(([a,b])=>a+"→"+b).join("、")}</span>)}
    {v.curveRanges&&<span>曲线分区 · {v.curveRanges.join(" / ")}</span>}
    {v.selective&&Object.entries(v.selective).filter(([key])=>key!=="absolute").map(([k,row])=><span key={"ink"+k}>可选颜色 · {["红","黄","绿","青","蓝","洋红","白","中性","黑"][k]} {["c","m","y","k"].map(a=>row[a]||0).join(" / ")}</span>)}
    {v.grade&&Object.entries(v.grade).map(([k,row])=><span key={"grade"+k}>分级 · {wheelNames[k]?wheelNames[k]+" "+[row.h||0,row.s||0,row.l||0].join(" / "):(k==="blend"?"混合 ":"平衡 ")+row}</span>)}
    {v.calibration&&Object.entries(v.calibration).map(([k,row])=><span key={"cal"+k}>校准 · {({r:"红",g:"绿",b:"蓝"})[k]}原色 {row.h||0} / {row.s||0}</span>)}
  </div>
}
function Description({recipe:r,scope,face,actual}){
  const groups=applicable(r,"all")
  const [choice,select]=useState("")
  const [mode,setMode]=useState("recipe")
  const [zone,selectZone]=useState("")
  const exclusive=exclusiveGroups(r)
  const who=choice||exclusive[0]||(scope==="单人"?actual.faceGroups?.[face]:scope)||"所有人"
  const raw=mode==="file",current=mode==="current"
  const source=current?actual:raw?r.adjustment:r.params
  const target=mergeFace(source,source.profiles?.[who],current&&scope==="单人"&&!choice?actual.faces?.[face]:null)
  const style=filmNames.get(target.style)||LOOKS[target.style]
  const masks=maskRows(source)
  const pages=[]
  if(!raw&&groups.includes(TRANSFER[0]))pages.push(["portrait","人像"])
  if(groups.includes(TRANSFER[1]))pages.push(["color","全图调色"])
  if(masks.length)pages.push(["zones","局部蒙版 "+masks.length])
  if(!raw&&groups.slice().some(k=>TRANSFER.slice(2).includes(k)))pages.push(["other","其他"])
  const [area,setArea]=useState(groups.includes(TRANSFER[1])?"color":"portrait")
  const page=pages.some(([id])=>id===area)?area:pages[0]?.[0]
  const mask=masks.find(m=>m.id===zone)||masks[0]
  const fields=page==="portrait"?GROUPS[TRANSFER[0]]:page==="color"?GROUPS[TRANSFER[1]]:
    TRANSFER.slice(2).filter(k=>groups.includes(k)).flatMap(k=>GROUPS[k])
  const values=page==="zones"?mask.values:Object.fromEntries(fields.filter(k=>Object.hasOwn(target,k)).map(k=>[k,target[k]]))
  const views=[["recipe","预设目标"],["current","本图当前"]]
  if(r.adjustment)views.push(["file","文件调节值"])
  return <div className="recipe-details">
    <div className="recipe-summary row">
      <b>{r.tag?tagNames[r.tag]+"预设":sourceNames[r.kind]}</b>
      {!!r.ai&&<b>{r.study?"自动测光":"AI"}</b>}
      <span className="fill"/>
      {r.basis?basisText(r):r.record||r.recordPortrait?"已匹配原片记录":origin(r)}
    </div>
    {r.basis&&!r.cameraNo?<span className="look-notice">{lookName(r.params)} · 程度 {r.lookAmount}%<br/>
      {r.basis==="matched"?"基础调色取自这张原片的 AI 缓存。":r.basis==="estimated"?"没有对应的原片缓存。根据亮度、白平衡和 "+r.samples+" 组样本估算基础调色。":r.basis==="aggregate"?"未匹配原片缓存，按当前照片的亮度、白平衡和离线汇总值估算基础调色。":r.basis==="sample"?"基础调色取自所选样本。":"基础调色采用本机样本的中值。"}
      {r.adjustment&&"预设目标已合并文件中的调节值。"}
    </span>:r.cameraNo?<span className="look-notice">相机风格 · {lookName(r.params)} · {r.lookAmount}%<br/>{r.study?"雪糕原创色彩曲线。":"色彩由雪糕按实测色卡模拟。"}{(r.params.awb||r.params.autoExposure)?"自动白平衡或曝光按当前照片估算，面板显示实际生效值。":""}</span>:r.look&&<span className="look-notice">未取得 AI 基础值，当前仅使用已知的偏移量。</span>}
    {r.fixedFallback&&<span className="look-notice">未找到对应 AI 风格，已沿用保存时的调色值。</span>}
    {r.tag===1&&<span>{exclusive.length?"此预设只对「"+exclusive.join("、")+"」分组生效。":"只更新人像精修。"}已有调色保留。</span>}
    {r.tag===2&&<span>只更新色彩，保留已有的人像精修。</span>}
    {r.inheritWB&&<span>已有 AI 基础风格时，沿用它的白平衡和人物、背景分区。</span>}
    {r.retain?.length>0&&<span>沿用当前照片的{r.retain.map(k=>LABELS[k]).join("、")}设置。</span>}
    {r.clearColor&&r.tag!==1&&<span>清空普通调色和滤镜，保留当前基础风格。选「仅人像」可保留全部调色。</span>}
    <Segments value={mode} change={v=>{setMode(v);if(v==="file")setArea("color")}} options={views}/>
    {raw&&<span className="look-notice">此处只列出预设文件中的全图和分区调节，未叠加 AI 基础值。相对调整以中性值为起点显示。</span>}
    {current&&<span>显示照片上的实际值，包含强度混合和保留的原有调整。</span>}
    {pages.length>1&&<nav>{pages.map(([id,name])=><button key={id} aria-pressed={page===id} onClick={()=>setArea(id)}>{name}</button>)}</nav>}
    {page==="portrait"&&<><label className="row">查看分组参数
      <select aria-label="查看分组参数" className="dark-select" value={who} onChange={e=>select(e.target.value)}>
        <option value="所有人">通用</option>{people.slice(0,5).map(name=><option key={name}>{name}</option>)}
      </select>
    </label><span>应用范围 · {scope}　按 Shift + A 指定人物分组。</span>
    {Object.values(actual.faceGroups||{}).some(Boolean)&&<span>当前分组 · {Object.entries(actual.faceGroups).filter(([,name])=>name).map(([id,name])=>"人物 "+(+id+1)+" "+name).join("、")}</span>}</>}
    {page==="zones"&&mask&&<><label className="row">查看局部参数
      <select aria-label="查看局部参数" className="dark-select" value={mask.id} onChange={e=>selectZone(e.target.value)}>
        {masks.map(m=><option key={m.id} value={m.id}>{m.name}{m.ai?" · AI":""}{m.values.active===false?" · 已暂停":""}</option>)}
      </select>
    </label><span>{mask.selection.components.map((c,i)=>(i?(c.subtract?" − ":" + "):"")+selectionLabel(c)).join("")}
      {mask.selection.invert?" · 反相":""} · 不透明度 {mask.selection.opacity}%</span></>}
    {page==="color"&&<>
      {!raw&&<span>滤镜 · {style||target.style==="cube"?(style||"自定义 LUT")+" · "+(target.strength??100)+"%":"无"}</span>}
      {!raw&&<div className="recipe-tone">{[["warmth","色温"],["tint","色调"],["exposure","曝光"],["contrast","对比度"],["highlights","高光"],["shadows","阴影"]].map(([key,label])=>
        <div key={key}>{label}<b>{target[key]>0?"+":""}{key==="exposure"?((target[key]||0)/100).toFixed(2)+" EV":target[key]||0}</b></div>)}</div>}
    </>}
    <SettingsList values={values} skip={page==="color"&&!raw?["warmth","tint","exposure","contrast","highlights","shadows","strength","aiAmount","cameraAmount"]:[]}/>
  </div>
}

function PresetGrid({x,groups,initial,initialId,scope,resolve,channel,choose,close,favorites,toggle}){
  const [category,pick]=useState(initial)
  const [images,setImages]=useState({})
  const [error,setError]=useState("")
  const [active,select]=useState(initialId)
  const [index,change]=useState(()=>Math.floor(Math.max(0,groups[initial].findIndex(r=>r.id===initialId))/12)*12)
  const [before,setBefore]=useState(false)
  const chosen=groups[category]?category:Object.keys(groups)[0]
  const rows=groups[chosen]||[]
  const start=index<rows.length?index:0
  const current=rows.find(r=>r.id===active)||rows[start]
  const key=x.item.id+"|"+channel+"|"+scope+"|"+x.face+"|"
  const galleryRef=useRef()
  function page(name){pick(name);change(0);select(null)}
  const shown=rows.slice(start,start+12)
  const visibleIds=shown.map(r=>r.id).join("|")
  useEffect(()=>{if(galleryRef.current)galleryRef.current.scrollTop=0},[chosen,start])
  useEffect(()=>{
    let cancelled=false
    setError("")
    async function next(){
      const ordered=names([current,...shown].filter(Boolean))
      for(const r of ordered){
        if(cancelled)return
        if(images[key+r.id])continue
        try{
          const s=resolve(r)
          const params=mixRecipe(s.base,s.recipe,s.mix,s.scope,s.face)
          const src=await call("proof",{path:x.item.path,modified:x.item.modified,params,compare:true})
          if(cancelled)return
          setImages(prev=>({...prev,[key+r.id]:src}))
        }catch(e){if(!cancelled)setError(e.message)}
      }
    }
    next()
    return ()=>{cancelled=true}
  },[chosen,start,key,visibleIds,current?.id])
  const pages=Math.ceil(rows.length/12)
  return <Dialog title="预设对比" className="preset-browser" close={close}>
    <div className="browser-main">
      <aside className="scroll">{Object.entries(groups).map(([name,items])=>!!items.length&&
        <button key={name} className={chosen===name?"chosen":""} onClick={()=>page(name)}>{name}<small>{items.length}</small></button>)}</aside>
      <div className="grid-side scroll" ref={galleryRef}>
        <div className="recipe-grid">{shown.map(r=>
          <div key={r.id} className={"recipe-tile "+(current===r?"chosen":"")}>
            <button className="grid-shot" onClick={()=>select(r.id)} onDoubleClick={()=>choose(r)}>
              {images[key+r.id]?<img src={images[key+r.id]} alt=""/>:<Busy/>}
              <div className="ellipsis">{r.name}</div></button>
            <Button title={favorites.includes(r.id)?"取消收藏":"收藏预设"} className="icon small" active={favorites.includes(r.id)} onClick={()=>toggle(r.id)}>
              <Star size={14} weight={favorites.includes(r.id)?"fill":"regular"}/></Button>
          </div>)}</div>
        {error&&<p className="failure">{error}</p>}
        {pages>1&&<div className="row">{Array.from({length:pages},(_,n)=>
          <Button key={n} active={start===n*12} onClick={()=>{change(n*12);select(rows[n*12].id)}}>{n+1}</Button>)}</div>}
      </div>
      {current&&<aside className="grid-selection scroll">
        <div className="grid-zoom" onPointerDown={e=>{e.currentTarget.setPointerCapture(e.pointerId);setBefore(true)}} onLostPointerCapture={()=>setBefore(false)}>
          <img src={before?(x.photo.after||x.item.thumb):images[key+current.id]||x.item.thumb} alt=""/>
          <span>{before?"应用前":"按住对比"}</span>
        </div>
        <h3>{current.name}</h3>
        <Description key={current.id} recipe={current} scope={scope} face={x.face} actual={x.item.params}/>
      </aside>}
    </div>
    <footer><span className="hint">单击预览，双击应用</span><div className="fill"/><Button onClick={close}>取消</Button>
      <Button className="primary" disabled={!current} onClick={()=>choose(current)}>应用预设</Button></footer>
  </Dialog>
}

function Mix({session,relevel,show,inspect,selectSample,busy}){
  const {recipe:r,mix}=session
  const fields=applicable(r,mix.channel)
  return <div className="mix">
    <div className="row"><strong className="ellipsis">{r.name}</strong><span className="fill"/>
      {fields.includes(TRANSFER[1])&&<button className="inspect-zones" title="查看分区调色" onClick={inspect}>{r.params.toneZones?"分区":"调色"}</button>}
      <Button title="查看预设参数" icon={SlidersHorizontal} className="icon small" onClick={show}/>
    </div>
    {!r.basis&&r.kind==="local"&&<div className="mix-basis row">
      <span>{origin(r)}</span><span className="fill"/>
      {fields.includes(TRANSFER[1])&&!r.params.style&&<span>无滤镜</span>}
    </div>}
    {r.basis&&fields.includes(TRANSFER[1])&&<div className="mix-basis row">
      <span>AI {String(r.lookNo).padStart(2,"0")} · {r.lookAmount}%</span><span className="fill"/>
      {r.kind!=="local"?<span>{basisText(r)}</span>:<select aria-label="AI 调色依据" disabled={busy} value={r.basis==="sample"?r.sampleIndex-1:r.forcedMedian?-2:-1}
        onChange={e=>selectSample(+e.target.value)}>
        <option value={-1}>{r.basis==="sample"||r.forcedMedian?"自动匹配":basisText(r)}</option>
        <option value={-2}>固定样本中值</option>
        {Array.from({length:r.samples},(_,i)=><option key={i} value={i}>样本 {String(i+1).padStart(2,"0")}</option>)}
      </select>}
    </div>}
    {fields.includes(TRANSFER[0])&&<Range label="人像" value={mix.portrait} start={100} format="percent" onChange={v=>relevel("portrait",v)}/>}
    {r.tag!==2&&fields.some(f=>f===TRANSFER[1]||f===TRANSFER[4]||f==="局部调色")&&<Range label="色彩" value={mix.color} start={100} format="percent" onChange={v=>relevel("color",v)}/>}
  </div>
}

export function Presets(x){
  const [custom,change]=useState(false)
  const [search,setSearch]=useState(false)
  const [q,setQ]=useState("")
  const [open,setOpen]=useState(()=>readSaved("snow.preset-sections-v3",["肤质肤色","胶片","旅拍","毕业/证件照"]))
  const [advanced,showAdvanced]=useState(false)
  const shelf=useRef()
  useEffect(()=>{store("snow.preset-sections-v3",open)},[open])
  const [filter,setFilter]=useState("")
  const [channel,mode]=useState("all")
  const [favorites,setFavorites]=useState(()=>readSaved("snow.favs",[]))
  const [starred,only]=useState(false)
  const [local,setLocal]=useState({})
  const request=useRef(0)
  const currentParams=useRef()
  currentParams.current=x.item?.params
  const currentFile=JSON.stringify([x.item?.path,x.item?.modified,!!x.item?.offline])
  const [loadedFor,setLoadedFor]=useState(null)
  const [popup,setPopup]=useState(null)
  const [busy,setBusy]=useState(false)
  const resolving=busy||currentFile!==loadedFor
  const session=sessions.get(x.item?.params)
  const showSession=session&&session.row===x.item?.id
  const reference=showSession?session:x.item?.applied
  const disabled=!x.item||x.item.offline
  const file=useRef()
  const scoped=(x.page==="gallery"||x.autoScope?"所有人":x.scope)
  const all=useMemo(()=>categoryList(custom,local,x.presets),[custom,local,x.presets])
  const groups=useMemo(()=>{
    const keyword=q.trim().toLowerCase()
    const result={}
    for(const [title,rows] of Object.entries(all)){
      const filtered=rows.filter(row=>(filter==="metered"?!!row.cameraNo:!filter||row.tag===Number(filter))&&(!starred||favorites.includes(row.id))&&applicable(row,channel).length&&
        (!keyword||(row.name+title+sourceNames[row.kind]).toLowerCase().includes(keyword)))
      if(filtered.length)result[title]=filtered
    }
    return result
  },[all,channel,starred,favorites,q,filter])
  const groupNames=Object.keys(groups)
  function switchTab(v){change(v);setFilter("");setQ("");only(false);setSearch(false)}
  async function localLoad(refresh=false,pick=false,sample=-1,apply=false){
    if(refresh&&busy)return
    const serial=++request.current
    setBusy(true)
    try{
      const source=pick?await call("folder",{label:"选择像素蛋糕安装目录或工作区目录"}):null
      if(pick&&!source)return
      const result=await call("localPresets",{refresh:refresh&&!studyEdition,source,sample:sample===-1?null:sample,
        path:disabled?null:x.item.path,modified:x.item?.modified})
      if(serial!==request.current)return
      const found=result.presets.length||result.styles?.length
      if(!apply&&(!refresh||found))setLocal(result)
      if(apply&&session&&currentParams.current===x.item?.params){
        const replacement=Object.values(categoryList(false,result,[])).flat().find(row=>row.id===session.recipe.id)
        if(replacement)commit({...session,recipe:{...replacement,forcedMedian:sample===-2,
          sourceGroups:{...session.recipe.sourceGroups,...replacement.sourceGroups}}})
      }
      if(refresh&&found){
        switchTab(false);mode("all")
        x.notify(studyEdition?"已刷新 "+result.presets.length+" 套雪糕原创预设":"已载入 "+result.presets.length+" 套预设，其中 "+result.readCount+" 套来自本机目录")
      }else if(refresh)x.notify("未找到新的可读调节参数")
    }catch(e){
      if(serial===request.current){
        if(!refresh&&!apply)setLocal({})
        x.notify(e.message)
      }
    }finally{
      if(serial===request.current){setLoadedFor(currentFile);setBusy(false)}
    }
  }
  useEffect(()=>{
    localLoad()
    return ()=>{request.current++}
  },[x.item?.path,x.item?.modified,disabled])
  useEffect(()=>{
    if(!popup)return
    function key(e){if(e.key==="Escape"){e.preventDefault();e.stopPropagation();setPopup(null)}}
    window.addEventListener("keydown",key,true)
    return ()=>window.removeEventListener("keydown",key,true)
  },[popup])
  function toggle(id){
    const next=favorites.includes(id)?favorites.filter(k=>k!==id):[...favorites,id]
    if(store("snow.favs",next))setFavorites(next)
  }
  function commit(s,token){
    const params=mixRecipe(s.base,s.recipe,s.mix,s.scope,s.face)
    if(!token&&params.faceGroups!==s.base.faceGroups)
      x.notify("已按人物分组应用预设，按 Shift + A 可修改")
    sessions.set(params,s)
    x.edit(()=>params,token,(token?"调整预设 · ":"应用预设 · ")+s.recipe.name,presetReference(s))
    x.showMask(null)
    if(x.tab==="color"&&x.colorZone?.startsWith("layer:")&&!params.toneLayers?.[Number(x.colorZone.slice(6))])x.panel("color")
  }
  function resolve(recipe){
    const same=showSession&&session.scope===scoped&&session.face===x.face&&session.mix.channel===channel
    const compatible=same&&session.recipe.id===recipe.id
    const base=compatible?session.base:x.item.params
    const mix=compatible&&recipe.id===session.recipe.id?session.mix:{...defaultMix,channel}
    const targets={...x.hints,...recipe.sourceGroups}
    return {row:x.item.id,recipe:{...recipe,sourceGroups:targets},base,mix,scope:scoped,face:x.face}
  }
  function choose(recipe){
    if(disabled||resolving&&(!custom||recipe.adaptive))return
    if(recipe.fixedFallback)x.notify("未找到对应 AI 风格，已沿用保存时的调色值")
    if(recipe.missing){x.notify("此预设缺少本机参数，请在原版使用后点击刷新");return}
    const exclusive=exclusiveGroups(recipe)
    if(exclusive.length){
      const assignments={...x.hints,...recipe.sourceGroups,...x.item.params.faceGroups}
      const group=scoped==="单人"?assignments[x.face]:scoped
      const hint="仅对「"+exclusive.join("、")+"」分组生效，按 Shift + A 指定人物"
      if(scoped!=="所有人"&&!exclusive.includes(group)){x.notify(hint);return}
      if(!Object.values(assignments).some(name=>exclusive.includes(name)))x.notify(hint)
    }
    setPopup(null)
    commit(resolve(recipe))
  }
  function relevel(key,value){
    commit({...session,mix:{...session.mix,[key]:value}},"mix"+session.recipe.id+key)
  }
  async function loadFile(e){
    const list=[...e.target.files];e.target.value=""
    if(!list.length)return
    setBusy(true)
    try{
      const count=await x.importPresets(list)
      if(count){switchTab(true);mode("all")}
    }finally{setBusy(false)}
  }
  const more=()=>setPopup("info")
  const close=()=>setPopup(null)
  const selectedId=reference?.recipe?.id??null
  const readyGroups=Object.fromEntries(Object.entries(groups).map(([title,rows])=>[title,rows.filter(r=>!r.missing)]).filter(([,r])=>r.length))
  const readyNames=Object.keys(readyGroups)
  const activeGroup=readyNames.find(n=>readyGroups[n].some(r=>r.id===selectedId))||readyNames.find(n=>open.includes(n))||readyNames[0]
  function changeFilter(type){
    setFilter(type)
    document.activeElement?.blur()
    if(type)setOpen(Object.keys(all))
    if(shelf.current)shelf.current.scrollTop=0
  }
  const item=r=>{
    const chosen=selectedId===r.id
    return <React.Fragment key={r.id}>
      <div className={"preset-line row "+(chosen?"chosen":"")+(r.missing&&!resolving?" unavailable":"")}>
        {custom?<div className="saved-item row">
          <button disabled={!!disabled||!!(resolving&&r.adaptive)} onClick={()=>choose(r)} onDoubleClick={()=>setPopup("details")} className="row" title={r.name}>
            {r.preview?<img src={r.preview} alt=""/>:<FloppyDisk size={15}/>}<span className="ellipsis">{r.name}</span>
            {r.adaptive&&<small className="ai-tag">{resolving?"读取中":r.fixedFallback?"固定":"随图"}</small>}</button>
          <Button title="删除预设" icon={Trash} className="icon small" onClick={()=>x.deletePreset(r.index)}/>
        </div>:
        <button className="preset-item row" title={r.name+" · "+tagNames[r.tag]+" · "+(resolving?"读取中":origin(r))}
          aria-label={r.name} aria-pressed={!!chosen} aria-disabled={r.missing||disabled||resolving} disabled={!!disabled||resolving}
          onClick={()=>choose(r)} onDoubleClick={()=>{if(!r.missing)setPopup("details")}}>
          <span className="ellipsis">{r.name}</span>{r.recent&&<small className="new-mark">New</small>}
          <span className="type-marks">
            {r.missing&&!resolving?<small className="waiting-mark">待读取</small>:<>
            {!!r.ai&&<small className="ai-tag">{r.study?"测光":"AI"}</small>}
            <small className={"preset-tag t"+r.tag}>{tagNames[r.tag]}</small></>}
          </span>
        </button>}
      </div>
      {showSession&&!custom&&chosen&&r.tag===2&&<div className="standalone-amount"><Range label="程度" value={session.mix.color} max={200} start={100} onChange={v=>relevel("color",v)}/></div>}
    </React.Fragment>
  }
  return <div className={"presets "+(x.floating?"floating":"")}>
    <div className="preset-head row">预设
      <Button icon={Question} title="预设说明与导入" className="icon small" onClick={more}/>
      <span className="fill"/>
      <Button title="预设参数与应用范围" icon={SlidersHorizontal} className="icon small" active={advanced||channel!=="all"||starred} onClick={()=>showAdvanced(!advanced)}/>
      <Button title="搜索预设" icon={MagnifyingGlass} className="icon small" active={search} onClick={()=>{setSearch(!search);setQ("");setFilter("")}}/>
      <Button title="保存当前为预设" icon={Plus} className="icon small" disabled={!!disabled} onClick={()=>x.open("preset")}/>
      {x.floating&&<Button title="关闭预设" icon={X} className="icon small" onClick={()=>x.setPrefs("shelf",false)}/>}
    </div>
    <Segments value={custom} change={switchTab} options={[[false,"推荐"],[true,"我的"]]}/>
    <div className="preset-filter row">
      {search?<input autoFocus className="wide-input" placeholder="搜索预设" value={q} onChange={e=>setQ(e.target.value)}/>:!custom?
      <select className="dark-select" aria-label="预设分类" value={filter} onChange={e=>changeFilter(e.target.value)}>
        {presetTypes.map(([value,name])=><option key={value} value={value}>{name}</option>)}</select>:
      <Button icon={FolderOpen} className="block full" onClick={()=>file.current.click()} disabled={busy}>导入预设</Button>}
      <Button className={"icon block "+(busy?"refreshing":"")} title={custom?"重置预设筛选":"刷新预设"} disabled={busy} icon={ArrowClockwise}
        onClick={()=>{mode("all");only(false);setFilter("");setQ("");setSearch(false);if(!custom)localLoad(true)}}/>
    </div>
    <input type="file" hidden accept=".json,.xmp,.cube,.snowpreset" multiple ref={file} onChange={loadFile}/>
    {(advanced||channel!=="all"||starred)&&<div className="channel-filter row">{channelNames.map(([id,name])=><button key={id} className={channel===id?"chosen":""} onClick={()=>{mode(id);setFilter("")}}>{name}</button>)}</div>}
    {advanced&&<div className="preset-extras row">
      <Button className="small-settings" icon={GridFour} title="预设对比" disabled={!!disabled||resolving||!activeGroup} onClick={()=>setPopup("grid")}>预设对比</Button>
      <span className="fill"/>
      {showSession&&<Button className="icon small" title={favorites.includes(selectedId)?"取消收藏":"收藏预设"} icon={Star} active={favorites.includes(selectedId)} onClick={()=>toggle(selectedId)}/>}
      <Button className="small-settings" title="只看收藏" active={starred} onClick={()=>only(!starred)}>只看收藏</Button>
    </div>}
    {advanced&&showSession&&<Mix session={session} relevel={relevel} show={()=>setPopup("details")} inspect={()=>x.panel("color","白平衡")}
      busy={busy} selectSample={n=>localLoad(false,false,n,true)}/>}
    {advanced&&!showSession&&reference&&<button className="preset-reference" title="查看预设参数" onClick={()=>setPopup("details")}>
      <span className="row"><strong className="ellipsis">{reference.recipe.name}</strong><span className="fill"/><SlidersHorizontal size={14}/></span>
      <small>上次应用{reference.changed?" · 已调整":""}{reference.recipe.basis?" · "+basisText(reference.recipe):""}</small>
    </button>}
    <div className="preset-list scroll" ref={shelf}>
      {!custom&&!filter&&!q&&!starred&&<button className="preset-item" disabled={!!disabled} onClick={()=>x.reset()}>无效果</button>}
      {Object.entries(groups).map(([title,rows])=>{
        const expanded=custom||q||starred||open.includes(title)
        return <React.Fragment key={title}>
          {!custom&&<button className="preset-group row" aria-expanded={!!expanded} onClick={()=>setOpen(open.includes(title)?open.filter(s=>s!==title):[...open,title])}>
            {expanded?<CaretDown size={12} weight="fill"/>:<CaretRight size={12} weight="fill"/>}<span className="ellipsis">{title}</span>
          </button>}
          {expanded&&rows.map(item)}
        </React.Fragment>
      })}
      {!groupNames.length&&<div className="empty-state"><Package size={32}/><small>{custom&&!x.presets.length?"尚未保存预设":filter==="3"?"暂无预设":"没有匹配的预设"}</small></div>}
    </div>
    {popup==="grid"&&activeGroup&&<PresetGrid {...{x,choose,resolve,channel,favorites,toggle,close}} groups={readyGroups} scope={scoped} initial={activeGroup} initialId={selectedId}/>}
    {popup==="details"&&reference&&<Dialog title={reference.recipe.name} close={close} className="preset-detail-dialog">
      <div className="dialog-body"><Description recipe={reference.recipe} scope={reference.scope} face={reference.face} actual={x.item.params}/></div>
      <footer>{reference.recipe.params.toneZones&&<Button onClick={()=>{close();x.panel("color","白平衡")}}>查看分区调色</Button>}<Button onClick={close}>关闭</Button></footer></Dialog>}
    {popup==="info"&&<Dialog title="预设说明与导入" close={close}>
      <div className="dialog-body">
        <p>单击应用，双击查看参数。预设标题旁的调节按钮可以选择应用范围、调节程度、对比或收藏。Ctrl + Z 可撤销。</p>
        {studyEdition?<p>本版提供雪糕原创配方。人像预设保留现有调色，色彩预设保留人像调整，组合预设可分别控制两者的强度。胶片组会根据当前照片测光。滤镜在「AI 色彩」中单独选择。</p>:<p>人像、色彩和组合按原版分类。AI 标记表示原版目录的附加标记。滤镜在「AI 色彩」面板，只在预设明确选择时应用。</p>}
        <p>分区调色可在「色彩调节」中切换人物、背景及其他蒙版。按 Shift + A 可指定人物分组。</p>
        {!studyEdition&&<><p>原片记录和参数文件来自本机。「随图估算」参考本机样本，「离线估算」参考随包汇总值。也可在 AI 调色依据中固定样本中值。相机风格、分割和修图由雪糕模拟。待读取项目不会应用任何效果。</p>
        <p>原版使用过新预设后，刷新可以重新读取本机参数。保存与同步默认固定数值，带有完整 AI 调色信息时可勾选按目标照片重算。</p>
        <Button className="outline full" icon={ArrowClockwise} disabled={busy} onClick={()=>{close();localLoad(true)}}>{busy?"读取中":"从本机像素蛋糕读取调节参数"}</Button>
        <Button className="outline full" icon={FolderOpen} disabled={busy} onClick={()=>{close();localLoad(true,true)}}>选择像素蛋糕目录读取</Button></>}
        <Button className="outline full" icon={FolderOpen} disabled={busy} onClick={()=>{close();file.current.click()}}>导入本地预设文件</Button>
        {!!x.presets.length&&<Button className="outline full" icon={ArrowLineDown} onClick={()=>{close();x.exportPresets()}}>备份我的预设</Button>}
      </div><footer><Button className="primary" onClick={close}>知道了</Button></footer>
    </Dialog>}
  </div>
}
