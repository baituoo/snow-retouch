import React,{useState,useEffect,useRef} from "react"
import {Check,Prohibit,ArrowCounterClockwise,Info,SlidersHorizontal} from "@phosphor-icons/react"
import {Section,Button,Range,Busy} from "./shared"
import {call} from "./bridge"
import recipes from "./recipes.json"
import {matching,scaled,filmNames} from "./presetLogic"
import {LOOKS} from "./parameters"

export function SkinChoices({x,values}){
  const list=recipes.skin
  const [mix,setMix]=useState(null)
  const isMix=mix&&Object.entries(scaled(list[mix.index].params,mix.amount)).every(([k,v])=>(values[k]??0)===v)
  const current=isMix?mix.index:matching(values,"skin")
  function apply(index,amount=100,drag=false){
    setMix({amount,index})
    x.faceEdit(scaled(list[index].params,amount),drag?"skin-amount":null,"皮肤质感 · "+list[index].name)
    x.showMask(null)
  }
  return <div className="face-options">
    <div className="row">质感选择</div>
    <div className="face-tiles">{list.map((row,i)=><button key={i} onClick={()=>apply(i)} aria-pressed={i===current}
      title={"皮肤质感 · "+row.name} className={i===current?"chosen":""}>{row.name}</button>)}</div>
    {current>0&&<Range label="皮肤质感程度" value={isMix?mix.amount:100} start={100} onChange={v=>apply(current,v,true)}/>}
  </div>
}

export function MakeupPalette({x,values}){
  const [category,select]=useState("lip")
  const rows=recipes[{lip:"lips",cheek:"cheeks",brow:"brows"}[category]]
  const amount=category+"Paint",swatch=category+"Swatch"
  const chosen=values[amount]?values[swatch]||rows[0][1]:null
  const set=(name,color,value)=>{x.faceEdit({[swatch]:color,[amount]:value},null,"妆容 · "+name);x.showMask(null)}
  return <div className="makeup-palette">
    <div className="segments">{[["lip","口红"],["cheek","腮红"],["brow","眉色"]].map(([id,name])=><button key={id} onClick={()=>select(id)} className={category===id?"chosen":""}>{name}</button>)}</div>
    <div className="makeup-chips">
      <button title="无着色" onClick={()=>set("无",null,0)} className={!chosen?"chosen":""}><Prohibit size={18}/></button>
      {rows.map(([name,color,value])=><button title={name+" "+color} key={name} style={{background:color}} className={color===chosen?"chosen":""} onClick={()=>set(name,color,value)}/>)}
    </div>
    <div className="row"><span>{rows.find(row=>row[1]===chosen)?.[0]||"无"}</span><span className="fill"/><small>{chosen||"选择妆容色号"}</small></div>
  </div>
}

export function Filters({x}){
  const p=x.item?.params||{}
  const [category,select]=useState(()=>Object.keys(recipes.looks).find(k=>recipes.looks[k].some(row=>row[0]===p.style))||"热门")
  const [thumbs,cache]=useState({})
  const [loading,wait]=useState(null)
  const [error,fail]=useState("")
  const [retry,again]=useState(0)
  const tabs=useRef()
  const label=filmNames.get(p.style)||LOOKS[p.style]||(p.style==="cube"&&p.cube?"自定义 LUT":"")
  const active=!!label
  const styles=recipes.looks[category]
  const source=x.item?.path+"|"+x.item?.modified
  useEffect(()=>{cache({})},[source])
  useEffect(()=>{
    if(!x.item||x.item.offline||!x.photo.ready)return
    let cancelled=false
    fail("")
    const missing=styles.filter(([code])=>!thumbs[code])
    if(missing.length){
      wait(category)
      call("filmTiles",{path:x.item.path,modified:x.item.modified,styles:missing.map(([id,,strength])=>[id,strength])})
        .then(images=>{if(!cancelled)cache(old=>({...old,...images}))})
        .catch(e=>{if(!cancelled)fail(e.message)}).finally(()=>{if(!cancelled)wait(null)})
    }else wait(null)
    return ()=>{cancelled=true}
  },[category,source,x.photo.ready,retry])
  useEffect(()=>{
    if(!filmNames.has(p.style)||styles.some(row=>row[0]===p.style))return
    const name=Object.keys(recipes.looks).find(k=>recipes.looks[k].some(row=>row[0]===p.style))
    if(name)select(name)
  },[p.style])
  useEffect(()=>{
    const node=tabs.current?.querySelector(".chosen")
    if(node)tabs.current.scrollLeft=node.offsetLeft-5
  },[category])
  const reset=()=>x.edit({style:"none",strength:0,cube:null},null,"移除滤镜")
  return <Section title="滤镜" name="滤镜" reset={active?reset:null} extra={<span className="film-sub">92 款 · 色彩拟合</span>}>
    <div className="controls-card film-card">
      <div ref={tabs} className="film-tabs row scroll" onWheel={e=>{e.currentTarget.scrollLeft+=e.deltaY}}>
        {Object.keys(recipes.looks).map(name=><button key={name} className={category===name?"chosen":""} onClick={()=>select(name)}>{name.replace("人像-","")}</button>)}
      </div>
      <div className="row film-info"><button className="row" title="移除当前滤镜" aria-pressed={!active} onClick={reset}><Prohibit size={14}/>无</button>
        <span className="fill"/>{loading?<Busy>生成预览</Busy>:<span>{label||"未使用滤镜"}</span>}
      </div>
      {error&&<button className="failure" onClick={()=>again(i=>i+1)}>{error} · 重试</button>}
      <div className="look-grid">{styles.map(([id,label,strength])=>
        <button key={id} className={p.style===id?"chosen":""} title={label+" · "+strength+"%"} onClick={()=>x.edit({style:id,strength,cube:null},null,"滤镜 · "+label)}>
          <span>{thumbs[id]&&<img alt="" src={thumbs[id]}/>}</span><em className="ellipsis">{label}</em>
        </button>)}
      </div>
      <Range label="滤镜程度" start={styles.find(([id])=>id===p.style)?.[2]??100} disabled={!active} value={active?p.strength??100:0} onChange={v=>x.edit({strength:v},"strength")}/>
    </div>
  </Section>
}
