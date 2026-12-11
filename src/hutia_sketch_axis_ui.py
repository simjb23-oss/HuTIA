# 휴티아 스케치 화면 축선 단추(카티아 Sketcher Axis) — 「축선 그리기」 · 「고른 선을 축선으로」 · 축선은 점쇄선 (김춘배 2026-12-11, 곽두팔 msg_8c8053ee)
# 남의 파일은 고치지 않는다: import 하면 hutia_sketch_ui.SketchEditor · SketchCanvas 를 감싼다(hutia_upto_ui 와 같은 방식). CstSketchEditor 도 이것을 물려받는다.
# 계산 · 저장은 hutia_sketch_axis(축선 번호 sk.axes). 여기서 더 맞추는 것:
#   - 선 · 점을 지우거나 자르면 선 번호가 당겨진다 → sk.axes 를 새 번호로 맞춘다(지운 축선은 뺀다). _remove 가 새 Sketch() 를 만들어 axes 가 사라지던 것도 막는다.
#   - Sketch.to_dict · from_dict 에 axes 칸이 아직 없는 옛 소스면 여기서 넣는다(되돌리기 · 결과 dict 에 축선이 남게).
import math

from PySide6.QtWidgets import QAbstractButton
from PySide6.QtGui import QPainter, QPen, QColor
from PySide6.QtCore import Qt

import hutia_sketch_ui as SU
import hutia_sketch_axis as AX
from hutia_sketch import Sketch

AXIS_COLOR = "#ffd27f"   # 카티아 축선: 점쇄선
HINT = "축선의 두 점을 누르세요 — 회전(Shaft) · 그루브가 이 선을 축으로 씁니다(윤곽에는 안 들어감)"

# ───────── 저장 칸(옛 소스용) ─────────
if "axes" not in Sketch().to_dict():
    _o_to, _o_from = Sketch.to_dict, Sketch.from_dict.__func__

    def _to_dict(self):
        d = _o_to(self)
        d["axes"] = AX.axes_of(self)
        return d

    def _from_dict(cls, d, env=None):
        s = _o_from(cls, d, env=env)
        s.axes = [int(i) for i in (d.get("axes") or []) if 0 <= int(i) < len(s.lines)]
        return s

    Sketch.to_dict = _to_dict
    Sketch.from_dict = classmethod(_from_dict)


# ───────── 편집기 ─────────
def toggle_axis(ed):
    """고른 선을 축선으로 — 고른 선이 모두 축선이면 보통 선으로 되돌린다."""
    ls = sorted(set(ed.picked("l")))
    if not ls:
        ed.say("축선으로 바꿀 선을 고르세요"); return
    ax = set(AX.axes_of(ed.sk))
    on = not set(ls) <= ax
    ed.checkpoint()
    for i in ls:
        AX.set_axis(ed.sk, i, on)
    ed.refresh()
    ed.say(f"선 {len(ls)}개를 축선으로 바꿨습니다 — 윤곽에서 빠지고 회전 축이 됩니다" if on else f"선 {len(ls)}개를 보통 선으로 되돌렸습니다")


def _click_axis(ed, sp):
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
    ed.sk.axes = AX.axes_of(ed.sk) + [li]
    ang = math.degrees(math.atan2(pb[1] - pa[1], pb[0] - pa[0])) % 180
    if min(ang, 180 - ang) < 3:
        ed.sk.add("horizontal", li); ed.exprs.append(None)
    elif abs(ang - 90) < 3:
        ed.sk.add("vertical", li); ed.exprs.append(None)
    cv.chain = []
    ed.after_change()
    ed.say(f"축선을 넣었습니다(L{li}) — 다른 선처럼 구속을 걸 수 있습니다")


_o_init = SU.SketchEditor.__init__
_o_set_tool = SU.SketchEditor.set_tool
_o_click = SU.SketchEditor.click_tool
_o_remove = SU.SketchEditor._remove


