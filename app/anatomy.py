"""Lazy local body/hand detection and landmark-guided retouching in source space."""
import base64
import cv2
import numpy as np

from vision import MODELS, fit, soften, smoothstep

HAND = ("handEven", "handVeins", "handLight")
FOOT = ("footEven", "footVeins", "footLight")
SKIN = HAND + FOOT + ("neckLines",)
SUPPORT = {
    "heads": ("headSize", "neckSlim", "neckLength", "neckLines", "swanNeck","swanNeckRight","neckSlimRight","crown","crownTop"),
    "shoulders": ("bodySlim", "shoulderWidth", "shoulderWidthRight", "shoulderSlope", "shoulderSlopeRight", "underarm"),
    "arms": ("armSlim",),
    "torsos": ("torsoSlim", "waist", "torsoLength","chestLift","hipShape"),
    "thighs": ("thighSlim", "thighLength"),
    "calves": ("calfSlim", "calfLength"),
    "standing": ("height",),
    "hands": HAND + ("handSlim",),
    "feet": FOOT
}
SHAPE = tuple(k for fields in SUPPORT.values() for k in fields if k not in SKIN)
_models = {}


def _model(which):
    import mediapipe as mp
    if which not in _models:
        v = mp.tasks.vision
        base = mp.tasks.BaseOptions(model_asset_buffer=(MODELS/(which+".task")).read_bytes())
        if which == "pose":
            detector = v.PoseLandmarker.create_from_options(v.PoseLandmarkerOptions(
                base_options=base, num_poses=6, min_pose_detection_confidence=.38,
                min_pose_presence_confidence=.40))
        else:
            detector = v.HandLandmarker.create_from_options(v.HandLandmarkerOptions(
                base_options=base, num_hands=8, min_hand_detection_confidence=.40,
                min_hand_presence_confidence=.46))
        _models[which] = detector
    return _models[which]


def close():
    for detector in _models.values():
        detector.close()
    _models.clear()


def detect(doc, which):
    if which in doc.parts:
        return doc.parts[which]
    import mediapipe as mp
    sample = fit(doc.image, 1380)
    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(sample))
    result = _model(which).detect(image)
    landmarks = result.pose_landmarks if which=="pose" else result.hand_landmarks
    parts = []
    for row in landmarks:
        # Ignore weak joints and inferred positions beyond the frame.
        xyz = np.array([(p.x,p.y,min(p.visibility or 0,p.presence or 0)
                         if which=="pose" else 1) for p in row],np.float32)
        if not np.isfinite(xyz).all():
            continue
        outside = ((xyz[:,:2]<-.02)|(xyz[:,:2]>1.02)).any(axis=1)
        xyz[outside,2] = 0
        if which=="pose" and not present(xyz,11,12):
            continue
        if which=="hand" and not present(xyz,0,5,9,17):
            continue
        parts.append(xyz)
    doc.parts[which] = parts
    return parts


def present(pts,*indices):
    return all(pts[i,2]>.41 for i in indices)


def distance(a,b):
    return float(np.linalg.norm(a-b))


