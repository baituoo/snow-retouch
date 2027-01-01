import {uid} from "./library"

export function artwork(x) {
  const layers=x.item?.params.layers||[]
  const i=Math.min(layers.length-1,Math.max(0,x.activeLayer))
  const layer=layers[i]
  const save=(next,title,key)=>x.edit({layers:next},key,title)
  const select=n=>{
    x.setActiveLayer(Math.max(0,Math.min(layers.length-1,n)))
    x.setMoveLayer(true)
  }
  function add(type,info={}){
    const next={type,active:true,opacity:100,x:50,y:50,size:30,angle:0,color:"#ffffff",...info,id:uid()}
    save([...layers,next],"添加图层")
    x.setActiveLayer(layers.length);x.setMoveLayer(true)
  }
  function update(index,values,key,label){
    if(!layers[index])return
    if(layers[index].locked&&!Object.hasOwn(values,"locked")&&!Object.hasOwn(values,"active"))return
    save(layers.map((l,n)=>n===index?{...l,...values}:l),label||"编辑图层",key?"layer"+index+key:null)
  }
  const apply=(values,key,label)=>update(i,values,key,label)
  function move(step) {
    if(!layer||layer.locked||i+step<0||i+step>=layers.length)return
    const next=layers.slice()
    next.splice(i,1);next.splice(i+step,0,layer)
    select(i+step);save(next,"调整图层顺序")
  }
  function remove() {
    if(!layer)return
    if(layer.locked)return x.notify("请先解锁图层")
    save(layers.filter((_,n)=>n!==i),"删除图层")
    select(i-1)
  }
  function duplicate(item=layer) {
    if(!item)return
    add(item.type,{...item,x:Math.min(item.x+4,100),y:Math.min(item.y+3,100),locked:false})
  }
  return {layers,layer,i,select,move,apply,update,add,remove,duplicate}
}

export function layerShortcut(x,e,k,ctrl,shift,alt){
  if(x.page!=="creative"||x.tab!=="creative")return false
  const {layer,i,select,move,apply,remove,duplicate}=artwork(x)
  const code=e.code
  if(ctrl&&k==="e"&&!alt&&!shift)x.navigate("refine")
  else if(k==="v"&&!ctrl&&!alt)x.setMoveLayer(true)
  else if(k==="h"&&!ctrl&&!alt)x.setMoveLayer(false)
  else if(ctrl&&k==="c"&&layer){x.layerClipboard.current=layer;x.notify("已复制图层")}
  else if(ctrl&&k==="v"&&x.layerClipboard.current)duplicate(x.layerClipboard.current)
  else if(alt&&code==="BracketLeft")select(i-1)
  else if(alt&&code==="BracketRight")select(i+1)
  else if(ctrl&&code==="BracketLeft")move(-1)
  else if(ctrl&&code==="BracketRight")move(1)
  else if(ctrl&&code==="Slash"&&layer)apply({locked:!layer.locked},null,layer.locked?"解锁图层":"锁定图层")
  else if(ctrl&&code==="Comma"&&layer)apply({active:!layer.active},null,layer.active?"隐藏图层":"显示图层")
  else if(k==="delete"||k==="backspace"){
    if(ctrl)x.navigate("refine")
    else if(layer)remove()
  }else if(!ctrl&&k==="escape"&&x.moveLayer&&layer&&!x.focus)x.setMoveLayer(false)
  else if(shift&&k==="v")x.panel("history")
  else if(!ctrl&&!alt&&e.code==="KeyC")x.panel("crop")
  else return false
  e.preventDefault()
  return true
}
