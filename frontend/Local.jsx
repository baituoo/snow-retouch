import React,{useState,useRef,useLayoutEffect,useEffect} from "react"
import {
  X,Plus,Minus,Eye,EyeSlash,LinkSimple,SelectionBackground,SelectionPlus,CursorClick,
  CaretLeft,CaretRight,CaretDown,Trash,SlidersHorizontal,MagicWand,ImageSquare,Person,PawPrint,
  Users,PaintBrush,Eraser,Circle,Sun,Gradient,Palette,CopySimple,PencilSimple,Prohibit,Check,
  DotsThree,Selection,Hand,Info,ArrowCounterClockwise,ArrowsClockwise,Stack
} from "@phosphor-icons/react"
import {createPortal} from "react-dom"
import {Button,Range,Section,Tick,Histogram} from "./shared"
import {MaskToggle,Toggle,Segments} from "./Controls"
import {names,choices,common,faces,clothes,personText,stageTools,tools,smart,titles,label,family,codeMap,isReady} from "./localMasks"
import {Color,Reference} from "./Color"
import {readSaved,store,call} from "./bridge"

const symbols={smart:SelectionPlus,quick:MagicWand,free:Selection,brush:PaintBrush,linear:Gradient,
  radial:Circle,color:Palette,luma:Sun,subject:Person,pet:PawPrint,background:ImageSquare}
const keys={brush:"K",linear:"G",radial:"Ctrl+J",color:"Shift+C",luma:"L"}
const Mark=({kind,size=16})=>{const Icon=symbols[kind]||SelectionBackground;return <Icon size={size}/>}
const Preview=({src})=><span className="roi-preview">{src&&<img src={src} alt=""/>}</span>
const ScopeTabs=({value,change,all=true})=><div className="roi-scopes row">
  {Object.entries(titles).filter(([k])=>all||k!=="custom").map(([k,n])=><button type="button" key={k}
    aria-label={n} aria-pressed={value===k} onClick={()=>change(k)}>{!all&&<Mark kind={k} size={13}/>}<span>{n}</span>
    {k==="custom"&&<small>AI选区</small>}</button>)}
</div>

function Popup({anchor,close,children,side=false}){
  const node=useRef(null)
  useLayoutEffect(()=>{
    function place(){
      const a=anchor.current,b=node.current
      if(!a||!b)return
      const r=a.getBoundingClientRect(),w=b.offsetWidth,h=b.offsetHeight
      const top=side?r.top:r.bottom+h+6<innerHeight?r.bottom+4:Math.max(5,r.top-h-3)
      const left=side?r.right+6:r.left
      b.style.left=Math.max(5,Math.min(innerWidth-w-5,left))+"px"
      b.style.top=Math.max(5,Math.min(innerHeight-h-5,top))+"px"
    }
    function outside(e){if(!node.current?.contains(e.target)&&!anchor.current?.contains(e.target))close()}
    function key(e){if(e.key==="Escape"){e.preventDefault();e.stopPropagation();close()}}
    const obs=new ResizeObserver(place)
    obs.observe(node.current);place()
    window.addEventListener("resize",place)
    window.addEventListener("scroll",place,true)
    window.addEventListener("pointerdown",outside,true)
    window.addEventListener("keydown",key,true)
    return ()=>{
      window.removeEventListener("pointerdown",outside,true);window.removeEventListener("keydown",key,true)
      window.removeEventListener("resize",place);window.removeEventListener("scroll",place,true);obs.disconnect()
    }
  })
  return createPortal(<div className="roi-popup" ref={node}>{children}</div>,document.body)
}