def body_units(doc):
    """Only return joints for supported segments, including partial-length portraits."""
    size = np.array(doc.image.shape[1::-1],np.float32)
    for raw in detect(doc,"pose"):
        p = raw[:,:2]*size
        width = distance(p[11],p[12])
        if width < max(9,max(size)*.026):
            continue
        pairs = lambda a,b: [(p[i],p[j]) for i,j in ((a,b),(a+1,b+1)) if
                              present(raw,i,j) and distance(p[i],p[j])>width*.17]
        feet = [(p[i],p[i+2],p[i+4]) for i in (27,28) if present(raw,i,i+2,i+4)
                and distance(p[i+2],p[i+4])>width*.08]
        shoulder = .5*(p[11]+p[12])
        head = .5*(p[7]+p[8]) if present(raw,7,8) else (p[0] if present(raw,0) else None)
        if head is not None and distance(head,shoulder)<width*.16:
            head = None
        hip = .5*(p[23]+p[24]) if present(raw,23,24) else None
        if hip is not None and distance(hip,shoulder)<width*.42:
            hip = None
        if hip is not None and head is not None and present(raw,25,26):
            # A hand close to the camera can look like a torso with the knees
            # doubled back past the head. Discard only this inconsistent skeleton.
            knees=(p[25]+p[26])*.5
            if np.dot(head-shoulder,hip-shoulder)<0 and np.dot(knees-hip,hip-shoulder)<0 and (
                    distance(knees,hip)>1.1*distance(hip,shoulder) and not (present(raw,13) or present(raw,14))):
                continue
        arms,thighs,calves = pairs(11,13)+pairs(13,15),pairs(23,25),pairs(25,27)
        standing = hip is not None and len(thighs)==2 and len(calves)==2 and all(
            b[1]-a[1] > distance(a,b)*.55 for a,b in thighs+calves)
        yield dict(points=p, width=width, shoulder=shoulder, head=head, hip=hip,
                   arms=arms, thighs=thighs, calves=calves, feet=feet, standing=standing)


def inspect(doc, kind):
    if kind not in ("pose","hands","feet"):
        raise ValueError("未知识别区域")
    support={key:0 for key in SUPPORT}
    if kind=="hands":
        support["hands"]=len(detect(doc,"hand"))
    else:
        for u in body_units(doc):
            support["shoulders"]+=1
            support["heads"]+=int(u["head"] is not None)
            support["torsos"]+=int(u["hip"] is not None)
            support["standing"]+=int(u["standing"])
            for group in ("feet","arms","thighs","calves"):
                support[group]+=len(u[group])
    if kind=="feet" and support["feet"] and region(doc,"feet").max()<.05:
        support["feet"]=0
    keys=[k for name,value in support.items() if value for k in SUPPORT[name]]
    if support["thighs"] or support["calves"]:keys.append("legLength")
    return {"counts":support,"keys":keys}


def region(doc, kind):
    if kind in doc.parts:
        return doc.parts[kind]
    base = fit(doc.image,1280)
    h,w = base.shape[:2]
    mask = np.zeros((h,w),np.uint8)
    scale = np.array((w,h),np.float32)/np.array(doc.image.shape[1::-1],np.float32)
    def line(a,b,r):
        cv2.line(mask,tuple(np.rint(a).astype(int)),tuple(np.rint(b).astype(int)),
                 255,max(1,round(2*r)),cv2.LINE_AA)
    if kind=="hands":
        for hand in detect(doc,"hand"):
            pts=hand[:,:2]*[w,h]
            palm=distance(pts[5],pts[17])
            if palm < 4: continue
            vertices=pts[[0,1,2,5,9,13,17]]
            cv2.fillConvexPoly(mask,cv2.convexHull(np.int32(vertices)),255,cv2.LINE_AA)
            for i in (1,5,9,13,17):
                line(pts[0],pts[i],palm*.14)
                for j in range(i,i+3):
                    line(pts[j],pts[j+1],palm*(.126-(j-i)*.014))
    else:
        for u in body_units(doc):
            if kind=="feet":
                for a,b,c in u["feet"]:
                    radius=max(distance(b*scale,c*scale)*.22,u["width"]*scale[0]*.06)
                    line(a*scale,b*scale,radius)
                    line(b*scale,c*scale,radius)
            elif kind=="neck" and u["head"] is not None:
                s,d = u["shoulder"],u["head"]-u["shoulder"]
                line((s-.03*d)*scale,(s+.45*d)*scale,u["width"]*scale[0]*.19)
            elif kind=="figure":
                for a,b in [(u["points"][11],u["points"][12]),*u["thighs"],*u["calves"],*u["arms"]]:
                    line(a*scale,b*scale,u["width"]*scale[0]*.19)
                if u["head"] is not None:
                    line(u["shoulder"]*scale,u["head"]*scale,u["width"]*scale[0]*.29)
                if u["hip"] is not None:
                    line(u["shoulder"]*scale,u["hip"]*scale,u["width"]*scale[0]*.47)
            elif kind not in ("neck","figure"):
                raise ValueError("未知身体区域")
    cover=soften(mask.astype(np.float32)/255,max(1,min(w,h)*.0033))
    skin=cv2.resize(doc.masks[:,:,0 if kind=="figure" else 1],(w,h))
    # Standalone hands may be missed by a portrait-only segmenter.
    if kind!="hands" or np.sum(cover*skin)>.29*np.sum(cover):
        cover *= smoothstep(.035,.65,skin)
    doc.parts[kind] = cover
    return cover

