# 휴티아 0.8 구조 해석(FEM) 시험(김호철) — engine/venv/Scripts/python.exe src/selftest_fem.py [결과 폴더]
# 정답(손 계산)과 비교: 외팔보 처짐 FL³/3EI ±10% · 인장 FL/EA ±5% · 격자 반으로 → 정답 쪽 · 드럼 2분 안
import sys, os, json, time, tempfile
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import cadquery as cq
import hutia_model as M
import hutia_fem as F

OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="hutia_fem_")
os.makedirs(OUT, exist_ok=True)
bad = 0


def ok(n, c, m=""):
    global bad
    if not c: bad += 1
    print(("OK   " if c else "FAIL ") + n, m)


def t(n, f):
    try: f()
    except Exception as e:
        import traceback; traceback.print_exc(); ok(n, False, repr(e))


AL = F.MATERIALS["알루미늄"]
L, B, H = 100.0, 10.0, 10.0
I = B * H ** 3 / 12; A = B * H


def bar():
    return cq.Workplane("XY").box(L, B, H, centered=(False, True, True))


def beam(force, d, h=None, png=None, method="voxel"):
    """x=0 끝면 고정, x=100 끝면에 force(N)를 d 방향으로. 끝면 절점 평균 변위를 돌려준다."""
    s = bar()
    root = M.find_face(s, F.face_by_normal(s, (-1, 0, 0)))
    tip = M.find_face(s, F.face_by_normal(s, (1, 0, 0)))
    r = F.run(s, "알루미늄", [root], [{"face": tip, "force": force, "dir": d}], h=h, png=png, title="외팔보 시험", method=method)
    U = r["_U"].reshape(-1, 3); m = r["_mesh"]
    return r, U[m.xyz[:, 0] > L - 1e-6].mean(0), m


def materials():
    need = ["스테인리스", "알루미늄", "PP", "트라이탄", "POM", "ABS"]
    ok("재질 6개(E · ν · 밀도 · 항복)", all(k in F.MATERIALS and {"E", "nu", "rho", "yield"} <= set(F.MATERIALS[k]) for k in need))
    ok("값이 말이 됨(금속 E > 플라스틱 E, 0 < ν < 0.5)",
       min(F.MATERIALS[k]["E"] for k in need[:2]) > 10 * max(F.MATERIALS[k]["E"] for k in need[2:])
       and all(0 < F.MATERIALS[k]["nu"] < 0.5 for k in need))


def element():
    K = F.element_K(0.3)
    w = np.linalg.eigvalsh(K)
    ok("요소 K 대칭", np.allclose(K, K.T))
    ok("요소 K 강체 운동 6개(고유값 0)", int((np.abs(w) < 1e-9 * w.max()).sum()) == 6, np.round(w[:7], 12))
    ok("요소 K 나머지 양수", w[6] > 1e-6)
    # 한 방향 균일 늘임: 비적합 모드가 있어도 상수 변형률은 그대로(패치 시험)
    u = np.zeros(24); u[0::3] = (F._CORN[:, 0] + 1) / 2 * 0.001  # εxx = 0.001(한 변 1)
    f = K @ u
    ok("패치 시험(균일 εxx → 마주 보는 면 힘이 같고 반대)", abs(f[0::3].sum()) < 1e-12 and np.allclose(f[1::3].sum(), 0))


