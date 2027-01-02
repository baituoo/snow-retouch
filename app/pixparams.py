"""Translate known PixCake numeric UI flags. Never copy strings, paths or identity data."""
import math
from pathlib import Path
import os
import json
import re
import sqlite3
from preset_store import read_database, metadata
import look_cache
import camera as profiles
LOCAL_VERSION=14

# FacialPresets exposes a fixed set of 60 linked fields. Preserve its exact schema.
SHAPE_FLAGS = {
    "slim":(8025,8026),"temple":(8029,8030),"cheek":(8027,8028),"jaw":(8023,8024),
    "outline":(90115,),"smallFace":(222,),"shortFace":(230,),"faceWidth":(223,30092,30093),
    "philtrum":(234,),"midFace":(235,),"lowerFace":(236,),"chin":(205,),"chinIn":(237,),"hairline":(202,),
    "browThick":(8001,8002),"browSpace":(8005,8006),"browTilt":(8007,8008),"browArch":(8009,8010),
    "browY":(8003,8004),"browIn":(44124,48019),"browOut":(49221,41922),
    "enlarge":(8050,8051),"pupilSize":(8011,8012),"eyeHeight":(8013,8014),"eyeWidth":(8019,8020),
    "eyeSpace":(8015,8016),"eyeTilt":(8017,8018),"eyeY":(8021,8022),
    "nose":(203,),"noseHeight":(209,),"noseBridge":(211,),"noseWing":(210,),"noseTip":(212,),
    "mouthSize":(213,),"mouthWidth":(224,),"mouthY":(214,),"mLip":(233,),"lipTilt":(238,),
    "upperLip":(215,),"lowerLip":(216,)
}
TEXTURE_FLAGS={"skinGloss":(8068,),"skinTexture":(8069,),"skinDefinition":(8070,)}
PERSON_FLAGS={
    **SHAPE_FLAGS,**TEXTURE_FLAGS,
    "jawFix":(36671,),"jawContour":(32035,),"jawLight":(37595,),
    "foreheadWidth":(30080,30081),"foreheadHeight":(30082,30083),"chinPoint":(242,243),
    "pitch":(30010,),"yaw":(30012,),"roll":(30011,),
    "eyeInner":(30071,30077),"eyeOuter":(30072,30078),"eyeLower":(30073,30079),
    "noseX":(245,),"mouthX":(244,),"gum":(240,241),"beardGuard":(100011,),
    "symmetryFace":(90047,),"symmetryBody":(90048,),
    "liftTotal":(39920,),"liftContour":(34794,),
    "liftEyes":(34722,),"liftEyesWarp":(30258,),"liftEyesSmooth":(35470,),
    "liftMid":(31933,),"liftMidWarp":(33149,),"liftMidSmooth":(32729,),
    "liftMouth":(31561,),"liftMouthWarp":(39753,),"liftMouthSmooth":(33070,),
    "vshape":(247,248),"repair":(0,),"smooth":(90001,),"flat":(30013,),
    "repairAcne":(1,),"repairSpot":(2,),"repairDetail":(3,),"keepEyeRoll":(90117,),
    "beard":(21026,),"beardBlue":(21022,),"beardStubble":(21023,),"browColor":(90150,90151),
    "depth":(30014,),"depthFeatures":(30015,),"depthContour":(30016,),
    "faceFrequency":(30021,),"lowSkin":(30032,),"fineSkin":(30031,),
    "moistSkin":(90002,),"moles":(90013,),"dodge":(5,),"shine":(90080,),
    "sweat":(30259,),"bags":(90116,),"lipLine":(90118,),"noseMarks":(21104,),
    "crow":(90023,),"folds":(21049,21050),"frown":(21024,),"forehead":(90024,),
    "smileLines":(21071,),"jawDefine":(30209,),"doubleChin":(90034,),
    "chinDegree":(30188,),"chinShadow":(30189,),
    "even":(90085,),"light":(90004,),"whiteSkin":(90005,),"blush":(90007,),
    "skinTemp":(80003,),"sclera":(100005,),"redEye":(100004,),"skinTone":(80001,),"skinAmount":(80002,),
    "marionette":(21025,),"noseLines":(21070,),"cheekLines":(21069,),
    "symmetry":(90046,),"teethAlign":(30026,),"cheekColor":(106,),
    "plumpTotal":(30210,),"plumpInner":(44634,),"glasses":(90130,),
    "plumpMid":(30194,),"midFlat":(30195,),"midBright":(30196,),
    "plumpForehead":(30191,),"foreheadFlat":(30192,),"foreheadBright":(30193,),
    "plumpNose":(30198,),"noseFlat":(30199,),"noseBright":(30200,),
    "plumpCheeks":(30197,),"plumpChin":(30204,),"chinFlat":(30205,),"chinBright":(30206,),
    "plumpEyes":(30201,30202),"plumpBrows":(30203,),"plumpMouth":(30207,),
    "lidTape":(30023,30039),"lipSat":(8065,),"lipValue":(8066,),"lipDepth":(8067,),
    "eyeMakeSat":(8057,8061),"eyeMakeValue":(8058,8062),"eyeMakeDepth":(8059,8063),
    "teethClean":(30025,),"makeupGuard":(100010,),
    "contourShadow":(8,),"contourLight":(9,),"teeth":(108,),"eyes":(8034,8038),
    "teethBrightness":(109,),"teethDesat":(110,),"eyeWhite":(8035,8039),"eyePupil":(8036,8040),
    "eyeHighlight":(8037,8041),"eyeliner":(90020,90119),"lips":(90021,),
}
GLOBAL_FLAGS={
    "legLength":(407,),"legUpper":(30094,),"legLower":(30095,),
    "neckLines":(90015,),"body":(90010,),"bodyEven":(90086,),"bodyRepair":(90019,),
    "babyRepair":(90089,),"hairDye":(90132,),"hairDyeAmount":(90137,),
    "hairSeam":(90087,),"hairGloss":(90160,),"grayHair":(90131,),"hairSmooth":(90139,),
    "bodyFrequency":(30022,),"bodyFine":(30033,),"bodyLow":(30034,),"bodyMatch":(90003,),
    "neckSlim":(8031,8032),"bodySlim":(90041,),"bodyFlow":(30029,),"hairStrands":(90140,),
    "shoulderSlope":(411,412),"shoulderWidth":(417,418),"neckLength":(410,),
    "stretchMarks":(90008,),"collarbone":(30017,),"underarm":(100008,),
    "hipShape":(404,),"swanNeck":(413,414),"chestLift":(38556,),"crown":(232,),"crownTop":(48605,),
    "handSlim":(30190,),"footVeins":(44297,),"strayPerson":(90113,),"strayBackground":(90114,),
    "waist":(401,),"thighSlim":(30074,),"calfSlim":(30075,),"handEven":(30187,),
    "armSlim":(400,),"height":(408,),"torsoLength":(415,),"strayHair":(90088,),
    "handVeins":(30030,),"headSize":(406,)
}
SCENE_FLAGS={"bgEnhance":(90006,),"bgClean":(90035,),
             "bgMistake":(30018,),"bgSmooth":(21052,),"bgDeband":(90038,),
             "bgCleanStrength":(90061,),"bgWall":(21013,),"bgFloor":(21012,),
             "bgBalanceStrength":(21044,),"bgLevel":(21048,),
             "bgCrease":(34583,),"bgCoarse":(39129,),"bgDetail":(35846,),
             "creaseTop":(100013,),"topCoarse":(100014,),"topDetail":(100015,),
             "creaseBottom":(100016,),"bottomCoarse":(100017,),"bottomDetail":(100018,),
             "clothEdge":(90141,),"edgeProtect":(21056,),"stain":(21055,),"clothSweat":(21138,)}
