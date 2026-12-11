# 좌굴 해석 자체 시험(김호철 2026-12-11 · 오일러 0.1% 줄 김일) — 오일러 · 존슨 · NASA 원통 손계산과 견주기 + 실제 사면체 고유값
import sys, os, math, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
SRC = os.environ.get("HUTIA_SRC", r"C:\hutia_run\hu-cad\src")
if os.path.isdir(SRC) and SRC not in sys.path:
    sys.path.insert(1, SRC)
import cadquery as cq
import hutia_model as M
import hutia_fem as F
import hutia_buckling as B

ok = []


def check(n, c, m=""):
    ok.append(bool(c)); print(("통과 " if c else "실패 ") + n, "" if c else m, flush=True)


E, Sy = 193000.0, 215.0
# ── 손계산 ──
I = 10 ** 4 / 12
check("오일러: 고정-자유 = π²EI/(2L)²", abs(B.euler(E, I, 200, "고정-자유") - math.pi ** 2 * E * I / 400 ** 2) < 1e-6)
check("오일러: 끝 조건 배수 1 : 4 : 2.04 : 16(고정-자유 기준)",
      all(abs(B.euler(E, I, 200, e) / B.euler(E, I, 200, "고정-자유") - (2.0 / k) ** 2) < 1e-9 for e, k in B.END_K.items()))
try:
    B.euler(E, I, 200, "아무거나"); check("오일러: 모르는 끝 조건은 오류", False)
except B.BucklingError:
    check("오일러: 모르는 끝 조건은 오류", True)
A = 100.0; r = math.sqrt(I / A); Cc = math.sqrt(2 * math.pi ** 2 * E / Sy)
Lc = Cc * r   # 핀-핀 경계 길이
p_long, how_long = B.johnson(E, Sy, A, I, 3 * Lc); p_short, how_short = B.johnson(E, Sy, A, I, 0.3 * Lc)
check("존슨: 긴 기둥 = 오일러 · 짧은 기둥 = 존슨", how_long == "오일러" and how_short == "존슨" and abs(p_long - B.euler(E, I, 3 * Lc)) < 1e-6)
pj = B.johnson(E, Sy, A, I, Lc * 0.999999)[0]; pe = B.euler(E, I, Lc)
check("존슨: 경계 Cc 에서 오일러와 이어짐(σ = Sy/2)", abs(pj / pe - 1) < 1e-4 and abs(pe / A - Sy / 2) < 1e-6, (pj, pe))
check("존슨: 아주 짧으면 항복 하중에 가까움", abs(B.johnson(E, Sy, A, I, 1e-3)[0] - Sy * A) < 1e-3)
s0 = B.cylinder_axial(2800, 0.35, 50, 1.5, knockdown=False)
check("원통 축 압축: E t / (R √(3(1−ν²)))", abs(s0 - 2800 * 1.5 / (50 * math.sqrt(3 * (1 - 0.35 ** 2)))) < 1e-9)
g = 1 - 0.901 * (1 - math.exp(-math.sqrt(50 / 1.5) / 16))
check("원통 축 압축: NASA SP-8007 낮춤 계수 곱함(1 보다 작음)", abs(B.cylinder_axial(2800, 0.35, 50, 1.5) / s0 - g) < 1e-12 and g < 1)
check("판정: 3 · 1.5 경계", (B.verdict(3.0), B.verdict(2.99), B.verdict(1.5), B.verdict(1.49), B.verdict(None)) == ("통과", "주의", "주의", "부족", "좌굴 없음"))

