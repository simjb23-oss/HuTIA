# 휴티아 (HuCAD) v0.1 — 원액기 부품 3D 설계 도구 (1단계: 스케치 -> 돌출 · 회전)
# 원칙: 네트워크 코드 없음 · PC 밖으로 나가는 것 없음 · 보기는 기존 "휴뷰3D"를 그대로 씀(중복 안 만듦)
#
# 쓰는 법
#   1) 평면(XY)에 점을 눌러 닫힌 도형(사각형·다각형)을 그리거나, 사각형/원 단추로 바로 만든다.
#   2) [돌출]로 두께를 주거나 [회전]으로 축을 중심으로 360도(또는 지정 각) 돌려 입체를 만든다.
#   3) [STEP 저장]으로 파일로 내보내고, [휴뷰3D로 보기]로 바로 돌려 본다.
#
# 엔진: cadquery(OpenCascade 파이썬 바인딩) — 읽기·쓰기 모두 로컬.

import sys, os, math, tempfile, subprocess, json

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGraphicsView,
    QGraphicsScene, QToolBar, QLabel, QDialog, QFormLayout, QDoubleSpinBox,
    QDialogButtonBox, QListWidget, QMessageBox, QFileDialog, QStatusBar, QSpinBox,
    QCheckBox, QInputDialog
)
from PySide6.QtGui import QPen, QBrush, QColor, QPainter, QAction
from PySide6.QtCore import Qt, QPointF

import cadquery as cq
import hutia_engine as E
from OCP.IGESControl import IGESControl_Reader
from OCP.BRepBuilderAPI import BRepBuilderAPI_Sewing, BRepBuilderAPI_MakeSolid
from OCP.TopoDS import TopoDS
from OCP.TopAbs import TopAbs_SHELL
from OCP.TopExp import TopExp_Explorer
from OCP.IFSelect import IFSelect_RetDone

SCALE = 4.0  # 화면 픽셀 / mm (그리드 40px = 10mm)
GRID_MM = 10


def import_iges_as_solid(path):
    """IGES는 면(surface) 포맷이라 그냥 읽으면 솔리드가 아니다 — 이어붙이기(sew) 후 솔리드화해야 한다."""
    r = IGESControl_Reader()
    status = r.ReadFile(path)
    if status != IFSelect_RetDone:
        raise RuntimeError("IGES 파일을 읽을 수 없습니다(형식이 다르거나 깨졌을 수 있습니다).")
    r.TransferRoots()
    raw = r.OneShape()
    if raw.IsNull():
        raise RuntimeError("IGES 안에 모양이 없습니다.")
    sewer = BRepBuilderAPI_Sewing(1e-3)
    sewer.Add(raw)
    sewer.Perform()
    sewn = sewer.SewedShape()
    shell = None
    if sewn.ShapeType().name == "SHELL":
        shell = TopoDS.Shell_s(sewn)
    else:
        exp = TopExp_Explorer(sewn, TopAbs_SHELL)
        if exp.More():
            shell = TopoDS.Shell_s(exp.Current())
    if shell is None:
        # 닫힌 덩어리가 안 되면(열린 면들) 면 그대로라도 보여준다
        return cq.Workplane(obj=cq.occ_impl.shapes.Shape(sewn))
    maker = BRepBuilderAPI_MakeSolid(shell)
    solid = maker.Solid()
    return cq.Workplane(obj=cq.occ_impl.shapes.Shape(solid))

# ───────────────────────── 치수 입력 대화상자 ─────────────────────────

class RectDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("사각형 치수")
        f = QFormLayout(self)
        self.w = QDoubleSpinBox(); self.w.setRange(0.1, 5000); self.w.setValue(50); self.w.setSuffix(" mm")
        self.h = QDoubleSpinBox(); self.h.setRange(0.1, 5000); self.h.setValue(30); self.h.setSuffix(" mm")
        f.addRow("가로(X)", self.w)
        f.addRow("세로(Y)", self.h)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        f.addWidget(bb)

class CircleDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("원 치수")
        f = QFormLayout(self)
        self.d = QDoubleSpinBox(); self.d.setRange(0.1, 5000); self.d.setValue(40); self.d.setSuffix(" mm (지름)")
        f.addRow("지름", self.d)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        f.addWidget(bb)

class ExtrudeDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("돌출")
        f = QFormLayout(self)
        self.depth = QDoubleSpinBox(); self.depth.setRange(-5000, 5000); self.depth.setValue(20); self.depth.setSuffix(" mm")
        f.addRow("두께(깊이)", self.depth)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        f.addWidget(bb)

class RevolveDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("회전(돌려 깎기)")
        f = QFormLayout(self)
        self.angle = QDoubleSpinBox(); self.angle.setRange(1, 360); self.angle.setValue(360); self.angle.setSuffix(" 도")
        self.axis = QListWidget(); self.axis.addItems(["Y축 (세로 가운데선)", "X축 (가로 가운데선)"])
        self.axis.setCurrentRow(0); self.axis.setFixedHeight(50)
        f.addRow("회전 각", self.angle)
        f.addRow("회전 축", self.axis)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        f.addWidget(bb)

class HoleDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("구멍")
        f = QFormLayout(self)
        self.d = QDoubleSpinBox(); self.d.setRange(0.1, 5000); self.d.setValue(10); self.d.setSuffix(" mm (지름)")
        self.x = QDoubleSpinBox(); self.x.setRange(-5000, 5000); self.x.setValue(0); self.x.setSuffix(" mm (X 위치)")
        self.y = QDoubleSpinBox(); self.y.setRange(-5000, 5000); self.y.setValue(0); self.y.setSuffix(" mm (Y 위치)")
        f.addRow("지름", self.d); f.addRow("X 위치", self.x); f.addRow("Y 위치", self.y)
        f.addRow(QLabel("위(+Z)에서 아래로 뚫어 관통시킵니다."))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        f.addWidget(bb)

class FilletDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("모깎기(필렛)")
        f = QFormLayout(self)
        self.r = QDoubleSpinBox(); self.r.setRange(0.1, 500); self.r.setValue(2); self.r.setSuffix(" mm (반지름)")
        f.addRow("반지름", self.r)
        f.addRow(QLabel("모든 모서리를 한꺼번에 둥글립니다."))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        f.addWidget(bb)

