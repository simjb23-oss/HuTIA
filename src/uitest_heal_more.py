"""곡면 힐링 단추 시험(김춘배 2026-12-11) — 실제 창. 틈 · 조각 난 STEP 곡면을 넣고 패널 [힐링 ✚] 단추로 고친다."""
import os, sys, time, tempfile
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication.instance() or QApplication(sys.argv)
import cadquery as cq
import hutia_app as A
import hutia_gsd_ui as GU
import hutia_heal_more as HM
QMessageBox.warning = staticmethod(lambda *a, **k: None); QMessageBox.information = staticmethod(lambda *a, **k: None)
res = []
def ok(name, cond, info=""):
    res.append(bool(cond)); print(("통과 " if cond else "실패 ") + name, info)
t0 = time.time()
# 깨진 곡면 STEP: 상자 면 6장 중 옆면 하나를 0.05mm 띄우고 윗면을 네 조각으로
box = cq.Workplane().box(40, 30, 20).val(); F = box.Faces()
top = max(F, key=lambda f: f.Center().z); side = max(F, key=lambda f: f.Center().x)
rest = [f for f in F if f is not top and f is not side]
q = [cq.Face.makeFromWires(cq.Workplane("XY", origin=(sx * 10, sy * 7.5, 10)).rect(20, 15).val()) for sx in (-1, 1) for sy in (-1, 1)]
path = os.path.join(tempfile.gettempdir(), "hutia_heal_broken.step")
cq.exporters.export(cq.Workplane().add(cq.Compound.makeCompound(rest + q + [side.translate(cq.Vector(0.05, 0, 0))])), path)

w = A.Hutia(); w.testing = True; w.show(); app.processEvents()
HM.install(w)
ok("패널 「고치기」에 [힐링 ✚] 단추", "heal2" in w.gsd_panel.btn and w.gsd_panel.btn["heal2"].text() == "힐링 ✚")
ok("고치기 메뉴 항목", HM.LABEL + "…" in w.gsd_tb_actions)
GU.show_panel(w)
o_imp = GU.add_op(w, "import", [], {"path": path}); app.processEvents()
s_imp = w.gsd_built[o_imp["id"]][0]
ok("깨진 곡면 넣기(면 9)", s_imp is not None and len(s_imp.Faces()) == 9, w.gsd_built[o_imp["id"]][1])
w.sel_items = []; w.gsd_sel = []
w.gsd_panel.btn["heal2"].click(); app.processEvents()
ok("고른 것 없이 누르면 안내만", len(GU._gsd(w)) == 1 and "힐링" in w.gsd_panel.report.text(), w.gsd_panel.report.text())
w.gsd_sel = [(o_imp["id"], "face", 0)]; w._heal_answer = {"tol": 0.1, "small_area": 1.0}
w.gsd_panel.btn["heal2"].click(); app.processEvents()
L = GU._gsd(w); o = L[-1]; s, msg = w.gsd_built[o["id"]]
ok("단추 → 트리 작업 「힐링(틈 · 작은 면).2」", o["op"] == "heal2" and o["name"].startswith(HM.LABEL), o["name"])
ok("한 입체(면 6) · 부피 ≈ 24000", s is not None and isinstance(s, cq.Solid) and len(s.Faces()) == 6 and abs(s.Volume() - 24000) < 80, msg)
ok("앞 곡면 넣기는 그대로(입력 보존)", w.gsd_built[o_imp["id"]][0] is not None)
# 트리 「고치기」로 값 바꾸기 → 다시 계산(같은 면 합치기 끄면 조각 남음)
w.gsd_panel.edit(o["id"], {"unify": False}); app.processEvents()
s2, msg2 = w.gsd_built[o["id"]]
ok("고치기(unify 끔) → 면 9 · 그래도 닫힘", s2 is not None and len(s2.Faces()) == 9 and "입체" in msg2, msg2)
# 작은 비스듬한 면 흡수(2026-12-11 곽두팔 msg_f4da6cb2): 0.3 모따기 STEP → [힐링 ✚] → 각진 상자
ch = cq.Workplane().box(40, 30, 20).edges(">Z and >X").chamfer(0.3).val()
p2 = os.path.join(tempfile.gettempdir(), "hutia_heal_chamfer.step"); cq.exporters.export(cq.Workplane().add(cq.Compound.makeCompound(ch.Faces())), p2)
o_c = GU.add_op(w, "import", [], {"path": p2}); app.processEvents()
w.gsd_sel = [(o_c["id"], "face", 0)]; w._heal_answer = {"small_area": 20.0}
w.gsd_panel.btn["heal2"].click(); app.processEvents()
o = GU._gsd(w)[-1]; s, msg = w.gsd_built[o["id"]]
ok("작은 모따기 면 흡수 → 면 6 · 부피 24000", s is not None and len(s.Faces()) == 6 and abs(s.Volume() - 24000) < 0.01 and "흡수" in msg, msg)
w.gsd_panel.edit(o["id"], {"absorb": False}); app.processEvents()
s2, msg2 = w.gsd_built[o["id"]]
ok("고치기(흡수 끔) → 전처럼 메움 면(면 7)", s2 is not None and len(s2.Faces()) == 7 and "흡수" not in msg2, msg2)
w.close()
print(f"\n{sum(res)}/{len(res)} 통과 · {time.time() - t0:.1f}s")
sys.exit(0 if all(res) else 1)
