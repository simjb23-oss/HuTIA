# 곡면 명령 4개 더(연결 곡선 · 축별 크기 · 구 · 원통 곡면) 자가시험 (김춘배 2026-12-11) — 실행: python src/selftest_gsd_more4.py
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import cadquery as cq
import hutia_gsd_more4 as G4

bad = 0


def ok(n, c, m=""):
    global bad
    if not c:
        bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


V = cq.Vector
# 1. 연결 곡선: 반지름 10 호 끝 → 반지름 20 호 끝
a1 = cq.Edge.makeThreePointArc(V(10, 0, 0), V(0, 10, 0), V(-10, 0, 0))
a2 = cq.Edge.makeThreePointArc(V(40, 0, 0), V(60, 20, 0), V(80, 0, 0))
for cont in ("G0", "G1", "G2"):
    c = G4.connect(a1, a2, (10, 0, 0), (40, 0, 0), cont)
    r = G4.end_report(a1, a2, c, (10, 0, 0), (40, 0, 0))
    ok(f"{cont}: 틈 0", max(x["gap"] for x in r) < 1e-6, str([round(x["gap"], 9) for x in r]))
    if cont != "G0":
        ok(f"{cont}: 접선 꺾임 < 0.01°", max(x["angle"] for x in r) < 0.01, str([round(x["angle"], 5) for x in r]))
    if cont == "G2":
        ok("G2: 곡률 1/10 · 1/20 맞음", max(x["dk"] for x in r) < 1e-6, str([round(x["dk"], 8) for x in r]))
    if cont == "G1":
        ok("G1: 끝 곡률 0(곧게 들어감)", abs(r[0]["dk"] - 0.1) < 1e-6, f"{r[0]['dk']:.4f}")
c3 = G4.connect(a1, a2, (10, 0, 0), (40, 0, 0), "G1", 2.0, 2.0)
ok("장력 키우면 더 불룩(길어짐)", c3.Length() > G4.connect(a1, a2, (10, 0, 0), (40, 0, 0), "G1").Length())
cm = G4.connect(a1, a2, (10, 0, 0), (40, 0, 0), "G2", cont2="G0")
r = G4.end_report(a1, a2, cm, (10, 0, 0), (40, 0, 0))
ok("끝마다 따로(G2 · G0)", r[0]["dk"] < 1e-6 and r[0]["angle"] < 0.01 and r[1]["gap"] < 1e-6)
try:
    G4.connect(a1, a1, (10, 0, 0), (10, 0, 0)); ok("붙은 끝 거절", False)
except RuntimeError:
    ok("붙은 끝 거절", True)

# 2. 축별 크기
box = cq.Solid.makeBox(10, 10, 10)
s = G4.affinity(box, 2, 3, 0.5)
bb = s.BoundingBox()
ok("상자 2·3·0.5 배 → 부피 3000", abs(s.Volume() - 3000) < 1e-6 and abs(bb.xlen - 20) < 1e-6 and abs(bb.zlen - 5) < 1e-6, f"{s.Volume():.3f}")
s = G4.affinity(box, 2, 1, 1, origin=(10, 0, 0))
ok("원점 (10,0,0) 기준 → x -10~10", abs(s.BoundingBox().xmin + 10) < 1e-6 and abs(s.BoundingBox().xmax - 10) < 1e-6)
s = G4.affinity(box, 2, 1, 1, xdir=(0, 1, 0))
ok("X 방향을 Y 로 → y 길이 20", abs(s.BoundingBox().ylen - 20) < 1e-6 and abs(s.BoundingBox().xlen - 10) < 1e-6)
ball = cq.Solid.makeSphere(5, angleDegrees1=-90)
s = G4.affinity(ball, 1, 1, 2)
ok("구 → 타원체 부피 2배", abs(s.Volume() - 2 * ball.Volume()) < 0.01 * ball.Volume(), f"{s.Volume():.2f}")
try:
    G4.affinity(box, 0, 1, 1); ok("배율 0 거절", False)
except RuntimeError:
    ok("배율 0 거절", True)

# 3. 구 · 원통 곡면
f = G4.sphere((0, 0, 0), 10)
ok("구 곡면 넓이 4πr²", abs(f.Area() - 4 * math.pi * 100) < 0.01, f"{f.Area():.3f}")
f = G4.sphere((0, 0, 0), 10, lat1=0, lon2=90)
ok("위 반구 1/4 넓이", abs(f.Area() - math.pi * 100 / 2) < 0.01, f"{f.Area():.3f}")
f = G4.sphere((0, 0, 0), 10, lat1=0, lon1=90, lon2=180)
ok("경도 90~180 → x ≤ 0, y ≥ 0", f.BoundingBox().xmax < 1e-6 and f.BoundingBox().ymin > -1e-6)
f = G4.cylinder((0, 0, 0), (1, 0, 0), 5, 30, 10)
bb = f.BoundingBox()
ok("원통 곡면 넓이 2πrL · x -10~30", abs(f.Area() - 2 * math.pi * 5 * 40) < 0.01 and abs(bb.xmin + 10) < 1e-6 and abs(bb.xmax - 30) < 1e-6)
ok("원통은 옆면 하나", f.geomType() == "CYLINDER")

# 4. 곡면 설계 작업(run_op)으로 부르기
try:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import hutia_gsd_ui as GU
    G4.install()

    class _App: pass
    app = _App(); app.gsd_built = {"w": (cq.Compound.makeCompound([a1, a2]), "")}
    GU._part_shape = lambda app_, pi: box
    e = lambda i: dict(src="gsd", id="w", kind="edge", idx=i)
    s, t = GU.run_op(app, {"op": "connect", "inputs": [e(0), e(1)], "params": {"near1": [10, 0, 0], "near2": [40, 0, 0], "cont": "G2"}})
    ok("run_op 연결 곡선", "꺾임" in t, t)
    s, t = GU.run_op(app, {"op": "affinity", "inputs": [dict(src="part", pi=0, kind="face", idx=0)], "params": {"sx": 2}})
    ok("run_op 축별 크기", abs(s.Volume() - 2000) < 1e-6, t)
    s, t = GU.run_op(app, {"op": "sphere", "inputs": [], "params": {"r": 5}})
    ok("run_op 구 곡면", "R5" in t, t)
    s, t = GU.run_op(app, {"op": "cylinder", "inputs": [], "params": {"r": 5, "l1": 10}})
    ok("run_op 원통 곡면", "R5" in t, t)
    ok("작업 이름", all(GU.OPS.get(k) == v for k, v in G4.NAMES.items()))
except ImportError as ex:
    print("SKIP run_op(화면 모듈 없음)", ex)

print("FAIL", bad) if bad else print("ALL OK")
sys.exit(1 if bad else 0)
