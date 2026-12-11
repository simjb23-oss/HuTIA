# 휴티아 곡면 — 차수 변환 명령 + 이미 있는 구 · 원통 곡면 · 곡면 꿰매기를 단추로 (김춘배 2026-12-11, 곽두팔 msg_ddef9ab9 「0.5 마감」)
# 구 · 원통 곡면(hutia_gsd_more4) · 곡면 꿰매기(hutia_heal) 는 엔진과 펼침 메뉴(hutia_gsd_extra_ui)가 이미 있다 — 여기선 눈에 띄는 단추만 단다:
#   곡면 패널 「만들기」 [구 곡면] [원통 곡면] · 「고치기」 [곡면 꿰매기] [차수 변환] · 파트 디자인 탭 [곡면 봉합]
#   단축키: 차수 변환 Ctrl+Alt+D · 곡면 꿰매기 Ctrl+Alt+W(창 어디서나)
#   눌렀을 때 하는 일은 app.gsd_extra 의 같은 함수(값 창 · 고르기 안내 그대로). gsd_extra 가 없으면 단추를 달지 않는다.
# 차수 변환(카티아 Converter Wizard · 차수 올리기/내리기): 작업 "degree" — inputs = 면 · 모서리(여러 개), params {"du", "dv", "tol"}
#   to_degree(shape, du, dv)  면 · 모서리 → B-스플라인. 올리기는 모양이 그대로(자른 자국도 그대로), 내리기는 근사(자른 면은 u·v 상자로 풀림) + 최대 벗어남 보고
# 앱에 붙이기: import hutia_gsd_more8; hutia_gsd_more8.install(self)  — hutia_gsd_extra_ui 뒤
import numpy as np
import cadquery as cq
from OCP.BRep import BRep_Tool
from OCP.BRepTools import BRepTools
from OCP.BRepBuilderAPI import BRepBuilderAPI_NurbsConvert, BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeWire
from OCP.BRepLib import BRepLib
from OCP.ShapeFix import ShapeFix_Face
from OCP.TopAbs import TopAbs_REVERSED
from OCP.GeomConvert import GeomConvert
from OCP.GeomAPI import GeomAPI_PointsToBSplineSurface, GeomAPI_PointsToBSpline
from OCP.GeomAbs import GeomAbs_C2, GeomAbs_C1, GeomAbs_C0
from OCP.TColgp import TColgp_Array2OfPnt, TColgp_Array1OfPnt
from OCP.gp import gp_Pnt

OP, LABEL = "degree", "차수 변환"
MAXDEG = 9   # OCC B-스플라인 근사 한도(올리기는 25 까지 되지만 쓸 일이 없다)


def _nurbs(shape):
    return cq.Shape.cast(BRepBuilderAPI_NurbsConvert(shape.wrapped, True).Shape())


def surface_info(face):
    s = GeomConvert.SurfaceToBSplineSurface_s(BRep_Tool.Surface_s(_nurbs(face).wrapped))
    return {"du": s.UDegree(), "dv": s.VDegree(), "nu": s.NbUPoles(), "nv": s.NbVPoles()}


def curve_info(edge):
    e = _nurbs(edge)
    c = GeomConvert.CurveToBSplineCurve_s(BRep_Tool.Curve_s(e.wrapped, 0.0, 0.0))
    return {"d": c.Degree(), "n": c.NbPoles()}


def _cont(d):
    return GeomAbs_C2 if d >= 3 else GeomAbs_C1 if d == 2 else GeomAbs_C0


def _face_dev(a, b, n=9):
    """a 위 표본점이 b 에서 벗어난 가장 큰 거리."""
    u0, u1, v0, v1 = BRepTools.UVBounds_s(a.wrapped)
    sa = BRep_Tool.Surface_s(a.wrapped); m = 0.0
    for u in np.linspace(u0, u1, n):
        for v in np.linspace(v0, v1, n):
            p = sa.Value(float(u), float(v))
            m = max(m, b.distance(cq.Vertex.makeVertex(p.X(), p.Y(), p.Z())))
    return m


def _rebuild(nf, bs):
    """nf 의 테두리(u·v 곡선)를 그대로 bs 위에 다시 얹은 면 — 차수만 올린 곡면은 매개가 같아 자른 자국이 그대로 맞는다."""
    mk = None
    for w in [nf.outerWire()] + nf.innerWires():
        mw = BRepBuilderAPI_MakeWire()
        for e in w.Edges():
            c2 = BRep_Tool.CurveOnSurface_s(e.wrapped, nf.wrapped, 0.0, 0.0); a, b = BRep_Tool.Range_s(e.wrapped)
            ne = BRepBuilderAPI_MakeEdge(c2, bs, a, b).Edge()
            BRepLib.BuildCurves3d_s(ne)
            if e.wrapped.Orientation() == TopAbs_REVERSED:
                ne.Reverse()
            mw.Add(ne)
        if mk is None:
            mk = BRepBuilderAPI_MakeFace(bs, mw.Wire(), True)
        else:
            mk.Add(mw.Wire())
    fx = ShapeFix_Face(mk.Face()); fx.Perform()
    return cq.Face(fx.Face())


