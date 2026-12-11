# 휴티아 기구학 화면(조립 작업대 안 「기구학」 묶음) — 김호철 2026-12-10
#   붙이기: hutia_asm_ui.install 끝에서 import 한 줄(hutia_app 은 안 고침). 계산은 hutia_kin.
#   [조인트 추가] 종류 고르고 부품 둘(기준 → 움직일) 또는 하나(바닥 기준)를 고른 뒤 — 축은 고른 원통 면, 없으면 부품 주축
#   [기어 · 랙 묶기] 목록에서 조인트 둘을 고르고(구동 → 따라감) 비율 · 반지름 칸
#   [자동 회전] 고른 부품을 가장 넓은 원통 축 둘레로 돌리고, 끼움 · 맞닿음으로 매달린 부품을 같이(H410 스크류)
#   [구동] 고른 조인트를 시작 → 끝 값으로 칸 수만큼 — 칸마다 그림을 옮기고 새로 생긴 간섭(빨강)을 적는다. 문서 자리는 안 바꾼다.
import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QGroupBox, QGridLayout, QPushButton, QComboBox, QListWidget, QListWidgetItem, QLabel,
                               QDoubleSpinBox, QSpinBox, QAbstractItemView)
import vtk

import hutia_kin as K
import hutia_assembly as A
import hutia_model as M

RED = (0.9, 0.12, 0.12)


