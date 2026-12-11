# 휴티아 서브디비전 케이지 편집 화면 — 꼭짓점 · 면을 3D 에서 끌어 옮긴다(카티아 Imagine & Shape 「Modify」) (김춘배 2026-12-11, 곽두팔 msg_9046ed46)
# hutia_subd(계산)는 고치지 않는다. 곡면 설계 작업 "subd" 의 params["cage"] 를 이 창에서 고치고 [적용] 하면 트리 작업이 다시 계산된다.
#   - 왼쪽 누르기: 꼭짓점(주황 점) 또는 면(옅은 칸)을 고른다. Ctrl+누르기 = 더하기. 고른 것 위에서 누른 채 끌면 옮겨지고, 빈 곳을 끌면 화면이 돈다.
#   - 끄는 방향: 「화면 평면」(기본) · X · Y · Z · 면 법선. 숫자로 옮기기(dx · dy · dz) · 키우기(배율) · 면 밀어내기 · 주름(꼭짓점 둘 사이 모서리).
#   - 끄는 동안은 매끈한 미리보기(Catmull-Clark 2단)만 다시 그린다. [적용] 때 B-스플라인 극한면으로 계산(hutia_subd.to_shape).
#   - 창 안 되돌리기 · 다시하기(Ctrl+Z · Ctrl+Y). [적용] 한 번이 앱 되돌리기 한 칸.
# 앱에 붙이기: import hutia_subd_cage_ui; hutia_subd_cage_ui.install(app)  — hutia_subd.install(app) 뒤에.
#   곡면 설계 › 만들기 › 「서브디비전 케이지 편집…」, 트리에서 서브디비전 작업을 두 번 누르기 / 오른쪽 단추 「고치기…」 → 이 창.
import copy

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QVBoxLayout, QGridLayout, QPushButton, QLabel, QDoubleSpinBox, QSpinBox, QComboBox,
                               QCheckBox, QGroupBox)
from PySide6.QtGui import QKeySequence, QShortcut
from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor
from vtkmodules.vtkCommonCore import vtkPoints, vtkUnsignedCharArray
from vtkmodules.vtkCommonDataModel import vtkPolyData, vtkCellArray
from vtkmodules.vtkRenderingCore import vtkRenderer, vtkActor, vtkPolyDataMapper, vtkCellPicker
from vtkmodules.vtkInteractionStyle import vtkInteractorStyleTrackballCamera
from vtkmodules.vtkFiltersCore import vtkPolyDataNormals
import vtkmodules.vtkRenderingOpenGL2  # noqa: F401

import hutia_subd as SD

PICK_PX = 12            # 꼭짓점 고르기 반경(화면 픽셀)
DIRS = ("화면 평면", "X", "Y", "Z", "면 법선")
SMOOTH_RGB = (0.45, 0.72, 0.95)
CAGE_RGB = (0.25, 0.25, 0.3)
VERT_RGB = (0.95, 0.5, 0.1)
SEL_RGB = (0.9, 0.1, 0.1)


def _poly(V, F=None, lines=None, verts=None):
    pts = vtkPoints()
    for v in V:
        pts.InsertNextPoint(*map(float, v))
    pd = vtkPolyData(); pd.SetPoints(pts)
    if F is not None:
        ca = vtkCellArray()
        for f in F:
            ca.InsertNextCell(len(f))
            for i in f:
                ca.InsertCellPoint(int(i))
        pd.SetPolys(ca)
    if lines is not None:
        ca = vtkCellArray()
        for a, b in lines:
            ca.InsertNextCell(2); ca.InsertCellPoint(a); ca.InsertCellPoint(b)
        pd.SetLines(ca)
    if verts is not None:
        ca = vtkCellArray()
        for i in verts:
            ca.InsertNextCell(1); ca.InsertCellPoint(i)
        pd.SetVerts(ca)
    return pd


def _actor(pd, rgb, opacity=1.0):
    m = vtkPolyDataMapper(); m.SetInputData(pd)
    a = vtkActor(); a.SetMapper(m); a.GetProperty().SetColor(*rgb); a.GetProperty().SetOpacity(opacity)
    return a


