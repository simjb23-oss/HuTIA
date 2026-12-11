# 휴티아 큰 조립 — 1,000개 넘는 부품을 가볍게 보이기 · 필요한 부품만 불러오기 (박철중, 0.6)
#   인스턴스  doc["instances"] = [{"part": 부품 이름, "x", "y", "z", "rz", ("rx", "ry"), "name"}…]
#             같은 부품을 여러 자리에 놓는다(나사 · 리브 · 필터 구멍판처럼 반복). 모양은 한 번만 만들고 화면 그림(polydata)을 같이 쓴다.
#   바깥 부품  part["external"] = {"path": "부품.hutia", "loaded": False, "bbox": [xmin, ymin, zmin, xmax, ymax, zmax]}
#             열 때는 상자만(불러오지 않음) — 고르거나 [불러오기]를 누를 때 그 파일만 읽어 만든다(부분 불러오기).
#   가볍게    그릴 삼각형 수를 부품 크기에 맞춰 줄이고(LOD), 많으면 모서리 선을 빼고, 아주 많으면 먼 것은 상자로.
import os
import time

import numpy as np

LIGHT_AT = 200       # 보이는 것이 이보다 많으면 가볍게(굵은 삼각형 · 모서리 선 없음)
BOX_AT = 3000        # 이보다 많으면 작은 부품은 상자로


def all_instances(doc):
    """(부품 번호, 자리 dict, 이름) — 부품 자체 자리 + 인스턴스들."""
    idx = {p["name"]: i for i, p in enumerate(doc["parts"])}
    out = [(i, p["placement"], p["name"]) for i, p in enumerate(doc["parts"]) if not p.get("hidden")]
    for k, ins in enumerate(doc.get("instances", [])):
        i = idx.get(ins["part"])
        if i is None or doc["parts"][i].get("hidden"):
            continue
        out.append((i, {"x": ins.get("x", 0.0), "y": ins.get("y", 0.0), "z": ins.get("z", 0.0), "rz": ins.get("rz", 0.0),
                        **{k: ins[k] for k in ("rx", "ry") if ins.get(k)}},
                    ins.get("name") or f"{ins['part']}.{k + 2}"))
    return out


def counts(doc):
    """{"부품 종류", "놓인 수", "불러온 바깥 부품", "안 불러온 바깥 부품"}"""
    ext = [p for p in doc["parts"] if p.get("external")]
    return {"kinds": len(doc["parts"]), "placed": len(all_instances(doc)),
            "ext_loaded": sum(1 for p in ext if p["external"].get("loaded")), "ext_waiting": sum(1 for p in ext if not p["external"].get("loaded"))}


# ───────── 바깥 부품(부분 불러오기) ─────────
def add_external(doc, path, name=None, placement=None):
    """바깥 .hutia 부품을 문서에 「안 불러온」 채로 넣는다(상자 크기만 먼저 읽음 — 파일에 적힌 bbox, 없으면 한 번 만들어 잰다)."""
    import hutia_model as M
    path = os.path.abspath(path)
    d = M.load(path)
    p0 = d["parts"][0]
    bb = d.get("bbox") or p0.get("bbox")
    if not bb:
        s, _, _ = M.rebuild(p0, env=M.eval_params(d)[0], base_dir=os.path.dirname(path))
        b = s.val().BoundingBox(); bb = [b.xmin, b.ymin, b.zmin, b.xmax, b.ymax, b.zmax]
    p = M.new_part(name or p0["name"])
    p["external"] = {"path": path, "loaded": False, "bbox": [float(x) for x in bb]}
    p["material"] = p0.get("material", p["material"])
    if placement:
        p["placement"].update(placement)
    doc["parts"].append(p)
    return p


def load_external(part):
    """그 부품 파일만 읽어 모양을 만든다 → part["_ext"] = (입체, 오류). 다시 부르면 그대로."""
    import hutia_model as M
    ex = part["external"]
    if part.get("_ext") is None:
        d = M.load(ex["path"])
        s, err, _ = M.rebuild(d["parts"][0], env=M.eval_params(d)[0], base_dir=os.path.dirname(ex["path"]))
        part["_ext"] = (s, err)
        if s is not None:
            b = s.val().BoundingBox(); ex["bbox"] = [b.xmin, b.ymin, b.zmin, b.xmax, b.ymax, b.zmax]
    ex["loaded"] = True
    return part["_ext"]


def unload_external(part):
    part.pop("_ext", None); part["external"]["loaded"] = False


def built_for(part):
    """rebuild_doc 이 바깥 부품에 쓸 결과: 불러왔으면 그 입체, 아니면 None(화면은 상자)."""
    if part["external"].get("loaded"):
        s, err = load_external(part)
        return s, dict(err or {}), {}
    return None, {}, {}


