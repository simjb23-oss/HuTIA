# 휴티아 곡면 설계(GSD, 카티아 Generative Shape Design 꼴) — 열린 곡면을 만들고 잇고 자르고 붙인다 (박철중 2026-12-10)
# 입체가 아니라 「면」을 다룬다. 마지막에 join(..., solid=True) 로 닫으면 입체가 된다. 네트워크 · 파일 쓰기 없음(zebra_png 만 그림 파일).
#   curve(pts, closed)                      점을 지나는 B-스플라인 선
#   extrude_surf(edge, dir, length)         선을 곧게 밀어 면(돌출 곡면)
#   revolve_surf(edge, angle, axis)         선을 축 둘레로 돌려 면(회전 곡면)
#   sweep_surf(profile, path, binormal)    단면 선을 길 선을 따라 쓸어 면(카티아 Sweep) — binormal 을 주면 단면이 그 방향(예: Z)을 늘 품는다
#   fill(boundary, points, cont)            닫힌 경계 안을 채운 면 — 경계마다 이웃 면을 주면 그 면과 G1(카티아 Fill)
#   blend(face_a, edge_a, face_b, edge_b)   두 면의 모서리를 잇는 면 — 양 끝에서 이웃 면과 접선이 이어짐(카티아 Blend)
#   extend(face, side, length)              면을 가장자리 방향으로 곡률 그대로 늘이기(카티아 Extrapolate)
#   split(shape, tool)                      도구 면 · 선으로 나눠 조각 목록(카티아 Split)
#   trim(a, b, keep_a, keep_b)              두 면을 서로 자르고 남길 쪽(점으로 고름)만 붙이기(카티아 Trim)
#   join(faces, tol, solid)                 면들을 꿰매 한 껍질 · 닫혔으면 입체(카티아 Join) — 열린 모서리 · 틈을 같이 알려 줌
#   g1_report(face_a, face_b, edge)         이음 틈(mm) · 꺾임(°) — 블렌드 · 채우기 확인용
#   zebra_png(shape, path, view)            반사 줄무늬(제브라) 그림 — 줄이 끊기면 G0, 꺾이면 G1 이 아니다
import math

import numpy as np
import cadquery as cq
from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism, BRepPrimAPI_MakeRevol
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_Sewing, BRepBuilderAPI_MakeSolid
from OCP.BRepAlgoAPI import BRepAlgoAPI_Splitter
from OCP.BRepAdaptor import BRepAdaptor_Surface, BRepAdaptor_Curve
from OCP.BRepLProp import BRepLProp_SLProps
from OCP.BRep import BRep_Tool
from OCP.BRepTools import BRepTools
from OCP.GeomAPI import GeomAPI_PointsToBSplineSurface, GeomAPI_ProjectPointOnSurf
from OCP.GeomConvert import GeomConvert
from OCP.GeomLib import GeomLib
from OCP.GeomAbs import GeomAbs_C2
from OCP.ShapeAnalysis import ShapeAnalysis_FreeBounds
from OCP.ShapeFix import ShapeFix_Solid, ShapeFix_Shell
from OCP.TColgp import TColgp_Array2OfPnt
from OCP.TopAbs import TopAbs_SHELL, TopAbs_REVERSED, TopAbs_IN, TopAbs_ON
from OCP.TopExp import TopExp_Explorer
from OCP.TopTools import TopTools_ListOfShape
from OCP.TopoDS import TopoDS
from OCP.BRepClass import BRepClass_FaceClassifier
from OCP.gp import gp_Pnt, gp_Vec, gp_Dir, gp_Ax1, gp_Pnt2d

import hutia_surface as SF


def _w(s):
    return s.wrapped if hasattr(s, "wrapped") else s


def _v(p):
    return np.array([p.X(), p.Y(), p.Z()])


# ───────── 선 · 기본 곡면 ─────────
def curve(pts, closed=False):
    """점을 지나는 B-스플라인 선(Edge). 2D 점이면 z=0."""
    P = [tuple(p) + (0.0,) * (3 - len(p)) for p in pts]
    return SF.spline(P, closed)


def extrude_surf(edge, direction=(0, 0, 1), length=10.0):
    """선(Edge · Wire)을 direction 으로 length 만큼 곧게 민 면."""
    d = np.asarray(direction, float); d = d / np.linalg.norm(d) * float(length)
    sh = BRepPrimAPI_MakePrism(_w(edge), gp_Vec(*d)).Shape()
    fs = cq.Shape.cast(sh).Faces()
    return fs[0] if len(fs) == 1 else cq.Shell.makeShell(fs)


def revolve_surf(edge, angle=360.0, axis=((0, 0, 0), (0, 0, 1))):
    """선을 축 둘레로 angle 도 돌린 면(축 = (점, 방향))."""
    ax = gp_Ax1(gp_Pnt(*axis[0]), gp_Dir(*axis[1]))
    sh = BRepPrimAPI_MakeRevol(_w(edge), ax, math.radians(angle)).Shape()
    fs = cq.Shape.cast(sh).Faces()
    return fs[0] if len(fs) == 1 else cq.Shell.makeShell(fs)


def sweep_surf(profile, path, binormal=(0, 0, 1)):
    """단면 선(Edge · Wire)을 길(Wire · Edge)을 따라 쓸어 만든 면. binormal 을 주면 단면 평면이 늘 그 방향을 품는다(바닥 둘레 치마 등).
    단면은 길의 시작점에 놓여 있어야 한다."""
    from OCP.BRepOffsetAPI import BRepOffsetAPI_MakePipeShell
    pw = path if isinstance(path, cq.Wire) else cq.Wire.assembleEdges([path])
    pr = profile if isinstance(profile, cq.Wire) else cq.Wire.assembleEdges([profile])
    ps = BRepOffsetAPI_MakePipeShell(pw.wrapped)
    if binormal is not None:
        ps.SetMode(gp_Dir(*binormal))
    ps.Add(pr.wrapped, False, False); ps.Build()
    if not ps.IsDone():
        raise RuntimeError("쓸어 만들지 못했습니다 — 길이 매끈한지(꺾인 곳 둥글림) · 단면이 길 시작점에 있는지 보세요")
    fs = cq.Shape.cast(ps.Shape()).Faces()
    return fs[0] if len(fs) == 1 else cq.Shell.makeShell(fs)


def profile_at(path, pts_dz, toward=None, inward=True):
    """길 시작점에 세울 단면 선: pts_dz = [(d, z)…] — d 는 길에서 안쪽 수평 거리, z 는 높이(절대값).
    안쪽 = toward 점(x, y) 쪽(주면 길 방향과 상관없이 맞음), 없으면 길 진행 방향의 왼쪽(inward=False 면 오른쪽)."""
    pw = path if isinstance(path, cq.Wire) else cq.Wire.assembleEdges([path])
    p0 = np.array(pw.startPoint().toTuple()); t = np.array(pw.tangentAt(0).toTuple()); t[2] = 0; t /= np.linalg.norm(t)
    left = np.array([-t[1], t[0], 0.0])
    if toward is not None:
        left = left if left[:2] @ (np.asarray(toward[:2], float) - p0[:2]) > 0 else -left
    elif not inward:
        left = -left
    return curve([tuple(p0[:2] + d * left[:2]) + (z,) for d, z in pts_dz])


# ───────── 채우기 ─────────
def fill(boundary, points=(), cont="G1"):
    """닫힌 경계 안을 채운다. boundary = [edge | (edge, 이웃 면)], 이웃 면이 있으면 그 면과 cont(G0 · G1).
    돌려줌: (면, {"G0": 경계 최대 틈 mm, "G1": 최대 꺾임 rad})"""
    b = [(x, None) if not isinstance(x, tuple) else x for x in boundary]
    if not points and (cont == "G0" or all(nb is None for _, nb in b)):
        pf = _plane_fill([e for e, _ in b])   # 경계가 한 평면에 있으면 평면 면(채우기 B-스플라인은 나누기 뒤 깨질 때가 있다 — Base 바닥 2026-12-10)
        if pf is not None:
            return pf, {"G0": 0.0, "G1": 0.0}
    return SF.fill_surface(b, points, cont)


def _plane_fill(edges, tol=1e-4):
    """모서리들이 한 평면 위 닫힌 고리면 그 평면 면, 아니면 None."""
    try:
        pts = np.array([e.positionAt(t).toTuple() for e in edges for t in (0.0, 0.25, 0.5, 0.75, 1.0)])
        c = pts.mean(axis=0); _, sv, vt = np.linalg.svd(pts - c)
        if sv[-1] / max(1.0, np.sqrt(len(pts))) > tol or abs(float(np.abs((pts - c) @ vt[-1]).max())) > tol:
            return None
        f = cq.Face.makeFromWires(cq.Wire.assembleEdges(list(edges)))
        return f if f.isValid() and f.Area() > 0 else None
    except Exception:
        return None


# ───────── 두 면 잇기(블렌드) ─────────
def _face_dir(face, edge, p, t_edge):
    """모서리 위 점 p 에서 면 안쪽에서 바깥(모서리 너머)으로 가는, 면에 붙은 단위 방향."""
    f = _w(face); S = BRepAdaptor_Surface(f)
    pr = GeomAPI_ProjectPointOnSurf(gp_Pnt(*p), BRep_Tool.Surface_s(f))
    u, v = pr.LowerDistanceParameters()
    pl = BRepLProp_SLProps(S, u, v, 1, 1e-6)
    n = _v(pl.Normal()) if pl.IsNormalDefined() else np.array([0, 0, 1.0])
    d = np.cross(n, t_edge); d = d / (np.linalg.norm(d) + 1e-15)
    # 면 안쪽 점이 -d 쪽에 있어야 한다(조금 들어가 본다)
    q = p - 0.05 * d
    pr2 = GeomAPI_ProjectPointOnSurf(gp_Pnt(*q), BRep_Tool.Surface_s(f)); u2, v2 = pr2.LowerDistanceParameters()
    st = BRepClass_FaceClassifier(f, gp_Pnt2d(u2, v2), 1e-6).State()
    return d if st in (TopAbs_IN, TopAbs_ON) else -d


def _edge_samples(edge, n):
    c = BRepAdaptor_Curve(_w(edge)); a, b = c.FirstParameter(), c.LastParameter()
    P, T = [], []
    for t in np.linspace(a, b, n):
        p = gp_Pnt(); v = gp_Vec(); c.D1(t, p, v)
        P.append(_v(p)); tv = np.array([v.X(), v.Y(), v.Z()]); T.append(tv / (np.linalg.norm(tv) + 1e-15))
    return np.array(P), np.array(T)


G1_OK = 0.5      # 잇기 · 채우기 이음 꺾임 기준(°) — 넘으면 「접선 아님」
G1_BAD = 5.0     # 넘으면 빨강


def _dense(edge, k=400):
    """모서리를 매개변수 고르게 k 점으로 — (점, 접선, 0~1 매개)."""
    P, T = _edge_samples(edge, k)
    return P, T, np.linspace(0.0, 1.0, k)


def _t_of(dense, p):
    """점 p 에 가장 가까운 모서리 위 자리(0~1)."""
    P, _, S = dense
    i = int(np.argmin(np.linalg.norm(P - np.asarray(p, float), axis=1)))
    return float(S[i])


def _at(dense, t):
    P, T, S = dense
    x = np.interp(t, S, np.arange(len(S))); i = int(min(len(S) - 2, max(0, math.floor(x)))); f = x - i
    tv = (1 - f) * T[i] + f * T[i + 1]
    return (1 - f) * P[i] + f * P[i + 1], tv / (np.linalg.norm(tv) + 1e-15)


def _cut_by_plane(dense, o, nrm):
    """모서리와 평면(점 o, 법선 nrm)이 만나는 점들(0~1 매개)."""
    P, _, S = dense
    d = (P - o) @ nrm; out = []
    for i in range(len(d) - 1):
        if d[i] == 0 or d[i] * d[i + 1] < 0:
            f = d[i] / (d[i] - d[i + 1]) if d[i] != d[i + 1] else 0.0
            out.append(S[i] + f * (S[i + 1] - S[i]))
    return out


