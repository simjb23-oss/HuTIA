# AI 다시 만들기 루프 시험 — 가짜 AI(정해진 답)로: 빈 문서 → 몸통 → 보스 · 리브 더하기 → 점수가 오르고 합격하는지
import sys, json; sys.path.insert(0, "src")
import cadquery as cq, hutia_model as M, hutia_reverse as R
ok = bad = 0
def chk(n, c, i=""):
    global ok, bad
    print(("OK  " if c else "FAIL"), n, i); ok += bool(c); bad += (not c)
ref = (cq.Workplane().box(60, 40, 10, centered=(True, True, False))
       .union(cq.Workplane().center(15, 0).circle(4).extrude(25))
       .union(cq.Workplane().box(30, 1.5, 6, centered=(True, True, False)).translate((-10, 0, 10)))).val()
txt = R.probe(ref)
chk("원본 특징 글", "r4.0" in txt and "z10.00" in txt, txt.splitlines()[0])
answers = [
    {"params": [{"name": "W", "expr": "60"}], "add": [{"type": "pad", "name": "판", "params": {"profile": "rect", "w": "=W", "h": 40, "depth": 10}}], "why": "몸통"},
    {"add": [{"type": "pad", "name": "엉뚱", "params": {"profile": "circle", "d": 30, "z": 10, "depth": 20}}], "why": "일부러 틀림"},
    {"add": [{"type": "mboss", "params": {"x": 15, "y": 0, "od": 8, "hole": 0, "h": 15, "z0": 10, "draft": 0, "root_r": 0}},
             {"type": "mrib", "params": {"x0": -25, "y0": 0, "x1": 5, "y1": 0, "t": 1.5, "h": 6, "z0": 10, "draft": 0, "root_r": 0}}], "why": "보스 · 리브"},
]
prompts = []
def fake(p):
    prompts.append(p); return json.dumps(answers[len(prompts) - 1], ensure_ascii=False)
doc = M.new_doc()
best, c, hist = R.fit_loop(doc, ref, "원본처럼 만들어", rounds=3, ask=fake, n=8000, log=lambda s: None)
for h in hist: print("   ", h)
chk("1회 몸통 남김", "남김" in hist[0])
chk("2회 틀린 것 되돌림", "되돌림" in hist[1])
chk("2회 프롬프트에 점수 · 어긋난 곳", "원본 대비 점수" in prompts[1] and "원본에만 있음" in prompts[1])
chk("3회 합격", hist[-1] == "합격", str(R.summary(c)))
chk("피처 트리 남음(치수 고치면 다시 만들어짐)", len(best["parts"][0]["features"]) == 3)
best["params"][0]["expr"] = "70"; s2, e2 = R.build(best)
chk("파라미터 W 70 → 다시 만들어짐", abs(s2.val().BoundingBox().xlen - 70) < 0.01, str(e2))

# 되풀이 배치 찾기 · 높이별 단면(곽두팔 msg_3887dd52): 슬롯 16개(중심 0,-13) · 세움 리브 13칸 중 12개(원호) · 기둥 6개
pb = cq.Workplane().circle(60).extrude(5)
for k in range(16):
    pb = pb.cut(cq.Workplane().center(30, 0).rect(16, 3).extrude(10).rotate((0, 0, 0), (0, 0, 1), 13 + 22.5 * k).translate((0, -13, 0)))
for k in range(13):
    if k != 11:
        pb = pb.union(cq.Workplane().center(55, 0).rect(6, 1.4).extrude(15).rotate((0, 0, 0), (0, 0, 1), -150 + 25 * k))
pref = pb.val()
pats = R.find_patterns(pref); ptxt = R.patterns_text(pats)
chk("슬롯 16개 원형 배치 · 중심(0,-13)", any(g["n"] == 16 and abs(g["cy"] + 13) < 0.1 and abs(g["step"] - 22.5) < 0.05 for g in pats), ptxt.splitlines()[1] if len(ptxt.splitlines()) > 1 else ptxt)
chk("세움 리브 13칸 중 12개 · 빈 자리 125° · 원호 300°", any(g["n"] == 12 and g["total"] == 13 and abs(g["missing"][0] - 125) < 0.5 and abs(g["arc"] - 300) < 0.5 for g in pats))
zt = R.zsections_text(pref, [2.5, 10.0])
chk("단면 z2.5: 바깥 원 r60 + 구멍 16개를 한 줄로", "살 원 중심(-0.00,0.00) r60.00" in zt and "16개 원형 배치" in zt, zt.splitlines()[3][:90])
chk("단면 z10: 리브 12개 원호 한 줄", "12개 원형 배치" in zt and "원호 angle=" in zt)
chk("높이 자동 고르기 5곳 이상", len(R.auto_heights(pref, 6)) >= 5, str(R.auto_heights(pref, 6)))
chk("프롬프트에 되풀이 · 단면 · 예제", "되풀이 배치" in prompts[0] and "높이별 수평 단면" in prompts[0] and "직접 짠 H410 Base" in prompts[0])
chk("채점은 hutia_compare(1mm 안 열쇠)", "within_1mm_pct" in c)
print(f"{ok} 통과 / {bad} 실패")
