# 피로 해석 자체 시험(김호철 2026-12-11) — 교재 식(Shigley) 손계산과 견주기 + 실제 해석 결과로 한 번
import sys, os, math
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
SRC = os.environ.get("HUTIA_SRC", r"C:\hutia_run\hu-cad\src")
if os.path.isdir(SRC) and SRC not in sys.path:
    sys.path.insert(1, SRC)
import hutia_fatigue as FT

ok = []


def check(n, c, m=""):
    ok.append(bool(c)); print(("통과 " if c else "실패 ") + n, "" if c else m, flush=True)


# ── 강(Su 600, Se' 300) — Shigley: a = (f Su)^2 / Se, b = −1/3 log(f Su / Se), N = (σ/a)^(1/b) ──
steel = {"Su": 600.0, "Sf": 300.0, "Nf": 1e6, "kind": "metal", "knee": True, "note": "시험", "name": "강"}
c = FT.sn_curve(steel, "polished", size=1.0, rel=1.0)
a = (0.9 * 600) ** 2 / 300; b = -math.log10(0.9 * 600 / 300) / 3
N_hand = (400 / a) ** (1 / b)
check("S-N: 400 MPa 견디는 횟수 = 교재 식", abs(FT.cycles_to_failure(c, 400) / N_hand - 1) < 1e-9, (FT.cycles_to_failure(c, 400), N_hand))
check("S-N: 피로 한도 아래는 무한(강)", FT.cycles_to_failure(c, 299) == math.inf)
check("S-N: 1e3 회 강도 = 0.9 Su · 1e6 = Se", abs(FT.strength_at(c, 1e3) - 540) < 1e-9 and abs(FT.strength_at(c, 1e6) - 300) < 1e-9)
check("S-N: 인장 강도 넘으면 0 회", FT.cycles_to_failure(c, 600) == 0.0)
check("S-N: 1e3 아래 구간 이어짐(540 → 1e3 회)", abs(FT.cycles_to_failure(c, 540 * 1.0000001) - 1e3) / 1e3 < 1e-3)
# Goodman: sa 100, sm 200, Su 600 → 150
check("Goodman: 등가 진폭 100/(1−200/600) = 150", abs(FT.equivalent(c, 100, 200) - 150) < 1e-9)
check("Goodman: 압축 평균은 깎지 않음(보수적)", FT.equivalent(c, 100, -200) == 100)
# 표면 계수(기계 가공): 4.51 · 600^-0.265
cm = FT.sn_curve(steel, "machined", size=1.0, rel=1.0)
check("Marin: 기계 가공 표면 계수 4.51·Su^-0.265", abs(cm["k_surface"] - 4.51 * 600 ** -0.265) < 1e-12 and abs(cm["Se"] - 300 * cm["k_surface"]) < 1e-9)
# Miner: 두 블록 — 손상 합
blocks = [{"name": "A", "smax": 400, "smin": -400, "per_year": 1000}, {"name": "B", "smax": 350, "smin": -350, "per_year": 5000}]
r = FT.life(c, blocks, 10)
dy = 1000 / FT.cycles_to_failure(c, 400) + 5000 / FT.cycles_to_failure(c, 350)
check("Miner: 해마다 손상 = Σ n/N · 수명 = 1/손상", abs(r["damage_per_year"] - dy) < 1e-12 and abs(r["life_years"] - 1 / dy) < 1e-9, r["life_years"])
check("판정: 목표 대비 2배 넘으면 통과 · 1~2 주의 · 1 아래 부족",
      r["verdict"] == ("통과" if 1 / dy >= 20 else "주의" if 1 / dy >= 10 else "부족"), (r["verdict"], 1 / dy))
# 플라스틱: 꺾임 없음 — 피로 강도 아래도 유한
cp = FT.sn_curve("POM")
check("플라스틱(POM): 꺾임 없이 1e8 회에서도 계속 낮아짐", FT.strength_at(cp, 1e8) < FT.strength_at(cp, 1e7) and FT.cycles_to_failure(cp, cp["Se"] * 0.9) < math.inf)
check("표에 없는 재질은 추정 표시", FT.sn_curve("PEEK" if "PEEK" in FT.F.MATERIALS else "PP")["est"] == ("PEEK" in FT.F.MATERIALS))
# 사용 조건 → 해마다 횟수
bl = FT.usage_blocks("원액기 스크류", 10.0)
check("사용 조건: 스크류 한 바퀴 블록 = 43rpm × 15분 × 365", abs(bl[2]["per_year"] - 43 * 15 * 365) < 1e-9 and bl[1]["smin"] == -10.0, bl)
try:
    FT.sn_curve("없는재질"); check("모르는 재질 막음", False)
except FT.FatigueError:
    check("모르는 재질 막음", True)

# ── 실제 해석 결과로: PEI 막대 비틀림 대신 끝 굽힘 — 원액기 스크류 조건 ──
import cadquery as cq
import hutia_fem as F
bar = cq.Workplane("XY").box(60, 10, 10)
import hutia_model as M
fx = M.find_face(bar, F.face_by_normal(bar, (-1, 0, 0), "max")); ld = M.find_face(bar, F.face_by_normal(bar, (1, 0, 0)))
res = F.run(bar, "PEI", [fx], [{"face": ld, "force": 30.0, "dir": (0, 0, -1)}], method="voxel")
hand = 30.0 * 60 / (10 * 10 ** 2 / 6)        # σ = M / Z = F L / (b h²/6)
check("해석: PEI 외팔보 뿌리 응력이 손계산 근처(±40%, 복셀)", 0.6 * hand < res["max_vm"] < 1.6 * hand, (res["max_vm"], hand))
rep = FT.from_fem(res, "원액기 스크류")
check("from_fem: 기준 응력 = 해석 최대 응력 · 블록 3개", rep["s_ref"] == res["max_vm"] and len(rep["blocks"]) == 3)
check("from_fem: 판정 · 수명 값 있음", rep["verdict"] in ("통과", "주의", "부족") and rep["life_years"] > 0, rep["verdict"])
rep99 = FT.from_fem(res, "원액기 스크류", stress="vm_p99")
check("99% 응력이면 수명이 같거나 김", rep99["life_years"] >= rep["life_years"])
rows = FT.table(rep)
check("결과 표: 7줄 + 블록 3줄", len(rows) == 10, len(rows))
out = os.path.join(HERE, "out"); os.makedirs(out, exist_ok=True)
p = FT.plot(rep, os.path.join(out, "fatigue_screw.png"))
check("S-N 그림 PNG", os.path.getsize(p) > 10000)
# 칼날: 스테인리스 기계 가공, 기준 응력 120 MPa 가정
rb = FT.life(FT.sn_curve("스테인리스", "machined"), FT.usage_blocks("믹서기 칼날", 120.0), 7)
check("칼날(STS304 · 120 MPa): 날 떨림 진폭 12 MPa 는 한도 아래 → 무한, 시작 · 펄스가 가장 해로움",
      rb["blocks"][1]["N"] == math.inf and rb["worst"].startswith("시작"), [(b["name"], b["N"]) for b in rb["blocks"]])
print(f"\n합계 통과 {sum(ok)} · 실패 {len(ok) - sum(ok)}")
sys.exit(0 if all(ok) else 1)
