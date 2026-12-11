# 두껍게 · 면-면 필렛 · 3접선 필렛 화면 시험(박철중 2026-12-11, 곽두팔 msg_e560dc60)
# 앱을 처음부터 띄워 곡면 넣기 → 면 누르기(QTest) → [두껍게] → 값 고치기 · 실패 보고(빨간 점) → 부품으로 → 저장/열기.
# 부품: STEP 부품에서 면을 실제 마우스로 눌러 [면-면 필렛] · [3접선 필렛] → 부피가 이론값만큼 바뀜.
import sys, os, math, tempfile
sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QToolButton
from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest
import numpy as np, cadquery as cq
import hutia_app as H, hutia_gsd_ui as GU, hutia_model as M

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "docs", "gsd")
EX = os.path.join(HERE, "..", "examples", "gsd")
os.makedirs(OUT, exist_ok=True); os.makedirs(EX, exist_ok=True)
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)


# 시험 자료: 굽은 곡면(물결 판) · 반원통 R5 · ㄴ자 블록(모따기 살 1 mm) · 리브 블록
V = cq.Vector
c1 = cq.Edge.makeSpline([V(0, 0, 0), V(15, 0, 4), V(30, 0, 0), V(45, 0, 3)])
c2 = cq.Edge.makeSpline([V(0, 30, 2), V(15, 30, 5), V(30, 30, 1), V(45, 30, 0)])
WAVE = cq.Face.makeRuledSurface(c1, c2); P_WAVE = os.path.join(EX, "thick_wave.step"); WAVE.exportStep(P_WAVE)
cyl = [f for f in cq.Solid.makeCylinder(5, 30, angleDegrees=180).Faces() if f.geomType() == "CYLINDER"][0]
P_CYL = os.path.join(EX, "thick_halfcyl_r5.step"); cyl.translate(V(70, 0, 0)).exportStep(P_CYL)
base = cq.Workplane().box(40, 20, 10).translate((0, 0, -5))
wall = cq.Workplane().box(10, 20, 20).translate((-15, 0, 10))
ch = cq.Workplane("XZ").polyline([(-10, 0), (-9, 0), (-10, 1)]).close().extrude(10, both=True)
LB = base.union(wall).union(ch).val(); P_L = os.path.join(EX, "ffillet_lblock.step"); LB.exportStep(P_L)
RB = cq.Workplane().box(40, 30, 5).translate((0, 0, -2.5)).union(cq.Workplane().box(4, 30, 10).translate((0, 0, 5))).val()
P_R = os.path.join(EX, "tfillet_rib.step"); RB.exportStep(P_R)

w = H.Hutia(); w.resize(1500, 980); w.show(); w.testing = True; QTest.qWait(300)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
tb = {b.text(): b for b in w.tabs.widget(w.gsd_tab).findChildren(QToolButton)}
tb.update({t: type("MenuItem", (), {"click": (lambda self, a=a: a.trigger())})() for t, a in w.gsd_tb_actions.items() if t not in tb})
tp = w.thick_panel


def look(f, pos, up=(0, 0, 1)):
    cam = w.ren.GetActiveCamera(); cam.SetFocalPoint(*f); cam.SetPosition(*pos); cam.SetViewUp(*up)
    w.ren.ResetCamera(); cam.SetFocalPoint(*f); w.ren.ResetCameraClippingRange(); w.rw.Render(); QTest.qWait(100)


def wpt(q):
    r = w.ren; r.SetWorldPoint(float(q[0]), float(q[1]), float(q[2]), 1.0); r.WorldToDisplay(); x, y = r.GetDisplayPoint()[:2]
    k = w.vtkw.devicePixelRatioF()
    return QPoint(int(round(x / k)), int(round(w.vtkw.height() - 1 - y / k)))


def click(q, mods=Qt.NoModifier):
    QTest.mouseClick(w.vtkw, Qt.LeftButton, mods, wpt(q)); QTest.qWait(80)


def shot(name):
    w.rw.Render(); QTest.qWait(150); w.save_window_shot(os.path.join(OUT, name))


