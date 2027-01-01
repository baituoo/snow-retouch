"""Landmark-relative geometry and frequency masks for optional face controls."""
import cv2
import numpy as np

from vision import smoothstep, soften
import shape_model
import blemishes
import complexion

OVAL = [10,338,297,332,284,251,389,356,454,323,361,288,397,365,379,378,400,377,
        152,148,176,149,150,136,172,58,132,93,234,127,162,21,54,103,67,109]
EYES = [[33,246,161,160,159,158,157,173,133,155,154,153,145,144,163,7],
        [362,398,384,385,386,387,388,466,263,249,390,373,374,380,381,382]]
BROWS = [[70,63,105,66,107,55,65,52,53,46],[336,296,334,293,300,276,283,282,295,285]]
LIPS = [61,185,40,39,37,0,267,269,270,409,291,375,321,405,314,17,84,181,91,146]
MOUTH = [78,191,80,81,82,13,312,311,310,415,308,324,318,402,317,14,87,178,88,95]
NOSTRILS = [129,98,97,2,326,327,358,278,294,460,1,240,64,48]

SHAPE = (
    "slim", "temple", "cheek", "jaw", "smallFace", "vshape", "faceWidth", "chin",
    "lift", "hairline", "browY", "browSpace", "browTilt", "enlarge", "eyeHeight",
    "eyeWidth", "eyeSpace", "eyeY", "eyeTilt", "nose", "noseWing", "noseHeight",
    "mouthSize", "mouthWidth", "mouthY", "upperLip", "lowerLip", "smile",
    "shortFace","outline","philtrum","midFace","lowerFace","chinIn","browThick","browArch",
    "browIn","browOut","pupilSize","noseBridge","noseTip","mLip","lipTilt","doubleChin",
    "symmetry","teethAlign","pitch","yaw","roll","foreheadWidth","foreheadHeight","chinPoint",
    "eyeInner","eyeOuter","eyeLower","noseX","mouthX","gum","jawFix",
    "liftContour","liftEyes","liftMid","liftMouth"
)
PAIRED_SHAPE=(
    "slim","temple","cheek","jaw","vshape","faceWidth","foreheadWidth","foreheadHeight","chinPoint",
    "browIn","browOut","browThick","browSpace","browTilt","browArch","browY","enlarge","pupilSize",
    "eyeHeight","eyeWidth","eyeSpace","eyeInner","eyeOuter","eyeLower","eyeTilt","eyeY","gum"
)
EYE_PARTS=("eyeWhite","eyePupil","eyeHighlight")
PAIRED=(*PAIRED_SHAPE,"folds","lidTape","plumpEyes","eyes",*EYE_PARTS,
        "browColor","eyeliner","eyeMakeSat","eyeMakeValue","eyeMakeDepth")
SIDE_KEYS=tuple(k+"Right" for k in PAIRED if k not in EYE_PARTS)
PLUMP_RATIO={"plumpForehead":.8,"plumpMid":1.,"plumpNose":1.,"plumpChin":.8,
             "plumpCheeks":.4,"plumpEyes":.2,"plumpBrows":.2,"plumpMouth":.6}
PLUMP={
    "plumpMid":("midFlat","midBright"),"plumpForehead":("foreheadFlat","foreheadBright"),
    "plumpChin":("chinFlat","chinBright"),"plumpNose":("noseFlat","noseBright"),
    "plumpCheeks":(None,None),"plumpEyes":(None,None),"plumpBrows":(None,None),"plumpMouth":(None,None)
}
DETAILS = (
    *PLUMP,
    "marionette","noseLines","cheekLines","lidTape","lips","lipSat","lipValue","lipDepth",
    "moles", "sweat", "bags", "beard", "noseMarks", "lipLine", "jawDefine", "forehead",
    "frown", "crow", "folds", "smileLines", "flat",
    "fill", "softLight", "whiteSkin", "blush", "skinTemp", "skinTint",
    "teethLight", "teethClean", "iris", "sclera", "glint", "redEye", "lipTemp", "cheekColor",
    "browColor", "eyeliner","eyeMakeSat","eyeMakeValue","eyeMakeDepth",
    "skinGloss","skinTexture","skinDefinition","contourShadow","contourLight"
)


