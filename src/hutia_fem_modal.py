# 휴티아 진동 해석(고유진동수 · 모드) — 담당: 김호철(0.8 3차). hutia_fem_tet 의 2차 사면체 격자 · 강성을 그대로 쓴다.
#   질량: 10절점 사면체 일관 질량 행렬, 콜랩스 가우스 4×4×4점(차수 7 — N·N 의 차수 4 를 곡면 요소까지 넉넉히).
#   풀이: K φ = ω² M φ, 고정 면 절점을 묶고 shift-invert(σ=0) 로 낮은 차수부터 n 개(K 는 SuperLU 대칭 모드로 한 번만 분해).
#   단위: 길이 mm · E MPa(N/mm²) → 밀도 t/mm³(= g/cm³ × 1e-9) 이면 ω 가 rad/s 로 나온다.
#   공진: 회전수(rpm) → 가진 주파수 rpm/60 × 차수(1 · 2 · 3). 고유진동수와 ±band(기본 15%) 안이면 경고.
#   기어 감속 전 모터 쪽 회전수도 같이 본다 — drive(80, ratio=30) → 드럼 80 rpm · 모터 2,400 rpm.
#   결과 dict 의 이름은 구조 해석(run_tet)과 맞춘다: material · h · n_elem · mass_g · time_s · warnings · _mesh.
import time
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla

import hutia_fem as F
import hutia_fem_tet as TT

BAND = 0.15
DEFAULT_RATIO = 30.0  # 시험값 — 실제 감속비는 제품마다 달라 set_drive(doc 또는 part, rpm, ratio) 로 넣는다
HARMONICS = (1, 2, 3)
MESH_LIMIT = 300.0  # 격자 시간 상한(초) — 따로 띄운 파이썬에서 만들고 넘으면 끊는다(같은 프로세스 Netgen 은 멈추면 못 끊음)
SMALL_MM = 60.0     # 바깥 상자 긴 변이 이 아래인 작은 부품은 굵은 설정(TT.COARSE) — H410 P05(35mm) 기본 설정이 절점 8.9만 → splu 수십 분 (2026-12-10)


def _mesh(solid, h):
    """진동 해석 격자: 따로 띄운 파이썬(MESH_LIMIT 초 제한), 작은 부품은 굵은 설정."""
    bb = (solid.val() if hasattr(solid, "val") else solid).BoundingBox()
    small = max(bb.xlen, bb.ylen, bb.zlen) < SMALL_MM
    return TT.mesh_timed(solid, h, MESH_LIMIT, **(TT.COARSE if small else {}))


def _N10(xi):
    x, y, z = xi
    L = np.array([1 - x - y - z, x, y, z])
    N = np.zeros(10)
    N[:4] = L * (2 * L - 1)
    for k, (a, b) in enumerate(TT._PAIRS):
        N[4 + k] = 4 * L[a] * L[b]
    return N


def _tet_rule(n=4):
    """콜랩스(Duffy) 가우스 — 단위 사면체(부피 1/6) 위 점 · 무게."""
    g, w = np.polynomial.legendre.leggauss(n)
    g = (g + 1) / 2; w = w / 2
    P, W = [], []
    for i in range(n):
        for j in range(n):
            for k in range(n):
                u, v, t = g[i], g[j], g[k]
                P.append((u, v * (1 - u), t * (1 - u) * (1 - v)))
                W.append(w[i] * w[j] * w[k] * (1 - u) ** 2 * (1 - v))
    return np.array(P), np.array(W)


def mass_matrix(mesh, rho_t):
    """일관 질량 행렬(csr, 3 자유도 × 절점). rho_t = t/mm³."""
    gp, gw = _tet_rule()
    Ng = np.array([_N10(p) for p in gp])  # (g, 10)
    dNg = np.array([TT._dN10(p) for p in gp])  # (g, 10, 3)
    ne = len(mesh.conn); n = len(mesh.xyz)
    M = None
    step = 20000
    for s in range(0, ne, step):
        C = mesh.conn[s:s + step]; X = mesh.xyz[C]
        Me = np.zeros((len(C), 10, 10))
        for g in range(len(gw)):
            det = np.abs(np.linalg.det(np.einsum("mki,kj->mij", X, dNg[g])))
            Me += (gw[g] * det)[:, None, None] * np.outer(Ng[g], Ng[g])[None]
        Me *= rho_t
        r = np.repeat(C, 10, axis=1).ravel(); c = np.tile(C, (1, 10)).ravel()
        part = sp.coo_matrix((Me.ravel(), (r, c)), shape=(n, n)).tocsr()
        M = part if M is None else M + part
    return sp.kron(M, sp.identity(3), format="csr")


