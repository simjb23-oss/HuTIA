# 휴티아 — 원액기 부품 3D 설계 (카티아식 화면)
# 가운데 3D 화면 · 왼쪽 스펙 트리 · 위 작업대 탭 · 오른쪽 속성 창 · 아래 상태 줄
# 원칙: 네트워크 코드 없음 · 모든 계산은 이 PC 안에서.
import sys, os, copy, json, math

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QTreeWidget, QTreeWidgetItem,
    QTabWidget, QToolBar, QLabel, QFormLayout, QDoubleSpinBox, QComboBox, QLineEdit, QPushButton,
    QDockWidget, QMessageBox, QFileDialog, QDialog, QDialogButtonBox, QMenu, QInputDialog, QCheckBox,
    QToolButton, QSizePolicy
)
from PySide6.QtGui import QAction, QIcon, QPixmap, QPainter, QColor, QFont, QKeySequence, QImage
from PySide6.QtCore import Qt, QSettings, QSize

import vtk
from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor
import cadquery as cq

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_model as M
import hutia_engine as E

VERSION = "0.4"
GREEN, GREEN_D, GREEN_L = "#2e9b4f", "#1f6e38", "#e8f5ec"

# ───────── 한 · 영 · 中 ─────────
TR = {
    "title": ("휴티아 — 원액기 부품 3D 설계", "HuTIA — 3D Part Design", "HuTIA — 三维零件设计"),
    "wb_sketch": ("스케치", "Sketch", "草图"), "wb_part": ("부품 설계", "Part Design", "零件设计"),
    "wb_asm": ("조립", "Assembly", "装配"), "wb_draw": ("도면", "Drawing", "工程图"), "wb_render": ("렌더", "Render", "渲染"),
    "tree": ("스펙 트리", "Specification Tree", "特征树"), "prop": ("속성", "Properties", "属性"),
    "apply": ("적용(다시 만들기)", "Apply (rebuild)", "应用(重建)"),
    "file": ("파일", "File", "文件"), "edit": ("편집", "Edit", "编辑"), "view": ("보기", "View", "视图"), "lang": ("언어", "Language", "语言"),
    "new": ("새로 만들기", "New", "新建"), "open": ("열기(.hutia)", "Open (.hutia)", "打开(.hutia)"),
    "save": ("저장(.hutia)", "Save (.hutia)", "保存(.hutia)"), "export": ("내보내기(STEP·IGES·STL)", "Export (STEP/IGES/STL)", "导出(STEP/IGES/STL)"),
    "undo": ("되돌리기", "Undo", "撤销"), "redo": ("다시 하기", "Redo", "重做"),
    "front": ("정면", "Front", "前视"), "top": ("윗면", "Top", "俯视"), "side": ("옆면", "Right", "右视"), "iso": ("등각", "Iso", "等轴"),
    "fit": ("화면 맞춤", "Fit all", "全部显示"), "edges": ("모서리 보기", "Show edges", "显示边线"),
    "sel_face": ("면 고르기", "Pick face", "选面"), "sel_edge": ("모서리 고르기", "Pick edge", "选边"), "sel_vert": ("꼭짓점 고르기", "Pick vertex", "选顶点"),
    "ready": ("준비됨", "Ready", "就绪"), "units": ("단위 mm", "Units mm", "单位 mm"),
    "rect": ("사각 돌출", "Rect pad", "矩形拉伸"), "circle": ("원 돌출", "Circle pad", "圆拉伸"), "poly": ("그려서 돌출", "Draw & pad", "绘制拉伸"),
    "revolve": ("회전", "Revolve", "旋转"), "screw": ("스크류 나선", "Screw helix", "螺旋"), "hole": ("구멍", "Hole", "孔"),
    "pattern": ("구멍 패턴", "Hole pattern", "孔阵列"), "fillet": ("필렛", "Fillet", "圆角"), "shell": ("속 비우기", "Shell", "抽壳"),
    "boss": ("보스", "Boss", "凸台"), "rib": ("리브", "Rib", "筋"),
    "add_part": ("새 부품", "New part", "新零件"), "import_step": ("STEP 부품 넣기", "Insert STEP", "插入STEP"),
    "coax": ("같은 축", "Coaxial", "同轴"), "stack": ("맞붙이기(위에)", "Contact (on top)", "贴合(上方)"),
    "offset": ("거리", "Offset", "距离"), "interf": ("간섭 검사", "Clash check", "干涉检查"), "section": ("단면", "Section", "剖面"),
    "draw_pdf": ("3면도 PDF", "3-view PDF", "三视图 PDF"), "draw_dxf": ("3면도 DXF", "3-view DXF", "三视图 DXF"),
    "render_png": ("렌더 PNG", "Render PNG", "渲染 PNG"), "demo": ("예제: 스크류+드럼", "Demo: screw+drum", "示例: 螺杆+滤筒"),
    "hide": ("숨기기/보이기", "Hide/Show", "隐藏/显示"), "delete": ("지우기", "Delete", "删除"), "suppress": ("끄기/켜기", "Deactivate/Activate", "停用/激活"),
    "material": ("재질", "Material", "材料"), "color": ("색", "Color", "颜色"), "op": ("합치는 방법", "Operation", "布尔运算"),
}
LANGS = ["ko", "en", "zh"]