def axes(p):
    ex = p[263] - p[33]
    ex = ex / max(1, np.linalg.norm(ex))
    return ex, np.array([-ex[1], ex[0]], np.float32)


def displacement(face, key, side=None):
    """Inverse map from output pixels to input, expressed in face-frame pixels."""
    p, w = face.points, face.width
    ex, ey = axes(p)
    yy, xx = np.indices((face.h, face.w), dtype=np.float32)
    field = np.zeros((face.h, face.w, 2), np.float32)

    def edit(center, rx, ry, dx=0, dy=0, scale_x=0, scale_y=0):
        # Compactly supported kernels have zero displacement and first derivative at the rim.
        cx, cy = center
        extent = max(rx, ry) * w
        l, r = max(0, int(cx-extent)), min(face.w, int(cx+extent+2))
        t, b = max(0, int(cy-extent)), min(face.h, int(cy+extent+2))
        if r <= l or b <= t:
            return
        u = xx[t:b, l:r] - cx
        v = yy[t:b, l:r] - cy
        x = u * ex[0] + v * ex[1]
        y = u * ey[0] + v * ey[1]
        weight = np.maximum(0, 1 - (x/(rx*w))**2 - (y/(ry*w))**2)**2
        shift_x = (dx*w + x*scale_x) * weight
        shift_y = (dy*w + y*scale_y) * weight
        block = field[t:b, l:r]
        block[:, :, 0] -= ex[0]*shift_x + ey[0]*shift_y
        block[:, :, 1] -= ex[1]*shift_x + ey[1]*shift_y

    if key in shape_model.COEFFICIENTS:
        field=shape_model.response(face,key,side)
    elif key=="symmetry":
        # Correct paired contours relative to the eye line, keeping head rotation.
        origin=.5*(p[33]+p[263])
        for left,right,r in ((234,454,.29),(172,397,.22),(70,300,.17),(61,291,.13),(98,327,.1)):
            a,b=p[left]-origin,p[right]-origin
            dx=float(np.clip(-.32*((a+b)@ex)/w,-.032,.032))
            dy=float(np.clip(.30*((b-a)@ey)/w,-.023,.023))
            edit(p[left],r,r,dx=dx,dy=dy)
            edit(p[right],r,r,dx=dx,dy=-dy)
    elif key=="teethAlign":
        # A conservative vertical correction inside the mouth. No replacement teeth.
        center=(p[13]+p[14])*.5
        edit(center,.168,.05,scale_y=-.17)
        for idx in (80,310):
            edit(p[idx],.054,.053,dy=float(np.clip((p[13]-p[idx])@ey/w,-.009,.009)))
        field*=face.polygon(MOUTH,.004)[:,:,None]
    elif key=="philtrum":
        edit(.5*(p[0]+p[13]),.29,.176,dy=.019)
    elif key=="doubleChin":
        # Concentrate the correction below the jaw. Lifting the chin tip
        # as much as the fold compounds head scaling and short-face edits.
        edit(p[152]+.114*w*ey,.37,.19,dy=-.018,scale_x=-.056)
    elif key=="noseX":
        edit(p[4],.235,.284,dx=.026)
    elif key=="mouthX":
        edit(p[13],.285,.178,dx=.032)
    elif key == "nose":
        # The tip is close to the centre of the observed size change.
        # Use a gentler contraction to keep the philtrum and lips in place.
        edit(p[4], .226, .228, scale_x=.112, scale_y=.058)
    elif key == "noseHeight":
        edit(p[2], .178, .28, dy=.032)
    elif key=="noseBridge":
        edit(p[195],.158,.216,scale_x=.187,dy=-.005)
    elif key=="noseTip":
        edit(p[1],.112,.122,scale_x=.165,dy=-.013)
    elif key=="mLip":
        edit(p[0],.051,.055,dy=.009)
        for j in (37,267):
            edit(p[j],.054,.057,dy=-.009)
    elif key=="lipTilt":
        edit(p[61],.18,.13,dy=.024)
        edit(p[291],.18,.13,dy=-.024)
    elif key in ("mouthSize", "mouthWidth", "mouthY"):
        edit((p[61]+p[291])*.5, .375, .198, scale_x=.205 if key!="mouthY" else 0,
             scale_y=.20 if key=="mouthSize" else 0, dy=-.035 if key=="mouthY" else 0)
    elif key in ("upperLip", "lowerLip"):
        top = key=="upperLip"
        edit(p[0 if top else 17], .19, .076, dy=-.013 if top else .018)
    else:
        for n, sign in enumerate((-1, 1)):
            if side is not None and n!=side:continue
            eye, brow = p[EYES[n]].mean(axis=0), p[BROWS[n]].mean(axis=0)
            if key=="foreheadWidth":
                edit(p[(54,284)[n]],.252,.227,dx=.028*sign)
            elif key=="foreheadHeight":
                edit(p[(67,297)[n]]-.018*w*ey,.28,.216,dy=-.029)
            elif key=="chinPoint":
                edit(p[(149,378)[n]],.154,.147,dx=-.019*sign,dy=-.007)
            elif key=="eyeInner":
                edit(p[(133,362)[n]],.084,.085,dx=-.012*sign,dy=.002)
            elif key=="eyeOuter":
                edit(p[(33,263)[n]],.102,.091,dx=.016*sign,dy=-.003)
            elif key=="eyeLower":
                edit(p[(145,374)[n]],.136,.059,dy=.012)
            elif key=="gum":
                edit(p[(37,267)[n]],.116,.066,dy=.013)
            elif key=="lift":
                edit(p[(205,425)[n]], .32, .42, dx=.01*sign, dy=-.038)
                edit(p[(172,397)[n]], .355, .34, dy=-.03)
            elif key=="browY":
                edit(brow, .24, .145, dy=-.032)
            elif key=="browSpace":
                edit(brow, .25, .135, dx=.032*sign)
            elif key=="browTilt":
                edit(p[(70,300)[n]], .17, .135, dy=-.031)
            elif key=="browThick":
                edit(brow,.205,.081,scale_y=.40)
            elif key=="browArch":
                edit(p[(105,334)[n]],.087,.098,dy=-.023)
            elif key=="browIn":
                edit(p[(107,336)[n]],.080,.089,dx=-.025*sign)
            elif key=="browOut":
                edit(p[(70,300)[n]],.102,.080,dx=.032*sign)
            elif key=="pupilSize":
                center=p[468+5*n] if len(p)>=478 else eye
                edit(center,.078,.062,scale_x=.245,scale_y=.232)
            elif key in ("enlarge","eyeHeight","eyeWidth"):
                edit(eye, .163, .105, scale_x=(.113 if key=="enlarge" else .166) if key!="eyeHeight" else 0,
                     scale_y=(.29 if key=="eyeHeight" else .092) if key!="eyeWidth" else 0)
            elif key=="eyeSpace":
                edit(eye, .223, .155, dx=.03*sign)
            elif key=="eyeY":
                edit(eye, .235, .15, dy=-.023)
            elif key=="eyeTilt":
                edit(p[(33,263)[n]], .14, .12, dy=-.024)
            elif key=="noseWing":
                edit(p[(98,327)[n]], .15, .12, dx=.024*sign)
            elif key=="smile":
                edit(p[(61,291)[n]], .152, .135, dx=.009*sign, dy=-.027)
    dist = np.minimum(np.minimum(xx, face.w-xx-1), np.minimum(yy, face.h-yy-1))
    field *= smoothstep(0, w*.075, dist)[:, :, None]
    return field


