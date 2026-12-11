# FreeStyle(제어점 고치기) · 살두께 분석 화면 시험(박철중 2026-12-10, 곽두팔 msg_4722c64f)
# 앱을 처음부터 띄워 곡면 넣기 → 면 누르기(QTest) → [제어점 고치기] → 3D 에서 제어점 누르기 → 옮기기 · 차수 · 매듭 · 이음 지키기
# → 저장/열기 후 그대로. 살두께: 껍질 상자 부품 → 색 지도 · 얇은/두꺼운 자리 목록.
import sys, os, tempfile
sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QToolButton, QPushButton
from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest
import numpy as np, cadquery as cq
import hutia_app as H, hutia_gsd_ui as GU, hutia_freestyle as FS, hutia_model as M

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "docs", "gsd")
EX = os.path.join(HERE, "..", "examples", "gsd")
os.makedirs(OUT, exist_ok=True); os.makedirs(EX, exist_ok=True)
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)


V = cq.Vector
c1 = cq.Edge.makeSpline([V(0, 0, 0), V(10, 0, 3), V(20, 0, 0), V(30, 0, 2)])
c2 = cq.Edge.makeSpline([V(0, 20, 1), V(10, 20, 4), V(20, 20, 1), V(30, 20, 0)])
S = cq.Face.makeRuledSurface(c1, c2)
P_FS = os.path.join(EX, "freestyle_ruled.step"); S.exportStep(P_FS)

w = H.Hutia(); w.resize(1500, 980); w.show(); w.testing = True; QTest.qWait(300)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
tb = {b.text(): b for b in w.tabs.widget(w.gsd_tab).findChildren(QToolButton)}
tb.update({t: type("MenuItem", (), {"click": (lambda self, a=a: a.trigger())})() for t, a in w.gsd_tb_actions.items() if t not in tb})
fp, tp = w.fs_panel, w.th_panel
B = lambda text: next(b for b in fp.findChildren(QPushButton) if b.text() == text)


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


def at(s, a, b):   # 곡면 범위 비율 (a, b) 자리 점
    k0, k1, l0, l1 = s.Bounds(); return np.array(s.Value(k0 + (k1 - k0) * a, l0 + (l1 - l0) * b).Coord())


check("0 메뉴 — 고치기 「제어점 고치기(FreeStyle)」 · 보기·분석 「살두께 분석」",
      "제어점 고치기(FreeStyle)" in [a.text() for a in w.gsd_edit_menu.actions()] and "살두께 분석" in [a.text() for a in w.gsd_view_menu.actions()])
w.tabs.setCurrentIndex(w.gsd_tab); QTest.qWait(100)
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (P_FS, "STEP (*.step *.stp)"))
tb["곡면 넣기"].click(); QTest.qWait(400)
look((15, 10, 1), (15, -40, 60))
w.set_pick("face"); click((15, 10, 1.5))
sel = GU.selection(w)
check("1 곡면 누름(실제 마우스)", len(sel) == 1 and sel[0]["kind"] == "face", str(sel))
tb["제어점 고치기(FreeStyle)"].click(); QTest.qWait(300)
o = w.doc["gsd"][-1]; sid = o["id"]
s0 = fp.surface(); P0 = FS.poles(s0)
check("2 [제어점 고치기] → 작업 「제어점 고치기」 · FreeStyle 패널 · 제어점 그물", o["op"] == "freestyle" and w.dock_fs.isVisible() and len(w._fs_actors) >= 2, fp.info.text())
shot("fs0_net.png")
fp.du.setValue(s0.UDegree() + 1); fp.dv.setValue(3); fp.deg_btn.click(); QTest.qWait(200)
fp.kv.setValue(0.5); B("v 매듭 넣기").click(); QTest.qWait(200)
s1 = fp.surface(); I1 = FS.info(s1)
d = max(cq.Vertex.makeVertex(*at(s1, a, b)).distance(S) for a in np.linspace(0, 1, 5) for b in np.linspace(0, 1, 5))
check("3 차수 올리기 · v 매듭 넣기 — 모양 그대로", I1["deg"] == (s0.UDegree() + 1, 3) and len(I1["vknots"]) == 3 and d < 1e-3, f"{I1['deg']} 매듭 v {len(I1['vknots'])} 어긋남 {d:.1e}")
nu, nv = I1["poles"]; P1 = FS.poles(s1)
fp.pick_btn.setChecked(True); QTest.qWait(50)
ti, tj = nu // 2, nv // 2
click(P1[ti, tj])
check("4 3D 에서 제어점 누름 → 그 번호(i, j)", (fp.pi.value(), fp.pj.value()) == (ti, tj), f"{fp.pi.value()},{fp.pj.value()} 기대 {ti},{tj}")
fp.pick_btn.setChecked(False)
fp.dz.setValue(6.0); B("제어점 옮기기").click(); QTest.qWait(250)
P2 = FS.poles(fp.surface())
check("5 [제어점 옮기기] — 그 점만 +6 mm", abs(P2[ti, tj, 2] - P1[ti, tj, 2] - 6) < 1e-6 and np.abs(np.delete((P2 - P1).reshape(-1, 3), ti * nv + tj, 0)).max() < 1e-9, fp.report.text())
shot("fs1_moved.png")
fp.lock["umin"].setCurrentText("G1"); QTest.qWait(200)
fp.pi.setValue(0); fp.pj.setValue(1); fp.dz.setValue(5.0); B("제어점 옮기기").click(); QTest.qWait(250)
rep = w.gsd_fs_rep[sid]
check("6 이음 지키기 G1(u 시작) — 잠긴 점은 안 움직이고 경계 틈 0 · 법선 각 0",
      any(x[2] == "이음 지킴" for x in rep["skipped"]) and rep["keep"]["umin"]["gap"] < 1e-6 and rep["keep"]["umin"]["ang"] < 1e-3, str(rep["keep"]))
