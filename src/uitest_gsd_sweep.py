# 곡면 설계 화면 시험 4 — ① 3D 스플라인 섞어 누르기 → 누른 순서 그대로 ② 왼쪽 설계 트리 「곡면 묶음」 층 · 오른쪽 단추
# ③ 쓸기(굽은 막대 · 길잡이 둘 · 고정 방향) ④ 곡률 빗 · 이음선 색 (박철중 2026-12-10, 곽두팔 msg_b6b470a1)
# 앱을 처음부터 띄우고 점 · 모서리 · 면은 실제 마우스 누르기(QTest)로 고른다. 기능마다 그림 한 장.
import sys, os, math
sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QToolButton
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
V = cq.Vector

# 시험 자료(STEP) — 굽은 막대: 길(곧게 40 · R15 굽이 · 곧게 45) + 네모 단면 8×4(모서리 4개) / 벌어지는 두 레일 + 둥근 단면 / 이음: 평면 + 접하는 1/4 원통 R10
l1 = cq.Edge.makeLine(V(0, 0, 0), V(40, 0, 0))
arc = cq.Edge.makeThreePointArc(V(40, 0, 0), V(40 + 15 * math.sin(math.pi / 4), 15 - 15 * math.cos(math.pi / 4), 0), V(55, 15, 0))
l2 = cq.Edge.makeLine(V(55, 15, 0), V(55, 60, 0))
rect = cq.Wire.makePolygon([V(0, -4, -2), V(0, 4, -2), V(0, 4, 2), V(0, -4, 2)], close=True).Edges()
P_BAR = os.path.join(EX, "sweep_bent_bar.step"); cq.Compound.makeCompound([l1, arc, l2] + rect).exportStep(P_BAR)
g1 = cq.Edge.makeLine(V(0, -5, 0), V(50, -10, 0)); g2 = cq.Edge.makeLine(V(0, 5, 0), V(50, 10, 0))
prof = cq.Edge.makeThreePointArc(V(0, -5, 0), V(0, 0, 4), V(0, 5, 0))
P_RAIL = os.path.join(EX, "sweep_two_rails.step"); cq.Compound.makeCompound([g1, g2, prof]).exportStep(P_RAIL)
rect_f = lambda pts: cq.Face.makeFromWires(cq.Wire.makePolygon([V(*p) for p in pts], close=True))
flat = rect_f([(-30, 0, 0), (0, 0, 0), (0, 30, 0), (-30, 30, 0)])
arcq = cq.Edge.makeThreePointArc(V(0, 0, 0), V(10 * math.sin(math.pi / 4), 0, 10 - 10 * math.cos(math.pi / 4)), V(10, 0, 10))
quarter = G.extrude_surf(arcq, (0, 1, 0), 30)
P_SEAM = os.path.join(EX, "seam_flat_quarter_cyl.step"); cq.Compound.makeCompound([flat, quarter]).exportStep(P_SEAM)

w = H.Hutia(); w.resize(1500, 980); w.show(); w.testing = True; QTest.qWait(300)
p = w.gsd_panel
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
tb = {b.text(): b for b in w.tabs.widget(w.gsd_tab).findChildren(QToolButton)}
tb.update({t: type("MenuItem", (), {"click": (lambda self, a=a: a.trigger())})() for t, a in w.gsd_tb_actions.items() if t not in tb})   # 묶음 펼침 메뉴에 든 도구도 이름으로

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
def load(path):
    QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (path, "STEP (*.step *.stp)"))
    tb["곡면 넣기"].click(); QTest.qWait(400)
    o = w.doc["gsd"][-1]; return o["id"], w.gsd_built[o["id"]][0]
def last():
    o = w.doc["gsd"][-1]; return o, w.gsd_built[o["id"]][0], w.gsd_built[o["id"]][1]
def shot(name):
    w.rw.Render(); QTest.qWait(150); w.save_window_shot(os.path.join(OUT, name))
def gsd_root():
    root = w.tree.topLevelItem(0)
    return next((root.child(i) for i in range(root.childCount()) if (root.child(i).data(0, Qt.UserRole) or ("",))[0] == "gsdset"), None)

