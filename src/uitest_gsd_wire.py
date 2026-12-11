# 곡면 설계 화면 시험 3 — ① 오른쪽 패널 묶음 · 입력 칸 ② 휜 면 · 원통 필렛 · 가변 R ③ 3D 와이어프레임 ④ 투영 · 교차선(따라 바뀜)
# 앱을 처음부터 띄우고 면 · 점은 실제 마우스 누르기(QTest)로 고른다. 기능마다 그림 한 장 (박철중 2026-12-10, 곽두팔 msg_5a4de642)
import sys, os, math
sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QToolButton, QPushButton
from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest
import numpy as np, cadquery as cq
import hutia_app as H, hutia_gsd_ui as GU, hutia_gsd as G

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "docs", "gsd")
EX = os.path.join(HERE, "..", "examples", "gsd")
os.makedirs(OUT, exist_ok=True); os.makedirs(EX, exist_ok=True)
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []
def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)

# 시험 자료(STEP): 원통 + 바닥 · 휜 면 두 장 · 누운 원통
rect = lambda x0, x1, y0, y1, z: cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(x0, y0, z), cq.Vector(x1, y0, z), cq.Vector(x1, y1, z), cq.Vector(x0, y1, z)], close=True))
cylf = next(f for f in cq.Solid.makeCylinder(20, 30).Faces() if f.geomType() == "CYLINDER")
P_CYL = os.path.join(EX, "fillet_cyl_floor.step"); cq.Compound.makeCompound([rect(-50, 50, -50, 50, 0), cylf]).exportStep(P_CYL)
from OCP.TColgp import TColgp_Array2OfPnt
from OCP.gp import gp_Pnt
from OCP.GeomAPI import GeomAPI_PointsToBSplineSurface
from OCP.GeomAbs import GeomAbs_C2
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
def bsurf(fn, us, vs):
    arr = TColgp_Array2OfPnt(1, len(us), 1, len(vs))
    for i, u in enumerate(us):
        for j, v in enumerate(vs):
            arr.SetValue(i + 1, j + 1, gp_Pnt(*map(float, fn(u, v))))
    return cq.Face(BRepBuilderAPI_MakeFace(GeomAPI_PointsToBSplineSurface(arr, 3, 8, GeomAbs_C2, 1e-5).Surface(), 1e-6).Face())
wave = bsurf(lambda u, v: (u, v, 2 * math.sin(u / 15) * math.cos(v / 40)), np.linspace(0, 100, 26), np.linspace(-2, 60, 14))
wall = bsurf(lambda u, v: (u, 4 * math.sin(u / 30) - 6, v), np.linspace(0, 100, 26), np.linspace(-8, 40, 10))
P_CRV = os.path.join(EX, "fillet_curved_pair.step"); cq.Compound.makeCompound([wave, wall]).exportStep(P_CRV)
lyc = next(f for f in cq.Solid.makeCylinder(20, 100, cq.Vector(-10, 0, 0), cq.Vector(1, 0, 0)).Faces() if f.geomType() == "CYLINDER")
P_LYC = os.path.join(EX, "wire_lying_cylinder.step"); cq.Compound.makeCompound([lyc]).exportStep(P_LYC)

w = H.Hutia(); w.resize(1500, 980); w.show(); w.testing = True; QTest.qWait(300)
p = w.gsd_panel
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
tb = {b.text(): b for b in w.tabs.widget(w.gsd_tab).findChildren(QToolButton)}
tb.update({t: type("MenuItem", (), {"click": (lambda self, a=a: a.trigger())})() for t, a in w.gsd_tb_actions.items() if t not in tb})   # 묶음 펼침 메뉴에 든 도구도 이름으로
w.tabs.setCurrentIndex(w.gsd_tab); QTest.qWait(150)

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
def load(path, new=True):
    QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (path, "STEP (*.step *.stp)"))
    if new:
        w.file_new(); w.tabs.setCurrentIndex(w.gsd_tab); QTest.qWait(100)
    tb["곡면 넣기"].click(); QTest.qWait(400)
    o = w.doc["gsd"][-1]; return o["id"], w.gsd_built[o["id"]][0]
