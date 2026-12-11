# 블렌더식 메시 모델링 화면 — 박철중 2026-12-11(심준보 #REA msg_a2d1850e 「블렌더기능도 넣어야함」)
# hutia_gsd_ui.install 끝에서 install(app) 한 번. 앱 파일 · 곡면 설계 파일은 고치지 않는다(run_op · edit 를 감쌈).
# · 곡면 설계 › [만들기] › 「메시 모델링(블렌더식)」: 시작 모양(구 · 정육면체 … 또는 고른 모양) → 모디파이어 스택 → 스컬프트 붓 → 입체.
#   op "blendmesh", 값은 문서에 그대로(JSON) — 목록에서 두 번 누르면 스택 · 붓 자국을 고쳐 다시 만든다(블렌더처럼 원본은 그대로).
# · 붓: 만든 모양 위를 눌러(면 고르기) [고른 자리에 찍기] — 누른 자리가 붓 가운데다.
import ast
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QPushButton, QLabel, QDoubleSpinBox, QDockWidget,
                               QComboBox, QListWidget, QListWidgetItem, QLineEdit, QCheckBox, QSpinBox)
import hutia_blender_mod as B

PRIM_NAMES = {"uv_sphere": "UV 구", "ico_sphere": "ico 구", "cube": "정육면체", "cylinder": "원통", "cone": "원뿔", "torus": "토러스",
              "plane": "판", "input": "고른 모양(부품 · 곡면)"}
BRUSH_NAMES = {"draw": "쌓기", "inflate": "부풀리기", "smooth": "부드럽게", "flatten": "평평하게", "pinch": "모으기", "grab": "끌기(위로)"}
MOD_DEFAULTS = {"subdivide": "levels=2, kind='loop'", "mirror": "axis='x', origin=0.0", "array": "count=3, offset=(30, 0, 0)",
                "radial_array": "count=6, axis=(0, 0, 1)", "solidify": "thickness=2.0", "decimate": "ratio=0.5",
                "smooth": "iters=20", "displace": "strength=1.0, scale=10.0", "remesh": "voxel=1.0"}


def _GU():
    import hutia_gsd_ui as GU
    return GU


def prim_mesh(kind, size):
    s = float(size); h = s / 2
    return {"uv_sphere": lambda: B.uv_sphere(h, 48, 24), "ico_sphere": lambda: B.ico_sphere(h, 3), "cube": lambda: B.cube(s),
            "cylinder": lambda: B.cylinder(h, s, 48), "cone": lambda: B.cone(h, s, 48), "torus": lambda: B.torus(h, s / 8, 64, 24),
            "plane": lambda: B.plane_grid(s, s, 20, 20)}[kind]()


def parse_kw(text):
    """「levels=2, kind='loop'」 → dict(숫자 · 글 · 튜플만, 코드는 안 돌린다)."""
    text = (text or "").strip()
    if not text:
        return {}
    call = ast.parse(f"f({text})", mode="eval").body
    return {k.arg: ast.literal_eval(k.value) for k in call.keywords}


def kw_text(kw):
    return ", ".join(f"{k}={v!r}" for k, v in kw.items())


def build_mesh(app, o):
    """op 값 → (점, 삼각형). 시작 모양 → 스택 → 붓 자국."""
    p = o.get("params", {}); src = p.get("prim", "uv_sphere")
    if src == "input":
        if not o["inputs"]:
            raise RuntimeError("메시 모델링: 시작 모양(면 하나)을 고르세요")
        _, whole = _GU().resolve(app, o["inputs"][0])
        bb = whole.BoundingBox(); tol = max(bb.DiagonalLength * 0.002, 0.01)
        pts, tris = B.from_shape(whole, tol, 0.3)
    else:
        pts, tris = prim_mesh(src, p.get("size", 20.0))
    pts = pts + np.asarray(p.get("at", (0, 0, 0)), float)
    st = B.ModifierStack([list(m) for m in p.get("mods", [])])
    pts, tris = st.apply(pts, tris)
    for brush, c, r, s, inv in p.get("strokes", []):
        if brush == "grab":
            pts, tris = B.sculpt(pts, tris, c, r, s, "grab", direction=(0, 0, r * s * (-1 if inv else 1)))
        else:
            pts, tris = B.sculpt(pts, tris, c, r, s, brush, invert=bool(inv))
    return pts, tris


