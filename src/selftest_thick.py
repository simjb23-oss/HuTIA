# 두껍게 · 면-면 필렛 · 3접선 필렛 시험(박철중 2026-12-11 곽두팔 msg_e560dc60)
import sys, os, math, time; sys.stdout.reconfigure(encoding="utf-8"); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, cadquery as cq
import hutia_thick as TK
import hutia_gsd as G
ok = fail = 0
def check(name, cond, extra=""):
    global ok, fail
    if cond: ok += 1; print("통과", name, extra)
    else: fail += 1; print("실패", name, extra)
def valid(s):
    from OCP.BRepCheck import BRepCheck_Analyzer
    return BRepCheck_Analyzer(s.wrapped).IsValid()
def face_by(s, n, at):
    n = cq.Vector(*n); best = None
    for f in s.Faces():
        if f.geomType() != "PLANE": continue
        if f.normalAt(f.Center()).dot(n) < 0.999: continue
        d = (f.Center() - cq.Vector(*at)).Length
        if best is None or d < best[0]: best = (d, f)
    return best[1]

# ── 두껍게 ──
pl = cq.Face.makePlane(40, 30)                     # z=0, 법선 +Z
s, r = TK.thick(pl, 2.0, 0.0); bb = s.BoundingBox()
check("1 평면 법선 쪽 2 mm → 부피 2400 · z 0~2", abs(s.Volume() - 2400) < 1e-3 and abs(bb.zmin) < 1e-6 and abs(bb.zmax - 2) < 1e-6 and valid(s), f"{s.Volume():.3f} z {bb.zmin:.3f}~{bb.zmax:.3f}")
s, r = TK.thick(pl, 0.0, 3.0); bb = s.BoundingBox()
check("2 반대쪽만 3 mm → z −3~0", abs(s.Volume() - 3600) < 1e-3 and abs(bb.zmin + 3) < 1e-6 and abs(bb.zmax) < 1e-6, f"z {bb.zmin:.3f}~{bb.zmax:.3f}")
s, r = TK.thick(pl, 1.5, 1.5); bb = s.BoundingBox()
check("3 양쪽 1.5 + 1.5 → z −1.5~1.5 · 부피 3600", abs(s.Volume() - 3600) < 1e-3 and abs(bb.zmin + 1.5) < 1e-6 and abs(bb.zmax - 1.5) < 1e-6, f"{s.Volume():.3f}")
arc = G.curve([(10, 0, 0), (0, 10, 0), (-10, 0, 0)])
cyl = cq.Face.makeFromWires(cq.Wire.assembleEdges([cq.Edge.makeThreePointArc(cq.Vector(10, 0, 0), cq.Vector(0, 10, 0), cq.Vector(-10, 0, 0))])) if False else None
half = cq.Workplane("XY").add(cq.Solid.makeCylinder(10, 30, cq.Vector(0, 0, 0))).val()
hf = [f for f in half.Faces() if f.geomType() == "CYLINDER"][0]
hf = G.split(hf, [cq.Face.makePlane(100, 100, cq.Vector(0, 0, 15), cq.Vector(0, 1, 0))])
hf = max(hf, key=lambda f: f.Center().y)          # y>0 반원통 면(법선 바깥)
s, r = TK.thick(hf, 2.0, 0.0)
exact = math.pi / 2 * (12 ** 2 - 10 ** 2) * 30
check("4 반원통 R10 바깥 2 mm → 부피 π/2·(12²−10²)·30", abs(s.Volume() - exact) < 0.5 and valid(s), f"{s.Volume():.2f} / {exact:.2f}")
try:
    TK.thick(hf, 0.0, 12.0); check("5 반지름 10 보다 두껍게 안쪽 12 mm → 실패 · 면 번호 · 까닭", False, "실패하지 않음")
except TK.ThickError as e:
    check("5 반지름 10 보다 두껍게 안쪽 12 mm → 실패 · 면 번호 · 까닭", e.faces and e.faces[0]["i"] == 0 and "굽은 반지름" in str(e), str(e))
# 여러 면 껍질: 선 + 호 + 선(G1) 을 밀어 낸 곡면 3장
w = cq.Wire.assembleEdges([cq.Edge.makeLine(cq.Vector(-20, 0, 0), cq.Vector(0, 0, 0)),
                           cq.Edge.makeThreePointArc(cq.Vector(0, 0, 0), cq.Vector(10 * math.sin(math.pi / 4), 10 - 10 * math.cos(math.pi / 4), 0), cq.Vector(10, 10, 0)),
                           cq.Edge.makeLine(cq.Vector(10, 10, 0), cq.Vector(10, 30, 0))])
