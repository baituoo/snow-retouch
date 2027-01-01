"""Oriented sRGB decoding and collision-safe export."""
import base64
import io
import os
import re
import tempfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageCms, ImageOps
import pillow_heif

from vision import fit

pillow_heif.register_heif_opener()
RAW = {".arw", ".cr2", ".cr3", ".dng", ".nef", ".nrw", ".orf", ".raf", ".rw2", ".pef", ".srw"}
SUPPORTED = RAW | {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp", ".heic", ".heif"}
SRGB = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))
MAX_PIXELS = 100_000_000


def preview_url(image, edge=0, quality=94):
    if edge:
        image = fit(image, edge)
    ok, data = cv2.imencode(".jpg", cv2.cvtColor(image, cv2.COLOR_RGB2BGR),
                            [cv2.IMWRITE_JPEG_QUALITY, quality, cv2.IMWRITE_JPEG_SAMPLING_FACTOR,
                             cv2.IMWRITE_JPEG_SAMPLING_FACTOR_444])
    if not ok:
        raise ValueError("无法编码预览图")
    return "data:image/jpeg;base64," + base64.b64encode(data).decode("ascii")


def check_size(w, h):
    if w < 2 or h < 2 or w * h > MAX_PIXELS or max(w, h) > 32000:
        raise ValueError("照片须在 1 亿像素以内，单边 2 至 32000 像素")


def open_raw(path, edge):
    import rawpy
    # File-like IO also works with non-ASCII Windows filenames.
    with path.open("rb") as stream, rawpy.imread(stream) as raw:
        sizes = raw.sizes
        w, h = sizes.width, sizes.height
        check_size(w, h)
        if sizes.flip in (5, 6):
            w, h = h, w
        if edge and edge <= 360:
            try:
                embedded = raw.extract_thumb()
                if embedded.format == rawpy.ThumbFormat.JPEG:
                    with Image.open(io.BytesIO(embedded.data)) as image:
                        thumb = ImageOps.exif_transpose(image).convert("RGB")
                        if (thumb.width > thumb.height) != (w > h) and sizes.flip in (5,6):
                            thumb = thumb.transpose(Image.Transpose.ROTATE_270 if sizes.flip == 6
                                                    else Image.Transpose.ROTATE_90)
                        return fit(np.asarray(thumb), edge), None, (w, h)
            except (rawpy.LibRawError, OSError):
                pass
        array = raw.postprocess(use_camera_wb=True, output_color=rawpy.ColorSpace.sRGB,
                                output_bps=8, half_size=bool(edge and max(w, h) > 2*edge),
                                highlight_mode=rawpy.HighlightMode.Blend)
        size = (w, h) if edge else (array.shape[1], array.shape[0])
        return fit(array, edge) if edge else array, None, size


def decode(path, edge=0):
    path = Path(path)
    if path.suffix.lower() in RAW:
        return open_raw(path, edge)
    with Image.open(path) as opened:
        w, h = opened.size
        check_size(w, h)
        if opened.getexif().get(274, 1) in (5, 6, 7, 8):
            w, h = h, w
        if edge:
            opened.draft("RGB", (edge, edge))
        pic = ImageOps.exif_transpose(opened)
        if edge and max(pic.size) > edge:
            pic.thumbnail((edge, edge), Image.Resampling.LANCZOS, reducing_gap=2)
        alpha = None
        if "A" in pic.getbands() or "transparency" in pic.info:
            alpha = np.asarray(pic.convert("RGBA").getchannel("A"))
        profile = pic.info.get("icc_profile")
        if profile:
            try:
                pic = ImageCms.profileToProfile(pic, ImageCms.ImageCmsProfile(io.BytesIO(profile)),
                                               SRGB, outputMode="RGB")
            except (OSError, ValueError, ImageCms.PyCMSError):
                pic = pic.convert("RGB")
        elif pic.mode.startswith("I;16"):
            pic = Image.fromarray((np.array(pic) >> 8).astype(np.uint8)).convert("RGB")
        else:
            pic = pic.convert("RGB")
        return np.array(pic), alpha, (w, h)


def thumbnail(path):
    pic, _, (width, height) = decode(path, 360)
    return {"name": path.name, "path": str(path), "width": width, "height": height,
            "thumb": preview_url(pic, 328, 89), "modified": str(path.stat().st_mtime_ns)}


def result_stem(stem, options):
    naming = options.get("naming","suffix")
    if naming=="sequence":
        value = str(options.get("prefix","照片_")) + f"{max(1,int(options.get('index',1))):04d}"
    elif naming=="original":
        value = stem
    else:
        value = stem + str(options.get("suffix","_精修"))
    # Keep the requested output strictly below its chosen directory on Windows.
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value).strip(" .")[:168].rstrip(" .")
    if not value:
        raise ValueError("请输入有效的导出文件名")
    if re.fullmatch(r"(?i:CON|PRN|AUX|NUL|COM\d|LPT\d)",value.split(".")[0]):
        value = "_"+value
    return value


def write_result(array, alpha, directory, stem, options):
    ext = options.get("format", "jpg")
    mode = {"jpg": "JPEG", "png": "PNG", "tif": "TIFF", "webp": "WEBP"}[ext]
    folder = Path(directory)
    stem = result_stem(stem, options)
    if not folder.is_dir():
        raise ValueError("请选择存在的输出目录")
    image = Image.fromarray(array)
    if alpha is not None:
        if mode == "JPEG":
            matte = Image.new("RGB", image.size, "white")
            matte.paste(image, mask=Image.fromarray(alpha))
            image = matte
        else:
            image.putalpha(Image.fromarray(alpha))
    args = {"icc_profile": SRGB.tobytes()}
    if mode in ("JPEG", "WEBP"):
        args["quality"] = max(40, min(100, int(options.get("quality", 96))))
    if mode == "JPEG":
        args["subsampling"] = 0
    if mode == "TIFF":
        args["compression"] = "tiff_lzw"
    if mode == "PNG":
        args["compress_level"] = 4
    f, temporary = tempfile.mkstemp(dir=folder, suffix=".part", prefix=".snow-")
    os.close(f)
    try:
        image.save(temporary, format=mode, **args)
        # Windows rename fails if a target already exists. Reserve nothing until encoding succeeded.
        for index in range(1, 10001):
            seq = "" if index == 1 else f" ({index})"
            name = folder / f"{stem}{seq}.{ext}"
            try:
                if os.name == "nt":
                    os.rename(temporary, name)
                else:
                    os.link(temporary, name)
                return {"path": str(name), "width": image.width, "height": image.height}
            except FileExistsError:
                continue
        raise ValueError("同名文件太多，请更改输出目录")
    finally:
        Path(temporary).unlink(missing_ok=True)
