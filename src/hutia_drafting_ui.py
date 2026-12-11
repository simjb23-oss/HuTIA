# 휴티아 도면 작업대 화면(Drafting) — 카티아 V5 처럼: 왼쪽 위 트리(Drawing → Sheet → 뷰) · 가운데 종이 · 오른쪽 세로 도구 막대 (주철민)
# 쓰는 법(앱): w = DraftingWindow(parent, doc, "드럼"); w.show()   — 도면 기록은 w.dw(JSON 가능, doc["drawings"] 에 넣으면 저장)
# 순서(카티아 Drafting 과 같음):
#   [정면도 Front View] 기준 평면 고르기 → 종이 누르기  →  [투상도 Projection View] 활성 뷰 둘레를 누른 쪽(위 · 아래 · 왼 · 오른쪽)
#   →  [단면도 Section View] 활성 뷰에 두 점(자를 선) → 놓을 자리  →  [상세도 Detail View] 가운데 → 둘레 → 놓을 자리
#   →  [보조 투상도 Auxiliary View] 놓을 자리  →  [치수 생성 Generate Dimensions]  →  [표제란 Frame and Title Block]
# 뷰 틀을 두 번 누르면 활성 뷰(빨간 틀) · 틀을 끌면 옮기기 · Del 지우기 · Ctrl+Z/Y · 가운데 끌기 이동 · 가운데+왼/오 클릭 후 끌기 확대
import copy
import math

from PySide6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QTreeWidget, QTreeWidgetItem, QToolButton, QLabel, QSizePolicy,
    QInputDialog, QMessageBox, QFileDialog, QSplitter
)
from PySide6.QtGui import QPainter, QPen, QColor, QFont, QBrush, QLinearGradient, QPainterPath, QKeySequence, QShortcut, QFontMetricsF
from PySide6.QtCore import Qt, QPointF, QRectF, Signal

import hutia_drafting as DR
import hutia_sketch_ui as SU

BG_TOP, BG_BOT = "#26346a", "#8c9bc8"     # 카티아 V5 파란 그러데이션
FRAME, ACTIVE, SELECT = "#2f6fd6", "#e02020", "#ff9a1f"
STYLE = {"-": Qt.SolidLine, "--": Qt.DashLine, "-.": Qt.DashDotLine}

# 오른쪽 세로 도구 막대: (키, 아이콘, 한글, 카티아 영어 이름)
TOOLS = [("front", "▣", "정면도", "Front View"), ("projection", "⧉", "투상도", "Projection View"),
         ("section", "⊟", "단면도", "Section View"), ("detail", "⊙", "상세도", "Detail View"),
         ("auxiliary", "⟋", "보조 투상도", "Auxiliary View")]
HINTS = {"front": "기준 평면을 고른 뒤, 정면도를 놓을 자리를 종이에서 누르세요",
         "projection": "활성 뷰의 위 · 아래 · 왼 · 오른쪽 가운데 하나를 누르세요(3각법)",
         "section": "활성 뷰에서 자를 선의 두 점을 누르고, 단면도를 놓을 자리를 누르세요",
         "detail": "활성 뷰에서 원의 가운데 → 둘레를 누르고, 상세도를 놓을 자리를 누르세요",
         "auxiliary": "보조 투상도를 놓을 자리를 누르세요(가장 큰 기운 면을 정면으로 봅니다)",
         "select": "뷰 틀을 두 번 누르면 활성 뷰 · 끌면 옮기기 · Del 지우기"}


