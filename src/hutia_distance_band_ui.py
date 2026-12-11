# 휴티아 거리 띠 분석 화면(이명박근혜 2026-12-11) — 카티아 「Distance and Band Analysis」. hutia_app.py 는 고치지 않는다 — install(app) 로 붙인다.
#   [조립] · [곡면 설계] 탭에 [거리 분석] 단추 → 떠 있는 창(DistanceDialog):
#     대상(칠할 부품) · 기준 부품 · [⇄] · 규정 최소 틈(기본 3mm) · 최대 거리 · 띠 / 연속 색 · 띠 표(경계 · 색 고치기)
#     · 대상을 축으로 돌려 봄(칼날처럼 도는 부품) · 양쪽 칠하기 · 기준 반투명 · [PNG 저장]
#   창이 떠 있는 동안 대상 부품을 거리 색 지도로 바꿔 그리고(원래 그림은 숨김), 가장 가까운 두 자리를 빨간 선으로 잇는다.
#   마우스 아래 자리의 거리를 창 · 아래 줄에 보여 준다. 다시 만들면 따라 칠한다. 창을 닫으면 원래대로.
#   계산은 hutia_distance_band.
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QComboBox, QDoubleSpinBox, QCheckBox, QLabel, QPushButton,
                               QTableWidget, QTableWidgetItem, QToolButton, QColorDialog, QFileDialog, QHeaderView)
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QColor
import hutia_distance_band as D

AXES = [("Z 축(원점)", ((0, 0, 0), (0, 0, 1))), ("X 축(원점)", ((0, 0, 0), (1, 0, 0))), ("Y 축(원점)", ((0, 0, 0), (0, 1, 0)))]
WBS = ("wb_asm", "wb_gsd", "wb_surf")   # 조립 · 곡면 설계(옛 판은 wb_surf)


def _qc(rgb):
    return QColor(int(rgb[0] * 255), int(rgb[1] * 255), int(rgb[2] * 255))


def _fmt(v):
    return "−∞" if v == float("-inf") else ("∞" if v == float("inf") else f"{v:g}")