def blend_sections(edge_a, edge_b, n=25, matches=(), spine=None):
    """잇기 단면의 짝 — A 위 점 PA[i] 과 B 위 점 PB[i](+ 모서리 접선 TA · TB).
    · 기본: 두 모서리를 같은 비율로 짝짓는다(길이가 많이 다르면 단면이 비스듬히 누워 꼬일 수 있음).
    · matches=[(a 위 점, b 위 점), …]: 맞춤점 — 그 점끼리 짝이 되게 구간마다 비율을 나눈다(카티아 Coupling).
    · spine=등뼈 모서리: 등뼈에 수직인 평면으로 두 모서리를 잘라 그 점끼리 짝(카티아 Spine).
    돌려줌: PA, TA, PB, TB (B 방향은 A 와 같게 맞춤)"""
    da, db = _dense(edge_a), _dense(edge_b)
    rev = (np.linalg.norm(da[0][0] - db[0][-1]) + np.linalg.norm(da[0][-1] - db[0][0])
           < np.linalg.norm(da[0][0] - db[0][0]) + np.linalg.norm(da[0][-1] - db[0][-1]))
    tb = (lambda t: 1.0 - t) if rev else (lambda t: t)
    sgn = -1.0 if rev else 1.0
    if spine is not None:
        ds = _dense(spine)
        sd = ds[0][-1] - ds[0][0]
        # 경계가 갈고리처럼 되돌아가 한 평면에 여러 번 잘리면, 등뼈 방향으로 한 길만(매개가 한 방향으로 가는 쪽) 따라간다
        dir_a = 1.0 if np.dot(da[0][-1] - da[0][0], sd) >= 0 else -1.0
        dir_b = 1.0 if np.dot(db[0][-1] - db[0][0], sd) >= 0 else -1.0
        ta_l, tb_l = [], []
        pa_, pb_ = None, None
        for s_ in np.linspace(0.0, 1.0, max(n * 12, 480)):
            o, tv = _at(ds, s_)
            ca, cb = _cut_by_plane(da, o, tv), _cut_by_plane(db, o, tv)
            # 경계가 등뼈 방향으로 나아가는 곳만(되돌아가는 갈고리 · 평면에 스치는 끝은 단면이 서지 않아 뺀다)
            ok_a = lambda t: dir_a * float(np.dot(_at(da, t)[1], tv)) >= 0.25
            ok_b = lambda t: dir_b * float(np.dot(_at(db, t)[1], tv)) >= 0.25
            ca = [t for t in ca if (pa_ is None or dir_a * (t - pa_) > 1e-9) and ok_a(t)]
            cb = [t for t in cb if (pb_ is None or dir_b * (t - pb_) > 1e-9) and ok_b(t)]
            if ca and cb:
                pa_ = min(ca, key=lambda t: dir_a * t); pb_ = min(cb, key=lambda t: dir_b * t)
                ta_l.append(pa_); tb_l.append(pb_)
        if len(ta_l) < 3:
            raise RuntimeError("등뼈 선에 수직인 평면이 두 경계를 함께 자르는 곳이 너무 적습니다 — 등뼈를 두 경계를 따라가는 선으로 고르세요")
        TAs, TBs = _adaptive(da, db, np.array(ta_l), np.array(tb_l), n)
    else:
        knots = [(0.0, 0.0)] + sorted((_t_of(da, pa), 1.0 - _t_of(db, pb) if rev else _t_of(db, pb)) for pa, pb in matches) + [(1.0, 1.0)]
        ka, kb = np.array([q[0] for q in knots]), np.array([q[1] for q in knots])
        if np.any(np.diff(ka) <= 1e-6) or np.any(np.diff(kb) <= 1e-6):
            raise RuntimeError("맞춤점 순서가 엇갈렸습니다 — 짝은 두 경계에서 같은 순서로(앞→뒤) 찍으세요")
        TAs = np.linspace(0.0, 1.0, n); TBs = np.interp(TAs, ka, kb)
    PA, TA, PB, TB = [], [], [], []
    for x, y in zip(TAs, TBs):
        p, t = _at(da, x); q, u = _at(db, 1.0 - y if (rev and spine is None) else y)
        PA.append(p); TA.append(t); PB.append(q); TB.append(sgn * u)
    return np.array(PA), np.array(TA), np.array(PB), np.array(TB)


def _adaptive(da, db, ta, tb, n, deg_per_section=1.5, n_max=161):
    """촘촘한 단면 후보(ta, tb)에서 n 개 이상을 고른다 — 길이와 굽이(접선이 꺾인 각)가 고르게 나뉘게.
    굽이가 급한 곳(반지름이 작은 곳)에 단면이 몰린다. 꺾인 각 합이 크면 단면 수도 늘린다(한 칸 1.5° 안, 최대 n_max)."""
    PA = np.array([_at(da, t)[0] for t in ta]); PB = np.array([_at(db, t)[0] for t in tb])
    TA = np.array([_at(da, t)[1] for t in ta]); TB = np.array([_at(db, t)[1] for t in tb])
    ln = np.linalg.norm(np.diff(PA, axis=0), axis=1) + np.linalg.norm(np.diff(PB, axis=0), axis=1)
    ang = np.degrees(np.arccos(np.clip((TA[1:] * TA[:-1]).sum(1), -1, 1))) + np.degrees(np.arccos(np.clip(np.abs((TB[1:] * TB[:-1]).sum(1)), -1, 1)))
    turn = float(ang.sum())
    n_use = int(min(n_max, max(n, math.ceil(turn / deg_per_section) + 1)))
    w = ln / (ln.sum() + 1e-12) + ang / (turn + 1e-12) if turn > 1e-6 else ln / (ln.sum() + 1e-12)
    c = np.r_[0, np.cumsum(w)]; c /= c[-1]
    k = np.interp(np.linspace(0, 1, n_use), c, np.arange(len(ta)))
    return np.interp(k, np.arange(len(ta)), ta), np.interp(k, np.arange(len(tb)), tb)


def twist_check(PA, PB, tol=1e-3):
    """단면선 PA[i]–PB[i] 들이 서로 엇갈리는 곳(꼬임). 이웃 단면선이 거의 만나거나, A 와 B 쪽 진행 방향이 거꾸로면 꼬임.
    돌려줌: 꼬인 단면 번호 목록(i 와 i+1 사이)"""
    bad = []
    for i in range(len(PA) - 1):
        dA, dB = PA[i + 1] - PA[i], PB[i + 1] - PB[i]
        if np.dot(dA, dB) < 0:
            bad.append(i); continue
        # 두 선분 사이 가장 가까운 거리(안쪽 매개에서) — 거의 0 이면 엇갈림
        p, r = PA[i], PB[i] - PA[i]; q, s_ = PA[i + 1], PB[i + 1] - PA[i + 1]
        A = np.array([[r @ r, -(r @ s_)], [r @ s_, -(s_ @ s_)]]); bb = np.array([(q - p) @ r, (q - p) @ s_])
        if abs(np.linalg.det(A)) > 1e-12:
            u, w = np.linalg.solve(A, bb)
            if 0.02 < u < 0.98 and 0.02 < w < 0.98 and np.linalg.norm(p + u * r - (q + w * s_)) < max(tol, 0.02 * np.linalg.norm(dA)):
                bad.append(i)
    return bad


def surface_grid(face, nu=90, nv=18):
    """면 위 격자 점 · 법선 · (u, v) 비율."""
    S = BRepAdaptor_Surface(_w(face)); u0, u1, v0, v1 = BRepTools.UVBounds_s(_w(face))
    P = np.zeros((nu, nv, 3)); N = np.zeros((nu, nv, 3))
    for i, u in enumerate(np.linspace(u0, u1, nu)):
        for j, v in enumerate(np.linspace(v0, v1, nv)):
            pl = BRepLProp_SLProps(S, u, v, 1, 1e-9); q = pl.Value(); P[i, j] = (q.X(), q.Y(), q.Z())
            if pl.IsNormalDefined():
                nn = pl.Normal(); N[i, j] = (nn.X(), nn.Y(), nn.Z())
    return P, N


def fold_check(face, nu=90, nv=18, jac_ratio=0.02):
    """면이 스스로 접힌 곳 — 단면선끼리 엇갈리지 않아도, 단면 사이에서 면이 뒤로 말려 접히면(소용돌이) 잡는다.
    격자 이웃 법선이 반대(휘는 방향이 갑자기 뒤집힘)거나 넓이 요소가 거의 0(한 점으로 말림)인 곳.
    돌려줌: 접힌 자리의 u 비율(0~1) 목록 — u 는 단면이 늘어선 방향."""
    P, N = surface_grid(face, nu, nv)
    du = (N[1:] * N[:-1]).sum(-1); dv = (N[:, 1:] * N[:, :-1]).sum(-1)
    Su = np.diff(P, axis=0)[:, :-1]; Sv = np.diff(P, axis=1)[:-1]
    J = np.linalg.norm(np.cross(Su, Sv), axis=-1); med = float(np.median(J)) + 1e-15
    bad = set(int(i) for i in np.argwhere(du < 0)[:, 0]) | set(int(i) for i in np.argwhere(dv < 0)[:, 0]) \
        | set(int(i) for i in np.argwhere(J < jac_ratio * med)[:, 0])
    return sorted((i + 0.5) / (nu - 1) for i in bad)


def blend(face_a, edge_a, face_b, edge_b, tension=1.0, n=41, m=9, matches=(), spine=None, folds=True):
    """두 면의 모서리 edge_a · edge_b 사이를 잇는 면. 끝마다 이웃 면에 접하게(G1) 3차 베지어 단면을 n 개 세워 B-스플라인 면으로.
    tension 이 크면 이웃 면 방향으로 더 길게 나간다. matches(맞춤점) · spine(등뼈 선)은 blend_sections 참고.
    돌려줌: (면, {"G0": 틈 mm, "G1": 꺾임 °, "twist": 꼬인 단면 수})"""
    PA, TA, PB, TB = blend_sections(edge_a, edge_b, n, matches, spine)
    tw = twist_check(PA, PB)
    rows = [[], [], [], []]   # 3차 베지어 조절점 4줄(모서리 방향으로 보간) — v 방향은 정확한 베지어라 끝 접선이 그대로 이웃 면 방향
    for i in range(len(PA)):
        p0, p3 = PA[i], PB[i]
        d0 = _face_dir(face_a, edge_a, p0, TA[i]); d3 = _face_dir(face_b, edge_b, p3, TB[i])
        L = np.linalg.norm(p3 - p0) / 3.0 * float(tension)
        for k, q in enumerate((p0, p0 + L * d0, p3 + L * d3, p3)):
            rows[k].append(q)
    c = np.r_[0, np.cumsum(np.linalg.norm(np.diff(PA, axis=0), axis=1))]
    prm = list(c / c[-1]) if c[-1] > 0 and np.all(np.diff(c) > 1e-9) else list(np.linspace(0.0, 1.0, len(PA)))
    cur = [SF._interp(r, prm, False) for r in rows]
    uk, um, ud = cur[0][1], cur[0][2], cur[0][3]
    grid = [[cur[k][0][i] for k in range(4)] for i in range(len(cur[0][0]))]
    srf = SF._bsurf(grid, uk, um, ud, [0.0, 1.0], [4, 4], 3, False)
    face = cq.Face(BRepBuilderAPI_MakeFace(srf, 1e-6).Face())
    ra = g1_report(face, face_a, PA); rb = g1_report(face, face_b, PB)
    rep = {"G0": max(ra["G0"], rb["G0"]), "G1": max(ra["G1"], rb["G1"]), "twist": len(tw), "twist_at": tw}
    if folds:
        fu = fold_check(face)
        pr = np.array(prm)
        rep["fold_at"] = sorted({int(np.argmin(np.abs(pr - u))) for u in fu})   # 가까운 단면 번호
        rep["fold"] = len(rep["fold_at"])
    return face, rep


