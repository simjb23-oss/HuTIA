# 휴티아 조립 작업대 화면 — 담당: 김호철 2026-12-10. 새 파일(앱 hutia_app.py 는 고치지 않음 — install(앱) 한 줄로 붙는다).
#   부품 넣기      STEP · .hutia(부품 여러 개) · 새 부품. 넣은 부품은 기존 조립 오른쪽에 놓는다.
#   구속 도구 줄   일치 · 접촉 · 거리 · 각도 — 단추를 누르고 화면에서 면 두 개(기준 → 움직일)를 누르면 건다.
#                  일치: 평면은 같은 평면(마주 보면 맞닿음), 원통 둘이면 같은 축. 거리: 값 칸만큼 띄움. 각도: Z 둘레 값 칸만큼.
#   나침반         [나침반] 을 켜고 부품을 고르면 그 부품 가운데에 X · Y · Z 화살표가 선다. 화살표를 끌면 그 축으로 옮긴다(놓으면 다시 맞춤).
#   간섭           구속 · 옮기기를 할 때마다 움직인 부품의 겹침을 바로 재서 겹친 부품을 빨갛게, 목록에 적는다. [전체 간섭] 은 모든 짝.
#   BOM 창         hutia_plm.bom + 분해 순서 · 방향(hutia_asm_ctx.plm_pack) — [PLM 에 묶기] 로 변경 기록에 남기고 [엑셀] 로 내보낸다.
#   조립 안 새 부품 [새 부품] → 옆 부품의 평평한 면(먼저 골라 두거나 누르면) → 새 부품에 그 면을 따르는 기준면(hutia_asm_ctx.link_face
#                  파라미터 refN_* 를 식으로)을 만들고 위 탭을 「부품 설계」로 바꿔 그 기준면에 스케치를 연다(바탕에 옆 부품 선).
#                  상태 줄 [조립으로 돌아가기](또는 「조립」 탭)로 돌아와 새 부품 간섭을 바로 잰다. 옆 부품이 움직이면 따라온다.
#   분해도         [분해도] 한 번에 펼치고 다시 누르면 접는다 — hutia_asm_ext.disassembly 의 빼는 순서대로 한 부품씩(접을 땐 거꾸로).
#   끌어 놓기      탐색기의 STEP · .hutia, 왼쪽 부품 라이브러리의 틀을 3D 화면에 끌어 놓으면 놓은 자리에 넣는다
#                  (부품 면 위에 놓으면 그 위에 얹고, 빈 곳이면 바닥 높이 평면 위 그 자리).
# 붙이기(앱): try: import hutia_asm_ui as AU; self.asm_panel = AU.install(self)
#             except ImportError: self.asm_panel = None
import copy
import math
import os
import time

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton, QDoubleSpinBox, QListWidget, QListWidgetItem,
    QDialog, QTableWidget, QTableWidgetItem, QFileDialog, QDockWidget, QHeaderView, QGroupBox, QCheckBox, QMessageBox
)
from PySide6.QtCore import Qt, QObject, QEvent, Signal, QTimer
from PySide6.QtWidgets import QAbstractItemView

import vtk
import cadquery as cq

import hutia_model as M
import hutia_assembly as A
import hutia_asm_ext as X
import hutia_asm_ctx as C

RED = (0.9, 0.12, 0.12)
AXES = {"X": ((1, 0, 0), (0.85, 0.15, 0.15)), "Y": ((0, 1, 0), (0.15, 0.65, 0.2)), "Z": ((0, 0, 1), (0.15, 0.35, 0.9))}
MATES = [("coin", "일치", "두 면을 한 평면에(마주 보면 맞닿음) · 원통 둘이면 같은 축"), ("contact", "접촉", "두 면이 마주 보며 닿게"),
         ("dist", "거리", "두 면 사이를 값 칸만큼 띄움"), ("angle", "각도", "Z 둘레 돌림을 기준 부품 + 값 칸")]
DROP_EXT = (".step", ".stp", ".hutia")
LIB_MIME = "application/x-hutia-lib"   # 부품 라이브러리 틀 이름(끌어 놓기)


class _DragFilter(QObject):
    """3D 창 마우스 — 나침반 화살표를 누르면 끌기를 가로챈다(아니면 원래대로 화면 돌리기 · 고르기)."""
    def __init__(self, panel):
        super().__init__(panel); self.p = panel

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t in (QEvent.DragEnter, QEvent.DragMove):
            if self.p._drop_what(ev) is not None:
                ev.setDropAction(Qt.CopyAction); ev.accept(); return True
            return False
        if t == QEvent.Drop:
            w = self.p._drop_what(ev)
            if w is None:
                return False
            ev.setDropAction(Qt.CopyAction); ev.accept()
            pos = ev.position(); QTimer.singleShot(0, lambda: self.p.drop(w, pos)); return True
        if t == QEvent.MouseButtonPress and ev.button() == Qt.LeftButton:
            return self.p._drag_start(ev.position())
        if t == QEvent.MouseMove and self.p._drag is not None:
            self.p._drag_move(ev.position()); return True
        if t == QEvent.MouseButtonRelease and ev.button() == Qt.LeftButton and self.p._drag is not None:
            self.p._drag_end(); return True
        return False


