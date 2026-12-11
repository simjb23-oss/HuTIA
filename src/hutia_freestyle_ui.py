# FreeStyle(제어점 고치기) · 살두께 분석 화면 — 박철중 2026-12-10(곽두팔 msg_4722c64f)
# hutia_gsd_ui.install 끝에서 install(app) 한 번. 앱 파일(hutia_app.py)은 고치지 않는다.
# · FreeStyle: 곡면 설계 작업 「제어점 고치기」(op freestyle) — 고른 면의 제어점 그물을 3D 에 그리고, 점 고르기(3D 누르기 · 번호) → 옮기기,
#   차수 올리기 · 매듭 넣기/줄이기 · 경계 이음 지키기(G0/G1/G2). 값은 작업 params 에 쌓여 원본 곡면을 고치면 다시 계산된다.
# · 살두께: 지금 부품(또는 고른 곡면 입체)을 색 지도로 · 얇은 곳/두꺼운 곳 자리 목록(누르면 그 자리로).
import numpy as np
import cadquery as cq
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QPushButton, QLabel, QDoubleSpinBox, QSpinBox, QComboBox,
                               QListWidget, QListWidgetItem, QDockWidget, QCheckBox)
import hutia_freestyle as FS
import hutia_thickness as TH

LOCK_TEXT = ("없음", "G0", "G1", "G2")
SIDE_TEXT = {"umin": "u 시작", "umax": "u 끝", "vmin": "v 시작", "vmax": "v 끝"}


def _GU():
    import hutia_gsd_ui as GU
    return GU


def _spin(lo, hi, v, dec=3, step=1.0):
    w = QDoubleSpinBox(); w.setRange(lo, hi); w.setDecimals(dec); w.setValue(v); w.setSingleStep(step); return w


# ───────── 곡면 설계 작업 계산(run_op 가 부름) ─────────
def run(app, o):
    GU = _GU()
    f, _ = GU.resolve(app, o["inputs"][0])
    if f is None or not hasattr(f, "Faces") or not f.Faces():
        raise RuntimeError("제어점 고치기: 곡면(면) 하나를 고르세요")
    face = f.Faces()[0] if f.geomType() not in ("BSPLINE", "BEZIER", "PLANE", "CYLINDER", "CONE", "SPHERE", "TORUS", "REVOLUTION", "EXTRUSION", "OFFSET") else f
    out, rep = FS.edit(face, o.get("params", {}))
    getattr(app, "gsd_fs_rep", {}).__setitem__(o["id"], rep)
    keep = rep["keep"]
    bad = [s for s, k in keep.items() if k["gap"] > 1e-4 or (k["lock"] in ("G1", "G2") and k["ang"] > 0.01) or (k["lock"] == "G2" and k["dk"] > 1e-4)]
    txt = (f"차수 {rep['deg'][0]}×{rep['deg'][1]} · 제어점 {rep['poles'][0]}×{rep['poles'][1]} · 옮김 {rep['moved']}"
           + (f" · 이음 지킴 {', '.join(SIDE_TEXT[s] + ' ' + k['lock'] for s, k in keep.items())}" if keep else "")
           + (f" · 잠겨 못 옮김 {sum(1 for x in rep['skipped'] if x[2] == '이음 지킴')}" if rep["skipped"] else ""))
    return out, txt + (f" · ⚠ 이음 어긋남 {bad}" if bad else ""), ("bad" if bad else "ok")


# ───────── 제어점 그물 그리기 ─────────
def _clear_net(app):
    for a in getattr(app, "_fs_actors", []):
        app.ren.RemoveActor(a)
    app._fs_actors = []


