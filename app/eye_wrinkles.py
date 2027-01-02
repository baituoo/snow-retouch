"""Reduce narrow, coherent folds around the canthi without flattening the eye socket."""
import cv2
import numpy as np

from vision import smoothstep


def _soft(a, radius):
    return cv2.GaussianBlur(a, (0, 0), max(.42, radius), borderType=cv2.BORDER_REFLECT_101)


def _folds(y, span, down, inner):
    """Estimate a crease's depth from skin on *both* sides of its local tangent."""
    fine = _soft(y, .011 * span)
    gx = cv2.Sobel(fine, cv2.CV_32F, 1, 0, scale=.125)
    gy = cv2.Sobel(fine, cv2.CV_32F, 0, 1, scale=.125)
    # A local structure tensor gives a consistent normal even at the dark
    # centre where a single pixel gradient is zero. Pores give no stable axis.
    radius = max(1.25, span * .041)
    xx = _soft(gx * gx, radius)
    xy = _soft(gx * gy, radius)
    yy = _soft(gy * gy, radius)
    coherence = cv2.magnitude(xx - yy, 2 * xy) / (xx + yy + .7)
    angle = .5 * cv2.phase(xx - yy, 2 * xy)
    nx, ny = np.cos(angle), np.sin(angle)
    v, u = np.indices(y.shape, np.float32)

    def sample(source, dx, dy):
        return cv2.remap(source, u + dx, v + dy, cv2.INTER_LINEAR,
                         borderMode=cv2.BORDER_REFLECT_101)

    # Average along a line, not across it. This keeps uncorrelated fine
    # skin detail in the output while retaining subpixel dark ridges.
    length = max(.92, .024 * span)
    tx, ty = -ny * length, nx * length
    centre = .51 * y + .245 * (sample(y, tx, ty) + sample(y, -tx, -ty))
    centre = .84 * centre + .16 * fine
    depth = np.zeros_like(y)
    for width in (.058, .117, .186):
        step = max(1.7, span * width)
        a = sample(fine, nx * step, ny * step)
        b = sample(fine, -nx * step, -ny * step)
        # At a step edge, one neighbour is as dark as the centre. Use the
        # dimmer shoulder as a check, not as the sole colour reference.
        both = np.minimum(a, b) - centre
        d = .5 * (a + b) - .23 * np.abs(a - b) - centre
        score = smoothstep(.3, 5.5, both)
        if width > .15:
            score *= .81
        depth = np.maximum(depth, d * score)
    broad = _soft(y, max(1.5, span * .092))
    edge = smoothstep(.16, .61, coherence)
    # In the outer fan folds run across the face. Near the tear duct they
    # bend downwards. Suppress vertical strands crossing the temple.
    vertical = np.abs(nx * down[0] + ny * down[1])
    edge *= np.maximum(smoothstep(.04, .38, inner), smoothstep(.30, .69, vertical))
    edge *= smoothstep(1.3, 6, depth)
    # Extend the evidence along a fold to bridge short breaks, keeping
    # separate lines separate. A deep point next to a ridge should not
    # become a dark speck when the surrounding trough is lifted.
    along = .5 * (sample(edge, tx, ty) + sample(edge, -tx, -ty))
    confidence = np.maximum(edge, .86 * along)
    # Keep dark ink and hair. Check again after feathering so neighbouring
    # evidence cannot refill a rejected strand or the centre of a mole.
    ink = smoothstep(.48, .66, (broad - y) / np.maximum(48, broad))
    margin = max(1, round(.04 * span))
    ink = cv2.dilate(ink, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2*margin+1, 2*margin+1)))
    confidence *= 1 - ink
    smooth = _soft(confidence, max(.55, .021 * span))
    support = np.maximum(confidence, .91 * smoothstep(.11, .61, smooth))
    h = max(.8, .063 * span)
    # Reconstruct a clean local level from uncreased neighbours. Mixing
    # it into the directional estimate suppresses striping at higher levels.
    valid = np.maximum(.045, 1 - support)
    surround = _soft(y * valid, h) / _soft(valid, h)
    relief = np.clip(surround - centre, 0, 70)
    core = (.52 * np.minimum(depth, relief + 4) + .48 * relief) * support
    rim = _soft(smoothstep(3, 12, core), max(.7, .043 * span))
    # Fine folds by the tear duct can be a pale ridge next to a shadow.
    # Reduce both sides of the pair, even if the shadow is only a few levels.
    # A single light/shadow boundary can be highly coherent too. Require
    # a nearby two-sided trough before reducing the bright shoulder.
    paired = _soft(smoothstep(.9, 4.2, depth) * (1 - ink), max(.9, span * .054))
    lip = inner * np.maximum(.7 * rim, smoothstep(.2, .73, coherence) * smoothstep(.025, .26, paired))
    core += .63 * lip * np.clip(surround - centre - core, -11, 15)
    return (1 - ink) * np.clip(core - .76 * rim * np.clip(centre - broad, 0, 13), -9, 65)


