"""Adaptive sRGB editing. Compose tone, color, HSL and reference matching into one 3-D LUT."""
from functools import lru_cache
import json
from colorsys import hsv_to_rgb

import cv2
import numpy as np
from PIL import Image, ImageFilter
import camera as cameras
import chroma
import film
import response
import preset_io

from vision import fit, smoothstep, soften

# Exposure in stops, contrast, shadows, highlights, WB, tint, saturation, fade, shadow RGB, light RGB.
LOOKS = {
    "clean":  (.06, 6, 8, -7, -1, 1, 3, 0, (-1, 1, 2), (1, 0, -1)),
    "cream":  (.27, -12, 12, -20, 10, 4, -14, 5, (3, 1, 0), (3, 2, -4)),
    "jade":   (.06, 14, 6, -15, -6, -3, -12, 7, (-11, 9, 13), (8, 3, -5)),
    "film":   (-.08, 17, 0, -13, 21, 6, -10, 12, (3, 0, 9), (10, 3, -9)),
    "rose":   (.15, -3, 9, -9, 3, 18, -7, 4, (9, 0, 8), (6, -1, 1)),
    "sea":    (.13, 6, 10, -14, -20, 3, -3, 3, (-5, 4, 13), (1, 3, 6)),
    "amber":  (-.11, 24, -4, -22, 28, -3, 7, 5, (-3, 1, -5), (14, 3, -13)),
    "mono":   (.08, 25, -8, -10, 0, 0, -100, 3, (0, 0, 0), (0, 0, 0)),
}
HUE_CENTERS = [0, 31, 58, 119, 179, 222, 277, 331]
LUMA = np.array([.2126, .7152, .0722], np.float32)
LUT_SIZE = 33


def stats(image):
    small = fit(image, 380)
    rgb = small.reshape(-1, 3).astype(np.float32)
    y = rgb @ LUMA
    quantiles = np.percentile(y, [2, 10, 25, 50, 75, 90, 98])
    bright = rgb[(y > max(92, quantiles[4])) & (y < 242) & (np.ptp(rgb, axis=1) < 42)]
    balance = np.zeros(3)
    if len(bright) > len(y) * .012:
        neutral = np.median(bright, axis=0)
        balance = np.clip(neutral.mean() - neutral, -14, 14) * .57
    # Use a wider neutral candidate pool for an explicit white-balance request.
    candidates = rgb[(y >= quantiles[3]) & (y < 250) & (np.ptp(rgb, axis=1) < 78)]
    if len(candidates) < 20:
        candidates = rgb
    neutral = np.maximum(1, np.percentile(candidates, 85, axis=0))
    awb = np.clip((neutral @ LUMA) / neutral, .79, 1.27)
    lab = cv2.cvtColor(small.astype(np.float32) / 255, cv2.COLOR_RGB2Lab).reshape(-1, 3)
    avg = np.mean(lab, axis=0)
    std = np.maximum(1, lab.std(axis=0))
    return {"tone": quantiles.tolist(), "avg": avg.tolist(), "std": std.tolist(),
            "wb": balance.tolist(), "awb": awb.tolist()}


def analyze_tone(info, faces):
    black, _, _, median, _, _, white = info["tone"]
    spread = white - black
    # Keep deliberately dark and high-key scenes recognizable, backlit faces get their own fill.
    scene_ev = float(np.clip((117 - median) / 144, -.37, .58))
    if white > 244:
        scene_ev = min(scene_ev, .20)
    face_ev = 0
    if faces:
        face_mid = float(np.median([face.median for face in faces]))
        face_ev = float(np.clip((144 - face_mid) / 112, -.25, .48))
        scene_ev = .60 * scene_ev + .40 * face_ev
    if spread < 14:
        scene_ev *= .25
    return {
        "photo":cameras.estimate(info,faces),
        "ev": scene_ev, "contrast": float(np.clip((230-spread)*.12, 2, 14)),
        "shadows": float(np.clip((76-info["tone"][2])*.26 + 10*max(0, face_ev), 2, 22)),
        "highlights": -float(np.clip((white-193)*.41, 2, 25)),
        "wb": info["wb"],
    }


@lru_cache(maxsize=1)
def identity():
    coord = np.linspace(0, 1, LUT_SIZE, dtype=np.float32)
    b, g, r = np.meshgrid(coord, coord, coord, indexing="ij")
    return np.stack((r, g, b), axis=-1).reshape(-1, 1, 3)