export function HistogramHeader({x}){
  const [info,setInfo]=useState(null)
  const item=x.item
  useEffect(()=>{
    let active=true
    setInfo(null)
    if(item&&!item.offline)call("metadata",{path:item.path}).then(data=>{if(active)setInfo(data)}).catch(()=>{})
    return ()=>{active=false}
  },[item?.path,item?.modified])
  if(x.tab==="local"&&x.local.editing)return null
  return <div className="roi-summary">
    <div className="roi-hist" title="RGB 直方图 · 左侧是暗部，右侧是亮部。曲线越高，该亮度附近的像素越多。">
      <Histogram values={x.photo.hist}/>
      <div className="row"><span>ISO {info?.iso||"-"}</span><span>{info?.focal||"- mm"}</span><span>{info?.aperture||"F/-"}</span>
        <span>{info?.shutter||"- 秒"}</span><span>{item?.name?.split(".").pop()?.toUpperCase()}</span>
      </div>
    </div>
    {x.tab!=="post"&&<div className="roi-auto row"><Button icon={MagicWand} className="block" disabled={!item||item.offline}
      title="全图自动校准" onClick={()=>x.edit({auto:100},null,"AI 校准")}>AI 校准</Button>
      <Button icon={ImageSquare} className="block" disabled={x.doc.items.length<2} onClick={()=>x.open("unify")}>多图色彩统一</Button>
    </div>}
  </div>
}

export function LocalTitle({x}){
  const r=x.local
  const covered=x.overlaid&&x.drawer
  const visible=r.list&&!covered&&!x.shelf
  return <>
    {r.editing?<button className="row roi-back" onClick={r.leave} title="退出蒙版编辑 · Esc"><CaretLeft size={14}/>编辑蒙版</button>
      :<><SelectionBackground size={16}/>局部调色</>}
    <span className="fill"/>
    <Button title={visible?"隐藏蒙版列表":"显示蒙版列表"} icon={Stack} className="icon small" active={visible}
      onClick={()=>{r.switchList(!visible);if(covered)x.setDrawer(false);if(x.shelf)x.setPrefs("shelf",false)}}/>
  </>
}

function AvatarBar({x,kind,person,choose}){
  const people=x.photo.analysis?.faces||[]
  if(kind==="background")return null
  const pets=kind==="pet"
  return <div className="roi-people">
    <button aria-pressed={person===-1} onClick={()=>choose(-1)}><i>{pets?<PawPrint size={20}/>:<Users size={18}/>}</i>{pets?"所有宠物":"所有人"}</button>
    {!pets&&people.map((p,i)=><button key={i} aria-pressed={person===i} onClick={()=>choose(i)}>
      <i><img src={p.thumb} alt=""/></i>人物 {i+1}</button>)}
  </div>
}

function ToolMenu({choose}){
  return <div className="roi-menu">
    {[[smart,"AI选区"],[tools,"手动工具"],[Object.keys(choices),"智能主体"]].map(([items,title])=>
      <div key={title}><h4>{title}{items===smart&&<small className="new-mark">New</small>}</h4>
        {items.map(t=><button className="row" key={t} onClick={()=>choose(t)}>
          <Mark kind={t}/><span>{titles[t]||names[t]}</span><kbd>{keys[t]}</kbd>
        </button>)}
      </div>)}
  </div>
}
function Manage({category,items,save,done}){
  const more=choices[category].filter(v=>!items.includes(v))
  const group=(list,add)=><div className="roi-manage-grid">{list.map(k=><button key={k} disabled={!add&&items.length<=1}
    onClick={()=>save(add?[...items,k]:items.filter(v=>v!==k))}>
    {names[k]}<span className={add?"add":""}>{add?<Plus size={10}/>:<Minus size={10}/>}</span>
  </button>)}</div>
  const groups=category==="subject"?[["人物蒙版",faces],["衣物蒙版",clothes]]:[[titles[category]+"蒙版",more]]
  return <div className="roi-manage">
    {group(items,false)}
    {groups.map(([title,list])=>{
      const rest=list.filter(k=>more.includes(k))
      return rest.length?<div key={title}><h5>{title}</h5>{group(rest,true)}</div>:null
    })}
    <Button className="block full" onClick={done}>完成</Button>
  </div>
}

