import React,{useState,useRef,useEffect} from "react"
import {ArrowRight, Check, DownloadSimple, FolderOpen, FloppyDisk, CopySimple, WarningCircle, CheckCircle, X} from "@phosphor-icons/react"
import {Button,Dialog,Tick,Range,GROUPS,TRANSFER,Busy,syncParams} from "./shared"
import {call,readSaved,store} from "./bridge"

import {aiSource,retargetAI} from "./presetLogic"
import {PRESET_FIELDS} from "./parameters"

function AdaptiveOption({checked,set,camera}){
  return <div className="adaptive-choice">
    <Tick checked={checked} onClick={()=>set(!checked)}>按目标照片重算 AI 色彩</Tick>
    <p className="hint">{checked?camera?"根据每张照片的亮度和色偏估算曝光、色温与色调，保留手动偏移。":"优先使用目标原片的 AI 缓存，未匹配时按照片估算。保留手动修改的参数。":"默认沿用当前照片的调色数值。"}</p>
  </div>
}

export function SyncDialog({item,items,ids,sync,close}) {
  const [groups,setGroups]=useState(TRANSFER)
  const [range,setRange]=useState(ids.length>1?"selection":"all")
  const targets=items.filter(v=>v.id!==item.id && (range==="all"||ids.includes(v.id)))
  const [adaptive,setAdaptive]=useState(false)
  const [progress,setProgress]=useState(0)
  const [error,setError]=useState("")
  const cancelled=useRef(false)
  useEffect(()=>{cancelled.current=false;return ()=>{cancelled.current=true}},[])
  const recipe=groups.includes(TRANSFER[1])&&aiSource(item.params)
  function cancel(){cancelled.current=true;close()}
  async function submit(){
    if(!adaptive||!recipe)return sync(targets,groups)
    const rebased=new Map()
    let estimates=0
    setError("")
    for(const row of targets){
      if(cancelled.current)return
      setProgress(rebased.size+1)
      try{
        if(row.offline)throw new Error("请先重新链接原片")
        const target=await call("retargetAI",{path:row.path,modified:row.modified,aiLook:item.params.aiLook,cameraLook:item.params.cameraLook,recipe})
        if(cancelled.current)return
        const params=retargetAI(item.params,target)
        if(!params)throw new Error("未找到对应 AI 风格")
        rebased.set(row.id,params)
        if(target.basis!=="matched")estimates++
      }catch(err){
        if(cancelled.current)return
        setProgress(0)
        setError(row.name+" · "+err.message+"。此次同步未更改任何照片。")
        return
      }
    }
    if(!cancelled.current)sync(targets,groups,rebased,estimates)
  }
  function toggle(group){
    setGroups(groups.includes(group)?groups.filter(g=>g!==group):[...groups,group])
  }
  if(progress)return <Dialog title="重算 AI 色彩" close={cancel}>
    <div className="dialog-body"><div className="row"><Busy/>正在分析第 {progress} / {targets.length} 张</div>
      <p className="hint">所有照片完成后统一同步，中途取消会保留原有调整。</p></div>
    <footer><Button onClick={cancel}>取消同步</Button></footer>
  </Dialog>
  return <Dialog title="同步参数" close={cancel}>
    <div className="dialog-body">
      <div className="dialog-photo"><img src={item.thumb} alt=""/><div><strong>{item.name}</strong><p>每张照片独立识别人脸并计算蒙版。</p></div></div>
      <label className="field">应用范围<select value={range} onChange={e=>setRange(e.target.value)}>
        <option value="all">其他全部照片 · {items.length-1} 张</option>
        {ids.length>1 && <option value="selection">其他选中照片 · {ids.length-1} 张</option>}
      </select></label>
      <div className="choices">{Object.keys(GROUPS).map(g=><Tick key={g} checked={groups.includes(g)} onClick={()=>toggle(g)}>{g}</Tick>)}</div>
      {recipe&&<AdaptiveOption camera={!!item?.params?.cameraLook} checked={adaptive} set={setAdaptive}/>}
      {error&&<p className="failure">{error}</p>}
      <p className="hint">同步人像会覆盖目标照片的单人调整。勾选局部调色时，笔刷与渐变按画面比例复制。修复笔触始终保留在当前照片。</p>
    </div>
    <footer><Button onClick={close}>取消</Button><Button className="primary" icon={CopySimple} disabled={!groups.length||!targets.length} onClick={submit}>同步到 {targets.length} 张</Button></footer>
  </Dialog>
}

