# 휴티아 거리 띠 분석(이명박근혜 2026-12-11) — 카티아 「Distance and Band Analysis」 자리. 원본(hu-cad/src)은 고치지 않는다.
#   대상 부품(칠할 쪽)의 겉면 점마다 기준 부품까지 가장 가까운 거리를 재서 색 띠로 칠한다.
#   예: 믹서기 칼날 끝 ~ 용기 벽이 3mm 이상인지 — 3mm 아래는 주황, 겹치면 빨강, 넉넉하면 초록.
#
#   analyze(target, ref, min_gap=3.0, max_dist=None, bands=None, mode="bands", spin=None) → dict
#     target · ref : cq 입체(Workplane 도 됨), 같은 좌표계(앱에서는 놓인 자리 M.placed 그대로).
#     거리 = 대상 점 → 기준 겉면 삼각망(VTK vtkImplicitPolyDataDistance, C++ 한 번에).
#       기준 삼각망: 작은 부품(대각선 ≤ 150mm)은 tol 0.01mm 로 촘촘히, 큰 부품은 앱 그림과 같은 0.05mm(이미 만든 삼각망을 다시 써 빠름).
#     판정(ok)은 OCC 정확값으로 한다. 회전(spin)은 정확값이 없어 점 값 + 기준 삼각망 오차(tol)만큼 너그럽게 본다.
#     가까운 자리(최대 거리 안)의 큰 삼각형은 h(기본 1mm)보다 작게 쪼개서 다시 잰다 — 넓은 평면 한가운데 가까운 자리도 놓치지 않게.
#     색은 점마다 거리를 이어 칠한다(VTK 색표 · 띠 경계가 삼각형을 가로질러도 또렷).
#     겹침(기준 입체 안에 든 점)은 음수. 부호는 OCC 겹친 부피가 있을 때만 믿는다(없으면 0 근처 부호 흔들림을 버림).
#     가장 가까운 자리는 OCC BRepExtrema 로 정확히 다시 잰다(min_exact · p_target · p_ref).
#     spin=(점, 축) 이면 대상을 그 축으로 한 바퀴 돌리며(spin_steps 자리) 가장 가까운 거리 — 칼날처럼 도는 부품.
#       기준이 축 대칭이 아니어도(용기 안 리브) 칼날이 지나는 모든 자리를 본다.
#   mode "bands"(기본): 띠 [{"lo","hi","rgb","label"}] — 겹침 · 규정 미달 · 빠듯 · 넉넉 · 범위 밖. 사람이 경계 · 색을 고칠 수 있다.
#   mode "gradient": 0(빨강) → min_gap(노랑) → max_dist(파랑) 연속 색, 겹침은 진한 빨강.
import math
import time

import numpy as np

MIN_GAP = 3.0
OVERLAP_RGB = (0.80, 0.08, 0.10)
FAR_RGB = (0.72, 0.74, 0.76)


def default_max(min_gap):
    return max(5.0 * float(min_gap), 10.0)


def default_bands(min_gap=MIN_GAP, max_dist=None):
    """다섯 띠: 겹침 · 규정 미달(0~g) · 빠듯(g~2g) · 넉넉(2g~최대) · 범위 밖(최대 넘음, 회색)."""
    g = float(min_gap)
    mx = float(max_dist) if max_dist is not None else default_max(g)
    mid = min(2.0 * g, mx)
    return [
        {"lo": -math.inf, "hi": 0.0, "rgb": OVERLAP_RGB, "label": "겹침(< 0)"},
        {"lo": 0.0, "hi": g, "rgb": (0.96, 0.52, 0.10), "label": f"규정 미달(0~{g:g}mm)"},
        {"lo": g, "hi": mid, "rgb": (0.98, 0.84, 0.12), "label": f"통과 · 빠듯({g:g}~{mid:g}mm)"},
        {"lo": mid, "hi": mx, "rgb": (0.18, 0.61, 0.31), "label": f"넉넉({mid:g}~{mx:g}mm)"},
        {"lo": mx, "hi": math.inf, "rgb": FAR_RGB, "label": f"범위 밖(> {mx:g}mm)"},
    ]


def band_of(d, bands):
    """거리 → 띠 번호(경계는 위 띠). 어느 띠에도 안 들면 None."""
    for k, b in enumerate(bands):
        if b["lo"] <= d < b["hi"]:
            return k
    if bands and d == bands[-1]["hi"]:
        return len(bands) - 1
    return None


