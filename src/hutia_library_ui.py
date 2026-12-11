# 휴티아 「부품 라이브러리」 패널 — 틀 목록 · 미리 보기 그림 · 값 칸 · [넣기] (주철민)
# 쓰는 법(앱): lib = LibraryPanel(parent, doc); lib.inserting.connect(push_undo); lib.inserted.connect(다시 만들기); 왼쪽 도크에 붙인다.
#   문서를 바꾸면 lib.set_doc(doc). 넣기는 hutia_library.insert 그대로(문서 객체는 그대로, 부품 · 파라미터만 더함).
# 미리 보기는 선 그림(HLR 투영)이라 VTK · OpenGL 없이 그린다. 네트워크 · 파일 쓰기 없음.
import threading

from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QListWidget, QLabel, QToolButton,
                               QDoubleSpinBox, QSpinBox, QScrollArea)
from PySide6.QtGui import QPixmap, QPainter, QPen, QColor
from PySide6.QtCore import Qt, Signal, QPointF

import hutia_library as L


def draw_lines(lines, w=260, h=200, color="#2b4c7e"):
    """선 목록 → 그림(가운데 맞춤 · 비율 유지)."""
    pm = QPixmap(w, h); pm.fill(QColor("#fbfcfd"))
    pts = [p for l in lines for p in l]
    if not pts:
        return pm
    x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
    y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts)
    s = min((w - 16) / max(x1 - x0, 1e-9), (h - 16) / max(y1 - y0, 1e-9))
    ox, oy = (w - (x1 - x0) * s) / 2, (h - (y1 - y0) * s) / 2
    qp = QPainter(pm); qp.setRenderHint(QPainter.Antialiasing)
    qp.setPen(QPen(QColor(color), 1.0))
    for l in lines:
        q = [QPointF(ox + (x - x0) * s, h - oy - (y - y0) * s) for x, y in l]
        for a, b in zip(q, q[1:]):
            qp.drawLine(a, b)
    qp.end()
    return pm


