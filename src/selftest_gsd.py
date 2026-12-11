# 곡면 설계(hutia_gsd) 자체 시험 — python selftest_gsd.py
import sys, os, math, time, tempfile
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, cadquery as cq
import hutia_gsd as G

ok = []
def check(name, cond, info=""):
    ok.append(bool(cond)); print(("통과 " if cond else "실패 ") + name, info, flush=True)

t0 = time.time()
# 1 돌출 곡면 · 회전 곡면
e = G.curve([(0, 0), (10, 4), (20, 0)])
s = G.extrude_surf(e, (0, 0, 1), 15)
check("돌출 곡면 넓이 = 선 길이 × 15", abs(s.Area() - e.Length() * 15) < 1e-3, round(s.Area(), 3))
line = cq.Edge.makeLine(cq.Vector(10, 0, 0), cq.Vector(10, 0, 30))
r = G.revolve_surf(line, 360)
check("회전 곡면(원통) 넓이 = 2πrh", abs(r.Area() - 2 * math.pi * 10 * 30) < 1e-2, round(r.Area(), 3))

# 2 블렌드: 높이가 다른 두 판(z0 · z10)을 G1 로 잇기
A = cq.Face.makePlane(20, 20, cq.Vector(-10, 0, 0), cq.Vector(0, 0, 1))      # x -20~0
B = cq.Face.makePlane(20, 20, cq.Vector(30, 0, 10), cq.Vector(0, 0, 1))      # x 20~40
ea = max(A.Edges(), key=lambda x: x.Center().x); eb = min(B.Edges(), key=lambda x: x.Center().x)
bf, rep = G.blend(A, ea, B, eb)
check("블렌드 이음 틈 < 0.01mm", rep["G0"] < 0.01, rep)
check("블렌드 접선 꺾임 < 0.5°", rep["G1"] < 0.5, rep)
sh, info = G.join([A, bf, B], 1e-3)
check("블렌드 + 두 판 붙이기 = 면 3 · 한 껍질", info["faces"] == 3, info)

# 3 채우기: 상자 윗면을 빼고 생긴 구멍을 옆면과 G1 로 채우기(곡면 상자에서)
box = cq.Workplane().box(20, 20, 10).edges("|Z").fillet(4).val()
top = max(box.Faces(), key=lambda f: f.Center().z)
rest = [f for f in box.Faces() if not f.isSame(top)]
bnd = []
for ed in top.Edges():
    nb = next(f for f in rest if any(ed.isSame(x) for x in f.Edges()))
    bnd.append((ed, nb))
ff, rep = G.fill(bnd, points=[(0, 0, 6.0)], cont="G1")
check("채우기 경계 틈 < 0.01mm", rep["G0"] < 0.01, rep)
so, info = G.join(rest + [ff], 1e-3, solid=True)
check("채운 면으로 다시 닫힌 입체", info["closed"] and so.Volume() > box.Volume(), (round(so.Volume(), 1), round(box.Volume(), 1)))

# 4 늘이기: 곡면 띠를 umax 쪽으로 10mm
w = G.extrude_surf(G.curve([(0, 0), (10, 3), (20, 0)]), (0, 0, 1), 10)
ext = G.extend(w, "vmax", 10.0)
zl = max(ext.BoundingBox().zlen, G.extend(w, "umax", 10.0).BoundingBox().zlen)
check("늘이기: 높이 10 → 20(곧은 쪽)", abs(zl - 20) < 0.05,
      round(zl, 3))
ext2 = G.extend(w, "umin,umax", 5.0)
check("늘이기: 양쪽 끝 넓이 커짐", ext2.Area() > w.Area() + 1.0, (round(w.Area(), 1), round(ext2.Area(), 1)))

# 5 나누기 · 자르기
cyl = G.revolve_surf(cq.Edge.makeLine(cq.Vector(10, 0, 0), cq.Vector(10, 0, 30)), 360)
pl = cq.Face.makePlane(100, 100, cq.Vector(0, 0, 12), cq.Vector(0, 0, 1))
parts = G.split(cyl, pl)
check("나누기: 원통을 z12 로 → 2조각, 넓이 합 같음", len(parts) == 2 and abs(sum(p.Area() for p in parts) - cyl.Area()) < 1e-2,
      [round(p.Area(), 1) for p in parts])
plane = cq.Face.makePlane(60, 60, cq.Vector(0, 0, 20), cq.Vector(0, 0, 1))
tr = G.trim(cyl, plane, keep_a=(10, 0, 5), keep_b=(0, 0, 20))
fa = tr.Faces()
check("자르기: 원통 아래 + 뚜껑 원판 = 면 2, 뚜껑 넓이 πr²", len(fa) == 2 and any(abs(f.Area() - math.pi * 100) < 0.05 for f in fa),
      [round(f.Area(), 2) for f in fa])

# 6 붙이기 → 입체
bx = cq.Solid.makeBox(10, 20, 30)
s6, info = G.join(bx.Faces(), 1e-3, solid=True)
check("붙이기: 상자 6면 → 입체 부피 6000", info["closed"] and abs(s6.Volume() - 6000) < 1e-3, info)
try:
    G.join(bx.Faces()[:5], 1e-3, solid=True); check("열린 껍질은 입체 거절", False)
except RuntimeError as ex:
    check("열린 껍질은 입체 거절(열린 모서리 알림)", "열린 모서리" in str(ex), str(ex))

# 7 제브라 그림
png = os.path.join(tempfile.gettempdir(), "selftest_gsd_zebra.png")
G.zebra_png(sh, png, view=(0.3, -1, -0.5), title="blend zebra")
check("제브라 그림 파일", os.path.exists(png) and os.path.getsize(png) > 5000, png)

print(f"\n자체 시험 {sum(ok)}/{len(ok)} 통과 ({time.time()-t0:.1f}초)")
sys.exit(0 if all(ok) else 1)
