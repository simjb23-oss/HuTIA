# 휴티아 0.8 접촉 해석 시험(김호철) — engine/venv/Scripts/python.exe src/selftest_contact.py [결과 폴더]
# 두 블록 헤르츠 접촉: 구면 블록(R20, 알루미늄)을 평평한 블록(알루미늄) 위에 눌러, 접촉힘 F 에서
#   접촉 반지름 a = (3FR/4E*)^(1/3) · 최대 압력 p0 = 3F/(2πa²) 와 ±5%. 대칭이라 1/4 만 푼다(대칭면 두 개).
import sys, os, json, math, time, tempfile
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import cadquery as cq
import hutia_model as M
import hutia_fem as F
import hutia_fem_contact as CT

OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="hutia_contact_")
os.makedirs(OUT, exist_ok=True)
bad = 0


def ok(n, c, m=""):
    global bad
    if not c: bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


R, Wd, Hcap, Hb = 20.0, 10.0, 5.0, 10.0  # 블록 10 mm ≈ 12a — 반무한 가정과 1~2% 안
AL = F.MATERIALS["알루미늄"]
H_DELTA, H_FINE = float(os.environ.get("CT_DELTA", 0.02)), float(os.environ.get("CT_H", 0.1))
Es = 1.0 / (2 * (1 - AL["nu"] ** 2) / AL["E"])


def face(s, n, ext="max"):
    return M.find_face(s, F.face_by_normal(s, n, ext))


def hertz(delta, h_fine, a_guess=0.8):
    up = cq.Workplane("XY").sphere(R).translate((0, 0, R)).intersect(cq.Workplane("XY").box(Wd, Wd, Hcap, centered=False))
    lo = cq.Workplane("XY").box(Wd, Wd, Hb, centered=False).translate((0, 0, -Hb))
    fu = up.val().Faces(); fl = lo.val().Faces()
    sph = [f for f in fu if f.geomType() == "SPHERE"][0]
    top_u = face(up, (0, 0, 1)); xs_u = face(up, (-1, 0, 0)); ys_u = face(up, (0, -1, 0))
    top_l = face(lo, (0, 0, 1)); bot_l = face(lo, (0, 0, -1)); xs_l = face(lo, (-1, 0, 0)); ys_l = face(lo, (0, -1, 0))
    ref_l = [(p, hf) for p, hf in CT.disc_points((0, 0, 0), (0, 0, 1), 1.3 * a_guess, h_fine)]
    ref_u = [((p[0], p[1], R - math.sqrt(R * R - p[0] ** 2 - p[1] ** 2)), hf) for p, hf in ref_l]
    bodies = [{"solid": up, "material": "알루미늄", "h": 2.5, "refine": ref_u},
              {"solid": lo, "material": "알루미늄", "h": 2.5, "refine": ref_l}]
    r = CT.run_contact(bodies, pairs=[(0, sph, 1, top_l)], fixed=[(1, bot_l)],
                       symmetry=[(0, xs_u, 0), (0, ys_u, 1), (1, xs_l, 0), (1, ys_l, 1)],
                       press=[(0, top_u, [None, None, -delta])], gap_max=(1.5 * a_guess) ** 2 / (2 * R))
    return r


