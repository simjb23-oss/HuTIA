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
print(f"{ok} 통과 / {bad} 실패")
