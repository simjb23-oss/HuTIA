# 도면 창 — 중심선 켜기/끄기 · 데이텀 놓기 · 기준 체계 창 · 떨어짐 표시 화면 시험(주철민 2026-12-11)
# 쓰기: python -X utf8 uitest_drafting_assoc.py [그림 폴더]
import sys, os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication
import hutia_model as M
import hutia_drafting as DR
import hutia_drafting_more as DM
import hutia_drafting_assoc as DS
import hutia_drafting_ui as DU
import hutia_drafting_assoc_ui as AU

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out", "drafting_assoc")
os.makedirs(OUT, exist_ok=True)
app = QApplication.instance() or QApplication(sys.argv)
DU.QMessageBox.information = staticmethod(lambda *a, **k: 0)
ok = []


def check(n, c, m=""):
    ok.append(bool(c)); print(("통과 " if c else "실패 ") + n, "" if c else m, flush=True)


doc = M.new_doc(); part = doc["parts"][0]; part["name"] = "막대"
M.new_feature(part, "pad", profile="rect", w=200.0, h=30.0, depth=20.0)
h1 = M.new_feature(part, "hole", d=8.0, x=80.0, y=0.0)
w = DU.DraftingWindow(None, doc, "막대"); w.resize(1360, 900); w.show(); app.processEvents()
names = [b.text() for b in w.tool_btns.values()]
check("단추: Datum Feature", any("Datum Feature" in t for t in names), names)
DR.sheet(w.dw)["scale"] = 1.0
w.next_plane = "XZ"; w.set_tool("front"); w.paper_click(170, 200)
fv = DR.view(w.dw, "Front view"); w.activate("Front view")
w.set_tool("projection"); Pf = DR.P(w.dw, doc, fv); w.paper_click(Pf(0, 0)[0], Pf(0, 0)[1] + 60)
tv = next(v for v in DR.sheet(w.dw)["views"] if v["type"] == "projection")
w.gen_dims(); w.redraw()
n0 = w.sh.meta["centerlines"]
check("중심선: 처음부터 들어감", n0 >= 2, n0)
w.sel = fv["id"]; AU.toggle_centerlines(w)
check("중심선: 끄기 → 줄어듦 · 트리 표시", w.sh.meta["centerlines"] < n0 and any("중심선 끔" in t for t in w.sh.meta["tree"]), w.sh.meta["centerlines"])
w.undo()
check("되돌리기 → 중심선 다시", w.sh.meta["centerlines"] == n0)
# 데이텀 놓기: 윗면 모서리
w._datum_letter = None; w.set_tool("datum"); Pf = DR.P(w.dw, doc, fv); top = Pf(-50, 20)
w.paper_click(top[0], top[1] + 0.3)
check("데이텀: 윗면 B", [d["letter"] for d in DS.datums(w.dw, doc)] == ["A", "B"] and "B: 윗면" in w.sh.meta["datums"], w.sh.meta.get("datums"))
w.paper_click(top[0], top[1] + 40)
check("데이텀: 빈 곳 → 알림만", len(DS.datums(w.dw, doc)) == 2, w.msg.text())
# 기준 체계 창
d = w.frame_dialog(); d.kind.setCurrentIndex(d.kind.findData("parallelism"))
d.refs[0].setCurrentText("B"); d.refs[1].setCurrentText("A"); d.accept()   # B = 윗면 = 평행도가 가리키는 면
check("기준 체계 창: 윗면 평행도에 윗면 B 거절", "parallelism" not in DS._gdt(w.dw)["frames"], DS._gdt(w.dw)["frames"])
d = w.frame_dialog(); d.kind.setCurrentIndex(d.kind.findData("parallelism"))
d.refs[0].setCurrentText("A"); d.refs[1].setCurrentText(""); d.accept()
check("기준 체계 창: 평행도 | A", any(t.startswith("평행도") and t.endswith("| A") for t in w.sh.meta["gdt"]), w.sh.meta["gdt"])
d = w.frame_dialog(); d.kind.setCurrentIndex(d.kind.findData("parallelism"))
check("기준 체계 창: 다시 열면 지금 값", [c.currentText() for c in d.refs] == ["A", "", ""])
d.refs[1].setCurrentText("A"); d.accept()
check("기준 체계 창: 같은 글자 거절", DS._gdt(w.dw)["frames"]["parallelism"] == ["A"])
# 그림 붙이고 3D 를 바꾸면 따라감 · 지우면 빨강
Pt = DR.P(w.dw, doc, tv)
w._do(DM.add_circle, w.dw, Pt(80, 0), 4.0, tv["id"], "--", 0.18)
cid = DR.sheet(w.dw)["sketch"][-1]["id"]
h1["params"]["x"] = 60.0; w.redraw()
it = DM.item(w.dw, cid)
check("3D 바꿈 → 원이 구멍 따라감", abs(DM.abs_pt(w.dw, it, "c")[0] - DR.P(w.dw, doc, tv)(60, 0)[0]) < 1e-6)
h1["suppressed"] = True; w.redraw()
check("구멍 지움 → 빨강 · 트리 ⚠", it.get("lost") and any("⚠" in w.tree.topLevelItem(0).text(0) or "⚠" in t for t in w.sh.meta["tree"]))
w.paper.grab().save(os.path.join(OUT, "05_ui_assoc.png"))
print(f"\n{sum(ok)}/{len(ok)} 통과")
sys.exit(0 if all(ok) else 1)
