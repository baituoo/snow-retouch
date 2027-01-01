"""Offline checks for linked controls, operator defaults, numerical imports and backup."""
import json
import os
import tempfile
from pathlib import Path
import unittest
os.environ.setdefault("SNOW_CPU","1")
os.environ.setdefault("OMP_NUM_THREADS","4")
os.environ.setdefault("OPENBLAS_NUM_THREADS","1")

import numpy as np
import engine
import pixparams
import preset_io
import vision
import regions
import color
from types import SimpleNamespace
from unittest.mock import patch


class Files(unittest.TestCase):
    @staticmethod
    def example():
        def offsets(table):
            return [{"pf":k,"dt":2,"fe":v} for k,v in table.items()]
        def zone(key,ptype,values):
            return {"Masks":[{"MaskName":key,"PType":ptype,"Visible":True,"IsAdd":True}],
                    "StrParams":json.dumps({"Params":offsets(values)})}
        return {"Common":{"Params":offsets({3000:.012,3002:.018,3003:.09,3004:-.103,
            3007:.014983,3008:.00095,3020:-.012,3021:.105,91006:.015,91003:-.03,
            90073:.075,91161:.65556,91162:.12,91170:-.035,91171:.086,91172:.009,
            91150:-.125,91151:.25,90016:0,91154:.095})+[{"pf":3009,"ie":8}]},
            "Local":[zone("Add_MainBody",15,{3002:.01,3003:-.025,3021:-.005}),
                     zone("Add_Background",109,{3000:-.005,3003:-.005})]}

    def test_relative_tone_and_masks(self):
        palette=self.example()
        p=pixparams.translate({},palette)
        self.assertEqual([p[k] for k in ["warmth","exposure","contrast","whites","blacks","shadows","highlights","wbType"]],
                         [3,12,4,-2,21,-21,18,8])
        self.assertNotIn("sharp",p)
        self.assertEqual(p["paramCurve"],{"0":3,"2":-6})
        self.assertEqual(p["calibration"],{"r":{"h":15}})
        self.assertEqual(p["grade"],{"all":{"h":236,"s":12},"mid":{"l":19},"balance":-25,"blend":75})
        self.assertEqual(p["hsl"],{"0":[-7,17,2]})
        self.assertEqual(p["toneZones"],{"subject":{"contrast":2,"highlights":-5,"blacks":-1},
                                         "background":{"exposure":-5,"highlights":-1}})
        self.assertEqual(preset_io.decode_preset("sample.json",json.dumps(palette))[0]["params"],p)
        a,b=palette["Local"]
        a["StrParams"]='{"Params":[{"pf":3000,"dt":2,"fe":0}]}'
        self.assertEqual(pixparams.translate(None,palette)["toneZones"]["subject"],{})
        a["Visible"]=False
        b["Masks"][0]["Invert"]=True
        self.assertEqual(pixparams.translate(None,palette)["toneZones"],{"subject":p["toneZones"]["background"]})
        b["Masks"][0]["IsAdd"]=False
        self.assertNotIn("toneZones",pixparams.translate(None,palette))
        for bad in (None,[],{"Local":[{},True,{"Masks":[None]}]},{"Common":{"Params":[
                {"pf":3000,"dt":2,"fe":float("inf")},{"pf":3008,"fe":-1},
                {"pf":3000,"dt":2,"fe":-2},{"pf":3009,"ie":8},{"pf":3007,"dt":2,"fe":0}]}}):
            self.assertEqual(pixparams.translate(None,bad),{})

    def test_workspace_reads_only_numeric_pairs(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{"SNOW_PROFILE":str(Path(d)/"test"),
            "APPDATA":d,"SNOW_PIXCAKE":""}):
            root=Path(d)/".PixCake-qt_pro Workspace"
            for i in (1,2):
                folder=root/"preset"/"user_123456789"/("preset_"+str(i))
                folder.mkdir(parents=True)
                beauty={"Params":{"PT_F":[{"pf":0,"fe":.63}]},"name":"private-name"}
                (folder/"200.json").write_text(json.dumps(beauty),"utf8")
                (folder/"rpt_300").write_text(json.dumps(self.example()),"utf8")
                (folder/"photo.png").write_bytes(b"not a picture")
            result=pixparams.refresh_local(root)
            self.assertEqual(result["zoned"],1)
            self.assertEqual(result["pairs"],2)
            self.assertEqual(result["presets"][0]["params"]["repair"],63)
            self.assertEqual(result,pixparams.refresh_local())
            self.assertEqual(result,pixparams.read_local())
            for token in ("private-name","123456789","photo.png","rpt_300","MaskName"):
                self.assertNotIn(token,json.dumps(result))
            with self.assertRaises(ValueError):pixparams.refresh_local(folder)
            self.assertEqual(result,pixparams.read_local())

    def test_independent_branches_and_soft_matte(self):
        pixels=np.full((16,32,3),[121,142,167],np.uint8)
        matte=np.zeros((16,32),np.float32)
        matte[:,:10]=1
        matte[:,10:16]=.5
        info=color.stats(pixels)
        doc=SimpleNamespace(matte=matte,info=info,auto=color.analyze_tone(info,[]))
        def apply(params):
            return regions.grade_zones(pixels.copy(),doc,params)
        p={"style":"cream","strength":70,"tint":12,"warmth":-8}
        a={"exposure":70,"warmth":35,"lookMix":40}
        b={"exposure":-70,"warmth":-34}
        actual=apply({**p,"toneZones":{"subject":a,"background":b}})
        subject=color.grade(apply({**p,"strength":28}),a,info,doc.auto,local=True)
        back=color.grade(apply(p),b,info,doc.auto,local=True)
        self.assertGreater(np.abs(subject.astype(int)-back).mean(),10)
        expected=np.rint(subject*matte[:,:,None]+back*(1-matte[:,:,None]))
        self.assertLessEqual(np.abs(expected-actual).max(),1)
        self.assertTrue(np.array_equal(actual[:,:10],subject[:,:10]))
        self.assertTrue(np.array_equal(actual[:,16:],back[:,16:]))
        self.assertTrue(np.array_equal(apply({"toneZones":{"subject":{**a,"active":False}}}),pixels))
        self.assertTrue(np.array_equal(apply({"toneZones":{"subject":a}})[:,16:],pixels[:,16:]))
        self.assertTrue(np.array_equal(apply({"toneZones":{"background":b}})[:,:10],pixels[:,:10]))

    def test_import_normalization(self):
        params={"PT_F":[{"pf":0,"fe":1},{"pf":1,"fe":.51},{"pf":2,"fe":0},{"pf":3,"fe":1},
                        {"pf":108,"fe":.74},{"pf":109,"fe":.45},{"pf":110,"fe":0},
                        {"pf":8034,"fe":.5},{"pf":8038,"fe":.7},{"pf":8035,"fe":.3},{"pf":8039,"fe":.9},
                        {"pf":90013,"ie":1},{"pf":999999,"fe":.5},{"pf":90021,"fe":float('nan')}],
                "PT_M":[{"pf":0,"fe":.5},{"pf":108,"fe":1},{"pf":30021,"fe":.3}],
                "PT_C":[{"pf":30021,"fe":.5},{"pf":30031,"fe":.5}]}
        palette={"Common":{"Params":[{"pf":3000,"fe":.56},{"pf":3002,"fe":.34},{"pf":91170,"fe":.4}]},
                 "AfterEffect":{"Common":{"Params":[{"pf":3000,"fe":.53},{"pf":3006,"fe":.62}]}}}
        result=pixparams.translate({"Params":params},palette)
        for k,v in {"repairAcne":51,"repairSpot":0,"repairDetail":100,"teethBrightness":45,"teethDesat":0,
                    "eyes":50,"eyesRight":70,"eyeWhite":30,"eyeWhiteRight":90,
                    "moles":100,"exposure":60,"contrast":-32,"postExposure":30,"postSaturation":24}.items():
            self.assertEqual(result[k],v,k)
        self.assertNotIn("lips",result)
        self.assertEqual(result["profiles"]["男"]["repairSpot"],100)
        self.assertEqual(result["profiles"]["男"]["teethBrightness"],70)
        self.assertEqual(result["profiles"]["男"]["fineSkin"],20)
        self.assertEqual(result["profiles"]["儿童"]["fineSkin"],0)
        self.assertEqual(pixparams.translate({"Params":{"PT_M":[{"pf":1,"fe":.35}]}},None),{})
        self.assertEqual(pixparams.translate(None,{"Common":{"Visible":False,"Params":[{"pf":3002,"fe":1}]}}),{})
        self.assertEqual(pixparams.translate([],None),{})
        self.assertEqual(pixparams.translate(None,{"AILook":{"Id":"unused","Amount":1}}),{})
        self.assertEqual(preset_io.decode_preset("调色.json",json.dumps(palette))[0]["params"]["postExposure"],30)

    def test_xmp_and_cube(self):
        def decode(name,content):return preset_io.decode_preset(name,content)[0]["params"]
        xmp="""<a xmlns:c="urn:demo" c:Exposure2012="+0.38" c:PostCropVignetteAmount="-15"
             c:HueAdjustmentBlue="-18"><c:ToneCurvePV2012Red>
             <li>0, 0</li><li>126, 142</li><li>255, 255</li></c:ToneCurvePV2012Red></a>"""
        x=decode("示例.xmp",xmp)
        self.assertEqual(x["exposure"],38)
        self.assertEqual(x["vignette"],-15)
        self.assertEqual(x["hsl"]["5"],[-18,0,0])
        self.assertEqual(x["curves"]["r"][1],[126,142])
        for invalid in ["<!DOCTYPE a><a/>","<broken","<a/>"]:
            with self.assertRaises(ValueError):decode("bad.xmp",invalid)
        data="LUT_3D_SIZE 2\n"+"\n".join(f"{b} {g} {r}" for b in (0,1) for g in (0,1) for r in (0,1))
        lut=decode("反转通道.cube",data)
        self.assertEqual(len(lut["cube"]),143748)
        colors=np.random.default_rng(24).random((6,7,3),dtype=np.float32)
        out=preset_io.interp(preset_io.read_cube(lut["cube"]),colors)
        self.assertLessEqual(float(abs(out-colors[...,::-1]).max()),1/255)
        for invalid in ["LUT_3D_SIZE 280","LUT_3D_SIZE 2\n0 0 0",data+"\n1 0 0",data.replace("0 0 0","NaN 0 0")]:
            with self.assertRaises(ValueError):decode("bad.cube",invalid)
        with self.assertRaises(ValueError):decode("unknown.json",'{"id":"cloud-only"}')

    def test_backup_does_not_replace(self):
        rows=[{"name":"试色","params":{"exposure":52,"repairAcne":0,"repair":62}}]
        with tempfile.TemporaryDirectory() as folder:
            one=preset_io.backup(folder,rows)
            two=preset_io.backup(folder,rows)
            self.assertNotEqual(one,two)
            for name in (one,two):
                data=(Path(folder)/name).read_text("utf8")
                self.assertEqual(preset_io.decode_preset(name,data),rows)


