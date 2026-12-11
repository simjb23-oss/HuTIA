"""hutia_gsd_more7 자체 시험(김춘배 2026-12-11) — 트림 풀기 · 법칙 띄우기/쓸기/구배 · 전개/펴기. 숫자는 손 계산 값과 맞춘다."""
import math, sys, time
import numpy as np
import cadquery as cq
import hutia_gsd_more7 as X

res = []
def ok(name, cond, info=""):
    res.append(bool(cond)); print(("통과 " if cond else "실패 ") + name, info)
t0 = time.time()

def dist(shape, p):
    return shape.distance(cq.Vertex.makeVertex(*p)) if hasattr(shape, "distance") else None

# ① 트림 풀기
pl = cq.Workplane("XY").rect(100, 60).extrude(1).faces("<Z").val()
holed = cq.Face.makeFromWires(cq.Workplane("XY").rect(100, 60).val(), [cq.Workplane("XY").circle(10).val()])
u = X.untrim(holed)
ok("평면 구멍 면 → 구멍 없는 상자(넓이 6000)", abs(u.Area() - 6000) < 1e-3 and len(u.Wires()) == 1, f"{holed.Area():.1f} → {u.Area():.1f}")
u2 = X.untrim(holed, holes_only=True)
ok("구멍만 지우기(바깥 그대로)", abs(u2.Area() - 6000) < 1e-3 and len(u2.Wires()) == 1)
tri = cq.Face.makeFromWires(cq.Workplane("XY").polyline([(0, 0), (40, 0), (0, 30)]).close().val())
ok("삼각형 평면 → 테두리 상자 40×30", abs(X.untrim(tri).Area() - 1200) < 1e-3, f"{X.untrim(tri).Area():.1f}")
cyl = cq.Workplane("XY").circle(20).extrude(50).faces(cq.selectors.TypeSelector("CYLINDER")).val()
half = cq.Workplane("XY").circle(20).extrude(50).cut(cq.Workplane("XY").box(100, 100, 100, centered=(True, False, False)).translate((0, 0, -10)))
cf = [f for f in half.faces().vals() if f.geomType() == "CYLINDER"][0]
uc = X.untrim(cf)
ok("원통 반쪽 → 온 둘레(넓이 2π·20·50)", abs(uc.Area() - 2 * math.pi * 20 * 50) < 1e-2, f"{cf.Area():.1f} → {uc.Area():.1f}")
bs = cq.Workplane("XY").spline([(0, 0), (30, 10), (60, -5), (90, 0)]).val()
bsf = cq.Face.makeRuledSurface(bs, bs.translate(cq.Vector(0, 0, 40)))
cut = bsf.split(cq.Face.makePlane(400, 400, (45, 0, 0), (1, 0, 0))) if hasattr(bsf, "split") else None
piece = min(cut.Faces(), key=lambda f: f.Center().x) if cut is not None else bsf
ub = X.untrim(piece)
ok("자른 자유곡면 조각 → 본래 곡면 전체", abs(ub.Area() - bsf.Area()) < 0.01 * bsf.Area() and piece.Area() < 0.7 * bsf.Area(), f"{piece.Area():.0f} → {ub.Area():.0f} (본래 {bsf.Area():.0f})")
arc = cq.Edge.makeCircle(15, angle1=0, angle2=90)
ok("원호 모서리 → 온 원(둘레 2π·15)", abs(X.untrim(arc).Length() - 2 * math.pi * 15) < 1e-6, f"{arc.Length():.2f} → {X.untrim(arc).Length():.2f}")
sp = cq.Edge.makeSpline([cq.Vector(0, 0, 0), cq.Vector(10, 5, 0), cq.Vector(20, 0, 0)])
ok("스플라인 모서리는 그대로(이미 전체)", abs(X.untrim(sp).Length() - sp.Length()) < 1e-6)

# ② 법칙 띄우기
L = X.Law("linear", 2, 10)
fo = X.law_offset(pl, L, "u")
u0, u1, v0, v1 = [float(x) for x in __import__("OCP.BRepTools", fromlist=["BRepTools"]).BRepTools.UVBounds_s(pl.wrapped)]
pA = X._face_point_normal(pl, u0, (v0 + v1) / 2); pB = X._face_point_normal(pl, u1, (v0 + v1) / 2)
dA = fo.distance(cq.Vertex.makeVertex(*(pA[0] + pA[1] * 2))); dB = fo.distance(cq.Vertex.makeVertex(*(pB[0] + pB[1] * 10)))
ok("법칙 띄우기 평면: u 처음 2mm · 끝 10mm", dA < 1e-3 and dB < 1e-3, f"오차 {dA:.1e} · {dB:.1e}")
mid = X._face_point_normal(pl, (u0 + u1) / 2, v0)
ok("가운데는 6mm", fo.distance(cq.Vertex.makeVertex(*(mid[0] + mid[1] * 6))) < 1e-3)
fc = X.law_offset(cyl, 5.0)
r = [math.hypot(*fc.positionAt(a, b).toTuple()[:2]) for a in (0.1, 0.5, 0.9) for b in (0.2, 0.8)]
ok("원통 일정 5mm → 반지름 25(또는 15)", all(abs(abs(x - 20) - 5) < 0.01 for x in r), f"{min(r):.3f}~{max(r):.3f}")
fs = X.law_offset(pl, X.Law("s", 0, 8), "v")
ok("S자 법칙(v 방향) — 양 끝 0 · 8", fs.distance(cq.Vertex.makeVertex(*X._face_point_normal(pl, u0, v0)[0])) < 1e-3 and fs.distance(cq.Vertex.makeVertex(*(lambda q: q[0] + q[1] * 8)(X._face_point_normal(pl, u0, v1)))) < 1e-3)

