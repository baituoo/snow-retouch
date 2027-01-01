"""Face retouch in linear increments over the original skin texture.

The spot detector finds candidates. Local contrast, pigmentation, chroma
and connectedness distinguish isolated dark marks, freckles and inflamed
patches. This is a local rendering model, not a diagnostic classifier.
"""
import cv2
import numpy as np
from vision import smoothstep,soften


def disk(r):
    size=2*max(1,int(round(r)))+1
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(size,size))


def mark_mask(face):
    """Keep compact, high-contrast dark points separate from acne and hair."""
    if hasattr(face,"marks"):
        return face.marks
    rgb=face.frame.astype(np.float32)
    y=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
    w=face.width
    if w<64:
        face.marks=np.zeros_like(y)
        return face.marks
    base=soften(y,max(.52,w*.002))
    gain=float(np.clip(np.sqrt(max(1,face.median)/113),.72,1.27))
    narrow=(soften(y,max(1.3,w*.007))-base)/gain
    wide=(soften(y,max(2.1,w*.018))-base)/gain
    chroma=rgb[:,:,0]-.65*rgb[:,:,1]-.35*rgb[:,:,2]
    chroma=(chroma-soften(chroma,max(2.1,w*.027)))/gain
    candidates=((narrow>9)&(face.mask>.57)).astype(np.uint8)
    n,ids,stats,_=cv2.connectedComponentsWithStats(candidates)
    weights=np.zeros(n,np.float32)
    for j,(x,y0,dx,dy,count) in enumerate(stats[1:],1):
        if count<max(3,(w*.0035)**2) or max(dx,dy)>max(6,w*.029):continue
        if min(dx,dy)<.44*max(dx,dy) or count<.44*dx*dy:continue
        block=np.s_[y0:y0+dy,x:x+dx]
        patch=ids[block]==j
        if np.mean(face.mask[block][patch])<.72:continue
        v,u=np.unravel_index((narrow[block]*patch).argmax(),(dy,dx))
        pos=(y0+v,x+u)
        # Suppress diffuse, red areas even if their centre is dark.
        peak=narrow[pos]-.68*max(0,chroma[pos]-.46*wide[pos])
        a=float(np.clip((peak-12)/16.,0,1))
        weights[j]=a*a*(3.-2.*a)
    raw=cv2.dilate(weights[ids],disk(.0068*w))
    face.marks=soften(raw,max(.63,.0024*w))*smoothstep(.18,.73,face.mask)
    return face.marks


def remove_marks(face):
    marks=mark_mask(face)
    if not np.any(marks>.01):return np.zeros_like(face.frame,np.float32)
    hole=(marks>.016).astype(np.uint8)
    filled=cv2.inpaint(face.frame,hole,max(2,round(face.width*.01)),cv2.INPAINT_NS)
    return (filled.astype(np.float32)-face.frame)*(marks*1.108)[:,:,None]


# Coarse samples of the observed 8-bit acne confidence response. The local
# detector has its own calibration, so this is supporting evidence only.
_ACNE_RESPONSE = np.interp(np.arange(256),
    [0,32,64,96,128,160,176,192,208,224,240,255],
    [0,8,16,27,40,60,73,92,119,158,206,255]).astype(np.float32) / 255


def nearby_texture(face, y, excluded, yy, xx, gain):
    """Borrow only fine luminance variation from adjacent unmarked skin."""
    distance=max(3,round(face.width*.021))
    tone=soften(y,distance*.48)
    fine=y-soften(y,max(.6,face.width*.0028))
    penalty=soften(excluded,max(.7,face.width*.0032))
    best=np.full(yy.shape,.7,np.float32)
    grain=np.zeros_like(best)
    here=tone[yy,xx]
    # Work on the sparse core coordinates, not eight full copies of the face.
    for i,j in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(-1,-1),(-1,1),(1,-1)):
        x=np.clip(xx+i*distance,0,y.shape[1]-1)
        v=np.clip(yy+j*distance,0,y.shape[0]-1)
        cost=penalty[v,x]+.015*abs(tone[v,x]-here)
        use=cost<best
        best[use]=cost[use]
        grain[use]=fine[v[use],x[use]]
    return np.clip(grain,-4*gain,4*gain)


