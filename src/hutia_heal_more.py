# 휴티아 곡면 힐링 단추 — 틈 메우기 + 작은 면 합치기(카티아 GSD Healing · Join 「Merge faces / Small faces」) (김춘배 2026-12-11, 곽두팔 msg_9046ed46)
# hutia_heal(틈 꿰매기)을 쓰고, 그 뒤에 작은 면을 치운다. hutia_heal 은 고치지 않는다.
#   heal_plus(shapes, tol=0.1, max_tol=1.0, small_area=1.0, unify=True) → (모양, 보고)
#     1) 틈 메우기: tol 안 틈을 꿰맨다(hutia_heal.heal).
#     2) 같은 면 합치기(unify): 한 평면 · 한 원통처럼 같은 바탕 곡면에 놓인 조각을 한 면으로(STEP 에서 잘게 나뉜 면).
#     3) 작은 면 치우기: 넓이 < small_area 인 면을 빼고 max_tol 로 다시 꿰맨다. 그래도 구멍이 남으면 그 둘레로 채운 면(G0)을 넣는다.
#        absorb=True(기본, 김춘배 2026-12-11 곽두팔 msg_f4da6cb2): 닫힌 모양이면 먼저 작은 면을 이웃 면에 흡수한다 — 그 면을 빼고
#        이웃 면을 늘여 서로 만나게(OCC Defeaturing). 비스듬한 작은 모따기 · 띠가 메움 면으로 남지 않고 날카로운 모서리로 돌아간다.
#        흡수하지 못한 것(열린 곡면 · 늘여도 안 만나는 곳)만 아래 빼고 채우기로 간다. 보고에 absorbed.
#     닫힌 껍질이면 입체로 돌려준다. 보고: faces_before · faces_after · free_before · free_after · merged · small_removed · filled · closed · gap
#   곡면 설계 작업 "heal2"(이름 「힐링(틈 · 작은 면)」): inputs = 면 · 곡면(곡면 세트 쪽은 그 곡면 전체), params {tol, max_tol, small_area, unify}
#   화면: 곡면 설계 패널 「고치기」 묶음에 [힐링 ✚] 단추 + 고치기 메뉴 「힐링(틈 · 작은 면)…」. 트리 「고치기…」로 값을 다시 바꾼다.
# 앱에 붙이기: import hutia_heal_more; hutia_heal_more.install(self)  — hutia_gsd_ui.install 뒤
import cadquery as cq
from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
from OCP.ShapeAnalysis import ShapeAnalysis_FreeBounds
from OCP.BRepOffsetAPI import BRepOffsetAPI_MakeFilling
from OCP.GeomAbs import GeomAbs_C0
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeSolid
from OCP.TopoDS import TopoDS
from OCP.TopAbs import TopAbs_SHELL
from OCP.TopExp import TopExp_Explorer
from OCP.BRepAlgoAPI import BRepAlgoAPI_Defeaturing
from OCP.TopTools import TopTools_ListOfShape

import hutia_heal as H

OP = "heal2"
LABEL = "힐링(틈 · 작은 면)"


def _unify(sh):
    u = ShapeUpgrade_UnifySameDomain(sh.wrapped, True, True, True)
    u.SetLinearTolerance(1e-4); u.SetAngularTolerance(1e-4); u.Build()
    return cq.Shape.cast(u.Shape())


def _holes(sh, tol):
    fb = ShapeAnalysis_FreeBounds(sh.wrapped, float(tol), False, False)
    return cq.Shape.cast(fb.GetClosedWires()).Wires() if not fb.GetClosedWires().IsNull() else []


