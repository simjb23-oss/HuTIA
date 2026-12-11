# 앱 안 말 명령 입력줄(hutia_command_ui.CommandBar) 연결 시험(김호철 2026-12-11) — 실제 앱 창에서 미리 보기 · Enter · 되돌리기가 3D 다시 만들기까지 이어지나.
# 패널만 따로 보는 selftest_command_ui 와 달리, 앱이 바꾼 문서를 3D 로 다시 만드는지 · 새 문서를 따라가는지를 본다. 실제 화면으로(offscreen 금지).
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.environ.get("HUTIA_SRC", r"C:\hutia_run\hu-cad\src")
for p in (HERE, SRC):
    if os.path.isdir(p) and p not in sys.path:
        sys.path.insert(0, p)
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"))
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
import hutia_app as H
import hutia_model as M

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "out")
os.makedirs(OUT, exist_ok=True)
app = QApplication.instance() or QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []


def check(n, c, m=""):
    ok.append(bool(c)); print(("통과 " if c else "실패 ") + n, "" if c else m, flush=True)


def finish(w, shot):
    try:
        w.save_window_shot(os.path.join(OUT, shot))
    except Exception as e:
        print("그림 못 찍음:", e)
    print(f"\n합계 통과 {sum(ok)} · 실패 {len(ok) - sum(ok)}", flush=True)
    w.testing = True; w.close(); app.processEvents()
    sys.exit(0 if all(ok) else 1)


w = H.Hutia(); w.resize(1440, 900); w.show(); w.testing = True; QTest.qWait(300)
import hutia_tags as T
import hutia_command_ui as CU
CU.AI.CLI_OFF = True   # 이 PC 의 Claude 로그인은 시험에서 쓰지 않는다

d = M.new_doc()
d["params"] = [{"name": "D", "expr": "110"}, {"name": "H", "expr": "120"}, {"name": "T", "expr": "3"}]
d["parts"] = []
dr = M.new_part("드럼"); d["parts"].append(dr)
M.new_feature(dr, "pad", profile="circle", d="=D", depth="=H")
M.new_feature(dr, "shell", t="=T", open=">Z")
T.auto_tag(d)
w.push_undo(); w.doc = d; w.cur_part = 0; w.rebuild_all(reset=True); QTest.qWait(200)
vol = lambda: w.built[0][0].val().Volume()
bar = w.cmdbar
check("앱 아래에 말 명령 입력줄 · 지금 문서를 봄", bar is not None and bar.isVisible() and bar.doc is w.doc)
v0 = vol()
bar.edit.setText("드럼 벽 두께 4로"); app.processEvents()
check("미리 보기: 3 → 4 · 3D 는 그대로", "3 → 4" in bar.preview_lbl.text() and abs(vol() - v0) < 1e-6, bar.preview_lbl.text())
QTest.keyClick(bar.edit, Qt.Key_Return); QTest.qWait(300)
v1 = vol()
check("Enter → 파라미터 T=4 · 앱이 다시 만들어 벽 부피가 늘어남", w.doc["params"][2]["expr"] == "4" and v1 > v0 * 1.2, (v0, v1))
check("아래 상태 줄에 「말로 고치기」 알림", "말로 고치기" in w.statusBar().currentMessage(), w.statusBar().currentMessage())
check("다시 만든 3D 에 오류 없음", not w.built[0][1], w.built[0][1])
w.save_window_shot(os.path.join(OUT, "uitest_command_after.png"))
bar.undo_btn.click(); QTest.qWait(300)
check("되돌리기 → T=3 · 부피 원래대로", w.doc["params"][2]["expr"] == "3" and abs(vol() - v0) < 1e-6, (vol(), v0))
w.file_new(); QTest.qWait(200)
check("새 문서로 바꾸면 입력줄도 새 문서를 봄", bar.doc is w.doc)
bar.edit.setText("드럼 벽 두께 4로"); QTest.keyClick(bar.edit, Qt.Key_Return); QTest.qWait(100)
check("새 문서에 없는 곳은 ✗ 알림만(문서 그대로)", bar.result_lbl.text().startswith("✗") and len(w.doc["parts"]) == 1, bar.result_lbl.text())
finish(w, "uitest_command.png")