# Earlier presets store a single drape group. In the application records
# the two garment groups replace it, even when their explicit values are zero.
DRAPE_COMPAT={100001:(100013,100016),100002:(100014,100017),100003:(100015,100018)}
CHILDREN={
    "bgClean":("bgCleanStrength","bgWall","bgFloor"),"bgSmooth":("bgBalanceStrength","bgLevel"),
    "legLength":("legUpper","legLower"),"plumpEyes":("plumpInner",),
    "creaseTop":("topCoarse","topDetail"),"creaseBottom":("bottomCoarse","bottomDetail"),
    "clothEdge":("edgeProtect",),"bgCrease":("bgCoarse","bgDetail"),
    "repair":("repairAcne","repairSpot","repairDetail"),"bags":("keepEyeRoll",),
    "beard":("beardBlue","beardStubble"),"jawFix":("jawContour","jawLight"),
    "symmetry":("symmetryFace","symmetryBody"),
    "liftEyes":("liftEyesWarp","liftEyesSmooth"),"liftMid":("liftMidWarp","liftMidSmooth"),
    "liftMouth":("liftMouthWarp","liftMouthSmooth"),
    "doubleChin":("chinDegree","chinShadow"),"depth":("depthFeatures","depthContour"),
    "teeth":("teethBrightness","teethDesat"),"eyes":("eyeWhite","eyePupil","eyeHighlight"),
    "faceFrequency":("fineSkin","lowSkin"),"bodyFrequency":("bodyFine","bodyLow"),
    "hairSmooth":("hairStrands",),"strayHair":("strayPerson","strayBackground"),"bodySlim":("bodyFlow",),
    "plumpMid":("midFlat","midBright"),"plumpForehead":("foreheadFlat","foreheadBright"),
    "plumpNose":("noseFlat","noseBright"),"plumpChin":("chinFlat","chinBright")
}
PAIR_FLAGS={k:PERSON_FLAGS[k][-2:] for k in (*SHAPE_FLAGS,"vshape","folds","foreheadWidth","foreheadHeight",
             "chinPoint","eyeInner","eyeOuter","eyeLower","gum","eyes","eyeWhite","eyePupil",
             "eyeHighlight","plumpEyes","lidTape","browColor","eyeliner",
             "eyeMakeSat","eyeMakeValue","eyeMakeDepth") if len(PERSON_FLAGS[k])>=2}
PAIR_FLAGS.update({k:GLOBAL_FLAGS[k] for k in ("neckSlim","swanNeck","shoulderWidth","shoulderSlope")})
PAIR_IDS={i for pair in PAIR_FLAGS.values() for i in pair}
RIGHT_SIDE={key+"Right":key for key in PAIR_FLAGS}
SLIDER_FLAGS={**PERSON_FLAGS,**GLOBAL_FLAGS,**SCENE_FLAGS,**{k:(PAIR_FLAGS[p][1],) for k,p in RIGHT_SIDE.items()}}
MODIFIER_FLAGS={flag for keys in CHILDREN.values() for key in keys for flag in SLIDER_FLAGS[key]}
COMPAT_FLAGS={"slim":200,"jaw":228,"pupilSize":201,"eyeHeight":206,"folds":6,"eyeWidth":225,"cheek":204,
              "temple":227,"eyeSpace":207,"eyeTilt":208,"eyeY":226,"browThick":217,
              "browY":218,"browSpace":219,"browTilt":220,"browArch":221}
BASIC_FLAGS={"exposure":3000,"brightness":21001,"contrast":3002,"highlights":3003,"shadows":3004,
             "saturation":3006,"whites":3020,"blacks":3021,"texture":44799,"clarity":3022,
             "dehaze":90152,"vibrance":90014,"sharp":90016,"denoise":90062,
             "colorDenoise":90065,"grain":8200,"warmth":3007,"tint":3008,"vignette":91107,
             "grainSize":8201,"grainSharp":8202,"grainColor":8204,"grainShadow":8205,
             "grainMid":8206,"grainHigh":8207,"denoiseDetail":90063,"vignetteMid":91108}
GROUPS={"PT_F":"女","PT_M":"男","PT_C":"儿童","PT_O":"长辈女","PT_O_M":"长辈男"}
CURVE_FLAGS=(91006,91005,91003,91004)
WHEEL_FLAGS={"mid":91152,"shadow":91155,"high":91158,"all":91161}
PALETTE_FLAGS=set(BASIC_FLAGS.values())|set(CURVE_FLAGS)|set(range(90073,90079))|set(range(91150,91164))|set(range(91170,91194))|set(range(91000,91003))|set(range(30098,30134))


