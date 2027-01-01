const path=require("node:path")
const assert=require("node:assert/strict")
const root=path.resolve(__dirname,"..")
const outfile=path.join(root,"build","test-transfer.cjs")
require("esbuild").buildSync({bundle:true,platform:"node",format:"cjs",outfile,stdin:{
  contents:'export * from "./frontend/transferLogic"; export {createMask,component} from "./frontend/localMasks";export {sanitize} from "./frontend/presetFiles"; export {templateFromCurrent} from "./frontend/presetLogic";',
  resolveDir:root}})
const {transferPlan,transferRows,transferProblem,transferParams,createMask,component,sanitize,templateFromCurrent,pasteEffects,POST,LOCAL,COLOR}=require(outfile)
const groups=[LOCAL]
const src={cameraLook:2,style:"rose",exposure:80,toneLayers:[
  {parts:[102,104],order:2,params:{tint:10,lookMix:30}},
  {parts:[11,2],order:3,params:{warmth:-5}}],
  toneZones:{subject:{exposure:21},background:{exposure:2}},
  masks:[{...createMask("skin",1),name:"脸部",reference:{avg:[1,2,3],std:[1,1,1],tone:[2,3,4,5,6,7,8],name:"test"},
    match:80,referenceName:"test",referenceThumb:"data",style:"rose",hsl:{red:[4,5,-34]}},
    {...createMask("pet"),active:false,sharp:32}]}
const target={style:"film",aiLook:4,repair:80,toneZones:{subject:{exposure:2}},
  masks:[{...createMask("pet"),name:"脸部"}]}
const copy=structuredClone({src,target})
const rows=transferRows(src)
assert.deepEqual(rows.map(r=>r.category),["pet","subject","subject","background","background","subject"])
const plan=transferPlan(rows,groups)
assert(plan.individual)
assert(!transferProblem(plan,[{params:target}]))
const first=transferParams(src,target,groups,plan)
assert.deepEqual({...first,masks:target.masks},target)
assert.deepEqual(first.masks.map(r=>r.name),["脸部","全部人物-2","全部背景","水面与山体","皮肤","脸部-2","全部宠物"])
assert.deepEqual(first.masks[3].components.map(c=>c.parts[0]),[102,104])
assert.equal(first.masks[3].lookMix,undefined)
const face=first.masks.at(-2)
assert.equal(face.components[0].person,1)
assert.equal(face.referenceName,undefined)
assert.equal(face.referenceThumb,undefined)
assert.equal(face.reference.name,undefined)
assert.equal(face.reference.avg[1],2)
assert.equal(face.style,undefined)
assert.equal(first.masks.at(-1).active,false)
const next=transferParams(src,first,groups,plan)
assert.equal(next.masks.at(-2).name,"脸部-3")
assert.equal(new Set(next.masks.map(r=>r.id)).size,13)
next.masks.at(-2).hsl.red[0]=99
assert.equal(face.hsl.red[0],4)
assert.deepEqual({src,target},copy)
const both=[COLOR,LOCAL]
const all=transferPlan(rows,both,{mode:"replace"})
assert.equal(all.linked.length,4)
assert.equal(all.selected.length,2)
assert.equal(transferParams(src,target,both,all).masks.length,2)
const stored=templateFromCurrent(src,groups,false,null,null,plan)
assert.deepEqual(Object.keys(stored),["masks"])
assert.equal(sanitize(stored).masks.length,6)
assert.equal(sanitize(stored).masks.at(-2).match,80)
assert(!JSON.stringify(stored).includes("test"))
console.log("PASS order, identifiers, names, selective fields, photo-specific metadata and deduplication")

const hand=component("brush",-1,{subtract:true,strokes:[{mode:"paint",points:[[.4,.2]],radius:.012}]})
const own={...createMask("sky"),exposure:50}
own.components.push(hand)
const unfinished=createMask("linear")
const edited={masks:[unfinished,own],toneZones:{subject:{selection:own,contrast:9},background:{exposure:-35}},
  fixedZones:{subject:1},zoneOrder:{subject:3,background:4},
  toneLayers:[{parts:[1],params:{selection:own}}]}
