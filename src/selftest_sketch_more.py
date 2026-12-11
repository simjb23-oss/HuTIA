# 스케치 보강 시험(분석 · 타원 · 코닉 · 3D 교선 · 실루엣) — PYTHONIOENCODING=utf-8 engine/venv/Scripts/python.exe src/selftest_sketch_more.py
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
from hutia_sketch import Sketch, rect_sketch
import hutia_sketch_shapes  # noqa: F401  (polygon)
import hutia_sketch_more as SM   # noqa: F401  (Sketch 에 메서드가 붙는다)
from hutia_model import sketch_wires

bad = 0; cnt = 0
def ok(n, c, m=""):
    global bad, cnt
    cnt += 1
    if not c: bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)

XY = SM.as_plane("XY")


def rect(s, x0, y0, w, h):
    p = [s.point(x0, y0), s.point(x0 + w, y0), s.point(x0 + w, y0 + h), s.point(x0, y0 + h)]
    return [s.line_pts(p[i], p[(i + 1) % 4]) for i in range(4)], p


def extrude(s, h=10.0):
    closed, _ = sketch_wires(s, XY)
    return [cq.Solid.extrudeLinear(cq.Face.makeFromWires(w), cq.Vector(0, 0, h)) for w in closed]


def mesh_volume(so):
    """망 부피 — OCC Volume()(GProp)은 주기 스플라인 돌출에서 1~2 % 틀려서 망으로 센다."""
    import numpy as np
    v, t = so.tessellate(0.001, 0.1); V = np.array([x.toTuple() for x in v])
    return float(sum(np.dot(V[a], np.cross(V[b], V[c])) for a, b, c in t) / 6)


def length(s):
    closed, opened = sketch_wires(s, XY)
    return sum(w.Length() for w in closed + opened)


# ── 1) 분석: 항목마다 좋은 예 · 나쁜 예 ──
s, l = rect_sketch(50, 30); s.solve(); A = s.sketch_analysis()
ok("분석 좋은 예: 사각형 완전 구속 · 고리 1 · 이상 없음",
   A["ok"] and A["loops"] == 1 and not A["open_ends"] and A["constraint"]["state"] == "full", A["text"].replace("\n", " | "))

s = Sketch(); p = [s.point(0, 0), s.point(40, 0), s.point(40, 20), s.point(0, 20)]
for i in range(3): s.line_pts(p[i], p[i + 1])
A = s.sketch_analysis()
ok("열린 끝점 나쁜 예: ㄷ 자 → 2곳 · 고리 0", len(A["open_ends"]) == 2 and A["loops"] == 0 and A["open_chains"] == 1 and not A["ok"], str(A["open_ends"]))

s = Sketch(); l, p = rect(s, 0, 0, 40, 20); s.line_pts(p[1], p[0])   # 아래 변을 거꾸로 한 번 더
A = s.sketch_analysis()
ok("겹친 요소 나쁜 예: 같은 선 두 번", len(A["overlaps"]) == 1 and not A["ok"], str(A["overlaps"]))
s = Sketch(); rect(s, 0, 0, 40, 20); s.line(10, 0, 30, 0)                # 한 줄 위 일부 겹침
A = s.sketch_analysis()
ok("겹친 요소 나쁜 예: 한 줄 위 일부 겹침", any(set(o) == {("l", 0), ("l", 4)} for o in A["overlaps"]), str(A["overlaps"]))
s = Sketch(); s.circle(0, 0, 10); s.circle(0, 0, 10); A = s.sketch_analysis()
ok("겹친 요소 나쁜 예: 같은 원 두 번", len(A["overlaps"]) == 1, str(A["overlaps"]))
s = Sketch(); rect(s, 0, 0, 40, 20); s.circle(20, 10, 5); A = s.sketch_analysis()
ok("겹침·교차 좋은 예: 사각형 안 구멍 → 고리 2 · 이상 없음", A["ok"] and A["loops"] == 2 and not A["overlaps"] and not A["crossings"], A["text"].split("\n")[2])