def refine_cores(face, rgb, y, base, marks, score, gain):
    """Remove residual pinpoints in the reconstructed surface, in place.

    The detector sometimes misses the centre of a small blemish. Require
    evidence from the actual correction, then use the confidence curve to
    include pale centres. Protect moles, hair and facial features.
    """
    w=face.width
    if w<64:
        return np.zeros_like(y)
    response=base[...,1]/gain
    prob=cv2.LUT(cv2.convertScaleAbs(np.clip(score,0,1),alpha=255),_ACNE_RESPONSE)
    seed=smoothstep(2.8,12,response)*(.8+.2*prob)
    seed=np.maximum(seed,.95*prob*smoothstep(2,10,response))
    seed=cv2.dilate(seed,cv2.getStructuringElement(cv2.MORPH_RECT,(3,3)))
    core=np.minimum(1.,1.3*soften(seed,max(.55,w*.0024)))
    core*=smoothstep(0,4.4,soften(np.maximum(response,0),max(.6,w*.0028)))
    core*=smoothstep(.54,.91,face.mask)*(1-smoothstep(.03,.30,marks))
    core[core<.015]=0
    yy,xx=np.nonzero(core)
    if not len(yy):
        return core
    excluded=np.maximum(np.maximum(1-face.mask,marks),np.maximum(core,smoothstep(2,10,response)))
    grain=nearby_texture(face,y,excluded,yy,xx,gain)
    repaired=rgb+base
    centre=repaired[yy,xx]
    # Limit the change at a real shadow or highlight. Use local colour
    # for the mid band and leave a little of the repaired surface detail.
    low=soften(repaired,max(1.,w*.0082))[yy,xx]
    high=centre-soften(repaired,max(.6,w*.00285))[yy,xx]
    shift=np.clip(low-centre,-11*gain,15*gain)+.24*np.clip(high,-2.2*gain,2.2*gain)
    base[yy,xx]+=(.94*shift+.83*grain[:,None])*core[yy,xx,None]
    return core


def separate_repairs(face, y, prediction, base, pigment, core, marks, gain):
    """Keep a diffuse correction off the centre of a repaired spot.

    The local model often assigns a low score to the faint rim around a
    strong detection. Require both nearby evidence and a plausible skin
    tone before extending the repair. Avoid brightening deep creases.
    """
    acne = base * (1 - pigment)[..., None]
    freckle = base * pigment[..., None]
    if face.width < 64:
        return acne, freckle

    def band(value, fraction):
        return soften(value, max(.55, face.width * fraction))

    signal = band(prediction, .0037) / gain
    nearby = band(np.maximum(base[..., 1], 0), .006) / gain
    shadow = (band(y, .011) - band(y, .0026)) / gain
    # A low-confidence correction on clean skin can give the whole face
    # a colour cast. Preserve real detections, including the filled core.
    quiet = (1 - smoothstep(.1, 1.45, nearby)) * (1 - smoothstep(-.3, 1.8, signal))
    quiet *= 1 - smoothstep(.25, .9, core)
    acne *= (1 - .85 * quiet)[..., None]

    valid = face.mask * (1 - marks)
    evidence = signal + .22 * nearby + .12 * np.clip(shadow, -4, 5)
    rim = smoothstep(.22, 1.72, evidence) * (1 - smoothstep(4, 10, nearby))
    rim *= (1 - smoothstep(0, 1, core)) * (1 - smoothstep(15, 28, abs(band(y, .023) - y) / gain))
    amount = .41 * nearby + .5 * np.clip(signal + .25, 0, 3.6)
    amount += .51 * np.clip(shadow, -1.5, 10) * smoothstep(-.4, 2.3, signal)
    edge = 1 - smoothstep(.08, .85, core)
    scale = valid * (1 - .6 * pigment) * gain * edge
    lift = np.clip(amount, 0, 6) * rim * scale
    # Balance the green-heavy correction using the neighbourhood rather
    # than applying a second high-contrast peak at the centre.
    colour = np.minimum(nearby * .16, 1.45) * smoothstep(.2, 1.7, signal) * scale
    acne[..., 0] += lift + .88 * colour
    acne[..., 1] += 1.14 * lift + .04 * colour
    acne[..., 2] += .75 * lift - .08 * colour

    # Reduce scattered weak pigment detections without tying this
    # branch to the acne slider.
    strength = band(np.maximum(freckle[..., 1], 0), .00285) / gain
    compact = smoothstep(1, 3, strength)
    warm = .20 * np.clip(freckle[..., 1], 0, 6 * gain) * compact
    diffuse = (1 - compact) * (1 - smoothstep(0, 4, shadow))
    freckle *= (1 + edge * (-.50 + .61 * compact) - .36 * diffuse)[..., None]
    # At a filled centre the two sliders share the same red correction.
    # Transfer its pigment component instead of brightening it twice.
    shared = np.minimum(warm, np.maximum(acne[..., 0], 0)) * (1 - edge)
    freckle[..., 0] += warm * edge + shared
    acne[..., 0] -= shared
    return acne, freckle


