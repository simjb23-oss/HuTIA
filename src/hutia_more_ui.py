# 곽두팔 4개 기능을 화면에 붙인다(김호철 2026-12-11) — 새 파일 하나 + hutia_app 에 install 한 줄.
#   판금 보강(hutia_sheetmetal_more) : 판금 탭 단추 7개(컷아웃 · 엠보스 · 비드 · 루버 · 조그 · 닫힌 모서리 · 판금 인식)
#       + 3D 접은 모양 · 전개도 · 점검이 새 키(cutouts · stamps · jogs · corners)를 따르게 감싼다(hutia_sheetmetal 은 안 고침).
#   DXF(hutia_dxf)            : 스케치 탭 「DXF 불러오기」, 도면 탭 「스케치 → DXF」. DWG 는 ODA 없으면 안내만.
#   원액기(hutia_juicer)       : 파트 탭 「원액기 점검」(압축비 · 처리량 · 틈 · 망 · 재질).
#   용어집(hutia_glossary)     : 단추 툴팁을 tooltip(키)로 통일 + 「도움말 › 카티아 용어 찾기」.
#   고동일 05 v2 자리: hutia_catia_shell.GROUPS 에 묶음을 더한다 — 반드시 catia_shell.install 보다 먼저 부른다.
import os
from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import (QToolButton, QInputDialog, QMessageBox, QFileDialog, QDialog, QVBoxLayout, QLineEdit,
                               QTableWidget, QTableWidgetItem, QHeaderView, QLabel)

SM_EXTRA = ("cutouts", "stamps", "jogs", "corners")
TR_MORE = {
    "sm_cutout": ("컷아웃", "Cutout", "切口"), "sm_emboss": ("엠보스", "Emboss", "压凸"), "sm_bead": ("비드", "Bead", "加强筋"),
    "sm_louver": ("루버", "Louver", "百叶窗"), "sm_jog": ("조그", "Jog", "错位折弯"), "sm_corner": ("닫힌 모서리", "Closed corner", "封闭角"),
    "sm_recog": ("판금 인식", "Recognize", "识别钣金"), "dxf_in": ("DXF 불러오기", "Import DXF", "导入DXF"),
    "dxf_out": ("스케치 → DXF", "Sketch to DXF", "草图转DXF"), "juicer_check": ("원액기 점검", "Juicer check", "原汁机检查"),
    "glossary": ("카티아 용어 찾기", "CATIA terms", "CATIA术语"),
    "fta_check": ("FTA 의미 검사", "FTA semantic check", "FTA语义检查"), "tol_stack": ("공차 분석", "Tolerance stack", "公差分析"),
    "web3d": ("3D 웹 보기(.html)", "3D web view (.html)", "3D网页查看"),
    # 위 메뉴 제목(언어 바꾸기 때 app.menus 로 같이 바뀜)
    "menu_start": ("시작", "Start", "开始"), "menu_kw": ("지식설계", "Knowledgeware", "知识工程"),
    "menu_help": ("도움말", "Help", "帮助"), "menu_juicer": ("원액기", "Juicer", "原汁机"),
}
# 남의 모듈이 한국어 제목으로 단 메뉴 → 번역 키(그 파일은 안 고치고 여기서 app.menus 에 올린다)
MENU_KEYS = {"시작": "menu_start", "지식설계": "menu_kw"}
# 단추(작업대, 키, 글리프, 메서드 이름) — 아이콘은 겉옷이 ICON_MAP 으로 바꾼다
BUTTONS = [
    ("wb_sheet", "sm_cutout", "◌", "sm_cutout"), ("wb_sheet", "sm_emboss", "▣", "sm_emboss"), ("wb_sheet", "sm_bead", "═", "sm_bead"),
    ("wb_sheet", "sm_louver", "≋", "sm_louver"), ("wb_sheet", "sm_jog", "⌐", "sm_jog"), ("wb_sheet", "sm_corner", "⌟", "sm_corner"),
    ("wb_sheet", "sm_recog", "⟲", "sm_recog"),
    ("wb_sketch", "dxf_in", "⇩", "dxf_in"), ("wb_draw", "dxf_out", "⇪", "dxf_out"),
    ("wb_part", "juicer_check", "J", "juicer_check"),
    ("wb_draw", "fta_check", "✓", "fta_check"), ("wb_asm", "tol_stack", "±", "tol_stack"),
]
# 05 v2 묶음(겉옷 오른쪽 단추줄)
GROUPS_MORE = {
    "wb_sheet": [("보강", ["sm_cutout", "sm_emboss", "sm_bead", "sm_louver", "sm_jog", "sm_corner"]), ("인식", ["sm_recog"])],
    "wb_sketch": [("가져오기", ["dxf_in"])],
    "wb_draw": [("DXF", ["dxf_out"]), ("공차", ["fta_check"])],
    "wb_asm": [("공차", ["tol_stack"])],
    "wb_part": [("원액기", ["juicer_check"])],
}


