# 곡면 설계 보강 화면(곽두팔 2026-12-11) — 동료 모듈을 앱 메뉴에 붙인다. 원본 hutia_gsd_ui 는 고치지 않는다.
#   김춘배 hutia_heal(힐링 · 곡면 꿰매기) · hutia_gsd_more4(연결 곡선 · 축별 크기 · 구 곡면 · 원통 곡면) — 각자 install() 이 run_op 를 감싼다.
#   조태산 hutia_axis_system — 작업 「axis」(좌표계, 「삽입」 메뉴) · hutia_gsd.spiral(평면 나선, 여기서 run_op 에 "spiral" 을 더한다).
#   조태산 hutia_gsd_combine — 조합 곡선(combine: 곡선 2개) · 척추선(spine: 평면 · 점 여러 개). 여기서 run_op 에 더한다.
#   단추는 곡면 설계 도구 줄의 펼침 메뉴(만들기 · 선 · 점 · 평면 · 고치기)에 들어간다. 값은 작은 창으로 묻고, 만든 뒤엔 트리의 「값 고치기」로 바꾼다.
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog, QFormLayout, QDialogButtonBox, QDoubleSpinBox, QComboBox, QCheckBox
import hutia_gsd_ui as GU
import hutia_gsd as G

SPIRAL_MODES = [("바퀴 수 + 끝 반지름", "angle_radius"), ("바퀴 수 + 피치", "angle_pitch"), ("끝 반지름 + 피치", "radius_pitch")]


def ask(app, title, fields):
    """작은 값 창. fields = [(키, 이름, 기본값, 범위|고를 것|None)]. 취소하면 None. (시험에서는 app._extra_answer 로 대신 답한다)"""
    if getattr(app, "_extra_answer", None) is not None:
        a = dict(app._extra_answer); return {k: a.get(k, d) for k, _, d, _ in fields}
    dlg = QDialog(app); dlg.setWindowTitle(title); fl = QFormLayout(dlg); ws = {}
    for k, name, d, rng in fields:
        if isinstance(d, bool):
            w = QCheckBox(); w.setChecked(d)
        elif isinstance(rng, list):
            w = QComboBox()
            for t, v in rng:
                w.addItem(t, v)
            w.setCurrentIndex(max(0, w.findData(d)))
        else:
            w = QDoubleSpinBox(); w.setDecimals(3); w.setRange(*(rng or (-1e6, 1e6))); w.setValue(float(d))
        fl.addRow(name, w); ws[k] = w
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); fl.addRow(bb)
    if dlg.exec() != QDialog.Accepted:
        return None
    out = {}
    for k, w in ws.items():
        out[k] = w.isChecked() if isinstance(w, QCheckBox) else w.currentData() if isinstance(w, QComboBox) else w.value()
    return out


def _say(app, t):
    app.statusBar().showMessage(t)
    if getattr(app, "gsd_panel", None) is not None:
        try:
            app.gsd_panel.report.setText(t)
        except Exception:
            pass


def _spiral_run(orig_run):
    def run_op(app_, o):
        if o["op"] != "spiral":
            return orig_run(app_, o)
        p = o.get("params", {}); center, normal, xdir = (0, 0, 0), (0, 0, 1), (1, 0, 0)
        for r in o["inputs"]:   # 평면(면) 하나 → 그 면 위에, 점 하나 → 그 점이 중심
            x = GU.resolve(app_, r)[0]
            if r["kind"] == "face":
                c = x.Center(); n = x.normalAt(); center, normal = (c.x, c.y, c.z), (n.x, n.y, n.z)
                if r.get("pos"):
                    center = tuple(r["pos"])
            elif r["kind"] == "vertex":
                center = (x.X, x.Y, x.Z)
        s = G.spiral(float(p.get("r0", 5)), p.get("mode", "angle_radius"), r1=p.get("r1"), turns=p.get("turns"), pitch=p.get("pitch"),
                     center=center, normal=normal, xdir=xdir, start=float(p.get("start", 0)), cw=bool(p.get("cw", False)))
        return s, f"평면 나선 · 길이 {s.Length():.1f} mm"
    return run_op


