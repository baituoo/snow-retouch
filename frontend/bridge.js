const host = globalThis.window?.chrome?.webview
export const desktop = Boolean(host)
const pending = new Map()
let serial = 1
let stopped

host?.addEventListener("message", ({ data }) => {
  if (data.stopped) {
    stopped = new Error(data.error)
    for (const item of pending.values()) item.reject(stopped)
    pending.clear()
    return
  }
  const entry = pending.get(data.id)
  if (!entry) return
  pending.delete(data.id)
  if (data.error) entry.reject(new Error(data.error))
  else entry.resolve(data.data)
})

export function call(op, payload = {}, files) {
  return new Promise((resolve, reject) => {
    if (stopped) return reject(stopped)
    const id = serial++
    const message = { id, op, ...payload }
    pending.set(id, { resolve, reject })
    try {
      if (files) host.postMessageWithAdditionalObjects(message, files)
      else host.postMessage(message)
    } catch (error) {
      pending.delete(id)
      reject(error)
    }
  })
}

// A selection must be read against the pose on screen, even if another
// preview has just finished. Only resend the settings after cache eviction.
export async function selectionRead(op,item,photo,extra){
  const payload={path:item.path,modified:item.modified,faceRevision:photo.faceRevision||"",...extra}
  const result=await call(op,payload)
  if(!result?.needPose)return result
  return call(op,{...payload,params:photo.params||item.params,sourceEdge:photo.sourceEdge||1600})
}

export function readSaved(key, initial) {
  try {
    return JSON.parse(localStorage.getItem(key)) ?? initial
  } catch {
    return initial
  }
}

export function store(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value))
    return true
  } catch {
    return false
  }
}
