"""Measure a local comparison run, without collecting desktop UI or private paths.

The source photographs and application previews stay under build/preset-match.
The output JSON contains numbers and local filenames only. Use the actual
clean render for each version even when its neutral image happens to match.
"""
from pathlib import Path
import argparse
import hashlib
import json
import cv2
import numpy as np


ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"build"/"preset-match"
CASES={
    "main":("湖边人像","lake",{
        "lake":"lakeFull","nc":"nc2","cream":"cream","plain":"plain","travel":"travel",
        "forest":"forest","lakeTone":"lakeTone","lakeFace":"lakeFace","ncTone":"ncTone","neutral":"neutral"}),
    "court":("庭院双人","courtyard",{
        "lake":"courtLake","nc":"courtNC","nc2":"courtNN","ncTone":"courtCam","neutral":"courtBase"}),
    "studio":("棚拍人像","studio",{"lake":"studioLake","nc":"studioNC","neutral":"studioBase"})
}
TITLES={
    "lake":"旅拍-湖蓝微光","nc":"胶片人像-富士NC","cream":"奶油肌","plain":"旅拍-草原旷野",
    "travel":"旅拍-山水峡谷","forest":"旅拍-苗寨银辉","nc2":"胶片人像-富士NN",
    "lakeTone":"湖蓝微光 · 仅调色","lakeFace":"湖蓝微光 · 仅人像","ncTone":"富士NC · 仅调色",
    "neutral":"无效果"
}
WINDOWS={
    "main":[["全图"],["面部",381,95,518,472],["肤质",449,241,378,260],["肩颈",365,490,597,343],["红衣",156,558,358,276],["水面",878,290,369,330],["眉眼",446,174,348,166],["唇部",513,388,279,159]],
    "court":[["全图"],["左侧人像",286,263,400,389],["右侧人像",666,211,372,377],["衣物",612,524,590,305],["背景",4,0,439,249]],
    "studio":[["全图"],["面部",157,122,420,454],["肤质",209,238,299,258],["肩颈",96,457,475,367],["背景",0,0,170,415]]
}
LABELS={"all":"全图","skin":"面部皮肤","body":"身体皮肤","clothes":"衣物","hair":"头发",
        "background":"背景","subject":"人物整体","water":"水面","sky":"天空"}


def read(path):
    raw=cv2.imdecode(np.fromfile(path,np.uint8),cv2.IMREAD_COLOR)
    if raw is None:
        raise ValueError(path)
    return raw[:,:,::-1].copy()


def avg(image):
    return cv2.GaussianBlur(image.astype(np.float32),(0,0),1.5)


