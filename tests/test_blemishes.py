"""Facial repair regression tests.

Coordinates belong only to the bundled lake fixture. The first three are
the nose, mid-cheek and fold sites, measured again after the preset warp.
"""
import os
os.environ.setdefault("SNOW_CPU", "1")
os.environ.setdefault("SNOW_THREADS", "2")
import base64
import unittest
from unittest.mock import patch
import cv2
import numpy as np

import anatomy
import blemishes
import complexion
import engine
import pixparams
import portrait
import selections
import vision


SOURCE = [(826,443), (880,443), (869,492), (885,474), (934,477)]
CREAM = [(824,437), (877,437), (866,485), (881,467), (929,470)]
MOLES = [(849,516), (951,536)]


def pulse(image, sites):
    """Signed contrast of a spot against its neighbourhood in 8-bit levels."""
    scale = image.shape[1] / 1536
    # Crop first to keep the 3k fixture from allocating large float buffers.
    x0, y0, x1, y1 = np.rint(np.array([740,350,1010,600])*scale).astype(int)
    gray = cv2.cvtColor(image[y0:y1,x0:x1].astype(np.float32),cv2.COLOR_RGB2GRAY)
    close = cv2.GaussianBlur(gray,(0,0),max(.5,1.25*scale))
    far = cv2.GaussianBlur(gray,(0,0),5*scale)
    points = np.rint((np.float32(sites)+.5)*scale-.5).astype(int)-[x0,y0]
    return (close-far)[points[:,1],points[:,0]]


class RepairTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = engine.Document(vision.ROOT/"samples"/"lake.png")
        cls.doc.analyze()
        cls.face = cls.doc.faces[0]
        cls.source = cls.doc.image
        cls.face.prepare()
        cls.cream = next(row["params"] for row in pixparams.bundled()[0] if row["name"]=="奶油肌")

    @classmethod
    def tearDownClass(cls):
        selections.close()
        anatomy.close()
        vision.close()

    def face_only(self, p, source=None, protect=None):
        out = (self.source if source is None else source).copy()
        self.face.apply(out,p,protect)
        return out

    def test_cream_no_bright_rings_and_matching_full_export(self):
        self.assertEqual(self.cream["repair"],100)
        self.assertEqual(self.cream["smooth"],100)
        for edge in (320,480,640,1024,1280,1536):
            with self.subTest(edge=edge):
                out = self.doc.render(self.cream,edge=edge,before=False)[0]
                values = pulse(out,CREAM)
                self.assertLess(float(values.max()),2.1,values)
                self.assertGreater(float(values.min()),-4.6,values)
                # The editor displays a JPEG. A clean raw buffer alone
                # cannot rule out ringing after encoding a reduced preview.
                url = self.doc.preview(self.cream,edge,None,False)["after"]
                buf = np.frombuffer(base64.b64decode(url.split(",",1)[1]),np.uint8)
                preview = cv2.imdecode(buf,cv2.IMREAD_COLOR)[:,:,::-1]
                visible = pulse(preview,CREAM)
                self.assertLess(float(visible.max()),2.2,visible)
                self.assertGreater(float(visible.min()),-4.7,visible)
        self.assertLess(pulse(out,[(846,508)])[0],-19)
        export = self.doc.render(self.cream,full=True,before=False)[0]
        np.testing.assert_array_equal(export,out)

    def test_sliders_keep_their_own_masks_and_strength(self):
        original = pulse(self.source,SOURCE)
        self.assertTrue((original < -8).all(), original)
        full = self.face_only({"repair":100})
        half = self.face_only({"repair":50})
        acne = self.face_only({"repair":100,"repairSpot":0})
        spots = self.face_only({"repair":100,"repairAcne":0})
        detail = self.face_only({"repair":100,"repairDetail":100})
        for image in (full,detail):
            values = pulse(image,SOURCE)
            self.assertTrue(np.all((values < 2.4) & (values > -4.3)),values)
        np.testing.assert_allclose(pulse(half,SOURCE),.5*(original+pulse(full,SOURCE)),atol=.7)
        # The red inflamed spot on the outer cheek is mainly on the acne channel.
        self.assertGreater(pulse(acne,SOURCE)[-1]-pulse(spots,SOURCE)[-1],12)
        self.assertGreater(pulse(spots,SOURCE)[0]-original[0],2)
        self.assertGreater(np.count_nonzero(detail!=full),1000)
        self.assertTrue((pulse(full,MOLES)<-21).all())
        self.assertTrue((np.abs(pulse(self.face_only({"moles":100}),MOLES))<4).all())
        np.testing.assert_array_equal(full[:,:300],self.source[:,:300])
        np.testing.assert_array_equal(full[900:],self.source[900:])

    def test_stacked_skin_controls_measure_the_repaired_skin(self):
        settings = dict(repair=100, smooth=100, even=100, folds=100, flat=100,
                        fineSkin=100, lowSkin=100, moistSkin=100, beard=100)
        out = self.face_only(settings)
        values = pulse(out,SOURCE)
        self.assertLess(float(np.abs(values).max()),3.3,values)
        self.assertLess(float(pulse(out,MOLES).max()),-11)
        # Stubble removal also respects the independent mole switch.
        self.assertTrue((pulse(self.face_only({"repair":100,"beard":100}),MOLES)<-21).all())

    def test_frequency_base_is_distinct_from_both_children(self):
        base = dict(faceFrequency=100, fineSkin=0, lowSkin=0)
        off = self.face_only(dict(base,faceFrequency=0,fineSkin=90,lowSkin=73))
        np.testing.assert_array_equal(off,self.source)
        full = self.face_only(base)
        half = self.face_only(dict(base,faceFrequency=50))
        strength = lambda img: np.sum(np.abs(img.astype(np.int16)-self.source),dtype=np.int64)
        self.assertGreater(strength(half),1000)
        self.assertLess(strength(half),strength(full))
        self.assertLess(strength(full),strength(self.face_only(dict(base,lowSkin=100))))
        # Evaluate the same cheek at all strengths. Positive and negative
        # high-frequency settings must move fine detail in opposite directions.
        def texture(image):
            roi = image[375:470,800:902].astype(np.float32)
            y = cv2.cvtColor(roi,cv2.COLOR_RGB2GRAY)
            return float(np.std(y-cv2.GaussianBlur(y,(0,0),1.8)))
        high = self.face_only(dict(base,fineSkin=100))
        low = self.face_only(dict(base,fineSkin=-100))
        self.assertGreater(texture(high),1.15*texture(full))
        self.assertLess(texture(low),.86*texture(full))
        np.testing.assert_array_equal(full,self.face_only(base))
        np.testing.assert_array_equal(full[:,:300],self.source[:,:300])

    def test_finish_cache_tracks_the_repair_and_slider_order(self):
        params = dict(faceFrequency=50, fineSkin=10, lowSkin=50, moistSkin=50, smooth=50)
        repaired = dict(params,repair=100)
        expected = self.face_only(repaired)
        self.assertLess(float(pulse(expected,SOURCE).max()),2.1)
        self.assertTrue((pulse(expected,MOLES)<-18).all())
        first = self.face_only(params)
        self.assertFalse(np.array_equal(first,expected))
        for switch in (dict(params,repair=53,repairAcne=0),dict(params,moistSkin=100,smooth=100),
                       dict(params,repair=100,repairSpot=0),dict(params,moles=100)):
            self.face_only(switch)
        np.testing.assert_array_equal(self.face_only(params),first)
        np.testing.assert_array_equal(self.face_only(repaired),expected)
        protected = np.full(self.source.shape[:2],255,np.uint8)
        np.testing.assert_array_equal(self.face_only(repaired,protect=protected),self.source)

    def test_moisture_preserves_tone_and_does_not_trigger_skin_networks(self):
        # An independent face starts with empty caches.
        f = self.face
        size = np.float32([f.box[2]-f.box[0],f.box[3]-f.box[1]])
        points = f.points * (size/np.float32([f.w,f.h])) + f.box[:2]
        seg = np.zeros(self.source.shape[:2],np.float32)
        seg[f.box[1]:f.box[3],f.box[0]:f.box[2]] = cv2.resize(f.cover,tuple(size.astype(int)))
        other = portrait.Face(self.source,points,seg)
        with patch.object(portrait,"neural_layers",side_effect=AssertionError("unneeded inference")):
            result = self.source.copy()
            other.apply(result,dict(moistSkin=100))
            self.assertFalse(other.ready)
            diff = result.astype(np.float32)-self.source
            roi = diff[374:468,790:906]
            self.assertLess(float(roi.mean()),-.1)
            self.assertGreater(float(roi.mean()),-5)
            other.apply(self.source.copy(),dict(faceFrequency=45))
            self.assertFalse(other.ready)
            np.testing.assert_array_equal(result[:,:300],self.source[:,:300])

    def test_low_confidence_skin_and_protected_marks_are_not_filled(self):
        class Patch:
            width = 128
            mask = np.ones((100,128),np.float32)
        flat = np.full(Patch.mask.shape,112,np.float32)
        zero = np.zeros_like(flat)
        empty = np.zeros((*flat.shape,3),np.float32)
        acne, spots = blemishes.separate_repairs(Patch, flat, zero, empty, zero, zero, zero, 1)
        self.assertFalse(np.any(acne) or np.any(spots))
        mark = zero.copy()
        mark[39:48,43:54] = 1
        dark = flat - 35 * mark
        acne, spots = blemishes.separate_repairs(Patch,dark,10*mark,empty,zero,zero,mark,1)
        self.assertFalse(np.any(acne[mark>0]) or np.any(spots[mark>0]))
        src = np.repeat(dark[...,None],3,axis=2).astype(np.uint8)
        for key,layer in complexion.finish_layers(src,Patch.mask,mark,128,complexion.FACE_FINISH):
            with self.subTest(layer=key):
                self.assertTrue(np.isfinite(layer).all())
                self.assertFalse(np.any(layer[mark>0]))

    def test_studio_finish_respects_background_and_export(self):
        doc = engine.Document(vision.ROOT/"samples"/"studio.png")
        doc.analyze()
        self.assertTrue(doc.faces)
        settings = dict(repair=100,smooth=50,moistSkin=50,faceFrequency=50)
        preview = doc.render(settings,edge=max(doc.image.shape),before=False)[0]
        export = doc.render(settings,full=True,before=False)[0]
        np.testing.assert_array_equal(preview,export)
        allowed = np.zeros(doc.image.shape[:2],bool)
        for face in doc.faces:
            left,top,right,bottom = face.box
            allowed[top:bottom,left:right] = True
        changed = np.any(preview!=doc.image,axis=2)
        self.assertGreater(int(changed.sum()),100)
        self.assertFalse(np.any(changed & ~allowed))
        np.testing.assert_array_equal(doc.render({},edge=max(doc.image.shape),before=False)[0],doc.image)

    def test_disabling_or_switching_children_does_not_reuse_stale_layers(self):
        base = dict(smooth=80, even=45, dodge=70, folds=25, foldsRight=65,
                    moistSkin=38, skinTexture=34, beard=15, sweat=10, liftMid=16)
        mixed = dict(base, repair=89, repairAcne=70, repairSpot=15, repairDetail=31,
                     beardGuard=87, makeupGuard=59)
        with patch.object(portrait,"neural_layers",side_effect=AssertionError("unexpected inference")):
            neutral = self.face_only(base)
            first = self.face_only(mixed)
            self.assertGreater(np.count_nonzero(neutral!=first),2000)
            self.face_only(dict(mixed,repairSpot=90,moles=100))
            self.face_only(dict(mixed,beardGuard=0,makeupGuard=0))
            np.testing.assert_array_equal(self.face_only(dict(base,repair=100,repairSpot=0,repairAcne=0)),neutral)
            np.testing.assert_array_equal(self.face_only(mixed),first)
            np.testing.assert_array_equal(self.face_only(dict(mixed,repair=0,beardGuard=0,makeupGuard=0)),neutral)
            np.testing.assert_array_equal(self.face_only(dict(repair=100,repairSpot=0,repairAcne=0)),self.source)

    def test_protect_and_prior_scene_colours_survive_detail_correction(self):
        for edge in (640,1536):
            with self.subTest(edge=edge):
                original = vision.fit(self.source,edge)
                p = {"repair":100}
                mask = np.zeros(original.shape[:2],np.uint8)
                s = edge/1536
                mask[round(390*s):round(510*s),round(795*s):round(857*s)] = 255
                a = self.face_only(p,original,mask)
                np.testing.assert_array_equal(a[round(420*s):round(461*s),round(810*s):round(840*s)],
                                              original[round(420*s):round(461*s),round(810*s):round(840*s)])
                self.assertGreater(pulse(a,SOURCE)[1]-pulse(original,SOURCE)[1],6)
                all_protected = np.full_like(mask,255)
                np.testing.assert_array_equal(self.face_only(self.cream,original,all_protected),original)
                # Constant upstream colour edits cannot be mistaken for spot residue.
                tinted = cv2.add(original,(6,11,8,0))
                b = self.face_only(p,tinted,mask)
                region = np.s_[round(425*s):round(485*s),round(865*s):round(938*s)]
                diff = b[region].astype(np.int16)-a[region]
                self.assertLessEqual(int(abs(diff-[6,11,8]).max()),1)

    def test_people_are_independent_even_with_overlapping_face_boxes(self):
        doc = engine.Document(vision.ROOT/"samples"/"courtyard.png")
        doc.analyze()
        self.assertEqual(len(doc.faces),2)
        p = dict(repair=100,repairAcne=100,repairSpot=100,even=45,smooth=100,folds=40,
                 moistSkin=50,faceFrequency=70,fineSkin=15,lowSkin=55)
        def render(settings):
            return doc.render(settings,edge=2048,before=False)[0]
        groups = {"0":"女","1":"男"}
        changes = []
        for i,face in enumerate(doc.faces):
            label = groups[str(i)]
            individual = render({"faces":{str(i):p}})
            by_group = render({"faceGroups":groups,"profiles":{label:p}})
            np.testing.assert_array_equal(individual,by_group)
            diff = individual.astype(np.int16)-doc.image
            self.assertGreater(np.count_nonzero(diff),100)
            changes.append(diff)
            left,top,right,bottom = face.box
            self.assertEqual(np.count_nonzero(diff),np.count_nonzero(diff[top:bottom,left:right]))
        self.assertFalse(np.any(np.any(changes[0],axis=2)&np.any(changes[1],axis=2)))
        np.testing.assert_array_equal(changes[0]+changes[1],render(p).astype(np.int16)-doc.image)
        np.testing.assert_array_equal(render({}),doc.image)

    def test_large_photo_strips_with_and_without_reshape(self):
        big = cv2.resize(self.source,None,fx=2,fy=2,interpolation=cv2.INTER_CUBIC)
        for params,sites in (({"repair":100},SOURCE),(self.cream,CREAM)):
            with self.subTest(reshape=sites==CREAM):
                out = self.face_only(params,big)
                contrast = pulse(out,sites)
                self.assertTrue(((contrast<2.5)&(contrast>-4.6)).all(),contrast)
                np.testing.assert_array_equal(out[:,:600],big[:,:600])


if __name__=="__main__":
    unittest.main()
