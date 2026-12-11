# 휴티아 좌굴 해석(김호철 2026-12-11) — 카티아 GPS 에는 없고 ANSYS · Abaqus 의 Linear Buckling(고유값 좌굴).
# 가늘거나 얇은 부품이 눌릴 때(커플링 축 · 리브 · 얇은 통 벽 · 스탠드 다리) 「몇 배 하중에서 휘며 무너지나」를 본다.
#
# 방법(선형 좌굴, 고유값):
#   1) 지금 고정 · 하중으로 정적 해석(2차 사면체, hutia_fem_tet.run_tet) → 요소마다 가우스 점 응력 σ.
#   2) 기하 강성 Kg = Σ ∫ (∂N)ᵀ σ (∂N) dV ⊗ I3 (응력이 굳기를 바꾸는 몫, 누르면 음수).
#   3) (K + λ Kg) φ = 0 의 가장 작은 양의 λ = 좌굴 하중 배수. 지금 하중 × λ 에서 무너진다.
#      풀기: −Kg φ = μ K φ (K 는 양의 정부호) 의 큰 μ 부터 → λ = 1/μ. ARPACK(eigsh) + K 의 LU.
#
#   buckle(solid, material, fixed, loads, n=3, h=None)  → {"factors": [λ…], "verdict", "governs", …, "_mesh", "_modes"}
#   buckle_part(part, solid=None, env=None, doc=None, n=3)  part["fem"]["setup"] 그대로 풀고 part["fem"]["buckling"] 에 적음(.hutia 저장)
#   손계산(비교 · 빠른 어림):
#     euler(E, I, L, end)  Pcr = π² E I / (K L)²,  end = "고정-자유"(K 2.0) · "핀-핀"(1.0) · "고정-핀"(0.7) · "고정-고정"(0.5)
#     johnson(E, Sy, A, I, L, end)  짧은 기둥(가늘기 KL/r < Cc = √(2π²E/Sy)) — 항복과 섞인 포물선 식, 길면 오일러
#     cylinder_axial(E, nu, R, t, knockdown=True)  얇은 원통 축 압축 σcr = E t / (R √(3(1−ν²))) × NASA SP-8007 낮춤 계수
#   install()  구조 해석 패널(hutia_fem_ui.FemPanel) 아래 「좌굴(Buckling)」 묶음 — 1차 모드 모양을 3D 색으로.
#
# 판정(선형 좌굴은 실제보다 높게 나온다 — 처음 휨 · 사출 두께 편차 때문에 플라스틱은 더 크게 잡는다):
#   통과 λ ≥ 3 · 주의 1.5 ~ 3 · 부족 < 1.5 (λ 가 음수뿐이면 「이 하중으로는 좌굴 없음」 — 눌리는 곳이 없다).
#   λ × 최대 응력 > 항복이면 「항복이 먼저」 — 좌굴보다 강도(안전율)가 먼저 걸린다.
import math
import time

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla

import hutia_fem as F
import hutia_fem_tet as TT

END_K = {"고정-자유": 2.0, "핀-핀": 1.0, "고정-핀": 0.7, "고정-고정": 0.5}
LAM_MAX = 1000.0   # 좌굴 배수가 이보다 크면 「좌굴 없음」으로 본다(판정 통과는 3배부터)
PASS, WARN = 3.0, 1.5


class BucklingError(RuntimeError):
    pass


# ───────── 손계산 ─────────
def _K(end):
    if end not in END_K:
        raise BucklingError(f"끝 조건은 {' · '.join(END_K)} 가운데 하나")
    return END_K[end]


def euler(E, I, L, end="핀-핀"):
    """오일러 좌굴 하중 N. E MPa · I mm⁴ · L mm."""
    return math.pi ** 2 * E * I / (_K(end) * L) ** 2


def johnson(E, Sy, A, I, L, end="핀-핀"):
    """존슨 포물선(짧은 기둥) — 가늘기가 Cc 보다 작으면 σcr = Sy − (Sy / 2π)² (KL/r)² / E, 크면 오일러. → (Pcr N, 어느 식)"""
    r = math.sqrt(I / A); sl = _K(end) * L / r
    Cc = math.sqrt(2 * math.pi ** 2 * E / Sy)
    if sl >= Cc:
        return euler(E, I, L, end), "오일러"
    s = Sy - (Sy * sl / (2 * math.pi)) ** 2 / E
    return s * A, "존슨"


