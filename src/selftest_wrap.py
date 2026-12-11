# 감싸기(곡선 · 곡면 · 새기기 · 돋우기) 자체 시험(조태산 2026-12-11) — HUTIA_SRC 에서 원본 src 를 찾는다
import math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for cand in [os.environ.get("HUTIA_SRC", ""), os.getcwd(), os.path.join(os.getcwd(), "src")]:
    if cand and os.path.exists(os.path.join(cand, "hutia_model.py")):
        sys.path.insert(1, cand); break
import numpy as np  # noqa: E402
import cadquery as cq  # noqa: E402
import hutia_model as M  # noqa: E402
from hutia_sketch import Sketch  # noqa: E402
import hutia_wrap as W  # noqa: E402
V = cq.Vector
res = []


def ok(n, c, m=""):
    res.append(bool(c)); print(("[PASS] " if c else "[FAIL] ") + n, m, flush=True)


cyl = cq.Workplane("XY").circle(30).extrude(60)
cf = next(f for f in cyl.val().Faces() if f.geomType() == "CYLINDER")
sq = cq.Wire.makePolygon([V(30, -5, 20), V(30, 5, 20), V(30, 5, 30), V(30, -5, 30)], close=True)

# 1) 곡선
rep = {}; c = W.wrap_curve(sq, cf, report=rep)
ok("원통 R30 에 10×10 사각 → 길이 40 그대로", abs(rep["length"] - 40) < 1e-6, rep)
ok("감은 선이 곡면 위(어긋남 < 0.001mm)", rep["dev"] < 1e-3, rep["dev"])
ok("닫힌 한 줄", rep["wires"] == 1 and c.IsClosed())
P = np.array([v.toTuple() for v in c.Vertices()])
ok("꼭짓점이 모두 반지름 30", np.allclose(np.hypot(P[:, 0], P[:, 1]), 30, atol=1e-6), np.hypot(P[:, 0], P[:, 1]))
ang = np.degrees(np.arctan2(P[:, 1], P[:, 0]))
ok("옆 10mm → 각 10/30 rad = 19.10°", abs((ang.max() - ang.min()) - math.degrees(10 / 30)) < 1e-4, round(ang.max() - ang.min(), 4))
# 띄우기 2mm → 반지름 32
c2 = W.wrap_curve(sq, cf, off=2.0)
P2 = np.array([v.toTuple() for v in c2.Vertices()])
ok("띄우기 2 → 반지름 32", np.allclose(np.hypot(P2[:, 0], P2[:, 1]), 32, atol=1e-6))
# 2) 원 하나(눈금 동그라미) · 선 여러 개(눈금 줄)
circ = cq.Edge.makeCircle(3, V(30, 0, 40), V(1, 0, 0))
rep = {}; W.wrap_curve(circ, cf, report=rep)
ok("원 R3 → 감아도 둘레 18.85(±0.01)", abs(rep["length"] - 2 * math.pi * 3) < 0.01, rep["length"])
ticks = [cq.Edge.makeLine(V(30, -4, z), V(30, 4, z)) for z in (10, 20, 30, 40, 50)]
rep = {}; out = W.wrap_curve(ticks, cf, report=rep)
ok("눈금 줄 5개 → 5줄, 각 8mm", rep["wires"] == 5 and abs(rep["length"] - 40) < 1e-6, rep)
# 3) 원뿔: 높이별 둘레 보존
cone = cq.Solid.makeCone(40, 25, 60)
kf = next(f for f in cone.Faces() if f.geomType() == "CONE")
rep = {}; W.wrap_curve(cq.Edge.makeLine(V(35, -10, 30), V(35, 10, 30)), kf, report=rep)
ok("원뿔(R40→25) 높이 30 가로 20mm → 길이 20", rep["kind"] == "원뿔" and abs(rep["length"] - 20) < 1e-6 and rep["dev"] < 1e-3, rep)
# 4) 회전면(스플라인 돔)
sp = cq.Wire.assembleEdges([cq.Edge.makeSpline([V(30, 0, 0), V(34, 0, 20), V(33, 0, 40), V(28, 0, 60)])])
from OCP.BRepPrimAPI import BRepPrimAPI_MakeRevol  # noqa: E402
from OCP.gp import gp_Ax1  # noqa: E402
rf = cq.Shape.cast(BRepPrimAPI_MakeRevol(sp.wrapped, gp_Ax1(), 2 * math.pi).Shape()).Faces()[0]
rep = {}; W.wrap_curve(cq.Edge.makeLine(V(34, -6, 30), V(34, 6, 30)), rf, report=rep)
ok("회전면(스플라인 단면)도 감김 · 곡면 위", rep["kind"] == "회전면" and rep["dev"] < 0.01 and abs(rep["length"] - 12) < 0.01, rep)
# 5) 곡면 조각 · 구멍
rep = {}; f = W.wrap_face(sq, cf, report=rep)
ok("감싸기 곡면: 10×10 → 넓이 100", abs(rep["area"] - 100) < 1e-6, rep)
hole = cq.Wire.makePolygon([V(30, -2, 23), V(30, 2, 23), V(30, 2, 27), V(30, -2, 27)], close=True)
rep = {}; W.wrap_face([(sq, [hole])], cf, report=rep)
ok("구멍 있는 모양 → 100 − 16 = 84", abs(rep["area"] - 84) < 1e-6, rep)
# 6) 입체
s = W.wrap_solid([(sq, [])], cf, -1, 0.2)
ok("새김 도구(−1~+0.2) 부피 = θ/2·(30.2²−29²)·10 = 118.4", s.isValid() and abs(s.Volume() - 118.4) < 1e-3, s.Volume())
dv = cyl.val().Volume() - cyl.cut(cq.Workplane(obj=s)).val().Volume()
ok("원통에서 1mm 새김 → 98.33 빠짐", abs(dv - 1 / 6 * (900 - 841) * 10) < 1e-3, dv)
try:
    W.Frame(next(f for f in cyl.val().Faces() if f.geomType() == "PLANE")); bad = None