def face_idx(S, pred):
    return next(i for i, f in enumerate(S.Faces()) if pred(f))
def last():
    o = w.doc["gsd"][-1]; return o, w.gsd_built[o["id"]][0], w.gsd_built[o["id"]][1]
def visible_buttons():
    return [b.text() for b in p.findChildren(QPushButton) if b.isVisible()]
def shot(name):
    w.rw.Render(); QTest.qWait(150); w.save_window_shot(os.path.join(OUT, name))

# ───── ① 패널 묶음 · 입력 칸 ─────
heads = {k: h.text() for k, (h, b) in p.groups.items()}
check("① 묶음 다섯: 만들기 · 선·점·평면 · 고치기 · 잇기 도구 · 보기", list(heads) == ["make", "wire", "edit", "xf", "mstools", "blendtools", "view"], str(heads))
check("① 만들기 = 채우기 · 잇기 · 늘이기 · 돌출 곡면 · 쓸기 · 필렛 · 띄우기(+곡면 넣기)", [k for k in GU.G_MAKE] == ["multisec", "fill", "blend", "extend", "extrude", "sweep", "fillet2", "offset", "import"])
check("① 고치기 = 나누기 · 자르기 · 붙이기 · 경계 나누기 · 입체로", list(GU.G_EDIT) == ["split", "trim", "join", "split_edge", "solid"])
n_all = len(visible_buttons())
check("① 처음엔 잇기 도구 · 보기가 접혀 있음", not p.groups["blendtools"][1].isVisible() and not p.groups["view"][1].isVisible() and "꼬임 보기" not in visible_buttons(), f"보이는 단추 {n_all}")
p.groups["make"][0].click(); p.groups["wire"][0].click(); p.groups["edit"][0].click(); QTest.qWait(50)
check("① 머리를 누르면 접힘 → 단추가 줄어듦", len(visible_buttons()) <= 2, str(visible_buttons()))
p.groups["make"][0].click(); p.groups["wire"][0].click(); p.groups["edit"][0].click(); QTest.qWait(50)
check("① 아무 단추도 안 골랐으면 입력 칸 없음", p.visible_fields() == [])
w.sel_items = []; w.gsd_sel = []
p.btn["fillet2"].click(); QTest.qWait(50)
check("① [면 이음 필렛] → R · 가변 R · 두 면 자르기만", p.visible_fields() == ["radius", "var_r", "trim"], str(p.visible_fields()))
check("① 고른 것이 없으면 안내만(창 없이) — 「고른 뒤 [적용 ▶]」", "적용" in p.report.text() and p.apply_btn.isVisible(), p.report.text())
p.var_r.setChecked(True); QTest.qWait(30)
check("① 가변 R 켜면 「끝 R」 칸이 나타남", p.visible_fields() == ["radius", "var_r", "radius_end", "trim"], str(p.visible_fields()))
p.var_r.setChecked(False)
p.btn["extrude"].click(); check("① [돌출 곡면] → 방향 · 길이만", p.visible_fields() == ["dir", "length"], str(p.visible_fields()))
p.btn["split"].click(); check("① [나누기] → 입력 칸 없음", p.visible_fields() == [], str(p.visible_fields()))
p.btn["blend"].click(); check("① [잇기] → 당김만 · 잇기 도구 묶음이 펼쳐짐", p.visible_fields() == ["tension"] and p.groups["blendtools"][1].isVisible())
p.groups["blendtools"][0].click()
p.btn["point"].click(); p.pmode.setCurrentIndex(0); QTest.qWait(30)
check("① [점] 좌표 → 점 종류 · x · y · z", p.visible_fields() == ["pmode", "px", "py", "pz"], str(p.visible_fields()))
p.pmode.setCurrentIndex(3); QTest.qWait(30); check("① [점] 면 위 → 점 종류만(자리는 누른 곳)", p.visible_fields() == ["pmode"], str(p.visible_fields()))
p.btn["plane"].click(); p.plmode.setCurrentIndex(2); QTest.qWait(30)
check("① [평면] 각도 → 평면 종류 · 각도 · 크기", p.visible_fields() == ["plmode", "angle", "psize"], str(p.visible_fields()))
n0 = len(w.doc.get("gsd", [])); p.btn["point"].click()
check("① 종류가 있는 단추([점])는 누르기만으로 만들지 않고 [적용 ▶] 을 기다림", len(w.doc.get("gsd", [])) == n0 and "적용" in p.report.text(), p.report.text())
p.btn["plane"].click()
check("① 고른 단추는 파랗게 표시", "1f6fb2" in p.btn["plane"].styleSheet() and p.btn["point"].styleSheet() == "")
shot("gsd_wire0_panel.png")

