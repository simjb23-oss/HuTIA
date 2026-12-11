# 휴티아 설정(곽두팔 2026-12-11) — 카티아 「도구 → 옵션」처럼 왼쪽 목록 + 오른쪽 칸. 카티아에 없는 것: 설정 찾기 · JSON 내보내기/가져오기
#   · 기본값으로 · 마우스 방식 4가지(휴티아 · 카티아 · 솔리드웍스 · NX) · 단축키 표 고치기 · 바뀐 칸 굵게.
#   값은 QSettings("Hurom", "HuTIA") 의 opt/… 에 둔다. 앱은 고치지 않고 install(app) 이 메뉴 · 마우스 · 화면 · 실행 취소 · 자동 저장을 감싼다.
import copy, json, os
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QKeySequence
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QVBoxLayout, QListWidget, QStackedWidget, QWidget, QFormLayout, QComboBox,
                               QSpinBox, QDoubleSpinBox, QCheckBox, QLineEdit, QPushButton, QLabel, QColorDialog, QTableWidget,
                               QTableWidgetItem, QFileDialog, QDialogButtonBox, QHeaderView, QKeySequenceEdit, QMessageBox)

# (분류, 키, 이름, 종류, 기본값, 고를 것/범위, 도움말)
SPEC = [
    ("일반", "lang", "화면 언어", "combo", "ko", [("한국어", "ko"), ("English", "en"), ("中文", "zh")], "메뉴 · 단추 글자"),
    ("일반", "undo_depth", "실행 취소 단계", "int", 100, (5, 1000), "되돌리기로 거슬러 갈 수 있는 횟수(카티아 기본 10)"),
    ("일반", "autosave_min", "자동 저장 간격(분, 0=끔)", "int", 10, (0, 120), "원본은 덮지 않고 「파일이름.autosave.hutia」 로 따로 저장"),
    ("일반", "autosave_dir", "이름 없는 문서 자동 저장 폴더", "text", "", None, "빈칸 = 내 문서/HuTIA_autosave"),
    ("일반", "start_show", "시작 화면 보이기", "bool", True, None, ""),
    ("화면", "bg_preset", "배경", "combo", "hutia", [("휴티아(연한 회청)", "hutia"), ("카티아(파랑 그라데이션)", "catia"),
                                                   ("흰색", "white"), ("검정", "black"), ("직접 고름", "custom")], "카티아처럼 하려면 「카티아」"),
    ("화면", "bg_top", "배경 위 색(직접)", "color", "#ffffff", None, ""),
    ("화면", "bg_bottom", "배경 아래 색(직접)", "color", "#dbe5ed", None, ""),
    ("화면", "aa", "부드러운 선(안티앨리어싱 샘플)", "int", 4, (0, 16), "0 = 끔(느린 PC)"),
    ("화면", "compass_big", "왼쪽 아래 축 표시 크게", "bool", False, None, ""),
    ("표시 품질", "sag", "곡면 삼각망 처짐(mm)", "float", 0.05, (0.001, 2.0), "작을수록 매끈 · 느림(카티아 3D 정확도와 같은 뜻)"),
    ("표시 품질", "ang", "곡면 삼각망 각도(라디안)", "float", 0.2, (0.02, 1.0), ""),
    ("마우스", "mouse", "마우스 방식", "combo", "hutia", [("휴티아: 왼쪽 돌리기 · 가운데 옮기기 · 오른쪽 확대", "hutia"),
                                                     ("카티아: 가운데 옮기기 · 가운데+왼쪽 돌리기 · 가운데+오른쪽(또는 Ctrl+가운데) 확대", "catia"),
                                                     ("솔리드웍스: 가운데 돌리기 · Ctrl+가운데 옮기기 · Shift+가운데 확대", "sw"),
                                                     ("NX: 가운데 돌리기 · Shift+가운데 옮기기 · Ctrl+가운데 확대", "nx")], "왼쪽 누르기는 어느 방식이든 고르기"),
    ("마우스", "wheel_invert", "휠 확대 방향 뒤집기", "bool", False, None, ""),
    ("마우스", "wheel_factor", "휠 한 칸 확대 비율", "float", 10.0, (1.0, 50.0), "%"),
]
PRESETS = {"hutia": ("#dbe5ed", "#ffffff"), "catia": ("#9fb4d8", "#f2f5fa"), "white": ("#ffffff", "#ffffff"), "black": ("#202428", "#3a4048")}
_P = "opt/"


