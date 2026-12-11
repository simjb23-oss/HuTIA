# 휴티아 곡면(GSD) 명령 더 — 트림 풀기 · 법칙(가변 띄우기 · 가변 쓸기 · 가변 구배 곡면) · 전개 (김춘배 2026-12-11, 곽두팔 msg_a019fbe5)
# 순수 계산(파일 · 네트워크 없음). 곡면 설계 화면에는 install(app) 한 번 — run_op 를 감싸 작업 5개를 더하고 패널 단추를 단다.
#   untrim(shape, holes_only=False)          면: 바탕 곡면의 본래 범위로(자른 자국 · 구멍 지움) · 모서리: 바탕 곡선 전체(원호 → 원)  (카티아 Untrim)
#   law_offset(face, law, along="u")          면을 법선 쪽으로 띄우되 거리가 u(또는 v) 를 따라 법칙대로 바뀐다
#   law_sweep(profile, path, scale, twist)    단면을 길을 따라 쓸면서 크기(배율) · 비틀기(°)가 법칙대로 바뀐다 — solid=True 면 입체
#   law_draft(curve, d, height, angle)        곡선에서 d 방향으로 height 만큼 세운 곡면, 바깥으로 눕는 각도(°)가 곡선 길이를 따라 법칙대로(카티아 Sweep with draft · law)
#   develop(curve, face) / unroll(curve, face) 평면 곡선을 원통 · 원뿔 곡면에 감아 붙이기(카티아 Develop) / 그 반대로 펴기 — 길이가 그대로
#   Law 는 hutia_gsd_more5.Law 를 쓴다(원본에 없으면 같은 것을 여기 둔 것으로).
# 앱에 붙이기: import hutia_gsd_more7; hutia_gsd_more7.install(self)  — hutia_gsd_ui 패널 뒤
import math

import numpy as np
import cadquery as cq
from OCP.BRep import BRep_Tool
from OCP.BRepTools import BRepTools
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakeEdge
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepGProp import BRepGProp_Face
from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Cone, GeomAbs_C2
from OCP.GeomAPI import GeomAPI_PointsToBSplineSurface, GeomAPI_PointsToBSpline
from OCP.TColgp import TColgp_Array2OfPnt, TColgp_Array1OfPnt
from OCP.gp import gp_Pnt, gp_Vec, gp_Ax3, gp_Dir, gp_Trsf

try:
    from hutia_gsd_more5 import Law
except Exception:   # 원본에 법칙이 아직 없을 때 — hutia_gsd_more5.Law 와 같은 것
    class Law:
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
            T = [p[0] for p in self.pts]; V = [p[1] for p in self.pts]
            if t <= T[0]:
                return V[0]
            if t >= T[-1]:
                return V[-1]
            k = max(i for i in range(len(T)) if T[i] <= t)
            u = (t - T[k]) / (T[k + 1] - T[k])
            return V[k] + (V[k + 1] - V[k]) * (3 * u * u - 2 * u ** 3)

        def to_dict(self):
            return {"kind": self.kind, "a": self.a, "b": self.b, "pts": self.pts}

        @classmethod
        def from_dict(cls, d):
            return cls(d.get("kind", "linear"), d.get("a", 0), d.get("b", 1), d.get("pts"))

BIG = 1e50


def as_law(x, default=0.0):
    if isinstance(x, Law):
        return x
    if isinstance(x, dict):
        return Law.from_dict(x)
    return Law("const", default if x is None else float(x))


def _v(p):
    return np.array(p.toTuple() if hasattr(p, "toTuple") else p, dtype=float)


def _unit(v):
    v = np.asarray(v, dtype=float); n = np.linalg.norm(v)
    if n < 1e-12:
        raise RuntimeError("방향의 길이가 0 입니다")
    return v / n


def _edges(s):
    if isinstance(s, cq.Edge):
        return [s]
    return s.Edges() if hasattr(s, "Edges") else [cq.Edge(s)]