def g1_text(rep):
    """이음 보고 글과 등급(ok · warn · bad). 꺾임이 G1_OK 를 넘으면 「접선 아님」."""
    g0, g1 = float(rep.get("G0", 0)), float(rep.get("G1", 0)); tw = int(rep.get("twist", 0)); fo = int(rep.get("fold", 0))
    lvl = "ok" if g1 <= G1_OK and g0 <= 0.01 and not tw and not fo else ("bad" if g1 > G1_BAD or g0 > 0.1 or tw or fo else "warn")
    t = f"이음 틈 {g0:.4f} mm · 꺾임 {g1:.2f}°"
    t += " — 접선 이어짐" if g1 <= G1_OK else f" — 접선 아님(기준 {G1_OK}°)"
    if tw:
        t += f" · 꼬임 {tw}곳"
    if fo:
        t += f" · 접힘 {fo}곳"
    return t, lvl


def split_edge(edge, at):
    """모서리를 점 at 에서 두 토막으로 — (앞 토막, 뒤 토막). 매개변수로 자르므로 원래 곡선 그대로."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
    from OCP.GeomAPI import GeomAPI_ProjectPointOnCurve
    c = BRepAdaptor_Curve(_w(edge)); a, b = c.FirstParameter(), c.LastParameter()
    crv = BRep_Tool.Curve_s(_w(edge), a, b)
    pr = GeomAPI_ProjectPointOnCurve(gp_Pnt(*[float(x) for x in at]), crv)
    if pr.NbPoints() == 0:
        raise RuntimeError("누른 점을 모서리 위로 옮기지 못했습니다")
    u = pr.LowerDistanceParameter()
    if not (a + 1e-6 * (b - a) < u < b - 1e-6 * (b - a)):
        raise RuntimeError("모서리 끝점입니다 — 모서리 가운데쪽을 누르세요")
    e1 = cq.Edge(BRepBuilderAPI_MakeEdge(crv, a, u).Edge()); e2 = cq.Edge(BRepBuilderAPI_MakeEdge(crv, u, b).Edge())
    return e1, e2


def _normal_at(face, p):
    f = _w(face); srf = BRep_Tool.Surface_s(f)
    pr = GeomAPI_ProjectPointOnSurf(gp_Pnt(*p), srf); u, v = pr.LowerDistanceParameters()
    pl = BRepLProp_SLProps(BRepAdaptor_Surface(f), u, v, 1, 1e-6)
    return _v(pl.Normal()), pr.LowerDistance()


def g1_report(face_a, face_b, pts):
    """이음 점들에서 두 면 사이 틈(mm)과 법선 꺾임(°, 앞뒤 방향은 무시)."""
    g0, g1 = 0.0, 0.0
    for p in pts:
        na, da = _normal_at(face_a, p); nb, db = _normal_at(face_b, p)
        g0 = max(g0, da, db)
        c = abs(float(np.dot(na, nb)) / (np.linalg.norm(na) * np.linalg.norm(nb) + 1e-15))
        g1 = max(g1, math.degrees(math.acos(min(1.0, c))))
    return {"G0": round(g0, 5), "G1": round(g1, 4)}


# ───────── 늘이기 ─────────
def extend(face, side="umax", length=5.0, cont=2, n=21):
    """면을 가장자리(umin · umax · vmin · vmax, 여러 개면 「umin,umax」)로 length mm 늘인다. cont=1 접선 방향으로 곧게, 2 곡률 그대로(2차 테일러).
    잘린 면이면 밑 곡면의 매개변수 범위에서 늘인 새 면(잘린 경계는 버림). 원래 점 격자 + 늘인 점을 다시 B-스플라인으로 보간한다."""
    f = _w(face); srf = BRep_Tool.Surface_s(f)
    u0, u1, v0, v1 = BRepTools.UVBounds_s(f)
    sides = [x.strip() for x in str(side).split(",") if x.strip()]
    for sd in sides:
        if sd not in ("umin", "umax", "vmin", "vmax"):
            raise ValueError("side 는 umin · umax · vmin · vmax 중 하나(쉼표로 여러 개)")
    U = np.linspace(u0, u1, n); V = np.linspace(v0, v1, n); K = max(3, int(math.ceil(float(length) / 2.0)) + 2)

    def ext_pt(u, v, du_dir, along_u):
        p = gp_Pnt(); d1u = gp_Vec(); d1v = gp_Vec(); d2u = gp_Vec(); d2v = gp_Vec(); d2uv = gp_Vec()
        srf.D2(u, v, p, d1u, d1v, d2u, d2v, d2uv)
        P = _v(p); D1 = np.array([d1u.X(), d1u.Y(), d1u.Z()]) if along_u else np.array([d1v.X(), d1v.Y(), d1v.Z()])
        D2 = np.array([d2u.X(), d2u.Y(), d2u.Z()]) if along_u else np.array([d2v.X(), d2v.Y(), d2v.Z()])
        sp = np.linalg.norm(D1) + 1e-15; out = []
        for k in range(1, K + 1):
            t = du_dir * float(length) / sp * k / K
            out.append(P + t * D1 + (0.5 * t * t * D2 if cont >= 2 else 0))
        return out

    G = np.array([[_v(srf.Value(u, v)) for v in V] for u in U])      # G[i][j] = (u_i, v_j)
    if "umin" in sides: G = np.concatenate([np.array([ext_pt(u0, v, -1, True) for v in V]).transpose(1, 0, 2)[::-1], G], 0)
    if "umax" in sides: G = np.concatenate([G, np.array([ext_pt(u1, v, 1, True) for v in V]).transpose(1, 0, 2)], 0)
    if "vmin" in sides or "vmax" in sides:   # v 쪽은 늘인 u 줄까지 포함해 다시 — 모서리는 u 로 늘인 점에서 v 로 한 번 더
        Ue = list(range(G.shape[0]))
        rows = []
        for i in Ue:
            row = list(G[i])
            # 이 줄의 u 값: 원래 범위 밖이면 가장자리 값으로(모서리 근사)
            ui = U[min(max(i - (K if "umin" in sides else 0), 0), n - 1)]
            if "vmin" in sides: row = [q for q in ext_pt(ui, v0, -1, False)][::-1] + row
            if "vmax" in sides: row = row + ext_pt(ui, v1, 1, False)
            rows.append(row)
        G = np.array(rows)
    grid = TColgp_Array2OfPnt(1, G.shape[0], 1, G.shape[1])
    for i in range(G.shape[0]):
        for j in range(G.shape[1]):
            grid.SetValue(i + 1, j + 1, gp_Pnt(*map(float, G[i, j])))
    bs = GeomAPI_PointsToBSplineSurface(grid, 3, 8, GeomAbs_C2, 1e-4).Surface()
    return cq.Face(BRepBuilderAPI_MakeFace(bs, 1e-6).Face())


# ───────── 나누기 · 자르기 · 붙이기 ─────────
def split(shape, tool):
    """shape(면 · 껍질)을 tool(면 · 선 · 평면)로 나눈 조각 면 목록."""
    sp = BRepAlgoAPI_Splitter()
    a = TopTools_ListOfShape(); a.Append(_w(shape)); t = TopTools_ListOfShape()
    for x in (tool if isinstance(tool, (list, tuple)) else [tool]):
        t.Append(_w(x))
    sp.SetArguments(a); sp.SetTools(t); sp.SetFuzzyValue(1e-5); sp.Build()
    if not sp.IsDone():
        raise RuntimeError("나누지 못했습니다 — 도구가 면을 지나가는지 보세요")
    return cq.Shape.cast(sp.Shape()).Faces()


def _nearest(faces, p):
    v = cq.Vertex.makeVertex(*p)
    return min(faces, key=lambda f: f.distance(v))


def pick(faces, keep):
    """조각 가운데 keep 점(하나 또는 여러 개)에 가장 가까운 것들."""
    keep = [keep] if np.ndim(keep) == 1 else keep
    out = []
    for p in keep:
        f = _nearest(faces, p)
        if not any(f.isSame(g) for g in out):
            out.append(f)
    return out


def trim(a, b, keep_a, keep_b, tol=1e-4):
    """두 면 a · b 를 서로의 교선으로 자르고, keep_a · keep_b 점 쪽 조각만 남겨 꿰맨 껍질."""
    fa = pick(split(a, b), keep_a); fb = pick(split(b, a), keep_b)
    return join(fa + fb, tol)[0]


def join(faces, tol=1e-3, solid=False):
    """면들을 꿰맨다. 돌려줌: (껍질 또는 입체, {"faces": 면 수, "free_edges": 열린 모서리 수, "closed": 닫혔나})."""
    sw = BRepBuilderAPI_Sewing(float(tol))
    for f in faces:
        for x in (f.Faces() if hasattr(f, "Faces") else [f]):
            sw.Add(_w(x))
    sw.Perform(); sh = sw.SewedShape()
    ex = TopExp_Explorer(sh, TopAbs_SHELL)
    if not ex.More():
        fs = cq.Shape.cast(sh).Faces()
        if len(fs) == 1:
            return fs[0], {"faces": 1, "free_edges": len(fs[0].Edges()), "closed": False}
        raise RuntimeError("면을 하나로 꿰매지 못했습니다 — 틈이 tol 보다 큰지 보세요")
    shell = TopoDS.Shell_s(ex.Current())
    fx = ShapeFix_Shell(shell); fx.Perform(); shell = fx.Shell()
    fb = ShapeAnalysis_FreeBounds(shell, float(tol), False, False)
    nfree = cq.Shape.cast(fb.GetClosedWires()).Edges().__len__() + cq.Shape.cast(fb.GetOpenWires()).Edges().__len__()
    info = {"faces": len(cq.Shape.cast(shell).Faces()), "free_edges": nfree, "closed": nfree == 0}
    if solid:
        if nfree:
            raise RuntimeError(f"열린 모서리 {nfree}개 — 닫힌 껍질이어야 입체가 됩니다")
        so = BRepBuilderAPI_MakeSolid(shell).Solid(); sf = ShapeFix_Solid(so); sf.Perform()
        s = cq.Solid(sf.Solid())
        if s.Volume() < 0:
            s = cq.Solid(s.wrapped.Reversed())
        return s, info
    return cq.Shell(shell), info


# ───────── 줄무늬(제브라) 그림 ─────────
def _tess(shape, tol=0.02, ang=0.06):
    """면마다 (점, 정확한 법선, 삼각형)."""
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.TopLoc import TopLoc_Location
    sh = _w(shape); BRepMesh_IncrementalMesh(sh, tol, False, ang, True)
    V, N, T = [], [], []
    for f in cq.Shape.cast(sh).Faces():
        loc = TopLoc_Location(); tri = BRep_Tool.Triangulation_s(f.wrapped, loc)
        if tri is None:
            continue
        tr = loc.Transformation(); S = BRepAdaptor_Surface(f.wrapped); rev = f.wrapped.Orientation() == TopAbs_REVERSED
        base = len(V)
        for i in range(1, tri.NbNodes() + 1):
            p = tri.Node(i).Transformed(tr); V.append(_v(p))
            uv = tri.UVNode(i); pl = BRepLProp_SLProps(S, uv.X(), uv.Y(), 1, 1e-6)
            n = _v(pl.Normal()) if pl.IsNormalDefined() else np.zeros(3)
            N.append(-n if rev else n)
        for i in range(1, tri.NbTriangles() + 1):
            a, b, c = tri.Triangle(i).Get()
            T.append((base + a - 1, base + c - 1, base + b - 1) if rev else (base + a - 1, base + b - 1, base + c - 1))
    return np.array(V), np.array(N), np.array(T)


def zebra_png(shape, path, view=(1, -1, -0.6), stripes=14, size=(7, 6), title=""):
    """반사 줄무늬 그림(PNG). view = 보는 방향(눈 → 물체). 줄이 끊기면 틈(G0), 꺾이면 접선 끊김(G1)."""
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    from matplotlib.collections import PolyCollection
    V, N, T = _tess(shape)
    ph = SF.zebra_phase(N, view, stripes)
    v = np.asarray(view, float); v /= np.linalg.norm(v)
    up = np.array([0, 0, 1.0]) if abs(v[2]) < 0.95 else np.array([0, 1.0, 0])
    ex = np.cross(up, v); ex /= np.linalg.norm(ex); ey = np.cross(v, ex)
    P2 = np.c_[V @ ex, V @ ey]; depth = (V @ v)[T].mean(1)
    order = np.argsort(-depth)
    tp = ph[T].mean(1); col = (np.floor(tp) % 2)[order]
    shade = np.clip(np.abs((N[T].mean(1)) @ v), 0.25, 1)[order]
    rgb = np.where(col[:, None] > 0, 0.12, 0.95) * shade[:, None] + 0.04
    fig, ax = plt.subplots(figsize=size)
    ax.add_collection(PolyCollection(P2[T[order]], facecolors=np.repeat(rgb, 3, 1), edgecolors="none"))
    ax.set_xlim(P2[:, 0].min(), P2[:, 0].max()); ax.set_ylim(P2[:, 1].min(), P2[:, 1].max())
    ax.set_aspect("equal"); ax.axis("off"); ax.set_title(title or "zebra")
    plt.tight_layout(); plt.savefig(path, dpi=90); plt.close(fig)
    return path


# ───────── 면 이음 필렛(카티아 Shape Fillet) · 곡면 띄우기(Offset) ─────────
def _offset_face(face, d):
    from OCP.BRepOffsetAPI import BRepOffsetAPI_MakeOffsetShape
    mk = BRepOffsetAPI_MakeOffsetShape(); mk.PerformBySimple(_w(face), float(d))
    if not mk.IsDone():
        return None
    sh = cq.Shape.cast(mk.Shape()); fs = sh.Faces()
    return fs[0] if fs else None


def _proj(face, p):
    pr = GeomAPI_ProjectPointOnSurf(gp_Pnt(*[float(x) for x in p]), BRep_Tool.Surface_s(_w(face)))
    if pr.NbPoints() == 0:
        return None
    q = pr.NearestPoint(); return np.array([q.X(), q.Y(), q.Z()])


def _section_pts(a, b, k=200):
    """두 면이 만나는 선 → 이어진 점 목록(가장 긴 사슬)."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Section
    sec = cq.Shape.cast(BRepAlgoAPI_Section(_w(a), _w(b)).Shape())
    es = sec.Edges()
    if not es:
        return None
    w = max(cq.Wire.combine(es) if len(es) > 1 else [cq.Wire.assembleEdges(es)], key=lambda x: x.Length())
    return np.array([w.positionAt(i / k).toTuple() for i in range(k + 1)]), w.Length()