def retouch(doc, rgb, y, delta, p, protect):
    h,w=y.shape
    for kind,fields in (("hands",HAND),("feet",FOOT),("neck",("neckLines",))):
        if not any(p.get(k) for k in fields): continue
        cover = cv2.resize(region(doc,kind),(w,h))
        if protect is not None:
            cover *= 1-cv2.resize(protect,(w,h))/np.float32(255)
        if cover.max()<.005: continue
        scale=max(1.5,min(h,w)*.004)
        middle = soften(y,scale)
        if kind=="neck":
            # Look for transverse folds. Keep fine texture on unmarked skin
            # and avoid lifting the strong transition at the jaw itself.
            along=cv2.GaussianBlur(y,(0,0),max(.8,scale*.68),sigmaY=max(.52,scale*.17))
            ridge=middle-along
            weight=.23+.76*smoothstep(1.35,6.6,ridge)*(1-smoothstep(18.,39.,ridge))
            dark=np.clip(middle-y,-2,22)
            delta += (dark*weight*cover*.009*p["neckLines"])[:,:,None]
            continue
        tone = soften(y,scale*2.8)
        flat,veins,light=(p.get(k,0)*.01 for k in fields)
        # Mid-frequency luminance for evenness. Select darker cyan lines for veins.
        band=np.clip(tone-soften(y,max(.65,scale*.22)),-16,18)
        delta += (cover*(band*flat*.78+y*(1-y/255)*light*.51))[:,:,None]
        if veins:
            diff=soften(rgb,scale*1.6)-rgb
            cool=diff[:,:,0]-.5*(diff[:,:,1]+diff[:,:,2])
            amount=smoothstep(.3,10,cool+.48*(middle-y))*cover
            delta += np.clip(diff,-8,17)*amount[:,:,None]*np.float32(veins*.94)


class Field:
    """Bounded inverse displacement map. The same sampled field drives previews and exports."""
    def __init__(self, doc):
        h,w=doc.image.shape[:2]
        gh,gw=max(3,round(360*h/max(w,h))),max(3,round(360*w/max(w,h)))
        self.size=np.array([w,h],np.float32)
        self.xy=np.stack(np.meshgrid((np.arange(gw,dtype=np.float32)+.5)*w/gw,
                                     (np.arange(gh,dtype=np.float32)+.5)*h/gh),axis=-1)
        self.d=np.zeros_like(self.xy)

    def area(self,center,radius):
        avg=self.d.shape[1::-1]/self.size
        l,t=np.maximum(0,np.floor((center-radius)*avg).astype(int)-1)
        r,b=np.minimum(self.d.shape[1::-1],np.ceil((center+radius)*avg).astype(int)+1)
        return np.s_[t:max(t,b),l:max(l,r)]

    def pull(self,center,radius,shift=None,shrink=0):
        if radius<1: return
        area=self.area(center,radius)
        local=self.xy[area]-center
        rr=(local[:,:,0]**2+local[:,:,1]**2)/(radius*radius)
        fall=np.clip(1-rr,0,1)**2
        source=local*shrink if shift is None else np.asarray(shift,np.float32)
        self.d[area]+=source*fall[:,:,None]

    def segment(self,a,b,radius,amount):
        """Move towards the visible segment axis using a compact, continuously tapered field."""
        if not amount or radius<=1: return
        span=b-a
        length=distance(a,b)
        if length<3: return
        area=self.area((a+b)*.5,radius+.51*length)
        q=self.xy[area]-a
        axis=span/length
        cross=np.array([-axis[1],axis[0]],np.float32)
        t=q[:,:,0]*axis[0]+q[:,:,1]*axis[1]
        x=q[:,:,0]*cross[0]+q[:,:,1]*cross[1]
        outside=np.maximum(0,np.maximum(t-length,-t))
        weight=np.clip(1-(outside**2+x**2)/(radius*radius),0,1)**2
        self.d[area]+=cross*(x*weight*amount)[:,:,None]


    def oval(self,center,radii,shift,axis):
        """Local pull in a rotated ellipse, specified in forward image coordinates."""
        if min(radii)<1:return
        area=self.area(center,max(radii))
        x,y=np.moveaxis(self.xy[area]-center,-1,0)
        a=(axis[0]*x+axis[1]*y)/radii[0]
        b=(axis[0]*y-axis[1]*x)/radii[1]
        self.d[area]-=np.asarray(shift,np.float32)*(np.clip(1-a*a-b*b,0,1)**2)[...,None]


