"""Local inference in oriented, uncropped photo coordinates."""
from functools import lru_cache
from pathlib import Path
import os

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "models"
try:
    THREADS=max(1,min(6,os.cpu_count() or 2,int(os.environ.get("SNOW_THREADS","6"))))
except ValueError:
    THREADS=min(6,os.cpu_count() or 2)
cv2.setNumThreads(THREADS)
cv2.ocl.setUseOpenCL(False)


def fit(image, limit):
    h, w = image.shape[:2]
    ratio = limit / max(h, w)
    if ratio >= 1:
        return image
    return cv2.resize(image, (max(1, round(w * ratio)), max(1, round(h * ratio))),
                      interpolation=cv2.INTER_AREA)


def soften(mask, sigma):
    if sigma < 0.32:
        return mask
    if sigma > 4.5 and min(mask.shape[:2]) >= 48:
        # Use an image pyramid for broad transitions, leaving pore-scale filtering full resolution.
        scale = min(8, int(sigma / 2))
        h, w = mask.shape[:2]
        small = cv2.resize(mask, (max(2,w//scale), max(2,h//scale)), interpolation=cv2.INTER_AREA)
        return cv2.resize(cv2.GaussianBlur(small, (0,0), sigma/scale), (w,h)).reshape(mask.shape)
    return cv2.GaussianBlur(mask, (0, 0), sigma)


def smoothstep(low, high, values):
    x = np.clip((values - low) / (high - low), 0, 1)
    return x * x * (3 - 2 * x)


def segment_image(image, segmenter):
    import mediapipe as mp
    reduced = fit(image, 640)
    input_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(reduced))
    out = segmenter.segment(input_image)
    masks = out.confidence_masks
    # Model classes: background, hair, body skin, face skin, clothes, accessories.
    alpha = 1 - masks[0].numpy_view()
    body = masks[2].numpy_view()
    skin = masks[3].numpy_view()
    hair = masks[1].numpy_view()
    clothes = masks[4].numpy_view()
    classes = np.stack([m.reshape(reduced.shape[:2]) for m in (alpha, body, skin, hair, clothes)], axis=2)
    guide = cv2.cvtColor(reduced, cv2.COLOR_RGB2GRAY)
    guided = np.concatenate([cv2.ximgproc.guidedFilter(guide, block, 5, 95)
                             for block in (classes[:, :, :3], classes[:, :, 3:])], axis=2)
    return np.clip(guided * 0.78 + classes * 0.22, 0, 1)


def model_options():
    """Shared options for every ORT entry point, including a mask-first workflow."""
    import onnxruntime as ort
    config = ort.SessionOptions()
    config.intra_op_num_threads = THREADS
    config.inter_op_num_threads = 1
    config.enable_cpu_mem_arena = False
    config.enable_mem_pattern = False
    config.add_session_config_entry("session.intra_op.allow_spinning", "0")
    # Subnormal activations in the spot model can stall CPU convolution for
    # minutes. Keep the original model sizes, weights and floating-point type.
    config.add_session_config_entry("session.set_denormal_as_zero", "1")
    return config


def portrait_matte(image, coarse):
    """Resolve hair and clothing edges on demand. Use the coarse mask as a sanity check."""
    import onnxruntime as ort
    h, w = image.shape[:2]
    scale = min(576 / min(h,w), 1088 / max(h,w))
    shape = tuple(max(32, 32 * round(n * scale / 32)) for n in (w,h))
    batch = cv2.dnn.blobFromImage(image, 1/127.5, shape, (127.5,)*3)
    options = model_options()
    session = ort.InferenceSession(str(MODELS / "matte.onnx"), sess_options=options,
                                   providers=["CPUExecutionProvider"])
    matte = session.run(["output"], {"input":batch})[0][0,0]
    work = fit(image, 1600)
    target = work.shape[1::-1]
    initial = cv2.resize(coarse, target)
    matte = cv2.resize(matte, target, interpolation=cv2.INTER_CUBIC)
    # A close portrait model can miss a second person in a group photo.
    if np.mean(matte) < .35 * np.mean(initial) or np.mean(abs(matte-initial)) > .31:
        matte = initial
    else:
        matte = np.maximum(matte, smoothstep(.91, .993, initial) * .97)
    guide = cv2.cvtColor(work, cv2.COLOR_RGB2GRAY)
    sharp = cv2.ximgproc.guidedFilter(guide, matte, 4, 44)
    return np.clip(.37 * matte + .63 * sharp, 0, 1)


def find_landmarks(image, detector, landmarker):
    """YuNet locates distant faces, then Face Landmarker refines each crop."""
    import mediapipe as mp
    h, w = image.shape[:2]
    if min(h, w) < 40:
        return []
    search = fit(image, 1200)
    h0, w0 = search.shape[:2]
    detector.setInputSize((w0, h0))
    _, boxes = detector.detect(cv2.cvtColor(search, cv2.COLOR_RGB2BGR))
    faces = []

    def detect(x, y, right, bottom):
        part = image[y:bottom, x:right]
        if min(part.shape[:2]) < 30:
            return
        sample = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(fit(part, 640)))
        result = landmarker.detect(sample)
        for points in result.face_landmarks:
            pts = np.array([(x + p.x * (right - x), y + p.y * (bottom - y)) for p in points],
                           dtype=np.float32)
            width = np.ptp(pts[:, 0])
            if width < 32 or np.ptp(pts[:, 1]) < 35:
                continue
            center = pts[1]
            if any(np.linalg.norm(center - old[1]) < 0.38 * width for old in faces):
                continue
            faces.append(pts)

    if boxes is not None:
        for box in boxes[:16]:
            bx, by, bw, bh = box[:4] * np.array([w/w0, h/h0, w/w0, h/h0])
            cx, cy = bx + bw/2, by + bh/2
            pad = 0.95 * max(bw, bh)
            detect(max(0, round(cx - pad)), max(0, round(cy - pad)),
                   min(w, round(cx + pad)), min(h, round(cy + pad)))
    if not faces or (boxes is not None and len(faces) < len(boxes)):
        detect(0, 0, w, h)
    return sorted(faces, key=lambda points: points[1, 0])[:16]


@lru_cache(maxsize=1)
def detectors():
    import mediapipe as mp
    vision = mp.tasks.vision
    def base(file):
        return mp.tasks.BaseOptions(model_asset_buffer=(MODELS / file).read_bytes())
    face = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
        base_options=base("face.task"), num_faces=4,
        min_face_detection_confidence=0.45, min_face_presence_confidence=0.55))
    segmenter = vision.ImageSegmenter.create_from_options(vision.ImageSegmenterOptions(
        base_options=base("segment.tflite"), output_confidence_masks=True))
    data = np.frombuffer((MODELS / "yunet.onnx").read_bytes(), dtype=np.uint8)
    detector = cv2.FaceDetectorYN.create("onnx", data, np.empty(0, np.uint8),
                                        (320, 320), 0.75, 0.3, 1000)
    return detector, face, segmenter