# ───── ② 필렛: 원통 + 바닥(실제 누르기) ─────
sid, S = load(P_CYL)
look((0, 0, 8), (90, -120, 70), (0, 0, 1), 1.3)
w.set_pick("face"); QTest.qWait(50)
iF = face_idx(S, lambda f: f.geomType() == "PLANE"); iC = face_idx(S, lambda f: f.geomType() == "CYLINDER")
click((35, -30, 0)); click((14.1, -14.1, 15), Qt.ControlModifier)
check("② 3D 누르기로 바닥 · 원통 고름", sorted(w.gsd_sel) == sorted([(sid, "face", iF), (sid, "face", iC)]), str(w.gsd_sel))
p.radius.setValue(5.0); p.var_r.setChecked(False); p.trim.setChecked(True)
p.btn["fillet2"].click(); QTest.qWait(300)
o, sh, msg = last()
fil = next(f for f in sh.Faces() if f.geomType() == "BSPLINE")
check("② 원통+바닥 R5 → 도넛 띠 넓이 · 접선", o["op"] == "fillet2" and abs(fil.Area() - 2 * math.pi * 5 * (25 * math.pi / 2 - 5)) < 2 and "접선 이어짐" in msg, msg)
GU.zebra(w); shot("gsd_wire1_fillet_cylinder_zebra.png")
p.edit(o["id"], {"R": 8.0}); QTest.qWait(300)
fil = next(f for f in w.gsd_built[o["id"]][0].Faces() if f.geomType() == "BSPLINE")
check("② 값 고치기 R5 → R8 — 다시 계산", abs(fil.Area() - 2 * math.pi * 8 * (28 * math.pi / 2 - 8)) < 3, f"{fil.Area():.1f} · {w.gsd_built[o['id']][1]}")

# ───── ② 필렛: 휜 면 두 장 + 가변 R(실제 누르기) ─────
sid, S = load(P_CRV)
look((50, 10, 5), (150, 110, 90), (0, 0, 1), 1.3)
iW = face_idx(S, lambda f: f.Center().z > 10); iV = 1 - iW
click((60, 35, 2 * math.sin(4) * math.cos(35 / 40))); click((40, 4 * math.sin(40 / 30) - 6, 25), Qt.ControlModifier)
check("② 3D 누르기로 물결 바닥 · 휜 벽 고름", sorted(w.gsd_sel) == sorted([(sid, "face", iV), (sid, "face", iW)]), str(w.gsd_sel))
p.btn["fillet2"].click()          # 단추를 누르면 입력 칸이 뜨고(가변 R 은 꺼져 있으니) 바로 만들어짐 → 이번엔 가변 R 을 켜고 [적용]
p.list.setCurrentRow(-1)
w.gsd_sel = [(sid, "face", iV), (sid, "face", iW)]
p.var_r.setChecked(True); p.radius.setValue(3.0); p.radius_end.setValue(7.0); p.apply_btn.click(); QTest.qWait(400)
o, sh, msg = last()
check("② 휜 면 두 장 가변 R3 → 7: 접선 · 면 3장 · 글에 R 3 → 7", o["params"].get("R_end") == 7.0 and len(sh.Faces()) == 3 and "R 3 → 7" in msg and "접선 이어짐" in msg, msg)
f1, f2 = (S.Faces()[iV], S.Faces()[iW])
_, rp = G.shape_fillet(f1, f2, 3.0, R_end=7.0, trim=False)
d1 = max(abs(np.linalg.norm(c - G._proj(f1, c)) - r) for c, r in zip(rp["centers"], rp["radii"]))
check("② 가변 R: 공 중심이 자리마다 두 면에서 R 만큼(0.01 mm 안)", d1 < 0.01 and abs(rp["radii"][0] - 3) < 1e-9 and abs(rp["radii"][-1] - 7) < 1e-9, f"{d1:.5f}")
p.var_r.setChecked(False)
w.doc["gsd"] = [x for x in w.doc["gsd"] if x["id"] != w.doc["gsd"][-2]["id"]] if w.doc["gsd"][-2]["op"] == "fillet2" else w.doc["gsd"]   # 앞서 단추로 바로 만든 R 같은 판은 치움
w.refresh_view(); QTest.qWait(200)
look((50, 0, 5), (110, 140, 70), (0, 0, 1), 1.6)
GU.zebra(w); shot("gsd_wire2_fillet_curved_variable_zebra.png")