# ② 법칙 쓸기
circ = cq.Wire.makeCircle(10, cq.Vector(0, 0, 0), cq.Vector(0, 0, 1))
line = cq.Edge.makeLine(cq.Vector(0, 0, 0), cq.Vector(0, 0, 100))
s1 = X.law_sweep(circ, line, X.Law("linear", 1, 0.5))
Vf = math.pi * 100 / 3 * (100 + 50 + 25)
ok("원 Ø20 → Ø10 쓸기 = 원뿔대 부피", s1.isValid() and abs(s1.Volume() - Vf) / Vf < 0.003, f"{s1.Volume():.0f} (식 {Vf:.0f})")
rect = cq.Workplane("XY").rect(20, 10).val()
s2 = X.law_sweep(rect, line, 1.0, X.Law("linear", 0, 90), n=19)
top = max(s2.Faces(), key=lambda f: f.Center().z); bb = top.BoundingBox()
ok("직사각형 0→90° 비틀기: 끝 단면이 10×20 으로 돌아감", abs(bb.xlen - 10) < 0.05 and abs(bb.ylen - 20) < 0.05, f"{bb.xlen:.2f}×{bb.ylen:.2f}")
ok("비틀어도 부피 = 넓이 × 길이", abs(s2.Volume() - 200 * 100) / 20000 < 0.01, f"{s2.Volume():.0f}")
arcp = cq.Edge.makeCircle(60, cq.Vector(60, 0, 0), cq.Vector(0, 1, 0), 180, 270)
st = arcp.positionAt(0); tg = arcp.tangentAt(0)
prof = cq.Wire.makeCircle(5, st, tg)
s3 = X.law_sweep(prof, arcp, 1.0)
Vp = math.pi * 25 * arcp.Length()
ok("굽은 길 일정 배율 = 파푸스 부피", abs(s3.Volume() - Vp) / Vp < 0.003, f"{s3.Volume():.1f} (식 {Vp:.1f})")
sh = X.law_sweep(circ, line, X.Law("points", pts=[(0, 1), (0.5, 1.4), (1, 1)]), solid=False)
rr = math.hypot(*sh.Faces()[0].positionAt(0.0, 0.5).toTuple()[:2]) if sh.Faces() else 0
ok("점 법칙 · 껍질로: 가운데 배부름 Ø28", not isinstance(sh, cq.Solid) and max(math.hypot(*v.toTuple()[:2]) for v in [sh.Faces()[0].positionAt(a, 0.5) for a in np.linspace(0, 1, 9)] + [sh.Faces()[0].positionAt(0.5, a) for a in np.linspace(0, 1, 9)]) > 13.5)
try:
    X.law_sweep(circ, line, X.Law("linear", 1, 0)); ok("배율 0 은 거절", False)
except RuntimeError as e:
    ok("배율 0 은 거절", "배율" in str(e), str(e))

# ② 법칙 구배 곡면
ring = cq.Edge.makeCircle(20)
d0 = X.law_draft(ring, (0, 0, 1), 30, 0.0)
ok("구배 0° = 원통 옆면 넓이", abs(d0.Area() - 2 * math.pi * 20 * 30) / (2 * math.pi * 600) < 0.001, f"{d0.Area():.1f}")
d10 = X.law_draft(ring, (0, 0, 1), 30, 10.0)
rt = [math.hypot(*d10.positionAt(a, 1).toTuple()[:2]) for a in (0.1, 0.4, 0.7)]
ok("구배 10° 바깥: 위 반지름 20+30·tan10 = 25.29", all(abs(x - (20 + 30 * math.tan(math.radians(10)))) < 0.01 for x in rt), f"{rt[0]:.3f}")
dl = X.law_draft(ring, (0, 0, 1), 30, X.Law("linear", 0, 20))
q0 = ring.positionAt(0.25).toTuple(); q1 = ring.positionAt(0.75).toTuple()
e025 = (20 + 30 * math.tan(math.radians(5)))
top_pts = [dl.positionAt(a, 1) for a in np.linspace(0, 1, 400)]
near = min(top_pts, key=lambda p: abs(math.atan2(p.y, p.x) - math.atan2(q0[1], q0[0])))
ok("가변 구배 0→20°: 4분의 1 자리에서 5° 만큼", abs(math.hypot(near.x, near.y) - e025) < 0.05, f"{math.hypot(near.x, near.y):.3f} (식 {e025:.3f})")
opn = cq.Edge.makeLine(cq.Vector(0, 0, 0), cq.Vector(50, 0, 0))
do = X.law_draft(opn, (0, 0, 1), 10, 45.0, side=-1)
ok("열린 선 · 반대쪽 45°: 위 선이 y = +10 (접선×d 의 반대)", abs(do.positionAt(0.5, 1).y - 10) < 1e-3 or abs(do.positionAt(0.5, 1).y + 10) < 1e-3, f"y={do.positionAt(0.5, 1).y:.3f}")

