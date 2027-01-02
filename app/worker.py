"""Local, line-delimited request channel used only by the desktop host."""
import json
import os
import sys
import traceback
from pathlib import Path
from collections import OrderedDict

os.environ.setdefault("OMP_NUM_THREADS", "5")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MPLBACKEND", "Agg")
os.environ.setdefault("MPLCONFIGDIR", str(Path(os.environ.get("LOCALAPPDATA", ".")) / "SnowRetouch" / "fonts"))

import color
import geometry
import layers
from catalog import Catalog
import culling
from engine import DEFAULT, Document
from photos import SUPPORTED, decode, thumbnail, preview_url
import vision
import anatomy
import pixparams
import preset_io

SAMPLES = [p for name in ("lake", "courtyard", "studio")
           if (p := vision.ROOT / "samples" / (name + ".png")).is_file()]
documents = OrderedDict()
catalog = None


def document(path, modified):
    stamp = path.stat().st_mtime_ns
    if modified and str(stamp) != modified:
        raise ValueError("原片已经更改，请移除后重新导入")
    if path in documents and documents[path].modified == stamp:
        documents.move_to_end(path)
        return documents[path]
    if len(documents) >= 2:
        documents.popitem(last=False)
    documents[path] = Document(path)
    return documents[path]


def handle(message):
    global catalog
    op = message["op"]
    if op == "imageAIPlan":
        import image_ai
        if set(message)-{"id","op","task","prompt"}:
            raise ValueError("草稿只接受任务和编辑说明")
        return image_ai.plan(message["task"],message.get("prompt"))
    if op == "skyTiles":
        import sky_tools
        return sky_tools.tiles(message["keys"])
    if op == "library":
        if catalog is None:
            profile = os.environ.get("SNOW_PROFILE") or Path(os.environ.get("LOCALAPPDATA",".")) / "SnowRetouch"
            catalog = Catalog(profile)
        catalog.initialize(SAMPLES, message.get("previous"), DEFAULT, thumbnail)
        return catalog.projects()
    if op in {"projects","createProject","changeProjects","loadProject","saveProject","tasks","recordTask"}:
        if catalog is None:
            raise ValueError("项目库尚未打开")
        return catalog.handle(message)
    if op in ("localPresets","retargetAI","lookTiles"):
        data=pixparams.refresh_local(message.get("source")) if message.get("refresh") else pixparams.read_local()
        photo=None
        if message.get("path"):
            path=Path(message["path"])
            if path.is_file() and path.suffix.lower() in SUPPORTED:
                photo=document(path,message.get("modified"))
        if op=="lookTiles":
            if photo is None:raise ValueError("请先打开可用的照片")
            values=pixparams.resolve_local(data,photo,include_catalog=True)
            return photo.look_tiles(pixparams.manual_looks(values["styles"],photo))
        if op=="retargetAI":
            key=message.get("recipe")
            number=message.get("aiLook")
            code=message.get("cameraLook")
            if (photo is not None and type(code) is int and code in color.CAMERA_RESPONSE
                    and key==f"camera-{code}"):
                photo.analyze()
                return {"cameraLook":code,"cameraAuto":photo.auto["photo"],"basis":"estimated"}
            if (photo is None or type(number) is not int or not 1<=number<=999 or
                    not isinstance(key,str) or (key not in pixparams.KNOWN_LABELS and key!="ai-"+str(number))):
                raise ValueError("未找到可重算的照片或 AI 风格")
            selected=pixparams.resolve_local(data,photo,include_catalog=True,only=key)
            for row in selected["presets"]+selected["styles"]:
                if row.get("lookNo")==number and row["params"].get("aiRange",{}).get("recipe")==key:
                    return {"aiLook":number,"aiRange":row["params"]["aiRange"],"basis":row["basis"]}
            raise ValueError("该 AI 风格与目标预设不匹配")
        selected=message.get("sample")
        return pixparams.resolve_local(data,photo,selected=selected if type(selected) is int else None,include_catalog=True)
    if op == "numericPreset":
        return pixparams.translate(message.get("beauty"),message.get("palette"))
    if op == "importBook":
        return preset_io.decode_preset(message["name"],message["text"])
    if op == "backupBook":
        return preset_io.backup(message["folder"],message["rows"])
    if op == "init":
        return {"demo": [str(p) for p in SAMPLES], "defaults": DEFAULT,
                "device": vision.device_label()}
    if op == "clear":
        documents.clear()
        return True
    if op == "layerAsset":
        return layers.asset(message["layer"])
    if op == "waterPreview":
        return layers.watermark_preview(message["width"],message["height"],message["options"])
    if op == "scan":
        files = []
        for entry in message["paths"]:
            path = Path(entry)
            group = sorted(path.rglob("*") if message.get("recursive") else path.iterdir()) if path.is_dir() else [path]
            files.extend(str(item.resolve()) for item in group
                         if item.suffix.lower() in SUPPORTED and item.is_file())
        return list({os.path.normcase(f):f for f in files}.values())
    if op == "watch":
        folder = Path(message["folder"])
        if not folder.is_dir():
            raise ValueError("找不到联机文件夹，已停止监看")
        result = {}
        for entry in folder.iterdir():
            if entry.suffix.lower() in SUPPORTED and entry.is_file():
                st = entry.stat()
                if st.st_size:
                    result[str(entry.resolve())] = str(st.st_mtime_ns) + "-" + str(st.st_size)
        return result
    path = Path(message["path"])
    if op == "forget":
        documents.pop(path, None)
        return True
    if not path.is_file():
        raise FileNotFoundError("找不到照片，请检查文件位置")
    if path.suffix.lower() not in SUPPORTED:
        raise ValueError("暂不支持这种格式")
    if op == "thumb":
        return thumbnail(path)
    if op == "metadata":
        return culling.metadata(path)
    if op == "inspectPhoto":
        return culling.inspect_photo(path, message.get("eyes", True))
    if op == "viewReference":
        # A display-only reference never changes the active document's colour transfer or history.
        sample = decode(path, 2048)[0]
        return {"src":preview_url(sample, quality=95), "name":path.name}
    if op == "reference":
        sample = decode(path, 600)[0]
        return {"data": color.stats(sample), "name": path.name, "thumb": preview_url(sample, 90)}
    doc = document(path, message.get("modified"))
    if op == "start":
        return {"before": preview_url(doc.image, 1700), "gallery": doc.gallery()}
    if op == "analysis":
        return doc.face_data()
    if op in ("maskTiles","regionAt","sampleOriginal"):
        revision=message.get("faceRevision")
        faces=doc.selection_faces(revision,message.get("params"),message.get("sourceEdge",1600))
        if revision and faces is None:return {"needPose":True}
        if op=="regionAt":return doc.region_at(message["coords"],faces)
        if op=="sampleOriginal":return doc.original_color(message["coords"],faces)
        return doc.mask_tiles(message.get("parts",{}),message.get("stacks"),faces)
    if op == "filmTiles":
        return doc.film_tiles(message["styles"])
    if op == "anatomy":
        doc.analyze()
        return anatomy.inspect(doc,message["kind"])
    if op == "level":
        return geometry.level(doc.image,message["params"])
    if op == "toneSample":
        image, _, _ = doc.render({**message["params"],"layers":[]},edge=840,before=False)
        return {"data":color.stats(image),"thumb":preview_url(image,104),"name":path.name}
    params = message["params"]
    if op == "shapeMotion":
        import shape_motion
        return shape_motion.prepare(doc, params, message["low"], message["high"],
                                    min(2048, max(320, int(message["edge"]))))
    if op == "proof":
        compare=message.get("compare")
        group=message.get("groupPreview")
        image, _, alpha = doc.render(params, edge=1600 if group else 720 if compare else 540, before=False)
        if alpha is not None:
            import studio_background
            image=studio_background.checker(image,alpha)
        if group:return preview_url(image, quality=95)
        return preview_url(image, 640 if compare else 360, 93 if compare else 90)
    if op == "preview":
        result = doc.preview(params, min(2048, max(320, int(message["edge"]))),
                             message.get("show"), message.get("before", True))
        return {**result, "device": vision.device_label()}
    if op == "save":
        return doc.export(params, message["folder"], message["options"])
    raise ValueError("未知的编辑操作")


def run():
    for line in sys.stdin.buffer:
        payload = {}
        try:
            payload = json.loads(line.decode("utf-8-sig"))
            if payload.get("op") == "shutdown":
                break
            reply = {"id": payload["id"], "data": handle(payload)}
            result = json.dumps(reply, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        except Exception as error:
            traceback.print_exc(file=sys.stderr)
            if isinstance(error, PermissionError):
                description = "没有读写权限，请选择其他位置"
            elif isinstance(error, (ValueError, FileNotFoundError)):
                description = str(error)[:160]
            elif isinstance(error, MemoryError):
                description = "可用内存不足，请关闭部分程序再试"
            elif isinstance(error, OSError):
                description = "文件无法读写，请检查图片、可用空间及输出目录"
            else:
                description = "图片处理失败，请检查原片和模型文件"
            result = json.dumps({"id": payload.get("id"), "error": description})
        sys.stdout.buffer.write(result.encode("utf-8") + b"\n")
        sys.stdout.buffer.flush()


if __name__ == "__main__":
    try:
        run()
    finally:
        if catalog is not None:
            catalog.close()
        anatomy.close()
        vision.close()
