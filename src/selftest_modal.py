# 휴티아 0.8 진동 해석 시험(김호철) — engine/venv/Scripts/python.exe src/selftest_modal.py [결과 폴더]
# 외팔보 고유진동수 6개 = 오일러-베르누이 (βL)²/(2π)·√(EI/ρA)/L² ±2% · 격자 줄이면 정답 쪽 · 질량 = ρV ·
# 자유 상태는 강체 모드 6개를 건너뜀 · 드럼 2분 안 · 회전수(드럼 · 감속 전 모터)와 겹치면 공진 경고
import sys, os, json, time, tempfile
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import cadquery as cq
import hutia_model as M
import hutia_fem as F
import hutia_fem_modal as MO
import hutia_fem_tet as TT

OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="hutia_modal_")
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


AL = F.MATERIALS["알루미늄"]
L, A_ = 200.0, 5.0  # 가는 보(L/a = 40) — 전단 · 회전 관성 영향이 1% 밑이라 오일러-베르누이가 정답
BL = [1.8751041, 1.8751041, 4.6940911, 4.6940911, 7.8547574, 7.8547574]  # y · z 굽힘 1~3차(정사각 단면이라 짝)


def bar():
    return cq.Workplane("XY").box(L, A_, A_, centered=(False, True, True))


def exact():
    EI = AL["E"] * A_ ** 4 / 12; rA = AL["rho"] * 1e-9 * A_ * A_
    return np.array([b ** 2 / (2 * np.pi) * np.sqrt(EI / rA) / L ** 2 for b in BL])


def beam(h, png=None):
    s = bar()
    root = M.find_face(s, F.face_by_normal(s, (-1, 0, 0)))
    return MO.modal(s, "알루미늄", [root], n=6, h=h, png=png, title="외팔보 진동 시험")


def mass():
    s = bar(); msh = TT.mesh(s, 5.0)
    Mm = MO.mass_matrix(msh, AL["rho"] * 1e-9)
    tot = Mm.sum() / 3  # 3 방향 같은 값
    ok("일관 질량 합 = ρV", abs(tot - AL["rho"] * 1e-9 * L * A_ * A_) / tot < 1e-9, f"{tot * 1e6:.4f} g")
    ok("질량 행렬 대칭", abs(Mm - Mm.T).max() < 1e-18)


def cantilever():
    ex = exact()
    r = beam(2.5, png=os.path.join(OUT, "modal_cantilever.png"))
    f = np.array(r["freqs_hz"]); err = (f - ex) / ex
    ok("① 외팔보 고유진동수 6개 모두 정답 ±2%", r["n_modes"] == 6 and np.abs(err).max() < 0.02,
       " · ".join(f"{i + 1}차 {a:.1f}/{b:.1f}({100 * e:+.2f}%)" for i, (a, b, e) in enumerate(zip(f, ex, err)))
       + f" · 요소 {r['n_elem']} · {r['time_s']}초")
    d = np.array(r["mode_dir"])
    ok("모드 모양 = y · z 굽힘(축 방향 x 움직임 1% 밑)", (d[:, 0] < 0.01).all(), d.round(2).tolist())
    ok("낮은 차수부터 정렬", (np.diff(f) >= -1e-9).all())
    ok("PNG · JSON(밑줄 없는 칸)", os.path.getsize(r["png"]) > 20000
       and json.dumps({k: v for k, v in r.items() if not k.startswith("_")}, ensure_ascii=False))
    S["beam"] = r


def convergence():
    # 일관 질량 · 적합 요소는 위에서 내려온다(격자 줄이면 진동수가 줄며 한 값으로 모임). 3차 굽힘은 오일러-베르누이보다
    # 전단 · 회전 관성만큼 조금 낮은 것이 맞다(티모셴코 어림 −0.6% 안팎) — 그래서 「정답과 차」 대신 「내려오며 모임」을 본다.
    fs = []
    for h in (10.0, 5.0, 2.5, 1.25):
        r = S["beam"] if h == 2.5 else beam(h)
        fs.append(np.array(r["freqs_hz"])[4:].mean())
    d = [abs(fs[i] - fs[i + 1]) / fs[-1] for i in range(3)]
    ok("② 격자 줄이면 위에서 내려오며 모임(3차 굽힘)", fs[0] > fs[1] > fs[2] > fs[3] and d[0] > d[1] > d[2] and d[2] < 0.002,
       " → ".join(f"{f:.2f}" for f in fs) + " Hz · 차 " + " → ".join(f"{100 * x:.3f}%" for x in d))
    ex = exact()[4]
    ok("가장 고운 격자도 오일러-베르누이 ±2% 안", abs(fs[3] - ex) / ex < 0.02, f"{100 * (fs[3] - ex) / ex:+.2f}%")


def free():
    s = bar()
    r = MO.modal(s, "알루미늄", [], n=3, h=5.0)
    ex = 22.3733 / (2 * np.pi) * np.sqrt(AL["E"] * A_ ** 4 / 12 / (AL["rho"] * 1e-9 * A_ * A_)) / L ** 2  # 자유-자유 1차 (4.7300)²
    e = (r["freqs_hz"][0] - ex) / ex
    ok("③ 자유 상태: 강체 모드 6개 건너뛰고 첫 굽힘 ±2%", r["free"] and abs(e) < 0.02 and r["freqs_hz"][0] > 100,
       f"{r['freqs_hz'][0]:.1f} / {ex:.1f} Hz ({100 * e:+.2f}%)")


