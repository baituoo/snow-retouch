import React,{useState} from "react"
import {ArrowCounterClockwise,ArrowClockwise,FlipHorizontal,FlipVertical,ArrowsLeftRight} from "@phosphor-icons/react"
import {Section,Button,Range} from "./shared"
import {Controls,Toggle,ColorWell,Segments} from "./Controls"
import {cropKeys,expandRows} from "./parameters"
import {LevelButton} from "./AdvancedColor"
import {cropRect,cropParamsFromRect,turnCrop} from "./cropGeometry"
import {useCropRect} from "./useCrop"
import {outputSize} from "./geometry"

const ratios=["1:1","3:4","4:5","5:7","2:3","16:9","4:3","5:4","7:5","3:2","9:16","2:1","1:2"]
const cleared=keys=>Object.fromEntries(keys.map(k=>[k,undefined]))
const cropOnly=["ratio","cropFree","cropX","cropY","cropZoom","customRatio"]

function Dimension({label,value,max,apply}){
  const [input,type]=useState(null)
  return <label>{label}<input type="number" min={1} max={max} aria-label={"裁剪"+label+"度"} value={input??value}
    onFocus={e=>e.target.select()} onChange={e=>type(e.target.value)}
    onBlur={()=>{
      if(input&&Number.isInteger(+input)&&+input>0&&+input!==value)apply(Math.min(max,+input))
      type(null)
    }} onKeyDown={e=>{
      if(e.key==="Enter"){e.preventDefault();e.currentTarget.blur()}
      if(e.key==="Escape"){e.preventDefault();type(null)}
    }}/></label>
}

function Dimensions({x,swap}){
  const {crop,item}=x,{params:p,change}=crop
  const r=useCropRect(crop)
  const full=cropRect({...p,cropZoom:100},item.width,item.height)
  function resize(side,value){
    if(!p.cropFree){
      change({cropZoom:Math.max(100,100*full[side]/value)})
      return
    }
    const {w,h}={...r,[side]:value}
    change(cropParamsFromRect({x:r.x+(r.w-w)/2,y:r.y+(r.h-h)/2,w,h},p,item.width,item.height))
  }
  return <div className="crop-dimensions row">
    <Dimension label="宽" value={r.w} max={p.cropFree?r.bw:full.w} apply={w=>resize("w",w)}/>
    <Button icon={ArrowsLeftRight} className="icon small" title="交换宽高" disabled={r.w===r.h} onClick={swap}/>
    <Dimension label="高" value={r.h} max={p.cropFree?r.bh:full.h} apply={h=>resize("h",h)}/>
  </div>
}

