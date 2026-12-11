# 곡면 설계 화면 시험 5 — ① 다중 단면 곡면(단면 3개 + 길잡이 + 맞춤점, 꼬임 · 접힘 검사) ② 옮기기 · 돌리기 · 대칭 · 크기(원본 따라 바뀌는 사본)
# (박철중 2026-12-10, 곽두팔 msg_cf386f01) 앱을 처음부터 띄우고 단면 · 점은 실제 마우스 누르기(QTest)로 고른다. 그림 docs/gsd/gsd_ms*.png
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
EL = [(30, 20, 0), (22, 16, 30), (28, 24, 60)]   # 단면 타원(가로 a, 세로 b, 높이 z)
def ell(a, b, z, n=24):
    return cq.Edge.makeSpline([V(a * math.cos(2 * math.pi * i / n), b * math.sin(2 * math.pi * i / n), z) for i in range(n)], periodic=True)
def on(k, deg):
    a, b, z = EL[k]; t = math.radians(deg); return (a * math.cos(t), b * math.sin(t), z)
secs = [ell(*e) for e in EL]
P_SEC = os.path.join(EX, "multisec_3_sections.step"); cq.Compound.makeCompound(secs).exportStep(P_SEC)
guide = cq.Edge.makeSpline([V(30, 0, 0), V(36, 0, 15), V(22, 0, 30), V(33, 0, 45), V(28, 0, 60)])
P_GD = os.path.join(EX, "multisec_guide.step"); cq.Compound.makeCompound([guide]).exportStep(P_GD)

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
def hide(sid):
    GU.menu_do(GU.gsd_menu(w, sid), "숨기기"); QTest.qWait(150)
def dist_to(face, q):
    return face.distance(cq.Vertex.makeVertex(*q)) if hasattr(face, "distance") else face.distanceTo(V(*q))
def near(face, pts):
    return max(cq.Vertex.makeVertex(*q).distance(face) for q in pts)
def sec_idx(r):   # 고른 모서리가 어느 단면인가(높이로)
    e = GU.resolve(w, r)[0]; z = e.Center().z
    return min(range(3), key=lambda k: abs(EL[k][2] - z))

# ───── 도구 줄: 옛 「곡면 로프트」 → 값 창 방식 「다중 단면 곡면」 ─────
check("0 도구 줄에 「다중 단면 곡면」 단추 · 옛 「곡면 로프트」 단추는 없음", "다중 단면 곡면" in tb and not any("로프트" in t for t in tb), str([t for t in tb if "단면" in t or "로프트" in t]))
check("0 「옮기기 · 대칭」 메뉴(옮기기 · 돌리기 · 대칭 · 크기) · [부품으로] 단추", [a.text() for a in w.gsd_xf_menu.actions()] == ["옮기기", "돌리기", "대칭", "크기"] and "부품으로" in tb)

# ───── ① 다중 단면 곡면 ─────
w.file_new(); w.tabs.setCurrentIndex(w.gsd_tab); QTest.qWait(100)
sid, S = load(P_SEC)
check("① 단면 자료 — 닫힌 타원 3개", S is not None and len(S.Edges()) == 3)
look((0, 0, 30), (-40, -230, 140), (0, 0, 1), 1.0)
w.set_pick("edge"); QTest.qWait(50)
tb["다중 단면 곡면"].click(); QTest.qWait(80)
check("① 단추 → 값 창: 「단면 수」 칸 · 다중 단면 도구 펼침 · [적용 ▶] 기다림", p.cur == "multisec" and p.visible_fields() == ["msn"]
      and p.groups["mstools"][1].isVisible() and p.apply_btn.isVisible(), str(p.visible_fields()))
