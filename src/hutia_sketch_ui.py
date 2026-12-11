# 휴티아 스케치 화면 — 마우스로 선 · 사각형 · 원 · 호를 그리고 구속을 걸면 바로 다시 푼다 (주철민)
# 쓰는 법(앱): ed = SketchEditor(parent, sk_dict, plane_label, background=[(x0,y0,x1,y1)…], env=…); ed.exec(); ed.result_dict()
# 계산은 hutia_sketch.Sketch(직접 만든 구속 계산기). 네트워크 · 파일 쓰기 없음.
import math, copy

from PySide6.QtWidgets import (
    QDialog, QWidget, QVBoxLayout, QHBoxLayout, QToolButton, QLabel, QListWidget, QListWidgetItem,
    QDialogButtonBox, QInputDialog, QButtonGroup, QFrame, QSizePolicy, QMessageBox, QScrollArea
)
from PySide6.QtGui import QPainter, QPen, QColor, QFont, QKeySequence, QShortcut, QBrush, QLinearGradient
from PySide6.QtCore import Qt, QPointF, QRectF, Signal

from hutia_sketch import Sketch, VALUE_CONS, spline_points, check_name

# 카티아 V5 구속 색: 완전 구속 초록 · 덜 구속 흰색 · 넘친 구속 보라 · 어긋난 구속 빨강 · 고른 것 주황
GREEN, GREEN_D = "#2e9b4f", "#3fe040"
WHITE, PURPLE, RED = "#ffffff", "#c040ff", "#ff2a2a"
BLUE = WHITE   # 옛 이름(덜 묶임 색) — 이제 카티아처럼 흰색
SELECT = "#ff9a1f"
BG_TOP, BG_BOT = "#26346a", "#8c9bc8"   # 카티아 V5 파란 그러데이션

# 한글 글꼴 — 맑은 고딕을 먼저, 없으면 시스템에 있는 한글 글꼴로(굴림 · 나눔고딕 · Noto …). 「어긋남」이 「이긋남」처럼 깨지지 않게
KOREAN_FAMILIES = ("Malgun Gothic", "맑은 고딕", "NanumGothic", "나눔고딕", "Noto Sans KR", "Noto Sans CJK KR",
                   "Gulim", "굴림", "Dotum", "돋움", "Apple SD Gothic Neo")
_UI_FAMILY = None


def ui_family():
    """이 PC 에 있는 첫 한글 글꼴 이름(없으면 시스템 기본)."""
    global _UI_FAMILY
    if _UI_FAMILY is None:
        from PySide6.QtGui import QFontDatabase
        have = set(QFontDatabase.families())
        _UI_FAMILY = next((f for f in KOREAN_FAMILIES if f in have), "") or QFont().defaultFamily()
    return _UI_FAMILY


def ui_font(pt=9, bold=False):
    f = QFont(ui_family(), pt)
    f.setBold(bold)
    f.setStyleStrategy(QFont.PreferAntialias)
    return f


def apply_korean_font(w, pt=9):
    """창(과 그 안 모든 위젯)의 글꼴을 한글 글꼴로. 스타일시트에도 font-family 를 넣어 덮이지 않게."""
    w.setFont(ui_font(pt))
    return ui_family()
SNAP_PX, PICK_PX = 9, 7

# 구속 인자 종류: p 점 · l 선 · c 원 · v 값
SCHEMA = {
    "coincident": "pp", "horizontal": "l", "vertical": "l", "length": "lv", "distance": "ppv", "equal": "ll",
    "parallel": "ll", "perpendicular": "ll", "angle": "llv", "concentric": "cc", "radius": "cv", "diameter": "cv",
    "equal_radius": "cc", "on_line": "pl", "on_circle": "pc", "tangent": "lc", "x": "pv", "y": "pv",
    "midpoint": "pl", "symmetric": "ppl", "line_dist": "llv", "radius_offset": "ccv",
}
NAMES = {
    "coincident": "일치", "horizontal": "수평", "vertical": "수직", "length": "길이", "distance": "거리", "equal": "같은 길이",
    "parallel": "평행", "perpendicular": "직각", "angle": "각도", "concentric": "동심", "radius": "반지름", "diameter": "지름",
    "equal_radius": "같은 반지름", "on_line": "선 위", "on_circle": "원 위", "tangent": "접함", "x": "X 위치", "y": "Y 위치",
    "midpoint": "가운데", "symmetric": "대칭", "line_dist": "선 사이 거리", "radius_offset": "반지름 차",
}
TAG = {"p": "P", "l": "L", "c": "C", "s": "S"}
# 그리기 도구: (키, 아이콘, 한글, 카티아 영어 이름)
TOOLS = [("select", "↖", "고르기/끌기", "Select"), ("line", "⌐", "프로파일(이어 그리기)", "Profile"), ("rect", "▭", "사각형", "Rectangle"),
         ("crect", "▣", "중심 사각형", "Centered Rectangle"), ("rect3", "▱", "기운 사각형", "Oriented Rectangle"),   # 조태산 hutia_sketch_rects 2026-12-11
         ("circle", "◯", "원", "Circle"), ("arc", "◠", "호", "Arc"), ("spline", "∿", "스플라인", "Spline"),
         ("trim", "✂", "빠른 자르기", "Quick Trim"), ("extend", "⇥", "늘이기", "Trim · Extend")]
TAU = 2 * math.pi