s = Sketch(); p = [s.point(0, 0), s.point(40, 20), s.point(40, 0), s.point(0, 20)]
for i in range(4): s.line_pts(p[i], p[(i + 1) % 4])                   # 나비 넥타이
A = s.sketch_analysis()
ok("자기 교차 나쁜 예: 나비 넥타이 → (20,10) 한 곳", len(A["crossings"]) == 1 and math.dist(A["crossings"][0][2], (20, 10)) < 1e-6 and not A["ok"], str(A["crossings"]))
s = Sketch(); rect(s, 0, 0, 40, 20); s.circle(40, 10, 5); A = s.sketch_analysis()
ok("자기 교차 나쁜 예: 원이 변을 가로지름 → 2곳", len(A["crossings"]) == 2, str([c[2] for c in A["crossings"]]))
s = Sketch(); s.ellipse(0, 0, 30, 10, angle=20); A = s.sketch_analysis()
ok("자기 교차 좋은 예: 타원 스스로 안 꼬임", not A["crossings"] and A["loops"] == 1 and A["ok"], A["text"].split("\n")[-1])
s = Sketch(); p = [s.point(0, 0), s.point(40, 0), s.point(40, 20), s.point(0, 20), s.point(20, 0)]
for i in range(4): s.line_pts(p[i], p[(i + 1) % 4])
s.line_pts(p[4], s.point(20, 10)); A = s.sketch_analysis()
ok("T 자 나쁜 예: 선 끝이 변 가운데에 닿음", len(A["touches"]) == 1 and not A["ok"], str(A["touches"]))

s = Sketch(); rect(s, 0, 0, 40, 20); s.point(100, 100); A = s.sketch_analysis()
ok("고립 점 나쁜 예: 아무 데도 안 쓰인 점", A["isolated"] == [4], str(A["isolated"]))
s = Sketch(); s.polygon(0, 0, 10, 6); A = s.sketch_analysis()
ok("고립 점 좋은 예: 다각형 가운데(구속에 쓰는 보조점)는 고립 아님", not A["isolated"] and len(A["construction"]) == 1 and A["ok"], str(A["construction"]))

s = Sketch(); rect(s, 0, 0, 10, 10); rect(s, 20, 0, 10, 10); s.circle(50, 5, 3); s.line(0, 30, 10, 30); A = s.sketch_analysis()
ok("닫힌 고리 수: 사각형 둘 + 원 = 3, 열린 줄 1", A["loops"] == 3 and A["open_chains"] == 1, f"{A['loops']} / {A['open_chains']}")

s, l = rect_sketch(50, 30); s.cons = [c for c in s.cons if not (c[0] == "length" and c[1] == l[1])]; s.solve(); A = s.sketch_analysis()
ok("구속 덜: 세로 치수 뺌 → under, 자유도 1", A["constraint"]["state"] == "under" and A["constraint"]["dof"] == 1 and "덜 구속" in A["text"], A["text"].split("\n")[-2])
s, l = rect_sketch(50, 30); s.add("length", l[2], 50.0); s.solve(); A = s.sketch_analysis()
ok("구속 넘침: 위 변 치수를 한 번 더 → over", A["constraint"]["state"] == "over" and A["constraint"]["redundant"] and "넘친 구속" in A["text"], str(A["constraint"]))

# ── 2) 타원 · 코닉 ──
a, b = 50.0, 20.0
h = ((a - b) / (a + b)) ** 2
ram = math.pi * (a + b) * (1 + 3 * h / (10 + math.sqrt(4 - 3 * h)))   # 라마누잔 둘레
s = Sketch(); E = s.ellipse(10, 5, a, b, angle=30)
L1 = length(s)
ok("타원 둘레(매끈 곡선) 오차 < 0.5 %", abs(L1 - ram) / ram < 0.005, f"{L1:.4f} vs {ram:.4f} ({abs(L1 - ram) / ram * 100:.4f} %)")
sm = s.spline_samples(E["spline"]); L2 = sum(math.dist(p, q) for p, q in zip(sm, sm[1:]))
ok("타원 둘레(꺾은선 근사 curves()) 오차 < 0.5 %", abs(L2 - ram) / ram < 0.005, f"{L2:.4f} ({abs(L2 - ram) / ram * 100:.4f} %)")
sol = extrude(s, 10.0); V = sum(mesh_volume(x) for x in sol)
ok("타원 돌출: 유효 입체 · 망 부피 ≈ π·a·b·h (0.5 %)", len(sol) == 1 and sol[0].isValid() and abs(V - math.pi * a * b * 10) / (math.pi * a * b * 10) < 0.005, f"{V:.2f} vs {math.pi * a * b * 10:.2f}")
p0 = s.pts[E["points"][0]]
ok("타원 각 30°: 첫 점이 장축 끝", math.dist(p0, (10 + a * math.cos(math.radians(30)), 5 + a * math.sin(math.radians(30)))) < 1e-9, str(p0))
s.add("x", E["center"], 0.0).add("y", E["center"], 0.0); s.solve()
ok("타원 중심 옮기면 모양째 따라옴 · 자유도 0", math.dist(s.pts[E["points"][0]], (a * math.cos(math.radians(30)), a * math.sin(math.radians(30)))) < 1e-6 and s.dof() == 0, f"dof={s.dof()}")

