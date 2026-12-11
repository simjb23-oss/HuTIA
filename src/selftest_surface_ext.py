# 시험: 곡면 모듈 넓히기 — 로프트 · 스윕(곧은 · 굽은 · 가변 단면) · 채우기 곡면
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
import hutia_surface as SF
bad = 0


def ok(n, c, m=""):
    global bad
    bad += 0 if c else 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


circ = lambda r, z=0.0: cq.Wire.makeCircle(r, cq.Vector(0, 0, z), cq.Vector(0, 0, 1))
# 로프트: 원 r10(z0) → r6(z20) = 원뿔대 부피 π h (R²+Rr+r²)/3
lf = SF.smooth_loft([circ(10), circ(6, 20)])
v_ref = math.pi * 20 * (100 + 60 + 36) / 3
ok("로프트 원뿔대 부피 ±0.5%", abs(lf.Volume() - v_ref) / v_ref < 5e-3, (round(lf.Volume(), 1), round(v_ref, 1)))
# 스윕 곧은 길: 원 r3 을 길이 50 → π r² L
prof = cq.Wire.makeCircle(3, cq.Vector(0, 0, 0), cq.Vector(0, 0, 1))
sw = SF.sweep_solid(prof, cq.Wire.assembleEdges([cq.Edge.makeLine(cq.Vector(0, 0, 0), cq.Vector(0, 0, 50))]))
ok("스윕 곧은 관 부피 = π r² L", abs(sw.Volume() - math.pi * 9 * 50) / (math.pi * 9 * 50) < 1e-3, round(sw.Volume(), 1))
ok("스윕 결과는 닫힌 입체", sw.isValid() and len(sw.Solids()) == 1)
# 스윕 굽은 길(반지름 30 사분원): 파푸스 — 부피 = π r² × (π/2 × 30)
arc = cq.Edge.makeThreePointArc(cq.Vector(0, 0, 0), cq.Vector(30 - 30 * math.cos(math.pi / 4), 0, 30 * math.sin(math.pi / 4)), cq.Vector(30, 0, 30))
sw2 = SF.sweep_solid(prof, cq.Wire.assembleEdges([arc]))
v2 = math.pi * 9 * (math.pi / 2 * 30)
ok("스윕 굽은 관 부피(파푸스) ±0.5%", abs(sw2.Volume() - v2) / v2 < 5e-3, (round(sw2.Volume(), 1), round(v2, 1)))
# 스플라인 길(점 목록)
sw3 = SF.sweep_solid(prof, [(0, 0, 0), (5, 2, 15), (0, 6, 30), (-4, 4, 45)])
ok("스플라인 길 스윕 입체", sw3.isValid() and sw3.Volume() > math.pi * 9 * 45 * 0.98, round(sw3.Volume(), 1))
# 가변 단면: r3 → r6 (끝 2배), 길이 40 → 원뿔대
sw4 = SF.sweep_solid(prof, cq.Wire.assembleEdges([cq.Edge.makeLine(cq.Vector(0, 0, 0), cq.Vector(0, 0, 40))]), scale_end=2.0)
v4 = math.pi * 40 * (9 + 18 + 36) / 3
ok("가변 단면 스윕(r3→r6) 부피 ±1%", abs(sw4.Volume() - v4) / v4 < 1e-2, (round(sw4.Volume(), 1), round(v4, 1)))
# 채우기: 네 변(높이 다른 사각 테) + 가운데 지날 점
P = [cq.Vector(0, 0, 0), cq.Vector(40, 0, 4), cq.Vector(40, 40, 0), cq.Vector(0, 40, 4)]
edges = [cq.Edge.makeLine(P[i], P[(i + 1) % 4]) for i in range(4)]
face, err = SF.fill_surface([(e, None) for e in edges], points=[(20, 20, 10)], cont="G0")
d = face.distance(cq.Vertex.makeVertex(20, 20, 10))
ok("채우기 곡면이 지정한 점을 지남(0.05 mm)", d < 0.05, round(d, 4))
ok("채우기 곡면 경계 틈 G0 < 0.01", err["G0"] < 0.01, err)
bf = SF.boundary_surface(edges)
ok("경계 곡면 넓이 > 40×40", bf.Area() > 1600, round(bf.Area(), 1))
print("FAIL", bad) if bad else print("ALL OK")
sys.exit(1 if bad else 0)