class SketchCanvas(QWidget):
    changed = Signal()
    status = Signal(str)

    def __init__(self, ed):
        super().__init__()
        self.ed = ed
        self.setMouseTracking(True); self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumSize(640, 460); self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.scale, self.off = 4.0, QPointF(320, 230)   # 1mm = scale px, off = 원점의 화면 자리
        self.tool = "select"
        self.chain = []          # 그리는 중인 점들(선: 이어 그리기, 사각형/원/호: 클릭 모은 것)
        self.mouse = QPointF()
        self.drag_pt = None; self.pan_from = None; self.zoom_from = None

    # ── 좌표 ──
    def to_s(self, x, y):
        return QPointF(self.off.x() + x * self.scale, self.off.y() - y * self.scale)

    def to_m(self, p):
        return ((p.x() - self.off.x()) / self.scale, (self.off.y() - p.y()) / self.scale)

    def fit(self):
        sk = self.ed.sk
        xs = [p[0] for p in sk.pts] + [b[0] for b in self.ed.bg] + [b[2] for b in self.ed.bg]
        ys = [p[1] for p in sk.pts] + [b[1] for b in self.ed.bg] + [b[3] for b in self.ed.bg]
        for c, r in sk.circles:
            cx, cy = sk.pts[c]; xs += [cx - r, cx + r]; ys += [cy - r, cy + r]
        if not xs:
            xs, ys = [-50, 50], [-40, 40]
        w, h = max(max(xs) - min(xs), 10), max(max(ys) - min(ys), 10)
        W, H = max(self.width(), 200), max(self.height(), 200)
        self.scale = min(W / (w * 1.3), H / (h * 1.3))
        cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
        self.off = QPointF(W / 2 - cx * self.scale, H / 2 + cy * self.scale)
        self.update()

    # ── 고르기 ──
    def hit(self, sp, kinds="plcs"):
        sk = self.ed.sk; best = None
        if "p" in kinds:
            for i, p in enumerate(sk.pts):
                d = _dist(self.to_s(*p), sp)
                if d <= SNAP_PX and (best is None or d < best[0]):
                    best = (d, ("p", i))
            if best:
                return best[1]
        if "l" in kinds:
            for i, (a, b) in enumerate(sk.lines):
                d = _seg_dist(sp, self.to_s(*sk.pts[a]), self.to_s(*sk.pts[b]))
                if d <= PICK_PX and (best is None or d < best[0]):
                    best = (d, ("l", i))
        if "c" in kinds:
            spans = {a[0]: _arc_span(sk, a) for a in sk.arcs}
            m = self.to_m(sp)
            for i, (c, r) in enumerate(sk.circles):
                d = abs(_dist(self.to_s(*sk.pts[c]), sp) - r * self.scale)
                if i in spans:   # 호는 그려진 부분만
                    a0, span = spans[i]
                    if not _in_span(math.atan2(m[1] - sk.pts[c][1], m[0] - sk.pts[c][0]), a0, span):
                        continue
                if d <= PICK_PX and (best is None or d < best[0]):
                    best = (d, ("c", i))
        if "s" in kinds:
            for i in range(len(sk.splines)):
                sm = [self.to_s(*q) for q in sk.spline_samples(i)]
                d = min(_seg_dist(sp, sm[k], sm[k + 1]) for k in range(len(sm) - 1)) if len(sm) > 1 else 1e9
                if d <= PICK_PX and (best is None or d < best[0]):
                    best = (d, ("s", i))
        return best[1] if best else None

    def snap_point(self, sp):
        """화면 점 → 있는 점 번호(가까우면) 또는 새 좌표."""
        h = self.hit(sp, "p")
        return h[1] if h else self.to_m(sp)

    # ── 마우스 ──
    def mousePressEvent(self, e):
        sp = e.position(); self.setFocus()
        if self.pan_from is not None and e.button() in (Qt.LeftButton, Qt.RightButton) and (e.buttons() & Qt.MiddleButton):
            self.zoom_from = (sp, self.scale, self.to_m(sp)); return   # 가운데를 누른 채 왼/오 클릭 → 확대 · 축소
        if e.button() in (Qt.MiddleButton,) or (e.button() == Qt.RightButton and self.tool == "select"):
            self.pan_from = sp; self.zoom_from = None; return
        if e.button() == Qt.RightButton:   # 그리기 끝
            if self.tool == "spline":
                self.ed.finish_spline(); return
            self.chain = []; self.update(); return
        if e.button() != Qt.LeftButton:
            return
        if self.tool == "select":
            h = self.hit(sp)
            add = bool(e.modifiers() & (Qt.ShiftModifier | Qt.ControlModifier))
            self.ed.select(h, add)
            if h and h[0] == "p":
                self.ed.checkpoint(); self.drag_pt = h[1]
            return
        self.ed.click_tool(self.tool, sp)

    def mouseMoveEvent(self, e):
        sp = e.position(); self.mouse = sp
        if self.zoom_from is not None:
            p0, s0, m0 = self.zoom_from
            self.scale = max(1e-3, s0 * 1.01 ** (p0.y() - sp.y()))   # 위로 끌면 확대
            self.off = QPointF(p0.x() - m0[0] * self.scale, p0.y() + m0[1] * self.scale)
            self.update(); return
        if self.pan_from is not None:
            self.off += sp - self.pan_from; self.pan_from = sp; self.update(); return
        if self.drag_pt is not None:
            x, y = self.to_m(sp)
            self.ed.sk.drag(self.drag_pt, x, y); self.ed.dragged = True
            self.update(); return
        x, y = self.to_m(sp)
        self.status.emit(f"x {x:.2f}  y {y:.2f}")
        self.update()

    def mouseReleaseEvent(self, e):
        if self.zoom_from is not None:
            if not (e.buttons() & Qt.MiddleButton):
                self.zoom_from = None; self.pan_from = None
            return
        if self.pan_from is not None:
            self.pan_from = None
        if self.drag_pt is not None:
            self.drag_pt = None
            if self.ed.dragged:
                self.ed.dragged = False; self.ed.after_change(resolve=False)
            else:
                self.ed.undo_stack.pop()   # 누르기만 했으면 되돌리기 칸을 남기지 않는다

    def wheelEvent(self, e):
        k = 1.15 if e.angleDelta().y() > 0 else 1 / 1.15
        p = e.position(); m = self.to_m(p)
        self.scale *= k
        self.off = QPointF(p.x() - m[0] * self.scale, p.y() + m[1] * self.scale)
        self.update()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter) and self.tool == "spline" and self.chain:
            self.ed.finish_spline()
        elif e.key() == Qt.Key_Escape:
            if self.chain:
                self.chain = []; self.update()
            else:
                self.ed.set_tool("select")
        elif e.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.ed.delete_selected()
        else:
            super().keyPressEvent(e)

    # ── 그리기 ──
    def paintEvent(self, _):
        g = QPainter(self); g.setRenderHint(QPainter.Antialiasing)
        grad = QLinearGradient(0, 0, 0, self.height()); grad.setColorAt(0, QColor(BG_TOP)); grad.setColorAt(1, QColor(BG_BOT))
        g.fillRect(self.rect(), QBrush(grad))
        self._grid(g)
        sk, ed = self.ed.sk, self.ed
        pen = QPen(QColor("#ffe08a"), 1, Qt.DashLine)   # 3D 모서리(바탕선)
        g.setPen(pen)
        for x0, y0, x1, y1 in ed.bg:
            g.drawLine(self.to_s(x0, y0), self.to_s(x1, y1))
        sel = set(ed.sel)
        st = ed.state or {}
        col = self.entity_color
        axes = set(getattr(sk, "axes", []) or [])
        for i, (a, b) in enumerate(sk.lines):
            g.setPen(QPen(QColor(SELECT) if ("l", i) in sel else col("l", i), 2.4 if ("l", i) in sel else 1.8,
                          Qt.DashDotLine if i in axes else Qt.SolidLine))   # 축선: 1점 쇄선
            g.drawLine(self.to_s(*sk.pts[a]), self.to_s(*sk.pts[b]))
        arc_c = {a[0]: a for a in sk.arcs}
        for i, (c, r) in enumerate(sk.circles):
            g.setPen(QPen(QColor(SELECT) if ("c", i) in sel else col("c", i), 2.4 if ("c", i) in sel else 1.8))
            cs = self.to_s(*sk.pts[c]); R = r * self.scale
            rect = QRectF(cs.x() - R, cs.y() - R, 2 * R, 2 * R)
            if i in arc_c:
                _, a, b = arc_c[i]
                a0 = math.degrees(math.atan2(sk.pts[a][1] - sk.pts[c][1], sk.pts[a][0] - sk.pts[c][0]))
                a1 = math.degrees(math.atan2(sk.pts[b][1] - sk.pts[c][1], sk.pts[b][0] - sk.pts[c][0]))
                span = (a1 - a0) % 360 or 360
                g.drawArc(rect, int(a0 * 16), int(span * 16))
            else:
                g.drawEllipse(rect)
        for i in range(len(sk.splines)):
            g.setPen(QPen(QColor(SELECT) if ("s", i) in sel else col("s", i), 2.4 if ("s", i) in sel else 1.8))
            sm = [self.to_s(*q) for q in sk.spline_samples(i)]
            for k in range(len(sm) - 1):
                g.drawLine(sm[k], sm[k + 1])
        self._dims(g)
        for i, p in enumerate(sk.pts):
            s = self.to_s(*p)
            if i in sk.fixed:
                g.setPen(QPen(col("p", i), 1.6)); g.setBrush(Qt.NoBrush)   # 고정(Fix): 네모
                g.drawRect(QRectF(s.x() - 3.5, s.y() - 3.5, 7, 7))
            else:   # 카티아 점: 상태 색 ×
                c_ = QColor(SELECT) if ("p", i) in sel else col("p", i)
                g.setPen(QPen(c_, 1.6)); g.setBrush(Qt.NoBrush)
                g.drawLine(QPointF(s.x() - 3, s.y() - 3), QPointF(s.x() + 3, s.y() + 3))
                g.drawLine(QPointF(s.x() - 3, s.y() + 3), QPointF(s.x() + 3, s.y() - 3))
        g.setBrush(Qt.NoBrush)
        self._preview(g)
        g.end()

    def entity_color(self, kind, i):
        """카티아 구속 색: 빨강 = 어긋남(Inconsistent) · 보라 = 넘침(Over-constrained) · 흰색 = 덜 구속(끌면 움직임) · 초록 = 완전 구속."""
        st = self.ed.state or {}
        sk = self.ed.sk
        bad = self.ed.conflict_ents
        if kind == "p":
            pts = {i}; over = i in st.get("over_pts", ())
        elif kind == "l":
            pts = set(sk.lines[i]); over = i in st.get("over_lines", ())
        elif kind == "c":
            pts = {sk.circles[i][0]}; over = i in st.get("over_circles", ())
            if not over and i in st.get("free_circles", ()):
                return QColor(WHITE)
        else:
            pts = set(sk.splines[i]); over = bool(pts & set(st.get("over_pts", ())))
        if over:
            return QColor(RED) if (kind, i) in bad else QColor(PURPLE)
        if pts & set(st.get("free_pts", ())):
            return QColor(WHITE)
        return QColor(GREEN_D)

    def _grid(self, g):
        step = 10.0
        while step * self.scale < 18:
            step *= 5
        while step * self.scale > 120:
            step /= 5
        x0, y1 = self.to_m(QPointF(0, 0)); x1, y0 = self.to_m(QPointF(self.width(), self.height()))
        g.setPen(QPen(QColor(255, 255, 255, 38), 1))
        k = math.floor(x0 / step)
        while k * step <= x1:
            g.drawLine(self.to_s(k * step, y0), self.to_s(k * step, y1)); k += 1
        k = math.floor(y0 / step)
        while k * step <= y1:
            g.drawLine(self.to_s(x0, k * step), self.to_s(x1, k * step)); k += 1
        g.setPen(QPen(QColor("#d9b36c"), 1.4, Qt.DashDotLine))   # H · V 축(카티아처럼 점쇄선)
        g.drawLine(self.to_s(x0, 0), self.to_s(x1, 0)); g.drawLine(self.to_s(0, y0), self.to_s(0, y1))
        o = self.to_s(0, 0); g.setFont(ui_font(8, True)); g.setPen(QColor("#d9b36c"))
        g.drawText(QPointF(o.x() + 30, o.y() - 4), "H"); g.drawText(QPointF(o.x() + 4, o.y() - 30), "V")

    def _dims(self, g):
        sk = self.ed.sk
        g.setFont(ui_font(8)); g.setPen(QColor("#ffffff"))
        for i, c in enumerate(sk.cons):
            k = c[0]; t = None
            v = self.ed.exprs[i] or (f"{c[-1]:g}" if k in VALUE_CONS else "")
            if k == "length":
                a, b = sk.lines[c[1]]; m = _mid(sk.pts[a], sk.pts[b]); t = v
            elif k in ("radius", "diameter"):
                cc, r = sk.circles[c[1]]; p = sk.pts[cc]; m = (p[0] + r * 0.7, p[1] + r * 0.7); t = ("R" if k == "radius" else "Ø") + v
            elif k == "distance":
                m = _mid(sk.pts[c[1]], sk.pts[c[2]]); t = v
            elif k == "angle":
                a, b = sk.lines[c[1]]; m = sk.pts[a]; t = v + "°"
            elif k == "line_dist":
                a, b = sk.lines[c[2]]; m = _mid(sk.pts[a], sk.pts[b]); t = "↔" + v
            elif k == "radius_offset":
                cc, r = sk.circles[c[2]]; p = sk.pts[cc]; m = (p[0] - r * 0.7, p[1] + r * 0.7); t = "R+" + v
            elif k in ("horizontal", "vertical"):
                a, b = sk.lines[c[1]]; m = _mid(sk.pts[a], sk.pts[b]); t = "H" if k == "horizontal" else "V"
            if t:
                if k in VALUE_CONS and self.ed.names_at(i):
                    t = f"{self.ed.names_at(i)} {t}"
                s = self.to_s(*m)
                dy = 13 if k in ("horizontal", "vertical") else -4   # H·V 표시는 치수 글자와 겹치지 않게 아래로
                g.drawText(QPointF(s.x() + 4, s.y() + dy), t)

    def _preview(self, g):
        if not self.chain or self.tool not in ("line", "rect", "crect", "rect3", "circle", "arc", "spline"):
            return
        sk = self.ed.sk
        pts = [sk.pts[q] if isinstance(q, int) else q for q in self.chain]
        cur = self.to_m(self.mouse)
        g.setPen(QPen(QColor(SELECT), 1.4, Qt.DashLine))
        if self.tool == "line":
            g.drawLine(self.to_s(*pts[-1]), self.to_s(*cur))
        elif self.tool == "rect":
            a = pts[0]
            for p, q in (((a[0], a[1]), (cur[0], a[1])), ((cur[0], a[1]), cur), (cur, (a[0], cur[1])), ((a[0], cur[1]), (a[0], a[1]))):
                g.drawLine(self.to_s(*p), self.to_s(*q))
        elif self.tool == "crect":
            c = pts[0]; w, h = abs(cur[0] - c[0]), abs(cur[1] - c[1])
            cs = [(c[0] - w, c[1] - h), (c[0] + w, c[1] - h), (c[0] + w, c[1] + h), (c[0] - w, c[1] + h)]
            for k in range(4):
                g.drawLine(self.to_s(*cs[k]), self.to_s(*cs[(k + 1) % 4]))
            s0 = self.to_s(*c); g.drawLine(QPointF(s0.x() - 4, s0.y()), QPointF(s0.x() + 4, s0.y())); g.drawLine(QPointF(s0.x(), s0.y() - 4), QPointF(s0.x(), s0.y() + 4))
        elif self.tool == "rect3":
            if len(pts) == 1:
                g.drawLine(self.to_s(*pts[0]), self.to_s(*cur))
            else:
                (x0, y0), (x1, y1) = pts[0], pts[1]; dx, dy = x1 - x0, y1 - y0; L = math.hypot(dx, dy) or 1.0
                nx, ny = -dy / L, dx / L; hh = (cur[0] - x0) * nx + (cur[1] - y0) * ny
                cs = [(x0, y0), (x1, y1), (x1 + nx * hh, y1 + ny * hh), (x0 + nx * hh, y0 + ny * hh)]
                for k in range(4):
                    g.drawLine(self.to_s(*cs[k]), self.to_s(*cs[(k + 1) % 4]))
        elif self.tool in ("circle", "arc"):
            c = pts[0]; r = math.hypot(cur[0] - c[0], cur[1] - c[1]) if len(pts) == 1 else math.hypot(pts[1][0] - c[0], pts[1][1] - c[1])
            cs = self.to_s(*c); R = r * self.scale
            g.drawEllipse(cs, R, R)
        elif self.tool == "spline":
            sm = [self.to_s(*q) for q in spline_points(pts + [cur])]
            for k in range(len(sm) - 1):
                g.drawLine(sm[k], sm[k + 1])