class CageEditor(QDialog):
    """cage: hutia_subd.Cage. on_apply(cage, level, solid) 를 [적용] 때 부른다."""

    def __init__(self, parent, cage, level=3, solid=True, title="서브디비전 케이지 편집", on_apply=None):
        super().__init__(parent)
        self.setWindowTitle(title); self.resize(1000, 700)
        self.cage = SD.Cage.from_dict(cage.to_dict()); self.on_apply = on_apply
        self.sel_v, self.sel_f = [], []          # 고른 꼭짓점 · 면 번호
        self.undo_stack, self.redo_stack = [], []
        self._drag = None                        # 끄는 중: (시작 화면 점, 시작 V 사본, 기준 3D 점)
        self.applied = 0
        lay = QHBoxLayout(self)
        self.vtkw = QVTKRenderWindowInteractor(self); lay.addWidget(self.vtkw, 1)
        self.ren = vtkRenderer(); self.ren.SetBackground(0.93, 0.95, 0.97); self.ren.SetBackground2(0.75, 0.8, 0.88); self.ren.GradientBackgroundOn()
        self.vtkw.GetRenderWindow().AddRenderer(self.ren)
        self.iren = self.vtkw.GetRenderWindow().GetInteractor()
        self.style = vtkInteractorStyleTrackballCamera(); self.iren.SetInteractorStyle(self.style)
        self.picker = vtkCellPicker(); self.picker.SetTolerance(0.002); self.picker.PickFromListOn()
        # 누르기 · 끌기 · 놓기를 화면 돌리기보다 먼저 받는다
        self.style.AddObserver("LeftButtonPressEvent", self._on_press, 10.0)
        self.style.AddObserver("MouseMoveEvent", self._on_move, 10.0)
        self.style.AddObserver("LeftButtonReleaseEvent", self._on_release, 10.0)

        side = QVBoxLayout(); lay.addLayout(side)
        self.info = QLabel(); self.info.setWordWrap(True); self.info.setMinimumWidth(260); side.addWidget(self.info)
        gb = QGroupBox("고르기 · 끌기"); g = QGridLayout(gb); side.addWidget(gb)
        self.mode = QComboBox(); self.mode.addItems(["꼭짓점", "면"]); g.addWidget(QLabel("고를 것"), 0, 0); g.addWidget(self.mode, 0, 1)
        self.dir = QComboBox(); self.dir.addItems(DIRS); g.addWidget(QLabel("끄는 방향"), 1, 0); g.addWidget(self.dir, 1, 1)
        self.sym = QCheckBox("X 대칭(맞은편 꼭짓점도 같이)"); g.addWidget(self.sym, 2, 0, 1, 2)
        b = QPushButton("모두 고르기 풀기"); b.clicked.connect(self.clear_sel); g.addWidget(b, 3, 0, 1, 2)

        gb = QGroupBox("숫자로"); g = QGridLayout(gb); side.addWidget(gb)
        self.dx, self.dy, self.dz = (self._spin(-1e4, 1e4, 0.0) for _ in range(3))
        for i, (t, w) in enumerate((("dx", self.dx), ("dy", self.dy), ("dz", self.dz))):
            g.addWidget(QLabel(t), 0, i * 2); g.addWidget(w, 0, i * 2 + 1)
        b = QPushButton("옮기기"); b.clicked.connect(lambda: self.move_sel(self.dx.value(), self.dy.value(), self.dz.value())); g.addWidget(b, 1, 0, 1, 6)
        self.sc = self._spin(0.01, 100, 1.2); g.addWidget(QLabel("배율"), 2, 0); g.addWidget(self.sc, 2, 1, 1, 2)
        b = QPushButton("키우기"); b.clicked.connect(lambda: self.scale_sel(self.sc.value())); g.addWidget(b, 2, 3, 1, 3)
        self.ex = self._spin(-1e4, 1e4, 10.0); g.addWidget(QLabel("밀어내기"), 3, 0); g.addWidget(self.ex, 3, 1, 1, 2)
        b = QPushButton("면 밀어내기"); b.clicked.connect(lambda: self.extrude_sel(self.ex.value())); g.addWidget(b, 3, 3, 1, 3)
        b = QPushButton("주름 켜기/끄기(꼭짓점 둘)"); b.clicked.connect(self.toggle_crease); g.addWidget(b, 4, 0, 1, 6)

        gb = QGroupBox("결과"); g = QGridLayout(gb); side.addWidget(gb)
        self.level = QSpinBox(); self.level.setRange(1, 5); self.level.setValue(int(level)); g.addWidget(QLabel("나누기 단계"), 0, 0); g.addWidget(self.level, 0, 1)
        self.solid = QCheckBox("닫혔으면 입체로"); self.solid.setChecked(bool(solid)); g.addWidget(self.solid, 1, 0, 1, 2)
        self.show_smooth = QCheckBox("매끈한 미리보기"); self.show_smooth.setChecked(True); self.show_smooth.toggled.connect(lambda *_: self.redraw()); g.addWidget(self.show_smooth, 2, 0, 1, 2)
        row = QHBoxLayout()
        for t, fn in (("되돌리기", self.undo), ("다시하기", self.redo)):
            b = QPushButton(t); b.clicked.connect(fn); row.addWidget(b)
        side.addLayout(row)
        row = QHBoxLayout()
        self.apply_btn = QPushButton("적용"); self.apply_btn.setStyleSheet("font-weight:bold;"); self.apply_btn.clicked.connect(self.apply); row.addWidget(self.apply_btn)
        b = QPushButton("적용하고 닫기"); b.clicked.connect(lambda: (self.apply(), self.accept())); row.addWidget(b)
        b = QPushButton("닫기"); b.clicked.connect(self.reject); row.addWidget(b)
        side.addLayout(row); side.addStretch(1)
        QShortcut(QKeySequence.Undo, self, self.undo); QShortcut(QKeySequence.Redo, self, self.redo)
        self.mode.currentIndexChanged.connect(lambda *_: self.clear_sel())

        self._smooth_a = self._cage_a = self._face_a = self._vert_a = self._sel_a = None
        self.redraw(reset=True)
        self.vtkw.Initialize()

    def _spin(self, lo, hi, v):
        w = QDoubleSpinBox(); w.setRange(lo, hi); w.setDecimals(3); w.setValue(v); return w

    # ── 그리기 ──
    def redraw(self, reset=False, smooth=True):
        c = self.cage
        for a in (self._cage_a, self._face_a, self._vert_a, self._sel_a) + ((self._smooth_a,) if smooth else ()):
            if a is not None:
                self.ren.RemoveActor(a)
        if smooth:
            self._smooth_a = None
            if self.show_smooth.isChecked():
                try:
                    V, F, _ = SD.catmull_clark(c.V, c.F, c.creases, 2)
                    nm = vtkPolyDataNormals(); nm.SetInputData(_poly(V, F)); nm.Update()
                    self._smooth_a = _actor(nm.GetOutput(), SMOOTH_RGB, 0.9); self.ren.AddActor(self._smooth_a)
                except Exception as e:   # 망가진 케이지(겹친 면 등)여도 창은 살린다
                    self.info.setText(f"⚠ 미리보기 실패: {e}")
        elif self._smooth_a is not None and self.show_smooth.isChecked():
            V, F, _ = SD.catmull_clark(c.V, c.F, c.creases, 1)   # 끄는 동안은 1단만(빠르게)
            nm = vtkPolyDataNormals(); nm.SetInputData(_poly(V, F)); nm.Update()
            self._smooth_a.GetMapper().SetInputData(nm.GetOutput())
        edges = sorted({SD._ek(f[k], f[(k + 1) % len(f)]) for f in c.F for k in range(len(f))})
        self._cage_a = _actor(_poly(c.V, lines=edges), CAGE_RGB); self._cage_a.GetProperty().SetLineWidth(1.6)
        self._face_a = _actor(_poly(c.V, F=c.F), (0.6, 0.6, 0.7), 0.12)
        self._vert_a = _actor(_poly(c.V, verts=range(len(c.V))), VERT_RGB); self._vert_a.GetProperty().SetPointSize(11); self._vert_a.GetProperty().SetRenderPointsAsSpheres(True)
        for a in (self._face_a, self._cage_a, self._vert_a):
            self.ren.AddActor(a)
        sel_pts, sel_lines = list(self.sel_v), []
        for f in self.sel_f:
            r = c.F[f]; sel_lines += [(r[k], r[(k + 1) % len(r)]) for k in range(len(r))]
        sp = _poly(c.V, lines=sel_lines + [e for e in edges if e in c.creases], verts=sel_pts)
        self._sel_a = _actor(sp, SEL_RGB); self._sel_a.GetProperty().SetPointSize(15); self._sel_a.GetProperty().SetLineWidth(4); self._sel_a.GetProperty().SetRenderPointsAsSpheres(True)
        self.ren.AddActor(self._sel_a)
        self.picker.InitializePickList(); self.picker.AddPickList(self._face_a)
        if reset:
            self.ren.ResetCamera(); self.ren.GetActiveCamera().Elevation(25); self.ren.GetActiveCamera().Azimuth(30); self.ren.ResetCamera()
        self._info()
        self.vtkw.GetRenderWindow().Render()

    def _info(self):
        ck = self.cage.check()
        shut = "닫힘" if ck["closed"] else f"열림(열린 모서리 {ck['open_edges']})"
        s = f"꼭짓점 {len(self.cage.V)} · 면 {len(self.cage.F)} · 주름 {len(self.cage.creases)}(빨간 줄) · {shut}"
        s += f"<br>고름: 꼭짓점 {len(self.sel_v)} · 면 {len(self.sel_f)}"
        s += "<br><span style='color:#555'>고른 것 위에서 끌면 옮김 · 빈 곳을 끌면 화면 돌림 · Ctrl+누르기 = 더하기</span>"
        self.info.setText(s)

    # ── 화면 ↔ 3D ──
    def to_display(self, p):
        self.ren.SetWorldPoint(float(p[0]), float(p[1]), float(p[2]), 1.0); self.ren.WorldToDisplay()
        return self.ren.GetDisplayPoint()

    def to_world(self, x, y, z):
        self.ren.SetDisplayPoint(float(x), float(y), float(z)); self.ren.DisplayToWorld()
        w = self.ren.GetWorldPoint()
        return np.array(w[:3]) / (w[3] if w[3] else 1.0)

    def nearest_vertex(self, x, y):
        best, bd = None, PICK_PX
        for i, v in enumerate(self.cage.V):
            d = self.to_display(v); dd = ((d[0] - x) ** 2 + (d[1] - y) ** 2) ** 0.5
            if dd < bd or (best is not None and abs(dd - bd) < 1e-6 and d[2] < self.to_display(self.cage.V[best])[2]):
                best, bd = i, dd
        return best

    def face_at(self, x, y):
        if self.picker.Pick(x, y, 0, self.ren) and self.picker.GetActor() is self._face_a:
            return self.picker.GetCellId()
        return None

    # ── 고르기(시험도 이것을 부른다 — 화면 좌표는 VTK 픽셀, 아래가 0) ──
    def pick_at(self, x, y, add=False):
        hit = self.nearest_vertex(x, y) if self.mode.currentIndex() == 0 else self.face_at(x, y)
        L = self.sel_v if self.mode.currentIndex() == 0 else self.sel_f
        if not add:
            self.sel_v, self.sel_f = [], []; L = self.sel_v if self.mode.currentIndex() == 0 else self.sel_f
        if hit is not None:
            if hit in L and add:
                L.remove(hit)
            elif hit not in L:
                L.append(hit)
        self.redraw(smooth=False)
        return hit

    def clear_sel(self):
        self.sel_v, self.sel_f = [], []; self.redraw(smooth=False)

    def moving_indices(self):
        idx = list(self.sel_v)
        for f in self.sel_f:
            idx += [i for i in self.cage.F[f] if i not in idx]
        if self.sym.isChecked():   # X 대칭: x 를 뒤집은 자리에 있는 꼭짓점도
            V = np.array(self.cage.V); span = max(np.ptp(V, axis=0).max(), 1.0)
            for i in list(idx):
                m = np.array(self.cage.V[i]) * (-1, 1, 1)
                j = int(np.argmin(np.linalg.norm(V - m, axis=1)))
                if j not in idx and np.linalg.norm(V[j] - m) < 1e-6 * span + 1e-9 and abs(self.cage.V[i][0]) > 1e-9:
                    idx.append(j)
        return idx

    def _mirror_delta(self, i, d):
        if self.sym.isChecked() and i not in self.sel_v and not any(i in self.cage.F[f] for f in self.sel_f):
            return d * (-1, 1, 1)
        return d

    # ── 끌기 ──
    def _push(self):
        self.undo_stack.append(copy.deepcopy(self.cage.to_dict())); self.redo_stack.clear()

    def _dir_vec(self):
        k = self.dir.currentText()
        if k in ("X", "Y", "Z"):
            return np.eye(3)["XYZ".index(k)]
        if k == "면 법선":
            if self.sel_f:
                return np.mean([self.cage.face_normal(f) for f in self.sel_f], axis=0)
            if self.sel_v:   # 꼭짓점이면 둘레 면 법선의 평균
                ns = [self.cage.face_normal(f) for f, r in enumerate(self.cage.F) if any(i in r for i in self.sel_v)]
                n = np.mean(ns, axis=0); return n / (np.linalg.norm(n) or 1)
        return None

    def drag_begin(self, x, y):
        idx = self.moving_indices()
        if not idx:
            return False
        c = np.mean([self.cage.V[i] for i in idx], axis=0)
        self._push(); self._drag = (np.array([x, y], float), copy.deepcopy(self.cage.V), c, self.to_display(c)[2])
        return True

    def drag_to(self, x, y):
        if self._drag is None:
            return
        (x0, y0), V0, c, zd = self._drag
        d = self.to_world(x, y, zd) - self.to_world(x0, y0, zd)   # 기준점 깊이의 화면 평면에서 움직인 만큼
        u = self._dir_vec()
        if u is not None:
            u = u / (np.linalg.norm(u) or 1)
            if self.dir.currentText() in ("X", "Y", "Z", "면 법선"):   # 축으로 묶기: 화면에서 끈 양을 그 축 방향 화면 길이에 맞춘다
                p0, p1 = np.array(self.to_display(c)[:2]), np.array(self.to_display(c + u)[:2])
                su = p1 - p0; L2 = float(su @ su)
                t = float((np.array([x - x0, y - y0]) @ su) / L2) if L2 > 1e-9 else 0.0
                d = u * t
        self.cage.V = copy.deepcopy(V0)
        for i in self.moving_indices():
            dd = self._mirror_delta(i, d)
            self.cage.V[i] = list(np.array(V0[i]) + dd)
        self.redraw(smooth=False)
        return d

    def drag_end(self):
        if self._drag is None:
            return
        moved = self.cage.V != self._drag[1]
        self._drag = None
        if not moved:
            self.undo_stack.pop()
        self.redraw()

    def _on_press(self, obj, ev):
        x, y = self.iren.GetEventPosition(); ctrl = bool(self.iren.GetControlKey())
        if self.mode.currentIndex() == 0:
            hit = self.nearest_vertex(x, y); on_sel = hit is not None and hit in self.sel_v
        else:
            hit = self.face_at(x, y); on_sel = hit is not None and hit in self.sel_f
        if hit is None:
            if not ctrl and (self.sel_v or self.sel_f):
                self.clear_sel()
            self.style.OnLeftButtonDown(); return   # 빈 곳 → 화면 돌리기
        if not on_sel or ctrl:
            self.pick_at(x, y, add=ctrl)
        self.drag_begin(x, y)

    def _on_move(self, obj, ev):
        if self._drag is None:
            self.style.OnMouseMove(); return
        self.drag_to(*self.iren.GetEventPosition())

    def _on_release(self, obj, ev):
        if self._drag is None:
            self.style.OnLeftButtonUp(); return
        self.drag_end()

    # ── 숫자 · 단추 ──
    def move_sel(self, dx, dy, dz):
        idx = self.moving_indices()
        if not idx:
            self.info.setText("먼저 꼭짓점이나 면을 고르세요"); return False
        self._push(); d = np.array([dx, dy, dz], float)
        for i in idx:
            self.cage.move(i, *self._mirror_delta(i, d))
        self.redraw(); return True

    def scale_sel(self, s):
        idx = self.moving_indices()
        if len(idx) < 2:
            self.info.setText("키우기: 꼭짓점 둘 이상이나 면을 고르세요"); return False
        self._push(); self.cage.scale_verts(idx, s); self.redraw(); return True

    def extrude_sel(self, d):
        if not self.sel_f:
            self.info.setText("면 밀어내기: 면을 고르세요(고를 것 = 면)"); return False
        self._push()
        for f in sorted(self.sel_f):
            self.cage.extrude_face(f, d)
        self.redraw(); return True

    def toggle_crease(self):
        if len(self.sel_v) != 2:
            self.info.setText("주름: 모서리 양 끝 꼭짓점 둘을 고르세요"); return False
        a, b = self.sel_v; e = SD._ek(a, b)
        if not any(e == SD._ek(f[k], f[(k + 1) % len(f)]) for f in self.cage.F for k in range(len(f))):
            self.info.setText("주름: 두 꼭짓점이 한 모서리로 이어져 있지 않습니다"); return False
        self._push(); self.cage.crease(a, b, e not in self.cage.creases); self.redraw(); return True

    def undo(self):
        if self.undo_stack:
            self.redo_stack.append(self.cage.to_dict()); self.cage = SD.Cage.from_dict(self.undo_stack.pop()); self.sel_v, self.sel_f = [], []; self.redraw()

    def redo(self):
        if self.redo_stack:
            self.undo_stack.append(self.cage.to_dict()); self.cage = SD.Cage.from_dict(self.redo_stack.pop()); self.sel_v, self.sel_f = [], []; self.redraw()

    def apply(self):
        if self.on_apply is not None:
            self.on_apply(SD.Cage.from_dict(self.cage.to_dict()), self.level.value(), self.solid.isChecked())
        self.applied += 1