export function PresetDialog({item,save,close,scope,local=false}) {
  const [name,setName]=useState("")
  const available=item?.params?.masks?.length?PRESET_FIELDS:TRANSFER
  const [fields,choose]=useState(local?available:TRANSFER)
  const [adaptive,setAdaptive]=useState(false)
  const allowed=fields.includes(TRANSFER[1])&&!!aiSource(item?.params)
  const [asFace,setFace]=useState(scope==="单人")
  const submit=()=>{if(name.trim()&&fields.length)save(name.trim(),fields,asFace,adaptive&&allowed)}
  return <Dialog title="保存为我的预设" close={close}>
    <div className="dialog-body">
      <input className="wide-input" autoFocus placeholder="预设名称" value={name} maxLength={28} onChange={e=>setName(e.target.value)} onKeyDown={e=>{if(e.key==="Enter"&&!e.nativeEvent.isComposing)submit()}}/>
      <div className="choices">{available.map(g=><Tick key={g} checked={fields.includes(g)} onClick={()=>choose(fields.includes(g)?fields.filter(k=>k!==g):[...fields,g])}>{g}</Tick>)}</div>
      {allowed&&<AdaptiveOption camera={!!item?.params?.cameraLook} checked={adaptive} set={setAdaptive}/>}
      {scope!=="所有人"&&fields.includes(TRANSFER[0])&&<Tick checked={asFace} onClick={()=>setFace(!asFace)}>将当前{scope==="单人"?"人物":"分组"}效果作为通用人像参数</Tick>}
      <p className="hint">{fields.includes("局部调色")?"局部调色会替换目标照片的自建蒙版。智能主体重新识别，笔刷和渐变按画面比例应用。":"应用时只替换勾选的类别。原片、裁剪和修复笔触不纳入预设。"}</p>
    </div>
    <footer><Button onClick={close}>取消</Button><Button icon={FloppyDisk} className="primary" disabled={!name.trim()||!fields.length} onClick={submit}>保存</Button></footer>
  </Dialog>
}

