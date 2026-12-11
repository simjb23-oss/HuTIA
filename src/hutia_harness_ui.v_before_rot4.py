# 휴티아 「배선」 패널 — 3D 에서 고른 면을 시작 · 끝 단자로 → 전선 · 가닥 · 전류 → [경로 깔기] → 3D 에 전선 입체 + 점검 표 (박철중)
# 경로 · 입체 · 점검은 김호철 hutia_harness(add · route · tube). 기록은 doc["harness"] 에 적혀 .hutia 에 저장된다.
# 쓰는 법(앱): p = HarnessPanel(app); 오른쪽 도크에. 앱이 주는 것: app.doc · app.cur_part · app.built · app.sel_items · app.push_undo()
#   p.tubes([(이름, cq 입체, 통과?)…]) 신호로 앱이 3D 에 전선을 그린다(빈 목록이면 지운다). 경로 찾기는 따로 도는 스레드.
# 묶음 · 길이표(2차): 주철민 hutia_harness_bundle(add_bundle · route_all · tubes · length_table · export_csv). 묶음은 doc["bundles"].
import math
import threading

from PySide6.QtWidgets import (QScrollArea, QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QComboBox, QListWidget, QListWidgetItem, QLabel,
                               QPushButton, QDoubleSpinBox, QSpinBox, QLineEdit, QFileDialog)
from PySide6.QtCore import Qt, Signal

import hutia_harness as H
try:
    import hutia_harness_bundle as B