class Paper(QWidget):
    """종이(mm) 그리기 · 마우스. 화면 = off + (x, -y) * k."""
    clicked = Signal(float, float)

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setMouseTracking(True); self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumSize(720, 500); self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.k, self.off = 2.0, QPointF(20, 620)
        self.mouse = None; self.pan_from = None; self.zoom_from = None; self.drag = None

    def to_s(self, x, y):
        return QPointF(self.off.x() + x * self.k, self.off.y() - y * self.k)

    def to_m(self, p):
        return ((p.x() - self.off.x()) / self.k, (self.off.y() - p.y()) / self.k)

    def fit(self):
        sh = self.win.sh
        if sh is None:
            return
        W, H = max(self.width(), 200), max(self.height(), 200)
        self.k = min(W / (sh.w * 1.06), H / (sh.h * 1.06))
        self.off = QPointF((W - sh.w * self.k) / 2, (H + sh.h * self.k) / 2)
        self.update()

    # ── 마우스(카티아) ──
    def mousePressEvent(self, e):
        sp = e.position(); self.setFocus()
        if self.pan_from is not None and e.button() in (Qt.LeftButton, Qt.RightButton) and (e.buttons() & Qt.MiddleButton):
            self.zoom_from = (sp, self.k, self.to_m(sp)); return
        if e.button() == Qt.MiddleButton:
            self.pan_from = sp; self.zoom_from = None; return
        if e.button() == Qt.RightButton:
            self.win.set_tool("select"); return
        if e.button() != Qt.LeftButton:
            return
        x, y = self.to_m(sp)
        if self.win.tool == "select":
            vid = self.win.view_at(x, y)
            self.win.pick(vid)
            if vid:
                v = DR.view(self.win.dw, vid)
                self.drag = (vid, x - v["pos"][0], y - v["pos"][1], False)
            return
        self.clicked.emit(x, y)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton and self.win.tool == "select":
            vid = self.win.view_at(*self.to_m(e.position()))
            if vid:
                self.win.activate(vid)

    def mouseMoveEvent(self, e):
        sp = e.position(); self.mouse = sp
        if self.zoom_from is not None:
            p0, k0, m0 = self.zoom_from
            self.k = max(0.05, k0 * 1.01 ** (p0.y() - sp.y()))
            self.off = QPointF(p0.x() - m0[0] * self.k, p0.y() + m0[1] * self.k)
            self.update(); return
        if self.pan_from is not None:
            self.off += sp - self.pan_from; self.pan_from = sp; self.update(); return
        x, y = self.to_m(sp)
        if self.drag is not None:
            vid, dx, dy, moved = self.drag
            if not moved:
                self.win.checkpoint(); self.drag = (vid, dx, dy, True)
            DR.move_view(self.win.dw, vid, x - dx, y - dy); self.win.redraw(tree=False)
            return
        self.win.coord.setText(f"x {x:.1f}  y {y:.1f} mm")
        self.update()

    def mouseReleaseEvent(self, e):
        if self.zoom_from is not None:
            if not (e.buttons() & Qt.MiddleButton):
                self.zoom_from = None; self.pan_from = None
            return
        if e.button() == Qt.MiddleButton:
            self.pan_from = None
        if self.drag is not None:
            moved = self.drag[3]; self.drag = None
            if moved:
                self.win.redraw()

    def wheelEvent(self, e):
        f = 1.15 if e.angleDelta().y() > 0 else 1 / 1.15
        p = e.position(); m = self.to_m(p)
        self.k *= f; self.off = QPointF(p.x() - m[0] * self.k, p.y() + m[1] * self.k); self.update()

    def keyPressEvent(self, e):
        self.win.keyPressEvent(e)

    # ── 그리기 ──
    def paintEvent(self, _):
        g = QPainter(self); g.setRenderHint(QPainter.Antialiasing)
        grad = QLinearGradient(0, 0, 0, self.height()); grad.setColorAt(0, QColor(BG_TOP)); grad.setColorAt(1, QColor(BG_BOT))
        g.fillRect(self.rect(), QBrush(grad))
        sh = self.win.sh
        if sh is None:
            g.end(); return
        tl, br = self.to_s(0, sh.h), self.to_s(sh.w, 0)
        g.fillRect(QRectF(tl.x() + 4, tl.y() + 4, br.x() - tl.x(), br.y() - tl.y()), QColor(0, 0, 0, 60))
        g.fillRect(QRectF(tl, br), QColor("white"))
        for it in sh.items:
            self._item(g, it)
        # 뷰 틀(종이에는 안 찍힘): 파란 점선 · 활성 뷰는 빨강 · 고른 뷰는 주황
        dw = self.win.dw
        for vid, f in (getattr(sh, "frames", None) or {}).items():
            col = ACTIVE if vid == dw.get("active_view") else (SELECT if vid == self.win.sel else FRAME)
            g.setPen(QPen(QColor(col), 1.6 if col != FRAME else 1.0, Qt.DashLine)); g.setBrush(Qt.NoBrush)
            g.drawRect(QRectF(self.to_s(f[0], f[3]), self.to_s(f[2], f[1])))
        self._preview(g)
        g.end()

    def _item(self, g, it):
        k = self.k
        if it[0] == "line":
            _, pts, lw, st, col, _ = it
            g.setPen(QPen(QColor(col), max(1.0, lw * k), STYLE.get(st, Qt.SolidLine))); g.setBrush(Qt.NoBrush)
            path = QPainterPath(self.to_s(*pts[0]))
            for p in pts[1:]:
                path.lineTo(self.to_s(*p))
            g.drawPath(path)
        elif it[0] == "fill":
            path = QPainterPath(self.to_s(*it[1][0]))
            for p in it[1][1:]:
                path.lineTo(self.to_s(*p))
            path.closeSubpath(); g.fillPath(path, QColor(it[2]))
        elif it[0] == "hatch":
            path = QPainterPath(); path.setFillRule(Qt.OddEvenFill)
            for l in it[1]:
                if len(l) < 3:
                    continue
                path.moveTo(self.to_s(*l[0]))
                for p in l[1:]:
                    path.lineTo(self.to_s(*p))
                path.closeSubpath()
            g.setPen(Qt.NoPen); g.setBrush(QBrush(QColor("#444444"), Qt.BDiagPattern)); g.drawPath(path); g.setBrush(Qt.NoBrush)
        elif it[0] == "text":
            _, x, y, s, size, ha, va, rot, col, _ = it
            px = size / 0.72 * k
            if px < 3:
                return
            f = QFont(SU.ui_family()); f.setPixelSize(max(1, int(px))); g.setFont(f); g.setPen(QColor(col))
            fm = QFontMetricsF(f); w = fm.horizontalAdvance(s)
            dx = {"left": 0, "center": -w / 2, "right": -w}.get(ha, 0)
            dy = {"baseline": 0, "bottom": -fm.descent(), "center": fm.ascent() / 2 - fm.descent() / 2, "top": fm.ascent()}.get(va, 0)
            g.save(); g.translate(self.to_s(x, y)); g.rotate(-rot); g.drawText(QPointF(dx, dy), s); g.restore()

    def _preview(self, g):
        w = self.win
        if self.mouse is None or w.tool == "select":
            return
        x, y = self.to_m(self.mouse)
        g.setPen(QPen(QColor(SELECT), 1.4, Qt.DashLine)); g.setBrush(Qt.NoBrush)
        pts = w.picks
        if w.tool == "section" and len(pts) == 1:
            g.drawLine(self.to_s(*pts[0]), self.mouse)
        elif w.tool == "detail" and len(pts) == 1:
            c = self.to_s(*pts[0]); r = math.dist(pts[0], (x, y)) * self.k
            g.drawEllipse(c, r, r)
        elif w.tool == "projection" and w.dw.get("active_view"):
            side = DR.side_of(w.dw, w.doc, DR.view(w.dw, w.dw["active_view"]), x, y)
            g.drawText(self.mouse + QPointF(12, -8), DR.SIDES[side][0] + "(" + DR.SIDES[side][1] + ")")


