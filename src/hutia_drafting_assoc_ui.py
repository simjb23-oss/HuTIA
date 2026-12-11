# 휴티아 도면 작업대 화면 보강 2(주철민 2026-12-11) — hutia_drafting_ui 끝에서 install() 한 줄로 붙는다(hutia_drafting_more_ui 뒤).
#   오른쪽 도구 막대 「Annotations · 주석」 묶음:
#     [┼ 중심선 켜기/끄기(Center Line)]          고른 뷰(없으면 활성 뷰)의 자동 중심선 · 축선
#     [Ⓐ 데이텀 놓기(Datum Feature)]             뷰의 면 모서리(평면) · 옆선(원통)을 누르면 다음 글자로 데이텀
#     [⌖ 기준 체계(Datum Reference Frame)]       기하공차 종류마다 1차 · 2차 · 3차 데이텀 고르기
#     [✎ 데이텀 고치기(Datum)]                   글자 · 이름 바꾸기 · 옮기기(다음 누른 면으로) · 지우기
#   3D 가 바뀌어 다시 붙지 못한 그림 · 데이텀은 빨간 「떨어짐」으로 보이고 트리에 ⚠ 가 붙는다 — 끌어 옮기면 그 자리에서 다시 붙는다.
from PySide6.QtWidgets import QDialog, QFormLayout, QVBoxLayout, QHBoxLayout, QLineEdit, QComboBox, QDialogButtonBox, QPushButton, QLabel

import hutia_drafting as DR
import hutia_drafting_assoc as DS
import hutia_drawing_auto as DA
import hutia_drafting_ui as DU

HINTS = {"datum": "데이텀으로 쓸 면의 모서리(평면) · 옆선(원통)을 뷰에서 누르세요",
         "datum_move": "데이텀을 옮길 면을 뷰에서 누르세요"}
KINDS = ["parallelism", "perpendicularity", "angularity", "position", "concentricity", "symmetry", "runout", "total_runout", "profile_surface"]


def _install_buttons(win):
    lay = win.tool_btns["auxiliary"].parentWidget().layout()
    at = lay.indexOf(win.tool_btns["g_ext"]) + 1 if "g_ext" in win.tool_btns else lay.count() - 1
    lay.insertWidget(at, DU._head("Annotations · 주석")); at += 1
    b = DU._btn("┼ 중심선 켜기/끄기(Center Line)"); b.setToolTip("Center Line · Axis Line — 고른 뷰의 구멍 · 축 중심선을 켜고 끕니다")
    b.clicked.connect(lambda: toggle_centerlines(win)); lay.insertWidget(at, b); at += 1
    b = DU._btn("Ⓐ 데이텀 놓기(Datum Feature)", True); b.setToolTip(f"Datum Feature — {HINTS['datum']}")
    b.clicked.connect(lambda: win.set_tool("datum")); lay.insertWidget(at, b); at += 1; win.tool_btns["datum"] = b
    b = DU._btn("⌖ 기준 체계(Datum Reference Frame)"); b.clicked.connect(lambda: frame_dialog(win).exec()); lay.insertWidget(at, b); at += 1
    b = DU._btn("✎ 데이텀 고치기(Datum)"); b.clicked.connect(lambda: datum_dialog(win).exec()); lay.insertWidget(at, b); at += 1


def toggle_centerlines(win):
    vid = win.sel or win.dw.get("active_view")
    if not vid:
        win.say("중심선을 켜고 끌 뷰를 고르세요"); return None
    v = DR.view(win.dw, vid); on = v.get("centerlines") is False
    win._do(DS.set_centerlines, win.dw, vid, on)
    win.say(f"{vid} 중심선 {'켬' if on else '끔'}")
    return on


def tool_click(win, x, y):
    if win.tool not in ("datum", "datum_move"):
        return False
    vid = win.view_at(x, y)
    if not vid:
        win.say("뷰 안의 면 모서리를 누르세요"); return True
    if win.tool == "datum":
        d = win._do(DS.add_datum, win.dw, win.doc, vid, x, y)
        if d:
            win.say(f"데이텀 {d['letter']}: {d['name']} ({vid})")
    else:
        letter = getattr(win, "_datum_moving", None)
        d = win._do(DS.move_datum, win.dw, win.doc, letter, vid, x, y)
        if d:
            win.say(f"데이텀 {letter} 을 옮겼습니다: {d['name']}"); win.set_tool("select")
    return True


