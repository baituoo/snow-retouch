"""Small colour-response models estimated from the visible filter gallery, not vendor LUTs."""
from functools import lru_cache
from pathlib import Path
import json

import numpy as np

LUMA=np.array([.299,.587,.114],np.float32)


@lru_cache(maxsize=1)
def library():
    path=Path(__file__).with_name("films.json")
    return json.loads(path.read_text("utf8")) if path.exists() else {}


def features(rgb):
    """Smooth tone spline, opponent hues, hue-by-lightness and saturation."""
    x=rgb.reshape(-1,3)
    y=x@LUMA
    fields=[np.ones_like(y), y-.5, y*(1-y)*2]
    fields.extend(.48*np.exp(-((y-center)*6.1)**2) for center in np.linspace(.05,.95,7,dtype=np.float32))
    r,g,b=x.T
    d=np.stack((r-g,g-b,b-r),axis=1)
    fields.extend([d[:,0],d[:,1]])
    fields.extend([d[:,0]*(y-.5)*1.5,d[:,1]*(y-.5)*1.5])
    peak=np.maximum.reduce((r,g,b))
    dark=np.minimum.reduce((r,g,b))
    for a,b in ((r,g),(g,b),(b,r)):
        hue=np.minimum(a,b)-dark
        fields.extend([hue*.82,hue*(y-.5)])
        hue=peak-np.maximum(a,b)
        fields.extend([hue*.82,hue*(y-.5)])
    sat=peak-dark
    fields.extend([sat*(r-g),sat*(g-b),sat*sat])
    return np.stack(fields,axis=1)


def apply(rgb, model, strength=1.0):
    if not strength:return rgb
    base=np.clip(rgb,0,1)
    if model.get("mono"):
        original=(base@LUMA)[...,None]
        x=np.broadcast_to(original,base.shape)
    else:
        x=base
    coeff=np.asarray(model["coeff"],np.float32)
    predicted=(features(x)@coeff).reshape(base.shape)
    # Limit extrapolation for colours missing from the small reference examples.
    delta=.255*np.tanh(predicted/.255)
    return rgb+(x-base+delta)*np.float32(strength)