# ───────── 판금: 3D · 전개도 · 점검이 새 키를 따르게 ─────────
def wrap_sheetmetal():
    import hutia_sheetmetal as S, hutia_sheetmetal_more as SM
    if getattr(S, "_more_wrapped", False):
        return
    busy = [False]
    o_folded, o_check, o_export = S.folded, S.check, S.export_flat
    has = lambda sm: isinstance(sm, dict) and any(sm.get(k) for k in SM_EXTRA)

    def guard(fn_more, fn_orig):
        def f(sm, *a, **k):
            if busy[0] or not has(sm):
                return fn_orig(sm, *a, **k)
            busy[0] = True
            try:
                return fn_more(sm, *a, **k)
            finally:
                busy[0] = False
        return f
    S.folded = guard(SM.folded_more, o_folded)
    S.check = guard(SM.check_more, o_check)
    S.export_flat = guard(SM.export_flat_more, o_export)
    S._more_wrapped = True


class More:
    def __init__(self, app):
        self.app = app

    # ── 공통 ──
    def _sheet(self):
        return self.app._sheet()

    def _num(self, title, label, v, lo=-1e4, hi=1e4, dec=2):
        if getattr(self.app, "testing", False) and getattr(self, "answers", None):
            return self.answers.pop(0), True
        return QInputDialog.getDouble(self.app, title, label, v, lo, hi, dec)

    def _item(self, title, label, items):
        if getattr(self.app, "testing", False) and getattr(self, "answers", None):
            return self.answers.pop(0), True
        return QInputDialog.getItem(self.app, title, label, items, 0, False)

    def _apply(self, sm, key, rec, msg):
        self.app.push_undo()
        sm.setdefault(key, []).append(rec)
        self.app.rebuild_all()
        err = (self.app.built[self.app.cur_part][1] or {}).get("sheet") if self.app.built else None
        if err:
            sm[key].pop(); self.app.rebuild_all()
            self.app.statusBar().showMessage(f"못 넣음 — {err}"); return False
        self.app.statusBar().showMessage(msg); return True

    def _where(self, sm, title):
        n = len(sm.get("flanges", []))
        items = ["바닥판"] + [f"플랜지 {i}" for i in range(n)]
        it, ok = self._item(title, "어디에", items)
        if not ok:
            return None
        return "base" if it == "바닥판" else int(str(it).split()[-1])

    # ── 판금 보강 ──
    def sm_cutout(self):
        sm = self._sheet()
        if sm is None: return
        t = "컷아웃"
        on = self._where(sm, t)
        if on is None: return
        kind, ok = self._item(t, "모양", ["원", "사각", "슬롯"])
        if not ok: return
        c = {"on": on, "type": {"원": "circle", "사각": "rect"}.get(kind, "slot")}
        if c["type"] == "circle":
            c["d"], ok = self._num(t, "지름(mm)", 8, 0.1)
        else:
            c["w"], ok = self._num(t, "폭(mm)", 6, 0.1)
            if ok:
                c["h" if c["type"] == "rect" else "L"], ok = self._num(t, "높이(mm)" if c["type"] == "rect" else "전체 길이(mm)", 15, 0.1)
        if not ok: return
        if on == "base":
            c["x"], ok = self._num(t, "중심 X(mm, 바닥판)", 0)
            if ok: c["y"], ok = self._num(t, "중심 Y(mm, 바닥판)", 0)
        else:
            c["seg"] = 0
            c["a"], ok = self._num(t, "변 방향 거리(mm, 시작점부터)", 20, 0)
            if ok: c["v"], ok = self._num(t, "벽 위로 거리(mm, 굽힘 끝부터)", 5, 0)
        if ok:
            self._apply(sm, "cutouts", c, f"컷아웃을 넣었습니다({'바닥판' if on == 'base' else f'플랜지 {on}'})")

    def _stamp(self, typ):
        sm = self._sheet()
        if sm is None: return
        t = TR_MORE["sm_" + typ][0]
        st = {"type": typ}
        if typ == "emboss":
            shp, ok = self._item(t, "모양", ["사각", "원"])
            if not ok: return
            st["shape"] = "rect" if shp == "사각" else "circle"
            if st["shape"] == "rect":
                st["w"], ok = self._num(t, "가로(mm)", 20, 0.1)
                if ok: st["h"], ok = self._num(t, "세로(mm)", 10, 0.1)
            else:
                st["d"], ok = self._num(t, "지름(mm)", 10, 0.1)
        else:
            st["L"], ok = self._num(t, "길이(mm)", 40, 0.1)
            if ok: st["w"], ok = self._num(t, "폭(mm)", 6, 0.1)
        if ok: st["x"], ok = self._num(t, "중심 X(mm)", 0)
        if ok: st["y"], ok = self._num(t, "중심 Y(mm)", 0)
        if ok: st["height"], ok = self._num(t, "높이(mm)", 2, 0.1)
        if ok:
            st["angle"] = 0.0
            self._apply(sm, "stamps", st, f"{t}를 넣었습니다")

    def sm_emboss(self): self._stamp("emboss")
    def sm_bead(self): self._stamp("bead")
    def sm_louver(self): self._stamp("louver")

    def sm_jog(self):
        sm = self._sheet()
        if sm is None: return
        x, ok = self._num("조그", "굽힘 위치 X(mm, 바닥판)", 10)
        if not ok: return
        h, ok = self._num("조그", "높이 차(mm, + 위)", 8)
        if ok:
            self._apply(sm, "jogs", {"x": x, "h": h}, "조그를 넣었습니다")

    def sm_corner(self):
        sm = self._sheet()
        if sm is None: return
        n = len(sm.get("flanges", []))
        if n < 2:
            QMessageBox.information(self.app, "닫힌 모서리", "맞닿는 플랜지가 둘 이상 있어야 합니다."); return
        items = [f"플랜지 {i}" for i in range(n)]
        a, ok = self._item("닫힌 모서리", "덮는 플랜지", items)
        if not ok: return
        b, ok = self._item("닫힌 모서리", "맞닿는 플랜지", items)
        if not ok: return
        g, ok = self._num("닫힌 모서리", "틈(mm)", 0.3, -5, 5)
        if ok:
            self._apply(sm, "corners", {"a": int(str(a).split()[-1]), "b": int(str(b).split()[-1]), "gap": g}, "닫힌 모서리를 넣었습니다")

    def sm_recog(self):
        import hutia_sheetmetal_more as SM, hutia_model as M
        app = self.app; pi = app.cur_part
        solid = app.built[pi][0] if app.built and pi < len(app.built) else None
        if solid is None:
            QMessageBox.information(app, "판금 인식", "인식할 입체가 있는 부품을 고르세요."); return
        try:
            sm = SM.recognize(solid)
        except Exception as e:
            QMessageBox.warning(app, "판금 인식", f"판금으로 못 읽었습니다 — 일정 두께 상자형 · L형만 됩니다.\n({e})"); return
        app.push_undo()
        p = M.new_part(app.doc["parts"][pi]["name"] + "_판금")
        warn = sm.pop("warnings", [])
        p["sheet"] = sm; app.doc["parts"].append(p)
        app.cur_part = len(app.doc["parts"]) - 1; app.rebuild_all(reset=True)
        app.statusBar().showMessage(f"판금 부품으로 읽었습니다(두께 {sm['t']} mm, 플랜지 {len(sm['flanges'])}개)"
                                    + (" — 못 맞춘 것: " + "; ".join(map(str, warn)) if warn else ""))

    # ── DXF ──
    def dxf_in(self, path=None):
        import hutia_dxf as X, hutia_model as M
        app = self.app
        if path is None:
            path, _ = QFileDialog.getOpenFileName(app, "DXF 불러오기", "", "DXF · DWG (*.dxf *.dwg)")
            if not path: return
        try:
            sk = X.dxf_to_sketch(path)
        except Exception as e:
            QMessageBox.warning(app, "DXF 불러오기", str(e) if X.DWG_MSG in str(e) else f"못 읽었습니다: {e}"); return
        app.push_undo()
        f = M.new_feature(app.doc["parts"][app.cur_part], "sketch", plane="XY", sk=sk.to_dict())
        f["name"] = os.path.splitext(os.path.basename(path))[0]
        app.rebuild_all(); app.sel_feature = (app.cur_part, f["id"])
        app.statusBar().showMessage(f"DXF 를 스케치로 넣었습니다(XY 평면): 선 {len(sk.lines)} · 원 {len(sk.circles)} · 호 {len(sk.arcs)} · 스플라인 {len(sk.splines)}")
        return f

    def dxf_out(self, path=None):
        import hutia_dxf as X, hutia_sketch as SK, hutia_model as M
        app = self.app; pi = app.cur_part
        sks = [g for g in app.doc["parts"][pi]["features"] if g["type"] == "sketch"]
        if not sks:
            QMessageBox.information(app, "스케치 → DXF", "이 부품에 스케치가 없습니다."); return
        sel = getattr(app, "sel_feature", None)
        f = next((g for g in sks if sel and sel[0] == pi and g["id"] == sel[1]), None)
        if f is None:
            if len(sks) == 1:
                f = sks[0]
            else:
                nm, ok = self._item("스케치 → DXF", "어느 스케치", [g["name"] for g in sks])
                if not ok: return
                f = next(g for g in sks if g["name"] == nm)
        if path is None:
            path, _ = QFileDialog.getSaveFileName(app, "스케치 → DXF", f"{f['name']}.dxf", "DXF (*.dxf);;DWG (*.dwg)")
            if not path: return
        env = getattr(app, "env", {}) or {}
        sk = SK.Sketch.from_dict(f["params"]["sk"], env=lambda e: M.safe_eval(e, env))
        try:
            X.sketch_to_dxf(sk, path)
        except Exception as e:
            QMessageBox.warning(app, "스케치 → DXF", str(e)); return
        app.statusBar().showMessage(f"DXF 저장: {path}")
        return path

    # ── 원액기 ──
    def juicer_check(self):
        import hutia_juicer as J
        app = self.app
        try:
            try:
                D = J.from_juicer_doc(app.doc)       # 지금 문서가 원액기 파라미터(screw_d · strainer_d …)를 가졌으면 그것으로
                src = "지금 문서"
            except Exception:
                D = J.from_juicer_doc(); src = "원액기 예제(juicer_parts)"
            S, txt = J.report(D["screw"], D["drum_r"], screen=D["screen"])
        except Exception as e:
            QMessageBox.warning(app, "원액기 점검", f"점검을 못 했습니다: {e}"); return
        self.last = S
        note = (f"\n\n기준: 틈 {J.GAP_MIN}~{J.GAP_MAX} mm · 살 {J.MIN_WEB} mm · 모서리 R{J.MIN_CLEAN_R} — 임시 값(회사 실측값 대기)\n값 출처: {src}")
        if getattr(app, "testing", False):
            app.statusBar().showMessage(txt.splitlines()[1] if len(txt.splitlines()) > 1 else txt); return S
        QMessageBox.information(app, "원액기 점검", txt + note)
        return S

    # ── 결과 글 창(시험 땐 상태 줄만) ──
    def _show(self, title, lines):
        txt = "\n".join(lines)
        self.last_text = txt
        if getattr(self.app, "testing", False):
            self.app.statusBar().showMessage(lines[0] if lines else ""); return
        d = QDialog(self.app); d.setWindowTitle(title); d.resize(820, 460)
        v = QVBoxLayout(d); from PySide6.QtWidgets import QPlainTextEdit
        t = QPlainTextEdit(txt); t.setReadOnly(True); v.addWidget(t); d.exec()

    # ── FTA 의미 검사(hutia_fta_check) ──
    def fta_check(self):
        import hutia_fta_check as C
        app = self.app
        res = C.check_doc(app.doc)
        if not res:   # 주석이 아무 데도 없으면 지금 부품에 자동 주석을 달고 검사
            try:
                import hutia_fta as F
                app.push_undo(); F.auto_annotate(app.doc, app.doc["parts"][app.cur_part]); res = C.check_doc(app.doc)
            except Exception as e:
                QMessageBox.information(app, "FTA 의미 검사", f"3D 공차 주석이 없습니다 — 먼저 주석을 다세요.\n({e})"); return
        lines = []
        for nm, iss in res.items():
            lines += C.report(iss, nm) + [""]
        self.last = res
        self._show("FTA 의미 검사", lines)
        return res

    # ── 조립 공차 분석(hutia_tolstack) ──
    def tol_stack(self):
        import hutia_tolstack as T
        app = self.app
        names = {p["name"] for p in app.doc.get("parts", [])}
        try:
            if {"드럼", "스트레이너"} <= names:
                import hutia_fta as F
                st = F.stackup(app.doc)
                res = T.analyze(T.from_fta_stack(st), *T.JUICER_SPEC, name="드럼-스트레이너 반경 틈(지금 문서)")
            else:
                res = T.juicer_example()
        except Exception as e:
            QMessageBox.warning(app, "공차 분석", f"분석을 못 했습니다: {e}"); return
        self.last = res
        self._show("조립 공차 분석", T.report_lines(res) + ["", "공차 · 규격은 가정값입니다(회사 값으로 바꿀 것)."])
        return res

    # ── 3D 웹 보기(hutia_web3d) ──
    def web3d(self, path=None):
        import hutia_web3d as W
        app = self.app
        if path is None:
            base = os.path.splitext(os.path.basename(getattr(app, "path", None) or "휴티아"))[0]
            path, _ = QFileDialog.getSaveFileName(app, "3D 웹 보기", f"{base}_3D.html", "HTML (*.html)")
            if not path: return
        try:
            W.export_web3d(app.doc, path)
        except Exception as e:
            QMessageBox.warning(app, "3D 웹 보기", f"못 만들었습니다: {e}"); return
        app.statusBar().showMessage(f"3D 웹 보기 저장: {path} — 인터넷 없이 브라우저로 엽니다")
        return path

    # ── 용어집 ──
    def glossary(self):
        import hutia_glossary as G
        d = QDialog(self.app); d.setWindowTitle("카티아 ↔ 휴티아 용어 찾기"); d.resize(760, 480)
        v = QVBoxLayout(d)
        q = QLineEdit(); q.setPlaceholderText("Pad · 포켓 · Draft Analysis … (영어 · 한글 · 키)"); v.addWidget(q)
        tb = QTableWidget(0, 5); tb.setHorizontalHeaderLabels(["CATIA V5", "카티아 한글", "휴티아", "작업대", "상태"])
        tb.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); tb.setEditTriggers(QTableWidget.NoEditTriggers); v.addWidget(tb)
        info = QLabel(""); info.setWordWrap(True); v.addWidget(info)

        def fill(text):
            rows = G.find(text) if text.strip() else G.GLOSSARY
            tb.setRowCount(len(rows))
            for r, e in enumerate(rows):
                for c, k in enumerate(("catia_en", "catia_ko", "hutia", "wb", "status")):
                    it = QTableWidgetItem(str(e.get(k, ""))); it.setToolTip(e.get("desc", "")); tb.setItem(r, c, it)
            info.setText(f"{len(rows)}개 — 알아 둘 점: 카티아 Rib = 휴티아 「스윕」, 휴티아 「리브」 = 카티아 Stiffener")
        q.textChanged.connect(fill); fill("")
        d.q, d.table = q, tb
        if getattr(self.app, "testing", False):
            return d
        d.exec()
        return d


