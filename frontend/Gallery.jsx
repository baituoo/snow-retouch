import React,{useEffect,useState,useRef} from "react"
import {Star,Plus,Minus,Flag,FlagBanner,FlagCheckered,Funnel,SortAscending,SortDescending,Check,
  DotsThree,Square,CheckSquare,SquaresFour,Columns,Rectangle,Rows,ImageBroken,PencilSimple,UploadSimple,
  Pencil,ImageSquare,Info,Cube,MagicWand,Trash,Images,CaretDown,SlidersHorizontal,SelectionAll,Export,
  Camera,Eye,EyeSlash,ArrowCounterClockwise,MagnifyingGlass,X,ArrowsOut,ArrowsIn,CopySimple,FlagPennant,
  CheckCircle,Stack,Slideshow,FolderPlus,CaretRight,Image as IconImage} from "@phosphor-icons/react"
import {filters,orderKeys,marks,markNames} from "./selection"
import {call} from "./bridge"
import {ViewControls} from "./Comparison"
import {Button,Section,Tick,Busy,Dialog} from "./shared"

export function Marks({sel,showName=false}){
  const {item,mark}=sel
  const [menu,setMenu]=useState(false)
  const root=useRef()
  useEffect(()=>{
    function outside(e){if(!root.current?.contains(e.target))setMenu(false)}
    document.addEventListener("pointerdown",outside)
    return ()=>document.removeEventListener("pointerdown",outside)
  },[])
  if(!item)return null
  return <div className="marks row">
    {[[1,"选取 · P",FlagCheckered],[-1,"排除 · X",FlagBanner]].map(([n,title,Icon])=>
      <button key={n} className={"mark-btn "+(item.flag===n?"lit":"")} title={title} onClick={()=>mark("flag",item.flag===n?0:n,title.split(" ")[0])}><Icon size={15} weight="fill"/></button>)}
    <i/>
    {[1,2,3,4,5].map(n=><button key={n} title={n+" 星"} onClick={()=>mark("rating",item.rating===n?0:n,"设置星级")}
      className={"mark-btn star "+((item.rating||0)>=n?"lit":"")}><Star size={15} weight="fill"/></button>)}
    <i/>
    <div className="mark-palette" ref={root}>
      <button title="颜色标记" className="mark-btn" onClick={()=>setMenu(!menu)}><span style={{background:marks[item.color]||undefined}}/></button>
      {menu&&<div className="palette-popup row">{markNames.map((name,n)=><button key={n} title={name} style={{backgroundColor:marks[n]||"#444"}}
        onClick={()=>{mark("color",n,"设置色标");setMenu(false)}}>{n===0?<X size={13}/>:item.color===n?<Check size={13}/>:null}</button>)}</div>}
    </div>
    {showName&&<span className="ellipsis file-caption" title={item.name}>{item.name}</span>}
  </div>
}
export function FilterBar({sel}) {
  const {bar,filter,setFilter,query,setQuery,clear}=sel
  if(!bar)return null
  return <div className="filter-bar row scroll">
    {filters.map(([key,label,values])=><label className={"filter-select "+(filter[key]?"active":"")} key={key}>
      {filter[key]?values[filter[key]]:label}<CaretDown size={10}/>
      <select aria-label={label} value={filter[key]||0} onChange={e=>setFilter({...filter,[key]:+e.target.value})}>
        {values.map((name,i)=><option key={i} value={i}>{i===0?"全部"+label:name}</option>)}
      </select>
    </label>)}
    <div className="filter-input row"><MagnifyingGlass size={14}/><input placeholder="文件名" value={query} onChange={e=>setQuery(e.target.value)}/></div>
    <Button className="icon small" title="重置筛选" icon={ArrowCounterClockwise} onClick={()=>{setFilter({});setQuery("")}}/>
    <Button className="icon small" title="关闭筛选栏" icon={X} onClick={()=>sel.setBar(false)}/>
  </div>
}
function PhotoMenus({sel,add,onPick,compact=false}){
  const {bar,setBar,filter,order,sort,reverse,setReverse}=sel
  const [menu,setMenu]=useState("")
  const ref=useRef()
  const count=Object.values(filter).filter(Boolean).length+(sel.query?1:0)
  useEffect(()=>{
    function outside(e){if(!ref.current?.contains(e.target))setMenu("")}
    window.addEventListener("pointerdown",outside)
    return ()=>window.removeEventListener("pointerdown",outside)
  },[])
  return <div className="photo-menus row" ref={ref}>
    <Button className="block icon" title="添加照片" icon={Plus} onClick={()=>setMenu(menu==="add"?"":"add")}/>
    {menu==="add"&&<div className="flyout" onClick={()=>setMenu("")}><Button onClick={()=>add("pick")} icon={IconImage}>导入照片</Button><Button onClick={()=>add("folder")} icon={FolderPlus}>导入文件夹</Button></div>}
    <Button className={"block "+(count?"filtered":"")} active={bar} icon={Funnel} title="筛选照片" onClick={()=>setBar(!bar)}>{count?"已筛选 "+count:"未筛选"}</Button>
    <Button className="block order-button" icon={reverse?SortDescending:SortAscending} title="排序" onClick={()=>setMenu(menu==="order"?"":"order")}>{orderKeys.find(r=>r[0]===order)?.[1]||"文件名"}</Button>
    {menu==="order"&&<div className="flyout sort-menu" onClick={()=>setMenu("")}>
      {orderKeys.map(([key,name])=><Button key={key} active={order===key} onClick={()=>sort(key)}>{name}<span className="fill"/>{order===key&&<Check size={13}/>}</Button>)}
      <hr/><Button icon={SortDescending} active={reverse} onClick={()=>setReverse(!reverse)}>反向排列</Button>
    </div>}
    {onPick&&<Button className="block go-pick" icon={ImageSquare} title="返回图库挑图" onClick={onPick}>去挑图</Button>}
  </div>
}

