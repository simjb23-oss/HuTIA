# 스케치 빠르게 그리기 시험(주철민 2026-12-10) — 앱을 처음부터 띄워 마우스로.
#   1) 한국어 화면: 위 글 · 단추가 한글만 → 사각형(원점에서) → 수평 2 · 수직 2 · 이음 4 · 원점 일치가 저절로 → 치수 2개만 → 초록 → 나가기 → 돌출
#   2) 영어 화면: 글이 영어만 → 선 그리다 「45」 Enter → 길이 45 · 수평 → 수직 자동 → Shift 로 자동 끔 → 가운데 스냅 · 가운데 구속 → 원 + 접선 자동(표시 먼저)
# 쓰기: python -X utf8 uitest_sketch_draw.py [그림 폴더]
import sys, os, re, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QPushButton, QToolButton, QInputDialog, QLabel
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt, QTimer
import hutia_app as H

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out", "sketch_draw")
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
w.tabs.setCurrentIndex(w.wb_keys.index("wb_part")); QTest.qWait(100)
res = {}
HANGUL = re.compile(r"[가-힣]")

def answer(text, after=150):
    def go():
        dlg = QApplication.activeModalWidget()
        if isinstance(dlg, QInputDialog):
            dlg.setTextValue(text); dlg.accept()
    QTimer.singleShot(after, go)

def tool(e, key):
    [b for b in e.tool_btns.buttons() if b.property("tool") == key][0].click(); QTest.qWait(60)

def move(cv, x, y, mod=Qt.NoModifier):
    p = cv.to_s(x, y).toPoint()
    if mod == Qt.NoModifier:   # Shift 등을 함께 보낼 땐 진짜 커서를 옮기지 않는다 — 늦게 온 「Shift 없는」 움직임이 상태를 덮어 가끔 15/16(김호철 2026-12-11)
        QTest.mouseMove(cv, p)
    from PySide6.QtGui import QMouseEvent   # QTest.mouseMove 는 단추 없이 움직일 때 그림판에 안 닿아 움직임을 직접 보낸다(Shift 포함)
    from PySide6.QtCore import QEvent, QPointF
    ev = QMouseEvent(QEvent.MouseMove, QPointF(p), cv.mapToGlobal(QPointF(p)), Qt.NoButton, Qt.NoButton, mod)
    QApplication.sendEvent(cv, ev); QTest.qWait(40)
    return p

def clk(cv, x, y, mod=Qt.NoModifier):
    p = move(cv, x, y, mod); QTest.mouseClick(cv, Qt.LeftButton, mod, p); QTest.qWait(80)

def texts(e):
    bt = [b.text() for b in e.findChildren(QToolButton) if b.text()]
    lb = [l.text() for l in e.findChildren(QLabel) if l.text() and l is not e.msg and l is not e.coord]
    return bt, lb

def kinds(e):
    return [c[0] for c in e.sk.cons]

def open_new_sketch(fn):
    w.sel_items = []; w.sel_feature = None
    _tool_btn(w, "sketch_new").click(); QTest.qWait(200)
    QTimer.singleShot(300, fn)
    w.findChild(QPushButton, "plane_XY").click(); QTest.qWait(300)

