# 휴티아 금형 패널 — 구배 색 지도 · 언더컷 · 수축률 · 코어/캐비티 STEP 내보내기 (주철민, 계산은 곽두팔 hutia_mold)
# 쓰는 법(앱, 철중 님):
#   panel = MoldPanel(parent, get_shape=lambda: (부품 이름, 부품 Workplane))   # 오른쪽 도크 등에 넣는다
#   panel.colorsReady.connect(lambda rgb: color_actor(부품 actor, rgb))   # {면 번호: (r, g, b) 0~1} — 앱 _poly_faces 의 "face" 번호와 같다
#   panel.faceClicked.connect(lambda i: 앱이 그 면을 고름)                 # 문제 목록에서 누른 면
#   panel.cleared.connect(lambda: 원래 색으로)
# 색: 캐비티 초록 · 코어 파랑 · 구배 부족 노랑 · 언더컷 · 파팅 걸침 빨강 (빼는 방향에 수직인 평면은 연한 초록/파랑).
# 파일 쓰기는 사람이 고른 폴더에 STEP · md 만. 네트워크 없음.
import math, os

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QComboBox, QDoubleSpinBox, QPushButton, QListWidget,
    QListWidgetItem, QFileDialog, QMessageBox, QApplication, QGroupBox
)
from PySide6.QtGui import QColor
from PySide6.QtCore import Qt, Signal

COLORS = {  # (r, g, b) 0~1
    "cavity": (0.18, 0.61, 0.31), "cavity_flat": (0.62, 0.85, 0.66),
    "core": (0.11, 0.36, 0.78), "core_flat": (0.62, 0.74, 0.93),
    "straight": (0.98, 0.80, 0.10), "mixed": (0.86, 0.15, 0.15), "undercut": (0.86, 0.15, 0.15),
}
LEGEND = [("cavity", "캐비티(구배 +)"), ("core", "코어(구배 −)"), ("straight", "구배 부족"), ("undercut", "언더컷 · 파팅 걸침")]
PULLS = [("+Z (위로)", (0, 0, 1)), ("−Z (아래로)", (0, 0, -1)), ("+Y", (0, 1, 0)), ("−Y", (0, -1, 0)), ("+X", (1, 0, 0)), ("−X", (-1, 0, 0))]


# ── 계산(화면 없이도 쓰는 것) ──
def face_class(fa, uc):
    """draft_analysis · undercuts 결과 → {면 번호: 색 이름}. 언더컷이 가장 앞선다."""
    out = {}
    for f in fa:
        s = f["side"]
        if s == "flat":
            s = "cavity_flat" if f["draft_min"] >= 89.0 else "core_flat"
        out[f["i"]] = s
    for u in uc:
        out[u["i"]] = "undercut"
    return out


def face_rgb(fa, uc):
    return {i: COLORS[k] for i, k in face_class(fa, uc).items()}


def issues(fa, uc, min_draft):
    """문제 목록 [(면 번호, 글)] — hutia_mold.check 와 같은 말, 계산은 한 번만."""
    out = []
    for f in fa:
        if f["side"] == "straight":
            out.append((f["i"], f"구배 부족 · 면 {f['i']} ({f['kind']}, {f['area']:.0f}㎟) {f['draft_min']:.2f}°~{f['draft_max']:.2f}° — {min_draft:g}° 이상"))
        elif f["side"] == "mixed":
            out.append((f["i"], f"파팅 걸침 · 면 {f['i']} ({f['kind']}) {f['draft_min']:.1f}°~{f['draft_max']:.1f}° — 면을 나누거나 파팅선을 면 끝으로"))
    for u in uc:
        out.append((u["i"], f"언더컷 · 면 {u['i']} ({u['area']:.0f}㎟) 막힘 {u['blocked']}/{u['of']}점 — 슬라이드 · 리프터"))
    return out