def cantilever():
    exact = -100 * L ** 3 / (3 * AL["E"] * I)
    r, u, m = beam(100.0, [0, 0, -1], png=os.path.join(OUT, "fem_cantilever.png"))
    err = (u[2] - exact) / exact
    ok("① 외팔보 처짐 FL³/3EI ±10%", abs(err) < 0.10, f"FEM {u[2]:.5f} · 정답 {exact:.5f} mm · 오차 {100 * err:+.2f}% · h {r['h']} · 요소 {r['n_elem']}")
    ok("외팔보 기본 격자 = 짧은 변/8", abs(r["h"] - 1.25) < 1e-9 and r["h_why"] == "짧은 변/8", r["h_why"])
    # 가운데(x=50) 위 칸의 굽힘 응력 σx = M·z/I
    e = np.argmin(np.abs(m.ecen[:, 0] - 50 - r["h"] / 2) + np.abs(m.ecen[:, 2] - (H / 2 - r["h"] / 2)) + np.abs(m.ecen[:, 1] - r["h"] / 2))
    x, z = m.ecen[e, 0], m.ecen[e, 2]
    sx = (r["_U"][(3 * m.conn[e][:, None] + np.arange(3)).ravel()] @ F._B(F._dN((0, 0, 0), r["h"])).T @ (F._D(AL["nu"]) * AL["E"]).T)[0]
    sx_exact = 100 * (L - x) * z / I
    ok("굽힘 응력 σx = M·z/I ±5%(x≈50 윗면 칸)", abs(sx - sx_exact) / sx_exact < 0.05, f"FEM {sx:.2f} · 정답 {sx_exact:.2f} MPa")
    ok("안전율 = 항복/최대", abs(r["safety"] - AL["yield"] / r["max_vm"]) < 1e-9, f"{r['safety']:.2f}")
    ok("그림 PNG", os.path.getsize(r["png"]) > 20000, r["png"])
    ok("하중 합 = 100 N", np.allclose(r["load_total_N"], [0, 0, -100]), r["load_total_N"])


def tension():
    exact = 1000.0 * L / (AL["E"] * A)
    r, u, _ = beam(1000.0, [1, 0, 0])
    err = (u[0] - exact) / exact
    ok("② 인장 늘어남 FL/EA ±5%", abs(err) < 0.05, f"FEM {u[0]:.6f} · 정답 {exact:.6f} mm · 오차 {100 * err:+.2f}%")
    ok("인장 응력 ≈ F/A(가운데 칸)", abs(np.median(r["_vm"]) - 1000 / A) / (1000 / A) < 0.05, f"{np.median(r['_vm']):.3f} MPa")


def convergence():
    exact = -100 * L ** 3 / (3 * AL["E"] * I)
    errs = []
    for h in (5.0, 2.5, 1.25):
        r, u, _ = beam(100.0, [0, 0, -1], h=h)
        errs.append(abs(u[2] - exact) / abs(exact))
    ok("③ 격자 반으로 → 외팔보 오차 줄어듦", errs[0] > errs[1] > errs[2], " → ".join(f"{100 * e:.2f}%" for e in errs))
    ex = 1000.0 * L / (AL["E"] * A); et = []
    for h in (5.0, 2.5):
        r, u, _ = beam(1000.0, [1, 0, 0], h=h)
        et.append(abs(u[0] - ex) / ex)
    ok("③ 격자 반으로 → 인장 오차 줄어듦", et[0] > et[1], " → ".join(f"{100 * e:.2f}%" for e in et))


def drum():
    p = M.new_part("드럼")
    M.new_feature(p, "pad", profile="circle", d=110.0, depth=120.0)
    M.new_feature(p, "shell", t=3.0, open=">Z")
    M.new_feature(p, "pattern", d=4.0, r=40.0, n=6.0)
    F.set_setup(p, "PP", ["바닥면"], [{"face": "바깥 옆면", "force": 50.0, "dir": [1, 0, 0]}], method="voxel")
    t0 = time.time()
    r = F.run_part(p, png=os.path.join(OUT, "fem_drum.png"))
    dt = time.time() - t0
    res = p["fem"]["result"]
    ok("④ 드럼 D110 t3 PP · 바닥 고정 · 옆면 50N — 2분 안", dt < 120,
       f"{dt:.1f}초(풀이 {res['solve_s']}초) · 요소 {res['n_elem']:,} · 자유도 {res['n_dof']:,} · h {res['h']}({res['h_why']})")
    ok("드럼 결과 숫자", res["max_disp"] > 0 and res["max_vm"] > 0 and res["safety"] > 1,
       f"최대 변위 {res['max_disp']:.4f} mm · 최대 응력 {res['max_vm']:.3f} MPa · 안전율 {res['safety']:.0f} · 무게 {res['mass_g']:.0f} g")
    ok("드럼 하중 합 = 50 N", np.allclose(res["load_total_N"], [50, 0, 0]), res["load_total_N"])
    ok("드럼 그림 PNG", os.path.getsize(res["png"]) > 20000, res["png"])
    ok("part['fem'] 에 조건 · 결과 기록, JSON 저장 가능", "setup" in p["fem"] and "result" in p["fem"] and json.dumps(p["fem"], ensure_ascii=False))
    ok("면 태그로 고름(바닥면 · 바깥 옆면)", {"바닥면", "바깥 옆면"} <= set(p.get("face_tags", {})))
    # 무게는 실제 입체 부피 × 밀도(격자 계단 부피는 얇은 벽에서 몇 % 큼)
    solid = M.rebuild(p)[0]
    real = solid.val().Volume() * F.MATERIALS["PP"]["rho"] / 1000
    ok("드럼 무게 = 실제 부피 × 밀도", abs(res["mass_g"] - real) < 1e-6, f"{res['mass_g']:.1f} g · 격자 부피 차 {100 * res['vox_vol_err']:+.1f}%")
    ok("격자 부피 차 ±15% 안", abs(res["vox_vol_err"]) < 0.15)


