"""Offline end-to-end check of an installed build using external QA photos."""
from pathlib import Path
import hashlib
import json
import os
import sys
import tempfile

import numpy as np

app=Path(sys.executable).resolve().parent.parent
root=Path(__file__).resolve().parents[1]
output=Path(sys.argv[1]).resolve()
os.environ.update(SNOW_CPU="1",SNOW_THREADS="2",OMP_NUM_THREADS="2",OPENBLAS_NUM_THREADS="1",SNOW_PIXCAKE="")
with tempfile.TemporaryDirectory(dir=output) as tmp:
    os.environ.update(SNOW_PROFILE=tmp,APPDATA=tmp,MPLCONFIGDIR=tmp)
    import engine,vision,selections,anatomy,pixparams,film,shape_model
    assert Path(engine.__file__).resolve().is_relative_to(app)
    assert not (app/"samples").exists()
    results={}
    try:
        for scene in ("lake","courtyard","studio"):
            doc=engine.Document(root/"samples"/(scene+".png"))
            raw=doc.render({},edge=640,before=False)[0]
            rows=pixparams.resolve_local({},doc,include_catalog=True)
            assert len(rows["presets"])==50 and not pixparams.saved_source()
            lookup={r["name"]:r for r in rows["presets"]}
            applied=json.loads((output/"tested-recipes.json").read_bytes())
            assert lookup.keys()==applied.keys()
            tiles=doc.look_tiles(pixparams.manual_looks(rows["styles"],doc))
            assert len(tiles)==6 and len(set(r["thumb"] for r in tiles))==6
            thumbs=doc.film_tiles([(key,85) for key in film.library()])
            assert len(thumbs)==len(set(thumbs.values()))==6
            seen=set()
            results[scene]={}
            for i,(n,params) in enumerate(applied.items(),1):
                source=lookup[n]
                if source.get("cameraNo"):
                    params=source["params"]
                    assert "cameraAuto" in params
                assert not params.get("style")
                frame=doc.render(params,edge=640,before=False)[0]
                assert frame.dtype==np.uint8 and frame.shape==raw.shape
                digest=hashlib.sha256(frame.tobytes()).hexdigest()
                assert digest not in seen,(scene,n,"same as another recipe")
                seen.add(digest)
                score=float(np.abs(frame.astype(np.float32)-raw).mean())
                assert .015<score<115,(n,score)
                results[scene][n]=[digest,round(score,5)]
                if i%10==0:print("PASS",scene,i,"distinct images",flush=True)
            if scene=="lake":
                face=doc.faces[0]
                for key in shape_model.COEFFICIENTS:
                    field=shape_model.response(face,key)
                    assert np.isfinite(field).all() and np.max(np.abs(field))>.05,key
                print("PASS",len(shape_model.COEFFICIENTS),"shape fields",flush=True)
        (output/"tested-renders.json").write_text(json.dumps(results,ensure_ascii=False),"utf8")
        print("PASS 150 full edits, 18 camera previews and 18 filter previews",flush=True)
    finally:
        selections.close()
        anatomy.close()
        vision.close()
