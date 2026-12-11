# 휴티아 구조 해석(FEM) — 선형 탄성 · 정적. 담당: 김호철(0.8).
# 방법 둘(method):
#   "tet"(기본, 2차) — Netgen(netgen-mesher)이 BREP 를 2차 사면체(10절점)로 나누고 그 요소로 푼다. 곡면 · 얇은 벽을 그대로 따른다.
#   "voxel"(빠른 미리보기, 1차) — 아래 정육면체 칸 격자.
# [voxel]
#   1) 입체를 한 변 h 인 정육면체 칸으로 나누고, 칸 중심이 입체 안에 들면 요소로 쓴다(z 방향 광선 교차 홀짝).
#   2) 요소 = 8절점 육면체 + 비적합 모드 9개(Wilson-Taylor, 굽힘 잠김을 막음)를 응축한 24×24 K.
#      칸이 모두 같은 정육면체라 K 는 한 번만 만들고 E · h 로 키운다.
#   3) scipy.sparse 로 모아 직접 풀이(splu). 응력은 요소 중심의 von Mises.
# 단위: mm · N · MPa(N/mm²). 밀도는 g/cm³.
#   setup = {"material": "알루미늄", "h": None(자동),
#            "fixed": [면…], "loads": [{"face": 면, "force": N, "dir": [x, y, z]} | {"face": 면, "pressure": MPa}]}
#   면 = 면 태그 이름(「바닥면」 — hutia_tags.auto_face_tags) 또는 face_ref(dict, hutia_model.face_ref).
#   기록 part["fem"] = {"setup": …, "result": {"max_disp", "max_vm", "safety", "h", "n_elem", "n_dof", "mass_g", "time_s", "png", "warnings"}}
import math
import time
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla
from scipy.spatial import cKDTree

# 재질 표 — E(MPa) · ν · 밀도(g/cm³) · 항복 강도(MPa). 플라스틱은 상온 사출품 대표값(카탈로그 기준), 회사 실측이 생기면 여기를 고친다.
MATERIALS = {
    "스테인리스": {"E": 193000.0, "nu": 0.29, "rho": 7.93, "yield": 215.0, "note": "STS304"},
    "알루미늄":   {"E": 69000.0,  "nu": 0.33, "rho": 2.70, "yield": 276.0, "note": "6061-T6"},
    "PP":         {"E": 1500.0,   "nu": 0.42, "rho": 0.905, "yield": 30.0, "note": "호모 PP"},
    "트라이탄":   {"E": 1550.0,   "nu": 0.38, "rho": 1.18, "yield": 44.0, "note": "Eastman Tritan TX1001"},
    "PEI":        {"E": 3580.0,   "nu": 0.36, "rho": 1.27, "yield": 105.0, "note": "울템 1000(SABIC ULTEM 1000) — 스크류 · 스트레이너"},
    "POM":        {"E": 2800.0,   "nu": 0.35, "rho": 1.41, "yield": 65.0, "note": "호모폴리머"},
    "ABS":        {"E": 2300.0,   "nu": 0.35, "rho": 1.05, "yield": 40.0, "note": "범용"},
}

try:  # 공용 재질표(hutia_materials)의 나머지 재질(PPSU · PSU · PEEK · SAN · PCTG · STS316 …)을 보탠다 — 위 값은 그대로 둔다
    import hutia_materials as _HM; _HM.fill(MATERIALS, "fem")
except Exception:
    pass
FALLBACK_ELEM = 15000  # 사면체 격자를 못 만들어 복셀로 풀 때 칸 상한(15,000 칸 ≈ 10초 안팎)
MAX_ELEM = 60000  # 자동 격자가 이보다 많아지면 h 를 키운다(드럼 D110 t3 ≈ 5만 개 · 1분)


# ───────── 요소 강성(단위 정육면체, E=1) ─────────
_CORN = np.array([[2 * i - 1, 2 * j - 1, 2 * k - 1] for k in (0, 1) for j in (0, 1) for i in (0, 1)], float)  # 절점 n = i + 2j + 4k
_GP = np.array([-1, 1]) / math.sqrt(3.0)


def _D(nu):
    c = 1.0 / ((1 + nu) * (1 - 2 * nu))
    D = np.zeros((6, 6))
    D[:3, :3] = nu * c
    np.fill_diagonal(D[:3, :3], (1 - nu) * c)
    D[3, 3] = D[4, 4] = D[5, 5] = 0.5 / (1 + nu)
    return D


def _B(dN):
    """dN: (n, 3) 형상함수의 x · y · z 미분 → B (6, 3n). 변형률 순서 xx yy zz xy yz zx."""
    n = dN.shape[0]
    B = np.zeros((6, 3 * n))
    B[0, 0::3] = dN[:, 0]; B[1, 1::3] = dN[:, 1]; B[2, 2::3] = dN[:, 2]
    B[3, 0::3] = dN[:, 1]; B[3, 1::3] = dN[:, 0]
    B[4, 1::3] = dN[:, 2]; B[4, 2::3] = dN[:, 1]
    B[5, 2::3] = dN[:, 0]; B[5, 0::3] = dN[:, 2]
    return B