def _natural(nf, k=7):
    """자른 자국 없는 면 — 테두리 u·v 곡선이 모두 u·v 상자 가장자리에 있다(구 · 원통 온 둘레 등)."""
    if len(nf.Wires()) != 1:
        return False
    u0, u1, v0, v1 = BRepTools.UVBounds_s(nf.wrapped)
    eu, ev = 1e-7 * max(1.0, abs(u1 - u0)), 1e-7 * max(1.0, abs(v1 - v0))
    for e in nf.Edges():
        c2 = BRep_Tool.CurveOnSurface_s(e.wrapped, nf.wrapped, 0.0, 0.0); a, b = BRep_Tool.Range_s(e.wrapped)
        for t in np.linspace(a, b, k):
            q = c2.Value(float(t))
            if min(abs(q.X() - u0), abs(q.X() - u1)) > eu and min(abs(q.Y() - v0), abs(q.Y() - v1)) > ev:
                return False
    return True


def face_degree(face, du, dv, n=None):
    du, dv = int(du), int(dv)
    if not (1 <= du <= MAXDEG and 1 <= dv <= MAXDEG):
        raise RuntimeError(f"차수는 1 ~ {MAXDEG} 입니다")
    nf = cq.Face(_nurbs(face).wrapped)
    bs = GeomConvert.SurfaceToBSplineSurface_s(BRep_Tool.Surface_s(nf.wrapped))   # 사본
    before = {"du": bs.UDegree(), "dv": bs.VDegree(), "nu": bs.NbUPoles(), "nv": bs.NbVPoles()}
    out, dev, trimmed = None, 0.0, False
    if du >= bs.UDegree() and dv >= bs.VDegree():   # 올리기 — 모양 그대로
        bs.IncreaseDegree(du, dv)
        u0, u1, v0, v1 = BRepTools.UVBounds_s(nf.wrapped)
        box = cq.Face(BRepBuilderAPI_MakeFace(bs, u0, u1, v0, v1, 1e-6).Face())
        A = nf.Area()
        if _natural(nf):
            out = box   # 자른 자국 없는 면(구 · 원통 온 둘레 등)
        else:
            try:
                r = _rebuild(nf, bs)
                if r.isValid() and abs(r.Area() - A) <= 1e-3 * max(A, 1.0):
                    out = r
            except Exception:
                out = None
    if out is None:   # 내리기(또는 테두리를 못 얹음) — 같은 u·v 범위로 근사
        u0, u1, v0, v1 = BRepTools.UVBounds_s(nf.wrapped)
        k = n or max(12, 4 * max(before["nu"], before["nv"]))
        src = GeomConvert.SurfaceToBSplineSurface_s(BRep_Tool.Surface_s(nf.wrapped))
        arr = TColgp_Array2OfPnt(1, k, 1, k)
        for i, u in enumerate(np.linspace(u0, u1, k)):
            for j, v in enumerate(np.linspace(v0, v1, k)):
                arr.SetValue(i + 1, j + 1, src.Value(float(u), float(v)))
        d = min(du, dv); D = max(du, dv)
        ns = GeomAPI_PointsToBSplineSurface(arr, d, D, _cont(d), 1e-3).Surface()
        if ns.UDegree() < du or ns.VDegree() < dv:
            ns.IncreaseDegree(max(du, ns.UDegree()), max(dv, ns.VDegree()))
        out = cq.Face(BRepBuilderAPI_MakeFace(ns, 1e-6).Face())
        dev = _face_dev(out, face)
        trimmed = len(face.Wires()) > 1 or abs(out.Area() - nf.Area()) > 1e-3 * max(1.0, nf.Area())
    a = GeomConvert.SurfaceToBSplineSurface_s(BRep_Tool.Surface_s(out.wrapped))
    after = {"du": a.UDegree(), "dv": a.VDegree(), "nu": a.NbUPoles(), "nv": a.NbVPoles()}
    return out, {"before": before, "after": after, "dev": float(dev), "untrimmed": bool(trimmed)}


