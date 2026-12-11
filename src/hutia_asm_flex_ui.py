# 휴티아 조립 화면 — 함께 고정 · 유연 하위 조립 단추 (박철중 2026-12-11). hutia_asm_flex.install(app) 이 부른다.
#   [함께 고정]       3D · 트리에서 고른 부품(둘 이상)을 지금 자리 그대로 한 덩어리로 — 트리 줄 끝에 「⛓ 함께 고정.1」
#   [함께 고정 풀기]  고른 부품이 든 묶음을 푼다
#   [유연 ↔ 강체]     트리에서 고른 하위 조립을 유연(안 부품이 따로 자리 잡음) / 강체(통째)로 바꾼다 — 트리 줄에 「(유연)」
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGroupBox, QGridLayout, QPushButton, QLabel

import hutia_asm_flex as F


class FlexTools:
    def __init__(self, panel):
        self.panel = panel; self.app = panel.app
        g = QGroupBox("함께 고정 · 유연 하위 조립"); gl = QGridLayout(g)
        for k, (key, txt, tip, fn) in enumerate((
                ("ft_make", "함께 고정", "함께 고정 — ① 3D · 트리에서 부품 둘 이상 고름(Ctrl) ② 누름 → 지금 자리 그대로 한 덩어리(밖 구속이 하나를 끌면 모두 따라옴, BOM 층은 그대로)", self.make),
                ("ft_free", "함께 고정 풀기", "함께 고정 풀기 — ① 묶음에 든 부품 고름 ② 누름 → 따로 움직임", self.free),
                ("grp_flex", "유연 ↔ 강체", "유연 ↔ 강체 — ① 트리에서 하위 조립 줄 고름 ② 누름 → 유연(안 부품이 위 조립 구속으로 따로 자리 잡음) · 강체(통째로) 바뀜", self.toggle_flex))):
            b = QPushButton(txt); b.setObjectName(key); b.setToolTip(tip); b.clicked.connect(lambda _=False, f=fn: f()); gl.addWidget(b, 0, k)
        self.info = QLabel(""); self.info.setObjectName("flex_info"); self.info.setWordWrap(True); gl.addWidget(self.info, 1, 0, 1, 3)
        lay = panel.layout(); lay.insertWidget(max(0, lay.count() - 1), g)

    def _say(self, s):
        self.info.setText(s); self.panel._say(s)

    def _names(self):
        sub = getattr(self.panel, "sub", None)
        if sub is not None:
            return [n for n in sub._sel_names() if any(p["name"] == n for p in self.app.doc["parts"])]
        a = self.app; out = []
        for q in a.sel_items:
            n = a.doc["parts"][q[0]]["name"]
            if n not in out:
                out.append(n)
        return out

    def _group_sel(self):
        a = self.app; it = a.tree.currentItem(); d = it.data(0, Qt.UserRole) if it else None
        if d and d[0] == "group":
            return d[2]
        sub = getattr(self.panel, "sub", None)
        if sub is not None and getattr(sub, "cur_group", None):
            return sub.cur_group
        S = F._sub()
        g = next((S.group_of(a.doc, n) for n in self._names() if S.group_of(a.doc, n)), None)
        return g["name"] if g else None

    def make(self, names=None):
        a = self.app; names = names or self._names()
        a.push_undo()
        try:
            s = F.fix_together(a.doc, names)
        except Exception as e:
            a.undo_stack.pop(); self._say(f"✗ {e}"); return None
        a.rebuild_all(); self._say(f"「{s['name']}」: {', '.join(s['parts'])} — 한 덩어리로 움직입니다"); return s

    def free(self, name=None):
        a = self.app
        key = name or next((n for n in self._names() if F.set_of(a.doc, n)), None)
        if not key:
            self._say("풀 부품(함께 고정에 든)을 고르세요"); return None
        a.push_undo(); s = F.release(a.doc, key)
        if s is None:
            a.undo_stack.pop(); self._say(f"「{key}」 는 함께 고정에 들어 있지 않습니다"); return None
        a.rebuild_all(); self._say(f"「{s['name']}」 을 풀었습니다"); return s

    def toggle_flex(self, gname=None, on=None):
        a = self.app; gname = gname or self._group_sel()
        if not gname or F._sub().group(a.doc, gname) is None:
            self._say("유연 · 강체를 바꿀 하위 조립을 트리에서 고르세요"); return None
        on = (not F.is_flexible(a.doc, gname)) if on is None else bool(on)
        a.push_undo(); F.set_flexible(a.doc, gname, on); a.rebuild_all()
        self._say(f"하위 조립 「{gname}」: " + ("유연 — 안 부품이 위 조립 구속으로 따로 자리 잡습니다" if on else "강체 — 통째로 움직입니다"))
        return on

    def mark_tree(self):
        """트리 줄에 표시: 함께 고정 묶음 이름 · 유연 하위 조립."""
        a = self.app; t = a.tree
        if t.topLevelItemCount() == 0:
            return

        def walk(it):
            d = it.data(0, Qt.UserRole)
            if d and d[0] == "part" and d[1] is not None and d[1] < len(a.doc["parts"]):
                s = F.set_of(a.doc, a.doc["parts"][d[1]]["name"])
                if s and "⛓" not in it.text(0):
                    it.setText(0, f"{it.text(0)}  ⛓ {s['name']}")
                    it.setToolTip(0, (it.toolTip(0) + "\n" if it.toolTip(0) else "") + f"함께 고정 「{s['name']}」: {', '.join(s['parts'])}")
            elif d and d[0] == "group" and F.is_flexible(a.doc, d[2]) and "유연" not in it.text(0):
                it.setText(0, it.text(0).replace("(하위 조립", "(유연 하위 조립", 1) if "(하위 조립" in it.text(0) else it.text(0) + " (유연)")
                it.setToolTip(0, "유연 하위 조립 — 안 부품이 위 조립 구속으로 따로 자리 잡습니다(BOM 층은 그대로)")
            for k in range(it.childCount()):
                walk(it.child(k))
        for k in range(t.topLevelItemCount()):
            walk(t.topLevelItem(k))


def install(panel):
    a = panel.app
    if getattr(panel, "flex", None) is not None:
        return panel.flex
    tools = FlexTools(panel); panel.flex = tools
    fill0 = a.fill_tree

    def fill_tree():
        fill0(); tools.mark_tree()
    a.fill_tree = fill_tree
    tools.mark_tree()
    return tools
