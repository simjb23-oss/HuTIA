# 도면 창 — 계단 단면 · 지름 · 반지름 · 각도 치수 단추 화면 시험(김호철 2026-12-11). 실제 화면으로 돌린다(offscreen 금지).
# 쓰기: python -X utf8 uitest_drafting_plus.py [그림 폴더]
import sys, os, math
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
SRC = os.environ.get("HUTIA_SRC", r"C:\hutia_run\hu-cad\src")
if os.path.isdir(SRC) and SRC not in sys.path:
    sys.path.insert(1, SRC)
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"))
from PySide6.QtWidgets import QApplication
import hutia_model as M
import hutia_drafting as DR
import hutia_drafting_more as DM
import hutia_drafting_ui as DU
import hutia_drafting_plus as DP
import hutia_drafting_plus_ui as PU
PU.install()

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "out")
os.makedirs(OUT, exist_ok=True)
app = QApplication.instance() or QApplication(sys.argv)
DU.QMessageBox.information = staticmethod(lambda *a, **k: 0)
ok = []


def check(n, c, m=""):
    ok.append(bool(c)); print(("통과 " if c else "실패 ") + n, "" if c else m, flush=True)


doc = M.new_doc(); part = doc["parts"][0]; part["name"] = "판"
M.new_feature(part, "pad", profile="rect", w=120.0, h=60.0, depth=20.0)
M.new_feature(part, "hole", d=10.0, x=-30.0, y=-15.0); M.new_feature(part, "hole", d=8.0, x=30.0, y=15.0)
w = DU.DraftingWindow(None, doc, "판"); w.resize(1360, 900); w.show(); app.processEvents()
names = [b.text() for b in w.tool_btns.values()]
check("단추 넷: Offset Section · Diameter · Radius · Angle",
      all(any(k in t for t in names) for k in ("Offset Section View", "Diameter Dimension", "Radius Dimension", "Angle Dimension")), names)
DR.sheet(w.dw)["scale"] = 1.0
w.next_plane = "XY"; w.set_tool("front"); w.paper_click(150, 210)
fv = DR.view(w.dw, "Front view"); w.activate("Front view"); app.processEvents()
Pv = DR.P(w.dw, doc, fv)

# ── 계단 단면: 점 넷(셋째 점은 살짝 비뚤게 → 직각으로 맞춤) → 마지막 점 한 번 더 → 놓을 자리 ──
w.set_tool("offset_section")
for p in ((-70, -15), (0, -15), (0.8, 15), (70, 15)):
    w.paper_click(*Pv(*p))
check("계단 단면: 점 넷 모음", len(w.picks) == 4, w.picks)
w.paper_click(*w.picks[-1])
check("계단 단면: 마지막 점 다시 → 놓을 자리 묻기", w._os_path is not None and "놓을" in w.msg.text(), w.msg.text())
w.paper_click(150, 95); app.processEvents()
sv = next((v for v in DR.sheet(w.dw)["views"] if v.get("path")), None)
check("계단 단면: 뷰 생김", sv is not None, [v["id"] for v in DR.sheet(w.dw)["views"]])
if sv:
    xs = [round(p[0], 3) for p in sv["path"]]
    check("계단 단면: 셋째 점이 직각으로 맞춰짐(x 0 그대로)", abs(sv["path"][2][0] - sv["path"][1][0]) < 1e-3, sv["path"])
    check("계단 단면: 자르는 마디 2 · 화면에 빗금 · 꺾은 자른 선", DR.geometry(w.dw, doc, sv)["cuts"] == 2
          and any(it[0] == "hatch" for it in w.sh.items) and w.sh.meta.get("offset_sections") == 1, w.sh.meta.get("offset_sections"))
    check("계단 단면: 트리에 보임", any("Section view" in w.tree.topLevelItem(0).child(0).child(i).text(0)
                                    for i in range(w.tree.topLevelItem(0).child(0).childCount())))
check("계단 단면: 만든 뒤 고르기 도구로", w.tool == "select", w.tool)
w.grab().save(os.path.join(OUT, "uitest_drafting_plus_section.png"))

# ── 지름: 원 둘레 누르기 ──
w.activate("Front view"); Pv = DR.P(w.dw, doc, fv)
w.set_tool("dim_dia"); w.paper_click(*Pv(-30 + 5 * 0.7071, -15 + 5 * 0.7071))
d1 = DM.item(w.dw, w.sel_item) if w.sel_item else None
check("지름: 원 둘레 → Ø10", d1 is not None and d1.get("dkind") == "dia" and DM.dim_label(d1) == "Ø10", d1 and DM.dim_label(d1))
w.set_tool("dim_dia"); w.paper_click(*Pv(0, 0))
check("지름: 원 없는 자리 → 알림 · 안 그림", "원이 없습니다" in w.msg.text(), w.msg.text())
# 고치기 창: 종류 칸 없음 · 공차 H7
if d1:
    dlg = w.edit_item(d1["id"])
    check("고치기 창: 지름은 글 · 공차 칸만", sorted(dlg.w) == ["text", "tol"], sorted(dlg.w))
    dlg.w["tol"].setText("H7"); dlg.accept()
    check("고치기 창: 공차 H7 → 「Ø10 H7 (+0.015/0)」 · 종류 그대로", DM.dim_label(d1) == "Ø10 H7 (+0.015/0)" and d1["dkind"] == "dia", DM.dim_label(d1))
# ── 반지름 ──
w.set_tool("dim_rad"); w.paper_click(*Pv(30, 15 + 4))
r1 = DM.item(w.dw, w.sel_item)
check("반지름: Ø8 구멍 → R4", r1.get("dkind") == "rad" and DM.dim_label(r1) == "R4", DM.dim_label(r1))
# ── 각도: 판 왼쪽 아래 모서리 ──
w.set_tool("dim_ang")
for p in ((-60, -30), (-20, -30), (-60, 10)):
    w.paper_click(*Pv(*p))
check("각도: 세 점 뒤 자리 묻기", len(w.picks) == 3 and "호" in w.msg.text(), w.msg.text())
w.paper_click(*Pv(-48, -18))
a1 = DM.item(w.dw, w.sel_item)
check("각도: 90°", a1.get("dkind") == "ang" and DM.dim_label(a1) == "90°", DM.dim_label(a1))
app.processEvents()
txt = " ".join(str(x) for it in w.sh.items if it[0] == "text" for x in it[1:] if isinstance(x, str))
check("화면 종이에 「Ø10 H7」 「R4」 「90°」", all(s in txt for s in ("Ø10 H7", "R4", "90°")), txt[:200])
# ── 고르기 · 지우기 ──
w.set_tool("select"); w.sel_item = r1["id"]; w.delete_selected(); app.processEvents()
check("고른 반지름 치수 지우기", all(it["id"] != r1["id"] for it in DR.sheet(w.dw).get("sketch", [])))
w.grab().save(os.path.join(OUT, "uitest_drafting_plus_dims.png"))
print(f"\n합계 통과 {sum(ok)} · 실패 {len(ok) - sum(ok)}")
w.close(); app.processEvents()
sys.exit(0 if all(ok) else 1)
