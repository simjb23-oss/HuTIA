# 휴티아 역설계 더하기 — 카티아 DSE(Digitized Shape Editor) · QSR(Quick Surface Reconstruction) 쪽.
#   1) STL · 점군 읽기 + 잡음 점 거르기 · 다운샘플 · 법선
#   2) 단면: 평면으로 메시를 잘라 꺾은선 → 선 · 호로 맞춤(허용 오차) → hutia_sketch.Sketch(일치 구속)
#   3) 기본 형상 인식: 영역 키우기 → 평면 · 원통 · 구 · 원뿔 맞춤(중심 · 축 · 반지름 · 오차)
#   4) 회전체 재구성: 축 찾기(법선 선이 축과 만남 — 플뤼커 선 복합체) → 자오선 단면 → 선 · 호 → 회전 입체
#   5) 편차 지도: 재구성 입체 ↔ 원본 점군 거리(평균 · 최대 · 95%) + 색 PNG
# 기존 hutia_reverse(STEP/BREP 원본 → AI 피처 트리)는 건드리지 않는다. numpy · scipy · vtk · matplotlib 만 쓴다.
import math, os, re, struct
import numpy as np

OUT = r"C:\hutia_run\hu-cad\out\reverse_more"


# ═════════ 1. 읽기 · 거르기 ═════════
def _weld(V, T, tol=1e-5):
    """같은 자리 꼭짓점 합치기(STL 은 삼각형마다 꼭짓점을 따로 적는다)."""
    key = np.round(np.asarray(V, float) / tol).astype(np.int64)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    inv = inv.ravel(); W = np.asarray(V, float)[first]; T2 = inv[np.asarray(T)]
    keep = (T2[:, 0] != T2[:, 1]) & (T2[:, 1] != T2[:, 2]) & (T2[:, 0] != T2[:, 2])
    return W, T2[keep]


def read_stl(path):
    """STL(이진 · 글) → (꼭짓점 N×3, 삼각형 M×3). 둘 다 아니면 hutia_formats._mesh_to_shape(기존 STL 읽기) 길로."""
    data = open(path, "rb").read()
    if len(data) >= 84:
        n = struct.unpack("<I", data[80:84])[0]
        if 84 + 50 * n == len(data):
            rec = np.frombuffer(data, np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), count=n, offset=84)
            return _weld(rec["v"].reshape(-1, 3).astype(float), np.arange(3 * n).reshape(-1, 3))
    txt = data.decode("ascii", "ignore")
    vs = re.findall(r"vertex\s+(\S+)\s+(\S+)\s+(\S+)", txt)
    if vs and len(vs) % 3 == 0:
        V = np.array(vs, float)
        return _weld(V, np.arange(len(V)).reshape(-1, 3))
    import cadquery as cq, hutia_formats as F
    return mesh_of(cq.Shape.cast(F._mesh_to_shape(path)))


def mesh_of(shape, lin=0.01, ang=0.1):
    """cadquery 입체 → (꼭짓점, 삼각형) — hutia_fastmesh(한 번에 여러 코어) 그대로."""
    import cadquery as cq, hutia_fastmesh as FM
    p, t, _ = FM.mesh(cq.Workplane().add(shape), lin, ang)
    return np.asarray(p, float), np.asarray(t, np.int64)


def read_points(path):
    """점군 읽기: .xyz/.txt/.csv/.asc(x y z [nx ny nz]) · 글 .ply · .stl(꼭짓점). → N×3 (법선이 있으면 (P, N))."""
    e = os.path.splitext(path)[1].lower()
    if e == ".stl":
        return read_stl(path)[0]
    if e == ".ply":
        lines = open(path, encoding="ascii", errors="ignore").read().splitlines()
        if "format ascii" not in "\n".join(lines[:15]):
            raise ValueError("이진 PLY 는 아직 — 글(ascii) PLY 나 XYZ 로 주세요")
        nv = int(next(l.split()[-1] for l in lines if l.startswith("element vertex")))
        h = lines.index("end_header") + 1
        A = np.array([l.split() for l in lines[h:h + nv]], float)
    else:
        A = np.loadtxt(path, delimiter="," if e == ".csv" else None, comments=("#", "//"), ndmin=2)
    return (A[:, :3], A[:, 3:6]) if A.shape[1] >= 6 else A[:, :3]


def write_points(path, P):
    np.savetxt(path, np.asarray(P), fmt="%.5f")


def sample_mesh(V, T, n, rng=None):
    """삼각망 겉면에서 넓이에 비례해 점 n 개(스캐너 흉내) → (점, 면 법선)."""
    rng = np.random.default_rng(rng)
    a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    cr = np.cross(b - a, c - a); A = np.linalg.norm(cr, axis=1)
    k = rng.choice(len(T), n, p=A / A.sum())
    u, v = rng.random(n), rng.random(n); f = u + v > 1; u[f], v[f] = 1 - u[f], 1 - v[f]
    P = a[k] + u[:, None] * (b[k] - a[k]) + v[:, None] * (c[k] - a[k])
    return P, cr[k] / A[k, None]


def add_noise(P, sigma=0.02, rng=None, clip=3.0, outliers=0.0, out_rng=(2.0, 5.0)):
    """시험용 잡음: 정규(σ) — 흔들림 길이가 clip·σ 넘는 꼬리는 자름. outliers 비율만큼 out_rng mm 멀리 튄 점."""
    rng = np.random.default_rng(rng)
    E = rng.normal(0, sigma, P.shape)
    L = np.linalg.norm(E, axis=1, keepdims=True); E *= np.minimum(1, clip * sigma / np.maximum(L, 1e-12))
    Q = P + E; bad = np.zeros(len(P), bool)
    if outliers > 0:
        m = int(round(outliers * len(P))); idx = rng.choice(len(P), m, replace=False)
        d = rng.normal(size=(m, 3)); d /= np.linalg.norm(d, axis=1, keepdims=True)
        Q[idx] += d * rng.uniform(*out_rng, (m, 1)); bad[idx] = True
    return Q, bad


def remove_outliers(P, k=8, ratio=2.0, nsig=3.0, surf=True, k_surf=16):
    """잡음 점 거르기 → 남길 점 표시(bool). 두 단계:
    (1) 외톨이: 이웃 k 개까지 평균 거리가 중앙값의 ratio 배(또는 중앙값+nsig·MAD)보다 크면 버림.
    (2) 겉면에서 뜬 점: 이웃(자기 빼고)으로 맞춘 평면에서 떨어진 거리가 이웃들 흔들림보다 훨씬 크면 버림(모서리 점은 이웃도 같이 흔들려 남는다)."""
    from scipy.spatial import cKDTree
    P = np.asarray(P, float); tr = cKDTree(P)
    d, _ = tr.query(P, k + 1, workers=-1); m = d[:, 1:].mean(1)
    med = np.median(m); mad = 1.4826 * np.median(np.abs(m - med))
    keep = (m <= med + max(nsig * mad, (ratio - 1) * med)) & (d[:, 1] <= 3.0 * np.median(d[:, 1]))
    if surf and keep.sum() > k_surf + 2:
        idx = np.flatnonzero(keep); Q = P[idx]; t2 = cKDTree(Q)
        _, nb = t2.query(Q, k_surf + 1, workers=-1); nb = nb[:, 1:]
        X = Q[nb]; c = X.mean(1); Y = X - c[:, None]
        w, v = np.linalg.eigh(np.einsum("nki,nkj->nij", Y, Y)); n = v[:, :, 0]
        r_self = np.abs(np.einsum("ni,ni->n", Q - c, n))
        r_nb = np.median(np.abs(np.einsum("nki,ni->nk", Y, n)), 1)
        sg = 1.4826 * np.median(r_self)
        bad = r_self > 3.0 * sg + 4.0 * 1.4826 * r_nb
        keep[idx[bad]] = False
    return keep


