"""Rasterize editable overlays in crop-relative coordinates. The source image remains untouched."""
import os
import base64
from pathlib import Path
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from regions import external


@lru_cache(maxsize=24)
def font(size, family="regular"):
    fonts = Path(os.environ.get("WINDIR","C:/Windows")) / "Fonts"
    file = {"light":"msyhl.ttc","bold":"msyhbd.ttc","song":"simsun.ttc","kai":"simkai.ttf",
            "hei":"simhei.ttf"}.get(family,"msyh.ttc")
    for path in (fonts/file,fonts/"msyh.ttc",fonts/"simhei.ttf",fonts/"simsun.ttc",fonts/"arial.ttf",
                 "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(str(path),max(3,int(size)))
        except OSError:
            continue
    return ImageFont.load_default()


def rgb(hex_color):
    return tuple(bytes.fromhex(hex_color.lstrip("#")))


def label(text, size, color, stroke=False, family="regular", stroke_color="#0a0a0a"):
    """Draw at double resolution for small text. Cap source memory for long captions."""
    text=text.strip()[:240]
    if not text:
        return None
    resolution=min(1.3, max(.008, min(700, int(14800/max(1,len(text))))/max(1,size)))
    em=max(5,round(size*resolution))
    scale=size/em
    style=font(em,family)
    outline=max(1,round(.047*em)) if stroke else 0
    l,t,r,b=style.getbbox(text,stroke_width=outline)
    box=Image.new("RGBA",(max(1,r-l+4),max(1,b-t+4)),(0,0,0,0))
    draw=ImageDraw.Draw(box)
    draw.text((2-l,2-t),text,font=style,fill=rgb(color)+(255,),
              stroke_width=outline,stroke_fill=rgb(stroke_color)+(213,))
    data=np.asarray(box)
    return data[:,:,:3],data[:,:,3],scale


def over(pixels, alpha, source, weight, mode="normal"):
    mix=weight.astype(np.float32)
    if alpha is not None:
        original=alpha.astype(np.float32)/255
        combined=mix+original*(1-mix)
        alpha[:]=np.clip(combined*255+.5,0,255).astype(np.uint8)
        mix=mix/np.maximum(combined,.00001)
    out=pixels.astype(np.float32)
    if mode=="multiply":
        source=out*source/255
    elif mode=="screen":
        source=255-(255-out)*(255-source)/255
    elif mode=="overlay":
        source=np.where(out<127.5,out*source/127.5,255-(255-out)*(255-source)/127.5)
    elif mode=="darken":
        source=np.minimum(source,out)
    elif mode=="lighten":
        source=np.maximum(source,out)
    out+=(source-out)*mix[:,:,None]
    pixels[:]=np.clip(out+.5,0,255).astype(np.uint8)


def place(image, alpha, texture, coverage, scale, cx, cy, angle, opacity, mode="normal", flip=False):
    h,w=image.shape[:2]
    th,tw=texture.shape[:2]
    if min(th,tw)<1 or opacity<=0:
        return
    # Use the inverse affine directly on visible rows. Off-canvas layers don't inflate memory.
    tx,ty=(tw-1)*.5,(th-1)*.5
    matrix=cv2.getRotationMatrix2D((tx,ty),-angle,scale)
    matrix[0,2]+=cx-tx
    matrix[1,2]+=cy-ty
    if flip:
        matrix[:,2]+=matrix[:,0]*(tw-1)
        matrix[:,0]*=-1
    corners=np.array([[-1,-1],[tw,-1],[tw,th],[-1,th]],np.float32)
    quad=cv2.transform(corners[None],matrix)[0]
    left,top=np.maximum(0,np.floor(quad.min(axis=0)).astype(int))
    right,bottom=np.minimum([w,h],np.ceil(quad.max(axis=0)).astype(int)+1)
    if right<=left or bottom<=top:
        return
    matrix[0,2]-=left
    texture=np.ascontiguousarray(texture)
    src=coverage if coverage is not None else np.full((th,tw),255,np.uint8)
    if coverage is not None:
        # Premultiply to avoid dark halos on translucent art and thin glyphs.
        if not coverage.flags.c_contiguous:
            src=np.ascontiguousarray(coverage)
        premul=np.empty_like(texture)
        for i in range(0,th,160):
            block=texture[i:i+160]
            premul[i:i+160]=np.rint(block*(src[i:i+160,:,None]/np.float32(255))).astype(np.uint8)
        texture=premul
    for start in range(top,bottom,144):
        dest=image[start:min(bottom,start+144),left:right]
        affine=matrix.copy()
        affine[1,2]-=start
        target=dest.shape[1::-1]
        mask=cv2.warpAffine(src,affine,target,flags=cv2.INTER_LINEAR).astype(np.float32)/255
        if not mask.any():
            continue
        border=cv2.BORDER_CONSTANT if coverage is not None else cv2.BORDER_REPLICATE
        pixels=cv2.warpAffine(texture,affine,target,flags=cv2.INTER_LINEAR,borderMode=border)
        if coverage is not None:
            pixels=np.minimum(pixels/np.maximum(mask[:,:,None],.0001),255)
        base_a=alpha[start:start+len(dest),left:right] if alpha is not None else None
        over(dest,base_a,pixels,mask*opacity,mode)


def cutout(pixels, alpha, layer):
    shape=layer.get("cutout","rect")
    if shape=="rect":
        return alpha
    h,w=pixels.shape[:2]
    mask=np.zeros((h,w),np.uint8)
    if shape=="oval":
        cv2.ellipse(mask,(w//2,h//2),(max(w//2-1,1),max(h//2-1,1)),0,0,360,255,-1,cv2.LINE_AA)
    elif shape=="rounded":
        d=max(1,round(min(w,h)*.13))
        mask[d:h-d,:]=255
        mask[:,d:w-d]=255
        for center in [(d,d),(w-d,d),(d,h-d),(w-d,h-d)]:
            cv2.circle(mask,center,d,255,-1,cv2.LINE_AA)
    elif shape=="fade":
        mask[:]=np.rint(np.clip(np.linspace(1.75,-.04,h),0,1)*255).astype(np.uint8)[:,None]
    else:
        return alpha
    return mask if alpha is None else cv2.multiply(mask,alpha,scale=1/255)


def caption(layer,size):
    return label(layer.get("text",""),size,layer.get("color","#ffffff"),layer.get("stroke",False),
                 layer.get("font","regular"),layer.get("strokeColor","#101010"))


def asset(layer):
    """Transparent texture for live transforms. Only the layer, never the full composite."""
    kind=layer.get("type")
    if kind=="photo":
        pixels,weights,_=external(layer["path"],1400)
        weights=cutout(pixels,weights,layer)
        unit=float(pixels.shape[1])
    elif kind=="text":
        result=caption(layer,172)
        if result is None:
            return None
        pixels,weights,scale=result
        unit=172/scale
    else:
        raise ValueError("未知的图层类型")
    if weights is None:
        from photos import preview_url
        url=preview_url(pixels,quality=96)
    else:
        rgba=cv2.cvtColor(pixels,cv2.COLOR_RGB2BGRA)
        rgba[:,:,3]=weights
        ok,binary=cv2.imencode(".png",rgba,[cv2.IMWRITE_PNG_COMPRESSION,2])
        if not ok:
            raise ValueError("无法读取图层")
        url="data:image/png;base64,"+base64.b64encode(binary).decode("ascii")
    return {"url":url,"w":pixels.shape[1],"h":pixels.shape[0],"unit":unit}


def render(image, alpha, layers):
    if not layers:
        return image,alpha
    h,w=image.shape[:2]
    if alpha is not None and not alpha.flags.writeable:
        alpha=alpha.copy()
    for layer in layers:
        opacity=layer.get("opacity",100)/100
        if not layer.get("active",True) or opacity<=0:
            continue
        kind=layer.get("type","")
        size=max(.001,layer.get("size",30)*.01)
        color=layer.get("color","#ffffff")
        if kind=="frame":
            edge=max(1,min(max(1,min(h,w)//2),round(min(w,h)*size)))
            shade=np.array(rgb(color),np.float32)
            for sy,sx in ((slice(0,edge),slice(None)), (slice(-edge,None),slice(None)),
                          (slice(edge,-edge),slice(0,edge)),(slice(edge,-edge),slice(-edge,None))):
                border=image[sy,sx]
                if not border.size:
                    continue
                a=alpha[sy,sx] if alpha is not None else None
                for row in range(0,len(border),140):
                    dest=border[row:row+140]
                    over(dest,a[row:row+140] if a is not None else None,shade,np.full(dest.shape[:2],opacity,np.float32),
                         layer.get("blend","normal"))
            continue
        if kind=="photo":
            width=round(w*size)
            pixels,weights,_=external(layer["path"],max(128,round(max(w,h)*min(1.5,size*2))))
            weights=cutout(pixels,weights,layer)
            zoom=width/max(1,pixels.shape[1])
        elif kind=="text":
            em=max(172,min(w,h)*size)
            raster=caption(layer,em)
            if raster is None:
                continue
            pixels,weights,zoom=raster
            zoom*=min(w,h)*size/em
        else:
            continue
        cx,cy=(w-1)*layer.get("x",50)/100,(h-1)*layer.get("y",50)/100
        if zoom>0:
            place(image,alpha,pixels,weights,zoom,cx,cy,layer.get("angle",0),opacity,
                  layer.get("blend","normal"),layer.get("flip",False))
    return image,alpha


def watermark_settings(options,w,h):
    family="square" if w==h else "portrait" if h>w else "landscape"
    layout=(options.get("waterLayouts") or {}).get(family,{})
    return {**options,**{k:layout[k] for k in ("waterPosition","waterSize","waterMargin","waterOpacity") if k in layout}}


def has_watermark(options):
    if options.get("waterOpacity",72)<=0:
        return False
    mode=options.get("waterMode","text")
    return mode=="image" or mode=="text" and bool((options.get("watermark") or "").strip())


def watermark(image, alpha, options):
    mode=options.get("waterMode","text")
    text=(options.get("watermark") or "").strip()[:100]
    strength=min(1,options.get("waterOpacity",72)/100)
    if mode=="none" or (mode=="text" and not text) or strength<=0:
        return image,alpha
    h,w=image.shape[:2]
    short=min(w,h)
    size=max(.25,min(2.5,options.get("waterSize",100)/100))
    margin=short*max(0,min(.2,options.get("waterMargin",34)/1000))
    align=options.get("waterPosition","br")
    if align not in ("tl","tc","tr","cl","cc","cr","bl","bc","br"):
        align="br"
    if mode=="image":
        path=options.get("waterImage")
        if not path:
            raise ValueError("请选择水印图片")
        extent=short*.28*size
        pixels,coverage,_=external(path,max(128,round(extent*1.6)))
        if coverage is not None and not coverage.any():
            raise ValueError("水印图片完全透明，请更换图片")
        z=extent/max(pixels.shape[:2])
    elif mode=="text":
        pixels,coverage,z=label(text,max(1,short*.038*size),"#ffffff",True)
        z=min(z,w*.75/pixels.shape[1])
    else:
        raise ValueError("请选择有效的水印类型")
    z=min(z,(w-2*margin)/pixels.shape[1],(h-2*margin)/pixels.shape[0])
    dx=margin+pixels.shape[1]*z*.5
    dy=margin+pixels.shape[0]*z*.5
    x={"l":dx,"c":w/2,"r":w-dx}[align[1]]
    y={"t":dy,"c":h/2,"b":h-dy}[align[0]]
    if alpha is not None and not alpha.flags.writeable:
        alpha=alpha.copy()
    place(image,alpha,pixels,coverage,z,x,y,0,strength)
    return image,alpha


def watermark_preview(width,height,options):
    """Use the export compositor on a transparent canvas over the existing proof."""
    w,h=int(width),int(height)
    if not 1<=w<=32000 or not 1<=h<=32000:
        raise ValueError("水印预览尺寸无效")
    scale=840/max(w,h)
    w,h=max(1,round(w*scale)),max(1,round(h*scale))
    rgb,alpha=watermark(np.zeros((h,w,3),np.uint8),np.zeros((h,w),np.uint8),options)
    rgba=cv2.cvtColor(rgb,cv2.COLOR_RGB2BGRA)
    rgba[:,:,3]=alpha
    ok,data=cv2.imencode(".png",rgba,[cv2.IMWRITE_PNG_COMPRESSION,2])
    if not ok:
        raise ValueError("无法生成水印预览")
    return "data:image/png;base64,"+base64.b64encode(data).decode("ascii")

