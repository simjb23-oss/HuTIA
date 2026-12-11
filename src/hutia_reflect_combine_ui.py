"""반사선 구배 · 솔리드 콤바인 단추(곽두팔 2026-12-11) — 계산은 주철민 hutia_reflect_combine.
install(app): 파트 작업대에 단추 2개 + 삽입 메뉴 항목. 두 번 불러도 한 번만."""
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QMessageBox, QToolButton

import hutia_reflect_combine  # noqa: F401  작업 종류 reflectdraft · combine

TR_RC = {"reflectdraft": ("반사선 구배", "Draft reflect line", "反射线拔模"),
         "combine": ("솔리드 콤바인", "Solid combine", "实体组合")}


def add_reflect(app):
    app.add_feature("reflectdraft")


def add_combine(app):
    pi = app.cur_part
    sks = app._feats_of(pi, ("sketch",))
    if len(sks) < 2:
        QMessageBox.information(app, "휴티아", "스케치가 두 개 있어야 합니다(서로 다른 평면에 그리세요)."); return None
    app.add_feature("combine", profile1=sks[-2]["id"], profile2=sks[-1]["id"])
    return app.doc["parts"][pi]["features"][-1]


def install(app):
    if getattr(app, "_rc_installed", False):
        return False
    app._rc_installed = True
    import hutia_app as H
    for k, v in TR_RC.items():
        H.TR.setdefault(k, v)
    have = {k for _, k in app.tool_btns}
    pages = {wk: app.tabs.widget(i) for i, wk in enumerate(app.wb_keys)}
    page = pages.get("wb_part")
    for key, glyph, fn in (("reflectdraft", "⟋", add_reflect), ("combine", "⧉", add_combine)):
        if page is not None and key not in have:
            hl = page.layout()
            at = next((i for i in range(hl.count()) if hl.itemAt(i).spacerItem() is not None), hl.count())
            b = QToolButton(); b.setIcon(app._icon(glyph)); b.setIconSize(QSize(30, 30)); b.setText(app.t(key))
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setAutoRaise(True); b.setMinimumWidth(62); b.setObjectName(key)
            b.clicked.connect(lambda _=False, f=fn: f(app))
            hl.insertWidget(at, b); app.tool_btns.append((b, key))
        m = getattr(app, "menus", {}).get("insert")
        if m is not None:
            m.addAction(app.t(key), lambda f=fn: f(app))
    return True
