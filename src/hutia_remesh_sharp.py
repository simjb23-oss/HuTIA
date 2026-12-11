# 휴티아 역설계 — 고르게 다시 짠 메시의 모서리 되살리기 (박철중 2026-12-11, 곽두팔 기능 채우기 1: remesh 남은 것)
#   hutia_reverse_dse.remesh 는 격자 등면이라 날카로운 모서리 · 꼭짓점이 h/2 안쪽으로 둥글어진다(H410 p41 최대 어긋남의 대부분).
#   sharpen(): 다시 짠 점마다 둘레(반지름 r)의 표본점을 법선으로 나눠 보고, 법선이 두 무리(모서리) · 세 무리(꼭짓점)로 갈리면
#   무리마다 평면을 맞춰 그 교선(모서리) · 교점(꼭짓점)으로 점을 옮긴다(특징 보존 등면 — Kobbelt EMC 방식을 점 옮기기로).
#   무리 안 표본은 무리 중심 법선과 12° 안인 것만 쓴다(모서리에 걸쳐 섞인 법선은 뺌). 옮기는 거리는 r 안으로 막는다.
#   remesh_sharp(pts, tris, h) = remesh + sharpen 한 번에. clean(remesh_h=…) 다음에 쓰려면 sharpen(p2, t2, pc, tc, h).
#   끼우기: import hutia_remesh_sharp; hutia_remesh_sharp.install()  → hutia_reverse_dse.clean(remesh_h=…)(「고르게 다시 짜기」)가 모서리 살리기까지 한다
#     (sharp=False 로 끔). D.remesh 자체는 그대로 — 모서리 점은 옮기면 붙은 변이 2h 를 조금 넘을 수 있어서(H 시험 기준) 고른 삼각형만 원하는 곳은 그대로 쓴다.
import numpy as np

_orig = [None]
DEFAULT_ON = True    # 2026-12-11 켬: 예전 「최대 0.502」는 D.deviation 이 둥근 모서리 옆 점을 옆 조각에 붙여 잰 탓(아래 deviation_near). 이웃까지 재면 H410 p41 최대 0.287→0.229 · 평균 0.047→0.027 · 0.05안 64→84%. 끄려면 clean(..., sharp=False)


def _vertex_normals(p, t):
    import hutia_reverse_dse as D
    fn = D.tri_normals(p, t); vn = np.zeros_like(p)
    for k in range(3):
        np.add.at(vn, t[:, k], fn)
    return vn / np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-30)


def _plane(P):
    c = P.mean(0)
    w, v = np.linalg.eigh(np.cov((P - c).T))
    return c, v[:, 0]


def _ransac_plane(P, tol, rng, n_try=120):
    """점 P 에서 가장 많은 점이 tol 안에 드는 평면 → (중심, 단위 법선, 안에 든 점 표시) 또는 None."""
    if len(P) < 3:
        return None
    I = rng.integers(0, len(P), (n_try, 3))
    a, b, c = P[I[:, 0]], P[I[:, 1]], P[I[:, 2]]
    n = np.cross(b - a, c - a); ln = np.linalg.norm(n, axis=1); ok = ln > 1e-9
    if not ok.any():
        return None
    n = n[ok] / ln[ok, None]; a = a[ok]
    d = np.abs((P[None, :, :] - a[:, None, :]) @ n[:, :, None])[..., 0]
    cnt = (d < tol).sum(1); j = int(np.argmax(cnt))
    inl = d[j] < tol
    c0, n0 = _plane(P[inl])                       # 안에 든 점으로 다시 맞춤
    inl = np.abs((P - c0) @ n0) < tol
    return c0, n0, inl