def defaults():
    return {k: d for _, k, _, _, d, _, _ in SPEC}


def load(settings):
    out = defaults()
    for _, k, _, typ, d, _, _ in SPEC:
        v = settings.value(_P + k, None) if k != "lang" else settings.value("lang", None)
        if k == "start_show":
            v = settings.value("start/show", None)
        if v is None:
            continue
        try:
            out[k] = (str(v).lower() in ("true", "1")) if typ == "bool" else int(v) if typ == "int" else float(v) if typ == "float" else str(v)
        except (TypeError, ValueError):
            pass
    return out


def save(settings, vals):
    for k, v in vals.items():
        if k == "lang":
            settings.setValue("lang", v)
        elif k == "start_show":
            settings.setValue("start/show", bool(v))
        else:
            settings.setValue(_P + k, v)


def shortcuts(settings, app):
    """{동작 키: 단축키 글자} — 저장된 것 우선, 없으면 앱 기본."""
    return {k: settings.value(_P + "sc/" + k, a.shortcut().toString()) for k, a in getattr(app, "acts", {}).items()}


# ───────── 마우스 방식 ─────────
def make_style(vtk, scheme, wheel_invert=False, wheel_factor=10.0):
    st = vtk.vtkInteractorStyleTrackballCamera()
    st.SetMouseWheelMotionFactor(max(0.1, wheel_factor / 10.0))
    btn = {"L": False, "M": False, "R": False}
    mode = {"m": None}

    def start(m):
        stop()
        mode["m"] = m
        {"rot": st.StartRotate, "pan": st.StartPan, "zoom": st.StartDolly}[m]()

    def stop():
        m = mode["m"]
        if m:
            {"rot": st.EndRotate, "pan": st.EndPan, "zoom": st.EndDolly}[m]()
        mode["m"] = None

    def mods():
        i = st.GetInteractor()
        return bool(i.GetControlKey()), bool(i.GetShiftKey())

    def decide():
        ctrl, shift = mods()
        if scheme == "catia":
            if btn["M"] and btn["L"]:
                return "rot"
            if btn["M"] and (btn["R"] or ctrl):
                return "zoom"
            return "pan" if btn["M"] else None
        if scheme == "sw":
            if btn["M"]:
                return "pan" if ctrl else "zoom" if shift else "rot"
            return None
        if scheme == "nx":
            if btn["M"]:
                return "pan" if shift else "zoom" if ctrl else "rot"
            return None
        return None

    def ev(name, down):
        def h(obj, e):
            st.GetInteractor().GetRenderWindow()  # 살아 있는지
            btn[name] = down
            m = decide()
            if m != mode["m"]:
                (start(m) if m else stop())
        return h

    if scheme in ("catia", "sw", "nx"):
        for n, a, b in (("L", "LeftButtonPressEvent", "LeftButtonReleaseEvent"), ("M", "MiddleButtonPressEvent", "MiddleButtonReleaseEvent"),
                        ("R", "RightButtonPressEvent", "RightButtonReleaseEvent")):
            st.AddObserver(a, ev(n, True)); st.AddObserver(b, ev(n, False))
    if wheel_invert:
        st.AddObserver("MouseWheelForwardEvent", lambda o, e: st.OnMouseWheelBackward())
        st.AddObserver("MouseWheelBackwardEvent", lambda o, e: st.OnMouseWheelForward())
    st._hutia = (scheme, btn, mode, decide)  # 시험용
    return st