def _head_frame(face,u):
    """Anchor head scaling near the eyes, independent of the shoulder tilt."""
    h,s,r=u["head"],u["shoulder"],u["width"]
    up=(h-s)/max(1,distance(s,h))
    span=.47*r
    eyes=h+up*(.13*span)
    if face is not None and hasattr(face,"points"):
        x,y,x1,y1=face.box
        pts=face.points[[33,263,234,454,152]]*np.float32([(x1-x)/face.w,(y1-y)/face.h])+np.float32([x,y])
        mid=(pts[2]+pts[3])*.5
        fw=distance(pts[2],pts[3])
        if .19*r<fw<.89*r and distance(mid,h)<.35*r:
            eyes=.5*(pts[0]+pts[1])
            span=.75*fw+.25*span
            up=(eyes-pts[4])/max(1,distance(eyes,pts[4]))
            h=.5*(mid+h)
    return eyes,h,span,up


def _head(field,u,p,face):
    eyes,center,w,up=_head_frame(face,u)
    side=np.float32([-up[1],up[0]])
    size=p.get("headSize",0)*.01
    length=p.get("neckLength",0)*.01
    if size or length:
        area=field.area(center,1.94*w)
        xy=field.xy[area]
        x,y=np.moveaxis((xy-center)/w,-1,0)
        if size:
            dist=np.hypot(x/1.34,(y+.04)/1.29)
            fade=1-smoothstep(.57,1,dist)
            # Avoid dragging a clipped hairline or frame edge into the image.
            edge=np.minimum(xy,field.size-xy).min(axis=2)
            fade*=np.minimum(1,edge/(w*.53))
            field.d[area]+=(xy-eyes)*(.087*size*fade)[...,None]
        if length:
            dist=np.hypot((x-.38*up[0])/1.24,(y-.38*up[1])/1.36)
            shift=(up+np.float32([0,-1]))*(.047*w*length)
            field.d[area]-=shift*(1-smoothstep(.68,1,dist))[...,None]
    crown=p.get("crown",0)*.01
    top=p.get("crownTop",0)*.01
    if crown or top:
        # The hairline and the top of the head are separate controls.
        for sign in (-1,1):
            direction=sign*side
            if crown:
                c=center+(.62*direction+.68*up)*w
                field.oval(c,(.48*w,.66*w),(.015*direction+.009*up)*w*crown,side)
            if top:
                c=center+(.35*direction+1.03*up)*w
                field.oval(c,(.57*w,.485*w),(.01*direction+.014*up)*w*top,side)


BODY_PAIRS=("neckSlim","swanNeck","shoulderSlope","shoulderWidth")