# ───── ① 3D 스플라인: 부품 꼭짓점과 곡면 점을 섞어 누르면 누른 순서 그대로 ─────
w.file_new(); w.add_feature("pad", profile="rect"); QTest.qWait(300)
w.tabs.setCurrentIndex(w.gsd_tab); QTest.qWait(150)
box = w.built[0][0].val(); bb = box.BoundingBox()
C = [v.toTuple() for v in box.Vertices()]
top = sorted([c for c in C if abs(c[2] - bb.zmax) < 1e-6], key=lambda c: (c[0], c[1]))   # 윗면 네 모서리
A, B = top[0], top[3]   # 대각선 두 모서리(부품 꼭짓점)
p.btn["point"].click(); p.pmode.setCurrentIndex(0)
mid = ((A[0] + B[0]) / 2, (A[1] + B[1]) / 2, bb.zmax + 25)
P1 = (A[0] - 15, A[1] + 10, bb.zmax + 12); P2 = (B[0] + 15, B[1] - 10, bb.zmax + 12)
pid = []
for q in (P1, P2):
    p.px.setValue(q[0]); p.py.setValue(q[1]); p.pz.setValue(q[2]); p.apply_btn.click(); QTest.qWait(80); pid.append(w.doc["gsd"][-1]["id"])
look(mid, (mid[0] + 120, mid[1] - 160, mid[2] + 140), (0, 0, 1), 1.1)
w.set_pick("vertex"); QTest.qWait(50)
order = [P1, A, P2, B]   # 곡면 점 → 부품 → 곡면 점 → 부품
click(order[0]); [click(q, Qt.ControlModifier) for q in order[1:]]
sel = GU.selection(w)
got = [("gsd", r["id"]) if r["src"] == "gsd" else ("part", r["idx"]) for r in sel]
check("① 섞어 고름 — 넷 다 골라짐(부품 2 · 곡면 2)", len(sel) == 4 and sum(r["src"] == "part" for r in sel) == 2, str(got))
check("① selection() 이 누른 순서 그대로(곡면 · 부품 · 곡면 · 부품)", [r["src"] for r in sel] == ["gsd", "part", "gsd", "part"], str(got))
p.btn["spline"].click(); QTest.qWait(200)
o_sp, sp, msg = last()
D = G._dense(sp, 800)[0]
idx = [int(np.argmin(np.linalg.norm(D - np.array(q), axis=1))) for q in order]
dist = [float(np.min(np.linalg.norm(D - np.array(q), axis=1))) for q in order]
check("① 3D 스플라인 — 네 점을 누른 순서대로 지남", o_sp["op"] == "spline" and max(dist) < 0.05 and idx == sorted(idx) and len(set(idx)) == 4, f"{msg} · 자리 {idx}")
check("① … 입력 참조도 누른 순서(곡면 · 부품 · 곡면 · 부품)", [r["src"] for r in o_sp["inputs"]] == ["gsd", "part", "gsd", "part"])
# 거꾸로 누르면 거꾸로
click(order[3]); [click(q, Qt.ControlModifier) for q in order[2::-1]]
p.btn["spline"].click(); QTest.qWait(200)
o_sp2, sp2, _ = last(); D2 = G._dense(sp2, 800)[0]
idx2 = [int(np.argmin(np.linalg.norm(D2 - np.array(q), axis=1))) for q in order[::-1]]
check("① 거꾸로 누르면 거꾸로 지남", idx2 == sorted(idx2) and len(set(idx2)) == 4, str(idx2))
shot("gsd_sweep0_spline_mixed_order.png")

# ───── ② 왼쪽 설계 트리 「곡면 묶음(Geometrical Set)」 ─────
gs = gsd_root()
kids = [gs.child(i).text(0) for i in range(gs.childCount())] if gs else []
check("② 트리에 「곡면 묶음.1 (Geometrical Set)」 층", gs is not None and gs.text(0).startswith("곡면 묶음.1 (Geometrical Set)"), gs.text(0) if gs else "없음")
check("② … 그 아래 작업이 만든 순서대로(점 · 점 · 스플라인 · 스플라인)", [w.doc["gsd"][i]["name"] in kids[i] for i in range(len(kids))] == [True] * 4 and len(kids) == 4
      and kids[0].startswith("•") and kids[2].startswith("∿"), str(kids))
