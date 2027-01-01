import React,{useState,useEffect,useRef} from "react"
import {ArrowCounterClockwise,LinkSimple,LinkSimpleBreak,Prohibit,Question,CaretDown} from "@phosphor-icons/react"
import {Button,Range,Tick} from "./shared"
import {Controls,Group,MaskToggle,Toggle,NestedControl} from "./Controls"
import {nested,parentOf} from "./parameters"
import {shapeTabs,legacyTabs,liftZones,liftZonePatch,totalLift,pairedNames,wrinkleRows,rightKeys,plumpPatch} from "./faceSchema"
import {shapeChoice,shapeMatches,shapeScaled} from "./presetLogic"
import recipes from "./recipes.json"

export function SideSlider({row,values,apply,links,setLinks,active=[true,true],extra}){
  const [key,label,min=0,max=100,,,start=0]=row,right=key+"Right"
  const a=values[key]??start,b=values[right]??a
  const canLink=active[0]&&active[1]
  const linked=canLink&&(links[key]??(a===b))
  function change(side,value){
    const pair=linked?{[key]:value,[right]:value}:{[key]:side? a:value,[right]:side?value:b}
    apply(pair,side?right:key,label+(linked?"":side?" · 右":" · 左"))
  }
  return <div className="side-slider" data-key={key} role="group" aria-label={label}>
    <div className="pair-title" onDoubleClick={e=>{if(!e.target.closest("button"))apply({[key]:active[0]?start:a,[right]:active[1]?start:b},null,"重置"+label)}}>
      {label}{["browIn","browOut"].includes(key)&&<small className="new-mark">New</small>}{extra}
    </div>
    <div className="pair-inner">
      <Range label="左" accessibleLabel={label+" · 左"} min={min} max={max} start={start} disabled={!active[0]} value={a} onChange={v=>change(0,v)}/>
      <button className="pair-link" type="button" disabled={!canLink} aria-label={label+"左右联动"} aria-pressed={linked}
        title={linked?"取消左右联动":"开启左右联动，下次调节时同步两侧"} onClick={()=>setLinks(previous=>({...previous,[key]:!linked}))}>
        {linked?<LinkSimple size={16}/>:<LinkSimpleBreak size={16}/>}
      </button>
      <div data-key={right}><Range label="右" accessibleLabel={label+" · 右"} min={min} max={max} start={start} disabled={!active[1]} value={b} onChange={v=>change(1,v)}/></div>
    </div>
  </div>
}

function EyeDetails({id,rows,values,apply,links,setLinks,details}){
  const [open,expand]=useState(!details)
  const row=rows.find(r=>r[0]===id)
  const active=details?[true,true]:[!!values[id],!!(values[id+"Right"]??values[id])]
  const extra=<button type="button" className="sub-control-caret" title={(open?"收起":"展开")+row[1]} aria-expanded={open}
    onClick={()=>expand(!open)}><CaretDown weight="fill" size={8}/></button>
  const core={values,apply,links,setLinks}
  return <div role="group" aria-label={row[1]+"分区"} className={"compound-control eye-detail"+(open?" visible":"")}>
    <SideSlider {...{row,extra,...core}}/>
    {open&&<fieldset disabled={!active.some(Boolean)} aria-label={row[1]+"细分调节"}>
      {(details||nested[id].map(k=>rows.find(entry=>entry[0]===k))).map(child=>{
        const k=child[0]
        return pairedNames.includes(k)?<SideSlider key={k} row={child} {...core} active={active}/>:
          <Controls key={k} independent rows={[child]} {...{values,apply}}/>
      })}
    </fieldset>}
  </div>
}

// Unlike 亮眼 or 祛斑祛痘, the makeup sliders have independent neutral points.
// Keep the visual grouping separate from the preset parent/child multipliers.
export function MakeupPanel({x,title,rows,values,links,setLinks,children}){
  const field=id=>rows.find(r=>r[0]===id)
  const short=id=>{const [k,name,...rest]=field(id);return [k,name.slice(2),...rest]}
  const additional=rows.slice(rows.findIndex(([k])=>k==="lipPaint"))
  return <Group title={title} rows={rows} values={values} apply={x.faceEdit} cards={apply=>
    <>
      <div className="controls-card makeup-enhance">
        <h4>妆容增强</h4>
        <Controls rows={[field("contourLight"),field("contourShadow")]} {...{values,apply}}/>
        <SideSlider row={field("browColor")} {...{values,apply,links,setLinks}}/>
        <EyeDetails id="eyeliner" details={["eyeMakeSat","eyeMakeValue","eyeMakeDepth"].map(short)}
          {...{rows,values,apply,links,setLinks}}/>
        <NestedControl row={field("lips")} details={["lipSat","lipValue","lipDepth"].map(short)} {...{values,apply}}/>
      </div>
      <div className="controls-card">
        <h4>妆容选择</h4>
        {children}
        <Controls rows={additional} {...{values,apply}}/>
      </div>
    </>}/>
}

