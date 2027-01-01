import React,{useState,useEffect} from "react"
import {CaretRight,ArrowClockwise} from "@phosphor-icons/react"
import {Button,Range,Section,Busy} from "./shared"
import {call} from "./bridge"
import {filmNames,lookGroups,lookName,retuneAI,retuneCamera,applyLook,removeLook,basisText} from "./presetLogic"
import {LOOKS} from "./parameters"

export function LookPicker({x}){
  const item=x.item
  const p=item?.params||{}
  const [rows,setRows]=useState({})
  const [error,setError]=useState("")
  const [version,retry]=useState(0)
  useEffect(()=>{
    if(!item||item.offline)return
    let active=true
    setError("")
    setRows({})
    call("lookTiles",{path:item.path,modified:item.modified}).then(data=>{
      if(active)setRows(Object.fromEntries(data.map(r=>[r.key,r])))
    }).catch(e=>{if(active)setError(e.message)})
    return ()=>{active=false}
  },[item?.path,item?.modified,version])
  function pick(r){
    x.edit(old=>applyLook(old,r),null,(r.cameraNo?"相机模拟":"AI 色彩风格")+" · "+r.name)
    x.panel("color","AI 色彩")
  }
  const busy=!error&&!Object.keys(rows).length
  return <div className="look-catalog" aria-busy={busy}>
    {error&&<button className="look-retry row" onClick={()=>retry(n=>n+1)}><ArrowClockwise size={15}/>加载失败，点击重试</button>}
    {Object.entries(lookGroups).map(([group,list],index)=><section key={group}>
      <h4 className="row">{group}<span className="fill"/>
        {!index&&busy&&<Busy>生成预览</Busy>}
        {!index&&!busy&&!error&&<small>{rows["ai-1"]?basisText(rows["ai-1"]):""}</small>}
        {group==="相机模拟"&&<small title="默认开关来自原版操作记录，色彩响应由雪糕模拟">色彩模拟</small>}
      </h4>
      {list.map(item=>{
        const key=item.cameraNo?"camera-"+item.cameraNo:"ai-"+item.lookNo
        const r=rows[key]
        const chosen=item.cameraNo?p.cameraLook===item.cameraNo:p.aiLook===item.lookNo
        const note=item.cameraNo?["色彩模拟",item.awb&&"自动白平衡",item.autoExposure&&"自动曝光"].filter(Boolean).join(" · "):r&&basisText(r)
        return <button key={key} aria-label={item.name} data-look={key} className="look-tile row" aria-pressed={chosen} disabled={!r}
          title={note?item.name+" · "+note:item.name} onClick={()=>pick(r)}>
          <span>{r?.thumb&&<img alt="" src={r.thumb}/>}</span>
          <b className="ellipsis">{item.name}</b>
        </button>
      })}
    </section>)}
  </div>
}

export function LookControl({x}){
  const p=x.item?.params||{}
  const enabled=!!(p.aiLook||p.cameraLook)
  const reset=()=>x.edit(removeLook,null,"移除基础风格")
  return <Section title="AI 色彩" reset={enabled?reset:null} extra={p.cameraLook?<small className="film-sub">相机模拟</small>:null}>
    <div className="controls-card base-look">
      <button className="current-base row" aria-label="选择基础风格" title="打开色彩风格" onClick={()=>x.panel("looks","色彩风格")}>
        <span className="base-preview">{(x.photo.after||x.item?.thumb)&&<img alt="" src={x.photo.after||x.item?.thumb}/>}</span>
        <span className="ellipsis">{lookName(p)}</span><span className="fill"/><CaretRight size={13}/>
      </button>
      <Range label="程度" start={100} max={200} disabled={!enabled||!!p.aiLook&&!p.aiRange}
        value={p.cameraLook?p.cameraAmount??100:p.aiLook?p.aiAmount??100:0}
        onChange={n=>p.cameraLook?x.edit(old=>retuneCamera(old,n),"cameraAmount","相机风格程度"):x.edit(old=>retuneAI(old,n),"aiAmount","AI 色彩程度")}/>
    </div>
  </Section>
}

export function ColorLinks({x}){
  const p=x.item?.params||{}
  const name=filmNames.get(p.style)||LOOKS[p.style]||(p.style==="cube"?"自定义 LUT":"")
  return <>
    <Section title="配置文件" open={false} extra={<small className="film-sub">{p.cameraLook?"内置配置文件":"标准"}</small>}>
      <div className="controls-card profile-line row"><span>基础</span><span className="fill"/>{p.cameraLook?"内置配置文件":"标准"}</div>
    </Section>
    <Section title="滤镜" extra={name?<small className="film-sub">{name} · {p.strength??100}</small>:null}
      reset={name?()=>x.edit({style:"none",strength:0,cube:null},null,"移除滤镜"):null}>
      <button className="filter-link row" onClick={()=>x.panel("looks","滤镜")}>
        <span>{name||"无"}</span><span className="fill"/>前往 AI 色彩<CaretRight size={13}/>
      </button>
    </Section>
  </>
}
