# 앱 안 부품 라이브러리(hutia_library_ui.LibraryPanel) 연결 시험(김호철 2026-12-11) — 왼쪽 도크에서 틀을 골라 미리 보기 · [넣기] → 앱이 새 부품으로 옮겨 3D 를 만들고, 앱 되돌리기로 빠지나.
# selftest_library 는 넣기 계산만 본다. 여기서는 앱 신호(inserting → 되돌리기 칸, inserted → 다시 만들기)를 본다. 실제 화면으로.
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
import hutia_library as L

lp = w.lib_panel
check("왼쪽 도크에 부품 라이브러리 · 틀 목록이 다 보임", lp is not None and lp.list_w.count() == len(L.list()) and lp.list_w.count() > 0)
w.file_new(); QTest.qWait(200)
check("새 문서로 바꾸면 패널도 새 문서", lp.doc is w.doc)
lp.preview_async = False
w.add_feature("pad", profile="rect"); QTest.qWait(200)   # 빈 부품 하나뿐이면 넣기가 그 자리를 쓰므로 상자를 먼저
n0 = len(w.doc["parts"]); u0 = len(w.undo_stack)
name = None
for i in range(lp.list_w.count()):      # 세트(착즙기 맞춤)가 아닌 낱개 틀부터
    if lp.list_w.item(i).text() not in L.FIT:
        name = lp.list_w.item(i).text(); lp.list_w.setCurrentRow(i); break
app.processEvents()
check("틀 고르면 값 칸", name is not None and lp.cur is not None and lp.form.rowCount() > 0, name)
lp.pv_btn.click(); QTest.qWait(300); app.processEvents()
pm = lp.pic.pixmap()
check("[미리 보기] → 선 그림", pm is not None and not pm.isNull(), lp.msg.text())
lp.ins_btn.click(); QTest.qWait(500)
added = len(w.doc["parts"]) - n0
cp = w.cur_part
check("[넣기] → 부품이 늘고 앱이 새 부품으로 옮김", added >= 1 and cp >= n0, (added, cp))
check("새 부품 3D 가 만들어짐(오류 없음)", cp < len(w.built) and w.built[cp][0] is not None and not w.built[cp][1],
      w.built[cp][1] if cp < len(w.built) else "없음")
check("넣기 전에 되돌리기 칸이 생김", len(w.undo_stack) == u0 + 1, (u0, len(w.undo_stack)))
check("상태 줄에 넣은 틀 이름", name in w.statusBar().currentMessage(), w.statusBar().currentMessage())
w.save_window_shot(os.path.join(OUT, "uitest_library_inserted.png"))
w.undo(); QTest.qWait(300)
check("앱 되돌리기 → 부품 수 원래대로 · 패널도 되돌린 문서를 봄", len(w.doc["parts"]) == n0 and lp.doc is w.doc, (len(w.doc["parts"]), n0))
w.file_new(); QTest.qWait(200); lp.list_w.setCurrentRow(lp.list_w.currentRow()); lp.ins_btn.click(); QTest.qWait(500)
check("빈 문서에 넣으면 빈 부품 자리를 씀(부품 1개 · 3D 있음)", len(w.doc["parts"]) == 1 and w.built[0][0] is not None and w.doc["parts"][0]["features"])
finish(w, "uitest_library.png")
