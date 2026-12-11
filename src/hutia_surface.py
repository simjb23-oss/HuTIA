# 휴티아 곡면(0.6) — 스플라인 · 부드러운 로프트 · 경계 곡면 · 면 메우기 · 곡률 연속(G2) 블렌드 + 곡면 점검(곡률 · 제브라 · 틈 · 꺾임) (박철중)
# OCC 를 바로 쓴다(cadquery 는 겉감만). 네트워크 · 파일 쓰기 없음.
#   spline(pts, closed)                      점들을 지나는 B-스플라인 선(Edge)
#   superellipse(a, b, n, z, rot, m)         둥근 사각 단면(n=2 타원, 클수록 네모) — 원액기 겉 커버 단면
#   smooth_loft(wires, apex=None, solid=True) 단면들을 잇는 로프트(OCC ThruSections — 열린 단면 · 단면 수가 많을 때)
#   skin_surface(sections, apex) / skin_solid  닫힌 단면들 → 둘레 방향 주기 B-스플라인(진짜 C2, 이음매도 G2). 겉 커버는 이것으로
#   boundary_surface(edges)                  2~4개 경계 선으로 둘러싼 면(쿤스 면처럼)
#   fill_surface(boundary, points, cont)     구멍 메우기 — boundary = [(edge, 이웃 면 | None)], 이웃 면과 G0/G1
#   g2_blend(solid, edges, d)                곡률 연속 필렛: 모서리를 5차 베지어(양 끝 곡률 = 이웃 면 곡률) 단면으로 깎거나 채운다
#   continuity(solid) / edge_continuity(...) 면과 면 사이 틈(G0 mm) · 꺾임(G1 °) · 곡률 차(G2 1/mm)
#   curvature_points(solid, pts, fids)       점마다 주곡률(k1, k2) · 평균 · 가우스 곡률 — 곡률 색 지도
#   zebra(normals, view, n)                  제브라 줄무늬 값(0/1) — 줄이 끊기면 G0, 꺾이면 G1, 굵기가 튀면 G2 가 아니다
import math

import numpy as np
import cadquery as cq
from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections, BRepOffsetAPI_MakeFilling
from OCP.GeomAbs import GeomAbs_C0, GeomAbs_G1, GeomAbs_C2
from OCP.BRepLProp import BRepLProp_SLProps
from OCP.BRepAdaptor import BRepAdaptor_Surface, BRepAdaptor_Curve
from OCP.BRep import BRep_Tool
from OCP.ShapeAnalysis import ShapeAnalysis_Surface
from OCP.TopExp import TopExp
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_REVERSED
from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Pnt, gp_Dir, gp_Vec
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex

CONT = {"G0": GeomAbs_C0, "G1": GeomAbs_G1}
_TOL = 1e-3  # 블렌드 불리언 퍼지 값(mm)


# ───────── 선 · 단면 ─────────
def spline(pts, closed=False):
    vs = [cq.Vector(*p) if not isinstance(p, cq.Vector) else p for p in pts]
    return cq.Edge.makeSpline(vs, periodic=bool(closed))


def superellipse(a, b, n=2.0, z=0.0, rot=0.0, m=32, cx=0.0, cy=0.0):
    """|x/a|^n + |y/b|^n = 1 을 m 점으로 지나는 닫힌 스플라인(Wire). n=2 타원, n→∞ 직사각."""
    c0, s0 = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    pts = []
    for i in range(m):
        t = 2 * math.pi * i / m; c, s = math.cos(t), math.sin(t)
        x = a * math.copysign(abs(c) ** (2.0 / n), c); y = b * math.copysign(abs(s) ** (2.0 / n), s)
        pts.append(cq.Vector(cx + c0 * x - s0 * y, cy + s0 * x + c0 * y, z))
    return cq.Wire.assembleEdges([spline(pts, closed=True)])


# ───────── B-스플라인 직접 짜기(주기 곡면) ─────────
def _interp(points, params, periodic):
    """점들을 지나는 3차 B-스플라인 → (조절점, 매듭, 겹침, 차수). periodic 이면 매개변수는 [0, 1) 에 n 개."""
    from OCP.GeomAPI import GeomAPI_Interpolate
    from OCP.TColgp import TColgp_HArray1OfPnt
    from OCP.TColStd import TColStd_HArray1OfReal
    n = len(points); arr = TColgp_HArray1OfPnt(1, n)
    for i, p in enumerate(points):
        arr.SetValue(i + 1, gp_Pnt(*map(float, p)))
    ps = list(params) + ([1.0] if periodic else [])
    pr = TColStd_HArray1OfReal(1, len(ps))
    for i, t in enumerate(ps):
        pr.SetValue(i + 1, float(t))
    it = GeomAPI_Interpolate(arr, pr, bool(periodic), 1e-6); it.Perform()
    if not it.IsDone():
        raise RuntimeError("점을 지나는 곡선을 만들지 못했습니다(겹친 점이 있는지 보세요)")
    c = it.Curve()
    if c.IsPeriodic():  # 주기 곡선은 펼친(끝이 맞물린) 꼴로 — 곡면 조절점 격자를 단면마다 똑같은 모양으로 맞추기 쉽다(모양은 같고 C2 그대로)
        c.SetNotPeriodic()
    poles = [np.array([c.Pole(i).X(), c.Pole(i).Y(), c.Pole(i).Z()]) for i in range(1, c.NbPoles() + 1)]
    return poles, [c.Knot(i) for i in range(1, c.NbKnots() + 1)], [c.Multiplicity(i) for i in range(1, c.NbKnots() + 1)], c.Degree()


