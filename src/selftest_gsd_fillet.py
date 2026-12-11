# 면 이음 필렛 시험 2 — 원통+바닥 · 휜 면 두 장 · 가변 R (박철중 2026-12-10, 곽두팔 msg_5a4de642 보충 1)
import sys, os, time, math
sys.stdout.reconfigure(encoding="utf-8"); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, cadquery as cq
from OCP.TColgp import TColgp_Array2OfPnt
from OCP.gp import gp_Pnt
from OCP.GeomAPI import GeomAPI_PointsToBSplineSurface
from OCP.GeomAbs import GeomAbs_C2
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
import hutia_gsd as G
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "gsd")
os.makedirs(OUT, exist_ok=True); t0 = time.time(); ok = []
def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)
rect = lambda x0, x1, y0, y1, z: cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(x0, y0, z), cq.Vector(x1, y0, z), cq.Vector(x1, y1, z), cq.Vector(x0, y1, z)], close=True))
def bsurf(fn, us, vs):
    arr = TColgp_Array2OfPnt(1, len(us), 1, len(vs))
    for i, u in enumerate(us):
        for j, v in enumerate(vs):
            arr.SetValue(i + 1, j + 1, gp_Pnt(*map(float, fn(u, v))))
    return cq.Face(BRepBuilderAPI_MakeFace(GeomAPI_PointsToBSplineSurface(arr, 3, 8, GeomAbs_C2, 1e-5).Surface(), 1e-6).Face())
def samples(face, k=25):
    from OCP.BRepTools import BRepTools
    from OCP.BRep import BRep_Tool
    S = BRep_Tool.Surface_s(face.wrapped); u0, u1, v0, v1 = BRepTools.UVBounds_s(face.wrapped)
    return np.array([G._v(S.Value(u, v)) for u in np.linspace(u0, u1, k) for v in np.linspace(v0, v1, 9)])
def rad_err(fil, rp):
    """필렛 면 점 → 가장 가까운 공 중심까지 거리가 그 자리 R 인가(최대 어긋남 mm)"""
    C = rp["centers"]; Rr = rp["radii"]
    from scipy.interpolate import interp1d
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]
    Cd = interp1d(s, C, axis=0)(np.linspace(0, s[-1], 2000)); Rd = np.interp(np.linspace(0, s[-1], 2000), s, Rr)
    err = 0.0
    for p in samples(fil):
        d = np.linalg.norm(Cd - p, axis=1); i = int(np.argmin(d)); err = max(err, abs(d[i] - Rd[i]))
    return err
fil_of = lambda sh: max(sh.Faces(), key=lambda f: f.geomType() == "BSPLINE" and f.Area() < 5000)

# 1 원통(반지름 20, 높이 30) + 바닥 — R5 → 바깥 도넛 띠
cyl = next(f for f in cq.Solid.makeCylinder(20, 30).Faces() if f.geomType() == "CYLINDER")
floor = rect(-50, 50, -50, 50, 0)
sh, rp = G.shape_fillet(floor, cyl, 5.0)
fil = next(f for f in sh.Faces() if f.geomType() == "BSPLINE")
ideal = 2 * math.pi * 5 * (25 * math.pi / 2 - 5)
check("원통+바닥 R5: 둥근 면 넓이 = 도넛 1/4 띠", abs(fil.Area() - ideal) < 2.0, f"{fil.Area():.1f} / 이론 {ideal:.1f}")
check("원통+바닥 R5: 공 중심 반지름 25 · 높이 5", np.allclose(np.linalg.norm(rp["centers"][:, :2], axis=1), 25, atol=0.02) and np.allclose(rp["centers"][:, 2], 5, atol=0.02))
e = rad_err(fil, rp); check("원통+바닥 R5: 둥근 면이 어디서나 R5(어긋남 0.05 mm 안)", e < 0.05, f"{e:.4f} mm")
check("원통+바닥 R5: 접선 이음(0.5° 안)", rp["G1"] < 0.5, f"{rp['G1']:.3f}°")
ar = sorted(round(f.Area(), 0) for f in sh.Faces() if f.geomType() != "BSPLINE")
check("원통+바닥 R5: 바닥은 반지름 25 밖 · 원통은 높이 5 위만 남음", abs(ar[0] - 2 * math.pi * 20 * 25) < 3 and abs(ar[1] - (100 * 100 - math.pi * 625)) < 3, str(ar))
G.zebra_png(sh, os.path.join(OUT, "gsd_fillet_cyl_zebra.png"), view=(1, -1.3, -0.8), title="cylinder + floor  R5")