# 단면 셋을 차례로(앞쪽 −100° 자리)
click(on(0, -100)); click(on(1, -100), Qt.ControlModifier); click(on(2, -100), Qt.ControlModifier)
sel = GU.selection(w)
check("① 단면 셋을 누른 차례로 고름(아래 → 가운데 → 위)", [sec_idx(r) for r in sel] == [0, 1, 2], str([sec_idx(r) for r in sel]))
p.msn.setValue(0); p.apply_btn.click(); QTest.qWait(300)
o1, f1, msg1 = last(); lv1 = w.gsd_level[o1["id"]]
pts = [e.positionAt(t / 12).toTuple() for e in secs for t in range(12)]
check("① 다중 단면 곡면 — 세 단면을 모두 지남(0.01 mm 안) · 꼬임 · 접힘 없음(초록)", o1["op"] == "multisec" and f1 is not None and near(f1, pts) < 0.01 and lv1 == "ok"
      and "꼬임 · 접힘 없음" in msg1, f"{msg1} · 최대 거리 {near(f1, pts) if f1 is not None else None}")
shot("gsd_ms0_three_sections.png")
hide(o1["id"])
# 길잡이 더하기: 단면 셋 + 길잡이(단면 수 3)
gid, Gd = load(P_GD)
look((0, 0, 30), (-40, -230, 140), (0, 0, 1), 1.0)
tb["다중 단면 곡면"].click(); QTest.qWait(50)
click(on(0, -100)); click(on(1, -100), Qt.ControlModifier); click(on(2, -100), Qt.ControlModifier)
gq = guide.positionAt(0.25).toTuple(); click(gq, Qt.ControlModifier)
sel = GU.selection(w)
check("① 단면 셋 + 길잡이 하나를 누름", len(sel) == 4 and sel[-1]["id"] == gid, str([(r["id"], r["idx"]) for r in sel]))
p.msn.setValue(3); p.apply_btn.click(); QTest.qWait(400)
o2, f2, msg2 = last(); rp2 = w.gsd_ms[o2["id"]]
gp = [guide.positionAt(t / 20).toTuple() for t in range(21)]
check("① 길잡이 — 면이 길잡이 선 위를 지남(0.05 mm 안) · 단면도 지남", f2 is not None and near(f2, gp) < 0.05 and near(f2, pts) < 0.05 and w.gsd_level[o2["id"]] == "ok",
      f"{msg2} · 길잡이 거리 {near(f2, gp) if f2 is not None else None}")
check("① … 길잡이 없을 때와 모양이 다름(가운데 x 끝이 길잡이 따라 불룩)", f2 is not None and f2.BoundingBox().xmax > f1.BoundingBox().xmax + 3,
      f"{f1.BoundingBox().xmax:.1f} → {f2.BoundingBox().xmax:.1f}")
shot("gsd_ms1_guide.png")
hide(o2["id"])
# 맞춤점: 엇갈린 짝(아래 −100°, 가운데 +50°, 위 −100°) → 꼬임 보기 빨강
look((0, 0, 30), (-40, -230, 140), (0, 0, 1), 1.0)
tb["다중 단면 곡면"].click(); QTest.qWait(50)
click(on(0, -100)); click(on(1, 50), Qt.ControlModifier); click(on(2, -100), Qt.ControlModifier)
csel = GU.selection(w)
check("① 엇갈린 맞춤점 — 단면마다 한 자리씩 누름", [sec_idx(r) for r in csel] == [0, 1, 2] and all(r.get("pos") for r in csel), str([sec_idx(r) for r in csel]))
p.btn["단면 맞춤점"].click(); QTest.qWait(50)
check("① [단면 맞춤점] → 1개 · 고른 것 비움", len(p.couplings) == 1 and p.ms_info.text() == "단면 맞춤점 1개" and not GU.selection(w))
click(on(0, -100)); click(on(1, -100), Qt.ControlModifier); click(on(2, -100), Qt.ControlModifier)
rp = p.btn["꼬임 · 접힘 보기"].click(); QTest.qWait(300)
rpv = getattr(p, "last_ms", None)
nred = len(getattr(w, "_gsd_prev", []))
check("① 꼬임 · 접힘 보기 → 꼬임 잡힘(빨강 짝 선)", rpv is not None and rpv["twist"] and "꼬임" in p.report.text() and "color:#c0392b" in p.report.styleSheet() and nred >= 1,
      p.report.text())
