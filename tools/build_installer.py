"""Assemble the public Windows installer independently from the local demo.

Inputs in build/public-release: NSIS 3 (nsis/Bin/makensis.exe), GNU license
texts, pi-heif's cp311 win_amd64 wheel. Run from the bundled Python runtime.
No photos, test projects, user profiles or developer docs are build inputs.
"""
import argparse
import base64
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from distribution_files import ENTRY, MODULES, MODELS

BUILD = ROOT / "build" / "public-release"
HEIF = "pi_heif-1.4.0-cp311-cp311-win_amd64.whl"
HEIF_HASH = "9b568e747e31dfc4ca09d5464e8d9475eb5958bf5289767c38280920f6454ba0"
WEIGHTS = {
    "groups.onnx":"39518c3ee4e09e02f65c610997b61880e8af4c0ba6cbeb54ba75fbb720ab8399",
    "face.task":"64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff",
    "garment.onnx":"e7f3d80bdc4160d14b93a46d6e9190bcdaebf9248d0a4512ac22a2c61188420f",
    "hand.task":"fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1",
    "landscape.onnx":"7ce5e6dd5ca4496bab5b995dc14b6c5218d48f75c0abbb5c90093473614c033f",
    "matte.onnx":"07c308cf0fc7e6e8b2065a12ed7fc07e1de8febb7dc7839d7b7f15dd66584df9",
    "pet.tflite":"ff36e24d40547fe9e645e2f4e8745d1876d6e38b332d39a82f0bf0f5d1d561b3",
    "point.tflite":"e24338a717c1b7ad8d159666677ef400babb7f33b8ad60c4d96db4ecf694cd25",
    "pose.task":"5134a3aad27a58b93da0088d431f366da362b44e3ccfbe3462b3827a839011b1",
    "segment.tflite":"c6748b1253a99067ef71f7e26ca71096cd449baefa8f101900ea23016507e0e0",
    "skin.onnx":"409b436a7e61e8e0ae2c3fd6772bf3e3047be464de08edac3e270c4c5d28e40b",
    "spots.onnx":"ee879804dfca56ba09e984e72e4e417c80fd97ea90ce51f3ce3af466c49f4539",
    "yunet.onnx":"8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"
}
RUNTIME = """_asyncio.pyd _bz2.pyd _ctypes.pyd _decimal.pyd _elementtree.pyd _hashlib.pyd
_lzma.pyd _msi.pyd _multiprocessing.pyd _overlapped.pyd _queue.pyd _socket.pyd _sqlite3.pyd
_ssl.pyd _uuid.pyd _zoneinfo.pyd libcrypto-3.dll libffi-8.dll libssl-3.dll LICENSE.txt
Microsoft.Web.WebView2.Core.dll Microsoft.Web.WebView2.WinForms.dll pyexpat.pyd python.cat
python.exe python3.dll python311._pth python311.dll python311.zip pythonw.exe select.pyd
sqlite3.dll unicodedata.pyd vcruntime140_1.dll vcruntime140.dll WebView2Loader.dll winsound.pyd""".split()
LICENSES = "Apache-2.0 Models Phosphor React ReactDOM Runtime Scheduler Selections WebView2 YuNet".split()
SITES = Path("runtime/Lib/site-packages")
BAD_EXTENSIONS = {".pfx",".key",".pem",".p12",".env",".db",".dmp",".sqlite",".log",".tmp",
                  ".mp4",".gif",".bmp",".webp",".jpg",".jpeg",".wav",".mp3",".heic",".tif",".tiff",
                  ".sqlite3",".pdb",".mov",".exe.config",".whl",".pyc",".pyo",".ps1",".cmd",".bat"}


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def write_file(root, relative, data):
    parts = Path(relative).parts
    require(parts and not Path(relative).is_absolute() and not any(
        p in (".","..") or any(i in p for i in '$"*:?\r\n') for p in parts), relative)
    path = root / relative
    require(path.resolve().is_relative_to(root.resolve()), relative)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as fp:
        fp.write(data)


