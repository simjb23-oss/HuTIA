# 휴티아 3D 코너(조태산 2026-12-11) — 카티아 GSD Corner 의 「3D 코너」. 만나는(또는 거의 만나는) 두 곡선 사이를
# 반지름 R 의 호로 둥글게 잇는다. 두 곡선이 한 평면에 없어도 된다(호는 두 접선이 놓인 평면 위).
# 원본은 고치지 않는다 — import 하면 hutia_gsd.corner3d 가 생긴다.
#
#   corner3d(c1, c2, r, trim=True) → {"arc": cq.Edge, "center", "p1", "p2", "wire": 잘린 c1 + 호 + 잘린 c2 (trim 일 때),
#                                      "gap": 두 곡선 사이 가장 가까운 거리, "err": 호 끝 접선 어긋남(도)}
#   한 평면 위 곡선이면 접선이 꼭 맞고(err≈0), 평면 밖으로 휘는 곡선이면 끝점은 곡선 위 그대로 · 접선은 조금 어긋난다(err 로 알림).
#   곡선은 Edge 또는 Edge 하나짜리 Wire. 만나는 점에서 더 긴 쪽 가지를 남기고 그 사이 각에 호를 넣는다.
import math

import numpy as np
import cadquery as cq
from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.GCPnts import GCPnts_AbscissaPoint
from OCP.gp import gp_Pnt, gp_Vec


def _edge(c):
    if isinstance(c, cq.Wire):
        es = c.Edges()
        if len(es) != 1:
            raise RuntimeError("3D 코너: 선이 한 토막인 곡선을 고르세요(여러 토막 선은 먼저 하나로 이으세요)")
        return es[0]
    return c


class _Br:
    """곡선 한 가지: 만나는 점에서 멀어지는 쪽으로 잰 길이 s → 점 · 접선."""
    def __init__(self, e, u0):
        self.e = e; self.a = BRepAdaptor_Curve(e.wrapped); self.u0 = u0
        f, l = self.a.FirstParameter(), self.a.LastParameter()
        Lf = GCPnts_AbscissaPoint.Length_s(self.a, f, u0); Ll = GCPnts_AbscissaPoint.Length_s(self.a, u0, l)
        self.sign = 1.0 if Ll >= Lf else -1.0
        self.room = max(Ll, Lf)

    def u(self, s):
        return GCPnts_AbscissaPoint(self.a, self.sign * s, self.u0).Parameter()

    def at(self, s):
        p, v = gp_Pnt(), gp_Vec()
        self.a.D1(self.u(s), p, v)
        t = np.array([v.X(), v.Y(), v.Z()]) * self.sign
        return np.array([p.X(), p.Y(), p.Z()]), t / np.linalg.norm(t)

    def trimmed(self, s):
        """만나는 점 쪽을 잘라 낸 가지(s 에서 먼 끝까지)."""
        us = self.u(s); end = self.a.LastParameter() if self.sign > 0 else self.a.FirstParameter()
        lo, hi = sorted((us, end))
        c = BRep_curve(self.e)
        return cq.Edge(BRepBuilderAPI_MakeEdge(c, lo, hi).Edge())


def BRep_curve(e):
    from OCP.BRep import BRep_Tool
    return BRep_Tool.Curve_s(e.wrapped, 0.0, 1.0)


def _param_of(e, p):
    from OCP.GeomAPI import GeomAPI_ProjectPointOnCurve
    pr = GeomAPI_ProjectPointOnCurve(gp_Pnt(*p), BRep_curve(e))
    return pr.LowerDistanceParameter()


def _resid(b1, b2, s, r):
    A, T1 = b1.at(s[0]); B, T2 = b2.at(s[1])
    def nrm(T, D):
        n = D - (D @ T) * T; L = np.linalg.norm(n)
        return n / L if L > 1e-12 else n
    C1 = A + r * nrm(T1, B - A); C2 = B + r * nrm(T2, A - B)
    return C1 - C2, A, B, (C1 + C2) / 2, T1, T2


