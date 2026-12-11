# 역설계(STL → 곡면) 화면 — 박철중 2026-12-11(곽두팔 msg_0f698c0d)
# hutia_gsd_ui.install 끝에서 install(app) 한 번. 앱 · 곡면 설계 파일은 고치지 않는다(run_op · 목록 고치기를 감쌈).
# · 곡면 설계 › [만들기] › 「역설계 곡면(STL)」: STL 을 정리(떠다니는 조각 · 구멍 · 잡음 · 줄이기)하고
#   평면 · 원통 · 원뿔 · 구 · 자유곡면으로 맞춘 면 묶음 — op "revfit". 다시 만들 때는 같은 파일 · 값이면 저장해 둔 결과를 쓴다.
# · 값 창: [단면 보기](축에 수직 · 축을 지나는 단면 → 선 · 호 · 원 글과 그림) · [색 지도](맞춘 곡면 ↔ STL 거리 그림).
# · 단면 보기 뒤 [① 스케치로] · [② 스케치로]: 그 단면 평면에 기준면(틀 그대로) + 인식한 선 · 호 · 원 스케치를 지금 부품에 넣고
#   부품 작업대로 옮겨 스케치 화면을 연다(2026-12-11 곽두팔 msg_9ed75aae).
# · 「고르게 다시 짜기」(mm, 0 = 안 함): CAD 에서 뽑은 가는 삼각형 · 잡음 STL 을 고른 메시로 다시 짠 뒤 맞춘다.
import os
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QPushButton, QLabel, QDoubleSpinBox, QDockWidget,
                               QFileDialog, QSpinBox)
import hutia_reverse_dse as D

_CACHE = {}


def _GU():
    import hutia_gsd_ui as GU
    return GU


def _key(p):
    path = p.get("path", "")
    return (path, os.path.getmtime(path) if os.path.exists(path) else 0, float(p.get("tol", D.TOL)),
            float(p.get("keep", 0) or 0), int(p.get("denoise", 8)), float(p.get("remesh", 0) or 0))


