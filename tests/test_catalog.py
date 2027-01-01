"""Offline reference-data and rendering tests. Requires no original installation."""
from collections import Counter
from pathlib import Path
import hashlib
import json
import os
import sqlite3
import struct
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("SNOW_CPU","1")
os.environ.setdefault("OPENBLAS_NUM_THREADS","1")
os.environ.setdefault("OMP_NUM_THREADS","2")

import numpy as np
import cv2
import engine
import color
import regions
import look_cache as cache
import pixparams as pix
from preset_store import metadata, read_database

ROOT=Path(__file__).resolve().parent.parent


class Catalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema=pix.read_schema()
        cls.rows={x["name"]:x for x in pix.bundled()[0]}

    def test_complete_measured_types(self):
        self.assertEqual(len(metadata()),11)
        self.assertEqual(Counter(r["tag"] for r in pix.CATALOG.values()),{1:10,2:2,4:38})
        self.assertEqual(len(self.rows),50)
        self.assertEqual(sum("ai" in r for r in pix.CATALOG.values()),14)
        self.assertEqual(len(metadata()["胶片"]),9)
        self.assertEqual(len(metadata()["旅拍"]),13)
        self.assertEqual(set(pix.KNOWN_LABELS),set(self.rows))
        self.assertEqual([sum(k in r["params"] for r in self.rows.values())
                          for k in ("hsl","curves","paramCurve","selective","aiLook","cameraLook")],
                         [20,17,19,5,25,7])
        for r in self.rows.values():
            self.assertNotIn("cameraLook",r["params"] if r.get("lookNo") else {})
            if r["tag"]==1:
                self.assertTrue(set(r["params"])<=set(pix.PERSON_FLAGS)|set(pix.GLOBAL_FLAGS)|{"profiles"})
            if r["tag"]==2:self.assertFalse(r["params"].keys()&pix.SLIDER_FLAGS.keys())

    def test_grouped_body_and_image_detail(self):
        lake=self.rows["旅拍-湖蓝微光"]["params"]
        male=lake["profiles"]["男"]
        self.assertEqual([male[k] for k in ("beard","beardBlue","beardStubble")],[30,80,80])
        self.assertEqual([lake["bodyRepair"],lake["profiles"]["儿童"]["bodyRepair"]],[30,0])
        elder=lake["profiles"]["长辈女"]
        self.assertEqual([elder["hairDye"],elder["hairDyeAmount"]],[8,60])
        self.assertEqual(self.rows["婚纱-深色内景"]["params"]["profiles"]["男"]["browColor"],15)
        child=self.rows["儿童-亮调纯净"]["params"]["profiles"]["儿童"]
        self.assertEqual([child["bodyRepair"],child["babyRepair"]],[70,100])
        p={r["name"]:r["params"] for r in pix.resolve_local({},include_catalog=True)["presets"]}
        self.assertEqual([p["旅拍-华灯古韵"][k] for k in ("denoise","denoiseDetail")],[22,70])
        self.assertEqual([p["旅拍-草原旷野"][k] for k in ("vignette","vignetteMid")],[-20,12])

    def test_snapshot_inherited_control_is_not_a_new_setting(self):
        name="旅拍-旷野新疆"
        row=self.rows[name]
        self.assertEqual(row["retain"],["footVeins","sweat"])
        self.assertNotIn("retain",self.rows["旅拍-西域沙漠"])
        original={"Version":"4.1.0","Params":{"PT_F":[{"pf":44297,"fe":0},{"pf":30259,"fe":0}]}}
        self.assertEqual(pix.retained_controls(original,name),[])
        snapshot={"Version":"4.5.0","Params":{"PT_F":[{"pf":0,"fe":.8},{"pf":44297,"fe":1}],
                  "PT_M":[{"pf":0,"fe":.25},{"pf":30259,"fe":.1}]}}
        applied=pix.applied_entries([row],{name:(snapshot,{})},self.schema)[0]
        self.assertNotIn("footVeins",applied["params"])
        self.assertNotIn("sweat",applied["params"]["profiles"]["男"])
        self.assertEqual(applied["params"]["profiles"]["男"]["repair"],25)
        self.assertIn("aiLook",applied["params"])

    def test_old_camera_recipe_does_not_capture_previous_shape(self):
        name="胶片人像-富士NC"
        original=self.rows[name]
        self.assertEqual(original["retain"],["footVeins","sweat","chestLift","crownTop"])
        # A group with an explicit neutral setting still defines that control.
        template={"Version":"3.9.2","Params":{"PT_F":[{"pf":0,"fe":1.}],
            "PT_M":[{"pf":38556,"fe":0},{"pf":48605,"fe":.5}]}}
        self.assertEqual(pix.retained_controls(template,name),["footVeins","sweat"])
        stored={"Version":"4.5.0","Params":{
            "PT_F":[{"pf":0,"fe":.7},{"pf":38556,"fe":.1},{"pf":48605,"fe":.575}],
            "PT_M":[{"pf":0,"fe":.6},{"pf":38556,"fe":.11},{"pf":48605,"fe":.5}]}}
        for tone in ({},{"CameraLook":{"Id":"CS00002","Amount":100}}):
            updated=pix.applied_entries([original],{name:(stored,tone)},self.schema)[0]
            self.assertEqual(updated["params"]["repair"],70)
            self.assertEqual(updated["params"]["profiles"]["男"]["repair"],60)
            for group in (updated["params"],*updated["params"]["profiles"].values()):
                self.assertFalse(group.keys() & {"chestLift","crownTop"})
            self.assertEqual(updated["params"]["cameraLook"],2)
            self.assertNotIn("style",updated["params"])

    def test_ft_requires_exact_identifier_and_amount(self):
        self.assertCountEqual([(r["name"],r["params"]["style"],r["params"]["strength"])
                          for r in self.rows.values() if "style" in r["params"]],[("婚礼跟拍","ft19",80),("写真-清冷古风","ft43",50)])
        def ft(code,amount=.8):
            return {"Common":{"Params":[{"pf":90098,"se":code},{"pf":300,"fe":amount}]}}
        for code in ("CS00002","AI1","other/FT00000019","Filters/FT00000019.cube",
                     "Filters/../FT00000019","FT00000000","Filters/FT99999999","",None):
            self.assertFalse(pix.explicit_filter(ft(code)))
        for amount in (0,-1,5,True,float("inf"),float("nan"),None):
            self.assertFalse(pix.explicit_filter(ft("Filters/FT00000019",amount)))
        self.assertEqual(pix.explicit_filter(ft("Filters/FT00000019")),{"style":"ft19","strength":80})
        v=ft("Filters/FT00000019")
        v["Common"]["Params"].append({"pf":90098,"se":"FT21"})
        self.assertFalse(pix.explicit_filter(v))

    def test_legacy_palette_and_anchored_curves(self):
        self.assertEqual({name for name,row in self.rows.items() if row.get("inheritWB")},
                         {"胶片-暖阳","胶片-蓝冰","旅拍-薄雾","旅拍-远山","油画-浓郁"})
        for mode,warmth,expected in [(8,-1,True),(0,-1,False),(8,.5,False)]:
            p={"Common":{"Params":[{"pf":3007,"fe":warmth},{"pf":3008,"fe":-1},{"pf":3009,"ie":mode}]}}
            self.assertEqual(pix.recipe({},p,"胶片-蓝冰",self.schema).get("inheritWB",False),expected)
        blue=self.rows["胶片-蓝冰"]["params"]
        self.assertEqual(blue["hsl"],{"0":[8,0,0],"1":[0,10,10],"2":[0,10,0]})
        self.assertEqual(blue["curves"]["b"],[[0,0],[120,134],[180,187],[255,255]])
        self.assertEqual(blue["grade"]["high"],{"h":23,"l":-30,"s":9})
        self.assertNotIn("warmth",blue)
        self.assertEqual(self.rows["胶片-暖阳"]["params"]["hsl"]["3"],[10,-61,-2])
        self.assertEqual(self.rows["胶片-暖阳"]["params"]["grainSharp"],49)
        self.assertEqual(len(self.rows["胶片-暖阳"]["params"]["hsl"]),8)
        sample={"Params":{"COMMON":[{"pf":3011,"ie":7,"fe":.975},{"pf":3012,"ie":8,"fe":.6},
            {"pf":91000,"fe":.13},{"pf":91002,"fe":.81},{"pf":90068,"ae":[4,0,115,127,250,255]}]}}
        p=pix.translate({},sample)
        self.assertEqual(p["hsl"],{"7":[95,0,0]})
        self.assertEqual(p["curveRanges"],[13,50,81])
        self.assertEqual(p["curves"]["rgb"],[[4,0],[115,127],[250,255]])
        self.assertFalse(cache.read_points([5,5,5,60,255,255]))
        self.assertFalse(cache.read_points([-1,0,255,255]))
        self.assertFalse(cache.read_points([0,-1,255,255]))
        self.assertEqual(cache.curve_points([0,0,255,255],[6,-6,75,-9,255,0],1),[6,0,75,66,255,255])

    def test_legacy_portrait_and_oils(self):
        for name,value in (("孕妇-身型美化",40),("写真-清冷古风",30)):
            p=self.rows[name]["params"]
            self.assertEqual((p["thighSlim"],p["calfSlim"]),(value,value))
            self.assertEqual(p["profiles"]["男"]["calfSlim"],0)
        for name,n_hsl,n_curves in (("油画-夏日",5,1),("油画-浓郁",8,4)):
            p=self.rows[name]["params"]
            self.assertEqual((len(p["hsl"]),len(p["curves"])),(n_hsl,n_curves))
            self.assertNotIn("style",p)
            self.assertNotIn("aiLook",p)
        self.assertEqual(self.rows["油画-夏日"]["params"]["paramCurve"],{"1":-19,"2":8,"3":-59})
        self.assertNotIn("grainSize",self.rows["油画-夏日"]["params"])
        self.assertEqual(self.rows["油画-浓郁"]["params"]["grain"],30)

    def test_ai_curve_integer_conversion(self):
        self.assertEqual(cache.curve_points([0,0,17,15,102,105,255,255],None,.6),
                         [0,0,17,15,102,103,255,255])
        self.assertEqual(cache.curve_points([0,0,17,15,102,105,255,255],
                         [0,0,17,2,102,-3,255,0],.6),[0,0,17,17,102,100,255,255])
        self.assertEqual(cache.amount({"Amount":{"Common":138}}),138)
        self.assertEqual(cache.amount({"Amount":{"Common":200}}),200)

    def test_ordered_semantic_masks(self):
        lake=self.rows["旅拍-湖蓝微光"]["params"]
        self.assertEqual(lake["zoneOrder"],{"subject":0,"background":1})
        self.assertEqual([v["parts"] for v in lake["toneLayers"]],[[11,2],[102],[101],[910],[6]])
        self.assertEqual(lake["toneLayers"][0]["params"]["hsl"]["1"],[-6,-16,15])
        self.assertEqual(lake["toneLayers"][1]["params"]["exposure"],-15)
        self.assertEqual(lake["toneZones"]["background"]["curves"]["lum"][0],[2,0])
        self.assertEqual(lake["curves"]["rgb"],[[6,0],[75,66],[159,144],[207,196],[255,255]])
        canyon=self.rows["旅拍-山水峡谷"]["params"]
        self.assertEqual(canyon["zoneOrder"],{"subject":3,"background":4})
        self.assertEqual([v["parts"] for v in canyon["toneLayers"]],[[102,104],[11,2],[15]])
        night=self.rows["旅拍-华灯古韵"]["params"]
        self.assertIn("background",night["toneZones"])
        self.assertEqual(night["toneLayers"][1]["parts"],[109])
        self.assertEqual(sum(len(r["params"].get("toneLayers",[])) for r in self.rows.values()),32)

    def test_relative_look_matched_and_offline_fallback(self):
        # A known global tone block with a non-neutral AI white balance.
        sample={"1":{"all":{"3000":.505,"3002":.455,"3003":.335,"3004":.63,"3020":.44,
                           "3021":.305,"3007":.53,"3008":.47},"subject":{"3000":.51},"background":{"3000":.39,"3003":.495}}}
        with patch.object(pix,"saved_source",return_value=Path("test/preset")),patch.object(
            cache,"current_data",return_value=(sample,{})),patch.object(cache,"picture_hints",side_effect=AssertionError):
            rows=pix.resolve_local({"presets":[self.rows["旅拍-湖蓝微光"]]},type("Doc",(),{"path":None})())
        r=rows["presets"][0]
        self.assertEqual(r["basis"],"matched")
        params=r["params"]
        self.assertEqual([params.get(k,0) for k in ("warmth","tint","exposure","contrast","brightness","highlights","shadows","whites","blacks")],
                         [0,0,15,-3,-9,-14,-7,-23,-8])
        self.assertEqual(params["toneZones"]["subject"]["exposure"],10)
        self.assertEqual(params["toneZones"]["background"]["exposure"],-95)
        self.assertEqual(params["toneZones"]["background"]["highlights"],9)
        self.assertNotIn("wbType",params["toneZones"]["background"])
        for stop in ("low","origin","high"):
            self.assertEqual(params["aiRange"][stop]["toneZones"],params["toneZones"])
        self.assertEqual(params["aiRange"]["low"]["exposure"],10)
        self.assertEqual(params["aiRange"]["high"]["exposure"],20)
        offline=pix.resolve_local({},include_catalog=True)
        self.assertEqual(len(offline["styles"]),17)
        self.assertFalse(offline["matched"])
        self.assertEqual({z["basis"] for z in offline["presets"] if z.get("lookNo")},{"median"})
        self.assertFalse(any("offsets" in z for z in offline["presets"]))

    def test_offline_estimates_vary_only_for_measured_fields(self):
        schema=pix.read_schema()
        rows=[{"all":{"3000":.4+i*.01,"3007":.5,"91170":.02*i}} for i in range(16)]
        self.assertEqual(cache.summary_bands(rows[:11],schema),{})
        bands=cache.summary_bands(rows,schema)
        self.assertEqual(bands,{"all":{"3000":[.415,.535]}})
        mid={"all":{"3000":.475,"3007":.5,"91170":.2}}
        self.assertEqual(cache.from_bands(mid,bands,{}),mid)
        lower=cache.from_bands(mid,bands,{"all":{"3000":0,"91170":.2}})
        upper=cache.from_bands(mid,bands,{"all":{"3000":1}})
        self.assertEqual(lower["all"]["3000"],.415)
        self.assertEqual(upper["all"]["3000"],.535)
        self.assertEqual(mid["all"]["3000"],.475)
        self.assertEqual(lower["all"]["91170"],.2)

    def test_retarget_matches_recipe_and_never_overrides_exact_cache(self):
        name="旅拍-湖蓝微光"
        meter={"warmth":-4,"tint":-3,"exposure":90}
        doc=type("Doc",(),{"path":Path("offline"),"auto":{"photo":meter},"analyze":lambda self:None})()
        with patch.object(pix,"saved_source",return_value=None),patch.object(
                cache,"picture_hints",return_value={"all":{"3000":.9}}) as hints:
            complete=pix.resolve_local({},doc,include_catalog=True)
            only=pix.resolve_local({},doc,include_catalog=True,only=name)
            manual=pix.resolve_local({},doc,include_catalog=True,only="ai-1")
            self.assertEqual(hints.call_count,3)
            fixed=pix.resolve_local({},doc,include_catalog=True,only=name,selected=-2)
            self.assertEqual(hints.call_count,3)
        nc=next(row for row in complete["presets"] if row["name"]=="胶片人像-富士NC")
        self.assertEqual(nc["params"]["cameraAuto"],meter)
        self.assertEqual(nc["params"]["exposure"],90)
        self.assertEqual(only["presets"],[r for r in complete["presets"] if r["name"]==name])
        self.assertEqual(only["styles"],[])
        self.assertEqual(only["presets"][0]["basis"],"aggregate")
        self.assertEqual(only["presets"][0]["params"]["aiRange"]["recipe"],name)
        self.assertEqual(manual["presets"],[])
        self.assertEqual(manual["styles"][0]["params"]["aiRange"]["recipe"],"ai-1")
        self.assertEqual(fixed["presets"][0]["basis"],"median")
        self.assertNotEqual(fixed["presets"][0]["params"]["exposure"],only["presets"][0]["params"]["exposure"])
        exact={"1":{"all":{"3000":.505}}}
        with patch.object(pix,"saved_source",return_value=Path("test/preset")),patch.object(
                cache,"current_data",return_value=(exact,{})),patch.object(cache,"picture_hints",side_effect=AssertionError):
            result=pix.resolve_local({},doc,include_catalog=True,only=name)
        self.assertEqual(result["presets"][0]["basis"],"matched")
        self.assertEqual(result["presets"][0]["params"]["exposure"],15)

    def test_old_garment_parent_is_converted_to_two_current_groups(self):
        def read(values):
            doc={"Params":{"PT_F":[{"pf":n,"fe":v} for n,v in values.items()]}}
            return pix.clean_profiles(doc,self.schema)
        both={"creaseTop":50,"topDetail":70,"topCoarse":25,"creaseBottom":50,"bottomDetail":70,"bottomCoarse":25}
        self.assertEqual(read({100001:.5,100002:.25,100003:.7}),both)
        self.assertEqual(read({100001:.5,100013:0,100016:0}),{})
        self.assertEqual(read({100001:0,100002:.2,100003:.8}),{})
        self.assertEqual(read({100013:.8,100015:0,100016:.3,100017:.36}),{
            "creaseTop":80,"topDetail":0,"topCoarse":100,"creaseBottom":30,"bottomDetail":100,"bottomCoarse":36})
        self.assertEqual(read({90141:.8,21056:0}),{"clothEdge":80,"edgeProtect":0})
        for name in ("婚纱-浅色内景","婚纱-深色内景"):
            recipe=self.rows[name]["params"]
            self.assertEqual([recipe[k] for k in ("creaseTop","creaseBottom","clothEdge","edgeProtect")],[50,50,80,100])
            self.assertNotIn("crease",recipe)

    def test_operations_cannot_attach_an_inherited_look(self):
        base={"Params":{"PT_F":[{"pf":0,"fe":.72}]}}
        tone={"AILook":{"Id":8,"Amount":30},"Common":{"Params":[{"pf":90098,"se":"FT19"},
              {"pf":300,"fe":.8},{"pf":3003,"fe":.64}]}}
        for label in ("质感肌","胶片-蓝冰","旅拍-湖蓝微光","胶片人像-哈苏蓝","婚礼跟拍"):
            original=self.rows[label]
            actual=pix.applied_entries([original],{label:(base,tone)},self.schema)[0]
            for key in ("style","strength","highlights","cameraLook","aiLook","toneLayers"):
                self.assertEqual(actual["params"].get(key),original["params"].get(key),label)
            if label=="胶片-蓝冰":self.assertEqual(actual["params"],original["params"])
            else:self.assertEqual(actual["params"]["repair"],72)

    def test_wal_and_numeric_cache(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"sample.db"
            conn=sqlite3.connect(db)
            try:
                conn.execute("PRAGMA journal_mode=wal")
                conn.execute("CREATE TABLE preset(id INTEGER)")
                conn.commit()
                conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                conn.execute("INSERT INTO preset VALUES(42)")
                conn.commit()
                def files():
                    return {f.name:hashlib.sha256(f.read_bytes()).digest() for f in db.parent.glob("sample.db*")}
                before=files()
                with read_database(db) as c:
                    self.assertEqual(c.execute("SELECT id FROM preset").fetchall(),[(42,)])
                    with self.assertRaises(sqlite3.OperationalError):c.execute("DELETE FROM preset")
                self.assertEqual(before,files())
            finally:conn.close()
            raw=json.dumps([{"id":1,"jsonStr":json.dumps({"Common":{"Params":[{"pf":3002,"fe":.47},
                {"pf":90098,"se":"ignored"},{"pf":333333,"fe":.88}]}})}]).encode()
            block=bytes([240,len(raw)-15])+raw
            file=Path(d)/"ai_prex"
            file.write_bytes(b"\xee\xb6"+struct.pack("<I",16)+bytes(16)+struct.pack("<I",len(raw))+block)
            self.assertEqual(cache.read_cache(file,pix.PALETTE_FLAGS),{"1":{"all":{"3002":.47}}})
        self.assertEqual(cache.decompress(b"\x14x\x01\x00",9),b"x"*9)
        for raw,n in [(b"\x00\x00\x00",6),(b"\x10a",3),(b"\xf0",4),(b"\x14x\x01\x00",5),
                      (b"\xff",cache.LIMIT+1)]:
            with self.assertRaises(ValueError):cache.decompress(raw,n)


class ImageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc=engine.Document(ROOT/"samples/lake.png")
        cls.results=pix.resolve_local({},include_catalog=True)["presets"]
        cls.data={r["name"]:r["params"] for r in cls.results}

    def test_50_real_recipes_render(self):
        original=self.doc.render({},440,before=False)[0]
        outputs={}
        for name,params in self.data.items():
            with self.subTest(name=name):
                output=self.doc.render(params,440,before=False)[0]
                self.assertEqual(output.shape,original.shape)
                if name=="新生儿":
                    self.assertEqual(set(params),{"profiles"})
                    self.assertEqual(set(params["profiles"]),{"儿童"})
                    np.testing.assert_array_equal(output,original)
                    assigned={**params,"faceGroups":{"0":"儿童"}}
                    output=self.doc.render(assigned,440,before=False)[0]
                self.assertTrue(np.any(output!=original),name)
                outputs[name]=hashlib.sha256(output.tobytes()).digest()
        self.assertEqual(len(set(v for k,v in outputs.items() if k.startswith("胶片"))),9)
        self.assertEqual(len(set(v for k,v in outputs.items() if k.startswith("旅拍"))),13)

    def test_region_coverage_and_preview(self):
        p=self.data["旅拍-湖蓝微光"]
        self.doc.analyze()
        tiles=self.doc.mask_tiles({"subject":[15],"background":[109],"layer:0":[11,2],"layer:1":[102],"layer:2":[101]})
        self.assertEqual(len(tiles),5)
        self.assertNotEqual(tiles["layer:1"],tiles["layer:2"])
        self.assertTrue(all(v.startswith("data:image/") for v in tiles.values()))
        normal=self.doc.render(p,480,before=False)[0]
        skipped=self.doc.render({**p,"toneLayers":[]},480,before=False)[0]
        disabled=self.doc.render({**p,"toneLayers":[{**r,"active":False} for r in p["toneLayers"]]},480,before=False)[0]
        self.assertTrue(np.any(normal!=skipped))
        np.testing.assert_array_equal(skipped,disabled)
        self.assertTrue(np.any(normal!=self.doc.render(p,480,show="layer:1",before=False)[0]))
        before=self.doc.render(p,2048,before=False)[0]
        full=self.doc.render(p,2048,before=False,full=True)[0]
        np.testing.assert_array_equal(before,full)

    def test_look_tiles_and_defaults(self):
        rows=list(pix.manual_looks(pix.resolve_local({},include_catalog=True)["styles"]))
        self.assertEqual(len(rows),30)
        self.assertEqual(len({r["key"] for r in rows}),30)
        self.assertEqual([r["name"] for r in rows[:3]],["自然灵动01","自然灵动02","自然灵动03"])
        cameras=[r for r in rows if "cameraNo" in r]
        self.assertEqual([r["cameraNo"] for r in cameras],[2,1,11,9,10,7,6,5,3,4,12,13,14])
        self.assertEqual({r["cameraNo"] for r in cameras},set(color.CAMERA_RESPONSE))
        for r in rows:
            p=r["params"]
            self.assertFalse({"strength","cube","style"}&p.keys())
            n=r.get("cameraNo")
            if n:
                self.assertEqual(p.get("awb",0),0 if n in (12,14) else 100)
                self.assertEqual(p.get("autoExposure",0),0 if n in (11,12,14) else 100)
                self.assertEqual(p["cameraAmount"],100)
            else:self.assertEqual(p["aiAmount"],100)
        tiles=self.doc.look_tiles(rows)
        self.assertEqual(tiles,self.doc.look_tiles(rows))
        self.assertEqual(len(set(r["thumb"] for r in tiles)),30)
        self.assertTrue(all(r["thumb"].startswith("data:image/") for r in tiles))
        for i in range(1,15):
            row=pix.recipe({},{"CameraLook":{"Id":"CS%05d"%i}},None,pix.read_schema())
            self.assertEqual(row.get("cameraNo"),i if i in (1,2,3,4,5,6,7,9,10,11) else None)

    def test_camera_amount_and_grain(self):
        self.doc.analyze()
        img=cv2.resize(self.doc.image,(320,210))
        def render(p):
            out=color.grade(img.copy(),p,self.doc.info,self.doc.auto)
            return color.finish(out,p)
        np.testing.assert_array_equal(img,render({"cameraLook":2,"cameraAmount":0}))
        self.assertEqual(len({render({"cameraLook":v}).tobytes() for v in color.CAMERA_RESPONSE}),13)
        for level in (100,160,200):
            result=render({'cameraLook':9,'cameraAmount':level,'awb':100,'autoExposure':100})
            self.assertLessEqual(int(np.ptp(result,axis=2).max()),1)
        g={"grain":53}
        a=render(g)
        np.testing.assert_array_equal(a,render(g))
        for key in ("grainSize","grainSharp","grainColor","grainShadow","grainMid","grainHigh"):
            self.assertTrue(np.any(a!=render({**g,key:85})),key)
            np.testing.assert_array_equal(img,render({key:85}))

    def test_fabric_regions_and_nested_amounts(self):
        h,w=360,220
        yy,xx=np.indices((h,w))
        weave=np.uint8(139+27*np.sin(.39*xx)+6*np.cos(.9*yy))
        src=np.repeat(weave[:,:,None],3,axis=2)
        masks=np.zeros((h,w,5),np.float32)
        masks[40:335,42:186,4]=1
        doc=type("Doc",(),{"image":src,"masks":masks})()
        unit={"shoulder":np.array([112.,60.]),"hip":np.array([112.,214.]),"width":106,"arms":[]}
        with patch.object(regions.anatomy,"body_units",return_value=[unit]):
            upper=regions.semantic(doc,"clothTop")
            lower=regions.semantic(doc,"clothBottom")
        np.testing.assert_allclose(upper+lower,masks[:,:,4])
        self.assertGreater(upper[90,100],.99)
        self.assertGreater(lower[280,100],.99)
        def apply(**p):
            out=src.copy()
            regions.scene(out,doc,p,None)
            return out
        top=apply(creaseTop=85)
        bottom=apply(creaseBottom=85)
        self.assertTrue(np.any(top[70:130]!=src[70:130]))
        self.assertTrue(np.any(bottom[260:310]!=src[260:310]))
        np.testing.assert_array_equal(top[230:],src[230:])
        np.testing.assert_array_equal(bottom[:140],src[:140])
        np.testing.assert_array_equal(apply(topCoarse=50,topDetail=60),src)
        np.testing.assert_array_equal(apply(creaseTop=80,topCoarse=0,topDetail=0),src)
        self.assertTrue(np.any(apply(creaseTop=85,topCoarse=0)!=apply(creaseTop=85,topDetail=0)))
        self.assertTrue(np.any(apply(crease=67)!=src))
        self.assertTrue(np.any(apply(fold=67)!=src))
        self.assertTrue(np.any(apply(clothSweat=88)!=src))
        both=apply(creaseTop=85,creaseBottom=85)
        np.testing.assert_array_equal(both[:140],top[:140])
        np.testing.assert_array_equal(both[230:],bottom[230:])
        np.testing.assert_array_equal(both[:,:40],src[:,:40])
        self.assertFalse(np.any(apply(creaseTop=50)[230:]!=src[230:]))

    @unittest.skipUnless((ROOT/"build/male_full_height_hands.jpg").exists(),"Optional pose fixture absent")
    def test_garment_regions_on_standing_person(self):
        doc=engine.Document(ROOT/"build/male_full_height_hands.jpg")
        doc.analyze()
        top=regions.semantic(doc,"clothTop")
        bottom=regions.semantic(doc,"clothBottom")
        np.testing.assert_allclose(top+bottom,regions.semantic(doc,"clothes"),atol=1e-6)
        self.assertGreater(min(top.sum(),bottom.sum()),200)
        before=doc.render({},620,before=False)[0]
        after=doc.render({"creaseTop":50},620,before=False)[0]
        pants=doc.render({"creaseBottom":50},620,before=False)[0]
        self.assertTrue(np.any(before!=after))
        self.assertTrue(np.any(before!=pants))
        self.assertTrue(np.any(after!=pants))
        neutral=doc.render({"creaseTop":50,"topDetail":0,"topCoarse":0},620,before=False)[0]
        np.testing.assert_array_equal(before,neutral)

    def test_body_texture_requires_visible_region(self):
        h,w=350,210
        yy,xx=np.indices((h,w))
        pattern=np.uint8(146+17*np.sin(.91*xx)+4*np.cos(.43*yy))
        src=np.stack((pattern,pattern,pattern),axis=2)
        masks=np.zeros((h,w,5),np.float32)
        masks[150:300,50:160,1]=1.
        doc=type("TestDoc",(),{"image":src,"masks":masks})()
        unit={"width":138,"shoulder":np.array([104.,68.]),"hip":np.array([104.,274.])}
        out=src.copy()
        with patch.object(regions.anatomy,"body_units",return_value=[unit]):
            regions.scene(out,doc,{"stretchMarks":80},None)
        self.assertTrue(np.any(out[190:245,80:130]!=src[190:245,80:130]))
        np.testing.assert_array_equal(out[:140],src[:140])
        np.testing.assert_array_equal(out[:,:45],src[:,:45])
        out=src.copy()
        with patch.object(regions.anatomy,"body_units",return_value=[dict(unit,hip=None)]):
            regions.scene(out,doc,{"stretchMarks":80},None)
        np.testing.assert_array_equal(out,src)


if __name__=="__main__":
    unittest.main(verbosity=2)