# ───────── 앱에 적용 ─────────
def apply(app, vals=None):
    import hutia_vtk as vtk
    vals = vals or load(app.settings)
    app.opt = vals
    if vals["bg_preset"] in PRESETS:
        bot, top = PRESETS[vals["bg_preset"]]
    else:
        top, bot = vals["bg_top"], vals["bg_bottom"]
    t, b = QColor(top), QColor(bot)
    app.ren.SetBackground(b.redF(), b.greenF(), b.blueF()); app.ren.SetBackground2(t.redF(), t.greenF(), t.blueF()); app.ren.GradientBackgroundOn()
    app.rw.SetMultiSamples(int(vals["aa"]))
    app.marker.SetViewport(0, 0, 0.2 if vals["compass_big"] else 0.12, 0.28 if vals["compass_big"] else 0.18)
    app.iren.SetInteractorStyle(make_style(vtk, vals["mouse"], vals["wheel_invert"], vals["wheel_factor"]))
    if getattr(app, "lang", None) != vals["lang"] and hasattr(app, "set_lang"):
        app.set_lang(vals["lang"])
    for k, sc in shortcuts(app.settings, app).items():
        app.acts[k].setShortcut(QKeySequence(sc))
    _autosave_timer(app, int(vals["autosave_min"]))
    try:
        app.rw.Render()
    except Exception:
        pass


def _poly_faces(app, solid):
    import hutia_vtk as vtk
    sag, ang = float(app.opt.get("sag", 0.05)), float(app.opt.get("ang", 0.2))
    pts, polys, fid = vtk.vtkPoints(), vtk.vtkCellArray(), vtk.vtkIntArray()
    fid.SetName("face")
    faces = solid.val().Faces()
    for i, f in enumerate(faces):
        vs, ts = f.tessellate(sag, ang)
        base = pts.GetNumberOfPoints()
        for v in vs:
            pts.InsertNextPoint(v.x, v.y, v.z)
        for a, b, c in ts:
            polys.InsertNextCell(3); polys.InsertCellPoint(base + a); polys.InsertCellPoint(base + b); polys.InsertCellPoint(base + c)
            fid.InsertNextValue(i)
    pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetPolys(polys); pd.GetCellData().AddArray(fid)
    n = vtk.vtkPolyDataNormals(); n.SetInputData(pd); n.SplittingOff(); n.ConsistencyOn(); n.Update()
    return n.GetOutput(), faces


def autosave_path(app):
    path = getattr(app, "path", None) or app.doc.get("_path")
    if path:
        return os.path.splitext(path)[0] + ".autosave.hutia"
    d = app.opt.get("autosave_dir") or os.path.join(os.path.expanduser("~"), "Documents", "HuTIA_autosave")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "이름없음.autosave.hutia")


def autosave_now(app):
    import hutia_model as M
    p = autosave_path(app)
    M.save(app.doc, p)
    return p


def _autosave_timer(app, minutes):
    t = getattr(app, "_opt_autosave", None)
    if t is None:
        t = QTimer(app); t.timeout.connect(lambda: _safe_autosave(app)); app._opt_autosave = t
    t.stop()
    if minutes > 0:
        t.start(minutes * 60 * 1000)


def _safe_autosave(app):
    try:
        p = autosave_now(app); app.statusBar().showMessage(f"자동 저장: {p}", 4000)
    except Exception as e:
        app.statusBar().showMessage(f"자동 저장 실패: {e}", 6000)


