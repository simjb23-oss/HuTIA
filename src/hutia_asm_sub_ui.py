# 조립 작업대 4차 화면(김호철 2026-12-10) — 하위 조립 묶기 · 풀기 · 통째로 옮기기, 자유도 화살표 · 트리 색, 부품 바꾸기
#   hutia_asm_ui.install 끝에서 install(panel) 을 부른다. 앱 · 패널 함수는 감싸기만 한다.
import math
import os

import vtk
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QGroupBox, QGridLayout, QPushButton, QCheckBox, QLabel, QInputDialog, QFileDialog, QTreeWidgetItem,
                               QAbstractItemView)

import hutia_model as M
import hutia_asm_sub as S
import hutia_asm_perf as PF

STATE_COL = {"full": "#2e7d32", "under": "#e08a00", "over": "#c62828"}
STATE_TXT = {"full": "완전 구속", "under": "덜 묶임", "over": "넘침"}
ARROW_COL = (0.95, 0.55, 0.05)


def _arrow_dir(c, d, L, col):
    """c 에서 방향 d 로 길이 L 화살표(양쪽) — 남은 이동."""
    acts = []
    d = [float(v) for v in d]; n = math.sqrt(sum(v * v for v in d)) or 1.0; d = [v / n for v in d]
    for sg in (1, -1):
        src = vtk.vtkArrowSource(); src.SetTipLength(0.3); src.SetShaftRadius(0.03); src.SetTipRadius(0.09)
        v = [sg * x for x in d]
        ax = [0.0, -v[2], v[1]]; s = math.sqrt(ax[1] ** 2 + ax[2] ** 2)   # (1,0,0) × v
        ang = math.degrees(math.atan2(s, v[0]))
        tf = vtk.vtkTransform(); tf.Translate(*c)
        if s > 1e-9:
            tf.RotateWXYZ(ang, *ax)
        elif v[0] < 0:
            tf.RotateZ(180)
        tf.Scale(L, L, L)
        m = vtk.vtkPolyDataMapper(); m.SetInputConnection(src.GetOutputPort())
        a = vtk.vtkActor(); a.SetMapper(m); a.SetUserTransform(tf); a.GetProperty().SetColor(*col); a.GetProperty().LightingOff()
        acts.append(a)
    return acts


def _ring_dir(c, d, R, col):
    """c 가운데, 축 d 둘레 고리 — 남은 돌림."""
    src = vtk.vtkDiskSource(); src.SetInnerRadius(R * 0.93); src.SetOuterRadius(R * 1.07); src.SetCircumferentialResolution(72)
    d = [float(v) for v in d]; n = math.sqrt(sum(v * v for v in d)) or 1.0; d = [v / n for v in d]
    ax = [-d[1], d[0], 0.0]; s = math.sqrt(ax[0] ** 2 + ax[1] ** 2)   # (0,0,1) × d — 원판은 Z 를 봄
    tf = vtk.vtkTransform(); tf.Translate(*c)
    if s > 1e-9:
        tf.RotateWXYZ(math.degrees(math.atan2(s, d[2])), *ax)
    m = vtk.vtkPolyDataMapper(); m.SetInputConnection(src.GetOutputPort())
    a = vtk.vtkActor(); a.SetMapper(m); a.SetUserTransform(tf); a.GetProperty().SetColor(*col); a.GetProperty().LightingOff()
    return a


