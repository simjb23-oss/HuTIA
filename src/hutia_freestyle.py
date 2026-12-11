# FreeStyle(카티아 FreeStyle 의 제어점 고치기) — 박철중 2026-12-10(곽두팔 msg_4722c64f)
# 곡면을 B-스플라인으로 바꿔 제어점(극점)을 옮기고, 차수 올리기 · 매듭 넣기/빼기, 경계 이음(G0/G1/G2) 지키기.
# 이음 지키기 = 그 쪽 경계에서 제어점 줄 1개(G0) · 2개(G1) · 3개(G2)는 움직이지 않는다 → 이웃 면과의 이음이 그대로.
import math
import numpy as np
import cadquery as cq
from OCP.BRep import BRep_Tool
from OCP.BRepBuilderAPI import BRepBuilderAPI_NurbsConvert, BRepBuilderAPI_MakeFace
from OCP.Geom import Geom_BSplineSurface
from OCP.GeomConvert import GeomConvert
from OCP.gp import gp_Pnt, gp_Vec
from OCP.BRepTools import BRepTools

SIDES = ("umin", "umax", "vmin", "vmax")
LOCK_ROWS = {"없음": 0, "G0": 1, "G1": 2, "G2": 3}


def bspline(face):
    """면 → (Geom_BSplineSurface 사본, (u0,u1,v0,v1) 면 범위)."""
    f = face.wrapped if hasattr(face, "wrapped") else face
    u0, u1, v0, v1 = BRepTools.UVBounds_s(f)
    s = BRep_Tool.Surface_s(f)
    if not isinstance(s, Geom_BSplineSurface):
        nf = BRepBuilderAPI_NurbsConvert(f, True).Shape()
        from OCP.TopoDS import TopoDS
        nf = TopoDS.Face_s(nf)
        u0, u1, v0, v1 = BRepTools.UVBounds_s(nf)
        s = BRep_Tool.Surface_s(nf)
        if not isinstance(s, Geom_BSplineSurface):
            s = GeomConvert.SurfaceToBSplineSurface_s(s)
    s = _copy(s)
    # 다듬어진(trim) 곡면이면 면 범위로 잘라 둔다 — 제어점이 보이는 곳에만 있게
    try:
        k0, k1, l0, l1 = s.Bounds()
        if u0 > k0 + 1e-9 or u1 < k1 - 1e-9 or v0 > l0 + 1e-9 or v1 < l1 - 1e-9:
            s.Segment(u0, u1, v0, v1)
    except Exception:
        pass
    return s, s.Bounds()


def _copy(s):
    """곡면 사본(OCP 는 Copy() 가 Geom_Geometry 로 올 수 있어 B-스플라인으로 다시 만든다)."""
    c = s.Copy()
    if isinstance(c, Geom_BSplineSurface):
        return c
    from OCP.TColgp import TColgp_Array2OfPnt
    from OCP.TColStd import TColStd_Array1OfReal, TColStd_Array1OfInteger
    nu, nv = s.NbUPoles(), s.NbVPoles(); P = TColgp_Array2OfPnt(1, nu, 1, nv)
    for i in range(1, nu + 1):
        for j in range(1, nv + 1):
            P.SetValue(i, j, s.Pole(i, j))
    def arr(n, f, T):
        a = T(1, n)
        for k in range(1, n + 1):
            a.SetValue(k, f(k))
        return a
    uk = arr(s.NbUKnots(), s.UKnot, TColStd_Array1OfReal); vk = arr(s.NbVKnots(), s.VKnot, TColStd_Array1OfReal)
    um = arr(s.NbUKnots(), s.UMultiplicity, TColStd_Array1OfInteger); vm = arr(s.NbVKnots(), s.VMultiplicity, TColStd_Array1OfInteger)
    if s.IsURational() or s.IsVRational():
        from OCP.TColStd import TColStd_Array2OfReal
        W = TColStd_Array2OfReal(1, nu, 1, nv)
        for i in range(1, nu + 1):
            for j in range(1, nv + 1):
                W.SetValue(i, j, s.Weight(i, j))
        return Geom_BSplineSurface(P, W, uk, vk, um, vm, s.UDegree(), s.VDegree(), s.IsUPeriodic(), s.IsVPeriodic())
    return Geom_BSplineSurface(P, uk, vk, um, vm, s.UDegree(), s.VDegree(), s.IsUPeriodic(), s.IsVPeriodic())