# ───────── 앱에 끼우기 ─────────
def open_editor(app, sid=None, cage=None):
    """sid 가 있으면 그 서브디비전 작업을 고치고, 없으면 새 작업(기본 상자 케이지)을 만든다. 창을 돌려준다(시험은 exec 하지 않고 다룬다)."""
    import hutia_gsd_ui as GU
    o = next((x for x in GU._gsd(app) if x["id"] == sid), None) if sid else None
    p = o.get("params", {}) if o else {}
    cg = SD.Cage.from_dict(p["cage"]) if o else (cage or SD.Cage.box())
    state = {"sid": sid}

    def on_apply(c, level, solid):
        prm = {"cage": c.to_dict(), "level": int(level), "solid": bool(solid)}
        if state["sid"] is None:
            GU.show_panel(app); o2 = GU.add_op(app, "subd", [], prm); state["sid"] = o2["id"]
        else:
            app.gsd_panel.edit(state["sid"], prm)
        s, msg = app.gsd_built.get(state["sid"], (None, "?"))
        dlg.info.setText(dlg.info.text() + f"<br><b>적용:</b> {msg}")
    dlg = CageEditor(app, cg, p.get("level", 3), p.get("solid", True), f"서브디비전 케이지 — {o['name']}" if o else "새 서브디비전 곡면", on_apply)
    dlg.state = state
    return dlg


