# 휴티아 연속성 색 지도(정밀판) — 곡면끼리 맞닿은 모서리를 G0 · G1 · G2 로 판정해 색으로 칠한다 (서버_일출 2026-12-11)
#
#   analyze(shape, n=24, ...)      모서리마다 점별 판정 + 등급이 바뀌는 자리를 이분법으로 찾아 「구간」으로 나눈다
#   summary(res)                   한 줄 요약(한국어)
#   rows(res) / to_csv(res, path) / to_json(res, path)   모서리 표(등급별 길이 비율 · 최대 틈 · 꺾임 · 곡률 차)
#   face_grades(res)               면마다 가장 나쁜 「매끈해야 할」 이음 등급
#   to_cont_map(res)               hutia_surf_quality.cont_map 과 같은 모양의 자료 → map_polydata · cont_png 에 그대로 넣을 수 있다
#   png(shape, path, res)          색 지도 그림(화면 없이, vtk)
#
# 판정 기준은 hutia_surface.grade(박철중) · hutia_surf_quality(김춘배)와 같다:
#   틈 > tol_gap(0.01mm) → 「틈」,  꺾임 > tol_ang(0.5°) → 「꺾임(G0)」(sharp_ang 5° 넘으면 「날카로움」 = 일부러 낸 모서리),
#   곡률 차 ≤ max(0.002/mm, 10%) → G2, 아니면 G1.
# surf_quality.cont_map 과 다른 점:
#   1) 면 위 점은 모서리의 2D 곡선(pcurve)으로 바로 구한다(투영 X) — 주기 곡면 이음매 · 넓게 트림된 면에서도 정확하고 빠르다.
#      pcurve 가 없거나 어긋나면 투영으로 되돌아간다.
#   2) 한 모서리 안에서 등급이 바뀌면 그 자리를 이분법으로 찾아(기본 8번 = 길이의 1/(n·256) 안) 등급별 길이 비율을 낸다.
#   3) 「섞인 모서리」(한쪽은 접선으로 붙고 다른 쪽은 꺾인 것)를 따로 표시한다 — 롤링 · 필렛이 끝에서 풀린 곳을 찾는 용도.
#   4) 면 세 개 이상이 붙은 모서리(비다양체)도 「여러 면」으로 따로 센다.
import csv, json, math
import numpy as np
import cadquery as cq
from OCP.BRep import BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
from OCP.BRepLProp import BRepLProp_SLProps
from OCP.GCPnts import GCPnts_AbscissaPoint
from OCP.ShapeAnalysis import ShapeAnalysis_Surface
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_REVERSED, TopAbs_VERTEX
from OCP.TopExp import TopExp
from OCP.TopTools import TopTools_IndexedMapOfShape, TopTools_IndexedDataMapOfShapeListOfShape
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Pnt, gp_Pnt2d, gp_Vec, gp_Dir

# 등급 — 나쁜 것부터. 「SHARP」(일부러 낸 모서리) · 「OPEN」(열린 가장자리) · 「MULTI」(면 3개 이상)는 매끈함 등급 밖.
ORDER = ["GAP", "G0", "G1", "G2"]
KO = {"G2": "G2", "G1": "G1", "G0": "꺾임(G0)", "GAP": "틈", "SHARP": "날카로움", "OPEN": "열림", "MULTI": "여러 면", "NONE": "없음"}
# 색은 hutia_surf_quality.RGB 와 같게(초록 G2 · 노랑 G1 · 빨강 꺾임 · 보라 틈 · 회색 날카로움 · 검정 열림)
RGB = {"G2": (0.10, 0.65, 0.25), "G1": (0.95, 0.70, 0.05), "G0": (0.90, 0.20, 0.10), "GAP": (0.85, 0.0, 0.85),
       "SHARP": (0.55, 0.55, 0.58), "OPEN": (0.05, 0.05, 0.05), "MULTI": (0.10, 0.35, 0.90), "NONE": (0.80, 0.82, 0.85)}


def _sh(s):
    if isinstance(s, cq.Workplane):
        vs = s.vals()
        return vs[0] if len(vs) == 1 else cq.Compound.makeCompound(vs)
    return s


def _wrapped(s):
    s = _sh(s)
    return s.wrapped if hasattr(s, "wrapped") else s


