# 휴티아 지식설계 작업대 화면(곽두팔 2026-12-10) — 오른쪽 「지식설계」 도크: [설계표] [규칙 검사] [측정] 세 탭 + 위 메뉴 「지식설계」.
#   계산은 hutia_knowledge. 앱은 고치지 않고 rebuild_all 을 감싸 다시 만들 때마다 규칙 · 측정을 새로 본다.
import os
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QTabWidget, QTableWidget, QTableWidgetItem, QPushButton,
                               QLabel, QFileDialog, QDockWidget, QComboBox, QLineEdit, QHeaderView, QApplication, QMessageBox)
from PySide6.QtGui import QColor
import hutia_knowledge as K

OK_BG, BAD_BG, WARN_BG = QColor("#e3f4e6"), QColor("#fdecea"), QColor("#fff4d6")
HELP = {
    "add_row": "구성 더하기 — ① 누르면 지금 값으로 한 줄 ② 칸을 고쳐 치수 조합을 만듦",
    "load": "표 불러오기 — ① CSV · XLSX 고름(첫 줄 = 파라미터 이름, 맨 앞 「이름」 칸은 구성 이름)",
    "save": "표 저장 — ① CSV 로 저장(엑셀에서 열고 고쳐 다시 불러오기)",
    "apply": "이 구성 적용 — ① 줄 고름 ② 누르면 문서 파라미터가 그 값으로 바뀌고 다시 만듦(되돌리기 됨)",
    "run": "모두 돌려 보기 — 구성마다 다시 만들어 부피 · 무게 · 규칙을 표 오른쪽에 적음(문서는 그대로)",
    "export": "구성마다 STEP — ① 폴더 고름 ② 구성 × 부품마다 STEP 과 결과 CSV 를 저장",
    "add_check": "규칙 더하기 — ① 이름 ② 식(예: T >= 1.5 and W/T < 40) ③ 어긋날 때 알릴 말. 측정 이름도 씀",
    "add_meas": "측정 더하기 — ① 부품 ② 무엇(부피 · 무게 · 길이 · 무게중심) ③ 이름. 그 이름을 규칙에 씀",
    "del": "고른 줄 지우기",
}


def _btn(text, tip, fn):
    b = QPushButton(text); b.setToolTip(tip); b.clicked.connect(fn); return b


