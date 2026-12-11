# 휴티아 조립 공차 누적 분석 시험 — engine/venv/Scripts/python.exe -X utf8 src/selftest_tolstack.py
import sys, os, math
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import hutia_tolstack as T
from hutia_tolstack import Link, VecLink

bad = 0
cnt = 0


def ok(n, c, m=""):
    global bad, cnt
    cnt += 1
    if not c: bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


def t(n, f):
    try: f()
    except Exception as e:
        import traceback; traceback.print_exc(); ok(n, False, repr(e))


def rel(a, b):
    return abs(a - b) / abs(b) if b else abs(a)


# 손계산 고리: 하우징 50±0.1(+), 부품 20±0.05(-), 부품 29.8 +0.1/0(-) → 틈
HAND = [Link.sym("하우징", 50, 0.1, +1), Link.sym("부품A", 20, 0.05, -1), Link("부품B", 29.8, 0.1, 0.0, -1)]


def wc_hand():
    wc = T.worst_case(HAND)
    # 공칭 50-20-29.8 = 0.2, 중앙 50-20-29.85 = 0.15, 반폭 0.1+0.05+0.05 = 0.2
    ok("WC 공칭 = 0.2 (손계산)", abs(wc["nominal"] - 0.2) < 1e-12, wc["nominal"])
    ok("WC 중앙 = 0.15 (비대칭 공차 중앙 이동)", abs(wc["mid"] - 0.15) < 1e-12, wc["mid"])
    ok("WC 최소/최대 = -0.05 / 0.35", abs(wc["min"] + 0.05) < 1e-12 and abs(wc["max"] - 0.35) < 1e-12, (wc["min"], wc["max"]))
    # 극한값 직접: 최대 = 50.1 - 19.95 - 29.8 = 0.35, 최소 = 49.9 - 20.05 - 29.9 = -0.05
    ok("WC = 극한 치수 직접 대입", abs(wc["max"] - (50.1 - 19.95 - 29.8)) < 1e-12 and abs(wc["min"] - (49.9 - 20.05 - 29.9)) < 1e-12)


def rss_hand():
    r = T.rss(HAND)
    h = math.sqrt(0.1 ** 2 + 0.05 ** 2 + 0.05 ** 2)
    ok("RSS 반폭 = √(0.1²+0.05²+0.05²) = 0.12247", abs(r["half"] - h) < 1e-12, r["half"])
    ok("RSS 통계 σ = 반폭/3 (전부 정규)", abs(r["sigma"] - h / 3) < 1e-12, r["sigma"])
    ok("RSS ≤ WC", r["half"] <= T.worst_case(HAND)["half"])


def sigma_rules():
    ok("균일 분포 σ = a/√3", abs(Link.sym("u", 0, 0.3, dist="uniform").sigma - 0.3 / math.sqrt(3)) < 1e-15)
    ok("삼각 분포 σ = a/√6", abs(Link.sym("t", 0, 0.3, dist="triangular").sigma - 0.3 / math.sqrt(6)) < 1e-15)
    ok("정규 k=4 → σ = a/4", abs(Link.sym("n", 0, 0.2, k=4).sigma - 0.05) < 1e-15)
    rng = np.random.default_rng(5)
    s = Link.sym("u", 10, 0.3, dist="uniform").sample(rng, 200000)
    ok("균일 표본 σ ≈ a/√3 (1% 안) · 범위 안", rel(s.std(), 0.3 / math.sqrt(3)) < 0.01 and s.min() >= 9.7 and s.max() <= 10.3, s.std())


def asym():
    l = Link("비대칭", 10, 0.2, 0.0)
    ok("비대칭 +0.2/0 → 중앙 10.1 · 반폭 0.1", abs(l.mid - 10.1) < 1e-12 and abs(l.half - 0.1) < 1e-12)
    r = T.analyze([l], n=100000, seed=3)
    ok("비대칭 MC 평균 ≈ 10.1 (공칭 아님)", rel(r["mc"]["mean"], 10.1) < 1e-3, r["mc"]["mean"])
    try:
        Link("거꾸로", 1, -0.1, 0.1); ok("위 < 아래 → 오류", False)
    except ValueError:
        ok("위 < 아래 → 오류", True)
    try:
        Link("방향", 1, 0.1, -0.1, direction=2); ok("방향 ±1 이외 → 오류", False)
    except ValueError:
        ok("방향 ±1 이외 → 오류", True)


