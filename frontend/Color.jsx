import React,{useState,useRef,useEffect} from "react"
import {Eyedropper,Prohibit,Check,ImageSquare,X,ArrowCounterClockwise,Plus,Trash,Eye} from "@phosphor-icons/react"
import {Button,Range,Section,Histogram} from "./shared"
import {Controls,Group,Segments,Toggle,MaskToggle} from "./Controls"
import {zoneOptions,orderedMasks,zoneValue,zoneLabel,changeZone} from "./zones"
import {toggleMeter} from "./presetLogic"
import {hasEdits} from "./effects"
import {colorRows} from "./parameters"
import {ColorEditor,Selective,Calibration,Geometry,UniformSettings} from "./AdvancedColor"
import {LookControl,LookPicker,ColorLinks} from "./LookControls"
import {Filters} from "./PresetControls"
import {pointPath} from "./pointCurve"
import {PostPanel} from "./PostPanel"

const hues=["#e86455","#f0a156","#f5db66","#70bd72","#43c4b1","#5191ec","#a480ea","#e462a6"]
const hueText=["红","橙","黄","绿","青","蓝","紫","洋红"]
const channels=[["rgb","RGB","#eee"],["lum","亮度","#bdbdbd"],["r","红","#ef665e"],["g","绿","#61bf6a"],["b","蓝","#5390ef"]]
const identity=[[0,0],[255,255]]
export function Reference({x,local=false}) {
  const p=local?x.local.row?.values||{}:x.item?.params||{}
  const apply=local?x.local.update:x.edit
  return <div className="reference">
    {p.reference?<><div className="ref-item row"><button className="row" onClick={()=>x.reference(local)}>{p.referenceThumb?<img src={p.referenceThumb} alt=""/>:<ImageSquare size={18}/>}<span className="ellipsis">{p.referenceName||"已保存的参考色彩"}</span></button>
      <Button className="icon small" icon={X} title="移除参考图" onClick={()=>apply({reference:null,referenceName:null,referenceThumb:null,match:0})}/></div>
      <Range label="匹配程度" format="percent" value={p.match} onChange={match=>apply({match},"match")}/></>:
      <Button className="outline full dashed" icon={ImageSquare} onClick={()=>x.reference(local)}>选择参考图</Button>}
  </div>
}

export function Looks({x,view}){
  if(view==="滤镜")return <Filters x={x}/>
  if(view==="AI 追色")return <Section title="AI 追色" name="参考图追色"><div className="controls-card">
      <Reference x={x}/>
      <Button className="outline full" onClick={()=>x.panel("local","match")}>局部追色</Button>
    </div></Section>
  return <LookPicker x={x}/>
}

