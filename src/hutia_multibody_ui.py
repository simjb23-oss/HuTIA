# 휴티아 멀티바디 · 퍼블리케이션 화면(주철민 2026-12-10) — hutia_partdesign_ui.attach 끝에서 붙는다(hutia_app.py 는 고치지 않음).
#   부품 설계 탭 단추: [바디](새 바디 = 작업 중인 바디) · [불리언](바디 더하기 · 빼기 · 교차) · [공개](3D 에서 고른 면 · 모서리에 이름 붙이기)
#   설계 트리: 바디 안 작업에 「⟨바디.1⟩」, 작업 중인 바디 굵게, 오른쪽 단추 「작업 중인 바디로」 · 「파트 바디로 돌아가기」
from PySide6.QtWidgets import (QDialog, QFormLayout, QVBoxLayout, QHBoxLayout, QLineEdit, QComboBox, QLabel, QPushButton,
                               QDialogButtonBox, QToolButton, QListWidget, QMessageBox)
from PySide6.QtCore import Qt, QSize
import hutia_model as M
import hutia_multibody as MB

TOOLS = [("mb_body", "▣", "바디", "새 바디를 만들고 작업 중인 바디로 정합니다 — 뒤 작업은 그 바디 안에 만들어집니다"),
         ("mb_bool", "⊕", "불리언", "바디를 다른 바디(기본 파트 바디)에 더하기 · 빼기 · 교차"),
         ("mb_pub", "⚑", "공개", "3D 에서 고른 면 · 모서리에 이름을 붙여 다른 부품이 「pub:부품/이름」 · 「@부품/이름.cz」 로 씁니다")]
OPS = [("union", "더하기"), ("cut", "빼기"), ("intersect", "교차")]


class BoolDialog(QDialog):
    """바디 더하기 · 빼기 · 교차."""

    def __init__(self, ui, pi):
        super().__init__(ui.app); self.ui = ui; self.pi = pi
        self.setWindowTitle("바디 불리언")
        part = ui.app.doc["parts"][pi]; bl = MB.bodies(part)
        free = [b for b in bl if b["consumed_by"] is None]
        lay = QVBoxLayout(self); fl = QFormLayout(); lay.addLayout(fl)
        self.src = QComboBox(); self.op = QComboBox(); self.dst = QComboBox()
        for b in free:
            if b["id"] != MB.MAIN:
                self.src.addItem(b["name"], b["id"])
            self.dst.addItem(b["name"], b["id"])
        for k, n in OPS:
            self.op.addItem(n, k)
        wb = part.get("work_body")
        if wb and self.src.findData(wb) >= 0:
            self.src.setCurrentIndex(self.src.findData(wb))
        fl.addRow("넣을 바디", self.src); fl.addRow("방법", self.op); fl.addRow("받는 바디", self.dst)
        self.status = QLabel(""); lay.addWidget(self.status)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); lay.addWidget(bb)
        if self.src.count() == 0:
            self.status.setText("합칠 바디가 없습니다 — 먼저 [바디] 로 새 바디를 만드세요"); bb.button(QDialogButtonBox.Ok).setEnabled(False)

    def accept(self):
        src, dst = self.src.currentData(), self.dst.currentData()
        if src == dst:
            self.status.setText("넣을 바디와 받는 바디가 같습니다"); return
        app = self.ui.app; part = app.doc["parts"][self.pi]
        app.push_undo()
        f = MB.combine(part, src, self.op.currentData(), dst)
        app.rebuild_all()
        err = app.built[self.pi][1].get(f["id"]) if self.pi < len(app.built) else None
        self.ui.say(f"{f['name']}: {MB.body_name(part, src)} → {MB.body_name(part, dst)}" + (f" — ⚠ {err}" if err else ""), bool(err))
        super().accept()


