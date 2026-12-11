# 휴티아 곡면 작업 다시 고치기 — 트리의 곡면 피처를 카티아처럼 「정의 고치기」(Definition) 한다 (김춘배 2026-12-11, 곽두팔 msg_9046ed46)
# 원래 「값 고치기」 창은 숫자 · 참거짓만 보여서 이음(G0/G1/G2) · 방향 · 늘일 쪽 · 중심점 같은 값과 입력(고른 면 · 모서리)은
# 「지우고 다시 만드세요」였다. 이 모듈은 hutia_gsd_ui 를 고치지 않고 패널 edit · 트리 메뉴(gsd_menu)를 감싼다.
#   - 고치기 창: 숫자 · 참거짓 · 고를 글(이음 · 방향 · 축 · 평면 · 나선 방식 …) · 점(x, y, z) · 글. 자기 창이 있는 작업
#     (서브디비전 · 두껍게 · 제어점 고치기 · 역설계 곡면)은 그 창으로 넘긴다.
#   - 「입력 바꾸기(지금 고른 것으로)」: 3D 에서 새로 고른 면 · 모서리 · 점으로 그 작업의 입력을 갈아 끼운다. 뒤 작업 · 자기 자신을
#     입력으로 고르면 거절(돌고 도는 참조). 다시 계산이 실패하면 되돌리고 까닭을 알린다. 앱 되돌리기 한 칸.
#   - 「부모 · 자식 보기」: 이 작업이 쓰는 입력(부품 면 · 앞 곡면)과 이 작업을 쓰는 뒤 작업(부품의 곡면 입체 포함).
# 앱에 붙이기: import hutia_gsd_reedit; hutia_gsd_reedit.install(self)  — 곡면 모듈들(두껍게 · FreeStyle · 역설계 · 케이지 편집) 뒤 맨 끝에
import hutia_gsd_ui as GU

OWN_EDITORS = ("subd", "thick", "freestyle", "revfit")   # 자기 고치기 창이 있는 작업
CONT = ["G0", "G1", "G2"]
CHOICES = {   # (작업, 키) 또는 키 → 고를 글
    "cont": CONT, "cont2": CONT, "side": ["umin", "umax", "vmin", "vmax"],
    ("extrude", "dir"): ["X", "Y", "Z"], ("project", "dir"): list(GU.PROJ_DIRS), ("rotate", "axis"): list(GU.AXES),
    ("symmetry", "plane"): list(GU.PLANES), ("spiral", "mode"): ["angle_radius", "angle_pitch", "radius_pitch"],
}
KEY_NAMES = {"cont": "이음", "cont2": "이음(끝)", "side": "늘일 쪽", "dir": "방향", "axis": "축", "plane": "평면", "mode": "방식",
             "length": "길이", "tol": "허용 틈", "max_tol": "최대 틈", "r": "반지름", "radius": "반지름", "center": "중심점", "point": "점",
             "at": "기준점", "tension": "장력", "small_area": "작은 면 넓이", "unify": "같은 면 합치기", "level": "나누기 단계", "solid": "입체로"}


def _choices(op, k, v):
    c = CHOICES.get((op, k)) or CHOICES.get(k)
    if c is None:
        return None
    c = list(c)
    if isinstance(v, str) and v not in c:
        c.insert(0, v)
    return c


def fields(o):
    """고칠 수 있는 칸 [(키, 종류, 값, 고를 것)]. 종류: bool · num · choice · vec3 · text"""
    out = []
    for k, v in o.get("params", {}).items():
        if isinstance(v, bool):
            out.append((k, "bool", v, None))
        elif isinstance(v, (int, float)):
            out.append((k, "num", v, None))
        elif isinstance(v, str):
            c = _choices(o["op"], k, v)
            out.append((k, "choice", v, c) if c else (k, "text", v, None))
        elif isinstance(v, (list, tuple)) and len(v) == 3 and all(isinstance(x, (int, float)) for x in v):
            out.append((k, "vec3", list(v), None))
    return out


def ask(app, o):
    """고치기 창 → 바뀐 값 dict(취소 None). 시험은 app._reedit_answer 로 대신 답한다."""
    fs = fields(o)
    if getattr(app, "_reedit_answer", None) is not None:
        return dict(app._reedit_answer)
    if not fs:
        return {}
    from PySide6.QtWidgets import QDialog, QFormLayout, QDialogButtonBox, QDoubleSpinBox, QCheckBox, QComboBox, QLineEdit, QWidget, QHBoxLayout, QLabel
    dlg = QDialog(app); dlg.setWindowTitle(f"정의 고치기 — {o['name']}"); fl = QFormLayout(dlg); ws = {}
    fl.addRow(QLabel(f"<b>{GU.OPS.get(o['op'], o['op'])}</b> · 입력 {len(o['inputs'])}개 — 입력은 트리 오른쪽 단추 「입력 바꾸기」"))

    def spin(v):
        w = QDoubleSpinBox(); w.setRange(-1e6, 1e6); w.setDecimals(4); w.setValue(float(v)); return w
    for k, kind, v, c in fs:
        if kind == "bool":
            w = QCheckBox(); w.setChecked(v)
        elif kind == "num":
            w = spin(v)
        elif kind == "choice":
            w = QComboBox(); w.addItems(c); w.setCurrentText(v)
        elif kind == "vec3":
            w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); w._sp = [spin(x) for x in v]
            for s in w._sp:
                h.addWidget(s)
        else:
            w = QLineEdit(v)
        fl.addRow(f"{KEY_NAMES.get(k, k)} ({k})", w); ws[k] = (kind, w)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); fl.addRow(bb)
    if dlg.exec() != QDialog.Accepted:
        return None
    out = {}
    for k, (kind, w) in ws.items():
        out[k] = (w.isChecked() if kind == "bool" else w.value() if kind == "num" else w.currentText() if kind == "choice"
                  else [s.value() for s in w._sp] if kind == "vec3" else w.text())
    return out