class AsmPanel(QWidget):
    changed = Signal()

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.mode = None          # 구속 기다림: "coin" | "contact" | "dist" | "angle"
        self.picks = []           # [(부품 번호, 면 번호)]
        self.red = set()          # 빨갛게 칠할 부품 번호
        self.hits = []            # 마지막 간섭 줄
        self.compass_on = False; self.compass_part = None; self.compass_actors = {}; self._drag = None
        self.ctx_wait = False; self.ctx_part = None; self._back_bar = None     # 조립 안 새 부품
        self.exp_offs = {}; self.exp_order = []; self.exp_T = 0.0; self.exp_on = False; self._anim = None; self.anim_log = []; self.trail_actors = []
        self._timer = QTimer(self); self._timer.setInterval(30); self._timer.timeout.connect(self._tick)
        lay = QVBoxLayout(self); lay.setContentsMargins(6, 6, 6, 6)
        g = QGroupBox("부품 넣기"); hl = QHBoxLayout(g)
        for key, txt, fn in (("ins_step", "STEP", self.insert_step), ("ins_hutia", ".hutia", self.insert_hutia), ("ins_new", "새 부품", self.insert_new)):
            b = QPushButton(txt); b.setObjectName(key); b.clicked.connect(lambda _=False, f=fn: f()); hl.addWidget(b)
            if key == "ins_new":
                b.setToolTip("조립 안에서 새 부품 — 옆 부품의 평평한 면을 고르고 누르면 그 면에 스케치를 엽니다")
        lay.addWidget(g)
        g = QGroupBox("구속"); gl = QGridLayout(g)
        self.btn = {}
        for k, (key, txt, tip) in enumerate(MATES):
            b = QPushButton(txt); b.setObjectName("mate_" + key); b.setToolTip(tip); b.setCheckable(True)
            b.clicked.connect(lambda _=False, m=key: self.start_mate(m)); gl.addWidget(b, 0, k); self.btn[key] = b
        gl.addWidget(QLabel("값(mm · °)"), 1, 0)
        self.val = QDoubleSpinBox(); self.val.setRange(-10000, 10000); self.val.setDecimals(3); self.val.setValue(5.0); self.val.setObjectName("mate_val")
        gl.addWidget(self.val, 1, 1, 1, 2)
        self.strict = QCheckBox("겹치면 취소"); self.strict.setObjectName("mate_strict"); gl.addWidget(self.strict, 1, 3)
        self.hint = QLabel("단추를 누르고 면 두 개(기준 → 움직일)를 누르세요"); self.hint.setWordWrap(True); gl.addWidget(self.hint, 2, 0, 1, 4)
        self.mlist = QListWidget(); self.mlist.setObjectName("mate_list"); self.mlist.setMaximumHeight(130)
        self.mlist.setToolTip("구속 목록 — 고르고 [값 고치기] · [지우기]. 왼쪽 트리 「조립 구속」 을 두 번 눌러도 여기서 골라집니다")
        gl.addWidget(self.mlist, 3, 0, 1, 4)
        for k, (key, txt, fn) in enumerate((("mate_fix", "고정", self.fix_part), ("mate_edit", "값 고치기", self.edit_mate),
                                             ("mate_del", "지우기", self.delete_mate), ("mate_unfix", "고정 풀기", self.unfix_part))):
            b = QPushButton(txt); b.setObjectName(key); b.clicked.connect(lambda _=False, f=fn: f()); gl.addWidget(b, 4, k)
        lay.addWidget(g)
        g = QGroupBox("옮기기"); gl = QGridLayout(g)
        self.cbtn = QPushButton("나침반"); self.cbtn.setObjectName("compass"); self.cbtn.setCheckable(True); self.cbtn.clicked.connect(self.toggle_compass)
        self.cbtn.setToolTip("부품을 고르면 X · Y · Z 화살표가 섭니다 — 화살표를 끌어 옮기세요"); gl.addWidget(self.cbtn, 0, 0)
        gl.addWidget(QLabel("한 칸"), 0, 1)
        self.snap = QDoubleSpinBox(); self.snap.setRange(0, 1000); self.snap.setValue(1.0); self.snap.setObjectName("snap"); gl.addWidget(self.snap, 0, 2)
        for k, (ax, sg) in enumerate((("X", -1), ("X", 1), ("Y", -1), ("Y", 1), ("Z", -1), ("Z", 1))):
            b = QPushButton(f"{'−' if sg < 0 else '+'}{ax}"); b.setObjectName(f"nudge_{ax}{'m' if sg < 0 else 'p'}")
            b.clicked.connect(lambda _=False, a=ax, s=sg: self.nudge(a, s)); gl.addWidget(b, 1 + k // 3, k % 3)
        self.ebtn = QPushButton("분해도"); self.ebtn.setObjectName("explode"); self.ebtn.setCheckable(True)
        self.ebtn.setToolTip("누르면 빼는 순서대로 펼치고, 다시 누르면 거꾸로 접습니다"); self.ebtn.clicked.connect(lambda _=False: self.explode())
        gl.addWidget(self.ebtn, 3, 0)
        gl.addWidget(QLabel("벌림 틈"), 3, 1)
        self.egap = QDoubleSpinBox(); self.egap.setRange(0, 500); self.egap.setValue(10.0); self.egap.setObjectName("explode_gap"); gl.addWidget(self.egap, 3, 2)
        lay.addWidget(g)
        g = QGroupBox("간섭 · BOM"); vl = QVBoxLayout(g); hl = QHBoxLayout()
        b = QPushButton("전체 간섭"); b.setObjectName("interf_all"); b.clicked.connect(self.check_all); hl.addWidget(b)
        b = QPushButton("빨강 지우기"); b.setObjectName("interf_clear"); b.clicked.connect(self.clear_red); hl.addWidget(b)
        b = QPushButton("BOM 창"); b.setObjectName("bom"); b.clicked.connect(self.open_bom); hl.addWidget(b)
        vl.addLayout(hl)
        self.lst = QListWidget(); self.lst.setObjectName("hits"); vl.addWidget(self.lst)
        lay.addWidget(g, 1)
        self.filter = _DragFilter(self); app.vtkw.installEventFilter(self.filter); app.vtkw.setAcceptDrops(True)

    # ───────── 도움 ─────────
    def _say(self, s):
        self.hint.setText(s); self.app.statusBar().showMessage(s)

    def _raw(self, pi):
        return self.app.built[pi][0]

    def _rebuild(self):
        self.app.rebuild_all()

    # ───────── 부품 넣기 ─────────
    def _right_of(self):
        xs = [M.placed(p, b[0]).val().BoundingBox().xmax for p, b in zip(self.app.doc["parts"], self.app.built) if b[0] is not None and not p.get("hidden")]
        return (max(xs) + 20.0) if xs else 0.0

    def insert_parts(self, parts, params=()):
        """부품 목록을 조립에 넣는다(이름이 겹치면 뒤에 번호). 넣은 부품 번호들."""
        a = self.app; a.push_undo(); x0 = self._right_of(); names = {p["name"] for p in a.doc["parts"]}
        have = {r["name"] for r in a.doc.get("params", [])}
        a.doc.setdefault("params", []).extend(copy.deepcopy(r) for r in params if r["name"] not in have)
        out = []
        for p in parts:
            p = copy.deepcopy(p); nm, k = p["name"], 2
            while p["name"] in names:
                p["name"] = f"{nm}.{k}"; k += 1
            names.add(p["name"]); p["placement"] = {**p.get("placement", {}), "x": x0 + float(p.get("placement", {}).get("x", 0.0))}
            a.doc["parts"].append(p); out.append(len(a.doc["parts"]) - 1)
        self._rebuild(); self._say(f"부품 {len(out)}개를 넣었습니다 — 구속 단추로 자리를 잡으세요")
        return out

    def insert_hutia(self, path=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "부품 넣기", "", "휴티아 (*.hutia)")
        if not path:
            return []
        d = M.load(path); base = os.path.dirname(path)
        for p in d["parts"]:
            for f in p["features"]:
                if f["type"] == "step" and not os.path.isabs(f["params"].get("path", "")):
                    f["params"]["path"] = os.path.join(base, f["params"]["path"])
        return self.insert_parts(d["parts"], d.get("params", []))

    def insert_step(self, path=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "STEP 넣기", "", "STEP (*.step *.stp)")
        if not path:
            return []
        p = M.new_part(os.path.splitext(os.path.basename(path))[0])
        p["features"].append({"id": "f1", "type": "step", "name": "STEP 원본", "params": {"path": path}, "op": "union", "suppressed": False})
        return self.insert_parts([p])

    def insert_new(self):
        """[새 부품] — 고른 평평한 면이 있으면 바로, 없으면 면을 누를 때까지 기다린다(다시 누르면 취소)."""
        a = self.app
        faces = [q for q in a.sel_items if q[1] == "face"]
        if faces:
            return self.new_in_context(faces[-1][0], faces[-1][2])
        self.ctx_wait = not self.ctx_wait
        self._say("조립 안 새 부품: 참조할 옆 부품의 평평한 면을 누르세요" if self.ctx_wait else "새 부품을 취소했습니다")
        if self.ctx_wait and a.pick_mode != "face":
            a.set_pick("face")
        return None

    def _ref_id(self):
        have = {r["name"] for r in self.app.doc.get("params", [])} | {L["id"] for p in self.app.doc["parts"] for L in p.get("ctx") or []}
        k = 1
        while f"ref{k}" in have or f"ref{k}_cx" in have:
            k += 1
        return f"ref{k}"

    def new_in_context(self, src_pi, fidx, sketch=True):
        """옆 부품 src_pi 의 fidx 번 면을 참조하는 새 부품 — 그 면을 따르는 기준면을 만들고 부품 설계 탭에서 스케치를 연다."""
        a = self.app; self.ctx_wait = False
        src = a.doc["parts"][src_pi]; f = M.placed(src, self._raw(src_pi)).val().Faces()[fidx]
        if f.geomType() != "PLANE":
            self._say(f"평평한 면을 골라 주세요(지금은 {f.geomType()})"); return None
        n = f.normalAt(f.Center()); nv = (n.x, n.y, n.z); ax = max(range(3), key=lambda k: abs(nv[k]))
        if abs(nv[ax]) < 0.999:
            self._say("지금은 X · Y · Z 축에 바로 선 평면만 참조할 수 있습니다 — 다른 면을 고르세요"); return None
        base, key = {2: ("XY", "cz"), 1: ("XZ", "cy"), 0: ("YZ", "cx")}[ax]
        zd = M.BASE_PLANES[base][2][ax]                     # 기본 평면 법선의 그 축 성분(±1)
        a.push_undo()
        names = {p["name"] for p in a.doc["parts"]}; k = len(a.doc["parts"]) + 1
        while f"부품.{k}" in names:
            k += 1
        p = C.new_in_context(a.doc, f"부품.{k}"); pi = len(a.doc["parts"]) - 1
        lid = self._ref_id(); C.link_face(a.doc, a.built, p, lid, src["name"], fidx)
        d = M.new_feature(p, "datum", base=base, offset=f"={'-' if zd < 0 else ''}{lid}_{key}", angle=180.0 if nv[ax] * zd < 0 else 0.0)
        d["name"] = f"{src['name']} 면 참조({lid})"
        self.ctx_part = pi; a.cur_part = pi
        a.rebuild_all()
        a.cur_part = pi; a.sel_feature = (pi, d["id"])
        keys = getattr(a, "wb_keys", [])
        if "wb_part" in keys:
            a.tabs.setCurrentIndex(keys.index("wb_part"))
        self._show_back()
        self._say(f"{p['name']}: {src['name']} 면을 참조한 기준면에 스케치합니다 — 다 되면 [조립으로 돌아가기]")
        if sketch:
            a._start_sketch(d["id"])
        return pi

    def _show_back(self):
        self._drop_back()
        bar = QWidget(); hl = QHBoxLayout(bar); hl.setContentsMargins(0, 0, 0, 0)
        hl.addWidget(QLabel(f"<b>조립 안 설계:</b> {self.app.doc['parts'][self.ctx_part]['name']}"))
        b = QPushButton("조립으로 돌아가기"); b.setObjectName("ctx_back"); b.clicked.connect(lambda _=False: self.back_to_asm()); hl.addWidget(b)
        self._back_bar = bar; self.app.statusBar().insertPermanentWidget(0, bar)

    def _drop_back(self):
        if self._back_bar is not None:
            self.app.statusBar().removeWidget(self._back_bar); self._back_bar.deleteLater(); self._back_bar = None

    def back_to_asm(self):
        """조립 안 설계를 마치고 조립 탭으로 — 새 부품 간섭을 바로 잰다."""
        a = self.app; pi, self.ctx_part = self.ctx_part, None; self._drop_back()
        if pi is None:
            return None
        keys = getattr(a, "wb_keys", [])
        if "wb_asm" in keys and a.tabs.currentIndex() != keys.index("wb_asm"):
            a.tabs.setCurrentIndex(keys.index("wb_asm"))
        self._raise()
        if pi < len(a.doc["parts"]):
            a.cur_part = pi
            if self._raw(pi) is not None:
                self._after(pi, f"{a.doc['parts'][pi]['name']} 조립 안 설계 끝")
            else:
                self._say(f"{a.doc['parts'][pi]['name']} 은 아직 모양이 없습니다(스케치 → 돌출)")
        return pi

    def ctx_background(self, pi, fid, bg):
        """스케치 바탕에 옆 부품(참조한 부품)의 모서리 중 그 평면 위에 놓인 것을 더한다."""
        a = self.app; part = a.doc["parts"][pi]
        srcs = {L["src"] for L in part.get("ctx") or []}
        f = next((g for g in part["features"] if g["id"] == fid), None)
        if not srcs or f is None:
            return bg
        try:
            plane = M.get_plane(f["params"]["plane"], part.get("_ctx") or {"planes": {}}, None)
        except Exception:
            return bg
        out = list(bg)
        for j, q in enumerate(a.doc["parts"]):
            if q["name"] not in srcs or self._raw(j) is None:
                continue
            for e in M.placed(q, self._raw(j)).val().Edges():
                pts = [plane.toLocalCoords(e.positionAt(k / 12)) for k in range(13)]
                if all(abs(p.z) < 1e-3 for p in pts):
                    out += [(pts[k].x, pts[k].y, pts[k + 1].x, pts[k + 1].y) for k in range(12)]
        return out

    # ───────── 구속 ─────────
    def start_mate(self, m):
        for k, b in self.btn.items():
            b.setChecked(k == m and self.mode != m)
        self.mode = None if self.mode == m else m; self.picks = []
        if self.mode == "angle":
            self._say("각도: 기준 부품의 면 → 움직일 부품의 면을 누르세요(어느 면이든 됩니다)")
        elif self.mode:
            self._say(f"{dict((k, t) for k, t, _ in MATES)[m]}: 기준 부품의 면을 누르세요")
        else:
            self._say("구속을 취소했습니다")

    def on_pick(self):
        a = self.app
        if self.ctx_wait and a.sel_items and a.sel_items[-1][1] == "face":
            pi, _, idx = a.sel_items[-1]; QTimer.singleShot(0, lambda: self.new_in_context(pi, idx)); return
        if self.compass_on and a.sel_items:
            self.show_compass(a.sel_items[-1][0])
        if not self.mode or not a.sel_items:
            return
        pi, kind, idx = a.sel_items[-1]
        if kind != "face":
            self._say("면을 눌러 주세요(면 고르기 모드)"); return
        if self.picks and self.picks[0][0] == pi:
            self.picks = [(pi, idx)]; self._say("같은 부품입니다 — 기준 면을 바꿨습니다. 움직일 부품의 면을 누르세요"); return
        self.picks.append((pi, idx))
        if len(self.picks) == 1:
            self._say(f"기준: {a.doc['parts'][pi]['name']} 면 {idx + 1} — 움직일 부품의 면을 누르세요")
            return
        QTimer.singleShot(0, self.apply_mate)

    def apply_mate(self):
        """고른 두 면(기준, 움직일)으로 구속을 걸고 간섭을 바로 잰다."""
        a = self.app; (b, fb), (m, fm) = self.picks[:2]; mode = self.mode; self.picks = []
        tb, nb = _face_info(M.placed(a.doc["parts"][b], self._raw(b)), fb)
        tm, nm = _face_info(M.placed(a.doc["parts"][m], self._raw(m)), fm)
        kw = {"base_ref": M.face_ref(self._raw(b), fb), "move_ref": M.face_ref(self._raw(m), fm)}
        v = float(self.val.value())
        if mode == "angle":
            kind, kw = "angle", {"angle": v}
        elif tb == "CYLINDER" and tm == "CYLINDER" and mode == "coin":
            kind = "coaxial"
        elif nb is None or nm is None:
            self._say("일치 · 접촉 · 거리는 평면 둘(일치는 원통 둘도)을 골라야 합니다 — 다시 고르세요"); return None
        else:
            facing = nb.dot(nm) < 0
            if mode == "contact" and not facing:
                self._say("접촉은 두 면이 마주 봐야 합니다 — 같은 쪽을 보면 일치를 쓰세요"); return None
            kind = "contact" if facing else "flush"
            kw["gap"] = v if mode == "dist" else 0.0
        bn, mn = a.doc["parts"][b]["name"], a.doc["parts"][m]["name"]
        a.push_undo()
        try:
            r = C.mate_checked(a.doc, a.built, kind, bn, mn, env=a.env, strict=self.strict.isChecked(), **kw)
        except Exception as e:
            a.undo_stack.pop(); self._say(f"구속을 못 걸었습니다: {e}"); return None
        for bt in self.btn.values():
            bt.setChecked(False)
        self.mode = None
        self._after(m, f"{A.MATE_TYPES.get(kind, kind)} {bn} ← {mn}" + (" · 겹쳐서 취소함" if r["undone"] else "")
                    + (f" · 오류 {list(r['errors'].values())[0]}" if r["errors"] else ""))
        return r

    def _after(self, moved, what):
        """다시 그리고, 움직인 부품과 겹친 부품을 빨갛게 · 목록에."""
        a = self.app; names = [p["name"] for p in a.doc["parts"]]
        self._explode_reset()
        self._rebuild()
        hits = C._hits(a.doc, a.built, moved, 0.3)
        self.hits = [(names[moved], h) for h in hits]
        over = [h for h in hits if h["kind"] == "겹침"]
        self.red = ({moved} | {names.index(h["with"]) for h in over}) if over else set()
        self._list(); self.paint()
        self._say(what + (f" — 겹침 {len(over)}곳(빨강)" if over else " — 겹침 없음"))
        self.changed.emit()

    def _list(self):
        self.lst.clear()
        for a_, h in self.hits:
            it = QListWidgetItem(f"{a_} ↔ {h['with']}: {h['kind']}" + (f" {h['vol']:.2f} mm³" if h["kind"] == "겹침" else f" 틈 {h['gap']}"))
            if h["kind"] == "겹침":
                it.setForeground(Qt.red)
            self.lst.addItem(it)

    def paint(self):
        """빨강 부품 · 나침반을 화면에(앱이 다시 그린 뒤에도 불린다)."""
        a = self.app
        for act, info in a.pick_index.items():
            if info[1] == "face" and info[0] in self.red:
                act.GetProperty().SetColor(*RED)
        if self.compass_on and self.compass_part is not None:
            self._draw_compass()
        if self.exp_T > 0:
            self._apply_explode(self.exp_T)
        a.rw.Render()

    def check_all(self):
        a = self.app; names = [p["name"] for p in a.doc["parts"]]
        rows = X.clearance(a.doc, a.built, min_gap=0.3)
        self.hits = [(r["a"], {"with": r["b"], "kind": r["kind"], "gap": r["gap"], "vol": r["vol"]}) for r in rows]
        self.red = {names.index(n) for r in rows if r["kind"] == "겹침" for n in (r["a"], r["b"])}
        self._list(); a.refresh_view()
        self._say(f"전체 간섭: 겹침 {sum(r['kind'] == '겹침' for r in rows)}짝 · 틈 부족 {sum(r['kind'] == '틈 부족' for r in rows)} · 맞닿음 {sum(r['kind'] == '맞닿음' for r in rows)}")
        return rows

    def clear_red(self):
        self.red, self.hits = set(), []; self.lst.clear(); self.app.refresh_view()

    # ───────── 구속 목록 · 고정 · 고치기 · 지우기 ─────────
    def fill_mates(self):
        a = self.app; cur = self.mlist.currentRow(); self.mlist.clear()
        errs = getattr(a, "mate_errs", {}) or {}
        for k, m in enumerate(a.doc.get("mates", [])):
            try:
                txt = A.describe(m)
            except Exception:
                txt = f"{m['type']}: {m.get('base')} ← {m.get('move')}"
            it = QListWidgetItem(f"{k + 1}. {txt}")
            if k in errs:
                it.setForeground(Qt.red); it.setToolTip("오류: " + str(errs[k]))
            self.mlist.addItem(it)
        if 0 <= cur < self.mlist.count():
            self.mlist.setCurrentRow(cur)

    def _sel_part(self):
        a = self.app
        if a.sel_items:
            return a.sel_items[-1][0]
        return self.compass_part if self.compass_part is not None else a.cur_part

    def fix_part(self, pi=None):
        """고른 부품을 고정(고정 구속) — 구속을 풀 때 움직이지 않는 기준."""
        a = self.app; pi = self._sel_part() if pi is None else pi; nm = a.doc["parts"][pi]["name"]
        if any(m["type"] == "fix" and m["move"] == nm for m in a.doc.get("mates", [])):
            self._say(f"{nm} 은 이미 고정입니다"); return None
        a.push_undo(); m = A.add(a.doc, "fix", None, nm); self._rebuild(); self.fill_mates(); self._say(f"{nm} 고정")
        return m

    def unfix_part(self, pi=None):
        a = self.app; pi = self._sel_part() if pi is None else pi; nm = a.doc["parts"][pi]["name"]
        ks = [k for k, m in enumerate(a.doc.get("mates", [])) if m["type"] == "fix" and m["move"] == nm]
        if not ks:
            self._say(f"{nm} 은 고정이 아닙니다"); return 0
        a.push_undo(); a.doc["mates"] = [m for k, m in enumerate(a.doc["mates"]) if k not in ks]; self._rebuild(); self.fill_mates()
        self._say(f"{nm} 고정 풀기"); return len(ks)

    def edit_mate(self, k=None, value=None):
        """고른 구속의 값(거리 gap · 각도 angle)을 값 칸으로 바꾸고 다시 맞춘다 — 간섭도 바로."""
        a = self.app; k = self.mlist.currentRow() if k is None else k
        ms = a.doc.get("mates", [])
        if not 0 <= k < len(ms):
            self._say("고칠 구속을 목록에서 고르세요"); return None
        m = ms[k]; v = float(self.val.value()) if value is None else value
        if m["type"] == "fix":
            self._say("고정에는 값이 없습니다"); return None
        a.push_undo()
        m["angle" if m["type"] == "angle" else "gap"] = v
        mv = A._idx(a.doc, m["move"])
        self._after(mv, f"{k + 1}번 구속 값 {v:g} 로"); self.mlist.setCurrentRow(k)
        return m

    def delete_mate(self, k=None):
        a = self.app; k = self.mlist.currentRow() if k is None else k
        ms = a.doc.get("mates", [])
        if not 0 <= k < len(ms):
            self._say("지울 구속을 목록에서 고르세요"); return None
        a.push_undo(); m = ms.pop(k); self._rebuild(); self.fill_mates()
        self._say(f"{k + 1}번 구속 지움 — {m['type']} {m.get('base') or ''} ← {m['move']}"); return m

    def tree_pick(self, item, _col=0):
        """트리 「조립 구속」 줄을 두 번 누르면 이 목록에서 골라 앞으로."""
        d = item.data(0, Qt.UserRole)
        if d and d[0] == "mate":
            self.mlist.setCurrentRow(d[2]); self._raise(); self._say(f"{d[2] + 1}번 구속 — 값 칸을 바꾸고 [값 고치기] 또는 [지우기]")

    def _raise(self):
        dk = getattr(self.app, "dock_asm", None)
        if dk is not None:
            dk.show(); dk.raise_()

    # ───────── 옮기기 · 나침반 ─────────
    def nudge(self, ax, sg):
        a = self.app; pi = self.compass_part if self.compass_part is not None else a.cur_part
        a.push_undo(); a.doc["parts"][pi]["placement"][ax.lower()] += sg * float(self.snap.value() or 1.0)
        self._after(pi, f"{a.doc['parts'][pi]['name']} {ax} {'+' if sg > 0 else '−'}{self.snap.value():g} mm")

    def toggle_compass(self, on=None):
        self.compass_on = bool(self.cbtn.isChecked() if on is None else on); self.cbtn.setChecked(self.compass_on)
        if not self.compass_on:
            self._drop_compass(); self.app.rw.Render(); self._say("나침반 끔")
        else:
            self.show_compass(self.app.cur_part)

    def show_compass(self, pi):
        self.compass_part = pi; self._draw_compass(); self.app.rw.Render()
        self._say(f"나침반: {self.app.doc['parts'][pi]['name']} — 화살표를 끌어 옮기세요")

    def _drop_compass(self):
        for act in self.compass_actors:
            self.app.ren.RemoveActor(act)
        self.compass_actors = {}

    def _center_len(self, pi):
        bb = M.placed(self.app.doc["parts"][pi], self._raw(pi)).val().BoundingBox()
        return (bb.center.x, bb.center.y, bb.center.z), max(bb.DiagonalLength * 0.6, 10.0)

    def _draw_compass(self):
        self._drop_compass()
        pi = self.compass_part
        if pi is None or pi >= len(self.app.built) or self._raw(pi) is None:
            return
        c, L = self._center_len(pi)
        for ax, (d, col) in AXES.items():
            src = vtk.vtkArrowSource(); src.SetTipLength(0.25); src.SetShaftRadius(0.02); src.SetTipRadius(0.07)
            tf = vtk.vtkTransform(); tf.Translate(*c)
            if ax == "Y":
                tf.RotateZ(90)
            elif ax == "Z":
                tf.RotateY(-90)
            tf.Scale(L, L, L)
            m = vtk.vtkPolyDataMapper(); m.SetInputConnection(src.GetOutputPort())
            act = vtk.vtkActor(); act.SetMapper(m); act.SetUserTransform(tf)
            act.GetProperty().SetColor(*col); act.GetProperty().LightingOff()
            self.app.ren.AddActor(act); self.compass_actors[act] = ax

    def _disp(self, p):
        r = self.app.ren; r.SetWorldPoint(p[0], p[1], p[2], 1.0); r.WorldToDisplay(); return r.GetDisplayPoint()[:2]

    def tip(self, ax):
        """화살표 끝 근처(80%)의 화면 점 — 시험 · 도움말용."""
        c, L = self._center_len(self.compass_part); d = AXES[ax][0]
        return self._disp((c[0] + d[0] * L * 0.8, c[1] + d[1] * L * 0.8, c[2] + d[2] * L * 0.8))

    def press_at(self, x, y):
        """화면 점(디스플레이)에서 화살표를 누름 — 맞으면 끌기 시작."""
        a = self.app
        if not self.compass_on or not self.compass_actors:
            return False
        pk = vtk.vtkPropPicker(); pk.PickFromListOn()
        for act in self.compass_actors:
            pk.AddPickList(act)
        if not pk.Pick(x, y, 0, a.ren):
            return False
        ax = self.compass_actors.get(pk.GetActor())
        if ax is None:
            return False
        c, L = self._center_len(self.compass_part)
        self._drag = {"ax": ax, "c": c, "d": 0.0}
        self._drag["t0"] = self._axis_t(x, y)
        return True

    def _axis_t(self, x, y):
        """화면 점(x, y)을 지나는 시선과 끄는 축(부품 가운데 지남)이 가장 가까운 곳의 축 위치(mm) — 마우스를 그대로 따라간다."""
        import numpy as np
        r = self.app.ren; g = self._drag; d = np.array(AXES[g["ax"]][0], float); c = np.array(g["c"], float)
        ends = []
        for z in (0.0, 1.0):
            r.SetDisplayPoint(x, y, z); r.DisplayToWorld(); w_ = r.GetWorldPoint(); ends.append(np.array(w_[:3]) / (w_[3] or 1.0))
        o, u = ends[0], ends[1] - ends[0]; u = u / (np.linalg.norm(u) or 1.0)
        w0 = c - o; b = d.dot(u); den = 1 - b * b
        if den < 1e-9:  # 축을 정면으로 보면 못 끈다
            return 0.0
        return float((b * u.dot(w0) - d.dot(w0)) / den)

    def _drag_start(self, pos):
        a = self.app; s = a.vtkw.devicePixelRatioF()
        return self.press_at(int(round(pos.x() * s)), int(round((a.vtkw.height() - pos.y() - 1) * s)))

    def drag_to(self, x, y):
        """끌기 중 화면 점(x, y 디스플레이)까지 — 축 방향 이동(mm, 한 칸 맞춤)을 돌려준다. 부품 그림만 옮긴다."""
        g = self._drag; a = self.app
        t = self._axis_t(x, y) - g["t0"]
        st = float(self.snap.value() or 0)
        if st > 0:
            t = round(t / st) * st
        g["d"] = t; d = AXES[g["ax"]][0]
        for act, info in a.pick_index.items():
            if info[0] == self.compass_part:
                act.SetPosition(d[0] * t, d[1] * t, d[2] * t)
        for act in self.compass_actors:
            act.SetPosition(d[0] * t, d[1] * t, d[2] * t)
        a.rw.Render(); self._say(f"{g['ax']} {t:+g} mm")
        return t

    def _drag_move(self, pos):
        a = self.app; s = a.vtkw.devicePixelRatioF()
        self.drag_to(int(round(pos.x() * s)), int(round((a.vtkw.height() - pos.y() - 1) * s)))

    def _drag_end(self):
        g, self._drag = self._drag, None; a = self.app; pi = self.compass_part
        if g is None or abs(g["d"]) < 1e-9:
            a.refresh_view(); return 0.0
        a.push_undo(); a.doc["parts"][pi]["placement"][g["ax"].lower()] += g["d"]
        held = any(mt["move"] == a.doc["parts"][pi]["name"] for mt in a.doc.get("mates", []))
        self._after(pi, f"{a.doc['parts'][pi]['name']} {g['ax']} {g['d']:+g} mm 옮김" + (" (구속 방향은 다시 맞춰짐)" if held else ""))
        return g["d"]

    # ───────── 분해도 ─────────
    def _explode_reset(self):
        """문서가 바뀌면 분해 자리를 버리고 접힌 상태로(다음 [분해도] 때 새로 잰다)."""
        if self._timer.isActive():
            self._timer.stop()
        self._anim = None; self.exp_offs, self.exp_order, self.exp_T, self.exp_on = {}, [], 0.0, False
        self._drop_trails()
        if getattr(self, "ebtn", None) is not None:
            self.ebtn.setChecked(False)

    def explode_plan(self):
        """빼는 순서(hutia_asm_ext.disassembly) · 벌린 자리(explode_seq, 벌림 틈 칸)."""
        a = self.app; t0 = time.time()
        seq = X.disassembly(a.doc, a.built)
        offs = X.explode_seq(a.doc, a.built, seq, gap=float(self.egap.value()))
        self.exp_offs = {k: tuple(float(x) for x in v) for k, v in offs.items()}
        self.exp_order = [r["part"] for r in seq.get("order", []) if max(abs(v) for v in self.exp_offs.get(r["part"], (0, 0, 0))) > 1e-9]
        return {"order": list(self.exp_order), "stuck": seq.get("stuck", []), "s": round(time.time() - t0, 2)}

    def explode(self, on=None, secs=None):
        """[분해도] — 펼치기(on=True) · 접기(False) · 바꾸기(None). secs=0 이면 바로."""
        on = (not self.exp_on) if on is None else bool(on)
        if on and not self.exp_offs:
            self._say("분해 순서를 재는 중…"); plan = self.explode_plan()
            if not self.exp_order:
                self.exp_offs = {}; self.ebtn.setChecked(False)
                self._say("뺄 수 있는 부품이 없습니다(고정 · 막힘)" + (f" — 막힘: {', '.join(plan['stuck'])}" if plan["stuck"] else "")); return []
        self.exp_on = on; self.ebtn.setChecked(on)
        secs = (0.5 + 0.35 * len(self.exp_order)) if secs is None else secs
        self.anim_log = []
        if secs <= 0:
            self._set_T(1.0 if on else 0.0); return self.exp_order
        to = 1.0 if on else 0.0
        self._anim = {"t0": time.time(), "from": self.exp_T, "to": to, "secs": secs * abs(to - self.exp_T)}
        self._timer.start()
        self._say(("펼치는 중 — " if on else "접는 중 — ") + " → ".join(self.exp_order if on else self.exp_order[::-1]))
        return self.exp_order

    def _tick(self):
        g = self._anim
        if g is None:
            self._timer.stop(); return
        u = 1.0 if g["secs"] <= 1e-6 else min(1.0, (time.time() - g["t0"]) / g["secs"])
        self._set_T(g["from"] + (g["to"] - g["from"]) * u)
        if u >= 1.0:
            self._timer.stop(); self._anim = None
            self._say(f"분해도 {'펼침' if self.exp_on else '접음'} — 부품 {len(self.exp_order)}개" + (" · 다시 누르면 접습니다" if self.exp_on else ""))

    def fracs(self, T):
        """시간 T(0~1)에 부품마다 얼마나 벌렸는지 — 빼는 순서 k 번째는 [k/N, (k+1)/N] 동안 움직인다(접을 땐 T 가 줄어 거꾸로)."""
        N = max(len(self.exp_order), 1)
        return {n: min(1.0, max(0.0, T * N - k)) for k, n in enumerate(self.exp_order)}

    def _set_T(self, T):
        self.exp_T = T; self._apply_explode(T)
        self.anim_log.append((round(T, 4), self.fracs(T)))
        if T <= 0:
            self._drop_trails()
        self.app.rw.Render()

    def _apply_explode(self, T):
        a = self.app; fr = self.fracs(T); names = [p["name"] for p in a.doc["parts"]]
        for act, info in a.pick_index.items():
            n = names[info[0]] if info[0] < len(names) else None
            o = self.exp_offs.get(n, (0, 0, 0)); u = fr.get(n, 0.0)
            act.SetPosition(o[0] * u, o[1] * u, o[2] * u)
        self._draw_trails(fr)

    def _drop_trails(self):
        for act in self.trail_actors:
            self.app.ren.RemoveActor(act)
        self.trail_actors = []

    def _draw_trails(self, fr):
        """원래 자리 → 지금 자리 선(움직인 부품만)."""
        self._drop_trails(); a = self.app
        for i, p in enumerate(a.doc["parts"]):
            u = fr.get(p["name"], 0.0)
            if u <= 0 or i >= len(a.built) or self._raw(i) is None:
                continue
            c = M.placed(p, self._raw(i)).val().BoundingBox().center; o = self.exp_offs[p["name"]]
            ln = vtk.vtkLineSource(); ln.SetPoint1(c.x, c.y, c.z); ln.SetPoint2(c.x + o[0] * u, c.y + o[1] * u, c.z + o[2] * u)
            m = vtk.vtkPolyDataMapper(); m.SetInputConnection(ln.GetOutputPort())
            act = vtk.vtkActor(); act.SetMapper(m); pr = act.GetProperty(); pr.SetColor(0.35, 0.4, 0.45); pr.SetLineWidth(1.5)
            a.ren.AddActor(act); self.trail_actors.append(act)

    # ───────── 끌어 놓기 ─────────
    def _lib_list(self):
        lp = getattr(self.app, "lib_panel", None)
        return getattr(lp, "list_w", None) if lp is not None else None

    def _drop_what(self, ev):
        """놓을 것: ("files", [경로]) · ("lib", 틀 이름) · None."""
        md = ev.mimeData()
        if md.hasFormat(LIB_MIME):
            return ("lib", bytes(md.data(LIB_MIME)).decode("utf-8"))
        lw = self._lib_list()
        if lw is not None and ev.source() is lw and lw.currentItem() is not None:
            return ("lib", lw.currentItem().text())
        if md.hasUrls():
            fs = [u.toLocalFile() for u in md.urls() if u.isLocalFile() and u.toLocalFile().lower().endswith(DROP_EXT)]
            if fs:
                return ("files", fs)
        return None

    def world_at(self, x, y):
        """화면 점(디스플레이) → (조립 좌표 점, 얹을지). 부품 면 위면 그 점, 빈 곳이면 시선과 바닥(맨 아래 부품 높이) 평면이 만나는 점,
        바닥과 나란히 보면 화면 가운데(초점) 깊이."""
        a = self.app; pk = vtk.vtkCellPicker(); pk.SetTolerance(0.002); pk.PickFromListOn()
        for act, info in a.pick_index.items():
            if info[1] == "face":
                pk.AddPickList(act)
        if pk.Pick(x, y, 0, a.ren) and pk.GetActor() is not None:
            return tuple(pk.GetPickPosition()), True
        r = a.ren; ends = []
        for z in (0.0, 1.0):
            r.SetDisplayPoint(x, y, z); r.DisplayToWorld(); w_ = r.GetWorldPoint(); ends.append([w_[k] / (w_[3] or 1.0) for k in range(3)])
        zs = [M.placed(p, b[0]).val().BoundingBox().zmin for p, b in zip(a.doc["parts"], a.built) if b[0] is not None and not p.get("hidden")]
        g = min(zs) if zs else 0.0; dz = ends[1][2] - ends[0][2]
        if abs(dz) > 1e-9:
            t = (g - ends[0][2]) / dz
            if 0 <= t <= 1:
                return tuple(ends[0][k] + t * (ends[1][k] - ends[0][k]) for k in range(3)), True
        f = r.GetActiveCamera().GetFocalPoint()
        r.SetWorldPoint(f[0], f[1], f[2], 1.0); r.WorldToDisplay(); z = r.GetDisplayPoint()[2]
        r.SetDisplayPoint(x, y, z); r.DisplayToWorld(); w_ = r.GetWorldPoint()
        return tuple(w_[k] / (w_[3] or 1.0) for k in range(3)), False

    def drop(self, what, pos):
        """끌어 놓기 — pos 는 3D 창 위치(Qt 좌표). 넣은 부품 번호들."""
        a = self.app; s = a.vtkw.devicePixelRatioF()
        x, y = int(round(pos.x() * s)), int(round((a.vtkw.height() - pos.y() - 1) * s))
        if self.exp_T > 0:
            self.explode(False, secs=0)
        pt, on_face = self.world_at(x, y)
        kind, val = what; out = []
        if kind == "files":
            for f in val:
                out += self.insert_hutia(f) if f.lower().endswith(".hutia") else self.insert_step(f)
        else:
            out = self.insert_lib(val)
        if not out:
            return []
        self.place_at(out, pt, on_face)
        nm = a.doc["parts"][out[0]]["name"]; self.last_drop = {"pt": pt, "on_face": on_face, "parts": out}
        self._after(out[0], f"{nm}{f' 외 {len(out) - 1}개' if len(out) > 1 else ''} 끌어 놓음 — "
                    + f"({pt[0]:.0f}, {pt[1]:.0f}, {pt[2]:.0f}) 에 얹음" if on_face else f"({pt[0]:.0f}, {pt[1]:.0f}, {pt[2]:.0f})")
        return out

    def insert_lib(self, name):
        lp = getattr(self.app, "lib_panel", None)
        if lp is None:
            self._say("부품 라이브러리가 이 판에 없습니다"); return []
        if lp.cur is None or lp.cur["name"] != name:
            items = lp.list_w.findItems(name, Qt.MatchExactly)
            if not items:
                self._say(f"라이브러리에 「{name}」 틀이 없습니다"); return []
            lp.list_w.setCurrentItem(items[0])
            if lp.cur is None or lp.cur["name"] != name:
                lp.select(name)
        n0 = len(self.app.doc["parts"])
        res = lp.insert()
        if not res:
            self._say("라이브러리 넣기 실패: " + lp.msg.text()); return []
        names = [p["name"] for p in self.app.doc["parts"]]
        out = [names.index(n) for n in res.get("parts", []) if n in names]
        return out or list(range(n0, len(names)))

    def place_at(self, idxs, pt, on_face):
        """넣은 부품들(한 덩어리)을 pt 로 — 면 위면 바닥 가운데를, 아니면 가운데를 pt 에."""
        a = self.app; bbs = [M.placed(a.doc["parts"][i], self._raw(i)).val().BoundingBox() for i in idxs if self._raw(i) is not None]
        if not bbs:
            return
        x0, x1 = min(b.xmin for b in bbs), max(b.xmax for b in bbs); y0, y1 = min(b.ymin for b in bbs), max(b.ymax for b in bbs)
        z0, z1 = min(b.zmin for b in bbs), max(b.zmax for b in bbs)
        d = (pt[0] - (x0 + x1) / 2, pt[1] - (y0 + y1) / 2, pt[2] - (z0 if on_face else (z0 + z1) / 2))
        for i in idxs:
            pl = a.doc["parts"][i].setdefault("placement", {})
            for k, ax in enumerate("xyz"):
                pl[ax] = float(pl.get(ax, 0.0)) + d[k]

    # ───────── BOM ─────────
    def open_bom(self):
        self.bom_dlg = BomDialog(self); self.bom_dlg.show(); return self.bom_dlg


class BomDialog(QDialog):
    COLS = [("level", "단계"), ("pn", "품번"), ("rev", "개정"), ("name", "이름"), ("material", "재질"), ("qty", "수량"), ("unit_g", "무게 g"),
            ("explode_order", "분해 순서"), ("explode_at", "벌린 자리")]

    def __init__(self, panel):
        super().__init__(panel); self.panel = panel; self.setWindowTitle("BOM — PLM 연결"); self.resize(860, 420)
        lay = QVBoxLayout(self)
        self.tbl = QTableWidget(); self.tbl.setObjectName("bom_table"); lay.addWidget(self.tbl)
        hl = QHBoxLayout()
        for key, txt, fn in (("bom_refresh", "새로 고침", self.load), ("bom_plm", "PLM 에 묶기(분해 순서 포함)", self.pack), ("bom_xlsx", "엑셀", self.xlsx)):
            b = QPushButton(txt); b.setObjectName(key); b.clicked.connect(lambda _=False, f=fn: f()); hl.addWidget(b)
        self.msg = QLabel(""); hl.addWidget(self.msg, 1); lay.addLayout(hl)
        self.rows = []; self.load()

    def _fill(self, rows):
        self.rows = rows; self.tbl.clear(); self.tbl.setColumnCount(len(self.COLS)); self.tbl.setRowCount(len(rows))
        self.tbl.setHorizontalHeaderLabels([t for _, t in self.COLS])
        for i, r in enumerate(rows):
            for j, (k, _) in enumerate(self.COLS):
                v = r.get(k)
                if isinstance(v, float):
                    v = f"{v:,.1f}"
                elif isinstance(v, list):
                    v = ", ".join(f"{x:g}" for x in v)
                self.tbl.setItem(i, j, QTableWidgetItem("" if v is None else str(v)))
        self.tbl.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)

    def load(self):
        import hutia_plm as P
        a = self.panel.app; rows = P.bom(a.doc, a.built)
        old = (a.doc.get("plm") or {}).get("asm") or {}
        info = {r["name"]: r for r in old.get("rows", [])}
        for r in rows:
            for k in ("explode_order", "explode_at"):
                if k in info.get(r["name"], {}):
                    r[k] = info[r["name"]][k]
        self._fill(rows); self.msg.setText(f"{len(rows)}줄")
        return rows

    def pack(self):
        a = self.panel.app
        pack, log = C.plm_pack(a.doc, a.built, a.env)
        self._fill(pack["rows"]); self.msg.setText(f"PLM 에 묶음 · 분해 {len(pack['order'])}개 · 변경 기록 {len(log or [])}줄 · {pack['s']}초")
        return pack

    def xlsx(self, path=None):
        import hutia_plm as P
        if not path:
            path, _ = QFileDialog.getSaveFileName(self, "BOM 엑셀", "BOM.xlsx", "Excel (*.xlsx)")
        if not path:
            return None
        P.export_bom(self.panel.app.doc, path, self.panel.app.built); self.msg.setText(f"저장: {path}")
        return path