function QuickMasks({x}){
  const r=x.local,{ui}=r
  const [manage,open]=useState(false)
  const [custom,setCustom]=useState(()=>readSaved("snow.roi.common",{}))
  const [hint,setHint]=useState(()=>!readSaved("snow.roi.tip",false))
  const header=useRef(null)
  const category=ui.category,who=ui.person
  const list=custom[category]?.filter(t=>choices[category]?.includes(t))||common[category]
  const save=items=>{
    const next={...custom,[category]:items}
    setCustom(next);store("snow.roi.common",next)
  }
  useEffect(()=>open(false),[category])
  function chooseTool(t){
    if(choices[t])r.tab(t)
    else r.addMask(t)
  }
  const choosePerson=i=>{
    r.change({link:null})
    r.choose(category,i)
  }
  return <Section title="蒙版调整" extra={<>
    {r.current&&<MaskToggle x={x} name={r.id}/>}
    {r.row&&<Button title="编辑当前蒙版" icon={PencilSimple} className="icon small" onClick={()=>r.editAt()}/>}
  </>}>
    <div className="roi-quick">
      <ScopeTabs value={category} change={r.tab}/>
      {category==="custom"?<>
        {r.row&&<button className="roi-selected row" onClick={()=>r.editAt()}>
          <Preview src={r.previewTile}/><span className="ellipsis">{r.row.name}</span><span className="fill"/><PencilSimple size={15}/>编辑
        </button>}
        {!r.row&&<ToolMenu choose={chooseTool}/>}
      </>:<>
        <AvatarBar {...{x,person:who,kind:category,choose:choosePerson}}/>
        {category==="subject"&&who>=0&&hint&&<div className="roi-tip row"><Info size={14}/><span>点「创建蒙版」组合多个选区</span>
          <button title="不再提示" onClick={()=>{store("snow.roi.tip",true);setHint(false)}}><X size={12}/></button></div>}
        <button className="roi-create row" onClick={()=>r.create(ui.type,{person:who},true,false)}><Plus size={15}/>创建蒙版</button>
        <div className="roi-common row" ref={header}><strong>常用蒙版</strong><span className="fill"/>
          {ui.link?<button className="row" onClick={()=>r.change({link:ui.link.length===list.length?[ui.type]:[...list]})}>
            <LinkSimple size={13}/>{ui.link.length===list.length?"取消全选":"全选"}</button>:
            <button onClick={()=>open(!manage)}>管理</button>}
          <i/>
          <button onClick={()=>r.change({link:ui.link?null:[ui.type]})}>{ui.link?"退出联动":"联动调整"}</button>
        </div>
        {manage&&<Popup anchor={header} close={()=>open(false)}><Manage category={category} items={list} save={save} done={()=>open(false)}/></Popup>}
        <div className="roi-common-grid">
          {list.map(t=>{
            const selected=ui.link?ui.link.includes(t):ui.type===t
            const part=r.rows.find(v=>v.type===t&&v.person===who&&v.category===category)
            const name=personText(t,who)
            return <div key={t} className={"row roi-slot"+(selected?" chosen":"")+(part?" stored":"")}>
              <button aria-pressed={selected} onClick={()=>r.choose(t,who)} onMouseEnter={()=>r.hover(part?.id||"area:"+t+":"+who)}
                onMouseLeave={()=>r.hover(null)}>{name}</button>
              {ui.link?<LinkSimple size={14} weight={selected?"bold":"regular"}/>:
                part?<button title={(part.values.active===false?"启用":"停用")+name+"调整"} onClick={()=>r.toggle(part)}>
                  {part.values.active===false?<EyeSlash size={14}/>:<Eye size={14}/>}</button>:
                selected&&<Prohibit size={13}/>}
            </div>
          })}
        </div>
        <div className="roi-soft">
          <Range label="羽化" value={r.current?.feather||0} onChange={n=>r.patch({...r.current,feather:n},"feather","羽化蒙版",false)}/>
        </div>
      </>}
    </div>
  </Section>
}