def _combine_run(orig_run):
    def run_op(app_, o):
        if o["op"] not in ("combine", "spine"):
            return orig_run(app_, o)
        import hutia_gsd_combine as GC
        p = o.get("params", {})
        if o["op"] == "combine":
            cs = [GU.resolve(app_, r)[0] for r in o["inputs"] if r["kind"] == "edge"]
            if len(cs) != 2:
                raise RuntimeError("조합 곡선: 곡선(모서리) 두 개를 고르세요")
            d = [tuple(p[k]) if p.get(k) else None for k in ("d1", "d2")]
            s = GC.combine(cs[0], cs[1], d[0], d[1])
            return s, f"조합 곡선 · 길이 {sum(e.Length() for e in s.Edges()):.1f} mm"
        planes, pts = [], []
        for r in o["inputs"]:
            x = GU.resolve(app_, r)[0]
            if r["kind"] == "face":
                c = x.Center(); n = x.normalAt(c)
                planes.append(((c.x, c.y, c.z), (n.x, n.y, n.z)))
            elif r["kind"] == "vertex":
                pts.append((x.X, x.Y, x.Z))
        s = GC.spine(planes=planes or None, points=None if planes else (pts or None))
        return s, f"척추선 · 길이 {s.Length():.1f} mm"
    return run_op