def edge_degree(edge, d, n=None):
    d = int(d)
    if not 1 <= d <= MAXDEG:
        raise RuntimeError(f"차수는 1 ~ {MAXDEG} 입니다")
    ne = cq.Edge(_nurbs(edge).wrapped)
    a, b = BRep_Tool.Range_s(ne.wrapped)
    bc = GeomConvert.CurveToBSplineCurve_s(BRep_Tool.Curve_s(ne.wrapped, 0.0, 0.0))   # 사본
    before = {"d": bc.Degree(), "n": bc.NbPoles()}
    if d >= bc.Degree():   # 올리기 — 모양 그대로
        bc.IncreaseDegree(d); out, dev = cq.Edge(BRepBuilderAPI_MakeEdge(bc, a, b).Edge()), 0.0
    else:
        k = n or max(16, 6 * bc.NbPoles())
        arr = TColgp_Array1OfPnt(1, k)
        for i, t in enumerate(np.linspace(a, b, k)):
            arr.SetValue(i + 1, bc.Value(float(t)))
        nc = GeomAPI_PointsToBSpline(arr, d, d, _cont(d), 1e-3).Curve()
        out = cq.Edge(BRepBuilderAPI_MakeEdge(nc).Edge())
        dev = max(out.distance(cq.Vertex.makeVertex(*edge.positionAt(t).toTuple())) for t in np.linspace(0, 1, 41))
    ac = GeomConvert.CurveToBSplineCurve_s(BRep_Tool.Curve_s(out.wrapped, 0.0, 0.0))
    return out, {"before": before, "after": {"d": ac.Degree(), "n": ac.NbPoles()}, "dev": float(dev)}


def to_degree(shape, du=3, dv=None):
    """면 · 모서리(또는 그 묶음) → 차수를 바꾼 B-스플라인. 돌려줌: (모양, 보고 목록)."""
    dv = du if dv is None else dv
    if isinstance(shape, cq.Face):
        o, r = face_degree(shape, du, dv); return o, [r]
    if isinstance(shape, cq.Edge):
        o, r = edge_degree(shape, du); return o, [r]
    outs, reps = [], []
    for f in shape.Faces():
        o, r = face_degree(f, du, dv); outs.append(o); reps.append(r)
    if not outs:
        for e in shape.Edges():
            o, r = edge_degree(e, du); outs.append(o); reps.append(r)
    if not outs:
        raise RuntimeError("차수 변환: 면이나 모서리를 고르세요")
    return (outs[0] if len(outs) == 1 else cq.Compound.makeCompound(outs)), reps


def text(reps):
    r = reps[0]; b, a = r["before"], r["after"]
    if "du" in b:
        s = f"차수 u{b['du']}×v{b['dv']} → u{a['du']}×v{a['dv']} · 제어점 {b['nu']}×{b['nv']} → {a['nu']}×{a['nv']}"
    else:
        s = f"차수 {b['d']} → {a['d']} · 제어점 {b['n']} → {a['n']}"
    dev = max(x["dev"] for x in reps)
    s += f" · 최대 벗어남 {dev:.4f} mm" + (f" · {len(reps)}개" if len(reps) > 1 else "")
    if any(x.get("untrimmed") for x in reps):
        s += " · 자른 자국은 풀림(근사)"
    return s


# ───────── 화면 ─────────
DEFAULTS = {"du": 5.0, "dv": 5.0, "tol": 0.01}
SHORTCUTS = {OP: "Ctrl+Alt+D", "sew": "Ctrl+Alt+W"}   # 앱에서 안 쓰는 자리(2026-12-11 원본 확인)


def ask(app):
    if getattr(app, "_more8_answer", None) is not None:
        d = dict(DEFAULTS); d.update(app._more8_answer); return d
    from PySide6.QtWidgets import QDialog, QFormLayout, QDialogButtonBox, QSpinBox, QDoubleSpinBox
    dlg = QDialog(app); dlg.setWindowTitle(LABEL); fl = QFormLayout(dlg); ws = {}
    for k, nm in (("du", "u 차수(모서리는 이 값)"), ("dv", "v 차수")):
        w = QSpinBox(); w.setRange(1, MAXDEG); w.setValue(int(DEFAULTS[k])); fl.addRow(nm, w); ws[k] = w
    t = QDoubleSpinBox(); t.setDecimals(4); t.setRange(1e-5, 10); t.setValue(DEFAULTS["tol"]); fl.addRow("허용 벗어남(mm) — 넘으면 노랑 경고", t); ws["tol"] = t
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); fl.addRow(bb)
    if dlg.exec() != QDialog.Accepted:
        return None
    return {k: float(w.value()) for k, w in ws.items()}


def press(app):
    import hutia_gsd_ui as GU
    sel = [r for r in GU.selection(app) if r["kind"] in ("face", "edge")]
    if not sel:
        msg = f"{LABEL}: 차수를 바꿀 면 · 모서리를 고르세요(Ctrl 여러 개). 올리기는 모양 그대로, 내리기는 근사"
        app.statusBar().showMessage(msg)
        if getattr(app, "gsd_panel", None):
            app.gsd_panel.report.setText(msg)
        return None
    v = ask(app)
    if v is None:
        return None
    GU.show_panel(app)
    return GU.add_op(app, OP, sel, v)