def voxel_downsample(P, size, N=None):
    """칸(size mm)마다 점 하나(평균). N(법선)을 주면 같이 평균해 돌려준다."""
    P = np.asarray(P, float)
    key = np.floor((P - P.min(0)) / size).astype(np.int64)
    _, inv, cnt = np.unique(key, axis=0, return_inverse=True, return_counts=True); inv = inv.ravel()
    Q = np.zeros((len(cnt), 3)); np.add.at(Q, inv, P); Q /= cnt[:, None]
    if N is None:
        return Q
    M = np.zeros_like(Q); np.add.at(M, inv, N); M /= np.maximum(np.linalg.norm(M, axis=1, keepdims=True), 1e-12)
    return Q, M


def estimate_normals(P, k=16):
    """이웃 k 개 주성분으로 법선 · 굽음(λ0/Σλ). 방향은 점군 가운데에서 바깥으로(오목한 곳은 영역 키우기에서 이어 맞춘다)."""
    from scipy.spatial import cKDTree
    P = np.asarray(P, float)
    _, nb = cKDTree(P).query(P, k, workers=-1)
    X = P[nb]; Y = X - X.mean(1, keepdims=True)
    w, v = np.linalg.eigh(np.einsum("nki,nkj->nij", Y, Y))
    N = v[:, :, 0].copy(); curv = w[:, 0] / np.maximum(w.sum(1), 1e-18)
    s = np.einsum("ni,ni->n", N, P - P.mean(0)); N[s < 0] *= -1
    return N, curv


# ═════════ 2. 단면 → 선 · 호 → 스케치 ═════════
def _basis(normal, xdir=None):
    n = np.asarray(normal, float); n /= np.linalg.norm(n)
    if xdir is None:
        e = np.eye(3)[int(np.argmin(np.abs(n)))]
    else:
        e = np.asarray(xdir, float)
    u = e - (e @ n) * n; u /= np.linalg.norm(u)
    return n, u, np.cross(n, u)


def section_mesh(V, T, origin, normal, xdir=None):
    """메시를 평면(origin, normal)으로 잘라 이어진 꺾은선들 → [dict(p3=N×3, p2=N×2 평면 좌표, closed)].
    평면 좌표: x = xdir(없으면 자동), y = normal × x."""
    V = np.asarray(V, float); T = np.asarray(T)
    n, u, v = _basis(normal, xdir); o = np.asarray(origin, float)
    d = (V - o) @ n
    eps = 1e-7 * (np.ptp(V, 0).max() + 1); d = np.where(np.abs(d) < eps, eps, d)   # 꼭짓점이 딱 평면 위면 살짝 비킴
    s = d > 0
    cut = (s[T].sum(1) % 3) != 0
    TT = T[cut]
    if not len(TT):
        return []
    E = np.stack([TT[:, [0, 1]], TT[:, [1, 2]], TT[:, [2, 0]]], 1)     # m×3×2
    cr = s[E[:, :, 0]] != s[E[:, :, 1]]                                  # 삼각형마다 정확히 2 모서리
    Es = np.sort(E[cr].reshape(-1, 2, 2), axis=2)                         # m×2×2
    keys = Es.reshape(-1, 2)
    uk, inv = np.unique(keys, axis=0, return_inverse=True); inv = inv.ravel().reshape(-1, 2)
    a, b = uk[:, 0], uk[:, 1]
    t = d[a] / (d[a] - d[b]); X = V[a] + (V[b] - V[a]) * t[:, None]
    adj = [[] for _ in range(len(uk))]
    for i, j in inv:
        if i != j:
            adj[i].append(j); adj[j].append(i)
    seen = np.zeros(len(uk), bool); out = []
    order_nodes = sorted(range(len(uk)), key=lambda i: len(adj[i]) != 1)  # 열린 꺾은선은 끝에서 시작
    for s0 in order_nodes:
        if seen[s0] or not adj[s0]:
            continue
        chain = [s0]; seen[s0] = True; cur = s0
        while True:
            nx = next((j for j in adj[cur] if not seen[j]), None)
            if nx is None:
                break
            chain.append(nx); seen[nx] = True; cur = nx
        closed = len(chain) > 2 and chain[0] in adj[chain[-1]]
        P3 = X[chain]
        out.append(dict(p3=P3, p2=np.c_[(P3 - o) @ u, (P3 - o) @ v], closed=closed))
    return sorted(out, key=lambda c: -len(c["p3"]))


def _fit_line(Q):
    c = Q.mean(0)
    _, _, Vt = np.linalg.svd(Q - c, full_matrices=False); d = Vt[0]
    return c, d, (Q - c) @ np.array([-d[1], d[0]])


def _fit_circle(Q, refine=False):
    m = Q.mean(0); X = Q - m
    A = np.c_[2 * X, np.ones(len(Q))]
    (cx, cy, k), *_ = np.linalg.lstsq(A, (X ** 2).sum(1), rcond=None)
    c = m + (cx, cy); r = math.sqrt(max(k + cx * cx + cy * cy, 0.0))
    if refine and len(Q) >= 4 and r < 1e5:
        from scipy.optimize import least_squares
        z = least_squares(lambda p: np.hypot(Q[:, 0] - p[0], Q[:, 1] - p[1]) - p[2], [c[0], c[1], r], method="lm").x
        c, r = z[:2], abs(z[2])
    return np.asarray(c, float), float(r), np.hypot(*(Q - c).T) - r


def _ok(res, tol, robust):
    a = np.abs(res)
    if not robust:
        return a.max() <= tol
    return a.max() <= 3 * tol and (a > tol).sum() <= int(0.02 * len(a))


def _arc_ok(Q, c, r, max_step, tol):
    if r > 1e4 or r < tol:
        return False
    ang = np.unwrap(np.arctan2(Q[:, 1] - c[1], Q[:, 0] - c[0])); d = np.diff(ang)
    if np.abs(d).max() > max_step:
        return False
    sw = ang[-1] - ang[0]
    if abs(sw) > 2 * math.pi + 1e-6 or abs(sw) < 1e-9:
        return False
    return (d * np.sign(sw) > -max(3 * tol / r, 1e-3)).all()


def _sag(Q, c, r):
    """호의 처짐(현에서 가장 먼 거리) — 허용 오차보다 작으면 선과 구별이 안 된다."""
    sw = abs(np.unwrap(np.arctan2(Q[:, 1] - c[1], Q[:, 0] - c[0]))[[0, -1]] @ [-1, 1])
    return r * (1 - math.cos(min(sw, math.pi) / 2))


def _grow(P, i, kind, tol, max_step, robust, look=6):
    n = len(P); best = i + 1 if kind == "line" else None; fails = 0
    j0 = i + 2 if kind == "line" else i + 3
    for j in range(j0, n):
        Q = P[i:j + 1]
        if kind == "line":
            good = _ok(_fit_line(Q)[2], tol, robust)
        else:
            c, r, res = _fit_circle(Q)
            good = _ok(res, tol, robust) and _arc_ok(Q, c, r, max_step, tol)
            if good and _sag(Q, c, r) < 1.5 * tol:   # 아직 선과 다를 바 없음 — 더 키워 본다
                fails = 0; continue
        if good:
            best, fails = j, 0
        else:
            fails += 1
            if fails > look:
                break
    return best


def _segment(P, tol, max_step, robust):
    i, out = 0, []
    while i < len(P) - 1:
        jl = _grow(P, i, "line", tol, max_step, robust)
        ja = _grow(P, i, "arc", tol, max_step, robust)
        if ja is not None and ja > jl:
            out.append(["arc", i, ja]); i = ja
        else:
            out.append(["line", i, jl]); i = jl
    # 이웃끼리 같은 종류로 합쳐도 맞으면 합침
    k = 0
    while k < len(out) - 1:
        a, b = out[k], out[k + 1]
        if a[0] == b[0]:
            Q = P[a[1]:b[2] + 1]
            good = (_ok(_fit_line(Q)[2], tol, robust) if a[0] == "line" else
                    (lambda c, r, res: _ok(res, tol, robust) and _arc_ok(Q, c, r, max_step, tol))(*_fit_circle(Q)))
            if good:
                out[k] = [a[0], a[1], b[2]]; del out[k + 1]; continue
        k += 1
    return out


