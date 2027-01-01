"""Synthetic codec and watermark tests. All generated files live in a temporary folder."""
import base64
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

import engine
import layers
import photos
import worker


class OutputTest(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name)
        self.src=np.random.default_rng(4).integers(0,256,(240,360,3),dtype=np.uint8)
        self.logo=self.folder/"半透明.png"
        stamp=np.zeros((50,100,4),np.uint8)
        stamp[5:-5,10:-10]=[220,40,80,128]
        Image.fromarray(stamp).save(self.logo)

    def save(self,fmt,alpha=None,**options):
        result=photos.write_result(self.src,alpha,self.folder,"源图",{"format":fmt,**options})
        path=Path(result["path"])
        self.assertEqual(path.stat().st_size,result["bytes"])
        with Image.open(path) as f:
            f.load()
            self.assertEqual(f.size,(360,240))
            self.assertTrue(f.info.get("icc_profile"))
        return result

    def test_limit(self):
        for fmt in ["jpg","webp"]:
            with self.subTest(fmt=fmt):
                plain=self.save(fmt,quality=96)
                self.assertEqual(plain["quality"],96)
                previous=0
                for limit in [30*1024,48*1024,1024**2]:
                    done=self.save(fmt,maxBytes=limit,quality=96)
                    self.assertGreater(done["quality"],previous)
                    previous=done["quality"]
                    self.assertEqual(done["maxBytes"],limit)
                    self.assertLessEqual(done["bytes"],limit)
                    self.assertNotEqual(done["path"],plain["path"])
                self.assertEqual(previous,100)
        self.assertEqual(len(list(self.folder.glob("源图*"))),8)

    def test_alpha_and_lossless(self):
        alpha=np.tile(np.arange(240,dtype=np.uint8)[:,None],(1,360))
        for fmt in ("png","tif","webp"):
            out=self.save(fmt,alpha,maxBytes=44000 if fmt=="webp" else 1024)
            if fmt!="webp":
                self.assertNotIn("quality",out)
                self.assertNotIn("maxBytes",out)
            else:
                self.assertLessEqual(out["bytes"],44000)
            self.assertTrue(np.array_equal(photos.decode(out["path"])[1],alpha))

    def test_too_small_and_invalid(self):
        for fmt in ("jpg","webp"):
            with self.assertRaisesRegex(ValueError,"缩短长边"):
                self.save(fmt,maxBytes=1024)
            for bad in (True,-1,2048.3,1024**3+1):
                with self.assertRaisesRegex(ValueError,"限制"):
                    self.save(fmt,maxBytes=bad)
        self.assertEqual(list(self.folder.iterdir()),[self.logo])

    def test_custom_edge_and_safety(self):
        class Frame:
            path=self.logo
            modified=path.stat().st_mtime_ns
            def render(frame,*args,**kwargs):
                return self.src.copy(),None,np.full(self.src.shape[:2],168,np.uint8)
        def export(edge):
            return engine.Document.export(Frame(),{},self.folder,{"format":"png","edge":edge,"naming":"original"})
        original=self.logo.read_bytes()
        for edge,w,h in [(147,147,98),(4096,360,240),(0,360,240)]:
            saved=export(edge)
            self.assertEqual((saved["width"],saved["height"]),(w,h))
            self.assertEqual(photos.decode(saved["path"])[1].shape,(h,w))
        for edge in [1,-1,12.5,32001]:
            with self.assertRaisesRegex(ValueError,"长边"):export(edge)
        self.assertEqual(original,self.logo.read_bytes())

    def test_alignment_and_transparency(self):
        for w,h in [(240,360),(360,240),(240,240)]:
            for i,pos in enumerate(["tl","tc","tr","cl","cc","cr","bl","bc","br"]):
                opt={"waterMode":"image","waterImage":str(self.logo),"waterOpacity":50,"waterPosition":pos}
                rgb=np.zeros((h,w,3),np.uint8)
                alpha=np.zeros((h,w),np.uint8)
                alpha.flags.writeable=False
                out,a=layers.watermark(rgb,alpha,opt)
                self.assertEqual(a.max(),64)
                self.assertEqual(alpha.max(),0)
                y,x=np.nonzero(a)
                self.assertEqual((int(y.mean()*3/h),int(x.mean()*3/w)),divmod(i,3))
                self.assertTrue(x.min()>0 and y.min()>0 and x.max()<w-1 and y.max()<h-1)
                pixel=out[int(y.mean()),int(x.mean())]
                self.assertTrue(np.allclose(pixel,[220,40,80],atol=2,rtol=0),pixel)
                encoded=worker.handle({"op":"waterPreview","width":w,"height":h,"options":opt})
                with Image.open(io.BytesIO(base64.b64decode(encoded.split(",")[1]))) as frame:
                    py,px=np.nonzero(np.asarray(frame)[:,:,3])
                    self.assertAlmostEqual(x.mean()/w,px.mean()/frame.width,delta=.01)
                    self.assertAlmostEqual(y.mean()/h,py.mean()/frame.height,delta=.01)

    def test_visibility_and_invalid_asset(self):
        for opt in ({"waterMode":"none","watermark":"关闭"},{"watermark":"0","waterOpacity":0},{"watermark":" "}):
            self.assertTrue(np.array_equal(layers.watermark(self.src.copy(),None,opt)[0],self.src))
        for opt in ({},{"waterImage":str(self.folder/"missing.png")}):
            with self.assertRaises(ValueError):
                layers.watermark(self.src.copy(),None,{"waterMode":"image",**opt})
        Image.new("RGBA",(200,80)).save(self.logo)
        with self.assertRaisesRegex(ValueError,"完全透明"):
            layers.watermark(self.src.copy(),None,{"waterMode":"image","waterImage":str(self.logo)})
        for mult in [50,100,200]:
            alpha=np.zeros(self.src.shape[:2],np.uint8)
            _,a=layers.watermark(self.src.copy(),alpha,{"watermark":"像素雪糕","waterSize":mult})
            y,x=np.nonzero(a)
            self.assertGreater(x.mean(),180)
            self.assertGreater(y.mean(),120)
            if mult>50:self.assertGreater(len(y),prior)
            prior=len(y)

    def test_pair_and_orientation(self):
        opt={"format":"png","waterClean":True,"waterMode":"image","waterImage":str(self.logo),
             "waterLayouts":{"portrait":{"waterPosition":"tr"},"landscape":{"waterPosition":"bl"},
                             "square":{"waterPosition":"cc"}}}
        reserved=self.folder/"目标_精修_无水印.png"
        reserved.write_bytes(b"preserve")
        for h,w,i,j in [(240,360,2,0),(360,240,0,2),(270,270,1,1)]:
            source=np.full((h,w,3),118,np.uint8)
            alpha=np.full((h,w),70,np.uint8)
            settings=layers.watermark_settings(opt,w,h)
            row=photos.write_result(source.copy(),alpha.copy(),self.folder,"目标",settings,layers.watermark)
            self.assertIn(" (",row["path"])
            self.assertEqual(Path(row["clean"]["path"]).stem,Path(row["path"]).stem+"_无水印")
            clean,a,_=photos.decode(row["clean"]["path"])
            self.assertTrue(np.array_equal(source,clean))
            self.assertTrue(np.array_equal(alpha,a))
            actual,a,_=photos.decode(row["path"])
            y,x=np.nonzero(a>70)
            self.assertEqual((int(y.mean()*3/h),int(x.mean()*3/w)),(i,j))
        self.assertEqual(reserved.read_bytes(),b"preserve")

    def test_pair_rollback(self):
        opt={"format":"png","waterClean":True,"watermark":"proof"}
        before=set(self.folder.iterdir())
        publish=photos._publish
        def fail_second(tmp,name):
            if "_无水印" in name.stem:raise OSError("test failed write")
            return publish(tmp,name)
        with patch("photos._publish",side_effect=fail_second),self.assertRaisesRegex(OSError,"test failed write"):
            photos.write_result(self.src,None,self.folder,"失败",opt,layers.watermark)
        self.assertEqual(set(self.folder.iterdir()),before)
        opt.update(waterMode="image",waterImage=str(self.folder/"缺失.png"))
        with self.assertRaises(ValueError):
            photos.write_result(self.src,None,self.folder,"失败",opt,layers.watermark)
        self.assertEqual(set(self.folder.iterdir()),before)


if __name__=="__main__":
    unittest.main()
