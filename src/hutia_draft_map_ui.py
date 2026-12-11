# 휴티아 구배 색 지도 화면(주철민 2026-12-11) — 카티아 「Draft Analysis」. hutia_partdesign_ui.attach 끝에서 붙는다(hutia_app.py 는 고치지 않음).
#   부품 설계 탭 [구배 분석] 단추 → 떠 있는 창(DraftDialog):
#     빼는 방향(+Z … −X · 고른 평면 법선) · 최소 구배 · 띠 / 연속 색 · 띠 표(경계 · 색 고치기) · 언더컷 덮기 · [PNG 저장]
#     창이 떠 있는 동안 3D 부품이 색 지도로 칠해지고, 다시 만들어도 따라 칠한다. 마우스 아래 자리의 구배각을 창 · 아래 줄에 보여 준다.
#   계산은 hutia_draft_map(→ 곽두팔 hutia_mold.draft_analysis 정의). 창을 닫으면 원래 색.
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QComboBox, QDoubleSpinBox, QCheckBox, QLabel, QPushButton,
                               QTableWidget, QTableWidgetItem, QToolButton, QColorDialog, QFileDialog, QHeaderView)
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QColor
import hutia_draft_map as D

PULLS = [("+Z", (0, 0, 1)), ("-Z", (0, 0, -1)), ("+Y", (0, 1, 0)), ("-Y", (0, -1, 0)), ("+X", (1, 0, 0)), ("-X", (-1, 0, 0)),
         ("고른 평면의 법선", None)]


def _qc(rgb):
    return QColor(int(rgb[0] * 255), int(rgb[1] * 255), int(rgb[2] * 255))


