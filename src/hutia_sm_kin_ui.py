# 판금 3차 · 평면 조인트 화면(김일 2026-12-11) — 새 파일 하나 + hutia_app 에 install 한 줄(hutia_more_ui.install 바로 뒤, 겉옷보다 먼저).
#   판금 탭 단추 4개: 말린 벽 · 호퍼(새 판금 부품) · 플랜지 컷아웃 · 브리지(고른 판금 부품에 더함) — 계산은 hutia_sheetmetal_roll
#   조립 탭 기구학 묶음: 조인트 종류에 「평면」(고른 면이 평면이면 그 법선, 아니면 Z) + 「평면 구동 칸」(각 · u · v) — 계산은 hutia_kin_planar
import math

from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import QToolButton, QInputDialog, QComboBox

import hutia_sheetmetal_roll as R
import hutia_kin_planar as P

TR_ROLL = {
    "sm_rolled": ("말린 벽", "Rolled Wall", "卷边壁"), "sm_hopper": ("호퍼", "Hopper", "料斗"),
    "sm_fcut": ("플랜지 컷아웃", "Flange Cutout", "法兰切口"), "sm_bridge": ("브리지", "Bridge", "桥形"),
}
BUTTONS = [("wb_sheet", "sm_rolled", "◎", "sm_rolled"), ("wb_sheet", "sm_hopper", "⏷", "sm_hopper"),
           ("wb_sheet", "sm_fcut", "⊓", "sm_fcut"), ("wb_sheet", "sm_bridge", "⌒", "sm_bridge")]
GROUPS = {"wb_sheet": [("말기 · 호퍼", ["sm_rolled", "sm_hopper"]), ("보강 2", ["sm_fcut", "sm_bridge"])]}
TIPS = {
    "sm_rolled": "말린 벽 — ① 이 단추 ② 안쪽 반지름(아래 · 위) · 높이 · 이음 틈: 원통 · 원뿔 판, 펼치면 사각 · 부채꼴",
    "sm_hopper": "호퍼 — ① 이 단추 ② 아래 · 위 안쪽 가로 · 세로 · 높이 · 위 어긋남: 사각 깔때기, 모서리 4곳 굽힘, 앞면 가운데 이음",
    "sm_fcut": "플랜지 컷아웃 — ① 판금 부품 고르기 ② 이 단추 ③ 플랜지 · 자리 · 폭 · 높이: 굽힘을 가로질러 벽을 따 냄(펼친 판도 같이)",
    "sm_bridge": "브리지 — ① 판금 부품 고르기 ② 이 단추 ③ 자리 · 길이 · 폭 · 높이: 두 변을 째고 가운데 띠를 들어 올림(펼친 판엔 째는 선)",
}


