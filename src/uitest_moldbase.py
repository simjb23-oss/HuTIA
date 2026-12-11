"""금형 베이스 · 밀핀 화면 시험(주철민 2026-12-11) — 실제 창. 금형 점검 창 단추 → 문서에 금형 부품들 · STEP · 보고서 · 되돌리기.
돌리기: engine/venv/Scripts/python.exe -I -X utf8 uitest_moldbase.py [hu-cad/src]"""
import os, shutil, sys, tempfile, time
SRC = sys.argv[1] if len(sys.argv) > 1 else r"C:\hutia_run\hu-cad\src"
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), SRC]
os.chdir(SRC)
TMP = tempfile.mkdtemp(prefix="uitest_moldbase_"); os.environ["TEMP"] = TMP
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication.instance() or QApplication(sys.argv)
import hutia_app as A
import hutia_model as M
import hutia_moldbase as MB
msgs = []
QMessageBox.warning = staticmethod(lambda *a, **k: msgs.append(("warn", a[2] if len(a) > 2 else "")))
QMessageBox.information = staticmethod(lambda *a, **k: msgs.append(("info", a[2] if len(a) > 2 else "")))
res = []
def ok(name, cond, info=""):
    res.append(bool(cond)); print(("통과 " if cond else "실패 ") + name, info, flush=True)
t0 = time.time()
w = A.Hutia(); w.testing = True; w.show(); app.processEvents()
MB.install(w)
mp = w.mold_panel
ok("금형 점검 창이 있음", mp is not None)
lay = mp.layout()
ok("[코어 · 캐비티 STEP 내보내기] 바로 아래 [금형 베이스 · 밀핀 …]", lay.indexOf(w.mold_base_btn) == lay.indexOf(mp.b_export) + 1, w.mold_base_btn.text())
ok("편집 메뉴 「금형 베이스 · 밀핀…」", "mold_base" in w.acts)

# 뒤집힌 쟁반 부품(80×60×25, 벽 10) 을 돌출 두 번으로
w.file_new(); app.processEvents(); p = w.doc["parts"][0]
M.new_feature(p, "pad", profile="rect", w=80.0, h=60.0, depth=25.0)
f = M.new_feature(p, "pad", profile="rect", w=60.0, h=40.0, depth=22.0); f["op"] = "cut"
w.rebuild_all(); app.processEvents()
ok("쟁반 부품 만들어짐", not w.built[0][1] and abs(w.built[0][0].val().Volume() - (80 * 60 * 25 - 60 * 40 * 22)) < 1)
n0, u0 = len(w.doc["parts"]), len(w.undo_stack)
w.cur_part = 0
w.mold_base_btn.click(); app.processEvents()
names = [q["name"] for q in w.doc["parts"][n0:]]
ok("금형 부품들이 문서에 들어옴", len(names) >= 14 and all(n.startswith("금형/") for n in names), names[:4])
ok("판 · 인서트 · 밀핀 이름", {"금형/A판(캐비티)", "금형/B판(코어)", "금형/코어 인서트", "금형/하고정판"} <= set(names) and any(n.startswith("금형/밀핀") for n in names))
errs = {i: w.built[i][1] for i in range(n0, len(w.doc["parts"])) if w.built[i][1]}
ok("넣은 부품이 모두 오류 없이 읽힘", not errs and all(w.built[i][0] is not None for i in range(n0, len(w.doc["parts"]))), errs)
ok("안내 창: 판 크기 · 밀핀 개수", msgs and msgs[-1][0] == "info" and "밀핀" in msgs[-1][1], msgs[-1:])
folder = os.path.join(TMP, "hutia_moldbase", p["name"])
ok("STEP · 보고서 파일", os.path.exists(os.path.join(folder, "금형베이스.md")) and len([x for x in os.listdir(folder) if x.endswith(".step")]) == len(names))
ok("앱 되돌리기 한 칸", len(w.undo_stack) == u0 + 1)
# 코어 인서트가 부품과 안 겹침(같은 자리에 놓였는지)
ci = next(i for i in range(n0, len(w.doc["parts"])) if w.doc["parts"][i]["name"] == "금형/코어 인서트")
core = M.placed(w.doc["parts"][ci], w.built[ci][0]).val(); part = M.placed(p, w.built[0][0]).val()
ok("코어 인서트가 부품 자리에 맞물림(겹침 0)", core.intersect(part).Volume() < 1e-3 and core.BoundingBox().zmax > part.BoundingBox().zmin)
w.undo(); app.processEvents()
ok("되돌리기 → 금형 부품 없음", len(w.doc["parts"]) == n0)
# 입체 없는 새 문서 → 경고만
w.file_new(); app.processEvents(); n1 = len(w.doc["parts"]); msgs.clear()
w.mold_base_btn.click(); app.processEvents()
ok("입체 없으면 경고 · 부품 안 늘어남", len(w.doc["parts"]) == n1 and msgs and msgs[-1][0] == "warn", msgs)
w.close()
shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{sum(res)}/{len(res)} 통과 · {time.time() - t0:.1f}s")
sys.exit(0 if all(res) else 1)