def compute(p):
    """STL → 정리 → 조각 맞춤 → 면. 같은 값이면 저장해 둔 결과. → dict(faces, pts, tris, patches, dev, text)"""
    k = _key(p)
    if k in _CACHE:
        return _CACHE[k]
    path = p.get("path", "")
    if not os.path.exists(path):
        raise RuntimeError(f"STL 파일이 없습니다: {path}")
    pts, tris = D.read_stl(path)
    pc, tc, rep = D.clean(pts, tris, denoise=int(p.get("denoise", 8)), keep=(float(p["keep"]) if p.get("keep") else None),
                          remesh_h=float(p.get("remesh", 0) or 0) or None)
    tol = float(p.get("tol", D.TOL))
    pat = D.fit_patches_par(pc, tc, tol=tol)     # 모서리로 나뉜 덩어리마다 병렬 + 평면 띠 → 원통 합치기
    fn = D.tri_normals(pc, tc); fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-30)
    faces, bad = [], 0
    for T, m in pat:
        try:
            f = D.to_face(m, D._tri_samples(pc, tc[T], fn[T])[0])
            faces.append(f) if f.isValid() else None
        except Exception:
            bad += 1
    pi_, _, _ = D.remove_islands(pts, tris)   # 떠다니는 조각(뺀 것)은 거리에서도 뺀다
    dev = D.deviation(pat, pc, tc, pi_[::max(1, len(pi_) // 40000)])
    r = {"faces": faces, "pts": pc, "tris": tc, "patches": pat, "dev": dev, "rep": rep,
         "text": f"{D.clean_text(rep)}\n{D.patches_text(pat)} · 면 {len(faces)}장{f' (못 만듦 {bad})' if bad else ''}\n{D.dev_text(dev, tol * 2)}"}
    _CACHE[k] = r
    return r


def run(app, o):
    import cadquery as cq
    r = compute(o.get("params", {}))
    app.rev_last = r
    if not r["faces"]:
        return None, "⚠ 맞춘 면이 없습니다", "bad"
    lvl = "ok" if r["dev"].max() <= 4 * float(o["params"].get("tol", D.TOL)) else "warn"
    return cq.Compound.makeCompound(r["faces"]), r["text"].replace("\n", " · "), lvl


class RevPanel(QWidget):
    def __init__(self, app):
        super().__init__(); self.app = app; self.sid = None; self.path = ""
        v = QVBoxLayout(self)
        v.addWidget(QLabel("역설계 — 스캔 · STL 을 정리하고 곡면으로 맞춥니다.\n평면 · 원통 · 원뿔 · 구를 먼저, 안 맞는 곳은 자유곡면."))
        h = QHBoxLayout(); v.addLayout(h)
        self.btn_open = QPushButton("STL 열기…"); self.btn_open.clicked.connect(self.pick); h.addWidget(self.btn_open)
        self.lab = QLabel("(파일 없음)"); self.lab.setWordWrap(True); h.addWidget(self.lab, 1)
        g = QGridLayout(); v.addLayout(g)
        self.tol = QDoubleSpinBox(); self.tol.setRange(0.001, 5.0); self.tol.setDecimals(3); self.tol.setSingleStep(0.01); self.tol.setValue(D.TOL); self.tol.setSuffix(" mm")
        self.keep = QDoubleSpinBox(); self.keep.setRange(0.0, 1.0); self.keep.setDecimals(2); self.keep.setSingleStep(0.1); self.keep.setValue(0.0)
        self.keep.setToolTip("0 = 줄이지 않음, 0.3 = 삼각형 30% 만 남김")
        self.den = QSpinBox(); self.den.setRange(0, 30); self.den.setValue(8); self.den.setToolTip("잡음 빼기 횟수(0 = 안 함, 모서리는 지킴)")
        g.addWidget(QLabel("맞춤 허용(제곱평균)"), 0, 0); g.addWidget(self.tol, 0, 1)
        g.addWidget(QLabel("줄이기(남길 비율)"), 1, 0); g.addWidget(self.keep, 1, 1)
        g.addWidget(QLabel("잡음 빼기"), 2, 0); g.addWidget(self.den, 2, 1)
        self.rm = QDoubleSpinBox(); self.rm.setRange(0.0, 10.0); self.rm.setDecimals(2); self.rm.setSingleStep(0.1); self.rm.setValue(0.0); self.rm.setSuffix(" mm")
        self.rm.setToolTip("0 = 안 함. 가는 삼각형(CAD 에서 뽑은 STL) · 잡음이 많으면 0.3~0.5 — 삼각형을 이 크기로 고르게 다시 짠다")
        g.addWidget(QLabel("고르게 다시 짜기"), 3, 0); g.addWidget(self.rm, 3, 1)
        h2 = QHBoxLayout(); v.addLayout(h2)
        self.btn_sec = QPushButton("단면 보기"); self.btn_sec.clicked.connect(self.sections); h2.addWidget(self.btn_sec)
        self.btn_map = QPushButton("색 지도"); self.btn_map.clicked.connect(self.devmap); h2.addWidget(self.btn_map)
        self.btn_ok = QPushButton("적용 ▶"); self.btn_ok.clicked.connect(self.apply); h2.addWidget(self.btn_ok)
        h3 = QHBoxLayout(); v.addLayout(h3); self.btn_sk = []
        for i, t in enumerate(("① 스케치로", "② 스케치로")):
            b = QPushButton(t); b.setEnabled(False); b.setObjectName(f"rev_to_sketch{i + 1}")
            b.setToolTip(["축에 수직 단면을 지금 부품의 스케치로", "축을 지나는 단면을 지금 부품의 스케치로"][i])
            b.clicked.connect(lambda _=False, k=i: self.to_part_sketch(k)); h3.addWidget(b); self.btn_sk.append(b)
        self.sections_data = []
        self.msg = QLabel(""); self.msg.setWordWrap(True); self.msg.setTextInteractionFlags(Qt.TextSelectableByMouse); v.addWidget(self.msg); v.addStretch(1)
        self.last_png = None

    def vals(self):
        return {"path": self.path, "tol": self.tol.value(), "keep": self.keep.value() or 0, "denoise": self.den.value(), "remesh": self.rm.value()}

    def set_path(self, path):
        self.path = path; self.lab.setText(os.path.basename(path) if path else "(파일 없음)")

    def pick(self):
        f, _ = QFileDialog.getOpenFileName(self, "STL 열기", "", "STL (*.stl)")
        if f:
            self.set_path(f)
        return f

    def open(self, sid=None):
        self.sid = sid
        o = next((x for x in _GU()._gsd(self.app) if x["id"] == sid), None) if sid else None
        if o is not None:
            p = o["params"]; self.set_path(p.get("path", "")); self.tol.setValue(float(p.get("tol", D.TOL)))
            self.keep.setValue(float(p.get("keep", 0) or 0)); self.den.setValue(int(p.get("denoise", 8))); self.rm.setValue(float(p.get("remesh", 0) or 0))
            self.msg.setText(f"{o['name']} 고치기 — 값을 바꾸고 [적용 ▶]")
        else:
            self.msg.setText("STL 을 열고 [적용 ▶]")
        self.app.dock_rev.show(); self.app.dock_rev.raise_()

    def _need(self):
        if not self.path or not os.path.exists(self.path):
            self.msg.setText("STL 을 먼저 여세요"); self.msg.setStyleSheet("color:#c0392b; font-weight:bold;"); return True
        return False

    def sections(self):
        if self._need():
            return None
        pts, tris = D.read_stl(self.path)
        pc, tc, _ = D.clean(pts, tris, denoise=self.den.value(), remesh_h=self.rm.value() or None)
        ap = D.auto_planes(pc, tc, n=3)
        lines, self.sketches, self.sections_data = [], [], []
        base = os.path.splitext(self.path)[0]
        for i, (o, n) in enumerate([ap[1], ap[-1]]):
            sk, ents, polys, fr = D.sections_to_sketch(pc, tc, o, n, tol=max(self.tol.value() * 2, 0.02))
            self.sketches.append(sk); self.sections_data.append((sk, fr))
            png = D.section_png(polys, ents, f"{base}_section{i + 1}.png", ["perpendicular to axis", "through axis"][i])
            lines.append(("축에 수직 " if i == 0 else "축을 지나는 ") + D.sketch_text(ents) + f" → {os.path.basename(png)}")
            self.last_png = png
        for b in self.btn_sk:
            b.setEnabled(True)
        self.msg.setText("\n".join(lines) + "\n[① · ② 스케치로] 를 누르면 지금 부품의 스케치로 들어갑니다"); self.msg.setStyleSheet("color:#1e7d32;")
        return lines

    def to_part_sketch(self, i=0, edit=True):
        """단면 i → 지금 부품에 기준면(단면 평면 틀 그대로) + 스케치(인식한 선 · 호 · 원)를 넣고 부품 작업대에서 스케치 화면을 연다.
        스케치 화면에서 취소해도 넣은 스케치는 남는다(되돌리기로 뺀다). → 스케치 작업 dict"""
        import hutia_model as M
        if i >= len(self.sections_data):
            self.msg.setText("[단면 보기] 를 먼저 누르세요"); return None
        sk, (o, u, v, n) = self.sections_data[i]
        app = self.app; pi = app.cur_part; part = app.doc["parts"][pi]
        app.push_undo()
        d = M.new_feature(part, "datum", origin=[float(x) for x in o], xdir=[float(x) for x in u], normal=[float(x) for x in n])
        d["name"] = f"역설계 단면 {i + 1}"
        f = M.new_feature(part, "sketch", plane=d["id"], sk=sk.to_dict())
        f["name"] = f"역설계 스케치 {i + 1}"
        app.rebuild_all(); app.sel_feature = (pi, f["id"])
        try:
            app.tabs.setCurrentIndex(app.wb_keys.index("wb_part"))
        except Exception:
            pass
        self.msg.setText(f"{part['name']} 에 「{f['name']}」 넣음(점 {len(sk.pts)} · 선 {len(sk.lines)} · 호 {len(sk.arcs)})")
        self.msg.setStyleSheet("color:#1e7d32;")
        if edit:
            app.open_sketch(pi, f["id"], new=True)
        return f

    def devmap(self):
        r = getattr(self.app, "rev_last", None)
        if r is None:
            self.msg.setText("[적용 ▶] 뒤에 색 지도를 볼 수 있습니다"); return None
        png = os.path.splitext(self.path)[0] + "_devmap.png"
        pts, tris, _ = D.remove_islands(*D.read_stl(self.path))
        d = D.deviation(r["patches"], r["pts"], r["tris"], pts)
        D.devmap_png(pts, tris, d, png, vmax=max(4 * self.tol.value(), 0.02), title=f"fitted vs STL  max {d.max():.3f}  mean {d.mean():.4f} mm")
        self.last_png = png
        self.msg.setText(f"색 지도 → {png}\n{D.dev_text(d, 2 * self.tol.value())}")
        return png

    def apply(self):
        GU = _GU(); app = self.app
        if self._need():
            return None
        vals = self.vals()
        if self.sid is not None and any(x["id"] == self.sid for x in GU._gsd(app)):
            app.push_undo()
            o = next(x for x in GU._gsd(app) if x["id"] == self.sid); o["params"].update(vals)
            app.refresh_view()
        else:
            o = GU.add_op(app, "revfit", [], vals); self.sid = o["id"]
        s, m = app.gsd_built.get(o["id"], (None, "?"))
        self.msg.setText(f"{o['name']}: {m}")
        self.msg.setStyleSheet("color:#c0392b; font-weight:bold;" if s is None else "color:#1e7d32;")
        return o


def install(app):
    if getattr(app, "rev_panel", None) is not None:
        return app.rev_panel
    GU = _GU()
    GU.OPS.setdefault("revfit", "역설계 곡면")
    orig_run = GU.run_op

    def run_op(app_, o):
        if o["op"] == "revfit":
            return run(app_, o)
        return orig_run(app_, o)
    GU.run_op = run_op
    app.rev_panel = RevPanel(app)
    d = QDockWidget("역설계"); d.setObjectName("dock_rev"); d.setWidget(app.rev_panel); app.dock_rev = d
    app.addDockWidget(Qt.RightDockWidgetArea, d)
    try:
        app.tabifyDockWidget(app.dock_gsd, d)
    except Exception:
        pass
    d.hide()
    menu = getattr(app, "gsd_make_menu", None)
    if menu is not None:
        act = menu.addAction("역설계 곡면(STL)"); act.triggered.connect(lambda *_: app.rev_panel.open(None))
        getattr(app, "gsd_tb_actions", {})["역설계 곡면(STL)"] = act
    p = app.gsd_panel; orig_edit = p.edit

    def edit(sid, values=None):
        o = next((x for x in GU._gsd(app) if x["id"] == sid), None)
        if o is not None and o["op"] == "revfit":
            if values is None:
                app.rev_panel.open(sid); return None
            app.push_undo(); o["params"].update(values); app.refresh_view(); return o
        return orig_edit(sid, values)
    p.edit = edit
    return app.rev_panel
