# 휴티아 파트 디자인 작업대 화면(주철민 2026-12-10) — hutia_partdesign(포켓 · 그루브 · 두께 주기 · 면 지우기 · 변수 필렛 · 나사산 구멍
#   · 직선 패턴 · 원형 패턴 · 대칭(건너뛰기 · 방향 모서리 · 축 모서리 · 대칭 면))을
#   툴바 단추 + 값 창(값을 넣으면 바로 미리 보기)으로, 설계 트리는 오른쪽 단추(고치기 · 지우기 · 끄기 · 여기까지 보기 · 여기 뒤에 넣기)
#   · 끌어서 순서 바꾸기로 쓴다. hutia_app.py 는 고치지 않는다 — 앱에서 attach(self) 한 줄로 붙는다.
import copy
from PySide6.QtWidgets import (QDialog, QFormLayout, QVBoxLayout, QHBoxLayout, QLineEdit, QComboBox, QCheckBox, QLabel, QPushButton,
                               QDialogButtonBox, QToolButton, QMenu, QMessageBox, QInputDialog, QAbstractItemView, QWidget)
from PySide6.QtCore import Qt, QTimer, QObject, QEvent, QSize
from PySide6.QtGui import QColor
import hutia_model as M
import hutia_partdesign as P

# 단추: (작업 종류, 글자 아이콘, 이름, 풍선 도움말)
TOOLS = [("pocket", "▯", "포켓", "단면을 입체 안으로 밀어 파냅니다(사각 · 원 · 스케치, 끝까지)"),
         ("groove", "◔", "그루브", "단면을 축 둘레로 돌려 파냅니다(홈 · 링 홈)"),
         ("thickness", "⇕", "두께 주기", "고른 면을 법선 방향으로 밀어 붙이거나(+) 깎습니다(−)"),
         ("remove_face", "⌫", "면 지우기", "고른 면(구멍 · 필렛 · 돌기)을 지우고 둘레를 이어 메웁니다"),
         ("vfillet", "◜", "변수 필렛", "모서리 시작 → 끝으로 반지름이 바뀌는 필렛"),
         ("thread_hole", "⊛", "나사산 구멍", "M 나사 탭 구멍(드릴 + 끝 각, 나사산 모델 고르기)")]
# 패턴 · 대칭 — 앱에 이미 있는 단추(⋯ ⁘ ⇋)를 이 값 창으로 돌린다
PATTERN_TOOLS = [("lpattern", "⋯", "직선 패턴", "고른 작업(구멍 · 포켓 …)을 방향(축 · 모서리)으로 간격 · 개수만큼 반복, 낱개 건너뛰기"),
                 ("cpattern", "⁘", "원형 패턴", "고른 작업을 축(Z · 모서리) 둘레로 개수만큼 반복, 낱개 건너뛰기"),
                 ("mirror", "⇋", "대칭", "고른 작업(빈칸 = 몸 전체)을 평면(XY · XZ · YZ · 고른 면)에 대칭 복사")]
NAMES = {k: n for k, _, n, _ in TOOLS + PATTERN_TOOLS}

NUM, TXT, BOOL, COMBO, SKETCH, FACES, EDGES, PTS = "num", "txt", "bool", "combo", "sketch", "faces", "edges", "pts"
SRC, SKIP = "src", "skip"   # 반복할 작업 고르기 · 건너뛸 낱개 번호
FORMS = {
    "pocket": [("profile", "단면", COMBO, ["rect", "circle", "sketch"]), ("sketch", "스케치", SKETCH, None),
               ("w", "가로", NUM, None), ("h", "세로", NUM, None), ("d", "지름(원)", NUM, None), ("x", "중심 X", NUM, None), ("y", "중심 Y", NUM, None),
               ("z", "시작 높이 Z", NUM, None), ("depth", "깊이", NUM, None), ("through", "끝까지", BOOL, None), ("mid", "가운데 기준", BOOL, None),
               ("reverse", "반대 방향(스케치)", BOOL, None)],
    "groove": [("sketch", "단면 스케치(빈칸=점 목록)", SKETCH, None), ("pts", "단면 점 (반지름,높이; …)", PTS, None), ("angle", "각도", NUM, None),
               ("cx", "축 X", NUM, None), ("cy", "축 Y", NUM, None), ("z", "높이 옮김 Z", NUM, None), ("axis", "축(스케치)", COMBO, ["V", "H"])],
    "thickness": [("t", "두께(+붙임 · −깎음)", NUM, None), ("faces", "면", FACES, None), ("sel", "면 규칙(예 >Z)", TXT, None)],
    "remove_face": [("faces", "지울 면", FACES, None), ("sel", "면 규칙", TXT, None)],
    "vfillet": [("r1", "시작 반지름", NUM, None), ("r2", "끝 반지름", NUM, None), ("edges", "모서리", EDGES, None), ("sel", "모서리 규칙(예 |Z)", TXT, None)],
    "thread_hole": [("size", "호칭", COMBO, list(P.ISO)), ("x", "X", NUM, None), ("y", "Y", NUM, None), ("z", "시작 Z(빈칸=윗면)", TXT, None),
                    ("depth", "드릴 깊이", NUM, None), ("thread_depth", "나사 깊이(빈칸=드릴 깊이)", TXT, None), ("dir", "방향", COMBO, ["-Z", "+Z"]),
                    ("tip", "드릴 끝 각", NUM, None), ("modeled", "나사산 모델(무거움)", BOOL, None)],
    "lpattern": [("feature", "반복할 작업", SRC, None), ("n", "개수(원본 포함)", NUM, None), ("step", "간격", NUM, None),
                 ("dir", "방향", COMBO, ["X", "Y", "Z", "edge", "XYZ"]), ("dir_edge", "방향 모서리", EDGES, None),
                 ("reverse", "반대 방향", BOOL, None), ("skip", "건너뛸 번호(예 3, 5)", SKIP, None)],
    "cpattern": [("feature", "반복할 작업", SRC, None), ("n", "개수(원본 포함)", NUM, None), ("angle", "전체 각도(360 = 고르게)", NUM, None),
                 ("axis", "축", COMBO, ["Z", "X", "Y", "edge"]), ("axis_edge", "축 모서리(곧은 선 · 원)", EDGES, None),
                 ("cx", "축 중심 X", NUM, None), ("cy", "축 중심 Y", NUM, None), ("skip", "건너뛸 번호(예 2)", SKIP, None)],
    "mirror": [("feature", "대칭할 작업(빈칸 = 몸 전체)", SRC, None), ("plane", "대칭 평면", COMBO, ["YZ", "XZ", "XY", "face"]),
               ("plane_face", "대칭 면(평면)", FACES, None)],
}
# 새 패턴 · 대칭 작업의 기본 새 칸(옛 작업을 고칠 때도 채운다)
EXT_DEF = {"lpattern": {"step": 20.0, "dir": "X", "dir_edge": [], "reverse": 0.0, "skip": []},
           "cpattern": {"axis_edge": [], "skip": []}, "mirror": {"plane_face": []}}