function HSL({p,edit,x}) {
  const [channel,change]=useState(0)
  const edited=useRef(null)
  useEffect(()=>{
    if(edited.current===p.hsl||p.hsl?.[channel]?.some(Boolean))return
    const i=hues.findIndex((_,id)=>p.hsl?.[id]?.some(Boolean))
    if(i>=0)change(i)
  },[p.hsl])
  useEffect(()=>{if(x.jump?.section?.startsWith("hue-"))change(+x.jump.section.slice(4))},[x.jump])
  const data=p.hsl?.[channel]||[0,0,0]
  function update(i,v){
    const next=[...data];next[i]=v
    edited.current={...p.hsl,[channel]:next}
    edit({hsl:edited.current},"hsl"+channel+i,"HSL · "+hueText[channel]+"色")
  }
  return <Section title="HSL" reset={()=>edit({hsl:null})}
    extra={<Button className="icon small" icon={Eyedropper} active={x.tool==="hslPick"} title="HSL 吸管" onClick={()=>x.chooseTool(x.tool==="hslPick"?"pan":"hslPick")}/>}>
    <div className="controls-card">
    <div className="swatches row">{hues.map((color,i)=><button key={i} className={i===channel?"chosen":""} style={{backgroundColor:color}}
      aria-label={hueText[i]+"色"} aria-pressed={i===channel} data-adjusted={!!p.hsl?.[i]?.some(Boolean)}
      title={hueText[i]+"色"} onClick={()=>change(i)}/>)}</div>
    {["色相","饱和度","明度"].map((label,i)=><Range key={label} label={label} min={-100} value={data[i]} onChange={v=>update(i,v)}/>)}
  </div></Section>
}
const clip=(n,min=0,max=255)=>Math.min(max,Math.max(min,Math.round(n)))
function CurveSplits({p,edit}){
  const values=p.curveRanges||[25,50,75]
  return <div className="curve-splits"><span>分区</span>{values.map((v,i)=><input type="number" key={i} aria-label={["暗调阈值","中间调阈值","亮调阈值"][i]}
    min={(values[i-1]??0)+1} max={(values[i+1]??100)-1} value={v} onChange={e=>{
      const next=values.slice()
      next[i]=clip(Math.round(+e.target.value),(values[i-1]??0)+1,(values[i+1]??100)-1)
      edit({curveRanges:next},"curveRanges"+i,"曲线分区")
    }}/>)}</div>
}
function Curves({x,p,edit}){
  const adjusted=code=>code==="param"?Object.values(p.paramCurve||{}).some(Boolean)||!!p.curveRanges?.some((n,i)=>n!==(i+1)*25):
    !!p.curves?.[code]?.some(([u,v],i,points)=>u!==v||!i&&u!==0||i===points.length-1&&u!==255)
  const first=()=>channels.find(([code])=>adjusted(code))?.[0]||(adjusted("param")?"param":"rgb")
  const [channel,set]=useState(first)
  const [selected,select]=useState(0)
  const drag=useRef(-1)
  const edited=useRef(null)
  const points=p.curves?.[channel]||identity
  const color=channels.find(ch=>ch[0]===channel)?.[2]||"#ddd"
  useEffect(()=>{
    if(drag.current>=0||p.curves&&p.curves===edited.current)return
    if(!adjusted(channel)&&channel!=="param")set(first())
    if(!points[selected])select(0)
  },[p.curves,p.paramCurve])
  useEffect(()=>{
    if(x.jump?.section?.startsWith("curve-"))set(["param","rgb","lum","r","g","b"][+x.jump.section.slice(6)-1])
  },[x.jump])
  function update(next){
    edited.current={...p.curves,[channel]:next}
    edit({curves:edited.current},"curves"+channel,"曲线 · "+channel.toUpperCase())
  }
  function locate(e){
    const rect=e.currentTarget.getBoundingClientRect()
    return [clip(255*(e.clientX-rect.left)/rect.width),clip(255-255*(e.clientY-rect.top)/rect.height)]
  }
  function move(i,u,v){
    if(!points[i])return
    const list=[...points]
    list[i]=[clip(u,(points[i-1]?.[0]??-1)+1,(points[i+1]?.[0]??256)-1),clip(v)]
    update(list)
  }
  function remove(i){
    if(i<1||i>=points.length-1)return
    update(points.filter((_,n)=>n!==i));select(0)
  }
  function start(e){
    const [u,v]=locate(e)
    let i=points.findIndex(pt=>Math.abs(pt[0]-u)<9)
    if(e.button===2){remove(i);return}
    if(i===-1&&points.length<16){
      const result=[...points,[u,v]].sort((a,b)=>a[0]-b[0])
      i=result.findIndex(pt=>pt[0]===u);update(result)
    }
    if(i<0)return
    e.currentTarget.setPointerCapture(e.pointerId);drag.current=i;select(i)
  }
  const point=points[selected]||points[0]
  return <Section title="曲线" name="curves" reset={()=>edit({curves:null,paramCurve:null,curveRanges:null})}>
    <div className="controls-card">
      <Segments options={[["param","参数"],...channels]} value={channel} change={n=>{set(n);select(0)}} adjusted={adjusted}/>
      {channel==="param"?<><Controls values={p.paramCurve||{}} rows={["高光","亮调","暗调","阴影"].map((label,i)=>[String(i),label,-100])}
        apply={(v,key)=>edit({paramCurve:{...p.paramCurve,...v}},"param"+key,"参数曲线")}/><CurveSplits p={p} edit={edit}/></>:<>
        <div className="curve-editor">
          <svg viewBox="0 0 255 255" preserveAspectRatio="none" aria-label="曲线控制点" tabIndex={0}
            onKeyDown={e=>{
              const [u,v]=point
              if(!["ArrowLeft","ArrowRight","ArrowUp","ArrowDown","Delete","Backspace"].includes(e.key))return
              e.preventDefault();e.stopPropagation()
              if(["Delete","Backspace"].includes(e.key))remove(selected)
              else move(selected,u+(e.key==="ArrowLeft"?-1:e.key==="ArrowRight"?1:0),v+(e.key==="ArrowUp"?1:e.key==="ArrowDown"?-1:0))
            }} onContextMenu={e=>e.preventDefault()} onPointerDown={start}
            onPointerMove={e=>{if(drag.current>=0)move(drag.current,...locate(e))}}
            onLostPointerCapture={()=>drag.current=-1} onPointerUp={()=>drag.current=-1}>
            <Histogram values={x.photo.hist} inline/>
            <path d="M0 255L255 0" stroke="#ffffff52" strokeDasharray="5 5" fill="none"/>
            <path d={pointPath(points)} stroke={color} fill="none" strokeWidth="1.8" strokeLinejoin="round"/>
            {points.map(([u,v],i)=><circle key={i} cx={u} cy={255-v} r="5" stroke={color} strokeWidth="2" fill={selected===i?color:"#242424"}/>)}
          </svg>
        </div>
        <div className="row"><small>输入 {point[0]}　输出 {point[1]}</small><div className="fill"/><Button icon={Trash} className="icon small" title="移除控制点" disabled={!selected||selected>=points.length-1} onClick={()=>remove(selected)}/></div>
      </>}
    </div>
  </Section>
}

