# 휴티아 서브디비전 곡면(카티아 Imagine & Shape · Design & Styling 「Subdivision 곡면 컨셉 모델링」) (김춘배 2026-12-11, 심준보 msg_0e6ce31d 「없는 거 다 넣어라」)
# 거친 상자(케이지)의 꼭짓점을 끌어 모양을 잡으면 Catmull-Clark 로 매끈한 곡면이 되고, B-스플라인 면을 꿰매 입체로 넘긴다(Part Design 에서 그대로 쓴다).
# 순수 계산(파일 · 네트워크 없음).
#   Cage(V, F)                       꼭짓점 [(x,y,z)…] · 면 [[i…]…](사각 위주, 삼각 · 오각도 됨)
#   Cage.box(lx, ly, lz, center)     상자 케이지 · Cage.cylinder(r, h, n) 원통 케이지
#   cage.move(i, dx, dy, dz)         꼭짓점 옮기기 · cage.scale_verts(idx, s, center) 여러 개 키우기
#   cage.extrude_face(f, d)          면 밀어내기(새 면 고리를 만든다 — 손잡이 · 주둥이)
#   cage.crease(a, b, on=True)       모서리를 날카롭게(주름) — 그 모서리는 꺾인 채로 남는다
#   catmull_clark(V, F, creases, k)  k 번 나누기 → (V, F) 모두 사각
#   to_shape(cage, level=3, solid=True, tol=0.05, method="limit")  B-스플라인 면들을 꿰맨 껍질 · 입체(cq)
#     method="limit": 나눈 메시를 이웃과 나눠 쓰는 제어점으로(극한면, 이음 꺾임 ~0.1°) · "fit": 예전 패치별 맞춤(2026-12-11 고침)
#   to_dict / from_dict              작업 기록 저장 모양
import math

import numpy as np
import cadquery as cq
from OCP.GeomAPI import GeomAPI_PointsToBSplineSurface
from OCP.TColgp import TColgp_Array2OfPnt
from OCP.GeomAbs import GeomAbs_C2
from OCP.gp import gp_Pnt
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace

import hutia_gsd as G


def _ek(a, b):
    return (a, b) if a < b else (b, a)


class Cage:
    def __init__(self, V, F, creases=()):
        self.V = [list(map(float, v)) for v in V]
        self.F = [list(map(int, f)) for f in F]
        self.creases = {_ek(*e) for e in creases}

    # ── 만들기 ──
    @classmethod
    def box(cls, lx=40.0, ly=40.0, lz=40.0, center=(0, 0, 0)):
        cx, cy, cz = center; hx, hy, hz = lx / 2, ly / 2, lz / 2
        V = [(cx + sx * hx, cy + sy * hy, cz + sz * hz) for sz in (-1, 1) for sy in (-1, 1) for sx in (-1, 1)]
        F = [[0, 2, 3, 1], [4, 5, 7, 6], [0, 1, 5, 4], [2, 6, 7, 3], [0, 4, 6, 2], [1, 3, 7, 5]]
        return cls(V, F)

    @classmethod
    def cylinder(cls, r=20.0, h=40.0, n=8, center=(0, 0, 0)):
        cx, cy, cz = center
        V = [(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n), cz + z) for z in (0.0, h) for k in range(n)]
        F = [[k, (k + 1) % n, n + (k + 1) % n, n + k] for k in range(n)]
        F.append(list(range(n - 1, -1, -1))); F.append([n + k for k in range(n)])
        return cls(V, F)

    # ── 고치기 ──
    def move(self, i, dx=0.0, dy=0.0, dz=0.0):
        v = self.V[i]; self.V[i] = [v[0] + dx, v[1] + dy, v[2] + dz]
        return self

    def scale_verts(self, idx, s, center=None):
        P = np.array([self.V[i] for i in idx]); c = np.array(center) if center is not None else P.mean(axis=0)
        for i in idx:
            self.V[i] = list(c + (np.array(self.V[i]) - c) * s)
        return self

    def face_normal(self, f):
        P = np.array([self.V[i] for i in self.F[f]]); c = P.mean(axis=0)
        n = sum(np.cross(P[k] - c, P[(k + 1) % len(P)] - c) for k in range(len(P)))
        return n / np.linalg.norm(n)

    def extrude_face(self, f, d=10.0):
        """면 f 를 바깥쪽으로 d 만큼 밀어낸다 → 새 윗면 번호."""
        ring = self.F[f]; n = self.face_normal(f)
        new = []
        for i in ring:
            self.V.append(list(np.array(self.V[i]) + n * d)); new.append(len(self.V) - 1)
        m = len(ring)
        for k in range(m):
            a, b = ring[k], ring[(k + 1) % m]
            self.F.append([a, b, new[(k + 1) % m], new[k]])
        self.F[f] = new
        return f

    def crease(self, a, b, on=True):
        (self.creases.add if on else self.creases.discard)(_ek(a, b))
        return self

    def check(self):
        """닫힌 다양체인지(모서리마다 면 둘)."""
        cnt = {}
        for f in self.F:
            for k in range(len(f)):
                e = _ek(f[k], f[(k + 1) % len(f)]); cnt[e] = cnt.get(e, 0) + 1
        bad = [e for e, c in cnt.items() if c != 2]
        return {"closed": not bad, "open_edges": len(bad)}

    def to_dict(self):
        return {"V": self.V, "F": self.F, "creases": sorted(map(list, self.creases))}

    @classmethod
    def from_dict(cls, d):
        return cls(d["V"], d["F"], [tuple(e) for e in d.get("creases", [])])