def point_grade(gap, ang, dk, ka, kb, tol_gap=0.01, tol_ang=0.5, sharp_ang=5.0, tol_k=None):
    """점 하나의 등급(hutia_surface.grade 와 같은 기준, 날카로움 문턱만 바꿀 수 있음)."""
    if gap > tol_gap:
        return "GAP"
    if ang > tol_ang:
        return "SHARP" if ang > sharp_ang else "G0"
    tk = tol_k if tol_k is not None else max(0.002, 0.1 * max(abs(ka), abs(kb)))
    return "G2" if dk <= tk else "G1"


class _Side:
    """모서리 한쪽 면 — pcurve 로 (u, v) 를 얻고, 법선 · 방향 곡률을 낸다."""
    def __init__(self, face, edge, alt=False):
        self.face = face
        self.sign = -1.0 if face.Orientation() == TopAbs_REVERSED else 1.0
        self.ad = BRepAdaptor_Surface(face)
        self.sas = None
        e = edge.Reversed() if alt else edge
        try:
            c2, f, l = BRep_Tool.CurveOnSurface_s(TopoDS.Edge_s(e), face, 0.0, 0.0)
            self.c2 = c2 if c2 is not None and not c2.IsNull() else None
        except Exception:
            self.c2 = None
        self.props = BRepLProp_SLProps(self.ad, 2, 1e-7)

    def uv(self, t, p):
        if self.c2 is not None:
            q = self.c2.Value(t)
            u, v = q.X(), q.Y()
            S = self.ad.Value(u, v)
            if np.linalg.norm(np.array([S.X(), S.Y(), S.Z()]) - p) < 1.0:   # pcurve 가 어긋나면 투영으로
                return u, v
        if self.sas is None:
            self.sas = ShapeAnalysis_Surface(BRep_Tool.Surface_s(self.face))
        q = self.sas.ValueOfUV(gp_Pnt(*p), 1e-7)
        return q.X(), q.Y()

    def at(self, u, v):
        pr = self.props
        pr.SetParameters(u, v)
        P = pr.Value(); p = np.array([P.X(), P.Y(), P.Z()])
        if not pr.IsNormalDefined():
            return p, None, None
        N = pr.Normal(); n = np.array([N.X(), N.Y(), N.Z()]) * self.sign
        if not pr.IsCurvatureDefined():
            return p, n, (0.0, 0.0, None)
        k1, k2 = pr.MaxCurvature() * self.sign, pr.MinCurvature() * self.sign
        d1 = None
        if not pr.IsUmbilic():
            a, b = gp_Dir(), gp_Dir()
            pr.CurvatureDirections(a, b)
            d1 = np.array([a.X(), a.Y(), a.Z()])
        return p, n, (k1, k2, d1)

    @staticmethod
    def kn(K, d):
        k1, k2, d1 = K
        if d1 is None:
            return k1
        c = float(np.dot(d, d1))
        return k1 * c * c + k2 * (1 - c * c)


class _EdgeEval:
    def __init__(self, edge, fa, fb, seam, tols):
        self.edge = edge
        self.cv = BRepAdaptor_Curve(edge)
        self.t0, self.t1 = self.cv.FirstParameter(), self.cv.LastParameter()
        self.A = _Side(fa, edge)
        self.B = _Side(fb, edge, alt=seam)          # 이음매면 같은 면의 다른 쪽 pcurve
        self.seam = seam
        self.tols = tols

    def point(self, t):
        P = gp_Pnt(); V = gp_Vec()
        self.cv.D1(t, P, V)
        p = np.array([P.X(), P.Y(), P.Z()]); tg = np.array([V.X(), V.Y(), V.Z()])
        L = np.linalg.norm(tg); tg = tg / L if L > 0 else tg
        ua, va = self.A.uv(t, p); ub, vb = self.B.uv(t, p)
        pa, na, Ka = self.A.at(ua, va); pb, nb, Kb = self.B.at(ub, vb)
        if na is None or nb is None:       # 꼭짓점(뿔 끝) 등 법선이 없는 점
            return None
        d = np.cross(na, tg); d /= max(np.linalg.norm(d), 1e-12)   # 모서리를 가로지르는 방향
        ka, kb = _Side.kn(Ka, d), _Side.kn(Kb, d)
        gap = float(np.linalg.norm(pa - pb))
        ang = math.degrees(math.acos(max(-1.0, min(1.0, float(np.dot(na, nb))))))
        dk = abs(ka - kb)
        g = point_grade(gap, ang, dk, ka, kb, *self.tols)
        return dict(t=t, xyz=p, gap=gap, angle=ang, dk=dk, ka=ka, kb=kb, grade=g)

    def length(self, a, b):
        if b <= a:
            return 0.0
        try:
            return GCPnts_AbscissaPoint.Length_s(self.cv, a, b)
        except Exception:
            P, Q = self.cv.Value(a), self.cv.Value(b)
            return P.Distance(Q)


