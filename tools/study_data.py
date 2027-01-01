"""Original, redistributable study recipes. No project or calibration inputs.

Build in an empty directory. Generated data uses the editor's regular file
formats, so it can exercise the same controls as a calibrated local build.
"""
from pathlib import Path
import argparse
import json
import numpy as np


def curve(shadow, mid, light, black=0, white=255):
    return {"rgb":[[0,black],[56,shadow],[128,mid],[199,light],[255,white]]}


def beauty(repair,smooth,even,light,detail=35,**more):
    # Feed the acne/spot children explicitly. Never assign a group to a face.
    return dict(repair=repair,repairAcne=100,repairSpot=71,repairDetail=detail,
                smooth=smooth,even=even,light=light,bodyEven=round(.63*even),
                profiles={"男":dict(smooth=round(.53*smooth),even=round(.72*even),
                                    bodyEven=round(.36*even),light=round(.6*light)),
                          "儿童":dict(smooth=round(.25*smooth),even=round(.38*even),
                                      repair=round(.44*repair),bodyEven=8),
                          "长辈女":dict(smooth=round(.68*smooth),repairDetail=68),
                          "长辈男":dict(smooth=round(.44*smooth),repairDetail=74)},**more)


def zones(exposure=12, desaturate=-8, temp=-3, background=0):
    return {"subject":{"exposure":exposure,"shadows":6,"clarity":2},
            "background":{"exposure":background,"saturation":desaturate,"warmth":temp}}


