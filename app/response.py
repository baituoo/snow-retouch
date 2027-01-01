"""Tone and lens response for the preview and full-size renderer.

Coefficients are smooth fits to single-control chart observations. Inputs
and outputs use display RGB in [0,1], except for the 8-bit lens pass.
"""
from functools import lru_cache
import numpy as np

# Work in a wider RGB space. Increasing exposure can reveal colour in a
# nearly clipped channel without detaching it from the other two channels.
_TO_WIDE=np.array([[.533,.397,.070],[.102,.832,.066],[.028,.153,.819]],np.float32).T
_TO_DISPLAY=np.linalg.inv(_TO_WIDE).astype(np.float32)
_Y=np.array([.23,.67,.10],np.float32)


@lru_cache(maxsize=128)
def _point_table(anchors):
    """Natural cubic with limited tangents, in the same units as the editor."""
    x, y = np.asarray(anchors, dtype=np.float64).T
    dx = np.diff(x)
    if len(x) < 2 or np.any(dx <= 0):
        raise ValueError("Curve anchors must have increasing inputs")
    slope = np.diff(y) / dx
    # The end second derivatives are zero. Solve only for interior knots.
    curvature = np.zeros_like(x)
    if len(x) > 2:
        matrix = np.diag(2 * (dx[:-1] + dx[1:]))
        matrix += np.diag(dx[1:-1], 1) + np.diag(dx[1:-1], -1)
        curvature[1:-1] = np.linalg.solve(matrix, 6 * np.diff(slope))
    m = np.empty_like(x)
    m[:-1] = slope - dx * (2 * curvature[:-1] + curvature[1:]) / 6
    m[-1] = slope[-1] + dx[-1] * curvature[-2] / 6
    # Adjacent anchors can be only one input level apart. Prevent a steep
    # segment from reversing the slope or overshooting its neighbours.
    for j, d in enumerate(slope):
        m[j:j+2] = np.clip(m[j:j+2], min(0, 3*d), max(0, 3*d))
    grid = np.arange(255*8+1) / 8
    i = np.clip(np.searchsorted(x, grid) - 1, 0, len(dx)-1)
    t = np.clip((grid-x[i])/dx[i], 0, 1)
    result = y[i] + t*t*(3-2*t)*(y[i+1]-y[i])
    result += dx[i]*t*(1-t)*((1-t)*m[i] - t*m[i+1])
    return grid/255, result/255


def point_curve(values, points):
    x, y = _point_table(tuple(map(tuple, points)))
    return np.interp(values, x, y).astype(values.dtype)


def rgb_curves(rgb, curves):
    # A red-channel anchor moves the display colours jointly. Neutral
    # values stay neutral through a single composite RGB curve.
    if any(curves.get(k) for k in ("rgb", "r", "g", "b")):
        wide = (np.clip(rgb, 0, 1)**2.16 @ _TO_WIDE)**(1/2.23)
        if curves.get("rgb"):
            wide = point_curve(wide, curves["rgb"])
        for i, key in enumerate("rgb"):
            if curves.get(key):
                wide[..., i] = point_curve(wide[..., i], curves[key])
        rgb = np.clip(wide**2.23 @ _TO_DISPLAY, 0, 1)**(1/2.16)
    if curves.get("lum"):
        y = rgb @ np.array([.2126, .7152, .0722], np.float32)
        rgb += (point_curve(y, curves["lum"]) - y)[..., None]
    return rgb


def _poly(x, coeffs):
    a,b,c,d=coeffs
    return a+x*(b+x*(c+d*x))


