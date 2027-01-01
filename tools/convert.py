"""Convert the two IIC networks once. No PyTorch dependency in the desktop app.

Graph definitions adapted from ModelScope skin_retouching by Alibaba, Inc.
Apache-2.0. Flattened modules and removed training-only, deep supervision branches.
"""
import hashlib
from pathlib import Path

import torch
from torch import nn
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[1]
torch.set_num_threads(2)


def load_checked(name, digest, key):
    source = ROOT / "build" / name
    with source.open("rb") as handle:
        check = hashlib.sha256()
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            check.update(block)
    if check.hexdigest() != digest:
        raise ValueError(f"Unexpected checkpoint: {source}")
    return torch.load(source, map_location="cpu", weights_only=True)[key]


class Blend(nn.Module):
    def __init__(self, weights):
        super().__init__()
        self.blocks = nn.ModuleList()
        names = ["inc.conv", *[f"down{i}.mpconv.1" for i in range(1, 5)],
                 *[f"up{i}.conv" for i in range(1, 5)]]
        for name in names:
            out_ch, in_ch = weights[name + ".conv.0.weight"].shape[:2]
            block = nn.Sequential(
                nn.Conv2d(in_ch, out_ch, 3, padding=1), nn.BatchNorm2d(out_ch), nn.ReLU(),
                nn.Conv2d(out_ch, out_ch, 3, padding=1), nn.BatchNorm2d(out_ch), nn.ReLU(),
            )
            block.load_state_dict({k.removeprefix(name + ".conv."): v for k, v in weights.items()
                                   if k.startswith(name + ".conv.")})
            self.blocks.append(block)
        self.output = nn.Conv2d(64, 3, 1)
        self.output.load_state_dict({k: weights["outc.conv." + k] for k in ("weight", "bias")})

    def forward(self, x):
        levels = [self.blocks[0](x)]
        for layer in self.blocks[1:5]:
            levels.append(layer(F.max_pool2d(levels[-1], 2)))
        x = levels.pop()
        for layer in self.blocks[5:]:
            x = F.interpolate(x, scale_factor=2, mode="bilinear", align_corners=True)
            x = layer(torch.cat([levels.pop(), x], 1))
        return torch.sigmoid(self.output(x))


class Spots(nn.Module):
    def __init__(self, weights):
        super().__init__()
        for side in ("ec", "dc"):
            for i in range(1, 7):
                name = f"{side}_images_{i}"
                if name == "dc_images_1":
                    self.dc_images_1 = nn.Conv2d(67, 1, 1)
                    continue
                out_ch, in_ch = weights[name + ".conv.weight"].shape[:2]
                encoder = side == "ec"
                block = nn.Sequential()
                block.add_module("conv", nn.Conv2d(in_ch, out_ch, 3, stride=2 if encoder else 1,
                                                    padding=1, bias=False))
                if name != "ec_images_1":
                    block.add_module("bn", nn.BatchNorm2d(out_ch))
                block.add_module("activation", nn.ReLU() if encoder else nn.LeakyReLU(0.2))
                setattr(self, name, block)
        self.load_state_dict(weights)

    def forward(self, x):
        levels = [x]
        for i in range(1, 7):
            levels.append(getattr(self, f"ec_images_{i}")(levels[-1]))
        x = levels.pop()
        for i in range(6, 0, -1):
            x = F.interpolate(x, scale_factor=2, mode="nearest")
            x = getattr(self, f"dc_images_{i}")(torch.cat([x, levels.pop()], 1))
        return torch.sigmoid(x)


def convert(net, name):
    sample = torch.zeros(1, 3, 64, 64)
    axes = {2: "height", 3: "width"}
    with torch.no_grad():
        torch.onnx.export(net.eval(), sample, str(ROOT / "models" / name), opset_version=17,
                          input_names=["image"], output_names=["result"], dynamo=False,
                          dynamic_axes={"image": axes, "result": axes})
    print("Exported", name)


if __name__ == "__main__":
    convert(Blend(load_checked("portrait.pt",
        "760d0c0b95c4e0a692165677fe2b82dbdf8fbbd4a3780ca966599c627b082993", "generator")), "skin.onnx")
    convert(Spots(load_checked("local.pth",
        "c9e1388b19d9334c90db08308c86de208f535920ee381ae8a9cb63484a78351a", "detection_net")), "spots.onnx")