function SmartPicker({x}){
  const r=x.local,{ui,source,current}=r
  const actual=c=>c?.type==="preset"?codeMap[c.parts?.[0]]:c?.type
  const category=family(actual(source))
  const [kind,pick]=useState(category==="custom"?"subject":category)
  const [person,choose]=useState(source?.person??-1)
  const [open,setOpen]=useState(false)
  const [part,setPart]=useState(clothes.includes(actual(source))?"clothes":"person")
  const anchor=useRef(null)
  const list=kind==="subject"?(part==="person"?faces:clothes):choices[kind]
  const matches=(c,t)=>actual(c)===t&&(c.person??-1)===person&&!!c.subtract===ui.subtract
  const select=type=>{
    const idx=current.components.findIndex(c=>matches(c,type))
    if(idx<0)r.operation(type,person)
    else if(current.components.length>1)r.removeAt(idx)
  }
  return <>
    <ScopeTabs all={false} value={kind} change={key=>{pick(key);choose(-1)}}/>
    <AvatarBar {...{x,kind,person,choose}}/>
    <button className="row roi-add-part" ref={anchor} aria-expanded={open} onClick={()=>setOpen(!open)}>
      <Plus size={16}/>{ui.subtract?"选择减去蒙版":"选择添加蒙版"}</button>
    {open&&<Popup anchor={anchor} close={()=>setOpen(false)}>
      {kind==="subject"&&<Segments options={[["person","人物蒙版"],["clothes","衣物蒙版"]]} value={part} change={setPart}/>}
      <div className="roi-checks" key={kind+part}>{list.map(t=>{
        const selected=current.components.some(c=>matches(c,t))
        return <div key={t} onMouseEnter={()=>r.hover("area:"+t+":"+person)} onMouseLeave={()=>r.hover(null)}>
          <Tick checked={selected} onClick={()=>select(t)}>{personText(t,person)}</Tick></div>
      })}</div>
    </Popup>}
  </>
}

