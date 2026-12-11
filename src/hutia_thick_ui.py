# 두껍게(Thick Surface) · 면-면 필렛 · 3접선 필렛 화면 — 박철중 2026-12-11(곽두팔 msg_e560dc60)
# hutia_gsd_ui.install 끝에서 install(app) 한 번. 앱 파일(hutia_app.py) · 곡면 설계 파일은 고치지 않는다(run_op · 목록 고치기를 감쌈).
# · 곡면 설계 › [만들기] › 「두껍게(곡면 → 입체)」: 고른 곡면(여러 장이면 붙여서)을 법선 쪽 · 반대쪽 두께로 입체 — op "thick".
#   실패하면 빨간 점(그 면 자리)과 「면 n: 까닭」. 만든 입체는 [부품으로] 보낼 수 있다.
# · 부품 설계 탭 단추 「면-면 필렛」(면 둘 고르고) · 「3접선 필렛」(벽 둘 + 없앨 면 순서로 고르고) — 부품 작업 ffillet · tfillet.
import numpy as np
from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QPushButton, QLabel, QDoubleSpinBox, QDockWidget,
                               QToolButton, QSpacerItem)
import hutia_thick as TK


def _GU():
    import hutia_gsd_ui as GU
    return GU


def _spin(v):
    w = QDoubleSpinBox(); w.setRange(0.0, 500.0); w.setDecimals(3); w.setSingleStep(0.5); w.setValue(v); w.setSuffix(" mm"); return w


# ───────── 곡면 설계 작업 「두껍게」 ─────────
def run(app, o):
    GU = _GU()
    fs = []
    for ref in o["inputs"]:
        x, _ = GU.resolve(app, ref)
        fs += x.Faces() if hasattr(x, "Faces") else []
    if not fs:
        raise RuntimeError("두껍게: 곡면을 고르세요")
    import cadquery as cq
    src = fs[0] if len(fs) == 1 else cq.Compound.makeCompound(fs)
    p = o.get("params", {}); d1, d2 = float(p.get("d1", 2.0)), float(p.get("d2", 0.0))
    try:
        sol, rep = TK.thick(src, d1, d2)
    except TK.ThickError as e:
        app.gsd_marks[o["id"]] = [tuple(b["at"]) for b in e.faces if b.get("at")]
        return None, "⚠ " + str(e), "bad"
    app.gsd_marks.pop(o["id"], None)
    side = f"법선 쪽 {d1:g}" + (f" + 반대쪽 {d2:g}" if d2 > 0 else "") + " mm"
    return sol, f"입체 — {side} · 면 {rep['faces']} · 부피 {rep['volume']:.1f} mm³ (넓이×두께 {rep['ideal']:.1f})", "ok"


class ThickPanel(QWidget):
    """두껍게 값 창 — 새로 만들기 · 목록에서 두 번 눌러 고치기."""

    def __init__(self, app):
        super().__init__(); self.app = app; self.sid = None
        v = QVBoxLayout(self)
        v.addWidget(QLabel("두껍게 — 곡면을 고르고 두께를 넣으세요.\n법선 쪽(화살표 쪽) · 반대쪽을 따로, 둘 다 넣으면 양쪽으로."))
        g = QGridLayout(); v.addLayout(g)
        self.d1, self.d2 = _spin(2.0), _spin(0.0)
        g.addWidget(QLabel("법선 쪽 두께"), 0, 0); g.addWidget(self.d1, 0, 1)
        g.addWidget(QLabel("반대쪽 두께"), 1, 0); g.addWidget(self.d2, 1, 1)
        h = QHBoxLayout(); v.addLayout(h)
        self.btn_flip = QPushButton("⇅ 쪽 바꾸기"); self.btn_flip.clicked.connect(self.flip); h.addWidget(self.btn_flip)
        self.btn_ok = QPushButton("적용 ▶"); self.btn_ok.clicked.connect(self.apply); h.addWidget(self.btn_ok)
        self.msg = QLabel(""); self.msg.setWordWrap(True); v.addWidget(self.msg); v.addStretch(1)

    def flip(self):
        a, b = self.d1.value(), self.d2.value(); self.d1.setValue(b); self.d2.setValue(a)

    def open(self, sid=None):
        self.sid = sid
        o = next((x for x in _GU()._gsd(self.app) if x["id"] == sid), None) if sid else None
        if o is not None:
            self.d1.setValue(float(o["params"].get("d1", 2.0))); self.d2.setValue(float(o["params"].get("d2", 0.0)))
            self.msg.setText(f"{o['name']} 고치기 — 값을 바꾸고 [적용 ▶]")
        else:
            self.msg.setText("곡면을 고르고 [적용 ▶]")
        self.app.dock_thick.show(); self.app.dock_thick.raise_()

    def apply(self):
        GU = _GU(); app = self.app
        vals = {"d1": self.d1.value(), "d2": self.d2.value()}
        if self.sid is not None and any(x["id"] == self.sid for x in GU._gsd(app)):
            app.push_undo()
            o = next(x for x in GU._gsd(app) if x["id"] == self.sid); o["params"].update(vals)
            app.refresh_view()
        else:
            refs = [r for r in GU.selection(app) if r["kind"] == "face"]
            if not refs:
                self.msg.setText("곡면(면)을 먼저 고르세요"); return None
            o = GU.add_op(app, "thick", refs, vals); self.sid = o["id"]
        s, m = app.gsd_built.get(o["id"], (None, "?"))
        self.msg.setText(f"{o['name']}: {m}")
        self.msg.setStyleSheet("color:#c0392b; font-weight:bold;" if s is None else "color:#1e7d32;")
        return o


