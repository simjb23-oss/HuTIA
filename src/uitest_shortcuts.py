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


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("[PASS] " if cond else "[FAIL] ") + name, m, flush=True)


w = H.Hutia(); w.resize(1440, 900); w.show(); w.testing = True; QTest.qWait(300)
w.settings = QSettings(os.path.join(tempfile.mkdtemp(), "t.ini"), QSettings.IniFormat)
pre = getattr(w, "_sc_installed", False)   # 앱이 켜질 때 이미 붙였으면(원본 합친 뒤) 그대로 쓴다
new = S.install(w); QTest.qWait(50)
check("작업대 단추가 동작으로 올라감(옵션 단축키 표 대상)", len(w.acts) > 50 and "pad_sk" in w.acts and "fillet" in w.acts, (pre, len(w.acts)))
check("두 번 불러도 한 번만", S.install(w) is None and (pre or new))
check("기본 키: F3 · Delete · F · Ctrl+1 · Ctrl+0",
      [w.acts[k].shortcut().toString() for k in ("tree_toggle", "delete_sel", "fit", "front", "iso")] == ["F3", "Del", "F", "Ctrl+1", "Ctrl+0"],
      [w.acts[k].shortcut().toString() for k in ("tree_toggle", "delete_sel", "fit", "front", "iso")])
check("원래 키는 그대로(Ctrl+S 저장 · Ctrl+Z)", w.acts["save"].shortcut().toString() == "Ctrl+S" and w.acts["undo"].shortcut().toString() == "Ctrl+Z")
keys = [a.shortcut().toString() for a in w.acts.values() if not a.shortcut().isEmpty()]
check("같은 키가 두 동작에 걸리지 않음", len(keys) == len(set(keys)), sorted(keys))
# F3 로 트리 숨기기
w.activateWindow(); w.setFocus(); QTest.qWait(50)
vis0 = w.dock_tree.isVisible(); QTest.keyClick(w, Qt.Key_F3); QTest.qWait(50)
check("F3 → 트리 숨김/보임", w.dock_tree.isVisible() != vis0); QTest.keyClick(w, Qt.Key_F3); QTest.qWait(50)
# 작업대 단추에 키를 걸고 누르면 그 단추가 눌림
w.file_new(); QTest.qWait(50)
w.tabs.setCurrentIndex(w.wb_keys.index("wb_part")); QTest.qWait(50)
nf = len(w.doc["parts"][0]["features"])
hits = []
b = S._live(w, "hole")[0]; b.clicked.connect(lambda *_: hits.append(1))
w.acts["hole"].setShortcut(QKeySequence("Ctrl+Alt+H")); S.refresh_tips(w)
w.acts["hole"].trigger(); QTest.qWait(100)
check("단추 동작 실행 → 그 단추가 눌림", hits == [1], hits)
check("단추 풍선 도움말에 키 표시", b.toolTip().endswith("(Ctrl+Alt+H)"), b.toolTip())
w.add_feature("pad"); w.add_feature("hole"); QTest.qWait(100)
# Delete 로 고른 작업 지우기
w.add_feature("pad"); w.add_feature("hole"); QTest.qWait(50)
fid = w.doc["parts"][0]["features"][-1]["id"]
it = None
for i in range(w.tree.topLevelItemCount()):
    stack = [w.tree.topLevelItem(i)]
    while stack:
        x = stack.pop(); d = x.data(0, Qt.UserRole)
        if d and d[0] == "feat" and d[2] == fid:
            it = x
        stack += [x.child(j) for j in range(x.childCount())]
check("트리에서 작업 찾음", it is not None)
if it is not None:
    w.tree.setCurrentItem(it)
    le = QLineEdit(w); le.show(); le.setFocus(); QTest.qWait(30)
    check("글 입력 중이면 Delete 가 작업을 안 지움", S.delete_selected(w) is False and any(f["id"] == fid for f in w.doc["parts"][0]["features"]))
    le.deleteLater(); w.tree.setFocus(); QTest.qWait(30)
    check("Delete → 고른 작업 지워짐 · 되돌리기로 살아남", S.delete_selected(w) and not any(f["id"] == fid for f in w.doc["parts"][0]["features"]))
    w.undo(); QTest.qWait(50)
    check("Ctrl+Z 로 되살아남", any(f["id"] == fid for f in w.doc["parts"][0]["features"]))
# 옵션 창 단축키 표에 새 동작이 나오고, 저장한 키가 다시 켤 때 걸림
dlg = O.OptionsDialog(w) if hasattr(O, "OptionsDialog") else None
if dlg is not None:
    check("옵션 단축키 표에 새 동작(pad_sk · tree_toggle)", "pad_sk" in dlg.sc_keys and "tree_toggle" in dlg.sc_keys, len(dlg.sc_keys))
w.settings.setValue("opt/sc/pad_sk", "Ctrl+Alt+P")
w2 = H.Hutia(); w2.testing = True; w2.settings = w.settings; S.install(w2); S.load_saved(w2)
check("저장한 키(패드 Ctrl+Alt+P)가 새 창에서 걸림", w2.acts["pad_sk"].shortcut().toString() == "Ctrl+Alt+P")
rows = S.show_list(w)
check("단축키 목록 창: 걸린 키 다 나옴", len(rows) == len([a for a in w.acts.values() if not a.shortcut().isEmpty()]) and len(rows) >= 15, len(rows))
check("보기 메뉴에 「단축키 목록…」", any(a is w.acts["sc_list"] for a in w.menus["view"].actions()))
print(f"\n{sum(ok)}/{len(ok)} 통과")
sys.exit(0 if all(ok) else 1)
