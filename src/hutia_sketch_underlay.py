# 휴티아 스케치 밑그림 사진(카티아 Sketch Tracer · Design & Styling 「스케치를 3D로」) — 제품 사진 · 손그림을 스케치 뒤에 깔고 따라 그린다 (김춘배 2026-12-11, 심준보 msg_1143fbcc)
# 남의 파일은 고치지 않는다: import 하면 hutia_sketch_ui.SketchEditor · SketchCanvas 를 감싼다(hutia_upto_ui · hutia_sketch_axis_ui 와 같은 방식).
# 스케치 dict 에 "underlay": {"path", "x", "y", "w", "rot", "opacity"} 칸을 더한다(x · y = 그림 가운데 mm, w = 그림 폭 mm, rot = 도).
#   모르는 칸이라 옛 코드 · 3D 쪽은 무시한다. 그림 파일은 경로만 적는다(파일을 옮기면 「밑그림 파일이 없습니다」만 뜨고 스케치는 그대로).
# 단추(View · 보기 묶음):
#   🖼 밑그림 넣기 …          그림 파일 → 폭(mm)을 물어 원점 가운데에 깐다
#   📏 두 점으로 크기 맞추기   그림 위 두 곳에 점을 찍고 고른 뒤 실제 거리(mm) → 첫 점을 기준으로 그림과 둘째 점을 같이 늘인다
#   ✥ 밑그림 옮기기 · 돌리기   가운데 x · y · 각도를 고친다
#   ◐ 밑그림 투명도 · ✕ 밑그림 빼기
import math, os

from PySide6.QtWidgets import QAbstractButton, QFileDialog, QInputDialog
from PySide6.QtGui import QPainter, QImage, QTransform
from PySide6.QtCore import QRectF, QPointF

import hutia_sketch_ui as SU

IMG_FILTER = "그림 (*.png *.jpg *.jpeg *.bmp *.gif *.webp);;모든 파일 (*)"


def _img(ed):
    u = getattr(ed, "underlay", None)
    if not u:
        return None
    key = u.get("path")
    if getattr(ed, "_ul_key", None) != key:
        im = QImage(key) if key and os.path.exists(key) else QImage()
        ed._ul_img = None if im.isNull() else im
        ed._ul_key = key
    return ed._ul_img


def set_underlay(ed, path, w=None, x=0.0, y=0.0, rot=0.0, opacity=0.5):
    im = QImage(path)
    if im.isNull():
        raise RuntimeError("그림 파일을 열지 못했습니다")
    if w is None:
        w = float(im.width())   # 1 픽셀 = 1 mm 로 시작, 뒤에 두 점으로 맞춘다
    if w <= 0:
        raise RuntimeError("폭은 0보다 커야 합니다")
    ed.checkpoint()
    ed.underlay = {"path": os.path.abspath(path), "x": float(x), "y": float(y), "w": float(w), "rot": float(rot), "opacity": float(opacity)}
    ed._ul_key = None
    ed.canvas.update()


def calibrate(ed, a, b, real):
    """점 a · b 사이를 실제 거리 real(mm)로 — a 를 기준으로 그림을 늘이고 b 도 같이 옮긴다."""
    u = getattr(ed, "underlay", None)
    if not u:
        raise RuntimeError("먼저 밑그림을 넣으세요")
    pa, pb = ed.sk.pts[a], ed.sk.pts[b]
    cur = math.hypot(pb[0] - pa[0], pb[1] - pa[1])
    if cur < 1e-9 or real <= 0:
        raise RuntimeError("두 점이 겹쳤거나 거리가 0입니다")
    f = real / cur
    ed.checkpoint()
    u["w"] *= f
    u["x"] = pa[0] + (u["x"] - pa[0]) * f
    u["y"] = pa[1] + (u["y"] - pa[1]) * f
    ed.sk.pts[b] = [pa[0] + (pb[0] - pa[0]) * f, pa[1] + (pb[1] - pa[1]) * f]
    ed.after_change()
    return f


# ───────── 단추 동작 ─────────
def _ask_num(ed, title, label, val):
    t, ok = QInputDialog.getText(ed, title, label, text=f"{val:g}")
    if not ok:
        return None
    try:
        return float(str(t).strip())
    except ValueError:
        ed.say("숫자를 넣어 주세요"); return None


def do_insert(ed):
    path, _ = QFileDialog.getOpenFileName(ed, "밑그림 사진 고르기", "", IMG_FILTER)
    if not path:
        return
    im = QImage(path)
    if im.isNull():
        ed.say("그림 파일을 열지 못했습니다"); return
    w = _ask_num(ed, "밑그림 폭", "그림 가로 폭(mm) — 모르면 그대로 두고 뒤에 [두 점으로 크기 맞추기]", 100.0)
    if w is None or w <= 0:
        return
    set_underlay(ed, path, w)
    ed.canvas.fit()
    ed.say("밑그림을 깔았습니다 — 그림 위 두 곳에 점을 찍어 고른 뒤 [두 점으로 크기 맞추기]로 실제 치수를 맞추세요")