class SketchEditor(QDialog):
    def __init__(self, parent, sk_dict, plane_label="XY", background=None, env=None):
        super().__init__(parent)
        self.setWindowTitle(f"Sketcher(스케처) — {plane_label}")
        self.resize(1080, 700)
        if isinstance(env, dict):
            import hutia_model as M
            envd = env
            self.env = lambda e: M.safe_eval(e, envd)
        else:
            self.env = env
        sk_dict = sk_dict or {}
        self.exprs = [c[-1] if (c and c[0] in VALUE_CONS and isinstance(c[-1], str)) else None for c in sk_dict.get("cons", [])]
        self.names = [n or None for n in (sk_dict.get("names") or [])]
        self.keep = {k: copy.deepcopy(sk_dict[k]) for k in ("named_last",) if k in sk_dict}  # 태그 맞춤 기록은 그대로 돌려준다
        self.sk = Sketch.from_dict(sk_dict, env=self._eval)
        self.bg = list(background or [])
        self.sel = []; self.undo_stack = []; self.dragged = False; self.dof_now = None; self.state = None
        self.conflict_ents = set()

        self.canvas = SketchCanvas(self)
        self.canvas.status.connect(lambda t: self.coord.setText(t))

        # 오른쪽 세로 도구 막대(카티아처럼) — 아이콘 · 한글(카티아 영어 이름)
        tools = QVBoxLayout(); tools.setSpacing(2)
        self.exit_btn = _btn("⏏ 스케치 나가기\n(Exit workbench)"); self.exit_btn.setObjectName("exit")
        self.exit_btn.setToolTip("스케치를 마치고 3D(Part Design)로 돌아갑니다"); self.exit_btn.clicked.connect(self.accept)
        tools.addWidget(self.exit_btn)
        self.tool_btns = QButtonGroup(self); self.tool_btns.setExclusive(True)
        tools.addWidget(_head("Profile · 그리기"))
        for key, icon, ko, en in TOOLS:
            b = _btn(f"{icon} {ko}({en})", checkable=True); b.clicked.connect(lambda _=False, k=key: self.set_tool(k))
            b.setToolTip(f"{en} — {ko}"); self.tool_btns.addButton(b); b.setProperty("tool", key); tools.addWidget(b)
        b = _btn("⧉ 오프셋(Offset)"); b.clicked.connect(self.offset_selected); tools.addWidget(b)
        # 축선 단추는 hutia_sketch_axis_ui(김춘배 2026-12-11)가 붙인다 — 그리기 · 고른 선을 축선으로
        for text, tip, fn in (("⇋ 미러(Mirror)", "고른 선 · 원 · 호를 마지막에 고른 선에 대해 대칭 복사", self.mirror_selected),
                              ("⋮⋮ 직선 패턴(Rectangular Pattern)", "고른 것을 간격 · 개수만큼 복사(원본을 따라감)", self.pattern_linear_selected),
                              ("✲ 원형 패턴(Circular Pattern)", "고른 것을 고른 점 둘레로 개수만큼 복사", self.pattern_circular_selected)):
            b = _btn(text); b.setToolTip(tip); b.clicked.connect(fn); tools.addWidget(b)
        tools.addWidget(_head("Constraint · 구속(고른 것에)"))
        for icon, ko, en, fn in (("⊡", "치수", "Constraint", self.c_dimension),
                                 ("⊙", "일치", "Coincidence", self.c_coincident), ("―", "수평", "Horizontal", lambda: self.c_each_line("horizontal")),
                                 ("|", "수직", "Vertical", lambda: self.c_each_line("vertical")), ("∥", "평행", "Parallelism", lambda: self.c_two("parallel", "ll")),
                                 ("⊥", "직각", "Perpendicular", lambda: self.c_two("perpendicular", "ll")), ("=", "같게", "Equal", self.c_equal),
                                 ("◎", "동심", "Concentricity", lambda: self.c_two("concentric", "cc")), ("⌒", "접함", "Tangency", self.c_tangent),
                                 ("⋯", "가운데", "Midpoint", self.c_midpoint), ("⇹", "대칭", "Symmetry", self.c_symmetric), ("⚓", "고정 / 풀기", "Fix", self.c_fix)):
            b = _btn(f"{icon} {ko}({en})"); b.setToolTip(f"{en} — {ko}"); b.clicked.connect(fn); tools.addWidget(b)
        tools.addWidget(_head("View · 보기"))
        for text, fn in (("⛶ 화면 맞춤(Fit All In)", self.canvas.fit), ("↶ 되돌리기(Undo) Ctrl+Z", self.undo), ("✕ 지우기(Delete) Del", self.delete_selected)):
            b = _btn(text); b.clicked.connect(fn); tools.addWidget(b)
        tools.addStretch(1)
        cancel = _btn("변경 버리고 나가기"); cancel.setStyleSheet("color:#888"); cancel.clicked.connect(self.reject); tools.addWidget(cancel)
        tw = QWidget(); tw.setLayout(tools)
        # 도구가 늘어도 창 높이를 밀어 올리지 않게 스크롤로 감싼다(그림판 크기 · 좌표가 그대로)
        rw = QScrollArea(); rw.setWidget(tw); rw.setWidgetResizable(True); rw.setFrameShape(QFrame.NoFrame)
        rw.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); rw.setFixedWidth(220)

        # 왼쪽 트리 자리: 스케치 · 걸린 구속(카티아 스펙 트리처럼 왼쪽)
        right = QVBoxLayout()
        right.addWidget(_head(f"Sketch — {plane_label}"))
        right.addWidget(QLabel("Constraints · 걸린 구속(두 번 눌러 값 고치기)"))
        self.cons_list = QListWidget(); self.cons_list.itemDoubleClicked.connect(self.edit_value)
        self.cons_list.setFixedWidth(250); right.addWidget(self.cons_list)
        b = _btn("치수 이름 …(말로 고칠 때 부를 이름)"); b.clicked.connect(self.name_constraint); right.addWidget(b)
        b = _btn("고른 구속 지우기"); b.clicked.connect(self.delete_constraint); right.addWidget(b)
        left = QWidget(); left.setLayout(right)

        mid = QHBoxLayout(); mid.addWidget(left); mid.addWidget(self.canvas, 1); mid.addWidget(rw)
        self.dof_lbl = QLabel(); self.dof_lbl.setMinimumWidth(130); self.dof_lbl.setStyleSheet("font-weight:bold;padding:2px 8px")
        self.msg = QLabel(); self.msg.setStyleSheet("color:#555")
        self.coord = QLabel(); self.coord.setStyleSheet("color:#888")
        bottom = QHBoxLayout(); bottom.addWidget(self.dof_lbl); bottom.addWidget(self.msg, 1); bottom.addWidget(self.coord)

        lay = QVBoxLayout(self); lay.addLayout(mid, 1); lay.addLayout(bottom)
        QShortcut(QKeySequence.Undo, self, self.undo)
        apply_korean_font(self)
        self.setStyleSheet(f"QWidget{{font-family:\"{ui_family()}\"}} QToolButton{{text-align:left;padding:3px}} QToolButton:checked{{background:{SELECT};color:white}}"
                           f" QToolButton#exit{{background:#1f4e9c;color:white;font-weight:bold;padding:6px}}")

        self.set_tool("select")
        self.sk.solve(); self.refresh()
        self.canvas.fit()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:   # 카티아처럼 Esc 는 하던 명령만 멈춘다(나가기는 [Exit workbench])
            self.canvas.keyPressEvent(e); return
        super().keyPressEvent(e)

    # ── 공통 ──
    def _eval(self, e):
        if self.env is None:
            return float(str(e).lstrip("="))
        return self.env(e)

    def say(self, t):
        self.msg.setText(t)

    def set_tool(self, key):
        self.canvas.tool = key; self.canvas.chain = []
        for b in self.tool_btns.buttons():
            b.setChecked(b.property("tool") == key)
        hints = {"select": "점을 끌면 구속을 지키며 따라옵니다. Shift 로 여러 개 고르기 · 오른쪽 끌기로 화면 이동 · 휠 확대",
                 "line": "누를 때마다 선이 이어집니다. 첫 점을 다시 누르면 닫히고, 오른쪽 클릭이나 Esc 로 끝납니다",
                 "rect": "두 꼭짓점을 누르세요", "crect": "가운데 → 한 꼭짓점을 누르세요(가로 · 세로 치수가 걸리고 가운데를 지킵니다)",
                 "rect3": "한 변의 두 점 → 높이를 정할 셋째 점을 누르세요(카티아 Oriented Rectangle)", "circle": "중심 → 둘레 한 점을 누르세요", "arc": "중심 → 시작 → 끝(반시계)을 누르세요",
                 "spline": "곡선이 지날 점을 차례로 누르세요. 첫 점을 다시 누르면 닫히고, 오른쪽 클릭 · Enter · Esc 로 끝납니다",
                 "trim": "지울 토막을 누르세요 — 다른 선과 만나는 곳까지 잘립니다(만나는 데가 없으면 통째로 지움)",
                 "extend": "늘일 선 · 호의 끝 쪽을 누르세요 — 처음 만나는 선까지 늘어납니다"}
        self.say(hints[key]); self.canvas.update()

    def checkpoint(self):
        self.undo_stack.append((self.sk.to_dict(), list(self.exprs), set(self.sk.fixed), list(self._names())))
        del self.undo_stack[:-100]

    def undo(self):
        if not self.undo_stack:
            return
        d, ex, _, nm = self.undo_stack.pop()
        self.sk = Sketch.from_dict(d); self.exprs = ex; self.names = nm; self.sel = []
        self.refresh(); self.say("되돌렸습니다")

    def after_change(self, resolve=True):
        if resolve:
            ok, err = self.sk.solve()
            if not ok:
                self.say(f"구속을 다 맞추지 못했습니다(오차 {err:.2g}) — 서로 어긋나는 구속이 있는지 보세요")
        self.refresh()

    def refresh(self):
        try:
            self.state = self.sk.analyze(); self.dof_now = self.state["dof"]
        except Exception:
            self.state = None
            try:
                self.dof_now = self.sk.dof()
            except Exception:
                self.dof_now = None
        st = self.state or {}
        over = sorted(set(st.get("redundant", [])) | set(st.get("conflict", [])))
        self.conflict_ents = self._ents(st.get("conflict", []))
        if over:
            if st.get("conflict"):
                what, col = "어긋남(Inconsistent)", RED
                tip = "빨간 구속은 서로 어긋납니다 — 하나를 지우거나 값을 고치세요"
            else:
                what, col = "넘침(Over-constrained)", PURPLE
                tip = "보라색 구속은 다른 구속과 겹칩니다 — 하나를 지우세요"
            self.dof_lbl.setText(f"구속 {what} {len(over)}개" + (f" · 자유도 {self.dof_now}" if self.dof_now else ""))
            self.dof_lbl.setStyleSheet(f"font-weight:bold;padding:2px 8px;color:white;background:{col}")
            self.dof_lbl.setToolTip(tip)
        elif self.dof_now == 0:
            self.dof_lbl.setText("완전 구속(Iso-constrained)")
            self.dof_lbl.setStyleSheet(f"font-weight:bold;padding:2px 8px;color:white;background:{GREEN}")
            self.dof_lbl.setToolTip("모든 도형이 정해졌습니다(초록)")
        else:
            self.dof_lbl.setText(f"덜 구속(Under-constrained) · 남은 자유도 {self.dof_now}")
            self.dof_lbl.setStyleSheet("font-weight:bold;padding:2px 8px;color:#26346a;background:white;border:1px solid #26346a")
            self.dof_lbl.setToolTip("흰 도형은 아직 덜 묶였습니다 — 치수나 구속을 더 거세요")
        self.cons_list.clear()
        for i, c in enumerate(self.sk.cons):
            args = [TAG[t] + str(a) for t, a in zip(SCHEMA.get(c[0], ""), c[1:]) if t != "v"]
            v = ""
            if c[0] in VALUE_CONS:
                v = " = " + (self.exprs[i] + f" ({c[-1]:g})" if self.exprs[i] else f"{c[-1]:g}")
            nm = f"「{self.names_at(i)}」 " if self.names_at(i) else ""
            it = QListWidgetItem(f"{nm}{NAMES.get(c[0], c[0])}  {' '.join(args)}{v}"); it.setData(Qt.UserRole, i)
            if i in over:
                it.setForeground(QColor(RED if i in st.get("conflict", []) else PURPLE))
                it.setText(it.text() + ("  ✗ 어긋남" if i in st.get("conflict", []) else "  ⚠ 겹침"))
            self.cons_list.addItem(it)
        for p in sorted(self.sk.fixed):
            self.cons_list.addItem(QListWidgetItem(f"고정  P{p}"))
        self.canvas.update()

    def _ents(self, idxs):
        """구속 번호들 → 걸린 도형 {("p", i) · ("l", i) · ("c", i)} (선 · 원이면 끝점 · 중심도)."""
        out = set(); sk = self.sk
        for k in idxs:
            if k >= len(sk.cons):
                continue
            c = sk.cons[k]
            for t, a in zip(SCHEMA.get(c[0], ""), c[1:]):
                if t == "p":
                    out.add(("p", a))
                elif t == "l" and a < len(sk.lines):
                    out.add(("l", a)); out.update(("p", q) for q in sk.lines[a])
                elif t == "c" and a < len(sk.circles):
                    out.add(("c", a)); out.add(("p", sk.circles[a][0]))
        return out

    def select(self, h, add=False):
        if not add:
            self.sel = []
        if h:
            if h in self.sel:
                self.sel.remove(h)
            else:
                self.sel.append(h)
        names = " ".join(TAG[k] + str(i) for k, i in self.sel)
        self.say(f"고른 것: {names}" if names else "")
        self.canvas.update()

    def picked(self, kind):
        return [i for k, i in self.sel if k == kind]

    # ── 그리기 ──
    def _pt(self, q):
        """스냅된 점 번호 또는 새 좌표 → 점 번호."""
        return q if isinstance(q, int) else self.sk.point(*q)

    def click_tool(self, tool, sp):
        cv = self.canvas
        if tool in ("trim", "extend"):
            h = cv.hit(sp, "lcs")
            if not h:
                self.say("선 · 원 · 호를 누르세요"); return
            (self.trim_at if tool == "trim" else self.extend_at)(h, cv.to_m(sp)); return
        q = cv.snap_point(sp)
        if tool == "spline":
            if not cv.chain:
                self.checkpoint(); cv.chain = [self._pt(q)]; cv.update(); return
            b = self._pt(q)
            if b == cv.chain[-1]:
                return
            if b == cv.chain[0]:
                if len(cv.chain) >= 3:   # 첫 점으로 돌아오면 닫힌 곡선
                    cv.chain.append(b); self.finish_spline()
                return
            cv.chain.append(b); cv.update(); return
        if tool == "line":
            if not cv.chain:
                self.checkpoint(); cv.chain = [self._pt(q)]; return
            a = cv.chain[-1]; first = cv.chain[0]
            b = self._pt(q)
            if b == a:
                return
            li = self.sk.line_pts(a, b)
            pa, pb = self.sk.pts[a], self.sk.pts[b]
            ang = math.degrees(math.atan2(pb[1] - pa[1], pb[0] - pa[0])) % 180
            if min(ang, 180 - ang) < 3:
                self.sk.add("horizontal", li); self.exprs.append(None)
            elif abs(ang - 90) < 3:
                self.sk.add("vertical", li); self.exprs.append(None)
            if b == first and len(cv.chain) >= 2:
                cv.chain = []; self.say("닫힌 윤곽이 됐습니다")
            else:
                cv.chain.append(b)
            self.after_change()
        elif tool == "rect":
            if not cv.chain:
                cv.chain = [q]; return
            self.checkpoint()
            a = cv.chain[0]; pa = self.sk.pts[a] if isinstance(a, int) else a
            pb = self.sk.pts[q] if isinstance(q, int) else q
            p0 = self._pt(a); p2 = self._pt(q)
            p1 = self.sk.point(pb[0], pa[1]); p3 = self.sk.point(pa[0], pb[1])
            ls = [self.sk.line_pts(p0, p1), self.sk.line_pts(p1, p2), self.sk.line_pts(p2, p3), self.sk.line_pts(p3, p0)]
            for k, li in enumerate(ls):
                self.sk.add("horizontal" if k % 2 == 0 else "vertical", li); self.exprs.append(None)
            cv.chain = []; self.after_change()
        elif tool in ("crect", "rect3"):   # 중심 사각형(가운데 → 꼭짓점) · 기운 사각형(변 두 점 → 셋째 점) — hutia_sketch_rects
            cv.chain.append(q)
            if len(cv.chain) < (2 if tool == "crect" else 3):
                return
            P = [self.sk.pts[x] if isinstance(x, int) else x for x in cv.chain]; cv.chain = []
            import hutia_sketch_rects as RS
            self.checkpoint(); n0 = len(self.sk.cons)
            try:
                if tool == "crect":
                    RS.center_rect(self.sk, P[0][0], P[0][1], 2 * abs(P[1][0] - P[0][0]), 2 * abs(P[1][1] - P[0][1]))
                else:
                    RS.rect3(self.sk, P[0][0], P[0][1], P[1][0], P[1][1], P[2][0], P[2][1])
            except ValueError as e:
                self.undo_stack.pop(); self.say(str(e)); cv.update(); return
            self.exprs += [None] * (len(self.sk.cons) - n0)
            self.after_change(); self.say("사각형을 그렸습니다 — 치수를 두 번 눌러 값을 고치세요")
        elif tool == "circle":
            if not cv.chain:
                cv.chain = [q]; return
            self.checkpoint()
            c = self._pt(cv.chain[0]); pc = self.sk.pts[c]
            pr = self.sk.pts[q] if isinstance(q, int) else q
            r = math.hypot(pr[0] - pc[0], pr[1] - pc[1])
            if r < 1e-6:
                self.undo_stack.pop(); return
            self.sk.circles.append([c, r]); cv.chain = []; self.after_change()
        elif tool == "arc":
            cv.chain.append(q)
            if len(cv.chain) < 3:
                return
            self.checkpoint()
            c = self._pt(cv.chain[0]); pc = self.sk.pts[c]
            s0 = self.sk.pts[cv.chain[1]] if isinstance(cv.chain[1], int) else cv.chain[1]
            r = math.hypot(s0[0] - pc[0], s0[1] - pc[1])
            a = self._pt(cv.chain[1])
            e = cv.chain[2]; pe = self.sk.pts[e] if isinstance(e, int) else e
            if not isinstance(e, int):   # 끝점은 반지름에 맞춰 원 위로
                t = math.atan2(pe[1] - pc[1], pe[0] - pc[0]); e = (pc[0] + r * math.cos(t), pc[1] + r * math.sin(t))
            b = self._pt(e)
            self.sk.circles.append([c, r]); self.sk.arcs.append([len(self.sk.circles) - 1, a, b])
            cv.chain = []; self.after_change()

    # ── 구속 ──
    def _add(self, kind, *args, expr=None):
        """구속 하나 넣고 풀기. 못 맞추면 되돌린다."""
        self.checkpoint()
        self.sk.add(kind, *args); self.exprs.append(expr)
        ok, err = self.sk.solve()
        if not ok:
            self.undo(); self.say(f"「{NAMES.get(kind, kind)}」은 다른 구속과 어긋나 넣지 않았습니다")
            return False
        self.refresh(); return True

    def c_coincident(self):
        P, L, C = self.picked("p"), self.picked("l"), self.picked("c")
        if len(P) == 2 and not L and not C:
            self._add("coincident", P[0], P[1])
        elif len(P) == 1 and len(L) == 1:
            self._add("on_line", P[0], L[0])
        elif len(P) == 1 and len(C) == 1:
            self._add("on_circle", P[0], C[0])
        else:
            self.say("점 2개, 또는 점 1개 + 선/원 1개를 고르세요")

    def c_each_line(self, kind):
        L = self.picked("l")
        if not L:
            self.say("선을 고르세요"); return
        for li in L:
            if not self._add(kind, li):
                break

    def c_two(self, kind, need):
        ids = self.picked(need[0])
        if len(ids) != 2:
            self.say(("선" if need[0] == "l" else "원") + " 2개를 고르세요"); return
        self._add(kind, ids[0], ids[1])

    def c_equal(self):
        L, C = self.picked("l"), self.picked("c")
        if len(L) >= 2:
            for li in L[1:]:
                if not self._add("equal", L[0], li):
                    break
        elif len(C) >= 2:
            for ci in C[1:]:
                if not self._add("equal_radius", C[0], ci):
                    break
        else:
            self.say("선 2개 이상, 또는 원 2개 이상을 고르세요")

    def c_tangent(self):
        L, C = self.picked("l"), self.picked("c")
        if len(L) == 1 and len(C) == 1:
            self._add("tangent", L[0], C[0])
        else:
            self.say("선 1개 + 원 1개를 고르세요")

    def c_midpoint(self):
        P, L = self.picked("p"), self.picked("l")
        if len(P) == 1 and len(L) == 1:
            self._add("midpoint", P[0], L[0])
        else:
            self.say("점 1개 + 선 1개를 고르세요")

    def c_symmetric(self):
        P, L = self.picked("p"), self.picked("l")
        if len(P) == 2 and len(L) == 1:
            self._add("symmetric", P[0], P[1], L[0])
        else:
            self.say("점 2개 + 축이 될 선 1개를 고르세요")

    def c_fix(self):
        P = self.picked("p")
        if not P:
            self.say("점을 고르세요"); return
        self.checkpoint()
        for p in P:
            if p in self.sk.fixed:
                self.sk.fixed.discard(p)
            else:
                self.sk.fixed.add(p)
        self.after_change()

    def _ask(self, title, cur):
        hint = "숫자, 또는 =식 (예: =screw_d/2 + 1)" if self.env else "숫자"
        t, ok = QInputDialog.getText(self, title, hint, text=f"{cur:g}")
        if not ok or not t.strip():
            return None, None
        t = t.strip()
        try:
            v = self._eval(t)
        except Exception as e:
            QMessageBox.warning(self, "휴티아", f"값을 읽지 못했습니다: {e}"); return None, None
        return v, (t if t.startswith("=") else None)

    def c_dimension(self):
        """고른 것에 맞는 치수: 선 1 → 길이 · 점 2 → 거리 · 원 1 → 지름(호는 반지름) · 선 2 → 각도 · 점 1 → X·Y 위치."""
        P, L, C = self.picked("p"), self.picked("l"), self.picked("c")
        sk = self.sk
        if len(L) == 1 and not P and not C:
            a, b = sk.lines[L[0]]; cur = math.dist(sk.pts[a], sk.pts[b])
            v, ex = self._ask("길이", cur)
            if v is not None:
                self._add("length", L[0], v, expr=ex)
        elif len(P) == 2 and not L and not C:
            cur = math.dist(sk.pts[P[0]], sk.pts[P[1]])
            v, ex = self._ask("두 점 거리", cur)
            if v is not None:
                self._add("distance", P[0], P[1], v, expr=ex)
        elif len(C) == 1 and not P and not L:
            is_arc = any(a[0] == C[0] for a in sk.arcs)
            cur = sk.circles[C[0]][1] * (1 if is_arc else 2)
            v, ex = self._ask("반지름" if is_arc else "지름", cur)
            if v is not None:
                self._add("radius" if is_arc else "diameter", C[0], v, expr=ex)
        elif len(L) == 2 and not P and not C:
            (a, b), (p, q) = sk.lines[L[0]], sk.lines[L[1]]
            u = (sk.pts[b][0] - sk.pts[a][0], sk.pts[b][1] - sk.pts[a][1]); w = (sk.pts[q][0] - sk.pts[p][0], sk.pts[q][1] - sk.pts[p][1])
            cur = math.degrees(math.atan2(u[0] * w[1] - u[1] * w[0], u[0] * w[0] + u[1] * w[1]))
            v, ex = self._ask("각도(도)", cur)
            if v is not None:
                self._add("angle", L[0], L[1], v, expr=ex)
        elif len(P) == 1 and not L and not C:
            x, y = sk.pts[P[0]]
            v, ex = self._ask("X 위치", x)
            if v is not None and self._add("x", P[0], v, expr=ex):
                v, ex = self._ask("Y 위치", y)
                if v is not None:
                    self._add("y", P[0], v, expr=ex)
        else:
            self.say("치수: 선 1 · 점 2 · 원 1 · 선 2 · 점 1 중 하나를 고르세요")

    def edit_value(self, item):
        i = item.data(Qt.UserRole)
        if i is None:
            return
        c = self.sk.cons[i]
        if c[0] not in VALUE_CONS:
            return
        v, ex = self._ask(NAMES.get(c[0], c[0]), c[-1])
        if v is None:
            return
        self.checkpoint()
        self.sk.cons[i] = tuple(c[:-1]) + (v,); self.exprs[i] = ex
        ok, err = self.sk.solve()
        if not ok:
            self.undo(); self.say("그 값으로는 다른 구속과 맞지 않아 되돌렸습니다"); return
        self.refresh()

    def _names(self):
        """이름 목록을 구속 수에 맞춘다(새 구속은 이름 없음)."""
        n = len(self.sk.cons)
        self.names = (list(self.names) + [None] * n)[:n]
        return self.names

    def names_at(self, i):
        nm = self._names()
        return nm[i] if i < len(nm) else None

    def set_name(self, i, name):
        """구속 i 에 이름(「바깥 지름」). 빈 이름이면 지운다. 값 구속만. 잘못되면 ValueError."""
        if self.sk.cons[i][0] not in VALUE_CONS:
            raise ValueError("이름은 치수(값이 있는 구속)에만 달 수 있습니다")
        others = [n for j, n in enumerate(self._names()) if n and j != i]
        n = check_name(name, others)
        self.checkpoint(); self._names()[i] = n
        self.refresh()
        return n

    def name_constraint(self):
        """오른쪽 목록에서 고른 치수에 이름을 단다 — 휴티아 말 명령(「드럼 단면 바깥 지름 120으로」)이 이 이름으로 찾는다."""
        its = [it for it in self.cons_list.selectedItems() if it.data(Qt.UserRole) is not None]
        if len(its) != 1:
            self.say("오른쪽 목록에서 이름 붙일 치수 하나를 고르세요"); return
        i = its[0].data(Qt.UserRole)
        if self.sk.cons[i][0] not in VALUE_CONS:
            self.say("이름은 길이 · 지름 · 각도 같은 치수에만 달 수 있습니다"); return
        t, ok = QInputDialog.getText(self, "치수 이름", "예: 바깥 지름 · 벽 높이 (비우면 이름 지우기)", text=self.names_at(i) or "")
        if not ok:
            return
        try:
            n = self.set_name(i, t)
        except ValueError as e:
            QMessageBox.warning(self, "휴티아", str(e)); return
        self.say(f"이름 「{n}」 을 달았습니다 — 말 명령 주소: 부품/스케치.{n}" if n else "이름을 지웠습니다")

    def delete_constraint(self):
        rows = sorted({it.data(Qt.UserRole) for it in self.cons_list.selectedItems() if it.data(Qt.UserRole) is not None}, reverse=True)
        fixed = [int(it.text().split("P")[-1]) for it in self.cons_list.selectedItems() if it.data(Qt.UserRole) is None]
        if not rows and not fixed:
            self.say("오른쪽 목록에서 지울 구속을 고르세요"); return
        self.checkpoint(); self._names()
        for i in rows:
            del self.sk.cons[i]; del self.exprs[i]; del self.names[i]
        for p in fixed:
            self.sk.fixed.discard(p)
        self.after_change()

    def delete_selected(self):
        """고른 선 · 원(호) · 점을 지우고, 그것을 쓰던 구속도 같이 지운다."""
        if not self.sel:
            if self.cons_list.selectedItems():
                self.delete_constraint()
            return
        self.checkpoint()
        self._remove(set(self.picked("l")), set(self.picked("c")), set(self.picked("p")), set(self.picked("s")))
        self.say("지웠습니다")

    def _remove(self, dl, dc, dp, ds, loose=()):
        """선 dl · 원 dc · 점 dp · 스플라인 ds 를 빼고 번호를 다시 매긴다. 아무도 안 쓰게 된 점(과 loose 중 안 쓰는 점)도 뺀다."""
        sk = self.sk
        if loose:   # 잘려 나간 끝점을 다른 선 위에 묶어 두던 구속은 같이 뺀다
            keep = [(c, ex, nm) for c, ex, nm in zip(sk.cons, self.exprs, self._names()) if not (c[0] in ("on_line", "on_circle", "coincident") and c[1] in loose)]
            sk.cons = [c for c, _, _ in keep]; self.exprs = [ex for _, ex, _ in keep]; self.names = [nm for _, _, nm in keep]
        for i, (c, a, b) in enumerate(sk.arcs):   # 호의 끝점이나 원을 지우면 호째로
            if c in dc or a in dp or b in dp:
                dc.add(c)
        for i, (a, b) in enumerate(sk.lines):     # 끝점을 지우면 선째로
            if a in dp or b in dp:
                dl.add(i)
        for i, (c, r) in enumerate(sk.circles):
            if c in dp:
                dc.add(i)
        lines = [l for i, l in enumerate(sk.lines) if i not in dl]
        circles = [c for i, c in enumerate(sk.circles) if i not in dc]
        lmap = {o: n for n, o in enumerate(i for i in range(len(sk.lines)) if i not in dl)}
        cmap = {o: n for n, o in enumerate(i for i in range(len(sk.circles)) if i not in dc)}
        arcs = [[cmap[c], a, b] for c, a, b in sk.arcs if c not in dc]
        splines = [q for i, q in enumerate(sk.splines) if i not in ds and not (set(q) & dp)]
        used = {p for l in lines for p in l} | {c[0] for c in circles} | {p for a in arcs for p in a[1:]} | {p for q in splines for p in q}
        cons_pts = set()
        keep_cons = []; self._names()
        for i, c in enumerate(sk.cons):
            sch = SCHEMA.get(c[0], "")
            gone = any((t == "l" and a in dl) or (t == "c" and a in dc) or (t == "p" and a in dp) for t, a in zip(sch, c[1:]))
            if not gone:
                keep_cons.append((c, self.exprs[i], self.names[i]))
                cons_pts |= {a for t, a in zip(sch, c[1:]) if t == "p"}
        # 지운 도형이 쓰던 점 중 이제 아무도 안 쓰는 점은 같이 지운다
        old_used = {p for l in sk.lines for p in l} | {c[0] for c in sk.circles} | {p for a in sk.arcs for p in a[1:]} | {p for q in sk.splines for p in q}
        drop = dp | {p for p in old_used | set(loose) if p not in used and p not in cons_pts}
        pmap = {o: n for n, o in enumerate(i for i in range(len(sk.pts)) if i not in drop)}
        new = Sketch()
        new.pts = [p for i, p in enumerate(sk.pts) if i not in drop]
        new.lines = [(pmap[a], pmap[b]) for a, b in lines]
        new.circles = [[pmap[c], r] for c, r in circles]
        new.arcs = [[c, pmap[a], pmap[b]] for c, a, b in arcs]
        new.splines = [[pmap[p] for p in q] for q in splines]
        new.fixed = {pmap[p] for p in sk.fixed if p in pmap}
        new.axes = [lmap[i] for i in getattr(sk, "axes", []) if i in lmap]   # 축선 번호도 당겨 맞춘다
        self.exprs = []; self.names = []
        for c, ex, nm in keep_cons:
            sch = SCHEMA.get(c[0], "")
            args = []
            ok = True
            for t, a in zip(sch, c[1:]):
                m = {"p": pmap, "l": lmap, "c": cmap}.get(t)
                if m is None:
                    args.append(a)
                elif a in m:
                    args.append(m[a])
                else:
                    ok = False
            if ok:
                new.cons.append((c[0],) + tuple(args)); self.exprs.append(ex); self.names.append(nm)
        self.sk = new; self.sel = []
        self.after_change()

    # ── 스플라인 · 오프셋 · 자르기 · 늘이기 ──
    def finish_spline(self):
        cv = self.canvas; ch = cv.chain; cv.chain = []
        if len(ch) >= 2:
            self.sk.splines.append(list(ch)); self.after_change()
            self.say("닫힌 곡선이 됐습니다" if ch[0] == ch[-1] else f"곡선을 넣었습니다(점 {len(ch)}개) — 점을 끌어 모양을 고치세요")
        elif ch:
            self.undo(); self.say("점이 2개 이상이어야 곡선이 됩니다")
        cv.update()

    def _attach(self, p, ref):
        """자르기 · 늘이기로 생긴 끝점을 만난 선 · 원 위에 묶어 둔다(구속)."""
        if ref and ref[0] == "l":
            self.sk.add("on_line", p, ref[1]); self.exprs.append(None)
        elif ref and ref[0] == "c":
            self.sk.add("on_circle", p, ref[1]); self.exprs.append(None)

    def _drop_cons(self, ref, kinds):
        """ref(("l", i) 따위)를 쓰는 구속 중 kinds 를 뺀다 — 길이가 바뀌어 맞지 않게 되는 것들."""
        keep = [(c, ex, nm) for c, ex, nm in zip(self.sk.cons, self.exprs, self._names())
                if not (c[0] in kinds and ref in list(zip(SCHEMA.get(c[0], ""), c[1:])))]
        self.sk.cons = [c for c, _, _ in keep]; self.exprs = [ex for _, ex, _ in keep]; self.names = [nm for _, _, nm in keep]

    def _used_by_others(self, p, me):
        sk = self.sk; n = 0
        n += sum(p in l for i, l in enumerate(sk.lines) if ("l", i) != me)
        n += sum(p in a[1:] for a in sk.arcs if ("c", a[0]) != me)
        n += sum(c == p for c, _ in sk.circles) + sum(p in q for k, q in enumerate(sk.splines) if ("s", k) != me)
        return n > 0

    def trim_at(self, h, m):
        """누른 토막을 지운다 — 양쪽으로 가장 가까이 만나는 곳까지."""
        sk = self.sk; kind, i = h
        prims = _prims(sk, h)
        if kind == "s":
            self._trim_spline(i, m, prims); return
        if kind == "l":
            a, b = sk.lines[i]; A, B = sk.pts[a], sk.pts[b]
            tc = _proj_t(A, B, m)
            hits = [x for x in _line_hits(A, B, prims) if 1e-6 < x[0] < 1 - 1e-6]
            lo = max((x for x in hits if x[0] < tc), key=lambda x: x[0], default=None)
            hi = min((x for x in hits if x[0] > tc), key=lambda x: x[0], default=None)
            if not lo and not hi:
                self.sel = [h]; self.delete_selected(); self.say("만나는 선이 없어 통째로 지웠습니다"); return
            self.checkpoint()
            P = lambda t: (A[0] + (B[0] - A[0]) * t, A[1] + (B[1] - A[1]) * t)
            self._drop_cons(h, {"length", "equal", "midpoint"})
            loose = ()
            if lo and hi:   # 가운데 토막 → 두 선으로 나눔(한 줄 위에 있게 묶음)
                p1, p2 = sk.point(*P(lo[0])), sk.point(*P(hi[0]))
                sk.lines[i] = (a, p1); sk.line_pts(p2, b)
                self._attach(p1, lo[1]); self._attach(p2, hi[1])
                for p in (p2, b):
                    sk.add("on_line", p, i); self.exprs.append(None)
            elif hi:
                p = sk.point(*P(hi[0])); sk.lines[i] = (p, b); self._attach(p, hi[1]); loose = (a,)
            else:
                p = sk.point(*P(lo[0])); sk.lines[i] = (a, p); self._attach(p, lo[1]); loose = (b,)
            self._remove(set(), set(), set(), set(), loose); self.say("잘랐습니다"); return
        # 원 · 호
        c, r = sk.circles[i]; C = sk.pts[c]
        thc = math.atan2(m[1] - C[1], m[0] - C[0])
        ai = next((k for k, a in enumerate(sk.arcs) if a[0] == i), None)
        hits = _circle_hits(C, r, prims)
        P = lambda th: (C[0] + r * math.cos(th), C[1] + r * math.sin(th))
        if ai is None:
            uniq = []
            for th, ref in sorted(hits, key=lambda x: x[0] % TAU):
                if all(abs((th - u) % TAU) > 1e-7 and abs((u - th) % TAU) > 1e-7 for u, _ in uniq):
                    uniq.append((th, ref))
            if len(uniq) < 2:
                self.sel = [h]; self.delete_selected(); self.say("두 곳 이상 만나지 않아 원을 통째로 지웠습니다"); return
            self.checkpoint()
            hi = min(uniq, key=lambda x: (x[0] - thc) % TAU)   # 누른 곳에서 반시계로 처음 만나는 곳
            lo = max(uniq, key=lambda x: (x[0] - thc) % TAU)   # 시계로 처음 만나는 곳
            ps, pe = sk.point(*P(hi[0])), sk.point(*P(lo[0]))
            sk.arcs.append([i, ps, pe]); self._attach(ps, hi[1]); self._attach(pe, lo[1])
            self.after_change(); self.say("원을 잘라 호가 됐습니다"); return
        _, a, b = sk.arcs[ai]; a0, span = _arc_span(sk, sk.arcs[ai])
        uc = (thc - a0) % TAU
        us = [((th - a0) % TAU, ref) for th, ref in hits]
        us = [x for x in us if 1e-6 < x[0] < span - 1e-6]
        lo = max((x for x in us if x[0] < uc), key=lambda x: x[0], default=None)
        hi = min((x for x in us if x[0] > uc), key=lambda x: x[0], default=None)
        if not lo and not hi:
            self.sel = [h]; self.delete_selected(); self.say("만나는 선이 없어 호를 통째로 지웠습니다"); return
        self.checkpoint()
        loose = ()
        if lo and hi:   # 가운데 토막 → 같은 중심 · 같은 반지름 호 둘
            p1, p2 = sk.point(*P(a0 + lo[0])), sk.point(*P(a0 + hi[0]))
            sk.arcs[ai] = [i, a, p1]
            sk.circles.append([c, r]); nk = len(sk.circles) - 1
            sk.arcs.append([nk, p2, b]); sk.add("equal_radius", i, nk); self.exprs.append(None)
            self._attach(p1, lo[1]); self._attach(p2, hi[1])
        elif hi:
            p = sk.point(*P(a0 + hi[0])); sk.arcs[ai] = [i, p, b]; self._attach(p, hi[1]); loose = (a,)
        else:
            p = sk.point(*P(a0 + lo[0])); sk.arcs[ai] = [i, a, p]; self._attach(p, lo[1]); loose = (b,)
        self._remove(set(), set(), set(), set(), loose); self.say("잘랐습니다")

    def _trim_spline(self, i, m, prims, n=16):
        """스플라인 자르기. 곡선 위 자리 u = 지나는 점 번호 + 사이 비율(0~점 수-1). 잘린 끝에는 그 자리 점을 새로 두고,
        남는 쪽 지나는 점은 그대로 쓴다(잘린 끝 가까이 모양이 아주 조금 달라질 수 있다)."""
        sk = self.sk; q = sk.splines[i]; closed = len(q) > 2 and q[0] == q[-1]
        sm = sk.spline_samples(i, n); nsp = len(q) - 1   # 구간 수
        hits, best = [], None
        for s in range(len(sm) - 1):
            A, B = sm[s], sm[s + 1]
            for t, ref in _line_hits(A, B, prims):
                if -1e-9 <= t <= 1 + 1e-9:
                    hits.append(((s + t) / n, ref, (A[0] + (B[0] - A[0]) * t, A[1] + (B[1] - A[1]) * t)))
            d = _seg_dist(QPointF(*m), QPointF(*A), QPointF(*B))
            if best is None or d < best[0]:
                best = (d, (s + max(0.0, min(1.0, _proj_t(A, B, m)))) / n)
        uc = best[1]
        if closed:
            uniq = []
            for x in sorted(((u % nsp, ref, pt) for u, ref, pt in hits), key=lambda x: x[0]):
                if all(min((x[0] - y[0]) % nsp, (y[0] - x[0]) % nsp) > 1e-6 for y in uniq):
                    uniq.append(x)
            if len(uniq) < 2:
                self.sel = [("s", i)]; self.delete_selected(); self.say("두 곳 이상 만나지 않아 곡선을 통째로 지웠습니다"); return
            self.checkpoint()
            hi = min(uniq, key=lambda x: (x[0] - uc) % nsp); lo = max(uniq, key=lambda x: (x[0] - uc) % nsp)
            span = (lo[0] - hi[0]) % nsp   # hi 에서 앞으로 돌아 lo 까지가 남는다
            mid = sorted((k for k in range(nsp) if 1e-6 < (k - hi[0]) % nsp < span - 1e-6), key=lambda k: (k - hi[0]) % nsp)
            ph, pl = sk.point(*hi[2]), sk.point(*lo[2])
            kept = [q[k] for k in mid]
            loose = set(q) - set(kept)
            sk.splines[i] = [ph] + kept + [pl]
            self._attach(ph, hi[1]); self._attach(pl, lo[1])
            self._remove(set(), set(), set(), set(), loose); self.say("닫힌 곡선을 잘라 열린 곡선이 됐습니다"); return
        hits = sorted((x for x in hits if 1e-6 < x[0] < nsp - 1e-6), key=lambda x: x[0])
        lo = max((x for x in hits if x[0] < uc), key=lambda x: x[0], default=None)
        hi = min((x for x in hits if x[0] > uc), key=lambda x: x[0], default=None)
        if not lo and not hi:
            self.sel = [("s", i)]; self.delete_selected(); self.say("만나는 선이 없어 곡선을 통째로 지웠습니다"); return
        self.checkpoint()
        loose = set()
        before = lambda u: [q[k] for k in range(len(q)) if k < u - 1e-6]
        after = lambda u: [q[k] for k in range(len(q)) if k > u + 1e-6]
        if lo and hi:
            p1, p2 = sk.point(*lo[2]), sk.point(*hi[2])
            loose = set(q) - set(before(lo[0])) - set(after(hi[0]))
            sk.splines[i] = before(lo[0]) + [p1]; sk.splines.append([p2] + after(hi[0]))
            self._attach(p1, lo[1]); self._attach(p2, hi[1])
        elif hi:
            p = sk.point(*hi[2]); loose = set(before(hi[0])); sk.splines[i] = [p] + after(hi[0]); self._attach(p, hi[1])
        else:
            p = sk.point(*lo[2]); loose = set(after(lo[0])); sk.splines[i] = before(lo[0]) + [p]; self._attach(p, lo[1])
        self._remove(set(), set(), set(), set(), loose); self.say("곡선을 잘랐습니다")

    def extend_at(self, h, m):
        """누른 쪽 끝을 처음 만나는 선 · 원까지 늘인다. 다른 선에 이어진 끝은 그대로 둔다."""
        sk = self.sk; kind, i = h
        prims = _prims(sk, h)
        if kind == "l":
            a, b = sk.lines[i]; A, B = sk.pts[a], sk.pts[b]
            at_b = math.dist(m, B) < math.dist(m, A); end = b if at_b else a
            if self._used_by_others(end, h):
                self.say("다른 선에 이어진 끝은 늘이지 않습니다"); return
            hits = _line_hits(A, B, prims)
            best = (min((x for x in hits if x[0] > 1 + 1e-6), key=lambda x: x[0], default=None) if at_b
                    else max((x for x in hits if x[0] < -1e-6), key=lambda x: x[0], default=None))
            if not best:
                self.say("그 쪽으로 만나는 선이 없습니다"); return
            self.checkpoint()
            t = best[0]; sk.pts[end] = [A[0] + (B[0] - A[0]) * t, A[1] + (B[1] - A[1]) * t]
            self._drop_cons(h, {"length", "equal", "midpoint"})
        elif kind == "c":
            ai = next((k for k, x in enumerate(sk.arcs) if x[0] == i), None)
            if ai is None:
                self.say("원은 늘일 끝이 없습니다 — 호나 선을 누르세요"); return
            _, a, b = sk.arcs[ai]; c, r = sk.circles[i]; C = sk.pts[c]
            a0, span = _arc_span(sk, sk.arcs[ai])
            at_b = math.dist(m, sk.pts[b]) < math.dist(m, sk.pts[a]); end = b if at_b else a
            if self._used_by_others(end, h):
                self.say("다른 선에 이어진 끝은 늘이지 않습니다"); return
            ref_a = a0 + span if at_b else a0
            gaps = [((th - ref_a) % TAU if at_b else (ref_a - th) % TAU, ref) for th, ref in _circle_hits(C, r, prims)]
            gaps = [x for x in gaps if 1e-6 < x[0] < TAU - span - 1e-6]
            if not gaps:
                self.say("그 쪽으로 만나는 선이 없습니다"); return
            self.checkpoint()
            best = min(gaps, key=lambda x: x[0]); th = ref_a + best[0] if at_b else ref_a - best[0]
            sk.pts[end] = [C[0] + r * math.cos(th), C[1] + r * math.sin(th)]
        else:   # 스플라인: 끝의 방향으로 쭉 가다 처음 만나는 곳에 지나는 점을 하나 더한다
            q = sk.splines[i]
            if len(q) > 2 and q[0] == q[-1]:
                self.say("닫힌 곡선은 늘일 끝이 없습니다"); return
            sm = sk.spline_samples(i)
            at_b = math.dist(m, sm[-1]) < math.dist(m, sm[0])
            end = q[-1] if at_b else q[0]
            if self._used_by_others(end, h):
                self.say("다른 선에 이어진 끝은 늘이지 않습니다"); return
            A, B = (sm[-2], sm[-1]) if at_b else (sm[1], sm[0])
            best = min((x for x in _line_hits(A, B, prims) if x[0] > 1 + 1e-6), key=lambda x: x[0], default=None)
            if not best:
                self.say("그 쪽으로 만나는 선이 없습니다"); return
            self.checkpoint()
            t = best[0]; np_ = sk.point(A[0] + (B[0] - A[0]) * t, A[1] + (B[1] - A[1]) * t)
            if at_b:
                q.append(np_)
            else:
                q.insert(0, np_)
            end = np_
        self._attach(end, best[1]); self.sel = []
        self.after_change(); self.say("늘였습니다")

    def offset_selected(self):
        """고른 선(이어진 것은 모서리를 맞춰 한 줄로) · 원 · 호 · 스플라인을 같은 거리만큼 옮긴 사본을 만든다.
        + 는 닫힌 모양의 바깥(열린 선은 그리는 방향의 왼쪽), - 는 안쪽. 선은 평행 + 「선 사이 거리」, 원은 「반지름 차」 구속이 걸려 값을 고치면 따라온다."""
        L, C, S = self.picked("l"), self.picked("c"), self.picked("s")
        if not (L or C or S):
            self.say("오프셋할 선 · 원 · 호 · 스플라인을 고르세요"); return
        d, ex = self._ask("오프셋 거리 (+ 바깥/왼쪽, - 안쪽)", 5.0)
        if d is None or abs(d) < 1e-9:
            return
        self.checkpoint()
        sk = self.sk; made = 0
        for verts, segs in _chains(sk, L):
            closed = len(segs) >= 3 and verts[0] == verts[-1]
            V = [sk.pts[v] for v in verts]
            sgn = -1.0 if (closed and _area(V[:-1]) > 0) else 1.0
            N = []
            for k in range(len(segs)):
                ux, uy = V[k + 1][0] - V[k][0], V[k + 1][1] - V[k][1]; n = math.hypot(ux, uy) or 1
                N.append((-uy / n * sgn * d, ux / n * sgn * d))
            newp = []
            for j in range(len(V) - (1 if closed else 0)):
                prev = (j - 1) % len(segs) if closed or j > 0 else None
                nxt = j if j < len(segs) else None
                newp.append(sk.point(*_offset_vertex(V[j], V, j, N, prev, nxt, len(segs))))
            if closed:
                newp.append(newp[0])
            for k, li in enumerate(segs):
                nl = sk.line_pts(newp[k], newp[k + 1])
                sk.add("parallel", li, nl); self.exprs.append(None)
                sk.add("line_dist", li, nl, abs(d)); self.exprs.append(ex if d > 0 else None)
                made += 1
        arcs = {a[0]: a for a in sk.arcs}
        for ci in C:
            c, r = sk.circles[ci]
            if r + d <= 1e-6:
                continue
            sk.circles.append([c, r + d]); nk = len(sk.circles) - 1
            sk.add("radius_offset", ci, nk, d); self.exprs.append(ex)
            if ci in arcs:
                _, a, b = arcs[ci]; cx, cy = sk.pts[c]
                ends = []
                for p in (a, b):
                    t = math.atan2(sk.pts[p][1] - cy, sk.pts[p][0] - cx)
                    ends.append(sk.point(cx + (r + d) * math.cos(t), cy + (r + d) * math.sin(t)))
                sk.arcs.append([nk, ends[0], ends[1]])
            made += 1
        for si in S:
            q = sk.splines[si]; closed = len(q) > 2 and q[0] == q[-1]
            V = [sk.pts[p] for p in (q[:-1] if closed else q)]
            sgn = -1.0 if (closed and _area(V) > 0) else 1.0
            nq = []
            for j, p in enumerate(V):
                pa = V[(j - 1) % len(V)] if closed or j > 0 else p
                pb = V[(j + 1) % len(V)] if closed or j < len(V) - 1 else p
                ux, uy = pb[0] - pa[0], pb[1] - pa[1]; n = math.hypot(ux, uy) or 1
                nq.append(sk.point(p[0] - uy / n * sgn * d, p[1] + ux / n * sgn * d))
            sk.splines.append(nq + ([nq[0]] if closed else [])); made += 1
        if not made:
            self.undo_stack.pop(); self.say("그 거리로는 만들 수 없습니다(반지름이 0 이하)"); return
        self.sel = []; self.after_change(); self.say(f"오프셋 {made}개를 만들었습니다")

    # ── 미러 · 패턴 ──
    def _copy_ents(self, lines):
        """고른 선 번호들 + 고른 원(호면 호로) → Sketch.mirror/pattern 이 받는 [(종류, 번호)…]."""
        arc_of = {a[0]: k for k, a in enumerate(self.sk.arcs)}
        out = [("l", i) for i in lines]
        for ci in self.picked("c"):
            out.append(("a", arc_of[ci]) if ci in arc_of else ("c", ci))
        return out

    def _after_copy(self, n0, made, what):
        self.exprs.extend([None] * (len(self.sk.cons) - n0))   # 새 구속(대칭 · 옮김 · 돌림 · 같은 반지름)은 식 없음
        self.sel = []; self.after_change(); self.say(f"{what} {made}개를 만들었습니다 — 원본을 고치면 따라 바뀝니다")

    def mirror_selected(self):
        """고른 것들을 마지막에 고른 선(대칭 축)에 대해 복사. 축 위의 점은 같이 써서 윤곽이 이어진다."""
        L = self.picked("l")
        if not L:
            self.say("복사할 것과 대칭 축 선(마지막에)을 고르세요"); return
        axis = L[-1]; ents = self._copy_ents(L[:-1])
        if not ents:
            self.say("대칭 축 말고 복사할 선 · 원 · 호도 고르세요"); return
        self.checkpoint(); n0 = len(self.sk.cons)
        try:
            out = self.sk.mirror(ents, axis)
        except ValueError as e:
            self.undo_stack.pop(); self.say(str(e)); return
        self._after_copy(n0, len(out), "미러")

    def pattern_linear_selected(self):
        ents = self._copy_ents(self.picked("l"))
        if not ents:
            self.say("패턴할 선 · 원 · 호를 고르세요"); return
        n, _ = self._ask("개수(원본 포함)", 3)
        if n is None:
            return
        dx, _ = self._ask("가로 간격 (mm)", 20.0)
        if dx is None:
            return
        dy, _ = self._ask("세로 간격 (mm)", 0.0)
        if dy is None:
            return
        self.checkpoint(); n0 = len(self.sk.cons)
        try:
            out = self.sk.pattern_linear(ents, dx, dy, int(round(n)))
        except ValueError as e:
            self.undo_stack.pop(); self.say(str(e)); return
        self._after_copy(n0, sum(len(o) for o in out), "직선 패턴")

    def pattern_circular_selected(self):
        P = self.picked("p")
        ents = self._copy_ents(self.picked("l"))
        if not ents or not P:
            self.say("패턴할 선 · 원 · 호와 중심 점(하나)을 고르세요"); return
        n, _ = self._ask("개수(원본 포함)", 6)
        if n is None:
            return
        tot, _ = self._ask("전체 각도 (°, 360 = 한 바퀴 고르게)", 360.0)
        if tot is None:
            return
        self.checkpoint(); n0 = len(self.sk.cons)
        try:
            out = self.sk.pattern_circular(ents, P[-1], int(round(n)), tot)
        except ValueError as e:
            self.undo_stack.pop(); self.say(str(e)); return
        self._after_copy(n0, sum(len(o) for o in out), "원형 패턴")

    # ── 결과 ──
    def toggle_axis(self):
        """고른 선을 축선 ↔ 보통 선(김춘배 hutia_sketch_axis). 고른 선이 없으면 마지막 선."""
        import hutia_sketch_axis as X
        ls = [i for k, i in self.sel if k == "l"]
        if not ls:
            if not self.sk.lines:
                self.say("선을 먼저 그리세요 — 그린 선을 고르고 「축선」을 누르면 축선이 됩니다"); return
            ls = [len(self.sk.lines) - 1]
        self.checkpoint()
        cur = set(X.axes_of(self.sk))
        for i in ls:
            X.set_axis(self.sk, i, i not in cur)
        self.refresh(); self.canvas.update()
        n = len(X.axes_of(self.sk))
        self.say(f"축선 {n}개 — 회전 · 그루브가 첫 축선을 씁니다(axis:1 은 둘째)" if n else "축선 없음 — 회전은 예전 세로축")

    def result_dict(self):
        d = self.sk.to_dict()
        for i, ex in enumerate(self.exprs):
            if ex:
                d["cons"][i][-1] = ex
        if any(self._names()):
            d["names"] = list(self.names)
        d.update(copy.deepcopy(self.keep))
        return d


