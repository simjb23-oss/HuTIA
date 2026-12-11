# 겹친 패널 탭 이름 안 잘림 화면 시험(박철중 2026-12-11) — python uitest_tabfix.py
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QTabBar, QDockWidget
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
import hutia_app as H
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)


w = H.Hutia(); w.resize(1440, 900); w.show(); w.testing = True; QTest.qWait(400)


def bars():
    return [tb for tb in w.findChildren(QTabBar) if tb.parent() is w and tb is not w.tabs.tabBar()]


def elided():
    return [(tb.tabText(k), tb.elideMode()) for tb in bars() if tb.isVisible() for k in range(tb.count()) if tb.elideMode() != Qt.ElideNone]


check("앱이 뜰 때 겹친 패널 탭 막대는 줄임 꺼짐", bars() and not elided(), f"막대 {len(bars())} · 줄임 {elided()[:3]}")
# 곡면 패널을 열지 않고 조립 탭으로 → 새로 겹치는 패널
w.tabs.setCurrentIndex(w.wb_keys.index("wb_asm")); QTest.qWait(300)
d = QDockWidget("새 패널 이름이 긴 시험 패널"); w.addDockWidget(Qt.RightDockWidgetArea, d); w.tabifyDockWidget(w.dock_prop, d); d.show(); QTest.qWait(200)
d2 = QDockWidget("왼쪽 새 패널"); w.addDockWidget(Qt.LeftDockWidgetArea, d2); w.tabifyDockWidget(w.dock_tree, d2); d2.show(); QTest.qWait(200)
check("나중에 겹친 패널의 탭 막대도 줄임 꺼짐(곡면 패널 안 열고)", not elided(), f"{elided()[:3]}")
tb = next((tb for tb in bars() if any(tb.tabText(k) == d.windowTitle() for k in range(tb.count()))), None)
k = next(k for k in range(tb.count()) if tb.tabText(k) == d.windowTitle()) if tb else -1
need = tb.fontMetrics().horizontalAdvance(d.windowTitle()) if tb else 0
check("긴 탭 이름 칸 너비 ≥ 글자 너비", tb is not None and tb.tabRect(k).width() >= need, f"칸 {tb.tabRect(k).width() if tb else '-'} · 글자 {need}")
# dock_fit 기준(2026-12-11 크리스티나): 화살표 대신 탭 줄이 창 폭 안에 들고, 보이는 (짧은) 이름이 잘리지 않음
for i in range(8):
    d3 = QDockWidget(f"덧붙인 시험 패널 {i}"); w.addDockWidget(Qt.RightDockWidgetArea, d3); w.tabifyDockWidget(w.dock_prop, d3); d3.show()
QTest.qWait(800)
vis = [t for t in bars() if t.isVisible()]
wide = [(t.count(), t.width(), w.width()) for t in vis if t.mapTo(w, t.rect().topRight()).x() > w.width() or sum(t.tabRect(k).width() for k in range(t.count())) > w.width()]
cut = [(t.tabText(k), t.tabRect(k).width(), t.fontMetrics().horizontalAdvance(t.tabText(k))) for t in vis for k in range(t.count())
       if t.tabRect(k).width() < t.fontMetrics().horizontalAdvance(t.tabText(k))]
check("탭 줄이 창 폭 안에 들고, 짧은 이름이 잘리지 않음", vis and not wide and not cut, f"막대 {len(vis)} · 넘침 {wide[:2]} · 잘림 {cut[:3]}")
print(f"\nuitest_tabfix {sum(ok)}/{len(ok)}")
sys.exit(0 if all(ok) else 1)