def _shoulders(field,u,p):
    pts,s,r,head=u["points"],u["shoulder"],u["width"],u["head"]
    a,b=sorted(pts[[11,12]],key=lambda pt:pt[0])
    across=(b-a)/r
    down=np.float32([-across[1],across[0]])
    upright=np.float32([0,1])
    # Use screen left/right just like the paired facial controls.
    ai=p.get("bodySlim",0)*.01
    flow=p.get("bodyFlow",100)*.01
    for sign,joint in ((-1,a),(1,b)):
        outward=across*sign
        def amount(k):
            key=k+"Right" if sign>0 and k+"Right" in p else k
            return p.get(key,0)*.01
        tilt=float(np.clip(sign*across[1],-.27,.27))
        if head is not None:
            neck=amount("neckSlim")
            if neck:
                axis=(s-head)/max(1,distance(s,head))
                horizontal=np.float32([axis[1],.55*axis[0]])
                horizontal/=max(.01,np.linalg.norm(horizontal))
                c=.62*s+.38*head+np.float32([.19*sign,-.11*tilt])*r
                field.oval(c,(.129*r,.207*r),-horizontal*((.048+.04*tilt)*r*sign*neck),horizontal)
            swan=amount("swanNeck")
            # At intermediate settings the visible shoulder change is smaller
            # than a linear fraction of the end stop. AI shaping is independent.
            lift=swan*(.16+.84*abs(swan))+ai*(.16+.075*flow)
            if lift:
                c=s-.15*(s-head)+outward*(.27*r)-down*(r*(.075-.14*tilt))
                shift=(down*.05-outward*(.02+.024*tilt))*r*lift
                field.oval(c,(.205*r,.184*r),shift,across)
        slope=amount("shoulderSlope")
        if slope:
            c=joint+.03*r*outward-.104*r*upright
            strength=slope*abs(slope)
            shift=(outward*.035-upright*(.038-.07*tilt))*r*strength
            scale=(1-1.1*tilt)*r
            field.oval(c,(.31*scale,.376*scale),shift,across)
        width=amount("shoulderWidth")
        if width:
            scale=(1+tilt)*r
            c=joint+outward*(.074-.24*tilt)*r+upright*(.047+.33*tilt)*r
            field.oval(c,(scale*.403,scale*.465),outward*(r*(.033+.039*tilt)*width*abs(width)),across)
        if ai:
            c=joint+(.115*outward+.126*down)*r
            field.oval(c,(.25*r,.38*r),-outward*(.012*r*ai),across)


def _body(field,u,p,face=None):
    pts,s,r,head,hip=u["points"],u["shoulder"],u["width"],u["head"],u["hip"]
    v=lambda key:p.get(key,0)*.01
    if head is not None and any(p.get(k) for k in ("headSize","neckLength","crown","crownTop")):
        _head(field,u,p,face)
    _shoulders(field,u,p)
    if v("underarm"):
        down=(hip-s)/max(1,distance(hip,s)) if hip is not None else np.array([0,1],np.float32)
        for a in pts[[11,12]]:
            center=.89*a+.11*s+down*(r*.32)
            field.pull(center,r*.225,shift=(a-s)*(.055*v("underarm")))
    if v("symmetry") and p.get("symmetryBody",40):
        factor=v("symmetry")*p.get("symmetryBody",40)*.01
        for a in pts[[11,12]]:
            # Correct vertical shoulder imbalance within a local support.
            offset=float(np.clip(a[1]-s[1],-r*.08,r*.08))
            field.pull(a,r*.53,shift=np.float32([0,offset*factor*.86]))
    if hip is not None:
        flow=p.get("bodyFlow",100)*.01
        field.segment(s,hip,r*(.67+.22*flow),.136*v("bodySlim"))
        field.segment(s,hip,r*.72,.165*v("torsoSlim"))
        waist=.68*hip+.32*s
        field.segment(waist-(hip-s)*.045,waist+(hip-s)*.045,r*.63,.238*v("waist"))
        if v("chestLift"):
            field.pull(s*.73+hip*.27,r*.53,shift=(hip-s)*(.026*v("chestLift")))
        if v("hipShape"):
            field.segment(.91*hip+.09*s,hip+(hip-s)*.04,r*.68,-.11*v("hipShape"))
        if v("torsoLength"):
            delta=(hip-s)*(.033*v("torsoLength"))
            field.pull(s,r*.91,shift=delta)
            field.pull(hip,r*.88,shift=-delta)
    for group,radius,ratio in (("arms",.255,v("armSlim")),("thighs",.31,v("thighSlim")),("calves",.247,v("calfSlim"))):
        for a,b in u[group]:
            field.segment(.93*a+.07*b,.93*b+.07*a,r*radius,.209*ratio)
    for name,group,child,start in (("thighLength","thighs","legUpper",80),("calfLength","calves","legLower",100)):
        # Preserve signed offsets from projects authored with independent sliders.
        length=np.clip(v(name)+v("legLength")*p.get(child,start)*.01,-1,1)
        if not length:continue
        for a,b in u[group]:
            field.pull(b,r*.62,shift=(a-b)*(.042*length))
    if u["standing"] and v("height"):
        feet=.5*(pts[27]+pts[28])
        center=.5*(s+feet)
        d=(feet-s)*(.025*v("height"))
        field.pull(.88*s+.12*center,max(r*1.24,distance(s,center)),shift=d)
        field.pull(.88*feet+.12*center,max(r*1.24,distance(feet,center)),shift=-d)