def apply_tooltips(app):
    """모든 작업대 단추의 툴팁을 용어집 한 곳(tooltip(키))으로 — 용어집에 없는 키는 그대로 둔다."""
    try:
        import hutia_glossary as G
    except Exception as e:
        print("용어집을 못 읽음:", e); return 0
    n = 0
    for b, k in getattr(app, "tool_btns", []):
        tip = G.tooltip(k) if k else ""
        if tip:
            b.setToolTip(tip); n += 1
    return n


def _add_buttons(app, more):
    pages = {wk: app.tabs.widget(i) for i, wk in enumerate(app.wb_keys)}
    have = {k for _, k in app.tool_btns}
    for wk, key, glyph, meth in BUTTONS:
        page = pages.get(wk)
        if page is None or key in have:
            continue
        hl = page.layout()
        at = next((i for i in range(hl.count()) if hl.itemAt(i).spacerItem() is not None), hl.count())  # 보기 단추 앞(늘이개 앞)
        b = QToolButton(); b.setIcon(app._icon(glyph)); b.setIconSize(QSize(30, 30))
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setAutoRaise(True); b.setMinimumWidth(62); b.setObjectName(key)
        b.clicked.connect(lambda _=False, m=meth: getattr(more, m)())
        hl.insertWidget(at, b); app.tool_btns.append((b, key))