# ── 작은 도구 ──
def _btn(text, checkable=False):
    b = QToolButton(); b.setText(text); b.setCheckable(checkable)
    b.setToolButtonStyle(Qt.ToolButtonTextOnly); b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    return b


def _head(text):
    l = QLabel(text); l.setStyleSheet("color:#26346a;font-weight:bold;margin-top:6px")
    return l


def _dist(a, b):
    return math.hypot(a.x() - b.x(), a.y() - b.y())


def _seg_dist(p, a, b):
    ax, ay, bx, by = a.x(), a.y(), b.x(), b.y()
    dx, dy = bx - ax, by - ay; L2 = dx * dx + dy * dy
    t = 0 if L2 == 0 else max(0, min(1, ((p.x() - ax) * dx + (p.y() - ay) * dy) / L2))
    return math.hypot(p.x() - (ax + t * dx), p.y() - (ay + t * dy))


def _mid(a, b):
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)


# ── 자르기 · 늘이기 · 오프셋 계산(mm 좌표) ──
def _arc_span(sk, arc):
    """호 → (시작 각, 반시계로 벌어진 각). 라디안."""
    c, a, b = arc; C = sk.pts[sk.circles[c][0]]
    a0 = math.atan2(sk.pts[a][1] - C[1], sk.pts[a][0] - C[0]); a1 = math.atan2(sk.pts[b][1] - C[1], sk.pts[b][0] - C[0])
    return a0, ((a1 - a0) % TAU) or TAU


