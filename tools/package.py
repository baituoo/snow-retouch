"""Create and verify a portable local build. Run from the project folder with the bundled Python."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED, ZIP_STORED
import hashlib
import os
import posixpath
import re
import subprocess
import sys
import shutil
import json

ROOT=Path(__file__).resolve().parents[1]
BUILD=ROOT/"build"
TITLE="像素雪糕"
PORTABLE=ROOT/(TITLE+"-Windows-x64.zip")
MODELS={"garment.onnx","landscape.onnx","pet.tflite","point.tflite","face.task","pose.task","hand.task","matte.onnx","skin.onnx","spots.onnx","segment.tflite","yunet.onnx"}
SAMPLES={"lake.png","studio.png","courtyard.png"}
ENTRY=("像素雪糕.exe","app/index.html","app/snow.ico","app/ui/editor.css","app/ui/editor.js",
       "app/ui/editor.js.LEGAL.txt","app/films.json","app/flags.json","app/shape_response.json","app/skin_tones.json",
       "app/camera_response.npz","app/camera_controls.json","app/preset_catalog.json","app/preset_fixed.json","app/look_catalog.json","app/look_medians.json","app/look_bands.json","app/hair_tones.json","README.md","requirements.txt",
       "docs/新版预设演示.mp4","docs/预设核对.md","docs/新版胶片.png","docs/新版参数.png","docs/新版对照.png","docs/新版同步.png","docs/新版衣物.png","docs/新版旅拍.png","docs/新版蒙版.png","docs/新版曲线.png","docs/新版滤镜.png",
       "docs/祛瑕疵参数置灰.png","docs/祛瑕疵参数展开.png","docs/分类重置.png")
SCREENSHOTS="直方图 半屏调色 半屏调色带名称 局部预设 局部主体 局部编辑 局部背景 局部自定义 半屏局部 贴靠 眼睛增强 面部丰盈 皮肤颜色 全身美型 妆容增强 唇妆增强 色彩风格 相机风格 黑白 油画 写真 面部重塑 左右瘦脸 分区提拉 祛斑祛痘 祛痘局部对照 小脸唇部蒙版".split()
ENTRY+=("docs/同图预设结果.md","docs/局部调色.md","docs/人像实测.md","docs/直方图新旧对照.png")+tuple("docs/新版"+name+".png" for name in SCREENSHOTS)
MODULES="anatomy camera shape_model selections blemishes brushes catalog chroma color response complexion culling engine face_tools film geometry layers photos pixparams portrait preset_io preset_store regions look_cache vision worker".split()
EXCLUDE={"__pycache__",".git","tests","test","testing-data","benchmarks"}
def inputs():
    for entry in ENTRY:yield ROOT/entry
    for name in MODULES:yield ROOT/"app"/(name+".py")
    for model in MODELS:yield ROOT/"models"/model
    for sample in SAMPLES:yield ROOT/"samples"/sample
    yield from (ROOT/"licenses").glob("*.txt")
    sub=ROOT/"runtime"
    for base,dirs,files in os.walk(sub,followlinks=False):
        dirs[:]=[d for d in dirs if d not in EXCLUDE]
        for name in files:
            file=Path(base)/name
            if file.suffix.lower() in (".pyc",".whl",".pyo",".log",".db",".sqlite",".tmp",".pdb"):continue
            if name in ("direct_url.json","RECORD") or file.parent==sub/"Lib/site-packages/bin":continue
            yield file


def sha(file):
    with file.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


def assemble():
    BUILD.mkdir(exist_ok=True)
    tmp=BUILD/"release.zip.tmp"
    hits=sorted(set(inputs()))
    manifest={}
    size=0
    if b"remote-debugging-port" in (ROOT/"像素雪糕.exe").read_bytes().replace(b"\0",b""):
        raise RuntimeError("QA host selected")
    with ZipFile(tmp,"w",compression=ZIP_DEFLATED,compresslevel=5) as archive:
        for f in hits:
            if not f.is_file() or f.is_symlink() or not f.resolve().is_relative_to(ROOT):
                raise RuntimeError(f"Missing or invalid file: {f}")
            name=f.relative_to(ROOT).as_posix()
            manifest[name]=sha(f)
            size+=f.stat().st_size
            mode=ZIP_STORED if f.suffix.lower() in (".mp4",".zip",".png",".jpeg",".jpg",".gz",".woff2") else ZIP_DEFLATED
            archive.write(f,TITLE+"/"+name,compress_type=mode)
        archive.writestr(TITLE+"/SHA256SUMS.txt","".join(f"{digest}  {name}\n" for name,digest in manifest.items()))
    print(f"Packaged {len(hits)} files, {size/2**20:.1f} MiB -> {tmp.stat().st_size/2**20:.1f} MiB",flush=True)
    verify(tmp)
    tmp.replace(PORTABLE)
    (ROOT/(PORTABLE.name+".sha256")).write_text(sha(PORTABLE)+"  "+PORTABLE.name+"\n","utf8")
    print(PORTABLE)


def verify_inventory(z):
    """The portable build cannot depend on files left in the developer folder."""
    names=set(z.namelist())
    expected={TITLE+"/"+file.relative_to(ROOT).as_posix() for file in inputs()}
    manifest=TITLE+"/SHA256SUMS.txt"
    if len(names)!=len(z.infolist()) or names!=expected|{manifest}:
        raise ValueError("Duplicate, missing, or unlisted archive member")
    if any(re.search(r"(?i)\.(?:sqlite|db|raw|rgb|log|pdb|tmp)$|preset-match|同图预设实测|同图预设对照|祛痘与磨皮同图对照|湖边样片磨皮对照|local-numeric-presets|/build/",name) for name in names):
        raise ValueError("Private or test-only material in public archive")
    items=z.read(manifest).decode("utf8").splitlines()
    covered={TITLE+"/"+line.split("  ",1)[1] for line in items}
    if len(items)!=len(expected) or covered!=expected:
        raise ValueError("Manifest does not cover the entire release")
    for entry in ENTRY:
        if not entry.endswith(".md"):continue
        file=TITLE+"/"+entry
        for uri in re.findall(r"\]\(([^)]+)\)",z.read(file).decode("utf8")):
            if uri.startswith(("https://","http://","#")):continue
            link=posixpath.normpath(posixpath.join(posixpath.dirname(file),uri.split("#",1)[0]))
            if link not in names:
                raise ValueError(f"Missing documentation target: {file} -> {uri}")


def verify(archive):
    # Check exact content, then run the portable worker from its own directory and a fresh profile.
    target=BUILD/"release-check"/sha(archive)[:12]
    target.mkdir(parents=True,exist_ok=True)
    with ZipFile(archive) as z:
        verify_inventory(z)
        for info in z.infolist():
            if not info.filename.startswith(TITLE+"/") or not (target/info.filename).resolve().is_relative_to(target):
                raise RuntimeError("Invalid member name")
        z.extractall(target)
    app=target/TITLE
    lines=(app/"SHA256SUMS.txt").read_text("utf8").splitlines()
    for row in lines:
        digest,name=row.split("  ",1)
        if not (app/name).resolve().is_relative_to(app) or sha(app/name)!=digest:
            raise RuntimeError("Checksum mismatch: "+name)
    assert sha(app/"像素雪糕.exe")==sha(ROOT/"像素雪糕.exe")
    env={**os.environ,"SNOW_CPU":"1","SNOW_PROFILE":str(target/"check-profile"),"MPLCONFIGDIR":str(target/"fonts"),
         "APPDATA":str(target/"check-profile"),"SNOW_PIXCAKE":"","SNOW_THREADS":"2","OMP_NUM_THREADS":"2"}
    stacks={name:{"type":"stack","components":[{"type":name,"person":-1,"feather":0}]} for name in ("subject","water","top","pet","skin")}
    stacks["smart"]={"type":"stack","components":[{"type":"smart","points":[[.34,.86]]}]}
    colors={"exposure":155,"warmth":35,"hsl":{"0":[18,24,22]},
            "colorEditor":{"sample":[185,81,46],"soft":13,"light":14,"h":55}}
    commands=[{"op":"init"},{"op":"library"},{"op":"importBook","name":"校验.json",
               "text":json.dumps({"Common":{"Params":[{"pf":3000,"fe":.54}]}})},
              {"op":"proof","path":str(app/"samples/lake.png"),"params":{"repair":68,"repairAcne":51,
                  "repairSpot":51,"repairDetail":100,"style":"ft79","strength":57,"eyes":30,"eyeWhite":43},"compare":True},
              {"op":"localPresets","path":str(app/"samples/lake.png")},
              {"op":"retargetAI","path":str(app/"samples/courtyard.png"),"aiLook":1,"recipe":"旅拍-湖蓝微光"},
              {"op":"retargetAI","path":str(app/"samples/studio.png"),"aiLook":1,"recipe":"旅拍-湖蓝微光"},
              {"op":"maskTiles","path":str(app/"samples/lake.png"),"parts":{},"stacks":stacks},
              {"op":"preview","path":str(app/"samples/lake.png"),"before":False,"edge":576,
               "params":{"slim":52,"eyes":40,"eyeWhite":80,"eyeWhiteRight":100,"legLength":17,
                         "masks":[dict(stacks["water"],contrast=15),dict(stacks["top"],warmth=30)]}},
              {"op":"preview","path":str(app/"samples/lake.png"),"before":False,"edge":576,
               "show":"area:lips:0","params":{"smallFace":100}},
              {"op":"sampleOriginal","path":str(app/"samples/lake.png"),"faceRevision":"not-cached",
               "coords":[.504,.516],"sourceEdge":576,"params":{"smallFace":100}},
              {"op":"preview","path":str(app/"samples/lake.png"),"before":False,"edge":620,"params":colors},
              {"op":"preview","path":str(app/"samples/lake.png"),"before":False,"edge":620,"show":"colors","params":colors},
              {"op":"preview","path":str(app/"samples/lake.png"),"before":False,"edge":900,"params":{"repair":100}},
              {"op":"preview","path":str(app/"samples/lake.png"),"before":False,"edge":900,
               "params":{"repair":100,"smooth":50,"faceFrequency":50,"moistSkin":50}},
              {"op":"preview","path":str(app/"samples/lake.png"),"before":False,"edge":900,"params":{"repair":100}},
              {"op":"shutdown"}]
    payload="".join(json.dumps(dict(message,id=i))+"\n" for i,message in enumerate(commands))
    task=subprocess.run([str(app/"runtime/python.exe"),"-B","-u","-X","utf8","app/worker.py"],text=True,
                        encoding="utf8",capture_output=True,env=env,input=payload,cwd=app,timeout=300,
                        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    if task.returncode:raise RuntimeError(task.stderr[-1200:])
    rows=[json.loads(line) for line in task.stdout.splitlines() if line.startswith("{")]
    if len(rows)!=len(commands)-1 or any("error" in row for row in rows):
        print([r.get("error") for r in rows])
        raise RuntimeError(task.stderr[-1200:])
    assert len(rows[0]["data"]["demo"])==3
    assert rows[1]["data"] and rows[2]["data"][0]["params"]["exposure"]==40
    assert rows[3]["data"].startswith("data:image/") and len(rows[3]["data"])>1000
    assert all(str(app) in file for file in rows[0]["data"]["demo"])
    data=rows[4]["data"]
    assert not data["matched"] and data["readCount"]==0 and len(data["styles"])==17
    recipes={r["name"]:r for r in data["presets"]}
    assert len(recipes)==len(json.loads((app/"app/preset_fixed.json").read_text("utf8")))==50
    tiles=rows[7]["data"]
    assert set(tiles)==set(stacks) and all(v.startswith("data:image/") for v in tiles.values())
    assert len({tiles[n] for n in ["subject","skin","water","top","smart"]})==5
    preview=rows[8]["data"]
    assert preview["after"].startswith("data:image/") and preview["px"]==576
    assert len(preview["hist"])==3
    assert rows[9]["data"]["faceRevision"] and rows[9]["data"]["hist"]!=preview["hist"]
    assert len(rows[10]["data"])==3 and all(abs(x-y)<10 for x,y in zip(rows[10]["data"],[90,31,32]))
    graded,marked=rows[11]["data"],rows[12]["data"]
    assert graded["hist"]==marked["hist"] and graded["after"]!=marked["after"]
    repaired,finished,restored=[r["data"] for r in rows[13:16]]
    assert all((r["px"],r["py"])==(900,600) and r["after"].startswith("data:image/")
               for r in (repaired,finished,restored))
    assert finished["hist"]!=repaired["hist"] and finished["after"]!=repaired["after"]
    assert restored["hist"]==repaired["hist"] and restored["after"]==repaired["after"]
    assert all(len(channel)==256 and sum(channel)==preview["px"]*preview["py"] for channel in preview["hist"])
    assert recipes["旅拍-湖蓝微光"]["basis"]=="aggregate"
    # Compare the global reading and both metered zones against the
    # three offline fixtures, including the backlit studio portrait.
    def exposures(origin):
        zones=origin["toneZones"]
        return (origin["exposure"],zones["subject"]["exposure"],zones["background"]["exposure"])
    lake=recipes["旅拍-湖蓝微光"]["params"]
    assert exposures(lake)==exposures(lake["aiRange"]["origin"])==(50,20,20)
    assert lake["lipDepth"]==20
    for i,expected in ((5,(50,10,15)),(6,(130,5,10))):
        target=rows[i]["data"]
        assert target["basis"]=="aggregate" and target["aiLook"]==1
        assert target["aiRange"]["recipe"]=="旅拍-湖蓝微光"
        actual=exposures(target["aiRange"]["origin"])
        assert actual==expected,(commands[i]["path"],expected,actual)
    for name in ("婚纱-深色内景","婚纱-浅色内景"):
        p=recipes[name]["params"]
        assert (p["creaseTop"],p["creaseBottom"],p["clothEdge"])==(50,50,80)
    assert len(recipes["旅拍-湖蓝微光"]["params"]["toneLayers"])==5
    assert recipes["胶片人像-富士NC"]["params"]["cameraLook"]==2
    assert recipes["胶片-蓝冰"]["params"]["hsl"]["1"]==[0,10,10]
    assert recipes["婚礼跟拍"]["params"]["strength"]==80
    assert not any("style" in r["params"] for n,r in recipes.items() if n.startswith(("胶片","旅拍")))
    print(f"Verified SHA256 for every file, 6 masks, 256 levels per RGB channel, clean chart during range preview, face alignment, source sampling, repair/finish/restore and {len(recipes)} offline presets in extracted archive.",flush=True)


if __name__=="__main__":
    if "--verify" in sys.argv: verify(PORTABLE)
    else:assemble()
