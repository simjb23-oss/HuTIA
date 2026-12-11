# 휴티아 접촉 해석(마찰 없음 · 작은 변형) — 담당: 김호철(0.8 5차). 몸 둘을 hutia_fem_tet 의 2차 사면체로 따로 짜서 한 식으로 푼다.
#   접촉: 슬레이브 면(몸 A)의 절점 → 마스터 면(몸 B) 삼각형에 수직으로 내린 점. 틈 g = g0 + n·(u_s − Σ N_i u_i) ≥ 0, 누르는 힘 λ ≥ 0.
#   풀이: K 를 한 번 분해(대칭 모드) → Z = K⁻¹Cᵀ(후보 절점 수만큼) → 작은 밀집 문제 S λ = −(g0 + C u0) 를 활성 집합으로(λ<0 빼고, 파고든 것 넣고).
#   격자: 접촉 둘레에 refine=[(점, h)…] 로 작은 격자(Netgen RestrictH). 대칭면은 symmetry=[(몸, 면, 축 0|1|2)] 로 그 방향만 묶는다.
#   누르기: 힘 하중(loads) 또는 변위 누르기(press=[(몸, 면, [ux|None, uy|None, uz|None])]) — 몸 하나가 접촉으로만 받쳐질 때는 변위 누르기.
#   결과: contact_force_N(λ 합) · max_pressure · contact_radius · 몸마다 max_vm, 화면용 _bodies[i]["mesh", "U", "vm"].
import math
import os
import tempfile
import time
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla

import hutia_fem as F
import hutia_fem_tet as TT


def mesh_refined(solid, h, refine=()):
    """TT.mesh 와 같되 refine=[((x,y,z), h_local)…] 둘레를 잘게."""
    from netgen.occ import OCCGeometry
    import netgen.meshing as ngm
    fd, path = tempfile.mkstemp(suffix=".brep", prefix="hutia_ct_")
    os.close(fd)
    try:
        (solid.val() if hasattr(solid, "val") else solid).exportBrep(path)
        geo = OCCGeometry(path)
        mp = ngm.MeshingParameters(maxh=float(h), grading=0.2)
        for p, hl in refine:
            mp.RestrictH(x=float(p[0]), y=float(p[1]), z=float(p[2]), h=float(hl))
        m = geo.GenerateMesh(mp)
        m.SecondOrder()
    finally:
        try: os.remove(path)
        except OSError: pass
    xyz = np.array(m.Coordinates(), float)
    conn = m.Elements3D().NumPy()["nodes"].astype(np.int64) - 1
    if not len(conn):
        raise RuntimeError("Netgen 이 3D 요소를 하나도 만들지 못했습니다(닫힌 입체가 아님)")
    S = m.Elements2D().NumPy()
    return TT.TetMesh(xyz, conn, S["nodes"].astype(np.int64) - 1, S["index"].astype(np.int64) - 1, h)


def disc_points(center, normal, radius, h, rings=8):
    """접촉 둘레 refine 점 — center 둘레 반지름 radius 원판(법선 normal)에 고르게."""
    c = np.asarray(center, float); n = np.asarray(normal, float); n = n / np.linalg.norm(n)
    a = np.cross(n, [1, 0, 0] if abs(n[0]) < 0.9 else [0, 1, 0]); a /= np.linalg.norm(a); b = np.cross(n, a)
    out = [(c, h)]
    for r in np.linspace(radius / rings, radius, rings):
        k = max(6, int(2 * math.pi * r / h))
        for t in np.linspace(0, 2 * math.pi, k, endpoint=False):
            out.append((c + r * (math.cos(t) * a + math.sin(t) * b), h))
    return out


def _stress_tensor_nodes(mesh, U, E, nu):
    """꼭짓점 응력 텐서(σxx, σyy, σzz, τxy, τyz, τzx) → 꼭짓점 절점 평균 (n, 6)."""
    D = F._D(nu) * E
    corners = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)]
    X = mesh.xyz[mesh.conn]; Ue = U.reshape(-1, 3)[mesh.conn]
    n = len(mesh.xyz); acc = np.zeros((n, 6)); cnt = np.zeros(n)
    for c, xi in enumerate(corners):
        dNr = TT._dN10(xi)
        J = np.einsum("mki,kj->mij", X, dNr)
        dN = np.einsum("kj,mji->mki", dNr, np.linalg.inv(J))
        g = np.einsum("mki,mkj->mij", Ue, dN)  # (m,3,3) du_i/dx_j
        eps = np.stack([g[:, 0, 0], g[:, 1, 1], g[:, 2, 2], g[:, 0, 1] + g[:, 1, 0], g[:, 1, 2] + g[:, 2, 1], g[:, 2, 0] + g[:, 0, 2]], 1)
        sig = eps @ D.T
        idx = mesh.conn[:, c]
        np.add.at(acc, idx, sig); np.add.at(cnt, idx, 1)
    out = np.full((n, 6), np.nan)
    m = cnt > 0
    out[m] = acc[m] / cnt[m, None]
    return out