class KnowledgePanel(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app, self.results = app, {}
        lay = QVBoxLayout(self); lay.setContentsMargins(4, 4, 4, 4)
        self.tabs = QTabWidget(); lay.addWidget(self.tabs)
        self.state = QLabel(""); self.state.setWordWrap(True); lay.addWidget(self.state)
        # 설계표
        w = QWidget(); v = QVBoxLayout(w)
        self.tbl = QTableWidget(); self.tbl.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents); v.addWidget(self.tbl)
        h = QHBoxLayout()
        for t, k, fn in (("+ 구성", "add_row", self.add_row), ("불러오기", "load", self.load), ("저장", "save", self.save),
                         ("지우기", "del", lambda: self._del(self.tbl))):
            h.addWidget(_btn(t, HELP[k], fn))
        v.addLayout(h); h = QHBoxLayout()
        for t, k, fn in (("이 구성 적용", "apply", self.apply), ("모두 돌려 보기", "run", self.run), ("구성마다 STEP", "export", self.export)):
            h.addWidget(_btn(t, HELP[k], fn))
        v.addLayout(h); self.tabs.addTab(w, "설계표")
        # 규칙 검사
        w = QWidget(); v = QVBoxLayout(w)
        self.chk = QTableWidget(0, 5); self.chk.setHorizontalHeaderLabels(["이름", "식", "알릴 말", "등급", "결과"])
        self.chk.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents); self.chk.horizontalHeader().setStretchLastSection(True); v.addWidget(self.chk)
        self.chk.itemChanged.connect(self._chk_edited)
        h = QHBoxLayout()
        h.addWidget(_btn("+ 규칙", HELP["add_check"], self.add_check)); h.addWidget(_btn("지우기", HELP["del"], lambda: self._del(self.chk)))
        v.addLayout(h); self.tabs.addTab(w, "규칙 검사")
        # 측정
        w = QWidget(); v = QVBoxLayout(w)
        self.ms = QTableWidget(0, 4); self.ms.setHorizontalHeaderLabels(["이름", "부품", "무엇", "값"]); v.addWidget(self.ms)
        h = QHBoxLayout()
        self.ms_part = QComboBox(); self.ms_what = QComboBox()
        for k, t in K.WHAT.items():
            self.ms_what.addItem(t, k)
        self.ms_name = QLineEdit(); self.ms_name.setPlaceholderText("이름(예: V1)")
        for x in (self.ms_part, self.ms_what, self.ms_name):
            h.addWidget(x)
        h.addWidget(_btn("+ 측정", HELP["add_meas"], self.add_meas)); h.addWidget(_btn("지우기", HELP["del"], lambda: self._del(self.ms)))
        v.addLayout(h)
        self.cur = QLabel(""); self.cur.setWordWrap(True); v.addWidget(self.cur)
        self.tabs.addTab(w, "측정")
        self.table = K.table_from_doc(app.doc)
        self._fill_table(); self.sync()

    # ───────── 설계표 ─────────
    def _fill_table(self):
        names, cols, data = self.table
        extra = ["부피 mm³", "무게 g", "결과"]
        self.tbl.blockSignals(True)
        self.tbl.setColumnCount(1 + len(cols) + len(extra)); self.tbl.setRowCount(len(names))
        self.tbl.setHorizontalHeaderLabels(["이름"] + list(cols) + extra)
        for i, (n, d) in enumerate(zip(names, data)):
            self.tbl.setItem(i, 0, QTableWidgetItem(n))
            for j, c in enumerate(cols):
                self.tbl.setItem(i, 1 + j, QTableWidgetItem(str(d.get(c, ""))))
            r = self.results.get(n)
            vals = ["", "", ""]
            if r:
                vol = sum(m["volume"] for _, m in r["parts"]); mass = [m["mass"] for _, m in r["parts"]]
                vals = [f"{vol:,.1f}", f"{sum(mass):,.1f}" if mass and None not in mass else "—", K.summary(r)]
            for j, t in enumerate(vals):
                it = QTableWidgetItem(t); it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                if r and j == 2:
                    it.setBackground(OK_BG if t.startswith("✓") else BAD_BG)
                self.tbl.setItem(i, 1 + len(cols) + j, it)
        self.tbl.blockSignals(False)

    def _read_table(self):
        names, cols, _ = self.table
        n_, d_ = [], []
        for i in range(self.tbl.rowCount()):
            g = lambda c: (self.tbl.item(i, c).text().strip() if self.tbl.item(i, c) else "")
            n_.append(g(0) or f"구성{i + 1}")
            d_.append({c: g(1 + j) for j, c in enumerate(cols) if g(1 + j)})
        self.table = (n_, list(cols), d_)
        return self.table

    def add_row(self):
        names, cols, data = self._read_table()
        _, cols0, d0 = K.table_from_doc(self.app.doc)
        for c in cols0:
            if c not in cols:
                cols.append(c)
        names.append(f"구성{len(names) + 1}"); data.append(dict(d0[0]))
        self.table = (names, cols, data); self._fill_table()

    def load(self):
        p, _ = QFileDialog.getOpenFileName(self, "설계표 불러오기", "", "설계표 (*.csv *.xlsx)")
        if p:
            try:
                self.table = K.load_table(p); self.results = {}; self._fill_table()
                self._say(f"설계표 {len(self.table[0])}개 구성을 불러왔어요 — [모두 돌려 보기]로 확인하세요")
            except Exception as e:
                QMessageBox.warning(self, "설계표", str(e))

    def save(self):
        p, _ = QFileDialog.getSaveFileName(self, "설계표 저장", "설계표.csv", "CSV (*.csv)")
        if p:
            K.save_table(p, *self._read_table()); self._say(f"저장: {p}")

    def apply(self):
        names, _, data = self._read_table()
        i = self.tbl.currentRow()
        if i < 0:
            self._say("적용할 구성 줄을 먼저 고르세요"); return
        if hasattr(self.app, "push_undo"):
            self.app.push_undo()
        unk = K.apply_row(self.app.doc, data[i])
        self.app.rebuild_all()
        self._say(f"「{names[i]}」 적용" + (f" — 문서에 없는 이름 {', '.join(unk)} 은 건너뜀" if unk else ""))

    def run(self, out_dir=None):
        names, _, data = self._read_table()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            rs = K.run_table(self.app.doc, names, data, out_dir=out_dir,
                             progress=lambda i, n, nm: (self._say(f"돌리는 중 {i + 1}/{n} — {nm}"), QApplication.processEvents()))
        finally:
            QApplication.restoreOverrideCursor()
        self.results = {r["name"]: r for r in rs}; self._fill_table()
        bad = sum(1 for r in rs if not K.summary(r).startswith("✓"))
        self._say(f"{len(rs)}개 구성 중 {len(rs) - bad}개 통과" + (f" · {bad}개 어긋남(빨강 줄)" if bad else ""))
        return rs

    def export(self):
        d = QFileDialog.getExistingDirectory(self, "구성마다 STEP 저장할 폴더")
        if d:
            rs = self.run(out_dir=d); K.report_csv(os.path.join(d, "설계표_결과.csv"), rs)
            self._say(f"STEP {sum(len(r['files']) for r in rs)}개 · 설계표_결과.csv 저장: {d}")

    # ───────── 규칙 · 측정 ─────────
    def add_check(self):
        if hasattr(self.app, "push_undo"):
            self.app.push_undo()
        self.app.doc.setdefault("checks", []).append({"name": f"규칙{len(self.app.doc['checks']) + 1}", "expr": "1 > 0", "msg": "", "level": "warn"})
        self.sync()

    def _chk_edited(self, it):
        cs = self.app.doc.get("checks", [])
        if it.row() < len(cs) and it.column() < 4:
            cs[it.row()][("name", "expr", "msg", "level")[it.column()]] = it.text().strip()
            self.sync()

    def add_meas(self):
        nm = self.ms_name.text().strip() or f"M{len(self.app.doc.get('measures', [])) + 1}"
        if hasattr(self.app, "push_undo"):
            self.app.push_undo()
        self.app.doc.setdefault("measures", []).append({"name": nm, "part": max(0, self.ms_part.currentIndex()), "what": self.ms_what.currentData()})
        self.ms_name.clear(); self.sync()

    def _del(self, tbl):
        i = tbl.currentRow()
        if i < 0:
            return
        if tbl is self.tbl:
            n, c, d = self._read_table(); del n[i], d[i]; self.table = (n, c, d); self._fill_table(); return
        key = "checks" if tbl is self.chk else "measures"
        lst = self.app.doc.get(key, [])
        if i < len(lst):
            if hasattr(self.app, "push_undo"):
                self.app.push_undo()
            del lst[i]; self.sync()

    def sync(self):
        """다시 만들 때마다: 규칙 결과 · 측정 값 · 지금 부품 측정을 새로."""
        app, doc = self.app, self.app.doc
        built, env = getattr(app, "built", []) or [], getattr(app, "env", {}) or {}
        self.ms_part.blockSignals(True); cur = self.ms_part.currentIndex(); self.ms_part.clear()
        for p in doc["parts"]:
            self.ms_part.addItem(p["name"])
        self.ms_part.setCurrentIndex(max(0, min(cur, len(doc["parts"]) - 1))); self.ms_part.blockSignals(False)
        try:
            res, mv, me = K.evaluate(doc, built, env) if built else ([(c, "") for c in doc.get("checks", [])], {}, {})
        except Exception as e:
            res, mv, me = [(c, f"오류: {e}") for c in doc.get("checks", [])], {}, {}
        self.chk.blockSignals(True); self.chk.setRowCount(len(res))
        nbad = 0
        for i, (c, s) in enumerate(res):
            for j, k in enumerate(("name", "expr", "msg", "level")):
                self.chk.setItem(i, j, QTableWidgetItem(str(c.get(k, ""))))
            txt = "통과" if s == "ok" else (c.get("msg") or "어긋남") if s == "fail" else s
            it = QTableWidgetItem(txt); it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            it.setBackground(OK_BG if s == "ok" else (WARN_BG if s == "fail" and c.get("level") == "warn" else BAD_BG))
            self.chk.setItem(i, 4, it); nbad += s != "ok"
        self.chk.blockSignals(False)
        ms = doc.get("measures", []); self.ms.setRowCount(len(ms))
        for i, m in enumerate(ms):
            pi = int(m.get("part", 0)); pn = doc["parts"][pi]["name"] if pi < len(doc["parts"]) else "?"
            val = f"{mv[m['name']]:,.3f}" if m["name"] in mv else f"오류: {me.get(m['name'], '')}"
            for j, t in enumerate((m["name"], pn, K.WHAT.get(m["what"], m["what"]), val)):
                it = QTableWidgetItem(t); it.setFlags(it.flags() & ~Qt.ItemIsEditable); self.ms.setItem(i, j, it)
        pi = getattr(app, "cur_part", 0)
        if pi < len(built) and built[pi][0] is not None:
            try:
                m = K.measure(built[pi][0], doc["parts"][pi].get("material"))
                self.cur.setText(f"지금 부품 「{doc['parts'][pi]['name']}」: 부피 {m['volume']:,.1f} mm³ · 겉넓이 {m['area']:,.1f} mm² · "
                                 f"크기 {m['dx']:.2f}×{m['dy']:.2f}×{m['dz']:.2f} · 무게중심 ({m['cx']:.2f}, {m['cy']:.2f}, {m['cz']:.2f})"
                                 + (f" · 무게 {m['mass']:,.1f} g" if m["mass"] is not None else " · 무게: 재질 밀도 모름"))
            except Exception as e:
                self.cur.setText(f"측정 못 함: {e}")
        if res:
            self.tabs.setTabText(1, f"규칙 검사 {'✓' if not nbad else f'✗{nbad}'}")
        return res

    def _say(self, t):
        self.state.setText(t)
        try:
            self.app.statusBar().showMessage(t)
        except Exception:
            pass