# ───── ③ 3D 와이어프레임 ─────
w.file_new(); w.tabs.setCurrentIndex(w.gsd_tab); QTest.qWait(100)
p.btn["point"].click(); p.pmode.setCurrentIndex(0)
P = [(0, 0, 30), (25, 15, 40), (50, -10, 35), (75, 5, 45)]
pid = []
for q in P:
    p.px.setValue(q[0]); p.py.setValue(q[1]); p.pz.setValue(q[2]); p.apply_btn.click(); QTest.qWait(80); pid.append(w.doc["gsd"][-1]["id"])
check("③ 점(좌표) 네 개", [w.doc["gsd"][i]["op"] for i in range(4)] == ["point"] * 4 and all(abs(w.gsd_built[s][0].Z - q[2]) < 1e-9 for s, q in zip(pid, P)))
look((37, 0, 38), (37, -160, 120), (0, 0, 1), 1.2)
w.set_pick("vertex"); QTest.qWait(50)
click(P[0]); [click(q, Qt.ControlModifier) for q in P[1:]]
check("③ 3D 누르기로 점 네 개 차례로 고름", w.gsd_sel == [(s, "vertex", 0) for s in pid], str(w.gsd_sel))
p.btn["spline"].click(); QTest.qWait(200)
o_sp, sp, msg = last()
check("③ 3D 스플라인 — 네 점 지남", o_sp["op"] == "spline" and all(min(np.linalg.norm(G._dense(sp, 600)[0] - np.array(q), axis=1)) < 0.05 for q in P), msg)
click(P[0]); click(P[3], Qt.ControlModifier); p.btn["line"].click(); p.lmode.setCurrentIndex(0); p.apply_btn.click(); QTest.qWait(100)
o_ln, ln, msg = last(); check("③ 선(두 점)", o_ln["op"] == "line" and abs(ln.Length() - math.dist(P[0], P[3])) < 1e-6, msg)
click(P[0]); click(P[1], Qt.ControlModifier); click(P[2], Qt.ControlModifier); p.btn["plane"].click(); p.plmode.setCurrentIndex(0); p.psize.setValue(70); p.apply_btn.click()
QTest.qWait(100); o_p3, pl3, msg = last()
n3 = G.plane_of(pl3)[1]; nn = np.cross(np.subtract(P[1], P[0]), np.subtract(P[2], P[0])); nn = nn / np.linalg.norm(nn)
check("③ 평면(세 점) — 세 점을 지남", o_p3["op"] == "plane" and abs(abs(n3 @ nn) - 1) < 1e-9, msg)
# 바닥 평면 z=0: 점 세 개 더 만들지 않고 띄움으로 — 먼저 xy 평면(세 점)
p.btn["point"].click(); p.pmode.setCurrentIndex(0)
for q in [(0, -40, 0), (80, -40, 0), (0, 40, 0)]:
    p.px.setValue(q[0]); p.py.setValue(q[1]); p.pz.setValue(q[2]); p.apply_btn.click(); QTest.qWait(50)