def poles(s):
    nu, nv = s.NbUPoles(), s.NbVPoles()
    return np.array([[s.Pole(i + 1, j + 1).Coord() for j in range(nv)] for i in range(nu)], float)


def info(s):
    uk = [s.UKnot(i) for i in range(1, s.NbUKnots() + 1)]; vk = [s.VKnot(i) for i in range(1, s.NbVKnots() + 1)]
    return {"deg": (s.UDegree(), s.VDegree()), "poles": (s.NbUPoles(), s.NbVPoles()), "uknots": uk, "vknots": vk,
            "rational": bool(s.IsURational() or s.IsVRational())}


def locked(nu, nv, lock):
    """이음 지키기로 움직이면 안 되는 제어점 (i, j) 모음."""
    out = set()
    for side, lv in (lock or {}).items():
        k = LOCK_ROWS.get(lv, int(lv) if str(lv).isdigit() else 0)
        for r in range(min(k, nu if side.startswith("u") else nv)):
            if side == "umin":
                out |= {(r, j) for j in range(nv)}
            elif side == "umax":
                out |= {(nu - 1 - r, j) for j in range(nv)}
            elif side == "vmin":
                out |= {(i, r) for i in range(nu)}
            elif side == "vmax":
                out |= {(i, nv - 1 - r) for i in range(nu)}
    return out


def _norm_par(s, t, axis):
    k0, k1, l0, l1 = s.Bounds()
    a, b = (k0, k1) if axis == "u" else (l0, l1)
    return a + (b - a) * float(t)


