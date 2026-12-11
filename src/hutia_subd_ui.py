"""서브디비전 곡면 메뉴(곽두팔 2026-12-11) — 계산은 김춘배 hutia_subd.
곡면 설계 › 만들기 › 「서브디비전 곡면」: 상자 · 원통 케이지 + 나누기 단계 → 매끈한 입체. install(app) 은 hutia_gsd_extra_ui 다음에."""
import hutia_gsd_ui as GU
import hutia_subd as SD
from hutia_gsd_extra_ui import ask, _say

SHAPES = [("상자", "box"), ("원통", "cylinder")]


def make(app, shape="box", lx=60.0, ly=40.0, lz=30.0, r=20.0, h=40.0, n=8, level=3):
    cage = SD.Cage.box(lx, ly, lz, (0, 0, 0)) if shape == "box" else SD.Cage.cylinder(r, h, int(n))
    GU.show_panel(app)
    o = GU.add_op(app, "subd", [], {"cage": cage.to_dict(), "level": int(level), "solid": True})
    app.refresh_view()
    b = app.gsd_built.get(o["id"], (None, ""))
    _say(app, f"서브디비전 곡면 {o['name']}: {b[1]}" if b[0] is not None else f"⚠ 서브디비전 곡면: {b[1]}")
    return o


def dialog(app):
    v = ask(app, "서브디비전 곡면(Subdivision)", [("shape", "시작 모양", "box", SHAPES),
                                              ("lx", "상자 X", 60.0, (0.1, 1e5)), ("ly", "상자 Y", 40.0, (0.1, 1e5)), ("lz", "상자 Z", 30.0, (0.1, 1e5)),
                                              ("r", "원통 반지름", 20.0, (0.1, 1e5)), ("h", "원통 높이", 40.0, (0.1, 1e5)), ("n", "원통 둘레 칸 수", 8, (3, 64)),
                                              ("level", "나누기 단계(1~4)", 3, (1, 4))])
    if v is None:
        return None
    return make(app, **v)


def install(app):
    if getattr(app, "_subd_ui_installed", False):
        return False
    app._subd_ui_installed = True
    SD.install(app)
    m = getattr(app, "gsd_make_menu", None)
    if m is not None:
        a = m.addAction("서브디비전 곡면"); a.triggered.connect(lambda *_: dialog(app))
        if hasattr(app, "gsd_tb_actions"):
            app.gsd_tb_actions["서브디비전 곡면"] = a
    return True