# ───────── 설정 창 ─────────
class OptionsDialog(QDialog):
    def __init__(self, app):
        super().__init__(app)
        self.app = app; self.setWindowTitle("옵션"); self.resize(860, 560)
        self.vals = load(app.settings); self.w = {}
        lay = QVBoxLayout(self)
        top = QHBoxLayout(); self.find = QLineEdit(); self.find.setPlaceholderText("설정 찾기(예: 마우스 · 배경 · 저장)")
        self.find.textChanged.connect(self._filter); top.addWidget(self.find); lay.addLayout(top)
        body = QHBoxLayout(); self.cats = QListWidget(); self.cats.setMaximumWidth(170); self.stack = QStackedWidget()
        body.addWidget(self.cats); body.addWidget(self.stack, 1); lay.addLayout(body, 1)
        self.rows = []   # (분류 줄 번호, 칸 이름표, 위젯, 키)
        cats = []
        for c, *_ in SPEC:
            if c not in cats:
                cats.append(c)
        for ci, c in enumerate(cats + ["단축키"]):
            self.cats.addItem(c); page = QWidget(); self.stack.addWidget(page)
            if c == "단축키":
                self._shortcut_page(page); continue
            f = QFormLayout(page)
            for cc, k, name, typ, d, rng, tip in SPEC:
                if cc != c:
                    continue
                w = self._widget(typ, self.vals[k], rng); w.setToolTip(tip); lab = QLabel(name); lab.setToolTip(tip)
                f.addRow(lab, w); self.w[k] = (typ, w); self.rows.append((ci, lab, w, k))
        self.cats.currentRowChanged.connect(self.stack.setCurrentIndex); self.cats.setCurrentRow(0)
        bot = QHBoxLayout()
        for t, fn in (("기본값으로", self.reset), ("내보내기…", self.export), ("가져오기…", self.import_)):
            b = QPushButton(t); b.clicked.connect(fn); bot.addWidget(b)
        bot.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Apply | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("확인"); bb.button(QDialogButtonBox.Apply).setText("적용"); bb.button(QDialogButtonBox.Cancel).setText("취소")
        bb.accepted.connect(self.ok); bb.rejected.connect(self.reject); bb.button(QDialogButtonBox.Apply).clicked.connect(self.apply_now)
        bot.addWidget(bb); lay.addLayout(bot)
        self._mark()

    def _widget(self, typ, v, rng):
        if typ == "combo":
            w = QComboBox()
            for t, d in rng:
                w.addItem(t, d)
            w.setCurrentIndex(max(0, w.findData(v))); w.currentIndexChanged.connect(self._mark)
        elif typ == "int":
            w = QSpinBox(); w.setRange(*rng); w.setValue(int(v)); w.valueChanged.connect(self._mark)
        elif typ == "float":
            w = QDoubleSpinBox(); w.setDecimals(3); w.setRange(*rng); w.setValue(float(v)); w.valueChanged.connect(self._mark)
        elif typ == "bool":
            w = QCheckBox(); w.setChecked(bool(v)); w.toggled.connect(self._mark)
        elif typ == "color":
            w = QPushButton(v); w.setStyleSheet(f"background:{v}")
            w.clicked.connect(lambda _=False, b=w: self._pick_color(b))
        else:
            w = QLineEdit(str(v)); w.textChanged.connect(self._mark)
        return w

    def _pick_color(self, b):
        c = QColorDialog.getColor(QColor(b.text()), self)
        if c.isValid():
            b.setText(c.name()); b.setStyleSheet(f"background:{c.name()}"); self._mark()

    def _shortcut_page(self, page):
        v = QVBoxLayout(page); v.addWidget(QLabel("칸을 누르고 새 단축키를 누르세요(빈칸 = 없음). 같은 키가 두 번이면 빨강."))
        acts = getattr(self.app, "acts", {})
        cur = shortcuts(self.app.settings, self.app)
        self.sc = QTableWidget(len(acts), 2); self.sc.setHorizontalHeaderLabels(["동작", "단축키"])
        self.sc.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.sc_keys = []
        for i, (k, a) in enumerate(sorted(acts.items(), key=lambda x: x[0])):
            it = QTableWidgetItem(f"{a.text() or k}  ({k})"); it.setFlags(it.flags() & ~Qt.ItemIsEditable); self.sc.setItem(i, 0, it)
            e = QKeySequenceEdit(QKeySequence(cur.get(k, ""))); e.keySequenceChanged.connect(lambda *_: self._dup())
            self.sc.setCellWidget(i, 1, e); self.sc_keys.append(k)
        v.addWidget(self.sc)

    def _dup(self):
        seen = {}
        for i in range(self.sc.rowCount()):
            s = self.sc.cellWidget(i, 1).keySequence().toString()
            if s:
                seen.setdefault(s, []).append(i)
        bad = {i for v in seen.values() if len(v) > 1 for i in v}
        for i in range(self.sc.rowCount()):
            self.sc.item(i, 0).setBackground(QColor("#fdecea") if i in bad else QColor(0, 0, 0, 0))
        return bad

    def values(self):
        out = dict(self.vals)
        for k, (typ, w) in self.w.items():
            out[k] = (w.currentData() if typ == "combo" else w.value() if typ in ("int", "float") else w.isChecked() if typ == "bool"
                      else w.text())
        return out

    def _mark(self, *_):
        d = defaults(); v = self.values()
        for _, lab, w, k in self.rows:
            f = lab.font(); f.setBold(v[k] != d[k]); lab.setFont(f)

    def _filter(self, t):
        t = t.strip()
        hit = set()
        for ci, lab, w, k in self.rows:
            on = not t or t in lab.text() or t in (lab.toolTip() or "") or t in k
            lab.setVisible(on); w.setVisible(on)
            if on and t:
                hit.add(ci)
        for i in range(self.cats.count()):
            self.cats.item(i).setHidden(bool(t) and i not in hit and self.cats.item(i).text() != t)
        if hit:
            self.cats.setCurrentRow(min(hit))

    def _set(self, vals):
        for k, (typ, w) in self.w.items():
            v = vals.get(k, defaults()[k])
            if typ == "combo":
                w.setCurrentIndex(max(0, w.findData(v)))
            elif typ in ("int", "float"):
                w.setValue(v)
            elif typ == "bool":
                w.setChecked(bool(v))
            elif typ == "color":
                w.setText(v); w.setStyleSheet(f"background:{v}")
            else:
                w.setText(str(v))
        self._mark()

    def reset(self):
        self._set(defaults())

    def export(self, path=None):
        path = path or QFileDialog.getSaveFileName(self, "설정 내보내기", "HuTIA_설정.json", "JSON (*.json)")[0]
        if path:
            sc = {k: self.sc.cellWidget(i, 1).keySequence().toString() for i, k in enumerate(self.sc_keys)}
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"hutia_options": 1, "values": self.values(), "shortcuts": sc}, f, ensure_ascii=False, indent=1)
        return path

    def import_(self, path=None):
        path = path or QFileDialog.getOpenFileName(self, "설정 가져오기", "", "JSON (*.json)")[0]
        if not path:
            return
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if data.get("hutia_options") != 1:
            QMessageBox.warning(self, "옵션", "휴티아 설정 파일이 아닙니다"); return
        self._set({k: v for k, v in data.get("values", {}).items() if k in defaults()})
        for i, k in enumerate(self.sc_keys):
            if k in data.get("shortcuts", {}):
                self.sc.cellWidget(i, 1).setKeySequence(QKeySequence(data["shortcuts"][k]))

    def apply_now(self):
        if self._dup():
            QMessageBox.warning(self, "옵션", "같은 단축키가 둘 이상인 동작이 있습니다(빨강 줄)"); return False
        v = self.values(); save(self.app.settings, v)
        for i, k in enumerate(self.sc_keys):
            self.app.settings.setValue(_P + "sc/" + k, self.sc.cellWidget(i, 1).keySequence().toString())
        apply(self.app, v)
        self.app.statusBar().showMessage("옵션을 적용했습니다", 3000)
        return True

    def ok(self):
        if self.apply_now():
            self.accept()