def mesh_shape(pts, tris, max_tris=4000):
    """메시 → 휴티아 모양. 닫혔으면 입체, 열렸으면 곡면 묶음(껍질). 많으면 줄여서(꿰매기가 느려서)."""
    if len(tris) > max_tris:
        pts, tris = B.decimate(pts, tris, max_tris / len(tris))
    closed = len(B.boundary_edges(tris)) == 0
    if closed:
        try:
            s = B.to_solid(pts, tris)
            if s.isValid():
                return s, len(tris), True
        except Exception:
            pass
    import cadquery as cq
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Sewing, BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace
    from OCP.gp import gp_Pnt
    sew = BRepBuilderAPI_Sewing(1e-6)
    for a, b, c in tris:
        sew.Add(BRepBuilderAPI_MakeFace(BRepBuilderAPI_MakePolygon(gp_Pnt(*pts[a]), gp_Pnt(*pts[b]), gp_Pnt(*pts[c]), True).Wire(), True).Face())
    sew.Perform()
    return cq.Shape.cast(sew.SewedShape()), len(tris), False


def run(app, o):
    pts, tris = build_mesh(app, o)
    n0 = len(tris)
    shp, n, closed = mesh_shape(pts, tris, int(o["params"].get("max_tris", 4000)))
    app.blend_mesh = getattr(app, "blend_mesh", {}); app.blend_mesh[o["id"]] = (pts, tris)
    p = o["params"]; st = B.ModifierStack([list(m) for m in p.get("mods", [])])
    txt = f"{PRIM_NAMES.get(p.get('prim'), '?')}" + (f" → {st.text()}" if st.mods else "") + \
          (f" · 붓 {len(p.get('strokes', []))}번" if p.get("strokes") else "") + f" · 삼각형 {n0:,}" + (f"(입체는 {n:,}로 줄임)" if n < n0 else "")
    if closed:
        return shp, txt + f" · 부피 {shp.Volume():.1f} mm³", "ok"
    return shp, txt + " · 열린 메시라 곡면(껍질)으로 — 두께 모디파이어를 넣으면 입체", "warn"


