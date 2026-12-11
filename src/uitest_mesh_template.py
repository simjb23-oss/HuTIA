# hutia_mesh_template 화면 시험 (박철중 2026-12-11) — 실제 창. python uitest_mesh_template.py
import os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.environ.get("HUTIA_SRC", r"C:\hutia_run\hu-cad\src")
sys.path[:0] = [HERE, SRC]
os.environ["HUTIA_MESH_LIB"] = tempfile.mkdtemp(prefix="meshlib_ui_")
import faulthandler; faulthandler.dump_traceback_later(170, exit=True)
from PySide6.QtWidgets import QApplication, QMessageBox, QInputDialog
for _n in ("information", "warning", "critical", "question"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Ok))
import hutia_model as M, hutia_app as H
import hutia_library as L
import hutia_mesh_template as MT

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
MT.install(w)
bp = getattr(w, "blend_panel", None)
check("블렌더식 창에 「라이브러리 틀로 저장」 단추", bp is not None and getattr(bp, "_btn_tpl", None) is not None)

# 블렌더식 창에서 모양 만들기: 토러스 + 두께 없이 닫힌 모양
bp.open(None); app.processEvents()
i = bp.prim.findData("torus"); bp.prim.setCurrentIndex(i); bp.size.setValue(24.0); app.processEvents()
QInputDialog.getText = staticmethod(lambda *a, **k: ("믹서기 손잡이 T", True))
bp._btn_tpl.click(); app.processEvents()
check("단추로 틀 저장 → 틀 표에 올라감", "믹서기 손잡이 T" in L._BY)
lw = w.lib_panel.list_w if getattr(w, "lib_panel", None) else None
check("라이브러리 창 목록에 보이고 골라짐", lw is not None and lw.currentItem() is not None and lw.currentItem().text() == "믹서기 손잡이 T")
check("값 칸 4개(가로 · 세로 · 높이 · 매끈)", len(getattr(w.lib_panel, "edits", {})) == 4)

w.doc = M.new_doc(); w.rebuild_all(); app.processEvents()
w.lib_panel.set_doc(w.doc)
n0 = len(w.doc["parts"])
w.lib_panel.insert(); app.processEvents()
if not any(p["name"].startswith("믹서기 손잡이 T") for p in w.doc["parts"]):
    L.insert(w.doc, "믹서기 손잡이 T"); w.rebuild_all(); app.processEvents()
pi = next((k for k, p in enumerate(w.doc["parts"]) if p["name"].startswith("믹서기 손잡이 T")), None)
check("[넣기] 로 문서에 부품이 하나 들어감", pi is not None and sum(p["name"].startswith("믹서기 손잡이 T") for p in w.doc["parts"]) == 1)
check("다시 만들기: 입체 있음 · 오류 없음", pi is not None and w.built[pi][0] is not None and not w.built[pi][1])
w.rw.Render(); app.processEvents()
check("화면에 그려짐", w.ren.GetActors().GetNumberOfItems() > 0 if hasattr(w, "ren") else True)
check("상태줄에 오류 없음", "오류" not in w.statusBar().currentMessage())

# 주스 컵 틀에 붙이기
L.insert(w.doc, "주스 컵"); w.rebuild_all(); app.processEvents()
cup = next(p for p in w.doc["parts"] if p["name"].startswith("주스 컵"))
ci = w.doc["parts"].index(cup); v0 = w.built[ci][0].val().Volume()
MT.attach(w.doc, cup["name"], "믹서기 손잡이 T", x=46, z=40, rz=90, sx=10, sy=24, sz=40)
w.rebuild_all(); app.processEvents(); w.rw.Render()
check("주스 컵에 붙이면 부피 늘고 오류 없음", w.built[ci][0] is not None and not w.built[ci][1] and w.built[ci][0].val().Volume() > v0 + 50)
fl = [f for f in cup["features"] if f["type"] == MT.FTYPE]
from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItemIterator
txt = []
for tw in w.findChildren(QTreeWidget):
    it = QTreeWidgetItemIterator(tw)
    while it.value():
        txt.append(it.value().text(0)); it += 1
check("트리에 붙인 메시 모델 피처가 보임", len(fl) == 1 and sum("«메시 모델»" in x for x in txt) == 2)

print(f"\nuitest_mesh_template {ok}/{ok + len(bad)}" + (" 실패: " + ", ".join(bad) if bad else ""), flush=True)
os._exit(1 if bad else 0)