def _dN(xi, h=1.0):
    """8절점 형상함수 미분(x 좌표, 칸 한 변 h)."""
    s = _CORN
    d = np.empty((8, 3))
    d[:, 0] = s[:, 0] * (1 + s[:, 1] * xi[1]) * (1 + s[:, 2] * xi[2]) / 8
    d[:, 1] = s[:, 1] * (1 + s[:, 0] * xi[0]) * (1 + s[:, 2] * xi[2]) / 8
    d[:, 2] = s[:, 2] * (1 + s[:, 0] * xi[0]) * (1 + s[:, 1] * xi[1]) / 8
    return d * (2.0 / h)


def _dP(xi, h=1.0):
    """비적합 모드 P_i = 1 - ξ_i² 의 미분(모드 3개 × 방향 3 = 9 자유도)."""
    return np.diag(-2.0 * np.asarray(xi)) * (2.0 / h)


_KCACHE = {}


def element_K(nu, incompatible=True):
    """E=1 · h=1 인 정육면체 K(24×24). 실제 K = E · h · 이것."""
    key = (round(nu, 6), incompatible)
    if key in _KCACHE:
        return _KCACHE[key]
    D = _D(nu)
    Kuu = np.zeros((24, 24)); Kua = np.zeros((24, 9)); Kaa = np.zeros((9, 9))
    detJ = 1.0 / 8.0
    for a in _GP:
        for b in _GP:
            for c in _GP:
                xi = (a, b, c)
                Bu = _B(_dN(xi)); Ba = _B(_dP(xi))
                Kuu += Bu.T @ D @ Bu * detJ
                Kua += Bu.T @ D @ Ba * detJ
                Kaa += Ba.T @ D @ Ba * detJ
    K = Kuu - Kua @ np.linalg.solve(Kaa, Kua.T) if incompatible else Kuu
    K = (K + K.T) / 2
    _KCACHE[key] = K
    return K


# ───────── 복셀 만들기 ─────────
def _shape(solid):
    return solid.val().wrapped if hasattr(solid, "val") else getattr(solid, "wrapped", solid)


def _bbox(solid):
    """형상 그대로의 상자(삼각망 · 공차로 부풀지 않게) → (최소 점, 길이)."""
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    b = Bnd_Box()
    BRepBndLib.AddOptimal_s(_shape(solid), b, False, False)
    x0, y0, z0, x1, y1, z1 = b.Get()
    lo = np.array([x0, y0, z0]); return lo, np.array([x1, y1, z1]) - lo


def auto_h(solid):
    """기본 격자 = 상자 짧은 변의 1/8. 얇은 벽이면 벽 두께(2V/A)의 1/2 이하로, 요소 수가 MAX_ELEM 를 넘으면 키운다."""
    v = solid.val() if hasattr(solid, "val") else solid
    h = float(_bbox(solid)[1].min()) / 8.0
    why = "짧은 변/8"
    V, A = v.Volume(), v.Area()
    t = 2 * V / A if A > 0 else h
    if t / 2 < h:
        h, why = t / 2, f"얇은 벽(평균 두께 {t:.2f})/2"
    if V / h ** 3 > MAX_ELEM:
        h, why = (V / MAX_ELEM) ** (1 / 3), f"요소 {MAX_ELEM:,}개 상한"
    return float(h), why