def mc_vs_theory():
    links = [Link.sym("정규", 20, 0.06, +1), Link("균일", 15, 0.05, -0.03, -1, "uniform"), Link.sym("삼각", 4.5, 0.04, -1, "triangular")]
    r = T.analyze(links, lsl=0.3, usl=0.7)
    th = T.rss(links)
    ok("MC N=1e5 평균 이론 1% 안", rel(r["mc"]["mean"], th["mid"]) < 0.01, (r["mc"]["mean"], th["mid"]))
    ok("MC 표준편차 이론 1% 안 (정규+균일+삼각 섞임)", rel(r["mc"]["std"], th["sigma"]) < 0.01, (r["mc"]["std"], th["sigma"]))
    r2 = T.analyze(links, lsl=0.3, usl=0.7)
    ok("seed 고정 → 같은 결과", r2["mc"]["mean"] == r["mc"]["mean"] and np.array_equal(r2["samples"], r["samples"]))
    ok("MC 값은 WC 범위 안", r["mc"]["min"] >= r["wc"]["min"] - 1e-12 and r["mc"]["max"] <= r["wc"]["max"] + 1e-12)
    for key in ("pct_wc", "pct_rss", "pct_mc"):
        s = sum(x[key] for x in r["links"])
        ok(f"기여도 합 100% ({key})", abs(s - 100) < 1e-9, s)
    ok("MC 기여도 ≈ RSS 기여도 (각 1%p 안)", all(abs(x["pct_mc"] - x["pct_rss"]) < 1 for x in r["links"]))


def cpk_ppm():
    # 정규 한 고리 μ=0, σ=0.1, 규격 ±0.3 → Cp=Cpk=1, 불량 2700 ppm
    r = T.analyze([Link.sym("x", 0, 0.3)], lsl=-0.3, usl=0.3)
    ok("Cp ≈ 1 (±3σ = 규격)", abs(r["mc"]["cp"] - 1) < 0.01, r["mc"]["cp"])
    ok("Cpk ≈ 1", abs(r["mc"]["cpk"] - 1) < 0.015, r["mc"]["cpk"])
    ok("이론 ppm = 2699.8", abs(r["mc"]["ppm_theory"] - 2699.8) < 1, r["mc"]["ppm_theory"])
    ok("MC ppm ≈ 2700 (±15%)", abs(r["mc"]["ppm"] - 2700) < 400, r["mc"]["ppm"])
    # 한쪽으로 치우침 μ=0.1 → Cpk = (0.3-0.1)/0.3 = 0.667
    r = T.analyze([Link("y", 0, 0.4, -0.2)], lsl=-0.3, usl=0.3)
    ok("치우친 평균 Cpk ≈ 0.667 < Cp", abs(r["mc"]["cpk"] - 2 / 3) < 0.01 and r["mc"]["cpk"] < r["mc"]["cp"], r["mc"]["cpk"])
    r = T.analyze([Link.sym("z", 0, 0.3)], usl=0.3)
    ok("한쪽 규격만 → Cp 없음 · Cpk 있음 · ppm ≈ 1350", r["mc"]["cp"] is None and r["mc"]["cpk"] is not None and abs(r["mc"]["ppm"] - 1350) < 300, r["mc"]["ppm"])


def juicer():
    r = T.juicer_example()
    wc = r["wc"]
    # 중앙 = (36.5+0.025) - (36-0.02) - 0.0125 - 0.01 - 0 = 0.5225, WC 반폭 = 0.025+0.02+0.0125+0.01+0.03 = 0.0975
    ok("원액기 예: 중앙 0.5225 · WC ±0.0975 (손계산)", abs(wc["mid"] - 0.5225) < 1e-12 and abs(wc["half"] - 0.0975) < 1e-12, (wc["mid"], wc["half"]))
    ok("원액기 예: MC 평균 · σ 이론 1% 안", rel(r["mc"]["mean"], r["rss"]["mid"]) < 0.01 and rel(r["mc"]["std"], r["rss"]["sigma"]) < 0.01)
    big = max(r["links"], key=lambda x: x["pct_mc"])
    ok("원액기 예: 가장 큰 기여 = 조립 동축", "동축" in big["name"], big["name"])
    os.makedirs(T.OUT_DIR, exist_ok=True)
    p = T.plot_histogram(r, os.path.join(T.OUT_DIR, "juicer_screw_drum_hist.png"))
    ok("히스토그램 PNG", os.path.exists(p) and os.path.getsize(p) > 20000, p)
    print("\n".join(T.report_lines(r)))