export function EyePanel({x,title,rows,values,links,setLinks}){
  const fields=rows.filter(([k])=>!rightKeys[k]&&k!=="eyes"&&!parentOf[k])
  return <Group title={title} rows={rows} values={values} apply={x.faceEdit} cards={apply=>
    <div className="controls-card">
      <EyeDetails id="eyes" {...{rows,values,apply,links,setLinks}}/>
      <Fields rows={fields} {...{values,apply,links,setLinks}}/>
    </div>}/>
}

export function SkinPanel({x,title,rows,sub,values,links,setLinks,children}){
  const start=rows.findIndex(([k])=>k==="plumpTotal")
  const end=rows.findIndex(([k])=>k==="skinGloss")
  const at=rows.findIndex(([k])=>k==="plumpEyes")
  const tint=rows.findIndex(([k])=>k==="light")
  const unify=rows.findIndex(([k])=>k==="even")
  const swatches=rows.findIndex(([k])=>k==="skinTone")
  return <Group title={title} rows={rows} values={values} apply={x.faceEdit} cards={apply=><>
    <div className="controls-card">
      <h4>{sub}</h4>
      <Controls rows={rows.slice(0,start)} {...{values,apply}}/>
    </div>
    <div className="controls-card wrinkle-card">
      <h4>面部丰盈</h4>
      <Controls rows={[rows[start]]} values={values} apply={({plumpTotal})=>apply(plumpPatch(plumpTotal),"plumpTotal","全脸丰盈")}/>
      <Controls rows={rows.slice(start+1,at)} {...{values,apply}}/>
      <EyeDetails id="plumpEyes" {...{rows,values,apply,links,setLinks}}/>
      <Controls rows={rows.slice(at+1,end).filter(([k])=>!rightKeys[k])} {...{values,apply}}/>
    </div>
    <div className="controls-card wrinkle-card"><h4>皮肤质感</h4>
      {children}
      <Controls rows={rows.slice(end,tint)} {...{values,apply}}/>
    </div>
    <div className="controls-card wrinkle-card skin-colour"><h4>皮肤颜色</h4>
      <Controls rows={rows.slice(tint,unify)} {...{values,apply}}/>
      <div className="row skin-unify-title">AI全身肤色统一<span className="fill"/>
        <Button icon={Prohibit} title="重置AI全身肤色统一" className="icon small"
          disabled={!values.even&&!values.bodyEven}
          onClick={()=>apply({even:0,bodyEven:0},null,"重置AI全身肤色统一")}/>
      </div>
      <Controls rows={rows.slice(unify,swatches)} {...{values,apply}}/>
      <Controls rows={rows.slice(swatches).filter(([k])=>k!=="skinAmount"||values.skinTone)} {...{values,apply}}/>
    </div>
  </>}/>
}

function Fields({rows,values,apply,links,setLinks}){
  return rows.map(row=>{
    const [key]=row
    if(parentOf[key])return null
    if(pairedNames.includes(key))return <SideSlider key={key} {...{row,values,apply,links,setLinks}}/>
    return <Controls key={key} rows={[row,...rows.filter(r=>parentOf[r[0]]===key)]} {...{values,apply}}/>
  })
}

