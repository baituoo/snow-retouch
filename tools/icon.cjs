// A native pixel-art popsicle icon shared by the Windows executable and the wordmark.
const fs = require("node:fs")
const sprite = [
"................",
"......aaaa......",
"....aaaaaaaa....",
"...aaaaaaaaaa...",
"...aawwaa..aa...",
"...aawaaa.......",
"...aawaaaa..a...",
"...aaaaabbaaa...",
"...aaabbbbbbb...",
"...abbbbbbbbb...",
"...bbbbbbbbbb...",
"....bbbbbbbb....",
".......cc.......",
".......cc.......",
".......dd.......",
"................"]
const palette = { a: [161,244,207], b: [75,193,155], c: [254,225,165], d: [228,181,117] }
function bitmap(size) {
  const pixels = size*size*4
  const maskStride = Math.ceil(size/32)*4
  const data = Buffer.alloc(40 + pixels + size*maskStride)
  data.writeInt32LE(40)
  data.writeInt32LE(size,4)
  data.writeInt32LE(size*2,8)
  data.writeUInt16LE(1,12)
  data.writeUInt16LE(32,14)
  data.writeUInt32LE(pixels,20)
  for (let row=0; row<size; row++) {
    for (let col=0; col<size; col++) {
      const key = sprite[15 - Math.floor(row*16/size)][Math.floor(col*16/size)]
      const color = key==="w" ? [241,255,246] : palette[key]
      if (color) {
        const pixel = 40 + (row*size+col)*4
        data.set([color[2],color[1],color[0],255], pixel)
      } else data[40+pixels+row*maskStride+(col>>3)] |= 128 >> (col%8)
    }
  }
  return data
}
const sizes=[16,32,48,64,128]
const header=Buffer.alloc(6+16*sizes.length)
header.writeUInt16LE(1,2)
header.writeUInt16LE(sizes.length,4)
const parts=[header]
let offset=header.length
sizes.forEach((size,i)=>{
  const data=bitmap(size)
  const pos=6+16*i
  header[pos]=header[pos+1]=size
  header.writeUInt16LE(1,pos+4)
  header.writeUInt16LE(32,pos+6)
  header.writeUInt32LE(data.length,pos+8)
  header.writeUInt32LE(offset,pos+12)
  parts.push(data)
  offset+=data.length
})
fs.writeFileSync("app/snow.ico",Buffer.concat(parts))