def _btn(app, p, grp, key, text, tip, fn):
    from PySide6.QtWidgets import QPushButton
    if grp not in p.groups or key in p.btn:
        return
    g = p.groups[grp][1].layout(); n = g.count()
    b = QPushButton(text); b.setToolTip(tip); b.clicked.connect(lambda *_: fn())
    g.addWidget(b, n // 3, n % 3); p.btn[key] = b


def install(app=None):
    import hutia_gsd_ui as GU
    if not getattr(GU, "_more8_installed", False):
        GU.OPS.setdefault(OP, LABEL)
        GU.TIPS.setdefault(OP, "면 · 모서리를 고르세요 → 차수를 바꾼 B-스플라인(올리기는 모양 그대로, 내리기는 근사 · 벗어남 보고)")
        orig_run = GU.run_op

        def run_op(app_, o):
            if o["op"] != OP:
                return orig_run(app_, o)
            p = {**DEFAULTS, **o.get("params", {})}
            subs = [GU.resolve(app_, r)[0] for r in o["inputs"]]
            if not subs:
                raise RuntimeError("차수 변환: 면 · 모서리를 고르세요")
            outs, reps = [], []
            for s in subs:
                x, r = to_degree(s, int(p["du"]), int(p["dv"])); outs.append(x); reps += r
            sh = outs[0] if len(outs) == 1 else cq.Compound.makeCompound(outs)
            return sh, text(reps), ("ok" if max(r["dev"] for r in reps) <= float(p["tol"]) else "warn")
        GU.run_op = run_op
        GU._more8_installed = True
    if app is None or getattr(app, "_more8_ui", False):
        return
    app._more8_ui = True
    app.gsd_degree = lambda: press(app)
    X = getattr(app, "gsd_extra", None) or {}
    p = getattr(app, "gsd_panel", None)
    if p is not None:
        if "sphere" in X:
            _btn(app, p, "make", "sphere", "구 곡면", "구 곡면 — 반지름 · 위도 · 경도 범위(점을 골라 두면 그 점이 가운데)", X["sphere"])
        if "cylinder" in X:
            _btn(app, p, "make", "cylinder", "원통 곡면", "원통 곡면 — 반지름 · 축 양쪽 길이 · 각도(점을 골라 두면 그 점에서)", X["cylinder"])
        if "sew" in X:
            _btn(app, p, "edit", "sew", "곡면 꿰매기", "입체(부품)의 면 → 꿰맬 곡면 차례로 고르기 → 기준점 칸을 덜어 내거나 채움(카티아 Sew Surface)", X["sew"])
        _btn(app, p, "edit", OP, LABEL, GU.TIPS[OP], lambda: press(app))
    if "sew" in X:   # 파트 디자인 탭에도 [곡면 봉합] — 카티아에선 Part Design 명령
        try:
            from PySide6.QtWidgets import QToolButton
            from PySide6.QtCore import Qt, QSize
            page = app.tabs.widget(app.wb_keys.index("wb_part")); hl = page.layout()
            b = QToolButton(); b.setIcon(app._icon("⧉", "#1565c0")); b.setIconSize(QSize(30, 30)); b.setText("곡면 봉합")
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setAutoRaise(True); b.setMinimumWidth(62); b.setObjectName("pd_sew")
            b.setToolTip("입체의 면 → 곡면을 고르고 누르면, 곡면으로 입체를 덜어 내거나 채웁니다(곡면 설계의 「곡면 꿰매기」와 같음)")
            b.clicked.connect(lambda *_: X["sew"]())
            hl.insertWidget(hl.count(), b); app.tool_btns.append((b, "sew")); app.sew_btn = b
        except Exception as e:
            print("곡면 봉합 단추를 못 붙임:", e)
    # 단축키: 창 어디서나(곡면 패널이 닫혀 있어도) — 같은 동작을 곡면 「고치기」 메뉴에도 넣는다
    from PySide6.QtGui import QAction, QKeySequence
    from PySide6.QtCore import Qt as _Qt
    m = getattr(app, "gsd_edit_menu", None); app.more8_actions = {}
    for key, nm, seq, fn in ((OP, LABEL, SHORTCUTS[OP], lambda: press(app)), ("sew", "곡면 꿰매기", SHORTCUTS["sew"], X.get("sew"))):
        if fn is None:
            continue
        a = QAction(nm + "…", app); a.setShortcut(QKeySequence(seq)); a.setShortcutContext(_Qt.WindowShortcut)
        a.triggered.connect(lambda *_, f=fn: f()); app.addAction(a); app.more8_actions[key] = a
        if m is not None and (key == OP or not any(x.text().startswith(nm) for x in m.actions())):
            m.addAction(a); getattr(app, "gsd_tb_actions", {})[nm + "…"] = a
