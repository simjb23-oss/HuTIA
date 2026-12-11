# 큰 조립 열기 시간 재기(박철중 2026-12-11): python src/bench_asm_open.py <문서.hutia> — 앱을 띄워 load · rebuild_all · 다시 그리기 시간
import sys, os, time, cProfile, pstats, io
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QMessageBox
import faulthandler; faulthandler.dump_traceback_later(100, exit=True)
for _n in ("information", "warning", "critical", "question"): setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Ok))
import hutia_model as M, hutia_app as H
fn = sys.argv[1]
app = QApplication(sys.argv); w = H.Hutia(); w.resize(1400, 900); w.show(); w.testing = True; app.processEvents(); print("창 뜸", flush=True)
pr = cProfile.Profile(); pr.enable()
t = time.time(); w.doc = M.load(fn); t1 = time.time(); w.rebuild_all(); t2 = time.time(); w.refresh_view(); app.processEvents(); w.rw.Render(); t3 = time.time()
pr.disable()
print("캐시 붙음", getattr(w, "_dispcache_on", False), M.placed.__name__); print(f"load {t1-t:.2f} · rebuild_all {t2-t1:.2f} · refresh_view+그리기 {t3-t2:.2f} · 합 {t3-t:.2f}")
s = io.StringIO(); pstats.Stats(pr, stream=s).sort_stats("cumulative").print_stats(35); print(s.getvalue()[:6000])
t = time.time(); w.refresh_view(); app.processEvents(); w.rw.Render(); print(f"refresh_view 다시 {time.time()-t:.2f}")
