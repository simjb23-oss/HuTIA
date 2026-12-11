# 도면 창 — 깨진 뷰 · 부분 단면 · 2D 그리기 단추 화면 시험(주철민 2026-12-11)
# 쓰기: python -X utf8 uitest_drafting_more.py [그림 폴더]
import sys, os, math
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt, QPointF
from PySide6.QtTest import QTest
import hutia_model as M
import hutia_drafting as DR
import hutia_drafting_more as DM
import hutia_drafting_ui as DU
import hutia_drafting_more_ui as MU

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out", "drafting_more")
os.makedirs(OUT, exist_ok=True)
app = QApplication.instance() or QApplication(sys.argv)
DU.QMessageBox.information = staticmethod(lambda *a, **k: 0)   # 시험: 알림 창이 멈추지 않게
ok = []


def check(n, c, m=""):
    ok.append(bool(c)); print(("통과 " if c else "실패 ") + n, "" if c else m, flush=True)


doc = M.new_doc(); part = doc["parts"][0]; part["name"] = "막대"
M.new_feature(part, "pad", profile="rect", w=200.0, h=30.0, depth=20.0)
M.new_feature(part, "hole", d=8.0, x=80.0, y=0.0); M.new_feature(part, "hole", d=8.0, x=-80.0, y=0.0)

w = DU.DraftingWindow(None, doc, "막대"); w.resize(1360, 900); w.show(); app.processEvents()
names = [b.text() for b in w.tool_btns.values()]
check("단추: Broken View · Breakout View · Line · Circle · Three Point Arc · Dimensions · Extension Line",
      all(any(k in t for t in names) for k in ("Broken View", "Breakout View", "(Line)", "Circle", "Three Point Arc", "Dimensions", "Extension Line")), names)
DR.sheet(w.dw)["scale"] = 1.0
w.next_plane = "XZ"; w.set_tool("front"); w.paper_click(170, 200)
fv = DR.view(w.dw, "Front view"); w.activate("Front view")
Pv = DR.P(w.dw, doc, fv)
f0 = w.sh.frames["Front view"]

# ── 깨진 뷰: 두 점(가로로 벌림) ──
w.set_tool("break"); w.paper_click(*Pv(-60, 5)); w.paper_click(*Pv(60, 8))
f1 = w.sh.frames["Front view"]
check("깨진 뷰: 가로 두 점 → x -60~60 깸", [{k: b[k] for k in ("axis", "a", "b")} for b in fv.get("breaks", [])] == [{"axis": "x", "a": -60.0, "b": 60.0}], fv.get("breaks"))
check("깨진 뷰: 틀이 줄어듦", (f0[2] - f0[0]) - (f1[2] - f1[0]) > 100, (f0, f1))
check("깨진 뷰: 트리에 「깨짐 1」", any("깨짐 1" in w.tree.topLevelItem(0).child(0).child(i).text(0) for i in range(w.tree.topLevelItem(0).child(0).childCount())))
Pv = DR.P(w.dw, doc, fv)
w.set_tool("break"); w.paper_click(*Pv(-70, 5)); w.paper_click(*Pv(-50, 5))
check("깨진 뷰: 겹치면 알림(안 바뀜)", len(fv["breaks"]) == 1 and "겹" in w.msg.text(), w.msg.text())

# ── 부분 단면: 점 넷 → 첫 점 가까이 눌러 닫기 ──
Pv = DR.P(w.dw, doc, fv)
w._depth_auto = None
w.set_tool("breakout")
for p in ((62, 3), (98, 3), (98, 17), (62, 17)):
    w.paper_click(*Pv(*p))
check("부분 단면: 점 넷 모음", len(w.picks) == 4)
w.paper_click(*Pv(62.3, 3.2))
check("부분 단면: 첫 점 가까이 → 닫혀 들어감", len(fv.get("breakouts", [])) == 1 and not w.picks, (fv.get("breakouts"), w.msg.text()))
check("부분 단면: 빗금이 종이에", any(it[0] == "hatch" for it in w.sh.items) and w.sh.meta["breakouts"] == 1)
# 두 번 눌러 닫기 + 깊이 5
w._depth_auto = 5.0; w.set_tool("breakout")
for p in ((-98, 3), (-62, 3), (-62, 17)):
    w.paper_click(*Pv(*p))
sp = w.paper.to_s(*Pv(-98, 17))
QTest.mouseDClick(w.paper, Qt.LeftButton, Qt.NoModifier, sp.toPoint()); app.processEvents()
check("부분 단면: 두 번 눌러 닫기 · 깊이 5 · 꼭짓점 4", len(fv["breakouts"]) == 2 and fv["breakouts"][1]["depth"] == 5.0 and len(fv["breakouts"][1]["pts"]) == 4, fv["breakouts"])
w.undo()
check("되돌리기 → 부분 단면 하나", len(DR.view(w.dw, "Front view").get("breakouts", [])) == 1)
w.redo(); fv = DR.view(w.dw, "Front view")
w.set_tool("select"); w.paper.fit(); app.processEvents()
w.grab().save(os.path.join(OUT, "03_window_break.png"))