class SubTools:
    def __init__(self, panel):
        self.panel = panel; self.app = panel.app
        self.dof_on = False; self.dof_actors = []; self.dof_by = {}; self.dof_info = {}; self.cur_group = None; self.last_replace = None
        g = QGroupBox("하위 조립 · 자유도 · 부품 바꾸기"); gl = QGridLayout(g)
        for k, (key, txt, tip, fn) in enumerate((
                ("grp_make", "묶기", "고른 부품(3D · 트리에서 여럿)을 하위 조립으로 묶습니다 — 트리에 층으로, BOM 에도 층으로", self.make_group),
                ("grp_break", "풀기", "트리에서 고른 하위 조립을 풉니다(안의 부품은 한 층 위로)", self.break_group),
                ("replace", "부품 바꾸기", "고른 부품을 다른 STEP · .hutia 로 — 걸린 구속은 같은 자리 · 모양 면으로 이어 주고, 못 이으면 빨강", self.replace))):
            b = QPushButton(txt); b.setObjectName(key); b.setToolTip(tip); b.clicked.connect(lambda _=False, f=fn: f()); gl.addWidget(b, 0, k)
        self.whole = QCheckBox("하위 조립 통째로 옮기기"); self.whole.setObjectName("grp_whole"); self.whole.setChecked(True)
        self.whole.setToolTip("나침반 · ± 단추로 하위 조립 안 부품을 옮기면 그 하위 조립 전체가 같이 움직입니다"); gl.addWidget(self.whole, 1, 0, 1, 2)
        self.dbtn = QPushButton("자유도"); self.dbtn.setObjectName("dof"); self.dbtn.setCheckable(True)
        self.dbtn.setToolTip("부품마다 남은 이동(화살표) · 돌림(고리)을 3D 에 — 트리 색: 초록 완전 구속 · 주황 덜 묶임 · 빨강 넘침")
        self.dbtn.clicked.connect(lambda _=False: self.toggle_dof()); gl.addWidget(self.dbtn, 1, 2)
        self.info = QLabel(""); self.info.setObjectName("dof_info"); self.info.setWordWrap(True); gl.addWidget(self.info, 2, 0, 1, 3)
        lay = panel.layout(); lay.insertWidget(max(0, lay.count() - 1), g)

    # ───────── 고르기 ─────────
    def _sel_names(self):
        a = self.app; names = []
        for q in a.sel_items:
            n = a.doc["parts"][q[0]]["name"]
            if n not in names:
                names.append(n)
        for it in a.tree.selectedItems():
            d = it.data(0, Qt.UserRole)
            if d and d[0] == "part" and d[1] is not None and d[1] < len(a.doc["parts"]):
                n = a.doc["parts"][d[1]]["name"]
            elif d and d[0] == "group":
                n = d[2]
            else:
                continue
            if n not in names:
                names.append(n)
        return names

    def _say(self, s):
        self.info.setText(s); self.panel._say(s)

    # ───────── 하위 조립 ─────────
    def make_group(self, name=None, names=None):
        a = self.app; names = names or self._sel_names()
        if len(names) < 1:
            self._say("묶을 부품을 3D 나 트리에서 고르세요(Ctrl 로 여럿)"); return None
        if name is None:
            k = len(a.doc.get("groups", [])) + 1
            name, ok = QInputDialog.getText(self.panel, "하위 조립", "이름", text=f"하위 조립.{k}")
            if not ok:
                return None
        a.push_undo()
        try:
            g = S.make_group(a.doc, names, name.strip())
        except Exception as e:
            a.undo_stack.pop(); self._say(f"✗ {e}"); return None
        self.cur_group = g["name"]; a.rebuild_all()
        self._say(f"하위 조립 「{g['name']}」: {', '.join(S.members(a.doc, g['name']))}" + (f" (「{g['parent']}」 안)" if g.get("parent") else ""))
        return g

    def break_group(self, name=None):
        a = self.app
        if name is None:
            it = a.tree.currentItem(); d = it.data(0, Qt.UserRole) if it else None
            if d and d[0] == "group":
                name = d[2]
            else:
                gs = [S.group_of(a.doc, n) for n in self._sel_names()]
                name = next((g["name"] for g in gs if g), self.cur_group)
        if not name or S.group(a.doc, name) is None:
            self._say("풀 하위 조립을 트리에서 고르세요"); return None
        a.push_undo(); S.ungroup(a.doc, name); self.cur_group = None; a.rebuild_all()
        self._say(f"하위 조립 「{name}」 을 풀었습니다"); return name

    def carry(self, pi):
        """패널이 부품 pi 를 옮긴 뒤(_after 앞): 통째로면 같은 하위 조립 나머지도."""
        a = self.app
        if not self.whole.isChecked() or not a.undo_stack:
            return []
        name = a.doc["parts"][pi]["name"]
        if S.top_group(a.doc, name) is None:
            return []
        snap = {p["name"]: p["placement"] for p in a.undo_stack[-1]["parts"]}
        if name not in snap or S._same(snap[name], a.doc["parts"][pi]["placement"]):
            return []
        return S.carry(a.doc, name, snap[name], a.doc["parts"][pi]["placement"], before=snap)

    # ───────── 자유도 ─────────
    def compute(self):
        a = self.app
        try:
            self.dof_info = S.dof(a.doc, a.built, getattr(a, "mate_errs", {}) or {})
        except Exception as e:
            self.dof_info = {}; self._say(f"자유도 계산 못 함: {e}")
        return self.dof_info

    def toggle_dof(self, on=None):
        self.dof_on = bool(self.dbtn.isChecked() if on is None else on); self.dbtn.setChecked(self.dof_on)
        self.compute(); self.draw_dof(); self.app.rw.Render()
        st = self.dof_info
        cnt = {k: sum(1 for v in st.values() if v["state"] == k) for k in STATE_TXT}
        self._say(" · ".join(f"{STATE_TXT[k]} {v}" for k, v in cnt.items()) + (" — 화살표 = 남은 이동, 고리 = 남은 돌림" if self.dof_on else ""))
        return st

    def draw_dof(self):
        a = self.app
        for act in self.dof_actors:
            a.ren.RemoveActor(act)
        self.dof_actors = []; self.dof_by = {}   # 부품 이름 → 그 부품 화살표 · 고리 수
        if not self.dof_on:
            return
        for pi, p in enumerate(a.doc["parts"]):
            info = self.dof_info.get(p["name"])
            if not info or info["state"] == "full" or a.built[pi][0] is None or p.get("hidden"):
                continue
            lo, hi = PF.world_box(p, a.built[pi][0]); c = tuple((lo[k] + hi[k]) / 2 for k in range(3))
            L = max(hi[k] - lo[k] for k in range(3)) * 0.6 + 4.0
            col = (0.85, 0.15, 0.15) if info["state"] == "over" else ARROW_COL
            n0 = len(self.dof_actors)
            for d in info["t"]:
                self.dof_actors += _arrow_dir(c, d, L, col)
            for d in info["r"]:
                self.dof_actors.append(_ring_dir(c, d, L * 0.55, (0.3 + 0.7 * col[0], 0.3 + 0.7 * col[1], 0.3 + 0.7 * col[2])))
            self.dof_by[p["name"]] = len(self.dof_actors) - n0
        for act in self.dof_actors:
            a.ren.AddActor(act)

    # ───────── 트리: 하위 조립 층 · 자유도 색 ─────────
    def tree(self):
        a = self.app; t = a.tree
        if t.topLevelItemCount() == 0:
            return
        root = t.topLevelItem(0)
        st = self.compute()
        items = {}
        for k in range(root.childCount()):
            it = root.child(k); d = it.data(0, Qt.UserRole)
            if d and d[0] == "part":
                items[a.doc["parts"][d[1]]["name"]] = it
        for n, it in items.items():   # 자유도 색 · 툴팁
            info = st.get(n)
            if info and not it.foreground(0).color().name() == "#c62828":
                it.setForeground(0, QColor(STATE_COL[info["state"]]))
                it.setToolTip(0, info["why"]); it.setData(0, Qt.UserRole + 1, info["state"])
        gitems = {}
        order = []
        todo = list(a.doc.get("groups", []))
        while todo:   # 위 하위 조립부터
            nxt = [g for g in todo if not g.get("parent") or g["parent"] in gitems or S.group(a.doc, g["parent"]) is None]
            if not nxt:
                break
            for g in nxt:
                todo.remove(g); ns = S.members(a.doc, g["name"])
                sts = {st.get(n, {}).get("state") for n in ns}
                gst = "over" if "over" in sts else ("under" if "under" in sts else "full")
                gi = QTreeWidgetItem([f"▣ {g['name']}  (하위 조립 · {len(ns)}개)"]); gi.setData(0, Qt.UserRole, ("group", None, g["name"]))
                f = gi.font(0); f.setBold(True); gi.setFont(0, f); gi.setForeground(0, QColor(STATE_COL[gst]))
                gi.setToolTip(0, f"{STATE_TXT[gst]} — 통째로 움직이는 하위 조립"); gi.setData(0, Qt.UserRole + 1, gst)
                par = gitems.get(g.get("parent"))
                if par is None:
                    first = min((root.indexOfChild(items[n]) for n in ns if n in items), default=root.childCount())
                    root.insertChild(first, gi)
                else:
                    par.insertChild(0, gi)
                gitems[g["name"]] = gi; order.append(g)
        for g in order:
            for n in g["parts"]:
                it = items.get(n)
                if it is None:
                    continue
                pa = it.parent()
                if pa is not None:
                    pa.removeChild(it)
                gitems[g["name"]].addChild(it)
        t.expandAll()

    # ───────── 부품 바꾸기 ─────────
    def replace(self, path=None, pi=None):
        a = self.app
        if pi is None:
            pi = a.sel_items[-1][0] if a.sel_items else self.panel._sel_part()
        if pi is None:
            self._say("바꿀 부품을 고르세요"); return None
        if not path:
            path, _ = QFileDialog.getOpenFileName(self.panel, "부품 바꾸기", "", "STEP · 휴티아 (*.step *.stp *.hutia)")
        if not path:
            return None
        a.push_undo(); name = a.doc["parts"][pi]["name"]
        base = os.path.dirname(a.path) if getattr(a, "path", None) else None
        try:
            rep = S.replace_part(a.doc, a.built, pi, path, base_dir=base, env=getattr(a, "env", None))
        except Exception as e:
            a.undo_stack.pop(); self._say(f"✗ 바꾸지 못함: {e}"); return None
        self.last_replace = rep; a.rebuild_all()
        nb = len(rep["broken"]); n_ok = len(rep["kept"]) + len(rep["relinked"])
        al = rep.get("aligned")
        self._say(f"「{name}」 → {os.path.basename(path)}: "
                  + (f"원점이 달라 모양 맞춰 놓음(면 짝 {al['pairs']}/{al['of']}) · " if al else "")
                  + f"구속 {n_ok}개 이어짐(면 다시 이음 {len(rep['relinked'])})"
                  + (f" · {nb}개 이어지지 않음(빨강) — 그 구속을 지우거나 다시 거세요" if nb else " · 끊긴 구속 없음"))
        if nb:
            self.panel.red = {pi}; self.panel.paint()
        return rep