class PubDialog(QDialog):
    """공개(퍼블리케이션): 3D 에서 고른 면 · 모서리에 이름을 붙이고, 공개 목록 · 쓰는 곳을 본다."""

    def __init__(self, ui, pi):
        super().__init__(ui.app); self.ui = ui; self.pi = pi
        app = ui.app; part = app.doc["parts"][pi]
        self.setWindowTitle(f"공개 — {part['name']}")
        lay = QVBoxLayout(self); fl = QFormLayout(); lay.addLayout(fl)
        self.name = QLineEdit(); self.kind = QComboBox()
        for k, n in (("face", "면"), ("axis", "축"), ("edge", "모서리")):
            self.kind.addItem(n, k)
        self.sel = [q for q in app.sel_items if q[0] == pi]
        if self.sel:
            k, i = self.sel[0][1], self.sel[0][2]
            s = app.built[pi][0]
            if k == "edge":
                self.kind.setCurrentIndex(self.kind.findData("edge"))
            elif s is not None and s.val().Faces()[i].geomType() in ("CYLINDER", "CONE"):
                self.kind.setCurrentIndex(self.kind.findData("axis"))
        fl.addRow("이름", self.name); fl.addRow("종류", self.kind)
        self.info = QLabel("고른 것: " + (f"{'면' if self.sel[0][1] == 'face' else '모서리'} {self.sel[0][2]}" if self.sel else
                                          "없음 — 3D 에서 면 · 모서리를 먼저 누르세요"))
        lay.addWidget(self.info)
        lay.addWidget(QLabel("공개한 이름(다른 부품: pub:부품/이름 · @부품/이름.cz)"))
        self.list = QListWidget(); lay.addWidget(self.list)
        row = QHBoxLayout(); self.b_del = QPushButton("고른 이름 지우기"); self.b_del.clicked.connect(self.remove); row.addWidget(self.b_del)
        row.addStretch(); lay.addLayout(row)
        self.status = QLabel(""); lay.addWidget(self.status)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Close)
        bb.button(QDialogButtonBox.Ok).setText("공개"); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.fill()

    def fill(self):
        app = self.ui.app; part = app.doc["parts"][self.pi]
        self.list.clear()
        for q in part.get("pubs", []):
            users = MB.users_of(app.doc, f"{part['name']}/{q['name']}")
            kind = {"face": "면", "axis": "축", "edge": "모서리"}[q["kind"]]
            self.list.addItem(f"{q['name']}  [{kind}]" + (f"  ← {', '.join(f'{a}/{c}' for a, _, c in users)}" if users else ""))

    def accept(self):
        name = self.name.text().strip()
        if not self.sel:
            self.status.setText("3D 에서 면 · 모서리를 먼저 고르세요"); return
        app = self.ui.app; part = app.doc["parts"][self.pi]; s = app.built[self.pi][0]
        k, i = self.sel[0][1], self.sel[0][2]
        try:
            app.push_undo()
            MB.publish(part, name, self.kind.currentData(), s, i, src=k)
        except RuntimeError as e:
            self.status.setText(f"⚠ {e}"); return
        self.ui.say(f"공개: {part['name']}/{name} — 다른 부품에서 「pub:{part['name']}/{name}」 로 씁니다")
        self.fill(); self.name.clear()

    def remove(self):
        it = self.list.currentItem()
        if it is None:
            return
        name = it.text().split("  ")[0]; part = self.ui.app.doc["parts"][self.pi]
        users = MB.users_of(self.ui.app.doc, f"{part['name']}/{name}")
        if users:
            self.status.setText(f"⚠ 「{name}」 은 {', '.join(f'{a}/{c}' for a, _, c in users)} 이(가) 쓰고 있어 지울 수 없습니다"); return
        self.ui.app.push_undo(); MB.unpublish(part, name); self.fill()


