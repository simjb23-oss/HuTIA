# 곡면 회전 · 면/모서리 추출 · 경계선 추출 · 평행 곡선 자체 시험 (김춘배 2026-12-11, 곽두팔 msg_b4d40794)
import sys, os, time, math
sys.stdout.reconfigure(encoding="utf-8"); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, cadquery as cq
import hutia_gsd as G
import hutia_gsd_more3 as M
t0 = time.time(); ok = []
def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)
P = lambda v: np.array(v.toTuple())
def raises(f):
    try:
        f(); return False
    except RuntimeError:
        return True

# ── 곡면 회전 ──
seg = cq.Edge.makeLine(cq.Vector(10, 0, 0), cq.Vector(10, 0, 20))
s, r = M.revolve(seg)
check("회전 360: 원통 옆면 넓이 2π·10·20", abs(s.Area() - 2 * math.pi * 10 * 20) < 1e-3, f"{s.Area():.4f}")
s, r = M.revolve(seg, angle1=90, angle2=30)
check("회전 90+30: 넓이 1/3", abs(s.Area() - 2 * math.pi * 10 * 20 / 3) < 1e-3, f"{s.Area():.4f}")
check("회전 뒤로 30°: 시작 모서리가 -30° 자리", any(abs(math.degrees(math.atan2(P(v)[1], P(v)[0])) + 30) < 1e-4 for v in s.Vertices()))
arc = cq.Edge.makeThreePointArc(cq.Vector(0, 0, -8), cq.Vector(8, 0, 0), cq.Vector(0, 0, 8))
s, r = M.revolve(arc)
check("반원 회전 = 구 넓이 4π·8²", abs(s.Area() - 4 * math.pi * 64) < 0.05, f"{s.Area():.4f}")
axis_edge = cq.Edge.makeLine(cq.Vector(0, 0, 0), cq.Vector(0, 0, 5))
s2, _ = M.revolve(seg, axis_edge, 180)
check("축 = 직선 모서리, 180°", abs(s2.Area() - math.pi * 10 * 20) < 1e-3)
cross = cq.Edge.makeLine(cq.Vector(-5, 0, 0), cq.Vector(5, 0, 10))
check("축을 가로지르는 단면 → 거절", raises(lambda: M.revolve(cross)))
check("각 합 400 → 거절", raises(lambda: M.revolve(seg, angle1=300, angle2=100)))
# 원뿔대 단면(기운 선)
cone_seg = cq.Edge.makeLine(cq.Vector(5, 0, 0), cq.Vector(10, 0, 12))
s, _ = M.revolve(cone_seg)
check("기운 선 회전 = 원뿔대 옆면 π(r1+r2)·빗변", abs(s.Area() - math.pi * 15 * 13) < 1e-3, f"{s.Area():.4f}")

# ── 면 · 모서리 추출 ──
box = cq.Workplane().box(20, 20, 10).edges(">Z").fillet(2).val()
nf = len(box.Faces())
f, r = M.extract(box, (0, 0, 5))
check("면 추출(점): 윗면 하나 16×16", r["count"] == 1 and abs(f.Area() - 256) < 1e-6, f"{r}")
f, r = M.extract(box, (0, 0, 5), propagation="tangent")
check(f"면 추출(접선): 바닥 뺀 {nf - 1}면", r["count"] == nf - 1, f"{r}")
f, r = M.extract(box, (0, 0, -5), propagation="tangent")
check("면 추출(접선): 바닥은 90° 라 혼자", r["count"] == 1, f"{r}")
rect = cq.Workplane().rect(30, 20).extrude(1).edges("|Z").fillet(4).faces("<Z").val().outerWire()   # 둥근 사각 고리(z=0)
e, r = M.extract(rect, (0, 10, 0), kind="edge")
check("모서리 추출(점): 긴 변 하나 30-2·4=22", abs(r["length"] - 22) < 1e-6, f"{r}")
e, r = M.extract(rect, (0, 10, 0), kind="edge", propagation="tangent")
L = 2 * (22 + 12) + 2 * math.pi * 4
check("모서리 추출(접선): 둥근 사각 한 바퀴", r["count"] == 8 and abs(r["length"] - L) < 1e-4, f"{r} 기대 {L:.4f}")

