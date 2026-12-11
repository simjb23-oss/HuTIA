# AI 2단계 다듬기 자가시험 — 계획 줄 사람 말 · 「아까 그거 취소」 · AI 기록 단추 · 위쪽 입력줄 빼기/다시 켜기 (주철민)
# 실행: engine/venv/Scripts/python.exe -I -X utf8 src/selftest_ai_polish.py
# 모델은 부르지 않는다 — 「아까 그거 취소」 는 모델을 부르면 실패하게 해 둔다.
import sys, os, copy, json
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.pop("ANTHROPIC_API_KEY", None)
from PySide6.QtWidgets import QApplication
import hutia_model as M
import hutia_tags as T
import hutia_sketch as S
import hutia_ai as AI
AI.CLI_OFF = True   # 이 PC 의 Claude 로그인은 시험에서 쓰지 않는다
import hutia_command_ui as CU

app = QApplication.instance() or QApplication(sys.argv)
bad = 0


def ok(n, c, m=""):
    global bad
    if not c:
        bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


def juicer():
    d = M.new_doc()
    d["params"] = [{"name": "D", "expr": "110"}, {"name": "T", "expr": "3"}]
    d["parts"] = []
    dr = M.new_part("드럼"); d["parts"].append(dr)
    M.new_feature(dr, "pad", profile="circle", d="=D", depth=100.0)
    M.new_feature(dr, "shell", t="=T", open=">Z")
    M.new_feature(dr, "pattern", d=4.0, r="=D/2-15", n=6.0)
    lid = M.new_part("뚜껑"); d["parts"].append(lid)
    M.new_feature(lid, "pad", profile="circle", d="=D+6", depth=10.0)
    M.new_feature(lid, "boss", x=0.0, y=0.0, dia=40.0, h=15.0, hole=30.0)
    M.new_feature(lid, "hole", d=3.0, x=-20.0, y=0.0)
    M.new_feature(lid, "chamfer", d=1.0, sel=">Z")
    T.auto_tag(d); S.sync_doc(d)
    return d


def plain(d):
    return json.dumps(AI._plain(d), sort_keys=True, ensure_ascii=False)


def items(bar):
    return [bar.ai_list.item(i).text() for i in range(bar.ai_list.count())]


def no_model(prompt):
    called.append(prompt)
    raise RuntimeError("부르면 안 됨")


called = []

# ── 1. 계획 줄 사람 말 ──
doc = juicer(); orig = copy.deepcopy(doc)
ADD = {"add": "구멍", "part": "뚜껑", "params": {"지름": 5, "x": 20, "y": 0}}
p = AI.check_plan(doc, [ADD, "뚜껑 모따기 빼"])
ok("더하기 줄: 「뚜껑/구멍 2 새로 (Ø5, x20 y0)」", AI.result_text(p["ok"][0]["result"]) == "뚜껑/구멍 2 새로 (Ø5, x20 y0)", AI.result_text(p["ok"][0]["result"]))
ok("빼기 줄: 「뚜껑/모따기 켜짐 → 꺼짐」", AI.result_text(p["ok"][1]["result"]) == "뚜껑/모따기 켜짐 → 꺼짐", AI.result_text(p["ok"][1]["result"]))
ok("old · new 가 None 이 아님(앱 상태 줄 「addr old → new」)", all(it["result"]["old"] is not None and it["result"]["new"] is not None for it in p["ok"]))
d2 = copy.deepcopy(doc); d2["parts"][1]["features"][3]["suppressed"] = True
r = AI.check_plan(d2, ["모따기 다시 켜"])["ok"][0]["result"]
ok("다시 켜기 줄: 「뚜껑/모따기 꺼짐 → 켜짐」", AI.result_text(r) == "뚜껑/모따기 꺼짐 → 켜짐", AI.result_text(r))
r = AI.check_plan(doc, [{"add": "보스", "part": "뚜껑", "params": {"지름": 12, "높이": 5, "x": 30}}])["ok"][0]["result"]
ok("보스 더하기 줄: Ø · 높이 · 구멍 지름 · 위치", AI.result_text(r) == "뚜껑/보스 2 새로 (Ø12, 높이 5, 구멍 지름 3, x30 y0)", AI.result_text(r))
bar = CU.CommandBar(None, doc); bar.ai_async = False
bar.ask_model = lambda prompt: json.dumps({"commands": [ADD, "뚜껑 모따기 빼"], "why": "시험"}, ensure_ascii=False)
bar.ai_edit.setText("뚜껑에 지름 5 구멍을 x 20 에 하나 더, 모따기는 빼"); bar.ai_plan()
L = items(bar)
ok("화면 계획 목록에 사람 말", any("뚜껑/구멍 2 새로 (Ø5, x20 y0)" in s for s in L) and any("뚜껑/모따기 켜짐 → 꺼짐" in s for s in L) and not any("None" in s for s in L), L)
got = []; bar.changed.connect(got.append)
bar.ai_run()
ok("실행 결과 줄 · changed 에 text", "뚜껑/구멍 2 새로" in bar.result_lbl.text() and "None" not in bar.result_lbl.text() and "뚜껑/모따기 켜짐 → 꺼짐" in got[-1]["text"], bar.result_lbl.text())
ok("ai_log 결과에도 사람 말", doc["ai_log"][-1]["results"] == ["뚜껑/구멍 2 새로 (Ø5, x20 y0)", "뚜껑/모따기 켜짐 → 꺼짐"], doc["ai_log"][-1]["results"])

