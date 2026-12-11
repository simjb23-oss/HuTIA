# 휴티아 곡면 설계(GSD) 작업대 화면 — 채우기 · 잇기 · 늘이기 · 돌출 곡면 · 나누기 · 자르기 · 붙이기 · 입체로 + 보기 메뉴 줄무늬 · 곡률 색 (박철중 2026-12-10)
# hutia_surface_ui(곡률 · 제브라 · 이음 검사)를 이어 받는다. 계산은 hutia_gsd.
# 앱에 붙이기: install(app) 한 줄(hutia_app 이 작업대를 등록할 때 부른다). hutia_model 은 고치지 않는다 —
# 곡면은 문서의 doc["gsd"] 목록(작업 기록)으로 저장되고, 부품을 다시 만들면 같이 다시 계산된다(앞 부품 면을 참조한 곡면은 따라 바뀜).
#
# 화면에서 고르는 법: 위 도구 줄 [면] · [모서리] 로 고르기 종류를 바꾸고 3D 에서 누른다(Ctrl+누르기 = 더하기).
#   부품 면 · 모서리와 곡면 세트의 면 · 모서리를 섞어 고를 수 있다. 자르기는 「남길 쪽」을 누른 자리로 정한다.
import json
import math

import numpy as np
import cadquery as cq
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QPushButton, QLabel, QDoubleSpinBox, QComboBox,
                               QListWidget, QListWidgetItem, QDockWidget, QMenu, QMessageBox, QToolButton, QApplication, QCheckBox)
from PySide6.QtGui import QAction
from PySide6.QtCore import QSize

import hutia_gsd as G
import hutia_surface as SF

OPS = {"fill": "채우기", "blend": "잇기", "extend": "늘이기", "extrude": "돌출 곡면", "split": "나누기", "trim": "자르기", "join": "붙이기",
       "import": "곡면 넣기"}   # 곡면 넣기 = STEP 면(닫히지 않은 겉면도)을 곡면 세트로 — 부품은 입체만 받으므로(박철중 2026-12-10)
SURF_RGB = (0.45, 0.72, 0.95)


# ───────── 문서 ↔ 모양 ─────────
def _gsd(app):
    return app.doc.setdefault("gsd", [])


def _part_shape(app, pi):
    import hutia_model as M
    b = app.built[pi][0] if pi < len(app.built) else None
    return None if b is None else M.placed(app.doc["parts"][pi], b).val()


def _src_shape(app, ref):
    if ref["src"] == "part":
        return _part_shape(app, ref["pi"])
    return app.gsd_built.get(ref["id"], (None, ""))[0]


def resolve(app, ref):
    """참조 → (모양 조각, 그 조각이 속한 전체 모양)."""
    s = _src_shape(app, ref)
    if s is None:
        raise RuntimeError("참조한 모양이 없습니다(앞 작업이 실패했거나 지워짐)")
    items = {"face": s.Faces, "edge": s.Edges}[ref["kind"]]()
    if ref["idx"] >= len(items):
        raise RuntimeError("참조한 면 · 모서리 번호가 없어졌습니다(앞 모양이 바뀜)")
    return items[ref["idx"]], s


def _owner_face(edge, whole):
    """모서리가 속한 면(그 모양 안에서). 열린 곡면 가장자리면 그 면 하나."""
    for f in whole.Faces():
        if any(edge.isSame(e) for e in f.Edges()):
            return f
    return None


def _ref_label(app, r):
    if r["src"] == "part":
        nm = app.doc["parts"][r["pi"]]["name"] if r["pi"] < len(app.doc["parts"]) else "?"
    else:
        nm = next((o.get("name", o["id"]) for o in _gsd(app) if o["id"] == r["id"]), r.get("id"))
    return f"{nm} · {'면' if r['kind'] == 'face' else '모서리'} {r['idx'] + 1}"