def _turn(P, closed):
    n = len(P); m = max(1, n // 100)
    idx = np.arange(n)
    A = P[(idx - m) % n] if closed else P[np.clip(idx - m, 0, n - 1)]
    B = P[(idx + m) % n] if closed else P[np.clip(idx + m, 0, n - 1)]
    u, v = P - A, B - P
    return np.abs(np.arctan2(u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0], (u * v).sum(1)))


def _geom(kind, Q):
    if kind == "line":
        c, d, _ = _fit_line(Q); return dict(kind="line", lc=c, ld=d)
    c, r, _ = _fit_circle(Q, refine=True)
    ang = np.unwrap(np.arctan2(Q[:, 1] - c[1], Q[:, 0] - c[0]))
    return dict(kind="arc", c=c, r=r, ccw=bool(ang[-1] >= ang[0]), sw0=float(ang[-1] - ang[0]))


def _line_circle(lc, ld, c, r):
    f = lc - c; b = f @ ld; disc = b * b - (f @ f - r * r)
    if disc < 0:
        return []
    s = math.sqrt(disc); return [lc + ld * (-b - s), lc + ld * (-b + s)]


def _circle_circle(c0, r0, c1, r1):
    d = np.linalg.norm(c1 - c0)
    if d < 1e-12 or d > r0 + r1 or d < abs(r0 - r1):
        return []
    a = (r0 * r0 - r1 * r1 + d * d) / (2 * d); h = math.sqrt(max(r0 * r0 - a * a, 0)); e = (c1 - c0) / d
    m = c0 + a * e; p = np.array([-e[1], e[0]])
    return [m + h * p, m - h * p]


def _join(A, B, guess, near):
    """두 이웃 곡선이 만나는 점(교점 · 접점). 교점이 near 보다 멀면 접점(중심 발) · 투영 평균."""
    cand = []
    if A["kind"] == "line" and B["kind"] == "line":
        M = np.c_[A["ld"], -B["ld"]]
        if abs(np.linalg.det(M)) > math.sin(math.radians(1.0)):
            t = np.linalg.solve(M, B["lc"] - A["lc"]); cand = [A["lc"] + t[0] * A["ld"]]
    elif A["kind"] == "line" or B["kind"] == "line":
        L, C = (A, B) if A["kind"] == "line" else (B, A)
        cand = _line_circle(L["lc"], L["ld"], C["c"], C["r"])
        tang = len(cand) == 2 and np.linalg.norm(cand[0] - cand[1]) < 2 * C["r"] * math.sin(math.radians(6))
        if tang or not cand or min(np.linalg.norm(p - guess) for p in cand) > near:
            f = L["lc"] + ((C["c"] - L["lc"]) @ L["ld"]) * L["ld"]   # 접함: 중심의 발
            if abs(np.linalg.norm(f - C["c"]) - C["r"]) < near:
                cand = [f]
    else:
        cand = _circle_circle(A["c"], A["r"], B["c"], B["r"])
        tang = len(cand) == 2 and np.linalg.norm(cand[0] - cand[1]) < 2 * min(A["r"], B["r"]) * math.sin(math.radians(6))
        if tang or not cand or min(np.linalg.norm(p - guess) for p in cand) > near:
            e = B["c"] - A["c"]; e = e / (np.linalg.norm(e) or 1)
            cand = [A["c"] + A["r"] * e, A["c"] - A["r"] * e]
    if cand:
        p = min(cand, key=lambda p: np.linalg.norm(p - guess))
        if np.linalg.norm(p - guess) <= near:
            return np.asarray(p, float)
    return (_project(A, guess) + _project(B, guess)) / 2


def _project(G, p):
    if G["kind"] == "line":
        return G["lc"] + ((p - G["lc"]) @ G["ld"]) * G["ld"]
    e = p - G["c"]; return G["c"] + G["r"] * e / (np.linalg.norm(e) or 1)


def _finish(G):
    """끝점이 정해진 곡선에 길이 · 호 각 · 가운데 점을 채운다."""
    if G["kind"] == "line":
        G["length"] = float(np.linalg.norm(G["p1"] - G["p0"]))
    elif G["kind"] == "arc":
        c = G["c"]; a0 = math.atan2(*(G["p0"] - c)[::-1]); a1 = math.atan2(*(G["p1"] - c)[::-1])
        s_ccw = (a1 - a0) % (2 * math.pi); s_cw = s_ccw - 2 * math.pi
        ref = G.get("sw0", math.pi if G["ccw"] else -math.pi)   # 끝점이 옮겨져도 맞춘 점들이 돈 쪽 · 크기에 가까운 쪽
        sw = s_ccw if abs(s_ccw - ref) <= abs(s_cw - ref) else s_cw
        G["ccw"] = bool(sw >= 0); G["sw0"] = sw
        G["sweep"] = math.degrees(sw); G["length"] = G["r"] * abs(sw)
        am = a0 + sw / 2; G["mid"] = c + G["r"] * np.array([math.cos(am), math.sin(am)])
    else:
        G["length"] = 2 * math.pi * G["r"]
    return G


def _rejoin(G, closed, near):
    n = len(G)
    for k in range(n if closed else n - 1):
        A, B = G[k], G[(k + 1) % n]
        p = _join(A, B, (A["p1"] + B["p0"]) / 2, near)
        A["p1"] = p; B["p0"] = p.copy()
    if not closed:
        G[0]["p0"] = _project(G[0], G[0]["p0"]); G[-1]["p1"] = _project(G[-1], G[-1]["p1"])
    for g in G:
        _finish(g)
    return G


def fit_curves(P, closed=None, tol=0.05, max_step_deg=25.0, robust=True, near=None):
    """순서 있는 2D 점열 → 선 · 호(또는 원 하나) 목록. 이웃끼리 교점(접점)을 꼭짓점으로 공유.
    한 줄: dict(kind line|arc|circle, p0, p1, [c, r, ccw, sweep, mid], length). tol = 허용 오차(mm)."""
    P = np.asarray(P, float)
    keep = np.r_[True, np.linalg.norm(np.diff(P, axis=0), axis=1) > 1e-9]; P = P[keep]
    if closed is None:
        closed = len(P) > 3 and np.linalg.norm(P[0] - P[-1]) < 1e-6 * (1 + np.ptp(P, 0).max())
    if closed and np.linalg.norm(P[0] - P[-1]) < 1e-9:
        P = P[:-1]
    max_step = math.radians(max_step_deg); near = near or max(10 * tol, 0.02 * np.ptp(P, 0).max())
    if closed and len(P) >= 6:   # 원 하나?
        c, r, res = _fit_circle(P)
        if _ok(res, tol, robust) and _arc_ok(np.r_[P, P[:1]], c, r, max_step, tol):
            c, r, _ = _fit_circle(P, refine=True)
            return [_finish(dict(kind="circle", c=c, r=r, p0=c + (r, 0), p1=c + (r, 0)))]
    if closed:
        s = int(np.argmax(_turn(P, True)))
        for _ in range(2):
            Q = np.r_[P[s:], P[:s], P[s:s + 1]]
            segs = _segment(Q, tol, max_step, robust)
            if len(segs) > 1 and segs[0][0] == segs[-1][0]:   # 처음 · 끝이 한 곡선이면 시작점을 옮겨 다시
                a, b = segs[-1], segs[0]; R = np.r_[Q[a[1]:-1], Q[:b[2] + 1]]
                same = (_ok(_fit_line(R)[2], tol, robust) if a[0] == "line" else
                        (lambda c, r, res: _ok(res, tol, robust) and _arc_ok(R, c, r, max_step, tol))(*_fit_circle(R)))
                if same:
                    s = (s + a[1]) % len(P); continue
            break
    else:
        Q = P; segs = _segment(Q, tol, max_step, robust)
    G = []
    for kind, a, b in segs:
        g = _geom(kind, Q[a:b + 1]); g["p0"], g["p1"] = Q[a].copy(), Q[b].copy(); g["_rng"] = (a, b); G.append(g)
    G = _rejoin(G, closed, near)
    for g in G:
        g.pop("_rng", None)
    return G