def _master_tris(mesh, fidx):
    T = mesh.tris[mesh.tri_face == fidx]
    if not len(T):
        raise RuntimeError("마스터 면에 격자가 없습니다")
    return T


def _project(p, T, xyz, order):
    """점 p 를 6절점 삼각형 묶음 T 에 수직으로 내림(꼭짓점 삼각형 평면 기준). 돌려줌 (삼각형 번호, (L2, L3), 바깥 법선 n, 내린 점)."""
    A = xyz[T[:, 0]]; B = xyz[T[:, 1]]; C = xyz[T[:, 2]]
    e1 = B - A; e2 = C - A
    nn = np.cross(e1, e2); nl = np.linalg.norm(nn, axis=1); nn = nn / nl[:, None]
    d = p - A
    # 평면 좌표 (L2, L3)
    d11 = (e1 * e1).sum(1); d12 = (e1 * e2).sum(1); d22 = (e2 * e2).sum(1)
    r1 = (d * e1).sum(1); r2 = (d * e2).sum(1)
    den = d11 * d22 - d12 * d12
    l2 = (d22 * r1 - d12 * r2) / den; l3 = (d11 * r2 - d12 * r1) / den; l1 = 1 - l2 - l3
    out = np.minimum(np.minimum(l1, l2), l3)  # 안이면 ≥ 0
    dist = np.abs((d * nn).sum(1))
    score = np.where(out >= -1e-9, dist, dist + 1e6 * (-out))
    k = int(np.argmin(score))
    L2 = float(np.clip(l2[k], 0, 1)); L3 = float(np.clip(l3[k], 0, 1 - L2))
    N = TT._N6(L2, L3, order)
    q = N @ xyz[T[k]]
    return k, N, nn[k], q