def plump_layer(face,key,settings,source=None):
    """Separate local contrast reduction and illumination for each facial region."""
    p=face.points
    w=face.width
    ex,ey=axes(p)
    angle=np.arctan2(ex[1],ex[0])
    centers,rx,ry={
        "plumpForehead":([151],.228,.112),"plumpMid":([50,280],.112,.088),
        "plumpChin":([18],.113,.069),"plumpNose":([98,327],.059,.069),
        "plumpCheeks":([205,425],.119,.104),"plumpEyes":([159,386],.107,.072),
        "plumpBrows":([105,334],.110,.064),"plumpMouth":([61,291],.063,.068)
    }[key]
    cover=sum(face.ellipse(*p[n],rx*w,ry*w,angle) for n in centers)
    if key=="plumpEyes" and settings.get("plumpInner"):
        inner=sum(face.ellipse(*p[n],.048*w,.042*w,angle) for n in (133,362))
        cover=np.maximum(cover,inner*(.01*settings["plumpInner"]))
    g=cv2.cvtColor(face.frame if source is None else source,cv2.COLOR_RGB2GRAY).astype(np.float32)
    detail=np.clip(soften(g,max(1,w*.052))-soften(g,max(.6,w*.005)),-13,27)
    flat,bright=PLUMP[key]
    gain=1.-smoothstep(168,244,g)
    lift=detail*.83*(settings.get(flat,100)*.01)+gain*19*(settings.get(bright,100)*.01)
    return np.clip(cover,0,1)*face.mask*lift


