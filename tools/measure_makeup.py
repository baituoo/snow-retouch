"""Recheck isolated makeup responses against local, user-approved observations.

Usage: runtime/python.exe -B -X utf8 tools/measure_makeup.py [--app-root PATH]
No screen or project access. Reference frames remain in build/preset-match.
"""
import argparse
from pathlib import Path
import sys

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_previews import ROOT, DATA, avg, read

# Each pair is measured from a neutral state, except V100, whose previous
# settings are explicitly reconstructed so that interactions are included.
CASES = {
    "L19": {"lips": 19},
    "L100": {"lips": 100},
    "Lneg": {"lips": -100},
    "S31": {"lipSat": 31},
    "S100": {"lipSat": 100},
    "Sneg": {"lipSat": -100},
    "D100": {"lipDepth": 100},
    "V100": {"lips": 19, "lipSat": 31, "lipValue": 100},
    "Val16": {"lips": 19, "lipSat": 31, "lipValue": 16},
    "D100L100": {"lips": 100, "lipDepth": 100},
    "NoL": {"lipSat": 31, "lipValue": 100},
}
WIDTH, HEIGHT = 1303, 868
LIPS = np.s_[411:531, 563:770]


def reference(name):
    image = read(DATA / ("makeup" + name + ".raw"))
    if image.shape[:2] != (1104, 2048):
        raise ValueError("Unexpected preview dimensions")
    return avg(image[102:102+HEIGHT, 200:200+WIDTH])[LIPS].copy()


def preview(face, source, params):
    frame = source.copy()
    if params:
        face.apply(frame, params)
    return avg(cv2.resize(frame, (WIDTH, HEIGHT), interpolation=cv2.INTER_AREA))[LIPS].copy()


def evaluate(app_root):
    sys.path.insert(0, str(app_root.resolve() / "app"))
    import engine
    import vision
    import anatomy
    import selections
    try:
        path = ROOT / "samples" / "lake.png"
        original = read(path)
        doc = engine.Document(path)
        doc.analyze()
        assert len(doc.faces) == 1
        face = doc.faces[0]
        base = reference("Base")
        source = preview(face, original, {})
        print("case    pixels  mean RGB error  P90")
        for name, params in CASES.items():
            before = base
            neutral = source
            if name == "V100":
                before = reference("L19S31")
                neutral = preview(face, original, {"lips": 19, "lipSat": 31})
            measured = reference(name) - before
            delta = preview(face, original, params) - neutral
            strength = np.mean(np.abs(measured), axis=2)
            active = strength > max(0.8, 0.23 * np.percentile(strength, 99))
            if not active.any():
                print(f"{name:<9} none")
                continue
            error = np.abs(delta - measured)[active]
            print(f"{name:<9} {active.sum():>5}        {error.mean():>6.2f}     {np.percentile(error, 90):>6.2f}")
    finally:
        selections.close()
        anatomy.close()
        vision.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-root", type=Path, default=ROOT)
    evaluate(parser.parse_args().app_root)
