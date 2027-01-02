import {histogramColors,histogramPaths} from "./histogram"
import React, {useRef, useEffect, useState, useMemo} from "react"
import {CaretDown, ArrowCounterClockwise, Check, X, CircleNotch,Question} from "@phosphor-icons/react"

export {PERSON,GROUPS,LOOKS,syncParams,TRANSFER} from "./parameters"

export function Button({icon:Icon, title, active, className="", children, ...props}) {
  return <button type="button" title={title} aria-label={title || undefined} className={"btn " + className + (active ? " active" : "")} {...props}>
    {Icon && <Icon size={18}/>} {children}
  </button>
}

export function Busy({children}) {
  return <span className="busy"><CircleNotch className="spin" size={16} />{children}</span>
}

export function Range({label, value, min=0, max=100, start=0, onChange, type="", format, disabled=false,extra,badge,hint,accessibleLabel}) {
  const val = value ?? start
  const [editing, setEditing] = useState(false)
  const [temp,setTemp] = useState("")
  const unit=format==="ev"?100:format==="tenths"?10:1
  const number=unit===1?val:(val/unit).toFixed(unit===10?1:2)
  const display = String(min<0 && val>0 ? "+" : "") + number + (format === "percent" ? "%" : "")
  function commit() {
    setEditing(false)
    if (temp.trim()==="" || !Number.isFinite(Number(temp))) return
    onChange(Math.min(max,Math.max(min,Math.round(Number(temp) * unit))))
  }
  const pos = n => 100*(n-min)/(max-min)
  const from = pos(Math.min(Math.max(min,0),val))
  const until = pos(Math.max(Math.max(min,0),val))
  return <div className={"slider-row "+type+(extra?" has-caret":"")} onDoubleClick={e=>{if (!disabled && !e.target.closest("input,button,fieldset:disabled")) onChange(start)}}>
    <span className="slider-label" title={label}>{label}{badge&&<small className="new-mark">New</small>}
      {hint&&<i title={hint}><Question size={13}/></i>}</span>{extra}
    <input aria-label={accessibleLabel||label} disabled={disabled} value={val} min={min} max={max} type="range"
      onDoubleClick={()=>onChange(start)} onChange={e=>onChange(Number(e.target.value))}
      onKeyDown={e=>{if(e.shiftKey&&["ArrowUp","ArrowDown"].includes(e.key)){
        e.stopPropagation();e.preventDefault();onChange(Math.min(max,Math.max(min,val+(e.key==="ArrowUp"?10:-10))))
      }}}
      style={{"--a":from+"%", "--b":until+"%", "--mid":pos(0)+"%"}}/>
    {editing ? <input type="text" aria-label={(accessibleLabel||label)+"数值"} className="edit-number" value={temp} autoFocus onFocus={e=>e.target.select()}
        onChange={e=>setTemp(e.target.value)} onBlur={commit}
        onKeyDown={e=>{if(e.key==="Enter")e.target.blur(); if(e.key==="Escape")setEditing(false)}}/>
      : <button className="number" title="点击编辑数值，双击滑杆复位" disabled={disabled} onClick={()=>{setTemp(String(number));setEditing(true)}}>{display}</button>}
  </div>
}

export function Section({title, children, reset, open=true, extra, name}) {
  const [visible,setVisible] = useState(open)
  return <section className="section" data-section={name||title}>
    <div className="section-head">
      <button className="section-title" aria-expanded={visible} onClick={()=>setVisible(!visible)}>
        <CaretDown size={11} weight="fill" className={!visible ? "fold":""}/>{title}{title==="全身美型"&&<Question size={13} aria-hidden="true" title="按识别到的身体部位启用调节。点击链条可单独调节左右两侧。"/>}{["祛除瑕疵","面部重塑","全身美型"].includes(title)&&<small className="new-mark">New</small>}
        {title==="背景调整"&&<small className="new-mark">New</small>}
      </button>
      {extra}
      {reset && <Button className="icon small" title={"重置"+title} icon={ArrowCounterClockwise} onClick={reset}/>}
    </div>
    {visible && <div className="section-content">{children}</div>}
  </section>
}

export function Dialog({title, children, close, className=""}) {
  const element = useRef(null)
  useEffect(()=>{
    const node = element.current
    node.showModal()
    return ()=>node.close()
  },[])
  return <dialog ref={element} aria-label={title} className={className} onCancel={e=>{e.preventDefault();close?.()}}
    onMouseDown={e=>{if(e.target===element.current){
      const r=e.target.getBoundingClientRect()
      if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)close?.()
    }}}>
    <header><h2>{title}</h2>{close && <Button icon={X} title="关闭" className="icon" onClick={close}/>}</header>
    {children}
  </dialog>
}

export function Tick({checked, onClick, children,disabled=false}) {
  return <button type="button" className="tick" role="checkbox" aria-checked={checked} onClick={onClick} disabled={disabled}>
    <span>{checked && <Check size={12} weight="bold"/>}</span>{children}
  </button>
}

export function Histogram({values,inline=false}) {
  const paths=useMemo(()=>histogramPaths(values),[values])
  const plots=paths.map((d,i)=><g key={i}>
      <path d={d+"V72H0Z"} fill={histogramColors[i]} fillOpacity={1/3}/>
      <path d={d} fill="none" stroke={histogramColors[i]} strokeWidth="1" strokeLinejoin="round" vectorEffect="non-scaling-stroke"/>
    </g>)
  if(inline)return <g transform={"scale(1 "+255/72+")"} pointerEvents="none" opacity=".62" aria-hidden="true">{plots}</g>
  return <svg className="histogram" viewBox="0 0 255 72" preserveAspectRatio="none" role="img" aria-label="当前照片 RGB 直方图">{plots}</svg>
}