def install(app):
    if getattr(app, "_gsd_extra_installed", False):
        return
    app._gsd_extra_installed = True
    import hutia_heal, hutia_gsd_more4
    hutia_heal.install(app); hutia_gsd_more4.install(app)
    if not getattr(GU, "_spiral_installed", False):
        GU.OPS.setdefault("spiral", "평면 나선"); GU.run_op = _spiral_run(GU.run_op); GU._spiral_installed = True
        if "spiral" not in GU.WIRE_OPS:
            GU.WIRE_OPS = tuple(GU.WIRE_OPS) + ("spiral",)

    if not getattr(GU, "_combine_installed", False):
        GU.OPS.setdefault("combine", "조합 곡선"); GU.OPS.setdefault("spine", "척추선")
        GU.run_op = _combine_run(GU.run_op); GU._combine_installed = True
        GU.WIRE_OPS = tuple(GU.WIRE_OPS) + tuple(k for k in ("combine", "spine") if k not in GU.WIRE_OPS)

    def go(op, inputs, params):
        GU.show_panel(app); o = GU.add_op(app, op, inputs, params); app.refresh_view()
        b = app.gsd_built.get(o["id"], (None, ""))
        _say(app, f"{GU.OPS.get(op, op)} {o['name']}: {b[1]}" if b[0] is not None else f"⚠ {GU.OPS.get(op, op)}: {b[1]}")
        return o

    def sel():
        s = GU.selection(app)
        return s, [r for r in s if r["kind"] == "edge"], [r for r in s if r["kind"] == "face"], [r for r in s if r["kind"] == "vertex"]

    def sphere():
        _, E, F, V = sel(); c = V[0] if V else None
        v = ask(app, "구 곡면", [("r", "반지름", 10.0, (0.001, 1e5)), ("lat1", "위도 시작(°)", -90.0, (-90, 90)), ("lat2", "위도 끝(°)", 90.0, (-90, 90)),
                              ("lon1", "경도 시작(°)", 0.0, (0, 360)), ("lon2", "경도 끝(°)", 360.0, (0, 360))])
        if v is None: return None
        prm = dict(v)
        if c is not None and c.get("pos"):
            prm["center"] = list(c["pos"])
        return go("sphere", [], prm)

    def cylinder():
        _, E, F, V = sel()
        v = ask(app, "원통 곡면", [("r", "반지름", 10.0, (0.001, 1e5)), ("l1", "축 + 쪽 길이", 20.0, (0, 1e5)), ("l2", "축 − 쪽 길이", 0.0, (0, 1e5)), ("angle", "각도(°)", 360.0, (0.1, 360))])
        if v is None: return None
        prm = dict(v)
        if V and V[0].get("pos"):
            prm["point"] = list(V[0]["pos"])
        return go("cylinder", [], prm)

    def connect():
        _, E, F, V = sel()
        if len(E) < 2:
            _say(app, "연결 곡선: 이을 곡선(모서리) 두 개를 끝 가까이에서 차례로 고르세요(Ctrl)"); return None
        v = ask(app, "연결 곡선", [("cont", "이음(시작)", "G1", [("G0 점", "G0"), ("G1 접선", "G1"), ("G2 곡률", "G2")]), ("cont2", "이음(끝)", "G1", [("G0 점", "G0"), ("G1 접선", "G1"), ("G2 곡률", "G2")]),
                                 ("t1", "장력(시작)", 1.0, (0.05, 10)), ("t2", "장력(끝)", 1.0, (0.05, 10))])
        if v is None: return None
        prm = dict(v); prm["near1"] = list(E[0]["pos"]) if E[0].get("pos") else None; prm["near2"] = list(E[1]["pos"]) if E[1].get("pos") else None
        return go("connect", E[:2], prm)

    def affinity():
        s, E, F, V = sel(); objs = [r for r in s if r["kind"] in ("face", "edge")]
        if not objs:
            _say(app, "축별 크기: 바꿀 모양(면이나 모서리 하나 — 그 전체가 바뀜)을 고르세요"); return None
        v = ask(app, "축별 크기(Affinity)", [("sx", "X 배율", 1.0, (0.001, 1000)), ("sy", "Y 배율", 1.0, (0.001, 1000)), ("sz", "Z 배율", 1.0, (0.001, 1000))])
        if v is None: return None
        return go("affinity", objs[:1], dict(v))

    def heal():
        s, E, F, V = sel()
        if len(F) < 2:
            _say(app, "힐링: 꿰맬 면 · 곡면을 두 개 이상 고르세요(Ctrl)"); return None
        v = ask(app, "힐링(Healing)", [("tol", "허용 틈(mm)", 0.1, (1e-4, 100)), ("max_tol", "최대 틈(mm)", 1.0, (1e-4, 100))])
        if v is None: return None
        return go("heal", F, dict(v))

    def sew():
        s, E, F, V = sel()
        if len(F) != 2:
            _say(app, "곡면 꿰매기: 입체(부품)의 면 하나 → 꿰맬 곡면 하나, 차례로 두 개를 고르세요(Ctrl)"); return None
        at = list(F[1]["pos"]) if F[1].get("pos") else [0, 0, 0]
        v = ask(app, "곡면 꿰매기(Sew Surface)", [("x", "기준점 X(입체 안이면 덜어 냄 · 밖이면 채움)", at[0], None), ("y", "기준점 Y", at[1], None), ("z", "기준점 Z", at[2], None)])
        if v is None: return None
        return go("sew", F[:2], {"at": [v["x"], v["y"], v["z"]]})

    def spiral():
        s, E, F, V = sel()
        v = ask(app, "평면 나선(Spiral)", [("mode", "방식", "angle_radius", SPIRAL_MODES), ("r0", "시작 반지름", 5.0, (0, 1e5)), ("r1", "끝 반지름", 30.0, (0, 1e5)),
                                        ("turns", "바퀴 수", 3.0, (0.01, 1000)), ("pitch", "피치(한 바퀴에 늘어나는 반지름)", 5.0, (-1e4, 1e4)),
                                        ("start", "시작각(°)", 0.0, (-360, 360)), ("cw", "시계 방향", False, None)])
        if v is None: return None
        return go("spiral", (F[:1] or V[:1]), dict(v))

    def combine():
        _, E, F, V = sel()
        if len(E) != 2:
            _say(app, "조합 곡선: 서로 다른 평면에 놓인 곡선 두 개(예: 정면도 윤곽 · 평면도 윤곽)를 고르세요(Ctrl)"); return None
        return go("combine", E, {})

    def spine():
        _, E, F, V = sel()
        if len(F) >= 2:
            return go("spine", F, {})
        if len(V) >= 2:
            return go("spine", V, {})
        _say(app, "척추선: 지날 평면(면) 두 개 이상, 또는 점 두 개 이상을 차례로 고르세요(Ctrl)"); return None

    app.gsd_extra = {"sphere": sphere, "cylinder": cylinder, "connect": connect, "affinity": affinity, "heal": heal, "sew": sew, "spiral": spiral, "combine": combine, "spine": spine}
    for menu, items in ((getattr(app, "gsd_make_menu", None), (("sphere", "구 곡면"), ("cylinder", "원통 곡면"), ("connect", "연결 곡선"))),
                        (getattr(app, "gsd_wire_menu", None), (("spiral", "평면 나선"), ("combine", "조합 곡선"), ("spine", "척추선"))),
                        (getattr(app, "gsd_edit_menu", None), (("heal", "힐링"), ("sew", "곡면 꿰매기"), ("affinity", "축별 크기")))):
        if menu is None:
            continue
        menu.addSeparator()
        for k, t in items:
            a = menu.addAction(t); a.triggered.connect(lambda *_, f=app.gsd_extra[k]: f()); app.gsd_tb_actions[t] = a

    def add_axis_menu():   # 「삽입」 메뉴는 hutia_catia_ui 가 나중에 만든다 — 한 틈 뒤에 붙인다
        for act in app.menuBar().actions():
            if act.menu() is not None and act.text() == "삽입":
                a = act.menu().addAction("좌표계(Axis System)", lambda: app.add_feature("axis"))
                a.setToolTip("원점 · X 방향 · Y 방향 · 돌림으로 좌표계 — 그 XY · YZ · ZX 평면을 스케치 평면 · 기준면으로 고를 수 있음(조태산)")
                app.acts["axis_system"] = a; return
        a = app.menus["edit"].addAction("좌표계(Axis System)", lambda: app.add_feature("axis")); app.acts["axis_system"] = a
    QTimer.singleShot(0, add_axis_menu)