root = w.tree.topLevelItem(0)
check("② 부품 줄은 그대로 위에, 곡면 묶음은 그 아래", root.child(0).data(0, Qt.UserRole)[0] == "part" and root.indexOfChild(gs) > 0)
it = gs.child(2); w.tree.setCurrentItem(it); w.tree.itemClicked.emit(it, 0); QTest.qWait(100)
check("② 트리 줄 누르기 → 그 곡면 강조 · 이름 표시(앱 부품 처리로 새지 않음)", o_sp["name"] in w.st_sel.text() and w.cur_part == 0, w.st_sel.text())
m = GU.gsd_menu(w, o_sp["id"]); mt = GU.menu_texts(m)
pd_m = w.pd_bench.menu_for(next(root.child(0).child(i) for i in range(root.child(0).childCount()))); pt = GU.menu_texts(pd_m)
check("② 오른쪽 단추 = 고치기 · 숨기기 · 지우기 · 이름 바꾸기 · 여기까지 보기 · 위/아래로(파트 디자인과 같은 줄)",
      mt[:4] == ["고치기…", "숨기기", "지우기", "이름 바꾸기…"] and "여기까지 보기" in mt and "위로 옮기기" in mt and "여기까지 보기" in pt and pt[0] == "고치기…", f"{mt} / 파트: {pt[:6]}")
GU.menu_do(m, "숨기기"); QTest.qWait(150)
check("② 숨기기 → 트리에 (숨김) · 화면에서 빠짐", "(숨김)" in gsd_root().child(2).text(0) and not any(i[0] == o_sp["id"] for i in w.gsd_pick.values()))
GU.menu_do(GU.gsd_menu(w, o_sp["id"]), "보이기"); QTest.qWait(150)
GU.menu_do(GU.gsd_menu(w, pid[1]), "여기까지 보기"); QTest.qWait(200)
g = gsd_root(); t3 = g.child(2).text(0)
check("② 여기까지 보기(점.2) → 뒤 스플라인 둘은 회색 · 안 만듦", "◀ 여기까지 보기" in g.child(1).text(0) and t3.startswith("·") and w.gsd_built[o_sp["id"]][0] is None
      and w.gsd_level[o_sp["id"]] == "off", t3)
shot("gsd_sweep1_tree_rollback.png")
p.btn["point"].click(); p.pmode.setCurrentIndex(0); p.px.setValue(0); p.py.setValue(0); p.pz.setValue(bb.zmax + 40); p.apply_btn.click(); QTest.qWait(150)
ids = [o["id"] for o in w.doc["gsd"]]; new = ids[2]
check("② 여기까지 보기 중 새 점 → 그 자리 바로 뒤에 들어가고 표시도 옮겨감", w.doc["gsd"][2]["op"] == "point" and w.doc.get("gsd_rollback") == new and w.gsd_built[new][0] is not None, str(ids))
GU.menu_do(GU.gsd_menu(w, new), "끝까지 보기"); QTest.qWait(200)
check("② 끝까지 보기 → 모두 다시 만듦(스플라인도)", all(w.gsd_built[i][0] is not None for i in ids) and "gsd_rollback" not in w.doc)
okmv = p.move(o_sp["id"], -1); okmv2 = p.move(o_sp["id"], -1)
check("② 위로 옮기기 — 쓰는 점보다 위로는 못 감(새 점은 넘어감)", okmv and not okmv2 and "옮기지 못함" in p.report.text(), p.report.text())
GU.menu_do(GU.gsd_menu(w, new), "이름 바꾸기…") if False else p.rename(new, "기준점")
check("② 이름 바꾸기 → 트리에 새 이름", any("기준점" in gsd_root().child(i).text(0) for i in range(gsd_root().childCount())))
pi_item = root.child(0); w.tree.itemClicked.emit(pi_item, 0); QTest.qWait(100)
check("② 부품 줄 누르기는 원래대로(부품 이름)", w.doc["parts"][0]["name"] in w.st_sel.text(), w.st_sel.text())

