# 휴티아 조합 곡선(Combine) · 척추선(Spine) — 조태산 2026-12-11. 카티아 GSD 의 Combine · Spine.
# 원본은 고치지 않는다 — import 하면 hutia_gsd.combine · hutia_gsd.spine 이 생긴다.
#
#   combine(c1, c2, d1=None, d2=None) → cq.Shape(선들)
#     곡선 c1 을 d1 방향으로, c2 를 d2 방향으로 끝없이 민 두 면이 만나는 3D 곡선(예: 정면도 윤곽 × 평면도 윤곽 → 3D 모서리).
#     방향을 안 주면 곡선이 놓인 평면의 법선(카티아 「Normal」 방식). 곡선이 평면이 아니면 방향을 꼭 줘야 한다.
#   spine(planes=None, points=None) → cq.Wire
#     평면들(원점, 법선)을 순서대로 지나며 각 평면에 수직으로 뚫고 지나는 곡선(스윕 · 로프트의 척추선).
#     points 만 주면 그 점들을 지나는 매끈한 곡선. 평면 원점 대신 points 를 주면 그 점에서 그 평면을 수직으로 지난다.
#   spine_from_sections(wires) — 단면 선(닫힌 평면 곡선)들의 가운데 · 법선으로 spine.
import numpy as np
import cadquery as cq
from OCP.BRepAlgoAPI import BRepAlgoAPI_Section
from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
from OCP.gp import gp_Vec


def _u(v, what):
    v = np.asarray([float(t) for t in v], float); n = np.linalg.norm(v)
    if n < 1e-12:
        raise RuntimeError(f"{what}: 방향이 0 입니다")
    return v / n


def _pts(c, n=200):
    w = c if isinstance(c, cq.Wire) else cq.Wire.assembleEdges([c]) if isinstance(c, cq.Edge) else c
    return np.array([w.positionAt(t).toTuple() for t in np.linspace(0, 1, n)]), w


def curve_normal(c, tol=1e-6):
    """곡선이 놓인 평면의 법선. 곧은 선 · 평면이 아닌 곡선이면 None."""
    P, _ = _pts(c)
    Q = P - P.mean(0)
    _, s, vt = np.linalg.svd(Q, full_matrices=False)
    size = max(np.ptp(P, 0).max(), 1e-9)
    if s[1] < 1e-9 * size * len(P) ** 0.5 or s[2] > tol * size * len(P) ** 0.5:
        return None
    return vt[2]


def _prism(c, d, L):
    w = c if isinstance(c, (cq.Wire, cq.Edge)) else c
    sh = w.translate(cq.Vector(*(-d * L)))
    return BRepPrimAPI_MakePrism(sh.wrapped, gp_Vec(*(2 * L * d))).Shape()


def combine(c1, c2, d1=None, d2=None):
    if d1 is None:
        d1 = curve_normal(c1)
    if d2 is None:
        d2 = curve_normal(c2)
    if d1 is None or d2 is None:
        raise RuntimeError("조합 곡선: 평면 위 곡선이 아니면 미는 방향을 주세요")
    d1, d2 = _u(d1, "조합 곡선 방향 1"), _u(d2, "조합 곡선 방향 2")
    if np.linalg.norm(np.cross(d1, d2)) < 1e-6:
        raise RuntimeError("조합 곡선: 두 방향이 나란합니다 — 서로 다른 방향의 곡선을 고르세요(예: 정면도 · 평면도)")
    P1, _ = _pts(c1); P2, _ = _pts(c2)
    L = 10 * max(np.ptp(np.vstack([P1, P2]), 0).max(), 1.0) + np.linalg.norm(np.vstack([P1, P2]), axis=1).max()
    sec = BRepAlgoAPI_Section(_prism(c1, d1, L), _prism(c2, d2, L))
    sec.Approximation(True); sec.ComputePCurveOn1(False); sec.Build()
    if not sec.IsDone():
        raise RuntimeError("조합 곡선: 두 면이 만나는 곳을 구하지 못했습니다")
    res = cq.Shape.cast(sec.Shape())
    if not res.Edges():
        raise RuntimeError("조합 곡선: 두 곡선을 민 면이 만나지 않습니다 — 곡선 범위가 겹치는지 보세요")
    return res


def spine(planes=None, points=None):
    """planes: [(원점, 법선)…] · points: [점…]. 둘 다 주면 points[i] 에서 planes[i] 법선 방향으로 지난다."""
    tang = None
    if planes:
        P = [np.asarray(o, float) for o, _ in planes] if points is None else [np.asarray(p, float) for p in points]
        if points is not None and len(points) != len(planes):
            raise RuntimeError("척추선: 점 수와 평면 수가 다릅니다")
        tang = [_u(n, "척추선 평면 법선") for _, n in planes]
        for i in range(1, len(tang)):   # 법선 앞뒤를 가는 방향에 맞춘다
            step = P[i] - P[i - 1]
            if tang[i - 1] @ step < 0 and i == 1:
                tang[0] = -tang[0]
            if tang[i] @ tang[i - 1] < 0:
                tang[i] = -tang[i]
    elif points is not None:
        P = [np.asarray(p, float) for p in points]
    else:
        raise RuntimeError("척추선: 평면이나 점을 주세요")
    if len(P) < 2:
        raise RuntimeError("척추선: 평면(점)이 두 개 이상이어야 합니다")
    for a, b in zip(P, P[1:]):
        if np.linalg.norm(b - a) < 1e-9:
            raise RuntimeError("척추선: 같은 자리의 평면(점)이 두 번 있습니다")
    V = [cq.Vector(*map(float, p)) for p in P]
    if tang is None:
        e = cq.Edge.makeSpline(V)
    else:
        e = cq.Edge.makeSpline(V, tangents=[cq.Vector(*map(float, t)) for t in tang], scale=True)
    return cq.Wire.assembleEdges([e])


def spine_from_sections(wires):
    planes = []
    for w in wires:
        P, _ = _pts(w)
        n = curve_normal(w)
        if n is None:
            raise RuntimeError("척추선: 단면이 평면 곡선이 아닙니다")
        planes.append((cq.Shape.centerOfMass(cq.Face.makeFromWires(w)).toTuple() if w.IsClosed() else tuple(P.mean(0)), n))
    return spine(planes)


try:
    import hutia_gsd as _G
    for _k, _f in (("combine", combine), ("spine", spine), ("spine_from_sections", spine_from_sections)):
        if not hasattr(_G, _k):
            setattr(_G, _k, _f)
except Exception:
    pass