def _periodic(points):
    """균일 주기 3차 B-스플라인 보간: 점 m 개 → 조절점 m 개(매듭 0, 1/m, …, 1 겹침 1). (Q[j-1] + 4Q[j] + Q[j+1]) / 6 = P[j] 를 푼다 — 이음매도 C2."""
    P = np.array(points, float); m = len(P)
    A = np.zeros((m, m))
    for j in range(m):
        A[j, (j - 1) % m] = 1 / 6; A[j, j] = 4 / 6; A[j, (j + 1) % m] = 1 / 6
    Q = np.linalg.solve(A, P)
    return list(Q), [j / m for j in range(m + 1)], [1] * (m + 1), 3


def _pole_shift(Q, P, uk):
    """OCC 주기 곡선이 조절점 번호를 어디서부터 세는지 — 매듭에서 값이 점과 맞도록 돌려 맞춘다."""
    from OCP.Geom import Geom_BSplineCurve
    from OCP.TColgp import TColgp_Array1OfPnt
    best = None
    for sft in range(-2, 3):
        R = np.roll(np.array(Q), sft, axis=0)
        arr = TColgp_Array1OfPnt(1, len(R))
        for i, q in enumerate(R):
            arr.SetValue(i + 1, gp_Pnt(*map(float, q)))
        c = Geom_BSplineCurve(arr, _arr(uk), _arr([1] * len(uk), int), 3, True)
        e = max(np.linalg.norm(np.array([c.Value(uk[j]).X(), c.Value(uk[j]).Y(), c.Value(uk[j]).Z()]) - P[j]) for j in range(len(P)))
        if best is None or e < best[0]:
            best = (e, sft)
    return best[1]


def _arr(x, kind=float):
    from OCP.TColStd import TColStd_Array1OfReal, TColStd_Array1OfInteger
    a = (TColStd_Array1OfReal if kind is float else TColStd_Array1OfInteger)(1, len(x))
    for i, v in enumerate(x):
        a.SetValue(i + 1, kind(v))
    return a


def _bsurf(grid, uk, um, ud, vk, vm, vd, uper, vper=False):
    from OCP.TColgp import TColgp_Array2OfPnt
    from OCP.Geom import Geom_BSplineSurface
    nu, nv = len(grid), len(grid[0])
    g = TColgp_Array2OfPnt(1, nu, 1, nv)
    for i in range(nu):
        for j in range(nv):
            g.SetValue(i + 1, j + 1, gp_Pnt(*map(float, grid[i][j])))
    srf = Geom_BSplineSurface(g, _arr(uk), _arr(vk), _arr(um, int), _arr(vm, int), ud, vd, bool(uper), bool(vper))
    if uper:  # 모양 · C2 는 그대로 두고 끝이 맞물린 보통 꼴로(OCC 불리언이 주기 곡면을 잘 못 다룸)
        srf.SetUNotPeriodic()
    return srf


def _chord_params(rows):
    """단면 사이 평균 거리로 v 매개변수(0~1)."""
    c = [np.mean([np.linalg.norm(np.array(a) - np.array(b)) for a, b in zip(r0, r1)]) for r0, r1 in zip(rows, rows[1:])]
    t = np.concatenate([[0], np.cumsum(c)]); return list(t / t[-1])


def _pts_of(sec, m):
    """단면(점 목록 · Wire · Edge) → 둘레 m 점(매개변수 같은 간격)."""
    if isinstance(sec, (list, tuple)) and len(sec) and not hasattr(sec[0], "wrapped"):
        return [np.array(p, float) for p in sec]
    w = sec if isinstance(sec, cq.Wire) else cq.Wire.assembleEdges([sec])
    return [np.array(w.positionAt(j / m).toTuple()) for j in range(m)]


def skin_surface(sections, apex=None, m=32, v_params=None):
    """닫힌 단면들(아래→위) → 둘레 방향 주기 3차 B-스플라인 면 하나. apex 를 주면 맨 위를 그 점으로 모은다(돔, 극점).
    단면 점은 같은 각도 순서로 맞춰 준다(첫 점 = 같은 쪽). 둘레 · 높이 모두 C2 라 곡률이 이어진다."""
    rows = [_pts_of(s, m) for s in sections]
    m = len(rows[0])
    if any(len(r) != m for r in rows):
        raise ValueError("단면마다 점 수가 같아야 합니다")
    cur = [_periodic(r) for r in rows]
    uk, um, ud = cur[0][1], cur[0][2], cur[0][3]
    sft = _pole_shift(cur[0][0], rows[0], uk)
    P = [list(np.roll(np.array(c[0]), sft, axis=0)) for c in cur]
    if apex is not None:
        P.append([np.array(apex, float)] * len(P[0]))
        rows = rows + [[np.array(apex, float)] * m]
    vp = v_params or _chord_params(rows)
    cols = [_interp([P[k][j] for k in range(len(P))], vp, False) for j in range(len(P[0]))]
    vk, vm, vd = cols[0][1], cols[0][2], cols[0][3]
    srf = _bsurf([c[0] for c in cols], uk, um, ud, vk, vm, vd, True)
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    return cq.Face(BRepBuilderAPI_MakeFace(srf, 1e-7).Face())