def sharpen(p2, t2, pts, tris, h, angle=30.0, r=None, k=24, seed=1, samples=None, guard=None, max_edge=None, log=None):
    """다시 짠 메시(p2, t2)의 둥근 모서리 점을 원래 메시(pts, tris) 표본의 평면 교선 · 교점으로 옮긴다. → (새 점, 옮긴 점 수)"""
    from scipy.spatial import cKDTree
    import hutia_reverse_dse as D
    r = r or 1.6 * h
    if samples is None:
        fn = D.tri_normals(pts, tris); fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-30)
        area = 0.5 * np.linalg.norm(D.tri_normals(pts, tris), axis=1).sum()
        S, T = D.surface_samples(pts, tris, int(min(2.5e6, max(2e4, area / (h / 3) ** 2))), seed)
        ix = np.unique(np.floor(S / (h / 3)).astype(np.int64), axis=0, return_index=True)[1]
        S = S[ix]; N = D.cloud_normals(S, k, fn[T[ix]])
    else:
        S, N = samples
    vn = _vertex_normals(p2, t2)
    # 후보: 이웃 삼각형 법선이 많이 갈리는 점(평평한 곳은 건드리지 않음 — 빠르고 안전)
    fn2 = D.tri_normals(p2, t2); fn2 /= np.maximum(np.linalg.norm(fn2, axis=1, keepdims=True), 1e-30)
    mind = np.ones(len(p2))
    for c in range(3):
        np.minimum.at(mind, t2[:, c], (fn2 * vn[t2[:, c]]).sum(1))
    cand = np.where(mind < np.cos(np.radians(angle * 0.35)))[0]
    tree = cKDTree(S)
    cosA = np.cos(np.radians(angle))
    tol = max(0.02, 0.06 * h)
    rng = np.random.default_rng(seed)
    out = p2.copy(); moved = 0; nedge = ncorner = 0
    for i in cand:
        v = p2[i]
        J = tree.query_ball_point(v, r)
        if len(J) < 15:
            continue
        P = S[J]
        planes = []; rest = np.ones(len(P), bool)
        for _ in range(3):      # 점만으로 평면을 하나씩 RANSAC(모서리에 걸친 섞인 법선에 흔들리지 않음)
            idx = np.where(rest)[0]
            if len(idx) < 8:
                break
            pl = _ransac_plane(P[idx], tol, rng)
            if pl is None:
                break
            c, n, inl = pl
            if inl.sum() < max(6, 0.12 * len(P)):
                break
            if any(abs(n @ n0) > cosA for _, n0 in planes):     # 앞 평면과 거의 같은 방향 → 같은 면
                rest[idx[inl]] = False; continue
            planes.append((c, n)); rest[idx[inl]] = False
        if len(planes) < 2:
            continue
        A = np.array([n for _, n in planes]); b = np.array([n @ c for c, n in planes])
        x = None
        if len(planes) == 3 and abs(np.linalg.det(A)) > 0.05:
            x = np.linalg.solve(A, b); ncorner += 1
        if x is None:   # 두 평면 교선 위 v 에 가장 가까운 점
            A, b = A[:2], b[:2]
            x = v + A.T @ np.linalg.solve(A @ A.T, b - A @ v); nedge += 1
        if np.linalg.norm(x - v) <= r:
            out[i] = x; moved += 1
    # 지킴: 옮긴 점은 원래 메시(날카로운 모서리가 살아 있음) 위에 있어야 한다 — 원래 면에서 멀어지면(얇은 곳 · 작은 필렛 · 잘못 짚은 교선) 되돌린다
    mv = np.where(np.any(out != p2, axis=1))[0]
    back = 0
    if len(mv):
        d_new = np.linalg.norm(D.project_to(pts, tris, out[mv]) - out[mv], axis=1)
        d_old = np.linalg.norm(D.project_to(pts, tris, p2[mv]) - p2[mv], axis=1)
        bad = d_new > np.maximum(guard or 2 * tol, 0.5 * d_old)
        out[mv[bad]] = p2[mv[bad]]; back = int(bad.sum()); moved -= back
    # 지킴 2(골라 씀): max_edge 를 주면 옮긴 점에 붙은 변이 그보다 길어질 때 되돌린다(고른 삼각형이 더 중요할 때 — 모서리는 덜 산다)
    E = np.r_[t2[:, [0, 1]], t2[:, [1, 2]], t2[:, [2, 0]]]
    for _ in range(4 if max_edge else 0):
        L_ = np.linalg.norm(out[E[:, 0]] - out[E[:, 1]], axis=1)
        L0 = np.linalg.norm(p2[E[:, 0]] - p2[E[:, 1]], axis=1)
        long_ = L_ > np.maximum(max_edge, L0 + 1e-9)
        vs = np.unique(E[long_].ravel())
        vs = vs[np.any(out[vs] != p2[vs], axis=1)]
        if not len(vs):
            break
        out[vs] = p2[vs]; back += len(vs); moved -= len(vs)
    if log:
        log(f"모서리 살리기: 후보 {len(cand)} · 모서리로 {nedge} · 꼭짓점으로 {ncorner} · 옮김 {moved}(원래 면에서 멀어져 되돌림 {back})")
    return out, moved


