"""Compare three fixed lake-sample sites to the annotated four-pane review.

Input is the original 1898 x 890 review screenshot. Read only the photo
on the right. No pixel data or local paths are written to the report.
"""
from pathlib import Path
import argparse
import json
import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/"build"/"preset-match"
SITES = np.float32([[824,437],[877,437],[866,485]])


def load(path, bounds=None):
    with Image.open(path) as image:
        if bounds is not None:
            if image.width<bounds[2] or image.height<bounds[3]:
                raise ValueError("Missing review pane")
            image = image.crop(bounds)
        return np.asarray(image.convert("RGB"))


def gray(frame):
    return cv2.cvtColor(frame,cv2.COLOR_RGB2GRAY)


def locate(pane, reference):
    sift = cv2.SIFT_create(contrastThreshold=.008,nOctaveLayers=4)
    a,da = sift.detectAndCompute(gray(pane),None)
    b,db = sift.detectAndCompute(gray(reference),None)
    if da is None or db is None:
        raise ValueError("No features in review image")
    pairs = cv2.BFMatcher().knnMatch(da,db,k=2)
    chosen = [m for m,n in pairs if m.distance<.79*n.distance]
    if len(chosen)<40:
        raise ValueError("Review must contain the original lake photograph")
    source = np.float32([a[m.queryIdx].pt for m in chosen])
    target = np.float32([b[m.trainIdx].pt for m in chosen])
    matrix,inliers = cv2.estimateAffinePartial2D(source,target,ransacReprojThreshold=1.8)
    if matrix is None or inliers.sum()<40 or inliers.mean()<.45:
        raise ValueError("The original preview could not be registered reliably")
    inverse = cv2.invertAffineTransform(matrix)
    coords = SITES*np.float32([reference.shape[1]/1536,reference.shape[0]/1024])
    centres = coords@inverse[:,:2].T + inverse[:,2]
    scale = np.linalg.norm(inverse[0,:2])*reference.shape[1]/1536
    return np.rint(centres).astype(int),scale,int(inliers.sum())


def contrast(image, scale=1., valid=None):
    def avg(values,size):
        return cv2.GaussianBlur(values,(0,0),size*scale)
    y = gray(image.astype(np.float32))
    if valid is None:
        return avg(y,1.25)-avg(y,5)
    intensity = y*valid
    return (avg(intensity,1.25)/np.maximum(avg(valid,1.25),1.e-5)
            -avg(intensity,5)/np.maximum(avg(valid,5),1.e-5))


def compare(path):
    pane = load(path,(1250,0,1805,890))
    reference = load(DATA/"cream.raw",(200,102,1503,970))
    centres,scale,n = locate(pane,reference)
    red = (pane[...,0]>205)&(pane[...,1]<60)&(pane[...,2]<72)
    valid = cv2.erode(np.float32(~red),np.ones((7,7),np.uint8))
    ref = contrast(pane,scale,valid)
    support = cv2.GaussianBlur(valid,(0,0),5*scale)
    rows = []
    report = json.loads((DATA/"compare-metrics.json").read_bytes())
    offline = report["groups"][0]["rows"][0]["files"][3].split("/")[0]
    runs = ["delivery","blemLocal",report["run"],offline]
    configs = [json.loads((DATA/name/"params.json").read_bytes())["cream"] for name in runs[:3]]
    if not configs[0]==configs[1]==configs[2]:
        raise ValueError("Preset parameters differ")
    images = [load(DATA/name/"cream.png") for name in runs]
    if not np.array_equal(images[2],images[3]):
        raise ValueError("Matched and standalone results differ")
    before,previous,after = [contrast(a) for a in images[:3]]
    for (x,y),(u,v) in zip(SITES.astype(int),centres):
        if min(u,v,ref.shape[1]-u,ref.shape[0]-v)<20 or support[v,u]<.95:
            raise ValueError("Too little unmarked skin near the measurement")
        sample = ref[v-2:v+3,u-2:u+3]
        row = dict(x=int(x),y=int(y),prior=round(float(before[y,x]),2),
                   previous=round(float(previous[y,x]),2),
                   current=round(float(after[y,x]),2),reference=round(float(ref[v,u]),2),
                   reference_range=np.round([float(sample.min()),float(sample.max())],2).tolist(),
                   usable=round(float(support[v,u]),3))
        rows.append(row)
    return {"inliers":n,"versions":["2027.01.01.1237","2027.01.01.1832",report["version"]],"samples":rows}


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("screenshot",type=Path)
    args = parser.parse_args()
    result = compare(args.screenshot)
    print(json.dumps(result,ensure_ascii=False,indent=2))