class Hutia(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings("Hurom", "HuTIA")
        self.lang = self.settings.value("lang", "ko")
        self.doc = M.new_doc()
        self.cur_part = 0
        self.sel_feature = None          # (부품 번호, 작업 id) 또는 (부품 번호, None)
        self.undo_stack, self.redo_stack = [], []
        self.built = []                  # 부품마다 (입체, 오류, 도구)
        self.pick_mode = "face"
        self.show_edges = True
        self.path = None

        self.resize(1440, 900)
        self._build_vtk()
        self._build_docks()
        self._build_menu_and_tabs()
        self.statusBar().setStyleSheet(f"background:{GREEN_L};")
        self.st_units = QLabel(); self.st_xyz = QLabel("X — Y — Z —"); self.st_sel = QLabel("")
        for w in (self.st_sel, self.st_xyz, self.st_units):
            self.statusBar().addPermanentWidget(w)
        self.retranslate()
        self.rebuild_all()
        self.show_props(None)

    def t(self, k):
        return TR.get(k, (k, k, k))[LANGS.index(self.lang)]

    # ───────── 3D 화면 ─────────
    def _build_vtk(self):
        self.vtkw = QVTKRenderWindowInteractor(self)
        self.setCentralWidget(self.vtkw)
        self.ren = vtk.vtkRenderer()
        self.ren.SetBackground(0.86, 0.90, 0.93); self.ren.SetBackground2(1, 1, 1); self.ren.GradientBackgroundOn()
        self.rw = self.vtkw.GetRenderWindow(); self.rw.AddRenderer(self.ren); self.rw.SetMultiSamples(4)
        self.iren = self.rw.GetInteractor()
        self.iren.SetInteractorStyle(vtk.vtkInteractorStyleTrackballCamera())
        # 왼쪽 아래 축 표시(카티아의 나침반 대신)
        axes = vtk.vtkAxesActor()
        self.marker = vtk.vtkOrientationMarkerWidget(); self.marker.SetOrientationMarker(axes)
        self.marker.SetInteractor(self.iren); self.marker.SetViewport(0, 0, 0.12, 0.18); self.marker.EnabledOn(); self.marker.InteractiveOff()
        self.picker = vtk.vtkCellPicker(); self.picker.SetTolerance(0.004)
        self._press = None
        self.iren.AddObserver("LeftButtonPressEvent", self._on_press, 1.0)
        self.iren.AddObserver("LeftButtonReleaseEvent", self._on_release, 1.0)
        self.iren.AddObserver("MouseMoveEvent", self._on_move, 1.0)
        self.actors, self.hl_actor = [], None
        self.pick_index = {}   # vtkActor -> (부품, 종류, 목록)

    def _on_press(self, obj, ev):
        self._press = obj.GetEventPosition()

    def _on_release(self, obj, ev):
        pos = obj.GetEventPosition()
        if self._press and abs(pos[0] - self._press[0]) + abs(pos[1] - self._press[1]) < 4:
            self.pick(*pos)
        self._press = None

    def _on_move(self, obj, ev):
        x, y = obj.GetEventPosition()
        if self.picker.Pick(x, y, 0, self.ren):
            p = self.picker.GetPickPosition()
            self.st_xyz.setText(f"X {p[0]:.2f}  Y {p[1]:.2f}  Z {p[2]:.2f}")

    def _poly_faces(self, solid):
        """면마다 삼각형을 만들고 cell 에 면 번호를 붙인다(고르기용)."""
        pts, polys, fid = vtk.vtkPoints(), vtk.vtkCellArray(), vtk.vtkIntArray()
        fid.SetName("face")
        faces = solid.val().Faces()
        for i, f in enumerate(faces):
            vs, ts = f.tessellate(0.05, 0.2)
            base = pts.GetNumberOfPoints()
            for v in vs:
                pts.InsertNextPoint(v.x, v.y, v.z)
            for a, b, c in ts:
                polys.InsertNextCell(3); polys.InsertCellPoint(base + a); polys.InsertCellPoint(base + b); polys.InsertCellPoint(base + c)
                fid.InsertNextValue(i)
        pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetPolys(polys); pd.GetCellData().AddArray(fid)
        n = vtk.vtkPolyDataNormals(); n.SetInputData(pd); n.SplittingOff(); n.ConsistencyOn(); n.Update()
        return n.GetOutput(), faces

    def _poly_edges(self, solid):
        pts, lines, eid = vtk.vtkPoints(), vtk.vtkCellArray(), vtk.vtkIntArray()
        edges = solid.val().Edges()
        for i, e in enumerate(edges):
            n = 1 if e.geomType() == "LINE" else 24
            ids = []
            for k in range(n + 1):
                p = e.positionAt(k / n); ids.append(pts.InsertNextPoint(p.x, p.y, p.z))
            lines.InsertNextCell(len(ids))
            for q in ids:
                lines.InsertCellPoint(q)
            eid.InsertNextValue(i)
        pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetLines(lines)
        return pd, edges

    def _poly_verts(self, solid):
        pts, verts = vtk.vtkPoints(), vtk.vtkCellArray()
        vs = solid.val().Vertices()
        for v in vs:
            verts.InsertNextCell(1); verts.InsertCellPoint(pts.InsertNextPoint(v.X, v.Y, v.Z))
        pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetVerts(verts)
        return pd, vs

    def _actor(self, pd, color, opacity=1.0, line=False, point=False):
        m = vtk.vtkPolyDataMapper(); m.SetInputData(pd); m.ScalarVisibilityOff()
        if not line and not point:
            m.SetResolveCoincidentTopologyToPolygonOffset()
        a = vtk.vtkActor(); a.SetMapper(m)
        pr = a.GetProperty(); pr.SetColor(*color); pr.SetOpacity(opacity)
        if line:
            pr.SetLineWidth(1.4); pr.LightingOff()
        elif point:
            pr.SetPointSize(7); pr.RenderPointsAsSpheresOn()
        else:
            pr.SetInterpolationToPhong(); pr.SetSpecular(0.35); pr.SetSpecularPower(40); pr.SetAmbient(0.25); pr.SetDiffuse(0.8)
        return a

    def refresh_view(self, reset=False):
        for a in self.actors:
            self.ren.RemoveActor(a)
        self.actors, self.pick_index = [], {}
        self._clear_highlight()
        for pi, part in enumerate(self.doc["parts"]):
            solid = self.built[pi][0] if pi < len(self.built) else None
            if solid is None or part.get("hidden"):
                continue
            s = M.placed(part, solid)
            col = part.get("color") or E.PRESETS.get(part.get("material"), E.PRESETS["스테인리스"])[0]
            pd, faces = self._poly_faces(s)
            fa = self._actor(pd, col, 0.35 if part.get("material", "").startswith("투명") else 1.0)
            self.ren.AddActor(fa); self.actors.append(fa); self.pick_index[fa] = (pi, "face", faces, pd)
            if self.show_edges:
                ed, edges = self._poly_edges(s)
                ea = self._actor(ed, (0.12, 0.16, 0.2), line=True)
                self.ren.AddActor(ea); self.actors.append(ea); self.pick_index[ea] = (pi, "edge", edges, ed)
            if self.pick_mode == "vertex":
                vd, vs = self._poly_verts(s)
                va = self._actor(vd, (0.1, 0.1, 0.1), point=True)
                self.ren.AddActor(va); self.actors.append(va); self.pick_index[va] = (pi, "vertex", vs, vd)
        if reset:
            self.view_iso()
        self.rw.Render()

    def _clear_highlight(self):
        if self.hl_actor is not None:
            self.ren.RemoveActor(self.hl_actor); self.hl_actor = None

    def _highlight_shape(self, shape, kind="face"):
        """고른 면 · 모서리 · 꼭짓점 · 작업 도구 입체를 주황색으로 강조."""
        self._clear_highlight()
        orange = (1.0, 0.55, 0.0)
        if kind == "solid":
            pd, _ = self._poly_faces(shape)
            self.hl_actor = self._actor(pd, orange, 0.45)
        elif kind == "face":
            vs, ts = shape.tessellate(0.05, 0.2)
            pts, polys = vtk.vtkPoints(), vtk.vtkCellArray()
            for v in vs:
                pts.InsertNextPoint(v.x, v.y, v.z)
            for a, b, c in ts:
                polys.InsertNextCell(3); polys.InsertCellPoint(a); polys.InsertCellPoint(b); polys.InsertCellPoint(c)
            pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetPolys(polys)
            self.hl_actor = self._actor(pd, orange)
            self.hl_actor.GetMapper().SetRelativeCoincidentTopologyPolygonOffsetParameters(-2, -2)
        elif kind == "edge":
            pd, _ = self._poly_edges(cq.Workplane(obj=shape))
            self.hl_actor = self._actor(pd, orange, line=True); self.hl_actor.GetProperty().SetLineWidth(4)
        else:
            pts, verts = vtk.vtkPoints(), vtk.vtkCellArray()
            verts.InsertNextCell(1); verts.InsertCellPoint(pts.InsertNextPoint(shape.X, shape.Y, shape.Z))
            pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetVerts(verts)
            self.hl_actor = self._actor(pd, orange, point=True); self.hl_actor.GetProperty().SetPointSize(12)
        self.ren.AddActor(self.hl_actor); self.rw.Render()

    def pick(self, x, y):
        self.picker.InitializePickList()
        want = {"face": "face", "edge": "edge", "vertex": "vertex"}[self.pick_mode]
        for a, info in self.pick_index.items():
            if info[1] == want:
                self.picker.AddPickList(a)
        self.picker.PickFromListOn()
        if not self.picker.Pick(x, y, 0, self.ren):
            self._clear_highlight(); self.st_sel.setText(""); self.rw.Render(); return
        a = self.picker.GetActor(); info = self.pick_index.get(a)
        if not info:
            return
        pi, kind, items, pd = info
        cid = self.picker.GetCellId()
        if kind == "face":
            idx = pd.GetCellData().GetArray("face").GetValue(cid)
            f = items[idx]
            self._highlight_shape(f, "face")
            self.st_sel.setText(f"{self.doc['parts'][pi]['name']} · 면 {idx + 1} ({f.geomType()}) · 넓이 {f.Area():.1f} mm²")
        elif kind == "edge":
            e = items[cid]
            self._highlight_shape(e, "edge")
            self.st_sel.setText(f"{self.doc['parts'][pi]['name']} · 모서리 {cid + 1} ({e.geomType()}) · 길이 {e.Length():.2f} mm")
        else:
            v = items[cid]
            self._highlight_shape(v, "vertex")
            self.st_sel.setText(f"{self.doc['parts'][pi]['name']} · 꼭짓점 ({v.X:.2f}, {v.Y:.2f}, {v.Z:.2f})")
        self.cur_part = pi

    def _cam(self, pos, up):
        c = self.ren.GetActiveCamera()
        c.SetFocalPoint(0, 0, 0); c.SetPosition(*pos); c.SetViewUp(*up)
        self.ren.ResetCamera(); self.rw.Render()

    def view_front(self): self._cam((0, -1, 0), (0, 0, 1))
    def view_top(self): self._cam((0, 0, 1), (0, 1, 0))
    def view_side(self): self._cam((1, 0, 0), (0, 0, 1))
    def view_iso(self): self._cam((1, -1, 0.8), (0, 0, 1))
    def view_fit(self): self.ren.ResetCamera(); self.rw.Render()

    def set_pick(self, mode):
        self.pick_mode = mode
        self.refresh_view()

    # ───────── 왼쪽 트리 · 오른쪽 속성 ─────────
    def _build_docks(self):
        self.tree = QTreeWidget(); self.tree.setHeaderHidden(True)
        self.tree.itemClicked.connect(self.on_tree_click)
        self.tree.itemDoubleClicked.connect(self.on_tree_double)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.on_tree_menu)
        self.dock_tree = QDockWidget(); self.dock_tree.setWidget(self.tree)
        self.addDockWidget(Qt.LeftDockWidgetArea, self.dock_tree)

        self.prop_w = QWidget(); self.prop_lay = QVBoxLayout(self.prop_w)
        self.prop_form_holder = QWidget(); self.prop_lay.addWidget(self.prop_form_holder); self.prop_lay.addStretch()
        self.dock_prop = QDockWidget(); self.dock_prop.setWidget(self.prop_w)
        self.addDockWidget(Qt.RightDockWidgetArea, self.dock_prop)
        self.resizeDocks([self.dock_tree, self.dock_prop], [260, 280], Qt.Horizontal)

    def fill_tree(self):
        self.tree.clear()
        root = QTreeWidgetItem([("조립" if len(self.doc["parts"]) > 1 else "제품") + (f" — {os.path.basename(self.path)}" if self.path else "")])
        root.setData(0, Qt.UserRole, ("doc", None, None))
        self.tree.addTopLevelItem(root)
        for pi, part in enumerate(self.doc["parts"]):
            errs = self.built[pi][1] if pi < len(self.built) else {}
            pit = QTreeWidgetItem([("◌ " if part.get("hidden") else "") + part["name"]])
            pit.setData(0, Qt.UserRole, ("part", pi, None))
            f = pit.font(0); f.setBold(True); pit.setFont(0, f)
            root.addChild(pit)
            for feat in part["features"]:
                txt = feat["name"]
                if M.FEATURES[feat["type"]][2] and feat is not part["features"][0]:
                    txt += f"  [{M.OP_NAMES.get(feat.get('op', 'union'))}]"
                if feat.get("suppressed"):
                    txt = "⊘ " + txt
                it = QTreeWidgetItem([txt])
                it.setData(0, Qt.UserRole, ("feat", pi, feat["id"]))
                if feat["id"] in errs:
                    it.setForeground(0, QColor("#c62828")); it.setToolTip(0, "오류: " + errs[feat["id"]])
                elif feat.get("suppressed"):
                    it.setForeground(0, QColor("#888"))
                pit.addChild(it)
        self.tree.expandAll()

    def _feat(self, pi, fid):
        for f in self.doc["parts"][pi]["features"]:
            if f["id"] == fid:
                return f

    def on_tree_click(self, item):
        kind, pi, fid = item.data(0, Qt.UserRole)
        if kind == "doc":
            self._clear_highlight(); self.rw.Render(); self.show_props(None); return
        self.cur_part = pi
        self.sel_feature = (pi, fid)
        part = self.doc["parts"][pi]
        if kind == "feat":
            tools = self.built[pi][2]
            if fid in tools:
                self._highlight_shape(M.placed(part, tools[fid]), "solid")
            else:  # 구멍 · 필렛처럼 도구 입체가 없는 작업은 그 작업까지 만든 모양을 강조
                s, _, _ = M.rebuild(part, upto=fid)
                if s is not None:
                    self._highlight_shape(M.placed(part, s), "solid")
            err = self.built[pi][1].get(fid)
            self.st_sel.setText(f"{part['name']} · {self._feat(pi, fid)['name']}" + (f" · 오류: {err}" if err else ""))
        else:
            if self.built[pi][0] is not None:
                self._highlight_shape(M.placed(part, self.built[pi][0]), "solid")
            self.st_sel.setText(part["name"])
        self.show_props((kind, pi, fid))

    def on_tree_double(self, item):
        self.on_tree_click(item)
        self.dock_prop.raise_(); self.dock_prop.show()
        first = self.prop_form_holder.findChild(QDoubleSpinBox)
        if first:
            first.setFocus(); first.selectAll()

    def on_tree_menu(self, pos):
        item = self.tree.itemAt(pos)
        if not item:
            return
        kind, pi, fid = item.data(0, Qt.UserRole)
        if kind == "doc":
            return
        m = QMenu(self)
        a_hide = m.addAction(self.t("hide")) if kind == "part" else None
        a_sup = m.addAction(self.t("suppress")) if kind == "feat" else None
        a_del = m.addAction(self.t("delete"))
        a_ren = m.addAction("이름 바꾸기")
        act = m.exec(self.tree.viewport().mapToGlobal(pos))
        if act is None:
            return
        self.push_undo()
        part = self.doc["parts"][pi]
        if act == a_hide:
            part["hidden"] = not part.get("hidden")
        elif act == a_sup:
            f = self._feat(pi, fid); f["suppressed"] = not f.get("suppressed")
        elif act == a_del:
            if kind == "feat":
                part["features"] = [f for f in part["features"] if f["id"] != fid]
            elif len(self.doc["parts"]) > 1:
                del self.doc["parts"][pi]; self.cur_part = 0
        elif act == a_ren:
            obj = self._feat(pi, fid) if kind == "feat" else part
            name, ok = QInputDialog.getText(self, "이름 바꾸기", "새 이름", text=obj["name"])
            if ok and name:
                obj["name"] = name
        self.rebuild_all()

    def show_props(self, sel):
        old = self.prop_form_holder
        self.prop_form_holder = QWidget()
        self.prop_lay.removeWidget(old); old.hide(); old.setParent(None); old.deleteLater()
        self.prop_lay.insertWidget(0, self.prop_form_holder)
        form = QFormLayout(self.prop_form_holder)
        if not sel:
            form.addRow(QLabel("트리에서 작업이나 부품을 고르세요.\n두 번 누르면 치수를 바로 고칩니다."))
            return
        kind, pi, fid = sel
        part = self.doc["parts"][pi]
        edits = {}
        if kind == "feat":
            f = self._feat(pi, fid)
            form.addRow(QLabel(f"<b>{f['name']}</b>"))
            for k, v in f["params"].items():
                if isinstance(v, bool):
                    continue
                if isinstance(v, (int, float)):
                    sb = QDoubleSpinBox(); sb.setRange(-10000, 10000); sb.setDecimals(2); sb.setValue(float(v))
                    sb.setSuffix("°" if k in ("angle", "draft", "start") else ("" if k == "n" else " mm"))
                    form.addRow(PNAMES.get(k, k), sb); edits[k] = sb
                elif k == "profile":
                    cb = QComboBox(); cb.addItems(["rect", "circle", "poly"]); cb.setCurrentText(v); form.addRow("모양", cb); edits[k] = cb
                else:
                    le = QLineEdit(json.dumps(v, ensure_ascii=False)); form.addRow(PNAMES.get(k, k), le); edits[k] = le
            if M.FEATURES[f["type"]][2] and f is not part["features"][0]:
                cb = QComboBox(); [cb.addItem(M.OP_NAMES[o], o) for o in M.OPS]; cb.setCurrentIndex(M.OPS.index(f.get("op", "union")))
                form.addRow(self.t("op"), cb); edits["__op"] = cb
        else:
            form.addRow(QLabel(f"<b>{part['name']}</b>"))
            cb = QComboBox(); cb.addItems(list(E.PRESETS.keys())); cb.setCurrentText(part.get("material", "스테인리스"))
            form.addRow(self.t("material"), cb); edits["__mat"] = cb
            colb = QPushButton("기본(재질색)" if not part.get("color") else "■"); edits["__colbtn"] = colb
            form.addRow(self.t("color"), colb)
            colb.clicked.connect(lambda: self._pick_color(pi))
            for k in ("x", "y", "z", "rz"):
                sb = QDoubleSpinBox(); sb.setRange(-10000, 10000); sb.setDecimals(2); sb.setValue(part["placement"][k])
                sb.setSuffix("°" if k == "rz" else " mm"); form.addRow({"x": "위치 X", "y": "위치 Y", "z": "위치 Z", "rz": "Z축 회전"}[k], sb); edits["__pl_" + k] = sb
            if self.built[pi][0] is not None:
                s = self.built[pi][0].val(); bb = s.BoundingBox()
                form.addRow("부피", QLabel(f"{s.Volume():,.0f} mm³"))
                form.addRow("크기", QLabel(f"{bb.xlen:.1f} × {bb.ylen:.1f} × {bb.zlen:.1f} mm"))
        btn = QPushButton(self.t("apply")); btn.setStyleSheet(f"background:{GREEN};color:white;padding:6px;font-weight:bold;")
        btn.clicked.connect(lambda: self.apply_props(sel, edits))
        form.addRow(btn)

    def _pick_color(self, pi):
        from PySide6.QtWidgets import QColorDialog
        c = QColorDialog.getColor(parent=self)
        if c.isValid():
            self.push_undo()
            self.doc["parts"][pi]["color"] = [c.redF(), c.greenF(), c.blueF()]
            self.rebuild_all()

    def apply_props(self, sel, edits):
        kind, pi, fid = sel
        self.push_undo()
        part = self.doc["parts"][pi]
        try:
            if kind == "feat":
                f = self._feat(pi, fid)
                for k, w in edits.items():
                    if k == "__op":
                        f["op"] = w.currentData()
                    elif isinstance(w, QDoubleSpinBox):
                        f["params"][k] = w.value()
                    elif isinstance(w, QComboBox):
                        f["params"][k] = w.currentText()
                    else:
                        f["params"][k] = json.loads(w.text())
            else:
                part["material"] = edits["__mat"].currentText()
                for k in ("x", "y", "z", "rz"):
                    part["placement"][k] = edits["__pl_" + k].value()
        except Exception as e:
            QMessageBox.warning(self, "휴티아", f"값을 읽지 못했습니다: {e}"); return
        self.rebuild_all()
        self.show_props(sel)

    # ───────── 다시 만들기 · 되돌리기 ─────────
    def push_undo(self):
        self.undo_stack.append(copy.deepcopy(self.doc)); self.redo_stack.clear()
        if len(self.undo_stack) > 100:
            self.undo_stack.pop(0)

    def undo(self):
        if self.undo_stack:
            self.redo_stack.append(copy.deepcopy(self.doc)); self.doc = self.undo_stack.pop(); self.rebuild_all()

    def redo(self):
        if self.redo_stack:
            self.undo_stack.append(copy.deepcopy(self.doc)); self.doc = self.redo_stack.pop(); self.rebuild_all()

    def rebuild_all(self, reset=False):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            first = not any(b[0] is not None for b in self.built)
            self.built = [M.rebuild(p) for p in self.doc["parts"]]
            self.cur_part = min(self.cur_part, len(self.doc["parts"]) - 1)
            nerr = sum(len(b[1]) for b in self.built)
            self.fill_tree()
            self.refresh_view(reset=reset or first)
            msg = self.t("ready") if not nerr else f"⚠ 오류 {nerr}개 — 트리의 빨간 작업에 마우스를 올려 보세요"
            self.statusBar().showMessage(msg)
            self.statusBar().setStyleSheet(f"background:{'#fdecea' if nerr else GREEN_L};")
        finally:
            QApplication.restoreOverrideCursor()

    # ───────── 메뉴 · 작업대 탭 ─────────
    def _icon(self, text, color=GREEN):
        pm = QPixmap(32, 32); pm.fill(Qt.transparent)
        p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(color)); p.setPen(Qt.NoPen); p.drawRoundedRect(1, 1, 30, 30, 7, 7)
        p.setPen(QColor("white")); p.setFont(QFont("Segoe UI Symbol", 15, QFont.Bold))
        p.drawText(pm.rect(), Qt.AlignCenter, text); p.end()
        return QIcon(pm)

    def _build_menu_and_tabs(self):
        self.menus = {}
        mb = self.menuBar()
        for k in ("file", "edit", "view", "lang"):
            self.menus[k] = mb.addMenu("")
        self.acts = {}

        def A(key, fn, menu=None, sc=None):
            a = QAction(self); a.triggered.connect(fn); self.acts[key] = a
            if sc: a.setShortcut(QKeySequence(sc))
            if menu: self.menus[menu].addAction(a)
            return a
        A("new", self.file_new, "file", "Ctrl+N"); A("open", self.file_open, "file", "Ctrl+O"); A("save", self.file_save, "file", "Ctrl+S")
        A("export", self.file_export, "file", "Ctrl+E"); A("demo", self.load_demo, "file")
        A("undo", self.undo, "edit", "Ctrl+Z"); A("redo", self.redo, "edit", "Ctrl+Y")
        for k, fn in (("front", self.view_front), ("top", self.view_top), ("side", self.view_side), ("iso", self.view_iso), ("fit", self.view_fit)):
            A(k, fn, "view")
        e = A("edges", self.toggle_edges, "view"); e.setCheckable(True); e.setChecked(True)
        for code, label in (("ko", "한국어"), ("en", "English"), ("zh", "中文")):
            a = QAction(label, self); a.triggered.connect(lambda _=False, c=code: self.set_lang(c)); self.menus["lang"].addAction(a)

        # 작업대 탭(카티아 workbench) — 탭마다 도구 줄이 바뀐다
        self.tabs = QTabWidget(); self.tabs.setDocumentMode(True); self.tabs.setMaximumHeight(92)
        wbs = {
            "wb_sketch": [("rect", "▭", lambda: self.add_feature("pad", profile="rect")), ("circle", "◯", lambda: self.add_feature("pad", profile="circle")),
                          ("poly", "✎", self.draw_and_pad), ("revolve", "↻", lambda: self.add_feature("revolve"))],
            "wb_part": [("rect", "▭", lambda: self.add_feature("pad", profile="rect")), ("revolve", "↻", lambda: self.add_feature("revolve")),
                        ("screw", "⌇", lambda: self.add_feature("screw")), ("hole", "◎", lambda: self.add_feature("hole")),
                        ("pattern", "⁘", lambda: self.add_feature("pattern")), ("fillet", "◜", lambda: self.add_feature("fillet")),
                        ("shell", "▢", lambda: self.add_feature("shell")), ("boss", "⊙", lambda: self.add_feature("boss")),
                        ("rib", "┃", lambda: self.add_feature("rib"))],
            "wb_asm": [("add_part", "+", self.add_part), ("import_step", "⇩", self.import_step), ("coax", "⊚", self.asm_coax),
                       ("stack", "⬒", self.asm_stack), ("offset", "↕", self.asm_offset), ("interf", "✕", self.asm_interf), ("section", "◧", self.section_view)],
            "wb_draw": [("draw_pdf", "P", lambda: self.drawing("pdf")), ("draw_dxf", "D", lambda: self.drawing("dxf"))],
            "wb_render": [("render_png", "★", self.render_png)],
        }
        self.wb_keys = list(wbs)
        self.tool_btns = []
        for wk, tools in wbs.items():
            page = QWidget(); hl = QHBoxLayout(page); hl.setContentsMargins(4, 2, 4, 2); hl.setSpacing(2)
            for key, glyph, fn in tools:
                b = QToolButton(); b.setIcon(self._icon(glyph)); b.setIconSize(QSize(30, 30))
                b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setAutoRaise(True); b.clicked.connect(fn); b.setMinimumWidth(74)
                hl.addWidget(b); self.tool_btns.append((b, key))
            hl.addStretch()
            # 보기 단추는 모든 탭 오른쪽에 같이
            for key, glyph, fn in (("front", "F", self.view_front), ("top", "T", self.view_top), ("side", "R", self.view_side), ("iso", "3D", self.view_iso),
                                   ("sel_face", "面", lambda: self.set_pick("face")), ("sel_edge", "╱", lambda: self.set_pick("edge")),
                                   ("sel_vert", "•", lambda: self.set_pick("vertex"))):
                b = QToolButton(); b.setIcon(self._icon(glyph, "#4a6572")); b.setIconSize(QSize(24, 24))
                b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setAutoRaise(True); b.clicked.connect(fn)
                hl.addWidget(b); self.tool_btns.append((b, key))
            self.tabs.addTab(page, "")
        self.tabs.setCurrentIndex(1)
        tb = QToolBar(); tb.setMovable(False); tb.addWidget(self.tabs); self.tabs.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.addToolBar(Qt.TopToolBarArea, tb)

    def retranslate(self):
        self.setWindowTitle(f"{self.t('title')} ({VERSION})")
        for k, m in self.menus.items():
            m.setTitle(self.t(k))
        for k, a in self.acts.items():
            a.setText(self.t(k))
        for i, k in enumerate(self.wb_keys):
            self.tabs.setTabText(i, self.t(k))
        for b, k in self.tool_btns:
            b.setText(self.t(k))
        self.dock_tree.setWindowTitle(self.t("tree")); self.dock_prop.setWindowTitle(self.t("prop"))
        self.st_units.setText(self.t("units"))

    def set_lang(self, code):
        self.lang = code; self.settings.setValue("lang", code); self.retranslate()

    def toggle_edges(self):
        self.show_edges = not self.show_edges; self.refresh_view()

    # ───────── 작업 추가 ─────────
    def add_feature(self, ftype, **over):
        part = self.doc["parts"][self.cur_part]
        if not M.FEATURES[ftype][2] and not part["features"]:
            QMessageBox.information(self, "휴티아", "먼저 돌출 · 회전 · 스크류로 입체를 만드세요."); return
        self.push_undo()
        if ftype == "pad" and over.get("profile") == "circle":
            over.setdefault("d", 40.0)
        f = M.new_feature(part, ftype, **over)
        if ftype == "pad" and part["features"][0] is not f and self.built[self.cur_part][0] is not None:
            f["params"]["z"] = self.built[self.cur_part][0].val().BoundingBox().zmax  # 윗면 위에 올림
        self.rebuild_all()
        self.sel_feature = (self.cur_part, f["id"])
        self.show_props(("feat", self.cur_part, f["id"]))
        self.statusBar().showMessage(f"{f['name']} 추가 — 오른쪽 속성 창에서 치수를 고치고 [적용]")

    def draw_and_pad(self):
        from hucad import SketchView  # 2D 스케치 판(기존)
        d = QDialog(self); d.setWindowTitle(self.t("poly")); d.resize(700, 560)
        lay = QVBoxLayout(d); st = self.statusBar()
        sv = SketchView(st); lay.addWidget(sv)
        lay.addWidget(QLabel("점을 눌러 도형을 그리고 더블클릭으로 닫은 뒤 [OK]"))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); lay.addWidget(bb)
        bb.accepted.connect(d.accept); bb.rejected.connect(d.reject)
        if d.exec() == QDialog.Accepted and len(sv.points_mm) >= 3:
            self.add_feature("pad", profile="poly", pts=[list(p) for p in sv.points_mm])

    # ───────── 조립 ─────────
    def add_part(self):
        self.push_undo()
        self.doc["parts"].append(M.new_part(f"부품.{len(self.doc['parts']) + 1}"))
        self.cur_part = len(self.doc["parts"]) - 1
        self.rebuild_all(); self.statusBar().showMessage("새 부품을 넣었습니다 — 부품 설계 탭에서 작업을 더하세요.")

    def import_step(self):
        path, _ = QFileDialog.getOpenFileName(self, self.t("import_step"), "", "STEP (*.step *.stp)")
        if not path: return
        QMessageBox.information(self, "휴티아", "STEP 부품은 기록 없이 모양만 들어옵니다(파라메트릭 아님).")
        self.push_undo()
        p = M.new_part(os.path.splitext(os.path.basename(path))[0])
        p["features"].append({"id": "f1", "type": "step", "name": "STEP 원본", "params": {"path": path}, "op": "union", "suppressed": False})
        self.doc["parts"].append(p); self.rebuild_all()

    def _two_parts(self, title):
        names = [p["name"] for p in self.doc["parts"]]
        if len(names) < 2:
            QMessageBox.information(self, "휴티아", "부품이 2개 이상 있어야 합니다."); return None
        a, ok = QInputDialog.getItem(self, title, "기준 부품(안 움직임)", names, 0, False)
        if not ok: return None
        b, ok = QInputDialog.getItem(self, title, "움직일 부품", names, 1, False)
        if not ok or a == b: return None
        return names.index(a), names.index(b)

    def _placed_solids(self):
        return [M.placed(p, b[0]) for p, b in zip(self.doc["parts"], self.built)]

    def asm_coax(self):
        ab = self._two_parts(self.t("coax"))
        if ab:
            self.push_undo(); M.constrain_coaxial(self.doc, *ab, self._placed_solids()); self.rebuild_all()

    def asm_stack(self):
        ab = self._two_parts(self.t("stack"))
        if ab:
            self.push_undo(); M.constrain_stack(self.doc, *ab, self._placed_solids()); self.rebuild_all()

    def asm_offset(self):
        ab = self._two_parts(self.t("offset"))
        if not ab: return
        g, ok = QInputDialog.getDouble(self, self.t("offset"), "윗면에서 띄울 거리(mm)", 5, -1000, 1000, 2)
        if ok:
            self.push_undo(); M.constrain_stack(self.doc, *ab, self._placed_solids(), g); self.rebuild_all()

    def asm_interf(self):
        rep = M.interference_report(self._placed_solids())
        names = [p["name"] for p in self.doc["parts"]]
        lines = [f"{names[i]} ↔ {names[j]}: " + ("겹침 없음" if v < 1e-3 else f"겹침 {v:,.1f} mm³ ⚠") for i, j, v in rep]
        QMessageBox.information(self, self.t("interf"), "\n".join(lines) or "부품이 2개 이상 있어야 합니다.")

    def section_view(self):
        y, ok = QInputDialog.getDouble(self, self.t("section"), "자르는 위치 Y(mm) — 다시 누르면 꺼짐", 0, -5000, 5000, 2)
        if not ok: return
        self._section = None if getattr(self, "_section", None) == y else y
        saved = self.built
        if self._section is not None:
            self.built = [((M.E.section_cut(M.placed(p, b[0]), "XZ", y).translate((-p["placement"]["x"], -p["placement"]["y"], -p["placement"]["z"]))
                            if b[0] is not None and not p["placement"].get("rz") else b[0]), b[1], b[2]) for p, b in zip(self.doc["parts"], saved)]
        self.refresh_view(); self.built = saved
        self.statusBar().showMessage("단면 보기" if self._section is not None else "단면 끔")

    # ───────── 도면 · 렌더 ─────────
    def _cur_solid(self):
        s = self.built[self.cur_part][0]
        if s is None:
            QMessageBox.information(self, "휴티아", "먼저 입체를 만드세요.")
        return s

    def drawing(self, kind):
        s = self._cur_solid()
        if s is None: return
        name = self.doc["parts"][self.cur_part]["name"]
        path, _ = QFileDialog.getSaveFileName(self, self.t("draw_" + kind), f"{name}.{kind}", f"{kind.upper()} (*.{kind})")
        if path:
            M.export_drawing(s, path, part_name=name); self.statusBar().showMessage(f"도면 저장: {path}")

    def render_png(self):
        s = self._cur_solid()
        if s is None: return
        path, _ = QFileDialog.getSaveFileName(self, self.t("render_png"), "render.png", "PNG (*.png)")
        if path:
            E.render_png(s, path, self.doc["parts"][self.cur_part].get("material", "스테인리스"))
            self.statusBar().showMessage(f"렌더 저장: {path}")

    # ───────── 파일 ─────────
    def file_new(self):
        self.push_undo(); self.doc = M.new_doc(); self.path = None; self.cur_part = 0; self.rebuild_all(reset=True)

    def file_open(self, path=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, self.t("open"), "", "휴티아 (*.hutia)")
        if not path: return
        try:
            doc = M.load(path)
        except Exception as e:
            QMessageBox.critical(self, "휴티아", str(e)); return
        self.push_undo(); self.doc = doc; self.path = path; self.cur_part = 0; self.rebuild_all(reset=True)

    def file_save(self):
        path = self.path
        if not path:
            path, _ = QFileDialog.getSaveFileName(self, self.t("save"), "part.hutia", "휴티아 (*.hutia)")
        if path:
            M.save(self.doc, path); self.path = path; self.fill_tree(); self.statusBar().showMessage(f"저장: {path}")

    def file_export(self):
        s = self._cur_solid()
        if s is None: return
        path, _ = QFileDialog.getSaveFileName(self, self.t("export"), self.doc["parts"][self.cur_part]["name"] + ".step",
                                              "STEP (*.step *.stp);;IGES (*.igs *.iges);;STL (*.stl)")
        if path:
            M.export(s, path); self.statusBar().showMessage(f"내보냄: {path}")

    def load_demo(self):
        self.push_undo()
        d = M.new_doc(); d["parts"] = [M.demo_drum(), M.demo_screw()]
        d["parts"][0]["material"] = "투명 트라이탄(연푸른)"
        self.doc = d; self.cur_part = 1
        self.built = [M.rebuild(p) for p in d["parts"]]
        M.constrain_coaxial(self.doc, 0, 1, self._placed_solids())
        self.doc["parts"][1]["placement"]["z"] = 3.0
        self.rebuild_all(reset=True)

    # ───────── 창 하나만 찍기(전체 화면 캡처 안 씀) ─────────
    def save_window_shot(self, path):
        pm = self.grab()  # 이 창만
        w2i = vtk.vtkWindowToImageFilter(); w2i.SetInput(self.rw); w2i.ReadFrontBufferOff(); w2i.Update()
        img = w2i.GetOutput(); w, h, _ = img.GetDimensions()
        from vtkmodules.util.numpy_support import vtk_to_numpy
        arr = vtk_to_numpy(img.GetPointData().GetScalars()).reshape(h, w, -1)[::-1].copy()
        qi = QImage(arr.data, w, h, arr.strides[0], QImage.Format_RGB888 if arr.shape[2] == 3 else QImage.Format_RGBA8888)
        p = QPainter(pm)
        tl = self.vtkw.mapTo(self, self.vtkw.rect().topLeft())
        p.drawImage(tl, qi.scaled(self.vtkw.width(), self.vtkw.height()))
        p.end()
        pm.save(path)
        return path