# ───────── Catmull-Clark ─────────
def catmull_clark(V, F, creases=(), k=1):
    V = np.array(V, float); F = [list(f) for f in F]; cr = {_ek(*e) for e in creases}
    for _ in range(k):
        V, F, cr = _cc_once(V, F, cr)
    return V, F, cr


def _cc_once(V, F, cr):
    nv = len(V)
    fp = np.array([V[f].mean(axis=0) for f in F])
    edge_faces = {}
    for fi, f in enumerate(F):
        for j in range(len(f)):
            edge_faces.setdefault(_ek(f[j], f[(j + 1) % len(f)]), []).append(fi)
    eidx = {}; ep = []
    for e, fs in edge_faces.items():
        a, b = e
        if len(fs) == 2 and e not in cr:
            p = (V[a] + V[b] + fp[fs[0]] + fp[fs[1]]) / 4
        else:   # 경계 · 주름: 가운데
            p = (V[a] + V[b]) / 2
        eidx[e] = nv + len(F) + len(ep); ep.append(p)
    # 꼭짓점 새 자리
    v_faces = [[] for _ in range(nv)]; v_edges = [[] for _ in range(nv)]
    for fi, f in enumerate(F):
        for v in f:
            v_faces[v].append(fi)
    for e in edge_faces:
        v_edges[e[0]].append(e); v_edges[e[1]].append(e)
    NV = V.copy()
    for v in range(nv):
        es = v_edges[v]
        if not es:
            continue
        sharp = [e for e in es if e in cr or len(edge_faces[e]) != 2]
        if len(sharp) >= 3:
            NV[v] = V[v]   # 모서리 셋 이상 날카로움 → 꼭짓점 고정
        elif len(sharp) == 2:
            o = [e[0] if e[1] == v else e[1] for e in sharp]
            NV[v] = 0.75 * V[v] + 0.125 * (V[o[0]] + V[o[1]])
        else:
            n = len(es)
            Fm = fp[v_faces[v]].mean(axis=0)
            Rm = np.mean([(V[e[0]] + V[e[1]]) / 2 for e in es], axis=0)
            NV[v] = (Fm + 2 * Rm + (n - 3) * V[v]) / n
    allV = np.vstack([NV, fp, np.array(ep)])
    NF = []
    for fi, f in enumerate(F):
        m = len(f); c = nv + fi
        for j in range(m):
            a = f[j]
            NF.append([a, eidx[_ek(a, f[(j + 1) % m])], c, eidx[_ek(f[j - 1], a)]])
    ncr = set()
    for e in cr:
        m = eidx[e]; ncr.add(_ek(e[0], m)); ncr.add(_ek(m, e[1]))
    return allV, NF, ncr


