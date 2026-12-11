# 곡면 설계 화면 시험 6 — 처음부터 끝까지 한 번(작업대 사이 잇기) (박철중 2026-12-10, 곽두팔 msg_cf386f01)
# 사람이 앱에서 하는 차례 그대로: 「곡면 설계」 탭에서 점 → 3D 스플라인(닫힌 선) → 돌출 곡면 → 위 · 아래 채우기 → 입체로 → [부품으로]
# → 「부품 설계」 탭에서 두께 주기(속 비우기) · 구멍 · 필렛 → 다시 「곡면 설계」 탭에서 점 하나를 고치면 입체 · 구멍 · 필렛까지 따라 바뀌는지.
# 점 · 모서리 · 면은 실제 마우스 누르기(QTest), 단추도 실제 단추를 누른다. 그림 docs/gsd/gsd_e2e*.png
import sys, os, math, time
sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from PySide6.QtWidgets import QApplication, QMessageBox, QToolButton
from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest
import numpy as np, cadquery as cq
import hutia_app as H, hutia_gsd_ui as GU, hutia_gsd as G, hutia_model as M

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "docs", "gsd")
os.makedirs(OUT, exist_ok=True)
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []
def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)

w = H.Hutia(); w.resize(1500, 980); w.show(); w.testing = True; QTest.qWait(300)
p = w.gsd_panel
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)   # 필렛: 「모든 모서리에 걸까요?」 → 예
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
def last():
    o = w.doc["gsd"][-1]; return o, w.gsd_built[o["id"]][0], w.gsd_built[o["id"]][1]
def shot(name):
    w.rw.Render(); QTest.qWait(150); w.save_window_shot(os.path.join(OUT, name))
def part_btn(key):
    return next(b for b, k in w.tool_btns if k == key and w.tabs.widget(w.wb_keys.index("wb_part")).isAncestorOf(b))
def body():
    return w.built[pi][0].val() if w.built[pi][0] is not None else None
def holes(s, r=2.5):
    return [f for f in s.Faces() if f.geomType() == "CYLINDER" and abs(f._geomAdaptor().Cylinder().Radius() - r) < 1e-3]

t0 = time.time()
# ───── ① 곡면 설계: 점 → 닫힌 3D 스플라인 ─────
w.file_new(); QTest.qWait(150)
w.tabs.setCurrentIndex(w.gsd_tab); QTest.qWait(150)
check("① 「곡면 설계」 탭을 누르면 오른쪽 곡면 설계 패널이 앞으로", w.dock_gsd.isVisible())
R = [(40, 0), (20, 30), (-20, 30), (-40, 0), (-20, -30), (20, -30)]   # 여섯 점(가운데가 원점)
p.btn["point"].click(); p.pmode.setCurrentIndex(0); pid = []
for x, y in R:
    p.px.setValue(x); p.py.setValue(y); p.pz.setValue(0); p.apply_btn.click(); QTest.qWait(60); pid.append(w.doc["gsd"][-1]["id"])
check("① 점 여섯 개(값 창 [적용 ▶])", len(pid) == 6 and all(w.gsd_built[i][0] is not None for i in pid))
look((0, 0, 0), (0, 0, 200), (0, 1, 0), 1.0)   # 위에서
w.set_pick("vertex"); QTest.qWait(50)
click((*R[0], 0)); [click((*q, 0), Qt.ControlModifier) for q in R[1:]]
check("① 점 여섯 개를 차례로 누름", len(GU.selection(w)) == 6, str(len(GU.selection(w))))
p.closed.setChecked(True); p.btn["spline"].click(); QTest.qWait(150)   # 「닫힌 곡선」을 켜 두고 단추
o_sp, sp, msg = last()
check("① 닫힌 3D 스플라인(선)", o_sp["op"] == "spline" and sp is not None and sp.Edges()[0].IsClosed(), msg)