class DistanceDialog(QDialog):
    def __init__(self, ui, target=None, ref=None):
        super().__init__(ui.app); self.ui = ui; self.app = ui.app
        self.setWindowTitle("거리 분석(Distance and Band Analysis)"); self.setModal(False)
        self.res = None; self.res2 = None; self.acts = []; self.hidden = []; self.faded = []; self._obs = None
        self.bands = D.default_bands(D.MIN_GAP)
        lay = QVBoxLayout(self); fl = QFormLayout(); lay.addLayout(fl)
        self.tg = QComboBox(); self.rf = QComboBox()
        self._fill_parts(target, ref)
        self.b_swap = QPushButton("⇄"); self.b_swap.setFixedWidth(34); self.b_swap.setToolTip("대상 ↔ 기준 바꾸기")
        row = QHBoxLayout(); row.addWidget(self.rf, 1); row.addWidget(self.b_swap)
        self.gap = QDoubleSpinBox(); self.gap.setRange(0.0, 500.0); self.gap.setDecimals(2); self.gap.setSingleStep(0.5); self.gap.setValue(D.MIN_GAP)
        self.gap.setSuffix(" mm")
        self.mx = QDoubleSpinBox(); self.mx.setRange(0.1, 5000.0); self.mx.setDecimals(1); self.mx.setValue(D.default_max(D.MIN_GAP)); self.mx.setSuffix(" mm")
        self.mode = QComboBox(); self.mode.addItem("띠 색", "bands"); self.mode.addItem("연속 색", "gradient")
        self.spin = QCheckBox("대상을 축으로 한 바퀴 돌려 봄(칼날처럼)"); self.axis = QComboBox()
        for n, _ in AXES:
            self.axis.addItem(n)
        self.axis.setEnabled(False)
        self.both = QCheckBox("양쪽 칠하기(기준 부품도)"); self.fade = QCheckBox("기준 부품 반투명"); self.fade.setChecked(True)
        fl.addRow("대상(칠할 부품)", self.tg); fl.addRow("기준 부품", row)
        fl.addRow("규정 최소 틈", self.gap); fl.addRow("최대 거리", self.mx); fl.addRow("색", self.mode)
        fl.addRow("", self.spin); fl.addRow("돌리는 축", self.axis); fl.addRow("", self.both); fl.addRow("", self.fade)
        self.table = QTableWidget(0, 4); self.table.setHorizontalHeaderLabels(["띠", "부터(mm)", "까지(mm)", "넓이"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); self.table.verticalHeader().setVisible(False)
        self.table.cellDoubleClicked.connect(self._pick_color); self.table.cellChanged.connect(self._edited)
        lay.addWidget(QLabel("띠(경계 숫자를 고치거나 띠 칸을 두 번 눌러 색을 바꿉니다)")); lay.addWidget(self.table)
        self.verdict = QLabel("—"); self.verdict.setWordWrap(True); lay.addWidget(self.verdict)
        self.at = QLabel("마우스 아래: —"); self.at.setStyleSheet("font-weight:bold;"); lay.addWidget(self.at)
        self.info = QLabel(""); self.info.setWordWrap(True); lay.addWidget(self.info)
        hb = QHBoxLayout(); lay.addLayout(hb)
        self.b_run = QPushButton("다시 칠하기"); self.b_png = QPushButton("PNG 저장…"); self.b_close = QPushButton("닫기")
        for b in (self.b_run, self.b_png, self.b_close):
            hb.addWidget(b)
        self.b_run.clicked.connect(lambda: self.run()); self.b_png.clicked.connect(lambda: self.save_png()); self.b_close.clicked.connect(self.close)
        self.b_swap.clicked.connect(self.swap)
        self.tg.currentIndexChanged.connect(lambda *_: self.run()); self.rf.currentIndexChanged.connect(lambda *_: self.run())
        self.gap.valueChanged.connect(self._limits_changed); self.mx.valueChanged.connect(self._limits_changed)
        self.mode.currentIndexChanged.connect(lambda *_: self.run())
        self.spin.toggled.connect(lambda on: (self.axis.setEnabled(on), self.run()))
        self.axis.currentIndexChanged.connect(lambda *_: self.run() if self.spin.isChecked() else None)
        self.both.toggled.connect(lambda *_: self.run()); self.fade.toggled.connect(lambda *_: self.run())
        self._fill_table()
        self._obs = self.app.iren.AddObserver("MouseMoveEvent", self._on_move, 0.5)

    # ── 부품 고르기 ──
    def _parts(self):
        """그림에 있는(입체가 있는) 부품 번호."""
        return sorted({info[0] for info in getattr(self.app, "pick_index", {}).values() if info[1] == "face"})

    def _fill_parts(self, target=None, ref=None):
        names = [p["name"] for p in self.app.doc["parts"]]
        pis = self._parts()
        for cb in (self.tg, self.rf):
            cb.blockSignals(True); cb.clear()
            for pi in pis:
                cb.addItem(names[pi], pi)
            cb.blockSignals(False)
        t = target if target in pis else (self.app.cur_part if self.app.cur_part in pis else (pis[0] if pis else None))
        r = ref if (ref in pis and ref != t) else next((p for p in pis if p != t), None)
        if t is not None:
            self.tg.setCurrentIndex(pis.index(t))
        if r is not None:
            self.rf.setCurrentIndex(pis.index(r))

    def swap(self):
        a, b = self.tg.currentIndex(), self.rf.currentIndex()
        self.tg.blockSignals(True); self.rf.blockSignals(True)
        self.tg.setCurrentIndex(b); self.rf.setCurrentIndex(a)
        self.tg.blockSignals(False); self.rf.blockSignals(False)
        self.run()

    # ── 띠 표 ──
    def _fill_table(self):
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.bands))
        for r, b in enumerate(self.bands):
            it = QTableWidgetItem(b["label"]); it.setBackground(_qc(b["rgb"])); it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            it.setForeground(QColor("white" if sum(b["rgb"]) < 1.6 else "black"))
            self.table.setItem(r, 0, it)
            self.table.setItem(r, 1, QTableWidgetItem(_fmt(b["lo"]))); self.table.setItem(r, 2, QTableWidgetItem(_fmt(b["hi"])))
            st = self.res["stats"][r] if self.res and r < len(self.res["stats"]) else None
            a = QTableWidgetItem(f"{st['area']:.0f}㎟ · {st['pct']:.1f}%" if st else ""); a.setFlags(a.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(r, 3, a)
        self.table.blockSignals(False)

    def _edited(self, r, c):
        if c not in (1, 2):
            return
        t = self.table.item(r, c).text().strip().replace("−", "-")
        try:
            v = float("inf") if t in ("∞", "inf") else (float("-inf") if t in ("-∞", "-inf") else float(t))
        except ValueError:
            self._fill_table(); return
        self.bands[r]["lo" if c == 1 else "hi"] = v
        if c == 2 and r + 1 < len(self.bands):     # 이웃 띠 경계도 같이 — 빈틈 · 겹침이 없게
            self.bands[r + 1]["lo"] = v
        if c == 1 and r > 0:
            self.bands[r - 1]["hi"] = v
        for b in self.bands:
            b["label"] = f"{_fmt(b['lo'])} ~ {_fmt(b['hi'])}mm"
        self.run()

    def _pick_color(self, r, c):
        if c != 0:
            return
        col = getattr(self, "_color_auto", None) or QColorDialog.getColor(_qc(self.bands[r]["rgb"]), self, "띠 색")
        if col is None or not col.isValid():
            return
        self.bands[r]["rgb"] = (col.redF(), col.greenF(), col.blueF()); self.run()

    def _limits_changed(self, *_):
        self.bands = D.default_bands(self.gap.value(), self.mx.value()); self.run()

    # ── 계산 · 칠하기 ──
    def _face_actor(self, pi):
        for a, info in getattr(self.app, "pick_index", {}).items():
            if info[0] == pi and info[1] == "face":
                return a
        return None

    def _solid(self, pi):
        import hutia_model as M
        s = M.placed(self.app.doc["parts"][pi], self.app.built[pi][0])
        return s.val() if hasattr(s, "val") else s

    def _faces(self, pi):
        """앱이 그린(놓인 자리) 면 묶음 — 삼각망이 이미 있어 다시 만들지 않는다."""
        import cadquery as cq
        return cq.Compound.makeCompound(self.app.pick_index[self._face_actor(pi)][2])

    def _field(self, pi):
        """기준 부품 거리장 — 부품 그림이 그대로면 다시 쓴다(띠 · 색만 바꿀 때 빠르게)."""
        faces = self.app.pick_index[self._face_actor(pi)][2]
        key = (pi, id(faces))
        c = getattr(self, "_fcache", {})
        if key not in c:
            comp = self._faces(pi)
            c = {k: v for k, v in c.items() if k[0] != pi}
            c[key] = D.Field(comp, mesh=D.tessellate(comp, 0.05, 0.2), solid=self._solid(pi))
            c[key].tol = 0.1
            self._fcache = c
        return c[key]

    def spin_axis(self):
        return AXES[self.axis.currentIndex()][1] if self.spin.isChecked() else None

    def _clear(self):
        ren = self.app.ren
        for a in self.acts:
            ren.RemoveActor(a)
        self.acts = []
        for a in self.hidden:
            a.SetVisibility(1)
        self.hidden = []
        for a, op in self.faded:
            a.GetProperty().SetOpacity(op)
        self.faded = []

    def run(self):
        ti, ri = self.tg.currentData(), self.rf.currentData()
        self._clear()
        if ti is None or ri is None or ti == ri:
            self.info.setText("대상과 기준을 서로 다른 부품으로 고르세요"); self.app.rw.Render(); return None
        ta, ra = self._face_actor(ti), self._face_actor(ri)
        if ta is None or ra is None:
            self.info.setText("고른 부품의 입체가 화면에 없습니다"); self.app.rw.Render(); return None
        from PySide6.QtWidgets import QApplication
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            ft, fr = self._field(ti), self._field(ri)
            sp = self.spin_axis(); g, mx = self.gap.value(), self.mx.value(); mode = self.mode.currentData()
            self.res = D.analyze(ft.shape, None, g, mx, self.bands, mode, spin=sp, field=fr, solid=ft.solid)
            self.res2 = D.analyze(fr.shape, None, g, mx, self.bands, mode, spin=sp, field=ft, solid=fr.solid) if self.both.isChecked() else None
        except Exception as e:
            self.res = None; self.info.setText(f"⚠ 계산 실패: {e}"); self.app.rw.Render(); return None
        finally:
            QApplication.restoreOverrideCursor()
        ren = self.app.ren
        self.act = D.actor(self.res); ren.AddActor(self.act); self.acts.append(self.act)
        ta.SetVisibility(0); self.hidden.append(ta)
        self.act2 = None
        if self.res2 is not None:
            self.act2 = D.actor(self.res2); ren.AddActor(self.act2); self.acts.append(self.act2)
            ra.SetVisibility(0); self.hidden.append(ra)
        elif self.fade.isChecked():
            self.faded.append((ra, ra.GetProperty().GetOpacity())); ra.GetProperty().SetOpacity(0.3)
        for m in D.marker_actors(self.res):
            ren.AddActor(m); self.acts.append(m)
        self.app.rw.Render()
        self._fill_table()
        r = self.res
        self.verdict.setText(("✅ " if r["ok"] else "❌ ") + r["lines"][0])
        self.verdict.setStyleSheet(f"font-weight:bold; color:{'#1b5e20' if r['ok'] else '#b71c1c'};")
        self.info.setText("\n".join(l for l in r["lines"][1:] if not l.startswith("  ")))
        self.app.statusBar().showMessage(r["lines"][0])
        return r

    def after_rebuild(self):
        if self.isVisible():
            self._fill_parts(self.tg.currentData(), self.rf.currentData()); self.run()

    def _on_move(self, obj, ev):
        if not self.isVisible() or self.res is None:
            return
        x, y = self.app.iren.GetEventPosition()
        self.pick_at(x, y)

    def pick_at(self, x, y):
        pk = self.app.picker   # 색 지도만 고른다 — 반투명 기준 부품이 앞에 있어도 그 너머 대상 자리를 집게
        pk.InitializePickList()
        for ac in (getattr(self, "act", None), getattr(self, "act2", None)):
            if ac is not None:
                pk.AddPickList(ac)
        pk.PickFromListOn()
        try:
            pk.Pick(x, y, 0, self.app.ren)
        finally:
            pk.PickFromListOff(); pk.InitializePickList()
        a = pk.GetActor()
        res = self.res if a is getattr(self, "act", None) else (self.res2 if a is not None and a is getattr(self, "act2", None) else None)
        if res is None:
            self.at.setText("마우스 아래: —"); return None
        q = D.dist_at(res, pk.GetCellId(), pk.GetPickPosition())
        if q:
            self.show_at(q, res is self.res2)
        return q

    def show_at(self, q, ref_side=False):
        who = self.rf.currentText() if ref_side else self.tg.currentText()
        d = q["dist"]
        t = f"마우스 아래: {who} · " + (f"겹침 {-d:.2f}mm" if d < 0 else f"거리 {d:.2f}mm") + f" · 면 {q['face']}"
        self.at.setText(t); self.app.statusBar().showMessage(t)

    def save_png(self, path=None):
        if self.res is None and self.run() is None:
            return None
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, "거리 색 지도 저장", "distance_band.png", "PNG (*.png)")
            if not path:
                return None
        D.render_png(self.res, path, ref=None if self.res2 is not None else self._solid(self.rf.currentData()),
                     extra=[self.res2] if self.res2 is not None else None)
        self.info.setText(f"저장함: {path}")
        return path

    def closeEvent(self, ev):
        self._restore(); super().closeEvent(ev)

    def reject(self):
        self._restore(); super().reject()

    def _restore(self):
        self._clear()
        try:
            self.app.rw.Render()
        except Exception:
            pass
        if self._obs is not None:
            self.app.iren.RemoveObserver(self._obs); self._obs = None


