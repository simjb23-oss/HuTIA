"""곡면 트림 풀기 · 법칙 · 전개 단추 시험(김춘배 2026-12-11) — 실제 창. STEP 으로 넣은 면 · 선을 골라 패널 단추로 만든다."""
import os, sys, time, math, tempfile
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication.instance() or QApplication(sys.argv)
import cadquery as cq
import hutia_app as A
import hutia_gsd_ui as GU
import hutia_gsd_more7 as X
QMessageBox.warning = staticmethod(lambda *a, **k: None); QMessageBox.information = staticmethod(lambda *a, **k: None)
res = []
def ok(name, cond, info=""):
    res.append(bool(cond)); print(("통과 " if cond else "실패 ") + name, info)
t0 = time.time()
tmp = tempfile.gettempdir()
def step(name, shape):
    p = os.path.join(tmp, f"hutia_more7_{name}.step"); cq.exporters.export(cq.Workplane().add(shape), p); return p

plate = cq.Face.makeFromWires(cq.Workplane("XY").rect(100, 60).val(), [cq.Workplane("XY").circle(10).val()])
cyl = cq.Workplane("XY").circle(30).extrude(80).val()
ring = cq.Wire.makeCircle(10, cq.Vector(0, 0, 0), cq.Vector(0, 0, 1))
path = cq.Wire.assembleEdges([cq.Edge.makeLine(cq.Vector(0, 0, 0), cq.Vector(0, 0, 100))])
diag = cq.Wire.assembleEdges([cq.Edge.makeLine(cq.Vector(30, -40, 10), cq.Vector(30, 60, 70))])
arc = cq.Wire.assembleEdges([cq.Edge.makeCircle(15, angle1=0, angle2=90)])

w = A.Hutia(); w.testing = True; w.show(); app.processEvents()
X.install(w)
pn = w.gsd_panel
ok("패널 단추 5개(고치기 1 · 만들기 4)", all(k in pn.btn for k in X.NAMES) and pn.btn["untrim"].text() == "트림 풀기")
ok("고치기 메뉴 항목", all(X.NAMES[k] + "…" in w.gsd_tb_actions for k in X.NAMES))
GU.show_panel(w)
ids = {}
for nm, sh in (("plate", plate), ("cyl", cyl), ("ring", ring), ("path", path), ("diag", diag), ("arc", arc)):
    o = GU.add_op(w, "import", [], {"path": step(nm, sh)}); app.processEvents(); ids[nm] = o["id"]
ok("모양 6개 넣기", all(w.gsd_built[i][0] is not None for i in ids.values()))
built = lambda k: w.gsd_built[ids[k]][0]
cyl_face = next(i for i, f in enumerate(built("cyl").Faces()) if f.geomType() == "CYLINDER")

def press(op, sel, ans=None):
    w.sel_items = []; w.gsd_sel = sel; w._more7_answer = ans or {}
    n = len(GU._gsd(w)); pn.btn[op].click(); app.processEvents()
    if len(GU._gsd(w)) == n:
        return None, None, pn.report.text()
    o = GU._gsd(w)[-1]; s, msg = w.gsd_built[o["id"]]; return o, s, msg

o, s, msg = press("untrim", [])
ok("고른 것 없이 누르면 안내만", o is None and "트림 풀기" in msg, msg)
o, s, msg = press("untrim", [(ids["plate"], "face", 0)])
ok("트림 풀기(구멍 면) → 넓이 6000", o is not None and o["op"] == "untrim" and abs(s.Area() - 6000) < 1e-3, msg)
o, s, msg = press("untrim", [(ids["arc"], "edge", 0)])
ok("트림 풀기(원호) → 온 원", s is not None and abs(s.Length() - 2 * math.pi * 15) < 1e-6, msg)
o, s, msg = press("law_offset", [(ids["plate"], "face", 0)], {"d0": 2, "d1": 10})
ok("법칙 띄우기 → 트리 작업 · 곡면", o is not None and o["name"].startswith("법칙 띄우기") and isinstance(s, cq.Face), msg)
zs = sorted(v.Z for v in s.Vertices())
ok("띄운 높이 2 ~ 10 mm", abs(zs[0] - 2) < 1e-3 and abs(zs[-1] - 10) < 1e-3, f"{zs[0]:.3f} ~ {zs[-1]:.3f}")
pn.edit(o["id"], {"d1": 20.0}); app.processEvents()
s2, msg2 = w.gsd_built[o["id"]]
ok("값 고치기(끝 20) → 다시 계산", abs(max(v.Z for v in s2.Vertices()) - 20) < 1e-3, msg2)
o, s, msg = press("law_sweep", [(ids["ring"], "edge", 0), (ids["path"], "edge", 0)], {"s0": 1, "s1": 0.5})
Vf = math.pi * 100 / 3 * (100 + 50 + 25)
ok("법칙 쓸기 → 원뿔대 입체 부피", isinstance(s, cq.Solid) and abs(s.Volume() - Vf) / Vf < 0.003, msg)
o, s, msg = press("law_sweep", [(ids["ring"], "edge", 0), (ids["path"], "edge", 0)], {"s0": 1, "s1": 1, "law": "const", "tw0": 0, "tw1": 0, "solid": False})
ok("법칙 쓸기(껍질로) → 곡면", s is not None and not isinstance(s, cq.Solid), msg)
o, s, msg = press("law_draft", [(ids["ring"], "edge", 0)], {"height": 30, "ang0": 10, "ang1": 10, "law": "const"})
rt = math.hypot(*s.positionAt(0.3, 1).toTuple()[:2]) if s is not None else 0
ok("법칙 구배 곡면 10° → 위 반지름 15.29", abs(rt - (10 + 30 * math.tan(math.radians(10)))) < 0.01, msg)
o, s, msg = press("develop", [(ids["diag"], "edge", 0), (ids["cyl"], "face", cyl_face)])
ok("전개(감기) → 원통 위 나선, 길이 그대로", s is not None and abs(s.Length() - 116.619) < 0.01, msg)
o2, s2, msg2 = press("develop", [(o["id"], "edge", 0), (ids["cyl"], "face", cyl_face)], {"unroll": True})
ok("감은 곡선 다시 펴기 → 곧은 선(끝점 거리 = 길이)", s2 is not None and abs(s2.startPoint().sub(s2.endPoint()).Length - 116.619) < 0.05, msg2)
o, s, msg = press("develop", [(ids["diag"], "edge", 0), (ids["plate"], "face", 0)])
ok("평면에 감기 → 작업은 생기지만 빨간 오류(모양 없음)", s is None and "원통" in msg, msg)
w.close()
print(f"\n{sum(res)}/{len(res)} 통과 · {time.time() - t0:.1f}s")
sys.exit(0 if all(res) else 1)
