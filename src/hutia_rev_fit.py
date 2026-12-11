"""hutia_rev_fit — 역설계용 곡면 맞춤 · 면 나누기 · 색 지도.

주고받는 모양: pts (N,3) float, tris (M,3) int. 길이 단위는 mm.
모델은 dict 하나다: {'type', 매개변수..., 'rmse', 'mean', 'max', 'n', 'complexity'}.
distance(model, pts) 가 부호 있는 거리(바깥 +)를 준다.

numpy · scipy 만 쓴다. devmap 은 hutia_compare.colormap 이 있으면 그 색을 쓰고,
없으면 안의 jet 색을 쓴다. PNG 는 zlib 로 직접 쓴다(VTK · matplotlib 필요 없음).
"""
import struct
import warnings
import zlib

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial import cKDTree

COMPLEXITY = {"plane": 0, "sphere": 1, "cylinder": 2, "cone": 3, "freeform": 4}


# ---------------------------------------------------------------- 공통

def _unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def _frame(a):
    """축 a 에 수직인 두 단위벡터."""
    a = _unit(a)
    t = np.array([1.0, 0, 0]) if abs(a[0]) < 0.9 else np.array([0, 1.0, 0])
    u = _unit(np.cross(a, t))
    return u, np.cross(a, u)


def estimate_normals(pts, k=16, return_variation=False):
    """이웃 k 개 PCA 법선(부호는 정하지 않음). return_variation 이면 표면 변화량
    λ0/(λ0+λ1+λ2) 도 준다(모서리 · 꺾인 곳에서 커진다)."""
    pts = np.asarray(pts, float)
    k = min(k, len(pts))
    _, idx = cKDTree(pts).query(pts, k=k)
    nb = pts[idx] - pts[idx].mean(axis=1, keepdims=True)
    cov = np.einsum("nki,nkj->nij", nb, nb)
    val, vec = np.linalg.eigh(cov)
    if return_variation:
        return vec[:, :, 0], val[:, 0] / np.maximum(val.sum(1), 1e-30)
    return vec[:, :, 0]


def _stats(model, pts):
    d = distance(model, pts)
    model.update(rmse=float(np.sqrt(np.mean(d ** 2))), mean=float(np.mean(np.abs(d))),
                 max=float(np.max(np.abs(d))), n=int(len(pts)),
                 complexity=COMPLEXITY[model["type"]])
    return model


def distance(model, pts):
    """점에서 맞춘 곡면까지 부호 있는 거리(mm)."""
    pts = np.asarray(pts, float)
    t = model["type"]
    if t == "plane":
        return (pts - model["point"]) @ model["normal"]
    if t == "sphere":
        return np.linalg.norm(pts - model["center"], axis=1) - model["radius"]
    if t == "cylinder":
        v = pts - model["point"]
        return np.linalg.norm(np.cross(v, model["axis"]), axis=1) - model["radius"]
    if t == "cone":
        return _cone_res(model["apex"], model["axis"], np.radians(model["half_angle_deg"]), pts)
    if t == "freeform":
        uvw = (pts - model["origin"]) @ model["frame"].T
        return uvw[:, 2] - model["spline"].ev(uvw[:, 0], uvw[:, 1])
    raise ValueError(t)


# ---------------------------------------------------------------- 기본 곡면

def fit_plane(pts):
    pts = np.asarray(pts, float)
    c = pts.mean(axis=0)
    _, _, vt = np.linalg.svd(pts - c, full_matrices=False)
    return _stats({"type": "plane", "point": c, "normal": vt[2]}, pts)


def fit_sphere(pts):
    pts = np.asarray(pts, float)
    A = np.c_[2 * pts, np.ones(len(pts))]
    sol, *_ = np.linalg.lstsq(A, (pts ** 2).sum(1), rcond=None)
    c0 = sol[:3]
    r0 = np.sqrt(sol[3] + c0 @ c0)
    res = least_squares(lambda p: np.linalg.norm(pts - p[:3], axis=1) - p[3],
                        np.r_[c0, r0], method="lm")
    return _stats({"type": "sphere", "center": res.x[:3], "radius": abs(res.x[3])}, pts)