def fit_curves_corners(C, tol, win=3, corner_deg=35.0, max_step_deg=30.0):
    """고르게 찍힌 닫힌 윤곽(칸 그림에서 뽑아 모서리가 조금 둥근 것) → 선 · 호. 먼저 꺾인 곳(창 ±win 점에서 corner_deg 넘게 돎)을 찾고,
    꺾인 곳 둘레 win 점은 빼고 그 사이 조각마다 선 · 호로 맞춘 뒤 이웃끼리 교점으로 잇는다."""
    C = np.asarray(C, float); n = len(C)
    idx = np.arange(n); A, B = C[(idx - win) % n], C[(idx + win) % n]
    u, v = C - A, B - C
    t = np.degrees(np.abs(np.arctan2(u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0], (u * v).sum(1))))
    peaks = [i for i in range(n) if t[i] > corner_deg and t[i] >= t[(i - 1) % n] and t[i] > t[(i + 1) % n]]
    # 가까운 봉우리(창 안)는 큰 것 하나만
    peaks = sorted(peaks, key=lambda i: -t[i]); kept = []
    for i in peaks:
        if all(min(abs(i - j), n - abs(i - j)) > 2 * win for j in kept):
            kept.append(i)
    kept.sort()
    if not kept:
        return fit_curves(C, True, tol, max_step_deg, robust=False)
    G = []
    for k, a in enumerate(kept):
        b = kept[(k + 1) % len(kept)]
        seg = np.r_[C[a:], C[:b + 1]] if b <= a else C[a:b + 1]
        seg = seg[win:len(seg) - win]
        if len(seg) < 2:   # 꺾인 곳이 붙어 있음 — 두 점짜리 선으로
            seg = np.r_[C[a:], C[:b + 1]] if b <= a else C[a:b + 1]; seg = seg[[0, -1]]
        for kind, i, j in _segment(seg, tol, math.radians(max_step_deg), False):
            g = _geom(kind, seg[i:j + 1]); g["p0"], g["p1"] = seg[i].copy(), seg[j].copy(); G.append(g)
    return _rejoin(G, True, 4 * win * np.median(np.linalg.norm(np.diff(C, axis=0), axis=1)))


def _dist_to(G, X):
    """점들 X 에서 끝이 있는 곡선 G 까지 거리."""
    if G["kind"] == "line":
        d = G["p1"] - G["p0"]; L2 = max(d @ d, 1e-18)
        t = np.clip((X - G["p0"]) @ d / L2, 0, 1)
        return np.linalg.norm(X - (G["p0"] + t[:, None] * d), axis=1)
    e = X - G["c"]; rr = np.linalg.norm(e, axis=1)
    if G["kind"] == "circle":
        return np.abs(rr - G["r"])
    a0 = math.atan2(*(G["p0"] - G["c"])[::-1]); sw = math.radians(G["sweep"])
    a = np.arctan2(e[:, 1], e[:, 0])
    t = ((a - a0) % (2 * math.pi)) if sw >= 0 else ((a0 - a) % (2 * math.pi))
    inside = t <= abs(sw)
    de = np.minimum(np.linalg.norm(X - G["p0"], axis=1), np.linalg.norm(X - G["p1"], axis=1))
    return np.where(inside, np.abs(rr - G["r"]), de)


def refine_curves(G, X, closed=True, margin=0.3, near=None, iters=2, fixed=lambda g: g.get("axis", False)):
    """곡선 짜임(개수 · 순서)은 두고 치수만 원 점 X 로 다시 맞춤: 점마다 가장 가까운 곡선에 맡기고, 끝 가까이(margin)는 빼고,
    3σ 넘는 점은 버리며 최소제곱. 그 뒤 꼭짓점(교점) 다시. 회전체 단면 · 잡음 단면에 쓴다."""
    X = np.asarray(X, float)
    near = near or max(1.0, 0.05 * np.ptp(X, 0).max())
    for _ in range(iters):
        D = np.stack([_dist_to(g, X) for g in G], 1); own = D.argmin(1); dmin = D.min(1)
        for k, g in enumerate(G):
            if fixed(g):
                continue
            Q = X[(own == k) & (dmin < near)]
            far = np.minimum(np.linalg.norm(Q - g["p0"], axis=1), np.linalg.norm(Q - g["p1"], axis=1)) > margin
            if far.sum() >= 8 or g["kind"] == "circle":
                Q = Q[far] if far.sum() >= 8 else Q
            if len(Q) < (3 if g["kind"] == "line" else 6):
                continue
            for _t in range(3):
                if g["kind"] == "line":
                    c, d, res = _fit_line(Q)
                else:
                    c, r, res = _fit_circle(Q, refine=True)
                s = 1.4826 * np.median(np.abs(res)) + 1e-9
                m = np.abs(res) <= 3 * s
                if m.all() or m.sum() < 6:
                    break
                Q = Q[m]
            if g["kind"] == "line":
                if d @ (g["p1"] - g["p0"]) < 0:
                    d = -d
                g["lc"], g["ld"] = c, d
            else:
                g["c"], g["r"] = c, r
        if len(G) > 1:
            G = _rejoin(G, closed, near)
        else:
            _finish(G[0]); G[0]["p0"] = G[0]["p1"] = G[0]["c"] + (G[0]["r"], 0)
    return G


def curves_text(G):
    rows = []
    for k, g in enumerate(G):
        if g["kind"] == "line":
            rows.append(f"{k+1}. 선 ({g['p0'][0]:.3f},{g['p0'][1]:.3f})→({g['p1'][0]:.3f},{g['p1'][1]:.3f}) 길이 {g['length']:.3f}")
        elif g["kind"] == "arc":
            rows.append(f"{k+1}. 호 중심({g['c'][0]:.3f},{g['c'][1]:.3f}) r{g['r']:.3f} {g['sweep']:+.1f}° "
                        f"({g['p0'][0]:.3f},{g['p0'][1]:.3f})→({g['p1'][0]:.3f},{g['p1'][1]:.3f})")
        else:
            rows.append(f"{k+1}. 원 중심({g['c'][0]:.3f},{g['c'][1]:.3f}) r{g['r']:.3f}")
    return "\n".join(rows)


def to_sketch(G, closed=True, hv_deg=0.3, tangent_deg=1.0, solve=True):
    """선 · 호 목록 → hutia_sketch.Sketch. 이웃 끝점끼리 일치 구속. 거의 수평 · 수직인 선(hv_deg 안)은 수평 · 수직,
    매끈하게 이어지는 선-호(tangent_deg 안)는 접함 구속도 건다. 돌려주는 것: (스케치, 풀이 성공, 잔차)."""
    import hutia_sketch as S
    sk = S.Sketch(); ends = []; ents = []
    for g in G:
        if g["kind"] == "line":
            li = sk.line(*g["p0"], *g["p1"]); a, b = sk.lines[li]; ents.append(("line", li))
            ang = math.degrees(math.atan2(*(g["p1"] - g["p0"])[::-1])) % 180
            if hv_deg and min(ang, 180 - ang) < hv_deg:
                sk.add("horizontal", li)
            elif hv_deg and abs(ang - 90) < hv_deg:
                sk.add("vertical", li)
        elif g["kind"] == "arc":
            if g["ccw"]:
                ai = sk.arc(*g["c"], *g["p0"], *g["p1"]); _, a, b = sk.arcs[ai]
            else:
                ai = sk.arc(*g["c"], *g["p1"], *g["p0"]); _, b, a = sk.arcs[ai]
            ents.append(("arc", sk.arcs[ai][0]))
        else:
            sk.circle(*g["c"], g["r"]); ents.append(("circle", len(sk.circles) - 1)); ends.append(None); continue
        ends.append((a, b))
    n = len(G)
    for k in range(n if closed else n - 1):
        e0, e1 = ends[k], ends[(k + 1) % n]
        if e0 is None or e1 is None or (k == n - 1 and n == 1):
            continue
        sk.add("coincident", e0[1], e1[0])
        A, B = G[k], G[(k + 1) % n]
        if tangent_deg and {A["kind"], B["kind"]} == {"line", "arc"}:
            L, C, Li, Ci = (A, B, ents[k][1], ents[(k + 1) % n][1]) if A["kind"] == "line" else (B, A, ents[(k + 1) % n][1], ents[k][1])
            p = A["p1"]; rad = (p - C["c"]) / (np.linalg.norm(p - C["c"]) or 1); dl = (L["p1"] - L["p0"]) / (L["length"] or 1)
            if abs(rad @ dl) < math.sin(math.radians(tangent_deg)):
                sk.add("tangent", Li, Ci)
    ok, err = sk.solve() if solve else (True, 0.0)
    return sk, ok, err


