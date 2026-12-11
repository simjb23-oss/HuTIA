# 휴티아 스킨 바꾸기(2026-12-11) — 단추 · 창 · 아이콘 겉모양 4가지.
#   catia_v5(평면 SVG · 회색) · glossy(둥근 볼록 칸 + 광택 아이콘, 준보 참고 그림 docs/skin/ref_glossy_junbo_1211.png)
#   · dark(어두운 바탕) · classic_hutia(옛 초록 휴티아).
#   기존 파일은 고치지 않는다. install(app) 한 줄: 옵션 창(hutia_options)에 「스킨」 칸을 끼우거나, 없으면 「도구 ▸ 스킨」 메뉴.
#   값은 QSettings("Hurom", "HuTIA") 의 opt/skin.
import re
from PySide6.QtCore import Qt, QSize, QByteArray, QSettings, QTimer
from PySide6.QtGui import QIcon, QPixmap, QPainter, QAction, QActionGroup
from PySide6.QtWidgets import (QToolButton, QToolBar, QWidget, QGridLayout, QFrame, QVBoxLayout, QHBoxLayout, QLabel, QComboBox)
from PySide6.QtSvg import QSvgRenderer
import hutia_icons as I

KEY = "opt/skin"
DEFAULT = "catia_v5"
ORANGE = "#ff8c00"

# ───────── 아이콘 변환 ─────────
_FILL = re.compile(r'(?<![\w-])fill="([^"]*)"')
_STROKE = re.compile(r'(?<![\w-])stroke="([^"]*)"')
_DEFS = re.compile(r'<defs>.*?</defs>', re.S)
_SVG = re.compile(r'^\s*(<svg\b[^>]*>)(.*)</svg>\s*$', re.S)

GLOSS_DEFS = ('<defs><linearGradient id="hs_gloss" x1="0" y1="0" x2="0" y2="1">'
              '<stop offset="0" stop-color="#ffffff" stop-opacity=".78"/>'
              '<stop offset=".38" stop-color="#ffffff" stop-opacity=".16"/>'
              '<stop offset=".52" stop-color="#ffffff" stop-opacity="0"/>'
              '<stop offset=".8" stop-color="#000000" stop-opacity=".08"/>'
              '<stop offset="1" stop-color="#000000" stop-opacity=".34"/>'
              '</linearGradient></defs>')


def _split(svg):
    m = _SVG.match(svg)
    if not m:
        raise ValueError("SVG 가 아닙니다")
    return m.group(1), m.group(2)


def _recolor(body, fill, stroke):
    body = _DEFS.sub("", body)
    body = _FILL.sub(lambda m: m.group(0) if m.group(1) == "none" else f'fill="{fill}"', body)
    return _STROKE.sub(lambda m: m.group(0) if m.group(1) == "none" else f'stroke="{stroke}"', body)


def glossify(svg):
    """평면 SVG → 광택 SVG. Qt SVG(Tiny 1.2)는 filter 를 못 그리므로
    ① 그림자 = 검정으로 칠한 사본 2장을 오른쪽 아래로 밀어 옅게(번진 feDropShadow 흉내)
    ② 원본을 살짝 줄여 그림자 자리 확보
    ③ 광택 = 같은 모양 사본을 위 흰빛 → 아래 어둠 linearGradient 로 덧칠(모양마다 objectBoundingBox 라 칸마다 볼록해 보임)."""
    head, body = _split(svg)
    shadow = _recolor(body, "#000000", "#000000")
    shine = _recolor(body, "url(#hs_gloss)", "none")
    out = (GLOSS_DEFS
           + '<g transform="translate(.5 .3) scale(.94)">'
           + f'<g transform="translate(1.1 1.5)" opacity=".10">{shadow}</g>'
           + f'<g transform="translate(.5 .7)" opacity=".20">{shadow}</g>'
           + f'<g>{body}</g>'
           + f'<g fill="url(#hs_gloss)" stroke="none">{shine}</g>'
           + '</g>')
    return f"{head}{out}</svg>"


