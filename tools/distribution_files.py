"""Application files shared by the study installer and local development ZIP.

Keep the file list independent from optional documentation and photo fixtures.
Paths are relative to the root of the installed application.
"""

MODELS = set("""garment.onnx groups.onnx landscape.onnx pet.tflite point.tflite face.task
    pose.task hand.task matte.onnx skin.onnx spots.onnx segment.tflite yunet.onnx""".split())

MODULES = """anatomy camera shape_model shape_motion selections blemishes brushes catalog chroma
    color response complexion culling engine eye_wrinkles face_tools film geometry layers photos
    pixparams portrait preset_io preset_store regions sky_tools studio_background image_ai look_cache vision worker""".split()

ENTRY = (
    "像素雪糕.exe", "app/index.html", "app/snow.ico", "app/ui/editor.css",
    "app/ui/editor.js", "app/ui/editor.js.LEGAL.txt", "app/films.json",
    "app/flags.json", "app/shape_response.json", "app/skin_tones.json",
    "app/camera_response.npz", "app/camera_controls.json", "app/preset_catalog.json",
    "app/preset_fixed.json", "app/look_catalog.json", "app/look_medians.json",
    "app/look_bands.json", "app/hair_tones.json",
)
