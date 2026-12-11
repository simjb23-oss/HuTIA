# 휴티아 도면 작업대 화면 보강(주철민 2026-12-11) — hutia_drafting_ui 끝에서 install() 한 줄로 붙는다.
#   오른쪽 도구 막대에 두 묶음을 더한다(카티아 Drafting 이름):
#     Break · 깨기       [⟋ 깨진 뷰(Broken View)] 활성 뷰에서 뺄 구간 두 점(가로로 벌리면 가로 깨기, 세로면 세로)
#                        [◔ 부분 단면(Breakout View)] 활성 뷰에 테두리 점들 → 첫 점 가까이 누르거나 두 번 누르면 닫힘 → 깊이
#                        [깨기 · 부분 단면 지우기] 고른 뷰
#     Geometry · 2D 그리기  [선 Line] 두 점 · [원 Circle] 가운데 → 둘레 · [호 Arc] 세 점 · [치수 Dimension] 두 점 → 치수선 자리
#                        · [치수 보조선 Extension Line] 모양 쪽 → 끝 — 활성 뷰 틀 안에서 시작하면 그 뷰에 붙어 같이 움직인다
#   고르기 모드: 2D 그림을 누르면 주황 · 끌면 옮기기 · 두 번 누르면 값 고치기 · Del 지우기(뷰보다 그림이 먼저).
import math

from PySide6.QtWidgets import QInputDialog, QDialog, QFormLayout, QVBoxLayout, QLineEdit, QComboBox, QDialogButtonBox, QMessageBox
from PySide6.QtGui import QPainter, QPen, QColor
from PySide6.QtCore import Qt, QPointF

import hutia_drafting as DR
import hutia_drafting_more as DM
import hutia_drafting_ui as DU

BREAK_TOOLS = [("break", "⟋", "깨진 뷰", "Broken View"), ("breakout", "◔", "부분 단면", "Breakout View")]
GEO_TOOLS = [("g_line", "╱", "선", "Line"), ("g_circle", "○", "원", "Circle"), ("g_arc", "◠", "호", "Three Point Arc"),
             ("g_dim", "↔", "치수", "Dimensions"), ("g_ext", "┆", "치수 보조선", "Extension Line")]
HINTS = {"break": "활성 뷰에서 뺄 구간의 두 점을 누르세요(가로로 벌리면 가로로, 세로로 벌리면 세로로 깹니다)",
         "breakout": "활성 뷰에서 부분 단면 테두리 점을 차례로 누르고, 첫 점 가까이 누르거나 두 번 눌러 닫으세요",
         "g_line": "선의 두 점을 누르세요(활성 뷰 틀 안에서 시작하면 그 뷰에 붙습니다)",
         "g_circle": "원의 가운데 → 둘레를 누르세요", "g_arc": "호가 지날 세 점(시작 → 가운데 → 끝)을 누르세요",
         "g_dim": "잴 두 점 → 치수선 놓을 자리를 누르세요(위 · 아래면 가로, 옆이면 세로, 그 밖은 두 점 방향)",
         "g_ext": "치수 보조선: 모양 쪽 점 → 끝 점을 누르세요"}
NEED = {"break": 2, "g_line": 2, "g_circle": 2, "g_arc": 3, "g_dim": 3, "g_ext": 2}
CLOSE_MM = 3.0


def _install_buttons(win):
    lay = win.tool_btns["auxiliary"].parentWidget().layout()
    at = lay.indexOf(win.tool_btns["auxiliary"]) + 1
    for head, tools in (("Break · 깨기", BREAK_TOOLS), ("Geometry · 2D 그리기", GEO_TOOLS)):
        lay.insertWidget(at, DU._head(head)); at += 1
        for key, icon, ko, en in tools:
            b = DU._btn(f"{icon} {ko}({en})", True); b.setToolTip(f"{en} — {HINTS[key]}")
            b.clicked.connect(lambda _=False, k=key: win.set_tool(k)); lay.insertWidget(at, b); at += 1
            win.tool_btns[key] = b
        if head.startswith("Break"):
            b = DU._btn("✕ 깨기 · 부분 단면 지우기"); b.clicked.connect(lambda: clear_breaks(win)); lay.insertWidget(at, b); at += 1
    win.sel_item = None; win.item_drag = None


def _which_view(win, x, y):
    """활성 뷰 틀 안에서 누르면 그 뷰(그림이 뷰에 붙음)."""
    vid = win.dw.get("active_view")
    f = (getattr(win.sh, "frames", None) or {}).get(vid) if vid else None
    return vid if f and f[0] <= x <= f[2] and f[1] <= y <= f[3] else None


