# hutia_asm_lite 화면 시험 (박철중 2026-12-11) — 실제 창을 띄운다. python uitest_asm_lite.py [조립.hutia]
#   문서를 안 주면 작은 조립(상자 2 + 곡면만 1)을 만들어 쓴다. H410: ...\HuromHub\박철중\asm\h410_asm.hutia
import os, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.environ.get("HUTIA_SRC", r"C:\hutia_run\hu-cad\src")
sys.path[:0] = [HERE, SRC]
import faulthandler; faulthandler.dump_traceback_later(170, exit=True)
from PySide6.QtWidgets import QApplication, QMessageBox
for _n in ("information", "warning", "critical", "question"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Ok))
import cadquery as cq
import hutia_model as M, hutia_app as H
import hutia_asm_lite as L

ok = 0; bad = []


def check(name, cond):
    global ok
    if cond:
        ok += 1
    else:
        bad.append(name)
    print(("통과 " if cond else "실패 ") + name, flush=True)


fn = sys.argv[1] if len(sys.argv) > 1 else None
if fn is None:
    tmp = tempfile.mkdtemp(prefix="asmlite_ui_")
    b, s = os.path.join(tmp, "box.step"), os.path.join(tmp, "shell.step")
    cq.exporters.export(cq.Workplane().box(20, 10, 5), b)
    cq.exporters.export(cq.Workplane(obj=cq.Workplane().rect(30, 30).extrude(10).val().Faces()[0]), s)
    d = M.new_doc() if hasattr(M, "new_doc") else {"format": 1, "units": "mm", "params": [], "mates": [], "parts": []}
    d["parts"] = []
    for nm, path, x, note in (("껍질", s, 0, "곡면만(고체 없음)"), ("상자", b, 0, None), ("상자2", b, 40, None)):
        p = M.new_part(nm); p["placement"]["x"] = x
        p["features"].append({"id": "f1", "type": "step", "name": "STEP", "params": {"path": path}, "op": "union", "suppressed": False})
        if note:
            p["shape_note"] = note
        d["parts"].append(p)
    fn = os.path.join(tmp, "asm.hutia"); M.save(d, fn)

app = QApplication(sys.argv)
w = H.Hutia(); w.resize(1400, 900); w.show(); w.testing = True; app.processEvents()
L.install(w)
check("보기 메뉴에 「껍질 부품 보이기」 단추", getattr(w, "_shell_action", None) is not None and w._shell_action in w.menus["view"].actions())

w.doc = M.load(fn); w.rebuild_all(); app.processEvents()      # 첫 열기(캐시 만들기)
t = time.time(); w.doc = M.load(fn); w.rebuild_all(); app.processEvents(); w.rw.Render(); dt = time.time() - t
shells = [p["name"] for p in w.doc["parts"] if L.is_shell(p)]
print(f"  열기 {dt:.2f}초 · 부품 {len(w.doc['parts'])} · 껍질 {shells}")
check("껍질 부품은 건너뜀", set(L.skipped(w.doc)) == set(shells) and len(shells) > 0)
check("고체 부품은 모두 만들어짐", all(b[0] is not None for p, b in zip(w.doc["parts"], w.built) if not L.is_shell(p)))
check("부품 수 == 만든 결과 수", len(w.built) == len(w.doc["parts"]))
check("화면에 그려짐(배우 있음)", w.ren.GetActors().GetNumberOfItems() > 0 if hasattr(w, "ren") else True)
check("상태줄에 오류 없음", "오류" not in w.statusBar().currentMessage())

w._shell_action.setChecked(True); app.processEvents()
check("단추 켜면 show_shells=True · 건너뜀 없음", w.doc.get("show_shells") is True and not L.skipped(w.doc))
w._shell_action.setChecked(False); app.processEvents()
check("단추 끄면 다시 건너뜀", set(L.skipped(w.doc)) == set(shells))

print(f"\nuitest_asm_lite {ok}/{ok + len(bad)}" + (" 실패: " + ", ".join(bad) if bad else ""), flush=True)
os._exit(1 if bad else 0)
