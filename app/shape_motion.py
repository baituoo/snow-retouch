"""Small, transient displacement fields for the editor's live shape sliders.

There are no image pixels in these replies. The displayed, already retouched
proof supplies the texture. The final image still goes through Face.apply.
"""
import base64

import cv2
import numpy as np

import brushes
from portrait import limit_shape, merge_face, shape_weights


def _settings(params, index, face):
    label = (params.get("faceGroups") or {}).get(index)
    group = (params.get("profiles") or {}).get(label, {})
    single = (params.get("faces") or {}).get(index, {})
    return face.normalized_settings(merge_face(params, group, single))


def _difference(face, start, end):
    """Subtract coefficients before evaluating the maps shared by two poses."""
    field = np.zeros((face.mesh.h, face.mesh.w, 2), np.float32)
    for key in start.keys() | end.keys():
        change = end.get(key, 0) - start.get(key, 0)
        if change:
            field += face.warp_map(key) * (change / 100)
    return field


def _encode(array):
    return base64.b64encode(array.astype("<f2").tobytes()).decode("ascii")


def prepare(doc, params, low, high, edge):
    """Return reference, zero and unit motion in local face coordinates.

    Resolve all three through the normal profile and per-person overrides.
    A group edit can clear an existing single-person override, so the pose
    on screen is not necessarily an interpolation of the two endpoints.
    """
    doc.analyze()
    old, zero, full = (doc.bind_profiles(p) for p in (params, {**params, **low}, {**params, **high}))
    height, width = doc.image.shape[:2]
    factor = min(1., edge / max(height, width))
    height, width = max(1, round(height * factor)), max(1, round(width * factor))
    strokes = [s for s in (params.get("strokes") or []) if s.get("mode") == "protect"]
    protection = brushes.protection((height, width, 3), strokes) if strokes else None
    output = []
    for i, face in enumerate(doc.faces):
        settings = [_settings(p, str(i), face) for p in (old, zero, full)]
        previous, start, end = map(shape_weights, settings)
        if start == end:
            continue
        # Work is bounded even on a large group shot. The editor can always
        # use normal worker previews if this optional acceleration is skipped.
        if len(output) >= 8:
            return []
        left, top, right, bottom = (round(q * n) for q, n in zip(face.rect, (width, height, width, height)))
        if min(right - left, bottom - top) < 2:
            continue
        mesh = face.mesh
        scale = min(1., 144 / max(mesh.w, mesh.h), max(72, (right-left)*.28) / mesh.w)
        size = max(2, round(mesh.w * scale)), max(2, round(mesh.h * scale))
        span = np.float32([mesh.w, mesh.h])

        def compact(field):
            return cv2.resize(field, size, interpolation=cv2.INTER_CUBIC) / span

        opacity = np.ones(size[::-1], np.float32)
        if protection is not None:
            opacity -= cv2.resize(protection[top:bottom, left:right], size,
                                  interpolation=cv2.INTER_AREA) / np.float32(255)
        reference = None
        if previous or start:
            # Read the displayed pose without changing the engine's
            # incremental accumulation order merely by hovering a control.
            cached = face.shape_cache
            current = cached[1] if cached and cached[0] == previous else _difference(face, {}, previous)
            # A preset can replace dozens of controls at once. When the zero
            # endpoint clears them all, avoid recomputing maps just to subtract.
            changed = sum(previous.get(k) != start.get(k) for k in previous.keys() | start.keys())
            if changed <= len(start):
                base = current if not changed else current + _difference(face, previous, start)
            else:
                base = _difference(face, {}, start)
            old_map = compact(limit_shape(current, mesh.width)) * opacity[:, :, None]
            reference = _encode(np.dstack((old_map, compact(base))))
        if previous == end and reference is not None:
            step = compact(current - base)
        else:
            step = compact(_difference(face, start, end))
        output.append({
            "w": size[0], "h": size[1],
            "rect": [left/width, top/height, (right-left)/width, (bottom-top)/height],
            "span": span.tolist(), "width": float(mesh.width),
            "reference": reference, "step": _encode(np.dstack((step, opacity))),
        })
    return output