def vec():
    # 2D: 구멍 위치 = 기준 + (40,0)±(0.05,0.05) + (0,30)±(0.05,0.05) - (0,0)±(0.02,0.02)
    vl = [VecLink("판 구멍 x", (40, 0), (0.05, 0.05)), VecLink("판 구멍 y", (0, 30), (0.05, (0.05, -0.05))),
          VecLink("지그 오차", (0, 0), (0.02, 0.02), -1, "uniform")]
    r = T.analyze_vec(vl, target=(40, 30), radius=0.05)
    ok("2D 성분별 중앙 = (40, 30)", np.allclose(r["mid"], [40, 30]))
    sx = math.sqrt(2 * (0.05 / 3) ** 2 + (0.02 / math.sqrt(3)) ** 2)
    ok("2D 성분 σ 이론 · MC 1% 안", all(abs(s - sx) < 1e-12 for s in r["sigma"]) and all(rel(a["mc"]["std"], sx) < 0.01 for a in r["axes"]), r["sigma"])
    # |Δ| 는 레일리 분포 근사 → 평균 ≈ σ√(π/2)
    ok("2D |Δ| 평균 ≈ σ√(π/2) (3% 안)", rel(r["dev_mean"], sx * math.sqrt(math.pi / 2)) < 0.03, r["dev_mean"])
    ok("2D 허용 반경 밖 ppm 계산", 0 < r["ppm"] < 1e6, r["ppm"])
    r3 = T.analyze_vec([VecLink("a", (1, 2, 3), (0.1, 0.1, 0.1)), VecLink("b", (1, 1, 1), (0.1,), -1)])
    ok("3D 벡터 · 빠진 성분 공차 0 · 방향 -1", np.allclose(r3["mid"], [0, 1, 2]) and r3["axes"][2]["wc"]["half"] == 0.1)
    p = T.plot_vec(r, os.path.join(T.OUT_DIR, "position_2d.png"))
    ok("2D 위치 PNG", os.path.getsize(p) > 10000, p)


def fta_input():
    # hutia_fta.stackup() 결과 모양(rows: mean, half) 그대로
    st = {"rows": [{"name": "드럼 안지름", "mean": 18.3, "half": 0.05, "fta": "FTA.3"},
                   {"name": "스트레이너 바깥 지름", "mean": -11.9875, "half": 0.0125, "fta": "FTA.2"},
                   {"name": "흔들림", "mean": 0.0, "half": 0.025, "fta": "FTA.9"},
                   {"name": "조립", "mean": 0.0, "half": 0.05, "fta": ""}]}
    mean = sum(r["mean"] for r in st["rows"]); w = sum(r["half"] for r in st["rows"])
    links = T.from_fta_stack(st)
    wc, rs = T.worst_case(links), T.rss(links)
    ok("FTA stackup 입력 → WC = hutia_fta 식(평균 ∓ Σ반쪽)", abs(wc["min"] - (mean - w)) < 1e-12 and abs(wc["max"] - (mean + w)) < 1e-12)
    ok("FTA stackup 입력 → RSS = √Σ반쪽² · 주석 id 유지", abs(rs["half"] - math.sqrt(sum(r["half"] ** 2 for r in st["rows"]))) < 1e-12 and links[0].source == "FTA.3")
    a = {"id": "FTA.3", "key": "bore_d", "value": 73.0, "tol": [0.2, 0.0], "text": "안지름 Ø73 +0.2/0"}
    l = T.from_fta_dim(a, +1, radius=True)
    ok("FTA 치수 주석(비대칭 [위, 아래]) → 반경 고리 36.5 +0.1/0", l.nominal == 36.5 and l.upper == 0.1 and l.lower == 0.0 and l.name == a["text"])
    # 실제 hutia_fta 와 맞물림(다른 모듈이 깨져 있으면 건너뜀 표시)
    try:
        import hutia_library as L, hutia_fta as F
        d = L.make("착즙기 4종 세트")
        st2 = F.stackup(d, "드럼", "스트레이너")
    except Exception as e:
        print("SKIP 실제 hutia_fta.stackup —", repr(e)); return
    w2 = T.worst_case(T.from_fta_stack(st2))
    ok("실제 hutia_fta.stackup → 같은 최악값", abs(w2["min"] - st2["worst_min"]) < 1e-5 and abs(w2["max"] - st2["worst_max"]) < 1e-5,
       (w2["min"], st2["worst_min"]))


for n, f in [("wc", wc_hand), ("rss", rss_hand), ("sigma", sigma_rules), ("asym", asym), ("mc", mc_vs_theory),
             ("cpk", cpk_ppm), ("juicer", juicer), ("vec", vec), ("fta", fta_input)]:
    t(n, f)
print(f"\n결과: {cnt - bad}/{cnt} 통과")
sys.exit(1 if bad else 0)