class Roll:
    def __init__(self, app):
        self.app = app

    def _num(self, title, label, v, lo=-1e4, hi=1e4, dec=2):
        if getattr(self.app, "testing", False) and getattr(self, "answers", None):
            return self.answers.pop(0), True
        return QInputDialog.getDouble(self.app, title, label, v, lo, hi, dec)

    def _item(self, title, label, items):
        if getattr(self.app, "testing", False) and getattr(self, "answers", None):
            return self.answers.pop(0), True
        return QInputDialog.getItem(self.app, title, label, items, 0, False)

    def _new_part(self, name, sm, msg):
        import hutia_model as M
        a = self.app
        a.push_undo()
        p = M.new_part(f"{name}.{sum(1 for q in a.doc['parts'] if q.get('sheet')) + 1}"); p["sheet"] = sm
        if len(a.doc["parts"]) == 1 and not a.doc["parts"][0]["features"] and not a.doc["parts"][0].get("sheet"):
            a.doc["parts"] = [p]
        else:
            a.doc["parts"].append(p)
        a.cur_part = a.doc["parts"].index(p); a.rebuild_all(reset=True)
        err = (a.built[a.cur_part][1] or {}).get("sheet") if a.built else None
        a.statusBar().showMessage(f"못 만듦 — {err}" if err else msg)
        return p

    def _apply(self, key, rec, msg):
        a = self.app; sm = a._sheet()
        if sm is None:
            return False
        if sm.get("kind") in R.KINDS:
            a.statusBar().showMessage("말린 벽 · 호퍼에는 넣을 수 없습니다 — 바닥판 판금 부품을 고르세요"); return False
        a.push_undo(); sm.setdefault(key, []).append(rec); a.rebuild_all()
        err = (a.built[a.cur_part][1] or {}).get("sheet") if a.built else None
        if err:
            sm[key].pop(); a.rebuild_all(); a.statusBar().showMessage(f"못 넣음 — {err}"); return False
        a.statusBar().showMessage(msg); return True

    # ── 새 부품 ──
    def sm_rolled(self):
        t = TR_ROLL["sm_rolled"][0]
        r0, ok = self._num(t, "아래 안쪽 반지름(mm)", 40, 0.1)
        if ok: r1, ok = self._num(t, "위 안쪽 반지름(mm, 같으면 원통)", r0, 0.1)
        if ok: h, ok = self._num(t, "높이(mm)", 80, 0.1)
        if ok: th, ok = self._num(t, "두께(mm)", 1.0, 0.1, 20)
        if ok: gap, ok = self._num(t, "이음 틈(mm)", 0.5, 0, 1000)
        if not ok: return None
        sm = R.new_rolled(r0, h, r1=r1, t=th, gap=gap)
        return self._new_part("말린 벽", sm, f"말린 벽을 만들었습니다 — 펼친 크기 {' × '.join(f'{v:.1f}' for v in R.S.flat_size(sm))} mm")

    def sm_hopper(self):
        t = TR_ROLL["sm_hopper"][0]
        vals = []
        for lab, v in (("아래 안쪽 가로(mm)", 60), ("아래 안쪽 세로(mm)", 40), ("위 안쪽 가로(mm)", 120), ("위 안쪽 세로(mm)", 80),
                       ("높이(mm)", 70), ("위 중심 X 어긋남(mm)", 0), ("위 중심 Y 어긋남(mm)", 0), ("두께(mm)", 1.0), ("굽힘 반지름(mm)", 1.0)):
            x, ok = self._num(t, lab, v)
            if not ok: return None
            vals.append(x)
        w0, d0, w1, d1, h, dx, dy, th, r = vals
        sm = R.new_hopper(w0, d0, w1, d1, h, dx, dy, t=th, r=r)
        return self._new_part("호퍼", sm, f"호퍼를 만들었습니다 — 펼친 크기 {' × '.join(f'{v:.1f}' for v in R.S.flat_size(sm))} mm")

    # ── 더하기 ──
    def sm_fcut(self):
        a = self.app; sm = a._sheet()
        if sm is None: return False
        t = TR_ROLL["sm_fcut"][0]; n = len(sm.get("flanges", []))
        if not n:
            a.statusBar().showMessage("플랜지가 없습니다 — [플랜지]로 먼저 변을 접으세요"); return False
        it, ok = self._item(t, "플랜지", [f"플랜지 {i}" for i in range(n)])
        if not ok: return False
        c = {"flange": int(str(it).split()[-1])}
        c["a"], ok = self._num(t, "변 방향 시작 거리(mm, 들임 뺀 시작점부터)", 20, 0)
        if ok: c["w"], ok = self._num(t, "폭(mm)", 10, 0.1)
        if ok: v, ok = self._num(t, "벽 위로 높이(mm, 0 = 벽 끝까지 홈)", 0, 0)
        if ok: c["d0"], ok = self._num(t, "바닥판 쪽으로 더 판 깊이(mm)", 0, 0)
        if not ok: return False
        if v > 0: c["v"] = v
        return self._apply("flange_cutouts", c, f"플랜지 컷아웃을 넣었습니다(플랜지 {c['flange']})")

    def sm_bridge(self):
        t = TR_ROLL["sm_bridge"][0]; b = {}
        for k, lab, v in (("x", "중심 X(mm)", 0), ("y", "중심 Y(mm)", 0), ("L", "위 평평한 길이(mm)", 20), ("w", "폭(mm)", 8),
                          ("height", "높이(mm)", 2), ("angle", "방향(°)", 0)):
            b[k], ok = self._num(t, lab, v)
            if not ok: return False
        return self._apply("bridges", b, "브리지를 넣었습니다")


