# 곡면 설계 도구 화면 시험 — ① 잇기 상태 글 색 ② 모서리 미리 밝히기 · Alt+누르기 돌려 고르기 ③ 맞춤점 · 등뼈 선 · 꼬임 보기 ④ 경계 나누기
# 앱을 처음부터 띄우고 3D 는 실제 마우스 누르기(QTest)로만 고른다. 그림은 기능마다 한 장 (박철중 2026-12-10)
import sys, os, tempfile
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QToolButton, QPushButton
from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest
import numpy as np, cadquery as cq
import hutia_app as H, hutia_gsd_ui as GU

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "gsd")
os.makedirs(OUT, exist_ok=True)
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []
def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)

# 시험 장면(STEP): ① 꼬이는 짝 — 바닥 띠 A1(곧은 가장자리 y=0) ↔ 갈고리처럼 앞이 뒤로 휜 벽 B1 · 등뼈 선(x 축)
#                  ② 반듯한 짝 — 바닥 띠 A2(y=100) ↔ 곧은 벽 B2(y=130)
rect = lambda x0, x1, y0, y1, z: cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(x0, y0, z), cq.Vector(x1, y0, z), cq.Vector(x1, y1, z), cq.Vector(x0, y1, z)], close=True))
A1 = rect(0, 100, -10, 0, 0)
hook = cq.Edge.makeSpline([cq.Vector(*q) for q in [(12, 22, 20), (2, 26, 20), (8, 31, 20), (30, 32, 20), (65, 32, 20), (100, 32, 20)]])
B1 = cq.Face.makeRuledSurface(hook, hook.translate(cq.Vector(0, 0, 12)))
SPINE = cq.Edge.makeLine(cq.Vector(-5, 16, 10), cq.Vector(105, 16, 10))
A2 = rect(0, 100, 90, 100, 0)
l2 = cq.Edge.makeLine(cq.Vector(0, 130, 20), cq.Vector(100, 130, 20))
B2 = cq.Face.makeRuledSurface(l2, l2.translate(cq.Vector(0, 0, 12)))
STEP = os.path.join(tempfile.gettempdir(), "uitest_gsd_tools_scene.step")
cq.exporters.export(cq.Compound.makeCompound([A1, B1, A2, B2, SPINE]), STEP)

w = H.Hutia(); w.resize(1500, 920); w.show(); w.testing = True; QTest.qWait(300)
p = w.gsd_panel
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (STEP, "STEP (*.step *.stp)"))
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
w.file_new(); w.tabs.setCurrentIndex(w.gsd_tab); QTest.qWait(150)
tb = {b.text(): b for b in w.tabs.widget(w.gsd_tab).findChildren(QToolButton)}
tb.update({t: type("MenuItem", (), {"click": (lambda self, a=a: a.trigger())})() for t, a in w.gsd_tb_actions.items() if t not in tb})   # 묶음 펼침 메뉴에 든 도구도 이름으로
pb = {b.text(): b for b in p.findChildren(QPushButton)}
tb["곡면 넣기"].click(); QTest.qWait(400)
SC = w.doc["gsd"][-1]["id"]; scene = w.gsd_built[SC][0]
check("[곡면 넣기] 시험 장면", scene is not None and len(scene.Faces()) == 4, w.gsd_built[SC][1])
E = scene.Edges()
def eid(pred):
    return next(i for i, e in enumerate(E) if pred(e))
iA1 = eid(lambda e: abs(e.Center().y) < 1e-6 and abs(e.Center().z) < 1e-6 and e.Length() > 99)
iB1 = eid(lambda e: e.geomType() == "BSPLINE" and abs(e.Center().z - 20) < 1e-3)
iSP = eid(lambda e: abs(e.Center().y - 16) < 1e-6)
iA2 = eid(lambda e: abs(e.Center().y - 100) < 1e-6 and abs(e.Center().z) < 1e-6 and e.Length() > 99)
iB2 = eid(lambda e: abs(e.Center().y - 130) < 1e-6 and abs(e.Center().z - 20) < 1e-6)

