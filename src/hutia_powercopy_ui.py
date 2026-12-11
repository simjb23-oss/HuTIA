# 휴티아 파워카피 · UDF 화면(주철민 2026-12-11) — hutia_partdesign_ui.attach 끝에서 붙는다(hutia_app.py 는 고치지 않음).
#   부품 설계 탭 단추: [파워카피](고른 작업들 → 틀 만들기, 목록에 저장 · 파일로 내보내기) · [틀 넣기](파워카피로 펼치거나 UDF 하나로)
#   트리 오른쪽 단추: 보통 작업 「파워카피로 만들기…」 · UDF 「UDF 값 고치기…」 「UDF 풀기(Explode)」
#   틀 목록은 doc["powercopies"](문서와 같이 저장), 파일은 *.hpc.json(다른 문서 · 다른 사람과 나눔).
import copy
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLineEdit, QComboBox, QLabel, QPushButton, QCheckBox,
                               QListWidget, QListWidgetItem, QDialogButtonBox, QToolButton, QFileDialog, QMessageBox)
from PySide6.QtCore import Qt, QSize
import hutia_model as M
import hutia_powercopy as PC

TOOLS = [("pc_make", "⧉", "파워카피", "고른 작업들(쓰는 스케치는 저절로)을 틀로 만듭니다 — 넣을 자리(평면 · 면) · 바꿀 값(파라미터)을 알아서 찾습니다"),
         ("pc_insert", "⧈", "틀 넣기", "만든 틀을 이 부품에 넣습니다 — 작업들로 펼치기(파워카피) 또는 작업 하나로(UDF)")]


def _plane_choices(part, upto_id=None):
    """넣을 자리(평면) 고르기 목록: 기본 평면 + 이 부품 기준면(넣는 자리보다 앞) + 공개 이름."""
    out = [("XY", "XY"), ("XZ", "XZ"), ("YZ", "YZ")]
    for f in part["features"]:
        if upto_id and f["id"] == upto_id:
            break
        if f["type"] == "datum":
            out.append((f["id"], f"{f['name']} ({f['id']})"))
    for name in (part.get("pubs") or {}):
        out.append((f"pub:{part.get('name', '')}/{name}", f"공개 {name}"))
    return out


class MakeDialog(QDialog):
    """파워카피 만들기: 작업 고르기(체크) → 넣을 자리 · 값 미리 보기 → 목록에 저장 / 파일로."""

    def __init__(self, ui, pi, pre=()):
        super().__init__(ui.app); self.ui = ui; self.app = ui.app; self.pi = pi
        self.setWindowTitle("파워카피 만들기(PowerCopy Creation)")
        part = self.app.doc["parts"][pi]
        lay = QVBoxLayout(self); fl = QFormLayout(); lay.addLayout(fl)
        self.name = QLineEdit(f"틀{len(PC.catalog(self.app.doc)) + 1}"); fl.addRow("틀 이름", self.name)
        lay.addWidget(QLabel("넣을 작업(쓰는 스케치는 저절로 같이 들어갑니다)"))
        self.list = QListWidget(); lay.addWidget(self.list)
        for f in part["features"]:
            it = QListWidgetItem(f"{f['name']}  [{M.FEATURES.get(f['type'], (f['type'],))[0]}]")
            it.setData(Qt.UserRole, f["id"]); it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if f["id"] in pre else Qt.Unchecked)
            self.list.addItem(it)
        self.list.itemChanged.connect(self.refresh)
        self.view = QLabel(""); self.view.setWordWrap(True); self.view.setTextInteractionFlags(Qt.TextSelectableByMouse); lay.addWidget(self.view)
        self.tpl = None
        hb = QHBoxLayout(); lay.addLayout(hb)
        self.b_save = QPushButton("목록에 저장"); self.b_file = QPushButton("파일로 내보내기…"); self.b_close = QPushButton("닫기")
        for b in (self.b_save, self.b_file, self.b_close):
            hb.addWidget(b)
        self.b_save.clicked.connect(self.save); self.b_file.clicked.connect(lambda: self.export()); self.b_close.clicked.connect(self.reject)
        self.refresh()

    def picked(self):
        return [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count()) if self.list.item(i).checkState() == Qt.Checked]

    def refresh(self, *_):
        ids = self.picked()
        if not ids:
            self.tpl = None; self.view.setText("작업을 하나 이상 고르세요"); self.b_save.setEnabled(False); self.b_file.setEnabled(False); return
        part = self.app.doc["parts"][self.pi]
        self.tpl = PC.make(part, ids, self.name.text().strip() or "틀", self.app.doc)
        self.view.setText("\n".join(PC.describe(self.tpl))); self.b_save.setEnabled(True); self.b_file.setEnabled(True)

    def save(self):
        self.refresh()
        if self.tpl is None:
            return None
        self.tpl["name"] = self.name.text().strip() or self.tpl["name"]
        self.app.push_undo(); PC.add_to_catalog(self.app.doc, self.tpl)
        self.ui.say(f"틀 「{self.tpl['name']}」 을 목록에 저장했습니다 — [틀 넣기] 로 넣습니다")
        self.accept(); return self.tpl

    def export(self, path=None):
        self.refresh()
        if self.tpl is None:
            return None
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, "파워카피 내보내기", f"{self.tpl['name']}.hpc.json", "휴티아 파워카피 (*.hpc.json *.json)")
            if not path:
                return None
        PC.save_catalog(path, [self.tpl]); self.ui.say(f"내보냄: {path}")
        return path


