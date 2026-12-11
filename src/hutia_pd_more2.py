# 휴티아 파트 디자인 보강 3(2026-12-11) — 카티아 파트 디자인 남은 것. hutia_model 을 고치지 않고 import 하면 등록된다.
#   면 바꾸기(replace_face): 고른 면을 기준(XY · XZ · YZ · 기준면 id · {"face": 면 참조} 평면/곡면)까지 늘이거나 줄인다
#       — 면을 법선 앞뒤로 쓴 기둥을 기준 면으로 잘라(split), 면에 붙은 조각을 더하거나(늘임) 뺀다(줄임).
#   면 지우기 강화(defeature): 고른 면 + (chain) 매끈히 이어진 곡면 묶음 · (feature) 그 작업이 만든 면 전부를 지우고
#       둘레 면을 늘여 닫는다(BRepAlgoAPI_Defeaturing). 한꺼번에 안 되면 하나씩, 안 되는 면은 경고에 남긴다.
#   합치고 다듬기(union_trim): 바디를 받는 바디에 합치되, 고른 면(faces: 넣는 바디 면 · target_faces: 받는 바디 면)의
#       그 바디 쪽 조각을 버린다. 멀티바디(hutia_multibody)의 바디 더하기와 같은 자리에서 돈다.
#   두께(face_thick): 고른 면만 t 만큼 바깥(+) · 안(−)으로 띄운다(BRepOffset_MakeOffset 면별 오프셋, 옆면은 늘여 맞춤).
#       other = [[면 참조, t], …] 로 면마다 다른 두께.
import cadquery as cq
import hutia_model as M
import hutia_partdesign as P
import hutia_multibody as MB

NEW = {
    "replace_face": ("면 바꾸기",      {"faces": [], "sel": "", "to": "XY", "offset": 0.0}, False),
    "defeature":    ("면 지우기(닫기)", {"faces": [], "sel": "", "feature": "", "chain": 1.0}, False),
    "union_trim":   ("합치고 다듬기",   {"body": "", "target": "", "faces": [], "target_faces": []}, False),
    "face_thick":   ("두께(면 오프셋)", {"t": 1.0, "faces": [], "sel": "", "other": []}, False),
}
M.FEATURES.update(NEW)
MB.BOOLS["union_trim"] = "union"   # 바디 목록 · 작업 중 바디 · 트리 글 · 참조가 바디 더하기처럼 따라가게


# ───────── 공통 ─────────
def _faces(solid, p, need=True):
    if p.get("faces"):
        return [M.find_face(solid, r) for r in p["faces"]]
    if p.get("sel"):
        fs = solid.faces(p["sel"]).vals()
        if not fs:
            raise RuntimeError(f"면 규칙 「{p['sel']}」 에 맞는 면이 없습니다")
        return fs
    if need:
        raise RuntimeError("면을 고르세요")
    return []


def _valid(shape):
    from OCP.BRepCheck import BRepCheck_Analyzer
    return BRepCheck_Analyzer(shape.wrapped).IsValid()


def _one(shape):
    """결과를 Workplane 으로 — 솔리드 하나면 그것, 여럿이면 묶음."""
    sols = shape.Solids()
    if not sols:
        raise RuntimeError("결과 입체가 비었습니다")
    return cq.Workplane(obj=sols[0] if len(sols) == 1 else cq.Compound.makeCompound(sols))


def _diag(*shapes):
    bb = None
    for s in shapes:
        b = s.BoundingBox()
        bb = b if bb is None else bb.add(b)
    return max(bb.DiagonalLength, 1.0)