check("0 메뉴 「두껍게(곡면 → 입체)」 · 부품 탭 단추 [면-면 필렛] [3접선 필렛]",
      "두껍게(곡면 → 입체)" in [a.text() for a in w.gsd_make_menu.actions()] and set(w.thk_btns) == {"ffillet", "tfillet"}
      and all("—" in b.toolTip() for b in w.thk_btns.values()))
# ───── 두껍게 ─────
w.tabs.setCurrentIndex(w.gsd_tab); QTest.qWait(100)
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (P_WAVE, "STEP (*.step *.stp)"))
tb["곡면 넣기"].click(); QTest.qWait(400)
look((22, 15, 2), (22, -50, 60))
w.set_pick("face"); click((22.5, 15, 2.4))
sel = GU.selection(w)
check("1 곡면 누름(실제 마우스)", len(sel) == 1 and sel[0]["kind"] == "face", str(sel))
tb["두껍게(곡면 → 입체)"].click(); QTest.qWait(100)
check("2 [두껍게] → 값 창", w.dock_thick.isVisible())
tp.d1.setValue(2.0); tp.d2.setValue(0.0); o = tp.apply(); QTest.qWait(300)
sid = o["id"]; s = w.gsd_built[sid][0]; area = WAVE.Area()
check("3 곡면 → 입체 · 부피 ≈ 넓이 × 2(±2%)", o["op"] == "thick" and s is not None and s.Solids() and abs(s.Volume() / (2 * area) - 1) < 0.02, w.gsd_built[sid][1])
look((22, 15, 2), (70, -60, 50)); shot("tk0_thick.png")
w.dock_gsd.raise_(); w.gsd_panel.edit(sid); QTest.qWait(100)
check("4 목록 두 번 누르기 → 두껍게 값 창(그 작업 값)", tp.sid == sid and w.dock_thick.isVisible() and abs(tp.d1.value() - 2) < 1e-9)
tp.d2.setValue(1.0); tp.apply(); QTest.qWait(300)
s = w.gsd_built[sid][0]
check("5 반대쪽 1 mm 더 → 부피 ≈ 넓이 × 3", s is not None and abs(s.Volume() / (3 * area) - 1) < 0.02, w.gsd_built[sid][1])
w.undo(); QTest.qWait(300)
check("6 되돌리기 → 다시 2 mm", abs(w.doc["gsd"][-1]["params"]["d2"]) < 1e-9 and abs(w.gsd_built[sid][0].Volume() / (2 * area) - 1) < 0.02)
# 실패: 반원통 R5 를 안쪽으로 8 mm
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (P_CYL, "STEP (*.step *.stp)"))
tb["곡면 넣기"].click(); QTest.qWait(400)
cid = w.doc["gsd"][-1]["id"]
GU.add_op(w, "thick", [{"src": "gsd", "id": cid, "kind": "face", "idx": 0}], {"d1": 0.0, "d2": 8.0}); QTest.qWait(300)
bad = w.doc["gsd"][-1]["id"]; msg = w.gsd_built[bad][1]
check("7 반지름 5 보다 두껍게(안쪽 8) → 실패 · 「면 1 … 굽은 반지름」 · 빨간 점", w.gsd_built[bad][0] is None and "면 1" in msg and "굽은 반지름" in msg and bool(w.gsd_marks.get(bad)), msg)
look((70, 15, 3), (70, -40, 50)); shot("tk1_thick_fail.png")
w.gsd_panel.edit(bad); tp.d2.setValue(0.0); tp.d1.setValue(2.0); tp.apply(); QTest.qWait(300)
s = w.gsd_built[bad][0]
check("8 바깥쪽 2 mm 로 고치면 → 입체 π/2·(7²−5²)·30", s is not None and abs(s.Volume() - math.pi / 2 * 24 * 30) < 0.5 and not w.gsd_marks.get(bad), w.gsd_built[bad][1])
pi = GU.to_part(w, sid); QTest.qWait(400)
check("9 [부품으로] → 부품(곡면 입체) 부피 같음", pi is not None and w.built[pi][0] is not None
      and abs(w.built[pi][0].val().Volume() / (2 * area) - 1) < 0.02, str(pi) + " " + str(w.built[pi][1] if pi is not None else ""))