def cylinder_axial(E, nu, R, t, knockdown=True):
    """얇은 원통 축 압축 좌굴 응력 MPa. knockdown=True 면 NASA SP-8007 γ = 1 − 0.901 (1 − e^−φ), φ = √(R/t) / 16 을 곱한다."""
    s = E * t / (R * math.sqrt(3 * (1 - nu ** 2)))
    if knockdown:
        phi = math.sqrt(R / t) / 16
        s *= 1 - 0.901 * (1 - math.exp(-phi))
    return s


# ───────── 기하 강성 ─────────
def _stress_tensors(mesh, U, E, nu, dN_g):
    """가우스 점마다 응력 텐서 (m, 3, 3) 목록과 dN/dx, |det|."""
    D = F._D(nu) * E
    X = mesh.xyz[mesh.conn]; Ue = U.reshape(-1, 3)[mesh.conn]
    out = []
    for g in range(len(dN_g)):
        J = np.einsum("mki,kj->mij", X, dN_g[g]); det = np.abs(np.linalg.det(J))
        dN = np.einsum("kj,mji->mki", dN_g[g], np.linalg.inv(J))      # (m,10,3)
        G = np.einsum("mkc,mkd->mcd", Ue, dN)                          # 변위 기울기 ∂u_c/∂x_d
        eps = np.stack([G[:, 0, 0], G[:, 1, 1], G[:, 2, 2], G[:, 0, 1] + G[:, 1, 0], G[:, 1, 2] + G[:, 2, 1], G[:, 2, 0] + G[:, 0, 2]], 1)
        s = eps @ D.T
        S = np.empty((len(X), 3, 3))
        S[:, 0, 0], S[:, 1, 1], S[:, 2, 2] = s[:, 0], s[:, 1], s[:, 2]
        S[:, 0, 1] = S[:, 1, 0] = s[:, 3]; S[:, 1, 2] = S[:, 2, 1] = s[:, 4]; S[:, 2, 0] = S[:, 0, 2] = s[:, 5]
        out.append((S, dN, det))
    return out


def geometric_stiffness(mesh, U, E, nu):
    """Kg (csr, 3 자유도 × 절점). 4점 가우스(무게 1/24) — 강성 K 와 같은 적분."""
    dN_g = np.array([TT._dN10(g) for g in TT._GP4])
    n = len(mesh.xyz); Kg = None; step = 8000
    comp = [0.0, 0.0]   # (가장 센 누름, 가장 큰 주응력 크기) — 누르는 곳이 없으면 좌굴도 없다
    for s0 in range(0, len(mesh.conn), step):
        C = mesh.conn[s0:s0 + step]
        sub = type("M", (), {})(); sub.xyz = mesh.xyz; sub.conn = C
        ks = np.zeros((len(C), 10, 10))
        for S, dN, det in _stress_tensors(sub, U, E, nu, dN_g):
            ev = np.linalg.eigvalsh(S)
            comp[0] = max(comp[0], float(-ev[:, 0].min())); comp[1] = max(comp[1], float(np.abs(ev).max()))
            ks += np.einsum("mai,mij,mbj,m->mab", dN, S, dN, det / 24.0, optimize=True)
        r = np.repeat(C, 10, axis=1).ravel(); c = np.tile(C, (1, 10)).ravel()
        part = sp.coo_matrix((ks.ravel(), (r, c)), shape=(n, n)).tocsr()
        Kg = part if Kg is None else Kg + part
    Kg = sp.kron(Kg, sp.identity(3), format="csr")
    Kg.compress = comp[0] / comp[1] if comp[1] > 0 else 0.0
    return Kg


def _free_dofs(solid, mesh, fixed):
    fixn = set()
    for f in fixed:
        k = TT._face_index(solid, f)
        fixn.update(np.unique(mesh.tris[mesh.tri_face == k]).tolist())
    nn = len(mesh.xyz)
    used = np.zeros(nn, bool); used[mesh.conn.ravel()] = True
    fa = np.array(sorted(fixn), np.int64)
    fixd = np.concatenate([(3 * fa[:, None] + np.arange(3)).ravel(), (3 * np.flatnonzero(~used)[:, None] + np.arange(3)).ravel()])
    return np.setdiff1d(np.arange(3 * nn), fixd)


