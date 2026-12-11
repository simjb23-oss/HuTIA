# 휴티아 도면 창 보강 3(김호철 2026-12-11) — hutia_drafting_ui 끝(hutia_drafting_plus_ui 뒤)에서 install() 한 줄로 붙는다.
#   오른쪽 도구 막대 [각도] 다음에 단추 셋(카티아 Drafting 이름):
#     [⌇ 용접 기호(Weld Symbol)]     화살표 끝(이음매) → 꺾인 곳 → 용접 창(종류 · 쪽 · 크기 · 길이 · 둘레 · 현장 · 꼬리)
#     [▦ 구멍 표(Hole Table)]        활성 뷰(구멍이 동그랗게 보이는 뷰)에서 표 놓을 자리(왼쪽 위)를 누름
#     [◑ 부분 단면 고치기(Edit Breakout)]  활성 뷰의 부분 단면 안을 누름 → 새 깊이 · 「구멍」 · 「지우기」
#   부분 단면 깊이 창에 「구멍」을 넣으면 테두리 안 구멍 축까지 판다(3D 가 바뀌면 따라감).
#   용접 기호 · 구멍 표를 두 번 누르면 고치기 창.
import hutia_drafting as DR
import hutia_drafting_more as DM
import hutia_drafting_annot as DA
import hutia_drafting_ui as DU
import hutia_drafting_more_ui as MU
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QFormLayout, QComboBox, QLineEdit, QCheckBox, QDialogButtonBox, QInputDialog)

TOOLS = [("weld", "⌇", "용접 기호", "Weld Symbol"), ("hole_table", "▦", "구멍 표", "Hole Table"),
         ("breakout_edit", "◑", "부분 단면 고치기", "Edit Breakout")]
HINTS = {"weld": "화살표 끝(이음매)을 누르고, 기선이 시작할 꺾인 곳을 누르세요",
         "hole_table": "활성 뷰(구멍이 동그랗게 보이는 뷰)를 고른 뒤 표를 놓을 자리(왼쪽 위)를 누르세요",
         "breakout_edit": "활성 뷰에서 고칠 부분 단면 안쪽을 누르세요"}
DEPTH_PROMPT = "보는 쪽 겉에서 파낼 깊이 mm(빈칸 = 두께 가운데 · 「구멍」 = 테두리 안 구멍 축까지)"


def _install_buttons(win):
    anchor = win.tool_btns.get("dim_ang") or win.tool_btns.get("detail") or win.tool_btns["auxiliary"]
    lay = anchor.parentWidget().layout()
    at = lay.indexOf(anchor) + 1
    for key, icon, ko, en in TOOLS:
        b = DU._btn(f"{icon} {ko}({en})", True); b.setToolTip(f"{en} — {HINTS[key]}")
        b.clicked.connect(lambda _=False, k=key: win.set_tool(k)); lay.insertWidget(at, b); at += 1
        win.tool_btns[key] = b


class WeldDialog(QDialog):
    """용접 기호 값(새로 · 고치기 같이)."""

    def __init__(self, win, it=None):
        super().__init__(win); self.setWindowTitle("Weld Symbol(용접 기호)")
        it = it or {}
        lay = QVBoxLayout(self); fl = QFormLayout(); lay.addLayout(fl)
        self.wtype = QComboBox(); [self.wtype.addItem(n, k) for k, n in DA.WTYPES.items()]
        self.wtype.setCurrentIndex(max(0, self.wtype.findData(it.get("wtype", "fillet"))))
        self.side = QComboBox(); [self.side.addItem(n, k) for k, n in DA.SIDES.items()]
        self.side.setCurrentIndex(max(0, self.side.findData(it.get("side", "arrow"))))
        self.size = QLineEdit(it.get("size", "")); self.size.setPlaceholderText("다리 길이 · 목 두께(예 5 · a4)")
        self.length = QLineEdit(it.get("length", "")); self.length.setPlaceholderText("길이 · 피치(예 50 · 4×50(100))")
        self.tail = QLineEdit(it.get("tail", "")); self.tail.setPlaceholderText("꼬리 글(공정 · 참고, 예 CO2)")
        self.around = QCheckBox("둘레 용접(○)"); self.around.setChecked(bool(it.get("all_around")))
        self.field = QCheckBox("현장 용접(깃발)"); self.field.setChecked(bool(it.get("field")))
        for lab, w in (("종류", self.wtype), ("쪽", self.side), ("크기", self.size), ("길이", self.length), ("꼬리", self.tail)):
            fl.addRow(lab, w)
        fl.addRow(self.around); fl.addRow(self.field)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def values(self):
        return {"wtype": self.wtype.currentData(), "side": self.side.currentData(), "size": self.size.text().strip(),
                "length": self.length.text().strip(), "tail": self.tail.text().strip(),
                "all_around": self.around.isChecked(), "field": self.field.isChecked()}


class WeldEdit(WeldDialog):
    def __init__(self, win, gid):
        self.win, self.gid = win, gid
        super().__init__(win, DM.item(win.dw, gid)); self.setWindowTitle(f"{gid} 고치기 — 용접 기호")

    def accept(self):
        if self.win._do(DM.edit_item, self.win.dw, self.win.doc, self.gid, **self.values()) is not None:
            super().accept()


