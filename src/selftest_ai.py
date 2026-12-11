# AI 다리 자가시험 — 프롬프트 · 답 읽기 · 계획 검사(가짜 답 3종) · AI 에게 칸 · 묶음 되돌리기 · 저장 (주철민)
# 실행: engine/venv/Scripts/python.exe -I -X utf8 src/selftest_ai.py [캡처 폴더]
# 모델은 부르지 않는다 — 정해 둔 가짜 답으로만 돈다.
import sys, os, copy, json, tempfile
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication
import hutia_model as M
import hutia_tags as T
import hutia_sketch as S
import hutia_ai as AI
AI.CLI_OFF = True   # 이 PC 의 Claude 로그인은 시험에서 쓰지 않는다
os.environ.pop("ANTHROPIC_API_KEY", None)   # 이 시험은 진짜 모델을 부르지 않는다
import hutia_command_ui as CU

app = QApplication.instance() or QApplication(sys.argv)
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out", "ai")
os.makedirs(out, exist_ok=True)
bad = 0


def ok(n, c, m=""):
    global bad
    if not c:
        bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


def juicer():
    d = M.new_doc()
    d["params"] = [{"name": "D", "expr": "110"}, {"name": "H", "expr": "120"}, {"name": "T", "expr": "3"}, {"name": "P", "expr": "14"}]
    d["parts"] = []
    dr = M.new_part("드럼"); d["parts"].append(dr)
    M.new_feature(dr, "pad", profile="circle", d="=D", depth="=H")
    M.new_feature(dr, "shell", t="=T", open=">Z")
    M.new_feature(dr, "pattern", d=4.0, r="=D/2-15", n=6.0)
    sk = S.Sketch(); sk.circle(0, 0, 60); sk.fix(0); sk.add("diameter", 0, 120.0); sk.circle(30, 0, 5); sk.add("x", 1, 30.0)
    skd = sk.to_dict(); skd["names"] = ["바깥 지름", "구멍 x"]
    f = M.new_feature(dr, "sketch", plane="XY", sk=skd); f["tag"] = {"key": "단면", "aliases": []}
    sc = M.new_part("스크류"); d["parts"].append(sc)
    M.new_feature(sc, "screw", outer_r="=D/2-8", core_r="=D/4-6", pitch="=P", height="=H-25", z="=T")
    lid = M.new_part("뚜껑"); d["parts"].append(lid)
    M.new_feature(lid, "pad", profile="circle", d="=D+6", depth=10.0)
    M.new_feature(lid, "boss", x=0.0, y=0.0, dia=40.0, h=15.0, hole=30.0)
    T.auto_tag(d)
    return d


def same(a, b):
    """저장 형식 그대로 견준다."""
    f = lambda d: json.dumps({k: v for k, v in d.items() if not k.startswith("_")}, sort_keys=True, ensure_ascii=False)  # _path 같은 열기 정보는 빼고
    return f(a) == f(b)


NORMAL = '{"commands": ["드럼 몸통 지름 130으로", "배수 구멍 8개"], "why": "지름 약 18% 키우고 구멍 6→8"}'
MIXED = '```json\n{"commands": ["배수 구멍 8개", "드럼 손잡이 길이 50", "스크류 피치 +2", "뚜껑 투입구 지름 크게"], "why": "섞임"}\n```'
RANGE = ["드럼 벽 두께 0으로", "배수 구멍 5000개", "D 10", "드럼 단면 구멍 x -20", "스크류 피치 0.5배"]

doc = juicer(); S.sync_doc(doc); orig = copy.deepcopy(doc)   # 스케치 이름 치수는 T.index 가 맞춰 두므로 맞춘 뒤를 처음으로 본다

# ── 프롬프트 ──
pr = AI.build_prompt(doc, "드럼을 좀 크게 하고 배수 구멍은 늘려 줘")
ok("프롬프트: 주소 목록 · 문법 · 답 형식 · 사람 말", all(s in pr for s in ("드럼/벽.두께 = =T (= 3)", "드럼/단면.바깥 지름", "8개", '"commands"', "배수 구멍은 늘려 줘")), len(pr))
try:
    AI.ask_model(pr); ok("ask_model 은 아직 비어 있음", False)
except NotImplementedError:
    ok("ask_model 은 아직 비어 있음(NotImplementedError)", True)

# ── 답 읽기 ──
ok("답 읽기: JSON 글", AI.parse_answer(NORMAL)[0] == ["드럼 몸통 지름 130으로", "배수 구멍 8개"])
ok("답 읽기: 코드 울타리 · 목록 · dict", AI.parse_answer(MIXED)[0][0] == "배수 구멍 8개" and AI.parse_answer(["a 1"])[0] == ["a 1"] and AI.parse_answer({"commands": []})[0] == [])
p = AI.check_plan(doc, "모르겠어요")
ok("JSON 없는 답 → 실행할 것 없음 + 까닭", not p["ok"] and "읽지 못했습니다" in p["bad"][0]["why"], p["bad"])

# ── 가짜 답 1: 정상 ──
p1 = AI.check_plan(doc, NORMAL)
ok("정상: 2개 모두 통과", [x["cmd"] for x in p1["ok"]] == ["드럼 몸통 지름 130으로", "배수 구멍 8개"] and not p1["bad"], p1["bad"])
ok("검사는 원래 문서를 바꾸지 않음", same(doc, orig))

# ── 가짜 답 2: 틀린 주소 섞임 ──
p2 = AI.check_plan(doc, MIXED)
okc = [x["cmd"] for x in p2["ok"]]; badc = {x["cmd"]: x["why"] for x in p2["bad"]}
ok("섞임: 맞는 2개만 남김", okc == ["배수 구멍 8개", "스크류 피치 +2"], okc)
ok("섞임: 못 찾는 주소 걸러 냄", "드럼 손잡이 길이 50" in badc, badc)
ok("섞임: 숫자 없는 명령 걸러 냄", badc.get("뚜껑 투입구 지름 크게") == "숫자가 없습니다", badc)

