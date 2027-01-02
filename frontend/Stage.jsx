import React,{useState,useRef,useEffect,useLayoutEffect} from "react"
import {createPortal} from "react-dom"
import {resetActions} from "./effects"
import {changeZone,zoneValue} from "./zones"
import {CaretLeft,CaretRight,Minus,Plus,ArrowsOut,ArrowsIn,Images,Check,FolderOpen,
  Hand,Eraser,Ruler,Drop,Bandaids,SelectionPlus,Stamp,Sparkle,CursorClick,ArrowsOutCardinal,ArrowCounterClockwise,
  CaretDoubleLeft,CaretDoubleRight,CaretDown,GridFour,Cube,ImageBroken,Link,WarningCircle,Crosshair,LineSegment,ArrowClockwise} from "@phosphor-icons/react"
import {Button,Busy} from "./shared"
import {Presets} from "./Panels"
import {MaskList} from "./Local"
import {usePhotoTouch} from "./photoTouch"
import {LayerCanvas} from "./LayerCanvas"
import {useOriginalPress,ReferencePane} from "./Comparison"
import {selectionRead} from "./bridge"
import {cropRect,cropGesture,dragCrop} from "./cropGeometry"
import {CropPhoto,CropFrame,CropSize} from "./CropFrame"
import {ShapePreview} from "./ShapePreview"
export {useProof} from "./proof"

