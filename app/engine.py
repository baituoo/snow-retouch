"""One analysis per source. Preview and full-size export share the same pipeline."""
from pathlib import Path
import json
import cv2
import numpy as np

import color
import film
import brushes
import layers
import regions
import anatomy
import studio_background
from geometry import crop_rect, output_size, transform
from photos import decode, preview_url, write_result
from portrait import Face, FaceAlignment, KEYS, PAINT_KEYS, MODIFIERS, bounded_box, merge_face
from vision import analyze, fit, group_suggestion

DEFAULT = {
    "auto": 82, "repair": 86, "smooth": 42,
    "even": 48, "light": 25, "dodge": 43, "shine": 18, "depth": 17,
    "eyes": 36, "teeth": 40, "lips": 17, "body": 19, "bodyLight": 13, "sharp": 10
}


def rgb_histogram(image):
    """One counter per 8-bit code, from the rendered pixels before preview JPEG."""
    return [cv2.calcHist([image], [i], None, [256], [0, 256]).ravel().astype(np.int64).tolist()
            for i in range(3)]


class Document:
    def __init__(self, path, source=None):
        self.path = Path(path)
        self.modified = self.path.stat().st_mtime_ns
        self.image, self.alpha, self.size = source or decode(path, 2048)
        self.info = color.stats(self.image)
        self.faces = []
        self.masks = None
        self.auto = None
        self.matte = None
        self.sky = None
        self.parts = {}
        self.warp_key = self.warp = None
        # Keep the interactive and full proof stages separate. A slider
        # alternates the two resolutions without changing the portrait.
        self.scenes = {}
        self.portraits = {}
        self.clean_preview = None
        self.proof_faces = {}
        self.preset_masks = {}
        self.tiles={}

    def analyze(self):
        if self.masks is not None:
            return
        points, masks = analyze(self.image)
        seg = cv2.resize(masks[:, :, 2], self.image.shape[1::-1])
        faces = [Face(self.image, pts, seg) for pts in points]
        self.faces = faces
        self.masks = masks
        self.auto = color.analyze_tone(self.info, faces)

    def gallery(self):
        small = fit(self.image, 196)
        auto = color.analyze_tone(self.info, [])
        return {name: preview_url(color.grade(small.copy(), {"style": name}, self.info, auto), quality=88)
                for name in color.LOOKS}

    def remember_faces(self,faces):
        # A pending read can belong to the previous proof while the next
        # slider frame is rendering. Never use the most recent face blindly.
        if not faces:return ""
        name=faces.revision
        if name not in self.proof_faces and len(self.proof_faces)>=3:
            self.proof_faces.pop(next(iter(self.proof_faces)))
        self.proof_faces[name]=faces
        return name

    def selection_faces(self,revision,params=None,edge=1600):
        if not revision:return None
        if revision in self.proof_faces:return self.proof_faces[revision]
        if params is None:return None
        # Rehydrate the displayed pose if the document was evicted while
        # working on another photo. Do not recompute a preview for each click.
        self.analyze()
        _,faces=self.portrait(fit(self.image,min(2048,max(320,edge))),self.bind_profiles(params),True)
        self.remember_faces(faces)
        return faces

    def original_color(self,coords,faces=None):
        """Uncompressed source colour for a range, unaffected by any red overlay."""
        if faces:coords=faces.source_points([coords])[0]
        h,w=self.image.shape[:2]
        x,y=np.rint(np.clip(coords,0,1)*[w-1,h-1]).astype(int)
        patch=self.image[max(0,y-2):y+3,max(0,x-2):x+3]
        return np.rint(patch.mean(axis=(0,1))).astype(int).tolist()

    def mask_tiles(self, rows, stacks=None, faces=None):
        self.analyze()
        memo=self.preset_masks
        result={}
        for name,parts in list(rows.items())[:66]:
            if not isinstance(parts,list) or not parts:continue
            if name not in ("subject","background") and not (name.startswith("layer:") and name[6:].isdecimal()):continue
            field=regions.aligned(regions.preset_mask(self,parts,memo),faces)
            thumb=np.uint8(np.clip(fit(field,80)*255,0,255))
            result[name]=preview_url(cv2.cvtColor(thumb,cv2.COLOR_GRAY2RGB),quality=90)
        for name,stack in list((stacks or {}).items())[:128]:
            if not isinstance(stack,dict) or len(name)>64:continue
            field=regions.mask(self,stack,fit(self.image,640),faces)
            tile=np.uint8(np.clip(fit(field,86)*255,0,255))
            result[name]=preview_url(cv2.cvtColor(tile,cv2.COLOR_GRAY2RGB),quality=90)
        return result

    def film_tiles(self, ids):
        small=fit(self.image,164)
        auto=color.analyze_tone(self.info,[])
        result={}
        for style,strength in ids[:16]:
            if style not in film.library(): continue
            key=style,int(np.clip(strength,0,100))
            if key not in self.tiles:
                img=color.grade(small.copy(),{"style":style,"strength":key[1]},self.info,auto)
                self.tiles[key]=preview_url(img,quality=89)
            result[style]=self.tiles[key]
        return result

    def look_tiles(self, styles):
        """Preview each colour style on this photo, including the two AI masks."""
        self.analyze()
        small=fit(self.image,208)
        result=[]
        for row in styles:
            params=row["params"]
            values={k:v for k,v in params.items() if k!="aiRange"}
            key=row["key"],json.dumps(values,sort_keys=True)
            if key not in self.tiles:
                image=small.copy()
                regions.grade_zones(image,self,values)
                color.finish(image,values)
                self.tiles[key]=preview_url(image,quality=90)
            result.append({**row,"thumb":self.tiles[key]})
        return result

    def face_data(self):
        self.analyze()
        items = []
        for face in self.faces:
            x, y, r, b = bounded_box(face.points, face.w, face.h, 1.04)
            items.append({"thumb": preview_url(face.frame[y:b, x:r], 330, 91), "box": face.rect,
                          "group": group_suggestion(face)})
        return {"faces": items, "hasSubject": bool(np.mean(self.masks[:, :, 0] > .55) > .006),
                "exposure": round(self.auto["ev"], 2)}

    def region_at(self, coords,faces=None):
        self.analyze()
        if faces:coords=faces.source_points([coords])[0]
        return regions.region_at(self,coords)

    def area_mask(self, p, name, faces=None):
        """Resolve one editable target for both overlay and color-range preview."""
        if name.startswith("area:"):
            kind,_,who=name[5:].partition(":")
            if kind in regions.selections.SEMANTIC:
                return {},regions.aligned(regions.selections.selection(self,kind,int(who) if who.isdecimal() else -1),faces)
        if name in ("subject","background"):
            row=((p.get("toneZones") or {}).get(name) or {})
            if not row.get("selection"):return row,regions.aligned(regions.semantic(self,name),faces)
            return row,regions.mask(self,row["selection"],fit(self.image,1500),faces)
        kind,_,index=name.partition(":")
        if kind in ("local","layer","post") and index.isdecimal():
            collection=p.get({"local":"masks","post":"postMasks","layer":"toneLayers"}[kind]) or []
            if int(index)<len(collection):
                row=collection[int(index)]
                if kind in ("local","post"):return row,regions.mask(self,row,fit(self.image,1700),faces)
                values=row.get("params") or {}
                selection=values.get("selection")
                return values,(regions.mask(self,selection,fit(self.image,1500),faces) if selection
                               else regions.aligned(regions.preset_mask(self,row.get("parts",[])),faces))
        return {},np.zeros((1,1),np.float32)

    def technical_overlay(self, image, p, show, protect):
        if show=="skin":
            for i,face in enumerate(self.faces):
                label=(p.get("faceGroups") or {}).get(str(i))
                if p.get("selectedFace",-1) not in (-1,i):
                    continue
                if p.get("selectedGroup") and p["selectedGroup"]!=label:
                    continue
                hh,ww=image.shape[:2]
                x,y,r,b = [round(q*t) for q,t in zip(face.rect, [ww,hh,ww,hh])]
                area=image[y:b,x:r]
                if not area.size:
                    continue
                mask=cv2.resize(face.mask,(r-x,b-y))
                if protect is not None:
                    mask*=1-protect[y:b,x:r]/np.float32(255)
                regions.composite(area,np.array([49,240,180],np.float32),mask,.58,True)
        elif show=="protect":
            if protect is not None:
                regions.composite(image,np.array([60,186,255],np.float32),protect/np.float32(255),.55,True)
        else:
            mask=regions.semantic(self,show)
            if show in ("body","hair","hands","feet","neck","figure") and self.faces:
                active=p.get("selectedFace",-1)
                group=p.get("selectedGroup")
                groups=p.get("faceGroups") or {}
                if active!=-1 or group:
                    ids=[i for i in range(len(self.faces)) if active in (-1,i)
                         and (not group or groups.get(str(i))==group)]
                    if not ids:return image
                    if len(ids)<len(self.faces):
                        areas=anatomy.ownership(self)
                        weight=cv2.GaussianBlur(np.isin(areas,ids).astype(np.float32),(0,0),1.65)
                        mask=mask*regions.resized(weight,mask.shape[1::-1])
            regions.composite(image,np.array([49,240,180],np.float32),mask,.55,True)
        return image

    def portrait(self, source, p, cache):
        face_params = p.get("faces") or {}
        strokes = [s for s in p.get("strokes") or [] if s["mode"]=="protect"]
        scene_rows = regions.scene_inputs(self,p)
        scene_key = (source.shape, regions.scene_key(scene_rows,p), str(strokes))
        local_keys = (*KEYS,*PAINT_KEYS,*MODIFIERS, "faces","profiles","faceGroups")
        key = (scene_key,json.dumps({k:p.get(k) for k in local_keys}, sort_keys=True))
        if cache and key in self.portraits:
            image,faces=self.portraits[key]
            return image.copy(),faces
        faces=FaceAlignment()
        def save(store,key,image):
            if len(store)>=2:store.pop(next(iter(store)))
            store[key]=image.copy()
        protect = brushes.protection(source.shape,strokes)
        if cache and scene_key in self.scenes:
            image = self.scenes[scene_key].copy()
        else:
            image = source.copy() if cache else source
            regions.scene(image,self,p,protect,scene_rows)
            if cache:save(self.scenes,scene_key,image)
        for i, face in enumerate(self.faces):
            label = (p.get("faceGroups") or {}).get(str(i))
            group = (p.get("profiles") or {}).get(label, {})
            face.apply(image, merge_face(p,group,face_params.get(str(i), {})), protect,faces)
        if cache:
            if len(self.portraits)>=2:self.portraits.pop(next(iter(self.portraits)))
            self.portraits[key]=(image.copy(),faces)
        return image,faces

    @staticmethod
    def project_region(weights,source,grid,params):
        weights=regions.resized(weights,source.shape[1::-1])
        weights=transform(anatomy.deform(weights,grid),params)
        return np.clip(weights,0,1)

    def apply_post_masks(self,image,source,grid,params,faces):
        for i,row in enumerate((params.get("postMasks") or [])[:64]):
            if not row.get("active",True) or not row.get("opacity",100):
                continue
            values=color.post_values(row)
            if not values:
                continue
            _,mask=self.area_mask(params,f"post:{i}",faces)
            if not mask.any():
                continue
            weights=self.project_region(mask,source,grid,params)
            color.post_region(image,values,weights,self.info,self.auto)
            del weights

    def bind_profiles(self, params):
        """Resolve a batch transfer against this file, without changing saved labels."""
        if not params.get("matchFaceGroups") or not params.get("profiles"):
            return params
        groups=dict(params.get("faceGroups") or {})
        for i,face in enumerate(self.faces):
            # A stored empty string explicitly opts the person out.
            if str(i) in groups:continue
            label=group_suggestion(face)
            if label and params["profiles"].get(label):
                groups[str(i)]=label
        return {**params,"faceGroups":groups}

    def render(self, params, edge=1600, full=False, show=None, before=True, proof=None):
        self.analyze()
        params=self.bind_profiles(params)
        if full:
            source, alpha, _ = decode(self.path)
        else:
            source = fit(self.image, edge)
            alpha = fit(self.alpha, edge) if self.alpha is not None else None
        original = transform(source, params) if before and not full else None
        local_preview = isinstance(show,str) and (show.startswith(("local:","area:","layer:","post:")) or show in ("subject","background"))
        colors = isinstance(show,str) and (show=="colors" or show.startswith("colors:"))
        if show and not local_preview and not colors:
            # Texture, protection and clothing diagnostics stay on the editable input.
            image = self.technical_overlay(source.copy(),params,show,brushes.protection(source.shape,params.get("strokes") or []))
            grid = anatomy.field(self,params)
            image = transform(anatomy.deform(image,grid),params)
            if alpha is not None:alpha=transform(anatomy.deform(alpha,grid),params)
            return image,original,alpha

        # One clean proof is enough to toggle and hover between multiple
        # selections without regrading or tinting a previous red overlay.
        key=None
        if not full and not any(params.get(k) for k in ("cube","backImage","sky","layers")):
            key=(source.shape,json.dumps(params,separators=(",",":")))
        cached=self.clean_preview
        target=show[7:] if colors else None
        if key is not None and cached and cached[0]==key and (
            not colors or (cached[4] is not None and cached[4].target==target)):
            _,image,alpha,faces,probe=cached
            image=image.copy()
            if alpha is not None:alpha=alpha.copy()
        else:
            image,faces=self.portrait(source,params,not full)
            probe=regions.ColorRangePreview(target,image.shape) if colors else None
            regions.grade_zones(image,self,params,faces,probe)
            replaced=params.get("backOpacity",100) and any(params.get(k) for k in ("backTransparent","backImage","backdrop"))
            alpha=regions.replacements(image,self,params,faces,alpha)
            brushes.apply(image,params.get("strokes") or [])
            regions.locals_apply(image,self,params.get("masks"),faces=faces,probe=probe)
            if probe and target.startswith("area:"):
                # A new semantic target has no adjustment row yet.
                values,area=self.area_mask(params,target,faces)
                probe.measure(target,image,values,self.info,self.auto,area)
            grid=anatomy.field(self,params)
            image=transform(anatomy.deform(image,grid),params)
            if alpha is not None:
                alpha=transform(anatomy.deform(alpha if replaced else faces(alpha),grid),params)
            color.finish(image,params)
            color.post(image,params,self.info,self.auto)
            self.apply_post_masks(image,source,grid,params,faces)
            unify=params.get("unify")
            if unify and unify.get("data") and unify.get("amount"):
                scene=color.stats(image)
                color.grade(image,{"reference":unify["data"],"match":unify["amount"]},scene,
                            color.analyze_tone(scene,[]))
            image,alpha=layers.render(image,alpha,params.get("layers"))
            if key is not None and image.size<=16000000:
                self.clean_preview=(key,image.copy(),alpha.copy() if alpha is not None else None,faces,probe)
        if proof is not None:
            proof["faceRevision"]=self.remember_faces(faces)
            # Editing a selection while the red preview stays open can itself
            # change the grade. Measure this frame immediately before tinting.
            proof["hist"]=rgb_histogram(image)
        if local_preview or colors:
            # Project weights through exactly the same face, body, lens,
            # crop and rotation operations as the displayed photograph.
            grid=anatomy.field(self,params)
            if colors:
                weights=probe.field if probe.field is not None else np.zeros((1,1),np.float32)
            else:
                _,weights=self.area_mask(params,show,faces)
            weights=self.project_region(weights,source,grid,params)
            if colors:
                mono=cv2.cvtColor(cv2.cvtColor(image,cv2.COLOR_RGB2GRAY),cv2.COLOR_GRAY2RGB)
                regions.composite(image,mono,1-weights)
                regions.composite(image,np.array([255,204,72],np.float32),weights,.24,True)
            else:
                regions.composite(image,np.array([255,46,48],np.float32),weights,.55,True)
        return image,original,alpha

    def preview(self, params, edge, show, before):
        proof={"faceRevision":"","sourceEdge":edge}
        image, original, alpha = self.render(params, edge, show=show, before=before, proof=proof)
        if alpha is not None and not show:
            image=studio_background.checker(image,alpha)
        w,h=output_size(*self.size,params)
        _,_,cw,ch=crop_rect(*self.size,params)
        ret = {**proof,"after": preview_url(image, quality=95), "width": w, "height": h,
               "warp": anatomy.pointer_map(anatomy.field(self,params)),
               "px": image.shape[1], "py": image.shape[0], "cw":cw, "ch":ch}
        if show in ("clothTop","clothBottom","clothes"):
            coverage=regions.semantic(self,show)
            ret["maskEmpty"]=int(np.count_nonzero(coverage>.25))<max(24,coverage.size*.0003)
        if params.get("sky") or show=="sky":
            ret["skyEmpty"]=not bool(np.any(regions.sky_mask(self)>.035))
        if original is not None:
            ret["before"] = preview_url(original, quality=95)
        return ret

    def export(self, params, folder, options):
        if self.path.stat().st_mtime_ns != self.modified:
            raise ValueError("源文件已被修改，请重新导入后导出")
        edge = options.get("edge", 0)
        if type(edge) is not int or edge != 0 and not 2 <= edge <= 32000:
            raise ValueError("请填写 2 至 32000 之间的长边像素数")
        data, _, alpha = self.render(params, full=True, before=False)
        options = layers.watermark_settings(options, *data.shape[1::-1])
        if edge:
            data = fit(data, edge)
            if alpha is not None:
                alpha = fit(alpha, edge)
        stamp = layers.watermark if layers.has_watermark(options) else None
        return write_result(data, alpha, folder, self.path.stem, options, stamp)
