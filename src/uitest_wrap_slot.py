"""회전 곡면 · 감싸기 · 슬롯 화면 시험(조태산 2026-12-11) — 실제 창을 띄우고 메뉴 · 단추 함수로 만든다.
원본 src 에서: python uitest_wrap_slot.py  (공유본에서 돌릴 땐 HUTIA_SHARE 를 준다)"""
import os, sys, time, math
_paths = [p for p in os.environ.get("HUTIA_PATHS", "").split(";") if p]
if os.environ.get("HUTIA_SHARE"):
    S = os.environ["HUTIA_SHARE"]; _paths.append(os.path.join(S, "hu-cad", "src"))
    for root, ds, fs in os.walk(os.path.join(S, "work")):
        ds[:] = [x for x in ds if not x.startswith(("__", ".", "venv", "out"))]
        if any(f.endswith(".py") for f in fs):
            _paths.append(root)
for d in reversed(_paths):
    sys.path.insert(0, d)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_revsurf as RS, hutia_wrap as WR, hutia_slot as SL   # 앱보다 먼저 — 새 판 모듈이 쓰이게
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication.instance() or QApplication(sys.argv)
import hutia_app as A
import hutia_model as M
import hutia_gsd_ui as GU
from hutia_sketch import Sketch
QMessageBox.warning = staticmethod(lambda *a, **k: None); QMessageBox.information = staticmethod(lambda *a, **k: None)
res = []


def ok(name, cond, info=""):
    res.append(bool(cond)); print(("통과 " if cond else "실패 ") + name, info, flush=True)


def errs():
    return " / ".join(map(str, w.built[0][1].values()))


t0 = time.time()
w = A.Hutia(); w.show(); app.processEvents()
for mod in (RS, WR, SL):
    mod.install(w); mod.install(w)   # 두 번 불러도 한 번만
make_names = [a.text() for a in w.gsd_make_menu.actions()]
wire_names = [a.text() for a in w.gsd_wire_menu.actions()]
ok("곡면 「만들기」 메뉴에 회전 곡면(한 번)", make_names.count("회전 곡면") == 1, make_names[-3:])
ok("「선 · 점 · 평면」 메뉴에 감싸기 곡선(한 번)", wire_names.count("감싸기 곡선") == 1, wire_names[-3:])
keys = [k for _, k in w.tool_btns]
ok("부품 작업대에 [슬롯] · [감싸기 새기기] 단추(한 번씩)", keys.count("slot") == 1 and keys.count("wrap_emboss") == 1)

# 문서: 컵 원통 R30 h60 + 단면 스케치(XZ, r=20 세로선)
doc = M.new_doc(); doc["parts"] = []
p = M.new_part("컵"); doc["parts"].append(p)
M.new_feature(p, "pad", profile="circle", d=60.0, depth=60.0)
sk = Sketch(); sk.line(20, 0, 20, 50)
s_rev = M.new_feature(p, "sketch", plane="XZ", sk=sk.to_dict())
w.doc = doc; w.cur_part = 0; w.rebuild_all(); app.processEvents()
v_cup = w.built[0][0].val().Volume()
ok("컵 원통 만들어짐", abs(v_cup - math.pi * 900 * 60) < 1e-3, round(v_cup, 2))