def _sew_solid(faces, tol=1e-4):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Sewing, BRepBuilderAPI_MakeSolid
    from OCP.ShapeFix import ShapeFix_Solid
    sw = BRepBuilderAPI_Sewing(tol)
    for f in faces:
        sw.Add(f.wrapped if hasattr(f, "wrapped") else f)
    sw.Perform()
    sh = sw.SewedShape()
    from OCP.TopAbs import TopAbs_SHELL
    from OCP.TopExp import TopExp_Explorer
    ex = TopExp_Explorer(sh, TopAbs_SHELL)
    if not ex.More():
        raise RuntimeError("면들을 닫힌 껍질로 꿰매지 못했습니다")
    so = BRepBuilderAPI_MakeSolid(TopoDS.Shell_s(ex.Current())).Solid()
    fx = ShapeFix_Solid(so); fx.Perform()
    return cq.Solid(fx.Solid())


def skin_solid(sections, apex=None, m=32, v_params=None):
    """skin_surface + 바닥(첫 단면 평면) → 닫힌 입체. apex 가 없으면 맨 위도 평면으로 닫는다."""
    side = skin_surface(sections, apex, m, v_params)
    caps = []
    for e in side.Edges():
        if e.IsClosed() and not BRep_Tool.Degenerated_s(TopoDS.Edge_s(e.wrapped)) and e.Length() > 1e-3:
            if any(e.wrapped.IsSame(x.wrapped) for x in side.Edges() if False):
                continue
            w = cq.Wire.assembleEdges([e])
            try:
                caps.append(cq.Face.makeFromWires(w))
            except Exception:
                pass
    caps = [c for c in caps if c.geomType() == "PLANE"]
    return _sew_solid([side] + caps)


# ───────── 곡면 만들기 ─────────
def smooth_loft(wires, apex=None, solid=True, max_degree=8):
    """단면 wire 들을 C2 로 잇는다(OCC ThruSections + 매끈하게). apex=(x, y, z) 면 맨 끝을 한 점으로 모아 돔(극점까지 한 면)."""
    ts = BRepOffsetAPI_ThruSections(bool(solid), False, 1e-6)
    ts.SetSmoothing(True); ts.SetContinuity(GeomAbs_C2); ts.SetMaxDegree(int(max_degree)); ts.CheckCompatibility(True)
    for w in wires:
        ts.AddWire((w.wrapped if hasattr(w, "wrapped") else w))
    if apex is not None:
        ts.AddVertex(BRepBuilderAPI_MakeVertex(gp_Pnt(*apex)).Vertex())
    ts.Build()
    if not ts.IsDone():
        raise RuntimeError("로프트를 만들지 못했습니다 — 단면 점 수 · 방향을 맞춰 주세요")
    sh = cq.Shape.cast(ts.Shape())
    return sh


def boundary_surface(edges):
    """2~4개 경계 선 → 그 안을 채우는 면(선은 이어져 닫혀 있어야 함)."""
    mf = BRepOffsetAPI_MakeFilling(3, 15, 2, False, 1e-5, 1e-4, 1e-2, 0.1, 8, 9)
    for e in edges:
        mf.Add((e.wrapped if hasattr(e, "wrapped") else e), GeomAbs_C0, True)
    mf.Build()
    if not mf.IsDone():
        raise RuntimeError("경계 곡면을 만들지 못했습니다 — 경계 선이 닫혀 있는지 보세요")
    return cq.Face(mf.Shape())


def fill_surface(boundary, points=(), cont="G1"):
    """구멍 메우기. boundary = [(edge, 이웃 면 또는 None)…], 이웃 면이 있으면 그 면과 cont(G0 · G1)로 잇는다. points = 지나야 할 점."""
    if cont not in CONT:
        raise ValueError("메우기 이음은 G0 · G1 만 됩니다(OCC 메우기는 G2 를 못 함 — 곡률 연속은 g2_blend)")
    mf = BRepOffsetAPI_MakeFilling(3, 15, 2, False, 1e-5, 1e-4, 1e-2, 0.1, 8, 9)
    for e, f in boundary:
        e = e.wrapped if hasattr(e, "wrapped") else e
        if f is None:
            mf.Add(e, GeomAbs_C0, True)
        else:
            mf.Add(e, (f.wrapped if hasattr(f, "wrapped") else f), CONT[cont], True)
    for p in points:
        mf.Add(gp_Pnt(*p))
    mf.Build()
    if not mf.IsDone():
        raise RuntimeError("면을 메우지 못했습니다")
    return cq.Face(mf.Shape()), {"G0": mf.G0Error(), "G1": mf.G1Error()}


# ───────── 면 계산 도구 ─────────
def _faces_of_edges(shape):
    m = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(shape, TopAbs_EDGE, TopAbs_FACE, m)
    return m


def _edge_faces(m, edge):
    i = m.FindIndex(edge)
    if i == 0:
        return []
    out = []
    for f in m.FindFromIndex(i):
        out.append(TopoDS.Face_s(f))
    return out