def collection():
    catalog, fixed={},{}
    def add(group,name,tag,params,**extra):
        assert name not in fixed and "style" not in params
        entry=dict(name=name,tag=tag,study=True,**extra)
        catalog.setdefault(group,[]).append(entry)
        fixed[name]=dict(tag=tag,study=True,params=params,**extra)

    clear=beauty(72,29,31,16,51,shine=20,eyeHighlight=16,bags=12)
    soft=beauty(81,48,44,20,25,moistSkin=20,shine=18,eyeWhite=14)
    plain=beauty(46,16,17,9,70,shine=10)
    def color(group,name,**p):
        add(group,name,2,p)
    def together(group,name,base,**p):
        add(group,name,4,{**base,**p})
    for title,base in [("轻修留纹",plain),("清透肤感",clear),("柔光肌理",soft),
        ("自然祛瑕",beauty(91,15,15,5,54,shine=12)),
        ("光泽肖像",beauty(62,28,30,19,43,skinGloss=23,depth=16,eyes=14)),
        ("柔雾肤色",beauty(73,37,33,23,32,whiteSkin=9,shine=28,bodyMatch=18))]:
        add("肤质肤色",title,1,base)
    together("合照","聚会 · 自然光",clear,toneZones=zones(14,-9,1,-5),bodyMatch=20,shadows=11,highlights=-15,vibrance=7)
    together("合照","聚会 · 暖灯",soft,toneZones=zones(18,-7,-2,-8),warmth=-9,tint=4,shadows=14)
    together("合照","双人 · 轻暖",clear,toneZones=zones(9,-6,3),warmth=4,bodyMatch=14,curves=curve(53,134,203))
    together("合照","双人 · 逆光",plain,toneZones=zones(32,-11,-3,-12),highlights=-28,shadows=22,whites=-5)

    together("旅拍","湖畔晴风",clear,toneZones=zones(14,6,-7,-4),vibrance=13,highlights=-18,
             hsl={"3":[-9,-6,5],"4":[10,15,-7],"5":[-8,9,-4]},curves=curve(51,134,205),
             toneLayers=[{"parts":[102],"params":{"warmth":-12,"saturation":17,"shadows":5}},
                         {"parts":[11],"params":{"exposure":8,"warmth":3,"saturation":-4}}])
    together("旅拍","山野晨光",plain,warmth=4,shadows=19,highlights=-15,toneZones=zones(12,3,2),
             hsl={"2":[-6,7,1],"3":[-20,-16,9]},curves=curve(61,134,202,4))
    together("旅拍","蓝调海岸",clear,warmth=-7,tint=4,toneZones=zones(18,10,-5),vibrance=14,
             hsl={"4":[8,5,3],"5":[-15,9,-8]},curves=curve(53,130,203))
    together("旅拍","沙丘落日",plain,toneZones=zones(10,4,6),warmth=13,shadows=11,highlights=-19,
             hsl={"1":[-2,8,5],"2":[-14,-15,4]},curves=curve(52,132,201,7))
    color("旅拍","雪线之上",tint=3,highlights=-23,whites=9,clarity=14,
          hsl={"5":[-6,13,-11]},vibrance=5,curves=curve(50,132,204))
    together("婚礼","婚礼 · 晨纱",soft,toneZones=zones(16,-14,0),whiteSkin=8,highlights=-22,whites=9,curves=curve(63,142,208,5))
    together("婚礼","婚礼 · 香槟",clear,toneZones=zones(12,-5,5),warmth=6,tint=3,highlights=-9,hsl={"1":[-2,-7,8],"2":[-6,-12,2]})
    together("婚礼","婚礼 · 红绸",plain,toneZones=zones(14,-4,-1),tint=2,vibrance=7,hsl={"0":[-3,12,-7],"1":[0,-6,7]},curves=curve(51,130,204))
    together("婚礼","婚礼 · 白墙",clear,toneZones=zones(8,-19,0,8),saturation=-6,whites=7,shadows=10,highlights=-15)
    together("婚礼","婚礼 · 烛影",soft,toneZones=zones(25,-7,2,-20),warmth=2,tint=1,highlights=-27,blacks=-7,shadows=10)
    together("棚拍","棚拍 · 低调",plain,depth=26,toneZones=zones(7,-17,-5,-19),contrast=14,curves=curve(45,125,203))
    together("棚拍","棚拍 · 高调",soft,toneZones=zones(20,-15,0,14),contrast=-8,shadows=18,whites=6,curves=curve(64,141,211))
    together("棚拍","棚拍 · 自然",clear,toneZones=zones(9,-6,0),depth=17,bodyMatch=24,clarity=3)
    together("棚拍","棚拍 · 灰蓝",plain,toneZones=zones(12,-12,-12,-6),saturation=-9,tint=4,clarity=6,hsl={"5":[3,8,-9]})
    color("四季","春日浅绿",shadows=17,contrast=-8,vibrance=10,hsl={"2":[9,-14,6],"3":[-12,-17,13]},curves=curve(62,138,204,4))
    color("四季","夏日有风",highlights=-14,vibrance=17,warmth=-3,hsl={"3":[11,6,-3],"5":[-13,11,1]})
    color("四季","秋日铜金",warmth=9,vibrance=11,blacks=-4,hsl={"2":[-16,12,-5],"3":[-24,-20,-7]},curves=curve(52,130,202))
    color("四季","冬日冷白",warmth=-6,tint=1,saturation=-13,shadows=12,whites=9,curves=curve(59,135,208))
    color("城市","长街阴影",contrast=16,saturation=-12,clarity=16,shadows=-3,curves=curve(46,126,209,3))
    color("城市","咖啡馆",warmth=7,tint=3,blacks=7,highlights=-12,hsl={"2":[-11,-17,5],"3":[-5,-17,-8]},curves=curve(55,126,198,11,249))
    color("城市","旧城漫步",warmth=3,vibrance=-8,saturation=-13,grain=16,curves=curve(61,133,194,12,248))
    color("城市","玻璃幕墙",warmth=-8,contrast=11,clarity=11,blacks=-8,hsl={"4":[5,11,-3],"5":[-7,13,-4]})
    together("夜景","夜景 · 霓虹",plain,toneZones=zones(26,9,-6,-9),tint=5,shadows=14,highlights=-21,vibrance=18)
    together("夜景","夜景 · 街灯",clear,toneZones=zones(23,-5,4,-12),warmth=-4,shadows=20,highlights=-16,blacks=-3)
    color("夜景","暮色将至",warmth=-9,tint=8,blacks=-7,highlights=-13,hsl={"5":[4,12,-6],"6":[-5,12,2]})
    color("夜景","烟火微光",shadows=3,blacks=-13,saturation=10,clarity=7,curves=curve(43,117,206))
    for i,(name,code,grain) in enumerate((
        ("胶片 · 白桃",41,12),("胶片 · 松柏",42,21),("胶片 · 海盐",43,14),
        ("胶片 · 麦芽",44,19),("胶片 · 暖灰",45,24),("胶片 · 暗房",46,27))):
        add("胶片",name,4,{**(clear if i%2==0 else plain),"cameraLook":code,
             "cameraAmount":90,"grain":grain,"autoExposure":100,"awb":100,
             "toneZones":zones(8,-4,0)},cameraNo=code,lookAmount=90,ai=True)
    for name,knots,c,grain in (("黑白 · 银调",(49,132,211,2,254),13,17),
        ("黑白 · 柔灰",(65,139,196,14,247),-4,7),("黑白 · 强反差",(39,124,221,0,255),24,20),
        ("黑白 · 雾光",(62,147,214,10,253),-8,6)):
        color("黑白",name,saturation=-100,contrast=c,grain=grain,curves=curve(*knots))
    for name,base,e,bg in (("证件 · 中性",plain,8,1),("证件 · 柔和",soft,11,6),
        ("毕业 · 明朗",clear,16,-3),("毕业 · 树影",plain,24,-6)):
        together("毕业/证件照",name,base,toneZones=zones(e,-6,0,bg),shadows=9,highlights=-13,
                 bodyMatch=15,sharp=9)
    assert len(catalog)==11 and len(fixed)==50
    return catalog,fixed