class InsertDialog(QDialog):
    """틀 넣기: 틀 고르기 → 넣을 자리(평면 목록 · 3D 에서 고른 면) · 값 → 파워카피(펼침) / UDF(작업 하나)."""

    def __init__(self, ui, pi, udf_fid=None):
        super().__init__(ui.app); self.ui = ui; self.app = ui.app; self.pi = pi; self.udf_fid = udf_fid
        part = self.app.doc["parts"][pi]
        self.setWindowTitle("UDF 값 고치기" if udf_fid else "틀 넣기(Instantiate)")
        lay = QVBoxLayout(self); top = QFormLayout(); lay.addLayout(top)
        self.pick = QComboBox(); top.addRow("틀", self.pick)
        self.b_load = QPushButton("파일에서 읽기…"); top.addRow("", self.b_load); self.b_load.clicked.connect(lambda: self.load())
        self.mode = QComboBox(); self.mode.addItem("파워카피 — 작업들로 펼치기", "pc"); self.mode.addItem("UDF — 작업 하나로(안은 감춤)", "udf")
        top.addRow("넣는 방식", self.mode)
        self.prefix = QLineEdit(""); self.prefix.setPlaceholderText("비우면 틀 이름+번호"); top.addRow("새 파라미터 앞 이름", self.prefix)
        self.form_box = QVBoxLayout(); lay.addLayout(self.form_box); self.form = None
        self.status = QLabel(""); self.status.setWordWrap(True); lay.addWidget(self.status)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.tpls = list(PC.catalog(self.app.doc))
        if udf_fid:
            f = self.ui.bench.feature(pi, udf_fid)
            self.tpls = [f["params"]["tpl"]]
            self.mode.setCurrentIndex(1); self.mode.setEnabled(False); self.prefix.setEnabled(False); self.b_load.setEnabled(False)
        for t in self.tpls:
            self.pick.addItem(t["name"])
        self.pick.currentIndexChanged.connect(self._fill); self.mode.currentIndexChanged.connect(lambda *_: self._fill())
        self._fill()

    def tpl(self):
        i = self.pick.currentIndex()
        return self.tpls[i] if 0 <= i < len(self.tpls) else None

    def load(self, path=None):
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, "파워카피 읽기", "", "휴티아 파워카피 (*.hpc.json *.json)")
            if not path:
                return 0
        try:
            items = PC.load_catalog(path)
        except (OSError, ValueError) as e:
            self.status.setText(f"⚠ {e}"); return 0
        self.app.push_undo()
        for t in items:
            PC.add_to_catalog(self.app.doc, t)
        self.tpls = list(PC.catalog(self.app.doc)); self.pick.blockSignals(True); self.pick.clear()
        for t in self.tpls:
            self.pick.addItem(t["name"])
        self.pick.blockSignals(False); self.pick.setCurrentIndex(len(self.tpls) - 1); self._fill()
        return len(items)

    def _fill(self, *_):
        while self.form_box.count():
            w = self.form_box.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        self.ins, self.vals = {}, {}
        t = self.tpl()
        if t is None:
            self.status.setText("목록에 틀이 없습니다 — [파워카피] 로 먼저 만들거나 파일에서 읽으세요"); return
        from PySide6.QtWidgets import QWidget
        box = QWidget(); fl = QFormLayout(box); self.form_box.addWidget(box)
        part = self.app.doc["parts"][self.pi]
        cur = self.ui.bench.feature(self.pi, self.udf_fid) if self.udf_fid else None
        given_in = cur["params"].get("inputs", {}) if cur else {}
        given_v = cur["params"].get("values", {}) if cur else {}
        for i in t["inputs"]:
            now = given_in.get(i["key"], i["default"])
            if i["kind"] == "plane":
                w = QComboBox(); w.setEditable(True)
                for key, lab in _plane_choices(part, self.udf_fid):
                    w.addItem(lab, key)
                w.addItem("3D 에서 고른 면", "__face__")
                k = w.findData(now) if not isinstance(now, dict) else w.findData("__face__")
                if k < 0:
                    w.addItem(str(now), now); k = w.count() - 1
                w.setCurrentIndex(k)
            else:   # 작업 · 면 · 모서리 참조 — 원래대로 두거나 3D 에서 고른 것
                w = QComboBox(); w.addItem("원래대로", "__keep__"); w.addItem("3D 에서 고른 것", "__sel__")
            fl.addRow(f"{i['key']} · {i['label']}", w); self.ins[i["key"]] = (i, w)
        for n, e in t["params"].items():
            w = QLineEdit(str(given_v.get(n, e))); fl.addRow(f"값 {n}", w); self.vals[n] = (e, w)
        self.status.setText("\n".join(PC.describe(t)[:1]))

    def _sel(self, kind):
        k = "face" if kind in ("plane", "faces") else "edge"
        return [q[2] for q in self.app.sel_items if q[0] == self.pi and q[1] == k]

    def read(self):
        """(넣을 자리 dict, 값 dict) — 3D 에서 고른 면은 면 참조로."""
        built = self.app.built[self.pi][0] if self.pi < len(self.app.built) else None
        ins = {}
        for key, (i, w) in self.ins.items():
            d = w.currentData()
            if d is None:
                d = w.currentText()
            if d in ("__keep__",):
                continue
            if d in ("__face__", "__sel__"):
                sel = self._sel(i["kind"])
                if not sel or built is None:
                    raise ValueError(f"{key}: 3D 에서 {'면' if i['kind'] in ('plane', 'faces') else '모서리'}을 먼저 고르세요")
                if i["kind"] == "plane":
                    d = {"face": M.face_ref(built, sel[0])}
                elif i["kind"] == "faces":
                    d = [M.face_ref(built, s) for s in sel]
                else:
                    d = [M.edge_ref(built, s) for s in sel] if hasattr(M, "edge_ref") else i["default"]
            ins[key] = d
        vals = {}
        for n, (e, w) in self.vals.items():
            s = w.text().strip()
            if s == "" or s == str(e):
                continue
            try:
                vals[n] = float(s)
            except ValueError:
                vals[n] = "=" + s.lstrip("=")
        return ins, vals

    def accept(self):
        t = self.tpl()
        if t is None:
            return
        try:
            ins, vals = self.read()
        except ValueError as e:
            self.status.setText(f"⚠ {e}"); return
        app = self.app; part = app.doc["parts"][self.pi]
        app.push_undo()
        if self.udf_fid:
            f = self.ui.bench.feature(self.pi, self.udf_fid)
            f["params"]["inputs"].update(ins); f["params"]["values"] = vals
            made = [f]
        elif self.mode.currentData() == "udf":
            made = [PC.insert_udf(part, t, ins, vals)]
        else:
            made = PC.instantiate(part, t, ins, vals, doc=app.doc, prefix=self.prefix.text().strip() or None)
        app.rebuild_all()
        errs = app.built[self.pi][1] if self.pi < len(app.built) else {}
        bad = [f"{g['name']}: {errs[g['id']]}" for g in made if g["id"] in errs]
        if bad:
            self.ui.say("⚠ " + " / ".join(bad), True)
        else:
            self.ui.say(f"「{t['name']}」 을 넣었습니다 — " + ", ".join(g["name"] for g in made))
        self.made = made
        super().accept()