def check():
    t0 = time.time()
    r = hertz(H_DELTA, H_FINE)
    dt = time.time() - t0
    Fq = r["contact_force_abs_N"]; Ff = 4 * Fq  # 1/4 모형 → 전체 힘
    a = (3 * Ff * R / (4 * Es)) ** (1 / 3); p0 = 3 * Ff / (2 * math.pi * a * a)
    b = r["_bodies"][1]; X = b["mesh"].xyz
    top = np.abs(X[:, 2]) < 1e-9
    rr = np.hypot(X[:, 0], X[:, 1])
    p = -b["sig"][:, 2]
    m = top & ~np.isnan(p)
    i0 = np.flatnonzero(m)[np.argmin(rr[m])]
    p_fem = float(p[i0])
    ok("접촉힘 = 누른 쪽 반력(λ 합 · 수직)", r["contact_force_N"][2] > 0 and abs(r["contact_force_N"][0]) < 1e-6 * Fq, r["contact_force_N"])
    # 압력 분포를 헤르츠 꼴 p0√(1−r²/a²) 로 맞춰 p0 · a 를 구한다(p² 와 r² 직선) — 절점 하나(대칭 모서리의 중심 절점은
    # 요소 몇 개 평균이라 튐)에 기대지 않게. 중심 절점 값은 참고로 적는다.
    sel = m & (rr < 0.9 * a) & (p > 0)
    rs, ps = rr[sel], p[sel]
    A_ = np.vstack([np.ones_like(rs), rs ** 2]).T
    c0, c1 = np.linalg.lstsq(A_, ps ** 2, rcond=None)[0]
    p0_fit = math.sqrt(c0); a_fit = math.sqrt(-c0 / c1)
    e_p = (p0_fit - p0) / p0
    ok("① 헤르츠 최대 압력 p0 ±5%(압력 분포 맞춤)", abs(e_p) < 0.05,
       f"FEM {p0_fit:.1f} / 정답 {p0:.1f} MPa ({100 * e_p:+.2f}%) · 중심 절점 값 {p_fem:.1f}({100 * (p_fem - p0) / p0:+.1f}%) · 전체 힘 {Ff:.1f} N · 맞춘 점 {int(sel.sum())}")
    e_a = (a_fit - a) / a
    ok("② 헤르츠 접촉 반지름 a ±5%(압력 분포 맞춤)", abs(e_a) < 0.05, f"FEM {a_fit:.4f} / 정답 {a:.4f} mm ({100 * e_a:+.2f}%)")
    ra = np.hypot(r["_active_pts"][:, 0], r["_active_pts"][:, 1]).max()
    ok("닿은 절점 가장 바깥 ≈ a(격자 한 칸 안)", abs(ra - a) < 0.15 * a, f"{ra:.4f} mm · 닿은 절점 {r['n_contact_nodes']} / 후보 {r['n_candidates']}")
    ok("파고듦 없음 · 활성 집합 수렴", r["min_gap"] > -1e-9 and not r["warnings"], f"최소 틈 {r['min_gap']:.2e} · {r['iterations']}회")
    ok("2분 안", dt < 120, f"{dt:.1f}초 · 요소 {r['n_elem']:,}")
    rx = np.linspace(0, 1.3 * a, 100)
    r["_plot_r"] = (rr[m & (rr < 1.6 * a)], p[m & (rr < 1.6 * a)])
    r["_plot_r_exact"] = (rx, p0 * np.sqrt(np.clip(1 - rx ** 2 / a ** 2, 0, None)))
    r["png"] = CT.plot(r, os.path.join(OUT, "contact_hertz.png"), "휴티아 접촉 해석 — 헤르츠(구 R20 · 평판, 알루미늄, 1/4 모형)")
    ok("PNG · JSON", os.path.getsize(r["png"]) > 20000 and json.dumps({k: v for k, v in r.items() if not k.startswith("_")}, ensure_ascii=False))
    S["r"] = r; S["err"] = (e_p, e_a)


def screw():
    # 스크류 · 스트레이너처럼 맞닿는 두 면: 떨어진 면은 힘이 0(닿지 않으면 λ=0) — 틈 0.05 를 두면 0.03 누를 땐 접촉 없음
    up = cq.Workplane("XY").box(10, 10, 5, centered=(True, True, False)).translate((0, 0, 0.05))
    lo = cq.Workplane("XY").box(10, 10, 5, centered=(True, True, False)).translate((0, 0, -5))
    r = CT.run_contact([{"solid": up, "material": "POM", "h": 2.5}, {"solid": lo, "material": "스테인리스", "h": 2.5}],
                       pairs=[(0, face(up, (0, 0, -1)), 1, face(lo, (0, 0, 1)))], fixed=[(1, face(lo, (0, 0, -1)))],
                       press=[(0, face(up, (0, 0, 1)), [0, 0, -0.03])], gap_max=0.2)
    ok("③ 틈이 남으면 접촉힘 0", r["n_contact_nodes"] == 0 and r["contact_force_abs_N"] == 0, r["n_contact_nodes"])
    r = CT.run_contact([{"solid": up, "material": "POM", "h": 2.5}, {"solid": lo, "material": "스테인리스", "h": 2.5}],
                       pairs=[(0, face(up, (0, 0, -1)), 1, face(lo, (0, 0, 1)))], fixed=[(1, face(lo, (0, 0, -1)))],
                       press=[(0, face(up, (0, 0, 1)), [0, 0, -0.1])], gap_max=0.2)
    # 평평한 두 블록: 0.05 를 지나 더 누른 0.05 만큼 — 양쪽이 같이 줄어든다(윗면은 옆으로 묶여 있어 정확히 1차원은 아님 → 힘만 어림 비교)
    Fz = r["contact_force_abs_N"]
    k_up = F.MATERIALS["POM"]["E"] * 100 / 5; k_lo = F.MATERIALS["스테인리스"]["E"] * 100 / 5
    F1 = 0.05 / (1 / k_up + 1 / k_lo)
    ok("④ 맞닿으면 면 전체 접촉 · 힘 ≈ 직렬 스프링(옆 묶임 탓 ±30%)", r["n_contact_nodes"] > 20 and abs(Fz / F1 - 1) < 0.3,
       f"{Fz:.1f} N / 어림 {F1:.1f} N · 닿은 절점 {r['n_contact_nodes']}")


S = {}
for n, f in [("헤르츠", check), ("평면 맞닿음", screw)]:
    try: f()
    except Exception as e:
        import traceback; traceback.print_exc(); ok(n, False, repr(e))
print("결과 폴더", OUT)
print("모두 통과" if not bad else f"실패 {bad}개")
sys.exit(1 if bad else 0)