s = Sketch(); C = s.conic((0, 0), (40, 0), (20, 30), 0.5)
P0, P2, T = (0, 0), (40, 0), (20, 30)
sh = conic_mid = SM.conic_point(P0, P2, T, 0.5, 0.5)
M = (20, 0); want = (M[0] + 0.5 * (T[0] - M[0]), M[1] + 0.5 * (T[1] - M[1]))
ok("코닉 rho=0.5: 어깨점 = 현 가운데 + rho·(접선점 − 현 가운데)", math.dist(sh, want) < 1e-12, str(sh))
for rho in (0.3, 0.7):   # 어깨점 규칙이 rho 마다 맞는지
    q = SM.conic_point(P0, P2, T, rho, 0.5)
    ok(f"코닉 rho={rho}: 어깨점 위치", math.dist(q, (20, 30 * rho)) < 1e-12, str(q))
ln = s.line_pts(C["end"], C["start"])
A = s.sketch_analysis(); sol = extrude(s, 5.0)
area = 2 / 3 * 40 * 15   # 포물선 조각 넓이 = 2/3 · 밑변 · 높이(꼭짓점 높이 = 30/2)
ok("코닉 + 밑변 선 → 닫힌 고리, 돌출 부피 = 포물선 넓이 × 5 (0.5 %)",
   A["ok"] and A["loops"] == 1 and len(sol) == 1 and abs(sol[0].Volume() - area * 5) / (area * 5) < 0.005, f"{sol[0].Volume() if sol else 0:.3f} vs {area * 5:.3f}")
tang = (s.pts[C["points"][1]][0] - 0, s.pts[C["points"][1]][1] - 0)
ok("코닉: 시작 접선이 접선점 쪽", abs(math.atan2(tang[1], tang[0]) - math.atan2(30, 20)) < 0.05, f"{math.degrees(math.atan2(tang[1], tang[0])):.2f}°")

# ── 3) 교선 ──
box = cq.Solid.makeBox(40, 20, 10)
s = Sketch(); pl = cq.Plane(cq.Vector(0, 0, 5), cq.Vector(1, 0, 0), cq.Vector(0, 0, 1)); R = s.intersect_3d(box, pl)
A = s.sketch_analysis()
ok("교선: 상자 40×20×10 를 z=5 로 → 선 4 · 둘레 120 · 고리 1 · 고정(완전 구속)",
   len(R) == 4 and abs(length(s) - 120) < 1e-6 and A["loops"] == 1 and A["ok"] and A["constraint"]["state"] == "full", A["text"].split("\n")[-2])
cyl = cq.Solid.makeCylinder(10, 30)
s = Sketch(); R = s.intersect_3d(cyl, cq.Plane(cq.Vector(0, 0, 12), cq.Vector(1, 0, 0), cq.Vector(0, 0, 1)))
ok("교선: 원통 r10 을 z=12 로 → 원, 길이 2π·10", abs(length(s) - 2 * math.pi * 10) < 1e-6 and len(s.circles) == 1 and abs(s.circles[0][1] - 10) < 1e-9, f"{length(s):.4f}")
s = Sketch(); R = s.intersect_3d(cyl, "XZ")
ok("교선: 원통을 축 품은 XZ 평면으로 → 20×30 사각형, 둘레 100", abs(length(s) - 100) < 1e-6 and s.sketch_analysis()["loops"] == 1, f"{length(s):.4f}")
sph = cq.Solid.makeSphere(10)
s = Sketch(); s.intersect_3d(sph, cq.Plane(cq.Vector(0, 0, 6), cq.Vector(1, 0, 0), cq.Vector(0, 0, 1)))
ok("교선: 구 r10 을 z=6 으로 → r8 원, 길이 2π·8", abs(length(s) - 2 * math.pi * 8) < 1e-5, f"{length(s):.4f}")
cone = cq.Solid.makeCone(10, 0, 20)   # z=0 에서 r10, 꼭짓점 z=20
s = Sketch(); s.intersect_3d(cone, "XZ")
want = 20 + 2 * math.hypot(10, 20)
ok("교선: 원뿔을 XZ 로 → 삼각형 둘레 20 + 2·√500, 돌출됨", abs(length(s) - want) < 1e-5 and len(extrude(s)) == 1, f"{length(s):.4f} vs {want:.4f}")
s = Sketch(); s.intersect_3d(box, cq.Plane(cq.Vector(0, 0, 50), cq.Vector(1, 0, 0), cq.Vector(0, 0, 1)))
ok("교선: 안 만나는 평면 → 요소 없음", not s.lines and not s.circles and not s.splines)

