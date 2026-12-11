# 휴티아 스윕 길 · 로프트 단면 고르기 화면 — 스케치를 보여 주고 쓸 선을 눌러 고른다 (주철민)
# 쓰는 법(앱):
#   d = SweepPicker(parent, sketches, params); if d.exec(): f["params"].update(d.result())
#   d = LoftPicker(parent, sketches, params);  if d.exec(): f["params"].update(d.result())
#   sketches = [(스케치 id, 이름, Sketch 또는 스케치 dict), …]  (풀린 Sketch 는 ctx["sketches"][id][0])
# 돌려주는 것(피처 params 에 그대로 넣는다):
#   스윕   {"profile": id, "profile_edges": [[종류, 번호]…], "helix": 0.0|1.0, "path": id|"", "path_edges": [[종류, 번호]…]}
#   로프트 {"sections": [id…], "section_edges": [[[종류, 번호]…] 단면마다], "ruled": 0.0|1.0}
#   종류: "l" 선 · "c" 원/호(원 번호) · "s" 스플라인.  빈 목록 = 그 스케치 전부(지금까지와 같음).
#   엔진: sk.curves(splines=True, only=edges) 로 그 선만 받아 선을 만들고 Wire.combine 하면 된다.
# 네트워크 · 파일 쓰기 없음.
import math

from PySide6.QtWidgets import (
    QDialog, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QPushButton, QListWidget, QListWidgetItem,
    QDialogButtonBox, QCheckBox, QSizePolicy, QMessageBox, QGroupBox
)
from PySide6.QtGui import QPainter, QPen, QColor
from PySide6.QtCore import Qt, QPointF, Signal

from hutia_sketch import Sketch

GREEN, GREEN_D = "#2e9b4f", "#1f6e38"
PICK_PX = 8
KIND = {"l": "선", "c": "원·호", "s": "곡선"}


def as_sketch(s):
    return s if isinstance(s, Sketch) else Sketch.from_dict(s or {}, env=_num)


def _num(e):
    try:
        return float(str(e).lstrip("="))
    except ValueError:
        return 1.0   # 식은 앱이 풀어 준 Sketch 를 넘기면 맞는 값이 된다. 여기선 모양 보기만


def is_closed(sk, refs):
    """고른 선들이 닫힌 고리 하나로 이어지는지(끝이 모두 짝이 맞음)."""
    if not refs:
        return True
    ends = [e for r in refs for e in sk.ends(tuple(r))]
    return all(sum(math.dist(e, f) < 1e-6 for f in ends) % 2 == 0 for e in ends)


def describe(sk, refs):
    if not refs:
        return "스케치 전부"
    n = {}
    for k, _ in refs:
        n[k] = n.get(k, 0) + 1
    t = " · ".join(f"{KIND[k]} {v}" for k, v in n.items())
    return t + (" (닫힘)" if is_closed(sk, refs) else " (열림)")


class SketchView(QWidget):
    """스케치 한 장을 보여 주고 선을 눌러 고른다. 누르면 이어진 선 전부, Shift 는 하나씩 넣고 빼기."""
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.sk = None; self.sel = []
        self.setMinimumSize(360, 300); self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.scale, self.off = 1.0, QPointF(0, 0)
        self.setMouseTracking(True); self.hover = None

    def set_sketch(self, sk, sel=None):
        self.sk = sk; self.sel = [tuple(r) for r in (sel or [])]; self.fit(); self.update()

    def fit(self):
        if not self.sk:
            return
        P = [q for r in self.sk.refs() for q in self.sk.samples(r)] or [(-50, -40), (50, 40)]
        xs, ys = [p[0] for p in P], [p[1] for p in P]
        w, h = max(max(xs) - min(xs), 10), max(max(ys) - min(ys), 10)
        W, H = max(self.width(), 200), max(self.height(), 200)
        self.scale = min(W / (w * 1.25), H / (h * 1.25))
        cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
        self.off = QPointF(W / 2 - cx * self.scale, H / 2 + cy * self.scale)

    def resizeEvent(self, e):
        self.fit(); super().resizeEvent(e)

    def to_s(self, x, y):
        return QPointF(self.off.x() + x * self.scale, self.off.y() - y * self.scale)

    def hit(self, sp):
        best = None
        for r in (self.sk.refs() if self.sk else []):
            S = [self.to_s(*q) for q in self.sk.samples(r)]
            d = min((_seg_dist(sp, S[k], S[k + 1]) for k in range(len(S) - 1)), default=1e9)
            if d <= PICK_PX and (best is None or d < best[0]):
                best = (d, r)
        return best[1] if best else None

    def mousePressEvent(self, e):
        r = self.hit(e.position())
        if e.button() != Qt.LeftButton:
            return
        if r is None:
            if not (e.modifiers() & Qt.ShiftModifier):
                self.sel = []
        elif e.modifiers() & Qt.ShiftModifier:
            self.sel.remove(r) if r in self.sel else self.sel.append(r)
        else:
            self.sel = self.sk.chain_of(r)
        self.update(); self.changed.emit()

    def mouseMoveEvent(self, e):
        h = self.hit(e.position())
        if h != self.hover:
            self.hover = h; self.update()

    def paintEvent(self, _):
        g = QPainter(self); g.setRenderHint(QPainter.Antialiasing)
        g.fillRect(self.rect(), QColor("#fbfdfb"))
        if not self.sk:
            g.end(); return
        whole = not self.sel
        for r in self.sk.refs():
            on = r in self.sel
            col = QColor(GREEN_D) if on else (QColor("#e8590c") if r == self.hover else QColor("#1b4f9c" if whole else "#9aa39c"))
            g.setPen(QPen(col, 3.0 if on else 1.6))
            S = [self.to_s(*q) for q in self.sk.samples(r)]
            for k in range(len(S) - 1):
                g.drawLine(S[k], S[k + 1])
        g.end()


