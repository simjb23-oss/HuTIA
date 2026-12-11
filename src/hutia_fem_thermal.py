# 휴티아 열 해석(정상 상태 전도) — 담당: 김호철(0.8 4차). hutia_fem_tet 의 2차 사면체 격자(10절점, 스칼라 온도)를 그대로 쓴다.
#   식: ∇·(k∇T) = 0. 경계 = 온도 고정 면 · 열 넣는 면(전체 W 또는 W/mm²) · 대류 면(h, 바깥 온도). 아무 조건 없는 면은 단열.
#   단위: 길이 mm · 열 W · 온도 °C. k 는 W/(m·K) 로 받아 W/(mm·K) 로(÷1000), h 는 W/(m²·K) 로 받아 W/(mm²·K) 로(÷1e6).
#   쓰임: 모터 발열(안쪽 면 · 모터 받침 면에 W) → 하우징 겉면 대류 → 온도 분포 · 최고 온도 · 재질 사용 한계 온도 점검.
#   결과 이름은 구조 해석과 맞춘다: material · h · n_elem · time_s · warnings · _mesh(ecen) · 요소 값 _T(색칠용) · 절점 값 _T_node.
import time
import numpy as np
import scipy.sparse as sp

import hutia_fem as F
import hutia_fem_tet as TT

# 열전도율 W/(m·K) · 연속 사용 한계 온도 °C(어림 — 재질 표에 없으면 이 값)
THERMAL = {
    "스테인리스": {"k": 16.2, "t_max": 400.0},
    "알루미늄": {"k": 167.0, "t_max": 200.0},
    "PP": {"k": 0.22, "t_max": 100.0},
    "트라이탄": {"k": 0.21, "t_max": 94.0},
    "POM": {"k": 0.31, "t_max": 90.0},
    "ABS": {"k": 0.17, "t_max": 80.0},
}

try:  # 공용 재질표(hutia_materials)의 나머지 재질(PPSU · PSU · PEEK · SAN · PCTG · STS316 …)을 보탠다 — 위 값은 그대로 둔다
    import hutia_materials as _HM; _HM.fill(THERMAL, "thermal")
except Exception:
    pass
H_AIR = 10.0  # 자연 대류 어림 W/(m²·K)


def _mat(material):
    m = dict(F.MATERIALS[material]) if isinstance(material, str) else dict(material)
    if isinstance(material, str):
        m.update(THERMAL.get(material, {}))
    if "k" not in m:
        raise KeyError(f"열전도율(k)을 모르는 재질: {material}")
    return m


def _cond(mesh, k):
    """전도 행렬(csr, 절점 1자유도). 4점 가우스(2차 요소 기울기 곱은 2차 → 정확)."""
    dNg = np.array([TT._dN10(g) for g in TT._GP4])
    n = len(mesh.xyz); K = None
    for s in range(0, len(mesh.conn), 20000):
        C = mesh.conn[s:s + 20000]; X = mesh.xyz[C]
        Ke = np.zeros((len(C), 10, 10))
        for g in range(4):
            J = np.einsum("mki,kj->mij", X, dNg[g])
            det = np.abs(np.linalg.det(J))
            dN = np.einsum("kj,mji->mki", dNg[g], np.linalg.inv(J))
            Ke += np.einsum("mai,mbi,m->mab", dN, dN, k * det / 24.0)
        r = np.repeat(C, 10, axis=1).ravel(); c = np.tile(C, (1, 10)).ravel()
        part = sp.coo_matrix((Ke.ravel(), (r, c)), shape=(n, n)).tocsr()
        K = part if K is None else K + part
    return K


def _face_ops(mesh, fidx, order):
    """면 하나: (삼각형 절점 (m,6), ∫N dA (m,6), ∫N Nᵀ dA (m,6,6), 넓이)."""
    T = mesh.tris[mesh.tri_face == fidx]
    if not len(T):
        raise RuntimeError("고른 면에 격자 삼각형이 없습니다")
    X = mesh.xyz[T]
    Ns = np.array([TT._N6(a, b, order) for a, b in TT._TP])
    dNs = np.array([TT._dN6(a, b, order) for a, b in TT._TP])
    t1 = np.einsum("gk,mkc->mgc", dNs[:, :, 0], X); t2 = np.einsum("gk,mkc->mgc", dNs[:, :, 1], X)
    dA = np.linalg.norm(np.cross(t1, t2), axis=2) * TT._TW[None, :]  # (m, g)
    fN = np.einsum("gk,mg->mk", Ns, dA)
    NN = np.einsum("gk,gl,mg->mkl", Ns, Ns, dA)
    return T, fN, NN, float(dA.sum())


