"""연속성 색 지도 · 곡면 품질 보고서 화면 시험(김춘배 2026-12-11) — 실제 창."""
import os, sys, time, tempfile
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication.instance() or QApplication(sys.argv)
import cadquery as cq
import hutia_app as A
import hutia_gsd_ui as GU
import hutia_surf_quality as Q
QMessageBox.warning = staticmethod(lambda *a, **k: None); QMessageBox.information = staticmethod(lambda *a, **k: None)
res = []
def ok(name, cond, info=""):
    res.append(bool(cond)); print(("통과 " if cond else "실패 ") + name, info)
t0 = time.time()
w = A.Hutia(); w.testing = True; w.show(); app.processEvents()
Q.install(w)
names = [a.text() for a in w.gsd_view_menu.actions()]
ok("보기 · 분석 펼침에 두 줄(색 끄기 위)", "연속성 색 지도(G0 · G1 · G2)" in names and "곡면 품질 보고서…" in names
   and names.index("곡면 품질 보고서…") < names.index("색 끄기"), names)
Q.install(w)
ok("두 번 붙여도 한 번만", [a.text() for a in w.gsd_view_menu.actions()].count("곡면 품질 보고서…") == 1)
# 부품: 세로 모서리 필렛 상자 + 윗모서리 0.1 모따기(필렛을 따라 둘레 8조각)
p = w.doc["parts"][w.cur_part]
solid = cq.Workplane().box(40, 30, 20).edges("|Z").fillet(4).edges(">Z and >X").chamfer(0.1)
w.built[w.cur_part] = (solid,) + tuple(w.built[w.cur_part][1:])
w.sel_items = []; w.gsd_sel = []
n0 = len(getattr(w, "_gsd_ana", []))
w.gsd_tb_actions["연속성 색 지도(G0 · G1 · G2)"].trigger(); app.processEvents()
cm = getattr(w, "last_cont_map", None)
ok("메뉴 → 연속성 색 지도(면 · 모서리 두 층)", cm is not None and len(w._gsd_ana) == n0 + 2 and cm["count"]["G1"] >= 4, Q.cont_text(cm) if cm else "")
ok("상태 줄에 등급 수", "G1" in w.statusBar().currentMessage(), w.statusBar().currentMessage())
fa = w._gsd_ana[-2]; arr = fa.GetMapper().GetInput().GetCellData().GetScalars()
ok("면 층에 등급 색(셀 RGB)", arr is not None and arr.GetNumberOfComponents() == 3 and arr.GetNumberOfTuples() > 50)
GU.clear_analysis(w); app.processEvents()
ok("[색 끄기]로 지워짐", not w._gsd_ana)
w.gsd_tb_actions["곡면 품질 보고서…"].trigger(); app.processEvents()
d = getattr(w, "last_quality", None)
ok("메뉴 → 품질 보고서 창(0.1 모따기 띠 8조각: 가는 면 4 · 작은 면 4)", d is not None and sorted(s["kind"] for s in d.r["small"]) == ["가는 면"] * 4 + ["작은 면"] * 4, Q.summary(d.r) if d else "")
ok("창 머리 글: 고칠 것 있음", d is not None and "고칠 것" in d.head.text(), d.head.text() if d else "")
d.table.selectRow(0); app.processEvents()
ok("줄 고르면 그 면 강조", len(getattr(w, "hl_actors", [])) >= 1)
d.ws["small_width"].setValue(0.05); d.ws["small_area"].setValue(0.5); d.run(); app.processEvents()
ok("기준 바꿔 다시 검사 → 통과", Q.ok(d.r) and d.table.rowCount() == 0 and "통과" in d.head.text(), d.head.text())
path = os.path.join(tempfile.gettempdir(), "surfq_ui.md")
d.save(path)
ok("보고서 저장(.md · .csv)", os.path.exists(path) and os.path.exists(path[:-3] + ".csv") and "연속성" in open(path, encoding="utf-8").read())
# 곡면 설계에서 고른 곡면(꿰맨 두 판, 2° 꺾임)
import math
z = 20 * math.tan(math.radians(2))
a = cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(0, 0, 0), cq.Vector(20, 0, 0), cq.Vector(20, 20, 0), cq.Vector(0, 20, 0)], close=True))
b = cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(20, 0, 0), cq.Vector(40, 0, z), cq.Vector(40, 20, z), cq.Vector(20, 20, 0)], close=True))
sp = os.path.join(tempfile.gettempdir(), "surfq_kink.step"); cq.exporters.export(cq.Workplane().add(cq.Shell.makeShell([a, b]).fix()), sp)
GU.show_panel(w); o = GU.add_op(w, "import", [], {"path": sp}); app.processEvents()
w.gsd_sel = [(o["id"], "face", 0)]
sh, name = Q._target(w)
ok("고른 곡면이 검사 대상", name == "고른 곡면" and sh is not None and len(sh.Faces()) == 2, name)
w.gsd_tb_actions["연속성 색 지도(G0 · G1 · G2)"].trigger(); app.processEvents()
ok("고른 곡면 색 지도: 꺾임 1 · 열림 6", w.last_cont_map["count"]["꺾임(G0)"] == 1 and w.last_cont_map["count"]["열림"] == 6, Q.cont_text(w.last_cont_map))
w.close()
print(f"\n{sum(res)}/{len(res)} 통과 · {time.time() - t0:.1f}s")
sys.exit(0 if all(res) else 1)