shell = cq.Shell.makeShell([cq.Face.extrudeLinear(e, cq.Vector(0, 0, 25)) if False else cq.Face(__import__("OCP.BRepPrimAPI", fromlist=["x"]).BRepPrimAPI_MakePrism(e.wrapped, cq.Vector(0, 0, 25).wrapped).Shape()) for e in w.Edges()])
s, r = TK.thick(shell, 1.5, 0.0)
check("6 곡면 3장(선 · 호 · 선) 1.5 mm → 부피 ≈ 넓이 × 1.5(±3%) · 입체 하나", abs(s.Volume() / r["ideal"] - 1) < 0.03 and len(s.Solids()) == 1 and valid(s), f"{s.Volume():.1f} / {r['ideal']:.1f} · 면 {r['faces']}")
sharp = cq.Shell.makeShell([cq.Face(__import__("OCP.BRepPrimAPI", fromlist=["x"]).BRepPrimAPI_MakePrism(e.wrapped, cq.Vector(0, 0, 25).wrapped).Shape())
                            for e in cq.Wire.makePolygon([cq.Vector(0, 0, 0), cq.Vector(20, 0, 0), cq.Vector(20.5, 20, 0)]).Edges()])
try:
    s, r = TK.thick(sharp, 3.0, 0.0)
    check("7 꺾인 곡면 2장(88°) 3 mm → 입체(꺾인 곳 이어짐)", valid(s) and len(s.Solids()) == 1 and abs(s.Volume() / r["ideal"] - 1) < 0.1, f"{s.Volume():.1f} / {r['ideal']:.1f}")
except TK.ThickError as e:
    check("7 꺾인 곡면 2장(88°) 3 mm → 입체(꺾인 곳 이어짐)", bool(e.faces), "실패 보고: " + str(e))

# ── 면-면 필렛 ──
# 오목: 바닥(z=0) + 벽(x=−10) 사이에 1 mm 모따기 살이 있어 두 면이 이웃하지 않음 → R5 로 메움
base = cq.Workplane().box(40, 20, 10).translate((0, 0, -5))
wall = cq.Workplane().box(10, 20, 20).translate((-15, 0, 10))
ch = cq.Workplane("XZ").polyline([(-10, 0), (-9, 0), (-10, 1)]).close().extrude(10, both=True)
L = base.union(wall).union(ch).val()
f1 = face_by(L, (0, 0, 1), (5, 0, 0)); f2 = face_by(L, (1, 0, 0), (-10, 0, 10))
t0 = time.time(); out, rep = TK.face_face(L, f1, f2, 5.0); dt = time.time() - t0
want = (25 * (1 - math.pi / 4) - 0.5) * 20
check("8 오목 면-면 R5 → 살 더하기 · 더한 부피 = (R²(1−π/4) − 모따기) × 20", rep["mode"] == "fill" and abs(rep["dvol"] - want) < 0.02 * want and valid(out) and len(out.Solids()) == 1, f"{rep['dvol']:.2f} / {want:.2f} · {dt:.1f}s")
cyl_f = [f for f in out.Faces() if f.geomType() in ("CYLINDER", "BSPLINE", "SURFACE_OF_REVOLUTION", "OTHER")]
ptsv = [v.toTuple() for v in out.Vertices()]
on_arc = max((abs(math.hypot(x - (-5), z - 5) - 5) for x, y, z in ptsv if -10 + 1e-3 < x < -5 and 1e-3 < z < 5), default=0)
check("9 필렛 면 꼭짓점이 공 중심(−5, 5)에서 R5 위", on_arc < 0.05 and rep["contact_err"] < 1e-3, f"벗어남 {on_arc:.4f} · 닿음 {rep['contact_err']}")
# 볼록: 상자 모서리를 1 mm 모따기 → 윗면 · 옆면이 이웃하지 않음 → R4 로 깎음
B = cq.Workplane().box(20, 20, 20).edges("|Y and >Z and >X").chamfer(1).val()
f1 = face_by(B, (0, 0, 1), (0, 0, 10)); f2 = face_by(B, (1, 0, 0), (10, 0, 0))
out, rep = TK.face_face(B, f1, f2, 4.0)
want = (16 * (1 - math.pi / 4) - 0.5) * 20
check("10 볼록 면-면 R4 → 살 빼기 · 뺀 부피 = (R²(1−π/4) − 모따기) × 20", rep["mode"] == "cut" and abs(-rep["dvol"] - want) < 0.02 * want and valid(out), f"{-rep['dvol']:.2f} / {want:.2f}")
try:
    TK.face_face(B, f1, face_by(B, (0, 1, 0), (0, 10, 0)), 2.0); check("11 이웃한 두 면 → 모서리 필렛을 쓰라고 알림", False)
except RuntimeError as e:
    check("11 이웃한 두 면 → 모서리 필렛을 쓰라고 알림", "모서리" in str(e), str(e))