# 3D 에서 고른 것을 넣으면 같이 바꿀 고르기 칸
PICK_SETS = {"dir_edge": ("dir", "edge"), "axis_edge": ("axis", "edge"), "plane_face": ("plane", "face")}
PREVIEW_MS = 250


def _num(s):
    s = str(s).strip()
    if s.startswith("="):
        return s
    return float(s)


def _pts_text(pts):
    return "; ".join(f"{a:g},{b:g}" for a, b in (pts or []))


def _pts_parse(s):
    out = []
    for chunk in str(s).replace("\n", ";").split(";"):
        if chunk.strip():
            a, b = chunk.split(",")
            out.append([float(a), float(b)])
    if len(out) < 3:
        raise ValueError("점이 3개 이상 필요합니다")
    return out


class FeatureDialog(QDialog):
    """작업 값 창(모달 아님 — 창을 연 채 3D 에서 면 · 모서리를 고를 수 있다). 값을 바꾸면 PREVIEW_MS 뒤 미리 보기."""

    def __init__(self, bench, ftype, pi, fid=None):
        super().__init__(bench.app)
        self.bench, self.app, self.ftype, self.pi, self.fid = bench, bench.app, ftype, pi, fid
        self.part = self.app.doc["parts"][pi]
        self.feat = bench.feature(pi, fid) if fid else None
        self.setWindowTitle(f"{NAMES[ftype]} — {'고치기: ' + self.feat['name'] if self.feat else '새로 만들기'}")
        self.setModal(False); self.setMinimumWidth(360)
        self.params = copy.deepcopy(self.feat["params"] if self.feat else M.FEATURES[ftype][1])
        if not self.feat and ftype == "pocket":
            self.params.update(w=10.0, h=10.0, d=8.0, depth=5.0)
        self.base_tools = {}; self.instances = ""
        self.base_solid, self.base_ix = self._base()
        if ftype in EXT_DEF:
            self._pattern_defaults()  # 새 작업이 받을 입체(면 · 모서리 번호는 이 입체 기준)
        if not self.feat and ftype in ("pocket", "thread_hole") and self.base_solid is not None:
            bb = self.base_solid.val().BoundingBox()
            self.params["z"] = round(bb.zmax - (self.params.get("depth", 5.0) if ftype == "pocket" else 0), 4) if ftype == "pocket" else ""
            self.params["x"], self.params["y"] = round((bb.xmin + bb.xmax) / 2, 3), round((bb.ymin + bb.ymax) / 2, 3)
        self._top = None; self.face_note = ""  # 포켓 시작 높이를 깊이에 맞춰 옮길 기준(윗면 높이)
        if not self.feat and ftype == "pocket":
            self._pocket_defaults()
        self.widgets = {}
        lay = QVBoxLayout(self); form = QFormLayout(); lay.addLayout(form)
        self.name = QLineEdit(self.feat["name"] if self.feat else ""); self.name.setPlaceholderText(f"(빈칸 = {NAMES[ftype]} N)")
        form.addRow("이름", self.name)
        for key, label, kind, opts in FORMS[ftype]:
            w = self._make(key, kind, opts)
            self.widgets[key] = (w, kind)
            if kind == SRC:
                row = QWidget(); hl = QHBoxLayout(row); hl.setContentsMargins(0, 0, 0, 0)
                hl.addWidget(w, 1)
                b = QPushButton("3D 에서 고른 면의 작업"); b.setToolTip("구멍 안쪽 면처럼 그 작업이 만든 면을 3D 에서 누르고 이 단추를 누르세요")
                b.clicked.connect(self.use_face_feature); hl.addWidget(b); self.btn_src = b
                form.addRow(label, row)
            elif kind in (FACES, EDGES):
                row = QWidget(); hl = QHBoxLayout(row); hl.setContentsMargins(0, 0, 0, 0)
                hl.addWidget(w, 1)
                b = QPushButton("3D 에서 고른 것 쓰기"); b.clicked.connect(lambda _=False, k=key, kd=kind: self.use_selection(k, kd))
                hl.addWidget(b); setattr(self, f"btn_{key}", b)
                form.addRow(label, row)
            else:
                form.addRow(label, w)
        if ftype == "pocket":
            self.widgets["sketch"][0].currentIndexChanged.connect(self._sketch_picked)
            self.widgets["depth"][0].textEdited.connect(self._depth_edited)
        if ftype == "thread_hole":
            b = QPushButton("고른 면 가운데에 놓기"); b.clicked.connect(self.place_on_face); form.addRow("", b); self.btn_place = b
        self.sel_info = QLabel(""); self.sel_info.setStyleSheet("color:#4a6572;"); lay.addWidget(self.sel_info)
        self.status = QLabel("값을 넣으면 바로 미리 봅니다"); self.status.setWordWrap(True); lay.addWidget(self.status)
        bb_ = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel | QDialogButtonBox.Apply)
        bb_.button(QDialogButtonBox.Ok).setText("확인"); bb_.button(QDialogButtonBox.Cancel).setText("취소")
        bb_.button(QDialogButtonBox.Apply).setText("미리 보기")
        bb_.accepted.connect(self.accept); bb_.rejected.connect(self.reject)
        bb_.button(QDialogButtonBox.Apply).clicked.connect(self.preview)
        lay.addWidget(bb_); self.buttons = bb_
        self.timer = QTimer(self); self.timer.setSingleShot(True); self.timer.timeout.connect(self.preview)
        self.sel_timer = QTimer(self); self.sel_timer.timeout.connect(self._sel_count); self.sel_timer.start(300)
        self.result = None; self.error = None
        self._last_depth = self.params.get("depth")
        if self.face_note:
            self.sel_info.setToolTip(self.face_note)
        self._show_base()
        self._sel_count()
        self.preview()

    # ── 포켓 기본값 ──
    def _sketch_plane_on_face(self, fid):
        g = self.bench.feature(self.pi, fid) if fid else None
        return bool(g) and g["type"] == "sketch" and isinstance(g["params"].get("plane"), dict)

    def _pocket_defaults(self):
        """면 위 포켓은 기본으로 안쪽을 판다: 트리에서 고른 스케치가 면 위면 그 스케치 + 반대 방향, 3D 에서 고른 평면이 윗면이면 아래로 · 밑면이면 위로."""
        sel = getattr(self.app, "sel_feature", None)
        if sel and sel[0] == self.pi and sel[1]:
            g = self.bench.feature(self.pi, sel[1])
            if g and g["type"] == "sketch":
                self.params["sketch"] = g["id"]; self.params["reverse"] = 1.0 if self._sketch_plane_on_face(g["id"]) else 0.0
                return
        if self.base_solid is None:
            return
        bb = self.base_solid.val().BoundingBox(); self._top = bb.zmax
        faces = [q[2] for q in getattr(self.app, "sel_items", []) if q[0] == self.pi and q[1] == "face"]
        if not faces:
            return
        try:
            fc = self.base_solid.val().Faces()[faces[0]]
        except IndexError:
            return
        if fc.geomType() != "PLANE":
            self.face_note = "고른 면이 평면이 아니라 윗면 기준으로 둡니다"; return
        c = fc.Center(); n = fc.normalAt(c)
        if abs(n.z) < 0.99:
            self.face_note = "옆면 포켓은 그 면에 스케치를 그려 [스케치] 단면으로 하세요 — 지금은 윗면 기준"; return
        d = float(self.params.get("depth") or 5.0)
        self.params["x"], self.params["y"] = round(c.x, 3), round(c.y, 3)
        if n.z > 0:   # 윗면: 면에서 아래로 깊이만큼
            self._top = c.z; self.params["z"] = round(c.z - d, 4)
        else:         # 밑면: 면에서 위로 깊이만큼
            self._top = None; self.params["z"] = round(c.z, 4)
        self.face_note = f"고른 면({'윗면' if n.z > 0 else '밑면'}) 가운데에서 안쪽으로 팝니다"

    def _sketch_picked(self, *_):
        fid = self.widgets["sketch"][0].currentData()
        if fid:
            if self.widgets["profile"][0].currentText() != "sketch":
                self.widgets["profile"][0].setCurrentText("sketch")
            self.widgets["reverse"][0].setChecked(self._sketch_plane_on_face(fid))

    def _depth_edited(self, text):
        """윗면에서 파는 포켓은 깊이를 바꾸면 시작 높이도 따라가 윗면에서 파이게 둔다."""
        if self._top is None:
            return
        try:
            d = float(text)
        except ValueError:
            return
        zw = self.widgets["z"][0]
        try:
            auto = abs(float(zw.text()) + float(self._last_depth) - self._top) < 1e-6
        except (ValueError, AttributeError, TypeError):
            auto = False
        if auto:
            zw.setText(f"{self._top - d:g}")
        self._last_depth = d

    # ── 패턴 · 대칭 기본값 ──
    def _pattern_defaults(self):
        p = self.params
        old_dir = "dir" in p
        for k, v in EXT_DEF[self.ftype].items():
            p.setdefault(k, copy.deepcopy(v))
        if self.ftype == "lpattern" and self.feat and not old_dir:
            v = [float(p.get(k) or 0) for k in ("dx", "dy", "dz")]
            nz = [i for i, x in enumerate(v) if abs(x) > 1e-12]
            if len(nz) == 1:   # 옛 직선 패턴(dx · dy · dz) → 축 방향 + 간격
                p["dir"] = "XYZ"[nz[0]]; p["step"] = abs(v[nz[0]]); p["reverse"] = 1.0 if v[nz[0]] < 0 else 0.0
            else:
                p["dir"] = "XYZ"
        if not self.feat:
            srcs = self._sources()
            sel = getattr(self.app, "sel_feature", None)
            pick = sel[1] if sel and sel[0] == self.pi and sel[1] in [g["id"] for g in srcs] else None
            if pick is None and self.ftype != "mirror" and srcs:
                pick = srcs[-1]["id"]
            p["feature"] = pick or ""

    def _sources(self):
        """반복할 수 있는 작업: 이 작업보다 앞에서 모양(도구)을 만든 것."""
        return [g for g in self.part["features"] if g["id"] in self.base_tools and (not self.feat or g is not self.feat)]

    def use_face_feature(self):
        """3D 에서 고른 면 → 그 면을 만든 작업을 「반복할 작업」 칸에."""
        ids = self._sel(FACES)
        if not ids or self.base_solid is None:
            self.status.setText("반복할 작업이 만든 면(예: 구멍 안쪽 면)을 3D 에서 먼저 누르세요"); self.app.set_pick("face"); self._show_base(); return None
        import cadquery as cq
        c = self.base_solid.val().Faces()[ids[0]].Center(); v = cq.Vertex.makeVertex(c.x, c.y, c.z)
        order = [g["id"] for g in self.part["features"]]
        fid = None
        for k in sorted(self.base_tools, key=lambda k: -order.index(k) if k in order else 0):
            try:
                if self.base_tools[k].val().distance(v) < 1e-4:
                    fid = k; break
            except Exception:
                continue
        w = self.widgets["feature"][0]
        i = w.findData(fid) if fid else -1
        if i < 0:
            self.status.setText("고른 면을 만든 작업을 찾지 못했습니다 — 목록에서 고르세요"); return None
        w.setCurrentIndex(i); self.changed()
        return fid

    # ── 창 칸 ──
    def _make(self, key, kind, opts):
        v = self.params.get(key)
        if kind == SRC:
            w = QComboBox()
            if self.ftype == "mirror":
                w.addItem("(몸 전체)", "")
            for g in self._sources():
                w.addItem(g["name"], g["id"])
            i = w.findData(v or ""); w.setCurrentIndex(max(0, i)); w.currentIndexChanged.connect(self.changed)
            return w
        if kind == SKIP:
            w = QLineEdit(", ".join(str(int(x)) for x in (v or []))); w.setPlaceholderText("(없음)"); w.textChanged.connect(self.changed)
            return w
        if kind == COMBO and key == "plane" and v and v not in opts:   # 기준면 위 대칭(옛 파일)
            opts = list(opts) + [str(v)]
        if kind == BOOL:
            w = QCheckBox(); w.setChecked(bool(v)); w.toggled.connect(self.changed)
        elif kind == COMBO:
            w = QComboBox(); w.addItems(opts)
            cur = "sketch" if key == "profile" and self.params.get("sketch") else str(v)
            if cur in opts:
                w.setCurrentText(cur)
            w.currentTextChanged.connect(self.changed)
        elif kind == SKETCH:
            w = QComboBox(); w.addItem("(없음)", "")
            for f in self.part["features"]:
                if f["type"] == "sketch" and (not self.feat or f is not self.feat):
                    w.addItem(f["name"], f["id"])
            i = w.findData(v or ""); w.setCurrentIndex(max(0, i)); w.currentIndexChanged.connect(self.changed)
        elif kind in (FACES, EDGES):
            w = QLabel(); w.setProperty("refs", list(v or [])); self._refs_text(w, kind)
        elif kind == PTS:
            w = QLineEdit(_pts_text(v)); w.textChanged.connect(self.changed)
        else:
            w = QLineEdit("" if v in (None, "") else (v if isinstance(v, str) else f"{v:g}")); w.textChanged.connect(self.changed)
        return w

    def _refs_text(self, w, kind):
        n = len(w.property("refs") or [])
        w.setText(f"{n}개 고름" if n else "(안 고름 — 규칙 칸을 쓰거나 3D 에서 고르세요)")

    def read(self):
        """창 값 → 작업 params(고르지 않은 칸은 그대로). 잘못 쓴 칸이 있으면 ValueError."""
        p = copy.deepcopy(self.params)
        for key, (w, kind) in self.widgets.items():
            if kind == SRC:
                p[key] = w.currentData() or ""
            elif kind == SKIP:
                try:
                    p[key] = sorted({int(x) for x in w.text().replace(";", ",").replace(" ", ",").split(",") if x.strip()})
                except ValueError:
                    raise ValueError(f"건너뛸 번호 「{w.text()}」 는 2, 4 처럼 쓰세요")
            elif kind == BOOL:
                p[key] = 1.0 if w.isChecked() else 0.0
            elif kind == COMBO:
                p[key] = w.currentText()
            elif kind == SKETCH:
                p[key] = w.currentData() or ""
            elif kind in (FACES, EDGES):
                p[key] = list(w.property("refs") or [])
            elif kind == PTS:
                if w.text().strip():
                    p[key] = _pts_parse(w.text())
            elif kind == NUM:
                try:
                    p[key] = _num(w.text())
                except ValueError:
                    raise ValueError(f"「{w.text()}」 은 숫자가 아닙니다")
            else:
                t = w.text().strip()
                p[key] = (_num(t) if key in ("z", "thread_depth") and t else t)
        if self.ftype in ("lpattern", "cpattern") and not p.get("feature"):
            raise ValueError("반복할 작업을 고르세요(목록 또는 3D 에서 면을 누르고 [3D 에서 고른 면의 작업])")
        if self.ftype == "pocket":
            if p.get("profile") == "sketch":
                if not p.get("sketch"):
                    raise ValueError("스케치를 고르세요")
                p["profile"] = "rect"
            else:
                p["sketch"] = ""
        return p

    # ── 3D 고르기 ──
    def _base(self):
        part = self.part
        if self.feat:
            s, _, t = M.rebuild(part, upto=self.fid, env=self.app.env, before=True)
        elif part.get("rollback"):
            s, _, t = M.rebuild(part, upto=part["rollback"], env=self.app.env)
        else:
            b = self.app.built[self.pi] if self.pi < len(self.app.built) else (None, {}, {})
            s, t = b[0], (b[2] if len(b) > 2 else {})
            if s is None:
                s, _, t = M.rebuild(part, env=self.app.env)
        self.base_tools = dict(t or {})
        return s, None

    def _show_base(self):
        """면 · 모서리 번호가 이 작업이 받을 입체와 맞도록 3D 에 그 입체를 보인다."""
        if self.base_solid is None:
            return
        b = list(self.app.built[self.pi]); b[0] = self.base_solid
        self.app.built[self.pi] = tuple(b); self.app.refresh_view()

    def _sel(self, kind):
        k = "face" if kind == FACES else "edge"
        return [q[2] for q in self.app.sel_items if q[0] == self.pi and q[1] == k]

    def _sel_count(self):
        nf, ne = len(self._sel(FACES)), len(self._sel(EDGES))
        self.sel_info.setText(f"3D 에서 고른 것: 면 {nf} · 모서리 {ne} (Ctrl+누르기로 여러 개)")

    def use_selection(self, key, kind):
        ids = self._sel(kind)
        if not ids:
            self.status.setText("3D 에서 " + ("면" if kind == FACES else "모서리") + "을 먼저 누르세요 — 위 [면/모서리 고르기] 단추")
            self.app.set_pick("face" if kind == FACES else "edge")
            self._show_base()
            return
        mk = M.face_ref if kind == FACES else M.edge_ref
        if key in PICK_SETS:   # 방향 · 축 · 대칭 면은 하나만
            ids = ids[:1]
            sw, val = PICK_SETS[key]
            self.widgets[sw][0].setCurrentText(val)
        w = self.widgets[key][0]; w.setProperty("refs", [mk(self.base_solid, i) for i in ids]); self._refs_text(w, kind)
        if "sel" in self.widgets:
            self.widgets["sel"][0].setText("")
        self.changed()

    def place_on_face(self):
        ids = self._sel(FACES)
        if not ids:
            self.status.setText("나사 구멍을 낼 면을 3D 에서 먼저 누르세요"); self.app.set_pick("face"); self._show_base(); return
        fc = self.base_solid.val().Faces()[ids[0]]
        c = fc.Center(); n = fc.normalAt(c)
        for k, v in (("x", c.x), ("y", c.y), ("z", c.z)):
            self.widgets[k][0].setText(f"{v:.3f}")
        self.widgets["dir"][0].setCurrentText("+Z" if n.z < -0.5 else "-Z")
        self.changed()

    # ── 미리 보기 ──
    def changed(self, *_):
        self.timer.start(PREVIEW_MS)

    def _trial(self, params):
        """사본 부품에 이 작업을 넣어(또는 바꿔) 만들어 본다 → (입체, 오류 글, 도구)."""
        part = copy.deepcopy(self.part)
        if self.feat:
            f = next(g for g in part["features"] if g["id"] == self.fid); f["params"] = params; f["suppressed"] = False
        else:
            f = P.insert_feature(part, self.ftype); f["params"] = params
        s, errs, tools = M.rebuild(part, upto=f["id"], env=self.app.env)
        return s, errs.get(f["id"]), tools.get(f["id"])

    def preview(self):
        self.timer.stop()
        try:
            p = self.read()
            s, err, tool = self._trial(p)
        except Exception as e:
            s, err, tool = None, str(e), None
        self.result, self.error = s, err
        if err or s is None:
            self.status.setText(f"⚠ {err or '입체가 없습니다'}"); self.status.setStyleSheet("color:#c62828;")
            self.buttons.button(QDialogButtonBox.Ok).setEnabled(False)
            return False
        v0 = self.base_solid.val().Volume() if self.base_solid is not None else 0.0
        v1 = s.val().Volume()
        extra = ""
        if self.ftype in ("lpattern", "cpattern"):
            n = int(round(float(p["n"]))); sk = p.get("skip") or []
            extra = f" · 낱개 {n - len(sk)}/{n}" + (f"(건너뜀 {', '.join(map(str, sk))})" if sk else "")
        self.instances = extra
        self.status.setText(f"미리 보기 — 부피 {v0:,.1f} → {v1:,.1f} mm³ ({v1 - v0:+,.1f}){extra}"); self.status.setStyleSheet("color:#1f6e38;")
        self.buttons.button(QDialogButtonBox.Ok).setEnabled(True)
        b = list(self.app.built[self.pi]); b[0] = s; self.app.built[self.pi] = tuple(b)
        self.app.refresh_view()
        if tool is not None:
            try:
                self.app._highlight_shape(M.placed(self.part, tool), "solid")
            except Exception:
                pass
        return True

    def accept(self):
        if not self.preview():
            return
        p = self.read()
        self.app.push_undo()
        part = self.app.doc["parts"][self.pi]
        if self.feat:
            f = self.bench.feature(self.pi, self.fid); f["params"] = p
        else:
            f = P.insert_feature(part, self.ftype); f["params"] = p
        if self.name.text().strip():
            f["name"] = self.name.text().strip()
        self.sel_timer.stop()
        self.bench.last = f
        super().accept()
        self.app.rebuild_all()
        self.app.statusBar().showMessage(f"{f['name']} {'고침' if self.feat else '추가'} — 트리에서 오른쪽 단추로 고치기 · 여기까지 보기")

    def reject(self):
        self.sel_timer.stop()
        super().reject()
        self.app.rebuild_all()