# Per-sector widths in wide-gamut HSV. Sectors intentionally overlap.
# The cyan and green hue sliders cover a much larger arc than orange.
# centre, left and right widths, hue turn, saturation gain and neutral
# reference, shadow response, luminance gain and chroma exponent.
_SECTORS = (
    (  0,36,37,.310,1.25,.54,.65,2.63,.31),
    ( 32,32,22,.218,1.04,.82,.50,1.78,.12),
    ( 54,23,37,.245,1.14,.88,.67,1.88,.12),
    ( 89,43,88,.630,1.28,.92,.88,1.92,.10),
    (157,83,70,.517,1.26,.66,.90,2.10,.14),
    (221,58,56,.449,1.30,.23,.98,2.33,.15),
    (278,55,47,.410,1.25,.44,.81,2.31,.24),
    (320,48,40,.345,1.22,.52,.74,2.51,.28),
)


def hsl_adjust(rgb, channels):
    rgb=np.clip(np.asarray(rgb,dtype=np.float32),0,1)
    work=(rgb**2.2@response._TO_WIDE)**.625
    hue,sat,value=cv2.split(cv2.cvtColor(work,cv2.COLOR_RGB2HSV))
    rotate=np.zeros_like(hue)
    chroma_scale=np.zeros_like(hue)
    gray_mix=np.zeros_like(hue)
    brightness=np.zeros_like(hue)
    lift=np.zeros_like(hue)
    gate=smoothstep(.006,.075,sat)
    for i,(center,left,right,turn,strength,gray,power,gain,exp) in enumerate(_SECTORS):
        values=channels.get(str(i))
        if not values or not any(values):continue
        d=(hue-center+180)%360-180
        weight=gate*(1-smoothstep(0,1,np.abs(d)/np.where(d<0,np.float32(left),np.float32(right))))
        dh,ds,dl=values
        if i==1:
            # Saturated oranges and shadowed skin respond more strongly
            # to lightness than pastel highlights.
            deep=smoothstep(.29,.55,sat)*(1-smoothstep(.50,.88,value))
            gain=gain*(1+deep*1.15)
            if dl>0:lift+=weight*(dl*.01*gain)*sat**exp*deep*.165
            gray=gray+.19*deep
            strength=strength*(1+deep*.61)
        elif i==0:
            deep=smoothstep(.65,.84,sat)*(1-smoothstep(.19,.65,value))
            gray=gray+.49*deep
            gain=gain*(1+deep*.77)
            turn=turn*(1-.55*deep)
        if dh:rotate+=weight*(dh*turn)
        if ds:
            change=weight*(ds*.01*strength)*value**power
            chroma_scale+=change
            gray_mix+=change*gray
        if dl:
            brightness+=weight*(dl*.01*gain)*sat**exp
    if rotate.any():
        rotated=cv2.cvtColor(cv2.merge(((hue+rotate)%360,sat,value)),cv2.COLOR_HSV2RGB)
        delta=rotated-work
        work=rotated+(.14+.075*smoothstep(.63,.84,sat))[...,None]*(delta@response._Y)[...,None]
    if chroma_scale.any():
        y=work@response._Y
        work+=(work-value[...,None])*chroma_scale[...,None]+((value-y)*gray_mix)[...,None]
    if brightness.any():
        # Measured lightness fades near both endpoints. The upper limit
        # is per channel to avoid turning a saturated blue patch white.
        light=(brightness*value)[...,None]
        source=light*work+(lift*value)[...,None]*(value[...,None]-work)
        work=work+source*(1-work)
    work=np.maximum(0,work)
    display=np.clip(work**1.6@response._TO_DISPLAY,0,1)**(1/2.2)
    # Protect nearly clipped channels at the dark end of the gamut.
    guard=(1-smoothstep(.01,.14,rgb))*(smoothstep(.74,.835,sat)*(1-smoothstep(.14,.44,value)))[...,None]
    return display-np.minimum(np.maximum(0,display-rgb),.062)*guard*.83