def pressure():
    s = cq.Workplane("XY").box(40, 40, 4)
    bot = M.find_face(s, F.face_by_normal(s, (0, 0, -1), "max"))
    top = M.find_face(s, F.face_by_normal(s, (0, 0, 1)))
    r = F.run(s, "스테인리스", [bot], [{"face": top, "pressure": 0.1}], method="voxel")
    ok("압력 0.1 MPa × 40×40 = 160 N(면을 미는 쪽 -z)", np.allclose(r["load_total_N"], [0, 0, -160], atol=1e-6), r["load_total_N"])


def errors():
    s = bar()
    try:
        F.run(s, "알루미늄", [], [{"face": M.find_face(s, F.face_by_normal(s, (1, 0, 0))), "force": 1, "dir": [0, 0, 1]}], method="voxel")
        ok("고정 없음 → 오류", False)
    except RuntimeError as e:
        ok("고정 없음 → 오류", "고정" in str(e), str(e))
    try:
        F.set_setup({}, "강철", [], [])
        ok("없는 재질 → 오류", False)
    except KeyError as e:
        ok("없는 재질 → 오류", True, str(e))


def params_and_coarse():
    """파라미터(=D) 부품: env 없이 doc 만 · 다시 만든 뒤 아무것도 없이 불러도 풀림. 격자가 벽보다 굵으면 「믿을 수 없음」."""
    d = M.new_doc(); d["params"] = [{"name": "D", "expr": "110"}, {"name": "T", "expr": "3"}]
    p = M.new_part("드럼"); d["parts"] = [p]
    M.new_feature(p, "pad", profile="circle", d="=D", depth=120.0)
    M.new_feature(p, "shell", t="=T", open=">Z")
    F.set_setup(p, "PP", ["바닥면"], [{"face": "바깥 옆면", "force": 50.0, "dir": [1, 0, 0]}], h=2.0, method="voxel")
    r1 = F.run_part(p, doc=d)
    ok("파라미터 부품 · run_part(part, doc=문서)", r1["max_disp"] > 0, f"{r1['max_disp']:.4f} mm")
    M.rebuild_doc(d)
    r2 = F.run_part(p)
    ok("파라미터 부품 · 다시 만든 뒤 run_part(part) 만으로", abs(r2["max_disp"] - r1["max_disp"]) < 1e-12)
    p.pop("_ctx", None)
    try:
        F.run_part(p); ok("파라미터 부품 · 값 없으면 알기 쉬운 오류", False)
    except RuntimeError as e:
        ok("파라미터 부품 · 값 없으면 알기 쉬운 오류", "doc=" in str(e), str(e)[:80])
    F.set_setup(p, "PP", ["바닥면"], [{"face": "바깥 옆면", "force": 50.0, "dir": [1, 0, 0]}], h=4.0, method="voxel")
    r4 = F.run_part(p, doc=d)
    ok("격자 4 > 벽 3 → 「결과를 믿을 수 없음」 경고", any("믿을 수 없음" in w for w in r4["warnings"]),
       f"h4 변위 {r4['max_disp']:.3f} = h2 의 {r4['max_disp'] / r1['max_disp']:.0f}배 · {r4['warnings']}")
    ok("격자 2 (벽 3) → 「믿을 수 없음」 없음", not any("믿을 수 없음" in w for w in r1["warnings"]), r1["warnings"])