def _worse(a, b):
    """두 등급 가운데 나쁜 것(SHARP 는 G0 다음으로 본다 — 섞인 모서리에서)."""
    rank = {"GAP": 0, "SHARP": 1, "G0": 2, "G1": 3, "G2": 4}
    return a if rank.get(a, 9) <= rank.get(b, 9) else b


def _edge_faces_map(W):
    m = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(W, TopAbs_EDGE, TopAbs_FACE, m)
    return m


def _faces_of(m, e):
    i = m.FindIndex(e)
    if i == 0:
        return []
    out, seen = [], []
    for f in m.FindFromIndex(i):
        f = TopoDS.Face_s(f)
        if any(f.IsSame(s) for s in seen):   # 이음매 모서리는 같은 면이 두 번 나온다
            continue
        seen.append(f); out.append(f)
    return out


def analyze(shape, n=24, tol_gap=0.01, tol_ang=0.5, sharp_ang=5.0, tol_k=None, refine=8, max_seconds=None, vertices=True, sharp_frac=0.5):
    """→ {"edges": [...], "faces": [면 등급…], "count": {...}, "n_faces", "n_edges", "params", "partial"}
    모서리 한 줄: edge(번호) · faces(i, j) · kind(pair · seam · open · multi) · len · grade · mixed · gap · angle · dk ·
                 frac{등급: 길이 비율} · segments[(t0, t1, 등급, 길이)] · samples[점 판정…]"""
    import time
    T0 = time.time()
    W = _wrapped(shape)
    tols = (tol_gap, tol_ang, sharp_ang, tol_k)
    fmap = TopTools_IndexedMapOfShape(); TopExp.MapShapes_s(W, TopAbs_FACE, fmap)
    emap = TopTools_IndexedMapOfShape(); TopExp.MapShapes_s(W, TopAbs_EDGE, emap)
    m = _edge_faces_map(W)
    nf = fmap.Extent()
    fidx = lambda f: fmap.FindIndex(f) - 1
    edges, partial = [], False
    for ei in range(emap.Extent()):
        if max_seconds and time.time() - T0 > max_seconds:
            partial = True; break
        e = TopoDS.Edge_s(emap(ei + 1))
        if BRep_Tool.Degenerated_s(e):
            continue
        fs = _faces_of(m, e)
        if not fs:
            continue
        cv = BRepAdaptor_Curve(e)
        L = GCPnts_AbscissaPoint.Length_s(cv)
        base = dict(edge=ei, len=L, mixed=False, gap=0.0, angle=0.0, dk=0.0, segments=[], samples=[])
        if len(fs) > 2:
            edges.append(dict(base, faces=tuple(fidx(f) for f in fs), kind="multi", grade="MULTI", frac={"MULTI": 1.0},
                              segments=[(cv.FirstParameter(), cv.LastParameter(), "MULTI", L)]))
            continue
        seam = len(fs) == 1 and BRep_Tool.IsClosed_s(e, fs[0])
        if len(fs) == 1 and not seam:
            edges.append(dict(base, faces=(fidx(fs[0]), fidx(fs[0])), kind="open", grade="OPEN", frac={"OPEN": 1.0},
                              segments=[(cv.FirstParameter(), cv.LastParameter(), "OPEN", L)]))
            continue
        fa, fb = fs[0], (fs[0] if seam else fs[1])
        ev = _EdgeEval(e, fa, fb, seam, tols)
        eps = 1e-3 * (ev.t1 - ev.t0)
        ts = [ev.t0 + eps + (ev.t1 - ev.t0 - 2 * eps) * i / (n - 1) for i in range(n)]
        pts = [q for q in (ev.point(t) for t in ts) if q is not None]
        if not pts:
            continue
        # 등급이 바뀌는 자리를 이분법으로 찾는다
        bounds = [ev.t0]; seg_g = [pts[0]["grade"]]
        for a, b in zip(pts, pts[1:]):
            if a["grade"] != b["grade"]:
                lo, hi, glo = a["t"], b["t"], a["grade"]
                for _ in range(refine):
                    mid = 0.5 * (lo + hi); q = ev.point(mid)
                    if q is None:
                        break
                    if q["grade"] == glo:
                        lo = mid
                    else:
                        hi = mid
                bounds.append(0.5 * (lo + hi)); seg_g.append(b["grade"])
        bounds.append(ev.t1)
        segs = [(bounds[i], bounds[i + 1], seg_g[i], ev.length(bounds[i], bounds[i + 1])) for i in range(len(seg_g))]
        frac = {}
        for s in segs:
            frac[s[2]] = frac.get(s[2], 0.0) + (s[3] / L if L > 0 else 1.0 / len(segs))
        smooth = [g for g in frac if g in ORDER]
        sharp_f = frac.get("SHARP", 0.0)
        if sharp_f >= 0.5 and (not smooth or sharp_f >= sharp_frac):   # 기본 0.5 = surf_quality 와 같게. 0.999 로 두면 매끈한 데가 조금이라도 있으면 「꺾임」
            grade = "SHARP"                                # 일부러 낸 모서리
        else:                                              # 매끈해야 할 이음 — 날카로운 점은 꺾임으로 친다
            gs = ["G0" if g == "SHARP" else g for g in frac]
            grade = min(gs, key=ORDER.index)
        mixed = bool(smooth) and sharp_f > 0.0 or (len({g for g in frac if g in ORDER}) > 1 and "G0" in frac and ("G1" in frac or "G2" in frac))
        edges.append(dict(base, faces=(fidx(fa), fidx(fb)), kind="seam" if seam else "pair", grade=grade, mixed=mixed,
                          gap=max(q["gap"] for q in pts), angle=max(q["angle"] for q in pts), dk=max(q["dk"] for q in pts),
                          frac=frac, segments=segs, samples=pts))
    res = {"edges": edges, "n_faces": nf, "n_edges": emap.Extent(), "partial": partial,
           "params": dict(n=n, tol_gap=tol_gap, tol_ang=tol_ang, sharp_ang=sharp_ang, tol_k=tol_k, refine=refine, sharp_frac=sharp_frac),
           "seconds": round(time.time() - T0, 3)}
    res["faces"] = face_grades(res)
    res["count"] = {g: sum(1 for r in edges if r["grade"] == g) for g in ORDER + ["SHARP", "OPEN", "MULTI"]}
    res["count"]["mixed"] = sum(1 for r in edges if r["mixed"])
    if vertices:
        left = None if not max_seconds else max(1.0, max_seconds - (time.time() - T0))
        res["vertices"], vpart = analyze_vertices(W, res, left)
        res["partial"] = res["partial"] or vpart
        res["vcount"] = {g: sum(1 for v in res["vertices"] if v["grade"] == g) for g in VORDER}
        res["seconds"] = round(time.time() - T0, 3)
    return res