def _ball_center(f1, f2, c, T, r, it=30):
    """공 중심 다듬기(가변 R): 두 면까지 거리가 r 이고 등뼈 단면(c 를 지나 T 에 수직) 위에 있는 점 — 뉴턴법."""
    c0 = np.array(c, float); c = c0.copy()
    for _ in range(it):
        q1, q2 = _proj(f1, c), _proj(f2, c)
        if q1 is None or q2 is None:
            return None
        d1, d2 = np.linalg.norm(c - q1), np.linalg.norm(c - q2)
        if d1 < 1e-9 or d2 < 1e-9:
            return None
        J = np.array([(c - q1) / d1, (c - q2) / d2, T]); F = np.array([d1 - r, d2 - r, (c - c0) @ T])
        try:
            dc = np.linalg.solve(J, -F)
        except np.linalg.LinAlgError:
            return None
        c = c + dc
        if np.linalg.norm(dc) < 1e-8:
            break
    return c


def shape_fillet(f1, f2, R, n=41, m=9, trim=True, R_end=None):
    """곡면 두 장 사이를 반지름 R 로 둥글게 잇는 면(구르는 공). 두 면을 서로 쪽으로 R 띄워 만나는 선 = 공 중심 길,
    중심에서 두 면에 내린 발 = 닿는 선, 그 사이 원호들로 면을 만든다. trim 이면 두 면을 닿는 선에서 잘라 남긴다.
    R_end 를 주면 가변 R — 공 중심 길을 따라 R → R_end 로 곧게 바뀐다(카티아 Variable Radius).
    공은 두 면의 앞쪽(법선 쪽)을 먼저 고른다 — 띄운 면이 거의 같은 길이로 여러 쪽에서 만나면 (+,+) 쪽.
    돌려줌: (모양, 보고) — 모양은 필렛 면(+ 잘린 두 면)"""
    var = R_end is not None and abs(float(R_end) - float(R)) > 1e-9
    R0, R1 = float(R), float(R_end if R_end is not None else R)
    Rs = (R0 + R1) / 2 if var else R0      # 가변이면 가운데 R 로 등뼈(공 중심 길의 첫 짐작)를 잡는다
    cands = []
    for s1 in (1, -1):
        for s2 in (1, -1):
            o1, o2 = _offset_face(f1, s1 * Rs), _offset_face(f2, s2 * Rs)
            if o1 is None or o2 is None:
                continue
            r = _section_pts(o1, o2, 800)
            if r is not None:
                cands.append((r[0], r[1], s1, s2))
    if not cands:
        raise RuntimeError(f"R {R:g} 공이 두 면 사이에 닿지 않습니다 — 두 면이 만나거나 가까운지, R 이 너무 크지 않은지 보세요")
    Lmax = max(c[1] for c in cands)
    best = next(c for c in cands if c[1] >= 0.95 * Lmax)
    closed = np.linalg.norm(best[0][0] - best[0][-1]) < 1e-6
    n = max(n, min(121, int(best[1] / 3) + 1)) if closed else n   # 닫힌 길(원통 둘레 등)은 단면을 촘촘히 — 이음매에서 R 이 처지지 않게
    C0 = best[0]; s0 = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(C0, axis=0), axis=1))]
    st = np.linspace(0, s0[-1], n); C = np.c_[[np.interp(st, s0, C0[:, k]) for k in range(3)]].T   # 길이 따라 고르게(번호 반올림은 칸이 들쭉날쭉해 면이 출렁임)
    def _valid(C):
        """공이 면 끝 밖에 걸린 줄 — 면에 내린 발이 가장자리에 걸리면 중심 → 발 방향이 법선과 어긋난다(닿는 선이 면 밖)."""
        ok = []
        for c in C:
            good = True
            for f in (f1, f2):
                q = _proj(f, c)
                if q is None:
                    good = False; break
                nq, _ = _normal_at(f, tuple(map(float, q))); d = c - q
                good &= abs(float(nq @ d)) / (np.linalg.norm(d) * np.linalg.norm(nq) + 1e-15) > math.cos(math.radians(0.5))
            ok.append(bool(good))
        run, best_run = 0, (0, 0)
        for i, g_ in enumerate(ok + [False]):
            if g_:
                run += 1
                if run > best_run[1] - best_run[0]:
                    best_run = (i - run + 1, i + 1)
            else:
                run = 0
        return best_run
    spine = C
    for _round in range(4):   # 면 밖 줄을 빼고, 가변 R 은 남은 길이에 R 시작 → 끝을 다시 맞춘다
        seg = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(spine, axis=0), axis=1))]; S = seg / (seg[-1] + 1e-15)
        radii = R0 + (R1 - R0) * S
        C = spine
        if var:
            Tn = np.gradient(spine, axis=0); Tn /= (np.linalg.norm(Tn, axis=1)[:, None] + 1e-15)
            C2 = []
            for c, T, r in zip(spine, Tn, radii):
                cc = _ball_center(f1, f2, c, T, r)
                if cc is None:
                    raise RuntimeError(f"가변 R: R {r:.2f} 공이 두 면에 함께 닿는 자리를 못 찾았습니다(구간 {S[len(C2)]:.0%})")
                C2.append(cc)
            C = np.array(C2)
        br = _valid(C)
        if br[1] - br[0] < 3:
            raise RuntimeError("필렛: 공이 두 면 안쪽에 함께 닿는 자리가 거의 없습니다 — R 을 줄이거나 면을 늘여 보세요")
        if br == (0, len(C)):
            break
        closed = False
        cut = spine[br[0]:br[1]]; s_ = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(cut, axis=0), axis=1))]
        st = np.linspace(0, s_[-1], n); spine = np.c_[[np.interp(st, s_, cut[:, k]) for k in range(3)]].T   # 남은 구간을 다시 고르게 n 줄
        if not var:
            C = spine
    else:
        C, radii = C[br[0]:br[1]], radii[br[0]:br[1]]
    grid, Q1, Q2 = [], [], []
    for c, Rr in zip(C, radii):
        q1, q2 = _proj(f1, c), _proj(f2, c)
        a, b = (q1 - c) / np.linalg.norm(q1 - c), (q2 - c) / np.linalg.norm(q2 - c)
        om = math.acos(max(-1.0, min(1.0, float(a @ b))))
        row = []
        for t in np.linspace(0, 1, m):
            if om < 1e-6:
                v = a
            else:
                v = (math.sin((1 - t) * om) * a + math.sin(t * om) * b) / math.sin(om)
            row.append(c + Rr * v / (np.linalg.norm(v) + 1e-15))
        grid.append(row); Q1.append(q1); Q2.append(q2)
    if closed:   # 한 바퀴 도는 필렛(원통 밑동 등) — 둘레 방향 주기 B-스플라인이라 이음매도 매끈(끝 접선이 어긋나지 않음)
        fil = SF.skin_surface([[grid[i][j] for i in range(len(grid) - 1)] for j in range(m)])
    else:
        arr = TColgp_Array2OfPnt(1, len(grid), 1, m)
        for i, row in enumerate(grid):
            for j, q in enumerate(row):
                arr.SetValue(i + 1, j + 1, gp_Pnt(*map(float, q)))
        srf = GeomAPI_PointsToBSplineSurface(arr, 3, 8, GeomAbs_C2, 1e-4).Surface()
        fil = cq.Face(BRepBuilderAPI_MakeFace(srf, 1e-6).Face())
    Q1, Q2 = np.array(Q1), np.array(Q2)
    ra, rb = g1_report(fil, f1, Q1), g1_report(fil, f2, Q2)
    out = [fil]; kept = []
    if trim:
        for f, Q, Qo in ((f1, Q1, Q2), (f2, Q2, Q1)):
            # 자르는 판: 중심 → 닿는 점 방향으로 닿는 점 너머까지(면을 직각으로 가로지른다)
            sh = TColgp_Array2OfPnt(1, len(C), 1, 2)
            for i, (c, q) in enumerate(zip(C, Q)):
                d = (q - c); sh.SetValue(i + 1, 1, gp_Pnt(*map(float, c))); sh.SetValue(i + 1, 2, gp_Pnt(*map(float, c + 1.6 * d)))
            cut = cq.Face(BRepBuilderAPI_MakeFace(GeomAPI_PointsToBSplineSurface(sh, 1, 8, GeomAbs_C2, 1e-4).Surface(), 1e-6).Face())
            try:
                pcs = split(f, [cut])
            except Exception:
                pcs = [f]
            if len(pcs) > 1:
                # 남길 쪽 = 닿는 선에서 다른 면 닿는 점의 반대쪽(면 위 접평면 방향)으로 조금 나간 자리를 품은 조각
                tests = []
                for i in (len(C) // 4, len(C) // 2, 3 * len(C) // 4):
                    q, nrm = Q[i], C[i] - Q[i]; nrm = nrm / (np.linalg.norm(nrm) + 1e-15)
                    u = Q[i] - Qo[i]; u = u - (u @ nrm) * nrm; u = u / (np.linalg.norm(u) + 1e-15)
                    tests.append(cq.Vertex.makeVertex(*map(float, q + 0.5 * max(R0, R1) * u)))
                pcs = sorted(pcs, key=lambda g: sum(g.distance(t) for t in tests))[:1]
            kept += pcs
    rep = {"G0": max(ra["G0"], rb["G0"]), "G1": max(ra["G1"], rb["G1"]), "R": R0, "R_end": R1, "len": round(best[1], 2), "trimmed": len(kept),
           "centers": C, "radii": radii}
    return cq.Compound.makeCompound(kept + out) if kept else fil, rep


def offset_check(shape, d, nu=24, nv=24):
    """곡면을 d 만큼 띄울 때(법선 쪽 +) 못 띄우는 자리 — 띄우는 쪽으로 굽은 반지름이 |d| 보다 작으면 면이 뒤집혀 접힌다.
    돌려줌: (못 띄우는 점 목록, 가장 작은 여유 1 − d·κ — 0 이하면 못 띄움)"""
    bad, worst = [], 1e9
    for f in shape.Faces():
        S = BRepAdaptor_Surface(_w(f)); u0, u1, v0, v1 = BRepTools.UVBounds_s(_w(f))
        rev = f.wrapped.Orientation() == TopAbs_REVERSED
        for u in np.linspace(u0, u1, nu):
            for v in np.linspace(v0, v1, nv):
                pl = BRepLProp_SLProps(S, u, v, 2, 1e-9)
                if not pl.IsCurvatureDefined():
                    continue
                k1, k2 = pl.MaxCurvature(), pl.MinCurvature()
                if rev:
                    k1, k2 = -k1, -k2
                m = min(1 - d * k1, 1 - d * k2)   # 띄운 곳 반지름 비율 = 1 − d·κ (OCC 곡률 부호: 바깥 법선 원통이 −1/r)
                worst = min(worst, m)
                if m <= 0.05:
                    q = pl.Value(); bad.append((q.X(), q.Y(), q.Z()))
    return bad, worst


def offset_surface(shape, d):
    """곡면(면 여러 장도) 을 법선 쪽으로 d(음수면 반대) 띄운 면. 못 띄우는 자리가 있으면 그 점들을 같이 돌려준다.
    돌려줌: (모양 또는 None, 보고 {"bad": 점 수, "worst": 여유, "pts": 점들})"""
    from OCP.BRepOffsetAPI import BRepOffsetAPI_MakeOffsetShape
    bad, worst = offset_check(shape, d)
    res = None
    if bad:   # 뒤집혀 접힐 면은 만들지 않는다(카티아도 거절) — 못 띄우는 점만 돌려준다
        return None, {"bad": len(bad), "worst": round(float(worst), 4), "pts": bad}
    try:
        mk = BRepOffsetAPI_MakeOffsetShape(); mk.PerformBySimple(_w(shape), float(d))
        if mk.IsDone():
            res = cq.Shape.cast(mk.Shape())
            if not res.Faces():
                res = None
    except Exception:
        res = None
    return res, {"bad": len(bad), "worst": round(float(worst), 4), "pts": bad}


# ───────── 3D 와이어프레임(카티아 Point · Line · Plane · Spline · Helix) · 투영 · 교차선 (박철중 2026-12-10) ─────────
# 곡면은 선에서 시작한다 — 점 · 선 · 평면을 먼저 만들고 그 위에 곡면을 올린다. 모두 순수 계산(앱이 작업 기록으로 다시 부른다).
def _p3(p):
    if hasattr(p, "toTuple"):
        return np.array(p.toTuple(), float)
    return np.asarray(p, float)


def _vx(p):
    """Vertex · 점 좌표 → np 점."""
    if isinstance(p, cq.Vertex):
        return np.array([p.X, p.Y, p.Z], float)
    return _p3(p)


def point_xyz(x, y, z):
    return cq.Vertex.makeVertex(float(x), float(y), float(z))


def _edge_param_near(edge, p):
    """모서리 위에서 p 에 가장 가까운 자리의 길이 비율(0~1)."""
    ts = np.linspace(0, 1, 801); d = np.array([edge.positionAt(t).toTuple() for t in ts])
    i = int(np.argmin(np.linalg.norm(d - np.asarray(p, float), axis=1)))
    return float(ts[i])


def point_on_curve(edge, ratio=None, near=None):
    """곡선 위 점 — ratio(0~1, 길이 비율) 또는 near(누른 자리)에 가장 가까운 곳."""
    t = float(ratio) if ratio is not None else _edge_param_near(edge, near)
    q = edge.positionAt(min(1.0, max(0.0, t)))
    return cq.Vertex.makeVertex(q.x, q.y, q.z)


def point_on_surface(face, near):
    q = _proj(face, near)
    if q is None:
        raise RuntimeError("면 위 점: 누른 자리를 면에 내리지 못했습니다")
    return cq.Vertex.makeVertex(*map(float, q))


def line_2pt(a, b):
    a, b = _vx(a), _vx(b)
    if np.linalg.norm(a - b) < 1e-6:
        raise RuntimeError("두 점이 같은 자리입니다 — 다른 점을 고르세요")
    return cq.Edge.makeLine(cq.Vector(*a), cq.Vector(*b))


def line_tangent(edge, near, length=20.0, both=False):
    """곡선에 접한 선 — 누른 자리에서 진행 방향으로 length(both 면 양쪽으로)."""
    t = _edge_param_near(edge, near); p = _p3(edge.positionAt(t)); d = _p3(edge.tangentAt(t)); d /= np.linalg.norm(d)
    a = p - d * length if both else p
    return cq.Edge.makeLine(cq.Vector(*a), cq.Vector(*(p + d * length)))


def line_normal(face, near, length=20.0):
    """면에 수직인 선 — 누른 자리에서 면 바깥(법선) 쪽으로 length(음수면 안쪽)."""
    q = _proj(face, near)
    if q is None:
        raise RuntimeError("법선: 누른 자리를 면에 내리지 못했습니다")
    n, _ = _normal_at(face, tuple(map(float, q)))
    if _w(face).Orientation() == TopAbs_REVERSED:
        n = -n
    return cq.Edge.makeLine(cq.Vector(*q), cq.Vector(*(q + n * float(length))))


def _square(o, n, size, xdir=None):
    n = np.asarray(n, float); n /= np.linalg.norm(n)
    if xdir is None:
        xdir = np.array([1.0, 0, 0]) if abs(n[0]) < 0.9 else np.array([0, 1.0, 0])
    x = np.asarray(xdir, float); x = x - (x @ n) * n; x /= np.linalg.norm(x); y = np.cross(n, x); h = size / 2
    P = [o + h * (sx * x + sy * y) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    return cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(*p) for p in P], close=True))