def _local_tone(x, rgb, ev, warmth, tint, contrast, bright, high, shadow, white, black):
    # Local WB is close to symmetric. Global WB mixes colour and a much
    # larger exposure shift, which would overexpose stacked skin selections.
    y=(.75*(rgb@_Y)+.25*rgb.max(axis=-1))[...,None]
    moves=ev*_poly(x,(.11,2.425,-4.243,2.971))
    if warmth or tint:
        temperature=np.array([.135,.049,-.183] if warmth>0 else [.15,.036,-.199],np.float32)
        cast=np.array([.003,-.029,.041],np.float32)
        moves+=(temperature*warmth+cast*tint)*(2.58+x*(2.66+.2*x))
    if bright:moves+=bright*_poly(x,(.638,4.418,-6.757,3.349))
    if contrast:moves+=contrast*_poly(x,(-.086,-1.771,3.32,-.874))
    if high:moves+=high*_poly(.30*x+.70*y,(.28,.174,-.471,2.169))
    if shadow:
        l=np.clip(1.49*y-.49*x,0,1)
        moves+=shadow*_poly(l,(1.906,-5.507,7.177,-3.451))
    out=x/(x+(1-x)*np.exp(-np.clip(moves,-9,9)))
    # Unlike global tone sliders these move the endpoints themselves.
    if white:out+=white*.286*out
    if black:out+=black*(1-out)*(.368+.145*y*y)
    return np.clip(out,0,1)


def develop(rgb, ev, warmth, tint, contrast, bright, high, shadow, white, black, *, local=False):
    """Sum stop-like displacements before returning to the display gamut.

    Two successive small exposure lifts keep the same white point as one
    larger lift. This matters for the global, subject and skin stack.
    """
    if not (ev or warmth or tint or contrast or bright or high or shadow or white or black):
        return rgb
    rgb=np.clip(rgb,0,1)
    x=((rgb**1.884)@_TO_WIDE)**(1/1.884)
    if local:
        moved=_local_tone(x,rgb,ev,warmth,tint,contrast,bright,high,shadow,white,black)
        return np.clip((moved**1.884)@_TO_DISPLAY,0,1)**(1/1.884)
    stops=ev
    if warmth or tint:
        wb=np.array([.504,.369,.035] if warmth>0 else [.029,-.126,-.532],np.float32)
        # White-balance warmth is asymmetric around the neutral point.
        stops=ev+(wb*warmth+np.array([.129,.025,.226],np.float32)*tint)*5
    # Above half a stop the response bends in the midtones, with a
    # weaker lift of already saturated channels. Fade in the colour term
    # continuously and keep the extreme stops monotone.
    stops2=np.clip(np.asarray(stops,dtype=rgb.dtype),-1.25,1.25)
    scale=.511+x*(.534+.068*x)+stops2*(-.036+x*(.436-.489*x))
    if ev>.45:
        chroma=np.ptp(x,axis=-1,keepdims=True)
        extra=-.015+x*(.088+.074*x)+stops2*(.005+x*(.002-.034*x))
        extra+=chroma*(-.091-.275*x)-.159*(x-(x@_Y)[...,None])
        scale+=extra*min(1,(ev-.45)/.7)
    u=scale*stops
    # Lifting the exposure while lowering the black point preserves more
    # shadow density than two independent adjustments. Only their overlap
    # is attenuated. The correction vanishes at either neutral setting.
    if ev>0 and black<0:
        lift=.82*ev*scale
        depth=black*black
        u-=lift*depth/np.maximum(np.hypot(depth,lift*lift),1e-12)
    if bright:u+=bright*1.28
    if contrast:u+=contrast*_poly(x,(-.118,-2.815,6.62,-2.967))
    if black:u+=black*_poly(x,(1.04,-3.64,5.21,-2.61))
    if high or white or shadow:
        y=(.75*(rgb@_Y)+.25*rgb.max(axis=-1))[...,None]
        if white or high:
            l=.29*x+.71*y
            if high:u+=high*_poly(l,(.252,.10,-.538,1.99))
            if white:u+=white*_poly(l,(.015,.463,-.088,.453))
        if shadow:
            l=np.clip(1.47*y-.47*x,0,1)
            u+=shadow*_poly(l,(1.578,-4.388,5.209,-2.271))
    moved=x/(x+(1-x)*np.exp(-np.clip(u,-9,9)))
    return np.clip((moved**1.884)@_TO_DISPLAY,0,1)**(1/1.884)