def _column_hits(solid, o, n, h, jit):
    """칸 기둥(z 방향 광선)마다 입체 겉면 삼각형과 만나는 z 값들 — 삼각망으로 한꺼번에(OCC 광선 교차보다 수십 배 빠름).
    돌려줌 = {(i, j): [z…]}(정렬 안 함). 삼각망 공차 = h/8."""
    shp = _shape(solid)
    v = solid.val() if hasattr(solid, "val") else cq_shape(shp)
    vs, ts = v.tessellate(h / 8.0, 0.5)
    P = np.array([(p.x, p.y, p.z) for p in vs]); T = np.array(ts, np.int64)
    if not len(T):
        return {}
    A, B, C = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    # 삼각형마다 덮는 기둥 번호 범위
    xs = np.stack([A[:, 0], B[:, 0], C[:, 0]], 1); ys = np.stack([A[:, 1], B[:, 1], C[:, 1]], 1)
    cx0 = o[0] + 0.5 * h + jit; cy0 = o[1] + 0.5 * h + 0.71 * jit
    i0 = np.clip(np.ceil((xs.min(1) - cx0) / h).astype(int), 0, n[0]); i1 = np.clip(np.floor((xs.max(1) - cx0) / h).astype(int), -1, n[0] - 1)
    j0 = np.clip(np.ceil((ys.min(1) - cy0) / h).astype(int), 0, n[1]); j1 = np.clip(np.floor((ys.max(1) - cy0) / h).astype(int), -1, n[1] - 1)
    ni, nj = np.maximum(i1 - i0 + 1, 0), np.maximum(j1 - j0 + 1, 0)
    cnt = ni * nj
    keep = cnt > 0
    tid = np.repeat(np.nonzero(keep)[0], cnt[keep])
    if not len(tid):
        return {}
    off = np.arange(len(tid)) - np.repeat(np.cumsum(cnt[keep]) - cnt[keep], cnt[keep])
    ii = i0[tid] + off // nj[tid]; jj = j0[tid] + off % nj[tid]
    x = cx0 + ii * h; y = cy0 + jj * h
    a, b, c = A[tid], B[tid], C[tid]
    d = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
    ok = np.abs(d) > 1e-14
    d = np.where(ok, d, 1.0)
    l1 = ((b[:, 1] - c[:, 1]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (y - c[:, 1])) / d
    l2 = ((c[:, 1] - a[:, 1]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (y - c[:, 1])) / d
    l3 = 1 - l1 - l2
    inside = ok & (l1 >= 0) & (l2 >= 0) & (l3 >= 0)
    z = l1 * a[:, 2] + l2 * b[:, 2] + l3 * c[:, 2]
    out = {}
    for i, j, zz in zip(ii[inside].tolist(), jj[inside].tolist(), z[inside].tolist()):
        out.setdefault((i, j), []).append(zz)
    return out


def cq_shape(shp):
    import cadquery as cq
    return cq.Shape.cast(shp)


def voxelize(solid, h):
    """칸 중심이 입체 안인 칸 = True. z 방향 광선(칸 기둥마다 하나)과 입체 겉면의 교차를 세어 홀짝으로 안팎을 정한다."""
    from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
    from OCP.gp import gp_Lin, gp_Pnt, gp_Dir
    o, L = _bbox(solid)
    n = np.maximum(1, np.ceil(L / h - 1e-6).astype(int))
    o = o - (n * h - L) / 2  # 칸 묶음을 입체 가운데에 맞춘다
    vox = np.zeros(n, bool)
    zc = o[2] + (np.arange(n[2]) + 0.5) * h
    jit = 1.37e-3 * h  # 광선이 모서리 · 꼭짓점을 정확히 지나지 않게 살짝 비킨다
    odd = []
    # 삼각망 광선(빠름)으로 기둥마다 교차 z — 겉면이 곡면이면 삼각망 공차(h/8)만큼 오차, 칸 판정(칸 중심)에는 충분
    hits = _column_hits(solid, o, n, h, jit)
    for (i, j), w in hits.items():
            w = sorted(w)
            w = [a for idx, a in enumerate(w) if idx == 0 or a - w[idx - 1] > 1e-7]  # 이웃 삼각형 경계에서 두 번 잡힌 점
            if len(w) % 2:
                odd.append((i, j))
                continue
            for a, b in zip(w[0::2], w[1::2]):
                vox[i, j, (zc > a) & (zc < b)] = True
    if odd:  # 홀수로 잡힌 기둥만 점마다 안팎 판정
        from OCP.BRepClass3d import BRepClass3d_SolidClassifier
        from OCP.TopAbs import TopAbs_IN
        cl = BRepClass3d_SolidClassifier(_shape(solid))
        for i, j in odd:
            x = o[0] + (i + 0.5) * h; y = o[1] + (j + 0.5) * h
            for k, z in enumerate(zc):
                cl.Perform(gp_Pnt(x, y, z), 1e-7)
                vox[i, j, k] = cl.State() == TopAbs_IN
    return vox, o


def _edge_only(vox):
    """경첩 비율: 모서리로만 붙은 칸 쌍(대각 이웃인데 사이 두 칸이 모두 빔) 수 / 칸 수,
    그리고 면으로 이어진 가장 큰 덩어리 밖의 칸 비율 중 큰 것. 벽보다 굵은 격자에서 크게 뛴다."""
    from scipy.ndimage import label
    v = vox
    hinge = 0
    for a, b in ((0, 1), (1, 2), (0, 2)):
        for sgn in (1, -1):
            sl = [slice(None)] * 3
            A = [slice(None)] * 3; Bq = [slice(None)] * 3; C1 = [slice(None)] * 3; C2 = [slice(None)] * 3
            A[a] = slice(0, -1); Bq[a] = slice(1, None); C1[a] = slice(1, None); C2[a] = slice(0, -1)
            if sgn > 0:
                A[b] = slice(0, -1); Bq[b] = slice(1, None); C1[b] = slice(0, -1); C2[b] = slice(1, None)
            else:
                A[b] = slice(1, None); Bq[b] = slice(0, -1); C1[b] = slice(1, None); C2[b] = slice(0, -1)
            hinge += int((v[tuple(A)] & v[tuple(Bq)] & ~v[tuple(C1)] & ~v[tuple(C2)]).sum())
    lab, n = label(v)  # 3D 기본 = 면 이웃 6개
    out = 1.0 - np.bincount(lab.ravel())[1:].max() / v.sum() if n > 1 else 0.0
    return max(hinge / max(1, int(v.sum())), out)


# ───────── 면 → 절점 ─────────
def _face_samples(face, step):
    """면 위 점(삼각형 중심)과 그 점이 맡는 넓이 · 바깥 법선."""
    verts, tris = face.tessellate(step * 0.25, 0.2)
    P = np.array([[p.x, p.y, p.z] for p in verts]); T = np.array(tris, int)
    pts, areas, nrm = [], [], []
    for t in T:
        a, b, c = P[t]
        cr = np.cross(b - a, c - a); ar = np.linalg.norm(cr) / 2
        if ar < 1e-14:
            continue
        m = max(1, int(math.ceil(math.sqrt(ar) / (step * 0.5))))  # 큰 삼각형은 잘게 나눠 점을 고르게
        for u in range(m):
            for v in range(m - u):
                for flip in ((0,) if v == m - u - 1 else (0, 1)):
                    if flip == 0:
                        q = a + (b - a) * (u + 1 / 3) / m + (c - a) * (v + 1 / 3) / m
                    else:
                        q = a + (b - a) * (u + 2 / 3) / m + (c - a) * (v + 2 / 3) / m
                    pts.append(q); areas.append(ar / (m * m))
                    cq_n = face.normalAt(_vec(q))
                    nrm.append([cq_n.x, cq_n.y, cq_n.z])
    return np.array(pts), np.array(areas), np.array(nrm)


def _vec(q):
    import cadquery as cq
    return cq.Vector(float(q[0]), float(q[1]), float(q[2]))


class Mesh:
    def __init__(self, vox, o, h):
        self.vox, self.o, self.h = vox, np.asarray(o, float), float(h)
        nx, ny, nz = vox.shape
        self.nn = (nx + 1, ny + 1, nz + 1)
        E = np.argwhere(vox)
        off = np.array([[i, j, k] for (i, j, k) in ((_CORN + 1) / 2).astype(int)])
        gid = lambda ijk: ijk[..., 0] + self.nn[0] * (ijk[..., 1] + self.nn[1] * ijk[..., 2])
        full = gid(E[:, None, :] + off[None, :, :])  # (ne, 8) 격자 절점 번호
        used, inv = np.unique(full, return_inverse=True)
        self.conn = inv.reshape(full.shape)  # 쓰는 절점만 0.. 으로 다시 번호
        self.grid_id = used
        ii = used % self.nn[0]; jj = (used // self.nn[0]) % self.nn[1]; kk = used // (self.nn[0] * self.nn[1])
        self.xyz = self.o + self.h * np.stack([ii, jj, kk], 1)
        self.ecen = self.o + self.h * (E + 0.5)
        cnt = np.bincount(self.conn.ravel(), minlength=len(used))
        self.boundary = cnt < 8  # 둘레 절점(쓰는 칸 8개에 다 둘러싸이지 않음)
        self.tree = cKDTree(self.xyz[self.boundary]); self.bidx = np.flatnonzero(self.boundary)

    def face_nodes(self, face):
        pts, areas, nrm = _face_samples(face, self.h)
        d, _ = cKDTree(pts).query(self.xyz[self.bidx])
        sel = self.bidx[d < 0.9 * self.h]
        return sel, pts, areas, nrm


# ───────── 풀기 ─────────
def _components(conn, nnode):
    """절점을 같이 쓰는 요소끼리 한 덩어리."""
    ne = len(conn)
    r = np.repeat(np.arange(ne), 8); c = conn.ravel()
    G = sp.csr_matrix((np.ones(len(r)), (r, c + ne)), shape=(ne + nnode, ne + nnode))
    from scipy.sparse.csgraph import connected_components
    _, lab = connected_components(G, directed=False)
    return lab[:ne]


def _assemble(mesh, Kunit, E):
    ne = len(mesh.conn); ndof = 3 * len(mesh.xyz)
    dofs = (3 * mesh.conn[:, :, None] + np.arange(3)[None, None, :]).reshape(ne, 24)
    Ke = Kunit * E * mesh.h
    K = None
    step = 20000
    for s in range(0, ne, step):
        d = dofs[s:s + step]
        r = np.repeat(d, 24, axis=1).ravel(); c = np.tile(d, (1, 24)).ravel()
        v = np.tile(Ke.ravel(), len(d))
        part = sp.coo_matrix((v, (r, c)), shape=(ndof, ndof)).tocsr()
        K = part if K is None else K + part
    return K, dofs


def von_mises(s):
    sx, sy, sz, txy, tyz, tzx = s.T
    return np.sqrt(0.5 * ((sx - sy) ** 2 + (sy - sz) ** 2 + (sz - sx) ** 2) + 3 * (txy ** 2 + tyz ** 2 + tzx ** 2))


def solve(K, f):
    """K u = f 직접 풀이. K 가 대칭 양의 정부호라 SuperLU 를 대칭 모드(대각 피벗 · A+Aᵀ 최소 차수 순서)로 쓴다
    — 기본 설정(부분 피벗)은 순서가 깨져 수십 배 느리다."""
    lu = spla.splu(K.tocsc(), permc_spec="MMD_AT_PLUS_A", diag_pivot_thresh=0.0, options=dict(SymmetricMode=True))
    return lu.solve(f)


def run(solid, material, fixed, loads, h=None, png=None, title="휴티아 구조 해석", method="tet", **kw):
    """solid(cq 입체) 해석. fixed = [cq Face…], loads = [{"face": cq Face, "force"|"pressure", "dir"}…].
    method="tet"(기본, Netgen 2차 사면체) | "voxel"(빠른 미리보기). h = 격자 크기(tet 은 maxh). 돌려줌 = 결과 dict."""
    _need_volume(solid)
    if method == "voxel":
        return run_voxel(solid, material, fixed, loads, h=h, png=png, title=title, **kw)
    if method != "tet":
        raise ValueError(f"모르는 해석 방법: {method} (tet · voxel)")
    import hutia_fem_tet as TT
    try:
        return TT.run_tet(solid, material, fixed, loads, h=h, png=png, title=title, **kw)
    except RuntimeError as e:
        # 격자 크기를 안 정했는데 자동 사면체 격자가 끝내 안 되면(곡면 삼각형 못 만듦 등) 복셀로라도 푼다 — 경고에 까닭을 남김
        if h or not str(e).startswith("자동 격자 실패"):
            raise
        h_fb, _ = auto_h(solid)  # 사면체에 이미 시간을 썼으니 복셀은 칸 FALLBACK_ELEM 개 안쪽으로(부품당 1분 안)
        V = abs((solid.val() if hasattr(solid, "val") else solid).Volume())
        h_fb = max(h_fb, (V / FALLBACK_ELEM) ** (1 / 3))
        res = run_voxel(solid, material, fixed, loads, h=h_fb, png=png, title=title)
        res.setdefault("warnings", []).insert(0, f"사면체 격자를 못 만들어 복셀로 풀었습니다({e}) — 결과는 미리보기 정도로 보세요")
        res["fallback"] = "voxel"
        return res


def _need_volume(solid):
    """부피가 없는 모양(면만 있는 조각 · 열린 껍데기)은 해석할 수 없다 — 칸 크기가 0 으로 가서 메모리가 터지기 전에 막는다."""
    v = solid.val() if hasattr(solid, "val") else solid
    V = abs(v.Volume())
    if not v.Solids() or V < 1e-6 * max(v.Area(), 1.0):
        raise RuntimeError(f"부피가 없는 모양(면 조각 · 열린 껍데기, 부피 {V:.3g} mm³)이라 해석할 수 없습니다")


def run_voxel(solid, material, fixed, loads, h=None, png=None, title="휴티아 구조 해석", incompatible=True):
    """solid(cq 입체) 해석. fixed = [cq Face…], loads = [{"face": cq Face, "force"|"pressure", "dir"}…]. 돌려줌 = 결과 dict."""
    t0 = time.time()
    mat = MATERIALS[material] if isinstance(material, str) else material
    warn = []
    why = "지정"
    _need_volume(solid)
    if not h:
        h, why = auto_h(solid)
        vox, o = voxelize(solid, h)
        for _ in range(3):  # 자동 격자인데 칸이 모서리로만 이어지면 줄여 다시
            if _edge_only(vox) <= 0.02:
                break
            h, why = h * 0.7, why + " · 모서리 이음 → 0.7배"
            vox, o = voxelize(solid, h)
    else:
        vox, o = voxelize(solid, h)
    if not vox.any():
        raise RuntimeError("격자가 입체보다 커서 요소가 하나도 없습니다 — h 를 줄여 주세요")
    mesh = Mesh(vox, o, h)
    v = solid.val() if hasattr(solid, "val") else solid
    V = v.Volume(); Vv = vox.sum() * h ** 3
    if abs(Vv - V) / V > 0.15:
        warn.append(f"격자 부피가 실제와 {100 * (Vv - V) / V:+.0f}% 다름 — h 를 줄이면 정확해짐")
    tw = 2 * V / v.Area()
    loose = _edge_only(vox)
    if loose > 0.02:  # 칸이 면이 아니라 모서리 · 꼭짓점으로만 이어짐 = 경첩 → 실제보다 수십 배 무르게 나온다
        warn.append(f"결과를 믿을 수 없음 — 격자 {h:.3g} 가 벽(약 {tw:.1f})보다 굵어 칸 {100 * loose:.0f}% 가 모서리로만 이어짐."
                    f" 변위 · 응력이 실제보다 훨씬 크게(무르게) 나옴 → h {tw / 2:.2g} 이하로")
    elif tw < 2 * h:
        warn.append(f"벽 두께(약 {tw:.1f}) 안에 칸이 2개 미만 — 정밀도가 낮음(h {tw / 2:.2g} 이하 권장)")
    # 고정
    fix_nodes = set()
    for f in fixed:
        sel = mesh.face_nodes(f)[0]
        if not len(sel):
            raise RuntimeError("고정 면에 닿는 격자 절점이 없습니다")
        fix_nodes.update(sel.tolist())
    if not fix_nodes:
        raise RuntimeError("고정 면이 없습니다 — 한 면 이상 고정해 주세요")
    # 고정에 닿지 않은 떠 있는 덩어리는 뺀다(강체 운동으로 풀이가 안 됨)
    lab = _components(mesh.conn, len(mesh.xyz))
    fixed_arr = np.array(sorted(fix_nodes))
    node_lab = np.full(len(mesh.xyz), -1); node_lab[mesh.conn.ravel()] = np.repeat(lab, 8)
    good = np.isin(lab, np.unique(node_lab[fixed_arr]))
    if not good.all():
        warn.append(f"고정 면과 이어지지 않은 칸 {int((~good).sum())}개를 뺌")
        vox2 = np.zeros_like(vox); E = np.argwhere(vox)[good]; vox2[tuple(E.T)] = True
        mesh = Mesh(vox2, o, h)
        fix_nodes = set()
        for f in fixed:
            fix_nodes.update(mesh.face_nodes(f)[0].tolist())
        fixed_arr = np.array(sorted(fix_nodes))
    nn = len(mesh.xyz); ndof = 3 * nn
    # 하중: 면을 잘게 나눈 점마다 몫을 가장 가까운 그 면의 절점에 준다
    F = np.zeros(ndof)
    total = np.zeros(3)
    for ld in loads:
        sel, pts, areas, nrm = mesh.face_nodes(ld["face"])
        if not len(sel):
            raise RuntimeError("하중 면에 닿는 격자 절점이 없습니다")
        _, near = cKDTree(mesh.xyz[sel]).query(pts)
        if "pressure" in ld:  # 압력 = 면을 미는 쪽(안쪽 법선)
            f = -float(ld["pressure"]) * nrm * areas[:, None]
        else:
            d = np.asarray(ld.get("dir") or (-(nrm * areas[:, None]).sum(0)), float)
            if np.linalg.norm(d) < 1e-9:
                raise RuntimeError("하중 방향(dir)을 정해 주세요 — 면 법선 평균이 0 입니다(원통 둘레 등)")
            d = d / np.linalg.norm(d)
            f = float(ld["force"]) * (areas / areas.sum())[:, None] * d[None, :]
        for a in range(3):
            np.add.at(F, 3 * sel[near] + a, f[:, a])
        total += f.sum(0)
    Kunit = element_K(mat["nu"], incompatible)
    K, dofs = _assemble(mesh, Kunit, mat["E"])
    fixd = (3 * fixed_arr[:, None] + np.arange(3)).ravel()
    free = np.setdiff1d(np.arange(ndof), fixd)
    U = np.zeros(ndof)
    Kff = K[free][:, free].tocsr()
    t1 = time.time()
    U[free] = solve(Kff, F[free])
    t_solve = time.time() - t1
    # 응력(요소 중심 — 비적합 모드 미분은 중심에서 0 이라 B0 만으로 맞다)
    B0 = _B(_dN((0.0, 0.0, 0.0), mesh.h))
    S = (U[dofs] @ B0.T) @ (_D(mat["nu"]) * mat["E"]).T
    vm = von_mises(S)
    disp = np.linalg.norm(U.reshape(-1, 3), axis=1)
    mx_vm = float(vm.max()); mx_d = float(disp.max())
    res = {
        "material": material if isinstance(material, str) else mat.get("note", "사용자"),
        "E": mat["E"], "nu": mat["nu"], "yield": mat["yield"],
        "h": round(float(h), 4), "h_why": why, "n_elem": int(len(mesh.conn)), "n_node": int(nn), "n_dof": int(len(free)),
        "max_disp": mx_d, "max_disp_at": mesh.xyz[int(disp.argmax())].round(3).tolist(),
        "max_vm": mx_vm, "max_vm_at": mesh.ecen[int(vm.argmax())].round(3).tolist(),
        "vm_p99": float(np.percentile(vm, 99)),
        "safety": float(mat["yield"] / mx_vm) if mx_vm > 0 else float("inf"),
        "mass_g": float(V * mat["rho"] / 1000.0), "vox_vol_err": round(float((Vv - V) / V), 4),  # 무게는 실제 입체 부피로
        "load_total_N": total.round(4).tolist(), "fixed_nodes": int(len(fixed_arr)),
        "time_s": round(time.time() - t0, 2), "solve_s": round(t_solve, 2), "warnings": warn, "method": "voxel",
    }
    if png:
        res["png"] = plot(mesh, U, vm, png, title, res)
    res["_mesh"], res["_U"], res["_vm"] = mesh, U, vm  # 시험 · 화면용(저장 안 함)
    return res


# ───────── 그림 ─────────
_FACES = [((0, 2, 6, 4), (-1, 0, 0)), ((1, 3, 7, 5), (1, 0, 0)), ((0, 1, 5, 4), (0, -1, 0)),
          ((2, 3, 7, 6), (0, 1, 0)), ((0, 1, 3, 2), (0, 0, -1)), ((4, 5, 7, 6), (0, 0, 1))]


def plot(mesh, U, vm, path, title, res, view=(25, -55)):
    """변형 모양(배율 표시) + von Mises 색. 겉에 드러난 칸 면 중 보이는 쪽만 그린다."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    vox = mesh.vox
    E = np.argwhere(vox)
    eidx = -np.ones(vox.shape, int); eidx[tuple(E.T)] = np.arange(len(E))
    pad = np.pad(vox, 1)
    el, az = np.radians(view[0]), np.radians(view[1])
    eye = np.array([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)])
    size = np.ptp(mesh.xyz, 0).max()
    dmax = np.abs(U).max()
    scale = 0.08 * size / dmax if dmax > 0 else 0.0
    P = mesh.xyz + scale * U.reshape(-1, 3)
    polys, cols = [], []
    for loc, nrm in _FACES:
        if np.dot(nrm, eye) <= 0:
            continue
        nb = E + 1 + np.array(nrm)
        exposed = ~pad[nb[:, 0], nb[:, 1], nb[:, 2]]
        for e in np.flatnonzero(exposed):
            polys.append(P[mesh.conn[e, list(loc)]]); cols.append(vm[e])
    fig = plt.figure(figsize=(8, 6.4), dpi=120)
    ax = fig.add_subplot(111, projection="3d")
    cmap = plt.get_cmap("jet"); norm = matplotlib.colors.Normalize(0, max(vm.max(), 1e-12))
    pc = Poly3DCollection(polys, facecolors=cmap(norm(np.array(cols))), edgecolors="none", linewidths=0)
    ax.add_collection3d(pc)
    lo, hi = P.min(0), P.max(0); c = (lo + hi) / 2; r = (hi - lo).max() / 2
    ax.set_xlim(c[0] - r, c[0] + r); ax.set_ylim(c[1] - r, c[1] + r); ax.set_zlim(c[2] - r, c[2] + r)
    ax.view_init(*view); ax.set_box_aspect((1, 1, 1))
    ax.set_xlabel("x"); ax.set_ylabel("y"); ax.set_zlabel("z")
    sm = plt.cm.ScalarMappable(norm=norm, cmap=cmap); sm.set_array([])
    fig.colorbar(sm, ax=ax, shrink=0.6, label="von Mises (MPa)")
    ax.set_title(f"{title}\n{res['material']} · 최대 변위 {res['max_disp']:.4g} mm · 최대 응력 {res['max_vm']:.4g} MPa · "
                 f"안전율 {res['safety']:.2f}\n변형 {scale:.3g}배 확대 · 격자 {res['h']:.3g} mm · 요소 {res['n_elem']:,}", fontsize=9)
    fig.tight_layout()
    fig.savefig(path); plt.close(fig)
    return path


# ───────── 부품 기록과 잇기 ─────────
def _pick_face(part, solid, spec):
    import hutia_model as M
    if isinstance(spec, str):
        import hutia_tags as T
        if spec not in part.get("face_tags", {}):
            T.auto_face_tags(part, solid, M)
        return T.find_face(part, solid, spec, M)
    if isinstance(spec, dict):
        return M.find_face(solid, spec)
    return spec  # 이미 cq Face


def set_setup(part, material=None, fixed=(), loads=(), h=None, method="tet"):
    """part["fem"]["setup"] 에 해석 조건을 적는다(.hutia 에 그대로 저장됨). material 을 안 주면 부품 재질(part["material"])."""
    if material is None:
        material = part.get("material")
    if (material if isinstance(material, str) else None) not in MATERIALS:
        raise KeyError(f"재질 없음: {material} (있는 것: {', '.join(MATERIALS)})")
    if method not in ("tet", "voxel"):
        raise ValueError(f"모르는 해석 방법: {method} (tet · voxel)")
    part["fem"] = {"setup": {"material": material, "h": h, "method": method, "fixed": list(fixed), "loads": [dict(l) for l in loads]}}
    return part["fem"]["setup"]


def run_part(part, solid=None, env=None, png=None, doc=None):
    """part["fem"]["setup"] 대로 풀고 part["fem"]["result"] 에 적는다. solid 가 없으면 hutia_model.rebuild 로 만든다.
    「=D」 같은 파라미터 식은 env → doc(문서 파라미터 표) → 마지막으로 다시 만든 값(part["_ctx"]) 순으로 찾는다."""
    import hutia_model as M
    st = part["fem"]["setup"]
    if env is None and doc is not None:
        env = M.eval_params(doc)[0]
    if env is None:
        env = (part.get("_ctx") or {}).get("env")
    if solid is None:
        solid, errors, _ = M.rebuild(part, env=env)
        if solid is None:
            hint = " — 파라미터(=식)를 쓰는 부품이면 run_part(part, doc=문서) 로 불러 주세요" if not env else ""
            raise RuntimeError(f"입체를 만들지 못했습니다: {errors}{hint}")
    fixed = [_pick_face(part, solid, s) for s in st["fixed"]]
    loads = []
    for l in st["loads"]:
        l2 = dict(l); l2["face"] = _pick_face(part, solid, l["face"]); loads.append(l2)
    res = run(solid, st["material"], fixed, loads, h=st.get("h"), png=png, title=f"휴티아 구조 해석 — {part.get('name', '부품')}",
              method=st.get("method", "tet"))
    part["fem"]["result"] = {k: v for k, v in res.items() if not k.startswith("_")}
    return res


def face_by_normal(solid, n, ext="max"):
    """법선이 n 인 평면 중 맨 끝(ext=max: n 쪽 끝) 면의 face_ref — 태그가 없는 상자 끝면 고를 때."""
    import hutia_model as M
    faces = solid.val().Faces()
    n = np.asarray(n, float)
    cand = [(i, f) for i, f in enumerate(faces) if f.geomType() == "PLANE"
            and np.dot([*f.normalAt(f.Center()).toTuple()], n) > 0.999]
    key = lambda x: np.dot(x[1].Center().toTuple(), n)
    i = (max if ext == "max" else min)(cand, key=key)[0]
    return M.face_ref(solid, i)


# ───────── 해석 탭(화면)용 — 표 · 3D 색 입히기 ─────────
def table(res):
    """결과 표 줄 [(이름, 값, 단위)…] — 화면에 그대로. res = run · run_part 결과 또는 part["fem"]["result"]."""
    sf = res["safety"]
    return [("재질", res["material"], ""), ("최대 변위", round(res["max_disp"], 5), "mm"),
            ("최대 응력(von Mises)", round(res["max_vm"], 4), "MPa"), ("99% 응력", round(res["vm_p99"], 4), "MPa"),
            ("안전율(항복/최대)", round(sf, 2) if sf != float("inf") else "∞", ""), ("무게", round(res["mass_g"], 2), "g"),
            ("격자", res["h"], "mm"), ("요소 수", res["n_elem"], "개"), ("걸린 시간", res["time_s"], "초")]


def surface(res, deform=0.0):
    """겉에 드러난 칸 면(사각형) — VTK 등에 그대로 넣는다. run · run_part 가 돌려준 res(_mesh · _U · _vm 이 있는 것)만 된다.
    deform: 변형 배율(0 = 원래 자리, None = 자동 — 최대 변위가 모델 크기의 8%).
    돌려줌 {"points": (N,3) 부품 자기 좌표, "quads": (M,4) 점 번호, "vm": (M,) 면마다 응력, "disp": (N,) 점 변위 크기,
            "scale": 쓴 배율, "range": (0, 최대 응력)}."""
    mesh, U, vm = res["_mesh"], res["_U"], res["_vm"]
    if getattr(mesh, "kind", "voxel") == "tet":
        import hutia_fem_tet as TT
        return TT.surface(res, deform)
    E = np.argwhere(mesh.vox)
    pad = np.pad(mesh.vox, 1)
    Uv = U.reshape(-1, 3)
    if deform is None:
        dmax = np.abs(Uv).max()
        deform = 0.08 * np.ptp(mesh.xyz, 0).max() / dmax if dmax > 0 else 0.0
    quads, vals = [], []
    for loc, nrm in _FACES:
        nb = E + 1 + np.array(nrm)
        ex = np.flatnonzero(~pad[nb[:, 0], nb[:, 1], nb[:, 2]])
        quads.append(mesh.conn[ex][:, list(loc)]); vals.append(vm[ex])
    q = np.concatenate(quads)
    return {"points": mesh.xyz + deform * Uv, "quads": q, "vm": np.concatenate(vals),
            "disp": np.linalg.norm(Uv, axis=1), "scale": float(deform), "range": (0.0, float(vm.max()))}
