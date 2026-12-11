# 휴티아 구배 분석(사출 금형용) — 주철민 2026-12-11. 카티아 Draft Analysis.
# 원본은 고치지 않는다 — import 하면 「구배 주기」(작업 draft)가 고른 면 · 빼기 방향도 받게 감싼다(params faces · pull).
#
#   pull_dir(spec, solid=None)       빼기 방향: "Z" · "-X" 같은 축, {"face": 면 번호}(그 면의 바깥 법선), (x, y, z) 직접. 기본 Z.
#   analyze(solid, pull="Z", min_angle=1.0, coarse=None) → 결과 dict
#     각 = 빼기 방향에 대한 구배 각 = asin(n·d)°. 옆벽 0°, 빼기 방향으로 기울면 +, 언더컷이면 −. 윗면 +90°.
#     평면은 정확한 법선 하나, 곡면은 삼각형마다 잰다(한 면 안에서도 색이 갈린다).
#     판정(면의 최소 각): "green" 최소 각 이상 · "yellow" 0° 이상 최소 각 미만 · "red" 음수(언더컷)
#       · "bottom" 빼기 방향 반대로 누운 평면(−85° 아래: 파팅면 · 바닥 — 반대쪽 금형이 뺀다, 언더컷 아님).
#     곡면 삼각형은 거친 삼각형 법선으로 먼저 재고, 판정 경계(0° · 최소 각) 가까운 것만 곡면의 정확한 법선으로 다시 잰다.
#     faces: [{"index", "min", "max", "area", "verdict", "tri": 삼각형별 각 배열 · 평면은 None}]
#     parting: {"edges": [cq.Edge], "segments": [((x,y,z), (x,y,z)), …]} — 구배가 양 ↔ 음으로 바뀌는 모서리 · 곡면 안 경계
#     coarse: 면이 많으면(기본 400 넘으면) 삼각망을 거칠게 해서 빠르게.
#   targets(result, kinds=("red", "yellow")) → 면 번호 목록
#   add_draft(part, solid, result, angle=None, kinds=…) → 새 「구배 주기」 작업(고른 면 참조 · 빼기 방향 · 각)
import math
import time

import numpy as np
import cadquery as cq
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRep import BRep_Tool
from OCP.BRepGProp import BRepGProp_Face
from OCP.BRepAdaptor import BRepAdaptor_Curve2d
from OCP.TopLoc import TopLoc_Location
from OCP.TopAbs import TopAbs_REVERSED, TopAbs_FACE, TopAbs_EDGE
from OCP.TopExp import TopExp
from OCP.gp import gp_Pnt, gp_Vec

import hutia_model as M

