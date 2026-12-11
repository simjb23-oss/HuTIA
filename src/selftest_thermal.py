# 휴티아 0.8 열 해석 시험(김호철) — engine/venv/Scripts/python.exe src/selftest_thermal.py [결과 폴더]
# 1차원 벽 전도 정답 ±2%: (가) 양쪽 온도 고정 → 직선 · (나) 한쪽 열 넣고 한쪽 대류 → T = T∞ + q/h + q(L−x)/k
# 원통 벽(로그 분포) ±2% · 격자 줄이면 정답 쪽 · 열 균형(들어간 열 = 나간 열) · 모터 하우징(발열 → 겉면 대류) 2분 안
import sys, os, json, time, tempfile
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import cadquery as cq
import hutia_model as M
import hutia_fem as F
import hutia_fem_thermal as TH

OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="hutia_thermal_")
os.makedirs(OUT, exist_ok=True)
bad = 0


def ok(n, c, m=""):
    global bad
    if not c: bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


def t(n, f):
    try: f()
    except Exception as e:
        import traceback; traceback.print_exc(); ok(n, False, repr(e))


L, W = 10.0, 20.0  # 벽 두께 10 mm(x), 단면 20×20


def wall():
    s = cq.Workplane("XY").box(L, W, W, centered=(False, True, True))
    return s, M.find_face(s, F.face_by_normal(s, (-1, 0, 0))), M.find_face(s, F.face_by_normal(s, (1, 0, 0)))


def fixed_both():
    s, a, b = wall()
    r = TH.run_thermal(s, "ABS", fixed_T=[{"face": a, "T": 80.0}, {"face": b, "T": 20.0}], h=4.0)
    X = r["_mesh"].xyz; Tn = r["_T_node"]
    ex = 80.0 - 60.0 * X[:, 0] / L
    e = np.nanmax(np.abs(Tn - ex)) / 60.0
    ok("① 1차원 벽 · 양쪽 온도 고정(80 → 20°C) — 모든 절점 정답 ±2%", e < 0.02, f"최대 오차 {100 * e:.2e}% (온도 차 기준) · 요소 {r['n_elem']}")
    # 지나는 열 = kAΔT/L
    q_ex = 0.17e-3 * W * W * 60.0 / L
    ok("단열 옆면은 열이 안 샘(온도가 y · z 로 안 바뀜)", np.nanstd(Tn[np.abs(X[:, 0] - L / 2) < 1e-6]) < 1e-6 if (np.abs(X[:, 0] - L / 2) < 1e-6).any() else True)
    S["q_ex"] = q_ex


def flux_conv():
    s, a, b = wall()
    q = 2000.0 * 1e-6  # 2,000 W/m² = 0.002 W/mm²
    hc, Ti = 25.0, 25.0
    r = TH.run_thermal(s, "ABS", heat=[{"face": a, "q": q}], conv=[{"face": b, "h": hc, "T_inf": Ti}], h=4.0,
                       png=os.path.join(OUT, "thermal_wall.png"))
    X = r["_mesh"].xyz; Tn = r["_T_node"]
    k = 0.17e-3
    ex = Ti + q / (hc * 1e-6) + q * (L - X[:, 0]) / k
    e = np.nanmax(np.abs(Tn - ex) / (ex - Ti))
    ok("② 1차원 벽 · 열 넣는 면 + 대류 면 — 정답 ±2%", e < 0.02,
       f"뜨거운 면 {np.nanmax(Tn):.3f} / 정답 {Ti + q / (hc * 1e-6) + q * L / k:.3f}°C · 최대 오차 {100 * e:.2e}%")
    ok("열 균형: 들어간 열 = 대류로 나간 열", abs(r["heat_in_W"] - r["heat_out_conv_W"]) < 1e-6 * r["heat_in_W"] + 1e-12,
       f"{r['heat_in_W']:.6f} / {r['heat_out_conv_W']:.6f} W")
    ok("PNG · JSON", os.path.getsize(r["png"]) > 20000 and json.dumps({k: v for k, v in r.items() if not k.startswith("_")}, ensure_ascii=False))
    ok("ABS 한계(80°C) 넘으면 경고", r["max_T"] > 80 and any("사용 한계" in w for w in r["warnings"]), r["warnings"])


