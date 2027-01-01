"""Small, synthetic checks for chart response, group matching and head/shoulders."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

import numpy as np

import anatomy
import camera
import color
import complexion
import look_cache
import pixparams
import portrait
import response
import selections


def torso():
    raw=np.zeros((33,3),np.float32)
    raw[[7,8,11,12]]=[[.4,.35,1],[.6,.35,1],[.24,.72,1],[.76,.72,1]]
    return SimpleNamespace(image=np.zeros((360,480,3),np.uint8),faces=[],
                           parts={"pose":[raw]},warp_key=None,warp=None)


class Response(unittest.TestCase):
    def test_curves_knots_and_neutrality(self):
        knots=[[6,0],[75,66],[159,144],[207,196],[255,255]]
        x=np.linspace(0,1,2041,dtype=np.float32)
        y=response.point_curve(x,knots)
        np.testing.assert_allclose(y[np.array(knots)[:,0]*8],np.array(knots)[:,1]/255,atol=1e-6)
        self.assertTrue(np.all(np.diff(y)>=-1e-6))
        sharp=[[0,0],[40,40],[41,160],[255,255]]
        self.assertGreaterEqual(np.diff(response.point_curve(x,sharp)).min(),-1e-6)
        gray=np.repeat(x[:,None],3,axis=1)
        out=response.rgb_curves(gray,{"rgb":knots})
        self.assertLess(np.ptp(out,axis=1).max(),.00001)
        with self.assertRaises(ValueError):
            response.point_curve(x,[[0,8],[0,6]])

    def test_development(self):
        gray=np.arange(256,dtype=np.float32)[:,None,None]*np.ones((1,1,3),np.float32)/255
        self.assertIs(response.develop(gray,*([0]*9)),gray)
        for local in [False,True]:
            for ev in [-2,-.5,.45,.9,1.3,3]:
                adjusted=response.develop(gray,ev,0,0,0,0,0,0,0,0,local=local)
                self.assertEqual(adjusted.dtype,np.float32)
                self.assertTrue(np.isfinite(adjusted).all())
                self.assertGreater((adjusted[127].mean()-.5)*ev,0)
                self.assertGreaterEqual(float(np.diff(adjusted[:,0,0]).min()),-.0001)
                self.assertLess(np.ptp(adjusted,axis=-1).max(),.0001)
        warm=response.develop(gray,0,.2,0,0,0,0,0,0,0)
        cool=response.develop(gray,0,-.2,0,0,0,0,0,0,0)
        self.assertGreater(warm[128,0,0]-warm[128,0,2],.06)
        self.assertLess(cool[128,0,0]-cool[128,0,2],-.06)
        # A combined EV + HSL pass must stay compatible with OpenCV.
        for ev in (.45,1.30):
            out=response.develop(gray,ev,0,0,-.02,-.09,-.10,-.09,-.06,.01)
            self.assertEqual(color.hsl_adjust(out,{"0":[-14,-21,-17]}).dtype,np.float32)
            self.assertEqual(color.hsl_adjust(out.astype(float),{}).shape,out.shape)

    def test_combined_exposure_black_and_shadow(self):
        x=np.linspace(0,1,129,dtype=np.float32)[:,None]*np.ones((1,3),np.float32)
        def scale(e,b,s=0):
            return response.develop(x,e,0,0,0,0,0,s,0,b)
        for b in (-1,-.22,-.14,-.01,0):
            ramp=np.stack([scale(e,b) for e in (0,.01,.1,.2,.4,.6,1.2,2.5)])
            self.assertTrue(np.isfinite(ramp).all())
            self.assertGreaterEqual(np.diff(ramp,axis=0).min(),-1.e-5)
            self.assertGreaterEqual(np.diff(ramp,axis=1).min(),-1.e-5)
        point=scale(.22,-.22)
        self.assertGreater(point[64,0],scale(0,-.22)[64,0])
        self.assertLess(point[64,0],scale(.22,0)[64,0]-.025)
        self.assertGreater(scale(.22,-.22,.11)[20,0],point[20,0])
        np.testing.assert_allclose(scale(0,-.22),scale(1e-7,-.22),atol=1e-6)
        np.testing.assert_allclose(scale(.4,-1e-7),scale(.4,0),atol=1e-6)

    def test_wheel_dark_primary(self):
        # Average of the four middle red patches in the measured ramp.
        x=np.float32([[[93,0,0],[116,0,0],[139,0,0],[162,0,0]]])/255
        for wheel,h,s,expected in [("mid",215,23,[122,6,1]),("shadow",235,21,[127,1,6])]:
            out=color.color_wheels(x,{wheel:{"h":h,"s":s}})
            np.testing.assert_allclose(out.mean((0,1))*255,expected,atol=5)
        np.testing.assert_allclose(color.color_wheels(x,{}),x,atol=.0005)

    def test_color_patches(self):
        rgb=np.float32([[[115,1,1],[255,0,0],[0,255,0],[88,88,88],[174,115,82]]])/255
        for amount in (-1,-.30,0,.29,1):
            for v in (-1,0,1):
                out=response.intensity(rgb,amount,v)
                self.assertTrue(np.isfinite(out).all())
                self.assertTrue(np.all((out>=0)&(out<=1)))
                self.assertLess(np.ptp(out[0,3]),1.e-5)
                if amount==-1:self.assertLess(np.ptp(out,axis=2).max(),1.e-5)
        # Observed values are rounded preview readings, allow resampling noise.
        gray=response.intensity(rgb,-1,0)*255
        np.testing.assert_allclose(gray[0,:3,0],[48,131,230],atol=10)
        reduced=response.intensity(rgb,-.30,0)*255
        np.testing.assert_allclose(reduced[0,0],[100,18,18],atol=10)
        garment=color.hsl_adjust(rgb,{"0":[-14,-21,-17]})*255
        self.assertTrue(85<garment[0,0,0]<112)
        self.assertLess(garment[0,0,2],9)
        skin=color.hsl_adjust(rgb,{"1":[0,-16,15]})*255
        self.assertGreater(skin[0,-1,2],96)

    def test_lens_and_profiles(self):
        x=np.linspace(0,1,25,dtype=np.float32).reshape(5,5)
        field=response.lens_falloff(x,x,-45,30)
        self.assertEqual(field[0,0],0)
        self.assertLess(field[-1,-1],-.4)
        self.assertTrue(np.all(np.diff(field.flatten())<0))
        self.assertEqual(camera.linked(2,49)["grain"],29)
        self.assertEqual(camera.linked(2,200)["grain"],60)
        self.assertEqual(camera.linked(2,0)["vignette"],-45)
        self.assertEqual(len(camera.DEFAULTS),13)
        for key in camera.DEFAULTS:
            table=camera.table(key)
            self.assertEqual(table.shape,(33,33,33,3))
            self.assertTrue(np.isfinite(table).all())

    def test_nc_positive_exposure_is_confined_to_warm_midtones(self):
        rgb=np.float32([[[.63,.46,.35],[.74,.74,.74],[.68,.68,.27],
                         [.90,.03,.03],[.27,.51,.68],[.96,.94,.91],[0,0,0]]])
        def render(ev,code=2,amount=100):
            return color.camera_response(rgb,code,amount,exposure=ev)
        base=render(0)
        np.testing.assert_array_equal(base,render(-.10))
        np.testing.assert_array_equal(rgb,render(.60,amount=0))
        np.testing.assert_array_equal(render(.60,code=1),render(0,code=1))
        full=render(.60)
        correction=full-base
        np.testing.assert_allclose(correction[0,1:],0,atol=1.e-7)
        self.assertTrue(np.all(correction[0,0]>0))
        self.assertLessEqual(float(correction.max()),8.01/255)
        np.testing.assert_array_equal(full,render(1.6))
        np.testing.assert_allclose(render(.30)-base,.5*correction,atol=1.e-7)
        np.testing.assert_allclose(render(.60,amount=50)-render(0,amount=50),.5*correction,atol=1.e-7)
        np.testing.assert_array_equal(full,render(.60))

    def test_grain_response(self):
        y=np.float32([0,.25,.50,.9,.96,1])
        values=response.grain_envelope(y,60)
        self.assertLess(values[0],values[2])
        self.assertLess(values[4],values[2]*.28)
        self.assertTrue((values>0).all())
        np.testing.assert_allclose(response.grain_envelope(y,30),values*.5)
        np.testing.assert_array_equal(response.grain_envelope(y,0),0)
        np.testing.assert_array_equal(response.grain_envelope(y,100,0,0,0),0)
        self.assertEqual(response.grain_envelope(y,100,0)[0],0)
        self.assertEqual(response.grain_envelope(y,100,highlights=0)[-1],0)

    def test_neck_folds_and_flatten(self):
        from unittest.mock import patch
        y=np.full((480,640),142,np.float32)
        y[:,::2]-=1
        y[258:260,90:540]-=17
        y[160:200,300:375]-=24
        rgb=np.repeat(y[:,:,None],3,axis=2)
        out=np.zeros_like(rgb)
        protect=np.zeros(y.shape,np.uint8)
        protect[:,:230]=255
        with patch.object(anatomy,"region",return_value=np.ones_like(y)):
            anatomy.retouch(None,rgb,y,out,{"neckLines":100},protect)
        np.testing.assert_array_equal(out[:,:225],0)
        self.assertGreater(out[258,400,0],4)
        self.assertLess(np.abs(out[300:310,270:,0]).mean(),.24)
        self.assertLess(abs(out[180,340,0]),.2)
        np.testing.assert_allclose(complexion.flatten(np.full_like(y,130),420),0,atol=.001)
        balanced=complexion.flatten(y,420)
        self.assertGreater(balanced[258,420],3)
        self.assertLess(np.max(abs(balanced)),14)

    def test_complexion_response(self):
        rgb=np.uint8([[[0,0,0],[178,112,69],[120,120,120],[255,255,255]]])
        y=np.float32([[0,120,120,255]])
        base=complexion.response(rgb,y,"light")
        self.assertTrue((base[0,1]>16).all())
        np.testing.assert_array_equal(base[:,[0,3]],0)
        white=complexion.response(rgb,y,"whiteSkin")
        self.assertGreater(white[0,1,2]-white[0,1,0],10)
        self.assertLess(np.ptp(white[0,2]),.001)
        self.assertTrue((complexion.response(rgb,y,"blush")[0,1]-[10,0,0])[0]>0)

    def test_water_needs_connected_evidence(self):
        h,w=100,200
        rgb=np.full((h,w,3),195,np.uint8)
        labels=np.full((h,w),4,np.uint8)
        block=np.zeros((h,w),np.float32)
        block[:,135:155]=1
        seed=np.zeros_like(block)
        np.testing.assert_array_equal(selections.water_surface(rgb,labels,seed,block),seed)
        seed[37:76,2:60]=1
        output=selections.water_surface(rgb,labels,seed,block)
        self.assertGreater(output[50,98],.8)
        self.assertLess(output[50,181],.05)
        self.assertLess(output[5,36],.05)
        self.assertLess(output[50,145],.06)


class BodyAndGroups(unittest.TestCase):
    def test_supported_segments_and_combinations(self):
        doc=torso()
        keys=anatomy.inspect(doc,"pose")["keys"]
        self.assertIn("bodySlim",keys)
        self.assertNotIn("torsoSlim",keys)
        self.assertIsNone(anatomy.field(doc,{"torsoSlim":99,"bodyFlow":35}))
        ai=anatomy.field(doc,{"bodySlim":60})
        self.assertIsNotNone(ai)
        self.assertFalse(np.array_equal(ai,anatomy.field(doc,{"bodySlim":60,"bodyFlow":0})))
        self.assertIsNone(anatomy.field(doc,{"bodyFlow":100}))
        q=anatomy.field(doc,{"headSize":50})
        self.assertLess(q[90,150,0],0)
        self.assertGreater(q[90,210,0],0)
        self.assertIsNotNone(anatomy.field(doc,{"crownTop":40}))
        self.assertFalse(np.array_equal(anatomy.field(doc,{"crownTop":40}),anatomy.field(doc,{"crown":40})))

    def test_body_pairs_and_group_overrides(self):
        doc=torso()
        for k in anatomy.BODY_PAIRS:
            both=anatomy.field(doc,{k:60})
            np.testing.assert_array_equal(both,anatomy.field(doc,{k:60,k+"Right":60}))
            right=anatomy.field(doc,{k:0,k+"Right":60})
            self.assertGreater(abs(right[:,180:]).max(),.0005,k)
            self.assertLess(abs(right[:,:145]).max(),.0001,k)
            left=anatomy.field(doc,{k:60,k+"Right":0})
            self.assertLess(abs(left[:,215:]).max(),.0001,k)
        doc.faces=[object(),object()]
        row=anatomy.person_values(doc,{"neckSlim":13,"neckSlimRight":25,
              "faceGroups":{"0":"男","1":"男"},"profiles":{"男":{"neckSlim":5}},
              "faces":{"1":{"neckSlimRight":-12}}},anatomy.SHAPE)
        self.assertEqual(row,[{"neckSlim":5},{"neckSlim":5,"neckSlimRight":-12}])
        parse=lambda v:pixparams.linked(v,pixparams.GLOBAL_FLAGS)
        self.assertEqual(parse({417:50,418:-63}),{"shoulderWidth":50,"shoulderWidthRight":-63})
        self.assertEqual(parse({232:10,48605:22}),{"crown":10,"crownTop":22})
        self.assertEqual(parse({8032:30}),{"neckSlim":0,"neckSlimRight":30})

    def test_face_width_ramp_before_linking(self):
        weights=portrait.shape_weights
        key="faceWidth"
        self.assertEqual(weights({key:-30}),{(key,None):-9})
        self.assertEqual(weights({key:-30,key+"Right":-100}),{(key,0):-9,(key,1):-100})
        self.assertEqual(weights({key:30,key+"Right":0}),{(key,0):30})
        self.assertEqual(weights({key:100}),{(key,None):100})

    def test_black_face_does_not_produce_nan(self):
        face=portrait.Face.__new__(portrait.Face)
        face.frame=np.zeros((72,72,3),np.uint8)
        face.cover=np.ones((72,72),np.float32)
        face.h=face.w=72
        face.width=50.
        face.points=np.full((478,2),36,np.float32)
        t=np.linspace(0,2*np.pi,len(portrait.OVAL),endpoint=False)
        face.points[portrait.OVAL]=36+25*np.column_stack((np.sin(t),-np.cos(t)))
        with np.errstate(divide="raise",invalid="raise"):
            mask=face.skin_mask()
        np.testing.assert_array_equal(mask,np.zeros_like(face.cover))

    def test_meter_only_extends_variable_exposure(self):
        dark=look_cache.portrait_meter(78,50,174,195,.54,180)
        daylight=look_cache.portrait_meter(115,98,112,226,.45,198)
        white=look_cache.portrait_meter(80,40,230,254,.48,201)
        small=look_cache.portrait_meter(80,40,230,201,.01,200)
        self.assertGreater(dark[1],.85)
        self.assertLess(dark[2],daylight[2])
        self.assertEqual(daylight[1],0)
        self.assertLess(white[1],.05)
        self.assertEqual(small[1],0)
        median={"all":{"3000":.533,"3002":.45,"91100":.8},"subject":{"3000":.5}}
        bands={"all":{"3000":[.49,.55]}}
        self.assertEqual(look_cache.from_bands(median,bands,{},"1"),median)
        result=look_cache.from_bands(median,bands,{"_portrait":dark},"1")
        self.assertGreater(result["all"]["3000"],.6)
        self.assertEqual(result["subject"],median["subject"])
        self.assertEqual(result["all"]["91100"],.8)
        self.assertEqual(median["all"]["3000"],.533)
        self.assertNotIn("_portrait",result)
        fixed=[{"all":{"3000":.53}}]*5
        out=look_cache.estimate(fixed,{"_portrait":dark},{"3000":[-500,500,.5]},"1")
        self.assertEqual(out["all"]["3000"],.53)
        self.assertEqual(len(look_cache.PORTRAIT_EV),17)

    def test_cache_hints_only_if_unambiguous(self):
        with tempfile.TemporaryDirectory() as dirname:
            folder=Path(dirname)
            path=folder/"c_p_f_e"/"test_ext"
            path.parent.mkdir()
            def write(boxes):
                path.write_text(json.dumps({"face":json.dumps({"faces":boxes})}),encoding="utf8")
            row=lambda x,g,a:{"faceBoxNormalized":[x,.2,.25,.35],"gender":g,"age":a}
            write([row(.1,2,32),row(.6,1,30),row(.05,2,11),row(.3,1,65)])
            hints=look_cache.profile_hints(folder,"test",0)
            self.assertEqual(len(hints),2)
            self.assertFalse(look_cache.profile_hints(folder,"test",path.stat().st_mtime+5))
            face=lambda x:SimpleNamespace(rect=(x,.15,x+.35,.60),w=35,h=45,
                                          points=np.float32([[5,5],[30,40]]))
            a,b=face(.05),face(.55)
            self.assertEqual(look_cache.match_profiles([b,a],hints),{"0":"男","1":"女"})
            self.assertFalse(look_cache.match_profiles([b,b],hints))
            self.assertFalse(look_cache.match_profiles([a],hints+hints))
            for malformed in [row(.1,True,30),row(.1,1,True),row(.9,1,23)]:
                write([malformed])
                self.assertFalse(look_cache.profile_hints(folder,"test",0))


if __name__=="__main__":
    unittest.main()
