"""Procedural sky assets and local, mask-aware sky replacement."""
from functools import lru_cache
import re

import cv2
import numpy as np

from vision import fit, smoothstep, soften


COUNTS = {"blue":30, "bright":20, "sunset":35, "night":11}
LEGACY = {"blue":"blue-25", "sunset":"sunset-29", "night":"night-10"}
PALETTES = {
    "blue": [("1666ac","acd6ed","fff9eb"), ("4f96d3","c5dde9","ffd7c6"),
             ("477fb4","b4cdde","fff9d9"), ("197bbb","91cefa","fffdf5"),
             ("648bc8","ccd9f3","fdd3c9"), ("14548f","afcfef","fff0d8")],
    "bright": [("4ba0dc","b8e2f9","fffdf0"), ("74acde","cfeaff","fff9e8"),
               ("3b98d6","b8e1fa","ffffff"), ("5990d3","c5def8","ffecda")],
    "sunset": [("4a5d97","e1918a","ffca76"), ("5b5fbb","ed999d","ffb26e"),
               ("40367b","df6b7b","ffb87c"), ("8071ae","f6acaa","ffe8af"),
               ("385183","e28163","ffae3e"), ("404f75","d3acac","fed2a4")],
    "night": [("030b27","1d3866","61779b"), ("0a1930","244059","ddb69d"),
              ("060927","2e2859","b2798e"), ("051530","0c486b","80c0c1")],
}


def identify(key):
    if not isinstance(key,str):
        return None
    match = re.fullmatch(r"(blue|bright|sunset|night)-([1-9][0-9]?)", LEGACY.get(key,key))
    if match and int(match[2]) <= COUNTS[match[1]]:
        return match[1], int(match[2])


def _clouds(seed, w, h, streak):
    """Fractal noise in projected sky coordinates."""
    rng = np.random.default_rng(seed)
    y, x = np.indices((h,w), np.float32)
    y /= h
    x = (x/w - .5) * (.7 + .52*y) + .5
    y = np.expm1(y*1.38) / np.expm1(np.float32(1.38))
    field = np.zeros_like(x)
    for i, freq in enumerate((4,8,16,32,64,128,256)):
        a, b = freq + 3, round(freq*streak) + 3
        noise = rng.standard_normal((b,a), dtype=np.float32)
        field += (.57**i) * cv2.remap(noise, 1+x*(a-3), 1+y*(b-3),
                                        cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT_101)
    return field


@lru_cache(maxsize=4)
def generate(key, width=1536):
    family, number = identify(key)
    seed = 917 * (1+list(COUNTS).index(family)) + number*17
    rng = np.random.default_rng(seed)
    w, h = width, round(width*.6875)
    palette = PALETTES[family]
    top, mid, horizon = [np.float32(list(bytes.fromhex(c))) for c in palette[(number-1)%len(palette)]]
    x = np.linspace(0,1,w,dtype=np.float32)[None,:]
    y = np.linspace(0,1,h,dtype=np.float32)[:,None]
    base = top + (mid-top) * np.power(y, .88)[...,None]
    base += (horizon-mid)*smoothstep(.28,1.,y)[...,None]
    warm, night = family=="sunset", family=="night"
    cx = float(rng.uniform(.06,.94))
    glow = np.exp(-((x-cx)**2/.17 + (y-.78)**2/.16))
    base = base + glow[...,None] * np.float32([30,19,6] if warm else [10,10,9])
    field = _clouds(seed,w,h,2.85 if warm or number%3==2 else 1.25)
    if night:
        band = np.exp(-((x-.4-.44*(y-.45))/.15)**2)
        base += (band*np.maximum(.12,field*.3+.38))[...,None]*np.float32([31,29,46])
        stars = np.zeros((h,w),np.float32)
        # A thumbnail should not have thousands of stars in just a few pixels.
        n = max(60,round((1400+number*97)*min(1.,(w/1536)**1.36)))
        u,v = rng.integers(w,size=n),rng.integers(h,size=n)
        stars[v,u] = (rng.random(n)**3*210+20)*(1-v/h)**.7
        base += (stars+.65*soften(stars,max(.55,w*.0011)))[...,None]
    else:
        threshold = (.45,.72,1.25,.25,.83,.62)[(number-1)%6]
        cloud = smoothstep(threshold-.42,threshold+1.08,field)*(1-smoothstep(.70,1.,y))
        relief = np.clip(field-soften(field,max(1.,w*.013)), -1, 1)
        tint = np.float32([244,153,133] if warm else [246,249,253])
        light = tint + relief[...,None]*28 - np.clip((field-1.2)*16,0,45)[...,None]
        if warm:
            light += (y-.47)[...,None]*np.float32([71,66,15])
            base += np.exp(-((x-cx)**2+(y-.77)**2)/.007)[...,None]*np.float32([45,35,17])
        base += (light-base)*cloud[...,None]
    return np.clip(base+.5,0,255).astype(np.uint8)


