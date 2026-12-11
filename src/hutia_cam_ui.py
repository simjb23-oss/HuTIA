# 휴티아 「가공」 패널 — 공구 지름 · 깊이 · 간격 → [경로 만들기] → 3D 에 경로 선 → [G코드 저장] (박철중)
# 경로 계산은 곽두팔 hutia_cam(contour · pocket · drill · gcode · verify · stats). 조건은 part["cam"]["setup"] 에 적혀 .hutia 에 저장된다.
# 쓰는 법(앱): p = CamPanel(app); 오른쪽 도크에. 앱이 주는 것: app.doc · app.cur_part · app.built
#   p.paths(pi, ops) 신호로 앱이 3D 에 경로 선을 그린다(ops=None 이면 지운다). 계산은 따로 도는 스레드 — 화면은 멈추지 않는다.
import threading

from PySide6.QtWidgets import (QScrollArea, QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QPushButton, QDoubleSpinBox,
                               QSpinBox, QLineEdit, QCheckBox, QFileDialog)
from PySide6.QtCore import Qt, Signal

import hutia_cam as C

DEFAULT = {"tool_d": 6.0, "step_down": 3.0, "stepover": 45, "z_contour": None, "z_pocket": None, "contour": True, "pocket": False,
           "drill": True, "rpm": 8000, "feed": 800.0}