def _bspline(points, closed=False):
    pts = [np.asarray(p, dtype=float) for p in points]
    if closed and np.linalg.norm(pts[0] - pts[-1]) > 1e-9:
        pts.append(pts[0])
    arr = TColgp_Array1OfPnt(1, len(pts))
    for i, p in enumerate(pts):
        arr.SetValue(i + 1, gp_Pnt(*map(float, p)))
    c = GeomAPI_PointsToBSpline(arr, 3, 8, GeomAbs_C2, 1e-5).Curve()
    return cq.Edge(BRepBuilderAPI_MakeEdge(c).Edge())


# ───────── ① 트림 풀기 ─────────
def _untrim_face(f, holes_only=False):
    srf = BRep_Tool.Surface_s(f.wrapped)
    if holes_only:   # 바깥 경계는 두고 안쪽 구멍만 지운다
        mk = BRepBuilderAPI_MakeFace(srf, f.outerWire().wrapped, True)
        if not mk.IsDone():
            raise RuntimeError("구멍 지우기: 바깥 경계로 면을 다시 만들지 못했습니다")
        return cq.Face(mk.Face()).fix()
    u0, u1, v0, v1 = srf.Bounds()
    fu0, fu1, fv0, fv1 = BRepTools.UVBounds_s(f.wrapped)
    if srf.IsUPeriodic():
        u0, u1 = fu0, fu0 + srf.UPeriod()
    if srf.IsVPeriodic():
        v0, v1 = fv0, fv0 + srf.VPeriod()
    if abs(u0) > BIG or abs(u1) > BIG:   # 끝없는 쪽(평면 · 원통 높이)은 자른 자국의 바깥 테두리 상자까지
        u0, u1 = fu0, fu1
    if abs(v0) > BIG or abs(v1) > BIG:
        v0, v1 = fv0, fv1
    mk = BRepBuilderAPI_MakeFace(srf, u0, u1, v0, v1, 1e-6)
    if not mk.IsDone():
        raise RuntimeError("트림 풀기: 바탕 곡면으로 면을 만들지 못했습니다")
    return cq.Face(mk.Face())


def _untrim_edge(e):
    c = BRep_Tool.Curve_s(e.wrapped, 0.0, 0.0); a, b = BRep_Tool.Range_s(e.wrapped)
    if c is None:
        raise RuntimeError("트림 풀기: 모서리에 3D 곡선이 없습니다")
    if c.IsPeriodic():
        a, b = c.FirstParameter(), c.FirstParameter() + c.Period()
    else:
        f0, f1 = c.FirstParameter(), c.LastParameter()
        if abs(f0) < BIG:
            a = f0
        if abs(f1) < BIG:
            b = f1
    return cq.Edge(BRepBuilderAPI_MakeEdge(c, a, b).Edge())


def untrim(shape, holes_only=False):
    """면 · 곡면 · 모서리 → 자르기 전 모양. 여러 면이면 면마다 따로 풀어 묶음으로."""
    if isinstance(shape, cq.Edge):
        return _untrim_edge(shape)
    fs = shape.Faces() if not isinstance(shape, cq.Face) else [shape]
    if not fs:
        es = _edges(shape)
        if not es:
            raise RuntimeError("트림 풀기: 면이나 모서리를 고르세요")
        out = [_untrim_edge(e) for e in es]
        return out[0] if len(out) == 1 else cq.Compound.makeCompound(out)
    out = [_untrim_face(f, holes_only) for f in fs]
    return out[0] if len(out) == 1 else cq.Compound.makeCompound(out)


# ───────── ② 법칙 ─────────
def _face_point_normal(face, u, v, gp=None):
    gp = gp or BRepGProp_Face(face.wrapped)
    p = gp_Pnt(); n = gp_Vec(); gp.Normal(u, v, p, n)
    nn = np.array([n.X(), n.Y(), n.Z()])
    return np.array([p.X(), p.Y(), p.Z()]), nn / max(np.linalg.norm(nn), 1e-15)