def dim_kind(p, q, c):
    """세 번째 점 자리로 치수 종류 · 띄움: 두 점 위/아래면 가로(h), 옆이면 세로(v), 그 밖은 두 점 방향(aligned)."""
    x0, x1 = sorted((p[0], q[0])); y0, y1 = sorted((p[1], q[1]))
    if x0 <= c[0] <= x1 and (c[1] > y1 or c[1] < y0) and (x1 - x0) > 1e-6:
        return "h", (c[1] - y1) if c[1] > y1 else (c[1] - y0)
    if y0 <= c[1] <= y1 and (c[0] > x1 or c[0] < x0) and (y1 - y0) > 1e-6:
        return "v", (c[0] - x1) if c[0] > x1 else (c[0] - x0)
    dx, dy = q[0] - p[0], q[1] - p[1]; L = math.hypot(dx, dy) or 1.0
    return "aligned", ((c[0] - p[0]) * -dy + (c[1] - p[1]) * dx) / L


def tool_click(win, x, y, close=False):
    """새 도구의 종이 누르기. 처리했으면 True."""
    t = win.tool; dw = win.dw
    if t not in NEED and t != "breakout":
        return False
    if t in ("break", "breakout") and not dw.get("active_view"):
        win.say("먼저 뷰를 두 번 눌러 활성 뷰로 하세요"); return True
    if t == "breakout":
        if win.picks and (close or (len(win.picks) >= 3 and math.dist(win.picks[0], (x, y)) < CLOSE_MM)):
            if close and math.dist(win.picks[-1], (x, y)) > CLOSE_MM and math.dist(win.picks[0], (x, y)) > CLOSE_MM:
                win.picks.append((x, y))   # 두 번 누른 자리도 꼭짓점(누르기가 따로 안 온 경우)
            par = DR.view(dw, dw["active_view"])
            pts = [DR.paper_to_view(dw, win.doc, par, *p) for p in win.picks]
            depth = _ask_depth(win)
            if depth is False:
                win.picks = []; return True
            v = win._do(DM.add_breakout, dw, win.doc, par["id"], pts, depth); win.picks = []
            if v:
                win.say(f"{v['id']} 에 부분 단면을 넣었습니다")
            return True
        win.picks.append((x, y)); win.say(f"점 {len(win.picks)}개 — 첫 점 가까이 누르거나 두 번 눌러 닫습니다"); win.paper.update()
        return True
    win.picks.append((x, y))
    if len(win.picks) < NEED[t]:
        win.paper.update(); return True
    pk = win.picks; win.picks = []
    if t == "break":
        par = DR.view(dw, dw["active_view"])
        a = DR.paper_to_view(dw, win.doc, par, *pk[0]); b = DR.paper_to_view(dw, win.doc, par, *pk[1])
        axis = "x" if abs(pk[1][0] - pk[0][0]) >= abs(pk[1][1] - pk[0][1]) else "y"
        k = 0 if axis == "x" else 1
        v = win._do(DM.add_break, dw, win.doc, par["id"], axis, a[k], b[k])
        if v:
            win.say(f"{v['id']} 를 깼습니다({axis} {min(a[k], b[k]):.1f} ~ {max(a[k], b[k]):.1f} mm) — 치수는 실제 길이 그대로")
        return True
    view = _which_view(win, *pk[0])
    if t == "g_line":
        r = win._do(DM.add_line, dw, pk[0], pk[1], view)
    elif t == "g_circle":
        r = win._do(DM.add_circle, dw, pk[0], math.dist(pk[0], pk[1]), view)
    elif t == "g_arc":
        r = win._do(DM.add_arc3, dw, pk[0], pk[1], pk[2], view)
    elif t == "g_ext":
        r = win._do(DM.add_ext, dw, pk[0], pk[1], view)
    else:
        kind, off = dim_kind(pk[0], pk[1], pk[2])
        r = win._do(DM.add_dim, dw, win.doc, pk[0], pk[1], off, kind, view)
    if r:
        win.sel_item = r["id"]
        win.say(f"{r['id']} 를 그렸습니다" + (f" — {view} 에 붙음" if view else "") + (f" · {DM.dim_label(r)}" if r["kind"] == "dim" else ""))
    return True


def _ask_depth(win):
    """부분 단면 깊이 — 빈칸이면 두께 가운데. 취소면 False."""
    auto = getattr(win, "_depth_auto", "unset")
    if auto != "unset":
        return auto
    s, ok = QInputDialog.getText(win, "Breakout View(부분 단면)", "보는 쪽 겉에서 파낼 깊이 mm(빈칸 = 두께 가운데)")
    if not ok:
        return False
    s = s.strip()
    try:
        return float(s) if s else None
    except ValueError:
        win.say("깊이는 숫자로 넣으세요"); return False


