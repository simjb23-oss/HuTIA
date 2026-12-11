# 휴티아 반사선 · 반사선 구배 · 솔리드 콤바인 — 주철민 2026-12-11. 카티아 GSD Reflect Line · Part Design Draft Reflect Line · Solid Combine.
# 원본은 고치지 않는다 — import 한 줄이면 붙는다(hutia_model 의 작업 종류 「reflectdraft」 · 「combine」 이 생긴다).
#
# 반사선(Reflect Line)
#   reflect_line(shape, direction, angle=0, mode="tangent", faces=None, n=48) → [cq.Edge]
#     곡면 위에서 법선과 방향이 정한 각을 이루는 선. 사출에서는 「빼기 방향으로 본 윤곽선(파팅 라인 후보)」이다.
#     mode "tangent"(카티아 Cylindric): 면이 방향과 angle° 기운 곳 — n·d = sin(angle). angle 0 이면 실루엣.
#     mode "normal"(카티아 Conic):     법선이 방향과 angle° 를 이루는 곳 — n·d = cos(angle).
#     faces 를 안 주면 평면이 아닌 면 전부. 면 UV 격자에서 부호가 바뀌는 칸을 찾아 반 가르기로 다듬고 스플라인으로 잇는다.
#
# 반사선 구배(Draft Reflect Line) — 작업 「reflectdraft」
#   draft_reflect(solid, direction=(0,0,1), angle=1, faces=None, stop=None) → cq.Workplane
#     빼기 방향 d 로 뺄 때 구배가 angle° 보다 모자라는 곡면 아랫부분(언더컷 포함)을, 반사선에서 angle° 로 기운 면(스커트)으로 바꾼다.
#     스커트는 반사선에서 멈춤 평면(d 에 수직, 기본 = 입체의 d 방향 최저)까지 내려가며 바깥으로 tan(angle) 만큼 벌어진다.
#     params: angle(도) · dx·dy·dz(빼기 방향) · faces(면 참조 목록, 비면 평면 아닌 면 전부) · stop(""=맨 아래, 숫자=d 방향 높이)
#
# 솔리드 콤바인(Solid Combine) — 작업 「combine」
#   combine(groups1, plane1, groups2, plane2, dir1=None, dir2=None) → cq.Shape
#     두 닫힌 스케치를 각자 방향(기본 = 스케치 평면 법선)으로 양쪽 끝까지 밀어낸 두 입체의 교집합.
#     params: profile1 · profile2(스케치 id) · d1x·d1y·d1z · d2x·d2y·d2z(0,0,0 이면 스케치 법선)
import math

import numpy as np
import cadquery as cq
from OCP.BRepGProp import BRepGProp_Face
from OCP.BRepTools import BRepTools
from OCP.BRepClass import BRepClass_FaceClassifier
from OCP.BRepFill import BRepFill
from OCP.TopAbs import TopAbs_OUT
from OCP.gp import gp_Pnt, gp_Vec, gp_Pnt2d

import hutia_model as M

MODES = ("tangent", "normal")


def _unit(v, what="방향"):
    v = np.asarray([float(t) for t in v], float); n = np.linalg.norm(v)
    if n < 1e-12:
        raise RuntimeError(f"{what}이 0 입니다")
    return v / n


def _shape(x):
    if isinstance(x, cq.Workplane):
        x = x.val()
    return x


