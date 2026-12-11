"""곡면 트리 다시 고치기 — 회전 곡면 · 감싸기 넓히기 화면 시험(김춘배 2026-12-11) — 실제 창을 띄운다.
원본 src 에서: python uitest_gsd_reedit2.py"""
import os, sys, time, math, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication.instance() or QApplication(sys.argv)
import hutia_app as A
import hutia_model as M
import hutia_gsd_ui as GU
import hutia_gsd_reedit as R
import hutia_gsd_reedit2 as R2
from hutia_sketch import Sketch
QMessageBox.warning = staticmethod(lambda *a, **k: None); QMessageBox.information = staticmethod(lambda *a, **k: None)
res = []


def ok(name, cond, info=""):
    res.append(bool(cond)); print(("통과 " if cond else "실패 ") + name, info, flush=True)


t0 = time.time()
w = A.Hutia(); w.testing = True; w.show(); app.processEvents()
R2.install(w); R2.install(w)
GU.show_panel(w)
built = lambda o: w.gsd_built.get(o["id"], (None, "?"))
area = lambda o: built(o)[0].Area() if built(o)[0] is not None else -1
rep = lambda: w.gsd_panel.report.text()

# 문서: 컵 원통 R30 h60 + 단면 스케치 둘(XZ, x=20 · x=25 세로선 높이 50)
doc = M.new_doc(); doc["parts"] = []
p = M.new_part("컵"); doc["parts"].append(p)
M.new_feature(p, "pad", profile="circle", d=60.0, depth=60.0)
sk = Sketch(); sk.line(20, 0, 20, 50); s1 = M.new_feature(p, "sketch", plane="XZ", sk=sk.to_dict())
sk = Sketch(); sk.line(25, 0, 25, 50); s2 = M.new_feature(p, "sketch", plane="XZ", sk=sk.to_dict())
w.doc = doc; w.cur_part = 0; w.rebuild_all(); app.processEvents()
k1, k2 = f"0:{s1['id']}", f"0:{s2['id']}"


def line(a, b):   # 곡면 세트 점 두 개 → 곧은 선 작업
    pa = GU.add_op(w, "point", [], {"mode": "xyz", "x": a[0], "y": a[1], "z": a[2]})
    pb = GU.add_op(w, "point", [], {"mode": "xyz", "x": b[0], "y": b[1], "z": b[2]})
    v = lambda q: {"src": "gsd", "id": q["id"], "kind": "vertex", "idx": 0}
    return GU.add_op(w, "line", [v(pa), v(pb)], {"mode": "2pt"})


E = lambda o: {"src": "gsd", "id": o["id"], "kind": "edge", "idx": 0}
L40 = line((40, 0, 0), (40, 0, 20)); LX = line((-5, 0, 70), (5, 0, 70)); LA = line((10, 0, -10), (10, 0, 80)); LB = line((5, 0, -10), (5, 0, 80))

# ① 스케치 단면 회전 곡면 → 고치기 칸
o = GU.add_op(w, "revsurf", [], {"axis": "sketch", "sketch_axis": "V", "angle1": 360.0, "angle2": 0.0, "sketch": k1})
ok("회전 곡면(스케치 x=20) 만듦", abs(area(o) - 2 * math.pi * 20 * 50) < 1e-2, built(o)[1])
f = {k: (kind, c) for k, kind, v, c in R.fields(o)}
ok("고치기 칸: 축 고르기(Z·X·Y·고른 곧은 선·스케치 축)", f["axis"] == ("choice", R2.REV_AXES), f.get("axis"))
ok("고치기 칸: 스케치 축 V·H · 단면 스케치 목록(두 스케치)", f["sketch_axis"] == ("choice", ["V", "H"]) and f["sketch"][0] == "choice" and {k1, k2} <= set(f["sketch"][1]), f.get("sketch"))
ok("부모에 스케치(컵 › 스케치 이름)", any(t == "스케치" and "컵" in n for t, n, _ in R.parents(w, o["id"])), w.gsd_family(o["id"]))

# ② 스케치 바꾸기 → r 25
w._reedit_answer = {"sketch": k2}; w.gsd_panel.edit(o["id"]); app.processEvents()
ok("단면 스케치를 x=25 로 바꿔 다시 계산", o["params"]["sketch"] == k2 and abs(area(o) - 2 * math.pi * 25 * 50) < 1e-2, built(o)[1])
# ③ 맞지 않는 값 거절
before = dict(o["params"])
w._reedit_answer = {"angle1": 300.0, "angle2": 100.0}; w.gsd_panel.edit(o["id"]); app.processEvents()
ok("두 각 합 400° → 거절(값 그대로)", o["params"] == before and "거절" in rep(), rep())
w._reedit_answer = {"angle1": 180.0, "solid": True}; w.gsd_panel.edit(o["id"]); app.processEvents()
ok("180° 인데 입체로 → 거절", o["params"] == before and "입체로" in rep(), rep())
w._reedit_answer = {"angle1": 90.0, "angle2": 30.0}; w.gsd_panel.edit(o["id"]); app.processEvents()
ok("각 90 + 30 → 넓이 1/3", abs(area(o) - 2 * math.pi * 25 * 50 / 3) < 1e-2, built(o)[1])
w._reedit_answer = {"angle1": 360.0, "angle2": 0.0}; w.gsd_panel.edit(o["id"]); app.processEvents()

