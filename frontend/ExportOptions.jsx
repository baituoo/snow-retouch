import React,{useState,useEffect} from "react"
import {Image as Picture,ArrowsClockwise} from "@phosphor-icons/react"
import {Button,Range,Tick} from "./shared"
import {outputSize} from "./geometry"
import {Segments} from "./Controls"
import {call} from "./bridge"
import "./exportOptions.css"

export const outputDefaults={quality:96,format:"jpg",edge:0,customEdge:1600,sizeMode:"quality",cap:500,capUnit:"KB",
  waterMode:"text",waterSize:100,waterOpacity:72,waterMargin:34,waterPosition:"br"}

const lossy=o=>["jpg","webp"].includes(o.format)
const capped=o=>lossy(o)&&o.sizeMode==="limit"
const bytes=o=>Math.floor(Number(o.cap)*(o.capUnit==="MB"?1048576:1024))
export function outputProblem(o){
  if(capped(o)&&!(bytes(o)>=1024&&bytes(o)<=1073741824))return "请将每张照片的上限设在 1 KB 到 1024 MB 之间。"
  const edge=Number(o.customEdge)
  if(o.edge==="custom"&&(!Number.isInteger(edge)||edge<2||edge>32000))return "长边请填写 2 至 32000 之间的整数。"
  if(o.waterMode==="image"&&!o.waterImage)return "请选择水印图片，或关闭水印。"
  return ""
}
export function outputSettings(o){
  const {sizeMode,cap,capUnit,customEdge,waterImage,watermark,...remaining}=o
  return {...remaining,edge:o.edge==="custom"?Number(customEdge):o.edge,maxBytes:capped(o)?bytes(o):0,
    ...(o.waterMode==="image"?{waterImage}:o.waterMode==="text"?{watermark}:{})}
}
export function outputDetails(row){
  let text=row.width+" × "+row.height
  if(row.bytes)text+=" · "+(row.bytes>=1048576?(row.bytes/1048576).toFixed(2)+" MB":(row.bytes/1024).toFixed(1)+" KB")
  if(row.quality!=null)text+=" · 质量 "+row.quality
  return text
}
export const outputFiles=rows=>rows.flatMap(row=>row.clean?[row,row.clean]:[row])

export function Dimensions({options:o,update}){
  return <>
    <div className="field">图像格式<Segments value={o.format} change={format=>update({format})}
      options={[["jpg","JPG"],["png","PNG"],["tif","TIFF"],["webp","WEBP"]]}/></div>
    {lossy(o)&&<div className="field">压缩方式<Segments value={o.sizeMode} change={sizeMode=>update({sizeMode})}
      options={[["quality","按质量"],["limit","限制文件大小"]]}/></div>}
    {lossy(o)&&(capped(o)?<>
      <div className="field">每张上限<div className="output-limit">
        <input className="wide-input" aria-label="每张文件大小上限" type="number" min={o.capUnit==="KB"?1:.001}
          step="any" max={o.capUnit==="KB"?1048576:1024} value={o.cap} onChange={e=>update({cap:e.target.value})}/>
        <Segments options={[["KB","KB"],["MB","MB"]]} value={o.capUnit} change={capUnit=>update({capUnit})}/>
      </div></div>
      <p className="hint">按大小调节质量，保留尺寸。1 MB = 1024 KB。</p>
    </>:<Range label="图像质量" min={40} start={96} value={o.quality} onChange={quality=>update({quality})}/>)}
    <label className="field">输出尺寸<select aria-label="输出尺寸" value={o.edge}
      onChange={e=>update({edge:e.target.value==="custom"?"custom":Number(e.target.value)})}>
      <option value={0}>原尺寸（按裁剪结果）</option>
      {[4096,2560,1920,1080].map(n=><option key={n} value={n}>长边不超过 {n} 像素</option>)}
      <option value="custom">自定义长边</option>
    </select></label>
    {o.edge==="custom"&&<label className="field">长边上限<span className="count-field">
      <input className="wide-input" aria-label="长边上限" type="number" min={2} max={32000} value={o.customEdge}
        onChange={e=>update({customEdge:e.target.value})}/>
      <small>像素</small></span></label>}
  </>
}

const anchors=[["tl","左上"],["tc","上方居中"],["tr","右上"],["cl","左侧居中"],["cc","居中"],["cr","右侧居中"],
  ["bl","左下"],["bc","下方居中"],["br","右下"]]
const stampDefaults={waterPosition:"br",waterSize:100,waterOpacity:72,waterMargin:34}
const layouts=[["landscape","横图"],["portrait","竖图"],["square","方图"]]
const illustrative={landscape:[900,600],portrait:[600,900],square:[800,800]}
const duplicate=frame=>Object.fromEntries(layouts.map(([key])=>[key,{...frame}]))