def auto_h(solid):
    """진동 기본 maxh = 구조 해석 격자(TT.auto_h)의 2배. 낮은 모드는 파장이 길어 이걸로 충분하다
    — 드럼 D110 t3 PP: h 3 · 4.5 · 6 · 9 에서 1차 509.8 · 510.0 · 510.4 · 511.3 Hz(6 에서 0.1%, 9 에서 0.3%), 시간은 249 → 19초."""
    h, why = TT.auto_h(solid)
    return 2 * h, f"구조 해석 격자({why})의 2배"


def set_drive(target, rpm, ratio=DEFAULT_RATIO):
    """회전 조건을 문서(doc["drive"]) 또는 부품(part["fem"]["setup"]["drive"])에 적는다 — .hutia 에 저장되고 modal_part 가 읽는다."""
    d = {"rpm": float(rpm), "ratio": float(ratio) if ratio else None}
    if "parts" in target:
        target["drive"] = d
    else:
        target.setdefault("fem", {}).setdefault("setup", {})["drive"] = d
    return d


def drive(rpm, ratio=None, name="드럼", motor="모터"):
    """가진원 목록. ratio = 기어 감속비(모터 rpm / 드럼 rpm). 예: drive(80, 30) → 드럼 80 · 모터 2,400 rpm."""
    out = [{"name": name, "rpm": float(rpm)}]
    if ratio:
        out.append({"name": f"{motor}(감속 전 1:{ratio:g})", "rpm": float(rpm) * float(ratio)})
    return out


def resonance(freqs, sources, band=BAND, harmonics=HARMONICS):
    """(경고 줄 목록, 겹침 표). 고유진동수 f 와 가진 rpm/60 × k 가 ±band 안이면 겹침."""
    hits, warn = [], []
    for s in sources or []:
        f0 = float(s["rpm"]) / 60.0
        for k in harmonics:
            fe = f0 * k
            for i, f in enumerate(freqs):
                if fe > 0 and abs(f - fe) / fe <= band:
                    hits.append({"mode": i + 1, "f_hz": round(float(f), 3), "source": s["name"], "rpm": s["rpm"], "order": k,
                                 "f_exc_hz": round(fe, 3), "gap_pct": round(100 * (f - fe) / fe, 2)})
                    warn.append(f"공진 위험: {i + 1}차 {f:.1f} Hz ↔ {s['name']} {s['rpm']:g} rpm × {k}차 = {fe:.1f} Hz "
                                f"(차이 {100 * (f - fe) / fe:+.1f}%, ±{100 * band:.0f}% 안)")
    return warn, hits