class _Surf:
    """면 하나 — 점 투영 · 법선(면 방향 반영) · 주곡률."""
    def __init__(self, face):
        self.face = face
        self.rev = face.Orientation() == TopAbs_REVERSED
        self.ad = BRepAdaptor_Surface(face)
        self.sas = ShapeAnalysis_Surface(BRep_Tool.Surface_s(face))

    def uv(self, p):
        q = self.sas.ValueOfUV(gp_Pnt(*p), 1e-6)
        return q.X(), q.Y()

    def at(self, u, v):
        """→ (점, 바깥 법선, k1, k2, 주방향1, 주방향2). 곡률 부호: 바깥 법선 쪽으로 휘면 +."""
        pr = BRepLProp_SLProps(self.ad, u, v, 2, 1e-7)
        P = pr.Value(); p = np.array([P.X(), P.Y(), P.Z()])
        if not pr.IsNormalDefined():
            return p, None, 0.0, 0.0, None, None
        N = pr.Normal(); n = np.array([N.X(), N.Y(), N.Z()])
        s = -1.0 if self.rev else 1.0
        n = n * s
        if pr.IsCurvatureDefined():
            k1, k2 = pr.MaxCurvature() * s, pr.MinCurvature() * s
            if pr.IsUmbilic():
                d1 = d2 = None
            else:
                a, b = gp_Dir(), gp_Dir()
                pr.CurvatureDirections(a, b)
                d1 = np.array([a.X(), a.Y(), a.Z()]); d2 = np.array([b.X(), b.Y(), b.Z()])
        else:
            k1 = k2 = 0.0; d1 = d2 = None
        return p, n, k1, k2, d1, d2

    def kn(self, u, v, d):
        """방향 d(접평면) 의 법곡률(바깥 법선 쪽 +)."""
        p, n, k1, k2, d1, d2 = self.at(u, v)
        if n is None:
            return 0.0
        if d1 is None:  # 배꼽점(구 · 평면) — 모든 방향 같음
            return k1
        c = float(np.dot(d, d1)); s2 = 1 - c * c
        return k1 * c * c + k2 * s2


def _sample_edge(edge, n):
    c = BRepAdaptor_Curve(edge)
    t0, t1 = c.FirstParameter(), c.LastParameter()
    out = []
    for i in range(n):
        t = t0 + (t1 - t0) * (i + 0.5) / n
        p = gp_Pnt(); v = gp_Vec()
        c.D1(t, p, v)
        d = np.array([v.X(), v.Y(), v.Z()]); L = np.linalg.norm(d)
        out.append((np.array([p.X(), p.Y(), p.Z()]), d / L if L > 0 else d))
    return out


def edge_continuity(face_a, face_b, edge, n=16):
    """모서리 하나에서 두 면의 이음 — {"gap": mm, "angle": °, "dk": 1/mm, "ka", "kb"}(가장 나쁜 값)."""
    A, B = _Surf(face_a), _Surf(face_b)
    gap = ang = dk = 0.0; kas, kbs = [], []
    seam = face_a.IsSame(face_b)
    for p, t in _sample_edge(edge, n):
        if seam:  # 주기 곡면의 이음매 — 같은 점을 매개변수 양 끝에서 본다
            u, v = A.uv(p)
            ad = A.ad
            cand = [(ad.FirstUParameter(), ad.LastUParameter(), v, v), (u, u, ad.FirstVParameter(), ad.LastVParameter())]
            def miss(c):  # 이음매 양쪽 두 점이 모서리 점에 얼마나 가까운가
                return max(np.linalg.norm(A.at(c[0], c[2])[0] - p), np.linalg.norm(A.at(c[1], c[3])[0] - p))
            ua, ub, va, vb = min(cand, key=miss)
            pa, na, *_ = A.at(ua, va); pb, nb, *_ = A.at(ub, vb)
            if na is None or nb is None:
                continue
            d = np.cross(na, t); d /= max(np.linalg.norm(d), 1e-12)
            ka, kb = A.kn(ua, va, d), A.kn(ub, vb, d)
        else:
            ua, va = A.uv(p); ub, vb = B.uv(p)
            pa, na, *_ = A.at(ua, va); pb, nb, *_ = B.at(ub, vb)
            if na is None or nb is None:
                continue
            d = np.cross(na, t); d /= max(np.linalg.norm(d), 1e-12)
            ka, kb = A.kn(ua, va, d), B.kn(ub, vb, d)
        gap = max(gap, float(np.linalg.norm(pa - pb)))
        ang = max(ang, math.degrees(math.acos(max(-1.0, min(1.0, float(np.dot(na, nb)))))))
        dk = max(dk, abs(ka - kb)); kas.append(ka); kbs.append(kb)
    return {"gap": gap, "angle": ang, "dk": dk, "ka": float(np.mean(kas)) if kas else 0.0, "kb": float(np.mean(kbs)) if kbs else 0.0, "seam": seam}


def grade(r, tol_gap=0.01, tol_ang=0.5, tol_k=None):
    """G0 · G1 · G2 등급(꺾인 모서리는 「날카로움」). tol_k 는 곡률 차 허용(기본: 두 면 곡률 크기의 10% 또는 0.002/mm)."""
    if r["gap"] > tol_gap:
        return "틈"
    if r["angle"] > tol_ang:
        return "날카로움" if r["angle"] > 5 else "꺾임(G0)"
    tk = tol_k if tol_k is not None else max(0.002, 0.1 * max(abs(r["ka"]), abs(r["kb"])))
    return "G2" if r["dk"] <= tk else "G1"


