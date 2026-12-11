# 원액기 특화 기능 시험(hutia_juicer) — 압축비 · 망 구멍 · 틈 · 세척성 · 재질 · 보고
# 실행: set PYTHONIOENCODING=utf-8 & engine/venv/Scripts/python.exe -I src/selftest_juicer.py
import sys, os, math, time
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
import hutia_juicer as J

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out", "juicer")
os.makedirs(OUT, exist_ok=True)
bad = n_ok = 0
T0 = time.time()


def ok(n, c, m=""):
    global bad, n_ok
    if c:
        n_ok += 1
    else:
        bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


def near(a, b, rel):
    return abs(a - b) <= rel * abs(b)


# ── 1. 압축비 ──
const = dict(z=0, height=42, core_r0=9, core_r1=9, outer_r0=20, outer_r1=20, pitch0=14, pitch1=14, t_root=5.2, t_tip=2.4, starts=1, overlap=0.5)
taper = dict(const, core_r0=13, core_r1=9, pitch0=10, pitch1=18, starts=2, t_root=4, t_tip=2)   # 아래로 갈수록 심 굵고 피치 좁음
DR = 21.5
for nm, p in (("곧은 1줄", const), ("원뿔 2줄", taper)):
    a, b = J.free_volume(p, DR), J.cad_free_volume(p, DR)
    ok(f"홈 부피 식 vs cadquery({nm}) 5% 안", near(a, b, 0.05), f"식 {a:.0f} · CAD {b:.0f} mm³ ({(a / b - 1) * 100:+.2f}%)")
A, _ = J.groove_area(dict(z=0, height=10, core_r0=10, core_r1=10, outer_r0=20, outer_r1=20, pitch0=10, pitch1=10,
                          t_root=2, t_tip=2, starts=1, overlap=0), 20, 5)
ok("홈 단면 손계산(240π)", near(A, 240 * math.pi, 1e-9), f"{A:.3f}")
cc = J.compression(const, DR)
ok("곧은 스크류 압축비 = 1", abs(cc["ratio"] - 1) < 1e-9, cc["ratio"])
ct = J.compression(taper, DR)
v = [r["v_turn"] for r in ct["curve"]]
ok("원뿔 스크류 압축비 > 2", ct["ratio"] > 2, f"{ct['ratio']:.3f}")
ok("홈 부피 곡선 위→아래 줄어듦(단조)", all(x < y for x, y in zip(v, v[1:])))
ok("처리량 = 입구 피치 부피 × 43 rpm", ct["rpm"] == 43 and near(ct["flow_in_ml_min"], v[-1] * 43, 1e-12), f"{ct['flow_in_ml_min']:.1f} mL/min")
ok("rpm 2배 → 처리량 2배", near(J.compression(taper, DR, rpm=86)["flow_in_ml_min"], 2 * ct["flow_in_ml_min"], 1e-12))
ok("입구 아래로 바꾸면 압축비 역수", near(J.compression(taper, DR, inlet="bottom")["ratio"], 1 / ct["ratio"], 1e-12))
png = J.plot_curve(ct, os.path.join(OUT, "compression_curve.png"), "원뿔 2줄 예제 스크류")
ok("압축비 곡선 PNG", os.path.getsize(png) > 5000, png)

# ── 휴롬 문서(juicer_doc) 값 ──
D = J.from_juicer_doc()
ok("juicer_doc 드럼 안 반지름 21.5", near(D["drum_r"], 21.5, 1e-9), D["drum_r"])
ok("juicer_doc 망 개구율 3.57%", near(D["screen"]["open_ratio"], 120 * math.pi / (2 * math.pi * 24 * 70), 1e-9), f"{D['screen']['open_ratio'] * 100:.2f}%")

# ── 2. 망 구멍 ──
big = J.screen_layout(60, 200, 1.0, target_oa=0.2)
ok("큰 망: 띠 개구율 ≈ 목표 20%(±5%)", near(big["open_ratio_band"], 0.2, 0.05), f"{big['open_ratio_band'] * 100:.2f}% · {big['n']}개")
lay = J.screen_layout(10, 8, 0.6, target_oa=0.15, t=0.8)
ok("작은 망: 사출 가능(살 ≥0.3)", lay["moldable"] and lay["web_min"] >= J.MIN_WEB, f"{lay['n']}개 · 개구율 {lay['open_ratio'] * 100:.1f}% · 살 {lay['web_min']:.2f}")
ok("구멍 0.2mm → 사출 불가", not J.screen_layout(10, 8, 0.2, target_oa=0.1)["moldable"])
ok("살 너무 얇음(개구율 80%) → 사출 불가", not J.screen_layout(10, 8, 0.6, target_oa=0.8)["moldable"])
s = J.screen_solid(lay)
v0 = cq.Workplane().circle(10).circle(9.2).extrude(8).val().Volume()
rem = v0 - s.val().Volume()
ok("뚫은 입체: 빠진 부피 ≈ N·πd²/4·t (5%)", near(rem, lay["n"] * math.pi * 0.09 * 0.8, 0.05), f"{rem:.2f} mm³")
nh = sum(1 for f in s.val().Faces() if f.geomType() == "CYLINDER" and abs(J._cyl(f)[0] - 0.3) < 1e-6)
ok("뚫은 입체: 구멍 면 수 = 배치 개수", nh == lay["n"], f"{nh} vs {lay['n']}")
ok("뚫은 입체 유효", s.val().isValid())