class BlendPanel(QWidget):
    """메시 모델링 값 창 — 시작 모양 · 모디파이어 스택 · 스컬프트 붓."""

    def __init__(self, app):
        super().__init__(); self.app = app; self.sid = None; self.strokes = []
        v = QVBoxLayout(self)
        v.addWidget(QLabel("메시 모델링(블렌더식) — 시작 모양을 고르고 모디파이어를 쌓은 뒤,\n만든 모양 위를 눌러 붓으로 다듬습니다."))
        g = QGridLayout(); v.addLayout(g)
        self.prim = QComboBox(); [self.prim.addItem(n, k) for k, n in PRIM_NAMES.items()]
        self.size = QDoubleSpinBox(); self.size.setRange(0.1, 5000); self.size.setValue(20.0); self.size.setSuffix(" mm")
        self.maxt = QSpinBox(); self.maxt.setRange(200, 50000); self.maxt.setValue(4000); self.maxt.setSingleStep(1000)
        g.addWidget(QLabel("시작 모양"), 0, 0); g.addWidget(self.prim, 0, 1)
        g.addWidget(QLabel("크기"), 1, 0); g.addWidget(self.size, 1, 1)
        g.addWidget(QLabel("입체 삼각형 한도"), 2, 0); g.addWidget(self.maxt, 2, 1)
        v.addWidget(QLabel("모디파이어 스택(위에서 아래로 · 체크 끄면 건너뜀)"))
        self.mods = QListWidget(); self.mods.setMaximumHeight(130); v.addWidget(self.mods)
        h = QHBoxLayout(); v.addLayout(h)
        self.mod_kind = QComboBox(); [self.mod_kind.addItem(B.MOD_NAMES[k], k) for k in MOD_DEFAULTS]
        self.mod_kind.currentIndexChanged.connect(lambda *_: self.mod_kw.setText(MOD_DEFAULTS[self.mod_kind.currentData()]))
        self.mod_kw = QLineEdit(MOD_DEFAULTS[self.mod_kind.currentData()])
        h.addWidget(self.mod_kind); h.addWidget(self.mod_kw, 1)
        h2 = QHBoxLayout(); v.addLayout(h2)
        for t, fn in (("＋ 넣기", self.add_mod), ("값 바꾸기", self.set_mod), ("▲", lambda: self.move(-1)), ("▼", lambda: self.move(1)), ("✕", self.del_mod)):
            b = QPushButton(t); b.clicked.connect(fn); h2.addWidget(b)
        self.mods.currentRowChanged.connect(self._pick_mod)
        v.addWidget(QLabel("스컬프트 붓"))
        g2 = QGridLayout(); v.addLayout(g2)
        self.brush = QComboBox(); [self.brush.addItem(n, k) for k, n in BRUSH_NAMES.items()]
        self.rad = QDoubleSpinBox(); self.rad.setRange(0.01, 1000); self.rad.setValue(5.0); self.rad.setSuffix(" mm")
        self.stren = QDoubleSpinBox(); self.stren.setRange(0.01, 2.0); self.stren.setSingleStep(0.1); self.stren.setValue(0.5)
        self.inv = QCheckBox("반대로(파기 · 오그리기)")
        g2.addWidget(QLabel("붓"), 0, 0); g2.addWidget(self.brush, 0, 1); g2.addWidget(QLabel("반지름"), 1, 0); g2.addWidget(self.rad, 1, 1)
        g2.addWidget(QLabel("세기"), 2, 0); g2.addWidget(self.stren, 2, 1); g2.addWidget(self.inv, 3, 0, 1, 2)
        h3 = QHBoxLayout(); v.addLayout(h3)
        self.btn_stamp = QPushButton("고른 자리에 찍기"); self.btn_stamp.clicked.connect(self.stamp); h3.addWidget(self.btn_stamp)
        self.btn_undo = QPushButton("붓 하나 되돌리기"); self.btn_undo.clicked.connect(self.unstamp); h3.addWidget(self.btn_undo)
        self.btn_ok = QPushButton("적용 ▶"); self.btn_ok.clicked.connect(self.apply); v.addWidget(self.btn_ok)
        self.msg = QLabel(""); self.msg.setWordWrap(True); v.addWidget(self.msg); v.addStretch(1)

    # 스택 목록
    def _item(self, name, kw, on=True):
        it = QListWidgetItem(f"{B.MOD_NAMES[name]}  ({kw_text(kw)})"); it.setData(Qt.UserRole, [name, kw])
        it.setFlags(it.flags() | Qt.ItemIsUserCheckable); it.setCheckState(Qt.Checked if on else Qt.Unchecked)
        return it

    def stack(self):
        out = []
        for i in range(self.mods.count()):
            it = self.mods.item(i); name, kw = it.data(Qt.UserRole); out.append([name, kw, it.checkState() == Qt.Checked])
        return out

    def add_mod(self):
        try:
            kw = parse_kw(self.mod_kw.text())
        except Exception as e:
            self.msg.setText(f"값 글을 못 읽음: {e}"); return
        self.mods.addItem(self._item(self.mod_kind.currentData(), kw)); self.mods.setCurrentRow(self.mods.count() - 1)

    def set_mod(self):
        i = self.mods.currentRow()
        if i < 0:
            return
        try:
            kw = parse_kw(self.mod_kw.text())
        except Exception as e:
            self.msg.setText(f"값 글을 못 읽음: {e}"); return
        on = self.mods.item(i).checkState() == Qt.Checked
        self.mods.takeItem(i); self.mods.insertItem(i, self._item(self.mod_kind.currentData(), kw, on)); self.mods.setCurrentRow(i)

    def _pick_mod(self, i):
        if i < 0:
            return
        name, kw = self.mods.item(i).data(Qt.UserRole)
        self.mod_kind.blockSignals(True); self.mod_kind.setCurrentIndex(self.mod_kind.findData(name)); self.mod_kind.blockSignals(False)
        self.mod_kw.setText(kw_text(kw))

    def move(self, d):
        i = self.mods.currentRow(); j = i + d
        if i < 0 or not 0 <= j < self.mods.count():
            return
        it = self.mods.takeItem(i); self.mods.insertItem(j, it); self.mods.setCurrentRow(j)

    def del_mod(self):
        i = self.mods.currentRow()
        if i >= 0:
            self.mods.takeItem(i)

    # 붓
    def stamp(self):
        refs = [r for r in _GU().selection(self.app) if r.get("pos") is not None]
        if not refs:
            self.msg.setText("만든 모양 위를 먼저 누르세요(그 자리가 붓 가운데)"); return None
        c = [float(x) for x in refs[-1]["pos"]]
        self.strokes.append([self.brush.currentData(), c, self.rad.value(), self.stren.value(), self.inv.isChecked()])
        return self.apply()

    def unstamp(self):
        if self.strokes:
            self.strokes.pop(); return self.apply()

    def values(self):
        return {"prim": self.prim.currentData(), "size": self.size.value(), "mods": self.stack(), "strokes": [list(s) for s in self.strokes],
                "max_tris": self.maxt.value()}

    def open(self, sid=None):
        self.sid = sid
        o = next((x for x in _GU()._gsd(self.app) if x["id"] == sid), None) if sid else None
        self.mods.clear(); self.strokes = []
        if o is not None:
            p = o["params"]
            self.prim.setCurrentIndex(self.prim.findData(p.get("prim", "uv_sphere"))); self.size.setValue(float(p.get("size", 20)))
            self.maxt.setValue(int(p.get("max_tris", 4000)))
            for name, kw, on in p.get("mods", []):
                self.mods.addItem(self._item(name, kw, on))
            self.strokes = [list(s) for s in p.get("strokes", [])]
            self.msg.setText(f"{o['name']} 고치기 — 값을 바꾸고 [적용 ▶] · 모양 위를 눌러 [고른 자리에 찍기]")
        else:
            self.msg.setText("시작 모양을 고르고 [적용 ▶]")
        self.app.dock_blend.show(); self.app.dock_blend.raise_()

    def apply(self):
        GU = _GU(); app = self.app; vals = self.values()
        if self.sid is not None and any(x["id"] == self.sid for x in GU._gsd(app)):
            app.push_undo()
            o = next(x for x in GU._gsd(app) if x["id"] == self.sid); o["params"].update(vals)
            if vals["prim"] != "input":
                o["inputs"] = []
            app.gsd_sel = []; app.sel_items = []
            app.refresh_view()
        else:
            refs = []
            if vals["prim"] == "input":
                refs = [r for r in GU.selection(app) if r["kind"] == "face"][:1]
                if not refs:
                    self.msg.setText("「고른 모양」은 부품 · 곡면의 면 하나를 먼저 고르세요"); return None
            o = GU.add_op(app, "blendmesh", refs, vals); self.sid = o["id"]
        s, m = app.gsd_built.get(o["id"], (None, "?"))
        self.msg.setText(f"{o['name']}: {m}")
        self.msg.setStyleSheet("color:#c0392b; font-weight:bold;" if s is None else "color:#1e7d32;")
        return o


