"""Fit dimensionless radial responses on single-control QA comparisons.

The seven combined face recipes and intermediate slim values stay out of
the fit. Run manually with --write after inspecting held-out errors.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from measure_portrait import *
import shape_model as model

SOURCES={next(iter(params)):(name,"base",next(iter(params.values())))
         for name,params in CONTROLS.items() if len(params)==1 and abs(next(iter(params.values())))==100
         and next(iter(params)) in {*model.SIDE,*model.BROAD}}
SOURCES.update(liftContour=("liftContour50","base",50),liftEyes=("liftPlusEyes","liftContour50",70),
               liftMid=("liftPlusMid","liftPlusEyes",70),liftMouth=("liftPlusMouth","liftPlusMid",70),
               jawFix=("jawFix","jawLight",100))

def fit(f,key,reg=3.5):
    name,ref,value=SOURCES[key]
    a,b,e=observations(f,name,ref)
    origin,rot,unit,marks=model.geometry(f.points,f.width)
    x=(a-origin)@rot/unit
    y=b@rot*(100/value/unit)
    # Saturation only matters at very large cumulative strengths.
    rows=list(model.components(key,marks,x))
    coeffs=np.zeros(len(rows))
    for dim in (0,1):
        indexes=[i for i,(_,is_x,_) in enumerate(rows) if int(not is_x)==dim]
        X=np.stack([rows[i][0] for i in indexes],axis=1).astype(np.float64)
        penalty=np.diag([reg*(3. if rows[i][2] else 1.) for i in indexes])
        z=y[:,dim].astype(np.float64)
        confidence=(1./(1.+e/5))*np.where(np.linalg.norm(y,axis=1)>.002,1.8,1.)
        weights=confidence
        for _ in range(4):
            weighted=X.T*weights
            coef=np.linalg.solve(weighted@X+penalty,weighted@z)
            residual=np.abs(X@coef-z)
            weights=confidence*(1+(residual/.004)**2)**-.5
        coeffs[indexes]=coef
    return np.rint(coeffs*10000).astype(int).tolist()

if __name__=="__main__":
    _,f=face()
    fitted={k:fit(f,k) for k in SOURCES}
    assert set(fitted)==set(model.SIDE)|set(model.BROAD)
    print("Shape responses",len(fitted),"coefficient count",sum(map(len,fitted.values())))
    if "--write" in sys.argv:
        path=ROOT/"app/shape_response.json"
        path.write_text(json.dumps(fitted,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf8")
