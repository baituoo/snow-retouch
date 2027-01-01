"""Mask algebra, model-backed selections and histogram rendering with bundled samples."""
import os
os.environ.setdefault("SNOW_CPU","1")
os.environ.setdefault("SNOW_THREADS","2")
import tempfile
import unittest
from unittest.mock import patch
import cv2
import numpy as np
import vision
import anatomy
import engine
import color
import selections
import regions
import photos

def sample(name="lake"):
    doc=engine.Document(vision.ROOT/"samples"/(name+".png"))
    doc.analyze()
    return doc

def stack(*parts,**kwargs):
    return {"type":"stack","opacity":100,"feather":0,"components":list(parts),**kwargs}

def area(kind,who=-1):
    return {"type":kind,"person":who,"feather":0}

def radial(u=.5,v=.5,r=.22):
    return {"type":"radial","points":[[u,v],[u+r,v+r]],"feather":0}

class HistogramTest(unittest.TestCase):
    def test_uniform_ramp_has_no_false_teeth(self):
        image=np.tile(np.arange(256,dtype=np.uint8)[None,:,None],(256,1,3))
        bins=np.array(engine.rgb_histogram(image))
        self.assertEqual(bins.shape,(3,256))
        self.assertTrue((bins==256).all())
        self.assertEqual(set(cv2.calcHist([image],[0],None,[96],[0,256]).ravel()),{512,768})

    def test_clipped_rgb_is_counted_in_order(self):
        image=np.zeros((23,511,3),np.uint8)
        image[:]=[0,127,255]
        bins=np.asarray(engine.rgb_histogram(image[:,::2]))
        np.testing.assert_array_equal(bins.argmax(axis=1),[0,127,255])
        np.testing.assert_array_equal(bins.sum(axis=1),np.full(3,23*256))

class LocalTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc=sample()
        cls.frame=vision.fit(cls.doc.image,576)

    @classmethod
    def tearDownClass(cls):
        selections.close()
        anatomy.close()
        vision.close()

    def field(self,part):
        value=regions.mask(self.doc,part,self.frame)
        self.assertEqual(value.shape,self.frame.shape[:2])
        self.assertTrue(np.isfinite(value).all() and value.min()>=0 and value.max()<=1)
        return value

    def test_overlay_keeps_photo_histogram(self):
        p={"masks":[stack(area("subject"),contrast=42)]}
        preview=self.doc.preview(p,576,None,False)
        rendered=self.doc.render(p,576,before=False)[0]
        self.assertEqual(preview["hist"],engine.rgb_histogram(rendered))
        for name in ("local:0","area:water:-1","colors:local:0","subject"):
            self.assertEqual(self.doc.preview(p,576,name,False)["hist"],preview["hist"])
        update={"masks":[stack(area("subject"),contrast=42,exposure=-65)]}
        changed=self.doc.preview(update,576,"local:0",False)
        self.assertNotEqual(changed["hist"],preview["hist"])
        clean=self.doc.render(update,576,before=False)[0]
        self.assertEqual(changed["hist"],engine.rgb_histogram(clean))
        self.assertNotIn("hist",self.doc.preview(update,576,"clothes",False))

    def test_add_subtract_readd_invert_and_inactive(self):
        parts=(radial(r=.38),dict(radial(r=.2),subtract=True),radial(r=.048))
        ring=self.field(stack(*parts))
        h,w=ring.shape
        for offset,val in [(0,1),(.11,0),(.27,1),(.45,0)]:
            self.assertAlmostEqual(float(ring[h//2,int(w*(.5+offset))]),val,5)
        np.testing.assert_allclose(self.field(stack(*parts,invert=True,opacity=31)),(1-ring)*.31)
        disabled=stack(parts[0],dict(parts[1],active=False))
        np.testing.assert_array_equal(self.field(disabled),self.field(parts[0]))
        soft=self.field(stack(*parts,feather=30))
        self.assertGreater(np.count_nonzero((soft>.05)&(soft<.95)),np.count_nonzero((ring>.05)&(ring<.95)))

    def test_unfinished_tools_never_invert_the_whole_photo(self):
        for part in [{"type":"brush","strokes":[]},{"type":"color","sample":[]},
                     {"type":"linear","points":[[.4,.5]]},{"type":"smart","points":[]},
                     {"type":"free","points":[[.1,.3]]},dict(radial(),active=False),dict(radial(),subtract=True)]:
            with self.subTest(part=part):
                self.assertEqual(float(self.field(stack(part,invert=True)).max()),0)
                if part.get("subtract"): continue
                np.testing.assert_array_equal(self.field(stack(radial(),dict(part,invert=True))),self.field(radial()))

    def test_brush_flow_density_erase_and_cache(self):
        stroke={"points":[[.45,.48],[.55,.52]],"radius":.09,"mode":"paint","amount":50,"density":60,"feather":0}
        def brush(*strokes):return self.field(stack({"type":"brush","strokes":strokes}))
        a=brush(stroke)
        b=brush(stroke,stroke)
        c=brush(stroke,dict(stroke,mode="erase",density=100,amount=100))
        self.assertAlmostEqual(float(a.max()),.30,4)
        self.assertAlmostEqual(float(b.max()),.45,4)
        self.assertAlmostEqual(float(c[c.shape[0]//2,c.shape[1]//2]),0,4)
        original=self.field(area("subject"))
        self.field(dict(area("subject"),strokes=[dict(stroke,mode="erase")]))
        np.testing.assert_array_equal(original,self.field(area("subject")))

    def test_independent_people_and_physical_features(self):
        other=sample("courtyard")
        self.assertGreaterEqual(len(other.faces),2)
        people=[selections.selection(other,"subject",i) for i in range(len(other.faces))]
        self.assertTrue(all(p.mean()>.012 for p in people))
        self.assertLess(np.minimum(people[0],people[1]).mean(),.012)
        np.testing.assert_allclose(sum(people),selections.selection(other,"subject"),atol=.009)
        self.assertFalse(selections.selection(other,"subject",len(other.faces)).any())
        for key in ("face","hair","eyes","iris","eyeWhite","mouth","lips","brows"):
            self.assertGreater(self.field(area(key,0)).sum(),5,key)
        self.assertLess(self.field(area("teeth")).mean(),.0001)
        self.assertLess(self.field(area("pet")).mean(),.001)

    def test_scene_and_clothing_mattes(self):
        subject=self.field(area("subject"))
        background=self.field(area("background"))
        np.testing.assert_allclose(subject+background,1,atol=.004)
        for kind in ("sky","water","mountain"):
            terrain=self.field(area(kind))
            self.assertGreater(terrain.mean(),.01,kind)
            self.assertLess((terrain*subject).mean(),.006)
        top=self.field(area("top"))
        self.assertGreater(top.mean(),.025)
        self.assertLess((top*background).mean(),.02)
        for code,kind in ((101,"sky"),(102,"water"),(104,"mountain")):
            img=self.field({"type":"preset","parts":[code]})
            np.testing.assert_allclose(img,self.field(area(kind)),atol=.005)
        self.assertLess(len([k for k in self.doc.preset_masks if isinstance(k,tuple) and k[0]=="local-mask"]),17)

    def test_manual_and_interactive(self):
        for name in ("quick","smart"):
            src={"type":name,"points":[[.48,.46]],"feather":0}
            a=self.field(src)
            self.assertGreater(a.mean(),.0005)
            self.assertLess(a.mean(),.9)
            with patch.object(selections,"point_mask",side_effect=AssertionError("recomputed cached point")):
                np.testing.assert_array_equal(a,self.field(src))
        for src in ({"type":"color","sample":[]},{"type":"free","points":[[.5,.5]]},
                    {"type":"radial","points":[]},{"type":"linear","points":[]},{"type":"quick","points":[]}):
            self.assertFalse(self.field(src).any())
        polygon=self.field({"type":"free","points":[[.1,.2],[.5,.2],[.5,.6],[.1,.6]],"feather":0})
        self.assertAlmostEqual(float(polygon.mean()),.16,delta=.01)
        for source in ({"type":"color","sample":[165,108,88]}, {"type":"luma","lo":45,"hi":80},
                       {"type":"linear","points":[[.3,.5],[.7,.5]]}):
            m=self.field(source)
            self.assertGreater(float(m.max()-m.min()),.5)

    def test_only_selected_pixels_change(self):
        selection=stack(radial(.46,.53,.26))
        for fields in ({"hsl":{"0":[35,8,-28],"1":[12,25,18]}},
                       {"curves":{"rgb":[[0,0],[100,156],[255,255]]}},
                       {"colorEditor":{"sample":[163,110,87],"h":40,"soft":87,"light":100}},
                       {"grade":{"all":{"s":50,"h":215}}}):
            a=self.frame.copy()
            regions.locals_apply(a,self.doc,[{**selection,**fields}])
            changes=np.any(self.frame!=a,axis=2)
            self.assertGreater(changes.sum(),40,fields)
            self.assertFalse(changes[:40].any() or changes[:,:75].any())
            b=self.frame.copy()
            regions.locals_apply(b,self.doc,[{**selection,**fields,"active":False}])
            np.testing.assert_array_equal(b,self.frame)

    def test_zone_reference_and_mattes(self):
        selection=stack(radial(.48,.52,.19))
        stats=color.stats(photos.decode(vision.ROOT/"samples"/"studio.png",500)[0])
        p={"reference":stats,"match":97,"selection":selection}
        for values in ({"toneZones":{"subject":p}},{"toneZones":{"background":p}},
                       {"toneLayers":[{"parts":[102],"params":p}]}):
            result=self.frame.copy()
            regions.grade_zones(result,self.doc,values)
            outside=np.any(self.frame[:80]!=result[:80])
            self.assertFalse(outside)
            self.assertGreater(np.sum(result!=self.frame),100)
        colors={"colorEditor":{"sample":[163,110,87],"soft":90,"light":90}}
        for kind,params in (("local:0",{"masks":[{**selection,**colors}]}),
                            ("layer:0",{"toneLayers":[{"parts":[102],"params":{**colors,"selection":selection}}]}),
                            ("subject",{"toneZones":{"subject":{**colors,"selection":selection}}})):
            overlay=self.doc.render(params,576,show="colors:"+kind,before=False)[0]
            self.assertTrue(np.array_equal(overlay[:40,:,0],overlay[:40,:,1]))
            self.assertFalse(np.array_equal(overlay[:,:,0],overlay[:,:,1]))

    @staticmethod
    def center(field):
        m=cv2.moments(field)
        return np.float64([m["m10"],m["m01"]])/m["m00"]

    @staticmethod
    def overlap(a,b):
        return float(np.minimum(a,b).sum()/np.maximum(a,b).sum())

    def trace(self,doc,settings,raw):
        # Feed a white marker through the actual image resampler as an
        # independent reference for the projected selection.
        size=doc.image.shape[1::-1]
        base=regions.resized(raw,size)
        marker=cv2.cvtColor(np.rint(base*255).astype(np.uint8),cv2.COLOR_GRAY2RGB)
        protect=engine.brushes.protection(marker.shape,settings.get("strokes",[]))
        for i,face in enumerate(doc.faces):
            group=(settings.get("faceGroups") or {}).get(str(i))
            face.apply(marker,engine.merge_face(settings,settings.get("profiles",{}).get(group,{}),
                                              settings.get("faces",{}).get(str(i),{})),protect)
        _,faces=doc.portrait(doc.image,settings,True)
        expected=marker[:,:,0].astype(np.float32)/255
        projected=regions.resized(faces(raw),size)
        return faces,base,expected,projected

    def test_color_range_preview_uses_the_actual_adjustment_stage(self):
        settings={"exposure":155,"warmth":35,"hsl":{"0":[18,24,22]}}
        editor={"sample":[185,81,46],"soft":13,"light":14,"h":55}
        area_mask=stack(radial(.505,.38,.22))
        def setup(target,values):
            if target=="colors":return values
            if target=="colors:local:0":return {"masks":[{**area_mask,**values}]}
            if target=="colors:layer:0":
                return {"toneLayers":[{"parts":[1],"params":{**values,"selection":area_mask}}]}
            if target=="colors:background":
                return {"toneZones":{"background":{**values,"selection":area_mask}}}
            return {"toneZones":{"subject":values}}
        doc=self.doc
        for target in ("colors","colors:local:0","colors:layer:0","colors:subject","colors:background"):
            p=setup(target,{**settings,"colorEditor":editor})
            before=doc.render(setup(target,settings),620,before=False)[0]
            after=doc.render(p,620,before=False)[0]
            marked=doc.render(p,620,show=target,before=False)[0]
            # Choosing the same hue in the raw photograph highlights nearly
            # disjoint pixels after this strong exposure and warmth correction.
            changes=cv2.absdiff(before,after).max(2)>5
            selected=np.ptp(marked,axis=2)>8
            self.assertGreater(changes.sum(),1200,target)
            self.assertGreater(np.mean(selected[changes]),.92,target)
            self.assertLess(np.mean(~changes[selected]),.035,target)
            np.testing.assert_array_equal(doc.render(p,620,before=False)[0],after)
            self.assertEqual(doc.preview(p,620,target,False)["hist"],engine.rgb_histogram(after))

    def test_same_settings_on_different_layers_keep_independent_previews(self):
        edit={"sample":[130,80,70],"soft":50,"light":100,"h":-19}
        first=stack(radial(.42,.47,.13),colorEditor=edit)
        second=stack(radial(.62,.5,.12),colorEditor=edit)
        p={"masks":[first,second],"warmth":18,"saturation":21,"smallFace":50}
        a=self.doc.render(p,640,show="colors:local:0",before=False)[0]
        b=self.doc.render(p,640,show="colors:local:1",before=False)[0]
        self.assertFalse(np.ptp(a[:,400:],axis=2).any())
        self.assertFalse(np.ptp(b[:,:300],axis=2).any())
        self.assertGreater(np.sum(np.ptp(a,axis=2)>8),100)
        self.assertGreater(np.sum(np.ptp(b,axis=2)>8),100)
        np.testing.assert_array_equal(a,self.doc.render(p,640,show="colors:local:0",before=False)[0])
        self.assertNotEqual(self.doc.preview(p,640,"colors:area:skin:0",False)["faceRevision"],"")

    def test_lips_move_with_the_preset_and_overlay(self):
        doc=self.doc
        shape={"smallFace":100}
        raw=regions.preset_mask(doc,[6])
        faces,base,marker,moved=self.trace(doc,shape,raw)
        self.assertLess(self.overlap(base,marker),.3)
        self.assertGreater(self.overlap(moved,marker),.975)
        self.assertLess(self.center(moved)[1]-self.center(base)[1],-25)
        size=doc.image.shape[1::-1]
        picked=faces.source_points([(self.center(moved)/size).tolist()])[0]
        np.testing.assert_allclose(np.multiply(picked,size),self.center(base),atol=1.5)
        p={**shape,"toneLayers":[{"parts":[6],"params":{"exposure":88,"saturation":60}}]}
        original=doc.render(shape,2048,before=False)[0]
        graded=doc.render(p,2048,before=False)[0]
        red=doc.render(p,2048,show="layer:0",before=False)[0]
        for first,second in ((original,graded),(graded,red)):
            diff=cv2.absdiff(first,second).max(2)
            self.assertGreater(diff[moved>.5].mean(),20)
            self.assertLess(diff[(base>.5)&(moved<.01)].mean(),.2)
            self.assertFalse(diff[moved<.001].any())
        np.testing.assert_array_equal(doc.render(p,2048,before=False)[0],graded)
        np.testing.assert_array_equal(doc.render(p,full=True,before=False)[0],graded)
        np.testing.assert_array_equal(raw,regions.preset_mask(doc,[6]))

    def test_asymmetric_face_group_and_protection(self):
        doc=self.doc
        cfg={"profiles":{"f":{"slim":0,"slimRight":100}},"faceGroups":{"0":"f"}}
        _,raw,ref,proj=self.trace(doc,cfg,selections.selection(doc,"face",0))
        self.assertLess(self.overlap(raw,ref),.99)
        self.assertGreater(self.overlap(proj,ref),.995)
        shield={"mode":"protect","points":[[.49,.51]],"radius":.18,"amount":100}
        _,raw,ref,proj=self.trace(doc,{"smallFace":100,"strokes":[shield]},selections.selection(doc,"lips",0))
        self.assertGreater(self.overlap(proj,ref),.995)
        np.testing.assert_allclose(self.center(proj),self.center(raw),atol=.2)

    def test_second_person_is_independent(self):
        other=sample("courtyard")
        cfg={"faces":{"0":{"smallFace":100}}}
        for i in range(2):
            _,base,marker,moved=self.trace(other,cfg,selections.selection(other,"lips",i))
            self.assertGreater(self.overlap(moved,marker),.93)
            if i==0:self.assertLess(self.overlap(base,marker),.35)
            else:np.testing.assert_allclose(moved,base,atol=1e-5)

    def test_automatic_and_manual_masks_in_retouched_space(self):
        d=self.doc
        cfg={"smallFace":100}
        _,faces=d.portrait(d.image,cfg,True)
        auto=area("lips",0)
        moved=regions.mask(d,auto,d.image,faces)
        coords=(self.center(moved)/d.image.shape[1::-1]).tolist()
        brush={"type":"brush","strokes":[{"mode":"paint","points":[coords],"radius":.013,"amount":100}],"subtract":True}
        hole=regions.mask(d,brush,d.image)
        self.assertGreater(np.sum(hole*moved),100)
        area_mask=regions.mask(d,stack(auto,brush),d.image,faces)
        np.testing.assert_allclose(area_mask,moved*(1-hole),atol=1e-6)
        for part in (radial(*coords),brush,{"type":"free","points":[coords,[.45,.51],[.48,.55]]}):
            np.testing.assert_array_equal(regions.mask(d,part,self.frame,faces),self.field(part))
        for kind in ("smart","quick"):
            with patch.object(selections,"interactive",return_value=moved) as query:
                regions.mask(d,{"type":kind,"points":[coords]},self.frame,faces)
                np.testing.assert_allclose(query.call_args.args[1]["points"],faces.source_points([coords]))
        p={**cfg,"rotate":1,"mirror":True,"ratio":"4:5","extendTop":6,"extendMode":"color",
           "masks":[stack(auto,exposure=70)],"warmth":24}
        clean=d.render(p,2048,before=False)[0]
        target=engine.transform(moved,p)
        for shown in ("local:0","area:lips:0"):
            marked=d.render(p,2048,show=shown,before=False)[0]
            delta=cv2.absdiff(clean,marked).max(2)
            self.assertGreater(delta[target>.5].mean(),15)
            self.assertFalse(delta[target<.0001].any())
        np.testing.assert_array_equal(d.render(p,full=True,before=False)[0],clean)

    def test_range_and_tiles_read_the_displayed_pose(self):
        d=self.doc
        p={"smallFace":100,"warmth":-40,"masks":[stack(area("lips",0),contrast=80)]}
        proof=d.preview(p,860,"local:0",False)
        key=proof["faceRevision"]
        self.assertTrue(key)
        faces=d.selection_faces(key)
        self.assertTrue(faces)
        raw=selections.selection(d,"lips",0)
        coords=self.center(faces(raw))/raw.shape[1::-1]
        expected=faces.source_points([coords.tolist()])[0]
        value=d.original_color(coords,faces)
        self.assertEqual(value,d.original_color(expected))
        self.assertGreater(np.linalg.norm(np.subtract(value,d.original_color(coords))),10)
        self.assertEqual(d.region_at(coords,faces),d.region_at(expected))
        rows={"layer:0":[6]}
        stacks={"local:0":p["masks"][0]}
        original=d.mask_tiles(rows,stacks)
        tiles=d.mask_tiles(rows,stacks,faces)
        self.assertTrue(all(tiles[n]!=original[n] for n in tiles))
        self.assertEqual(d.preview({**p,"warmth":-5},860,None,False)["faceRevision"],key)
        self.assertEqual(d.preview({},860,None,False)["faceRevision"],"")
        self.assertEqual(d.original_color(coords,d.selection_faces(key)),value)
        d.proof_faces.clear()
        self.assertIsNone(d.selection_faces(key))
        restored=d.selection_faces(key,p,proof["sourceEdge"])
        self.assertEqual(d.original_color(coords,restored),value)
        self.assertEqual(tiles,d.mask_tiles(rows,stacks,restored))

    def test_edited_preset_and_manual_export(self):
        p={"toneZones":{"subject":{"warmth":4},"background":{"exposure":-15}},
           "toneLayers":[{"parts":[102],"params":{"selection":stack({"type":"preset","parts":[102]},
                         dict(radial(.15,.54,.1),subtract=True)),"tint":23,"exposure":-28}}],
           "masks":[stack(area("skin",0),contrast=11),stack(area("hair",0),brightness=17),
                    stack(area("top"),curves={"rgb":[[0,1],[135,149],[255,247]]})],
           "smallFace":65,"angle":-3.5,"rotate":1,"mirror":True}
        result=self.doc.render(p,2048,before=False)[0]
        with tempfile.TemporaryDirectory() as folder:
            for fmt in ("png","tif","jpg","webp"):
                with self.subTest(fmt=fmt):
                    out=self.doc.export(p,folder,{"format":fmt,"quality":97})
                    actual=photos.decode(out["path"])[0]
                    self.assertEqual(actual.shape,result.shape)
                    if fmt in ("png","tif"):
                        np.testing.assert_array_equal(actual,result)
                        self.assertEqual(engine.rgb_histogram(actual),engine.rgb_histogram(result))
                    else:
                        self.assertLess(float(cv2.absdiff(actual,result).mean()),4)
        np.testing.assert_array_equal(self.doc.image,photos.decode(self.doc.path)[0])

if __name__=="__main__":
    unittest.main(verbosity=2)