# ───── ③ 쓸기 ─────
w.file_new(); w.tabs.setCurrentIndex(w.gsd_tab); QTest.qWait(100)
sid, S = load(P_BAR)
check("③ 굽은 막대 자료 — 선 7개(길 3 + 네모 4)", S is not None and len(S.Edges()) == 7, str(len(S.Edges()) if S is not None else None))
look((30, 25, 0), (-60, -90, 90), (0, 0, 1), 1.0)
w.set_pick("edge"); QTest.qWait(50)
mids = [e.positionAt(0.5).toTuple() for e in rect]
click(mids[0]); [click(q, Qt.ControlModifier) for q in mids[1:]]
click((20, 0, 0), Qt.ControlModifier)   # 길의 첫 곧은 줄만 누름 → 굽이 · 다음 줄까지 따라감
sel = GU.selection(w)
check("③ 모서리 다섯 누름(네모 4 → 길 1)", len(sel) == 5 and all(r["kind"] == "edge" for r in sel), str([(r["src"], r["idx"]) for r in sel]))
p.btn["sweep"].click(); QTest.qWait(50)
check("③ [쓸기] 입력 칸 = 단면 모서리 수 · 단면 돌림 · 등뼈 칸", p.visible_fields() == ["swprof", "swmode", "swspine"], str(p.visible_fields()))
p.swprof.setValue(4); p.swmode.setCurrentIndex(0); p.apply_btn.click(); QTest.qWait(400)
o, s, msg = last()
pts = np.array([v.toTuple() for v in s.tessellate(0.05, 0.2)[0]]) if s is not None else np.zeros((0, 3))
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
path_w = cq.Wire.assembleEdges([l1, arc, l2])
d = np.array([BRepExtrema_DistShapeShape(cq.Vertex.makeVertex(*map(float, q)).wrapped, path_w.wrapped).Value() for q in pts[::7]])
# 기준 근거: 8×4 단면의 모서리는 길에서 √(4²+2²)=4.472 mm(이론값), 가장 가까운 곳은 짧은 변 가운데 2 mm. 4.48 같은 고정 값은 이론값에 0.008 만 남겨 너무 빡빡했다
# → 이론값 + 허용 오차로 본다(곽두팔 2026-12-10 msg_8a6d6681). 0.01 로 돌려 보니 4.485(+0.013) — 가장 먼 점은 (39.8, −4.0, 2),
#   곧은 줄 → R15 굽이 이음(곡률 0 → 1/15 로 뜀)이다. 단면 41개를 잇는 곡면(ThruSections)이 이음 앞뒤에서 0.01 mm 남짓 부푸는 것이라
#   허용 오차는 0.02 mm(이론값의 0.5 %)로 둔다. 쓸기가 틀리면(단면 돌림 · 크기 잘못) 0.1 mm 넘게 벗어나므로 이 기준으로도 잡힌다
D_CORNER, D_NEAR, TOL = math.hypot(4, 2), 2.0, 0.02
check("③ 굽은 네모 막대 — 길 끝(55,60)까지 쓸림 · 단면 8×4 그대로(길에서 2 ~ √20=4.472 + 0.02) · 면 4장(모서리 날카로움)", o["op"] == "sweep" and s is not None and d.min() > D_NEAR - 0.02 and d.max() < D_CORNER + TOL and len(s.Faces()) == 4
      and np.linalg.norm(pts[np.argmax(pts[:, 1])][:2] - [55, 60]) < 4.5 and abs(pts[:, 2].max() - 2) < 0.02, f"{msg} · 거리 {d.min():.3f}~{d.max():.3f}(모서리 이론값 {D_CORNER:.3f}) · 가장 먼 점 {np.round(pts[::7][np.argmax(d)], 2).tolist() if len(d) else None}")
