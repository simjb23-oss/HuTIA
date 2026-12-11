# 말 명령 입력줄 자가시험 — 자동 완성 · 미리 보기 · Enter 실행 · 되돌리기 · 애매할 때 후보 단추 (주철민)
# 실행: engine/venv/Scripts/python.exe -I -X utf8 src/selftest_command_ui.py [캡처 폴더]
import sys, os, copy
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
import hutia_model as M
import hutia_tags as T
import hutia_sketch as S
import hutia_command_ui as CU
CU.AI.CLI_OFF = True   # 이 PC 의 Claude 로그인은 시험에서 쓰지 않는다

app = QApplication.instance() or QApplication(sys.argv)
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out", "command_ui")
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
    sk = S.Sketch(); sk.circle(0, 0, 60); sk.fix(0); sk.add("diameter", 0, 120.0)
    skd = sk.to_dict(); skd["names"] = ["바깥 지름"]
    f = M.new_feature(dr, "sketch", plane="XY", sk=skd); f["tag"] = {"key": "단면", "aliases": []}
    sc = M.new_part("스크류"); d["parts"].append(sc)
    M.new_feature(sc, "screw", outer_r="=D/2-8", core_r="=D/4-6", pitch="=P", height="=H-25", z="=T")
    lid = M.new_part("뚜껑"); d["parts"].append(lid)
    M.new_feature(lid, "pad", profile="circle", d="=D+6", depth=10.0)
    M.new_feature(lid, "boss", x=0.0, y=0.0, dia=40.0, h=15.0, hole=30.0)
    T.auto_tag(d)
    return d


doc = juicer(); orig = copy.deepcopy(doc)
bar = CU.CommandBar(None, doc); bar.resize(900, 120); bar.show()
seen = []; bar.changed.connect(seen.append)

# 자동 완성
items = bar.model.stringList()
ok("자동 완성에 「드럼 벽 두께」 · 「드럼 단면 바깥 지름」 · 「D」", {"드럼 벽 두께", "드럼 단면 바깥 지름", "D"} <= set(items), items[:8])
bar.comp.setCompletionPrefix("바깥")
got = [bar.comp.completionModel().index(i, 0).data() for i in range(bar.comp.completionModel().rowCount())]
ok("「바깥」 을 치면 가운데 글자로도 찾음", "드럼 단면 바깥 지름" in got and "스크류 나선 바깥 반지름" in got, got)
ok("말 모양 바꾸기 spoken()", CU.spoken("드럼/벽.두께") == "드럼 벽 두께" and CU.spoken("파라미터/D") == "D")

# 1. 드럼 벽 두께 4로 — 미리 보기는 문서를 바꾸지 않음
bar.edit.setText("드럼 벽 두께 4로")
pv = bar.preview_lbl.text()
ok("미리 보기: 바뀔 곳 · 3 → 4 · 파라미터 T", "드럼/벽.두께 : 3 → 4" in pv and "파라미터 T" in pv, pv)
bar.edit.setText("드럼 몸통 지름 130")
pv2 = bar.preview_lbl.text()
ok("미리 보기: =D 를 쓰는 곳이 「같이 바뀌는 곳」 으로", "같이 바뀌는 곳" in pv2 and "드럼/구멍 패턴.배치 반지름" in pv2 and "스크류/나선.바깥 반지름" in pv2, pv2)
bar.edit.setText("드럼 벽 두께 4로")
ok("미리 보기만으로는 문서 그대로", doc["params"][2]["expr"] == "3")
bar.grab().save(os.path.join(out, "01_preview.png"))
QTest.keyClick(bar.edit, Qt.Key_Return)
ok("Enter → T=4 · 결과 한 줄", doc["params"][2]["expr"] == "4" and bar.result_lbl.text().startswith("✓ 드럼/벽.두께 : 3 → 4"), bar.result_lbl.text())
ok("changed 신호(앱이 다시 만들 때)", seen and seen[-1]["addr"] == "드럼/벽.두께")
ok("입력줄은 비워짐 · 되돌리기 켜짐", bar.edit.text() == "" and bar.undo_btn.isEnabled())