def law_offset(face, law, along="u", n=25):
    """면을 법선 쪽으로 law(t) mm 띄운 곡면. t = 0~1 이 u(또는 v) 처음 → 끝. 결과는 면의 u·v 상자 전체(구멍은 메워짐)."""
    if not isinstance(face, cq.Face):
        fs = face.Faces()
        if len(fs) != 1:
            raise RuntimeError("법칙 띄우기: 면 하나를 고르세요")
        face = fs[0]
    law = as_law(law)
    u0, u1, v0, v1 = BRepTools.UVBounds_s(face.wrapped)
    nu = nv = max(6, int(n))
    arr = TColgp_Array2OfPnt(1, nu, 1, nv); gp = BRepGProp_Face(face.wrapped)
    for i in range(nu):
        for j in range(nv):
            su, sv = i / (nu - 1), j / (nv - 1)
            p, nn = _face_point_normal(face, u0 + (u1 - u0) * su, v0 + (v1 - v0) * sv, gp)
            q = p + nn * law(su if along == "u" else sv)
            arr.SetValue(i + 1, j + 1, gp_Pnt(*map(float, q)))
    s = GeomAPI_PointsToBSplineSurface(arr, 3, 8, GeomAbs_C2, 1e-4).Surface()
    return cq.Face(BRepBuilderAPI_MakeFace(s, 1e-6).Face())


def _path_samples(path, n):
    """길(모서리 · 이어진 선) → 길이 비율 t 마다 (점, 접선)."""
    es = _edges(path)
    if len(es) == 1:
        e = es[0]
        return [(_v(e.positionAt(t)), _unit(_v(e.tangentAt(t)))) for t in np.linspace(0, 1, n)]
    w = cq.Wire.assembleEdges(es)
    return [(_v(w.positionAt(t)), _unit(_v(w.tangentAt(t)))) for t in np.linspace(0, 1, n)]


def _rmf(samples):
    """회전 최소 틀(이중 반사) — 길을 따라 비틀림 없이 옮겨 가는 X 축."""
    P = [s[0] for s in samples]; T = [s[1] for s in samples]
    a = np.array([1.0, 0, 0]) if abs(T[0][0]) < 0.9 else np.array([0, 1.0, 0])
    X = [_unit(a - (a @ T[0]) * T[0])]
    for i in range(len(P) - 1):
        v1 = P[i + 1] - P[i]; c1 = v1 @ v1
        if c1 < 1e-18:
            X.append(X[-1]); continue
        rL = X[i] - (2 / c1) * (v1 @ X[i]) * v1; tL = T[i] - (2 / c1) * (v1 @ T[i]) * v1
        v2 = T[i + 1] - tL; c2 = v2 @ v2
        r = rL if c2 < 1e-18 else rL - (2 / c2) * (v2 @ rL) * v2
        X.append(_unit(r - (r @ T[i + 1]) * T[i + 1]))
    return X


def _profile_wire(profile):
    if isinstance(profile, cq.Wire):
        return profile
    if isinstance(profile, cq.Face):
        return profile.outerWire()
    es = _edges(profile)
    return cq.Wire.assembleEdges(es)


def law_sweep(profile, path, scale=1.0, twist=0.0, n=13, solid=True, ruled=False):
    """profile(닫힌 선 · 평면 면)을 path 를 따라 쓸어 간다. 길 처음 틀에서 본 단면 자리를 그대로 옮기며
    scale(t) 배(길 위 점 둘레) · twist(t)° (접선 둘레)로 바꾼다. t = 길이 비율 0~1."""
    sc, tw = as_law(scale, 1.0), as_law(twist, 0.0)
    w = _profile_wire(profile)
    n = max(3, int(n))
    S = _path_samples(path, n); X = _rmf(S)
    P0, T0 = S[0]
    ax0 = gp_Ax3(gp_Pnt(*map(float, P0)), gp_Dir(*map(float, T0)), gp_Dir(*map(float, X[0])))
    secs = []
    for i, ((P, T), x) in enumerate(zip(S, X)):
        t = i / (n - 1); k = sc(t)
        if k <= 0:
            raise RuntimeError("배율은 0보다 커야 합니다")
        a = math.radians(tw(t)); y = np.cross(T, x)
        xr = math.cos(a) * x + math.sin(a) * y
        ax = gp_Ax3(gp_Pnt(*map(float, P)), gp_Dir(*map(float, T)), gp_Dir(*map(float, xr)))
        tr = gp_Trsf(); tr.SetDisplacement(ax0, ax)
        ws = _xf(w, tr)
        if abs(k - 1) > 1e-12:
            sc_ = gp_Trsf(); sc_.SetScale(gp_Pnt(*map(float, P)), float(k)); ws = _xf(ws, sc_)
        secs.append(ws)
    closed = w.IsClosed()
    if solid and closed:
        out = cq.Solid.makeLoft(secs, ruled)
    else:
        out = cq.Shell.makeLoft(secs, ruled) if hasattr(cq.Shell, "makeLoft") else cq.Solid.makeLoft(secs, ruled).Shells()[0]
    return out