def modal(solid, material, fixed, n=6, h=None, sources=None, band=BAND, png=None, title="휴티아 진동 해석", converge=True):
    """고정 면 fixed(cq Face 목록)로 묶은 입체의 고유진동수 n 개. 고정 면이 없으면 자유 상태(강체 모드 6개를 건너뜀).
    converge=True 이고 격자가 벽 두께의 1.5배보다 굵으면 격자 1.5배로 한 번 더 풀어 차이와 오차 어림을 warnings · res["converge"] 에 남긴다
    (위에서 내려오며 h² 이상으로 모이므로 오차 ≤ 차/1.25 — 드럼에서 +8초 남짓. 드럼 실측: 격자 반으로 줄여도 0.23% 차)."""
    t0 = time.time()
    mat = F.MATERIALS[material] if isinstance(material, str) else material
    warn = []
    why = "지정"
    if not h:
        h, why = auto_h(solid)
    msh = _mesh(solid, h)
    t_mesh = time.time() - t0
    TT._check_faces(solid, msh)
    nn = len(msh.xyz); ndof = 3 * nn
    fixn = set()
    for f in fixed or []:
        k = TT._face_index(solid, f)
        fixn.update(np.unique(msh.tris[msh.tri_face == k]).tolist())
    fixed_arr = np.array(sorted(fixn), np.int64)
    K, bad = TT._stiffness(msh, mat["E"], mat["nu"])
    if bad:
        warn.append(f"뒤집힌 요소 {bad}개(가우스 점 기준) — h 를 바꿔 보세요")
    rho_t = mat["rho"] * 1e-9
    Mm = mass_matrix(msh, rho_t)
    used = np.zeros(nn, bool); used[msh.conn.ravel()] = True
    fixd = np.concatenate([(3 * fixed_arr[:, None] + np.arange(3)).ravel(),
                           (3 * np.flatnonzero(~used)[:, None] + np.arange(3)).ravel()]).astype(np.int64)
    free = np.setdiff1d(np.arange(ndof), fixd)
    Kff = K[free][:, free].tocsc(); Mff = Mm[free][:, free].tocsc()
    t1 = time.time()
    rigid = 0 if len(fixed_arr) else 6
    if rigid:  # 자유 상태 — K 가 특이라 조금 음수 쪽에서 민다
        sigma = -1.0 * (2 * np.pi * 1.0) ** 2
        A = (Kff - sigma * Mff).tocsc()
    else:
        sigma, A = 0.0, Kff
    lu = spla.splu(A, permc_spec="MMD_AT_PLUS_A", diag_pivot_thresh=0.0, options=dict(SymmetricMode=True))
    op = spla.LinearOperator(A.shape, matvec=lu.solve, dtype=float)
    k = n + rigid
    w2, V = spla.eigsh(Kff, k=k, M=Mff, sigma=sigma, which="LM", OPinv=op, tol=1e-10)
    o = np.argsort(w2); w2 = w2[o][rigid:]; V = V[:, o][:, rigid:]
    t_solve = time.time() - t1
    freqs = np.sqrt(np.maximum(w2, 0)) / (2 * np.pi)
    modes = []
    for j in range(V.shape[1]):
        U = np.zeros(ndof); U[free] = V[:, j]
        U /= np.abs(U).max() or 1.0  # 최대 성분 1 로
        modes.append(U)
    v = solid.val() if hasattr(solid, "val") else solid
    tw = 2 * v.Volume() / v.Area()
    conv = None
    if h > 1.5 * tw:
        line = f"격자 {h:.3g} 가 벽 두께(약 {tw:.1f})의 1.5배보다 굵음 — "
        if converge:
            try:
                r2 = modal(solid, material, fixed, n=n, h=1.5 * h, converge=False)
                f2 = np.array(r2["freqs_hz"]); dd = float(np.max(np.abs(f2 - freqs) / freqs))
                est = dd / (1.5 ** 2 - 1)  # 위에서 내려오며 h² 이상으로 모임 → 지금 격자 오차 ≤ 차 / (1.5² − 1)
                conv = {"h2": round(1.5 * h, 4), "freqs_h2": r2["freqs_hz"], "max_diff_pct": round(100 * dd, 3), "est_err_pct": round(100 * est, 3)}
                line += (f"수렴 확인: 격자 1.5배({1.5 * h:.3g})와 진동수 차 최대 {100 * dd:.2f}% → 지금 격자 오차 어림 {100 * est:.2f}% 이하"
                         + ("(믿을 만함)" if est < 0.02 else " — 격자를 줄여 다시 풀어 보세요"))
            except Exception as e:
                line += f"수렴 확인 못 함({e}) — 진동수가 조금 높게 나올 수 있음"
        else:
            line += "수렴 확인 안 함(converge=True 로 확인) — 진동수가 조금 높게 나올 수 있음"
        warn.append(line)
    rwarn, hits = resonance(freqs, sources, band)
    warn += rwarn
    eff = []  # 모드마다 주로 움직이는 방향(질량 가중 변위 비율)
    md = Mm.diagonal()
    for U in modes:
        e = np.array([(md[a::3] * U[a::3] ** 2).sum() for a in range(3)])
        eff.append((e / e.sum()).round(3).tolist())
    res = {
        "kind": "modal", "method": "tet", "material": material if isinstance(material, str) else mat.get("note", "사용자"),
        "E": mat["E"], "nu": mat["nu"], "rho": mat["rho"],
        "h": round(float(h), 4), "h_why": why, "n_elem": int(len(msh.conn)), "n_node": int(nn), "n_dof": int(len(free)),
        "n_modes": int(len(freqs)), "freqs_hz": [round(float(f), 4) for f in freqs], "mode_dir": eff,
        "free": not len(fixed_arr), "fixed_nodes": int(len(fixed_arr)),
        "sources": list(sources or []), "band": band, "resonance": hits,
        "mass_g": float(v.Volume() * mat["rho"] / 1000.0),
        "time_s": round(time.time() - t0, 2), "mesh_s": round(t_mesh, 2), "solve_s": round(t_solve, 2),
        "solver": "shift-invert(σ=0) · SuperLU", "warnings": warn, "converge": conv,
    }
    res["_mesh"], res["_modes"] = msh, modes
    if png:
        res["png"] = plot_modes(res, png, title)
    return res