def inner_point(face):
    """면 위(구멍 밖)의 점과 그 점의 바깥 법선."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepClass import BRepClass_FaceClassifier
    from OCP.TopAbs import TopAbs_IN
    from OCP.gp import gp_Pnt2d
    ad = BRepAdaptor_Surface(face.wrapped)
    u0, u1, v0, v1 = ad.FirstUParameter(), ad.LastUParameter(), ad.FirstVParameter(), ad.LastVParameter()
    order = [0.5, 0.3, 0.7, 0.15, 0.85, 0.4, 0.6, 0.05, 0.95]
    for a in order:
        for b in order:
            u = u0 + (u1 - u0) * a; v = v0 + (v1 - v0) * b
            if BRepClass_FaceClassifier(face.wrapped, gp_Pnt2d(u, v), 1e-7).State() == TopAbs_IN:
                q = ad.Value(u, v); pt = cq.Vector(q.X(), q.Y(), q.Z())
                return pt, face.normalAt(pt)
    c = face.Center()
    return c, face.normalAt(c)


# ───────── 1) 면 바꾸기 ─────────
def _prism(face, vec):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from OCP.gp import gp_Vec
    return cq.Shape.cast(BRepPrimAPI_MakePrism(face.wrapped, gp_Vec(vec.x, vec.y, vec.z)).Shape())


def _big_plane_face(pl, center, size):
    """평면 pl 위, center 를 내린 점 둘레의 size 크기 사각 면."""
    c = center - pl.zDir * (center - pl.origin).dot(pl.zDir)
    pl2 = cq.Plane(c, pl.xDir, pl.zDir)
    return cq.Face.makeFromWires(cq.Workplane(pl2).rect(2 * size, 2 * size).val())


def _surface_face(face, offset, size):
    """곡면(면 참조)의 밑 곡면을 넉넉히 늘인 면(오프셋이 있으면 띄운 곡면)."""
    from OCP.BRep import BRep_Tool
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    from OCP.Geom import Geom_OffsetSurface
    surf = BRep_Tool.Surface_s(face.wrapped)
    u0, u1, v0, v1 = surf.Bounds()
    if surf.IsUPeriodic():
        u0, u1 = 0.0, surf.UPeriod()
    if surf.IsVPeriodic():
        v0, v1 = 0.0, surf.VPeriod()
    clamp = lambda a, lo: max(a, -size) if lo else min(a, size)
    u0, u1, v0, v1 = clamp(u0, True), clamp(u1, False), clamp(v0, True), clamp(v1, False)
    if abs(offset) > 1e-12:
        from OCP.TopAbs import TopAbs_REVERSED
        off = offset if face.wrapped.Orientation() != TopAbs_REVERSED else -offset
        surf = Geom_OffsetSurface(surf, off)
    mk = BRepBuilderAPI_MakeFace(surf, u0, u1, v0, v1, 1e-7)
    if not mk.IsDone():
        raise RuntimeError("기준 곡면을 늘이지 못했습니다")
    return cq.Face(mk.Face())


def _ref_face(to, offset, ctx, solid, C, size):
    if isinstance(to, dict) and "face" in to:
        g = M.find_face(solid, to["face"])
        if g.geomType() == "PLANE":
            pl = M._plane_from_face(g)
            pl = cq.Plane(pl.origin + pl.zDir * float(offset), pl.xDir, pl.zDir)
            return _big_plane_face(pl, C, size), g
        return _surface_face(g, float(offset), size), g
    if to in ("", None):
        raise RuntimeError("맞출 기준(평면 · 기준면 · 면)을 고르세요")
    pl = M.get_plane(to, ctx, solid)
    pl = cq.Plane(pl.origin + pl.zDir * float(offset), pl.xDir, pl.zDir)
    return _big_plane_face(pl, C, size), None


def _split(shape, tool):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Splitter
    from OCP.TopTools import TopTools_ListOfShape
    sp = BRepAlgoAPI_Splitter()
    a = TopTools_ListOfShape(); a.Append(shape.wrapped)
    t = TopTools_ListOfShape(); t.Append(tool.wrapped)
    sp.SetArguments(a); sp.SetTools(t); sp.Build()
    if not sp.IsDone():
        raise RuntimeError("기준 면으로 자르지 못했습니다")
    return cq.Shape.cast(sp.Shape()).Solids()


def replace_face(solid, face, to, offset, ctx):
    sh = solid.val()
    C, n = inner_point(face)
    diag = _diag(sh)
    size = 4 * diag + 10
    if not isinstance(to, dict) and to not in ("", None):  # 먼 기준면까지 닿게
        pl = M.get_plane(to, ctx, solid)
        size += 2 * abs((C - (pl.origin + pl.zDir * float(offset))).dot(pl.zDir))
    ref, src = _ref_face(to, offset, ctx, solid, C, size)
    if src is not None and src.isSame(face):
        raise RuntimeError("바꿀 면과 기준 면이 같습니다")
    L = size
    eps = min(1e-3, 1e-4 * diag)
    best = None
    for sgn in (1, -1):  # +1: 바깥으로 늘임(더함), −1: 안으로 줄임(뺌)
        col = _prism(face, n * (L * sgn))
        full = col.Volume()
        pieces = _split(col, ref)
        if len(pieces) < 2:
            continue
        q = C + n * (eps * sgn)
        near = [s for s in pieces if s.isInside(q, 1e-7)]
        if not near:
            continue
        pc = near[0]
        if pc.Volume() >= full * (1 - 1e-9):
            continue
        # 기준이 기둥을 옆으로(법선과 나란히) 가르면 조각이 면 일부만 덮는다 — 면 전체를 덮는 조각만 쓴다
        slab = _prism(face, n * (eps * sgn))
        if slab.cut(pc).Volume() > slab.Volume() * 1e-4:
            continue
        if best is None or pc.Volume() < best[1].Volume():
            best = (sgn, pc)
    if best is None:
        on = [C] + [v.Center() for v in face.Vertices()]
        if all(ref.distance(cq.Vertex.makeVertex(q.x, q.y, q.z)) < 1e-6 for q in on):
            return solid  # 이미 기준 위
        raise RuntimeError("기준 면이 이 면의 앞뒤(법선 방향)와 만나지 않습니다 — 기준을 다시 고르세요")
    sgn, pc = best
    out = sh.fuse(pc) if sgn > 0 else sh.cut(pc)
    return _one(out.clean())


# ───────── 2) 면 지우기 강화 ─────────
def _adjacent(sh):
    """면 번호 → [(옆 면 번호, 공유 모서리)]."""
    from OCP.TopExp import TopExp
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape
    faces = sh.Faces()
    mp = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(sh.wrapped, TopAbs_EDGE, TopAbs_FACE, mp)
    adj = {i: [] for i in range(len(faces))}
    for k in range(1, mp.Extent() + 1):
        e = cq.Edge(mp.FindKey(k))
        ids = []
        for fw in mp.FindFromIndex(k):
            i = next((j for j, g in enumerate(faces) if g.wrapped.IsSame(fw)), None)
            if i is not None and i not in ids:
                ids.append(i)
        for i in ids:
            adj[i] += [(j, e) for j in ids if j != i]
    return faces, adj


def _tangent(f, g, e):
    m = e.positionAt(0.5)
    try:
        return abs(f.normalAt(m).dot(g.normalAt(m))) > 0.999
    except Exception:
        return False


def _radius(f):
    t = f.geomType()
    try:
        ad = f._geomAdaptor()
        if t == "CYLINDER":
            return ad.Cylinder().Radius()
        if t == "TORUS":
            return ad.Torus().MinorRadius()
        if t == "SPHERE":
            return ad.Sphere().Radius()
    except Exception:
        pass
    return None


def _same_blend(f, g):
    """같은 반지름 필렛 면(원통 · 원환 · 구) — 모서리에서 비스듬히 만나도 한 줄로 본다."""
    a, b = _radius(f), _radius(g)
    return a is not None and b is not None and abs(a - b) < 1e-6


def chain_faces(solid, picked):
    """고른 면에서 매끈히(접선으로) 이어진 곡면을 모두 모은다(필렛 줄 · 둘로 나뉜 구멍 면). 평면은 넘어가지 않는다."""
    sh = solid.val()
    faces, adj = _adjacent(sh)
    idx = [next((i for i, f in enumerate(faces) if f.isSame(p)), None) for p in picked]
    seen = {i for i in idx if i is not None}
    todo = list(seen)
    while todo:
        i = todo.pop()
        for j, e in adj[i]:
            if j in seen or faces[j].geomType() == "PLANE" or faces[i].geomType() == "PLANE":
                continue
            if _tangent(faces[i], faces[j], e) or _same_blend(faces[i], faces[j]):
                seen.add(j); todo.append(j)
    return [faces[i] for i in sorted(seen)]


def feature_faces(solid, tool):
    """그 작업 도구 입체의 겉(경계 면)에 놓인 면(그 작업이 만든 면)."""
    skin = cq.Compound.makeCompound(tool.val().Faces()); out = []
    for f in solid.val().Faces():
        q, _ = inner_point(f)
        try:
            if skin.distance(cq.Vertex.makeVertex(q.x, q.y, q.z)) < 1e-6:
                out.append(f)
        except Exception:
            continue
    return out


def _still_there(out, fc):
    """지우려던 면이 결과에 그대로 남았나(지우기 실패 — Defeaturing 은 못 지우면 그대로 돌려준다)."""
    q, n = inner_point(fc)
    v = cq.Vertex.makeVertex(q.x, q.y, q.z)
    for g in out.Faces():
        if g.geomType() == fc.geomType() and g.distance(v) < 1e-6:
            try:
                if g.normalAt(q).dot(n) > 0.999:
                    return True
            except Exception:
                return True
    return False


def _defeat(shape, faces):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Defeaturing
    df = BRepAlgoAPI_Defeaturing()
    df.SetShape(shape.wrapped)
    for fc in faces:
        df.AddFaceToRemove(fc.wrapped)
    df.SetRunParallel(False)
    df.Build()
    if not df.IsDone():
        return None
    out = cq.Shape.cast(df.Shape())
    if not out.Solids() or not _valid(out) or any(_still_there(out, fc) for fc in faces):
        return None
    return out


def defeature(solid, faces, warn):
    sh = solid.val()
    out = _defeat(sh, faces)
    if out is not None:
        return _one(out.clean())
    # 한꺼번에 안 되면 한 면씩(앞에서 지운 결과 위에서 같은 자리 면을 다시 찾음)
    cur = sh; bad = 0
    for fc in faces:
        q, _ = inner_point(fc)
        v = cq.Vertex.makeVertex(q.x, q.y, q.z)
        hit = [g for g in cur.Faces() if g.geomType() == fc.geomType() and g.distance(v) < 1e-6]
        if not hit:
            continue  # 앞 면을 지우며 같이 없어짐
        r = _defeat(cur, hit[:1])
        if r is None:
            bad += 1
        else:
            cur = r
    if cur is sh:
        raise RuntimeError("면을 지우고 둘레 면을 늘여 닫지 못했습니다(둘레 면을 늘여 막을 수 있는 구멍 · 필렛 · 돌기 · 홈 면만 됩니다)")
    if bad:
        warn.append(f"{bad}개 면은 닫지 못해 남김")
    return _one(cur.clean())


# ───────── 3) 합치고 다듬기 ─────────
def union_trim(a, b, faces_b, faces_a):
    """a(받는 바디) ∪ b(넣는 바디). faces_b 는 b 의 면, faces_a 는 a 의 면 — 그 면 안쪽(그 바디 쪽) 조각을 버린다."""
    if not faces_b and not faces_a:
        raise RuntimeError("버릴 쪽 면을 고르세요(넣는 바디 · 받는 바디의 면)")
    A, B = a.val(), b.val()
    pieces = A.cut(B).Solids() + B.cut(A).Solids() + A.intersect(B).Solids()
    eps = min(1e-3, 1e-4 * _diag(A, B))
    drop = set()
    for fc in list(faces_b) + list(faces_a):
        q, n = inner_point(fc)
        q = q - n * eps
        hit = [i for i, s in enumerate(pieces) if s.isInside(q, 1e-7)]
        if not hit:
            raise RuntimeError("고른 면 쪽 조각을 찾지 못했습니다(그 면이 다른 바디와 맞닿아 있음)")
        drop.update(hit)
    keep = [s for i, s in enumerate(pieces) if i not in drop]
    if not keep:
        raise RuntimeError("고른 면 때문에 모든 조각이 버려집니다 — 버릴 면을 줄이세요")
    out = keep[0]
    for s in keep[1:]:
        out = out.fuse(s)
    return _one(out.clean())


_orig_combine = MB._combine


def _combine(solids, consumed, f, p):
    new, tool, op, src, tgt = _orig_combine(solids, consumed, f, p)
    if f["type"] != "union_trim":
        return new, tool, op, src, tgt
    a, b = solids[tgt], solids[src]
    if a is None:
        raise RuntimeError("받는 바디가 비어 다듬을 수 없습니다")
    fb = [M.find_face(b, r) for r in (p.get("faces") or [])]
    fa = [M.find_face(a, r) for r in (p.get("target_faces") or [])]
    return union_trim(a, b, fb, fa), tool, op, src, tgt


MB._combine = _combine


# ───────── 4) 두께(면 오프셋) ─────────
def face_thick(solid, pairs):
    from OCP.BRepOffset import BRepOffset_MakeOffset, BRepOffset_Skin
    from OCP.GeomAbs import GeomAbs_Intersection
    from OCP.Message import Message_ProgressRange
    sh = solid.val()
    sols = sh.Solids()
    if len(sols) != 1:
        raise RuntimeError("두께는 솔리드 하나에만 줄 수 있습니다")
    s = sols[0]
    mo = BRepOffset_MakeOffset()
    mo.Initialize(s.wrapped, 0.0, 1e-6, BRepOffset_Skin, False, False, GeomAbs_Intersection, False, False)
    for fc, t in pairs:
        mo.SetOffsetOnFace(fc.wrapped, float(t))
    mo.MakeOffsetShape(Message_ProgressRange())
    if not mo.IsDone():
        raise RuntimeError("면을 띄우지 못했습니다(두께가 옆 면 · 구멍보다 크거나 곡면이 너무 휨)")
    out = cq.Shape.cast(mo.Shape())
    if not out.Solids() or not _valid(out):
        raise RuntimeError("두께를 준 결과가 올바른 입체가 아닙니다(두께를 줄이세요)")
    return _one(out.clean())


# ───────── 피처 적용 ─────────
_prev_apply = M._apply


def _apply(solid, f, ctx):
    t = f["type"]
    if t not in NEW:
        return _prev_apply(solid, f, ctx)
    if t == "union_trim":  # 바디 둘이 있는 멀티바디에서만(바디 더하기 자리에서 돈다)
        raise RuntimeError("합치고 다듬기는 바디가 둘 있어야 합니다(바디를 만들고 넣는 바디 · 받는 바디를 고르세요)")
    if solid is None:
        raise RuntimeError("앞에 입체가 없습니다(돌출 · 회전을 먼저)")
    p = M.resolved_params(f, ctx["env"])
    if t == "replace_face":
        fs = _faces(solid, p)
        out = solid
        for fc in fs:
            q, _ = inner_point(fc)  # 앞 면을 바꾸며 모양이 바뀌므로 같은 자리 면을 다시 찾는다
            v = cq.Vertex.makeVertex(q.x, q.y, q.z)
            hit = [g for g in out.val().Faces() if g.distance(v) < 1e-6 and g.geomType() == fc.geomType()]
            out = replace_face(out, hit[0] if hit else fc, p.get("to"), float(p.get("offset") or 0.0), ctx)
        return out, None
    if t == "defeature":
        fs = _faces(solid, p, need=False)
        src = p.get("feature") or ""
        if src:
            if src not in ctx["tools"]:
                raise RuntimeError(f"지울 작업 {src} 를 찾지 못했습니다(모양을 만든 작업이고 이 작업보다 앞에 있어야 함)")
            fs += feature_faces(solid, ctx["tools"][src])
        if not fs:
            raise RuntimeError("지울 면을 고르세요(면 · 면 규칙 · 작업)")
        if float(p.get("chain") or 0):
            fs = chain_faces(solid, fs)
        warn = []
        out = defeature(solid, fs, warn)
        if warn:
            ctx.setdefault("warn", {})[f["id"]] = " · ".join(warn)
        return out, None
    if t == "face_thick":
        tt = float(p.get("t") or 0.0)
        pairs = [(fc, tt) for fc in _faces(solid, p, need=not p.get("other"))] if abs(tt) > 1e-12 or not p.get("other") else []
        for item in p.get("other") or []:
            try:
                ref, val = item
            except (TypeError, ValueError):
                raise RuntimeError("다른 두께는 [면, 두께] 짝으로 적으세요")
            pairs.append((M.find_face(solid, ref), M.resolve(val, ctx["env"]) if isinstance(val, str) else float(val)))
        pairs = [(fc, v) for fc, v in pairs if abs(float(v)) > 1e-12]
        if not pairs:
            raise RuntimeError("두께가 0 입니다 — 0 이 아닌 값을 넣으세요")
        return face_thick(solid, pairs), None
    raise RuntimeError(f"모르는 작업: {t}")


M._apply = _apply

# 참조(순서 바꾸기 검사): 면 바꾸기 기준면 id
_prev_refs = P.refs_of


def _refs_of(f):
    out = _prev_refs(f)
    v = f["params"].get("to") if f["type"] == "replace_face" else None
    if isinstance(v, str) and v.startswith("f") and v[1:].isdigit():
        out.add(v)
    return out


P.refs_of = _refs_of