const bound=(n,a,b)=>Math.max(a,Math.min(n,b))
const toolList=[
  ["pan","抓手",Hand,"H"],["edge","祛边",Eraser,""],["guides","参考线",Ruler,""],
  ["liquify","液化",Drop,"N"],["heal","污点修复",Bandaids,"J"],["patch","修补",SelectionPlus,"Shift + J"],
  ["clone","仿制图章",Stamp,"S"],["remove","智能消除",Sparkle,""],["pointer","AI 点修",CursorClick,"A"]
]
function Tools({x,fit,scale,percent,one}){
  const [small,setSmall]=useState(false)
  const [menu,setMenu]=useState("")
  const ref=useRef()
  const resetButton=useRef(),resetMenu=useRef()
  useEffect(()=>{
    function outside(e){if(!ref.current?.contains(e.target)&&!resetMenu.current?.contains(e.target))setMenu("")}
    window.addEventListener("pointerdown",outside)
    return ()=>window.removeEventListener("pointerdown",outside)
  },[])
  useLayoutEffect(()=>{
    if(menu!=="reset")return
    const node=resetMenu.current
    function position(){
      const anchor=resetButton.current.getBoundingClientRect()
      node.style.left=bound(anchor.left,4,innerWidth-node.offsetWidth-4)+"px"
      node.style.top=(anchor.bottom+4)+"px"
    }
    function keyboard(e){
      const entries=[...node.querySelectorAll("button")]
      const i=entries.indexOf(document.activeElement)
      if(["ArrowUp","ArrowDown","Home","End"].includes(e.key)){
        const n=e.key==="Home"?0:e.key==="End"?entries.length-1:e.key==="ArrowUp"?(i<0?entries.length-1:i-1):i+1
        entries[(entries.length+n)%entries.length].focus()
      }else if(e.key==="Escape"){setMenu("");resetButton.current.querySelector(".reset-more")?.focus()}
      else if(e.key==="Enter"||e.key===" "){e.stopPropagation();return}
      else {setMenu("");return}
      e.preventDefault();e.stopPropagation()
    }
    position()
    const observer=new ResizeObserver(position)
    observer.observe(ref.current)
    window.addEventListener("keydown",keyboard,true)
    window.addEventListener("resize",position)
    return ()=>{observer.disconnect();window.removeEventListener("keydown",keyboard,true);window.removeEventListener("resize",position)}
  },[menu])
  useEffect(()=>setMenu(""),[x.item?.id])
  const {guides,setGuides,shelf,setPrefs}=x
  function choose(id){
    if(id==="guides"){setMenu(menu==="guides"?"":"guides");return}
    setMenu("")
    x.chooseTool(x.tool===id&&id!=="pan"?"pan":id)
  }
  const label=(name,key)=>name+(key?" · "+key:"")
  return <div className="tools-line row" ref={ref}>
    <div className="tool-group row">
      <Button className="small icon expand-tools" title={small?"展开工具栏":"收起工具栏"} icon={small?CaretDoubleRight:CaretDoubleLeft} onClick={()=>setSmall(!small)}/>
      {!small&&<>
        <button className="tool zoom-tool" onClick={()=>setMenu(menu==="zoom"?"":"zoom")} title="缩放比例"><b>{percent}% <CaretDown size={11}/></b><span>缩放</span></button>
        <button className="tool" title="合适 · Ctrl + 0" onClick={fit}><ArrowsIn size={19}/><span>合适</span></button>
        {x.page==="creative"&&x.tab==="creative"&&<button className={"tool "+(x.moveLayer?"selected":"")} title="移动图层 · V" onClick={()=>x.setMoveLayer(true)}>
          <ArrowsOutCardinal size={19}/><span>移动</span>
        </button>}
        {toolList.filter(([id])=>!x.crop||id==="pan"||id==="guides").map(([id,name,Icon,key])=><button key={id} title={label(name,key)}
          className={"tool "+((x.tool===id&&!(id==="pan"&&x.page==="creative"&&x.moveLayer))||id==="guides"&&guides.length?"selected ":"")+(id==="pointer"?"pointer-tool":"")}
          onClick={()=>x.page==="creative"&&id==="pan"&&x.tab==="creative"?x.setMoveLayer(false):choose(id)}>
          <Icon size={19} weight={x.tool===id?"regular":"light"}/><span>{name}</span>
        </button>)}
      </>}
    </div>
    {menu==="zoom"&&<div className="flyout zoom-menu" onClick={()=>setMenu("")}>
      <Button onClick={fit}>合适</Button>
      {[25,50,75,100,150,200,300].map(v=><Button key={v} onClick={()=>scale(one*v/100)}>{v}%</Button>)}
    </div>}
    {menu==="guides"&&<div className="flyout guides-menu" onClick={()=>setMenu("")}>
      <Button onClick={()=>setGuides([...guides,{pos:.5,dir:"h"}])}>水平参考线<kbd>Ctrl+R</kbd></Button>
      <Button onClick={()=>setGuides([...guides,{pos:.5,dir:"v"}])}>垂直参考线<kbd>Shift+R</kbd></Button>
      <Button onClick={()=>setGuides(["h","v"].flatMap(dir=>[1/3,2/3].map(pos=>({dir,pos}))))}>三分线</Button>
      <Button onClick={()=>setGuides([])}>清除参考线<kbd>Alt+R</kbd></Button>
    </div>}
    {!x.crop&&<div className="tool-group row right-tools">
      <div className={"reset-split row "+(menu==="reset"?"expanded":"")} ref={resetButton}>
        <button className="tool reset-main" title="重置所有效果" disabled={!x.item||!!x.item.offline}
          onClick={()=>{setMenu("");x.reset()}}><ArrowCounterClockwise size={23}/><span>重置效果</span></button>
        <button className="reset-more" title="更多重置选项" aria-label="更多重置选项" aria-haspopup="menu"
          disabled={!x.item||!!x.item.offline} aria-expanded={menu==="reset"}
          onClick={()=>setMenu(menu==="reset"?"":"reset")}><CaretDown size={10}/></button>
      </div>
      {menu==="reset"&&createPortal(<div ref={resetMenu} role="menu" aria-label="重置效果" className="flyout fixed reset-menu">
        {resetActions.map(([id,label],i)=><React.Fragment key={id}>
          {i===1&&<hr/>}
          <Button role="menuitem" onClick={()=>{setMenu("");x.reset(id)}}>{label}</Button>
        </React.Fragment>)}
      </div>,document.body)}
      {!shelf&&<button className="tool" title="预设 · Shift + S" onClick={()=>{setMenu("");setPrefs("shelf",true)}}><Cube size={19} weight="duotone"/><span>预设</span></button>}
    </div>}
  </div>
}