def reference_transfer(rgb, src, ref, strength):
    # Compress the statistics of strongly dissimilar scenes to avoid posterization and casts.
    lab = cv2.cvtColor(np.clip(rgb, 0, 1), cv2.COLOR_RGB2Lab)
    mean = np.array(src["avg"], np.float32)
    shift = np.clip(np.array(ref["avg"], np.float32) - mean, [-13,-10,-12], [13,10,12])
    stretch = np.clip(np.array(ref["std"], np.float32) / np.maximum(1, src["std"]), .68, 1.42)
    proposed = (lab - mean) * stretch + mean + shift
    origin = np.array(src["tone"], np.float32)
    target = np.array(ref["tone"], np.float32)
    y = rgb @ LUMA
    # Monotone seven-anchor tonal mapping plus Lab chroma transfer.
    if np.ptp(origin) > 16:
        t = np.interp(y * 255, np.r_[0, origin, 255], np.r_[0, target, 255])
        proposed[:, :, 0] += np.clip(t - y*255, -44, 44) * .13
    mapped = cv2.cvtColor(proposed.astype(np.float32), cv2.COLOR_Lab2RGB)
    return rgb + (mapped - rgb) * strength


def tone_controls(rgb, p):
    """Compose levels, parametric luminance and the editor’s point curves."""
    levels = p.get("levels") or {}
    curves = p.get("curves") or {}
    for channel in ("rgb", "r", "g", "b"):
        data = levels.get(channel) or {}
        if not data:
            continue
        pixels = rgb if channel == "rgb" else rgb[:, :, "rgb".index(channel)]
        lo = data.get("black", 0)
        hi = max(lo+1, data.get("white", 255))
        gamma = np.clip(data.get("gamma", 100)/100, .1, 3)
        pixels[:] = np.clip((pixels * 255 - lo) / (hi-lo), 0, 1) ** (1/gamma)
    if p.get("paramCurve"):
        weights = p["paramCurve"]
        lum = np.clip(rgb @ LUMA, 0, 1)
        offset = np.zeros_like(lum)
        limits=[0.,*[n*.01 for n in p.get("curveRanges") or [25,50,75]],1.]
        for i in range(4):
            lo,hi=limits[3-i:5-i]
            center=.5*(lo+hi)
            window = 1-smoothstep(.015,max(.05,1.34*(hi-lo)),np.abs(lum-center))
            offset += window * (.00152 * weights.get(str(i), 0))
        rgb += (offset * np.minimum(1, 8*lum*(1-lum)))[:, :, None]
    return response.rgb_curves(rgb, curves) if curves else rgb


def color_wheels(rgb,wheels):
    """Apply per-channel shadows, midtone and highlight weights in wide RGB."""
    work=(np.clip(rgb,0,1)**2.16@response._TO_WIDE)**(1/1.88)
    lum=(work@response._Y)[...,None]
    balance=wheels.get("balance",0)*.0025
    span=.21+(wheels.get("blend",50)-50)*.002
    adj=np.zeros_like(work)
    for zone in ("shadow","high","mid","all"):
        controls=wheels.get(zone) or {}
        sat=controls.get("s",0)
        light=controls.get("l",0)
        if not (sat or light):continue
        tint=np.array(hsv_to_rgb((controls.get("h",0)%360)/360,1,1),np.float32)
        if zone=="mid":
            pos=work+.22*(work-lum)
            mask=np.exp(-.5*((pos-.48+balance)/span)**2)
            bias=(tint-.5)*np.array([.55,.31,.50],np.float32)
        elif zone=="shadow":
            pos=np.clip(work+.07*(lum-work)+balance,0,1)
            mask=(1-pos)**(.40+.313/span)*(.5+pos)**(-.79)
            bias=tint*.57-.08
        elif zone=="high":
            pos=np.clip(work+.09*(work-lum)+balance,0,1)
            mask=pos**(.6+.51/span)*(1.5-pos)**.29
            bias=tint*1.71-.66
        else:
            mask=1
            bias=(tint-.5)*.68
        adj+=mask*(bias*(sat/255)+.0021*light)
    work=np.clip(work+4*work*(1-work)*adj,0,1)
    display=np.clip(work**1.88@response._TO_DISPLAY,0,1)**(1/2.16)
    # In dark saturated cloth, mixing in wide RGB lifts the two nearly
    # clipped channels too far. Keep neutrals and skin outside the guard.
    value=rgb.max(axis=-1)
    second=rgb.sum(axis=-1)-value-rgb.min(axis=-1)
    weight=(1-smoothstep(.035,.21,second))*smoothstep(.04,.26,value-second)
    weight*=1-smoothstep(.43,.96,value)
    return display-(display-rgb)*(.78*weight)[...,None]*(1-smoothstep(.01,.15,rgb))


CAMERA_RESPONSE=cameras.DEFAULTS


def camera_response(rgb,code,amount,*,exposure=0.):
    return cameras.apply(rgb,code,amount,preset_io.interp,exposure=exposure)