function Levels({p,edit}){
  const [channel,set]=useState("rgb")
  const data=p.levels?.[channel]||{}
  return <Section title="色阶" reset={()=>edit({levels:null})}>
    <div className="controls-card"><Segments value={channel} change={set} options={channels.filter(row=>row[0]!=="lum")}/>
      <Controls values={data} rows={[["black","黑场",0,(data.white??255)-1],["gamma","中间调",10,300,"","ev",100],["white","白场",(data.black||0)+1,255,"","",255]]} apply={(v,key)=>edit({levels:{...p.levels,[channel]:{...data,...v}}},"levels"+channel+key,"色阶")}/>
    </div>
  </Section>
}
function Grading({p,edit}){
  const [zone,set]=useState("mid")
  const values=p.grade?.[zone]||{}
  return <Section title="颜色分级" reset={()=>edit({grade:null})}><div className="controls-card">
    <Segments value={zone} change={set} options={[["shadow","阴影"],["mid","中间调"],["high","高光"],["all","全局"]]}/>
    <div className="tonal-disc" onPointerDown={e=>{
      e.currentTarget.setPointerCapture(e.pointerId);adjust(e)
    }} onPointerMove={e=>{if(e.buttons===1&&e.currentTarget.hasPointerCapture(e.pointerId))adjust(e)}}>
      <i style={{left:50+.5*(values.s||0)*Math.cos((values.h||0)*Math.PI/180)+"%",top:50+.5*(values.s||0)*Math.sin((values.h||0)*Math.PI/180)+"%"}}/>
    </div>
    <Controls rows={[["h","色相",0,360],["s","饱和度"],["l","明度",-100]]} values={values} apply={apply}/>
    <Controls rows={[["blend","混合",0,100,"","",50],["balance","平衡",-100]]} values={p.grade||{}} apply={(v,k)=>edit({grade:{...p.grade,...v}},"grade"+k,"颜色分级")}/>
  </div></Section>
  function apply(v,key){edit({grade:{...p.grade,[zone]:{...values,...v}}},"grade"+zone+key,"颜色分级")}
  function adjust(e){
    const r=e.currentTarget.getBoundingClientRect(),x=e.clientX-r.left-r.width/2,y=e.clientY-r.top-r.height/2
    apply({h:Math.round((Math.atan2(y,x)*180/Math.PI+360)%360),s:clip(200*Math.hypot(x,y)/r.width,0,100)},"wheel")
  }
}

function editZone(x,kind,changes,key,title){
  if(x.mask&&!(x.mask==="colors:"+kind&&["colorEditorsoft","colorEditorlight","colorEditorsample"].includes(key)))x.showMask(null)
  x.edit(old=>changeZone(old,kind,changes),key?"tone-"+kind+"-"+key:null,
    zoneLabel(x.item?.params||{},kind)+" · "+(title||"分区调色"))
}

