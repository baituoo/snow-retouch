"""Semantic and hand-drawn masks in oriented source coordinates."""
from pathlib import Path
import json
import cv2
import numpy as np

import brushes
import selections
import color
import complexion
import anatomy
from photos import decode, SUPPORTED
from vision import fit, smoothstep, soften, portrait_matte

REGIONS = ("subject", "body", "skin", "hair", "clothes")
HAIR_TONES={n:np.array(list(bytes.fromhex(rgb[1:])),np.float32) for n,_,_,rgb in
            json.loads(Path(__file__).with_name("hair_tones.json").read_text("utf8")) if n}
CLOTHING=("creaseTop","creaseBottom","clothEdge","stain","clothSweat","crease","fold","clothLight","clothTemp","clothSat")
FABRIC_CHILDREN=("topCoarse","topDetail","bottomCoarse","bottomDetail","edgeProtect","bgCoarse","bgDetail")
SCENE_MODIFIERS = ("hairDye","hairDyeAmount","strayPerson","strayBackground","hairStrands","bodyFine","bodyLow")
SCENE = (*complexion.SHARED,"stretchMarks","collarbone","bgEnhance","body","bodyLight","bodyEven","bodyTone","bodyRepair","babyRepair","bodyMatch","bodyFrequency","hairColor","hairLight","hairGloss","hairSeam","hairSmooth","grayHair","strayHair",
         *CLOTHING,"bgCrease",
         "blur","bgLight","bgSat","bgClean","bgSmooth",*anatomy.SKIN)
COMMON_SCENE = {*CLOTHING,"bgCrease","bgEnhance","blur","bgLight","bgSat","bgClean","bgSmooth"}
PERSON_SCENE = tuple(k for k in SCENE if k not in COMMON_SCENE)
PERSON_SCENE_KEYS = PERSON_SCENE+SCENE_MODIFIERS
BACKGROUND = ("blur","bgLight","bgSat","bgClean","bgSmooth","backdrop","backImage")
LOCAL = ("exposure","warmth","tint","contrast","brightness","shadows","highlights",
         "saturation","clarity","sharp","match")


def resized(field, size):
    if tuple(field.shape[1::-1]) == tuple(size):
        return field
    return cv2.resize(field, size, interpolation=cv2.INTER_LINEAR)


def slice_at(field, shape, start, rows):
    """Match cv2.resize pixel centers for a strip without allocating a full-resolution mask."""
    h,w = shape[:2]
    if (h,w)==field.shape[:2]:
        return field[start:start+rows]
    fh,fw = field.shape[:2]
    if h*w < 2800000:
        # A small strip through a cached matrix is faster than remapping full arrays.
        if rows == h:
            return resized(field, (w,h))
    y,x = np.indices((rows,w),np.float32)
    x += .5
    x *= fw/w
    x -= .5
    y += start+.5
    y *= fh/h
    y -= .5
    return cv2.remap(field,x,y,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)


def composite(image, other, weights, opacity=1, tint=False):
    height,width = image.shape[:2]
    if height*width < 3000000:
        weights = resized(weights,(width,height))
        if not tint:
            other = resized(other,(width,height))
    for start in range(0,height,192):
        pixels = image[start:start+192]
        mask = slice_at(weights, image.shape, start, len(pixels))[:,:,None]*np.float32(opacity)
        source = other if tint else slice_at(other, image.shape, start, len(pixels))
        out = pixels.astype(np.float32)
        out += mask*(source-out)
        pixels[:] = np.clip(out+.5,0,255).astype(np.uint8)


def matte(doc):
    if doc.matte is None:
        if doc.alpha is not None and doc.alpha.min()<230:
            doc.matte = doc.alpha.astype(np.float32)/255
        else:
            doc.matte = portrait_matte(doc.image, doc.masks[:,:,0])
    return doc.matte


