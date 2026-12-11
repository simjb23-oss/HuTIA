"""서브디비전 케이지 편집 화면 시험(김춘배 2026-12-11) — 실제 창(offscreen 아님). 마우스 누르기 · 끌기 · 놓기를 VTK 상호작용기로 보내 꼭짓점 · 면을 옮긴다."""
import sys, time
import numpy as np
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication.instance() or QApplication(sys.argv)
import hutia_app as A
import hutia_gsd_ui as GU
import hutia_subd_cage_ui as CU
QMessageBox.warning = staticmethod(lambda *a, **k: None); QMessageBox.information = staticmethod(lambda *a, **k: None)
res = []
def ok(name, cond, info=""):
    res.append(bool(cond)); print(("통과 " if cond else "실패 ") + name, info)
t0 = time.time()
w = A.Hutia(); w.testing = True; w.show(); app.processEvents()
CU.install(w)
ok("메뉴 「서브디비전 케이지 편집…」", "서브디비전 케이지 편집…" in w.gsd_tb_actions)

w.gsd_tb_actions["서브디비전 케이지 편집…"].trigger(); d = w._subd_dlg; d.show(); app.processEvents(); d.vtkw.GetRenderWindow().Render()
ok("새 창 = 상자 케이지 8점 6면", len(d.cage.V) == 8 and len(d.cage.F) == 6)

def mouse(kind, x, y, ctrl=0):
    d.iren.SetEventInformation(int(x), int(y), ctrl, 0); d.iren.InvokeEvent(kind); app.processEvents()

# ① 꼭짓점 누르고 끌기(화면 평면)
i = 7; p = d.to_display(d.cage.V[i]); V0 = [list(v) for v in d.cage.V]
mouse("LeftButtonPressEvent", p[0], p[1]); ok("꼭짓점 누르면 골라짐", d.sel_v == [i], d.sel_v)
mouse("MouseMoveEvent", p[0] + 30, p[1] + 20); mouse("MouseMoveEvent", p[0] + 60, p[1] + 40); mouse("LeftButtonReleaseEvent", p[0] + 60, p[1] + 40)
moved = [k for k in range(8) if np.linalg.norm(np.subtract(d.cage.V[k], V0[k])) > 1e-6]
q = d.to_display(d.cage.V[i])
ok("끈 꼭짓점만 옮겨짐", moved == [i], moved)
ok("화면에서 끈 자리로 따라옴(±2px)", abs(q[0] - (p[0] + 60)) < 2 and abs(q[1] - (p[1] + 40)) < 2, (round(q[0] - p[0], 1), round(q[1] - p[1], 1)))
ok("미리보기 곡면 있음", d._smooth_a is not None and d._smooth_a.GetMapper().GetInput().GetNumberOfCells() > 0)

# ② 빈 곳 끌기 = 화면 돌리기(케이지는 그대로)
Vb = [list(v) for v in d.cage.V]; cam0 = d.ren.GetActiveCamera().GetPosition()
mouse("LeftButtonPressEvent", 5, 5); mouse("MouseMoveEvent", 60, 30); mouse("LeftButtonReleaseEvent", 60, 30)
ok("빈 곳 끌기 → 화면만 돎", d.cage.V == Vb and d.cage.V == Vb and d.sel_v == [] and d.ren.GetActiveCamera().GetPosition() != cam0)

# ③ Z 로 묶어 끌기
d.dir.setCurrentText("Z"); i = 4; p = d.to_display(d.cage.V[i]); v0 = list(d.cage.V[i])
mouse("LeftButtonPressEvent", p[0], p[1]); mouse("MouseMoveEvent", p[0] + 25, p[1] + 50); mouse("LeftButtonReleaseEvent", p[0] + 25, p[1] + 50)
dv = np.subtract(d.cage.V[i], v0)
ok("Z 묶기 → Z 만 바뀜", abs(dv[0]) < 1e-9 and abs(dv[1]) < 1e-9 and abs(dv[2]) > 1, dv.round(3))
d.dir.setCurrentText("화면 평면")

# ④ Ctrl 로 둘 고르고 숫자로 옮기기 + X 대칭
d.clear_sel(); pa = d.to_display(d.cage.V[0]); pb = d.to_display(d.cage.V[2])
mouse("LeftButtonPressEvent", pa[0], pa[1]); mouse("LeftButtonReleaseEvent", pa[0], pa[1])
mouse("LeftButtonPressEvent", pb[0], pb[1], ctrl=1); mouse("LeftButtonReleaseEvent", pb[0], pb[1], ctrl=1)
ok("Ctrl+누르기로 둘 고름", sorted(d.sel_v) == [0, 2], d.sel_v)
v1 = list(d.cage.V[1]); d.sym.setChecked(True); d.move_sel(-5, 0, 0)
ok("X 대칭: 맞은편(1번)이 반대로 5 옮김", abs(d.cage.V[1][0] - (v1[0] + 5)) < 1e-9, (v1[0], d.cage.V[1][0]))
d.sym.setChecked(False)

