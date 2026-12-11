# 휴티아 조립 단면 더 — 화면 (박철중 2026-12-11). hutia_asm_section.install(app) 이 부른다.
#   「단면 더」 묶음: [고른 면으로] · 옮김(mm) · 두께(mm, 0 = 한 면) · [반대쪽] · [끄기] · 저장 목록 · [저장] · [불러오기] · [DXF]
#   축 [단면] 과 같이 켜지지 않는다(이쪽을 켜면 축 단면을 끈다). 자른 면은 부품마다 색, 겹친 곳 빨강(축 단면과 같은 색).
import os

import vtk
import cadquery as cq
from PySide6.QtWidgets import (QGroupBox, QGridLayout, QPushButton, QLabel, QDoubleSpinBox, QComboBox, QFileDialog)

import hutia_asm_section as X

PALETTE = [(0.12, 0.47, 0.71), (0.17, 0.63, 0.17), (1.0, 0.5, 0.05), (0.58, 0.4, 0.74), (0.09, 0.75, 0.81),
           (0.85, 0.75, 0.2), (0.55, 0.43, 0.39), (0.94, 0.45, 0.6), (0.4, 0.5, 0.55), (0.2, 0.3, 0.6)]
RED = (0.9, 0.1, 0.1)


class SectionMore:
    def __init__(self, panel):
        self.panel = panel; self.app = panel.app
        self.cur = None; self.caps = []; self.res = []; self.info = None
        g = QGroupBox("단면 더 — 기운 평면 · 두께 · 저장 · DXF"); gl = QGridLayout(g)
        b = QPushButton("고른 면으로"); b.setObjectName("sec_face"); b.setToolTip("고른 면으로 단면 — ① 3D 에서 부품의 평면 누름 ② 이 단추 → 그 면으로 자름(기운 면이면 기운 단면) ③ 옮김 · 두께 칸")
        b.clicked.connect(lambda _=False: self.from_face()); gl.addWidget(b, 0, 0)
        gl.addWidget(QLabel("옮김"), 0, 1)
        self.off = QDoubleSpinBox(); self.off.setObjectName("sec_off"); self.off.setRange(-5000, 5000); self.off.setDecimals(2); self.off.setSuffix(" mm")
        self.off.setToolTip("평면을 법선 방향으로 평행 이동"); self.off.valueChanged.connect(lambda _v: self.redraw()); gl.addWidget(self.off, 0, 2)
        gl.addWidget(QLabel("두께"), 1, 1)
        self.thk = QDoubleSpinBox(); self.thk.setObjectName("sec_thk"); self.thk.setRange(0, 5000); self.thk.setDecimals(2); self.thk.setSuffix(" mm")
        self.thk.setToolTip("0 = 한 면으로 자름 · 그보다 크면 평면 앞뒤 두께/2 사이만 남김(두께 단면)"); self.thk.valueChanged.connect(lambda _v: self.redraw())
        gl.addWidget(self.thk, 1, 2)
        b = QPushButton("반대쪽"); b.setObjectName("sec_flip"); b.setToolTip("반대쪽 — 단면 더가 켜진 채 누르면 남기는 쪽을 뒤집음"); b.clicked.connect(lambda _=False: self.flip())
        gl.addWidget(b, 1, 0)
        self.saved = QComboBox(); self.saved.setObjectName("sec_saved"); self.saved.setToolTip("문서에 저장한 단면"); gl.addWidget(self.saved, 2, 0, 1, 2)
        for k, (key, txt, tip, fn) in enumerate((("sec_save", "저장", "단면 저장 — 단면 더가 켜진 채 누름 → 평면 · 두께 · 쪽을 문서에(목록에 이름)", self.save),
                                                  ("sec_load", "불러오기", "단면 불러오기 — ① 왼쪽 목록에서 이름 고름 ② 누름 → 그 단면을 다시 켬", self.load))):
            b = QPushButton(txt); b.setObjectName(key); b.setToolTip(tip); b.clicked.connect(lambda _=False, f=fn: f()); gl.addWidget(b, 2, 2 + k)
        for k, (key, txt, tip, fn) in enumerate((("sec_dxf", "DXF", "단면 DXF — 단면 더가 켜진 채 누름 → 파일 이름 → 자른 면 윤곽을 평면 좌표 DXF 로(부품마다 층, 겹침은 OVERLAP 층)", self.export_dxf),
                                                  ("sec_off_btn", "끄기", "단면 더 끄기 — 누르면 자르기 · 자른 면을 지움", self.off_))):
            b = QPushButton(txt); b.setObjectName(key); b.setToolTip(tip); b.clicked.connect(lambda _=False, f=fn: f()); gl.addWidget(b, k, 3)
        self.lbl = QLabel(""); self.lbl.setObjectName("sec_more_info"); self.lbl.setWordWrap(True); gl.addWidget(self.lbl, 3, 0, 1, 4)
        lay = panel.layout(); lay.insertWidget(max(0, lay.count() - 1), g)
        self.fill_saved()

    def _say(self, s):
        self.lbl.setText(s); self.panel._say(s)

    # ───────── 켜기 ─────────
    def from_face(self, pi=None, fidx=None):
        a = self.app
        if pi is None:
            q = next((q for q in reversed(a.sel_items) if len(q) > 2 and q[1] == "face"), None)
            if q is None:
                self._say("단면으로 쓸 평면을 3D 에서 고르세요"); return None
            pi, fidx = q[0], q[2]
        try:
            o, n = X.plane_of_face(a.doc, a.built, pi, fidx)
        except Exception as e:
            self._say(f"✗ {e}"); return None
        return self.show(o, n)

    def show(self, o, n, t=None, flip=None, off=None):
        """평면(o, n)으로 켠다. 축 [단면] 이 켜져 있으면 끈다."""
        p = self.panel
        if getattr(p, "sec_on", False):
            p.section(False)
        self.cur = {"o": list(o), "n": X._unit(n), "flip": bool(flip) if flip is not None else False}
        for w, v in ((self.thk, t), (self.off, off if off is not None else 0.0)):
            if v is not None:
                w.blockSignals(True); w.setValue(float(v)); w.blockSignals(False)
        return self.redraw()

    def flip(self):
        if self.cur is None:
            self._say("먼저 단면을 켜세요"); return None
        self.cur["flip"] = not self.cur["flip"]; return self.redraw()

    def off_(self):
        self._clear(); self.cur = None; self.app.rw.Render(); self._say("단면 더 끔"); return None

    def origin(self):
        c = self.cur; d = self.off.value()
        return [c["o"][k] + c["n"][k] * d for k in range(3)]

    # ───────── 그리기 ─────────
    def _clear(self):
        a = self.app
        for act in a.actors:
            act.GetMapper().RemoveAllClippingPlanes()
        for act in self.caps:
            a.ren.RemoveActor(act)
        self.caps = []

    def redraw(self):
        if self.cur is None:
            return None
        a = self.app; self._clear()
        o, n, t = self.origin(), self.cur["n"], self.thk.value(); sd = -1.0 if self.cur["flip"] else 1.0
        clip = []
        if t > 0:   # 두께: 두 평면 사이만
            (o1, _), (o2, _) = X.planes(o, n, t)
            clip = [(o1, n), (o2, [-x for x in n])]
        else:       # 한 면: 법선 반대쪽(뒤집으면 법선 쪽)을 남김
            clip = [(o, [-sd * x for x in n])]
        for act in a.actors:
            m = act.GetMapper()
            for po, pn in clip:
                pl = vtk.vtkPlane(); pl.SetOrigin(*po); pl.SetNormal(*pn); m.AddClippingPlane(pl)
        key = (tuple(o), tuple(n), t, tuple((p["name"], id(b[0]) if b else 0, tuple(sorted(p.get("placement", {}).items())), bool(p.get("hidden")))
                                         for p, b in zip(a.doc["parts"], a.built)))
        if key != getattr(self, "_key", None):   # 같은 평면 · 같은 자리면 자른 결과를 다시 씀(화면만 다시 그릴 때)
            self._key = key; self._cuts = [(po, pn, X.cut(a.doc, a.built, po, pn)) for po, pn in X.planes(o, n, t)]
        self.res = []; got = {}
        for po, pn, r in self._cuts:
            self.res.append((po, pn, r))
            for k, pr in enumerate(r["parts"]):
                col = got.setdefault(pr["name"], PALETTE[len(got) % len(PALETTE)])
                self._cap(pr["faces"], col, 0.01, pn, sd if t == 0 else None, po, o)
            for ov in r["over"]:
                self._cap(ov["faces"], RED, 0.03, pn, sd if t == 0 else None, po, o)
        r0 = self.res[0][2]
        self.info = {"o": o, "n": n, "t": t, "flip": self.cur["flip"], "planes": len(self.res),
                     "parts": sorted({p["name"] for _, _, r in self.res for p in r["parts"]}),
                     "over": [X.summary(r)["over"] for _, _, r in self.res], "area": {p["name"]: p["area"] for p in r0["parts"]}}
        a.rw.Render()
        nov = sum(len(x) for x in self.info["over"])
        self._say(f"단면 더: 평면 ({o[0]:.1f}, {o[1]:.1f}, {o[2]:.1f}) 법선 ({n[0]:.2f}, {n[1]:.2f}, {n[2]:.2f})"
                  + (f" · 두께 {t:g}" if t > 0 else "") + f" · 잘린 부품 {len(self.info['parts'])}개"
                  + (f" · 겹침 {nov}곳(빨강)" if nov else " · 겹침 없음"))
        return self.info

    def _cap(self, faces, col, h, pn, sd, po, o):
        """자른 면을 그린다 — 남은 쪽으로 살짝 띄워(가려지지 않게)."""
        a = self.app
        if not faces:
            return
        pd, _ = a._poly_faces(cq.Workplane(obj=cq.Compound.makeCompound(faces))); act = a._actor(pd, col); act.GetProperty().LightingOff()
        if sd is not None:
            s = -sd
        else:   # 두께: 각 평면에서 가운데 쪽으로
            s = 1.0 if sum((o[k] - po[k]) * pn[k] for k in range(3)) > 0 else -1.0
        act.SetPosition(*[pn[k] * h * s for k in range(3)]); a.ren.AddActor(act); self.caps.append(act)

    # ───────── 저장 · 불러오기 · DXF ─────────
    def fill_saved(self):
        self.saved.blockSignals(True); self.saved.clear()
        for s in self.app.doc.get(X.SEC_KEY, []):
            self.saved.addItem(s["name"])
        self.saved.blockSignals(False)

    def save(self, name=None):
        if self.cur is None:
            self._say("먼저 단면을 켜세요"); return None
        a = self.app; a.push_undo()
        s = X.save_section(a.doc, self.origin(), self.cur["n"], self.thk.value(), self.cur["flip"], name=name)
        self.fill_saved(); self.saved.setCurrentText(s["name"]); self._say(f"「{s['name']}」 저장"); return s

    def load(self, name=None):
        name = name or self.saved.currentText()
        s = X.get_section(self.app.doc, name)
        if s is None:
            self._say("불러올 단면을 목록에서 고르세요"); return None
        return self.show(s["o"], s["n"], t=s.get("t", 0.0), flip=s.get("flip", False), off=0.0)

    def export_dxf(self, path=None):
        if self.cur is None or not self.res:
            self._say("먼저 단면을 켜세요"); return None
        if not path:
            path, _ = QFileDialog.getSaveFileName(self.panel, "단면 DXF", "단면.dxf", "DXF (*.dxf)")
        if not path:
            return None
        po, pn, r = self.res[0]
        k = X.to_dxf(r, path, po, pn); self._say(f"DXF 저장: {os.path.basename(path)} · 부품 {k}개"); return path