def spectacle_reflection(face):
    """Reduce broad bright lens reflections without erasing iris catchlights."""
    rgb=face.frame
    y=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY).astype(np.float32)
    p,w=face.points,face.width
    ex,_=axes(p)
    angle=np.arctan2(ex[1],ex[0])
    zone=np.zeros_like(y)
    opening=np.zeros_like(y)
    for ids in EYES:
        zone=np.maximum(zone,face.ellipse(*p[ids].mean(axis=0),.168*w,.115*w,angle))
        opening=np.maximum(opening,face.polygon(ids,.005))
    rgb32=rgb.astype(np.float32)
    chroma=rgb32.max(axis=2)-rgb32.min(axis=2)
    baseline=soften(y,max(1.8,w*.048))
    light=smoothstep(163,229,y)*smoothstep(12,60,y-baseline)
    light*=1-smoothstep(17,62,chroma)
    candidates=np.uint8((light>.15)&(zone>.34))
    count,labels,stats,_=cv2.connectedComponentsWithStats(candidates,8)
    keep=np.zeros(count,np.uint8)
    external=np.bincount(labels[opening<.45].ravel(),minlength=count)
    for i in range(1,count):
        area=stats[i,cv2.CC_STAT_AREA]
        if max(5,w*w*.00022)<=area<=w*w*.042 and external[i]>.12*area:
            keep[i]=1
    if not keep.any():return np.zeros_like(rgb32)
    mask=keep[labels]
    weights=soften(mask.astype(np.float32),max(.6,w*.0025))*zone
    # Use the surrounding colors only for clipped regions. Retain detail
    # from the source for highlights that still contain texture.
    reconstruction=cv2.inpaint(rgb,mask,max(1.,w*.008),cv2.INPAINT_TELEA).astype(np.float32)
    gain=(.39+.41*smoothstep(202,252,y))*(1-.55*opening)
    return (reconstruction-rgb32)*(weights*gain)[:,:,None]


