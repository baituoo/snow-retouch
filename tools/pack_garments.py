"""Prepare an ATR clothing parser. Runs offline on the development machine only.
python tools/pack_garments.py build/local-models/cloth-source.onnx models/garment.onnx
Requires onnx 1.17.0. Each convolution is stored with a scale per output channel.
"""
import hashlib
from pathlib import Path
import sys
import numpy as np
import onnx
from onnx import numpy_helper as nh, helper

source, dest = map(Path, sys.argv[1:])
if hashlib.sha256(source.read_bytes()).hexdigest()!="04c7d1d070d0e0ae943d86b18cb5aaaea9e278d97462e9cfb270cbbe4cd977f4":
    raise ValueError("Unexpected source")
model=onnx.load(str(source))
graph=model.graph
assert graph.output[1].name=="1739"
# Only fused parsing logits are used. Exclude the auxiliary training outputs.
del graph.output[2:]
del graph.output[0]
pending=[]
weights=[]
eligible={nd.input[1] for nd in graph.node if nd.op_type=="Conv"}
for item in graph.initializer:
    if item.name not in eligible or len(item.raw_data)<65536:
        weights.append(item)
        continue
    data=nh.to_array(item)
    scales=np.maximum(np.max(np.abs(data),axis=(1,2,3)),1.0e-9)/127
    q=np.rint(data/scales[:,None,None,None]).clip(-127,127).astype(np.int8)
    code=[nh.from_array(a,item.name+s) for a,s in [(q,"_q"),(scales,"_scale"),(np.zeros(len(q),np.int8),"_zp")]]
    weights.extend(code)
    pending.append(helper.make_node("DequantizeLinear",[v.name for v in code],[item.name],axis=0,name=item.name+"_decode"))
del graph.initializer[:]
graph.initializer.extend(weights)
nodes=list(graph.node)
del graph.node[:]
graph.node.extend(pending+nodes)
model.doc_string="ATR 18 classes. Per-output-channel q8 storage and fused parsing output only."
onnx.checker.check_model(model)
onnx.save(model,str(dest))
print(len(pending),dest.stat().st_size,hashlib.sha256(dest.read_bytes()).hexdigest())