cam = w.ren.GetActiveCamera(); cam.SetFocalPoint(50, 60, 10); cam.SetPosition(50, -170, 210); cam.SetViewUp(0, 0, 1); w.ren.ResetCamera(); cam.Zoom(1.25)
w.ren.ResetCameraClippingRange(); w.rw.Render(); QTest.qWait(100)
w.set_pick("edge")
def disp(q):
    r = w.ren; r.SetWorldPoint(float(q[0]), float(q[1]), float(q[2]), 1.0); r.WorldToDisplay(); d = r.GetDisplayPoint(); return d[0], d[1]
def widget_pt(q):
    x, y = disp(q); r = w.vtkw.devicePixelRatioF()
    return QPoint(int(round(x / r)), int(round(w.vtkw.height() - 1 - y / r)))
def click(q, mods=Qt.NoModifier):
    QTest.mouseClick(w.vtkw, Qt.LeftButton, mods, widget_pt(q)); QTest.qWait(80)
def on(i, t):
    return E[i].positionAt(t).toTuple()
def sel_keys():
    return [k[2] for k in w.gsd_sel]

# ② 미리 밝히기(마우스 올리기) — 실제 마우스 이동 + 같은 함수 직접
QTest.mouseMove(w.vtkw, widget_pt(on(iA2, 0.6))); QTest.qWait(80)
x, y = disp(on(iA2, 0.6)); hk = GU.hover(w, x, y, force=True)
check("② 마우스 올리면 걸릴 모서리를 하늘색으로 미리 밝힘", hk == ("gsd", SC, "edge", iA2) and w._gsd_hover_actor is not None, str(hk) + " · " + w.statusBar().currentMessage())
w.save_window_shot(os.path.join(OUT, "gsd_tool2_hover.png"))

# ③ 꼬임 보기: A1 ↔ B1 을 3D 누르기로만 고름 → 같은 비율 짝은 꼬임(빨강)
click(on(iA1, 0.5)); click(on(iB1, 0.7), Qt.ControlModifier)
check("3D 누르기로 A1 · Ctrl+누르기로 B1 고름", sel_keys() == [iA1, iB1], str(w.gsd_sel))
pb["꼬임 보기"].click(); QTest.qWait(150)
check("③ 꼬임 보기 — 같은 비율 짝이면 빨강 단면선", "꼬임" in p.report.text() and "꼬임 0곳" not in p.report.text() and "c0392b" in p.report.styleSheet(), p.report.text())
w.save_window_shot(os.path.join(OUT, "gsd_tool3_twist_preview.png"))
# ① 그대로 잇기 → 상태 글이 꼬임 · 빨강
tb["잇기"].click(); QTest.qWait(300)
o = w.doc["gsd"][-1]; msg = w.gsd_built[o["id"]][1]
it = p.list.item(p.list.count() - 1)
check("① 꼬인 잇기 → 상태 글 「꼬임」 · 목록 빨강", "꼬임" in msg and w.gsd_level[o["id"]] == "bad" and it.foreground().color().red() > 200, msg)
w.save_window_shot(os.path.join(OUT, "gsd_tool1_status.png"))
w.undo(); QTest.qWait(200)
check("되돌리기 → 꼬인 잇기 없어짐", not any(q["op"] == "blend" for q in w.doc["gsd"]))
# ③ 등뼈 선: 등뼈 모서리를 누르고 [등뼈 선] → A1 · B1 다시 → 꼬임 보기 초록 → 잇기
click(on(iSP, 0.5)); pb["등뼈 선"].click(); QTest.qWait(80)
check("③ 등뼈 선 정함(3D 누르기)", p.spine is not None and p.spine["idx"] == iSP, p.blend_info.text())
click(on(iA1, 0.5)); click(on(iB1, 0.7), Qt.ControlModifier)
pb["꼬임 보기"].click(); QTest.qWait(150)
check("③ 등뼈 선으로 꼬임 보기 → 꼬임 0곳(초록)", "꼬임 0곳" in p.report.text() or "꼬임 없음" in p.report.text(), p.report.text())
w.save_window_shot(os.path.join(OUT, "gsd_tool3_spine_preview.png"))
tb["잇기"].click(); QTest.qWait(300)
o = w.doc["gsd"][-1]; msg = w.gsd_built[o["id"]][1]
check("③ 등뼈 선 잇기 → 꼬임 없음 · 글에 「등뼈 선」", o["op"] == "blend" and w.gsd_built[o["id"]][0] is not None and "꼬임" not in msg and "등뼈 선" in msg, msg)