# ── 경계선 추출 ──
cyl, _ = M.revolve(seg)
w, r = M.boundary(cyl)
check("원통 옆면 경계 = 고리 2 · 길이 2·2π·10", r["loops"] == 2 and abs(r["length"] - 4 * math.pi * 10) < 1e-4, f"{r}")
w, r = M.boundary(cyl, near=(10, 0, 20))
check("경계(점 가까운 고리): 위 고리 하나", r["loops"] == 1 and abs(r["length"] - 2 * math.pi * 10) < 1e-4 and r["closed"], f"{r}")
sq = cq.Face.makeFromWires(cq.Wire.makePolygon([(0, 0, 0), (40, 0, 0), (40, 25, 0), (0, 25, 0)], close=True))
w, r = M.boundary(sq)
check("사각 면 경계 길이 130", abs(r["length"] - 130) < 1e-6 and r["closed"], f"{r}")
e, r = M.boundary(sq, near=(20, 0, 0), propagation="point")
check("경계(점): 모서리 하나 40", abs(r["length"] - 40) < 1e-6, f"{r}")
e, r = M.boundary(sq, near=(20, 0, 0), propagation="tangent")
check("경계(접선): 꺾인 사각이라 모서리 하나", r["edges"] == 1, f"{r}")
two = G.join([sq, cq.Face.makeFromWires(cq.Wire.makePolygon([(40, 0, 0), (70, 0, 0), (70, 25, 0), (40, 25, 0)], close=True))])[0]
w, r = M.boundary(two)
check("붙은 두 면 경계 = 바깥만 190(가운데 선 빠짐)", abs(r["length"] - 190) < 1e-6, f"{r}")
check("닫힌 입체 → 경계 없음 알림", raises(lambda: M.boundary(cq.Solid.makeBox(5, 5, 5))))

# ── 평행 곡선 ──
big = cq.Face.makeFromWires(cq.Wire.makePolygon([(-50, -50, 0), (50, -50, 0), (50, 50, 0), (-50, 50, 0)], close=True))
ln = G.curve([(-30, 0, 0), (0, 5, 0), (30, 0, 0)])
pc, r = M.parallel_curve(ln, big, 5, side=(0, 50, 0))
S = np.array([pc.positionAt(t).toTuple() for t in np.linspace(0.05, 0.95, 40)])
Sb = np.array([ln.positionAt(t).toTuple() for t in np.linspace(0, 1, 4001)])
dd = np.array([np.min(np.linalg.norm(Sb - s, axis=1)) for s in S])
check("평면 위 평행 곡선 5mm: 어디서나 5", abs(dd - 5).max() < 0.01 and S[:, 1].mean() > 5, f"{dd.min():.4f}~{dd.max():.4f} · {r}")
cy = next(f for f in cq.Solid.makeCylinder(10, 40).Faces() if f.geomType() == "CYLINDER")
circ = cq.Edge.makeCircle(10, cq.Vector(0, 0, 15))
pc, r = M.parallel_curve(circ, cy, 3, side=(10, 0, 30))
Z = np.array([pc.positionAt(t).toTuple() for t in np.linspace(0, 1, 50)])
check("원통 위 원 → 측지 3mm 위 원(z=18)", abs(Z[:, 2] - 18).max() < 0.01 and abs(np.hypot(Z[:, 0], Z[:, 1]) - 10).max() < 0.01, f"z {Z[:, 2].min():.4f}~{Z[:, 2].max():.4f} · {r}")
gen = cq.Edge.makeLine(cq.Vector(10, 0, 5), cq.Vector(10, 0, 35))
arcd = 10 * math.radians(30)
pc, r = M.parallel_curve(gen, cy, arcd, side=(0, 10, 20))
q = np.array(pc.positionAt(0.5).toTuple())
check("원통 모선 → 측지 30° 옆 모선", abs(math.degrees(math.atan2(q[1], q[0])) - 30) < 0.2, f"{math.degrees(math.atan2(q[1], q[0])):.3f}° · {r}")
pc, r = M.parallel_curve(gen, cy, arcd, side=(0, 10, 20), mode="euclidean")
q = np.array(pc.positionAt(0.5).toTuple())
want = math.degrees(2 * math.asin(arcd / 20))
check("원통 모선 → 곧은 거리 d 자리(각 2·asin(d/2r))", abs(math.degrees(math.atan2(q[1], q[0])) - want) < 0.2, f"{math.degrees(math.atan2(q[1], q[0])):.3f}° 기대 {want:.3f}° · {r}")
check("평행 곡선이 곡면 위에 붙음", r["on_surface"] < 0.01, f"{r['on_surface']}")
check("거리 0 → 거절", raises(lambda: M.parallel_curve(gen, cy, 0)))

print(f"\n{sum(ok)}/{len(ok)} 통과 · {time.time() - t0:.1f}s")
sys.exit(0 if all(ok) else 1)
