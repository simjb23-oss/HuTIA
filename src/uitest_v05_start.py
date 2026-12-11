# 시작 화면(예제 열기 · 새 부품 · 부품 라이브러리)과 라이브러리 도크 시험 — 창 하나만 찍는다
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QPushButton
from PySide6.QtCore import QTimer, QSettings
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
import hutia_app as H
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "v05", "start"); os.makedirs(OUT, exist_ok=True)
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []
def check(name, cond):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, flush=True)
w = H.Hutia(); w.resize(1440, 900); w.show(); QTest.qWait(300)
st = QSettings("HuTIA_test", "start")
check("라이브러리 도크 있음", w.lib_panel is not None)
for key in ("example", "new", "library"):
    d = H.StartDialog(w, st); d.show(); QTest.qWait(200)
    if key == "example": d.grab().save(os.path.join(OUT, "start_dialog.png"))
    b = d.findChild(QPushButton, "start_" + key); QTest.mouseClick(b, Qt.LeftButton); QTest.qWait(100)
    check(f"단추 {key} → choice", d.choice == key and d.result() == 1)
w.file_open(w.example_path()); QTest.qWait(300)
check("예제 열기: 4부품", len(w.doc["parts"]) == 4 and w.path)
check("예제 태그 리브", any(f.get("tag", {}).get("key") == "리브" for f in w.doc["parts"][0]["features"]))
w.file_new(); w.show_library(); QTest.qWait(300)
check("라이브러리 보임", w.dock_lib.isVisible())
n0 = len(w.doc["parts"]); r = w.lib_panel.insert(); QTest.qWait(3000); print("msg", w.lib_panel.msg.text(), w.lib_panel.cur and w.lib_panel.cur["name"])
check("라이브러리 넣기 → 드럼 들어옴", r and any(p["name"] in r["parts"] for p in w.doc["parts"]) and not any(b[1] for b in w.built))
check("라이브러리 doc 같음", w.lib_panel.doc is w.doc)
w.save_window_shot(os.path.join(OUT, "library_inserted.png"))
d = H.StartDialog(w, st); d.again.setChecked(False); d.reject()
check("시작할 때 보기 끔 저장", str(st.value("start/show")).lower() in ("false", "0"))
st.clear()
print(f"{sum(ok)}/{len(ok)} 통과"); sys.exit(0 if all(ok) else 1)
