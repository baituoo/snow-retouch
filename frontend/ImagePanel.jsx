import React,{useEffect,useState} from "react"
import {ArrowCounterClockwise,ArrowClockwise,CaretDown,DotsThree,FlipHorizontal,FlipVertical,
  ImageSquare,LockSimple,Plus,Prohibit,Sparkle,StarFour} from "@phosphor-icons/react"
import {Section,Button,Dialog,Busy,Range} from "./shared"
import {ColorWell,Controls,MaskToggle,NestedControl,Toggle} from "./Controls"
import {backKeys,backRows,sceneRows,skyKeys,skyRows} from "./parameters"
import {backgrounds,backdropIndex,backgroundSource,blendModes,builtInSky,castKeys,legacySkies,replaceKeys,
  sceneTasks,shadowRecipe,shadows,skies,skyChoices,skySource,imageTasks} from "./imageSchema"
import {call} from "./bridge"

const sceneKeys=sceneRows.map(([id])=>id)
const sourceTabs=[["built","推荐"],["user","我的"]]
const colorTabs=[["palette","推荐颜色"],["custom","自定义颜色"]]
const imageDrafts=new Map()
const tileCache=new Map()

export function ImageHeader({x}){
  return <button className="image-master row" disabled={!x.item||!!x.item.offline}
    onClick={()=>x.open({imageTask:"master"})}><StarFour weight="fill" size={13}/>大师级美化</button>
}

function TaskButton({x,task}){
  return <button className="image-task" onClick={()=>x.open({imageTask:task})}>
    <i aria-hidden="true"><ImageSquare size={19} weight="duotone"/><Sparkle weight="fill" size={10}/></i>
    <span>{imageTasks[task]}</span>
  </button>
}

export function ImageTaskDialog({x,task}){
  const title=imageTasks[task]
  const [prompt,setPrompt]=useState(null)
  const [error,setError]=useState("")
  const [saving,setSaving]=useState(false)
  const key=x.doc.id+"/"+x.item.id+"/"+task
  useEffect(()=>{
    let current=true
    call("imageAIPlan",{task}).then(plan=>{
      if(current)setPrompt(imageDrafts.get(key)??plan.prompt)
    }).catch(e=>{if(current)setError(e.message)})
    return ()=>{current=false}
  },[task,key])
  const local=task==="master"?["本地一键精修",()=>x.auto()]:
    task==="sky"||task==="summer"?["选择本地天空",()=>x.panel("image","换天空")]:
    task==="stage"?["使用本地背景",()=>x.panel("image","backdrop")]:
    ["passers","props","fill","lawn"].includes(task)?["使用"+(task==="props"?"修补":"智能消除"),()=>x.chooseTool(task==="props"?"patch":"remove")]:null
  async function save(){
    setSaving(true);setError("")
    try{
      const plan=await call("imageAIPlan",{task,prompt})
      imageDrafts.set(key,plan.prompt)
      if(imageDrafts.size>100)imageDrafts.delete(imageDrafts.keys().next().value)
      x.close();x.notify("已保存本次会话的编辑说明")
    }catch(e){setError(e.message);setSaving(false)}
  }
  return <Dialog title={title} close={x.close} className="image-ai-dialog">
    <div className="dialog-body">
      <p className="row"><LockSimple size={16}/>GPT 图像编辑尚未接入</p>
      {prompt!==null?<label>编辑说明<textarea aria-label="编辑说明" placeholder="描述希望调整的内容" value={prompt}
        maxLength={2000} rows={5} onChange={e=>setPrompt(e.target.value)}/></label>:!error&&<Busy>正在载入编辑说明</Busy>}
      <small>草稿仅在这次打开软件期间保留。照片和文字都不会上传，保存草稿不会修改照片。</small>
      {error&&<p className="failure" role="alert">{error}</p>}
    </div>
    <footer>{local&&<Button onClick={()=>{x.close();local[1]()}}>{local[0]}</Button>}<span className="fill"/>
      <Button onClick={x.close}>取消</Button><Button className="primary" disabled={!prompt?.trim()||saving} onClick={save}>保存草稿</Button>
    </footer>
  </Dialog>
}