class DraftDialog(QDialog):
    def __init__(self, ui, pi):
        super().__init__(ui.app); self.ui = ui; self.app = ui.app; self.pi = pi
        self.setWindowTitle("구배 분석(Draft Analysis)"); self.setModal(False)
        self.res = None; self.face_pull = None; self.bands = D.default_bands(D.MIN_DRAFT)
        lay = QVBoxLayout(self); fl = QFormLayout(); lay.addLayout(fl)
        self.pull = QComboBox()
        for name, _ in PULLS:
            self.pull.addItem(name)
        self.mind = QDoubleSpinBox(); self.mind.setRange(0.0, 30.0); self.mind.setDecimals(2); self.mind.setSingleStep(0.5); self.mind.setValue(D.MIN_DRAFT)
        self.mode = QComboBox(); self.mode.addItem("띠 색(빠른 모드)", "bands"); self.mode.addItem("연속 색(전체 모드)", "gradient")
        self.uc = QCheckBox("언더컷 면을 빨강으로 덮기(느림)")
        fl.addRow("빼는 방향", self.pull); fl.addRow("최소 구배(°)", self.mind); fl.addRow("색", self.mode); fl.addRow("", self.uc)
        self.table = QTableWidget(0, 4); self.table.setHorizontalHeaderLabels(["색", "부터(°)", "까지(°)", "넓이"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); self.table.verticalHeader().setVisible(False)
        self.table.cellDoubleClicked.connect(self._pick_color); self.table.cellChanged.connect(self._edited)
        lay.addWidget(QLabel("띠(경계 숫자를 고치거나 색 칸을 두 번 눌러 색을 바꿉니다)")); lay.addWidget(self.table)
        self.at = QLabel("마우스 아래: —"); self.at.setStyleSheet("font-weight:bold;"); lay.addWidget(self.at)
        self.info = QLabel(""); self.info.setWordWrap(True); lay.addWidget(self.info)
        hb = QHBoxLayout(); lay.addLayout(hb)
        self.b_run = QPushButton("다시 칠하기"); self.b_png = QPushButton("PNG 저장…"); self.b_close = QPushButton("닫기")
        for b in (self.b_run, self.b_png, self.b_close):
            hb.addWidget(b)
        self.b_run.clicked.connect(self.run); self.b_png.clicked.connect(lambda: self.save_png()); self.b_close.clicked.connect(self.close)
        self.pull.currentIndexChanged.connect(self._pull_changed); self.mind.valueChanged.connect(self._min_changed)
        self.mode.currentIndexChanged.connect(lambda *_: self.run()); self.uc.toggled.connect(lambda *_: self.run())
        self._fill_table()
        self._obs = self.app.iren.AddObserver("MouseMoveEvent", self._on_move, 0.5)

    # ── 띠 표 ──
    def _fill_table(self):
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.bands))
        for r, b in enumerate(self.bands):
            it = QTableWidgetItem(b["label"]); it.setBackground(_qc(b["rgb"])); it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            it.setForeground(QColor("white" if sum(b["rgb"]) < 1.6 else "black"))
            self.table.setItem(r, 0, it)
            self.table.setItem(r, 1, QTableWidgetItem(f"{b['lo']:g}")); self.table.setItem(r, 2, QTableWidgetItem(f"{b['hi']:g}"))
            st = self.res["stats"][r] if self.res and r < len(self.res["stats"]) else None
            a = QTableWidgetItem(f"{st['area']:.0f}㎟ · {st['pct']:.1f}%" if st else ""); a.setFlags(a.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(r, 3, a)
        self.table.blockSignals(False)

    def _edited(self, r, c):
        if c not in (1, 2):
            return
        try:
            v = float(self.table.item(r, c).text())
        except ValueError:
            self._fill_table(); return
        self.bands[r]["lo" if c == 1 else "hi"] = v
        if c == 2 and r + 1 < len(self.bands):     # 이웃 띠 경계도 같이 — 빈틈 · 겹침이 없게
            self.bands[r + 1]["lo"] = v
        if c == 1 and r > 0:
            self.bands[r - 1]["hi"] = v
        for b in self.bands:
            b["label"] = f"{b['lo']:g}° ~ {b['hi']:g}°"
        self.run()

    def _pick_color(self, r, c):
        if c != 0:
            return
        col = getattr(self, "_color_auto", None) or QColorDialog.getColor(_qc(self.bands[r]["rgb"]), self, "띠 색")
        if col is None or not col.isValid():
            return
        self.bands[r]["rgb"] = (col.redF(), col.greenF(), col.blueF()); self.run()

    def _min_changed(self, v):
        self.bands = D.default_bands(v); self.run()

    def _pull_changed(self, i):
        if PULLS[i][1] is None:
            if not self.use_picked_face():
                self.pull.blockSignals(True); self.pull.setCurrentIndex(0); self.pull.blockSignals(False)
        self.run()

    def use_picked_face(self):
        """3D 에서 고른 평면의 법선을 빼는 방향으로."""
        sel = [q for q in self.app.sel_items if q[0] == self.pi and q[1] == "face"]
        act = self._actor()
        if not sel or act is None:
            self.info.setText("먼저 3D 에서 평면 면 하나를 고르세요"); return False
        faces = self.app.pick_index[act][2]
        try:
            self.face_pull = D.pull_of_face(faces[sel[0][2]])
        except ValueError as e:
            self.info.setText(str(e)); return False
        return True

    # ── 계산 · 칠하기 ──
    def _actor(self):
        for a, info in getattr(self.app, "pick_index", {}).items():
            if info[0] == self.pi and info[1] == "face":
                return a
        return None

    def pull_vec(self):
        v = PULLS[self.pull.currentIndex()][1]
        return v if v is not None else (self.face_pull or (0, 0, 1))

    def run(self):
        act = self._actor()
        if act is None:
            self.info.setText("이 부품의 입체가 화면에 없습니다"); return None
        faces = self.app.pick_index[act][2]
        import cadquery as cq   # 앱이 그린(놓인 자리) 면 그대로 계산 — 셀 순서가 그림과 같다
        comp = cq.Compound.makeCompound(faces)
        mesh = D.tessellate(comp)
        self.res = D.analyze(comp, self.pull_vec(), self.mind.value(), self.bands, self.mode.currentData(),
                             undercut=self.uc.isChecked(), mesh=mesh)
        try:
            D.color_actor(act, self.res)
        except ValueError as e:
            self.info.setText(f"⚠ {e}"); return None
        self.app.rw.Render()
        self._fill_table()
        self.info.setText("\n".join(self.res["lines"][1 if self.mode.currentData() != "gradient" else 0:][-2:]))
        self.app.statusBar().showMessage(self.res["lines"][0])
        return self.res

    def after_rebuild(self):
        if self.isVisible():
            self.run()

    def _on_move(self, obj, ev):
        if not self.isVisible() or self.res is None:
            return
        act = self._actor()
        if act is None:
            return
        x, y = self.app.iren.GetEventPosition()
        pk = self.app.picker
        pk.Pick(x, y, 0, self.app.ren)
        if pk.GetActor() is not act:
            self.at.setText("마우스 아래: —"); return
        q = D.angle_at(self.res, pk.GetCellId())
        if q:
            self.show_at(q)

    def show_at(self, q):
        t = f"마우스 아래: 구배 {q['angle']:+.2f}° · 면 {q['face']}"
        self.at.setText(t); self.app.statusBar().showMessage(t)

    def save_png(self, path=None):
        if self.res is None and self.run() is None:
            return None
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, "구배 색 지도 저장", "draft_map.png", "PNG (*.png)")
            if not path:
                return None
        D.render_png(self.res, path)
        self.info.setText(f"저장함: {path}")
        return path

    def closeEvent(self, ev):
        self._restore(); super().closeEvent(ev)

    def reject(self):
        self._restore(); super().reject()

    def _restore(self):
        act = self._actor()
        if act is not None:
            D.color_actor(act, None); self.app.rw.Render()
        if getattr(self, "_obs", None) is not None:
            self.app.iren.RemoveObserver(self._obs); self._obs = None