def gradient_rgb(d, min_gap=MIN_GAP, max_dist=None):
    """연속 색: 겹침 진한 빨강 · 0 빨강 → min_gap 노랑 → max_dist 파랑. 최대 넘으면 회색."""
    g = float(min_gap); mx = float(max_dist) if max_dist is not None else default_max(g)
    if d < 0:
        return OVERLAP_RGB
    if d > mx:
        return FAR_RGB
    red, yel, grn, blu = (0.92, 0.25, 0.18), (0.98, 0.85, 0.15), (0.18, 0.66, 0.34), (0.15, 0.38, 0.80)

    def mix(a, b, t):
        return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))
    if d < g:
        return mix(red, yel, d / g) if g > 0 else yel
    mid = g + (mx - g) / 2.0
    if d < mid:
        return mix(yel, grn, (d - g) / max(mid - g, 1e-9))
    return mix(grn, blu, (d - mid) / max(mx - mid, 1e-9))


def _solid(shape):
    return shape.val() if hasattr(shape, "val") else shape


def auto_tol(shape):
    """기준 삼각망 촘촘함 (tol, ang) — 작은 부품은 0.01, 큰 부품은 앱 그림과 같은 0.05(촘촘히 하면 몇 분씩 걸린다)."""
    bb = _solid(shape).BoundingBox()
    return (0.01, 0.1) if bb.DiagonalLength <= 150.0 else (0.05, 0.2)


def tessellate(shape, tol=0.05, ang=0.2):
    """면마다 삼각형(앱 _poly_faces 와 같은 tessellate(0.05, 0.2)). 돌려주는 것: pts[N×3], tris[M×3], face_of[M], faces."""
    s = _solid(shape)
    faces = s.Faces()
    pts, tris, face_of = [], [], []
    for i, f in enumerate(faces):
        vs, ts = f.tessellate(tol, ang)
        base = len(pts)
        pts += [(v.x, v.y, v.z) for v in vs]
        for a, b, c in ts:
            tris.append((base + a, base + b, base + c)); face_of.append(i)
    return (np.array(pts, float).reshape(-1, 3), np.array(tris, int).reshape(-1, 3), np.array(face_of, int), faces)


def _outward(shape, mesh):
    """면 한 장마다 가장 큰 삼각형을 OCC 면 법선(바깥)과 견주어, 반대인 면의 삼각형을 뒤집는다(부호 거리에 필요)."""
    import cadquery as cq
    pts, tris, face_of, faces = mesh
    if len(tris) == 0:
        return tris
    p0, p1, p2 = pts[tris[:, 0]], pts[tris[:, 1]], pts[tris[:, 2]]
    n = np.cross(p1 - p0, p2 - p0); ar = np.linalg.norm(n, axis=1)
    tris = tris.copy()
    for i in np.unique(face_of):
        ks = np.nonzero(face_of == i)[0]
        k = ks[np.argmax(ar[ks])]
        if ar[k] < 1e-14:
            continue
        cen = (p0[k] + p1[k] + p2[k]) / 3.0
        try:
            fn = faces[i].normalAt(cq.Vector(*cen))
        except Exception:
            continue
        if fn.x * n[k, 0] + fn.y * n[k, 1] + fn.z * n[k, 2] < 0:
            tris[ks] = tris[ks][:, [0, 2, 1]]
    return tris


def _vtk_mesh(pts, tris, clean=True):
    import vtk
    from vtk.util import numpy_support as ns
    vp = vtk.vtkPoints(); vp.SetData(ns.numpy_to_vtk(np.ascontiguousarray(pts, dtype=float), deep=True))
    cells = np.hstack([np.full((len(tris), 1), 3, dtype=np.int64), np.asarray(tris, np.int64).reshape(-1, 3)]).ravel()
    ca = vtk.vtkCellArray(); ca.SetCells(len(tris), ns.numpy_to_vtkIdTypeArray(cells, deep=True))
    pd = vtk.vtkPolyData(); pd.SetPoints(vp); pd.SetPolys(ca)
    if not clean:
        return pd
    cl = vtk.vtkCleanPolyData(); cl.SetInputData(pd); cl.SetTolerance(1e-7); cl.PointMergingOn(); cl.Update()   # 면 사이 같은 점을 붙여 법선이 이어지게
    return cl.GetOutput()