# ───── 1) 한국어: 사각형 → 자동 구속 → 치수 2개 → 초록 → 돌출 ─────
def sketch_ko():
    e = w._sketch_editor; cv = e.canvas; QTest.qWait(300)
    bt, lb = texts(e)
    eng = [t for t in bt + lb if re.search(r"[A-Za-z]{2,}", t.replace("Ctrl+Z", "").replace("Del", "").replace("XY", ""))]
    res["ko_text"] = (e.windowTitle(), eng)
    tool(e, "rect")
    move(cv, 0.6, -0.4); res["snap_origin"] = e.snap_info[0] if e.snap_info else None
    clk(cv, 0, 0); clk(cv, 40, 30)
    tool(e, "select")
    ks = kinds(e)
    res["auto"] = (ks.count("horizontal"), ks.count("vertical"), e.joins(), sorted(e.sk.fixed), e.dof_now, list(getattr(e, "last_auto", [])), e.join_lbl.text())
    res["ko_list"] = [e.cons_list.item(k).text() for k in range(e.cons_list.count())]
    e.grab().save(os.path.join(OUT, "01_rect_auto.png"))
    sk = e.sk
    def mid(li):
        a, b = sk.lines[li]; return ((sk.pts[a][0] + sk.pts[b][0]) / 2, (sk.pts[a][1] + sk.pts[b][1]) / 2)
    dim = next(b for b in e.findChildren(QToolButton) if b.text().startswith("⊡"))
    clk(cv, *mid(0)); answer("60"); dim.click(); QTest.qWait(250)
    clk(cv, *mid(1)); answer("35"); dim.click(); QTest.qWait(250)
    e.select(None)
    res["green"] = (e.dof_now, e.dof_lbl.text(), e.canvas.entity_color("l", 0).name())
    e.grab().save(os.path.join(OUT, "02_rect_green.png"))
    e.exit_btn.click()

open_new_sketch(sketch_ko)
print(res, flush=True)
t, eng = res.get("ko_text", ("", ["?"]))
check("한국어 화면: 제목 「스케처 — XY 평면」 · 위 글과 단추에 영어 없음", t == "스케처 — XY 평면" and not eng, f"{t} {eng[:6]}")
check("원점 가까이 가면 「원점」 스냅 표시", res.get("snap_origin") == "origin", str(res.get("snap_origin")))
a = res.get("auto", (0, 0, 0, [], None, [], ""))
check("마우스 사각형 → 수평 2 · 수직 2 · 이음(끝점 일치) 4 · 원점 일치 저절로", a[:3] == (2, 2, 4) and a[3] == [0] and a[4] == 2, str(a))
check("목록에 「원점 일치  P0」", any(x.startswith("원점 일치") for x in res.get("ko_list", [])), str(res.get("ko_list")))
g = res.get("green", (None, "", ""))
check("치수 2개만 넣으면 완전 구속(초록)", g[0] == 0 and g[1] == "완전 구속" and g[2] == "#3fe040", str(g))
_tool_btn(w, "pad_sk").click(); QTest.qWait(400)
bb = w.built[0][0].val().BoundingBox() if w.built and w.built[0][0] is not None else None
check("나가기 → 돌출 60 × 35 (원점에서)", bb is not None and abs(bb.xlen - 60) < 1e-3 and abs(bb.ylen - 35) < 1e-3 and abs(bb.xmin) < 1e-6 and abs(bb.ymin) < 1e-6,
      f"{bb.xlen:.3f}×{bb.ylen:.3f} @({bb.xmin:.3f},{bb.ymin:.3f})" if bb else "없음")
w.view_iso(); QTest.qWait(200); w.save_window_shot(os.path.join(OUT, "03_pad.png"))

# ───── 2) 영어 화면: 길이 치기 · Shift · 가운데 · 접선 ─────
w.file_new(); w.set_lang("en"); QTest.qWait(200)
w.tabs.setCurrentIndex(w.wb_keys.index("wb_part")); QTest.qWait(100)

