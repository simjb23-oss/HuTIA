# 설계 규정 검사 화면(김호철 2026-12-11, 곽두팔 msg_69099ac0) — 규정 모듈(hutia_design_rules)은 고치지 않고 앱에 잇기만 한다
#   도구 › 설계 규정 검사   → 지금 부품에 check(solid, material) → 「오류 · 경고 · 정보」 표 + 「사람이 확인할 규정」 □ 목록
#   출도 때 자동 검사       → 빠른 도면 PDF · DXF, 도면 작업대 [Save As] 앞에서 같은 검사. 오류가 있으면 「사유 적고 계속 · 취소」
#                            적은 사유는 part["rule_waivers"] 에 남고, 표제란 개정 표의 그 판 「개정 내용」 끝에 「비고: …」로 찍힌다
#   check(solid, material)  → 규정 모듈엔 check_part 만 있어서 여기서 만든다: 살두께를 재서(hutia_thickness) walls 로 넘기고,
#                            빼기 방향은 부품 속성 pull 이 없으면 X · Y · Z 중 구배 모자란 넓이가 가장 작은 축으로 본다
# 등급(규정 모듈엔 등급이 없어 여기서 정함): 불합격 중 살두께 범위 · 구배 · 전기 안전(IEC) = 오류, 나머지(두께 차이 · 리브 · 보스) = 경고,
#   합격 줄과 잰 방법 = 정보
import datetime

import numpy as np

import hutia_design_rules as R

TR_RULES = {
    "design_rules": ("설계 규정 검사", "Design rule check", "设计规范检查"),
    "dr_error": ("오류", "Error", "错误"), "dr_warn": ("경고", "Warning", "警告"), "dr_info": ("정보", "Info", "信息"),
    "dr_h_level": ("등급", "Level", "等级"), "dr_h_rule": ("규정", "Rule", "规范"), "dr_h_value": ("값", "Value", "值"),
    "dr_h_limit": ("기준", "Limit", "标准"), "dr_h_msg": ("내용", "Detail", "说明"),
    "dr_human": ("사람이 확인할 규정", "Rules to check by hand", "需人工确认的规范"),
    "dr_gate": ("출도 전 설계 규정 검사", "Design rule check before release", "出图前设计规范检查"),
    "dr_close": ("닫기", "Close", "关闭"), "dr_go": ("사유 적고 계속", "Continue with reason", "填写原因后继续"), "dr_cancel": ("취소", "Cancel", "取消"),
}
ERROR_RULES = ("MOLD-WALL", "MOLD-DRAFT")          # 이 둘과 IEC-* 불합격 = 오류
LEVELS = ("오류", "경고", "정보")
_LKEY = {"오류": "dr_error", "경고": "dr_warn", "정보": "dr_info"}
_MATS = (("트라이탄", "Tritan"), ("TRITAN", "Tritan"), ("PA66", "PA66"), ("나일론", "PA66"), ("POM", "POM"), ("아세탈", "POM"),
         ("PBT", "PBT"), ("ABS", "ABS"), ("PC", "PC"), ("폴리카", "PC"), ("PP", "PP"), ("폴리프로", "PP"))


def rule_material(name):
    """부품 속성 재질 이름 → 규정 표 재질(ABS · PP · PC · PA66 · POM · PBT · Tritan). 못 찾으면 (ABS, False)."""
    s = str(name or "").upper()
    for k, v in _MATS:
        if k.upper() in s:
            return v, True
    return "ABS", False


def _shape(solid):
    v = solid.val() if hasattr(solid, "val") else solid
    return v


