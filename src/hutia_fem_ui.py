# 휴티아 「구조 해석」 패널 — 재질 · 고정 면 · 하중 면(3D 에서 고른 면) · 힘/압력 → [해석] → 응력 색 + 결과 표 (박철중)
# 해석은 김호철 hutia_fem(set_setup · run_part). 조건은 part["fem"]["setup"] 에 적혀 .hutia 에 그대로 저장된다.
#   면은 face_ref(법선 · 맨끝 면 · bbox 상대 위치)로 적어서 치수를 바꿔 다시 만들어도 같은 면을 찾는다.
# 쓰는 법(앱): p = FemPanel(app); 오른쪽 도크에. 앱이 주는 것: app.doc · app.cur_part · app.built · app.env · app.sel_items · app.push_undo()
#   p.colored(pi, vm_by_point) 신호로 앱이 3D 에 색을 입힌다. 해석은 따로 도는 스레드(최대 1분 남짓) — 화면은 멈추지 않는다.
import threading

import numpy as np
from PySide6.QtWidgets import (QScrollArea, QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QComboBox, QListWidget, QListWidgetItem, QLabel,
                               QPushButton, QDoubleSpinBox, QLineEdit, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView)
from PySide6.QtCore import Qt, Signal

import hutia_fem as F
import hutia_model as M

DIRS = {"면에 수직(누르기)": None, "-Z (아래로)": [0, 0, -1], "+Z (위로)": [0, 0, 1], "+X": [1, 0, 0], "-X": [-1, 0, 0], "+Y": [0, 1, 0], "-Y": [0, -1, 0]}
ROWS = [("max_disp", "최대 변위", "mm", "{:.4f}"), ("max_vm", "최대 응력(von Mises)", "MPa", "{:.3f}"), ("vm_p99", "99% 응력", "MPa", "{:.3f}"),
        ("safety", "안전율(항복/최대)", "", "{:.1f}"), ("mass_g", "무게", "g", "{:.1f}"), ("n_elem", "요소 수", "개", "{:,}"),
        ("h", "격자 크기", "mm", "{:.2f}"), ("time_s", "걸린 시간", "초", "{:.1f}")]


def jet(t):
    """0~1 → 파랑-하늘-초록-노랑-빨강(해석 그림과 같은 jet)."""
    t = np.clip(np.asarray(t, float), 0, 1)
    r = np.clip(1.5 - np.abs(4 * t - 3), 0, 1); g = np.clip(1.5 - np.abs(4 * t - 2), 0, 1); b = np.clip(1.5 - np.abs(4 * t - 1), 0, 1)
    return (np.stack([r, g, b], -1) * 255).astype(np.uint8)


def face_normal_dir(solid, ref):
    """「면에 수직(누르기)」 — 면 바깥 법선의 반대(면을 누르는 쪽)."""
    f = M.find_face(solid, ref)
    n = f.normalAt(f.Center()).toTuple()
    return [-n[0], -n[1], -n[2]]


