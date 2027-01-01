"""Local technical quality hints. Decisions are always left to the photographer."""
import cv2
import numpy as np
from PIL import Image
from photos import decode, RAW
from vision import fit, find_landmarks, detectors


def inspect_photo(path, eyes=True):
    img = decode(path, 1050)[0]
    portrait = []
    if eyes:
        detector, mesh, _ = detectors()
        portrait = find_landmarks(img, detector, mesh)
    gray = cv2.cvtColor(fit(img, 720), cv2.COLOR_RGB2GRAY)
    y = gray.mean()
    low, high = np.mean(gray < 8), np.mean(gray > 248)
    detail = cv2.Laplacian(cv2.GaussianBlur(gray, (3,3), .6), cv2.CV_32F).var()
    sharpness = float(np.clip(np.log1p(detail) * 18 - 8, 0, 100))
    tags = []
    if sharpness < 31:
        tags.append("疑似虚焦")
    if high > .2 or y > 210:
        tags.append("过曝")
    if low > .35 or y < 43:
        tags.append("欠曝")
    closed = 0
    for pts in portrait:
        def openness(top, bottom, left, right):
            return np.linalg.norm(pts[top]-pts[bottom]) / max(1, np.linalg.norm(pts[left]-pts[right]))
        if max(openness(159,145,33,133), openness(386,374,362,263)) < .156:
            closed += 1
    if closed:
        tags.append("疑似闭眼")
    # Perceptual comparison uses the low frequency DCT signs, independent of camera size.
    coeff = cv2.dct(cv2.resize(gray, (32,32), interpolation=cv2.INTER_AREA).astype(np.float32))[:8,:8].flatten()[1:]
    signature = np.packbits(coeff > np.median(coeff)).tobytes().hex()
    score = int(np.clip(34 + sharpness*.65 - 48*low - 55*high - abs(y-125)*.15 - closed*14, 1, 100))
    return {"tags":tags, "score":score, "sharpness":round(sharpness), "brightness":round(y),
            "faces":len(portrait) if eyes else None,"signature":signature}


def metadata(path):
    result = {"bytes":path.stat().st_size, "extension":path.suffix[1:].upper()}
    try:
        if path.suffix.lower() in RAW:
            import rawpy
            # LibRaw color_desc is a color filter layout, not camera metadata.
            with path.open("rb") as stream, rawpy.imread(stream) as raw:
                result["bitDepth"] = int(raw.white_level).bit_length()
            return result
        with Image.open(path) as f:
            exif = f.getexif()
            if exif.get(34665):
                exif = {**dict(exif),**exif.get_ifd(34665)}
            for number, key in ((272,"camera"), (42036,"lens"), (36867,"date"), (34855,"iso")):
                if exif.get(number):
                    result[key] = str(exif[number]).strip()[:100]
            if exif.get(33434):
                sec = float(exif[33434])
                if sec > 0:
                    result["speed"] = ("1/" + str(round(1/sec)) if sec < .5 else f"{sec:g}") + " s"
            if exif.get(33437):
                result["aperture"] = f"f/{float(exif[33437]):g}"
            if exif.get(37386):
                result["focal"] = f"{float(exif[37386]):g} mm"
    except (ValueError, TypeError, KeyError, ZeroDivisionError, OSError):
        pass
    return result