class _Slot(QGroupBox):
    """스케치 고르기 + 미리보기 + 「전부」 단추 한 묶음."""
    def __init__(self, title, sketches, extra=None):
        super().__init__(title)
        self.sketches = sketches; self.edges = {}
        lay = QVBoxLayout(self)
        self.combo = QComboBox()
        for it in (extra or []):
            self.combo.addItem(it, None)
        for fid, name, _ in sketches:
            self.combo.addItem(name, fid)
        lay.addWidget(self.combo)
        self.view = SketchView(); lay.addWidget(self.view, 1)
        row = QHBoxLayout()
        self.info = QLabel(); self.info.setStyleSheet("color:#555"); row.addWidget(self.info, 1)
        b = QPushButton("전부 쓰기"); b.clicked.connect(self.clear); row.addWidget(b)
        lay.addLayout(row)
        self.combo.currentIndexChanged.connect(self._show)
        self.view.changed.connect(self._picked)

    def fid(self):
        return self.combo.currentData()

    def set(self, fid, edges):
        k = self.combo.findData(fid) if fid else -1
        if k >= 0:
            self.edges[fid] = [tuple(e) for e in (edges or [])]
            self.combo.setCurrentIndex(k)
        self._show()

    def sketch(self):
        fid = self.fid()
        return next((as_sketch(s) for f, _, s in self.sketches if f == fid), None)

    def _show(self):
        fid = self.fid(); sk = self.sketch()
        self.view.setEnabled(sk is not None)
        self.view.set_sketch(sk, self.edges.get(fid, []))
        self._info()

    def _picked(self):
        self.edges[self.fid()] = list(self.view.sel); self._info()

    def clear(self):
        self.view.sel = []; self.view.update(); self._picked()

    def _info(self):
        sk = self.view.sk
        if sk is None:
            self.info.setText("나선 — 피처 속성(피치 · 높이 · 반지름)으로 만듭니다"); return
        self.info.setText("쓸 것: " + describe(sk, self.view.sel) + "  · 누르면 이어진 선 전부, Shift 로 하나씩")

    def result_edges(self):
        return [list(e) for e in self.edges.get(self.fid(), [])]