# ── 가짜 답 3: 범위 밖 ──
p3 = AI.check_plan(doc, RANGE)
badc = {x["cmd"]: x["why"] for x in p3["bad"]}
ok("범위: 벽 두께 0 거름", "드럼 벽 두께 0으로" in badc and "드럼/벽.두께" in badc["드럼 벽 두께 0으로"], badc.get("드럼 벽 두께 0으로"))
ok("범위: 개수 5000 거름(T.command 가 1000 으로 자르기 전에)", "배수 구멍 5000개" in badc, badc.get("배수 구멍 5000개"))
ok("범위: D 10 → 묶인 곳(배치 반지름 · 심 반지름)이 0 이하라 거름", "D 10" in badc and ("배치 반지름" in badc["D 10"] or "심 반지름" in badc["D 10"]), badc.get("D 10"))
ok("범위: 스케치 X 위치 -20 은 부호 있는 치수라 통과", any(x["cmd"] == "드럼 단면 구멍 x -20" for x in p3["ok"]), p3["ok"] and [x["cmd"] for x in p3["ok"]])
ok("범위: 피치 0.5배는 통과", any(x["cmd"] == "스크류 피치 0.5배" for x in p3["ok"]))
p4 = AI.check_plan(doc, {"commands": ["배수 구멍 +1"] * 25})
ok("명령은 20개까지", len(p4["ok"]) == 20 and len(p4["bad"]) == 5)

# ── 화면: AI 에게 칸 ──
bar = CU.CommandBar(None, doc); bar.resize(900, 260); bar.show()
bar.ai_async = False   # 시험은 답을 바로 받는다(비동기는 selftest_ai_net 에서)
seen = []; bar.changed.connect(seen.append)
bar.ai_edit.setText("드럼을 좀 크게 하고 배수 구멍은 늘려 줘"); bar.ai_plan()
ok("모델이 없으면 안내만", "연결되지 않았습니다" in bar.ai_lbl.text() and not bar.ai_run_btn.isEnabled(), bar.ai_lbl.text())
asked = []
bar.ask_model = lambda prompt: (asked.append(prompt), MIXED)[1]
bar.ai_plan()
ok("계획 목록: ✓ 2 · ✗ 2, 실행 전 문서 그대로", bar.ai_list.count() == 4 and same(doc, orig) and bar.ai_run_btn.isEnabled() and "계획 2개 · 뺀 것 2개" in bar.ai_lbl.text(),
   [bar.ai_list.item(i).text() for i in range(bar.ai_list.count())])
ok("모델에 프롬프트가 넘어감", asked and "드럼/구멍 패턴.개수" in asked[0])
bar.grab().save(os.path.join(out, "01_plan.png"))
bar.ask_model = lambda prompt: NORMAL
bar.ai_edit.setText("드럼을 좀 크게 하고 배수 구멍은 늘려 줘"); bar.ai_plan()
r = bar.ai_run()
ok("모두 실행: D 130 · 구멍 8개", doc["params"][0]["expr"] == "130" and doc["parts"][0]["features"][2]["params"]["n"] == 8.0, bar.result_lbl.text())
ok("묶음 결과 신호 · 되돌리기 1칸", seen and seen[-1].get("batch") and len(bar.history) == 1)
bar.grab().save(os.path.join(out, "02_done.png"))
built, env, perrs, merrs = M.rebuild_doc(doc)
ok("묶음 실행 뒤 다시 만들기 오류 없음", not perrs and all(not b[1] for b in built), [b[1] for b in built])

# 저장 · 열기
tmp = tempfile.mkdtemp()
pa = os.path.join(tmp, "a.hutia"); M.save(doc, pa); da = M.load(pa)
ok("묶음 실행 뒤 저장 · 열기 같음", da["params"] == doc["params"] and [f["params"] for p in da["parts"] for f in p["features"]] == [f["params"] for p in doc["parts"] for f in p["features"]])

# 한 번에 되돌리기
keep = doc
bar.undo()
ok("되돌리기 한 번에 처음 문서와 같음(같은 객체)", doc is keep and same(doc, orig), bar.result_lbl.text())
ok("되돌리기 신호 · 기록 비움", seen[-1].get("undo") and not bar.history)
pb = os.path.join(tmp, "b.hutia"); M.save(doc, pb)
po = os.path.join(tmp, "o.hutia"); M.save(orig, po)
ok("되돌린 뒤 저장 = 처음 문서 저장", same(M.load(pb), M.load(po)))

# 중간에 실패하면 처음으로
bad_plan = {"ok": [{"cmd": "배수 구멍 8개"}, {"cmd": "없는 곳 5"}], "bad": []}
ok("한 낱말도 지어내면 거름: 「드럼 손잡이 길이 50」 은 몸통 높이로 가지 않음", "손잡이" in {x["cmd"]: x["why"] for x in p2["bad"]}.get("드럼 손잡이 길이 50", ""))
p5 = AI.check_plan(doc, ["드럼 벽 두께를 4로", "뚜껑 투입구 지름 50으로", "D 120"])
ok("조사 · 다른 말은 통과(벽 두께를 · 투입구 · D)", len(p5["ok"]) == 3, p5["bad"])
try:
    AI.run_plan(doc, bad_plan); ok("중간 실패 → 오류", False)
except ValueError as e:
    ok("중간에 실패하면 처음 문서로 되돌림", same(doc, orig), str(e)[:40])

print("결과:", "모두 통과" if not bad else f"실패 {bad}개")
sys.exit(1 if bad else 0)
