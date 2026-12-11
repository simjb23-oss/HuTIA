# 휴티아 곡면(GSD) 명령 3개 더 — 조합 곡선 · 척추선 · 법칙(가변 피치 나선) (김춘배 2026-12-11, 심준보 msg_21468fc7 「없는 거 다 넣어」)
# 순수 계산(파일 · 네트워크 없음). 곡면 설계 화면에는 install() 한 번 — run_op 를 감싸 "combine" · "spine" · "law_helix" 작업을 더한다.
#   combine(c1, c2, d1=None, d2=None)       두 곡선을 각자 방향으로 밀어 만난 곡선(카티아 Combine — 방향을 안 주면 곡선 평면의 법선 = 「법선 조합」)
#   spine(sections, extra_pts=())            단면(닫힌 선 · 평면)들에 수직으로 지나는 척추선(카티아 Spine) — 단면 가운데를 지나고 그 평면 법선을 접선으로
#   Law(kind, a, b, pts)                     법칙: "const" · "linear" · "s"(S자) · "points"(t, 값 목록) → law(t), t 0~1
#   law_helix(r, height, pitch_law, …)       피치가 법칙을 따르는 나선(원액기 스크류 가변 피치)
import math

import numpy as np
import cadquery as cq
from OCP.BRepAlgoAPI import BRepAlgoAPI_Section
from OCP.GeomAPI import GeomAPI_Interpolate, GeomAPI_PointsToBSpline
from OCP.TColgp import TColgp_HArray1OfPnt, TColgp_Array1OfVec, TColgp_Array1OfPnt
from OCP.TColStd import TColStd_HArray1OfBoolean
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
from OCP.gp import gp_Pnt, gp_Vec
from OCP.GeomAbs import GeomAbs_C2

import hutia_gsd as G


def _v(p):
    return np.array(p.toTuple() if hasattr(p, "toTuple") else p, dtype=float)


def _edges(s):
    return s.Edges() if hasattr(s, "Edges") else [cq.Edge(s)]


def _plane_normal(curve):
    """평면 곡선의 법선(표본점 SVD). 직선이면 None."""
    P = np.array([e.positionAt(t).toTuple() for e in _edges(curve) for t in np.linspace(0, 1, 40)])
    c = P.mean(axis=0); _, s, vt = np.linalg.svd(P - c)
    if s[1] < 1e-9 * max(1, s[0]):
        return None
    if s[2] > 1e-6 * max(1.0, s[0]):
        raise RuntimeError("곡선이 평면에 있지 않습니다 — 미는 방향을 주세요")
    return vt[2], c


# ───────── 조합 곡선 ─────────
def _sweep_wall(curve, d, L):
    d = d / np.linalg.norm(d)
    fs = []
    for e in _edges(curve):
        e2 = e.translate(cq.Vector(*(-d * L)))
        fs.append(G.extrude_surf(e2, tuple(d), 2 * L))
    return cq.Compound.makeCompound(fs)


def combine(c1, c2, d1=None, d2=None):
    """c1 을 d1 쪽으로, c2 를 d2 쪽으로 한없이 민 두 벽이 만나는 곡선."""
    bb = cq.Compound.makeCompound(_edges(c1) + _edges(c2)).BoundingBox()
    L = 2 * bb.DiagonalLength + 10
    if d1 is None:
        n = _plane_normal(c1)
        if n is None:
            raise RuntimeError("첫 곡선이 직선이라 방향을 정할 수 없습니다 — 방향을 주세요")
        d1 = n[0]
    if d2 is None:
        n = _plane_normal(c2)
        if n is None:
            raise RuntimeError("둘째 곡선이 직선이라 방향을 정할 수 없습니다 — 방향을 주세요")
        d2 = n[0]
    d1, d2 = _v(d1), _v(d2)
    if np.linalg.norm(np.cross(d1 / np.linalg.norm(d1), d2 / np.linalg.norm(d2))) < 1e-6:
        raise RuntimeError("두 방향이 나란해 만나는 곡선이 정해지지 않습니다")
    w1, w2 = _sweep_wall(c1, d1, L), _sweep_wall(c2, d2, L)
    sec = BRepAlgoAPI_Section(w1.wrapped, w2.wrapped); sec.Build()
    es = cq.Shape.cast(sec.Shape()).Edges()
    if not es:
        raise RuntimeError("두 곡선을 민 벽이 만나지 않습니다")
    try:
        ws = cq.Wire.combine(es)
        return ws[0] if len(ws) == 1 else cq.Compound.makeCompound(ws)
    except Exception:
        return cq.Compound.makeCompound(es)


