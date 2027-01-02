import React,{useState,useEffect,useRef,useCallback} from "react"
import {createRoot} from "react-dom/client"
import {FolderPlus,ArrowUUpLeft,ArrowUUpRight,House,SlidersHorizontal,Images,MagicWand,Keyboard,
  MagnifyingGlass,Sparkle,CheckCircle,CopySimple,DownloadSimple,ArrowsOut,ArrowsIn,FileArrowDown,
  WarningCircle,Camera,ArrowClockwise,Plus,Stack,Trash,PencilSimple,ClockCounterClockwise,Cube,Link} from "@phosphor-icons/react"
import {desktop,call,readSaved,store} from "./bridge"
import {Button,Busy} from "./shared"
import {LABELS,TRANSFER,syncParams,withFace,groups,upgradePortrait} from "./parameters"
import {useLibrary,uid,lastPart} from "./library"
import {editedRow,resetEffects,resetActions} from "./effects"
import {Home,WindowControls,features} from "./Home"
import {Gallery,Filmstrip} from "./Gallery"
import {useSelection,rankSimilar} from "./selection"
import {Stage,useProof} from "./Stage"
import {useCrop} from "./useCrop"
import {Panel,Presets,rail} from "./Panels"
import {useLocalMasks} from "./useLocalMasks"
import {Modals} from "./Modals"
import {useShortcuts} from "./shortcuts"
import {importBook,exportBook} from "./presetFiles"
import {templateFromCurrent} from "./presetLogic"
import {portraitTarget,portraitSuggestions,scopedFacePatch,matchTransferredGroups} from "./portraitScope"
import {pasteEffects,transferParams} from "./transferLogic"
import "./style.css"
import "./home.css"
import "./gallery.css"
import "./studio.css"
import "./presets.css"
import "./views.css"
import "./portrait.css"
import "./snap.css"
import "./local.css"
import "./imagePanel.css"
import "./crop.css"

function useNarrow(width){
  const [query]=useState(()=>matchMedia("(max-width: "+width+"px)"))
  const [matches,update]=useState(query.matches)
  useEffect(()=>{
    const onChange=()=>update(query.matches)
    query.addEventListener("change",onChange)
    onChange()
    return ()=>query.removeEventListener("change",onChange)
  },[query])
  return matches
}