def intensity(rgb,saturation,vibrance):
    """Photographic saturation and vibrance before curves and selective HSL.

    The measured desaturation endpoint is neutral but noticeably brighter
    than a weighted display-RGB average for highly saturated greens.
    """
    if not (saturation or vibrance):return rgb
    a=np.clip(rgb,0,1)
    value=a.max(axis=-1,keepdims=True)
    span=value-a.min(axis=-1,keepdims=True)
    chroma=span/np.maximum(.001,value)
    mid=value-.5
    luma=(a@np.float32([.2126,.7152,.0722]))[...,None]
    gamma=2.156+mid*(1.702+1.707*mid)+span*(.428-.254*span)-1.571*(value-luma)
    y=((a**gamma)@np.float32([.216,.716,.068]))[...,None]**(1/gamma)
    d=a-y
    if vibrance:
        # Warm tones have less gain than cool tones. Preserve vivid reds
        # and near-neutral colours with soft transitions at the sector edges.
        r,g,b=np.moveaxis(a,-1,0)
        protection=np.minimum(1,np.maximum(0,(r-b)*6))
        angle=(g-b)/np.maximum(.001,span[...,0])
        warm=(protection*np.clip(1-(angle-.42)**2*2.1,0,1))[...,None]
        if vibrance>0:
            power=np.clip(2.79+2.15*mid+3.03*d,.55,3.9)
            gain=.71-.325*mid-.598*chroma+.165*(value-y)-.223*warm+.105*span-.238*d
        else:
            power=np.clip(3.21+5.26*mid+3.23*d,.55,3.9)
            gain=.713+.346*mid+.20*chroma+.936*(value-y)-.45*warm-.737*span+.06*d
        move=np.clip(gain,.02,1.3)*vibrance
        x=a**power
        a=np.clip(x+(x-y**power)*np.maximum(-.95,move),0,1)**(1/power)
    if saturation:
        if saturation<0:
            power=np.clip(1.11+.325*mid-.402*(.5-y),.5,2)
            gain=.804+.781*mid+.838*chroma-.486*(value-y)-.837*span-.863*d
            gain=np.clip(gain,.24,1.86)
            # Match the measured gain at -30 while converging to an
            # achromatic image at -100 without inverting either channel.
            gain=gain/(1+(gain-1)*(-saturation-.30)/.70)
        else:
            power=np.clip(1.735+.253*mid-1.272*(.5-y),.5,2.6)
            gain=np.clip(.76+1.855*mid+1.524*chroma-.378*(value-y)-2.38*span-.658*d,.05,2)
        x=a**power
        a=np.clip(x+(x-y**power)*(gain*saturation),0,1)**(1/power)
    return a


def grain_envelope(y, amount, shadows=30, mids=50, highlights=15):
    """Noise gain measured in smooth patches after lens falloff.

    Use the panel's three overlapping controls, then roll off speckle in
    deep black and near white. The film texture is stationary between frames.
    """
    amplitude=shadows*(1-y)**2+2*mids*y*(1-y)+highlights*y*y
    toe=np.clip((y-.05)/.39,0,1)
    shoulder=np.clip((y-.48)/.46,0,1)
    response=.38+.13*toe*toe*(3-2*toe)-.30*shoulder*shoulder*(3-2*shoulder)
    return amplitude*(amount*.0044)*response


def lens_falloff(x2,y2,amount,midpoint):
    """Signed fraction for squared distances from centre (edges at ±1)."""
    m=max(0,min(100,midpoint))*.01
    return (.01055*amount)*np.power(.5*(x2+y2),.85+3.35*m)


def vignette(out, strength):
    # Reduce falloff at the bright end and protect already-black pixels.
    v=np.clip(out/255,0.,1.)
    y=(v@_Y)[...,None]
    if np.max(strength)<=0:
        out+=strength[...,None]*out*(1-.70*v**1.82-.13*y**2.8)
    else:
        out+=strength[...,None]*(255-out)*(.20+.78*v)
    return out
