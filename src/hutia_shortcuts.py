# 휴티아 단축키 넓히기(조태산 2026-12-11) — 카티아처럼 아무 명령 단추에나 단축키를 건다.
# 지금 옵션 「단축키」 표는 메뉴 동작 15개쯤(새로 · 열기 · 저장 · 되돌리기 · 보기)만 보여 줘서, 패드 · 포켓 · 필렛 같은 작업대 단추에는
# 키를 걸 수 없었다. install(app) 을 부르면:
#   1. 작업대 단추(app.tool_btns)와 다른 모듈이 붙인 단추(카티아 겉옷 · 곡면 설계 …)를 모두 app.acts 에 동작으로 올린다
#      → 옵션 「단축키」 표에 다 나오고, 거기서 고친 키는 저장 · 다시 켜도 남는다(hutia_options 가 그대로 저장).
#   2. 카티아 · 솔리드웍스 버릇의 기본 키를 걸어 둔다(비어 있을 때만): F3 트리 숨기기 · Delete 고른 작업 지우기 ·
#      F 화면 맞춤 · Ctrl+1/2/3/0 정면 · 윗면 · 옆면 · 입체 · Ctrl+Shift+E 모서리 보기 · Ctrl+/ 단축키 목록.
#   3. 단추 풍선 도움말에 걸린 키를 붙인다(「패드 (Ctrl+P)」).
#   4. 보기 메뉴에 「단축키 목록…」 — 지금 걸린 키를 표로 보여 준다.
# 원본은 고치지 않는다. hutia_app.py 의 마지막 install(스킨) 다음에 `import hutia_shortcuts; hutia_shortcuts.install(self)`.
from shiboken6 import isValid
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QToolButton, QDialog, QVBoxLayout, QTableWidget, QTableWidgetItem, QHeaderView,
                               QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox)

_P = "opt/sc/"
DEFAULTS = {"tree_toggle": "F3", "delete_sel": "Delete", "fit": "F", "front": "Ctrl+1", "top": "Ctrl+2",
            "side": "Ctrl+3", "iso": "Ctrl+0", "edges": "Ctrl+Shift+E", "sc_list": "Ctrl+/"}
_TEXT = {"tree_toggle": "트리 보이기/숨기기", "delete_sel": "고른 작업 지우기", "sc_list": "단축키 목록…"}


def _typing(app):
    w = app.focusWidget() if hasattr(app, "focusWidget") else None
    return isinstance(w, (QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox))


def _live(app, k):
    """그 동작의 단추들 — 화면이 단추를 새로 만들었으면 다시 찾는다(지워진 단추는 뺀다)."""
    btns = [b for b in getattr(app, "_sc_btns", {}).get(k, []) if isValid(b)]
    if not btns:
        btns = collect(app).get(k, [])
        if hasattr(app, "_sc_btns"):
            app._sc_btns[k] = btns
    return btns


def _clicker(app, k):
    def run(*_):
        btns = _live(app, k)
        vis = [b for b in btns if b.isVisible() and b.isEnabled()]
        if vis or btns:
            (vis or btns)[0].click()
    return run


def _tree_toggle(app):
    d = getattr(app, "dock_tree", None)
    if d is not None:
        d.setVisible(not d.isVisible())


def delete_selected(app):
    """트리에서 고른 작업(또는 부품 · 구속)을 지운다 — 트리 오른쪽 메뉴 「지우기」 와 같다. 글 입력 중이면 아무것도 안 함."""
    if _typing(app):
        return False
    tree = getattr(app, "tree", None)
    it = tree.currentItem() if tree is not None else None
    data = it.data(0, Qt.UserRole) if it is not None else None
    if not data:
        return False
    kind, pi, fid = data
    if kind == "mate":
        app.push_undo(); del app.doc["mates"][fid]
    elif kind == "feat":
        app.push_undo(); part = app.doc["parts"][pi]
        part["features"] = [f for f in part["features"] if f["id"] != fid]
    elif kind == "part" and len(app.doc["parts"]) > 1:
        app.push_undo(); del app.doc["parts"][pi]; app.cur_part = 0
    else:
        return False
    app.rebuild_all()
    return True


def _label(b, k):
    return (b.text() or b.toolTip() or k).replace("\n", " ").strip()