b3 = [x["id"] for x in w.doc["gsd"][-3:]]
w.gsd_sel = [(s, "vertex", 0) for s in b3]; w.sel_items = []
p.btn["plane"].click(); p.plmode.setCurrentIndex(0); p.psize.setValue(120); p.apply_btn.click(); QTest.qWait(80)
o_xy = w.doc["gsd"][-1]
w.gsd_sel = [(o_xy["id"], "face", 0)]; p.btn["plane"].click(); p.plmode.setCurrentIndex(1); p.pld.setValue(10); p.apply_btn.click(); QTest.qWait(100)
o_off, pof, msg = last(); oo, no = G.plane_of(pof)
check("③ 평면(띄움 10) — z = ±10", o_off["op"] == "plane" and abs(abs(oo[2]) - 10) < 1e-6 and abs(abs(no[2]) - 1) < 1e-9, msg)
w.set_pick("edge"); QTest.qWait(50)
w.gsd_sel = [(o_xy["id"], "face", 0), (o_ln["id"], "edge", 0)]; p.btn["plane"].click(); p.plmode.setCurrentIndex(2); p.angle.setValue(90); p.apply_btn.click(); QTest.qWait(100)
o_ang, pan, msg = last(); na = G.plane_of(pan)[1]; ax = np.subtract(P[3], P[0]); ax = ax / np.linalg.norm(ax)
check("③ 평면(각도 90°, 선 둘레) — 법선이 축에 수직", o_ang["op"] == "plane" and abs(na @ ax) < 1e-6, msg)
w.gsd_sel = [(o_sp["id"], "edge", 0)]; w.gsd_pos[("gsd", o_sp["id"], "edge", 0)] = tuple(sp.positionAt(0.5).toTuple())
p.btn["point"].click(); p.pmode.setCurrentIndex(1); p.ratio.setValue(0.5); p.apply_btn.click(); QTest.qWait(80)
o_pc, pc, msg = last(); check("③ 점(곡선 위 비율 0.5)", o_pc["op"] == "point" and np.linalg.norm(np.array([pc.X, pc.Y, pc.Z]) - np.array(sp.positionAt(0.5).toTuple())) < 1e-6, msg)
w.gsd_sel = [(o_sp["id"], "edge", 0)]; p.btn["line"].click(); p.lmode.setCurrentIndex(1); p.llen.setValue(15); p.apply_btn.click(); QTest.qWait(80)
o_tg, tg, msg = last(); check("③ 선(곡선 접선) 15 mm", o_tg["op"] == "line" and abs(tg.Length() - 15) < 1e-6, msg)
p.btn["helix"].click(); p.pitch.setValue(6); p.height.setValue(30); p.hrad.setValue(8); w.gsd_sel = []
p.apply_btn.click(); QTest.qWait(100)
o_hx, hx, msg = last(); check("③ 나선 피치 6 · 높이 30 · 반지름 8 → 5바퀴", o_hx["op"] == "helix" and abs(hx.Length() - 5 * math.hypot(2 * math.pi * 8, 6)) < 0.5 and "5바퀴" in msg, msg)
w.view_iso(); w.refresh_view(); QTest.qWait(150)
look((40, 0, 25), (140, -170, 140), (0, 0, 1), 1.1)
shot("gsd_wire3_wireframe.png")