class MultiBodyUI:
    def __init__(self, bench):
        self.bench = bench; self.app = bench.app; self.buttons = {}; self.dialog = None
        self._add_buttons()
        self._orig_menu, self._orig_fill = bench.menu_for, bench.fill_tree
        bench.menu_for = self.menu_for
        bench.fill_tree = self.fill_tree
        self.app.fill_tree = self.fill_tree

    def say(self, msg, bad=False):
        self.bench._say(msg, bad)

    def _add_buttons(self):
        app = self.app
        page = app.tabs.widget(app.wb_keys.index("wb_part")) if "wb_part" in getattr(app, "wb_keys", []) else None
        if page is None:
            return
        hl = page.layout()
        at = next((i for i in range(hl.count()) if hl.itemAt(i).spacerItem() is not None), hl.count())
        for key, glyph, name, tip in TOOLS:
            b = QToolButton(); b.setIcon(app._icon(glyph, "#6a1b9a")); b.setIconSize(QSize(30, 30)); b.setText(name)
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setAutoRaise(True); b.setMinimumWidth(62); b.setToolTip(tip)
            b.setObjectName(f"pd_{key}"); b.clicked.connect(lambda _=False, k=key: self.run(k))
            hl.insertWidget(at, b); at += 1; self.buttons[key] = b

    def run(self, key, pi=None):
        app = self.app; pi = app.cur_part if pi is None else pi; part = app.doc["parts"][pi]
        if key == "mb_body":
            app.push_undo(); f = MB.add_body(part); app.rebuild_all()
            self.say(f"{f['name']} 를 만들었습니다 — 이제 새 작업은 {f['name']} 안에 만들어집니다([불리언] 으로 파트 바디에 합침)")
            return f
        if self.dialog is not None and self.dialog.isVisible():
            self.dialog.reject()
        if key == "mb_bool":
            self.dialog = BoolDialog(self, pi)
        else:
            if app.built[pi][0] is None:
                QMessageBox.information(app, "휴티아", "먼저 입체를 만드세요."); return None
            self.dialog = PubDialog(self, pi)
        self.dialog.show()
        return self.dialog

    def set_work(self, pi, bid):
        part = self.app.doc["parts"][pi]
        self.app.push_undo(); MB.set_work_body(part, bid); self.fill_tree()
        self.say(f"작업 중인 바디: {MB.body_name(part, bid)}")

    def menu_for(self, item):
        m = self._orig_menu(item)
        if m is None:
            return None
        kind, pi, fid = item.data(0, Qt.UserRole)
        part = self.app.doc["parts"][pi]; f = self.bench.feature(pi, fid)
        if not MB.is_multi(part):
            return m
        m.addSeparator()
        if f["type"] == "body" and part.get("work_body") != fid and not any(b["id"] == fid and b["consumed_by"] for b in MB.bodies(part)):
            a = m.addAction("작업 중인 바디로"); a.triggered.connect(lambda: self.set_work(pi, fid))
        if part.get("work_body"):
            a = m.addAction("파트 바디로 돌아가기"); a.triggered.connect(lambda: self.set_work(pi, ""))
        return m

    def fill_tree(self):
        self._orig_fill()
        for pi, part in enumerate(self.app.doc["parts"]):
            if not MB.is_multi(part):
                continue
            wb = part.get("work_body") or MB.MAIN
            for f in part["features"]:
                it = self.bench._item(pi, f["id"])
                if it is None:
                    continue
                if f.get("body"):
                    it.setText(0, f"{it.text(0)}  ⟨{MB.body_name(part, f['body'])}⟩")
                elif f["type"] in MB.BOOLS:
                    p = f["params"]
                    it.setText(0, f"{it.text(0)}  ⟨{MB.body_name(part, p.get('body'))} → {MB.body_name(part, p.get('target'))}⟩")
                if f["type"] == "body" and f["id"] == wb:
                    ft = it.font(0); ft.setBold(True); it.setFont(0, ft); it.setText(0, it.text(0) + "  ✎ 작업 중")


def attach(bench):
    if getattr(bench, "mb_ui", None) is None:
        bench.mb_ui = MultiBodyUI(bench)
    return bench.mb_ui
