# 3D 코너 시험(조태산) — python selftest_corner3d.py  (HUTIA_SRC 에서 hutia_gsd.py 를 찾는다)
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for cand in [os.environ.get("HUTIA_SRC", ""), os.getcwd(), os.path.join(os.getcwd(), "src")]:
    if cand and os.path.exists(os.path.join(cand, "hutia_gsd.py")):
        sys.path.insert(0, cand)
        break
import numpy as np  # noqa: E402
import cadquery as cq  # noqa: E402
import hutia_corner3d as K  # noqa: E402

res = []
V = cq.Vector


def ok(n, c, m=""):
    res.append(bool(c)); print(("[PASS] " if c else "[FAIL] ") + n, m)


def raises(fn):
    try:
        fn()
    except RuntimeError:
        return True
    return False


def near(a, b, t=1e-6):
    return np.linalg.norm(np.asarray(a, float) - np.asarray(b, float)) < t


def on(e, p, t=1e-5):
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
    from OCP.gp import gp_Pnt
    d = BRepExtrema_DistShapeShape(BRepBuilderAPI_MakeVertex(gp_Pnt(*p)).Vertex(), e.wrapped); return d.Value() < t


# 1. 직각 두 선
L1 = cq.Edge.makeLine(V(0, 0, 0), V(50, 0, 0)); L2 = cq.Edge.makeLine(V(0, 0, 0), V(0, 50, 0))
r = K.corner3d(L1, L2, 10)
ok("직각: 가운데 (10,10) · 끝점 (10,0) · (0,10)", near(r["center"], (10, 10, 0)) and near(r["p1"], (10, 0, 0)) and near(r["p2"], (0, 10, 0)), r["center"])
ok("직각: 호 길이 = 5π", abs(r["arc"].Length() - 5 * math.pi) < 1e-6)
ok("직각: 잘린 선 + 호 = 40 + 40 + 5π, 이어진 선", abs(r["wire"].Length() - (80 + 5 * math.pi)) < 1e-6 and len(r["wire"].Edges()) == 3, r["wire"].Length())
ok("직각: 접선 어긋남 0", r["err"] < 1e-6, r["err"])
# 2. 60도
L3 = cq.Edge.makeLine(V(0, 0, 0), V(50 * math.cos(math.radians(60)), 50 * math.sin(math.radians(60)), 0))
r = K.corner3d(L1, L3, 5)
t = 5 / math.tan(math.radians(30))
ok("60°: 접점이 꼭짓점에서 R/tan30 거리", abs(np.linalg.norm(r["p1"]) - t) < 1e-6 and abs(np.linalg.norm(r["p2"]) - t) < 1e-6)
# 3. 엇갈린(X) 두 선 → 긴 가지 쪽
X1 = cq.Edge.makeLine(V(-20, 0, 0), V(60, 0, 0)); X2 = cq.Edge.makeLine(V(0, -20, 0), V(0, 60, 0))
r = K.corner3d(X1, X2, 8)
ok("엇갈린 선: 긴 가지(+x, +y) 사이에 코너", near(r["center"], (8, 8, 0)), r["center"])
# 4. 선 + 호(한 평면)
arc = cq.Edge.makeThreePointArc(V(30, 0, 0), V(0, 30, 0), V(-30, 0, 0)); ln = cq.Edge.makeLine(V(10, 0, 0), V(10, 60, 0))
r = K.corner3d(arc, ln, 4)
C = np.array(r["center"])
ok("선 + 호: 가운데가 선에서 R, 원에서 R 떨어짐", abs(abs(C[0] - 10) - 4) < 1e-6 and min(abs(np.hypot(C[0], C[1]) - 34), abs(np.hypot(C[0], C[1]) - 26)) < 1e-6, C)
ok("선 + 호: 끝점이 두 곡선 위 · 접선 맞음", on(arc, r["p1"]) and on(ln, r["p2"]) and r["err"] < 1e-3, r["err"])
# 5. 기울어진 평면 위(3D 공간)
R3 = np.array([[1, 0, 0], [0, math.cos(0.7), -math.sin(0.7)], [0, math.sin(0.7), math.cos(0.7)]])
T = lambda p: V(*(R3 @ np.asarray(p, float) + (5, -3, 12)))  # noqa: E731
r = K.corner3d(cq.Edge.makeLine(T((0, 0, 0)), T((50, 0, 0))), cq.Edge.makeLine(T((0, 0, 0)), T((0, 50, 0))), 10)
ok("돌리고 옮긴 직각: 가운데 위치 그대로 따라감", near(r["center"], T((10, 10, 0)).toTuple()))
# 6. 한 평면에 없는 곡선(선 + YZ 평면 위 휘는 스플라인)
sp = cq.Edge.makeSpline([V(0, 0, 0), V(0, 20, 1), V(0, 40, 5)])
r = K.corner3d(L1, sp, 6)
ok("평면 밖 곡선: 끝점이 두 곡선 위 · 접선 어긋남 1° 안", on(L1, r["p1"]) and on(sp, r["p2"]) and r["err"] < 1.0, (r["err"], r["p2"]))
ok("평면 밖 곡선: 호 반지름 6(2% 안)", abs(np.linalg.norm(np.array(r["p1"]) - r["center"]) - 6) < 0.12 and abs(np.linalg.norm(np.array(r["p2"]) - r["center"]) - 6) < 0.12)
ok("평면 밖 곡선: 잘린 선 + 호가 이어짐", r["wire"].IsClosed() is False and len(r["wire"].Edges()) == 3)
# 7. 오류
ok("오류: 반지름 0", raises(lambda: K.corner3d(L1, L2, 0)))
ok("오류: 반지름이 너무 큼", raises(lambda: K.corner3d(L1, L2, 80)))
ok("오류: 나란한 선", raises(lambda: K.corner3d(L1, cq.Edge.makeLine(V(0, 5, 0), V(50, 5, 0)), 2)))
ok("오류: 여러 토막 선", raises(lambda: K.corner3d(cq.Wire.makePolygon([V(0, 0, 0), V(10, 0, 0), V(10, 10, 0)]), L2, 2)))
r = K.corner3d(cq.Wire.assembleEdges([L1]), L2, 10, trim=False)
ok("한 토막 Wire 도 됨 · trim=False 면 wire 없음", "wire" not in r and near(r["center"], (10, 10, 0)))
import hutia_gsd as G  # noqa: E402
ok("hutia_gsd.corner3d 로도 부를 수 있음", G.corner3d is K.corner3d)

print(f"\n{sum(res)}/{len(res)} 통과")
sys.exit(0 if all(res) else 1)