# ── 사면체 고유값: 외팔 기둥 10×10×200(스테인리스) ──
bar = cq.Workplane("XY").box(10, 10, 200).translate((0, 0, 100))
bot = M.find_face(bar, F.face_by_normal(bar, (0, 0, -1))); top = M.find_face(bar, F.face_by_normal(bar, (0, 0, 1)))
res = B.buckle(bar, "스테인리스", [bot], [{"face": top, "force": 1.0, "dir": (0, 0, -1)}], n=3, h=5.0)
Pe = B.euler(E, I, 200, "고정-자유")
f = res["factors"]
check("외팔 기둥: 1차 배수 = 오일러 2% 안", len(f) >= 1 and abs(f[0] / Pe - 1) < 0.02, (f, Pe))
# 0.1% 안(김일 2026-12-11): 격자를 h 3 으로 — h 5 0.13% · h 4 0.094% · h 3 0.061% 로 오일러에 다가감
_rf = B.buckle(bar, "스테인리스", [bot], [{"face": top, "force": 1.0, "dir": (0, 0, -1)}], n=1, h=3.0)
check("외팔 기둥: 격자 h 3 이면 오일러 0.1% 안", abs(_rf["factors"][0] / Pe - 1) < 0.001, (_rf["factors"][0], Pe, f"{(_rf['factors'][0] / Pe - 1) * 100:.3f}%"))
check("외팔 기둥: 정사각이라 1 · 2차가 같음(0.5% 안)", len(f) >= 2 and abs(f[1] / f[0] - 1) < 0.005, f)
check("외팔 기둥: 3차 ≈ 9 × 1차(오일러 2차 모드, 3% 안)", len(f) >= 3 and abs(f[2] / f[0] / 9 - 1) < 0.03, f)
check("외팔 기둥: 판정 통과 · 좌굴이 먼저", res["verdict"] == "통과" and res["governs"].startswith("좌굴이 먼저"), res["governs"])
res2 = B.buckle(bar, "스테인리스", [bot], [{"face": top, "force": 2.0, "dir": (0, 0, -1)}], n=1, h=5.0, static=None)
check("하중 2배 → 배수 1/2(선형)", abs(res2["factors"][0] * 2 / f[0] - 1) < 1e-6, (res2["factors"], f))
_t3 = time.time()
res3 = B.buckle(bar, "스테인리스", [bot], [{"face": top, "force": 1.0, "dir": (0, 0, 1)}], n=2, h=5.0)
_t3 = time.time() - _t3
check("당기기만 하면 좌굴 없음", res3["factor"] is None and res3["verdict"] == "좌굴 없음", res3["factors"])
check("당기기만: 고유값을 안 풀고 바로 끝남(정적 포함 20 초 안 · 고유값 1 초 안)", _t3 < 20 and res3["eig_s"] < 1.0, (_t3, res3["eig_s"]))
# 당기기 + 옆으로 아주 조금(누르는 곳이 생김) — 끝나기는 해야 함(김일)
_t4 = time.time()
res4 = B.buckle(bar, "스테인리스", [bot], [{"face": top, "force": 1.0, "dir": (0.001, 0, 1)}], n=1, h=5.0)
_t4 = time.time() - _t4
check("당기기 + 옆 0.1%: 60 초 안에 끝남", _t4 < 60, (_t4, res4["factors"], res4["verdict"]))
# 납작한 단면 10×5 — 약한 축 I = 10·5³/12
flat = cq.Workplane("XY").box(10, 5, 200).translate((0, 0, 100))
fb = M.find_face(flat, F.face_by_normal(flat, (0, 0, -1))); ft = M.find_face(flat, F.face_by_normal(flat, (0, 0, 1)))
rf = B.buckle(flat, "스테인리스", [fb], [{"face": ft, "force": 1.0, "dir": (0, 0, -1)}], n=2, h=2.5)
Pw = B.euler(E, 10 * 5 ** 3 / 12, 200, "고정-자유"); Ps = B.euler(E, 5 * 10 ** 3 / 12, 200, "고정-자유")
check("납작 단면: 1차 = 약한 축 오일러 3% 안", abs(rf["factors"][0] / Pw - 1) < 0.03, (rf["factors"], Pw))
check("납작 단면: 2차 = 센 축(4배) 3% 안", len(rf["factors"]) > 1 and abs(rf["factors"][1] / Ps - 1) < 0.03, (rf["factors"], Ps))
# 뭉툭한 토막 → 항복이 먼저
blk = cq.Workplane("XY").box(20, 20, 20).translate((0, 0, 10))
bb = M.find_face(blk, F.face_by_normal(blk, (0, 0, -1))); bt = M.find_face(blk, F.face_by_normal(blk, (0, 0, 1)))
rb = B.buckle(blk, "PP", [bb], [{"face": bt, "force": 100.0, "dir": (0, 0, -1)}], n=1, h=5.0)
check("뭉툭한 토막: 항복이 먼저", rb["factor"] is None or rb["governs"].startswith("항복이 먼저"), rb["governs"])
check("플라스틱이면 3배 권함 경고", any("플라스틱" in w for w in rb["warnings"]) or rb["factor"] is None)
check("모드 모양 색: 요소마다 0~1 · 끝이 가장 큼", abs(B.mode_elem(res, 0).max() - 1) < 0.2 and
      B.mode_elem(res, 0)[res["_mesh"].ecen[:, 2].argmax()] > 0.8)
try:
    B.buckle(bar, "스테인리스", [], [{"face": top, "force": 1.0, "dir": (0, 0, -1)}]); check("고정 없으면 오류", False)
except B.BucklingError:
    check("고정 없으면 오류", True)

# ── 부품 기록(.hutia) ──
doc = M.new_doc(); part = doc["parts"][0]; part["name"] = "기둥"
M.new_feature(part, "pad", profile="rect", w=10.0, h=10.0, depth=200.0)
solid, errs, _ = M.rebuild(part)
F.set_setup(part, "스테인리스", [F.face_by_normal(solid, (0, 0, -1))],
            [{"face": F.face_by_normal(solid, (0, 0, 1)), "force": 1.0, "dir": [0, 0, -1]}], h=5.0)
rp = B.buckle_part(part, solid=solid, n=2)
bk = part["fem"].get("buckling") or {}
check("부품: fem.buckling 에 적힘(밑줄 키 없음)", bk.get("factors") == rp["factors"] and not any(k.startswith("_") for k in bk))
check("부품: 정적 결과를 받아 다시 안 풂", B.buckle_part(part, solid=solid, n=1, static=rp["_static"])["factors"][0] == rp["factors"][0])
try:
    B.buckle_part({"name": "빈"}, solid=solid); check("조건 없으면 오류", False)
except B.BucklingError as e:
    check("조건 없으면 오류", "고정" in str(e))
check("표: 재질 · 판정 · 배수 줄", [a for a, _ in B.table(rp)][:2] == ["재질", "판정"] and any("1차 좌굴 배수" == a for a, _ in B.table(rp)))
print(f"\n합계 통과 {sum(ok)} · 실패 {len(ok) - sum(ok)}")
sys.exit(0 if all(ok) else 1)