# ───────── 기구학: 평면 조인트 ─────────
def _plane_normal(app, pi, face):
    import hutia_model as M
    try:
        f = app.built[pi][0].val().Faces()[face]
        if f.geomType() != "PLANE":
            return None
        c = f.Center(); n = f.normalAt(c); pl = app.doc["parts"][pi]["placement"]
        return M.to_world(pl, (c.x, c.y, c.z)), M.mat_vec(M.rot_matrix(pl), (n.x, n.y, n.z))
    except Exception:
        return None


def install_kin(kt):
    """기구학 묶음(KinTools)에 「평면」 종류 · 평면 구동 칸."""
    if getattr(kt, "_planar_ui", False):
        return
    P.install()
    if kt.type.findData(P.PLANAR) < 0:
        kt.type.addItem(P.K.TYPES[P.PLANAR], P.PLANAR)
    o_add = kt.add

    def add(type=None, base=None, move=None, o=None, d=None, j1=None, j2=None, value=None):
        t = type or kt.type.currentData()
        if t == P.PLANAR and o is None and move is None:
            a = kt.app
            faces = [(pi, idx) for pi, kind, idx in a.sel_items if kind == "face"]
            got = _plane_normal(a, *faces[-1]) if faces else None
            if got is not None:
                o, d = got
            else:
                o, d = (0.0, 0.0, 0.0), (0.0, 0.0, 1.0)
        j = o_add(t, base, move, o, d, j1, j2, value)
        if j is not None and j["type"] == P.PLANAR:
            _, u, _ = P._basis(j); j["u"] = [float(c) for c in u]; j.setdefault("drive", int(kt.pdrive.currentIndex()))
            kt.fill(); kt._say("조인트 추가: " + P.K.describe(j) + " — 「평면 구동 칸」에서 각 · u · v 중 구동할 값을 고르세요")
        return j
    kt.add = add
    cb = QComboBox(); cb.setObjectName("kin_planar_drive")
    for s in ("평면 구동: 각(°)", "평면 구동: u(mm)", "평면 구동: v(mm)"):
        cb.addItem(s)
    cb.setToolTip("평면 조인트 구동 칸 — ① 목록에서 평면 조인트 고르기 ② 여기서 각 · u · v ③ [구동]")

    def pick(i):
        for jid in kt._sel_joints():
            j = P.K.joint(kt.app.doc, jid)
            if j is not None and j["type"] == P.PLANAR:
                j["drive"] = int(i)
        kt.fill()
    cb.currentIndexChanged.connect(pick)
    kt.box.layout().addWidget(cb, 5, 0, 1, 2)
    kt.pdrive = cb
    kt._planar_ui = True


def _add_buttons(app, roll):
    pages = {wk: app.tabs.widget(i) for i, wk in enumerate(app.wb_keys)}
    have = {k for _, k in app.tool_btns}
    for wk, key, glyph, meth in BUTTONS:
        page = pages.get(wk)
        if page is None or key in have:
            continue
        hl = page.layout()
        at = next((i for i in range(hl.count()) if hl.itemAt(i).spacerItem() is not None), hl.count())
        b = QToolButton(); b.setIcon(app._icon(glyph)); b.setIconSize(QSize(30, 30))
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setAutoRaise(True); b.setMinimumWidth(62); b.setObjectName(key)
        b.setText(TR_ROLL[key][0]); b.setToolTip(TIPS[key])
        b.clicked.connect(lambda _=False, m=meth: getattr(roll, m)())
        hl.insertWidget(at, b); app.tool_btns.append((b, key))


def install(app):
    """두 번 불러도 한 번만. hutia_catia_shell.install 보다 먼저(묶음)."""
    if getattr(app, "roll_ui", None) is not None:
        return app.roll_ui
    import hutia_app as H
    for k, v in TR_ROLL.items():
        H.TR.setdefault(k, v)
    R.install(); P.install()
    roll = Roll(app); app.roll_ui = roll
    _add_buttons(app, roll)
    try:
        import hutia_catia_shell as CS
        for wk, gs in GROUPS.items():
            cur = CS.GROUPS.setdefault(wk, [])
            names = {g for g, _ in cur}
            for g, keys in gs:
                if g not in names:
                    cur.append((g, keys))
    except Exception as e:
        print("판금 3차 묶음을 못 더함:", e)
    kt = getattr(getattr(app, "asm_panel", None), "kin", None)
    if kt is not None:
        install_kin(kt)
    return roll