class _TreeDrop(QObject):
    """설계 트리 끌어 놓기 → move_feature(가리키는 작업보다 앞으로는 못 감)."""

    def __init__(self, bench):
        super().__init__(bench.app.tree.viewport()); self.bench = bench

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Drop:
            tree = self.bench.app.tree
            src = tree.currentItem(); dst = tree.itemAt(ev.position().toPoint())
            below = dst is not None and ev.position().toPoint().y() > tree.visualItemRect(dst).center().y()
            self.bench.drop(src, dst, below)
            ev.setDropAction(Qt.IgnoreAction); ev.accept()
            return True
        return False


class PartDesignBench(QObject):
    """앱(hutia_app.Hutia)에 붙는 파트 디자인 작업대: 단추 · 값 창 · 트리 오른쪽 단추 · 끌어 옮기기 · 여기까지 보기."""

    def __init__(self, app):
        super().__init__(app)
        self.app = app; self.dialog = None; self.last = None; self.buttons = {}
        self._add_buttons()
        tree = app.tree
        try:
            tree.customContextMenuRequested.disconnect(app.on_tree_menu)
        except Exception:
            pass
        tree.customContextMenuRequested.connect(self.on_menu)
        tree.setDragEnabled(True); tree.setAcceptDrops(True); tree.viewport().setAcceptDrops(True); tree.setDropIndicatorShown(True)
        tree.setDragDropMode(QAbstractItemView.DragDrop); tree.setDefaultDropAction(Qt.MoveAction)  # 놓기는 아래 _TreeDrop 이 가로챈다
        self.dropper = _TreeDrop(self); tree.viewport().installEventFilter(self.dropper)
        self._orig_rebuild, self._orig_fill = app.rebuild_all, app.fill_tree
        app.rebuild_all = self.rebuild_all
        app.fill_tree = self.fill_tree

    # ── 툴바 ──
    def _add_buttons(self):
        app = self.app
        page = app.tabs.widget(app.wb_keys.index("wb_part")) if "wb_part" in getattr(app, "wb_keys", []) else None
        if page is None:
            return
        hl = page.layout()
        # 원래 앱 [포켓](스케치 잘라 돌출)은 새 [포켓](사각 · 원 · 스케치)이 대신한다 — 새 단추를 그 자리에 둔다
        old = next((b for b, k in getattr(app, "tool_btns", []) if k == "pocket" and hl.indexOf(b) >= 0), None)
        pocket_at = None
        if old is not None:
            pocket_at = hl.indexOf(old); hl.removeWidget(old); old.hide(); old.deleteLater()
            app.tool_btns = [(b, k) for b, k in app.tool_btns if b is not old]
        at = next((i for i in range(hl.count()) if hl.itemAt(i).spacerItem() is not None), hl.count())
        for ftype, glyph, name, tip in TOOLS:
            b = QToolButton(); b.setIcon(app._icon(glyph, "#1565c0")); b.setIconSize(QSize(30, 30)); b.setText(name)
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setAutoRaise(True); b.setMinimumWidth(62); b.setToolTip(tip)
            b.setObjectName(f"pd_{ftype}")
            b.clicked.connect(lambda _=False, t=ftype: self.open(t))
            if ftype == "pocket" and pocket_at is not None:
                hl.insertWidget(pocket_at, b); at += 1
            else:
                hl.insertWidget(at, b); at += 1
            self.buttons[ftype] = b
            if ftype == "pocket" and old is not None:  # 앱 시험 · 말 바꾸기가 「pocket」 단추로 찾는다
                app.tool_btns.append((b, "pocket"))
        for ftype, glyph, name, tip in PATTERN_TOOLS:   # 앱의 ⋯ ⁘ ⇋ 단추는 자리 · 이름 그대로, 누르면 이 값 창
            b = next((x for x, k in getattr(app, "tool_btns", []) if k == ftype and hl.indexOf(x) >= 0), None)
            if b is None:
                continue
            try:
                b.clicked.disconnect()
            except Exception:
                pass
            b.clicked.connect(lambda _=False, t=ftype: self.open(t)); b.setToolTip(tip); b.setObjectName(f"pd_{ftype}")
            self.buttons[ftype] = b

    # ── 값 창 ──
    def feature(self, pi, fid):
        return next((f for f in self.app.doc["parts"][pi]["features"] if f["id"] == fid), None)

    def open(self, ftype, pi=None, fid=None):
        app = self.app; pi = app.cur_part if pi is None else pi
        part = app.doc["parts"][pi]
        if not part["features"] and not part.get("sheet"):
            QMessageBox.information(app, "휴티아", "먼저 돌출 · 회전으로 입체를 만드세요."); return None
        if self.dialog is not None and self.dialog.isVisible():
            self.dialog.reject()
        self.dialog = FeatureDialog(self, ftype, pi, fid)
        self.dialog.show(); self.dialog.adjustSize()
        vw = getattr(app, "vtkw", None)
        if vw is not None:  # 3D 화면 오른쪽 위 — 미리 보기를 가리지 않게
            tl = vw.mapToGlobal(vw.rect().topRight())
            self.dialog.move(tl.x() - self.dialog.frameGeometry().width() - 8, tl.y() + 8)
        return self.dialog

    def edit(self, pi, fid):
        f = self.feature(pi, fid)
        if f["type"] in FORMS:
            return self.open(f["type"], pi, fid)
        it = self._item(pi, fid)
        if it is not None:
            self.app.on_tree_double(it)  # 다른 작업은 앱의 속성 창으로

    # ── 다시 만들기(되돌림 표시를 지킴) ──
    def rebuild_all(self, reset=False):
        self._orig_rebuild(reset)
        changed = False
        for pi, part in enumerate(self.app.doc["parts"]):
            if part.get("rollback") and pi < len(self.app.built):
                s, errs, tools = P.build(part, env=self.app.env)
                self.app.built[pi] = (s, errs, tools); changed = True
        if changed:
            self.fill_tree(); self.app.refresh_view()
            self.app.statusBar().showMessage("여기까지 보기 중 — 회색 작업은 아직 안 만든 것입니다(오른쪽 단추 → 끝까지 보기)")

    def fill_tree(self):
        self._orig_fill()
        for pi, part in enumerate(self.app.doc["parts"]):
            rb = part.get("rollback")
            if not rb:
                continue
            past = False
            for f in part["features"]:
                it = self._item(pi, f["id"])
                if it is None:
                    continue
                if past:
                    it.setForeground(0, QColor("#9e9e9e")); it.setText(0, "· " + it.text(0))
                if f["id"] == rb:
                    it.setText(0, it.text(0) + "   ◀ 여기까지 보기"); it.setForeground(0, QColor("#1565c0")); past = True

    def _item(self, pi, fid):
        tree = self.app.tree
        root = tree.topLevelItem(0)
        if root is None:
            return None
        stack = [root]
        while stack:
            it = stack.pop()
            d = it.data(0, Qt.UserRole)
            if d and d[0] == "feat" and d[1] == pi and d[2] == fid:
                return it
            stack += [it.child(i) for i in range(it.childCount())]
        return None

    # ── 트리 오른쪽 단추 ──
    def menu_for(self, item):
        kind, pi, fid = item.data(0, Qt.UserRole)
        if kind != "feat":
            return None
        part = self.app.doc["parts"][pi]; f = self.feature(pi, fid)
        m = QMenu(self.app)
        def act(text, fn):
            a = m.addAction(text); a.triggered.connect(fn); return a
        act("고치기…", lambda: self.edit(pi, fid))
        act("켜기" if f.get("suppressed") else "끄기(빼고 만들기)", lambda: self.toggle(pi, fid))
        act("지우기", lambda: self.delete(pi, fid))
        act("이름 바꾸기…", lambda: self.rename(pi, fid))
        m.addSeparator()
        act("여기까지 보기", lambda: self.rollback(pi, fid))
        if part.get("rollback"):
            act("끝까지 보기", lambda: self.rollback(pi, None))
        sub = m.addMenu("여기 뒤에 넣기")
        for t, glyph, name, _ in TOOLS + PATTERN_TOOLS:
            a = sub.addAction(f"{glyph} {name}"); a.triggered.connect(lambda _=False, tt=t: self.insert_after(pi, fid, tt))
        m.addSeparator()
        act("위로 옮기기", lambda: self.move(pi, fid, -1))
        act("아래로 옮기기", lambda: self.move(pi, fid, +1))
        return m

    def on_menu(self, pos):
        item = self.app.tree.itemAt(pos)
        if not item:
            return
        m = self.menu_for(item)
        if m is None:
            return self.app.on_tree_menu(pos)  # 부품 · 조립 구속 줄은 앱의 원래 메뉴
        m.exec(self.app.tree.viewport().mapToGlobal(pos))

    def _say(self, msg, bad=False):
        self.app.statusBar().showMessage(msg)
        self.app.statusBar().setStyleSheet(f"background:{'#fdecea' if bad else '#e8f5ec'};")

    def toggle(self, pi, fid):
        self.app.push_undo(); f = self.feature(pi, fid); f["suppressed"] = not f.get("suppressed"); self.app.rebuild_all()

    def delete(self, pi, fid):
        part = self.app.doc["parts"][pi]
        users = [g["name"] for g in part["features"] if fid in P.refs_of(g)]
        if users:
            self._say(f"⚠ 「{self.feature(pi, fid)['name']}」 은 {', '.join(users)} 이(가) 쓰고 있어 지울 수 없습니다", True); return False
        self.app.push_undo()
        part["features"] = [g for g in part["features"] if g["id"] != fid]
        if part.get("rollback") == fid:
            P.rollback_clear(part)
        self.app.rebuild_all(); return True

    def rename(self, pi, fid, name=None):
        f = self.feature(pi, fid)
        if name is None:
            name, ok = QInputDialog.getText(self.app, "이름 바꾸기", "새 이름", text=f["name"])
            if not ok:
                return
        if name:
            self.app.push_undo(); f["name"] = name; self.app.rebuild_all()

    def rollback(self, pi, fid):
        part = self.app.doc["parts"][pi]
        if fid is None:
            P.rollback_clear(part)
        else:
            P.rollback_to(part, fid)
        self.app.rebuild_all()

    def insert_after(self, pi, fid, ftype):
        part = self.app.doc["parts"][pi]
        P.rollback_to(part, fid); self.app.rebuild_all()
        return self.open(ftype, pi)

    def move(self, pi, fid, step):
        part = self.app.doc["parts"][pi]
        i = next(k for k, g in enumerate(part["features"]) if g["id"] == fid)
        return self.move_to(pi, fid, i + step)

    def move_to(self, pi, fid, to):
        part = self.app.doc["parts"][pi]
        if to < 0 or to >= len(part["features"]):
            return False
        old = list(part["features"])
        try:
            P.move_feature(part, fid, to)
        except RuntimeError as e:
            self._say(f"⚠ 옮기지 못함 — {e}", True); return False
        if [g["id"] for g in old] == [g["id"] for g in part["features"]]:
            return False
        new = list(part["features"]); part["features"][:] = old
        self.app.push_undo(); part["features"][:] = new
        self.app.rebuild_all(); return True

    def drop(self, src, dst, below=False):
        """트리에서 src 작업을 dst 작업 자리(below=True 면 그 뒤)로 끌어 놓음."""
        if src is None or dst is None:
            return False
        a, b = src.data(0, Qt.UserRole), dst.data(0, Qt.UserRole)
        if not a or not b or a[0] != "feat" or b[0] != "feat" or a[1] != b[1] or a[2] == b[2]:
            self._say("작업은 같은 부품 안에서만 옮길 수 있습니다", True); return False
        part = self.app.doc["parts"][a[1]]
        ids = [g["id"] for g in part["features"]]
        i, j = ids.index(a[2]), ids.index(b[2])
        to = j + (1 if below else 0) - (1 if i < j + (1 if below else 0) else 0)
        return self.move_to(a[1], a[2], to)