const jaws=[
  "",
  "M9 10C10 23 13 33 20 39Q26 44 29 44T38 39C45 33 48 23 49 10",
  "M10 9Q10 27 17 34Q23 40 29 40T41 34Q48 27 48 9",
  "M8 9L11 27Q12 32 17 35L25 42Q29 44 33 42L41 35Q46 32 47 27L50 9",
  "M9 10Q10 28 16 32L24 39Q29 42 34 39L42 32Q48 28 49 10",
  "M11 9C12 23 14 31 20 36Q26 42 29 42T38 36C44 31 46 23 47 9",
  "M8 9C9 26 14 29 22 36Q29 41 36 36C44 29 49 26 50 9",
  "M10 10C11 19 12 29 18 35Q26 43 29 43T40 35C46 29 47 19 48 10"
]
function Outline({index}){
  if(!index)return <div className="no-shape"><Prohibit size={25} weight="thin"/></div>
  const from=index===5?"M7 9C6 29 16 42 29 42S52 29 51 9":index===6?
    "M9 9L11 27Q13 39 25 47Q29 49 33 47Q45 39 47 27L49 9":index===7?
    "M8 9L9 31Q9 39 19 42Q29 46 39 42Q49 39 49 31L50 9":"M8 9Q8 30 16 36L24 43Q29 46 34 43L42 36Q50 30 50 9"
  return <svg aria-hidden="true" viewBox="0 0 58 56" fill="none" strokeLinecap="round" strokeLinejoin="round">
    <path d={from} stroke="#777" strokeWidth=".95" strokeDasharray="1.8 2.7"/>
    <path d={jaws[index]} stroke="currentColor" strokeWidth="1.25"/>
    <path d="M29 10V36" stroke="#707070" strokeDasharray="1 3"/>
    <path d="M16 18Q19 16 23 18M35 18Q39 16 42 18M27 25Q29 27 31 25M25 31Q29 33 33 31" stroke="currentColor" strokeWidth=".85" opacity=".72"/>
  </svg>
}

function FaceGrid({values,apply,manual}){
  const [mix,setMix]=useState(null)
  const held=mix&&mix.manual===manual&&shapeMatches(values,shapeScaled(recipes.faces[mix.index].params,mix.amount))
  const [selected,amount]=held?[mix.index,mix.amount]:shapeChoice(values)
  function change(index,amount=100,drag=false){
    const {name,params}=recipes.faces[index]
    setMix({index,amount,manual})
    apply(shapeScaled(params,amount),drag?"shape-amount":null,"脸型预设 · "+name)
  }
  return <div className="face-grid" role="group" aria-label="脸型选择">
    <div className="face-select-title">脸型选择</div>
    {[0,4].map(start=><React.Fragment key={start}>
      <div className="contour-tiles">{recipes.faces.slice(start,start+4).map(({name},i)=>{
        const index=start+i
        return <button type="button" key={name} aria-pressed={index===selected} title={"脸型预设 · "+name}
          onClick={()=>change(index)}><Outline index={index}/><span>{name}</span></button>
      })}</div>
      {selected>0&&selected>=start&&selected<start+4&&<div className="shape-strength" style={{"--tile":selected-start}}>
        <Range label="程度" accessibleLabel="脸型预设程度" value={amount} start={100} onChange={v=>change(selected,v,true)}/>
      </div>}
    </React.Fragment>)}
  </div>
}

function ShapeCard({apply,values,links,setLinks}){
  const old=!!values.oldShape
  const tabs=old?legacyTabs:shapeTabs
  const [tab,pick]=useState(0)
  const [manual,changed]=useState(0)
  const current=tabs[Math.min(tab,tabs.length-1)]
  const linkProps={links,setLinks}
  function update(p,key,label){
    changed(n=>n+1)
    apply(p,key,current[0]+" · "+label)
  }
  return <div className="controls-card shape-card">
    {!old&&<>
      <h4>脸型预设</h4>
      <FaceGrid {...{values,apply,manual}}/>
    </>}
    <div className="shape-tabs" role="tablist" aria-label="面部重塑分区">
      {tabs.map(([name,rows],i)=><button role="tab" key={name} aria-selected={current[0]===name}
        data-controls={rows.flatMap(r=>[r[0],r[0]+"Right"]).join(" ")} onClick={()=>pick(i)}>{name}</button>)}
    </div>
    <div key={current[0]} className="shape-fields" role="tabpanel" aria-label={current[0]}>
      <Fields rows={current[1]} values={values} apply={update} {...linkProps}/>
    </div>
    <div className="version-select" data-key="oldShape">
      <Tick checked={old} onClick={()=>{pick(0);apply({oldShape:old?0:100},null,old?"切换新版面部重塑":"使用旧版面部重塑")}}>使用旧版</Tick>
    </div>
    <div className={"symmetry-option "+(values.symmetry?"open":"")} data-key="symmetry">
      <Toggle label="对称液化（适用证件照）" value={values.symmetry} onChange={v=>apply({symmetry:v?100:0},"symmetry","对称液化")}/>
      {values.symmetry>0&&<Controls rows={[["symmetryFace","五官对称",0,100,"","",100],["symmetryBody","上半身对称",0,100,"","",40]]}
        values={values} apply={apply} independent/>}
    </div>
  </div>
}