class DraftingWindow(QMainWindow):
    def __init__(self, parent, doc, part, dw=None, fmt="A3"):
        super().__init__(parent)
        SU.apply_korean_font(self)
        self.doc = doc
        self.dw = dw if dw is not None else DR.new_drawing(doc, part, fmt)
        self.sh = None; self.tool = "select"; self.picks = []; self.sel = None
        self.undo_stack, self.redo_stack = [], []
        self.setWindowTitle(f"Drafting(도면) — {self.dw['name']} · {self.dw['part']}")
        self.resize(1360, 820)

        self.tree = QTreeWidget(); self.tree.setHeaderHidden(True); self.tree.setMinimumWidth(250)
        self.tree.itemClicked.connect(lambda it, _c: self.pick(it.data(0, Qt.UserRole)))
        self.tree.itemDoubleClicked.connect(lambda it, _c: it.data(0, Qt.UserRole) and self.activate(it.data(0, Qt.UserRole)))
        self.paper = Paper(self); self.paper.clicked.connect(self.paper_click)

        bar = QVBoxLayout(); bar.setSpacing(2)
        bar.addWidget(_head("Views · 뷰"))
        self.tool_btns = {}
        for key, icon, ko, en in TOOLS:
            b = _btn(f"{icon} {ko}({en})", True); b.setToolTip(f"{en} — {HINTS[key]}")
            b.clicked.connect(lambda _=False, k=key: self.set_tool(k)); bar.addWidget(b); self.tool_btns[key] = b
        bar.addWidget(_head("Dressup · 꾸미기"))
        for text, fn in (("⌗ 치수 생성(Generate Dimensions)", self.gen_dims), ("▤ 표제란(Frame and Title Block)", self.title_block),
                         ("✦ 한 번에(View Creation Wizard)", self.wizard)):
            b = _btn(text); b.clicked.connect(fn); bar.addWidget(b)
        bar.addWidget(_head("Sheet · 시트"))
        for text, fn in (("＋ 새 시트(New Sheet)", self.new_sheet), ("⟳ 갱신(Update)", lambda: self.redraw()),
                         ("⛶ 화면 맞춤(Fit All In)", self.paper.fit), ("💾 내보내기(Save As) PDF·DXF", self.export_dialog),
                         ("↶ 되돌리기(Undo) Ctrl+Z", self.undo), ("↷ 다시(Redo) Ctrl+Y", self.redo), ("✕ 뷰 지우기(Delete) Del", self.delete_selected)):
            b = _btn(text); b.clicked.connect(fn); bar.addWidget(b)
        bar.addStretch(1)
        rw = QWidget(); rw.setLayout(bar); rw.setFixedWidth(232)

        left = QWidget(); ll = QVBoxLayout(left); ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(_head("Specification Tree · 트리")); ll.addWidget(self.tree)
        split = QSplitter(); split.addWidget(left); split.addWidget(self.paper); split.setStretchFactor(1, 1); split.setSizes([260, 900])
        body = QWidget(); hl = QHBoxLayout(body); hl.setContentsMargins(4, 4, 4, 0); hl.addWidget(split, 1); hl.addWidget(rw)
        self.msg = QLabel(); self.coord = QLabel(); self.coord.setStyleSheet("color:#666")
        bottom = QWidget(); bl = QHBoxLayout(bottom); bl.setContentsMargins(6, 2, 6, 2); bl.addWidget(self.msg, 1); bl.addWidget(self.coord)
        wrap = QWidget(); vl = QVBoxLayout(wrap); vl.setContentsMargins(0, 0, 0, 0); vl.addWidget(body, 1); vl.addWidget(bottom)
        self.setCentralWidget(wrap)
        self.setStyleSheet(f"QToolButton{{text-align:left;padding:4px}} QToolButton:checked{{background:{SELECT};color:white}}")
        QShortcut(QKeySequence.Undo, self, self.undo); QShortcut(QKeySequence("Ctrl+Y"), self, self.redo)
        QShortcut(QKeySequence(Qt.Key_F3), self, lambda: left.setVisible(not left.isVisible()))   # 카티아 F3: 트리 숨기기
        self.set_tool("select"); self.redraw()

    # ── 공통 ──
    def say(self, t):
        self.msg.setText(t)

    def checkpoint(self):
        self.undo_stack.append(copy.deepcopy(self.dw)); del self.undo_stack[:-60]; self.redo_stack.clear()

    def undo(self):
        if self.undo_stack:
            self.redo_stack.append(copy.deepcopy(self.dw)); self.dw = self.undo_stack.pop(); self.redraw(); self.say("되돌렸습니다")

    def redo(self):
        if self.redo_stack:
            self.undo_stack.append(copy.deepcopy(self.dw)); self.dw = self.redo_stack.pop(); self.redraw(); self.say("다시 했습니다")

    def set_tool(self, key):
        self.tool = key; self.picks = []
        for k, b in self.tool_btns.items():
            b.setChecked(k == key)
        self.say(HINTS[key]); self.paper.update()

    def redraw(self, tree=True):
        try:
            self.sh = DR.render_sheet(self.dw, self.doc)
        except Exception as e:   # 모양이 바뀌어 뷰를 못 그리면 알리고 이전 그림을 둔다
            self.say(f"도면을 다시 그리지 못했습니다: {e}")
        if tree:
            self.fill_tree()
        if self.paper.k == 2.0 and self.sh is not None:
            self.paper.fit()
        self.paper.update()

    def fill_tree(self):
        self.tree.clear(); stack = []
        for depth, text, vid in DR.tree(self.dw):
            it = QTreeWidgetItem([text]); it.setData(0, Qt.UserRole, vid)
            if vid and vid == self.dw.get("active_view"):
                it.setForeground(0, QColor(ACTIVE)); f = it.font(0); f.setBold(True); it.setFont(0, f)
            del stack[depth:]
            (stack[-1].addChild(it) if stack else self.tree.addTopLevelItem(it)); stack.append(it)
        self.tree.expandAll()

    def view_at(self, x, y):
        best = None
        for vid, f in (getattr(self.sh, "frames", None) or {}).items():
            if f[0] <= x <= f[2] and f[1] <= y <= f[3]:
                a = (f[2] - f[0]) * (f[3] - f[1])
                if best is None or a < best[0]:
                    best = (a, vid)
        return best and best[1]

    def pick(self, vid):
        """트리와 종이를 서로 이어서 강조."""
        self.sel = vid
        for i in range(self.tree.topLevelItemCount()):
            self._mark(self.tree.topLevelItem(i), vid)
        self.paper.update()

    def _mark(self, it, vid):
        it.setSelected(bool(vid) and it.data(0, Qt.UserRole) == vid)
        for i in range(it.childCount()):
            self._mark(it.child(i), vid)

    def activate(self, vid):
        DR.activate(self.dw, vid); self.sel = vid; self.redraw(); self.say(f"활성 뷰: {vid}")

    def _do(self, fn, *a, **kw):
        self.checkpoint()
        try:
            r = fn(*a, **kw)
        except DR.DraftError as e:
            self.undo_stack.pop(); self.say(str(e)); QMessageBox.information(self, "Drafting", str(e)); return None
        self.redraw(); return r

    # ── 도구 ──
    def paper_click(self, x, y):
        t = self.tool; dw = self.dw
        if t == "front":
            plane = getattr(self, "next_plane", None)
            if plane is None:
                items = [f"{k} — {DR.PLANE_NAMES[k]}" for k in DR.PLANES]
                it, ok = QInputDialog.getItem(self, "Front View(정면도)", "기준 평면", items, 0, False)
                if not ok:
                    return
                plane = it.split(" ")[0]
            v = self._do(DR.add_front_view, dw, self.doc, plane, (x, y))
            if v:
                self.say(f"{v['id']} 를 만들었습니다 — 이제 [투상도]로 둘레 뷰를 더하세요"); self.set_tool("select")
        elif t == "projection":
            v = self._do(DR.add_projection_view, dw, self.doc, None, (x, y))
            if v:
                self.say(f"{v['id']} 를 만들었습니다")
        elif t == "section":
            if not dw.get("active_view"):
                self.say("먼저 정면도를 만드세요"); return
            self.picks.append((x, y))
            if len(self.picks) == 2:
                self.say("단면도를 놓을 자리를 누르세요")
            elif len(self.picks) == 3:
                par = DR.view(dw, dw["active_view"])
                p1 = DR.paper_to_view(dw, self.doc, par, *self.picks[0]); p2 = DR.paper_to_view(dw, self.doc, par, *self.picks[1])
                v = self._do(DR.add_section_view, dw, self.doc, p1, p2, self.picks[2]); self.picks = []
                if v:
                    self.say(f"{v['id']} 를 만들었습니다"); self.set_tool("select")
        elif t == "detail":
            if not dw.get("active_view"):
                self.say("먼저 뷰를 활성으로 하세요"); return
            self.picks.append((x, y))
            if len(self.picks) == 2:
                self.say("상세도를 놓을 자리를 누르세요")
            elif len(self.picks) == 3:
                par = DR.view(dw, dw["active_view"])
                c = DR.paper_to_view(dw, self.doc, par, *self.picks[0])
                r = math.dist(self.picks[0], self.picks[1]) / DR.vscale(dw, par)
                v = self._do(DR.add_detail_view, dw, self.doc, c, r, None, self.picks[2]); self.picks = []
                if v:
                    self.say(f"{v['id']} 를 만들었습니다"); self.set_tool("select")
        elif t == "auxiliary":
            v = self._do(DR.add_auxiliary_view, dw, self.doc, None, (x, y))
            if v:
                self.say(f"{v['id']} 를 만들었습니다"); self.set_tool("select")
        self.paper.update()

    def gen_dims(self):
        self._do(DR.generate_dimensions, self.dw)
        if DR.sheet(self.dw)["dims"]:
            self.say("치수 · 공차 · 기하공차를 넣었습니다(모양을 바꾸면 [갱신]으로 따라옵니다)")

    def title_block(self):
        self._do(DR.frame_title_block, self.dw); self.say("휴롬 표제란 · 개정 표 · 주기를 넣었습니다")

    def wizard(self):
        self.checkpoint()
        try:
            self.dw = DR.wizard(self.doc, self.dw["part"], DR.sheet(self.dw)["format"])
        except DR.DraftError as e:
            self.undo_stack.pop(); self.say(str(e)); return
        self.redraw(); self.paper.fit(); self.say("카티아 순서대로 한 번에 만들었습니다(Ctrl+Z 로 되돌리기)")

    def new_sheet(self):
        self._do(DR.new_sheet, self.dw)

    def delete_selected(self):
        if self.sel:
            gone = self._do(DR.delete_view, self.dw, self.sel)
            if gone:
                self.sel = None; self.say("지웠습니다: " + ", ".join(gone))

    def export_dialog(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save As", f"{self.dw['part']}_도면.pdf", "PDF (*.pdf);;DXF (*.dxf);;PNG (*.png);;SVG (*.svg)")
        if path:
            DR.export(self.dw, self.doc, path); self.say(f"저장: {path}")

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.set_tool("select")
        elif e.key() == Qt.Key_Delete:
            self.delete_selected()
        else:
            super().keyPressEvent(e)


def _btn(text, checkable=False):
    b = QToolButton(); b.setText(text); b.setCheckable(checkable)
    b.setToolButtonStyle(Qt.ToolButtonTextOnly); b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    return b


def _head(text):
    l = QLabel(text); l.setStyleSheet("color:#26346a;font-weight:bold;margin-top:6px")
    return l


# 깨진 뷰 · 부분 단면 · 도면 위 2D 그리기 단추(주철민 2026-12-11)
import hutia_drafting_more_ui  # noqa: E402
hutia_drafting_more_ui.install()

# 중심선 · 데이텀 편집 단추(주철민 2026-12-11)
import hutia_drafting_assoc_ui  # noqa: E402
hutia_drafting_assoc_ui.install()
# 계단 단면 · 치수 · 공차 단추(김호철 2026-12-11)
import hutia_drafting_plus_ui  # noqa: E402
hutia_drafting_plus_ui.install()
# 용접 기호 · 구멍 표 · 부분 단면 고치기 단추(김호철 · 김일 2026-12-11)
import hutia_drafting_annot_ui  # noqa: E402
hutia_drafting_annot_ui.install()
