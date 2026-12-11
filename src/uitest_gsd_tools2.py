# 곡면 설계 도구 화면 시험 2 — ① 스스로 접히는 잇기(날개 앞 소용돌이) ② 등뼈 선 급한 굽이 ③ 면 이음 필렛 ④ 곡면 띄우기
# 앱을 처음부터 띄우고 3D 는 실제 마우스 누르기(QTest)로만 고른다. 기능마다 그림 한 장 (박철중 2026-12-10)
import sys, os, json, math, tempfile, importlib.util
sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QToolButton, QPushButton
from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest
import numpy as np, cadquery as cq
import hutia_app as H, hutia_gsd_ui as GU, hutia_gsd as G

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "docs", "gsd")
EX = os.path.join(HERE, "..", "examples", "gsd")
os.makedirs(OUT, exist_ok=True)
spec = importlib.util.spec_from_file_location("gsd_old", os.path.join(HERE, "hutia_gsd.v_before_fold.py")); G_OLD = importlib.util.module_from_spec(spec); spec.loader.exec_module(G_OLD)
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []
def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)

w = H.Hutia(); w.resize(1500, 920); w.show(); w.testing = True; QTest.qWait(300)
p = w.gsd_panel
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
tb = {b.text(): b for b in w.tabs.widget(w.gsd_tab).findChildren(QToolButton)}
tb.update({t: type("MenuItem", (), {"click": (lambda self, a=a: a.trigger())})() for t, a in w.gsd_tb_actions.items() if t not in tb})   # 묶음 펼침 메뉴에 든 도구도 이름으로
pb = {b.text(): b for b in p.findChildren(QPushButton)}

def load(path):
    """새 문서 → [곡면 넣기]"""
    QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (path, "STEP (*.step *.stp)"))
    w.file_new(); w.tabs.setCurrentIndex(w.gsd_tab); QTest.qWait(100)
    tb["곡면 넣기"].click(); QTest.qWait(400)
    o = w.doc["gsd"][-1]; return o["id"], w.gsd_built[o["id"]][0]
def look(fp, pos, up=(0, 0, 1), zoom=1.0):
    cam = w.ren.GetActiveCamera(); cam.SetFocalPoint(*fp); cam.SetPosition(*pos); cam.SetViewUp(*up)
    w.ren.ResetCamera(); cam.SetFocalPoint(*fp); w.ren.ResetCameraClippingRange(); cam.Zoom(zoom); w.ren.ResetCameraClippingRange(); w.rw.Render(); QTest.qWait(100)
def disp(q):
    r = w.ren; r.SetWorldPoint(float(q[0]), float(q[1]), float(q[2]), 1.0); r.WorldToDisplay(); d = r.GetDisplayPoint(); return d[0], d[1]
def wpt(q):
    x, y = disp(q); r = w.vtkw.devicePixelRatioF()
    return QPoint(int(round(x / r)), int(round(w.vtkw.height() - 1 - y / r)))
def click(q, mods=Qt.NoModifier):
    QTest.mouseClick(w.vtkw, Qt.LeftButton, mods, wpt(q)); QTest.qWait(80)
def click_edge(sid, q, want, mods=Qt.NoModifier):
    """3D 누르기, 다른 모서리면 같은 자리 Alt+누르기로 돌려 고름(사람이 하는 그대로)"""
    click(q, mods)
    for k in range(8):
        if w.gsd_sel and w.gsd_sel[-1] == (sid, "edge", want):
            return k
        click(q, mods | Qt.AltModifier)
    return None