function App(){
  const [toast,setToast]=useState("")
  const timer=useRef()
  const notify=useCallback(message=>{
    setToast(message)
    clearTimeout(timer.current)
    timer.current=setTimeout(()=>setToast(""),3200)
  },[])
  const lib=useLibrary(notify)
  const sel=useSelection(lib)
  const {doc,config}=lib
  const {item}=sel
  const [page,route]=useState("home")
  const [homeTab,setTab]=useState("home")
  const [mode,setMode]=useState("grid")
  const [tab,changeTab]=useState("portrait")
  const [colorZone,setColorZone]=useState("all")
  useEffect(()=>{
    if(colorZone.startsWith("layer:")&&!item?.params?.toneLayers?.[+colorZone.slice(6)]){
      setColorZone("all")
      setMask(null)
    }
  },[colorZone,item?.params?.toneLayers])
  const [jump,setJump]=useState(null)
  const [dialog,open]=useState(null)
  const [drag,setDrag]=useState(false)
  const [menu,setMenu]=useState(null)
  const [presets,setPresets]=useState(()=>readSaved("snow.presets",[]).map(r=>({...r,params:upgradePortrait(r.params)})))
  const [savedShelf,setShelf]=useState(()=>readSaved("snow.shelf",true))
  const [overlayShelf,showShelf]=useState(false)
  const [drawer,setDrawer]=useState(false)
  const narrow=useNarrow(930),compact=useNarrow(719),overlaid=useNarrow(609)
  const cropping=page==="refine"&&tab==="crop"
  const shelf=!cropping&&(narrow||tab==="local"?overlayShelf:savedShelf)
  useEffect(()=>{showShelf(false);setDrawer(false)},[narrow,compact,page])
  const [showLabels,setLabels]=useState(()=>readSaved("snow.labels",false))
  const [railLabels,setRailLabels]=useState(()=>readSaved("snow.rail-labels",true))
  const [watch,setWatch]=useState(null)
  const [quality,setQuality]=useState(null)
  const [proofs,setProofs]=useState({})
  const [full,setFull]=useState(false)
  const [focus,setFocus]=useState(false)
  const [held,setHeld]=useState(false)
  const [original,setOriginal]=useState(false)
  const [view,setView]=useState("single")
  const [viewReference,setViewReference]=useState(null)
  const [mask,setMask]=useState(null)
  const [face,setFace]=useState(-1)
  const [scope,setScope]=useState("所有人")
  const [autoScope,setAutoScope]=useState(true)
  const [high,setHigh]=useState(false)
  const [tool,setTool]=useState("pan")
  const [brush,setBrush]=useState(32)
  const [strength,setStrength]=useState(65)
  const [zoomKey,setZoomKey]=useState({type:"fit"})
  const [resetVersion,setResetVersion]=useState({all:0})
  const [guides,setGuides]=useState([])
  const [clone,setClone]=useState(null)
  const [source,setSource]=useState(null)
  const [autoImport,setAutoImport]=useState(()=>readSaved("snow.import-auto",false))
  const [recursive,setRecursive]=useState(()=>readSaved("snow.recursive",false))
  const [pendingFeature,setPendingFeature]=useState(null)
  const [activeLayer,setActiveLayer]=useState(0)
  const [moveLayer,setMoveLayer]=useState(true)
  const layerClipboard=useRef(null)
  const cancelRank=useRef(false)
  const prevModule=useRef("portrait")
  const beforeCrop=useRef("portrait")
  const currentMenu=useRef()
  const stageRef=useRef(null)
  const shapePreview=useRef(null)
  const argsLoaded=useRef(false)
  const crop=useCrop(item,cropping,edit)
  // Render the whole retouched photo once. Draft frame changes are local
  // and never replace the image under the pointer.
  const sourceRow=page==="home"||item?.offline?null:crop?{...item,params:crop.base}:item
  const live=page==="creative"&&tab==="creative"&&view==="single"&&!mask
  const photo=useProof(sourceRow,mask,face,high,groups.slice(0,5).includes(scope)?scope:null,page!=="gallery"||mode==="single",live,shapePreview)
  const hints=portraitSuggestions(photo.analysis?.faces,item?.params.faceGroups)
  useEffect(()=>{
    if(!photo.analysis||page!=="refine")return
    if(!autoScope){
      // Undoing a reassignment may remove the manually selected group.
      if(!groups.slice(0,5).includes(scope)||Object.values(hints).includes(scope))return
      setAutoScope(true)
    }
    const [name,index]=portraitTarget(photo.analysis.faces,item?.params.faceGroups)
    setScope(name);setFace(index)
  },[autoScope,scope,photo.analysis,item?.params.faceGroups,page,tab,resetVersion.all,item?.id])
  const device=photo.device||config?.device
  const run=useCallback(async fn=>{try{return await fn()}catch(e){notify(e.message||String(e))}},[notify])
  const close=()=>open(null)
  const projectName=p=>open({project:p||null})
  const zoom=type=>setZoomKey({type})
  const resetView=()=>{
    setTool("pan");setMask(null);setHeld(false);setOriginal(false);setClone(null);setGuides([])
    setFace(-1);setScope("所有人");setAutoScope(true);setColorZone("all");setActiveLayer(0);setMenu(null);setMoveLayer(true)
  }
  function navigate(next){
    if(crop&&next!==page){crop.commit();changeTab(beforeCrop.current)}
    resetView();setFocus(false)
    if(next==="home"){
      if(lib.busy.current||quality)return notify("请先完成或停止当前任务")
      setWatch(null);setProofs({});setHigh(false);setFull(false);setViewReference(null)
      run(async()=>{await lib.flush();await lib.refresh();route("home")})
      return
    }
    if(next==="creative")changeTab("creative")
    else if(next==="refine"&&tab==="creative")changeTab("portrait")
    route(next)
  }
  function enter(next,target="refine") {
    sel.clear();setProofs({});setViewReference(null);setView("single");setMode("grid");setFull(false)
    setWatch(null);setJump(null);changeTab("portrait");setSource(null);setPendingFeature(null);prevModule.current="portrait"
    navigate(next.items.length?target:"gallery")
  }
  async function openProject(id,feature=null) {
    return run(async()=>{
      if(lib.busy.current)return
      const next=await lib.load(id)
      enter(next)
      if(feature)setPendingFeature(feature)
      else if(next.items.some(r=>r.id===next.active&&r.offline))open({offline:next.items.find(r=>r.id===next.active)})
    })
  }
  async function importPaths(paths,fresh=page==="home",feature=null,quiet=false) {
    return run(async()=>{
      if(dialog&&!feature&&!quiet)return
      if(!paths?.length||!config)return
      return lib.importFiles(paths,{fresh,recursive,auto:autoImport,quiet,first:next=>{
        if(fresh)enter(next)
        else sel.clear()
        if(feature)setPendingFeature(feature)
      }})
    })
  }
  async function pick(kind="pick",fresh=page==="home",feature=null){
    return run(async()=>{
      if(lib.busy.current)return
      const files=kind==="folder"?[await call("folder",{label:"选择照片文件夹"})].filter(Boolean):await call("pick")
      if(files.length){close();await importPaths(files,fresh,feature)}
    })
  }
  function edit(value,group,label,reference) {
    if(!item||item.offline)return
    const key=group||Object.keys(value)[0]
    lib.edit(value,group,label||LABELS[key]||LABELS[Object.keys(value)[0]]||"调整参数",reference)
    setOriginal(false)
  }
  function faceEdit(changes,key,label,common={}){
    edit({...scopedFacePatch(item?.params||{},face,scope,changes,hints),...common},key?scope+"-"+face+"-"+key:null,label||LABELS[key]||"人像美化")
  }
  function setFaceScope(name,index=-1) {
    setAutoScope(false);setScope(name);setFace(index);setMask(null)
  }
  function chooseScope(name){
    const people=photo.analysis?.faces||[]
    if(name!=="所有人"&&!people.length){notify("当前未识别到人脸");return}
    if(name==="单人")return setFaceScope(name,Math.max(0,Math.min(face,people.length-1)))
    if(name!=="所有人"&&!people.some((_,i)=>hints[i]===name)){
      if(people.length===1)edit({faceGroups:{0:name}},null,"人物分组")
      else {open({assign:name});return}
    }
    setFaceScope(name)
  }
  function finishCrop(apply){
    if(apply)crop?.commit()
    changeTab(beforeCrop.current);setJump(null);setTool("pan")
    setOriginal(false);setHeld(false);setFocus(false)
    if(compact)setDrawer(false)
  }
  function panel(name,section,zone="all"){
    if(name==="link"){open("link");return}
    if(name==="crop"&&!cropping){
      if(!item||item.offline)return notify("请先选择可用的照片")
      beforeCrop.current=["creative","crop","manual"].includes(tab)?"portrait":tab
      setHeld(false);showShelf(false)
    }
    if(crop&&name!=="crop")crop.commit()
    if(compact){setDrawer(true);showShelf(false)}
    if(name==="local"||tab==="local")showShelf(false)
    if(name!=="manual"&&name!=="history"&&name!=="crop")prevModule.current=name
    if(page!=="refine"&&name!=="creative")route("refine")
    if(name==="creative")route("creative")
    setTool("pan");setMask(null);setOriginal(false)
    if(name==="color")setColorZone(zone)
    changeTab(name);setJump(section?{section}:null)
  }
  function chooseTool(name) {
    if(name==="pan"){setTool(name);if(tab==="manual")changeTab(prevModule.current);return}
    if(crop)crop.commit()
    if(page==="gallery")route("refine")
    if(name==="pickWhite"){setColorZone("all");changeTab("color");setJump({section:"白平衡"})}
    setView("single");setOriginal(false);setMask(null)
    if(!["pickWhite","colorPick","hslPick","paint","erase","linear","radial","pointColor","petEye","petHair","petGlint","free","quick","smart"].includes(name)){
      if(tab!=="manual"&&!crop)prevModule.current=tab
      changeTab("manual")
    }
    if(name==="liquify")setBrush(110)
    if(name==="clone"||name==="patch")setClone(null)
    setTool(name)
  }
  function auto(row=item){
    if(!row||row.offline)return
    lib.edit(p=>syncParams(config.defaults,p,["人像精修","光影与色彩"]),null,"一键精修",null)
    setAutoScope(true);setMask(null);setOriginal(false);notify("已应用自然精修")
  }
  function reset(kind="all"){
    if(!item||item.offline)return
    const name=resetActions.find(([id])=>id===kind)?.[1]
    if(!name)return
    const next=resetEffects(item.params,kind)
    if(kind==="all"||kind==="color")setColorZone("all")
    setResetVersion(v=>({...v,[kind]:(v[kind]||0)+1}))
    if(kind==="all"){resetView()}
    else{setOriginal(false);setMask(null);setHeld(false)}
    if(next===item.params)return notify("当前照片没有可重置的"+name.slice(2))
    const resetGroup=kind==="portrait"?TRANSFER[0]:kind==="color"?TRANSFER[1]:TRANSFER[4]
    const clearSource=kind==="all"||item.applied?.fields?.every(field=>field===resetGroup)
    lib.edit(()=>next,null,name,clearSource?null:undefined)
    notify("已"+name+"，可撤销")
  }
  function activate(f,row=item){
    const [,name,,,section]=f
    close()
    if(name==="gallery"){navigate("gallery");return}
    if(!row){setPendingFeature(f);return}
    if(row.offline){open({offline:row});return}
    if(name==="creative"){navigate("creative");return}
    route("refine")
    if(name==="image"&&section?.startsWith("task-")){
      panel("image")
      open({imageTask:section.slice(5)})
      return
    }
    if(["pointer","heal","liquify"].includes(name)){chooseTool(name);return}
    panel(name,section)
    if(section==="fill"||section==="smooth")lib.edit({[section]:section==="fill"?46:52},null,f[0])
    if(section==="auto")auto(row)
  }
  function runFeature(f){
    if(page==="home")open({feature:f})
    else activate(f)
  }
  function chooseView(next){
    if(!item)return
    if(next==="reference"&&!viewReference&&photo.ready&&photo.after&&!photo.live&&!mask&&!photo.shown&&!photo.updating){
      setViewReference({src:photo.after,name:item.name})
    }
    setMask(null);chooseTool("pan");setOriginal(false);setHeld(false);setView(next)
  }
  function toggleCompare(){chooseView(view==="split"?"single":"split")}
  function lensCorrection(){
    if(!item||item.offline)return
    panel("color","镜头调整")
    const lens=item.params.lens||0
    edit({lens:lens?0:item.params.lastLens||14,lastLens:lens||item.params.lastLens},null,lens?"关闭镜头矫正":"启用镜头矫正")
  }
  function showMask(value) {setMask(value);setOriginal(false);if(value)setView("single")}
  function copy(){
    if(!item)return
    setSource({name:item.name,params:item.params});notify("已复制「"+item.name+"」的效果")
  }
  function paste(){
    if(!source)return notify("请先复制效果")
    if(!sel.targets.length)return
    lib.amend(sel.targets,r=>editedRow(r,matchTransferredGroups(pasteEffects(source.params,r.params)),null),"粘贴效果")
    notify("已应用到 "+sel.targets.length+" 张照片")
  }
  function sync(targets,fields,rebased,estimated=0,plan) {
    if(rebased||plan?.local){
      const live=lib.state.current
      const rows=new Map(live.items.map(r=>[r.id,r]))
      if(live.active!==item.id||[item,...targets].some(r=>{
        const now=rows.get(r.id)
        return !now||now.params!==r.params||now.path!==r.path||now.modified!==r.modified
      })){
        close();notify("照片或参数已变化，请重新同步");return
      }
    }
    const title=plan?.local&&fields.length===1?(plan.mode==="append"?"叠加":"替换")+"局部蒙版":"同步效果"
    lib.amend(targets.map(t=>t.id),r=>{
      const transferred=transferParams(rebased?.get(r.id)??item.params,r.params,fields,plan)
      return editedRow(r,fields.includes(TRANSFER[0])?matchTransferredGroups(transferred):transferred,null)
    },title)
    close();notify("已同步到 "+targets.length+" 张照片"+(rebased?" · 原片缓存 "+(targets.length-estimated)+" 张，估算 "+estimated+" 张":""))
  }
  function travel(direction,global=false,until=null) {
    if(crop)return crop.travel(direction)
    lib.travel(direction,global,until)
    setMask(null);setOriginal(false);setTool("pan")
  }
  function remove(){
    if(!sel.targets.length)return
    open({title:"从项目移除",text:"移除 "+sel.targets.length+" 张照片及其调整记录？磁盘原文件仍会保留。",label:"移除",ok:()=>lib.remove(sel.targets)})
  }
  function context(e,row) {
    e.preventDefault()
    if(!sel.selected.has(row.id))sel.choose(row)
    else if(sel.item?.id!==row.id)lib.select(sel.chosen,row.id)
    setMenu({x:Math.min(innerWidth-190,e.clientX),y:Math.min(innerHeight-320,e.clientY)})
  }
  function persistPresets(next){
    if(!store("snow.presets",next)){notify("本地预设存储已满");return false}
    setPresets(next);return true
  }
  function savePreset(name,fields=TRANSFER,asFace=false,adaptive=false,plan){
    if(!item)return
    const source=asFace&&item.params.matchFaceGroups?{...item.params,faceGroups:{...hints,...item.params.faceGroups}}:item.params
    const p={name,id:uid(),fields,...(adaptive?{adaptive:true}:{}),params:templateFromCurrent(source,fields,asFace,scope,face,plan),preview:proofs[item.id]?.src||item.thumb}
    if(persistPresets([p,...presets])){close();notify("已保存「"+name+"」")}
  }
  function deletePreset(i){
    open({title:"删除预设",text:"删除「"+presets[i].name+"」？",label:"删除",ok:()=>persistPresets(presets.filter((_,n)=>n!==i))})
  }
  function reference(local=false){
    run(async()=>{
      const [path]=await call("pickReference")
      if(!path)return
      const ref=await call("reference",{path})
      const patch={reference:ref.data,referenceName:ref.name,referenceThumb:ref.thumb,match:65}
      if(lib.state.current.active!==item.id)return
      if(local)ctx.local.update(patch,null,"局部追色")
      else edit(patch,null,"参考图追色")
    })
  }
  function chooseAsset(apply) {
    run(async()=>{
      const [path]=await call("pickReference")
      if(!path)return
      const asset=await call("thumb",{path})
      if(lib.state.current.active===item?.id)apply(asset)
    })
  }
  async function rank(){
    if(quality)return
    cancelRank.current=false
    const rows=doc.items.filter(v=>!v.offline)
    const results=[]
    let failed=0
    try{
      for(const row of rows){
        if(cancelRank.current)break
        setQuality({i:results.length+failed,total:rows.length})
        try{results.push({id:row.id,quality:await call("inspectPhoto",{path:row.path})})}
        catch{failed++}
      }
      const qualityMap=rankSimilar(results)
      lib.amend([...qualityMap.keys()],r=>({...r,quality:qualityMap.get(r.id)}))
      notify((cancelRank.current?"已停止，":"")+"已分析 "+results.length+" 张照片"+(failed?"，失败 "+failed+" 张":""))
    }finally{setQuality(null)}
  }
  function loadProofs(rows){
    let stop=false
    ;(async()=>{
      for(const row of rows){
        if(stop)return
        if(!row.edited||row.offline||proofs[row.id]?.params===row.params)continue
        try {
          const src=await call("proof",{path:row.path,modified:row.modified,params:row.params})
          if(!stop)setProofs(prev=>({...prev,[row.id]:{src,params:row.params}}))
        }catch(e){if(!stop)notify(e.message)}
      }
    })()
    return ()=>{stop=true}
  }
  function exportDialog(){
    if(!item)return notify("请先选择照片")
    if(crop)finishCrop(true)
    if(item.offline&&sel.targets.length===1)return open({offline:item})
    open("export")
  }
  async function closeApp(){
    if(dialog==="export")return
    if(lib.busy.current||quality)return notify("请先停止导入或挑图")
    if(crop?.dirty)finishCrop(true)
    open("exit")
  }
  function setPrefs(key,value){
    if((narrow||tab==="local")&&key==="shelf"){
      showShelf(value)
      if(value)setDrawer(false)
      return
    }
    ;({shelf:setShelf,labels:setLabels,"rail-labels":setRailLabels,"import-auto":setAutoImport,recursive:setRecursive})[key](value)
    store("snow."+key,value)
  }


  useEffect(()=>{
    if(!config||argsLoaded.current)return
    argsLoaded.current=true
    run(async()=>{const paths=await call("args");if(paths.length)await importPaths(paths,true)})
  },[config])
  useEffect(()=>{
    if(!watch)return
    let done=false,working=false,previous={},known={...watch.initial}
    async function check(){
      if(done||working||lib.busy.current||quality||dialog)return
      working=true
      try{
        const recent=await call("watch",{folder:watch.folder})
        if(done)return
        const files=Object.keys(recent).filter(p=>recent[p]!==known[p]&&recent[p]===previous[p])
        previous=recent
        if(files.length){
          await importPaths(files,false,null,true)
          for(const p of files)known[p]=recent[p]
        }
      }catch(e){if(!done){notify(e.message);setWatch(null)}}
      finally{working=false}
    }
    const t=setInterval(check,1700)
    return ()=>{done=true;clearInterval(t)}
  },[watch,quality,dialog])
  useEffect(()=>{resetView()},[doc.id,item?.id,item?.modified])
  useEffect(()=>{
    if(pendingFeature&&item&&page!=="home"){activate(pendingFeature,item);setPendingFeature(null)}
  },[pendingFeature,doc.id,item?.id])
  useEffect(()=>{
    if(!item||!photo.ready||photo.updating||mask||photo.shown||photo.failed||!photo.after)return
    if(!item.edited||photo.live||photo.params!==item.params)return
    const id=item.id,params=item.params
    const img=new Image()
    img.onload=()=>{
      const canvas=document.createElement("canvas")
      const k=Math.min(1,384/Math.max(img.width,img.height))
      canvas.width=Math.max(1,Math.round(img.width*k));canvas.height=Math.max(1,Math.round(img.height*k))
      canvas.getContext("2d").drawImage(img,0,0,canvas.width,canvas.height)
      const src=canvas.toDataURL("image/jpeg",.89)
      setProofs(prev=>({...prev,[id]:{src,params}}))
    }
    img.src=photo.after
    return ()=>{img.onload=null}
  },[photo.after,photo.updating,photo.ready,item?.id,mask])
  useEffect(()=>{
    function outside(e){if(!currentMenu.current?.contains(e.target))setMenu(null)}
    function release(){setDrag(false);setHeld(false);setOriginal(false)}
    window.addEventListener("blur",release);window.addEventListener("pointerdown",outside)
    return ()=>{window.removeEventListener("blur",release);window.removeEventListener("pointerdown",outside)}
  },[])
  function drop(e){
    e.preventDefault();setDrag(false)
    if(dialog||lib.busy.current||!config)return
    const files=Array.from(e.dataTransfer.files)
    if(files.length)run(async()=>importPaths(await call("drop",{},files)))
    else notify("请从文件资源管理器拖入照片或文件夹")
  }
  const ctx={lib,sel,page,doc,item,tab,crop,finishCrop,config,photo,device,shapePreview,dialog,open,close,openProject,projectName,enter,pick,
    activate,runFeature,navigate,notify,run,auto,reset,resetVersion,travel,copy,paste,sync,remove,source,menu,setMenu,context,lensCorrection,
    toggleCompare,view,chooseView,viewReference,setViewReference,original,setOriginal,held,setHeld,zoom,zoomKey,guides,setGuides,
    tool,chooseTool,brush,setBrush,strength,setStrength,clone,setClone,mask,showMask,
    face,scope,hints,autoScope,setAutoScope,setFaceScope,chooseScope,faceEdit,edit,panel,colorZone,jump,setJump,focus,setFocus,showLabels,railLabels,loadProofs,
    shelf,setPrefs,compact,overlaid,drawer,setDrawer,presets,savePreset,deletePreset,reference,chooseAsset,setHigh,
    importPresets:files=>importBook(files,presets,persistPresets,notify),exportPresets:()=>run(()=>exportBook(presets,notify)),
    mode,setMode,watch,setWatch,autoImport,recursive,closeApp,exportDialog,activeLayer,setActiveLayer,moveLayer,setMoveLayer,layerClipboard}
  ctx.local=useLocalMasks(ctx)
  ctx.addMask=ctx.local.addMask
  if(ctx.local.visible&&ctx.local.editing&&["paint","erase"].includes(tool)){
    ctx.brush=ctx.local.brush.size
    ctx.setBrush=size=>ctx.local.configure(prev=>({...prev,size}))
    ctx.strength=ctx.local.brush.flow
    ctx.setStrength=flow=>ctx.local.configure(prev=>({...prev,flow}))
  }
  useShortcuts(ctx)
  const renderStage=()=> <Stage {...ctx} stageRef={stageRef} view={cropping?"single":view} original={cropping?false:original||held} panKey={held} importPhotos={()=>pick("pick",false)}
    setHighRes={setHigh} resetKey={zoomKey} setTool={chooseTool} relink={()=>run(()=>lib.relink(item))}/>
  const renderPresets=()=> <Presets {...ctx}/>
  const disabled=!item||!!item.offline
  return <div className="desktop" onDragOver={e=>{e.preventDefault();if(!dialog)setDrag(true)}}
    onDragLeave={e=>{if(!e.relatedTarget)setDrag(false)}} onDrop={drop}>
    {!config?<div className="startup"><img src="./snow.ico" alt=""/>{lib.startup}{!lib.startup.startsWith("正在")&&<Button className="outline" onClick={lib.init}>重试</Button>}</div>
      :page==="home"?<Home {...ctx} library={lib} tab={homeTab} setTab={setTab}/>:<div className={"studio "+(cropping?"cropping ":"")+(focus?"focus ":"")+(showLabels?"with-labels ":"")+(railLabels?"rail-labels":"")}>
      <header className="titlebar row">
        <div className="button-group row">
          <Button icon={House} className="icon" title="主页 · Ctrl + Shift + 0" onClick={()=>navigate("home")}/>
          <Button icon={MagnifyingGlass} className="icon" title="搜索功能 · Ctrl + F" onClick={()=>open("search")}/>
          <Button icon={Sparkle} className="icon" title="像素助手" onClick={()=>open("assistant")}/>
        </div>
        <span className="project-label ellipsis" title={doc.name}>{doc.name}</span>
        {lib.saveError?<Button className="failure" icon={WarningCircle} onClick={lib.retry}>重试保存</Button>:<span className="save-state" title={lib.saving?"正在保存":"已保存到本机"}><CheckCircle size={14} weight={lib.saving?"light":"regular"}/></span>}
        {watch&&<button className="link" onClick={()=>open("link")}>正在联机</button>}
        <div className="top-pages row">
          {[[Images,"图库","gallery"],[SlidersHorizontal,"精修","refine"],[MagicWand,"创意","creative"]].map(([icon,label,id])=>
            <Button key={id} icon={icon} active={page===id} disabled={id!=="gallery"&&!item} onClick={()=>navigate(id)}>{label}</Button>)}
        </div>
        <div className="top-actions row">
          <div className="button-group row">
            <Button className="icon" title="撤销 · Ctrl + Z" icon={ArrowUUpLeft} disabled={(crop?!crop.canUndo:!lib.history.undo.length)||!!lib.loading} onClick={()=>travel("undo")}/>
            <Button className="icon" title="重做 · Ctrl + Shift + Z" icon={ArrowUUpRight} disabled={(crop?!crop.canRedo:!lib.history.redo.length)||!!lib.loading} onClick={()=>travel("redo")}/>
            <Button className="icon optional" title="导出列表 · Ctrl + S" icon={FileArrowDown} onClick={()=>open("tasks")}/>
            <Button className="icon optional" title="帮助与偏好设置" icon={Keyboard} onClick={()=>open("help")}/>
          </div>
          <Button className="primary" title="导出设置 · Shift + E" onClick={exportDialog} disabled={!item||!!lib.loading}>导出</Button>
        </div>
        <WindowControls closeApp={closeApp}/>
      </header>
      {page==="gallery"?<Gallery {...ctx} {...{proofs,full,setFull,rank,renderStage,renderPresets}} cancel={()=>cancelRank.current=true} progress={quality}
        analysis={photo.analysis} add={kind=>pick(kind,false)} refine={()=>navigate("refine")}/>:
        <div className={"workspace edit-workspace"+(compact&&drawer?" drawer-open":"")}>
          <div className="edit-main">
            {renderStage()}
            <Filmstrip {...ctx} proofs={proofs} add={kind=>pick(kind,false)} onPick={()=>{setMode("grid");navigate("gallery")}}/>
          </div>
          <Panel {...ctx}/>
        </div>}
      {focus&&<Button className="icon block exit-focus" icon={ArrowsIn} title="退出专注模式 · F" onClick={()=>setFocus(false)}/>}
    </div>}
    {menu&&<div className="flyout fixed photo-context" ref={currentMenu} style={{left:menu.x,top:menu.y}} onClick={()=>setMenu(null)}>
      <Button icon={SlidersHorizontal} onClick={()=>navigate("refine")}>进入精修<kbd>D</kbd></Button>
      <Button icon={CopySimple} disabled={disabled} onClick={copy}>复制效果<kbd>Ctrl+C</kbd></Button>
      <Button icon={Stack} disabled={!source} onClick={paste}>粘贴效果<kbd>Ctrl+V</kbd></Button>
      <Button icon={Cube} disabled={disabled||doc.items.length<2} onClick={()=>open("sync")}>同步到选中图片</Button>
      <Button icon={Plus} onClick={()=>lib.duplicate(item)}>创建图片副本</Button>
      <Button icon={Link} onClick={()=>run(()=>lib.relink(item))}>重新链接</Button>
      <Button icon={DownloadSimple} onClick={exportDialog}>导出设置<kbd>Shift+E</kbd></Button>
      <hr/><Button icon={Trash} onClick={remove}>从项目移除<kbd>Del</kbd></Button>
    </div>}
    {dialog&&<Modals {...ctx} proofs={proofs}/>}
    {drag&&<div className="drop-layer"><FolderPlus size={34}/>松开以导入照片</div>}
    {lib.loading&&<div className="progress-toast row"><Busy>{lib.loading}</Busy><Button onClick={lib.cancel}>停止导入</Button></div>}
    {toast&&<div role="status" className="toast">{toast}</div>}
  </div>
}
createRoot(document.getElementById("root")).render(desktop?<App/>:<div className="outside"><img src="./snow.ico" alt=""/><h2>像素雪糕</h2><p>请从项目目录运行「像素雪糕.exe」打开本地修图引擎。</p></div>)