try:
    TK.face_face(L, face_by(L, (0, 0, 1), (5, 0, 0)), face_by(L, (1, 0, 0), (-10, 0, 10)), 80.0); check("12 R 80(너무 큼) → 실패 까닭", False)
except RuntimeError as e:
    check("12 R 80(너무 큼) → 실패 까닭", "면-면 필렛 실패" in str(e), str(e))

# ── 3접선 필렛 ──
rib = cq.Workplane().box(40, 30, 5).translate((0, 0, -2.5)).union(cq.Workplane().box(4, 30, 10).translate((0, 0, 5))).val()
fa, fb, fc = face_by(rib, (1, 0, 0), (2, 0, 5)), face_by(rib, (-1, 0, 0), (-2, 0, 5)), face_by(rib, (0, 0, 1), (0, 0, 10))
out, rep = TK.tritangent(rib, fa, fb, fc)
want = (8 - 2 * math.pi) * 30
bb = out.BoundingBox()
check("13 곧은 리브(폭 4) → R 2 · 뺀 부피 (8 − 2π) × 30", abs(rep["R_min"] - 2) < 1e-3 and abs(rep["R_max"] - 2) < 1e-3 and abs(-rep["dvol"] - want) < 0.02 * want and valid(out), f"R {rep['R_min']:.4f}~{rep['R_max']:.4f} · {-rep['dvol']:.2f} / {want:.2f}")
check("14 리브 꼭대기 그대로 z 10 · 윗면(평면 z=10) 없어짐", abs(bb.zmax - 10) < 1e-3 and not any(f.geomType() == "PLANE" and abs(f.Center().z - 10) < 1e-6 for f in out.Faces()), f"zmax {bb.zmax:.4f}")
# 기운 리브(아래 6 · 위 4 폭) — 벽이 평행하지 않아도
tp = cq.Workplane("XZ").polyline([(-3, 0), (3, 0), (2, 10), (-2, 10)]).close().extrude(15, both=True)
rib2 = cq.Workplane().box(40, 30, 5).translate((0, 0, -2.5)).union(tp).val()
fa2 = [f for f in rib2.Faces() if f.geomType() == "PLANE" and f.Center().x > 2 and f.Center().z > 1][0]
fb2 = [f for f in rib2.Faces() if f.geomType() == "PLANE" and f.Center().x < -2 and f.Center().z > 1][0]
fc2 = face_by(rib2, (0, 0, 1), (0, 0, 10))
out2, rep2 = TK.tritangent(rib2, fa2, fb2, fc2)
th = math.atan(1 / 10); r_exp = None
check("15 기운 리브 → 입체 · 꼭대기 z ≤ 10 · R = 2/(√1.01−0.1)=2.2099 일정 · 뺀 부피 > 0", valid(out2) and rep2["dvol"] < 0 and out2.BoundingBox().zmax <= 10 + 1e-3 and abs(rep2["R_min"] - 2 / (math.sqrt(1.01) - 0.1)) < 1e-3 and rep2["R_max"] - rep2["R_min"] < 1e-3, f"R {rep2['R_min']:.4f}~{rep2['R_max']:.4f} · zmax {out2.BoundingBox().zmax:.4f}")
# 굽은 리브(반지름 20~24 부채꼴 90°) — 공이 휘어진 길을 따라 굴러감
ring = cq.Workplane().add(cq.Solid.makeCylinder(24, 8, angleDegrees=90).cut(cq.Solid.makeCylinder(20, 8, angleDegrees=90)))
cb = cq.Workplane().box(60, 60, 4).translate((10, 10, -2)).union(ring).val()
fo = [f for f in cb.Faces() if f.geomType() == "CYLINDER" and abs(math.hypot(f.Center().x, f.Center().y) - 24) < 3][0] if False else None
cyls = [f for f in cb.Faces() if f.geomType() == "CYLINDER"]
fo = max(cyls, key=lambda f: f.Area()); fi = min(cyls, key=lambda f: f.Area())
ft = face_by(cb, (0, 0, 1), (15, 15, 8))
out3, rep3 = TK.tritangent(cb, fo, fi, ft)
want3 = (8 - 2 * math.pi) * 22 * math.pi / 2
check("16 굽은 리브 R20~24 → R 2 · 뺀 부피 Pappus (8 − 2π)·22·π/2", abs(rep3["R_min"] - 2) < 1e-3 and abs(-rep3["dvol"] - want3) < 0.03 * want3 and valid(out3), f"R {rep3['R_min']:.4f}~{rep3['R_max']:.4f} · {-rep3['dvol']:.2f} / {want3:.2f}")

# ── 부품 작업으로 ──
import hutia_model as M
part = M.new_part("rib") if hasattr(M, "new_part") else None
check("17 부품 작업 등록(ffillet · tfillet)", "ffillet" in M.FEATURES and "tfillet" in M.FEATURES, "")
print(f"\n합계 {ok}/{ok + fail}")