const mixed=transferRows(edited)
const skipped=transferPlan(mixed,both,{mode:"replace"})
assert.equal(skipped.painted,3)
assert.equal(skipped.unfinished,1)
assert.match(transferProblem(skipped),/画笔/)
const omit=transferParams(edited,target,both,skipped)
assert.equal(omit.toneLayers,undefined)
assert.equal(omit.fixedZones,undefined)
assert.deepEqual(omit.zoneOrder,{background:4})
assert.deepEqual(omit.toneZones,{background:{exposure:-35}})
assert.deepEqual(omit.masks,target.masks)
const keep=transferPlan(mixed,both,{paint:true,mode:"replace"})
assert.equal(keep.selected.length,1)
assert.equal(keep.skip.length,0)
const included=transferParams(edited,target,both,keep)
assert.equal(included.masks.length,1)
assert.equal(included.masks[0].components[1].subtract,true)
assert.equal(included.toneZones.subject.contrast,9)
const onlyHidden=transferPlan(rows,groups,{excluded:rows.map(r=>r.id),mode:"replace"})
assert.match(transferProblem(onlyHidden),/至少/)
assert.deepEqual(transferParams(src,target,groups,onlyHidden),target)
assert.match(transferProblem(plan,[{params:{masks:Array(59)}}]),/64/)
assert(!transferProblem(plan,[{params:{masks:Array(58)}}]))
assert.throws(()=>transferParams(src,{masks:Array(59)},groups,plan),RangeError)
assert.match(transferProblem(transferPlan(Array(65).fill(rows[0]),groups,{mode:"replace"})),/64/)
console.log("PASS brush opt-in, unfinished and empty masks, replacement protection and 64-mask limit")

const rich={...target,zoneOrder:{subject:1},fixedZones:{subject:1},toneLayers:[{parts:[2],params:{tint:4}}]}
const replace=transferPlan(rows,groups,{mode:"replace",replacePreset:true})
const cleared=transferParams(src,rich,groups,replace)
for(const k of ["zoneOrder","fixedZones","toneZones","toneLayers"])assert(!(k in cleared))
assert.equal(cleared.style,target.style)
assert.equal(cleared.repair,80)
assert.equal(cleared.masks.length,6)
const untouched=transferParams(src,rich,groups,transferPlan(rows,groups,{mode:"replace"}))
assert.deepEqual(untouched.toneLayers,rich.toneLayers)
const postFine={hsl:{1:[0,16,-23]},curves:{rgb:[[0,0],[121,130],[255,255]]},curveRanges:[18,57,76]}
const localPost={postExposure:33,postFine,postMasks:[{...own,postTint:24},{...createMask("skin"),postShadows:-22,postFine}]}
const copied=pasteEffects(localPost,{})
assert.equal(copied.postMasks.length,1)
assert.deepEqual(copied.postMasks[0].postFine,postFine)
copied.postMasks[0].postFine.hsl[1][1]=99
assert.equal(localPost.postMasks[1].postFine.hsl[1][1],16)
const full=transferPlan([], [POST],{paint:true},transferRows({masks:localPost.postMasks}))
assert.equal(full.postSkip.length,0)
const postPreset=templateFromCurrent(localPost,[POST],false,null,null,full)
postPreset.postMasks[1].postFine={...postFine,style:"cream",masks:[own],exposure:70}
const round=sanitize(postPreset)
assert.equal(round.postMasks.length,2)
assert.equal(round.postMasks[0].components[1].subtract,true)
assert.equal(round.postMasks[0].postTint,24)
assert.equal(round.postMasks[0].exposure,undefined)
assert.deepEqual(round.postMasks[1].postFine,postFine)
assert.deepEqual(round.postFine,postFine)
console.log("PASS optional all-layer replacement and independent post processing preset validation")