const toolTab=t=>smart.includes(t)?"ai":tools.includes(t)?"manual":"semantic"
function EditMask({x}){
  const r=x.local,{row,ui,current,source:c}=r
  const [group,setGroup]=useState(toolTab(c?.type))
  useEffect(()=>setGroup(toolTab(c?.type)),[ui.source,c?.type,row.key])
  const list=group==="ai"?smart:tools
  const inverse=!!current.invert
  const setMinus=val=>{
    if(c?.type==="brush"&&!!c.subtract!==val&&c.strokes?.length)r.operation("brush",-1,val)
    else{
      if(c&&!isReady(c)&&ui.source>0)r.replace({subtract:val},null,"选区模式",false)
      r.change({subtract:val})
    }
  }
  const adjust=(label,key,start,min=0,max=100)=><Range {...{label,min,max,start}} value={c?.[key]}
    onChange={n=>r.replace({[key]:n},key,label)}/>
  return <div className="roi-edit">
    <div className="roi-selected row"><Preview src={r.previewTile}/><span className="ellipsis">{row.name}</span>
      <span className="fill"/><MaskToggle x={x} name={r.id}/>
      <Button className="icon small" title="完成编辑" icon={Check} onClick={r.leave}/></div>
    <div className="segments roi-add-subtract" role="group" aria-label="蒙版运算">
      <button className={!ui.subtract?"chosen":""} aria-pressed={!ui.subtract} onClick={()=>setMinus(false)}><SelectionPlus size={15}/>添加</button>
      <button className={ui.subtract?"chosen":""} aria-pressed={ui.subtract} disabled={!current.components.some(isReady)} onClick={()=>setMinus(true)}><Minus size={15}/>减去</button>
    </div>
    <div className="tabs row">
      {[["ai","AI选区"],["semantic","智能主体"],["manual","手动工具"]].map(([id,name])=>
        <button key={id} className={group===id?"chosen":""} onClick={()=>setGroup(id)}>{name}</button>)}
    </div>
    {group==="semantic"?<SmartPicker x={x}/>:<>
      <div className="roi-methods">
        {list.map(t=><button className="row" aria-pressed={c?.type===t} key={t}
          onClick={()=>{
            if(c.type===t&&ui.subtract===!!c.subtract&&!isReady(c))x.chooseTool(stageTools[t]||"pan")
            else r.operation(t)
          }}><Mark kind={t} size={14}/>{group==="ai"?names[t].slice(0,2):names[t]}</button>)}
      </div>
      {group===toolTab(c.type)&&<>
        {c.type==="brush"&&<>
          <div className="roi-paint row">
            {[["paint","画笔绘制",PaintBrush],["erase","橡皮擦",Eraser],["pan","移动照片",Hand]].map(([id,title,Icon])=>
              <Button key={id} className="icon small" icon={Icon} active={x.tool===id} title={title} onClick={()=>x.chooseTool(id)}/>)}
            <span className="fill"/>
            {!!c.strokes?.length&&<Button icon={ArrowCounterClockwise} className="small" onClick={()=>r.replace({strokes:c.strokes.slice(0,-1)},null,"撤回上笔")}>撤回上笔</Button>}
          </div>
          {[["size","大小",90,4,300],["feather","羽化",100],["flow","流畅度",100],["density","密度",100]].map(([k,label,start,min=0,max=100])=>
            <Range key={k} label={label} value={r.brush[k]} {...{start,min,max}} onChange={n=>r.configure(old=>({...old,[k]:n}))}/>)}
        </>}
        {smart.includes(c.type)&&<>
          <div className="roi-paint row">
            <Button className="icon small" title="添加选区" icon={SelectionPlus} active={!ui.subtract} onClick={()=>setMinus(false)}/>
            <Button className="icon small" title="减去选区" icon={Minus} active={ui.subtract} disabled={!current.components.some(isReady)} onClick={()=>setMinus(true)}/>
          </div>
          <p className="roi-note">{{smart:"点击照片中的物体，自动识别选区",free:"在照片上圈出范围，松开时自动闭合",quick:"沿物体涂抹，选择相连的相似颜色"}[c.type]}</p>
          {c.type==="quick"&&adjust("容差","tolerance",22,2,48)}
          <div className="row roi-edge">边缘调整<span className="fill"/><select disabled={!isReady(c)} className="dark-select" value={c.edge||"normal"}
            onChange={e=>r.replace({edge:e.target.value},null,"边缘调整")}>
            <option value="normal">默认</option><option value="expand">扩展</option><option value="shrink">收缩</option>
          </select></div>
          {adjust("羽化","feather",0)}
        </>}
        {["radial","linear"].includes(c.type)&&<>
          <Button icon={symbols[c.type]} className="block full" active={x.tool===c.type} onClick={()=>x.chooseTool(c.type)}>在画布拖出渐变</Button>
          {adjust("羽化","feather",c.type==="linear"?50:40)}
        </>}
        {c.type==="color"&&<>
          <Button className="block full" active={x.tool==="pointColor"} onClick={()=>x.chooseTool("pointColor")}>从图中取色
            {c.sample?.length===3&&<i style={{background:"rgb("+c.sample.join(",")+")",width:15,height:15}}/>}
          </Button>
          {adjust("容差","tolerance",30)}
          {adjust("羽化","feather",35)}
        </>}
        {c.type==="luma"&&<>
          {adjust("亮度下限","lo",35,0,c.hi-1)}
          {adjust("亮度上限","hi",100,c.lo+1)}
          {adjust("羽化","feather",35)}
        </>}
      </>}
    </>}
    <Toggle label="显示蒙版反相" value={inverse} onChange={invert=>r.patch({...current,invert},null,"反相蒙版")}/>
    <details className="roi-more"><summary>蒙版整体设置</summary>
      <Range label="蒙版羽化" value={current.feather} onChange={n=>r.patch({...current,feather:n},"feather","蒙版羽化")}/>
      <Range label="不透明度" value={current.opacity} start={100} onChange={n=>r.patch({...current,opacity:n},"opacity","蒙版不透明度")}/>
    </details>
  </div>
}