# ───────── 꼭짓점 연속성 ─────────
# 꼭짓점에 붙은 면들을 「매끈해야 할 모서리」(등급 G2 · G1 · G0 · 틈, 섞인 모서리 포함)로 이어 무리를 만들고,
# 무리(면 2개 이상)마다 그 꼭짓점에서 면끼리 틈 · 법선 각 · 곡률(접평면 세 방향 법곡률)을 견준다.
#   VGAP 틈 > tol_gap · VG0 법선이 tol_ang 넘게 벌어짐 · VG1 법선은 같고 곡률이 다름 · VG2 곡률까지 같음
#   VSHARP 매끈한 무리가 없음(날카로운 모서리만 모인 구석) · VSING 법선이 없는 점(뿔 끝 · 극점)이 무리에 있음
VORDER = ["VGAP", "VG0", "VG1", "VG2", "VSHARP", "VSING"]
KO.update({"VGAP": "틈", "VG0": "꺾임(G0)", "VG1": "G1", "VG2": "G2", "VSHARP": "날카로운 구석", "VSING": "특이점"})
RGB.update({"VGAP": RGB["GAP"], "VG0": RGB["G0"], "VG1": RGB["G1"], "VG2": RGB["G2"], "VSHARP": RGB["SHARP"], "VSING": (0.2, 0.6, 0.9)})


