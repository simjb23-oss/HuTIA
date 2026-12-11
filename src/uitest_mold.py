# 앱 안 금형 점검 패널(hutia_mold_ui.MoldPanel) 연결 시험(김호철 2026-12-11) — 오른쪽 「금형 점검」 도크에서 구배 분석 → 앱이 지금 부품 면을 색칠 → 색 지우기 → 코어 · 캐비티 STEP.
# selftest_mold_ui 는 패널만 따로 본다. 여기서는 앱의 3D 면 actor 가 실제로 칠해지고 지워지는지를 본다. 실제 화면으로.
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
import tempfile, glob


def painted():
    acts = [a for a, info in w.pick_index.items() if info[0] == w.cur_part and info[1] == "face"]
    return acts, sum(1 for a in acts if a.GetMapper().GetScalarVisibility())


mp = w.mold_panel
check("오른쪽에 금형 점검 도크", mp is not None and getattr(w, "dock_mold", None) is not None)
w.file_new(); w.add_feature("pad", profile="rect"); QTest.qWait(300)   # 50 × 30 × 20 상자 — 옆벽 4개는 구배 0
w.dock_mold.show(); w.dock_mold.raise_(); app.processEvents()
mp.b_run.click(); QTest.qWait(300)
acts, n = painted()
check("[구배 분석] → 지금 부품 면 actor 가 색칠됨", acts and n == len(acts), (len(acts), n))
iss = [mp.list.item(i).text() for i in range(mp.list.count())]
check("문제 목록: 구배 부족 옆벽 4개", sum(t.startswith("구배") for t in iss) == 4, iss)
check("요약에 캐비티 · 코어 넓이", "캐비티" in mp.summary.text() and "코어" in mp.summary.text())
w.save_window_shot(os.path.join(OUT, "uitest_mold_painted.png"))
mp.b_clear.click(); QTest.qWait(300)
acts, n = painted()
check("[색 지우기] → 원래 색", acts and n == 0, n)
tmp = tempfile.mkdtemp(prefix="hutia_mold_ui_")
mp.export(folder=tmp)
got = [os.path.basename(p).lower() for p in glob.glob(os.path.join(tmp, "*"))]
check("코어 · 캐비티 STEP 내보내기", sum(g.endswith((".step", ".stp")) for g in got) >= 2, got)
# 알림만(실패로 세지 않음): 문제 목록을 누르면 앱이 그 면을 고르나
mp.b_run.click(); QTest.qWait(200)
if mp.list.count():
    w.sel_items = []; mp.list.itemClicked.emit(mp.list.item(0)); app.processEvents()
    print("알림 문제 목록 누르기 → 앱 면 고르기:", "됨" if w.sel_items else "안 됨(hutia_app 이 MoldPanel.faceClicked 를 잇지 않음)", flush=True)
finish(w, "uitest_mold.png")