def section(V, T, origin, normal, xdir=None, tol=0.1, refine=True):
    """메시 단면 → 고리마다 dict(p2 점열, curves 선 · 호, closed). 카티아 DSE 「Planar Sections → Curve from Scans」."""
    out = []
    for L in section_mesh(V, T, origin, normal, xdir):
        if len(L["p2"]) < 2:
            continue
        G = fit_curves(L["p2"], L["closed"], tol)
        if refine and len(L["p2"]) >= 8:
            G = refine_curves(G, L["p2"], L["closed"], margin=2 * tol, near=10 * tol, iters=1)
        out.append(dict(p2=L["p2"], p3=L["p3"], closed=L["closed"], curves=G))
    return out


# ═════════ 3. 기본 형상 인식(영역 키우기 + 맞춤) ═════════
def region_grow(P, N, curv, k=12, angle_deg=12.0, curv_thr=None, min_pts=None):
    """매끈한 영역 나누기: 굽음 작은 점부터 씨앗, 이웃 법선이 angle_deg 안이면 같은 영역(법선 방향도 이어 맞춤).
    굽음 큰 점(모서리)은 영역에 들되 더 퍼뜨리지 않는다. → (영역 번호 배열(-1 = 없음), 방향 맞춘 법선)."""
    from scipy.spatial import cKDTree
    from collections import deque
    P = np.asarray(P, float); N = np.array(N, float); n = len(P)
    _, nb = cKDTree(P).query(P, k + 1, workers=-1); nb = nb[:, 1:]
    curv_thr = curv_thr if curv_thr is not None else max(4 * float(np.median(curv)), 0.004)
    min_pts = min_pts or max(30, n // 400)
    cosA = math.cos(math.radians(angle_deg))
    lab = np.full(n, -1); r = 0
    for s in np.argsort(curv):
        if lab[s] >= 0 or curv[s] > curv_thr:
            continue
        q = deque([s]); lab[s] = r; members = [s]
        while q:
            i = q.popleft()
            for j in nb[i]:
                if lab[j] >= 0:
                    continue
                d = N[i] @ N[j]
                if abs(d) >= cosA:
                    if d < 0:
                        N[j] = -N[j]
                    lab[j] = r; members.append(j)
                    if curv[j] <= curv_thr:
                        q.append(j)
        if len(members) < min_pts:
            lab[members] = -2   # 너무 작은 영역(다시 씨앗이 되지 않게)
        else:
            r += 1
    lab[lab == -2] = -1
    return lab, N


def fit_plane(P):
    c = P.mean(0); w, v = np.linalg.eigh(np.cov((P - c).T)); n = v[:, 0]
    return dict(kind="plane", normal=n, center=c, d=float(n @ c)), (P - c) @ n


def _perp(a):
    e = np.eye(3)[int(np.argmin(np.abs(a)))]; u = np.cross(a, e); u /= np.linalg.norm(u); return u, np.cross(a, u)


def _robust_ls(fun, x0, scale):
    from scipy.optimize import least_squares
    return least_squares(fun, x0, loss="soft_l1", f_scale=scale, method="trf", x_scale="jac", max_nfev=200).x


def fit_sphere(P, scale=0.05):
    m = P.mean(0); X = P - m
    A = np.c_[2 * X, np.ones(len(P))]; (cx, cy, cz, k), *_ = np.linalg.lstsq(A, (X ** 2).sum(1), rcond=None)
    c0 = m + (cx, cy, cz); r0 = math.sqrt(max(k + cx * cx + cy * cy + cz * cz, 1e-12))
    z = _robust_ls(lambda p: np.linalg.norm(P - p[:3], axis=1) - p[3], np.r_[c0, r0], scale)
    return dict(kind="sphere", center=z[:3], radius=abs(float(z[3]))), np.linalg.norm(P - z[:3], axis=1) - abs(z[3])


def _cyl_res(P, q, a, r):
    v = P - q; return np.linalg.norm(v - np.outer(v @ a, a), axis=1) - r


def fit_cylinder(P, N, scale=0.05):
    w, v = np.linalg.eigh(N.T @ N); a = v[:, 0]          # 법선은 축에 수직
    u1, u2 = _perp(a); Q = np.c_[P @ u1, P @ u2]
    c2, r, _ = _fit_circle(Q)
    q0 = c2[0] * u1 + c2[1] * u2 + (P @ a).mean() * a

    def f(p):
        aa = a + p[0] * u1 + p[1] * u2; aa = aa / np.linalg.norm(aa)
        return _cyl_res(P, q0 + p[2] * u1 + p[3] * u2, aa, p[4])
    z = _robust_ls(f, [0, 0, 0, 0, r], scale)
    aa = a + z[0] * u1 + z[1] * u2; aa /= np.linalg.norm(aa); q = q0 + z[2] * u1 + z[3] * u2
    h = (P - q) @ aa; q = q + aa * (h.min() + h.max()) / 2    # 축 위 점 = 영역 높이 가운데
    h = (P - q) @ aa
    return dict(kind="cylinder", axis=aa, center=q, radius=abs(float(z[4])), length=float(np.ptp(h))), f(z)


def _cone_res(P, apex, a, al):
    v = P - apex; h = v @ a; rho = np.linalg.norm(v - np.outer(h, a), axis=1)
    return rho * math.cos(al) - h * math.sin(al)


def fit_cone(P, N, scale=0.05):
    C = np.cov(N.T); w, v = np.linalg.eigh(C); a = v[:, 0]              # n·a = 일정
    apex, *_ = np.linalg.lstsq(N, np.einsum("ni,ni->n", N, P), rcond=None)
    if ((P - apex) @ a).mean() < 0:
        a = -a
    al = math.asin(min(abs(float((N @ a).mean())), 0.999))
    u1, u2 = _perp(a)

    def f(p):
        aa = a + p[0] * u1 + p[1] * u2; aa = aa / np.linalg.norm(aa)
        return _cone_res(P, apex + p[2:5], aa, p[5])
    z = _robust_ls(f, [0, 0, 0, 0, 0, al], scale)
    aa = a + z[0] * u1 + z[1] * u2; aa /= np.linalg.norm(aa); ap = apex + z[2:5]; al = float(z[5])
    if al < 0:
        al = -al
    h = (P - ap) @ aa
    return dict(kind="cone", axis=aa, apex=ap, half_angle=math.degrees(al),
                h_range=(float(h.min()), float(h.max())),
                r_range=(float(h.min() * math.tan(al)), float(h.max() * math.tan(al)))), f(z)


def fit_primitive(P, N, tol=0.05, kinds=("plane", "sphere", "cylinder", "cone")):
    """한 영역에 평면 · 구 · 원통 · 원뿔을 다 맞춰 보고, rms 가 tol 안(또는 가장 좋은 것의 1.15 배 안)인 것 중 가장 단순한 것.
    맞춘 뒤 3σ 넘는 점(모서리 점)은 빼고 한 번 더 맞춘다."""
    fits = {"plane": lambda P, N: fit_plane(P), "sphere": lambda P, N: fit_sphere(P, tol),
            "cylinder": lambda P, N: fit_cylinder(P, N, tol), "cone": lambda P, N: fit_cone(P, N, tol)}
    res = []
    Pall = P
    if len(P) > 6000:   # 맞춤은 6000 점으로(빠르게), 오차는 모든 점으로
        s = np.random.default_rng(0).choice(len(P), 6000, replace=False); P, N = P[s], N[s]
    for k in kinds:
        try:
            g, r = fits[k](P, N)
            s = 1.4826 * np.median(np.abs(r)) + 1e-9; m = np.abs(r) <= max(3 * s, tol)
            if m.sum() >= 10 and not m.all():
                g, _ = fits[k](P[m], N[m])
            r = _res_of(g, Pall); a = np.abs(r); inl = a <= max(3 * (1.4826 * np.median(a)), tol)
            g.update(rms=float(np.sqrt((r[inl] ** 2).mean())), max=float(a[inl].max()), inlier=float(inl.mean()), n=len(Pall))
            if g["kind"] == "cone" and g["half_angle"] < 0.3:
                continue
            res.append(g)
        except Exception:
            pass
    if not res:
        return None
    best = min(g["rms"] for g in res)
    for g in res:
        if g["rms"] <= max(tol, 1.15 * best) and g["inlier"] > 0.8:
            return g
    return min(res, key=lambda g: g["rms"])


def _res_of(g, P):
    if g["kind"] == "plane":
        return (P - g["center"]) @ g["normal"]
    if g["kind"] == "sphere":
        return np.linalg.norm(P - g["center"], axis=1) - g["radius"]
    if g["kind"] == "cylinder":
        return _cyl_res(P, g["center"], g["axis"], g["radius"])
    return _cone_res(P, g["apex"], g["axis"], math.radians(g["half_angle"]))


def detect_primitives(P, N=None, tol=0.05, k=12, angle_deg=12.0, curv_thr=None, min_pts=None):
    """점군 → 기본 형상 목록(큰 순). 한 줄: dict(kind, 치수…, rms, max, n, idx). 카티아 QSR 「Basic Surface Recognition」."""
    P = np.asarray(P, float)
    Ne, curv = estimate_normals(P, 16)
    N = Ne if N is None else np.asarray(N, float)
    lab, N2 = region_grow(P, N, curv, k, angle_deg, curv_thr, min_pts)
    out = []
    for r in range(lab.max() + 1):
        idx = np.flatnonzero(lab == r)
        g = fit_primitive(P[idx], N2[idx], tol)
        if g:
            g["idx"] = idx; out.append(g)
    merged = True   # 같은 면(한 평면 · 같은 축 원통 …)이 둘로 쪼개졌으면 합친다
    while merged:
        merged = False
        for i in range(len(out)):
            j = next((j for j in range(i + 1, len(out)) if _same(out[i], out[j], tol)), None)
            if j is not None:
                idx = np.r_[out[i]["idx"], out[j]["idx"]]
                g = fit_primitive(P[idx], N2[idx], tol, kinds=(out[i]["kind"],))
                if g:
                    g["idx"] = idx; out[i] = g; del out[j]; merged = True; break
    return sorted(out, key=lambda g: -g["n"])


def _same(g, h, tol):
    if g["kind"] != h["kind"]:
        return False
    t = 3 * tol
    if g["kind"] == "plane":
        return angle_between(g["normal"], h["normal"]) < 1.0 and abs((h["center"] - g["center"]) @ g["normal"]) < t
    if g["kind"] == "sphere":
        return np.linalg.norm(g["center"] - h["center"]) < t and abs(g["radius"] - h["radius"]) < t
    if g["kind"] == "cylinder":
        return (angle_between(g["axis"], h["axis"]) < 1.0 and line_dist(g["center"], g["axis"], h["center"]) < t
                and abs(g["radius"] - h["radius"]) < t)
    return (angle_between(g["axis"], h["axis"]) < 1.0 and np.linalg.norm(g["apex"] - h["apex"]) < 10 * t
            and abs(g["half_angle"] - h["half_angle"]) < 0.5)


def primitives_text(S):
    rows = []
    f = lambda v: "(" + ",".join(f"{x:.3f}" for x in v) + ")"
    for k, g in enumerate(S):
        e = f"rms {g['rms']:.3f} · 최대 {g['max']:.3f} · 점 {g['n']}"
        if g["kind"] == "plane":
            rows.append(f"{k+1}. 평면 법선{f(g['normal'])} 중심{f(g['center'])} — {e}")
        elif g["kind"] == "sphere":
            rows.append(f"{k+1}. 구 중심{f(g['center'])} r{g['radius']:.3f} — {e}")
        elif g["kind"] == "cylinder":
            rows.append(f"{k+1}. 원통 축{f(g['axis'])} 중심{f(g['center'])} r{g['radius']:.3f} 길이 {g['length']:.2f} — {e}")
        else:
            rows.append(f"{k+1}. 원뿔 축{f(g['axis'])} 꼭지{f(g['apex'])} 반각 {g['half_angle']:.3f}° "
                        f"r {g['r_range'][0]:.2f}~{g['r_range'][1]:.2f} — {e}")
    return "\n".join(rows)


def angle_between(a, b, line=True):
    c = abs(np.dot(a, b)) if line else np.dot(a, b)
    return math.degrees(math.acos(min(1.0, c / (np.linalg.norm(a) * np.linalg.norm(b)))))


def line_dist(q, a, p):
    """점 p 에서 축(q, a) 까지 거리."""
    a = np.asarray(a, float) / np.linalg.norm(a); v = np.asarray(p, float) - q
    return float(np.linalg.norm(v - (v @ a) * a))


# ═════════ 4. 회전체 재구성 ═════════
def find_axis(P, N, curv=None, iters=4):
    """회전 축: 회전면의 법선 선은 모두 축과 만난다 → 플뤼커 좌표로 Σ(n·ā + (p×n)·a)² 최소(|a|=1).
    굽음 큰 점(모서리)은 빼고, 많이 어긋나는 점은 깎으며 되풀이. → (축 위 점 q — 점군 가운데의 발, 방향 a, 남은 점 비율)."""
    P = np.asarray(P, float); N = np.asarray(N, float)
    m = np.ones(len(P), bool) if curv is None else curv <= max(4 * np.median(curv), 0.004)
    c0 = P.mean(0); X = P - c0; w = m.astype(float)
    for _ in range(iters):
        U = np.cross(X, N) * np.sqrt(w)[:, None]; Vn = N * np.sqrt(w)[:, None]
        BtB = Vn.T @ Vn + 1e-9 * np.eye(3); BtA = Vn.T @ U
        S = U.T @ U - BtA.T @ np.linalg.solve(BtB, BtA)
        ev, evec = np.linalg.eigh(S); a = evec[:, 0]
        ab = -np.linalg.solve(BtB, BtA @ a)
        r = np.abs(N @ ab + np.cross(X, N) @ a)
        thr = 3 * np.median(r[w > 0]) + 1e-9
        w = (m & (r <= thr)).astype(float)
    q = np.cross(a, ab) + c0
    q = q + ((P.mean(0) - q) @ a) * a
    if np.argmax(np.abs(a)) >= 0 and a[np.argmax(np.abs(a))] < 0:
        a = -a
    return q, a, float(w.mean())


def meridian(P, q, a):
    """점 → (ρ 축에서 거리, h 축 따라 높이)."""
    v = np.asarray(P, float) - q; h = v @ a
    return np.c_[np.linalg.norm(v - np.outer(h, a), axis=1), h]


def _profile_loops(R, cell):
    """(ρ,h) 점 → 칸 그림 → 축 쪽 닫고 안을 채움 → 윤곽 고리들(바깥 쪽으로 약 반 칸 떠 있음)."""
    from scipy import ndimage
    import contourpy
    rho, h = R[:, 0], R[:, 1]
    pad = 4
    x0 = -pad * cell; y0 = h.min() - pad * cell
    nx = int((rho.max() - x0) / cell) + pad + 1; ny = int((h.max() - y0) / cell) + pad + 1
    img = np.zeros((ny, nx), bool)
    img[((h - y0) / cell).astype(int), ((rho - x0) / cell).astype(int)] = True
    img = ndimage.binary_dilation(img, iterations=1)
    near = rho < 3 * cell
    if near.any():   # 축에 닿는 뚜껑 사이를 축 선으로 닫음
        ya, yb = int((h[near].min() - y0) / cell), int((h[near].max() - y0) / cell)
        img[ya:yb + 1, pad - 2:pad + 1] = True
    fill = ndimage.binary_fill_holes(img)
    sm = ndimage.gaussian_filter(fill.astype(float), 0.7)
    xs = x0 + (np.arange(nx) + 0.5) * cell; ys = y0 + (np.arange(ny) + 0.5) * cell
    lines = contourpy.contour_generator(x=xs, y=ys, z=sm).lines(0.5)
    loops = [L for L in lines if len(L) > 8 and np.linalg.norm(L[0] - L[-1]) < 1e-6]
    return loops


def _resample(L, step):
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(L, axis=0), axis=1))]
    t = np.arange(0, d[-1], step)
    return np.c_[np.interp(t, d, L[:, 0]), np.interp(t, d, L[:, 1])]