const liftPaths=[
  "M8 20C8 33 15 43 23 48M50 20C50 33 43 43 35 48",
  "M9 20Q17 27 24 20M34 20Q41 27 49 20",
  "M11 26Q16 34 23 30M35 30Q42 34 47 26",
  "M18 37Q29 44 40 37"
]
function LiftCard({apply,values,thumb}){
  const [index,choose]=useState(0)
  const [key,name]=liftZones[index]
  const active=values[key]||0
  function select(i){
    const [current,label]=liftZones[i]
    choose(i)
    if(!values[current])apply({...liftZonePatch(current),lift:0},null,"面部提拉 · "+label)
  }
  function reset(current,label){
    apply(liftZonePatch(current,0),null,"重置"+label+"提拉")
  }
  function zoneChange(p,k,label){
    const patch=k===key&&p[k]&&!active?{...liftZonePatch(key,p[key]),...p}:p
    apply(patch,k,name+"提拉 · "+label)
  }
  const rows=[[key,"程度"],...(nested[key]?[[key+"Warp","液化程度"],[key+"Smooth","平整程度"]]:[])]
  return <div className="controls-card lift-card">
    <div className="row lift-heading"><h4>面部提拉</h4><span className="fill"/>
      <Button title="重置面部提拉" icon={ArrowCounterClockwise} className="icon small"
        disabled={!values.lift&&!values.liftTotal&&!liftZones.some(([k])=>values[k])}
        onClick={()=>apply(totalLift(0),null,"重置面部提拉")}/>
    </div>
    <div data-key="liftTotal" className="lift-steps">
      <Range label="全脸提拉" min={0} max={2} value={values.liftTotal} onChange={v=>apply(totalLift(v),"liftTotal","全脸提拉")}/>
    </div>
    {!!values.lift&&<Range label="旧版提拉" value={values.lift} onChange={lift=>apply({lift},"lift","旧版提拉")}/>}
    <div className="lift-subtitle">局部提拉</div>
    <div className="contour-tiles lift-tiles">{liftZones.map(([zone,label],i)=>
      <div className="lift-item" key={zone} data-adjusted={!!values[zone]}>
        <button title={label+"提拉"} aria-pressed={i===index} onClick={()=>select(i)} data-zone={zone}>
          <div className="lift-thumb">{thumb?<img src={thumb} alt=""/>:<Outline index={1}/>}
            <svg className="lift-overlay" aria-hidden="true" viewBox="0 0 58 56" fill="none">
              <path d={liftPaths[i]} stroke="#fff" strokeWidth="2.1" strokeLinecap="round" strokeDasharray=".7 3.9"/>
            </svg>
          </div><span>{label}</span>
        </button>
        {!!values[zone]&&<button className="lift-reset" title={"重置"+label+"提拉"} onClick={()=>reset(zone,label)}><ArrowCounterClockwise size={12}/></button>}
      </div>)}</div>
    <div key={key} className="lift-fields"><Controls rows={rows} values={values} apply={zoneChange}/></div>
  </div>
}

export function FacePanel({x,rows,title,values,links,setLinks}){
  const index=x.scope==="单人"?x.face:Object.entries(values.faceGroups||{}).find(([,label])=>label===x.scope)?.[0]??0
  const thumb=x.photo.analysis?.faces?.[index]?.thumb
  return <Group title={title} rows={rows} values={values} apply={x.faceEdit} cards={apply=><>
    <ShapeCard {...{values,apply,links,setLinks}}/>
    <LiftCard {...{values,apply,thumb}}/>
  </>}/>
}

export function BlemishPanel({x,rows,title,sub,values,links,setLinks}){
  const stop=rows.findIndex(r=>r[0]===wrinkleRows[0][0])
  return <Group title={title} rows={rows} values={values} apply={x.faceEdit}
    extra={<MaskToggle x={x} name="skin"/>} cards={apply=><>
      <div className="controls-card"><h4>{sub}</h4>
        <Controls rows={rows.slice(0,stop)} {...{values,apply}}/>
      </div>
      <div className="controls-card wrinkle-card"><h4>面部祛纹</h4>
        <Fields rows={wrinkleRows} {...{values,apply,links,setLinks}}/>
      </div>
    </>}/>
}