def copy_file(src, dest, relative):
    require(not src.is_symlink() and src.resolve().is_relative_to(ROOT),
            f"Unexpected input {src.name}")
    write_file(dest, relative, src.read_bytes())


def wheels(dest):
    site = ROOT / SITES
    for line in (ROOT/"requirements.txt").read_text("utf8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        name,version = line.strip().split("==")
        if name=="pi-heif":
            wheel = BUILD / HEIF
            require(sha(wheel)==HEIF_HASH, "Unexpected pi-heif wheel")
            with ZipFile(wheel) as z:
                for info in z.infolist():
                    if info.is_dir() or info.filename.endswith("/RECORD"):
                        continue
                    rel = info.filename.removeprefix("pi_heif-1.4.0.data/platlib/")
                    write_file(dest, SITES/rel, z.read(info))
            continue
        directory = name.replace("-","_")+"-"+version+".dist-info"
        record = site / directory / "RECORD"
        require(record.is_file(), f"Missing wheel metadata for {name}")
        total=0
        for item, digest, size in csv.reader(io.StringIO(record.read_text("utf8"))):
            rel = Path(item)
            if (not digest or rel.is_absolute() or ".." in rel.parts or
                    any(p in {"test","tests","sample_data","sampledata","__pycache__","benchmarks",
                              "testing-data","datasets","examples"} for p in rel.parts) or
                    rel.name in {"direct_url.json","INSTALLER","REQUESTED","RECORD"} or
                    rel.parts[0] in {"bin","share"} or rel.name.startswith("opencv_videoio_ffmpeg") or
                    rel.suffix.lower() in {".whl",".lib",".h",".pyi",".pyc",".pyo",".pdb"}):
                continue
            src=site / rel
            require(src.resolve().is_relative_to(site) and not src.is_symlink(), item)
            data=src.read_bytes()
            check=base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
            require(len(data)==int(size) and "sha256="+check==digest, "Wheel RECORD mismatch: "+item)
            write_file(dest, SITES/rel, data)
            total+=1
        require(total>0, f"No files for {name}")


def build_editor(work, version, study):
    for name in ("package.json","tools/icon.cjs","tools/build.ps1","app/Desktop.cs","app/SnapFrame.cs",
                 "runtime/Microsoft.Web.WebView2.Core.dll","runtime/Microsoft.Web.WebView2.WinForms.dll"):
        copy_file(ROOT/name,work,name)
    if study:
        from study_data import generate
        generate(work)
    else:
        for name in ENTRY:
            if name.startswith("app/") and name.endswith((".json",".npz")):
                copy_file(ROOT/name,work,name)
    for p in (ROOT/"frontend").iterdir():
        if p.suffix in {".jsx",".js",".css"} or (not study and p.name=="recipes.json"):
            copy_file(p,work,"frontend/"+p.name)
    subprocess.run(["pwsh","-NoProfile","-File",str(work/"tools/build.ps1"),"-Study" if study else "-Distribution",
                    "-FileVersion",version],cwd=work,check=True)
    exe=(work/"像素雪糕.exe").read_bytes().replace(b"\x00",b"")
    require((b"SnowRetouchStudy" if study else b"SnowRetouchDesktop") in exe and
            b"remote-debugging-port" not in exe,"Wrong host type")


def audit(payload):
    sums={}
    local=[str(Path.home()),str(ROOT),Path.home().name]
    markers=[v.encode(enc) for v in local if len(v)>=3 for enc in ("utf8","utf-16-le")]
    markers += [b"-----BEGIN PRIVATE KEY-----",b"-----BEGIN RSA PRIVATE KEY-----",
                b"-----BEGIN OPENSSH PRIVATE KEY-----"]
    cred=re.compile(rb"\b(?:gh[pousr]_[A-Za-z0-9]{32,}|github_pat_[A-Za-z0-9_]{40,}|AKIA[0-9A-Z]{16}|sk-[a-zA-Z0-9_-]{35,})")
    for p in sorted(payload.rglob("*")):
        if not p.is_file():
            continue
        name = p.relative_to(payload).as_posix()
        require(not p.is_symlink() and p.resolve().is_relative_to(payload), name)
        require(name.split("/")[0] in {"app","models","runtime","licenses","像素雪糕.exe",
            "使用说明.txt","requirements.txt"}, name)
        require(p.suffix.lower() not in BAD_EXTENSIONS and p.name not in {".env","direct_url.json"},name)
        require(p.suffix.lower()!=".png" or name.startswith("runtime/Lib/site-packages/matplotlib/mpl-data/images/"),name)
        require(p.suffix.lower()!=".exe" or name in {"像素雪糕.exe","runtime/python.exe","runtime/pythonw.exe"},name)
        data=p.read_bytes()
        require(not any(v in data for v in markers), "Private metadata in "+name)
        if p.suffix in {".py",".js",".txt",".css",".html",".json",".xml",".md",".ini",".cfg"}:
            require(not cred.search(data),"Credential pattern in "+name)
        sums[name]=hashlib.sha256(data).hexdigest()
    require(len(sums)>=500, "Unexpectedly small payload")
    return sums


def stage(output,version,study=True):
    work=output/"compiler"
    dest=output/"payload"
    build_editor(work,version,study)
    for rel in ENTRY:
        if rel.startswith("app/") or rel=="像素雪糕.exe":
            copy_file((work if rel!="app/index.html" else ROOT)/rel,dest,rel)
    for module in MODULES:
        rel="app/"+module+".py"
        copy_file(ROOT/rel,dest,rel)
    require(set(WEIGHTS)==MODELS,"Check model manifest")
    for name,digest in WEIGHTS.items():
        src=ROOT/"models"/name
        require(sha(src)==digest,"Unexpected model: "+name)
        copy_file(src,dest,"models/"+name)
    for name in RUNTIME:
        copy_file(ROOT/"runtime"/name,dest,"runtime/"+name)
    wheels(dest)
    for name in LICENSES:
        rel="licenses/"+name+".txt"
        copy_file(ROOT/rel,dest,rel)
    for name in ("LGPL-3.0.txt","GPL-3.0.txt"):
        src=BUILD/name
        require("Version 3, 29 June 2007" in src.read_text("utf8")[:200],name)
        copy_file(src,dest,"licenses/"+name)
    copy_file(BUILD/"nsis/COPYING",dest,"licenses/NSIS.txt")
    copy_file(ROOT/"requirements.txt",dest,"requirements.txt")
    origin = ("本版内置 11 类 50 套雪糕原创练习配方，未打包本机实测配方和第三方预设库。"
              if study else "50 套对照预设的部分响应由本项目估算。")
    profile = "SnowRetouchStudy" if study else "SnowRetouchDesktop"
    guide=f"""像素雪糕   Snow Retouch   {version}   Windows x64

仅供学习参考，不作为商用使用。

在主页点「照片导入」或拖入照片。照片由本地引擎处理，导出时另存副本。
在单视图按住照片可查看原片。Shift + A 预览和修改人物分组。
打开「人像 → 面部重塑」拖动「瘦脸」，松开后查看高清结果。按 Esc 取消本次拖动。
按 C 打开裁剪。拖动任意边或角点调整裁剪框，选择「自由尺寸」可以只调整一条边。按 Enter 确认，按 Esc 取消。
在「人像 → 祛除瑕疵 → 面部祛纹」中调节「祛眼周纹」。点击链条可分开调左右眼，双击标题重置双眼。
Ctrl + W 打开局部。Ctrl + Shift + S 选择要同步的蒙版。
Ctrl + Shift + E 打开后调色。Shift + E 设置导出尺寸、大小和水印。
Ctrl + Z 撤销。Ctrl + Alt + Z 撤销整批同步。

需要 Microsoft Edge WebView2 和 Visual C++ x64 运行库。实时脸型预览在 WebGL 2 不可用时自动回退。
如遇肤质模型的显卡兼容问题，可用「像素雪糕.exe --cpu」启动。
项目库保存在 %LOCALAPPDATA%\\{profile}，卸载不会清除项目、原片和导出文件。
安装包不含演示人物照片或原版应用。{origin}
第三方依赖与模型各自适用其原有许可，详见 licenses 和 runtime。
https://github.com/baituoo/snow-retouch
"""
    write_file(dest,"使用说明.txt",guide.replace("\n","\r\n").encode("utf-8-sig"))
    files=audit(dest)
    write_file(dest,"SnowRetouch.sha256","".join(f"{h}  {k}\n" for k,h in files.items()).encode("utf8"))
    print("Checked",len(files),"installer files, including",len(WEIGHTS),"models.")
    return dest


def installer(output,payload,version,study):
    catalog=json.loads((payload/"app/preset_catalog.json").read_bytes())
    rows=[r for group in catalog.values() for r in group]
    require(len(rows)==50 and all(bool(r.get("study"))==study for r in rows),
            "Preset edition mismatch. Rebuild using the intended input profile.")
    profile="SnowRetouchStudy" if study else "SnowRetouchDesktop"
    guide=(payload/"使用说明.txt").read_text("utf-8-sig")
    require(profile in guide and version in guide.splitlines()[0], "Wrong staged profile or version")
    files=sorted(p.relative_to(payload) for p in payload.rglob("*") if p.is_file())
    folders=sorted({d for f in files for d in f.parents if d.parts},key=lambda x:(-len(x.parts),str(x)))
    remove=output/"remove.nsh"
    body=["!macro CleanFiles BASE"]
    body += ['  Delete "$INSTDIR\\${BASE}\\'+str(f)+'"' for f in files]
    body += ['  RMDir "$INSTDIR\\${BASE}\\'+str(d)+'"' for d in folders]
    body += ['  RMDir "$INSTDIR\\${BASE}"',"!macroend"]
    remove.write_text("\n".join(body)+"\n",encoding="utf-8-sig")
    exe=output/f"SnowRetouch-{version}-Windows-x64-Setup.exe"
    require(not exe.exists(),"Refusing to overwrite existing installer")
    kib=sum((payload/f).stat().st_size for f in files)//1024
    subprocess.run([str(BUILD/"nsis/Bin/makensis.exe"),"/INPUTCHARSET","UTF8","/V3",
                    *(["/DSTUDY"] if study else []),
                    f"/DVERSION={version}",f"/DKIB={kib}",f"/DPAYLOAD={payload}",f"/DOUTPUT={exe}",
                    f"/DREMOVAL={remove}",str(ROOT/"tools/snow.nsi")],cwd=output,check=True)
    digest=sha(exe)
    (output/(exe.name+".sha256")).write_text(digest+"  "+exe.name+"\n",encoding="ascii")
    print("PASS",exe.name,exe.stat().st_size,digest,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("version")
    p.add_argument("--stage-only",action="store_true")
    p.add_argument("--from-stage",action="store_true")
    p.add_argument("--local-calibration",action="store_true",help="Local-only build with reviewed calibration files")
    p.add_argument("--run",default="candidate")
    a=p.parse_args()
    require(re.fullmatch(r"\d{1,4}(?:\.\d{1,4}){3}",a.version),"Invalid version")
    require(re.fullmatch(r"[a-zA-Z0-9_-]+",a.run),"Invalid output folder")
    output=BUILD/a.run
    if not a.from_stage:
        output.mkdir(parents=True,exist_ok=False)
        payload=stage(output,a.version,not a.local_calibration)
    else:
        payload=output/"payload"
        manifest=payload/"SnowRetouch.sha256"
        expected={name:digest for digest,name in (s.split("  ",1) for s in manifest.read_text("utf8").splitlines())}
        disk={p.relative_to(payload).as_posix():sha(p) for p in payload.rglob("*") if p.is_file() and p!=manifest}
        require(expected==disk,"Staged files changed")
    if not a.stage_only:
        installer(output,payload,a.version,not a.local_calibration)