def sky_mask(doc):
    if doc.sky is not None:
        return doc.sky
    sample = fit(doc.image,1080)
    h,w = sample.shape[:2]
    r,g,b = cv2.split(sample.astype(np.float32))
    y = cv2.cvtColor(sample, cv2.COLOR_RGB2GRAY).astype(np.float32)
    saturation = np.maximum.reduce((r,g,b))-np.minimum.reduce((r,g,b))
    blue = smoothstep(4,40,b-r)*smoothstep(-18,14,b-g)*smoothstep(70,143,y)
    cloud = smoothstep(148,212,y)*(1-smoothstep(15,66,saturation))
    # Reject high-frequency roof/tree textures, and require an unblocked path to the top edge.
    detail = cv2.blur(abs(y-soften(y,1.4)),(7,7))
    subject = resized(doc.masks[:,:,0],(w,h))
    score = np.maximum(blue,cloud)*(1-smoothstep(4,19,detail))*(1-subject)
    score *= 1-smoothstep(.54,.80,np.arange(h,dtype=np.float32)[:,None]/h)
    candidates = cv2.morphologyEx(np.uint8(score>.28),cv2.MORPH_CLOSE,np.ones((3,3),np.uint8))
    count,labels,stats,_ = cv2.connectedComponentsWithStats(candidates,connectivity=8)
    accept = np.zeros(count,np.float32)
    for i in np.unique(labels[:max(1,h//24)]):
        if i and stats[i,cv2.CC_STAT_AREA] >= max(5,h*w*.0018):
            accept[i]=1
    mask = accept[labels] * smoothstep(.04,.72,score)
    guided = cv2.ximgproc.guidedFilter(sample,mask,5,80)
    doc.sky = np.clip(.7*guided+.3*soften(mask,1.7),0,1)
    return doc.sky


def lower_garment(doc):
    """Return the lower share of the garment matte. The upper share is its
    complement, so applying the same setting twice never doubles the waist.
    Work in the smaller segmentation grid using the closest torso axis.
    """
    if getattr(doc,"lower_garment",None) is not None:return doc.lower_garment
    h,w=doc.masks.shape[:2]
    sy,sx=doc.image.shape[0]/h,doc.image.shape[1]/w
    yy,xx=np.ogrid[:h,:w]
    y=(yy.astype(np.float32)+.5)*sy
    x=(xx.astype(np.float32)+.5)*sx
    lower=np.zeros((h,w),np.float32)
    nearest=np.full((h,w),np.inf,np.float32)
    for u in anatomy.body_units(doc):
        start=u["shoulder"]
        length=u["width"]
        if u["hip"] is None:
            # A head-and-shoulders crop does not provide a reliable waist.
            axis=np.array([0,length*1.4],np.float32)
        else:
            axis=u["hip"]-start
        a,b=x-start[0],y-start[1]
        position=(a*axis[0]+b*axis[1])/max(1,float(axis@axis))
        t=np.clip(position,0,2.5)
        d=((a-axis[0]*t)**2+(b-axis[1]*t)**2)/max(1,length**2)
        weights=smoothstep(.69,.94,position) if u["hip"] is not None else np.zeros_like(d)
        # Sleeves remain part of the top even for arms hanging below the waist.
        for left,right in u["arms"]:
            line=right-left
            along=np.clip(((x-left[0])*line[0]+(y-left[1])*line[1])/max(1,float(line@line)),0,1)
            dist=((x-left[0]-along*line[0])**2+(y-left[1]-along*line[1])**2)/max(1,length**2)
            weights*=smoothstep(.005,.025,dist)
        take=d<nearest
        lower[take]=weights[take]
        nearest[take]=d[take]
    doc.lower_garment=np.clip(soften(lower,max(.6,max(h,w)*.002)),0,1)
    return doc.lower_garment


def fabric_bands(y,matte):
    """Separate small and broad creases without dragging background colour
    through a garment boundary. Protect strong seams, prints and silhouettes.
    """
    scale=max(y.shape)
    def mean(sigma):
        weight=soften(matte,sigma)
        return soften(y*matte,sigma)/np.maximum(.01,weight)
    detail=mean(max(1.2,scale*.0035))
    broad=mean(max(3,scale*.021))
    gradient=cv2.magnitude(cv2.Sobel(y,cv2.CV_32F,1,0),cv2.Sobel(y,cv2.CV_32F,0,1))
    preserve=1-.87*smoothstep(72,235,gradient)
    coarse=np.clip(broad-detail,-35,35)*preserve*.78
    fine=np.clip(detail-y,-29,29)*preserve*.84
    return coarse,fine


def garment_delta(doc,y,cloth,p):
    top=p.get("creaseTop",0)*.01
    bottom=p.get("creaseBottom",0)*.01
    coarse,fine=fabric_bands(y,cloth)
    def part(name,amount):
        return amount*(coarse*(.01*p.get(name+"Coarse",100))+fine*(.01*p.get(name+"Detail",100)))
    upper=part("top",top)
    if top==bottom and all(p.get("top"+k,100)==p.get("bottom"+k,100) for k in ("Coarse","Detail")):
        return upper*cloth
    lower=part("bottom",bottom)
    blend=resized(lower_garment(doc),y.shape[1::-1])
    return (upper+(lower-upper)*blend)*cloth


def semantic(doc, kind):
    if kind in ("clothTop","clothBottom"):
        lower=lower_garment(doc)
        return semantic(doc,"clothes")*(lower if kind=="clothBottom" else 1-lower)
    if kind in ("hands","feet","neck","figure"):
        return anatomy.region(doc,kind)
    if kind=="sky":
        return sky_mask(doc)
    if kind in ("subject","background"):
        alpha = matte(doc)
        return alpha if kind=="subject" else 1-alpha
    field=doc.masks[:,:,REGIONS.index(kind)]
    if kind in ("skin","body","clothes","hair"):
        # Remove the soft floor of the segmenter before stacking layers.
        return np.clip((field-.026)/.90,0,1)
    return field


def _ready(component):
    """Ignore tool placeholders until the user draws or picks a color."""
    kind = component.get("type", "brush")
    if kind == "brush":
        return bool(component.get("strokes"))
    if kind == "color":
        return len(component.get("sample") or []) == 3
    if kind in ("radial","linear"):
        return len(component.get("points") or []) == 2
    if kind in selections.MODEL_TYPES:
        return len(component.get("points") or []) >= (3 if kind == "free" else 1)
    return kind != "stack"


def aligned(data,faces):
    return faces(data) if faces else data


def mask(doc, params, sample, faces=None):
    """Generate the same pre-crop mask for the overlay and for the adjustment."""
    kind = params.get("type", "brush")
    h,w = sample.shape[:2]
    feather = params.get("feather",35)
    softness = min(h,w)*(.0009+.000073*feather)
    if kind=="stack":
        result = np.zeros((h,w),np.float32)
        # Inverting a new brush or an unfinished gradient must never turn
        # the whole photo into a selected region.
        parts=[c for c in (params.get("components") or [])[:128]
               if isinstance(c,dict) and c.get("active",True) and _ready(c)]
        if not any(not c.get("subtract") for c in parts):
            return result
        for component in parts:
            next_mask=mask(doc,component,sample,faces)
            if component.get("subtract"):result*=1-next_mask
            else:np.maximum(result,next_mask,out=result)
        if feather:result=soften(result,max(.35,min(h,w)*.00045*feather))
    elif kind=="preset":
        result=resized(preset_mask(doc,params.get("parts") or []),(w,h)).copy()
    elif kind in selections.MODEL_TYPES:
        query=params
        if faces and kind in ("smart","quick"):
            query={**params,"points":faces.source_points(params.get("points") or [])}
        result=resized(selections.interactive(doc,query),(w,h)).copy()
        edge=params.get("edge")
        if edge in ("expand","shrink"):
            kernel=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(5,5))
            result=(cv2.dilate if edge=="expand" else cv2.erode)(result,kernel)
        if feather:result=soften(result,softness*.6)
    elif kind in selections.SEMANTIC and ("person" in params or kind not in (*REGIONS,"background","sky","hands","feet","neck")):
        result=resized(selections.selection(doc,kind,params.get("person",-1)),(w,h)).copy()
        if feather:result=soften(result,softness*.43)
    elif kind in REGIONS or kind in ("background","sky","hands","feet","neck","figure"):
        result = resized(semantic(doc,kind),(w,h)).copy()
        result = soften(result, softness*.43) if feather else result
    elif kind in ("linear","radial"):
        y,x = np.ogrid[:h,:w]
        x=(x.astype(np.float32)+.5)/w
        y=(y.astype(np.float32)+.5)/h
        points=params.get("points",[[.5,.5],[.72,.74]])
        if len(points)!=2:return np.zeros((h,w),np.float32)
        (x0,y0),(x1,y1) = points
        dx,dy=x1-x0,y1-y0
        if kind=="linear":
            # The first handle has zero opacity, the second full opacity.
            span=max(.00001,dx*dx*w*w+dy*dy*h*h)
            projection=((x-x0)*dx*w*w+(y-y0)*dy*h*h)/span
            radius=.085+feather*.0083
            result=smoothstep(.5-radius,.5+radius,projection)
        else:
            r=np.sqrt(((x-x0)/max(.004,abs(dx)))**2+((y-y0)/max(.004,abs(dy)))**2)
            result=1-smoothstep(1-.0099*feather,1.002,r)
    elif kind=="color":
        if params.get("sample")==[]:return np.zeros((h,w),np.float32)
        rgb=np.array(params.get("sample",[192,142,118]), np.float32).reshape(1,1,3)/255
        dest=cv2.cvtColor(rgb,cv2.COLOR_RGB2Lab)
        lab=cv2.cvtColor(sample.astype(np.float32)/255,cv2.COLOR_RGB2Lab)-dest
        lab[:,:,0]*=.72
        distance=np.sqrt(np.sum(lab*lab,axis=2))
        radius=1+params.get("tolerance",30)*1.05
        result=1-smoothstep(radius*(1-.008*feather),radius+.5,distance)
        if feather:
            result=soften(result,softness*.53)
    elif kind=="luma":
        y=cv2.cvtColor(sample,cv2.COLOR_RGB2GRAY).astype(np.float32)/2.55
        lo,hi=params.get("lo",35),params.get("hi",100)
        margin=.04+.19*feather
        result=smoothstep(lo-margin,lo,y)*(1-smoothstep(hi,hi+margin,y))
    else:
        result=np.zeros((h,w),np.float32)
    # Automatic selections are defined on the original. Corrections drawn
    # by hand are already in the retouched photo's coordinates.
    if faces and kind not in ("stack","brush","linear","radial","free"):
        result=faces(result)
    result=brushes.paint(np.ascontiguousarray(result,np.float32),params.get("strokes") or [],feather)
    if params.get("invert"):
        result=1-result
    return np.clip(result*(params.get("opacity",100)/100),0,1)


ZONE_KEYS = (*LOCAL, "whites","blacks","vibrance","dehaze","texture","denoise",
             "colorDenoise","denoiseDetail","hsl","curves","levels","paramCurve","curveRanges",
             "grade","calibration","selective","colorEditor")


def zone_fields(row):
    fields={k:row[k] for k in ZONE_KEYS if row.get(k)}
    if fields.get("match") and row.get("reference"):
        fields["reference"]=row["reference"]
    else:
        fields.pop("match",None)
    return fields


def local_statistics(doc, image, values, weights=None):
    """Match the selected pixels of this branch, including previous adjustments."""
    if not (values.get("match") and values.get("reference") and weights is not None):
        return doc.info
    sample=fit(image,1500)
    fraction=resized(weights,sample.shape[1::-1])
    roi=sample[fraction>min(.36,float(fraction.max())*.7)]
    if len(roi)<150:return doc.info
    n=int(np.sqrt(len(roi)))
    return color.stats(roi[:n*n].reshape(n,n,3))


def feature_mask(doc,code,size):
    from face_tools import EYES, LIPS, MOUTH, OVAL
    width,height=size
    plane=np.zeros((height,width),np.float32)
    for face in doc.faces:
        x,y,r,b=[round(pos*total) for pos,total in zip(face.rect,(width,height,width,height))]
        if r<=x or b<=y:continue
        if code==6:local=np.clip(face.polygon(LIPS,.006)-face.polygon(MOUTH,.003),0,1)
        elif code==5:local=np.clip(sum(face.polygon(ids,.004) for ids in EYES),0,1)
        else:local=face.polygon(OVAL,.013)
        area=plane[y:b,x:r]
        np.maximum(area,resized(local,(r-x,b-y)),out=area)
    return plane


def preset_mask(doc,parts,memo=None):
    """Translate the available semantic selections into local mattes. Use
    the identical mask for the overlay, proxy rendering and export.
    """
    if memo is None:memo=getattr(doc,"preset_masks",{})
    if 0 not in memo:memo[0]=fit(doc.image,1080)
    sample=memo[0]
    height,width=sample.shape[:2]
    size=(width,height)
    def part(code):
        if code in memo:return memo[code]
        kind={2:"body",3:"hair",11:"skin",15:"subject",109:"background",
              905:"clothes",910:"clothes",911:"clothes"}.get(code)
        if kind:
            result=resized(semantic(doc,kind),size)
        elif code==101:result=resized(selections.selection(doc,"sky"),size)
        elif code==13:
            result=np.minimum(1.,part(11)+part(2))
        elif code in (1,5,6):
            result=feature_mask(doc,code,size)
        elif code in (102,104):
            result=resized(selections.selection(doc,"water" if code==102 else "mountain"),size)
        else:result=np.zeros((height,width),np.float32)
        memo[code]=result
        return result
    matte=np.zeros((height,width),np.float32)
    for code in parts[:12]:
        if type(code) is not int:continue
        if code>0:np.maximum(matte,part(code),out=matte)
        else:matte*=1-part(-code)
    return np.clip(matte,0,1)


class ColorRangePreview:
    """Read the selected pixels at the same point as the colour editor.

    A preset may have applied exposure, HSL and several earlier layers by
    the time this selection is reached. No sampling of the JPEG or tint.
    """
    def __init__(self,target,shape):
        self.target=target
        self.shape=shape[:2]
        self.field=None

    def wants(self,name):
        return self.field is None and name==self.target

    def measure(self,name,image,settings,info,auto,mask=None,origin=None):
        if not self.wants(name):return
        coverage=color.range_coverage(image,settings,info,auto,local=bool(name))
        if mask is not None:coverage*=resized(mask,image.shape[1::-1])
        if origin is None:
            self.field=coverage
        else:
            x,y=origin
            h,w=coverage.shape
            self.field=np.zeros(self.shape,np.float32)
            self.field[y:y+h,x:x+w]=coverage


def grade_zones(image,doc,params,faces=None,probe=None):
    layers=params.get("toneLayers") or []
    if not layers:return _base_zones(image,doc,params,faces,probe)
    memo=getattr(doc,"preset_masks",{})
    order=params.get("zoneOrder") or {}
    paired=min(order.values(),default=-1)
    if paired>0:
        if probe:probe.measure("",image,params,doc.info,doc.auto)
        color.grade(image,params,doc.info,doc.auto)
        params={"toneZones":params.get("toneZones")}
    # Primary mattes are complementary. Keep them in one pass to avoid a
    # seam. Additional selections (including second subject/bg) stack.
    base_done=False
    for index,layer in enumerate(layers[:64]):
        if not isinstance(layer,dict):continue
        if not base_done and layer.get("order",index)>=paired:
            _base_zones(image,doc,params,faces,probe)
            base_done=True
        if not layer.get("active",True) or not layer.get("parts"):continue
        values=layer.get("params") or {}
        fields=zone_fields(values)
        name=f"layer:{index}"
        if not fields and not (probe and probe.wants(name)):continue
        selection=values.get("selection")
        alpha=mask(doc,selection,fit(doc.image,1500),faces) if selection else aligned(preset_mask(doc,layer["parts"],memo),faces)
        bounds=cv2.boundingRect((alpha>.001).astype(np.uint8))
        if not bounds[2]:continue
        # Restrict expensive local passes to the selection's bounding box.
        h,w=image.shape[:2]
        sx,sy=w/alpha.shape[1],h/alpha.shape[0]
        x,y,bw,bh=bounds
        l,t=max(0,x-2),max(0,y-2)
        r,b=min(alpha.shape[1],x+bw+2),min(alpha.shape[0],y+bh+2)
        x0,y0=round(sx*l),round(sy*t)
        pixels=image[y0:round(sy*b),x0:round(sx*r)]
        if not pixels.size:continue
        info=local_statistics(doc,pixels,fields,alpha[t:b,l:r])
        if probe:probe.measure(name,pixels,fields,info,doc.auto,alpha[t:b,l:r],(x0,y0))
        if not fields:continue
        alt=pixels.copy()
        color.grade(alt,fields,info,doc.auto,local=True)
        color.finish(alt,fields)
        composite(pixels,alt,alpha[t:b,l:r])
    if not base_done:_base_zones(image,doc,params,faces,probe)
    return image


def _base_zones(image, doc, params,faces=None,probe=None):
    """Both branches start at the same pixel, including at soft hair edges.
    Only the subject candidate needs another full-size 8-bit image. The
    original buffer holds the background and is reused for the final result.
    """
    zones=params.get("toneZones") or {}
    def branch(key):
        row=zones.get(key) or {}
        if not row.get("active",True):return {},100
        fields=zone_fields(row)
        mix=row.get("lookMix",100) if params.get("style") not in (None,"none") else 100
        return fields,mix

    subject,s_mix=branch("subject")
    background,b_mix=branch("background")
    def global_pass(pixels,amount):
        p=params if amount==100 else {**params,"strength":params.get("strength",100)*amount/100}
        if probe:probe.measure("",pixels,p,doc.info,doc.auto)
        color.grade(pixels,p,doc.info,doc.auto)
    def apply(key,pixels,adjustments,weights=None):
        info=local_statistics(doc,pixels,adjustments,weights)
        if probe:probe.measure(key,pixels,adjustments,info,doc.auto,weights)
        if adjustments:
            color.grade(pixels,adjustments,info,doc.auto,local=True)
            color.finish(pixels,adjustments)
    if any(v.get("selection") for v in zones.values() if isinstance(v,dict)):
        # An edited AI matte can contain holes and overlap its counterpart.
        # Retain the regular complementary fast path for unmodified pairs.
        common=image.copy() if s_mix!=100 or b_mix!=100 else None
        global_pass(image,100)
        for key,fields,amount in (("background",background,b_mix),("subject",subject,s_mix)):
            if not fields and amount==100 and not (probe and probe.wants(key)):continue
            part=(zones.get(key) or {}).get("selection")
            alpha=mask(doc,part,fit(doc.image,1500),faces) if part else aligned(semantic(doc,key),faces)
            if not alpha.any():continue
            alt=image.copy() if amount==100 else common.copy()
            if amount!=100:global_pass(alt,amount)
            apply(key,alt,fields,alpha)
            composite(image,alt,alpha)
        return image
    if subject==background and s_mix==b_mix and not subject.get("match"):
        global_pass(image,s_mix)
        if probe and probe.target in ("subject","background"):
            matte=aligned(semantic(doc,probe.target),faces)
            probe.measure(probe.target,image,subject,doc.info,doc.auto,matte)
        apply(None,image,subject)
        return image
    alpha=aligned(semantic(doc,"subject"),faces)
    if not alpha.any():
        global_pass(image,b_mix)
        apply("background",image,background)
        return image
    if s_mix==b_mix:
        global_pass(image,s_mix)
        person=image.copy()
    else:
        person=image.copy()
        global_pass(person,s_mix)
        global_pass(image,b_mix)
    apply("subject",person,subject,alpha)
    bg_weights=1-alpha if background.get("match") or (probe and probe.wants("background")) else None
    apply("background",image,background,bg_weights)
    composite(image,person,alpha)
    return image


def locals_apply(image,doc,masks,faces=None,probe=None):
    for index,layer in enumerate(masks or []):
        name=f"local:{index}"
        if not layer.get("active",True) or not layer.get("opacity",100):continue
        edited=any(layer.get(key) for key in ZONE_KEYS)
        if not edited and not (probe and probe.wants(name)):continue
        # Range samples and AI prompts are defined in original image space.
        weights = mask(doc,layer,fit(doc.image if faces or layer.get("type")=="stack" else image,1700),faces)
        if not weights.any():
            continue
        info=local_statistics(doc,image,layer,weights)
        if probe:probe.measure(name,image,layer,info,doc.auto,weights)
        if not edited:continue
        candidate = image.copy()
        color.grade(candidate,layer,info,doc.auto,local=True)
        color.finish(candidate,layer)
        composite(image,candidate,weights)
        del candidate
    return image


def region_at(doc, coords):
    h,w=doc.masks.shape[:2]
    x,y=np.rint(np.clip(coords,0,1)*[w-1,h-1]).astype(int)
    values=doc.masks[y,x]
    if values[0]<.49:
        return "background"
    i=int(np.argmax(values[1:]))+1
    return REGIONS[i] if values[i]>.38 else "subject"


def background_plate(image, alpha, radius):
    # Normalize the blurred colors by the background area, so skin cannot bleed past edges.
    base=fit(image,1080)
    h,w=base.shape[:2]
    portion=resized(1-alpha,(w,h))
    weight=np.clip(portion,.001,1)[:,:,None]**3
    sigma=max(.7,max(h,w)*radius)
    blur_rgb=soften(base*weight,sigma)
    blur_weight=soften(weight,sigma).reshape(h,w,1)
    return np.clip(blur_rgb/np.maximum(blur_weight,1e-8),0,255).astype(np.uint8)


def _personal_delta(base,rgb,y,field,doc,p,protect):
    h,w=y.shape
    delta=np.zeros_like(rgb)
    anatomy.retouch(doc,rgb,y,delta,p,protect)
    if p.get("stretchMarks") or p.get("collarbone"):
        body_mask=field("body")[:,:,0]
        scale=np.array([w/doc.image.shape[1],h/doc.image.shape[0]])
        for unit in anatomy.body_units(doc):
            s=unit["shoulder"]*scale
            hip=unit["hip"]
            radius=unit["width"]*scale[0]
            if p.get("collarbone"):
                area=np.zeros((h,w),np.float32)
                cv2.ellipse(area,tuple(s.astype(int)),(max(1,round(.43*radius)),max(1,round(.18*radius))),0,0,360,1,-1)
                band=soften(y,max(.8,radius*.006))-soften(y,max(2,radius*.046))
                delta+=(soften(area,max(1.,radius*.04))*body_mask*np.clip(band,-21,18))[:,:,None]*(.006*p["collarbone"])
            if hip is not None and p.get("stretchMarks"):
                area=np.zeros((h,w),np.float32)
                center=.27*s+.73*hip*scale
                cv2.ellipse(area,tuple(center.astype(int)),(max(1,round(.36*radius)),max(1,round(.3*radius))),0,0,360,1,-1)
                lines=soften(y,max(1.1,radius*.008))-y
                delta+=(soften(area,max(1.,radius*.056))*body_mask*np.clip(lines,-17,17))[:,:,None]*(.008*p["stretchMarks"])
    if any(p.get(k) for k in (*complexion.SHARED,"body","bodyLight","bodyTone","bodyRepair","babyRepair","bodyFrequency")):
        cover=field("body")
        if protect is not None:
            cover *= 1-resized(protect,(w,h))[:,:,None]/np.float32(255)
        # Colour controls cover exposed skin on this person. The face mesh
        # handles facial pixels separately, with lip and eye protection.
        if any(p.get(k) for k in complexion.SHARED):
            x,t,bw,bh=cv2.boundingRect((cover[:,:,0]>.001).astype(np.uint8))
            if bw:
                roi=np.s_[t:t+bh,x:x+bw]
                for key in complexion.SHARED:
                    if p.get(key):
                        diff=complexion.response(rgb[roi],y[roi],key)
                        delta[roi]+=diff*cover[roi]*(p[key]*.01)
        if p.get("body"):
            smooth=cv2.bilateralFilter(base,7,24,3)
            delta+=np.clip(smooth-rgb,-18,18)*(.008*p["body"])*cover
        if p.get("bodyFrequency"):
            scale=max(w,h)
            fine=y-soften(y,max(.8,scale*.0015))
            low=soften(y,max(3,scale*.022))-soften(y,max(1.4,scale*.0045))
            correction=(np.clip(fine,-15,15)*p.get("bodyFine",10)*.011+
                        np.clip(low,-24,24)*p.get("bodyLow",50)*.006)
            delta+=correction[:,:,None]*cover*(p["bodyFrequency"]*.01)
        if p.get("bodyRepair"):
            diff=cv2.medianBlur(base,11).astype(np.float32)-rgb
            spot=smoothstep(5,24,np.max(diff,axis=2))
            delta+=np.clip(diff,-27,48)*spot[:,:,None]*cover*(.009*p["bodyRepair"])
        if p.get("babyRepair"):
            # Reduce small red marks separately, leaving normal skin texture
            # and neighbouring clothing untouched.
            redness=rgb[:,:,0]-.68*rgb[:,:,1]-.32*rgb[:,:,2]
            chroma=redness-soften(redness,max(1.2,max(w,h)*.009))
            heat=smoothstep(1,16,chroma)*smoothstep(12,58,y)
            repair=soften(rgb,max(.85,max(w,h)*.0045))-rgb
            delta+=np.clip(repair,-29,30)*heat[:,:,None]*cover*(.008*p["babyRepair"])
        if p.get("bodyLight"):
            delta += (rgb*(1-rgb/255))*(.0051*p["bodyLight"])*cover
        if p.get("bodyTone"):
            delta += np.array([.215,.012,-.198],np.float32)*p["bodyTone"]*cover
    dye=p.get("hairDye") in HAIR_TONES and p.get("hairDyeAmount")
    if dye or any(p.get(k) for k in ("hairColor","hairLight","hairGloss","hairSeam","hairSmooth","grayHair","strayHair")):
        hair=field("hair")
        if dye:
            tone=HAIR_TONES[p["hairDye"]]
            light=tone@color.LUMA
            # Local response to the swatch. Keep strand contrast and avoid
            # saturating pure highlights, which should remain nearly white.
            chroma=tone-light
            target=(y+.56*np.clip(light-y,-55,52))[:,:,None]
            strength=smoothstep(3,55,y)*(1-smoothstep(158,246,y))
            desired=target+chroma*(.59+.41*strength)[:,:,None]
            delta+=hair*(desired-rgb)*(.38+.62*strength)[:,:,None]*(dye*.01)
        if p.get("hairSmooth"):
            crisp=soften(y,max(.7,max(w,h)*.0016))
            delta+=hair*np.clip(crisp-y,-22,22)[:,:,None]*(p["hairSmooth"]*p.get("hairStrands",100)*.000075)
        if p.get("strayHair"):
            # Only target narrow stray strands at the outline.
            plane=hair[:,:,0]
            radius=max(1,round(max(w,h)*.0025))
            inner=cv2.erode(plane,np.ones((radius*2+1,)*2,np.uint8))
            rim=np.clip(plane-inner,0,1)*(1-smoothstep(.45,.92,inner))
            inside=field("subject")[:,:,0]
            rim*=(inside*p.get("strayPerson",100)+(1-inside)*p.get("strayBackground",100))*.01
            surrounding=soften(rgb,max(1.,radius*.85))
            delta+=np.clip(surrounding-rgb,-24,38)*rim[:,:,None]*(.008*p["strayHair"])
        if p.get("grayHair"):
            grey=(1-smoothstep(11,45,np.ptp(rgb,axis=2)))*smoothstep(76,180,y)
            neighbours=soften(y,max(2,max(w,h)*.018))
            delta-=hair*(np.clip(y-neighbours,0,55)*grey*p["grayHair"]*.011)[:,:,None]
        if p.get("hairSeam"):
            width=max(3,round(max(w,h)*.009))
            kernel=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*width+1,)*2)
            near=soften(cv2.morphologyEx(hair[:,:,0],cv2.MORPH_CLOSE,kernel),width*.33)
            base_y=soften(y,width*1.4)
            gap=smoothstep(6,43,y-base_y)*smoothstep(.5,.93,near)
            delta-=(gap*np.clip(y-base_y,0,75))[:,:,None]*(.0095*p["hairSeam"])
        delta+=hair*np.array([.23,.038,-.162],np.float32)*p.get("hairColor",0)
        delta+=hair*(.09+.95*(rgb/255)*(1-rgb/255))*p.get("hairLight",0)
        if p.get("hairGloss"):
            structure=np.clip(y-soften(y,max(2,max(h,w)*.012)),-15,26)
            shine=smoothstep(12,154,y)*(1-smoothstep(218,254,y))
            delta+=hair*(structure*.84+shine*25)[:,:,None]*(p["hairGloss"]*.01)
    return delta