def lip_layer(face,key,y):
    # The makeup strength and the three sub-controls all work from zero.
    # Preserve texture and a closed lip seam. Suppress the inside of an
    # open mouth, including teeth. Radii scale with face size.
    w=face.width
    gap=np.linalg.norm(face.points[13]-face.points[14])/max(1,w)
    inside=face.polygon(MOUTH,.005)
    alpha=face.polygon(LIPS,.011)*(1-inside*min(1.,gap*72))
    rgb=face.frame.astype(np.float32)
    if key=="lipDepth":
        # Deepen the shadow either side of the lip seam without a sharp
        # high-pass halo. Normalize the pivot to the original lip luminance.
        pixels=y[alpha>.55]
        pivot=float(np.percentile(pixels,78)) if pixels.size else face.median*.64
        low=soften(y,max(1,w*.010))
        center=(face.points[13]+face.points[14])*.5
        alpha*=.10+.97*face.ellipse(*center,.105*w,.104*w)
        amount=np.clip(.57*(low-pivot)-6,-22,11)
        return (amount*alpha)[:,:,None]*np.float32([1.20,.79,.72])
    if key=="lipValue":
        return np.clip(4.45+.066*rgb,0,15.5)*alpha[:,:,None]
    if key in ("lipSat","_lipDesat"):
        # Limit the change on already strongly coloured lips. Desaturating
        # chiefly restores the two weaker channels, leaving red nearly fixed.
        hi,lo=rgb.max(2),rgb.min(2)
        chroma=np.maximum(hi-lo,1)
        if key=="_lipDesat":
            shift=(hi[:,:,None]-rgb)*np.minimum(.25,14/chroma)[:,:,None]
            shift[:,:,2]*=.56
        else:
            span=np.minimum(.32,18/chroma)
            shift=(rgb-(.57*hi+.43*lo)[:,:,None])*span[:,:,None]
        return shift*alpha[:,:,None]
    if key=="_lipFade":
        return np.minimum(1.35,.6+y[:,:,None]*.006)*np.float32([4.,13.5,17.])*alpha[:,:,None]
    boost=np.full_like(rgb,[4.,-16.,-14.5])
    boost[:,:,0]=np.clip(13-.083*rgb[:,:,0],-2,11)
    return boost*alpha[:,:,None]


EYE_MAKEUP=("eyeliner","eyeMakeSat","eyeMakeValue","eyeMakeDepth")
def eye_makeup(face,key,y):
    # Eye makeup affects the lids and soft orbital shadow. The iris and
    # sclera have their own independent controls in the eye panel.
    rgb=face.frame.astype(np.float32)
    eye=np.zeros_like(y)
    for n,ids in enumerate(EYES):
        corners=face.points[ids]
        span=max(1.,float(np.linalg.norm(corners[8]-corners[0])))
        v=(corners[8]-corners[0])/span
        tilt=np.arctan2(v[1],v[0])
        above=np.float32([v[1],-v[0]])
        if key=="eyeMakeDepth":
            center=corners.mean(0)+(.13 if n else -.13)*v*span+.03*span*above
            ring=face.ellipse(*center,span*.41,span*.295,tilt)
            ring*=1-.58*face.polygon(ids,.008)
        else:
            center=corners.mean(0)+.13*above*span
            ring=face.ellipse(*center,span*.464,span*.33,tilt)
            ring*=1-face.polygon(ids,.005)*.92
        eye=np.maximum(eye,ring)
    if key=="eyeMakeSat":
        mid=(rgb.max(2)+rgb.min(2))*.5
        delta=np.clip((rgb-mid[:,:,None])*.39-1.5,-12,12)
    elif key=="eyeMakeValue":
        delta=np.minimum(22,9.25+rgb*.083)
    elif key=="eyeMakeDepth":
        broad=soften(y,max(1,face.width*.048))
        shadow=np.clip((y-broad)*.42-22,-36,9)
        delta=shadow[:,:,None]*np.float32([1.3,1,.8])
    else:
        delta=np.clip((rgb-y[:,:,None])*.27,-9,9)-14
    return delta*eye[:,:,None]


