"""Convert the Intel Open Model Zoo 2023.0 FP16 age/gender model to ONNX.

Input directory contains age.xml and age.bin from the official 0013 release.
Weights remain FP16 in the distribution. Arithmetic is performed in FP32.
Requires onnx 1.17 at build time only.
"""
import hashlib
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

import numpy as np
from onnx import TensorProto, checker, helper, numpy_helper


def convert(folder):
    xml = (folder / "age.xml").read_bytes()
    weights = (folder / "age.bin").read_bytes()
    digests = (
        "a3c4c149f644a8cbcf81fb9fe5c9eb2500c5a102c6dea8ed9ef748eb60e07a0205371d5a839f26592848433971ea8547",
        "667b71d543f455e5683c70de8ae6db303e8c2362b1e25d3b2539a2ce80bb689ccedefb79b2111b0b8cb6dafcbb2cc5b4",
    )
    if tuple(hashlib.sha384(a).hexdigest() for a in (xml, weights)) != digests:
        raise ValueError("Unexpected Open Model Zoo input")
    tree = ET.fromstring(xml)
    nodes, const, outputs = [], [], []
    edges = tree.findall("edges/edge")
    for item in tree.findall("layers/layer"):
        idx, kind = item.get("id"), item.get("type")
        attrs = item.find("data")
        name = "n" + idx
        incoming = sorted((int(e.get("to-port")), "n" + e.get("from-layer"))
                          for e in edges if e.get("to-layer") == idx)
        inputs = [x for _, x in incoming]
        def ints(k):
            return [int(x) for x in attrs.get(k).split(",")]
        if kind == "Parameter":
            image = helper.make_tensor_value_info(name, TensorProto.FLOAT, ints("shape"))
        elif kind == "Const":
            a = np.frombuffer(weights, "<f2", int(attrs.get("size"))//2, int(attrs.get("offset")))
            const.append(numpy_helper.from_array(a.reshape(ints("shape")), name))
        elif kind == "Result":
            dims = [int(v.text) for v in item.findall("input/port/dim")]
            alias = "group" if dims[1] == 2 else "band"
            nodes.append(helper.make_node("Identity", inputs, [alias]))
            outputs.append(helper.make_tensor_value_info(alias, TensorProto.FLOAT, dims))
        elif kind == "Convert":
            nodes.append(helper.make_node("Cast", inputs, [name], to=TensorProto.FLOAT))
        elif kind in ("Convolution", "MaxPool"):
            options = dict(strides=ints("strides"), pads=ints("pads_begin")+ints("pads_end"),
                           dilations=ints("dilations"))
            if kind == "MaxPool":
                options.update(kernel_shape=ints("kernel"), ceil_mode=1)
            nodes.append(helper.make_node("Conv" if kind=="Convolution" else kind, inputs, [name], **options))
        elif kind == "SoftMax":
            nodes.append(helper.make_node("Softmax", inputs, [name], axis=int(attrs.get("axis"))))
        elif kind in ("ReLU", "Add"):
            nodes.append(helper.make_node("Relu" if kind=="ReLU" else kind, inputs, [name]))
        else:
            raise ValueError(kind)
    graph=helper.make_graph(nodes, "portrait-group-suggestion", [image], outputs, const)
    model=helper.make_model(graph, opset_imports=[helper.make_opsetid("",13)], ir_version=8)
    checker.check_model(model, full_check=True)
    return model.SerializeToString()


if __name__ == "__main__":
    output = convert(Path(sys.argv[1]))
    with Path(sys.argv[2]).open("xb") as dest:
        dest.write(output)
    print(hashlib.sha256(output).hexdigest())
