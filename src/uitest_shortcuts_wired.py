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
import hutia_shortcuts as S  # noqa: E402

app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []
_closer = QTimer(); _closer.timeout.connect(lambda: QApplication.activeModalWidget() and QApplication.activeModalWidget().reject()); _closer.start(200)


# 앱에 연결된 뒤(생성자 맨 끝에서 hutia_shortcuts.install) 그대로 보는 시험 — 곽두팔 2026-12-11
import tempfile as _tf
_ini = os.path.join(_tf.mkdtemp(), "t.ini")
_s0 = QSettings(_ini, QSettings.IniFormat); _s0.setValue("opt/sc/pad_sk", "Ctrl+Alt+P"); _s0.sync()
H.QSettings = lambda *a, **k: QSettings(_ini, QSettings.IniFormat)   # 사용자 레지스트리 대신 임시 ini


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("[PASS] " if cond else "[FAIL] ") + name, m, flush=True)


w = H.Hutia(); w.resize(1440, 900); w.show(); w.testing = True; QTest.qWait(300)
check("앱이 켜질 때 단축키가 붙음", getattr(w, "_sc_installed", False))
check("작업대 단추까지 동작으로 올라감(150개 넘음)", len(w.acts) > 150 and "pad_sk" in w.acts and "fillet" in w.acts, len(w.acts))
check("저장한 키(패드 Ctrl+Alt+P)가 켤 때 걸림", w.acts["pad_sk"].shortcut().toString() == "Ctrl+Alt+P", w.acts["pad_sk"].shortcut().toString())
check("기본 키 F3 · Del · F · Ctrl+1 · Ctrl+0",
      [w.acts[k].shortcut().toString() for k in ("tree_toggle", "delete_sel", "fit", "front", "iso")] == ["F3", "Del", "F", "Ctrl+1", "Ctrl+0"])
check("원래 키 그대로(Ctrl+S · Ctrl+Z)", w.acts["save"].shortcut().toString() == "Ctrl+S" and w.acts["undo"].shortcut().toString() == "Ctrl+Z")
keys = [a.shortcut().toString() for a in w.acts.values() if not a.shortcut().isEmpty()]
check("같은 키가 두 동작에 안 걸림", len(keys) == len(set(keys)), [k for k in set(keys) if keys.count(k) > 1])
w.activateWindow(); w.setFocus(); QTest.qWait(50)
vis0 = w.dock_tree.isVisible(); QTest.keyClick(w, Qt.Key_F3); QTest.qWait(50)
check("F3 → 트리 숨김/보임", w.dock_tree.isVisible() != vis0)
check("보기 메뉴에 「단축키 목록…」", any(a is w.acts["sc_list"] for a in w.menus["view"].actions()))
check("단축키 목록 창", len(S.show_list(w)) >= 15)
print(f"{sum(ok)}/{len(ok)} 통과")
sys.exit(0 if all(ok) else 1)
