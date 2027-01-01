"""Offline differential measurements of one fixed QA sample. Requires local captures.

Only aggregate errors (no UI captures, landmarks or source pixels) go into reports.
Coordinates in this file describe the comparison viewport, never the editor.
"""
import sys
import os
import json
from pathlib import Path
import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"app"))
os.chdir(ROOT)
import face_tools as ft
import portrait
import vision
from engine import Document

cv2.setNumThreads(2)
FOLDER=ROOT/"build/portrait-measure"
SCALE=1.25
OFFSET=np.float32([377.49,-201.08])
CONTROLS={
    "slim100":{"slim":100},"slim50":{"slim":50},"slim24":{"slim":24},
    "right100":{"slim":0,"slimRight":100},
    "temple100":{"temple":100},"cheekN100":{"cheek":-100},"jawN100":{"jaw":-100},
    "outline100":{"outline":100},"small100":{"smallFace":100},"vshape100":{"vshape":100},
    "widthN100":{"faceWidth":-100},"short100":{"shortFace":100},"hairlineN100":{"hairline":-100},
    "midN100":{"midFace":-100},"lowerN100":{"lowerFace":-100},"chinN100":{"chin":-100},
    "chinInN100":{"chinIn":-100},"pitch100":{"pitch":100},"yaw100":{"yaw":100},"roll100":{"roll":100},
    "eyeSize100":{"enlarge":100},"jawFix":{"jawFix":100},"jawLight":{"jawFix":100,"jawContour":0},
    "lift1":{"liftTotal":1,"liftContour":30,"liftEyes":45,"liftMid":50,"liftMouth":45},
    "lift2":{"liftTotal":2,"liftContour":70,"liftEyes":90,"liftMid":90,"liftMouth":90}
}
acc={}
for name,k,n in zip(("liftContour50","liftPlusEyes","liftPlusMid","liftPlusMouth"),
                    ("liftContour","liftEyes","liftMid","liftMouth"),(50,70,70,70)):
    acc[k]=n
    CONTROLS[name]=acc.copy()
TILES=json.loads((ROOT/"frontend/recipes.json").read_text(encoding="utf8"))["faces"]
for i,row in enumerate(TILES[1:],1):
    CONTROLS[f"face{i}"]=row["params"]
CONTROLS["face1mid"]={k:int(v*49/100) for k,v in CONTROLS["face1"].items()}

def capture(name,gray=False):
    return cv2.imdecode(np.fromfile(FOLDER/(name+".raw"),np.uint8),
                        cv2.IMREAD_GRAYSCALE if gray else cv2.IMREAD_COLOR)[:966,:670].copy()

def face():
    cache=FOLDER/"analysis.npz"
    doc=Document(ROOT/"samples/lake.png")
    if cache.is_file():
        data=np.load(cache,allow_pickle=False)
        f=portrait.Face(doc.image,data["points"],data["mask"])
    else:
        points,masks=vision.analyze(doc.image)
        mask=cv2.resize(masks[:,:,2],doc.image.shape[1::-1])
        f=portrait.Face(doc.image,points[0],mask)
        np.savez_compressed(cache,points=points[0],mask=mask)
    return doc.image,f

def correspondences(name,baseline="base"):
    # Estimate inverse flow. Dense initialization disambiguates long motion.
    # Reject patches that fail the return trip or have no identifiable texture.
    cache=FOLDER/("flow-"+baseline+"-"+name+".npz")
    if cache.is_file():
        data=np.load(cache,allow_pickle=False)
        return data["p"],data["q"],data["error"]
    a,b=capture(name,True),capture(baseline,True)
    flow=cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    flow.setFinestScale(0)
    dense=flow.calc(a,b,None)
    y,x=np.mgrid[200:899:5,30:645:5]
    p=np.float32(np.stack([x,y],axis=-1).reshape(-1,2))
    initial=p+dense[y,x].reshape(-1,2)
    opts=dict(winSize=(19,19),maxLevel=1,criteria=(3,25,.01),
              flags=cv2.OPTFLOW_USE_INITIAL_FLOW,minEigThreshold=1.5e-5)
    q,found,e1=cv2.calcOpticalFlowPyrLK(a,b,p,initial.copy(),**opts)
    rev,found2,e2=cv2.calcOpticalFlowPyrLK(b,a,q,p.copy(),**opts)
    error=e1.ravel()
    ok=(found.ravel()>0)&(found2.ravel()>0)&(np.linalg.norm(rev-p,axis=1)<.64)&(error<8)
    ok&=(np.linalg.norm(initial-q,axis=1)<6)&(q[:,0]>17)&(q[:,0]<658)&(q[:,1]>180)&(q[:,1]<943)
    p,q,error=p[ok],q[ok],error[ok]
    np.savez_compressed(cache,p=p,q=q,error=error)
    return p,q,error

def observations(f,name,baseline="base"):
    p,q,error=correspondences(name,baseline)
    ratio=np.float32([f.w/(f.box[2]-f.box[0]),f.h/(f.box[3]-f.box[1])])
    local=(p*SCALE+OFFSET-np.float32(f.box[:2]))*ratio
    return local,(q-p)*SCALE*ratio,error

def predict(f,params,local):
    field=f.combined_shape(params)
    field=portrait.limit_shape(field,f.mesh.width)
    field=cv2.resize(field,(f.w,f.h),interpolation=cv2.INTER_CUBIC)
    field*=np.float32([f.w/f.mesh.w,f.h/f.mesh.h])
    return cv2.remap(field,local[:,0].copy(),local[:,1].copy(),cv2.INTER_LINEAR)[:,0]

def evaluate(f,name,params):
    local,obs,err=observations(f,name)
    # One fixed assessment region, independent of frame padding.
    origin=(f.points[33]+f.points[263])/2
    rel=(local-origin)@np.float32(ft.axes(f.points)).T/f.width
    inside=(abs(rel[:,0])<.665)&(rel[:,1]>-.623)&(rel[:,1]<.905)
    scale=f.width/359.782
    obs=obs/scale
    pred=predict(f,params,local)/scale
    mag=np.linalg.norm(obs,axis=-1)
    diff=np.linalg.norm(pred-obs,axis=-1)
    moved=inside&(mag>1)
    mm=np.mean(mag[inside])
    return dict(count=int(inside.sum()),moved=int(moved.sum()),motion=float(mm),
        peak=float(np.percentile(mag[inside],99)),mae=float(np.mean(diff[inside])),
        p90=float(np.percentile(diff[inside],90)),
        moved_mae=float(np.mean(diff[moved])) if moved.any() else 0)

def report(dest=None):
    _,f=face()
    results={}
    print("control        n>1     mean    peak       err     p90    err>1",flush=True)
    for n,params in CONTROLS.items():
        if not (FOLDER/(n+".raw")).is_file():continue
        v=results[n]=evaluate(f,n,params)
        print(f"{n:15} {v['moved']:5}   {v['motion']:5.2f}   {v['peak']:5.2f}     {v['mae']:5.2f}   {v['p90']:5.2f}    {v['moved_mae']:5.2f}",flush=True)
    if dest:
        (FOLDER/(dest+".json")).write_text(json.dumps(results,indent=2),encoding="utf8")
    return results

if __name__=="__main__":
    try:
        report(sys.argv[1] if len(sys.argv)>1 else None)
    finally:
        vision.close()