# ───────── 곡면으로 ─────────
def _patch_grids(cage, level):
    """첫 나누기 뒤 사각 면마다 (2^(level-1)+1)² 점 격자. 레벨 1 뒤 면 하나를 그 뒤 나누기에서 따라간다."""
    V1, F1, c1 = catmull_clark(cage.V, cage.F, cage.creases, 1)
    V, F, _ = catmull_clark(V1, F1, c1, level - 1)
    m = 2 ** (level - 1)
    grids = []; idx = []
    per = 4 ** (level - 1)   # 면 하나가 나뉜 사각 수(순서: 재귀 4분할)
    for p in range(len(F1)):
        quads = F[p * per:(p + 1) * per]
        G_ = _assemble(quads, m)
        grids.append(V[G_]); idx.append(G_)
    _patch_grids.last = (idx, _)
    return grids, V, F


def _assemble(quads, m):
    """재귀 4분할 순서의 사각들 → (m+1)×(m+1) 꼭짓점 번호 격자."""
    if m == 1:
        q = quads[0]   # [a, e_ab, c, e_da] — a 모서리 기준: (0,0)=a (0,1)=e_ab (1,1)=c (1,0)=e_da
        return np.array([[q[0], q[1]], [q[3], q[2]]])
    h = m // 2; n4 = len(quads) // 4
    subs = [_assemble(quads[k * n4:(k + 1) * n4], h) for k in range(4)]
    # 부모 면 [a,b,c,d] 의 자식 k 는 꼭짓점 k 를 모서리로 갖는다: 자식 k 격자 (0,0) = 부모 꼭짓점 k, (0,·) 축 = 다음 꼭짓점 쪽
    g = -np.ones((m + 1, m + 1), int)
    # 자식 0: 원점 a, 행 → d 쪽, 열 → b 쪽
    g[0:h + 1, 0:h + 1] = subs[0]
    # 자식 1: 원점 b, 행 → a 쪽, 열 → c 쪽 → 부모 격자에서 열 = m - 행, 행 = 열
    s = subs[1]
    for i in range(h + 1):
        for j in range(h + 1):
            g[j, m - i] = s[i, j]
    s = subs[2]   # 원점 c, 행 → b 쪽, 열 → d 쪽
    for i in range(h + 1):
        for j in range(h + 1):
            g[m - i, m - j] = s[i, j]
    s = subs[3]   # 원점 d, 행 → c 쪽, 열 → a 쪽
    for i in range(h + 1):
        for j in range(h + 1):
            g[m - j, i] = s[i, j]
    return g


def _face_from_grid(P, tol):
    n, m = P.shape[:2]
    arr = TColgp_Array2OfPnt(1, n, 1, m)
    for i in range(n):
        for j in range(m):
            arr.SetValue(i + 1, j + 1, gp_Pnt(*map(float, P[i, j])))
    surf = GeomAPI_PointsToBSplineSurface(arr, 3, 3, GeomAbs_C2, float(tol)).Surface()
    return cq.Face(BRepBuilderAPI_MakeFace(surf, 1e-6).Face())


