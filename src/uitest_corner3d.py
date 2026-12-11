# 단축키 넓히기 화면 시험(조태산 2026-12-11) — HUTIA_SRC 에서 hutia_app 을 찾는다. 사용자 설정은 시험용 ini 로 바꿔 끼운다.
import os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for cand in [os.environ.get("HUTIA_SRC", ""), os.getcwd(), os.path.join(os.getcwd(), "src")]:
    if cand and os.path.exists(os.path.join(cand, "hutia_app.py")):
        sys.path.insert(0, cand); break
from PySide6.QtWidgets import QApplication, QLineEdit  # noqa: E402
from PySide6.QtCore import QSettings, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QKeySequence  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
import hutia_app as H, hutia_options as O  # noqa: E402

app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []
_closer = QTimer(); _closer.timeout.connect(lambda: QApplication.activeModalWidget() and QApplication.activeModalWidget().reject()); _closer.start(200)


# 3D 코너 메뉴 화면 시험(곽두팔 2026-12-11)
import math  # noqa: E402
import hutia_gsd_ui as GU  # noqa: E402
import hutia_corner3d_ui as CU  # noqa: E402


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("[PASS] " if cond else "[FAIL] ") + name, m, flush=True)


w = H.Hutia(); w.resize(1440, 900); w.show(); w.testing = True; QTest.qWait(300)
check("앱이 켜질 때 붙음 · 선 메뉴에 「3D 코너」", getattr(w, "_corner3d_ui_installed", False) and any(a.text() == "3D 코너" for a in w.gsd_wire_menu.actions()))
check("두 번 불러도 한 번만", CU.install(w) is False)
w.file_new(); QTest.qWait(50)
P = [GU.add_op(w, "point", [], {"mode": "xyz", "x": x, "y": y, "z": 0.0})["id"] for x, y in ((0, 50), (0, 0), (50, 0))]
L1 = GU.add_op(w, "line", [{"src": "gsd", "id": P[0], "kind": "vertex", "idx": 0}, {"src": "gsd", "id": P[1], "kind": "vertex", "idx": 0}], {"mode": "2pt"})
L2 = GU.add_op(w, "line", [{"src": "gsd", "id": P[1], "kind": "vertex", "idx": 0}, {"src": "gsd", "id": P[2], "kind": "vertex", "idx": 0}], {"mode": "2pt"})
w.gsd_sel = []; w.sel_items = []
check("곡선이 모자라면 안내만", CU.dialog(w) is None and "3D 코너" in w.statusBar().currentMessage())
w.gsd_sel = [(L1["id"], "edge", 0), (L2["id"], "edge", 0)]
w._extra_answer = {"r": 10.0, "trim": True}
o = CU.dialog(w); QTest.qWait(100)
b = w.gsd_built.get(o["id"], (None, "")) if o else (None, "없음")
L = b[0].Length() if b[0] is not None else 0
check("직각 R10 → 한 줄 길이 40+40+5π", b[0] is not None and abs(L - (80 + 5 * math.pi)) < 1e-3, (round(L, 4), b[1]))
w.gsd_sel = [(L1["id"], "edge", 0), (L2["id"], "edge", 0)]; w._extra_answer = {"r": 10.0, "trim": False}
o2 = CU.dialog(w); QTest.qWait(100)
b2 = w.gsd_built.get(o2["id"], (None, "")) if o2 else (None, "없음")
check("잘라 잇기 끔 → 호만(길이 5π)", b2[0] is not None and abs(b2[0].Length() - 5 * math.pi) < 1e-3, b2[1])
w.gsd_sel = [(L1["id"], "edge", 0), (L2["id"], "edge", 0)]; w._extra_answer = {"r": 0.0, "trim": True}
o3 = CU.dialog(w); QTest.qWait(100)
b3 = w.gsd_built.get(o3["id"], (None, "")) if o3 else (None, "")
check("반지름 0 → 그 작업만 오류", o3 is not None and b3[0] is None, b3[1])
print(f"{sum(ok)}/{len(ok)} 통과")
sys.exit(0 if all(ok) else 1)