# ── 3. 틈 ──
g = J.clearance(D["screw"], D["drum_r"])
ok("juicer_doc 틈 1.5 · 통과", near(g["min_gap"], 1.5, 1e-9) and g["ok"], g["min_gap"])
sc = dict(z=0, height=60, outer_r0=20, outer_r1=20)
g = J.clearance(sc, [(0, 20.1), (30, 21.0), (60, 23.0)])
ok("틈 최소 0.1 @ z=0", near(g["min_gap"], 0.1, 1e-6) and g["z_at_min"] == 0, g["min_gap"])
ok("좁음 구간 0~6.6", g["bad"][0][2] == "좁음" and abs(g["bad"][0][1] - 6.6) < 0.31, g["bad"])
ok("넓음 구간 52.5~60", g["bad"][-1][2] == "넓음" and abs(g["bad"][-1][0] - 52.5) < 0.31 and g["bad"][-1][1] == 60, g["bad"])
ok("날이 드럼보다 크면 간섭", J.clearance(dict(sc, outer_r1=21.5), 21.0)["bad"][-1][2] == "간섭")

# ── 4. 세척성 ──
box = cq.Workplane().box(30, 20, 15).translate((0, 0, 7.5))
badp = box.cut(cq.Workplane().box(40, 1, 8).translate((0, 0, 11))).cut(cq.Workplane().box(40, 6, 3).translate((0, -7, 13.5)))
r = J.cleanability(badp)
ok("나쁜 예: 날카로운 구석 3곳", len(r["concave_bad"]) == 3 and r["min_r"] == 0, len(r["concave_bad"]))
ok("나쁜 예: 좁고 깊은 홈 깊이/폭 8", len(r["grooves"]) == 1 and near(r["grooves"][0]["ratio"], 8, 1e-6), r["grooves"])
sel = cq.selectors.BoxSelector((-5, -2.5, 10.5), (5, 2.5, 11.5))
goodp = box.cut(cq.Workplane().box(40, 4, 4).translate((0, 0, 13))).edges(sel).fillet(1.0)
r = J.cleanability(goodp)
ok("좋은 예(R1 · 폭4 깊이4): 통과", r["ok"], r)
r = J.cleanability(box.cut(cq.Workplane().box(40, 4, 4).translate((0, 0, 13))).edges(sel).fillet(0.3))
ok("필렛 R0.3 → 걸림(최소 R 0.3)", not r["ok"] and near(r["min_r"], 0.3, 1e-6) and len(r["concave_bad"]) == 2)
r = J.cleanability(box.faces(">Z").workplane().hole(1.0, 5.0))
ok("막힌 구멍 Ø1×5 → 깊은 구멍 5", any(x["kind"] == "깊은 구멍" and near(x["ratio"], 5, 0.01) for x in r["grooves"]), r["grooves"])

# ── 5. 재질 ──
ok("재질표 8종", all(J._mat_key(k) for k in ("Tritan", "PP", "ABS", "PC", "PEI", "POM", "SUS304", "실리콘")))
ok("Tritan 80℃ 적합", J.check_material("트라이탄", 80)["ok"])
ok("PC → BPA 주의", not J.check_material("PC")["ok"] and "BPA" in J.check_material("PC")["reasons"][0])
ok("ABS 식품 접촉 → 주의", not J.check_material("abs")["ok"])
ok("PP 130℃ → 온도 초과", not J.check_material("PP", 130)["ok"])
ok("스테인리스 → SUS304", J.check_material("스테인리스", 90)["material"] == "SUS304")
ok("모르는 재질 → 불합격", not J.check_material("나무")["ok"])

# ── 6. 보고 ──
S, txt = J.report(taper, DR, screen=lay, materials={"드럼": ("Tritan", 60), "스크류": ("PC", 60)}, solids={"좋은 예": goodp})
ok("보고 요약 값", near(S["compression_ratio"], ct["ratio"], 1e-3) and S["screen"]["n"] == lay["n"] and S["materials"]["스크류"] is False and S["clean"]["좋은 예"])
ok("보고 글(한국어) · 전체 불합격(PC)", "압축비" in txt and "BPA" in txt and S["ok"] is False, "\n" + txt)

print(f"시간 {time.time() - T0:.1f}s · 통과 {n_ok}/{n_ok + bad}")
print("모두 통과" if not bad else f"실패 {bad}개")
sys.exit(1 if bad else 0)