# ───────── 척추선 ─────────
def _section_frame(sec):
    """단면(Wire · Face · Edge) → (가운데, 법선)."""
    if isinstance(sec, cq.Face):
        return _v(sec.Center()), _v(sec.normalAt())
    n = _plane_normal(sec)
    if n is None:
        raise RuntimeError("단면은 평면 곡선이어야 합니다")
    try:
        c = _v(cq.Face.makeFromWires(sec if isinstance(sec, cq.Wire) else cq.Wire.assembleEdges(_edges(sec))).Center())
    except Exception:
        c = n[1]
    return c, n[0]


def spine(sections):
    """단면 둘 이상에 수직으로 지나는 매끈한 곡선 — 각 단면 가운데를 지나고 접선 = 그 단면 법선."""
    if len(sections) < 2:
        raise RuntimeError("단면을 둘 이상 고르세요")
    fr = [_section_frame(s) for s in sections]
    C = [f[0] for f in fr]; N = [f[1] for f in fr]
    for k in range(len(N)):   # 법선 방향을 진행 방향으로 맞춘다
        go = C[min(k + 1, len(C) - 1)] - C[max(k - 1, 0)]
        if N[k] @ go < 0:
            N[k] = -N[k]
    pts = TColgp_HArray1OfPnt(1, len(C)); tans = TColgp_Array1OfVec(1, len(C))
    flags = TColStd_HArray1OfBoolean(1, len(C))
    for i, (c, n) in enumerate(zip(C, N)):
        pts.SetValue(i + 1, gp_Pnt(*map(float, c)))
        tans.SetValue(i + 1, gp_Vec(*map(float, n)))
        flags.SetValue(i + 1, True)
    it = GeomAPI_Interpolate(pts, False, 1e-6)
    it.Load(tans, flags, True); it.Perform()
    if not it.IsDone():
        raise RuntimeError("척추선을 만들지 못했습니다")
    return cq.Edge(BRepBuilderAPI_MakeEdge(it.Curve()).Edge())


# ───────── 법칙 ─────────
class Law:
    """t(0~1) → 값. kind: const(a) · linear(a→b) · s(a→b, S자: 양 끝 기울기 0) · points([(t, 값)…], 매끈하게 이음)."""

    def __init__(self, kind="linear", a=0.0, b=1.0, pts=None):
        self.kind, self.a, self.b = kind, float(a), float(b)
        self.pts = sorted((float(t), float(v)) for t, v in (pts or []))
        if kind == "points" and len(self.pts) < 2:
            raise RuntimeError("점 법칙은 (t, 값)이 둘 이상 있어야 합니다")
        if kind not in ("const", "linear", "s", "points"):
            raise RuntimeError(f"모르는 법칙: {kind}")

    def __call__(self, t):
        t = min(1.0, max(0.0, float(t)))
        if self.kind == "const":
            return self.a
        if self.kind == "linear":
            return self.a + (self.b - self.a) * t
        if self.kind == "s":
            return self.a + (self.b - self.a) * (3 * t * t - 2 * t ** 3)
        T = [p[0] for p in self.pts]; Vv = [p[1] for p in self.pts]
        if t <= T[0]:
            return Vv[0]
        if t >= T[-1]:
            return Vv[-1]
        k = max(i for i in range(len(T)) if T[i] <= t)
        u = (t - T[k]) / (T[k + 1] - T[k])
        return Vv[k] + (Vv[k + 1] - Vv[k]) * (3 * u * u - 2 * u ** 3)   # 점마다 기울기 0 — 넘치지 않음

    def to_dict(self):
        return {"kind": self.kind, "a": self.a, "b": self.b, "pts": self.pts}

    @classmethod
    def from_dict(cls, d):
        return cls(d.get("kind", "linear"), d.get("a", 0), d.get("b", 1), d.get("pts"))