def _in_span(th, a0, span, eps=1e-9):
    return (th - a0) % TAU <= span + eps or (th - a0) % TAU >= TAU - eps


def _prims(sk, skip):
    """skip 을 뺀 나머지 도형 → 자를 때 쓰는 조각: ("seg", A, B, 출처) · ("circ", 중심, r, 시작 각, 벌어진 각, 출처). 스플라인은 잘게 나눈 seg(출처 None)."""
    out = []
    for j, (a, b) in enumerate(sk.lines):
        if ("l", j) != skip:
            out.append(("seg", sk.pts[a], sk.pts[b], ("l", j)))
    spans = {x[0]: _arc_span(sk, x) for x in sk.arcs}
    for k, (c, r) in enumerate(sk.circles):
        if ("c", k) != skip:
            a0, span = spans.get(k, (0.0, TAU))
            out.append(("circ", sk.pts[c], r, a0, span, ("c", k)))
    for s in range(len(sk.splines)):
        if ("s", s) != skip:
            sm = sk.spline_samples(s)
            out += [("seg", sm[k], sm[k + 1], None) for k in range(len(sm) - 1)]
    return out


def _proj_t(A, B, m):
    dx, dy = B[0] - A[0], B[1] - A[1]; L2 = dx * dx + dy * dy or 1
    return ((m[0] - A[0]) * dx + (m[1] - A[1]) * dy) / L2