def remesh_sharp(pts, tris, h=0.4, angle=30.0, log=None, **kw):
    import hutia_reverse_dse as D
    rm = _orig[0] or D.remesh
    p2, t2 = rm(pts, tris, h, log=log, **kw)
    p3, _ = sharpen(p2, t2, pts, tris, h, angle=angle, log=log)
    return p3, t2


def install():
    """D.clean(remesh_h=…) — 「고르게 다시 짜기」 칸 — 이 모서리 살리기까지 한다(sharp=False 로 끔).
    D.remesh 자체는 그대로 둔다(그것만 부르는 곳은 고른 삼각형 — 가장 긴 변 2h 안 — 을 기대함)."""
    import hutia_reverse_dse as D
    if _orig[0] is None:
        _orig[0] = D.clean
        base_remesh = D.remesh

        def sharp_remesh(pts, tris, h=0.4, k=24, seed=0, project=True, log=None):
            p2, t2 = base_remesh(pts, tris, h, k=k, seed=seed, project=project, log=log)
            p2, _ = sharpen(p2, t2, pts, tris, h, log=log)
            return p2, t2

        def clean(*a, sharp=None, **kw):
            sharp = DEFAULT_ON if sharp is None else sharp
            if not sharp or not kw.get("remesh_h"):
                return _orig[0](*a, **kw)
            keep = D.remesh; D.remesh = sharp_remesh
            try:
                return _orig[0](*a, **kw)
            finally:
                D.remesh = keep
        clean.__doc__ = (_orig[0].__doc__ or "") + " + remesh_h 를 주면 모서리 살리기까지(hutia_remesh_sharp, sharp=False 로 끔)"
        D.clean = clean
    return True


def uninstall():
    import hutia_reverse_dse as D
    if _orig[0] is not None:
        D.clean = _orig[0]; _orig[0] = None


# ───────── 맞춤 어긋남 재기 — 모서리 이웃까지(박철중 2026-12-11) ─────────
#   D.deviation 은 원본 점마다 「가장 가까운 정리된 삼각형 한 개」가 속한 조각의 곡면까지만 잰다. 정리(remesh)가 모서리를 h 만큼 둥글게 만들면
#   모서리 바로 옆 원본 점(예: 축 끝면 가장자리)이 옆 조각(원통)에 붙어, 실제로는 끝면 곡면 위(0.00~0.02)인데 원통 반지름 차(≈h)가 최대로 잡힌다.
#   H410 p41 σ0.01 h0.4: 최대 0.50(끈 것) · 0.41(켠 것)이 모두 이것 — 나쁜 400점이 다 축 끝 가장자리 z≈206.5 · 둘레 r≈8 띠.
#   deviation_near 는 가까운 삼각형 k 개가 속한 조각들(주인 + 모서리 이웃) 가운데 가장 가까운 곡면까지 잰다 — 면을 서로 잘라 B-rep 으로 만들면 생기는 모서리와 같은 값.
def deviation_near(patches, pts, tris, ref_pts, k=12):
    """원본 점 → (가까운 삼각형 k 개의 조각들 가운데) 가장 가까운 맞춘 곡면 거리."""
    from scipy.spatial import cKDTree
    import hutia_reverse_dse as D
    ref_pts = np.asarray(ref_pts, float)
    owner = np.empty(len(tris), int)
    for i, (T, _) in enumerate(patches):
        owner[T] = i
    _, nb = cKDTree(pts[tris].mean(1)).query(ref_pts, k=k)
    cand = owner[nb]                                   # (점, k) 조각 번호
    d = np.full(len(ref_pts), np.inf)
    for i, (_, m) in enumerate(patches):
        s = (cand == i).any(1)
        if s.any():
            d[s] = np.minimum(d[s], D.distance(m, ref_pts[s]))
    own = owner[D.nearest_tri(pts, tris, ref_pts)]       # 이웃이 하나도 없으면(그럴 일 없음) 주인 값
    bad = ~np.isfinite(d)
    for i in np.unique(own[bad]):
        s = bad & (own == i); d[s] = D.distance(patches[i][1], ref_pts[s])
    return d