def _xf(shape, tr):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    return cq.Shape.cast(BRepBuilderAPI_Transform(shape.wrapped, tr, True).Shape())


def law_draft(curve, d=(0, 0, 1), height=20.0, angle=0.0, side=1, n=60):
    """곡선에서 d 쪽으로 height 만큼 세운 곡면. 위로 갈수록 바깥으로 angle(t)° 눕는다(t = 곡선 길이 비율).
    바깥 = 닫힌 평면 곡선이면 가운데에서 먼 쪽, 열린 곡선이면 접선×d 쪽(side=-1 이면 반대)."""
    law = as_law(angle)
    d = _unit(d); es = _edges(curve)
    w = cq.Wire.assembleEdges(es) if len(es) > 1 else None
    closed = (w.IsClosed() if w is not None else es[0].IsClosed())
    pos = (lambda t: _v(w.positionAt(t))) if w is not None else (lambda t: _v(es[0].positionAt(t)))
    tan = (lambda t: _unit(_v(w.tangentAt(t)))) if w is not None else (lambda t: _unit(_v(es[0].tangentAt(t))))
    ts = np.linspace(0, 1, max(8, int(n)))
    ctr = np.mean([pos(t) for t in ts], axis=0)
    top, bot = [], []
    for t in ts:
        p = pos(t); T = tan(t); N = np.cross(T, d)
        if np.linalg.norm(N) < 1e-9:
            raise RuntimeError("곡선이 세우는 방향과 나란한 자리가 있습니다")
        N = _unit(N)
        if closed:
            r = (p - ctr) - ((p - ctr) @ d) * d
            if r @ N < 0:
                N = -N
        elif side < 0:
            N = -N
        a = math.radians(law(t))
        if abs(a) >= math.radians(89):
            raise RuntimeError("구배 각도는 −89° ~ 89° 안이어야 합니다")
        bot.append(p); top.append(p + height * d + height * math.tan(a) * N)
    lo, hi = _bspline(bot, closed), _bspline(top, closed)
    return cq.Face.makeRuledSurface(lo, hi)


# ───────── ③ 전개 ─────────
def _rev_frame(face):
    """원통 · 원뿔 면 → ("cyl", 축점, 축, R) · ("cone", 꼭짓점, 축(열리는 쪽), 반각)."""
    ad = BRepAdaptor_Surface(face.wrapped); ty = ad.GetType()
    if ty == GeomAbs_Cylinder:
        c = ad.Cylinder(); ax = c.Axis()
        L = ax.Location(); D = ax.Direction()
        return "cyl", np.array([L.X(), L.Y(), L.Z()]), np.array([D.X(), D.Y(), D.Z()]), c.Radius()
    if ty == GeomAbs_Cone:
        c = ad.Cone(); A = c.Apex(); D = c.Axis().Direction(); al = c.SemiAngle()
        a = np.array([D.X(), D.Y(), D.Z()])
        if al < 0:
            a, al = -a, -al
        return "cone", np.array([A.X(), A.Y(), A.Z()]), a, al
    raise RuntimeError("전개: 원통이나 원뿔 면을 고르세요(감아 붙일 곡면)")


def _plane_dir(curve, a):
    """곡선 평면의 법선 — 감을 면과 맞닿는 쪽(e1)을 정한다."""
    P = np.array([e.positionAt(t).toTuple() for e in _edges(curve) for t in np.linspace(0, 1, 30)])
    c = P.mean(axis=0); _, s, vt = np.linalg.svd(P - c)
    nrm = vt[2] if s[1] > 1e-9 * max(1, s[0]) else None
    return P, c, nrm