import {originalPosition} from "./geometry"
export {originalPosition} from "./geometry"

export function Stage(x) {
  const {item,photo,original,mask,edit,focus,setFocus,tool,brush,setHighRes,resetKey,panKey,view,guides,setGuides,tab}=x
  const area=useRef(null), surface=useRef(null), cursor=useRef(null), drawing=useRef(null),action=useRef(null)
  const [ratio,setRatio]=useState(50)
  const [room,setRoom]=useState({width:800,height:600})
  const [move,setMove]=useState({zoom:1,x:0,y:0})
  const [point,setPoint]=useState(null)
  const crop=x.crop
  const cancelLayer=useRef(null)
  const {zoom,x:dx,y:dy}=move
  const reference=view==="reference"&&!mask
  const dual=reference||view==="dual"&&!mask
  const peek=useOriginalPress(x.setOriginal,[item?.id,view,tool,mask,tab,focus,!!x.dialog].join("|"))
  const isCrop=!!crop
  const w=isCrop?crop.rect.bw:(photo.width||item?.width||1),h=isCrop?crop.rect.bh:(photo.height||item?.height||1)
  const roomy=!isCrop&&x.page==="refine"&&!dual&&!focus&&room.width>580
  const padding=roomy?Math.min(.265,Math.max(0,(room.width-580)/900)):0
  const fitScale=isCrop?Math.min(Math.max(1,room.width-40)/w,Math.max(1,room.height-40)/h):
    Math.min(room.width*(1-padding)/w,room.height*(1-padding*.45)/h)
  const fitWidth=Math.max(1,Math.round(w*fitScale)),fitHeight=Math.max(1,Math.round(h*fitScale))
  const pixels=window.devicePixelRatio||1
  const displayed=fitScale*zoom,percent=Math.round(displayed*pixels*100)
  const picker=["pickWhite","pointColor","pointer","hslPick","colorPick"].includes(tool)
  const isBrush=tool!=="pan"&&!picker&&!panKey&&!original&&(!mask||["paint","erase","linear","radial","smart","free","quick"].includes(tool))&&photo.ready
  const divided=view==="split"&&!original&&!mask&&photo.ready&&!photo.shown&&!isBrush
  const reset=()=>setMove({zoom:1,x:0,y:0})
  const originalSample=useRef(null)
  const proofImage=useRef(null)
  useEffect(()=>{reset();setRatio(50);setPoint(null);action.current=null},[item?.id])
  useEffect(()=>{
    if(!photo.before)return
    // Pre-decode each new original once. Pressing the photo never asks the engine to render again.
    const preview=new Image()
    preview.src=photo.before
    originalSample.current=preview
    preview.decode().catch(()=>{})
    return ()=>{originalSample.current=null}
  },[photo.before])
  useEffect(()=>{if(resetKey.type==="fit")reset();else scale(zoom*(resetKey.type==="in"?1.25:.8))},[resetKey])
  useEffect(()=>setHighRes(zoom>1.35),[zoom])
  useEffect(()=>setPoint(null),[tool,tab,view,zoom,mask,item?.id])
  useLayoutEffect(()=>{reset()},[isCrop])
  useLayoutEffect(()=>{
    if(!crop)return
    const release=()=>{
      if(action.current?.gesture){
        action.current.target.style.removeProperty("cursor")
        action.current=null
      }
      crop.live.set(null)
    }
    const escape=e=>{
      if(e.key==="Escape"&&action.current?.gesture){
        e.preventDefault();e.stopPropagation();release()
      }
    }
    window.addEventListener("blur",release)
    window.addEventListener("keydown",escape,true)
    return ()=>{
      window.removeEventListener("blur",release)
      window.removeEventListener("keydown",escape,true)
      release()
    }
  },[crop?.live,crop?.params,zoom,fitWidth,fitHeight])
  useLayoutEffect(()=>{
    const obs=new ResizeObserver(entries=>{
      const {width,height}=entries[0].contentRect
      setRoom({width:Math.max(1,width),height:Math.max(1,height)})
    })
    obs.observe(area.current)
    return ()=>obs.disconnect()
  },[])
  function constrain(z,x,y) {
    const maxX=Math.max(0,(fitWidth*z-room.width)/2)
    const maxY=Math.max(0,(fitHeight*z-room.height)/2)
    return {zoom:z,x:bound(x,-maxX,maxX),y:bound(y,-maxY,maxY)}
  }
  const limit=z=>bound(z,Math.min(.1,.25/fitScale),Math.max(9,4/fitScale))
  const offset=z=>roomy&&x.shelf?Math.min(44,Math.max(0,room.width-fitWidth*z)*.20):0
  function place(z,x,y){
    const result=constrain(z,x,y)
    setMove(result)
    return result
  }
  function scale(z,ox=0,oy=0) {
    const next=limit(z)
    place(next,ox+(dx+offset(zoom)-ox)*next/zoom-offset(next),oy+(dy-oy)*next/zoom)
  }
  function interrupt(){
    peek.release()
    cancelLayer.current?.()
    const state=action.current
    action.current=null
    if(state?.mode==="paint")state.ctx.clearRect(0,0,state.ctx.canvas.width,state.ctx.canvas.height)
    if(state?.gesture){
      state.target.style.removeProperty("cursor")
      crop?.live.set(null)
    }
    if(state?.mode==="divide")setRatio(state.ratio)
    if(state?.mode==="guide")setGuides(state.guides)
    setPoint(null)
  }
  const touch=usePhotoTouch({scope:[item?.id,view,tool,mask,tab,focus,!!x.dialog].join("|"),
    enabled:!!item&&!!photo.ready,position:move,offset,limit,place,interrupt})
  function wheel(e){
    if(!item||action.current?.gesture)return
    peek.release()
    const rect=e.currentTarget.getBoundingClientRect()
    scale(zoom*Math.exp(-e.deltaY*.00135),e.clientX-rect.left-rect.width/2,e.clientY-rect.top-rect.height/2)
  }
  useEffect(()=>setMove(m=>constrain(m.zoom,m.x,m.y)),[fitWidth,fitHeight,room])
  function pointer(e){
    const box=surface.current.getBoundingClientRect()
    return [bound((e.clientX-box.left)/box.width,0,1),bound((e.clientY-box.top)/box.height,0,1)]
  }
  function sample(u,v){
    const img=surface.current.querySelector("img")
    const canvas=document.createElement("canvas")
    canvas.width=canvas.height=1
    const ctx=canvas.getContext("2d")
    const w=Math.min(5,img.naturalWidth),h=Math.min(5,img.naturalHeight)
    ctx.drawImage(img,bound(u*img.naturalWidth-w/2,0,img.naturalWidth-w),bound(v*img.naturalHeight-h/2,0,img.naturalHeight-h),w,h,0,0,1,1)
    return [...ctx.getImageData(0,0,1,1).data].slice(0,3)
  }
  function begin(e,tap=false){
    if(!item||e.button>1||!e.isPrimary||!surface.current||!photo.ready||e.target.closest(".btn"))return
    e.preventDefault()
    setPoint(null)
    if(isCrop&&!panKey&&e.button===0&&e.target.closest(".crop-grid")){
      e.currentTarget.focus({preventScroll:true})
      const box=surface.current.getBoundingClientRect()
      const handle=e.target.closest("[data-handle]")?.dataset.handle
      const gesture=cropGesture(crop.params,item.width,item.height,handle,box.width,box.height)
      e.currentTarget.style.cursor=getComputedStyle(e.target).cursor
      action.current={gesture,pointerId:e.pointerId,sx:e.clientX,sy:e.clientY,target:e.currentTarget}
      e.currentTarget.setPointerCapture(e.pointerId)
      return
    }
    const split=e.target.closest(".divider")
    const line=e.target.closest("[data-guide]")
    const inside=tap||surface.current.contains(e.target)
    const [u,v]=pointer(e)
    const coords=originalPosition(u,v,item,photo)
    const sourcePick=["clone","patch"].includes(tool)&&(e.altKey||!x.clone)
    if(!tap&&e.pointerType==="touch"&&inside&&!split&&!line&&(picker&&!panKey||sourcePick)){
      // A touch sample is committed on release. The first finger of a
      // pinch must never change white balance, color or the clone source.
      action.current={mode:"sample",pointerId:e.pointerId,sx:e.clientX,sy:e.clientY}
      e.currentTarget.setPointerCapture(e.pointerId)
      return
    }
    if(!split&&!line&&inside&&picker&&!panKey){
      if(tool==="pointColor"){x.local.pickRange(coords);return}
      const rgb=sample(u,v)
      if(tool==="pickWhite"){
        edit({wbSample:rgb,warmth:0,tint:0,awb:false},null,"白平衡吸管")
        x.chooseTool("pan")
      }else if(tool==="colorPick"){
        const local=tab==="local"
        const target=local?x.local.row?.values:zoneValue(item.params,x.colorZone)
        const patch={colorEditor:{...target?.colorEditor,sample:rgb}}
        let zone=x.colorZone
        if(local)zone=x.local.update(patch,null,"色彩编辑器取色")
        else if(zone!=="all")edit(p=>changeZone(p,zone,patch),null,"分区取色")
        else edit(patch,null,"色彩编辑器取色")
        x.chooseTool("pan");x.showMask(!zone?null:zone==="all"?"colors":"colors:"+zone)
      }else if(tool==="hslPick"){
        const [r,g,b]=rgb
        const max=Math.max(...rgb),delta=max-Math.min(...rgb)
        if(delta<6){x.notify("该处颜色接近灰色，请在有颜色的区域取样");return}
        const hue=(360+60*(max===r?(g-b)/delta:max===g?2+(b-r)/delta:4+(r-g)/delta))%360
        const diffs=[0,31,58,119,179,222,277,331].map(a=>Math.abs((a-hue+540)%360-180))
        x.panel(["local","post"].includes(tab)?tab:"color","hue-"+diffs.indexOf(Math.min(...diffs)),x.colorZone)
      }else {
        const person=photo.analysis?.faces.findIndex(({box:[a,b,c,d]})=>coords[0]>=a&&coords[0]<=c&&coords[1]>=b&&coords[1]<=d)
        const rect=area.current.getBoundingClientRect()
        const next={person,coords,rgb,left:bound(e.clientX-rect.left+12,3,rect.width-212),top:bound(e.clientY-rect.top+10,4,rect.height-190)}
        setPoint(next)
        x.run(async()=>{
          const region=await selectionRead("regionAt",item,photo,{coords})
          setPoint(p=>p?.coords===coords?{...p,region}:p)
        })
      }
      return
    }
    if(inside&&sourcePick){
      x.setClone(coords);x.notify("已取样，涂抹目标区域。按住 Alt 可重新取样");return
    }
    const mode=split?"divide":line?"guide":isBrush&&inside&&e.button===0?"paint":"pan"
    const state={mode,ratio,guides,pointerId:e.pointerId,sx:e.clientX,sy:e.clientY,dx,dy,guide:+line?.dataset.guide}
    action.current=state
    e.currentTarget.setPointerCapture(e.pointerId)
    if(mode==="pan"&&inside&&view==="single"&&tool==="pan"&&!mask&&!original&&!isCrop&&!photo.shown&&photo.before){
      peek.start(e)
    }
    if(mode!=="paint")return
    const canvas=drawing.current
    canvas.width=fitWidth;canvas.height=fitHeight
    const ctx=canvas.getContext("2d")
    state.ctx=ctx;state.points=[coords];state.start=[u,v]
    state.radius=bound(brush/(2*displayed*Math.min(item.width,item.height)),.0002,.45)
    ctx.fillStyle=ctx.strokeStyle=tool==="protect"||tool==="erase"?"#4fc9de":"#ffb34c"
    ctx.lineCap=ctx.lineJoin="round"
    ctx.lineWidth=["free","quick","smart"].includes(tool)?2/zoom:brush/zoom
    ctx.beginPath()
    ctx.arc(u*fitWidth,v*fitHeight,(["free","quick","smart"].includes(tool)?3:brush/2)/zoom,0,Math.PI*2)
    ctx.fill()
    ctx.beginPath()
    ctx.moveTo(u*fitWidth,v*fitHeight)
  }
  function drag(e){
    if(!surface.current)return
    if(isBrush&&cursor.current){
      const box=area.current.getBoundingClientRect()
      cursor.current.style.transform="translate("+(e.clientX-box.left-brush/2)+"px,"+(e.clientY-box.top-brush/2)+"px)"
    }
    const state=action.current
    if(!state||e.pointerId!==state.pointerId)return
    const mx=e.clientX-state.sx,my=e.clientY-state.sy
    if(state.gesture){
      const patch=dragCrop(state.gesture,mx,my)
      crop.live.set(patch?cropRect({...state.gesture.params,...patch},item.width,item.height):null)
      return
    }
    peek.move(e)
    const [u,v]=pointer(e)
    if(state.mode==="sample")return
    if(state.mode==="pan"){
      if(zoom>1)setMove(constrain(zoom,state.dx+mx,state.dy+my))
    }else if(state.mode==="divide")setRatio(bound(u*100,1,99))
    else if(state.mode==="guide"){
      setGuides(guides.map((g,i)=>i===state.guide?{...g,pos:g.dir==="v"?u:v}:g))
    }else{
      const ctx=state.ctx
      const pos=originalPosition(u,v,item,photo)
      if(["linear","radial"].includes(tool)){
        state.points=[state.points[0],pos]
        ctx.clearRect(0,0,fitWidth,fitHeight)
        ctx.beginPath();ctx.lineWidth=2/zoom
        const [u0,v0]=state.start
        if(tool==="linear"){ctx.moveTo(u0*fitWidth,v0*fitHeight);ctx.lineTo(u*fitWidth,v*fitHeight)}
        else ctx.ellipse(u0*fitWidth,v0*fitHeight,Math.abs(u-u0)*fitWidth,Math.abs(v-v0)*fitHeight,0,0,Math.PI*2)
      }else{
        const last=state.points.at(-1)
        if(Math.hypot(last[0]-pos[0],last[1]-pos[1])<.0008)return
        state.points.push(pos)
        ctx.lineTo(u*fitWidth,v*fitHeight)
      }
      ctx.stroke()
    }
  }
  function end(e) {
    peek.release(e)
    const state=action.current
    if(!state||e.pointerId!==state.pointerId)return
    action.current=null
    if(state.gesture){
      // Windows may coalesce the last move. Read the release position, not
      // the last painted frame. Lost capture and pointercancel discard it.
      state.target.style.removeProperty("cursor")
      if(e.type==="pointerup"){
        const patch=dragCrop(state.gesture,e.clientX-state.sx,e.clientY-state.sy)
        if(patch)crop.change(patch)
      }
      crop.live.set(null)
      return
    }
    if(e.type==="pointerup"&&state.mode==="sample"&&Math.hypot(e.clientX-state.sx,e.clientY-state.sy)<12)begin(e,true)
    if(state.mode!=="paint")return
    state.ctx.clearRect(0,0,fitWidth,fitHeight)
    if(e.type!=="pointerup")return
    const stroke={mode:tool,points:state.points,radius:state.radius,amount:x.strength}
    if(["linear","radial","smart","free","quick","paint","erase"].includes(tool)){
      x.local.finishStroke(stroke)
    }else{
      if(["clone","patch"].includes(tool))stroke.source=x.clone
      edit({strokes:[...(item.params.strokes||[]),stroke]},null,toolList.find(r=>r[0]===tool)?.[1]||"手动调整")
    }
  }

  function pointMask(){
    x.addMask("radial",{points:[point.coords,[Math.min(1,point.coords[0]+.12),Math.min(1,point.coords[1]+.12)]]})
  }
  const base=photo.before||item?.thumb
  const cropSource=crop&&photo.params===crop.base&&!photo.shown?photo.after:null
  const primary=isCrop?(cropSource||photo.sourcePreview||item?.thumb||base):(original?base:photo.after||base)
  const centerShift=offset(zoom)
  // A transformed compositor layer resampled the entire photograph a
  // second time at fractional Windows DPI, obscuring pores and fine hair.
  const snap=value=>Math.round(value*pixels)/pixels
  const style={width:snap(fitWidth*zoom),height:snap(fitHeight*zoom),left:snap(dx+centerShift),top:snap(dy)}
  const inEditor=x.page!=="gallery"
  const regionNames={hair:"头发",body:"身体皮肤",skin:"面部皮肤",background:"背景",subject:"人像主体",clothes:"衣物",clothTop:"上衣",clothBottom:"下装"}
  return <div className={"viewer "+(inEditor&&x.shelf&&!focus?"has-preset":"")}>
    <div className="stage-content">
      {inEditor&&!focus&&<Tools x={x} fit={reset} scale={scale} one={1/(fitScale*pixels)} percent={percent}/>}
      <div className={"stage-view "+(dual?"dual":"")} ref={x.stageRef}>
        {reference?<ReferencePane reference={x.viewReference} setReference={x.setViewReference} {...{photo,item,mask,run:x.run}}/>:
          dual&&<div className={"viewport twin"+(zoom>1?" can-pan":"")} onWheel={wheel} {...touch}
            onPointerDown={begin} onPointerMove={drag} onPointerUp={end} onPointerCancel={end} onLostPointerCapture={end}
            onDoubleClick={()=>zoom>1?reset():scale(Math.max(1.7,1/fitScale))}>
            {base&&<div className="surface" style={style}><img src={base} draggable={false} alt="原图"/></div>}
            <span className="flag">原图</span>
          </div>}
        <div className={"viewport "+(isBrush?"painting":picker?"picking":zoom>1||isCrop?"can-pan":"")} ref={area} tabIndex={isCrop?-1:undefined} {...touch}
          onPointerDown={begin} onPointerMove={drag} onPointerUp={end} onPointerCancel={end} onLostPointerCapture={end}
          onDoubleClick={e=>{if(!isCrop&&!isBrush&&!picker&&item&&!e.target.closest(".divider")&&!e.target.closest(".point-popup"))zoom>1?reset():scale(Math.max(1.7,1/fitScale))}}
          onWheel={wheel}>
          {item&&!item.offline&&primary&&<div ref={surface} className="surface" style={style}>
            {isCrop?<CropPhoto src={primary} params={crop.params} width={style.width} height={style.height}/>:
              <img ref={proofImage} src={primary} draggable={false} alt={original?"原始照片":"效果预览"}/>}
            {tab==="portrait"&&x.page==="refine"&&photo.ready&&photo.after&&!original&&!mask&&!photo.shown&&!isCrop&&
              <ShapePreview key={item.id} controller={x.shapePreview} image={proofImage} photo={photo} item={item}/>}
            {photo.live&&!original&&!divided&&!mask&&photo.ready&&<LayerCanvas x={x} cancelLayer={cancelLayer} width={fitWidth*zoom} height={fitHeight*zoom}/>}
            {divided&&<>
              <img src={base} className="original" alt="对照原图" style={{clipPath:"inset(0 "+(100-ratio)+"% 0 0)"}}/>
              <span className="flag">原图</span><span className="flag after">精修</span>
              <button className="divider" title="拖动对比原图" style={{left:ratio+"%"}} aria-label="左右拖动对比" onKeyDown={e=>{
                if(["ArrowLeft","ArrowRight"].includes(e.key)){e.stopPropagation();setRatio(bound(ratio+(e.key==="ArrowLeft"?-4:4),1,99))}
              }}><span><CaretLeft size={12} weight="bold"/><CaretRight size={12} weight="bold"/></span></button>
            </>}
            {isCrop&&photo.ready&&<CropFrame crop={crop}/>}
            {guides.map(({dir,pos},i)=><span key={i} className={"guide "+dir} data-guide={i} style={{[dir==="v"?"left":"top"]:pos*100+"%"}}/>)}
            {isBrush&&<canvas ref={drawing}/>}
          </div>}
          {item&&photo.ready&&(dual||original)&&<span className="flag view-label">{original?"原图":"精修"}</span>}
          {isBrush&&!["linear","radial","smart","free","quick"].includes(tool)&&<span className="brush-cursor" ref={cursor} style={{width:brush,height:brush}}/>}
          {point&&<div className="point-popup flyout" style={{left:point.left,top:point.top}} onPointerDown={e=>e.stopPropagation()}>
            <h4>AI 点修 · {point.person>=0?"人物 "+(point.person+1):regionNames[point.region]||"取样区域"}</h4>
            {point.person>=0&&<Button onClick={()=>{x.panel("portrait");x.setFaceScope("单人",point.person)}}>调整这个人</Button>}
            {point.region&&<Button onClick={()=>x.addMask(point.region)}>调整{regionNames[point.region]}</Button>}
            <Button onClick={pointMask}>径向选区</Button>
            <Button onClick={()=>x.addMask("color",{sample:point.rgb})}>按颜色选区</Button>
            <Button onClick={()=>{edit({strokes:[...(item.params.strokes||[]),{mode:"heal",points:[point.coords],radius:.009,amount:100}]},null,"点修");setPoint(null)}}>修复此处瑕疵</Button>
          </div>}
          {photo.stage&&<div className="stage-busy"><Busy>{photo.stage}</Busy></div>}
          {(photo.failed||item?.offline)&&<div className="stage-error">
            <ImageBroken size={32} weight="light"/><p>{item.offline?(item.offline==="missing"?"文件不存在":"原片已更改"):photo.failed}</p>
            <Button className="outline" icon={Link} onClick={x.relink}>重新链接</Button>
            {!item.offline&&<Button onClick={photo.retry}>重新处理</Button>}
          </div>}
          {!item&&<div className="empty-state"><Images size={45} weight="light"/>
            {x.doc.items.length?<Button className="outline" onClick={x.sel.clear}>清除筛选</Button>:<Button icon={FolderOpen} className="primary" onClick={x.importPhotos}>导入照片</Button>}
          </div>}
          {item&&!focus&&<div className="photo-hud row">{photo.updating&&<Busy>更新中</Busy>}{mask&&!original&&<span className="mask-text">蒙版预览</span>}
            {crop?<CropSize crop={crop}/>:<span>{w} × {h}</span>}<span>{percent}%</span></div>}
          {!focus&&<Button className="icon small focus-btn" icon={ArrowsOut} title="专注模式 · F" onClick={()=>setFocus(true)}/>}
        </div>
      </div>
    </div>
    {x.local.visible&&x.local.list&&!x.shelf&&!focus&&item&&!item.offline&&<MaskList x={x}/>}
    {inEditor&&x.shelf&&!focus&&<Presets {...x} floating/>}
  </div>
}