def verdict(lam):
    if lam is None:
        return "좌굴 없음"
    return "통과" if lam >= PASS else ("주의" if lam >= WARN else "부족")


def buckle(solid, material, fixed, loads, n=3, h=None, static=None):
    """선형 좌굴. static = 같은 조건의 run_tet 결과(있으면 정적 해석을 다시 안 함)."""
    t0 = time.time()
    if not fixed:
        raise BucklingError("고정 면이 없습니다 — 좌굴은 고정 면이 있어야 풉니다")
    mat = F.MATERIALS[material] if isinstance(material, str) else material
    st = static if (static and "_U" in static and "_mesh" in static) else TT.run_tet(solid, material, fixed, loads, h=h)
    msh, U = st["_mesh"], st["_U"]
    K, _bad = TT._stiffness(msh, mat["E"], mat["nu"])
    Kg = geometric_stiffness(msh, U, mat["E"], mat["nu"])
    free = _free_dofs(solid, msh, fixed)
    Kff = K[free][:, free].tocsc(); Gff = (-Kg[free][:, free]).tocsr()
    t1 = time.time()
    lu = spla.splu(Kff, permc_spec="MMD_AT_PLUS_A", diag_pivot_thresh=0.0, options=dict(SymmetricMode=True))
    Kinv = spla.LinearOperator(Kff.shape, matvec=lu.solve, dtype=float)
    k = int(max(1, min(n, 12))); kk = min(k + 4, Gff.shape[0] - 2)
    # 1) 크기 큰 μ 부터(빠름). 돌아온 것 중 양수가 있으면 그것들이 곧 가장 큰 양수들이다(안 돌아온 것은 크기가 더 작음).
    if Kg.compress < 1e-4:   # 누르는 곳이 사실상 없음(당기기뿐) — 고유값을 풀 것도 없다
        mu, V = np.zeros(0), np.zeros((Gff.shape[0], 0))
    else:
        mu, V = spla.eigsh(Gff, k=kk, M=Kff, Minv=Kinv, which="LM", tol=1e-9, maxiter=5000)
    tiny = 1e-12 * max(1.0, float(np.abs(mu).max()) if len(mu) else 1.0)
    m = 0.0
    if len(mu) and not (mu > tiny).any():
        # 2) 당기는 쪽(음수)이 커서 양수가 안 보이면: 양수는 모두 m = 돌아온 크기의 최솟값보다 작다 → m 바로 아래로 옮겨 가까운 것부터
        m = float(np.abs(mu).min()) * 0.999
        if 1.0 / m > LAM_MAX:
            # 양수 μ 는 모두 m 보다 작다 = 좌굴 배수가 1/m 보다 크다. 고정면 포아송 같은 작은 눌림뿐이면 1/m 이 수십만이라
            # 이걸 shift-invert 로 찾느라 수십 초 ~ 끝없이 돌던 것(당기기만일 때 멈춤)을 여기서 끊는다(김일 2026-12-11).
            mu, V = np.zeros(0), np.zeros((Gff.shape[0], 0)); m = 0.0
    if len(mu) and not (mu > tiny).any() and m > 0:
        try:
            mu, V = spla.eigsh(Gff, k=kk, M=Kff, sigma=m, which="LM", tol=1e-9, maxiter=400)
        except spla.ArpackNoConvergence as e:
            mu, V = e.eigenvalues, e.eigenvectors
    o = np.argsort(-mu); mu = mu[o]; V = V[:, o]
    keep = [j for j in range(len(mu)) if mu[j] > tiny][:k]
    factors = [float(1.0 / mu[j]) for j in keep]
    modes = []
    for j in keep:
        Uj = np.zeros(3 * len(msh.xyz)); Uj[free] = V[:, j]
        Uj /= np.abs(Uj).max() or 1.0
        modes.append(Uj)
    lam = factors[0] if factors else None
    smax = float(st["max_vm"]); y = float(mat["yield"])
    if lam is None:
        governs = f"좌굴 없음 — 이 하중으로는 눌리는 곳이 없거나 아주 작습니다(당기기뿐 · 배수 {LAM_MAX:.0f} 넘음)"
    elif lam * smax > y:
        governs = f"항복이 먼저 — 좌굴 하중에서 응력 {lam * smax:.3g} MPa > 항복 {y:.3g} MPa(안전율 {y / smax:.3g} 가 먼저 걸림)"
    else:
        governs = f"좌굴이 먼저 — 좌굴 하중에서 응력 {lam * smax:.3g} MPa < 항복 {y:.3g} MPa"
    warn = list(st.get("warnings") or [])
    if lam is not None and mat["E"] < 20000:
        warn.append("플라스틱: 선형 좌굴은 처음 휨 · 두께 편차 · 크리프를 빼고 본 값 — 배수 3 이상을 권함")
    res = {"kind": "buckling", "method": "tet · 선형 좌굴(고유값)", "material": material if isinstance(material, str) else mat.get("note", "사용자"),
           "E": mat["E"], "nu": mat["nu"], "yield": y, "h": st["h"], "n_elem": st["n_elem"], "n_dof": int(len(free)),
           "factors": [round(f, 6) for f in factors], "factor": lam, "verdict": verdict(lam), "governs": governs,
           "static_max_vm": smax, "static_safety": st.get("safety"), "load_total_N": st.get("load_total_N"),
           "time_s": round(time.time() - t0, 2), "eig_s": round(time.time() - t1, 2), "warnings": warn}
    res["_mesh"], res["_modes"], res["_static"] = msh, modes, st
    return res