def profile_from_points(R, tol=0.05, cell=None):
    """자오선 점(ρ,h) → 닫힌 단면 곡선(선 · 호) 목록들. 거친 윤곽으로 짜임을 잡고, 원 점으로 치수를 다시 맞춘다."""
    R = np.asarray(R, float)
    span = float(max(np.ptp(R[:, 0]), np.ptp(R[:, 1]), 1.0))
    cell = cell or max(span / 400, 0.05)
    loops = _profile_loops(R, cell)
    out = []
    for L in loops:
        if abs(0.5 * np.sum(L[:-1, 0] * L[1:, 1] - L[1:, 0] * L[:-1, 1])) < 25 * cell * cell:
            continue
        C = _resample(L[:-1], cell)
        G = fit_curves_corners(C, tol=0.75 * cell)
        G = _drop_tiny(G, 2 * cell)
        for g in G:   # 축 선(ρ≈0 에 놓인 선)은 ρ=0 으로 고정
            if g["kind"] == "line" and max(g["p0"][0], g["p1"][0]) < 3 * cell and abs(g["ld"][0]) < 0.05:
                g.update(axis=True, lc=np.array([0.0, g["lc"][1]]), ld=np.array([0.0, 1.0 if g["ld"][1] > 0 else -1.0]))
        G = _rejoin(G, True, 6 * cell)
        out.append(G)
    # 원 점으로 치수 다시 — 점은 가장 가까운 고리에
    if len(out) > 1:
        D = np.stack([np.min(np.stack([_dist_to(g, R) for g in G], 1), 1) for G in out], 1); own = D.argmin(1)
    else:
        own = np.zeros(len(R), int)
    for i, G in enumerate(out):
        out[i] = refine_curves(G, R[own == i], True, margin=3 * cell, near=6 * cell, iters=3)
        for g in out[i]:
            for k in ("p0", "p1"):
                g[k][0] = max(g[k][0], 0.0)
            _finish(g)
    return out


