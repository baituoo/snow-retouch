"""Compare the lake portrait at the same viewport on the local test machine.

This QA utility does not ship. It needs the private, cropped RGB samples under
build/retouch-study, not a running editor or any project database. Run once
with --previous for the saved 1832 code, then once without it. The files for
the local comparison page contain the rendered photo only.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "build" / "retouch-study"
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "app"))
os.environ.setdefault("SNOW_CPU", "1")
os.environ.setdefault("SNOW_THREADS", "3")

# Measured once using the baseline only. Apply the same transform to all
# versions and all slider positions. No optimization on the edited frames.
TRANSFORM = np.float32([[1.2514248, .001286, 487.70453],
                        [.0004143, 1.2502965, 159.36308]])
SIZE = (444, 512)


def frequency(master, high=0, low=0):
    return dict(faceFrequency=master, fineSkin=high, lowSkin=low)


MIX = dict(moistSkin=50, smooth=50)
CASES = {
    "smooth100": dict(smooth=100), "smooth50": dict(smooth=50),
    "freqzero": frequency(100), "freqzero50": frequency(50),
    "low100": frequency(100, low=100), "low50": frequency(100, low=50),
    "fine100": frequency(100, high=100), "fineN100": frequency(100, high=-100),
    "freq100": frequency(100, 10, 50),
    "moist100": dict(moistSkin=100), "moist50": dict(moistSkin=50),
    "moistSmooth50": MIX, "mixZero50": dict(MIX, **frequency(50)),
    "mix50": dict(MIX, faceFrequency=50),
    "repair100": dict(repair=100), "repairSmooth100": dict(repair=100, smooth=100),
    "repairFreq100": dict(repair=100, faceFrequency=100),
    "mixRepair": dict(MIX, repair=100, faceFrequency=50),
}
VIEW = ("repair100", "smooth100", "freq100", "moist100", "mix50", "mixRepair")


def frame(name):
    return np.fromfile(DIR / f"{name}.444x512.rgb", np.uint8).reshape(512, 444, 3)


def project(a):
    return cv2.warpAffine(a.astype(np.float32), TRANSFORM, SIZE,
                          flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)


def mask():
    y, x = np.mgrid[:512, :444]
    return (((x-225-.13*(y-201))/158)**2 + ((y-192)/197)**2 < 1) & (y >= 10)


def blur(a):
    return cv2.GaussianBlur(a, (0, 0), 1.2)


def preview(path, rgb):
    buf = np.rint(np.clip(rgb, 0, 255)).astype(np.uint8)
    ok, png = cv2.imencode(".png", cv2.cvtColor(buf, cv2.COLOR_RGB2BGR))
    if not ok:
        raise RuntimeError("Could not encode preview")
    path.write_bytes(png.tobytes())


def previous_modules():
    # The four local modules were saved from Snow before editing it.
    for name in ("complexion", "blemishes", "face_tools", "portrait"):
        src = DIR / f"{name}-1832.py"
        spec = importlib.util.spec_from_file_location(name, src)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)


def run(previous):
    if previous:
        previous_modules()
    import measure_portrait as qa
    import measure_skin as repair
    import vision
    label = "previous" if previous else "current"
    where = DIR / label
    where.mkdir(parents=True, exist_ok=True)
    region = mask()
    before = frame("base3").astype(np.float32)
    for a, b in (("baseline", "base2"), ("base2", "base3"),
                 ("freqzero", "freqzero2"), ("repair100", "repairRepeat")):
        if not np.array_equal(frame(a)[region], frame(b)[region]):
            raise ValueError(f"Inconsistent control capture {a}, {b}")
    try:
        src, face = qa.face()
        if src.shape != (1024, 1536, 3):
            raise ValueError("Unexpected lake photo dimensions")
        identity = project(src)
        luminance = cv2.cvtColor(identity, cv2.COLOR_RGB2GRAY)
        corr = np.corrcoef(luminance[region], cv2.cvtColor(before, cv2.COLOR_RGB2GRAY)[region])[0, 1]
        if corr < .975:
            raise ValueError(f"Unregistered viewport ({corr:.4f})")
        preview(where / "base.png", identity)
        if not previous:
            preview(DIR / "ref-base.png", before)
        result = dict(area_pixels=int(region.sum()), registration_r=float(corr), finish={}, repair={})
        for name, settings in CASES.items():
            out = src.copy()
            face.apply(out, settings)
            ref = frame(name)
            goal = blur(ref - before)
            est = blur(project(out.astype(np.float32) - src))
            v = np.abs(goal - est).mean(axis=2)
            result["finish"][name] = dict(
                settings=settings,
                target_mae=float(np.abs(goal[region]).mean()),
                rendered_mae=float(np.abs(est[region]).mean()),
                error=float(v[region].mean()),
                reference_raw_change=float(np.abs((ref-before)[region]).mean()),
            )
            if name in VIEW:
                preview(where / (name + ".png"), project(out))
                if not previous:
                    preview(DIR / ("ref-" + name + ".png"), ref)
        for name, settings in repair.CASES.items():
            r = repair.evaluate(src, face, name, settings)
            result["repair"][name] = {k: r[k] for k in ("count", "image_mae", "edited_mae", "unedited_mae")}
        (where / "results.json").write_text(json.dumps(result, indent=2)+"\n", "utf8")
        print(label, "registration", round(corr, 5), "face pixels", region.sum())
        print("Finish", {k: round(v["error"], 3) for k, v in result["finish"].items()})
        print("Repair", {k: round(v["edited_mae"], 3) for k, v in result["repair"].items()})
    finally:
        vision.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", action="store_true")
    run(parser.parse_args().previous)
