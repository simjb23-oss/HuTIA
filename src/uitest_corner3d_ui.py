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
import cadquery as cq  # noqa: E402
import hutia_gsd_ui as GU  # noqa: E402
import hutia_corner3d_ui as CU  # noqa: E402


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("[PASS] " if cond else "[FAIL] ") + name, m, flush=True)


w = H.Hutia(); w.resize(1440, 900); w.show(); w.testing = True; QTest.qWait(300)
check("앱이 켜질 때 붙음", getattr(w, "_corner3d_ui_installed", False) and "corner3d" in GU.OPS)
check("선 메뉴에 「3D 코너」", any(a.text() == "3D 코너" for a in w.gsd_wire_menu.actions()))
check("두 번 불러도 한 번만", CU.install(w) is False)
w.file_new(); QTest.qWait(50)
E = {0: cq.Edge.makeLine(cq.Vector(0, 0, 0), cq.Vector(50, 0, 0)), 1: cq.Edge.makeLine(cq.Vector(0, 0, 0), cq.Vector(0, 50, 0))}
orig = GU.resolve
GU.resolve = lambda app, r: (E[r["idx"]], None) if r.get("src") == "test" else orig(app, r)
refs = [{"src": "test", "id": "t0", "kind": "edge", "idx": 0}, {"src": "test", "id": "t1", "kind": "edge", "idx": 1}]
o = CU.make(w, refs, r=10.0, trim=True); QTest.qWait(100)
b = w.gsd_built.get(o["id"], (None, ""))
check("직각 R10 코너 만들어짐", b[0] is not None, b[1])
L = b[0].Length() if b[0] is not None else 0
check("한 줄 길이 = 40 + 40 + 5π", abs(L - (80 + 5 * math.pi)) < 1e-3, round(L, 4))
o2 = CU.make(w, refs, r=10.0, trim=False); QTest.qWait(100)
b2 = w.gsd_built.get(o2["id"], (None, ""))
check("trim 끄면 호만(길이 5π)", b2[0] is not None and abs(b2[0].Length() - 5 * math.pi) < 1e-3, b2[1])
o3 = CU.make(w, refs, r=0.0); QTest.qWait(50)
b3 = w.gsd_built.get(o3["id"], (None, ""))
check("반지름 0 → 그 작업만 오류 글", b3[0] is None and "반지름" in str(b3[1]), b3[1])
GU.resolve = orig
print(f"{sum(ok)}/{len(ok)} 통과")
sys.exit(0 if all(ok) else 1)
