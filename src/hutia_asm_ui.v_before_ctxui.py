# 휴티아 조립 작업대 화면 — 담당: 김호철 2026-12-10. 새 파일(앱 hutia_app.py 는 고치지 않음 — install(앱) 한 줄로 붙는다).
#   부품 넣기      STEP · .hutia(부품 여러 개) · 새 부품. 넣은 부품은 기존 조립 오른쪽에 놓는다.
#   구속 도구 줄   일치 · 접촉 · 거리 · 각도 — 단추를 누르고 화면에서 면 두 개(기준 → 움직일)를 누르면 건다.
#                  일치: 평면은 같은 평면(마주 보면 맞닿음), 원통 둘이면 같은 축. 거리: 값 칸만큼 띄움. 각도: Z 둘레 값 칸만큼.
#   나침반         [나침반] 을 켜고 부품을 고르면 그 부품 가운데에 X · Y · Z 화살표가 선다. 화살표를 끌면 그 축으로 옮긴다(놓으면 다시 맞춤).
#   간섭           구속 · 옮기기를 할 때마다 움직인 부품의 겹침을 바로 재서 겹친 부품을 빨갛게, 목록에 적는다. [전체 간섭] 은 모든 짝.
#   BOM 창         hutia_plm.bom + 분해 순서 · 방향(hutia_asm_ctx.plm_pack) — [PLM 에 묶기] 로 변경 기록에 남기고 [엑셀] 로 내보낸다.
# 붙이기(앱): try: import hutia_asm_ui as AU; self.asm_panel = AU.install(self)
#             except ImportError: self.asm_panel = None
import copy
import math
import os

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton, QDoubleSpinBox, QListWidget, QListWidgetItem,
    QDialog, QTableWidget, QTableWidgetItem, QFileDialog, QDockWidget, QHeaderView, QGroupBox, QCheckBox, QMessageBox
)
from PySide6.QtCore import Qt, QObject, QEvent, Signal, QTimer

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


class _DragFilter(QObject):
    """3D 창 마우스 — 나침반 화살표를 누르면 끌기를 가로챈다(아니면 원래대로 화면 돌리기 · 고르기)."""
    def __init__(self, panel):
        super().__init__(panel); self.p = panel

    def eventFilter(self, obj, ev):
        t = ev.type()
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
        lay = QVBoxLayout(self); lay.setContentsMargins(6, 6, 6, 6)
        g = QGroupBox("부품 넣기"); hl = QHBoxLayout(g)
        for key, txt, fn in (("ins_step", "STEP", self.insert_step), ("ins_hutia", ".hutia", self.insert_hutia), ("ins_new", "새 부품", self.insert_new)):
            b = QPushButton(txt); b.setObjectName(key); b.clicked.connect(fn); hl.addWidget(b)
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
        lay.addWidget(g)
        g = QGroupBox("간섭 · BOM"); vl = QVBoxLayout(g); hl = QHBoxLayout()
        b = QPushButton("전체 간섭"); b.setObjectName("interf_all"); b.clicked.connect(self.check_all); hl.addWidget(b)
        b = QPushButton("빨강 지우기"); b.setObjectName("interf_clear"); b.clicked.connect(self.clear_red); hl.addWidget(b)
        b = QPushButton("BOM 창"); b.setObjectName("bom"); b.clicked.connect(self.open_bom); hl.addWidget(b)
        vl.addLayout(hl)
        self.lst = QListWidget(); self.lst.setObjectName("hits"); vl.addWidget(self.lst)
        lay.addWidget(g, 1)
        self.filter = _DragFilter(self); app.vtkw.installEventFilter(self.filter)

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
        p = M.new_part(f"부품.{len(self.app.doc['parts']) + 1}"); M.new_feature(p, "pad", profile="rect", w=20.0, h=20.0, depth=10.0)
        return self.insert_parts([p])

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
    pick0, refresh0 = app.pick, app.refresh_view

    def tab(i):  # 위 「조립」 탭을 누르면 조립 패널이 앞으로, 다른 작업대로 가면 속성이 앞으로(카티아: 작업대 = 화면)
        keys = getattr(app, "wb_keys", [])
        now = 0 <= i < len(keys) and keys[i] == "wb_asm"
        if now:
            panel._raise()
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
        if panel.red or panel.compass_on:
            panel.paint()
    app.pick, app.refresh_view = pick, refresh_view
    return panel


def _face_info(solid, idx):
    f = solid.val().Faces()[idx]
    try:
        n = f.normalAt(f.Center()) if f.geomType() == "PLANE" else None
    except Exception:
        n = None
    return f.geomType(), n
