"""Photo space selections used by the local panel, presets and export."""
import atexit
import cv2
import numpy as np
from vision import fit, soften, smoothstep, MODELS, model_options
from face_tools import EYES, BROWS, OVAL, LIPS, MOUTH

SCENE = {"sky": (2,), "grass": (9,29), "water": (21,26,60,109,113,128),
         "ground": (3,6,11,13,52,53,54,91,94), "rocks": (34,), "beach": (46,),
         "mountain": (16,68), "building": (1,25,48,61,84)}
FEATURES={"face","portraitSkin","brows","eyeWhite","iris","lips","teeth","mouth","ears","eyes","jewelry"}
WEAR = {"hat","top","inner","tie","dress","bottom","gloves","socks","shoes","bag","other"}
SEMANTIC = {*SCENE, *FEATURES, *WEAR, "allSkin","clothes","subject","background","hair",
            "pet","neck","hands","feet","body","skin","clothTop","clothBottom"}
MODEL_TYPES = {"smart","quick","free"}


_models={}

@atexit.register
def close():
    for model in _models.values():model.close()
    _models.clear()


def light_model(name):
    if name not in _models:_models[name]=_open(name)
    return _models[name]


def _open(name):
    import mediapipe as mp
    vision=mp.tasks.vision
    base=mp.tasks.BaseOptions(model_asset_buffer=(MODELS/(name+".tflite")).read_bytes())
    if name=="point":
        return vision.InteractiveSegmenter.create_from_options(vision.InteractiveSegmenterOptions(
            base_options=base, output_confidence_masks=True))
    return vision.ImageSegmenter.create_from_options(vision.ImageSegmenterOptions(
        base_options=base, output_confidence_masks=True))


def classify(file, tensor):
    """Discard the full tensor before rendering any image-size mask."""
    import onnxruntime as ort
    opts = model_options()
    session = ort.InferenceSession(str(MODELS/file), sess_options=opts, providers=["CPUExecutionProvider"])
    logits = session.run(None, {session.get_inputs()[0].name: np.ascontiguousarray(tensor,np.float32)})
    channels = logits[0][0]
    if channels.shape[0] > channels.shape[-1]:
        channels = channels.transpose(2,0,1)
    # Argmax along the first dimension without a second 150 MiB transpose.
    winner = np.zeros(channels.shape[1:],np.uint8)
    best = channels[0].copy()
    for i,c in enumerate(channels[1:],1):
        winner[c>best]=i
        np.maximum(c,best,out=best)
    return winner


def landscape(doc):
    if "scene-map" not in doc.parts:
        small = cv2.resize(doc.image, (512,512), interpolation=cv2.INTER_AREA)
        x = small.astype(np.float32)/255
        x -= np.float32([.485,.456,.406])
        x /= np.float32([.229,.224,.225])
        doc.parts["scene-map"] = classify("landscape.onnx",x.transpose(2,0,1)[None])
    return doc.parts["scene-map"]


def guided(sample, mask, strength=.75):
    m = cv2.resize(mask.astype(np.float32), sample.shape[1::-1])
    radius=max(2,round(max(m.shape)*.004))
    cleaned=cv2.ximgproc.guidedFilter(sample,m,radius,62)
    return np.clip(cleaned*strength+soften(m,.66)*(1-strength),0,1)


def animals(frame):
    import mediapipe as mp
    sample=fit(frame,580)
    model=light_model("pet")
    img=mp.Image(image_format=mp.ImageFormat.SRGB,data=np.ascontiguousarray(sample))
    result=model.segment(img)
    w=np.zeros(sample.shape[:2],np.float32)
    for label,mask in zip(model.labels,result.confidence_masks):
        if label in ("bird","cat","dog"):
            w+=mask.numpy_view().reshape(w.shape)
    return guided(frame,smoothstep(.18,.83,w))


