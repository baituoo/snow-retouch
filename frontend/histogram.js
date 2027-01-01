// Count data is 8-bit RGB. At ~250 CSS px, single-code gaps introduced
// by tone mapping otherwise form a regular comb. Average over a narrow,
// symmetric window for display only. Treat black/white clipping as point
// masses – a large 255 bin must never lower the other 255 samples.
export const histogramColors=["#c22f31","#1cc357","#355fff"]

const fine=[1,4,6,4,1]
const gaussian=(radius,sigma)=>Array.from({length:radius*2+1},(_,k)=>Math.exp(-.5*((k-radius)/sigma)**2))
const broad=gaussian(11,3.6)
const windowWeights=gaussian(17,6.1)
function mean(row,i,kernel){
  let sum=0,weight=0
  const offset=(kernel.length-1)/2
  for(let j=0;j<kernel.length;j++){
    const k=Math.max(1,Math.min(row.length-2,i+j-offset))
    weight+=kernel[j]
    sum+=kernel[j]*row[k]
  }
  return sum/weight
}
export function plotSeries(row){
  const end=row.length-1
  // Detect a repeating change of slope over several bins. A smooth source
  // needs very little smoothing, even on a steep part of the graph.
  const rough=row.map((v,i)=>i<2||i>=end-1?0:Math.abs(row[i-1]+row[i+1]-2*v))
  return row.map((v,i)=>{
    if(i===0||i===end)return v
    const wide=mean(row,i,broad),narrow=mean(row,i,fine)
    const frequency=mean(rough,i,windowWeights)/Math.max(1,mean(row,i,windowWeights))
    const t=Math.max(0,Math.min(1,(frequency-.04)/.11))
    return narrow+(wide-narrow)*t*t*(3-2*t)
  })
}
export function histogramPaths(values){
  if(!values?.[0]?.length)return []
  const display=values.map(plotSeries)
  const peak=Math.max(1,...display.flatMap(series=>series.slice(0,-1)))
  return display.map(series=>{
    const scale=255/(series.length-1)
    const y=series.map(v=>+(71.75-71*Math.min(v/peak,1)).toFixed(2))
    // Midpoint quadratic curves have no overshoot at isolated peaks.
    let d="M0 "+y[0]
    for(let i=1;i<series.length-1;i++){
      d+="Q"+(i*scale).toFixed(2)+" "+y[i]+" "+((i+.5)*scale).toFixed(2)+" "+((y[i]+y[i+1])/2).toFixed(2)
    }
    return d+"L255 "+y.at(-1)
  })
}