def guess_pull(solid, material="ABS"):
    """빼기 방향 짐작: X · Y · Z 중 구배 모자란 옆벽 넓이가 가장 작은 축. → ((x, y, z), {축: 넓이})"""
    import hutia_molding as MO
    lim = R.molding_rules(material)["draft_min"]
    area = {}
    for ax, v in (("X", (1, 0, 0)), ("Y", (0, 1, 0)), ("Z", (0, 0, 1))):
        area[ax] = MO.draft_check(solid, angle_min=lim, pull=v)["area"]
    best = min(area, key=lambda k: area[k])
    return {"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1)}[best], area


def measure_walls(solid, material="ABS"):
    """살두께(넓이 가중 5 · 50 · 95 백분위) — 모서리 끝 새는 광선 · 잡음 자리를 빼려고 최소 · 최대 대신 백분위."""
    import hutia_thickness as TH
    r = R.molding_rules(material)
    a = TH.analyze(_shape(solid), tmin=r["wall_min"], tmax=r["wall_max"], nmax=8000)
    t = a["t"]; ok = ~np.isnan(t)
    if not ok.any():
        return None, a
    p, tri = a["pts"], a["tris"]
    ar = 0.5 * np.linalg.norm(np.cross(p[tri[:, 1]] - p[tri[:, 0]], p[tri[:, 2]] - p[tri[:, 0]]), axis=1)
    tt, ww = t[ok], ar[ok]; o = np.argsort(tt); c = np.cumsum(ww[o]) / ww.sum()
    pc = [float(tt[o][min(np.searchsorted(c, q), len(o) - 1)]) for q in (0.05, 0.5, 0.95)]
    return [round(v, 2) for v in pc], a


def level(row):
    if row.get("level"):
        return row["level"]
    if row["ok"]:
        return "정보"
    return "오류" if row["rule"] in ERROR_RULES or row["rule"].startswith("IEC-") else "경고"


def check(solid, material="ABS", pull=None, walls=None, **kw):
    """규정 검사 한 번 → {"rows": [{rule, ok, value, limit, msg, level}], "human": [{id, area, source, text}], "material", "pull", "counts"}"""
    mat, known = rule_material(material)
    info = []
    if not known:
        info.append(f"재질 「{material or '없음'}」을 규정 표에서 못 찾아 ABS 기준으로 봤습니다")
    if pull is None:
        pull, areas = guess_pull(solid, mat)
        info.append("빼기 방향 짐작 " + ("+X" if pull[0] else "+Y" if pull[1] else "+Z") + " (구배 모자란 넓이 " +
                    " · ".join(f"{k} {v:.0f}" for k, v in areas.items()) + " mm²)")
    else:
        info.append(f"빼기 방향 {tuple(pull)}(부품 속성)")
    if walls is None:
        walls, a = measure_walls(solid, mat)
        if walls is not None:
            info.append(f"살두께 잼: 5% {walls[0]} · 가운데 {walls[1]} · 95% {walls[2]} mm (넓이 기준, 못 잰 곳 {a['nan_pct']}%)")
        else:
            info.append("살두께를 못 쟀습니다(광선이 맞은편 벽에 안 닿음)")
    rows = R.check_part(solid=solid, material=mat, walls=walls, pull=pull, **kw)
    for r in rows:
        r["level"] = level(r)
    rows += [{"rule": "측정", "ok": True, "value": None, "limit": None, "msg": m, "level": "정보"} for m in info]
    done = {r["rule"].split("-")[0] + "-" + r["rule"].split("-")[1] if r["rule"].count("-") else r["rule"] for r in rows}
    human = [R.rule(x[0]) for x in R.RULES if not x[4] or x[0] not in done]
    counts = {lv: sum(1 for r in rows if r["level"] == lv) for lv in LEVELS}
    return {"rows": rows, "human": human, "material": mat, "pull": tuple(pull), "counts": counts}


_CACHE = {}


def _key(solid, material, pull):
    v = _shape(solid); bb = v.BoundingBox()
    return (round(v.Volume(), 3), round(v.Area(), 3), len(v.Faces()), round(bb.xmin, 3), round(bb.ymin, 3), round(bb.zmin, 3),
            round(bb.xmax, 3), round(bb.ymax, 3), round(bb.zmax, 3), str(material), tuple(pull) if pull else None)


def check_part_of(doc, part, solid):
    """같은 모양 · 재질 · 방향이면 앞 결과를 다시 쓴다(살두께 재기가 실부품에서 20~45초라 출도 때마다 기다리지 않게)."""
    p = part
    k = _key(solid, p.get("material") or "ABS", p.get("pull"))
    if k not in _CACHE:
        if len(_CACHE) > 32:
            _CACHE.pop(next(iter(_CACHE)))
        _CACHE[k] = check(solid, p.get("material") or "ABS", pull=p.get("pull"))
    import copy
    return copy.deepcopy(_CACHE[k])


# ───────── 개정 표 비고 ─────────
def add_waiver(part, reason, rows):
    plm = part.get("plm") or {}
    w = {"rev": plm.get("rev") or "A", "date": datetime.date.today().isoformat(), "reason": reason.strip(),
         "rules": sorted({r["rule"] for r in rows if r.get("level") == "오류"})}
    part.setdefault("rule_waivers", []).append(w)
    return w


def _wrap_info():
    import hutia_drawing_auto as DA
    if getattr(DA._info, "_rules", False):
        return
    orig = DA._info

    def _info(doc, part, scale, mass_g, extra=None):
        inf = orig(doc, part, scale, mass_g, extra)
        ws = part.get("rule_waivers") or []
        if ws and inf.get("revs"):
            for row in inf["revs"]:
                mine = [w for w in ws if w["rev"] == row.get("rev")]
                if mine:
                    row["what"] = f"{row.get('what', '')} · 비고: {mine[-1]['reason']}"
            if not any(w["rev"] == r.get("rev") for w in ws for r in inf["revs"]):
                inf["revs"][-1]["what"] += f" · 비고: {ws[-1]['reason']}"
        return inf
    _info._rules = True
    DA._info = _info


# ───────── 화면 ─────────
def _qt():
    from PySide6 import QtWidgets as W, QtCore as C, QtGui as G
    return W, C, G


def _fmt(v):
    if v is None:
        return ""
    if isinstance(v, (tuple, list)):
        return " ~ ".join(_fmt(x) for x in v)
    if isinstance(v, (float, np.floating)):
        return f"{float(v):g}"
    return str(v)


def result_dialog(app, name, res):
    W, C, G = _qt()
    t = app.t
    d = W.QDialog(app); d.setWindowTitle(f"{t('design_rules')} — {name}"); d.resize(860, 620)
    lay = W.QVBoxLayout(d)
    c = res["counts"]
    head = W.QLabel(f"{t('dr_error')} {c['오류']} · {t('dr_warn')} {c['경고']} · {t('dr_info')} {c['정보']}   (규정 재질 {res['material']})")
    head.setStyleSheet("font-weight:bold"); lay.addWidget(head)
    tab = W.QTableWidget(len(res["rows"]), 5); tab.setObjectName("dr_table")
    tab.setHorizontalHeaderLabels([t(k) for k in ("dr_h_level", "dr_h_rule", "dr_h_value", "dr_h_limit", "dr_h_msg")]); tab.verticalHeader().setVisible(False)
    tab.setEditTriggers(W.QAbstractItemView.NoEditTriggers)
    color = {"오류": "#fde2e2", "경고": "#fff4d6", "정보": "#ffffff"}
    rows = sorted(res["rows"], key=lambda r: LEVELS.index(r["level"]))
    for i, r in enumerate(rows):
        vals = [t(_LKEY[r["level"]]), r["rule"], _fmt(r["value"]), _fmt(r["limit"]), r["msg"]]
        for j, v in enumerate(vals):
            it = W.QTableWidgetItem(v); it.setBackground(G.QColor(color[r["level"]])); tab.setItem(i, j, it)
    tab.horizontalHeader().setStretchLastSection(True); tab.resizeColumnsToContents()
    for j, wmin in enumerate((56, 130, 90, 80)):
        tab.setColumnWidth(j, max(wmin, tab.columnWidth(j)))
    lay.addWidget(tab, 3)
    lay.addWidget(W.QLabel(t("dr_human")))
    lst = W.QListWidget(); lst.setObjectName("dr_human"); lst.setWordWrap(True)
    lst.setHorizontalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
    part = app.doc["parts"][app.cur_part]; done = set(part.get("rule_checked") or [])
    for h in res["human"]:
        it = W.QListWidgetItem(f"{h['id']}  {h['area']} — {h['text']}  [{h['source']}]")
        it.setFlags(it.flags() | C.Qt.ItemIsUserCheckable); it.setData(C.Qt.UserRole, h["id"])
        it.setCheckState(C.Qt.Checked if h["id"] in done else C.Qt.Unchecked); lst.addItem(it)

    def _save(_it=None):
        part["rule_checked"] = [lst.item(k).data(C.Qt.UserRole) for k in range(lst.count()) if lst.item(k).checkState() == C.Qt.Checked]
    lst.itemChanged.connect(_save)
    lay.addWidget(lst, 2)
    bb = W.QDialogButtonBox(W.QDialogButtonBox.Close); bb.button(W.QDialogButtonBox.Close).setText(t("dr_close")); bb.rejected.connect(d.reject); bb.accepted.connect(d.accept); lay.addWidget(bb)
    d.table, d.human, d.res = tab, lst, res
    return d


def run_on_current(app, show=True):
    """도구 › 설계 규정 검사."""
    W, C, G = _qt()
    solid = app.built[app.cur_part][0] if app.cur_part < len(app.built) else None
    if solid is None:
        W.QMessageBox.information(app, "휴티아", "먼저 입체를 만드세요."); return None
    part = app.doc["parts"][app.cur_part]
    W.QApplication.setOverrideCursor(C.Qt.WaitCursor)
    try:
        res = check_part_of(app.doc, part, solid)
    finally:
        W.QApplication.restoreOverrideCursor()
    app.last_rules = res
    d = result_dialog(app, part["name"], res); app.rules_dialog = d
    if show:
        d.show() if getattr(app, "testing", False) else d.exec()
    return res


def gate(app, part, solid):
    """출도 전 검사. 오류 없으면 True. 오류 있으면 창 → 사유 적고 계속(True, 사유 기록) · 취소(False)."""
    W, C, G = _qt()
    if solid is None:
        return True
    W.QApplication.setOverrideCursor(C.Qt.WaitCursor)
    try:
        res = check_part_of(None, part, solid)
    finally:
        W.QApplication.restoreOverrideCursor()
    app.last_rules = res
    errs = [r for r in res["rows"] if r["level"] == "오류"]
    if not errs:
        return True
    if getattr(app, "testing", False) and not getattr(app, "rules_gate_ask", False):
        app.statusBar().showMessage(f"설계 규정 오류 {len(errs)}개(자동 시험 — 창 없이 계속)"); return True   # 옛 시험이 창에서 멈추지 않게
    t = app.t
    d = W.QDialog(app); d.setObjectName("dr_gate"); d.setWindowTitle(t("dr_gate")); d.resize(640, 360)
    lay = W.QVBoxLayout(d)
    lay.addWidget(W.QLabel(f"「{part['name']}」 {t('dr_error')} {len(errs)}개 — 사유를 적어야 계속할 수 있습니다."))
    box = W.QPlainTextEdit("\n".join(f"{r['rule']}  {r['msg']}" for r in errs)); box.setReadOnly(True); lay.addWidget(box)
    ed = W.QLineEdit(); ed.setObjectName("dr_reason"); ed.setPlaceholderText("사유(도면 개정 표 비고에 남습니다)"); lay.addWidget(ed)
    row = W.QHBoxLayout(); go = W.QPushButton(t("dr_go")); go.setObjectName("dr_go"); no = W.QPushButton(t("dr_cancel")); no.setObjectName("dr_cancel")
    go.setEnabled(False); ed.textChanged.connect(lambda s: go.setEnabled(bool(s.strip())))
    go.clicked.connect(d.accept); no.clicked.connect(d.reject); row.addStretch(1); row.addWidget(go); row.addWidget(no); lay.addLayout(row)
    app.rules_gate = d
    if d.exec() != W.QDialog.Accepted:
        app.statusBar().showMessage("출도 취소 — 설계 규정 오류"); return False
    add_waiver(part, ed.text(), res["rows"])
    app.statusBar().showMessage("규정 예외 사유를 개정 표 비고에 남겼습니다")
    return True


def _wrap_exports(app):
    orig = app.drawing

    def drawing(kind):
        if app.cur_part < len(app.built) and app.built[app.cur_part][0] is not None:
            if not gate(app, app.doc["parts"][app.cur_part], app.built[app.cur_part][0]):
                return
        return orig(kind)
    app.drawing = drawing
    try:
        import hutia_drafting_ui as DU, hutia_drafting as DR
    except ImportError:
        return
    if getattr(DU.DraftingWindow.export_dialog, "_rules", False):
        return
    oexp = DU.DraftingWindow.export_dialog

    def export_dialog(self):
        host = self.parent() if self.parent() is not None and hasattr(self.parent(), "t") else app
        try:
            part = DR._part(self.doc, self.dw["part"]); solid = DR.solid_of(self.doc, self.dw)[0]
        except Exception:
            part = solid = None
        if part is not None and not gate(host, part, solid):
            return
        return oexp(self)
    export_dialog._rules = True
    DU.DraftingWindow.export_dialog = export_dialog


def install(app):
    if getattr(app, "rules_ui", False):
        return
    import hutia_app as H
    for k, v in TR_RULES.items():
        H.TR.setdefault(k, v)
    tools = app.menus.get("tools")
    if tools is None:
        tools = app.menuBar().addMenu(app.t("tools")); app.menus["tools"] = tools
    a = tools.addAction(app.t("design_rules"), lambda: run_on_current(app)); app.acts["design_rules"] = a
    _wrap_exports(app); _wrap_info()
    app.rules_ui = True