def lut(params, info, auto, size=LUT_SIZE, range_only=False, *, local=False):
    p = params
    base = identity()
    camera=p.get("cameraLook")
    rgb = base.copy()
    strength = p.get("strength", 100) / 100
    style = p.get("style", "none")
    look = LOOKS.get(style)
    if look is None:
        strength, look = 0, LOOKS["clean"]
    ev, contrast, shade, high, temp, tint, sat, fade, shadow_rgb, high_rgb = look
    smart = p.get("auto", 0) / 100
    # Linked camera controls already display the metered value. Re-adding
    # an automatic correction here would apply both exposure and WB twice.
    resolved=camera and p.get("cameraAuto")
    correction=0 if resolved else p.get("autoExposure",0)*.01
    exposure = p.get("exposure", 0)/100 + max(smart,correction)*auto["ev"] + ev*strength
    c = (p.get("contrast", 0) + contrast*strength + smart*auto["contrast"]) / 100
    shadows = (p.get("shadows", 0) + shade*strength + smart*auto["shadows"]) / 100
    highlights = (p.get("highlights", 0) + high*strength + smart*auto["highlights"]) / 100
    warmth = (p.get("warmth", 0) + temp*strength) / 100
    magenta = (p.get("tint", 0) + tint*strength) / 100
    saturation = p.get("saturation", 0) / 100
    vibrant = (p.get("vibrance", 0) + smart*8) / 100
    balance = np.array(auto["wb"], np.float32) * (smart / 255)
    if p.get("wbSample"):
        sample = np.maximum(12, np.array(p["wbSample"], np.float32))
        rgb *= np.clip((sample @ LUMA) / sample, .55, 1.85)
        balance *= 0
    elif p.get("awb") and not resolved:
        amount=1. if p["awb"] is True else p["awb"]*.01
        rgb *= 1+amount*(np.array(info.get("awb", [1,1,1]), np.float32)-1)
        balance *= 0
    if smart:rgb *= (1 + balance * 1.25)
    if p.get("calibration"):
        rgb = chroma.calibrate(rgb,p["calibration"])
    rgb=response.develop(rgb, exposure, warmth, magenta, c, p.get("brightness",0)*.01,
                         highlights, shadows, p.get("whites",0)*.01, p.get("blacks",0)*.01,local=local)
    rgb=response.intensity(rgb,saturation,vibrant)
    if camera:rgb=camera_response(rgb,camera,p.get("cameraAmount",100),exposure=exposure)
    out = np.clip((rgb @ LUMA)[:, :, None],0,1)
    mids = 4*out*(1-out)
    haze = p.get("dehaze", 0)/100
    if haze:
        dark = float(np.clip(info["tone"][1]/255, .07, .36))
        rgb += haze * (.54 * dark * (out-1) + .15*(out-.5)*mids)
        out = np.clip((rgb @ LUMA)[:, :, None],0,1)
    rgb += ((1-out)**2 * np.array(shadow_rgb, np.float32) + out**2 * np.array(high_rgb, np.float32)) * (strength / 255)
    rgb += fade * strength / 255 * (1 - np.clip(out, 0, 1))**2
    if haze:
        rgb += (rgb-out) * (.35*haze)
    if p.get("sunset"):
        rgb += ((.18 + .82*mids) * np.array([.16, .026, -.148], np.float32)
                + (1-out)**2 * np.array([.05, -.01, .08], np.float32)) * (p["sunset"]/100)
    if p.get("levels") or p.get("curves") or p.get("paramCurve"):
        rgb = tone_controls(rgb, p)
    if p.get("hsl"):
        rgb = hsl_adjust(rgb, p["hsl"])
    if range_only:
        # Use the same 33³ nodes and interpolation as the real hue adjustment.
        weights=chroma.range_weights(chroma.hsv(rgb),p.get("colorEditor") or {})
        return ImageFilter.Color3DLUT(size,np.repeat(weights.reshape(-1),3).astype(np.float32))
    if p.get("colorEditor"):
        rgb = chroma.shift_color(rgb,p["colorEditor"])
    if p.get("selective"):
        rgb = chroma.selective(rgb,p["selective"])
    if p.get("grade"):
        rgb = color_wheels(rgb, p["grade"])
    if p.get("reference") and p.get("match", 0):
        rgb = reference_transfer(rgb, info, p["reference"], p["match"]/100)
    if sat and strength:
        gray=(rgb@LUMA)[...,None]
        rgb=gray+(rgb-gray)*max(0,1+sat*strength*.01)
    if p.get("fade"):
        rgb += (.19 - .30*rgb) * (p["fade"]/100)
    model=film.library().get(style)
    if model:
        rgb=film.apply(rgb,model,p.get("strength",100)/100)
    if style=="cube" and p.get("cube"):
        cube=preset_io.read_cube(p["cube"])
        rgb+=(preset_io.interp(cube,rgb)-rgb)*(p.get("strength",100)/100)
    table = np.clip(rgb, 0, 1).reshape(-1).astype(np.float32)
    return ImageFilter.Color3DLUT(size, table)