def _drop_tiny(G, lmin):
    """거친 윤곽 모서리에 생긴 아주 짧은 곡선(칸 크기 둥글림)은 빼고 이웃끼리 잇는다."""
    k = 0
    while len(G) > 3 and k < len(G):
        g = G[k]
        if g["length"] < lmin and (g["kind"] == "arc" and g["r"] < lmin or g["kind"] == "line"):
            del G[k]; continue
        k += 1
    return G


def _wire_xz(G):
    """(ρ,h) 곡선 → XZ 평면 철사(x=ρ, z=h)."""
    import cadquery as cq
    V = lambda p: cq.Vector(float(p[0]), 0.0, float(p[1]))
    E = []
    for g in G:
        if g["kind"] == "line":
            if g["length"] > 1e-6:
                E.append(cq.Edge.makeLine(V(g["p0"]), V(g["p1"])))
        elif g["kind"] == "arc":
            E.append(cq.Edge.makeThreePointArc(V(g["p0"]), V(g["mid"]), V(g["p1"])))
        else:
            E.append(cq.Edge.makeCircle(g["r"], V(g["c"]), cq.Vector(0, 1, 0)))
    return cq.Wire.assembleEdges(E)


def revolve_profile(loops, q=(0, 0, 0), a=(0, 0, 1)):
    """단면 고리들(ρ,h) → 축(q, a) 둘레 360° 회전 입체. 다른 고리 안에 든 고리는 빈 곳으로 뺀다."""
    import cadquery as cq
    from matplotlib.path import Path
    areas = [abs(_area(G)) for G in loops]
    order = np.argsort(areas)[::-1]; solid = None
    for i in order:
        G = loops[i]; w = _wire_xz(G)
        s = cq.Solid.revolve(w, [], 360, cq.Vector(0, 0, 0), cq.Vector(0, 0, 1))
        inside = any(areas[j] > areas[i] and Path(np.array([g["p0"] for g in loops[j]])).contains_point(G[0]["p0"] * 0.999 + 1e-6)
                     for j in range(len(loops)))
        solid = s if solid is None else (solid.cut(s) if inside else solid.fuse(s))
    a = np.asarray(a, float); a /= np.linalg.norm(a); u, _ = _perp(a)
    pl = cq.Plane(origin=tuple(map(float, q)), xDir=tuple(map(float, u)), normal=tuple(map(float, a)))
    return solid.moved(cq.Location(pl))


def _area(G):
    P = []
    for g in G:
        P.append(g["p0"])
        if g["kind"] == "arc":
            P.append(g["mid"])
    P = np.array(P)
    return 0.5 * float(np.sum(P[:, 0] * np.roll(P[:, 1], -1) - np.roll(P[:, 0], -1) * P[:, 1]))


def reconstruct_revolve(P, tol=0.05, voxel=None, N=None):
    """회전체 점군 → dict(axis_point, axis, loops(단면 선 · 호), solid, sketches, R(자오선 점)).
    카티아 QSR 쪽: 축 찾기 → 자오선 단면 → 곡선 맞춤 → 회전(Shaft). 원액기 스크류 몸통 · 드럼 · 축처럼."""
    P = np.asarray(P, float)
    span = float(np.ptp(P, 0).max())
    voxel = voxel or span / 250
    Pd = voxel_downsample(P, voxel)
    Nd, cd = estimate_normals(Pd, 20)
    q, a, used = find_axis(Pd, Nd, cd)
    R = meridian(P, q, a)
    hmin = R[:, 1].min(); q = q + hmin * a; R[:, 1] -= hmin      # 축 원점을 맨 아래로
    loops = profile_from_points(R, tol)
    sol = revolve_profile(loops, q, a)
    sk = [to_sketch(G, True)[0] for G in loops]
    return dict(axis_point=q, axis=a, axis_used=used, loops=loops, solid=sol, sketches=sk, R=R)


