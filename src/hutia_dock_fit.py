# 휴티아 도크 탭 이름 잘림 고치기(능포동 트람프 2026-12-11) — install(app) 한 줄로 씌운다. 원본 파일은 고치지 않는다.
#   문제: 오른쪽 도크에 패널이 10개쯤 겹치면 탭이 창 폭보다 길어져 「◂ 공」처럼 스크롤 단추가 생기고 이름이 잘렸다.
#   고침: ① 도크 탭 줄은 스크롤 단추를 끄고 탭 여백을 줄인다(16 → 7px)
#         ② 그래도 모자라면 탭 이름을 짧은 이름(두 글자 안팎)으로 바꾸고, 전체 이름은 풍선 도움말로 보여 준다
#         ③ 넓어지면 전체 이름으로 되돌린다. 창 크기 · 패널 켜기 · 언어 바꿈 때마다 다시 맞춘다.
#         ⑤ 카티아식 오른쪽 단추줄(hutia_catia_shell)이 작업대에 따라 최소 996px 까지 커서 창이 1215px 밑으로 안 줄던 것 — 스크롤 영역에 담는다
#         ④ 창 최소 높이가 2037px · 최소 폭이 1337px 까지 커지던 것(곡면 설계 패널 높이 1766px 등) — 도크 패널을 스크롤 영역에 담는다
#   끄기: hutia_dock_fit.uninstall(app)
import re
from PySide6.QtCore import QObject, QEvent, QTimer, Qt
from PySide6.QtWidgets import QTabBar, QDockWidget, QScrollArea, QAbstractScrollArea, QFrame, QWidget

# 전체 이름 → 짧은 이름(한 · 영 · 中 에서 나온 것만 · 없으면 자동으로 줄임)
SHORT = {
    "금형 점검": "금형", "구조 해석": "해석", "곡면 설계": "곡면", "실시간 협업": "협업", "지식설계": "지식", "구배 분석": "구배",
    "부품 라이브러리": "부품", "메시 모델링(블렌더식)": "메시", "살두께 분석": "살두께", "FreeStyle": "Free", "역설계": "역설계", "스펙 트리": "트리", "속성": "속성",
    "Specification Tree": "Tree", "Properties": "Prop", "Machining": "CAM", "Analysis": "FEA", "Harness": "Wire",
    "特征树": "树", "属性": "属性", "加工": "加工", "结构分析": "分析", "布线": "布线",
}
PAD = 7            # 탭 좌우 여백(px) — 원래 16
PAD_SHORT = 4      # 이름을 줄였을 때
MAX_MIN_W = 380    # 패널 최소 폭 상한(px) — 창 최소 폭이 1337px 까지 커지던 것을 막는다
TAB_QSS = "QTabBar::tab{padding:5px %dpx;}"


def short_name(full: str) -> str:
    """짧은 이름. 목록에 없으면 괄호를 떼고 첫 낱말을 네 글자까지."""
    if full in SHORT:
        return SHORT[full]
    s = re.sub(r"[(（].*?[)）]", "", full).strip()
    s = s.split()[0] if s.split() else s
    return s[:4] if len(s) > 4 else s


