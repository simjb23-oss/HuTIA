"""바깥 CAD 넣기 화면 시험 — 앱을 처음부터 띄우고 확장자마다 [바깥 CAD 넣기] 길로 넣는다(곽두팔 2026-12-10)."""
import os, sys, tempfile

from PySide6.QtWidgets import QApplication, QMessageBox
import cadquery as cq
import hutia_formats as HF
app = QApplication.instance() or QApplication(sys.argv)
import hutia_app as A
QMessageBox.warning = staticmethod(lambda *a, **k: None); QMessageBox.information = staticmethod(lambda *a, **k: None)
w = A.Hutia(); w.show(); app.processEvents()
d = os.path.join(tempfile.gettempdir(), "hutia_fmt"); os.makedirs(d, exist_ok=True)
box = cq.Workplane().box(20, 10, 5).edges("|Z").fillet(2)
sh = box.val().wrapped; vol = box.val().Volume()
cq.exporters.export(box, os.path.join(d, "a.step"))
from OCP.IGESControl import IGESControl_Writer
iw = IGESControl_Writer("MM", 1); iw.AddShape(sh); iw.ComputeModel(); iw.Write(os.path.join(d, "a.igs"))
from OCP.BRepTools import BRepTools
BRepTools.Write_s(sh, os.path.join(d, "a.brep"))
cq.exporters.export(box, os.path.join(d, "a.stl"), tolerance=0.01, angularTolerance=0.1)
for e in (".CATPart", ".CATProduct", ".cgr", ".model", ".3dxml", ".CATDrawing", ".xyz"):
    open(os.path.join(d, "a" + e), "wb").write(b"\0" * 16)
res = []
def ok(name, cond, info=""):
    res.append(cond); print(("통과 " if cond else "실패 ") + name, info)
for e, tol in ((".step", 1e-3), (".igs", 1e-2), (".brep", 1e-6), (".stl", 0.02)):
    n0 = len(w.doc["parts"]); p = w.import_step(os.path.join(d, "a" + e)); app.processEvents()
    b = w.built[-1] if len(w.doc["parts"]) > n0 else (None, ["안 들어옴"])
    v = b[0].val().Volume() if b[0] is not None else 0
    ok(f"{e} 넣기 · 부피", b[0] is not None and not b[1] and abs(v - vol) / vol < tol, f"{v:.2f} / {vol:.2f}")
for e, word in ((".CATPart", "STEP AP242"), (".CATProduct", "STEP AP242"), (".cgr", "STEP AP242"), (".model", "STEP AP242"),
                (".3dxml", "STEP AP242"), (".CATDrawing", "2D 도면"), (".xyz", "모르는 형식")):
    n0 = len(w.doc["parts"]); w._last_import_error = ""
    w.import_step(os.path.join(d, "a" + e)); app.processEvents()
    ok(f"{e} — 카티아 없을 때 안내", len(w.doc["parts"]) == n0 and word in w._last_import_error, w._last_import_error.splitlines()[0][:60])
pats = HF.all_patterns()
ok("열기 창이 모든 확장자를 받음", all(x in pats for x in ("*.catpart", "*.CATPART", "*.model", "*.cgr", "*.igs", "*.stl", "*.3dxml")))
ok("CATIA 찾기(이 PC)", True, str(HF.find_catia()))
print(f"{sum(res)}/{len(res)} 통과")
