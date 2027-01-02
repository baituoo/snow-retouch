"""Offline image-edit drafts. Only plan() is exposed to the desktop bridge.

A future integration may inject an OpenAI client, an explicitly selected
model and a user-approved, metadata-free PNG. This module never constructs a
client, reads credentials or opens an image from a path.
"""

PROMPTS = {
    "master": "自然精修整张照片。统一肤色、光线和背景层次，保留真实皮肤纹理、人物五官及构图。",
    "fill": "在选定区域内延续附近的背景纹理和光影。保持主体、边缘和未选区域不变。",
    "stage": "将背景换成柔和的自然光摄影棚。保留人物、服装及发丝，匹配原来的拍摄视角和投影。",
    "spring": "为背景添加疏密自然的春日樱花和柔和散景，保留人物面部、服装和原始构图。",
    "summer": "将背景调成晴朗夏日，天空清透，阳光自然。保持原有人物、镜头视角和阴影方向。",
    "autumn": "把背景植被调整为秋天的金黄色，加入少量自然落叶。保留人物及建筑细节。",
    "winter": "为地面和远景添加自然积雪，保持人物面部、衣物和原始透视，统一环境光。",
    "passers": "去除背景中的无关路人，保留主体人物和同行者，根据周围纹理重建被遮挡的背景。",
    "lawn": "补齐草坪裸露和枯黄的区域，匹配草叶方向、景深和光线，不改动人物及道路。",
    "props": "修复道具上明显的破损和污渍，保持原有材质、轮廓和人物握持关系。",
    "clothes": "替换为适合证件照的深色正装和简洁白衬衫。保留脸部、头发、体态、背景及原始构图。",
    "sky": "仅替换天空为自然蓝天和少量白云，保留建筑和发丝边缘，匹配原来的光向和地平线。",
}


def plan(task, prompt=None):
    if not isinstance(task, str) or task not in PROMPTS:
        raise ValueError("未知图像任务")
    if prompt is None:
        prompt = PROMPTS[task]
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 2000:
        raise ValueError("编辑说明应包含 1 到 2000 个字符")
    return {"task": task, "prompt": prompt.strip(), "connected": False}


def edit_with_client(client, *, task, prompt, model, png, approved=False, mask_png=None):
    """Explicit SDK adapter, deliberately unreachable from the offline worker."""
    if approved is not True:
        raise PermissionError("请先确认发送本次编辑的图像和提示词")
    draft = plan(task, prompt)
    if not isinstance(model, str) or not model.strip():
        raise ValueError("需要指定图像编辑模型")
    def upload(name, data):
        if not isinstance(data, bytes) or not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("需要 PNG 格式的内存图像")
        return (name, data, "image/png")
    fields = dict(model=model.strip(), prompt=draft["prompt"], image=upload("image.png", png))
    if mask_png is not None:
        fields["mask"] = upload("mask.png", mask_png)
    return client.images.edit(**fields)
