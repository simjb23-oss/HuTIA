# 휴티아 역설계(카티아 DSE · QSR 비슷) — 박철중 2026-12-11(곽두팔 msg_0f698c0d)
# 점군 · STL 정리(잡음 · 떠다니는 조각 빼기, 구멍 메우기, 줄이기) → 단면 곡선 뽑기(선 · 호 · 원 → hutia_sketch.Sketch)
# → 곡면 맞춤(평면 · 원통 · 구 · 원뿔 · 자유곡면, 자동 고르기 + 조각 나누기) → 원본과의 거리 색 지도.
# hutia_reverse.py(AI 다시 만들기)와 따로 — 그쪽은 STEP 원본을 피처 트리로, 이쪽은 스캔 · STL 을 곡면으로.
import math, struct
import numpy as np

TOL = 0.05          # 맞춤 합격(제곱평균 mm)
KINDS = ("plane", "cylinder", "sphere", "cone", "freeform")   # 쉬운 것부터 — 합격한 것 중 앞의 것을 고른다


# ───────── STL 읽기 · 쓰기(VTK IO 모듈 없이 — exe 에 안 넣은 모듈) ─────────
def read_stl(path):
    """STL(이진 · 글) → (점 N×3, 삼각형 M×3). 같은 자리 점은 하나로 붙인다."""
    raw = open(path, "rb").read()
    tri = None
    if len(raw) >= 84:
        n = struct.unpack("<I", raw[80:84])[0]
        if 84 + 50 * n == len(raw):
            a = np.frombuffer(raw[84:], dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("x", "<u2")]), count=n)
            tri = a["v"].astype(float)
    if tri is None:
        v = [list(map(float, l.split()[1:4])) for l in raw.decode("utf-8", "ignore").splitlines() if l.strip().startswith("vertex")]
        tri = np.array(v, float).reshape(-1, 3, 3)
    return weld(tri.reshape(-1, 3), np.arange(len(tri) * 3).reshape(-1, 3))


def write_stl(path, pts, tris):
    T = pts[tris]
    nrm = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-30)
    a = np.zeros(len(T), dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("x", "<u2")]))
    a["n"], a["v"] = nrm, T
    with open(path, "wb") as f:
        f.write(b"HuTIA reverse STL".ljust(80, b" ")); f.write(struct.pack("<I", len(T))); f.write(a.tobytes())
    return path


def weld(pts, tris, tol=1e-6):
    q = np.round(pts / tol).astype(np.int64)
    _, first, inv = np.unique(q, axis=0, return_index=True, return_inverse=True)
    t = inv.ravel()[tris]
    t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])]
    return pts[first], t


def mesh_of(shape, tol=0.05, ang=0.2):
    import hutia_thickness as TH
    p, t, _ = TH.mesh_of(shape, tol, ang)
    return weld(p, t, 1e-5)


# ───────── 기본 계산 ─────────
def tri_normals(pts, tris):
    n = np.cross(pts[tris[:, 1]] - pts[tris[:, 0]], pts[tris[:, 2]] - pts[tris[:, 0]])
    return n  # 길이 = 넓이 × 2


def vertex_normals(pts, tris):
    n = tri_normals(pts, tris); vn = np.zeros_like(pts)
    for k in range(3):
        np.add.at(vn, tris[:, k], n)
    return vn / np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-30)