# ① 스스로 접히는 잇기 — 날개 앞 소용돌이(지난번 Base 날개 그대로)
PK = json.load(open(os.path.join(EX, "wing_swirl_pick.json"), encoding="utf-8"))
sid, S = load(os.path.join(EX, "wing_swirl_part.step")); E = S.Edges()
near = lambda c: min(range(len(E)), key=lambda i: (E[i].Center() - cq.Vector(*c)).Length)
pk = PK["pick"][0]; ia, ib = near(pk["wall_bottom"]), near(pk["floor_edge"])
look((-88, 20, 8), (-150, 140, -60), (0, 0, 1), 2.2)
w.set_pick("edge"); p.tension.setValue(PK["TEN"])
na = click_edge(sid, E[ia].positionAt(0.6).toTuple(), ia); nb = click_edge(sid, E[ib].positionAt(0.6).toTuple(), ib, Qt.ControlModifier)
check("① 3D 누르기로 날개 벽 아래 · 바닥 가장자리", na is not None and nb is not None, str(w.gsd_sel))
fa, fb = GU._owner_face(E[ia], S), GU._owner_face(E[ib], S)
PA, TA, PB, TB = G.blend_sections(E[ia], E[ib], 41)
_, rep_old = G_OLD.blend(fa, E[ia], fb, E[ib], tension=PK["TEN"])
t_old = G_OLD.g1_text(rep_old)
check("① 고치기 전(v_before_fold): 단면선 엇갈림 0곳 · 접힘 모름 → 못 잡음", G.twist_check(PA, PB) == [] and "fold" not in rep_old and "접힘" not in t_old[0], f"{t_old[0]} ({t_old[1]})")
pb["꼬임 보기"].click(); QTest.qWait(300)
lp = getattr(p, "last_preview", {})
check("① 고친 뒤: 꼬임 보기가 접힘을 빨강으로", lp.get("fold") and "접힘" in p.report.text() and "c0392b" in p.report.styleSheet(), p.report.text())
w.save_window_shot(os.path.join(OUT, "gsd_tool5_fold.png"))
tb["잇기"].click(); QTest.qWait(400)
o = w.doc["gsd"][-1]; msg = w.gsd_built[o["id"]][1]
check("① 그대로 잇기 → 상태 글 「접힘 n곳」 · 빨강", "접힘" in msg and w.gsd_level[o["id"]] == "bad", msg)

# ② 등뼈 선 급한 굽이(갈고리 끝 반지름 ~3 mm) — 꺾임 0.5° 안
rect = lambda x0, x1, y0, y1, z: cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(x0, y0, z), cq.Vector(x1, y0, z), cq.Vector(x1, y1, z), cq.Vector(x0, y1, z)], close=True))
A1 = rect(0, 100, -10, 0, 0)
hook = cq.Edge.makeSpline([cq.Vector(*q) for q in [(12, 22, 20), (2, 26, 20), (8, 31, 20), (30, 32, 20), (65, 32, 20), (100, 32, 20)]])
B1 = cq.Face.makeRuledSurface(hook, hook.translate(cq.Vector(0, 0, 12)))
SPINE = cq.Edge.makeLine(cq.Vector(-5, 16, 10), cq.Vector(105, 16, 10))
f2 = os.path.join(tempfile.gettempdir(), "uitest_gsd_tools2_hook.step"); cq.exporters.export(cq.Compound.makeCompound([A1, B1, SPINE]), f2)
sid, S = load(f2); E = S.Edges()
iA = next(i for i, e in enumerate(E) if abs(e.Center().y) < 1e-6 and abs(e.Center().z) < 1e-6 and e.Length() > 99)
iB = next(i for i, e in enumerate(E) if e.geomType() == "BSPLINE" and abs(e.Center().z - 20) < 1e-3)
iS = next(i for i, e in enumerate(E) if abs(e.Center().y - 16) < 1e-6)
look((50, 15, 10), (50, -150, 180), (0, 0, 1), 1.3)
w.set_pick("edge")
click_edge(sid, E[iS].positionAt(0.5).toTuple(), iS); pb["등뼈 선"].click(); QTest.qWait(50)
click_edge(sid, E[iA].positionAt(0.5).toTuple(), iA); click_edge(sid, E[iB].positionAt(0.7).toTuple(), iB, Qt.ControlModifier)
pb["꼬임 보기"].click(); QTest.qWait(300)
w.save_window_shot(os.path.join(OUT, "gsd_tool6_spine_dense.png"))
_, rep_old = G_OLD.blend(A1, next(e for e in A1.Edges() if abs(e.Center().y) < 1e-6), B1, next(e for e in B1.Edges() if e.geomType() == "BSPLINE" and abs(e.Center().z - 20) < 1e-3), spine=SPINE)
tb["잇기"].click(); QTest.qWait(500)
o = w.doc["gsd"][-1]; msg = w.gsd_built[o["id"]][1]
g1 = float(msg.split("꺾임 ")[1].split("°")[0]) if "꺾임 " in msg else 99
check("② 등뼈 선 잇기 꺾임 0.5° 안(고치기 전 {:.2f}°)".format(rep_old["G1"]), g1 <= 0.5 and rep_old["G1"] > 0.5 and w.gsd_level[o["id"]] == "ok", msg)