# ⑤ 면 고르기 → 밀어내기
d.mode.setCurrentText("면"); top = 1   # [4,5,7,6] 윗면
c = np.mean([d.cage.V[k] for k in d.cage.F[top]], axis=0); pc = d.to_display(c)
mouse("LeftButtonPressEvent", pc[0], pc[1]); mouse("LeftButtonReleaseEvent", pc[0], pc[1])
ok("면 누르면 골라짐", len(d.sel_f) == 1, d.sel_f)
nv = len(d.cage.V); d.extrude_sel(12.0)
ok("면 밀어내기 → 점 4 · 면 4 늘어남, 여전히 닫힘", len(d.cage.V) == nv + 4 and len(d.cage.F) == 10 and d.cage.check()["closed"])

# ⑥ 면 끌기(면 법선 방향)
d.dir.setCurrentText("면 법선"); f = d.sel_f[0]; n = d.cage.face_normal(f); c = np.mean([d.cage.V[k] for k in d.cage.F[f]], axis=0)
cam = d.ren.GetActiveCamera(); cam.SetFocalPoint(*c); cam.SetPosition(*(c + (n + np.array([0.6, -0.8, 0])) * 150)); cam.SetViewUp(0, 0, 1); d.ren.ResetCameraClippingRange(); d.vtkw.GetRenderWindow().Render()
pc = d.to_display(c); pn = d.to_display(c + n * 10); before = np.array([d.cage.V[k] for k in d.cage.F[f]])
mouse("LeftButtonPressEvent", pc[0], pc[1]); mouse("MouseMoveEvent", pn[0], pn[1]); mouse("LeftButtonReleaseEvent", pn[0], pn[1])
after = np.array([d.cage.V[k] for k in d.cage.F[f]]); mv = (after - before).mean(axis=0)
ok("면을 법선으로 끌기 ≈ 10mm", d.sel_f == [f] and abs(np.dot(mv, n) - 10) < 0.5 and np.linalg.norm(mv - n * np.dot(mv, n)) < 1e-6, mv.round(2))
d.dir.setCurrentText("화면 평면")

# ⑦ 주름 · 되돌리기
d.mode.setCurrentText("꼭짓점"); d.sel_v = [0, 1]; ok("주름 켜기", d.toggle_crease() and len(d.cage.creases) == 1)
n_undo = len(d.undo_stack); d.undo(); ok("되돌리기 → 주름 없어짐", len(d.cage.creases) == 0 and len(d.undo_stack) == n_undo - 1)
d.redo(); ok("다시하기 → 주름", len(d.cage.creases) == 1)

# ⑧ 적용 → 곡면 설계 트리에 「서브디비전 곡면」 작업
d.apply(); app.processEvents(); sid = d.state["sid"]; o = next(x for x in GU._gsd(w) if x["id"] == sid)
s, msg = w.gsd_built[sid]
ok("적용 → 트리 작업 subd + 입체", o["op"] == "subd" and s is not None and hasattr(s, "Volume") and s.Volume() > 0, msg)
vol1 = s.Volume()

# ⑨ 트리에서 다시 고치기 → 케이지 창 → 옮기고 적용 → 다시 계산
d.close(); w._subd_dlg = None
w.gsd_panel.edit(sid); d2 = w._subd_dlg; d2.show(); app.processEvents()
ok("트리 「고치기」 → 케이지 창(같은 케이지)", d2 is not None and d2.cage.to_dict() == o["params"]["cage"])
d2.sel_v = [3]; d2.move_sel(0, 0, 15); d2.apply(); app.processEvents()
s2, msg2 = w.gsd_built[sid]
ok("고친 뒤 같은 작업이 다시 계산(부피 바뀜)", s2 is not None and abs(s2.Volume() - vol1) > 1 and len(GU._gsd(w)) == 1, (round(vol1), round(s2.Volume())))
w.undo() if hasattr(w, "undo") else None; app.processEvents()
o_after = next(x for x in GU._gsd(w) if x["id"] == sid)
ok("앱 되돌리기 한 번 → 고치기 앞으로", o_after["params"]["cage"] != d2.cage.to_dict())
d2.close()
print(f"\n{sum(res)}/{len(res)} 통과 · {time.time() - t0:.1f}s")
sys.exit(0 if all(res) else 1)
