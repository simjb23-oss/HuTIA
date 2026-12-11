# 도면 창 — 용접 기호 · 구멍 표 · 부분 단면 고치기 단추 화면 시험(김호철 2026-12-11). 실제 화면으로 돌린다(offscreen 금지).
# 쓰기: python -X utf8 uitest_drafting_annot.py [그림 폴더]
import sys, os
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
import hutia_drafting_plus_ui as PU
import hutia_drafting_annot as DA
import hutia_drafting_annot_ui as AU
PU.install(); AU.install()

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
check("단추 셋: Weld Symbol · Hole Table · Edit Breakout", all(any(k in t for t in names) for k in ("Weld Symbol", "Hole Table", "Edit Breakout")), names)
DR.sheet(w.dw)["scale"] = 1.0
w.next_plane = "XY"; w.set_tool("front"); w.paper_click(150, 210)
fv = DR.view(w.dw, "Front view"); app.processEvents()

# ── 구멍 표: 활성 뷰 없으면 알림 → 활성 뷰에서 자리 누르기 ──
w.dw["active_view"] = None
w.set_tool("hole_table"); w.paper_click(300, 270)
check("구멍 표: 활성 뷰 없으면 알림만", "활성 뷰" in w.msg.text() and not any(it.get("kind") == "holetable" for it in DR.sheet(w.dw).get("sketch", [])), w.msg.text())
w.activate("Front view"); w.set_tool("hole_table"); w.paper_click(300, 270); app.processEvents()
ht = next((it for it in DR.sheet(w.dw).get("sketch", []) if it.get("kind") == "holetable"), None)
check("구멍 표: 생김 · 구멍 2개(A1 Ø10 · B1 Ø8)", ht is not None and [r["tag"] for r in ht["rows"]] == ["A1", "B1"], ht and ht["rows"])
check("구멍 표: 만든 뒤 고르기 도구 · 화면 종이에 표", w.tool == "select" and w.sh.meta.get("hole_tables") == 1)
dlg = w.edit_item(ht["id"])
check("구멍 표 고치기 창: 기준 칸", isinstance(dlg, AU.HoleTableEdit))
dlg.origin.setCurrentIndex(dlg.origin.findData("center")); dlg.accept()
check("구멍 표 고치기: 가운데 기준 → A1 x −30", ht["origin"] == "center" and abs(ht["rows"][0]["x"] + 30) < 1e-3, ht["rows"][0])

# ── 용접 기호: 두 점 → 값(시험은 _weld_auto) ──
Pv = DR.P(w.dw, doc, fv)
w._weld_auto = {"wtype": "fillet", "side": "both", "size": "4", "length": "", "tail": "", "all_around": True, "field": False}
w.set_tool("weld"); w.paper_click(*Pv(60, 0)); check("용접: 첫 점 뒤 꺾인 곳 묻기", "꺾인 곳" in w.msg.text(), w.msg.text())
w.paper_click(Pv(60, 0)[0] + 15, Pv(60, 0)[1] + 12); app.processEvents()
wd = DM.item(w.dw, w.sel_item) if w.sel_item else None
check("용접: 생김 · 뷰에 붙음 · 값 그대로", wd is not None and wd["kind"] == "weld" and wd["view"] == "Front view" and wd["size"] == "4" and wd["all_around"], wd)
check("용접: 화면 종이에 그림(WELD 선)", w.sh.meta.get("welds") == 1 and any(it[0] == "line" and it[5] == "WELD" for it in w.sh.items))
dlg = w.edit_item(wd["id"])
check("용접 고치기 창: 값 채워짐", isinstance(dlg, AU.WeldEdit) and dlg.size.text() == "4" and dlg.around.isChecked())
dlg.wtype.setCurrentIndex(dlg.wtype.findData("v")); dlg.side.setCurrentIndex(dlg.side.findData("arrow")); dlg.length.setText("50"); dlg.accept()
check("용접 고치기: V형 · 화살표 쪽 · 길이 50", (wd["wtype"], wd["side"], wd["length"]) == ("v", "arrow", "50"))
w._weld_auto = None
check("용접: 고르기 도구로 화살 선 누르면 골라짐", DM.pick_item(w.dw, *Pv(60 + 7.5 / 1, 0 + 6 / 1)) == wd["id"] or DM.pick_item(w.dw, Pv(60, 0)[0] + 7.5, Pv(60, 0)[1] + 6) == wd["id"])
w.grab().save(os.path.join(OUT, "uitest_drafting_annot_weld.png"))

# ── 부분 단면: 깊이 창 「구멍」 · 고치기 · 지우기 ──
w.next_plane = "XZ"; w.set_tool("front"); w.paper_click(150, 90); app.processEvents()
fz = [v for v in DR.sheet(w.dw)["views"] if v["id"] != "Front view" and v["type"] == "front"]
v2 = fz[0] if fz else None
check("두 번째 정면도(XZ) 생김", v2 is not None, [v["id"] for v in DR.sheet(w.dw)["views"]])
w.activate(v2["id"]); P2 = DR.P(w.dw, doc, v2)
x2, z2 = DR.to2d(v2, (-30, -15, 10))
w._depth_auto = AU._parse_depth(w, "구멍")
w.set_tool("breakout")
for p in ((x2 - 8, z2 - 8), (x2 + 8, z2 - 8), (x2 + 8, z2 + 8), (x2 - 8, z2 + 8)):
    w.paper_click(*P2(*p))
w.paper_click(*P2(x2 - 8, z2 - 8)); app.processEvents()
bo = (v2.get("breakouts") or [None])[0]
check("부분 단면: 깊이 창 「구멍」 → 구멍 축까지", bo is not None and bo.get("depth_to") == "hole", bo)
w._bo_edit_auto = "6"; w.set_tool("breakout_edit"); w.paper_click(*P2(x2, z2)); app.processEvents()
check("부분 단면 고치기: 깊이 6 · 「구멍」 꼬리표 뺌", bo and bo["depth"] == 6.0 and "depth_to" not in bo, bo)
w.paper_click(*P2(x2 + 40, z2)); check("부분 단면 고치기: 빈 자리 누르면 알림", "없습니다" in w.msg.text(), w.msg.text())
w._bo_edit_auto = "지우기"; w.paper_click(*P2(x2, z2)); app.processEvents()
check("부분 단면 고치기: 「지우기」 → 이것만 지움", not v2.get("breakouts"), v2.get("breakouts"))
w.grab().save(os.path.join(OUT, "uitest_drafting_annot_breakout.png"))
print(f"\n합계 통과 {sum(ok)} · 실패 {len(ok) - sum(ok)}")
w.close(); app.processEvents()
sys.exit(0 if all(ok) else 1)
