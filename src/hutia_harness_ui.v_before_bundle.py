# 휴티아 「배선」 패널 — 3D 에서 고른 면을 시작 · 끝 단자로 → 전선 · 가닥 · 전류 → [경로 깔기] → 3D 에 전선 입체 + 점검 표 (박철중)
# 경로 · 입체 · 점검은 김호철 hutia_harness(add · route · tube). 기록은 doc["harness"] 에 적혀 .hutia 에 저장된다.
# 쓰는 법(앱): p = HarnessPanel(app); 오른쪽 도크에. 앱이 주는 것: app.doc · app.cur_part · app.built · app.sel_items · app.push_undo()
#   p.tubes([(이름, cq 입체, 통과?)…]) 신호로 앱이 3D 에 전선을 그린다(빈 목록이면 지운다). 경로 찾기는 따로 도는 스레드.
import threading

from PySide6.QtWidgets import (QScrollArea, QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QComboBox, QListWidget, QLabel, QPushButton,
                               QDoubleSpinBox, QSpinBox, QLineEdit)
from PySide6.QtCore import Qt, Signal

import hutia_harness as H


def face_end(app, item):
    """고른 면 (부품 번호, "face", 면 번호) → 단자 {"part", "at": 면 가운데(부품 좌표), "dir": 바깥 법선}."""
    pi, _k, fi = item
    f = app.built[pi][0].val().Faces()[fi]
    c = f.Center(); n = f.normalAt(c)
    return {"part": app.doc["parts"][pi]["name"], "at": [round(c.x, 4), round(c.y, 4), round(c.z, 4)],
            "dir": [round(n.x, 6), round(n.y, 6), round(n.z, 6)]}