def _axis_from_normals(normals, pts):
    """회전면의 법선은 축과 같은 각을 이룬다 → 법선 끝점들이 한 평면 위. 그 평면 법선이 축."""
    c = pts.mean(axis=0)
    n = normals * np.sign(np.einsum("ij,ij->i", normals, pts - c))[:, None]  # 바깥쪽으로
    n = n - n.mean(axis=0)
    _, vec = np.linalg.eigh(n.T @ n)
    return vec[:, 0]


def _circle2d(xy):
    A = np.c_[2 * xy, np.ones(len(xy))]
    sol, *_ = np.linalg.lstsq(A, (xy ** 2).sum(1), rcond=None)
    return sol[:2], np.sqrt(sol[2] + sol[:2] @ sol[:2])


def fit_cylinder(pts, normals=None):
    pts = np.asarray(pts, float)
    if normals is None:
        normals = estimate_normals(pts)
    # 원통 법선은 모두 축에 수직 → 법선 모음의 가장 작은 고유벡터가 축(부호와 상관없어 짧은 호에서도 안정)
    a0 = np.linalg.eigh(normals.T @ normals)[1][:, 0]
    u, w = _frame(a0)
    c = pts.mean(axis=0)
    xy = np.c_[(pts - c) @ u, (pts - c) @ w]
    cc, r0 = _circle2d(xy)
    p0 = c + cc[0] * u + cc[1] * w

    def res(p):
        a = _unit(p[3:6])
        return np.linalg.norm(np.cross(pts - p[:3], a), axis=1) - p[6]

    x = least_squares(res, np.r_[p0, a0, r0], method="lm").x
    a = _unit(x[3:6])
    # 축 위의 점은 점군 무게중심 쪽으로 옮겨 둔다
    p = x[:3] + ((c - x[:3]) @ a) * a
    return _stats({"type": "cylinder", "point": p, "axis": a, "radius": abs(x[6])}, pts)


def _cone_res(apex, axis, t, pts):
    v = pts - apex
    h = v @ axis
    rho = np.linalg.norm(v - h[:, None] * axis, axis=1)
    return rho * np.cos(t) - h * np.sin(t)


def fit_cone(pts, normals=None):
    pts = np.asarray(pts, float)
    if normals is None:
        normals = estimate_normals(pts)
    a = _axis_from_normals(normals, pts)
    u, w = _frame(a)
    c = pts.mean(axis=0)
    h = (pts - c) @ a
    xy = np.c_[(pts - c) @ u, (pts - c) @ w]

    def res2(p):  # 중심(2) · 기울기 k · 절편 b
        return np.linalg.norm(xy - p[:2], axis=1) - (p[2] * h + p[3])

    q = least_squares(res2, np.r_[xy.mean(0), 0.0, np.linalg.norm(xy, axis=1).mean()],
                      method="lm").x
    k, b = q[2], q[3]
    if abs(k) < 1e-9:
        raise ValueError("cone: slope ~0 (cylinder-like)")
    cen = c + q[0] * u + q[1] * w
    apex0 = cen + (-b / k) * a  # 반지름이 0 이 되는 높이
    if k < 0:  # 축을 넓어지는 쪽으로
        a = -a
    t0 = np.arctan(abs(k))

    def res(p):
        return _cone_res(p[:3], _unit(p[3:6]), p[6], pts)

    x = least_squares(res, np.r_[apex0, a, t0], method="lm").x
    ax = _unit(x[3:6])
    t = x[6]
    if t < 0:
        ax, t = -ax, -t
    if np.mean((pts - x[:3]) @ ax) < 0:  # 점들이 있는 쪽을 +축으로
        ax = -ax
    return _stats({"type": "cone", "apex": x[:3], "axis": ax,
                   "half_angle_deg": float(np.degrees(t))}, pts)


def fit_freeform(pts, knots=6, k=3):
    """PCA 평면 위 높이 함수 w(u,v) 로 B스플라인 맞춤(바이큐빅 LSQ)."""
    from scipy.interpolate import LSQBivariateSpline
    pts = np.asarray(pts, float)
    o = pts.mean(axis=0)
    _, _, vt = np.linalg.svd(pts - o, full_matrices=False)
    uvw = (pts - o) @ vt.T
    u, v, wv = uvw.T
    tx = np.linspace(u.min(), u.max(), knots + 2)[1:-1]
    ty = np.linspace(v.min(), v.max(), knots + 2)[1:-1]
    with warnings.catch_warnings():  # 빈 칸이 있는 매듭 격자는 최소 노름 해로 둔다
        warnings.simplefilter("ignore")
        sp = LSQBivariateSpline(u, v, wv, tx, ty, kx=k, ky=k)
    m = {"type": "freeform", "origin": o, "frame": vt, "spline": sp,
         "n_coeffs": int(len(sp.get_coeffs()))}
    return _stats(m, pts)