def _region(face, ids, side):
    """Return a bounded feathered mask in the face's unwarped grid."""
    p = face.points
    outer, inside = (p[33], p[133]) if side == 0 else (p[263], p[362])
    axis = p[263] - p[33]
    distance = float(np.linalg.norm(axis))
    length = float(np.linalg.norm(outer - inside))
    if min(length, distance * .35) < 7 or face.width < 36:
        return None
    span = float(np.clip(length, .15 * face.width, .25 * face.width))
    horizontal = axis / distance
    down = np.float32([-horizontal[1], horizontal[0]])
    direction = horizontal * (-1 if side == 0 else 1)
    center = (outer + inside) * .5
    corners = center + span * np.float32([
        x * direction + y * down for x in (-1.52, 1.85) for y in (-1., 1.27)])
    left, top = np.maximum(0, np.floor(corners.min(axis=0))).astype(int)
    right, bottom = np.minimum([face.w, face.h], np.ceil(corners.max(axis=0))).astype(int)
    if min(bottom - top, right - left) < 8:
        return None
    sl = np.s_[top:bottom, left:right]
    y, x = np.indices((bottom - top, right - left), np.float32)
    x += left - outer[0]
    y += top - outer[1]
    u = (x * direction[0] + y * direction[1]) / span
    v = (x * down[0] + y * down[1]) / span
    reach = max(.5, float((outer - inside) @ direction) / span)
    v -= np.clip(-u / reach, 0, 1) * ((inside - outer) @ down / span)
    outer_fan = (smoothstep(-.31, .09, u) * (1 - smoothstep(.58, 1.02, u))
                 * smoothstep(-.65, -.23, v) * (1 - smoothstep(.42, .82, v)))
    inner = (smoothstep(reach - .24, reach + .035, -u)
             * (1 - smoothstep(reach + .32, reach + .57, -u))
             * smoothstep(-.28, .04, v) * (1 - smoothstep(.39, .72, v)))
    below = (smoothstep(.15, .33, v) * (1 - smoothstep(.45, .79, v))
             * smoothstep(-reach - .25, -reach + .12, u) * (1 - smoothstep(.15, .65, u)))
    # Keep the central under-eye roll and upper lid. Only feather the
    # narrow lines at the two ends of the roll into the corner fans.
    below *= .17 + .74 * smoothstep(.02, .39, np.abs(u + reach * .5))
    zone = np.maximum(outer_fan, np.maximum(below, inner))
    # Keep the two sides disjoint, including on a foreshortened face.
    nasal = .5 * (p[133] + p[362])
    along = ((outer - nasal) @ direction) / span
    zone *= smoothstep(0, .13, u + along)
    outside = np.ones_like(zone, np.uint8)
    cv2.fillPoly(outside, [np.rint(p[ids] - [left, top]).astype(np.int32)], 0)
    clearance = cv2.distanceTransform(outside, cv2.DIST_L2, 5)
    zone *= smoothstep(max(1.2, span * .05), max(2.7, span * .145), clearance)

    # The general skin gate rejects the dark pixels in a deep crease.
    # Close only narrow holes, keeping hair, brows and the face edge out.
    size = max(1, round(span * .046))
    shape = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2*size+1, 2*size+1))
    envelope = cv2.morphologyEx(face.mask[sl], cv2.MORPH_CLOSE, shape)
    zone *= smoothstep(.12, .77, _soft(envelope, span * .019))
    if zone.max() < .01:
        return None
    return sl, zone, span, down, inner


