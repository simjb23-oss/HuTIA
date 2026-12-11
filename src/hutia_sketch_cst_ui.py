# 휴티아 스케치 구속 화면(주철민 2026-12-10) — hutia_sketch_ui.SketchEditor 위에 얹는다(그 파일 · hutia_app.py 는 그대로).
#   · 그림판의 치수 글자를 두 번 누르면 그 자리에서 바로 고침(Enter) → 모양이 따라 움직임
#   · 구속 끄기 / 다시 켜기(꺼 둔 구속은 sk["cons_off"] 에 남아 다음에 열어도 보임) · 지우기 · Ctrl+Z
#   · 서로 부딪히는 구속 목록(누르면 왼쪽 목록에서 그 구속을 고름 → 지우기 · 끄기)
#   · 빠르게 그리기: 자동 구속(거의 수평 · 수직 · 끝점 일치 · 가운데 · 접선 · 원점, Shift 로 끔) · 스냅(끝점 · 가운데 · 중심 · 원점 · 격자, 표시)
#     · 선을 그리는 중 숫자를 치면 그 길이로(Enter)
#   · 한국어 화면은 한글만, 영어(중국어) 화면은 영어만 — 위 글 · 단추 이름 · 구속 목록 · 아래 줄 알림 · 풍선 도움말 · 값 묻는 창
#   · 3D 요소 투영(카티아 Project 3D Elements): 앞 입체의 모서리를 눌러 고정 투영선으로 넣는다(sk["proj"]) —
#     원래 모양이 바뀌면 다시 만들 때 따라간다(hutia_partdesign.proj_update)
#   · 앱에 붙이기: attach(app) — 앱의 open_sketch 를 이 화면으로 바꾼다(hutia_partdesign_ui.attach 안에서 부름)
import copy, math

import re
from PySide6.QtWidgets import QToolButton, QLineEdit, QListWidget, QListWidgetItem, QLabel, QDialog, QMessageBox, QWidget
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen, QPolygonF
from PySide6.QtCore import Qt, QEvent, QRectF, QPointF

import hutia_sketch_ui as SU
from hutia_sketch import Sketch, VALUE_CONS

OFF_ROLE = Qt.UserRole + 1
_COUNT = {"p": "pts", "l": "lines", "c": "circles", "s": "splines"}