# ④ 입력 바꾸기: 스케치 단면 → 고른 선(x=40, 높이 20). 스케치는 떼고 축 Z
w.sel_items = []; w.gsd_sel = [(L40["id"], "edge", 0)]; w.gsd_seq = {}; n_undo = len(w.undo_stack)
m = GU.gsd_menu(w, o["id"]); GU.menu_do(m, "입력 바꾸기(지금 고른 것으로)"); app.processEvents()
ok("스케치 단면 → 고른 선: 스케치 뗌 · 축 Z · 2π·40·20", o["params"]["sketch"] == "" and o["params"]["axis"] == "Z" and abs(area(o) - 2 * math.pi * 40 * 20) < 1e-2, (o["params"], built(o)[1]))
ok("되돌리기 칸 한 칸 · 보고에 바뀐 값", len(w.undo_stack) == n_undo + 1 and "단면 스케치" in rep(), rep())
ok("부모: 곡면 선(스케치 없음)", [n for t, n, _ in R.parents(w, o["id"])] == [L40["name"]], w.gsd_family(o["id"]))
w.undo(); app.processEvents(); o = next(x for x in GU._gsd(w) if x["id"] == o["id"])
ok("앱 되돌리기 → 다시 스케치 단면(값까지)", o["params"]["sketch"] == k2 and o["params"]["axis"] == "sketch" and not o["inputs"] and abs(area(o) - 2 * math.pi * 25 * 50) < 1e-2, o["params"])
w.redo() if hasattr(w, "redo") else None; app.processEvents(); o = next(x for x in GU._gsd(w) if x["id"] == o["id"])
if o["params"].get("sketch"):
    w.gsd_sel = [(L40["id"], "edge", 0)]; R.replace_inputs(w, o["id"]); app.processEvents()

# ⑤ 축을 가로지르는 선으로 → 계산 실패 → 입력 · 값 모두 되돌림
w.sel_items = []; w.gsd_sel = [(LX["id"], "edge", 0)]; n_undo = len(w.undo_stack); p0 = dict(o["params"]); i0 = [dict(r) for r in o["inputs"]]
r = R.replace_inputs(w, o["id"]); app.processEvents()
ok("축 가로지르는 단면 → 실패 · 그대로(되돌리기 칸도 없음)", r is False and o["params"] == p0 and o["inputs"] == i0 and built(o)[0] is not None and len(w.undo_stack) == n_undo, rep())
# ⑥ 「고른 곧은 선」 축: 값만으로는 거절, 단면 + 떨어진 곧은 선을 고르면 축으로
w._reedit_answer = {"axis": "pick"}; w.gsd_panel.edit(o["id"]); app.processEvents()
ok("곧은 선 없이 축 「고른 곧은 선」 → 거절", o["params"]["axis"] == "Z" and "곧은 선" in rep(), rep())
w.gsd_sel = [(L40["id"], "edge", 0), (LA["id"], "edge", 0)]; w.gsd_seq = {}
R.replace_inputs(w, o["id"]); app.processEvents()
ok("단면 + 떨어진 곧은 선(x=10) → 축 pick · 반지름 30", o["params"]["axis"] == "pick" and abs(area(o) - 2 * math.pi * 30 * 20) < 1e-2, (o["params"]["axis"], built(o)[1]))
w.gsd_sel = [(LB["id"], "edge", 0)]; R.replace_inputs(w, o["id"]); app.processEvents()
ok("곧은 선 하나(x=5) → 축만 바꿈 · 반지름 35 · 단면 그대로", o["inputs"][0]["id"] == L40["id"] and o["inputs"][-1]["id"] == LB["id"] and abs(area(o) - 2 * math.pi * 35 * 20) < 1e-2, built(o)[1])
L30 = line((30, 0, 0), (30, 0, 10))
w.gsd_sel = [(L30["id"], "edge", 0)]; R.replace_inputs(w, o["id"]); app.processEvents()
ok("회전 곡면 뒤에 만든 선을 축으로 → 거절(돌고 도는 참조) · 축 그대로", o["inputs"][-1]["id"] == LB["id"] and "거절" in rep() and abs(area(o) - 2 * math.pi * 35 * 20) < 1e-2, rep())
w.gsd_sel = [(LB["id"], "edge", 0)]; R.replace_inputs(w, o["id"]); app.processEvents()

