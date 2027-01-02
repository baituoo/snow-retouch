import {useEffect} from "react"
import {groups} from "./parameters"
import {layerShortcut} from "./art"

const modules=["looks","color","local","portrait","image","clothes","pet","post","crop","history"]
const panelKeys={e:"color",r:"portrait",t:"image",y:"clothes",c:"crop"}
const toolKeys={a:"pointer",h:"pan",j:"heal",s:"clone",n:"liquify",i:"pickWhite"}
export function useShortcuts(x){
  useEffect(()=>{
    function keydown(e){
      if(x.dialog||document.querySelector("dialog[open]")||e.isComposing||!x.config)return
      const k=e.key.toLowerCase(),ctrl=e.ctrlKey||e.metaKey,shift=e.shiftKey,alt=e.altKey
      const {page,lib,sel,item,navigate,open,travel,panel,chooseTool}=x
      const slider=e.target.type==="range"
      if(["INPUT","TEXTAREA","SELECT"].includes(e.target.tagName)&&!slider)return
      if(page==="home")return
      const key=e.code.startsWith("Digit")?e.code.slice(5):k
      if(slider&&k.startsWith("arrow")&&!ctrl&&!alt)return
      if(e.repeat&&[" ","f","a","j","n","delete","backspace"].includes(k))return e.preventDefault()
      if(x.crop){
        if(k==="escape"&&!x.menu&&!x.focus){x.finishCrop(false);return e.preventDefault()}
        if(k==="enter"&&!ctrl&&!alt){
          if(e.target.matches("button:focus-visible"))return
          x.finishCrop(true);return e.preventDefault()
        }
        // Avoid changing the active photo or its non-crop adjustments
        // behind an unconfirmed crop, even when the filmstrip is hidden.
        const allowed=ctrl?["z","y","0","=","+","-","e","w","f","s"]:
          ["escape"," ","f","c","e","r","t","y"]
        if(!allowed.includes(k)||alt||shift&&k!=="e"&&k!=="z")return
      }
      if(layerShortcut(x,e,k,ctrl,shift,alt))return
      if(k==="escape"){
        if(x.menu)x.setMenu(null)
        else if(x.focus)x.setFocus(false)
        else if(x.tab==="local"&&x.local.editing)x.local.leave()
        else if(x.mask)x.showMask(null)
        else if(x.compact&&x.drawer)x.setDrawer(false)
        else if(x.tool!=="pan")chooseTool("pan")
        else if(x.original)x.setOriginal(false)
        else if(x.view!=="single"&&page!=="gallery")x.chooseView("single")
        else if(x.shelf&&page==="refine")x.setPrefs("shelf",false)
        else if(page==="creative")navigate("refine")
        else if(sel.bar)sel.clear()
        else if(page==="gallery"&&x.mode!=="grid")x.setMode("grid")
        return e.preventDefault()
      }
      const editMode=page!=="gallery"
      function go(tab,section){if(!editMode)navigate("refine");panel(tab,section)}
      if(ctrl&&shift&&["0","1","2"].includes(key))navigate(["home","gallery","refine"][+key])
      else if(ctrl&&k==="o")x.pick("pick",false)
      else if(ctrl&&k==="f")open("search")
      else if(ctrl&&k==="s"&&!shift)open("tasks")
      else if(ctrl&&["z","y"].includes(k)){
        if(!lib.busy.current)travel(k==="y"||shift?"redo":"undo",alt)
      }
      else if(!item)return
      else if(ctrl&&k==="a")sel.all()
      else if(ctrl&&k==="d")sel.none()
      else if(ctrl&&k==="c")x.copy()
      else if(ctrl&&k==="v")x.paste()
      else if(ctrl&&shift&&k==="s")open("sync")
      else if(ctrl&&k==="'")lib.duplicate(item)
      else if(ctrl&&k==="g"&&!shift){navigate("gallery");x.setMode("grid")}
      else if(ctrl&&k==="t"){if(editMode)open("link");else x.setMode("single")}
      else if(ctrl&&k==="n"&&!editMode)x.setMode("compare")
      else if(ctrl&&k==="e")go(shift?"post":"looks")
      else if(ctrl&&k==="w")go("local")
      else if(ctrl&&k==="u")x.edit({auto:100},null,"AI 校准")
      else if(ctrl&&shift&&k==="g")open("unify")
      else if(ctrl&&shift&&k==="r")x.lensCorrection()
      else if(ctrl&&shift&&k==="x")chooseTool("liquify")
      else if(ctrl&&k==="j"){go("local");x.addMask("radial")}
      else if(ctrl&&k==="r"||!ctrl&&shift&&k==="r")x.setGuides([...x.guides,{dir:ctrl?"h":"v",pos:.5}])
      else if(alt&&k==="r")x.setGuides([])
      else if(ctrl&&alt&&["arrowdown","arrowup"].includes(k))go(modules[(modules.indexOf(x.tab)+(k==="arrowdown"?1:-1)+modules.length)%modules.length])
      else if(ctrl&&alt&&key==="0")go("history")
      else if(ctrl&&key==="0")x.zoom("fit")
      else if(ctrl&&["=","+","-"].includes(k))x.zoom(k==="-"?"out":"in")
      else if(ctrl&&/^[1-9]$/.test(key)){
        const button=document.querySelectorAll(".panel-scroll .section-title")[+key-1]
        button?.click();button?.scrollIntoView({block:"start"})
      }
      else if(alt&&/^[1-6]$/.test(key))go("color","curve-"+key)
      else if(alt&&k==="n"&&x.tab==="local"&&x.local.editing&&x.local.source?.type==="brush")chooseTool(x.tool==="erase"?"paint":"erase")
      else if(ctrl||alt)return
      else if(shift&&k==="e"&&x.tab==="local"&&x.tool==="paint")chooseTool("erase")
      else if(shift&&k==="e")x.exportDialog()
      else if(shift&&k==="f")x.setPrefs("labels",!x.showLabels)
      else if(shift&&k==="s")x.setPrefs("shelf",!x.shelf)
      else if(shift&&k==="v")go("history")
      else if(shift&&k==="j")chooseTool("patch")
      else if(shift&&k==="a")open("faces")
      else if(shift&&k==="c")x.addMask("color")
      else if(shift&&/^[1-6]$/.test(key)){go("portrait");x.chooseScope(groups[key-1])}
      else if(k===" ")x.setHeld(true)
      else if(k==="f")x.setFocus(!x.focus)
      else if(k==="delete"||k==="backspace"){if(!shift)x.remove();else x.notify("原片受保护，只支持从项目移除")}
      else if(k==="arrowleft"||k==="arrowup")sel.move(-1)
      else if(k==="arrowright"||k==="arrowdown")sel.move(1)
      else if(k==="d"||k==="enter"&&!editMode)navigate("refine")
      else if(["=","+","-"].includes(k)&&!editMode)sel.updateSize(sel.size+(k==="-"?-24:24))
      else if(/^[0-5]$/.test(key))sel.mark("rating",+key,"设置星级")
      else if(/^[6-9]$/.test(key))sel.mark("color",+key-5,"设置色标")
      else if(k==="p"||k==="x"||k==="u")sel.mark("flag",k==="u"?0:k==="p"?1:-1,"设置旗标")
      else if((e.code==="Backquote"||k==="·")&&!e.repeat&&(editMode||x.mode==="single"))x.toggleCompare()
      else if(!editMode)return
      else if(k==="["||k==="]")x.setBrush(Math.max(4,Math.min(300,x.brush+(k==="]"?5:-5))))
      else if(k===","||k===".")x.setStrength(Math.max(1,Math.min(100,x.strength+(k==="."?5:-5))))
      else if(k==="g"||k==="k"||k==="l"||k==="w")x.addMask(({k:"brush",g:"linear",l:"luma",w:"subject"})[k])
      else if(k==="m"){if(x.tab==="local"&&x.local.current)x.local.showMask(x.mask?null:x.local.id);else go("local")}
      else if(k==="'"&&x.tab==="local"&&x.local.current)x.local.patch({...x.local.current,invert:!x.local.current.invert},null,"反相蒙版")
      else if(panelKeys[k])go(panelKeys[k])
      else if(toolKeys[k])chooseTool(toolKeys[k])
      else return
      e.preventDefault()
    }
    function keyup(e){if(e.key===" ")x.setHeld(false)}
    window.addEventListener("keydown",keydown)
    window.addEventListener("keyup",keyup)
    return ()=>{window.removeEventListener("keydown",keydown);window.removeEventListener("keyup",keyup)}
  })
}