def _vertex_face_eval(vtx, face, p):
    """꼭짓점에서 면의 (점, 법선, 곡률) — 꼭짓점 매개변수, 안 되면 투영."""
    sign = -1.0 if face.Orientation() == TopAbs_REVERSED else 1.0
    ad = BRepAdaptor_Surface(face)
    try:
        q = BRep_Tool.Parameters_s(vtx, face); u, v = q.X(), q.Y()
        P = ad.Value(u, v)
        if np.linalg.norm(np.array([P.X(), P.Y(), P.Z()]) - p) > 1.0:
            raise ValueError
    except Exception:
        q = ShapeAnalysis_Surface(BRep_Tool.Surface_s(face)).ValueOfUV(gp_Pnt(*p), 1e-7); u, v = q.X(), q.Y()
    pr = BRepLProp_SLProps(ad, u, v, 2, 1e-7)
    P = pr.Value(); x = np.array([P.X(), P.Y(), P.Z()])
    if not pr.IsNormalDefined():
        return x, None, None
    N = pr.Normal(); nn = np.array([N.X(), N.Y(), N.Z()]) * sign
    if not pr.IsCurvatureDefined():
        return x, nn, (0.0, 0.0, None)
    k1, k2 = pr.MaxCurvature() * sign, pr.MinCurvature() * sign
    d1 = None
    if not pr.IsUmbilic():
        a, b = gp_Dir(), gp_Dir(); pr.CurvatureDirections(a, b); d1 = np.array([a.X(), a.Y(), a.Z()])
    return x, nn, (k1, k2, d1)


def analyze_vertices(W, res, max_seconds=None):
    import time
    T0 = time.time()
    tol_gap, tol_ang = res["params"]["tol_gap"], res["params"]["tol_ang"]
    tol_k = res["params"]["tol_k"]
    emap = TopTools_IndexedMapOfShape(); TopExp.MapShapes_s(W, TopAbs_EDGE, emap)
    fmap = TopTools_IndexedMapOfShape(); TopExp.MapShapes_s(W, TopAbs_FACE, fmap)
    vmap = TopTools_IndexedMapOfShape(); TopExp.MapShapes_s(W, TopAbs_VERTEX, vmap)
    ve = TopTools_IndexedDataMapOfShapeListOfShape(); TopExp.MapShapesAndAncestors_s(W, TopAbs_VERTEX, TopAbs_EDGE, ve)
    egrade = {r["edge"]: r for r in res["edges"]}
    out, partial = [], False
    for vi in range(vmap.Extent()):
        if max_seconds and time.time() - T0 > max_seconds:
            partial = True; break
        vtx = TopoDS.Vertex_s(vmap(vi + 1))
        P = BRep_Tool.Pnt_s(vtx); p = np.array([P.X(), P.Y(), P.Z()])
        k = ve.FindIndex(vtx)
        if k == 0:
            continue
        # 면 무리 나누기(유니온 파인드)
        parent = {}
        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]; a = parent[a]
            return a
        faces_here = set()
        for e in ve.FindFromIndex(k):
            r = egrade.get(emap.FindIndex(e) - 1)
            if r is None:
                continue
            fs = [f for f in r["faces"] if f >= 0]
            for f in fs:
                parent.setdefault(f, f); faces_here.add(f)
            if r["grade"] in ORDER and len(set(fs)) == 2:
                a, b = find(fs[0]), find(fs[1])
                if a != b:
                    parent[a] = b
        groups = {}
        for f in faces_here:
            groups.setdefault(find(f), []).append(f)
        groups = [sorted(g) for g in groups.values() if len(g) >= 2]
        if not groups:
            out.append(dict(vertex=vi, xyz=p, faces=sorted(faces_here), groups=[], grade="VSHARP", gap=0.0, angle=0.0, dk=0.0))
            continue
        worst, sing, gmax, amax, dmax = "VG2", False, 0.0, 0.0, 0.0
        for g in groups:
            ev = [_vertex_face_eval(vtx, TopoDS.Face_s(fmap(f + 1)), p) for f in g]
            if any(e[1] is None for e in ev):
                sing = True
                ev = [e for e in ev if e[1] is not None]
                if len(ev) < 2:
                    continue
            xs = np.array([e[0] for e in ev]); ns = np.array([e[1] for e in ev])
            gap = max(float(np.linalg.norm(a - b)) for a in xs for b in xs)
            ang = max(math.degrees(math.acos(max(-1.0, min(1.0, float(np.dot(a, b)))))) for a in ns for b in ns)
            nb = ns.sum(0); nb /= max(np.linalg.norm(nb), 1e-12)
            t1 = np.cross(nb, [1, 0, 0] if abs(nb[0]) < 0.9 else [0, 1, 0]); t1 /= np.linalg.norm(t1); t2 = np.cross(nb, t1)
            dk, ksz = 0.0, 0.0
            for th in (0.0, math.pi / 3, 2 * math.pi / 3):
                d = math.cos(th) * t1 + math.sin(th) * t2
                ks = []
                for _, nn, K in ev:
                    dd = d - np.dot(d, nn) * nn; dd /= max(np.linalg.norm(dd), 1e-12)
                    ks.append(_Side.kn(K, dd))
                dk = max(dk, max(ks) - min(ks)); ksz = max(ksz, max(abs(x) for x in ks))
            tk = tol_k if tol_k is not None else max(0.002, 0.1 * ksz)
            g_ = "VGAP" if gap > tol_gap else "VG0" if ang > tol_ang else "VG2" if dk <= tk else "VG1"
            if VORDER.index(g_) < VORDER.index(worst):
                worst = g_
            gmax, amax, dmax = max(gmax, gap), max(amax, ang), max(dmax, dk)
        if sing and worst == "VG2":
            worst = "VSING"
        out.append(dict(vertex=vi, xyz=p, faces=sorted(faces_here), groups=groups, grade=worst, gap=gmax, angle=amax, dk=dmax))
    return out, partial


