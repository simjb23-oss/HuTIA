# 파라미터 표 범위 검사 화면 시험(김일 2026-12-11) — 원액기 세트 문서에서 표에 투입구 120 을 넣고 [확인] → 되돌림
#   python uitest_param_range.py   — src 에서(hutia_param_range 를 두고, hutia_app 에 install_class 줄을 넣었거나 이 시험이 직접 붙임)
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
import hutia_app as H, hutia_model as M, hutia_library as L
import hutia_param_range as PR
PR.install_class(H.Hutia); PR.install_class(H.Hutia)
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)


w = H.Hutia(); w.resize(1400, 900); w.show(); w.testing = True; QTest.qWait(300)
check("파라미터 표에 범위 검사가 붙음(클래스)", getattr(H.Hutia, "_range_ui", False))
names = [w.lib_panel.list_w.item(i).text() for i in range(w.lib_panel.list_w.count())]
w.lib_panel.preview_async = False
w.lib_panel.list_w.setCurrentRow(names.index("원액기 세트")); QTest.qWait(50); w.lib_panel.insert(); QTest.qWait(200)


def edit_to(val):
    def go():
        d, tb, rows = w._param_dialog
        i = next(k for k, r in enumerate(rows) if r["name"] == "feed_d")
        tb.item(i, 1).setText(str(val)); QTest.qWait(30); d.accept()
    QTimer.singleShot(200, go)
    w.edit_params(); QTest.qWait(100)


edit_to(120)
env = M.eval_params(w.doc)[0]
check("표에 투입구 120 → [확인] 해도 45 로 되돌림 · 상태줄 안내", env["feed_d"] == 45 and "범위 밖" in w.statusBar().currentMessage(), (env["feed_d"], w.statusBar().currentMessage()))
edit_to(60)
check("표에 투입구 60 → 그대로 들어감", M.eval_params(w.doc)[0]["feed_d"] == 60)
print(f"{sum(ok)}/{len(ok)}")
sys.exit(0 if all(ok) else 1)