class _FaceEval:
    def __init__(self, face):
        self.face = face
        self.gp = BRepGProp_Face(face.wrapped)
        self.u0, self.u1, self.v0, self.v1 = BRepTools.UVBounds_s(face.wrapped)
        self.cls = BRepClass_FaceClassifier()

    def pn(self, u, v):
        P, N = gp_Pnt(), gp_Vec()
        self.gp.Normal(u, v, P, N)   # 면 방향(REVERSED)까지 맞춘 바깥 법선
        n = np.array([N.X(), N.Y(), N.Z()]); L = np.linalg.norm(n)
        if L < 1e-9 * max(1.0, P.XYZ().Modulus()):   # 극점처럼 법선이 사라지는 곳 — 면 안쪽으로 조금 비켜 잰다
            du = (self.u1 - self.u0) * 1e-6 * (1 if u < (self.u0 + self.u1) / 2 else -1)
            dv = (self.v1 - self.v0) * 1e-6 * (1 if v < (self.v0 + self.v1) / 2 else -1)
            self.gp.Normal(u + du, v + dv, gp_Pnt(), N)
            n = np.array([N.X(), N.Y(), N.Z()]); L = np.linalg.norm(n)
        return np.array([P.X(), P.Y(), P.Z()]), (n / L if L > 1e-14 else n)

    def inside(self, u, v):
        self.cls.Perform(self.face.wrapped, gp_Pnt2d(u, v), 1e-7)
        return self.cls.State() != TopAbs_OUT


def _target(angle, mode):
    if mode not in MODES:
        raise RuntimeError(f"반사선 방식 「{mode}」 을 모릅니다 — {', '.join(MODES)}")
    a = math.radians(float(angle))
    return math.sin(a) if mode == "tangent" else math.cos(a)


def _face_chains(fe, d, s, n):
    """한 면의 반사선 → [[(점, 법선), ...], ...] (UV 격자 마칭 + 반 가르기)."""
    us = np.linspace(fe.u0, fe.u1, n + 1); vs = np.linspace(fe.v0, fe.v1, n + 1)
    g = np.empty((n + 1, n + 1))
    for i, u in enumerate(us):
        for j, v in enumerate(vs):
            g[i, j] = fe.pn(u, v)[1] @ d - s
    if g.min() > 0 or g.max() < 0:
        return []
    cut = {}   # 격자 모서리 → (u, v)

    def root(a, b):
        key = (a, b) if a < b else (b, a)
        if key in cut:
            return key
        (ia, ja), (ib, jb) = key
        ua, va, ub, vb = us[ia], vs[ja], us[ib], vs[jb]
        fa = g[ia, ja]
        lo, hi = 0.0, 1.0
        for _ in range(40):
            m = (lo + hi) / 2
            fm = fe.pn(ua + (ub - ua) * m, va + (vb - va) * m)[1] @ d - s
            if (fm > 0) == (fa > 0):
                lo = m
            else:
                hi = m
        m = (lo + hi) / 2
        cut[key] = (ua + (ub - ua) * m, va + (vb - va) * m)
        return key

    segs = []
    for i in range(n):
        for j in range(n):
            c = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
            hits = [root(c[k], c[(k + 1) % 4]) for k in range(4) if (g[c[k]] > 0) != (g[c[(k + 1) % 4]] > 0)]
            if len(hits) == 2:
                segs.append(tuple(hits))
            elif len(hits) == 4:   # 안장 — 가운데 값으로 짝 짓기
                mid = fe.pn((us[i] + us[i + 1]) / 2, (vs[j] + vs[j + 1]) / 2)[1] @ d - s
                segs += [(hits[0], hits[1]), (hits[2], hits[3])] if (mid > 0) == (g[c[0]] > 0) else [(hits[0], hits[3]), (hits[1], hits[2])]
    nb = {}
    for a, b in segs:   # 모서리 열쇠로 사슬 잇기
        nb.setdefault(a, []).append(b); nb.setdefault(b, []).append(a)
    seen, chains = set(), []
    starts = [k for k in nb if len(nb[k]) == 1] + list(nb)   # 열린 사슬은 끝에서부터 걷는다
    for start in starts:
        if start in seen:
            continue
        ch = [start]; seen.add(start); prev = None; cur = start
        while True:
            nxt = [k for k in nb[cur] if k != prev and k not in seen]
            if not nxt:
                if len(ch) > 2 and start in nb[cur]:
                    ch.append(start)   # 닫힘
                break
            prev, cur = cur, nxt[0]; ch.append(cur); seen.add(cur)
        chains.append(ch)
    out = []
    for ch in chains:   # 다듬어진 면(trim) 밖 점에서 끊는다
        run = []
        for k in ch:
            u, v = cut[k]
            if fe.inside(u, v):
                run.append(fe.pn(u, v) + ((fe, u, v),))
            elif run:
                out.append(run); run = []
        if run:
            out.append(run)
    return [r for r in out if len(r) >= 2]


