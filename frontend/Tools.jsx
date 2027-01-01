import React,{useState} from "react"
import {Plus,Minus,PaintBrush,Eraser,ArrowCounterClockwise,ArrowClockwise,FlipHorizontal,FlipVertical,Prohibit,
  Trash,Check,Eye,EyeSlash,ImageSquare,ArrowUp,ArrowDown,SelectionPlus,CursorClick,Circle,Gradient,Palette,Sun,
  TShirt,Person,Image as IconImage,Bandaids,Hand,Stamp,Drop,Sparkle,LinkSimple,CopySimple,PaintBucket,FloppyDisk,TextT,Stack,FrameCorners} from "@phosphor-icons/react"
import {Section,Button,Range} from "./shared"
import {Group,Controls,MaskToggle,Toggle,ColorWell,Segments} from "./Controls"
import {sceneRows,cropKeys,clothRows,expandRows} from "./parameters"
import {LevelButton} from "./AdvancedColor"
import {artwork} from "./art"
import {LockSimple,LockSimpleOpen} from "@phosphor-icons/react"

function BrushSettings({x}) {
  return <>
    <Range label="笔刷大小" min={4} max={300} start={32} value={x.brush} onChange={x.setBrush}/>
    <Range label="力度" min={1} max={100} start={65} value={x.strength} onChange={x.setStrength}/>
  </>
}
function ToolButtons({x,items}) {
  return <div className="tool-choices">{items.map(([id,label,Icon])=>
    <button key={id} className={x.tool===id?"chosen":""} onClick={()=>x.chooseTool(id)}><Icon size={17}/>{label}</button>)}</div>
}
export function Background({x}){
  const p=x.item?.params||{},edit=x.edit
  const palette=["#ffffff","#dedbd6","#313337","#428bd8","#c82f38","#96b9dc","#f0d9bf"]
  const reset=()=>edit({backdrop:"",backImage:null,backThumb:null,backName:null,backdropB:null,backOpacity:100,backEdge:0,backShadow:0},null,"还原背景")
  return <>
    <Group title="背景调整" rows={sceneRows} values={p} apply={edit} extra={<MaskToggle x={x} name="background"/>}/>
    <Section title="证件照换背景" name="backdrop" reset={reset} extra={<MaskToggle x={x} name="subject"/>}>
      <div className="controls-card">
        <div className="swatches row"><button title="保留原背景" onClick={reset}><Prohibit size={19}/></button>
          {palette.map((c,i)=><button key={c} title={["白色","暖灰","深灰","蓝色","红色","浅蓝","米色"][i]} className={p.backdrop===c?"chosen":""}
            style={{backgroundColor:c}} onClick={()=>edit({backdrop:c,backImage:null,backThumb:null},null,"更换底色")}/>)}
        </div>
        <ColorWell label="自定义颜色" value={p.backdrop||"#ffffff"} change={c=>edit({backdrop:c,backImage:null},"backdrop")}/>
        <Button icon={ImageSquare} className="outline full" onClick={()=>x.chooseAsset(asset=>edit({backImage:asset.path,backThumb:asset.thumb,backName:asset.name,backdrop:"",backdropB:null},null,"更换背景图"))}>选择背景图片</Button>
        {p.backImage&&<div className="ref-item row"><img src={p.backThumb} alt=""/><span className="ellipsis">{p.backName}</span></div>}
        {p.backdrop&&<><Toggle label="渐变" value={!!p.backdropB} onChange={v=>edit({backdropB:v?"#ffffff":null},null,"渐变背景")}/>
          {p.backdropB&&<ColorWell label="下方颜色" value={p.backdropB} change={v=>edit({backdropB:v},"backdropB","渐变背景")}/>}</>}
        {(p.backImage||p.backdrop)&&<Controls values={p} apply={edit} rows={[["backOpacity","不透明度",0,100,"","",100],["backEdge","边缘调整",-100],["backShadow","保留阴影"]]}/>}
      </div>
    </Section>
    <Section title="换天空" reset={()=>edit({sky:null},null,"还原天空")} extra={<MaskToggle x={x} name="sky"/>}>
      <div className="controls-card">
        <p className="hint">从画面上沿查找连续的浅色或蓝色天空，先查看蒙版确认范围。</p>
        <div className="ratios">{[["blue","蓝天"],["sunset","霞光"],["night","夜空"]].map(([id,name])=><button key={id} className={p.sky===id?"chosen":""} onClick={()=>edit({sky:id},null,"换天空 · "+name)}>{name}</button>)}</div>
        <Button className="outline full" onClick={()=>x.chooseAsset(a=>edit({sky:a.path},null,"自定义天空"))}>从本机选择天空</Button>
        {p.sky&&<Controls values={p} apply={edit} rows={[["skyOpacity","不透明度",0,100,"","",85],["skyPosition","垂直位置",-100]]}/>}
      </div>
    </Section>
  </>
}
export function CropTools({x}){
  const {edit}=x,p=x.item?.params||{}
  const ratios=["original","1:1","4:5","3:4","2:3","3:2","4:3","16:9","9:16","5:7","7:5","2:1"]
  const reset=()=>edit(Object.fromEntries(cropKeys.map(k=>[k,undefined])),null,"还原裁剪")
  const [rw,setW]=useState("3"),[rh,setH]=useState("5")
  return <>
    <Section title="裁剪" reset={reset}><div className="controls-card">
      <div className="ratios">{ratios.map(r=><button key={r} className={(p.ratio||"original")===r?"chosen":""}
        onClick={()=>edit({ratio:r,cropX:50,cropY:50},null,"裁剪比例")}>{r==="original"?"原图":r}</button>)}</div>
      <div className="custom-ratio row">
        <input type="number" min="1" max="9999" aria-label="自定义比例宽" value={rw} onChange={e=>setW(e.target.value)}/>∶
        <input type="number" min="1" max="9999" aria-label="自定义比例高" value={rh} onChange={e=>setH(e.target.value)}/>
        <Button className="outline" disabled={![rw,rh].every(n=>Number.isInteger(+n)&&n>=1&&n<=9999)}
          onClick={()=>edit({ratio:(+rw)+":"+(+rh),cropX:50,cropY:50},null,"自定义比例")}>应用比例</Button>
      </div>
      <Controls values={p} rows={[["cropZoom","裁切倍率",100,400,"","percent",100],["cropX","水平位置",0,100,"","",50],["cropY","垂直位置",0,100,"","",50]]} apply={edit}/>
      <p className="hint">拖动网格角点缩放裁切范围。画面有裁切余量时，拖动照片调整位置。</p>
      <p className="crop-size">{x.photo.width||"–"} × {x.photo.height||"–"} px</p>
    </div></Section>
    <Section title="旋转" reset={()=>edit({rotate:0,angle:0,mirror:false,flipY:false},null,"还原旋转")}><div className="controls-card">
      <div className="transform-grid">
        {[[ArrowCounterClockwise,"向左旋转",{rotate:((p.rotate||0)+3)%4}],[ArrowClockwise,"向右旋转",{rotate:((p.rotate||0)+1)%4}],
          [FlipHorizontal,"水平翻转",{mirror:!p.mirror}],[FlipVertical,"垂直翻转",{flipY:!p.flipY}]].map(([Icon,label,v])=>
          <Button key={label} title={label} className="block icon" icon={Icon} onClick={()=>edit(v,null,label)}/>)}
      </div>
      <Range label="旋转角度" min={-450} max={450} format="tenths" value={Math.round((p.angle||0)*10)} onChange={angle=>edit({angle:angle/10},"angle")}/>
      <LevelButton x={x}/>
      <div className="row"><Button className="outline full" onClick={()=>x.setGuides(x.guides.length?[]:["h","v"].flatMap(dir=>[1/3,2/3].map(pos=>({dir,pos}))))}>{x.guides.length?"隐藏参考线":"显示参考线"}</Button></div>
    </div></Section>
    <Section title="扩展画布" reset={()=>edit(Object.fromEntries(expandRows.map(([k])=>[k,0])),null,"取消扩展")}>
      <div className="controls-card">
        <Segments value={p.extendMode||"reflect"} change={extendMode=>edit({extendMode},null,"填充方式")} options={[["reflect","镜像"],["soft","柔化"],["stretch","延伸"],["color","纯色"]]}/>
        {p.extendMode==="color"&&<ColorWell label="填充颜色" value={p.extendColor||"#eeeeee"} change={extendColor=>edit({extendColor},"extendColor","填充颜色")}/>}
        <Controls values={p} rows={expandRows} apply={edit}/>
        <p className="hint">按裁剪后短边的百分比，向外补充画布。</p>
      </div>
    </Section>
    <Button className="primary full" onClick={()=>x.panel("portrait")}>完成裁剪</Button>
  </>
}
const manual=[
  ["heal","污点修复",Bandaids,"轻点或涂抹小瑕疵，使用邻近纹理修复。"],
  ["patch","修补",SelectionPlus,"先单击取样位置，再涂抹目标。自动匹配局部明暗。"],
  ["clone","仿制图章",Stamp,"先单击取样位置，再涂抹目标。按住 Alt 可重新取样。"],
  ["liquify","液化",Drop,"拖动画笔轻推像素，减小力度可以细调。"],
  ["remove","智能消除",Sparkle,"用画笔覆盖要去除的小物体。复杂背景建议分几笔处理。"],
  ["protect","还原",Eraser,"涂抹需保留的皮肤纹理，减弱自动修肤效果。"],
  ["edge","祛边",PaintBrush,"沿人像边缘涂抹，修正边缘亮线和色边。"],
  ["pointer","AI 点修",CursorClick,"点选人脸、衣物、背景或任意位置，按识别结果选择修图工具。"],
]
export function Manual({x,pet=false}){
  const p=x.item?.params||{}, strokes=p.strokes||[]
  const options=pet?[["petHair","祛碎毛",PaintBrush,"只涂抹要柔化的零散毛发。"],["petEye","亮眼",Eye,"在宠物虹膜上轻扫，提升局部亮度和颜色。"],["petGlint","眼神光",Sparkle,"小笔刷点按眼球上方，添加柔和反光。"]]:manual
  const match=options.find(o=>o[0]===x.tool)
  const filter=s=>options.some(([id])=>s.mode===id)
  const count=strokes.filter(filter).length
  return <>
    <Section title={pet?"宠物美化 · 手动选区":"手动工具"} reset={()=>x.edit({strokes:strokes.filter(s=>!filter(s))},null,"清空笔触")}>
      <ToolButtons x={x} items={options}/>
      {match&&<div className="controls-card">
        <h4>{match[1]}</h4><p className="hint">{match[3]}</p>
        {x.tool!=="pointer"&&<BrushSettings x={x}/>}
        {["clone","patch"].includes(x.tool)&&x.clone&&<Button className="outline full" onClick={()=>x.setClone(null)}>重新取样</Button>}
      </div>}
      {!!count&&<Button icon={ArrowCounterClockwise} className="outline full" onClick={()=>x.edit({strokes:strokes.filter((_,i)=>i!==strokes.findLastIndex(filter))},null,"撤回上笔")}>撤回上笔 · {count}</Button>}
    </Section>
    <Button className="block full" icon={Hand} onClick={()=>x.chooseTool("pan")}>返回抓手</Button>
  </>
}