def _hook_retranslate(app):
    """언어를 바꾸면: 시작 메뉴 항목 = 작업대 탭 이름으로, 단추 툴팁은 용어집 그대로 다시."""
    orig = app.retranslate

    def retranslate(*a, **k):
        r = orig(*a, **k)
        sm = app.menus.get("menu_start")
        if sm is not None:
            acts = sm.actions()
            for i in range(min(len(acts), app.tabs.count())):
                acts[i].setText(app.tabs.tabText(i))
        apply_tooltips(app)
        return r
    app.retranslate = retranslate


def install(app):
    """두 번 불러도 한 번만. hutia_catia_shell.install 보다 먼저."""
    if getattr(app, "more_ui", None) is not None:
        return app.more_ui
    import hutia_app as H
    for k, v in TR_MORE.items():
        H.TR.setdefault(k, v)
    wrap_sheetmetal()
    more = More(app); app.more_ui = more
    _add_buttons(app, more)
    try:
        import hutia_catia_shell as CS
        for wk, gs in GROUPS_MORE.items():
            cur = CS.GROUPS.setdefault(wk, [])
            names = {g for g, _ in cur}
            for g, keys in gs:
                if g not in names:
                    cur.append((g, keys))
    except Exception as e:
        print("05 v2 묶음을 못 더함:", e)
    for a in app.menuBar().actions():
        k = MENU_KEYS.get(a.text())
        if k and a.menu() is not None and k not in app.menus:
            app.menus[k] = a.menu()
    m = app.menuBar().addMenu("도움말"); app.menus["menu_help"] = m
    a = m.addAction("카티아 용어 찾기", more.glossary); app.acts["glossary"] = a
    fm = app.menus.get("file") if hasattr(app, "menus") else None
    if fm is not None:
        a3 = fm.addAction("3D 웹 보기(.html)", more.web3d); app.acts["web3d"] = a3
    m2 = app.menuBar().addMenu("원액기"); app.menus["menu_juicer"] = m2
    m2.addAction("원액기 점검", more.juicer_check)
    for b, k in app.tool_btns:   # 앱 전체 retranslate 는 부르지 않는다(다른 모듈이 직접 단 메뉴 제목이 키로 바뀜)
        if k in TR_MORE:
            b.setText(app.t(k))
    more.n_tips = apply_tooltips(app)
    _hook_retranslate(app)
    return more