# ───── ② 선 → 곡면: 돌출 곡면 · 위 · 아래 채우기 → 입체로 ─────
look((0, 0, 15), (150, -170, 140), (0, 0, 1), 1.0)
w.set_pick("edge"); QTest.qWait(50)
e0 = sp.Edges()[0]; q_bot = e0.positionAt(0.13).toTuple()
p.btn["extrude"].click(); QTest.qWait(60)   # 아무것도 안 고르고 단추 → 입력 칸만 뜸
check("② 돌출 곡면 단추 → 입력 칸(방향 · 길이)만 보임", p.visible_fields() == ["dir", "length"], str(p.visible_fields()))
p.dir.setCurrentText("Z"); p.length.setValue(30.0)
click(q_bot); p.apply_btn.click(); QTest.qWait(150)
o_ex, ex, msg = last()
check("② 돌출 곡면 Z 30 mm(선을 눌러 고름)", o_ex["op"] == "extrude" and ex is not None and abs(max(v.Z for v in ex.Vertices()) - 30) < 1e-6 and abs(min(v.Z for v in ex.Vertices())) < 1e-6, msg)
# 아래 채우기: 바닥 스플라인(보라 선 아래 곡면 가장자리), 위 채우기: 돌출 곡면 윗가장자리
p.cont.setCurrentText("G0")
click(q_bot); p.btn["fill"].click(); QTest.qWait(150)
o_f1, f1, msg1 = last()
q_top = (q_bot[0], q_bot[1], 30.0)
click(q_top); p.btn["fill"].click(); QTest.qWait(150)
o_f2, f2, msg2 = last()
check("② 아래 · 위 채우기(평평한 면)", o_f1["op"] == "fill" and o_f2["op"] == "fill" and f1 is not None and f2 is not None
      and abs(f1.Center().z) < 1e-6 and abs(f2.Center().z - 30) < 1e-6, f"{msg1} / {msg2}")
w.set_pick("face"); QTest.qWait(50)
side_pt = e0.positionAt(0.6).toTuple(); side_pt = (side_pt[0], side_pt[1], 15.0)
click(side_pt); click((0, 0, 30), Qt.ControlModifier)
look((0, 0, 15), (150, -170, -140), (0, 0, 1), 1.0)   # 밑에서 보고 바닥 면 더 누르기
click((0, 0, 0), Qt.ControlModifier)
kinds = sorted(r["id"] for r in GU.selection(w))
check("② 옆 · 위 · 아래 면 세 장을 눌러 고름", kinds == sorted([o_ex["id"], o_f1["id"], o_f2["id"]]), str(kinds))
tb["입체로"].click(); QTest.qWait(250)
o_sol, sol, msg = last()
v0 = sol.Volume() if sol is not None and sol.Solids() else 0
check("② 입체로 → 닫힌 입체", o_sol["op"] == "join" and v0 > 1000, msg)
look((0, 0, 15), (150, -170, 140), (0, 0, 1), 1.0)
shot("gsd_e2e0_surface_solid.png")

# ───── ③ [부품으로] → 부품 설계: 두께 · 구멍 · 필렛 ─────
w.gsd_sel = [(o_sol["id"], "face", 0)]
tb["부품으로"].click(); QTest.qWait(300)
pi = w.cur_part; part = w.doc["parts"][pi]
check("③ [부품으로] → 부품 첫 작업 「곡면 입체」 · 「부품 설계」 탭으로 넘어감",
      part["features"] and part["features"][0]["type"] == "gsd_body" and w.wb_keys[w.tabs.currentIndex()] == "wb_part" and body() is not None
      and abs(body().Volume() - v0) < 1e-3 * v0, f"{part['name']} · {[f['name'] for f in part['features']]}")
part_btn("shell").click(); QTest.qWait(300)
v_sh = body().Volume() if body() is not None else 0
check("③ 두께 주기(속 비우기 2 mm, 윗면 열림)", part["features"][-1]["type"] == "shell" and not w.built[pi][1] and 0 < v_sh < 0.5 * v0,
      f"{v_sh:.0f} / {v0:.0f} mm³ · 오류 {w.built[pi][1]}")
part_btn("hole").click(); QTest.qWait(300)
fh = part["features"][-1]
check("③ 구멍(지름 5, 가운데) — 바닥에 뚫림", fh["type"] == "hole" and not w.built[pi][1] and len(holes(body())) >= 1, f"오류 {w.built[pi][1]}")
part_btn("fillet").click(); QTest.qWait(400)
ff = part["features"][-1]
if ff["type"] == "fillet" and abs(ff["params"]["r"] - 0.5) > 1e-9:   # 오른쪽 속성 창처럼 값 바꾸기
    w.push_undo(); ff["params"]["r"] = 0.5; w.rebuild_all(); QTest.qWait(300)