# ───────── 2차 사면체(Netgen, 기본 방법) ─────────
def tet_beam():
    exact = -100 * L ** 3 / (3 * AL["E"] * I)
    r, u, m = beam(100.0, [0, 0, -1], png=os.path.join(OUT, "fem_tet_cantilever.png"), method="tet")
    err = (u[2] - exact) / exact
    ok("[사면체] ① 외팔보 처짐 FL³/3EI ±1%", abs(err) < 0.01, f"FEM {u[2]:.5f} · 정답 {exact:.5f} mm · 오차 {100 * err:+.2f}% · maxh {r['h']}({r['h_why']}) · 요소 {r['n_elem']}")
    ok("[사면체] 기본 방법 = tet", r["method"] == "tet" and F.set_setup({}, "PP", [], [])["method"] == "tet")
    top = (np.abs(m.xyz[:, 2] - H / 2) < 1e-6) & (np.abs(m.xyz[:, 0] - 50) < 3) & ~np.isnan(r["_vm_node"])
    sx = np.mean(r["_vm_node"][top]); x = np.mean(m.xyz[top, 0])
    sx_exact = 100 * (L - x) * (H / 2) / I
    ok("[사면체] 굽힘 응력 M·c/I ±3%(x≈50 윗면 절점)", abs(sx - sx_exact) / sx_exact < 0.03, f"FEM {sx:.2f} · 정답 {sx_exact:.2f} MPa")
    ok("[사면체] 그림 PNG", os.path.getsize(r["png"]) > 20000, r["png"])
    ok("[사면체] 해석 탭 값(_mesh.ecen · _vm 요소 수 같음)", len(r["_mesh"].ecen) == len(r["_vm"]) == r["n_elem"])
    sf = F.surface(r)
    ok("[사면체] 3D 색 입히기용 겉 삼각형", sf["tris"].shape[1] == 3 and len(sf["vm"]) == len(sf["tris"]) and not np.isnan(sf["vm_node"]).any(),
       f"삼각형 {len(sf['tris']):,}")
    ex = 1000.0 * L / (AL["E"] * A)
    r, u, _ = beam(1000.0, [1, 0, 0], method="tet")
    err = (u[0] - ex) / ex
    ok("[사면체] ② 인장 FL/EA ±1%", abs(err) < 0.01, f"FEM {u[0]:.6f} · 정답 {ex:.6f} mm · 오차 {100 * err:+.2f}%")
    eb, et = [], []
    for h in (5.0, 3.3, 2.5):
        r, u, _ = beam(100.0, [0, 0, -1], h=h, method="tet"); eb.append(abs(u[2] - exact) / abs(exact))
        r, u, _ = beam(1000.0, [1, 0, 0], h=h, method="tet"); et.append(abs(u[0] - ex) / ex)
    ok("[사면체] ③ 격자 줄이면 외팔보 오차 줄어듦", eb[0] > eb[1] > eb[2], " → ".join(f"{100 * e:.2f}%" for e in eb))
    ok("[사면체] ③ 격자 줄이면 인장 오차 줄어듦", et[0] > et[1] > et[2], " → ".join(f"{100 * e:.2f}%" for e in et))
    s = cq.Workplane("XY").box(40, 40, 4)
    bot = M.find_face(s, F.face_by_normal(s, (0, 0, -1), "max")); topf = M.find_face(s, F.face_by_normal(s, (0, 0, 1)))
    r = F.run(s, "스테인리스", [bot], [{"face": topf, "pressure": 0.1}])
    ok("[사면체] 압력 면 적분 0.1 MPa × 40×40 = 160 N(-z)", np.allclose(r["load_total_N"], [0, 0, -160], atol=1e-6), r["load_total_N"])
    cyl = cq.Workplane("XY").circle(10).extrude(50)
    side = next(f for f in cyl.val().Faces() if f.geomType() == "CYLINDER")
    r = F.run(cyl, "알루미늄", [M.find_face(cyl, F.face_by_normal(cyl, (0, 0, -1), "max"))], [{"face": side, "pressure": 1.0}])
    ok("[사면체] 원통 둘레 고른 압력 합력 ≈ 0", np.linalg.norm(r["load_total_N"]) < 1e-3 * 2 * np.pi * 10 * 50, r["load_total_N"])