@lru_cache(maxsize=100)
def thumbnail(key):
    from photos import preview_url
    return preview_url(generate(key,192), 150, 91)


def tiles(keys):
    if not isinstance(keys,list) or len(keys)>36 or any(not identify(k) for k in keys):
        raise ValueError("天空素材编号无效")
    return {k:thumbnail(k) for k in keys}


def _window(mask):
    """Frame the visible sky, ignoring tiny isolated islands of uncertainty."""
    h,w=mask.shape
    def bounds(axis,n):
        mass=np.cumsum(np.sum(mask,axis=axis),dtype=np.float64)
        lo,hi=np.searchsorted(mass,mass[-1]*np.array([.001,.999]))
        return max(0.,lo/n-.014),min(1.,(hi+1)/n+.014)
    left,right=bounds(0,w)
    top,bottom=bounds(1,h)
    return left,top,right,bottom


def _adjust(source, alpha, shape, p, window=(0.,0.,1.,1.)):
    h,w = shape[:2]
    size = min(1., 1920/max(h,w))
    w,h = max(1,round(w*size)),max(1,round(h*size))
    ih,iw = source.shape[:2]
    left,top,right,bottom=window
    vw,vh=max(.23,right-left)*w,max(.12,bottom-top)*h
    angle = np.radians(p.get("skyAngle",0)+90*p.get("skyTurn",0))
    c,s = np.cos(angle),np.sin(angle)
    extent_x,extent_y=abs(c)*vw+abs(s)*vh,abs(s)*vw+abs(c)*vh
    scale = max(extent_x/iw,extent_y/ih)*1.06
    flipx = -1 if p.get("skyMirror") else 1
    flipy = -1 if p.get("skyFlip") else 1
    m = np.array([[c*flipx,-s*flipy],[s*flipx,c*flipy]])*scale
    # Keep sunset light near the visible ridge. In a portrait the horizon
    # may be merely a sliver over one shoulder, far from the frame centre.
    center = np.array([(w-1)*.5*(left+right)+vw*p.get("skyX",0)*.0038,
                       (h-1)*.5*(top+bottom)+max(vh,.32*h)*p.get("skyPosition",0)*.0038])
    anchor=.5+max(0.,.32-.43*extent_y/(ih*scale))
    affine = np.column_stack((m,center-m@np.array([(iw-1)*.5,(ih-1)*anchor])))
    def warp(a):
        return cv2.warpAffine(a,affine,(w,h),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT_101)
    sky=warp(source).astype(np.float32)
    if p.get("skySat"):
        y=cv2.cvtColor(sky,cv2.COLOR_RGB2GRAY)
        sky+=(sky-y[...,None])*(p["skySat"]*.01)
    sky+=np.float32([.36,.035,-.40])*p.get("skyTemp",0)
    sky+=np.float32([.18,-.33,.17])*p.get("skyTint",0)
    light=p.get("skyLight",0)
    sky+=(255-sky if light>=0 else sky)*(light*.008)
    if p.get("skyBlur"):
        sky=soften(sky,max(.45,p["skyBlur"]*.00015*max(w,h)))
    return np.clip(sky+.5,0,255).astype(np.uint8),warp(alpha) if alpha is not None else None


TRANSFORM_KEYS=("skyAngle","skyTurn","skyX","skyPosition","skyMirror","skyFlip",
                "skyTemp","skyTint","skyLight","skySat","skyBlur")


