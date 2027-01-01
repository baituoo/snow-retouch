import {useState,useEffect,useRef,useMemo} from "react"
import {component,label,createMask,maskRows,writeMask,deleteMask,stack,smart,tools,stageTools,family,isReady} from "./localMasks"
import {selectionRead,readSaved,store} from "./bridge"

const blank={key:null,type:"subject",category:"subject",person:-1,editing:false,link:null,source:0,subtract:false}
export function useLocalMasks(x){
  const p=x.item?.params||{}
  const visible=x.tab==="local"&&x.page==="refine"
  const [state,set]=useState(blank)
  const [list,display]=useState(()=>readSaved("snow.maskList",true))
  const [tiles,cache]=useState({})
  const [brush,configure]=useState({size:90,flow:100,feather:100,density:100})
  const rows=useMemo(()=>maskRows(p),[p])
  const find=(type,person)=>rows.find(r=>r.type===type&&r.category===family(type)&&r.person===person)
  const selected=rows.find(r=>r.key===state.key)
  const ui=selected&&!selected.selection.components[state.source]?{...state,source:0,subtract:false}:state
  const row=selected||(!ui.key&&ui.category!=="custom"?find(ui.type,ui.person):null)
  const current=ui.category==="custom"&&!row?null:row?.selection||stack([component(ui.type,ui.person)])
  const itemKey=x.item?.id
  const waiting=useRef()
  const hovered=useRef(null)
  const memo=useRef(new Map())
  const editing=!!row&&!!current?.components.length&&ui.editing
  const source=current?.components[ui.source]
  const id=row?.id||"area:"+ui.type+":"+ui.person
  const switchList=value=>{display(value);store("snow.maskList",value)}
  const shapes=Object.fromEntries(rows.map(e=>[e.id,e.selection]))
  if(!row&&current)shapes.draft=current
  const fingerprint=JSON.stringify(shapes)
  const revision=x.photo.faceRevision||""
  const tileKey=shape=>revision+"|"+JSON.stringify(shape)
  const picks=useRef(0)
  const active=useRef(null)
  active.current={itemKey,id,mask:x.mask,visible,tool:x.tool,source:ui.source,params:p,revision}
  const previewTile=tiles[row?.id||"draft"]
  function change(patch){set(old=>({...old,...patch}))}
  function showMask(value){clearTimeout(waiting.current);hovered.current=null;x.showMask(value)}
  useEffect(()=>{
    cache({});memo.current.clear();hovered.current=null;set(blank)
    return ()=>clearTimeout(waiting.current)
  },[itemKey,x.item?.modified])
  useEffect(()=>{
    if(!visible){
      clearTimeout(waiting.current)
      if(ui.editing||ui.link)change({editing:false,link:null})
      return
    }
    // "蒙版列表" in the global color panel keeps the current layer selected.
    const requested=x.jump?.section==="预设蒙版"?rows.find(r=>r.id===x.colorZone):null
    if(requested){set({...blank,...focus(requested)});switchList(true)}
    if(x.jump?.section==="match"){
      const part=rows.find(v=>v.custom)
      if(part)set({...blank,...focus(part)})
    }
  },[visible,x.jump])
  useEffect(()=>{
    if(visible&&ui.key&&!selected){
      set(blank);x.showMask(null);x.chooseTool("pan")
    }
  },[visible,ui.key,!!selected])
  useEffect(()=>{
    if(!visible||!itemKey||x.item.offline||!x.photo.ready)return
    let live=true
    const batch={},ready={}
    for(const [key,shape] of Object.entries(shapes)){
      const src=memo.current.get(tileKey(shape))
      if(src)ready[key]=src
      else if(shape.components.some(isReady))batch[key]=shape
    }
    cache(ready)
    if(!Object.keys(batch).length)return
    const timer=setTimeout(()=>{
      selectionRead("maskTiles",x.item,x.photo,{parts:{},stacks:batch}).then(out=>{
        if(!live)return
        for(const [k,src] of Object.entries(out)){
          memo.current.set(tileKey(batch[k]),src)
          if(memo.current.size>160)memo.current.delete(memo.current.keys().next().value)
        }
        cache({...ready,...out})
      }).catch(error=>{if(live)x.notify(error.message)})
    },115)
    return ()=>{live=false;clearTimeout(timer)}
  },[visible,itemKey,x.item?.modified,fingerprint,revision,x.photo.ready])
  function focus(r){return {key:r.key,type:r.type||"subject",category:r.category,person:r.person}}
  function select(r){
    set({...blank,...focus(r)})
    x.chooseTool("pan");showMask(null)
  }
  function choose(type,person=-1,category=family(type)){
    if(ui.link&&ui.category===category&&ui.person===person&&type!==ui.type){
      const link=ui.link.includes(type)?ui.link.filter(t=>t!==type):[...ui.link,type]
      change({link});return
    }
    const hit=find(type,person)
    set({...blank,key:hit?.key||null,type,category,person})
    x.chooseTool("pan");showMask(null)
  }
  function tab(kind){
    choose(kind==="custom"?"subject":kind,kind==="subject"?ui.person:-1,kind)
    if(kind==="custom")set({...blank,category:"custom"})
  }
  function create(type,extra={},enter=false,activate=true){
    if(!x.item||x.item.offline)return
    const custom=family(type)==="custom"
    const person=extra.person??-1
    const created=createMask(type,person,extra,custom)
    const index=p.masks?.length||0
    if(index>=64){x.notify("单张照片最多添加 64 个自建蒙版");return}
    if(custom)created.name="自定义-"+((p.masks||[]).filter(m=>m.custom).length+1)
    x.edit(prev=>({...prev,masks:[...(prev.masks||[]),created]}),null,"创建蒙版 "+created.name)
    x.panel("local")
    set({...blank,key:created.id,category:custom?"custom":family(type),person,type,editing:enter})
    display(true)
    if(enter&&stageTools[type]&&activate&&!extra.sample)x.chooseTool(stageTools[type])
    if(activate&&(isReady(created.components[0])||type==="brush"))showMask("local:"+index)
    return created
  }
  function addMask(type="brush",extra={}){
    const manual=tools.includes(type)||smart.includes(type)
    return create(type,extra,manual&&!extra.points&&!extra.sample)
  }
  function update(changes,token,title){
    if(!current)return
    const viewing=x.mask==="colors:"+id&&["colorEditorsoft","colorEditorlight","colorEditorsample"].includes(token)
    if(!viewing)showMask(null)
    const ids=ui.link||[ui.type]
    const edits=ids.map(type=>{
      const target=type===ui.type?row:find(type,ui.person)
      const draft=!target?createMask(type,ui.person):null
      if(draft&&type===ui.type)change({key:draft.id})
      return {target,draft}
    })
    if((p.masks?.length||0)+edits.filter(v=>v.draft).length>64){
      if(!row)change({key:null})
      return x.notify("单张照片最多添加 64 个自建蒙版")
    }
    const key=token?"roi_"+(row?.key||edits[0].draft?.id)+"_"+token:null
    x.edit(before=>{
      let next=before
      for(const {target,draft} of edits){
        if(target)next=writeMask(next,target,changes)
        else next={...next,masks:[...(next.masks||[]),{...draft,...changes}]}
      }
      return next
    },key,(ids.length>1?"联动调整":row?.name||label(current.components[0]))+" · "+(title||"局部调色"))
    const selectedId=row?.id||"local:"+((p.masks?.length||0)+edits.filter(v=>v.draft).findIndex(v=>v.draft.components[0].type===ui.type))
    if(viewing)showMask("colors:"+selectedId)
    return selectedId
  }
  function patch(selection,token,title="编辑蒙版",preview=true){
    const changes={...selection}
    if(row)x.edit(prev=>writeMask(prev,row,row.custom?changes:{selection:changes}),token?"shape_"+row.key+"_"+token:null,title)
    else{
      const newRow={...createMask(ui.type,ui.person),...changes}
      x.edit(prev=>({...prev,masks:[...(prev.masks||[]),newRow]}),token?"shape_"+newRow.id+"_"+token:null,title)
      change({key:newRow.id})
    }
    if(preview)showMask(row?.id||"local:"+(p.masks?.length||0))
  }
  function replace(changes,token,title,preview=true){
    if(!current||!source)return
    patch({...current,components:current.components.map((v,i)=>i===ui.source?{...v,...changes}:v)},token,title,preview)
  }
  function pickRange(coords){
    const ticket=++picks.current
    x.run(async()=>{
      const rgb=await selectionRead("sampleOriginal",x.item,x.photo,{coords})
      const now=active.current
      if(ticket!==picks.current||!now.visible||now.tool!=="pointColor"||now.itemKey!==itemKey||
          now.id!==id||now.source!==ui.source||now.params!==p||now.revision!==revision)return
      replace({sample:rgb},null,"选择颜色范围")
      x.chooseTool("pan")
    })
  }
  function operation(type,person=-1,minus=ui.subtract){
    if(!current||!row)return
    const components=current.components.slice()
    const elem={...component(type,person),subtract:minus}
    if(!isReady(source)&&source&&ui.source===components.length-1)components.pop()
    if(components.length>=128)return x.notify("当前蒙版的选区数量已达上限")
    if(!components.length)elem.subtract=false
    const index=components.length
    components.push(elem)
    patch({...current,components},null,elem.subtract?"减去选区":"添加选区",true)
    change({source:index,editing:true,link:null,subtract:elem.subtract})
    x.chooseTool(stageTools[type]||"pan")
    showMask(type==="color"?null:id)
  }
  function editAt(n=0,r=row){
    if(x.compact)x.setDrawer(true)
    if(!r){create(ui.type,{person:ui.person},true,false);return}
    const c=r.selection.components[n]
    set({...blank,...focus(r),editing:true,source:n,subtract:!!c?.subtract})
    x.chooseTool(stageTools[c?.type]||"pan")
    showMask(c?.type==="color"?null:r.id)
  }
  function leave(){change({editing:false,subtract:false});x.chooseTool("pan");showMask(null)}
  function remove(r=row){
    if(!r)return
    x.edit(prev=>deleteMask(prev,r),null,"删除蒙版 "+r.name)
    set(blank);x.chooseTool("pan");showMask(null)
  }
  function removeAt(n){
    if(!row)return
    const list=current.components.filter((_,i)=>i!==n)
    if(!list.length)return remove()
    if(list[0].subtract)list[0]={...list[0],subtract:false}
    patch({...current,components:list},null,"删除选区")
    change({source:0,subtract:false});x.chooseTool("pan")
  }
  function toggle(r){
    x.edit(prev=>writeMask(prev,r,{active:r.values.active===false}),null,(r.values.active===false?"启用":"停用")+r.name)
    showMask(null)
  }
  function rename(r,name){
    if(!name?.trim())return
    x.edit(prev=>writeMask(prev,r,{[r.custom?"name":"maskName"]:name.trim().slice(0,40)}),null,"蒙版重命名")
  }
  function copy(r){
    if(!r)return
    if(p.masks?.length>=64)return x.notify("单张照片最多添加 64 个自建蒙版")
    const duplicate={...r.values,...r.selection,id:crypto.randomUUID(),name:r.name+" 副本",custom:true}
    delete duplicate.selection
    x.edit(prev=>({...prev,masks:[...(prev.masks||[]),duplicate]}),null,"复制蒙版")
    set({...blank,key:duplicate.id,category:"custom"})
    showMask(null);x.chooseTool("pan")
  }
  function finishStroke(s){
    if(!editing||!source)return
    if(["paint","erase"].includes(s.mode)){
      const next={...s,amount:brush.flow,feather:brush.feather,density:brush.density}
      replace({strokes:[...(source.strokes||[]),next]},null,s.mode==="erase"?"擦除蒙版":"涂抹蒙版")
    }else if(isReady(source)&&smart.includes(source.type)){
      if(current.components.length>=128)return x.notify("当前蒙版的选区数量已达上限")
      const {points,...settings}=source
      const next={...settings,points:s.points,subtract:ui.subtract}
      change({source:current.components.length})
      patch({...current,components:[...current.components,next]},null,"追加选区")
    }else if(smart.includes(s.mode)||s.points.length===2)replace({points:s.points},null,label(source))
  }
  function hover(target){
    clearTimeout(waiting.current)
    if(!target){
      if(hovered.current){
        if(active.current.mask===hovered.current||!active.current.mask)x.showMask(null)
        hovered.current=null
      }
      return
    }
    if(x.mask||x.tool!=="pan")return
    waiting.current=setTimeout(()=>{
      const now=active.current
      if(now.visible&&now.id===id&&!now.mask&&now.itemKey===itemKey&&now.tool==="pan"){
        hovered.current=target
        x.showMask(target)
      }
    },320)
  }
  return {visible,ui,change,list,switchList,rows,tiles,row,current,source,editing,id,previewTile,tab,select,choose,create,addMask,update,patch,replace,
    pickRange,operation,editAt,leave,remove,removeAt,toggle,rename,copy,finishStroke,showMask,brush,configure,hover}
}
