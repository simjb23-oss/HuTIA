# 휴티아 도면 창 보강 2(김호철 2026-12-11) — hutia_drafting_ui 끝(hutia_drafting_assoc_ui 뒤)에서 install() 한 줄로 붙는다.
#   오른쪽 도구 막대 [상세도] 다음에 단추 넷(카티아 Drafting 이름):
#     [⌐ 계단 단면(Offset Section View)]  활성 뷰에서 꺾은선 점을 차례로 → 마지막 점을 한 번 더 누르면 끝 → 놓을 자리
#                                       (셋째 점부터는 첫 마디와 나란하거나 직각으로 맞춰 줌)
#     [Ø 지름(Diameter Dimension)] · [R 반지름(Radius Dimension)]  활성 뷰의 원 둘레를 누름(누른 쪽에 글)
#     [∠ 각도(Angle Dimension)]   꼭짓점 → 첫 변 위 점 → 둘째 변 위 점 → 호 놓을 자리
#   치수 고치기 창의 공차 칸에 「H7」 「h8」을 넣으면 끼워맞춤 값이 붙는다(「±0.1」 「+0.1/-0.05」도 됨).
import math

import hutia_drafting as DR
import hutia_drafting_more as DM
import hutia_drafting_plus as DP
import hutia_drafting_ui as DU
import hutia_drafting_more_ui as MU

TOOLS = [("offset_section", "⌐", "계단 단면", "Offset Section View"), ("dim_dia", "Ø", "지름", "Diameter Dimension"),
         ("dim_rad", "R", "반지름", "Radius Dimension"), ("dim_ang", "∠", "각도", "Angle Dimension")]
HINTS = {"offset_section": "활성 뷰에서 꺾은선 점을 차례로 누르고, 마지막 점을 한 번 더 누른 뒤 놓을 자리를 누르세요",
         "dim_dia": "활성 뷰의 원 둘레를 누르세요(누른 쪽에 글이 놓입니다)",
         "dim_rad": "활성 뷰의 원 · 호 둘레를 누르세요(누른 쪽에 글이 놓입니다)",
         "dim_ang": "꼭짓점 → 첫 변 위 점 → 둘째 변 위 점 → 호 놓을 자리를 누르세요"}
CLOSE_MM = 3.0


def _install_buttons(win):
    anchor = win.tool_btns.get("detail") or win.tool_btns["auxiliary"]
    lay = anchor.parentWidget().layout()
    at = lay.indexOf(anchor) + 1
    for key, icon, ko, en in TOOLS:
        b = DU._btn(f"{icon} {ko}({en})", True); b.setToolTip(f"{en} — {HINTS[key]}")
        b.clicked.connect(lambda _=False, k=key: win.set_tool(k)); lay.insertWidget(at, b); at += 1
        win.tool_btns[key] = b


def _snap(pk, p):
    """셋째 점부터: 앞 점에서 첫 마디와 나란하게 또는 직각으로."""
    if len(pk) < 2:
        return p
    t = DP._unit2(pk[1][0] - pk[0][0], pk[1][1] - pk[0][1]); n = (-t[1], t[0]); q = pk[-1]
    d = (p[0] - q[0], p[1] - q[1])
    a, b = d[0] * t[0] + d[1] * t[1], d[0] * n[0] + d[1] * n[1]
    return (q[0] + t[0] * a, q[1] + t[1] * a) if abs(a) >= abs(b) else (q[0] + n[0] * b, q[1] + n[1] * b)


def tool_click(win, x, y):
    t = win.tool; dw = win.dw
    if t not in HINTS:
        return False
    vid = dw.get("active_view")
    if not vid:
        win.say("먼저 뷰를 두 번 눌러 활성 뷰로 하세요"); return True
    par = DR.view(dw, vid)
    if t == "offset_section":
        if getattr(win, "_os_path", None):      # 꺾은선 끝남 → 놓을 자리
            pts = win._os_path; win._os_path = None; win.picks = []
            v = win._do(DP.add_offset_section, dw, win.doc, pts, (x, y))
            if v:
                win.say(f"{v['id']} 를 만들었습니다(자르는 마디 {DR.geometry(dw, win.doc, v).get('cuts', 0)}개)"); win.set_tool("select")
            return True
        if win.picks and math.dist(win.picks[-1], (x, y)) < CLOSE_MM:
            if len(win.picks) < 3:
                win.say("계단 단면은 점이 셋 이상이어야 합니다"); return True
            win._os_path = [DR.paper_to_view(dw, win.doc, par, *p) for p in win.picks]
            win.say("계단 단면을 놓을 자리를 누르세요"); return True
        win.picks.append(_snap(win.picks, (x, y)) if len(win.picks) >= 2 else (x, y))
        win.say(f"점 {len(win.picks)}개 — 마지막 점을 한 번 더 누르면 끝"); win.paper.update()
        return True
    if t in ("dim_dia", "dim_rad"):
        pc = DP.pick_circle(dw, win.doc, vid, x, y)
        if pc is None:
            win.say("누른 자리 가까이 원이 없습니다(이 뷰에서 동그랗게 보이는 원 둘레를 누르세요)"); return True
        c, rp, _ = pc
        u = DP._unit2(x - c[0], y - c[1]) if math.dist(c, (x, y)) > 1e-6 else (0.7071, 0.7071)
        fn = DP.add_diameter if t == "dim_dia" else DP.add_radius
        r = win._do(fn, dw, win.doc, c, (c[0] + u[0] * rp, c[1] + u[1] * rp), vid)
    else:
        win.picks.append((x, y))
        if len(win.picks) < 4:
            win.say(["", "첫 변 위 점을 누르세요", "둘째 변 위 점을 누르세요", "호 놓을 자리를 누르세요"][len(win.picks)]); win.paper.update()
            return True
        c, p, q, at = win.picks; win.picks = []
        r = win._do(DP.add_angle, dw, win.doc, c, p, q, math.dist(c, at), vid)
    if r:
        win.sel_item = r["id"]; win.say(f"{r['id']} 를 그렸습니다 · {DM.dim_label(r)}")
    return True


def install():
    W = DU.DraftingWindow
    if getattr(W, "_plus_installed", False):
        return
    W._plus_installed = True
    DU.HINTS.update(HINTS)

    o_init = W.__init__

    def __init__(self, *a, **k):
        self._os_path = None
        o_init(self, *a, **k)
        _install_buttons(self)
    W.__init__ = __init__

    o_click = W.paper_click

    def paper_click(self, x, y):
        if not tool_click(self, x, y):
            o_click(self, x, y)
        self.paper.update()
    W.paper_click = paper_click

    o_tool = W.set_tool

    def set_tool(self, key):
        self._os_path = None
        o_tool(self, key)
    W.set_tool = set_tool

    # 치수 고치기 창: 지름 · 반지름 · 각도는 글 · 공차만(종류 칸이 직선으로 바꾸지 않게)
    E = MU.EditDialog
    o_einit = E.__init__

    def e_init(self, win, gid):
        it = DM.item(win.dw, gid)
        if it.get("kind") == "dim" and it.get("dkind") in DP.DIM_KINDS:
            self.FIELDS = dict(E.FIELDS, dim=["text", "tol"])
        self.LABELS = dict(E.LABELS, tol="공차(예: ±0.1 · +0.1/-0.05 · H7 · h8)")
        o_einit(self, win, gid)
    E.__init__ = e_init