# ───────── 부품 설계 단추 ─────────
PD_TOOLS = [("ffillet", "◜", "면-면 필렛", "이웃하지 않은 두 면 사이를 R 공으로 메우거나 깎습니다 — ① 면 두 개 고르기(Ctrl) ② 단추 ③ 오른쪽 속성에서 R"),
            ("tfillet", "◠", "3접선 필렛", "가운데 면을 없애고 양옆 벽에 닿는 둥근 면으로 — ① 벽 · 벽 · 없앨 면 차례로 고르기(Ctrl) ② 단추")]


def add_pd(app, ft):
    import hutia_model as M
    pi = app.cur_part
    faces = [q for q in app.sel_items if q[1] == "face" and q[0] == pi]
    need = 2 if ft == "ffillet" else 3
    if len(faces) < need or app.built[pi][0] is None:
        app.statusBar().showMessage(f"{dict((t, n) for t, _, n, _ in PD_TOOLS)[ft]}: 면 {need}개를 먼저 고르세요(Ctrl 로 여러 개) — 지금 {len(faces)}개")
        return None
    refs = [M.face_ref(app.built[pi][0], q[2]) for q in faces[:need]]
    over = {"f1": refs[0], "f2": refs[1]} if ft == "ffillet" else {"fa": refs[0], "fb": refs[1], "fc": refs[2]}
    app.add_feature(ft, **over)
    f = app.doc["parts"][pi]["features"][-1]
    err = app.built[pi][1]
    if err:
        app.statusBar().showMessage(f"⚠ {f['name']}: {err}")
    return f


def _add_pd_buttons(app):
    i = app.wb_keys.index("wb_part")
    hl = app.tabs.widget(i).layout()
    at = next(k for k in range(hl.count()) if isinstance(hl.itemAt(k), QSpacerItem))
    app.thk_btns = {}
    for n, (ft, glyph, name, tip) in enumerate(PD_TOOLS):
        b = QToolButton(); b.setIcon(app._icon(glyph, "#1f5fa8")); b.setIconSize(QSize(30, 30)); b.setText(name); b.setToolTip(tip)
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setAutoRaise(True); b.setMinimumWidth(62); b.setObjectName("thk_" + ft)
        b.clicked.connect(lambda _=False, t=ft: add_pd(app, t))
        hl.insertWidget(at + n, b); app.thk_btns[ft] = b
    m = getattr(app, "menus", {}).get("insert_more")
    if m is not None:
        for ft, _, name, tip in PD_TOOLS:
            a = m.addAction(name, lambda t=ft: add_pd(app, t)); a.setToolTip(tip)


def install(app):
    if getattr(app, "thick_panel", None) is not None:
        return app.thick_panel
    GU = _GU()
    GU.OPS.setdefault("thick", "두껍게")
    orig_run = GU.run_op

    def run_op(app_, o):
        if o["op"] == "thick":
            return run(app_, o)
        return orig_run(app_, o)
    GU.run_op = run_op
    app.thick_panel = ThickPanel(app)
    d = QDockWidget("두껍게"); d.setObjectName("dock_thick"); d.setWidget(app.thick_panel); app.dock_thick = d
    app.addDockWidget(Qt.RightDockWidgetArea, d)
    try:
        app.tabifyDockWidget(app.dock_gsd, d)
    except Exception:
        pass
    d.hide()
    menu = getattr(app, "gsd_make_menu", None)
    if menu is not None:
        act = menu.addAction("두껍게(곡면 → 입체)"); act.triggered.connect(lambda *_: app.thick_panel.open(None))
        getattr(app, "gsd_tb_actions", {})["두껍게(곡면 → 입체)"] = act
    p = app.gsd_panel; orig_edit = p.edit

    def edit(sid, values=None):
        o = next((x for x in GU._gsd(app) if x["id"] == sid), None)
        if o is not None and o["op"] == "thick":
            if values is None:
                app.thick_panel.open(sid); return None
            app.push_undo(); o["params"].update(values); app.refresh_view(); return o
        return orig_edit(sid, values)
    p.edit = edit
    try:
        _add_pd_buttons(app)
    except Exception:
        import traceback; traceback.print_exc()
    return app.thick_panel
