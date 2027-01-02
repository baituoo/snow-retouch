"""Face-local retouch layers. No face synthesis or identity embeddings."""
import cv2
import numpy as np
from face_tools import EYE_PARTS, EYE_MAKEUP, PLUMP_RATIO
from pathlib import Path
import json
import blemishes
import complexion
import eye_wrinkles
import zlib

from vision import fit, neural_layers, smoothstep, soften

from face_tools import OVAL, EYES, BROWS, LIPS, MOUTH, NOSTRILS, SHAPE, DETAILS, displacement, detail_layer, PLUMP, plump_layer, PAIRED_SHAPE, PAIRED, SIDE_KEYS, axes

SURFACE_DETAIL = frozenset((
    "smooth","even","flat","skinGloss","skinTexture","skinDefinition","_finishTone",*complexion.FACE_FINISH,
    "beard","_beardBlue","sweat","dodge","_liftEyes","_liftMid","_liftMouth",
    "folds","noseMarks","bags","forehead","frown","noseLines","smileLines","marionette","cheekLines"
))
BASIC = ("repair", "smooth", "even", "light", "dodge", "shine", "depth", "eyes", "teeth")
KEYS = BASIC + DETAILS + SHAPE + SIDE_KEYS + complexion.FACE_FINISH + ("liftTotal", "crow")
PAINT = (("lipPaint","lipSwatch","#b3434a"),("cheekPaint","cheekSwatch","#ea7081"),
         ("browPaint","browSwatch","#433530"))
SKIN_TONES={n:np.array(list(bytes.fromhex(rgb[1:])),np.float32)
            for n,rgb,_ in json.loads(Path(__file__).with_name("skin_tones.json").read_text("utf8"))}
PAINT_KEYS=tuple(key for row in PAINT for key in row[:2])+("skinTone","skinAmount","makeupGuard")
MODIFIERS=tuple(k for pair in PLUMP.values() for k in pair if k)+("repairAcne","repairSpot","repairDetail","beardBlue","beardStubble","keepEyeRoll","depthFeatures","depthContour",
           "teethBrightness","teethDesat","eyeWhite","eyePupil","eyeHighlight","chinDegree","chinShadow","beardGuard",
           "jawContour","jawLight","liftEyesWarp","liftEyesSmooth","liftMidWarp","liftMidSmooth",
           "liftMouthWarp","liftMouthSmooth","symmetryFace","symmetryBody","oldShape")

LEGACY_PAIRS=("slim","temple","cheek","jaw","faceWidth","browThick","browSpace","browTilt","browArch",
              "browY","pupilSize","eyeHeight","eyeWidth","eyeSpace","eyeTilt","eyeY")
LEGACY_KEYS={k:"legacy"+k[0].upper()+k[1:] for k in LEGACY_PAIRS}
MODIFIERS+=tuple(LEGACY_KEYS.values())+("glasses","plumpInner","plumpTotal")+tuple(k+"Right" for k in EYE_PARTS)
NEW_ONLY=("vshape","foreheadWidth","foreheadHeight","chinPoint","pitch","yaw","roll","browIn","browOut",
          "enlarge","eyeInner","eyeOuter","eyeLower","noseX","mouthX","gum","jawFix","philtrum","midFace",
          "lowerFace","chinIn","lipTilt","mLip")
LIFT_ZONES=("liftContour","liftEyes","liftMid","liftMouth")
LIFT_LEVELS=((0,0,0,0),(30,45,50,45),(70,90,90,90))

def merge_face(*sources):
    """An older linked override sets both sides, even over an unlinked base."""
    params={}
    for source in sources:
        for k in PAIRED:
            if k in source and k+"Right" not in source:
                params.pop(k+"Right",None)
        params.update(source)
    return params

def shape_weights(settings):
    active={}
    for key in SHAPE:
        value=settings.get(key,0)
        if key in PAIRED_SHAPE:
            other=settings.get(key+"Right",value)
            # The negative face-width ramp is much softer at -30 than a
            # linear fraction of -100. Evaluate the two sides before linking.
            if key=="faceWidth":
                if value<0:value*=-value*.01
                if other<0:other*=-other*.01
            if value!=other:
                if value:active[(key,0)]=value
                if other:active[(key,1)]=other
                continue
        if key=="jawFix":value*=settings.get("jawContour",100)*.01
        if key in LIFT_ZONES[1:]:value*=settings.get(key+"Warp",100)*.01
        if key=="symmetry":value*=settings.get("symmetryFace",100)*.01
        if value:active[(key,None)]=value
    return active

def limit_shape(field,width):
    # Keep ordinary edits linear. Compress unusually large combinations
    # smoothly, before the inverse map could sample far outside the head.
    threshold=max(.7,width*.109)
    if np.max(np.abs(field))<=threshold:return field
    limit=max(.5,width*.072)
    excess=np.maximum(0,np.abs(field)-threshold)
    return field-np.sign(field)*(excess-limit*np.tanh(excess/limit))