def vertex_summary(res):
    c = res.get("vcount") or {}
    if not c:
        return "꼭짓점 — 안 봄"
    return (f"꼭짓점 {len(res['vertices'])}개 — 매끈해야 할 꼭짓점: G2 {c['VG2']} · G1 {c['VG1']} · 꺾임 {c['VG0']} · 틈 {c['VGAP']}"
            f" (날카로운 구석 {c['VSHARP']} · 특이점 {c['VSING']})")


def vertex_rows(res):
    return [{"꼭짓점": v["vertex"], "x": round(float(v["xyz"][0]), 4), "y": round(float(v["xyz"][1]), 4), "z": round(float(v["xyz"][2]), 4),
             "면": "-".join(map(str, v["faces"])), "등급": KO[v["grade"]], "최대틈mm": round(v["gap"], 5),
             "최대꺾임deg": round(v["angle"], 4), "최대곡률차": round(v["dk"], 6)} for v in res.get("vertices", [])]


def vertices_to_csv(res, path):
    rs = vertex_rows(res)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rs[0].keys()) if rs else ["꼭짓점"])
        w.writeheader(); w.writerows(rs)
    return str(path)


def face_grades(res):
    """면마다 그 면의 매끈해야 할 이음 가운데 가장 나쁜 등급(날카로운 모서리 · 열린 가장자리만 있으면 NONE)."""
    fg = ["NONE"] * res["n_faces"]
    for r in res["edges"]:
        g = r["grade"]
        if g not in ORDER:
            continue
        for fi in set(r["faces"]):
            if 0 <= fi < len(fg) and (fg[fi] not in ORDER or ORDER.index(g) < ORDER.index(fg[fi])):
                fg[fi] = g
    return fg


def summary(res):
    c = res["count"]
    smooth = sum(c[g] for g in ORDER)
    s = (f"연속성 — 매끈해야 할 이음 {smooth}곳: G2 {c['G2']} · G1 {c['G1']} · 꺾임 {c['G0']} · 틈 {c['GAP']}"
         f" (날카로운 모서리 {c['SHARP']} · 열린 가장자리 {c['OPEN']} · 여러 면 {c['MULTI']} · 섞인 모서리 {c['mixed']})")
    if res.get("vcount"):
        c2 = res["vcount"]
        s += f" · 꼭짓점: G2 {c2['VG2']} · G1 {c2['VG1']} · 꺾임 {c2['VG0']} · 틈 {c2['VGAP']}"
    if res.get("partial"):
        s += " [시간 한도로 중간까지]"
    return s


def ok(res, need="G1"):
    """매끈해야 할 이음이 모두 need(G1 또는 G2) 이상이면 True."""
    lim = ORDER.index(need)
    return all(ORDER.index(r["grade"]) >= lim for r in res["edges"] if r["grade"] in ORDER)


def rows(res):
    out = []
    for r in res["edges"]:
        out.append({"모서리": r["edge"], "면": "-".join(map(str, r["faces"])), "종류": r["kind"], "등급": KO[r["grade"]],
                    "섞임": "예" if r["mixed"] else "", "길이mm": round(r["len"], 4), "최대틈mm": round(r["gap"], 5),
                    "최대꺾임deg": round(r["angle"], 4), "최대곡률차": round(r["dk"], 6),
                    "G2%": round(100 * r["frac"].get("G2", 0), 1), "G1%": round(100 * r["frac"].get("G1", 0), 1),
                    "G0%": round(100 * r["frac"].get("G0", 0), 1), "틈%": round(100 * r["frac"].get("GAP", 0), 1),
                    "날카로움%": round(100 * r["frac"].get("SHARP", 0), 1)})
    return out


def to_csv(res, path):
    rs = rows(res)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rs[0].keys()) if rs else ["모서리"])
        w.writeheader(); w.writerows(rs)
    return str(path)