def install(panel):
    a = panel.app; tools = SubTools(panel); panel.sub = tools
    a.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
    fill0, after0, paint0 = a.fill_tree, panel._after, panel.paint

    def fill_tree():
        fill0(); tools.tree()

    def _after(moved, what):
        n = tools.carry(moved)
        after0(moved, what + (f" · 하위 조립 통째로({len(n) + 1}개)" if n else ""))

    def paint():
        paint0()
        if tools.dof_on:
            tools.compute(); tools.draw_dof(); a.rw.Render()
    a.fill_tree, panel._after, panel.paint = fill_tree, _after, paint

    def guard(fn):
        def w(item, *rest):
            d = item.data(0, Qt.UserRole) if item is not None else None
            if d and d[0] in ("gsd", "gsdset"):  # 곡면 묶음 줄은 hutia_gsd_ui 가 처리(박철중)
                return None
            if d and d[0] == "group":
                tools.cur_group = d[2]; ns = S.members(a.doc, d[2])
                idx = [i for i, p in enumerate(a.doc["parts"]) if p["name"] in ns]
                a.sel_items = []
                a.st_sel.setText(f"하위 조립 「{d[2]}」 · 부품 {len(idx)}개") if hasattr(a, "st_sel") else None
                return None
            try:  # 트리 신호는 (항목, 열)을 넘기지만 앱 on_tree_click 은 항목만 받는다 — 받는 만큼만 넘긴다
                import inspect; n = len(inspect.signature(fn).parameters)
            except (TypeError, ValueError):
                n = 1 + len(rest)
            return fn(item, *rest[:max(0, n - 1)])
        return w
    for sig, name in ((a.tree.itemClicked, "on_tree_click"), (a.tree.itemDoubleClicked, "on_tree_double")):
        old = getattr(a, name)
        try:
            sig.disconnect(old)
        except Exception:
            pass
        sig.connect(guard(old))
    refresh0 = a.refresh_view   # 트리 오른쪽 단추는 부품 설계 작업대가 맡음(하위 조립 줄은 kind "group" 이라 메뉴 없음)

    def refresh_view(reset=False):
        refresh0(reset=reset)
        if tools.dof_on:
            tools.compute(); tools.draw_dof(); a.rw.Render()
    a.refresh_view = refresh_view
    if a.doc.get("groups") or a.tree.topLevelItemCount():
        tools.tree()
    return tools