def edit(face, p):
    """p = {"deg": [du, dv], "uins": [0~1 비율…], "vins": […], "uremove": [매듭 번호…], "vremove": […],
            "moves": [[i, j, dx, dy, dz], …], "drag": [[u, v, dx, dy, dz], …], "lock": {"umin": "G1", …}}
    → (새 면, 보고 dict)."""
    s, _ = bspline(face)
    du, dv = (p.get("deg") or [s.UDegree(), s.VDegree()])
    if int(du) > s.UDegree() or int(dv) > s.VDegree():
        s.IncreaseDegree(max(int(du), s.UDegree()), max(int(dv), s.VDegree()))
    for t in p.get("uins", []):
        s.InsertUKnot(_norm_par(s, t, "u"), 1, 1e-7, True)
    for t in p.get("vins", []):
        s.InsertVKnot(_norm_par(s, t, "v"), 1, 1e-7, True)
    removed = 0
    for k in sorted(p.get("uremove", []), reverse=True):
        if 1 < int(k) < s.NbUKnots() and s.RemoveUKnot(int(k), s.UMultiplicity(int(k)) - 1, float(p.get("rtol", 1e-3))):
            removed += 1
    for k in sorted(p.get("vremove", []), reverse=True):
        if 1 < int(k) < s.NbVKnots() and s.RemoveVKnot(int(k), s.VMultiplicity(int(k)) - 1, float(p.get("rtol", 1e-3))):
            removed += 1
    orig = _copy(s)
    nu, nv = s.NbUPoles(), s.NbVPoles()
    lock = locked(nu, nv, p.get("lock"))
    moved, skipped, big = 0, [], 0.0
    for m in p.get("moves", []):
        i, j = int(m[0]), int(m[1]); d = np.array(m[2:5], float)
        if not (0 <= i < nu and 0 <= j < nv):
            skipped.append((i, j, "없는 점")); continue
        if (i, j) in lock:
            skipped.append((i, j, "이음 지킴")); continue
        q = s.Pole(i + 1, j + 1); s.SetPole(i + 1, j + 1, gp_Pnt(q.X() + d[0], q.Y() + d[1], q.Z() + d[2])); moved += 1
        big = max(big, float(np.linalg.norm(d)))
    for m in p.get("drag", []):   # 곡면 위 한 점(u, v 비율)을 끌기 — 둘레 제어점을 같이 옮긴다(잠긴 줄 밖에서)
        u, v = _norm_par(s, m[0], "u"), _norm_par(s, m[1], "v"); d = np.array(m[2:5], float)
        P = s.Value(u, v); T = gp_Pnt(P.X() + d[0], P.Y() + d[1], P.Z() + d[2])
        lo = [r for r in range(nu) if not all((r, j) in lock for j in range(nv))]   # 통째로 잠긴 줄 · 열은 빼고
        lv = [c for c in range(nv) if not all((i, c) in lock for i in range(nu))]
        if not lo or not lv:
            skipped.append((m[0], m[1], "이음 지킴")); continue
        res = s.MovePoint(u, v, T, lo[0] + 1, lo[-1] + 1, lv[0] + 1, lv[-1] + 1) if hasattr(s, "MovePoint") else None
        moved += 1; big = max(big, float(np.linalg.norm(d)))
    k0, k1, l0, l1 = s.Bounds()
    mf = BRepBuilderAPI_MakeFace(s, k0, k1, l0, l1, 1e-6)
    if not mf.IsDone():
        raise RuntimeError("FreeStyle: 고친 곡면으로 면을 만들지 못했습니다")
    out = cq.Face(mf.Face())
    rep = {**info(s), "moved": moved, "skipped": skipped, "max_move": big, "removed": removed, "locked_n": len(lock),
           "keep": keep_check(orig, s, p.get("lock"))}
    return out, rep


def keep_check(a, b, lock, n=21):
    """이음 지킨 쪽 경계에서 고치기 전후 틈(mm) · 법선 각(°) · 법곡률 차 — 이웃 면과 이음이 그대로인지."""
    from OCP.GeomLProp import GeomLProp_SLProps
    out = {}
    k0, k1, l0, l1 = a.Bounds()
    for side, lv in (lock or {}).items():
        if LOCK_ROWS.get(lv, 0) == 0:
            continue
        gap = ang = dk = 0.0
        for t in np.linspace(0, 1, n):
            if side in ("umin", "umax"):
                u, v = (k0 if side == "umin" else k1), l0 + (l1 - l0) * t
            else:
                u, v = k0 + (k1 - k0) * t, (l0 if side == "vmin" else l1)
            pa, pb = GeomLProp_SLProps(a, u, v, 2, 1e-7), GeomLProp_SLProps(b, u, v, 2, 1e-7)
            gap = max(gap, pa.Value().Distance(pb.Value()))
            if pa.IsNormalDefined() and pb.IsNormalDefined():
                c = max(-1.0, min(1.0, pa.Normal().Dot(pb.Normal()))); ang = max(ang, math.degrees(math.acos(c)))
            if pa.IsCurvatureDefined() and pb.IsCurvatureDefined():
                dk = max(dk, abs(pa.MeanCurvature() - pb.MeanCurvature()))
        out[side] = {"lock": lv, "gap": round(gap, 6), "ang": round(ang, 5), "dk": round(dk, 6)}
    return out


def nearest_pole(P, q):
    """제어점 표(nu×nv×3) 에서 점 q 에 가장 가까운 (i, j)."""
    d = np.linalg.norm(P - np.asarray(q, float), axis=2)
    i, j = np.unravel_index(np.argmin(d), d.shape)
    return int(i), int(j)