# ── 2D 그리기 ──
Pv = DR.P(w.dw, doc, fv)
w.set_tool("g_line"); w.paper_click(40, 60); w.paper_click(140, 60)
g = DR.sheet(w.dw)["sketch"]
check("선: 두 점", len(g) == 1 and g[0]["kind"] == "line" and g[0]["view"] is None)
w.set_tool("g_circle"); w.paper_click(200, 60); w.paper_click(210, 60)
check("원: 가운데 → 둘레", g[-1]["kind"] == "circle" and abs(g[-1]["r"] - 10) < 1e-9)
w.set_tool("g_arc"); w.paper_click(240, 60); w.paper_click(250, 70); w.paper_click(260, 60)
check("호: 세 점", g[-1]["kind"] == "arc" and abs(g[-1]["r"] - 10) < 1e-9)
w.set_tool("g_ext"); w.paper_click(*Pv(100, 20)); w.paper_click(*Pv(100, 35))
check("보조선: 활성 뷰 안에서 시작 → 뷰에 붙음", g[-1]["kind"] == "ext" and g[-1]["view"] == "Front view")
pa, pb = Pv(-100, 20), Pv(100, 20)
w.set_tool("g_dim"); w.paper_click(*pa); w.paper_click(*pb); w.paper_click((pa[0] + pb[0]) / 2, pa[1] + 12)
d = g[-1]
check("치수: 위에 놓으면 가로 · 깨진 뷰 건너 실제 200", d["kind"] == "dim" and d["dkind"] == "h" and abs(d["value"] - 200) < 1e-6, d)
check("치수 글 종이에", any(it[0] == "text" and it[3] == "200" for it in w.sh.items))
check("치수 종류 고르기", MU.dim_kind((0, 0), (10, 0), (5, 8))[0] == "h" and MU.dim_kind((0, 0), (0, 10), (8, 5))[0] == "v"
      and MU.dim_kind((0, 0), (10, 10), (20, -5))[0] == "aligned")

# ── 고르기 · 끌기 · 고치기 · 지우기 ──
w.set_tool("select"); app.processEvents()
line = g[0]
p = w.paper.to_s(90, 60).toPoint()
QTest.mousePress(w.paper, Qt.LeftButton, Qt.NoModifier, p); app.processEvents()
check("고르기: 선 누르면 주황", w.sel_item == line["id"], w.sel_item)
q = w.paper.to_s(90, 50).toPoint()
from PySide6.QtGui import QMouseEvent
from PySide6.QtCore import QEvent
ev = QMouseEvent(QEvent.MouseMove, QPointF(q), QPointF(w.paper.mapToGlobal(q)), Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
app.sendEvent(w.paper, ev)
QTest.mouseRelease(w.paper, Qt.LeftButton, Qt.NoModifier, q); app.processEvents()
pp = DM.abs_pt(w.dw, DM.item(w.dw, line["id"]), "p")
check("끌기: 선이 10 mm 내려감", abs(pp[1] - 50) < 0.6 and abs(pp[0] - 40) < 0.6, pp)
w.undo(); w.redo()
d2 = w.edit_item(g[1]["id"])
d2.w["r"].setText("14"); d2.w["style"].setCurrentIndex(2); d2.accept()
check("고치기 창: 반지름 · 중심선", DM.item(w.dw, g[1]["id"])["r"] == 14 and DM.item(w.dw, g[1]["id"])["style"] == "-.")
dd = w.edit_item(d["id"]); dd.w["tol"].setText("±0.5"); dd.accept()
check("고치기 창: 치수 공차", any(it[0] == "text" and it[3] == "200 ±0.5" for it in w.sh.items))
n = len(DR.sheet(w.dw)["sketch"])
w.sel_item = g[2]["id"]; QTest.keyClick(w.paper, Qt.Key_Delete); app.processEvents()
check("Del: 고른 그림 지움(뷰는 그대로)", len(DR.sheet(w.dw)["sketch"]) == n - 1 and any(v["id"] == "Front view" for v in DR.sheet(w.dw)["views"]))
x0 = DM.abs_pt(w.dw, DM.item(w.dw, d["id"]), "p")
DR.move_view(w.dw, "Front view", 190, 190); w.redraw()
x1 = DM.abs_pt(w.dw, DM.item(w.dw, d["id"]), "p")
check("뷰 옮기면 붙은 치수도 · 값 그대로", abs(x1[0] - x0[0] - 20) < 1e-6 and abs(DM.item(w.dw, d["id"])["value"] - 200) < 1e-6)
w.sel = "Front view"; w.sel_item = None
MU.clear_breaks(w)
check("깨기 · 부분 단면 지우기 단추", not DR.view(w.dw, "Front view").get("breaks") and not DR.view(w.dw, "Front view").get("breakouts"))
w.undo()
w.sel_item = d["id"]; w.paper.fit(); app.processEvents()
w.grab().save(os.path.join(OUT, "04_window_sketch.png"))
check("창 사진", os.path.getsize(os.path.join(OUT, "04_window_sketch.png")) > 20000)

n = sum(ok); print(f"\n{n}/{len(ok)} 통과")
sys.exit(0 if n == len(ok) else 1)
