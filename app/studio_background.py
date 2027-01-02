"""Non-destructive studio background repair, ID photos and cast shadows."""
import cv2
import numpy as np

from vision import fit, smoothstep, soften


def remove_intrusions(rgb, coverage):
    """Continue a predominantly solid studio wall over edge intrusions only."""
    h,w=coverage.shape
    small=cv2.resize(rgb,(max(4,w//5),max(4,h//5)),interpolation=cv2.INTER_AREA)
    bg=cv2.resize(coverage,small.shape[1::-1])>.9
    if bg.sum()<.06*bg.size:
        return rgb
    center=np.median(small[bg],axis=0)
    distance=np.max(np.abs(small-center),axis=2)
    spread=np.percentile(distance[bg],58)
    if spread>34:
        return rgb
    bad=np.uint8((distance>max(24,3.5*spread))&bg)
    n,labels,stats,_=cv2.connectedComponentsWithStats(bad,connectivity=8)
    take=np.zeros(n,np.uint8)
    for i in range(1,n):
        x,y,width,height,area=stats[i]
        if (x==0 or y==0 or x+width==bad.shape[1] or y+height==bad.shape[0]) and area<.20*bad.size:
            take[i]=1
    if not np.any(take):
        return rgb
    missing=cv2.dilate(take[labels],np.ones((3,3),np.uint8))
    valid=(bg*(1-missing)).astype(np.float32)
    # Weighted pyramid fill avoids pulling a foreground face into the border.
    out=small.copy()
    remaining=missing>.05
    for r in (2,7,24,80):
        weight=soften(valid,r)
        field=soften(small*valid[...,None],r)/np.maximum(.0001,weight[...,None])
        ready=remaining&(weight>.045)
        out[ready]=field[ready]
        remaining&=~ready
        if not remaining.any():break
    out[remaining]=center
    m=np.clip(cv2.resize(soften(missing.astype(np.float32),.72),(w,h)),0,1)
    return rgb+(cv2.resize(out,(w,h))-rgb)*m[...,None]


def deband(rgb):
    """Suppress tonal stair steps in smooth gradients, leaving strong edges alone."""
    h,w=rgb.shape[:2]
    y=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
    variation=cv2.blur(abs(y-soften(y,2.1)),(7,7))
    gate=1-smoothstep(.8,4.,variation)
    plate=soften(rgb,max(2.,.006*max(w,h)))
    delta=np.clip(plate-rgb,-5,5)
    # Deterministic triangular dither breaks flat quantisation boundaries.
    rng=np.random.default_rng(187)
    noise=rng.random((h,w),dtype=np.float32)-rng.random((h,w),dtype=np.float32)
    return (delta+noise[...,None]*1.65)*gate[...,None]


def clean(rgb, cover, p):
    h,w=rgb.shape[:2]
    # Only count darker or lighter spots with relatively flat surroundings.
    source=np.uint8(np.clip(rgb+.5,0,255))
    flat=cv2.medianBlur(source,11).astype(np.float32)
    delta=flat-rgb
    y=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
    texture=cv2.blur(abs(y-soften(y,1.45)),(11,11))
    edges=1-smoothstep(9,28,texture)
    wall=p.get("bgWall",100)*.01
    floor=p.get("bgFloor",100)*.01
    line=np.float32(.72)
    contact=np.where((cover<.15).sum(axis=1)>.045*w)[0]
    if len(contact) and contact[-1]<h*.98:
        line=np.clip(contact[-1]/h-.07,.48,.83)
    split=smoothstep(line-.095,line+.095,np.linspace(0,1,h,dtype=np.float32))
    mix=(wall+(floor-wall)*split)[:,None]
    strength=p.get("bgClean",0)*p.get("bgCleanStrength",100)*.0001
    return delta*(edges*mix*strength)[...,None]


def _keep(doc, p, faces):
    import regions
    base=regions.matte(doc)
    if p.get("backKeep")=="person":
        # Prefer the semantic person for detached accessories and leave the
        # portrait matte in charge of subpixel boundaries and loose hair.
        # The broad segmentation includes prop/accessory probabilities.
        # Body, skin, hair and clothes together give the narrower subject.
        body=np.minimum(doc.masks[:,:,0],doc.masks[:,:,1:5].sum(axis=2))
        person=regions.resized(body,base.shape[1::-1])
        gate=smoothstep(.035,.64,soften(person,max(1.,min(base.shape)*.003)))
        base=base*gate
    alpha=regions.aligned(base,faces)
    edge=p.get("backEdge",0)
    if edge:
        pixels=edge*min(alpha.shape)*.000096
        n=max(1,round(abs(pixels)))
        kernel=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*n+1,2*n+1))
        changed=(cv2.dilate if pixels>0 else cv2.erode)(alpha,kernel)
        alpha=alpha+(changed-alpha)*min(1,abs(pixels))
    return np.clip((alpha-.014)*1.03,0,1)


def _cast(alpha,p):
    kind=p.get("shadowType")
    if kind not in ("soft","hard","silhouette") or not p.get("shadowAmount",0):
        return None
    h,w=alpha.shape
    dx=p.get("shadowX",0)*w*.002
    dy=p.get("shadowY",0)*h*.002
    gradient=p.get("shadowGradient",0)*.01
    if kind=="silhouette":
        transform=np.float32([[1,0,dx],[0,1,dy]])
    else:
        rows=np.flatnonzero(alpha.max(axis=1)>.4)
        bottom=float(rows[-1]) if len(rows) else h-1.
        distance=min(.98,p.get("shadowDistance",81)*.01)
        tilt=p.get("shadowAngle",35)*.004
        transform=np.float32([[1,-tilt,dx+bottom*tilt],[0,1-distance,dy+bottom*distance]])
    shape=cv2.warpAffine(alpha,transform,(w,h),flags=cv2.INTER_LINEAR)
    blur=p.get("shadowBlur",0)*.00029*max(w,h)
    if blur:
        soft=soften(shape,max(.5,blur))
        radius=p.get("shadowRange",60)*.01
        near=soften(shape,max(.45,blur*(1-.8*radius)))
        t=np.linspace(0,1,h,dtype=np.float32)[:,None]
        shape=soft*(1-t)+near*t
    fade=1-gradient*np.linspace(1,0,h,dtype=np.float32)[:,None]
    return np.clip(shape*fade*p["shadowAmount"]*.01,0,1)


def _retain(image, coverage, p):
    import regions
    if not p.get("backRetain",bool(p.get("backShadow"))) or not p.get("backShadow",85):
        return None
    work=fit(image,1280)
    gray=cv2.cvtColor(work,cv2.COLOR_RGB2GRAY).astype(np.float32)
    valid=gray[regions.resized(coverage,work.shape[1::-1])>.84]
    reference=float(np.percentile(valid,84)) if len(valid) else 198.
    return np.clip(1-soften(gray,3.6)/max(reference,32),0,.75)*(.0085*p.get("backShadow",85))


def _blend(base, top, mode):
    if mode=="multiply":
        return base*top/255
    if mode=="screen":
        return 255-(255-base)*(255-top)/255
    if mode=="overlay":
        return np.where(base<128,2*base*top/255,255-2*(255-base)*(255-top)/255)
    if mode=="soft":
        return (1-2*top/255)*base*base/255+2*top*base/255
    return top


def _despill(image, alpha):
    """Remove local background chroma only in the semi-transparent fringe."""
    import regions
    work=fit(image,1440).astype(np.float32)
    m=regions.resized(alpha,work.shape[1::-1])
    outside=np.clip(1-1.5*m,0,1)
    r=max(1.25,max(m.shape)*.009)
    weights=soften(outside,r)
    plate=soften(work*outside[...,None],r)/np.maximum(.01,weights[...,None])
    chroma=plate-cv2.cvtColor(plate,cv2.COLOR_RGB2GRAY)[...,None]
    fringe=smoothstep(.03,.28,m)*(1-smoothstep(.63,.99,m))*smoothstep(.025,.18,weights)
    return np.clip(-chroma,-80,80)*(.57*fringe[...,None])


def apply(image, doc, p, faces, source_alpha):
    """Composite in strips and return a matte for transparent output, if any."""
    import regions
    h,w=image.shape[:2]
    opacity=p.get("backOpacity",100)*.01
    if not (p.get("backdrop") or p.get("backImage") or p.get("backTransparent")) or not opacity:
        return source_alpha
    alpha=_keep(doc,p,faces)
    coverage=1-alpha
    spill=_despill(image,alpha) if p.get("backSpill") else None
    transparent=p.get("backTransparent")
    if source_alpha is not None:
        source_alpha=regions.aligned(source_alpha,faces)
    outalpha=np.empty((h,w),np.uint8) if transparent or source_alpha is not None else None
    if not transparent:
        asset_alpha=None
        if p.get("backImage"):
            if p.get("backFill")=="stretch":
                new,mask,_=regions.external(p["backImage"],max(w,h))
            else:
                new,mask=regions.cover_asset(p["backImage"],image.shape)
            if mask is not None:
                asset_alpha=regions.resized(mask,coverage.shape[1::-1])/np.float32(255)
                coverage=coverage*asset_alpha
        else:
            new=regions.gradient(p["backdrop"],p.get("backdropB") or p["backdrop"],min(h,1800))
        retain=_retain(image,coverage,p)
        cast=_cast(alpha,p)
    for start in range(0,h,192):
        pixels=image[start:start+192]
        def part(field):
            return regions.slice_at(field,image.shape,start,len(pixels)).astype(np.float32,copy=False)
        strength=part(coverage)*opacity
        base=pixels.astype(np.float32)
        if spill is not None:
            base=np.clip(base+part(spill)*opacity,0,255)
        if transparent:
            a=1-strength
            if source_alpha is not None:
                # An existing transparent source is an upper bound on opacity.
                a=np.minimum(a,source_alpha[start:start+len(pixels)]/np.float32(255))
            outalpha[start:start+len(pixels)]=np.uint8(np.clip(a*255+.5,0,255))
            if spill is not None:pixels[:]=np.uint8(base+.5)
            continue
        backdrop=part(new)
        target=_blend(base,backdrop,p.get("backBlend"))
        if source_alpha is not None:
            old=source_alpha[start:start+len(pixels)]/np.float32(255)
            # Expanding a cutout cannot bring back RGB in fully transparent
            # pixels. An opaque fill should still cover every missing pixel.
            effective=opacity if asset_alpha is None else opacity*part(asset_alpha)
            strength=np.maximum(strength,(1-old)*effective)
            if target is not backdrop:
                target=backdrop+(target-backdrop)*old[...,None]
        for shadow,mode in ((retain,p.get("retainBlend")),(cast,p.get("shadowBlend"))):
            if shadow is None:continue
            amount=part(shadow)[...,None]
            tint=np.float32([17,19,26]) if shadow is cast else np.float32([0,0,0])
            target=target+(_blend(target,tint,mode)-target)*amount
        if source_alpha is not None:
            # Strength already includes the uncovered fraction. Keep straight
            # RGB in partly transparent exports, even for a zero-alpha source
            # whose unused RGB happens to be black or white.
            combined=np.minimum(1.,old+strength)
            outalpha[start:start+len(pixels)]=np.uint8(combined*255+.5)
            strength=strength/np.maximum(combined,1e-6)
        out=base+(target-base)*strength[...,None]
        pixels[:]=np.uint8(np.clip(out+.5,0,255))
    return None if not transparent and outalpha is not None and outalpha.min()==255 else outalpha


def checker(pixels,alpha):
    """Display transparency without burning the checker into the output."""
    result=pixels.copy()
    x=np.arange(pixels.shape[1])//12
    for i in range(0,len(result),160):
        tile=result[i:i+160]
        y=np.arange(i,i+len(tile))//12
        pattern=(73+((x[None,:]+y[:,None])%2)*24).astype(np.float32)
        a=alpha[i:i+len(tile),:,None]/np.float32(255)
        tile[:]=np.uint8(tile*a+(1-a)*pattern[...,None]+.5)
    return result