def linked(flags, mapping, *, require_equal=False):
    values={}
    for key,ids in mapping.items():
        present=[flags[n] for n in ids if n in flags]
        if not present: continue
        if require_equal and (len(present)!=len(ids) or len(set(present))!=1):
            raise ValueError("unpaired values in "+key)
        if key in PAIR_FLAGS and (mapping is PERSON_FLAGS or mapping is GLOBAL_FLAGS):
            left,right=PAIR_FLAGS[key]
            if left in flags or right in flags:
                l,r=flags.get(left,0),flags.get(right,0)
                if l or r or left in MODIFIER_FLAGS:values[key]=l
                if l!=r:values[key+"Right"]=r
                continue
        if key=="faceWidth" and len(present)==3: present=present[1:]
        values[key]=int(round(sum(present)/len(present)))
    return values


def numeric(entries, schema, *, palette=False, legacy=False):
    """Finite float/int fields only. Ignore identifiers, strings and arbitrary JSON."""
    values={}
    if not isinstance(entries,list):return values
    if not palette and not any(isinstance(e,dict) and e.get("pf") in (100013,100016) for e in entries):
        entries=entries+[{**e,"pf":current} for e in entries if isinstance(e,dict) and type(e.get("pf")) is int
                         for current in DRAPE_COMPAT.get(e["pf"],())]
    for entry in entries:
        if not isinstance(entry,dict): continue
        k=entry.get("pf")
        if type(k) is not int or str(k) not in schema or (k in PALETTE_FLAGS)!=palette:continue
        raw=entry.get("fe",entry.get("ie"))
        if type(raw) not in (int,float) or abs(raw)>10000 or not math.isfinite(raw): continue
        lo,hi,default=schema[str(k)]
        if k in (80001,90132):
            if type(raw) is int and 1<=raw<=(8 if k==80001 else 13):values[k]=raw
            continue
        if legacy and k in (8031,8032):lo,hi,default=0,100,0
        relative=palette and entry.get("dt")==2
        if relative:
            # dt=2 stores offsets from the base look. With no available base,
            # translate the signed difference from the neutral UI control.
            if not -1<=raw<=1 or abs(raw)<1e-7:continue
            scalar=(50 if k in (91151,90063,91108) else 0)+(hi-lo)*raw
            if k in WHEEL_FLAGS.values():scalar%=360
        else:
            if not 0<=raw<=1: continue
            if k not in MODIFIER_FLAGS and abs(default-raw)<.00001:continue
            scalar=lo+(hi-lo)*raw
        value=max(lo,min(hi,round(round(scalar,5))))
        if k in (90013,100010,100011,90035,90046,21056,44634,30018,21052,90038):value*=100
        if value or k in MODIFIER_FLAGS or k in (91151,90063,91108) or 8201<=k<=8207 or 91000<=k<=91002:values[k]=int(value)
    return values



def read_schema():
    schema=json.loads(Path(__file__).with_name("flags.json").read_text("utf8"))
    for flag in (30018,21052,90038):schema.setdefault(str(flag),[0,1,0])
    for flag in (90061,21013,21012,21044):schema.setdefault(str(flag),[0,100,1])
    schema.setdefault("21048",[-100,100,.5])
    return schema


def tone_params(block,schema):
    if not isinstance(block,dict) or not block.get("Visible",True):return {}
    entries=block.get("Params")
    f=numeric(entries,schema,palette=True)
    result={key:f[k] for key,k in BASIC_FLAGS.items() if k in f}
    for item in entries if isinstance(entries,list) else []:
        if not isinstance(item,dict) or item.get("fe")!=1:continue
        if item.get("pf")==21072:result["awb"]=100
        if item.get("pf")==21073:result["autoExposure"]=100
    hsl={}
    for i in range(8):
        triplet=[f.get(91170+i*3+j,0) for j in range(3)]
        if any(triplet):hsl[str(i)]=triplet
    if hsl:result["hsl"]=hsl
    curve={str(i):f[k] for i,k in enumerate(CURVE_FLAGS) if k in f}
    if curve:result["paramCurve"]=curve
    if any(91000+i in f for i in range(3)):
        stops=[f.get(91000+i,25*(i+1)) for i in range(3)]
        if 0<stops[0]<stops[1]<stops[2]<100:result["curveRanges"]=stops
    inks={}
    for i in range(9):
        ink={k:f[30098+i*4+j] for j,k in enumerate("cmyk") if 30098+i*4+j in f}
        if ink:inks[str(i)]=ink
    if inks:result["selective"]=inks
    calibration={}
    for i,ch in enumerate("rgb"):
        primary={v:f[90073+2*i+j] for j,v in enumerate("hs") if 90073+2*i+j in f}
        if primary:calibration[ch]=primary
    if calibration:result["calibration"]=calibration
    grade={key:f[k] for k,key in ((91150,"balance"),(91151,"blend")) if k in f}
    for zone,k in WHEEL_FLAGS.items():
        controls={v:f[k+i] for i,v in enumerate("hsl") if k+i in f}
        if controls:grade[zone]=controls
    if grade:result["grade"]=grade
    curves={}
    for key,v in look_cache.numeric_block(block,set(),True).items():
        if key.startswith("+"):v=look_cache.curve_points([0,0,255,255],v,1.)
        if look_cache.edited_curve(v):
            curves[look_cache.POINTS[int(key.lstrip("+"))]]=[list(pair) for pair in zip(v[::2],v[1::2])]
    if curves:result["curves"]=curves
    if "warmth" in result or "tint" in result:
        for row in entries:
            if isinstance(row,dict) and row.get("pf")==3009:
                mode=row.get("ie")
                if type(mode) is int and 0<=mode<=8:result["wbType"]=mode
    return result


MASK_TYPES={1,2,3,5,6,11,13,15,101,102,104,109,905,910,911}


def layer_blocks(layers):
    """Recognised semantic selections only. Keep order, repeated masks and
    compound areas. Never keep names, identifiers, brush coordinates or boxes.
    """
    if not isinstance(layers,list):return
    for index,layer in enumerate(layers[:64]):
        if (not isinstance(layer,dict) or layer.get("IsDelete")
                or not layer.get("Visible",True)):continue
        masks=layer.get("Masks")
        if not isinstance(masks,list) or not 1<=len(masks)<=12:continue
        parts=[]
        for mask in masks:
            if not isinstance(mask,dict) or not mask.get("Visible",True):break
            name=mask.get("MaskName")
            code=mask.get("PType")
            if name=="Add_MainBody" and code in (None,15):code=15
            elif name=="Add_Background" and code in (None,109):code=109
            elif (type(code) is not int or code not in MASK_TYPES or
                  name not in (f"Add_MainBodySubjects_{code}",f"Add_BackgroundSubjects_{code}")):break
            if len(masks)==1 and not mask.get("IsAdd",True):break
            if mask.get("Invert"):
                if code not in (15,109):break
                code=124-code
            parts.append(code if mask.get("IsAdd",True) else -code)
        if len(parts)!=len(masks) or parts[0]<0:continue
        block=layer.get("StrParams")
        if isinstance(block,str):
            if len(block)>1_000_000:continue
            try:block=json.loads(block)
            except (ValueError,RecursionError):continue
        if not isinstance(block,dict) or not block.get("Visible",True):continue
        zone="subject" if parts==[15] else "background" if parts==[109] else None
        yield (index,zone,parts,layer.get("IsAILook"),block)