def plane_of(face):
    """평평한 면 → (원점 = 면 가운데, 법선). 평면이 아니면 오류."""
    from OCP.GeomAbs import GeomAbs_Plane
    S = BRepAdaptor_Surface(_w(face))
    if S.GetType() != GeomAbs_Plane:
        raise RuntimeError("평면이 아닌 면입니다 — 평평한 면이나 만든 평면을 고르세요")
    pl = S.Plane(); ax = pl.Axis().Direction(); n = np.array([ax.X(), ax.Y(), ax.Z()])
    if _w(face).Orientation() == TopAbs_REVERSED:
        n = -n
    c = _p3(face.Center())
    return c, n


def plane_3pt(a, b, c, size=60.0):
    a, b, c = _vx(a), _vx(b), _vx(c)
    n = np.cross(b - a, c - a)
    if np.linalg.norm(n) < 1e-9:
        raise RuntimeError("세 점이 한 줄 위에 있습니다 — 평면을 정할 수 없습니다")
    return _square((a + b + c) / 3, n, size, xdir=b - a)


def plane_offset(face, d, size=60.0):
    o, n = plane_of(face)
    return _square(o + n * float(d), n, size)


def plane_angle(face, axis_edge, angle, size=60.0):
    """축(곧은 모서리 · 선)을 지나고 처음 평면과 angle° 를 이루는 평면(카티아 Angle/Normal to plane)."""
    o, n = plane_of(face)
    a, b = _p3(axis_edge.startPoint()), _p3(axis_edge.endPoint()); k = (b - a) / (np.linalg.norm(b - a) + 1e-15)
    th = math.radians(float(angle))
    rot = lambda v: v * math.cos(th) + np.cross(k, v) * math.sin(th) + k * (k @ v) * (1 - math.cos(th))   # 로드리게스
    n0 = n - (n @ k) * k   # 축을 품는 평면 중 처음 평면에 가장 가까운 것에서 돌린다(축이 평면 밖으로 기울어도 새 평면은 늘 축을 지남)
    if np.linalg.norm(n0) < 1e-9:
        raise RuntimeError("각도 평면: 축이 평면에 수직입니다 — 평면 위나 평면과 비스듬한 축을 고르세요")
    n2 = rot(n0 / np.linalg.norm(n0)); mid = (a + b) / 2
    return _square(mid, n2, size, xdir=k)


def spline3d(points, closed=False):
    P = [_vx(p) for p in points]
    if len(P) < 2:
        raise RuntimeError("3D 스플라인: 점을 두 개 이상 고르세요")
    if closed and len(P) < 3:
        raise RuntimeError("닫힌 스플라인은 점이 세 개 이상이어야 합니다")
    return curve([tuple(p) for p in P], closed=closed)


def helix(pitch, height, radius, base=(0, 0, 0), axis=(0, 0, 1), left=False):
    """나선 — 피치(한 바퀴 오름) · 높이 · 반지름, base 에서 axis 방향으로."""
    if pitch <= 0 or height <= 0 or radius <= 0:
        raise RuntimeError("나선: 피치 · 높이 · 반지름은 0 보다 커야 합니다")
    return cq.Wire.makeHelix(float(pitch), float(height), float(radius), cq.Vector(*map(float, base)), cq.Vector(*map(float, axis)), lefthand=bool(left))


def _first_hit(face, src, e, direction):
    """방향 투영은 면을 두 번 지나는 곳(원통 위 · 아래)에서 선이 둘 생긴다 — 곡선에서 그 방향으로 처음 닿는 쪽만 남긴다."""
    from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
    from OCP.gp import gp_Lin
    d = np.asarray(direction, float); d /= np.linalg.norm(d)
    m = np.array(e.positionAt(0.5).toTuple())
    c = src[int(np.argmin(np.linalg.norm((src - m) - np.outer((src - m) @ d, d), axis=1)))]   # 그 점 위(방향 거꾸로)의 원래 곡선 자리
    s_m = (m - c) @ d
    if s_m < -1e-6:
        return False
    it = IntCurvesFace_ShapeIntersector(); it.Load(_w(face), 1e-6)
    it.Perform(gp_Lin(gp_Pnt(*map(float, c)), gp_Dir(*map(float, d))), -1e-6, 1e9)
    ws = [it.WParameter(i) for i in range(1, it.NbPnt() + 1)] if it.IsDone() else []
    return not ws or abs(min(ws) - s_m) < 1e-3 * max(1.0, abs(s_m))


def project(curves, face, direction=None):
    """곡선(들)을 면에 투영. direction 이 없으면 면에 수직(가장 가까운 곳)으로, 있으면 그 방향으로 곧게.
    돌려줌: 투영된 선들(Compound) — 면 밖으로 빠지는 곳은 잘려 나간다."""
    from OCP.BRepOffsetAPI import BRepOffsetAPI_NormalProjection
    from OCP.BRepProj import BRepProj_Projection
    if direction is None:
        mk = BRepOffsetAPI_NormalProjection(_w(face))
        for c in curves:
            mk.Add(_w(c))
        mk.SetParams(1e-5, 1e-3, GeomAbs_C2, 12, 32); mk.Build()
        if not mk.IsDone():
            raise RuntimeError("투영(수직)이 실패했습니다 — 곡선이 면 위로 내려앉을 수 있는지 보세요")
        es = cq.Shape.cast(mk.Shape()).Edges()
    else:
        d = gp_Dir(*map(float, direction)); es = []
        for c in curves:
            w = c if isinstance(c, cq.Wire) else cq.Wire.assembleEdges([c])
            pr = BRepProj_Projection(_w(w), _w(face), d)
            src = np.array([w.positionAt(t).toTuple() for t in np.linspace(0, 1, 400)])
            while pr.More():
                es += [e for e in cq.Shape.cast(pr.Current()).Edges() if _first_hit(face, src, e, direction)]; pr.Next()
    if not es:
        raise RuntimeError("투영한 선이 면에 닿지 않습니다 — 방향이나 면을 바꿔 보세요")
    return cq.Compound.makeCompound(es)


