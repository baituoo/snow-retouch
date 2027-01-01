import React,{useState,useRef,useEffect,useLayoutEffect} from "react"
import {Button,Range,Section} from "./shared"
import tones from "../app/skin_tones.json"
import hairTones from "../app/hair_tones.json"
import {Eye,EyeSlash,CaretRight,CaretLeft,CaretDown,Question,ArrowCounterClockwise,Prohibit,Check} from "@phosphor-icons/react"

export function Toggle({label,value,onChange}) {
  return <button type="button" aria-label={label} role="switch" aria-checked={!!value} className="toggle row" onClick={()=>onChange(!value)}>
    {label}<span className="fill"/><i/></button>
}
import {nested,parentOf} from "./parameters"
function Field({row,values,apply,extra}){
  const [key,label,min,max,type,format,start=0]=row
  if(type==="hairChoice"){
    const current=hairTones.find(r=>r[0]===values[key])||hairTones[0]
    return <label data-key={key} className="row hair-choice">{label}<span className="fill"/>
      <i style={{background:current[3]}}/>
      <select className="dark-select" aria-label={label} value={current[0]} onChange={e=>{
        const [hairDye,name,hairDyeAmount]=hairTones.find(r=>r[0]===Number(e.target.value))
        apply({hairDye,hairDyeAmount},null,"发色 · "+name)
      }}>
        {hairTones.map(([code,name])=><option key={code} value={code}>{name}</option>)}
      </select>
    </label>
  }
  if(type==="skinChoice"){
    const current=values[key]||0
    return <div data-key={key} className="skin-choices">
      <div className="row">{label}<div className="fill"/>{current?String(current).padStart(2,"0"):"无"}</div>
      <div role="group" aria-label="肤色色号">
        {[[0,"transparent",0],...tones].map(([tone,color,amount])=>{
          const name=tone?"肤色 "+String(tone).padStart(2,"0"):"无肤色效果"
          return <button key={tone} title={name} aria-label={name} aria-pressed={tone===current}
            style={{background:color}} onClick={()=>apply({skinTone:tone,skinAmount:amount},null,name)}>
            {tone===0&&<Prohibit size={15}/>}</button>
        })}
      </div>
    </div>
  }
  return <div data-key={key}>{type==="toggle"?<Toggle label={label} value={values[key]??start} onChange={v=>apply({[key]:v?100:0},key,label)}/>:
    <Range {...{label,min,max,type,format,start,extra}} disabled={key==="skinAmount"&&!values.skinTone||key==="hairDyeAmount"&&!values.hairDye} value={values[key]} onChange={v=>apply({[key]:v},key,label)}
      badge={["sweat","noseMarks","jawFix"].includes(key)} hint={key==="dodge"?"提亮眼下暗部，祛眼袋可单独保留卧蚕。":key==="jawFix"?"轮廓塑形调整轮廓和嘴部位置，光影矫正调整下巴和嘴周的明暗。":null}/>}</div>
}
export function NestedControl({row,rows,values,apply,details}){
  const [expanded,expand]=useState(!details&&row[0]!=="beard")
  const [key,label]=row
  const disabled=!details&&!values[key]
  const toggle=<button className="sub-control-caret" title={(expanded?"收起":"展开")+label} aria-expanded={expanded} onClick={()=>expand(!expanded)}><CaretDown weight="fill" size={8}/></button>
  return <div role="group" aria-label={label} className={"compound-control "+(expanded?"visible":"")}>
    <Field {...{row,values,apply}} extra={toggle}/>
    {expanded&&<fieldset aria-label={label+"细分调节"} disabled={disabled} title={disabled?"先调高「"+label+"」":""}>
      {(details||rows.filter(r=>nested[key].includes(r[0]))).map(r=><Field key={r[0]} row={r} {...{values,apply}}/>)}
    </fieldset>}
  </div>
}
export function Controls({rows,values,apply,independent=false}) {
  return rows.map(row=>!independent&&parentOf[row[0]]?null:!independent&&nested[row[0]]?
    <NestedControl key={row[0]} {...{row,rows,values,apply}}/>:<Field key={row[0]} {...{row,values,apply}}/>)
}
export function Group({title,rows,values,apply,sub,open=true,extra,children,Content=Controls,before,cards}){
  const [muted,setMuted]=useState(null)
  const from=()=>Object.fromEntries(rows.map(([key])=>[key,values[key]]))
  const zeros=()=>Object.fromEntries(rows.map(([key,,,,,,start])=>[key,start??0]))
  const modified=rows.some(([key,,,,,,start])=>values[key]!=null&&values[key]!== (start??0))
  function reset(){setMuted(null);apply(zeros(),null,"重置"+title)}
  function flip(){
    if(muted){apply(muted,null,"启用"+title);setMuted(null)}
    else{setMuted(from());apply(zeros(),null,"停用"+title)}
  }
  useEffect(()=>{if(modified&&muted)setMuted(null)},[modified])
  return <Section title={title} open={open} reset={modified||muted?reset:null} extra={<>
    {extra}
    <Button title={(muted?"启用":"停用")+title} className="icon small" icon={Prohibit} active={!!muted} disabled={!modified&&!muted} onClick={flip}/>
  </>}>
    {cards?cards((a,b,c)=>{setMuted(null);apply(a,b,c)}):<div className="controls-card">
      {before}
      {sub&&<h4>{sub}</h4>}
      <Content values={values} rows={rows} apply={(a,b,c)=>{setMuted(null);apply(a,b,c)}}/>
      {children}
    </div>}
  </Section>
}
export function MaskToggle({x,name}){
  const active=x.mask===name
  return <Button className="icon small" title={active?"隐藏蒙版":"查看蒙版"} icon={active?EyeSlash:Eye} active={active} onClick={()=>x.showMask(active?null:name)}/>
}
export function NavTabs({list,active,go}){
  const track=useRef()
  const [edges,setEdges]=useState(0)
  const names=list?.join("\n")
  const update=()=>{
    const t=track.current
    if(!t)return
    setEdges((t.scrollLeft>1?1:0)|(t.scrollLeft+t.clientWidth<t.scrollWidth-1?2:0))
  }
  useLayoutEffect(()=>{
    const t=track.current
    if(!t)return
    let width=t.parentElement.clientWidth
    function measure(){
      // Let the last page start at a complete label even at half width.
      const children=[...t.children],last=children.at(-1)
      if(!last)return
      const end=last.offsetLeft+last.offsetWidth
      const start=children.find(el=>end-el.offsetLeft<=t.clientWidth)
      t.style.paddingRight=(start?.offsetLeft?Math.max(0,t.clientWidth-end+start.offsetLeft):0)+"px"
      // Keep the selected label visible when snapping the window. Showing
      // the back arrow also resizes the track and must not undo a page turn.
      const next=t.parentElement.clientWidth
      if(next!==width){
        width=next
        const node=t.querySelector(".chosen")
        if(node&&(node.offsetLeft<t.scrollLeft-1||node.offsetLeft+node.offsetWidth>t.clientWidth+t.scrollLeft+1)){
          t.scrollTo({left:node.offsetLeft,behavior:"instant"})
        }
      }
      update()
    }
    const resize=new ResizeObserver(measure)
    resize.observe(t,{box:"border-box"})
    measure()
    return ()=>resize.disconnect()
  },[names])
  useEffect(()=>{
    const t=track.current,node=t?.querySelector(".chosen")
    if(node&&(node.offsetLeft<t.scrollLeft-1||node.offsetLeft+node.offsetWidth>t.clientWidth+t.scrollLeft+1)){
      t.scrollLeft=node.offsetLeft
    }
  },[active,names])
  function page(dir){
    const t=track.current,all=[...t.children]
    const node=dir<0?all.find(b=>b.offsetLeft>=t.scrollLeft-t.clientWidth-1)
      :all.find(b=>b.offsetLeft+b.offsetWidth>t.scrollLeft+t.clientWidth+1)
    t.scrollLeft=node?.offsetLeft??(dir<0?0:t.scrollWidth)
  }
  if(!list?.length)return null
  return <div className="nav-tabs row">
    {!!(edges&1)&&<Button icon={CaretLeft} className="icon small" title="前面的分组" onClick={()=>page(-1)}/>}
    <div className="tabs row" ref={track} onScroll={update} onWheel={e=>{if(e.deltaY)track.current.scrollLeft+=e.deltaY}}>
      {list.map(name=><button key={name} className={name===active?"chosen":""} onClick={()=>go(name)}>{name}</button>)}
    </div>
    <Button icon={CaretRight} className="icon small" title="更多分组" disabled={!(edges&2)}
      style={{visibility:edges&2?"visible":"hidden"}} onClick={()=>page(1)}/>
  </div>
}
export function Segments({value,change,options,adjusted}){
  return <div className="segments">{options.map(([id,name])=><button key={id} className={id===value?"chosen":""}
    aria-pressed={id===value} data-adjusted={adjusted?.(id)} onClick={()=>change(id)}>{name}</button>)}</div>
}
export function ColorWell({value,change,label="颜色"}) {
  return <label className="color-input row"><span>{label}</span><span className="fill"/><small>{value}</small><input type="color" aria-label={label} value={value} onChange={e=>change(e.target.value)}/></label>
}