def scene_inputs(doc,p):
    return anatomy.person_values(doc,p,PERSON_SCENE_KEYS)


def scene_key(rows,p):
    return (tuple(p.get(k) for k in sorted(COMMON_SCENE)+list(FABRIC_CHILDREN)),
            tuple(tuple(row.get(k) for k in PERSON_SCENE_KEYS) for row in rows))


def scene(image, doc, p, protect,rows=None):
    """Apply body and hair per person, then clothing and background once."""
    rows=rows or scene_inputs(doc,p)
    def active(row):
        return any(row.get(k) for k in PERSON_SCENE) or bool(row.get("hairDye") and row.get("hairDyeAmount"))
    if not any(active(row) for row in rows) and not any(p.get(k) for k in COMMON_SCENE):
        return
    base=fit(image,1500)
    h,w=base.shape[:2]
    rgb=base.astype(np.float32)
    y=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
    def field(kind):
        m=resized(semantic(doc,kind),(w,h))
        return smoothstep(.07,.91,m)[:,:,None]
    # These controls measure a colour reference. Sharing identical slider
    # values must not share the reference between people in a group photo.
    tone = any(row.get("bodyMatch") or row.get("bodyEven") for row in rows)
    personal = [{k:v for k,v in row.items() if k not in ("bodyMatch","bodyEven")}
                for row in rows] if tone else rows
    if len(personal)==1 or all(row==personal[0] for row in personal):
        delta=_personal_delta(base,rgb,y,field,doc,personal[0],protect)
    else:
        delta=np.zeros_like(rgb)
        owners=anatomy.ownership(doc)
        merged={}
        for i,row in enumerate(personal):
            if active(row):
                merged.setdefault(tuple(sorted(row.items())),[]).append(i)
        for ids in merged.values():
            weights=soften(np.isin(owners,ids).astype(np.float32),1.65)
            amount=resized(weights,(w,h))
            local=_personal_delta(base,rgb,y,field,doc,personal[ids[0]],protect)
            delta+=amount[:,:,None]*local
    if tone:
        body=field("body")[:,:,0]
        skin=field("skin")[:,:,0] if any(row.get("bodyMatch") for row in rows) else None
        if protect is not None:
            available=1-resized(protect,(w,h))/np.float32(255)
            body*=available
            if skin is not None:skin*=available
        owners=anatomy.ownership(doc) if len(rows)>1 else None
        complexion.unify_body(delta,rgb,y,body,skin,rows,owners)
    if any(p.get(k) for k in CLOTHING):
        cloth=field("clothes")
        if p.get("creaseTop") or p.get("creaseBottom"):
            delta+=garment_delta(doc,y,cloth[:,:,0],p)[:,:,None]
        # Preserve the two independent whole-garment sliders from older Snow projects.
        if p.get("crease"):
            texture=soften(y,max(1.4,max(h,w)*.0035))-y
            delta+=cloth*np.clip(texture,-29,29)[:,:,None]*(p["crease"]*.0084)
        if p.get("fold"):
            band=soften(y,max(3,max(h,w)*.023))-soften(y,max(1.1,max(h,w)*.002))
            delta+=cloth*np.clip(band,-35,35)[:,:,None]*(p["fold"]*.0078)
        if p.get("clothEdge"):
            edge=cv2.morphologyEx(cloth[:,:,0],cv2.MORPH_GRADIENT,np.ones((5,5),np.uint8))
            diff=soften(rgb,max(.8,max(h,w)*.0015))-rgb
            if p.get("edgeProtect",100):
                objects=np.maximum(field("hair")[:,:,0],np.maximum(field("skin")[:,:,0],field("body")[:,:,0]))
                edge*=smoothstep(.15,.78,cloth[:,:,0])*(1-objects)
            delta+=edge[:,:,None]*np.clip(diff,-29,29)*(.007*p["clothEdge"])
        if p.get("stain"):
            target=cv2.medianBlur(base,9).astype(np.float32)
            diff=target-rgb
            factor=smoothstep(3,21,np.max(abs(diff),axis=2))[:,:,None]
            delta+=cloth*factor*diff*(p["stain"]*.01)
        if p.get("clothSweat"):
            radius=max(3,max(w,h)*.034)
            reference=soften(y*cloth[:,:,0],radius)/np.maximum(.01,soften(cloth[:,:,0],radius))
            shadow=np.clip(reference-y,0,28)
            delta+=cloth*(shadow*smoothstep(3,18,shadow)*(.007*p["clothSweat"]))[:,:,None]
        delta+=cloth*rgb*(1-rgb/255)*(.009*p.get("clothLight",0))
        delta+=cloth*(rgb-y[:,:,None])*(.01*p.get("clothSat",0))
        delta+=cloth*np.array([.21,.025,-.185],np.float32)*p.get("clothTemp",0)
    if p.get("bgEnhance") or p.get("bgCrease") or any(p.get(k) for k in BACKGROUND[:5]):
        alpha=matte(doc)
        cover=field("background")
        other=rgb.copy()
        if p.get("blur"):
            other=resized(background_plate(base,alpha,p["blur"]*.00031),(w,h)).astype(np.float32)
        if p.get("bgEnhance"):
            lum=cv2.cvtColor(other,cv2.COLOR_RGB2GRAY)
            structure=lum-soften(lum,max(1,max(w,h)*.007))
            other+=(.28*(other-lum[:,:,None])+.65*np.clip(structure,-20,20)[:,:,None])*(.01*p["bgEnhance"])
        if p.get("bgClean"):
            filtered=cv2.medianBlur(other.astype(np.uint8),11)
            other += (filtered-other) * (.009*p["bgClean"])
        if p.get("bgCrease"):
            coarse,fine=fabric_bands(y,cover[:,:,0])
            other+=(coarse*p.get("bgCoarse",100)+fine*p.get("bgDetail",100))[:,:,None]*(p["bgCrease"]*.0001)
        if p.get("bgSmooth"):
            plate=resized(background_plate(base,alpha,.094),(w,h))
            other += np.clip(plate-other,-65,65)*(.0093*p["bgSmooth"])
        if p.get("bgSat"):
            luma=cv2.cvtColor(other,cv2.COLOR_RGB2GRAY)
            other+=(other-luma[:,:,None])*(p["bgSat"]*.01)
        if p.get("bgLight"):
            other+=other*(1-other/255)*(.012*p["bgLight"])
        delta+=cover*(other-rgb)
    for start in range(0,len(image),192):
        original=image[start:start+192]
        correction=slice_at(delta,image.shape,start,len(original))
        # Replace high-frequency detail on blurred backgrounds, including full-size exports.
        if p.get("blur") and image.shape!=base.shape:
            native=slice_at(rgb,image.shape,start,len(original))
            coverage=slice_at(cover[:,:,0],image.shape,start,len(original))[:,:,None]
            correction+=(native-original)*coverage*min(1,p["blur"]*.11)
        original[:]=np.clip(original+correction+.5,0,255).astype(np.uint8)


