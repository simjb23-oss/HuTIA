# 휴티아 카티아 V5식 화면 껍데기(고동일 2026-12-11) — 설계 00 · 05 를 코드로.
#   install(app) 한 줄로 씌운다. 기존 파일은 고치지 않고, 기존 탭 단추를 그대로 눌러 주는 「겉옷」만 입힌다.
#   · 오른쪽 세로 2열 단추줄(작업대를 바꾸면 05 묶음대로 갈아 끼움, 누르면 기존 탭 단추 click())
#   · 스펙 트리를 3D 위에 겹치기 · 오른쪽 위 나침반(그리기만) + 작업대 아이콘(누르면 시작 메뉴)
#   · 아래 보기 단추줄 · 명령칸(말로 고치기 · AI 에게)은 원래 아래 줄 그대로 · 파랑→흰 그라데이션 배경
#   · 도구 → 「카티아식 화면」 켜고 끄기(QSettings opt/catia_shell, 기본 켬). 끄면 지금 화면 그대로 돌아감.
from PySide6.QtCore import Qt, QSize, QByteArray, QObject, QEvent, QPoint
from PySide6.QtGui import QIcon, QPixmap, QPainter, QAction
from PySide6.QtWidgets import (QToolBar, QToolButton, QWidget, QGridLayout, QFrame, QLabel, QMenu, QSizePolicy)
from PySide6.QtSvg import QSvgRenderer
import hutia_icons as I

VIEW_KEYS = ("front", "top", "side", "iso", "sel_face", "sel_edge", "sel_vert")
BG_TOP, BG_BOTTOM = (0x5f / 255, 0x7f / 255, 0xae / 255), (0xe8 / 255, 0xed / 255, 0xf5 / 255)

# 설계 05 의 묶음(작업대 키 → [(묶음, [단추 키…])]). 여기에 없는 단추는 「그 밖」 묶음으로 맨 아래에.
GROUPS = {
    "wb_sketch": [("스케치", ["sketch_new", "sketch_face"]), ("기준", ["datum", "params"]), ("모양", ["rect", "circle"])],
    "wb_part": [("스케치", ["sketch_new"]), ("덩어리", ["pad_sk", "pocket", "rev_sk", "pd_groove", "sweep", "loft", "hole", "pd_thread_hole", "rib", "screw"]),
                ("다듬기", ["fillet", "pd_vfillet", "chamfer", "draft", "pd_draft_map", "shell", "vshell", "pd_thickness", "pd_remove_face"]),
                ("사출", ["mrib", "mboss", "snap"]), ("패턴 · 옮기기", ["lpattern", "cpattern", "mirror", "upattern", "move_body"]),
                ("보강", ["split", "remove_lump"]), ("기준", ["datum", "datum_point", "datum_axis", "params"])],
    "wb_asm": [("부품", ["add_part", "import_step", "ext_add", "inst_add"]), ("구속", ["coax", "stack", "offset", "seat"]),
               ("움직임", ["motion"]), ("검사", ["interf", "section"]), ("갱신", ["ext_load", "ext_unload"])],
    "wb_sheet": [("판", ["sm_new", "sm_flange"]), ("전개", ["sm_flat", "sm_check"])],
    "wb_draw": [("시트", ["drafting"]), ("뷰", ["draw_asm"]), ("표", ["bom"]), ("내보내기", ["draw_pdf", "draw_dxf", "asm_step"])],
    "wb_surf": [("만들기", ["skin"]), ("다듬기", ["g2fillet"]), ("품질", ["curv", "zebra", "cont", "surf_clear"]), ("예제", ["cover_demo"])],
}
# 기존 단추 키 → 아이콘 이름(ICON_MAP 에 없는 것만)
EXTRA_ICON = {"move_body": "movebody", "remove_lump": "removelump", "datum_point": "refpoint", "datum_axis": "refaxis",
              "pd_groove": "groove", "pd_thread_hole": "hole", "pd_vfillet": "fillet", "pd_thickness": "thick", "pd_draft_map": "draftanalysis",
              "pd_remove_face": "removelump", "pd_pc_make": "powercopy", "pd_mb_body": "newcomp", "pd_mb_bool": "boolean", "pd_mb_pub": "existing",
              "pdm_split": "split", "pdm_upattern": "upattern", "pdm_move_body": "movebody", "pdm_remove_lump": "removelump",
              "pdm_datum_point": "refpoint", "pdm_datum_axis": "refaxis"}

