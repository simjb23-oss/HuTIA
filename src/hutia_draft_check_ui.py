# 휴티아 구배 분석 화면 — 주철민 2026-12-11. 계산은 hutia_draft_check.
# 붙이기(앱 쪽, 곽두팔 님): import hutia_draft_check_ui as DCU; DCU.install(앱)  → 오른쪽 「구배 분석」 도크 + 도구 메뉴 항목(acts["draft_check"])
#   빼기 방향(Z · X · Y · 반대 · 고른 면 · 직접 입력) · 최소 구배 각(기본 1°) → [분석]
#   3D 화면: 면 actor 의 삼각형마다 색(초록 충분 · 노랑 모자람 · 빨강 언더컷 · 회색 바닥), 파팅 라인 후보는 검은 굵은 선.
#   표: 면 번호 · 최소 각 · 판정(빨강 · 노랑 먼저). 줄을 누르면 그 면만 하늘색으로 강조.
#   [구배 주기]: 빨강 · 노랑 면에 「구배 주기」 작업(면 참조 · 빼기 방향 · 최소 각)을 새로 만든다 → 다시 만들고 다시 분석.
import numpy as np
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QComboBox, QDoubleSpinBox, QPushButton, QTableWidget,
    QTableWidgetItem, QHeaderView, QAbstractItemView, QDockWidget, QApplication
)
from PySide6.QtGui import QColor, QAction
from PySide6.QtCore import Qt

import hutia_model as M
import hutia_draft_check as DC

HILITE = (60, 200, 255)
DIRS = [("Z", "Z"), ("-Z", "-Z"), ("X", "X"), ("-X", "-X"), ("Y", "Y"), ("-Y", "-Y"), ("고른 면의 법선", "face"), ("직접 입력", "vec")]


def cell_angles(app, pi, pd, d):
    """화면 삼각형(cell)마다 구배 각. 부품 자리 돌림은 법선에서 되돌린다."""
    from vtkmodules.util.numpy_support import vtk_to_numpy
    pts = vtk_to_numpy(pd.GetPoints().GetData()).astype(float)
    conn = vtk_to_numpy(pd.GetPolys().GetConnectivityArray()).reshape(-1, 3)
    n, ok, _ = DC.tri_normals(pts, conn)
    pl = app.doc["parts"][pi]["placement"]
    if M.turned(pl):
        n = n @ M.rot_np(pl)   # 세계 → 부품(행 벡터라 n @ R)
    a = DC._ang(n @ d); a[~ok] = 0.0
    return a, vtk_to_numpy(pd.GetCellData().GetArray("face")).astype(int)


def cell_colors(result, ang, fids, hilite=None):
    """cell 색: 평면은 면 판정 색 그대로, 곡면은 삼각형 각으로(한 면 안에서도 갈림). hilite 면은 하늘색."""
    m = result["min_angle"]; rows = result["faces"]
    rgb = np.empty((len(ang), 3), np.uint8)
    for k, (a, f) in enumerate(zip(ang, fids)):
        r = rows[f] if 0 <= f < len(rows) else None
        if r is not None and r["tri"] is None:
            v = r["verdict"]
        else:
            v = DC.verdict(float(a), m)
        rgb[k] = HILITE if hilite is not None and f == hilite else DC.COLORS[v]
    return rgb


def _paint_cells(actor, pd, rgb, name="draft_rgb"):
    from vtkmodules.util.numpy_support import numpy_to_vtk
    arr = numpy_to_vtk(np.ascontiguousarray(rgb, dtype=np.uint8), deep=True); arr.SetName(name)
    pd.GetCellData().AddArray(arr)
    mp = actor.GetMapper()
    mp.SetScalarModeToUseCellFieldData(); mp.SelectColorArray(name); mp.SetColorModeToDirectScalars(); mp.ScalarVisibilityOn(); mp.Modified()
    actor.GetProperty().SetOpacity(1.0)