def _measure(pixels, correction, span, down, inner):
    rgb = cv2.addWeighted(pixels, 1, correction, 1/32, 0, dtype=cv2.CV_32F)
    luma = cv2.cvtColor(np.clip(rgb, 0, 255), cv2.COLOR_RGB2GRAY)
    return _folds(luma, span, down, inner)


def _original_patch(face, roi, sl, delta, zone, span, down, inner):
    """Re-measure fine lines at export scale, before the common shape warp.

    The reduced face can miss a fine crease in a large camera file. Only two
    small patches need higher precision. Bound the filtering grid independent
    of export size; leave original texture outside the detected lines intact.
    """
    height, width = roi.shape[:2]
    ys, xs = sl
    region = np.s_[round(ys.start*height/face.h):round(ys.stop*height/face.h),
                   round(xs.start*width/face.w):round(xs.stop*width/face.w)]
    patch = roi[region]
    h, w = patch.shape[:2]
    scale = min(1., 210 / (span * w / zone.shape[1]))
    size = (max(2, round(w * scale)), max(2, round(h * scale)))
    pixels = cv2.resize(patch, size, interpolation=cv2.INTER_AREA) if scale < 1 else patch
    measured = _measure(pixels, cv2.resize(delta[sl], size),
                        span * size[0] / zone.shape[1], down, cv2.resize(inner, size))
    measured *= cv2.resize(zone, size)
    return region, measured


def _write_patch(roi, region, measured, protect):
    patch = roi[region]
    h, w = patch.shape[:2]
    if measured.shape != (h, w):
        measured = cv2.resize(measured, (w, h))
    for start in range(0, h, 160):
        rows = slice(start, start+160)
        part = measured[rows]
        if protect is not None:
            part = part * (1 - protect[region][rows] / np.float32(255))
        layer = cv2.cvtColor(part, cv2.COLOR_GRAY2RGB)
        cv2.add(patch[rows], layer, dst=patch[rows], dtype=cv2.CV_8U)


def add_layers(face, eyes, settings, delta, roi, repaired=None, protect=None):
    """Measure only residual folds after repair, smoothing and eye-bag edits."""
    original = roi.shape[1] > face.w * 1.12 and repaired is None
    pending = []
    # Geometry and frame are immutable for the life of a Face. Keep only the
    # latest measurement per side, keyed by the actual local corrections.
    if not original and not hasattr(face, "_eye_response"):
        face._eye_response = [None, None]
    for side, ids in enumerate(eyes):
        amount = settings.get("crow", 0)
        if side:
            amount = settings.get("crowRight", amount)
        if not amount:
            continue
        result = _region(face, ids, side)
        if result is None:
            continue
        sl, zone, span, down, inner = result
        if settings.get("makeupGuard"):
            zone *= 1 - .0095 * settings["makeupGuard"] * face.cosmetics_protection()[sl]
        level = max(0., min(1., amount * .01))
        zone *= level * (1.77 - .82 * level)
        if original:
            pending.append(_original_patch(face, roi, sl, delta, zone, span, down, inner))
            continue
        target = delta[sl]
        local = cv2.add(target, repaired[sl]) if repaired is not None else target
        cached = face._eye_response[side]
        if cached is None or not np.array_equal(cached[0], local):
            cached = (local.copy(), _measure(face.frame[sl], local, span, down, inner))
            face._eye_response[side] = cached
        pending.append((sl, np.rint(cached[1] * (32 * zone)).astype(np.int16)))
    # The two sampling windows may overlap near the bridge of the nose.
    # Measure both against the same input before applying either change.
    for region, layer in pending:
        if original:
            _write_patch(roi, region, layer, protect)
        else:
            cv2.add(delta[region], cv2.merge((layer, layer, layer)), dst=delta[region])