class DistanceUI:
    def __init__(self, app):
        self.app = app; self.dialog = None; self.buttons = []
        self._add_buttons()
        orig = app.refresh_view

        def refresh_view(*a, **k):   # 다시 그린 뒤에도 창이 떠 있으면 다시 칠한다(앱이 부품 그림을 새로 만들므로)
            r = orig(*a, **k)
            if self.dialog is not None and self.dialog.isVisible():
                self.dialog.after_rebuild()
            return r
        app.refresh_view = refresh_view

    def _add_buttons(self):
        app = self.app
        for wk in WBS:
            if wk not in getattr(app, "wb_keys", []):
                continue
            hl = app.tabs.widget(app.wb_keys.index(wk)).layout()
            at = next((i for i in range(hl.count()) if hl.itemAt(i).spacerItem() is not None), hl.count())
            b = QToolButton(); b.setIcon(app._icon("↔", "#c62828")); b.setIconSize(QSize(30, 30)); b.setText("거리 분석")
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setAutoRaise(True); b.setMinimumWidth(62)
            b.setToolTip("두 부품 사이 가장 가까운 거리를 색 띠로 칠합니다(카티아 Distance and Band Analysis) — 규정 틈 · 겹침 · 도는 칼날")
            b.setObjectName(f"dist_band_{wk}"); b.clicked.connect(lambda _=False: self.open())
            hl.insertWidget(at, b); self.buttons.append(b)
            if hasattr(app, "tool_btns"):
                app.tool_btns.append((b, "dist_band"))

    def open(self, target=None, ref=None):
        app = self.app
        n = len({info[0] for info in getattr(app, "pick_index", {}).values() if info[1] == "face"})
        if n < 2:
            app.statusBar().showMessage("부품이 2개 이상 그려져 있어야 합니다(대상 · 기준)"); return None
        if self.dialog is not None:
            self.dialog.close()
        self.dialog = DistanceDialog(self, target, ref); self.dialog.show(); self.dialog.run()
        return self.dialog


def install(app):
    """앱에 [거리 분석] 단추(조립 · 곡면 탭)를 붙인다. 두 번 불러도 한 번만."""
    if getattr(app, "dist_band_ui", None) is None:
        app.dist_band_ui = DistanceUI(app)
        app.distance_band = app.dist_band_ui.open
    return app.dist_band_ui