class _Fit(QObject):
    def __init__(self, app):
        super().__init__(app)
        self.app = app; self.busy = False; self.pending = False; self.dirty = True; self.dead = False
        app.installEventFilter(self)
        for d in app.findChildren(QDockWidget):
            self._watch(d)
        self.timer = QTimer(self); self.timer.setSingleShot(True); self.timer.setInterval(0); self.timer.timeout.connect(self.refit)
        self.poll = QTimer(self); self.poll.setInterval(250); self.poll.timeout.connect(self.later); self.poll.start()   # Qt 가 탭 이름을 제목으로 되돌려도 0.25초 안에 다시 맞춘다
        self.later()

    def _watch(self, d):
        for sig in (d.windowTitleChanged, d.visibilityChanged, d.topLevelChanged, d.dockLocationChanged):
            sig.connect(lambda *_: self.later())

    def later(self):
        if self.dead:
            return
        if not self.pending:
            self.pending = True; self.timer.start()

    def eventFilter(self, o, e):
        t = e.type()
        if t in (QEvent.ChildAdded, QEvent.Resize, QEvent.Show) and not self.busy:   # LayoutRequest 는 우리가 만든 것이라 되먹임 → 안 받는다
            if t == QEvent.ChildAdded:
                c = e.child()
                if isinstance(c, QDockWidget):
                    self._watch(c)
            self.later()
        return False

    def dock_bars(self):
        """창에 직접 달린 탭 줄 = 겹친 도크의 탭 줄(작업대 탭 · 패널 안 탭은 아님)."""
        top = self.app.tabs.tabBar() if hasattr(self.app, "tabs") else None
        return [tb for tb in self.app.findChildren(QTabBar, options=Qt.FindDirectChildrenOnly) if tb is not top]

    def refit(self):
        self.pending = False
        if self.busy:
            return
        self.busy = True
        try:
            for d in self.app.findChildren(QDockWidget):
                self._scrollify(d)
            self._patch_shell()
            self._fit_all()
            if self.dirty:                          # 창 최소 크기가 옛 값(2037px)으로 남지 않게 레이아웃을 다시 계산
                self.dirty = False
                lay = self.app.layout()
                if lay is not None:
                    lay.invalidate(); lay.activate()
        finally:
            self.busy = False

    def _patch_shell(self):
        """hutia_catia_shell 의 fill_right 를 감싸, 만든 단추 상자를 스크롤 영역에 넣는다(원본 파일은 그대로)."""
        sh = getattr(self.app, "catia_shell", None)
        if sh is None or getattr(sh, "_fit_patched", False):
            return
        orig = sh.fill_right; sh._fit_patched = True; sh._fit_orig = orig

        def fill_right(i=None):
            r = sh.right
            if r is not None:                       # 지난번에 감싼 것을 풀어 원래 모양으로 돌려놓고 원본에 맡긴다
                sa = r.findChild(QScrollArea, "catia_grid_scroll")
                if sa is not None:
                    box = sa.takeWidget(); r.clear(); sa.deleteLater()
                    if box is not None:
                        r.addWidget(box)
            orig(i)
            self._wrap_right(sh)
        sh.fill_right = fill_right
        self._wrap_right(sh)

    def _wrap_right(self, sh):
        r = sh.right
        box = r.findChild(QWidget, "catia_grid") if r is not None else None
        if box is None or r.findChild(QScrollArea, "catia_grid_scroll") is not None:
            return
        self.dirty = True; r.clear()
        sa = QScrollArea(); sa.setObjectName("catia_grid_scroll"); sa.setWidgetResizable(True); sa.setFrameShape(QFrame.NoFrame)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); sa.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        sa.setStyleSheet("QScrollArea{background:transparent}QScrollArea>QWidget>QWidget{background:transparent}")
        sa.setWidget(box)
        sa.setFixedWidth(box.sizeHint().width() + sa.verticalScrollBar().sizeHint().width() + 2)
        sa.setMinimumHeight(120)
        r.addWidget(sa)

    def _scrollify(self, d):
        """도크 패널이 스크롤 영역이 아니면 감싼다 → 패널 최소 높이가 창 최소 높이를 밀어 올리지 않는다."""
        inner = d.widget()
        if isinstance(inner, QScrollArea) and inner.objectName() == "fit_scroll":
            w = min(inner._fit_inner.minimumSizeHint().width() + inner.verticalScrollBar().sizeHint().width() + 2, MAX_MIN_W)
            if getattr(inner, "_fit_minw", None) != w:           # 최소 폭은 패널이 원하는 만큼(글자가 안 잘리게) — 단 MAX_MIN_W 까지만, 그보다 좁으면 가로 스크롤
                inner._fit_minw = w; inner.setMinimumWidth(w); self.dirty = True
            return
        if inner is None or isinstance(inner, QAbstractScrollArea) or getattr(inner, "_fit_wrapped", False):
            return
        sa = QScrollArea(); sa.setWidgetResizable(True); sa.setFrameShape(QFrame.NoFrame)
        sa.setObjectName("fit_scroll"); sa._fit_inner = inner
        self.dirty = True
        d.setWidget(sa)           # 기존 패널은 sa 안으로 옮겨진다
        sa.setWidget(inner); inner._fit_wrapped = True

    def _fit_all(self):
        """탭 이름은 Qt 가 도크 제목(windowTitle)에서 늘 새로 읽어 오므로, 탭 글자가 아니라 도크 제목을 바꾼다."""
        docks = [d for d in self.app.findChildren(QDockWidget) if d.windowTitle()]
        by_title = {}
        for d in docks:
            t = d.windowTitle()
            if d.property("fit_short") != t:         # 우리가 줄인 이름이 아니면 = 새 전체 이름(언어를 바꾼 경우도 여기)
                d.setProperty("fit_full", t)
            by_title[t] = d
        tabbed = set()
        for tb in self.dock_bars():
            if tb.usesScrollButtons():
                tb.setUsesScrollButtons(False)
            tb.setElideMode(Qt.ElideNone); tb.setExpanding(False)
            ds = [by_title.get(tb.tabText(i)) for i in range(tb.count())]
            fulls = [d.property("fit_full") if d is not None else tb.tabText(i) for i, d in enumerate(ds)]
            fm = tb.fontMetrics()
            need = sum(fm.horizontalAdvance(f) + 2 * PAD + 4 for f in fulls)
            use_short = need > max(420, int(self.app.width() * 0.42))   # 탭 줄 최소 폭이 도크 폭을 밀어내므로 지금 폭이 아니라 창 폭의 일부를 예산으로
            qss = TAB_QSS % (PAD_SHORT if use_short else PAD)
            if tb.styleSheet() != qss:
                tb.setStyleSheet(qss); self.dirty = True
            for i, (d, f) in enumerate(zip(ds, fulls)):
                if tb.tabToolTip(i) != f:
                    tb.setTabToolTip(i, f)
                if d is None:
                    continue
                tabbed.add(d)
                want = short_name(f) if use_short else f
                d.setProperty("fit_short", want if use_short else None)
                if d.windowTitle() != want:
                    d.setWindowTitle(want)
        for d in docks:                              # 탭에 안 든 도크(떼어 낸 것 · 혼자인 것)는 전체 이름
            if d not in tabbed and d.property("fit_short") is not None:
                d.setProperty("fit_short", None)
                if d.windowTitle() != d.property("fit_full"):
                    d.setWindowTitle(d.property("fit_full"))


def install(app):
    """app = Hutia 창. 한 번만 씌워진다."""
    if getattr(app, "_dock_fit", None) is None:
        app._dock_fit = _Fit(app)
    return app._dock_fit


def uninstall(app):
    f = getattr(app, "_dock_fit", None)
    if f is None:
        return
    f.dead = True; app.removeEventFilter(f); f.poll.stop()
    for tb in f.dock_bars():
        tb.setStyleSheet(""); tb.setUsesScrollButtons(True)
    sh = getattr(app, "catia_shell", None)
    if sh is not None and getattr(sh, "_fit_patched", False):
        r = sh.right; sa = r.findChild(QScrollArea, "catia_grid_scroll") if r is not None else None
        if sa is not None:
            box = sa.takeWidget(); r.clear(); sa.deleteLater(); r.addWidget(box)
        sh.fill_right = sh._fit_orig; sh._fit_patched = False
    for d in app.findChildren(QDockWidget):
        sa = d.widget()
        if isinstance(sa, QScrollArea) and sa.objectName() == "fit_scroll":
            inner = sa._fit_inner; sa.takeWidget(); d.setWidget(inner); inner._fit_wrapped = False
    app._dock_fit = None
    f.deleteLater()