# ③ 면 이음 필렛: 바닥 + 벽(ㄴ자) R5 — 두 면을 3D 누르기로
floor = rect(0, 100, 0, 60, 0)
wall = cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(0, 0, 0), cq.Vector(100, 0, 0), cq.Vector(100, 0, 40), cq.Vector(0, 0, 40)], close=True))
f3 = os.path.join(tempfile.gettempdir(), "uitest_gsd_tools2_fillet.step"); cq.exporters.export(cq.Compound.makeCompound([floor, wall]), f3)
sid, S = load(f3)
look((50, 20, 10), (180, 160, 120), (0, 0, 1), 1.2)
w.set_pick("face"); click((50, 40, 0)); click((50, 0, 25), Qt.ControlModifier)
check("③ 3D 누르기로 바닥 · Ctrl 벽", [k[1] for k in w.gsd_sel] == ["face", "face"] and len(w.gsd_sel) == 2, str(w.gsd_sel))
p.radius.setValue(5.0); tb["면 이음 필렛"].click(); QTest.qWait(500)
o = w.doc["gsd"][-1]; sh, msg = w.gsd_built[o["id"]]
ar = sorted(round(f.Area(), 1) for f in sh.Faces()) if sh is not None else []
check("③ 면 이음 필렛 R5 → 둥근 면 π/2·5·100 = 785.4 · 바닥 5500 · 벽 3500 · 접선", ar == [785.4, 3500.0, 5500.0] and "접선 이어짐" in msg and w.gsd_level[o["id"]] == "ok", f"{ar} · {msg}")
check("③ 자른 앞 곡면은 숨김", sid in w.gsd_hidden)
w.save_window_shot(os.path.join(OUT, "gsd_tool7_shape_fillet.png"))

# ④ 곡면 띄우기: 반지름 10 원통 면 — 밖으로 3(됨) · 안으로 12(못 띄움, 빨간 점)
cylf = next(f for f in cq.Solid.makeCylinder(10, 30).Faces() if f.geomType() == "CYLINDER")
f4 = os.path.join(tempfile.gettempdir(), "uitest_gsd_tools2_offset.step"); cq.exporters.export(cylf, f4)
sid, S = load(f4)
look((0, 0, 15), (80, -90, 70), (0, 0, 1), 1.0)
w.set_pick("face"); click((10, 0, 15))
check("④ 3D 누르기로 원통 면", len(w.gsd_sel) == 1 and w.gsd_sel[0][1] == "face", str(w.gsd_sel))
p.offd.setValue(3.0); tb["곡면 띄우기"].click(); QTest.qWait(400)
o = w.doc["gsd"][-1]; sh, msg = w.gsd_built[o["id"]]
check("④ 밖으로 +3 → 반지름 13 원통(넓이 2π·13·30)", sh is not None and abs(sh.Area() - 2 * math.pi * 13 * 30) < 1.0 and w.gsd_level[o["id"]] == "ok", msg)
p.toggle(o["id"]); QTest.qWait(200)   # +3 결과는 숨겨 빨간 점이 보이게
w.gsd_sel = []; click((10, 0, 15))
if not w.gsd_sel or w.gsd_sel[-1][0] != sid:
    w.gsd_sel = [(sid, "face", 0)]
p.offd.setValue(-12.0); tb["곡면 띄우기"].click(); QTest.qWait(400)
o = w.doc["gsd"][-1]; sh, msg = w.gsd_built[o["id"]]
it = p.list.item(p.list.count() - 1)
check("④ 안으로 −12(반지름 10 보다 큼) → 못 띄움 · 빨간 점 · 목록 빨강", sh is None and "못 띄움" in msg and len(w.gsd_marks.get(o["id"], [])) > 50 and it.foreground().color().red() > 200, msg)
w.save_window_shot(os.path.join(OUT, "gsd_tool8_offset.png"))
print(f"\n화면 시험 {sum(ok)}/{len(ok)} 통과")
sys.exit(0 if all(ok) else 1)
