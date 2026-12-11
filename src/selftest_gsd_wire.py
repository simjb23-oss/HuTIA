# 3D 와이어프레임 · 투영 · 교차선 자체 시험 (박철중 2026-12-10, 곽두팔 msg_5a4de642 3·4)
import sys, os, time, math
sys.stdout.reconfigure(encoding="utf-8"); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, cadquery as cq
import hutia_gsd as G
t0 = time.time(); ok = []
def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)
V = lambda v: np.array([v.X, v.Y, v.Z])
P = lambda v: np.array(v.toTuple())
# 점
a = G.point_xyz(0, 0, 0); b = G.point_xyz(30, 0, 0); c = G.point_xyz(0, 40, 0)
check("점(좌표)", np.allclose(V(b), [30, 0, 0]))
arc = cq.Edge.makeThreePointArc(cq.Vector(0, 0, 0), cq.Vector(10, 10, 0), cq.Vector(20, 0, 0))
check("점(곡선 위 · 비율 0.5) = 호 가운데", np.allclose(V(G.point_on_curve(arc, 0.5)), [10, 10, 0], atol=1e-6))
check("점(곡선 위 · 누른 자리 가까이)", np.linalg.norm(V(G.point_on_curve(arc, near=(19, 3, 5))) - [19.54, 3.0, 0]) < 0.3, str(V(G.point_on_curve(arc, near=(19, 3, 5))).round(2)))
cyl = next(f for f in cq.Solid.makeCylinder(10, 30).Faces() if f.geomType() == "CYLINDER")
q = V(G.point_on_surface(cyl, (20, 0, 12)))
check("점(면 위) = 원통에 내린 발 (10,0,12)", np.allclose(q, [10, 0, 12], atol=1e-6), str(q.round(3)))
# 선
L = G.line_2pt(a, b); check("선(두 점) 길이 30", abs(L.Length() - 30) < 1e-9)
try:
    G.line_2pt(a, a); same = False
except RuntimeError:
    same = True
check("같은 두 점 → 알림", same)
T = G.line_tangent(arc, (10, 10.2, 0), 15)
check("선(접선) 호 꼭대기 → x 방향 15", abs(T.Length() - 15) < 1e-6 and abs(P(T.endPoint())[1] - 10) < 1e-3 and abs(abs(P(T.endPoint())[0] - 10) - 15) < 1e-3, str(P(T.endPoint()).round(3)))
Nl = G.line_normal(cyl, (13, 0, 5), 8)
check("선(법선) 원통 바깥으로 8 → 끝 (18,0,5)", np.allclose(P(Nl.endPoint()), [18, 0, 5], atol=1e-6), str(P(Nl.endPoint()).round(3)))
# 평면
pl = G.plane_3pt(a, b, c, 50)
o, n = G.plane_of(pl); check("평면(세 점) 법선 ±Z · 넓이 50²", abs(abs(n[2]) - 1) < 1e-9 and abs(pl.Area() - 2500) < 1e-6)
po = G.plane_offset(pl, 12, 40); o2, n2 = G.plane_of(po)
check("평면(띄움 12) — 같은 법선 · 거리 12", np.allclose(n2, n) and abs((o2 - o) @ n - 12) < 1e-9)
ax = G.line_2pt(a, b)
pa = G.plane_angle(pl, ax, 90, 40); o3, n3 = G.plane_of(pa)
check("평면(각도 90°, x 축 둘레) — 법선 ±Y · 축 지남", abs(abs(n3[1]) - 1) < 1e-9 and abs(o3[1]) < 1e-9 and abs(o3[2]) < 1e-9, str(n3.round(4)))
pa30 = G.plane_angle(pl, ax, 30); check("평면(각도 30°) — 처음 평면과 30°", abs(math.degrees(math.acos(abs(G.plane_of(pa30)[1] @ n))) - 30) < 1e-6)
try:
    G.plane_offset(cyl, 3); notplane = False
