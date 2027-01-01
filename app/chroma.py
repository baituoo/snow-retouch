"""Color-range tools shared by the 3-D grading table and the on-screen range preview."""
import cv2
import numpy as np
from vision import smoothstep

Y = np.array([.2126,.7152,.0722],np.float32)


def hsv(rgb):
    return cv2.cvtColor(np.clip(rgb,0,1).astype(np.float32),cv2.COLOR_RGB2HSV)


def range_weights(colors,p):
    reference = np.array(p.get("sample",[205,107,90]),np.float32).reshape(1,1,3)/255
    hue,sat,value=hsv(reference)[0,0]
    dh=np.abs((colors[:,:,0]-hue+180)%360-180)
    ds=np.abs(colors[:,:,1]-sat)
    dv=np.abs(colors[:,:,2]-value)
    width=p.get("soft",45)
    light=p.get("light",65)
    # Relative hue is unstable for gray targets. Use chroma distance instead near gray.
    proximity=1-smoothstep(3+width*.21,8+width*.95,dh)
    hue_weight=proximity if sat>.085 else 1
    chroma_weight=1-smoothstep(.04+.002*width,.13+width*.009,ds)
    value_weight=1-smoothstep(.018+.0024*light,.085+.0095*light,dv)
    return np.clip(hue_weight*chroma_weight*value_weight,0,1)


def shift_color(rgb,p):
    if not any(p.get(k) for k in ("h","s","l")):
        return rgb
    colors=hsv(rgb)
    weight=range_weights(colors,p)
    colors[:,:,0]=(colors[:,:,0]+p.get("h",0)*weight)%360
    colors[:,:,1]=np.clip(colors[:,:,1]*(1+p.get("s",0)*weight/100),0,1)
    v=colors[:,:,2]
    v[:]=np.clip(v+v*(1-v)*weight*(.014*p.get("l",0)),0,1)
    return cv2.cvtColor(colors,cv2.COLOR_HSV2RGB)


def selective(rgb,params):
    """Nine overlapping ink selections. Positive CMY components reduce their RGB complements."""
    colors=hsv(rgb)
    hue,sat,v=cv2.split(colors)
    lum=np.clip(rgb@Y,0,1)
    delta=np.zeros_like(rgb)
    for i in range(9):
        inks=params.get(str(i))
        if not inks or not any(inks.values()):
            continue
        if i<6:
            angle=np.abs((hue-60*i+180)%360-180)
            field=(1-smoothstep(1,63,angle))*smoothstep(0,.68,sat)*smoothstep(.02,.36,v)
        elif i==6:
            field=smoothstep(.44,.93,lum)*(1-smoothstep(.06,.60,sat))
        elif i==7:
            field=(4*lum*(1-lum))*(1-smoothstep(.13,.86,sat)*.76)
        else:
            field=1-smoothstep(.05,.46,lum)
        amount=np.array([inks.get(k,0) for k in ("c","m","y")],np.float32)/100
        amount+=inks.get("k",0)*.01
        if params.get("absolute"):
            delta-=field[:,:,None]*amount*.51
        else:
            # Relative moves are bounded by remaining ink or reflectance.
            distance=np.where(amount>0,rgb,1-rgb)
            delta-=field[:,:,None]*amount*distance*.74
    return rgb+delta


# Each primary shifts both other primaries. Off-diagonal coefficients
# fitted independently to the chart. Rebuild each diagonal from the other
# two entries so that the entire neutral axis remains fixed.
_PRIMARY = np.array([
    [ .100,-.067, .186, .026,-.187,-.081],
    [-.105,-.028,-.193,-.049,-.179,-.151],
    [-.437, .134,-.019,-.002, .006, .356],
    [-.408, .002,-.019, .001,-.009,-.401],
    [-.291, .725, .080,-.392, .000,-.008],
    [-.028,-.347,-.003,-.328,-.005,-.023],
],np.float32)


def calibrate(rgb,params):
    values=np.array([(params.get(c) or {}).get(k,0) for c in 'rgb' for k in 'hs'],np.float32)
    if not values.any():return rgb
    a,b,c,d,e,f=(values*.01)@_PRIMARY
    matrix=np.array([[1-a-b,a,b],[c,1-c-d,d],[e,f,1-e-f]],np.float32)
    linear=np.clip(rgb,0,1)**2.16
    return np.clip(cv2.transform(linear,matrix),0,1)**(1/2.16)