class HoleTableEdit(QDialog):
    def __init__(self, win, gid):
        super().__init__(win); self.win, self.gid = win, gid
        self.setWindowTitle(f"{gid} 고치기 — 구멍 표")
        it = DM.item(win.dw, gid)
        lay = QVBoxLayout(self); fl = QFormLayout(); lay.addLayout(fl)
        self.origin = QComboBox(); [self.origin.addItem(n, k) for k, n in DA.ORIGINS.items()]
        self.origin.setCurrentIndex(max(0, self.origin.findData(it.get("origin", "corner"))))
        fl.addRow("X · Y 기준", self.origin)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.w = {"origin": self.origin}

    def accept(self):
        if self.win._do(DM.edit_item, self.win.dw, self.win.doc, self.gid, origin=self.origin.currentData()) is not None:
            super().accept()


def _ask_weld(win):
    """새 용접 기호 값 — 시험은 win._weld_auto(dict)로. 취소면 None."""
    auto = getattr(win, "_weld_auto", None)
    if auto is not None:
        return dict(auto)
    d = WeldDialog(win)
    return d.values() if d.exec() == QDialog.Accepted else None


def _ask_depth(win):
    """부분 단면 깊이 — 빈칸 = 두께 가운데 · 「구멍」 = 구멍 축까지. 취소면 False."""
    auto = getattr(win, "_depth_auto", "unset")
    if auto != "unset":
        return auto
    s, ok = QInputDialog.getText(win, "Breakout View(부분 단면)", DEPTH_PROMPT)
    if not ok:
        return False
    return _parse_depth(win, s)


def _parse_depth(win, s):
    s = (s or "").strip()
    if s in ("구멍", "hole"):
        return "hole"
    try:
        return float(s) if s else None
    except ValueError:
        win.say("깊이는 숫자 · 빈칸 · 「구멍」 가운데 하나로 넣으세요"); return False


def _which_breakout(win, v, x, y):
    pv = DR.paper_to_view(win.dw, win.doc, v, x, y)
    for i, bo in enumerate(v.get("breakouts") or []):
        if DA._in_poly(pv, bo["pts"]):
            return i
    return None


def tool_click(win, x, y):
    t = win.tool; dw = win.dw
    if t not in HINTS:
        return False
    if t == "weld":
        win.picks.append((x, y))
        if len(win.picks) < 2:
            win.say("기선이 시작할 꺾인 곳을 누르세요"); win.paper.update(); return True
        tip, knee = win.picks; win.picks = []
        vals = _ask_weld(win)
        if not vals:
            win.say("용접 기호를 넣지 않았습니다"); return True
        view = MU._which_view(win, *tip)
        r = win._do(DA.add_weld, dw, tip, knee, view, **vals)
        if r:
            win.sel_item = r["id"]; win.say(f"{r['id']} 용접 기호 · {DA.weld_label(r)}" + (f" — {view} 에 붙음" if view else ""))
        return True
    vid = dw.get("active_view")
    if not vid:
        win.say("먼저 뷰를 두 번 눌러 활성 뷰로 하세요"); return True
    if t == "hole_table":
        r = win._do(DA.add_hole_table, dw, win.doc, vid, (x, y))
        if r:
            win.sel_item = r["id"]; win.say(f"{r['id']} 구멍 표 — {vid} 의 구멍 {len(r['rows'])}개"); win.set_tool("select")
        return True
    v = DR.view(dw, vid)
    i = _which_breakout(win, v, x, y)
    if i is None:
        win.say("누른 자리에 부분 단면이 없습니다(활성 뷰의 부분 단면 안쪽을 누르세요)"); return True
    auto = getattr(win, "_bo_edit_auto", None)
    if auto is not None:
        s, ok = auto, True
    else:
        s, ok = QInputDialog.getText(win, "부분 단면 고치기", DEPTH_PROMPT + " · 「지우기」 = 이 부분 단면만 지우기")
    if not ok:
        return True
    if (s or "").strip() == "지우기":
        if win._do(DM.delete_breakout, dw, vid, i) is not None:
            win.say(f"{vid} 의 부분 단면 {i + 1}번을 지웠습니다")
        return True
    dep = _parse_depth(win, s)
    if dep is False:
        return True
    bo = win._do(DM.edit_breakout, dw, win.doc, vid, i, depth=dep)
    if bo:
        win.say(f"{vid} 의 부분 단면 {i + 1}번 깊이 " + ("두께 가운데" if bo["depth"] is None else f"{bo['depth']:.3g} mm")
                + (" (구멍 축까지)" if bo.get("depth_to") == "hole" else ""))
    return True


def install():
    W = DU.DraftingWindow
    if getattr(W, "_annot_installed", False):
        return
    W._annot_installed = True
    DU.HINTS.update(HINTS)
    MU._ask_depth = _ask_depth

    o_init = W.__init__

    def __init__(self, *a, **k):
        o_init(self, *a, **k)
        _install_buttons(self)
    W.__init__ = __init__

    o_click = W.paper_click

    def paper_click(self, x, y):
        if not tool_click(self, x, y):
            o_click(self, x, y)
        self.paper.update()
    W.paper_click = paper_click

    o_edit = W.edit_item

    def edit_item(self, gid):
        k = DM.item(self.dw, gid).get("kind")
        if k == "weld":
            d = WeldEdit(self, gid); self._edit_dialog = d; return d
        if k == "holetable":
            d = HoleTableEdit(self, gid); self._edit_dialog = d; return d
        return o_edit(self, gid)
    W.edit_item = edit_item