# ③ 맞춤점: A2 의 x60 자리 ↔ B2 의 x40 자리(80↔20 처럼 4배로 늘이면 무릎에서 실제로 접힘) → [맞춤점 더하기] → 그대로 [잇기]
click((60, 100, 0)); click((40, 130, 20), Qt.ControlModifier)
pb["맞춤점 더하기"].click(); QTest.qWait(50)
m = p.matches[-1] if p.matches else None
check("③ 맞춤점 1쌍(누른 자리 = 모서리 위 점)", m is not None and abs(m[0][0] - 60) < 3 and abs(m[1][0] - 40) < 3 and abs(m[0][1] - 100) < 1e-3, str(m))
tb["잇기"].click(); QTest.qWait(300)
o = w.doc["gsd"][-1]; f, msg = w.gsd_built[o["id"]]
import hutia_gsd as G
(ea, _), (eb, _) = GU.resolve(w, o["inputs"][0]), GU.resolve(w, o["inputs"][1])
PA, _, PB, _ = G.blend_sections(ea, eb, 41, [tuple(map(tuple, q)) for q in o["params"]["matches"]])
k = int(np.argmin(np.abs(PA[:, 0] - m[0][0])))
check("③ 맞춤점 잇기 → 그 점끼리 단면(A x60 ↔ B x40) · 「맞춤점 1쌍」", f is not None and abs(PB[k][0] - m[1][0]) < 2.0 and "맞춤점 1쌍" in msg, f"{PA[k].round(1)} ↔ {PB[k].round(1)} · {msg}")
check("① 반듯한 잇기 → 「접선 이어짐」 초록", "접선 이어짐" in msg and w.gsd_level[o["id"]] == "ok" and "1e7d32" in p.report.styleSheet(), msg)

# ④ 경계 나누기: B2 위 x30 자리를 누르고 [경계 나누기]
click((30, 130, 20)); tb["경계 나누기"].click(); QTest.qWait(300)
o4 = w.doc["gsd"][-1]; s4, msg4 = w.gsd_built[o4["id"]]
L4 = sorted(e.Length() for e in s4.Edges()) if s4 is not None else [0, 0]
check("④ 경계 나누기 → 누른 자리(x30)에서 두 토막", o4["op"] == "split_edge" and abs(L4[0] - 30) < 1.5 and abs(L4[1] - 70) < 1.5, msg4)
w.save_window_shot(os.path.join(OUT, "gsd_tool4_split_edge.png"))
# ② 겹친 후보 돌려 고르기: 토막과 원래 모서리가 겹친 자리 — 누르기 = 새 토막 먼저, Alt+누르기 = 다음 후보(원래 모서리)
click((60, 130, 20))
first = list(w.gsd_sel)
click((60, 130, 20), Qt.AltModifier)
second = list(w.gsd_sel)
check("② 겹친 자리 누르기 = 새 토막, Alt+누르기 = 다른 후보로 바뀜(하나만 고름)", len(first) == 1 and first[0][0] == o4["id"] and len(second) == 1 and second != first,
      f"{first} → {second} · {w.st_sel.text()}")
click((60, 130, 20), Qt.AltModifier); third = list(w.gsd_sel)
click((60, 130, 20), Qt.AltModifier); fourth = list(w.gsd_sel)
check("② Alt+누르기를 이어 하면 후보를 한 바퀴 돎", fourth == first or third == first, f"{third} {fourth}")
# 토막으로 잇기(토막의 면 = 나누기 전 모서리의 면)
w.gsd_sel = []; click((60, 100, 0)); click((60, 130, 20), Qt.ControlModifier)
keys = list(w.gsd_sel)
if keys and keys[-1][0] != o4["id"]:
    click((60, 130, 20), Qt.AltModifier | Qt.ControlModifier)
tb["잇기"].click(); QTest.qWait(300)
o5 = w.doc["gsd"][-1]; s5, msg5 = w.gsd_built[o5["id"]]
check("④ 나눈 토막(x30~100)으로 잇기 → 면이 토막 길이만큼", o5["op"] == "blend" and s5 is not None and o5["inputs"][1].get("id") == o4["id"], msg5 + f" · 입력 {o5['inputs']}")
print(f"\n화면 시험 {sum(ok)}/{len(ok)} 통과")
sys.exit(0 if all(ok) else 1)
