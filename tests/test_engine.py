"""Offline numerical and persistence checks. Fixtures are copied to temporary folders."""
import os
os.environ.setdefault("SNOW_CPU","1")
os.environ.setdefault("OPENBLAS_NUM_THREADS","1")
os.environ.setdefault("OMP_NUM_THREADS","4")

import sys
import unittest
import tempfile
import shutil
from pathlib import Path
import json
import itertools
import cv2
import numpy as np
from PIL import Image

import brushes
import color
import chroma
import geometry
import engine
import portrait
import regions
import photos
import vision
import anatomy
import film
import pixparams
import worker
import culling
import layers
from catalog import Catalog

ROOT=vision.ROOT
SAMPLE=ROOT/"samples"/"lake.png"
MULTI=ROOT/"samples"/"courtyard.png"
STUDIO=ROOT/"samples"/"studio.png"


def changes(a,b):
    return int(cv2.absdiff(a,b).sum())


def tearDownModule():
    worker.documents.clear()
    anatomy.close()
    vision.close()


class Portrait(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc=engine.Document(MULTI)
        cls.original=cls.doc.render({},edge=840)[0]

    @classmethod
    def tearDownClass(cls):
        del cls.doc

    def apply(self,p):
        return self.doc.render(p,edge=840)[0]

    def test_all_announced_face_layers(self):
        self.assertEqual(len(self.doc.faces),2)
        for key in portrait.KEYS:
            with self.subTest(key=key):
                result=self.apply({key:93})
                self.assertGreater(changes(self.original,result),0)
                self.assertEqual(result.shape,self.original.shape)
        self.assertEqual(changes(self.original,self.apply({})),0)

    def test_face_and_group_precedence(self):
        left={"faces":{"0":{"light":88}}}
        right={"faceGroups":{"1":"男"},"profiles":{"男":{"light":88}}}
        left_delta=cv2.absdiff(self.apply(left),self.original)
        right_delta=cv2.absdiff(self.apply(right),self.original)
        self.assertGreater(left_delta[:,:410].sum(),0)
        self.assertEqual(left_delta[:,420:].sum(),0)
        self.assertGreater(right_delta[:,420:].sum(),0)
        self.assertEqual(right_delta[:,:410].sum(),0)
        self.assertEqual(changes(self.original,self.apply(dict(right,faces={"1":{"light":0}}))),0)

    def test_grouped_body_and_hair(self):
        # The same profile can be assigned to either actor. The other head
        # must not change, even on repeated previews that reuse the scene cache.
        for field in ({"hairDye":8,"hairDyeAmount":75},{"hairLight":65},{"bodyLight":65}):
            pictures=[]
            for i in range(2):
                params={"faceGroups":{str(i):"长辈女"},"profiles":{"长辈女":field}}
                pictures.append(self.apply(params))
                delta=cv2.absdiff(self.original,pictures[-1])
                self.assertGreater(delta.sum(),500,field)
                distant=delta[:,:240] if i==1 else delta[:,620:]
                self.assertEqual(distant.sum(),0,field)
                off={k:0 for k in field}
                self.assertTrue(np.array_equal(self.apply({**params,"faces":{str(i):off}}),self.original))
                self.assertTrue(np.array_equal(pictures[-1],self.apply(params)))
            self.assertFalse(np.array_equal(*pictures))
        self.assertTrue(np.array_equal(self.original,self.apply({"hairDye":8,"hairDyeAmount":0})))
        for kind in ("hair","body"):
            group={"faceGroups":{"1":"男"},"selectedGroup":"男"}
            named=self.doc.render(group,edge=840,show=kind)[0]
            own=self.doc.render({"selectedFace":1},edge=840,show=kind)[0]
            missing=self.doc.render({"selectedGroup":"儿童"},edge=840,show=kind)[0]
            np.testing.assert_array_equal(named,own)
            np.testing.assert_array_equal(missing,self.original)
            np.testing.assert_array_equal(own[:,:240],self.original[:,:240])
            self.assertGreater(changes(own,self.original),500)

    def test_beard_subcontrols(self):
        self.assertEqual(changes(self.original,self.apply({"beardBlue":100,"beardStubble":100})),0)
        self.assertEqual(changes(self.original,self.apply({"beard":90,"beardBlue":0,"beardStubble":0})),0)
        a=self.apply({"beard":90,"beardBlue":0})
        b=self.apply({"beard":90,"beardStubble":0})
        self.assertGreater(changes(a,self.original),0)
        self.assertGreater(changes(a,b),0)

    def test_numeric_presets_and_cosmetics(self):
        data=json.loads((ROOT/"frontend/recipes.json").read_text("utf8"))
        self.assertEqual(len(data["faces"]),8)
        self.assertEqual(len(data["skin"]),4)
        self.assertEqual(set(data["faces"][1]["params"]),set(pixparams.SHAPE_FLAGS))
        self.assertEqual(data["faces"][1]["params"]["pupilSize"],18)
        self.assertEqual(data["faces"][1]["params"]["faceWidth"],-32)
        for group in ("faces","skin"):
            for entry in data[group]:
                result=self.apply({"faces":{"0":entry["params"]}})
                if entry["name"]=="无":
                    self.assertEqual(changes(result,self.original),0)
                else:
                    self.assertGreater(changes(result,self.original),100)
                    # The left person's padded face frame crosses the image centre.
                    # Verify the full area outside it, including the second person's frame.
                    hh,ww=result.shape[:2]
                    l,t,r,b=[round(q*n) for q,n in zip(self.doc.faces[0].rect,[ww,hh,ww,hh])]
                    outside=np.ones((hh,ww),bool)
                    outside[t:b,l:r]=False
                    self.assertTrue(np.array_equal(result[outside],self.original[outside]))
        for key,name in (("lip","lips"),("cheek","cheeks"),("brow","brows")):
            out=[]
            for _,swatch,amount in data[name]:
                result=self.apply({key+"Paint":amount,key+"Swatch":swatch})
                self.assertGreater(changes(result,self.original),0)
                out.append(result.sum())
            self.assertGreater(len(set(out)),len(out)*.7)

    def test_protection_and_roi(self):
        p={"light":80,"faces":{"1":{"enlarge":45}}}
        delta=changes(self.original,self.apply(p))
        strokes=[{"mode":"protect","points":[[.18,.52],[.82,.52]],"radius":.41,"amount":100}]
        self.assertGreater(delta,0)
        # Light now covers exposed body skin as well. This stroke fully
        # protects the two faces but ends above the bottom of the neckline.
        protected=self.apply(dict(p,strokes=strokes))
        weights=brushes.protection(self.original.shape,strokes)
        np.testing.assert_array_equal(protected[weights==255],self.original[weights==255])
        self.assertGreater(changes(protected[weights<100],self.original[weights<100]),0)
        full=[dict(strokes[0],radius=.60)]
        np.testing.assert_array_equal(self.apply(dict(p,strokes=full)),self.original)
        for key in ["protect","skin","clothes","hair","body"]:
            out=self.doc.render(dict(p,strokes=strokes),edge=650,show=key)[0]
            self.assertTrue(np.isfinite(out).all())
        self.assertEqual(changes(self.original,self.apply({})),0)


class Color(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.img=photos.decode(SAMPLE,520)[0]
        cls.stats=color.stats(cls.img)
        cls.auto=color.analyze_tone(cls.stats,[])

    def apply(self,p):
        output=color.grade(self.img.copy(),p,self.stats,self.auto)
        color.finish(output,p)
        color.post(output,p,self.stats,self.auto)
        return output

    def test_all_relative_film_responses(self):
        data=json.loads((ROOT/"frontend/recipes.json").read_text("utf8"))
        codes={key:strength for group in data["looks"].values() for key,name,strength in group}
        self.assertEqual(len(codes),92)
        self.assertEqual(set(codes),set(film.library()))
        checksums=set()
        for code,strength in codes.items():
            with self.subTest(style=code):
                self.assertTrue(np.array_equal(self.img,self.apply({"style":code,"strength":0})))
                adjusted=self.apply({"style":code,"strength":strength})
                checksums.add(adjusted.tobytes()[::257])
                self.assertGreater(changes(self.img,adjusted),1000)
        self.assertEqual(len(checksums),len(codes))
        self.assertLessEqual(np.max(np.ptp(self.apply({"style":"ft8","strength":100}),axis=2)),1)

    def test_grade_and_detail(self):
        for key in ("auto","exposure","contrast","shadows","highlights","whites","blacks","warmth","tint",
                    "saturation","vibrance","brightness","dehaze","sunset","glow","sharp","texture",
                    "grain","clarity","denoise","colorDenoise","vignette","postExposure","postContrast",
                    "postWarmth","postTint","postSaturation","postFade","awb"):
            with self.subTest(key=key):
                self.assertGreater(changes(self.img,self.apply({key:True if key=="awb" else 55})),200)
        for style in color.LOOKS:
            with self.subTest(style=style):
                self.assertGreater(changes(self.img,self.apply({"style":style})),1000)
        for p in [
            {"levels":{"rgb":{"black":22,"white":234,"gamma":149}}},
            {"curves":{"lum":[[0,0],[74,110],[255,255]]}},{"paramCurve":{"1":54}},
            {"grade":{"shadow":{"h":31,"s":57,"l":15},"high":{"h":299,"s":40},"blend":35,"balance":46}},
            {"hsl":{"0":[4,12,20],"1":[-31,36,7]}},{"wbSample":[156,172,200]},
            {"reference":color.stats(photos.decode(STUDIO,500)[0]),"match":95},
            {"colorEditor":{"sample":[205,67,51],"h":48,"s":22}},
            {"selective":{"0":{"c":35,"m":-12,"y":9},"7":{"k":25}}},
            {"calibration":{"g":{"s":55,"h":24}}}
        ]:
            with self.subTest(param=list(p)):
                self.assertGreater(changes(self.img,self.apply(p)),1000)

    def test_neutral_and_deterministic(self):
        blank=self.apply({})
        self.assertTrue(np.array_equal(self.img,blank))
        self.assertTrue(np.array_equal(self.apply({"grain":35}),self.apply({"grain":35})))
        straight=self.apply({"levels":{"rgb":{"black":0,"gamma":100,"white":255}},
                            "curves":{"rgb":[[0,0],[255,255]]}})
        self.assertLessEqual(np.max(cv2.absdiff(straight,self.img)),1)
        y=np.linspace(0,1,31,dtype=np.float32)
        y=np.repeat(y[:,None,None],3,axis=2)
        self.assertTrue(np.allclose(chroma.calibrate(y,{"r":{"h":97,"s":-40}}),y,atol=1e-6))

    def test_hue_and_manual_white_balance(self):
        patch=np.array([[[.80,.22,.14],[.25,.4,.75]]],np.float32)
        weights=chroma.range_weights(chroma.hsv(patch),{"sample":[204,56,36]})
        self.assertAlmostEqual(float(weights[0,0]),1,places=4)
        self.assertAlmostEqual(float(weights[0,1]),0,places=4)
        sample=np.full((12,12,3),(192,153,122),np.uint8)
        adjusted=color.grade(sample.copy(),{"wbSample":[192,153,122]},self.stats,self.auto)
        self.assertLessEqual(np.ptp(adjusted[0,0]),1)


class Tools(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc=engine.Document(SAMPLE)
        cls.original=cls.doc.render({},edge=680)[0]
        cls.h,cls.w=cls.original.shape[:2]

    @classmethod
    def tearDownClass(cls):
        del cls.doc

    def apply(self,p):
        return self.doc.render(p,edge=680)[0]

    def test_semantic_masks(self):
        self.assertEqual(self.doc.masks.shape[2],5)
        self.assertEqual(self.doc.region_at([.52,.43]),"skin")
        self.assertEqual(self.doc.region_at([.02,.1]),"background")
        for name in (*regions.REGIONS,"background","sky"):
            weights=regions.semantic(self.doc,name)
            self.assertGreater(weights.max(),.50)
            self.assertTrue(np.all((weights>=0)&(weights<=1)))
            shown=self.doc.render({},edge=680,show=name)[0]
            self.assertGreater(changes(self.original,shown),200)
        total=regions.semantic(self.doc,"subject")+regions.semantic(self.doc,"background")
        self.assertTrue(np.allclose(total,1))

    def test_mask_types(self):
        for name in (*regions.REGIONS,"background","sky","color","luma","linear","radial","brush"):
            layer={"type":name,"exposure":64}
            if name=="brush":
                layer["strokes"]=[dict(mode="paint",points=[[.21,.35],[.6,.82]],radius=.062,amount=85)]
            with self.subTest(mask=name):
                weights=regions.mask(self.doc,layer,self.original)
                negative=regions.mask(self.doc,dict(layer,invert=True),self.original)
                self.assertTrue(np.allclose(weights+negative,1))
                result=self.apply({"masks":[layer]})
                self.assertGreater(changes(self.original,result),200)
                for values in ({"opacity":0},{"active":False}):
                    self.assertTrue(np.array_equal(self.apply({"masks":[dict(layer,**values)]}),self.original))
        stroke=dict(mode="paint",points=[[.24,.25],[.72,.88]],radius=.024,amount=100)
        mask=regions.mask(self.doc,{"type":"brush","strokes":[stroke,dict(stroke,mode="erase")]},self.original)
        self.assertEqual(mask[self.h//4,round(self.w*.24)],0)
        left=regions.mask(self.doc,{"type":"linear","points":[[0,.5],[1,.5]]},self.original)
        self.assertLess(left[10,0],.05)
        self.assertGreater(left[10,-1],.95)

    def test_manual_strokes(self):
        for mode in ("liquify","heal","remove","clone","patch","edge","petHair","petEye","petGlint"):
            stroke=dict(mode=mode,points=[[.43,.59],[.46,.58],[.48,.53]],radius=.023,amount=95,source=[.25,.22])
            with self.subTest(mode=mode):
                result=self.apply({"strokes":[stroke]})
                self.assertGreater(changes(self.original,result),100)
                self.assertTrue(np.array_equal(result[:self.h//3],self.original[:self.h//3]))
                self.assertEqual(changes(self.original,self.apply({"strokes":[dict(stroke,amount=0)]})),0)
        source=np.zeros((100,200,3),np.uint8)
        source[:,:75]=[62,201,48]
        brushes.apply(source,[{"mode":"clone","radius":.12,"points":[[.75,.5]],"source":[.25,.5]}])
        self.assertEqual(source[50,150].tolist(),[62,201,48])
        self.assertEqual(source[5,159].tolist(),[0,0,0])

    def test_semantic_retouch_and_matting(self):
        for k in regions.SCENE:
            with self.subTest(key=k):
                delta=changes(self.original,self.apply({k:79}))
                if k in anatomy.HAND+anatomy.FOOT+("stretchMarks","creaseBottom"):
                    self.assertEqual(delta,0,"No hands, feet, waist or lower garment in this head-and-shoulders portrait")
                else:
                    self.assertGreater(delta,100)
        for p in [
            {"backdrop":"#426bc1","backdropB":"#ffffff","backShadow":36},
            {"backImage":str(STUDIO),"backEdge":-30},{"sky":str(STUDIO)},
            {"sky":"blue","skyPosition":34},{"sky":"sunset"},{"sky":"night"}
        ]:
            with self.subTest(background=tuple(p)):
                self.assertGreater(changes(self.original,self.apply(p)),1000)
        solid=self.apply({"backdrop":"#3491df"})
        self.assertTrue(np.allclose(solid[2,2],[52,145,223],atol=3))
        self.assertEqual(changes(self.original,self.apply({"backdrop":"#000000","backOpacity":0})),0)
        self.assertRaises(ValueError,self.apply,{"backImage":"image-does-not-exist-qa.png"})

    def test_overlays(self):
        options=[dict(type="frame",size=3,color="#fafafa"),dict(type="text",text="校样 2027",size=7,angle=19),
                 dict(type="photo",path=str(MULTI),size=34,y=72,angle=12,opacity=93)]
        for layer in options:
            with self.subTest(kind=layer["type"]):
                result=self.apply({"layers":[layer]})
                self.assertGreater(changes(self.original,result),1000)
                off=self.apply({"layers":[dict(layer,active=False)]})
                self.assertEqual(changes(self.original,off),0)
        image=self.apply({"layers":options})
        self.assertEqual(image[0,0].tolist(),[250]*3)
        self.assertEqual(changes(self.original,self.apply({})),0)

    def test_preview_native_and_export_parity(self):
        p=dict(engine.DEFAULT,contrast=19,smile=25,hairLight=31,eyeWidth=23,identity=12,tilt=15,
               layers=[dict(type="text",size=4,text="测试")],ratio="4:5",cropZoom=108,
               toneZones={"subject":{"lookMix":60,"exposure":15,"tint":4,"clarity":-5},
                          "background":{"warmth":-9,"contrast":8,"hsl":{"4":[2,8,5]}}},
               masks=[dict(type="radial",exposure=43)],rotate=1,flipY=True,angle=-3.4)
        preview=self.doc.render(p,edge=2048)[0]
        full=self.doc.render(p,full=True)[0]
        self.assertTrue(np.array_equal(preview,full))
        with tempfile.TemporaryDirectory() as folder:
            exported=self.doc.export(p,folder,{"format":"png"})
            pixels=photos.decode(exported["path"])[0]
            self.assertTrue(np.array_equal(preview,pixels))
            self.assertEqual((exported["width"],exported["height"]),geometry.output_size(*self.doc.size,p))
        self.assertTrue(np.array_equal(self.doc.image,photos.decode(SAMPLE)[0]))
        self.assertTrue(np.array_equal(self.original,self.apply({})))

class Geometry(unittest.TestCase):
    def test_level(self):
        base=np.zeros((520,763,3),np.uint8)
        self.assertIsNone(geometry.level(base,{}))
        for y in range(50,436,40):
            cv2.line(base,(0,y),(762,y+40),(252,252,252),4)
        angle=geometry.level(base,{})
        self.assertAlmostEqual(angle,-3.0,delta=.3)
        self.assertAlmostEqual(geometry.level(geometry.transform(base,{"angle":angle}),{}),0,delta=.4)

    def test_rotations_and_crops(self):
        source=np.arange(91*144,dtype=np.uint16).reshape(91,144)
        for rotate,flip,mirror,ratio in itertools.product(range(4),(True,False),(True,False),("original","4:5","3:2","16:9")):
            p=dict(rotate=rotate,flipY=flip,mirror=mirror,ratio=ratio,cropZoom=135,cropX=35,cropY=73)
            result=geometry.transform(source,p)
            x,y,w,h=geometry.crop_rect(144,91,p)
            expected=np.rot90(source,-rotate)[::(-1 if flip else 1),::(-1 if mirror else 1)]
            self.assertTrue(np.array_equal(result,expected[y:y+h,x:x+w]))
            self.assertEqual(result.shape,(h,w))
        for key in geometry.GEOMETRY:
            with self.subTest(key=key):
                self.assertGreater(changes(source,geometry.transform(source,{key:72})),30)
        for mode in ("color","soft","stretch","reflect"):
            p={"extendTop":20,"extendRight":17,"extendMode":mode,"extendColor":"#222222"}
            result=geometry.transform(source,p)
            self.assertEqual(result.shape,(109,159))
            self.assertTrue(np.array_equal(result[18:,:144],source))


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.dir=Path(self.tmp.name)
        self.path=self.dir/"本地 原图.png"
        shutil.copyfile(SAMPLE,self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_safe_export(self):
        source=self.path.read_bytes()
        image=photos.decode(self.path,224)[0]
        path=lambda opts:Path(photos.write_result(image,None,self.dir,self.path.stem,opts)["path"])
        targets=[]
        for fmt in ("jpg","png","webp","tif"):
            new=path({"format":fmt,"naming":"original"})
            targets.append(new)
            self.assertEqual(photos.decode(new)[0].shape,image.shape)
            self.assertNotEqual(new,self.path)
        new=path({"format":"png","naming":"original"})
        self.assertNotIn(new,targets)
        self.assertEqual(self.path.read_bytes(),source)
        self.assertEqual(path({"format":"png","naming":"sequence","prefix":"婚礼_","index":4}).name,"婚礼_0004.png")
        self.assertEqual(path({"format":"jpg","naming":"sequence","prefix":r"..\..\D:\文件?|<"}).parent,self.dir)
        self.assertNotEqual(photos.result_stem("CON",{"naming":"original"}),"CON")
        self.assertFalse(list(self.dir.glob("*.part")))

    def test_alpha_orientation_and_metadata(self):
        raw=np.zeros((111,147,4),np.uint8)
        raw[:,:,:3]=[64,100,133]
        raw[30:61,30:61,3]=255
        f=self.dir/"透明.png"
        Image.fromarray(raw).save(f)
        image,alpha,size=photos.decode(f)
        self.assertTrue(np.array_equal(alpha,raw[:,:,3]))
        for mode in ("jpg","png","tif","webp"):
            result=photos.write_result(image,alpha,self.dir,"透明",{"format":mode})
            rgb,a,_=photos.decode(result["path"])
            if mode=="jpg":
                self.assertIsNone(a)
                self.assertTrue(np.all(rgb[0,0,:]>245))
            else:
                self.assertTrue(np.array_equal(a,alpha))
        layer=[{"type":"text","x":50,"y":75,"size":12,"text":"示例"}]
        _,combined=layers.render(image.copy(),alpha,layer)
        self.assertGreater(combined[63:].sum(),0)
        _,a=layers.watermark(image.copy(),alpha,{"watermark":"测试水印"})
        self.assertGreater(a[64:].sum(),0)
        exif=Image.Exif()
        exif[274]=6
        exif[272]="Test camera"
        photo=self.dir/"旋转.jpeg"
        Image.fromarray(image).save(photo,exif=exif)
        self.assertEqual(photos.decode(photo)[2],size[::-1])
        self.assertEqual(culling.metadata(photo).get("camera"),"Test camera")

    def test_catalog_and_offline(self):
        before=self.path.read_bytes()
        store=Catalog(self.dir)
        try:
            row=dict(photos.thumbnail(self.path),id="a",position=0,params={"light":30},edited=True)
            project=store.create("测试项目",rows=[row])
            loaded=store.load(project)
            self.assertEqual(loaded["items"][0]["offline"],"")
            original_thumb=row.pop("thumb")
            store.save(project,[dict(row,rating=4)],[],"a")
            loaded=store.load(project)
            self.assertEqual(loaded["items"][0]["thumb"],original_thumb)
            self.assertEqual(loaded["items"][0]["rating"],4)
            store.change([project],"rename","新名称")
            store.change([project],"trash")
            self.assertRaises(ValueError,store.load,project)
            store.change([project],"restore")
            self.assertEqual(store.load(project)["name"],"新名称")
            self.path.write_bytes(before+b"qa")
            self.assertEqual(store.load(project)["items"][0]["offline"],"changed")
            self.assertRaises(ValueError,worker.document,self.path,row["modified"])
            self.path.rename(self.dir/"重命名.png")
            self.assertEqual(store.load(project)["items"][0]["offline"],"missing")
            store.change([project],"trash")
            store.change([project],"purge")
            self.assertEqual(store.projects(),[])
            self.assertTrue((self.dir/"重命名.png").is_file())
        finally:
            store.close()

    def test_scan_and_watch(self):
        folder=self.dir/"更多"
        folder.mkdir()
        shutil.copyfile(MULTI,folder/"照片.png")
        (self.dir/"notes.txt").write_text("ignored")
        message={"op":"scan","paths":[str(self.dir),str(self.path)]}
        self.assertEqual(len(worker.handle(message)),1)
        self.assertEqual(len(worker.handle(dict(message,recursive=True))),2)
        observed=worker.handle({"op":"watch","folder":str(self.dir)})
        self.assertEqual(list(observed),[str(self.path)])
        self.assertEqual(culling.inspect_photo(self.path)["faces"],1)
        self.assertEqual(culling.inspect_photo(MULTI)["faces"],2)


class Pose(unittest.TestCase):
    def test_portrait_visibility(self):
        doc=engine.Document(MULTI)
        doc.analyze()
        self.assertEqual(doc.parts,{})
        pose=anatomy.inspect(doc,"pose")
        self.assertEqual(pose["counts"]["heads"],2)
        self.assertNotIn("thighLength",pose["keys"])
        p=dict(headSize=53,shoulderSlope=41,neckSlim=40)
        a,b,_=doc.render(p,720)
        self.assertGreater(changes(a,b),100)
        proof=doc.preview(p,600,None,False)
        self.assertTrue(proof["warp"]["offset"])
        self.assertEqual(changes(a,doc.render(p,720)[0]),0)
        self.assertGreater(changes(a,doc.render(dict(p,shapeGuard=100),720)[0]),100)
        self.assertIsNone(doc.preview({},420,None,False)["warp"])

    @unittest.skipUnless(all((ROOT/"build"/(n+".jpg")).exists() for n in
        ("male_full_height_hands","right_hands","pose")),"Optional MediaPipe test images absent")
    def test_hands_feet_and_full_body(self):
        for name,keys in [("right_hands",anatomy.HAND+("handSlim",)),
                          ("male_full_height_hands",anatomy.SHAPE),("pose",anatomy.FOOT)]:
            doc=engine.Document(ROOT/"build"/(name+".jpg"))
            doc.analyze()
            if name=="right_hands":
                self.assertEqual(anatomy.inspect(doc,"hands")["counts"]["hands"],2)
                self.assertFalse(anatomy.inspect(doc,"pose")["counts"]["shoulders"])
            if name=="male_full_height_hands":
                self.assertEqual(anatomy.inspect(doc,"pose")["counts"]["standing"],1)
                self.assertNotIn("footEven",anatomy.inspect(doc,"feet")["keys"])
            if name=="pose":self.assertEqual(anatomy.inspect(doc,"feet")["counts"]["feet"],2)
            base=doc.render({},720)[0]
            for key in keys:
                with self.subTest(name=name,key=key):
                    self.assertGreater(changes(base,doc.render({key:90},720)[0]),10)


if __name__=="__main__":
    unittest.main(verbosity=2)