def continuity(solid, n=16, skip_sharp=False):
    """입체(또는 면 묶음)의 모든 모서리 이음 표 — [{"edge": 번호, "faces": (i, j), "len", "gap", "angle", "dk", "grade"}…]."""
    sh = solid.val() if hasattr(solid, "val") else solid
    shape = sh.wrapped
    m = _faces_of_edges(shape)
    faces = sh.Faces(); fidx = {}
    for i, f in enumerate(faces):
        fidx.setdefault(f.hashCode() if hasattr(f, "hashCode") else hash(f), []).append(i)
    rows = []
    for ei, e in enumerate(sh.Edges()):
        fs = _edge_faces(m, e.wrapped)
        if not fs:
            continue
        if BRep_Tool.Degenerated_s(TopoDS.Edge_s(e.wrapped)):
            continue
        fa = fs[0]; fb = fs[1] if len(fs) > 1 else fs[0]
        if len(fs) == 1 and not BRep_Tool.IsClosed_s(TopoDS.Edge_s(e.wrapped), fa):
            continue  # 열린 가장자리(겉면 하나뿐)
        ia = next((i for i, f in enumerate(faces) if f.wrapped.IsSame(fa)), -1)
        ib = next((i for i, f in enumerate(faces) if f.wrapped.IsSame(fb)), -1)
        r = edge_continuity(fa, fb, TopoDS.Edge_s(e.wrapped), n)
        r.update(edge=ei, faces=(ia, ib), len=e.Length(), grade=grade(r))
        if skip_sharp and r["grade"] == "날카로움":
            continue
        rows.append(r)
    return rows


def curvature_points(solid, pts, fids):
    """화면 점마다(그 점이 속한 면 번호 fids) 주곡률 → (k1, k2, 평균, 가우스) 배열."""
    sh = solid.val() if hasattr(solid, "val") else solid
    faces = sh.Faces(); cache = {}
    out = np.zeros((len(pts), 4))
    for i, (p, fi) in enumerate(zip(pts, fids)):
        if fi < 0 or fi >= len(faces):
            continue
        S = cache.get(fi) or cache.setdefault(fi, _Surf(faces[fi].wrapped))
        u, v = S.uv(p)
        _, n, k1, k2, _, _ = S.at(u, v)
        out[i] = (k1, k2, 0.5 * (k1 + k2), k1 * k2)
    return out


def normals_points(solid, pts, fids):
    """화면 점마다 곡면의 정확한 바깥 법선(삼각형 법선이 아니라) — 제브라 · 반사 검사용."""
    sh = solid.val() if hasattr(solid, "val") else solid
    faces = sh.Faces(); cache = {}
    out = np.zeros((len(pts), 3))
    for i, (p, fi) in enumerate(zip(pts, fids)):
        if fi < 0 or fi >= len(faces):
            continue
        S = cache.get(fi) or cache.setdefault(fi, _Surf(faces[fi].wrapped))
        u, v = S.uv(p)
        _, n, *_ = S.at(u, v)
        if n is not None:
            out[i] = n
    return out


