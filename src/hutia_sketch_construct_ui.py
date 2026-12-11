# 휴티아 스케치 화면 보조선 단추(카티아 Construction/Standard Element) — 조태산 2026-12-11, 곽두팔 배분 ④
# 「┈ 보조선 그리기」(두 점 → 중심선 · 기준선) · 「┈ 고른 것을 보조선으로 / 되돌리기」(선 · 원 · 호 · 스플라인) · 보조선은 회색 파선.
# 남의 파일은 고치지 않는다: import 하면 hutia_sketch_ui.SketchEditor · SketchCanvas 를 감싼다(김춘배 hutia_sketch_axis_ui 와 같은 방식, 그 뒤에 붙인다).
# 계산 · 저장은 hutia_sketch_construct(sk.construct). 선 · 원 · 스플라인을 지우거나 자르면 번호가 당겨지므로 보조선 표도 같이 맞춘다.
import math

from PySide6.QtWidgets import QAbstractButton
from PySide6.QtGui import QPainter, QPen, QColor
from PySide6.QtCore import Qt, QPointF

import hutia_sketch_ui as SU
import hutia_sketch_construct as SC

CON_COLOR = "#b8c2cc"   # 카티아 보조선: 회색 파선
HINT = "보조선의 두 점을 누르세요 — 대칭 · 치수의 기준(중심선 · 기준선)으로 쓰고 입체에는 안 들어갑니다"


def toggle_construct(ed):
    """고른 선 · 원 · 호 · 스플라인을 보조선으로 — 고른 것이 모두 보조선이면 보통 선으로 되돌린다."""
    refs = {(k, i) for k, i in ed.sel if k in SC.KINDS}
    if not refs:
        ed.say("보조선으로 바꿀 선 · 원 · 스플라인을 고르세요"); return None
    on = not refs <= SC.construct_of(ed.sk)
    ed.checkpoint()
    SC.set_construct(ed.sk, refs, on)
    ed.refresh()
    ed.say(f"{len(refs)}개를 보조선으로 바꿨습니다 — 구속엔 쓰고 입체에는 안 들어갑니다" if on else f"{len(refs)}개를 보통 선으로 되돌렸습니다")
    return on


def _click_con(ed, sp):
    cv = ed.canvas
    q = cv.snap_point(sp)
    if not cv.chain:
        cv.chain = [q]; cv.update(); return
    a = cv.chain[0]
    pa = ed.sk.pts[a] if isinstance(a, int) else a
    pb = ed.sk.pts[q] if isinstance(q, int) else q
    if math.hypot(pb[0] - pa[0], pb[1] - pa[1]) < 1e-9:
        return
    ed.checkpoint()
    li = ed.sk.line_pts(ed._pt(a), ed._pt(q))
    ed.sk.construct = SC.construct_of(ed.sk) | {("l", li)}
    ang = math.degrees(math.atan2(pb[1] - pa[1], pb[0] - pa[0])) % 180
    if min(ang, 180 - ang) < 3:
        ed.sk.add("horizontal", li); ed.exprs.append(None)
    elif abs(ang - 90) < 3:
        ed.sk.add("vertical", li); ed.exprs.append(None)
    cv.chain = []
    ed.after_change()
    ed.say(f"보조선을 넣었습니다(L{li}) — 대칭 · 치수 기준으로 쓰세요")


_o_init = SU.SketchEditor.__init__
_o_set_tool = SU.SketchEditor.set_tool
_o_click = SU.SketchEditor.click_tool
_o_remove = SU.SketchEditor._remove