export function Local({x}){
  const r=x.local
  return <div className="roi-content">
    {r.editing?<EditMask x={x}/>:<QuickMasks x={x}/>}
    {r.current&&<>
      {r.row?.values.active===false&&<button className="roi-resume" onClick={()=>r.toggle(r.row)}>已暂停此蒙版，点击恢复</button>}
      <Color key={r.ui.category==="custom"?(r.row?.key||r.id):[r.ui.type,r.ui.person].join(":")} x={x} region={r}/>
      <Section title="局部追色" name="match"><div className="controls-card"><Reference x={x} local/></div></Section>
    </>}
  </div>
}


function LayerRow({x,row,selected,draft=false}){
  const r=x.local
  const [fold,setFold]=useState(false)
  const [menu,setMenu]=useState(false)
  const [name,setName]=useState(null)
  const anchor=useRef()
  const muted=row.values.active===false
  const action=fn=>()=>{setMenu(false);fn()}
  useEffect(()=>{if(selected)setFold(false)},[selected])
  return <div className={"roi-entry"+(selected?" selected":"")+(muted?" muted":"")+(draft?"":row.custom?" mask-entry":" recipe-mask")} data-mask={row.id}>
    <div className="roi-line row">
      <button className="roi-disclose" aria-expanded={selected&&!fold} title={selected&&!fold?"折叠选区":"展开选区"} onClick={()=>{
        if(!selected&&!draft)r.select(row)
        else setFold(!fold)
      }}>{selected&&!fold?<CaretDown size={11} weight="fill"/>:<CaretRight size={11} weight="fill"/>}</button>
      <button className="row roi-label" aria-pressed={selected} title={"调整"+row.name} onClick={()=>{if(!draft)r.select(row);if(x.compact)x.setDrawer(true)}}>
        <Preview src={r.tiles[row.id]}/>
        {name==null&&<span className="ellipsis">{row.name}</span>}
        {row.ai&&<small className="ai-tag">AI</small>}
      </button>
      {name!=null&&<input className="roi-rename" autoFocus maxLength={40} aria-label="蒙版名称" value={name}
        onChange={e=>setName(e.target.value)} onBlur={()=>{r.rename(row,name);setName(null)}}
        onKeyDown={e=>{if(e.key==="Enter")e.currentTarget.blur();if(e.key==="Escape"){e.stopPropagation();setName(null)}}}/>}
      {!draft&&name==null&&<div ref={anchor} className="roi-actions row">
        <button title={(muted?"启用":"停用")+row.name} onClick={()=>r.toggle(row)}>{muted?<EyeSlash size={14}/>:<Eye size={14}/>}</button>
        <button title={"更多操作 · "+row.name} onClick={()=>setMenu(!menu)}><DotsThree size={17} weight="bold"/></button>
      </div>}
      {menu&&<Popup side anchor={anchor} close={()=>setMenu(false)}>
        <div className="roi-options">
          <Button icon={PencilSimple} onClick={action(()=>setName(row.name))}>重命名</Button>
          <Button icon={CopySimple} onClick={action(()=>r.copy(row))}>复制蒙版</Button>
          <Button icon={muted?Eye:EyeSlash} onClick={action(()=>r.toggle(row))}>{muted?"启用蒙版":"停用蒙版"}</Button>
          <Button icon={Trash} onClick={action(()=>r.remove(row))}>删除蒙版</Button>
        </div>
      </Popup>}
    </div>
    {selected&&!fold&&<div className="roi-tree">
      {row.selection.components.map((c,i)=>{
        if(!isReady(c)&&row.selection.components.length===1)return null
        const t=label(c)
        return <div className={"row roi-child"+(r.editing&&r.ui.source===i?" editing":"")} key={i}>
          <button className="row" title={"编辑选区 · "+t} onClick={()=>r.editAt(i)}>
            <i><Mark kind={c.type} size={14}/>{c.subtract?<Minus size={10}/>:<Plus size={10}/>}</i><span className="ellipsis">{t}</span>
          </button>
          {!draft&&<button title={"删除选区 · "+t} onClick={()=>r.removeAt(i)}><X size={12}/></button>}
        </div>
      })}
      <button className="roi-modify row" onClick={()=>r.editing?r.leave():r.editAt()}>{r.editing?<Check size={13}/>:<PencilSimple size={13}/>}{r.editing?"完成编辑":"编辑蒙版"}</button>
    </div>}
  </div>
}