def make_shapes(geometry):
    # Compact displacement kernels. Units are 1/10000 of the face width.
    # Coefficients derive from landmark geometry alone. Left and right obey
    # the same mirror symmetry. A regular grid handles broad adjustments.
    result={}
    for name,nodes in geometry.SIDE.items():
        cx,cy={"slim":(122,-10),"temple":(-89,0),"cheek":(91,0),
               "jaw":(113,-6),"vshape":(113,-13),"faceWidth":(-104,0),
               "outline":(57,34),"liftContour":(-37,111),"liftMid":(-18,114),
               "liftEyes":(-7,79),"liftMouth":(-14,85)}[name]
        result[name]=[]
        for i,node in enumerate(nodes):
            factor=.88 if len(node)>4 and abs(node[4])>.025 else 1.
            if name=="slim" and (i==0 or i==10):factor*=.43
            result[name].extend([round(cx*factor),round(cy*factor),0,0])
    for name,nodes in geometry.BROAD.items():
        row=[]
        for x,y,_,_ in nodes:
            envelope=max(.05,min(1.,(1.05-abs(y-.21))/.43))*max(.08,min(1.,(.79-x)/.28))
            dx,dy={"smallFace":(710*x,600*(y-.22)),"pitch":(0,305),
                   "yaw":(-335,0),"roll":(555*(y-.22),-555*x),
                   "shortFace":(0,620*y),"midFace":(0,-360*min(y/.33,1.)),
                   "lowerFace":(0,-495*(y-.35)),"chinIn":(0,360*(y-.32)),
                   "chin":(0,-430*(y-.44)),"hairline":(0,335*max(0,-y-.15)),
                   "jawFix":(155*x,158*(y-.4))}[name]
            if name in ("yaw","roll"):dx,dy=dy,dx
            if x==0:row.extend([round(dy*envelope),0])
            else:row.extend([round(dx*envelope),round(dy*envelope),0,0])
        result[name]=row
    return result


def palettes():
    shape={"slim":0,"vshape":0,"jaw":0,"shortFace":0,"cheek":0,"eyes":0,
           "temple":0,"smallFace":0,"chin":0,"nose":0,"liftContour":0,"liftMid":0}
    faces=[dict(name=n,params={**shape,**p}) for n,p in [
        ("无",{}),("柔和",dict(slim=17,jaw=7,temple=12,eyes=8)),
        ("明朗",dict(shortFace=13,cheek=9,eyes=17,liftMid=8)),
        ("立体",dict(vshape=16,chin=8,nose=-10,liftContour=11)),
        ("清秀",dict(smallFace=14,slim=9,eyes=10,nose=-8)),
        ("圆润",dict(shortFace=18,temple=16,chin=-6)),
        ("修长",dict(slim=19,chin=12,vshape=14)),
        ("利落",dict(slim=13,jaw=18,cheek=8,liftContour=15))]]
    skin=[dict(name=n,params=dict(skinGloss=g,skinTexture=t,skinDefinition=d))
          for n,g,t,d in [("无",0,0,0),("微光",22,6,5),("柔润",17,-17,0),
                          ("清晰",3,24,17),("哑光",-22,12,3)]]
    def paint(rows):
        return [[n,"#"+code,amount] for n,code,amount in rows]
    return dict(study=True,faces=faces,skin=skin,
        lips=paint([("玫瑰","9b4856",38),("枫糖","af5c4b",43),("山茶","bf405b",40),
                    ("豆沙","a96b6c",47),("樱桃","a23e4d",39),("赤陶","b45941",41)]),
        cheeks=paint([("浅粉","dc8792",24),("杏子","df8968",26),("珊瑚","df7168",22),
                      ("莓果","c2657c",24),("蜜桃","e7967c",27),("淡紫","bc718a",22)]),
        brows=paint([("深棕","4b3732",54),("烟灰","4d4946",53),("浅栗","69524a",45),
                     ("茶褐","61493d",56),("青灰","414548",45),("墨色","302d2b",40)]))


