# 휴티아 실시간 협업 화면(곽두팔 2026-12-11) — 오른쪽 「실시간 협업」 도크 + 위 메뉴 「협업」. 계산은 hutia_live.
#   [들어가기] 공유 공간 폴더 · 내 이름 → 3초마다 들어와 있음 알림 · 소식 읽기 · (자동 받기면) 남이 올린 부품을 받아 다시 만든다.
#   저장하면 고친 부품을 올리고, (자동 올리기면) 다시 만들 때마다 올린다. 앱 코드는 고치지 않고 감싼다.
import os
import time
from PySide6.QtCore import Qt, QTimer, QSettings
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QListWidget, QListWidgetItem,
                               QCheckBox, QFileDialog, QApplication, QDockWidget, QMessageBox, QTabWidget, QInputDialog)
import hutia_live as L

HELP = {
    "join": "들어가기 — ① 공유 공간 폴더(OneDrive · SharePoint 동기화 폴더 등) ② 내 이름 ③ 누르면 공간에 있는 부품을 받고 내 새 부품을 올림",
    "leave": "나가기 — 내 잠금을 모두 풀고 나감",
    "lock": "지금 부품 잠그기 — 잠그면 다른 사람은 이 부품을 못 올림(체크아웃). 다 고치면 「풀기」",
    "unlock": "지금 부품 풀기 — 다른 사람이 고칠 수 있게 함",
    "push": "지금 올리기 — 내가 고친 부품을 공간에 올림(저장해도 올라감)",
    "pull": "지금 받기 — 남이 올린 부품을 받아 다시 만듦. 내가 고치는 중인 부품은 건드리지 않음",
    "theirs": "충돌 부품을 남의 것으로 — 고른 충돌 부품의 내 고침을 버리고 공간 것을 받음",
    "cmt": "코멘트 — 지금 부품에 남김. 고른 점이 있으면 그 자리도 같이",
    "resolve": "해결 — 고른 코멘트를 해결로 표시",
}


def _btn(text, tip, fn):
    b = QPushButton(text); b.setToolTip(tip); b.clicked.connect(fn); return b


def _hm(t):
    return time.strftime("%H:%M:%S", time.localtime(t))