def _join(chains, tol):
    """면 사이 · 이음매(seam)에서 끊긴 사슬을 3D 끝점으로 다시 잇는다."""
    chains = [list(c) for c in chains]
    moved = True
    while moved:
        moved = False
        for i in range(len(chains)):
            for j in range(len(chains)):
                if i == j or not chains[i] or not chains[j] or _closed(chains[i], tol) or _closed(chains[j], tol):
                    continue
                a, b = chains[i], chains[j]
                if np.linalg.norm(a[-1][0] - b[0][0]) < tol:
                    chains[i] = a + b[1:]; chains[j] = []; moved = True
                elif np.linalg.norm(a[-1][0] - b[-1][0]) < tol:
                    chains[i] = a + b[::-1][1:]; chains[j] = []; moved = True
                elif np.linalg.norm(a[0][0] - b[-1][0]) < tol:
                    chains[i] = b + a[1:]; chains[j] = []; moved = True
                elif np.linalg.norm(a[0][0] - b[0][0]) < tol:
                    chains[i] = b[::-1] + a[1:]; chains[j] = []; moved = True
        chains = [c for c in chains if c]
    return chains


def _closed(ch, tol):
    return len(ch) > 3 and np.linalg.norm(ch[0][0] - ch[-1][0]) < tol


def _dedupe(pts, tol):
    out = [pts[0]]
    for p in pts[1:]:
        if np.linalg.norm(p - out[-1]) > tol:
            out.append(p)
    return out


def _edge(pts, closed, tol):
    pts = _dedupe([np.asarray(p, float) for p in pts], tol)
    if closed:
        if np.linalg.norm(pts[0] - pts[-1]) < tol * 10:
            pts = pts[:-1]
        return cq.Edge.makeSpline([cq.Vector(*p) for p in pts], periodic=True)
    return cq.Edge.makeSpline([cq.Vector(*p) for p in pts])


def _pick_faces(shape, faces):
    if faces is None:
        return [f for f in shape.Faces() if f.geomType() != "PLANE"]
    return [f if isinstance(f, cq.Face) else f.val() for f in faces]


def reflect_chains(shape, direction, angle=0.0, mode="tangent", faces=None, n=48):
    shape = _shape(shape); d = _unit(direction, "방향"); s = _target(angle, mode)
    bb = shape.BoundingBox(); tol = max(bb.DiagonalLength, 1.0) * 1e-5
    raw = []
    for f in _pick_faces(shape, faces):
        raw += _face_chains(_FaceEval(f), d, s, n)
    chains = _join(raw, tol * 10)
    span = lambda ch: np.ptp(np.array([c[0] for c in ch]), axis=0).max()
    return [ch for ch in chains if span(ch) > tol * 10], tol   # 한 점에 몰린 사슬(극점 둘레)은 버린다


def reflect_line(shape, direction, angle=0.0, mode="tangent", faces=None, n=48):
    chains, tol = reflect_chains(shape, direction, angle, mode, faces, n)
    return [_edge([c[0] for c in ch], _closed(ch, tol * 10), tol) for ch in chains]


# ───────── 반사선 구배 ─────────
def _ruled(a, b):
    return cq.Face(BRepFill.Face_s(a.wrapped, b.wrapped))


