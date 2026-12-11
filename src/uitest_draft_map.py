# 앱 안 구배 색 지도(hutia_draft_map_ui.DraftDialog) 연결 시험(김호철 2026-12-11) — 부품 설계 탭 [구배 분석] → 떠 있는 창 · 3D 색칠
# → 값 바꿔 다시 칠하기 → 다시 만들어도 따라 칠함 → PNG → 닫으면 원래 색. 실제 화면으로.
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
import tempfile
from PySide6.QtWidgets import QToolButton


def painted():
    acts = [a for a, info in w.pick_index.items() if info[0] == w.cur_part and info[1] == "face"]
    return acts, sum(1 for a in acts if a.GetMapper().GetScalarVisibility())


w.file_new(); w.add_feature("pad", profile="rect"); QTest.qWait(300)
w.tabs.setCurrentIndex(w.wb_keys.index("wb_part")); QTest.qWait(100)
page = w.tabs.widget(w.wb_keys.index("wb_part"))
b = page.findChild(QToolButton, "pd_draft_map")
check("부품 설계 탭에 [구배 분석] 단추(숨김 아님)", b is not None and not b.isHidden())
b.click(); QTest.qWait(500)
dlg = w.pd_bench.draft_ui.dialog
check("누르면 떠 있는 창 · 결과 띠 표", dlg is not None and dlg.isVisible() and dlg.res is not None and dlg.table.rowCount() > 0)
acts, n = painted()
check("3D 부품이 색 지도로 칠해짐", acts and n == len(acts), (len(acts), n))
dlg.mind.setValue(3.0); dlg.b_run.click(); QTest.qWait(300)
check("최소 구배 바꿔 [다시 칠하기] → 결과 있음", dlg.res is not None and dlg.info.text() != "", dlg.info.text())
w.rebuild_all(); QTest.qWait(300)
acts, n = painted()
check("다시 만들어도 창이 떠 있으면 다시 칠함", acts and n == len(acts), (len(acts), n))
png = os.path.join(tempfile.mkdtemp(prefix="hutia_dmap_"), "draft_map.png")
r = dlg.save_png(png)
check("PNG 저장", os.path.isfile(png) and os.path.getsize(png) > 1000, r)
w.save_window_shot(os.path.join(OUT, "uitest_draft_map_open.png"))
dlg.close(); QTest.qWait(300)
acts, n = painted()
check("창을 닫으면 원래 색", acts and n == 0, n)
w.file_new(); QTest.qWait(200)
w.pd_bench.draft_ui.open(); QTest.qWait(200)
dd = w.pd_bench.draft_ui.dialog
check("입체가 없으면 창 대신 알림", dd is None or not dd.isVisible())
finish(w, "uitest_draft_map.png")