def face_area(doc, frame, kind, person=-1):
    h,w=frame.shape[:2]
    out=np.zeros((h,w),np.float32)
    for i,face in enumerate(doc.faces):
        if person>=0 and person!=i:continue
        x,y,r,b=[round(v*n) for v,n in zip(face.rect,(w,h,w,h))]
        if r<=x or b<=y:continue
        p,s=face.points,face.width
        if kind=="face":m=face.polygon(OVAL,.009)
        elif kind=="portraitSkin":m=face.mask
        elif kind=="brows":
            m=np.maximum(*(face.polygon(ids,.0045,.002) for ids in BROWS))
        elif kind in ("eyeWhite","iris","eyes"):
            m=np.zeros((face.h,face.w),np.float32)
            for n,ids in enumerate(EYES):
                eye=face.polygon(ids,.0025)
                if kind=="eyes":
                    np.maximum(m,eye,out=m)
                    continue
                start=468+5*n
                if len(p)>=start+5:
                    mid=p[start]
                    radius=np.median(np.linalg.norm(p[start+1:start+5]-mid,axis=1))
                else:
                    mid=p[ids].mean(axis=0)
                    radius=np.linalg.norm(p[ids[0]]-p[ids[8]])*.234
                center=face.ellipse(*mid,radius,radius)
                iris=smoothstep(.51,.69,center)
                np.maximum(m,eye*(iris if kind=="iris" else 1-iris),out=m)
        elif kind in ("lips","teeth","mouth"):
            inner=face.polygon(MOUTH,.0027)
            if kind=="lips":m=np.clip(face.polygon(LIPS,.003)-inner,0,1)
            else:
                rgb=face.frame.astype(np.float32)
                l=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
                neutral=1-smoothstep(25,75,np.ptp(rgb,axis=2))
                bright=smoothstep(max(62,face.median*.65),max(106,face.median*1.12),l)
                m=inner*(neutral*bright if kind=="teeth" else 1-neutral*bright)
        else:
            # Ears and small earrings just outside the mesh. Suppress hair on
            # the occluded side and spot metal by local chroma or contrast.
            l=cv2.cvtColor(face.frame,cv2.COLOR_RGB2GRAY).astype(np.float32)
            m=np.zeros_like(l)
            for side,point in ((-1,234),(1,454)):
                mid=p[point]+(s*side*.033,s*.02)
                ellipse=face.ellipse(*mid,s*.062,s*.135)
                if kind=="jewelry":
                    lower=face.ellipse(mid[0],mid[1]+s*.108,s*.048,s*.073)
                    contrast=abs(l-soften(l,max(1.,s*.018)))
                    spot=smoothstep(18,52,contrast)*smoothstep(42,124,l)
                    ellipse*=lower*cv2.dilate(spot,np.ones((3,3),np.uint8))
                else:
                    ellipse*=smoothstep(.05,.70,face.cover)*(1-face.polygon(OVAL,.009))
                np.maximum(m,smoothstep(.065,.50,ellipse),out=m)
        target=out[y:b,x:r]
        np.maximum(target,cv2.resize(m,(r-x,b-y)),out=target)
    return np.clip(out,0,1)