def _ghost_rows(G_, V, F, cr):
    """패치 격자 G_((m+1)²) 둘레에 이웃 면의 한 줄을 더 붙인 (m+3)² 제어점. 이웃이 없거나 주름이면 거울로."""
    m = G_.shape[0] - 1
    em = _ghost_rows.em
    own = set(int(x) for x in G_.ravel())
    P = np.zeros((m + 3, m + 3, 3)); P[1:m + 2, 1:m + 2] = V[G_]

    def across(a, b, inner):
        """모서리 a-b 너머 면에서 a 옆 꼭짓점(패치 안쪽 inner 의 반대). 없으면 거울."""
        if _ek(a, b) not in cr:
            for q in em.get(_ek(a, b), ()):
                f = F[q]
                if not set(f) <= own:
                    k = f.index(a); n = len(f)
                    c = f[(k + 1) % n] if f[(k - 1) % n] == b else f[(k - 1) % n]
                    return V[c], False
        return 2 * V[a] - V[inner], True
    mir = {}   # 둘레 줄이 거울(주름 · 열린 가장자리)인지 — 모서리 밖 한 점도 같은 거울로 해야 주름 곡선이 양쪽에서 같다(2026-12-11 고침)
    for j in range(m + 1):
        jb = j + 1 if j < m else j - 1
        P[0, j + 1], a0 = across(G_[0, j], G_[0, jb], G_[1, j])
        P[m + 2, j + 1], a1 = across(G_[m, j], G_[m, jb], G_[m - 1, j])
        P[j + 1, 0], a2 = across(G_[j, 0], G_[jb, 0], G_[j, 1])
        P[j + 1, m + 2], a3 = across(G_[j, m], G_[jb, m], G_[j, m - 1])
        for k_, a_ in (("r0", a0), ("r1", a1), ("c0", a2), ("c1", a3)):
            mir[k_] = mir.get(k_, False) or a_
    for (i, j, di, dj) in ((0, 0, 1, 1), (0, m + 2, 1, -1), (m + 2, 0, -1, 1), (m + 2, m + 2, -1, -1)):
        rm = mir["r0" if i == 0 else "r1"]; cm = mir["c0" if j == 0 else "c1"]
        if rm and not cm:     # 줄 쪽이 거울 → 줄 방향으로 거울(이웃 패치의 같은 줄 끝과 같아진다)
            P[i, j] = 2 * P[i + di, j] - P[i + 2 * di, j]
        elif cm and not rm:
            P[i, j] = 2 * P[i, j + dj] - P[i, j + 2 * dj]
        else:
            P[i, j] = P[i + di, j] + P[i, j + dj] - P[i + di, j + dj]   # 모서리 밖 한 점: 평행사변형 어림
        # 모서리 꼭짓점이 Catmull-Clark 극한 자리에 오게 바깥 한 점을 맞춘다 — 세 · 다섯 갈래 꼭짓점에서도 이웃 패치와 모서리가 만난다
        ci, cj = i + di, j + dj
        L = _limit_point(int(G_[ci - 1, cj - 1]), V, F, cr)
        if L is not None:
            w = np.array([1.0, 4.0, 1.0]) / 6.0
            rs = [ci - 1, ci, ci + 1]; cs = [cj - 1, cj, cj + 1]
            cur = sum(w[a] * w[b] * P[rs[a], cs[b]] for a in range(3) for b in range(3))
            P[i, j] = P[i, j] + (L - cur) * 36.0
    return P


def _limit_point(v, V, F, cr):
    """닫힌 사각 메시 꼭짓점 v 의 Catmull-Clark 극한 자리. 주름 · 경계 꼭짓점이면 None."""
    em = _ghost_rows.em
    vf = _ghost_rows.vf
    fs = vf.get(v, [])
    es = set()
    for q in fs:
        f = F[q]; k = f.index(v); n = len(f)
        es.add(_ek(v, f[(k + 1) % n])); es.add(_ek(v, f[(k - 1) % n]))
    n = len(es)
    if n < 3 or len(fs) != n or any(e in cr or len(em.get(e, ())) != 2 for e in es):
        return None
    Es = sum(V[e[0] if e[1] == v else e[1]] for e in es)
    Fs = sum(V[F[q][(F[q].index(v) + 2) % 4]] for q in fs)
    return (n * n * V[v] + 4 * Es + Fs) / (n * (n + 5))


