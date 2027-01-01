"""Import numeric local adjustment files. Export a photo-free preset library."""
from pathlib import Path
import base64
import json
import re
import xml.etree.ElementTree as ET
from functools import lru_cache
import numpy as np
import pixparams


def interp(table, image):
    size=table.shape[0]
    coords=np.clip(image[...,::-1],0,1)*(size-1)
    low=np.minimum(coords.astype(np.int32),size-2)
    frac=coords-low
    out=np.zeros_like(image,dtype=np.float32)
    for i in (0,1):
        for j in (0,1):
            for k in (0,1):
                idx=low+[i,j,k]
                w=np.prod(np.where(np.array([i,j,k]),frac,1-frac),axis=-1)
                out+=table[idx[...,0],idx[...,1],idx[...,2]]*w[...,None]
    return out


def cube(text):
    size=0
    start,end=np.zeros(3),np.ones(3)
    entries=[]
    for raw in text.splitlines():
        cols=raw.split("#")[0].strip().split()
        if not cols or cols[0].upper()=="TITLE":continue
        op=cols[0].upper()
        if op=="LUT_3D_SIZE" and len(cols)==2:
            size=int(cols[1])
            if not 2<=size<=65:raise ValueError("支持 2 至 65 阶三维 LUT")
        elif op in ("DOMAIN_MIN","DOMAIN_MAX") and len(cols)==4:
            point=np.asarray(cols[1:],np.float32)
            if op=="DOMAIN_MIN":start=point
            else:end=point
        elif len(cols)==3 and size and len(entries)<size**3:
            entries.append(cols)
        else:raise ValueError("请导入标准 RGB 三维 CUBE 文件")
    if not size or len(entries)!=size**3 or not np.all(end>start):
        raise ValueError("CUBE 表不完整或范围不正确")
    table=np.array(entries,np.float32).reshape(size,size,size,3)
    if not np.isfinite(table).all() or not np.isfinite([start,end]).all():
        raise ValueError("LUT 中包含无效数字")
    grid=np.linspace(0,1,33,dtype=np.float32)
    b,g,r=np.meshgrid(grid,grid,grid,indexing="ij")
    rgb=np.stack([r,g,b],axis=-1)
    out=interp(table,(rgb-start)/(end-start))
    raw=np.uint8(np.clip(out*255+.5,0,255)).tobytes()
    return {"style":"cube","cube":base64.b64encode(raw).decode("ascii"),"strength":100}


@lru_cache(maxsize=4)
def read_cube(value):
    if not isinstance(value,str) or len(value)!=143748:
        raise ValueError("无效的三维调色表")
    table=np.frombuffer(base64.b64decode(value,validate=True),np.uint8)
    return table.reshape(33,33,33,3).astype(np.float32)/255


def xmp(raw):
    if re.search(r"<!\s*(?:ENTITY|DOCTYPE)",raw,re.I):
        raise ValueError("不支持带外部声明的 XMP")
    try:doc=ET.fromstring(raw)
    except ET.ParseError as exc:raise ValueError("XMP 文件格式无效") from exc
    params={}
    local=lambda s:s.rsplit("}",1)[-1]
    for row in doc.iter():
        for name,value in row.attrib.items():
            params[local(name)]=value
        if row.text and row.text.strip():params[local(row.tag)]=row.text.strip()
    mapping={"Exposure2012":"exposure","Contrast2012":"contrast","Highlights2012":"highlights",
        "Shadows2012":"shadows","Whites2012":"whites","Blacks2012":"blacks","Texture":"texture",
        "Clarity2012":"clarity","Vibrance":"vibrance","Saturation":"saturation","Dehaze":"dehaze",
        "Sharpness":"sharp","LuminanceSmoothing":"denoise","ColorNoiseReduction":"colorDenoise",
        "GrainAmount":"grain","PostCropVignetteAmount":"vignette","IncrementalTemperature":"warmth",
        "IncrementalTint":"tint"}
    result={}
    for name,key in mapping.items():
        if name not in params:continue
        value=float(params[name])
        if key=="exposure":value*=100
        limit=500 if key=="exposure" else 100
        lo=0 if key in ("grain","sharp","denoise","colorDenoise") else -limit
        result[key]=round(max(lo,min(value,limit)))
    hue={}
    for i,name in enumerate(("Red","Orange","Yellow","Green","Aqua","Blue","Purple","Magenta")):
        triplet=[round(max(-100,min(100,float(params.get(f"{word}Adjustment{name}",0)))))
                 for word in ("Hue","Saturation","Luminance")]
        if any(triplet):hue[str(i)]=triplet
    if hue:result["hsl"]=hue
    curves={}
    for row in doc.iter():
        code={"ToneCurvePV2012":"rgb","ToneCurvePV2012Red":"r","ToneCurvePV2012Green":"g",
              "ToneCurvePV2012Blue":"b"}.get(local(row.tag))
        if not code:continue
        points=[list(map(int,point.text.split(","))) for point in row.iter() if local(point.tag)=="li"
                and point.text and re.fullmatch(r"\s*\d{1,3},\s*\d{1,3}\s*",point.text)]
        if 2<=len(points)<=256 and all(max(xy)<=255 for xy in points):
            curves[code]=sorted(points)
    if curves:result["curves"]=curves
    return result


def decode_preset(name,text):
    if not isinstance(text,str) or len(text)>12582912:raise ValueError("请使用不超过 12 MB 的预设")
    suffix=Path(name).suffix.lower()
    text=text.lstrip("\ufeff")
    if suffix==".cube":values=cube(text)
    elif suffix==".xmp":values=xmp(text)
    else:
        data=json.loads(text)
        if not isinstance(data,dict):raise ValueError("无法识别预设")
        if data.get("format")=="snow/book-v1" and isinstance(data.get("presets"),list):
            return data["presets"][:100]
        def section(key):
            v=data.get(key,data)
            return json.loads(v) if isinstance(v,str) else v
        values=pixparams.translate(section("beautifyCfg"),section("paletteCfg"))
    if not values:raise ValueError("没有可以读取的调节参数")
    return [{"name":Path(name).stem,"params":values}]


def backup(folder,rows):
    root=Path(folder)
    if not root.is_dir():raise ValueError("请重新选择保存位置")
    payload=json.dumps({"format":"snow/book-v1","presets":rows},allow_nan=False,ensure_ascii=False,indent=1)
    for i in range(10000):
        path=root/("像素雪糕预设"+(f"_{i}" if i else "")+".snowpreset")
        try:
            with path.open("x",encoding="utf8") as f:f.write(payload)
            return path.name
        except FileExistsError:continue
    raise ValueError("请换一个文件夹保存")