def _edges(tris):
    e = np.vstack([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
    f = np.tile(np.arange(len(tris)), 3)
    return e, f


def boundary_loops(tris):
    """열린 가장자리(한 삼각형에만 붙은 변)를 이어 고리 목록으로 — 구멍 수 세기 · 메우기에 쓴다."""
    e, _ = _edges(tris)
    key = np.sort(e, axis=1)
    _, inv, cnt = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    b = e[cnt[inv.ravel()] == 1]
    nxt = {}
    for a, c in b:
        nxt.setdefault(int(a), []).append(int(c))
    loops, used = [], set()
    for s in list(nxt):
        if s in used:
            continue
        L, v = [], s
        while v not in used and v in nxt:
            used.add(v); L.append(v)
            v = nxt[v].pop() if len(nxt[v]) > 1 else nxt[v][0]
        if len(L) >= 3:
            loops.append(L)
    return loops


def components(tris, n_pts):
    """삼각형 → 이어진 덩어리 번호(점을 나눠 가지면 한 덩어리)."""
    par = np.arange(n_pts)

    def find(x):
        while par[x] != x:
            par[x] = par[par[x]]; x = par[x]
        return x
    for a, b, c in tris:
        ra, rb, rc = find(a), find(b), find(c)
        par[rb] = ra; par[find(rc)] = ra
    root = np.array([find(t[0]) for t in tris])
    _, lab = np.unique(root, return_inverse=True)
    return lab


def compact(pts, tris):
    used = np.unique(tris)
    m = -np.ones(len(pts), int); m[used] = np.arange(len(used))
    return pts[used], m[tris]


# ───────── 1. 점군 · STL 정리 ─────────
def cloud_denoise(P, k=8, nsig=2.5):
    """점군 통계 이상점 빼기: 이웃 k 개 평균 거리가 전체 평균 + nsig·표준편차보다 멀면 뺀다. → (남은 점, 뺀 수)"""
    from scipy.spatial import cKDTree
    d, _ = cKDTree(P).query(P, k + 1)
    m = d[:, 1:].mean(1)
    keep = m <= m.mean() + nsig * m.std()
    return P[keep], int((~keep).sum())


def cloud_decimate(P, cell):
    """점군 줄이기: cell 크기 격자 칸마다 가운데에 가장 가까운 점 하나."""
    q = np.floor(P / cell).astype(np.int64)
    _, inv = np.unique(q, axis=0, return_inverse=True); inv = inv.ravel()
    ctr = (q + 0.5) * cell
    d = np.linalg.norm(P - ctr, axis=1)
    o = np.lexsort((d, inv))
    first = o[np.r_[True, inv[o][1:] != inv[o][:-1]]]
    return P[np.sort(first)]


def remove_islands(pts, tris, min_frac=0.01):
    """떠다니는 작은 조각(스캔 잡음) 빼기 — 삼각형 수가 가장 큰 덩어리의 min_frac 보다 작은 덩어리."""
    lab = components(tris, len(pts))
    cnt = np.bincount(lab)
    keep = cnt[lab] >= max(cnt.max() * min_frac, 1)
    p, t = compact(pts, tris[keep])
    return p, t, int((cnt < max(cnt.max() * min_frac, 1)).sum())


def fill_holes(pts, tris, max_edges=400):
    """구멍 메우기: 열린 고리마다 가운데 점을 넣고 부채꼴로 막은 뒤, 가운데 점을 고리 이웃 평면에 맞춰 둔다.
    고리 변이 max_edges 보다 많으면(바깥 테두리 등) 두지 않는다. → (점, 삼각형, 메운 수)"""
    loops = [L for L in boundary_loops(tris) if len(L) <= max_edges]
    P, T = [pts], [tris]
    n = len(pts)
    vn = vertex_normals(pts, tris)
    for L in loops:
        R = pts[L]
        c = R.mean(0)
        # 고리를 잘게: 가운데로 한 겹 더(고리 점과 가운데의 중간) — 큰 구멍도 삼각형이 길쭉하지 않게
        ring2 = (R + c) / 2
        nm = vn[L].mean(0); nm /= max(np.linalg.norm(nm), 1e-12)
        base = n
        P += [ring2, c[None]]
        k = len(L); ci = base + k
        # 고리는 열린 변 방향(이웃 삼각형 감김과 반대)으로 막아야 바깥이 같다
        for i in range(k):
            a, b = L[i], L[(i + 1) % k]
            a2, b2 = base + i, base + (i + 1) % k
            T.append(np.array([[b, a, a2], [b, a2, b2], [b2, a2, ci]]))
        n += k + 1
    if not loops:
        return pts, tris, 0
    return np.vstack(P), np.vstack(T), len(loops)


def smooth(pts, tris, iters=10, lam=0.5, mu=-0.53, feature_deg=None, fixed=None):
    """잡음 빼기(Taubin: 줄지 않는 다듬기). fixed 점은 그대로."""
    e = np.vstack([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
    e = np.vstack([e, e[:, ::-1]])
    deg = np.bincount(e[:, 0], minlength=len(pts)).astype(float)
    P = pts.copy()
    for _ in range(iters):
        for f in (lam, mu):
            s = np.zeros_like(P); np.add.at(s, e[:, 0], P[e[:, 1]])
            L = s / np.maximum(deg, 1)[:, None] - P
            if fixed is not None:
                L[fixed] = 0
            P = P + f * L
    return P


def denoise_mesh(pts, tris, h=None, iters=8, spread=8):
    """잡음 빼기(모서리 지키기): 점마다 이웃 면 법선으로 평면을 맞춰 그 평면에 끌어 놓는다(법선 다듬기 →
    점 옮기기, bilateral). 모서리는 이웃 법선이 달라 평면이 갈리므로 깎이지 않는다."""
    P = pts.copy()
    a, b = _face_pairs(tris)
    for _ in range(iters):
        fn = tri_normals(P, tris); A = np.linalg.norm(fn, axis=1); fn = fn / np.maximum(A, 1e-30)[:, None]
        C = P[tris].mean(1)
        # 면 법선 다듬기: 변을 나눈 이웃 면 중 법선이 30° 안인 것만 넓이 가중 평균(여러 번 = 넓게)
        nf = fn.copy()
        for _k in range(spread):
            ok = (fn[a] * fn[b]).sum(1) > 0.866
            s = nf * A[:, None]
            np.add.at(s, a[ok], nf[b[ok]] * A[b[ok], None]); np.add.at(s, b[ok], nf[a[ok]] * A[a[ok], None])
            nf = s / np.maximum(np.linalg.norm(s, axis=1, keepdims=True), 1e-30)
        # 점 옮기기: 이웃 면 평면들까지의 평균 이동
        mv = np.zeros_like(P); cnt = np.zeros(len(P))
        for k in range(3):
            v = tris[:, k]
            d = ((C - P[v]) * nf).sum(1)
            np.add.at(mv, v, nf * d[:, None]); np.add.at(cnt, v, 1)
        P = P + mv / np.maximum(cnt, 1)[:, None]
    return P


def decimate(pts, tris, keep=0.5):
    """삼각형 줄이기(VTK 4차 오차 — 모양을 지키며 keep 비율만 남김)."""
    import hutia_thickness as TH
    from vtkmodules.vtkFiltersCore import vtkQuadricDecimation
    from vtkmodules.util.numpy_support import vtk_to_numpy
    d = vtkQuadricDecimation(); d.SetInputData(TH._polydata(pts, tris)); d.SetTargetReduction(1 - keep); d.Update()
    o = d.GetOutput()
    p = vtk_to_numpy(o.GetPoints().GetData()).astype(float)
    t = vtk_to_numpy(o.GetPolys().GetConnectivityArray()).reshape(-1, 3).astype(int)
    return p, t


def surface_samples(pts, tris, n, seed=0):
    """면 위에 넓이 비례로 고르게 뽑은 점 n 개(가는 삼각형에 점이 몰리지 않게). → (점, 삼각형 번호)"""
    rng = np.random.default_rng(seed)
    A = np.linalg.norm(tri_normals(pts, tris), axis=1)
    T = rng.choice(len(tris), n, p=A / A.sum())
    r1, r2 = rng.random(n), rng.random(n); f = r1 + r2 > 1
    r1[f], r2[f] = 1 - r1[f], 1 - r2[f]
    a, b, c = pts[tris[T, 0]], pts[tris[T, 1]], pts[tris[T, 2]]
    return a + r1[:, None] * (b - a) + r2[:, None] * (c - a), T


def cloud_normals(P, k=24, orient=None):
    """점마다 이웃 k 개 PCA 법선(가장 작은 고유벡터). orient(점마다 대략 방향)가 있으면 그쪽으로 부호를 맞춘다."""
    from scipy.spatial import cKDTree
    _, I = cKDTree(P).query(P, k=k, workers=-1)
    Q = P[I] - P[I].mean(1, keepdims=True)
    _, V = np.linalg.eigh(np.einsum("nki,nkj->nij", Q, Q))
    N = V[:, :, 0]
    if orient is not None:
        o = orient[I].sum(1)          # 이웃 방향 합(넓이 비례로 뽑은 점이라 가는 삼각형의 흔들림이 묻힌다)
        N *= np.where((N * o).sum(1) < 0, -1.0, 1.0)[:, None]
    return N


def project_to(pts, tris, Q):
    """점 Q 를 메시(pts, tris) 위 가장 가까운 점으로 옮긴다(VTK 셀 찾기)."""
    import hutia_thickness as TH
    from vtkmodules.vtkCommonDataModel import vtkStaticCellLocator
    from vtkmodules.vtkCommonCore import reference
    loc = vtkStaticCellLocator(); loc.SetDataSet(TH._polydata(pts, tris)); loc.BuildLocator()
    out = np.empty_like(Q); cp = [0.0, 0.0, 0.0]; c, sid, d2 = reference(0), reference(0), reference(0.0)
    for i, q in enumerate(Q):
        loc.FindClosestPoint(q.tolist(), cp, c, sid, d2); out[i] = cp
    return out


def remesh(pts, tris, h=0.4, k=24, seed=0, project=True, log=None):
    """고른 메시로 다시 짜기: 면 위 고른 점 + PCA 법선 → 격자(간격 h)에 부호 거리(가까운 점의 접평면까지) →
    등면(Flying Edges) → 짧은 변 붙이기. CAD STL 의 가는 삼각형(폭 0.01mm)과 잡음에도 삼각형 크기가 h 안팎으로 고르다.
    모서리는 h/2 안쪽으로 둥글어진다. → (점, 삼각형)"""
    from scipy.spatial import cKDTree
    import hutia_vtk as vtk
    from vtkmodules.vtkFiltersCore import vtkFlyingEdges3D
    from vtkmodules.util.numpy_support import numpy_to_vtk, vtk_to_numpy
    fn = tri_normals(pts, tris); fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-30)
    area = 0.5 * np.linalg.norm(tri_normals(pts, tris), axis=1).sum()
    S, T = surface_samples(pts, tris, int(min(2.5e6, max(2e4, area / (h / 2.5) ** 2))), seed)
    ix = np.unique(np.floor(S / (h / 2.5)).astype(np.int64), axis=0, return_index=True)[1]   # 칸마다 한 점 — 고른 간격
    S = S[ix]
    N = cloud_normals(S, k, fn[T[ix]])
    lo = pts.min(0) - 2 * h; hi = pts.max(0) + 2 * h
    dims = np.ceil((hi - lo) / h).astype(int) + 1
    g = np.stack(np.meshgrid(*[lo[i] + h * np.arange(dims[i]) for i in range(3)], indexing="ij"), -1).reshape(-1, 3)
    d, j = cKDTree(S).query(g, workers=-1)
    s = ((g - S[j]) * N[j]).sum(1)
    far = d > 1.5 * h                       # 멀리서는 접평면 거리가 틀리므로 부호만 쓴다
    s[far] = np.sign(s[far]) * d[far]
    img = vtk.vtkImageData(); img.SetDimensions(*[int(x) for x in dims]); img.SetSpacing(h, h, h); img.SetOrigin(*lo)
    img.GetPointData().SetScalars(numpy_to_vtk(np.ascontiguousarray(s.reshape(dims).transpose(2, 1, 0).ravel()), deep=True))
    fe = vtkFlyingEdges3D(); fe.SetInputData(img); fe.SetValue(0, 0.0); fe.ComputeNormalsOff(); fe.Update()
    o = fe.GetOutput()
    p2 = vtk_to_numpy(o.GetPoints().GetData()).astype(float)
    t2 = vtk_to_numpy(o.GetPolys().GetConnectivityArray()).reshape(-1, 3).astype(int)
    # 등면의 아주 짧은 변(격자 모서리 가까이 지나는 곳) 붙이기 → 바늘 삼각형 없애기
    p2, t2 = weld(p2, t2, 0.15 * h)
    t2 = t2[(t2[:, 0] != t2[:, 1]) & (t2[:, 1] != t2[:, 2]) & (t2[:, 2] != t2[:, 0])]
    p2, t2 = compact(p2, t2)
    a_, b_, c_ = p2[t2[:, 0]], p2[t2[:, 1]], p2[t2[:, 2]]
    if (a_ * np.cross(b_, c_)).sum() < 0:      # 등면은 안쪽을 보고 나온다 → 바깥 법선으로 돌림
        t2 = t2[:, ::-1].copy()
    if project:      # 등면 점을 원래 면 위로(모서리 · 잔 톱니가 h 보다 덜 뭉개지게, 거리장 치우침도 없앰)
        q = project_to(pts, tris, p2); mv = np.linalg.norm(q - p2, axis=1) <= 0.3 * h   # 멀리 뛰는 점(얇은 곳 맞은편)은 두기
        p2[mv] = q[mv]
    if log:
        log(f"다시 짜기(h={h}): 삼각형 {len(tris)} → {len(t2)} · 점 {len(S)}개로 법선")
    return p2, t2


def clean(pts, tris, island=0.01, holes=400, denoise=8, keep=None, remesh_h=None, log=None):
    """정리 한 번에: 떠다니는 조각 빼기 → 구멍 메우기 → (remesh_h 면) 고른 메시로 다시 짜기 → 잡음 빼기 → (keep 이면) 줄이기.
    → (점, 삼각형, 보고)"""
    rep = {"tris_in": len(tris)}
    p, t, rep["islands"] = remove_islands(pts, tris, island)
    rep["holes_in"] = len([L for L in boundary_loops(t) if len(L) <= holes])
    p, t, rep["filled"] = fill_holes(p, t, holes)
    if remesh_h:
        p, t = remesh(p, t, remesh_h, log=log)
        p, t, _ = remove_islands(p, t, island)     # 등면이 멀리 만든 작은 덩어리
    if denoise:
        p = denoise_mesh(p, t, iters=denoise)
    if keep:
        p, t = decimate(p, t, keep)
    rep["holes_out"] = len([L for L in boundary_loops(t) if len(L) <= holes])
    rep["tris_out"] = len(t)
    if log:
        log(clean_text(rep))
    return p, t, rep


def clean_text(r):
    return (f"정리: 삼각형 {r['tris_in']} → {r['tris_out']} · 떠다니는 조각 {r['islands']}개 뺌 · "
            f"구멍 {r['holes_in']}개 중 {r['filled']}개 메움(남은 구멍 {r['holes_out']})")


# ───────── 2. 단면 곡선 뽑기 ─────────
def section(pts, tris, origin, normal):
    """평면으로 자르기 → 3D 꺾은선 목록(닫힌 것은 첫 점 = 끝 점 아님, closed 표시)."""
    import hutia_thickness as TH
    from vtkmodules.vtkCommonDataModel import vtkPlane
    from vtkmodules.vtkFiltersCore import vtkCutter, vtkStripper
    from vtkmodules.util.numpy_support import vtk_to_numpy
    pl = vtkPlane(); pl.SetOrigin(*map(float, origin)); pl.SetNormal(*map(float, normal))
    cu = vtkCutter(); cu.SetCutFunction(pl); cu.SetInputData(TH._polydata(pts, tris)); cu.Update()
    st = vtkStripper(); st.SetInputConnection(cu.GetOutputPort()); st.JoinContiguousSegmentsOn(); st.Update()
    o = st.GetOutput()
    if o.GetNumberOfPoints() == 0:
        return []
    X = vtk_to_numpy(o.GetPoints().GetData()).astype(float)
    out, lines = [], o.GetLines(); lines.InitTraversal()
    from vtkmodules.vtkCommonCore import vtkIdList
    ids = vtkIdList()
    while lines.GetNextCell(ids):
        idx = [ids.GetId(i) for i in range(ids.GetNumberOfIds())]
        closed = len(idx) > 3 and idx[0] == idx[-1]
        if closed:
            idx = idx[:-1]
        Q = X[idx]
        if len(Q) >= 2:
            out.append((Q, closed))
    return out


def plane_frame(origin, normal):
    n = np.asarray(normal, float); n /= np.linalg.norm(n)
    a = np.array([1.0, 0, 0]) if abs(n[0]) < 0.9 else np.array([0, 1.0, 0])
    u = np.cross(n, a); u /= np.linalg.norm(u); v = np.cross(n, u)
    return np.asarray(origin, float), u, v, n


def to_2d(Q, frame):
    o, u, v, _ = frame
    return np.c_[(Q - o) @ u, (Q - o) @ v]


def circle_fit2(P):
    """2D 원 맞춤(대수) → (cx, cy, r, 제곱평균 오차)."""
    A = np.c_[2 * P, np.ones(len(P))]; b = (P ** 2).sum(1)
    s, *_ = np.linalg.lstsq(A, b, rcond=None)
    c = s[:2]; r = math.sqrt(max(s[2] + c @ c, 0))
    e = np.linalg.norm(P - c, axis=1) - r
    return c[0], c[1], r, float(np.sqrt((e ** 2).mean()))


def _line_err(P):
    c = P.mean(0); _, _, vt = np.linalg.svd(P - c, full_matrices=False)
    d = (P - c) @ vt[1]
    return float(np.abs(d).max())


def _arc_ok(P, tol, rmax):
    if len(P) < 4:
        return None
    cx, cy, r, _ = circle_fit2(P)
    if r > rmax or r < 1e-3:
        return None
    e = np.abs(np.linalg.norm(P - (cx, cy), axis=1) - r).max()
    if e > tol:
        return None
    a = np.unwrap(np.arctan2(P[:, 1] - cy, P[:, 0] - cx))
    sweep = a[-1] - a[0]
    if abs(sweep) < math.radians(8) or abs(sweep) > math.radians(350) or np.any(np.diff(a) * np.sign(sweep) < -1e-9):
        return None
    return (cx, cy, r, sweep)


def _densify(P, closed, step):
    """꺾은선 변을 step 간격으로 촘촘히 — 점 사이에서 호가 멋대로 부푸는 것을 막는다(호 검사는 점에서만 하므로)."""
    Q = np.vstack([P, P[:1]]) if closed else P
    out = []
    for a, b in zip(Q[:-1], Q[1:]):
        n = max(1, int(np.ceil(np.linalg.norm(b - a) / step)))
        out.append(a + np.outer(np.arange(n) / n, b - a))
    out.append(Q[-1:])
    R = np.vstack(out)
    return R[:-1] if closed else R


def recognize(P, closed=True, tol=0.05, rmax=500.0, step=0.25):
    """2D 꺾은선 → 선 · 호 · 원 목록. 원 한 바퀴면 원 하나. 아니면 가장 긴 선 · 호를 앞에서부터 욕심껏 붙인다.
    항목: ("line", p0, p1) · ("arc", (cx,cy), r, p0, p1, sweep) · ("circle", (cx,cy), r)"""
    P = _densify(np.asarray(P, float), closed, step)
    if closed and len(P) >= 8:
        cx, cy, r, rms = circle_fit2(P)
        if np.abs(np.linalg.norm(P - (cx, cy), axis=1) - r).max() <= tol and r <= rmax:
            return [("circle", (cx, cy), r)]
    if closed:  # 가장 많이 꺾인 점에서 시작해야 호가 둘로 갈리지 않는다
        d1 = P - np.roll(P, 1, 0); d2 = np.roll(P, -1, 0) - P
        ang = np.abs(np.arctan2(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0], (d1 * d2).sum(1)))
        s = int(np.argmax(ang)); P = np.vstack([np.roll(P, -s, 0), np.roll(P, -s, 0)[:1]])
    out, i, n = [], 0, len(P)
    while i < n - 1:
        jl = i + 1
        while jl + 1 < n and _line_err(P[i:jl + 2]) <= tol:
            jl += 1
        ja, best = i, None
        lo = i + 3
        j = lo
        while j < n:
            a = _arc_ok(P[i:j + 1], tol, rmax)
            if a is None:
                if best is not None and j - ja > 12:   # 맞던 호가 12점 넘게 안 맞으면 그만(촘촘한 점 한두 개 흔들림은 넘김)
                    break
            else:
                ja, best = j, a
            j += 1
        if best is not None and ja > jl:
            cx, cy, r, sw = best
            out.append(("arc", (cx, cy), r, tuple(P[i]), tuple(P[ja]), sw)); i = ja
        else:
            out.append(("line", tuple(P[i]), tuple(P[jl]))); i = jl
    return _refit_arcs(_merge_arcs(_merge_lines(out, tol), tol, closed), P, tol)


def _refit_arcs(ents, P, tol):
    """합친 호는 그 호 위의 점 전부로 반지름 · 중심을 다시 맞춘다(끝점은 그대로 — 이웃 선과 이어진 채)."""
    out = []
    for e in ents:
        if e[0] != "arc":
            out.append(e); continue
        (cx, cy), r, p0, p1, sw = e[1], e[2], e[3], e[4], e[5]
        a = np.arctan2(P[:, 1] - cy, P[:, 0] - cx); a0 = math.atan2(p0[1] - cy, p0[0] - cx)
        rel = np.mod((a - a0) * np.sign(sw), 2 * math.pi)
        on = (rel <= abs(sw) + 1e-9) & (np.abs(np.linalg.norm(P - (cx, cy), axis=1) - r) <= 3 * tol)
        if on.sum() >= 5:
            cx, cy, r, _ = circle_fit2(P[on])
        out.append(("arc", (cx, cy), r, p0, p1, sw))
    return out


def _same_circle(a, b, tol):
    return a[0] == b[0] == "arc" and np.hypot(a[1][0] - b[1][0], a[1][1] - b[1][1]) <= 4 * tol and abs(a[2] - b[2]) <= 4 * tol         and np.sign(a[5]) == np.sign(b[5])


def _merge_arcs(ents, tol, closed):
    """같은 원의 이웃 호는 하나로(닫힌 고리는 끝 · 처음도) — 시작점이 호 가운데 떨어져도 둘로 안 갈리게."""
    def join(a, b):
        w = (abs(a[5]) + abs(b[5]))
        c = ((a[1][0] * abs(a[5]) + b[1][0] * abs(b[5])) / w, (a[1][1] * abs(a[5]) + b[1][1] * abs(b[5])) / w)
        r = (a[2] * abs(a[5]) + b[2] * abs(b[5])) / w
        return ("arc", c, r, a[3], b[4], a[5] + b[5])
    out = []
    for e in ents:
        if out and _same_circle(out[-1], e, tol):
            out[-1] = join(out[-1], e)
        else:
            out.append(e)
    if closed and len(out) > 2 and _same_circle(out[-1], out[0], tol):
        out[0] = join(out[-1], out[0]); out.pop()
    return out


def _merge_lines(ents, tol):
    out = []
    for e in ents:
        if out and e[0] == "line" and out[-1][0] == "line":
            a, b, c = np.array(out[-1][1]), np.array(out[-1][2]), np.array(e[2])
            d = c - a
            if np.linalg.norm(d) > 1e-9 and abs(np.cross(d, b - a)) / np.linalg.norm(d) <= tol:
                out[-1] = ("line", tuple(a), tuple(c)); continue
        out.append(e)
    return out


def to_sketch(ents_list, sk=None):
    """인식한 선 · 호 · 원 → hutia_sketch.Sketch(이웃 끝점은 같은 점 — 끌면 같이 움직인다)."""
    import hutia_sketch as S
    sk = sk or S.Sketch()
    for ents in ents_list:
        first = prev = None
        for k, e in enumerate(ents):
            if e[0] == "circle":
                sk.circle(e[1][0], e[1][1], e[2]); continue
            p0, p1 = (e[1], e[2]) if e[0] == "line" else (e[3], e[4])
            a = prev if prev is not None else sk.point(*p0)
            if first is None:
                first = a
            last = (k == len(ents) - 1) and np.allclose(p1, sk.pts[first], atol=1e-6)
            b = first if last else sk.point(*p1)
            if e[0] == "line":
                sk.line_pts(a, b)
            else:
                c = sk.point(*e[1]); sk.circles.append([c, float(e[2])])
                sk.arcs.append([c, a, b] if e[5] > 0 else [c, b, a])   # 반시계로
            prev = b
    return sk


def main_axis(pts, tris):
    """돌림 축 찾기: 축에 수직한 법선(옆벽)이 여러 방향으로 고르게 퍼질수록(원통 · 구멍) 그 축.
    후보 = X · Y · Z · 점 주축 · 법선 공분산 고유벡터, 점수 = 옆벽 법선이 차지한 5° 칸 수(넓이 가중)."""
    fn = tri_normals(pts, tris); A = np.linalg.norm(fn, axis=1); fn = fn / np.maximum(A, 1e-30)[:, None]
    c = pts.mean(0)
    cand = [np.eye(3)[i] for i in range(3)]
    cand += list(np.linalg.svd(pts - c, full_matrices=False)[2]) + list(np.linalg.eigh(np.cov(fn.T, aweights=A))[1].T)
    best, ax = -1, cand[2]
    for a in cand:
        a = a / np.linalg.norm(a)
        side = np.abs(fn @ a) < 0.1
        if side.sum() < 10:
            continue
        u, v = _perp(a)
        ang = np.degrees(np.arctan2(fn[side] @ v, fn[side] @ u)) % 360
        h = np.bincount((ang // 5).astype(int), weights=A[side], minlength=72)
        sc = int((h > 0.002 * A.sum()).sum())
        if sc > best:
            best, ax = sc, a
    return ax


def auto_planes(pts, tris, n=5):
    """자를 평면 자동: 돌림 축(main_axis)에 수직한 평면 n 장 + 축을 지나는 평면 1 장."""
    ax = main_axis(pts, tris)
    c = pts.mean(0)
    h = (pts - c) @ ax
    out = [(c + ax * t, ax) for t in np.linspace(h.min(), h.max(), n + 2)[1:-1]]
    o, u, v, _ = plane_frame(c, ax)
    out.append((c, u))
    return out


def sections_to_sketch(pts, tris, origin, normal, tol=0.05):
    """한 평면 단면 → (Sketch, 인식 목록, 2D 꺾은선, 틀)."""
    fr = plane_frame(origin, normal)
    polys = [(to_2d(Q, fr), cl) for Q, cl in section(pts, tris, origin, normal)]
    ents = [recognize(P, cl, tol) for P, cl in polys]
    return to_sketch(ents), ents, polys, fr


def sketch_text(ents):
    c = {"line": 0, "arc": 0, "circle": 0}
    for E in ents:
        for e in E:
            c[e[0]] += 1
    rs = sorted({round(float(e[2]), 2) for E in ents for e in E if e[0] in ("arc", "circle")})
    return f"단면: 고리 {len(ents)} · 선 {c['line']} · 호 {c['arc']} · 원 {c['circle']}" + (f" · 반지름 {rs[:8]}" if rs else "")


# ───────── 3. 곡면 맞춤 ─────────
def _axis_from_normals(N):
    """원통 · 원뿔 축: 법선은 축과 일정한 각 → 법선(가운데 뺀) 공분산의 가장 작은 고유벡터."""
    w, V = np.linalg.eigh(np.cov((N - N.mean(0)).T))
    return V[:, 0]


def _perp(a):
    a = a / np.linalg.norm(a)
    b = np.array([1.0, 0, 0]) if abs(a[0]) < 0.9 else np.array([0, 1.0, 0])
    u = np.cross(a, b); u /= np.linalg.norm(u)
    return u, np.cross(a, u)


def _dir(t, p):
    return np.array([math.sin(t) * math.cos(p), math.sin(t) * math.sin(p), math.cos(t)])


def _ddir(t, p):
    """_dir 의 θ · φ 미분(각 3-벡터)."""
    return (np.array([math.cos(t) * math.cos(p), math.cos(t) * math.sin(p), -math.sin(t)]),
            np.array([-math.sin(t) * math.sin(p), math.sin(t) * math.cos(p), 0.0]))


def _angles(a):
    a = a / np.linalg.norm(a)
    return math.acos(max(-1, min(1, a[2]))), math.atan2(a[1], a[0])


def fit_plane(P, N=None):
    c = P.mean(0); _, _, vt = np.linalg.svd(P - c, full_matrices=False)
    n = vt[2]
    return {"kind": "plane", "origin": c, "normal": n}


def fit_sphere(P, N=None):
    A = np.c_[2 * P, np.ones(len(P))]; b = (P ** 2).sum(1)
    s, *_ = np.linalg.lstsq(A, b, rcond=None)
    c = s[:3]
    return {"kind": "sphere", "center": c, "r": math.sqrt(max(s[3] + c @ c, 0))}


def fit_cylinder(P, N):
    from scipy.optimize import least_squares
    P, N = _sub(P, N, 700, 1)   # 비선형 맞춤은 700 점이면 충분(제곱평균은 fit 에서 전체로 잰다)
    a = _axis_from_normals(N)
    u, v = _perp(a); c0 = P.mean(0)
    cx, cy, r, _ = circle_fit2(np.c_[(P - c0) @ u, (P - c0) @ v])
    x0 = [*_angles(a), *(c0 + cx * u + cy * v), r]

    def res(x):
        ax = _dir(x[0], x[1]); d = P - x[2:5]
        return np.linalg.norm(d - np.outer(d @ ax, ax), axis=1) - x[5]

    def jac(x):   # 해석 미분(수치 미분보다 몇 배 빠르다): e = 축에서 바깥 단위 벡터
        ax = _dir(x[0], x[1]); dt, dp = _ddir(x[0], x[1]); d = P - x[2:5]; h = d @ ax
        q = d - np.outer(h, ax); e = q / np.maximum(np.linalg.norm(q, axis=1, keepdims=True), 1e-30)
        ga = -h[:, None] * e
        return np.c_[ga @ dt, ga @ dp, -e, -np.ones(len(P))]
    s = least_squares(res, x0, jac=jac, method="lm" if len(P) > 6 else "trf", max_nfev=100, ftol=1e-7, xtol=1e-7)
    ax = _dir(s.x[0], s.x[1]); base = s.x[2:5]
    base = base + ax * ((P - base) @ ax).min()
    return {"kind": "cylinder", "axis": ax, "base": base, "r": abs(s.x[5])}


def fit_cone(P, N):
    from scipy.optimize import least_squares
    P, N = _sub(P, N, 700, 2)
    cy_ = fit_cylinder(P, N)
    a = cy_["axis"]; b = cy_["base"]
    d = P - b; h = d @ a; rho = np.linalg.norm(d - np.outer(h, a), axis=1)
    k, r0 = np.polyfit(h, rho, 1)
    if abs(k) < 1e-4:
        k = 1e-4
    apex = b + a * (-r0 / k)
    if k < 0:
        a = -a; k = -k
    x0 = [*_angles(a), *apex, math.atan(k)]

    def res(x):
        ax = _dir(x[0], x[1]); d = P - x[2:5]; hh = d @ ax
        rr = np.linalg.norm(d - np.outer(hh, ax), axis=1)
        return rr * math.cos(x[5]) - hh * math.sin(x[5])

    def jac(x):
        ax = _dir(x[0], x[1]); dt, dp = _ddir(x[0], x[1]); d = P - x[2:5]; hh = d @ ax
        q = d - np.outer(hh, ax); rr = np.linalg.norm(q, axis=1); e = q / np.maximum(rr, 1e-30)[:, None]
        c, s_ = math.cos(x[5]), math.sin(x[5])
        ga = -(hh * c)[:, None] * e - s_ * d
        return np.c_[ga @ dt, ga @ dp, -c * e + s_ * ax, -rr * s_ - hh * c]
    s = least_squares(res, x0, jac=jac, method="lm" if len(P) > 6 else "trf", max_nfev=100, ftol=1e-7, xtol=1e-7)
    return {"kind": "cone", "axis": _dir(s.x[0], s.x[1]), "apex": s.x[2:5], "half": float(s.x[5])}


def fit_freeform(P, N=None, knots=None):
    """자유곡면: 가장 평평한 방향을 높이로 보는 B-스플라인 높이면(LSQ, 3차). 넘어가는 면(법선이 뒤집힘)은 못 맞춤."""
    from scipy.interpolate import LSQBivariateSpline
    c = P.mean(0); _, _, vt = np.linalg.svd(P - c, full_matrices=False)
    u, v, w = vt[0], vt[1], vt[2]
    if N is not None and (N @ w).min() * np.sign((N @ w).mean()) < 0.15:
        return None
    u, v = _min_rect(np.c_[(P - c) @ u, (P - c) @ v], u, v)   # 점을 꽉 싸는 직사각형 방향 — 모서리 밖 외삽을 줄인다
    X = np.c_[(P - c) @ u, (P - c) @ v, (P - c) @ w]
    nk = knots or int(max(1, min(8, math.sqrt(len(P)) / 6)))
    tu = np.linspace(X[:, 0].min(), X[:, 0].max(), nk + 2)[1:-1]
    tv = np.linspace(X[:, 1].min(), X[:, 1].max(), nk + 2)[1:-1]
    import warnings
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            sp = LSQBivariateSpline(X[:, 0], X[:, 1], X[:, 2], tu, tv, kx=3, ky=3)
    except Exception:
        return None
    return {"kind": "freeform", "origin": c, "u": u, "v": v, "w": w, "spline": sp,
            "box": (X[:, 0].min(), X[:, 0].max(), X[:, 1].min(), X[:, 1].max())}


def _min_rect(Q, u, v):
    """2D 점을 가장 작은 넓이로 싸는 직사각형의 방향으로 u · v 를 돌린다(볼록 껍질 변 방향 중에서)."""
    from scipy.spatial import ConvexHull
    try:
        H = Q[ConvexHull(Q).vertices]
    except Exception:
        return u, v
    E = np.roll(H, -1, 0) - H
    best, ang = None, 0.0
    for t in np.arctan2(E[:, 1], E[:, 0]):
        c, s = math.cos(t), math.sin(t)
        R = H @ np.array([[c, -s], [s, c]])
        a = np.ptp(R[:, 0]) * np.ptp(R[:, 1])
        if best is None or a < best:
            best, ang = a, t
    c, s = math.cos(ang), math.sin(ang)
    return c * u + s * v, -s * u + c * v


FITS = {"plane": fit_plane, "cylinder": fit_cylinder, "sphere": fit_sphere, "cone": fit_cone, "freeform": fit_freeform}


def distance(m, P):
    """점 → 맞춘 곡면 거리(부호 없음). 원시 곡면은 해석식, 자유곡면은 높이 차 ÷ √(1+기울기²)."""
    k = m["kind"]
    if k == "plane":
        return np.abs((P - m["origin"]) @ m["normal"])
    if k == "sphere":
        return np.abs(np.linalg.norm(P - m["center"], axis=1) - m["r"])
    if k == "cylinder":
        d = P - m["base"]; a = m["axis"]
        return np.abs(np.linalg.norm(d - np.outer(d @ a, a), axis=1) - m["r"])
    if k == "cone":
        d = P - m["apex"]; a = m["axis"]; h = d @ a
        rr = np.linalg.norm(d - np.outer(h, a), axis=1)
        return np.abs(rr * math.cos(m["half"]) - h * math.sin(m["half"]))
    d = P - m["origin"]; x, y, z = d @ m["u"], d @ m["v"], d @ m["w"]
    sp = m["spline"]
    f = sp.ev(x, y); fx = sp.ev(x, y, dx=1); fy = sp.ev(x, y, dy=1)
    return np.abs(z - f) / np.sqrt(1 + fx ** 2 + fy ** 2)


def normal_of(m, P):
    """맞춘 곡면의 법선(점마다, 방향 부호는 상관없이 쓴다)."""
    k = m["kind"]
    if k == "plane":
        return np.tile(m["normal"], (len(P), 1))
    if k == "sphere":
        d = P - m["center"]
    elif k in ("cylinder", "cone"):
        a = m["axis"]; o = m["base"] if k == "cylinder" else m["apex"]
        d = P - o; h = d @ a; r = d - np.outer(h, a)
        r /= np.maximum(np.linalg.norm(r, axis=1, keepdims=True), 1e-30)
        d = r if k == "cylinder" else r * math.cos(m["half"]) - a * math.sin(m["half"])
    else:
        x = (P - m["origin"]) @ m["u"]; y = (P - m["origin"]) @ m["v"]; sp = m["spline"]
        d = np.outer(-sp.ev(x, y, dx=1), m["u"]) + np.outer(-sp.ev(x, y, dy=1), m["v"]) + m["w"]
    return d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-30)


def normal_err(m, P, N):
    """맞춘 곡면 법선과 메시 법선 사이 각(도) 평균 — 점 몇 개로 아무 원통이나 맞는 것을 걸러낸다."""
    c = np.abs((normal_of(m, P) * N).sum(1)).clip(0, 1)
    return float(np.degrees(np.arccos(c)).mean())


def fit(P, N, kind="auto", tol=TOL, max_ang=12.0):
    """곡면 맞춤. kind="auto" 면 쉬운 것부터 맞춰 제곱평균이 tol 안인 첫 것(평면 · 원통 자동 인식).
    → 모델 dict(+ rms · max · n) 또는 None"""
    kinds = KINDS if kind == "auto" else (kind,)
    best = None
    for k in kinds:
        if k in ("cylinder", "cone") and len(P) < 8:
            continue
        try:
            m = FITS[k](P, N)
        except Exception:
            m = None
        if m is None:
            continue
        d = distance(m, P)
        m["rms"], m["max"], m["n"] = float(np.sqrt((d ** 2).mean())), float(d.max()), len(P)
        if N is not None and max_ang and k != "plane":
            m["ang"] = normal_err(m, P, N)
            if m["ang"] > max_ang:      # 거리는 맞아도 방향이 틀리면 그 곡면이 아니다
                m["rms"] = max(m["rms"], tol * (1 + m["ang"] / max_ang))
        if k == "cylinder" and m["r"] > 1e4:
            continue
        if k == "sphere" and m["r"] > 1e4:
            continue
        if kind != "auto" or m["rms"] <= tol:
            return m
        if best is None or m["rms"] < best["rms"]:
            best = m
    if best is not None:
        best["ok"] = False
    return best


def model_text(m):
    k = m["kind"]; f = lambda v: "(" + ", ".join(f"{x:.2f}" for x in v) + ")"
    s = {"plane": lambda: f"평면 법선{f(m['normal'])}",
         "cylinder": lambda: f"원통 R{m['r']:.3f} 축{f(m['axis'])}",
         "sphere": lambda: f"구 R{m['r']:.3f} 중심{f(m['center'])}",
         "cone": lambda: f"원뿔 반각 {math.degrees(m['half']):.2f}° 꼭지{f(m['apex'])}",
         "freeform": lambda: "자유곡면(B-스플라인)"}[k]()
    return f"{s} · 제곱평균 {m['rms']:.4f} · 최대 {m['max']:.4f} mm · 점 {m['n']}"


# ───────── 조각 나누기 + 맞춤(QSR 자동 곡면) ─────────
def _face_pairs(tris):
    """변을 나눈 삼각형 짝 (a, b)."""
    e, f = _edges(tris)
    key = np.sort(e, axis=1)
    o = np.lexsort((key[:, 1], key[:, 0])); ks = key[o]; fs = f[o]
    same = np.all(ks[1:] == ks[:-1], axis=1)
    return fs[:-1][same], fs[1:][same]


def segment(pts, tris, angle=30.0):
    """날카로운 모서리(이웃 면 각 > angle°)에서 갈라 조각 번호(삼각형마다)."""
    fn = tri_normals(pts, tris); fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-30)
    a, b = _face_pairs(tris)
    smooth_ = (fn[a] * fn[b]).sum(1) >= math.cos(math.radians(angle))
    par = np.arange(len(tris))

    def find(x):
        while par[x] != x:
            par[x] = par[par[x]]; x = par[x]
        return x
    for x, y in zip(a[smooth_], b[smooth_]):
        rx, ry = find(x), find(y)
        if rx != ry:
            par[ry] = rx
    root = np.array([find(i) for i in range(len(tris))])
    _, lab = np.unique(root, return_inverse=True)
    return lab


def _sub(P, N, nmax=3000, seed=0):
    """맞춤용 표본은 nmax 개까지(고르게 뽑음) — 큰 조각도 맞춤 한 번이 빠르게."""
    if len(P) <= nmax:
        return P, N
    i = np.random.default_rng(seed).choice(len(P), nmax, replace=False)
    return P[i], N[i]


def _tri_samples(pts, T, fn):
    A, B, C = pts[T[:, 0]], pts[T[:, 1]], pts[T[:, 2]]
    S = np.vstack([(A + B + C) / 3, (2 * A + B + C) / 4, (A + 2 * B + C) / 4, (A + B + 2 * C) / 4])
    return S, np.vstack([fn] * 4)


def _bisect_fit(pts, tris, T, fn, tol, min_tris, max_split, dep=0):
    """남은 삼각형 덩어리: 자동 맞춤(자유곡면 포함), 안 맞으면 긴 방향으로 반 갈라 다시."""
    out, work = [], [(T, dep)]
    while work:
        T, dep = work.pop()
        SP, SN = _tri_samples(pts, tris[T], fn[T])
        m = fit(SP, SN, "auto", tol)
        if m is not None and (m.get("ok", True) or len(T) < 2 * min_tris or dep >= max_split + 4):
            if not m.get("ok", True) and m["kind"] != "plane":
                m = fit(SP, SN, "plane", tol); m["ok"] = False   # 안 맞는 작은 조각은 평면 — 곡면을 멀리 뻗치지 않게
            out.append((T, m)); continue
        C = pts[tris[T]].mean(1); c = C.mean(0); _, _, vt = np.linalg.svd(C - c, full_matrices=False)
        s = (C - c) @ vt[0]; md = np.median(s)
        A, B = T[s <= md], T[s > md]
        if len(A) == 0 or len(B) == 0:
            if m is not None:
                out.append((T, m))
            continue
        work += [(A, dep + 1), (B, dep + 1)]
    return out


def fit_patches(pts, tris, tol=TOL, angle=30.0, min_tris=6, max_split=4, grow_k=3.0, min_keep=30, grow_ang=12.0, log=None):
    """QSR 자동 곡면: 넓은 삼각형부터 씨앗을 두고, 맞춘 원시 곡면(평면 · 원통 · 원뿔 · 구)에
    거리 grow_k·tol · 법선 12° 안인 이웃 삼각형을 붙여 키운다(날카로운 모서리 angle° 는 넘지 않음).
    더 못 키우면 다른 곡면 종류로 바꿔 보고, 남은 곳은 자유곡면(안 맞으면 반 갈라). → [(삼각형 번호, 모델)]"""
    fn = tri_normals(pts, tris); area = np.linalg.norm(fn, axis=1); fn /= np.maximum(area, 1e-30)[:, None]
    a, b = _face_pairs(tris)
    sm = (fn[a] * fn[b]).sum(1) >= math.cos(math.radians(angle))
    nb = [[] for _ in range(len(tris))]
    for x, y in zip(a[sm], b[sm]):
        nb[x].append(y); nb[y].append(x)
    own = -np.ones(len(tris), int)
    S1 = _tri_samples(pts, tris, fn)[0].reshape(4, len(tris), 3)   # 삼각형마다 4점
    out = []

    def accept(m, cand):
        P = S1[:, cand].reshape(-1, 3); d = distance(m, P).reshape(4, -1).max(0)
        ok = d <= grow_k * tol
        if m["kind"] != "plane":
            ang = np.degrees(np.arccos(np.abs((normal_of(m, S1[0, cand]) * fn[cand]).sum(1)).clip(0, 1)))
            ok &= ang <= grow_ang
        else:
            ok &= np.abs(fn[cand] @ m["normal"]) >= math.cos(math.radians(grow_ang))
        return cand[ok]

    def try_fit(R):
        """원시 곡면 넷을 다 맞춰 보고 제곱평균 × 복잡도(평면 1 · 원통 · 구 1.5 · 원뿔 2)가 가장 작은 것 —
        평면이 tol 안이어도 원통이 훨씬 잘 맞으면 원통(작은 구멍이 평면 조각으로 쪼개지지 않게)."""
        SP, SN = _sub(*_tri_samples(pts, tris[R], fn[R]))
        best, bs = None, None
        for k, w in (("plane", 1.0), ("cylinder", 1.5), ("sphere", 1.5), ("cone", 2.0)):
            if k != "plane" and (len(R) < min_tris or (best is not None and bs <= 0.05 * tol)):
                break   # 평면이 거의 딱 맞으면 다른 것은 안 본다
            if k in ("sphere", "cone") and best is not None and best["kind"] == "cylinder" and best["rms"] <= 0.3 * tol:
                break   # 원통이 잘 맞으면 구 · 원뿔은 안 본다
            m = fit(SP, SN, k, tol)
            if m is None or m["rms"] > tol:
                continue
            sc = max(m["rms"], 0.02 * tol) * w
            if bs is None or sc < bs:
                best, bs = m, sc
        return best

    for seed in np.argsort(-area):
        if own[seed] >= 0:
            continue
        R = [seed] + [y for y in nb[seed] if own[y] < 0]
        for _ in range(2):   # 씨앗은 두 겹 이웃까지
            R = list(dict.fromkeys(R + [y for x in R for y in nb[x] if own[y] < 0]))
        R = np.array(R)
        m = try_fit(R)
        if m is None:
            continue
        reg = set(R.tolist()); last_fit = len(reg)
        new, rej = list(reg), set()
        while True:
            fr = {y for x in new for y in nb[x] if own[y] < 0 and y not in reg} | rej
            fr = np.array(sorted(fr), int)
            add = accept(m, fr) if len(fr) else fr
            if len(add) == 0:
                # 못 키움 — 이웃까지 넣어 다른 종류가 맞는지(큰 원통의 앞부분이 평면으로 잡힌 경우)
                if len(fr) == 0:
                    break
                m2 = try_fit(np.r_[np.array(sorted(reg)), fr])
                if m2 is None or m2["kind"] == m["kind"]:
                    break
                m = m2; reg |= set(fr.tolist()); new = list(fr); rej = set(); continue
            reg |= set(add.tolist()); new = list(add); rej = set(fr.tolist()) - set(new)
            if len(reg) > 1.3 * last_fit:
                m2 = try_fit(np.array(sorted(reg)))
                if m2 is not None:
                    m = m2
                last_fit = len(reg)
        T = np.array(sorted(reg))
        m = fit(*_sub(*_tri_samples(pts, tris[T], fn[T])), m["kind"], tol) or m   # 다시 맞춤이 실패하면(None) 키울 때 모델
        own[T] = len(out); out.append((T, m))
    # 작은 조각(min_keep 삼각형 아래)은 이웃 큰 조각 중 가까운 곡면으로 흡수(잡음으로 떨어진 낱알)
    big = np.array([len(T) >= min_keep for T, _ in out] + [False])
    for _ in range(6):
        sm_ = (own >= 0) & ~big[own]
        if not sm_.any():
            break
        ea, eb = np.r_[a, b], np.r_[b, a]
        k = sm_[ea] & (own[eb] >= 0) & big[np.where(own[eb] >= 0, own[eb], len(out))]
        if not k.any():
            break
        x, y = ea[k], eb[k]
        dd = np.array([distance(out[own[u]][1], S1[:, t]).max() for t, u in zip(x, y)])
        o_ = np.lexsort((dd, x)); first = o_[np.r_[True, x[o_][1:] != x[o_][:-1]]]
        for t, u, d_ in zip(x[first], y[first], dd[first]):
            if d_ <= 4 * grow_k * tol:
                own[t] = own[u]
    for i in range(len(out)):
        if not big[i]:
            T = np.where(own == i)[0]
            if len(T):
                out[i] = (T, out[i][1])
    # 경계 다듬기: 조각 가장자리 삼각형을 이웃 조각 중 더 가까운 곡면 쪽으로 옮기고 다시 맞춘다(2번)
    for _ in range(2):
        if not out:
            break
        moved = 0
        ea, eb = a[own[a] != own[b]], b[own[a] != own[b]]
        for x, y in ((ea, eb), (eb, ea)):
            k = (own[x] >= 0) & (own[y] >= 0)
            x, y = x[k], y[k]
            if not len(x):
                continue
            cur = np.array([distance(out[own[t]][1], S1[:, t]).max() for t in x])
            alt = np.array([distance(out[own[u]][1], S1[:, t]).max() for t, u in zip(x, y)])
            mv = alt < 0.5 * cur
            for t, u in zip(x[mv], y[mv]):
                own[t] = own[u]; moved += 1
        if not moved:
            break
        for i, (T, m) in enumerate(out):
            T = np.where(own == i)[0]
            if len(T):
                out[i] = (T, fit(*_sub(*_tri_samples(pts, tris[T], fn[T])), m["kind"], tol) or m)
    for i, (T, m) in enumerate(out):     # 다듬은 뒤에도 자기 삼각형에 안 맞는 조각은 풀어 남은 곳으로(아래 반 가르기)
        if m is None or m["rms"] > 2 * tol:
            own[own == i] = -1
    keep = [i for i, (T, m) in enumerate(out) if len(np.where(own == i)[0])]
    out = [(np.where(own == i)[0], out[i][1]) for i in keep]
    own2 = -np.ones(len(tris), int)
    for j, (T, _) in enumerate(out):
        own2[T] = j
    own = own2
    rest = np.where(own < 0)[0]
    if len(rest):
        lab = components(tris[rest], len(pts))
        for k in range(lab.max() + 1):
            out += _bisect_fit(pts, tris, rest[lab == k], fn, tol, min_tris, max_split)
    if log:
        log(patches_text(out))
    return out


def merge_strip_cylinders(pts, tris, patches, tol=TOL, log=None, **kw):
    """평면 띠로 갈라진 원통(CAD STL 의 가는 삼각형 띠 + 잡음)을 원통 하나로 합친다 — 김춘배 hutia_rev_fit.merge_strips 를 씀.
    합친 원통이 삼각형 4점 표본에서 제곱평균 tol 안일 때만 바꾼다. → 새 [(삼각형 번호, 모델)]"""
    import hutia_rev_fit as RF
    lab = -np.ones(len(tris), int)
    for i, (T, m) in enumerate(patches):
        if m is not None and m["kind"] == "plane":
            C = pts[tris[T]].mean(1)
            if len(T) >= 3:      # 띠 꼴(길이가 폭의 4배 넘음)만 — 넓은 평면은 원통 후보가 아니다(합치기가 빨라진다)
                sv = np.linalg.svd(C - C.mean(0), compute_uv=False)
                if sv[1] > 0.25 * sv[0]:
                    continue
            lab[T] = i
    if (lab >= 0).sum() == 0:
        return patches
    kw.setdefault("cap", 400)
    lab2, models, rep = RF.merge_strips(pts, tris, lab, tol=tol, **kw)
    fn = tri_normals(pts, tris); fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-30)
    gone, new, nst = set(), [], 0
    for L, cm in models.items():
        T = np.where(lab2 == L)[0]
        grp = set(np.unique(lab[T]).tolist())
        SP, SN = _sub(*_tri_samples(pts, tris[T], fn[T]))
        m = fit(SP, SN, "cylinder", tol)      # 이쪽 원통 꼴로 다시 맞춤(띠 법선 축이 첫 값)
        if m is None or m["rms"] > tol:
            a = cm["axis"]; p = cm["point"]
            m = {"kind": "cylinder", "axis": a, "base": p + a * ((SP - p) @ a).min(), "r": cm["radius"]}
            d = distance(m, SP); m["rms"], m["max"], m["n"] = float(np.sqrt((d ** 2).mean())), float(d.max()), len(SP)
            if m["rms"] > tol:
                continue
        gone |= grp; new.append((T, m)); nst += len(grp)
    out = [p for i, p in enumerate(patches) if i not in gone] + new
    if log:
        log(f"평면 띠 → 원통 합치기: 띠 {nst}장 → 원통 {len(new)}장" + "".join(f" · R{m['r']:.3f}" for _, m in new[:6]))
    return out


def _fit_job(job):
    import time
    P, T, kw, merge = job
    t0 = time.time()
    out = fit_patches(P, T, **kw)
    if merge:
        out = merge_strip_cylinders(P, T, out, tol=max(kw.get("tol", TOL), 0.05))
    return out, time.time() - t0


class _HideMain:
    """병렬 자식이 부른 쪽 스크립트(시험 · 앱)를 다시 돌리지 않게 __main__ 의 파일 이름을 잠깐 숨긴다(exe 는 freeze_support 가 맡음)."""
    def __enter__(self):
        import sys
        self.m = sys.modules.get("__main__"); self.s = {}
        if self.m is not None and not getattr(sys, "frozen", False):
            for k in ("__file__", "__spec__"):
                if hasattr(self.m, k):
                    self.s[k] = getattr(self.m, k)
            self.m.__spec__ = None
            if "__file__" in self.s:
                del self.m.__file__
        return self

    def __exit__(self, *a):
        for k, v in self.s.items():
            setattr(self.m, k, v)


def fit_patches_par(pts, tris, workers=None, min_par=8000, merge=True, small=300, log=None, **kw):
    """fit_patches 를 날카로운 모서리(angle°)로 나뉜 덩어리마다 프로세스 여럿에서 돌린다(덩어리끼리는 키우기가 넘지 않으니 결과가 거의 같다).
    작은 메시 · 병렬이 안 되는 곳은 그냥 fit_patches. → [(삼각형 번호, 모델)]"""
    import os, concurrent.futures as cf
    n = workers or min(8, max(1, (os.cpu_count() or 2) - 1))
    if len(tris) < min_par or n < 2:
        return _fit_job((pts, tris, dict(kw, log=log), merge))[0]
    lab = segment(pts, tris, kw.get("angle", 30.0))
    # 잡음으로 떨어진 작은 덩어리(small 삼각형 아래)는 맞닿은 가장 큰 덩어리와 한 일꾼에(따로 맞추면 낱알 평면이 수백 장)
    fa, fb = _face_pairs(tris)
    for _ in range(8):
        cnt = np.bincount(lab); sm = cnt[lab] < small
        k = (lab[fa] != lab[fb]) & (sm[fa] | sm[fb])
        if not k.any():
            break
        x, y = np.r_[fa[k], fb[k]], np.r_[fb[k], fa[k]]
        x, y = x[sm[x]], y[sm[x]]
        if not len(x):
            break
        tgt = {}
        for u, v in zip(lab[x], lab[y]):
            if u != v and (u not in tgt or cnt[v] > cnt[tgt[u]]):
                tgt[u] = v
        m_ = np.arange(len(cnt))
        for u, v in tgt.items():
            m_[u] = v
        for _k in range(4):
            m_ = m_[m_]
        lab = np.unique(m_[lab], return_inverse=True)[1]
    order = np.argsort(-np.bincount(lab))
    bins = [[] for _ in range(n)]; load = np.zeros(n)
    cnt = np.bincount(lab)
    for g in order:                       # 큰 덩어리부터 가장 가벼운 일꾼에게
        k = int(np.argmin(load)); bins[k].append(g); load[k] += cnt[g] ** 1.2
    groups = [np.where(np.isin(lab, b))[0] for b in bins if b]
    jobs = []
    for G in groups:
        P, T = compact(pts, tris[G]); jobs.append((P, T, kw, merge))
    out = []
    try:
        with _HideMain(), cf.ProcessPoolExecutor(len(jobs)) as ex:
            res = list(ex.map(_fit_job, jobs))
    except Exception as e:      # 병렬이 막힌 곳(권한 · 묶은 exe 등) → 한 프로세스로
        if log:
            log(f"병렬 맞춤 못 함({type(e).__name__}) → 한 프로세스로")
        return _fit_job((pts, tris, dict(kw, log=log), merge))[0]
    for G, (r, _) in zip(groups, res):
        out += [(G[T], m) for T, m in r]
    if log:
        log(patches_text(out) + f" · 일꾼 {len(jobs)}(가장 긴 일꾼 {max(t for _, t in res):.0f}초)")
    return out


def patches_text(patches):
    from collections import Counter
    c = Counter(m["kind"] for _, m in patches)
    bad = sum(1 for _, m in patches if not m.get("ok", True))
    names = {"plane": "평면", "cylinder": "원통", "sphere": "구", "cone": "원뿔", "freeform": "자유곡면"}
    return f"곡면 {len(patches)}장: " + " · ".join(f"{names[k]} {v}" for k, v in c.most_common()) + (f" · 기준 넘김 {bad}" if bad else "")


def nearest_tri(pts, tris, Q):
    """점마다 가장 가까운 삼각형 번호(VTK 셀 찾개)."""
    import hutia_thickness as TH
    from vtkmodules.vtkCommonDataModel import vtkStaticCellLocator
    from vtkmodules.vtkCommonCore import reference
    loc = vtkStaticCellLocator(); loc.SetDataSet(TH._polydata(pts, tris)); loc.BuildLocator()
    out = np.empty(len(Q), int); cp = [0.0, 0.0, 0.0]; cid, sid, d2 = reference(0), reference(0), reference(0.0)
    for i, q in enumerate(Q):
        loc.FindClosestPoint(q.tolist(), cp, cid, sid, d2); out[i] = int(cid)
    return out


def deviation(patches, pts, tris, ref_pts):
    """원본 점(ref_pts)마다 가장 가까운 정리된 삼각형이 속한 조각 → 그 맞춘 곡면까지 거리. → 거리 배열"""
    owner = np.empty(len(tris), int)
    for i, (T, _) in enumerate(patches):
        owner[T] = i
    near = owner[nearest_tri(pts, tris, np.asarray(ref_pts, float))]
    d = np.zeros(len(ref_pts))
    for i, (_, m) in enumerate(patches):
        s = near == i
        if s.any():
            d[s] = distance(m, ref_pts[s])
    return d


def dev_text(d, thr=0.1):
    return (f"원본 대비: 최대 {d.max():.4f} mm · 평균 {d.mean():.4f} mm · 제곱평균 {np.sqrt((d ** 2).mean()):.4f} mm · "
            f"{thr}mm 안 {100 * (d <= thr).mean():.1f}%")


def to_face(m, P):
    """맞춘 곡면 → cadquery 면(점이 덮는 범위만큼 자름) — 곡면 설계에 넣을 수 있다."""
    import cadquery as cq
    from OCP.gp import gp_Pnt, gp_Dir, gp_Ax3
    from OCP.Geom import Geom_Plane, Geom_CylindricalSurface, Geom_ConicalSurface, Geom_SphericalSurface
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    k = m["kind"]
    if k == "freeform":
        # scipy 높이 스플라인 계수를 그대로 3D B-스플라인으로(제어점 = 그레빌 자리 · 높이) — 다시 근사하지 않아 똑같다
        from OCP.TColgp import TColgp_Array2OfPnt
        from OCP.TColStd import TColStd_Array1OfReal, TColStd_Array1OfInteger
        from OCP.Geom import Geom_BSplineSurface
        tx, ty, cc = m["spline"].tck; kx, ky = m["spline"].degrees
        nx, ny = len(tx) - kx - 1, len(ty) - ky - 1
        gx = [sum(tx[i + 1:i + kx + 1]) / kx for i in range(nx)]; gy = [sum(ty[j + 1:j + ky + 1]) / ky for j in range(ny)]
        arr = TColgp_Array2OfPnt(1, nx, 1, ny)
        for a_ in range(nx):
            for b_ in range(ny):
                q = m["origin"] + gx[a_] * m["u"] + gy[b_] * m["v"] + float(cc[a_ * ny + b_]) * m["w"]
                arr.SetValue(a_ + 1, b_ + 1, gp_Pnt(*q))

        def kn(t):
            u_, c_ = np.unique(np.round(t, 12), return_counts=True)
            K, M = TColStd_Array1OfReal(1, len(u_)), TColStd_Array1OfInteger(1, len(u_))
            for i_, (x_, n_) in enumerate(zip(u_, c_)):
                K.SetValue(i_ + 1, float(x_)); M.SetValue(i_ + 1, int(n_))
            return K, M
        (KU, MU), (KV, MV) = kn(tx), kn(ty)
        srf = Geom_BSplineSurface(arr, KU, KV, MU, MV, kx, ky)
        return cq.Face(BRepBuilderAPI_MakeFace(srf, 1e-6).Face())
    if k == "plane":
        o, n = m["origin"], m["normal"]; ax = gp_Ax3(gp_Pnt(*o), gp_Dir(*n)); srf = Geom_Plane(ax)
        u, v = _perp(n); U, V = (P - o) @ u, (P - o) @ v
        # OCC 평면 u·v 방향은 ax 의 X·Y — 같은 방향으로 다시 잰다
        X, Y = ax.XDirection(), ax.YDirection()
        U = (P - o) @ np.array([X.X(), X.Y(), X.Z()]); V = (P - o) @ np.array([Y.X(), Y.Y(), Y.Z()])
        return cq.Face(BRepBuilderAPI_MakeFace(srf, U.min(), U.max(), V.min(), V.max(), 1e-6).Face())
    if k == "sphere":
        srf = Geom_SphericalSurface(gp_Ax3(gp_Pnt(*m["center"]), gp_Dir(0, 0, 1)), m["r"])
        return cq.Face(BRepBuilderAPI_MakeFace(srf, 1e-6).Face())
    a = m["axis"]; o = m["base"] if k == "cylinder" else m["apex"]
    ax = gp_Ax3(gp_Pnt(*o), gp_Dir(*a))
    h = (P - o) @ a
    if k == "cylinder":
        srf = Geom_CylindricalSurface(ax, m["r"]); vmin, vmax = h.min(), h.max()
    else:
        srf = Geom_ConicalSurface(ax, m["half"], 1e-6)
        vmin, vmax = h.min() / math.cos(m["half"]), h.max() / math.cos(m["half"])
    X, Y = ax.XDirection(), ax.YDirection()
    d = P - o
    ang = np.mod(np.arctan2(d @ np.array([Y.X(), Y.Y(), Y.Z()]), d @ np.array([X.X(), X.Y(), X.Z()])), 2 * math.pi)
    srt = np.sort(ang); gaps = np.diff(np.r_[srt, srt[0] + 2 * math.pi]); g = int(np.argmax(gaps))
    if gaps[g] < math.radians(15):
        umin, umax = 0.0, 2 * math.pi
    else:
        umin = srt[(g + 1) % len(srt)]; umax = umin + 2 * math.pi - gaps[g]
    return cq.Face(BRepBuilderAPI_MakeFace(srf, umin, umax, vmin, vmax, 1e-6).Face())


# ───────── 그림 ─────────
def devmap_png(pts, tris, d, path, vmax=0.1, view=(30, 25), title="", size=None):
    """색 지도 그림. 크기를 안 주면 부품 모양(길쭉하면 세로)에 맞춘다."""
    import hutia_compare as C
    import hutia_thickness as TH
    if size is None:
        ext = np.ptp(pts, axis=0); tall = ext[2] > 1.8 * max(ext[0], ext[1])
        size = (900, 1400) if tall else (1200, 900)
    return C.colormap(TH._polydata(pts, tris), d, path, view=view, vmax=vmax, title=title, size=size)


def section_png(polys, ents, path, title=""):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    allp = np.vstack([P for P, _ in polys]) if polys else np.zeros((1, 2))
    w_, h_ = np.ptp(allp[:, 0]) + 1e-9, np.ptp(allp[:, 1]) + 1e-9
    fig, ax = plt.subplots(figsize=(10, max(3.5, min(10, 10 * h_ / w_ + 1))) if w_ >= h_ else (max(3.5, min(10, 10 * w_ / h_ + 1)), 10), dpi=110)
    for P, cl in polys:
        Q = np.vstack([P, P[:1]]) if cl else P
        ax.plot(Q[:, 0], Q[:, 1], ".", color="#bbbbbb", ms=3)
    col = {"line": "#1f5fbf", "arc": "#d9480f", "circle": "#2b8a3e"}
    for E in ents:
        for e in E:
            if e[0] == "line":
                ax.plot([e[1][0], e[2][0]], [e[1][1], e[2][1]], "-", color=col["line"], lw=2)
            else:
                (cx, cy), r = e[1], e[2]
                if e[0] == "circle":
                    t = np.linspace(0, 2 * math.pi, 200)
                else:
                    a0 = math.atan2(e[3][1] - cy, e[3][0] - cx); t = a0 + np.linspace(0, e[5], 60)
                ax.plot(cx + r * np.cos(t), cy + r * np.sin(t), "-", color=col[e[0]], lw=2)
                ax.plot([cx], [cy], "+", color=col[e[0]])
    ax.set_aspect("equal"); ax.grid(alpha=.3)
    ax.set_title(title + "   (blue=line  orange=arc  green=circle  grey=section points)", fontsize=9)
    fig.tight_layout(); fig.savefig(path); plt.close(fig)
    return path