def attach(app):
    """hutia_app.Hutia 에 파트 디자인 작업대를 붙인다(앱 __init__ 끝에서 한 줄). 돌려주는 것: PartDesignBench."""
    if getattr(app, "pd_bench", None) is not None:  # 앱 __init__ 이 이미 붙였으면 그대로
        return app.pd_bench
    app.pd_bench = PartDesignBench(app)
    import hutia_sketch_cst_ui  # 스케치 구속 화면(두 번 눌러 치수 고치기 · 끄기 · 부딪힘 목록)
    hutia_sketch_cst_ui.attach(app)
    import hutia_multibody_ui  # 바디 · 불리언 · 공개(퍼블리케이션) 단추와 트리 표시(주철민 2026-12-10)
    hutia_multibody_ui.attach(app.pd_bench)
    import hutia_upto_ui  # noqa: F401  포켓 · 돌출 「면까지」 칸 · 스케처 슬롯 · 다각형 · 코너 · 모따기 단추(주철민 2026-12-10)
    import hutia_draft_map_ui, hutia_powercopy_ui  # 구배 분석(색 지도) · 파워카피/UDF 단추와 트리 메뉴(주철민 2026-12-11)
    hutia_draft_map_ui.attach(app.pd_bench); hutia_powercopy_ui.attach(app.pd_bench)
    return app.pd_bench