export function ZoneBar({x}){
  const zone=x.colorZone,values=x.item?.params||{}
  const p=zoneValue(values,zone)
  const name=zoneLabel(values,zone),masks=orderedMasks(values)
  return <div className="tone-scopes" data-zone={zone}>
    <div className="segments" role="group" aria-label="调色范围">
      {zoneOptions.map(([k,n])=>{
        const part=values.toneZones?.[k]
        return <button key={k} className={k===zone?"chosen":""} aria-label={n+"调色"} aria-pressed={k===zone}
          onClick={()=>{if(k!==zone)x.panel("color",null,k)}}>{n}
          {part&&(hasEdits(part)||part.lookMix<100)&&<i className={part.active===false?"off":""}/>}</button>
      })}
    </div>
    {!!values.toneLayers?.length&&<div className="mask-choice row">
      <select className="dark-select" aria-label="预设蒙版" value={zone} onChange={e=>x.panel("color",null,e.target.value)}>
        <option value="all">全图 · {masks.length} 个蒙版</option>
        {masks.map(({id,name,ai,values:v})=><option key={id} value={id}>{name}{ai?" · AI":""}{v.active===false?" · 已暂停":""}</option>)}
      </select>
      <Button className="small-settings" onClick={()=>x.panel("local","预设蒙版")}>蒙版列表</Button>
    </div>}
    {zone!=="all"&&<div className="zone-actions row">
      <Toggle label={name+"调色效果"} value={p.active!==false} onChange={active=>editZone(x,zone,{active},null,active?"启用调色":"暂停调色")}/>
      <MaskToggle x={x} name={zone}/>
      <Button icon={ArrowCounterClockwise} title={"重置"+name+"调色"} className="icon small" disabled={!Object.keys(p).length} onClick={()=>editZone(x,zone,null,null,"重置调色")}/>
    </div>}
  </div>
}

export function Color({x,post=false,region=null}){
  const global=x.item?.params||{}
  if(post)return <PostPanel x={x}>{(p,edit)=><>
    <Levels p={p} edit={edit}/>
    <Curves x={x} p={p} edit={edit}/>
    <HSL p={p} edit={edit} x={x}/>
    <Grading p={p} edit={edit}/>
  </>}</PostPanel>
  const zone=region?.id||x.colorZone,local=!!region||zone!=="all"
  const p=region?region.row?.values||{}:zoneValue(global,zone)
  const edit=region?region.update:local?(...args)=>editZone(x,zone,...args):x.edit
  const group=i=><Group title={colorRows[i][0]} rows={colorRows[i][1]} values={p} apply={edit}/>
  const filter=global.style&&global.style!=="none"&&(global.strength??100)>0
  return <fieldset className="tone-body" disabled={local&&p.active===false}>
    {!local&&<>
      {!!p.auto&&<div className="tone-intro"><Range label="校准程度" value={p.auto} onChange={auto=>edit({auto},"auto")}/></div>}
      <UniformSettings x={x}/>
      <LookControl x={x}/>
      <ColorLinks x={x}/>
    </>}
    <Group title="白平衡" rows={colorRows[0][1]} values={p} apply={edit} extra={!local&&<Button title="白平衡吸管 · I" className="icon small" icon={Eyedropper} active={x.tool==="pickWhite"} onClick={()=>x.chooseTool(x.tool==="pickWhite"?"pan":"pickWhite")}/>}>
      {!local&&<Toggle label="自动白平衡" value={!!p.awb} onChange={awb=>edit(toggleMeter(p,"awb",awb),null,"自动白平衡")}/>}
      {!local&&p.wbSample&&<Button className="outline full" onClick={()=>edit({wbSample:null})}>清除取样</Button>}
    </Group>
    <Group title="影调" rows={colorRows[1][1]} values={p} apply={edit}>
      {!local&&<Toggle label="AI 校准曝光" value={!!p.autoExposure} onChange={v=>edit(toggleMeter(p,"autoExposure",v),null,"AI 校准曝光")}/>}
    </Group>
    {local&&["subject","background"].includes(zone)&&filter&&<Group title="滤镜" rows={[["lookMix","滤镜保留",0,100,"","percent",100]]} values={p} apply={edit}/>}
    <Levels p={p} edit={edit}/><Curves x={x} p={p} edit={edit}/><HSL p={p} edit={edit} x={x}/>
    <ColorEditor x={{...x,item:{...x.item,params:p},edit}} overlay={local?"colors:"+zone:"colors"}/>
    <Grading p={p} edit={edit}/>
    <Selective x={{...x,item:{...x.item,params:p},edit}}/>
    {group(2)}{!local&&<>{group(3)}<Geometry x={x}/></>}
    <Calibration values={p} edit={edit}/>{!local&&group(4)}
  </fieldset>
}
