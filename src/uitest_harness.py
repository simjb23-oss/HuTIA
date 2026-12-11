# 앱 안 배선 패널(hutia_harness_ui.HarnessPanel) 연결 시험(김호철 2026-12-11) — 위 [배선] 탭 → 3D 에서 고른 면을 시작 · 끝 단자로 → [배선 더하기] → [경로 깔기] → 앱 3D 에 전선 → 지우기.
# selftest_harness 는 경로 계산만 본다. 여기서는 앱 탭 · 고른 면 · 3D 전선 actor 까지 본다. 실제 화면으로.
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
from PySide6.QtWidgets import QPushButton

d = M.new_doc(); d["parts"] = []
mo = M.new_part("모터"); d["parts"].append(mo); M.new_feature(mo, "pad", profile="circle", d=40.0, depth=50.0)
pc = M.new_part("기판"); d["parts"].append(pc); M.new_feature(pc, "pad", profile="rect", w=60.0, h=40.0, depth=2.0)
pc["placement"].update(x=150.0, z=10.0)
w.push_undo(); w.doc = d; w.cur_part = 0; w.rebuild_all(reset=True); QTest.qWait(300)
wp = w.wire_panel
check("배선 패널이 붙어 있음", wp is not None)
w.tabs.setCurrentIndex(w.wb_keys.index("wb_wire")); QTest.qWait(200)
check("[배선] 탭 → 배선 도크가 앞으로 · 안내", w.dock_wire.isVisible() and "배선" in w.statusBar().currentMessage(), w.statusBar().currentMessage())


def top_face(pi):
    fs = w.built[pi][0].val().Faces()
    return max(range(len(fs)), key=lambda i: fs[i].Center().z)


def btn(name):
    return wp.findChild(QPushButton, name)


w.sel_items = [(0, "face", top_face(0))]; btn("wire_from").click()
w.sel_items = [(1, "face", top_face(1))]; btn("wire_to").click()
check("고른 면 → 시작 · 끝 단자", bool(wp.ends["from"]) and wp.ends["from"]["part"] == "모터" and bool(wp.ends["to"]) and wp.ends["to"]["part"] == "기판", wp.msg.text())
u0 = len(w.undo_stack)
btn("wire_add").click(); app.processEvents()
check("[배선 더하기] → 문서에 배선 1 · 목록 · 되돌리기 칸", len(w.doc.get("harness", [])) == 1 and wp.list.count() >= 1 and len(w.undo_stack) == u0 + 1)
wp.route(wait=True); QTest.qWait(300); app.processEvents()
check("[경로 깔기] → 길이 · 점검 줄", "길이" in wp.msg.text(), wp.msg.text())
check("앱 3D 에 전선 입체가 그려짐", len(w.wire_actors) >= 1, len(w.wire_actors))
w.save_window_shot(os.path.join(OUT, "uitest_harness_routed.png"))
btn("wire_clear").click(); app.processEvents()
check("[선 지우기] → 3D 전선만 지움(배선 기록은 남음)", len(w.wire_actors) == 0 and len(w.doc["harness"]) == 1)
wp.list.setCurrentRow(0); btn("wire_del").click(); app.processEvents()
check("[고른 배선 지우기] → 기록도 지움", len(w.doc["harness"]) == 0, len(w.doc["harness"]))
w.sel_items = []; btn("wire_from").click()
check("면을 안 고르고 누르면 알림만", "먼저 고르세요" in wp.msg.text(), wp.msg.text())
finish(w, "uitest_harness.png")