def split_layers(layers,schema):
    records=list(layer_blocks(layers))
    # An explicit AI pair takes precedence over other masks of the same region.
    primary={}
    for position,zone,_,ai,_ in records:
        if zone and (zone not in primary or ai is True):primary[zone]=position
    zones,raw,extra,standalone={},{},[],[]
    for position,zone,parts,ai,block in records:
        params=tone_params(block,schema)
        if zone and primary[zone]==position:
            zones[zone]=params
            # A user-created mask may still store signed deltas to the AI
            # base. IsAILook identifies the mask's origin, not its encoding.
            normalized=look_cache.numeric_block(block,PALETTE_FLAGS,True)
            if ai is False:standalone.append(zone)
            if ai is not False or any(k.startswith("+") for k in normalized):
                raw[zone]=normalized
        else:
            extra.append({"parts":parts,"order":position,"params":params})
    result={}
    if any(zones.values()) or extra:result["toneZones"]=zones
    if extra:
        result["toneLayers"]=extra
        result["zoneOrder"]=primary
    if standalone:result["fixedZones"]={k:1 for k in standalone}
    return result,raw


def tone_zones(layers,schema,raw=False):
    values,offsets=split_layers(layers,schema)
    return offsets if raw else values.get("toneZones",{})


def common_block(palette):
    block=palette.get("Common")
    if isinstance(block,dict):return block
    # Palette 2.4 uses a per-channel index for H/S/L and stores the full
    # colour block under Params.COMMON. A white-balance sentinel of -1 is unset.
    legacy=palette.get("Params")
    if not isinstance(legacy,dict) or not isinstance(legacy.get("COMMON"),list):return {}
    result=[]
    for entry in legacy["COMMON"][:1000]:
        if not isinstance(entry,dict):continue
        flag=entry.get("pf")
        if flag in (3011,3012,3013):
            i=entry.get("ie")
            if type(i) is not int or not 0<=i<=7:continue
            entry={**entry,"pf":91170+3*i+(flag-3011)}
        result.append(entry)
    return {"Params":result}


def color_offsets(palette,schema):
    block=common_block(palette)
    common=look_cache.numeric_block(block,PALETTE_FLAGS,True)
    if any(isinstance(r,dict) and r.get("pf")==3009 and r.get("ie")==0
           for r in (block.get("Params") or [])):
        # As-shot WB is a real override even when both offsets are absent.
        for k in ("3007","3008"):
            if "+"+k not in common:common.setdefault(k,.5)
    return {"all":common,**tone_zones(palette.get("Local"),schema,True)}


def palette_params(palette, schema, post=False):
    if not isinstance(palette,dict) or palette.get("IsNoneEffect"):return {}
    result=tone_params(common_block(palette),schema)
    # The legacy editor stored its inactive grain defaults. The active
    # renderer drops the pair when upgrading a preset with zero grain.
    if (palette.get("Version") in ("2.4.0","4.1.1") and not result.get("grain")
        and (result.get("grainSize"),result.get("grainSharp"))==(30,50)):
        del result["grainSize"],result["grainSharp"]
    if post:
        return {"post"+k.capitalize():max(-300,min(300,v)) for k,v in result.items()
                if k in ("exposure","contrast","warmth","tint","saturation")}
    result.update(explicit_filter(palette))
    result.update(split_layers(palette.get("Local"),schema)[0])
    result.update(palette_params(palette.get("AfterEffect"),schema,True))
    return result


def explicit_filter(palette):
    """Only an explicit FT selection and positive amount can activate a filter.
    A camera profile, an AI look or an external LUT reference is not an FT id.
    """
    block=common_block(palette)
    if not block.get("Visible",True):return {}
    rows=block.get("Params")
    if not isinstance(rows,list):return {}
    codes=[r.get("se") for r in rows if isinstance(r,dict) and r.get("pf")==90098]
    amounts=[r.get("fe") for r in rows if isinstance(r,dict) and r.get("pf")==300]
    if len(codes)!=1 or len(amounts)!=1 or not isinstance(codes[0],str):return {}
    strength=amounts[0]
    if type(strength) not in (float,int) or not 0<strength<=1:return {}
    match=re.fullmatch(r"(?:FT([0-9]{1,5})|Filters/FT([0-9]{8}))",codes[0],re.I)
    if not match or round(strength*100)<1:return {}
    import film
    code="ft"+str(int(match.group(1) or match.group(2)))
    return {"style":code,"strength":round(strength*100)} if code in film.library() else {}


def enabled_settings(flags, mapping, code=None):
    settings=linked(flags,mapping)
    if mapping is PERSON_FLAGS:
        for name,flag in COMPAT_FLAGS.items():
            if name not in settings and flag in flags:settings[name]=flags[flag]
    for parent,children in CHILDREN.items():
        if parent not in mapping:continue
        if not settings.get(parent) and not settings.get(parent+"Right"):
            for key in children:
                settings.pop(key,None)
                settings.pop(key+"Right",None)
        elif mapping is SCENE_FLAGS:
            for child in children:settings.setdefault(child,0 if child=="bgLevel" else 100)
        elif parent in ("faceFrequency","bodyFrequency"):
            settings.setdefault(children[0],{"PT_M":20,"PT_C":0}.get(code,10))
    return settings