# 2 휜 면 두 장 — 물결 바닥 z = 2 sin(x/15)·cos(y/40) + 휜 벽 y = 4 sin(x/30)
wave = bsurf(lambda u, v: (u, v, 2 * math.sin(u / 15) * math.cos(v / 40)), np.linspace(0, 100, 26), np.linspace(-2, 60, 14))
wall = bsurf(lambda u, v: (u, 4 * math.sin(u / 30) - 6, v), np.linspace(0, 100, 26), np.linspace(-8, 40, 10))
sh, rp = G.shape_fillet(wave, wall, 4.0)
fil = min(sh.Faces(), key=lambda f: f.Area())
d1 = max(abs(np.linalg.norm(c - G._proj(wave, c)) - 4) for c in rp["centers"]); d2 = max(abs(np.linalg.norm(c - G._proj(wall, c)) - 4) for c in rp["centers"])
check("휜 면 두 장 R4: 공 중심이 두 면에서 모두 4 mm", d1 < 0.02 and d2 < 0.02, f"{d1:.4f} · {d2:.4f}")
e = rad_err(fil, rp); check("휜 면 두 장 R4: 둥근 면이 어디서나 R4(0.05 mm 안)", e < 0.05, f"{e:.4f} mm")
check("휜 면 두 장 R4: 두 닿는 선 모두 접선(0.5° 안) · 틈 0.01 mm 안", rp["G1"] < 0.5 and rp["G0"] < 0.01, f"{rp['G1']:.3f}° · {rp['G0']:.4f} mm")
check("휜 면 두 장: 두 면 자름 → 면 3장", len(sh.Faces()) == 3 and rp["trimmed"] == 2, str(len(sh.Faces())))
G.zebra_png(sh, os.path.join(OUT, "gsd_fillet_curved_zebra.png"), view=(0.35, -1, -0.9), stripes=18, title="curved + curved  R4 (zebra)")
rp_c = rp

# 3 가변 R — 바닥 + 벽(길이 100), R 3 → 8
wallp = cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(0, 0, 0), cq.Vector(100, 0, 0), cq.Vector(100, 0, 40), cq.Vector(0, 0, 40)], close=True))
fl = rect(0, 100, 0, 60, 0)
sh, rp = G.shape_fillet(fl, wallp, 3.0, R_end=8.0)
fil = next(f for f in sh.Faces() if f.geomType() == "BSPLINE")
C, Rr = rp["centers"], rp["radii"]
x0 = C[np.argmin(Rr)][0]; x1 = C[np.argmax(Rr)][0]
check("가변 R: 시작 R3 · 끝 R8", abs(Rr.min() - 3) < 1e-6 and abs(Rr.max() - 8) < 1e-6 and min(x0, x1) < 1 and max(x0, x1) > 99, f"R3 @x{x0:.1f} · R8 @x{x1:.1f}")
xs = C[:, 0]; lin = 3 + 5 * (xs - min(x0, x1)) / 100 if x0 < x1 else 3 + 5 * (max(x0, x1) - xs) / 100
check("가변 R: 공 중심이 (x, R, R) — 두 면에 R 만큼(0.01 mm 안)", np.max(np.abs(C[:, 1] - Rr)) < 0.01 and np.max(np.abs(C[:, 2] - Rr)) < 0.01 and np.max(np.abs(Rr - lin)) < 0.02)
e = rad_err(fil, rp); check("가변 R: 둥근 면이 자리마다 그 R(0.05 mm 안)", e < 0.05, f"{e:.4f} mm")
check("가변 R: 접선 이음(0.5° 안)", rp["G1"] < 0.5, f"{rp['G1']:.3f}°")
exact = sum(math.pi / 2 * r for r in [3 + 5 * t for t in np.linspace(0, 1, 2001)]) * (100 / 2000)
check("가변 R: 둥근 면 넓이 ≈ ∫ π/2·R dx", abs(fil.Area() - exact) / exact < 0.01, f"{fil.Area():.1f} / {exact:.1f}")
ar = sorted(round(f.Area()) for f in sh.Faces() if f.geomType() != "BSPLINE")
check("가변 R: 바닥 · 벽이 닿는 선(R 따라 비스듬)에서 잘림", abs(ar[0] - (100 * 40 - 550)) < 5 and abs(ar[1] - (100 * 60 - 550)) < 5, str(ar))
G.zebra_png(sh, os.path.join(OUT, "gsd_fillet_variable_zebra.png"), view=(1, 1.2, -0.9), title="variable R 3 -> 8")
try:
    G.shape_fillet(fl, wallp, 3.0, R_end=500.0); big = False
except RuntimeError as ex:
    big = True
check("가변 R 이 너무 크면 알림(엉뚱한 면 안 만듦)", big)
print(f"\n자체 시험 {sum(ok)}/{len(ok)} 통과 ({time.time() - t0:.1f}초)")
sys.exit(0 if all(ok) else 1)