def _cross(u, v):
    return u[0] * v[1] - u[1] * v[0]


def _line_hits(A, B, prims):
    """직선 A→B(끝없이) 와 조각들이 만나는 곳 → [(t, 출처)], 점 = A + t(B-A). 조각 쪽은 그 길이 · 호 범위 안만."""
    d = (B[0] - A[0], B[1] - A[1]); out = []
    for pr in prims:
        if pr[0] == "seg":
            _, C, D, ref = pr; e = (D[0] - C[0], D[1] - C[1]); den = _cross(d, e)
            if abs(den) < 1e-12:
                continue
            w = (C[0] - A[0], C[1] - A[1]); t = _cross(w, e) / den; s = _cross(w, d) / den
            if -1e-9 <= s <= 1 + 1e-9:
                out.append((t, ref))
        else:
            _, C, r, a0, span, ref = pr; f = (A[0] - C[0], A[1] - C[1])
            qa = d[0] ** 2 + d[1] ** 2; qb = 2 * (f[0] * d[0] + f[1] * d[1]); qc = f[0] ** 2 + f[1] ** 2 - r * r
            disc = qb * qb - 4 * qa * qc
            if qa < 1e-18 or disc < 0:
                continue
            for t in {(-qb - math.sqrt(disc)) / (2 * qa), (-qb + math.sqrt(disc)) / (2 * qa)}:
                x, y = A[0] + d[0] * t, A[1] + d[1] * t
                if _in_span(math.atan2(y - C[1], x - C[0]), a0, span):
                    out.append((t, ref))
    return out


