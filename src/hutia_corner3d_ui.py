"""3D 코너 메뉴(곽두팔 2026-12-11) — 계산은 조태산 hutia_corner3d.
곡면 설계 › 선 › 「3D 코너」: 곡선(모서리) 2개 + 반지름 R → 호(잘라 이으면 한 줄). install(app) 은 hutia_gsd_extra_ui 다음에."""
import hutia_gsd_ui as GU
import hutia_corner3d as C3
from hutia_gsd_extra_ui import ask, _say


def _run(orig_run):
    def run_op(app_, o):
        if o["op"] != "corner3d":
            return orig_run(app_, o)
        p = o.get("params", {})
        cs = [GU.resolve(app_, r)[0] for r in o["inputs"] if r["kind"] == "edge"]
        if len(cs) != 2:
            raise RuntimeError("3D 코너: 곡선(모서리) 두 개를 고르세요")
        r = float(p.get("r", 5.0)); trim = bool(p.get("trim", True))
        res = C3.corner3d(cs[0], cs[1], r, trim)
        s = res["wire"] if trim and res.get("wire") is not None else res["arc"]
        msg = f"3D 코너 R{r:g} · 호 길이 {res['arc'].Length():.2f} mm"
        if res.get("err", 0) > 0.01:
            msg += f" · 접선 어긋남 {res['err']:.2f}°"
        return s, msg
    return run_op


def make(app, refs, r=5.0, trim=True):
    GU.show_panel(app)
    o = GU.add_op(app, "corner3d", refs[:2], {"r": float(r), "trim": bool(trim)})
    app.refresh_view()
    b = app.gsd_built.get(o["id"], (None, ""))
    _say(app, f"3D 코너 {o['name']}: {b[1]}" if b[0] is not None else f"⚠ 3D 코너: {b[1]}")
    return o


def dialog(app):
    E = [r for r in GU.selection(app) if r["kind"] == "edge"]
    if len(E) != 2:
        _say(app, "3D 코너: 만나는 곡선(모서리) 두 개를 차례로 고르세요(Ctrl)"); return None
    v = ask(app, "3D 코너(Corner)", [("r", "반지름 R", 5.0, (1e-4, 1e5)), ("trim", "두 곡선을 잘라 한 줄로 잇기", True, None)])
    if v is None:
        return None
    return make(app, E, **v)


def install(app):
    if getattr(app, "_corner3d_ui_installed", False):
        return False
    app._corner3d_ui_installed = True
    if not getattr(GU, "_corner3d_installed", False):
        GU.OPS.setdefault("corner3d", "3D 코너"); GU.run_op = _run(GU.run_op); GU._corner3d_installed = True
        if "corner3d" not in GU.WIRE_OPS:
            GU.WIRE_OPS = tuple(GU.WIRE_OPS) + ("corner3d",)
    m = getattr(app, "gsd_wire_menu", None)
    if m is not None:
        a = m.addAction("3D 코너"); a.triggered.connect(lambda *_: dialog(app))
        if hasattr(app, "gsd_tb_actions"):
            app.gsd_tb_actions["3D 코너"] = a
    return True