def zebra_phase(normals, view, n=12):
    """제브라 연속 값(0 ~ 2n): 정수 부분이 짝수면 흰 줄, 홀수면 검은 줄 — 화면이 이 값을 삼각형 안에서 이어 칠하면 줄 경계가 매끈하다."""
    v = np.asarray(view, float); v = v / np.linalg.norm(v)
    N = np.asarray(normals, float)
    r = v[None, :] - 2 * (N @ v)[:, None] * N
    up = np.array([0.0, 0.0, 1.0]) if abs(v[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    t = np.arcsin(np.clip(r @ up, -1, 1))
    return (t / math.pi + 0.5) * n * 2


def zebra(normals, view, n=12):
    """제브라(반사 줄무늬): 시선 v 에 대한 반사 방향 r = v - 2(v·n)n 의 높이각을 n 줄로 나눠 0/1. 줄은 G1 에서 꺾이지 않고, G2 에서 굵기가 매끈하다."""
    v = np.asarray(view, float); v = v / np.linalg.norm(v)
    N = np.asarray(normals, float)
    r = v[None, :] - 2 * (N @ v)[:, None] * N
    up = np.array([0.0, 0.0, 1.0]) if abs(v[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    t = np.arcsin(np.clip(r @ up, -1, 1))  # -π/2 ~ π/2
    return (np.floor((t / math.pi + 0.5) * n * 2) % 2).astype(np.uint8)


# ───────── 곡률 연속(G2) 블렌드 ─────────
def _bezier5(P0, T0, k0, n0, P5, T5, k5, n5, a0, a5):
    """양 끝 위치 · 접선(곡선 진행 방향) · 법곡률(면 법선 n 쪽 +) 을 맞춘 5차 베지어 조절점 6개."""
    P1 = P0 + a0 * T0
    P2 = P1 + a0 * T0 + (k0 * a0 * a0 / 0.8) * n0
    P4 = P5 - a5 * T5
    P3 = P4 - a5 * T5 + (k5 * a5 * a5 / 0.8) * n5
    return [P0, P1, P2, P3, P4, P5]


def _bezier_edge(ctrl):
    from OCP.TColgp import TColgp_Array1OfPnt
    from OCP.Geom import Geom_BezierCurve
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
    arr = TColgp_Array1OfPnt(1, len(ctrl))
    for i, p in enumerate(ctrl):
        arr.SetValue(i + 1, gp_Pnt(*map(float, p)))
    return cq.Edge(BRepBuilderAPI_MakeEdge(Geom_BezierCurve(arr)).Edge())


def _project(S, p):
    u, v = S.uv(p)
    q, n, *_ = S.at(u, v)
    return q, n, (u, v)


def _profile(SA, SB, p, t, d, tension=0.3, signs=None, pts_only=False):
    """모서리 위 점 p(접선 t)에서 단면 하나: 면 A · B 쪽으로 d 만큼 물러난 두 점을 G2 베지어로 잇고, 모서리 바깥 점으로 닫는다."""
    pa0, na0, *_ = _project(SA, p); pb0, nb0, *_ = _project(SB, p)
    ta = np.cross(t, na0); tb = np.cross(nb0, t)  # 모서리에서 각 면 안쪽으로(바깥 법선 기준)
    # 방향이 면 안쪽이 맞는지: 조금 가 본 점이 면 위(투영 거리 작음)인 쪽으로
    def inward(S, n0, tt):
        for sgn in (1, -1):
            q, _, _ = _project(S, p + sgn * 0.3 * d * tt)
            if np.linalg.norm(q - (p + sgn * 0.3 * d * tt)) < 0.05 * d and _on_face(S, q):
                return sgn * tt
        return tt
    ta = ta / np.linalg.norm(ta); tb = tb / np.linalg.norm(tb)
    if signs is None:  # 모서리 가운데에서 한 번 정한다(끝 단면은 면 밖이라 판정이 틀림)
        signs = (1.0 if np.dot(inward(SA, na0, ta), ta) > 0 else -1.0, 1.0 if np.dot(inward(SB, nb0, tb), tb) > 0 else -1.0)
    ta, tb = signs[0] * ta, signs[1] * tb
    PA, nA, uvA = _project(SA, p + d * ta)
    PB, nB, uvB = _project(SB, p + d * tb)
    # 끝점에서 곡선 진행 방향(모서리 쪽으로) = 접평면 위로 (p - PA) 를 눕힌 것
    TA = (p - PA) - np.dot(p - PA, nA) * nA; TA /= np.linalg.norm(TA)
    TB = (PB - p) - np.dot(PB - p, nB) * nB; TB /= np.linalg.norm(TB)
    kA = SA.kn(*uvA, TA); kB = SB.kn(*uvB, TB)
    a = tension * d
    ctrl = _bezier5(PA, TA, kA, nA, PB, TB, kB, nB, a, a)
    Q = p - 0.25 * d * (ta + tb) / np.linalg.norm(ta + tb)  # 모서리 너머(깎을 때 입체 밖 · 채울 때 입체 안)
    if pts_only:
        return ctrl, Q, 0.5 * (PA + PB), signs
    bez = _bezier_edge(ctrl)
    w = cq.Wire.assembleEdges([bez, cq.Edge.makeLine(cq.Vector(*PB), cq.Vector(*Q)), cq.Edge.makeLine(cq.Vector(*Q), cq.Vector(*PA))])
    mid = 0.5 * (PA + PB)
    return w, mid, signs


def _into_face(face, edge, t, n):
    """모서리에서 면 안쪽(재료 쪽) 접선 방향. OCC 규칙: 면 바깥 법선 쪽에서 볼 때 면은 (면 안에서 정한 방향의) 모서리 왼쪽 = n × t."""
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_FORWARD
    ex = TopExp_Explorer(face, TopAbs_EDGE); ori = None
    while ex.More():
        if ex.Current().IsSame(edge):
            ori = ex.Current().Orientation(); break
        ex.Next()
    tt = t if ori == TopAbs_FORWARD else -t  # 탐색기가 준 방향에는 면 방향(뒤집힘)이 이미 들어 있다
    d = np.cross(n, tt)
    return d / max(np.linalg.norm(d), 1e-12)


def _signs(SA, SB, edge, p, t):
    """_profile 의 ta · tb(모서리 접선과 법선의 외적)를 면 안쪽으로 맞출 부호."""
    _, na, _ = _project(SA, p); _, nb, _ = _project(SB, p)
    ta = np.cross(t, na); tb = np.cross(nb, t)
    da = _into_face(SA.face, edge, t, na); db = _into_face(SB.face, edge, t, nb)
    return (1.0 if np.dot(ta, da) > 0 else -1.0, 1.0 if np.dot(tb, db) > 0 else -1.0)


def _on_face(S, q):
    from OCP.BRepClass import BRepClass_FaceClassifier
    from OCP.TopAbs import TopAbs_OUT
    u, v = S.uv(q)
    from OCP.gp import gp_Pnt2d
    fc = BRepClass_FaceClassifier(S.face, gp_Pnt2d(u, v), 1e-6)
    return fc.State() != TopAbs_OUT


def _closed_tool(SA, SB, ew, d, N, signs):
    """닫힌 모서리 한 바퀴 → 깎을(채울) 입체: 베지어 블렌드 면(둘레 주기 B-스플라인 × 5차 베지어) + 바깥 점으로 닫는 곧은 면 두 장."""
    c = BRepAdaptor_Curve(ew); t0, t1 = c.FirstParameter(), c.LastParameter()
    tracks = [[] for _ in range(7)]; mids = []
    for i in range(N):
        tt = t0 + (t1 - t0) * i / N
        p = gp_Pnt(); v = gp_Vec(); c.D1(tt, p, v)
        P = np.array([p.X(), p.Y(), p.Z()]); T = np.array([v.X(), v.Y(), v.Z()]); T /= np.linalg.norm(T)
        ctrl, Q, mid, _ = _profile(SA, SB, P, T, d, signs=signs, pts_only=True)
        for j, q in enumerate(list(ctrl) + [Q]):
            tracks[j].append(q)
        mids.append(mid)
    cur = [_periodic(tr) for tr in tracks]
    uk, um, ud = cur[0][1], cur[0][2], cur[0][3]
    sft = _pole_shift(cur[0][0], tracks[0], uk)
    cur = [(list(np.roll(np.array(c[0]), sft, axis=0)),) + tuple(c[1:]) for c in cur]
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    def face(idx, deg):
        grid = [[cur[j][0][k] for j in idx] for k in range(len(cur[0][0]))]
        srf = _bsurf(grid, uk, um, ud, [0.0, 1.0], [deg + 1, deg + 1], deg, True)
        return cq.Face(BRepBuilderAPI_MakeFace(srf, 1e-7).Face())
    blend = face([0, 1, 2, 3, 4, 5], 5)
    fa = face([0, 6], 1); fb = face([5, 6], 1)
    return _sew_solid([blend, fa, fb]), mids


def _apply_tool(out, tool, convex):
    """블렌드 도구를 깎거나 붙인다. 블렌드 면은 이웃 면에 접해(접선) 붙어 보통 불리언은 그 자리를 놓치므로 퍼지 값을 바꿔 가며,
    바뀐 부피가 말이 되는 결과만 쓴다 — 도구 부피의 15%~100% 만큼 줄거나(깎기) 늘어야(채우기) 한다(OCC 가 가끔 뒤집히거나 거의 안 깎인 결과를 냄)."""
    v0 = out.Volume(); tv = abs(tool.Volume())
    for tol in (_TOL, 3 * _TOL):
        try:
            r = out.cut(tool, tol=tol) if convex else out.fuse(tool, tol=tol).clean()
        except Exception:
            continue
        dv = (v0 - r.Volume()) if convex else (r.Volume() - v0)
        if r.isValid() and len(r.Solids()) == 1 and 0.15 * tv <= dv <= tv + 1e-3:
            return r
    return None


def _slivers(shape, mids, d):
    """블렌드 둘레에 불리언이 남긴 조각 이음(살짝 꺾인 짧은 모서리)이 다시 할 만큼 나쁜가.
    매끈해 보이는 이음(꺾임 SMOOTH° 아래)이 G2 가 아니거나, 꺾임이 SLIVER_OK° 넘게 보이면 True."""
    pts = np.array(mids); angs = []
    for r in continuity(shape, n=6):
        if r["angle"] < 5.0 and r["grade"] != "G2":
            e = shape.Edges()[r["edge"]]; c = np.array(e.Center().toTuple())
            if np.min(np.linalg.norm(pts - c, axis=1)) < 3 * d + 0.5 * e.Length():
                angs.append(r["angle"])
    return any(a < SMOOTH or a >= SLIVER_OK for a in angs)


SMOOTH = 0.5      # 이보다 덜 꺾인 이음은 매끈해야 할 자리 — G2 가 아니면 꼭 다시 한다
SLIVER_OK = 1.0   # SMOOTH ~ 이 사이 짧은 조각은 받는다 — 커버 기본 치수에서 128 · 200 단면은 실패하고 결국 64 결과(0.6° 조각)를 써서, 다시 하는 16초가 헛일이었다


def g2_blend(solid, edges, d, n=None):
    """곡률 연속 필렛. edges = 입체의 Edge 들, d = 모서리에서 각 면으로 물러나는 거리(mm, 같은 R 둥근 필렛의 약 1.4배가 비슷한 크기).
    볼록 모서리는 깎고 오목 모서리(합친 자리)는 채운다. 닫힌 모서리(원 · 둥근 사각 · 곡면 위 테두리)는 한 바퀴를 주기 곡면으로(이음매 없이 G2).
    불리언이 유효하지 않으면 단면 수를 바꿔 다시 한다."""
    out = solid.val() if hasattr(solid, "val") else solid
    for e in edges:
        ew0 = e.wrapped if hasattr(e, "wrapped") else e
        # 앞 모서리를 깎으면 입체가 바뀐다 — 같은 모서리를 지금 입체에서 다시 찾는다(가운데 점이 가장 가까운 것)
        mid0 = cq.Edge(TopoDS.Edge_s(ew0)).positionAt(0.5)
        cur = min(out.Edges(), key=lambda x: (x.positionAt(0.5) - mid0).Length) if out is not (solid.val() if hasattr(solid, "val") else solid) else cq.Edge(TopoDS.Edge_s(ew0))
        ew = TopoDS.Edge_s(cur.wrapped)
        m = _faces_of_edges(out.wrapped)
        fs = _edge_faces(m, ew)
        if len(fs) < 2:
            raise RuntimeError("두 면이 만나는 모서리만 됩니다")
        SA, SB = _Surf(fs[0]), _Surf(fs[1])
        closed = cur.IsClosed()
        c = BRepAdaptor_Curve(ew); t0, t1 = c.FirstParameter(), c.LastParameter()
        tm = 0.5 * (t0 + t1); p = gp_Pnt(); v = gp_Vec(); c.D1(tm, p, v)
        T = np.array([v.X(), v.Y(), v.Z()]); T /= np.linalg.norm(T)
        signs = _signs(SA, SB, ew, np.array([p.X(), p.Y(), p.Z()]), T)
        done = best = None
        for N in ((n,) if n else ((64, 128, 200) if closed else (8, 12, 16))):
            try:
                if closed:
                    tool, mids = _closed_tool(SA, SB, ew, d, N, signs)
                else:
                    secs, mids = [], []
                    span = t1 - t0
                    for i in range(N + 1):
                        tt = t0 - 0.02 * span + 1.04 * span * i / N  # 양 끝을 조금 넘겨 깎아 자국이 남지 않게
                        c.D1(tt, p, v)
                        P = np.array([p.X(), p.Y(), p.Z()]); T = np.array([v.X(), v.Y(), v.Z()]); T /= np.linalg.norm(T)
                        w, mid, _ = _profile(SA, SB, P, T, d, signs=signs)
                        secs.append(w); mids.append(mid)
                    ts = BRepOffsetAPI_ThruSections(True, False, 1e-6); ts.SetSmoothing(False); ts.CheckCompatibility(False)
                    for w in secs:
                        ts.AddWire(w.wrapped)
                    ts.Build()
                    if not ts.IsDone():
                        continue
                    tool = cq.Shape.cast(ts.Shape())
            except Exception:
                continue
            convex = out.isInside(cq.Vector(*mids[len(mids) // 2]), 1e-6)
            done = _apply_tool(out, tool, convex)
            if done is not None and not _slivers(done, mids, d):
                break
            best = best or done
            done = None
        done = done or best
        if done is None:
            raise RuntimeError("곡률 연속 필렛을 붙이지 못했습니다 — 물러남 거리를 바꿔 보세요")
        out = done
    return cq.Workplane(obj=out)


def edges_by_ref(solid, refs):
    import hutia_model as M
    return M.find_edges(solid, refs)


# ───────── 스윕 · 가변 단면 스윕 (0.9 곡면 모듈 넓히기) ─────────
def sweep_solid(profile, path, frenet=True, scale_end=None, align=True):
    """닫힌 단면 wire 를 길(spline 점 목록 또는 Edge/Wire)을 따라 민 입체. scale_end=k 면 끝 단면이 k 배(가변 단면 — 손잡이 · 배출구)."""
    from OCP.BRepOffsetAPI import BRepOffsetAPI_MakePipeShell
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeWire
    from OCP.gp import gp_Trsf
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    if isinstance(path, (list, tuple)):
        path = spline(path)
    pw = path.wrapped if hasattr(path, "wrapped") else path
    try:
        from OCP.TopoDS import TopoDS as _T
        wire = _T.Wire_s(pw)
    except Exception:
        wire = BRepBuilderAPI_MakeWire(_T.Edge_s(pw)).Wire()
    prof = profile.wrapped if hasattr(profile, "wrapped") else profile
    if align:   # 단면을 길 시작점으로 옮기고 단면 법선을 길 시작 방향에 맞춘다(단면이 비스듬하면 관이 가늘어짐)
        from OCP.gp import gp_Ax1, gp_Dir as _D
        cw = cq.Wire(prof); c = cw.Center(); n = cq.Face.makeFromWires(cw).normalAt(c)
        ew = cq.Wire(wire); p0 = ew.positionAt(0.0); tg = ew.tangentAt(0.0)
        tr = gp_Trsf()
        ax = n.cross(tg)
        if ax.Length > 1e-9:
            ang = math.atan2(ax.Length, n.dot(tg))
            tr.SetRotation(gp_Ax1(gp_Pnt(c.x, c.y, c.z), _D(ax.x, ax.y, ax.z)), ang)
        mv = gp_Trsf(); mv.SetTranslation(gp_Vec(p0.x - c.x, p0.y - c.y, p0.z - c.z))
        prof = TopoDS.Wire_s(BRepBuilderAPI_Transform(prof, mv.Multiplied(tr), True).Shape())
    ps = BRepOffsetAPI_MakePipeShell(wire)
    ps.SetMode(bool(frenet))
    if scale_end is None:
        ps.Add(prof, False, False)
    else:   # 끝에 같은 단면을 k 배로 키운 것을 하나 더 두면 그 사이를 매끈하게 바꿔 간다
        a = cq.Wire(prof)
        c = a.Center()
        t = gp_Trsf(); t.SetScale(gp_Pnt(c.x, c.y, c.z), float(scale_end))
        end_w = TopoDS.Wire_s(BRepBuilderAPI_Transform(prof, t, True).Shape())
        e = cq.Wire(wire); p1 = e.positionAt(1.0); p0 = e.positionAt(0.0)
        mv = gp_Trsf(); mv.SetTranslation(gp_Vec(p1.x - p0.x, p1.y - p0.y, p1.z - p0.z))
        end_w = TopoDS.Wire_s(BRepBuilderAPI_Transform(end_w, mv, True).Shape())
        ps.Add(prof, False, False)
        ps.Add(end_w, False, False)
    ps.Build()
    if not ps.IsDone():
        raise RuntimeError("스윕을 만들지 못했습니다 — 길이 너무 급히 꺾이지 않는지(단면 반지름 < 굽힘 반지름) 보세요")
    ps.MakeSolid()
    return cq.Shape.cast(ps.Shape())