def _basis(kind, O, a, curve_or_pt):
    """e1 = 축에서 곡선(평면) 쪽으로 · e2 = a × e1."""
    c = np.asarray(curve_or_pt, dtype=float)
    r = (c - O) - ((c - O) @ a) * a
    if np.linalg.norm(r) < 1e-9:
        r = np.array([1.0, 0, 0]) - a[0] * a
        if np.linalg.norm(r) < 1e-9:
            r = np.array([0, 1.0, 0]) - a[1] * a
    e1 = _unit(r); e2 = np.cross(a, e1)
    return e1, e2


def _contact_dir(curve, O, a, normal=None):
    """(점으로 돌려줌) 곡선이 놓인 평면이 곡면에 닿는 쪽 — 평면 법선에서 축 성분을 뺀 방향(곡선 쪽으로).
    곧은 선이라 평면이 없으면 가운데 점에서 선 방향 성분을 뺀 방향."""
    P, c, nrm = _plane_dir(curve, a)
    nrm = np.asarray(normal, dtype=float) if normal is not None else nrm
    rc = (c - O) - ((c - O) @ a) * a
    if nrm is not None:
        r = nrm - (nrm @ a) * a
        if np.linalg.norm(r) > 1e-6:
            r = _unit(r)
            return O + (r if r @ rc >= 0 else -r)
    d = P[-1] - P[0]; d = d - (d @ a) * a
    if np.linalg.norm(d) > 1e-9:
        d = _unit(d); rc = rc - (rc @ d) * d
    return c if np.linalg.norm(rc) < 1e-9 else O + rc