def law_helix(r=20.0, height=100.0, pitch=None, center=(0, 0, 0), left=False, r_law=None, n_per_turn=48):
    """높이 height 까지 오르는 나선. pitch = Law(높이 비율 → 피치 mm) · 숫자. r_law = 반지름 법칙(원뿔 스크류)."""
    pitch = pitch if isinstance(pitch, Law) else Law("const", pitch or 10.0)
    r_law = r_law if isinstance(r_law, Law) else Law("const", r)
    if height <= 0:
        raise RuntimeError("높이는 0보다 커야 합니다")
    pts = [(0.0, 0.0)]   # (z, θ)
    z, th = 0.0, 0.0
    dz = height / 4000
    while z < height - 1e-12:
        p = pitch(z / height)
        if p <= 0:
            raise RuntimeError("피치는 0보다 커야 합니다")
        st = min(dz, height - z)
        th += 2 * math.pi * st / p; z += st
        pts.append((z, th))
    turns = th / (2 * math.pi)
    n = max(8, int(turns * n_per_turn))
    zs = np.array([p[0] for p in pts]); ths = np.array([p[1] for p in pts])
    sgn = -1 if left else 1
    cx, cy, cz = center
    arr = TColgp_Array1OfPnt(1, n + 1)
    for i in range(n + 1):
        t = th * i / n; zz = float(np.interp(t, ths, zs)); rr = r_law(zz / height)
        arr.SetValue(i + 1, gp_Pnt(cx + rr * math.cos(sgn * t), cy + rr * math.sin(sgn * t), cz + zz))
    curve = GeomAPI_PointsToBSpline(arr, 3, 8, GeomAbs_C2, 1e-4).Curve()
    return cq.Edge(BRepBuilderAPI_MakeEdge(curve).Edge()), {"turns": float(turns)}


# ───────── 곡면 설계 화면에 끼우기 ─────────
NAMES = {"combine": "조합 곡선", "spine": "척추선", "law_helix": "법칙 나선(가변 피치)"}


def install(app=None):
    """combine: inputs = 곡선 둘(모서리 — 그 전체 모양을 씀), params {d1, d2}
    spine: inputs = 단면 둘 이상(면 또는 모서리 — 그 전체 모양), params {}
    law_helix: inputs 없음, params {r, height, pitch: Law dict | 숫자, r_law, left}"""
    import hutia_gsd_ui as GU
    if getattr(GU, "_more5_installed", False):
        return
    # 0.6: combine · spine 은 원본 hutia_gsd_combine 것을 쓴다 — 여기선 law_helix 만 끼움(룰라 2026-12-11)
    GU.OPS.setdefault("law_helix", NAMES["law_helix"])
    orig_run = GU.run_op

    def run_op(app_, o):
        p = dict(o.get("params", {})); ins = o.get("inputs", []); op = o["op"]
        if op == "law_helix":
            pl = p.get("pitch", 10.0); rl = p.get("r_law")
            e, info = law_helix(float(p.get("r", 20)), float(p.get("height", 100)), Law.from_dict(pl) if isinstance(pl, dict) else float(pl),
                                left=bool(p.get("left")), r_law=Law.from_dict(rl) if isinstance(rl, dict) else None)
            return e, f"나선 {info['turns']:.2f}바퀴"
        return orig_run(app_, o)
    GU.run_op = run_op
    GU._more5_installed = True