def _convex_down(ch, d, s):
    """반사선 아래(-d 쪽)로 가면 구배가 더 모자라지는가(볼록 · 언더컷 쪽). 오목한 속면이면 False."""
    votes = 0
    for c in ch[:: max(1, len(ch) // 7)]:
        fe, u, v = c[2]
        du = (fe.u1 - fe.u0) * 1e-5; dv = (fe.v1 - fe.v0) * 1e-5
        gu = (fe.pn(u + du, v)[1] @ d - fe.pn(u - du, v)[1] @ d) / (2 * du)
        gv = (fe.pn(u, v + dv)[1] @ d - fe.pn(u, v - dv)[1] @ d) / (2 * dv)
        Pu = (fe.pn(u + du, v)[0] - fe.pn(u - du, v)[0]) / (2 * du)
        Pv = (fe.pn(u, v + dv)[0] - fe.pn(u, v - dv)[0]) / (2 * dv)
        T = -(gu * Pu + gv * Pv)   # 구배가 줄어드는 쪽
        votes += 1 if T @ d < 0 else -1
    return votes > 0


def _skirt(ch, d, ta, stop, tol, W, cen=None):
    """열린 반사선 사슬 하나 → 채울 입체 테두리: 반사선(P) · 아래로 기운 면(P→Q) · 멈춤 평면 바닥(Q→J) · 안쪽 막(J→I) · 반사선 높이 윗면(I→P).
    cen 을 주면(닫힌 고리의 반쪽) 안쪽 막을 고리 가운데 축 바로 앞까지만 — 넘으면 윗면이 꼬인다."""
    P, Q, I, J = [], [], [], []
    for c in ch:
        p, nrm = c[0], c[1]
        t = p @ d - stop
        h = nrm - (nrm @ d) * d; L = np.linalg.norm(h)
        if t <= tol or L < 1e-9:
            continue
        h /= L
        w = W
        if cen is not None:
            r = (p - cen) - ((p - cen) @ d) * d
            w = min(W, 0.999 * max(r @ h, tol * 100))
        P.append(p); Q.append(p - d * t + h * t * ta); I.append(p - h * w); J.append(p - h * w - d * t)
    if len(P) < 2:
        return None
    eP, eQ, eI, eJ = (_edge(X, False, tol) for X in (P, Q, I, J))
    faces = [_ruled(eP, eQ), _ruled(eQ, eJ), _ruled(eJ, eI), _ruled(eI, eP)]
    for i in (0, -1):
        faces.append(cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(*X[i]) for X in (P, Q, J, I)], close=True)))
    so = cq.Solid.makeSolid(cq.Shell.makeShell(faces).fix()).fix()
    if so.Volume() < 0:
        so = cq.Solid(so.wrapped.Reversed())
    return so if so.Volume() > tol ** 2 else None


def _skirt_outer(ch, d, ta, stop, tol, cen=None):
    """반사선 바로 아래 수직 막과 기운 면 사이(곡면이 반사선보다 바깥으로 불룩한 틈까지) — 안쪽 막을 반사선에서 조금 안으로."""
    return _skirt(ch, d, ta, stop, tol, max(tol * 1000, 0.5), cen)


def _open_pieces(ch, tol):
    """닫힌 고리는 반씩 둘로 — 닫힌 스커트는 가운데에서 꼬여 불리언이 깨진다. 반쪽 둘은 끝 막(평면)이 맞붙는다."""
    if not _closed(ch, tol * 10):
        return [(ch, None)]
    m = len(ch) // 2; cen = np.mean([c[0] for c in ch[:-1]], axis=0)
    return [(ch[:m + 1], cen), (ch[m:], cen)]