def cylinder():
    r1, r2, H = 10.0, 20.0, 10.0
    errs = []
    for h in (5.0, 2.5, 1.25):
        s = cq.Workplane("XY").circle(r2).circle(r1).extrude(H)
        fs = s.val().Faces()
        cyl = sorted([f for f in fs if f.geomType() == "CYLINDER"], key=lambda f: f.Area())
        r = TH.run_thermal(s, "알루미늄", fixed_T=[{"face": cyl[0], "T": 100.0}, {"face": cyl[-1], "T": 20.0}], h=h)
        X = r["_mesh"].xyz; Tn = r["_T_node"]; rr = np.hypot(X[:, 0], X[:, 1])
        ex = 100.0 - 80.0 * np.log(rr / r1) / np.log(r2 / r1)
        errs.append(np.nanmax(np.abs(Tn - ex)) / 80.0)
    ok("③ 원통 벽(로그 분포) 정답 ±2%", errs[-1] < 0.02, " → ".join(f"{100 * e:.3f}%" for e in errs))
    ok("격자 줄이면 정답 쪽", errs[0] > errs[1] > errs[2])


def housing():
    p = M.new_part("모터 하우징")
    M.new_feature(p, "pad", profile="circle", d=120.0, depth=150.0)
    M.new_feature(p, "shell", t=3.0, open=">Z")
    # 모터(5 W)가 안쪽 바닥(모터 받침)에 붙어 열을 넣고, 겉 옆면 · 겉 바닥은 방 공기(25°C, 자연 대류 10 W/m²K),
    # 안쪽 옆면은 데워진 안 공기(40°C, 5 W/m²K)와 주고받는다
    TH.set_thermal(p, "ABS", heat=[{"face": "안쪽 바닥", "W": 5.0}],
                   conv=[{"face": "바깥 옆면", "h": 10.0, "T_inf": 25.0}, {"face": "바닥면", "h": 10.0, "T_inf": 25.0},
                         {"face": "안쪽 옆면", "h": 5.0, "T_inf": 40.0}])
    t0 = time.time()
    r = TH.run_part(p, png=os.path.join(OUT, "thermal_housing.png"))
    dt = time.time() - t0
    TH.plot(r, os.path.join(OUT, "thermal_housing_below.png"), "휴티아 열 해석 — 모터 하우징(아래에서 본 모습)", view=(-35, -55))
    res = p["fem"]["thermal"]
    ok("④ 모터 하우징 ABS · 안쪽 바닥 5 W · 겉면 대류 — 2분 안", dt < 120,
       f"{dt:.1f}초 · 요소 {res['n_elem']:,} · 최고 {res['max_T']:.1f}°C(자리 {res['max_T_at']}) · 최저 {res['min_T']:.1f}°C")
    ok("열 균형(들어간 5 W = 대류 면들로 오간 열의 합)", abs(res["heat_out_conv_W"] - 5.0) < 0.01, f"{res['heat_out_conv_W']:.4f} W")
    ok("가장 뜨거운 곳 = 발열 면(바닥) 쪽", res["max_T_at"][2] < 10)
    ok("결과 저장 part[fem][thermal] · 색칠용 _T(요소) · _mesh.ecen", "thermal" in p["fem"] and len(r["_T"]) == len(r["_mesh"].ecen)
       and json.dumps(p["fem"], ensure_ascii=False))
    ok("고정 · 대류 없으면 막음", _raises(lambda: TH.run_thermal(M.rebuild(p)[0], "ABS", heat=[{"face": M.rebuild(p)[0].val().Faces()[0], "W": 1}], h=10)))


def _raises(f):
    try:
        f(); return False
    except RuntimeError:
        return True


S = {}
for n, f in [("벽 온도 고정", fixed_both), ("벽 열 · 대류", flux_conv), ("원통 벽", cylinder), ("모터 하우징", housing)]:
    t(n, f)
print("결과 폴더", OUT)
print("모두 통과" if not bad else f"실패 {bad}개")
sys.exit(1 if bad else 0)