def run_contact(bodies, pairs, fixed=(), symmetry=(), loads=(), press=(), gap_max=None, title="휴티아 접촉 해석", png=None, max_iter=50):
    """bodies = [{"solid", "material", "h", "refine"}…] · pairs = [(슬레이브 몸, 슬레이브 면, 마스터 몸, 마스터 면)]
    fixed = [(몸, 면)] · symmetry = [(몸, 면, 축)] · loads = [(몸, {"face", "force"|"pressure", "dir"})] · press = [(몸, 면, [ux, uy, uz])]."""
    t0 = time.time()
    vb = os.environ.get("HUTIA_CT_VERBOSE")
    def say(*a):
        if vb: print(f"[접촉 {time.time() - t0:6.1f}s]", *a, flush=True)
    meshes, mats, offs = [], [], [0]
    for b in bodies:
        h = b.get("h") or TT.auto_h(b["solid"])[0]
        m = mesh_refined(b["solid"], h, b.get("refine") or ())
        TT._check_faces(b["solid"], m)
        meshes.append(m); mats.append(F.MATERIALS[b["material"]] if isinstance(b["material"], str) else b["material"])
        offs.append(offs[-1] + len(m.xyz))
    n = offs[-1]; ndof = 3 * n
    say("격자", [len(m.conn) for m in meshes])
    Ks, warn = [], []
    for m, mt in zip(meshes, mats):
        K, bad = TT._stiffness(m, mt["E"], mt["nu"])
        if bad:
            warn.append(f"뒤집힌 요소 {bad}개")
        Ks.append(K)
    K = sp.block_diag(Ks, format="csr")
    fv = np.zeros(ndof); ud = {}  # 묶은 자유도 → 값
    for bi, face in fixed:
        k = TT._face_index(bodies[bi]["solid"], face)
        for nd in np.unique(meshes[bi].tris[meshes[bi].tri_face == k]) + offs[bi]:
            for a in range(3): ud[3 * nd + a] = 0.0
    for bi, face, ax in symmetry:
        k = TT._face_index(bodies[bi]["solid"], face)
        for nd in np.unique(meshes[bi].tris[meshes[bi].tri_face == k]) + offs[bi]:
            ud[3 * nd + ax] = 0.0
    for bi, face, uvec in press:
        k = TT._face_index(bodies[bi]["solid"], face)
        for nd in np.unique(meshes[bi].tris[meshes[bi].tri_face == k]) + offs[bi]:
            for a in range(3):
                if uvec[a] is not None: ud[3 * nd + a] = float(uvec[a])
    for bi, ld in loads:
        m = meshes[bi]; order = TT._tri_order(m)
        k = TT._face_index(bodies[bi]["solid"], ld["face"])
        sign = TT._face_sign(bodies[bi]["solid"], ld["face"], m, k, order)
        T, f, _ = TT._face_loads(m, k, order, ld["face"], ld, sign)
        for a in range(3):
            np.add.at(fv, 3 * (T.ravel() + offs[bi]) + a, f[:, :, a].ravel())
    used = np.zeros(n, bool)
    for bi, m in enumerate(meshes):
        used[m.conn.ravel() + offs[bi]] = True
    for nd in np.flatnonzero(~used):
        for a in range(3): ud[3 * nd + a] = 0.0
    dd = np.array(sorted(ud), np.int64); dv = np.array([ud[i] for i in dd])
    free = np.setdiff1d(np.arange(ndof), dd)
    # 접촉 후보
    rows = []  # (슬레이브 전역 절점, [(전역 절점, 무게)], n, g0)
    for si, sface, mi, mface in pairs:
        ms, mm = meshes[si], meshes[mi]
        ks = TT._face_index(bodies[si]["solid"], sface); km = TT._face_index(bodies[mi]["solid"], mface)
        Tm = _master_tris(mm, km); order = TT._tri_order(mm)
        snodes = np.unique(ms.tris[ms.tri_face == ks])
        size = np.ptp(mm.xyz, 0).max()
        gmax = gap_max if gap_max is not None else 0.05 * size
        # 바깥 법선 방향 맞추기(마스터 면 바깥 = 슬레이브 쪽)
        sign = TT._face_sign(bodies[mi]["solid"], mface, mm, km, order)
        for s in snodes:
            p = ms.xyz[s]
            k, N, nrm, q = _project(p, Tm, mm.xyz, order)
            # 꼭짓점 삼각형 법선은 Netgen 방향 — 바깥 쪽으로
            nrm = nrm * sign
            g0 = float((p - q) @ nrm)
            if g0 > gmax:
                continue
            rows.append((s + offs[si], [(int(Tm[k][j]) + offs[mi], float(N[j])) for j in range(6)], nrm, g0))
    if not rows:
        raise RuntimeError("접촉 후보 절점이 없습니다(두 면이 너무 멀거나 면을 잘못 골랐음)")
    nc = len(rows)
    say("후보", nc)
    ri, ci, vv = [], [], []
    g0 = np.zeros(nc)
    for r, (s, mw, nrm, g) in enumerate(rows):
        for a in range(3):
            ri.append(r); ci.append(3 * s + a); vv.append(nrm[a])
            for nd, w in mw:
                ri.append(r); ci.append(3 * nd + a); vv.append(-w * nrm[a])
        g0[r] = g
    C = sp.csr_matrix((vv, (ri, ci)), shape=(nc, ndof))
    t1 = time.time()
    # 몸끼리는 접촉으로만 이어지므로 K 는 몸마다 따로 분해(한꺼번에 하면 채움이 커져 몇 배 느림)
    body_of = np.searchsorted(np.array(offs[1:]), free // 3, side="right")
    blocks = []
    for bi in range(len(bodies)):
        sel = np.flatnonzero(body_of == bi)
        if not len(sel):
            continue
        fb = free[sel]
        lub = spla.splu(K[fb][:, fb].tocsc(), permc_spec="MMD_AT_PLUS_A", diag_pivot_thresh=0.0, options=dict(SymmetricMode=True))
        blocks.append((sel, lub))

    class _LU:
        @staticmethod
        def solve(b):
            x = np.zeros_like(b, dtype=float)
            for sel, lub in blocks:
                x[sel] = lub.solve(np.ascontiguousarray(b[sel]))
            return x
    lu = _LU()
    U0 = np.zeros(ndof); U0[dd] = dv
    rhs = fv[free] - K[free][:, dd] @ dv
    U0[free] = lu.solve(rhs)
    say("K 분해 · u0", len(free))
    Cf = C[:, free].toarray().T  # (nfree, nc)
    Z = lu.solve(Cf)  # K⁻¹ Cᵀ
    S = C[:, free] @ Z  # (nc, nc)
    gfree = g0 + C @ U0  # 접촉 없이 풀었을 때 틈
    say("Z · S")
    act = gfree < 0
    lam = np.zeros(nc)
    for it in range(max_iter):
        lam[:] = 0
        if act.any():
            A = np.flatnonzero(act)
            lam[A] = np.linalg.solve(S[np.ix_(A, A)], -gfree[A])
        g = gfree + S @ lam
        new = act.copy()
        new[act & (lam < -1e-12 * max(1.0, np.abs(lam).max()))] = False
        new[~act & (g < -1e-9 * max(1.0, np.abs(g0).max() + 1e-6))] = True
        if (new == act).all():
            break
        act = new
    else:
        warn.append(f"접촉 활성 집합이 {max_iter}회 안에 안 정해짐")
    t_solve = time.time() - t1
    say("활성 집합", it + 1, int(act.sum()))
    U = U0.copy(); U[free] += Z @ lam
    # 결과
    Fc = sum(lam[r] * rows[r][2] for r in range(nc))
    out_b = []
    for bi, (m, mt) in enumerate(zip(meshes, mats)):
        Ub = U[3 * offs[bi]: 3 * offs[bi + 1]]
        vm_e, vm_n, _ = TT._stress(m, Ub, mt["E"], mt["nu"])
        out_b.append({"mesh": m, "U": Ub, "vm": vm_e, "vm_node": vm_n, "sig": _stress_tensor_nodes(m, Ub, mt["E"], mt["nu"]),
                      "max_vm": float(np.nanmax(vm_n)), "n_elem": int(len(m.conn))})
    sl = np.array([rows[r][0] for r in range(nc)])
    xyz_all = np.concatenate([m.xyz for m in meshes])
    act_pts = xyz_all[sl[act]] if act.any() else np.zeros((0, 3))
    res = {
        "kind": "contact", "n_contact_nodes": int(act.sum()), "n_candidates": int(nc), "iterations": it + 1,
        "contact_force_N": np.round(Fc, 6).tolist(), "contact_force_abs_N": float(np.linalg.norm(Fc)),
        "n_elem": int(sum(len(m.conn) for m in meshes)), "max_vm": float(max(b["max_vm"] for b in out_b)),
        "min_gap": float((gfree + S @ lam).min()),
        "time_s": round(time.time() - t0, 2), "solve_s": round(t_solve, 2), "warnings": warn,
        "bodies": [{"material": b["material"] if isinstance(b["material"], str) else "사용자", "max_vm": ob["max_vm"], "n_elem": ob["n_elem"]}
                   for b, ob in zip(bodies, out_b)],
    }
    res["_bodies"], res["_lam"], res["_active_pts"], res["_rows"], res["_act"], res["_U"], res["_offs"] = out_b, lam, act_pts, rows, act, U, offs
    if png:
        res["png"] = plot(res, png, title)
    return res


def pressure_on(res, bi, face_pts_mask=None):
    """몸 bi 겉면 절점의 수직 응력 −σzz(누르는 압력, z 법선 면에서) — 접촉 압력 보기용."""
    sig = res["_bodies"][bi]["sig"]
    return -sig[:, 2]


def plot(res, path, title, view=(30, -60)):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    fig = plt.figure(figsize=(12, 5.4), dpi=110)
    ax = fig.add_subplot(121, projection="3d")
    vmax = res["max_vm"]
    cmap = plt.get_cmap("jet"); norm = matplotlib.colors.Normalize(0, vmax)
    el, az = np.radians(view[0]), np.radians(view[1])
    eye = np.array([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)])
    allP = []
    for b in res["_bodies"]:
        m = b["mesh"]; tris, _ = TT._boundary_tris(m)
        vn = b["vm_node"].copy()
        for k, (a, c) in enumerate(TT._PAIRS):
            vn[m.conn[:, 4 + k]] = (b["vm_node"][m.conn[:, a]] + b["vm_node"][m.conn[:, c]]) / 2
        P = m.xyz; o = np.argsort(P[tris].mean(1) @ eye)
        ax.add_collection3d(Poly3DCollection(P[tris[o]], facecolors=cmap(norm(np.nan_to_num(vn[tris[o]].mean(1)))), edgecolors="none"))
        allP.append(P)
    P = np.concatenate(allP); lo, hi = P.min(0), P.max(0); c = (lo + hi) / 2; r = (hi - lo).max() / 2
    ax.set_xlim(c[0] - r, c[0] + r); ax.set_ylim(c[1] - r, c[1] + r); ax.set_zlim(c[2] - r, c[2] + r)
    ax.view_init(*view); ax.set_box_aspect((1, 1, 1))
    sm = plt.cm.ScalarMappable(norm=norm, cmap=cmap); sm.set_array([])
    fig.colorbar(sm, ax=ax, shrink=0.6, label="von Mises (MPa)")
    ax.set_title(f"{title}\n접촉힘 {res['contact_force_abs_N']:.1f} N · 최대 응력 {vmax:.0f} MPa", fontsize=9)
    ax2 = fig.add_subplot(122)
    if "_plot_r" in res:
        ax2.plot(res["_plot_r"][0], res["_plot_r"][1], ".", ms=4, label="FEM 접촉 압력(아래 몸 윗면 −σzz)")
        if "_plot_r_exact" in res:
            ax2.plot(*res["_plot_r_exact"], "-", label="헤르츠 정답")
        ax2.set_xlabel("중심에서 거리 r (mm)"); ax2.set_ylabel("접촉 압력 (MPa)"); ax2.legend(); ax2.grid(alpha=.3)
    fig.tight_layout(); fig.savefig(path); plt.close(fig)
    return path