class FemPanel(QWidget):
    colored = Signal(int, object)       # (부품 번호, {"ecen": 요소 중심, "vm": 요소 응력, "vmax"}) — 앱이 3D 에 칠한다. None 이면 원래 색
    _done = Signal(int, object, object)  # 일꾼 스레드 → 화면 스레드 (부품 번호, 결과, 오류)

    def __init__(self, app):
        super().__init__(app)
        self.app = app; self.busy = False; self.last = None
        self._done.connect(self._got)
        self.part_lbl = QLabel()
        self.mat = QComboBox()
        for k, m in F.MATERIALS.items():
            self.mat.addItem(f"{k} (항복 {m['yield']:.0f} MPa · {m['rho']} g/cm³)", k)
        self.mat.currentIndexChanged.connect(lambda _i: self._save_setup())
        self.method = QComboBox(); self.method.addItem("정밀(2차 사면체)", "tet"); self.method.addItem("빠른 미리보기(칸 격자)", "voxel")
        self.method.currentIndexChanged.connect(lambda _i: self._save_setup())
        self.fixed = QListWidget(); self.fixed.setMaximumHeight(46)
        self.loads = QListWidget(); self.loads.setMaximumHeight(46)
        bf = QPushButton("고른 면 → 고정"); bf.setObjectName("fem_fix"); bf.clicked.connect(self.add_fixed)
        bl = QPushButton("고른 면 → 하중"); bl.setObjectName("fem_load"); bl.clicked.connect(self.add_load)
        bx = QPushButton("조건 지우기"); bx.setObjectName("fem_clear_setup"); bx.clicked.connect(self.clear_setup)
        self.kind = QComboBox(); self.kind.addItems(["힘 (N)", "압력 (MPa)"])
        self.val = QDoubleSpinBox(); self.val.setRange(0.0001, 1e7); self.val.setDecimals(4); self.val.setValue(50.0)
        self.kind.currentIndexChanged.connect(lambda i: self.val.setValue(50.0 if i == 0 else 0.1))
        self.dir = QComboBox(); self.dir.addItems(list(DIRS))
        self.h = QLineEdit(); self.h.setPlaceholderText("빈칸 = 자동(짧은 변 1/8, 얇은 벽은 두께 1/2)")
        self.run_btn = QPushButton("해석"); self.run_btn.setObjectName("fem_run"); self.run_btn.clicked.connect(self.run)
        self.run_btn.setStyleSheet("QPushButton { background:#2e9b4f; color:white; font-weight:bold; padding:6px; }")
        self.clear_btn = QPushButton("색 지우기"); self.clear_btn.clicked.connect(lambda: self.colored.emit(self.app.cur_part, None))
        self.msg = QLabel(); self.msg.setWordWrap(True); self.msg.setStyleSheet("color:#555")
        self.table = QTableWidget(len(ROWS), 2); self.table.setHorizontalHeaderLabels(["항목", "값"])
        self.table.verticalHeader().hide(); self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setDefaultSectionSize(22); self.table.setMinimumHeight(22 * len(ROWS) + 28)
        for r, (_k, name, unit, _f) in enumerate(ROWS):
            self.table.setItem(r, 0, QTableWidgetItem(name + (f" ({unit})" if unit else "")))
        self.legend = QLabel(); self.legend.setFixedHeight(18)
        self.legend.setStyleSheet("background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0000ff, stop:0.25 #00ffff, stop:0.5 #00ff00, "
                                  "stop:0.75 #ffff00, stop:1 #ff0000); border:1px solid #999;")
        self.legend_txt = QLabel("0 MPa  ·  —  ·  최대"); self.legend_txt.setAlignment(Qt.AlignCenter)

        inner = QWidget(); lay = QVBoxLayout(inner); lay.setContentsMargins(6, 6, 6, 6)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(inner); sc.setFrameShape(QScrollArea.NoFrame); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0); outer.addWidget(sc)
        lay.addWidget(self.part_lbl)
        form = QFormLayout(); form.addRow("재질", self.mat); form.addRow("격자 방식", self.method); lay.addLayout(form)
        tip = QLabel("3D 에서 면을 고르고(Ctrl+누르기로 여러 개) 아래 단추를 누르세요."); tip.setWordWrap(True); lay.addWidget(tip)
        r1 = QHBoxLayout(); r1.addWidget(bf); r1.addWidget(bl); lay.addLayout(r1)
        lay.addWidget(QLabel("고정 면")); lay.addWidget(self.fixed)
        f2 = QFormLayout(); f2.addRow("하중 종류", self.kind); f2.addRow("크기", self.val); f2.addRow("방향(힘)", self.dir); f2.addRow("격자 크기 mm", self.h)
        lay.addLayout(f2)
        lay.addWidget(QLabel("하중 면")); lay.addWidget(self.loads)
        r2 = QHBoxLayout(); r2.addWidget(self.run_btn, 1); r2.addWidget(self.clear_btn); r2.addWidget(bx); lay.addLayout(r2)
        lay.addWidget(self.table); lay.addWidget(self.msg); lay.addWidget(self.legend); lay.addWidget(self.legend_txt)
        self.sync()

    # ── 지금 부품의 조건을 화면에 ──
    def part(self):
        return self.app.doc["parts"][self.app.cur_part]

    def setup(self):
        pm = self.part().get("material")  # 처음 열 때는 부품 재질(해석 표에 있으면), 없으면 PP
        return (self.part().get("fem") or {}).get("setup") or {"material": pm if pm in F.MATERIALS else "PP", "h": None, "method": "tet", "fixed": [], "loads": []}

    def sync(self):
        p = self.part(); st = self.setup()
        self.part_lbl.setText(f"<b>부품: {p['name']}</b>")
        self.mat.blockSignals(True)
        i = self.mat.findData(st["material"]); self.mat.setCurrentIndex(i if i >= 0 else self.mat.findData("PP"))
        self.mat.blockSignals(False)
        self.method.blockSignals(True)
        j = self.method.findData(st.get("method", "tet")); self.method.setCurrentIndex(j if j >= 0 else 0)
        self.method.blockSignals(False)
        self.h.setText("" if not st.get("h") else str(st["h"]))
        self.fixed.clear(); self.loads.clear()
        for k, s in enumerate(st["fixed"]):
            self.fixed.addItem(f"고정 {k + 1}: {self._face_name(s)}")
        for k, l in enumerate(st["loads"]):
            what = f"{l['pressure']} MPa" if "pressure" in l else f"{l['force']} N · 방향 {l.get('dir')}"
            self.loads.addItem(f"하중 {k + 1}: {self._face_name(l['face'])} · {what}")
        res = (p.get("fem") or {}).get("result")
        self._fill(res)

    def _face_name(self, s):
        if isinstance(s, str):
            return s
        n = s.get("n"); c = s.get("c") or [0, 0, 0]
        at = f"({c[0]:.0f}, {c[1]:.0f}, {c[2]:.0f})"
        if n:
            ax = max(range(3), key=lambda i: abs(n[i]))
            word = {(2, 1): "윗면", (2, -1): "아랫면", (0, 1): "+X 옆면", (0, -1): "-X 옆면", (1, 1): "+Y 옆면", (1, -1): "-Y 옆면"}
            return f"{word[(ax, 1 if n[ax] > 0 else -1)]} {at}"
        return {"CYLINDER": "원통면", "CONE": "원뿔면", "SPHERE": "구면", "TORUS": "도넛면"}.get(s.get("type"), "곡면") + f" {at}"

    def _selected_refs(self):
        pi = self.app.cur_part
        solid = self.app.built[pi][0] if pi < len(self.app.built) else None
        faces = [q for q in self.app.sel_items if q[1] == "face" and q[0] == pi]
        if solid is None or not faces:
            self.msg.setText("✗ 3D 에서 이 부품의 면을 먼저 고르세요(보기 단추 「面」 고르기)."); return None, None
        return solid, [M.face_ref(solid, q[2]) for q in faces]

    def _write(self, st):
        self.app.push_undo()
        F.set_setup(self.part(), st["material"], st["fixed"], st["loads"], h=st.get("h"), method=st.get("method", "tet"))
        self.sync()

    def _save_setup(self):
        st = self.setup(); st = dict(st, material=self.mat.currentData(), h=self._h(), method=self.method.currentData())
        self._write(st)

    def _h(self):
        try:
            v = float(self.h.text()); return v if v > 0 else None
        except ValueError:
            return None

    def add_fixed(self):
        solid, refs = self._selected_refs()
        if not refs: return
        st = self.setup(); st = dict(st, material=self.mat.currentData(), h=self._h(), method=self.method.currentData(), fixed=list(st["fixed"]) + refs)
        self._write(st); self.msg.setText(f"✓ 고정 면 {len(refs)}개 더함")

    def add_load(self):
        solid, refs = self._selected_refs()
        if not refs: return
        new = []
        for r in refs:
            if self.kind.currentIndex() == 1:
                new.append({"face": r, "pressure": self.val.value()})
            else:
                d = DIRS[self.dir.currentText()] or face_normal_dir(solid, r)
                new.append({"face": r, "force": self.val.value(), "dir": [round(x, 6) for x in d]})
        st = self.setup(); st = dict(st, material=self.mat.currentData(), h=self._h(), method=self.method.currentData(), loads=list(st["loads"]) + new)
        self._write(st); self.msg.setText(f"✓ 하중 면 {len(refs)}개 더함")

    def clear_setup(self):
        self._write({"material": self.mat.currentData(), "h": self._h(), "method": self.method.currentData(), "fixed": [], "loads": []})
        self.colored.emit(self.app.cur_part, None); self.msg.setText("조건을 지웠습니다")

    # ── 해석 ──
    def run(self, wait=False):
        if self.busy:
            return
        st = self.setup()
        if not st["fixed"] or not st["loads"]:
            self.msg.setText("✗ 고정 면과 하중 면을 하나 이상씩 고르세요."); return
        if st.get("material") != self.mat.currentData() or st.get("h") != self._h() or st.get("method", "tet") != self.method.currentData():
            self._save_setup()
        pi = self.app.cur_part; part = self.part()
        solid = self.app.built[pi][0]; env = self.app.env
        self.busy = True; self.run_btn.setEnabled(False); self.msg.setText("해석 중… (정밀은 1분 남짓, 빠른 미리보기는 몇 초)")

        def work():
            try:
                res = F.run_part(part, solid=solid, env=env)
                self._done.emit(pi, res, None)
            except Exception as e:
                self._done.emit(pi, None, str(e) or type(e).__name__)
        if wait:  # 시험용: 같은 스레드에서
            work(); return
        threading.Thread(target=work, daemon=True).start()

    def _got(self, pi, res, err):
        self.busy = False; self.run_btn.setEnabled(True)
        if err:
            self.msg.setText("✗ 해석하지 못했습니다: " + err.splitlines()[0]); return
        self.last = res
        self.msg.setText(f"✓ 해석 끝 — {res['material']} · 요소 {res['n_elem']:,}개 · {'사면체' if res.get('method', 'tet') == 'tet' else '칸 격자'} · {res['time_s']}초"
                         + (" · ⚠ " + " / ".join(res["warnings"]) if res.get("warnings") else ""))
        self._fill(res)
        self.colored.emit(pi, {"ecen": res["_mesh"].ecen, "vm": res["_vm"], "vmax": res["max_vm"]})

    def _fill(self, res):
        for r, (k, _n, _u, fmt) in enumerate(ROWS):
            v = (res or {}).get(k)
            txt = "—" if v is None else (fmt.format(v) if v != float("inf") else "∞")
            self.table.setItem(r, 1, QTableWidgetItem(txt))
        self.legend_txt.setText(f"0 MPa  ·  {res['max_vm'] / 2:.3g}  ·  {res['max_vm']:.3g} MPa" if res else "0 MPa  ·  —  ·  최대")


def stress_rgb(points, ecen, vm, vmax, k=4):
    """화면 꼭짓점마다 가까운 요소 k 개 응력의 거리 가중 평균 → jet 색(꼭짓점마다 RGB, 화면이 그 사이를 부드럽게 칠함)."""
    from scipy.spatial import cKDTree
    k = min(k, len(ecen))
    d, idx = cKDTree(ecen).query(points, k=k)
    if k == 1:
        v = vm[idx]
    else:
        wgt = 1.0 / np.maximum(d, 1e-9); v = (vm[idx] * wgt).sum(1) / wgt.sum(1)
    return jet(v / max(vmax, 1e-12))