@lru_cache(maxsize=3)
def _positioned(key,shape,window,values):
    # Only generated images are cached. Never retain user-selected assets.
    return _adjust(generate(key),None,shape,dict(zip(TRANSFORM_KEYS,values)),window)[0]


def _match(image,weight,avg,amount):
    """Transfer sky chroma while respecting the luminance of the scene."""
    import regions
    offset=avg-avg@np.float32([.299,.587,.114])
    offset=np.clip(offset,-70,70)*(.005*amount)
    for start in range(0,len(image),192):
        part=image[start:start+192]
        a=regions.slice_at(weight,image.shape,start,len(part))
        rgb=part.astype(np.float32)
        rgb+=a[...,None]*offset*(.28+rgb*(255-rgb)/23000)
        part[:]=np.clip(rgb+.5,0,255).astype(np.uint8)


def apply(image, doc, p, faces):
    import regions, selections
    key=p.get("sky")
    strength=p.get("skyOpacity",85 if key in LEGACY else 100)*.01
    if not key or not strength:
        return
    mask=regions.aligned(regions.sky_mask(doc),faces)
    if not np.any(mask>.035):
        return
    window=_window(mask)
    if identify(key):
        values=tuple(p.get(k,0) for k in TRANSFORM_KEYS)
        sky,a=_positioned(key,image.shape[:2],window,values),None
    else:
        source,a,_=regions.external(key,2304)
        sky,a=_adjust(source,a,image.shape,p,window)
    size=mask.shape[1::-1]
    if p.get("skyEdge"):
        mask=soften(mask,max(.45,min(size)*p["skyEdge"]*.00016))
    if p.get("skyFade"):
        rows=np.where(mask.max(axis=1)>.08)[0]
        if rows.size:
            ramp=smoothstep(rows[0],max(rows[0]+1,rows[-1]),np.arange(len(mask),dtype=np.float32))
            mask=mask*(1-ramp[:,None]*(p["skyFade"]*.01))
    if a is not None:
        mask=mask*(regions.resized(a,size)/np.float32(255))
        if not np.any(mask>.01):return
    if p.get("skyScene") or p.get("skyPerson") or p.get("skyEdge"):
        subject=regions.resized(regions.aligned(regions.matte(doc),faces),size)
        mask=mask*(1-smoothstep(.2,.94,subject))
        if p.get("skyScene") or p.get("skyPerson"):
            visible=np.uint8(regions.resized(mask,sky.shape[1::-1])>.03)
            avg=np.float32(cv2.mean(sky,mask=visible)[:3])
        if p.get("skyScene"):
            _match(image,(1-subject)*(1-mask),avg,p["skyScene"]*strength)
        if p.get("skyPerson"):
            _match(image,subject,avg,p["skyPerson"]*strength)
    regions.composite(image,sky,mask,strength)
    reflection,blur=p.get("skyReflect",0),p.get("skyWaterBlur",0)
    if reflection or blur:
        water=regions.aligned(selections.selection(doc,"water"),faces)
        if not np.any(water>.08):
            return
        if reflection:
            left,top,right,bottom=window
            h,w=sky.shape[:2]
            # Reflect the visible crop rather than mirrored padding. Start
            # with the horizon at the top of the water and soften with depth.
            x,y=int(left*w),int(top*h)
            crop=sky[y:max(y+1,round(bottom*h)),x:max(x+1,round(right*w))]
            wet=np.flatnonzero(water.max(axis=1)>.08)
            y0=round(wet[0]/len(water)*h)
            y1=round((wet[-1]+1)/len(water)*h)
            view=cv2.resize(cv2.flip(crop,0),(w,max(1,y1-y0)))
            view=cv2.copyMakeBorder(view,y0,max(0,h-y0-len(view)),0,0,cv2.BORDER_REPLICATE)[:h]
            view=soften(view,max(.6,w*.0012))
            if reflection<0:
                view=cv2.convertScaleAbs(view,alpha=.42)
            regions.composite(image,view,water,abs(reflection)*.0065*strength)
        if blur:
            water_view=fit(image,1440)
            regions.composite(image,soften(water_view,max(.6,blur*max(water_view.shape)*.00012)),water,
                              min(1.,blur*.05)*strength)