def auto_fit(pts, tol=0.05, normals=None):
    """오차와 복잡도로 고른다. 기본 곡면 중 가장 단순하면서 최선 rmse 의 1.15배(+0.002mm) 안인 것.
    기본 곡면 최선이 tol 을 넘고 freeform 이 더 나으면 freeform. 돌려줌: (모델, 모든 후보)."""
    pts = np.asarray(pts, float)
    if normals is None:
        normals = estimate_normals(pts)
    cands = {}
    for name, f in [("plane", lambda: fit_plane(pts)), ("sphere", lambda: fit_sphere(pts)),
                    ("cylinder", lambda: fit_cylinder(pts, normals)),
                    ("cone", lambda: fit_cone(pts, normals)),
                    ("freeform", lambda: fit_freeform(pts))]:
        try:
            m = f()
            if np.isfinite(m["rmse"]):
                cands[name] = m
        except Exception:  # 맞출 수 없는 종류는 빼고 간다
            pass
    prim = [cands[n] for n in ("plane", "sphere", "cylinder", "cone") if n in cands]
    best = min(m["rmse"] for m in prim)
    lim = max(1.15 * best, best + 0.002)
    pick = next(m for m in prim if m["rmse"] <= lim)
    if best > tol and "freeform" in cands and cands["freeform"]["rmse"] < best:
        pick = cands["freeform"]
    return pick, cands


# ---------------------------------------------------------------- 면 나누기

def tri_normals(pts, tris):
    p = np.asarray(pts, float)[tris]
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    ln = np.linalg.norm(n, axis=1, keepdims=True)
    return n / np.where(ln == 0, 1, ln)


def _tri_adjacency(tris):
    e = np.sort(np.r_[tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]], axis=1)
    owner = np.tile(np.arange(len(tris)), 3)
    key = e[:, 0].astype(np.int64) * (int(tris.max()) + 1) + e[:, 1]
    order = np.argsort(key, kind="stable")
    ks, os_ = key[order], owner[order]
    same = ks[1:] == ks[:-1]
    a, b = os_[:-1][same], os_[1:][same]
    return a, b


