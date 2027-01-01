// Apply the amount to the unrounded common (whole image) measurements.
// Mask strength and fixed adjustments stay at their measured values.
import flags from "../app/flags.json"

const scalar={
  3000:"exposure",21001:"brightness",3002:"contrast",3003:"highlights",3004:"shadows",
  3006:"saturation",3020:"whites",3021:"blacks",44799:"texture",3022:"clarity",
  90152:"dehaze",90014:"vibrance",90016:"sharp",90062:"denoise",90065:"colorDenoise",
  8200:"grain",3007:"warmth",3008:"tint",8201:"grainSize",8202:"grainSharp",8204:"grainColor",
  8205:"grainShadow",8206:"grainMid",8207:"grainHigh",90063:"denoiseDetail"
}
const wheels=["mid","shadow","high","all"]
const components=[91006,91005,91003,91004]
function supported(k){
  return Number.isInteger(k)&&Object.hasOwn(flags,k)&&(Object.hasOwn(scalar,k)||
    k>=91170&&k<=91193||k>=91000&&k<=91006||k>=30098&&k<=30133||
    k===91150||k===91151||k>=91152&&k<=91163&&(k-91152)%3!==0)
}
export function validMotion(m){
  if(!m||typeof m!=="object"||Array.isArray(m))return
  const out={}
  if(m.values!==undefined){
    if(!Array.isArray(m.values)||m.values.length>128)return
    const seen=new Set()
    for(const row of m.values){
      if(!Array.isArray(row)||row.length!==3||!row.every(Number.isFinite))return
      const [k,delta,slope]=row
      if(!supported(k)||seen.has(k)||Math.abs(delta)>1||Math.abs(slope)>1)return
      seen.add(k)
    }
    out.values=m.values
  }
  if(m.curves!==undefined){
    if(!m.curves||typeof m.curves!=="object"||Array.isArray(m.curves))return
    const curves={}
    for(const [key,points] of Object.entries(m.curves)){
      if(!["r","g","b","rgb","lum"].includes(key)||!Array.isArray(points)||points.length<2||points.length>512)return
      let last=-1
      for(const row of points){
        if(!Array.isArray(row)||row.length!==3||!row.every(Number.isFinite))return
        const [x,y,slope]=row
        if(!Number.isInteger(x)||x<=last||x>255||y< -255||y>510||Math.abs(slope)>255)return
        last=x
      }
      curves[key]=points
    }
    out.curves=curves
  }
  if(Number.isInteger(m.wbType)&&m.wbType>=0&&m.wbType<=8)out.wbType=m.wbType
  return out.values?.length||Object.keys(out.curves||{}).length?out:undefined
}

function rounded(n){
  // The native reader rounds the displayed scalar to five decimals and
  // then to the nearest integer, with exact ties going to the even one.
  const number=Number(n.toFixed(5)),lower=Math.floor(number)
  return number-lower===.5?lower+(lower&1):Math.round(number)
}

function write(obj,key,value){
  if(value===undefined)delete obj[key]
  else obj[key]=value
}
function setGroup(out,key,channel,value){
  const group={...out[key]}
  write(group,channel,value)
  write(out,key,Object.keys(group).length?group:undefined)
}
function setLeaf(out,key,channel,name,value){
  const group={...out[key]?.[channel]}
  write(group,name,value)
  setGroup(out,key,channel,Object.keys(group).length?group:undefined)
}

export function measuredAt(low,motion,amount){
  const result={...low},level=amount*.01
  let breaks,hasWB=false
  for(const [k,delta,slope] of motion.values||[]){
    const [min,max,neutral]=flags[k]
    const fraction=Math.max(0,Math.min(1,Math.max(0,neutral)+slope*level+delta))
    const n=rounded(min+(max-min)*fraction)
    const allowZero=k>=8201&&k<=8207||k>=91000&&k<=91002||k===91151||k===90063
    const value=Math.abs(fraction-neutral)<.00001||!n&&!allowZero?undefined:n||0
    if(scalar[k]){
      write(result,scalar[k],value)
      if(k===3007||k===3008)hasWB=true
    }else if(k>=91170&&k<=91193){
      const index=Math.floor((k-91170)/3)
      const row=(result.hsl?.[index]||[0,0,0]).slice()
      row[(k-91170)%3]=value??0
      setGroup(result,"hsl",index,row.some(Boolean)?row:undefined)
    }else if(k>=91003&&k<=91006){
      setGroup(result,"paramCurve",components.indexOf(k),value)
    }else if(k>=91000&&k<=91002){
      breaks??=(low.curveRanges||[25,50,75]).slice()
      breaks[k-91000]=value??(k-90999)*25
    }else if(k>=30098&&k<=30133){
      setLeaf(result,"selective",Math.floor((k-30098)/4),"cmyk"[(k-30098)%4],value)
    }else if(k===91150||k===91151){
      setGroup(result,"grade",k===91150?"balance":"blend",value)
    }else if(k>=91152&&k<=91163){
      setLeaf(result,"grade",wheels[Math.floor((k-91152)/3)],"hsl"[(k-91152)%3],value)
    }
  }
  if(breaks){
    const [a,b,c]=breaks
    write(result,"curveRanges",0<a&&a<b&&b<c&&c<100?breaks:undefined)
  }
  if(hasWB)write(result,"wbType",motion.wbType??(result.warmth||result.tint?8:undefined))
  for(const [key,points] of Object.entries(motion.curves||{})){
    const row=points.map(([x,start,slope])=>[x,Math.max(0,Math.min(255,Math.floor(start+slope*level+1e-8)))])
    const edited=row[0][0]!==0||row.at(-1)[0]!==255||row.some(([x,y])=>x!==y)
    setGroup(result,"curves",key,edited?row:undefined)
  }
  return result
}