def resonance():
    w, hits = MO.resonance([100.0, 300.0], MO.drive(80, 70))  # 모터 5,600 rpm = 93.3 Hz → 100 Hz 와 +7.1%
    ok("공진 판정: 모터 93.3 Hz ↔ 100 Hz(+7%) 잡음", any(h["mode"] == 1 and h["order"] == 1 and "모터" in h["source"] for h in hits), w)
    ok("공진 판정: 2차 가진 186.7 Hz · 3차 280 Hz ↔ 300 Hz(+7%) 잡음", any(h["mode"] == 2 and h["order"] == 3 for h in hits))
    w2, h2 = MO.resonance([100.0], MO.drive(80, 30))  # 모터 40 Hz · 80 · 120 Hz — 100 과 20% 넘게 떨어짐
    ok("멀면 경고 없음", not w2 and not h2)
    ok("drive(80, 30) = 드럼 80 · 모터 2,400 rpm", [s["rpm"] for s in MO.drive(80, 30)] == [80.0, 2400.0])


def drum():
    p = M.new_part("드럼")
    M.new_feature(p, "pad", profile="circle", d=110.0, depth=120.0)
    M.new_feature(p, "shell", t=3.0, open=">Z")
    M.new_feature(p, "pattern", d=4.0, r=40.0, n=6.0)
    F.set_setup(p, "PP", ["바닥면"], [{"face": "바깥 옆면", "force": 50.0, "dir": [1, 0, 0]}])
    t0 = time.time()
    MO.set_drive(p, 80)  # 감속비는 시험값 30(DEFAULT_RATIO) — 문서 · 부품에 적어 바꾼다
    r = MO.modal_part(p, png=os.path.join(OUT, "modal_drum.png"))
    dt = time.time() - t0
    res = p["fem"]["modal"]
    ok("④ 드럼 D110 t3 PP 바닥 고정 — 고유진동수 6개 · 2분 안", dt < 120 and res["n_modes"] == 6,
       f"{dt:.1f}초(격자 {res['mesh_s']} · 풀이 {res['solve_s']}초) · 요소 {res['n_elem']:,} · 자유도 {res['n_dof']:,} · "
       + " · ".join(f"{f:.1f}" for f in res["freqs_hz"]) + " Hz")
    ok("가진원 = 드럼 80 rpm · 모터 2,400 rpm(감속 전)", [s["rpm"] for s in res["sources"]] == [80.0, 2400.0])
    cw = [w for w in res["warnings"] if "수렴 확인" in w]
    ok("격자가 벽 두께 1.5배 넘음 → 수렴 확인 한 줄(격자 1.5배와 차 · 오차 어림 2% 밑)", res["h"] > 4.5 and len(cw) == 1
       and res["converge"] and res["converge"]["est_err_pct"] < 2, cw)
    doc = {"parts": [p], "drive": {"rpm": 60, "ratio": 50}}
    p["fem"]["setup"].pop("drive")
    ok("감속비는 문서에서 바꿈(doc[drive]) · 부품 값이 있으면 부품 우선", [x["rpm"] for x in MO.drive(60, 50)] == [60.0, 3000.0]
       and MO.set_drive(doc, 60, 50)["ratio"] == 50.0 and MO.set_drive(p, 80)["ratio"] == MO.DEFAULT_RATIO)
    near = [h for h in res["resonance"]]
    ok("공진 결과가 판정과 같음(경고 줄 = 겹침 표)", len([w for w in res["warnings"] if w.startswith("공진")]) == len(near),
       res["warnings"] or "공진 없음")
    # 일부러 겹치게: 1차 진동수 × 60 / 30 rpm 의 드럼 → 모터 1차가 그 진동수와 같다
    f1 = res["freqs_hz"][0]
    w, hits = MO.resonance(res["freqs_hz"], MO.drive(f1 * 60 / 30 * 1.05, 30))
    ok("모터 회전수를 1차 진동수 근처로 두면 공진 경고", any(h["mode"] == 1 for h in hits), w[:1])
    ok("결과 저장(part[fem][modal]) · 구조 해석 조건 그대로", json.dumps(p["fem"], ensure_ascii=False) and "setup" in p["fem"]
       and "result" not in p["fem"])
    F.set_setup(p, "PP", ["바닥면"], [{"face": "바깥 옆면", "force": 50.0, "dir": [1, 0, 0]}], h=round(res["h"] * 0.7, 4))
    r2 = MO.modal_part(p)
    e = np.abs(np.array(r2["freqs_hz"]) - np.array(res["freqs_hz"])) / np.array(r2["freqs_hz"])
    ok("드럼 격자 0.7배로 → 진동수 차 1% 안 · 오차 어림보다 작음(어림이 넉넉함)", e.max() < 0.01 and 100 * e.max() <= res["converge"]["est_err_pct"],
       f"maxh {res['h']} → {r2['h']} · 최대 차 {100 * e.max():.2f}% · {r2['time_s']}초")
    p["fem"]["modal"] = res
    s = MO.mode_surface(r, 0)
    ok("화면용 모드 겉면(점 · 삼각형 · 진폭 0~1)", s["points"].shape[1] == 3 and s["tris"].shape[1] == 3 and 0 <= s["amp"].min() and s["amp"].max() <= 1)


S = {}
for n, f in [("질량", mass), ("외팔보", cantilever), ("수렴", convergence), ("자유 상태", free), ("공진 판정", resonance), ("드럼", drum)]:
    t(n, f)
print("결과 폴더", OUT)
print("모두 통과" if not bad else f"실패 {bad}개")
sys.exit(1 if bad else 0)