export function Creative({x}){
  const {layers,i,layer,add,apply,move,duplicate,remove,select}=artwork(x)
  return <>
    <Section title="创意图层">
      <div className="tool-choices">
        <button onClick={()=>x.chooseAsset(a=>add("photo",{path:a.path,name:a.name,thumb:a.thumb}))}><ImageSquare size={16}/>图片</button>
        <button onClick={()=>add("text",{text:"像素雪糕",size:7,y:84})}><TextT size={16}/>文字</button>
        <button onClick={()=>add("frame",{size:4})}><FrameCorners size={16}/>相框</button>
      </div>
      <div className="layer-list">{layers.map((l,n)=><button key={l.id} className={"row "+(n===i?"chosen":"")} onClick={()=>select(n)}>
        {l.type==="photo"?<img src={l.thumb} alt=""/>:l.type==="text"?<TextT size={16}/>:<FrameCorners size={16}/>}
        <span className="ellipsis">{l.type==="text"?l.text||"文字":l.name||"相框"}</span><span className="fill"/>{l.locked&&<LockSimple size={14}/>}{!l.active&&<EyeSlash size={14}/>}</button>).reverse()}
        <div className="row"><Stack size={16}/>精修底图</div>
      </div>
      {layer&&<div className="row">
        <Button icon={layer.active?Eye:EyeSlash} title="显示或隐藏图层" className="icon" onClick={()=>apply({active:!layer.active})}/>
        <Button icon={layer.locked?LockSimple:LockSimpleOpen} title="锁定或解锁 · Ctrl + /" active={layer.locked} className="icon" onClick={()=>apply({locked:!layer.locked},null,layer.locked?"解锁图层":"锁定图层")}/>
        <Button icon={ArrowUp} title="上移图层" className="icon" disabled={layer.locked||i===layers.length-1} onClick={()=>move(1)}/>
        <Button icon={ArrowDown} title="下移图层" className="icon" disabled={layer.locked||!i} onClick={()=>move(-1)}/>
        <Button icon={CopySimple} title="复制图层" className="icon" onClick={()=>duplicate()}/>
        <span className="fill"/><Button icon={Trash} title="删除图层" className="icon" disabled={layer.locked} onClick={remove}/>
      </div>}
    </Section>
    {layer?<Section title="图层属性"><fieldset disabled={!!layer.locked} className="controls-card layer-settings">
      {layer.type==="text"&&<>
        <input className="wide-input" aria-label="文字内容" maxLength={120} value={layer.text} onChange={e=>apply({text:e.target.value},"text","编辑文字")}/>
        <select className="dark-select" aria-label="字体" value={layer.font||"regular"} onChange={e=>apply({font:e.target.value},null,"更换字体")}>
          {[["regular","微软雅黑"],["bold","微软雅黑 · 粗体"],["light","微软雅黑 · 细体"],["song","宋体"],["kai","楷体"],["hei","黑体"]].map(([id,name])=><option value={id} key={id}>{name}</option>)}
        </select>
        <Toggle label="文字描边" value={layer.stroke} onChange={stroke=>apply({stroke},null,"文字描边")}/>
        {layer.stroke&&<ColorWell label="描边颜色" value={layer.strokeColor||"#101010"} change={strokeColor=>apply({strokeColor},"strokeColor","描边颜色")}/>}
      </>}
      {layer.type==="photo"&&<Segments value={layer.cutout||"rect"} change={cutout=>apply({cutout},null,"图层形状")} options={[["rect","原图"],["rounded","圆角"],["oval","椭圆"],["fade","渐隐"]]}/>}
      {layer.type!=="photo"&&<ColorWell value={layer.color} change={color=>apply({color},"color","图层颜色")}/>}
      <select className="dark-select" aria-label="混合模式" value={layer.blend||"normal"} onChange={e=>apply({blend:e.target.value},null,"混合模式")}>
        {[["normal","正常"],["multiply","正片叠底"],["screen","滤色"],["overlay","叠加"],["darken","变暗"],["lighten","变亮"]].map(([id,name])=><option value={id} key={id}>{name}</option>)}
      </select>
      {layer.type!=="frame"&&<div className="row">
        <Button className="outline full" onClick={()=>apply({x:50,y:50},null,"图层居中")}>居中</Button>
        <Button className="outline full" active={layer.flip} onClick={()=>apply({flip:!layer.flip},null,"水平翻转")}>水平翻转</Button>
      </div>}
      <Controls values={layer} apply={apply} rows={[
        ["opacity","不透明度",0,100,"","",100],["size",layer.type==="frame"?"边框宽度":"大小",1,layer.type==="photo"?160:layer.type==="frame"?25:45,"","",layer.type==="text"?7:layer.type==="frame"?4:30],
        ...layer.type==="frame"?[]:[["x","水平位置",0,100,"","",50],["y","垂直位置",0,100,"","",50],["angle","旋转角度",-180,180]]
      ]}/>
      <p className="hint">{layer.locked?"图层已锁定":layer.type==="frame"?"调整边框宽度和混合模式。":"按 V 移动，拖动四角缩放，拖动上方圆点旋转。按 H 切换抓手。"}</p>
    </fieldset></Section>:<p className="tools-tip">添加照片、文字或相框。图层与原始精修参数分开保存，导出时合成。</p>}
    <Button className="primary full" onClick={()=>x.navigate("refine")}>应用至精修</Button>
  </>
}