class LivePanel(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app, self.sp, self.conflicts = app, None, []
        self.cfg = QSettings("HuTIA", "live")
        lay = QVBoxLayout(self); lay.setContentsMargins(4, 4, 4, 4)
        h = QHBoxLayout()
        self.root = QLineEdit(self.cfg.value("root", "")); self.root.setPlaceholderText("공유 공간 폴더")
        h.addWidget(self.root); h.addWidget(_btn("…", "폴더 고르기", self.pick)); lay.addLayout(h)
        h = QHBoxLayout()
        self.user = QLineEdit(self.cfg.value("user", os.environ.get("USERNAME", ""))); self.user.setPlaceholderText("내 이름")
        h.addWidget(self.user)
        self.b_join = _btn("들어가기", HELP["join"], self.join); h.addWidget(self.b_join)
        h.addWidget(_btn("나가기", HELP["leave"], self.leave)); lay.addLayout(h)
        h = QHBoxLayout()
        self.auto_pull = QCheckBox("자동 받기"); self.auto_pull.setChecked(True)
        self.auto_push = QCheckBox("자동 올리기"); self.auto_push.setToolTip("다시 만들 때마다 고친 부품을 올림(끄면 저장할 때만)")
        h.addWidget(self.auto_pull); h.addWidget(self.auto_push); lay.addLayout(h)
        self.state = QLabel("들어가지 않음"); self.state.setWordWrap(True); lay.addWidget(self.state)
        self.tabs = QTabWidget(); lay.addWidget(self.tabs)
        # 사람 · 부품
        w = QWidget(); v = QVBoxLayout(w)
        v.addWidget(QLabel("들어와 있는 사람")); self.people = QListWidget(); v.addWidget(self.people)
        v.addWidget(QLabel("부품(잠금 · 마지막 올림)")); self.parts = QListWidget(); v.addWidget(self.parts)
        h = QHBoxLayout()
        for t, k, fn in (("잠그기", "lock", self.lock), ("풀기", "unlock", self.unlock), ("올리기", "push", self.push),
                         ("받기", "pull", self.pull)):
            h.addWidget(_btn(t, HELP[k], fn))
        v.addLayout(h); v.addWidget(_btn("충돌 부품 → 남의 것으로", HELP["theirs"], self.theirs))
        self.tabs.addTab(w, "사람 · 부품")
        # 소식
        self.feed = QListWidget(); self.tabs.addTab(self.feed, "소식")
        # 코멘트
        w = QWidget(); v = QVBoxLayout(w)
        self.cmts = QListWidget(); v.addWidget(self.cmts)
        h = QHBoxLayout(); self.cmt_in = QLineEdit(); self.cmt_in.setPlaceholderText("지금 부품에 코멘트"); self.cmt_in.returnPressed.connect(self.comment)
        h.addWidget(self.cmt_in); h.addWidget(_btn("남기기", HELP["cmt"], self.comment)); h.addWidget(_btn("해결", HELP["resolve"], self.resolve))
        v.addLayout(h); self.tabs.addTab(w, "코멘트")
        self.timer = QTimer(self); self.timer.setInterval(int(L.HEARTBEAT * 600)); self.timer.timeout.connect(self.tick)

    # ───────── 도움 ─────────
    def _doc(self):
        return self.app.doc

    def _cur(self):
        try:
            return self.app.doc["parts"][self.app.cur_part]["name"]
        except Exception:
            return None

    def _msg(self, t):
        self.app.statusBar().showMessage(t)

    def _need(self):
        if self.sp is None:
            QMessageBox.information(self, "실시간 협업", "먼저 「들어가기」를 누르세요"); return False
        return True

    def pick(self):
        d = QFileDialog.getExistingDirectory(self, "공유 공간 폴더", self.root.text())
        if d:
            self.root.setText(d)

    # ───────── 들어가기 · 나가기 ─────────
    def join(self):
        root, user = self.root.text().strip(), self.user.text().strip()
        if not root or not user:
            QMessageBox.warning(self, "실시간 협업", "공유 공간 폴더와 내 이름을 넣으세요"); return
        try:
            self.sp = L.Space(root, user)
            self.sp.heartbeat(self._docname(), self._cur())
            r = self.sp.join(self._doc())
            self.sp.events(only_new=True)  # 옛 소식은 건너뜀
        except Exception as e:
            self.sp = None; QMessageBox.critical(self, "실시간 협업", f"들어가지 못함: {e}"); return
        self.cfg.setValue("root", root); self.cfg.setValue("user", user)
        got = r["pulled"]
        if got["updated"] or got["added"]:
            self.app.rebuild_all()
        self.conflicts = got["conflict"]
        self._msg(f"실시간 협업: 받음 {len(got['updated']) + len(got['added'])} · 올림 {len(r['sent'])}"
                  + (f" · 충돌 {', '.join(self.conflicts)}" if self.conflicts else ""))
        self.b_join.setEnabled(False); self.timer.start(); self.refresh()

    def leave(self):
        if self.sp:
            try:
                self.sp.leave()
            except Exception as e:
                print("나가기 실패:", e)
        self.sp = None; self.timer.stop(); self.b_join.setEnabled(True)
        self.state.setText("들어가지 않음"); self.people.clear(); self.parts.clear()

    def _docname(self):
        p = getattr(self.app, "path", None)
        return os.path.basename(p) if p else "(저장 안 함)"

    # ───────── 잠금 · 올리기 · 받기 ─────────
    def lock(self):
        if not self._need(): return
        n = self._cur()
        if n and not self.sp.lock(n):
            QMessageBox.information(self, "실시간 협업", f"「{n}」은 {self.sp.lock_owner(n)} 님이 고치는 중입니다")
        self.refresh()

    def unlock(self):
        if not self._need(): return
        n = self._cur()
        if n:
            if self.sp.changed(self._doc()) and n in self.sp.changed(self._doc()):
                self.push()
            self.sp.unlock(n)
        self.refresh()

    def push(self, note=""):
        if not self._need(): return None
        r = self.sp.publish(self._doc(), note=note or "")
        self.conflicts = sorted(set(self.conflicts) | set(r["conflict"]))
        t = f"올림 {len(r['sent'])}"
        if r["locked"]:
            t += f" · 잠겨서 못 올림: {', '.join(r['locked'])}"
        if r["conflict"]:
            t += f" · 충돌(남이 먼저 올림): {', '.join(r['conflict'])} — 「받기」 뒤 정하세요"
        self._msg("실시간 협업: " + t); self.refresh()
        return r

    def pull(self, quiet=False):
        if not self._need(): return None
        r = self.sp.pull(self._doc())
        self.conflicts = sorted(set(self.conflicts) | set(r["conflict"]))
        if r["updated"] or r["added"]:
            self._rebuilding = True
            try:
                self.app.rebuild_all()
            finally:
                self._rebuilding = False
            self._msg(f"실시간 협업: 받음 {', '.join(r['updated'] + r['added'])}")
        elif not quiet:
            self._msg("실시간 협업: 새로 받을 것 없음")
        if r["conflict"] and not quiet:
            self._msg(f"⚠ 충돌: {', '.join(r['conflict'])} — 내 고침을 지켰습니다. 남의 것을 쓰려면 「충돌 부품 → 남의 것으로」")
        self.refresh()
        return r

    def theirs(self):
        if not self._need() or not self.conflicts: return
        n, ok = QInputDialog.getItem(self, "충돌 부품", "남의 것으로 바꿀 부품", self.conflicts, 0, False)
        if ok and n and self.sp.take_theirs(self._doc(), n):
            self.conflicts.remove(n); self.app.push_undo(); self.app.rebuild_all(); self.refresh()

    # ───────── 코멘트 ─────────
    def comment(self):
        if not self._need(): return
        t, n = self.cmt_in.text().strip(), self._cur()
        if not t or not n: return
        at = getattr(self.app, "last_pick_point", None)
        self.sp.comment(n, t, at=at); self.cmt_in.clear(); self.refresh()

    def resolve(self):
        if not self._need(): return
        it = self.cmts.currentItem()
        if it and it.data(Qt.UserRole):
            self.sp.resolve(it.data(Qt.UserRole)); self.refresh()

    # ───────── 3초마다 ─────────
    def tick(self):
        if self.sp is None: return
        try:
            self.sp.heartbeat(self._docname(), self._cur())
            ev = self.sp.events()
            for e in ev:
                it = QListWidgetItem(f"{_hm(e['t'])} {e['user']} · {e['kind']}" + (f" · {e['part']}" if e.get("part") else "")
                                     + (f" — {e['text']}" if e.get("text") else ""))
                self.feed.insertItem(0, it)
            while self.feed.count() > 300:
                self.feed.takeItem(self.feed.count() - 1)
            if ev and any(e["kind"] == "올림" for e in ev) and self.auto_pull.isChecked():
                self.pull(quiet=True)
            elif ev:
                self.refresh()
            n = self._cur()
            if n and not self.sp.can_edit(n):
                self._msg(f"🔒 「{n}」은 {self.sp.lock_owner(n)} 님이 고치는 중 — 여기서 고친 것은 올라가지 않습니다")
        except Exception as e:
            self.state.setText(f"⚠ 공간을 못 읽음: {e}")

    def refresh(self):
        if self.sp is None: return
        s = self.sp.summary(); me = self.sp.user
        self.state.setText(f"{me} · {self.sp.root} · 들어온 사람 {len(s['online'])} · 잠금 {len(s['locks'])}"
                           + (f" · 충돌 {len(self.conflicts)}" if self.conflicts else ""))
        self.people.clear()
        for o in self.sp.online():
            self.people.addItem(f"● {o['user']}" + (" (나)" if o["user"] == me else "") + (f" — {o['part']}" if o.get("part") else ""))
        self.parts.clear()
        changed = set(self.sp.changed(self._doc()))
        for p in self._doc()["parts"]:
            n = p["name"]; owner = s["locks"].get(n); last = s["parts"].get(n)
            t = ("🔒 " + owner + " · " if owner else "") + n
            if last:
                t += f" · v{last['seq']} {last['by']} {_hm(last['t'])}"
            if n in changed:
                t += " · 내가 고침"
            if n in self.conflicts:
                t += " · ⚠ 충돌"
            if s["open_comments"].get(n):
                t += f" · 💬{s['open_comments'][n]}"
            it = QListWidgetItem(t)
            if n in self.conflicts:
                it.setBackground(QColor("#fdecea"))
            elif owner and owner != me:
                it.setBackground(QColor("#fff4d6"))
            self.parts.addItem(it)
        self.cmts.clear()
        for c in self.sp.comments(self._cur()):
            it = QListWidgetItem(("✔ " if c["resolved"] else "") + f"{_hm(c['t'])} {c['user']}: {c['text']}")
            it.setData(Qt.UserRole, c["id"])
            if c["resolved"]:
                it.setForeground(QColor("#888"))
            self.cmts.addItem(it)


def install(app):
    """오른쪽 「실시간 협업」 도크 · 위 메뉴 「협업」. 두 번 불러도 한 번만."""
    if getattr(app, "live_panel", None) is not None:
        return app.live_panel
    p = LivePanel(app); app.live_panel = p; p._rebuilding = False
    app.dock_live = QDockWidget("실시간 협업"); app.dock_live.setObjectName("dock_live"); app.dock_live.setWidget(p)
    app.addDockWidget(Qt.RightDockWidgetArea, app.dock_live)
    if getattr(app, "dock_prop", None) is not None:
        app.tabifyDockWidget(app.dock_prop, app.dock_live); app.dock_prop.raise_()
    import hutia_model as M
    orig_save, orig_rebuild = M.save, app.rebuild_all

    def save(doc, path, *a, **k):  # 저장 단추는 앱이 처음에 묶어 두어 file_save 를 감쌀 수 없다 — 저장 함수를 감싼다
        r = orig_save(doc, path, *a, **k)
        if p.sp is not None and doc is app.doc:
            try:
                p.push(note="저장")
            except Exception as e:
                print("저장 뒤 올리기 실패:", e)
        return r

    def rebuild_all(*a, **k):
        r = orig_rebuild(*a, **k)
        if p.sp is not None and p.auto_push.isChecked() and not p._rebuilding:
            try:
                if p.sp.changed(app.doc):
                    p.push(note="자동")
            except Exception as e:
                print("자동 올리기 실패:", e)
        elif p.sp is not None:
            p.refresh()
        return r
    M.save, app.rebuild_all = save, rebuild_all
    m = app.menuBar().addMenu("협업")
    m.addAction("실시간 협업 창", lambda: (app.dock_live.show(), app.dock_live.raise_()))
    m.addAction("들어가기", p.join); m.addAction("지금 부품 잠그기", p.lock); m.addAction("지금 부품 풀기", p.unlock)
    m.addAction("올리기", p.push); m.addAction("받기", p.pull); m.addAction("나가기", p.leave)
    QApplication.instance().aboutToQuit.connect(p.leave)  # 끌 때 내 잠금을 푼다
    return p