except ImportError:
    B = None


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
        if B is not None:  # 묶음(번들) — 여러 하네스를 한 줄기로
            self.b_name = QLineEdit("묶음 1")
            self.b_members = QListWidget(); self.b_members.setMaximumHeight(70)
            self.b_trunk = QLineEdit(); self.b_trunk.setPlaceholderText("줄기 점(세계 좌표 mm) 예: 0,0,90; 40,0,90; 40,40,90")
            bpt = QPushButton("고른 면 가운데 → 줄기 점"); bpt.setObjectName("bundle_pt"); bpt.clicked.connect(self.add_trunk_point)
            badd = QPushButton("묶음 더하기"); badd.setObjectName("bundle_add"); badd.clicked.connect(self.add_bundle)
            bdel = QPushButton("고른 묶음 지우기"); bdel.setObjectName("bundle_del"); bdel.clicked.connect(self.remove_bundle)
            self.b_list = QListWidget(); self.b_list.setMaximumHeight(60)
            head = QLabel("<b>묶음</b> — 묶을 배선을 체크하고 줄기 점을 넣으세요(줄기는 단자에서 가까운 끝부터 따라가요)"); head.setWordWrap(True)
            lay.addWidget(head)
            fb = QFormLayout(); fb.addRow("묶음 이름", self.b_name); lay.addLayout(fb)
            lay.addWidget(self.b_members); lay.addWidget(self.b_trunk); lay.addWidget(bpt)
            rb = QHBoxLayout(); rb.addWidget(badd); rb.addWidget(bdel); lay.addLayout(rb)
            lay.addWidget(self.b_list)
        r2 = QHBoxLayout(); r2.addWidget(self.run_btn, 1); r2.addWidget(self.clear_btn)
        if B is not None:
            self.table_btn = QPushButton("길이표"); self.table_btn.setObjectName("wire_table"); self.table_btn.clicked.connect(self.save_table)
            r2.addWidget(self.table_btn)
        lay.addLayout(r2)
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
        if B is None:
            return
        checked = {self.b_members.item(i).text() for i in range(self.b_members.count()) if self.b_members.item(i).checkState() == Qt.Checked}
        self.b_members.clear()
        for h in self.harness():
            it = QListWidgetItem(h.get("name", "하네스")); it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if it.text() in checked else Qt.Unchecked); self.b_members.addItem(it)
        self.b_list.clear()
        for b in self.app.doc.get("bundles", []):
            r = b.get("result") or {}
            mark = "" if not r else (f" · 줄기 {r['length']:.0f} mm · Ø{r['od']:.1f}" + (" ✓" if r.get("ok") else " ⚠"))
            self.b_list.addItem(f"{b['name']} — {' + '.join(b['members'])} · 점 {len(b['trunk'])}개{mark}")

    # ── 묶음 ──
    def _trunk(self):
        pts = []
        for chunk in self.b_trunk.text().split(";"):
            if chunk.strip():
                v = [float(x) for x in chunk.replace(" ", "").split(",")]
                if len(v) != 3:
                    raise ValueError(chunk.strip())
                pts.append(v)
        return pts

    def add_trunk_point(self):
        """고른 면 가운데를 세계 좌표(부품이 놓인 자리 · 돌림 반영)로 바꿔 줄기 점 끝에 더한다."""
        faces = [q for q in self.app.sel_items if q[1] == "face"]
        if not faces:
            self.msg.setText("✗ 3D 에서 줄기가 지날 면을 먼저 고르세요."); return None
        pi, _k, fi = faces[-1]
        c = self.app.built[pi][0].val().Faces()[fi].Center(); pl = self.app.doc["parts"][pi]["placement"]
        t = math.radians(pl.get("rz", 0))
        x, y = c.x * math.cos(t) - c.y * math.sin(t), c.x * math.sin(t) + c.y * math.cos(t)
        p = f"{round(x + pl['x'], 3):g},{round(y + pl['y'], 3):g},{round(c.z + pl['z'], 3):g}"
        old = self.b_trunk.text().strip().rstrip(";")
        self.b_trunk.setText(f"{old}; {p}" if old else p)
        self.msg.setText(f"✓ 줄기 점 더함: ({p})")
        return p

    def add_bundle(self):
        members = [self.b_members.item(i).text() for i in range(self.b_members.count()) if self.b_members.item(i).checkState() == Qt.Checked]
        if len(members) < 2:
            self.msg.setText("✗ 묶을 배선을 두 개 이상 체크하세요."); return None
        try:
            trunk = self._trunk()
        except ValueError as e:
            self.msg.setText(f"✗ 줄기 점은 「x,y,z; x,y,z」 꼴로 넣으세요(틀린 곳: {e})."); return None
        if len(trunk) < 2:
            self.msg.setText("✗ 줄기 점을 두 개 이상 넣으세요."); return None
        name = self.b_name.text().strip() or "묶음"
        bs = self.app.doc.get("bundles", [])
        if any(b["name"] == name for b in bs):
            self.msg.setText(f"✗ 같은 이름의 묶음 「{name}」이 있어요."); return None
        taken = {m for b in bs for m in b["members"]} & set(members)
        if taken:
            self.msg.setText("✗ 이미 다른 묶음에 든 배선: " + ", ".join(sorted(taken))); return None
        self.app.push_undo()
        b = B.add_bundle(self.app.doc, name, trunk, members)
        self.b_trunk.clear(); self.b_name.setText(f"묶음 {len(self.app.doc['bundles']) + 1}")
        for i in range(self.b_members.count()):
            self.b_members.item(i).setCheckState(Qt.Unchecked)
        self.sync(); self.msg.setText(f"✓ 묶음 「{name}」({' + '.join(members)})을 더했어요 — [경로 깔기]를 누르세요")
        return b

    def remove_bundle(self):
        i = self.b_list.currentRow(); bs = self.app.doc.get("bundles", [])
        if i < 0 or i >= len(bs):
            self.msg.setText("✗ 지울 묶음을 목록에서 고르세요."); return
        self.app.push_undo()
        b = bs.pop(i)
        for h in self.harness():  # 줄기 따라 깔려고 넣은 지나갈 점은 뺀다(다음 [경로 깔기]에서 혼자 찾게)
            if h.get("bundle") == b["name"]:
                h.pop("bundle", None); h.pop("via", None)
        self.sync(); self.tubes.emit([]); self.msg.setText(f"묶음 「{b['name']}」을 지웠어요")

    def save_table(self, path=None):
        """[길이표] — 하네스 · 묶음의 경로 길이 · 자를 길이 · 굽힘 · 판정을 CSV(엑셀에서 바로 열리는 UTF-8 BOM)로."""
        if not self.harness():
            self.msg.setText("✗ 먼저 배선을 더하세요."); return None
        rows = B.length_table(self.app.doc)
        if not any(r.get("length") is not None for r in rows):
            self.msg.setText("✗ 먼저 [경로 깔기]를 누르세요(길이가 아직 없어요)."); return None
        if not path:
            path, _ = QFileDialog.getSaveFileName(self, "길이표 저장", "전선 길이표.csv", "CSV (*.csv)")
            if not path:
                return None
        B.export_csv(rows, path)
        self.msg.setText(f"✓ 길이표 {len(rows)}줄 저장: {path}")
        return path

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
                if B is not None:  # 묶음까지 한 번에 — 묶음 멤버는 줄기를 따라 깔린다
                    B.route_all(doc, built)
                    tub = {n: t for n, t, _ok in B.tubes(doc)}
                    out = [(h.get("name", "하네스"), h["result"], tub.get(h.get("name"))) for h in hs if h.get("result")]
                    out += [(b["name"], dict(b["result"], cut_length=None), tub.get(b["name"])) for b in doc.get("bundles", []) if b.get("result")]
                    self._done.emit(out, None); return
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
            cut = (f"자를 길이 {r['cut_length']:g} mm" if r.get("cut_length") is not None
                   else f"묶음 Ø{r.get('od', 0):.1f} · {' + '.join(r.get('members', []))}")
            lines.append(f"{'✓' if r['ok'] else '⚠'} {name}: 길이 {r['length']:.1f} mm · {cut} · "
                         f"굽힘 {len(r['bends'])}곳(R{r['bend']:g}){extra}\n   {chk}"
                         + ("".join(f"\n   ⚠ {w}" for w in r["warnings"])))
        self.msg.setText("\n".join(lines))
        self.sync()
        self.tubes.emit([(name, t, r["ok"]) for name, r, t in out if t is not None])
