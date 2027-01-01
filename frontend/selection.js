import {useLayoutEffect, useMemo, useRef, useState} from "react"
import {readSaved,store} from "./bridge"

export const marks=["","#ee5a52","#ffcf39","#59bd74","#4993fc","#ad72df"]
export const markNames=["无色标","红色","黄色","绿色","蓝色","紫色"]
export const fileType=item=>item.path.split(".").at(-1).toUpperCase()
export const filters=[
  ["rating","星级",["全部","未标星","1 星及以上","2 星及以上","3 星及以上","4 星及以上","5 星"],(r,n)=>n===1?!r.rating:r.rating>=n-1],
  ["flag","旗标",["全部","选取","排除","无旗标"],(r,n)=>(r.flag||0)===[0,1,-1,0][n]],
  ["color","色标",["全部",...markNames],(r,n)=>(r.color||0)===n-1],
  ["edited","修图状态",["全部","已修图","未修图"],(r,n)=>!!r.edited===(n===1)],
  ["done","导出状态",["全部","已导出","未导出"],(r,n)=>!!r.done===(n===1)],
  ["format","格式",["全部","JPEG","PNG","TIFF","HEIC","WebP","RAW","BMP"],
    (r,n)=>(["","JPG JPEG","PNG","TIF TIFF","HEIF HEIC","WEBP","CR2 CR3 ARW DNG NEF NRW RAF RW2 ORF PEF SRW","BMP"][n]).split(" ").includes(fileType(r))],
  ["direction","构图",["全部","横构图","竖构图","正方形"],(r,n)=>Math.sign(r.width-r.height)===[0,1,-1,0][n]],
  ["quality","挑图结果",["全部","优选","疑似虚焦","疑似闭眼","过曝","欠曝","相似照片","原片异常"],(r,n)=>{
    if(n===7)return !!r.offline
    if(!r.quality)return false
    if(n===1)return !r.quality.tags.length&&r.quality.score>=60
    return r.quality.tags.includes(filters.at(-1)[2][n])
  }]
]
const byName=new Intl.Collator("zh-CN",{numeric:true,sensitivity:"base"})
export const orderKeys=[
  ["name","文件名",(a,b)=>byName.compare(a.name,b.name)],
  ["position","导入顺序",(a,b)=>a.position-b.position],
  ["modified","修改时间",(a,b)=>Number(b.modified)-Number(a.modified)],
  ["rating","星级",(a,b)=>(b.rating||0)-(a.rating||0)],
  ["color","色标",(a,b)=>(a.color||0)-(b.color||0)],
  ["score","挑图评分",(a,b)=>(b.quality?.score||0)-(a.quality?.score||0)]
]
export function useSelection(lib){
  const [filter,setFilter]=useState({})
  const [bar,setBar]=useState(false)
  const [order,setOrder]=useState(()=>readSaved("snow.sort","name"))
  const [reverse,setReverse]=useState(false)
  const [size,setSize]=useState(()=>readSaved("snow.grid",246))
  const [query,setQuery]=useState("")
  const anchor=useRef("")
  const {items,active,ids}=lib.doc
  const visible=useMemo(()=>{
    const test=filters.filter(([key])=>filter[key])
    const rows=items.filter(row=>(!query||row.name.toLowerCase().includes(query.toLowerCase()))&&test.every(([key,,,fn])=>fn(row,filter[key])))
    rows.sort((orderKeys.find(t=>t[0]===order)||orderKeys[0])[2])
    return reverse?rows.reverse():rows
  },[items,filter,order,reverse,query])
  const visibleSet=useMemo(()=>new Set(visible.map(r=>r.id)),[visible])
  const chosen=ids.filter(id=>visibleSet.has(id))
  const selected=new Set(chosen)
  const item=visible.find(r=>r.id===active)
  const index=visible.indexOf(item)
  function clear(){
    setFilter({});setQuery("");setBar(false)
  }
  useLayoutEffect(()=>{
    if(!visible.length)return
    if(!visibleSet.has(active)||chosen.length!==ids.length){
      const id=visibleSet.has(active)?active:chosen[0]||visible[0].id
      lib.select(chosen.length?chosen:[id],id)
    }
  },[visible,active,ids])
  function choose(row,event={}){
    if(!row)return
    const id=row.id
    let values=[id], focus=id
    if(event.shiftKey){
      let start=visible.findIndex(r=>r.id===anchor.current)
      if(start<0)start=Math.max(0,index)
      const end=visible.indexOf(row)
      values=visible.slice(Math.min(start,end),Math.max(start,end)+1).map(r=>r.id)
      focus=visible[start].id
    }else if(event.ctrlKey||event.metaKey){
      values=selected.has(id)?chosen.filter(key=>key!==id):[...chosen,id]
      focus=values.includes(active)?active:values[0]||id
    }else anchor.current=id
    lib.select(values,focus)
  }
  const mark=(field,value,label)=>lib.amend(chosen.length?chosen:item?[item.id]:[],r=>({...r,[field]:value}),label)
  function updateSize(n){
    n=Math.max(112,Math.min(400,Number(n)))
    setSize(n);store("snow.grid",n)
  }
  function sort(val){setOrder(val);store("snow.sort",val)}
  const all=()=>lib.select(visible.map(r=>r.id),item?.id??visible[0]?.id)
  const none=()=>lib.select([],item?.id)
  const move=step=>choose(visible[Math.max(0,Math.min(visible.length-1,index+step))])
  return {item,visible,chosen,selected,filter,bar,setBar,setFilter,order,reverse,setReverse,sort,all,none,clear,choose,
    query,setQuery,mark,move,size,updateSize,index,targets:chosen.length?chosen:item?[item.id]:[]}
}

function distance(a,b) {
  let diff=BigInt("0x"+a)^BigInt("0x"+b),count=0
  while(diff>0n&&count<9){diff&=diff-1n;count++}
  return count
}

// Compare against nearby shots plus exact matches from anywhere in the project.
export function rankSimilar(rows) {
  const seen=new Map()
  const groups=[]
  const results=new Map()
  for(const {id,quality} of rows){
    if(!quality)continue
    const q={...quality,tags:quality.tags.filter(tag=>tag!=="相似照片")}
    results.set(id,q)
    let group=seen.get(q.signature)
    if(!group){
      for(let i=groups.length-1;i>=Math.max(0,groups.length-48);i--){
        if(distance(groups[i].signature,q.signature)<=6){group=groups[i];break}
      }
    }
    if(group){
      if(q.score>group.best.score){
        group.best.tags.push("相似照片")
        group.best=q
      }else q.tags.push("相似照片")
    }else{
      group={signature:q.signature,best:q}
      groups.push(group)
    }
    seen.set(q.signature,group)
  }
  return results
}