def _init(self, *a, **k):
    _o_init(self, *a, **k)
    if not hasattr(self.sk, "axes"):
        self.sk.axes = []
    off = next((b for b in self.findChildren(QAbstractButton) if b.text().startswith("⧉")), None)
    if off is None:
        return
    lay = off.parentWidget().layout(); at = lay.indexOf(off)
    b = SU._btn("┄ 축선 그리기(Axis)", checkable=True); b.setProperty("tool", "axis")
    b.setToolTip("Axis — 회전(Shaft) · 그루브의 축이 되는 선. 윤곽에는 들어가지 않습니다")
    b.clicked.connect(lambda _=False: self.set_tool("axis"))
    self.tool_btns.addButton(b); lay.insertWidget(at, b)
    t = SU._btn("┄ 고른 선을 축선으로 / 되돌리기(Toggle Axis)"); t.setToolTip("Toggle Axis — 고른 선을 축선으로 바꿉니다(이미 축선이면 보통 선으로)")   # 「한글(English)」 꼴이어야 영어 화면에서 바뀐다(곽두팔 2026-12-11)
    t.clicked.connect(lambda _=False: toggle_axis(self)); lay.insertWidget(at + 1, t)
    self.axis_btns = {"draw": b, "toggle": t}


def _set_tool(self, key):
    if key != "axis":
        return _o_set_tool(self, key)
    _o_set_tool(self, "select")
    self.canvas.tool = "axis"
    for b in self.tool_btns.buttons():
        b.setChecked(b.property("tool") == "axis")
    self.say(HINT); self.canvas.update()


def _click_tool(self, tool, sp):
    if tool == "axis":
        return _click_axis(self, sp)
    return _o_click(self, tool, sp)


def _remove(self, dl, dc, dp, ds, loose=()):
    """선 번호가 당겨지면 축선 번호도 같이 당긴다(_remove 는 dl 에 끝점 따라 지워질 선까지 채워 넣는다)."""
    ax, n = AX.axes_of(self.sk), len(self.sk.lines)
    _o_remove(self, dl, dc, dp, ds, loose)
    lmap = {o: k for k, o in enumerate(i for i in range(n) if i not in dl)}
    self.sk.axes = [lmap[i] for i in ax if i in lmap]
    self.canvas.update()


# ───────── 그림판: 축선은 점쇄선 ─────────
_o_color = SU.SketchCanvas.entity_color
_o_paint = SU.SketchCanvas.paintEvent
_o_preview = SU.SketchCanvas._preview


def _entity_color(self, kind, i):
    if kind == "l" and i in AX.axes_of(self.ed.sk):
        return QColor(0, 0, 0, 0)   # 실선은 안 보이게 — 아래에서 점쇄선으로 그린다
    return _o_color(self, kind, i)


def _paint(self, ev):
    _o_paint(self, ev)
    sk = self.ed.sk; ax = AX.axes_of(sk)
    if not ax:
        return
    sel = set(self.ed.sel)
    g = QPainter(self); g.setRenderHint(QPainter.Antialiasing)
    for i in ax:
        if i >= len(sk.lines):
            continue
        a, b = sk.lines[i]
        on = ("l", i) in sel
        g.setPen(QPen(QColor(SU.SELECT if on else AXIS_COLOR), 2.4 if on else 1.6, Qt.DashDotLine))
        g.drawLine(self.to_s(*sk.pts[a]), self.to_s(*sk.pts[b]))
    g.end()


def _preview(self, g):
    if self.tool == "axis" and self.chain:
        sk = self.ed.sk; q = self.chain[0]
        p = sk.pts[q] if isinstance(q, int) else q
        g.setPen(QPen(QColor(AXIS_COLOR), 1.4, Qt.DashDotLine))
        g.drawLine(self.to_s(*p), self.mouse)
        return
    return _o_preview(self, g)


if not getattr(SU.SketchEditor, "_axis_patched", False):
    SU.SketchEditor.__init__ = _init
    SU.SketchEditor.set_tool = _set_tool
    SU.SketchEditor.click_tool = _click_tool
    SU.SketchEditor._remove = _remove
    SU.SketchCanvas.entity_color = _entity_color
    SU.SketchCanvas.paintEvent = _paint
    SU.SketchCanvas._preview = _preview
    SU.SketchEditor._axis_patched = True
