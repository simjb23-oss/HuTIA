# 도면 「구멍 표」 · 「구멍 위치 치수(연속/병렬/누진)」 메뉴(곽두팔 2026-12-11) — 계산은 조태산 hutia_drawing_dims.part_sheet_plus.
#   기존 자동 도면(drawing)은 그대로 두고, 위 메뉴 「도면」(없으면 새로)에 항목을 더한다. PDF · PNG · SVG · DXF 로 저장.
from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox

MODES = [("구멍 표만", None), ("연속 치수 + 구멍 표", "chain"), ("병렬 치수 + 구멍 표", "baseline"), ("누진 치수(KS B 0001) + 구멍 표", "ordinate")]
ORIGINS = [("왼쪽 아래 구석", "corner"), ("외형 가운데", "center")]


def export(app, position_dims=None, hole_table=True, hole_origin="corner", path=None):
    import hutia_drawing as D
    import hutia_drawing_dims as DD
    s = app._cur_solid()
    if s is None:
        return None
    part = app.doc["parts"][app.cur_part]; name = part["name"]
    if not path:
        path, _ = QFileDialog.getSaveFileName(app, "구멍 표 도면", f"{name}_구멍표.pdf", "PDF (*.pdf);;PNG (*.png);;SVG (*.svg);;DXF (*.dxf)")
    if not path:
        return None
    orig, memo = D.project_both, {}

    def project_both(shape, direction, xdir, poly=None):  # part_sheet 와 평면도 자리 찾기가 같은 투상을 두 번 한다 — 한 번만
        k = (id(shape), tuple(direction), tuple(xdir), poly)
        if k not in memo:
            memo[k] = (shape, orig(shape, direction, xdir, poly))
        return memo[k][1]
    D.project_both = project_both
    app.statusBar().showMessage("구멍 표 도면 만드는 중…"); app.repaint()
    try:
        sh = DD.part_sheet_plus(s, hole_table=hole_table, position_dims=position_dims,
                                hole_origin=hole_origin, title="휴티아 도면", part_name=name, material=part.get("material", ""))
    finally:
        D.project_both = orig
    D.render(sh, path)
    n = len((sh.meta.get("hole_table") or {}).get("rows", [])) if isinstance(sh.meta.get("hole_table"), dict) else None
    app.statusBar().showMessage(f"구멍 표 도면 저장: {path}" + (f" · 구멍 {n}개" if n is not None else ""))
    return sh


def ask_and_export(app, position_dims=None):
    o, ok = QInputDialog.getItem(app, "구멍 기준점", "X · Y 를 잴 기준", [t for t, _ in ORIGINS], 0, False)
    if not ok:
        return
    try:
        export(app, position_dims, hole_origin=dict(ORIGINS)[o])
    except Exception as e:
        QMessageBox.warning(app, "구멍 표 도면", f"만들지 못함: {e}")


def install(app):
    if getattr(app, "_dims_menu", None) is not None:
        return app._dims_menu
    m = next((a.menu() for a in app.menuBar().actions() if a.menu() and "도면" in a.menu().title()), None)
    if m is None:
        m = app.menuBar().addMenu("도면")
    sub = m.addMenu("구멍 표 · 구멍 위치 치수"); sub.setToolTip("평면도 구멍마다 A1·B1 기호 + X·Y·지름·깊이 표, 위치 치수는 연속 · 병렬 · 누진 중 고름")
    for t, mode in MODES:
        sub.addAction(t, lambda mode=mode: ask_and_export(app, mode))
    app._dims_menu = sub
    return sub