class Effects(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc=engine.Document(vision.ROOT/"samples"/"courtyard.png")
        cls.original=cls.doc.render({},edge=950)[0]

    @classmethod
    def tearDownClass(cls):
        del cls.doc
        vision.close()

    def render(self,settings):
        return self.doc.render(settings,edge=950,before=False)[0]

    def test_compound_layers(self):
        groups={"repair":{"repairAcne":100,"repairSpot":100,"repairDetail":0},"bags":{"keepEyeRoll":100},
                "doubleChin":{"chinDegree":90,"chinShadow":80},"depth":{"depthFeatures":80,"depthContour":80},
                "teeth":{"teethBrightness":70,"teethDesat":70},"eyes":{"eyeWhite":80,"eyePupil":80,"eyeHighlight":40},
                "faceFrequency":{"fineSkin":10,"lowSkin":50},"bodyFrequency":{"bodyFine":10,"bodyLow":50},
                "hairSmooth":{"hairStrands":100}}
        for parent,children in groups.items():
            with self.subTest(parent=parent):
                self.assertEqual(set(children),set(pixparams.CHILDREN[parent]))
                self.assertTrue(np.array_equal(self.render({parent:0,**children}),self.original))
                full=self.render({parent:92})
                self.assertTrue(np.array_equal(full,self.render({parent:92,**children})))
                self.assertFalse(np.array_equal(full,self.original))
                for key,value in children.items():
                    alternate=0 if value>40 else 100
                    changed=self.render({parent:92,**children,key:alternate})
                    self.assertFalse(np.array_equal(full,changed),key)
        # The face-frequency master has a base pass of its own. Toggling
        # both child sliders to zero does not remove it on the reference.
        standalone = self.render(dict(faceFrequency=100,fineSkin=0,lowSkin=0))
        self.assertGreater(np.count_nonzero(standalone!=self.original),100)
        for parent in ["depth","teeth","eyes","doubleChin","bodyFrequency","hairSmooth"]:
            params={parent:100,**{k:0 for k in groups[parent]}}
            self.assertTrue(np.array_equal(self.original,self.render(params)),parent)
        self.assertTrue(np.array_equal(self.original,self.render({"repair":100,"repairAcne":0,"repairSpot":0})))


if __name__=="__main__":unittest.main(verbosity=2)