def _face_limit(P):
    """(n×n) 제어점 → 균일 3차 B-스플라인 면(Catmull-Clark 정규 영역의 극한면과 같다). 이웃 패치와 제어점을 나눠 C2."""
    from OCP.Geom import Geom_BSplineSurface
    from OCP.TColStd import TColStd_Array1OfReal, TColStd_Array1OfInteger
    n = P.shape[0]
    poles = TColgp_Array2OfPnt(1, n, 1, n)
    for i in range(n):
        for j in range(n):
            poles.SetValue(i + 1, j + 1, gp_Pnt(*map(float, P[i, j])))
    nk = n + 4
    K = TColStd_Array1OfReal(1, nk); Mu = TColStd_Array1OfInteger(1, nk)
    for k in range(nk):
        K.SetValue(k + 1, float(k)); Mu.SetValue(k + 1, 1)
    surf = Geom_BSplineSurface(poles, K, K, Mu, Mu, 3, 3)
    lo, hi = 3.0, float(n)   # 쓰는 구간 [3, n] — 둘레 한 줄은 이웃 몫
    return cq.Face(BRepBuilderAPI_MakeFace(surf, lo, hi, lo, hi, 1e-6).Face())


def to_shape(cage, level=3, solid=True, tol=0.05, method="limit"):
    """케이지 → 매끈한 B-스플라인 면 묶음 → 꿰맨 껍질(열림) 또는 입체(닫힘).
    method="limit"(기본): 나눈 메시를 이웃과 나눠 쓰는 B-스플라인 제어점으로 — 이음매 매끈(정규 영역 C2).
    method="fit": 예전 방식(패치마다 따로 맞춤, 이음 ~1° 꺾임)."""
    if level < 1:
        raise RuntimeError("나누기 단계는 1 이상")
    grids, V, F = _patch_grids(cage, level)
    if method == "limit":
        idx, cr = _patch_grids.last
        em = {}
        for qi, f in enumerate(F):
            for j in range(len(f)):
                em.setdefault(_ek(f[j], f[(j + 1) % len(f)]), []).append(qi)
        _ghost_rows.em = em
        vf = {}
        for qi, f in enumerate(F):
            for v in f:
                vf.setdefault(v, []).append(qi)
        _ghost_rows.vf = vf
        faces = [_face_limit(_ghost_rows(G_, V, F, cr)) for G_ in idx]
    else:
        faces = [_face_from_grid(P, tol) for P in grids]
    closed = cage.check()["closed"]
    try:
        s, info = G.join(faces, tol=max(tol * 4, 1e-3), solid=bool(solid and closed))
    except RuntimeError:
        if method != "limit" or not cage.creases:
            raise
        # 주름이 한 꼭짓점에서 끝나는 곳(다트)은 극한면 둘레가 양쪽에서 조금(~0.3mm) 어긋난다 → 패치별 맞춤으로 다시(이음 ~1°)
        s, info = to_shape(cage, level, solid, tol, method="fit")
        info["method"] = "fit(주름 끝)"; return s, info
    info["patches"] = len(faces); info["method"] = method
    return s, info


def mesh(cage, level=3):
    """보기용 사각 메시(V, F) — 끌 때 빠르게 그리는 용."""
    V, F, _ = catmull_clark(cage.V, cage.F, cage.creases, level)
    return V, F


# ───────── 곡면 설계 화면에 끼우기 ─────────
def install(app=None):
    """곡면 설계 작업 "subd": inputs 없음, params {"cage": Cage.to_dict(), "level": 3, "solid": True}."""
    import hutia_gsd_ui as GU
    if getattr(GU, "_subd_installed", False):
        return
    GU.OPS.setdefault("subd", "서브디비전 곡면")
    orig_run = GU.run_op

    def run_op(app_, o):
        if o["op"] == "subd":
            p = o.get("params", {})
            s, info = to_shape(Cage.from_dict(p["cage"]), int(p.get("level", 3)), bool(p.get("solid", True)))
            kind = "입체" if isinstance(s, cq.Solid) else ("닫힌 껍질" if info["closed"] else "열린 껍질")
            return s, f"{kind} — 면 {info['patches']}" + (f" · 부피 {s.Volume():.0f} mm³" if isinstance(s, cq.Solid) else "")
        return orig_run(app_, o)
    GU.run_op = run_op
    GU._subd_installed = True