def external(path, edge):
    source = Path(path)
    if source.suffix.lower() not in SUPPORTED or not source.is_file():
        raise ValueError(f"找不到素材或格式不支持，请重新选择 {source.name}")
    return decode(source,edge)


def cover_asset(path, shape, position=0):
    h,w = shape[:2]
    rgb,alpha,_ = external(path,max(w,h))
    ih,iw = rgb.shape[:2]
    z = max(w/iw,h/ih)
    cw,ch = min(iw,max(1,round(w/z))),min(ih,max(1,round(h/z)))
    l = round((iw-cw)*.5)
    t = round((ih-ch)*np.clip(.5-position*.005,0,1))
    frame = rgb[t:t+ch,l:l+cw]
    m = alpha[t:t+ch,l:l+cw] if alpha is not None else None
    return frame,m


def gradient(c1,c2,count,shift=0):
    start=np.array(list(bytes.fromhex(c1.lstrip("#"))), np.float32)
    end=np.array(list(bytes.fromhex(c2.lstrip("#"))), np.float32)
    ramp=np.clip(np.linspace(0,1,count,dtype=np.float32)+shift,0,1)
    return (start+(end-start)*ramp[:,None,None]).astype(np.float32)


def replacements(image, doc, p, faces=None):
    """Apply skies and backdrops after global grading, so solid colors stay predictable."""
    h,w=image.shape[:2]
    if p.get("sky") and p.get("skyOpacity",85):
        palettes={"blue":("#377bd7","#def0fc"),"sunset":("#7c74b6","#ffb16d"),"night":("#0d1836","#546599")}
        position=p.get("skyPosition",0)
        weights=aligned(sky_mask(doc),faces)
        if p["sky"] in palettes:
            sky=gradient(*palettes[p["sky"]],min(900,h),position*.0035)
            sky=sky[np.minimum(len(sky)-1,np.rint(np.arange(len(sky))*1.72).astype(int))]
        else:
            sky,a=cover_asset(p["sky"],image.shape,position)
            if a is not None:
                weights=weights*resized(a,weights.shape[1::-1])/np.float32(255)
        composite(image,sky,weights,p.get("skyOpacity",85)/100)
    if not (p.get("backdrop") or p.get("backImage")) or not p.get("backOpacity",100):
        return
    alpha=aligned(matte(doc),faces)
    if p.get("backEdge"):
        # Positive moves the edge into the background, negative shrinks it towards the subject.
        pixels=p["backEdge"]*min(alpha.shape)*.000096
        n=max(1,round(abs(pixels)))
        kernel=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*n+1,2*n+1))
        changed=(cv2.dilate if pixels>0 else cv2.erode)(alpha,kernel)
        alpha=alpha+(changed-alpha)*min(1,abs(pixels))
    coverage=1-np.clip((alpha-.014)*1.03,0,1)
    if p.get("backImage"):
        new,a=cover_asset(p["backImage"],image.shape)
        if a is not None:
            coverage*=resized(a,coverage.shape[1::-1])/np.float32(255)
    else:
        new=gradient(p["backdrop"],p.get("backdropB") or p["backdrop"],min(h,1800))
    if p.get("backShadow"):
        work=fit(image,1280)
        gray=cv2.cvtColor(work,cv2.COLOR_RGB2GRAY).astype(np.float32)
        valid=gray[resized(coverage,work.shape[1::-1])>.84]
        reference=float(np.percentile(valid,84)) if len(valid) else 198.
        shadow=1-np.clip(1-soften(gray,3.6)/max(reference,32),0,.75)*(.0085*p["backShadow"])
        for start in range(0,h,192):
            dest=image[start:start+192]
            source=slice_at(new,image.shape,start,len(dest)).astype(np.float32)
            source*=slice_at(shadow,image.shape,start,len(dest))[:,:,None]
            part=slice_at(coverage,image.shape,start,len(dest))
            brushes.blend(dest,source,part,p.get("backOpacity",100)/100)
    else:
        composite(image,new,coverage,p.get("backOpacity",100)/100)