def mode_elem(res, i=0):
    """모드 i 의 요소별 크기(0~1) — 3D 색칠용(ecen 과 짝)."""
    U = res["_modes"][i].reshape(-1, 3); msh = res["_mesh"]
    e = np.linalg.norm(U, axis=1)[msh.conn[:, :4]].mean(1)
    return e / (e.max() or 1.0)


def buckle_part(part, solid=None, env=None, doc=None, n=3, static=None):
    """part["fem"]["setup"](고정 · 하중 · 재질 · 격자) 그대로. 결과 요약을 part["fem"]["buckling"] 에."""
    import hutia_model as M
    st = (part.get("fem") or {}).get("setup")
    if not st or not st.get("fixed") or not st.get("loads"):
        raise BucklingError("먼저 고정 면과 하중 면을 정하세요(구조 해석과 같은 조건으로 풉니다)")
    if env is None and doc is not None:
        env = M.eval_params(doc)[0]
    if solid is None:
        solid, errors, _ = M.rebuild(part, env=env)
        if solid is None:
            raise BucklingError(f"입체를 만들지 못했습니다: {errors}")
    fixed = [F._pick_face(part, solid, s) for s in st["fixed"]]
    loads = []
    for l in st["loads"]:
        l2 = dict(l); l2["face"] = F._pick_face(part, solid, l["face"]); loads.append(l2)
    if static is not None and static.get("method", "tet") != "tet":
        static = None
    res = buckle(solid, st["material"], fixed, loads, n=n, h=st.get("h"), static=static)
    part.setdefault("fem", {})["buckling"] = {k: v for k, v in res.items() if not k.startswith("_")}
    return res


def table(res):
    rows = [("재질", f"{res['material']} (E {res['E']:.0f} MPa · 항복 {res['yield']:.0f} MPa)"),
            ("판정", f"{res['verdict']} — 1차 배수 " + ("없음" if res["factor"] is None else f"{res['factor']:.4g}")),
            ("무엇이 먼저", res["governs"]),
            ("정적 최대 응력", f"{res['static_max_vm']:.4g} MPa"),
            ("격자", f"h {res['h']} · 요소 {res['n_elem']:,} · 자유도 {res['n_dof']:,} · {res['time_s']} 초")]
    for i, f in enumerate(res["factors"]):
        rows.append((f"{i + 1}차 좌굴 배수", f"{f:.4g} (지금 하중 × {f:.4g} 에서 무너짐)"))
    return rows


