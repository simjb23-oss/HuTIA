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


def shape_fillet(f1, f2, R, n=41, m=9, trim=True):
    """곡면 두 장 사이를 반지름 R 로 둥글게 잇는 면(구르는 공). 두 면을 서로 쪽으로 R 띄워 만나는 선 = 공 중심 길,
    중심에서 두 면에 내린 발 = 닿는 선, 그 사이 원호들로 면을 만든다. trim 이면 두 면을 닿는 선에서 잘라 남긴다.
    돌려줌: (모양, 보고) — 모양은 필렛 면(+ 잘린 두 면)"""
    best = None
    for s1 in (1, -1):
        for s2 in (1, -1):
            o1, o2 = _offset_face(f1, s1 * R), _offset_face(f2, s2 * R)
            if o1 is None or o2 is None:
                continue
            r = _section_pts(o1, o2)
            if r is not None and (best is None or r[1] > best[1]):
                best = (r[0], r[1], s1, s2)
    if best is None:
        raise RuntimeError(f"R {R:g} 공이 두 면 사이에 닿지 않습니다 — 두 면이 만나거나 가까운지, R 이 너무 크지 않은지 보세요")
    C = best[0]; idx = np.linspace(0, len(C) - 1, n).round().astype(int); C = C[idx]
    grid, Q1, Q2 = [], [], []
    for c in C:
        q1, q2 = _proj(f1, c), _proj(f2, c)
        a, b = (q1 - c) / R, (q2 - c) / R
        om = math.acos(max(-1.0, min(1.0, float(a @ b))))
        row = []
        for t in np.linspace(0, 1, m):
            if om < 1e-6:
                v = a
            else:
                v = (math.sin((1 - t) * om) * a + math.sin(t * om) * b) / math.sin(om)
            row.append(c + R * v / (np.linalg.norm(v) + 1e-15))
        grid.append(row); Q1.append(q1); Q2.append(q2)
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
        for f, Q, other in ((f1, Q1, f2), (f2, Q2, f1)):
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
                # 필렛 쪽(다른 면에 가까운 쪽)을 버린다
                def far(g):
                    vs, ts = g.tessellate(0.5, 0.5)
                    c_ = np.mean([[v.x, v.y, v.z] for v in vs], axis=0)
                    return float(np.linalg.norm(_proj(other, c_) - c_)) if _proj(other, c_) is not None else 0.0
                pcs = sorted(pcs, key=far, reverse=True)[:1]
            kept += pcs
    rep = {"G0": max(ra["G0"], rb["G0"]), "G1": max(ra["G1"], rb["G1"]), "R": R, "len": round(best[1], 2), "trimmed": len(kept)}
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