def develop(curve, face, n=200, normal=None):
    """평면 곡선을 원통 · 원뿔에 감아 붙인 곡선(길이 그대로). 곡선 평면은 곡면에 기대어 있다고 보고
    (원통: 축 방향 = 높이, 둘레 방향 = 펼친 길이) 곡면에 맞닿는 줄(곡선 가운데 쪽 모선)을 기준으로 감는다."""
    kind, O, a, k = _rev_frame(face)
    r = _contact_dir(curve, O, a, normal)
    e1, e2 = _basis(kind, O, a, r)
    pts = np.array([e.positionAt(t).toTuple() for e in _edges(curve) for t in np.linspace(0, 1, max(20, n // len(_edges(curve))))])
    out = []
    if kind == "cyl":
        R = k
        for p in pts:
            s = (p - O) @ e2; h = (p - O) @ a; th = s / R
            out.append(O + h * a + R * (math.cos(th) * e1 + math.sin(th) * e2))
    else:
        al = k; g = math.cos(al) * a + math.sin(al) * e1
        for p in pts:
            x = (p - O) @ g; s = (p - O) @ e2
            rho = math.hypot(x, s); phi = math.atan2(s, x); th = phi / math.sin(al)
            out.append(O + rho * (math.cos(al) * a + math.sin(al) * (math.cos(th) * e1 + math.sin(th) * e2)))
    return _bspline(_dedupe(out), _closed(curve))


def unroll(curve, face, ref=None, n=200):
    """원통 · 원뿔 위 곡선을 그 면에 맞닿는 평면(ref 점 쪽 모선에서 접하는 평면)으로 편 곡선(길이 그대로)."""
    kind, O, a, k = _rev_frame(face)
    pts = np.array([e.positionAt(t).toTuple() for e in _edges(curve) for t in np.linspace(0, 1, max(20, n // len(_edges(curve))))])
    e1, e2 = _basis(kind, O, a, pts.mean(axis=0) if ref is None else ref)
    out, prev = [], None
    for p in pts:
        r = (p - O) - ((p - O) @ a) * a
        th = math.atan2(r @ e2, r @ e1)
        if prev is not None:   # 한 바퀴 넘게 감긴 곡선 — 각도를 잇는다
            th += 2 * math.pi * round((prev - th) / (2 * math.pi))
        prev = th
        if kind == "cyl":
            R = k; h = (p - O) @ a
            out.append(O + R * e1 + h * a + R * th * e2)
        else:
            al = k; rho = np.linalg.norm(p - O); phi = th * math.sin(al)
            g = math.cos(al) * a + math.sin(al) * e1
            out.append(O + rho * (math.cos(phi) * g + math.sin(phi) * e2))
    return _bspline(_dedupe(out), _closed(curve))


def _closed(curve):
    es = _edges(curve)
    try:
        return (cq.Wire.assembleEdges(es).IsClosed() if len(es) > 1 else es[0].IsClosed())
    except Exception:
        return False


def _dedupe(pts):
    out = [np.asarray(pts[0])]
    for p in pts[1:]:
        if np.linalg.norm(np.asarray(p) - out[-1]) > 1e-7:
            out.append(np.asarray(p))
    if len(out) > 2 and np.linalg.norm(out[0] - out[-1]) < 1e-6:
        out = out[:-1]
    return out


# ───────── 곡면 설계 화면에 끼우기 ─────────
# 값은 낱개 숫자로 둔다 — 트리 「값 고치기」 창이 숫자 칸만 고치므로(법칙 꼴 law 는 글자: const · linear · s · points + pts)
NAMES = {"untrim": "트림 풀기", "law_offset": "법칙 띄우기", "law_sweep": "법칙 쓸기", "law_draft": "법칙 구배 곡면", "develop": "전개(감기 · 펴기)"}
DEFAULTS = {"untrim": {"holes_only": False},
            "law_offset": {"law": "linear", "d0": 1.0, "d1": 5.0, "v_dir": False},
            "law_sweep": {"law": "linear", "s0": 1.0, "s1": 0.5, "tw0": 0.0, "tw1": 0.0, "solid": True},
            "law_draft": {"law": "linear", "ang0": 0.0, "ang1": 5.0, "height": 20.0, "dx": 0.0, "dy": 0.0, "dz": 1.0, "flip": False},
            "develop": {"unroll": False}}
TIPS = {"untrim": "면 · 곡면 · 모서리를 고르세요(Ctrl 여러 개) → 자르기 전 바탕 곡면 · 곡선 전체(원호 → 원). 「구멍만」 이면 바깥 경계는 두고 구멍만 메움",
        "law_offset": "면 하나 → 법선 쪽으로 띄우되 거리가 처음 d0 → 끝 d1 로 바뀐다(u 방향, 「v 방향」 켜면 v). 법칙: linear · s(S자) · const",
        "law_sweep": "단면(닫힌 선) → 길(선) 차례로 고르세요 → 길을 따라 배율 s0 → s1 · 비틀기 tw0° → tw1° 로 바뀌며 쓸기(닫힌 단면이면 입체)",
        "law_draft": "곡선 하나 → (dx, dy, dz) 쪽으로 높이만큼 세우고 바깥으로 ang0° → ang1° 눕힌 곡면(곡선 길이를 따라 바뀜, 금형 가변 구배 벽)",
        "develop": "평면 곡선 → 원통 · 원뿔 면 차례로 고르세요 → 곡면에 감아 붙인 곡선(길이 그대로, 로고 · 눈금 · 나사 홈 선). 「펴기」 면 곡면 위 곡선을 평면으로"}
NM = {"holes_only": "구멍만 메움(바깥 경계 그대로)", "law": "법칙", "d0": "처음 거리(mm)", "d1": "끝 거리(mm)", "v_dir": "v 방향을 따라",
      "s0": "처음 배율", "s1": "끝 배율", "tw0": "처음 비틀기(°)", "tw1": "끝 비틀기(°)", "solid": "닫힌 단면이면 입체로",
      "ang0": "처음 구배(°)", "ang1": "끝 구배(°)", "height": "높이(mm)", "dx": "방향 x", "dy": "방향 y", "dz": "방향 z",
      "flip": "반대쪽으로 눕힘(열린 곡선)", "unroll": "펴기(곡면 위 곡선 → 평면)"}


def _law(p, k0, k1):
    kind = p.get("law", "linear")
    if kind == "points" and p.get("pts"):
        return Law("points", pts=p["pts"])
    if kind == "const":
        return Law("const", p.get(k0, 0.0))
    return Law(kind if kind in ("linear", "s") else "linear", p.get(k0, 0.0), p.get(k1, p.get(k0, 0.0)))


def _wire_of(sub, whole, closed=False):
    """고른 모서리가 든 선(곡면 세트의 선 · 부품 면 테두리) — 이어진 모양 전체를 단면 · 길로."""
    if not isinstance(sub, cq.Edge) or whole is None:
        return sub
    for w in whole.Wires():
        if any(sub.isSame(e) for e in w.Edges()) and (w.IsClosed() or not closed):
            return w
    return sub


def run(GU, app_, o):
    op = o["op"]; p = {**DEFAULTS[op], **o.get("params", {})}; ins = o.get("inputs", [])
    if op == "untrim":
        if not ins:
            raise RuntimeError("트림 풀기: 면 · 모서리를 고르세요")
        subs = [GU.resolve(app_, r)[0] for r in ins]
        out = [untrim(s, bool(p["holes_only"])) for s in subs]
        sh = out[0] if len(out) == 1 else cq.Compound.makeCompound(out)
        fa = sum(s.Area() for s in subs if isinstance(s, cq.Face)); ta = sum(x.Area() for x in out if isinstance(x, cq.Face))
        el = sum(s.Length() for s in subs if isinstance(s, cq.Edge)); tl = sum(x.Length() for x in out if isinstance(x, cq.Edge))
        msg = " · ".join(([f"면 {sum(isinstance(x, cq.Face) for x in out)}장 넓이 {fa:.1f} → {ta:.1f} mm²"] if ta else []) +
                         ([f"모서리 길이 {el:.2f} → {tl:.2f} mm"] if tl else []))
        return sh, msg
    if op == "law_offset":
        if len(ins) != 1 or ins[0]["kind"] != "face":
            raise RuntimeError("법칙 띄우기: 면 하나를 고르세요")
        f = law_offset(GU.resolve(app_, ins[0])[0], _law(p, "d0", "d1"), "v" if p["v_dir"] else "u")
        return f, f"띄우기 {p['d0']:g} → {p['d1']:g} mm ({p['law']}, {'v' if p['v_dir'] else 'u'} 방향)"
    if op == "law_sweep":
        if len(ins) != 2 or any(r["kind"] != "edge" for r in ins):
            raise RuntimeError("법칙 쓸기: 단면 선 → 길 선, 모서리 두 개를 고르세요")
        (a, wa), (b, wb) = GU.resolve(app_, ins[0]), GU.resolve(app_, ins[1])
        prof = _wire_of(a, wa, closed=True); path = b if wb.Faces() else _wire_of(b, wb)
        tw = {**p, "law": "linear" if p["law"] == "points" else p["law"]}
        s = law_sweep(prof, path, _law(p, "s0", "s1"), _law(tw, "tw0", "tw1"), solid=bool(p["solid"]))
        k = "입체" if isinstance(s, cq.Solid) else "곡면"
        return s, f"{k} — 배율 {p['s0']:g} → {p['s1']:g} · 비틀기 {p['tw0']:g}° → {p['tw1']:g}°" + (f" · 부피 {s.Volume():.0f} mm³" if k == "입체" else "")
    if op == "law_draft":
        if len(ins) != 1 or ins[0]["kind"] != "edge":
            raise RuntimeError("법칙 구배 곡면: 곡선(모서리) 하나를 고르세요")
        e, w = GU.resolve(app_, ins[0])
        c = e if w.Faces() else _wire_of(e, w)
        f = law_draft(c, (p["dx"], p["dy"], p["dz"]), float(p["height"]), _law(p, "ang0", "ang1"), -1 if p["flip"] else 1)
        return f, f"높이 {p['height']:g} mm · 구배 {p['ang0']:g}° → {p['ang1']:g}° ({p['law']})"
    if op == "develop":
        if len(ins) != 2 or ins[0]["kind"] != "edge" or ins[1]["kind"] != "face":
            raise RuntimeError("전개: 곡선(모서리) → 원통 · 원뿔 면 차례로 고르세요")
        e, w = GU.resolve(app_, ins[0]); f = GU.resolve(app_, ins[1])[0]
        c = e if w.Faces() else _wire_of(e, w)
        L0 = sum(x.Length() for x in _edges(c))
        out = unroll(c, f) if p["unroll"] else develop(c, f)
        return out, f"{'펴기' if p['unroll'] else '감기'} — 길이 {L0:.2f} → {out.Length():.2f} mm"
    raise RuntimeError(op)


def ask(app, op):
    """값 창(시험은 app._more7_answer 로 대신 답한다)."""
    d = dict(DEFAULTS[op])
    if getattr(app, "_more7_answer", None) is not None:
        d.update(app._more7_answer); return d
    from PySide6.QtWidgets import QDialog, QFormLayout, QDialogButtonBox, QDoubleSpinBox, QCheckBox, QComboBox
    dlg = QDialog(app); dlg.setWindowTitle(NAMES[op]); fl = QFormLayout(dlg); ws = {}
    for k, v in d.items():
        if k == "law":
            w = QComboBox(); w.addItems(["linear", "s", "const"]); w.setCurrentText(v)
        elif isinstance(v, bool):
            w = QCheckBox(); w.setChecked(v)
        else:
            w = QDoubleSpinBox(); w.setRange(-100000, 100000); w.setDecimals(3); w.setValue(float(v))
        fl.addRow(NM.get(k, k), w); ws[k] = w
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); fl.addRow(bb)
    if dlg.exec() != QDialog.Accepted:
        return None
    return {k: (w.isChecked() if isinstance(w, QCheckBox) else w.currentText() if isinstance(w, QComboBox) else w.value()) for k, w in ws.items()}


NEED = {"untrim": lambda s: bool(s) and all(r["kind"] in ("face", "edge") for r in s),
        "law_offset": lambda s: len(s) == 1 and s[0]["kind"] == "face",
        "law_sweep": lambda s: len(s) == 2 and all(r["kind"] == "edge" for r in s),
        "law_draft": lambda s: len(s) == 1 and s[0]["kind"] == "edge",
        "develop": lambda s: len(s) == 2 and s[0]["kind"] == "edge" and s[1]["kind"] == "face"}


def press(app, op):
    import hutia_gsd_ui as GU
    sel = GU.selection(app)
    if not NEED[op](sel):
        msg = f"{NAMES[op]}: " + TIPS[op]
        app.statusBar().showMessage(msg)
        if getattr(app, "gsd_panel", None):
            app.gsd_panel.report.setText(msg)
        return None
    v = ask(app, op)
    if v is None:
        return None
    GU.show_panel(app)
    return GU.add_op(app, op, sel, v)


def install(app=None):
    import hutia_gsd_ui as GU
    if not getattr(GU, "_more7_installed", False):
        for k, v in NAMES.items():
            GU.OPS.setdefault(k, v); GU.TIPS.setdefault(k, TIPS[k])
        orig_run = GU.run_op

        def run_op(app_, o):
            return run(GU, app_, o) if o["op"] in NAMES else orig_run(app_, o)
        GU.run_op = run_op
        GU.G_EDIT = tuple(GU.G_EDIT) + tuple(k for k in ("untrim",) if k not in GU.G_EDIT)
        GU.G_MAKE = tuple(GU.G_MAKE) + tuple(k for k in ("law_offset", "law_sweep", "law_draft", "develop") if k not in GU.G_MAKE)
        GU._more7_installed = True
    if app is None or getattr(app, "_more7_ui", False):
        return
    app._more7_ui = True
    app.gsd_more7 = lambda op: press(app, op)
    p = getattr(app, "gsd_panel", None)
    if p is not None:
        from PySide6.QtWidgets import QPushButton
        for op, grp in (("untrim", "edit"), ("law_offset", "make"), ("law_sweep", "make"), ("law_draft", "make"), ("develop", "make")):
            if grp not in p.groups or op in p.btn:
                continue
            g = p.groups[grp][1].layout(); n = g.count()
            b = QPushButton(NAMES[op]); b.setToolTip(TIPS[op]); b.clicked.connect(lambda _=False, k=op: press(app, k))
            g.addWidget(b, n // 3, n % 3); p.btn[op] = b
    m = getattr(app, "gsd_edit_menu", None)
    if m is not None:
        for op in NAMES:
            a = m.addAction(NAMES[op] + "…"); a.triggered.connect(lambda _=False, k=op: press(app, k))
            getattr(app, "gsd_tb_actions", {})[NAMES[op] + "…"] = a