class DraftUI:
    def __init__(self, bench):
        self.bench = bench; self.app = bench.app; self.dialog = None; self.button = None
        self._add_button()
        orig = self.app.refresh_view

        def refresh_view(*a, **k):   # 다시 그린 뒤에도 창이 떠 있으면 다시 칠한다
            r = orig(*a, **k)
            if self.dialog is not None and self.dialog.isVisible():
                self.dialog.run()
            return r
        self.app.refresh_view = refresh_view

    def _add_button(self):
        app = self.app
        page = app.tabs.widget(app.wb_keys.index("wb_part")) if "wb_part" in getattr(app, "wb_keys", []) else None
        if page is None:
            return
        hl = page.layout()
        at = next((i for i in range(hl.count()) if hl.itemAt(i).spacerItem() is not None), hl.count())
        b = QToolButton(); b.setIcon(app._icon("◮", "#2e7d32")); b.setIconSize(QSize(30, 30)); b.setText("구배 분석")
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setAutoRaise(True); b.setMinimumWidth(62)
        b.setToolTip("빼는 방향에 대한 구배각을 색으로 칠합니다(카티아 Draft Analysis) — 마우스 아래 각도 · 띠 넓이 · 언더컷")
        b.setObjectName("pd_draft_map"); b.clicked.connect(lambda: self.open())
        hl.insertWidget(at, b); self.button = b

    def open(self, pi=None):
        app = self.app; pi = app.cur_part if pi is None else pi
        if pi >= len(app.built) or app.built[pi][0] is None:
            self.bench._say("먼저 입체를 만드세요", True); return None
        if self.dialog is not None:
            self.dialog.close()
        self.dialog = DraftDialog(self, pi); self.dialog.show(); self.dialog.run()
        return self.dialog


def attach(bench):
    if getattr(bench, "draft_ui", None) is None:
        bench.draft_ui = DraftUI(bench)
    return bench.draft_ui