class KinTools:
    def __init__(self, panel):
        self.panel = panel; self.app = panel.app; self.frames = []; self.k = 0; self.cur = None; self.hits = {}
        g = QGroupBox("기구학 — 조인트 · 구동 · 움직이며 간섭"); gl = QGridLayout(g)
        self.type = QComboBox(); self.type.setObjectName("kin_type")
        for t, n in K.TYPES.items():
            self.type.addItem(n, t)
        self.type.setToolTip("조인트 종류 — 회전 · 미끄럼 · 원통 · 나사는 부품을, 기어 · 랙은 조인트 둘을 묶습니다")
        gl.addWidget(self.type, 0, 0)
        self.num = QDoubleSpinBox(); self.num.setObjectName("kin_num"); self.num.setRange(-1000, 1000); self.num.setDecimals(3); self.num.setValue(1.0)
        self.num.setToolTip("나사: 피치(mm/바퀴) · 기어: 비율(따라감/구동, 맞물리면 −잇수1/잇수2) · 랙: 피니언 반지름(mm)")
        gl.addWidget(self.num, 0, 1)
        for c, (key, txt, tip, fn) in enumerate((
                ("kin_add", "조인트 추가", "조인트 추가 — ① 종류 고르기 ② 기준 부품 · 움직일 부품을 차례로(하나면 바닥 기준, 원통 면을 고르면 그 축) ③ 이 단추 · 기어 · 랙은 목록에서 조인트 둘", self.add),
                ("kin_auto", "자동 회전", "자동 회전 — ① 돌 부품(스크류 등) 고르기 ② 이 단추: 가장 넓은 원통 축 둘레 회전 + 끼움으로 매달린 부품 같이", self.auto),
                ("kin_del", "지우기", "조인트 지우기 — ① 목록에서 조인트 고르기 ② 이 단추", self.delete))):
            b = QPushButton(txt); b.setObjectName(key); b.setToolTip(tip); b.clicked.connect(lambda _=False, f=fn: f()); gl.addWidget(b, 0, 2 + c)
        self.lst = QListWidget(); self.lst.setObjectName("kin_list"); self.lst.setSelectionMode(QAbstractItemView.ExtendedSelection); self.lst.setMaximumHeight(90)
        gl.addWidget(self.lst, 1, 0, 1, 5)
        self.v0 = QDoubleSpinBox(); self.v0.setObjectName("kin_from"); self.v0.setRange(-36000, 36000); self.v0.setToolTip("구동 시작 값(° · mm)")
        self.v1 = QDoubleSpinBox(); self.v1.setObjectName("kin_to"); self.v1.setRange(-36000, 36000); self.v1.setValue(360.0); self.v1.setToolTip("구동 끝 값(° · mm)")
        self.steps = QSpinBox(); self.steps.setObjectName("kin_steps"); self.steps.setRange(1, 720); self.steps.setValue(12); self.steps.setToolTip("칸 수 — 칸마다 간섭을 잽니다")
        gl.addWidget(self.v0, 2, 0); gl.addWidget(self.v1, 2, 1); gl.addWidget(self.steps, 2, 2)
        for c, (key, txt, tip, fn) in enumerate((
                ("kin_run", "구동", "구동 — ① 목록에서 움직일 조인트 고르기 ② 시작 · 끝 · 칸 수 ③ 이 단추: 칸마다 움직이고 새 간섭은 빨강", self.run),
                ("kin_home", "처음 자리", "처음 자리 — 구동을 멈추고 그림을 처음 자리로", self.home))):
            b = QPushButton(txt); b.setObjectName(key); b.setToolTip(tip); b.clicked.connect(lambda _=False, f=fn: f()); gl.addWidget(b, 2, 3 + c)
        self.state = QLabel(""); self.state.setObjectName("kin_state"); self.state.setWordWrap(True); gl.addWidget(self.state, 3, 0, 1, 5)
        self.hl = QListWidget(); self.hl.setObjectName("kin_hits"); self.hl.setMaximumHeight(90); gl.addWidget(self.hl, 4, 0, 1, 5)
        self.timer = QTimer(panel); self.timer.setInterval(0); self.timer.timeout.connect(self._tick)
        lay = panel.layout(); lay.insertWidget(max(0, lay.count() - 1), g)
        self.box = g; self.fill()

    # ───────── 조인트 ─────────
    def _say(self, s):
        self.state.setText(s); self.app.statusBar().showMessage(s)

    def fill(self):
        self.lst.clear()
        for j in K.kin(self.app.doc)["joints"]:
            it = QListWidgetItem(K.describe(j)); it.setData(Qt.UserRole, j["id"]); self.lst.addItem(it)

    def _sel_joints(self):
        return [it.data(Qt.UserRole) for it in self.lst.selectedItems()]

    def _axis_of(self, pi, face=None):
        a = self.app; raw = a.built[pi][0]; pl = a.doc["parts"][pi]
        if face is not None:
            f = raw.val().Faces()[face]
            if f.geomType() == "CYLINDER":
                from OCP.BRepAdaptor import BRepAdaptor_Surface
                ax = BRepAdaptor_Surface(f.wrapped).Cylinder().Axis(); p, d = ax.Location(), ax.Direction()
                return M.to_world(pl["placement"], (p.X(), p.Y(), p.Z())), M.mat_vec(M.rot_matrix(pl["placement"]), (d.X(), d.Y(), d.Z()))
        p, d = A._axis(M.placed(pl, raw))
        return (p.x, p.y, p.z), (d.x, d.y, d.z)

    def add(self, type=None, base=None, move=None, o=None, d=None, j1=None, j2=None, value=None):
        """시험 · 말 명령도 쓰는 길: 값을 주면 고르기 대신 그것을."""
        a = self.app; t = type or self.type.currentData(); v = self.num.value() if value is None else value
        if t in ("gear", "rack"):
            js = [j1, j2] if j1 else self._sel_joints()
            if len(js) != 2:
                self._say("기어 · 랙은 목록에서 조인트 둘(구동 → 따라감)을 고르세요"); return None
            kw = {"ratio": v} if t == "gear" else {"r": v}
            j = K.add_joint(a.doc, t, j1=js[0], j2=js[1], **kw)
        else:
            if move is None:
                parts = []
                for pi, kind, idx in a.sel_items:
                    if not parts or parts[-1][0] != pi:
                        parts.append((pi, idx if kind == "face" else None))
                if not parts:
                    self._say("부품을 고르세요(기준 → 움직일, 하나면 바닥 기준)"); return None
                mv = parts[-1]; bs = parts[-2] if len(parts) > 1 else None
                move = a.doc["parts"][mv[0]]["name"]; base = a.doc["parts"][bs[0]]["name"] if bs else None
                if o is None:
                    o, d = self._axis_of(mv[0], mv[1])
            elif o is None:
                o, d = self._axis_of(A._idx(a.doc, move))
            kw = {"pitch": v} if t == "screw" else {}
            j = K.add_joint(a.doc, t, base=base, move=move, o=o, d=d, **kw)
        self.fill(); self._say("조인트 추가: " + K.describe(j))
        return j

    def auto(self, name=None):
        a = self.app
        if name is None:
            if not a.sel_items:
                self._say("돌 부품(스크류 등)을 고르세요"); return None
            name = a.doc["parts"][a.sel_items[-1][0]]["name"]
        j = K.auto_revolute(a.doc, a.built, name); self.fill()
        self._say(f"자동 회전 {j['id']}: {name} + 같이 움직임 {len(j['follow'])}개 — " + ", ".join(j["follow"]))
        return j

    def delete(self):
        ids = set(self._sel_joints())
        if not ids:
            self._say("지울 조인트를 목록에서 고르세요"); return 0
        ks = K.kin(self.app.doc)
        ks["joints"] = [j for j in ks["joints"] if j["id"] not in ids and j.get("j1") not in ids and j.get("j2") not in ids]
        self.fill(); self._say(f"조인트 {len(ids)}개 지움"); return len(ids)

    # ───────── 구동 ─────────
    def run(self, jid=None, v0=None, v1=None, steps=None, sync=False):
        """구동 명령. sync=True 면 끝까지 돌리고 칸 결과를 돌려준다(시험 · 말 명령)."""
        a = self.app; jid = jid or (self._sel_joints() or [None])[0]
        j = K.joint(a.doc, jid) if jid else None
        if j is None or j["type"] not in K.MOTOR:
            self._say("구동할 조인트(회전 · 미끄럼 · 원통 · 나사)를 목록에서 고르세요"); return None
        self.timer.stop()
        self.cur = {"jid": jid, "v0": self.v0.value() if v0 is None else v0, "v1": self.v1.value() if v1 is None else v1,
                    "n": self.steps.value() if steps is None else steps}
        self._say(f"구동 {jid}: 처음 자리 겹침 재는 중…"); self.app.repaint()
        self.base = K.home_hits(a.doc, a.built); self.k = 0; self.frames = []; self.hits = {}; self.hl.clear()
        if sync:
            while self._tick():
                pass
            return self.frames
        self.timer.start(); return True

    def _tick(self):
        c = self.cur
        if c is None or self.k > c["n"]:
            self.timer.stop(); return False
        a = self.app; v = c["v0"] + (c["v1"] - c["v0"]) * self.k / c["n"]
        T = K.pose_T(a.doc, {c["jid"]: v}); pls = K.pose(a.doc, {c["jid"]: v})
        hits = K.clashes(a.doc, a.built, pls, self.base)
        self.frames.append({"v": v, "pls": pls, "hits": hits, "T": T})
        self.show(T, {n for h in hits for n in h[:2]})
        unit = "mm" if K.joint(a.doc, c["jid"])["type"] == "prismatic" else "°"
        if hits:
            self.hits[v] = hits
            it = QListWidgetItem(f"{v:.1f}{unit}: " + ", ".join(f"{x} ↔ {y} 깊이 {dd:.2f} mm" for x, y, dd in hits)); it.setForeground(Qt.red); self.hl.addItem(it)
        self._say(f"구동 {c['jid']} {v:.1f}{unit} ({self.k}/{c['n']}) · 움직이는 부품 {len(pls)}개 · " + (f"간섭 {len(hits)}짝(빨강)" if hits else "새 간섭 없음"))
        self.k += 1
        if self.k > c["n"]:
            self.timer.stop()
            self._say(f"구동 {c['jid']} 끝 — {c['n']}칸 중 간섭 난 칸 {len(self.hits)}개")
            return False
        return True

    def show(self, T, red=()):
        """그림만 옮긴다 — 움직이는 부품 액터에 4×4 움직임(문서 자리는 그대로)."""
        a = self.app; names = [p["name"] for p in a.doc["parts"]]
        for act, info in a.pick_index.items():
            n = names[info[0]] if 0 <= info[0] < len(names) else None
            m = T.get(n) if n else None
            if m is not None and not hasattr(act, "_kin_base"):   # 2차에서 바로잡음: 자리를 액터 변환으로 단 부품(H410 STEP 부품)은
                ut = act.GetUserTransform()                        # 그 변환을 지우면 자기 원점으로 떨어진다 → 처음 변환을 기억해 움직임 × 처음
                act._kin_base = None if ut is None else np.array([[ut.GetMatrix().GetElement(r, c) for c in range(4)] for r in range(4)])
            if hasattr(act, "_kin_base"):
                b = act._kin_base; mm = np.asarray(m) if m is not None else np.eye(4)
                full = mm if b is None else mm @ b
                if b is None and m is None:
                    act.SetUserTransform(None)
                else:
                    tf = vtk.vtkTransform(); tf.SetMatrix([float(x) for x in full.ravel()]); act.SetUserTransform(tf)
            if info[1] == "face":
                col = getattr(act, "_kin_col", None)
                if col is None:
                    col = act.GetProperty().GetColor(); act._kin_col = col
                act.GetProperty().SetColor(*(RED if n in red else col))
        a.rw.Render()

    def home(self):
        self.timer.stop(); self.cur = None; self.show({}, ()); self._say("처음 자리")


def install(panel):
    panel.kin = KinTools(panel)
    a = panel.app; fill0 = getattr(a, "fill_tree", None)
    if fill0 is not None:   # 문서를 새로 열면 조인트 목록도
        def fill_tree():
            fill0(); panel.kin.fill()
        a.fill_tree = fill_tree
    try:   # 2차: 구속→조인트 · 한계 · 법칙 구동 · 결과 · 영상(hutia_kin2_ui)
        import hutia_kin2_ui
        hutia_kin2_ui.install(panel.kin)
    except Exception as e:
        a.statusBar().showMessage(f"기구학 2 묶음을 못 붙임: {e}")
    return panel.kin