# ───────── 화면(VTK) ─────────
class Display:
    """부품마다 한 번 만든 polydata 를 인스턴스들이 같이 쓴다. 가볍게 모드에서는 굵게 만든다."""
    def __init__(self):
        self.cache = {}   # (부품 번호, id(입체), 거칠기) → (polydata, 면 목록)

    def poly(self, app, pi, solid, coarse):
        key = (pi, id(solid.val()), coarse)
        if key not in self.cache:
            if coarse:
                pd, faces = poly_coarse(solid)
            else:
                pd, faces = app._poly_faces(solid)
            self.cache[key] = (pd, faces)
        return self.cache[key]

    def draw(self, app):
        """app.actors · app.pick_index 를 채운다. 돌려줌 = 통계 dict."""
        import hutia_vtk as vtk
        t0 = time.time()
        doc = app.doc
        inst = all_instances(doc)
        light = len(inst) > LIGHT_AT
        tri = 0; boxes = 0; shared = 0
        made = {}
        for (pi, pl, name) in inst:
            part = doc["parts"][pi]
            solid = app.built[pi][0] if pi < len(app.built) else None
            if solid is None and part.get("external"):
                a = bbox_actor(part["external"]["bbox"], pl); boxes += 1
                app.ren.AddActor(a); app.actors.append(a); app.pick_index[a] = (pi, "box", [], None)
                continue
            if solid is None:
                continue
            small = len(inst) > BOX_AT and _size(solid) < 0.02 * _scene_size(app)
            if small:
                b = solid.val().BoundingBox()
                a = bbox_actor([b.xmin, b.ymin, b.zmin, b.xmax, b.ymax, b.zmax], pl); boxes += 1
                app.ren.AddActor(a); app.actors.append(a); continue
            pd, faces = self.poly(app, pi, solid, light)
            if pi in made:
                shared += 1
                m = made[pi]
            else:
                m = vtk.vtkPolyDataMapper(); m.SetInputData(pd); m.ScalarVisibilityOff(); made[pi] = m
                tri += pd.GetNumberOfCells()
            import hutia_engine as E
            col = part.get("color") or E.PRESETS.get(part.get("material"), E.PRESETS["스테인리스"])[0]
            a = vtk.vtkActor(); a.SetMapper(m)
            pr = a.GetProperty(); pr.SetColor(*col); pr.SetOpacity(0.35 if str(part.get("material", "")).startswith("투명") else 1.0)
            if not light:
                pr.SetInterpolationToPhong(); pr.SetSpecular(0.35); pr.SetSpecularPower(40)
            a.SetUserTransform(_xform(pl))
            app.ren.AddActor(a); app.actors.append(a)
            app.pick_index[a] = (pi, "face", faces, pd) if (pl is part["placement"]) else (pi, "instance", faces, pd)
        return {"placed": len(inst), "light": light, "unique_tri": tri, "shared": shared, "boxes": boxes, "time_s": round(time.time() - t0, 3)}


def _size(solid):
    b = solid.val().BoundingBox(); return max(b.xlen, b.ylen, b.zlen)


def _scene_size(app):
    s = [_size(b[0]) for b in app.built if b[0] is not None]
    return max(s) * 10 if s else 1.0


def _xform(pl):
    import hutia_vtk as vtk
    import hutia_model as M
    t = vtk.vtkTransform(); t.PostMultiply()
    if M.tilted(pl):   # 세 축 돌림은 행렬 그대로
        t.SetMatrix(M.vtk_matrix(pl)); return t
    if pl.get("rz"):
        t.RotateZ(pl["rz"])
    t.Translate(pl["x"], pl["y"], pl["z"])
    return t


def poly_coarse(solid):
    """가볍게: 부품 크기의 1% 거칠기로 삼각형을 적게. 면 번호(cell "face")는 그대로 붙인다(고르기 · 색칠이 되게)."""
    import hutia_vtk as vtk
    tol = max(0.01 * _size(solid), 0.2)
    pts, polys, fid = vtk.vtkPoints(), vtk.vtkCellArray(), vtk.vtkIntArray(); fid.SetName("face")
    faces = solid.val().Faces()
    for i, f in enumerate(faces):
        vs, ts = f.tessellate(tol, 0.8)
        base = pts.GetNumberOfPoints()
        for v in vs:
            pts.InsertNextPoint(v.x, v.y, v.z)
        for a, b, c in ts:
            polys.InsertNextCell(3); polys.InsertCellPoint(base + a); polys.InsertCellPoint(base + b); polys.InsertCellPoint(base + c)
            fid.InsertNextValue(i)
    pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetPolys(polys); pd.GetCellData().AddArray(fid)
    n = vtk.vtkPolyDataNormals(); n.SetInputData(pd); n.SplittingOff(); n.Update()
    return n.GetOutput(), faces


def bbox_actor(bb, pl):
    """안 불러온 바깥 부품 · 아주 작은 부품: 상자 선."""
    import hutia_vtk as vtk
    src = vtk.vtkCubeSource(); src.SetBounds(bb[0], bb[3], bb[1], bb[4], bb[2], bb[5]); src.Update()
    ed = vtk.vtkFeatureEdges() if hasattr(vtk, "vtkFeatureEdges") else None
    m = vtk.vtkPolyDataMapper(); m.SetInputConnection(src.GetOutputPort())
    a = vtk.vtkActor(); a.SetMapper(m); a.SetUserTransform(_xform(pl))
    pr = a.GetProperty(); pr.SetRepresentationToWireframe(); pr.SetColor(0.45, 0.5, 0.58); pr.SetLineWidth(1.5); pr.LightingOff()
    return a


def grid_instances(doc, part_name, nx, ny, nz=1, step=(30.0, 30.0, 30.0), origin=(0.0, 0.0, 0.0)):
    """시험 · 예제용: 부품 하나를 격자로 여러 개 놓는다(첫 칸은 부품 자체 자리)."""
    ins = doc.setdefault("instances", [])
    k = 0
    for iz in range(nz):
        for iy in range(ny):
            for ix in range(nx):
                if k > 0:
                    ins.append({"part": part_name, "x": origin[0] + ix * step[0], "y": origin[1] + iy * step[1], "z": origin[2] + iz * step[2], "rz": 0.0})
                k += 1
    return doc
