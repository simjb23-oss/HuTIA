# 휴티아 「면까지」 · 스케치 도형 화면(주철민 2026-12-10) — hutia_partdesign_ui.attach 끝에서 import 한 줄로 붙는다.
#   포켓 값 창(+ 트리 「고치기」 로 여는 돌출 값 창)에 「끝」(치수 · 다음 면까지 · 마지막 면까지 · XY/XZ/YZ · 고른 면까지) · 끝 면 · 끝에서 더/덜 칸
#   스케처 오른쪽 도구 막대(오프셋 아래)에 [슬롯] [다각형] [코너] [모따기]
import copy
from PySide6.QtWidgets import QDialog, QFormLayout, QVBoxLayout, QLineEdit, QDialogButtonBox, QMessageBox, QAbstractButton
import hutia_partdesign_ui as PDU
import hutia_sketch_ui as SU
import hutia_upto  # noqa: F401
import hutia_sketch_shapes  # noqa: F401

LABELS = [("", "치수"), ("next", "다음 면까지"), ("last", "마지막 면까지"), ("XY", "XY"), ("XZ", "XZ"), ("YZ", "YZ"), ("face", "고른 면까지")]
TO_LABEL = dict(LABELS); TO_KEY = {b: a for a, b in LABELS}
UNTIL_FIELDS = [("until", "끝(Up to)", PDU.COMBO, [b for _, b in LABELS]), ("until_face", "끝 면(고른 면까지)", PDU.FACES, None),
                ("until_offset", "끝에서 더(+) · 덜(−)", PDU.NUM, None)]

# ── 값 창 칸 ──
if not any(k == "until" for k, *_ in PDU.FORMS["pocket"]):
    PDU.FORMS["pocket"] = PDU.FORMS["pocket"] + UNTIL_FIELDS
if "pad" not in PDU.FORMS:  # 돌출은 앱 단추 그대로, 트리 「고치기」 로 이 값 창이 열린다
    _skip = ("through",) + tuple(k for k, *_ in UNTIL_FIELDS)
    PDU.FORMS["pad"] = [x for x in PDU.FORMS["pocket"] if x[0] not in _skip] + [("draft", "구배(°)", PDU.NUM, None)] + UNTIL_FIELDS
    PDU.NAMES["pad"] = "돌출(Pad)"

_orig_make = PDU.FeatureDialog._make
_orig_read = PDU.FeatureDialog.read


def _make(self, key, kind, opts):
    p = self.params
    if key == "until":
        v = p.get("until")
        if isinstance(v, dict) and "face" in v:
            p["until_face"] = [v["face"]]; lab = "고른 면까지"
        else:
            lab = TO_LABEL.get(v or "", str(v))
            if lab not in opts:   # 기준면 id · pub: 이름 — 목록에 더해 둔다
                opts = list(opts) + [lab]
        keep = p.get("until"); p["until"] = lab
        try:
            return _orig_make(self, key, kind, opts)
        finally:
            p["until"] = keep
    if key == "until_offset" and p.get(key) in (None, ""):
        p[key] = 0.0
    if key == "until_face" and p.get(key) is None:
        p[key] = []
    if key == "draft" and p.get(key) in (None, ""):
        p[key] = 0.0
    return _orig_make(self, key, kind, opts)


def _read(self):
    if self.ftype == "pad":   # 포켓과 같은 단면 고르기(profile 「sketch」 → 스케치 칸)
        self.ftype = "pocket"
        try:
            p = _orig_read(self)
        finally:
            self.ftype = "pad"
    else:
        p = _orig_read(self)
    if "until" in p:
        lab = p["until"]; key = TO_KEY.get(lab, lab)
        if key == "face":
            if not p.get("until_face"):
                raise ValueError("「고른 면까지」 — 3D 에서 끝 면을 고르고 [3D 에서 고른 것 쓰기]")
            key = {"face": p["until_face"][0]}
        p["until"] = key
        p.pop("until_face", None)
    return p


PDU.FeatureDialog._make = _make
PDU.FeatureDialog.read = _read


# ── 스케처 단추 ──
def _values(ed, title, fields):
    """[(이름, 기본값)] 값 묻는 작은 창 → {이름: 숫자} 또는 None."""
    dlg = QDialog(ed); dlg.setWindowTitle(title); lay = QVBoxLayout(dlg); fl = QFormLayout(); lay.addLayout(fl)
    ws = {}
    for k, v in fields:
        w = QLineEdit(f"{v:g}"); fl.addRow(k, w); ws[k] = w
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject)
    lay.addWidget(bb)
    ed._shape_dialog = (dlg, ws)          # 화면 시험이 값을 넣는 자리
    if getattr(ed, "_shape_auto", None) is not None:
        for k, v in ed._shape_auto.items():
            ws[k].setText(str(v))
        ok = True
    else:
        ok = dlg.exec() == QDialog.Accepted
    if not ok:
        return None
    try:
        return {k: float(w.text()) for k, w in ws.items()}
    except ValueError:
        QMessageBox.warning(ed, "휴티아", "숫자를 넣으세요"); return None


