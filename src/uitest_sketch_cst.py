# 면 위 포켓 · 스케치 구속 화면 시험(주철민 2026-12-10) — 앱을 처음부터 띄워 마우스로.
#   A) 윗면 · 밑면 · 면 위 스케치 → [포켓] → 확인만 눌러도 안쪽으로 파임
#   B) 새 스케치(XY) → 선 4개로 사각형 → 고정 · 수평 · 수직 · 치수 2개 → 초록 → 치수 글자 두 번 눌러 고침 → 부딪힘 목록 · 지우기 · 끄기 · Ctrl+Z → 나가기 → 돌출
# 쓰기: python -X utf8 uitest_sketch_cst.py [그림 폴더]
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QPushButton, QToolButton, QInputDialog
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt, QTimer
import cadquery as cq
import hutia_app as H
import hutia_model as M
import hutia_partdesign_ui as PDU
import hutia_sketch_cst_ui as CST

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out", "sketch_cst")
os.makedirs(OUT, exist_ok=True)
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []

def _tool_btn(w, key):
    """새 배치(카티아식 겉옷)면 오른쪽 세로 단추줄의 그 단추, 옛 화면이면 지금 탭의 단추(김호철 2026-12-11)."""
    from PySide6.QtWidgets import QToolButton
    sh = getattr(w, "catia_shell", None)
    if sh is not None and sh.on:
        b = w.findChild(QToolButton, "cat_" + key)
        if b is not None:
            return b
    return next(b for b, k in w.tool_btns if k == key and (b.isVisible() or w.tabs.currentWidget().isAncestorOf(b)))

def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)

w = H.Hutia(); w.resize(1440, 900); w.show(); w.testing = True; QTest.qWait(400)
bench = w.pd_bench
check("앱이 처음 뜰 때 작업대 · 구속 화면이 붙음", bench is not None and getattr(w, "_cst_attached", False))
w.tabs.setCurrentIndex(w.wb_keys.index("wb_part")); QTest.qWait(100)

def solid():
    return w.built[0][0].val()

def inside(x, y, z):
    return solid().isInside(cq.Vector(x, y, z))

def pocket_ok_only():
    bench.buttons["pocket"].click(); QTest.qWait(200); d = bench.dialog
    QTest.qWait(PDU.PREVIEW_MS + 250); app.processEvents()
    msg = d.status.text(); d.buttons.button(QDialogButtonBox.Ok).click(); QTest.qWait(300)
    return d, msg

# ───── A) 면 위 포켓 ─────
w.file_new(); w.add_feature("pad", profile="rect"); QTest.qWait(200)   # 50×30×20, 가운데 (0,0), z 0~20
v0 = solid().Volume(); fs = solid().Faces()
top = max(range(len(fs)), key=lambda i: fs[i].Center().z); bot = min(range(len(fs)), key=lambda i: fs[i].Center().z)

w.sel_feature = None; w.sel_items = [(0, "face", top)]
d, msg = pocket_ok_only()
check("윗면 고름 → 포켓 확인만 → 부피 줄어듦", solid().Volume() < v0 - 100, f"{v0:,.0f} → {solid().Volume():,.0f} {msg}")
check("윗면에서 아래로 파임(z19 빔 · z10 살)", not inside(0, 0, 19) and inside(0, 0, 10))
bench.buttons["pocket"].click(); QTest.qWait(200); d = bench.dialog
QTest.keyClicks(d.widgets["depth"][0], "\b8"); QTest.qWait(PDU.PREVIEW_MS + 250)   # 깊이를 손으로 8 → 시작 높이가 따라감
check("깊이를 바꾸면 시작 높이가 윗면에 맞춰 따라감", d.widgets["z"][0].text() in ("12", "12.0"), d.widgets["z"][0].text())
d.reject(); QTest.qWait(200)
w.undo(); QTest.qWait(200)

w.sel_feature = None; w.sel_items = [(0, "face", bot)]
d, msg = pocket_ok_only()
check("밑면 고름 → 포켓 → 밑에서 위로 파임(z1 빔 · z19 살)", solid().Volume() < v0 - 100 and not inside(0, 0, 1) and inside(0, 0, 19),
      f"{v0:,.0f} → {solid().Volume():,.0f}")
w.undo(); QTest.qWait(200)

part = w.doc["parts"][0]
skf = M.new_feature(part, "sketch", plane={"face": M.face_ref(w.built[0][0], top)},
                    sk={"pts": [[0, 0]], "lines": [], "circles": [[0, 6.0]], "arcs": [], "cons": [], "fixed": [0]})
w.rebuild_all(); w.sel_feature = (0, skf["id"]); w.sel_items = []
d, msg = pocket_ok_only(); fp = part["features"][-1]
check("윗면 위 스케치 고름 → 포켓 확인만 → 안쪽으로 파임", fp["params"]["sketch"] == skf["id"] and fp["params"]["reverse"] == 1.0
      and not w.built[0][1] and solid().Volume() < v0 - 100, f"{v0:,.0f} → {solid().Volume():,.0f} {msg}")