def intersect(a, b):
    """두 면(곡면 · 평면 · 부품 면)이 만나는 선."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Section
    sec = BRepAlgoAPI_Section(_w(a), _w(b)); sec.Approximation(True); sec.Build()
    es = cq.Shape.cast(sec.Shape()).Edges()
    if not es:
        raise RuntimeError("두 면이 만나지 않습니다")
    return cq.Compound.makeCompound(es)


# ───────── 쓸기(카티아 Sweep: 단면 + 길잡이 1~2 + 등뼈 선) ─────────
# 단면을 등뼈 선 위 여러 자리(기본 41)로 옮겨 세우고 그 단면들을 매끈하게 이어(ThruSections) 면을 만든다 (박철중 2026-12-10, 곽두팔 msg_b6b470a1).
#   · 등뼈 선이 없으면 길잡이 1 이 등뼈 선이다. 단면 평면은 늘 등뼈 선에 수직.
#   · 단면 돌림 "guide"(길잡이 따라): 길잡이 2개면 두 길잡이를 잇는 방향으로 돌고 그 사이 거리만큼 커지고 줄어든다.
#     길잡이 1개 + 등뼈 선이면 등뼈 → 길잡이 방향으로 돈다. 길잡이 1개뿐이면 비틀림 없이(회전 최소 틀) 길을 따라간다.
#   · "fixed"(고정 방향): 단면이 늘 fixed 방향(기본 Z)을 품는다 — 바닥 둘레 치마처럼 기울지 않아야 할 때.
def _perp(v, t):
    v = np.asarray(v, float) - (np.asarray(v, float) @ t) * t
    n = np.linalg.norm(v)
    return v / n if n > 1e-9 else None


def _profile_pts(edges, m=48):
    """단면 모서리마다 점(길이 고르게) — [(점들, 닫힘)]. 모서리마다 따로 쓸어 네모 단면의 모서리가 둥글어지지 않게 한다."""
    es = list(edges)
    if len(es) > 1 and len(cq.Wire.combine(es, tol=1e-3)) != 1:
        raise RuntimeError("쓸기: 단면 모서리들이 한 줄로 이어지지 않습니다")
    tot = sum(e.Length() for e in es) or 1.0
    out = []
    for e in es:
        closed = len(es) == 1 and e.IsClosed()
        k = max(6, int(round(m * e.Length() / tot)))
        if e.geomType() == "LINE":
            k = 2
        out.append((np.array([e.positionAt(i / k, mode="length").toTuple() for i in range(k if closed else k + 1)]), closed))
    return out


def _dense_len(c, k=600):
    """모서리 · 선 사슬(Wire)을 길이 고르게 k 점 — (점, 접선, 0~1). 꺾인 곳 없는 이어진 선(막대 굽이 등)."""
    if isinstance(c, (list, tuple)):
        c = c[0] if len(c) == 1 else cq.Wire.assembleEdges(list(c))
    S = np.linspace(0.0, 1.0, k)
    P = np.array([c.positionAt(t, mode="length").toTuple() for t in S])
    T = np.array([c.tangentAt(t, mode="length").toTuple() for t in S]); T /= np.linalg.norm(T, axis=1)[:, None] + 1e-15
    return P, T, S


def tangent_chain(edge, edges, ang=1.0, tol=1e-3):
    """edge 에서 시작해 끝끼리 붙고 접선이 ang° 안으로 이어지는 모서리를 모두 이어 Wire 로(카티아 접선 이어 고르기)."""
    chain = [edge]; used = {id(edge)}
    def tan(e, at_end):
        t = e.tangentAt(1.0 if at_end else 0.0); return np.array(t.toTuple())
    for side in (1, 0):   # 1 = 끝 쪽으로, 0 = 시작 쪽으로
        cur = edge; cur_end = side == 1
        while True:
            p = np.array((cur.endPoint() if cur_end else cur.startPoint()).toTuple()); tc = tan(cur, cur_end) * (1 if cur_end else -1)
            nxt = None
            for e in edges:
                if any(e.isSame(c) for c in chain):
                    continue
                for e_end in (False, True):
                    q = np.array((e.endPoint() if e_end else e.startPoint()).toTuple())
                    if np.linalg.norm(q - p) < tol:
                        te = tan(e, e_end) * (-1 if e_end else 1)
                        if math.degrees(math.acos(max(-1.0, min(1.0, float(tc @ te) / (np.linalg.norm(tc) * np.linalg.norm(te) + 1e-15))))) <= ang:
                            nxt = (e, not e_end)
                if nxt:
                    break
            if nxt is None or len(chain) > 200:
                break
            chain.append(nxt[0]); cur, cur_end = nxt
    if len(chain) == 1:
        return edge
    ws = cq.Wire.combine(chain, tol=tol)
    return ws[0] if len(ws) == 1 else edge


def sweep_guided(profile, guides=(), spine=None, mode="guide", fixed=(0, 0, 1), n=41, m=48):
    """profile = 단면 모서리(하나 또는 이어진 여럿), guides = 길잡이 모서리 0~2개, spine = 등뼈 모서리(없으면 길잡이 1).
    → (면, 보고 dict: sections, scale_min, scale_max, twist(° 끝 단면이 처음보다 돈 양), closed, pts(단면 점))."""
    from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections
    prof = list(profile) if isinstance(profile, (list, tuple)) else [profile]
    guides = list(guides)
    if len(guides) > 2:
        raise RuntimeError("쓸기: 길잡이 선은 두 개까지입니다")
    if spine is None and len(guides) == 2:   # 길잡이 둘이면 등뼈 = 두 길잡이 가운데 선(한쪽 길잡이를 등뼈로 쓰면 벌어진 끝에서 단면이 못 닿음)
        A, B = _dense_len(guides[0], 61)[0], _dense_len(guides[1], 61)[0]
        if np.linalg.norm(A[0] - B[-1]) + np.linalg.norm(A[-1] - B[0]) < np.linalg.norm(A[0] - B[0]) + np.linalg.norm(A[-1] - B[-1]):
            B = B[::-1]
        spine = curve([tuple(p) for p in (A + B) / 2])
    path = spine if spine is not None else (guides[0] if guides else None)
    if path is None:
        raise RuntimeError("쓸기: 길잡이 선이나 등뼈 선이 하나는 있어야 합니다")
    Pd = _dense_len(path, 600)
    Qs = _profile_pts(prof, m); closed = len(Qs) == 1 and Qs[0][1] or (len(prof) > 1 and cq.Wire.combine(prof, tol=1e-3)[0].IsClosed())
    gd = [None if (spine is None and i == 0) else _dense_len(g, 600) for i, g in enumerate(guides)]   # 길잡이 1 = 등뼈 선이면 따로 자르지 않음
    fd = np.asarray(fixed, float); fd = fd / np.linalg.norm(fd)
    prev_g = [None, None]; frames = []; X_prev = None

    def gpt(i, O, T):
        if gd[i] is None:
            return O
        ts = _cut_by_plane(gd[i], O, T)
        if not ts:   # 끝에서 아주 조금 못 미치면(선 끝 어긋남 1% 안) 길잡이 끝점을 평면에 내려 쓴다
            P_, _, _ = gd[i]; lim = 0.01 * float(np.sum(np.linalg.norm(np.diff(P_, axis=0), axis=1)))
            ends = [q for q in (P_[0], P_[-1]) if abs(float((q - O) @ T)) <= lim]
            if not ends:
                return None
            q = min(ends, key=lambda q: np.linalg.norm(q - O)); return q - ((q - O) @ T) * T
        cand = [_at(gd[i], t)[0] for t in ts]
        ref = prev_g[i] if prev_g[i] is not None else O
        return min(cand, key=lambda q: np.linalg.norm(q - ref))

    for s in np.linspace(0.0, 1.0, n):
        O, T = _at(Pd, s)
        G = []
        for i in range(len(guides)):
            q = gpt(i, O, T)
            if q is None:
                raise RuntimeError(f"쓸기: 길잡이 {i + 1} 이 등뼈 선 {s * 100:.0f}% 자리의 단면 평면과 만나지 않습니다 — 길잡이를 등뼈 선 길이만큼 늘이세요")
            prev_g[i] = q; G.append(q)
        org, sc = O, 1.0
        if mode == "fixed":
            X = _perp(fd, T)
            if X is None:
                X = _perp((1, 0, 0), T) if abs(T[0]) < 0.9 else _perp((0, 1, 0), T)
        elif len(G) == 2:
            X = _perp(G[1] - G[0], T); org = G[0]; sc = float(np.linalg.norm(G[1] - G[0]))
        elif len(G) == 1 and gd[0] is not None:
            X = _perp(G[0] - O, T)
        else:   # 회전 최소 틀(비틀림 없이 따라감)
            if X_prev is None:
                X = _perp((0, 0, 1), T) if abs(T[2]) < 0.9 else _perp((1, 0, 0), T)
            else:
                X = _perp(X_prev, T)
        if X is None:
            raise RuntimeError(f"쓸기: {s * 100:.0f}% 자리에서 단면 방향을 정하지 못했습니다(길잡이가 등뼈 선 위에 겹침)")
        X_prev = X
        frames.append((org, X, np.cross(T, X), T, sc))
    o0, x0, y0, t0, s0 = frames[0]
    if s0 < 1e-9:
        raise RuntimeError("쓸기: 두 길잡이가 시작에서 한 점에 붙어 있습니다")
    S = [[] for _ in frames]; fs = []
    for Q, cl in Qs:   # 단면 모서리마다 따로 이어 면 하나씩
        L = np.c_[(Q - o0) @ x0 / s0, (Q - o0) @ y0 / s0, (Q - o0) @ t0]
        ts = BRepOffsetAPI_ThruSections(False, False, 1e-6); ts.CheckCompatibility(False)
        for j, (org, X, Y, T, sc) in enumerate(frames):
            P = org + sc * (L[:, :1] * X + L[:, 1:2] * Y) + L[:, 2:3] * T
            S[j].append(P)
            V = [cq.Vector(*map(float, p)) for p in P]
            e = cq.Edge.makeLine(V[0], V[-1]) if len(V) == 2 else cq.Edge.makeSpline(V, periodic=cl)
            ts.AddWire(cq.Wire.assembleEdges([e]).wrapped)
        ts.Build()
        if not ts.IsDone():
            raise RuntimeError("쓸기: 단면을 잇지 못했습니다")
        fs += cq.Shape.cast(ts.Shape()).Faces()
    S = [np.vstack(x) for x in S]
    if len(fs) == 1:
        face = fs[0]
    else:
        sw = BRepBuilderAPI_Sewing(1e-4)
        for f in fs:
            sw.Add(f.wrapped)
        sw.Perform(); face = cq.Shape.cast(sw.SewedShape())
    scs = [f[4] / s0 for f in frames]
    xe = _perp(frames[0][1], frames[-1][3])
    tw = math.degrees(math.acos(max(-1.0, min(1.0, float(frames[-1][1] @ xe))))) if xe is not None else 0.0
    return face, {"sections": n, "scale_min": float(min(scs)), "scale_max": float(max(scs)), "twist": tw, "closed": bool(closed), "pts": S}


# ───────── 분석: 곡률 빗(Porcupine) · 이음선 따라 틈 · 꺾임 · 곡률 차이 ─────────
def curvature_comb(edge, n=81, scale=None):
    """곡선 곡률 빗 — 점마다 곡률 κ 를 곡률 중심 반대쪽으로 κ·scale 길이 가시로.
    → dict(pts, tips, k, kmax, kmin, rmin, inflect(굽는 쪽이 바뀐 자리 수), scale)."""
    from OCP.BRepLProp import BRepLProp_CLProps
    c = BRepAdaptor_Curve(_w(edge)); a, b = c.FirstParameter(), c.LastParameter()
    P, K, N = [], [], []
    for t in np.linspace(a, b, n):
        pr = BRepLProp_CLProps(c, t, 2, 1e-7)
        P.append(_v(pr.Value())); k = pr.Curvature() if pr.IsTangentDefined() else 0.0
        nv = np.zeros(3)
        if k > 1e-9:
            d = gp_Dir(); pr.Normal(d); nv = np.array([d.X(), d.Y(), d.Z()])
        K.append(k); N.append(nv)
    P, K, N = np.array(P), np.array(K), np.array(N)
    for i in range(1, n):   # 곡률 0 인 곳은 앞 방향을 이어 쓴다
        if not N[i].any():
            N[i] = N[i - 1]
    infl = 0; ref = None
    for i in range(n):   # 굽는 쪽(법선)이 뒤집힌 자리
        if K[i] <= 1e-6:
            continue
        if ref is not None and float(N[i] @ ref) < 0:
            infl += 1
        ref = N[i]
    kmax = float(K.max()); L = float(cq.Edge(_w(edge)).Length())
    sc = scale if scale is not None else (0.25 * L / kmax if kmax > 1e-9 else 0.0)
    tips = P - N * (K * sc)[:, None]
    return {"pts": P, "tips": tips, "k": K, "kmax": kmax, "kmin": float(K.min()), "rmin": (1.0 / kmax if kmax > 1e-12 else float("inf")),
            "inflect": infl, "scale": sc, "nrm": N}


def _shared_edge(f1, f2, k=9):
    """두 면이 맞닿은 이음선 — f1 의 가장자리 중 f2 에 가장 가까운 것."""
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    best = None
    for e in f1.Edges():
        ds = []
        for t in np.linspace(0.05, 0.95, k):
            v = cq.Vertex.makeVertex(*e.positionAt(t).toTuple())
            dss = BRepExtrema_DistShapeShape(v.wrapped, _w(f2)); ds.append(dss.Value() if dss.IsDone() else 1e9)
        sc = float(np.mean(ds))
        if best is None or sc < best[0]:
            best = (sc, e)
    return best[1] if best else None


def _side_info(face, p, tang):
    """면 위 가장 가까운 점 · 바깥 법선 · 이음선에 수직 방향 법곡률(바깥 법선 쪽으로 굽으면 +)."""
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    f = _w(face)
    dss = BRepExtrema_DistShapeShape(cq.Vertex.makeVertex(*map(float, p)).wrapped, f)
    q = _v(dss.PointOnShape2(1)) if dss.IsDone() and dss.NbSolution() else np.asarray(p, float)
    srf = BRep_Tool.Surface_s(f); pr = GeomAPI_ProjectPointOnSurf(gp_Pnt(*map(float, q)), srf); u, v = pr.LowerDistanceParameters()
    sp = BRepLProp_SLProps(BRepAdaptor_Surface(f), u, v, 2, 1e-7)
    nrm = _v(sp.Normal()) if sp.IsNormalDefined() else np.array([0, 0, 1.0])
    rev = f.Orientation() == TopAbs_REVERSED
    if rev:
        nrm = -nrm
    kn = 0.0
    if sp.IsCurvatureDefined():
        d = np.cross(nrm, tang); d /= np.linalg.norm(d) + 1e-15
        dmx, dmn = gp_Dir(), gp_Dir(); sp.CurvatureDirections(dmx, dmn)
        c = float(d @ np.array([dmx.X(), dmx.Y(), dmx.Z()]))
        kn = sp.MaxCurvature() * c * c + sp.MinCurvature() * (1 - c * c)
        if rev:
            kn = -kn
    return q, nrm, kn


G2_REL = 0.05    # 곡률 차이가 큰 쪽 곡률의 5% 안이면 G2(곡률 이어짐)
G2_ABS = 1e-3    # 아주 평평한 곳은 이만큼(1/mm)까지 같다고 봄


def _g2ok(d, k1, k2):
    return d <= max(G2_REL * max(abs(k1), abs(k2)), G2_ABS)


def seam_check(f1, f2, n=61, edge=None):
    """두 면 사이 이음선 따라 틈(mm) · 꺾임(°) · 곡률 차이(1/mm, 이음선에 수직 방향 법곡률).
    → dict(pts, gap, ang, dk, k1, k2, lvl(점마다 ok·warn·bad), G0, G1, G2, grade("G2"·"G1"·"G0"·"끊김"), edge)."""
    e = edge if edge is not None else _shared_edge(f1, f2)
    if e is None:
        raise RuntimeError("이음 검사: 두 면이 맞닿은 이음선을 찾지 못했습니다")
    P, T = _edge_samples(e, n)
    gap, ang, dk, K1, K2, lv = [], [], [], [], [], []
    for p, t in zip(P, T):
        q1, n1, k1 = _side_info(f1, p, t); q2, n2, k2 = _side_info(f2, p, t)
        if float(n1 @ n2) < 0:   # 두 면 방향이 반대로 붙은 경우 — 같은 쪽 기준으로
            n2 = -n2; k2 = -k2
        g = float(np.linalg.norm(q1 - q2)); a = math.degrees(math.acos(max(-1.0, min(1.0, float(n1 @ n2)))))
        d = abs(k1 - k2)
        gap.append(g); ang.append(a); dk.append(d); K1.append(k1); K2.append(k2)
        lv.append("bad" if g > 0.1 or a > G1_BAD else ("warn" if g > 0.01 or a > G1_OK or not _g2ok(d, k1, k2) else "ok"))
    G0, G1, DK = max(gap), max(ang), max(dk)
    g2all = all(_g2ok(d, a_, b_) for d, a_, b_ in zip(dk, K1, K2))
    grade = "끊김" if G0 > 0.01 else ("G0" if G1 > G1_OK else ("G2" if g2all else "G1"))
    return {"pts": P, "gap": np.array(gap), "ang": np.array(ang), "dk": np.array(dk), "k1": np.array(K1), "k2": np.array(K2),
            "lvl": lv, "G0": G0, "G1": G1, "G2": DK, "grade": grade, "edge": e}


def seam_text(r):
    t = f"이음 {r['grade']} — 틈 최대 {r['G0']:.4f} mm · 꺾임 최대 {r['G1']:.2f}° · 곡률 차이 최대 {r['G2']:.5f} 1/mm"
    bad = sum(1 for x in r["lvl"] if x == "bad"); warn = sum(1 for x in r["lvl"] if x == "warn")
    t += f" · 빨강 {bad} · 노랑 {warn} / {len(r['lvl'])}점" if (bad or warn) else " · 모두 초록"
    return t, ("bad" if bad else ("warn" if warn else "ok"))



# ───────── 다중 단면 곡면(카티아 Multi-sections Surface) · 옮기기 · 돌리기 · 대칭 · 크기 (박철중 2026-12-10, 곽두팔 msg_cf386f01) ─────────
#   multisection(sections, guides, couplings)  단면 2개 이상(보통 3개 이상)을 차례로 지나는 C2 곡면. 길잡이 선을 주면 그 선 위를 지나고,
#       맞춤점(단면마다 한 점씩 짝)을 주면 그 점끼리 이어진다. 꼬임(이웃 단면 짝이 비틀림 · 엇갈림) · 접힘(면이 말려 법선 뒤집힘)을 단면 틈마다 알려 준다.
#   transform(shape, kind, …)                 옮기기 · 돌리기 · 대칭 · 크기 — 곡면 묶음에서는 원본을 참조해 원본이 바뀌면 같이 바뀐다.
MS_TWIST_DEG = 90.0   # 이웃 닫힌 단면 사이 짝이 이만큼 넘게 돌면 꼬임


def _icurve(points, params):
    """점을 지나는 3차 곡선(Geom) — 값 읽기용."""
    from OCP.GeomAPI import GeomAPI_Interpolate
    from OCP.TColgp import TColgp_HArray1OfPnt
    from OCP.TColStd import TColStd_HArray1OfReal
    arr = TColgp_HArray1OfPnt(1, len(points)); pr = TColStd_HArray1OfReal(1, len(points))
    for i, (p, t) in enumerate(zip(points, params)):
        arr.SetValue(i + 1, gp_Pnt(*map(float, p))); pr.SetValue(i + 1, float(t))
    it = GeomAPI_Interpolate(arr, pr, False, 1e-7); it.Perform()
    if not it.IsDone():
        raise RuntimeError("단면을 잇는 곡선을 만들지 못했습니다(겹친 단면이 있는지 보세요)")
    return it.Curve()


def _poly_t(D, p):
    """꺾은선 D(길이 고르게 놓인 점) 위에서 p 에 가장 가까운 자리(0~1)와 거리."""
    p = np.asarray(p, float); a, b = D[:-1], D[1:]; ab = b - a
    w = np.clip(((p - a) * ab).sum(1) / ((ab * ab).sum(1) + 1e-18), 0, 1)
    q = a + w[:, None] * ab; d = np.linalg.norm(q - p, axis=1); i = int(np.argmin(d))
    return (i + float(w[i])) / (len(D) - 1), float(d[i])


def _poly_at(D, t, closed):
    """꺾은선 D 의 자리 t(0~1, 닫힌 선은 돌아감)."""
    t = t % 1.0 if closed else min(1.0, max(0.0, t))
    x = t * (len(D) - 1); i = min(len(D) - 2, int(math.floor(x))); f = x - i
    return (1 - f) * D[i] + f * D[i + 1]


def _roll(D, t0):
    """닫힌 꺾은선을 자리 t0 에서 시작하게(끝 = 시작)."""
    k = len(D) - 1
    return np.array([_poly_at(D, t0 + j / k, True) for j in range(k + 1)])


def _area_normal(P):
    c = P.mean(0); n = np.zeros(3)
    for i in range(len(P)):
        n += np.cross(P[i] - c, P[(i + 1) % len(P)] - c)
    return n


def ms_twist(S, closed):
    """이웃 단면 짝(S[k][j] ↔ S[k+1][j])이 꼬인 단면 틈 번호와 틈마다 비틀림 각(°)."""
    bad, deg = [], []
    for k in range(len(S) - 1):
        A, B = np.asarray(S[k]), np.asarray(S[k + 1]); ang = 0.0
        if closed:
            ca, cb = A.mean(0), B.mean(0); ax = cb - ca
            if np.linalg.norm(ax) < 1e-9:
                ax = _area_normal(A)
            ax = ax / (np.linalg.norm(ax) + 1e-15)
            x = _perp(A[0] - ca, ax)
            if x is None:
                x = _perp((1, 0, 0), ax) if abs(ax[0]) < 0.9 else _perp((0, 1, 0), ax)
            y = np.cross(ax, x)
            th = lambda P, c: np.arctan2((P - c) @ y, (P - c) @ x)
            d = th(B, cb) - th(A, ca); d = (d + np.pi) % (2 * np.pi) - np.pi
            ang = abs(math.degrees(math.atan2(np.sin(d).mean(), np.cos(d).mean())))
            if np.cos(d).mean() < 0:   # 반 바퀴 넘게 엇갈림(짝이 맞은편)
                ang = max(ang, 180.0 - 1e-6)
        tw = twist_check(np.vstack([A, A[:1]]) if closed else A, np.vstack([B, B[:1]]) if closed else B)
        deg.append(ang)
        if tw or ang > MS_TWIST_DEG:
            bad.append(k)
    return bad, deg


def ms_fold(face, vparams, nu=96, nv=None, jac_ratio=0.02):
    """면이 접힌(법선이 뒤집히거나 넓이가 0 으로 말린) 단면 틈 번호 — u 는 단면 둘레, v 는 단면 사이."""
    nv = nv or max(24, 8 * (len(vparams) - 1) + 1)
    P, N = surface_grid(face, nu, nv)
    du = (N[1:] * N[:-1]).sum(-1)[:, :-1]; dv = (N[:, 1:] * N[:, :-1]).sum(-1)[:-1]
    Su = np.diff(P, axis=0)[:, :-1]; Sv = np.diff(P, axis=1)[:-1]
    J = np.linalg.norm(np.cross(Su, Sv), axis=-1); med = float(np.median(J)) + 1e-15
    badc = (du < 0) | (dv < 0) | (J < jac_ratio * med)
    js = sorted({int(j) for j in np.argwhere(badc)[:, 1]})
    vp = np.asarray(vparams, float)
    return sorted({int(min(len(vp) - 2, max(0, np.searchsorted(vp, (j + 0.5) / (nv - 1)) - 1))) for j in js})


def multisection(sections, guides=(), couplings=(), m=48, nv_per=8, check=True):
    """sections = 단면 모서리 · Wire 목록(놓인 차례대로), guides = 길잡이 선(단면마다 한 번 지나감), couplings = [[단면마다 한 점], …].
    → (면, 보고 dict: sections, guides, couplings, closed, twist(꼬인 틈), twist_deg(틈마다 비틀림 °), fold(접힌 틈), pts(단면 짝 점), vparams)."""
    secs = list(sections); gl = list(guides)
    if len(secs) < 2:
        raise RuntimeError("다중 단면: 단면이 두 개 이상 있어야 합니다")
    cls = [bool(s.IsClosed()) for s in secs]
    if any(cls) and not all(cls):
        raise RuntimeError("다중 단면: 닫힌 단면과 열린 단면을 섞을 수 없습니다")
    cl = cls[0]
    D = [_dense_len(s, 721)[0] for s in secs]
    size = float(max(np.ptp(np.vstack(D), axis=0).max(), 1.0)); tol = max(0.05, 0.003 * size)
    for k in range(1, len(D)):   # 방향 맞추기 — 앞 단면과 같은 쪽으로 돈다
        if cl:
            if _area_normal(D[k][:-1]) @ _area_normal(D[k - 1][:-1]) < 0:
                D[k] = D[k][::-1].copy()
        elif (np.linalg.norm(D[k][0] - D[k - 1][-1]) + np.linalg.norm(D[k][-1] - D[k - 1][0])
              < np.linalg.norm(D[k][0] - D[k - 1][0]) + np.linalg.norm(D[k][-1] - D[k - 1][-1])):
            D[k] = D[k][::-1].copy()
    # 맞춤 짝: 맞춤점 + 길잡이가 단면을 지나는 점. 짝마다 단면 k 위의 점 하나.
    pairs = []
    for c in couplings:
        pts = [np.asarray(p, float) for p in c]; row = []
        for k in range(len(D)):
            d, i = min((_poly_t(D[k], p)[1], i) for i, p in enumerate(pts))
            if d > tol:
                raise RuntimeError(f"다중 단면: 맞춤점 {len(pairs) + 1} 에 단면 {k + 1} 위의 점이 없습니다(단면마다 한 점씩 누르세요)")
            row.append(pts[i])
        pairs.append(("c", row))
    gdense = []
    for gi, g in enumerate(gl):
        G_ = _dense_len(g, 1201)[0]; row, gt = [], []
        for k in range(len(D)):
            dd = np.linalg.norm(G_[:, None, :] - D[k][None, :, :], axis=2); i, j = np.unravel_index(int(np.argmin(dd)), dd.shape)
            if dd[i, j] > tol:
                raise RuntimeError(f"다중 단면: 길잡이 {gi + 1} 이 단면 {k + 1} 을 지나지 않습니다(틈 {dd[i, j]:.2f} mm)")
            row.append(D[k][j]); gt.append(i / (len(G_) - 1))
        if np.all(np.diff(gt) < 0):
            G_ = G_[::-1].copy(); gt = [1.0 - t for t in gt]
        if np.any(np.diff(gt) <= 0):
            raise RuntimeError(f"다중 단면: 길잡이 {gi + 1} 이 단면을 놓인 차례대로 지나지 않습니다")
        gdense.append((G_, gt)); pairs.append(("g", row, gi))
    # 닫힌 단면: 시작 자리 — 첫 짝(없으면 앞 단면 시작에 가장 가까운 점)
    if cl:
        for k in range(len(D)):
            if pairs:
                t0 = _poly_t(D[k], pairs[0][1][k])[0]
            elif k > 0:
                t0 = _poly_t(D[k], D[k - 1][0])[0]
            else:
                continue
            D[k] = _roll(D[k], t0)
    T = [[(0.0 if (cl and n == 0) else _poly_t(D[k], pr[1][k])[0]) for n, pr in enumerate(pairs)] for k in range(len(D))]
    order = [sorted(range(len(pairs)), key=lambda n: T[k][n]) for k in range(len(D))]
    if any(o != order[0] for o in order):
        raise RuntimeError("다중 단면: 맞춤점 · 길잡이 차례가 단면마다 엇갈립니다 — 그대로 이으면 꼬입니다(단면마다 같은 차례로 누르세요)")
    END = 1e-3   # 열린 단면 끝에 놓인 짝(길잡이가 단면 끝을 지남)은 안쪽 매듭이 아니라 첫 · 끝 열
    ends = {} if cl else {n: (0 if T[0][n] < END else -1) for n in range(len(pairs)) if T[0][n] < END or T[0][n] > 1 - END}
    if not cl and any(((T[k][n] < END) != (ends[n] == 0)) or ((T[k][n] > 1 - END) != (ends[n] == -1)) for k in range(len(D)) for n in ends):
        raise RuntimeError("다중 단면: 길잡이 · 맞춤점이 어떤 단면에서는 끝을, 어떤 단면에서는 가운데를 지납니다")
    o0 = [n for n in order[0] if not (cl and n == 0) and n not in ends]
    knots = [[0.0] + [T[k][n] for n in o0] + [1.0] for k in range(len(D))]
    for kn in knots:
        if np.any(np.diff(kn) <= 1e-6):
            raise RuntimeError("다중 단면: 맞춤점 두 개가 한 자리에 겹쳤습니다")
    Uc = np.mean(np.array(knots), axis=0)
    us, col_of = [], {}
    for i in range(len(Uc) - 1):
        if i > 0:
            col_of[o0[i - 1]] = len(us)
        cnt = max(2, int(round(m * (Uc[i + 1] - Uc[i]))))
        us += list(np.linspace(Uc[i], Uc[i + 1], cnt, endpoint=False))
    if cl and pairs:
        col_of[0] = 0
    if not cl:
        us.append(1.0)
        for n, e in ends.items():
            col_of[n] = 0 if e == 0 else len(us) - 1
    us = np.array(us)
    S = np.array([[_poly_at(D[k], float(np.interp(u, Uc, knots[k])), cl) for u in us] for k in range(len(D))])
    vp = SF._chord_params([list(r) for r in S])
    if gl:   # 길잡이: 단면 사이에서도 그 선 위를 지나게 — 길잡이 열과 보간 열의 차이를 u 방향으로 나눠 준다
        V = sorted(set(np.round(np.concatenate([np.linspace(vp[i], vp[i + 1], nv_per + 1) for i in range(len(vp) - 1)]), 12)))
        cols = [_icurve(S[:, j], vp) for j in range(len(us))]
        R = np.array([[(lambda q: (q.X(), q.Y(), q.Z()))(c.Value(v)) for c in cols] for v in V])
        gcols, deltas = [], []
        for gi, (G_, gt) in enumerate(gdense):
            n = next(n for n, pr in enumerate(pairs) if pr[0] == "g" and pr[2] == gi); j = col_of[n]
            dl = []
            for r, v in enumerate(V):
                i = int(min(len(vp) - 2, max(0, np.searchsorted(vp, v, side="right") - 1)))
                f = (v - vp[i]) / (vp[i + 1] - vp[i]); tg = gt[i] + f * (gt[i + 1] - gt[i])
                dl.append(_poly_at(G_, tg, False) - R[r, j])
            gcols.append(us[j]); deltas.append(np.array(dl))
        og = np.argsort(gcols); ug = np.array(gcols)[og]; dg = [deltas[i] for i in og]
        for j, u in enumerate(us):
            w = {}
            if len(ug) == 1:
                w[0] = 1.0
            else:
                if cl:
                    ux = np.r_[ug[-1] - 1.0, ug, ug[0] + 1.0]; ix = [len(ug) - 1] + list(range(len(ug))) + [0]
                    p_ = min(len(ux) - 2, max(0, int(np.searchsorted(ux, u, side="right") - 1)))
                    f = (u - ux[p_]) / (ux[p_ + 1] - ux[p_])
                    w[ix[p_]] = w.get(ix[p_], 0.0) + (1 - f); w[ix[p_ + 1]] = w.get(ix[p_ + 1], 0.0) + f
                elif u <= ug[0]:
                    w[0] = 1.0
                elif u >= ug[-1]:
                    w[len(ug) - 1] = 1.0
                else:
                    p_ = int(np.searchsorted(ug, u, side="right") - 1); f = (u - ug[p_]) / (ug[p_ + 1] - ug[p_])
                    w[p_] = 1 - f; w[p_ + 1] = f
            for g_, ww in w.items():
                R[:, j] += ww * dg[g_]
        rows, rv = R, list(V)
    else:
        rows, rv = S, vp
    cur = [SF._interp(r, list(us), cl) for r in rows]
    uk, um, ud = cur[0][1], cur[0][2], cur[0][3]
    npl = len(cur[0][0])
    vc = [SF._interp([cur[r][0][p] for r in range(len(rows))], rv, False) for p in range(npl)]
    vk, vm, vd = vc[0][1], vc[0][2], vc[0][3]
    grid = [[vc[p][0][q] for q in range(len(vc[0][0]))] for p in range(npl)]
    srf = SF._bsurf(grid, uk, um, ud, vk, vm, vd, False)
    face = cq.Face(BRepBuilderAPI_MakeFace(srf, 1e-6).Face())
    rep = {"sections": len(D), "guides": len(gl), "couplings": len(couplings), "closed": cl, "pts": S, "vparams": vp,
           "twist": [], "twist_deg": [], "fold": []}
    if check:
        rep["twist"], rep["twist_deg"] = ms_twist(S, cl)
        rep["fold"] = ms_fold(face, vp)
    gap = 0.0
    for G_, gt in gdense:   # 길잡이와 면 사이 틈(확인용)
        for t in np.linspace(gt[0], gt[-1], 25):
            pr = GeomAPI_ProjectPointOnSurf(gp_Pnt(*map(float, _poly_at(G_, t, False))), srf)
            if pr.NbPoints():
                gap = max(gap, float(pr.LowerDistance()))
    rep["guide_gap"] = gap
    return face, rep


def ms_text(rp):
    """다중 단면 보고 글 · 등급."""
    t = f"단면 {rp['sections']}개" + (f" · 길잡이 {rp['guides']}" if rp["guides"] else "") + (f" · 맞춤점 {rp['couplings']}" if rp["couplings"] else "")
    if rp["guides"]:
        t += f" · 길잡이 틈 {rp['guide_gap']:.3f} mm"
    tw, fo = rp.get("twist", []), rp.get("fold", [])
    if tw:
        t += " · ⚠ 꼬임 " + ", ".join(f"{k + 1}–{k + 2} 사이({rp['twist_deg'][k]:.0f}°)" for k in tw)
    if fo:
        t += " · ⚠ 접힘 " + ", ".join(f"{k + 1}–{k + 2} 사이" for k in fo)
    if not tw and not fo:
        t += " · 꼬임 · 접힘 없음"
    return t, ("bad" if tw or fo else ("warn" if rp["guides"] and rp["guide_gap"] > 0.05 else "ok"))


def transform(shape, kind, vec=(0, 0, 0), origin=(0, 0, 0), axis=(0, 0, 1), angle=0.0, normal=(0, 0, 1), factor=1.0):
    """곡면 · 선 사본을 옮기기(vec) · 돌리기(origin · axis · angle°) · 대칭(origin · normal 평면) · 크기(origin 중심 factor 배)."""
    from OCP.gp import gp_Trsf
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    V = cq.Vector
    if kind == "translate":
        return shape.translate(V(*vec))
    if kind == "rotate":
        o = V(*origin); return shape.rotate(o, o + V(*axis), float(angle))
    if kind == "symmetry":
        return shape.mirror(V(*normal), V(*origin))
    if kind == "scale":
        if abs(factor) < 1e-9:
            raise RuntimeError("크기: 배율이 0 입니다")
        tr = gp_Trsf(); tr.SetScale(gp_Pnt(*map(float, origin)), float(factor))
        return cq.Shape.cast(BRepBuilderAPI_Transform(shape.wrapped, tr, True).Shape())
    raise RuntimeError(f"모르는 바꾸기: {kind}")