# ① 회전 곡면: 고른 선 없음 → 가장 최근 스케치 + 스케치 축(V)
w.sel_items = []; w.gsd_sel = []; w.gsd_pos = {}
w._extra_answer = {"axis": "sketch", "sketch_axis": "V", "angle1": 360.0, "angle2": 0.0}
o = w.gsd_revsurf(); app.processEvents()
b = w.gsd_built.get(o["id"], (None, "?"))
area = b[0].Area() if b[0] is not None else 0
ok("회전 곡면(스케치 단면 · 스케치 세로축) → 2π·20·50", abs(area - 2 * math.pi * 20 * 50) < 1e-2, b[1])
ok("곡면 작업 목록에 「회전 곡면.n」", o["name"].startswith("회전 곡면") and any(x["id"] == o["id"] for x in w.doc["gsd"]), o["name"])
o["params"].update(angle1=90.0, angle2=30.0); w.refresh_view(); app.processEvents()
b = w.gsd_built.get(o["id"], (None, "?"))
ok("값 고치기(90 + 30) → 넓이 1/3", b[0] is not None and abs(b[0].Area() - 2 * math.pi * 20 * 50 / 3) < 1e-2, b[1])
sk2 = Sketch(); sk2.line(25, 0, 25, 50)
p["features"][1]["params"]["sk"] = sk2.to_dict()
w.rebuild_all(); w.refresh_view(); app.processEvents()
b = w.gsd_built.get(o["id"], (None, "?"))
ok("스케치를 고치면 회전 곡면도 따라 바뀜(r 25)", b[0] is not None and abs(b[0].Area() - 2 * math.pi * 25 * 50 / 3) < 1e-2, b[1])
ed = [i for i, e in enumerate(b[0].Edges()) if e.geomType() == "LINE"]
w._extra_answer = {"axis": "Z", "angle1": 360.0, "angle2": 0.0}
w.sel_items = []; w.gsd_sel = [(o["id"], "edge", ed[0])]; w.gsd_seq = {}
o2 = w.gsd_revsurf(); app.processEvents()
b2 = w.gsd_built.get(o2["id"], (None, "?"))
ok("곡면 세트의 선을 골라 Z 축 360° → 원통 옆면", b2[0] is not None and abs(b2[0].Area() - 2 * math.pi * 25 * 50) < 1e-2, b2[1])

# ② 감싸기 곡선: 3D 원(R3, 중심 (30,0,40), 법선 X) → 컵 옆면
w.sel_items = []; w.gsd_sel = []; w.gsd_pos = {}
oc = GU.add_op(w, "circle3d", [], {"center": (30, 0, 40), "normal": (1, 0, 0), "radius": 3.0})
fi = next(i for i, f in enumerate(w.built[0][0].val().Faces()) if f.geomType() == "CYLINDER")
w.gsd_sel = [(oc["id"], "edge", 0)]; w.sel_items = [(0, "face", fi)]; w.gsd_seq = {}
w._extra_answer = {"off": 0.0, "surface": False}
ow = w.gsd_wrap(); app.processEvents()
b = w.gsd_built.get(ow["id"], (None, "?"))
ok("감싸기 곡선: 원 R3 → 컵 옆면에 감김(둘레 18.85)", b[0] is not None and abs(sum(e.Length() for e in b[0].Edges()) - 2 * math.pi * 3) < 0.01, b[1])
ok("보고에 원통 · 어긋남(mm)", "원통" in b[1] and "어긋남" in b[1], b[1])
w.gsd_sel = [(oc["id"], "edge", 0)]; w.sel_items = [(0, "face", fi)]
w._extra_answer = {"off": 0.0, "surface": True}
ow2 = w.gsd_wrap(); app.processEvents()
b = w.gsd_built.get(ow2["id"], (None, "?"))
ok("감싸기 곡면: 닫힌 원 → 곡면 조각(넓이 ≈ 28.27)", b[0] is not None and abs(b[0].Area() - math.pi * 9) < 0.05, b[1])
w.gsd_sel = []; w.sel_items = []
ok("감싸기: 아무것도 안 고르면 안내만", w.gsd_wrap() is None and "감싸기" in w.statusBar().currentMessage())

# ② 감싸기 새기기(부품 단추): YZ+30 접평면 스케치 10×10 → 0.5mm 새김
p = w.doc["parts"][0]
dt = M.new_feature(p, "datum", base="YZ", offset=30.0)
sk = Sketch(); Q = [sk.point(-5, 20), sk.point(5, 20), sk.point(5, 30), sk.point(-5, 30)]
for i in range(4):
    sk.line_pts(Q[i], Q[(i + 1) % 4])
