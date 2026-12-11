# hutia_affinity 화면 시험 (박철중 2026-12-11) — 실제 창. python uitest_affinity.py
import os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.environ.get("HUTIA_SRC", r"C:\hutia_run\hu-cad\src")
sys.path[:0] = [HERE, SRC]
import faulthandler; faulthandler.dump_traceback_later(170, exit=True)
from PySide6.QtWidgets import QApplication, QMessageBox, QDialog
for _n in ("information", "warning", "critical", "question"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Ok))
import cadquery as cq
import hutia_model as M, hutia_app as H
import hutia_affinity as A

ok = 0; bad = []


def check(name, cond):
    global ok
    if cond:
        ok += 1
    else:
        bad.append(name)
    print(("통과 " if cond else "실패 ") + name, flush=True)


app = QApplication(sys.argv)
w = H.Hutia(); w.resize(1400, 900); w.show(); w.testing = True; app.processEvents()
A.install(w)
check("파트 디자인 탭에 단추 3개(배율 · 비례 · 수축 보정)", set(getattr(w, "aff_btns", {})) == {"scaling", "affinity", "shrink"})
m = w.menus.get("insert_more")
check("삽입 메뉴에도 3개", m is None or sum(a.text() in ("배율", "비례", "수축 보정") for a in m.actions()) == 3)

stp = os.path.join(tempfile.mkdtemp(prefix="aff_ui_"), "b.step")
cq.exporters.export(cq.Workplane().box(40, 20, 10, centered=(False, False, False)), stp)
d = M.new_doc(); p = d["parts"][0]; p["material"] = "PP"
p["features"].append({"id": "f1", "type": "step", "name": "몸", "params": {"path": stp}, "op": "union", "suppressed": False})
w.doc = d; w.cur_part = 0; w.rebuild_all(); app.processEvents()

# 단추 누르기 — 창(대화 상자)이 뜨면 값을 그대로 받아들인다
def accept_dialogs():
    for dl in app.topLevelWidgets():
        if isinstance(dl, QDialog) and dl.isVisible():
            dl.accept()
from PySide6.QtCore import QTimer
QTimer.singleShot(300, accept_dialogs)
w.aff_btns["shrink"].click()
for _ in range(10):
    app.processEvents()
QTimer.singleShot(0, accept_dialogs); app.processEvents()
fs = [f for f in w.doc["parts"][0]["features"] if f["type"] == "shrink"]
check("[수축 보정] 단추 → 트리에 피처 하나", len(fs) == 1)
w.rebuild_all(); app.processEvents(); w.rw.Render()
s = w.built[0][0]; b = s.val().BoundingBox()
check(f"PP 1.5% 로 커짐 40 → {b.xlen:.2f}", abs(b.xlen - 40.6) < 1e-3 and abs(b.zlen - 10.15) < 1e-3)
check("오류 없음", not w.built[0][1] and "오류" not in w.statusBar().currentMessage())

fs[0]["params"].update({"pct": "0", "pct_x": "2"})
w.rebuild_all(); app.processEvents()
b = w.built[0][0].val().BoundingBox()
check("값 고치면 다시 만들어짐(x 만 2%)", abs(b.xlen - 40.8) < 1e-3 and abs(b.ylen - 20) < 1e-3)

QTimer.singleShot(300, accept_dialogs)
w.aff_btns["affinity"].click()
for _ in range(10):
    app.processEvents()
fa = [f for f in w.doc["parts"][0]["features"] if f["type"] == "affinity"]
check("[비례] 단추 → 피처", len(fa) == 1)
if fa:
    fa[0]["params"].update({"x": 1.0, "y": 2.0, "z": 1.0})
    w.rebuild_all(); app.processEvents(); w.rw.Render()
    b = w.built[0][0].val().BoundingBox()
    check("비례 y 2배 → 화면 다시 그림 · 크기 맞음", abs(b.ylen - 40) < 1e-3 and not w.built[0][1])

print(f"\nuitest_affinity {ok}/{ok + len(bad)}" + (" 실패: " + ", ".join(bad) if bad else ""), flush=True)
os._exit(1 if bad else 0)