# ═════════ 5. 편차 지도 ═════════
def deviation(shape, P, lin=0.003, ang=0.05):
    """점마다 재구성 입체 겉면까지 거리(+ 바깥 / − 안). → (거리 배열, 요약 dict(mean · rms · max · p95 · signed_mean))."""
    import vtk
    from vtkmodules.util import numpy_support as ns
    import cadquery as cq, hutia_fastmesh as FM
    pd = FM.polydata(cq.Workplane().add(shape), lin, ang)
    f = vtk.vtkImplicitPolyDataDistance(); f.SetInput(pd)
    X = np.ascontiguousarray(np.asarray(P, float))
    try:
        out = vtk.vtkDoubleArray(); f.FunctionValue(ns.numpy_to_vtk(X, deep=True), out)
        d = ns.vtk_to_numpy(out).copy()
        if len(d) != len(X):
            raise ValueError
    except Exception:
        d = np.array([f.EvaluateFunction(*p) for p in X])
    a = np.abs(d)
    return d, dict(n=len(d), mean=float(a.mean()), rms=float(np.sqrt((d ** 2).mean())), max=float(a.max()),
                   p95=float(np.percentile(a, 95)), signed_mean=float(d.mean()))


def _font():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    for f in ("Malgun Gothic", "NanumGothic", "AppleGothic"):
        if any(f == x.name for x in font_manager.fontManager.ttflist):
            plt.rcParams["font.family"] = f; break
    plt.rcParams["axes.unicode_minus"] = False
    return plt


def deviation_png(P, d, path, title="편차 지도", lim=None, stats=None, max_pts=40000):
    """색 편차 지도 PNG: 왼쪽 3D 점(빨강 = 바깥으로 남음, 파랑 = 안으로 모자람), 오른쪽 |편차| 분포(평균 · 95% · 최대)."""
    plt = _font()
    P = np.asarray(P); d = np.asarray(d)
    if len(P) > max_pts:
        k = np.random.default_rng(0).choice(len(P), max_pts, replace=False); P, d = P[k], d[k]
    a = np.abs(d); lim = lim or max(float(np.percentile(a, 99.5)), 1e-3)
    fig = plt.figure(figsize=(12, 5.4), dpi=110)
    ax = fig.add_subplot(1, 2, 1, projection="3d")
    sc = ax.scatter(P[:, 0], P[:, 1], P[:, 2], c=d, cmap="RdBu_r", vmin=-lim, vmax=lim, s=1.2, linewidths=0)
    rng = np.ptp(P, 0).max() / 2; c = (P.max(0) + P.min(0)) / 2
    ax.set_xlim(c[0] - rng, c[0] + rng); ax.set_ylim(c[1] - rng, c[1] + rng); ax.set_zlim(c[2] - rng, c[2] + rng)
    ax.set_xlabel("x"); ax.set_ylabel("y"); ax.set_zlabel("z"); ax.set_title(title)
    cb = fig.colorbar(sc, ax=ax, shrink=0.7, pad=0.08); cb.set_label("편차 mm (+ 바깥 · − 안)")
    ax2 = fig.add_subplot(1, 2, 2)
    ax2.hist(a, bins=60, color="#5b7db1")
    s = stats or dict(mean=a.mean(), p95=np.percentile(a, 95), max=a.max())
    for v, nm, col in ((s["mean"], "평균", "#2a9d8f"), (s["p95"], "95%", "#e9a23b"), (s["max"], "최대", "#c0392b")):
        ax2.axvline(v, color=col, lw=1.6); ax2.text(v, ax2.get_ylim()[1] * 0.92, f" {nm} {v:.4f}", color=col, rotation=90, va="top", fontsize=9)
    ax2.set_xlabel("|편차| mm"); ax2.set_ylabel("점 수"); ax2.set_title(f"점 {len(a)}개 · 평균 {s['mean']:.4f} · 95% {s['p95']:.4f} · 최대 {s['max']:.4f} mm")
    fig.tight_layout(); os.makedirs(os.path.dirname(path) or ".", exist_ok=True); fig.savefig(path); plt.close(fig)
    return path


def curves_png(sections_or_loops, path, title="단면 맞춤", points=None):
    """단면 점 + 맞춘 선(파랑) · 호(빨강) PNG."""
    plt = _font()
    fig, ax = plt.subplots(figsize=(7, 7), dpi=110)
    if points is not None:
        Pp = np.asarray(points)
        if len(Pp) > 30000:
            Pp = Pp[np.random.default_rng(0).choice(len(Pp), 30000, replace=False)]
        ax.scatter(Pp[:, 0], Pp[:, 1], s=0.5, c="#bbbbbb", linewidths=0)
    nl = na = 0
    for G in sections_or_loops:
        for g in G:
            if g["kind"] == "line":
                ax.plot(*np.c_[g["p0"], g["p1"]], color="#1f5fa8", lw=1.6); nl += 1
            else:
                a0 = math.atan2(*(g["p0"] - g["c"])[::-1]); sw = math.radians(g.get("sweep", 360.0))
                t = a0 + np.linspace(0, sw, 60)
                ax.plot(g["c"][0] + g["r"] * np.cos(t), g["c"][1] + g["r"] * np.sin(t), color="#c0392b", lw=1.8); na += 1
            ax.plot(*g["p0"], "k.", ms=4)
    ax.set_aspect("equal"); ax.grid(alpha=0.3); ax.set_title(f"{title} — 선 {nl} · 호/원 {na}")
    fig.tight_layout(); os.makedirs(os.path.dirname(path) or ".", exist_ok=True); fig.savefig(path); plt.close(fig)
    return path


def primitives_png(P, S, path, title="기본 형상 인식"):
    plt = _font()
    fig = plt.figure(figsize=(7, 6.5), dpi=110); ax = fig.add_subplot(projection="3d")
    cols = plt.get_cmap("tab10")
    for k, g in enumerate(S):
        X = P[g["idx"]][:: max(1, len(g["idx"]) // 4000)]
        lab = {"plane": "평면", "sphere": "구", "cylinder": "원통", "cone": "원뿔"}[g["kind"]]
        r = g.get("radius"); txt = f"{lab}" + (f" r{r:.2f}" if r else "") + (f" {g['half_angle']:.1f}°" if g["kind"] == "cone" else "")
        ax.scatter(X[:, 0], X[:, 1], X[:, 2], s=1, color=cols(k % 10), label=txt)
    rng = np.ptp(P, 0).max() / 2; c = (P.max(0) + P.min(0)) / 2
    ax.set_xlim(c[0] - rng, c[0] + rng); ax.set_ylim(c[1] - rng, c[1] + rng); ax.set_zlim(c[2] - rng, c[2] + rng)
    ax.legend(markerscale=6, fontsize=8, loc="upper left"); ax.set_title(title)
    fig.tight_layout(); os.makedirs(os.path.dirname(path) or ".", exist_ok=True); fig.savefig(path); plt.close(fig)
    return path


def export_stl(shape, path, tol=0.005, ang=0.05):
    shape.exportStl(path, tolerance=tol, angularTolerance=ang, relative=False)
    return path


def scan_pipeline(path, tol=0.05, out_dir=None, sample=40000):
    """STL/점군 하나 → 거르기 → 기본 형상 · (회전체면) 재구성 · 편차. 요약 글과 PNG."""
    out_dir = out_dir or OUT
    if path.lower().endswith(".stl"):
        V, T = read_stl(path); P, _ = sample_mesh(V, T, sample, 0)
    else:
        P = read_points(path); P = P[0] if isinstance(P, tuple) else P
    P = P[remove_outliers(P)]
    S = detect_primitives(voxel_downsample(P, np.ptp(P, 0).max() / 200), tol=tol)
    rows = ["## 기본 형상", primitives_text(S)]
    rev = reconstruct_revolve(P, tol)
    d, st = deviation(rev["solid"], P)
    base = os.path.splitext(os.path.basename(path))[0]
    png = deviation_png(P, d, os.path.join(out_dir, base + "_deviation.png"), base + " 편차", stats=st)
    rows += ["## 회전체 재구성", f"축 {np.round(rev['axis'], 4)} 점 {np.round(rev['axis_point'], 3)} 부피 {rev['solid'].Volume():.1f}",
             curves_text(rev["loops"][0]) if rev["loops"] else "", f"편차 {st}", png]
    return "\n".join(rows)


if __name__ == "__main__":   # python hutia_reverse_more.py 스캔.stl|점군.xyz [허용오차]
    import sys
    print(scan_pipeline(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 0.05))