# 2. 배수 구멍 8개
bar.edit.setText("배수 구멍 8개"); QTest.keyClick(bar.edit, Qt.Key_Return)
ok("배수 구멍 8개 → 드럼 구멍 패턴 개수 8", doc["parts"][0]["features"][2]["params"]["n"] == 8.0, bar.result_lbl.text())

# 3. 드럼 단면 바깥 지름 130으로 — 스케치 이름 치수
bar.edit.setText("드럼 단면 바깥 지름 130으로")
ok("미리 보기: 드럼/단면.바깥 지름 120 → 130", "드럼/단면.바깥 지름 : 120 → 130" in bar.preview_lbl.text(), bar.preview_lbl.text())
QTest.keyClick(bar.edit, Qt.Key_Return)
built, env, perrs, merrs = M.rebuild_doc(doc)
skf = doc["parts"][0]["features"][3]
ok("스케치 구속까지 130 (다시 만들기 후)", skf["params"]["sk"]["cons"][-1][-1] == 130.0 and not perrs, skf["params"]["sk"]["cons"])
bar.grab().save(os.path.join(out, "02_done.png"))

# 애매할 때 후보 단추
bar.edit.setText("높이 50")
names = [b.text() for b in bar.choices]
ok("「높이 50」 은 애매 → 후보 단추", len(names) >= 2 and bar.choice_w.isVisibleTo(bar) and "스크류/나선.높이" in names, names)
bar.grab().save(os.path.join(out, "03_choices.png"))
b = next(b for b in bar.choices if b.text() == "스크류/나선.높이"); b.click()
ok("단추 → 입력줄이 「스크류 나선 높이 50」", bar.edit.text() == "스크류 나선 높이 50", bar.edit.text())
QTest.keyClick(bar.edit, Qt.Key_Return)
ok("고른 것만 고침(스크류 나선 높이 =H-25 → 50, H 그대로)", doc["parts"][1]["features"][0]["params"]["height"] == 50.0 and doc["params"][1]["expr"] == "120", bar.result_lbl.text())

# 못 찾을 때
bar.edit.setText("뭔가 5로"); QTest.keyClick(bar.edit, Qt.Key_Return)
ok("못 찾으면 ✗ 한 줄 · 문서 그대로", bar.result_lbl.text().startswith("✗") and len(bar.history) == 4, bar.result_lbl.text())
bar.edit.setText("드럼 벽 두께")
ok("숫자 없으면 안내", "숫자" in bar.preview_lbl.text())
bar.edit.clear()

# 되돌리기 — 거꾸로 하나씩
keep_obj = doc
bar.undo()
ok("되돌리기 1 → 스크류 높이 다시 =H-25", doc["parts"][1]["features"][0]["params"]["height"] == "=H-25" and "↶" in bar.result_lbl.text(), bar.result_lbl.text())
bar.undo()
ok("되돌리기 2 → 스케치 바깥 지름 120", doc["parts"][0]["features"][3]["params"].get("dim:바깥 지름") == 120.0)
QTest.keyClick(bar.edit, Qt.Key_Z, Qt.ControlModifier)
ok("Ctrl+Z 로 되돌리기 3 → 구멍 6개", doc["parts"][0]["features"][2]["params"]["n"] == 6.0)
bar.undo()
ok("되돌리기 4 → T 3, 처음 문서와 같음(같은 객체)", doc is keep_obj and doc["params"] == orig["params"] and doc["parts"][0]["features"][2]["params"] == orig["parts"][0]["features"][2]["params"])
ok("더 되돌릴 것 없으면 단추 꺼짐", not bar.undo_btn.isEnabled() and bar.undo() is None)
ok("되돌리기도 changed 신호", seen[-1].get("undo") is True)

print("결과:", "모두 통과" if not bad else f"실패 {bad}개")
sys.exit(1 if bad else 0)