n_before = len(w.doc["gsd"][-1]["params"]["moves"])
B("하나 되돌리기").click(); QTest.qWait(200)
check("7 하나 되돌리기", len(w.doc["gsd"][-1]["params"]["moves"]) == n_before - 1)
fp.ku.setValue(0.5); fp.kv.setValue(0.75); fp.dx.setValue(0); fp.dz.setValue(-3)
before = at(fp.surface(), 0.5, 0.75)
B("곡면 위 점 끌기").click(); QTest.qWait(250)
after = at(fp.surface(), 0.5, 0.75)
check("8 곡면 위 점 끌기 — 그 자리가 −3 mm", abs((after - before)[2] + 3) < 0.02, f"{(after - before).round(3)}")
check("9 보고 글(차수 · 제어점 · 옮김 · 이음 지킴)", "옮김" in w.gsd_built[sid][1] and "이음 지킴" in w.gsd_built[sid][1], w.gsd_built[sid][1])
Pd = FS.poles(fp.surface())
tmp = os.path.join(tempfile.gettempdir(), "fs_test.hutia")
M.save(w.doc, tmp); w.file_new(); QTest.qWait(100); w.doc = M.load(tmp); w.refresh_view(); QTest.qWait(300)
P5 = FS.poles(FS.bspline(w.gsd_built[sid][0].Faces()[0])[0])
check("10 저장 → 열기 후 같은 제어점", P5.shape == Pd.shape and np.abs(P5 - Pd).max() < 1e-6, f"{P5.shape}")
w.dock_gsd.raise_(); w.gsd_panel.edit(sid); QTest.qWait(100)
check("11 곡면 세트 목록 두 번 누르기 → FreeStyle 패널", fp.sid == sid and w.dock_fs.isVisible())
look((15, 10, 1), (15, -40, 60)); shot("fs2_lock.png")
# ───── 살두께 ─────
w.file_new(); QTest.qWait(100)
w.add_feature("pad", profile="rect", w=40.0, h=30.0, depth=20.0); QTest.qWait(200)
w.add_feature("shell", t=2.0, open=">Z"); QTest.qWait(300)
tb["살두께 분석"].click(); QTest.qWait(100)
tp.tmin.setValue(1.0); tp.tmax.setValue(3.0)
r = tp.analyze(); QTest.qWait(200)
check("12 살두께 — 껍질 2 mm 부품: 가장 많은 두께 2.0 · 색 지도", r is not None and abs(np.nanmedian(r["t"]) - 2) < 0.05 and len(w._th_actors) == 1 and bool(w._th_hidden), tp.summary.text())
check("13 얇은 곳 없음(기준 1)", r is not None and not r["thin"], tp.summary.text())
look((0, 0, 10), (60, -80, 80)); shot("th0_shell.png")
tp.tmin.setValue(2.5); r = tp.analyze(); QTest.qWait(200)
check("14 기준 2.5 → 얇은 곳 목록(빨강)", bool(r["thin"]) and tp.list.count() >= 1 and tp.list.item(0).text().startswith("얇음 1"), tp.list.item(0).text() if tp.list.count() else "")
tp.goto(tp.list.item(0)); QTest.qWait(100)
fpnt = np.array(w.ren.GetActiveCamera().GetFocalPoint())
check("15 목록 줄 누르기 → 그 자리로 화면 이동", np.linalg.norm(fpnt - np.array(r["thin"][0]["at"])) < 1e-6)
shot("th1_thin.png")
tp.clear(); QTest.qWait(100)
check("16 색 지우기 → 색 겉면 없앰 · 부품 다시 보임", not w._th_actors and not w._th_hidden)
print(f"\n화면 시험 {sum(ok)}/{len(ok)} 통과")
