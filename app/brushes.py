"""Ordered brush operations. Paths stay in oriented, uncropped source coordinates."""
import cv2
import numpy as np

from vision import smoothstep, soften


def path(shape, stroke):
    h, w = shape[:2]
    points = np.asarray(stroke.get("points", []), np.float32).reshape(-1, 2)
    coords = np.rint(np.clip(points, 0, 1) * [w-1, h-1]).astype(np.int32)
    radius = max(1, round(float(stroke.get("radius", .01)) * min(h,w)))
    opacity = max(0, min(1, stroke.get("amount", 100)*.01))
    return coords, radius, opacity


def draw(shape, pts, radius, amount=255):
    mask = np.zeros(shape[:2], np.uint8)
    if len(pts)==1:
        cv2.circle(mask, pts[0], radius, amount, -1, cv2.LINE_AA)
    elif len(pts):
        cv2.polylines(mask, [pts], False, amount, 2*radius, cv2.LINE_AA)
    return mask


def bounds(shape, pts, margin):
    h, w = shape[:2]
    x, y = pts.min(axis=0)
    a, b = pts.max(axis=0)
    return max(0,x-margin), max(0,y-margin), min(w,a+margin+1), min(h,b+margin+1)


def paint(weights, strokes, feather=0, only=None):
    """Paint and erase accumulate opacity in stroke order."""
    for s in strokes:
        mode = s.get("mode")
        if mode not in ((only,) if only else ("paint","erase")):
            continue
        pts, radius, amount = path(weights.shape, s)
        if not amount or not len(pts):
            continue
        sigma = max(.42, radius*.006*s.get('feather',feather))
        l,t,r,b = bounds(weights.shape, pts, int(radius + sigma*3 + 3))
        target = weights[t:b,l:r]
        mark = draw(target.shape, pts-np.array([l,t],np.int32),radius)
        coverage = soften(mark, sigma).astype(np.float32) * (amount/255)
        density=max(0,min(100,s.get("density",100)))*.01
        if mode=="erase":
            target -= np.maximum(target-(1-density),0)*coverage
        else:
            target += np.maximum(density-target,0)*coverage
    return weights


def protection(shape, strokes):
    if not any(s.get("mode")=="protect" for s in strokes):
        return None
    h,w = shape[:2]
    ratio = min(1, 2600/max(h,w))
    layout = max(1,round(h*ratio)), max(1,round(w*ratio))
    mask = paint(np.zeros(layout, np.float32),strokes, 18,only="protect")
    return cv2.resize(np.rint(255*mask).astype(np.uint8),(w,h))


def reconstruct(rgb, mask, radius, remove):
    """Fill a small region, bounding the cost of a large object on a high-res source."""
    h,w = rgb.shape[:2]
    scale = min(1, 1550/max(h,w), 135/max(1,radius))
    size = (max(1,round(w*scale)),max(1,round(h*scale)))
    sample, target = rgb, mask
    if scale < 1:
        sample = cv2.resize(rgb, size, interpolation=cv2.INTER_AREA)
        target = cv2.resize(mask, size, interpolation=cv2.INTER_AREA)
    target = np.uint8(target>15)
    if np.all(target):
        return rgb
    if remove:
        pad = max(1,min(5,round(radius*scale*.12)))
        target = cv2.dilate(target, np.ones((pad*2+1,pad*2+1),np.uint8))
    d = max(2,min(9,round(radius*scale*.44)))
    filled = cv2.inpaint(sample, target, d, cv2.INPAINT_TELEA if remove else cv2.INPAINT_NS)
    if scale < 1:
        filled = cv2.resize(filled,(w,h),interpolation=cv2.INTER_CUBIC)
    if remove:
        # Restore gentle grain from a clean offset where an object has been filled.
        offset = int(min(h*.4, max(4, radius*2.1)))
        shifted = np.roll(rgb, offset, axis=0)
        noise = cv2.subtract(shifted, soften(shifted, .82), dtype=cv2.CV_16S)
        filled = cv2.addWeighted(filled,1,np.clip(noise,-6,6),.44,0,dtype=cv2.CV_8U)
    return filled


