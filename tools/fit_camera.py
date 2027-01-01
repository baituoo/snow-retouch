"""Fit photographic camera controls from local observations of response_chart.cjs.

Run with runtime/python.exe tools/fit_camera.py --write after recording the
chart with the supplied controls. This is a developer utility, never invoked
by the product. No photo or reference image is stored in the fitted models.
"""
import argparse
from pathlib import Path
import sys,json
import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"app"))
import camera, response

LABELS={1:"NN",2:"NC",3:"RP",4:"RN",5:"400",6:"M9",7:"HB",9:"BR",
        10:"Kodak",11:"CC",12:"G7",13:"K64",14:"G12"}
GX,GY=(np.mgrid[0:40,0:48].reshape(2,-1)[::-1]+.5)/np.array([[48.],[40.]])
COUNT=12**3


def sample(folder,key):
    data=(folder/(key+".raw")).read_bytes()
    src=cv2.imdecode(np.frombuffer(data,np.uint8),cv2.IMREAD_COLOR)[:,:,::-1]
    if src.shape[:2]!=(810,814):raise ValueError("Unexpected reference geometry")
    i,j=np.mgrid[-2:3,-2:3].reshape(2,-1)
    y,x=(201+378*GY).astype(int),(7+454*GX).astype(int)
    values=src[y[:,None]+i,x[:,None]+j,:]
    return .65*np.median(values,axis=1)+.35*np.mean(values,axis=1)


def undo_lens(rgb,settings):
    v=settings.get("vignette",0)
    if not v:return rgb
    field=response.lens_falloff((2*GX-1)**2,(2*GY-1)**2,v,settings.get("vignetteMid",50))
    out=rgb.copy()
    for _ in range(5):
        out=np.clip(out+rgb-response.vignette(out.copy(),field),0,255)
    return out


def measurements(folder):
    truth=np.array(json.loads((folder/"patches.json").read_bytes()),np.float64)
    neutral=sample(folder,"chartNeutral")
    if abs(neutral-truth).mean()>2:raise ValueError("Recheck patch alignment")
    records=json.loads((folder/"chart-meta.json").read_bytes())
    for code,label in LABELS.items():
        ctl=camera.DEFAULTS[code]
        record=records["chart"+label]
        assert ctl==record["params"] and record["amount"]==100
        # On this stimulus the observed automatic adjustments were +1, 0,
        # -0.10 EV. Remove them from the fit, keeping future scene WB and
        # exposure and any linked tone curve live in the editor.
        ev=-.10 if ctl.get("autoExposure") else 0.
        wb=.01 if ctl.get("awb") else 0.
        x=response.develop(truth/255,ev,wb,0,0,0,0,0,0,0)*255
        obs=sample(folder,"chart"+label)
        y=undo_lens(np.clip(obs+(truth-neutral)*.56,0,255),ctl)
        if ctl.get("curves"):
            src=np.linspace(0,255,2041)
            dst=response.point_curve(src/255,ctl["curves"]["lum"])*255
            gray=y@np.array([.2126,.7152,.0722])
            y+=np.interp(gray,dst,src)[:,None]-gray[:,None]
        if code==9:y[:]=y.mean(axis=1,keepdims=True)
        yield code,x,np.clip(y,0,255)


def design(x,n):
    r,g,b=(camera.basis(c/255,n) for c in x.T)
    return (b[:,:,None,None]*g[:,None,:,None]*r[:,None,None,:]).reshape(len(x),-1)


def fit(x,y,n,penalty,keep):
    mat=design(x,n)
    diff=y-x
    eye=np.eye(n)
    d=np.diff(eye,n=2,axis=0)
    # Penalize curvature, not slope. Linear ramps and neutral whites are
    # free to tilt and the fitted colour field has no patch boundaries.
    laplace=d.T@d
    regularizer=penalty*sum(np.kron(np.eye(n**i),np.kron(laplace,np.eye(n**(2-i)))) for i in range(3))
    regularizer+=np.eye(n**3)*.002
    weight=np.where(np.arange(len(x))>=COUNT,1.5,1.)
    weight*=1+.7*np.exp(-np.ptp(x,axis=-1)/65)
    wt=weight*keep
    for iteration in range(2):
        wm=mat.T*wt
        solution=np.linalg.solve(wm@mat+regularizer,wm@diff)
        residual=(mat@solution-diff)
        wt=weight*keep/np.sqrt(1+(np.linalg.norm(residual,axis=-1)/13)**2)
    return solution.reshape(n,n,n,3),abs(residual)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--folder",type=Path,default=ROOT/"build"/"preset-match")
    ap.add_argument("--side",type=int,default=10)
    ap.add_argument("--penalty",type=float,default=.017)
    ap.add_argument("--write",action="store_true")
    args=ap.parse_args()
    models={}
    for code,x,y in measurements(args.folder):
        # The 4 secondary ramps use different colours than the main lattice.
        _,res=fit(x,y,args.side,args.penalty,np.arange(len(x))<COUNT)
        coef,full=fit(x,y,args.side,args.penalty,1)
        print(LABELS[code],f"lattice {res[:COUNT].mean():.2f}, ramps {res[COUNT:].mean():.2f}, refit {full.mean():.2f}",flush=True)
        models[str(code)]=np.rint(32*coef).clip(-32767,32767).astype(np.int16)
    if args.write:np.savez_compressed(ROOT/"app"/"camera_response.npz",**models)


if __name__=="__main__":main()
