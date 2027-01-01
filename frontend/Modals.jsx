import React,{useState,useEffect,useRef} from "react"
import {ArrowRight,Keyboard,FolderOpen,SlidersHorizontal,Star,CheckCircle,
  MagnifyingGlass,DownloadSimple,Sparkle,LockSimple,Plus,ClockCounterClockwise,Check,Camera,WarningCircle,Images} from "@phosphor-icons/react"
import {Dialog,Button,Tick,Busy,Range} from "./shared"
import {LABELS,groups,portraitRows,colorRows,postRows,clothRows,sceneRows,perspectiveRows,expandRows} from "./parameters"
import {call} from "./bridge"
import {features,ProjectName,dateText} from "./Home"
import {ExportDialog,PresetDialog,SyncDialog} from "./Dialogs"
import {InfoDialog} from "./Gallery"
import {UniformDialog} from "./AdvancedColor"

const taskRows=[
  ...portraitRows.flatMap(([title,rows])=>rows.map(r=>[r,"portrait","人像 · "+title])),
  ...colorRows.flatMap(([title,rows])=>rows.map(r=>[r,"color","调色 · "+title])),
  ...sceneRows.map(r=>[r,"image","图像 · 背景调整"]),
  ...clothRows.map(r=>[r,"clothes","衣物"]),
  ...postRows.map(r=>[r,"post","后调色"])
  ,...perspectiveRows.map(r=>[r,"color","调色 · 透视矫正"])
  ,...expandRows.map(r=>[r,"crop","裁剪 · 扩展画布"])
  ,...["白平衡","影调","色阶","曲线","HSL","色彩编辑器","可选颜色","颜色分级","校准","镜头调整","透视矫正","创意色彩"].map(k=>[[k,k],"color","色彩调节"])
  ,...["裁剪","旋转","扩展画布"].map(k=>[[k,k],"crop","裁剪旋转"])
]
function Search({ctx:x}) {
  const [q,setQ]=useState("")
  const [index,setIndex]=useState(0)
  const ref=useRef()
  const simplified=t=>t.replace(/\s/g,"").toLowerCase()
  const text=simplified(q)
  const results=features.filter(f=>simplified(f[0]+f[3]).includes(text)).map(f=>({name:f[0],hint:f[3],run:()=>x.runFeature(f),Icon:f[2]}))
  for(const [r,tab,name] of taskRows) {
    if(!text||!simplified(r[1]+name).includes(text))continue
    if(results.some(o=>o.name===r[1]))continue
    results.push({name:r[1],hint:name,Icon:SlidersHorizontal,run:()=>x.runFeature([r[1],tab,null,"",r[0]])})
  }
  function activate(i){
    if(!results[i])return
    x.close();results[i].run()
  }
  useEffect(()=>{ref.current?.children[index]?.scrollIntoView({block:"nearest"})},[index])
  return <Dialog className="find-dialog" title={x.dialog==="assistant"?"像素助手 · 本地功能导航":"搜索功能"} close={x.close}>
    <div className="dialog-body">
      <input autoFocus className="wide-input" placeholder="搜索控件或工具，如磨皮、曝光、裁剪" value={q}
        onChange={e=>{setQ(e.target.value);setIndex(0)}} onKeyDown={e=>{
          if(e.nativeEvent.isComposing)return
          if(e.key==="Enter")activate(index)
          if(e.key.startsWith("Arrow")){e.preventDefault();setIndex(n=>Math.max(0,Math.min(results.length-1,n+(e.key==="ArrowUp"?-1:1))))}
        }}/>
      <div className="find-list scroll" ref={ref}>{results.map(({name,hint,Icon},i)=><button className={"row "+(i===index?"active":"")} key={i} onClick={()=>activate(i)}>
        <Icon size={17}/>{name}<div className="fill"/><small>{hint}</small><ArrowRight size={14}/></button>)}
        {!results.length&&<p className="hint">没有找到匹配项，可输入功能名的部分文字。</p>}
      </div>
    </div>
  </Dialog>
}
function TaskList({close}){
  const [rows,setRows]=useState(null)
  const [error,setError]=useState("")
  useEffect(()=>{call("tasks").then(setRows).catch(e=>setError(e.message))},[])
  return <Dialog title="导出列表" close={close} className="task-dialog">
    <div className="dialog-body">
      {error&&<span className="failure">{error}</span>}
      {!rows&&!error&&<Busy>读取导出记录</Busy>}
      {rows?.length===0&&<div className="empty-state"><DownloadSimple size={36} weight="light"/>暂无导出记录</div>}
      {rows?.map(r=><div className="task" key={r.id}>
        <div className="row"><b className="ellipsis">{r.name}</b><span className="fill"/><small>{dateText(r.created)}</small>
          <Button icon={FolderOpen} title="打开导出文件夹" className="icon" onClick={()=>call("showFolder",{folder:r.folder}).catch(e=>setError(e.message))}/></div>
        <details><summary>成功 {r.payload.done.length} 张　失败 {r.payload.failed.length} 张　跳过 {r.payload.skipped} 张</summary>
          {r.payload.done.map((v,i)=><p className="hint path" key={i}>{v.path}　{v.width} × {v.height}</p>)}
          {r.payload.failed.map((v,i)=><div key={i} className="failure">{v.name} · {v.message}</div>)}</details>
      </div>)}
    </div>
  </Dialog>
}
function Help({x}) {
  const keys=[
    ["新建项目 / 打开项目","Ctrl + N / O"],["主页 / 图库 / 精修","Ctrl + Shift + 0 / 1 / 2"],
    ["选择全部 / 取消多选","Ctrl + A / D"],["进入精修 / 搜索功能","D / Ctrl + F"],["挑选 / 排除 / 清除旗标","P / X / U"],
    ["星级 / 清空星级","1 – 5 / 0"],["红、黄、绿、蓝色标","6 – 9"],
    ["切换照片 / 虚拟副本","方向键 / Ctrl + ' "],["查看原图","长按单视图照片或按住空格"],["滑动对比","视图菜单或反引号"],
    ["触屏缩放 / 平移","双指捏合或双指拖动照片"],["左右半屏","拖动标题栏到屏幕左边或右边"],
    ["全屏 / 标签布局","F / Shift + F"],["缩放 / 合适","Ctrl + 加减 / Ctrl + 0"],
    ["色彩风格 / 调色 / 局部调色","Ctrl + E / E / Ctrl + W"],["人像 / 图像 / 衣物 / 裁剪","R / T / Y / C"],
    ["切换人像分组 / 分组管理","Shift + 1 – 6 / Shift + A"],["点修 / 液化 / 污点修复","A / N / J"],
    ["仿制图章 / 修补 / 抓手","S / Shift + J / H"],["取样源 / 调整画笔","Alt + 单击 / [ ]"],
    ["画笔 / 线性渐变 / 径向渐变","K / G / Ctrl + J"],["亮度范围 / 颜色范围","L / Shift + C"],
    ["预设 / 历史","Shift + S / V"],["复制 / 粘贴效果","Ctrl + C / V"],["同步参数","Ctrl + Shift + S"],
    ["单图撤销 / 重做","Ctrl + Z / Ctrl + Shift + Z"],["项目撤销 / 重做","Ctrl + Alt + Z / 加 Shift"],
    ["导出设置 / 导出列表","Shift + E / Ctrl + S"]
  ]
  return <Dialog title="帮助与偏好设置" close={x.close} className="help-dialog"><div className="dialog-body">
    <div className="row"><LockSimple size={16}/>　照片仅在本机处理 · {x.device}　</div>
    <Tick checked={x.autoImport} onClick={()=>x.setPrefs("import-auto",!x.autoImport)}>导入时应用一键精修</Tick>
    <Tick checked={x.recursive} onClick={()=>x.setPrefs("recursive",!x.recursive)}>导入文件夹时包含子文件夹</Tick>
    <Tick checked={x.showLabels} onClick={()=>x.setPrefs("labels",!x.showLabels)}>显示工具名称</Tick>
    <p className="hint">项目单击选中，双击打开。用 Ctrl 或 Shift 多选，右键可创建副本。双击滑杆复位，单击数值输入。导出按照原始分辨率及裁剪结果重新计算。</p>
    <div className="shortcut-list">{keys.map(([name,key])=><div key={name}><span>{name}</span><kbd>{key}</kbd></div>)}</div>
    <p className="hint">预览最长边 2048 像素。联机拍摄监看指定文件夹，需要相机配套软件将照片保存到该文件夹。像素助手支持本地工具搜索。</p>
  </div></Dialog>
}
function Tether({x}){
  const [error,setError]=useState("")
  async function start(){
    try{
      const folder=await call("folder",{label:"选择相机保存照片的文件夹"})
      if(!folder)return
      const initial=await call("watch",{folder})
      if(x.page==="home")x.enter(await x.lib.create("联机拍摄 "+dateText(Date.now())))
      x.setWatch({folder,initial});x.close();x.notify("已开始监看新增照片")
    }catch(e){setError(e.message)}
  }
  return <Dialog title="联机拍摄 · 监看文件夹" close={x.close}>
    <div className="dialog-body"><p>将相机配套软件的保存位置选为监看文件夹。仅导入开始监看后写入完成的照片，回到主页时停止。</p>
      {x.watch&&<p className="path">{x.watch.folder}</p>}
      {error&&<span className="failure">{error}</span>}
    </div>
    <footer>{x.watch?<Button onClick={()=>{x.setWatch(null);x.close()}}>停止监看</Button>:<Button onClick={x.close}>取消</Button>}<Button className="primary" icon={FolderOpen} onClick={start}>{x.watch?"更换文件夹":"选择文件夹"}</Button></footer>
  </Dialog>
}
export function Modals(x) {
  const {lib,doc,item,sel,dialog:d,close,open,run,notify}=x
  const props={items:doc.items,item,ids:sel.chosen,close}
  if(d==="exit")return <Dialog title="退出像素雪糕？" close={close}>
    <div className="dialog-body"><p>已保存的本地项目下次可以从主页继续编辑。</p>{lib.saveError&&<span className="failure">{lib.saveError}</span>}</div>
    <footer><Button onClick={close}>取消</Button><Button onClick={()=>{close();call("window",{action:"minimize"})}}>最小化</Button>
    <Button className="primary" onClick={()=>run(async()=>{await lib.flush();call("window",{action:"close"})})}>退出</Button></footer>
  </Dialog>
  if(d==="export")return <ExportDialog {...props} visible={sel.visible} notify={notify} project={doc.name} mark={ids=>lib.amend(ids,r=>({...r,done:true}))}/>
  if(d==="sync")return <SyncDialog {...props} sync={x.sync}/>
  if(d==="unify")return <UniformDialog x={x}/>
  if(d==="preset")return <PresetDialog item={item} close={close} save={x.savePreset} scope={x.scope} local={x.tab==="local"}/>
  if(d==="search"||d==="assistant")return <Search ctx={x}/>
  if(d==="link")return <Tether x={x}/>
  if(d==="help")return <Help x={x}/>
  if(d==="tasks")return <TaskList close={close}/>
  if(d==="faces"||d.assign)return <Dialog title="人物分组" close={close}>
    <div className="dialog-body"><p className="hint">{d.assign?"请先指定属于「"+d.assign+"」的人物。":""}相同分组共享调整，单人参数优先。预设可沿用同一原片中匹配的人物分组，手动选择「未指定」可取消沿用。</p>
      {!x.photo.analysis?.faces?.length&&<p>当前未识别到人脸</p>}
      {x.photo.analysis?.faces?.map((f,i)=><div className="row" key={i}><img className="person" src={f.thumb} alt=""/>　人物 {i+1}<span className="fill"/>
        <select aria-label={"人物 "+(i+1)+" 分组"} className="dark-select" style={{width:134}} value={item.params.faceGroups?.[i]||""} onChange={e=>x.edit({faceGroups:{...item.params.faceGroups,[i]:e.target.value}},null,"人物分组")}>
          <option value="">未指定</option>{groups.slice(0,5).map(g=><option key={g}>{g}</option>)}</select></div>)}
    </div><footer><Button className="primary" onClick={()=>{if(d.assign&&Object.values(item.params.faceGroups||{}).includes(d.assign))x.setFaceScope(d.assign);close()}}>完成</Button></footer></Dialog>
  if(d.info)return <InfoDialog {...d} close={close}/>
  if(d.offline)return <Dialog title={d.offline.offline==="changed"?"原片已更改":"找不到原片"} close={close}>
    <div className="dialog-body"><p className="path">{d.offline.path}</p><p className="hint">重新选择原片可以保留编辑参数。文件名或内容变化时请核对人脸和手动笔触的位置。</p></div>
    <footer><Button onClick={close}>忽略</Button><Button className="primary" onClick={()=>{close();run(()=>lib.relink(d.offline))}}>重新链接</Button></footer>
  </Dialog>
  if(d.feature)return <Dialog title={d.feature[0]+" · 选择照片"} close={close}>
    <div className="dialog-body">
      <Button className="outline full" icon={FolderOpen} onClick={()=>x.pick("pick",true,d.feature)}>导入新照片</Button>
      {lib.projects.filter(p=>!p.removed&&p.count).map(p=><button key={p.id} className="project-option row" onClick={()=>{close();x.openProject(p.id,d.feature)}}>
        {p.covers[0]&&<img src={p.covers[0]} alt=""/>}<span className="ellipsis">{p.name}</span><span className="fill"/><small>{p.count} 张</small><ArrowRight size={15}/></button>)}
    </div>
  </Dialog>
  if(typeof d==="object"&&"project" in d)return <ProjectName name={d.project?.name} close={close} save={async name=>{
    if(d.project)await lib.change([d.project.id],"rename",name)
    else x.enter(await lib.create(name))
  }}/>
  if(d.ok)return <Dialog title={d.title} close={close}><div className="dialog-body"><p>{d.text}</p></div>
    <footer><Button onClick={close}>取消</Button><Button className="primary" onClick={()=>{close();run(d.ok)}}>{d.label}</Button></footer></Dialog>
  return null
}
