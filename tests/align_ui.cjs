const assert=require("node:assert/strict")

// Actual stage-to-source path. The lake sample's mouth moves up by about
// 32 px when 小脸 is at 100. A pick here used to return the skin above it.
module.exports=async({page,el,btn,panel,ready,wait,shot,last,show,counts})=>{
  const nav=name=>el(".nav-tabs .tabs").getByText(name,{exact:true}).click()
  const tab=t=>el(".roi-panel").getByText(t,{exact:true}).first().click()
  const set=async(key,value)=>{
    await el('[data-key="'+key+'"] input[type=range]').first().fill(String(value))
    await ready()
  }
  const surface=el(".viewport:not(.twin) .surface")
  await page.setViewportSize({width:1280,height:960})
  await nav("面部重塑")
  await set("smallFace",100)
  assert.equal(last().smallFace,100)
  await panel("局部")
  await tab("人物 1")
  await tab("嘴唇")
  await el(".roi-entry.selected img").first().waitFor()
  const b=await surface.boundingBox()
  await page.mouse.move(b.x+.51*b.width,b.y+.5*b.height)
  await page.mouse.wheel(0,-510)
  await wait(300);await ready()
  await btn("查看蒙版");await ready()
  assert.equal(show(),"area:lips:0")
  await shot("小脸唇部蒙版")
  await btn("隐藏蒙版");await ready()
  await set("saturation",65)
  assert.equal(last().masks[0].components[0].type,"lips")
  assert.equal(last().masks[0].saturation,65)
  await btn("查看蒙版");await ready()
  assert.equal(show(),"local:0")
  await btn("隐藏蒙版");await ready()
  await page.keyboard.press("Shift+c")
  await ready()
  const rect=await surface.boundingBox()
  await page.mouse.click(rect.x+.504*rect.width,rect.y+.516*rect.height)
  await wait(150);await ready()
  const sample=last().masks.at(-1).components[0].sample
  assert.equal(counts.sampleOriginal,1)
  assert.equal(sample.length,3)
  assert.ok(Math.abs(sample[0]-90)<18&&Math.abs(sample[1]-31)<18&&Math.abs(sample[2]-32)<18,
    "expected ungraded lip, got "+JSON.stringify(sample))
  await page.keyboard.press("Control+z");await ready()
  assert.equal(last().masks.at(-1).components[0].sample.length,0)
  await page.keyboard.press("Control+Shift+z");await ready()
  assert.deepEqual(last().masks.at(-1).components[0].sample,sample)
  console.log("PASS reshaped lips, local mask, original uncompressed pick, undo/redo",sample)
}