class LibraryPanel(QWidget):
    inserting = Signal(str)    # 넣기 바로 전(틀 이름) — 앱은 여기서 되돌리기 칸을 남긴다
    inserted = Signal(dict)    # 넣은 뒤 — L.insert 결과 {"parts", "params", "template"}. 앱은 여기서 다시 만든다
    _pv_done = Signal(int, object, object)   # (몇 번째, 선 목록, 오류) — 일꾼 스레드 → 화면 스레드

    def __init__(self, parent=None, doc=None):
        super().__init__(parent)
        self.doc = doc; self.edits = {}; self.cur = None
        self.preview_async = True   # 미리 보기(다시 만들기 + 투영, 최대 몇 초)를 따로 돌린다. 시험은 False
        self._pv_seq = 0; self._pv_done.connect(self._pv_got)
        self.list_w = QListWidget()
        for t in L.list():
            self.list_w.addItem(t["name"])
        self.list_w.currentTextChanged.connect(self.select)
        self.desc = QLabel(); self.desc.setWordWrap(True); self.desc.setStyleSheet("color:#555")
        self.pic = QLabel(); self.pic.setFixedSize(260, 200); self.pic.setAlignment(Qt.AlignCenter)
        self.pic.setStyleSheet("border:1px solid #d8dde3")
        self.form_w = QWidget(); self.form = QFormLayout(self.form_w); self.form.setContentsMargins(0, 0, 0, 0)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(self.form_w)
        self.reset_btn = QToolButton(); self.reset_btn.setText("기본값"); self.reset_btn.clicked.connect(self.reset)
        self.pv_btn = QToolButton(); self.pv_btn.setText("미리 보기"); self.pv_btn.clicked.connect(self.preview)
        self.ins_btn = QToolButton(); self.ins_btn.setText("넣기"); self.ins_btn.clicked.connect(self.insert)
        self.msg = QLabel(); self.msg.setWordWrap(True); self.msg.setStyleSheet("color:#555")
        row = QHBoxLayout(); row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.reset_btn); row.addWidget(self.pv_btn); row.addStretch(1); row.addWidget(self.ins_btn)
        lay = QVBoxLayout(self); lay.setContentsMargins(4, 4, 4, 4)
        lay.addWidget(QLabel("<b>부품 라이브러리</b>")); lay.addWidget(self.list_w, 1); lay.addWidget(self.desc)
        lay.addWidget(self.pic, 0, Qt.AlignHCenter); lay.addWidget(sc, 2); lay.addLayout(row); lay.addWidget(self.msg)
        self.list_w.setCurrentRow(0)

    def set_doc(self, doc):
        self.doc = doc

    # ── 틀 고르기 · 값 칸 ──
    def select(self, name):
        if not name:
            return
        t = next(t for t in L.list() if t["name"] == name)
        self.cur = t; self.edits = {}
        while self.form.rowCount():
            self.form.removeRow(0)
        for r in t["params"]:
            if r["unit"] in ("개", "단"):
                w = QSpinBox(); w.setRange(int(r["min"]), int(r["max"])); w.setValue(int(r["default"]))
            else:
                w = QDoubleSpinBox(); w.setDecimals(2); w.setRange(r["min"], r["max"]); w.setValue(r["default"]); w.setSingleStep(0.5)
            w.setSuffix(" " + r["unit"]); w.setToolTip(f"{r['name']} · {r['min']:g} ~ {r['max']:g}{r['unit']}")
            self.form.addRow(r["label"], w); self.edits[r["name"]] = w
        dv = t.get("derived") or []
        self.desc.setText(t["desc"] + ("<br>따라오는 값: " + " · ".join(f"{d['label']} = {d['expr']}" for d in dv) if dv else ""))
        self.msg.setText(""); self.preview()

    def values(self):
        return {k: w.value() for k, w in self.edits.items()}

    def reset(self):
        for r in (self.cur or {}).get("params", []):
            self.edits[r["name"]].setValue(r["default"])
        self.preview()

    # ── 미리 보기 ──
    def preview(self):
        if not self.cur:
            return None
        self._pv_seq += 1; seq = self._pv_seq
        name, vals = self.cur["name"], self.values()
        self.msg.setText("미리 보기 만드는 중 …")

        def job():
            try:
                lines, errs = L.preview_lines(L.make(name, **vals))
                return lines, ("; ".join(errs[:2]) if errs else None)
            except Exception as e:
                return [], str(e).splitlines()[0] if str(e) else type(e).__name__
        if not self.preview_async:
            return self._pv_got(seq, *job())

        def bg():
            out = job()
            try:
                self._pv_done.emit(seq, *out)
            except RuntimeError:   # 그사이 창을 닫았다
                pass
        threading.Thread(target=bg, daemon=True).start()
        return None

    def _pv_got(self, seq, lines, err):
        if seq != self._pv_seq:
            return None   # 그사이 다른 틀 · 값을 골랐다
        self.pic.setPixmap(draw_lines(lines, self.pic.width(), self.pic.height()))
        self.msg.setText(("✗ " + err) if err else f"{self.cur['name']} — 선 {len(lines)}개")
        return lines

    # ── 넣기 ──
    def insert(self):
        if not self.cur or self.doc is None:
            return None
        try:
            L.values(self.cur["name"], **self.values())   # 먼저 범위 확인(문서 건드리기 전)
        except ValueError as e:
            self.msg.setText("✗ " + str(e)); return None
        self.inserting.emit(self.cur["name"])
        try:
            res = L.insert(self.doc, self.cur["name"], into_set=self.cur["name"] in L.FIT, **self.values())   # 착즙기 세트 부품만 세트 아래로
        except Exception as e:
            self.msg.setText("✗ 넣지 못했습니다: " + (str(e).splitlines()[0] if str(e) else type(e).__name__)); return None
        ren = res["params"]
        self.msg.setText(f"✓ {res['template']} 넣음 — 부품 " + " · ".join(res["parts"])
                         + (" · 이름 바꾼 파라미터 " + ", ".join(f"{a}→{b}" for a, b in ren.items()) if ren else ""))
        self.inserted.emit(res)
        return res