def tet_drum():
    p = M.new_part("드럼")
    M.new_feature(p, "pad", profile="circle", d=110.0, depth=120.0)
    M.new_feature(p, "shell", t=3.0, open=">Z")
    M.new_feature(p, "pattern", d=4.0, r=40.0, n=6.0)
    F.set_setup(p, "PP", ["바닥면"], [{"face": "바깥 옆면", "force": 50.0, "dir": [1, 0, 0]}])
    t0 = time.time()
    r = F.run_part(p, png=os.path.join(OUT, "fem_tet_drum.png"))
    dt = time.time() - t0
    res = p["fem"]["result"]
    ok("[사면체] ④ 드럼 D110 t3 PP · 바닥 고정 · 옆면 50N — 2분 안", dt < 120,
       f"{dt:.1f}초(격자 {res['mesh_s']} · 풀이 {res['solve_s']}초, {res['solver']}) · 요소 {res['n_elem']:,} · 자유도 {res['n_dof']:,} · maxh {res['h']}({res['h_why']})")
    m = r["_mesh"]; X = m.xyz; rr = np.hypot(X[:, 0], X[:, 1])
    band = (X[:, 2] > 20) & (X[:, 2] < 100)
    # 벽 두께 방향 절점 층: 옆벽 절점의 반지름이 바깥(55) · 안(52) 말고도 중간에 있는지(2차 요소 중간 절점 포함)
    mid = band & (rr > 52.4) & (rr < 54.6)
    ok("[사면체] 벽 두께 방향 절점 3층 이상(바깥 · 중간 · 안)", mid.sum() > 0.2 * (band & (rr > 54.9)).sum(),
       f"중간 절점 {int(mid.sum()):,} · 바깥 면 절점 {int((band & (rr > 54.9)).sum()):,}")
    ok("[사면체] 드럼 결과 숫자", res["max_disp"] > 0 and res["max_vm"] > 0 and res["safety"] > 1,
       f"최대 변위 {res['max_disp']:.4f} mm · 최대 응력 {res['max_vm']:.3f} · 99% {res['vm_p99']:.3f} MPa · 안전율 {res['safety']:.0f} · 무게 {res['mass_g']:.1f} g")
    solid = M.rebuild(p)[0]
    ok("[사면체] 무게 = 실제 부피 × 밀도", abs(res["mass_g"] - solid.val().Volume() * F.MATERIALS["PP"]["rho"] / 1000) < 1e-6)
    ok("[사면체] 하중 합 50 N · PNG · JSON", np.allclose(res["load_total_N"], [50, 0, 0], atol=1e-6) and os.path.getsize(res["png"]) > 20000
       and json.dumps(p["fem"], ensure_ascii=False))
    F.set_setup(p, "PP", ["바닥면"], [{"face": "바깥 옆면", "force": 50.0, "dir": [1, 0, 0]}], h=4.5)
    r2 = F.run_part(p)
    ok("[사면체] maxh 4.5 → 기본(≈3) 변위 차 1% 안(수렴)", abs(r2["max_disp"] - res["max_disp"]) / res["max_disp"] < 0.01,
       f"{r2['max_disp']:.5f} / {res['max_disp']:.5f} mm")


for n, f in [("사면체 보 · 막대", tet_beam), ("사면체 드럼", tet_drum), ("파라미터 · 굵은 격자", params_and_coarse), ("재질", materials), ("요소", element), ("외팔보", cantilever), ("인장", tension), ("수렴", convergence),
             ("압력", pressure), ("오류", errors), ("드럼", drum)]:
    t(n, f)
print(f"\n결과 폴더 {OUT}")
print("모두 통과" if bad == 0 else f"실패 {bad}개")
sys.exit(1 if bad else 0)