# ⑦ 감싸기: 원 R3 → 컵 옆면, 면만 · 선만 바꾸기
w.sel_items = []; w.gsd_sel = []
oc = GU.add_op(w, "circle3d", [], {"center": (30, 0, 40), "normal": (1, 0, 0), "radius": 3.0})
oc2 = GU.add_op(w, "circle3d", [], {"center": (30, 0, 30), "normal": (1, 0, 0), "radius": 2.0})
fi = next(i for i, fc in enumerate(w.built[0][0].val().Faces()) if fc.geomType() == "CYLINDER")
ow = GU.add_op(w, "wrap", [E(oc), {"src": "part", "pi": 0, "kind": "face", "idx": fi}], {"off": 0.0, "surface": False})
L = lambda: sum(e.Length() for e in built(ow)[0].Edges()) if built(ow)[0] is not None else -1
ok("감싸기 곡선 만듦(둘레 6π)", abs(L() - 6 * math.pi) < 0.01, built(ow)[1])
ok("감싸기 고치기 칸: 띄우기 · 곡면 조각으로", {k for k, *_ in R.fields(ow)} >= {"off", "surface"})
# 감길 곡면만 → 회전 곡면 o(반지름 35 원통) 면
w.sel_items = []; w.gsd_sel = [(o["id"], "face", 0)]; w.gsd_seq = {}
R.replace_inputs(w, ow["id"]); app.processEvents()
ok("면 하나만 고름 → 감길 곡면만 바뀜(선 그대로)", ow["inputs"][0]["id"] == oc["id"] and ow["inputs"][-1].get("id") == o["id"] and abs(L() - 6 * math.pi) < 0.01, (built(ow)[1], ow["inputs"]))
ok("감싸기 부모 = 원 · 회전 곡면, 회전 곡면 자식 = 감싸기", [n for _, n, _ in R.parents(w, ow["id"])] == [oc["name"], o["name"]] and ("곡면", ow["name"]) in R.children(w, o["id"]), w.gsd_family(ow["id"]))
w.gsd_sel = [(oc2["id"], "edge", 0)]; R.replace_inputs(w, ow["id"]); app.processEvents()
ok("선만 고름 → 감을 선만(R2 · 둘레 4π) · 곡면 그대로", ow["inputs"][0]["id"] == oc2["id"] and ow["inputs"][-1].get("id") == o["id"] and abs(L() - 4 * math.pi) < 0.01, built(ow)[1])
w.sel_items = [(0, "face", fi)]; w.gsd_sel = [(o["id"], "face", 0)]; i0 = [dict(r) for r in ow["inputs"]]
r = R.replace_inputs(w, ow["id"])
ok("면 둘 → 거절", r is False and ow["inputs"] == i0 and "하나만" in rep(), rep())
# 회전 곡면을 고치면 감싸기도 따라 바뀜(축 x=5 → x=10 · 반지름 30)
w.sel_items = []; w.gsd_sel = [(LA["id"], "edge", 0)]; R.replace_inputs(w, o["id"]); app.processEvents()
ok("회전 곡면 축 바꿈 → 자식 감싸기 다시 계산(살아 있음)", abs(area(o) - 2 * math.pi * 30 * 20) < 1e-2 and built(ow)[0] is not None and ow["name"] in rep(), rep())

# ⑧ 다른 작업(돌출)은 원래대로
ce = next(i for i, e in enumerate(w.built[0][0].val().Edges()) if e.geomType() == "CIRCLE")
ox = GU.add_op(w, "extrude", [{"src": "part", "pi": 0, "kind": "edge", "idx": ce}], {"dir": "Z", "length": 10.0})
w.sel_items = []; w.gsd_sel = [(oc["id"], "edge", 0)]; R.replace_inputs(w, ox["id"]); app.processEvents()
ok("돌출 곡면 입력 바꾸기는 hutia_gsd_reedit 그대로", ox["inputs"][0].get("id") == oc["id"] and built(ox)[0] is not None, built(ox)[1])

# ⑨ 저장 · 열기
pth = os.path.join(tempfile.gettempdir(), "hutia_reedit2_test.hutia"); w.path = pth
w.file_save(); w.file_open(pth); app.processEvents()
oo = next(x for x in GU._gsd(w) if x["name"] == o["name"]); wo = next(x for x in GU._gsd(w) if x["name"] == ow["name"])
ok("저장 · 열기 뒤 회전 곡면(축 pick) · 감싸기 유지", oo["params"]["axis"] == "pick" and built(oo)[0] is not None and built(wo)[0] is not None, (oo["params"], built(wo)[1]))
w.close()
print(f"\n{sum(res)}/{len(res)} 통과 · {time.time() - t0:.1f}s")
sys.exit(0 if all(res) else 1)
