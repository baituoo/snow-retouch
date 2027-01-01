"""Compare signed local retouch changes on the included lake sample.

Outputs aggregate errors only. Reads the same local reference frames used by
measure_portrait. Original captions, screen captures and files never ship.
"""
from pathlib import Path
import sys
import os
import json
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import measure_portrait as qa
from measure_portrait import cv2,np,vision,portrait,ft,FOLDER

CASES={"repair100":{"repair":100},"repair50":{"repair":50},
       "acne100":{"repair":100,"repairSpot":0},
       "spot100":{"repair":100,"repairAcne":0},
       "detail100":{"repair":100,"repairDetail":100},
       "detail60":{"repair":100,"repairDetail":60},
       "none":{"repair":100,"repairAcne":0,"repairSpot":0},
       "mole":{"moles":100}}
POINTS=((193,532),(446,541),(459,589),(402,488),(326,681))
def sample(f,t):
    x,y=f.box[:2]
    scale=np.float32([f.w/(f.box[2]-x),f.h/(f.box[3]-y)])
    return (np.float32(t)*qa.SCALE+qa.OFFSET-np.float32([x,y]))*scale
def scene(image):
    y,x=np.mgrid[0:966,0:670].astype(np.float32)
    return cv2.remap(image[:,:,::-1],x*qa.SCALE+qa.OFFSET[0],y*qa.SCALE+qa.OFFSET[1],cv2.INTER_LINEAR)
def target(name):
    return qa.capture(name).astype(np.float32)-qa.capture("skinBase")
def signal(d):
    return cv2.GaussianBlur(d,(7,7),1.05)
def region():
    # The assessment mask is independent of either retouch model.
    y,x=np.mgrid[0:966,0:670]
    return ((x-328-.16*(y-495))/164)**2+((y-490)/214)**2<1
def zones(a,r=4):
    return np.float32([np.mean(np.abs(a[y-r:y+r,x-r:x+r])) for x,y in POINTS])
def projected(f,v):
    y,x=np.mgrid[0:966,0:670].astype(np.float32)
    uv=sample(f,np.stack([x,y],axis=-1))
    return cv2.remap(v,uv,None,cv2.INTER_LINEAR)
def evaluate(img,f,name,params):
    output=img.copy()
    f.apply(output,params)
    estimate=scene(output).astype(np.float32)-scene(img)
    ref=target(name)
    a,b=signal(estimate),signal(ref)
    energy=np.mean(abs(b),axis=2)
    area=region()
    active=area&(energy>4)
    miss=area&(energy<1.25)
    err=np.mean(abs(a-b),axis=2)
    def avg(v):return float(np.mean(v)) if len(v) else 0.
    return dict(count=int(active.sum()),image_mae=avg(err[area]),edited_mae=avg(err[active]),
                unedited_mae=avg(err[miss]),real_edited=avg(energy[active]),
                measured=zones(ref).tolist(),predicted=zones(estimate).tolist())
def original_face(img):
    import importlib.util
    path=ROOT/"build/pre-face-calibration/app"
    def load(name):
        spec=importlib.util.spec_from_file_location("previous_"+name,path/(name+".py"))
        mod=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    before=sys.modules["face_tools"]
    try:
        sys.modules["face_tools"]=load("face_tools")
        old=load("portrait")
    finally:sys.modules["face_tools"]=before
    data=np.load(FOLDER/"analysis.npz",allow_pickle=False)
    return old.Face(img,data["points"],data["mask"])

def report(suffix="after"):
    img,f=qa.face()
    if suffix=="before":f=original_face(img)
    results={}
    print("control       pixels     area   active other     original       ->         measured")
    for n,v in CASES.items():
        t=results[n]=evaluate(img,f,n,v)
        print(f"{n:12} {t['count']:6}    {t['image_mae']:.2f}   {t['edited_mae']:.2f}   {t['unedited_mae']:.2f}  ",
              np.round(t["measured"],1),"->",np.round(t["predicted"],1))
    (FOLDER/("skin-"+suffix+".json")).write_text(json.dumps(results,indent=2),encoding="utf8")
    return results
if __name__=="__main__":
    try:report(*sys.argv[1:2])
    finally:vision.close()