class CstSketchEditor(SU.SketchEditor):
    """스케치 화면 + 구속 고치기(그림판 두 번 누르기 · 끄기 · 부딪힘 목록)."""

    def __init__(self, parent, sk_dict, plane_label="XY", background=None, env=None, lang=None, proj_source=None):
        sk_dict = sk_dict or {}
        off = copy.deepcopy(sk_dict.get("cons_off") or [])
        self.lang = "ko" if (lang or getattr(parent, "lang", "ko")) == "ko" else "en"   # 중국어 화면은 영어로
        self.proj = copy.deepcopy(sk_dict.get("proj") or []); self._proj_stack = []
        self.proj_src = proj_source; self.proj_mode = False; self._proj_lines = None
        super().__init__(parent, sk_dict, plane_label, background=background, env=env)
        self.keep.pop("proj", None)
        self.off = off; self._off_stack = []; self.inline = None; self.inline_i = None
        self.auto_on, self.grid_snap = True, True; self._shift = False; self._force = None; self._marks = {}
        self.snap_info = None; self.len_edit = None
        # 왼쪽 목록 아래: 끄기 단추 · 부딪히는 구속 목록
        lay = self.cons_list.parentWidget().layout()
        at = lay.indexOf(self.cons_list) + 1
        b = SU._btn("고른 구속 끄기 / 다시 켜기"); b.setObjectName("cst_toggle"); b.clicked.connect(self.toggle_constraint)
        b.setToolTip("구속을 지우지 않고 잠시 빼 둡니다(⏸). 다시 누르면 켜집니다"); lay.insertWidget(at, b); self.toggle_btn = b
        self.conf_head = QLabel("부딪히는 구속 — 없음"); self.conf_head.setObjectName("cst_conf_head")
        self.conf_list = QListWidget(); self.conf_list.setFixedWidth(250); self.conf_list.setMaximumHeight(130)
        self.conf_list.itemClicked.connect(self._conf_clicked)
        lay.addWidget(self.conf_head); lay.addWidget(self.conf_list)
        for x in self.findChildren(QToolButton):   # 툴바 이름을 요청대로 「같은 길이」
            if x.text().startswith("= 같게"):
                x.setText("= 같은 길이(Equal)")
        self._add_draw_buttons()
        self.overlay = _Overlay(self)
        self.canvas.installEventFilter(self)
        self.canvas.snap_point = self.snap_point   # 그리기 도구가 누른 자리를 이 스냅으로
        self._translate(plane_label); self._tips()
        self.refresh()
        self.say(self.msg.text())   # 처음 도움말도 지금 말로

    # ── 되돌리기: 꺼 둔 구속도 같이 ──
    def checkpoint(self):
        super().checkpoint()
        st = getattr(self, "_off_stack", None)
        if st is not None:
            st.append(copy.deepcopy(self.off)); del st[:-100]
            self._proj_stack.append(copy.deepcopy(self.proj)); del self._proj_stack[:-100]

    def undo(self):
        if not self.undo_stack:
            return
        if getattr(self, "_off_stack", None):
            self.off = self._off_stack.pop()
        if getattr(self, "_proj_stack", None):
            self.proj = self._proj_stack.pop()
        self._close_inline()
        super().undo()

    # ── 목록 ──
    def refresh(self):
        super().refresh()
        if not hasattr(self, "conf_list"):
            return
        for k, o in enumerate(self.off):
            c = o["c"]
            args = [SU.TAG[t] + str(a) for t, a in zip(SU.SCHEMA.get(c[0], ""), c[1:]) if t != "v"]
            v = (" = " + (o.get("expr") or f"{c[-1]:g}")) if c[0] in VALUE_CONS else ""
            it = QListWidgetItem(f"⏸ 꺼짐  {SU.NAMES.get(c[0], c[0])}  {' '.join(args)}{v}")
            it.setData(OFF_ROLE, k); it.setForeground(QColor("#888888")); self.cons_list.addItem(it)
        st = self.state or {}
        conf, red = st.get("conflict", []), st.get("redundant", [])
        self.conf_list.clear()
        for i in list(conf) + [j for j in red if j not in conf]:
            it = QListWidgetItem(("✗ " if i in conf else "⚠ ") + self._label(i)); it.setData(Qt.UserRole, i)
            it.setForeground(QColor(SU.RED if i in conf else SU.PURPLE)); self.conf_list.addItem(it)
        if conf:
            self.conf_head.setText(self.T(f"부딪히는 구속 {len(conf)}개 — 이것끼리 서로 맞지 않습니다", f"{len(conf)} conflicting constraints — they cannot all hold"))
            self.conf_head.setStyleSheet(f"color:{SU.RED};font-weight:bold")
        elif red:
            self.conf_head.setText(self.T(f"겹치는 구속 {len(red)}개 — 하나를 지우거나 끄세요", f"{len(red)} redundant constraints — delete or deactivate one"))
            self.conf_head.setStyleSheet(f"color:{SU.PURPLE};font-weight:bold")
        else:
            self.conf_head.setText(self.T("부딪히는 구속 — 없음", "Conflicts — none")); self.conf_head.setStyleSheet("color:#4a6572")
        self._lang_list(); self._dof_text()
        if hasattr(self, "join_lbl"):
            j, o = self.joins(), [p for p in self.sk.fixed if self._at_origin(p)]
            self.join_lbl.setText(self.T(f"이음(끝점 일치) {j}개" + (f" · 원점 일치 {len(o)}" if o else ""),
                                         f"Joined endpoints {j}" + (f" · on origin {len(o)}" if o else "")))

    def _label(self, i):
        c = self.sk.cons[i]
        args = [SU.TAG[t] + str(a) for t, a in zip(SU.SCHEMA.get(c[0], ""), c[1:]) if t != "v"]
        v = (" = " + (self.exprs[i] or f"{c[-1]:g}")) if c[0] in VALUE_CONS else ""
        return f"#{i} {SU.NAMES.get(c[0], c[0])} {' '.join(args)}{v}"

    def conflicts(self):
        """지금 부딪히는 구속 번호들(빨강)."""
        return list((self.state or {}).get("conflict", []))

    def _conf_clicked(self, item):
        i = item.data(Qt.UserRole)
        self.cons_list.clearSelection()
        for r in range(self.cons_list.count()):
            it = self.cons_list.item(r)
            if it.data(Qt.UserRole) == i and it.data(OFF_ROLE) is None:
                it.setSelected(True); self.cons_list.scrollToItem(it)
        self.say(f"{self._label(i)} 을 골랐습니다 — [고른 구속 지우기] 또는 [끄기]")

    # ── 끄기 / 켜기 ──
    def _selected(self):
        on = sorted({it.data(Qt.UserRole) for it in self.cons_list.selectedItems()
                     if it.data(Qt.UserRole) is not None and it.data(OFF_ROLE) is None}, reverse=True)
        off = sorted({it.data(OFF_ROLE) for it in self.cons_list.selectedItems() if it.data(OFF_ROLE) is not None}, reverse=True)
        return on, off

    def toggle_constraint(self, on=None, off=None):
        """고른 구속을 끄고(cons → off), 꺼 둔 것은 다시 켠다. 번호를 주면 그것으로(시험용)."""
        if on is None and off is None:
            on, off = self._selected()
        on, off = sorted(on or [], reverse=True), sorted(off or [], reverse=True)
        if not on and not off:
            self.say("왼쪽 목록에서 끄거나 켤 구속을 고르세요"); return False
        self.checkpoint(); self._names()
        back, bad = [], 0
        for k in off:
            o = self.off.pop(k)
            if self._valid(o["c"]):
                back.append(o)
            else:
                bad += 1
        for i in on:
            c = list(self.sk.cons[i])
            self.off.append({"c": c, "expr": self.exprs[i], "name": self.names[i]})
            del self.sk.cons[i]; del self.exprs[i]; del self.names[i]
        for o in back:
            self.sk.cons.append(tuple(o["c"])); self.exprs.append(o.get("expr")); self.names.append(o.get("name"))
        self.after_change()
        msg = []
        if on:
            msg.append(f"구속 {len(on)}개를 껐습니다(⏸)")
        if back:
            msg.append(f"{len(back)}개를 다시 켰습니다")
        if bad:
            msg.append(f"{bad}개는 걸린 도형이 없어져 뺐습니다")
        self.say(" · ".join(msg))
        return True

    def _valid(self, c):
        for t, a in zip(SU.SCHEMA.get(c[0], ""), c[1:]):
            if t in _COUNT and not (isinstance(a, int) and 0 <= a < len(getattr(self.sk, _COUNT[t]))):
                return False
        return True

    def delete_constraint(self):
        """지우기: 꺼 둔 구속(⏸)도 지울 수 있다."""
        _, off = self._selected()
        if off:
            self.checkpoint()
            for k in off:
                del self.off[k]
            for it in self.cons_list.selectedItems():
                if it.data(OFF_ROLE) is not None:
                    it.setSelected(False)
            if not self.cons_list.selectedItems():
                self.after_change(); self.say(f"꺼 둔 구속 {len(off)}개를 지웠습니다"); return
        super().delete_constraint()

    def _remove(self, dl, dc, dp, ds, loose=()):
        """도형을 지우면 번호가 바뀌니 꺼 둔 구속은 같이 뺀다(되돌리기로 살아남). 투영 기록은 고정 점 자리로 다시 찾는다."""
        n = len(self.off)
        keep = [(r, [tuple(self.sk.pts[i]) for i in r["pts"]]) for r in getattr(self, "proj", [])]
        super()._remove(dl, dc, dp, ds, loose)
        if keep:
            self.proj = []
            for r, xy in keep:
                ids = []
                for q in xy:
                    i = next((k for k, p in enumerate(self.sk.pts) if k in self.sk.fixed and k not in ids and abs(p[0] - q[0]) < 1e-9 and abs(p[1] - q[1]) < 1e-9), None)
                    if i is None:
                        break
                    ids.append(i)
                if len(ids) == len(xy):
                    self.proj.append(dict(r, pts=ids))
        if n and (dl or dc or dp or ds):
            self.off = []; self.refresh(); self.say(f"도형을 지워 꺼 둔 구속 {n}개도 뺐습니다(Ctrl+Z 로 되돌림)")

    # ── 치수 글자 두 번 누르기 → 바로 고치기 ──
    def dim_rects(self):
        """그림판에 쓴 치수 글자 자리 [(구속 번호, 화면 사각형)] — SketchCanvas._dims 와 같은 자리."""
        sk, cv = self.sk, self.canvas
        fm = QFontMetricsF(SU.ui_font(8)); out = []
        for i, c in enumerate(sk.cons):
            k = c[0]
            if k not in VALUE_CONS:
                continue
            v = self.exprs[i] or f"{c[-1]:g}"
            if k == "length":
                a, b = sk.lines[c[1]]; m = SU._mid(sk.pts[a], sk.pts[b]); t = v
            elif k in ("radius", "diameter"):
                cc, r = sk.circles[c[1]]; p = sk.pts[cc]; m = (p[0] + r * 0.7, p[1] + r * 0.7); t = ("R" if k == "radius" else "Ø") + v
            elif k == "distance":
                m = SU._mid(sk.pts[c[1]], sk.pts[c[2]]); t = v
            elif k == "angle":
                a, b = sk.lines[c[1]]; m = sk.pts[a]; t = v + "°"
            elif k == "line_dist":
                a, b = sk.lines[c[2]]; m = SU._mid(sk.pts[a], sk.pts[b]); t = "↔" + v
            elif k == "radius_offset":
                cc, r = sk.circles[c[2]]; p = sk.pts[cc]; m = (p[0] - r * 0.7, p[1] + r * 0.7); t = "R+" + v
            else:
                continue
            if self.names_at(i):
                t = f"{self.names_at(i)} {t}"
            s = cv.to_s(*m)
            out.append((i, QRectF(s.x() + 2, s.y() - 4 - fm.ascent() - 2, fm.horizontalAdvance(t) + 6, fm.height() + 4)))
        return out

    def dim_at(self, sp):
        for i, r in self.dim_rects():
            if r.contains(sp):
                return i
        return None

    def eventFilter(self, obj, ev):
        cv = self.canvas
        if obj is cv:
            et = ev.type()
            if et == QEvent.Resize:
                self.overlay.setGeometry(cv.rect())
            elif et == QEvent.MouseButtonPress and self.proj_mode and ev.button() == Qt.LeftButton:
                k = self.proj_hit(ev.position())
                if k is None:
                    self.say(self.T("3D 모서리(주황 점선)를 누르세요 — 다 했으면 [3D 요소 투영]을 다시 누르세요",
                                    "Click a 3D edge (orange dashes) — click [Project 3D Elements] again when done"))
                else:
                    self.project(k)
                return True
            elif et == QEvent.MouseButtonPress:
                self._shift = bool(ev.modifiers() & Qt.ShiftModifier)
            elif (et == QEvent.MouseMove and cv.tool in DRAW_TOOLS and cv.pan_from is None
                  and cv.zoom_from is None and cv.drag_pt is None):
                self._shift = bool(ev.modifiers() & Qt.ShiftModifier)
                SU.SketchCanvas.mouseMoveEvent(cv, ev)
                q, kind, _ = self.snap(ev.position())
                pt = self.sk.pts[q] if isinstance(q, int) else q
                cv.mouse = cv.to_s(*pt)   # 미리 보기 고무줄도 붙은 자리로
                self.snap_info = (kind, cv.to_s(*pt), self._hint(pt))
                cv.update(); self.overlay.update()
                return True
            elif et == QEvent.KeyPress and ev.text() and ev.text() in "0123456789.=" and cv.tool == "line" and cv.chain:
                if self.len_edit is not None:
                    self.len_edit.insert(ev.text())
                else:
                    self.start_length(ev.text())
                return True
        if obj is self.len_edit and ev.type() == QEvent.KeyPress and ev.key() == Qt.Key_Escape:
            self._close_length(); self.say(self.T("길이 넣기를 그만뒀습니다", "Length input cancelled")); return True
        if obj is self.canvas and ev.type() == QEvent.MouseButtonDblClick and ev.button() == Qt.LeftButton:
            i = self.dim_at(ev.position())
            if i is not None:
                self.canvas.drag_pt = None
                if self.undo_stack and self._drag_noop():
                    self.undo_stack.pop(); self._off_stack and self._off_stack.pop(); self._proj_stack and self._proj_stack.pop()
                self.start_inline(i); return True
        if obj is self.inline and ev.type() == QEvent.KeyPress and ev.key() == Qt.Key_Escape:
            self._close_inline(); self.say(self.T("고치기를 그만뒀습니다", "Edit cancelled")); return True
        return super().eventFilter(obj, ev)

    def _drag_noop(self):
        """두 번 누르기의 첫 누르기가 점 끌기 되돌림 칸을 쌓았는데 움직이지 않았으면 True."""
        d = self.undo_stack[-1][0]
        return d.get("pts") == self.sk.to_dict().get("pts") and len(d.get("cons", [])) == len(self.sk.cons)

    def start_inline(self, i):
        """치수 i 위에 입력 칸을 띄운다. Enter = 고치기, Esc = 그만."""
        self._close_inline()
        r = dict(self.dim_rects()).get(i)
        if r is None:
            return None
        c = self.sk.cons[i]
        e = QLineEdit(self.exprs[i] or f"{c[-1]:g}", self.canvas); e.setObjectName("cst_inline")
        e.setGeometry(int(r.x()) - 2, int(r.y()) - 2, max(80, int(r.width()) + 30), int(r.height()) + 6)
        e.setStyleSheet("background:white;color:black;border:2px solid #1565c0")
        e.selectAll(); e.returnPressed.connect(self._inline_done); e.installEventFilter(self)
        e.show(); e.setFocus()
        self.inline, self.inline_i = e, i
        self.say(f"{SU.NAMES.get(c[0], c[0])} 값을 고치고 Enter (Esc = 그만, =식 가능)")
        return e

    def _inline_done(self):
        if self.inline is None:
            return
        i, t = self.inline_i, self.inline.text()
        if self.set_value(i, t):
            self._close_inline()

    def _close_inline(self):
        e = getattr(self, "inline", None)
        if e is not None:
            self.inline = None; self.inline_i = None
            e.hide(); e.deleteLater(); self.canvas.setFocus()

    def set_value(self, i, text):
        """치수 i 를 text(숫자 또는 =식)로 고치고 다시 푼다. 못 맞추면 되돌리고 False."""
        t = str(text).strip()
        c = self.sk.cons[i]
        try:
            v = self._eval(t)
        except Exception as e:
            self.say(f"⚠ 값을 읽지 못했습니다: {e}"); return False
        if c[0] in ("length", "distance", "radius", "diameter") and v <= 0:
            self.say("⚠ 0 보다 커야 합니다"); return False
        old = c[-1]
        self.checkpoint()
        self.sk.cons[i] = tuple(c[:-1]) + (v,); self.exprs[i] = t if t.startswith("=") else None
        ok, err = self.sk.solve()
        if not ok:
            self.undo(); self.say("⚠ 그 값으로는 다른 구속과 맞지 않아 되돌렸습니다"); return False
        self.refresh(); self.say(f"{SU.NAMES.get(c[0], c[0])} {old:g} → {v:g} — 모양이 따라 움직였습니다")
        return True

    # ── 말: 한국어 화면은 한글만, 영어 화면은 영어만 ──
    def T(self, ko, en):
        return en if getattr(self, "lang", "ko") == "en" else ko

    def say(self, t):
        """아래 줄 알림 — 영어 화면이면 영어로(앞 화면 hutia_sketch_ui 가 쓰는 한글 알림도)."""
        super().say(say_en(t) if getattr(self, "lang", "ko") == "en" else t)

    def _ask(self, title, cur):
        if getattr(self, "lang", "ko") == "en":
            import hutia_sketch_ui as _SU
            orig = _SU.QInputDialog.getText
            hint = "Number, or =expression (e.g. =screw_d/2 + 1)" if self.env else "Number"
            _SU.QInputDialog.getText = lambda parent, t, h, text="": orig(parent, ASK_EN.get(t, say_en(t)), hint, text=text)
            try:
                return super()._ask(title, cur)
            finally:
                _SU.QInputDialog.getText = orig
        return super()._ask(title, cur)

    def _tr(self, text):
        """「아이콘 한글(English) 꼬리」 · 「English · 한글」 꼴 글을 지금 말 하나로."""
        s = text.replace("\n", " ").strip()
        if s in KO_EN:
            return self.T(s, KO_EN[s])
        m = re.match(r"^([A-Za-z][A-Za-z ]*) · (.+)$", s)   # 「Profile · 그리기」
        if m:
            return self.T(m.group(2), m.group(1))
        m = re.match(r"^(\S+ )?(.+?) ?\(([^()]*[A-Za-z][^()]*)\)(.*)$", s)   # 「⊡ 치수(Constraint)」 · 「↶ 되돌리기(Undo) Ctrl+Z」
        if m:
            icon, ko, en, tail = m.group(1) or "", m.group(2), m.group(3), m.group(4)
            return (icon + self.T(ko, en) + tail).strip()
        return self.T(s, KO_EN.get(s, s))

    def _translate(self, plane_label):
        lbl = plane_label if self.lang == "ko" else PLANE_EN.get(plane_label, plane_label)
        self.setWindowTitle(self.T(f"스케처 — {lbl}", f"Sketcher — {lbl}"))
        for b in self.findChildren(QToolButton):
            if b.text():
                if b is self.exit_btn:
                    b.setText(self.T("⏏ 스케치 나가기", "⏏ Exit workbench")); continue
                b.setText(self._tr(b.text()))
        if self.lang == "en":   # 풍선 도움말: 「English — 한글」 은 앞쪽, 나머지는 표에서
            for w in self.findChildren(QWidget):
                tip = w.toolTip()
                if tip and HANGUL.search(tip):
                    m = re.match(r"^([^가-힣]+?) — .*$", tip)
                    w.setToolTip(m.group(1) if m else TIP_EN.get(tip, say_en(tip)))
        for w in self.findChildren(QLabel):
            s = w.text()
            if s.startswith("Sketch — "):
                w.setText(self.T(f"스케치 — {plane_label}", f"Sketch — {lbl}"))
            elif s.startswith("Constraints"):
                w.setText(self.T("걸린 구속(두 번 눌러 값 고치기)", "Constraints (double-click to edit)"))
            elif " · " in s and re.match(r"^[A-Za-z]", s):
                w.setText(self._tr(s))

    def _dof_text(self):
        t = self.dof_lbl.text()
        m = re.search(r"(\d+)개", t); n = m.group(1) if m else ""
        f = re.search(r"자유도 (\d+)", t); dof = f.group(1) if f else ""
        if self.lang == "en" and HANGUL.search(self.dof_lbl.toolTip()):
            self.dof_lbl.setToolTip(TIP_EN.get(self.dof_lbl.toolTip(), ""))
        if t.startswith("완전 구속"):
            self.dof_lbl.setText(self.T("완전 구속", "Iso-constrained"))
        elif t.startswith("덜 구속"):
            self.dof_lbl.setText(self.T(f"덜 구속 · 남은 자유도 {dof}", f"Under-constrained · {dof} DOF left"))
        elif "어긋남" in t:
            self.dof_lbl.setText(self.T(f"구속 어긋남 {n}개", f"Inconsistent · {n}") + (self.T(f" · 자유도 {dof}", f" · {dof} DOF") if dof else ""))
        elif "넘침" in t:
            self.dof_lbl.setText(self.T(f"구속 넘침 {n}개", f"Over-constrained · {n}") + (self.T(f" · 자유도 {dof}", f" · {dof} DOF") if dof else ""))

    def _lang_list(self):
        """구속 목록 글: 원점에 고정된 점은 「원점 일치」, 영어 화면이면 구속 이름 · 꼬리 글을 영어로."""
        for lst in (self.cons_list, self.conf_list):
            for r in range(lst.count()):
                it = lst.item(r); s = it.text()
                m = re.match(r"^고정  P(\d+)$", s)
                if m and self._at_origin(int(m.group(1))):
                    s = f"원점 일치  P{m.group(1)}"
                if self.lang == "en":
                    for ko, en in LIST_EN:
                        s = s.replace(ko, en)
                it.setText(s)

    # ── 빠르게 그리기: 단추 ──
    def _add_draw_buttons(self):
        lay = self.exit_btn.parentWidget().layout()
        at = next((k for k in range(lay.count()) if isinstance(lay.itemAt(k).widget(), QToolButton)
                   and lay.itemAt(k).widget().text().startswith("⧉")), lay.count())
        self.auto_btn = SU._btn("⚡ 자동 구속(Auto constraints)", checkable=True); self.auto_btn.setChecked(True); self.auto_btn.setObjectName("cst_auto")
        self.auto_btn.toggled.connect(lambda v: setattr(self, "auto_on", v))
        self.grid_btn = SU._btn("# 격자 붙기(Snap to grid)", checkable=True); self.grid_btn.setChecked(True); self.grid_btn.setObjectName("cst_grid")
        self.grid_btn.toggled.connect(lambda v: setattr(self, "grid_snap", v))
        lay.insertWidget(at, self.auto_btn); lay.insertWidget(at + 1, self.grid_btn)
        self.proj_btn = SU._btn("⇣ 3D 요소 투영(Project 3D Elements)", checkable=True); self.proj_btn.setObjectName("cst_project")
        self.proj_btn.toggled.connect(self.set_project_mode); lay.insertWidget(at + 2, self.proj_btn)
        self.proj_btn.setEnabled(self.proj_src is not None)
        self.join_lbl = QLabel(""); self.join_lbl.setObjectName("cst_joins"); self.join_lbl.setStyleSheet("color:#4a6572")
        cl = self.cons_list.parentWidget().layout(); cl.insertWidget(cl.indexOf(self.cons_list), self.join_lbl)

    def _tips(self):
        self.auto_btn.setToolTip(self.T("그릴 때 수평 · 수직 · 끝점 일치 · 가운데 · 접선 · 원점을 저절로 겁니다(Shift 를 누르고 그리면 그 한 번은 끔)",
                                        "Adds horizontal / vertical / coincidence / midpoint / tangency / origin while drawing (hold Shift to skip)"))
        self.grid_btn.setToolTip(self.T("끝점 · 가운데 점 · 중심 · 원점이 없으면 격자에 붙습니다", "Snaps to the grid when no end / mid / center / origin point is near"))
        self.proj_btn.setToolTip(self.T("앞 입체의 모서리(옆 면 모서리 · 구멍 테두리)를 눌러 투영선(노랑, 고정)으로 넣습니다 — 원래 모양이 바뀌면 따라 바뀝니다",
                                        "Click edges of the 3D part to add them as projected (yellow, fixed) geometry — they follow when the part changes")
                                 if self.proj_src is not None else self.T("앞에 입체가 없어 투영할 모서리가 없습니다", "No 3D part before this sketch"))

    # ── 스냅 ──
    def grid_step(self):
        step, sc = 10.0, self.canvas.scale
        while step * sc < 18:
            step *= 5
        while step * sc > 120:
            step /= 5
        return step / 2 if step * sc >= 40 else step   # 격자 칸이 넓으면 반 칸까지 붙는다

    def snap(self, sp):
        """화면 점 → (점 번호 또는 (x, y), 종류, 덧붙일 것). 끝점 · 중심 > 원점 > 가운데 점 > 격자."""
        cv, sk = self.canvas, self.sk
        h = cv.hit(sp, "p")
        if h:
            centers = {c for c, _ in sk.circles}
            return h[1], ("center" if h[1] in centers else "end"), None
        if SU._dist(cv.to_s(0, 0), sp) <= SU.SNAP_PX:
            return (0.0, 0.0), "origin", None
        best = None
        for li, (a, b) in enumerate(sk.lines):
            m = SU._mid(sk.pts[a], sk.pts[b]); d = SU._dist(cv.to_s(*m), sp)
            if d <= SU.SNAP_PX and (best is None or d < best[0]):
                best = (d, m, li)
        if best:
            return (float(best[1][0]), float(best[1][1])), "mid", best[2]
        x, y = cv.to_m(sp)
        if self.grid_snap:
            g = self.grid_step()
            return (round(x / g) * g + 0.0, round(y / g) * g + 0.0), "grid", None
        return (x, y), None, None

    def snap_point(self, sp):
        if self._force is not None:
            return self._force
        q, kind, extra = self.snap(sp)
        if kind in ("origin", "mid") and not self._shift:
            self._marks[(round(q[0], 6), round(q[1], 6))] = (kind, extra)
        return q

    def _hint(self, pt):
        """지금 마우스 자리에 놓으면 걸릴 자동 구속 미리 표시(수평 · 수직 · 접선), Shift 면 「자동 끔」."""
        cv = self.canvas
        if not self.auto_on:
            return ""
        if self._shift:
            return self.T("Shift: 자동 구속 끔", "Shift: no auto constraints")
        if cv.tool != "line" or not cv.chain:
            return ""
        P = self.sk.pts[cv.chain[-1]]
        dx, dy = pt[0] - P[0], pt[1] - P[1]
        L = math.hypot(dx, dy)
        if L < 1e-9:
            return ""
        ang = math.degrees(math.atan2(dy, dx)) % 180
        out = []
        if min(ang, 180 - ang) < 3:
            out.append(self.T("수평", "H"))
        elif abs(ang - 90) < 3:
            out.append(self.T("수직", "V"))
        for c, r in self.sk.circles:
            C = self.sk.pts[c]
            d = abs(dx * (P[1] - C[1]) - (P[0] - C[0]) * dy) / L
            tol = max(0.03 * r, 6 / max(cv.scale, 1e-9))
            if abs(d - r) <= tol and abs(math.dist(pt, C) - r) <= tol:
                out.append(self.T("접선", "tangent")); break
        return " · ".join(out)

    def _at_origin(self, p):
        return 0 <= p < len(self.sk.pts) and p in self.sk.fixed and abs(self.sk.pts[p][0]) < 1e-9 and abs(self.sk.pts[p][1]) < 1e-9

    def joins(self):
        """끝점이 이어진 곳(선 · 호 둘 이상이 같은 점을 씀) 수 — 이 스케처는 이어 그리면 점을 같이 써서 끝점 일치가 저절로 걸린다."""
        use = {}
        for a, b in self.sk.lines:
            use[a] = use.get(a, 0) + 1; use[b] = use.get(b, 0) + 1
        for _, a, b in self.sk.arcs:
            use[a] = use.get(a, 0) + 1; use[b] = use.get(b, 0) + 1
        return sum(1 for n in use.values() if n >= 2)

    # ── 그리기: 자동 구속 ──
    def click_tool(self, tool, sp):
        n_pts, n_lines, n_cons, n_fix = len(self.sk.pts), len(self.sk.lines), len(self.sk.cons), set(self.sk.fixed)
        if self._shift and tool in ("line", "rect"):   # Shift: 이 한 번은 자동 수평 · 수직도 안 건다
            orig = self.sk.add
            self.sk.add = lambda kind, *a: None if kind in ("horizontal", "vertical") else orig(kind, *a)
            try:
                super().click_tool(tool, sp)
            finally:
                del self.sk.add
                self.exprs = self.exprs[:len(self.sk.cons)]
                self.after_change(resolve=False)
        else:
            super().click_tool(tool, sp)
        self.last_auto = []
        if tool not in ("line", "rect", "circle", "arc") or not self.auto_on or self._shift:
            if not self.canvas.chain:
                self._marks = {}
            return
        added = []
        for p in range(n_pts, len(self.sk.pts)):   # 새 점이 원점 · 가운데 점에 붙었으면
            mk = self._marks.get((round(self.sk.pts[p][0], 6), round(self.sk.pts[p][1], 6)))
            if not mk:
                continue
            if mk[0] == "origin" and p not in self.sk.fixed:
                self.sk.fixed.add(p); added.append(self.T("원점 일치", "origin"))
            elif mk[0] == "mid" and mk[1] < n_lines:
                if self._add("midpoint", p, mk[1]):
                    added.append(self.T("가운데", "midpoint"))
        for li in range(n_lines, len(self.sk.lines)):   # 새 선이 원 · 호에 거의 접하면
            added += self._auto_tangent(li)
        if not self.canvas.chain:
            self._marks = {}
        hv = [c[0] for c in self.sk.cons[n_cons:] if c[0] in ("horizontal", "vertical")]
        nh, nv = hv.count("horizontal"), hv.count("vertical")
        head = ([self.T(f"수평 {nh}", f"horizontal {nh}")] if nh else []) + ([self.T(f"수직 {nv}", f"vertical {nv}")] if nv else [])
        added = head + added
        if self.sk.fixed != n_fix:
            self.after_change()
        if added:
            self.say(self.T("자동 구속: ", "Auto constraints: ") + " · ".join(added) + self.T(f" · 이음 {self.joins()}", f" · joins {self.joins()}"))
        self.last_auto = added

    def _auto_tangent(self, li):
        sk, out = self.sk, []
        a, b = sk.lines[li]; A, B = sk.pts[a], sk.pts[b]
        L = math.dist(A, B)
        if L < 1e-9:
            return out
        tol_px = 6 / max(self.canvas.scale, 1e-9)
        for ci, (c, r) in enumerate(sk.circles):
            C = sk.pts[c]
            d = abs((B[0] - A[0]) * (A[1] - C[1]) - (A[0] - C[0]) * (B[1] - A[1])) / L
            tol = max(0.03 * r, tol_px)
            if abs(d - r) > tol:
                continue
            ends = [p for p in (a, b) if abs(math.dist(sk.pts[p], C) - r) <= tol]
            if not ends or any(x[0] == "tangent" and x[1] == li and x[2] == ci for x in sk.cons):
                continue
            if self._add("tangent", li, ci):   # 끝점 원 위 일치는 접점에서 겹친 구속(넘침)이 되어 걸지 않는다
                out.append(self.T("접선", "tangent"))
        return out

    # ── 그리면서 길이 넣기 ──
    def start_length(self, first=""):
        """선 도구로 그리는 중(첫 점을 찍은 뒤) 숫자를 치면 입력 칸 → Enter = 그 길이로 선을 끝낸다(마우스 쪽 방향)."""
        cv = self.canvas
        if cv.tool != "line" or not cv.chain:
            return None
        self._close_length()
        e = QLineEdit(first, cv); e.setObjectName("cst_len")
        p = cv.mouse.toPoint()
        e.setGeometry(p.x() + 14, p.y() + 10, 90, 24)
        e.setStyleSheet("background:white;color:black;border:2px solid #ff9a1f")
        e.setPlaceholderText(self.T("길이", "length"))
        e.returnPressed.connect(self._length_done); e.installEventFilter(self)
        e.show(); e.setFocus(); e.end(False)
        self.len_edit = e
        self.say(self.T("길이를 넣고 Enter — 마우스 쪽으로 그 길이만큼 선을 긋습니다(Esc = 그만)",
                        "Type a length and press Enter — the line goes toward the mouse (Esc = cancel)"))
        return e

    def _close_length(self):
        e = getattr(self, "len_edit", None)
        if e is not None:
            self.len_edit = None; e.hide(); e.deleteLater(); self.canvas.setFocus()

    def _length_done(self):
        e = self.len_edit
        if e is None:
            return
        try:
            L = float(self._eval(e.text().strip()))
        except Exception:
            self.say(self.T("⚠ 숫자를 넣으세요", "⚠ Enter a number")); return
        if L <= 0:
            self.say(self.T("⚠ 0 보다 커야 합니다", "⚠ Must be greater than 0")); return
        self._close_length()
        self.line_by_length(L)

    def line_by_length(self, L, toward=None):
        """마지막 점에서 (toward 또는 마우스) 쪽으로 길이 L 인 선을 긋고 길이 구속을 건다. 거의 수평 · 수직이면 그 쪽으로 곧게."""
        cv = self.canvas
        if cv.tool != "line" or not cv.chain:
            return False
        P = self.sk.pts[cv.chain[-1]]
        tx, ty = toward if toward is not None else cv.to_m(cv.mouse)
        dx, dy = tx - P[0], ty - P[1]
        if math.hypot(dx, dy) < 1e-9:
            dx, dy = 1.0, 0.0
        ang = math.degrees(math.atan2(dy, dx))
        for a0 in (0, 90, 180, -90, -180):
            if abs(ang - a0) < 3:
                ang = a0
        x, y = P[0] + L * math.cos(math.radians(ang)), P[1] + L * math.sin(math.radians(ang))
        n_lines = len(self.sk.lines)
        self._force = (x + 0.0, y + 0.0)
        try:
            self.click_tool("line", cv.to_s(x, y))
        finally:
            self._force = None
        if len(self.sk.lines) > n_lines:
            self._add("length", len(self.sk.lines) - 1, float(L))
            self.say(self.T(f"길이 {L:g} 인 선을 그었습니다 — 이어서 그리세요", f"Drew a line of length {L:g} — keep drawing"))
            return True
        return False

    # ── 3D 요소 투영 ──
    def proj_lines(self):
        """투영할 수 있는 3D 모서리: [(모서리 번호, 스케치 평면에 내린 꺾은선 [(x, y)…])] — 점으로 보이는 모서리는 뺀다."""
        if self._proj_lines is None:
            out = []
            if self.proj_src is not None:
                solid, plane = self.proj_src
                for k, e in enumerate(solid.val().Edges()):
                    pts = []
                    for j in range(17):
                        q = plane.toLocalCoords(e.positionAt(j / 16)); pts.append((q.x, q.y))
                    if max(math.dist(pts[0], q) for q in pts) > 1e-6:
                        out.append((k, pts))
            self._proj_lines = out
        return self._proj_lines

    def proj_hit(self, sp, px=7.0):
        """화면 점 가까운 3D 모서리 번호(없으면 None)."""
        cv = self.canvas; best = None
        for k, pts in self.proj_lines():
            for a, b in zip(pts, pts[1:]):
                A, B = cv.to_s(*a), cv.to_s(*b)
                dx, dy = B.x() - A.x(), B.y() - A.y(); L2 = dx * dx + dy * dy
                t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((sp.x() - A.x()) * dx + (sp.y() - A.y()) * dy) / L2))
                d = math.hypot(A.x() + t * dx - sp.x(), A.y() + t * dy - sp.y())
                if d <= px and (best is None or d < best[0]):
                    best = (d, k)
        return best[1] if best else None

    def set_project_mode(self, on):
        if on and self.proj_src is None:
            self.proj_btn.setChecked(False); return
        self.proj_mode = bool(on)
        if on:
            self.canvas.chain = []
            self.say(self.T("투영할 3D 모서리(주황 점선)를 누르세요 — 여러 개 이어서, 다 했으면 이 단추를 다시 누르세요",
                            "Click the 3D edges (orange dashes) to project — several in a row, click this button again when done"))
        else:
            self.say(self.T(f"투영선 {len(self.proj)}개 — 원래 모양이 바뀌면 따라 바뀝니다", f"{len(self.proj)} projected elements — they follow the 3D part"))
        self.overlay.update()

    def project(self, k):
        """3D 모서리 k 를 투영선으로 넣는다. 돌려주는 것: 넣은 기록(이미 있거나 못 넣으면 None)."""
        import hutia_model as M, hutia_partdesign as P
        solid, plane = self.proj_src
        ref = M.edge_ref(solid, k)
        if any(math.dist(r["edge"]["m"], ref["m"]) < 1e-6 and r["edge"]["type"] == ref["type"] for r in self.proj):
            self.say(self.T("이미 투영한 모서리입니다", "That edge is already projected")); return None
        try:
            shape = P.project_edge(solid.val().Edges()[k], plane)
        except RuntimeError as e:
            self.say("⚠ " + self.T(str(e), "That edge is seen as a point on this plane — pick another edge")); return None
        self.checkpoint()
        n0 = len(self.sk.cons)
        rec = P.proj_add(self.sk, ref, shape)
        self.exprs.extend([None] * (len(self.sk.cons) - n0)); self._names()
        self.proj.append(rec)
        self.after_change()
        what = {"line": ("선", "line"), "circle": ("원", "circle"), "arc": ("호", "arc"), "spline": ("곡선", "spline")}[rec["kind"]]
        self.say(self.T(f"3D 모서리를 {what[0]}(으)로 투영했습니다 — 투영선 {len(self.proj)}개, 원래 모양이 바뀌면 따라 바뀝니다",
                        f"Projected the 3D edge as a {what[1]} — {len(self.proj)} projected, they follow the 3D part"))
        return rec

    def proj_points(self):
        return {i for r in self.proj for i in r["pts"]}

    # ── 저장 ──
    def result_dict(self):
        d = super().result_dict()
        if self.off:
            d["cons_off"] = copy.deepcopy(self.off)
        else:
            d.pop("cons_off", None)
        if self.proj:
            d["proj"] = copy.deepcopy(self.proj)
        else:
            d.pop("proj", None)
        return d