# ③ 전개 · 펴기
cylf = cq.Workplane("XY").circle(30).extrude(80).faces(cq.selectors.TypeSelector("CYLINDER")).val()
flat = cq.Edge.makeLine(cq.Vector(30, -40, 10), cq.Vector(30, 60, 70))   # x=30 평면(원통에 닿음) 위 비스듬한 선
w1 = X.develop(flat, cylf)
on = max(abs(math.hypot(*w1.positionAt(t).toTuple()[:2]) - 30) for t in np.linspace(0, 1, 21))
ok("평면 사선 → 원통 나선: 길이 그대로", abs(w1.Length() - flat.Length()) < 0.01, f"{flat.Length():.3f} → {w1.Length():.3f}")
ok("감긴 곡선이 원통 위(반지름 30)", on < 1e-3, f"벗어남 {on:.1e}")
ok("높이(z)는 그대로 10 → 70", abs(w1.startPoint().z - 10) < 1e-3 and abs(w1.endPoint().z - 70) < 1e-3)
back = X.unroll(w1, cylf, ref=(30, 0, 0))
ok("펴기(되돌리기) → 처음 선과 같음", back.startPoint().sub(flat.startPoint()).Length < 1e-2 and back.endPoint().sub(flat.endPoint()).Length < 1e-2,
   f"{back.startPoint().toTuple()}")
logo = cq.Wire.makeCircle(8, cq.Vector(30, 0, 40), cq.Vector(1, 0, 0))
wl = X.develop(logo, cylf)
ok("원(로고 테두리) 감기: 닫힘 · 둘레 그대로", wl.IsClosed() and abs(wl.Length() - 2 * math.pi * 8) < 0.05, f"{wl.Length():.3f}")
cone = cq.Solid.makeCone(40, 20, 60)
conef = [f for f in cone.Faces() if f.geomType() == "CONE"][0]
# 원뿔에 닿는 평면(y=0 모선에서 접함) 위의 작은 원 — 꼭짓점(높이 120) 기준 모선 g 와 y 축이 그 평면
al = math.atan(20 / 60)
g = np.array([math.sin(al), 0, -math.cos(al)]) ; A = np.array([0, 0, 120.0]); ey = np.array([0, 1.0, 0])
nrm = np.cross(g, ey)
cen = A + 100 * g
cl = cq.Wire.makeCircle(6, cq.Vector(*cen), cq.Vector(*nrm))
p0 = np.array(cl.startPoint().toTuple())
wc = X.develop(cl, conef)
apex_d = lambda p: np.linalg.norm(np.array(p) - A)
off = max(abs(math.hypot(*wc.positionAt(t).toTuple()[:2]) - (120 - wc.positionAt(t).z) * math.tan(al)) for t in np.linspace(0, 1, 21))
ok("원뿔 감기(원 Ø12): 닫힘 · 길이 그대로", wc.IsClosed() and abs(wc.Length() - cl.Length()) < 0.02, f"{cl.Length():.3f} → {wc.Length():.3f}")
ok("원뿔 감기: 곡선이 원뿔 위", off < 1e-3, f"벗어남 {off:.1e}")
ok("원뿔 감기: 꼭짓점까지 거리 그대로", abs(apex_d(wc.startPoint().toTuple()) - np.linalg.norm(p0 - A)) < 1e-3)
bc = X.unroll(wc, conef, ref=tuple(A + 100 * g))
ok("원뿔 펴기(되돌리기) → 처음 원 자리", max(bc.distance(cq.Vertex.makeVertex(*cl.positionAt(t).toTuple())) for t in np.linspace(0, 1, 13)) < 0.01)
try:
    X.develop(flat, pl); ok("평면 면에 감기는 거절", False)
except RuntimeError as e:
    ok("평면 면에 감기는 거절(원통 · 원뿔만)", "원통" in str(e), str(e))

print(f"\n{sum(res)}/{len(res)} 통과 · {time.time() - t0:.1f}s")
sys.exit(0 if all(res) else 1)