class Field:
    """기준 입체 겉면까지의 부호 거리(바깥 +, 안 −). 한 번 만들어 여러 번 잰다."""

    def __init__(self, ref, tol=None, ang=None, mesh=None, solid=None):
        """ref = 기준(입체 또는 앱이 그린 면 묶음). solid = 안팎 · 겹침을 볼 입체(ref 가 면 묶음일 때 주기)."""
        import vtk
        self.shape = _solid(ref)
        self.solid = _solid(solid) if solid is not None else self.shape
        if tol is None:
            tol, a0 = auto_tol(self.shape); ang = a0 if ang is None else ang
        ang = (0.1 if tol < 0.05 else 0.2) if ang is None else ang
        self.mesh = mesh if mesh is not None else tessellate(self.shape, tol, ang)
        pts, tris, _, _ = self.mesh
        if len(tris) == 0:
            raise ValueError("기준 부품에 겉면이 없습니다")
        self.tol = 2.0 * float(tol)   # 삼각망 오차로 보는 값(잰 값 ≈ 1.4×tol)
        self.pd = _vtk_mesh(pts, _outward(self.shape, self.mesh))
        self.f = vtk.vtkImplicitPolyDataDistance(); self.f.SetInput(self.pd)
        self.f.EvaluateFunction(0.0, 0.0, 0.0)   # 한 점을 먼저 — 찾기 틀(locator)이 첫 점에서 만들어진다. 안 하면 한꺼번에 재기가 튕긴다

    def __call__(self, P):
        """점들(N×3) → 부호 거리(N). C++ 한 번에."""
        import vtk
        from vtk.util import numpy_support as ns
        P = np.ascontiguousarray(np.asarray(P, float).reshape(-1, 3))
        if len(P) == 0:
            return np.zeros(0)
        out = vtk.vtkDoubleArray()
        self.f.FunctionValue(ns.numpy_to_vtk(P, deep=True), out)
        return ns.vtk_to_numpy(out).astype(float).copy()


def _rot(axis_pt, axis_dir, deg):
    """축(점, 방향) 둘레 deg 회전 → (R 3×3, 옮김 t): p' = R p + t."""
    a = np.asarray(axis_dir, float); a = a / np.linalg.norm(a)
    th = math.radians(deg); c, s = math.cos(th), math.sin(th)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    R = np.eye(3) + s * K + (1 - c) * (K @ K)
    o = np.asarray(axis_pt, float)
    return R, o - R @ o


def _rz(P, spin):
    """점들의 (축에서 반지름, 축 방향 높이)."""
    o = np.asarray(spin[0], float); a = np.asarray(spin[1], float); a = a / np.linalg.norm(a)
    v = np.asarray(P, float) - o; z = v @ a
    return np.linalg.norm(v - np.outer(z, a), axis=1), z