def color_polydata(pd, rgb, base=(0.78, 0.80, 0.82)):
    """앱이 만든 polydata(셀마다 "face" 번호)에 셀 색 "mold_rgb" 를 붙인다."""
    import vtk
    fid = pd.GetCellData().GetArray("face")
    arr = vtk.vtkUnsignedCharArray(); arr.SetName("mold_rgb"); arr.SetNumberOfComponents(3)
    for c in range(pd.GetNumberOfCells()):
        r, g, b = rgb.get(int(fid.GetValue(c)), base) if fid is not None else base
        arr.InsertNextTuple3(int(r * 255), int(g * 255), int(b * 255))
    pd.GetCellData().AddArray(arr)
    return arr


def color_actor(actor, rgb):
    """부품 actor 를 구배 색으로. rgb 가 None 이면 원래 색으로 되돌린다."""
    m = actor.GetMapper(); pd = m.GetInput()
    if rgb is None:
        m.ScalarVisibilityOff(); return
    color_polydata(pd, rgb)
    m.SetScalarModeToUseCellFieldData(); m.SelectColorArray("mold_rgb"); m.SetColorModeToDirectScalars(); m.ScalarVisibilityOn()
    m.Modified()


def poly_faces(solid):
    """앱 _poly_faces 와 같은 방식(면마다 삼각형 + "face" 번호) — 패널 혼자 그림을 뽑을 때."""
    import vtk
    s = solid.val() if hasattr(solid, "val") else solid
    pts, polys, fid = vtk.vtkPoints(), vtk.vtkCellArray(), vtk.vtkIntArray(); fid.SetName("face")
    for i, f in enumerate(s.Faces()):
        vs, ts = f.tessellate(0.05, 0.2)
        base = pts.GetNumberOfPoints()
        for v in vs:
            pts.InsertNextPoint(v.x, v.y, v.z)
        for a, b, c in ts:
            polys.InsertNextCell(3); polys.InsertCellPoint(base + a); polys.InsertCellPoint(base + b); polys.InsertCellPoint(base + c)
            fid.InsertNextValue(i)
    pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetPolys(polys); pd.GetCellData().AddArray(fid)
    return pd


def render_png(solid, rgb, path, size=(640, 480), view=(1, -1.3, 0.9)):
    """색 지도를 화면 밖에서 그려 PNG 로(보고서 · 시험용)."""
    import vtk
    pd = poly_faces(solid)
    m = vtk.vtkPolyDataMapper(); m.SetInputData(pd)
    a = vtk.vtkActor(); a.SetMapper(m); color_actor(a, rgb)
    r = vtk.vtkRenderer(); r.SetBackground(0.98, 0.99, 0.98); r.AddActor(a)
    rw = vtk.vtkRenderWindow(); rw.SetOffScreenRendering(1); rw.AddRenderer(r); rw.SetSize(*size)
    cam = r.GetActiveCamera(); cam.SetPosition(*view); cam.SetFocalPoint(0, 0, 0); cam.SetViewUp(0, 0, 1); r.ResetCamera()
    rw.Render()
    w = vtk.vtkWindowToImageFilter(); w.SetInput(rw); w.Update()
    out = vtk.vtkPNGWriter(); out.SetFileName(path); out.SetInputConnection(w.GetOutputPort()); out.Write()
    return path


def to_z(shape, pull):
    """빼는 방향이 +Z 가 되게 돌린 모양과 되돌리는 함수. split_mold 는 +Z 로 빼는 금형만 나눈다."""
    import cadquery as cq
    s = shape.val() if hasattr(shape, "val") else shape
    n = math.sqrt(sum(x * x for x in pull)) or 1.0
    p = [x / n for x in pull]
    ang = math.degrees(math.acos(max(-1.0, min(1.0, p[2]))))
    if ang < 1e-9:
        return cq.Workplane().add(s), lambda w: w
    axis = (p[1], -p[0], 0.0) if abs(ang - 180) > 1e-9 else (1.0, 0.0, 0.0)   # pull × Z
    rot = lambda w, a: cq.Workplane().add((w.val() if hasattr(w, "val") else w).rotate((0, 0, 0), axis, a))
    return rot(s, ang), lambda w: rot(w, -ang)


