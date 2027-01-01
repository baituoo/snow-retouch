"""Output geometry with a shared pixel-center convention for previews and full exports."""
import cv2
import numpy as np

from vision import fit

GEOMETRY = ("lens", "vertical", "horizontal", "tilt", "aspect", "scale", "moveX", "moveY")
EXPAND = ("extendLeft","extendTop","extendRight","extendBottom")


def crop_rect(w, h, settings):
    if settings.get("rotate", 0) % 2:
        w, h = h, w
    ratio = settings.get("ratio", "original")
    if ratio == "original":
        cw, ch = w, h
    else:
        a, b = (max(1,int(v)) for v in ratio.split(":"))
        cw, ch = min(w, round(h*a/b)), min(h, round(w*b/a))
    zoom = max(1, settings.get("cropZoom", 100)/100)
    cw, ch = max(1, round(cw/zoom)), max(1, round(ch/zoom))
    x = round((w-cw) * settings.get("cropX", 50)/100)
    y = round((h-ch) * settings.get("cropY", 50)/100)
    return x, y, cw, ch


def padding(w,h,params):
    return tuple(round(min(w,h)*params.get(key,0)/100) for key in EXPAND)


def output_size(w,h,params):
    _,_,cw,ch = crop_rect(w,h,params)
    left,top,right,bottom = padding(cw,ch,params)
    return cw+left+right,ch+top+bottom


def extend(image,params):
    h,w=image.shape[:2]
    l,t,r,b=padding(w,h,params)
    if not (l or t or r or b):
        return image
    if (w+l+r)*(h+t+b)>120_000_000 or max(w+l+r,h+t+b)>32000:
        raise ValueError("扩展后的画面过大，请减小扩展量")
    kind=params.get("extendMode","reflect")
    edge={"reflect":cv2.BORDER_REFLECT_101,"color":cv2.BORDER_CONSTANT,
          "stretch":cv2.BORDER_REPLICATE,"soft":cv2.BORDER_REFLECT}.get(kind,cv2.BORDER_REFLECT_101)
    value=tuple(bytes.fromhex(params.get("extendColor","#eeeeee").lstrip("#"))) if image.ndim==3 else (0 if image.dtype.kind=='f' else 255)
    result=cv2.copyMakeBorder(image,t,b,l,r,edge|cv2.BORDER_ISOLATED,value=value)
    if kind=="soft" and image.ndim==3:
        from vision import soften
        min_axis=min(h,w)
        smooth=soften(result,max(1.5,min_axis*.026))
        xx=np.arange(l+w+r,dtype=np.float32)
        dx=np.maximum(l-xx,xx-l-w+1)
        for index in range(0,len(result),160):
            block=result[index:index+160]
            yy=np.arange(index,index+len(block),dtype=np.float32)
            dy=np.maximum(t-yy,yy-t-h+1)
            d=np.maximum(dx[None,:],dy[:,None])
            weight=np.clip(d/(min_axis*.046),0,1)[:,:,None]
            block[:]=np.rint(block*(1-weight)+smooth[index:index+len(block)]*weight).astype(np.uint8)
    return result


def correction_coordinates(x,y,w,h,p):
    """Keep this analytic inverse in sync with frontend/geometry.js."""
    zoom=max(.1,p.get("scale",100)/100)
    aspect=np.exp(p.get("aspect",0)*.0035)
    rad=np.deg2rad(p.get("tilt",0)*.1)
    c,s=float(np.cos(rad)),float(np.sin(rad))
    xx=(x-.5-p.get("moveX",0)*.0025)/(zoom*float(aspect))
    yy=(y-.5-p.get("moveY",0)*.0025)*float(aspect)/zoom
    u=xx*c+yy*s*(h/w)
    v=yy*c-xx*s*(w/h)
    den=np.clip(1+.005*(p.get("horizontal",0)*u+p.get("vertical",0)*v),.35,1.75)
    u,v=u/den,v/den
    if p.get("lens"):
        distance=(u*u*w*w+v*v*h*h)*4/(w*w+h*h)
        factor=1+p["lens"]*.0021*distance/(.4+.6*distance)
        u,v=u*factor,v*factor
    return u+.5,v+.5


def correct(image,p):
    if not any(p.get(k) for k in GEOMETRY if k!="scale") and p.get("scale",100)==100:
        return image
    h,w=image.shape[:2]
    result=np.empty_like(image)
    xx=(np.arange(w,dtype=np.float32)[None,:]+.5)/w
    for start in range(0,h,144):
        dest=result[start:start+144]
        yy=(np.arange(start,start+len(dest),dtype=np.float32)[:,None]+.5)/h
        u,v=correction_coordinates(xx,yy,w,h,p)
        dest[:]=cv2.remap(image,np.asarray(u*w-.5,np.float32),np.asarray(v*h-.5,np.float32),
                         cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT_101)
    return result


def transform(data, params):
    x,y,w,h=crop_rect(data.shape[1],data.shape[0],params)
    frame=np.rot90(correct(data,params),-params.get("rotate",0))
    if params.get("mirror"):
        frame=frame[:,::-1]
    if params.get("flipY"):
        frame=frame[::-1]
    if params.get("angle"):
        ih,iw=frame.shape[:2]
        affine=cv2.getRotationMatrix2D(((iw-1)*.5,(ih-1)*.5),-params["angle"],1)
        affine[:,2]-=(x,y)
        frame=cv2.warpAffine(frame,affine,(w,h),flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT_101)
    else:
        frame=np.ascontiguousarray(frame[y:y+h,x:x+w])
    return extend(frame,params)


def level(image,params):
    """Estimate roll from long horizontal and vertical edges. Abstain on weak consensus."""
    sample = transform(fit(image,960), {k:params.get(k) for k in ("rotate","mirror","flipY") if k in params})
    h,w=sample.shape[:2]
    gray=cv2.cvtColor(sample,cv2.COLOR_RGB2GRAY)
    edges=cv2.Canny(cv2.GaussianBlur(gray,(5,5),1.4),38,112)
    limit=max(22,round(max(h,w)*.116))
    lines=cv2.HoughLinesP(edges,1,np.pi/720,threshold=max(15,limit//3),
                          minLineLength=limit,maxLineGap=max(3,limit//9))
    if lines is None:
        return None
    dx,dy=(lines[:,0,2:]-lines[:,0,:2]).T
    roll=(np.degrees(np.arctan2(dy,dx))+45)%90-45
    length=np.hypot(dx,dy)
    keep=np.abs(roll)<16
    if not np.any(keep):
        return None
    roll,length=roll[keep],length[keep]
    weights=length**1.45
    support=np.abs(roll[:,None]-roll[None,:])<1.5
    confidence=support@weights
    best=np.argmax(confidence)
    group=support[best]
    if (confidence[best]<.30*weights.sum() or length[group].sum()<.39*max(h,w)
            or (group.sum()<2 and length[best]<.62*max(h,w))):
        return None
    angle=-float(np.average(roll[group],weights=weights[group]))
    return round(angle,1)