def range_coverage(image,params,info,auto,*,local=False):
    table=lut(params,info,auto,range_only=True,local=local)
    coverage=Image.fromarray(image).filter(table).getchannel(0)
    return np.asarray(coverage,dtype=np.float32)/255


@lru_cache(maxsize=24)
def _reusable_lut(signature):
    controls,info,auto,local=json.loads(signature)
    return lut(controls,info,auto,local=local)


def grade(image, params, info, auto, *, local=False):
    keys = ("auto","autoExposure","exposure","contrast","shadows","highlights","whites","blacks",
            "warmth","tint","saturation","vibrance","hsl","match","brightness","dehaze",
            "sunset","grade","awb","wbSample","curves","levels","paramCurve","fade",
            "colorEditor","selective","calibration")
    style=params.get("style")
    has_style=(style in LOOKS or style in film.library() or style=="cube") and params.get("strength",100)
    has_camera=params.get("cameraLook") in CAMERA_RESPONSE and params.get("cameraAmount",100)
    if not has_camera and not has_style and not any(params.get(k) for k in keys):
        return image
    # Ignore unrelated portrait and layer metadata. Adjacent preview sizes,
    # unchanged semantic layers and exports can reuse identical colour maps.
    used=(*keys,"style","strength","cube","reference","cameraLook","cameraAmount","cameraAuto","curveRanges")
    controls={key:params[key] for key in used if key in params}
    signature=json.dumps((controls,info,auto,local),separators=(",",":"),sort_keys=True)
    table = _reusable_lut(signature)
    h, w = image.shape[:2]
    # Pillow's C implementation interpolates 16-bit LUT entries in RGB order.
    for start in range(0, h, max(96, 1600000 // w)):
        section = image[start:start+max(96, 1600000 // w)]
        section[:] = np.asarray(Image.fromarray(section).filter(table))
    return image


def _reduce_noise(image, luma, chroma, detail=50):
    """Filter overlapping tiles. Work from a fixed source so adjacent tiles agree."""
    h, w = image.shape[:2]
    src = image.copy()
    radius = int(np.clip(round(max(h,w)*.0017), 2, 7))
    pad = radius * 4 + 4
    for start in range(0, h, 196):
        y0 = max(0, start-pad)
        tile = src[y0:start+196+pad]
        yuv = cv2.cvtColor(tile, cv2.COLOR_RGB2YCrCb)
        if luma:
            plane = yuv[:, :, 0]
            # Higher detail protects lower-contrast edges from averaging.
            sigma=(7 + luma*.30)*(1.0+.012*(50-detail))
            filtered = cv2.bilateralFilter(plane, radius*2+1, max(1,sigma), radius)
            yuv[:, :, 0] = cv2.addWeighted(plane, 1-luma*.01, filtered, luma*.01, 0)
        if chroma:
            uv = yuv[:, :, 1:]
            blurred = cv2.GaussianBlur(uv, (0,0), radius*.75)
            yuv[:, :, 1:] = cv2.addWeighted(uv, 1-chroma*.01, blurred, chroma*.01, 0)
        out = cv2.cvtColor(yuv[start-y0:start-y0+196], cv2.COLOR_YCrCb2RGB)
        # Avoid a visible color-space roundtrip for very small strengths.
        amount = min(1, (luma+chroma)*.08)
        image[start:start+len(out)] = cv2.addWeighted(
            src[start:start+len(out)], 1-amount, out, amount, 0)


def finish(image, p):
    h, w = image.shape[:2]
    clarity, sharp = p.get("clarity", 0), p.get("sharp", 0)
    grain, vignette = p.get("grain", 0), p.get("vignette", 0)
    texture, glow = p.get("texture", 0), p.get("glow", 0)
    if p.get("denoise") or p.get("colorDenoise"):
        _reduce_noise(image, p.get("denoise", 0), p.get("colorDenoise", 0),p.get("denoiseDetail",50))
    if not (clarity or sharp or grain or vignette or texture or glow):
        return image
    if clarity or sharp or texture or glow:
        gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
        radius = min(96, max(2, round(max(w,h) * .008)))
        coarse = cv2.blur(gray, (2*radius+1, 2*radius+1)) if clarity else None
        fine = soften(gray, max(.7, min(2, max(w,h) * .00052))) if sharp or texture else None
        medium = soften(gray, max(1.6, min(7, max(w,h)*.002))) if texture else None
        bloom = soften(cv2.subtract(gray, 90), max(2, max(w,h)*.014)) if glow else None
    if grain:
        # Seed per image rather than per strip. A continuous, reduced field
        # avoids tile boundaries in coarse grain while bounding memory.
        noise=np.random.default_rng(29)
        step=1.12+.055*p.get("grainSize",10)
        texture_map=noise.standard_normal((max(2,round(h/step)),max(2,round(w/step))),dtype=np.float32)
        grain_sharp=p.get("grainSharp",15)*.01
        grain_color=0 if p.get("cameraLook")==9 and p.get("cameraAmount",100)>=100 else p.get("grainColor",10)*.01
    for start in range(0, h, 160):
        section = image[start:start+160]
        end = start + len(section)
        out = section.astype(np.float32)
        if clarity or sharp or texture or glow:
            y = gray[start:end].astype(np.float32)
            if clarity:
                out += np.clip(y - coarse[start:end], -36, 36)[:, :, None] * (clarity * .009)
            if sharp:
                out += np.clip(y - fine[start:end], -20, 20)[:, :, None] * (sharp * .017)
            if texture:
                detail = fine[start:end].astype(np.float32) - medium[start:end]
                out += np.clip(detail, -20, 20)[:, :, None] * (texture * .0125)
            if glow:
                out += np.maximum(255-out, 0) * bloom[start:end, :, None] * (glow * .000047)
        if vignette:
            yy=(np.arange(start,end,dtype=np.float32)+.5)*(2/h)-1
            xx=(np.arange(w,dtype=np.float32)+.5)*(2/w)-1
            strength=response.lens_falloff(xx**2,yy[:,None]**2,vignette,p.get("vignetteMid",50))
            response.vignette(out,strength)
        if grain:
            lum=np.clip((out@LUMA)/255,0,1)
            amp=response.grain_envelope(lum,grain,p.get("grainShadow",30),
                                        p.get("grainMid",50),p.get("grainHigh",15))
            offset=np.arange(start,end,dtype=np.float32)[:,None]
            map_x=np.broadcast_to((np.arange(w,dtype=np.float32)+.5)*texture_map.shape[1]/w-.5,lum.shape)
            map_y=np.broadcast_to((offset+.5)*texture_map.shape[0]/h-.5,lum.shape)
            coarse_noise=cv2.remap(texture_map,map_x,map_y,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT)
            fine_noise=noise.standard_normal(lum.shape,dtype=np.float32)
            mono=coarse_noise*1.38*(1-grain_sharp)+fine_noise*grain_sharp
            if grain_color:
                chroma_noise=noise.standard_normal(out.shape,dtype=np.float32)
                mono=mono[:,:,None]*(1-.35*grain_color)+chroma_noise*grain_color
            else:mono=mono[:,:,None]
            out+=mono*amp[:,:,None]
        section[:] = np.clip(out+.5, 0, 255).astype(np.uint8)
    return image


POST_FIELDS = ("postExposure","postContrast","postWarmth","postTint","postSaturation","postFade",
               "postShadows","postHighlights","postWhites","postBlacks","postVibrance")
POST_FINE = ("curves","levels","paramCurve","curveRanges","hsl","grade")


def post_values(p):
    # The final pass takes no camera look, preset filter or AI meter from
    # the earlier stage. Its controls are independent even for the same mask.
    values = {k[4].lower()+k[5:]: p[k] for k in POST_FIELDS if p.get(k)}
    fine = p.get("postFine") or {}
    values.update({k:fine[k] for k in POST_FINE if fine.get(k)})
    return values


def post(image, p, info, auto):
    return grade(image, post_values(p), info, auto)


def post_region(image, values, weights, info, auto):
    """Apply the final LUT within a projected mask without copying a full export."""
    for start in range(0,len(image),192):
        dst=image[start:start+192]
        amount=weights[start:start+len(dst)]
        if not amount.any():
            continue
        adjusted=grade(dst.copy(),values,info,auto)
        delta=adjusted.astype(np.float32)-dst
        dst[:]=np.clip(dst+delta*amount[:,:,None]+.5,0,255).astype(np.uint8)