def materials():
    # Six small, analytic colour transforms. Use smooth warm/cool split
    # toning, contrast around mid grey, and a continuous saturation change.
    b,g,r=np.meshgrid(*([np.linspace(0,1,8)]*3),indexing="ij")
    rgb=np.stack((r,g,b),axis=-1)
    y=(.25*r+.65*g+.10*b)[...,None]
    controls,looks,coeffs,films,tiles={},[],{},{},[]
    for i,(name,lo,hi,contrast,sat,grain) in enumerate([
            ("白桃",(-2,2,6),(11,4,-2),-.04,-.08,12),
            ("松柏",(-3,9,5),(5,3,-4),.08,-.12,21),
            ("海盐",(-2,5,13),(2,5,9),.04,.08,14),
            ("麦芽",(8,2,-6),(11,5,-9),.06,.03,19),
            ("暖灰",(12,8,7),(5,-1,-6),-.10,-.28,24),
            ("暗房",(3,-3,4),(-3,0,3),.16,-.65,27)]):
        n=41+i
        controls[str(n)]={"grain":grain}
        looks.append(dict(name=name,cameraNo=n,autoExposure=100,awb=100))
        color=((1-y)*np.asarray(lo)+y*np.asarray(hi))/255.
        delta=color+contrast*(y-.5)+sat*(rgb-y)
        coeffs[str(n)]=np.rint(delta*32*255).astype(np.int16)
        # The manual filters use separate, much smaller offsets.
        matrix=np.zeros((29,3))
        matrix[0]=(np.asarray(lo)+np.asarray(hi))*.34/255
        matrix[1]=(np.asarray(hi)-np.asarray(lo))*.65/255+contrast*.76
        matrix[2]=np.array([.008,.005,.002])*(1 if i%2==0 else -1)
        code="ft"+str(701+i)
        films[code]=dict(coeff=matrix.tolist(),mono=(i==5))
        tiles.append([code,["桃色柔光","树影","微凉","琥珀","灰调胶片","银盐"][i],75])
    return controls,{"雪糕色彩":looks},coeffs,films,{"热门":tiles}


def generate(root):
    import importlib.util
    for d in ("app","frontend"):(root/d).mkdir(parents=True,exist_ok=True)
    def write(rel,data):
        with (root/rel).open("x",encoding="utf8") as f:
            json.dump(data,f,ensure_ascii=False,separators=(",",":"),allow_nan=False)
    # Import a clean copy of only the geometric basis. Never load a local
    # calibration table, even when building next to a developer installation.
    import tempfile,shutil
    with tempfile.TemporaryDirectory(dir=root) as temp:
        clean=Path(temp)/"shape_model.py"
        shutil.copyfile(Path(__file__).resolve().parents[1]/"app/shape_model.py",clean)
        (clean.parent/"shape_response.json").write_text("{}","utf8")
        spec=importlib.util.spec_from_file_location("study_geometry",clean)
        geom=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(geom)
        write("app/shape_response.json",make_shapes(geom))
    catalog,recipes=collection()
    controls,looks,camera,films,filters=materials()
    write("app/preset_catalog.json",catalog)
    write("app/preset_fixed.json",recipes)
    write("app/look_catalog.json",looks)
    write("app/camera_controls.json",controls)
    write("app/films.json",films)
    for name in ("look_medians","look_bands","flags"):write("app/"+name+".json",{})
    with (root/"app/camera_response.npz").open("xb") as f:
        np.savez_compressed(f,**camera)
    skin=["fff4e9","efd6bd","f8d9cd","e9c4a6","d1a181","a96d52","8d503f","633f33"]
    hair=[("无","302d2c"),("栗色","754538"),("冷棕","61504b"),("蜂蜜","997052"),
          ("墨蓝","384050"),("陶红","883f37"),("灰紫","705a6a"),("烟黑","302e2e")]
    write("app/skin_tones.json",[[i+1,"#"+code,36] for i,code in enumerate(skin)])
    write("app/hair_tones.json",[[i,title,45 if i else 0,"#"+code] for i,(title,code) in enumerate(hair)])
    write("frontend/recipes.json",{**palettes(),"looks":filters})


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("output",type=Path)
    generate(cli.parse_args().output)