def close():
    if detectors.cache_info().currsize:
        _, face, segmenter = detectors()
        face.close()
        segmenter.close()
        detectors.cache_clear()
    net.cache_clear()
    group_model.cache_clear()


USE_GPU = os.environ.get("SNOW_CPU") != "1"


def device_label():
    return "DirectML" if USE_GPU else "CPU"


@lru_cache(maxsize=2)
def net(name):
    import onnxruntime as ort
    config = model_options()
    providers = ["CPUExecutionProvider"]
    if USE_GPU and "DmlExecutionProvider" in ort.get_available_providers():
        providers.insert(0, "DmlExecutionProvider")
    return ort.InferenceSession(str(MODELS / name), sess_options=config, providers=providers)


@lru_cache(maxsize=1)
def group_model():
    """Keep this small CPU classifier separate from the two skin model slots."""
    import onnxruntime as ort
    return ort.InferenceSession(str(MODELS / "groups.onnx"), sess_options=model_options(),
                                providers=["CPUExecutionProvider"])


def group_suggestion(face):
    """Suggest a retouch group locally. Do not retain scores, age or embeddings."""
    if hasattr(face, "_group_hint"):
        return face._group_hint
    face._group_hint = ""
    if face.width < 44 or not (MODELS / "groups.onnx").is_file():
        return ""
    pts = face.points
    cx, cy = (pts.min(axis=0) + pts.max(axis=0)) * .5
    side = float(np.ptp(pts, axis=0).max())
    dx, dy = pts[263] - pts[33]
    if np.hypot(dx, dy) < .31 * side:
        return ""
    angle = float(np.degrees(np.arctan2(dy, dx)))
    samples = []
    try:
        model = group_model()
        for width in (1.12, 1.28):
            transform = cv2.getRotationMatrix2D((float(cx), float(cy)), angle, 62 / (side * width))
            transform[:, 2] += [30.5-cx, 30.5-cy]
            crop = cv2.warpAffine(face.frame, transform, (62, 62), borderMode=cv2.BORDER_REFLECT_101)
            group, band = model.run(["group", "band"], {"n0": cv2.dnn.blobFromImage(crop, swapRB=True)})
            samples.append((float(group.flat[0]), float(band.flat[0])*100))
    except Exception:
        # This optional classifier must not block editing if unavailable.
        return ""
    scores, ages = np.array(samples).T
    if not np.isfinite(samples).all() or np.ptp(ages) > 13:
        return ""
    if ages.max() <= 13:
        face._group_hint = "儿童"
    elif ages.min() >= 16 and (scores.min() >= .76 or scores.max() <= .24):
        face._group_hint = ("长辈" if ages.min() >= 55 else "") + ("女" if scores.mean() > .5 else "男")
    return face._group_hint


def neural_layers(frame):
    """The smooth network predicts blend coefficients. The other predicts spot probabilities."""
    h, w = frame.shape[:2]
    def run(filename, size):
        global USE_GPU
        batch = cv2.dnn.blobFromImage(frame, 1/127.5, (size, size), (127.5, 127.5, 127.5))
        try:
            session = net(filename)
            if "DmlExecutionProvider" not in session.get_providers():
                USE_GPU = False
            result = session.run(None, {"image": batch})[0][0]
            if not np.isfinite(result).all():
                raise FloatingPointError("模型输出无效")
        except Exception:
            if not USE_GPU:
                raise
            USE_GPU = False
            net.cache_clear()
            result = net(filename).run(None, {"image": batch})[0][0]
        return cv2.resize(result.transpose(1, 2, 0), (w, h), interpolation=cv2.INTER_LINEAR)
    if min(w, h) < 80:
        return np.full(frame.shape, 0.5, np.float32), np.zeros((h, w), np.float32)
    blend = run("skin.onnx", 512 if USE_GPU or max(h, w) > 300 else 320)
    spot = run("spots.onnx", 640 if USE_GPU or max(h, w) > 420 else 384)
    return blend, spot


def analyze(image):
    detector, mesh, segmenter = detectors()
    faces = find_landmarks(image, detector, mesh)
    masks = segment_image(image, segmenter)
    return faces, masks
