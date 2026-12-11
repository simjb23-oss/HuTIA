# 좌표계 · 평면 나선 시험(조태산) — python selftest_axis_system.py  (HUTIA_SRC 에서 hutia_model.py 를 찾는다)
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for cand in [os.environ.get("HUTIA_SRC", ""), os.getcwd(), os.path.join(os.getcwd(), "src")]:
    if cand and os.path.exists(os.path.join(cand, "hutia_model.py")):
        sys.path.insert(0, cand)
        break
import numpy as np  # noqa: E402
import cadquery as cq  # noqa: E402
import hutia_model as M  # noqa: E402
import hutia_axis_system as A  # noqa: E402
from hutia_sketch import rect_sketch  # noqa: E402

res = []


def ok(n, c, m=""):
    res.append(bool(c)); print(("[PASS] " if c else "[FAIL] ") + n, m)


def close(a, b, tol=1e-9):
    return np.allclose(np.asarray(a, float), np.asarray(b, float), atol=tol)


def ortho(fr):
    R = np.array([fr["x"], fr["y"], fr["z"]])
    return close(R @ R.T, np.eye(3)) and abs(np.linalg.det(R) - 1) < 1e-9


def raises(fn):
    try:
        fn()
    except RuntimeError:
        return True
    return False


# 1. 좌표계 만들기
fr = A.frame((1, 2, 3), (2, 0, 0), (1, 5, 0))
ok("frame: Y 를 X 에 수직으로 맞춤 · 오른손", ortho(fr) and close(fr["y"], (0, 1, 0)) and close(fr["z"], (0, 0, 1)))
ok("frame: X · Y 나란하면 오류", raises(lambda: A.frame((0, 0, 0), (1, 0, 0), (3, 0, 0))))
fr = A.frame_3pt((0, 0, 0), (0, 0, 10), (5, 0, 3))
ok("frame_3pt: X=+Z, Y=+X, Z=+Y", close(fr["x"], (0, 0, 1)) and close(fr["y"], (1, 0, 0)) and close(fr["z"], (0, 1, 0)))
fr = A.rotate(A.frame(), rz=90)
ok("rotate rz 90: X→+Y", ortho(fr) and close(fr["x"], (0, 1, 0)) and close(fr["y"], (-1, 0, 0)))
fr = A.rotate(A.frame(), rx=30, ry=-20, rz=45)
ok("rotate 세 축: 직교 유지", ortho(fr))
fr = A.frame((10, 0, 0), (0, 1, 0), (0, 0, 1))
p = (3, 4, 5)
ok("to_world · to_local 왕복", close(A.to_local(fr, A.to_world(fr, p)), p) and close(A.to_world(fr, (1, 0, 0)), (10, 1, 0)))
box = cq.Workplane("XY").box(20, 20, 10, centered=(True, True, False)).val()
top = max(box.Faces(), key=lambda f: f.Center().z)
edge = next(e for e in top.Edges() if abs(e.startPoint().y - e.endPoint().y) > 1)
fr = A.frame_face(top, edge)
ok("frame_face: 윗면 가운데 · Z=+Z · X=모서리 방향", close(fr["origin"], (0, 0, 10), 1e-6) and close(fr["z"], (0, 0, 1)) and abs(abs(fr["x"][1]) - 1) < 1e-9)
pl = A.planes(A.frame((0, 0, 5), (0, 1, 0), (0, 0, 1)))
ok("planes: XY 법선=Z · YZ 법선=X · ZX 법선=Y",
   close(pl["XY"].zDir.toTuple(), (1, 0, 0)) and close(pl["YZ"].zDir.toTuple(), (0, 1, 0)) and close(pl["ZX"].zDir.toTuple(), (0, 0, 1)))
ok("axis_edges: 길이 30 세 개", [round(e.Length(), 6) for e in A.axis_edges(fr)] == [30.0] * 3)