AXES = {"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1)}
COLORS = {"green": (40, 170, 70), "yellow": (240, 200, 30), "red": (220, 40, 40), "bottom": (150, 150, 160)}
NAMES = {"green": "충분", "yellow": "모자람", "red": "언더컷", "bottom": "바닥(파팅면)"}
EPS = 1e-4          # 각(도) 비교 여유 — 곧은 원통 옆면 0° 가 수치 오차로 빨강이 되지 않게
MANY_FACES = 400
BOTTOM = -85.0      # 이보다 더 아래를 보는 평면 = 바닥(파팅면)
NEAR = 3.0          # 판정 경계 ± 이 안의 삼각형은 정확한 법선으로 다시 잰다


def _shape(s):
    return s.val() if isinstance(s, cq.Workplane) else s


def pull_dir(spec="Z", solid=None):
    if spec is None or spec == "":
        spec = "Z"
    if isinstance(spec, str):
        k = spec.strip().upper(); sg = -1.0 if k.startswith("-") else 1.0; k = k.lstrip("+-")
        if k not in AXES:
            raise RuntimeError(f"빼기 방향 「{spec}」 을 모릅니다 — X · Y · Z(앞에 - 가능), 면, 직접 입력 중 하나")
        return np.array(AXES[k], float) * sg
    if isinstance(spec, dict) and "face" in spec:
        if solid is None:
            raise RuntimeError("면으로 빼기 방향을 고르려면 입체가 있어야 합니다")
        fs = _shape(solid).Faces(); i = int(spec["face"])
        if not 0 <= i < len(fs):
            raise RuntimeError(f"면 번호 {i} 가 없습니다(면 {len(fs)}개)")
        n = fs[i].normalAt(fs[i].Center())
        return _unit((n.x, n.y, n.z))
    return _unit(spec)


def _unit(v):
    v = np.asarray([float(t) for t in v], float); L = np.linalg.norm(v)
    if L < 1e-12:
        raise RuntimeError("빼기 방향이 0 입니다")
    return v / L


def _diag(s):
    """빠른 상자 대각선(cadquery 의 최적 상자는 큰 부품에서 2초 가까이 걸린다)."""
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    b = Bnd_Box(); BRepBndLib.Add_s(s.wrapped, b, False)
    return math.sqrt(b.SquareExtent())


def _ang(dots):
    return np.degrees(np.arcsin(np.clip(dots, -1.0, 1.0)))


def verdict(amin, min_angle, flat_down=False):
    if flat_down:
        return "bottom"
    if amin >= min_angle - EPS:
        return "green"
    if amin >= -EPS:
        return "yellow"
    return "red"


def _mesh(face):
    loc = TopLoc_Location()
    tri = BRep_Tool.Triangulation_s(face.wrapped, loc)
    if tri is None:
        return None, None
    tr = loc.Transformation()
    pts = np.array([[q.X(), q.Y(), q.Z()] for q in (tri.Node(i).Transformed(tr) for i in range(1, tri.NbNodes() + 1))])
    tris = np.array([tri.Triangle(i).Get() for i in range(1, tri.NbTriangles() + 1)], int) - 1
    if face.wrapped.Orientation() == TopAbs_REVERSED:
        tris = tris[:, [0, 2, 1]]
    return pts, tris


def _refine(f, pts, tris, ta, d, m):
    """판정 경계 가까운 삼각형만 곡면 위 정확한 법선(삼각형 가운데를 면에 내린 점)으로 다시 잰다."""
    near = np.where(np.isnan(ta) | (np.abs(ta) < NEAR) | (np.abs(ta - m) < NEAR))[0]
    if not len(near):
        return
    from OCP.ShapeAnalysis import ShapeAnalysis_Surface
    sas = ShapeAnalysis_Surface(BRep_Tool.Surface_s(f.wrapped))
    g = BRepGProp_Face(f.wrapped)
    c = pts[tris[near]].mean(axis=1)
    P, N = gp_Pnt(), gp_Vec()
    for k, q in zip(near, c):
        uv = sas.ValueOfUV(gp_Pnt(*q), 1e-6)
        g.Normal(uv.X(), uv.Y(), P, N)
        n = np.array([N.X(), N.Y(), N.Z()]); L = np.linalg.norm(n)
        if L > 1e-14:
            ta[k] = float(_ang((n / L) @ d))


def tri_normals(pts, tris):
    a, b, c = pts[tris[:, 0]], pts[tris[:, 1]], pts[tris[:, 2]]
    n = np.cross(b - a, c - a); L = np.linalg.norm(n, axis=1)
    ok = L > 1e-14
    n[ok] /= L[ok, None]
    return n, ok, 0.5 * L


def analyze(solid, pull="Z", min_angle=1.0, coarse=None, lin=None, ang=None):
    t0 = time.perf_counter()
    s = _shape(solid); d = pull_dir(pull, s); m = float(min_angle)
    if m < 0:
        raise RuntimeError("최소 구배 각은 0° 이상이어야 합니다")
    faces = s.Faces()
    if coarse is None:
        coarse = len(faces) > MANY_FACES
    diag = max(_diag(s), 1e-6)   # 최적 상자는 큰 부품에서 2초 가까이 걸린다
    lin = lin or diag * (0.01 if coarse else 0.002)
    ang = ang or (0.6 if coarse else 0.3)
    BRepMesh_IncrementalMesh(s.wrapped, lin, False, ang, True)
    out, segs = [], []
    for i, f in enumerate(faces):
        if f.geomType() == "PLANE":
            area = f.Area()
            n = f.normalAt(f.Center()); a = float(_ang(np.dot((n.x, n.y, n.z), d)))
            out.append({"index": i, "min": a, "max": a, "area": area, "verdict": verdict(a, m, a < BOTTOM), "tri": None})
            continue
        pts, tris = _mesh(f)
        if pts is None or not len(tris):
            n = f.normalAt(f.Center()); a = float(_ang(np.dot((n.x, n.y, n.z), d)))
            out.append({"index": i, "min": a, "max": a, "area": f.Area(), "verdict": verdict(a, m), "tri": None}); continue
        nn, ok, ar = tri_normals(pts, tris); area = float(ar.sum())   # 곡면 넓이는 삼각망 합(표 · 정렬용)
        ta = _ang(nn @ d); ta[~ok] = np.nan
        _refine(f, pts, tris, ta, d, m)
        good = ta[ok] if ok.any() else np.array([0.0])
        out.append({"index": i, "min": float(good.min()), "max": float(good.max()), "area": area,
                    "verdict": verdict(float(good.min()), m), "tri": ta})
        segs += _inner_parting(pts, tris, ta)
    edges, eseg = _edge_parting(s, d, out)
    res = {"pull": tuple(d), "min_angle": m, "faces": out, "coarse": coarse,
           "parting": {"edges": edges, "segments": eseg + segs},
           "counts": {k: sum(1 for r in out if r["verdict"] == k) for k in COLORS},
           "seconds": time.perf_counter() - t0}
    return res


def _inner_parting(pts, tris, ta):
    """한 곡면 안에서 구배 부호가 바뀌는 삼각형 경계(공유 모서리) → 선분들."""
    sg = np.where(np.isnan(ta), 0, np.sign(np.where(np.abs(ta) < EPS, 0, ta)))
    own = {}
    for k, (a, b, c) in enumerate(tris):
        for e in ((a, b), (b, c), (c, a)):
            own.setdefault((min(e), max(e)), []).append(k)
    out = []
    for (a, b), ks in own.items():
        if len(ks) == 2 and sg[ks[0]] * sg[ks[1]] < 0:
            out.append((tuple(pts[a]), tuple(pts[b])))
    return out


def _normal_on(face, edge, t):
    c2 = BRepAdaptor_Curve2d(edge, face)
    uv = c2.Value(t)
    P, N = gp_Pnt(), gp_Vec()
    BRepGProp_Face(face).Normal(uv.X(), uv.Y(), P, N)
    n = np.array([N.X(), N.Y(), N.Z()]); L = np.linalg.norm(n)
    return n / L if L > 1e-14 else n


def _edge_parting(s, d, rows):
    """두 면 사이 모서리에서 한쪽은 구배 ≥ 0, 다른 쪽은 < 0 이면 파팅 라인 후보.
    면 전체가 한 부호인 두 면(둘 다 ≥ 0 · 둘 다 < 0)의 모서리는 재지 않고 건너뛴다(큰 부품에서 대부분).
    모서리 → 면은 면마다 탐색기로 모은다(OCC 목록을 파이썬에서 도는 것보다 50배 빠름)."""
    from OCP.TopoDS import TopoDS
    from OCP.TopTools import TopTools_IndexedMapOfShape
    from OCP.TopExp import TopExp_Explorer
    faces = s.Faces()
    em = TopTools_IndexedMapOfShape(); TopExp.MapShapes_s(s.wrapped, TopAbs_EDGE, em)
    own = {}
    for i, f in enumerate(faces):
        ex = TopExp_Explorer(f.wrapped, TopAbs_EDGE)
        while ex.More():
            own.setdefault(em.FindIndex(ex.Current()), set()).add(i); ex.Next()
    sign = {r["index"]: (1 if r["min"] >= -EPS else (-1 if r["max"] < -EPS else 0)) for r in rows}
    lim = math.sin(math.radians(EPS))
    edges, segs = [], []
    for k, fi in own.items():
        if len(fi) != 2:
            continue
        i, j = sorted(fi)
        if sign[i] == sign[j] and sign[i] != 0:
            continue
        e = TopoDS.Edge_s(em.FindKey(k))
        if BRep_Tool.Degenerated_s(e):
            continue
        try:
            t0, t1 = BRep_Tool.Range_s(e)
            sides = []
            for f in (faces[i].wrapped, faces[j].wrapped):
                vals = [_normal_on(f, e, t0 + (t1 - t0) * w) @ d for w in (0.25, 0.5, 0.75)]
                sides.append(min(vals) if abs(min(vals)) > abs(max(vals)) else max(vals))
        except Exception:
            continue
        if (sides[0] >= -lim and sides[1] < -lim) or (sides[1] >= -lim and sides[0] < -lim):
            ce = cq.Edge(e); edges.append(ce)
            pts = [ce.positionAt(w / 8).toTuple() for w in range(9)]
            segs += list(zip(pts[:-1], pts[1:]))
    return edges, segs


def targets(result, kinds=("red", "yellow")):
    return [r["index"] for r in result["faces"] if r["verdict"] in kinds]


def table(result):
    """표 줄: (면 번호 1부터, 최소 각, 판정 글). 빨강 · 노랑 먼저."""
    order = {"red": 0, "yellow": 1, "green": 2, "bottom": 3}
    rows = sorted(result["faces"], key=lambda r: (order[r["verdict"]], r["min"]))
    return [(r["index"] + 1, round(r["min"], 2), NAMES[r["verdict"]], r["verdict"], r["index"]) for r in rows]


# ───────── 「구배 주기」 로 넘기기 ─────────
def add_draft(part, solid, result, angle=None, kinds=("red", "yellow")):
    """빨강 · 노랑 면에 구배 주기 작업을 새로 만든다. 면은 다시 만들어도 찾게 면 참조로, 빼기 방향 · 각은 분석 값 그대로."""
    s = solid if isinstance(solid, cq.Workplane) else cq.Workplane(obj=solid)
    idx = targets(result, kinds)
    if not idx:
        raise RuntimeError("구배를 줄 면(빨강 · 노랑)이 없습니다")
    a = float(angle if angle is not None else max(result["min_angle"], 0.5))
    return M.new_feature(part, "draft", angle=a, sel="", faces=[M.face_ref(s, i) for i in idx], pull=list(result["pull"]))


_orig_apply = M._apply


def _apply(solid, f, ctx):
    p = f["params"]
    if f["type"] != "draft" or not (p.get("faces") or p.get("pull")) or solid is None:
        return _orig_apply(solid, f, ctx)
    import hutia_molding as MO
    q = M.resolved_params(f, ctx["env"])
    fs = [M.find_face(solid, r) for r in q.get("faces") or []] or "auto"
    nz = q.get("neutral", "")
    rep = []
    out = MO.draft(solid, q["angle"], fs, pull=tuple(q.get("pull") or (0, 0, 1)), neutral=None if nz in ("", None) else float(nz), report=rep)
    if rep:
        ctx.setdefault("warn", {})[f["id"]] = " · ".join(rep)
    return out, None


if not getattr(M._apply, "_draft_faces", False):
    _apply._draft_faces = True
    M._apply = _apply