function resetGroup(x,keys,label){
  if(!keys.some(k=>x.item?.params?.[k]!=null))return null
  return ()=>{
    x.edit(old=>replaceKeys(old,keys),null,"重置"+label)
    if(x.mask)x.showMask(null)
  }
}

function Select({label,name,p,edit,options}){
  return <label className="image-select row">{label}
    <select className="dark-select" aria-label={label} value={p[name]||options[0][0]}
      onChange={e=>edit({[name]:e.target.value},null,label)}>
      {options.map(([id,text])=><option key={id} value={id}>{text}</option>)}
    </select>
  </label>
}

function Tabs({label,options,value,change,small=false}){
  return <div className={small?"image-chips":"image-tabs"} role="group" aria-label={label}>
    {options.map(([id,text])=><button key={id} aria-pressed={id===value} onClick={()=>change(id)}>{text}</button>)}
  </div>
}

function Scene({x,p}){
  const edit=x.edit
  const toggle=(key,label,badge)=><div className="image-toggle" data-key={key}>
    <Toggle label={label} value={p[key]} onChange={v=>edit({[key]:v?100:0},null,label)}/>
    {badge&&<small className="new-mark" aria-hidden="true">New</small>}</div>
  const [more,expand]=useState(()=>sceneRows.slice(10).some(([key,,,,,,start=0])=>p[key]&&p[key]!==start))
  return <Section title="背景调整" reset={resetGroup(x,sceneKeys,"背景调整")} extra={<MaskToggle x={x} name="background"/>}>
    <div className="scene-base">
      {toggle("bgMistake","纯色背景祛穿帮")}
      {toggle("bgClean","纯色背景祛瑕疵",true)}
      {!!p.bgClean&&<NestedControl row={sceneRows[2]} details={sceneRows.slice(3,5)} values={p} apply={edit}/>}
      {toggle("bgSmooth","纯色背景光影均匀")}
      {!!p.bgSmooth&&<div className="image-sub"><Controls rows={sceneRows.slice(6,8)} values={p} apply={edit} independent/></div>}
      {toggle("bgDeband","纯色背景祛色彩断层")}
      <Controls rows={[sceneRows[9]]} values={p} apply={edit}/>
    </div>
    <div className="image-tasks">{sceneTasks.map(([id])=><TaskButton key={id} x={x} task={id}/>)}</div>
    <button className="image-disclosure row" aria-expanded={more} data-controls={sceneKeys.slice(10).join(" ")}
      aria-selected={more} onClick={()=>expand(!more)}>更多调整<CaretDown size={12}/></button>
    {more&&<div className="controls-card"><Controls rows={sceneRows.slice(10)} values={p} apply={edit}/></div>}
  </Section>
}