def run_thermal(solid, material, fixed_T=(), heat=(), conv=(), h=None, png=None, title="휴티아 열 해석"):
    """fixed_T = [{"face", "T"}] · heat = [{"face", "W"(면 전체) | "q"(W/mm²)}] · conv = [{"face", "h"(W/m²K, 기본 10), "T_inf"(°C, 기본 25)}].
    고정 온도도 대류도 없으면 온도가 정해지지 않아 RuntimeError."""
    t0 = time.time()
    mat = _mat(material)
    k = mat["k"] / 1000.0
    warn = []
    why = "지정"
    if not h:
        h, why = TT.auto_h(solid)
    msh = TT.mesh(solid, h)
    TT._check_faces(solid, msh)
    order = TT._tri_order(msh)
    n = len(msh.xyz)
    K = _cond(msh, k)
    f = np.zeros(n)
    rows, cols, vals = [], [], []
    q_in = 0.0; areas = {}
    for c in conv:
        fi = TT._face_index(solid, c["face"])
        T, fN, NN, A = _face_ops(msh, fi, order)
        hc = float(c.get("h", H_AIR)) * 1e-6; Ti = float(c.get("T_inf", 25.0))
        rows.append(np.repeat(T, 6, axis=1).ravel()); cols.append(np.tile(T, (1, 6)).ravel()); vals.append((hc * NN).ravel())
        np.add.at(f, T.ravel(), (hc * Ti * fN).ravel())
        areas[f"대류 {fi}"] = A
    if rows:
        K = K + sp.coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n)).tocsr()
    for q in heat:
        fi = TT._face_index(solid, q["face"])
        T, fN, _, A = _face_ops(msh, fi, order)
        qq = float(q["W"]) / A if "W" in q else float(q["q"])
        np.add.at(f, T.ravel(), (qq * fN).ravel())
        q_in += qq * A
    fixd, Tfix = [], []
    for c in fixed_T:
        fi = TT._face_index(solid, c["face"])
        nodes = np.unique(msh.tris[msh.tri_face == fi])
        fixd.append(nodes); Tfix.append(np.full(len(nodes), float(c["T"])))
    if not fixd and not conv:
        raise RuntimeError("온도 고정 면이나 대류 면이 하나는 있어야 합니다(모두 단열이면 온도가 정해지지 않음)")
    used = np.zeros(n, bool); used[msh.conn.ravel()] = True
    Tn = np.zeros(n)
    fixed_idx = np.concatenate(fixd + [np.flatnonzero(~used)]).astype(np.int64) if fixd else np.flatnonzero(~used)
    if fixd:
        Tn[np.concatenate(fixd)] = np.concatenate(Tfix)
    free = np.setdiff1d(np.arange(n), fixed_idx)
    t1 = time.time()
    rhs = f[free] - K[free][:, fixed_idx] @ Tn[fixed_idx]
    Tn[free] = F.solve(K[free][:, free].tocsr(), rhs)
    t_solve = time.time() - t1
    Tn[~used] = np.nan
    Te = Tn[msh.conn[:, :4]].mean(1)
    # 열 균형: 들어간 열 = 대류로 나간 열 + 고정 면으로 나간 열
    q_conv = 0.0
    for c in conv:
        fi = TT._face_index(solid, c["face"])
        T, fN, _, _ = _face_ops(msh, fi, order)
        q_conv += float((float(c.get("h", H_AIR)) * 1e-6 * (Tn[T] - float(c.get("T_inf", 25.0))) * fN).sum())
    v = solid.val() if hasattr(solid, "val") else solid
    tw = 2 * v.Volume() / v.Area()
    if h > 1.5 * tw:
        warn.append(f"격자 {h:.3g} 가 벽 두께(약 {tw:.1f})보다 굵음 — 두께 방향 온도 차가 클 때 정밀도가 낮을 수 있음")
    Tv = Tn[~np.isnan(Tn)]
    tmax = float(Tv.max())
    lim = mat.get("t_max")
    if lim and tmax > lim:
        warn.append(f"최고 온도 {tmax:.1f}°C 가 {material} 사용 한계(약 {lim:.0f}°C)를 넘음")
    res = {
        "kind": "thermal", "method": "tet", "material": material if isinstance(material, str) else mat.get("note", "사용자"),
        "k_W_mK": mat["k"], "t_limit": lim,
        "h": round(float(h), 4), "h_why": why, "n_elem": int(len(msh.conn)), "n_node": int(n),
        "max_T": tmax, "max_T_at": msh.xyz[int(np.nanargmax(Tn))].round(3).tolist(), "min_T": float(Tv.min()),
        "heat_in_W": round(q_in, 6), "heat_out_conv_W": round(q_conv, 6),
        "time_s": round(time.time() - t0, 2), "solve_s": round(t_solve, 2), "warnings": warn,
    }
    res["_mesh"], res["_T"], res["_T_node"] = msh, Te, Tn
    if png:
        res["png"] = plot(res, png, title)
    return res