tmp = os.path.join(tempfile.gettempdir(), "thick_test.hutia")
v_before = w.gsd_built[sid][0].Volume()
M.save(w.doc, tmp); w.file_new(); QTest.qWait(100); w.doc = M.load(tmp); w.rebuild_all(); w.refresh_view(); QTest.qWait(400)
check("10 저장 → 열기 후 같은 입체", w.gsd_built.get(sid, (None,))[0] is not None and abs(w.gsd_built[sid][0].Volume() - v_before) < 1e-6)
# ───── 면-면 필렛 ─────
w.file_new(); QTest.qWait(100)
w.tabs.setCurrentIndex(w.wb_keys.index("wb_part")); QTest.qWait(50)
w.add_feature("step", path=P_L); QTest.qWait(400)
v0 = w.built[0][0].val().Volume()
look((0, 0, 5), (70, -60, 50))
w.set_pick("face"); click((8, 0, 0)); click((-10, 0, 12), Qt.ControlModifier)
fs = [q for q in w.sel_items if q[1] == "face"]
check("11 바닥 · 벽 두 면 누름(Ctrl)", len(fs) == 2, str(w.sel_items))
w.thk_btns["ffillet"].click(); QTest.qWait(500)
f = w.doc["parts"][0]["features"][-1]; v1 = w.built[0][0].val().Volume()
want = (25 * (1 - math.pi / 4) - 0.5) * 20
check("12 [면-면 필렛] R 3 기본 → 작업 추가 · 오류 없음", f["type"] == "ffillet" and not w.built[0][1], str(w.built[0][1]))
w.push_undo(); f["params"]["r"] = 5.0; w.rebuild_all(); QTest.qWait(400)
v1 = w.built[0][0].val().Volume()
check("13 R 5 로 고침 → 더한 부피 (R²(1−π/4) − 모따기) × 20", abs((v1 - v0) - want) < 0.02 * want, f"{v1 - v0:.2f} / {want:.2f}")
look((-6, 0, 4), (40, -70, 40)); shot("tk2_ffillet.png")
# ───── 3접선 필렛 ─────
w.file_new(); QTest.qWait(100)
w.add_feature("step", path=P_R); QTest.qWait(400)
v0 = w.built[0][0].val().Volume()
look((0, 0, 5), (80, -20, 30)); w.set_pick("face"); click((2, 0, 6))
look((0, 0, 5), (-80, -20, 30)); click((-2, 0, 6), Qt.ControlModifier)
look((0, 0, 5), (10, -40, 80)); click((0, 0, 10), Qt.ControlModifier)
check("14 벽 · 벽 · 윗면 세 면 누름", len([q for q in w.sel_items if q[1] == "face"]) == 3, str(w.sel_items))
w.thk_btns["tfillet"].click(); QTest.qWait(500)
f = w.doc["parts"][0]["features"][-1]; v1 = w.built[0][0].val().Volume()
want = (8 - 2 * math.pi) * 30
check("15 [3접선 필렛] → 리브 끝 반원 R 2 · 뺀 부피 (8 − 2π) × 30", f["type"] == "tfillet" and not w.built[0][1] and abs((v0 - v1) - want) < 0.02 * want, f"{v0 - v1:.2f} / {want:.2f} {w.built[0][1]}")
look((0, 0, 5), (50, -70, 45)); shot("tk3_tfillet.png")
w.thk_btns["tfillet"].click(); QTest.qWait(200)
check("16 면을 안 고르고 누르면 → 「면 3개를 먼저 고르세요」", "면 3개" in w.statusBar().currentMessage(), w.statusBar().currentMessage())
print(f"\n화면 시험 {sum(ok)}/{len(ok)} 통과")