_DARK_MAP = {"#111": "#e8e8e8", "#000": "#e8e8e8", "#333": "#dcdcdc", "#3b3b3b": "#dcdcdc", "#1b4680": "#8ab8ff",
             "#2f6fc0": "#5c9cf0", "#6b7380": "#b4bcc8", "#7c95b8": "#a9bfdc", "#3b4652": "#c9d2dc"}


def darken_bg(svg):
    """어두운 바탕용: 검정 · 진한 선만 밝게(채움 색은 그대로)."""
    head, body = _split(svg)
    body = _STROKE.sub(lambda m: f'stroke="{_DARK_MAP.get(m.group(1).lower(), m.group(1))}"', body)
    body = re.sub(r'(<(?:text|line|path)\b[^>]*?)(?<![\w-])fill="(#111|#000|#333)"',
                  lambda m: f'{m.group(1)}fill="{_DARK_MAP[m.group(2)]}"', body)
    return f"{head}{body}</svg>"


# ───────── 스킨 4개 ─────────
SKINS = {
    "catia_v5": dict(label="카티아 V5(평면)", icon=None,
                     win="#ece9e2", panel="#ece9e2", text="#000000", menu="#f0f0f0", menu_fg="#000000", menu_sel="#cce4f7",
                     btn_top="transparent", btn_bot="transparent", btn_border="transparent", btn_shadow="transparent", radius=2,
                     hov_top="#ffe8a6", hov_bot="#ffe8a6", hov_border="#e3a21a", chk_top="#ffd27a", chk_bot="#ffd27a",
                     tree="#ffffff", tree_fg="#000000", sel="#ff9f2e", status="#ece9e2", dialog="#f0f0f0", edit="#ffffff"),
    "glossy": dict(label="광택(입체 단추)", icon="glossify",
                   win="#eceae7", panel="#e6e4e0", text="#1e1e1e", menu="#f3f2f0", menu_fg="#1e1e1e", menu_sel="#ffe3b8",
                   btn_top="#ffffff", btn_bot="#d9d7d3", btn_border="#c2c0bb", btn_shadow="#9c9a95", radius=6,
                   hov_top="#ffffff", hov_bot="#e9e6e0", hov_border="#e3a21a", chk_top="#fff4e2", chk_bot="#ffd9a0",
                   tree="#fbfbfa", tree_fg="#1e1e1e", sel="#ffc879", status="#e6e4e0", dialog="#f1f0ee", edit="#ffffff"),
    "dark": dict(label="어두운", icon="darken_bg",
                 win="#25272b", panel="#2e3136", text="#e6e6e6", menu="#2a2d31", menu_fg="#e6e6e6", menu_sel="#46505c",
                 btn_top="#3d4148", btn_bot="#30333a", btn_border="#4b5058", btn_shadow="#1b1d20", radius=4,
                 hov_top="#4a505a", hov_bot="#3a3e46", hov_border="#ffad4d", chk_top="#5a4a36", chk_bot="#47392a",
                 tree="#2a2d31", tree_fg="#e6e6e6", sel="#b8661a", status="#2e3136", dialog="#2e3136", edit="#1f2124"),
    "classic_hutia": dict(label="옛 휴티아(초록)", icon=None,
                          win="#f4f7f5", panel="#e8f5ec", text="#102015", menu="#1f6e38", menu_fg="#ffffff", menu_sel="#2e9b4f",
                          btn_top="#ffffff", btn_bot="#ffffff", btn_border="#c5d6ca", btn_shadow="#c5d6ca", radius=8,
                          hov_top="#e8f5ec", hov_bot="#e8f5ec", hov_border="#2e9b4f", chk_top="#ffe0b2", chk_bot="#ffe0b2",
                          tree="#ffffff", tree_fg="#102015", sel="#ffe0b2", status="#e8f5ec", dialog="#f4f7f5", edit="#ffffff"),
}
ICON_FX = {"glossify": glossify, "darken_bg": darken_bg}
MARK0, MARK1 = "/*hutia_skin<*/", "/*>hutia_skin*/"
_MARK_RE = re.compile(re.escape(MARK0) + ".*?" + re.escape(MARK1), re.S)


def _g(a, b):
    return a if a == b else f"qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {a},stop:1 {b})"


