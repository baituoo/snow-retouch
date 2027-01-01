"""Check linked eye/skin/leg settings at pixel and displacement level."""
import os
os.environ.setdefault("SNOW_CPU","1")
os.environ.setdefault("SNOW_THREADS","2")
import unittest
from unittest.mock import patch
from copy import copy
import numpy as np
import cv2
import anatomy
import engine
import portrait
import vision
from face_tools import EYES,spectacle_reflection
from pixparams import bundled

class PortraitSettings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc=engine.Document(vision.ROOT/"samples"/"lake.png")
        cls.base=cls.doc.render({},edge=1024,before=False)[0]
        cls.recipes={r["name"]:r["params"] for r in bundled()[0]}

    @classmethod
    def tearDownClass(cls):
        anatomy.close()
        vision.close()

    def render(self,p):
        return self.doc.render(p,1024,before=False)[0]

    def test_feature_only_adjustments_defer_skin_inference(self):
        d=engine.Document(vision.ROOT/"samples"/"lake.png")
        p={"eyes":80,"eyeWhite":62,"eyesRight":45,"light":46,"teeth":100,
           "dodge":35,"depth":90,"shine":68,"lips":68}
        with patch.object(portrait,"neural_layers",side_effect=AssertionError("unnecessary skin pass")):
            first=d.render(p,edge=1024,before=False)[0]
            self.assertTrue(np.any(first!=self.base))
        face=d.faces[0]
        self.assertTrue(face.features_ready)
        self.assertFalse(face.ready)
        with patch.object(portrait,"neural_layers",wraps=portrait.neural_layers) as model:
            d.render({"repair":100},edge=1024,before=False)
            d.render({"smooth":50},edge=1024,before=False)
            d.render({"even":85},edge=1024,before=False)
            self.assertEqual(model.call_count,1)
        self.assertTrue(face.ready)
        np.testing.assert_array_equal(d.render(p,edge=1024,before=False)[0],first)

    def test_eye_makeup_sides_independent_of_bright_eyes(self):
        from pixparams import linked,PERSON_FLAGS
        self.assertEqual(linked({90150:-12,90151:20,8057:-10,8061:40,8062:15,90119:24},PERSON_FLAGS),
            {"browColor":-12,"browColorRight":20,"eyeMakeSat":-10,"eyeMakeSatRight":40,
             "eyeMakeValue":0,"eyeMakeValueRight":15,"eyeliner":0,"eyelinerRight":24})
        for key in ("browColor","eyeliner","eyeMakeSat","eyeMakeValue","eyeMakeDepth"):
            with self.subTest(key=key):
                left=self.render({key:85,key+"Right":0})!=self.base
                right=self.render({key:0,key+"Right":85})!=self.base
                self.assertGreater(left.sum(),200)
                self.assertGreater(right.sum(),200)
                self.assertLess((left&right).sum(),.05*left.sum())
                self.assertNotIn(key+"Right",portrait.merge_face({key+"Right":40},{key:0}))
                np.testing.assert_array_equal(self.render({key:85}),self.render({key:85,key+"Right":85}))

    def test_lips_can_be_adjusted_at_neutral_strength(self):
        renders={k:self.render({"lips":0,k:100}) for k in ("lipSat","lipValue","lipDepth")}
        for image in renders.values():
            self.assertGreater(np.count_nonzero(image!=self.base),500)
            self.assertLess(np.count_nonzero(image!=self.base),self.base.size*.02)
        # Luma has a modest effect and maintains lip texture. Protect against
        # the old 0.41*(255-y) layer, which flattened the mouth.
        d=renders["lipValue"].astype(np.int16)-self.base
        self.assertGreater(d.max(),6)
        self.assertLessEqual(d.max(),16)
        np.testing.assert_array_equal(self.render({"lipSat":30,"lipValue":15}),
            self.render({"lips":0,"lipSat":30,"lipValue":15,"lipDepth":0}))
        pos=self.render({"lips":100}).astype(np.int16)-self.base
        neg=self.render({"lips":-100}).astype(np.int16)-self.base
        self.assertLess(pos[:,:,1].sum(),-200)
        self.assertGreater(neg[:,:,1].sum(),200)
        self.assertGreater(neg[:,:,0].sum(),0)

    def test_asymmetric_controls(self):
        for name in ["旅拍-湖蓝微光","旅拍-华灯古韵","旅拍-草原旷野","旅拍-苗寨银辉","旅拍-西域沙漠"]:
            p=self.recipes[name]
            self.assertEqual([p[k] for k in ("eyes","eyeWhite","eyeWhiteRight","eyePupil","eyePupilRight")],[40,80,100,45,80])
        left=self.render({"eyes":95,"eyesRight":0})!=self.base
        right=self.render({"eyes":0,"eyesRight":95})!=self.base
        self.assertFalse((left&right).any())
        self.assertGreater(left.sum(),500)
        self.assertGreater(right.sum(),500)
        np.testing.assert_array_equal(self.render({"eyes":95})!=self.base,left|right)
        a={"eyes":40,"eyeWhite":80,"eyeWhiteRight":100,"eyePupil":45,"eyePupilRight":80}
        current=self.render(a)
        left_only=current!=self.render(dict(a,eyeWhite=0))
        right_only=current!=self.render(dict(a,eyePupilRight=0))
        self.assertGreater(left_only.sum(),100)
        self.assertGreater(right_only.sum(),100)
        self.assertFalse((left_only&right_only).any())
        self.assertNotIn("eyeWhiteRight",portrait.merge_face(a,{"eyeWhite":80}))
        no_eyes=dict(a,eyes=0,eyesRight=0)
        np.testing.assert_array_equal(self.render(no_eyes),self.base)
        for key in ("lidTape","plumpEyes"):
            left=self.render({key:95,key+"Right":0})!=self.base
            right=self.render({key:0,key+"Right":95})!=self.base
            self.assertGreater(left.sum(),500)
            self.assertGreater(right.sum(),500)
            self.assertLess((left&right).sum(),.1*left.sum())

    def test_total_is_not_applied_twice(self):
        v={k:t for k,t in self.recipes["旅拍-华灯古韵"].items() if k.startswith("plump")}
        self.assertEqual(v["plumpTotal"],25)
        self.assertEqual(v["plumpInner"],100)
        image=self.render(v)
        self.assertGreater(np.count_nonzero(self.base!=image),1000)
        v.pop("plumpTotal")
        np.testing.assert_array_equal(image,self.render(v))
        v.pop("plumpInner")
        np.testing.assert_array_equal(self.render(v),self.render({"plumpTotal":25}))
        self.assertGreater(np.count_nonzero(self.render({"plumpEyes":100,"plumpInner":100})!=self.render({"plumpEyes":100})),50)
        np.testing.assert_array_equal(self.render({"plumpInner":100}),self.base)

    def test_reflections_are_local(self):
        row=self.recipes["全家福-自然"]
        self.assertFalse(row.get("glasses"))
        self.assertEqual(row["profiles"]["男"]["glasses"],100)
        np.testing.assert_array_equal(self.base,self.render({"glasses":100}))
        face=copy(self.doc.faces[0])
        face.frame=face.frame.copy()
        # Known broad near-white highlight just above one eye; no external photos.
        center=face.points[EYES[0]].mean(axis=0)-np.float32([0,.052*face.width])
        cx,cy=np.rint(center).astype(int)
        r=round(.024*face.width)
        cv2.ellipse(face.frame,(cx,cy),(r*2,r),12,0,360,(246,249,252),-1)
        delta=spectacle_reflection(face)
        self.assertLess(delta[cy,cx].mean(),-12)
        delta[cy-r*3:cy+r*3,cx-r*4:cx+r*4]=0
        self.assertLess(np.abs(delta).max(),.5)

    @unittest.skipUnless((vision.ROOT/"build"/"male_full_height_hands.jpg").exists(),"Optional full length fixture")
    def test_leg_master_and_children(self):
        for name in ("孕妇-身型美化","孕妇-自然通用"):
            v=self.recipes[name]
            self.assertEqual([v[k] for k in ("legLength","legUpper","legLower")],[17,80,80])
        doc=engine.Document(vision.ROOT/"build"/"male_full_height_hands.jpg")
        doc.analyze()
        self.assertIn("legLength",anatomy.inspect(doc,"pose")["keys"])
        self.assertIsNone(anatomy.field(doc,{"legUpper":70,"legLower":100}))
        a=anatomy.field(doc,{"legLength":50})
        b=anatomy.field(doc,{"thighLength":40,"calfLength":50})
        np.testing.assert_allclose(a,b,atol=1e-5)
        for key in ("legUpper","legLower"):
            self.assertGreater(np.abs(a-anatomy.field(doc,{"legLength":50,key:0})).max(),.001)

if __name__=="__main__":unittest.main(verbosity=2)