function NoneTile({active,onClick}){
  return <button className="image-tile" title="无" aria-label="无" aria-pressed={active} onClick={onClick}>
    <i className="image-tile-inset"><Prohibit size={24} weight="light"/></i><span>无</span></button>
}
function MoreTile({onClick}){
  return <button className="image-tile" aria-label="更多" onClick={onClick}>
    <i className="image-tile-inset"><DotsThree size={24} weight="bold"/></i><span>更多</span></button>
}
function Collapse({onClick}){
  return <button className="image-collapse row" onClick={onClick}>收起<CaretDown size={11}/></button>
}
function MyAsset({x,sky,p,apply,clear}){
  const current=sky?(p.sky&&!builtInSky.has(p.sky)?p.sky:null):p.backImage
  const thumb=sky?p.skyThumb:p.backThumb,name=sky?p.skyName:p.backName
  const label=sky?"从本机选择天空":"选择背景图片"
  return <>
    <div className="image-grid my-grid"><NoneTile active={!current} onClick={clear}/>
      <button className="image-tile" title={label} aria-label={label} onClick={()=>x.chooseAsset(apply)}>
        <i className="image-tile-inset"><Plus size={21}/></i><span>导入</span>
      </button>
      {current&&<div className="image-tile current-asset" title={name||label}>
        <i className="image-tile-inset">{thumb?<img src={thumb} alt=""/>:<ImageSquare size={21}/>}</i>
        <span className="ellipsis">{name||"自定义"}</span>
      </div>}
    </div>
    {current&&!sky&&<Select label="填充模式" name="backFill" p={p} edit={x.edit} options={[["cover","填充"],["stretch","拉伸"]]}/>}
  </>
}
function Colors({x,p}){
  const index=backdropIndex(p)
  const [tab,setTab]=useState(p.backImage?"user":"built")
  const [type,setType]=useState(index<0&&!p.backImage?"custom":"palette")
  const [all,expand]=useState(index>6)
  function put(patch,label,merge){
    x.edit(old=>replaceKeys(old,backgroundSource,patch),merge,label)
  }
  const clear=()=>put({},"还原背景")
  function pick(i){
    if(!i)return clear()
    const [name,backdrop,backdropB]=backgrounds[i]
    put(i===1?{backTransparent:true}:{backdrop,...(backdropB?{backdropB}:{})},"背景 · "+name)
  }
  return <>
    <Tabs label="背景来源" options={sourceTabs} value={tab} change={setTab}/>
    {tab==="user"?<MyAsset x={x} p={p} clear={clear}
      apply={a=>put({backImage:a.path,backThumb:a.thumb,backName:a.name},"更换背景图")}/>:<>
      <Tabs small label="底色类型" options={colorTabs} value={type} change={setType}/>
      {type==="palette"?<>
        <div className="image-grid" aria-label="推荐底色">
          <NoneTile active={index===0} onClick={clear}/>
          {backgrounds.slice(1,all?undefined:7).map(([name,c,b],n)=>
            <button key={name} className="image-tile" title={name} aria-label={name} aria-pressed={index===n+1} onClick={()=>pick(n+1)}>
              <i className={"image-tile-inset"+(n===0?" transparent":"")} style={{background:b?"linear-gradient("+c+","+b+")":c}}/><span>{name}</span>
            </button>)}
          {!all&&<MoreTile onClick={()=>expand(true)}/>}
        </div>{all&&<Collapse onClick={()=>expand(false)}/>}
      </>:<div className="custom-back">
        <ColorWell label={p.backdropB?"上方颜色":"自定义颜色"} value={p.backdrop||"#ffffff"}
          change={backdrop=>put({backdrop,...(p.backdropB?{backdropB:p.backdropB}:{})},"自定义底色","backdrop")}/>
        <Toggle label="渐变" value={!!p.backdropB} onChange={v=>put({backdrop:p.backdrop||"#438bd7",...(v?{backdropB:"#ffffff"}:{})},"渐变背景")}/>
        {p.backdropB&&<ColorWell label="下方颜色" value={p.backdropB} change={backdropB=>x.edit({backdropB},"backdropB","渐变背景")}/>}
        <button className="image-text-button" onClick={clear}>保留原背景</button>
      </div>}
    </>}
  </>
}