def segment(pts, tris=None, angle_deg=20.0, min_size=10, k=12, edge_var=0.02):
    """법선이 이웃끼리 angle_deg 안으로 이어지는 영역으로 나눈다(영역 키우기).
    tris 가 있으면 삼각형마다, 없으면 점마다 번호를 준다. 작은 조각(min_size 미만)과
    점 모드의 모서리 점(표면 변화량 > edge_var)은 -1.
    돌려줌: labels (번호는 큰 영역부터 0,1,2...)."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    pts = np.asarray(pts, float)
    cos_t = np.cos(np.radians(angle_deg))
    if tris is not None:
        tris = np.asarray(tris)
        n = tri_normals(pts, tris)
        a, b = _tri_adjacency(tris)
        ok = np.einsum("ij,ij->i", n[a], n[b]) >= cos_t
        N = len(tris)
    else:
        n, var = estimate_normals(pts, k, return_variation=True)
        _, idx = cKDTree(pts).query(pts, k=k)
        a = np.repeat(np.arange(len(pts)), k - 1)
        b = idx[:, 1:].ravel()
        ok = np.abs(np.einsum("ij,ij->i", n[a], n[b])) >= cos_t  # 점 법선은 부호가 없다
        # 모서리 점(변화량 큼)은 잇지 않는다 — 법선이 섞여 옆면과 뚜껑을 이어 버리기 때문
        edge = var > edge_var
        ok &= ~edge[a] & ~edge[b]
        N = len(pts)
    g = coo_matrix((np.ones(ok.sum()), (a[ok], b[ok])), shape=(N, N))
    _, lab = connected_components(g, directed=False)
    sizes = np.bincount(lab)
    order = np.argsort(-sizes)
    remap = -np.ones(len(sizes), int)
    keep = [c for c in order if sizes[c] >= min_size]
    remap[keep] = np.arange(len(keep))
    return remap[lab]


def region_points(pts, tris, labels, region):
    """삼각형 번호 영역의 꼭짓점들."""
    return np.asarray(pts, float)[np.unique(np.asarray(tris)[labels == region])]


# ---------------------------------------------------------------- 평면 띠 → 원통 합치기

def region_adjacency(tris, labels):
    """삼각형 영역 번호끼리 모서리를 나누는 짝 {(i, j)} (i<j, -1 은 뺀다)."""
    a, b = _tri_adjacency(np.asarray(tris))
    la, lb = labels[a], labels[b]
    m = (la != lb) & (la >= 0) & (lb >= 0)
    return {(int(min(x, y)), int(max(x, y))) for x, y in zip(la[m], lb[m])}


def _region_samples(pts, tris, labels, r, cap=4000, rng=np.random.default_rng(0)):
    """영역 r 의 꼭짓점 + 삼각형 무게중심(가늘고 긴 삼각형이면 꼭짓점만으로는 가운데가 비어서)."""
    t = np.asarray(tris)[labels == r]
    P = np.vstack([pts[np.unique(t)], pts[t].mean(axis=1)])
    return P if len(P) <= cap else P[rng.choice(len(P), cap, replace=False)]


def merge_strips(pts, tris, labels, tol=0.05, hinge_deg=(0.3, 30.0), min_strips=3, axis_deg=3.0, max_radius=500.0, cap=4000):
    """평면으로 갈라진 띠들을 원통 하나로 합친다(CAD 에서 뽑은 STL 의 가늘고 긴 삼각형 띠 대책).
    - 띠 후보: 평면 맞춤 rmse <= tol 인 영역.
    - 이웃 띠 사이 법선 각이 hinge_deg 범위(거의 같은 평면 · 꺾인 모서리는 뺀다)면 이어 본다.
    - 큰 띠부터 키운다: 이웃을 하나씩 넣고, min_strips 개가 넘으면 합친 점들에 원통을 맞춰
      rmse <= tol · 축이 모든 띠 법선과 수직(axis_deg 안) · 반지름 <= max_radius 일 때만 받아들인다.
    돌려줌: (새 labels, {새 번호: 원통 모델}, 보고 [{'label','strips','radius','rmse'}])."""
    pts = np.asarray(pts, float); tris = np.asarray(tris); labels = np.asarray(labels).copy()
    regs = [r for r in np.unique(labels) if r >= 0]
    planes, samples = {}, {}
    for r in regs:
        S = _region_samples(pts, tris, labels, r, cap)   # cap: 띠마다 점 수(박철중 — 속도)
        if len(S) < 3:
            continue
        m = fit_plane(S)
        if m["rmse"] <= tol:
            planes[r], samples[r] = m, S
    lo, hi = np.cos(np.radians(hinge_deg[1])), np.cos(np.radians(hinge_deg[0]))
    nb = {r: set() for r in planes}
    for i, j in region_adjacency(tris, labels):
        if i in planes and j in planes:
            c = abs(planes[i]["normal"] @ planes[j]["normal"])
            if lo <= c <= hi:
                nb[i].add(j); nb[j].add(i)
    size = {r: int((labels == r).sum()) for r in planes}
    used, out_models, report = set(), {}, []
    sin_ax = np.sin(np.radians(axis_deg))
    for seed in sorted(planes, key=lambda r: -size[r]):
        if seed in used or not nb[seed]:
            continue
        group, model = [seed], None
        tried = set()
        while True:   # 넣을 수 있는 이웃이 없을 때까지(못 넣은 띠도 원통이 자라면 다시 본다)
            cand = set().union(*(nb[g] for g in group)) - used - set(group)
            cand = sorted(cand - tried, key=lambda q: -size[q])
            if not cand:
                break
            grew = False
            for r in cand:
                trial = group + [r]
                if len(trial) < min_strips:
                    group, grew = trial, True
                    break
                P = np.vstack([samples[g] for g in trial])
                Nn = np.vstack([np.tile(planes[g]["normal"], (len(samples[g]), 1)) for g in trial])
                try:
                    m = fit_cylinder(P, normals=Nn)   # 띠 평면 법선을 그대로 써서 축을 잡는다(성긴 점의 이웃 법선은 흔들린다)
                except Exception:
                    tried.add(r); continue
                ok = (m["rmse"] <= tol and m["radius"] <= max_radius
                      and all(abs(planes[g]["normal"] @ m["axis"]) <= sin_ax for g in trial))
                if ok:
                    group, model, grew = trial, m, True
                    tried.clear()
                    break
                tried.add(r)
            if not grew:
                break
        if model is None or len(group) < min_strips:
            continue
        new = min(group)
        for g in group:
            labels[labels == g] = new
        used.update(group)
        out_models[new] = (group, model)
    # 이웃한 원통 덩어리끼리 한 원통에 맞으면 합친다(키우는 순서 때문에 한 원통이 둘로 남는 것 막기)
    merged = True
    while merged:
        merged = False
        for i, j in sorted(region_adjacency(tris, labels)):
            if i in out_models and j in out_models:
                gs = out_models[i][0] + out_models[j][0]
                P = np.vstack([samples[g] for g in gs])
                Nn = np.vstack([np.tile(planes[g]["normal"], (len(samples[g]), 1)) for g in gs])
                try:
                    m = fit_cylinder(P, normals=Nn)
                except Exception:
                    continue
                if m["rmse"] <= tol and m["radius"] <= max_radius:
                    labels[labels == j] = i
                    out_models[i] = (gs, m); del out_models[j]
                    merged = True
                    break
    models = {}
    for lab_, (gs, m) in sorted(out_models.items()):
        models[lab_] = _stats(m, np.vstack([samples[g] for g in gs]))
        report.append({"label": int(lab_), "strips": len(gs), "radius": round(float(m["radius"]), 4),
                       "rmse": round(float(models[lab_]["rmse"]), 4)})
    return labels, models, report


# ---------------------------------------------------------------- 색 지도 PNG

_FONT = {
    "A": [" ### ", "#   #", "#   #", "#####", "#   #", "#   #", "#   #"],
    "B": ["#### ", "#   #", "#   #", "#### ", "#   #", "#   #", "#### "],
    "C": [" ####", "#    ", "#    ", "#    ", "#    ", "#    ", " ####"],
    "D": ["#### ", "#   #", "#   #", "#   #", "#   #", "#   #", "#### "],
    "E": ["#####", "#    ", "#    ", "#### ", "#    ", "#    ", "#####"],
    "F": ["#####", "#    ", "#    ", "#### ", "#    ", "#    ", "#    "],
    "G": [" ####", "#    ", "#    ", "#  ##", "#   #", "#   #", " ####"],
    "H": ["#   #", "#   #", "#   #", "#####", "#   #", "#   #", "#   #"],
    "I": [" ### ", "  #  ", "  #  ", "  #  ", "  #  ", "  #  ", " ### "],
    "J": ["  ###", "   # ", "   # ", "   # ", "   # ", "#  # ", " ##  "],
    "K": ["#   #", "#  # ", "# #  ", "##   ", "# #  ", "#  # ", "#   #"],
    "L": ["#    ", "#    ", "#    ", "#    ", "#    ", "#    ", "#####"],
    "M": ["#   #", "## ##", "# # #", "# # #", "#   #", "#   #", "#   #"],
    "N": ["#   #", "##  #", "# # #", "#  ##", "#   #", "#   #", "#   #"],
    "O": [" ### ", "#   #", "#   #", "#   #", "#   #", "#   #", " ### "],
    "P": ["#### ", "#   #", "#   #", "#### ", "#    ", "#    ", "#    "],
    "Q": [" ### ", "#   #", "#   #", "#   #", "# # #", "#  # ", " ## #"],
    "R": ["#### ", "#   #", "#   #", "#### ", "# #  ", "#  # ", "#   #"],
    "S": [" ####", "#    ", "#    ", " ### ", "    #", "    #", "#### "],
    "T": ["#####", "  #  ", "  #  ", "  #  ", "  #  ", "  #  ", "  #  "],
    "U": ["#   #", "#   #", "#   #", "#   #", "#   #", "#   #", " ### "],
    "V": ["#   #", "#   #", "#   #", "#   #", "#   #", " # # ", "  #  "],
    "W": ["#   #", "#   #", "#   #", "# # #", "# # #", "## ##", "#   #"],
    "X": ["#   #", "#   #", " # # ", "  #  ", " # # ", "#   #", "#   #"],
    "Y": ["#   #", "#   #", " # # ", "  #  ", "  #  ", "  #  ", "  #  "],
    "Z": ["#####", "    #", "   # ", "  #  ", " #   ", "#    ", "#####"],
    "0": [" ### ", "#   #", "#  ##", "# # #", "##  #", "#   #", " ### "],
    "1": ["  #  ", " ##  ", "  #  ", "  #  ", "  #  ", "  #  ", " ### "],
    "2": [" ### ", "#   #", "    #", "   # ", "  #  ", " #   ", "#####"],
    "3": ["#####", "   # ", "  #  ", "   # ", "    #", "#   #", " ### "],
    "4": ["   # ", "  ## ", " # # ", "#  # ", "#####", "   # ", "   # "],
    "5": ["#####", "#    ", "#### ", "    #", "    #", "#   #", " ### "],
    "6": ["  ## ", " #   ", "#    ", "#### ", "#   #", "#   #", " ### "],
    "7": ["#####", "    #", "   # ", "  #  ", " #   ", " #   ", " #   "],
    "8": [" ### ", "#   #", "#   #", " ### ", "#   #", "#   #", " ### "],
    "9": [" ### ", "#   #", "#   #", " ####", "    #", "   # ", " ##  "],
    ".": ["     ", "     ", "     ", "     ", "     ", " ##  ", " ##  "],
    "-": ["     ", "     ", "     ", " ### ", "     ", "     ", "     "],
    "+": ["     ", "  #  ", "  #  ", "#####", "  #  ", "  #  ", "     "],
    ":": ["     ", " ##  ", " ##  ", "     ", " ##  ", " ##  ", "     "],
    "=": ["     ", "     ", "#####", "     ", "#####", "     ", "     "],
    "/": ["    #", "    #", "   # ", "  #  ", " #   ", "#    ", "#    "],
    "(": ["   # ", "  #  ", " #   ", " #   ", " #   ", "  #  ", "   # "],
    ")": [" #   ", "  #  ", "   # ", "   # ", "   # ", "  #  ", " #   "],
    " ": ["     "] * 7,
}


def _text(img, x, y, s, scale=2, color=(0, 0, 0)):
    for ch in s.upper():
        g = _FONT.get(ch, _FONT[" "])
        for r, row in enumerate(g):
            for c, bit in enumerate(row):
                if bit == "#":
                    img[y + r * scale:y + (r + 1) * scale, x + c * scale:x + (c + 1) * scale] = color
        x += 6 * scale


def _jet(t):
    t = np.clip(t, 0, 1)
    r = np.clip(1.5 - np.abs(4 * t - 3), 0, 1)
    g = np.clip(1.5 - np.abs(4 * t - 2), 0, 1)
    b = np.clip(1.5 - np.abs(4 * t - 1), 0, 1)
    return (np.stack([r, g, b], -1) * 255).astype(np.uint8)


def _colors(t):
    """hutia_compare.colormap 이 있으면 쓰고(0..1 → RGB), 없거나 모양이 다르면 jet."""
    try:
        from hutia_compare import colormap  # noqa
        c = np.asarray(colormap(t))
        if c.shape == (len(t), 3):
            return (c * 255 if c.max() <= 1.0 else c).astype(np.uint8)
    except Exception:
        pass
    return _jet(t)


def write_png(path, img):
    img = np.ascontiguousarray(img, dtype=np.uint8)
    h, w, _ = img.shape
    raw = b"".join(b"\x00" + img[y].tobytes() for y in range(h))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def _view(az=35, el=25):
    a, e = np.radians(az), np.radians(el)
    Rz = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    Rx = np.array([[1, 0, 0], [0, np.cos(e), -np.sin(e)], [0, np.sin(e), np.cos(e)]])
    return Rx @ Rz


def devmap(pts, model, out_png, tris=None, limit=None, title=None, size=(900, 680), view=(35, 25)):
    """원본과 맞춘 곡면 사이 거리를 색으로 칠한 PNG. limit 없으면 최대 |거리|.
    돌려줌: {'max','mean','rmse','limit','png'}."""
    pts = np.asarray(pts, float)
    d = distance(model, pts)
    lim = float(limit or max(np.abs(d).max(), 1e-9))
    W, H = size
    img = np.full((H, W, 3), 255, np.uint8)
    R = _view(*view)
    q = (pts - pts.mean(0)) @ R.T  # x 오른쪽, z 위, y 깊이
    x, y, z = q[:, 0], q[:, 2], q[:, 1]
    pw, ph = W - 180, H - 140
    s = 0.92 * min(pw / np.ptp(x), ph / np.ptp(y))
    X = (x - x.min()) * s + 30 + (pw - np.ptp(x) * s) / 2
    Y = (y.max() - y) * s + 70 + (ph - np.ptp(y) * s) / 2
    col = _colors((d / lim + 1) / 2).astype(float)
    zbuf = np.full((H, W), np.inf)
    if tris is not None:
        tris = np.asarray(tris)
        light = np.abs((tri_normals(pts, tris) @ R.T)[:, 1])  # 보는 쪽(y) 성분
        for t, sh in zip(tris, 0.55 + 0.45 * light):
            xs, ys, zs = X[t], Y[t], z[t]
            x0, x1 = int(max(xs.min(), 0)), int(min(np.ceil(xs.max()), W - 1))
            y0, y1 = int(max(ys.min(), 0)), int(min(np.ceil(ys.max()), H - 1))
            if x1 < x0 or y1 < y0:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            den = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
            if abs(den) < 1e-12:
                continue
            l0 = ((ys[1] - ys[2]) * (gx - xs[2]) + (xs[2] - xs[1]) * (gy - ys[2])) / den
            l1 = ((ys[2] - ys[0]) * (gx - xs[2]) + (xs[0] - xs[2]) * (gy - ys[2])) / den
            l2 = 1 - l0 - l1
            m = (l0 >= -1e-6) & (l1 >= -1e-6) & (l2 >= -1e-6)
            if not m.any():
                continue
            zz = l0 * zs[0] + l1 * zs[1] + l2 * zs[2]
            sub = zbuf[y0:y1 + 1, x0:x1 + 1]
            m &= zz < sub
            if not m.any():
                continue
            sub[m] = zz[m]
            c = (l0[..., None] * col[t[0]] + l1[..., None] * col[t[1]] + l2[..., None] * col[t[2]]) * sh
            img[y0:y1 + 1, x0:x1 + 1][m] = np.clip(c[m], 0, 255).astype(np.uint8)
    else:
        order = np.argsort(-z)  # 먼 것부터 찍어 가까운 것이 덮는다
        for dx in (0, 1):
            for dy in (0, 1):
                xi = np.clip(X[order].astype(int) + dx, 0, W - 1)
                yi = np.clip(Y[order].astype(int) + dy, 0, H - 1)
                img[yi, xi] = col[order].astype(np.uint8)
    # 색 막대
    bx, by, bh = W - 110, 90, H - 200
    tt = np.linspace(1, 0, bh)
    img[by:by + bh, bx:bx + 28] = _colors(tt)[:, None, :]
    img[by - 1, bx:bx + 28] = img[by + bh, bx:bx + 28] = 0
    img[by:by + bh, bx - 1] = img[by:by + bh, bx + 28] = 0
    for v, yy in ((lim, by), (0.0, by + bh // 2), (-lim, by + bh)):
        _text(img, bx + 34, yy - 7, f"{v:+.3f}", 2)
    _text(img, bx - 6, by - 30, "DEV MM", 2)
    stats = {"max": float(np.abs(d).max()), "mean": float(np.abs(d).mean()),
             "rmse": float(np.sqrt((d ** 2).mean())), "limit": lim, "png": out_png}
    _text(img, 20, 16, title or f"DEVIATION MAP  TYPE: {model['type']}", 3)
    _text(img, 20, H - 40, f"MAX {stats['max']:.4f}  MEAN {stats['mean']:.4f}  RMS {stats['rmse']:.4f} MM"
          f"  N={len(pts)}", 2)
    write_png(out_png, img)
    return stats