def install(app):
    """앱에 조립 작업대 패널을 붙인다(오른쪽 도크, 속성과 탭). 앱 함수는 감싸기만 한다(고르기 · 다시 그리기 뒤에 패널이 이어 받음)."""
    panel = AsmPanel(app)
    dock = QDockWidget("조립"); dock.setObjectName("dock_asm"); dock.setWidget(panel)
    app.addDockWidget(Qt.RightDockWidgetArea, dock)
    if getattr(app, "dock_prop", None) is not None:
        app.tabifyDockWidget(app.dock_prop, dock)
    app.dock_asm = dock
    pick0, refresh0, rebuild0 = app.pick, app.refresh_view, app.rebuild_all
    bg0 = getattr(app, "_sketch_background", None)

    def tab(i):  # 위 「조립」 탭을 누르면 조립 패널이 앞으로, 다른 작업대로 가면 속성이 앞으로(카티아: 작업대 = 화면)
        keys = getattr(app, "wb_keys", [])
        now = 0 <= i < len(keys) and keys[i] == "wb_asm"
        if now:
            panel._raise()
            if panel.ctx_part is not None:   # 조립 안 설계 중 「조립」 탭을 누르면 돌아가기와 같다
                QTimer.singleShot(0, panel.back_to_asm)
        elif getattr(panel, "_on_asm", False) and getattr(app, "dock_prop", None) is not None and not dock.isFloating():
            app.dock_prop.raise_()  # 조립에서 다른 작업대로 갈 때만(그 작업대가 제 패널을 앞으로 낸 뒤라면 그대로 둔다)
        panel._on_asm = now
    if getattr(app, "tabs", None) is not None:
        app.tabs.currentChanged.connect(tab); panel._on_asm = True; tab(app.tabs.currentIndex())  # 처음엔 지금 작업대에 맞춤(조립이 아니면 속성을 앞으로)
    if getattr(app, "tree", None) is not None:
        app.tree.itemDoubleClicked.connect(panel.tree_pick)

    def pick(x, y, add=False):
        pick0(x, y, add=add); panel.on_pick()

    def refresh_view(reset=False):
        refresh0(reset=reset)
        panel.fill_mates()
        if panel.red or panel.compass_on or panel.exp_T > 0:
            panel.paint()
    def rebuild_all(reset=False):
        rebuild0(reset=reset)
        app.ctx_errs = {}
        if any(p.get("ctx") for p in app.doc["parts"]):   # 조립 안 설계: 옆 부품 면 값 → 파라미터 → 다시(바뀐 것이 없을 때까지)
            for _ in range(C.MAX_PASS):
                ch, errs = C.update(app.doc, app.built)
                app.ctx_errs = errs
                if not ch:
                    break
                rebuild0(reset=False)
            if app.ctx_errs:
                app.statusBar().showMessage("⚠ 조립 안 설계: " + "; ".join(f"{k} {v[0]}" for k, v in app.ctx_errs.items()))

    def sketch_background(pi, fid):
        bg, label = bg0(pi, fid)
        if app.doc["parts"][pi].get("ctx"):
            bg = panel.ctx_background(pi, fid, bg); label += " · 옆 부품 참조"
        return bg, label
    app.pick, app.refresh_view, app.rebuild_all = pick, refresh_view, rebuild_all
    if bg0 is not None:
        app._sketch_background = sketch_background
    def lib_drag():   # 라이브러리 틀을 3D 화면으로 끌 수 있게(라이브러리는 앱이 이 패널 뒤에 붙인다)
        lw = panel._lib_list()
        if lw is not None:
            lw.setDragEnabled(True); lw.setDragDropMode(QAbstractItemView.DragOnly)
            lw.setToolTip("틀을 3D 화면에 끌어 놓으면 그 자리에 넣습니다")
    lib_drag(); QTimer.singleShot(0, lib_drag)
    return panel


def _face_info(solid, idx):
    f = solid.val().Faces()[idx]
    try:
        n = f.normalAt(f.Center()) if f.geomType() == "PLANE" else None
    except Exception:
        n = None
    return f.geomType(), n