PNAMES = {"w": "가로", "h": "세로/높이", "d": "지름", "depth": "돌출 길이", "draft": "구배 각", "x": "X", "y": "Y", "z": "Z(시작 높이)",
          "pts": "점 목록", "angle": "각도", "outer_r": "날 바깥 반지름", "core_r": "축 반지름", "pitch": "피치", "height": "높이",
          "cx": "중심 X", "cy": "중심 Y", "r": "반지름", "n": "개수", "start": "시작 각", "sel": "모서리(all)", "t": "두께",
          "open": "열 면", "dia": "바깥 지름", "hole": "나사 구멍 지름", "x0": "시작 X", "y0": "시작 Y", "x1": "끝 X", "y1": "끝 Y"}

STYLE = f"""
QMainWindow {{ background:#f4f7f5; }}
QMenuBar {{ background:{GREEN_D}; color:white; }} QMenuBar::item:selected {{ background:{GREEN}; }}
QTabBar::tab {{ background:#dfe9e2; padding:5px 16px; border:1px solid #c5d6ca; border-bottom:none; }}
QTabBar::tab:selected {{ background:{GREEN}; color:white; font-weight:bold; }}
QDockWidget::title {{ background:{GREEN}; color:white; padding:4px; }}
QTreeWidget {{ background:white; }} QTreeWidget::item:selected {{ background:#ffe0b2; color:black; }}
QToolButton:hover {{ background:{GREEN_L}; border-radius:6px; }}
"""


def _step_patch():
    """STEP 으로 넣은 부품(기록 없음)도 다시 만들기에서 읽히게 한다."""
    old = M._apply

    def _apply(solid, f):
        if f["type"] == "step":
            tool = cq.Workplane(obj=cq.importers.importStep(f["params"]["path"]).val())
            return (tool if solid is None else solid.union(tool)), tool
        return old(solid, f)
    M._apply = _apply
    M.FEATURES.setdefault("step", ("STEP", {"path": ""}, True))


def main():
    _step_patch()
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE); app.setFont(QFont("Malgun Gothic", 9))
    w = Hutia(); w.show()
    if "--demo" in sys.argv or "--shot" in sys.argv:
        w.load_demo()
    for a in sys.argv[1:]:
        if a.endswith(".hutia"):
            w.file_open(a)
    if "--shot" in sys.argv:  # 시험용: 예제를 띄우고 이 창만 찍고 끝낸다
        from PySide6.QtCore import QTimer
        out = sys.argv[sys.argv.index("--shot") + 1]
        def shoot():
            w.save_window_shot(out); app.quit()
        QTimer.singleShot(2500, shoot)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