def _water_edges(frame,foreground,combined,search,extent):
    """Close cool reflection gaps beside subject outlines without bridging a person."""
    sure=(combined>.82)&(foreground<.12)
    core=foreground>.6
    if not sure.any() or not core.any():return None
    radius=max(3,round(min(combined.shape)*.087))
    border=cv2.dilate(core.astype(np.uint8),np.ones((radius*2+1,)*2,np.uint8))
    gaps=(border!=0)&(foreground<.45)&(combined<.995)&(search>.1)
    if not gaps.any():return None
    dist,idx=cv2.distanceTransformWithLabels((~sure).astype(np.uint8),cv2.DIST_L2,5,
                                             labelType=cv2.DIST_LABEL_PIXEL)
    y,x=np.nonzero(gaps&(dist<radius))
    if not len(y):return None
    ids=idx[y,x]
    anchor=np.zeros((int(idx.max())+1,3),np.uint8)
    anchor[idx[sure]]=frame[sure]
    delta=np.max(np.abs(frame[y,x].astype(np.float32)-anchor[ids]),axis=1)
    weight=(1-smoothstep(12,30,delta))*(1-smoothstep(.6,1,dist[y,x]/radius))
    # A narrow solid occluder must still separate similar colours on its sides.
    _,zones=cv2.connectedComponents(np.uint8(foreground<.82))
    groups=np.zeros(len(anchor),zones.dtype)
    groups[idx[sure]]=zones[sure]
    weight*=search[y,x]*(groups[ids]==zones[y,x])
    out=combined.copy()
    out[y,x]=np.maximum(out[y,x],weight*extent[y,0])
    return out


