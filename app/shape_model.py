"""Smooth inverse displacement on an eye-aligned, face-relative mesh.

These are our own compact radial-basis models, calibrated from screen-space
motion. No stored pictures, landmarks, binary effects or per-photo overrides.
The two sides share coefficients. A foreshortening term modulates them by pose.
"""
from pathlib import Path
import json
import cv2
import numpy as np

COEFFICIENTS=json.loads(Path(__file__).with_name("shape_response.json").read_text("utf8"))
# Features below use the mesh indices at the temples, cheeks, jaw, lips, etc.
# Radii and offsets are fractions of face width/height, in local axes.
EDGE=((21,251),(162,389),(127,356),(234,454),(93,323),(132,361),(58,288),
      (172,397),(136,365),(150,379),(149,378),(176,400),(148,377))

def arc(start,end,rx,ry,dx=0,dy=0):
    return tuple((a,b,rx,ry,dx,dy) for a,b in EDGE[start:end])

SIDE={
    "slim":arc(1,9,.246,.287,-.012)+arc(9,12,.166,.202,-.006,-.008)
           +arc(4,9,.172,.208,-.096)+arc(5,9,.19,.22,.086),
    "temple":arc(0,4,.17,.165)+arc(0,3,.15,.19,-.054),
    "cheek":arc(1,6,.158,.202)+arc(2,5,.158,.193,-.071),
    "jaw":arc(4,10,.193,.21)+arc(6,10,.165,.192,-.068),
    "vshape":arc(6,12,.192,.19)+arc(7,11,.154,.18,-.07,-.04),
    "faceWidth":arc(0,11,.204,.254)+arc(0,9,.166,.233,-.088)
                +arc(3,10,.168,.238,.068),
    "outline":arc(0,12,.156,.172)+arc(8,13,.166,.131,-.036,-.032),
    "liftContour":arc(3,11,.157,.204)+arc(6,11,.138,.155,-.067,-.032),
    "liftMid":((205,425,.218,.195),(50,280,.16,.174),(117,346,.17,.143),
               (123,352,.164,.118),(187,411,.133,.16),(203,423,.123,.114)),
    "liftEyes":((33,263,.13,.113),(159,386,.13,.096),(133,362,.116,.113),
                (70,300,.18,.13),(145,374,.151,.097,0,.03)),
    "liftMouth":((61,291,.11,.103),(57,287,.147,.114),(212,432,.102,.146),
                 (84,314,.101,.105),(37,267,.108,.089)),
}

# Uniform controls in a frame whose upper and lower spans follow the
# observed forehead and chin. A negative y lies above the outer eye corners.
def grid(xs,ys,rx,ry):
    return tuple((x,y,rx,ry) for x in xs for y in ys)

HEAD=grid((0,.235,.458,.62),(-.445,-.218,0,.237,.47,.703,.912),.408,.405)
THIRDS=grid((0,.235,.462,.655),(.154,.338,.555,.754,.923),.375,.316)
BROAD={
    "smallFace":HEAD+grid((.79,),(-.16,.15,.45),.39,.45),
    "pitch":HEAD+grid((0,.176),(.178,.322),.208,.212),
    "yaw":HEAD+grid((0,.176),(.178,.322),.208,.212),
    "roll":HEAD,
    "shortFace":THIRDS+grid((.822,),(.37,.644),.355,.343),
    "midFace":THIRDS+grid((0,.27,.494),(.105,.204),.31,.17),
    "lowerFace":grid((0,.225,.411,.58),(.44,.593,.751,.902),.353,.269),
    "chinIn":grid((0,.225,.411,.58),(.49,.64,.77,.903),.331,.249),
    "chin":grid((0,.155,.318),(.582,.711,.822,.92),.245,.194),
    "hairline":grid((0,.21,.41,.57),(-.568,-.413,-.25,-.128),.322,.247),
    "jawFix":grid((0,.16,.305),(.448,.55,.698,.823),.237,.202),
}

def geometry(p,width):
    ex=p[263]-p[33]
    ex=ex/max(1,np.linalg.norm(ex))
    rotation=np.float32([ex,[-ex[1],ex[0]]]).T
    origin=.5*(p[33]+p[263])
    # Do not use an axis-aligned bounding box as a width on a tilted head.
    span=np.linalg.norm(p[454]-p[234])
    unit=max(1.,float(np.clip(span/.931,width*.73,width*1.1)))
    marks=(p-origin)@rotation/unit
    return origin,rotation,unit,marks

def components(key,marks,xy,side=None):
    """Return paired displacement basis functions for a single control.

    dx normally mirrors across the sagittal plane. For yaw and roll it
    maintains its direction and dy mirrors. Combined with the pose terms
    this makes flipping a photo and exchanging L/R commute.
    """
    x,y=xy.T
    pose=float(np.clip((marks[454,0]+marks[234,0])/.244,-1.16,1.16))
    top=float(np.clip(-marks[10,1]/.365,.72,1.35))
    bottom=float(np.clip(marks[152,1]/.79,.76,1.25))
    odd_x=key not in ("roll","yaw")
    broad=key in BROAD
    for node in BROAD[key] if broad else SIDE[key]:
        pair=[]
        for n,sign in enumerate((-1,1)):
            if side is not None and n!=side:
                pair.append(0.)
                continue
            scale=float(np.clip(abs(marks[(234,454)[n],0])/.465,.63,1.37))
            if broad:
                u,v,rx,ry=node
                sy=top if v<0 else bottom
                # Shift the centre axis gently with the visible facial outline.
                base=marks[10,0] if v<0 else marks[152,0]
                centre=base*min(1.,abs(v)/(.365 if v<0 else .79))
                cx=centre+sign*u*(1+.64*(scale-1.))
                cy=v*sy
                sx=1+.44*(scale-1.) if u else 1.
            else:
                a,b,rx,ry,ox,oy=node if len(node)==6 else (*node,0,0)
                cx,cy=marks[(a,b)[n]]
                cx+=sign*ox
                cy+=oy
                sy=1+.48*(bottom-1.)
                sx=1+.69*(scale-1.)
            q=1-((x-cx)/(rx*sx))**2-((y-cy)/(ry*sy))**2
            pair.append(np.maximum(q,0)**2)
        both=pair[1]+pair[0]
        diff=pair[1]-pair[0]
        if broad and node[0]==0:
            yield both*.5,not odd_x,False
            yield both*(.5*pose),odd_x,True
        else:
            yield diff,odd_x,False
            yield both,not odd_x,False
            yield both*pose,odd_x,True
            yield diff*pose,not odd_x,True

def response(face,key,side=None):
    # Interpolate a coarse, continuous field, not the image. The original
    # resolution is sampled only once, after adding all active controls.
    origin,rot,unit,marks=geometry(face.points,face.width)
    ratio=min(1.,128./max(face.w,face.h))
    w,h=max(2,round(face.w*ratio)),max(2,round(face.h*ratio))
    y,x=np.indices((h,w),np.float32)
    pos=np.stack(((x+.5)*face.w/w-.5,(y+.5)*face.h/h-.5),axis=-1)
    coords=(pos.reshape(-1,2)-origin)@rot/unit
    delta=np.zeros_like(coords)
    for coefficient,(values,is_x,_) in zip(COEFFICIENTS[key],components(key,marks,coords,side),strict=True):
        if coefficient:delta[:,0 if is_x else 1]+=coefficient*values
    values=((delta*(unit/10000.))@rot.T).reshape(h,w,2)
    return cv2.resize(values,(face.w,face.h),interpolation=cv2.INTER_CUBIC)