class CamPanel(QWidget):
    paths = Signal(int, object)          # (부품 번호, ops) — 앱이 3D 에 선을 그린다. None 이면 지운다
    _done = Signal(int, object, object)  # 일꾼 스레드 → 화면 스레드 (부품 번호, (ops, 점검, 통계), 오류)

    def __init__(self, app):
        super().__init__(app)
        self.app = app; self.busy = False; self.ops = None; self.ops_part = None; self.rep = None
        self._done.connect(self._got)
        self.part_lbl = QLabel()
        self.tool_d = QDoubleSpinBox(); self.tool_d.setRange(0.5, 50); self.tool_d.setDecimals(2); self.tool_d.setSuffix(" mm")
        self.step_down = QDoubleSpinBox(); self.step_down.setRange(0.1, 50); self.step_down.setDecimals(2); self.step_down.setSuffix(" mm")
        self.stepover = QSpinBox(); self.stepover.setRange(5, 95); self.stepover.setSuffix(" % (공구 지름의)")
        self.z_contour = QLineEdit(); self.z_contour.setPlaceholderText("빈칸 = 부품 바닥까지")
        self.z_pocket = QLineEdit(); self.z_pocket.setPlaceholderText("포켓 바닥 Z (mm)")
        self.c_contour = QCheckBox("바깥 윤곽"); self.c_pocket = QCheckBox("포켓"); self.c_drill = QCheckBox("드릴(세로 구멍)")
        self.rpm = QSpinBox(); self.rpm.setRange(100, 60000); self.rpm.setSingleStep(500); self.rpm.setSuffix(" rpm")
        self.feed = QDoubleSpinBox(); self.feed.setRange(1, 20000); self.feed.setDecimals(0); self.feed.setSuffix(" mm/분")
        self.make_btn = QPushButton("경로 만들기"); self.make_btn.setObjectName("cam_make"); self.make_btn.clicked.connect(self.make)
        self.make_btn.setStyleSheet("QPushButton { background:#2e9b4f; color:white; font-weight:bold; padding:6px; }")
        self.save_btn = QPushButton("G코드 저장"); self.save_btn.setObjectName("cam_save"); self.save_btn.clicked.connect(self.save_gcode)
        self.clear_btn = QPushButton("선 지우기"); self.clear_btn.setObjectName("cam_clear"); self.clear_btn.clicked.connect(self.clear)
        self.msg = QLabel(); self.msg.setWordWrap(True); self.msg.setStyleSheet("color:#555")

        inner = QWidget(); lay = QVBoxLayout(inner); lay.setContentsMargins(6, 6, 6, 6)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(inner); sc.setFrameShape(QScrollArea.NoFrame); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0); outer.addWidget(sc)
        lay.addWidget(self.part_lbl)
        f = QFormLayout()
        f.addRow("공구 지름(평 엔드밀)", self.tool_d); f.addRow("한 번 깊이", self.step_down); f.addRow("간격(포켓)", self.stepover)
        f.addRow("윤곽 바닥 Z", self.z_contour); f.addRow("포켓 바닥 Z", self.z_pocket); f.addRow("회전수", self.rpm); f.addRow("이송", self.feed)
        lay.addLayout(f)
        r0 = QHBoxLayout(); r0.addWidget(self.c_contour); r0.addWidget(self.c_pocket); r0.addWidget(self.c_drill); lay.addLayout(r0)
        tip = QLabel("3축 · 위에서 본 2.5D 가공(1차)입니다. 좌표 원점은 부품 원점이에요."); tip.setWordWrap(True); tip.setStyleSheet("color:#777")
        lay.addWidget(tip)
        r1 = QHBoxLayout(); r1.addWidget(self.make_btn, 1); r1.addWidget(self.save_btn); r1.addWidget(self.clear_btn); lay.addLayout(r1)
        lay.addWidget(self.msg); lay.addStretch()
        self.sync()

    # ── 조건 ──
    def part(self):
        return self.app.doc["parts"][self.app.cur_part]

    def setup(self):
        return dict(DEFAULT, **((self.part().get("cam") or {}).get("setup") or {}))

    def sync(self):
        p = self.part(); st = self.setup()
        self.part_lbl.setText(f"<b>부품: {p['name']}</b>")
        self.tool_d.setValue(st["tool_d"]); self.step_down.setValue(st["step_down"]); self.stepover.setValue(int(st["stepover"]))
        self.z_contour.setText("" if st["z_contour"] is None else f"{st['z_contour']:g}")
        self.z_pocket.setText("" if st["z_pocket"] is None else f"{st['z_pocket']:g}")
        self.c_contour.setChecked(st["contour"]); self.c_pocket.setChecked(st["pocket"]); self.c_drill.setChecked(st["drill"])
        self.rpm.setValue(int(st["rpm"])); self.feed.setValue(st["feed"])
        if self.ops_part != self.app.cur_part:
            self.ops = None; self.rep = None
            self.save_btn.setEnabled(False)

    @staticmethod
    def _num(txt):
        try:
            return float(txt)
        except ValueError:
            return None

    def read(self):
        return {"tool_d": self.tool_d.value(), "step_down": self.step_down.value(), "stepover": self.stepover.value(),
                "z_contour": self._num(self.z_contour.text()), "z_pocket": self._num(self.z_pocket.text()),
                "contour": self.c_contour.isChecked(), "pocket": self.c_pocket.isChecked(), "drill": self.c_drill.isChecked(),
                "rpm": self.rpm.value(), "feed": self.feed.value()}

    # ── 경로 ──
    def make(self, wait=False):
        if self.busy:
            return
        pi = self.app.cur_part
        solid = self.app.built[pi][0] if pi < len(self.app.built) else None
        if solid is None:
            self.msg.setText("✗ 먼저 입체를 만드세요."); return
        st = self.read()
        if not (st["contour"] or st["pocket"] or st["drill"]):
            self.msg.setText("✗ 윤곽 · 포켓 · 드릴 중 하나 이상 고르세요."); return
        if st["pocket"] and st["z_pocket"] is None:
            self.msg.setText("✗ 포켓 바닥 Z 를 넣으세요."); return
        self.part().setdefault("cam", {})["setup"] = st
        self.busy = True; self.make_btn.setEnabled(False); self.msg.setText("경로 만드는 중…")

        def work():
            try:
                ops = []
                if st["contour"]:
                    ops.append(C.contour(solid, tool_d=st["tool_d"], z_bottom=st["z_contour"], step_down=st["step_down"]))
                if st["pocket"]:
                    ops.append(C.pocket(solid, tool_d=st["tool_d"], z_bottom=st["z_pocket"], step_down=st["step_down"], stepover=st["stepover"] / 100))
                if st["drill"]:
                    ops.append(C.drill(solid))
                rep = C.verify(solid, ops)
                self._done.emit(pi, (ops, rep, C.stats(ops, feed=st["feed"])), None)
            except Exception as e:
                self._done.emit(pi, None, str(e) or type(e).__name__)
        if wait:  # 시험용: 같은 스레드에서
            work(); return
        threading.Thread(target=work, daemon=True).start()

    def _got(self, pi, res, err):
        self.busy = False; self.make_btn.setEnabled(True)
        if err:
            self.msg.setText("✗ 경로를 만들지 못했습니다: " + err.splitlines()[0]); return
        ops, rep, stt = res
        self.ops, self.ops_part, self.rep = ops, pi, rep
        n_pass = sum(len(o.get("passes", [])) for o in ops); n_hole = sum(len(o.get("holes", [])) for o in ops)
        warn = []
        if rep["gouge"] > 0:
            warn.append(f"⚠ 공구가 부품을 {rep['gouge']:.2f} mm 파먹어요")
        if rep["uncut"] > 0:
            warn.append(f"⚠ 포켓 바닥 {rep['uncut'] * 100:.1f}% 가 덜 깎여요(간격을 줄이세요)")
        self.msg.setText(f"✓ 경로 {n_pass}줄 · 드릴 {n_hole}곳 · 자르는 길이 {stt['cut_mm']:,} mm · 어림 {stt['time_min']}분"
                         + ("\n" + "\n".join(warn) if warn else "\n점검: 파먹음 없음 · 덜 깎인 곳 없음"))
        self.save_btn.setEnabled(n_pass + n_hole > 0)
        self.paths.emit(pi, ops)

    def gcode_head(self):
        """G코드 첫 줄 주석 — 기계가 한글을 「?」로 찍으므로 김호철 PLM 품번 · 개정(영문)으로: 「HT-0001 REV A」.
        품번이 아직 없으면 부품 이름의 영문 · 숫자만, 그것도 없으면 「PART 번호」."""
        part = self.app.doc["parts"][self.ops_part]
        pl = part.get("plm") or {}
        if not pl.get("pn"):
            try:
                import hutia_plm as P
                P.ensure(self.app.doc); pl = part.get("plm") or {}
            except Exception:
                pl = {}
        if pl.get("pn"):
            return f"{pl['pn']} REV {pl.get('rev', 'A')}"
        ascii_name = "".join(ch for ch in part["name"] if ch.isascii() and (ch.isalnum() or ch in " -_.")).strip()
        return ascii_name.upper() or f"PART {self.ops_part + 1}"

    def gcode_text(self):
        st = self.read()
        return C.gcode(self.ops, rpm=st["rpm"], feed=st["feed"], name=self.gcode_head())

    def save_gcode(self, path=None):
        if not self.ops:
            self.msg.setText("✗ 먼저 [경로 만들기]를 누르세요."); return None
        if not path:
            name = self.app.doc["parts"][self.ops_part]["name"]
            path, _ = QFileDialog.getSaveFileName(self, "G코드 저장", f"{name}.nc", "G코드 (*.nc *.tap *.gcode);;모든 파일 (*)")
            if not path:
                return None
        with open(path, "w", encoding="ascii", errors="replace", newline="\n") as fp:
            fp.write(self.gcode_text())
        self.msg.setText(self.msg.text().split("\n💾")[0] + f"\n💾 저장: {path}")
        return path

    def clear(self):
        self.paths.emit(self.app.cur_part, None)