def export_mold(shape, folder, name="part", pull=(0, 0, 1), material="PP", pct=None, min_draft=1.0):
    """수축 보정 → 빼는 방향으로 돌려 코어 · 캐비티 나누기 → 원래 방향으로 되돌려 STEP 두 개 + 점검 보고서 md.
    반환 {"cavity", "core", "report", "pct", "parting_z"} (파일 경로)."""
    import cadquery as cq
    import hutia_mold as HM
    sh, pct = HM.shrink(shape, material, pct)
    from OCP.BRepTools import BRepTools
    BRepTools.Clean_s(sh.val().wrapped)   # 화면에 그린 부품은 삼각형이 붙어 있고, 수축 뒤에도 옛 크기 삼각형이 남아 블록 크기가 틀어진다
    zs, back = to_z(sh, pull)
    sp = HM.split_mold(zs)
    os.makedirs(folder, exist_ok=True)
    safe = "".join(ch for ch in name if ch not in '\\/:*?"<>|').strip() or "part"
    out = {"pct": pct, "parting_z": sp["parting_z"]}
    for k in ("cavity", "core"):
        p = os.path.join(folder, f"{safe}_{k}.step")
        cq.exporters.export(back(sp[k]), p)
        out[k] = p
    rp = os.path.join(folder, f"{safe}_금형점검.md")
    md = HM.report_md(safe, shape, material, tuple(pull), min_draft)
    md = md.replace(f"수축률 {HM.SHRINK.get(material, 1.0)}%", f"수축률 {pct:g}%")
    with open(rp, "w", encoding="utf-8") as f:
        f.write(md + f"\n- 코어 · 캐비티 STEP: {os.path.basename(out['cavity'])}, {os.path.basename(out['core'])} (수축 {pct:g}% 반영, 파팅 높이 {sp['parting_z']:.2f} — 빼는 방향 기준)\n")
    out["report"] = rp
    return out