def button_qss(name):
    s = SKINS[name]
    r = s["radius"]
    return (f"QToolBar{{background:{s['panel']};border:none;spacing:2px;padding:2px}}"
            f"QToolButton{{background:{_g(s['btn_top'], s['btn_bot'])};color:{s['text']};border:1px solid {s['btn_border']};"
            f"border-bottom:1px solid {s['btn_shadow']};border-radius:{r}px;padding:2px;margin:1px}}"
            f"QToolButton:hover{{background:{_g(s['hov_top'], s['hov_bot'])};border:1px solid {s['hov_border']}}}"
            f"QToolButton:checked,QToolButton:pressed{{background:{_g(s['chk_top'], s['chk_bot'])};border:2px solid {ORANGE};padding:1px}}"
            f"QToolButton:disabled{{background:{s['panel']};border-color:{s['panel']}}}")


def qss(name):
    s = SKINS[name]
    return (f"QMainWindow{{background:{s['win']}}}QMainWindow::separator{{background:{s['panel']}}}"
            f"QMenuBar{{background:{s['menu']};color:{s['menu_fg']}}}QMenuBar::item{{background:transparent;color:{s['menu_fg']};padding:3px 9px}}"
            f"QMenuBar::item:selected{{background:{s['menu_sel']}}}"
            f"QMenu{{background:{s['dialog']};color:{s['text']};border:1px solid {s['btn_border'] if s['btn_border'] != 'transparent' else '#a9a59b'}}}"
            f"QMenu::item:selected{{background:{s['menu_sel']};color:{s['text']}}}"
            + button_qss(name) +
            f"QTreeWidget,QTreeView{{background:{s['tree']};color:{s['tree_fg']}}}"
            f"QTreeWidget::item:selected,QTreeView::item:selected{{background:{s['sel']};color:{s['tree_fg']}}}"
            f"QStatusBar{{background:{s['status']};color:{s['text']}}}"
            f"QDockWidget{{color:{s['text']}}}QDockWidget::title{{background:{s['panel']};color:{s['text']};padding:4px}}"
            f"QTabBar::tab{{background:{s['panel']};color:{s['text']};padding:5px 14px;border:1px solid {s['btn_shadow']};border-bottom:none;"
            f"border-top-left-radius:{s['radius']}px;border-top-right-radius:{s['radius']}px}}"
            f"QTabBar::tab:selected{{background:{_g(s['chk_top'], s['chk_bot'])};border-top:2px solid {ORANGE}}}"
            f"QDialog{{background:{s['dialog']};color:{s['text']}}}QDialog QLabel,QDialog QCheckBox{{color:{s['text']}}}"
            f"QPushButton{{background:{_g(s['btn_top'] if s['btn_top'] != 'transparent' else '#fafafa', s['btn_bot'] if s['btn_bot'] != 'transparent' else '#e4e2dc')};"
            f"color:{s['text']};border:1px solid {s['btn_shadow'] if s['btn_shadow'] != 'transparent' else '#a9a59b'};border-radius:{s['radius']}px;padding:4px 10px}}"
            f"QPushButton:pressed,QPushButton:checked{{border:2px solid {ORANGE}}}"
            f"QLineEdit,QComboBox,QSpinBox,QDoubleSpinBox,QListWidget,QTableWidget{{background:{s['edit']};color:{s['text']}}}")


def _with(sheet, q):
    return _MARK_RE.sub("", sheet or "") + MARK0 + q + MARK1


# ───────── 아이콘 ─────────
_VIEW_ICON = {"fit": "fit", "iso": "iso", "front": "normal", "top": "normal", "side": "normal",
              "sel_face": "shading", "sel_edge": "line", "sel_vert": "point"}
_cache = {}


def _extra():
    try:
        import hutia_catia_shell as C
        return C.EXTRA_ICON
    except Exception:
        return {}


def icon_name(key):
    """단추 이름(objectName · 카티아 껍데기의 cat_/cat_view_ 붙은 것 포함) → hutia_icons 이름 또는 None."""
    if not key:
        return None
    if key.startswith("cat_view_"):
        n = _VIEW_ICON.get(key[9:])
        return n if n in I.ICONS else None
    if key.startswith("cat_"):
        key = key[4:]
    n = I.ICON_MAP.get(key) or _extra().get(key) or (key if key in I.ICONS else None)
    return n if n in I.ICONS else None