COMPASS_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" width="110" height="110" viewBox="0 0 110 110">'
               '<path d="M55 70 L20 88 L55 104 L90 88 Z" fill="#e8b23a" fill-opacity=".55" stroke="#7a5000"/>'
               '<g stroke="#3b3b3b" stroke-width="2.2"><line x1="55" y1="70" x2="55" y2="12"/><line x1="55" y1="70" x2="16" y2="86"/><line x1="55" y1="70" x2="94" y2="86"/></g>'
               '<circle cx="55" cy="10" r="5" fill="#ff7a00" stroke="#333"/><path d="M30 60 A30 12 0 0 1 80 60" fill="none" stroke="#3b3b3b" stroke-width="2"/>'
               '<text x="60" y="22" font-size="11" font-weight="700" font-family="Arial">z</text><text x="8" y="92" font-size="11" font-weight="700" font-family="Arial">x</text>'
               '<text x="96" y="92" font-size="11" font-weight="700" font-family="Arial">y</text></svg>')

TREE_QSS = ("QTreeWidget{background:transparent;border:none;color:#000;font-size:9pt}"
            "QTreeWidget::item{padding:1px 2px}QTreeWidget::item:selected{background:#ff9f2e;color:#000;border:1px dotted #333}"
            "QTreeWidget::branch{background:transparent}")
BAR_QSS = ("QToolBar#catia_right,QToolBar#catia_bottom{background:#ece9e2;border:none;spacing:1px}"
           "QToolButton{border:1px solid transparent;border-radius:2px;padding:2px}"
           "QToolButton:hover{background:#ffe8a6;border-color:#e3a21a}QToolButton:pressed{background:#ffd27a}")


WIN_QSS = ("QMenuBar{background:#f0f0f0;color:#000;border-bottom:1px solid #b9b9b9}QMenuBar::item{background:transparent;color:#000;padding:3px 9px}"
           "QMenuBar::item:selected{background:#cce4f7;border:1px solid #99c9ef}"
           "QStatusBar{background:#ece9e2;color:#000;border-top:1px solid #a9a59b}QToolBar{background:#ece9e2;border:none}")


def svg_pixmap(svg, size, dpr=1.0):
    r = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pm = QPixmap(int(size * dpr), int(size * dpr)); pm.fill(Qt.transparent)
    p = QPainter(pm); r.render(p); p.end(); pm.setDevicePixelRatio(dpr)
    return pm


def icon_for(key, fallback=None, size=24):
    name = I.ICON_MAP.get(key) or EXTRA_ICON.get(key) or (key if key in I.ICONS else None)
    if name is None:
        return fallback
    ic = QIcon()
    for s in (size, size * 2):
        ic.addPixmap(svg_pixmap(I.svg(name, s), s))
    return ic