def clean_profiles(beauty,schema):
    if not isinstance(beauty,dict) or beauty.get("IsNoneEffect"):return {}
    src=beauty.get("Params")
    if not isinstance(src,dict):return {}
    people,scene={},{}
    version=str(beauty.get("Version",""))
    legacy=version.startswith("3.")
    old_neck=legacy or version.startswith("4.0.")
    for code,name in GROUPS.items():
        entries=src.get(code,src.get("PT_O") if code=="PT_O_M" else None)
        f=numeric(entries,schema,legacy=old_neck)
        if isinstance(entries,list):
            # Older presets have one 0..1 leg master (402) and two 0..1
            # multipliers. On application, 0.4 × 1 becomes 0.70 on both
            # centred sliders, i.e. +40. A zero master must stay neutral.
            raw={x["pf"]:x.get("fe") for x in entries if isinstance(x,dict)
                 and type(x.get("pf")) is int and x["pf"] in (402,30074,30075)}
            if 402 in raw:
                for k in (30074,30075):
                    f.pop(k,None)
                    factors=(raw[402],raw.get(k,1))
                    if all(type(v) in (float,int) and 0<=v<=1 for v in factors):
                        value=round(round(100*factors[0]*factors[1],5))
                        if value:f[k]=value
        face={**enabled_settings(f,PERSON_FLAGS,code),**enabled_settings(f,GLOBAL_FLAGS,code)}
        if not face.get("hairDye"):face.pop("hairDyeAmount",None)
        if not face.get("skinTone"):face.pop("skinAmount",None)
        if legacy:
            # Older files omit the default children supplied on application.
            for parent in ("repair","doubleChin"):
                if not face.get(parent):continue
                for child in CHILDREN[parent]:
                    lo,hi,default=schema[str(PERSON_FLAGS[child][0])]
                    if default>0:face.setdefault(child,round(lo+(hi-lo)*default))
        # Pre-child 3.5 files are migrated at 1.4x (40→56, 50→70,
        # 60→84, 75→100) in all matched application records.
        if version=="3.5.0" and face.get("doubleChin") and 30188 not in f:
            face["doubleChin"]=min(100,round(face["doubleChin"]*1.4))
        if face or isinstance(entries,list) and any(isinstance(x,dict) and x.get("pf")==0 for x in entries):
            people[name]=face
        if not scene:scene=enabled_settings(f,SCENE_FLAGS)
    flags=numeric(src.get("COMMON"),schema,legacy=old_neck)
    common={**enabled_settings(flags,GLOBAL_FLAGS),**enabled_settings(flags,SCENE_FLAGS)}
    if not people:return {**scene,**common}
    # Body, hair and anatomy controls can differ by person just like face
    # settings. Only COMMON entries belong to the entire photograph.
    for fields in people.values():
        for right,key in RIGHT_SIDE.items():
            if key in GLOBAL_FLAGS and key in common and right not in common:
                fields.pop(right,None)
        fields.update({k:v for k,v in common.items() if RIGHT_SIDE.get(k,k) in GLOBAL_FLAGS})
    default=people.get("女",next(iter(people.values())))
    # Restore different numeric values even when a field is absent in a less intense group.
    def value(row,key):
        if key in row:return row[key]
        if key in RIGHT_SIDE:return value(row,RIGHT_SIDE[key])
        flag=SLIDER_FLAGS[key][0]
        if flag not in MODIFIER_FLAGS:return 0
        lo,hi,initial=schema[str(flag)]
        return round(lo+(hi-lo)*initial)
    profiles={label:{key:value(fields,key) for key in fields.keys()|default.keys()
                     if value(fields,key)!=value(default,key)} for label,fields in people.items()}
    # If the left value changes while the inherited right value stays the
    # same, keep that right value explicit. A lone primary denotes a link.
    for label,diff in profiles.items():
        for right,key in RIGHT_SIDE.items():
            if key in diff and value(people[label],right)!=diff[key]:
                diff[right]=value(people[label],right)
    profiles={k:v for k,v in profiles.items() if v}
    return {**default,**scene,**common,**({"profiles":profiles} if profiles else {})}


def translate(beauty,palette,schema=None):
    schema=schema or read_schema()
    return {**clean_profiles(beauty,schema),**palette_params(palette,schema)}


def local_rows():
    """Look at the two adjustment columns only. No file names, thumbnails, logs or IDs."""
    root=Path(os.environ.get("APPDATA","."))/"PixCake-qt_pro"/"db"
    for file in sorted(root.glob("user_*/project_*/project.db")):
        if file.is_symlink() or not file.resolve().is_relative_to(root.resolve()):continue
        try:
            with read_database(file) as conn:
                query="""SELECT beautifyCfg,paletteCfg FROM presets_config_detail
                           WHERE (beautifyCfg IS NULL OR length(beautifyCfg)<2000000)
                             AND (paletteCfg IS NULL OR length(paletteCfg)<2000000)
                           LIMIT 1500"""
                for beauty,palette in conn.execute(query):
                    try:
                        yield (json.loads(beauty or "{}"),json.loads(palette or "{}"))
                    except (ValueError,TypeError,UnicodeError,RecursionError):continue
        except sqlite3.Error:continue


def workspace_folder(folder):
    if not folder:return
    root=Path(folder).resolve()
    # A picker may point at the installation or its adjacent settings directory.
    name=".PixCake-qt_pro Workspace"
    candidates=[root/name,root.parent/name] if (root/"pixcake.exe").is_file() else [root/name]
    if root.name==name:candidates.insert(0,root)
    if root.name=="preset" and root.parent.name==name:candidates.insert(0,root.parent)
    for workspace in candidates:
        source=workspace/"preset"
        if source.is_dir() and not source.is_symlink() and source.resolve()==source:return source


CATALOG={r["name"]:r for rows in metadata().values() for r in rows}
KNOWN_LABELS=set(CATALOG)
STUDY_EDITION=bool(CATALOG) and all(row.get("study") for row in CATALOG.values())
LOOK_GROUPS=json.loads(Path(__file__).with_name("look_catalog.json").read_text("utf8"))
LOOK_NAMES={str(row["lookNo"]):row["name"] for rows in LOOK_GROUPS.values()
            for row in rows if "lookNo" in row}


def manual_looks(styles,doc=None):
    """The style picker has independent defaults, separate from photo presets."""
    by_id={r["lookNo"]:r for r in styles}
    for group,rows in LOOK_GROUPS.items():
        for row in rows:
            camera=row.get("cameraNo")
            if camera:
                # 12-14 are local keys for three named profiles. They are
                # deliberately not accepted as numeric camera ids on import.
                params={"cameraLook":camera,"cameraAmount":100}
                params.update({k:row[k] for k in ("awb","autoExposure") if k in row})
                yield {"key":f"camera-{camera}","name":row["name"],"group":group,
                       "cameraNo":camera,"params":profiles.controls(params,doc)}
            elif row["lookNo"] in by_id:
                yield {**by_id[row["lookNo"]],"group":group}