s_emb = M.new_feature(p, "sketch", plane=dt["id"], sk=sk.to_dict())
w.rebuild_all(); app.processEvents()
v0 = w.built[0][0].val().Volume()
fi = next(i for i, f in enumerate(w.built[0][0].val().Faces()) if f.geomType() == "CYLINDER")
w.sel_items = [(0, "face", fi)]
w._extra_answer = {"sketch": s_emb["id"], "depth": 0.5, "emboss": False}
f = w.add_wrap_emboss(); app.processEvents()
dv = v0 - w.built[0][0].val().Volume()
exp = 0.5 * (10 / 30) * (900 - 29.5 ** 2) * 10
ok("감싸기 새기기 0.5mm → 이론 부피만큼 빠짐", f is not None and abs(dv - exp) < 0.01 and not errs(), (round(dv, 4), round(exp, 4), errs()))
f["op"] = "union"; f["params"]["depth"] = 1.0; w.rebuild_all(); app.processEvents()
dv = w.built[0][0].val().Volume() - v0
ok("돋우기로 바꿔 1mm → 이론 부피만큼 더해짐", abs(dv - 0.5 * (10 / 30) * (961 - 900) * 10) < 0.01, round(dv, 4))
w.sel_items = []
ok("감싸기 새기기: 면을 안 고르면 안내만", w.add_wrap_emboss() is None and "감싸기 새기기" in w.statusBar().currentMessage())
p["features"].remove(f); w.rebuild_all(); app.processEvents()

# ③ 슬롯(부품 단추): 윗면(XY+60) 가로선 40 → 폭 6 · 깊이 3 각진 홈
dt2 = M.new_feature(p, "datum", base="XY", offset=60.0)
sk = Sketch(); sk.line(-20, 0, 20, 0)
s_path = M.new_feature(p, "sketch", plane=dt2["id"], sk=sk.to_dict())
w.rebuild_all(); app.processEvents()
v0 = w.built[0][0].val().Volume()
w._extra_answer = {"path": s_path["id"], "profile": "", "shape": "rect", "w": 6.0, "depth": 3.0, "reverse": False, "op": False}
f = w.add_slot(); app.processEvents()
dv = v0 - w.built[0][0].val().Volume()
ok("슬롯 단추: 길 40 · 폭 6 · 깊이 3 → 720 빠짐", f is not None and abs(dv - 720) < 0.5 and not errs(), (round(dv, 3), errs()))
ok("작업 「슬롯.1」(파냄)", f["name"] == "슬롯.1" and f["op"] == "cut", f["name"])
f["params"].update(shape="round"); w.rebuild_all(); app.processEvents()
dv = v0 - w.built[0][0].val().Volume()
ok("둥근 바닥으로 고치면 → 40 × 반원(14.14) = 565.49", abs(dv - 40 * math.pi * 9 / 2) < 0.5, round(dv, 3))
w._extra_answer = {"path": s_path["id"], "profile": "", "shape": "rect", "w": 4.0, "depth": 2.0, "reverse": True, "op": True}
f2 = w.add_slot(); app.processEvents()
ok("덧붙이기(리브)로 고르면 op union · 이름 리브", f2["op"] == "union" and f2["name"].startswith("리브") and not errs(), (f2["name"], errs()))

# 저장 · 열기 뒤에도 그대로
import tempfile
fn = os.path.join(tempfile.gettempdir(), "uitest_wrap_slot.hutia")
M.save(w.doc, fn)   # 앱 [저장]은 파일 창을 띄우므로 같은 저장 함수를 바로 부른다
w.file_open(fn); app.processEvents()
types = [g["type"] for g in w.doc["parts"][0]["features"]]
ops = [x["op"] for x in w.doc.get("gsd", [])]
ok("저장 · 열기 뒤 슬롯 · 회전 곡면 · 감싸기 남음", "slot" in types and "revsurf" in ops and "wrap" in ops and not errs(), (types, ops, errs()))
okb = all(w.gsd_built.get(x["id"], (None,))[0] is not None for x in w.doc["gsd"] if x["op"] in ("revsurf", "wrap"))
ok("열고 난 뒤 곡면 작업도 다시 계산됨", okb, [(x["op"], w.gsd_built.get(x["id"], (None, "?"))[1]) for x in w.doc["gsd"]])
for _ in range(20):
    app.processEvents(); time.sleep(0.05)
print(f"\n{sum(res)}/{len(res)} 통과 · {time.time() - t0:.1f}s")
sys.exit(0 if all(res) else 1)