def _lines_actor(segs, placement):
    import hutia_vtk as vtk
    pts, lines = vtk.vtkPoints(), vtk.vtkCellArray()
    for a, b in segs:
        i = pts.InsertNextPoint(*M.to_world(placement, a) if M.turned(placement) or any(placement.get(k) for k in "xyz") else a)
        j = pts.InsertNextPoint(*M.to_world(placement, b) if M.turned(placement) or any(placement.get(k) for k in "xyz") else b)
        lines.InsertNextCell(2); lines.InsertCellPoint(i); lines.InsertCellPoint(j)
    pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetLines(lines)
    m = vtk.vtkPolyDataMapper(); m.SetInputData(pd)
    a = vtk.vtkActor(); a.SetMapper(m); a.GetProperty().SetColor(0.05, 0.05, 0.05); a.GetProperty().SetLineWidth(3.5)
    a.GetProperty().SetRenderLinesAsTubes(True); a.PickableOff()
    return a


class DraftPanel(QWidget):
    def __init__(self, app):
        super().__init__(app)
        self.app = app; self.result = None; self.part = None; self.hilite = None; self.line_actor = None
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.dir = QComboBox()
        for label, key in DIRS:
            self.dir.addItem(label, key)
        self.vx, self.vy, self.vz = (QDoubleSpinBox() for _ in range(3))
        vec = QHBoxLayout()
        for sp, v in ((self.vx, 0.0), (self.vy, 0.0), (self.vz, 1.0)):
            sp.setRange(-1e6, 1e6); sp.setDecimals(4); sp.setValue(v); sp.setEnabled(False); vec.addWidget(sp)
        self.dir.currentIndexChanged.connect(lambda _: [sp.setEnabled(self.dir.currentData() == "vec") for sp in (self.vx, self.vy, self.vz)])
        self.min = QDoubleSpinBox(); self.min.setRange(0.0, 30.0); self.min.setDecimals(2); self.min.setValue(1.0); self.min.setSuffix(" °")
        form.addRow("빼기 방향", self.dir); form.addRow("직접 입력", vec); form.addRow("최소 구배 각", self.min)
        lay.addLayout(form)
        row = QHBoxLayout()
        self.run_btn = QPushButton("분석"); self.run_btn.clicked.connect(self.run)
        self.clear_btn = QPushButton("색 지우기"); self.clear_btn.clicked.connect(self.clear)
        row.addWidget(self.run_btn); row.addWidget(self.clear_btn); lay.addLayout(row)
        self.info = QLabel("빼기 방향과 최소 각을 고르고 [분석]"); self.info.setWordWrap(True); lay.addWidget(self.info)
        self.table = QTableWidget(0, 3); self.table.setHorizontalHeaderLabels(["면 번호", "최소 각(°)", "판정"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers); self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.cellClicked.connect(self.pick_row)
        lay.addWidget(self.table, 1)
        self.draft_btn = QPushButton("구배 주기(빨강 · 노랑 면)"); self.draft_btn.setEnabled(False); self.draft_btn.clicked.connect(self.give_draft)
        lay.addWidget(self.draft_btn)

    # ── 계산 ──
    def pull_spec(self):
        k = self.dir.currentData()
        if k == "vec":
            return (self.vx.value(), self.vy.value(), self.vz.value())
        if k == "face":
            fs = [q[2] for q in getattr(self.app, "sel_items", []) if q[1] == "face" and q[0] == self.app.cur_part]   # 앱 고르기: (부품, "face", 면 번호)
            if not fs:
                raise RuntimeError("빼기 방향으로 쓸 면을 화면에서 먼저 고르세요")
            return {"face": fs[0]}
        return k

    def run(self):
        app = self.app; pi = app.cur_part
        solid = app.built[pi][0] if pi < len(app.built) else None
        if solid is None:
            self.info.setText("분석할 입체가 없습니다"); return None
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.result = DC.analyze(solid, self.pull_spec(), self.min.value())
        except RuntimeError as e:
            self.info.setText(f"분석 못 함: {e}"); return None
        finally:
            QApplication.restoreOverrideCursor()
        self.part = pi; self.hilite = None
        self.fill_table(); self.paint()
        c = self.result["counts"]
        self.info.setText(f"초록 {c['green']} · 노랑 {c['yellow']} · 빨강 {c['red']} · 바닥 {c['bottom']} — 파팅 후보 모서리 "
                          f"{len(self.result['parting']['edges'])}개 · {self.result['seconds']:.1f}초" + (" (거친 삼각망)" if self.result["coarse"] else ""))
        self.draft_btn.setEnabled(c["red"] + c["yellow"] > 0)
        return self.result

    def fill_table(self):
        rows = DC.table(self.result)
        self.table.setRowCount(len(rows))
        for k, (no, a, name, v, idx) in enumerate(rows):
            for col, txt in enumerate((str(no), f"{a:.2f}", name)):
                it = QTableWidgetItem(txt); it.setData(Qt.UserRole, idx)
                it.setBackground(QColor(*DC.COLORS[v]).lighter(150))
                self.table.setItem(k, col, it)

    # ── 화면 ──
    def _actors(self):
        for a, info in list(self.app.pick_index.items()):
            if info[1] == "face" and info[0] == self.part:
                yield a, info

    def paint(self):
        d = np.asarray(self.result["pull"])
        for a, info in self._actors():
            ang, fids = cell_angles(self.app, self.part, info[3], d)
            _paint_cells(a, info[3], cell_colors(self.result, ang, fids, self.hilite))
        self._draw_parting()
        self.app.rw.Render()

    def _draw_parting(self):
        if self.line_actor is not None:
            self.app.ren.RemoveActor(self.line_actor); self.line_actor = None
        segs = self.result["parting"]["segments"]
        if segs:
            self.line_actor = _lines_actor(segs, self.app.doc["parts"][self.part]["placement"])
            self.app.ren.AddActor(self.line_actor)

    def pick_row(self, row, _col=0):
        it = self.table.item(row, 0)
        if it is None or self.result is None:
            return
        self.hilite = it.data(Qt.UserRole)
        self.paint()

    def clear(self):
        if self.line_actor is not None:
            self.app.ren.RemoveActor(self.line_actor); self.line_actor = None
        self.result = None; self.hilite = None; self.table.setRowCount(0); self.draft_btn.setEnabled(False)
        self.info.setText("색을 지웠습니다")
        self.app.refresh_view()

    # ── 구배 주기 ──
    def give_draft(self):
        if self.result is None:
            return None
        app = self.app; pi = self.part
        try:
            if hasattr(app, "push_undo"):
                app.push_undo()
            f = DC.add_draft(app.doc["parts"][pi], app.built[pi][0], self.result, angle=max(self.min.value(), 0.5))
        except RuntimeError as e:
            self.info.setText(f"구배 주기 못 함: {e}"); return None
        if hasattr(app, "_after_add"):
            app._after_add(f)
        else:
            app.rebuild_all()
        self.run()   # 다시 재서 바뀐 색을 바로 보여 준다
        return f


def install(app):
    """앱에 「구배 분석」 도크와 도구 메뉴 항목을 붙인다. 돌려줌 = 패널."""
    if getattr(app, "draft_panel", None):
        return app.draft_panel
    app.draft_panel = DraftPanel(app)
    app.dock_draft = QDockWidget("구배 분석"); app.dock_draft.setObjectName("dock_draft"); app.dock_draft.setWidget(app.draft_panel)
    app.addDockWidget(Qt.RightDockWidgetArea, app.dock_draft)
    if getattr(app, "dock_prop", None) is not None:
        app.tabifyDockWidget(app.dock_prop, app.dock_draft)
    act = QAction("구배 분석", app)
    act.triggered.connect(lambda: (app.dock_draft.show(), app.dock_draft.raise_()))
    if isinstance(getattr(app, "acts", None), dict):
        app.acts["draft_check"] = act
    menus = getattr(app, "menus", None)
    if isinstance(menus, dict) and menus.get("tools") is not None:
        menus["tools"].addAction(act)
    return app.draft_panel