export function Watermark({options:o,update,photo,targets,proofs,setError}){
  const {waterMode,watermark,waterImage,waterLayouts}=o
  const first=outputSize(photo).family
  const [chosen,pickLayout]=useState(null)
  const [synced,sync]=useState(false)
  const family=waterLayouts&&chosen||first
  const current=family===first?photo:targets.find(r=>outputSize(r).family===family)
  const {waterPosition,waterSize,waterOpacity,waterMargin}=waterLayouts?.[family]||o
  const frame={waterPosition,waterSize,waterOpacity,waterMargin}
  function adjust(change){
    sync(false)
    update(waterLayouts?{waterLayouts:{...waterLayouts,[family]:{...frame,...change}}}:change)
  }
  function separate(){
    sync(false);pickLayout(null)
    update(waterLayouts?{...frame,waterLayouts:null}:{waterLayouts:duplicate(frame)})
  }
  const [art,setArt]=useState(null)
  const [pickError,fail]=useState("")
  const enabled=waterMode==="text"?!!watermark?.trim():waterMode==="image"&&!!waterImage
  const proof=current&&proofs?.[current.id]
  const [preview,put]=useState(null)
  const cached=proof?.params===current?.params&&proof?.src||preview?.record===current&&preview?.src
  const src=cached||current?.thumb
  const {width,height}=current?outputSize(current):{width:illustrative[family][0],height:illustrative[family][1]}
  const [revision,retry]=useState(0)
  useEffect(()=>{
    if(!current?.edited||current.offline||cached)return
    let live=true
    // Gallery entries can have a stale thumbnail after rotation or cropping.
    call("proof",{path:current.path,modified:current.modified,params:current.params})
      .then(src=>{if(live)put({record:current,src})})
      .catch(()=>{if(live)put({record:current,error:true})})
    return ()=>{live=false}
  },[current,cached])
  useEffect(()=>{
    if(!enabled||!waterOpacity){
      setArt(null);setError("");return
    }
    let live=true
    const timer=setTimeout(()=>{
      const options={waterMode,watermark,waterImage,waterPosition,waterSize,waterOpacity,waterMargin}
      call("waterPreview",{width,height,options}).then(url=>{
        if(live){setArt(url);setError("")}
      }).catch(e=>{if(live){setArt(null);setError(e.message)}})
    },120)
    return ()=>{live=false;clearTimeout(timer)}
  },[enabled,width,height,waterMode,waterImage,watermark,waterSize,waterOpacity,waterMargin,waterPosition,setError,revision])
  async function pick(){
    fail("")
    try{
      const [path]=await call("pickWatermark")
      if(path){setArt(null);retry(v=>v+1);update({waterImage:path})}
    }catch(e){fail(e.message)}
  }
  return <div className="dialog-body watermark-options">
    <div className="row output-section">水印预览<span className="fill"/><small className="ellipsis" title={current?.name}>{current?.name||"位置示意 · 当前范围无此画幅"}</small></div>
    <div className="output-example">
      {current?(!current.edited||cached)?<img src={src} alt="位置参考"/>:
        <small>{current.offline||preview?.record===current&&preview.error?"无法读取成片预览":"正在读取成片…"}</small>:
        <span className="output-placeholder" style={{aspectRatio:width+"/"+height}}/>}
      {enabled&&art&&<img src={art} alt="水印效果"/>}
    </div>
    <Segments value={waterMode} change={mode=>{if(mode!==waterMode){fail("");setArt(null);update({waterMode:mode})}}}
      options={[["none","无水印"],["text","文字水印"],["image","图片水印"]]}/>
    {waterMode==="text"&&<input className="wide-input" aria-label="文字水印" maxLength={100}
      placeholder="可选，放在成片右下角" value={watermark||""} onChange={e=>update({watermark:e.target.value})}/>}
    {waterMode==="image"&&<Button className="outline water-pick" icon={Picture} onClick={pick}>
      <span className="ellipsis" title={waterImage}>{waterImage?waterImage.split(/[\\/]/).pop():"选择水印图片"}</span>
      {waterImage&&<><span className="fill"/><small>更换</small></>}
    </Button>}
    {pickError&&<p className="failure">{pickError}</p>}
    {enabled&&<div className="water-flags">
      <Tick checked={!!waterLayouts} onClick={separate}>按画幅设置</Tick>
      <Tick checked={!!o.waterClean} onClick={()=>update({waterClean:!o.waterClean})}>同时导出无水印图片</Tick>
    </div>}
    {enabled&&waterLayouts&&<div className="water-layouts row">
      <Segments options={layouts} value={family} change={k=>{if(k!==family){pickLayout(k);sync(false);setArt(null)}}}/>
      <button className="sync-stamp" type="button" onClick={()=>{update({waterLayouts:duplicate(frame)});sync(true)}}>{synced?"已同步全部":"同步到全部"}</button>
    </div>}
    {enabled?<div className="water-controls">
      <div className="anchor-controls">
        <div className="row">位置<span className="fill"/><Button className="icon small" title="重置水印参数" icon={ArrowsClockwise}
          onClick={()=>adjust(stampDefaults)}/></div>
        <div className="water-anchor" role="group" aria-label="水印位置">{anchors.map(([key,label])=>
          <button key={key} type="button" title={label} aria-label={label} aria-pressed={waterPosition===key}
            onClick={()=>adjust({waterPosition:key})}><i/></button>)}</div>
      </div>
      <div className="water-ranges">
        <Range label="大小" format="percent" value={waterSize} start={100} min={25} max={250} onChange={waterSize=>adjust({waterSize})}/>
        <Range label="不透明度" format="percent" start={72} value={waterOpacity} onChange={waterOpacity=>adjust({waterOpacity})}/>
        <Range label="边距 (%)" format="tenths" value={waterMargin} start={34} max={200} disabled={waterPosition==="cc"}
          onChange={waterMargin=>adjust({waterMargin})}/>
      </div>
    </div>:null}
    <p className="hint">{waterMode==="none"?"导出时不添加水印。":enabled?
      waterOpacity?o.waterClean?"按裁剪后的画幅定位。另存的副本会加上「_无水印」。":"位置按裁剪后的画幅计算，大小和边距随短边缩放。":"不透明度为 0，此画幅仅输出无水印图片。":
      waterMode==="text"?"留空时不添加水印。":"建议使用带透明背景的 PNG。导出时需能读取所选图片。"}</p>
  </div>
}