def _init(self, *a, **k):
    _o_init(self, *a, **k)
    if not hasattr(self.sk, "construct"):
        self.sk.construct = set()
    off = next((b for b in self.findChildren(QAbstractButton) if b.text().startswith("⧉")), None)
    if off is None:
        return
    lay = off.parentWidget().layout(); at = lay.indexOf(off)
    b = SU._btn("┈ 보조선 그리기(Construction Line)", checkable=True); b.setProperty("tool", "construct")
    b.setToolTip("Construction — 중심선 · 기준선. 대칭 · 치수 기준으로 쓰고 입체에는 안 들어갑니다")
    b.clicked.connect(lambda _=False: self.set_tool("construct"))
    self.tool_btns.addButton(b); lay.insertWidget(at, b)
    t = SU._btn("┈ 고른 것을 보조선으로 / 되돌리기(Construction/Standard)")
    t.setToolTip("Construction/Standard Element — 고른 선 · 원 · 호 · 스플라인을 보조선으로(이미 보조선이면 보통 선으로)")
    t.clicked.connect(lambda _=False: toggle_construct(self)); lay.insertWidget(at + 1, t)
    self.construct_btns = {"draw": b, "toggle": t}


def _set_tool(self, key):
    if key != "construct":
        return _o_set_tool(self, key)
    _o_set_tool(self, "select")
    self.canvas.tool = "construct"
    for b in self.tool_btns.buttons():
        b.setChecked(b.property("tool") == "construct")
    self.say(HINT); self.canvas.update()


def _click_tool(self, tool, sp):
    if tool == "construct":
        return _click_con(self, sp)
    return _o_click(self, tool, sp)


def _remove(self, dl, dc, dp, ds, loose=()):
    sk = self.sk
    cs, n = SC.construct_of(sk), (len(sk.lines), len(sk.circles), len(sk.splines))
    old_sp = [list(q) for q in sk.splines]
    _o_remove(self, dl, dc, dp, ds, loose)   # dl · dc 는 끝점 따라 지워진 선 · 원까지 채워진다
    ds_all = set(ds) | {i for i, q in enumerate(old_sp) if set(q) & set(dp)}
    self.sk.construct = SC.remap(cs, *n, dl=dl, dc=dc, ds=ds_all)
    self.canvas.update()


# ───────── 그림판: 보조선은 회색 파선 ─────────
_o_color = SU.SketchCanvas.entity_color
_o_paint = SU.SketchCanvas.paintEvent
_o_preview = SU.SketchCanvas._preview


def _entity_color(self, kind, i):
    if (kind, i) in SC.construct_of(self.ed.sk):
        return QColor(0, 0, 0, 0)   # 실선은 안 보이게 — 아래에서 파선으로 그린다
    return _o_color(self, kind, i)


def _paint(self, ev):
    _o_paint(self, ev)
    sk = self.ed.sk; cs = SC.construct_of(sk)
    if not cs:
        return
    sel = set(self.ed.sel)
    g = QPainter(self); g.setRenderHint(QPainter.Antialiasing)
    for r in sorted(cs):
        try:
            P = sk.samples(r, n=48)
        except (IndexError, KeyError):
            continue
        on = r in sel
        g.setPen(QPen(QColor(SU.SELECT if on else CON_COLOR), 2.2 if on else 1.3, Qt.DashLine))
        pts = [self.to_s(*p) for p in P]
        for a, b in zip(pts[:-1], pts[1:]):
            g.drawLine(a, b)
    g.end()


def _preview(self, g):
    if self.tool == "construct" and self.chain:
        sk = self.ed.sk; q = self.chain[0]
        p = sk.pts[q] if isinstance(q, int) else q
        g.setPen(QPen(QColor(CON_COLOR), 1.3, Qt.DashLine))
        g.drawLine(self.to_s(*p), self.mouse)
        return
    return _o_preview(self, g)


if not getattr(SU.SketchEditor, "_construct_patched", False):
    SU.SketchEditor.__init__ = _init
    SU.SketchEditor.set_tool = _set_tool
    SU.SketchEditor.click_tool = _click_tool
    SU.SketchEditor._remove = _remove
    SU.SketchCanvas.entity_color = _entity_color
    SU.SketchCanvas.paintEvent = _paint
    SU.SketchCanvas._preview = _preview
    SU.SketchEditor._construct_patched = True
