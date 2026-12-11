"""hutia_gsd_more8 자체 시험(김춘배 2026-12-11) — 차수 변환: 올리기는 모양 · 자른 자국 그대로, 내리기는 근사 + 벗어남 보고."""
import sys, time, math
import numpy as np
import cadquery as cq
import hutia_gsd_more8 as D

res = []
def ok(name, cond, info=""):
    res.append(bool(cond)); print(("통과 " if cond else "실패 ") + name, info)
t0 = time.time()

holed = cq.Workplane().box(50, 50, 10).faces(">Z").workplane().hole(10).faces(">Z").val()
o, r = D.to_degree(holed, 5, 5); r = r[0]
ok("구멍 평면 1×1 → 5×5", (r["before"]["du"], r["after"]["du"], r["after"]["dv"]) == (1, 5, 5), D.text([r]))
ok("올리기: 구멍 그대로(테두리 2) · 넓이 같음", len(o.Wires()) == 2 and abs(o.Area() - holed.Area()) < 0.01 * holed.Area() and o.isValid(), f"{holed.Area():.1f} → {o.Area():.1f}")
ok("올리기: 벗어남 0 · 풀림 없음", r["dev"] == 0 and not r["untrimmed"])
cyl = cq.Workplane().cylinder(20, 10).faces(cq.selectors.TypeSelector("CYLINDER")).val()
o, r = D.to_degree(cyl, 4, 3); r = r[0]
rr = [math.hypot(*o.positionAt(a, b).toTuple()[:2]) for a in (0.1, 0.5, 0.9) for b in (0.2, 0.8)]
ok("원통 → 차수 4×3, 반지름 10 그대로", r["after"]["du"] >= 4 and r["after"]["dv"] >= 3 and max(abs(x - 10) for x in rr) < 1e-6, D.text([r]))
sph = cq.Workplane().sphere(10).faces().val()
o, r = D.to_degree(sph, 5, 5); r = r[0]
ok("구 → 5×5, 곡면 위 점 반지름 10", (r["after"]["du"], r["after"]["dv"]) == (5, 5) and max(abs(o.positionAt(a, b).Length - 10) for a in (0.2, 0.5, 0.8) for b in (0.3, 0.7)) < 1e-6, D.text([r]))
pts = [[cq.Vector(x * 10, y * 10, 3 * math.sin(x * 0.9) * math.cos(y * 0.7)) for y in range(8)] for x in range(8)]
ff = cq.Face.makeSplineApprox([[p for p in row] for row in pts], minDeg=5, maxDeg=5) if hasattr(cq.Face, "makeSplineApprox") else None
if ff is None:
    from OCP.GeomAPI import GeomAPI_PointsToBSplineSurface
    from OCP.TColgp import TColgp_Array2OfPnt
    from OCP.gp import gp_Pnt
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    arr = TColgp_Array2OfPnt(1, 8, 1, 8)
    for i in range(8):
        for j in range(8):
            arr.SetValue(i + 1, j + 1, gp_Pnt(*pts[i][j].toTuple()))
    ff = cq.Face(BRepBuilderAPI_MakeFace(GeomAPI_PointsToBSplineSurface(arr, 5, 5).Surface(), 1e-6).Face())
info = D.surface_info(ff)
o, r = D.to_degree(ff, 3, 3); r = r[0]
ok("자유곡면 5차 → 3차 내리기", (r["after"]["du"], r["after"]["dv"]) == (3, 3) and info["du"] == 5, D.text([r]))
ok("내리기 벗어남 작음(< 0.01mm) · 보고됨", 0 < r["dev"] < 0.01, f"{r['dev']:.5f} mm")
o2, r2 = D.to_degree(ff, 2, 2)
ok("2차까지 내리면 벗어남이 더 큼", r2[0]["dev"] >= r["dev"], f"{r2[0]['dev']:.5f} mm")
cut = ff.split(cq.Face.makePlane(400, 400, (35, 0, 0), (1, 0, 0))) if hasattr(ff, "split") else None
piece = min(cut.Faces(), key=lambda f: f.Center().x)
o3, r3 = D.to_degree(piece, 7, 7)
ok("자른 자유곡면 올리기 → 넓이 그대로(자른 자국 유지)", abs(o3.Area() - piece.Area()) < 1e-3 * piece.Area() and not r3[0]["untrimmed"], f"{piece.Area():.1f} → {o3.Area():.1f}")
# 모서리
arc = cq.Edge.makeCircle(15, angle1=0, angle2=120)
o, r = D.to_degree(arc, 6); r = r[0]
ok("원호 → 6차, 길이 그대로", r["after"]["d"] == 6 and abs(o.Length() - arc.Length()) < 1e-6, D.text([r]))
sp = cq.Edge.makeSpline([cq.Vector(x, math.sin(x / 5) * 8, 0) for x in range(0, 60, 4)])
o, r = D.to_degree(sp, 3); r = r[0]
ok("스플라인 3차 그대로 → 3차(올리기 길, 벗어남 0)", r["after"]["d"] == 3 and r["dev"] == 0)
o, r = D.to_degree(sp, 2); r = r[0]
ok("스플라인 3 → 2차 근사, 벗어남 보고", r["after"]["d"] == 2 and 0 < r["dev"] < 0.05, f"{r['dev']:.4f} mm")
o, r = D.to_degree(cq.Compound.makeCompound([holed, cyl]), 5)
ok("면 여러 장 한 번에", len(r) == 2 and len(o.Faces()) == 2, D.text(r))
for bad in (0, 12):
    try:
        D.to_degree(holed, bad); ok(f"차수 {bad} 거절", False)
    except RuntimeError as e:
        ok(f"차수 {bad} 거절", "차수" in str(e), str(e))
print(f"\n{sum(res)}/{len(res)} 통과 · {time.time() - t0:.1f}s")
sys.exit(0 if all(res) else 1)
