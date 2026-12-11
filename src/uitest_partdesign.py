# 앱 안 파트 디자인 작업대(hutia_partdesign_ui) 연결 시험(김호철 2026-12-11) — 앱을 켜면 붙는 것들(단추 · 구배 분석 · 트리 메뉴)과
# 값 창을 열고 [취소]하면 3D · 문서가 원래대로인지(미리 보기가 남지 않는지) 단추마다 본다. 기능 하나하나는 uitest_pd_ui 가 본다. 실제 화면으로.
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
from PySide6.QtWidgets import QToolButton
import hutia_partdesign_ui as PDU

bench = getattr(w, "pd_bench", None)
check("앱을 켜면 파트 디자인 작업대가 붙어 있음(두 번 붙지 않음)", bench is not None and PDU.attach(w) is bench)
page = w.tabs.widget(w.wb_keys.index("wb_part"))
names = {b.objectName() for b in page.findChildren(QToolButton)}
check("부품 설계 탭: 포켓 · 그루브 · 구배 분석 단추", {"pd_pocket", "pd_groove", "pd_draft_map"} <= names, sorted(n for n in names if n.startswith("pd_")))
check("트리 오른쪽 단추가 작업대 메뉴로", w.tree.contextMenuPolicy() == Qt.CustomContextMenu)
w.file_new(); w.add_feature("pad", profile="rect"); QTest.qWait(300)
w.tabs.setCurrentIndex(w.wb_keys.index("wb_part")); QTest.qWait(100)
v0 = w.built[0][0].val().Volume(); n0 = len(w.doc["parts"][0]["features"])
bad = []
for key, b in bench.buttons.items():
    b.click(); QTest.qWait(PDU.PREVIEW_MS + 300); app.processEvents()
    d = bench.dialog
    if d is None or not d.isVisible():
        bad.append(f"{key}: 창 안 뜸"); continue
    d.reject(); QTest.qWait(200); app.processEvents()
    v = w.built[0][0].val().Volume() if w.built[0][0] is not None else None
    if len(w.doc["parts"][0]["features"]) != n0 or v is None or abs(v - v0) > 1e-6:
        bad.append(f"{key}: 취소 뒤 남음(작업 {len(w.doc['parts'][0]['features'])} · 부피 {v})")
check(f"단추 {len(bench.buttons)}개: 값 창 열고 [취소] → 문서 · 3D 그대로", not bad and len(bench.buttons) >= 6, bad)
bench.buttons["pocket"].click(); QTest.qWait(200); d = bench.dialog
d.widgets["w"][0].setText("20"); d.widgets["h"][0].setText("10"); d.widgets["depth"][0].setText("5"); d.widgets["z"][0].setText("15")
QTest.qWait(PDU.PREVIEW_MS + 300); app.processEvents()
check("포켓 미리 보기 → 3D 부피가 줄어 보임", abs(w.built[0][0].val().Volume() - (v0 - 1000)) < 1, w.built[0][0].val().Volume())
d.reject(); QTest.qWait(300)
check("미리 보기 뒤 [취소] → 원래 부피 · 작업 수 그대로", abs(w.built[0][0].val().Volume() - v0) < 1e-6 and len(w.doc["parts"][0]["features"]) == n0)
finish(w, "uitest_partdesign.png")