export function MaskList({x}){
  const r=x.local
  const box=useRef(null),drag=useRef(null)
  const [pos,move]=useState(null)
  const [menu,toggle]=useState(false)
  const anchor=useRef(null)
  const constrain=(p,node=box.current)=>{
    if(!p||!node)return p
    return {left:Math.min(Math.max(2,p.left),Math.max(2,node.parentElement.clientWidth-node.offsetWidth-2)),
      top:Math.min(Math.max(2,p.top),Math.max(2,node.parentElement.clientHeight-node.offsetHeight-4))}
  }
  useLayoutEffect(()=>{
    const node=box.current,obs=new ResizeObserver(()=>move(p=>constrain(p,node)))
    obs.observe(node);obs.observe(node.parentElement)
    return ()=>obs.disconnect()
  },[])
  useLayoutEffect(()=>{
    const node=box.current?.querySelector(".roi-entry.selected")
    if(node)node.scrollIntoView({block:"nearest"})
  },[r.id])
  const first=r.current?.components[0]
  const draft=!r.row&&first&&{id:"draft",values:{},name:label(first),selection:r.current}
  return <div className="roi-list" aria-label="蒙版列表" ref={box} style={pos?{...pos,right:"auto"}:undefined}>
    <div className="roi-handle row"
      onPointerDown={e=>{
        if(e.button!==0||e.target.closest("button"))return
        const b=box.current
        drag.current={x:e.clientX-b.offsetLeft,y:e.clientY-b.offsetTop}
        e.currentTarget.setPointerCapture(e.pointerId)
      }}
      onPointerMove={e=>{if(drag.current)move(constrain({left:e.clientX-drag.current.x,top:e.clientY-drag.current.y}))}}
      onLostPointerCapture={()=>{drag.current=null}} onDoubleClick={()=>move(null)}>
      <SelectionBackground size={15}/>蒙版列表<span className="fill"/>
      <button title="关闭蒙版列表" onClick={()=>r.switchList(false)}><X size={15}/></button>
    </div>
    <div className="roi-add-wrap" ref={anchor}>
      <button className="row" onClick={()=>toggle(!menu)} aria-expanded={menu}><i><Plus size={17}/></i>创建新蒙版</button>
      {menu&&<Popup side anchor={anchor} close={()=>toggle(false)}><ToolMenu choose={id=>{
        toggle(false)
        if(choices[id])r.tab(id)
        else r.addMask(id)
      }}/></Popup>}
    </div>
    <div className="roi-stack scroll">
      {draft&&<LayerRow {...{x,draft:true,row:draft,selected:true}}/>}
      {r.rows.map(row=><LayerRow key={row.key} {...{row,x}} selected={row.key===r.row?.key}/>)}
    </div>
    <div className="roi-global row"><button className="row" aria-label="全图调色" title="返回全图调色" onClick={()=>x.panel("color")}>
      <Preview src={x.item?.thumb}/>全图</button></div>
  </div>
}