def _column(faces, d, stop, tol, W):
    """곡면 중 아래를 보는 부분(실루엣 아래)을 -d 로 멈춤 평면 밑까지 쓸어내린 입체 = 곡면 아래 기둥.
    면 전체를 쓸면 실루엣에서 접혀 깨진 입체가 되니, 실루엣(반사선 0°)으로 만든 테두리와 겹치는 부분만 쓴다."""
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    sil, _ = reflect_chains(cq.Compound.makeCompound(faces), d, 0.0, "tangent", faces)
    out = None
    eps = tol * 100   # 테두리 윗변이 실루엣과 딱 겹치면 면 자르기가 빈 결과를 낸다 — 조금 아래로(그 틈은 바깥 스커트가 메움)
    for ch, cen in [q for c in sil for q in _open_pieces(c, tol)]:
        vol = _skirt([(c[0] - d * eps,) + tuple(c[1:]) for c in ch], d, 0.0, stop, tol, W, cen)
        if vol is None:
            continue
        for f in faces:
            low = cq.Compound.makeCompound([f]).intersect(vol)
            for g in low.Faces():
                bb = g.BoundingBox()
                top = max(np.array([x, y, z]) @ d for x in (bb.xmin, bb.xmax) for y in (bb.ymin, bb.ymax) for z in (bb.zmin, bb.zmax))
                pr = cq.Shape.cast(BRepPrimAPI_MakePrism(g.wrapped, gp_Vec(*(-d * (top - stop + 1.0)))).Shape())
                out = pr if out is None else out.fuse(pr)
    return out


def draft_reflect(solid, direction=(0, 0, 1), angle=1.0, faces=None, stop=None, n=48, report=None):
    """반사선에서 angle° 로 기운 스커트를 붙여 모자란 구배 · 언더컷을 없앤다. report 에 {"lines": 반사선 수, "skirts": 붙인 스커트 조각 수(닫힌 고리는 2), "skipped"}."""
    wp = solid if isinstance(solid, cq.Workplane) else cq.Workplane(obj=solid)
    shape = _shape(wp); d = _unit(direction, "빼기 방향")
    a = float(angle)
    if not (0 < a < 45):
        raise RuntimeError("반사선 구배 각도는 0° 보다 크고 45° 보다 작아야 합니다")
    chains, tol = reflect_chains(shape, d, a, "tangent", faces, n)
    if not chains:
        raise RuntimeError("고른 면에 반사선이 없습니다 — 이미 구배가 충분하거나 방향이 맞지 않습니다")
    if stop is None or stop == "":
        stop = min(np.asarray(v.toTuple()) @ d for v in shape.Vertices())
    ta = math.tan(math.radians(a)); sks = []; skipped = 0
    W = shape.BoundingBox().DiagonalLength * 2
    s = math.sin(math.radians(a))
    for ch, cen in [q for c in chains for q in _open_pieces(c, tol)]:
        sk = None
        try:
            if _convex_down(ch, d, s):   # 오목한 속면(그릇 안쪽 등)은 채우지 않는다
                sk = _skirt(ch, d, ta, float(stop), tol, W, cen)
                if sk is not None:   # 기운 면 안쪽 중 「곡면 아래 기둥」 만 채운다 — 곡면 밖 빈 곳은 그대로
                    fs = list({id(c[2][0]): c[2][0].face for c in ch}.values())
                    col = _column(fs, d, float(stop), tol, W); so = _skirt_outer(ch, d, ta, float(stop), tol, cen)
                    sk = sk.intersect(col.fuse(so) if col is not None else so).clean()
        except Exception:
            sk = None
        if sk is None:
            skipped += 1; continue
        sks.append(sk)
    if report is not None:
        report.update(lines=len(chains), skirts=len(sks), skipped=skipped)
    if not sks:
        return cq.Workplane(obj=shape)
    try:   # 고리 반쪽끼리 끝 막이 같은 평면에 맞붙으니 한 번에 · 틈 허용으로 합친다
        out = shape.fuse(*sks, tol=tol * 10).clean()
    except Exception:
        out = shape
        for sk in sks:
            out = out.fuse(sk, tol=tol * 10).clean()
    return cq.Workplane(obj=out)


