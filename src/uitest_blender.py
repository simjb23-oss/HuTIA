# 메시 모델링(블렌더식) 화면 시험(박철중 2026-12-11, 심준보 msg_a2d1850e)
# 앱을 띄워 곡면 설계 › [만들기] › 「메시 모델링」 → 구 + 서브디비전 → 모양 위를 실제 마우스로 눌러 붓 찍기 → 스택 고치기 ·
# 끄기 · 순서 → 목록 두 번 누르기 → 되돌리기 → 판 + 두께(열린 → 닫힘) → 고른 부품에서 시작 → 부품으로 → 저장/열기.
import sys, os, math, tempfile
sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from PySide6.QtWidgets import QApplication, QMessageBox, QToolButton
from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest
import numpy as np, cadquery as cq
import hutia_app as H, hutia_gsd_ui as GU, hutia_model as M

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "docs", "blender")
os.makedirs(OUT, exist_ok=True)
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)


w = H.Hutia(); w.resize(1500, 980); w.show(); w.testing = True; QTest.qWait(300)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
tb = {b.text(): b for b in w.tabs.widget(w.gsd_tab).findChildren(QToolButton)}
tb.update({t: type("MenuItem", (), {"click": (lambda self, a=a: a.trigger())})() for t, a in w.gsd_tb_actions.items() if t not in tb})
bp = getattr(w, "blend_panel", None)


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


def vol(sid):
    s = w.gsd_built.get(sid, (None,))[0]
    return s.Volume() if s is not None and s.Solids() else None


check("0 메뉴 「메시 모델링(블렌더식)」 · 값 창", bp is not None and "메시 모델링(블렌더식)" in [a.text() for a in w.gsd_make_menu.actions()])
w.tabs.setCurrentIndex(w.gsd_tab); QTest.qWait(100)
tb["메시 모델링(블렌더식)"].click(); QTest.qWait(100)
check("1 [메시 모델링] → 값 창 열림", w.dock_blend.isVisible())
bp.prim.setCurrentIndex(bp.prim.findData("uv_sphere")); bp.size.setValue(20.0)
o = bp.apply(); QTest.qWait(300); sid = o["id"]
v0 = vol(sid); want = 4 / 3 * math.pi * 1000
check("2 UV 구 지름 20 → 입체 부피 ≈ 4/3π·10³(±2%)", v0 is not None and abs(v0 / want - 1) < 0.02, w.gsd_built[sid][1])
bp.mod_kind.setCurrentIndex(bp.mod_kind.findData("subdivide")); bp.mod_kw.setText("levels=1, kind='loop'"); bp.add_mod()
bp.apply(); QTest.qWait(300)
check("3 서브디비전 넣기 → 다시 만듦 · 글에 「서브디비전」", "서브디비전" in w.gsd_built[sid][1] and vol(sid) is not None, w.gsd_built[sid][1])
look((0, 0, 0), (0, -60, 60))
w.set_pick("face"); click((0, -7.07, 7.07))
sel = GU.selection(w)
check("4 모양 위를 실제 마우스로 누름 → 누른 자리", len(sel) >= 1 and sel[-1].get("pos") is not None, str(sel[-1].get("pos") if sel else None))
v1 = vol(sid)
bp.brush.setCurrentIndex(bp.brush.findData("draw")); bp.rad.setValue(6.0); bp.stren.setValue(0.8); bp.inv.setChecked(False)
bp.stamp(); QTest.qWait(300)
v2 = vol(sid); pm, tm = w.blend_mesh[sid]
c = np.array(sel[-1]["pos"], float); top = np.linalg.norm(pm, axis=1).max()
check("5 [고른 자리에 찍기] 쌓기 → 부피 늘고 그 자리가 솟음(반지름 > 10)", v2 is not None and v2 > v1 and top > 10.2, f"{v1:.1f}→{v2:.1f} · 최대 반지름 {top:.2f}")
look((0, 0, 0), (0, -60, 60)); shot("bm0_sculpt.png")
bp.inv.setChecked(True); w.set_pick("face"); click((0, 7.07, 7.07)); bp.stamp(); QTest.qWait(300)
check("6 반대로(파기) 한 번 더 → 붓 2번 · 부피 줄어듦", len(w.doc["gsd"][-1]["params"]["strokes"]) == 2 and vol(sid) < v2, f"{vol(sid):.1f}")
bp.unstamp(); QTest.qWait(300)
check("7 [붓 하나 되돌리기] → 붓 1번 · 부피 다시 v2", len(w.doc["gsd"][-1]["params"]["strokes"]) == 1 and abs(vol(sid) - v2) < 1e-6)
bp.mod_kind.setCurrentIndex(bp.mod_kind.findData("solidify")); bp.mod_kw.setText("thickness=1.5"); bp.add_mod()
bp.apply(); QTest.qWait(400); vs = vol(sid)
check("8 두께 1.5 넣기 → 속 빈 공(부피 크게 줄어듦)", vs is not None and vs < 0.5 * v2, f"{vs}")
bp.mods.item(1).setCheckState(Qt.Unchecked); bp.apply(); QTest.qWait(400)
check("9 두께 체크 끄기 → 건너뜀(부피 다시 v2)", abs(vol(sid) - v2) < 1e-6 and "(끔)두께" in w.gsd_built[sid][1], w.gsd_built[sid][1])
bp.mods.setCurrentRow(1); bp.move(-1); bp.apply(); QTest.qWait(300)
check("10 ▲ 순서 바꾸기 → 스택 글 순서 바뀜", w.doc["gsd"][-1]["params"]["mods"][0][0] == "solidify", str([m[0] for m in w.doc["gsd"][-1]["params"]["mods"]]))
bp.mods.setCurrentRow(0); bp.del_mod(); bp.apply(); QTest.qWait(300)
w.dock_gsd.raise_(); w.gsd_panel.edit(sid); QTest.qWait(100)
check("11 목록 두 번 누르기 → 값 창에 그 작업 값(스택 1 · 붓 1)", bp.sid == sid and w.dock_blend.isVisible() and bp.mods.count() == 1 and len(bp.strokes) == 1)
bp.size.setValue(30.0); bp.apply(); QTest.qWait(400)
v3 = vol(sid)
check("12 크기 30 으로 → 부피 커짐", v3 > v2 * 2, f"{v3:.1f}")
w.undo(); QTest.qWait(400)
check("13 되돌리기 → 크기 20 · 부피 v2", abs(w.doc["gsd"][-1]["params"]["size"] - 20) < 1e-9 and abs(vol(sid) - v2) < 1e-6)
# 판(열린 메시) → 두께로 닫힘
bp.open(None); bp.prim.setCurrentIndex(bp.prim.findData("plane")); bp.size.setValue(40.0); bp.mods.clear(); bp.strokes = []
o2 = bp.apply(); QTest.qWait(300); pid = o2["id"]
check("14 판 → 열린 메시라 곡면(경고)", w.gsd_level.get(pid) == "warn" and vol(pid) is None, w.gsd_built[pid][1])
bp.mod_kind.setCurrentIndex(bp.mod_kind.findData("solidify")); bp.mod_kw.setText("thickness=2.0"); bp.add_mod(); bp.apply(); QTest.qWait(400)
check("15 두께 2 → 입체 40×40×2 = 3200", vol(pid) is not None and abs(vol(pid) - 3200) < 1, f"{vol(pid)}")
bp.mod_kind.setCurrentIndex(bp.mod_kind.findData("array")); bp.mod_kw.setText("count=3, offset=(0, 0, 10)"); bp.add_mod(); bp.apply(); QTest.qWait(500)
check("16 배열 3 → 판 3장(부피 9600)", w.gsd_built[pid][0] is not None and abs(sum(s.Volume() for s in w.gsd_built[pid][0].Solids()) - 9600) < 3,
      f"{[round(s.Volume()) for s in w.gsd_built[pid][0].Solids()]}")
