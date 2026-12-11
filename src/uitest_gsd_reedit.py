"""곡면 작업 다시 고치기 시험(김춘배 2026-12-11) — 실제 창. 트리의 곡면 피처를 고르는 값 · 점 · 입력까지 다시 고친다."""
import os, sys, time
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication.instance() or QApplication(sys.argv)
import cadquery as cq
import hutia_app as A
import hutia_gsd_ui as GU
import hutia_subd_cage_ui as CU
import hutia_gsd_reedit as RE
QMessageBox.warning = staticmethod(lambda *a, **k: None); QMessageBox.information = staticmethod(lambda *a, **k: None)
res = []
def ok(name, cond, info=""):
    res.append(bool(cond)); print(("통과 " if cond else "실패 ") + name, info)
t0 = time.time()
w = A.Hutia(); w.testing = True; w.show(); app.processEvents()
w.file_open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "juicer_4parts.hutia")); app.processEvents()
CU.install(w); RE.install(w)
GU.show_panel(w)
built = lambda o: w.gsd_built.get(o["id"], (None, "?"))
solid0 = w.built[0][0].val()
circ = [i for i, e in enumerate(solid0.Edges()) if e.geomType() == "CIRCLE"]
ea, eb = sorted(circ, key=lambda i: solid0.Edges()[i].Length())[-1], sorted(circ, key=lambda i: solid0.Edges()[i].Length())[0]
ref = lambda i: {"src": "part", "pi": 0, "kind": "edge", "idx": i}
# ① 고를 글(방향) 고치기 — 원래 창에는 안 나오던 칸
o1 = GU.add_op(w, "extrude", [ref(ea)], {"dir": "Z", "length": 10.0}); s1 = built(o1)[0]
ok("돌출 곡면 만듦", s1 is not None, built(o1)[1])
f = dict((k, (kind, c)) for k, kind, v, c in RE.fields(o1))
ok("고치기 칸에 방향(X·Y·Z 고르기) · 길이", f.get("dir", (None,))[0] == "choice" and f["dir"][1] == ["X", "Y", "Z"] and f.get("length", (None,))[0] == "num")
bb0 = s1.BoundingBox(); w._reedit_answer = {"dir": "X", "length": 25.0}; w.gsd_panel.edit(o1["id"]); app.processEvents()
s1b = built(o1)[0]; bb1 = s1b.BoundingBox()
ok("방향 Z→X · 길이 25 로 다시 계산", o1["params"]["dir"] == "X" and abs((bb1.xlen - bb0.xlen) - 25) < 1.0, (round(bb0.xlen, 1), round(bb1.xlen, 1)))
w._reedit_answer = {"dir": "Z"}; w.gsd_panel.edit(o1["id"]); app.processEvents(); s1b = built(o1)[0]
ok("다시 Z 로(길이 25 유지)", o1["params"] == {"dir": "Z", "length": 25.0} and abs(s1b.Area() / s1.Area() - 2.5) < 0.01, (o1["params"], round(s1b.Area() / s1.Area(), 3)))
# ② 점(x, y, z) 고치기 — 구 곡면 중심
o2 = GU.add_op(w, "sphere", [], {"r": 8.0, "center": [0.0, 0.0, 0.0]}); c0 = built(o2)[0].Center()
ok("구 곡면 칸에 중심점(vec3)", any(k == "center" and kind == "vec3" for k, kind, v, c in RE.fields(o2)))
w._reedit_answer = {"center": [30.0, 0.0, 5.0]}; w.gsd_panel.edit(o2["id"]); app.processEvents(); c1 = built(o2)[0].Center()
ok("중심점 옮김 → 구가 따라감", abs(c1.x - 30) < 0.01 and abs(c1.z - 5) < 0.01, (round(c1.x, 2), round(c1.z, 2)))
# ③ 자식이 따라 바뀜: 띄우기(o3) ← 돌출(o1)
o3 = GU.add_op(w, "offset", [{"src": "gsd", "id": o1["id"], "kind": "face", "idx": 0}], {"d": 2.0}); a3 = built(o3)[0].Area()
ok("부모 · 자식", RE.parents(w, o3["id"])[0][1] == o1["name"] and (("곡면", o3["name"]) in RE.children(w, o1["id"])), w.gsd_family(o1["id"]))
# ④ 입력 바꾸기 — 다른 모서리(작은 원)로
w.sel_items = [(0, "edge", eb)]; w.gsd_sel = []
m = GU.gsd_menu(w, o1["id"]); txt = GU.menu_texts(m)
ok("트리 메뉴에 「입력 바꾸기」 · 「부모 · 자식 보기」(고치기 바로 뒤)", txt[1:3] == ["입력 바꾸기(지금 고른 것으로)", "부모 · 자식 보기"], txt[:4])
GU.menu_do(m, "입력 바꾸기(지금 고른 것으로)"); app.processEvents()
s1c = built(o1)[0]
ok("입력이 작은 원으로 바뀌고 넓이 줄어듦", o1["inputs"][0]["idx"] == eb and s1c is not None and s1c.Area() < s1b.Area() - 1, (round(s1b.Area()), round(s1c.Area())))
a3b = built(o3)[0]
ok("자식(띄우기)도 따라 다시 계산", a3b is not None and abs(a3b.Area() - a3) > 1, (round(a3), round(a3b.Area()) if a3b else None))
# ⑤ 돌고 도는 참조 거절: o1 의 입력으로 뒤 작업(o3) 면
w.gsd_sel = [(o3["id"], "face", 0)]; w.sel_items = []
r = RE.replace_inputs(w, o1["id"])
ok("뒤 작업을 입력으로 → 거절(그대로)", r is False and o1["inputs"][0]["idx"] == eb and "거절" in w.gsd_panel.report.text(), w.gsd_panel.report.text())
# ⑥ 맞지 않는 입력(면) → 계산 실패 → 되돌림
w.gsd_sel = []; w.sel_items = [(0, "vertex", 0)]; n_undo = len(w.undo_stack)
r = RE.replace_inputs(w, o3["id"])   # 띄우기에 점 → 계산 실패
ok("계산이 실패하는 입력 → 되돌림(되돌리기 칸도 안 남음)", r is False and o3["inputs"][0]["kind"] == "face" and built(o3)[0] is not None and len(w.undo_stack) == n_undo, w.gsd_panel.report.text())
# ⑦ 앱 되돌리기 → 입력 바꾸기 앞으로
w.undo(); app.processEvents(); o1u = next(x for x in GU._gsd(w) if x["id"] == o1["id"])
ok("앱 되돌리기 한 번 → 큰 원 입력으로", o1u["inputs"][0]["idx"] == ea, o1u["inputs"][0]["idx"])
# ⑧ 자기 창이 있는 작업은 그 창으로(서브디비전 → 케이지 창)
w._reedit_answer = None; w._subd_dlg = None
o4 = GU.add_op(w, "subd", [], {"cage": __import__("hutia_subd").Cage.box(10, 10, 10).to_dict(), "level": 2, "solid": True})
w.gsd_panel.edit(o4["id"]); ok("서브디비전 고치기 → 케이지 창", w._subd_dlg is not None and w._subd_dlg.state["sid"] == o4["id"])
w._subd_dlg.close()
# ⑨ 저장 · 열기 뒤에도 고친 값 · 입력 유지
import tempfile
pth = os.path.join(tempfile.gettempdir(), "hutia_reedit_test.hutia"); w.path = pth
w.file_save() if hasattr(w, "file_save") else None
ok_saved = os.path.exists(pth)
if ok_saved:
    w.file_open(pth); app.processEvents(); oo = next(x for x in GU._gsd(w) if x["name"] == o2["name"])
    ok("저장 · 열기 뒤 구 중심 [30, 0, 5] 유지", oo["params"]["center"] == [30.0, 0.0, 5.0] and built(oo)[0] is not None)
else:
    ok("저장 · 열기(파일 저장 함수 없음)", False, [a for a in dir(w) if "save" in a][:5])
w.close()
print(f"\n{sum(res)}/{len(res)} 통과 · {time.time() - t0:.1f}s")
sys.exit(0 if all(res) else 1)