DRAW_TOOLS = ("line", "rect", "circle", "arc", "spline")
SNAP_NAMES = {"end": ("끝점", "End point"), "center": ("중심", "Center"), "mid": ("가운데", "Midpoint"),
              "origin": ("원점", "Origin"), "grid": ("격자", "Grid")}
KO_EN = {"변경 버리고 나가기": "Discard changes and exit", "치수 이름 …(말로 고칠 때 부를 이름)": "Name dimension…",
         "고른 구속 지우기": "Delete selected constraints", "고른 구속 끄기 / 다시 켜기": "Deactivate / activate selected"}
HANGUL = re.compile(r"[가-힣]")
SAY_EN = [  # (한글 꼴, 영어) — 앞 화면(hutia_sketch_ui)과 이 화면의 아래 줄 알림
    (r"^⚠ ?", "⚠ "),
    (r"구속을 다 맞추지 못했습니다\(오차 (.+?)\) — 서로 어긋나는 구속이 있는지 보세요", r"Could not satisfy all constraints (error \1) — look for conflicting ones"),
    (r"^고른 것: ", "Selected: "),
    (r"「(.+?)」은 다른 구속과 어긋나 넣지 않았습니다", r"“\1” conflicts with other constraints — not added"),
    (r"이름 「(.+?)」 을 달았습니다 — 말 명령 주소: 부품/스케치\.(.+)", r"Named “\1” — command address: part/sketch.\2"),
    (r"곡선을 넣었습니다\(점 (\d+)개\) — 점을 끌어 모양을 고치세요", r"Spline added (\1 points) — drag the points to reshape"),
    (r"오프셋 (\d+)개를 만들었습니다", r"Created \1 offsets"),
    (r"(\S+(?: 패턴)?) (\d+)개를 만들었습니다 — 원본을 고치면 따라 바뀝니다", r"\1: created \2 — they follow the original"),
    (r"(.+?) 을 골랐습니다 — \[고른 구속 지우기\] 또는 \[끄기\]", r"Selected \1 — [Delete] or [Deactivate]"),
    (r"구속 (\d+)개를 껐습니다\(⏸\)", r"Deactivated \1 constraints (⏸)"),
    (r"(\d+)개를 다시 켰습니다", r"reactivated \1"),
    (r"(\d+)개는 걸린 도형이 없어져 뺐습니다", r"dropped \1 (geometry gone)"),
    (r"꺼 둔 구속 (\d+)개를 지웠습니다", r"Deleted \1 deactivated constraints"),
    (r"도형을 지워 꺼 둔 구속 (\d+)개도 뺐습니다\(Ctrl\+Z 로 되돌림\)", r"Geometry deleted — \1 deactivated constraints dropped too (Ctrl+Z to undo)"),
    (r"(.+?) 값을 고치고 Enter \(Esc = 그만, =식 가능\)", r"Edit \1 and press Enter (Esc = cancel, =expressions allowed)"),
    (r"값을 읽지 못했습니다: ", "Could not read the value: "),
    (r"(.+?) (\S+) → (\S+) — 모양이 따라 움직였습니다", r"\1 \2 → \3 — the shape followed"),
]
SAY_EXACT = {
    "되돌렸습니다": "Undone", "선 · 원 · 호를 누르세요": "Click a line, circle or arc", "닫힌 윤곽이 됐습니다": "Profile closed",
    "점 2개, 또는 점 1개 + 선/원 1개를 고르세요": "Select 2 points, or 1 point + 1 line / circle", "선을 고르세요": "Select a line",
    "선 2개를 고르세요": "Select 2 lines", "원 2개를 고르세요": "Select 2 circles", "선 2개 이상, 또는 원 2개 이상을 고르세요": "Select 2+ lines or 2+ circles",
    "선 1개 + 원 1개를 고르세요": "Select 1 line + 1 circle", "점 1개 + 선 1개를 고르세요": "Select 1 point + 1 line",
    "점 2개 + 축이 될 선 1개를 고르세요": "Select 2 points + 1 axis line", "점을 고르세요": "Select a point",
    "치수: 선 1 · 점 2 · 원 1 · 선 2 · 점 1 중 하나를 고르세요": "Dimension: select 1 line, 2 points, 1 circle, 2 lines or 1 point",
    "그 값으로는 다른 구속과 맞지 않아 되돌렸습니다": "That value conflicts with other constraints — reverted",
    "오른쪽 목록에서 이름 붙일 치수 하나를 고르세요": "Select one dimension in the list to name",
    "이름은 길이 · 지름 · 각도 같은 치수에만 달 수 있습니다": "Only dimensions (length, diameter, angle…) can be named", "이름을 지웠습니다": "Name removed",
    "오른쪽 목록에서 지울 구속을 고르세요": "Select constraints in the list to delete", "지웠습니다": "Deleted", "닫힌 곡선이 됐습니다": "Spline closed",
    "점이 2개 이상이어야 곡선이 됩니다": "A spline needs 2 or more points", "만나는 선이 없어 통째로 지웠습니다": "No intersection — deleted the whole element",
    "잘랐습니다": "Trimmed", "두 곳 이상 만나지 않아 원을 통째로 지웠습니다": "Fewer than 2 intersections — deleted the whole circle",
    "원을 잘라 호가 됐습니다": "Circle trimmed into an arc", "만나는 선이 없어 호를 통째로 지웠습니다": "No intersection — deleted the whole arc",
    "두 곳 이상 만나지 않아 곡선을 통째로 지웠습니다": "Fewer than 2 intersections — deleted the whole spline",
    "닫힌 곡선을 잘라 열린 곡선이 됐습니다": "Closed spline trimmed open", "만나는 선이 없어 곡선을 통째로 지웠습니다": "No intersection — deleted the whole spline",
    "곡선을 잘랐습니다": "Spline trimmed", "다른 선에 이어진 끝은 늘이지 않습니다": "Connected ends are not extended",
    "그 쪽으로 만나는 선이 없습니다": "Nothing to extend to in that direction", "원은 늘일 끝이 없습니다 — 호나 선을 누르세요": "A circle has no end — click an arc or line",
    "닫힌 곡선은 늘일 끝이 없습니다": "A closed spline has no end to extend", "늘였습니다": "Extended",
    "오프셋할 선 · 원 · 호 · 스플라인을 고르세요": "Select lines, circles, arcs or splines to offset",
    "그 거리로는 만들 수 없습니다(반지름이 0 이하)": "Cannot offset by that distance (radius ≤ 0)",
    "복사할 것과 대칭 축 선(마지막에)을 고르세요": "Select the elements to copy, then the mirror axis line (last)",
    "대칭 축 말고 복사할 선 · 원 · 호도 고르세요": "Also select lines, circles or arcs to copy besides the axis",
    "패턴할 선 · 원 · 호를 고르세요": "Select lines, circles or arcs to pattern", "패턴할 선 · 원 · 호와 중심 점(하나)을 고르세요": "Select lines, circles or arcs and one center point",
    "왼쪽 목록에서 끄거나 켤 구속을 고르세요": "Select constraints in the list to deactivate / activate", "0 보다 커야 합니다": "Must be greater than 0",
    # 도구 도움말(set_tool)
    "점을 끌면 구속을 지키며 따라옵니다. Shift 로 여러 개 고르기 · 오른쪽 끌기로 화면 이동 · 휠 확대": "Drag points — constraints are kept. Shift = multi-select · right-drag = pan · wheel = zoom",
    "누를 때마다 선이 이어집니다. 첫 점을 다시 누르면 닫히고, 오른쪽 클릭이나 Esc 로 끝납니다": "Each click continues the line. Click the first point to close; right-click or Esc to finish",
    "두 꼭짓점을 누르세요": "Click two opposite corners", "중심 → 둘레 한 점을 누르세요": "Click the center, then a point on the circle",
    "중심 → 시작 → 끝(반시계)을 누르세요": "Click center → start → end (counter-clockwise)",
    "곡선이 지날 점을 차례로 누르세요. 첫 점을 다시 누르면 닫히고, 오른쪽 클릭 · Enter · Esc 로 끝납니다": "Click the points the spline passes through. Click the first point to close; right-click / Enter / Esc to finish",
    "지울 토막을 누르세요 — 다른 선과 만나는 곳까지 잘립니다(만나는 데가 없으면 통째로 지움)": "Click the piece to remove — it is cut at the nearest intersections (no intersection = whole element)",
    "늘일 선 · 호의 끝 쪽을 누르세요 — 처음 만나는 선까지 늘어납니다": "Click near the end of a line or arc — it extends to the first element it meets",
}
WORD_EN = {"미러": "Mirror", "직선 패턴": "Rectangular pattern", "원형 패턴": "Circular pattern"}
TIP_EN = {"스케치를 마치고 3D(Part Design)로 돌아갑니다": "Finish the sketch and return to 3D (Part Design)",
          "고른 선 · 원 · 호를 마지막에 고른 선에 대해 대칭 복사": "Mirror the selected lines / circles / arcs about the line selected last",
          "고른 것을 간격 · 개수만큼 복사(원본을 따라감)": "Copy the selection by spacing × count (follows the original)",
          "고른 것을 고른 점 둘레로 개수만큼 복사": "Copy the selection around the selected point",
          "구속을 지우지 않고 잠시 빼 둡니다(⏸). 다시 누르면 켜집니다": "Temporarily deactivate without deleting (⏸) — click again to reactivate",
          "빨간 구속은 서로 어긋납니다 — 하나를 지우거나 값을 고치세요": "Red constraints conflict — delete one or change a value",
          "보라색 구속은 다른 구속과 겹칩니다 — 하나를 지우세요": "Purple constraints are redundant — delete one",
          "모든 도형이 정해졌습니다(초록)": "Everything is fixed (green)", "흰 도형은 아직 덜 묶였습니다 — 치수나 구속을 더 거세요": "White elements are still free — add dimensions or constraints"}