def point_distances(P, field, spin=None, spin_steps=180, skip=None, angles=False):
    """점들 P 에서 field 까지 거리. spin=(점, 방향)이면 P 를 그 축으로 spin_steps 자리 돌리며 가장 작은 값.
    skip(mm)을 주면 회전해도 그보다 가까워질 수 없는 점(기준의 반지름 · 높이 범위로 본 아래 한계 > skip)은 돌리지 않는다 — 빠르게.
    angles=True 면 (거리, 가장 가까운 각도[도]) 를 돌려준다."""
    d = field(P)
    ang = np.zeros(len(d))
    if spin is None:
        return (d, ang) if angles else d
    best = d.copy()
    idx = np.arange(len(P))
    if skip is not None and len(P):
        r, z = _rz(P, spin); rr, zz = _rz(field.mesh[0], spin)
        dr = np.maximum(np.maximum(rr.min() - r, r - rr.max()), 0.0)
        dz = np.maximum(np.maximum(zz.min() - z, z - zz.max()), 0.0)
        idx = np.nonzero(np.hypot(dr, dz) <= skip)[0]
    if len(idx) == 0:
        return (best, ang) if angles else best
    Q = np.asarray(P, float)[idx]
    # 거칠게 한 바퀴(coarse 자리) → 점마다 가장 가까운 각도 둘레 ±한 칸만 촘촘히(spin_steps 간격). 돌림 수가 1/4 쯤.
    nc = max(12, int(spin_steps) // 5)
    D = np.empty((nc, len(Q))); D[0] = best[idx]
    for k in range(1, nc):
        R, t = _rot(spin[0], spin[1], 360.0 * k / nc)
        D[k] = field(Q @ R.T + t)
    kb = np.argmin(D, axis=0); cur = D.min(axis=0); ca = 360.0 * kb / nc
    o = np.asarray(spin[0], float); ax = np.asarray(spin[1], float); ax = ax / np.linalg.norm(ax)
    V = Q - o; cr = np.cross(ax, V); dt = np.outer(V @ ax, ax)
    fine = 360.0 / int(spin_steps); w = int(math.ceil((360.0 / nc) / fine))
    for j in list(range(-w, 0)) + list(range(1, w + 1)):
        th = np.radians(360.0 * kb / nc + j * fine)[:, None]
        X = o + V * np.cos(th) + cr * np.sin(th) + dt * (1 - np.cos(th))   # 점마다 다른 각도 — 로드리게스
        v = field(X); bt = v < cur
        cur = np.where(bt, v, cur); ca = np.where(bt, th[:, 0] * 180.0 / math.pi, ca)
    best[idx] = cur; ang[idx] = ca
    return (best, ang) if angles else best


def inside(shape, P, tol=1e-4):
    """점들이 입체 안에 드는가(OCC 분류기, 경계 위는 안 아님)."""
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.gp import gp_Pnt
    from OCP.TopAbs import TopAbs_IN
    sh = _solid(shape).wrapped
    out = np.zeros(len(P), bool)
    for i, q in enumerate(np.asarray(P, float)):
        c = BRepClass3d_SolidClassifier(sh, gp_Pnt(*q), tol)
        out[i] = c.State() == TopAbs_IN
    return out


def verify_sign(P, d, field, spin=None, spin_steps=180, limit=20000):
    """음수(안에 든 점)를 OCC 로 다시 본다 — VTK 부호는 얇은 날 · 모서리 가까이서 가끔 틀린다. 밖이면 양수로.
    spin 이면 가장 가까운 각도로 돌린 자리에서 본다. 음수가 limit 개를 넘으면 앞 limit 개만 보고 나머지는 그대로."""
    neg = np.nonzero(d < 0)[0][:int(limit)]
    if len(neg) == 0:
        return d
    Q = np.asarray(P, float)[neg]
    if spin is not None:
        _, a = point_distances(Q, field, spin, spin_steps, angles=True)
        o = np.asarray(spin[0], float); ax = np.asarray(spin[1], float); ax = ax / np.linalg.norm(ax)
        V = Q - o; th = np.radians(a)[:, None]
        Q = o + V * np.cos(th) + np.cross(ax, V) * np.sin(th) + np.outer(V @ ax, ax) * (1 - np.cos(th))
    ins = inside(field.solid, Q)
    d = d.copy(); d[neg[~ins]] = np.abs(d[neg[~ins]])
    return d


def refine(pts, tris, face_of, dist_fn, h=1.0, near=None, levels=16, max_tris=300000, rel=1.0):
    """가까운 자리의 삼각형을 가장 긴 변의 가운데에서 둘로 자른다(가는 삼각형도 넓이만큼만 늘어난다).
    자르는 삼각형: 가장 긴 변 L > h 이고 L > rel × (꼭짓점 거리 최소)(먼 자리는 거칠게) 이고 거리 최소 < near + L.
    새 점 거리는 dist_fn 으로 잰다. 돌려주는 것: pts, tris, face_of, d(점 거리)."""
    d = dist_fn(pts)
    for _ in range(int(levels)):
        if len(tris) == 0:
            break
        P = [pts[tris[:, k]] for k in range(3)]
        E = np.stack([np.linalg.norm(P[(k + 1) % 3] - P[k], axis=1) for k in range(3)], 1)   # 변 k = 꼭짓점 k → k+1
        j = np.argmax(E, axis=1); L = E[np.arange(len(tris)), j]
        dmin = np.abs(d[tris]).min(axis=1)
        sel = (L > h) & (L > rel * dmin)
        if near is not None:
            sel &= dmin < near + L
        ns_ = int(sel.sum())
        if ns_ == 0 or len(tris) + ns_ > max_tris:
            break
        T = tris[sel]; js = j[sel]; r_ = np.arange(ns_)
        a = T[r_, js]; b = T[r_, (js + 1) % 3]; c = T[r_, (js + 2) % 3]
        e = np.sort(np.stack([a, b], 1), axis=1)
        ue, inv = np.unique(e, axis=0, return_inverse=True)
        mids = 0.5 * (pts[ue[:, 0]] + pts[ue[:, 1]])
        m = len(pts) + inv.ravel()
        pts = np.vstack([pts, mids]); d = np.concatenate([d, dist_fn(mids)])
        new = np.vstack([np.stack([a, m, c], 1), np.stack([m, b, c], 1)])
        tris = np.vstack([tris[~sel], new]); face_of = np.concatenate([face_of[~sel], np.tile(face_of[sel], 2)])
    return pts, tris, face_of, d


def overlap_volume(a, b):
    """두 입체의 겹친 부피(mm³). 계산 실패는 0."""
    try:
        return float(_solid(a).intersect(_solid(b)).Volume())
    except Exception:
        return 0.0


def exact_min(a, b):
    """OCC 로 정확한 최소 거리와 두 자리 → (거리, a 쪽 점, b 쪽 점). 못 재면 (None, None, None)."""
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    ds = BRepExtrema_DistShapeShape(_solid(a).wrapped, _solid(b).wrapped)
    if not ds.IsDone() or ds.NbSolution() < 1:
        return None, None, None
    p, q = ds.PointOnShape1(1), ds.PointOnShape2(1)
    return float(ds.Value()), (p.X(), p.Y(), p.Z()), (q.X(), q.Y(), q.Z())


def spin_exact(target, ref, spin, a0, step, iters=8):
    """돌린 대상 ~ 기준 정확한 최소(OCC)를 a0 둘레 ±step 안에서 각도로 좁혀 찾는다 → (거리, 각도, 대상 점, 기준 점)."""
    import cadquery as cq
    tg = _solid(target); o = cq.Vector(*spin[0]); e = o + cq.Vector(*spin[1])
    memo = {}

    def f(a):
        a = round(a, 6)
        if a not in memo:
            memo[a] = exact_min(tg.rotate(o, e, a), ref)
        return memo[a][0] if memo[a][0] is not None else math.inf
    lo, hi = a0 - step, a0 + step
    for _ in range(int(iters)):     # 세 등분 좁히기(가까운 자리 둘레에선 거리가 각도에 대해 한 골짜기)
        m1, m2 = lo + (hi - lo) / 3.0, hi - (hi - lo) / 3.0
        if f(m1) <= f(m2):
            hi = m2
        else:
            lo = m1
    a = min(memo, key=lambda k: memo[k][0] if memo[k][0] is not None else math.inf)
    d, p, q = memo[a]
    return d, a, p, q


def analyze(target, ref, min_gap=MIN_GAP, max_dist=None, bands=None, mode="bands", spin=None, spin_steps=180,
            field=None, exact=True, tol=None, h=1.0, levels=16, solid=None):
    """대상 겉면 점마다 기준까지 거리와 색. 돌려주는 것(dict):
      mesh(pts, tris, face_of, faces — 쪼갠 뒤) · point_d[점] · cell_d[셀](세 꼭짓점 평균) · band[셀] · area[셀]
      bands · stats[띠마다 {"label","area","pct","rgb"}] · faces[면마다 {"i","min","max","area"}](min 은 점 거리 최소)
      min_mesh(점 최소) · min_exact · p_target · p_ref(정확한 가장 가까운 두 자리, spin 이면 점 값)
      overlap(겹친 부피) · ok(최소 ≥ min_gap 이고 겹침 없음) · seconds · lines(사람 말 요약).
    앱에서는 target 에 그려 둔 면 묶음(삼각망이 이미 있어 빠름)을, solid 에 그 입체를 준다(겹친 부피용)."""
    t0 = time.time()
    tg = _solid(target)
    g = float(min_gap)
    mx = float(max_dist) if max_dist is not None else default_max(g)
    bands = bands if bands is not None else default_bands(g, mx)
    fld = field if field is not None else Field(ref, tol)
    pts, tris, face_of, faces = tessellate(tg)
    pts, tris, face_of, pd_ = refine(pts, tris, face_of, lambda P: point_distances(P, fld, spin, spin_steps, skip=1.3 * mx),
                                     h=h, near=mx, levels=levels)
    ov = 0.0 if spin is not None else overlap_volume(_solid(solid) if solid is not None else tg, fld.solid)
    if spin is None and ov <= 1e-3:
        pd_ = np.abs(pd_)            # 겹친 부피가 없으면 음수는 삼각망 부호 흔들림(맞닿은 면) — 버린다
    else:
        pd_ = verify_sign(pts, pd_, fld, spin, spin_steps)
        pd_[(pd_ < 0) & (pd_ > -fld.tol)] = 0.0
    if len(tris):
        cd = pd_[tris].mean(axis=1)
        p0, p1, p2 = pts[tris[:, 0]], pts[tris[:, 1]], pts[tris[:, 2]]
        areas = 0.5 * np.linalg.norm(np.cross(p1 - p0, p2 - p0), axis=1)
    else:
        cd = np.zeros(0); areas = np.zeros(0)
    band = [None] * len(cd) if mode == "gradient" else [band_of(float(x), bands) for x in cd]
    tot = float(areas.sum()) or 1.0
    bidx = np.array([-1 if b is None else b for b in band], int)
    stats = []
    for bk, b in enumerate(bands):
        ar = float(areas[bidx == bk].sum()) if len(bidx) else 0.0
        stats.append({"label": b["label"], "area": ar, "pct": 100.0 * ar / tot, "rgb": b["rgb"]})
    tmin = pd_[tris].min(axis=1) if len(tris) else np.zeros(0)
    per = []
    for i in np.unique(face_of):
        m = face_of == i
        per.append({"i": int(i), "min": float(tmin[m].min()), "max": float(pd_[tris[m]].max()), "area": float(areas[m].sum())})
    k = int(np.argmin(pd_)) if len(pd_) else None
    mn = float(pd_[k]) if k is not None else None
    me, pa, pb = (None, None, None)
    if exact and spin is None and ov <= 1e-3:
        try:
            me, pa, pb = exact_min(tg, fld.shape)
        except Exception:
            me = None
    if exact and spin is not None and k is not None and mn is not None and mn > 0:   # 회전: 가장 가까운 각도 둘레를 OCC 로 정확히
        try:
            _, a0 = point_distances(pts[k:k + 1], fld, spin, spin_steps, angles=True)
            d1, a1, p1, q1 = spin_exact(tg, fld.solid, spin, float(a0[0]), 360.0 / spin_steps)
            if d1 is not None and d1 <= mn + fld.tol + 0.3:
                me, pb = d1, None
                R, t = _rot(spin[0], spin[1], -a1)
                pa = tuple(float(x) for x in (R @ np.asarray(p1) + t))   # 대상 쪽 점은 돌리기 전 자리로(색 지도 위에 찍히게)
        except Exception:
            me = None
    if me is None and k is not None:     # spin · 겹침 · 실패 — 점 값과 그 점
        me, pa, pb = mn, tuple(float(x) for x in pts[k]), None
    if ov > 1e-3 and (me is None or me >= 0):
        me = mn if mn is not None and mn < 0 else 0.0
    res = {"point_d": pd_, "cell_d": cd, "band": band, "face_of": face_of, "area": areas, "bands": bands,
           "stats": stats, "faces": per, "min_mesh": mn, "min_exact": me, "p_target": pa, "p_ref": pb, "overlap": ov,
           "min_gap": g, "max_dist": mx, "mode": mode, "tol": fld.tol, "spin": spin, "mesh": (pts, tris, face_of, faces),
           "ok": bool(ov <= 1e-3 and me is not None and (me >= g - 1e-6 if (spin is None and exact) else me >= g - fld.tol)),
           "seconds": time.time() - t0}
    res["lines"] = summary_lines(res)
    return res


def tight_faces(res):
    """규정(min_gap)보다 가까운 자리가 있는 면 — 가까운 것부터."""
    g = res["min_gap"]
    e = res.get("tol", 0.0)   # 삼각망 오차만큼은 봐준다(정확히 규정값인 면이 0.01 모자라게 잡히는 것)
    return sorted([q for q in res["faces"] if q["min"] < g - e], key=lambda q: q["min"])


def summary_lines(res):
    g = res["min_gap"]; me = res["min_exact"]
    head = f"최소 거리 {me:.3f}mm" if me is not None else "최소 거리 —"
    if res["overlap"] > 1e-3:
        head = f"겹침 — 겹친 부피 {res['overlap']:.2f}mm³"
    elif res["spin"] is not None and me is not None and me < 0:
        head = f"돌면 부딪힘 — 가장 깊이 {-me:.2f}mm"
    head += f" · 규정 {g:g}mm " + ("통과" if res["ok"] else "미달")
    if res["spin"] is not None:
        head += " · 회전 자취로 잼"
    out = [head]
    if res["p_target"] is not None:
        p = res["p_target"]
        out.append(f"가장 가까운 자리 ({p[0]:.1f}, {p[1]:.1f}, {p[2]:.1f})")
    if res["mode"] != "gradient":
        for s in res["stats"]:
            if s["area"] > 0:
                out.append(f"  {s['label']}: {s['area']:.0f}㎟ ({s['pct']:.1f}%)")
    tf = tight_faces(res)
    out.append(f"규정보다 가까운 면 {len(tf)}개" + (" — " + ", ".join(f"면 {q['i']}({q['min']:.2f}mm)" for q in tf[:6]) if tf else ""))
    out.append(f"삼각형 {len(res['cell_d'])}개 · {res['seconds']:.2f}초")
    return out


def dist_at(res, cell, pos=None):
    """마우스 아래 삼각형(셀 번호)의 거리 · 면 번호. pos(고른 점)를 주면 세 꼭짓점 거리를 무게 중심으로 보간."""
    if cell is None or cell < 0 or cell >= len(res["cell_d"]):
        return None
    d = float(res["cell_d"][cell])
    if pos is not None:
        pts, tris = res["mesh"][0], res["mesh"][1]
        a, b, c = pts[tris[cell]]
        v0, v1, v2 = b - a, c - a, np.asarray(pos, float) - a
        d00, d01, d11, d20, d21 = v0 @ v0, v0 @ v1, v1 @ v1, v2 @ v0, v2 @ v1
        den = d00 * d11 - d01 * d01
        if abs(den) > 1e-18:
            v = (d11 * d20 - d01 * d21) / den; w = (d00 * d21 - d01 * d20) / den; u = 1 - v - w
            q = res["point_d"][tris[cell]]
            d = float(u * q[0] + v * q[1] + w * q[2])
    return {"dist": d, "face": int(res["face_of"][cell])}


def check(target, ref, min_gap=MIN_GAP, spin=None, **kw):
    """한 줄 판정 — {"ok", "min", "overlap", "msg", "res"}."""
    r = analyze(target, ref, min_gap, spin=spin, **kw)
    return {"ok": r["ok"], "min": r["min_exact"], "overlap": r["overlap"], "msg": r["lines"][0], "res": r}


# ── VTK(화면 · PNG) ──
def lookup_table(res, n=2048):
    """거리 → 색표. 띠 모드는 띠 경계에서 색이 딱 바뀌고, 범위 아래(겹침)는 빨강 · 위(최대 넘음)는 회색."""
    import vtk
    lo = min(-1.0, float(res["point_d"].min()) if len(res["point_d"]) else -1.0)
    hi = res["max_dist"] * 1.25
    t = vtk.vtkLookupTable(); t.SetNumberOfTableValues(n); t.SetTableRange(lo, hi)
    for i in range(n):
        v = lo + (hi - lo) * (i + 0.5) / n
        if res["mode"] == "gradient":
            c = gradient_rgb(v, res["min_gap"], res["max_dist"])
        else:
            bk = band_of(v, res["bands"]); c = res["bands"][bk]["rgb"] if bk is not None else FAR_RGB
        t.SetTableValue(i, c[0], c[1], c[2], 1.0)
    t.UseBelowRangeColorOn(); t.SetBelowRangeColor(*OVERLAP_RGB, 1.0)
    t.UseAboveRangeColorOn(); t.SetAboveRangeColor(*(FAR_RGB if res["mode"] == "gradient" else
                                                     (res["bands"][-1]["rgb"] if res["bands"] else FAR_RGB)), 1.0)
    t.Build()
    return t


def polydata(res):
    """색 지도 polydata — 점마다 "dist_mm", 셀마다 "face"."""
    import vtk
    from vtk.util import numpy_support as ns
    pts, tris, face_of, _ = res["mesh"]
    pd = _vtk_mesh(pts, tris, clean=False)
    a = ns.numpy_to_vtk(np.ascontiguousarray(res["point_d"], dtype=np.float32), deep=True); a.SetName("dist_mm")
    pd.GetPointData().AddArray(a); pd.GetPointData().SetActiveScalars("dist_mm")
    f = ns.numpy_to_vtk(np.ascontiguousarray(face_of, dtype=np.int32), deep=True); f.SetName("face")
    pd.GetCellData().AddArray(f)
    nm = vtk.vtkPolyDataNormals(); nm.SetInputData(pd); nm.SplittingOff(); nm.ConsistencyOff(); nm.ComputeCellNormalsOff(); nm.Update()
    return nm.GetOutput()


def actor(res):
    """거리 색 지도 actor(앱 그림 위에 얹는다 — 앱 부품 actor 는 숨긴다)."""
    import vtk
    m = vtk.vtkPolyDataMapper(); m.SetInputData(polydata(res))
    m.SetLookupTable(lookup_table(res)); m.UseLookupTableScalarRangeOn(); m.SetScalarModeToUsePointFieldData()
    m.SelectColorArray("dist_mm"); m.InterpolateScalarsBeforeMappingOn(); m.ScalarVisibilityOn()
    m.SetResolveCoincidentTopologyToPolygonOffset()
    a = vtk.vtkActor(); a.SetMapper(m)
    pr = a.GetProperty(); pr.SetInterpolationToPhong(); pr.SetAmbient(0.3); pr.SetDiffuse(0.75); pr.SetSpecular(0.2)
    return a


def marker_actors(res, radius=0.6):
    """가장 가까운 두 자리를 잇는 빨간 선 + 공(대상 쪽 · 기준 쪽). 자리가 없으면 []."""
    import vtk
    a, b = res.get("p_target"), res.get("p_ref")
    out = []
    for p in (a, b):
        if p is None:
            continue
        s = vtk.vtkSphereSource(); s.SetCenter(*p); s.SetRadius(radius); s.SetThetaResolution(16); s.SetPhiResolution(12)
        m = vtk.vtkPolyDataMapper(); m.SetInputConnection(s.GetOutputPort())
        ac = vtk.vtkActor(); ac.SetMapper(m); ac.GetProperty().SetColor(0.85, 0.05, 0.1); out.append(ac)
    if a is not None and b is not None:
        ln = vtk.vtkLineSource(); ln.SetPoint1(*a); ln.SetPoint2(*b)
        m = vtk.vtkPolyDataMapper(); m.SetInputConnection(ln.GetOutputPort())
        ac = vtk.vtkActor(); ac.SetMapper(m); pr = ac.GetProperty(); pr.SetColor(0.85, 0.05, 0.1); pr.SetLineWidth(3); pr.LightingOff()
        out.append(ac)
    return out


def _font(tp):
    import os
    import vtk
    if os.path.exists("C:/Windows/Fonts/malgun.ttf"):
        tp.SetFontFamily(vtk.VTK_FONT_FILE); tp.SetFontFile("C:/Windows/Fonts/malgun.ttf")


def legend_rows(res):
    if res["mode"] != "gradient":
        return [(s["label"] + f"  {s['pct']:.0f}%", s["rgb"]) for s in res["stats"]]
    g, mx = res["min_gap"], res["max_dist"]
    return [("겹침", OVERLAP_RGB), ("0mm", gradient_rgb(0, g, mx)), (f"{g:g}mm 규정", gradient_rgb(g, g, mx)),
            (f"{mx:g}mm", gradient_rgb(mx, g, mx))]


def render_png(res, path, ref=None, size=(760, 560), view=(1, -1.3, 0.9), legend=True, ref_opacity=0.22, extra=None, clip=None):
    """색 지도를 화면 밖에서 그려 PNG 로(보고서 · 시험용). ref(기준 입체)를 주면 반투명으로 같이 그린다.
    extra=[res2…] 면 그 색 지도도 같이(양쪽 칠하기). clip=(점, 법선)이면 그 평면 앞쪽을 잘라 속을 보인다. 왼쪽 위에 판정 · 띠 범례."""
    import vtk
    r = vtk.vtkRenderer(); r.SetBackground(0.98, 0.99, 0.98)
    acts = [actor(rr) for rr in [res] + list(extra or [])]
    if ref is not None:
        pts, tris, _, _ = tessellate(ref, 0.2, 0.3)
        m = vtk.vtkPolyDataMapper(); m.SetInputData(_vtk_mesh(pts, tris)); m.ScalarVisibilityOff()
        a = vtk.vtkActor(); a.SetMapper(m); a.GetProperty().SetColor(0.55, 0.65, 0.78); a.GetProperty().SetOpacity(ref_opacity)
        acts.append(a)
    if clip is not None:
        pl = vtk.vtkPlane(); pl.SetOrigin(*clip[0]); pl.SetNormal(*clip[1])
        for a in acts:
            a.GetMapper().AddClippingPlane(pl)
    for a in acts + marker_actors(res):
        r.AddActor(a)
    if legend:
        y = size[1] - 26
        t = vtk.vtkTextActor(); t.SetInput(res["lines"][0]); t.SetPosition(10, y)
        tp = t.GetTextProperty(); tp.SetFontSize(16); tp.SetColor(0.1, 0.1, 0.12); tp.BoldOn(); _font(tp); r.AddActor2D(t)
        y -= 26
        for text, c in legend_rows(res):
            for x, s_, col in ((10, "■", c), (30, text, (0.15, 0.17, 0.2))):
                t = vtk.vtkTextActor(); t.SetInput(s_); t.SetPosition(x, y)
                tp = t.GetTextProperty(); tp.SetFontSize(15); tp.SetColor(*col); _font(tp)
                r.AddActor2D(t)
            y -= 22
    rw = vtk.vtkRenderWindow(); rw.SetOffScreenRendering(1); rw.AddRenderer(r); rw.SetSize(*size)
    cam = r.GetActiveCamera(); cam.SetPosition(*view); cam.SetFocalPoint(0, 0, 0); cam.SetViewUp(0, 0, 1); r.ResetCamera()
    rw.Render()
    w = vtk.vtkWindowToImageFilter(); w.SetInput(rw); w.Update()
    out = vtk.vtkPNGWriter(); out.SetFileName(path); out.SetInputConnection(w.GetOutputPort()); out.Write()
    return path
