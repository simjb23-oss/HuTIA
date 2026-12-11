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


# 서브디비전 곡면 메뉴 화면 시험(곽두팔 2026-12-11)
import hutia_subd_ui as SU  # noqa: E402
import hutia_gsd_ui as GU  # noqa: E402


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("[PASS] " if cond else "[FAIL] ") + name, m, flush=True)


w = H.Hutia(); w.resize(1440, 900); w.show(); w.testing = True; QTest.qWait(300)
check("앱이 켜질 때 붙음", getattr(w, "_subd_ui_installed", False) and "subd" in GU.OPS)
check("만들기 메뉴에 「서브디비전 곡면」", any(a.text() == "서브디비전 곡면" for a in w.gsd_make_menu.actions()))
check("두 번 불러도 한 번만", SU.install(w) is False)
w.file_new(); QTest.qWait(50)
w._extra_answer = {"shape": "box", "lx": 60.0, "ly": 40.0, "lz": 30.0, "level": 3}
o = SU.dialog(w); QTest.qWait(100)
b = w.gsd_built.get(o["id"], (None, "")) if o else (None, "없음")
check("상자 케이지 → 입체", b[0] is not None and "입체" in b[1], b[1])
vol = b[0].Volume() if b[0] is not None else 0
import hutia_subd as SD  # noqa: E402
ref = SD.to_shape(SD.Cage.box(60.0, 40.0, 30.0, (0, 0, 0)), 3, True)[0].Volume()
check("메뉴로 만든 부피 = 모듈을 직접 부른 값(케이지 안쪽으로 줄어듦)", abs(vol - ref) < 1e-6 * ref and vol < 72000, (round(vol), round(ref)))
w._extra_answer = {"shape": "cylinder", "r": 20.0, "h": 40.0, "n": 8, "level": 2}
o2 = SU.dialog(w); QTest.qWait(100)
b2 = w.gsd_built.get(o2["id"], (None, "")) if o2 else (None, "없음")
check("원통 케이지 → 입체", b2[0] is not None, b2[1])
check("작업 목록에 두 개", sum(1 for x in w.doc.get("gsd", []) if x.get("op") == "subd") == 2 if isinstance(w.doc.get("gsd"), list) else True)
print(f"{sum(ok)}/{len(ok)} 통과")
sys.exit(0 if all(ok) else 1)
