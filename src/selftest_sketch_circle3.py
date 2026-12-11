# 세 점 원 · 세 점 호 시험(조태산) — python selftest_sketch_circle3.py  (HUTIA_SRC 에서 hutia_sketch.py 를 찾는다)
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
import hutia_sketch_circle3  # noqa: E402,F401

res = []


def ok(n, c, m=""):
    res.append(bool(c)); print(("[PASS] " if c else "[FAIL] ") + n, m)


def on(sk, r, p, tol=1e-6):
    c = sk.pts[r["center"]]; R = sk.circles[r["circle"]][1]
    return abs(math.dist(sk.pts[p], c) - R) < tol


# 1. 세 점 원
sk = Sketch(); r = sk.circle3(10, 0, 0, 10, -10, 0)
okk, _ = sk.solve()
ok("circle3: center (0,0) r 10", okk and math.dist(sk.pts[r["center"]], (0, 0)) < 1e-9 and abs(sk.circles[r["circle"]][1] - 10) < 1e-9)
ok("circle3: three points on circle", all(on(sk, r, p) for p in r["points"]))
ok("circle3: dof 6 (three free points)", sk.dof() == 6, sk.dof())
sk.fix(r["points"][0]).fix(r["points"][1]); sk.add("x", r["points"][2], -6).add("y", r["points"][2], 8)
okk, _ = sk.solve()
ok("circle3: move third point → circle follows", okk and all(on(sk, r, p) for p in r["points"]) and sk.dof() == 0,
   (sk.pts[r["center"]], sk.circles[r["circle"]][1]))
sk = Sketch(); r = sk.circle3(1.3, 2.1, 7.7, -3.2, 4.4, 9.9); sk.solve()
ok("circle3: odd points", all(on(sk, r, p) for p in r["points"]))
sk = Sketch(); r = sk.circle3(0, 0, 40, 30, 80, 0)
ln = sk.line(-20, -10, 120, -10); sk.add("tangent", ln, r["circle"]); okk, _ = sk.solve()
ok("circle3: works with other constraints (tangent)", okk and all(on(sk, r, p) for p in r["points"]))

# 2. 세 점 호
sk = Sketch(); r = sk.arc3(10, 0, 0, 10, -10, 0)     # 반시계로 찍음 → 그대로
ci, a, b = sk.arcs[r["arc"]]
ok("arc3 CCW pick: start=first, end=third", a == r["points"][0] and b == r["points"][2])
sk = Sketch(); r = sk.arc3(-10, 0, 0, 10, 10, 0)     # 시계로 찍음 → 뒤집어 저장, 위쪽 반원 그대로
ci, a, b = sk.arcs[r["arc"]]; sk.solve()
ok("arc3 CW pick: stored reversed (still through middle)", a == r["points"][2] and b == r["points"][0])
sk = Sketch(); r = sk.arc3(10, 0, 0, -10, 0, 10)     # 270° 큰 호(아래로 돌아 위로)
ci, a, b = sk.arcs[r["arc"]]
pa, pb = sk.pts[a], sk.pts[b]; c = sk.pts[r["center"]]
span = (math.atan2(pb[1] - c[1], pb[0] - c[0]) - math.atan2(pa[1] - c[1], pa[0] - c[0])) % (2 * math.pi)
ok("arc3 big arc: span 270°", abs(math.degrees(span) - 270) < 1e-6, math.degrees(span))
sk.add("radius", ci, 15.0); okk, _ = sk.solve()
ok("arc3: radius dim drives all three points", okk and all(on(sk, r, p) for p in r["points"]) and abs(sk.circles[ci][1] - 15) < 1e-6)

# 3. 잘못된 입력
for name, f in [("circle3 collinear", lambda: Sketch().circle3(0, 0, 1, 1, 2, 2)),
                ("arc3 same points", lambda: Sketch().arc3(0, 0, 0, 0, 5, 5))]:
    try:
        f(); ok(name + ": error", False)
    except ValueError as e:
        ok(name + ": clear error", True, str(e))

# 4. 저장 · 불러오기
sk = Sketch(); r = sk.arc3(3, 1, 7, 6, 12, 2); sk.solve()
sk2 = Sketch.from_dict(sk.to_dict()); sk2.solve()
ok("to_dict/from_dict keeps arc", sk2.arcs == sk.arcs and all(math.dist(p, q) < 1e-6 for p, q in zip(sk.pts, sk2.pts)))

print(f"\n{sum(res)}/{len(res)} passed")
sys.exit(0 if all(res) else 1)