class HarnessPanel(QWidget):
    tubes = Signal(object)               # [(이름, 입체, 통과?)…] — 앱이 3D 에 그린다
    _done = Signal(object, object)       # 일꾼 스레드 → 화면 스레드 ([(이름, 결과, 입체)…], 오류)

    def __init__(self, app):
        super().__init__(app)
        self.app = app; self.busy = False; self.ends = {"from": None, "to": None}; self.results = []
        self._done.connect(self._got)
        self.name = QLineEdit("모터 전원")
        self.wire = QComboBox(); self.wire.addItems(list(H.WIRES)); self.wire.setCurrentText("AWG20")
        self.cores = QSpinBox(); self.cores.setRange(1, 7); self.cores.setValue(2); self.cores.setSuffix(" 가닥")
        self.current = QDoubleSpinBox(); self.current.setRange(0, 100); self.current.setDecimals(2); self.current.setSuffix(" A"); self.current.setSpecialValueText("안 봄")
        self.volt = QDoubleSpinBox(); self.volt.setRange(0, 1000); self.volt.setDecimals(1); self.volt.setSuffix(" V"); self.volt.setSpecialValueText("안 봄")
        self.max_len = QDoubleSpinBox(); self.max_len.setRange(0, 100000); self.max_len.setDecimals(0); self.max_len.setSuffix(" mm"); self.max_len.setSpecialValueText("없음")
        self.clearance = QDoubleSpinBox(); self.clearance.setRange(0, 50); self.clearance.setValue(3.0); self.clearance.setSuffix(" mm")
        self.from_lbl = QLabel("시작: —"); self.to_lbl = QLabel("끝: —")
        bfrom = QPushButton("고른 면 → 시작"); bfrom.setObjectName("wire_from"); bfrom.clicked.connect(lambda: self.set_end("from"))
        bto = QPushButton("고른 면 → 끝"); bto.setObjectName("wire_to"); bto.clicked.connect(lambda: self.set_end("to"))
        self.add_btn = QPushButton("배선 더하기"); self.add_btn.setObjectName("wire_add"); self.add_btn.clicked.connect(self.add)
        self.list = QListWidget(); self.list.setMaximumHeight(90)
        self.del_btn = QPushButton("고른 배선 지우기"); self.del_btn.setObjectName("wire_del"); self.del_btn.clicked.connect(self.remove)
        self.run_btn = QPushButton("경로 깔기"); self.run_btn.setObjectName("wire_route"); self.run_btn.clicked.connect(self.route)
        self.run_btn.setStyleSheet("QPushButton { background:#2e9b4f; color:white; font-weight:bold; padding:6px; }")
        self.clear_btn = QPushButton("선 지우기"); self.clear_btn.setObjectName("wire_clear"); self.clear_btn.clicked.connect(lambda: self.tubes.emit([]))
        self.msg = QLabel(); self.msg.setWordWrap(True); self.msg.setStyleSheet("color:#555"); self.msg.setTextInteractionFlags(Qt.TextSelectableByMouse)

        inner = QWidget(); lay = QVBoxLayout(inner); lay.setContentsMargins(6, 6, 6, 6)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(inner); sc.setFrameShape(QScrollArea.NoFrame); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0); outer.addWidget(sc)
        tip = QLabel("3D 에서 단자가 될 면을 고르고(보기 단추 「面」) 시작 · 끝을 넣으세요. 경로는 부품을 피해 자동으로 찾아요.")
        tip.setWordWrap(True); lay.addWidget(tip)
        r1 = QHBoxLayout(); r1.addWidget(bfrom); r1.addWidget(bto); lay.addLayout(r1)
        lay.addWidget(self.from_lbl); lay.addWidget(self.to_lbl)
        f = QFormLayout()
        f.addRow("이름", self.name); f.addRow("전선", self.wire); f.addRow("가닥 수", self.cores); f.addRow("전류", self.current)
        f.addRow("전원 전압", self.volt); f.addRow("길이 상한", self.max_len); f.addRow("부품과 띄울 거리", self.clearance)
        lay.addLayout(f)
        lay.addWidget(self.add_btn)
        lay.addWidget(QLabel("배선 목록")); lay.addWidget(self.list); lay.addWidget(self.del_btn)
        r2 = QHBoxLayout(); r2.addWidget(self.run_btn, 1); r2.addWidget(self.clear_btn); lay.addLayout(r2)
        lay.addWidget(self.msg); lay.addStretch()
        self.sync()

    # ── 기록 ──
    def harness(self):
        return self.app.doc.get("harness", [])

    def sync(self):
        self.list.clear()
        for h in self.harness():
            r = h.get("result") or {}
            mark = "" if not r else (" ✓" if r.get("ok") else " ⚠")
            ln = f" · {r['cut_length']:g} mm" if r.get("cut_length") is not None else ""
            self.list.addItem(f"{h.get('name', '하네스')} — {h.get('from', {}).get('part') or '점'} → {h.get('to', {}).get('part') or '점'}"
                              f" · {h.get('wire') if isinstance(h.get('wire'), str) else '사용자'}×{h.get('cores', 1)}{ln}{mark}")

    def set_end(self, which):
        faces = [q for q in self.app.sel_items if q[1] == "face"]
        if not faces:
            self.msg.setText("✗ 3D 에서 단자가 될 면을 먼저 고르세요(보기 단추 「面」 고르기)."); return
        e = face_end(self.app, faces[-1])
        self.ends[which] = e
        (self.from_lbl if which == "from" else self.to_lbl).setText(
            f"{'시작' if which == 'from' else '끝'}: {e['part']} ({e['at'][0]:.0f}, {e['at'][1]:.0f}, {e['at'][2]:.0f})")
        self.msg.setText(f"✓ {'시작' if which == 'from' else '끝'} 단자를 넣었어요")

    def add(self):
        if not (self.ends["from"] and self.ends["to"]):
            self.msg.setText("✗ 시작과 끝 단자를 먼저 넣으세요."); return None
        kw = {"clearance": self.clearance.value()}
        if self.current.value() > 0: kw["current"] = self.current.value()
        if self.volt.value() > 0: kw["volt"] = self.volt.value()
        if self.max_len.value() > 0: kw["max_len"] = self.max_len.value()
        self.app.push_undo()
        h = H.add(self.app.doc, self.name.text().strip() or "하네스", self.ends["from"], self.ends["to"],
                  wire=self.wire.currentText(), cores=self.cores.value(), **kw)
        self.sync(); self.list.setCurrentRow(self.list.count() - 1)
        self.msg.setText(f"✓ 「{h['name']}」을 더했어요 — [경로 깔기]를 누르세요")
        return h

    def remove(self):
        i = self.list.currentRow()
        if i < 0 or i >= len(self.harness()):
            self.msg.setText("✗ 지울 배선을 목록에서 고르세요."); return
        self.app.push_undo()
        h = self.app.doc["harness"].pop(i)
        self.sync(); self.tubes.emit([]); self.msg.setText(f"「{h.get('name')}」을 지웠어요")

    # ── 경로 ──
    def route(self, wait=False):
        if self.busy:
            return
        hs = self.harness()
        if not hs:
            self.msg.setText("✗ 먼저 배선을 더하세요."); return
        doc, built = self.app.doc, self.app.built
        self.busy = True; self.run_btn.setEnabled(False); self.msg.setText(f"경로 찾는 중… ({len(hs)}개)")

        def work():
            try:
                out = []
                for h in hs:
                    r = H.route(doc, h, built)
                    try:
                        t = H.tube(r)
                    except Exception:
                        t = None
                    out.append((h.get("name", "하네스"), r, t))
                self._done.emit(out, None)
            except Exception as e:
                self._done.emit(None, str(e) or type(e).__name__)
        if wait:  # 시험용: 같은 스레드에서
            work(); return
        threading.Thread(target=work, daemon=True).start()

    def _got(self, out, err):
        self.busy = False; self.run_btn.setEnabled(True)
        if err:
            self.msg.setText("✗ 경로를 깔지 못했습니다: " + err.splitlines()[0]); return
        self.results = out
        lines = []
        for name, r, _t in out:
            chk = " · ".join(f"{k} {'통과' if v else '✗'}" for k, v in r["checks"].items())
            extra = f" · 전압 강하 {r['drop_pct']:.2f}%" if "drop_pct" in r else ""
            lines.append(f"{'✓' if r['ok'] else '⚠'} {name}: 길이 {r['length']:.1f} mm · 자를 길이 {r['cut_length']:g} mm · "
                         f"굽힘 {len(r['bends'])}곳(R{r['bend']:g}){extra}\n   {chk}"
                         + ("".join(f"\n   ⚠ {w}" for w in r["warnings"])))
        self.msg.setText("\n".join(lines))
        self.sync()
        self.tubes.emit([(name, t, r["ok"]) for name, r, t in out if t is not None])