# 2. 작업 「axis」 — 다시 만들기 · 스케치 평면 · 파라미터 식 · 기준 좌표계
ok("FEATURES 에 axis(좌표계) 등록", M.FEATURES.get("axis", ("",))[0] == "좌표계")
part = M.new_part("시험")
ax = M.new_feature(part, "axis", ox=50.0, oy=0.0, oz=0.0, rz=90.0)
sk = M.new_feature(part, "sketch", plane=f"{ax['id']}.XY", sk=rect_sketch(20, 10)[0].to_dict())
pad = M.new_feature(part, "pad", sketch=sk["id"], depth=7.0)
solid, err, _ = M.rebuild(part)
bb = solid.val().BoundingBox() if solid is not None else None
ok("좌표계 XY 위 스케치 → 돌출: 오류 없음", not err, err)
ok("돌출 위치: x 40~50 · 돌린 사각(가로 10, 세로 20) · z 0~7",
   bb is not None and abs(bb.xlen - 10) < 1e-6 and abs(bb.ylen - 20) < 1e-6 and abs(bb.zmin) < 1e-6 and abs(bb.zmax - 7) < 1e-6
   and abs(bb.xmax - 50) < 1e-6, bb and (bb.xmin, bb.xmax, bb.ylen, bb.zmax))
part["features"][0]["params"]["oz"] = "=h*2"
solid, err, _ = M.rebuild(part, env={"h": 15})
bb = solid.val().BoundingBox() if solid is not None else None
ok("파라미터 식 oz==h*2 → 돌출이 z 30 으로 따라감", not err and bb is not None and abs(bb.zmin - 30) < 1e-6, err)
part["features"][1]["params"]["plane"] = f"{ax['id']}.YZ"
solid, err, _ = M.rebuild(part, env={"h": 15})
bb = solid.val().BoundingBox() if solid is not None else None
ok("좌표계 YZ 평면 스케치: 돌출 방향 = 좌표계 X(+Y)", not err and bb is not None and abs(bb.ylen - 7) < 1e-6, err)
ax2 = M.new_feature(part, "axis", ox=0.0, oy=0.0, oz=10.0, base=ax["id"])
part["features"].insert(1, part["features"].pop())   # 기준 좌표계 바로 뒤로
M.rebuild(part, env={"h": 15})
a2 = part["_ctx"].axes[ax2["id"]] if hasattr(part["_ctx"], "axes") else None
if a2 is None:   # _Ctx 가 axes 를 안 들고 있으면 직접 계산
    ctx = {"env": {"h": 15}, "planes": {}, "axes": {}}
    for g in part["features"][:2]:
        A._register(g["id"], A.feature_frame(M.resolved_params(g, ctx["env"]), ctx), ctx)
    a2 = ctx["axes"][ax2["id"]]
ok("base 좌표계 안의 원점: (50,0,30)+Z10 → (50,0,40), X=+Y", close(a2["origin"], (50, 0, 40), 1e-9) and close(a2["x"], (0, 1, 0)))
bad = M.new_part("오류")
M.new_feature(bad, "axis", base="없는id")
_, err, _ = M.rebuild(bad)
ok("없는 기준 좌표계 → 그 작업만 오류", len(err) == 1 and "기준 좌표계" in list(err.values())[0], err)
import hutia_partdesign as PD  # noqa: E402
part2 = M.new_part("PD")
ax = M.new_feature(part2, "axis", ox=0.0, oy=0.0, oz=0.0, xx=0.0, xy=1.0, xz=0.0, yx=0.0, yy=0.0, yz=1.0)
sk = M.new_feature(part2, "sketch", plane=f"{ax['id']}.XY", sk=rect_sketch(5, 5)[0].to_dict())
pl = PD.sketch_plane(part2, sk["id"], None)
ok("hutia_partdesign.sketch_plane 도 좌표계 평면을 찾음(법선 +X)", close(pl.zDir.toTuple(), (1, 0, 0)))