def draw_net(app, P, sel=None, locked=()):
    import hutia_vtk as vtk
    _clear_net(app)
    if P is None:
        app.rw.Render(); return
    nu, nv = P.shape[:2]
    pts = vtk.vtkPoints(); lines = vtk.vtkCellArray()
    for i in range(nu):
        for j in range(nv):
            pts.InsertNextPoint(*P[i, j])
    for i in range(nu):
        for j in range(nv):
            k = i * nv + j
            if i + 1 < nu:
                lines.InsertNextCell(2); lines.InsertCellPoint(k); lines.InsertCellPoint(k + nv)
            if j + 1 < nv:
                lines.InsertNextCell(2); lines.InsertCellPoint(k); lines.InsertCellPoint(k + 1)
    pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetLines(lines)
    m = vtk.vtkPolyDataMapper(); m.SetInputData(pd); a = vtk.vtkActor(); a.SetMapper(m)
    a.GetProperty().SetColor(0.35, 0.35, 0.4); a.GetProperty().SetLineWidth(1.2); a.PickableOff(); app.ren.AddActor(a); app._fs_actors.append(a)
    for group, col, size in (([(i, j) for i in range(nu) for j in range(nv) if (i, j) not in locked and (i, j) != sel], (0.1, 0.4, 0.9), 9),
                             ([q for q in locked if q != sel], (0.55, 0.55, 0.55), 7), ([sel] if sel else [], (0.9, 0.1, 0.1), 14)):
        if not group:
            continue
        pp = vtk.vtkPoints(); verts = vtk.vtkCellArray()
        for i, j in group:
            verts.InsertNextCell(1); verts.InsertCellPoint(pp.InsertNextPoint(*P[i, j]))
        q = vtk.vtkPolyData(); q.SetPoints(pp); q.SetVerts(verts)
        mm = vtk.vtkPolyDataMapper(); mm.SetInputData(q); b = vtk.vtkActor(); b.SetMapper(mm)
        b.GetProperty().SetColor(*col); b.GetProperty().SetPointSize(size); b.GetProperty().SetRenderPointsAsSpheres(True); b.PickableOff()
        app.ren.AddActor(b); app._fs_actors.append(b)
    app.rw.Render()


def nearest_on_screen(app, P, x, y, px=25):
    """화면 (x, y) 에서 가장 가까운 제어점 (i, j) — px 화소 안에 없으면 None."""
    ren = app.ren; best, bd = None, px
    for i in range(P.shape[0]):
        for j in range(P.shape[1]):
            ren.SetWorldPoint(*P[i, j], 1.0); ren.WorldToDisplay(); dx, dy, _ = ren.GetDisplayPoint()
            d = ((dx - x) ** 2 + (dy - y) ** 2) ** 0.5
            if d < bd:
                best, bd = (i, j), d
    return best