def skin_svg(name, skin, size=24):
    s = I.svg(name, size)
    fx = ICON_FX.get(SKINS[skin]["icon"])
    return fx(s) if fx else s


def _pm(svg, size):
    r = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pm = QPixmap(size, size); pm.fill(Qt.transparent)
    p = QPainter(pm); r.render(p); p.end()
    return pm


def make_icon(name, skin):
    k = (name, skin)
    if k not in _cache:
        ic = QIcon()
        for s in (24, 48):
            ic.addPixmap(_pm(skin_svg(name, skin, s), s))
        _cache[k] = ic
    return _cache[k]


def refresh_icons(app, skin):
    """app 안 QToolButton(objectName 이 아이콘 지도에 있는 것) · 앱 tool_btns · 카티아 보기줄 동작의 아이콘을 다시 입힘. 바꾼 개수."""
    n = 0
    keyed = {id(b): k for b, k in getattr(app, "tool_btns", []) or []}
    for b in app.findChildren(QToolButton):
        nm = icon_name(b.objectName()) or icon_name(keyed.get(id(b), ""))
        if nm and b.defaultAction() is None:
            b.setIcon(make_icon(nm, skin)); n += 1
    acts = getattr(app, "acts", {}) or {}
    for k in ("new", "open", "save", "undo", "redo"):
        if k in acts and k in I.ICONS:
            acts[k].setIcon(make_icon(k, skin)); n += 1
    for a in app.findChildren(QAction):
        nm = icon_name(a.objectName()) if a.objectName().startswith("cat_view_") else None
        if nm:
            a.setIcon(make_icon(nm, skin)); n += 1
    return n


# ───────── 적용 · 저장 ─────────
def _settings(app):
    s = getattr(app, "settings", None)
    return s if isinstance(s, QSettings) else QSettings("Hurom", "HuTIA")


def current(settings):
    v = str(settings.value(KEY, DEFAULT) or DEFAULT)
    return v if v in SKINS else DEFAULT


def apply_skin(app, name, save=True):
    name = name if name in SKINS else DEFAULT
    app.setStyleSheet(_with(app.styleSheet(), qss(name)))
    bq = button_qss(name)
    for tb in app.findChildren(QToolBar):   # 자기 스타일을 가진 단추줄(카티아 껍데기)은 위 것이 안 먹으므로 직접 덧붙임
        if tb.styleSheet():
            tb.setStyleSheet(_with(tb.styleSheet(), bq))
    refresh_icons(app, name)
    app._skin = name
    if save:
        st = _settings(app); st.setValue(KEY, name); st.sync()
    for a in getattr(app, "_skin_acts", {}).values():
        a.blockSignals(True); a.setChecked(a.data() == name); a.blockSignals(False)
    return name


# ───────── 미리보기 ─────────
PREVIEW_KEYS = ("pad_sk", "pocket", "fillet", "shell", "rect", "circle", "sketch_new", "mirror")