# ── 4) 실루엣 ──
cylx = cq.Solid.makeCylinder(10, 50, cq.Vector(0, 5, 0), cq.Vector(1, 0, 0))
s = Sketch(); R, skip = s.project_silhouette(cylx, "XY")
ys = sorted(round(s.pts[s.lines[i][0]][1], 9) for k, i in R if k == "l")
xs = sorted({round(s.pts[p][0], 9) for k, i in R if k == "l" for p in s.lines[i]})
ok("실루엣: X 축 원통(가운데 y=5, r10) → y=-5 · y=15 두 선, x 0~50", ys == [-5, 15] and xs == [0, 50] and len(R) == 2, f"y={ys} x={xs}")
s = Sketch(); R, skip = s.project_silhouette(cylx, cq.Plane(cq.Vector(0, 0, 40), cq.Vector(1, 0, 0), cq.Vector(0, 0, 1)))
ok("실루엣: 평면을 z=40 으로 올려도 같은 자리", sorted(round(s.pts[s.lines[i][0]][1], 9) for k, i in R) == [-5, 15])
s = Sketch(); R, skip = s.project_silhouette(cylx, "XZ")
zs = sorted(round(s.pts[s.lines[i][0]][1], 9) for k, i in R if k == "l")
ok("실루엣: 같은 원통을 XZ 에 → 평면 y 좌표(=−z) ±10", zs == [-10, 10], str(zs))
conex = cq.Solid.makeCone(10, 5, 20, cq.Vector(0, 0, 0), cq.Vector(1, 0, 0))
s = Sketch(); R, skip = s.project_silhouette(conex, "XY")
segs = sorted(tuple(sorted((round(s.pts[p][0], 6), round(s.pts[p][1], 6)) for p in s.lines[i])) for k, i in R if k == "l")
ok("실루엣: 원뿔대(r10→r5, 길이 20) → (0,±10)-(20,±5) 두 선",
   segs == sorted([((0.0, -10.0), (20.0, -5.0)), ((0.0, 10.0), (20.0, 5.0))]), str(segs))
s = Sketch(); R, skip = s.project_silhouette(cq.Solid.makeSphere(10, cq.Vector(3, 4, 7)), "XY")
ok("실루엣: 구(가운데 3,4,7 r10) → (3,4) 둘레 r10 원, 길이 2π·10",
   abs(length(s) - 2 * math.pi * 10) < 1e-5 and all(abs(math.dist(s.pts[c], (3, 4)) - 10) < 1e-6 or math.dist(s.pts[c], (3, 4)) < 1e-6 for c in range(len(s.pts))), f"{length(s):.4f}")
s = Sketch(); R, skip = s.project_silhouette(cq.Solid.makeCylinder(10, 30), "XY")
ok("실루엣: 축이 평면에 수직인 원통 → 건너뜀 + 이유", not R and skip and "나란하지" in skip[0], str(skip))
prof = cq.Workplane("XZ").polyline([(0, 0), (8, 0), (12, 10), (6, 20), (0, 20)]).close().revolve(360, (0, 0, 0), (0, 1, 0)).val()
s = Sketch(); R, skip = s.project_silhouette(prof, "XY")   # 회전축 = Z, XY 에 수직 → 건너뜀
s2 = Sketch(); R2, _ = s2.project_silhouette(prof, "XZ")   # 축(Z)이 XZ 와 나란함 → 단면 윤곽(꺾인 옆선)
xs2 = sorted({round(abs(s2.pts[p][0]), 6) for k, i in R2 if k == "l" for p in s2.lines[i]})
ok("실루엣: 회전체(원뿔 면 이어 붙임) XZ 투영 → 옆선 꼭짓점 |x| = 8 · 12 · 6", 8.0 in xs2 and 12.0 in xs2 and 6.0 in xs2 and not R, str(xs2))

print(f"{cnt - bad}/{cnt}", "ALL PASS" if not bad else f"{bad} FAIL")
sys.exit(1 if bad else 0)
