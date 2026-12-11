"""구멍 표 메뉴 시험 — 앱을 띄워 데모 부품으로 네 방식 도면을 저장(곽두팔 2026-12-11)."""
import os, sys, tempfile, time
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication.instance() or QApplication(sys.argv)
import hutia_app as A, hutia_drawing_dims_ui as U
QMessageBox.warning = staticmethod(lambda *a, **k: None); QMessageBox.information = staticmethod(lambda *a, **k: None)
res = []
def ok(n, c, i=""):
    res.append(c); print(("통과 " if c else "실패 ") + n, i)
t0 = time.time(); w = A.Hutia(); w.show(); app.processEvents()
ok("메뉴 붙음", w._dims_menu is not None and len(w._dims_menu.actions()) == 4, [a.text() for a in w._dims_menu.actions()])
w.load_demo(); app.processEvents()
d = tempfile.mkdtemp(prefix="hutia_dimsui_")
for _, mode in U.MODES:
    for ext in (("pdf", "png", "dxf") if mode == "ordinate" else ("png",)):
        p = os.path.join(d, f"{mode or 'table'}.{ext}")
        t1 = time.time(); sh = U.export(w, mode, path=p)
        ok(f"{mode or '표만'} {ext}", sh is not None and os.path.getsize(p) > 1000,
           f"구멍 {len(sh.meta['hole_table']['rows'])}개" if sh is not None and sh.meta.get("hole_table") else "")
        print("   ", f"{time.time() - t1:.1f}s")
sh = U.export(w, "ordinate", hole_origin="center", path=os.path.join(d, "c.png"))
ok("가운데 기준", sh is not None)
print(f"\n{sum(res)}/{len(res)} 통과 · {time.time() - t0:.1f}s · {d}")
os._exit(0 if all(res) else 1)