shot("gsd_ms2_twist_preview.png")
p.apply_btn.click(); QTest.qWait(300)
o3, f3, msg3 = last()
it = next(p.list.item(i) for i in range(p.list.count()) if p.list.item(i).data(Qt.UserRole) == o3["id"])
check("① 그대로 [적용 ▶] → 만들되 빨강(꼬임 · 접힘 글)", o3["op"] == "multisec" and w.gsd_level[o3["id"]] == "bad" and "꼬임" in msg3
      and it.foreground().color().name() == "#ff0000", msg3)
hide(o3["id"])
# 바른 맞춤점 두 개(−100° 끼리, +80° 끼리) → 초록
for deg in (-100, 80):
    click(on(0, deg)); click(on(1, deg), Qt.ControlModifier); click(on(2, deg), Qt.ControlModifier)
    p.btn["단면 맞춤점"].click(); QTest.qWait(50)
click(on(0, -100)); click(on(1, -100), Qt.ControlModifier); click(on(2, -100), Qt.ControlModifier)
p.btn["꼬임 · 접힘 보기"].click(); QTest.qWait(300)
check("① 바른 맞춤점 2개 → 꼬임 보기 초록", p.last_ms is not None and not p.last_ms["twist"] and not p.last_ms["fold"] and "color:#1e7d32" in p.report.styleSheet(), p.report.text())
p.apply_btn.click(); QTest.qWait(300)
o4, f4, msg4 = last()
cpts = [on(k, d) for k in range(3) for d in (-100, 80)]
check("① 맞춤점 2개로 만듦 — 초록 · 맞춤점에서 면이 그 점을 지남", w.gsd_level[o4["id"]] == "ok" and "맞춤점 2" in msg4 and near(f4, cpts) < 0.01, msg4)
gs = GU.tree_item(w, o4["id"])
check("① 왼쪽 트리 곡면 묶음에 「다중 단면 곡면.N」", gs is not None and "다중 단면 곡면" in gs.text(0), gs.text(0) if gs else "없음")
shot("gsd_ms3_couplings_ok.png")

# ───── ② 옮기기 · 돌리기 · 대칭 · 크기 ─────
w.set_pick("face"); QTest.qWait(50)
bb4 = f4.BoundingBox()
def pick_ms():
    look((0, 0, 30), (-40, -230, 140), (0, 0, 1), 1.0)
    q = f4.positionAt(0.75, 0.5).toTuple() if hasattr(f4, "positionAt") else on(1, -90)
    click(q)
    return GU.selection(w)
w.gsd_xf_menu.actions()[0].trigger(); QTest.qWait(50)
check("② 옮기기 → 입력 칸 dx · dy · dz", p.cur == "translate" and p.visible_fields() == ["xmode", "xdx", "xdy", "xdz"], str(p.visible_fields()))
s_ = pick_ms(); p.xdx.setValue(80); p.xdy.setValue(0); p.xdz.setValue(0); p.apply_btn.click(); QTest.qWait(250)
ot, ft, mt = last()
check("② 옮기기 x +80 → 사본(원본은 그대로 보임)", ot["op"] == "translate" and ft is not None and abs(ft.Center().x - f4.Center().x - 80) < 1e-6
      and o4["id"] not in w.gsd_hidden, mt)