class FreeStylePanel(QWidget):
    def __init__(self, app):
        super().__init__(app); self.app = app; self.sid = None; self.picking = False
        lay = QVBoxLayout(self); lay.setContentsMargins(6, 6, 6, 6); lay.setSpacing(4)
        lay.addWidget(QLabel("<b>FreeStyle — 제어점 고치기</b><br>곡면 하나를 고르고 [시작] → 제어점을 골라 옮기세요"))
        self.start_btn = QPushButton("고른 곡면으로 시작"); self.start_btn.clicked.connect(self.start); lay.addWidget(self.start_btn)
        self.info = QLabel("고친 곡면 없음"); self.info.setWordWrap(True); lay.addWidget(self.info)
        g = QGridLayout(); lay.addLayout(g)
        self.du, self.dv = QSpinBox(), QSpinBox()
        for w in (self.du, self.dv):
            w.setRange(1, 9)
        g.addWidget(QLabel("차수 u · v"), 0, 0); g.addWidget(self.du, 0, 1); g.addWidget(self.dv, 0, 2)
        b = QPushButton("차수 올리기"); b.clicked.connect(self.set_degree); g.addWidget(b, 0, 3); self.deg_btn = b
        self.ku, self.kv = _spin(0.01, 0.99, 0.5, 2, 0.05), _spin(0.01, 0.99, 0.5, 2, 0.05)
        g.addWidget(QLabel("매듭 자리(0~1)"), 1, 0); g.addWidget(self.ku, 1, 1); g.addWidget(self.kv, 1, 2)
        h = QHBoxLayout(); lay.addLayout(h)
        for t, fn in (("u 매듭 넣기", lambda: self.add_knot("u")), ("v 매듭 넣기", lambda: self.add_knot("v")), ("매듭 줄이기", self.reduce_knots)):
            b = QPushButton(t); b.clicked.connect(fn); h.addWidget(b)
        lay.addWidget(QLabel("경계 이음 지키기(이웃 면과 이음 유지 — 그 쪽 제어점 줄을 잠금)"))
        g2 = QGridLayout(); lay.addLayout(g2); self.lock = {}
        for k, side in enumerate(FS.SIDES):
            c = QComboBox(); c.addItems(LOCK_TEXT); c.currentIndexChanged.connect(lambda *_: self.set_lock()); self.lock[side] = c
            g2.addWidget(QLabel(SIDE_TEXT[side]), k // 2, (k % 2) * 2); g2.addWidget(c, k // 2, (k % 2) * 2 + 1)
        g3 = QGridLayout(); lay.addLayout(g3)
        self.pi, self.pj = QSpinBox(), QSpinBox()
        g3.addWidget(QLabel("제어점 i · j"), 0, 0); g3.addWidget(self.pi, 0, 1); g3.addWidget(self.pj, 0, 2)
        self.pick_btn = QPushButton("3D 에서 고르기"); self.pick_btn.setCheckable(True); self.pick_btn.toggled.connect(self.set_picking); g3.addWidget(self.pick_btn, 0, 3)
        self.dx, self.dy, self.dz = (_spin(-10000, 10000, 0.0, 3, 0.5) for _ in range(3))
        g3.addWidget(QLabel("dx · dy · dz"), 1, 0); g3.addWidget(self.dx, 1, 1); g3.addWidget(self.dy, 1, 2); g3.addWidget(self.dz, 1, 3)
        h = QHBoxLayout(); lay.addLayout(h)
        for t, fn in (("제어점 옮기기", self.move), ("곡면 위 점 끌기", self.drag), ("하나 되돌리기", self.undo_one)):
            b = QPushButton(t); b.clicked.connect(fn); h.addWidget(b)
        self.pi.valueChanged.connect(lambda *_: self.show_net()); self.pj.valueChanged.connect(lambda *_: self.show_net())
        self.report = QLabel(""); self.report.setWordWrap(True); lay.addWidget(self.report)
        lay.addStretch(1)

    # ── 작업 ──
    def op(self):
        GU = _GU()
        return next((o for o in GU._gsd(self.app) if o["id"] == self.sid), None)

    def start(self, refs=None):
        GU = _GU()
        refs = refs or [r for r in GU.selection(self.app) if r["kind"] == "face"]
        if not refs:
            self.report.setText("⚠ 곡면(면) 하나를 먼저 고르세요"); return None
        o = GU.add_op(self.app, "freestyle", refs[:1], {"moves": [], "drag": [], "uins": [], "vins": [], "lock": {}})
        self.open(o["id"])
        return o

    def open(self, sid):
        self.sid = sid; o = self.op()
        if o is None:
            return
        self.app.dock_fs.show(); self.app.dock_fs.raise_()
        lk = o["params"].get("lock", {})
        for side, c in self.lock.items():
            c.blockSignals(True); c.setCurrentText(lk.get(side, "없음")); c.blockSignals(False)
        self.sync()

    def surface(self):
        s, _ = self.app.gsd_built.get(self.sid, (None, ""))
        if s is None or not s.Faces():
            return None
        return FS.bspline(s.Faces()[0])[0]

    def sync(self):
        o = self.op()
        if o is None:
            self.info.setText("고친 곡면 없음"); _clear_net(self.app); return
        s = self.surface()
        msg = self.app.gsd_built.get(self.sid, (None, ""))[1]
        if s is None:
            self.info.setText(f"{o['name']}: {msg}"); _clear_net(self.app); return
        I = FS.info(s); nu, nv = I["poles"]
        self.du.blockSignals(True); self.dv.blockSignals(True)
        self.du.setValue(I["deg"][0]); self.dv.setValue(I["deg"][1]); self.du.setMinimum(I["deg"][0]); self.dv.setMinimum(I["deg"][1])
        self.du.blockSignals(False); self.dv.blockSignals(False)
        self.pi.setMaximum(nu - 1); self.pj.setMaximum(nv - 1)
        self.info.setText(f"{o['name']} · 차수 {I['deg'][0]}×{I['deg'][1]} · 제어점 {nu}×{nv} · 매듭 u {len(I['uknots'])} · v {len(I['vknots'])}"
                          + (" · 유리(NURBS)" if I["rational"] else ""))
        self.report.setText(msg)
        self.show_net()

    def show_net(self):
        s = self.surface()
        if s is None:
            _clear_net(self.app); return
        P = FS.poles(s); o = self.op()
        draw_net(self.app, P, (self.pi.value(), self.pj.value()), FS.locked(P.shape[0], P.shape[1], o["params"].get("lock")))

    def _change(self, fn):
        o = self.op()
        if o is None:
            self.report.setText("⚠ 먼저 [고른 곡면으로 시작]"); return None
        self.app.push_undo(); fn(o["params"]); self.app.refresh_view()
        GU = _GU()
        if getattr(self.app, "gsd_panel", None):
            self.app.gsd_panel.sync()
        self.sync()
        return o

    def set_degree(self):
        self._change(lambda p: p.__setitem__("deg", [self.du.value(), self.dv.value()]))

    def add_knot(self, ax):
        self._change(lambda p: p.setdefault(ax + "ins", []).append(round((self.ku if ax == "u" else self.kv).value(), 4)))

    def reduce_knots(self):
        """모양이 바뀌지 않는(허용 0.001 mm) 안쪽 매듭을 뺀다 — 넣은 매듭을 되돌리거나 받아 온 곡면을 가볍게."""
        s = self.surface()
        if s is None:
            return
        self._change(lambda p: (p.__setitem__("uremove", list(range(2, s.NbUKnots()))), p.__setitem__("vremove", list(range(2, s.NbVKnots())))))

    def set_lock(self):
        self._change(lambda p: p.__setitem__("lock", {side: c.currentText() for side, c in self.lock.items() if c.currentText() != "없음"}))

    def move(self):
        d = [self.dx.value(), self.dy.value(), self.dz.value()]
        self._change(lambda p: p.setdefault("moves", []).append([self.pi.value(), self.pj.value()] + d))

    def drag(self):
        d = [self.dx.value(), self.dy.value(), self.dz.value()]
        self._change(lambda p: p.setdefault("drag", []).append([round(self.ku.value(), 4), round(self.kv.value(), 4)] + d))

    def undo_one(self):
        def f(p):
            for k in ("drag", "moves"):
                if p.get(k):
                    p[k].pop(); return
        self._change(f)

    # ── 3D 에서 제어점 고르기 ──
    def set_picking(self, on):
        self.picking = bool(on)
        if on and not getattr(self.app, "_fs_obs", None):
            self.app._fs_obs = self.app.iren.AddObserver("LeftButtonPressEvent", self._on_click, 10.0)
        self.app.statusBar().showMessage("FreeStyle: 3D 에서 제어점 가까이를 누르세요" if on else "")

    def _on_click(self, obj, ev):
        if not self.picking:
            return
        s = self.surface()
        if s is None:
            return
        x, y = obj.GetEventPosition()
        if self.pick_at(x, y):
            cmd = self.app.iren.GetCommand(self.app._fs_obs)
            if cmd is not None:
                cmd.SetAbortFlag(1)

    def pick_at(self, x, y):
        s = self.surface()
        if s is None:
            return None
        ij = nearest_on_screen(self.app, FS.poles(s), x, y)
        if ij:
            self.pi.setValue(ij[0]); self.pj.setValue(ij[1]); self.show_net()
            self.report.setText(f"제어점 ({ij[0]}, {ij[1]}) 고름 — dx · dy · dz 를 넣고 [제어점 옮기기]")
        return ij


# ───────── 살두께 분석 화면 ─────────
class ThicknessPanel(QWidget):
    def __init__(self, app):
        super().__init__(app); self.app = app; self.res = None
        lay = QVBoxLayout(self); lay.setContentsMargins(6, 6, 6, 6); lay.setSpacing(4)
        lay.addWidget(QLabel("<b>살두께 분석</b> — 빨강 = 기준보다 얇음 · 파랑 = 두꺼움 · 회색 = 잴 수 없음"))
        g = QGridLayout(); lay.addLayout(g)
        self.tmin, self.tmax = _spin(0.01, 1000, 1.0, 2, 0.1), _spin(0.01, 1000, 4.0, 2, 0.1)
        g.addWidget(QLabel("얇은 기준 mm"), 0, 0); g.addWidget(self.tmin, 0, 1)
        g.addWidget(QLabel("두꺼운 기준 mm"), 1, 0); g.addWidget(self.tmax, 1, 1)
        self.target = QComboBox(); self.target.addItems(["지금 부품", "고른 곡면 입체"]); g.addWidget(QLabel("대상"), 2, 0); g.addWidget(self.target, 2, 1)
        h = QHBoxLayout(); lay.addLayout(h)
        self.run_btn = QPushButton("분석"); self.run_btn.clicked.connect(lambda: self.analyze()); h.addWidget(self.run_btn)
        b = QPushButton("색 지우기"); b.clicked.connect(self.clear); h.addWidget(b)
        self.summary = QLabel(""); self.summary.setWordWrap(True); lay.addWidget(self.summary)
        self.list = QListWidget(); self.list.itemClicked.connect(self.goto); lay.addWidget(self.list, 1)

    def shape(self):
        app = self.app
        if self.target.currentIndex() == 1:
            GU = _GU()
            for r in GU.selection(app):
                if r["src"] == "gsd":
                    s, _ = app.gsd_built.get(r["id"], (None, ""))
                    if s is not None and s.Solids():
                        return s, f"곡면 입체 {r['id']}"
            return None, "곡면 입체를 고르세요"
        import hutia_model as M
        pi = app.cur_part if app.cur_part is not None else 0
        if pi >= len(app.built) or app.built[pi][0] is None:
            return None, "부품이 없습니다"
        return M.placed(app.doc["parts"][pi], app.built[pi][0]).val(), app.doc["parts"][pi].get("name", f"부품 {pi + 1}")

    def analyze(self, shape=None, name=None):
        app = self.app
        if shape is None:
            shape, name = self.shape()
        if shape is None:
            self.summary.setText(f"⚠ {name}"); return None
        app.statusBar().showMessage("살두께 재는 중…"); app.repaint()
        r = TH.analyze(shape, self.tmin.value(), self.tmax.value(), tol=max(0.05, min(0.3, shape.BoundingBox().DiagonalLength / 400)))
        self.res = r; self.paint(r)
        self.summary.setText(f"{name}: " + TH.report_text(r, 0).replace("\n", " · "))
        self.list.clear()
        for kind, L in (("얇음", r["thin"]), ("두꺼움", r["thick"])):
            for k, g in enumerate(L):
                it = QListWidgetItem(f"{kind} {k + 1}: {g['t']:.2f} mm · 넓이 {g['area']:.1f} mm² · ({g['at'][0]}, {g['at'][1]}, {g['at'][2]})")
                it.setData(Qt.UserRole, g); it.setForeground(Qt.red if kind == "얇음" else Qt.blue); self.list.addItem(it)
        app.statusBar().showMessage(TH.report_text(r, 0).splitlines()[0])
        return r

    def paint(self, r):
        import hutia_vtk as vtk
        from vtkmodules.util.numpy_support import numpy_to_vtk
        self.clear(render=False)
        pd = TH._polydata(r["pts"], r["tris"])
        arr = numpy_to_vtk(np.ascontiguousarray(TH.colors(r["t"], r["tmin"], r["tmax"])), deep=True); arr.SetName("thick_rgb")
        pd.GetCellData().SetScalars(arr)
        m = vtk.vtkPolyDataMapper(); m.SetInputData(pd); m.SetScalarModeToUseCellData(); m.SetColorModeToDirectScalars(); m.ScalarVisibilityOn()
        a = vtk.vtkActor(); a.SetMapper(m); a.PickableOff()
        self.app.ren.AddActor(a); self.app._th_actors = [a]
        # 밑의 부품 · 곡면은 잠시 숨김(겹친 색 얼룩 막기)
        self.app._th_hidden = []
        for act in self.app.ren.GetActors():
            if act is not a and act.GetVisibility() and act not in getattr(self.app, "_fs_actors", []):
                b = act.GetBounds()
                if b[0] <= b[1]:
                    act.VisibilityOff(); self.app._th_hidden.append(act)
        self.app.rw.Render()

    def clear(self, render=True):
        app = self.app
        for a in getattr(app, "_th_actors", []):
            app.ren.RemoveActor(a)
        for a in getattr(app, "_th_hidden", []):
            a.VisibilityOn()
        app._th_actors, app._th_hidden = [], []
        if render:
            app.rw.Render()

    def goto(self, it):
        g = it.data(Qt.UserRole); app = self.app
        cam = app.ren.GetActiveCamera(); fp = np.array(cam.GetFocalPoint()); pos = np.array(cam.GetPosition())
        at = np.array(g["at"], float); cam.SetFocalPoint(*at); cam.SetPosition(*(at + (pos - fp)))
        app.rw.Render(); app.statusBar().showMessage(f"{it.text()}")


# ───────── 붙이기 ─────────
def install(app):
    if getattr(app, "fs_panel", None) is not None:
        return app.fs_panel
    GU = _GU()
    app.gsd_fs_rep = {}; app._fs_actors = []; app._th_actors = []
    GU.OPS.setdefault("freestyle", "제어점 고치기")
    app.fs_panel = FreeStylePanel(app); app.th_panel = ThicknessPanel(app)
    for attr, title, w in (("dock_fs", "FreeStyle", app.fs_panel), ("dock_th", "살두께 분석", app.th_panel)):
        d = QDockWidget(title); d.setObjectName(attr); d.setWidget(w); setattr(app, attr, d)
        app.addDockWidget(Qt.RightDockWidgetArea, d)
        try:
            app.tabifyDockWidget(app.dock_gsd, d)
        except Exception:
            pass
        d.hide()

    def show_fs():
        app.dock_fs.show(); app.dock_fs.raise_()
        if app.fs_panel.sid is None or app.fs_panel.op() is None:
            app.fs_panel.start()
        else:
            app.fs_panel.sync()

    def show_th():
        app.dock_th.show(); app.dock_th.raise_()
    app.fs_show, app.th_show = show_fs, show_th
    for menu, text, fn in ((getattr(app, "gsd_edit_menu", None), "제어점 고치기(FreeStyle)", show_fs),
                           (getattr(app, "gsd_view_menu", None), "살두께 분석", show_th)):
        if menu is not None:
            act = menu.addAction(text); act.triggered.connect(lambda *_, f=fn: f())
            getattr(app, "gsd_tb_actions", {})[text] = act
    # 곡면 세트 목록에서 「제어점 고치기」 작업을 두 번 누르면 FreeStyle 패널로
    p = app.gsd_panel; orig_edit = p.edit

    def edit(sid, values=None):
        o = next((x for x in GU._gsd(app) if x["id"] == sid), None)
        if o is not None and o["op"] == "freestyle" and values is None:
            app.fs_panel.open(sid); return None
        return orig_edit(sid, values)
    p.edit = edit
    orig_refresh = app.refresh_view

    def refresh_view(*a, **k):
        r = orig_refresh(*a, **k)
        if app.dock_fs.isVisible() and app.fs_panel.sid is not None:
            try:
                app.fs_panel.show_net()
            except Exception:
                pass
        return r
    app.refresh_view = refresh_view
    return app.fs_panel