nf0 = len(body().Faces()) if body() is not None else 0
check("③ 필렛(모든 모서리 R 0.5)", ff["type"] == "fillet" and ff["id"] not in w.built[pi][1] and body() is not None and len(holes(body())) >= 1,
      f"면 {nf0} · 오류 {w.built[pi][1]} · 경고 {part.get('_warn')}")
bb0 = body().BoundingBox(); vol0 = body().Volume(); h0 = holes(body())
look((0, 0, 15), (150, -170, 140), (0, 0, 1), 1.0)
shot("gsd_e2e1_part_shell_hole_fillet.png")

# ───── ④ 곡면 묶음의 점 하나를 고치면 입체 · 구멍 · 필렛까지 따라 바뀐다 ─────
w.tabs.setCurrentIndex(w.gsd_tab); QTest.qWait(150)
row = next(i for i in range(p.list.count()) if p.list.item(i).data(Qt.UserRole) == pid[0])
check("④ 곡면 묶음 목록에 첫 점(값 고치기는 두 번 누르기)", row == 0)
p.edit(pid[0], {"x": 55.0}); QTest.qWait(400)   # 두 번 누르기 창의 [OK] 와 같은 길(값 넣고 확인)
bb1 = body().BoundingBox(); vol1 = body().Volume(); h1 = holes(body())
errs = w.built[pi][1]
check("④ 점 x 40 → 55: 곡면 · 입체가 바뀜(부품 x 끝이 15 mm 늘어남)", abs((bb1.xmax - bb0.xmax) - 15) < 1.0, f"xmax {bb0.xmax:.2f} → {bb1.xmax:.2f}")
check("④ … 부품 작업(곡면 입체 · 두께 · 구멍 · 필렛) 오류 없음", not errs, str(errs))
check("④ … 부피도 따라 바뀜(두께 그대로 벽이 길어짐)", vol1 > vol0 * 1.02, f"{vol0:.0f} → {vol1:.0f} mm³")
check("④ … 구멍이 그대로 있음(지름 5)", len(h1) == len(h0) >= 1, f"{len(h0)} → {len(h1)}")
check("④ … 필렛도 다시 걸림(면 수 비슷)", body() is not None and abs(len(body().Faces()) - nf0) <= max(4, nf0 // 5), f"{nf0} → {len(body().Faces())}")
o_sol2 = next(o for o in w.doc["gsd"] if o["id"] == o_sol["id"])
check("④ 곡면 입체 자체도 바뀜(곡면 묶음 쪽)", w.gsd_built[o_sol2["id"]][0].Volume() > v0 * 1.05)
look((0, 0, 15), (150, -170, 140), (0, 0, 1), 1.0)
shot("gsd_e2e2_after_point_edit.png")
# 되돌리기 → 다시 원래 모양
w.undo(); QTest.qWait(400)
bb2 = body().BoundingBox()
check("④ 되돌리기(Ctrl+Z) → 부품도 원래 크기로", abs(bb2.xmax - bb0.xmax) < 0.05, f"{bb2.xmax:.2f}")
# 저장 → 열기 해도 이어짐
path = os.path.join(OUT, "..", "..", "examples", "gsd", "e2e_gsd_part.hutia"); os.makedirs(os.path.dirname(path), exist_ok=True)
M.save(w.doc, path); w.file_new(); QTest.qWait(100)
w.doc = M.load(path); w.rebuild_all(); QTest.qWait(400)
pi = next(i for i, q in enumerate(w.doc["parts"]) if q["features"] and q["features"][0]["type"] == "gsd_body")
check("④ 저장 → 열기 해도 곡면 입체 부품이 다시 만들어짐", body() is not None and not w.built[pi][1] and abs(body().Volume() - vol0) < 1e-3 * vol0, f"{body().Volume() if body() else None}")
print(f"걸린 시간 {time.time() - t0:.1f}초")
print(f"합계 {sum(ok)}/{len(ok)}")
sys.exit(0 if all(ok) else 1)