class FrameDialog(QDialog):
    """기하공차 종류 → 1차 · 2차 · 3차 데이텀."""

    def __init__(self, win):
        super().__init__(win); self.win = win; self.setWindowTitle("Datum Reference Frame(기준 체계)")
        lay = QVBoxLayout(self); fl = QFormLayout(); lay.addLayout(fl)
        self.kind = QComboBox()
        for k in KINDS:
            self.kind.addItem(f"{DA.SYM_NAMES.get(k, k)}  {k}", k)
        self.kind.currentIndexChanged.connect(self.load)
        fl.addRow("기하공차", self.kind)
        letters = [""] + [d["letter"] for d in DS.datums(win.dw, win.doc)]
        self.refs = []
        for name in ("1차(Primary)", "2차(Secondary)", "3차(Tertiary)"):
            c = QComboBox(); [c.addItem(t, t) for t in letters]; fl.addRow(name, c); self.refs.append(c)
        self.auto = QPushButton("자동으로 되돌리기"); self.auto.clicked.connect(self.reset); lay.addWidget(self.auto)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        lay.addWidget(bb); self.load()

    def load(self):
        fr = (DS._gdt(self.win.dw) or {}).get("frames", {}).get(self.kind.currentData(), [])
        for i, c in enumerate(self.refs):
            c.setCurrentIndex(max(0, c.findData(fr[i] if i < len(fr) else "")))

    def values(self):
        return [c.currentData() for c in self.refs if c.currentData()]

    def reset(self):
        if self.win._do(DS.set_frame, self.win.dw, self.win.doc, self.kind.currentData(), None) is None:
            self.win.say("자동 기준 체계로 되돌렸습니다")
        super().accept()

    def accept(self):
        r = self.win._do(DS.set_frame, self.win.dw, self.win.doc, self.kind.currentData(), self.values())
        if r is not None:
            self.win.say(f"{DA.SYM_NAMES.get(self.kind.currentData())} | " + (" | ".join(r) or "데이텀 없음")); super().accept()


class DatumDialog(QDialog):
    """데이텀 글자 · 이름 바꾸기 · 옮기기 · 지우기."""

    def __init__(self, win):
        super().__init__(win); self.win = win; self.setWindowTitle("Datum(데이텀 고치기)")
        lay = QVBoxLayout(self); fl = QFormLayout(); lay.addLayout(fl)
        self.pick = QComboBox()
        for d in DS.datums(win.dw, win.doc):
            self.pick.addItem(f"{d['letter']}: {d['name']}" + ("  ⚠ 떨어짐" if d.get("status") == "lost" else ""), d["letter"])
        self.letter = QLineEdit(); self.name = QLineEdit()
        self.pick.currentIndexChanged.connect(self.load)
        fl.addRow("데이텀", self.pick); fl.addRow("새 글자", self.letter); fl.addRow("이름", self.name)
        row = QHBoxLayout(); lay.addLayout(row)
        self.move_b = QPushButton("다른 면으로 옮기기"); self.move_b.clicked.connect(self.move); row.addWidget(self.move_b)
        self.del_b = QPushButton("지우기"); self.del_b.clicked.connect(self.delete); row.addWidget(self.del_b)
        self.note = QLabel(""); lay.addWidget(self.note)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        lay.addWidget(bb); self.load()

    def load(self):
        d = next((d for d in DS.datums(self.win.dw, self.win.doc) if d["letter"] == self.pick.currentData()), None)
        self.letter.setText(d["letter"] if d else ""); self.name.setText(d["name"] if d else "")

    def move(self):
        self.win._datum_moving = self.pick.currentData(); self.win.set_tool("datum_move")
        self.win.say(f"데이텀 {self.pick.currentData()} — " + HINTS["datum_move"]); super().accept()

    def delete(self):
        uses = self.win._do(DS.delete_datum, self.win.dw, self.win.doc, self.pick.currentData())
        if uses is not None:
            self.win.say(f"데이텀 {self.pick.currentData()} 을 지웠습니다" +
                         (f" — 이 글자를 쓰던 틀({', '.join(DA.SYM_NAMES.get(k, k) for k in uses)})은 빨갛게 보입니다. 기준 체계를 고치세요" if uses else ""))
            super().accept()

    def accept(self):
        old = self.pick.currentData()
        if not old:
            return super().accept()
        r = self.win._do(DS.rename_datum, self.win.dw, self.win.doc, old, self.letter.text().strip() or old, self.name.text().strip() or None)
        if r is not None:
            self.win.say(f"데이텀 {old} → {r['letter']}: {r['name']}"); super().accept()


def frame_dialog(win):
    d = FrameDialog(win); win._frame_dialog = d
    return d


def datum_dialog(win):
    d = DatumDialog(win); win._datum_dialog = d
    return d


def install():
    W = DU.DraftingWindow
    if getattr(W, "_assoc_installed", False):
        return
    W._assoc_installed = True
    DU.HINTS.update(HINTS)
    o_init = W.__init__

    def __init__(self, *a, **k):
        o_init(self, *a, **k)
        _install_buttons(self); self.set_tool("select")
    W.__init__ = __init__
    W.frame_dialog = frame_dialog
    W.datum_dialog = datum_dialog
    o_click = W.paper_click

    def paper_click(self, x, y):
        if not tool_click(self, x, y):
            o_click(self, x, y)
    W.paper_click = paper_click