# 3. 평면 나선
w = A.spiral(5, "angle_radius", r1=25, turns=4)
P = np.array([w.positionAt(t).toTuple() for t in np.linspace(0, 1, 400)])
ok("나선: 평면 위(z=0)", np.abs(P[:, 2]).max() < 1e-6)
r = np.linalg.norm(P[:, :2], axis=1)
ok("나선: 시작 반지름 5 · 끝 반지름 25", abs(r[0] - 5) < 1e-6 and abs(r[-1] - 25) < 1e-6, (r[0], r[-1]))
ang = np.unwrap(np.arctan2(P[:, 1], P[:, 0]))
ok("나선: 반시계 4 바퀴", abs((ang[-1] - ang[0]) / (2 * math.pi) - 4) < 0.02, (ang[-1] - ang[0]) / (2 * math.pi))
L_exact = sum(math.hypot(5 + 20 * t, 20 / (8 * math.pi)) * 8 * math.pi / 20000 for t in (np.arange(20000) + 0.5) / 20000)
ok("나선: 길이가 계산값과 0.1% 안", abs(w.Length() - L_exact) / L_exact < 1e-3, (w.Length(), L_exact))
w = A.spiral(10, "angle_pitch", turns=3, pitch=2, cw=True)
P = np.array([w.positionAt(t).toTuple() for t in np.linspace(0, 1, 300)])
ang = np.unwrap(np.arctan2(P[:, 1], P[:, 0])); r = np.linalg.norm(P[:, :2], axis=1)
ok("나선 바퀴·피치: 시계 3 바퀴 · 끝 반지름 16", abs((ang[-1] - ang[0]) / (2 * math.pi) + 3) < 0.02 and abs(r[-1] - 16) < 1e-6)
ok("나선 반지름·피치: 30→10, 피치 -4 → 5 바퀴", A.spiral_params(30, "radius_pitch", r1=10, pitch=-4) == (30.0, 10.0, 5.0))
w = A.spiral(0, "angle_radius", r1=20, turns=2.5, center=(10, 0, 0), normal=(1, 0, 0), xdir=(0, 0, 1), start=90)
P = np.array([w.positionAt(t).toTuple() for t in np.linspace(0, 1, 300)])
ok("나선: 기울인 평면(x=10) 위 · 가운데에서 시작 · 시작각 90°",
   np.abs(P[:, 0] - 10).max() < 1e-6 and np.linalg.norm(P[0] - (10, 0, 0)) < 1e-9 and w.isValid())
e0 = np.array(w.positionAt(0.0).toTuple()); s = A.spiral_points(0, 20, 2.5, (10, 0, 0), (1, 0, 0), (0, 0, 1), 90)
ok("나선: 시작각 90° 이면 첫 방향이 xdir 에서 90° 돈 쪽(-Y)", s[1][1] < 0 and abs(s[1][2]) < abs(s[1][1]))
ok("나선 오류: 피치 부호 틀림 · 끝 반지름 음수 · 모르는 방식",
   raises(lambda: A.spiral(5, "radius_pitch", r1=20, pitch=-1)) and raises(lambda: A.spiral(5, "angle_pitch", turns=3, pitch=-2))
   and raises(lambda: A.spiral(5, "zz", r1=1, turns=1)))
import hutia_gsd as G  # noqa: E402
ok("hutia_gsd.spiral 로도 부를 수 있음", G.spiral is A.spiral)
sw = cq.Solid.sweep(cq.Wire.makeCircle(0.8, cq.Vector(5, 0, 0), cq.Vector(0, 1, 0)), [], A.spiral(5, "angle_radius", r1=25, turns=2), isFrenet=True)
ok("나선 길로 스윕(원 단면) → 닫힌 입체", sw.isValid() and sw.Volume() > 0, round(sw.Volume(), 2))

print(f"\n{sum(res)}/{len(res)} 통과")
sys.exit(0 if all(res) else 1)