def clear_breaks(win):
    vid = win.sel or win.dw.get("active_view")
    if not vid:
        win.say("깨기 · 부분 단면을 지울 뷰를 고르세요"); return 0
    win.checkpoint()
    n = DM.clear_breaks(win.dw, vid) + DM.clear_breakouts(win.dw, vid)
    if not n:
        win.undo_stack.pop(); win.say("그 뷰에는 깨기 · 부분 단면이 없습니다"); return 0
    win.redraw(); win.say(f"{vid} 의 깨기 · 부분 단면 {n}개를 지웠습니다"); return n


class EditDialog(QDialog):
    """2D 그림 값 고치기(두 번 누르기)."""

    FIELDS = {"line": ["style", "lw"], "circle": ["r", "style", "lw"], "arc": ["r", "a0", "a1", "style", "lw"],
              "dim": ["off", "dkind", "text", "tol"], "ext": []}
    LABELS = {"r": "반지름", "a0": "시작각(°)", "a1": "끝각(°)", "style": "선 모양", "lw": "굵기(mm)", "off": "치수선 띄움(mm)",
              "dkind": "치수 종류", "text": "글(비우면 실제 값)", "tol": "공차(예: ±0.1)"}

    def __init__(self, win, gid):
        super().__init__(win); self.win = win; self.gid = gid
        it = DM.item(win.dw, gid); self.setWindowTitle(f"{gid} 고치기")
        lay = QVBoxLayout(self); fl = QFormLayout(); lay.addLayout(fl); self.w = {}
        for k in self.FIELDS[it["kind"]]:
            if k == "style":
                w = QComboBox(); [w.addItem(n, s) for s, n in (("-", "실선"), ("--", "숨은선(점선)"), ("-.", "중심선(일점쇄선)"))]
                w.setCurrentIndex(max(0, w.findData(it.get("style", "-"))))
            elif k == "dkind":
                w = QComboBox(); [w.addItem(n, s) for s, n in (("aligned", "두 점 방향"), ("h", "가로"), ("v", "세로"))]
                w.setCurrentIndex(max(0, w.findData(it.get("dkind", "aligned"))))
            else:
                v = it.get(k); w = QLineEdit("" if v is None else (f"{v:g}" if isinstance(v, float) else str(v)))
            fl.addRow(self.LABELS[k], w); self.w[k] = w
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def values(self):
        out = {}
        for k, w in self.w.items():
            if isinstance(w, QComboBox):
                out[k] = w.currentData()
            elif k in ("text", "tol"):
                out[k] = w.text().strip() or None
            else:
                out[k] = float(w.text())
        return out

    def accept(self):
        try:
            vals = self.values()
        except ValueError:
            QMessageBox.information(self, "Drafting", "숫자 칸에는 숫자를 넣으세요"); return
        if self.win._do(DM.edit_item, self.win.dw, self.win.doc, self.gid, **vals) is not None:
            super().accept()