def collect(who,folder,offline):
    title,sample,keys=CASES[who]
    vertical=who=="studio"
    width,height=(695 if vertical else 1303),868
    # The right edge of the wide view contains a preview widget.
    inset=(12,10,width-(24 if vertical else 52),height-30)
    dx,dy,rw,rh=inset
    area=np.zeros((height,width),bool)
    area[dy:dy+rh,dx:dx+rw]=True
    masks={"all":area}
    with np.load(DATA/("mask.npz" if who=="main" else who+"Mask.npz")) as arrays:
        for k,v in arrays.items():
            if k not in LABELS or k in ("water","sky") and who!="main":
                continue
            mask=(cv2.resize(v.astype(np.float32),(width,height))>.90*255)&area
            if mask.sum()>=1000:
                masks[k]=mask
    # Rectangles use display coordinates inside the inset. Unlike the fixed
    # semantic masks, these averages cover every pixel in the zoomed window.
    windows=WINDOWS[who]
    views=[]
    for label,x,y,w,h in windows[1:]:
        assert min(x,y)>=0 and x+w<=rw and y+h<=rh,(who,label)
        views.append(np.s_[dy+y:dy+y+h,dx+x:dx+x+w])
    heat=DATA/"report"/"maps"
    heat.mkdir(parents=True,exist_ok=True)
    rows=[]
    def evidence(key,directory):
        config=("params" if who=="main" else who+"Params")+".json"
        q=json.loads((DATA/directory/config).read_bytes())[key]
        keys=("exposure","warmth","tint","contrast","brightness","highlights","shadows","whites","blacks","vibrance","saturation")
        def part(r):
            return [r.get(name,0) for name in keys]
        zones=q.get("toneZones",{})
        return {"tone":part(q),"subject":part(zones.get("subject",{})),
                "background":part(zones.get("background",{})),
                "groups":list(q.get("faceGroups",{}).values()),
                "layers":len(q.get("toneLayers",[]))+len(zones),
                "curves":list(q.get("curves",{})),"hsl":len(q.get("hsl",{})),
                "camera":q.get("cameraLook"),"ai":q.get("aiLook"),
                "style":q.get("style"),"grain":q.get("grain",0)}
    def render(key):
        ref=keys[key]+".raw"
        x=504 if vertical else (56 if ref=="courtCam.raw" else 200)
        y=102
        capture=read(DATA/ref)
        assert capture.shape[:2]==(1104,2048)
        outputs=[capture[y:y+height,x:x+width]]
        files=[ref]
        for sub in ("old",folder,offline):
            p=DATA/sub/("" if who=="main" else who)/(key+".png")
            outputs.append(cv2.resize(read(p),(width,height),interpolation=cv2.INTER_AREA))
            files.append(p.relative_to(DATA).as_posix())
        return [x,y,width,height],files,outputs
    _,_,rawbase=render("neutral")
    assert np.array_equal(rawbase[1],rawbase[2]),"Neutral render changed"
    assert np.array_equal(rawbase[1],rawbase[3]),"Independent neutral render changed"
    bases=list(map(avg,rawbase))
    for key in keys:
        bounds,files,images=render(key)
        values=list(map(avg,images))
        reference=values[0]-bases[0]
        row={"id":key,"title":TITLES[key],"files":files,"bounds":bounds,"metrics":{},
             "reset":key.endswith(("Tone","Face")),"plain":key=="neutral"}
        def rgb(a,m):
            return np.round(a[m].mean(axis=0,dtype=np.float64),3).tolist()
        for k,m in masks.items():
            row["metrics"][k]={"n":int(m.sum()),"ref":rgb(reference,m)}
        row["settings"]=[evidence(key,folder),evidence(key,offline)]
        row["windows"]={}
        row["heatmaps"]={}
        for idx,name in [(1,"old"),(2,"new"),(3,"offline")]:
            change=values[idx]-bases[idx]
            error=np.abs(change-reference).mean(axis=2)
            direct=np.abs(values[idx]-values[0]).mean(axis=2)
            fine=cv2.absdiff(images[idx],images[0]).mean(axis=2)
            errors={"mae":error,"direct":direct,"raw":fine}
            row["windows"][name]=[
                {metric:round(float(a[view].mean(dtype=np.float64)),4) for metric,a in errors.items()}
                for view in views]
            # Three metric layers packed into a single lossless, half-resolution
            # RGB PNG. Quantization is for display only, never used for scores.
            planes=np.stack([a[dy:dy+rh,dx:dx+rw] for a in errors.values()],axis=-1)
            reduced=cv2.resize(planes,((rw+1)//2,(rh+1)//2),interpolation=cv2.INTER_AREA)
            visual=np.rint(reduced*2).clip(0,255).astype(np.uint8)
            target=heat/f"{who}-{key}-{name}.png"
            ok,encoded=cv2.imencode(".png",visual[:,:,::-1],[cv2.IMWRITE_PNG_COMPRESSION,4])
            if not ok:raise OSError(target)
            encoded.tofile(target)
            row["heatmaps"][name]=target.name
            for k,m in masks.items():
                row["metrics"][k][name]={
                    "delta":rgb(change,m),
                    "mae":round(float(error[m].mean(dtype=np.float64)),4),
                    "direct":round(float(direct[m].mean(dtype=np.float64)),4),
                    "raw":round(float(fine[m].mean(dtype=np.float64)),4)}
        rows.append(row)
        a=row["metrics"]["all"]
        print(f"{who}/{key} {a['old']['mae']:.2f} -> {a['new']['mae']:.2f}",flush=True)
    source=ROOT/"samples"/(sample+".png")
    target=Path.home()/"Desktop"/"pic_test3.png" if who=="main" else DATA/"targets"/(("02-" if who=="court" else "03-")+sample+".png")
    digest=hashlib.sha256(source.read_bytes()).hexdigest()
    if target.exists():
        assert digest==hashlib.sha256(target.read_bytes()).hexdigest()
    return {"id":who,"title":title,"sample":source.name,"sha256":digest,"inset":inset,"windows":windows,"rows":rows}


def main():
    p=argparse.ArgumentParser()
    p.add_argument("run",nargs="?",default="delivery")
    p.add_argument("--offline",default="standalone-release")
    p.add_argument("--version",default="开发版")
    args=p.parse_args()
    result={"baseline":"2027.01.01.0744","version":args.version,"run":args.run,
            "labels":LABELS,"groups":[collect(k,args.run,args.offline) for k in CASES]}
    (DATA/"compare-metrics.json").write_text(json.dumps(result,ensure_ascii=False,indent=1),encoding="utf8")


if __name__=="__main__":
    main()