def detail_layer(face, key, source=None):
    """Compute only the requested mask. Return a signed RGB or luminance delta."""
    f, p, w, skin = face, face.points, face.width, face.mask
    surface = f.frame if source is None else source
    y = cv2.cvtColor(surface, cv2.COLOR_RGB2GRAY).astype(np.float32)
    ex, ey = axes(p)
    angle = np.arctan2(ex[1], ex[0])

    def blob(pt, rx, ry, theta=0):
        return f.ellipse(*pt, w*rx, w*ry, angle+theta)

    def line(ids, width, feather):
        mask = np.zeros_like(y)
        cv2.polylines(mask, [np.rint(p[ids]).astype(np.int32)], False, 1, max(1, round(width*w)))
        return soften(mask, max(.6, w*feather))

    def tint(mask, shift):
        return mask[:, :, None] * np.array(shift, np.float32)

    if key=="_glasses":
        return spectacle_reflection(face)
    if key=="_jawLight":
        # Balance the lower face under the mouth along the eye line.
        chin=.58*p[152]+.42*p[17]
        center=blob(chin,.081,.046)
        shade=np.zeros_like(y)
        for index,sign in ((61,-1),(291,1)):
            point=.64*p[index]+.36*p[13]
            angle_weight=float(np.clip(1+sign*((p[454]+p[234]-p[33]-p[263])@ex)/w*2,.5,1.5))
            shade+=angle_weight*(blob(point-.078*w*ey,.041,.05)+blob(point+.063*w*ey,.063,.043))
        return (10*center-8.6*shade)*skin
    if key in ("_liftEyes","_liftMid","_liftMouth"):
        if key=="_liftEyes":
            masks=[blob(p[ids].mean(axis=0)+.063*w*ey,.104,.05) for ids in EYES]
        elif key=="_liftMid":
            masks=[blob(p[i],.134,.094) for i in (205,425)]
        else:
            masks=[blob(p[i]+ey*.015*w,.084,.071) for i in (61,291)]
        mid=soften(y,max(.63,w*.0032))
        delta=soften(y,max(1.2,w*.032))-mid
        return np.clip(sum(masks),0,1)*skin*np.clip(delta*.69+1.7,-8,18)
    if key in ("beard","_beardBlue"):
        # Share a lower-face region but separate colour cast from short,
        # dark hairs. Protect the lips, nostrils and outside of the jaw.
        lower=f.polygon([132,205,98,2,327,425,361,288,397,365,379,378,400,377,152,148,176,149,150,136,172,58],.022)
        lower*=skin*(1-f.polygon(LIPS,.009,.008))*(1-f.polygon(NOSTRILS,.008,.004))
        if key=="_beardBlue":
            rgb=surface.astype(np.float32)
            red=rgb[:,:,0]-rgb[:,:,2]
            cheeks=skin*(blob(p[205],.12,.075)+blob(p[425],.12,.075))
            ref=np.sum(red*cheeks)/max(1.,float(cheeks.sum()))
            blue=np.clip(ref-soften(red,max(1,w*.016)),0,36)
            cast=lower*blue*(1-smoothstep(f.median*.8,f.median*1.15,y))
            return tint(cast,[.73,.18,-.17])
        residual=soften(y,max(1.,w*.007))-y
        hairs=lower*smoothstep(1,11,residual)*(1-smoothstep(48,78,residual))
        # The stubble control must not silently switch on mole removal.
        return hairs*(1-blemishes.mark_mask(f))*np.clip(residual*1.16,0,32)
    if key=="_underChin":
        # Follow the jaw line, limiting the shade to skin tones beneath the chin.
        shade=blob(p[152]+.042*w*ey,.178,.054)
        chroma=f.frame[:,:,0].astype(np.float32)-f.frame[:,:,2]
        shade*=smoothstep(-6,18,chroma)*smoothstep(15,72,y)
        return -shade*(9+.066*y)

    if key=="moles":
        return blemishes.remove_marks(face)
    if key=="sweat":
        # Ignore hair, features and large patches. Fill just the small local extrema.
        residual = y - soften(y, max(.98, w*.015))
        score = residual
        active = ((score > 12) & (skin > .62)).astype(np.uint8)
        count, ids, stats, _ = cv2.connectedComponentsWithStats(active)
        valid = np.zeros(count, np.uint8)
        for i, (_, _, width, height, size) in enumerate(stats[1:], 1):
            if 1 <= size <= (.032*w)**2 and max(width,height)<.044*w and min(width,height)/max(width,height)>.24:
                valid[i] = 1
        r = max(1, round(w*.003))
        target = cv2.dilate(valid[ids], cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (r*2+1,r*2+1)))
        result = cv2.inpaint(surface, target, max(2, w*.006), cv2.INPAINT_TELEA)
        return (result.astype(np.float32)-surface) * (skin*soften(target.astype(np.float32), max(.63, w*.002)))[:, :, None]

    if key in ("skinGloss","skinTexture","skinDefinition"):
        fine=soften(y,max(.68,w*.004))
        if key=="skinTexture":
            return np.clip(y-fine,-18,18)*skin*1.24
        broad=soften(y,max(2,w*.035))
        if key=="skinDefinition":
            return np.clip(fine-broad,-19,19)*skin*.97
        highlights=smoothstep(face.median-8,face.median+46,y)
        return (np.clip(fine-broad,-11,23)*.68+highlights*16)*(1-smoothstep(224,255,y))*skin
    if key in ("contourShadow","contourLight"):
        if key=="contourLight":
            bridge=blob(p[6]+.013*w*ey,.035,.135)
            forehead=blob(.28*p[151]+.72*p[9],.084,.061)
            chin=blob(.71*p[152]+.29*p[18],.063,.041)
            center=bridge*.73+forehead*.29+chin*.72
            for i in (101,330):
                center+=blob(.84*p[i]+.16*p[6]+.025*w*ey,.108,.069)
            return tint(np.minimum(center,1)*skin*(1-smoothstep(195,252,y)),[16.,20.,21.])
        sides=np.zeros_like(y)
        for cheek,nose in (([127,234,93,132,58,172,136,150,149],[193,122,196,3,51,49,98]),
                           ([356,454,323,361,288,397,365,379,378],[417,351,419,248,281,279,327])):
            sides+=line(cheek,.049,.034)*16+line(nose,.037,.022)*15
        sides+=4*blob(p[2],.079,.05)+4*blob(p[18],.097,.04)
        sides+=4*blob(p[9],.14,.048)
        return tint(np.minimum(sides,18)*skin,[-1.04,-1,-.9])
    if key=="flat":
        return complexion.flatten(y,w)*skin
    if key in ("fill","softLight"):
        base = soften(y, max(2, w*.044))
        if key=="fill":
            gain = float(np.clip(1.19-face.median/320, .4, 1))
            return (18 + 33*(1-smoothstep(68,213,base))) * (1-smoothstep(185,252,y)) * skin * gain
        return (1-smoothstep(face.median-50,face.median+25,base)) * np.clip(16+(face.median-base)*.34,0,37) * skin

    if key in complexion.SHARED:
        return complexion.response(f.frame, y, key) * skin[:, :, None]
    if key=="cheekColor":
        cheeks = sum(blob(p[i]-.023*w*ey, .114,.060, a) for i,a in ((205,.29),(425,-.29)))
        return tint(skin*cheeks, [32,-11,2])


    if key in ("lips","_lipFade","lipSat","_lipDesat","lipValue","lipDepth"):
        return lip_layer(f,key,y)
    if key in EYE_MAKEUP:
        return eye_makeup(f,key,y)
    if key in ("lipTemp","teethLight","teethClean","lipLine"):
        inside = f.polygon(MOUTH, .003)
        if key in ("teethLight","teethClean"):
            redness = f.frame[:, :, 0].astype(np.float32)-f.frame[:, :, 1]
            enamel = inside*smoothstep(75,160,y)*(1-smoothstep(27,65,redness))
            if key=="teethClean":
                # Reduce small surface stains, retaining the natural gaps between teeth.
                rgb=f.frame.astype(np.float32)
                weight=soften(enamel,max(1,w*.012))
                reference=soften(rgb*enamel[:,:,None],max(1,w*.012))/np.maximum(.035,weight[:,:,None])
                correction=np.clip(reference-rgb,-3,22)
                return correction*enamel[:,:,None]*.88
            return enamel*(255-y)*.58
        lip = np.clip(f.polygon(LIPS, .005)-inside, 0, 1)
        if key=="lipTemp":
            return tint(lip, [16,5,-20])
        return lip*np.clip(soften(y, max(1, .008*w))-y, -14,22)*.83

    if key in ("iris","sclera","glint","redEye","browColor"):
        result = np.zeros_like(f.frame, np.float32)
        for n, ids in enumerate(EYES):
            eye = f.polygon(ids,.003)
            center = p[468+n*5] if len(p)>=478 else p[ids].mean(axis=0)
            if key=="browColor":
                brush=f.polygon(BROWS[n],.009)
                dx,dy=ey*(w*.018)
                brush=cv2.warpAffine(brush,np.float32([[1,0,dx],[0,1,dy]]),(f.w,f.h))
                result-=tint(brush*(1-smoothstep(face.median*.50,face.median*.88,y)),[26,22.5,20])
            elif key=="glint":
                light = blob(center-w*(.012*ex+.014*ey),.0056,.0056)
                light += .5*blob(center+w*(.012*ex-.008*ey),.0028,.0033)
                result += (255-f.frame)*np.minimum(1,light*eye)[:, :, None]
            elif key=="redEye":
                rgb = f.frame.astype(np.float32)
                excess = np.maximum(rgb[:,:,0] - .55*(rgb[:,:,1]+rgb[:,:,2]),0)
                red = smoothstep(14,60,excess) * eye * blob(center,.044,.04)
                result[:,:,0] -= red * excess
            elif key=="sclera":
                white = eye*smoothstep(57,148,y)*(1-blob(center,.039,.037))
                result += ((y[:,:,None]-f.frame)*.58+(255-y[:,:,None])*.32)*white[:,:,None]
            elif key=="iris":
                iris = eye*blob(center,.039,.039)
                structure = y - soften(y, max(1,w*.005))
                result += tint(iris*(np.clip(structure,-18,18)*.93+11),[.87,1.,1.08])
        return result

    if key=="jawDefine":
        jaw = line([132,58,172,136,150,149,176,148,152,377,400,378,379,365,397,288,361], .037,.028)
        return -jaw*skin*41
    # Wrinkle and bag tools target different anatomical zones, retain highlights and fine grain.
    if key=="bags":
        mask = sum(blob(p[ids].mean(axis=0)+.085*w*ey,.087,.034) for ids in EYES)
    elif key=="noseMarks":
        mask = f.polygon(NOSTRILS, .011,.006)
    elif key=="forehead":
        mask = blob((p[10]+p[9])*.5,.26,.116)
    elif key=="frown":
        mask = blob(p[9],.064,.089)
    elif key=="crow":
        mask = sum(blob(p[i]+.022*w*ey,.074,.08) for i in (33,263))
    elif key=="folds":
        # The crease locations don't change when a repair slider moves.
        if not hasattr(f,"fold_region"):
            mask = sum(blob((p[i]+p[j])*.5+sign*.033*w*ex,.039,.125,sign*.49)
                       for i,j,sign in ((98,61,1),(327,291,-1)))
            f.fold_region = np.maximum(mask*.22, np.maximum(
                line([98,206,203,212,57], .026,.024), line([327,426,423,432,287], .026,.024))*1.55)
        mask = f.fold_region
    elif key=="smileLines":
        mask = sum(blob(p[i]+.032*w*ey,.081,.077) for i in (61,291))
    elif key=="marionette":
        mask=sum(blob(p[i]+w*(.075*ey+sign*.021*ex),.035,.082,sign*.2)
                 for i,sign in ((61,-1),(291,1)))
    elif key=="noseLines":
        mask=sum(blob(p[i],.041,.061) for i in (193,417))
    elif key=="cheekLines":
        mask=sum(blob(p[i],.097,.083) for i in (205,425))
    elif key=="lidTape":
        gate=sum(blob(p[ids].mean(axis=0)-ey*.052*w,.088,.032) for ids in EYES)
        eyes=np.clip(sum(f.polygon(ids,.003,.004) for ids in EYES),0,1)
        return gate*(1-eyes)*np.clip(soften(y,max(1,w*.009))-y,-22,24)
    else:
        raise KeyError(key)
    base = soften(y, max(1.2,w*(.012 if key=="noseMarks" else .028)))
    residual = base - soften(y, max(.4, w*.0016))
    correction = np.clip(residual,-8,32)*.79 + smoothstep(0,23,residual)*7
    if key=="bags":
        correction += 6
    if key!="noseMarks":
        mask = mask * skin
    return np.minimum(1,mask) * correction