def run_op(app, o):
    """작업 하나 계산 → (모양, 보고 글)."""
    p = o.get("params", {}); ins = o["inputs"]
    if o["op"] == "fill":
        bnd = []
        for r in ins:
            e, whole = resolve(app, r)
            if r["kind"] != "edge":
                raise RuntimeError("채우기는 모서리(닫힌 경계)를 고르세요")
            nb = _owner_face(e, whole) if p.get("cont", "G1") == "G1" else None
            bnd.append((e, nb) if nb is not None else e)
        f, rep = G.fill(bnd, points=p.get("points", []), cont=p.get("cont", "G1"))
        return f, f"경계 틈 {rep['G0']:.4f} mm · 꺾임 {math.degrees(rep['G1']):.3f}°"
    if o["op"] == "blend":
        (ea, wa), (eb, wb) = resolve(app, ins[0]), resolve(app, ins[1])
        fa, fb = _owner_face(ea, wa), _owner_face(eb, wb)
        f, rep = G.blend(fa, ea, fb, eb, tension=p.get("tension", 1.0))
        return f, f"이음 틈 {rep['G0']:.4f} mm · 꺾임 {rep['G1']:.3f}°(0.5° 안 = 접선 이어짐)"
    if o["op"] == "extend":
        f, _ = resolve(app, ins[0]); side = p.get("side", "umax")
        if len(ins) > 1 and ins[1]["kind"] == "edge":
            e, _ = resolve(app, ins[1]); side = side_of_edge(f, e)
        out = G.extend(f, side, p.get("length", 5.0), int(p.get("cont", 2)))
        return out, f"{side} 쪽으로 {p.get('length', 5.0):g} mm — 넓이 {f.Area():.1f} → {out.Area():.1f} mm²"
    if o["op"] == "extrude":
        e, _ = resolve(app, ins[0]); d = {"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1)}[p.get("dir", "Z")]
        L = p.get("length", 10.0)
        s = G.extrude_surf(e, d if L >= 0 else tuple(-x for x in d), abs(L))
        return s, f"{p.get('dir', 'Z')} 로 {L:g} mm — 넓이 {s.Area():.1f} mm²"
    if o["op"] == "split":
        (a, _), (t, _) = resolve(app, ins[0]), resolve(app, ins[1])
        pieces = G.split(a, t)
        return cq.Compound.makeCompound(pieces), f"{len(pieces)}조각"
    if o["op"] == "trim":
        (a, _), (b, _) = resolve(app, ins[0]), resolve(app, ins[1])
        sh = G.trim(a, b, p["keep_a"], p["keep_b"])
        return sh, f"면 {len(sh.Faces())}개로 자름"
    if o["op"] == "join":
        fs = [resolve(app, r)[0] for r in ins]
        s, info = G.join(fs, p.get("tol", 0.01), solid=bool(p.get("solid")))
        kind = "입체" if p.get("solid") else ("닫힌 껍질" if info["closed"] else "열린 껍질")
        return s, f"{kind} — 면 {info['faces']} · 열린 모서리 {info['free_edges']}" + (f" · 부피 {s.Volume():.1f} mm³" if p.get("solid") else "")
    if o["op"] == "import":
        import os
        import hutia_model as M
        path = p.get("path", "")
        if not os.path.exists(path):
            raise RuntimeError(f"STEP 파일이 없습니다: {path}")
        s = M.read_step(path)
        return s, f"면 {len(s.Faces())}개 · {os.path.basename(path)}"
    raise RuntimeError(f"모르는 곡면 작업: {o['op']}")


def side_of_edge(face, edge):
    """면의 어느 매개변수 끝(umin · umax · vmin · vmax)에 그 모서리가 있나."""
    from OCP.BRepTools import BRepTools
    from OCP.BRep import BRep_Tool
    from OCP.GeomAPI import GeomAPI_ProjectPointOnSurf
    from OCP.gp import gp_Pnt
    u0, u1, v0, v1 = BRepTools.UVBounds_s(face.wrapped)
    c = edge.Center(); pr = GeomAPI_ProjectPointOnSurf(gp_Pnt(c.x, c.y, c.z), BRep_Tool.Surface_s(face.wrapped))
    u, v = pr.LowerDistanceParameters()
    d = {"umin": abs(u - u0) / (u1 - u0 + 1e-12), "umax": abs(u - u1) / (u1 - u0 + 1e-12),
         "vmin": abs(v - v0) / (v1 - v0 + 1e-12), "vmax": abs(v - v1) / (v1 - v0 + 1e-12)}
    return min(d, key=d.get)


def rebuild(app):
    """doc["gsd"] 를 차례로 다시 계산. 실패한 작업은 오류 글을 남기고 넘어간다."""
    app.gsd_built = {}
    for o in _gsd(app):
        try:
            app.gsd_built[o["id"]] = run_op(app, o)
        except Exception as e:
            app.gsd_built[o["id"]] = (None, f"⚠ {e}")
    used = set()
    for o in _gsd(app):
        if o["op"] in ("extend", "split", "trim", "join"):   # 카티아처럼 바꾼 곡면은 앞 곡면을 숨긴다
            used |= {r["id"] for r in o["inputs"] if r["src"] == "gsd"}
    app.gsd_hidden = used


def _key(app):
    return (id(app.doc), json.dumps(_gsd(app), sort_keys=True, default=str), tuple(id(b[0]) for b in app.built))


# ───────── 그리기 · 고르기 ─────────
def draw(app):
    if getattr(app, "_gsd_key", None) != _key(app):
        rebuild(app); app._gsd_key = _key(app)
    app.gsd_pick = {}
    for o in _gsd(app):
        s, _ = app.gsd_built.get(o["id"], (None, ""))
        if s is None or o["id"] in app.gsd_hidden or o.get("hidden"):
            continue
        w = cq.Workplane(obj=s)
        pd, faces = app._poly_faces(w)
        a = app._actor(pd, SURF_RGB, 0.85)
        a.GetProperty().BackfaceCullingOff()
        app.ren.AddActor(a); app.actors.append(a); app.gsd_pick[a] = (o["id"], "face", faces, pd)
        ed, edges = app._poly_edges(w)
        ea = app._actor(ed, (0.05, 0.25, 0.55), line=True); ea.GetProperty().SetLineWidth(2.0)
        app.ren.AddActor(ea); app.actors.append(ea); app.gsd_pick[ea] = (o["id"], "edge", edges, ed)


def pick(app, orig, x, y, add=False):
    """곡면 세트를 먼저 보고, 없으면 부품 고르기(원래 함수). 누른 3D 자리는 「남길 쪽」으로 같이 기억."""
    import hutia_vtk as vtk
    want = app.pick_mode
    cands = [a for a, i in getattr(app, "gsd_pick", {}).items() if i[1] == want]
    hit = None
    if cands:
        pk = vtk.vtkCellPicker(); pk.SetTolerance(0.004); pk.PickFromListOn()
        for a in cands:
            pk.AddPickList(a)
        if pk.Pick(x, y, 0, app.ren):
            hit = (pk.GetActor(), pk.GetCellId(), pk.GetPickPosition())
    if hit is None:
        if not add:
            app.gsd_sel = []
        orig(x, y, add=add)
        if app.sel_items:
            app.gsd_pos[tuple(app.sel_items[-1])] = tuple(app.picker.GetPickPosition())
        return
    a, cid, pos = hit; sid, kind, items, pd = app.gsd_pick[a]
    idx = pd.GetCellData().GetArray("face").GetValue(cid) if kind == "face" else cid
    if not add:
        app.gsd_sel = []; app.sel_items = []; app._clear_highlight()
    key = (sid, kind, idx)
    if key in app.gsd_sel:
        app.gsd_sel.remove(key)
    else:
        app.gsd_sel.append(key); app.gsd_pos[("gsd",) + key] = tuple(pos)
        app._highlight_shape(items[idx], kind, add=True)
    nm = next((o.get("name", o["id"]) for o in _gsd(app) if o["id"] == sid), sid)
    app.st_sel.setText(f"{nm} · {'면' if kind == 'face' else '모서리'} {idx + 1}" + (f" · 고른 것 {len(selection(app))}개" if add else ""))


def selection(app):
    """지금 고른 것(부품 + 곡면 세트) → 참조 목록(고른 순서). 각 참조에 누른 자리 pos."""
    out = []
    for pi, kind, idx in app.sel_items:
        if kind in ("face", "edge"):
            out.append({"src": "part", "pi": pi, "kind": kind, "idx": idx, "pos": app.gsd_pos.get((pi, kind, idx))})
    for sid, kind, idx in getattr(app, "gsd_sel", []):
        out.append({"src": "gsd", "id": sid, "kind": kind, "idx": idx, "pos": app.gsd_pos.get(("gsd", sid, kind, idx))})
    return out


def add_op(app, op, inputs, params, name=None):
    app.push_undo()
    ids = {o["id"] for o in _gsd(app)}; k = 1
    while f"s{k}" in ids:
        k += 1
    o = {"id": f"s{k}", "op": op, "name": name or f"{OPS[op]}.{k}", "inputs": [{q: r[q] for q in r if q != "pos"} for r in inputs], "params": params}
    _gsd(app).append(o)
    app.gsd_sel = []; app.sel_items = []
    app.refresh_view()
    s, msg = app.gsd_built.get(o["id"], (None, "?"))
    if getattr(app, "gsd_panel", None):
        app.gsd_panel.sync(); app.gsd_panel.report.setText(f"{o['name']}: {msg}")
    app.statusBar().showMessage(f"{o['name']}: {msg}")
    return o


# ───────── 보기: 줄무늬 · 곡률 색(곡면 세트 + 부품) ─────────
def zebra(app, stripes=14):
    import hutia_surface_ui as SU
    from vtkmodules.util.numpy_support import numpy_to_vtk
    if any(b[0] is not None for b in app.built):
        SU.zebra_colors(app, app.cur_part, stripes)
    cam = app.ren.GetActiveCamera(); view = np.array(cam.GetFocalPoint()) - np.array(cam.GetPosition())
    n = 0
    for a, (sid, kind, faces, pd) in getattr(app, "gsd_pick", {}).items():
        if kind != "face":
            continue
        pts, fids = SU._points_and_faces(pd)
        N = SF.normals_points(cq.Compound.makeCompound(faces), pts, fids)
        ph = SF.zebra_phase(N, view, stripes)
        arr = numpy_to_vtk(np.ascontiguousarray(ph, dtype=np.float64), deep=True); arr.SetName("zebra_t"); pd.GetPointData().AddArray(arr)
        m = a.GetMapper(); m.SetLookupTable(SU.vtk_lut(2 * stripes)); m.SetScalarRange(0, 2 * stripes); m.InterpolateScalarsBeforeMappingOn()
        m.SetScalarModeToUsePointFieldData(); m.SelectColorArray("zebra_t"); m.SetColorModeToMapScalars(); m.ScalarVisibilityOn(); m.Modified()
        a.GetProperty().SetOpacity(1.0); n += 1
    app.rw.Render()
    app.statusBar().showMessage(f"줄무늬(제브라): 곡면 {n}개 — 줄이 끊기면 틈, 꺾이면 접선 끊김, 굵기가 튀면 곡률 끊김. 화면을 돌린 뒤 다시 누르세요")
    return n


def curvature(app):
    import hutia_surface_ui as SU
    if any(b[0] is not None for b in app.built):
        SU.curvature_colors(app, app.cur_part)
    n = 0; lims = []
    for a, (sid, kind, faces, pd) in getattr(app, "gsd_pick", {}).items():
        if kind != "face":
            continue
        pts, fids = SU._points_and_faces(pd)
        k = SF.curvature_points(cq.Compound.makeCompound(faces), pts, fids)[:, 2]
        lim = float(np.percentile(np.abs(k), 98)) or 1e-6; lims.append(lim)
        SU._paint(a, pd, SU.diverging(-k, lim), "curv_rgb"); n += 1
    app.rw.Render()
    app.statusBar().showMessage(f"곡률 색(평균 곡률): 곡면 {n}개 — 빨강 볼록 · 파랑 오목 · 흰 평평" + (f", 색 끝 ±{max(lims):.4f} 1/mm" if lims else ""))
    return n


# ───────── 패널 ─────────
class GsdPanel(QWidget):
    def __init__(self, app):
        super().__init__(app); self.app = app
        lay = QVBoxLayout(self); lay.setContentsMargins(6, 6, 6, 6)
        lay.addWidget(QLabel("<b>곡면 설계</b> — 3D 에서 면 · 모서리를 고른 뒤(Ctrl = 더하기) 단추를 누르세요"))
        g = QGridLayout(); self.btn = {}
        tips = {"fill": "닫힌 경계 모서리들을 고르고 → 그 안을 채운 면(이웃 면과 G1)",
                "blend": "모서리 두 개(각자 면 가장자리) → 양쪽 면에 접하게 잇는 면",
                "extend": "면 하나 + 그 면의 가장자리 모서리 하나 → 그쪽으로 늘이기",
                "extrude": "모서리 하나 → 방향 · 길이로 민 곡면",
                "split": "나눌 면, 그다음 자를 도구 면 → 조각들",
                "trim": "면 두 개 — 각 면에서 「남길 쪽」을 누르세요 → 서로 잘라 붙인 껍질",
                "join": "면 · 곡면 여러 개 → 꿰맨 한 껍질",
                "import": "STEP 파일의 면(닫히지 않은 겉면도)을 곡면 세트로 넣기 — 원본 면 위에서 잇기 · 채우기를 할 때"}
        for i, (k, t) in enumerate(list(OPS.items()) + [("solid", "입체로")]):
            b = QPushButton(t); b.setToolTip(tips.get(k, "곡면 여러 개 → 닫혔으면 입체(부품으로 쓸 수 있게)"))
            b.clicked.connect(lambda _=False, kk=k: self.do(kk)); g.addWidget(b, i // 4, i % 4); self.btn[k] = b
        lay.addLayout(g)
        f = QGridLayout()
        self.cont = QComboBox(); self.cont.addItems(["G1", "G0"])
        self.tension = QDoubleSpinBox(); self.tension.setRange(0.1, 5); self.tension.setValue(1.0); self.tension.setSingleStep(0.1)
        self.length = QDoubleSpinBox(); self.length.setRange(-1000, 1000); self.length.setValue(10.0)
        self.dir = QComboBox(); self.dir.addItems(["Z", "X", "Y"])
        self.tol = QDoubleSpinBox(); self.tol.setDecimals(3); self.tol.setRange(0.001, 2); self.tol.setValue(0.01)
        for r, (lab, w) in enumerate([("채우기 이음", self.cont), ("잇기 당김", self.tension), ("길이 mm", self.length), ("돌출 방향", self.dir), ("붙이기 틈 mm", self.tol)]):
            f.addWidget(QLabel(lab), r // 2, (r % 2) * 2); f.addWidget(w, r // 2, (r % 2) * 2 + 1)
        lay.addLayout(f)
        v = QHBoxLayout()
        for t, fn in (("줄무늬", lambda: zebra(app)), ("곡률 색", lambda: curvature(app)), ("색 지우기", lambda: app.refresh_view())):
            b = QPushButton(t); b.clicked.connect(fn); v.addWidget(b)
        lay.addLayout(v)
        lay.addWidget(QLabel("곡면 세트(오른쪽 단추: 숨기기 · 지우기)"))
        self.list = QListWidget(); self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu); lay.addWidget(self.list, 1)
        self.report = QLabel(""); self.report.setWordWrap(True); lay.addWidget(self.report)

    def sync(self):
        self.list.clear()
        for o in _gsd(self.app):
            s, msg = self.app.gsd_built.get(o["id"], (None, ""))
            tag = " (숨김)" if o["id"] in self.app.gsd_hidden or o.get("hidden") else ""
            it = QListWidgetItem(f"{o['name']}{tag} — {msg}")
            it.setData(Qt.UserRole, o["id"]); it.setToolTip("입력: " + ", ".join(_ref_label(self.app, r) for r in o["inputs"]))
            if s is None:
                it.setForeground(Qt.red)
            self.list.addItem(it)

    def _menu(self, pos):
        it = self.list.itemAt(pos)
        if it is None:
            return
        sid = it.data(Qt.UserRole); m = QMenu(self)
        m.addAction("숨기기 / 보이기", lambda: self.toggle(sid)); m.addAction("지우기", lambda: self.delete(sid))
        m.exec(self.list.mapToGlobal(pos))

    def toggle(self, sid):
        o = next(o for o in _gsd(self.app) if o["id"] == sid)
        self.app.push_undo(); o["hidden"] = not o.get("hidden"); self.app.refresh_view(); self.sync()

    def delete(self, sid):
        users = [o["name"] for o in _gsd(self.app) if any(r.get("id") == sid for r in o["inputs"])]
        if users and not getattr(self.app, "testing", False):
            if QMessageBox.question(self, "휴티아", f"이 곡면을 쓰는 작업({', '.join(users)})이 오류가 됩니다. 지울까요?") != QMessageBox.Yes:
                return
        self.app.push_undo(); self.app.doc["gsd"] = [o for o in _gsd(self.app) if o["id"] != sid]
        self.app.refresh_view(); self.sync()

    def _need(self, sel, cond, msg):
        if not cond:
            QMessageBox.information(self.app, "휴티아", msg) if not getattr(self.app, "testing", False) else None
            self.report.setText("⚠ " + msg)
            return False
        return True

    def do(self, op):
        app = self.app; sel = selection(app)
        E = [r for r in sel if r["kind"] == "edge"]; F = [r for r in sel if r["kind"] == "face"]
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            if op == "import":
                from PySide6.QtWidgets import QFileDialog
                path, _ = QFileDialog.getOpenFileName(app, "곡면 넣기(STEP)", "", "STEP (*.step *.stp)")
                if path:
                    return add_op(app, "import", [], {"path": path})
                return None
            if op == "fill":
                if self._need(sel, len(E) >= 1, "채우기: 닫힌 경계를 이루는 모서리들을 Ctrl 로 모두 고르세요"):
                    return add_op(app, "fill", E, {"cont": self.cont.currentText()})
            elif op == "blend":
                if self._need(sel, len(E) == 2, "잇기: 모서리 두 개를 고르세요(각자 어느 면의 가장자리)"):
                    return add_op(app, "blend", E, {"tension": self.tension.value()})
            elif op == "extend":
                if self._need(sel, len(F) == 1, "늘이기: 면 하나와(선택) 늘일 쪽 가장자리 모서리 하나를 고르세요"):
                    return add_op(app, "extend", F + E[:1], {"length": abs(self.length.value()), "cont": 2})
            elif op == "extrude":
                if self._need(sel, len(E) == 1, "돌출 곡면: 모서리 하나를 고르세요"):
                    return add_op(app, "extrude", E, {"dir": self.dir.currentText(), "length": self.length.value()})
            elif op == "split":
                if self._need(sel, len(F) == 2, "나누기: 나눌 면, 그다음 도구 면을 고르세요"):
                    return add_op(app, "split", F, {})
            elif op == "trim":
                if self._need(sel, len(F) == 2 and all(r["pos"] for r in F), "자르기: 두 면에서 각각 남길 쪽을 누르세요(Ctrl)"):
                    return add_op(app, "trim", F, {"keep_a": list(F[0]["pos"]), "keep_b": list(F[1]["pos"])})
            elif op in ("join", "solid"):
                ins = F + [{"src": "gsd", "id": o["id"], "kind": "face", "idx": i} for o in []]
                if self._need(sel, len(ins) >= 2 or (len(ins) == 1 and ins[0]["src"] == "gsd"), "붙이기: 면 · 곡면을 두 개 이상 고르세요"):
                    ins = expand_gsd(app, ins)
                    return add_op(app, "join", ins, {"tol": self.tol.value(), "solid": op == "solid"}, name=None if op == "join" else None)
        except Exception as e:
            self.report.setText(f"⚠ {e}")
            if not getattr(app, "testing", False):
                QMessageBox.warning(app, "휴티아", str(e))
        finally:
            QApplication.restoreOverrideCursor()


def expand_gsd(app, refs):
    """곡면 세트에서 면 하나를 고르면 그 곡면(조각 모두)을 통째로 넣는다 — 붙이기는 보통 곡면 단위."""
    out = []
    for r in refs:
        if r["src"] == "gsd":
            s = app.gsd_built.get(r["id"], (None,))[0]
            n = len(s.Faces()) if s is not None else 1
            out += [{"src": "gsd", "id": r["id"], "kind": "face", "idx": i} for i in range(n) if {"src": "gsd", "id": r["id"], "kind": "face", "idx": i} not in out]
        elif r not in out:
            out.append(r)
    return out


def _no_elide(app):
    """오른쪽 겹친 패널 탭 이름이 「곡면 …」으로 잘리지 않게(탭 막대는 겹칠 때 새로 생기므로 그때마다)."""
    from PySide6.QtWidgets import QTabBar
    for tb in app.findChildren(QTabBar):
        if tb is not app.tabs.tabBar():
            tb.setElideMode(Qt.ElideNone); tb.setUsesScrollButtons(True); tb.setExpanding(False)


def show_panel(app):
    """오른쪽 「곡면 설계」 패널을 앞으로 · 3D 고르기를 면으로 · 목록 맞추기."""
    app.dock_gsd.show(); app.dock_gsd.raise_(); _no_elide(app)
    if getattr(app, "gsd_panel", None) is not None:
        app.gsd_panel.sync()
    app.statusBar().showMessage("곡면 설계: 3D 에서 면 · 모서리를 고른 뒤(Ctrl = 더하기) 위 단추나 오른쪽 패널 단추를 누르세요")


# ───────── 앱에 붙이기 ─────────
def install(app):
    """곡면 설계 작업대(탭 + 오른쪽 패널) · 보기 메뉴(줄무늬 · 곡률 색)를 앱에 붙인다. 두 번 불러도 한 번만."""
    if getattr(app, "gsd_panel", None) is not None:
        return app.gsd_panel
    app.gsd_built, app.gsd_hidden, app.gsd_sel, app.gsd_pos, app.gsd_pick = {}, set(), [], {}, {}
    orig_refresh, orig_pick = app.refresh_view, app.pick

    def refresh_view(reset=False):
        orig_refresh(reset=reset)
        draw(app); app.rw.Render()
        if getattr(app, "gsd_panel", None):
            app.gsd_panel.sync()
    app.refresh_view = refresh_view
    app.pick = lambda x, y, add=False: pick(app, orig_pick, x, y, add)
    p = GsdPanel(app); app.gsd_panel = p
    app.dock_gsd = QDockWidget("곡면 설계"); app.dock_gsd.setObjectName("dock_gsd"); app.dock_gsd.setWidget(p)
    app.addDockWidget(Qt.RightDockWidgetArea, app.dock_gsd)
    try:
        app.tabifyDockWidget(app.dock_prop, app.dock_gsd)
    except Exception:
        pass
    # 작업대 탭(도구 줄 단추) — 원래 「곡면」 탭(wb_surf)을 이 탭 하나로 합친다(곽두팔 2026-12-10 msg_986816a4)
    page = QWidget(); hl = QHBoxLayout(page); hl.setContentsMargins(4, 2, 4, 2); hl.setSpacing(2)
    for key, glyph in (("fill", "▦"), ("blend", "≈"), ("extend", "⇥"), ("extrude", "▤"), ("split", "✂"), ("trim", "⌧"), ("join", "⊕"), ("solid", "■"), ("import", "⇩")):
        b = QToolButton(); b.setIcon(app._icon(glyph)); b.setIconSize(QSize(30, 30)); b.setText(OPS.get(key, "입체로"))
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setAutoRaise(True); b.setMinimumWidth(62)
        b.clicked.connect(lambda _=False, kk=key: (show_panel(app), p.do(kk))); hl.addWidget(b)
    hl.addSpacing(10)
    keep = []   # 옛 「곡면」 탭에서 옮겨 온 단추(이름은 앱 번역표 키로)
    for key, glyph, fn in (("skin", "◠", lambda: app.add_feature("skin")), ("g2fillet", "◝", getattr(app, "add_g2fillet", None)),
                           ("cont", "⌒", lambda: app._surf("cont")), ("cover_demo", "☂", getattr(app, "load_cover", None))):
        if fn is None:
            continue
        b = QToolButton(); b.setIcon(app._icon(glyph)); b.setIconSize(QSize(30, 30)); b.setText(app.t(key))
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setAutoRaise(True); b.setMinimumWidth(62); b.clicked.connect(fn)
        hl.addWidget(b); keep.append((b, key))
    hl.addSpacing(10)
    for key, glyph, fn in (("줄무늬", "≋", lambda: zebra(app)), ("곡률 색", "κ", lambda: curvature(app)), ("색 끄기", "○", lambda: app.refresh_view())):
        b = QToolButton(); b.setIcon(app._icon(glyph, "#4a6572")); b.setIconSize(QSize(24, 24)); b.setText(key)
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setAutoRaise(True); b.clicked.connect(fn); hl.addWidget(b)
    hl.addStretch()
    # 다른 탭과 같이 오른쪽에 보기 · 고르기 단추
    for key, glyph, fn in (("front", "F", app.view_front), ("top", "T", app.view_top), ("side", "R", app.view_side), ("iso", "3D", app.view_iso),
                           ("sel_face", "面", lambda: app.set_pick("face")), ("sel_edge", "╱", lambda: app.set_pick("edge")),
                           ("sel_vert", "•", lambda: app.set_pick("vertex"))):
        b = QToolButton(); b.setIcon(app._icon(glyph, "#4a6572")); b.setIconSize(QSize(24, 24)); b.setText(app.t(key))
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setAutoRaise(True); b.clicked.connect(fn)
        hl.addWidget(b); keep.append((b, key))
    import sys
    tr = getattr(sys.modules.get(type(app).__module__), "TR", None)
    if isinstance(tr, dict):
        tr["wb_gsd"] = ("곡면 설계", "Surface Design", "曲面设计")
    if "wb_surf" in app.wb_keys:   # 옛 탭 자리에 넣는다(탭이 하나 줄어 번호가 그대로 맞음)
        i = app.wb_keys.index("wb_surf"); old = app.tabs.widget(i)
        if hasattr(app, "tool_btns"):
            app.tool_btns = [(bb, k) for bb, k in app.tool_btns if not old.isAncestorOf(bb)]
        app.tabs.blockSignals(True); app.tabs.removeTab(i); app.tabs.insertTab(i, page, "곡면 설계"); app.tabs.blockSignals(False)
        old.deleteLater(); app.wb_keys[i] = "wb_gsd"; app.gsd_tab = i
    else:
        app.gsd_tab = app.tabs.addTab(page, "곡면 설계")
        while len(app.wb_keys) < app.gsd_tab:
            app.wb_keys.append(f"wb_extra{len(app.wb_keys)}")
        app.wb_keys.insert(app.gsd_tab, "wb_gsd")
    if hasattr(app, "tool_btns"):
        app.tool_btns += keep
    app.tabs.setTabText(app.gsd_tab, app.t("wb_gsd"))
    # 위 「곡면 설계」 탭을 누르면 오른쪽 「곡면 설계」 패널이 앞으로
    app.tabs.currentChanged.connect(lambda i: show_panel(app) if 0 <= i < len(app.wb_keys) and app.wb_keys[i] == "wb_gsd" else None)
    _no_elide(app)
    # 보기 메뉴
    view = app.menus.get("view")
    if view is not None:
        view.addSeparator()
        a1 = QAction("줄무늬(제브라) 보기", app); a1.triggered.connect(lambda: zebra(app)); view.addAction(a1)
        a2 = QAction("곡률 색 보기", app); a2.triggered.connect(lambda: curvature(app)); view.addAction(a2)
        a3 = QAction("색 보기 끄기", app); a3.triggered.connect(lambda: app.refresh_view()); view.addAction(a3)
        app.gsd_view_actions = (a1, a2, a3)
    app.refresh_view()
    return p