ASK_EN = {"길이": "Length", "두 점 거리": "Distance", "반지름": "Radius", "지름": "Diameter", "각도(도)": "Angle (°)", "X 위치": "X position", "Y 위치": "Y position",
          "오프셋 거리 (+ 바깥/왼쪽, - 안쪽)": "Offset distance (+ out / left, − in)", "개수(원본 포함)": "Count (incl. original)",
          "가로 간격 (mm)": "X spacing (mm)", "세로 간격 (mm)": "Y spacing (mm)", "전체 각도 (°, 360 = 한 바퀴 고르게)": "Total angle (°, 360 = full turn)"}


def say_en(t):
    """한글 알림 → 영어. 표에 없으면 구속 이름만이라도 바꾼다."""
    t = str(t or "")
    if not HANGUL.search(t):
        return t
    head = "⚠ " if t.startswith("⚠") else ""
    body = t[1:].strip() if head else t
    if body in SAY_EXACT:
        return head + SAY_EXACT[body]
    parts = body.split(" · ")
    if len(parts) > 1 and all(p in SAY_EXACT for p in parts):
        return head + " · ".join(SAY_EXACT[p] for p in parts)
    out = body
    for ko, en in SAY_EN[1:]:
        out = re.sub(ko, en, out)
    for ko, en in list(WORD_EN.items()) + LIST_EN:
        out = out.replace(ko, en)
    return head + out