class CombineDialog(QDialog):
    """이미 입체가 있을 때, 새로 만든 입체를 어떻게 합칠지 고르는 대화상자."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("합치는 방법")
        f = QFormLayout(self)
        self.mode = QListWidget()
        self.mode.addItems(["합치기(union) — 두 입체를 하나로", "빼기(cut) — 기존 입체에서 이번 모양 파내기",
                             "교집합(intersect) — 겹친 부분만 남기기"])
        self.mode.setCurrentRow(0); self.mode.setFixedHeight(70)
        f.addRow(self.mode)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        f.addWidget(bb)

    def value(self):
        return ["union", "cut", "intersect"][self.mode.currentRow()]

# ───────────────────────── 스케치 화면 ─────────────────────────

class SketchView(QGraphicsView):
    """XY 평면에 점을 눌러 다각형을 그리는 캔버스. 닫힌 도형 하나만 다룬다(1단계)."""
    def __init__(self, status: QStatusBar):
        self.scene = QGraphicsScene(-400, -400, 800, 800)
        super().__init__(self.scene)
        self.setRenderHint(QPainter.Antialiasing)
        self.status = status
        self.points_mm = []   # [(x_mm, y_mm), ...]
        self._draw_grid()
        self._temp_items = []

    def _draw_grid(self):
        pen = QPen(QColor(230, 230, 230)); pen.setWidth(0)
        for i in range(-20, 21):
            p = i * GRID_MM * SCALE
            self.scene.addLine(p, -400, p, 400, pen)
            self.scene.addLine(-400, p, 400, p, pen)
        axis = QPen(QColor(150, 150, 150)); axis.setWidth(0)
        self.scene.addLine(-400, 0, 400, 0, axis)
        self.scene.addLine(0, -400, 0, 400, axis)

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            sp = self.mapToScene(ev.pos())
            x_mm = round(sp.x() / SCALE / 1.0, 1)
            y_mm = round(-sp.y() / SCALE, 1)
            # 그리드에 붙이기(2mm 단위)
            x_mm = round(x_mm / 2) * 2
            y_mm = round(y_mm / 2) * 2
            self.points_mm.append((x_mm, y_mm))
            self.redraw_points()
            self.status.showMessage(f"점 추가: ({x_mm}, {y_mm}) mm · 점 {len(self.points_mm)}개 · 더블클릭으로 닫기")
        super().mousePressEvent(ev)

    def mouseDoubleClickEvent(self, ev):
        self.close_shape()

    def redraw_points(self):
        for it in self._temp_items:
            self.scene.removeItem(it)
        self._temp_items = []
        pen = QPen(QColor(40, 140, 40)); pen.setWidth(2)
        brush = QBrush(QColor(40, 140, 40))
        pts = [QPointF(x * SCALE, -y * SCALE) for x, y in self.points_mm]
        for i, p in enumerate(pts):
            dot = self.scene.addEllipse(p.x() - 3, p.y() - 3, 6, 6, pen, brush)
            self._temp_items.append(dot)
            if i > 0:
                line = self.scene.addLine(pts[i - 1].x(), pts[i - 1].y(), p.x(), p.y(), pen)
                self._temp_items.append(line)

    def close_shape(self):
        if len(self.points_mm) < 3:
            self.status.showMessage("점 3개 이상 눌러야 닫힌 도형이 됩니다.")
            return
        pts = [QPointF(x * SCALE, -y * SCALE) for x, y in self.points_mm]
        pen = QPen(QColor(40, 140, 40)); pen.setWidth(2)
        line = self.scene.addLine(pts[-1].x(), pts[-1].y(), pts[0].x(), pts[0].y(), pen)
        self._temp_items.append(line)
        self.status.showMessage(f"도형 닫음 · 점 {len(self.points_mm)}개 · 이제 [돌출] 또는 [회전]")

    def set_rect(self, w, h):
        self.clear_points()
        self.points_mm = [(0, 0), (w, 0), (w, h), (0, h)]
        self.redraw_points(); self.close_shape()

    def set_circle(self, diameter, n=48):
        self.clear_points()
        r = diameter / 2
        self.points_mm = [
            (round(r * math.cos(2 * math.pi * i / n), 2), round(r * math.sin(2 * math.pi * i / n), 2))
            for i in range(n)
        ]
        self.redraw_points(); self.close_shape()

    def clear_points(self):
        for it in self._temp_items:
            self.scene.removeItem(it)
        self._temp_items = []
        self.points_mm = []

# ───────────────────────── 메인 창 ─────────────────────────

class HuCAD(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("휴티아 — 원액기 부품 3D 설계 (0.1)")
        self.resize(1100, 760)
        self.solid = None        # 현재 입체(cadquery Workplane 결과)
        self.history = []        # 되돌리기용 간단 기록 [("extrude", args), ...]

        self.status = QStatusBar(); self.setStatusBar(self.status)
        self.sketch = SketchView(self.status)

        central = QWidget(); lay = QHBoxLayout(central)
        lay.addWidget(self.sketch, 3)

        side = QWidget(); sidelay = QVBoxLayout(side)
        sidelay.addWidget(QLabel("<b>만든 입체</b>"))
        self.model_list = QListWidget()
        sidelay.addWidget(self.model_list)
        sidelay.addStretch()
        lay.addWidget(side, 1)

        self.setCentralWidget(central)
        self._build_toolbar()
        self.status.showMessage("평면에 점을 눌러 도형을 그리세요(더블클릭으로 닫기). 또는 사각형·원 단추.")

    def _build_toolbar(self):
        tb = QToolBar("도구"); self.addToolBar(tb)

        def act(text, fn):
            a = QAction(text, self); a.triggered.connect(fn); tb.addAction(a); return a

        act("사각형", self.on_rect)
        act("원", self.on_circle)
        act("새 스케치", self.on_clear)
        tb.addSeparator()
        act("돌출", self.on_extrude)
        act("회전(돌려 깎기)", self.on_revolve)
        tb.addSeparator()
        act("구멍", self.on_hole)
        act("필렛", self.on_fillet)
        tb.addSeparator()
        act("속 비우기", self.on_shell)
        act("구멍 패턴", self.on_pattern)
        act("보스", self.on_boss)
        act("리브", self.on_rib)
        act("스크류", self.on_screw)
        tb.addSeparator()
        act("단면 보기", self.on_section)
        act("간섭 검사", self.on_interference)
        act("렌더링(PNG)", self.on_render)
        tb.addSeparator()
        act("IGES 열기", self.on_open_iges)
        act("STEP 저장", self.on_save_step)
        act("휴뷰3D로 보기", self.on_view_3d)

    # ── 스케치 단추 ──
    def on_rect(self):
        d = RectDialog(self)
        if d.exec() == QDialog.Accepted:
            self.sketch.set_rect(d.w.value(), d.h.value())

    def on_circle(self):
        d = CircleDialog(self)
        if d.exec() == QDialog.Accepted:
            self.sketch.set_circle(d.d.value())

    def on_clear(self):
        self.sketch.clear_points()
        self.status.showMessage("스케치를 지웠습니다.")

    # ── 입체 만들기 ──
    def _current_wire_points(self):
        pts = self.sketch.points_mm
        if len(pts) < 3:
            QMessageBox.warning(self, "휴티아", "먼저 점 3개 이상으로 닫힌 도형을 그려 주세요.")
            return None
        return pts

    def on_extrude(self):
        pts = self._current_wire_points()
        if not pts: return
        d = ExtrudeDialog(self)
        if d.exec() != QDialog.Accepted: return
        depth = d.depth.value()
        try:
            wp = cq.Workplane("XY").polyline(pts).close().extrude(depth)
        except Exception as e:
            QMessageBox.critical(self, "휴티아", f"돌출 실패: {e}")
            return
        self._add_solid(wp, f"돌출 {depth}mm (점 {len(pts)}개)")

    def on_revolve(self):
        pts = self._current_wire_points()
        if not pts: return
        d = RevolveDialog(self)
        if d.exec() != QDialog.Accepted: return
        angle = d.angle.value()
        axis_y = (d.axis.currentRow() == 0)  # Y축: 프로파일의 x=0 선을 축으로 본다
        try:
            wp = cq.Workplane("XY").polyline(pts).close()
            if axis_y:
                solid = wp.revolve(angle, (0, 0, 0), (0, 1, 0))
            else:
                solid = wp.revolve(angle, (0, 0, 0), (1, 0, 0))
        except Exception as e:
            QMessageBox.critical(self, "휴티아", f"회전 실패: {e}\n(프로파일이 축을 가로지르면 실패합니다 — 축 쪽 점을 x=0 또는 y=0 에 두세요)")
            return
        self._add_solid(solid, f"회전 {angle}도 (점 {len(pts)}개)")

    def _add_solid(self, wp, label):
        if self.solid is None:
            self.solid = wp
            mode_txt = ""
        else:
            cd = CombineDialog(self)
            if cd.exec() != QDialog.Accepted:
                self.status.showMessage("취소했습니다 — 이번 입체는 합치지 않았습니다.")
                return
            mode = cd.value()
            try:
                if mode == "union":
                    self.solid = self.solid.union(wp)
                elif mode == "cut":
                    self.solid = self.solid.cut(wp)
                else:
                    self.solid = self.solid.intersect(wp)
            except Exception as e:
                QMessageBox.critical(self, "휴티아", f"{mode} 실패: {e}")
                return
            mode_txt = f" [{mode}]"
        self.model_list.addItem(label + mode_txt)
        self.status.showMessage(f"{label}{mode_txt} · 입체 만듦. [STEP 저장] 또는 [휴뷰3D로 보기]")

    # ── 구멍 · 필렛 ──
    def on_hole(self):
        if self.solid is None:
            QMessageBox.warning(self, "휴티아", "먼저 돌출·회전으로 입체를 만들어 주세요.")
            return
        d = HoleDialog(self)
        if d.exec() != QDialog.Accepted:
            return
        dia, x, y = d.d.value(), d.x.value(), d.y.value()
        try:
            bbox = self.solid.val().BoundingBox()
            height = (bbox.zmax - bbox.zmin) + 20
            cutter = (cq.Workplane("XY").workplane(offset=bbox.zmax + 10)
                      .center(x, y).circle(dia / 2).extrude(-height))
            self.solid = self.solid.cut(cutter)
        except Exception as e:
            QMessageBox.critical(self, "휴티아", f"구멍 실패: {e}")
            return
        self.model_list.addItem(f"구멍 지름{dia}mm @({x},{y})")
        self.status.showMessage("구멍을 뚫었습니다.")

    def on_fillet(self):
        if self.solid is None:
            QMessageBox.warning(self, "휴티아", "먼저 돌출·회전으로 입체를 만들어 주세요.")
            return
        d = FilletDialog(self)
        if d.exec() != QDialog.Accepted:
            return
        r = d.r.value()
        try:
            self.solid = self.solid.edges().fillet(r)
        except Exception as e:
            QMessageBox.critical(self, "휴티아", f"필렛 실패(반지름이 너무 크면 실패합니다): {e}")
            return
        self.model_list.addItem(f"필렛 {r}mm(모든 모서리)")
        self.status.showMessage("모든 모서리를 둥글렸습니다.")

    # ── 3단계 ──
    def _need_solid(self):
        if self.solid is None:
            QMessageBox.warning(self, "휴티아", "먼저 돌출·회전으로 입체를 만들어 주세요.")
            return False
        return True

    def _nums(self, title, labels_defaults):
        out = []
        for lab, dv in labels_defaults:
            v, ok = QInputDialog.getDouble(self, title, lab, dv, -5000, 5000, 2)
            if not ok: return None
            out.append(v)
        return out

    def _apply(self, fn, label):
        try:
            self.solid = fn()
        except Exception as e:
            QMessageBox.critical(self, "휴티아", f"{label} 실패: {e}")
            return
        self.model_list.addItem(label); self.status.showMessage(label + " 완료")

    def on_shell(self):
        if not self._need_solid(): return
        v = self._nums("속 비우기", [("벽 두께(mm)", 2.0)])
        if v: self._apply(lambda: E.shell_out(self.solid, v[0]), f"속 비우기 벽{v[0]}mm(윗면 열림)")

    def on_pattern(self):
        if not self._need_solid(): return
        v = self._nums("구멍 패턴(원형)", [("지름(mm)", 5), ("중심 X", 0), ("중심 Y", 0), ("배치 반지름", 20), ("개수", 6)])
        if v: self._apply(lambda: E.hole_pattern(self.solid, v[0], E.circular_points(v[1], v[2], v[3], int(v[4]))),
                          f"구멍 패턴 지름{v[0]} x{int(v[4])}")

    def on_boss(self):
        if not self._need_solid(): return
        v = self._nums("보스", [("X", 0), ("Y", 0), ("바깥 지름", 10), ("높이", 8), ("나사 구멍 지름(0=없음)", 3)])
        if v: self._apply(lambda: E.add_boss(self.solid, v[0], v[1], v[2], v[3], v[4]), f"보스 지름{v[2]} 높이{v[3]}")

    def on_rib(self):
        if not self._need_solid(): return
        v = self._nums("리브", [("시작 X", 0), ("시작 Y", 0), ("끝 X", 30), ("끝 Y", 0), ("두께", 2), ("높이", 10)])
        if v: self._apply(lambda: E.add_rib(self.solid, *v), "리브")

    def on_screw(self):
        v = self._nums("스크류(맷돌)", [("날 바깥 반지름", 15), ("중심축 반지름", 9), ("피치(한 바퀴 높이)", 12), ("전체 높이", 60)])
        if v: self._add_solid(E.screw(*v), f"스크류 R{v[0]} 피치{v[2]} 높이{v[3]}")

    def on_section(self):
        if not self._need_solid(): return
        keep = self.solid
        v = self._nums("단면 보기", [("자르는 위치(Y, mm)", 0)])
        if not v: return
        try:
            cut = E.section_cut(keep, "XZ", v[0])
            tmp = os.path.join(tempfile.gettempdir(), "hutia_section.step")
            cq.exporters.export(cut, tmp)
        except Exception as e:
            QMessageBox.critical(self, "휴티아", f"단면 실패: {e}"); return
        viewer = find_huview3d()
        if viewer: subprocess.Popen([viewer, tmp])
        self.status.showMessage("단면을 휴뷰3D로 열었습니다(원래 입체는 그대로입니다).")

    def on_interference(self):
        path, _ = QFileDialog.getOpenFileName(self, "겹침을 볼 다른 부품(STEP)", "", "STEP (*.step *.stp)")
        if not path or not self._need_solid(): return
        other = cq.Workplane(obj=cq.importers.importStep(path).val())
        vol = E.interference(self.solid, other)
        QMessageBox.information(self, "간섭 검사", "겹치지 않습니다." if vol < 1e-3 else f"겹치는 부피 {vol:.1f} mm³ — 간섭 있음")

    def on_render(self):
        if not self._need_solid(): return
        mats = list(E.PRESETS.keys())
        m, ok = QInputDialog.getItem(self, "렌더링", "재질", mats, 0, False)
        if not ok: return
        path, _ = QFileDialog.getSaveFileName(self, "PNG로 저장", "render.png", "PNG (*.png)")
        if not path: return
        try:
            E.render_png(self.solid, path, m)
        except Exception as e:
            QMessageBox.critical(self, "휴티아", f"렌더링 실패: {e}"); return
        self.status.showMessage(f"렌더링 저장: {path}")

    # ── IGES 열기 ──
    def on_open_iges(self):
        path, _ = QFileDialog.getOpenFileName(self, "IGES 열기", "", "IGES (*.igs *.iges)")
        if not path:
            return
        try:
            wp = import_iges_as_solid(path)
            v = wp.val().Volume()
        except Exception as e:
            QMessageBox.critical(self, "휴티아", f"IGES 읽기 실패: {e}")
            return
        self._add_solid(wp, f"IGES 불러옴({os.path.basename(path)})")

    # ── 내보내기 · 보기 ──
    def on_save_step(self):
        if self.solid is None:
            QMessageBox.warning(self, "휴티아", "먼저 돌출·회전으로 입체를 만들어 주세요.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "STEP으로 저장", "part.step", "STEP (*.step *.stp)")
        if not path: return
        cq.exporters.export(self.solid, path)
        self.status.showMessage(f"저장함: {path}")

    def on_view_3d(self):
        if self.solid is None:
            QMessageBox.warning(self, "휴티아", "먼저 돌출·회전으로 입체를 만들어 주세요.")
            return
        tmp = os.path.join(tempfile.gettempdir(), "hucad_preview.step")
        cq.exporters.export(self.solid, tmp)
        viewer = find_huview3d()
        if not viewer:
            QMessageBox.information(self, "휴티아", f"휴뷰3D(HuView3D.exe)를 찾지 못했습니다.\nSTEP은 여기 저장했습니다: {tmp}")
            return
        subprocess.Popen([viewer, tmp])
        self.status.showMessage(f"휴뷰3D로 열었습니다: {tmp}")


def find_huview3d():
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(here, "..", "..", "..", "..", "pc장곽민 화이트해커", "work", "huview", "HuView3D.exe"),
    ]
    for c in candidates:
        c = os.path.normpath(c)
        if os.path.exists(c):
            return c
    return None


def selftest():
    """GUI 없이 엔진만 시험: 사각형 돌출, 원 회전이 입체가 되는지 확인."""
    ok = True
    try:
        box = cq.Workplane("XY").polyline([(0, 0), (50, 0), (50, 30), (0, 30)]).close().extrude(20)
        v = box.val().Volume()
        assert abs(v - 50 * 30 * 20) < 1.0, f"사각형 돌출 부피 틀림: {v}"
        print("OK   사각형 돌출 부피 =", round(v, 1), "mm3 (기대", 50*30*20, ")")
    except Exception as e:
        print("FAIL 사각형 돌출:", e); ok = False

    try:
        prof = cq.Workplane("XY").polyline([(0, 0), (20, 0), (20, 40), (0, 40)]).close()
        rev = prof.revolve(360, (0, 0, 0), (0, 1, 0))
        v = rev.val().Volume()
        expect = math.pi * 20 * 20 * 40
        assert abs(v - expect) / expect < 0.02, f"회전 부피 틀림: {v} vs {expect}"
        print(f"OK   원통 회전(360도) 부피 약 {v:.0f} mm3 (기대 약 {expect:.0f})")
    except Exception as e:
        print("FAIL 회전:", e); ok = False

    try:
        import tempfile
        d = cq.Workplane("XY").circle(20).extrude(10)
        p = os.path.join(tempfile.gettempdir(), "hucad_selftest.step")
        cq.exporters.export(d, p)
        assert os.path.exists(p) and os.path.getsize(p) > 0
        print("OK   STEP 저장:", p, os.path.getsize(p), "bytes")
    except Exception as e:
        print("FAIL STEP 저장:", e); ok = False

    try:
        box = cq.Workplane("XY").polyline([(0, 0), (50, 0), (50, 30), (0, 30)]).close().extrude(20)
        bbox = box.val().BoundingBox()
        cutter = (cq.Workplane("XY").workplane(offset=bbox.zmax + 10)
                  .center(25, 15).circle(2.5).extrude(-(bbox.zmax - bbox.zmin + 20)))
        holed = box.cut(cutter)
        expect = 50 * 30 * 20 - math.pi * 2.5 * 2.5 * 20
        v = holed.val().Volume()
        assert abs(v - expect) / expect < 0.01, f"구멍 부피 틀림: {v} vs {expect}"
        print(f"OK   구멍(지름5mm 관통) 부피 {v:.1f} mm3 (기대 {expect:.1f})")
    except Exception as e:
        print("FAIL 구멍:", e); ok = False

    try:
        fil = holed.edges().fillet(2)
        v = fil.val().Volume()
        assert v > 0
        print(f"OK   필렛(반지름2mm, 모든 모서리) 부피 {v:.1f} mm3")
    except Exception as e:
        print("FAIL 필렛:", e); ok = False

    try:
        a = cq.Workplane("XY").box(20, 20, 20)
        b = cq.Workplane("XY").center(10, 0).box(20, 20, 20)
        u, c, i = a.union(b), a.cut(b), a.intersect(b)
        assert abs(u.val().Volume() - 12000) < 1
        assert abs(c.val().Volume() - 4000) < 1
        assert abs(i.val().Volume() - 4000) < 1
        print(f"OK   불리언 union={u.val().Volume():.0f} cut={c.val().Volume():.0f} intersect={i.val().Volume():.0f}")
    except Exception as e:
        print("FAIL 불리언:", e); ok = False

    try:
        from OCP.IGESControl import IGESControl_Writer
        box2 = cq.Workplane("XY").polyline([(0, 0), (50, 0), (50, 30), (0, 30)]).close().extrude(20)
        igp = os.path.join(tempfile.gettempdir(), "hucad_selftest.igs")
        w = IGESControl_Writer("MM", 0)
        w.AddShape(box2.val().wrapped)
        w.ComputeModel()
        w.Write(igp)
        back = import_iges_as_solid(igp)
        v = back.val().Volume()
        assert abs(v - 30000) < 1, f"IGES 왕복 부피 틀림: {v}"
        print(f"OK   IGES 왕복(쓰기→읽기, 이어붙이기+솔리드화) 부피 {v:.1f} mm3 (기대 30000)")
    except Exception as e:
        print("FAIL IGES:", e); ok = False

    try:
        import selftest3  # 3단계 엔진(속 비우기 · 구배 · 패턴 · 보스 · 리브 · 간섭 · 단면 · 스크류 · 렌더링)
    except SystemExit as e:
        if e.code: ok = False

    print("ALL PASS" if ok else "SOME FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    app = QApplication(sys.argv)
    w = HuCAD()
    w.show()
    sys.exit(app.exec())