function Thumbnail({row,index,sel,big,proof,onDouble,onContext}) {
  const active=sel.item?.id===row.id
  return <button title={row.name} aria-label={row.name} aria-pressed={sel.selected.has(row.id)}
    className={(big?"grid-photo ":"thumb ")+(active?"current ":"")+(sel.selected.has(row.id)?"selected ":"")+(row.flag===-1?"rejected":"")}
    onClick={e=>sel.choose(row,e)} onDoubleClick={()=>onDouble?.(row)} onContextMenu={e=>onContext(e,row)}>
    <span className="tile-photo">
      {row.offline?<span className="unavailable"><ImageBroken size={big?48:20}/><span>{row.offline==="changed"?"原片已更改":"文件不存在"}</span></span>:
        <img decoding="async" loading="lazy" src={proof||row.thumb} alt=""/>}
      <span className="tile-flags">
        {row.edited&&<PencilSimple size={11}/>}{row.done&&<UploadSimple size={11}/>}
        {row.flag===1&&<Flag size={11} weight="fill"/>}{row.flag===-1&&<X size={12} weight="bold"/>}
      </span>
      {row.color>0&&<i className="tile-color" style={{background:marks[row.color]}}/>}
      <span className="tile-index">{index+1}</span>
      {row.rating>0&&<span className="tile-stars">{Array.from({length:row.rating},(_,i)=><Star size={10} weight="fill" key={i}/>)}</span>}
    </span>
    {big&&<div className="tile-info"><span className="ellipsis">{row.name}</span>
      {row.quality&&<small title={row.quality.tags.join("、")}>{row.quality.tags[0]||row.quality.score+" 分"}</small>}
    </div>}
  </button>
}
export function Filmstrip({sel,lib,proofs,context,add,view,chooseView,onPick,original,setOriginal,held,photo,onDouble,crop}) {
  const track=useRef(null)
  useEffect(()=>{
    track.current?.querySelector(".current")?.scrollIntoView({block:"nearest",inline:"nearest"})
  },[sel.item?.id,sel.order,sel.reverse])
  return <div className="filmstrip" inert={!!crop}>
    <FilterBar sel={sel}/>
    <div className="film-head row">
      <PhotoMenus sel={sel} add={add} onPick={onPick}/>
      <small className="counts">已选 {sel.chosen.length} 张（共 {sel.visible.length} 张）</small>
      <div className="fill"/>
      <Marks sel={sel} showName/>
      <div className="fill"/>
      <ViewControls {...{view,chooseView,item:sel.item,photo,original,setOriginal,held}}/>
    </div>
    <div className="film-scroll scroll" ref={track} onWheel={e=>{if(Math.abs(e.deltaY)>Math.abs(e.deltaX))track.current.scrollLeft+=e.deltaY}}>
      {sel.visible.map((row,index)=><Thumbnail key={row.id} row={row} index={index} sel={sel} proof={proofs[row.id]?.params===row.params?proofs[row.id].src:null} onContext={context} onDouble={onDouble}/>)}
      {!sel.visible.length&&<Button className="outline" onClick={lib.doc.items.length?sel.clear:()=>add("pick")}>{lib.doc.items.length?"清除筛选":"导入照片"}</Button>}
    </div>
  </div>
}
function Information({item,analysis,open}) {
  const [meta,setMeta]=useState(null)
  useEffect(()=>{
    let alive=true
    setMeta(null)
    if(item&&!item.offline)call("metadata",{path:item.path}).then(data=>{if(alive)setMeta(data)}).catch(()=>{})
    return ()=>alive=false
  },[item?.path,item?.modified])
  const [face,setFace]=useState(0)
  useEffect(()=>setFace(0),[item?.id])
  const faces=analysis?.faces||[]
  if(!item)return null
  const mb=meta?(meta.bytes/1048576).toFixed(2)+" MB":""
  return <>
    <Section title="图片信息">
      <div className="info-lines">
        <div className="row"><span className="ellipsis" title={item.name}>{item.name}</span><span className="fill"/><button className="muted" onClick={()=>open({info:item,meta})}>查看全部 ›</button></div>
        <div className="row"><span>{item.width} × {item.height}</span><span>{meta?.extension}</span><span>{mb}</span></div>
        <div className="row"><span>ISO {meta?.iso||"–"}</span><span>{meta?.focal||"– mm"}</span><span>{meta?.aperture||"f/–"}</span><span>{meta?.speed||"– s"}</span></div>
      </div>
    </Section>
    <Section title="智能预览">
      <div className="detail-preview">{item.offline?<ImageBroken size={32}/>:<img src={faces[face]?.thumb||item.thumb} alt="局部预览"/>}</div>
      {faces.length>1&&<div className="gallery-faces row">{faces.map((f,i)=><button key={i} className={i===face?"chosen":""} onClick={()=>setFace(i)}><img src={f.thumb} alt={"查看人物 "+(i+1)}/></button>)}</div>}
    </Section>
  </>
}
export function InfoDialog({info:item,meta,close}){
  return <Dialog title="图片信息" close={close}>
    <div className="dialog-body">
      {[
        ["文件名",item.name],["文件位置",item.path],["原始尺寸",item.width+" × "+item.height],
        ["文件大小",meta?(meta.bytes/1048576).toFixed(2)+" MB":null],["相机",meta?.camera],["镜头",meta?.lens],
        ["拍摄时间",meta?.date],["快门",meta?.speed],["光圈",meta?.aperture],["焦距",meta?.focal],["ISO",meta?.iso],
      ].filter(([,v])=>v).map(([name,value])=><div key={name} className="field"><span className="muted">{name}</span><span className="path">{value}</span></div>)}
    </div>
  </Dialog>
}