def install(app):
    import hutia_gsd_ui as GU
    if getattr(app, "_subd_cage_ui", False):
        return
    app._subd_cage_ui = True
    SD.install(app)
    p = getattr(app, "gsd_panel", None)
    if p is not None:   # 동료 모듈(역설계 · 두껍게 · FreeStyle)과 같은 방식 — 패널 하나의 edit 를 감싼다
        orig_edit = p.edit

        def edit(sid, values=None):
            o = next((x for x in GU._gsd(app) if x["id"] == sid), None)
            if o is not None and o["op"] == "subd" and values is None:   # 서브디비전은 숫자 창 대신 케이지 창
                d = open_editor(app, sid); app._subd_dlg = d
                if not getattr(app, "testing", False):
                    d.show()
                return o
            return orig_edit(sid, values)
        p.edit = edit

    def new_editor():
        d = open_editor(app); app._subd_dlg = d
        if not getattr(app, "testing", False):
            d.show()
        return d
    app.subd_cage_editor = new_editor
    m = getattr(app, "gsd_make_menu", None)
    if m is not None:
        a = m.addAction("서브디비전 케이지 편집…"); a.triggered.connect(lambda *_: new_editor())
        getattr(app, "gsd_tb_actions", {})["서브디비전 케이지 편집…"] = a