def sketch_en():
    e = w._sketch_editor; cv = e.canvas; QTest.qWait(300)
    bt, lb = texts(e)
    res["en_text"] = (e.windowTitle(), [x for x in bt + lb if HANGUL.search(x)], e.exit_btn.text())
    tool(e, "line")
    clk(cv, 0, 0)
    move(cv, 30, 1)
    cv.setFocus(); QTest.keyClicks(cv, "45"); QTest.qWait(80)
    res["len_box"] = e.len_edit is not None and e.len_edit.text() == "45"
    QTest.keyClick(e.len_edit, Qt.Key_Return); QTest.qWait(150)
    a, b = e.sk.lines[0]
    res["len45"] = (round(math.dist(e.sk.pts[a], e.sk.pts[b]), 6), kinds(e).count("horizontal"), ("length", 0, 45.0) in [tuple(c) for c in e.sk.cons])
    move(cv, 45, 30); res["hint_v"] = e.snap_info[2] if e.snap_info else ""
    clk(cv, 45, 30)
    res["v"] = kinds(e).count("vertical")
    n_h = kinds(e).count("horizontal")
    move(cv, 20, 31, Qt.ShiftModifier); res["hint_shift"] = e.snap_info[2] if e.snap_info else ""
    clk(cv, 20, 31, Qt.ShiftModifier)
    res["shift"] = (len(e.sk.lines), kinds(e).count("horizontal") - n_h)
    QTest.keyClick(cv, Qt.Key_Escape); QTest.qWait(60)
    move(cv, 22.0, 0.6); res["snap_mid"] = e.snap_info[0] if e.snap_info else None
    clk(cv, 22.0, 0.6); clk(cv, 22.5, -20)
    QTest.keyClick(cv, Qt.Key_Escape); QTest.qWait(60)
    mp = [c for c in e.sk.cons if c[0] == "midpoint"]
    res["mid"] = (len(mp), e.sk.pts[mp[0][1]] if mp else None)
    tool(e, "circle"); clk(cv, -30, 20); clk(cv, -20, 20)
    tool(e, "line"); clk(cv, -50, 30)
    move(cv, -30, 30); res["hint_t"] = e.snap_info[2] if e.snap_info else ""
    clk(cv, -30, 30)
    QTest.keyClick(cv, Qt.Key_Escape); QTest.qWait(60)
    res["tan"] = (kinds(e).count("tangent"), kinds(e).count("on_circle"), list(getattr(e, "last_auto", [])))
    res["en_list"] = [e.cons_list.item(k).text() for k in range(e.cons_list.count())]
    move(cv, -10, 30)   # 스냅 표시가 보이게
    e.grab().save(os.path.join(OUT, "04_en_draw.png"))
    e.reject()

open_new_sketch(sketch_en)
w.set_lang("ko")
print(res, flush=True)
t, han, ex = res.get("en_text", ("", ["?"], ""))
check("영어 화면: 제목 「Sketcher — XY plane」 · 단추와 위 글에 한글 없음", t == "Sketcher — XY plane" and not han and ex == "⏏ Exit workbench", f"{t} {han[:6]}")
check("선 그리다 숫자 치면 길이 칸", res.get("len_box"))
check("45 Enter → 길이 45 · 수평 자동 · 길이 구속", res.get("len45") == (45.0, 1, True), str(res.get("len45")))
check("거의 수직으로 가면 「V」 표시 → 놓으면 수직 자동", "V" in res.get("hint_v", "") and res.get("v") == 1, f"{res.get('hint_v')} {res.get('v')}")
check("Shift 를 누르고 그리면 표시 「자동 끔」 · 수평 안 걸림", "Shift" in res.get("hint_shift", "") and res.get("shift") == (3, 0), f"{res.get('hint_shift')} {res.get('shift')}")
check("선 가운데 가까이 → 「가운데」 스냅", res.get("snap_mid") == "mid", str(res.get("snap_mid")))
m = res.get("mid", (0, None))
check("가운데에서 시작한 선 → 가운데 구속 저절로", m[0] == 1 and m[1] is not None and abs(m[1][0] - 22.5) < 1e-6 and abs(m[1][1]) < 1e-6, str(m))
check("원에 거의 접하게 그리면 「tangent」 표시", "tangent" in res.get("hint_t", ""), res.get("hint_t", ""))
tn = res.get("tan", (0, 0, []))
check("놓으면 접선 저절로(넘침 없음)", tn[0] == 1 and not any("redundant" in x or "conflict" in x for x in res.get("en_list", [])), str(tn))
check("영어 화면 구속 목록에 한글 없음", res.get("en_list") and not any(HANGUL.search(x) for x in res["en_list"]), str(res.get("en_list"))[:300])

print(f"{sum(ok)}/{len(ok)}", "ALL PASS" if all(ok) else "FAIL", flush=True)
w.close()
sys.exit(0 if all(ok) else 1)