def to_json(res, path):
    def clean(r):
        d = {k: v for k, v in r.items() if k not in ("samples",)}
        d["segments"] = [dict(t0=a, t1=b, grade=g, len=l) for a, b, g, l in r["segments"]]
        return d
    data = {k: v for k, v in res.items() if k not in ("edges", "vertices")}
    data["vertices"] = [dict(v, xyz=[float(x) for x in v["xyz"]]) for v in res.get("vertices", [])]
    data["edges"] = [clean(r) for r in res["edges"]]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1, default=float)
    return str(path)


def edge_polylines(shape, res, step=None):
    """색 칠할 선분 → [(점 배열 k×3, 등급)…]. 구간마다 따로라 한 모서리 안 등급 바뀜이 그대로 보인다."""
    W = _wrapped(shape)
    emap = TopTools_IndexedMapOfShape(); TopExp.MapShapes_s(W, TopAbs_EDGE, emap)
    out = []
    for r in res["edges"]:
        cv = BRepAdaptor_Curve(TopoDS.Edge_s(emap(r["edge"] + 1)))
        for a, b, g, l in r["segments"]:
            k = max(2, int(l / step) + 1) if step else 8
            pts = []
            for i in range(k):
                P = cv.Value(a + (b - a) * i / (k - 1)); pts.append((P.X(), P.Y(), P.Z()))
            col = "G0" if (g == "SHARP" and r["grade"] != "SHARP") else g
            out.append((np.array(pts), col))
    return out


def to_cont_map(res, shape=None):
    """hutia_surf_quality.cont_map 과 같은 모양 → surf_quality.map_polydata / cont_png / show_map 에 그대로 쓸 수 있다.
    samples 는 구간 경계를 촘촘히 넣어 바뀐 자리가 그림에서도 정확히 보이게 한다."""
    W = _wrapped(shape) if shape is not None else None
    emap = None
    if W is not None:
        emap = TopTools_IndexedMapOfShape(); TopExp.MapShapes_s(W, TopAbs_EDGE, emap)
    edges = []
    for r in res["edges"]:
        smp = []
        if emap is not None:
            cv = BRepAdaptor_Curve(TopoDS.Edge_s(emap(r["edge"] + 1)))
            for a, b, g, l in r["segments"]:
                gg = "G0" if (g == "SHARP" and r["grade"] != "SHARP") else g
                for i in range(5):
                    P = cv.Value(a + (b - a) * i / 4); smp.append((np.array([P.X(), P.Y(), P.Z()]), KO[gg]))
        else:
            smp = [(q["xyz"], KO["G0" if q["grade"] == "SHARP" and r["grade"] != "SHARP" else q["grade"]]) for q in r["samples"]]
        edges.append(dict(edge=r["edge"], faces=r["faces"][:2], len=r["len"], grade=KO[r["grade"]], gap=r["gap"],
                          angle=r["angle"], dk=r["dk"], samples=smp))
    cnt = {KO[g]: res["count"][g] for g in ORDER + ["SHARP", "OPEN"]}
    return {"edges": edges, "faces": [KO[g] for g in res["faces"]], "count": cnt, "n_faces": res["n_faces"]}