class PowerCopyUI:
    def __init__(self, bench):
        self.bench = bench; self.app = bench.app; self.buttons = {}; self.dialog = None
        self._add_buttons()
        self._orig_menu = bench.menu_for; bench.menu_for = self.menu_for
        self._orig_edit = bench.edit; bench.edit = self.edit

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
            b = QToolButton(); b.setIcon(app._icon(glyph, "#00838f")); b.setIconSize(QSize(30, 30)); b.setText(name)
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setAutoRaise(True); b.setMinimumWidth(62); b.setToolTip(tip)
            b.setObjectName(f"pd_{key}"); b.clicked.connect(lambda _=False, k=key: self.run(k))
            hl.insertWidget(at, b); at += 1; self.buttons[key] = b

    def run(self, key, pi=None, pre=(), udf_fid=None):
        app = self.app; pi = app.cur_part if pi is None else pi
        if self.dialog is not None and self.dialog.isVisible():
            self.dialog.reject()
        if key == "pc_make":
            if not app.doc["parts"][pi]["features"]:
                self.say("틀로 만들 작업이 없습니다", True); return None
            self.dialog = MakeDialog(self, pi, pre)
        else:
            self.dialog = InsertDialog(self, pi, udf_fid)
        self.dialog.show()
        return self.dialog

    def edit(self, pi, fid):
        f = self.bench.feature(pi, fid)
        if f is not None and f["type"] == "udf":
            return self.run("pc_insert", pi, udf_fid=fid)
        return self._orig_edit(pi, fid)

    def explode(self, pi, fid):
        app = self.app; part = app.doc["parts"][pi]
        app.push_undo(); out = PC.explode_udf(part, fid, app.env); app.rebuild_all()
        self.say(f"UDF 를 작업 {len(out)}개로 풀었습니다")
        return out

    def menu_for(self, item):
        m = self._orig_menu(item)
        if m is None:
            return None
        kind, pi, fid = item.data(0, Qt.UserRole)
        f = self.bench.feature(pi, fid)
        m.addSeparator()
        if f["type"] == "udf":
            a = m.addAction("UDF 값 고치기…"); a.triggered.connect(lambda: self.run("pc_insert", pi, udf_fid=fid))
            a = m.addAction("UDF 풀기(Explode)"); a.triggered.connect(lambda: self.explode(pi, fid))
        else:
            a = m.addAction("파워카피로 만들기…"); a.triggered.connect(lambda: self.run("pc_make", pi, pre=(fid,)))
        return m


def attach(bench):
    if getattr(bench, "pc_ui", None) is None:
        bench.pc_ui = PowerCopyUI(bench)
    return bench.pc_ui