def retouch(face,score,neural):
    """Compute separate acne, pigmentation, and texture responses once."""
    w=face.width
    rgb=face.frame.astype(np.float32)
    skin=face.mask
    y=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
    gain=float(np.clip(np.sqrt(max(1,face.median)/113),.72,1.27))
    # Remove the small DC offset that the blend network can produce on
    # already clean, even skin. Retain genuine local chromatic differences.
    clean=(skin[::3,::3]>.79)&(score[::3,::3]<.035)
    prediction = neural[...,1]
    if np.sum(clean)>40:
        bias=np.median(neural[::3,::3][clean],axis=0)
        if bias[1] > 0:
            prediction = prediction - bias[1]
        neural=neural-np.clip(bias,-1.7,1.7)
    def blur(value,r):return soften(value,max(.55,w*r))
    red=rgb[:,:,0]-.65*rgb[:,:,1]-.35*rgb[:,:,2]
    redness=(red-blur(red,.028))/gain
    medium=blur(y,.014)
    dark=(medium-blur(y,.003))/gain
    chroma=blur(redness,.005)
    inflammation=smoothstep(1.4,9.8,chroma+.16*np.maximum(dark,0))
    confidence=blur(np.clip(score,0,1),.003)
    marks=mark_mask(face)
    # Reconstruct from healthy nearby skin. Normalisation avoids pulling in
    # hair or feature colours at the edge of the face.
    healthy=skin*(1-marks)*(1-confidence)*(1-smoothstep(1.7,9,dark))
    healthy*=1-.87*smoothstep(.4,6.4,chroma)
    mass=blur(healthy,.017)
    ref=blur(rgb*healthy[:,:,None],.017)/np.maximum(.035,mass[:,:,None])
    patch=np.clip(ref-rgb,-32,63)*smoothstep(.035,.165,mass)[:,:,None]
    valid=smoothstep(.19,.72,skin)*(1-marks)
    spots=smoothstep(.095,.62,confidence)
    residual=blur(np.maximum(neural[:,:,1],0),.004)
    local=smoothstep(1.8,9.,residual/gain)
    # Pigmentation typically occupies much smaller regions. Weight small
    # dark structures without affecting the centre of a strong red patch.
    pigment=(1-.98*inflammation)*smoothstep(.35,5.,np.maximum(0,dark)+local*3.2)
    pigment=np.clip(.73*pigment+.18*spots*(1-inflammation),0,.92)
    pigment=blur(pigment,.0026)*(1-.73*spots)
    # Feather patch reconstruction into the learned per-channel correction.
    weight=np.clip(.27*local+.13*spots,0,.5)
    base=neural*(1-weight[:,:,None])+patch*weight[:,:,None]
    texture=rgb-blur(rgb,.0034)
    base+=np.clip(-texture,-7,7)*(.15*local)[:,:,None]
    strength=np.maximum(inflammation,smoothstep(.9,7.,residual/gain))
    # A broad, lightly inflamed area needs less intervention than an
    # isolated, high-confidence detection. Avoid an overall skin tint.
    base*=np.float32([1.21,1.,.96])
    base*=(valid*(.31+.69*np.maximum(strength,spots)))[:,:,None]
    core=refine_cores(face,rgb,y,base,marks,score,gain)
    acne,freckle=separate_repairs(face,y,prediction,base,pigment,core,marks,gain)
    # Texture protection primarily removes diffuse corrections. The cores
    # of detected blemishes retain their correction at maximum protection.
    keep=np.maximum(np.maximum(inflammation,.89*spots),smoothstep(2.,8.,residual/gain))
    # Independent fixed-point weights allow the detail pass at photo
    # resolution to follow both sub-sliders without rerunning detection.
    cores=(np.rint(core*224).astype(np.uint8),np.rint(core*pigment*224).astype(np.uint8))
    return acne,freckle,np.clip(.09+.91*keep,0,1),np.maximum(marks,spots)*skin,cores
