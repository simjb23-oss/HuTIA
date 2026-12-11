# 휴티아 겹친 패널 탭 이름 안 잘리게(박철중 2026-12-11, 심준보 「글자 짤리는 거」)
#   QMainWindow 는 패널을 겹칠(tabify) 때마다 탭 막대를 새로 만들고, 새 막대는 기본이 「…」 줄임(ElideRight)이다.
#   hutia_gsd_ui._no_elide 는 곡면 패널을 열 때만 고쳐서, 그 뒤에 생긴 막대(조립 · 블렌더 · 역설계 …)는 「곡면 …」 「구조 …」로 잘렸다.
#   여기서는 막대가 생기는 순간(ChildPolished) 마다 줄임 끔 · 넘치면 화살표 · 늘리지 않음으로 맞춘다.
from PySide6.QtCore import QObject, QEvent, Qt
from PySide6.QtWidgets import QTabBar


def fix(tb, app=None):
    if app is not None and getattr(app, "tabs", None) is not None and tb is app.tabs.tabBar():
        return
    tb.setElideMode(Qt.ElideNone); tb.setUsesScrollButtons(True); tb.setExpanding(False)


class _Watch(QObject):
    def __init__(self, app):
        super().__init__(app); self.app = app

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.ChildPolished and isinstance(ev.child(), QTabBar):
            fix(ev.child(), self.app)
        return False


def install(app):
    if getattr(app, "_tabfix", None) is not None:
        return app._tabfix
    for tb in app.findChildren(QTabBar):
        if tb.parent() is app:
            fix(tb, app)
    app._tabfix = _Watch(app); app.installEventFilter(app._tabfix)
    return app._tabfix