def preview_widget(skin, keys=PREVIEW_KEYS, checked=2):
    """스킨 미리보기 단추판(2열) — 옵션 창 그림 · 시험 캡처에 씀."""
    w = QFrame(); w.setObjectName("skin_prev_" + skin)
    w.setStyleSheet(f"QFrame#skin_prev_{skin}{{background:{SKINS[skin]['panel']};border:1px solid #9a9a9a}}" + button_qss(skin))
    gl = QGridLayout(w); gl.setContentsMargins(4, 4, 4, 4); gl.setSpacing(1)
    for i, k in enumerate(keys):
        b = QToolButton(); b.setObjectName(k); b.setCheckable(True); b.setChecked(i == checked)
        b.setIconSize(QSize(24, 24)); b.setFixedSize(34, 34)
        nm = icon_name(k)
        if nm:
            b.setIcon(make_icon(nm, skin))
        gl.addWidget(b, i // 2, i % 2)
    w.adjustSize()
    return w


def preview_pixmap(skin):
    w = preview_widget(skin); w.ensurePolished()
    pm = w.grab(); w.deleteLater()
    return pm


# ───────── 옵션 창에 「스킨」 칸 끼우기 ─────────
def _skin_page(dlg):
    app = dlg.app
    page = QWidget(); v = QVBoxLayout(page)
    v.addWidget(QLabel("단추 · 창 · 아이콘 겉모양. 「적용」 또는 「확인」 을 누르면 바뀝니다."))
    combo = QComboBox(); combo.setObjectName("skin_combo")
    for k, s in SKINS.items():
        combo.addItem(s["label"], k)
    combo.setCurrentIndex(max(0, combo.findData(getattr(app, "_skin", None) or current(_settings(app)))))
    v.addWidget(combo)
    row = QHBoxLayout()
    for k, s in SKINS.items():
        col = QVBoxLayout(); b = QToolButton(); b.setObjectName("skin_pick_" + k)
        pm = preview_pixmap(k); b.setIcon(QIcon(pm)); b.setIconSize(pm.size()); b.setToolTip(s["label"])
        b.clicked.connect(lambda _=False, k=k: combo.setCurrentIndex(combo.findData(k)))
        col.addWidget(b); lab = QLabel(s["label"]); lab.setAlignment(Qt.AlignCenter); col.addWidget(lab)
        row.addLayout(col)
    row.addStretch(1); v.addLayout(row); v.addStretch(1)
    dlg.skin_combo = combo
    dlg.cats.addItem("스킨"); dlg.stack.addWidget(page)
    return page


def patch_options():
    try:
        import hutia_options as O
    except Exception:
        return False
    D = O.OptionsDialog
    if getattr(D, "_skin_patched", False):
        return True
    init0, apply0 = D.__init__, D.apply_now

    def __init__(self, app, *a, **k):
        init0(self, app, *a, **k)
        try:
            _skin_page(self)
        except Exception as e:
            print("스킨 칸 못 넣음:", e)

    def apply_now(self):
        ok = apply0(self)
        if ok and getattr(self, "skin_combo", None) is not None:
            apply_skin(self.app, self.skin_combo.currentData())
        return ok
    D.__init__, D.apply_now, D._skin_patched = __init__, apply_now, True
    return True


def _menu(app):
    menus = getattr(app, "menus", None)
    if menus is None:
        menus = app.menus = {}
    tools = menus.get("tools")
    if tools is None:
        tools = app.menuBar().addMenu("도구"); menus["tools"] = tools
    m = tools.addMenu("스킨"); grp = QActionGroup(m); grp.setExclusive(True)
    app._skin_acts = {}
    for k, s in SKINS.items():
        a = m.addAction(s["label"]); a.setCheckable(True); a.setData(k); grp.addAction(a)
        a.triggered.connect(lambda _=False, k=k: apply_skin(app, k))
        app._skin_acts[k] = a
    return m


def _hook_shell(app):
    """카티아 껍데기가 단추줄을 새로 만들면(작업대 바꿈 · 켜고 끄기) 스킨을 다시 입힘."""
    sh = getattr(app, "catia_shell", None)
    if sh is None or getattr(sh, "_skin_hooked", False):
        return
    sh._skin_hooked = True
    for nm in ("fill_right", "enable", "disable"):
        f = getattr(sh, nm)

        def w(*a, _f=f, **k):
            r = _f(*a, **k)
            apply_skin(app, getattr(app, "_skin", DEFAULT), save=False)
            return r
        setattr(sh, nm, w)


def install(app):
    """옵션 창에 「스킨」 칸(옵션이 앱에 깔려 있으면) 아니면 「도구 ▸ 스킨」 메뉴 + 저장된 스킨 적용."""
    if getattr(app, "_skin_installed", False):
        return
    app._skin_installed = True
    patch_options()
    if not getattr(app, "_opt_installed", False):
        _menu(app)
    name = current(_settings(app))
    apply_skin(app, name, save=False)
    _hook_shell(app)

    def later():   # 앱 __init__ 뒤에 붙는 단추 · 껍데기까지
        _hook_shell(app); apply_skin(app, getattr(app, "_skin", name), save=False)
    QTimer.singleShot(0, later)
    return name