# ── 패널 ──
class MoldPanel(QWidget):
    colorsReady = Signal(object)   # {면 번호: (r, g, b)}
    faceClicked = Signal(int)
    cleared = Signal()

    def __init__(self, parent=None, get_shape=None):
        super().__init__(parent)
        self.get_shape = get_shape or (lambda: (None, None))
        self.fa = self.uc = None; self.rgb = {}
        lay = QVBoxLayout(self)
        t = QLabel("금형 점검 (0.7)"); t.setStyleSheet("font-weight:bold;color:#1f6e38;font-size:13px"); lay.addWidget(t)

        form = QFormLayout()
        self.pull = QComboBox()
        for name, v in PULLS:
            self.pull.addItem(name, v)
        form.addRow("빼는 방향", self.pull)
        self.min_draft = QDoubleSpinBox(); self.min_draft.setRange(0.1, 10.0); self.min_draft.setSingleStep(0.5); self.min_draft.setValue(1.0); self.min_draft.setSuffix(" °")
        form.addRow("최소 구배", self.min_draft)
        self.material = QComboBox()
        import hutia_mold as HM
        for k, v in HM.SHRINK.items():
            self.material.addItem(f"{k}  ({v:g}%)", k)
        form.addRow("재질", self.material)
        self.shrink = QDoubleSpinBox(); self.shrink.setRange(0.0, 5.0); self.shrink.setDecimals(2); self.shrink.setSingleStep(0.1); self.shrink.setSuffix(" %")
        form.addRow("수축률", self.shrink)
        lay.addLayout(form)
        self.material.currentIndexChanged.connect(self._mat_changed); self._mat_changed()

        row = QHBoxLayout()
        self.b_run = QPushButton("구배 분석 · 색 칠하기"); self.b_run.clicked.connect(self.run); row.addWidget(self.b_run)
        self.b_clear = QPushButton("색 지우기"); self.b_clear.clicked.connect(self.clear); row.addWidget(self.b_clear)
        lay.addLayout(row)

        leg = QGroupBox("색"); ll = QVBoxLayout(leg); ll.setSpacing(1)
        for k, text in LEGEND:
            r, g, b = COLORS[k]
            l = QLabel(f"<span style='background:rgb({int(r*255)},{int(g*255)},{int(b*255)})'>&nbsp;&nbsp;&nbsp;&nbsp;</span>&nbsp; {text}")
            ll.addWidget(l)
        lay.addWidget(leg)

        self.summary = QLabel("부품을 고르고 [구배 분석]을 누르세요"); self.summary.setWordWrap(True); self.summary.setTextFormat(Qt.RichText); self.summary.setMinimumHeight(78); self.summary.setAlignment(Qt.AlignTop | Qt.AlignLeft); self.summary.setStyleSheet("color:#333")
        lay.addWidget(self.summary)
        lay.addWidget(QLabel("문제 목록 (누르면 그 면을 고릅니다)"))
        self.list = QListWidget(); self.list.itemClicked.connect(lambda it: self.faceClicked.emit(int(it.data(Qt.UserRole))))
        lay.addWidget(self.list, 1)

        self.b_export = QPushButton("코어 · 캐비티 STEP 내보내기 …"); self.b_export.clicked.connect(self.export)
        self.b_export.setStyleSheet("font-weight:bold"); lay.addWidget(self.b_export)
        self.setMinimumWidth(300)

    def _mat_changed(self):
        import hutia_mold as HM
        self.shrink.setValue(HM.SHRINK.get(self.material.currentData(), 1.0))

    def settings(self):
        return {"pull": tuple(self.pull.currentData()), "min_draft": self.min_draft.value(),
                "material": self.material.currentData(), "pct": self.shrink.value()}

    def _shape(self):
        name, shape = self.get_shape()
        if shape is None:
            QMessageBox.information(self, "휴티아", "금형 점검할 부품을 먼저 고르세요")
        return name, shape

    def run(self):
        import hutia_mold as HM
        name, shape = self._shape()
        if shape is None:
            return
        s = self.settings()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.fa = HM.draft_analysis(shape, s["pull"], s["min_draft"])
            self.uc = HM.undercuts(shape, s["pull"], min_draft=s["min_draft"])
        except Exception as e:
            QMessageBox.warning(self, "휴티아", f"분석하지 못했습니다: {e}"); return
        finally:
            QApplication.restoreOverrideCursor()
        self.rgb = face_rgb(self.fa, self.uc)
        cls = face_class(self.fa, self.uc)
        area = lambda *ks: sum(f["area"] for f in self.fa if cls[f["i"]] in ks)
        iss = issues(self.fa, self.uc, s["min_draft"])
        self.summary.setText(f"<b>{name or '부품'}</b> · 면 {len(self.fa)}개<br>"
                             f"캐비티 {area('cavity', 'cavity_flat'):.0f}㎟ · 코어 {area('core', 'core_flat'):.0f}㎟<br>"
                             f"구배 부족 {sum(c == 'straight' for c in cls.values())} · 파팅 걸침 {sum(c == 'mixed' for c in cls.values())} · 언더컷 {len(self.uc)}"
                             + ("<br><span style='color:#1f6e38'>문제 없음</span>" if not iss else ""))
        self.list.clear()
        for i, text in iss:
            it = QListWidgetItem(text); it.setData(Qt.UserRole, i)
            r, g, b = COLORS["straight" if text.startswith("구배") else "undercut"]
            it.setBackground(QColor(int(r * 255), int(g * 255), int(b * 255), 60)); self.list.addItem(it)
        self.colorsReady.emit(self.rgb)

    def clear(self):
        self.fa = self.uc = None; self.rgb = {}; self.list.clear()
        self.summary.setText("색을 지웠습니다"); self.cleared.emit()

    def export(self, folder=None):
        name, shape = self._shape()
        if shape is None:
            return None
        if not folder:
            folder = QFileDialog.getExistingDirectory(self, "코어 · 캐비티 STEP 을 저장할 폴더")
            if not folder:
                return None
        s = self.settings()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            r = export_mold(shape, folder, name or "part", s["pull"], s["material"], s["pct"], s["min_draft"])
        except Exception as e:
            QMessageBox.warning(self, "휴티아", f"내보내지 못했습니다: {e}"); return None
        finally:
            QApplication.restoreOverrideCursor()
        self.summary.setText(self.summary.text() + f"<br>내보냄: {os.path.basename(r['cavity'])} · {os.path.basename(r['core'])} · 점검 보고서 (수축 {r['pct']:g}%)")
        return r