def install(app):
    if getattr(app, "blend_panel", None) is not None:
        return app.blend_panel
    GU = _GU()
    GU.OPS.setdefault("blendmesh", "메시 모델링")
    orig_run = GU.run_op

    def run_op(app_, o):
        if o["op"] == "blendmesh":
            return run(app_, o)
        return orig_run(app_, o)
    GU.run_op = run_op
    app.blend_panel = BlendPanel(app)
    d = QDockWidget("메시 모델링(블렌더식)"); d.setObjectName("dock_blend"); d.setWidget(app.blend_panel); app.dock_blend = d
    app.addDockWidget(Qt.RightDockWidgetArea, d)
    try:
        app.tabifyDockWidget(app.dock_gsd, d)
    except Exception:
        pass
    d.hide()
    menu = getattr(app, "gsd_make_menu", None)
    if menu is not None:
        act = menu.addAction("메시 모델링(블렌더식)"); act.triggered.connect(lambda *_: app.blend_panel.open(None))
        getattr(app, "gsd_tb_actions", {})["메시 모델링(블렌더식)"] = act
    p = app.gsd_panel; orig_edit = p.edit

    def edit(sid, values=None):
        o = next((x for x in GU._gsd(app) if x["id"] == sid), None)
        if o is not None and o["op"] == "blendmesh":
            if values is None:
                app.blend_panel.open(sid); return None
            app.push_undo(); o["params"].update(values); app.refresh_view(); return o
        return orig_edit(sid, values)
    p.edit = edit
    return app.blend_panel