def _op(app, sid):
    return next((x for x in GU._gsd(app) if x["id"] == sid), None)


def parents(app, sid):
    o = _op(app, sid)
    if o is None:
        return []
    out = []
    for r in o["inputs"]:
        if r.get("src") == "gsd":
            p = _op(app, r["id"]); out.append(("곡면", p["name"] if p else f"(없어짐 {r['id']})", r["kind"]))
        else:
            parts = app.doc.get("parts", []); pi = r.get("pi", 0)
            out.append(("부품", parts[pi]["name"] if pi < len(parts) else f"부품 {pi}", r["kind"]))
    return out


def children(app, sid):
    out = [("곡면", x["name"]) for x in GU._gsd(app) if any(r.get("src") == "gsd" and r.get("id") == sid for r in x["inputs"])]
    for part in app.doc.get("parts", []):
        for f in part.get("features", []):
            if f.get("type") == GU.GSD_FEAT and f.get("params", {}).get("gsd") == sid:
                out.append(("부품", f"{part['name']} › {f.get('name', '곡면 입체')}"))
    return out


def family_text(app, sid):
    o = _op(app, sid)
    P = parents(app, sid); C = children(app, sid)
    s = f"{o['name']} — 부모: " + (", ".join(f"{n}({k})" for _, n, k in P) if P else "없음")
    s += " · 자식: " + (", ".join(n for _, n in C) if C else "없음")
    return s


def _say(app, text, lvl="ok"):
    p = getattr(app, "gsd_panel", None)
    if p is not None:
        p.report.setText(text)
        p.report.setStyleSheet({"ok": "", "warn": "color:#b26a00; font-weight:bold;", "bad": "color:#c0392b; font-weight:bold;"}[lvl])
    app.statusBar().showMessage(text)


def replace_inputs(app, sid, refs=None):
    """그 작업의 입력을 refs(없으면 지금 고른 것)로 바꾼다 → 성공 True. 실패하면 되돌리고 False."""
    o = _op(app, sid)
    if o is None:
        return False
    refs = GU.selection(app) if refs is None else refs
    if not refs:
        _say(app, f"입력 바꾸기: 새 입력(면 · 모서리 · 점)을 3D 에서 먼저 고르세요 — 지금 입력 {len(o['inputs'])}개", "warn"); return False
    order = [x["id"] for x in GU._gsd(app)]; me = order.index(sid)
    for r in refs:
        if r.get("src") == "gsd" and (r["id"] == sid or r["id"] not in order[:me]):
            _say(app, f"입력 바꾸기 거절: 「{(_op(app, r['id']) or {}).get('name', r['id'])}」은 이 작업 뒤(또는 자신)라 돌고 도는 참조가 됩니다", "bad")
            return False
    old = [dict(r) for r in o["inputs"]]
    app.push_undo()
    o["inputs"] = [{q: r[q] for q in r if q != "pos"} for r in refs]
    app.refresh_view()
    s, msg = app.gsd_built.get(sid, (None, "?"))
    if s is None:
        o["inputs"] = old
        if getattr(app, "undo_stack", None):   # 실패한 시도는 되돌리기 칸도 남기지 않는다
            app.undo_stack.pop()
        app.refresh_view()
        _say(app, f"입력 바꾸기 실패 — 되돌림: {msg}", "bad"); return False
    app.gsd_sel = []; app.sel_items = []; app.gsd_seq = {}
    if getattr(app, "gsd_panel", None):
        app.gsd_panel.sync()
    users = [n for _, n in children(app, sid)]
    _say(app, f"{o['name']} 입력 바꿈({len(old)} → {len(refs)}개): {msg}" + (f" — 따라 바뀜: {', '.join(users)}" if users else ""))
    return True


def install(app):
    if getattr(app, "_gsd_reedit", False):
        return
    app._gsd_reedit = True
    p = app.gsd_panel; orig_edit = p.edit

    def edit(sid, values=None):
        o = _op(app, sid)
        if o is None or values is not None or o["op"] in OWN_EDITORS:
            return orig_edit(sid, values)
        v = ask(app, o)
        if v is None:
            return None
        if not v:
            _say(app, f"{o['name']}: 고칠 값이 없습니다 — 입력은 트리 오른쪽 단추 「입력 바꾸기(지금 고른 것으로)」", "warn"); return None
        return orig_edit(sid, v)
    p.edit = edit
    app.gsd_replace_inputs = lambda sid, refs=None: replace_inputs(app, sid, refs)
    app.gsd_family = lambda sid: family_text(app, sid)

    if not getattr(GU, "_reedit_menu", False):
        orig_menu = GU.gsd_menu

        def gsd_menu(app_, sid):
            m = orig_menu(app_, sid)
            if sid is None or _op(app_, sid) is None:
                return m
            acts = [a for a in m.actions()]
            first = acts[1] if len(acts) > 1 else None   # 「고치기…」 바로 뒤에
            a1 = m.addAction("입력 바꾸기(지금 고른 것으로)"); a1.triggered.connect(lambda *_: replace_inputs(app_, sid))
            a2 = m.addAction("부모 · 자식 보기"); a2.triggered.connect(lambda *_: _say(app_, family_text(app_, sid)))
            if first is not None:
                m.removeAction(a1); m.removeAction(a2); m.insertAction(first, a1); m.insertAction(first, a2)
            return m
        GU.gsd_menu = gsd_menu
        GU._reedit_menu = True