def png(shape, path, res=None, view=(30, 25), size=(1200, 900)):
    """색 지도 그림(화면 없이). 면 = 가장 나쁜 이음 색(옅게) · 모서리 = 구간별 색(굵게). 범례는 영어(vtk 기본 글꼴)."""
    from vtkmodules.vtkCommonCore import vtkPoints, vtkUnsignedCharArray
    from vtkmodules.vtkCommonDataModel import vtkPolyData, vtkCellArray
    from vtkmodules.vtkRenderingCore import vtkRenderer, vtkRenderWindow, vtkPolyDataMapper, vtkActor, vtkWindowToImageFilter, vtkTextActor
    from vtkmodules.vtkIOImage import vtkPNGWriter
    import vtkmodules.vtkRenderingOpenGL2  # noqa: F401
    import vtkmodules.vtkRenderingFreeType  # noqa: F401
    sh = _sh(shape)
    res = res or analyze(sh)
    bb = sh.BoundingBox(); size_mm = max(bb.xlen, bb.ylen, bb.zlen, 1e-6)

    def colarr(name):
        a = vtkUnsignedCharArray(); a.SetNumberOfComponents(3); a.SetName(name); return a
    fp, fc, fcol = vtkPoints(), vtkCellArray(), colarr("rgb")
    for i, f in enumerate(sh.Faces()):
        try:
            vs, ts = f.tessellate(size_mm / 400, 0.3)
        except Exception:
            continue
        base = fp.GetNumberOfPoints()
        for v in vs:
            fp.InsertNextPoint(v.x, v.y, v.z)
        g = res["faces"][i] if i < len(res["faces"]) else "NONE"
        c = [int(255 * (0.45 * x + 0.55)) for x in RGB[g]]
        for a, b, d in ts:
            fc.InsertNextCell(3); fc.InsertCellPoint(base + a); fc.InsertCellPoint(base + b); fc.InsertCellPoint(base + d)
            fcol.InsertNextTuple3(*c)
    pd = vtkPolyData(); pd.SetPoints(fp); pd.SetPolys(fc); pd.GetCellData().SetScalars(fcol)
    lp, lc, lcol = vtkPoints(), vtkCellArray(), colarr("rgb")
    for P, g in edge_polylines(sh, res, step=size_mm / 200):
        ids = [lp.InsertNextPoint(*map(float, p)) for p in P]
        lc.InsertNextCell(len(ids))
        for k in ids:
            lc.InsertCellPoint(k)
        lcol.InsertNextTuple3(*[int(255 * x) for x in RGB[g]])
    ed = vtkPolyData(); ed.SetPoints(lp); ed.SetLines(lc); ed.GetCellData().SetScalars(lcol)
    vp, vc, vcol = vtkPoints(), vtkCellArray(), colarr("rgb")
    for v in res.get("vertices", []):
        if v["grade"] in ("VGAP", "VG0", "VG1", "VG2"):
            i = vp.InsertNextPoint(*map(float, v["xyz"])); vc.InsertNextCell(1); vc.InsertCellPoint(i)
            vcol.InsertNextTuple3(*[int(255 * x) for x in RGB[v["grade"]]])
    vd = vtkPolyData(); vd.SetPoints(vp); vd.SetVerts(vc); vd.GetCellData().SetScalars(vcol)
    ren = vtkRenderer(); ren.SetBackground(1, 1, 1)
    for d, line in ((pd, False), (ed, True), (vd, True)):
        mp = vtkPolyDataMapper(); mp.SetInputData(d); mp.SetScalarModeToUseCellData(); mp.SetColorModeToDirectScalars()
        if not line:
            mp.SetResolveCoincidentTopologyToPolygonOffset()
        ac = vtkActor(); ac.SetMapper(mp)
        if line:
            ac.GetProperty().SetLineWidth(4); ac.GetProperty().SetPointSize(12); ac.GetProperty().RenderPointsAsSpheresOn(); ac.GetProperty().LightingOff()
        ren.AddActor(ac)
    c = res["count"]
    for k, g in enumerate(["G2", "G1", "G0", "GAP", "SHARP", "OPEN"]):
        name = {"G0": "G0(kink)", "GAP": "gap", "SHARP": "sharp", "OPEN": "open"}.get(g, g)
        t = vtkTextActor(); t.SetInput(f"# {name} {c[g]}"); tp = t.GetTextProperty(); tp.SetFontSize(22); tp.SetColor(*RGB[g]); tp.BoldOn()
        t.SetPosition(15, size[1] - 40 - 30 * k); ren.AddActor2D(t)
    cam = ren.GetActiveCamera(); az, el = math.radians(view[0]), math.radians(view[1])
    cam.SetFocalPoint(0, 0, 0); cam.SetPosition(math.cos(el) * math.sin(az), -math.cos(el) * math.cos(az), math.sin(el)); cam.SetViewUp(0, 0, 1)
    ren.ResetCamera(); cam.Zoom(1.2)
    w = vtkRenderWindow(); w.SetOffScreenRendering(1); w.SetSize(*size); w.AddRenderer(ren); w.Render()
    f = vtkWindowToImageFilter(); f.SetInput(w); f.Update()
    wr = vtkPNGWriter(); wr.SetFileName(str(path)); wr.SetInputConnection(f.GetOutputPort()); wr.Write()
    return str(path)


if __name__ == "__main__":     # python hutia_continuity_map.py 파일.step [결과이름]
    import sys
    from OCP.STEPControl import STEPControl_Reader
    rd = STEPControl_Reader(); rd.ReadFile(sys.argv[1]); rd.TransferRoots()
    shp = cq.Shape.cast(rd.OneShape())
    r = analyze(shp)
    print(summary(r), f"({r['seconds']}초)")
    if len(sys.argv) > 2:
        to_csv(r, sys.argv[2] + ".csv"); png(shp, sys.argv[2] + ".png", r)