# ───────── 솔리드 콤바인 ─────────
def _prism(groups, nrm, L):
    """닫힌 고리 묶음(바깥, [안 구멍])들을 nrm 방향 양쪽으로 L 씩 밀어낸 입체."""
    sol = []
    for outer, inner in groups:
        s = cq.Solid.extrudeLinear(outer, list(inner), cq.Vector(*(nrm * 2 * L)))
        sol.append(s.translate(cq.Vector(*(-nrm * L))))
    return M._union_all(sol)


def combine(groups1, plane1, groups2, plane2, dir1=None, dir2=None):
    def nd(dr, pl, k):
        z = _unit(pl.zDir.toTuple())
        if dr is None or np.linalg.norm(np.asarray(dr, float)) < 1e-12:
            return z
        v = _unit(dr, f"{k}번 방향")
        if abs(v @ z) < 1e-6:
            raise RuntimeError(f"{k}번 방향이 스케치 평면과 나란합니다 — 평면을 뚫는 방향을 주세요")
        return v
    n1, n2 = nd(dir1, plane1, 1), nd(dir2, plane2, 2)
    bb = cq.Compound.makeCompound([w for g in (groups1, groups2) for o, ins in g for w in [o] + list(ins)]).BoundingBox()
    L = max(bb.DiagonalLength, 1.0) * 4 + max(abs(c) for c in (bb.xmin, bb.xmax, bb.ymin, bb.ymax, bb.zmin, bb.zmax))
    out = _prism(groups1, n1, L).intersect(_prism(groups2, n2, L)).clean()
    if not out.Solids() or out.Volume() < 1e-9:
        raise RuntimeError("두 스케치를 밀어낸 입체가 겹치지 않습니다")
    return out


# ───────── 작업 종류로 붙이기 ─────────
_DEF_RD = {"angle": 1.0, "dx": 0.0, "dy": 0.0, "dz": 1.0, "faces": [], "stop": ""}
_DEF_CB = {"profile1": "", "profile2": "", "d1x": 0.0, "d1y": 0.0, "d1z": 0.0, "d2x": 0.0, "d2y": 0.0, "d2z": 0.0}

_orig_apply = M._apply


def _apply(solid, f, ctx):
    t = f["type"]
    if t not in ("reflectdraft", "combine"):
        return _orig_apply(solid, f, ctx)
    p = M.resolved_params(f, ctx["env"])
    if t == "combine":
        g1, pl1 = M._closed_of(p["profile1"], ctx, "첫 스케치")
        g2, pl2 = M._closed_of(p["profile2"], ctx, "둘째 스케치")
        tool = cq.Workplane(obj=combine(g1, pl1, g2, pl2, (p["d1x"], p["d1y"], p["d1z"]), (p["d2x"], p["d2y"], p["d2z"])))
        if solid is None:
            return tool, tool
        return getattr(solid, f.get("op", "union"))(tool), tool
    if solid is None:
        raise RuntimeError("앞에 입체가 없습니다(돌출·회전을 먼저)")
    faces = [M.find_face(solid, r) for r in p.get("faces") or []] or None
    stop = p.get("stop")
    rep = {}
    out = draft_reflect(solid, (p["dx"], p["dy"], p["dz"]), p["angle"], faces, None if stop in ("", None) else float(stop), report=rep)
    if rep.get("skipped"):
        ctx.setdefault("warn", {})[f["id"]] = f"반사선 {rep['lines']}개 중 {rep['skipped']}개는 스커트를 못 만들어 건너뜀"
    return out, None


if "reflectdraft" not in M.FEATURES:
    M.FEATURES["reflectdraft"] = ("반사선 구배", dict(_DEF_RD), False)
    M.FEATURES["combine"] = ("솔리드 콤바인", dict(_DEF_CB), True)
    M._apply = _apply