# ───── ④ 투영 · 교차선 — 원래 것이 바뀌면 따라 바뀜 ─────
cid, CY = load(P_LYC, new=False)
w.set_pick("face"); QTest.qWait(50)
w.gsd_sel = [(o_sp["id"], "edge", 0), (cid, "face", 0)]
p.btn["project"].click(); p.prdir.setCurrentText("아래로(−Z)"); p.apply_btn.click(); QTest.qWait(200)
o_pr, pr, msg = last()
pts = np.array([e.positionAt(t).toTuple() for e in pr.Edges() for t in np.linspace(0, 1, 15)]) if pr is not None else np.zeros((1, 3))
check("④ 투영(아래로) — 스플라인이 누운 원통 위쪽에 내려앉음", o_pr["op"] == "project" and pr is not None and np.abs(np.hypot(pts[:, 1], pts[:, 2]) - 20).max() < 1e-3 and pts[:, 2].min() > 0, msg)
w.gsd_sel = [(o_sp["id"], "edge", 0), (cid, "face", 0)]; p.btn["project"].click(); p.prdir.setCurrentText("면에 수직"); p.apply_btn.click(); QTest.qWait(200)
o_pn, pn, msg = last()
check("④ 투영(면에 수직) — 원통 위", o_pn["op"] == "project" and pn is not None and max(abs(math.hypot(*e.positionAt(t).toTuple()[1:]) - 20) for e in pn.Edges() for t in np.linspace(0, 1, 9)) < 1e-2, msg)
w.gsd_sel = [(o_off["id"], "face", 0), (cid, "face", 0)]; p.btn["intersect"].click(); QTest.qWait(200)
o_ix, ix, msg = last()
zz = abs(G.plane_of(pof)[0][2])
yv = math.sqrt(400 - zz * zz)
check("④ 교차선: 띄운 평면 ∩ 누운 원통 → 두 줄 y = ±√(400−z²)", o_ix["op"] == "intersect" and ix is not None and len(ix.Edges()) == 2 and all(abs(abs(e.positionAt(0.5).y) - yv) < 1e-3 for e in ix.Edges()), msg)
look((40, 0, 20), (150, -180, 150), (0, 0, 1), 1.0)
shot("gsd_wire4_project_intersect.png")
# 원래 것을 고치면 따라 바뀜: 점 2 를 z 40 → 60, 띄움 10 → 15
before_pr = np.array(pr.Edges()[0].positionAt(0.33).toTuple()); before_len = sum(e.Length() for e in pr.Edges())
p.edit(pid[1], {"z": 60.0, "y": 25.0}); QTest.qWait(400)
sp2 = w.gsd_built[o_sp["id"]][0]; pr2 = w.gsd_built[o_pr["id"]][0]
check("④ 점을 고치면 스플라인이 따라 바뀜(새 자리 지남)", min(np.linalg.norm(G._dense(sp2, 600)[0] - np.array([25, 25, 60]), axis=1)) < 0.05)
check("④ … 투영 선도 따라 바뀜(원통 위 그대로)", pr2 is not None and abs(sum(e.Length() for e in pr2.Edges()) - before_len) > 0.5
      and max(abs(math.hypot(*e.positionAt(t).toTuple()[1:]) - 20) for e in pr2.Edges() for t in np.linspace(0, 1, 9)) < 1e-3, f"{before_len:.1f} → {sum(e.Length() for e in pr2.Edges()):.1f}")
check("④ … 고친 글에 「따라 바뀜」", "따라 바뀜" in p.report.text() and "3D 스플라인" in p.report.text(), p.report.text())
p.edit(o_off["id"], {"d": 15.0}); QTest.qWait(400)
ix2 = w.gsd_built[o_ix["id"]][0]; yv2 = math.sqrt(400 - 15 ** 2)
check("④ 평면 띄움 10 → 15 이면 교차선이 y = ±√175 로 따라감", ix2 is not None and all(abs(abs(e.positionAt(0.5).y) - yv2) < 1e-3 for e in ix2.Edges()), str([round(e.positionAt(0.5).y, 3) for e in ix2.Edges()]) if ix2 is not None else "없음")
w.undo() if hasattr(w, "undo") else None; QTest.qWait(300)
check("④ 되돌리기 → 교차선 다시 ±√300", hasattr(w, "undo") and all(abs(abs(e.positionAt(0.5).y) - yv) < 1e-3 for e in w.gsd_built[o_ix["id"]][0].Edges()))
check("④ 오류 난 작업 없음", all(w.gsd_built[x["id"]][0] is not None for x in w.doc["gsd"]), str([w.gsd_built[x["id"]][1] for x in w.doc["gsd"] if w.gsd_built[x["id"]][0] is None]))
shot("gsd_wire5_follow.png")
print(f"\n화면 시험 {sum(ok)}/{len(ok)} 통과")
sys.exit(0 if all(ok) else 1)