export function ExportDialog({items,item,ids,mark,close,notify,project,visible}) {
  const [options,setOptions]=useState(()=>readSaved("snow.output",{quality:96,format:"jpg",edge:0}))
  const [range,setRange]=useState(ids.length>1?"selection":"single")
  const [folder,setFolder]=useState(()=>readSaved("snow.folder",""))
  const [progress,setProgress]=useState(null)
  const [result,setResult]=useState(null)
  const [stopping,setStopping]=useState(false)
  const [error,setError]=useState("")
  const stopped=useRef(false)
  const target=range==="all"?items:range==="visible"?visible:range==="picked"?items.filter(f=>f.flag===1):range==="single"?[item]:items.filter(f=>ids.includes(f.id))
  async function chooseFolder(){
    const path=await call("folder",{label:"选择成片保存目录"})
    if (path){setFolder(path);setError("")}
    return path
  }
  async function run(){
    setError("")
    let output=folder
    if(!output) {
      try {output=await chooseFolder()} catch(error){setError(error.message);return}
      if(!output)return
    }
    store("snow.output",options)
    store("snow.folder",output)
    stopped.current=false
    setProgress({i:0,total:target.length})
    const done=[],failed=[]
    try {
      await call("exporting",{active:true})
      for(const [index,file] of target.entries()){
        if(stopped.current)break
        setProgress({i:done.length+failed.length,total:target.length,file:file.name})
        try{
          const saved=await call("save",{path:file.path,modified:file.modified,params:file.params,folder:output,options:{...options,index:index+1}})
          done.push({...saved,source:file.id})
        } catch(error){
          failed.push({name:file.name,message:error.message})
        }
      }
    } catch(e){failed.push({name:"导出任务",message:e.message})}
    finally {
      await call("exporting",{active:false}).catch(()=>{})
      mark(done.map(v=>v.source))
      const summary={done,failed,skipped:Math.max(0,target.length-done.length-failed.length)}
      await call("recordTask",{name:project,folder:output,payload:summary}).catch(e=>notify(e.message))
      setResult(summary)
      setProgress(null)
    }
  }
  function cancel(){stopped.current=true;setStopping(true)}
  const lossy=["jpg","webp"].includes(options.format)
  return <Dialog title={progress?"正在导出":result?"导出结果":"导出照片"} close={progress?null:close} className="export-dialog">
    {progress?<><div className="dialog-body">
      <Busy>{stopping?"正在完成当前照片":progress.file||"准备导出"}</Busy>
      <progress max={progress.total} value={progress.i}/>
      <p className="hint">已处理 {progress.i} / {progress.total} 张</p></div>
      <footer>{progress.total>1 && <Button disabled={stopping} onClick={cancel}>完成当前张后停止</Button>}</footer></>
    :result?<><div className="dialog-body">
        <div className="success">{result.failed.length?<WarningCircle/>:<CheckCircle/>}已导出 {result.done.length} 张{result.skipped>0?"，跳过 "+result.skipped+" 张":""}</div>
        <div className="files-out scroll">
          {result.done.map(f=><div key={f.path} title={f.path}>{f.path.split(/[\\/]/).pop()} · {f.width} × {f.height}</div>)}
          {result.failed.map(f=><div key={f.name} className="failure">{f.name} · {f.message}</div>)}
        </div>
        <p className="hint path">{folder}</p></div>
        <footer><Button onClick={close}>完成</Button>{!!result.done.length && <Button className="primary" icon={FolderOpen} onClick={()=>call("showFolder",{folder}).catch(e=>notify(e.message))}>打开文件夹</Button>}</footer></>
    :<><div className="dialog-body">
        <label className="field">导出范围<select value={range} onChange={e=>setRange(e.target.value)}>
          <option value="single">当前照片</option>
          {ids.length>1 && <option value="selection">选中的 {ids.length} 张</option>}
          {visible.length<items.length&&<option value="visible">筛选结果 · {visible.length} 张</option>}
          {items.some(r=>r.flag===1)&&<option value="picked">旗标选取 · {items.filter(r=>r.flag===1).length} 张</option>}
          {items.length>1 && <option value="all">全部 {items.length} 张</option>}
        </select></label>
        <div className="field">图像格式<div className="segments">{["jpg","png","tif","webp"].map(format=>
          <button key={format} className={format===options.format?"chosen":""} onClick={()=>setOptions({...options,format})}>{format==="tif"?"TIFF":format.toUpperCase()}</button>)}</div></div>
        {lossy && <Range label="图像质量" min={40} start={96} value={options.quality} onChange={quality=>setOptions({...options,quality})}/>}
        <label className="field">输出尺寸<select value={options.edge} onChange={e=>setOptions({...options,edge:Number(e.target.value)})}>
          <option value={0}>原尺寸（按裁剪结果）</option>
          {[4096,2560,1920,1080].map(n=><option key={n} value={n}>长边不超过 {n} 像素</option>)}
        </select></label>
        <div className="field">保存位置<Button className="outline folder" icon={FolderOpen} onClick={()=>chooseFolder().catch(e=>setError(e.message))}><span dir="rtl" title={folder}>{folder||"选择文件夹"}</span></Button></div>
        <label className="field">文件命名<select value={options.naming||"suffix"} onChange={e=>setOptions({...options,naming:e.target.value})}>
          <option value="suffix">原文件名 + 后缀</option><option value="original">原文件名</option><option value="sequence">自定义前缀 + 序号</option>
        </select></label>
        {options.naming!=="original"&&<label className="field">{options.naming==="sequence"?"前缀":"后缀"}
          <input className="wide-input" value={options.naming==="sequence"?options.prefix??"照片_":options.suffix??"_精修"} maxLength={60}
           onChange={e=>setOptions({...options,[options.naming==="sequence"?"prefix":"suffix"]:e.target.value})}/></label>}
        <label className="field">文字水印<input className="wide-input" maxLength={100} placeholder="可选，放在成片右下角" value={options.watermark||""} onChange={e=>setOptions({...options,watermark:e.target.value})}/></label>
        {options.watermark&&<Range label="不透明度" value={options.waterOpacity??72} onChange={v=>setOptions({...options,waterOpacity:v})}/>}
        <p className="hint">以 sRGB 另存，遇到同名文件自动编号。原片和元数据不会被改写。</p>
        {error && <p className="failure">{error}</p>}
      </div>
      <footer><Button onClick={close}>取消</Button><Button icon={DownloadSimple} className="primary" onClick={run} disabled={!target.length}>导出 {target.length} 张</Button></footer></>}
  </Dialog>
}
