"""Skin colour controls shared by the face and the visible body.

Approximate full-strength changes on an 8-bit luminance axis. The adjustment
is independent of image dimensions, preset names and the number of faces.
"""
import cv2
import numpy as np
from vision import smoothstep, soften

SHARED = ("light", "whiteSkin", "blush", "skinTemp", "skinTint")
FACE_FINISH = ("faceFrequency", "fineSkin", "lowSkin", "moistSkin")
# Local preview calibration in 8-bit levels. Slider half steps reduce
# texture contrast approximately linearly, but the tonal response bends.
# Apply only to the tone, leaving the signed detail strength linear.
TONE_CURVATURE = {"smooth": .85, "moistSkin": 2.25, "faceFrequency": .62}


def _response(points):
    # Keep black and white neutral. Interpolate once, outside the preview loop.
    axis = np.array([0, 28, 60, 90, 115, 145, 180, 210, 240, 255])
    return np.stack([np.interp(np.arange(256), axis, p) for p in points], 1).astype(np.float32)


# Measured midtone amplitudes. Ease off on both ends so that glints in
# backlit skin retain their colour. The two controls have different shoulders.
_LIGHT = _response((
    [0, 3, 13, 20, 21, 19, 17, 11, 3, 0],
    [0, 3, 12, 18, 22, 23, 23, 18, 7, 0],
    [0, 3, 11, 17, 22, 26, 27, 23, 11, 0],
))
_WHITE = _response((
    [0, 5, 13, 17, 18, 16, 12, 6, 2, 0],
    [0, 6, 17, 23, 25, 25, 21, 13, 5, 0],
    [0, 8, 23, 32, 35, 34, 28, 21, 9, 0],
))
_BLUSH = _response((
    [0, 6, 17, 23, 21, 18, 12, 6, 2, 0],
    [0, 0, -1, 0, 1, 3, 3, 2, 0, 0],
    [0, 0, -1, 0, 1, 3, 3, 2, 0, 0],
))


def response(rgb, y, key):
    """Return the full-strength signed RGB delta, before semantic masking."""
    index = y.astype(np.uint8)
    if key == "light":
        return _LIGHT[index]
    if key == "whiteSkin":
        # The blue lift weakens on already neutral skin and in white reflections.
        warmth = np.clip((rgb[..., 0].astype(np.float32)-rgb[..., 2]) / 52., 0., 1.2)
        diff = _WHITE[index]
        diff += (1-warmth[..., None]) * (diff[..., 1:2]-diff)
        return diff
    if key == "blush":
        diff = _BLUSH[index]
        red = rgb[..., 0].astype(np.float32)-rgb[..., 1]
        diff += smoothstep(38, 62, red)[..., None] * np.array([3., -5., -4.], np.float32)
        return diff
    shift = [23., 2., -20.] if key == "skinTemp" else [11., -14., 10.]
    return (4/255 * y * (1-y/255))[..., None] * np.array(shift, np.float32)


def flatten(y,width):
    """Balance uneven lighting and sensor noise in separate bands."""
    broad=soften(y,max(2,width*.044))
    mid=soften(y,max(1,width*.0035))
    fine=soften(y,max(.65,width*.00195))
    return np.clip(broad-mid,-18,18)*.52+np.clip(fine-y,-9,9)*.45


def texture_finish(rgb, y, prediction, width, repaired):
    """Shape the unused part of the skin network's prediction.

    A spot already filled by the local repair must not acquire a second
    sharp peak. Keep pore-scale contrast instead of attenuating every
    mid-frequency detail regardless of the predicted correction.
    """
    residual = prediction.astype(np.float32) * (1 / 32)
    if repaired:
        residual = soften(residual, max(.72, width * .0036))
    luminance = cv2.cvtColor(residual, cv2.COLOR_RGB2GRAY)
    residual *= .53
    residual += (.32 * luminance)[..., None]
    np.clip(residual, -11, 15, out=residual)
    tone = smoothstep(8, 64, y) * (1 - smoothstep(205, 251, y))
    transition = soften(rgb, max(2., width * .047)) - soften(rgb, max(1., width * .019))
    residual += .04 * np.clip(transition, -15, 15)
    residual -= (.62 * tone)[..., None]
    return residual


def finish_layers(source, skin, marks, width, requested):
    """Return independent layers measured on the current repaired surface.

    The frequency master still softens uneven transitions with both children
    at zero. The high band controls pore contrast and the low band controls
    broader lighting. All radii are relative to the face's working width.
    """
    rgb = source.astype(np.float32)
    weight = skin * (1 - marks)
    if "fineSkin" in requested:
        fine = np.clip(rgb - soften(rgb, max(.7, width * .0043)), -15, 15)
        yield "fineSkin", fine * (.83 * weight)[..., None]
        del fine
        if len(requested) == 1:
            return
    y = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    tone = smoothstep(9, 72, y) * (1 - smoothstep(198, 250, y))
    # Give adjacent midtones some influence on the broad base without
    # sampling a dark hair strand or a bright background at full weight.
    context = weight + .25 * (1 - weight) * tone * (1 - marks)
    weighted = rgb * context[..., None]

    def mean(radius):
        sigma = max(1.3, width * radius)
        local = soften(weighted, sigma)
        local /= np.maximum(.015, soften(context, sigma))[..., None]
        return local

    if "faceFrequency" in requested or "moistSkin" in requested:
        small = soften(rgb, max(.65, width * .0026))
        medium = mean(.018)
        transition = np.clip(medium - small, -16, 16)
        if "faceFrequency" in requested:
            base = .16 * transition + (.39 * tone)[..., None]
            yield "faceFrequency", base * weight[..., None]
    if "lowSkin" in requested or "moistSkin" in requested:
        broad = mean(.043)
        if "moistSkin" in requested:
            contour = np.clip(broad - medium, -16, 16)
            moist = .27 * transition + .115 * contour - (1.32 * tone)[..., None]
            yield "moistSkin", moist * weight[..., None]
    if "lowSkin" in requested:
        mid = soften(rgb, max(.8, width * .0055))
        yield "lowSkin", np.clip(broad - mid, -22, 22) * (.365 * weight)[..., None]


def even_body(rgb, y, cover):
    """Unify chroma within the skin and lift its lower midtones.

    Normalize the blur by coverage so saturated clothing cannot tint the
    neck. Do not smooth luminance texture or replace the local lighting.
    """
    area = cv2.boundingRect((cover > .01).astype(np.uint8))
    x, t, w, h = area
    if not w:
        return None
    roi = np.s_[t:t+h, x:x+w]
    weight = cover[roi]
    light = y[roi]
    chroma = rgb[roi]-light[..., None]
    chosen = chroma[weight > .44]
    if len(chosen) < 7:
        return None
    center = np.median(chosen, axis=0)
    sigma = max(2., max(y.shape)*.018)
    local = soften(chroma*weight[..., None], sigma)
    local /= np.maximum(.015, soften(weight, sigma))[..., None]
    tint = np.clip(.38*local + .62*center-chroma, -20., 20.)
    support = smoothstep(8., 58., light)*(1-smoothstep(148., 245., light))
    lift = np.clip((255-light)*.079, 0, 13.) * smoothstep(6., 55., light)
    return roi, (lift[..., None]+tint*support[..., None])*weight[..., None]
