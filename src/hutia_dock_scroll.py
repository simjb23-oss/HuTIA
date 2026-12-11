# 옆 패널(도크) 글자 잘림 막기(박철중 2026-12-11, 심준보 「폰트 짤리는 거 있던데」)
#   조립 · 금형 점검 같은 패널은 단추 묶음이 길어(조립 약 1,750px) 화면이 작으면 단추가 눌려 글자 위아래가 잘리거나
#   창 아래가 화면 밖으로 밀린다. 도크 안 위젯을 세로 스크롤 칸에 넣어, 모자라면 눌리지 않고 스크롤이 생기게 한다.
#   표 · 트리처럼 스스로 스크롤하는 위젯이 바로 든 도크와 이미 스크롤 칸인 도크는 그대로 둔다.
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QDockWidget, QScrollArea, QAbstractScrollArea, QFrame

SKIP = ("부품 라이브러리",)


def wrap(dock):
    w = dock.widget()
    if w is None or isinstance(w, QAbstractScrollArea) or dock.windowTitle() in SKIP or getattr(dock, "_hutia_scroll", False):
        return False
    sa = QScrollArea(); sa.setWidgetResizable(True); sa.setFrameShape(QFrame.NoFrame)
    sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    sa.setObjectName("dock_scroll")
    dock.setWidget(sa); sa.setWidget(w); dock._hutia_scroll = True
    return True


def wrap_all(app):
    return sum(wrap(d) for d in app.findChildren(QDockWidget))


def install(app):
    wrap_all(app)
    QTimer.singleShot(0, lambda: wrap_all(app))     # 나중에 붙는 패널까지
    return True