class Shell(QObject):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.on = False
        self.right = self.bottom = self.compass = self.wbbtn = None
        self.saved = {}
        self.cur_buttons = []          # (새 단추, 기존 단추)

    # ── 기존 화면에서 찾기 ──
    def _tabs_bar(self):
        for tb in self.app.findChildren(QToolBar):
            if tb.isAncestorOf(self.app.tabs):
                return tb

    def _cmd_bar(self):
        cb = getattr(self.app, "cmdbar", None)
        if cb is None:
            return None
        for tb in self.app.findChildren(QToolBar):
            if tb.objectName() not in ("catia_right", "catia_bottom") and tb.isAncestorOf(cb):
                return tb

    def _key_of(self, b):
        tb = self.app.tool_btns   # 단추가 뒤에 더 붙으면(앱 __init__ 안에서 붙을 때) 지도를 다시 만든다
        km = getattr(self, "_km", None)
        if km is None or getattr(self, "_km_n", -1) != len(tb):
            km = self._km = {id(x): k for x, k in tb}; self._km_n = len(tb)
        return km.get(id(b)) or b.objectName() or b.text()

    def page_buttons(self, i):
        """탭 i 의 기존 단추(보기 단추 빼고) — [(키, 단추)]"""
        page = self.app.tabs.widget(i)
        out = []
        for b in page.findChildren(QToolButton):
            k = self._key_of(b)
            if k not in VIEW_KEYS:
                out.append((k, b))
        return out

    def groups_for(self, i):
        wk = self.app.wb_keys[i] if i < len(self.app.wb_keys) else ""
        btns = self.page_buttons(i)
        by = {}
        for k, b in btns:
            by.setdefault(k, b)
        out, used = [], set()
        for g, keys in GROUPS.get(wk, []):
            row = [(k, by[k]) for k in keys if k in by and k not in used]
            used.update(k for k, _ in row)
            if row:
                out.append((g, row))
        rest = [(k, b) for k, b in btns if k not in used]
        if rest:
            out.append(("그 밖" if out else self.app.tabs.tabText(i), rest))
        return out

    def _refill_later(self, *_):
        if getattr(self, "_refill_due", False):
            return
        self._refill_due = True
        from PySide6.QtCore import QTimer

        def go():
            self._refill_due = False
            if self.on:
                self.fill_right()
        QTimer.singleShot(0, go)

    # ── 오른쪽 세로 2열 단추줄 ──
    def fill_right(self, i=None):
        if self.right is None:
            return
        i = self.app.tabs.currentIndex() if i is None else i
        old = self.right.findChild(QWidget, "catia_grid")
        if old is not None:
            self.right.clear(); old.deleteLater()
        box = QWidget(); box.setObjectName("catia_grid")
        gl = QGridLayout(box); gl.setContentsMargins(2, 2, 2, 2); gl.setSpacing(1)
        r = 0
        self.cur_buttons = []
        for g, row in self.groups_for(i):
            ln = QFrame(); ln.setFrameShape(QFrame.HLine); ln.setFrameShadow(QFrame.Sunken); ln.setToolTip(g); ln.setObjectName("grp_" + g)
            gl.addWidget(ln, r, 0, 1, 2); r += 1
            for n, (k, ob) in enumerate(row):
                b = QToolButton(); b.setObjectName("cat_" + str(k)); b.setAutoRaise(True)
                b.setIcon(icon_for(k, ob.icon())); b.setIconSize(QSize(24, 24)); b.setFixedSize(32, 32)
                tip = ob.text() or str(k)
                b.setToolTip(f"{tip}" + (f" — {ob.toolTip()}" if ob.toolTip() and ob.toolTip() != tip else ""))
                b.setEnabled(ob.isEnabled())
                b.clicked.connect(lambda _=False, o=ob: o.click())
                gl.addWidget(b, r + n // 2, n % 2)
                self.cur_buttons.append((b, ob))
                ob.destroyed.connect(self._refill_later)   # 원래 단추가 바뀌어 지워지면(앱이 다 뜬 뒤 갈아 끼우는 단추) 다시 채움
            r += (len(row) + 1) // 2
        gl.setRowStretch(r, 1)
        self.right.addWidget(box)

    # ── 3D 위 겹치는 것들 ──
    def _place(self):
        v = self.app.vtkw
        if self.compass is not None:
            self.compass.move(v.width() - 110 - 84, 6)
        if self.wbbtn is not None:
            self.wbbtn.move(v.width() - 66, 10)
        if getattr(self.app, "tree", None) is not None and self.on:
            self.app.tree.setGeometry(10, 10, 300, max(200, v.height() - 20))

    def eventFilter(self, obj, ev):
        if obj is self.app.vtkw and ev.type() == QEvent.Resize and self.on:
            self._place()
        return False

    def _start_menu(self):
        for a in self.app.menuBar().actions():
            if a.text() == "시작" and a.menu() is not None:
                return a.menu()
        m = QMenu(self.app)
        for i in range(self.app.tabs.count()):
            m.addAction(self.app.tabs.tabText(i), lambda i=i: self.app.tabs.setCurrentIndex(i))
        return m

    def _wb_icon(self):
        i = self.app.tabs.currentIndex()
        wk = self.app.wb_keys[i] if i < len(self.app.wb_keys) else ""
        short = {"wb_part": "part", "wb_sketch": "sketch", "wb_asm": "asm", "wb_draw": "draw", "wb_surf": "surf", "wb_gsd": "surf",
                 "wb_fem": "fem", "wb_sheet": "sheet", "wb_render": "render", "wb_wire": "wire", "wb_cam": "cam", "wb_kin": "kin"}.get(wk, "part")
        return QIcon(svg_pixmap(f'<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40" viewBox="0 0 24 24">{I.WB[short][1]}</svg>', 40))

    def _tab_changed(self, i):
        if not self.on:
            return
        self.fill_right(i)
        if self.wbbtn is not None:
            self.wbbtn.setIcon(self._wb_icon()); self.wbbtn.setToolTip("작업대: " + self.app.tabs.tabText(i) + " — 눌러서 바꾸기")

    # ── 켜기 · 끄기 ──
    def enable(self):
        if self.on:
            return
        a, v = self.app, self.app.vtkw
        self.on = True
        tb = self._tabs_bar(); cb = self._cmd_bar()
        self.saved = {"tabs_bar": tb, "tabs_vis": tb.isVisible() if tb else False, "cmd_bar": cb,
                      "dock_vis": a.dock_tree.isVisible(), "qss": a.tree.styleSheet()}
        ren = a.ren
        self.saved["bg"] = (ren.GetGradientBackground(), ren.GetBackground(), ren.GetBackground2())
        if tb is not None:
            tb.hide()
        # 오른쪽 단추줄
        self.right = QToolBar("카티아 단추줄"); self.right.setObjectName("catia_right"); self.right.setMovable(False)
        self.right.setOrientation(Qt.Vertical); self.right.setStyleSheet(BAR_QSS)
        a.addToolBar(Qt.RightToolBarArea, self.right)
        self.fill_right()
        # 아래 보기 단추줄
        self.bottom = QToolBar("보기"); self.bottom.setObjectName("catia_bottom"); self.bottom.setMovable(False)
        self.bottom.setIconSize(QSize(24, 24)); self.bottom.setStyleSheet(BAR_QSS)
        acts = getattr(a, "acts", {})
        for k, ic in (("new", "new"), ("open", "open"), ("save", "save")):
            if k in acts:
                acts[k].setIcon(icon_for(ic)); self.bottom.addAction(acts[k])
        self.bottom.addSeparator()
        for k, ic in (("undo", "undo"), ("redo", "redo")):
            if k in acts:
                acts[k].setIcon(icon_for(ic)); self.bottom.addAction(acts[k])
        self.bottom.addSeparator()
        for k, ic, fn, tip in (("fit", "fit", a.view_fit, "화면 맞춤"), ("iso", "iso", a.view_iso, "등각"), ("front", "normal", a.view_front, "정면"),
                               ("top", "normal", a.view_top, "윗면"), ("side", "normal", a.view_side, "옆면")):
            act = QAction(icon_for(ic), tip, self.bottom); act.setObjectName("cat_view_" + k); act.triggered.connect(fn); self.bottom.addAction(act)
        self.bottom.addSeparator()
        for k, ic, mode, tip in (("sel_face", "shading", "face", "면 고르기"), ("sel_edge", "line", "edge", "모서리 고르기"), ("sel_vert", "point", "vertex", "꼭짓점 고르기")):
            act = QAction(icon_for(ic), tip, self.bottom); act.setObjectName("cat_view_" + k); act.triggered.connect(lambda _=False, m=mode: a.set_pick(m)); self.bottom.addAction(act)
        a.addToolBarBreak(Qt.BottomToolBarArea); a.addToolBar(Qt.BottomToolBarArea, self.bottom)
        # 명령칸(말 명령 + AI 에게, 여러 줄)은 상태줄에 넣으면 한 줄로 눌려 AI 줄이 안 보인다 → 원래 아래 줄 그대로 둔다(2026-12-11 준보 「AI 명령 안 보임」)
        if cb is not None:
            cb.show()
        # 왼쪽 도크(트리와 겹쳐 있던 라이브러리 등)는 숨겨 3D 를 넓게 — 끄면 그대로 다시 보임
        from PySide6.QtWidgets import QDockWidget
        self.saved["left_docks"] = [d for d in a.findChildren(QDockWidget)
                                    if d is not a.dock_tree and a.dockWidgetArea(d) == Qt.LeftDockWidgetArea and d.isVisible()]
        for d in self.saved["left_docks"]:
            d.hide()
        # 메뉴줄 · 상태줄 · 단추줄 바탕을 카티아 회색으로(초록 테마는 이 창에서만 덮음)
        self.saved["win_qss"] = a.styleSheet()
        a.setStyleSheet(self.saved["win_qss"] + WIN_QSS)
        # 트리 겹치기
        a.dock_tree.hide()
        a.tree.setParent(v); a.tree.setStyleSheet(TREE_QSS)
        a.tree.setAttribute(Qt.WA_TranslucentBackground, True); a.tree.viewport().setAutoFillBackground(False)
        a.tree.setFrameShape(QFrame.NoFrame); a.tree.show(); a.tree.raise_()
        # 나침반 · 작업대 아이콘
        self.compass = QLabel(v); self.compass.setObjectName("catia_compass")
        self.compass.setPixmap(svg_pixmap(COMPASS_SVG, 110)); self.compass.setAttribute(Qt.WA_TranslucentBackground, True)
        self.compass.setAttribute(Qt.WA_TransparentForMouseEvents, True); self.compass.resize(110, 110); self.compass.show()
        self.wbbtn = QToolButton(v); self.wbbtn.setObjectName("catia_wb"); self.wbbtn.setFixedSize(56, 56); self.wbbtn.setIconSize(QSize(40, 40))
        self.wbbtn.setStyleSheet("QToolButton{border:1px solid #33475f;background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #fff,stop:1 #d9e2ef)}")
        self.wbbtn.clicked.connect(lambda: self._start_menu().exec(self.wbbtn.mapToGlobal(QPoint(0, self.wbbtn.height()))))
        self.wbbtn.show()
        self._tab_changed(a.tabs.currentIndex())
        # 배경
        ren.GradientBackgroundOn(); ren.SetBackground(*BG_BOTTOM); ren.SetBackground2(*BG_TOP)
        v.installEventFilter(self); self._place()
        a.tabs.currentChanged.connect(self._tab_changed)
        try:
            a.rw.Render()
        except Exception:
            pass

    def disable(self):
        if not self.on:
            return
        a, v = self.app, self.app.vtkw
        self.on = False
        try:
            a.tabs.currentChanged.disconnect(self._tab_changed)
        except Exception:
            pass
        v.removeEventFilter(self)
        for wdg in (self.compass, self.wbbtn):
            if wdg is not None:
                wdg.hide(); wdg.deleteLater()
        self.compass = self.wbbtn = None
        for tb in (self.right, self.bottom):
            if tb is not None:
                a.removeToolBar(tb); tb.deleteLater()
        self.right = self.bottom = None; self.cur_buttons = []
        # 트리 돌려놓기
        a.tree.setAttribute(Qt.WA_TranslucentBackground, False); a.tree.viewport().setAutoFillBackground(True)
        a.tree.setStyleSheet(self.saved.get("qss", "")); a.tree.setFrameShape(QFrame.StyledPanel)
        a.dock_tree.setWidget(a.tree)
        if self.saved.get("dock_vis", True):
            a.dock_tree.show()
        # 명령칸 돌려놓기
        cb = self.saved.get("cmd_bar")
        if cb is not None:
            cb.show()
        tb = self.saved.get("tabs_bar")
        if tb is not None:
            tb.show()
        for d in self.saved.get("left_docks", []):
            d.show()
        a.dock_tree.raise_()
        a.setStyleSheet(self.saved.get("win_qss", ""))
        g, b1, b2 = self.saved.get("bg", (False, None, None))
        if b1 is not None:
            a.ren.SetGradientBackground(g); a.ren.SetBackground(*b1); a.ren.SetBackground2(*b2)
        try:
            a.rw.Render()
        except Exception:
            pass

    def set_on(self, on):
        (self.enable if on else self.disable)()
        try:
            self.app.settings.setValue("opt/catia_shell", bool(on))
        except Exception:
            pass
        if getattr(self, "act", None) is not None and self.act.isChecked() != bool(on):
            self.act.blockSignals(True); self.act.setChecked(bool(on)); self.act.blockSignals(False)

    # ── 캡처: 3D 화면 + 그 위에 겹친 것까지 ──
    def shot(self, path):
        a = self.app
        a.rw.Render()
        pm = a.grab()
        try:
            import hutia_vtk as vtk
            from vtkmodules.util.numpy_support import vtk_to_numpy
            from PySide6.QtGui import QImage
            w2i = vtk.vtkWindowToImageFilter(); w2i.SetInput(a.rw); w2i.ReadFrontBufferOff(); w2i.Update()
            img = w2i.GetOutput(); w, h, _ = img.GetDimensions()
            arr = vtk_to_numpy(img.GetPointData().GetScalars()).reshape(h, w, -1)[::-1].copy()
            qi = QImage(arr.data, w, h, arr.strides[0], QImage.Format_RGB888 if arr.shape[2] == 3 else QImage.Format_RGBA8888)
            p = QPainter(pm)
            tl = a.vtkw.mapTo(a, QPoint(0, 0))
            p.drawImage(tl, qi.scaled(a.vtkw.width(), a.vtkw.height()))
            if self.on:
                for wdg in (a.tree, self.compass, self.wbbtn):
                    if wdg is not None and wdg.isVisible():
                        p.drawPixmap(wdg.mapTo(a, QPoint(0, 0)), wdg.grab())
            p.end()
        except Exception as e:
            print("3D 캡처 못 함:", e)
        pm.save(path)
        return path


def install(app):
    if getattr(app, "catia_shell", None) is not None:
        return app.catia_shell
    sh = app.catia_shell = Shell(app)
    menus = getattr(app, "menus", {})
    tools = menus.get("tools")
    if tools is None:
        tools = app.menuBar().addMenu("도구"); menus["tools"] = tools
    sh.act = tools.addAction("카티아식 화면 (끄면 옛 휴티아)"); sh.act.setCheckable(True)
    on = True
    try:
        v = app.settings.value("opt/catia_shell", True)
        on = v if isinstance(v, bool) else str(v).lower() not in ("false", "0", "no")
    except Exception:
        pass
    sh.act.setChecked(on); sh.act.toggled.connect(sh.set_on)
    if on:
        sh.enable()
        # 앱 __init__ 안에서 붙으면 뒤에 붙는 단추(이름이 나중에 정해지는 것 포함)를 놓친다 → 다 뜬 뒤 한 번 더 채움(김호철 2026-12-11)
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, lambda: sh.on and sh.fill_right())
    return sh