def install(app):
    """오른쪽 「지식설계」 도크와 위 메뉴를 붙인다. 두 번 불러도 한 번만."""
    if getattr(app, "kw_panel", None) is not None:
        return app.kw_panel
    p = KnowledgePanel(app); app.kw_panel = p
    app.dock_kw = QDockWidget("지식설계"); app.dock_kw.setObjectName("dock_kw"); app.dock_kw.setWidget(p)
    app.addDockWidget(Qt.RightDockWidgetArea, app.dock_kw)
    if getattr(app, "dock_prop", None) is not None:
        app.tabifyDockWidget(app.dock_prop, app.dock_kw); app.dock_prop.raise_()
    orig = app.rebuild_all

    def rebuild_all(*a, **k):
        r = orig(*a, **k)
        try:
            bad = [c["name"] for c, s in p.sync() if s == "fail" and c.get("level") != "warn"]
            if bad:
                app.statusBar().showMessage(f"⚠ 규칙 어긋남: {', '.join(bad)} — 「지식설계」 도크의 규칙 검사를 보세요")
        except Exception as e:
            print("지식설계 갱신 실패:", e)
        return r
    app.rebuild_all = rebuild_all
    m = app.menuBar().addMenu("지식설계")
    for t, i in (("설계표", 0), ("규칙 검사", 1), ("측정", 2)):
        m.addAction(t, lambda i=i: (app.dock_kw.show(), app.dock_kw.raise_(), p.tabs.setCurrentIndex(i)))
    return p