PLANE_EN = {"XY 평면": "XY plane", "XZ 평면(정면)": "XZ plane (front)", "YZ 평면(옆면)": "YZ plane (side)", "면 위": "On face"}
LIST_EN = [("같은 반지름", "Equal radius"), ("같은 길이", "Equal length"), ("선 사이 거리", "Line distance"), ("반지름 차", "Radius offset"),
           ("원점 일치", "Origin coincidence"), ("X 위치", "X position"), ("Y 위치", "Y position"), ("✗ 어긋남", "✗ conflict"), ("⚠ 겹침", "⚠ redundant"),
           ("⏸ 꺼짐", "⏸ Off"), ("일치", "Coincidence"), ("수평", "Horizontal"), ("수직", "Vertical"), ("길이", "Length"), ("거리", "Distance"),
           ("평행", "Parallel"), ("직각", "Perpendicular"), ("각도", "Angle"), ("동심", "Concentric"), ("반지름", "Radius"), ("지름", "Diameter"),
           ("선 위", "On line"), ("원 위", "On circle"), ("접함", "Tangent"), ("가운데", "Midpoint"), ("대칭", "Symmetry"), ("고정", "Fix")]


class _Overlay(QWidget):
    """그림판 위 투명 판: 스냅 표시(끝점 네모 · 중심 겹원 · 가운데 세모 · 원점 십자원 · 격자 +)와 자동 구속 미리 표시(수평 · 수직 · 접선), 걸린 가운데 M · 접선 T."""

    def __init__(self, ed):
        super().__init__(ed.canvas)
        self.ed = ed
        self.setAttribute(Qt.WA_TransparentForMouseEvents); self.setAttribute(Qt.WA_NoSystemBackground)
        self.setGeometry(ed.canvas.rect()); self.show(); self.raise_()

    def paintEvent(self, _):
        ed, cv = self.ed, self.ed.canvas
        g = QPainter(self); g.setRenderHint(QPainter.Antialiasing); g.setFont(SU.ui_font(8, True))
        sk = ed.sk
        g.setPen(QPen(QColor("#7fe0ff"), 1.2))
        for c in sk.cons:
            try:
                if c[0] == "midpoint":
                    s = cv.to_s(*sk.pts[c[1]]); g.drawText(QPointF(s.x() + 5, s.y() + 14), "M")
                elif c[0] == "tangent":
                    a, b = sk.lines[c[1]]; s = cv.to_s(*SU._mid(sk.pts[a], sk.pts[b])); g.drawText(QPointF(s.x() - 12, s.y() - 6), "T")
            except (IndexError, TypeError):
                pass
        if ed.proj_mode:
            pen = QPen(QColor("#ff9a1f"), 1.6, Qt.DashLine); g.setPen(pen); g.setBrush(Qt.NoBrush)
            for _, pts in ed.proj_lines():
                g.drawPolyline(QPolygonF([cv.to_s(*q) for q in pts]))
        if ed.proj:
            g.setPen(QPen(QColor("#ffd400"), 2.6)); g.setBrush(Qt.NoBrush)
            for r in ed.proj:
                try:
                    q = [sk.pts[i] for i in r["pts"]]
                    if r["kind"] == "line":
                        g.drawLine(cv.to_s(*q[0]), cv.to_s(*q[1]))
                    elif r["kind"] == "circle":
                        ci = next(k for k, c in enumerate(sk.circles) if c[0] == r["pts"][0])
                        rr = sk.circles[ci][1] * cv.scale; g.drawEllipse(cv.to_s(*q[0]), rr, rr)
                    elif r["kind"] == "arc":
                        C, A, B = q; rr = math.dist(C, A)
                        a0 = math.degrees(math.atan2(A[1] - C[1], A[0] - C[0])); a1 = math.degrees(math.atan2(B[1] - C[1], B[0] - C[0]))
                        sw = (a1 - a0) % 360 or 360
                        c = cv.to_s(*C); R = rr * cv.scale
                        g.drawArc(QRectF(c.x() - R, c.y() - R, 2 * R, 2 * R), int(a0 * 16), int(sw * 16))
                    else:
                        g.drawPolyline(QPolygonF([cv.to_s(*p) for p in q]))
                except (IndexError, StopIteration, TypeError):
                    pass
        info = ed.snap_info
        if info and cv.tool in DRAW_TOOLS:
            kind, s, hint = info
            col = QColor("#ff9a1f"); g.setPen(QPen(col, 2)); g.setBrush(Qt.NoBrush)
            x, y = s.x(), s.y()
            if kind == "end":
                g.drawRect(QRectF(x - 6, y - 6, 12, 12))
            elif kind == "center":
                g.drawEllipse(s, 7, 7); g.drawEllipse(s, 2, 2)
            elif kind == "mid":
                g.drawPolygon(QPolygonF([QPointF(x, y - 8), QPointF(x - 7, y + 5), QPointF(x + 7, y + 5)]))
            elif kind == "origin":
                g.drawEllipse(s, 7, 7); g.drawLine(QPointF(x - 9, y), QPointF(x + 9, y)); g.drawLine(QPointF(x, y - 9), QPointF(x, y + 9))
            elif kind == "grid":
                g.setPen(QPen(col, 1.4)); g.drawLine(QPointF(x - 5, y), QPointF(x + 5, y)); g.drawLine(QPointF(x, y - 5), QPointF(x, y + 5))
            words = ([ed.T(*SNAP_NAMES[kind])] if kind else []) + ([hint] if hint else [])
            if words:
                txt = " · ".join(words); fm = QFontMetricsF(g.font())
                box = QRectF(x + 10, y - 26, fm.horizontalAdvance(txt) + 8, fm.height() + 2)
                g.setPen(Qt.NoPen); g.setBrush(QColor(0, 0, 0, 150)); g.drawRoundedRect(box, 3, 3)
                g.setPen(QColor("#ffd27f")); g.drawText(box.adjusted(4, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, txt)
        g.end()


def open_sketch(app, pi, fid, new=False):
    """hutia_app.Hutia.open_sketch 와 같은 흐름, 화면만 CstSketchEditor."""
    import hutia_sketch as SK
    f = app._feat(pi, fid)
    bg, label = app._sketch_background(pi, fid)
    src = None
    try:
        import hutia_model as M, hutia_partdesign as P
        part = app.doc["parts"][pi]
        solid, _, _ = M.rebuild(part, upto=fid, env=app.env, before=True)
        if solid is not None:
            src = (solid, P.sketch_plane(part, fid, solid, env=app.env))
    except Exception:
        src = None
    if getattr(app, "lang", "ko") != "ko":
        label = PLANE_EN.get(label, label)
    ed = CstSketchEditor(app, copy.deepcopy(f["params"]["sk"]), label, background=bg, env=app.env, lang=getattr(app, "lang", "ko"), proj_source=src)
    app._sketch_editor = ed  # 시험이 찾을 수 있게
    if ed.exec() != QDialog.Accepted:
        return False
    if not new:
        app.push_undo()
    f["params"]["sk"] = ed.result_dict()
    SK.sync_named(f)
    app.sel_feature = (pi, fid); app.rebuild_all()
    app.statusBar().showMessage(f"{f['name']} 저장 — [돌출]·[포켓]·[회전]으로 입체를 만드세요")
    return True


def attach(app):
    """앱의 스케치 열기를 이 화면으로 바꾼다(앱 파일은 그대로 — 인스턴스에만)."""
    if getattr(app, "_cst_attached", False):
        return app
    app.open_sketch = lambda pi, fid, new=False: open_sketch(app, pi, fid, new)
    app._cst_attached = True
    return app
