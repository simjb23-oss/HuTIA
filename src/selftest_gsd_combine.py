# 조합 곡선 · 척추선 시험(조태산) — python selftest_gsd_combine.py  (HUTIA_SRC 에서 hutia_gsd.py 를 찾는다)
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
import hutia_gsd_combine as C  # noqa: E402

res = []


def ok(n, c, m=""):
    res.append(bool(c)); print(("[PASS] " if c else "[FAIL] ") + n, m)


def raises(fn):
    try:
        fn()
    except RuntimeError:
        return True
    return False


def samples(sh, n=60):
    return np.array([e.positionAt(t).toTuple() for e in sh.Edges() for t in np.linspace(0, 1, n)])


V = cq.Vector
# 1. 조합 곡선: 원(XY, 반지름 10) × 기운 선(XZ 평면, z=x) → 타원 x²+y²=100, z=x
circ = cq.Wire.makeCircle(10, V(0, 0, 0), V(0, 0, 1))
slant = cq.Edge.makeLine(V(-20, 0, -20), V(20, 0, 20))
ok("curve_normal: 원 → Z, 곧은 선 → None", np.allclose(np.abs(C.curve_normal(circ)), (0, 0, 1), atol=1e-9) and C.curve_normal(slant) is None)
r = C.combine(circ, slant, d2=(0, 1, 0))
P = samples(r)
ok("조합(원 × 기운 선): 모든 점이 원기둥 위", np.abs(np.hypot(P[:, 0], P[:, 1]) - 10).max() < 1e-4, np.abs(np.hypot(P[:, 0], P[:, 1]) - 10).max())
ok("조합(원 × 기운 선): 모든 점이 z = x 평면 위", np.abs(P[:, 2] - P[:, 0]).max() < 1e-4)
L = sum(e.Length() for e in r.Edges())
a, b = 10 * 2 ** 0.5, 10.0; h = ((a - b) / (a + b)) ** 2
ell = np.pi * (a + b) * (1 + 3 * h / (10 + (4 - 3 * h) ** 0.5))
ok("조합: 길이 = 타원 둘레(라마누잔) 0.1% 안", abs(L - ell) / ell < 1e-3, (L, ell))
# 정면도 윤곽 × 평면도 윤곽(둘 다 평면 곡선, 방향 자동)
front = cq.Wire.makePolygon([V(0, 0, 0), V(30, 0, 0), V(30, 0, 10), V(0, 0, 20)], close=False)    # XZ 평면 — 위가 기운 윤곽
top = cq.Edge.makeThreePointArc(V(0, -5, 5), V(15, 5, 5), V(30, -5, 5))                          # XY 평행 평면 위 호
r = C.combine(top, front)
P = samples(r)
zs = np.interp(P[:, 0], [0, 30], [20, 10])
dev = np.where(np.abs(P[:, 0] - 30) < 1e-3, 0.0, np.minimum(np.abs(P[:, 2]), np.abs(P[:, 2] - zs)))
ok("조합(평면도 호 × 정면도 윤곽, 방향 자동): 점이 윤곽 바닥(z 0) · 기운 윗선 위", len(P) > 0 and dev.max() < 1e-3 and (np.abs(P[:, 2]) > 1).any(), dev.max())
ok("조합: 결과 x 범위가 호 범위(0~30) 안", P[:, 0].min() > -1e-6 and P[:, 0].max() < 30 + 1e-6)
ok("조합 오류: 두 방향이 나란함", raises(lambda: C.combine(circ, cq.Wire.makeCircle(5, V(0, 0, 5), V(0, 0, 1)))))
ok("조합 오류: 평면 아닌 곡선 방향 없음", raises(lambda: C.combine(circ, slant)))
ok("조합 오류: 서로 안 만남", raises(lambda: C.combine(circ, cq.Edge.makeLine(V(50, 0, 0), V(60, 0, 5)), d2=(0, 1, 0))))

# 2. 척추선
planes = [((0, 0, 0), (0, 0, 1)), ((10, 0, 20), (1, 0, 1)), ((30, 0, 30), (1, 0, 0))]
w = C.spine(planes)
ok("척추선: 평면 원점 세 개를 지남", all(min(np.linalg.norm(np.array(w.positionAt(t).toTuple()) - o) for t in np.linspace(0, 1, 2001)) < 0.05 for o, _ in planes))
t0 = np.array(w.tangentAt(0).toTuple()); t1 = np.array(w.tangentAt(1).toTuple())
ok("척추선: 처음 · 끝에서 평면에 수직", np.allclose(t0 / np.linalg.norm(t0), (0, 0, 1), atol=1e-6) and np.allclose(t1 / np.linalg.norm(t1), (1, 0, 0), atol=1e-6), (t0, t1))
w2 = C.spine([((0, 0, 0), (0, 0, -1)), ((0, 0, 40), (0, 0, 1))])
ok("척추선: 법선이 거꾸로여도 가는 방향으로 맞춤(곧은 선)", abs(w2.Length() - 40) < 1e-6, w2.Length())
w3 = C.spine(points=[(0, 0, 0), (10, 5, 10), (0, 10, 20)])
ok("척추선: 점만 주면 지나는 곡선", np.allclose(w3.startPoint().toTuple(), (0, 0, 0)) and np.allclose(w3.endPoint().toTuple(), (0, 10, 20)))
secs = [cq.Wire.makeCircle(5, V(0, 0, 0), V(0, 0, 1)), cq.Wire.makeCircle(4, V(3, 0, 20), V(0, 0, 1)), cq.Wire.makeCircle(3, V(0, 0, 40), V(0, 0, 1))]
w4 = C.spine_from_sections(secs)
ok("단면에서 척추선: 가운데를 지나고 처음 방향 +Z", np.allclose(w4.startPoint().toTuple(), (0, 0, 0), atol=1e-6) and np.allclose(w4.endPoint().toTuple(), (0, 0, 40), atol=1e-6)
   and np.allclose(np.array(w4.tangentAt(0).toTuple()) / np.linalg.norm(w4.tangentAt(0).toTuple()), (0, 0, 1), atol=1e-6))
ok("척추선 오류: 하나뿐 · 같은 자리 두 번", raises(lambda: C.spine([((0, 0, 0), (0, 0, 1))])) and raises(lambda: C.spine(points=[(0, 0, 0), (0, 0, 0)])))
sw = cq.Solid.sweep(cq.Wire.makeCircle(1.5, V(0, 0, 0), V(0, 0, 1)), [], w, isFrenet=False)
ok("척추선 길로 스윕 → 닫힌 입체", sw.isValid() and sw.Volume() > 0, round(sw.Volume(), 2))
import hutia_gsd as G  # noqa: E402
ok("hutia_gsd.combine · spine 으로도 부를 수 있음", G.combine is C.combine and G.spine is C.spine)

print(f"\n{sum(res)}/{len(res)} 통과")
sys.exit(0 if all(res) else 1)