function ShadowCards({p,x,enabled}){
  const edit=x.edit
  const [details,expand]=useState(false)
  const retain=p.backRetain??!!p.backShadow
  return <>
    <div className="controls-card image-card">
      <h4>原图阴影</h4>
      <fieldset disabled={!enabled}>
        <div data-key="backShadow" title="由本机根据原背景明暗估计阴影">
          <Toggle label="AI 保留阴影" value={retain} onChange={on=>
            edit({backRetain:on,backShadow:p.backShadow??85},null,"保留原图阴影")}/>
          {retain&&<>
            <Range label="程度" start={85} value={p.backShadow} onChange={backShadow=>edit({backShadow},"backShadow","原图阴影程度")}/>
            <Select label="阴影混合模式" name="retainBlend" p={p} edit={edit} options={blendModes}/>
          </>}
        </div>
      </fieldset>
    </div>
    <div className="controls-card image-card">
      <h4>增加阴影</h4>
      <fieldset disabled={!enabled}>
        <div className="image-grid shadow-grid">
          {shadows.map(row=><button key={row[0]} className="image-tile" aria-pressed={(p.shadowType||"")===row[0]}
            onClick={()=>edit(old=>replaceKeys(old,castKeys,shadowRecipe(row)),null,"增加阴影 · "+row[1])}>
            <i className={"image-tile-inset "+row[0]}>{row[0]?<b/>:<Prohibit size={24} weight="light"/>}</i>
            <span>{row[1]}</span>
          </button>)}
        </div>
        <fieldset disabled={!p.shadowType}>
          <Controls rows={[backRows[4]]} values={p} apply={edit}/>
          <NestedControl row={backRows[5]} details={backRows.slice(6,8)} values={p} apply={edit}/>
          <Select label="阴影混合模式" name="shadowBlend" p={p} edit={edit} options={blendModes}/>
          <button className="image-disclosure row" aria-expanded={details} data-controls="shadowX shadowY shadowDistance shadowAngle"
            aria-selected={details} onClick={()=>expand(!details)}>位移<CaretDown size={12}/></button>
          {details&&<div className="image-sub"><Controls rows={backRows.slice(8,p.shadowType==="silhouette"?10:12)} values={p} apply={edit}/></div>}
        </fieldset>
      </fieldset>
    </div>
  </>
}

function Backdrop({x,p}){
  const active=!!(p.backdrop||p.backImage||p.backTransparent)
  const edit=x.edit
  return <Section title="证件照换背景" name="backdrop" open={active} reset={resetGroup(x,backKeys,"证件照换背景")}
    extra={<MaskToggle x={x} name="subject"/>}>
    <TaskButton task="clothes" x={x}/>
    <div className="controls-card image-card">
      <h4>颜色选择</h4><Colors x={x} p={p}/>
      {p.backTransparent&&<p className="hint">导出 PNG、WebP 或 TIFF 可保留透明背景。JPEG 会使用白底。</p>}
      <fieldset disabled={!active}>
        <Select label="抠像保留范围" name="backKeep" p={p} edit={edit} options={[["all","主体及关联物品"],["person","主体人物"]]}/>
        <fieldset disabled={!!p.backTransparent}><Select label="背景混合模式" name="backBlend" p={p} edit={edit} options={blendModes}/></fieldset>
        <Controls rows={backRows.slice(0,3)} values={p} apply={edit}/>
      </fieldset>
    </div>
    <ShadowCards p={p} x={x} enabled={active&&!p.backTransparent}/>
  </Section>
}