def _done(ed, n0, msg):
    ed.exprs.extend([None] * (len(ed.sk.cons) - n0))
    ed.sel = []; ed.after_change(); ed.say(msg)


def slot_tool(ed):
    v = _values(ed, "슬롯(Slot)", [("가운데1 X", 0.0), ("가운데1 Y", 0.0), ("가운데2 X", 30.0), ("가운데2 Y", 0.0), ("반지름", 5.0)])
    if v is None:
        return
    ed.checkpoint(); n0 = len(ed.sk.cons)
    try:
        ed.sk.slot(v["가운데1 X"], v["가운데1 Y"], v["가운데2 X"], v["가운데2 Y"], v["반지름"])
    except ValueError as e:
        ed.undo_stack.pop(); ed.say(f"⚠ {e}"); return
    _done(ed, n0, "슬롯을 만들었습니다 — 반지름 치수를 두 번 눌러 고칠 수 있습니다")


def polygon_tool(ed):
    v = _values(ed, "다각형(Polygon)", [("가운데 X", 0.0), ("가운데 Y", 0.0), ("반지름(꼭짓점까지)", 10.0), ("꼭짓점 수", 6.0), ("돌림(°)", 0.0)])
    if v is None:
        return
    ed.checkpoint(); n0 = len(ed.sk.cons)
    try:
        ed.sk.polygon(v["가운데 X"], v["가운데 Y"], v["반지름(꼭짓점까지)"], int(v["꼭짓점 수"]), v["돌림(°)"])
    except ValueError as e:
        ed.undo_stack.pop(); ed.say(f"⚠ {e}"); return
    _done(ed, n0, f"{int(v['꼭짓점 수'])}각형을 만들었습니다")


def _two_lines(ed, what):
    L = ed.picked("l")
    if len(L) != 2:
        ed.say(f"{what}: 맞닿은 선 두 개를 고르세요(Ctrl+누르기)"); return None
    return L


def corner_tool(ed, r=None):
    L = _two_lines(ed, "코너")
    if L is None:
        return
    if r is None:
        r, _ = ed._ask("코너 반지름", 3.0)
        if r is None:
            return
    ed.checkpoint(); n0 = len(ed.sk.cons)
    try:
        ed.sk.corner(L[0], L[1], r)
    except ValueError as e:
        ed.undo_stack.pop(); ed.say(f"⚠ {e}"); return
    _done(ed, n0, f"코너 R{r:g} — 두 선 길이 치수는 원래 꼭짓점까지로 남습니다")


def chamfer_tool(ed, d=None):
    L = _two_lines(ed, "모따기")
    if L is None:
        return
    if d is None:
        d, _ = ed._ask("모따기 길이", 2.0)
        if d is None:
            return
    ed.checkpoint(); n0 = len(ed.sk.cons)
    try:
        ed.sk.chamfer(L[0], L[1], d)
    except ValueError as e:
        ed.undo_stack.pop(); ed.say(f"⚠ {e}"); return
    _done(ed, n0, f"모따기 {d:g}")


BUTTONS = [("⊂⊃ 슬롯(Slot)", "Slot — 가운데 두 점 · 반지름으로 긴 구멍 모양", slot_tool),
           ("⬡ 다각형(Polygon)", "Polygon — 가운데 · 반지름 · 꼭짓점 수로 정다각형", polygon_tool),
           ("◜ 코너(Corner)", "Corner — 맞닿은 선 두 개를 고르고 반지름으로 둥글게", corner_tool),
           ("◸ 모따기(Chamfer)", "Chamfer — 맞닿은 선 두 개를 고르고 길이만큼 비스듬히 자름", chamfer_tool)]

_orig_init = SU.SketchEditor.__init__


def _init(self, *a, **k):
    _orig_init(self, *a, **k)
    off = next((b for b in self.findChildren(QAbstractButton) if b.text().startswith("⧉")), None)
    if off is None:
        return
    lay = off.parentWidget().layout(); at = lay.indexOf(off) + 1
    self.shape_btns = {}
    for text, tip, fn in BUTTONS:
        b = SU._btn(text); b.setToolTip(tip); b.clicked.connect(lambda _=False, f=fn: f(self))
        lay.insertWidget(at, b); at += 1; self.shape_btns[fn.__name__] = b


if not getattr(SU.SketchEditor, "_shapes_patched", False):
    SU.SketchEditor.__init__ = _init
    SU.SketchEditor._shapes_patched = True
