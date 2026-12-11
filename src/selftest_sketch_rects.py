# 중심 사각형 · 기운 사각형 시험(조태산) — python selftest_sketch_rects.py  (HUTIA_SRC 에서 hutia_sketch.py 를 찾는다)
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for cand in [os.environ.get("HUTIA_SRC", ""), os.getcwd(), os.path.join(os.getcwd(), "src")]:
    if cand and os.path.exists(os.path.join(cand, "hutia_sketch.py")):
        sys.path.insert(0, cand)
        break
from hutia_sketch import Sketch  # noqa: E402
import hutia_sketch_rects  # noqa: E402,F401

res = []


def ok(n, c, m=""):
    res.append(bool(c)); print(("[PASS] " if c else "[FAIL] ") + n, m)


def area(pts):
    return 0.5 * sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))


def is_rect(sk, r, w, h, tol=1e-6):
    P = [sk.pts[p] for p in r["points"]]
    L = [math.dist(P[k], P[(k + 1) % 4]) for k in range(4)]
    dots = [((P[(k + 1) % 4][0] - P[k][0]) * (P[(k + 2) % 4][0] - P[(k + 1) % 4][0]) +
             (P[(k + 1) % 4][1] - P[k][1]) * (P[(k + 2) % 4][1] - P[(k + 1) % 4][1])) for k in range(4)]
    return (abs(L[0] - w) < tol and abs(L[2] - w) < tol and abs(L[1] - h) < tol and abs(L[3] - h) < tol
            and max(abs(d) for d in dots) < tol and area(sk.loop(r["lines"])) > 0)


def set_len(sk, line, v):
    sk.cons = [("length", c[1], float(v)) if c[0] == "length" and c[1] == line else c for c in sk.cons]


# 1. 중심 사각형(수평)
sk = Sketch(); r = sk.center_rect(10, 5, 40, 20)
okk, err = sk.solve()
ok("center_rect: solves", okk, err)
ok("center_rect: 40x20 rectangle, CCW", is_rect(sk, r, 40, 20))
c = sk.pts[r["center"]]; P = [sk.pts[p] for p in r["points"]]
ok("center_rect: center at diagonal middle", math.dist(c, ((P[0][0] + P[2][0]) / 2, (P[0][1] + P[2][1]) / 2)) < 1e-9 and math.dist(c, (10, 5)) < 1e-6)
ok("center_rect: edges horizontal/vertical", abs(P[1][1] - P[0][1]) < 1e-9 and abs(P[2][0] - P[1][0]) < 1e-9)
ok("center_rect: dof 2 (center free)", sk.dof() == 2, sk.dof())
sk.add("x", r["center"], 0).add("y", r["center"], 0)
sk.solve()
ok("center_rect + center x,y: fully constrained", sk.dof() == 0 and sk.analyze()["state"] == "full", sk.analyze()["state"])
set_len(sk, r["lines"][0], 60); sk.solve(); P = [sk.pts[p] for p in r["points"]]
ok("center_rect: width 40->60 grows both sides", is_rect(sk, r, 60, 20, 1e-4) and abs(P[0][0] + 30) < 1e-5 and abs(P[1][0] - 30) < 1e-5, P)  # 풀이기 허용 오차 1e-6 안팎

# 2. 중심 기운 사각형(30°)
sk = Sketch(); r = sk.center_rect(0, 0, 30, 12, angle=30)
okk, _ = sk.solve(); P = [sk.pts[p] for p in r["points"]]
ang = math.degrees(math.atan2(P[1][1] - P[0][1], P[1][0] - P[0][0]))
ok("center_rect 30deg: rectangle and angle kept", okk and is_rect(sk, r, 30, 12) and abs(ang - 30) < 1e-4, ang)
ok("center_rect 30deg: dof 3 (center + turn)", sk.dof() == 3, sk.dof())
ref = sk.line(0, 0, 10, 0); sk.fix(sk.lines[ref][0]).fix(sk.lines[ref][1])
sk.add("angle", ref, r["lines"][0], 45.0).add("x", r["center"], 5).add("y", r["center"], -2)
okk, _ = sk.solve(); P = [sk.pts[p] for p in r["points"]]
ang = math.degrees(math.atan2(P[1][1] - P[0][1], P[1][0] - P[0][0]))
ok("center_rect 30->45deg with angle dim: full + rect", okk and sk.dof() == 0 and is_rect(sk, r, 30, 12) and abs(ang - 45) < 1e-4, (sk.dof(), ang))

# 3. 기운(3점) 사각형
sk = Sketch(); r = sk.rect3(0, 0, 30, 40, -8, 10)   # 첫 변 길이 50
nx, ny = -40 / 50, 30 / 50; h = -8 * nx + 10 * ny
okk, _ = sk.solve()
ok("rect3: solves, 50 x h rectangle CCW", okk and is_rect(sk, r, 50, h), h)
ok("rect3: first edge stays on given points", math.dist(sk.pts[r["points"][0]], (0, 0)) < 1e-6 and math.dist(sk.pts[r["points"][1]], (30, 40)) < 1e-6)
ok("rect3: dof 3 (place + turn)", sk.dof() == 3, sk.dof())
set_len(sk, r["lines"][1], 20); okk, _ = sk.solve()
ok("rect3: height -> 20 follows", okk and is_rect(sk, r, 50, 20))
sk = Sketch(); r = sk.rect3(0, 0, 20, 0, 5, -7)       # 셋째 점이 아래쪽
okk, _ = sk.solve(); ys = sorted(sk.pts[p][1] for p in r["points"])
ok("rect3: third point below -> box below, still CCW", okk and is_rect(sk, r, 20, 7) and abs(ys[0] + 7) < 1e-6 and abs(ys[-1]) < 1e-6, ys)
sk = Sketch(); r = sk.rect3(0, 0, 20, 0, 5, 7, dims=False)
ok("rect3 dims=False: dof 5", sk.dof() == 5, sk.dof())

# 4. 잘못된 입력
for name, f in [("center_rect w=0", lambda: Sketch().center_rect(0, 0, 0, 5)),
                ("rect3 same points", lambda: Sketch().rect3(1, 1, 1, 1, 3, 3)),
                ("rect3 third on line", lambda: Sketch().rect3(0, 0, 10, 0, 5, 0))]:
    try:
        f(); ok(name + ": error", False)
    except ValueError as e:
        ok(name + ": clear error", True, str(e))

# 5. 저장 · 불러오기 후에도 같은 모양
sk = Sketch(); r = sk.center_rect(3, 4, 16, 9, angle=15); sk.solve()
sk2 = Sketch.from_dict(sk.to_dict()); sk2.solve()
ok("to_dict/from_dict keeps rect", all(math.dist(a, b) < 1e-6 for a, b in zip(sk.pts, sk2.pts)) and sk2.dof() == sk.dof())

# 6. 돌출까지(cadquery 있으면)
try:
    import cadquery as cq
    sk = Sketch(); r = sk.rect3(0, 0, 30, 40, -8, 10); sk.solve()
    v = cq.Workplane("XY").polyline(sk.loop(r["lines"])).close().extrude(5).val().Volume()
    ok("rect3 -> extrude 5: volume = 50*h*5", abs(v - 50 * h * 5) < 1e-6 * v, v)
except ImportError:
    ok("extrude (skip: cadquery 없음)", True)

print(f"\n{sum(res)}/{len(res)} passed")
sys.exit(0 if all(res) else 1)