def water_surface(frame,labels,seed,foreground):
    """Recover bright water between the shore and a foreground portrait.

    A reflected sky can be classified as a road or a tree. Only extend a
    continuous, wide band of actual water along its rows, onto connected
    cool or neutral reflections. Do not infer a lake from colour alone.
    """
    h,w=seed.shape
    true=(seed>.64)&(foreground<.35)
    if true.mean()<.026:return seed
    rows=true.mean(1).astype(np.float32)
    support=cv2.GaussianBlur(rows[:,None],(1,0),max(.7,h*.008))
    if (support>.13).mean()<.055:return seed
    support=smoothstep(.025,.097,support)
    def membership(classes):
        return cv2.resize(np.isin(labels,classes).astype(np.float32),(w,h))
    r,g,b=cv2.split(frame.astype(np.float32))
    # Constrain new reflection pixels by colour and by the scene label.
    cool=(1-smoothstep(2,15,r-g))*(1-smoothstep(10,26,g-b))
    shine=smoothstep(92,158,g)*(1-smoothstep(22,57,abs(r-b)))
    near=cv2.dilate(true.astype(np.uint8),np.ones((max(3,h//18),max(3,w//11)),np.uint8))
    candidate=membership((4,13,16))*(1-foreground)
    confidence=candidate*cool*support*np.maximum(shine,near*smoothstep(0,15,g-r))
    links=((confidence>.29)|true).astype(np.uint8)
    count,index=cv2.connectedComponents(links)
    touches=np.bincount(index[true],minlength=count)>max(16,h*w*.0009)
    touches[0]=False
    extra=confidence*touches[index]
    # The two classes share a boundary. Filter their combined coverage once.
    # Taking the maximum of two feathered half-masks leaves a dark seam.
    if not extra.any():return seed
    native=membership(SCENE["water"])
    # Nearby water is evidence for a reflection to the side, not for
    # growing the waterline into the bank above or below the lake.
    extent=(native if native.any() else seed).max(axis=1,keepdims=True)
    combined=np.minimum(extent,native+extra)
    base=np.maximum(seed,guided(frame,combined))
    search=(membership((4,9,12,13,16))>.01)*(g>70)*(support>.15)*cool
    improved=_water_edges(frame,foreground,combined,search,extent)
    if improved is None:return base
    add=np.maximum(0,guided(frame,improved)-base)
    return base+add*(1-smoothstep(.10,.40,foreground))


def semantic(doc, kind, person=-1):
    import anatomy, regions
    if 0 not in doc.preset_masks:doc.preset_masks[0]=fit(doc.image,1080)
    frame=doc.preset_masks[0]
    size=frame.shape[1::-1]
    resize=lambda a:regions.resized(a,size)
    empty=lambda:np.zeros(frame.shape[:2],np.float32)
    if person >= len(doc.faces):return empty()
    if kind in FEATURES:return face_area(doc,frame,kind,person)
    if kind in SCENE:
        labels=landscape(doc)
        area=guided(frame,np.isin(labels,SCENE[kind]))
        foreground=resize(regions.matte(doc))
        if kind=="water":area=water_surface(frame,labels,area,foreground)
        return area*(1-foreground)
    if kind=="pet":return animals(frame)
    if kind=="allSkin":m=np.minimum(1,semantic(doc,"skin",person)+semantic(doc,"body",person))
    elif kind in WEAR:m=garment(doc,frame,kind)
    elif kind=="skin":
        # Exclude eyes, brows and lips from the face skin adjustment.
        m=resize(regions.semantic(doc,"skin"))
        if doc.faces:
            areas=face_area(doc,frame,"face",person)
            refined=face_area(doc,frame,"portraitSkin",person)
            m=np.maximum(m*(1-areas),np.minimum(m,refined))
    elif kind in SEMANTIC:m=resize(regions.semantic(doc,kind))
    else:return empty()
    if person>=0 and len(doc.faces)>1 and kind!="allSkin":
        weight=(anatomy.ownership(doc)==person).astype(np.float32)
        m=m*resize(soften(weight,2.0))
    return np.clip(m,0,1)


def selection(doc,kind,person=-1):
    key=("local-mask",kind,person)
    memo=doc.preset_masks
    if key not in memo:
        reverse=[k for k in memo if isinstance(k,tuple) and k[0]=="local-mask"]
        for old in reverse[:-15]:memo.pop(old,None)
        matte=semantic(doc,kind,person)
        memo[key]=np.uint8(matte*255+.5)
    return memo[key].astype(np.float32)*(1/255)


GARMENTS={"hat":(1,), "top":(4,), "dress":(7,), "bottom":(5,6), "bag":(16,),
          "shoes":(9,10), "other":(3,8,17)}


def garment(doc, frame, kind):
    """ATR classes plus conservative subregions for categories not labelled by ATR."""
    import regions, anatomy
    if "garment-map" not in doc.parts:
        h,w=doc.image.shape[:2]
        a,b=max(1,round(w*512/max(w,h))),max(1,round(h*512/max(w,h)))
        l,t=(512-a)//2,(512-b)//2
        square=np.zeros((512,512,3),np.uint8)
        square[t:t+b,l:l+a]=cv2.resize(doc.image,(a,b),interpolation=cv2.INTER_AREA)[:,:,::-1]
        x=square.astype(np.float32)/255
        x-=np.float32([.406,.456,.485])
        x/=np.float32([.225,.224,.229])
        codes=classify("garment.onnx",x.transpose(2,0,1)[None])
        doc.parts["garment-map"]=cv2.resize(codes,(512,512),interpolation=cv2.INTER_NEAREST)[t:t+b,l:l+a].copy()
    labels=doc.parts["garment-map"]
    h,w=frame.shape[:2]
    p=lambda name:guided(frame,np.isin(labels,GARMENTS[name]))
    cloth=regions.resized(regions.semantic(doc,"clothes"),(w,h))
    if kind in GARMENTS:
        m=p(kind)
        if kind in ("top","bottom","dress"):
            m*=np.clip(cloth*1.28,0,1)
        elif kind=="other":
            acc=doc.masks[:,:,0]-doc.masks[:,:,1:].sum(axis=2)
            m=np.maximum(m,regions.resized(np.clip(acc,0,1),(w,h)))
        return m
    if kind in ("gloves","socks"):
        share=regions.resized(anatomy.region(doc,"hands" if kind=="gloves" else "feet"),(w,h))
        bare=regions.resized(doc.masks[:,:,1],(w,h))
        if kind=="socks":share*=1-p("shoes")
        return np.minimum(share,cloth)*(1-bare)
    # Restrict inner layers and narrow neckties to the middle of the upper body.
    top=p("top")*cloth
    mid=np.zeros((h,w),np.float32)
    for f in doc.faces:
        cx=(f.rect[0]+(f.rect[2]-f.rect[0])*f.points[152,0]/f.w)*w
        cy=(f.rect[1]+(f.rect[3]-f.rect[1])*f.points[152,1]/f.h)*h
        s=max(3.,(f.rect[2]-f.rect[0])*f.width*w/f.w)
        yy=(np.arange(h,dtype=np.float32)[:,None]-cy)/s
        xx=np.abs((np.arange(w,dtype=np.float32)[None,:]-cx)/s)
        area=1-smoothstep(.105,.24,xx) if kind=="tie" else 1-smoothstep(.26,.62,xx)
        np.maximum(mid,area*smoothstep(-.1,.18,yy)*(1-smoothstep(1.28,2.4,yy)),out=mid)
    l=cv2.cvtColor(frame,cv2.COLOR_RGB2GRAY).astype(np.float32)
    if kind=="tie":
        return np.maximum(guided(frame,labels==17),mid*top*smoothstep(5,30,soften(l,.055*w)-l))
    return mid*top*smoothstep(4,18,np.abs(l-soften(l,.085*w)))


def point_mask(doc, frame, uv):
    """Google MagicTouch, one positive prompt per component. Cache in source space."""
    import mediapipe as mp
    from mediapipe.tasks.python.components.containers.keypoint import NormalizedKeypoint
    roi=mp.tasks.vision.InteractiveSegmenterRegionOfInterest
    sample=fit(frame,720)
    u,v=np.clip(uv,0.0001,.9999)
    image=mp.Image(image_format=mp.ImageFormat.SRGB,data=np.ascontiguousarray(sample))
    query=roi(format=roi.Format.KEYPOINT,keypoint=NormalizedKeypoint(float(u),float(v)))
    answer=light_model("point").segment(image,query)
    mask=answer.confidence_masks[-1].numpy_view().reshape(sample.shape[:2])
    return guided(frame,smoothstep(.12,.88,mask))


def interactive(doc, source):
    frame=fit(doc.image,1080)
    h,w=frame.shape[:2]
    kind=source["type"]
    points=source.get("points") or []
    empty=np.zeros((h,w),np.float32)
    if not points:return empty
    if kind=="free":
        if len(points)<3:return empty
        xy=np.int32(np.rint(np.clip(points,0,1)*[w-1,h-1]))
        cv2.fillPoly(empty,[xy],1)
        return guided(frame,empty,.38)
    # For a quick selection, segment the connected region under the stroke.
    # A narrow guide can cross several related color islands.
    if kind=="quick":
        small=fit(frame,480)
        a,b=small.shape[:2]
        coords=np.int32(np.clip(points,0,1)*[b-1,a-1])
        flags=4|cv2.FLOODFILL_MASK_ONLY|cv2.FLOODFILL_FIXED_RANGE|(1<<8)
        nested=np.zeros((a+2,b+2),np.uint8)
        lab=cv2.cvtColor(soften(small,1.45),cv2.COLOR_RGB2Lab)
        threshold=int(max(2,min(48,source.get("tolerance",22))))
        cutoff=tuple([threshold+5,max(4,threshold//2),max(4,threshold//2)])
        ids=np.linspace(0,len(coords)-1,min(30,len(coords)),dtype=int)
        for i in ids:
            x,y=map(int,coords[i])
            if not nested[y+1,x+1]:cv2.floodFill(lab,nested,(x,y),0,cutoff,cutoff,flags)
        return guided(frame,nested[1:-1,1:-1])
    u,v=points[-1]
    key=("smart",round(float(u)*w),round(float(v)*h))
    if key not in doc.parts:
        old=[k for k in doc.parts if isinstance(k,tuple) and k[0]=="smart"]
        for k in old[:-11]:doc.parts.pop(k,None)
        doc.parts[key]=np.uint8(point_mask(doc,frame,(u,v))*255+.5)
    return doc.parts[key].astype(np.float32)*(1/255)