def run_part(part, solid=None, env=None, doc=None, png=None):
    """part["fem"]["thermal_setup"] = {"material", "h", "fixed_T", "heat", "conv"} (면은 구조 해석처럼 이름 · face_ref) → part["fem"]["thermal"]."""
    import hutia_model as M
    st = part["fem"]["thermal_setup"]
    if env is None and doc is not None:
        env = M.eval_params(doc)[0]
    if env is None:
        env = (part.get("_ctx") or {}).get("env")
    if solid is None:
        solid, errors, _ = M.rebuild(part, env=env)
        if solid is None:
            raise RuntimeError(f"입체를 만들지 못했습니다: {errors}")

    def pick(lst):
        out = []
        for c in lst or []:
            c2 = dict(c); c2["face"] = F._pick_face(part, solid, c["face"]); out.append(c2)
        return out
    res = run_thermal(solid, st["material"], pick(st.get("fixed_T")), pick(st.get("heat")), pick(st.get("conv")), h=st.get("h"),
                      png=png, title=f"휴티아 열 해석 — {part.get('name', '부품')}")
    part["fem"]["thermal"] = {k: v for k, v in res.items() if not k.startswith("_")}
    return res


def set_thermal(part, material=None, fixed_T=(), heat=(), conv=(), h=None):
    if material is None:  # 안 주면 부품 재질
        material = part.get("material")
    if material not in F.MATERIALS:
        raise KeyError(f"재질 없음: {material}")
    part.setdefault("fem", {})["thermal_setup"] = {"material": material, "h": h, "fixed_T": [dict(c) for c in fixed_T],
                                                   "heat": [dict(c) for c in heat], "conv": [dict(c) for c in conv]}
    return part["fem"]["thermal_setup"]


def plot(res, path, title, view=(25, -55)):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    msh = res["_mesh"]; Tn = res["_T_node"].copy()
    tris, _ = TT._boundary_tris(msh)
    P = msh.xyz
    Tt = np.nanmean(Tn[tris], axis=1)
    el, az = np.radians(view[0]), np.radians(view[1])
    eye = np.array([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)])
    o = np.argsort(P[tris].mean(1) @ eye)
    fig = plt.figure(figsize=(8, 6.4), dpi=120)
    ax = fig.add_subplot(111, projection="3d")
    cmap = plt.get_cmap("inferno"); norm = matplotlib.colors.Normalize(res["min_T"], max(res["max_T"], res["min_T"] + 1e-9))
    ax.add_collection3d(Poly3DCollection(P[tris[o]], facecolors=cmap(norm(Tt[o])), edgecolors="none"))
    lo, hi = P.min(0), P.max(0); c = (lo + hi) / 2; r = (hi - lo).max() / 2
    ax.set_xlim(c[0] - r, c[0] + r); ax.set_ylim(c[1] - r, c[1] + r); ax.set_zlim(c[2] - r, c[2] + r)
    ax.view_init(*view); ax.set_box_aspect((1, 1, 1))
    sm = plt.cm.ScalarMappable(norm=norm, cmap=cmap); sm.set_array([])
    fig.colorbar(sm, ax=ax, shrink=0.6, label="온도 (°C)")
    ax.set_title(f"{title}\n{res['material']} · 최고 {res['max_T']:.1f}°C · 최저 {res['min_T']:.1f}°C · 열 {res['heat_in_W']:.2f} W\n"
                 f"2차 사면체 maxh {res['h']:.3g} mm · 요소 {res['n_elem']:,}", fontsize=9)
    fig.tight_layout(); fig.savefig(path); plt.close(fig)
    return path
