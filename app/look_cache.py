"""Read completed local AI adjustment tables. The editor never reads source photos
from the other application, forwards paths, or writes in its workspace.
"""
from bisect import bisect_right
from pathlib import Path
import hashlib
import json
import math
import os
import re
import sqlite3
from preset_store import read_database
import struct

POINTS={90068:"rgb",90069:"r",90070:"g",90071:"b",21000:"lum"}
IGNORE_AMOUNT={*range(90073,90079),91152,91155,91158,91161,91107,91108}
ZONES={"all":"Common","subject":"MainBody","background":"Background"}
LIMIT=2_000_000


def decompress(data,expected):
    """LZ4 raw block with a caller-supplied decoded size. Bound every write."""
    if expected>LIMIT or expected<=0:raise ValueError("invalid block size")
    dst=bytearray()
    cursor=0
    def length(initial):
        nonlocal cursor
        n=initial
        if initial==15:
            while True:
                if cursor>=len(data):raise ValueError("truncated length")
                part=data[cursor]
                cursor+=1
                n+=part
                if part<255:break
        return n
    while cursor<len(data):
        token=data[cursor]
        cursor+=1
        n=length(token>>4)
        if cursor+n>len(data) or len(dst)+n>expected:raise ValueError("literal overflow")
        dst.extend(data[cursor:cursor+n])
        cursor+=n
        if cursor==len(data):break
        if cursor+2>len(data):raise ValueError("truncated match")
        offset=int.from_bytes(data[cursor:cursor+2],"little")
        cursor+=2
        if offset==0 or offset>len(dst):raise ValueError("invalid offset")
        n=4+length(token&15)
        if n>expected-len(dst):raise ValueError("match overflow")
        if n<=offset:
            start=len(dst)-offset
            dst.extend(dst[start:start+n])
        else:
            dst.extend((dst[-offset:]*((n+offset-1)//offset))[:n])
    if len(dst)!=expected:raise ValueError("size mismatch")
    return dst


def read_points(values,relative=False):
    if not isinstance(values,list) or len(values)%2 or not 4<=len(values)<=512:return
    if any(type(t) is not int for t in values):return
    x,y=values[::2],values[1::2]
    # A dragged black/white point can lie inside the input domain.
    if x[0]<0 or x[-1]>255 or any(i>=j for i,j in zip(x,x[1:])):return
    if min(y)<(-255 if relative else 0) or max(y)>255:return
    return values


def numeric_block(block,allowed,offsets=False):
    result={}
    if not isinstance(block,dict) or not block.get("Visible",True):return result
    params=block.get("Params")
    if not isinstance(params,list):return result
    for entry in params[:1000]:
        if not isinstance(entry,dict):continue
        code=entry.get("pf")
        if type(code) is not int:continue
        delta=offsets and entry.get("dt")==2
        key=("+" if delta else "")+str(code)
        if code in POINTS:
            points=read_points(entry.get("ae"),delta)
            if points is not None:result[key]=points
        elif code in allowed:
            value=entry.get("fe")
            if type(value) in (int,float) and (-1 if delta else 0)<=value<=1:
                result[key]=round(value,8)
    return result


def read_cache(file,allowed):
    if file.is_symlink() or not file.is_file() or not 28<=file.stat().st_size<=LIMIT:return {}
    with file.open("rb") as stream:
        data=stream.read(LIMIT+1)
    if len(data)>LIMIT or data[:2]!=b"\xee\xb6":return {}
    # A short cache tag, then the ordinary LZ4 block and its decoded byte count.
    tag_size=struct.unpack_from("<I",data,2)[0]
    if tag_size!=16 or len(data)<10+tag_size:return {}
    size=struct.unpack_from("<I",data,6+tag_size)[0]
    container=json.loads(decompress(data[10+tag_size:],size))
    if not isinstance(container,list) or len(container)>128:return {}
    result={}
    for entry in container:
        if not isinstance(entry,dict):continue
        idx=entry.get("id")
        raw=entry.get("jsonStr")
        if type(idx) is not int or not 1<=idx<=999 or not isinstance(raw,str):continue
        block=json.loads(raw)
        if not isinstance(block,dict):continue
        channels={short:numeric_block(block.get(name),allowed) for short,name in ZONES.items() if name in block}
        if channels.get("all"):result[str(idx)]=channels
    return result


def table_at(file,workspace,allowed):
    try:
        if file.resolve()!=file or not file.is_relative_to(workspace):return {}
        return read_cache(file,allowed)
    except (OSError,ValueError,RecursionError,struct.error):return {}


def collect(workspace,allowed):
    if not workspace:return {}
    project=workspace/"project"
    seen=set()
    result={}
    count=0
    pattern="user_*/*/thumbnail_cache/thumbnail_*_*/config_cache/ai_look_dir/ai_prex"
    for file in sorted(project.glob(pattern))[:1200]:
        table=table_at(file,workspace,allowed)
        if not table:continue
        count+=1
        key=hashlib.sha256(json.dumps(table,sort_keys=True).encode()).digest()
        if key in seen:continue
        seen.add(key)
        for idx,data in table.items():
            result.setdefault(idx,[]).append(data)
        if len(seen)>=80:break
    if not result:return {}
    return {"count":count,"unique":len(seen),"styles":result}


def _operation_block(raw,folder,kind,mtime):
    """An operation must point to this thumbnail's own adjustment file."""
    if not isinstance(raw,str) or len(raw)>2048:return
    file=Path(raw)
    if not file.is_absolute() or file.parent!=folder/"opt_record"/kind:return
    if not re.fullmatch("[A-Fa-f0-9]{32}",file.name):return
    try:
        if file.is_symlink() or file.resolve()!=file or not file.is_file():return
        stat=file.stat()
        if stat.st_mtime+2<mtime or not 0<stat.st_size<=LIMIT:return
        with file.open("rb") as handle:
            data=handle.read(LIMIT+1)
        if len(data)!=stat.st_size:return
        obj=json.loads(data)
        if isinstance(obj,dict):return obj
    except (OSError,ValueError,RecursionError):pass


def _operations(conn,idx,folder,mtime,labels):
    if not labels:return
    for table in ("thumb_opt_record","thumb_opt_record_bak"):
        try:
            sql=f"""SELECT json_extract(optJson,'$.lab2Name'),presetJsonPath,paletteJsonPath
                    FROM {table} WHERE thumbnailId=? AND enable=1 AND length(optJson)<32768
                    AND json_valid(optJson) AND json_extract(optJson,'$.labName')='预设'
                    AND length(presetJsonPath) BETWEEN 1 AND 2048
                    AND length(paletteJsonPath) BETWEEN 1 AND 2048 ORDER BY id DESC LIMIT 160"""
            for name,portrait,palette in conn.execute(sql,(idx,)):
                if name not in labels:continue
                beauty=_operation_block(portrait,folder,"preset",mtime)
                tone=_operation_block(palette,folder,"palette",mtime)
                if beauty and tone:yield name,beauty,tone
        except sqlite3.Error:continue


def profile_hints(folder, stem, modified):
    """Read only usable group codes and normalised bounds for the open image.

    Ignore unsupported groups, uncertain age bands and incomplete writes.
    Do not return any age, identifier, landmark array or original cache data.
    """
    try:
        file=folder/"c_p_f_e"/(stem+"_ext")
        if not file.is_file() or file.resolve()!=file:return []
        stat=file.stat()
        if stat.st_mtime+2<modified or not 0<stat.st_size<=LIMIT:return []
        with file.open("rb") as f:
            content=f.read(LIMIT+1)
        if len(content)!=stat.st_size:return []
        raw=json.loads(content)
        if not isinstance(raw,dict) or not isinstance(raw.get("face"),str):return []
        obj=json.loads(raw["face"])
        rows=obj.get("faces") if isinstance(obj,dict) else None
        if not isinstance(rows,list) or not 1<=len(rows)<=64:return []
        result=[]
        for row in rows:
            if not isinstance(row,dict):return []
            rect=row.get("faceBoxNormalized")
            if not isinstance(rect,list) or len(rect)!=4:return []
            if not all(type(v) in (int,float) and 0<=v<=1 for v in rect):return []
            x,y,w,h=rect
            if w<=0 or h<=0 or x+w>1.001 or y+h>1.001:return []
            age,code=row.get("age"),row.get("gender")
            if type(age) is not int or not 18<=age<55 or type(code) is not int:continue
            group={1:"男",2:"女"}.get(code)
            if group:result.append((x,y,w,h,group))
        return result
    except (OSError,ValueError,RecursionError):
        return []


def match_profiles(faces, hints):
    """Use only unambiguous one-to-one matches, independent of detector order."""
    if not hints or not faces:return {}
    by_face={}
    by_box={}
    for i,face in enumerate(faces):
        l,t,r,b=face.rect
        # Use the true bounds. face.rect includes padding clipped at image edges.
        a,c=face.points.min(axis=0)[:2]
        u,v=face.points.max(axis=0)[:2]
        x0,y0=l+(r-l)*a/face.w,t+(b-t)*c/face.h
        x1,y1=l+(r-l)*u/face.w,t+(b-t)*v/face.h
        area=(x1-x0)*(y1-y0)
        if area<=0:continue
        for j,(x,y,w,h,group) in enumerate(hints):
            overlap=max(0,min(x1,x+w)-max(x0,x))*max(0,min(y1,y+h)-max(y0,y))
            score=overlap/(area+w*h-overlap)
            if score<.25:continue
            by_face.setdefault(i,[]).append((j,score))
            by_box.setdefault(j,[]).append(i)
    return {str(i):hints[j][4] for i,matches in by_face.items() if len(matches)==1
            for j,score in matches if len(by_box[j])==1 and score>=.50}


def current_data(workspace,path,allowed,labels=(),*,hints=None):
    """Match only the image opened here, by path, size and cache age.
    Original records are transient. Never persist file paths or image identifiers.
    """
    matched,records={},{}
    if not workspace or not path:return matched,records
    try:
        path=Path(path).resolve()
        if not path.is_file():return matched,records
        stat=path.stat()
    except (OSError,ValueError):return matched,records
    root=Path(os.environ.get("APPDATA","."))/"PixCake-qt_pro"/"db"
    for db in sorted(root.glob("user_*/project_*/project.db")):
        if db.is_symlink() or not db.resolve().is_relative_to(root.resolve()):continue
        directory=workspace/"project"/db.parent.parent.name/db.parent.name[8:]/"thumbnail_cache"
        if not directory.is_dir() or directory.resolve()!=directory:continue
        try:
            with read_database(db) as conn:
                # Use the active source path as a filter, never fetch the paths of other images.
                rows=conn.execute("""SELECT id FROM thumbnail WHERE fileSize=?
                     AND replace(originalImagePath,char(92),'/')=? COLLATE NOCASE
                     ORDER BY id DESC LIMIT 4""",(stat.st_size,path.as_posix())).fetchall()
                for idx, in rows:
                    if type(idx) is not int:continue
                    folders=list(directory.glob(f"thumbnail_{idx}_*"))
                    if len(folders)!=1:continue
                    folder=folders[0]
                    if not folder.is_dir() or folder.resolve()!=folder:continue
                    if hints is not None and not hints:
                        hints.extend(profile_hints(folder,path.stem,stat.st_mtime))
                    cache=folder/"config_cache"/"ai_look_dir"/"ai_prex"
                    if cache.is_file() and cache.stat().st_mtime+2>=stat.st_mtime:
                        table=table_at(cache,workspace,allowed)
                        if table:matched=table
                    for name,beauty,tone in _operations(conn,idx,folder,stat.st_mtime,labels):
                        records.setdefault(name,(beauty,tone))
        except (OSError,sqlite3.Error):continue
    return matched,records


def current_table(workspace,path,allowed):
    return current_data(workspace,path,allowed)[0]


def amount(look):
    if not isinstance(look,dict):return 100
    value=look.get("Amount",100)
    if isinstance(value,dict):value=value.get("Common",100)
    if type(value) not in (int,float) or not 0<=value<=200:return 100
    return round(value)


def curve_y(points,x):
    xs=points[::2]
    if x<=xs[0]:return points[1]
    if x>=xs[-1]:return points[-1]
    i=max(0,min(len(xs)-2,bisect_right(xs,x)-1))
    a,u,b,v=points[2*i:2*i+4]
    return u+(v-u)*(x-a)/(b-a)


def curve_points(base,offset,level):
    # Do not synthesize control points at 0/255 outside the user's chosen ends.
    # The rendered integer control point is truncated after scaling the
    # ordinate about the identity line. Rounding moves some points by one.
    if offset is None:
        return [n for x,y in zip(base[::2],base[1::2])
                for n in (x,max(0,min(255,math.floor(x+(y-x)*level+1e-8))))]
    xs=sorted(set(offset[::2])|{x for x in base[::2] if offset[0]<x<offset[-2]})
    return [n for x in xs for n in (x,max(0,min(255,math.floor(
        x+(curve_y(base,x)-x)*level+curve_y(offset,x)+1e-8))))]


def edited_curve(values):
    return values[0]!=0 or values[-2]!=255 or values[::2]!=values[1::2]


def motion(base,offsets,schema):
    """Unrounded tracks for the interactive 0..200 control.

    Paths, mask data and fixed global adjustments are excluded. The zero
    stop already holds every value that is independent of the amount.
    """
    changes=offsets.get("all",{})
    values=[]
    curves={}
    for key,source in base.get("all",{}).items():
        code=int(key)
        if code in IGNORE_AMOUNT or key in changes:continue
        delta=changes.get("+"+key)
        if code in POINTS:
            if not edited_curve(source):continue
            if delta is None:
                points=[[x,x,y-x] for x,y in zip(source[::2],source[1::2])]
            else:
                xs=sorted(set(delta[::2])|{x for x in source[::2] if delta[0]<x<delta[-2]})
                points=[[x,x+curve_y(delta,x),curve_y(source,x)-x] for x in xs]
            curves[POINTS[code]]=points
        elif key in schema:
            initial=max(0,schema[key][2])
            if abs(source-initial)>1e-9:
                values.append([code,delta or 0,source-initial])
    result={}
    if values:result["values"]=sorted(values)
    if curves:result["curves"]=curves
    return result


def compose(base,changes,level,schema):
    """Apply the look amount in normalized space, add signed deltas, round once later."""
    entries=[]
    codes={int(k.lstrip("+")) for row in (base,changes) for k in row}
    for code in sorted(codes):
        key=str(code)
        delta="+"+key
        t=1.0 if code in IGNORE_AMOUNT else level*.01
        if code in POINTS:
            if key in changes:values=changes[key]
            else:values=curve_points(base.get(key,[0,0,255,255]),changes.get(delta),t)
            if edited_curve(values):entries.append({"pf":code,"ae":values})
            continue
        if key not in schema:continue
        initial=schema[key][2]
        if initial<0:initial=0
        value=changes.get(key,initial+(base.get(key,initial)-initial)*t+changes.get(delta,0))
        if code in (91152,91155,91158,91161):value=round(value,6)%1
        entries.append({"pf":code,"fe":min(1.,max(0.,value))})
    if any(e["pf"] in (3007,3008) for e in entries):entries.append({"pf":3009,"ie":8})
    return {"Params":entries}


def quantile(values,q):
    ordered=sorted(values)
    position=min(len(values)-1,max(0.,q*(len(values)-1)))
    a=int(position)
    t=position-a
    return ordered[a]*(1-t)+ordered[min(a+1,len(ordered)-1)]*t


def portrait_meter(skin, subject, background, bright, share, spread):
    """Return a bounded backlight adjustment and a separate face priority.

    The lookup table is deliberately small. A face in front of a bright
    background can fall far beyond its top quartile. Use luminosity ratios
    in stops rather than extrapolating the entire set of colour parameters.
    """
    def clamp(x):
        return max(0.,min(1.,float(x)))
    reliability=clamp((share-.025)/.16)*clamp((spread-35)/85)
    headroom=clamp((255-bright)/30)
    contrast=math.log2((background+16)/(subject+16))
    backlight=clamp((contrast-.45)*.92)*clamp((132-skin)/48)
    backlight*=headroom*reliability
    # When the global lift is strong avoid lifting the face twice.
    priority=clamp((180-subject)/84)*(1-backlight)*reliability
    highlight=clamp((skin-150)/70)
    return reliability,backlight,priority,highlight


# Mean global EV (hundredths of a stop) for the measured AI looks in
# portraits, after subtracting the common backlight lift. Rounded to .05 EV.
# No per-image data or photo identifiers are needed by the offline meter.
PORTRAIT_EV={"1":40,"2":60,"3":10,"4":30,"5":15,"6":40,"7":-10,"8":0,
             "10":-10,"11":40,"12":45,"13":80,"14":40,"15":30,"16":90,"17":40,"18":50}


def metered(table,fields,hints,number=None):
    """Adjust only variable exposure channels on an unseen portrait."""
    meter=hints.get("_portrait")
    if not meter:return table
    strength,backlight,priority,highlight=meter
    for zone,add in (("all",.8*backlight),("subject",.15*priority),("background",.10*priority)):
        values=table.get(zone,{})
        if "3000" not in values or "3000" not in fields.get(zone,{}):continue
        # 3000 is normalised over ten stops. Measured AI adjustments
        # are quantised to twentieths of a stop.
        ev=(values["3000"]-.5)*10
        if zone=="all" and number in PORTRAIT_EV:
            # Use the portrait prior when the face is well exposed and
            # the matte is reliable. Defer to the photo in bright scenes.
            confidence=.8*strength*(1-highlight)
            ev+=confidence*(PORTRAIT_EV[number]*.01-ev)
        ev+=add
        ev+=strength*(round(ev*20)/20-ev)
        values["3000"]=round(max(0.,min(1.,.5+ev*.1)),8)
    return table


def picture_hints(doc):
    """For a new photo, pick positions in each measured parameter distribution.
    The heuristic is local to this app and is never used on a matched cache.
    """
    if doc is None:return {}
    import cv2
    import numpy as np
    from vision import fit
    doc.analyze()
    sample=fit(doc.image,384)
    y=cv2.cvtColor(sample,cv2.COLOR_RGB2GRAY)
    matte=cv2.resize(doc.masks[:,:,0],y.shape[1::-1],interpolation=cv2.INTER_LINEAR)
    result={}
    scene_mid=doc.info["tone"][3]
    for label,mask in (("all",None),("subject",matte>.65),("background",matte<.23)):
        values=y.ravel() if mask is None else y[mask]
        if len(values)<max(100,.02*y.size):
            result[label]={}
            continue
        black,low,mid,high,white=np.percentile(values,[3,22,50,78,97])
        # The image drives exposure and the two ends of the tonal scale separately.
        if label=="all":exposure=.5+doc.auto["ev"]*.79
        else:exposure=.5+(scene_mid-mid)/145
        red,green,blue=doc.info["wb"]
        def limit(v):return float(np.clip(v,.08,.92))
        result[label]={
            "3000":limit(exposure),"3002":limit(.5+(201-(white-black))/260),
            "3003":limit(.5+(211-.65*white-.35*high)/130),
            "3004":limit(.5+(72-low)/152),"3020":limit(.5+(228-white)/119),
            "3021":limit(.5+(22-black)/105),
            "3007":limit(.5+(red-blue)/24),"3008":limit(.5-green/15)
        }
    if getattr(doc,"faces",None) and result["subject"] and result["background"]:
        face_light=float(np.median([face.median for face in doc.faces]))
        subject=float(np.median(y[matte>.65]))
        background=float(np.median(y[matte<.23]))
        black,*_,white=doc.info["tone"]
        meter=portrait_meter(face_light,subject,background,white,float((matte>.65).mean()),white-black)
        strength,backlight,priority,highlight=meter
        result["_portrait"]=meter
        # Foreground darkness is already included in metering, so it
        # should not also drive the black and shadow sliders upward.
        def move(zone,key,target):
            hint=result[zone]
            hint[key]=limit(hint[key]+strength*(target-hint[key]))
        move("all","3000",.625-.50*highlight-.28*max(0,(white-243)/12))
        move("all","3004",.16+.24*highlight)
        move("all","3021",.32+.10*backlight)
        move("subject","3000",.50)
        move("subject","3003",.65+.22*priority)
        move("subject","3004",.5-.27*priority)
        move("background","3000",.50)
    return result


# Only these numeric tone and WB controls vary in the offline estimate.
ADAPTIVE_CODES=("3000","3002","3003","3004","3020","3021","3007","3008")


def summary_bands(tables,schema):
    """Two coarse aggregate means per control, never per-photo records."""
    if len(tables)<12:return {}
    bands={}
    for part in ZONES:
        rows=[r[part] for r in tables if part in r]
        if len(rows)<12:continue
        width=max(4,len(rows)//4)
        values={}
        for key in ADAPTIVE_CODES:
            if key not in schema:continue
            neutral=max(0,schema[key][2])
            entries=sorted(r.get(key,neutral) for r in rows)
            ends=[round(sum(edge)/width,5) for edge in (entries[:width],entries[-width:])]
            if ends[0]!=ends[1]:values[key]=ends
        if values:bands[part]=values
    return bands


def from_bands(medians,bands,hints,number=None):
    """Interpolate between the published aggregate means and the median.
    This is an approximate fallback only. Exact image matches bypass it.
    """
    result={part:dict(data) for part,data in medians.items()}
    for part,fields in bands.items():
        if part not in result:continue
        target=result[part]
        for key,(lower,upper) in fields.items():
            if key not in target or key not in ADAPTIVE_CODES:continue
            position=hints.get(part,{}).get(key,.5)-.5
            middle=target[key]
            extreme=lower if position<0 else upper
            target[key]=round(middle+(extreme-middle)*min(1,abs(position)/.375),8)
    return metered(result,bands,hints,number)


def estimate(tables,hints,schema,number=None):
    """Medians for fixed settings and empirical quantiles for picture-dependent fields."""
    out={}
    exposure={}
    for part in ZONES:
        rows=[t[part] for t in tables if part in t]
        if not rows:continue
        sample={}
        for k in set().union(*(row.keys() for row in rows)):
            code=int(k)
            if code in POINTS:
                points=[row.get(k,[0,0,255,255]) for row in rows]
                xs=sorted({x for curve in points for x in curve[::2]})
                sample[k]=[n for x in xs for n in (x,round(quantile([curve_y(c,x) for c in points],.5)))]
            elif k in schema:
                default=max(0,schema[k][2])
                q=hints.get(part,{}).get(k,.5)
                sample[k]=round(quantile([row.get(k,default) for row in rows],q),8)
        if len({row.get("3000",.5) for row in rows})>1:
            exposure[part]={"3000"}
        out[part]=sample
    return metered(out,exposure,hints,number)


def merged(base,offsets,amount,schema,translate):
    """Produce exactly the editor parameters used for both preview and export."""
    result={}
    for part in ZONES:
        if part not in base and part not in offsets:continue
        # AILook.Amount.Common applies to the full-image sliders. Rendered
        # per-mask parameters stay at their own strengths, including when
        # the recipe uses a reduced base look (e.g. 70, 80, 90).
        block=compose(base.get(part,{}),offsets.get(part,{}),amount if part=="all" else 100,schema)
        values=translate(block,schema)
        if part=="all":result.update(values)
        else:
            # Mask temperature and tint are local shifts. Only the global
            # white-balance selector has a mode (e.g. custom / as shot).
            values.pop("wbType",None)
            result.setdefault("toneZones",{})[part]=values
    return result