function SkyPalette({x,p}){
  const current=Object.hasOwn(legacySkies,p.sky)?legacySkies[p.sky]:p.sky
  const built=builtInSky.has(current)
  const initial=built?current.split("-")[0]:"blue"
  const [tab,setTab]=useState(current&&!built?"user":"built")
  const [type,setType]=useState(initial)
  const [all,expand]=useState(()=>skyChoices[initial].findIndex(([id])=>id===current)>=6)
  const [error,fail]=useState("")
  const [retry,reload]=useState(0)
  const [,draw]=useState(0)
  const choices=skyChoices[type].slice(0,all?undefined:6)
  useEffect(()=>{
    if(tab!=="built")return
    let mounted=true
    const keys=choices.map(([id])=>id).filter(id=>!tileCache.has(id))
    fail("")
    if(keys.length)call("skyTiles",{keys}).then(result=>{
      for(const [id,src] of Object.entries(result))tileCache.set(id,src)
      if(mounted)draw(v=>v+1)
    }).catch(e=>{if(mounted)fail(e.message)})
    return ()=>{mounted=false}
  },[tab,type,all,retry])
  function put(patch,label){
    x.edit(old=>replaceKeys(old,skySource,{...(old.skyOpacity==null?{skyOpacity:100}:{}),...patch}),null,label)
  }
  const clear=()=>x.edit(old=>replaceKeys(old,skySource),null,"还原天空")
  return <>
    <Tabs label="天空来源" options={sourceTabs} value={tab} change={setTab}/>
    {tab==="user"?<MyAsset x={x} p={p} sky clear={clear} apply={a=>put({sky:a.path,skyName:a.name,skyThumb:a.thumb},"自定义天空")}/>:<>
      <Tabs small label="天空分类" options={skies} value={type} change={id=>{setType(id);expand(false)}}/>
      <div className="image-grid sky-grid" aria-label="推荐天空"><NoneTile active={!p.sky} onClick={clear}/>
        {choices.map(([id,title])=><button key={id} className="image-tile" aria-pressed={id===current} title={title} aria-label={title}
          onClick={()=>put({sky:id},"换天空 · "+title)}>
          <i className="image-tile-inset">{tileCache.has(id)?<img src={tileCache.get(id)} alt=""/>:<ImageSquare size={17}/>}</i>
          <span>{title}</span>
        </button>)}
        {!all&&<MoreTile onClick={()=>expand(true)}/>}
      </div>
      {all&&<Collapse onClick={()=>expand(false)}/>}
      {error&&<button className="image-text-button failure" title={error} onClick={()=>reload(v=>v+1)}>缩略图加载失败，点击重试</button>}
    </>}
    {!!p.sky&&(x.photo.skyEmpty?<p className="hint" role="status">没有检测到可替换的天空。请点击分组旁的眼睛查看范围。</p>:
      (p.backdrop||p.backImage||p.backTransparent)&&(p.backOpacity??100)>0?<p className="hint" role="status">
        证件照背景会覆盖天空。<button className="image-clear-source" onClick={()=>
          x.edit(old=>replaceKeys(old,backgroundSource),null,"还原背景")}>显示天空</button>
      </p>:null)}
  </>
}

function Sky({x,p}){
  const edit=x.edit
  const effective=p.skyOpacity==null&&Object.hasOwn(legacySkies,p.sky)?{...p,skyOpacity:85}:p
  const fields=rows=><Controls rows={rows} values={effective} apply={edit}/>
  return <Section title="换天空" reset={resetGroup(x,skyKeys,"换天空")} extra={<MaskToggle x={x} name="sky"/>}>
    <TaskButton x={x} task="sky"/>
    <div className="controls-card image-card"><h4>天空选择</h4><SkyPalette x={x} p={p}/></div>
    <div className="controls-card image-card">
      <h4>天空调整</h4><fieldset disabled={!p.sky}>
        {fields(skyRows.slice(0,2))}
        <div className="sky-turn row">天空翻转<span className="fill"/>
          {[[ArrowCounterClockwise,"向左旋转 90°",{skyTurn:((p.skyTurn||0)+3)%4}],
            [ArrowClockwise,"向右旋转 90°",{skyTurn:((p.skyTurn||0)+1)%4}],
            [FlipHorizontal,"水平翻转",{skyMirror:!p.skyMirror},p.skyMirror],
            [FlipVertical,"垂直翻转",{skyFlip:!p.skyFlip},p.skyFlip]].map(([icon,label,patch,active])=>
              <Button key={label} title={label} className="icon small" icon={icon} active={active} onClick={()=>edit(patch,null,"天空 · "+label)}/>)}
        </div>
        {fields(skyRows.slice(2,11))}
      </fieldset>
    </div>
    <div className="controls-card image-card">
      <h4>人景调整</h4><fieldset disabled={!p.sky}>{fields(skyRows.slice(11,13))}</fieldset>
    </div>
    <div className="controls-card image-card">
      <h4>水面调整</h4><fieldset disabled={!p.sky}>{fields(skyRows.slice(13))}</fieldset>
    </div>
  </Section>
}

export function Background({x}){
  const p=x.item?.params||{}
  return <div className="image-panel">
    <Scene x={x} p={p}/>
    <Backdrop x={x} p={p}/>
    <Sky x={x} p={p}/>
  </div>
}