def corner3d(c1, c2, r, trim=True, tol=1e-7):
    r = float(r)
    if r <= 0:
        raise RuntimeError("3D 코너: 반지름은 0 보다 커야 합니다")
    e1, e2 = _edge(c1), _edge(c2)
    ds = BRepExtrema_DistShapeShape(e1.wrapped, e2.wrapped)
    if not ds.IsDone() or ds.NbSolution() < 1:
        raise RuntimeError("3D 코너: 두 곡선 사이 가장 가까운 점을 못 찾았습니다")
    P1 = ds.PointOnShape1(1); P2 = ds.PointOnShape2(1)
    P1 = np.array([P1.X(), P1.Y(), P1.Z()]); P2 = np.array([P2.X(), P2.Y(), P2.Z()]); gap = float(ds.Value())
    b1, b2 = _Br(e1, _param_of(e1, P1)), _Br(e2, _param_of(e2, P2))
    _, d1 = b1.at(0.0); _, d2 = b2.at(0.0)
    th = math.acos(max(-1.0, min(1.0, float(d1 @ d2))))
    if th < 1e-3 or th > math.pi - 1e-3:
        raise RuntimeError("3D 코너: 두 곡선이 만나는 곳에서 나란합니다 — 코너를 넣을 각이 없습니다")
    s0 = r / math.tan(th / 2) + gap / 2
    s = np.array([s0, s0])
    for _ in range(60):   # 가우스-뉴턴: 두 끝에서 잰 가운데가 같아지게
        F, *_ = _resid(b1, b2, s, r)
        if np.linalg.norm(F) < tol * max(1.0, r):
            break
        J = np.zeros((3, 2)); h = 1e-6 * max(1.0, s0)
        for k in range(2):
            sp = s.copy(); sp[k] += h
            J[:, k] = (_resid(b1, b2, sp, r)[0] - F) / h
        step = np.linalg.lstsq(J, -F, rcond=None)[0]
        lam = 1.0
        while lam > 1e-3:
            sn = np.clip(s + lam * step, 1e-9, None)
            if np.linalg.norm(_resid(b1, b2, sn, r)[0]) < np.linalg.norm(F):
                break
            lam /= 2
        s = sn
    F, A, B, C, T1, T2 = _resid(b1, b2, s, r)
    if s[0] > b1.room + 1e-9 or s[1] > b2.room + 1e-9:
        raise RuntimeError("3D 코너: 반지름이 너무 커서 곡선 밖까지 나갑니다 — 반지름을 줄이세요")
    # 한 평면에 없는 두 곡선에는 두 곳 모두 정확히 닿는 원이 없다 — 끝점은 곡선 위에 두고 접선 어긋남(err)을 알려 준다(반지름의 5% 까지)
    if np.linalg.norm(F) > 0.05 * r:
        raise RuntimeError(f"3D 코너: 두 곡선 모두에 닿는 호를 찾지 못했습니다(어긋남 {np.linalg.norm(F):.3g}mm) — 곡선이 같은 평면 가까이 있는지 보세요")
    u, v = A - C, B - C
    m = u / np.linalg.norm(u) + v / np.linalg.norm(v)
    M = C + r * m / np.linalg.norm(m)
    arc = cq.Edge.makeThreePointArc(cq.Vector(*A), cq.Vector(*M), cq.Vector(*B))
    ta = np.array(arc.tangentAt(0).toTuple()); tb = np.array(arc.tangentAt(1).toTuple())
    err = max(math.degrees(math.acos(min(1.0, abs(float(ta @ T1))))), math.degrees(math.acos(min(1.0, abs(float(tb @ T2))))))
    out = {"arc": arc, "center": tuple(C), "p1": tuple(A), "p2": tuple(B), "gap": gap, "err": err}
    if trim:
        k1, k2 = b1.trimmed(s[0]), b2.trimmed(s[1])
        out["wire"] = cq.Wire.assembleEdges([k1, arc, k2])
    return out


try:
    import hutia_gsd as _G
    if not hasattr(_G, "corner3d"):
        _G.corner3d = corner3d
except Exception:
    pass