class FaceAlignment:
    """Move source-space mattes into the same space as the retouched face.

    These are the inverse sampling offsets actually used by Face.apply,
    including left/right controls, motion limits, and the protection brush.
    In particular, never try to infer the new mouth position from its box.
    """
    def __init__(self):
        self.frames=[]
        self.checksum=0

    @property
    def revision(self):
        return f"{self.checksum:08x}" if self.frames else ""

    def add(self,rect,offsets):
        h,w=offsets.shape[:2]
        # Keep face-local maps, not a full-size float grid per person.
        scale=min(1.,416/max(h,w))
        if scale<1:
            offsets=cv2.resize(offsets,(max(2,round(w*scale)),max(2,round(h*scale))),interpolation=cv2.INTER_AREA)
        grid=np.ascontiguousarray(offsets/np.float32([w,h]))
        self.frames.append((rect,grid))
        self.checksum=zlib.crc32(grid,zlib.crc32(np.float32(rect),self.checksum))

    def __bool__(self):
        return bool(self.frames)

    def __call__(self,source):
        if not self.frames or source is None:return source
        height,width=source.shape[:2]
        out=source.copy()
        for rect,field in self.frames:
            l,t,r,b=[round(q*size) for q,size in zip(rect,(width,height,width,height))]
            w,h=r-l,b-t
            if min(w,h)<2:continue
            region=out[t:b,l:r]
            # Fast path for a face entirely outside the matte.
            if region.ndim==2 and region.max()==region.min():continue
            # Keep working memory bounded even for a full-size alpha channel.
            src=region.copy()
            xs=np.arange(w,dtype=np.float32)
            fx=(xs+.5)*(field.shape[1]/w)-.5
            for start in range(0,h,192):
                target=region[start:start+192]
                ys=np.arange(start,start+target.shape[0],dtype=np.float32)
                fy=(ys+.5)*(field.shape[0]/h)-.5
                mx,my=np.meshgrid(fx,fy)
                offsets=cv2.remap(field,mx,my,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
                offsets*=np.float32([w,h])
                offsets[:,:,0]+=xs
                offsets[:,:,1]+=ys[:,None]
                target[:]=cv2.remap(src,offsets,None,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
        return out

    def source_points(self,points):
        # Point-based segmenters work on the original photograph. Undo face
        # edits in reverse order before handing them the user's prompt.
        if not self.frames or points is None or not len(points):return points
        pts=np.float32(points).copy()
        for (l,t,r,b),field in reversed(self.frames):
            size=np.float32([r-l,b-t])
            local=(pts-np.float32([l,t]))/size
            inside=np.all((local>=0)&(local<=1),axis=1)
            if not inside.any():continue
            coords=(local[inside]*np.float32(field.shape[1::-1])-.5).reshape(-1,1,2)
            offsets=cv2.remap(field,coords,None,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
            pts[inside]+=offsets[:,0]*size
        return np.clip(pts,0,1).tolist()


class MotionFrame:
    """Cache small vector fields independent of preview and export size."""
    def __init__(self,face):
        ratio=min(1.,304./max(face.w,face.h))
        self.w,self.h=max(1,round(face.w*ratio)),max(1,round(face.h*ratio))
        self.points=(face.points+.5)*np.float32([self.w/face.w,self.h/face.h])-.5
        self.width=face.width*self.w/face.w

    def polygon(self,ids,feather):
        return Face.polygon(self,ids,feather)


def bounded_box(pts, w, h, padding=1.38):
    left, top = pts.min(axis=0)
    right, bottom = pts.max(axis=0)
    cx, cy = (left + right) / 2, (top + bottom) / 2
    pad = max(right - left, bottom - top) * padding / 2
    return max(0, round(cx-pad)), max(0, round(cy-pad)), min(w, round(cx+pad)), min(h, round(cy+pad))


def kernel(radius):
    size = 2 * max(1, round(radius)) + 1
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))


def reconcile_detail(correction, pixels, reduced, mask):
    """Cancel fine source residuals only where a repair replaced the skin.

    The full-size source has detail missing from a reduced face. Adding a
    resized colour delta alone can bring back the centre or rim of a spot.
    Both samples here have already undergone the exact same face warp.
    """
    if not cv2.countNonZero(mask):
        return
    error=cv2.subtract(reduced,pixels,dtype=cv2.CV_16S)
    np.clip(error,-26,26,out=error)
    weight=cv2.cvtColor(mask,cv2.COLOR_GRAY2RGB)
    cv2.multiply(error,weight,dst=error,scale=32/255,dtype=cv2.CV_16S)
    cv2.add(correction,error,dst=correction)


class Face:
    def __init__(self, image, pts, segmentation):
        h, w = image.shape[:2]
        self.box = bounded_box(pts, w, h,1.68)
        x0, y0, x1, y1 = self.box
        self.rect = (x0 / w, y0 / h, x1 / w, y1 / h)
        self.frame = fit(image[y0:y1, x0:x1], 836).copy()
        self.h, self.w = self.frame.shape[:2]
        self.points = ((pts - (x0, y0)) * (self.w/(x1-x0), self.h/(y1-y0))).astype(np.float32)
        self.width = float(np.ptp(self.points[:, 0]))
        self.mesh=MotionFrame(self)
        self.layers = {}
        self.warps = {}
        self.shape_cache = None
        seg = segmentation[y0:y1, x0:x1]
        self.cover = cv2.resize(seg, (self.w, self.h))
        self.mask = self.skin_mask()
        self.median = float(np.median(cv2.cvtColor(self.frame, cv2.COLOR_RGB2GRAY)[self.mask > .4])) if np.any(self.mask > .4) else 128
        self.ready = False
        self.features_ready = False

    def polygon(self, ids, feather=0, expand=0):
        mask = np.zeros((self.h, self.w), np.float32)
        cv2.fillPoly(mask, [np.rint(self.points[ids]).astype(np.int32)], 1)
        if expand:
            mask = cv2.dilate(mask, kernel(self.width * expand))
        return soften(mask, self.width * feather)

    def ellipse(self, x, y, rx, ry, angle=0):
        # Gaussian with independent radii, used for dodge and burn.
        xx, yy = np.meshgrid(np.arange(self.w, dtype=np.float32) - x,
                             np.arange(self.h, dtype=np.float32) - y)
        c, s = np.cos(angle), np.sin(angle)
        return np.exp(-0.5 * (((c*xx+s*yy) / max(rx, 1))**2 +
                             ((c*yy-s*xx) / max(ry, 1))**2)).astype(np.float32)

    def skin_mask(self):
        # The mesh ends below the hairline. Extend the upper arc along the forehead,
        # then limit the extension with the independent segmentation.
        arc = self.points[OVAL].copy()
        axis = self.points[10] - self.points[6]
        axis /= max(1, np.linalg.norm(axis))
        for offset in range(-7, 8):
            arc[offset] += axis * (self.width * .135 * (1 - (offset/7)**2))
        oval = np.zeros((self.h, self.w), np.float32)
        cv2.fillPoly(oval, [np.rint(arc).astype(np.int32)], 1)
        oval = soften(cv2.dilate(oval, kernel(.012 * self.width)), .025 * self.width)
        exclude = self.polygon(LIPS, .010, .009)
        for feature in EYES + BROWS:
            exclude = np.maximum(exclude, self.polygon(feature, .012, .014))
        exclude = np.maximum(exclude, self.polygon(NOSTRILS, .009) * 0.88)
        luma = cv2.cvtColor(self.frame, cv2.COLOR_RGB2GRAY).astype(np.float32)
        values = luma[oval > .65]
        median = float(np.median(values)) if values.size else 100
        # Adapt to each person's luminance. Dark eyebrows and loose hairs need less smoothing.
        threshold=max(1.,median)
        lum_gate = smoothstep(.22 * threshold, .62 * threshold, luma)
        semantic = self.cover if np.mean(self.cover * oval) > .025 else np.ones_like(oval)
        return (oval * (1 - exclude) * lum_gate * (0.35 + 0.65 * smoothstep(.08, .83, semantic))).astype(np.float32)

    def add(self, name, delta):
        if delta.ndim == 2:
            delta = cv2.cvtColor(delta.astype(np.float32), cv2.COLOR_GRAY2RGB)
        # Signed fixed point with five fractional bits keeps multiple edits below a rounding step.
        self.layers[name] = cv2.addWeighted(delta,32,delta,0,0,dtype=cv2.CV_16S)

    def prepare(self, need_skin=True):
        # The eye, lighting and mouth controls only use geometry and colour.
        # A first eye adjustment should not load both skin networks.
        if self.ready or self.features_ready and not need_skin:
            return
        rgb = self.frame.astype(np.float32)
        luma = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        skin = self.mask
        width = self.width
        detail = luma - soften(luma, max(0.8, width * .0022))
        chroma = rgb - luma[:, :, None]
        if not self.features_ready:
            selected = chroma[skin > .55]
            target = np.median(selected, axis=0) if len(selected) else chroma.mean(axis=(0, 1))
            self.skin_chroma = target.astype(np.float32)
            del selected
            self.add("light", complexion.response(rgb, luma, "light") * skin[:, :, None])
            shine = np.clip(luma - self.median - 10, 0, 70) * smoothstep(self.median+18, self.median+58, luma)
            self.add("shine", (-.47 * shine[:, :, None] + .17 * self.skin_chroma * (shine / 70)[:, :, None]) * skin[:, :, None])
            self.features(luma, rgb, detail)
            self.features_ready = True
        if not need_skin:return
        blend, spots = neural_layers(self.frame)
        correction=np.clip((2*blend-1)*rgb*(1-rgb/255),-38,55)
        acne,spot,self.repair_keep,active,self.repair_cores=blemishes.retouch(self,spots,correction)
        self.add("repair",acne+spot)
        self.add("_pigment",spot)
        self.add("_skinPrediction",correction)
        self.skin_support = 1-active
        self.ready = True

    def repair_source(self, p):
        """Cache only the most recent blend of the original, independent repairs.

        Slider changes reuse the model outputs. Anything that measures
        texture must see the actual repair, including the user's guards.
        """
        master = p.get("repair", 0)
        acne, spot = p.get("repairAcne",100), p.get("repairSpot",100)
        if not (acne or spot):
            master = 0
        detail, mole = p.get("repairDetail",0), p.get("moles",0)
        beard, makeup = p.get("beardGuard",0), p.get("makeupGuard",0)
        key = (master,acne,spot,detail,mole,beard,makeup) if master or mole else ()
        if getattr(self,"_repair_key",()) == key:
            return getattr(self,"_repaired",None)
        delta = core = None
        if master:
            core = cv2.addWeighted(self.repair_cores[0], master*acne*.0001,
                                   self.repair_cores[1], master*(spot-acne)*.0001, 0)
            layer = cv2.addWeighted(self.layers["repair"], acne*.01,
                                    self.layers["_pigment"], (spot-acne)*.01, 0)
            if detail:
                gain = 1 + (self.repair_keep-1)*(detail*.01)
                core = np.rint(core*gain).astype(np.uint8)
                layer = np.rint(layer*gain[...,None]).astype(np.int16)
            if makeup:
                guard = 1-self.cosmetics_protection()*(.0095*makeup)
                core = np.rint(core*guard).astype(np.uint8)
                layer = np.rint(layer*guard[...,None]).astype(np.int16)
            delta = cv2.addWeighted(layer, master*.01, layer, 0, 0)
        if mole:
            layer = self.extra("moles")
            if delta is None:
                delta = cv2.addWeighted(layer, mole*.01, layer, 0, 0)
            else:
                cv2.addWeighted(delta, 1, layer, mole*.01, 0, dst=delta)
        if delta is not None and beard:
            guard = 1-self.beard_protection()*(.01*beard)
            if core is not None:
                core = np.rint(core*guard).astype(np.uint8)
            delta = np.rint(delta*guard[...,None]).astype(np.int16)
        self._core_mix = core if core is not None and cv2.countNonZero(core) else None
        self._repaired = delta
        self._repair_key = key
        self._surface = None
        for name in SURFACE_DETAIL:
            self.layers.pop(name, None)
        return delta

    def preview_repair(self, roi, repaired, core):
        """Integrate the repair before warping a small proof.

        The face rect is rounded to output pixels. A whole-pixel correction
        at that scale can otherwise miss a narrow spot by half its width.
        Subtract the slow part of the mismatch so prior scene edits survive.
        """
        size=roi.shape[1::-1]
        preview=cv2.resize(repaired,size,interpolation=cv2.INTER_AREA)
        reduced=cv2.resize(self.frame,size,interpolation=cv2.INTER_AREA)
        mask=cv2.resize(core,size,interpolation=cv2.INTER_AREA)
        k=2*max(2,round(self.width*size[0]/self.w*.018))+1
        offset=cv2.subtract(roi,reduced,dtype=cv2.CV_16S)
        reduced=cv2.add(reduced,cv2.blur(offset,(k,k)),dtype=cv2.CV_8U)
        reconcile_detail(preview,roi,reduced,mask)
        return preview

    def skin_source(self):
        corrected = getattr(self,"_repaired",None)
        if corrected is None:
            return self.frame
        if self._surface is None:
            self._surface = cv2.addWeighted(self.frame,1,corrected,1/32,0,dtype=cv2.CV_8U)
        return self._surface

    def skin_finish(self,p):
        """Build missing layers on the current repaired skin, before the face warp."""
        requested = {k for k in complexion.FACE_FINISH if p.get(k) and k not in self.layers}
        if requested:
            for name, layer in complexion.finish_layers(
                    self.skin_source(), self.mask, blemishes.mark_mask(self), self.width, requested):
                self.add(name, layer)
        smooth = p.get("smooth") and "smooth" not in self.layers
        even = p.get("even") and "even" not in self.layers
        if p.get("dodge") and "dodge" not in self.layers:
            luma = cv2.cvtColor(self.skin_source(),cv2.COLOR_RGB2GRAY).astype(np.float32)
            gradient = soften(luma,self.width*.048)-luma
            self.add("dodge",self.under_eye*np.clip(18+.65*gradient,0,42))
        if not (smooth or even):
            return
        repaired = getattr(self,"_repaired",None)
        prediction = self.layers["_skinPrediction"]
        if repaired is None:
            rgb = self.frame.astype(np.float32)
        else:
            rgb = cv2.addWeighted(self.frame,1,repaired,1/32,0,dtype=cv2.CV_32F)
            np.clip(rgb,0,255,out=rgb)
            # Subtract only the portion already applied in the predicted
            # direction. This is exact on the signed five-bit fraction grid.
            zero = (0,0,0,0)
            used = cv2.max(repaired,cv2.min(prediction,zero))
            used = cv2.min(used,cv2.max(prediction,zero))
            prediction = cv2.subtract(prediction,used)
        luma = cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
        weight = self.mask * self.skin_support
        if smooth:
            layer = complexion.texture_finish(rgb,luma,prediction,self.width,repaired is not None)
            support = weight if repaired is not None else self.mask * (1 - blemishes.mark_mask(self))
            core = getattr(self, "_core_mix", None)
            if core is not None:
                # The repair already filled these centres. Continue the
                # surrounding change in tone through them, not a new peak.
                local = soften(layer, max(1., self.width * .013))
                layer += (local - layer) * (core[..., None] / np.float32(255))
            self.add("smooth",cv2.multiply(layer,cv2.cvtColor(support,cv2.COLOR_GRAY2RGB)))
        if even:
            chroma = rgb-cv2.cvtColor(luma,cv2.COLOR_GRAY2RGB)
            target = self.skin_chroma
            soft = soften(chroma,max(2,self.width*.028))
            layer = cv2.add(.45*soft,tuple((.55*target).tolist()))-chroma
            np.clip(layer,-19,19,out=layer)
            red = smoothstep(4,27,chroma[...,0]-target[0])
            layer += cv2.merge((-red,2*red,red))
            r,g,b = cv2.split(prediction)
            spread = (cv2.max(cv2.max(r,g),b)-cv2.min(cv2.min(r,g),b)).astype(np.float32)*(1/32)
            weight *= 1-.64*smoothstep(4,18,spread*self.skin_support)
            self.add("even",cv2.multiply(layer,cv2.cvtColor(weight,cv2.COLOR_GRAY2RGB)))

    def finish_tone(self, layer, name, amount):
        """Return a temporary adjustment; the reusable cached layer stays neutral."""
        if "_finishTone" not in self.layers:
            y = cv2.cvtColor(self.skin_source(), cv2.COLOR_RGB2GRAY).astype(np.float32)
            skin = self.mask * (1 - blemishes.mark_mask(self))
            tone = skin * smoothstep(9,72,y) * (1 - smoothstep(198,250,y))
            self.layers["_finishTone"] = np.rint(tone * 255).astype(np.uint8)
        opacity = cv2.cvtColor(self.layers["_finishTone"], cv2.COLOR_GRAY2RGB)
        curve = complexion.TONE_CURVATURE[name] * (1 - amount * .01)
        return cv2.addWeighted(layer, 1, opacity, -curve * 32 / 255, 0, dtype=cv2.CV_16S)

    def features(self, luma, rgb, detail):
        p, w = self.points, self.width
        eye_light = np.zeros_like(luma)
        eye_bag = np.zeros_like(luma)
        contour = np.zeros_like(luma)
        for ids in EYES:
            eye = p[ids]
            cx, cy = eye.mean(axis=0)
            dx, dy = eye[8] - eye[0]
            angle = np.arctan2(dy, dx)
            span = max(2, np.hypot(dx, dy))
            crystal = self.polygon(ids, .005, .003)
            eye_light += crystal * (9 + 19 * smoothstep(38, 180, luma) + .62 * np.clip(detail, -14, 22))
            eye_bag += self.ellipse(cx - .36*dy, cy + .36*dx, .44*span, .18*span, angle)
            contour += self.ellipse(cx, cy + .19*w, .125*w, .082*w, angle) * 12
        self.add("eyes", eye_light[:, :, None] * np.array([.88, 1, 1.05], np.float32))
        self.under_eye = self.mask * eye_bag
        contour += self.ellipse(*p[6], .041*w, .14*w) * 13
        contour += self.ellipse(*p[151], .19*w, .16*w) * 7
        self.depth_inner = np.rint(contour*self.mask*32).astype(np.int16)
        for i in (172,397,234,454):
            contour -= self.ellipse(*p[i], .16*w, .17*w) * 18
        self.add("depth", contour * self.mask)
        opening = self.polygon(MOUTH, .003)
        enamel = opening * smoothstep(77, 158, luma) * (1 - smoothstep(24, 62, rgb[:, :, 0]-rgb[:, :, 1]))
        self.enamel_light = np.rint(enamel * (255-luma) * (.29*32)).astype(np.int16)
        self.add("teeth", enamel[:, :, None] * (0.65 * (luma[:, :, None] - rgb) +
                                                (255 - luma[:, :, None]) * .29))

    def adjusted_layer(self, name, settings, layer):
        """Weight individual regions, preserving the original layer exactly at neutral child settings."""
        if name in ("depth", "teeth"):
            if name == "depth":
                a, b = settings.get("depthFeatures",80)/80, settings.get("depthContour",80)/80
                detail = self.depth_inner
            else:
                a, b = settings.get("teethBrightness",70)/70, settings.get("teethDesat",70)/70
                detail = self.enamel_light
            if a != 1 or b != 1:
                return np.rint(layer*np.float32(b)+detail[:,:,None]*np.float32(a-b)).astype(np.int16)
        if name == "eyes":
            white = settings.get("eyeWhite",80)/80
            pupil = settings.get("eyePupil",80)/80
            glint = settings.get("eyeHighlight",40)/40
            if white == pupil == glint == 1:
                return layer
            if not hasattr(self,"iris_mask"):
                y = cv2.cvtColor(self.frame,cv2.COLOR_RGB2GRAY).astype(np.float32)
                iris = np.zeros_like(y)
                for n, ids in enumerate(EYES):
                    eye = self.points[ids]
                    center = self.points[468+5*n] if len(self.points)>=478 else eye.mean(axis=0)
                    length = max(1,np.linalg.norm(eye[8]-eye[0]))
                    iris = np.maximum(iris, self.ellipse(*center,.15*length,.15*length))
                self.iris_mask = smoothstep(.18,.62,iris)
                contrast = y-soften(y,max(1,self.width*.014))
                self.glint_mask = smoothstep(6,48,contrast)*smoothstep(44,152,y)
            factor = white+self.iris_mask*((pupil-white)+(glint-pupil)*self.glint_mask)
            return np.rint(layer*factor[:,:,None]).astype(np.int16)
        return layer

    def extra(self, key):
        if key not in self.layers:
            extra = [k for k in self.layers if k in DETAILS]
            if len(extra) >= 6:
                del self.layers[extra[0]]
            source = self.skin_source() if key in SURFACE_DETAIL else None
            self.add(key, detail_layer(self, key, source))
        return self.layers[key]

    def warp_map(self, key):
        if key not in self.warps:
            if len(self.warps) >= 4:
                del self.warps[next(iter(self.warps))]
            self.warps[key] = displacement(self.mesh,*key)
        return self.warps[key]

    def combined_shape(self, settings):
        active=shape_weights(settings)
        # Reuse the aggregate for a single edited slider; avoid keeping forty large maps.
        if self.shape_cache:
            previous,combined=self.shape_cache
            if previous==active: return combined
            diff={k:active.get(k,0)-previous.get(k,0) for k in active.keys()|previous.keys()
                  if active.get(k,0)!=previous.get(k,0)}
            if len(diff)<len(active) and len(diff)<=3:
                combined=combined.copy()
                for key,value in diff.items():
                    combined+=self.warp_map(key)*(value/100)
                self.shape_cache=(active,combined)
                return combined
        combined=np.zeros((self.mesh.h,self.mesh.w,2),np.float32)
        for key,value in active.items():
            combined+=self.warp_map(key)*(value/100)
        self.shape_cache=(active,combined)
        return combined

    def makeup(self,settings):
        rgb=self.frame.astype(np.float32)
        luma=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
        delta=np.zeros_like(rgb)
        for key,color,default in PAINT:
            amount=settings.get(key,0)
            if not amount:continue
            swatch=settings.get(color) or default
            try:
                target=np.frombuffer(bytes.fromhex(swatch.lstrip("#")),np.uint8).astype(np.float32).reshape(3)
            except (ValueError,AttributeError):
                continue
            tone=float(target@np.array([.299,.587,.114],np.float32))
            shade=target-tone
            if key=="lipPaint":
                mask=np.clip(self.polygon(LIPS,.004)-self.polygon(MOUTH,.003),0,1)
                luminosity=luma+np.clip(tone-luma,-37,20)*.45
                colour=luminosity[:,:,None]+shade
                strength=.87
            elif key=="cheekPaint":
                p=self.points
                angle=np.arctan2(*(p[263]-p[33])[::-1])
                mask=self.mask*(self.ellipse(*p[205],self.width*.112,self.width*.06,angle+.28)
                                +self.ellipse(*p[425],self.width*.112,self.width*.06,angle-.28))
                colour=rgb+.89*shade+np.clip(tone-luma,-18,22)[:,:,None]*.35
                strength=.59
            else:
                mask=sum(self.polygon(idxs,.008,.004) for idxs in BROWS)
                mask*=1-smoothstep(self.median*.75,self.median*1.24,luma)
                colour=(luma+np.clip(tone-luma,-62,22)*.72)[:,:,None]+shade
                strength=.87
            delta+=(colour-rgb)*(mask*amount*.01*strength)[:,:,None]
        return np.rint(delta*32).astype(np.int16)

    def skin_colour(self, code):
        """Transfer a limited chroma offset in the facial skin mask, keeping local detail."""
        key="tone-"+str(code)
        if key not in self.layers:
            sample=SKIN_TONES[code]
            weights=np.array([.299,.587,.114],np.float32)
            values=self.frame[self.mask>.48]
            centre=np.median(values,axis=0).astype(np.float32) if len(values) else np.full(3,self.median,np.float32)
            target=sample-sample@weights
            source=centre-centre@weights
            # Swatches are UI colours, not literal replacement pixels. Preserve part
            # of the person's chroma and the local luminance at every pixel.
            shift=np.clip(.78*target-.55*source,-27,27)
            shift-=shift@weights
            shift+=np.clip((sample@weights-centre@weights)*.29,-24,24)
            gray=cv2.cvtColor(self.frame,cv2.COLOR_RGB2GRAY).astype(np.float32)
            gate=self.mask*smoothstep(8,56,gray)*(1-.8*smoothstep(196,252,gray))
            self.add(key,gate[:,:,None]*shift)
        return self.layers[key]

    def cosmetics_protection(self):
        if not hasattr(self,"cosmetics_mask"):
            area=self.polygon(LIPS,.018,.029)
            for ids in EYES+BROWS:
                area=np.maximum(area,self.polygon(ids,.019,.043))
            self.cosmetics_mask=np.clip(area,0,1).astype(np.float32)
        return self.cosmetics_mask

    def beard_protection(self):
        if not hasattr(self,"beard_mask"):
            y=cv2.cvtColor(self.frame,cv2.COLOR_RGB2GRAY).astype(np.float32)
            jaw=self.polygon([132,205,98,2,327,425,361,288,397,365,379,378,400,377,152,148,176,
                              149,150,136,172,58],.034)
            hair=soften(np.maximum(soften(y,max(.6,self.width*.006))-y,0),max(1,self.width*.013))
            density=smoothstep(1.2,4.2,hair)
            dark=1-smoothstep(.59*self.median,1.03*self.median,y)
            self.beard_mask=jaw*self.mask*(1-self.polygon(LIPS,.01))*(density*.66+dark*.34)
        return self.beard_mask

    def left_side(self):
        if not hasattr(self,"left_crease"):
            ex,_=axes(self.points)
            y,x=np.indices((self.h,self.w),np.float32)
            cx,cy=(self.points[13]+self.points[2])*.5
            d=(cx-x)*ex[0]+(cy-y)*ex[1]
            self.left_crease=smoothstep(-self.width*.044,self.width*.044,d)
        return self.left_crease

    def flatten_after_repair(self, correction):
        # Recalculate the mid-frequency residual from corrected skin. Reusing
        # the original dark spots here creates bright dots at high strengths.
        y=cv2.cvtColor(self.frame,cv2.COLOR_RGB2GRAY).astype(np.float32)+correction
        signed=np.rint(complexion.flatten(y,self.width)*32*self.mask).astype(np.int16)
        return cv2.merge((signed,signed,signed))

    @staticmethod
    def normalized_settings(settings):
        """Resolve the same legacy controls for interactive motion and final pixels."""
        if settings.get("oldShape"):
            settings={**settings,**{k:0 for k in NEW_ONLY},**{k+"Right":0 for k in PAIRED_SHAPE}}
            for k,legacy in LEGACY_KEYS.items():
                settings[k]=settings[k+"Right"]=settings.get(legacy,0)
        if settings.get("liftTotal") and not any(k in settings for k in LIFT_ZONES):
            level=max(0,min(2,round(settings["liftTotal"])))
            settings={**settings,**dict(zip(LIFT_ZONES,LIFT_LEVELS[level]))}
        if settings.get("plumpTotal") and not any(k in settings for k in PLUMP):
            settings={**settings,**{key:round(ratio*settings["plumpTotal"]) for key,ratio in PLUMP_RATIO.items()}}
        if settings.get("teethAlign"):
            settings={**settings,"teethAlign":min(100,settings["teethAlign"]*20)}
        # A missing master denotes an existing project from before the linked frequency controls.
        if "faceFrequency" in settings:
            fraction=settings["faceFrequency"]*.01
            settings={**settings, "fineSkin":fraction*settings.get("fineSkin",10),
                      "lowSkin":fraction*settings.get("lowSkin",50)}
        chin=settings.get("doubleChin",0)
        if chin:
            settings={**settings,"doubleChin":chin*settings.get("chinDegree",90)/90}
        return settings

    def apply(self, image, settings, protect=None, alignment=None):
        chin=settings.get("doubleChin",0)
        settings=self.normalized_settings(settings)
        painted=any(settings.get(key) for key,_,_ in PAINT)
        tone=settings.get("skinTone")
        amount=settings.get("skinAmount",0) if tone in SKIN_TONES else 0
        if not chin and not painted and not amount and not settings.get("glasses") and not any(settings.get(key, 0) for key in KEYS):
            return
        if settings.get("eyesRight") or any(settings.get(k) for k in BASIC):
            self.prepare(any(settings.get(k) for k in ("repair","smooth","even")))
        height, width = image.shape[:2]
        x0, y0, x1, y1 = [round(q * dim) for q, dim in zip(self.rect, [width, height, width, height])]
        roi = image[y0:y1, x0:x1]
        rw, rh = x1-x0, y1-y0
        if min(rw, rh) <= 1:
            return
        delta = self.makeup(settings) if painted else np.zeros_like(self.frame, np.int16)
        if settings.get("glasses"):
            cv2.addWeighted(delta,1,self.extra("_glasses"),settings["glasses"]*.01,0,dst=delta)
        if amount:
            cv2.addWeighted(delta,1,self.skin_colour(tone),amount*.01,0,dst=delta)
        if chin and settings.get("chinShadow",80):
            amount=chin*settings.get("chinShadow",80)/8000
            cv2.addWeighted(delta,1,self.extra("_underChin"),amount,0,dst=delta)
        if settings.get("jawFix") and settings.get("jawLight",100):
            amount=settings["jawFix"]*settings.get("jawLight",100)/10000
            cv2.addWeighted(delta,1,self.extra("_jawLight"),amount,0,dst=delta)
        repaired = self.repair_source(settings)
        for key in LIFT_ZONES[1:]:
            amount=settings.get(key,0)*settings.get(key+"Smooth",85 if key=="liftMid" else 100)/10000
            if amount:cv2.addWeighted(delta,1,self.extra("_"+key),amount,0,dst=delta)
        healed = preview = None
        core = getattr(self,"_core_mix",None)
        if repaired is not None:
            if core is not None and (rw < self.w or rh < self.h):
                preview = self.preview_repair(roi,repaired,core)
                if protect is not None:
                    opacity = 1-protect[y0:y1,x0:x1,None]/np.float32(255)
                    preview = np.rint(preview*opacity).astype(np.int16)
                core = None
            else:
                cv2.add(delta,repaired,dst=delta)
            if settings.get("flat"):
                healed = cv2.cvtColor(repaired.astype(np.float32),cv2.COLOR_RGB2GRAY)*(1/32)
        self.skin_finish(settings)
        for name in BASIC + DETAILS + complexion.FACE_FINISH:
            if name in ("repair","moles"):
                continue
            amount = settings.get(name, 0)
            right=settings.get(name+"Right",amount)
            if name=="eyes" and (amount or right) and (amount!=right or any(
                k+"Right" in settings and settings.get(k)!=settings[k+"Right"] for k in EYE_PARTS)):
                left=self.left_side()[:,:,None]
                other={**settings,**{k:settings[k+"Right"] for k in EYE_PARTS if k+"Right" in settings}}
                a=self.adjusted_layer(name,settings,self.layers[name])
                b=self.adjusted_layer(name,other,self.layers[name])
                # Round each side to the same fixed-point grid as a linked
                # control before mixing. Otherwise .5 boundaries differ by 1.
                a=cv2.addWeighted(a,amount/100,a,0,0)
                b=cv2.addWeighted(b,right/100,b,0,0)
                layer=a*left+b*(1-left)
                cv2.add(delta,np.rint(layer).astype(np.int16),dst=delta)
                continue
            if name in ("folds","lidTape","plumpEyes","browColor",*EYE_MAKEUP) and amount!=right:
                left=self.left_side()
                weight=left*(amount*.01)+(1-left)*(right*.01)
                if name=="plumpEyes":
                    layer=cv2.cvtColor(plump_layer(self,name,settings,self.skin_source())*weight*32,cv2.COLOR_GRAY2RGB)
                else:
                    layer=self.extra(name)*weight[:,:,None]
                cv2.add(delta,np.rint(layer).astype(np.int16),dst=delta)
                continue
            if amount:
                if name in PLUMP:
                    lift=plump_layer(self,name,settings,self.skin_source())
                    layer=cv2.cvtColor(np.rint(lift*32).astype(np.float32),cv2.COLOR_GRAY2RGB).astype(np.int16)
                elif name in ("lips","lipSat") and amount<0:
                    layer=self.extra("_lipFade" if name=="lips" else "_lipDesat")
                    amount=-amount
                elif name=="flat" and healed is not None:
                    layer=self.flatten_after_repair(healed)
                else:
                    layer = self.layers[name] if name in BASIC or name in complexion.FACE_FINISH else self.extra(name)
                if name=="beard":
                    layer=cv2.addWeighted(layer,settings.get("beardStubble",100)*.01,
                                           self.extra("_beardBlue"),settings.get("beardBlue",100)*.01,0)
                if name in ("teeth","eyes","depth"):
                    layer = self.adjusted_layer(name, settings, layer)
                if name in complexion.TONE_CURVATURE and 0 < amount < 100:
                    layer = self.finish_tone(layer,name,amount)
                if name=="bags" and settings.get("keepEyeRoll",100):
                    if not hasattr(self,"eye_roll"):
                        self.eye_roll=np.zeros((self.h,self.w),np.float32)
                        for ids in EYES:
                            eye=self.points[ids]
                            cx,cy=eye.mean(axis=0)
                            a,b=eye[8]-eye[0]
                            length=max(2,np.hypot(a,b))
                            self.eye_roll+=self.ellipse(cx-.205*b,cy+.205*a,.44*length,.117*length,np.arctan2(b,a))
                    layer=np.rint(layer*(1-.0095*settings.get("keepEyeRoll",100)*self.eye_roll)[:,:,None]).astype(np.int16)
                if settings.get("beardGuard") and name in ("smooth","flat","even","shine","beard",*complexion.FACE_FINISH):
                    guard=1-self.beard_protection()*(.01*settings["beardGuard"])
                    layer=np.rint(layer*guard[:,:,None]).astype(np.int16)
                if settings.get("makeupGuard") and name in ("smooth","flat","shine","even","dodge","bags",*complexion.FACE_FINISH):
                    guard=1-self.cosmetics_protection()*(.0095*settings["makeupGuard"])
                    layer=np.rint(layer*guard[:,:,None]).astype(np.int16)
                if name=="smooth" and settings.get("flat"):
                    changed=cv2.cvtColor(layer.astype(np.float32),cv2.COLOR_RGB2GRAY)*(amount/3200)
                    healed=changed if healed is None else healed+changed
                cv2.addWeighted(delta, 1, layer, amount / 100, 0, dst=delta)
        if settings.get("crow") or settings.get("crowRight"):
            eye_wrinkles.add_layers(self, EYES, settings, delta, roi,
                                    repaired if preview is not None else None,
                                    protect[y0:y1, x0:x1] if protect is not None else None)
        if protect is not None:
            restore = cv2.resize(protect[y0:y1, x0:x1], (self.w, self.h))
            delta = np.rint(delta * (1 - restore[:, :, None] / 255)).astype(np.int16)
        # Add deltas in strips for large camera files. Avoid a full image of float RGB values.
        warp = bool(shape_weights(settings))
        # Measure missing high frequencies on the current scene so that
        # upstream body and backdrop edits survive the repair.
        if core is not None and (rw > self.w or rh > self.h or warp):
            reduced = cv2.resize(roi,(self.w,self.h),interpolation=cv2.INTER_AREA)
            if protect is not None:
                core = np.rint(core*(1-restore/np.float32(255))).astype(np.uint8)
        else:
            core = None
        if not warp and (rw * rh) < 3000000:
            correction = cv2.resize(delta, (rw, rh), interpolation=cv2.INTER_LINEAR)
            if preview is not None:
                cv2.add(correction,preview,dst=correction)
            if core is not None:
                reconcile_detail(correction,roi,cv2.resize(reduced,(rw,rh)),cv2.resize(core,(rw,rh)))
            cv2.addWeighted(roi, 1, correction, 1/32, 0, dst=roi, dtype=cv2.CV_8U)
            return
        source = roi.copy() if warp else roi
        if warp:
            field=limit_shape(self.combined_shape(settings),self.mesh.width)
            field=cv2.resize(field,(self.w,self.h),interpolation=cv2.INTER_CUBIC)
            field*=np.float32([self.w/self.mesh.w,self.h/self.mesh.h])
            if protect is not None:
                field*=1 - restore[:, :, None]/np.float32(255)
            if alignment is not None:alignment.add(self.rect,field)
        for yy in range(0, rh, 192):
            target = roi[yy:yy+192]
            my, mx = np.indices(target.shape[:2], np.float32)
            my += yy
            u, v = (mx + .5)*self.w/rw - .5, (my + .5)*self.h/rh - .5
            pixels = target
            if warp:
                offsets = cv2.remap(field, u, v, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
                u += offsets[:, :, 0]
                v += offsets[:, :, 1]
                mx += offsets[:, :, 0] * (rw / self.w)
                my += offsets[:, :, 1] * (rh / self.h)
                pixels = cv2.remap(source, mx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
            corrected = cv2.remap(delta, u, v, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            if preview is not None:
                layer = cv2.remap(preview,mx,my,cv2.INTER_CUBIC,borderMode=cv2.BORDER_REPLICATE)
                cv2.add(corrected,layer,dst=corrected)
            if core is not None:
                weight = cv2.remap(core, u, v, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
                if cv2.countNonZero(weight):
                    small = cv2.remap(reduced, u, v, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
                    reconcile_detail(corrected,pixels,small,weight)
            cv2.addWeighted(pixels, 1, corrected, 1/32, 0, dst=target, dtype=cv2.CV_8U)
