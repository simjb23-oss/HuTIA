# 휴티아 작업 개체 · 순서 바꾸기 트리 메뉴 — 주철민 2026-12-11 (곽두팔 「작업 개체 메뉴를 *_ui.py install(self) 로」)
#   트리 작업 줄 오른쪽 단추에 덧붙인다(파트 디자인 작업대 menu_for 를 감쌈):
#     「작업 개체로 정의」 · 「작업 개체 풀기(끝까지 만들기)」 · 「작업 개체 바로 뒤로 옮기기」
#     「위로 옮기기」 · 「아래로 옮기기」는 hutia_inwork.try_move 로 바꾼다 — 앞 작업을 쓰는 작업보다 앞으로 못 가고,
#     옮겨서 오류가 늘면 되돌리고 상태 줄에 까닭을 적는다.
#   트리 표시: 작업 개체 줄 끝에 「◀ 작업 개체」(굵게), 그 뒤 작업은 회색 「· 」.
# 붙이기(hutia_app.py, hutia_partdesign_ui.attach(self) 뒤 — 다른 *_ui 와 같은 꼴):
#   try: import hutia_inwork_ui; hutia_inwork_ui.install(self)
#   except Exception as e: print("작업 개체 메뉴를 못 붙임:", e)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont

import hutia_inwork as W

TAG = "   ◀ 작업 개체"


class InWorkUI:
    def __init__(self, app):
        self.app = app
        self.bench = getattr(app, "pd_bench", None)
        if self.bench is not None:
            self._orig_menu = self.bench.menu_for
            self.bench.menu_for = self.menu_for
        self._orig_fill = app.fill_tree
        app.fill_tree = self.fill_tree

    # ── 할 일 ──
    def _part(self, pi):
        return self.app.doc["parts"][pi]

    def _say(self, msg, bad=False):
        sb = self.app.statusBar()
        sb.showMessage(msg)
        sb.setStyleSheet(f"background:{'#fdecea' if bad else '#e8f5ec'};")

    def define(self, pi, fid):
        """fid 를 작업 개체로(None 이면 풂)."""
        part = self._part(pi)
        self.app.push_undo()
        W.define_in_work(part, fid)
        self.app.rebuild_all()
        if fid is None:
            self._say("작업 개체를 풀었습니다 — 끝까지 다시 만듭니다")
        else:
            n = len(W.skipped(part))
            self._say(f"「{W._name(part, fid)}」 를 작업 개체로 정했습니다" + (f" — 뒤 작업 {n}개는 아직 만들지 않습니다" if n else ""))
        return True

    def move(self, pi, fid, to):
        part = self._part(pi)
        if to < 0 or to >= len(part["features"]):
            return False
        before = [dict(f) for f in part["features"]]
        keep = part.get("in_work")
        self.app.push_undo()
        ok, msg = W.try_move(part, fid, to, env=getattr(self.app, "env", None))
        if not ok and keep:   # try_move 이 되돌리는 도중 작업 개체가 잠깐 맨 끝이 되면 풀려 버린다 — 다시 세운다
            part["in_work"] = keep
        if not ok:   # 되돌릴 일이 없었던 실패(막힘)면 되돌리기 칸도 빼 둔다
            try:
                if [f["id"] for f in part["features"]] == [f["id"] for f in before] and getattr(self.app, "undo_stack", None):
                    self.app.undo_stack.pop()
            except Exception:
                pass
        W._flag(part)
        self.app.rebuild_all()
        self._say(msg, bad=not ok)
        return ok

    def step(self, pi, fid, d):
        return self.move(pi, fid, W._index(self._part(pi), fid) + d)

    def after_work(self, pi, fid):
        part = self._part(pi)
        w = W.in_work(part)
        i, j = W._index(part, fid), W._index(part, w)
        return self.move(pi, fid, j if i < j else j + 1)

    # ── 메뉴 ──
    def menu_for(self, item):
        m = self._orig_menu(item)
        d = item.data(0, Qt.UserRole)
        if m is None or not d or d[0] != "feat":
            return m
        _, pi, fid = d
        part = self._part(pi)
        # 작업대의 위로 · 아래로를 안전한 옮기기로 바꾼다
        for a in m.actions():
            if a.text() in ("위로 옮기기", "아래로 옮기기"):
                try:
                    a.triggered.disconnect()
                except Exception:
                    pass
                step = -1 if a.text().startswith("위") else +1
                a.triggered.connect(lambda _=False, s=step: self.step(pi, fid, s))
        m.addSeparator()
        cur = part.get("in_work")
        a = m.addAction("작업 개체로 정의")
        a.setObjectName("inwork_define")
        a.setEnabled(cur != fid)
        a.triggered.connect(lambda: self.define(pi, fid))
        if cur:
            a = m.addAction("작업 개체 풀기(끝까지 만들기)")
            a.setObjectName("inwork_clear")
            a.triggered.connect(lambda: self.define(pi, None))
            if fid != cur:
                a = m.addAction("작업 개체 바로 뒤로 옮기기")
                a.setObjectName("inwork_move")
                a.triggered.connect(lambda: self.after_work(pi, fid))
        return m

    # ── 트리 표시 ──
    def _item(self, pi, fid):
        if self.bench is not None:
            return self.bench._item(pi, fid)
        tree = self.app.tree
        stack = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
        while stack:
            it = stack.pop()
            d = it.data(0, Qt.UserRole)
            if d and d[0] == "feat" and d[1] == pi and d[2] == fid:
                return it
            stack += [it.child(i) for i in range(it.childCount())]
        return None

    def fill_tree(self):
        self._orig_fill()
        for pi, part in enumerate(self.app.doc["parts"]):
            w = part.get("in_work")
            if not w:
                continue
            for f in part["features"]:
                it = self._item(pi, f["id"])
                if it is None:
                    continue
                if f["id"] == w:
                    it.setText(0, it.text(0) + TAG)
                    fn = QFont(it.font(0)); fn.setBold(True); it.setFont(0, fn)
                    it.setForeground(0, QColor("#2e7d32"))
                elif f.get("after_work"):
                    if not it.text(0).startswith("· "):
                        it.setText(0, "· " + it.text(0))
                    it.setForeground(0, QColor("#9e9e9e"))
                    it.setToolTip(0, W.SKIP_MSG)


def install(app):
    if getattr(app, "inwork_ui", None) is None:
        app.inwork_ui = InWorkUI(app)
    return app.inwork_ui