def person_values(doc,p,keys):
    """Same precedence as facial controls, with a global fallback for headless poses."""
    groups=p.get("faceGroups") or {}
    profiles=p.get("profiles") or {}
    overrides=p.get("faces") or {}
    values={k:p[k] for k in keys if k in p}
    persons=[]
    for index in range(len(getattr(doc,"faces",[]))):
        key=str(index)
        row=profiles.get(groups.get(key),{})
        custom=overrides.get(key,{})
        effective=values.copy()
        for source in (row,custom):
            for left in BODY_PAIRS:
                if left in source and left+"Right" not in source:
                    effective.pop(left+"Right",None)
            effective.update({k:source[k] for k in keys if k in source})
        persons.append(effective)
    return persons or [values]


def face_anchors(doc):
    if not getattr(doc,"faces",None):return []
    h,w=doc.image.shape[:2]
    return [np.array([.5*(l+r)*w,.5*(t+b)*h],np.float32)
            for l,t,r,b in (face.rect for face in doc.faces)]


def body_owner(anchors,u):
    point=u["head"]
    if point is None:point=u["shoulder"]-np.array([0,.58*u["width"]],np.float32)
    return min(range(len(anchors)),key=lambda i:distance(anchors[i],point))


def ownership(doc):
    """Assign body and hair to the closest detected person at low resolution.
    Use pose limbs when available and always keep a seed at every face.
    The existing semantic masks still define which pixels can be retouched.
    """
    if getattr(doc,"person_map",None) is not None:return doc.person_map
    anchors=face_anchors(doc)
    h,w=doc.image.shape[:2]
    scale=420/max(w,h)
    shape=(max(1,round(h*scale)),max(1,round(w*scale)))
    seeds=np.zeros(shape,np.uint16)
    pt=lambda point:tuple(np.rint(point*scale).astype(int))
    units=list(body_units(doc))
    seen=set()
    for u in units:
        i=body_owner(anchors,u)
        seen.add(i)
        cv2.line(seeds,pt(anchors[i]),pt(u["shoulder"]),i+1,2)
        if u["hip"] is not None:cv2.line(seeds,pt(u["shoulder"]),pt(u["hip"]),i+1,2)
        for first,second in u["arms"]+u["thighs"]+u["calves"]:
            cv2.line(seeds,pt(first),pt(second),i+1,1)
    for i,a in enumerate(anchors):
        if i not in seen:
            cv2.line(seeds,pt(a),(pt(a)[0],shape[0]-1),i+1,1)
    for i,a in enumerate(anchors):
        cv2.circle(seeds,pt(a),2,i+1,-1)
    _,labels=cv2.distanceTransformWithLabels((seeds==0).astype(np.uint8),cv2.DIST_L2,5,
                                             labelType=cv2.DIST_LABEL_PIXEL)
    ids=np.zeros(int(labels.max())+1,np.int32)
    ids[labels[seeds!=0]]=seeds[seeds!=0]-1
    doc.person_map=ids[labels]
    return doc.person_map