except RuntimeError as e:
    notplane = "평면이 아닌" in str(e)
check("굽은 면으로 평면 띄움 → 알림", notplane)
try:
    G.plane_3pt(a, b, G.point_xyz(60, 0, 0)); col = False
except RuntimeError:
    col = True
check("한 줄 위 세 점 → 알림", col)
# 3D 스플라인 · 나선
pts = [G.point_xyz(*p) for p in [(0, 0, 0), (20, 10, 5), (40, 0, 15), (60, -10, 5)]]
sp = G.spline3d(pts)
check("3D 스플라인: 고른 점 모두 지남", all(min(np.linalg.norm(G._dense(sp, 800)[0] - V(p), axis=1)) < 0.05 for p in pts))
spc = G.spline3d(pts, closed=True); check("닫힌 스플라인", spc.IsClosed())
hx = G.helix(5, 20, 8)
E = hx.Edges()[0]; ends = (P(hx.startPoint()), P(hx.endPoint()))
check("나선 피치 5 · 높이 20 · 반지름 8 → 4바퀴, 길이 ≈ 4·√((2π8)²+5²)", abs(hx.Length() - 4 * math.hypot(2 * math.pi * 8, 5)) < 0.5 and abs(ends[1][2] - 20) < 1e-3, f"{hx.Length():.2f}")
hb = G.helix(5, 10, 8, base=(100, 0, 0), axis=(1, 0, 0))
check("나선 축 X · 시작 (100,…)", abs(P(hb.endPoint())[0] - 110) < 1e-3)
# 투영 · 교차선
cylH = next(f for f in cq.Solid.makeCylinder(20, 60, cq.Vector(-30, 0, 0), cq.Vector(1, 0, 0)).Faces() if f.geomType() == "CYLINDER")   # x 축 누운 원통 r20
line = cq.Edge.makeLine(cq.Vector(5, -10, 40), cq.Vector(25, 10, 40))
pz = G.project([line], cylH, direction=(0, 0, -1))
pts_z = np.array([P(e.positionAt(t)) for e in pz.Edges() for t in np.linspace(0, 1, 11)])
on = np.abs(np.hypot(pts_z[:, 1], pts_z[:, 2]) - 20).max()
check("투영(−Z 방향) 선 → 원통 위(반지름 20) · 위쪽", on < 1e-3 and pts_z[:, 2].min() > 0, f"면에서 {on:.5f} · 선 {len(pz.Edges())}개")
pn = G.project([line], cylH)
pts_n = np.array([P(e.positionAt(t)) for e in pn.Edges() for t in np.linspace(0, 1, 11)])
check("투영(수직) → 원통 위", np.abs(np.hypot(pts_n[:, 1], pts_n[:, 2]) - 20).max() < 1e-2, f"{np.abs(np.hypot(pts_n[:, 1], pts_n[:, 2]) - 20).max():.5f}")
plz = G.plane_offset(G.plane_3pt(a, b, c, 200), 10, 200)    # z = 10 평면
ix = G.intersect(cylH, plz)
pi_ = np.array([P(e.positionAt(t)) for e in ix.Edges() for t in np.linspace(0, 1, 11)])
check("교차선: 누운 원통 ∩ z10 평면 → y = ±√300 두 줄", len(ix.Edges()) == 2 and np.allclose(np.abs(pi_[:, 1]), math.sqrt(300), atol=1e-4) and np.allclose(pi_[:, 2], 10, atol=1e-6), f"{len(ix.Edges())}줄")
try:
    G.intersect(cylH, G.plane_offset(plz, 50, 200)); miss = False
except RuntimeError:
    miss = True
check("안 만나는 두 면 → 알림", miss)
print(f"\n자체 시험 {sum(ok)}/{len(ok)} 통과 ({time.time() - t0:.1f}초)")
sys.exit(0 if all(ok) else 1)