export function CropTools({x}){
  const {item,crop}=x
  const {params:p,rect,change,grid,setGrid}=crop
  const [rw,setW]=useState("3"),[rh,setH]=useState("5")
  const ratio=p.ratio||"original"
  const [custom,setCustom]=useState(false)
  const mode=custom?"custom":p.cropFree?"free":ratio
  const result=outputSize({...item,params:p})
  function ratioChange(v){
    setCustom(v==="custom")
    if(v==="custom"){
      if(ratio!=="original"){const [a,b]=ratio.split(":");setW(a);setH(b)}
      return
    }
    if(v==="restore"){
      change(Object.fromEntries(cropKeys.map(k=>[k,item.params[k]])))
      return
    }
    if(v==="free"){change({cropFree:true});return}
    change({...cleared(cropOnly),ratio:v==="original"?undefined:v})
  }
  function swap(){
    const ratioPair=ratio==="original"?[rect.bw,rect.bh]:ratio.split(":")
    const reverse=ratioPair.reverse().join(":")
    setCustom(false)
    change({ratio:reverse,cropX:50,cropY:50})
  }
  const updateGrid=patch=>setGrid(prev=>({...prev,...patch}))
  const extensible=expandRows.some(([key])=>p[key])
  const precise={cropZoom:Math.round(p.cropZoom??100),cropX:Math.round(p.cropX??50),cropY:Math.round(p.cropY??50)}
  return <>
    <Section title="裁剪" reset={()=>{setCustom(false);change(cleared(cropOnly))}}>
      <div className="crop-settings">
        <select aria-label="裁剪比例" className="dark-select" value={mode} onChange={e=>ratioChange(e.target.value)}>
          <option value="original">原始尺寸</option><option value="restore">原照设置</option>
          <option value="custom">固定比例</option><option value="free">自由尺寸</option>
          {!p.cropFree&&ratio!=="original"&&!ratios.includes(ratio)&&<option value={ratio}>{ratio}</option>}
          <optgroup label="常用比例">{ratios.map(v=><option key={v} value={v}>{v}</option>)}</optgroup>
        </select>
        {custom&&<div className="custom-ratio row">
          <input type="number" min="1" max="65535" aria-label="自定义比例宽" value={rw} onChange={e=>setW(e.target.value)}/>∶
          <input type="number" min="1" max="65535" aria-label="自定义比例高" value={rh} onChange={e=>setH(e.target.value)}/>
          <Button className="outline" disabled={![rw,rh].every(n=>Number.isInteger(+n)&&n>=1&&n<=65535)}
            onClick={()=>ratioChange((+rw)+":"+(+rh))}>应用比例</Button>
        </div>}
        <Dimensions x={x} swap={swap}/>
        <p className="hint crop-help">{p.cropFree?"四边可单独拖动，拖动框内移动选区。":"当前等比裁剪，单边裁剪选「自由尺寸」。"}</p>
      </div>
      <div className="crop-guides">
        <Toggle label="网格线" value={grid.enabled} onChange={enabled=>updateGrid({enabled})}/>
        {grid.enabled&&<Range label="分格数" min={2} max={12} start={3} value={grid.divisions} onChange={divisions=>updateGrid({divisions})}/>}
        <Toggle label="几何中心十字线" value={grid.cross} onChange={cross=>updateGrid({cross})}/>
      </div>
    </Section>
    <Section title="旋转" reset={()=>change({rotate:undefined,angle:undefined,mirror:undefined,flipY:undefined})}>
      <div className="crop-rotation">
        <div className="row crop-level">水平矫正<span className="fill"/><LevelButton x={{...x,item:{...item,params:p},edit:change}}/></div>
        <div className="transform-grid">
          {[[ArrowCounterClockwise,"向左旋转",turnCrop(p,-1)],[ArrowClockwise,"向右旋转",turnCrop(p,1)],
            [FlipHorizontal,"水平翻转",{mirror:!p.mirror,cropX:100-(p.cropX??50),angle:-(p.angle||0)}],
            [FlipVertical,"垂直翻转",{flipY:!p.flipY,cropY:100-(p.cropY??50),angle:-(p.angle||0)}]].map(([Icon,label,v])=>
            <Button key={label} title={label} className="icon" icon={Icon} onClick={()=>change(v)}/>)}
        </div>
        <Range label="旋转角度" min={-450} max={450} format="tenths" value={Math.round((p.angle||0)*10)} onChange={angle=>change({angle:angle/10},"angle")}/>
      </div>
    </Section>
    <Section title="精确调整" open={false} reset={()=>change(cleared(["cropZoom","cropX","cropY"]))}>
      <div className="controls-card">
        <Controls values={precise} rows={[["cropZoom","裁切倍率",100,Math.max(400,precise.cropZoom),"","percent",100],["cropX","水平位置",0,100,"","",50],["cropY","垂直位置",0,100,"","",50]]} apply={change}/>
      </div>
    </Section>
    <Section title="扩展画布" open={!!extensible} reset={()=>change(cleared(expandRows.map(([k])=>k)))}>
      <div className="controls-card">
        <Segments value={p.extendMode||"reflect"} change={extendMode=>change({extendMode})} options={[["reflect","镜像"],["soft","柔化"],["stretch","延伸"],["color","纯色"]]}/>
        {p.extendMode==="color"&&<ColorWell label="填充颜色" value={p.extendColor||"#eeeeee"} change={extendColor=>change({extendColor},"extendColor")}/>}
        <Controls values={p} rows={expandRows} apply={change}/>
        <p className="hint">按裁剪后短边的百分比向外扩展，确认后显示。</p>
        <p className="crop-size">{result.width} × {result.height} px</p>
      </div>
    </Section>
  </>
}