def _circle_hits(C, r, prims):
    """원(중심 C, 반지름 r) 과 조각들이 만나는 곳 → [(각, 출처)]."""
    out = []
    ang = lambda x, y: math.atan2(y - C[1], x - C[0])
    for pr in prims:
        if pr[0] == "seg":
            _, A, B, ref = pr
            for t, _ in _line_hits(A, B, [("circ", C, r, 0.0, TAU, None)]):
                if -1e-9 <= t <= 1 + 1e-9:
                    out.append((ang(A[0] + (B[0] - A[0]) * t, A[1] + (B[1] - A[1]) * t), ref))
        else:
            _, C2, r2, a0, span, ref = pr
            dx, dy = C2[0] - C[0], C2[1] - C[1]; dd = math.hypot(dx, dy)
            if dd < 1e-12 or dd > r + r2 + 1e-9 or dd < abs(r - r2) - 1e-9:
                continue
            a = (r * r - r2 * r2 + dd * dd) / (2 * dd); hh = math.sqrt(max(r * r - a * a, 0.0))
            bx, by = C[0] + a * dx / dd, C[1] + a * dy / dd
            for sg in ((1, -1) if hh > 1e-12 else (1,)):
                x, y = bx - sg * hh * dy / dd, by + sg * hh * dx / dd
                if _in_span(math.atan2(y - C2[1], x - C2[0]), a0, span):
                    out.append((ang(x, y), ref))
    return out