check("③ … 보고 글(단면 41개 · 길잡이 따라)", "단면 41개" in msg and "길잡이 따라" in msg, msg)
look((30, 25, 0), (-60, -90, 90), (0, 0, 1), 1.0); shot("gsd_sweep2_bent_bar.png")
# 길잡이 둘(벌어지는 레일) — 둥근 단면이 같이 커짐
w.file_new(); w.tabs.setCurrentIndex(w.gsd_tab); QTest.qWait(100)
sid, S = load(P_RAIL)
look((25, 0, 3), (25, -90, 80), (0, 0, 1), 1.2)
E = S.Edges(); ie = lambda e: next(i for i, x in enumerate(E) if x.isSame(e) or np.linalg.norm(np.array(x.Center().toTuple()) - np.array(e.Center().toTuple())) < 1e-6)
click(prof.positionAt(0.5).toTuple()); click(g1.positionAt(0.5).toTuple(), Qt.ControlModifier); click(g2.positionAt(0.5).toTuple(), Qt.ControlModifier)
check("③ 단면 → 길잡이 1 → 길잡이 2 누른 순서", [r["idx"] for r in GU.selection(w)] == [ie(prof), ie(g1), ie(g2)], str([r["idx"] for r in GU.selection(w)]))
p.btn["sweep"].click(); p.swprof.setValue(1); p.apply_btn.click(); QTest.qWait(400)
o, s, msg = last()
tp = np.array([v.toTuple() for v in s.tessellate(0.02, 0.1)[0]]) if s is not None else np.zeros((1, 3))
check("③ 길잡이 둘 — 끝 너비 20 · 높이 8(2배)", s is not None and abs(tp[:, 1].max() - 10) < 0.05 and abs(tp[:, 1].min() + 10) < 0.05 and abs(tp[:, 2].max() - 8) < 0.1 and "2.00배" in msg,
      f"{msg} · y {tp[:, 1].min():.2f}~{tp[:, 1].max():.2f} · z 최대 {tp[:, 2].max():.2f}")
shot("gsd_sweep3_two_rails.png")
# 고정 방향: 나선 길잡이 + 등뼈(Z 축) — 따라 / 고정 비교 (코드로 고름: 누른 차례는 ①에서 봄)
w.file_new(); w.tabs.setCurrentIndex(w.gsd_tab); QTest.qWait(100)
P_HEL = os.path.join(EX, "sweep_helix_guide.step")
cq.Compound.makeCompound([cq.Edge.makeLine(V(0, 0, 0), V(10, 0, 0)), G.helix(80, 40, 10), cq.Edge.makeLine(V(0, 0, 0), V(0, 0, 40))]).exportStep(P_HEL)
sid, S = load(P_HEL); E = S.Edges()
kind = lambda e: "bar" if abs(e.Center().z) < 1e-6 and e.Length() < 10.5 else ("axis" if abs(e.Center().x) < 1e-6 and abs(e.Center().y) < 1e-6 and e.geomType() == "LINE" else "hel")
order_idx = [next(i for i, e in enumerate(E) if kind(e) == k) for k in ("bar", "hel", "axis")]
def pick_list(ix):
    w.gsd_sel = [(sid, "edge", i) for i in ix]; w.sel_items = []
pick_list(order_idx); p.btn["sweep"].click(); p.swprof.setValue(1); p.swspine.setChecked(True); p.swmode.setCurrentIndex(0); p.apply_btn.click(); QTest.qWait(300)
o1, s1, m1 = last()
pick_list(order_idx); p.swmode.setCurrentIndex(1); p.swfix.setCurrentText("X")
check("③ 고정 방향을 고르면 「고정 방향」 칸이 보임", "swfix" in p.visible_fields(), str(p.visible_fields()))
p.apply_btn.click(); QTest.qWait(300)
o2, s2, m2 = last()
check("③ 길잡이 따라 — 단면이 나선 따라 180° 돎 / 고정 X — 안 돎", "180° 돎" in m1 and "등뼈 선" in m1 and "고정 방향 X" in m2 and "돎" not in m2, f"{m1} / {m2}")
w.gsd_panel.toggle(o2["id"]); look((0, 0, 20), (90, -110, 70), (0, 0, 1), 1.1); shot("gsd_sweep4_guide_vs_fixed.png"); w.gsd_panel.toggle(o2["id"])
p.edit(o1["id"], {"mode": "fixed"}) if False else None

