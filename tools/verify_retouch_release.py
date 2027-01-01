"""Reproduce the saved same-photo run with the extracted portable runtime.

Run after tools/package.py. The local working captures, reports, and exported
test images stay outside the extracted product. No running editor is required.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"build"/"preset-match"
TITLE="像素雪糕"


def digest(file):
    with file.open("rb") as fd:
        return hashlib.file_digest(fd,"sha256").hexdigest()


def verify():
    archive=ROOT/(TITLE+"-Windows-x64.zip")
    sha=digest(archive)
    assert sha==(ROOT/(archive.name+".sha256")).read_text("utf8").split()[0]
    target=ROOT/"build"/"release-check"/sha[:12]
    release=target/TITLE
    report=json.loads((ROOT/"docs/人像模型核查.json").read_bytes())
    version=report["result"]["snow_build"]
    assert version in (ROOT/"build/ReleaseInfo.cs").read_text("utf8")
    assert version==json.loads((DATA/"compare-metrics.json").read_bytes())["version"]
    with ZipFile(archive) as z:
        names=z.namelist()
        assert not any(n.endswith((".raw",".rgb","祛痘与磨皮同图对照.html","湖边样片磨皮对照.png"))
                       or "pixcook" in n.lower() for n in names)
        for file in (TITLE+".exe","app/camera.py","app/color.py","app/complexion.py","app/portrait.py",
                     "app/pixparams.py","app/preset_fixed.json","app/ui/editor.js","docs/新版祛痘局部对照.png",
                     "app/face_tools.py","app/blemishes.py","models/skin.onnx","models/spots.onnx"):
            with z.open(TITLE+"/"+file) as f:
                saved=hashlib.file_digest(f,"sha256").hexdigest()
            assert digest(ROOT/file)==digest(release/file)==saved,file
            if file.startswith("models/"):
                assert saved==report["existing_snow_assets"][Path(file).name]["sha256"]
    print(version,sha,len(names),"entries; both ONNX hashes unchanged",flush=True)
    for mode in ("cpu","device"):
        out=target/("qa-"+mode)
        out.mkdir(exist_ok=True)
        env={**os.environ,"SNOW_CPU":"1" if mode=="cpu" else "0","SNOW_THREADS":"3","OMP_NUM_THREADS":"2",
             "SNOW_PROFILE":str(out),"APPDATA":str(out),"SNOW_PIXCAKE":"","MPLCONFIGDIR":str(out/"plot")}
        command=[str(release/"runtime/python.exe"),"-B","-X","utf8",str(Path(__file__).resolve()),mode]
        with (out/"results.log").open("wb") as log:
            task=subprocess.run(command,env=env,cwd=release,stdout=log,stderr=subprocess.STDOUT,
                                timeout=600,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        print((out/"results.log").read_text("utf8",errors="replace"),flush=True)
        task.check_returncode()


def compare(mode):
    import numpy as np
    from PIL import Image
    import anatomy,engine,vision,selections,pixparams
    def exact(a,b,context):
        # Distribution strips NumPy's own test suite, so np.testing is unavailable.
        if a.shape!=b.shape or a.dtype!=b.dtype:
            raise AssertionError((context,a.shape,b.shape,a.dtype,b.dtype))
        if not np.array_equal(a,b):
            d=np.abs(a.astype(np.int16)-b)
            raise AssertionError((context,int(np.count_nonzero(d)),float(d.mean()),int(d.max())))
    root=Path.cwd()
    assert Path(engine.__file__).resolve().parent==root/"app"
    assert Path(vision.ROOT).resolve()==root and Path(sys.executable).resolve().parent==root/"runtime"
    assert not pixparams.saved_source()
    catalog={r["name"]:r for r in pixparams.bundled()[0]}
    for suffix in ("富士NC","富士NN","理光正片","理光负片","全能400"):
        entry=catalog["胶片人像-"+suffix]
        assert {"chestLift","crownTop"}.issubset(entry["retain"])
        assert "style" not in entry["params"]
    target=Path(os.environ["SNOW_PROFILE"])
    metrics=json.loads((DATA/"compare-metrics.json").read_bytes())
    checked=0
    try:
        for group in metrics["groups"]:
            who=group["id"]
            if mode!="cpu" and who!="main":
                continue
            path=root/"samples"/group["sample"]
            assert digest(path)==group["sha256"]
            doc=engine.Document(path)
            for column in ([2,3] if mode=="cpu" else [3]):
                folder=DATA/group["rows"][0]["files"][column].split("/")[0]
                params=json.loads((folder/("params.json" if who=="main" else who+"Params.json")).read_bytes())
                for row in group["rows"]:
                    key=row["id"]
                    if mode!="cpu" and key not in ("nc","cream","lake"):continue
                    rgb=doc.render(params[key],edge=1600,before=False)[0]
                    with Image.open(DATA/row["files"][column]) as img:
                        ref=np.asarray(img.convert("RGB"))
                    if mode=="cpu":
                        exact(rgb,ref,(who,key,column))
                    else:
                        err=np.abs(rgb.astype(np.int16)-ref)
                        print("Device/CPU",vision.device_label(),key,"mean",round(float(err.mean()),5),"max",int(err.max()),flush=True)
                        assert float(err.mean())<.5
                    checked+=1
                print(mode,who,folder.name,checked,"compared",flush=True)
            if who=="main":
                cream=next(row["params"] for row in pixparams.bundled()[0] if row["name"]=="奶油肌")
                effect=dict(repair=100,smooth=50,faceFrequency=50,moistSkin=50)
                for idx,p in enumerate((cream,effect)):
                    rgb=doc.render(p,edge=1536,before=False)[0]
                    exact(rgb,doc.render(p,full=True,before=False)[0],(mode,"export",idx))
                    for fmt in (("png","tif","jpg","webp") if mode=="cpu" and idx==0 else ("png",)):
                        result=doc.export(p,target,{"format":fmt,"quality":97})
                        with Image.open(result["path"]) as img:
                            encoded=np.asarray(img.convert("RGB"))
                        assert encoded.shape==rgb.shape
                        err=float(np.abs(encoded.astype(np.int16)-rgb).mean())
                        if fmt in ("png","tif"):assert err==0
                        else:assert err<4
                        print(mode,"export",idx,fmt,round(err,5),flush=True)
                if mode!="cpu":
                    print("Providers",vision.net("skin.onnx").get_providers(),vision.net("spots.onnx").get_providers(),flush=True)
            assert digest(path)==group["sha256"]
            del doc
        assert checked==(36 if mode=="cpu" else 3)
    finally:
        selections.close()
        anatomy.close()
        vision.close()


if __name__=="__main__":
    if len(sys.argv)==1:verify()
    elif sys.argv[1] in ("cpu","device"):compare(sys.argv[1])
    else:raise ValueError("unknown mode")