def _chains(sk, L):
    """고른 선들을 끝점으로 이어 줄로 묶는다 → [(점 번호들, 선 번호들)]. 닫히면 첫 점 = 끝 점."""
    adj = {}
    for li in L:
        for p in sk.lines[li]:
            adj.setdefault(p, []).append(li)
    deg = {p: len(v) for p, v in adj.items()}
    left, out = list(L), []
    while left:
        start = next((li for li in left if any(deg[p] == 1 for p in sk.lines[li])), left[0])
        a, b = sk.lines[start]
        verts = [b, a] if deg[b] == 1 and deg[a] != 1 else [a, b]
        segs = [start]; left.remove(start)
        while verts[-1] != verts[0] and deg[verts[-1]] == 2:
            nxt = [li for li in adj[verts[-1]] if li in left]
            if not nxt:
                break
            p, q = sk.lines[nxt[0]]; verts.append(q if p == verts[-1] else p); segs.append(nxt[0]); left.remove(nxt[0])
        out.append((verts, segs))
    return out


def _area(V):
    return sum(_cross(V[k], V[(k + 1) % len(V)]) for k in range(len(V))) / 2


def _offset_vertex(P, V, j, N, prev, nxt, nseg):
    """꼭짓점 j 의 새 자리: 앞뒤 선을 옮긴 두 직선이 만나는 곳(끝이거나 나란하면 그냥 옮김)."""
    if prev is None or nxt is None:
        k = nxt if prev is None else prev
        return (P[0] + N[k][0], P[1] + N[k][1])
    A = (V[prev][0] + N[prev][0], V[prev][1] + N[prev][1]); u = (V[prev + 1][0] - V[prev][0], V[prev + 1][1] - V[prev][1])
    B = (V[nxt][0] + N[nxt][0], V[nxt][1] + N[nxt][1]); w = (V[nxt + 1][0] - V[nxt][0], V[nxt + 1][1] - V[nxt][1])
    den = _cross(u, w)
    if abs(den) < 1e-9 * (math.hypot(*u) * math.hypot(*w) or 1):
        return (P[0] + N[nxt][0], P[1] + N[nxt][1])
    t = _cross((B[0] - A[0], B[1] - A[1]), w) / den
    return (A[0] + u[0] * t, A[1] + u[1] * t)