# ── 2. 「아까 그거 취소」 ──
for s in ("아까 그거 취소", "방금 거 되돌려", "방금 거 되돌려 줘", "아까 그거 취소해 줘", "마지막 거 취소", "조금 전 거 되돌려."):
    ok(f"  되돌리기 말: {s}", AI.is_revert_text(s))
for s in ("드럼 취소선 지름 4로", "구멍 취소", "아까 그 구멍 지름 5로", "드럼을 좀 크게"):
    ok(f"  되돌리기 말 아님: {s}", not AI.is_revert_text(s))
bar.ask_model = no_model
snap = plain(doc)
bar.ai_edit.setText("아까 그거 취소"); plan = bar.ai_plan()
L = items(bar)
ok("모델에 묻지 않음", not called)
ok("되돌리기 계획: 2곳 · 문서는 아직 그대로", plan and plan["revert"] == 0 and len(plan["ok"]) == 2 and not plan["bad"] and plain(doc) == snap, (plan or {}).get("ok"))
ok("계획 줄: 구멍 지움 · 모따기 꺼짐 → 켜짐", any("뚜껑/구멍 2 : 지움" in s for s in L) and any("뚜껑/모따기 : 꺼짐 → 켜짐" in s for s in L), L)
ok("안내 글에 말 · [모두 실행]", "뚜껑에 지름 5 구멍" in bar.ai_lbl.text() and "모두 실행" in bar.ai_lbl.text() and bar.ai_run_btn.isEnabled(), bar.ai_lbl.text())
bar.ai_run()
ok("모두 실행 → 처음 문서(기록 빼고)", plain({k: v for k, v in doc.items() if k != "ai_log"}) == plain(orig), bar.result_lbl.text())
ok("기록에 되돌린 시각", bool(doc["ai_log"][-1].get("reverted")))
bar.ai_edit.setText("방금 거 되돌려"); bar.ai_plan()
ok("두 번째는 「이미 되돌린 기록」 · 실행 단추 꺼짐", "이미" in bar.ai_lbl.text() and not bar.ai_run_btn.isEnabled(), bar.ai_lbl.text())
bar.undo()
ok("화면 되돌리기 → 되돌리기 전(구멍 · 꺼짐 다시)", doc["parts"][1]["features"][-1]["type"] == "hole" and doc["parts"][1]["features"][3]["suppressed"] and not doc["ai_log"][-1].get("reverted"))

# skipped — 그 뒤에 사람이 고친 곳
bar.ask_model = lambda prompt: json.dumps({"commands": ["D 120", "뚜껑 모따기 다시 켜"], "why": "시험2"}, ensure_ascii=False)
bar.ai_edit.setText("D 120, 모따기 다시"); bar.ai_plan(); bar.ai_run()
doc["params"][0]["expr"] = "140"; bar.set_doc(doc)
bar.ask_model = no_model
bar.ai_edit.setText("아까 그거 취소"); plan = bar.ai_plan()
L = items(bar)
ok("skipped 줄도 보임: 파라미터 D — 그 뒤에 바뀜", plan and len(plan["ok"]) == 1 and len(plan["bad"]) == 1 and any(s.startswith("– 파라미터 D") and "그 뒤에 바뀜" in s for s in L), L)
ok("안내에 건드리지 않을 곳 1곳", "건드리지 않을 곳 1곳" in bar.ai_lbl.text(), bar.ai_lbl.text())
bar.ai_run()
ok("실행: D 140 그대로 · 모따기 다시 꺼짐", doc["params"][0]["expr"] == "140" and doc["parts"][1]["features"][3]["suppressed"] is True and "건드리지 않음" in bar.result_lbl.text(), bar.result_lbl.text())
ok("모델은 끝까지 한 번도 안 부름", not called)