# 고른 부품에서 시작
w.file_new(); QTest.qWait(100)
w.tabs.setCurrentIndex(w.wb_keys.index("wb_part")); QTest.qWait(50)
P = os.path.join(tempfile.gettempdir(), "blend_box.step"); cq.Workplane().box(20, 20, 20).val().exportStep(P)
w.add_feature("step", path=P); QTest.qWait(400)
w.tabs.setCurrentIndex(w.gsd_tab); QTest.qWait(100)
look((0, 0, 0), (40, -60, 50)); w.set_pick("face"); click((0, 0, 10))
bp.open(None); bp.prim.setCurrentIndex(bp.prim.findData("input")); bp.mods.clear(); bp.strokes = []
bp.mod_kind.setCurrentIndex(bp.mod_kind.findData("subdivide")); bp.mod_kw.setText("levels=3, kind='loop'"); bp.add_mod()
o3 = bp.apply(); QTest.qWait(600); qid = o3["id"] if o3 else None
check("17 부품 상자 → 서브디비전 3 → 둥근 덩어리(부피 < 8000)", qid and vol(qid) is not None and 2000 < vol(qid) < 8000, w.gsd_built.get(qid, (None, "?"))[1] if qid else "없음")
look((0, 0, 0), (60, -60, 50)); shot("bm1_from_part.png")
pi = GU.to_part(w, qid); QTest.qWait(400)
check("18 [부품으로] → 부품 부피 같음", pi is not None and w.built[pi][0] is not None and abs(w.built[pi][0].val().Volume() - vol(qid)) < 1e-3)
tmp = os.path.join(tempfile.gettempdir(), "blend_test.hutia"); vb = vol(qid)
M.save(w.doc, tmp); w.file_new(); QTest.qWait(100); w.doc = M.load(tmp); w.rebuild_all(); w.refresh_view(); QTest.qWait(600)
check("19 저장 → 열기 후 같은 입체", vol(qid) is not None and abs(vol(qid) - vb) < 1e-6)
print(f"\n화면 시험 {sum(ok)}/{len(ok)} 통과")
sys.exit(0 if all(ok) else 1)