hide(ot["id"])
w.gsd_xf_menu.actions()[1].trigger(); QTest.qWait(50)
s_ = pick_ms(); p.xaxis.setCurrentText("Z"); p.xangle.setValue(90); p.apply_btn.click(); QTest.qWait(250)
orr, fr, mr = last()
check("② 돌리기 Z 90° → 가로 · 세로가 바뀐 사본", orr["op"] == "rotate" and fr is not None and abs(fr.BoundingBox().xlen - bb4.ylen) < 0.5 and abs(fr.BoundingBox().ylen - bb4.xlen) < 0.5, mr)
hide(orr["id"])
w.gsd_xf_menu.actions()[2].trigger(); QTest.qWait(50)
s_ = pick_ms(); p.xplane.setCurrentText("YZ(X 법선)"); p.apply_btn.click(); QTest.qWait(250)
om, fm, mm = last()
check("② 대칭 YZ → x 가 뒤집힌 사본", om["op"] == "symmetry" and fm is not None and abs(fm.BoundingBox().xmax + bb4.xmin) < 0.5, mm)
hide(om["id"])
w.gsd_xf_menu.actions()[3].trigger(); QTest.qWait(50)
s_ = pick_ms(); p.xfactor.setValue(1.5); p.apply_btn.click(); QTest.qWait(250)
osc, fsc, msc = last()
check("② 크기 1.5배(원점 중심) → 넓이 2.25배", osc["op"] == "scale" and fsc is not None and abs(fsc.Area() / f4.Area() - 2.25) < 1e-3, msc)
for sid_ in (ot["id"], orr["id"], om["id"]):
    GU.menu_do(GU.gsd_menu(w, sid_), "보이기"); QTest.qWait(100)
look((40, 0, 40), (-60, -330, 220), (0, 0, 1), 1.0)
shot("gsd_ms4_transforms.png")
for sid_ in (ot["id"], orr["id"], om["id"]):
    hide(sid_)
# 원본이 바뀌면 사본도: 돌출 곡면(길이 20) → 옮기기 사본 → 원본 길이 35 로 고침
w.set_pick("edge"); look((0, 0, 30), (-40, -230, 140), (0, 0, 1), 1.0)
for sid_ in (o4["id"], osc["id"]):
    hide(sid_)
p.btn["extrude"].click(); p.dir.setCurrentText("Z"); p.length.setValue(20.0)
click(on(2, -100)); p.apply_btn.click(); QTest.qWait(250)
oe, fe, me = last()
w.set_pick("face"); click((on(2, -100)[0], on(2, -100)[1], 70))
w.gsd_xf_menu.actions()[0].trigger(); p.xmode.setCurrentIndex(0); p.xdx.setValue(0); p.xdy.setValue(0); p.xdz.setValue(-100); p.apply_btn.click(); QTest.qWait(250)
oc, fc, mc = last()
check("② 돌출 곡면 → 옮기기 사본(아래로 100)", oe["op"] == "extrude" and oc["op"] == "translate" and oc["inputs"][0]["id"] == oe["id"] and fc is not None
      and abs(max(v.Z for v in fc.Vertices()) - (80 - 100)) < 1e-6, f"{me} / {mc}")
p.edit(oe["id"], {"length": 35.0}); QTest.qWait(300)
fc2 = w.gsd_built[oc["id"]][0]
check("② 원본 길이 20 → 35 로 고치면 사본도 35 로 따라 바뀜", fc2 is not None and abs(max(v.Z for v in fc2.Vertices()) - (95 - 100)) < 1e-6
      and "따라 바뀜" in p.report.text() and oc["name"] in p.report.text(), p.report.text())
p.edit(o4["id"], {"n_sec": 3}); QTest.qWait(200)   # 다중 단면 다시 계산 — 사본 넷도 같이(오류 없이)
check("② 다중 단면을 다시 계산해도 사본 넷 그대로(오류 없음)", all(w.gsd_built[i][0] is not None for i in (ot["id"], orr["id"], om["id"], osc["id"])))
GU.menu_do(GU.gsd_menu(w, oc["id"]), "숨기기") if False else None
shot("gsd_ms5_copy_follows.png")
print(f"합계 {sum(ok)}/{len(ok)}")
sys.exit(0 if all(ok) else 1)
