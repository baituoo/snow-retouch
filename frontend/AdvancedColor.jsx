import React,{useState} from "react"
import {Eyedropper,MagicWand,ArrowCounterClockwise,Trash,X} from "@phosphor-icons/react"
import {Section,Button,Range,Dialog,Tick,Busy} from "./shared"
import {Controls,ColorWell,Segments,MaskToggle,Group} from "./Controls"
import {perspectiveRows} from "./parameters"
import {call} from "./bridge"

const hex=arr=>"#"+arr.map(v=>Math.round(v).toString(16).padStart(2,"0")).join("")
const rgb=value=>value.slice(1).match(/../g).map(v=>parseInt(v,16))
const swatches=["#dc5649","#ecd240","#49bd6c","#41b9c5","#598aff","#dc58d1","#fff","#909090","#171717"]
const inkNames=["红色","黄色","绿色","青色","蓝色","洋红","白色","中性色","黑色"]
export function ColorEditor({x,overlay="colors"}){
  const p=x.item?.params.colorEditor||{}
  const update=(v,key)=>x.edit({colorEditor:{...p,...v}},"colorEditor"+key,"色彩编辑器")
  const reset=()=>{x.showMask(null);x.edit({colorEditor:null})}
  return <Section title="色彩编辑器" reset={reset} extra={<>
    <Button title="从图中选择颜色" className="icon small" icon={Eyedropper} active={x.tool==="colorPick"} onClick={()=>x.chooseTool(x.tool==="colorPick"?"pan":"colorPick")}/>
    <MaskToggle name={overlay} x={x}/>
  </>}>
    <div className="controls-card">
      <ColorWell label="选定颜色" value={hex(p.sample||[205,107,90])} change={v=>update({sample:rgb(v)},"sample")}/>
      <Controls values={p} rows={[["soft","色彩平滑",0,100,"","",45],["light","亮度平滑",0,100,"","",65],
        ["h","色相偏移",-180,180],["s","饱和度偏移",-100],["l","明亮度偏移",-100]]}
        apply={(v,k)=>{if(!["soft","light"].includes(k))x.showMask(null);update(v,k)}}/>
      <Tick checked={x.mask===overlay} onClick={()=>x.showMask(x.mask===overlay?null:overlay)}>显示所选色彩范围</Tick>
    </div>
  </Section>
}
export function Selective({x}){
  const p=x.item?.params.selective||{}
  const [ink,setInk]=useState(0)
  function apply(values,key,label){
    x.edit({selective:{...p,[ink]:{...p[ink],...values}}},"inks"+ink+key,"可选颜色 · "+inkNames[ink]+label)
  }
  return <Section title="可选颜色" reset={()=>x.edit({selective:null})}>
    <div className="controls-card">
      <div className="swatches row">{swatches.map((color,i)=><button key={i} className={i===ink?"chosen":""} style={{backgroundColor:color}} title={inkNames[i]} onClick={()=>setInk(i)}/>)}</div>
      <Segments value={!!p.absolute} change={absolute=>x.edit({selective:{...p,absolute}})} options={[[false,"相对"],[true,"绝对"]]}/>
      <Controls values={p[ink]||{}} rows={[["c","青色",-100],["m","洋红",-100],["y","黄色",-100],["k","黑色",-100]]} apply={apply}/>
    </div>
  </Section>
}
export function Calibration({values,edit}){
  const p=values.calibration||{}
  return <Section title="校准" reset={()=>edit({calibration:null})}>
    {["红原色","绿原色","蓝原色"].map((label,i)=>{
      const ch="rgb"[i]
      return <div key={ch} className="controls-card">
        <h4>{label}</h4>
        <Controls values={p[ch]||{}} rows={[["h","色相",-100],["s","饱和度",-100]]} apply={(v,k,title)=>{
          edit({calibration:{...p,[ch]:{...p[ch],...v}}},"cal"+ch+k,label+" · "+title)
        }}/>
      </div>
    })}
  </Section>
}