def do_calibrate(ed):
    ps = ed.picked("p")
    if len(ps) != 2:
        ed.say("그림 위에 찍은 점 두 개를 고르세요(Shift)"); return
    if not getattr(ed, "underlay", None):
        ed.say("먼저 밑그림을 넣으세요"); return
    pa, pb = ed.sk.pts[ps[0]], ed.sk.pts[ps[1]]
    real = _ask_num(ed, "실제 거리", "두 점 사이 실제 거리(mm)", math.hypot(pb[0] - pa[0], pb[1] - pa[1]))
    if real is None:
        return
    f = calibrate(ed, ps[0], ps[1], real)
    ed.say(f"밑그림을 {f:.4g} 배로 맞췄습니다(폭 {ed.underlay['w']:.1f} mm)")


def do_move(ed):
    u = getattr(ed, "underlay", None)
    if not u:
        ed.say("먼저 밑그림을 넣으세요"); return
    t, ok = QInputDialog.getText(ed, "밑그림 옮기기 · 돌리기", "가운데 x, y(mm), 각도(°)", text=f"{u['x']:g}, {u['y']:g}, {u['rot']:g}")
    if not ok:
        return
    try:
        x, y, r = (float(v) for v in str(t).replace(" ", "").split(","))
    except ValueError:
        ed.say("「x, y, 각도」 꼴로 넣어 주세요"); return
    ed.checkpoint(); u.update(x=x, y=y, rot=r); ed.canvas.update()


def do_opacity(ed):
    u = getattr(ed, "underlay", None)
    if not u:
        ed.say("먼저 밑그림을 넣으세요"); return
    v = _ask_num(ed, "밑그림 투명도", "진하기 0~100(%)", round(u["opacity"] * 100))
    if v is None:
        return
    u["opacity"] = max(0.05, min(1.0, v / 100)); ed.canvas.update()


def do_remove(ed):
    if getattr(ed, "underlay", None):
        ed.checkpoint(); ed.underlay = None; ed.canvas.update(); ed.say("밑그림을 뺐습니다")


# ───────── 끼우기 ─────────
_o_init = SU.SketchEditor.__init__
_o_result = SU.SketchEditor.result_dict
_o_check = SU.SketchEditor.checkpoint
_o_undo = SU.SketchEditor.undo
_o_grid = SU.SketchCanvas._grid

BUTTONS = [("🖼 밑그림 넣기 …(Sketch Tracer)", "제품 사진 · 손그림을 스케치 뒤에 깔고 따라 그립니다", do_insert),
           ("📏 두 점으로 크기 맞추기", "그림 위에 찍은 점 두 개를 고르고 실제 거리를 넣으면 그림 크기가 맞춰집니다", do_calibrate),
           ("✥ 밑그림 옮기기 · 돌리기", "그림 가운데 위치와 각도를 숫자로", do_move),
           ("◐ 밑그림 진하기", "밑그림 진하기(투명도)", do_opacity),
           ("✕ 밑그림 빼기", "밑그림을 치웁니다(스케치는 그대로)", do_remove)]


def _init(self, parent, sk_dict, *a, **k):
    self.underlay = dict((sk_dict or {}).get("underlay") or {}) or None
    self._ul_key = None; self._ul_img = None; self._ul_stack = []
    _o_init(self, parent, sk_dict, *a, **k)
    fit = next((b for b in self.findChildren(QAbstractButton) if b.text().startswith("⛶")), None)
    if fit is None:
        return
    lay = fit.parentWidget().layout(); at = lay.indexOf(fit) + 1
    self.underlay_btns = {}
    for text, tip, fn in BUTTONS:
        b = SU._btn(text); b.setToolTip(tip); b.clicked.connect(lambda _=False, f=fn: f(self))
        lay.insertWidget(at, b); at += 1; self.underlay_btns[fn.__name__] = b
    if self.underlay and _img(self) is None:
        self.say("밑그림 파일이 없습니다: " + str(self.underlay.get("path")))


def _checkpoint(self):
    _o_check(self)
    st = getattr(self, "_ul_stack", None)
    if st is not None:
        st.append(dict(self.underlay) if self.underlay else None); del st[:-100]


def _undo(self):
    st = getattr(self, "_ul_stack", None)
    if self.undo_stack and st:
        self.underlay = st.pop()
    _o_undo(self)
    self.canvas.update()


def _result(self):
    d = _o_result(self)
    if getattr(self, "underlay", None):
        d["underlay"] = dict(self.underlay)
    else:
        d.pop("underlay", None)
    return d


def _grid(self, g):
    """격자 위 · 도형 아래에 밑그림을 깐다."""
    _o_grid(self, g)
    ed = self.ed; u = getattr(ed, "underlay", None); im = _img(ed) if u else None
    if im is None:
        return
    w = u["w"]; h = w * im.height() / max(1, im.width())
    c = self.to_s(u["x"], u["y"]); s = self.scale
    g.save()
    g.setOpacity(u.get("opacity", 0.5))
    g.setRenderHint(QPainter.SmoothPixmapTransform)
    tr = QTransform(); tr.translate(c.x(), c.y()); tr.rotate(-u.get("rot", 0.0))   # 화면 y 는 아래로 → 반시계 + 는 -
    g.setTransform(tr, True)
    g.drawImage(QRectF(-w * s / 2, -h * s / 2, w * s, h * s), im)
    g.restore()


if not getattr(SU.SketchEditor, "_underlay_patched", False):
    SU.SketchEditor.__init__ = _init
    SU.SketchEditor.result_dict = _result
    SU.SketchEditor.checkpoint = _checkpoint
    SU.SketchEditor.undo = _undo
    SU.SketchCanvas._grid = _grid
    SU.SketchEditor._underlay_patched = True