except RuntimeError as e:
    bad = str(e)
ok("평면을 고르면 → 감을 수 없다는 안내", bad and "원통" in bad, bad)

# 7) 부품 작업 「감싸기 새기기」: 원통 컵 R30 h60 + YZ 기준면(x=30 접평면) 스케치 사각 → 새김 0.5 / 돋움 1
doc = M.new_doc(); doc["parts"] = []
p = M.new_part("컵"); doc["parts"].append(p)
M.new_feature(p, "pad", profile="circle", d=60.0, depth=60.0)
b0 = M.rebuild_doc(doc)[0][0]
dt = M.new_feature(p, "datum", base="YZ", offset=30.0)
sk = Sketch(); Q = [sk.point(-5, 20), sk.point(5, 20), sk.point(5, 30), sk.point(-5, 30)]
for i in range(4):
    sk.line_pts(Q[i], Q[(i + 1) % 4])
s_ = M.new_feature(p, "sketch", plane=dt["id"], sk=sk.to_dict())
b1 = M.rebuild_doc(doc)[0][0]
fi = next(i for i, f in enumerate(b1[0].val().Faces()) if f.geomType() == "CYLINDER")
v0 = b1[0].val().Volume()
f = W.add_emboss(p, b1[0], fi, s_["id"], depth=0.5)
b = M.rebuild_doc(doc)[0][0]
err = " / ".join(map(str, b[1].values()))
dv = v0 - b[0].val().Volume()
exp = 0.5 * (10 / 30) * (900 - 29.5 ** 2) * 10
ok("부품 작업 「감싸기 새기기」 0.5mm → 이론 부피만큼 빠짐", not err and abs(dv - exp) < 0.01, (round(dv, 4), round(exp, 4), err))
ok("작업 이름 · 파냄", f["name"].startswith("감싸기 새기기") and f["op"] == "cut", f["name"])
f["op"] = "union"; f["params"]["depth"] = 1.0
b = M.rebuild_doc(doc)[0][0]
dv = b[0].val().Volume() - v0
exp = 0.5 * (10 / 30) * (31 ** 2 - 900) * 10
ok("돋우기(union) 1mm → 이론 부피만큼 더해짐", abs(dv - exp) < 0.01, (round(dv, 4), round(exp, 4)))
f["op"] = "cut"; f["params"]["depth"] = "=dd"; doc["params"] = [{"name": "dd", "expr": "0.5"}]
b = M.rebuild_doc(doc)[0][0]
ok("깊이에 식(=dd)", not b[1] and abs((v0 - b[0].val().Volume()) - 0.5 * (10 / 30) * (900 - 29.5 ** 2) * 10) < 0.01, b[1])
# 앞 지름을 바꿔도(면 참조가 따라감) 다시 만들어짐
p["features"][0]["params"]["d"] = 70.0
b = M.rebuild_doc(doc)[0][0]
ok("컵 지름 60→70 바꿔도 다시 만들어짐(면 참조 따라감)", b[0] is not None and not b[1], b[1])
print(f"\n{sum(res)}/{len(res)} 통과")
sys.exit(0 if all(res) else 1)