w.save_window_shot(os.path.join(OUT, "01_pocket_on_face.png"))

# ───── B) 스케치 구속 화면 ─────
w.file_new(); w.tabs.setCurrentIndex(w.wb_keys.index("wb_part")); QTest.qWait(200)
res = {}

def btn(e, start):
    return next(b for b in e.findChildren(QToolButton) if b.text().startswith(start))

def answer(text, after=150):
    def go():
        dlg = QApplication.activeModalWidget()
        if isinstance(dlg, QInputDialog):
            dlg.setTextValue(text); dlg.accept()
    QTimer.singleShot(after, go)

def in_sketch():
    e = w._sketch_editor; cv = e.canvas; QTest.qWait(300)
    res["cls"] = type(e).__name__
    e.auto_btn.setChecked(False); e.grid_btn.setChecked(False)   # 이 시험은 기운 선을 그대로 그린다(자동 구속 · 격자 끔)
    def at(x, y):
        return cv.to_s(x, y).toPoint()
    def clk(x, y, mod=Qt.NoModifier):
        p = at(x, y); QTest.mouseMove(cv, p); QTest.mouseClick(cv, Qt.LeftButton, mod, p); QTest.qWait(80)
    # 1) 선 도구로 살짝 기운 사각형(자동 수평 · 수직이 안 붙게)
    btn(e, "╱").click() if any(b.text().startswith("╱") for b in e.findChildren(QToolButton)) else \
        [b for b in e.tool_btns.buttons() if b.property("tool") == "line"][0].click()
    for x, y in ((0, 0), (40, 4), (42, 30), (-3, 27), (0, 0)):
        clk(x, y)
    [b for b in e.tool_btns.buttons() if b.property("tool") == "select"][0].click(); QTest.qWait(100)
    sk = e.sk
    res["drawn"] = (len(sk.lines), len(sk.cons))
    P = [tuple(p) for p in sk.pts]
    mid = lambda li: ((P[sk.lines[li][0]][0] + P[sk.lines[li][1]][0]) / 2, (P[sk.lines[li][0]][1] + P[sk.lines[li][1]][1]) / 2)
    res["white0"] = e.dof_lbl.text()
    # 2) 고정(P0) · 수평(L0 L2) · 수직(L1 L3)
    clk(*P[0]); btn(e, "⚓").click(); QTest.qWait(100)
    clk(*mid(0)); clk(*mid(2), Qt.ShiftModifier); btn(e, "―").click(); QTest.qWait(100)
    P = [tuple(p) for p in e.sk.pts]
    clk(*mid(1)); clk(*mid(3), Qt.ShiftModifier); btn(e, "|").click(); QTest.qWait(100)
    # 3) 치수 2개: L0 = 40, L1 = 30
    P = [tuple(p) for p in e.sk.pts]
    clk(*mid(0)); answer("40"); btn(e, "⊡").click(); QTest.qWait(250)
    P = [tuple(p) for p in e.sk.pts]
    clk(*mid(1)); answer("30"); btn(e, "⊡").click(); QTest.qWait(250)
    e.select(None); QTest.qWait(100)
    res["green"] = (e.dof_now, e.dof_lbl.text(), e.canvas.entity_color("l", 0).name())
    e.grab().save(os.path.join(OUT, "02_green.png"))
    # 4) 치수 글자(40) 두 번 누르기 → 60 Enter → 모양이 따라감
    i_len = next(i for i, c in enumerate(e.sk.cons) if c[0] == "length" and c[1] == 0)
    r = dict(e.dim_rects())[i_len]
    QTest.mouseDClick(cv, Qt.LeftButton, Qt.NoModifier, r.center().toPoint()); QTest.qWait(150)
    res["inline"] = e.inline is not None
    if e.inline is not None:
        e.inline.selectAll(); QTest.keyClicks(e.inline, "60"); QTest.keyClick(e.inline, Qt.Key_Return); QTest.qWait(150)
    a, b = e.sk.lines[0]; import math
    res["len60"] = (math.dist(e.sk.pts[a], e.sk.pts[b]), e.dof_now)
    e.grab().save(os.path.join(OUT, "03_edit_60.png"))
    # 5) 끄기 → 덜 묶임(흰색) → Ctrl+Z → 다시 초록
    e.toggle_constraint(on=[i_len]); QTest.qWait(100)
    res["off"] = (e.dof_now, len(e.off), e.canvas.entity_color("l", 0).name(), any("⏸" in e.cons_list.item(k).text() for k in range(e.cons_list.count())))
    QTest.keyClick(e, Qt.Key_Z, Qt.ControlModifier); QTest.qWait(100)
    res["undo_off"] = (e.dof_now, len(e.off))
    # 6) 부딪힘: 길이 60 을 끄고, 두 점 거리 50 을 넣고, 다시 켜기 → 빨강 + 목록
    i_len = next(i for i, c in enumerate(e.sk.cons) if c[0] == "length" and c[1] == 0)
    e.toggle_constraint(on=[i_len]); QTest.qWait(100)
    a, b = e.sk.lines[0]; e.sel = [("p", a), ("p", b)]; answer("50"); btn(e, "⊡").click(); QTest.qWait(250)
    e.toggle_constraint(off=[0]); QTest.qWait(150)
    labels = [e.conf_list.item(k).text() for k in range(e.conf_list.count())]
    res["conflict"] = (e.conflicts(), labels, e.conf_head.text(), e.canvas.entity_color("l", 0).name())
    e.grab().save(os.path.join(OUT, "04_conflict.png"))
    # 7) 목록에서 「거리」를 눌러 고르고 지우기 → 초록 / Ctrl+Z → 다시 빨강 / 또 지우기
    def del_distance():
        it = next(e.conf_list.item(k) for k in range(e.conf_list.count()) if "거리" in e.conf_list.item(k).text())
        e.conf_list.itemClicked.emit(it); QTest.qWait(50)
        next(b for b in e.findChildren(QToolButton) if b.text() == "고른 구속 지우기").click(); QTest.qWait(150)
    del_distance()
    res["deleted"] = (e.conflicts(), e.dof_now, [c[0] for c in e.sk.cons].count("distance"))
    QTest.keyClick(e, Qt.Key_Z, Qt.ControlModifier); QTest.qWait(150)
    res["undo_del"] = bool(e.conflicts())
    del_distance()
    a, b = e.sk.lines[0]
    res["final"] = (e.dof_now, round(math.dist(e.sk.pts[a], e.sk.pts[b]), 6), e.conflicts())
    e.grab().save(os.path.join(OUT, "05_fixed.png"))
    e.exit_btn.click()