def operation_names():
    """Use the exact built-in name and preset link of a preset-click operation.
    No photo paths, face data, arbitrary names or original IDs leave this lookup.
    """
    root=Path(os.environ.get("APPDATA","."))/"PixCake-qt_pro"/"db"
    hits={}
    allowed=sorted(KNOWN_LABELS)
    slots=",".join("?"*len(allowed))
    for file in sorted(root.glob("user_*/project_*/project.db")):
        if file.is_symlink() or not file.resolve().is_relative_to(root.resolve()):continue
        try:
            with read_database(file) as conn:
                for table in ("thumb_opt_record","thumb_opt_record_bak"):
                    query=f"""SELECT DISTINCT json_extract(optJson,'$.lastPresetSuitId'),
                                      json_extract(optJson,'$.lab2Name') FROM {table}
                               WHERE length(optJson)<32768 AND json_valid(optJson)
                               AND json_extract(optJson,'$.labName')='预设'
                               AND json_extract(optJson,'$.lab2Name') IN ({slots}) LIMIT 500"""
                    try:
                        for code,label in conn.execute(query,allowed):
                            if str(code).isdecimal() and label in KNOWN_LABELS:
                                hits.setdefault((file.parent.parent.name,"preset_"+str(code)),set()).add(label)
                    except sqlite3.Error:continue
        except sqlite3.Error:continue
    return {k:next(iter(v)) for k,v in hits.items() if len(v)==1}


def known_names():
    """A label can be shown only if both relative paths match the same known preset."""
    root=Path(os.environ.get("APPDATA","."))/"PixCake-qt_pro"/"db"
    labels={}
    for pattern in ("user_*/db/user-base.db","user_*/db/personal/user-base.db"):
        for file in root.glob(pattern):
            if file.is_symlink() or not file.resolve().is_relative_to(root.resolve()):continue
            try:
                with read_database(file) as conn:
                    query="""SELECT name,beautifyCfgPath,palettePath FROM presets_suit
                             WHERE sourceType=1 AND classifyType=1 AND length(palettePath) BETWEEN 6 AND 512
                             AND length(beautifyCfgPath) BETWEEN 6 AND 512 LIMIT 100"""
                    for name,a,b in conn.execute(query):
                        if name in KNOWN_LABELS and isinstance(a,str) and isinstance(b,str):labels[Path(a),Path(b)]=name
            except sqlite3.Error:continue
    return labels


def workspace_rows(source):
    if not source:return
    labels=known_names()
    names=operation_names()
    def read(path):
        if path.is_symlink() or not path.is_file() or not (0<path.stat().st_size<=2_000_000):return {}
        if path.resolve()!=path or not path.is_relative_to(source):return {}
        try:return json.loads(path.read_bytes())
        except (OSError,ValueError,RecursionError):return {}
    for folder in sorted(source.glob("user_*/preset_*"))[:1500]:
        try:
            if not folder.is_dir() or folder.is_symlink() or folder.resolve()!=folder:continue
            beauty=[f for f in folder.glob("*.json") if f.stem.isdecimal()]
            tone=[f for f in folder.glob("rpt_*") if f.name[4:].isdecimal()]
            if len(beauty)!=1 or len(tone)!=1:continue
            key=tuple(f.relative_to(source.parent) for f in (beauty[0],tone[0]))
            label=labels.get(key)
            recorded=names.get((folder.parent.name,folder.name))
            name=label or recorded
            if label and recorded and label!=recorded:name=None
            yield read(beauty[0]),read(tone[0]),name
        except OSError:continue


def retained_controls(beauty,name):
    """Fields missing from older files that persisted in the next operation.

    Limit this to transitions observed for these formats. Explicit zero in
    any group is an actual setting and must never be treated as an omission.
    """
    if not isinstance(beauty,dict) or not name:return []
    version=beauty.get("Version")
    if version in ("4.1.0","4.0.0"):
        candidates=("footVeins","sweat")
    elif version=="3.9.2":
        # A 3.9.2 camera recipe omits both fields. In full histories their
        # values (including per-person zeroes) follow the preceding photo
        # adjustments. Do not turn them into settings of the camera recipe.
        candidates=("footVeins","sweat","chestLift","crownTop")
    elif version in ("3.5.0","3.7.1"):
        # Verified across switches from modern to legacy presets. A 3.7
        # preset can contain frown and marionette but still omit the others.
        candidates=("footVeins","sweat","cheekLines","noseLines","smileLines","frown","marionette","stain","bgEnhance")
    else:return []
    if CATALOG.get(name,{}).get("tag")==1:
        candidates=tuple(k for k in candidates if k not in SCENE_FLAGS)
    groups=beauty.get("Params")
    if not isinstance(groups,dict):return []
    flags={e["pf"] for code,items in groups.items() if code in (*GROUPS,"COMMON") and isinstance(items,list)
           for e in items if isinstance(e,dict) and type(e.get("pf")) is int}
    return [k for k in candidates if not flags.intersection(SLIDER_FLAGS[k])] if flags else []


def recipe(beauty,palette,name,schema):
    """One translation path for bundled recipes, disk cache and matched operations."""
    portrait=clean_profiles(beauty,schema)
    if not isinstance(palette,dict):palette={}
    meta=CATALOG.get(name,{})
    tag=meta.get("tag")
    extra={"tag":tag} if tag in (1,2,4) else {}
    retain=retained_controls(beauty,name)
    if retain:extra["retain"]=retain
    # Some operations contain ALL the channels of the preceding edit.
    # Never infer a preset's scope from those values.
    if tag==1:return {**extra,"params":portrait}
    params={} if tag==2 else portrait
    if palette.get("IsNoneEffect"):
        return {**extra,"params":params,"clearColor":True}
    params.update(palette_params(palette,schema))
    ai=palette.get("AILook")
    camera=palette.get("CameraLook")
    if tag!=2 and isinstance(ai,dict) and re.fullmatch("[1-9][0-9]{0,2}",str(ai.get("Id"))):
        number=int(ai["Id"])
        level=look_cache.amount(ai)
        extra.update(look="AI Look",lookNo=number,lookAmount=level,offsets=color_offsets(palette,schema))
        params.update(aiLook=number,aiAmount=level)
    elif tag!=2 and isinstance(camera,dict) and re.fullmatch(r"CS000(?:0[1-79]|1[01])",str(camera.get("Id"))):
        number=int(camera["Id"][2:])
        level=look_cache.amount(camera)
        extra.update(look="Camera Look",cameraNo=number,lookAmount=level)
        params.update(cameraLook=number,cameraAmount=level)
    elif tag in (2,4):
        # In legacy colour presets, mode 8 plus *both* unset WB channels
        # leaves the current look's WB in place. Mode 0 explicitly resets it.
        entries=common_block(palette).get("Params")
        if isinstance(entries,list):
            wb=[e for e in entries if isinstance(e,dict) and e.get("pf") in (3007,3008,3009)]
            if (len(wb)==3 and {e["pf"] for e in wb}=={3007,3008,3009} and
                    all(e.get("ie")==8 if e["pf"]==3009 else e.get("fe")==-1 for e in wb)):
                extra["inheritWB"]=True
    return {"params":params,**extra}