def install(panel):
    a = panel.app
    if getattr(panel, "sec_more", None) is not None:
        return panel.sec_more
    tools = SectionMore(panel); panel.sec_more = tools
    sec0 = panel.section

    def section(on=None, axis=None, at=None):   # 축 단면을 켜면 이쪽은 끈다
        want = (not panel.sec_on) if on is None else bool(on)
        if want and tools.cur is not None:
            tools.off_()
        return sec0(on, axis, at)
    panel.section = section
    try:
        panel.sbtn.clicked.disconnect()
    except Exception:
        pass
    panel.sbtn.clicked.connect(lambda _=False: panel.section())
    rebuild0 = a.rebuild_all

    def rebuild_all(*k, **kw):
        r = rebuild0(*k, **kw)
        tools.fill_saved()
        if tools.cur is not None:
            try:
                tools.redraw()
            except Exception as e:
                tools._say(f"단면 더 다시 그리기 실패: {e}")
        return r
    a.rebuild_all = rebuild_all
    refresh0 = a.refresh_view

    def refresh_view(reset=False):   # 화면을 새로 그리면 자르기 · 자른 면을 다시 붙인다
        r = refresh0(reset=reset)
        if tools.cur is not None:
            try:
                tools.redraw()
            except Exception as e:
                tools._say(f"단면 더 다시 그리기 실패: {e}")
        return r
    a.refresh_view = refresh_view
    return tools