def push(image, points, radius, opacity):
    """Push in short steps along the drag. A zero-length stroke has no effect."""
    if len(points)<2:
        return
    # Resample by distance to keep the deformation independent of pointer event frequency.
    steps = np.diff(points.astype(np.float32),axis=0)
    distances = np.r_[0,np.cumsum(np.linalg.norm(steps,axis=1))]
    if not distances[-1]:
        return
    n = min(380,max(1,int(np.ceil(distances[-1]/max(2,radius*.53)))))
    knots = np.linspace(0,distances[-1],n+1)
    xy = np.column_stack([np.interp(knots, distances, points[:,i]) for i in (0,1)]).astype(np.float32)
    for start,end in zip(xy,xy[1:]):
        center = (end+start)*.5
        diff = end-start
        delta = diff * min(.76*opacity, .43*radius/max(1, np.linalg.norm(diff)))
        l,t,r,b = bounds(image.shape, np.rint(center[None,:]).astype(np.int32),radius+2)
        roi=image[t:b,l:r]
        yy,xx=np.indices(roi.shape[:2],np.float32)
        strength = np.maximum(0, 1-((xx+l-center[0])**2+(yy+t-center[1])**2)/max(2,radius*radius))**2
        roi[:] = cv2.remap(roi,(xx-delta[0]*strength).astype(np.float32),(yy-delta[1]*strength).astype(np.float32),
                          cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT_101)


def blend(dest, src, mask, opacity=1):
    if opacity<=0:
        return
    for i in range(0,len(dest),192):
        pixels = dest[i:i+192]
        weights = mask[i:i+192,:,None]*np.float32(opacity)
        value = pixels.astype(np.float32)
        value += (src[i:i+192]-value)*weights
        pixels[:] = np.clip(value+.5,0,255).astype(np.uint8)


def apply(image, strokes):
    h,w=image.shape[:2]
    for s in strokes:
        mode=s["mode"]
        if mode=="protect":
            continue
        pts, radius, amount = path(image.shape,s)
        if not amount or not len(pts):
            continue
        if mode=="liquify":
            push(image,pts,radius,amount)
            continue
        l,t,r,b=bounds(image.shape,pts,max(12,2*radius+5))
        roi=image[t:b,l:r]
        target=draw(roi.shape,pts-np.array([l,t],np.int32),radius)
        softness = .085
        if mode in ("heal","remove"):
            output=reconstruct(roi,target,radius,mode=="remove")
        elif mode in ("clone","patch") and s.get("source") is not None:
            shift=np.rint(np.array(s["source"])*[w-1,h-1]).astype(np.int32)-pts[0]
            affine=np.array([[1,0,l+shift[0]],[0,1,t+shift[1]]],np.float32)
            output=cv2.warpAffine(image,affine,(r-l,b-t),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP,
                                  borderMode=cv2.BORDER_REFLECT_101)
            if mode=="patch":
                # Estimate destination tone from the ring just outside the target.
                ring=cv2.subtract(cv2.dilate(target, np.ones((9,9),np.uint8)),target)
                match=ring if np.any(ring) else target
                shift=np.array(cv2.mean(roi,match)[:3])-np.array(cv2.mean(output,match)[:3])
                output=cv2.add(output,tuple(np.clip(shift,-84,84).astype(float).tolist()))
                softness=.195
        elif mode=="edge":
            softened=soften(roi,min(5,max(1,radius*.24)))
            yuv=cv2.cvtColor(roi,cv2.COLOR_RGB2YCrCb)
            local=cv2.cvtColor(softened,cv2.COLOR_RGB2YCrCb)
            yuv[:,:,1:]=local[:,:,1:]
            yuv[:,:,0]=cv2.addWeighted(yuv[:,:,0],.57,local[:,:,0],.43,0)
            output=cv2.cvtColor(yuv,cv2.COLOR_YCrCb2RGB)
            softness=.24
        elif mode=="petHair":
            y=cv2.cvtColor(roi,cv2.COLOR_RGB2GRAY)
            smooth=cv2.medianBlur(roi, max(3, 2*min(8,round(radius*.26))+1))
            base=cv2.cvtColor(smooth,cv2.COLOR_RGB2GRAY)
            gate=smoothstep(3,20,cv2.absdiff(y,base).astype(np.float32))
            output=cv2.addWeighted(smooth,.78,soften(roi,1.2),.22,0)
            target=np.rint(target*(.24+.76*gate)).astype(np.uint8)
            softness=.13
        elif mode=="petEye":
            rgb=roi.astype(np.float32)
            y=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
            output=rgb+(rgb-y[:,:,None])*.22+.70*rgb*(1-rgb/255)+8
            softness=.24
        elif mode=="petGlint":
            output=np.full_like(roi,255)
            softness=.44
        else:
            continue
        weight=soften(target,max(.42,radius*softness)).astype(np.float32)/255
        blend(roi,output,weight,amount)
    return image