class SweepPicker(QDialog):
    def __init__(self, parent, sketches, params=None):
        super().__init__(parent)
        self.setWindowTitle("스윕 — 단면과 길 고르기"); self.resize(980, 560)
        p = params or {}
        self.prof = _Slot("① 단면 (닫힌 모양)", sketches)
        self.path = _Slot("② 따라갈 길", sketches, extra=["나선(스크류 날)"])
        mid = QHBoxLayout(); mid.addWidget(self.prof, 1); mid.addWidget(self.path, 1)
        lay = QVBoxLayout(self); lay.addLayout(mid, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("확인"); bb.button(QDialogButtonBox.Cancel).setText("취소")
        bb.accepted.connect(self._ok); bb.rejected.connect(self.reject); lay.addWidget(bb)
        if sketches:
            self.prof.set(p.get("profile") or sketches[-1][0], p.get("profile_edges"))
        if p.get("helix") or not p.get("path"):
            self.path.combo.setCurrentIndex(0); self.path._show()
        else:
            self.path.set(p.get("path"), p.get("path_edges"))

    def _ok(self):
        sk = self.prof.sketch()
        if sk is None:
            QMessageBox.information(self, "휴티아", "단면 스케치를 고르세요"); return
        if not is_closed(sk, self.prof.view.sel):
            QMessageBox.information(self, "휴티아", "단면은 닫힌 모양이어야 합니다 — 고리 하나를 누르거나 「전부 쓰기」를 누르세요"); return
        if self.path.fid() and self.path.fid() == self.prof.fid() and not (self.prof.view.sel and self.path.view.sel):
            QMessageBox.information(self, "휴티아", "같은 스케치를 쓸 때는 단면과 길을 각각 눌러 골라 주세요"); return
        self.accept()

    def result(self):
        fid = self.path.fid()
        return {"profile": self.prof.fid(), "profile_edges": self.prof.result_edges(),
                "helix": 0.0 if fid else 1.0, "path": fid or "", "path_edges": self.path.result_edges() if fid else []}


class LoftPicker(QDialog):
    def __init__(self, parent, sketches, params=None):
        super().__init__(parent)
        self.setWindowTitle("로프트 — 단면 고르기"); self.resize(980, 560)
        p = params or {}
        self.sketches = sketches; self.edges = {}
        left = QVBoxLayout()
        left.addWidget(QLabel("이을 단면에 체크하고 ▲▼ 로 순서를 맞추세요"))
        self.lw = QListWidget()
        secs = list(p.get("sections") or [])
        for k, e in enumerate(p.get("section_edges") or []):
            if k < len(secs):
                self.edges[secs[k]] = [tuple(x) for x in e]
        order = secs + [f for f, _, _ in sketches if f not in secs]
        names = {f: n for f, n, _ in sketches}
        for f in order:
            if f not in names:
                continue
            it = QListWidgetItem(names[f]); it.setData(Qt.UserRole, f)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable); it.setCheckState(Qt.Checked if f in secs else Qt.Unchecked)
            self.lw.addItem(it)
        left.addWidget(self.lw, 1)
        row = QHBoxLayout()
        for t, d in (("▲ 위로", -1), ("▼ 아래로", 1)):
            b = QPushButton(t); b.clicked.connect(lambda _=False, d=d: self.move(d)); row.addWidget(b)
        left.addLayout(row)
        self.ruled = QCheckBox("단면 사이를 직선으로 잇기"); self.ruled.setChecked(bool(p.get("ruled"))); left.addWidget(self.ruled)
        lw = QWidget(); lw.setLayout(left); lw.setFixedWidth(280)
        box = QGroupBox("고른 단면에서 쓸 고리"); bl = QVBoxLayout(box)
        self.view = SketchView(); bl.addWidget(self.view, 1)
        r2 = QHBoxLayout(); self.info = QLabel(); self.info.setStyleSheet("color:#555"); r2.addWidget(self.info, 1)
        b = QPushButton("전부 쓰기"); b.clicked.connect(self.clear); r2.addWidget(b); bl.addLayout(r2)
        mid = QHBoxLayout(); mid.addWidget(lw); mid.addWidget(box, 1)
        lay = QVBoxLayout(self); lay.addLayout(mid, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("확인"); bb.button(QDialogButtonBox.Cancel).setText("취소")
        bb.accepted.connect(self._ok); bb.rejected.connect(self.reject); lay.addWidget(bb)
        self.lw.currentRowChanged.connect(self._show); self.view.changed.connect(self._picked)
        self.lw.setCurrentRow(0)

    def _fid(self):
        it = self.lw.currentItem()
        return it.data(Qt.UserRole) if it else None

    def _sk(self, fid):
        return next((as_sketch(s) for f, _, s in self.sketches if f == fid), None)

    def _show(self, *_):
        fid = self._fid(); self.view.set_sketch(self._sk(fid), self.edges.get(fid, [])); self._info()

    def _picked(self):
        fid = self._fid()
        if fid is None:
            return
        self.edges[fid] = list(self.view.sel)
        it = self.lw.currentItem()
        if it.checkState() != Qt.Checked:   # 고리를 고르면 그 단면은 쓰는 것으로
            it.setCheckState(Qt.Checked)
        self._info()

    def clear(self):
        self.view.sel = []; self.view.update(); self._picked()

    def _info(self):
        if self.view.sk is None:
            self.info.setText(""); return
        self.info.setText("쓸 것: " + describe(self.view.sk, self.view.sel) + "  · 누르면 이어진 선 전부")

    def move(self, d):
        r = self.lw.currentRow(); n = r + d
        if r < 0 or not (0 <= n < self.lw.count()):
            return
        it = self.lw.takeItem(r); self.lw.insertItem(n, it); self.lw.setCurrentRow(n)

    def checked(self):
        return [self.lw.item(k).data(Qt.UserRole) for k in range(self.lw.count()) if self.lw.item(k).checkState() == Qt.Checked]

    def _ok(self):
        secs = self.checked()
        if len(secs) < 2:
            QMessageBox.information(self, "휴티아", "단면을 2개 이상 체크하세요"); return
        bad = [f for f in secs if not is_closed(self._sk(f), self.edges.get(f, []))]
        if bad:
            QMessageBox.information(self, "휴티아", "단면은 닫힌 고리여야 합니다 — 열린 것을 고른 단면이 있습니다"); return
        self.accept()

    def result(self):
        secs = self.checked()
        return {"sections": secs, "section_edges": [[list(e) for e in self.edges.get(f, [])] for f in secs],
                "ruled": 1.0 if self.ruled.isChecked() else 0.0}


def _seg_dist(p, a, b):
    ax, ay, bx, by = a.x(), a.y(), b.x(), b.y()
    dx, dy = bx - ax, by - ay; L2 = dx * dx + dy * dy
    t = 0 if L2 == 0 else max(0, min(1, ((p.x() - ax) * dx + (p.y() - ay) * dy) / L2))
    return math.hypot(p.x() - (ax + t * dx), p.y() - (ay + t * dy))