def field(doc,p):
    primary=(*SHAPE,"legLength")
    keys=(*primary,"legUpper","legLower","bodyFlow","symmetry","symmetryBody")
    rows=person_values(doc,p,keys)
    paired=any(row.get("symmetry") and row.get("symmetryBody",40) for row in rows)
    if not paired and not any(row.get(k) for row in rows for k in primary):
        return None
    key=(p.get("shapeGuard"),tuple(tuple(row.get(k) for k in keys) for row in rows))
    if key==doc.warp_key:
        return doc.warp
    f=Field(doc)
    owners=face_anchors(doc) if len(rows)>1 else []
    if paired or any(row.get(k) for row in rows for k in primary if k!="handSlim"):
        for u in body_units(doc):
            owner=body_owner(owners,u) if owners else 0
            face=doc.faces[owner] if getattr(doc,"faces",None) else None
            _body(f,u,rows[owner],face)
    if any(row.get("handSlim") for row in rows):
        areas=ownership(doc) if owners else None
        for hand in detect(doc,"hand"):
            index=0
            if areas is not None:
                x,y=np.rint(np.clip(hand[0,:2],0,1)*(np.array(areas.shape[::-1])-1)).astype(int)
                index=areas[y,x]
            amount=rows[index].get("handSlim",0)
            if not amount:continue
            a=hand[:,:2]*f.size
            r=distance(a[5],a[17])
            f.segment(a[0],a[9],r*1.16,.142*amount*.01)
            for i in (1,5,9,13,17):
                f.segment(a[i],a[i+3],r*.227,.175*amount*.01)
    if p.get("shapeGuard"):
        h,w=f.d.shape[:2]
        mask=cv2.resize(doc.masks[:,:,0],(w,h))
        mask=cv2.dilate(mask,np.ones((7,7),np.uint8))
        f.d*=smoothstep(.014,.79,soften(mask,5.85))[:,:,None]
    # Smoothly cap very large displacements from overlapping people or several adjustments.
    cap=max(f.size)*.045
    normalized=(np.tanh(f.d/cap)*cap)/f.size
    doc.warp=normalized if np.any(abs(normalized)>.000005) else None
    doc.warp_key=key
    return doc.warp


def pointer_map(grid):
    if grid is None: return None
    h,w=grid.shape[:2]
    size=max(3,round(w*.52)),max(3,round(h*.52))
    reduced=cv2.resize(grid,size,interpolation=cv2.INTER_AREA)
    encoded=np.clip(np.rint(reduced*65536),-32767,32767).astype("<i2")
    return {"w":size[0],"h":size[1],"offset":base64.b64encode(encoded.tobytes()).decode("ascii")}


def deform(image,grid):
    if grid is None or image is None: return image
    h,w=image.shape[:2]
    result=np.empty_like(image)
    gx=(np.arange(w,dtype=np.float32)+.5)*grid.shape[1]/w-.5
    for top in range(0,h,192):
        bottom=min(top+192,h)
        yy=np.arange(top,bottom,dtype=np.float32)
        gy=(yy+.5)*grid.shape[0]/h-.5
        dx,dy=np.meshgrid(gx,gy)
        source=cv2.remap(grid,dx,dy,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
        source*=np.array([w,h],np.float32)
        source[:,:,0]+=np.arange(w,dtype=np.float32)
        source[:,:,1]+=yy[:,None]
        result[top:bottom]=cv2.remap(image,source,None,cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT_101)
    return result