# AI 기록 단추
L = bar.show_log()
ok("AI 기록: 새것 먼저 2줄 · 되돌림 표시", len(L) == 2 and L[0].startswith("2.") and "되돌림" in L[0] and "「뚜껑에 지름 5 구멍" in L[1] and items(bar) == L, L)
ok("기록 보는 동안 실행 단추 꺼짐", not bar.ai_run_btn.isEnabled())
bar.show_log()
ok("한 번 더 누르면 닫힘", bar.ai_list.isHidden() and bar.ai_list.count() == 0)
b2 = CU.CommandBar(None, juicer()); b2.ai_async = False
ok("기록 없으면 안내", b2.show_log() == [] and "없습니다" in b2.ai_lbl.text())
b2.ai_edit.setText("아까 그거 취소"); b2.ai_plan()
ok("기록 없이 취소 → 안내만", "AI 기록이 없습니다" in b2.ai_lbl.text() and not b2.ai_run_btn.isEnabled(), b2.ai_lbl.text())

# ── 3. 위쪽 입력줄: 빼기 · 다시 켜기 ──
doc = juicer(); orig = copy.deepcopy(doc); bar = CU.CommandBar(None, doc)
got = []; bar.changed.connect(got.append)
bar.edit.setText("뚜껑 모따기 빼")
ok("미리 보기: 켜짐 → 꺼짐 · 문서 그대로", "뚜껑/모따기 켜짐 → 꺼짐" in bar.preview_lbl.text() and "Enter" in bar.preview_lbl.text() and plain(doc) == plain(orig), bar.preview_lbl.text())
bar.run()
ok("Enter: 꺼짐 · 지우지 않음 · changed", doc["parts"][1]["features"][3]["suppressed"] is True and len(doc["parts"][1]["features"]) == 4 and got and got[-1]["kind"] == "off", bar.result_lbl.text())
ok("앱 상태 줄 모양(addr old → new)", bool(got) and f"{got[-1]['addr']} {got[-1]['old']} → {got[-1]['new']}" == "뚜껑/모따기 켜짐 → 꺼짐")
bar.edit.setText("모따기 다시 켜"); bar.run()
ok("「모따기 다시 켜」 Enter: 켜짐", doc["parts"][1]["features"][3]["suppressed"] is False, bar.result_lbl.text())
bar.undo()
ok("되돌리기 한 칸: 다시 꺼짐 · 글", doc["parts"][1]["features"][3]["suppressed"] is True and "꺼짐" in bar.result_lbl.text(), bar.result_lbl.text())
bar.undo()
ok("되돌리기 두 칸: 처음 문서", plain(doc) == plain(orig))
bar.edit.setText("뚜껑 손잡이 빼"); bar.run()
ok("없는 작업 → ✗ 안내 · 문서 그대로", bar.result_lbl.text().startswith("✗") and "작업 목록에 없습니다" in bar.result_lbl.text() and plain(doc) == plain(orig), bar.result_lbl.text())
d3 = juicer(); M.new_feature(d3["parts"][0], "hole", d=3.0, x=0.0, y=0.0); T.auto_tag(d3)
b3 = CU.CommandBar(None, d3); b3.edit.setText("구멍 빼"); bar, keep = b3, bar
ok("애매하면 후보 단추", len(bar.choices) >= 2 and "애매" in bar.preview_lbl.text(), (bar.preview_lbl.text(), [b.text() for b in bar.choices]))
first = bar.choices[0].text() if bar.choices else ""
if bar.choices:
    bar.choices[0].click()
ok("후보 누르면 「부품 작업 빼」", bar.edit.text() == first.replace("/", " ") + " 빼", (first, bar.edit.text()))
bar = keep
bar.edit.setText("뚜껑에 구멍 더하기"); bar.run()
ok("더하기는 위쪽 입력줄에서 안 됨", plain(doc) == plain(orig) and bar.result_lbl.text().startswith("✗"), bar.result_lbl.text())
bar.edit.setText("D 120"); bar.run()
ok("숫자 고치기는 그대로", doc["params"][0]["expr"] == "120", bar.result_lbl.text())

print("결과:", "모두 통과" if not bad else f"실패 {bad}개")
sys.exit(1 if bad else 0)