def scan(source=None):
    from itertools import chain
    import hashlib
    schema=read_schema()
    tables=look_cache.collect(source.parent,PALETTE_FLAGS) if source else {}
    result={}
    seen=unavailable=pairs=0
    db_rows=((b,p,None,False) for b,p in local_rows())
    file_rows=((b,p,n,True) for b,p,n in workspace_rows(source))
    for beauty,palette,name,from_file in chain(file_rows,db_rows):
        if from_file:pairs+=1
        seen+=1
        row=recipe(beauty,palette,name,schema)
        if row.get("look"):unavailable+=1
        if not row["params"]:continue
        stamp=json.dumps([name,row],ensure_ascii=False,sort_keys=True,allow_nan=False)
        if stamp in result:continue
        entry={**row,"key":hashlib.sha256(stamp.encode()).hexdigest()[:16]}
        if name:entry.update(verified=[name],name=name)
        else:entry["name"]="本机参数 "+str(len(result)+1)
        result[stamp]=entry
        if len(result)>=160:break
    library=list(result.values())
    return {"version":LOCAL_VERSION,"presets":library,"scanned":seen,"aiRefs":unavailable,
            "pairs":pairs,"toneTables":tables,"zoned":sum("toneZones" in r["params"] for r in library)}


def local_file():
    profile=Path(os.environ.get("SNOW_PROFILE") or Path(os.environ.get("LOCALAPPDATA","."))/"SnowRetouch")
    return profile/"local-numeric-presets.json"


def read_local():
    if STUDY_EDITION:return {"presets":[],"scanned":0,"aiRefs":0}
    path=local_file()
    if path.is_file() and path.stat().st_size<24_000_000:
        try:
            result=json.loads(path.read_text("utf8"))
            if isinstance(result,dict) and isinstance(result.get("presets"),list):return result
        except (OSError,ValueError,RecursionError):pass
    return {"presets":[],"scanned":0,"aiRefs":0}


def saved_source():
    if STUDY_EDITION:return None
    settings=local_file().with_name("numeric-source.json")
    try:
        last=os.environ.get("SNOW_PIXCAKE") or json.loads(settings.read_text("utf8")).get("source")
        if isinstance(last,str):return workspace_folder(last)
    except (ValueError,OSError,AttributeError,RecursionError):pass


def refresh_local(folder=None):
    if STUDY_EDITION:return read_local()
    settings=local_file().with_name("numeric-source.json")
    source=None
    if folder:
        source=workspace_folder(folder)
        if not source:raise ValueError("这个目录下未找到预设缓存，请选择像素蛋糕安装目录或工作区目录")
    else:
        source=saved_source()
    values=scan(source)
    if values["presets"] or values["toneTables"]:
        path=local_file()
        path.parent.mkdir(parents=True,exist_ok=True)
        tmp=path.with_suffix(".tmp")
        tmp.write_text(json.dumps(values,ensure_ascii=False,sort_keys=True),"utf8")
        tmp.replace(path)
        if folder and (values["pairs"] or values["toneTables"]):
            settings.write_text(json.dumps({"source":str(source.parent)},ensure_ascii=False),"utf8")
    return values

def bundled():
    """Fallback contains numeric built-in settings and aggregate medians only."""
    root=Path(__file__).parent
    rows=json.loads((root/"preset_fixed.json").read_text("utf8"))
    data=json.loads((root/"look_medians.json").read_text("utf8"))
    return ([{**r,"key":"builtin-"+n,"name":n,"verified":[n],"builtin":True}
             for n,r in rows.items() if n in CATALOG],data)


def applied_entries(rows,records,schema):
    """Use a photo's recorded values only in the channels of the preset.
    A previous AI or camera style in a snapshot is not part of the recipe.
    """
    output=[]
    for row in rows:
        names=row.get("verified",[])
        if len(names)!=1 or names[0] not in records:
            output.append(row)
            continue
        n=names[0]
        beauty,palette=records[n]
        tag=CATALOG[n]["tag"]
        if tag==2:
            # Applying a colour preset preserves the current retouch and base
            # style. A complete undo entry therefore cannot be used verbatim.
            output.append(row)
            continue
        applied=recipe(beauty,palette,n,schema)
        # A project operation is a complete snapshot. Strip controls inherited
        # from the last operation so they cannot become fixed recipe settings.
        for key in row.get("retain",()):
            applied["params"].pop(key,None)
            for group in applied["params"].get("profiles",{}).values():group.pop(key,None)
        if "profiles" in applied["params"]:
            cleaned={k:v for k,v in applied["params"]["profiles"].items() if v}
            if cleaned:applied["params"]["profiles"]=cleaned
            else:applied["params"].pop("profiles")
        if tag==1:
            # The previous scene may still be present in a full undo entry.
            for key in SCENE_FLAGS:applied["params"].pop(key,None)
        portrait={k:v for k,v in applied["params"].items() if k in SLIDER_FLAGS or k=="profiles"}
        if not portrait:
            output.append(row)
            continue
        original=row["params"]
        if (tag==1 or row.get("clearColor") or
            any(row.get(k)!=applied.get(k) for k in ("lookNo","cameraNo","lookAmount")) or
            any(original.get(k)!=applied["params"].get(k) for k in ("style","strength"))):
            fixed={k:v for k,v in original.items() if k not in SLIDER_FLAGS and k!="profiles"}
            output.append({**row,"params":{**fixed,**portrait},"recordPortrait":True})
            continue
        output.append({**row,**applied,"record":True})
    return output


