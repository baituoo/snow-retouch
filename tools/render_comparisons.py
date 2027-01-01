"""Render or recheck the same-photo fixtures with the editor and its local engine.

Use --local for matched project records. Without it, the only inputs are
the bundled catalog and demo samples. In --check mode no run is replaced.
The original application's preview observations are never written here.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_previews import CASES, DATA, ROOT, TITLES, read


def sample_path(who, sample, app, local):
    reference = ROOT / "samples" / (sample + ".png")
    copied = app / "samples" / reference.name
    if not local:
        source = copied
    elif who == "main":
        source = Path.home() / "Desktop" / "pic_test3.png"
    else:
        prefix = "02-" if who == "court" else "03-"
        source = DATA / "targets" / (prefix + reference.name)
    if len({hashlib.sha256(p.read_bytes()).digest() for p in (reference, copied, source)}) != 1:
        raise ValueError(f"Sample mismatch: {sample}")
    return source


def select(presets, keys):
    requested = {k.removesuffix("Tone").removesuffix("Face") for k in keys if k != "neutral"}
    wanted = {k: name for k, name in TITLES.items() if k in requested}
    payload = json.dumps({"presets": presets, "wanted": wanted}).encode()
    run = subprocess.run(["node", str(ROOT / "tools" / "compare_choose.cjs")], input=payload,
                         stdout=subprocess.PIPE, cwd=ROOT, check=True, timeout=60,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    params = json.loads(run.stdout)
    return {k: params[k] for k in keys}


def render(app, dest, local, check):
    sys.path.insert(0, str(app / "app"))
    import anatomy
    import engine
    import pixparams
    import selections
    import vision
    try:
        if not local and pixparams.saved_source():
            raise ValueError("Offline run detected an external catalog")
        config = pixparams.read_local() if local else {}
        count = 0
        for who, (title, sample, choices) in CASES.items():
            image = sample_path(who, sample, app, local)
            doc = engine.Document(image)
            rows = pixparams.resolve_local(config, doc, include_catalog=True)["presets"]
            if not local and any(r.get("record") or r.get("recordPortrait") or
                                 r.get("sourceGroups") or r.get("basis") == "matched" for r in rows):
                raise ValueError("Unexpected matched recipe in offline run")
            params = select(rows, choices)
            name = "params.json" if who == "main" else who + "Params.json"
            target = dest if who == "main" else dest / who
            if check:
                saved = json.loads((dest / name).read_bytes())
                differences = [k for k in choices if params[k] != saved[k]]
                if differences:
                    raise ValueError(f"Parameter drift in {sample}: {differences}")
            else:
                target.mkdir(parents=True, exist_ok=True)
                (dest / name).write_text(json.dumps(params, ensure_ascii=False, indent=2), "utf8")
            for key, options in params.items():
                frame = doc.render(options, edge=1600, before=False)[0]
                path = target / (key + ".png")
                if check:
                    if not np.array_equal(read(path), frame):
                        raise ValueError(f"Pixel mismatch: {sample}/{key}")
                else:
                    Image.fromarray(frame).save(path, compress_level=2)
                count += 1
            del doc
            print(title, "checked" if check else "rendered", len(params), flush=True)
        print("PASS", count, "matched" if local else "offline", "previews", flush=True)
    finally:
        selections.close()
        anatomy.close()
        vision.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", help="Run name inside build/preset-match")
    parser.add_argument("--local", action="store_true", help="Read available per-photo values")
    parser.add_argument("--check", action="store_true", help="Compare against an existing run")
    parser.add_argument("--release", action="store_true", help="Use the verified portable build")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", args.run):
        parser.error("Expected a single run name")
    app = ROOT
    if args.release:
        archive = ROOT / "像素雪糕-Windows-x64.zip"
        digest = Path(str(archive) + ".sha256").read_text("utf8").split()[0]
        with archive.open("rb") as handle:
            if hashlib.file_digest(handle, "sha256").hexdigest() != digest:
                raise ValueError("Release checksum mismatch")
        app = ROOT / "build" / "release-check" / digest[:12] / "像素雪糕"
        if (app / "app/ui/editor.js").read_bytes() != (ROOT / "app/ui/editor.js").read_bytes():
            raise ValueError("The current editor and the extracted release differ")
    dest = DATA / args.run
    if not args.check:
        dest.mkdir(parents=True, exist_ok=False)
    if args.local:
        render(app, dest, True, args.check)
    else:
        with tempfile.TemporaryDirectory(dir=DATA) as folder:
            os.environ.update(SNOW_PROFILE=folder, APPDATA=folder, SNOW_PIXCAKE="")
            render(app, dest, False, args.check)


if __name__ == "__main__":
    main()

