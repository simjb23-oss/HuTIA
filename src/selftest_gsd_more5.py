# 조합 곡선 · 척추선 · 법칙 나선 자가시험 (김춘배 2026-12-11) — 실행: python src/selftest_gsd_more5.py
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import cadquery as cq
import hutia_gsd_more5 as G5

bad = 0


def ok(n, c, m=""):
    global bad
    if not c:
        bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


V = cq.Vector
# 1. 조합: 위에서 본 원(XY, r=10) × 옆에서 본 사인 모양(XZ) → 원 위를 오르내리는 곡선
top = cq.Wire.makeCircle(10, V(0, 0, 0), V(0, 0, 1))
side = cq.Edge.makeSpline([V(x, 0, 5 * math.sin(x / 3)) for x in np.linspace(-15, 15, 31)])
c = G5.combine(top, side)
P = np.array([e.positionAt(t).toTuple() for e in c.Edges() for t in np.linspace(0, 1, 30)])
ok("위에서 보면 원(r=10)", np.abs(np.hypot(P[:, 0], P[:, 1]) - 10).max() < 1e-3, f"{np.abs(np.hypot(P[:,0],P[:,1])-10).max():.2e}")
ok("옆에서 보면 사인", np.abs(P[:, 2] - 5 * np.sin(P[:, 0] / 3)).max() < 0.05, f"{np.abs(P[:,2]-5*np.sin(P[:,0]/3)).max():.3f}")
try:
    G5.combine(top, cq.Wire.makeCircle(5, V(0, 0, 3), V(0, 0, 1))); ok("나란한 방향 거절", False)
except RuntimeError:
    ok("나란한 방향 거절", True)
# 2. 척추선: 기울어 가는 세 원
secs = [cq.Wire.makeCircle(8, V(0, 0, 0), V(0, 0, 1)), cq.Wire.makeCircle(8, V(10, 0, 30), V(0.3, 0, 1)), cq.Wire.makeCircle(8, V(30, 0, 50), V(1, 0, 1))]
s = G5.spine(secs)
ok("척추선이 단면 가운데를 지남", all(s.distance(cq.Vertex.makeVertex(*c_)) < 1e-6 for c_ in ((0, 0, 0), (10, 0, 30), (30, 0, 50))))
worst = 0
for w, n in zip(secs, [(0, 0, 1), (0.3, 0, 1), (1, 0, 1)]):
    c0 = V(*G5._section_frame(w)[0]); n = V(*n).normalized()
    t = None
    for u in np.linspace(0, 1, 2001):
        if (s.positionAt(u) - c0).Length < 0.05:
            t = s.tangentAt(u); break
    worst = max(worst, math.degrees(t.getAngle(n)))
ok("단면에 수직(접선 = 법선)", worst < 1.0, f"{worst:.3f}°")
# 3. 법칙
L = G5.Law("linear", 10, 20); ok("선형 법칙", L(0) == 10 and L(0.5) == 15 and L(1) == 20)
L = G5.Law("s", 10, 20); ok("S자 법칙 가운데 15 · 끝 평평", L(0.5) == 15 and abs(L(0.01) - 10) < 0.01)
L = G5.Law("points", pts=[(0, 5), (0.5, 8), (1, 5)]); ok("점 법칙 지남 · 넘치지 않음", L(0.5) == 8 and max(L(t) for t in np.linspace(0, 1, 101)) <= 8 + 1e-12)
ok("법칙 저장", G5.Law.from_dict(L.to_dict())(0.25) == L(0.25))
# 4. 가변 피치 나선: 피치 10 → 20 선형, 높이 100 → 바퀴 = ∫dz/p = 100/10 * ln2 = 6.93
e, info = G5.law_helix(20, 100, G5.Law("linear", 10, 20))
ok("가변 피치 바퀴 수 = 10·ln2", abs(info["turns"] - 10 * math.log(2)) < 0.01, f"{info['turns']:.4f}")
bb = e.BoundingBox()
ok("높이 0~100 · 반지름 20", abs(bb.zmin) < 1e-3 and abs(bb.zmax - 100) < 1e-3 and abs(bb.xmax - 20) < 0.05, f"{bb.zmax:.3f} {bb.xmax:.3f}")
e2, i2 = G5.law_helix(20, 100, 10)
ok("고정 피치 10 → 10바퀴", abs(i2["turns"] - 10) < 1e-9)
e3, _ = G5.law_helix(20, 100, 10, r_law=G5.Law("linear", 20, 10))
ok("반지름 법칙(원뿔 스크류) 끝 반지름 10", abs(np.hypot(*e3.endPoint().toTuple()[:2]) - 10) < 0.05)
# 5. run_op
try:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import hutia_gsd_ui as GU
    G5.install()

    class _App: pass
    app = _App(); app.gsd_built = {"t": (top, ""), "s": (side, ""), "c": (cq.Compound.makeCompound(secs), "")}
    s_, t_ = GU.run_op(app, {"op": "law_helix", "inputs": [], "params": {"r": 20, "height": 100, "pitch": {"kind": "linear", "a": 10, "b": 20}}})
    ok("run_op 법칙 나선", "6.93" in t_, t_)
    ok("작업 이름(law_helix — combine · spine 은 원본 것)", GU.OPS.get("law_helix") == G5.NAMES["law_helix"])
except ImportError as ex:
    print("SKIP run_op", ex)
print("FAIL", bad) if bad else print("ALL OK")
sys.exit(1 if bad else 0)
