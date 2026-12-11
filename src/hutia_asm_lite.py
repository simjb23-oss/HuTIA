# 휴티아 큰 조립 가볍게 열기 — 곡면만 있는 껍질 부품은 열 때 읽지 않는다 (박철중 2026-12-11, 곽두팔 기능 채우기 ③)
#   STEP 들이기(hutia_step_cache)가 고체 없는 부품에 part["shape_note"] = "곡면만(고체 없음)" 등을 단다.
#   그런 부품은 화면에도 안 나오는데 열 때 BRep 읽기만 시간을 먹는다(H410: COMPOUND.4 40MB · 블록 29 01).
#   → rebuild_doc 에서 그 부품은 (None, {}, {}) 로 두고 part["_shell_skipped"] = True 로 표시한다.
#   doc["show_shells"] = True 이면 원래대로 읽는다(보기 › 「껍질 부품 보이기」 단추가 이 값을 바꾼다).
#   또 hutia_dispcache.fingerprint 를 경계 상자 없는 판으로 바꾼다 — 상자 계산(BRepBndLib)이 H410 에서 0.4~0.6초였다.
#     대신 꼭짓점 · 모서리 · 면 개수와 꼭짓점 전체에서 고르게 뽑은 256 개 좌표(+자리)를 쓴다(앞 256 개만 보던 것보다 더 넓게 본다).
#   끼우기: hutia_app 의 hutia_dispcache 줄 뒤에
#       import hutia_asm_lite; hutia_asm_lite.install(self)
import hutia_model as M

_orig = None        # 원래 M.rebuild_doc
_orig_part = None   # 원래 M.rebuild(부품 하나)
_orig_fp = [None]   # 원래 hutia_dispcache.fingerprint
_on = [False]       # 지금 rebuild_doc 이 껍질을 건너뛰는 중인가


def is_shell(part):
    return bool(part.get("shape_note")) and not part.get("external")


def skip_on(doc):
    return not doc.get("show_shells", False)


def _rebuild_part(part, *a, **k):
    if _on[0] and is_shell(part):
        part["_shell_skipped"] = True
        return None, {}, {}
    part.pop("_shell_skipped", None)
    return _orig_part(part, *a, **k)


def _rebuild_doc(doc):
    # 부품 목록 · 번호는 그대로 둔다(구속이 번호로 부품을 찾음) — 부품 하나 만들기에서만 껍질을 건너뛴다
    _on[0] = skip_on(doc)
    try:
        return _orig(doc)
    finally:
        _on[0] = False


def fingerprint(shape, faces, sag, ang):
    """경계 상자 없는 모양 지문. 같은 모양 · 같은 자리면 같고, 어느 꼭짓점이 옮겨도 대개 달라진다."""
    import hashlib
    import numpy as np
    from OCP.TopTools import TopTools_IndexedMapOfShape
    from OCP.TopExp import TopExp
    from OCP.TopAbs import TopAbs_VERTEX, TopAbs_EDGE
    from OCP.TopoDS import TopoDS
    from OCP.BRep import BRep_Tool
    import hutia_dispcache as D
    vm = TopTools_IndexedMapOfShape(); TopExp.MapShapes_s(shape.wrapped, TopAbs_VERTEX, vm)
    n = vm.Extent(); ne = D._count(shape, TopAbs_EDGE)
    idx = np.unique(np.linspace(1, n, min(n, 256)).astype(int)) if n else []
    co = np.array([BRep_Tool.Pnt_s(TopoDS.Vertex_s(vm.FindKey(int(i)))).Coord() for i in idx], float).round(5)
    h = hashlib.sha1()
    h.update(f"lite1|{D.VER}|{len(faces)}|{n}|{ne}|{sag:.6g}|{ang:.6g}|".encode())
    h.update(co.tobytes())
    return h.hexdigest()[:24]


def skipped(doc):
    return [p["name"] for p in doc["parts"] if p.get("_shell_skipped")]


def toggle(app):
    app.doc["show_shells"] = not app.doc.get("show_shells", False)
    app.rebuild_all()
    return app.doc["show_shells"]


def install(app=None):
    global _orig, _orig_part
    if _orig is None:
        _orig, _orig_part = M.rebuild_doc, M.rebuild
        M.rebuild_doc, M.rebuild = _rebuild_doc, _rebuild_part
        try:
            import hutia_dispcache as D
            _orig_fp[0] = D.fingerprint; D.fingerprint = fingerprint
        except Exception:
            pass
    if app is not None:
        try:
            from PySide6.QtGui import QAction
            menu = getattr(app, "menus", {}).get("view")
            if menu is not None:
                act = QAction("껍질 부품 보이기(곡면만 있는 부품)", app, checkable=True)
                act.toggled.connect(lambda on: (app.doc.__setitem__("show_shells", on), app.rebuild_all()))
                menu.addAction(act); app._shell_action = act
        except Exception:
            pass
    return True


def uninstall():
    global _orig, _orig_part
    if _orig is not None:
        M.rebuild_doc, M.rebuild = _orig, _orig_part; _orig = _orig_part = None
        if _orig_fp[0] is not None:
            import hutia_dispcache as D
            D.fingerprint = _orig_fp[0]; _orig_fp[0] = None