export function Gallery({compact,sel,lib,open,proofs,loadProofs,context,add,refine,remove,analysis,mode,setMode,full,setFull,rank,progress,cancel,renderStage,renderPresets,focus,setFocus}) {
  const [panel,setPanel]=useState("cull")
  const [expanded,expand]=useState(false)
  useEffect(()=>expand(false),[compact])
  const grid=useRef(null)
  const {item,chosen,visible,size,updateSize}=sel
  const complete=lib.doc.items.filter(v=>v.quality)
  const groups=filters.at(-1)[2]
  const all=visible.length>0&&chosen.length===visible.length
  useEffect(()=>{grid.current?.querySelector(".current")?.scrollIntoView({block:"nearest"})},[item?.id,mode])
  useEffect(()=>{
    if(!full||progress)return
    return loadProofs(visible)
  },[full,progress,visible])
  return <div className={"gallery workspace"+(compact&&expanded?" drawer-open":"")}>
    <div className="gallery-main">
      <div className="gallery-head row">
        <Button icon={Columns} onClick={()=>setMode(mode==="grid"?"single":"grid")}>显示状态</Button>
        <Tick checked={full} onClick={()=>setFull(!full)}>全效果模式</Tick>
        <span className="fill"/>
        <Button icon={CopySimple} onClick={()=>open("sync")} disabled={!item||lib.doc.items.length<2}>同步效果</Button>
        <Button icon={Trash} disabled={!chosen.length} onClick={remove}>批量移除</Button>
      </div>
      {mode==="grid"?<div className="grid-body scroll" ref={grid}>
        {!!visible.length?<div className="photo-grid" style={{"--size":size+"px"}}>
          {visible.map((row,index)=><Thumbnail big key={row.id} row={row} index={index} sel={sel} onContext={context} onDouble={()=>refine()}
            proof={full&&proofs[row.id]?.params===row.params?proofs[row.id].src:null}/>)}
        </div>:<div className="empty-state">
          <Images size={44} weight="light"/>
          {lib.doc.items.length?<><p>没有符合筛选条件的照片</p><Button className="outline" onClick={sel.clear}>清除筛选</Button></>:
            <><p>拖动照片或文件夹到这里</p><Button className="primary" onClick={()=>add("pick")}>导入照片</Button><Button className="outline" onClick={()=>add("folder")}>导入文件夹</Button></>}
        </div>}
      </div>:mode==="single"?renderStage():<div className="compare-grid scroll">
        {(chosen.length>1?visible.filter(r=>sel.selected.has(r.id)):visible.slice(Math.max(0,sel.index),sel.index+4)).slice(0,8).map(row=>
          <button key={row.id} className={item===row?"chosen":""} onClick={e=>sel.choose(row,e)} onDoubleClick={()=>refine()}>
            <img src={(full&&proofs[row.id]?.params===row.params&&proofs[row.id].src)||row.thumb} alt={row.name}/><span>{row.name}</span>
          </button>)}
        {visible.length===0&&<Button onClick={sel.clear}>清除筛选</Button>}
      </div>}
      <FilterBar sel={sel}/>
      <div className="gallery-bottom row">
        <PhotoMenus sel={sel} add={add}/>
        <small>已选 {chosen.length} 张</small>
        <Tick checked={all} onClick={()=>all?sel.none():sel.all()}>全选（共{visible.length}张）</Tick>
        <div className="fill"/>
        {mode!=="grid"&&<Marks sel={sel}/>}
        {mode==="grid"&&<div className="grid-size row"><Button title="缩小缩略图" className="icon small" icon={Minus} onClick={()=>updateSize(size-30)}/>
          <input type="range" min="112" max="400" value={size} aria-label="缩略图大小" onChange={e=>updateSize(e.target.value)}/>
          <Button title="放大缩略图" className="icon small" icon={Plus} onClick={()=>updateSize(size+30)}/></div>}
        <div className="button-group row">
          {[[SquaresFour,"网格视图","grid"],[Rectangle,"单视图","single"],[SelectionAll,"筛选视图","compare"]].map(([icon,text,id])=>
            <Button icon={icon} key={id} title={text} active={mode===id} onClick={()=>setMode(id)}><span>{text}</span></Button>)}
        </div>
      </div>
    </div>
    <aside className="gallery-side scroll">
      {panel==="presets"?renderPresets():<>
        <h4 className="panel-title row">{panel==="cull"?"AI 挑图":"图片信息"}</h4>
        {panel==="cull"&&<div className="quality-card">
          <h4>开始 AI 挑图</h4>
          <p className="hint">检查曝光、清晰度、闭眼及相似照片。结果仅作参考，保留全部原片。</p>
          {progress?<><progress value={progress.i} max={progress.total}/><Button className="outline full" onClick={cancel}>停止分析 · {progress.i}/{progress.total}</Button></>:
            <Button icon={MagicWand} className="outline full" disabled={!lib.doc.items.some(r=>!r.offline)} onClick={rank}>{complete.length?"重新挑图":"开始 AI 挑图"}</Button>}
          {complete.length>0&&<div className="result-groups">
            {groups.map((g,n)=>{
              const count=lib.doc.items.filter(r=>n?filters.at(-1)[3](r,n):true).length
              return <button key={n} className={"row "+((sel.filter.quality||0)===n?"chosen":"")} onClick={()=>{sel.setBar(n!==0);sel.setFilter(n?{quality:n}:{})}}>{g}<span className="fill"/>{count}</button>
            })}
          </div>}
        </div>}
        <Information item={item} open={open} analysis={analysis}/>
        {item&&<Section title="选片标记"><Marks sel={sel}/></Section>}
        {item?.quality&&<Section title="分析详情"><p className="hint">技术评分 {item.quality.score} / 100　人脸 {item.quality.faces} 张</p><p className="hint">亮度 {item.quality.brightness} / 255　清晰度 {item.quality.sharpness}</p><p className="hint">{item.quality.tags.join(" · ")||"未发现明显异常"}</p></Section>}
      </>}
    </aside>
    <nav className="rail">
      {[[ImageSquare,"AI 挑图","cull"],[Cube,"预设","presets"],[Info,"图片信息","info"]].map(([Icon,name,id])=>
        <Button className="icon" title={name} icon={Icon} key={id} active={panel===id&&(!compact||expanded)} onClick={()=>{expand(!expanded||panel!==id);setPanel(id)}}/>)}
      <div className="fill"/><Button title="帮助" className="icon" icon={Info} onClick={()=>open("help")}/>
    </nav>
  </div>
}