def resolve_local(values,doc=None,*,selected=None,include_catalog=False,only=None):
    """Resolve only the open photo. A median is never marked as an exact match."""
    tables=values.get("toneTables") or {}
    styles=tables.get("styles") or {}
    result={k:v for k,v in values.items() if k not in ("toneTables","presets")}
    schema=read_schema()
    rows=values.get("presets",[])
    medians={}
    if include_catalog:
        fixed,medians=bundled()
        # Older caches used different filter/scope mapping and incomplete
        # per-person controls. They cannot override a verified recipe.
        available={}
        if values.get("version")==LOCAL_VERSION:
            for row in rows:
                labels=row.get("verified",[])
                if len(labels)==1 and labels[0] in CATALOG:
                    name=labels[0]
                    if name in available and available[name]!=row:available[name]=None
                    else:available[name]=row
        rows=[available.get(row["name"]) or row for row in fixed]
        names={row["name"] for row in rows}
        rows.extend(r for n,r in available.items() if r and n not in names)
        result["readCount"]=sum(r is not None for r in available.values())
    labels=KNOWN_LABELS
    if only is not None:
        labels={only} if only in KNOWN_LABELS else set()
        rows=[r for r in rows if r.get("name") in labels]
    source=saved_source()
    person_hints=[] if include_catalog and only is None else None
    matched,records=look_cache.current_data(source.parent,doc.path,PALETTE_FLAGS,labels,
                                           hints=person_hints) if source and doc else ({},{})
    if records:rows=applied_entries(rows,records,schema)
    bands={}
    if include_catalog and doc is not None and medians.keys()-(styles.keys()|matched.keys()):
        bands=json.loads(Path(__file__).with_name("look_bands.json").read_text("utf8"))
    required=(styles.keys()|bands.keys())-matched.keys()
    if only is not None:
        requested={str(r.get("lookNo")) for r in rows}
        if only.startswith("ai-"):requested.add(only[3:])
        required &= requested
    hints=look_cache.picture_hints(doc) if required and selected is None else {}
    estimates={}
    base_zones={}
    def fill(row):
        if row.get("cameraNo"):
            return {**row,"params":profiles.controls(row["params"],doc),"cameraMetered":bool(doc)}
        number=str(row.get("lookNo",0))
        variants=styles.get(number,[])
        if number not in matched and not variants and number not in medians:
            return {k:v for k,v in row.items() if k!="offsets"}
        if number not in estimates:
            if selected==-2 and number in medians:
                base,method=medians[number],"median"
            elif selected is not None and 0<=selected<len(variants):
                base,method=variants[selected],"sample"
            elif number in matched:
                base,method=matched[number],"matched"
            elif variants:
                base=look_cache.estimate(variants,hints,schema,number)
                method="estimated" if hints and len(variants)>1 else "median"
            elif hints and bands.get(number):
                base=look_cache.from_bands(medians[number],bands[number],hints,number)
                method="aggregate"
            else:base,method=medians[number],"median"
            estimates[number]=(base,method)
        base,method=estimates[number]
        raw=row["params"]
        fixed={k:v for k,v in raw.items()
               if k in SLIDER_FLAGS or k in ("profiles","style","strength","toneLayers","fixedZones",
                 "zoneOrder","autoExposure","awb") or k.startswith("post")}
        level=row.get("lookAmount",100)
        fixed.update(aiLook=int(number),aiAmount=level)
        def resolve(level):
            part=look_cache.merged(base,row.get("offsets") or {},level,schema,tone_params)
            for zone in raw.get("fixedZones",{}):
                original=raw.get("toneZones",{}).get(zone,{})
                zones=part.setdefault("toneZones",{})
                if not (row.get("offsets") or {}).get(zone):
                    zones[zone]=original
            if "wbType" in raw:part["wbType"]=raw["wbType"]
            return part
        effective=resolve(level)
        # The strength slider can re-evaluate the measured look independent
        # of portrait controls. Keep the actual applied stop for exact return.
        fixed["aiRange"]={"low":resolve(0),"high":resolve(200),"origin":effective,"level":level}
        if number not in base_zones:
            base_zones[number]=look_cache.merged(base,{},100,schema,tone_params).get("toneZones",{})
        fixed["aiRange"]["baseZones"]=base_zones[number]
        motion=look_cache.motion(base,row.get("offsets") or {},schema)
        if motion:
            if "wbType" in raw:motion["wbType"]=raw["wbType"]
            fixed["aiRange"]["motion"]=motion
        if row.get("name") in CATALOG:
            fixed["aiRange"]["recipe"]=row["name"]
        elif row.get("key")=="ai-"+number:
            fixed["aiRange"]["recipe"]=row["key"]
        out={k:v for k,v in row.items() if k not in ("offsets","params")}
        out.update(params={**fixed,**effective},basis=method,samples=len(variants))
        if method=="sample":out["sampleIndex"]=selected+1
        if row.get("offsets"):out["adjustment"]={k:v for k,v in raw.items() if k not in fixed}
        return out
    rows=[fill(row) for row in rows]
    if doc is not None and person_hints:
        doc.analyze()
        matched_groups=look_cache.match_profiles(doc.faces,person_hints)
        if matched_groups:
            # The mapping belongs only to this open file. It must not become
            # part of a shared recipe, an AI retarget request or saved presets.
            rows=[{**row,"sourceGroups":matched_groups}
                  if row.get("tag") in (1,4) and row.get("params",{}).get("profiles") else row
                  for row in rows]
    result["zoned"]=sum("toneZones" in r["params"] for r in rows)
    result["presets"]=rows
    numbers=styles.keys()|medians.keys()|matched.keys()
    if only is not None:numbers={n for n in numbers if "ai-"+n==only}
    if doc is not None and getattr(doc,"auto",None) and doc.auto.get("photo"):
        result["cameraAuto"]=doc.auto["photo"]
    result["styles"]=[fill({"look":"AI Look","lookNo":int(n),"lookAmount":100,
        "key":"ai-"+n,"name":LOOK_NAMES.get(n,f"AI 调色 {int(n):02d}"),"params":{}})
        for n in [k for k in LOOK_NAMES if k in numbers]+sorted(numbers-LOOK_NAMES.keys(),key=int)]
    result["samples"]=tables.get("unique",0)
    result["matched"]=bool(matched)
    return result