w.sel_items = []
_tool_btn(w, "sketch_new").click(); QTest.qWait(200)
QTimer.singleShot(300, in_sketch)
w.findChild(QPushButton, "plane_XY").click(); QTest.qWait(300)
print(res, flush=True)
check("새 스케치는 구속 화면(CstSketchEditor)", res.get("cls") == "CstSketchEditor", str(res.get("cls")))
check("선 4개 · 자동 구속 없음 · 덜 묶임(흰)", res.get("drawn", (0, 9))[0] == 4 and "덜 구속" in res.get("white0", ""), str(res.get("drawn")) + res.get("white0", ""))
g = res.get("green", (None, "", ""))
check("고정 · 수평 2 · 수직 2 · 치수 2 → 완전 구속(초록)", g[0] == 0 and "완전 구속" in g[1] and g[2] == "#3fe040", str(g))
check("치수 글자 두 번 누르기 → 입력 칸", res.get("inline"))
check("40 → 60 Enter → 선 길이 60 · 그대로 초록", abs(res.get("len60", (0, 1))[0] - 60) < 1e-4 and res["len60"][1] == 0, str(res.get("len60")))
o = res.get("off", (0, 0, "", False))
check("구속 끄기 → 덜 묶임(흰) · 목록에 ⏸", o[0] == 1 and o[1] == 1 and o[2] == "#ffffff" and o[3], str(o))
check("Ctrl+Z → 다시 켜짐", res.get("undo_off") == (0, 0), str(res.get("undo_off")))
cf = res.get("conflict", ([], [], "", ""))
check("다시 켜서 부딪힘 → 빨강 · 목록에 길이 · 거리", len(cf[0]) >= 2 and any("길이" in t for t in cf[1]) and any("거리" in t for t in cf[1])
      and "부딪히는" in cf[2] and cf[3] == "#ff2a2a", str(cf))
check("목록에서 거리 골라 지우기 → 부딪힘 없음 · 초록", res.get("deleted", ([1], 1, 1)) == ([], 0, 0), str(res.get("deleted")))
check("Ctrl+Z → 부딪힘 다시", res.get("undo_del"))
check("다시 지우기 → 길이 60 · 초록", res.get("final", (1, 0, [1]))[:2] == (0, 60.0) and not res["final"][2], str(res.get("final")))

skf = next(f for f in reversed(w.doc["parts"][0]["features"]) if f["type"] == "sketch")
check("나가기 → 스케치 저장(구속 6개 + 고정)", len(skf["params"]["sk"]["cons"]) == 6 and skf["params"]["sk"]["fixed"], str(len(skf["params"]["sk"]["cons"])))
_tool_btn(w, "pad_sk").click(); QTest.qWait(400)
v = solid().Volume() if w.built and w.built[0][0] is not None else 0
bb = solid().BoundingBox() if v else None
check("돌출 → 60 × 30 상자", v and abs(bb.xlen - 60) < 1e-3 and abs(bb.ylen - 30) < 1e-3 and not w.built[0][1], f"{v:,.0f} {bb.xlen if bb else ''}×{bb.ylen if bb else ''}")
w.view_iso(); QTest.qWait(200)
w.save_window_shot(os.path.join(OUT, "06_pad.png"))

print(f"{sum(ok)}/{len(ok)}", "ALL PASS" if all(ok) else "FAIL", flush=True)
w.close()
sys.exit(0 if all(ok) else 1)