def collect(app):
    """{동작 키: [단추…]} — 작업대 단추는 원래 키로, 다른 단추는 「btn:이름」."""
    groups = {}
    known = set()
    for b, k in getattr(app, "tool_btns", []):
        groups.setdefault(k, []).append(b); known.add(id(b))
    prop = getattr(app, "dock_prop", None)
    for b in app.findChildren(QToolButton):
        if id(b) in known or b.defaultAction() is not None:
            continue
        if prop is not None and prop.isAncestorOf(b):   # 속성 창 단추는 고를 때마다 새로 생겼다 지워진다
            continue
        name = b.objectName() or _label(b, "")
        if not name or name.startswith("qt_"):
            continue
        groups.setdefault("btn:" + name, []).append(b)
    return groups


def refresh_tips(app):
    tips = getattr(app, "_sc_btns", {})
    for k in list(tips):
        btns = _live(app, k)
        a = app.acts.get(k)
        sc = a.shortcut().toString() if a is not None else ""
        for b in btns:
            base = b.property("_sc_tip0")
            if base is None:
                base = b.toolTip() or _label(b, k); b.setProperty("_sc_tip0", base)
            b.setToolTip(f"{base} ({sc})" if sc else base)
    for k, a in app.acts.items():
        if tips.get(k):
            a.setText(_label(tips[k][0], k))


def show_list(app):
    rows = sorted(((a.text() or k, a.shortcut().toString()) for k, a in app.acts.items() if not a.shortcut().isEmpty()),
                  key=lambda r: r[0])
    dlg = QDialog(app); dlg.setWindowTitle("단축키 목록 (도구 → 옵션 → 단축키 에서 바꿈)")
    v = QVBoxLayout(dlg); t = QTableWidget(len(rows), 2); t.setHorizontalHeaderLabels(["동작", "단축키"])
    t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
    for i, (n, s) in enumerate(rows):
        t.setItem(i, 0, QTableWidgetItem(n)); t.setItem(i, 1, QTableWidgetItem(s))
    v.addWidget(t); dlg.resize(460, 520)
    app._sc_dialog = dlg
    if not getattr(app, "testing", False):
        dlg.exec()
    return rows


def load_saved(app):
    """옵션에서 저장한 키를 다시 건다(새로 올린 동작 몫 — 원래 동작은 hutia_options.apply 가 이미 걸었음)."""
    st = getattr(app, "settings", None)
    if st is not None:
        for k in list(app.acts):
            v = st.value(_P + k)
            if v is not None:
                app.acts[k].setShortcut(QKeySequence(str(v)))
    refresh_tips(app)


def install(app):
    if getattr(app, "_sc_installed", False):
        return
    app._sc_installed = True
    acts = app.acts
    new = []

    def add(k, fn, text):
        a = QAction(text, app); a.triggered.connect(fn); a.setShortcutContext(Qt.WindowShortcut)
        app.addAction(a); acts[k] = a; new.append(k)
        return a

    add("tree_toggle", lambda *_: _tree_toggle(app), _TEXT["tree_toggle"])
    add("delete_sel", lambda *_: delete_selected(app), _TEXT["delete_sel"])
    a = add("sc_list", lambda *_: show_list(app), _TEXT["sc_list"])
    if "view" in getattr(app, "menus", {}):
        app.menus["view"].addAction(a)
    if "fit" not in acts and hasattr(app, "view_fit"):
        add("fit", lambda *_: app.view_fit(), "화면 맞춤")
    app._sc_btns = {}
    for k, btns in collect(app).items():
        if k in acts:   # 이미 메뉴 동작이 있는 것(보기 단추 등)은 그 동작을 쓴다
            app._sc_btns[k] = btns; continue
        add(k, _clicker(app, k), _label(btns[0], k)); app._sc_btns[k] = btns
    used = {a.shortcut().toString() for a in acts.values() if not a.shortcut().isEmpty()}
    for k, sc in DEFAULTS.items():
        if k in acts and acts[k].shortcut().isEmpty() and sc not in used:
            acts[k].setShortcut(QKeySequence(sc)); used.add(sc)
    load_saved(app)
    if hasattr(app, "retranslate"):   # 말 바꾸면 단추 글이 바뀌므로 동작 이름 · 풍선 도움말도 다시
        orig = app.retranslate

        def retranslate(*a, **kw):
            r = orig(*a, **kw); refresh_tips(app); return r
        app.retranslate = retranslate
    try:   # 옵션 창에서 키를 바꾸고 「적용」 하면 풍선 도움말도 다시
        import hutia_options as O
        if not getattr(O.apply, "_sc", False):
            o_apply = O.apply

            def apply(app_, vals=None):
                r = o_apply(app_, vals)
                if getattr(app_, "_sc_installed", False):
                    refresh_tips(app_)
                return r
            apply._sc = True
            O.apply = apply
    except Exception:
        pass
    return new
