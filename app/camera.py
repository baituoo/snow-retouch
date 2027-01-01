"""Numbered camera simulations, independent of manual filters.

Each model is a smooth displacement field fitted on an RGB target.
Keep measurable panel values separate so the user can still change them.
"""
from functools import lru_cache
from pathlib import Path
import json
import numpy as np

ROOT=Path(__file__).resolve().parent
DEFAULTS={int(k):v for k,v in json.loads((ROOT/"camera_controls.json").read_bytes()).items()}


def linked(number, level):
    settings=DEFAULTS.get(number,{}).copy()
    if "grain" in settings:
        settings["grain"]=int(settings["grain"]*min(100,max(0,level))*.01+.5)
    return settings


def basis(axis,n):
    """Uniform cubic B-spline basis with linearly extended boundary knots."""
    x=np.asarray(axis).reshape(-1,1)*(n-1)
    dist=np.abs(x-np.arange(-1,n+1,dtype=x.dtype))
    w=np.where(dist<1,(4-6*dist**2+3*dist**3)/6,np.maximum(0,2-dist)**3/6)
    w[:,1]+=2*w[:,0]
    w[:,2]-=w[:,0]
    w[:,-2]+=2*w[:,-1]
    w[:,-3]-=w[:,-1]
    return w[:,1:-1]


@lru_cache(maxsize=16)
def table(code,size=33):
    with np.load(ROOT/"camera_response.npz",allow_pickle=False) as model:
        coeffs=model[str(code)].astype(np.float32)/(32*255)
    if coeffs.ndim!=4 or coeffs.shape[1:]!=(len(coeffs),len(coeffs),3):
        raise ValueError("相机模拟数据不完整")
    w=basis(np.linspace(0,1,size,dtype=np.float32),len(coeffs))
    # Contract B, G, R in sequence. The render LUT is red-fastest.
    for i in range(3):
        coeffs=np.moveaxis(np.tensordot(w,coeffs,axes=(1,i)),0,i)
    return np.ascontiguousarray(coeffs)


def nc_warm_response(rgb, exposure):
    """Small exposure-dependent residual of the NC chart fit, in display RGB.

    The chart was measured at -0.1 EV. In the two positive-EV, colour-only
    comparisons the largest shortfall is in midtone oranges. The correction
    fades out on neutrals, yellows, deep reds, shadows and highlights.
    """
    def ramp(x):
        t=np.clip(x,0,1)
        return t*t*(3-2*t)
    r,g,b=np.moveaxis(rgb,-1,0)
    orange=ramp(((r-g)-.55*(g-b)-.016)/.105)*ramp((g-b)/.062)
    band=orange*(1-ramp((r-b-.35)/.28))*(4*r*(1-r))
    gain=np.float32(min(1.,max(0.,exposure/.60))/255)
    return (band*gain)[...,None]*np.array([8.,1.2,4.],np.float32)


def apply(rgb,code,amount,interpolate,*,exposure=0.):
    if code not in DEFAULTS or amount<=0:return rgb
    level=min(200,amount)*.01
    delta=interpolate(table(code),rgb)
    if code==2 and exposure>0:
        delta=delta+nc_warm_response(rgb,exposure)
    if code==9:
        gray=(rgb+delta).mean(axis=-1,keepdims=True)
        out=rgb+(gray-rgb)*min(1,level)
        if level>1:out+=(gray-.5)*(.32*(level-1))
    else:
        out=rgb+delta*level
    return np.clip(out,0,1)



def estimate(info,faces):
    """Local, bounded metering. A saved auto flag is not an exposure offset."""
    black,_,_,mid,_,_,white=info['tone']
    if faces:
        skin=float(np.median([f.median for f in faces]))
        # Let face luminance dominate, with highlight headroom as a guard.
        ev=.535+.005*(145-skin)+.0015*(212-white)
        ev-=max(0,white-242)*.019
    else:
        ev=(121-mid)*.005+(213-white)*.0015
    if white-black<14:ev*=.2
    _,a,b=info.get("avg",(0,0,0))
    cast=np.clip(np.array(info.get("awb",(1,1,1)),np.float32)-1,-.25,.25)
    warm=.55*(4-.39*b)+.45*(1+13*(cast[0]-cast[2]))
    # Limit the influence of warm foreground casts on low-key shots.
    if faces:warm+=float(np.clip((mid-141)*.014,-.55,.2))
    tint=-.24*a-4*cast[1]
    if not faces:
        warm=.5*warm
        tint=.5*tint
    return {"warmth":round(float(np.clip(warm,-12,12))),
            "tint":round(float(np.clip(tint,-9,9))),
            "exposure":5*round(float(np.clip(ev,-.65,1.25))*20)}


def controls(params,doc=None):
    code=params.get("cameraLook")
    if code not in DEFAULTS:return params
    # Use explicit settings when the control was customized on the original.
    p={**linked(code,params.get("cameraAmount",100)),**params}
    if doc is not None and (p.get("awb") or p.get("autoExposure")):
        doc.analyze()
        measured=doc.auto.get("photo")
        if measured:
            p["cameraAuto"]=measured.copy()
            if p.get("awb"):
                p.update(warmth=measured["warmth"],tint=measured["tint"],wbType=8)
            if p.get("autoExposure"):p["exposure"]=measured["exposure"]
    return p