def install():
    W, Pp = DU.DraftingWindow, DU.Paper
    if getattr(W, "_more_installed", False):
        return
    W._more_installed = True
    DU.HINTS.update(HINTS)

    o_init = W.__init__

    def __init__(self, *a, **k):
        self.sel_item = None; self.item_drag = None
        o_init(self, *a, **k)
        _install_buttons(self); self.set_tool("select")
    W.__init__ = __init__

    o_click = W.paper_click

    def paper_click(self, x, y):
        if not tool_click(self, x, y):
            o_click(self, x, y)
        self.paper.update()
    W.paper_click = paper_click

    o_del = W.delete_selected

    def delete_selected(self):
        if self.sel_item:
            if self._do(DM.delete_item, self.dw, self.sel_item):
                self.say(f"지웠습니다: {self.sel_item}")
            self.sel_item = None; return
        o_del(self)
    W.delete_selected = delete_selected

    o_tool = W.set_tool

    def set_tool(self, key):
        o_tool(self, key)
        if key != "select":
            self.sel_item = None
    W.set_tool = set_tool

    def edit_item(self, gid):
        d = EditDialog(self, gid); self._edit_dialog = d
        return d
    W.edit_item = edit_item

    # ── 종이 마우스 ──
    o_press, o_move, o_rel, o_dbl = Pp.mousePressEvent, Pp.mouseMoveEvent, Pp.mouseReleaseEvent, Pp.mouseDoubleClickEvent

    def press(self, e):
        w = self.win
        if e.button() == Qt.LeftButton and w.tool == "select" and not (e.buttons() & Qt.MiddleButton):
            x, y = self.to_m(e.position())
            gid = DM.pick_item(w.dw, x, y, max(1.0, 6 / self.k))
            if gid:
                self.setFocus(); w.sel_item = gid; w.sel = None; w.item_drag = [gid, x, y, False]
                w.say(f"{gid} — 끌어 옮기기 · 두 번 눌러 고치기 · Del 지우기"); self.update(); return
            w.sel_item = None
        o_press(self, e)
    Pp.mousePressEvent = press

    def move(self, e):
        w = self.win
        if w.item_drag is not None and (e.buttons() & Qt.LeftButton):
            gid, x0, y0, moved = w.item_drag; x, y = self.to_m(e.position())
            if not moved:
                w.checkpoint(); w.item_drag[3] = True
            DM.move_item(w.dw, gid, x - x0, y - y0); w.item_drag[1], w.item_drag[2] = x, y
            w.redraw(tree=False); return
        o_move(self, e)
    Pp.mouseMoveEvent = move

    def release(self, e):
        w = self.win
        if w.item_drag is not None:
            moved = w.item_drag[3]; w.item_drag = None
            if moved:
                w.redraw()
            return
        o_rel(self, e)
    Pp.mouseReleaseEvent = release

    def dbl(self, e):
        w = self.win
        if e.button() == Qt.LeftButton and w.tool == "breakout" and len(w.picks) >= 3:
            tool_click(w, *self.to_m(e.position()), close=True); return
        if e.button() == Qt.LeftButton and w.tool == "select" and w.sel_item:
            w.edit_item(w.sel_item).exec(); return
        o_dbl(self, e)
    Pp.mouseDoubleClickEvent = dbl

    o_paint, o_prev = Pp.paintEvent, Pp._preview

    def paint(self, ev):
        o_paint(self, ev)
        w = self.win
        if not w.sel_item or w.sh is None:
            return
        try:
            it = DM.item(w.dw, w.sel_item)
        except DR.DraftError:
            w.sel_item = None; return
        import hutia_drawing as D
        tmp = D.Sheet(DR.sheet(w.dw)["format"]); DM.draw_item(tmp, w.dw, it)
        g = QPainter(self); g.setRenderHint(QPainter.Antialiasing)
        g.setPen(QPen(QColor(DU.SELECT), 2.4))
        for row in tmp.items:
            if row[0] == "line":
                pts = row[1]
                for a, b in zip(pts, pts[1:]):
                    g.drawLine(self.to_s(*a), self.to_s(*b))
        g.end()
    Pp.paintEvent = paint

    def preview(self, g):
        w = self.win
        if self.mouse is None or w.tool not in HINTS:
            return o_prev(self, g)
        x, y = self.to_m(self.mouse); m = self.mouse; pts = w.picks
        g.setPen(QPen(QColor(DU.SELECT), 1.4, Qt.DashLine)); g.setBrush(Qt.NoBrush)
        if w.tool == "breakout" and pts:
            for a, b in zip(pts, pts[1:]):
                g.drawLine(self.to_s(*a), self.to_s(*b))
            g.drawLine(self.to_s(*pts[-1]), m)
            if len(pts) >= 3 and math.dist(pts[0], (x, y)) < CLOSE_MM:
                g.drawEllipse(self.to_s(*pts[0]), 6, 6)
        elif w.tool == "break" and pts:
            horiz = abs(x - pts[0][0]) >= abs(y - pts[0][1])
            for px, py in (pts[0], (x, y)):
                if horiz:
                    g.drawLine(QPointF(self.to_s(px, py).x(), m.y() - 60), QPointF(self.to_s(px, py).x(), m.y() + 60))
                else:
                    g.drawLine(QPointF(m.x() - 60, self.to_s(px, py).y()), QPointF(m.x() + 60, self.to_s(px, py).y()))
        elif w.tool in ("g_line", "g_ext", "g_dim") and pts:
            g.drawLine(self.to_s(*pts[0]), self.to_s(*pts[1]) if len(pts) > 1 else m)
            if len(pts) == 2:
                kind, off = dim_kind(pts[0], pts[1], (x, y))
                g.drawText(m + QPointF(12, -8), {"h": "가로 치수", "v": "세로 치수", "aligned": "두 점 방향"}[kind])
        elif w.tool == "g_circle" and pts:
            r = math.dist(pts[0], (x, y)) * self.k; g.drawEllipse(self.to_s(*pts[0]), r, r)
        elif w.tool == "g_arc" and pts:
            for a, b in zip(pts, pts[1:]):
                g.drawLine(self.to_s(*a), self.to_s(*b))
            g.drawLine(self.to_s(*pts[-1]), m)
    Pp._preview = preview