def modal_part(part, solid=None, env=None, doc=None, n=6, sources=None, rpm=None, ratio=None, band=BAND, png=None):
    """part["fem"]["setup"] 의 재질 · 고정 면 · 격자로 진동 해석 → part["fem"]["modal"]. rpm/ratio 를 주면 drive() 로 가진원을 만든다."""
    import hutia_model as M
    st = part["fem"]["setup"]
    if env is None and doc is not None:
        env = M.eval_params(doc)[0]
    if env is None:
        env = (part.get("_ctx") or {}).get("env")
    if solid is None:
        solid, errors, _ = M.rebuild(part, env=env)
        if solid is None:
            raise RuntimeError(f"입체를 만들지 못했습니다: {errors}")
    dv = dict((doc or {}).get("drive") or {}); dv.update(st.get("drive") or {})  # 문서 → 부품 순으로 덮음
    rpm = rpm if rpm is not None else dv.get("rpm")
    ratio = ratio if ratio is not None else dv.get("ratio", DEFAULT_RATIO if rpm else None)
    if sources is None and rpm:
        sources = drive(rpm, ratio)
    fixed = [F._pick_face(part, solid, s) for s in st["fixed"]]
    res = modal(solid, st["material"], fixed, n=n, h=st.get("h"), sources=sources, band=band, png=png,
                title=f"휴티아 진동 해석 — {part.get('name', '부품')}")
    part["fem"]["modal"] = {k: v for k, v in res.items() if not k.startswith("_")}
    return res


def mode_surface(res, i, scale=None):
    """i번째(0부터) 모드의 겉 삼각형 — {"points", "tris", "amp"(절점 진폭 0~1), "scale"}. 화면 색칠용."""
    msh = res["_mesh"]; U = res["_modes"][i].reshape(-1, 3)
    if scale is None:
        scale = 0.08 * np.ptp(msh.xyz, 0).max()
    tris, _ = TT._boundary_tris(msh)
    amp = np.linalg.norm(U, axis=1)
    amp = amp / (amp.max() or 1.0)
    return {"points": msh.xyz + scale * U, "tris": tris, "amp": amp, "scale": float(scale)}


def plot_modes(res, path, title, view=(25, -55), cols=3):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    nm = len(res["_modes"]); rows = (nm + cols - 1) // cols
    fig = plt.figure(figsize=(4.2 * cols, 3.9 * rows + 0.6), dpi=110)
    el, az = np.radians(view[0]), np.radians(view[1])
    eye = np.array([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)])
    cmap = plt.get_cmap("jet")
    lo0, hi0 = res["_mesh"].xyz.min(0), res["_mesh"].xyz.max(0)
    hit = {h["mode"] for h in res.get("resonance", [])}
    for i in range(nm):
        s = mode_surface(res, i)
        P, T = s["points"], s["tris"]
        o = np.argsort(P[T].mean(1) @ eye)
        ax = fig.add_subplot(rows, cols, i + 1, projection="3d")
        ax.add_collection3d(Poly3DCollection(P[T[o]], facecolors=cmap(s["amp"][T[o]].mean(1)), edgecolors="none"))
        lo = np.minimum(lo0, P.min(0)); hi = np.maximum(hi0, P.max(0)); c = (lo + hi) / 2; r = (hi - lo).max() / 2
        ax.set_xlim(c[0] - r, c[0] + r); ax.set_ylim(c[1] - r, c[1] + r); ax.set_zlim(c[2] - r, c[2] + r)
        ax.view_init(*view); ax.set_box_aspect((1, 1, 1)); ax.set_axis_off()
        d = res["mode_dir"][i]
        ax.set_title(f"{i + 1}차  {res['freqs_hz'][i]:,.1f} Hz" + ("  ⚠ 공진" if i + 1 in hit else "")
                     + f"\n움직임 x{d[0]:.0%} y{d[1]:.0%} z{d[2]:.0%}", fontsize=9, color="red" if i + 1 in hit else "black")
    src = " · ".join(f"{s['name']} {s['rpm']:,.0f} rpm" for s in res.get("sources", []))
    fig.suptitle(f"{title}\n{res['material']} · 2차 사면체 maxh {res['h']:.3g} mm · 요소 {res['n_elem']:,} · {res['time_s']}초"
                 + (f"\n가진: {src} (±{100 * res['band']:.0f}%, 1~3차)" if src else ""), fontsize=10)
    fig.tight_layout(rect=(0, 0, 0.92, 0.93 if src else 0.95))
    cax = fig.add_axes([0.935, 0.15, 0.015, 0.6])
    sm = plt.cm.ScalarMappable(norm=matplotlib.colors.Normalize(0, 1), cmap=cmap); sm.set_array([])
    fig.colorbar(sm, cax=cax, label="진폭 (모드마다 최대 1)")
    fig.savefig(path); plt.close(fig)
    return path