def _fill(wire):
    """구멍 채우기: 평평하면 평면, 네 모서리면 마주 보는 두 모서리 사이 직선 면(가는 띠), 아니면 판 채우기."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    from OCP.BRepFill import BRepFill
    mk = BRepBuilderAPI_MakeFace(wire.wrapped, True)
    if mk.IsDone():
        return cq.Face(mk.Face())
    es = wire.Edges()
    if len(es) == 4:
        a, b = (es[0], es[2]) if es[0].Length() + es[2].Length() >= es[1].Length() + es[3].Length() else (es[1], es[3])
        try:
            return cq.Face(BRepFill.Face_s(a.wrapped, b.wrapped))
        except Exception:
            pass
    mf = BRepOffsetAPI_MakeFilling()
    for e in wire.Edges():
        mf.Add(e.wrapped, GeomAbs_C0)
    mf.Build()
    return cq.Face(TopoDS.Face_s(mf.Shape()))


def _to_solid(sh):
    ex = TopExp_Explorer(sh.wrapped, TopAbs_SHELL)
    if not ex.More():
        return sh
    ms = BRepBuilderAPI_MakeSolid(TopoDS.Shell_s(ex.Current()))
    so = cq.Solid(ms.Solid()).fix()
    if so.isValid() and so.Volume() < 0:
        so = cq.Solid(so.wrapped.Reversed())
    return so if so.isValid() else sh


def _absorb(solid, small_area):
    """닫힌 입체의 작은 면을 이웃 면에 흡수(이웃을 늘여 만나게). 하나씩 해 보고 되는 것만 — (새 입체, 흡수한 수)."""
    n = 0
    for _ in range(200):
        small = sorted((f for f in solid.Faces() if f.Area() < small_area), key=lambda f: f.Area())
        done = False
        for f in small:
            lst = TopTools_ListOfShape(); lst.Append(f.wrapped)
            df = BRepAlgoAPI_Defeaturing(); df.SetShape(solid.wrapped); df.AddFacesToRemove(lst); df.SetRunParallel(False)
            try:
                df.Build()
            except Exception:
                continue
            if not df.IsDone():
                continue
            out = cq.Shape.cast(df.Shape())
            so = out if isinstance(out, cq.Solid) else (out.Solids()[0] if len(out.Solids()) == 1 else None)
            if so is None or not so.isValid() or len(so.Faces()) >= len(solid.Faces()):
                continue
            solid, n, done = so, n + 1, True
            break
        if not done:
            return solid, n
    return solid, n


def heal_plus(shapes, tol=0.1, max_tol=1.0, small_area=1.0, unify=True, absorb=True):
    fs = H._face_list(shapes)
    if not fs:
        raise RuntimeError("힐링할 면 · 곡면을 고르세요")
    n0 = len(fs)
    sh, i1 = H.heal(fs, tol, max_tol)                     # 1) 틈 메우기
    rep = {"faces_before": n0, "free_before": i1["free_before"], "merged": 0, "small_removed": 0, "filled": 0, "absorbed": 0}
    if unify:                                               # 2) 같은 바탕 곡면 조각 합치기
        k = len(sh.Faces()); sh = _unify(sh); rep["merged"] = k - len(sh.Faces())
    if absorb and small_area > 0 and any(f.Area() < small_area for f in sh.Faces()) and H._free(sh.wrapped, max(tol, 1e-6)) == 0:
        so = _to_solid(sh)                                  # 2.5) 닫혔으면 작은 면을 이웃에 흡수
        if isinstance(so, cq.Solid):
            so, k = _absorb(so, small_area)
            if k:
                sh = _unify(so) if unify else so; rep["absorbed"] = k
                if not isinstance(sh, cq.Solid) and len(sh.Solids()) == 1:
                    sh = sh.Solids()[0]
    small = [f for f in sh.Faces() if f.Area() < small_area] if small_area > 0 else []
    if small and len(small) < len(sh.Faces()):              # 3) 작은 면 빼고 다시 꿰매기 → 남은 구멍은 채우기
        keep = [f for f in sh.Faces() if f.Area() >= small_area]
        sh2, _ = H.heal(keep, tol, tol)                     # 작은 틈으로만 꿰매 구멍을 그대로 둔 뒤 — 큰 허용으로 꿰매면 모양이 비틀린다
        fills = []
        for w in _holes(sh2, tol):
            try:
                fills.append(_fill(w))
            except Exception:
                pass
        sh2, _ = H.heal(sh2.Faces() + fills, tol, max(tol, max_tol))   # 채우지 못한 구멍은 최대 틈으로 꿰매 본다
        if unify:
            sh2 = _unify(sh2)
        rep["small_removed"] = len(small); rep["filled"] = len(fills); sh = sh2
    free = H._free(sh.wrapped, max(tol, 1e-6))
    rep.update({"faces_after": len(sh.Faces()), "free_after": free, "closed": free == 0,
                "gap": float(i1["gap"]), "small_left": sum(1 for f in sh.Faces() if f.Area() < small_area)})
    if rep["closed"] and not isinstance(sh, cq.Solid):
        sh = _to_solid(sh)
    rep["solid"] = isinstance(sh, cq.Solid)
    return sh, rep


def text(r):
    k = "입체" if r.get("solid") else ("닫힌 껍질" if r["closed"] else f"열린 껍질(열린 모서리 {r['free_after']})")
    s = f"{k} — 면 {r['faces_before']} → {r['faces_after']} · 틈 {r['free_before']}곳 메움(최대 {r['gap']:.3f} mm)"
    if r["merged"]:
        s += f" · 같은 면 {r['merged']}개 합침"
    if r.get("absorbed"):
        s += f" · 작은 면 {r['absorbed']}개 이웃에 흡수"
    if r["small_removed"]:
        s += f" · 작은 면 {r['small_removed']}개 치움" + (f"(구멍 {r['filled']}개 채움)" if r["filled"] else "")
    return s


# ───────── 곡면 설계 화면에 끼우기 ─────────
def _inputs(GU, app, ins):
    out, seen = [], set()
    for r in ins:
        sub, whole = GU.resolve(app, r)
        x = whole if r.get("src") == "gsd" and whole is not None else sub   # 곡면 세트 쪽은 그 곡면 전체
        key = (r.get("src"), r.get("id"), r.get("pi")) if x is whole else id(x)
        if key in seen:
            continue
        seen.add(key); out.append(x)
    return out


def ask(app, defaults):
    """값 창(시험은 app._heal_answer 로 대신 답한다)."""
    if getattr(app, "_heal_answer", None) is not None:
        d = dict(defaults); d.update(app._heal_answer); return d
    from PySide6.QtWidgets import QDialog, QFormLayout, QDialogButtonBox, QDoubleSpinBox, QCheckBox
    dlg = QDialog(app); dlg.setWindowTitle(LABEL); fl = QFormLayout(dlg); ws = {}
    for k, name, lo, hi in (("tol", "메울 틈(mm)", 1e-4, 100), ("max_tol", "최대 틈(mm) — 작은 면 뺀 뒤 꿰매기에도", 1e-4, 100),
                            ("small_area", "작은 면 넓이(mm², 0 = 안 치움)", 0, 1e6)):
        w = QDoubleSpinBox(); w.setDecimals(4); w.setRange(lo, hi); w.setValue(float(defaults[k])); fl.addRow(name, w); ws[k] = w
    u = QCheckBox("같은 바탕 곡면 조각 합치기"); u.setChecked(bool(defaults["unify"])); fl.addRow(u); ws["unify"] = u
    ab = QCheckBox("작은 면은 이웃 면을 늘여 흡수(닫힌 모양 — 모따기 띠가 날카로운 모서리로)"); ab.setChecked(bool(defaults.get("absorb", True))); fl.addRow(ab); ws["absorb"] = ab
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); fl.addRow(bb)
    if dlg.exec() != QDialog.Accepted:
        return None
    return {k: (w.isChecked() if isinstance(w, QCheckBox) else w.value()) for k, w in ws.items()}


DEFAULTS = {"tol": 0.1, "max_tol": 1.0, "small_area": 1.0, "unify": True, "absorb": True}


def install(app=None):
    import hutia_gsd_ui as GU
    if not getattr(GU, "_heal2_installed", False):
        GU.OPS.setdefault(OP, LABEL)
        orig_run = GU.run_op

        def run_op(app_, o):
            if o["op"] != OP:
                return orig_run(app_, o)
            p = {**DEFAULTS, **o.get("params", {})}
            s, r = heal_plus(_inputs(GU, app_, o["inputs"]), float(p["tol"]), float(p["max_tol"]), float(p["small_area"]), bool(p["unify"]), bool(p["absorb"]))
            return s, text(r), ("ok" if r["closed"] or r["free_after"] < r["free_before"] else "warn")
        GU.run_op = run_op
        if OP not in GU.G_EDIT:
            GU.G_EDIT = tuple(GU.G_EDIT) + (OP,)
        GU.TIPS.setdefault(OP, "면 · 곡면을 고르세요(Ctrl, 꿰맨 곡면 하나도 됨) → 틈을 메우고 같은 면 조각 · 작은 면을 합친 한 껍질(닫히면 입체)")
        GU._heal2_installed = True
    if app is None or getattr(app, "_heal2_ui", False):
        return
    app._heal2_ui = True

    def run():
        sel = [r for r in GU.selection(app) if r["kind"] == "face"]
        if not sel:
            msg = "힐링: 면 · 곡면을 고르세요(Ctrl 로 여러 개, 꿰맨 곡면 하나만 골라도 됩니다)"
            app.statusBar().showMessage(msg)
            if getattr(app, "gsd_panel", None):
                app.gsd_panel.report.setText(msg)
            return None
        v = ask(app, DEFAULTS)
        if v is None:
            return None
        GU.show_panel(app)
        o = GU.add_op(app, OP, sel, v)
        return o
    app.heal2 = run
    p = getattr(app, "gsd_panel", None)
    if p is not None and "edit" in p.groups:   # 패널 「고치기」 묶음에 단추
        from PySide6.QtWidgets import QPushButton
        g = p.groups["edit"][1].layout(); n = g.count()
        b = QPushButton("힐링 ✚"); b.setToolTip(GU.TIPS[OP]); b.clicked.connect(lambda *_: run())
        g.addWidget(b, n // 3, n % 3); p.btn[OP] = b
    m = getattr(app, "gsd_edit_menu", None)
    if m is not None:
        a = m.addAction(LABEL + "…"); a.triggered.connect(lambda *_: run()); getattr(app, "gsd_tb_actions", {})[LABEL + "…"] = a