export function LevelButton({x}){
  const [busy,setBusy]=useState(false)
  const {item}=x
  return <Button className="outline full" icon={MagicWand} disabled={busy||!item} onClick={()=>x.run(async()=>{
    setBusy(true)
    try{
      const angle=await call("level",{path:item.path,modified:item.modified,params:item.params})
      if(item.id!==x.lib.state.current.active)return
      if(angle==null)return x.notify("未找到足够清晰的水平线或垂直线，请手动调整")
      x.edit({angle},null,"自动水平矫正");x.notify("已校正 "+angle.toFixed(1)+"°")
    }finally{setBusy(false)}
  })}>{busy?"正在分析方向":"自动水平矫正"}</Button>
}
export function Geometry({x}){
  const p=x.item?.params||{}
  return <>
    <Group title="镜头调整" rows={[["lens","畸变矫正",-100]]} values={p} apply={x.edit}
      extra={<Button title="切换镜头矫正 · Ctrl + Shift + R" className="icon small" icon={MagicWand} active={!!p.lens} onClick={x.lensCorrection}/>}/>
    <Group title="透视矫正" rows={perspectiveRows} values={p} apply={x.edit}>
      <LevelButton x={x}/>
    </Group>
  </>
}

export function UniformDialog({x}){
  const {item,doc,sel,close,lib,notify}=x
  const [strength,setStrength]=useState(68)
  const [range,setRange]=useState(sel.chosen.length>1?"selection":"all")
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState("")
  const targets=doc.items.filter(v=>!v.offline&&v.id!==item.id&&(range==="all"||range==="selection"&&sel.selected.has(v.id)||range==="visible"&&sel.visible.includes(v)))
  async function apply(){
    if(!targets.length||busy)return
    setBusy(true)
    try {
      const result=await call("toneSample",{path:item.path,params:item.params,modified:item.modified})
      const unify={...result,amount:strength}
      lib.amend(targets.map(r=>r.id),v=>({...v,params:{...v.params,unify},edited:true,done:false}),"多图色彩统一")
      close()
      notify("已统一 "+targets.length+" 张照片的色彩")
    }catch(e){setError(e.message);setBusy(false)}
  }
  return <Dialog title="多图色彩统一" close={busy?null:close}>
    <div className="dialog-body">
      <div className="dialog-photo"><img src={x.photo.after||item.thumb} alt=""/><div><strong>{item.name}</strong>
        <p>以当前照片的明暗与色彩分布为参考，保留其他照片已有的调整。创意图层不参与匹配。</p></div></div>
      <label className="field">应用范围<select value={range} disabled={busy} onChange={e=>setRange(e.target.value)}>
        <option value="all">其他全部照片</option><option value="visible">其他筛选结果</option>
        {sel.chosen.length>1&&<option value="selection">其他选中照片</option>}
      </select></label>
      <Range label="统一程度" value={strength} start={68} onChange={setStrength} disabled={busy} format="percent"/>
      <p className="hint">跳过缺失或已更改的原片。可以在每张照片的调色栏单独微调或移除。</p>
      {busy&&<Busy>分析参考照片</Busy>}{error&&<span className="failure">{error}</span>}
    </div>
    <footer><Button onClick={close} disabled={busy}>取消</Button><Button className="primary" disabled={busy||!targets.length||!strength} onClick={apply}>统一 {targets.length} 张</Button></footer>
  </Dialog>
}

export function UniformSettings({x}){
  const p=x.item?.params.unify
  if(!p)return null
  return <Section title="多图色彩统一" reset={()=>x.edit({unify:null})}><div className="controls-card">
    <div className="ref-item row"><img src={p.thumb} alt=""/><span className="ellipsis">{p.name}</span></div>
    <Range label="统一程度" value={p.amount} start={68} onChange={amount=>x.edit({unify:{...p,amount}},"unify")} format="percent"/>
  </div></Section>
}