# ───── ④ 곡률 빗 · 이음 검사 ─────
w.file_new(); w.tabs.setCurrentIndex(w.gsd_tab); QTest.qWait(100)
sid, S = load(P_SEAM)
look((0, 15, 3), (-50, -70, 60), (0, 0, 1), 1.3)
w.set_pick("face"); QTest.qWait(50)
click((-15, 15, 0)); click(quarter.Center().toTuple(), Qt.ControlModifier)
check("④ 면 두 장 고름(평면 · 1/4 원통)", sum(r["kind"] == "face" for r in GU.selection(w)) == 2, str(GU.selection(w)))
p.seam_by.setCurrentText("등급"); p.btn["이음 검사"].click(); QTest.qWait(300)
r = w.gsd_analysis.get("seam")
check("④ 이음 검사 — 평면 + 접하는 원통 = G1 · 이음선 노랑(곡률 끊김)", r is not None and r["grade"] == "G1" and all(c == (255, 190, 0) for c in r["rgb"]) and "G1" in p.report.text(), p.report.text())
check("④ … 3D 에 이음선 색 선이 그려짐", len(w._gsd_ana) == 1 and w._gsd_ana[0].GetMapper().GetScalarVisibility())
shot("gsd_sweep5_seam_g1.png")
p.seam_by.setCurrentText("꺾임"); click((-15, 15, 0)); click(quarter.Center().toTuple(), Qt.ControlModifier); p.btn["이음 검사"].click(); QTest.qWait(300)
r = w.gsd_analysis.get("seam")
check("④ 색 기준 「꺾임」 — 꺾임 0 이라 초록", r is not None and r["by"] == "꺾임" and all(c[0] < 10 and c[1] > 150 for c in r["rgb"]), str(r["rgb"][:2]) if r else "")
p.seam_by.setCurrentText("등급")
# 위 도구 줄 [이음 검사] 단추도 같은 검사(면 둘이면)
click((-15, 15, 0)); click(quarter.Center().toTuple(), Qt.ControlModifier)
cont_btn = next(b for b, k in w.tool_btns if k == "cont" and w.tabs.widget(w.gsd_tab).isAncestorOf(b))
cont_btn.click(); QTest.qWait(300)
check("④ 도구 줄 [이음 검사] → 이음선 색(면 두 장)", w.gsd_analysis.get("seam") is not None and "이음 G1" in p.report.text(), p.report.text())
# 곡률 빗 — 1/4 원 모서리와 평면 곧은 모서리
w.set_pick("edge"); QTest.qWait(50)
ae = arcq.positionAt(0.5).toTuple()
click(ae); click((-30, 15, 0), Qt.ControlModifier)
p.btn["곡률 빗"].click(); QTest.qWait(300)
c = (w.gsd_analysis or {}).get("comb")
check("④ 곡률 빗 — 원호 R10 은 κ 0.1 고르게, 곧은 선은 0", c is not None and len(c) == 2 and abs(max(x["kmax"] for x in c) - 0.1) < 1e-4
      and min(x["kmax"] for x in c) < 1e-9 and "R 10.0" in p.report.text(), p.report.text())
check("④ … 가시 · 끝 선이 그려짐(곡선마다 2)", len(w._gsd_ana) == 4)
look((0, 0, 5), (0, -120, 10), (0, 0, 1), 1.3); shot("gsd_sweep6_comb.png")
p.btn["색 지우기"].click(); QTest.qWait(100)
check("④ 색 지우기 → 분석 선 지움", len(w._gsd_ana) == 0)
# 굽은 막대 길(굽이 있는 선 사슬)에 곡률 빗 — 곧은 줄 0, 굽이 1/15
w.file_new(); w.tabs.setCurrentIndex(w.gsd_tab); QTest.qWait(100)
sid, S = load(P_BAR); E = S.Edges()
ia = next(i for i, e in enumerate(E) if e.geomType() == "CIRCLE")
pick_list([ia]); res = GU.comb(w)
check("④ 굽이 R15 곡률 빗 — κ 1/15", res is not None and abs(res[0]["kmax"] - 1 / 15) < 1e-4, p.report.text())

print(f"\n화면 시험 {sum(ok)}/{len(ok)} 통과")
sys.exit(0 if all(ok) else 1)