# ───────── 카티아식 「시작」 메뉴 ─────────
def _start_menu(app):
    m = app.menuBar().addMenu("시작")
    m.setToolTip("카티아 Start 메뉴처럼 작업대를 바로 고릅니다")
    keys = getattr(app, "wb_keys", [])
    for i, k in enumerate(keys):
        name = app.tabs.tabText(i) if hasattr(app, "tabs") else k
        m.addAction(name or k, lambda i=i: app.tabs.setCurrentIndex(i))
    app.menuBar().insertMenu(app.menuBar().actions()[0], m)
    return m


def install(app):
    """메뉴 「도구 → 옵션…」 · 「시작」 메뉴 · 저장된 설정 적용 · 실행 취소 단계 · 자동 저장 · 표시 품질."""
    if getattr(app, "_opt_installed", False):
        return
    app._opt_installed = True
    app.opt = load(app.settings)
    app._poly_faces = lambda solid: _poly_faces(app, solid)
    orig_push = app.push_undo

    def push_undo(*a, **k):
        r = orig_push(*a, **k)
        n = int(app.opt.get("undo_depth", 100))
        while len(app.undo_stack) > n:
            app.undo_stack.pop(0)
        return r
    app.push_undo = push_undo
    tools = app.menus.get("tools") if hasattr(app, "menus") else None
    if tools is None:
        tools = app.menuBar().addMenu("도구"); app.menus["tools"] = tools
    a = tools.addAction("옵션…", lambda: OptionsDialog(app).exec()); a.setShortcut(QKeySequence("Ctrl+Alt+O")); app.acts["options"] = a
    tools.addAction("지금 자동 저장", lambda: _safe_autosave(app))
    _start_menu(app)
    apply(app, app.opt)