# ───────── 화면: 구조 해석 패널 아래 묶음 ─────────
def install():
    import threading
    import hutia_fem_ui as FU
    from PySide6.QtCore import QObject, Signal
    from PySide6.QtWidgets import (QGroupBox, QFormLayout, QSpinBox, QPushButton, QLabel, QTableWidget, QTableWidgetItem,
                                   QHeaderView, QAbstractItemView)
    P = FU.FemPanel
    if getattr(P, "_buckling_installed", False):
        return
    P._buckling_installed = True
    o_init = P.__init__

    class _Relay(QObject):
        done = Signal(int, object, object)

    def __init__(self, app):
        o_init(self, app)
        g = QGroupBox("좌굴(Buckling) — 지금 고정 · 하중이 몇 배면 휘며 무너지나"); g.setObjectName("fem_buckling_box")
        fl = QFormLayout(g)
        self.bk_n = QSpinBox(); self.bk_n.setRange(1, 6); self.bk_n.setValue(3); fl.addRow("모드 수", self.bk_n)
        self.bk_btn = QPushButton("좌굴 배수 보기"); self.bk_btn.setObjectName("fem_buckling"); fl.addRow(self.bk_btn)
        self.bk_btn.setToolTip("구조 해석과 같은 고정 · 하중으로 선형 좌굴(고유값)을 풉니다. 통과 3배 이상 · 주의 1.5~3 · 부족 1.5 아래")
        self.bk_msg = QLabel("고정 면 · 하중 면을 정한 뒤 누르세요(정밀 사면체로 풉니다)"); self.bk_msg.setWordWrap(True); fl.addRow(self.bk_msg)
        self.bk_table = QTableWidget(0, 2); self.bk_table.setHorizontalHeaderLabels(["항목", "값"]); self.bk_table.verticalHeader().hide()
        self.bk_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); self.bk_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.bk_table.setMinimumHeight(200); fl.addRow(self.bk_table)
        self._bk_relay = _Relay(); self._bk_relay.done.connect(lambda pi, r, e: _got(self, pi, r, e))
        self.bk_busy = False; self.bk_last = None
        self.bk_btn.clicked.connect(lambda: run_panel(self))
        self.table.parentWidget().layout().addWidget(g)
    P.__init__ = __init__

    def run_panel(self, wait=False):
        if self.bk_busy:
            return None
        st = self.setup()
        if not st.get("fixed") or not st.get("loads"):
            self.bk_msg.setText("✗ 고정 면과 하중 면을 하나 이상씩 고르세요(구조 해석과 같은 조건)"); return None
        pi = self.app.cur_part; part = self.part()
        if (part.get("fem") or {}).get("setup") is None:
            self._save_setup()
        solid = self.app.built[pi][0]; env = self.app.env; n = self.bk_n.value()
        static = self.last if (self.last and self.last.get("method", "tet") == "tet") else None
        self.bk_busy = True; self.bk_btn.setEnabled(False); self.bk_msg.setText("좌굴 푸는 중… (정적 해석 + 고유값, 1분 남짓)")

        def work():
            try:
                self._bk_relay.done.emit(pi, buckle_part(part, solid=solid, env=env, n=n, static=static), None)
            except Exception as e:
                self._bk_relay.done.emit(pi, None, str(e) or type(e).__name__)
        if wait:
            work(); return self.bk_last
        threading.Thread(target=work, daemon=True).start()
        return None
    P.buckling_run = run_panel

    def _got(self, pi, res, err):
        self.bk_busy = False; self.bk_btn.setEnabled(True)
        if err:
            self.bk_msg.setText("✗ 좌굴을 풀지 못했습니다: " + err.splitlines()[0]); return
        self.bk_last = res
        rows = table(res)
        self.bk_table.setRowCount(len(rows))
        for r, (a, b) in enumerate(rows):
            self.bk_table.setItem(r, 0, QTableWidgetItem(a)); self.bk_table.setItem(r, 1, QTableWidgetItem(b))
        self.bk_msg.setText(f"{res['verdict']} — " + ("눌리는 곳 없음" if res["factor"] is None else f"1차 배수 {res['factor']:.4g}")
                            + (" · ⚠ " + " / ".join(res["warnings"]) if res.get("warnings") else ""))
        if res["factor"] is not None:
            self.colored.emit(pi, {"ecen": res["_mesh"].ecen, "vm": mode_elem(res, 0), "vmax": 1.0})
