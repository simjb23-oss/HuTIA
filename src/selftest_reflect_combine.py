# 반사선 · 반사선 구배 · 솔리드 콤바인 시험(주철민) — python selftest_reflect_combine.py  (HUTIA_SRC 에서 hutia_model.py 를 찾는다)
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for cand in [os.environ.get("HUTIA_SRC", ""), r"C:\hutia_run\hu-cad\src", os.getcwd(), os.path.join(os.getcwd(), "src")]:
    if cand and os.path.exists(os.path.join(cand, "hutia_model.py")):
        sys.path.insert(0, cand)
        break
import numpy as np  # noqa: E402
import cadquery as cq  # noqa: E402
import hutia_model as M  # noqa: E402
import hutia_reflect_combine as RC  # noqa: E402
from hutia_sketch import Sketch, rect_sketch  # noqa: E402
from OCP.BRepGProp import BRepGProp_Face  # noqa: E402
from OCP.BRepTools import BRepTools  # noqa: E402
from OCP.gp import gp_Pnt, gp_Vec  # noqa: E402

res = []


def ok(n, c, m=""):
    res.append(bool(c)); print(("[PASS] " if c else "[FAIL] ") + n, "" if c else m, flush=True)


def raises(fn):
    try:
        fn()
    except RuntimeError:
        return True
    return False


def samples(e, k=40):
    return [np.array(e.positionAt(t / k).toTuple()) for t in range(k + 1)]


def min_draft(shape, d, skip_planes=True, k=24):
    """평면 아닌 면의 표본 법선 n·d 최솟값(면 안쪽 점만)."""
    from OCP.BRepClass import BRepClass_FaceClassifier
    from OCP.TopAbs import TopAbs_IN
    from OCP.gp import gp_Pnt2d
    lo = 9.0; cls = BRepClass_FaceClassifier()
    for f in shape.Faces():
        if skip_planes and f.geomType() == "PLANE":
            continue
        g = BRepGProp_Face(f.wrapped); u0, u1, v0, v1 = BRepTools.UVBounds_s(f.wrapped)
        for u in np.linspace(u0, u1, k):
            for v in np.linspace(v0, v1, k):
                cls.Perform(f.wrapped, gp_Pnt2d(u, v), 1e-7)
                if cls.State() != TopAbs_IN:
                    continue
                P, N = gp_Pnt(), gp_Vec(); g.Normal(u, v, P, N)
                n = np.array([N.X(), N.Y(), N.Z()]); n /= np.linalg.norm(n)
                lo = min(lo, n @ d)
    return lo


Z = np.array([0.0, 0, 1])

# ── 반사선 ──
sph = cq.Workplane().sphere(10).val()
e = RC.reflect_line(sph, (0, 0, 1), 0)
ok("구 · 실루엣: 닫힌 선 하나", len(e) == 1 and e[0].IsClosed(), len(e))
ps = samples(e[0])
ok("구 · 실루엣: 적도(z=0, 반지름 10)", all(abs(p[2]) < 1e-4 and abs(math.hypot(p[0], p[1]) - 10) < 1e-4 for p in ps),
   max(abs(p[2]) for p in ps))
ok("구 · 실루엣 길이 = 2π·10", abs(e[0].Length() - 20 * math.pi) < 1e-3, e[0].Length())
e = RC.reflect_line(sph, (0, 0, 1), 10)
ps = samples(e[0]); a = math.radians(10)
ok("구 · 기운 각 10°(tangent): z=10·sin10, 반지름 10·cos10", len(e) == 1 and all(abs(p[2] - 10 * math.sin(a)) < 1e-4 and abs(math.hypot(p[0], p[1]) - 10 * math.cos(a)) < 1e-4 for p in ps))
e = RC.reflect_line(sph, (0, 0, 1), 60, mode="normal")
ok("구 · 법선 각 60°(normal): z=5", len(e) == 1 and all(abs(p[2] - 5) < 1e-4 for p in samples(e[0])))
cyl = cq.Workplane("YZ").circle(10).extrude(40).translate((-20, 0, 0)).val()   # X 축 원통
e = RC.reflect_line(cyl, (0, 0, 1), 5)
ok("가로 원통 · 기운 각 5°: 곧은 선 2개", len(e) == 2, len(e))
a = math.radians(5)
good = all(abs(abs(p[1]) - 10 * math.cos(a)) < 1e-4 and abs(p[2] - 10 * math.sin(a)) < 1e-4 for x in e for p in samples(x))
ok("가로 원통 · 선 자리 y=±10·cos5, z=10·sin5", good)
ok("가로 원통 · 선 길이 40", all(abs(x.Length() - 40) < 1e-3 for x in e), [x.Length() for x in e])
ok("세운 원통 · 위 방향: 반사선 없음(면이 늘 나란함 → 각 5° 엔 없음)", RC.reflect_line(cq.Workplane().circle(10).extrude(20).val(), (0, 0, 1), 5) == [])
cone = cq.Solid.makeCone(10, 0, 20)
ok("원뿔 · 반각보다 큰 기운 각: 반사선 없음", RC.reflect_line(cone, (0, 0, 1), 5) == [])
ok("방향 0 거절", raises(lambda: RC.reflect_line(sph, (0, 0, 0))))
ok("모르는 방식 거절", raises(lambda: RC.reflect_line(sph, (0, 0, 1), 0, mode="xx")))

# ── 반사선 구배: 상자 위 가로 원통(아래 볼록이 상자 위로 튀어나와 언더컷) ──
base = cq.Workplane().box(40, 40, 10).translate((0, 0, 5))
body = base.union(cq.Workplane("YZ").circle(10).extrude(40).translate((-20, 0, 15)))
v0 = body.val().Volume()
ok("구배 전: 곡면 구배 모자람(n·d 최소 < 0)", min_draft(body.val(), Z) < -0.3, min_draft(body.val(), Z))
rep = {}
dr = RC.draft_reflect(body, (0, 0, 1), 3, report=rep)
s = dr.val(); v1 = s.Volume()
ok("반사선 구배: 반사선 2개 · 스커트 2개", rep == {"lines": 2, "skirts": 2, "skipped": 0}, rep)
ok("반사선 구배: 하나의 닫힌 입체", len(dr.solids().vals()) == 1 and s.isValid())
md = min_draft(s, Z)
ok("반사선 구배: 모든 곡면 n·d ≥ sin3°", md >= math.sin(math.radians(3)) - 2e-3, md)
# 더해진 부피 = (스커트 아래 넓이 − 원통 아래 넓이) × 40, z 10..15 사이만(그 아래는 상자 안)
a = math.radians(3); yr, zr = 10 * math.cos(a), 15 + 10 * math.sin(a)
yb = yr + (zr - 10) * math.tan(a)
trap = (yr + yb) * (zr - 10)            # 반사선 ~ z=10 사이 사다리꼴(양쪽)
seg = 0.0
for k in range(4000):   # 같은 높이 원통 단면 넓이(z 10..zr) 수치 적분
    z = 10 + (zr - 10) * (k + 0.5) / 4000; seg += 2 * math.sqrt(max(100 - (z - 15) ** 2, 0)) * (zr - 10) / 4000
ok("반사선 구배: 더해진 부피가 계산값과 0.5% 안", abs((v1 - v0) - (trap - seg) * 40) < 0.005 * (trap - seg) * 40, (v1 - v0, (trap - seg) * 40))
bb = s.BoundingBox()
ok("반사선 구배: 상자 밖으로 안 나감(높이 · 폭 그대로)", abs(bb.zmax - 25) < 1e-6 and bb.ymax <= 20 + 1e-6 and abs(bb.zmin) < 1e-6)
ok("각도 0 · 45 거절", raises(lambda: RC.draft_reflect(body, (0, 0, 1), 0)) and raises(lambda: RC.draft_reflect(body, (0, 0, 1), 45)))
ok("반사선 없는 면 거절", raises(lambda: RC.draft_reflect(cq.Workplane().box(10, 10, 10), (0, 0, 1), 2)))
# 구(공) — 닫힌 반사선 → 원뿔대 스커트
ball = cq.Workplane().box(40, 40, 10).translate((0, 0, 5)).union(cq.Workplane().sphere(8).translate((0, 0, 14)))
rep = {}
s2 = RC.draft_reflect(ball, (0, 0, 1), 2, report=rep).val()
ok("공 위 반사선 구배: 닫힌 반사선 1개 · 스커트 반쪽 2개", rep == {"lines": 1, "skirts": 2, "skipped": 0}, rep)
ok("공 위 반사선 구배: 공 윗부분은 그대로(높이 22)", abs(s2.BoundingBox().zmax - 22) < 1e-4 and s2.isValid(), s2.BoundingBox().zmax)
ok("공 위 반사선 구배: 곡면 n·d ≥ sin2°", min_draft(s2, Z) >= math.sin(math.radians(2)) - 2e-3, min_draft(s2, Z))

# ── 작업 종류로 ──
doc = M.new_doc(); part = doc["parts"][0]
M.new_feature(part, "pad", w=40.0, h=40.0, depth=10.0)
sk = Sketch(); sk.circle(0, 15, 10)
s_cyl = M.new_feature(part, "sketch", plane="YZ", sk=sk.to_dict())
M.new_feature(part, "pad", sketch=s_cyl["id"], depth=40.0, mid=1.0)
f_rd = M.new_feature(part, "reflectdraft", angle=3.0)
solid, err, _ = M.rebuild(part)
ok("작업 「반사선 구배」: 오류 없음", not err, err)
ok("작업 「반사선 구배」: 곡면 구배 맞음", solid is not None and min_draft(solid.val(), Z) >= math.sin(math.radians(3)) - 2e-3)
f_rd["params"]["angle"] = "=dang"; doc["params"] = [{"name": "dang", "expr": "2.0"}]
env = M.eval_params(doc)[0]
solid, err, _ = M.rebuild(part, env=env)
ok("작업 「반사선 구배」: 각도에 파라미터 식", not err and min_draft(solid.val(), Z) >= math.sin(math.radians(2)) - 2e-3 and min_draft(solid.val(), Z) < math.sin(math.radians(3)) - 1e-3, err)
f_rd["params"]["dz"] = 0.0
solid, err, _ = M.rebuild(part, env=env)
ok("작업 「반사선 구배」: 방향 0 이면 그 작업만 빨강", f_rd["id"] in err and len(err) == 1, err)

# 솔리드 콤바인: XY 사각 40×20 · XZ 원 Ø20(가운데 x=20) → Y 축 원통 길이 20
doc = M.new_doc(); part = doc["parts"][0]
r, _ = rect_sketch(40, 20)
f1 = M.new_feature(part, "sketch", plane="XY", sk=r.to_dict())
c = Sketch(); c.circle(20, 0, 10)
f2 = M.new_feature(part, "sketch", plane="XZ", sk=c.to_dict())
fc = M.new_feature(part, "combine", profile1=f1["id"], profile2=f2["id"])
solid, err, tools = M.rebuild(part)
ok("솔리드 콤바인: 오류 없음", not err, err)
v = solid.val().Volume()
ok("솔리드 콤바인: 부피 = π·10²·20", abs(v - math.pi * 100 * 20) < 1e-3 * v, v)
bb = solid.val().BoundingBox()
ok("솔리드 콤바인: 자리 x 10..30 · y 0..20 · z −10..10", all(abs(a - b) < 1e-4 for a, b in
   ((bb.xmin, 10), (bb.xmax, 30), (bb.ymin, 0), (bb.ymax, 20), (bb.zmin, -10), (bb.zmax, 10))), (bb.xmin, bb.xmax, bb.ymin, bb.ymax, bb.zmin, bb.zmax))
fc["params"].update(d2x=0.0, d2y=1.0, d2z=1.0)   # 둘째를 기울여 밀기 → 기운 원기둥(단면 넓이는 그대로, 부피 = 넓이×높이 그대로)
solid, err, _ = M.rebuild(part)
ok("솔리드 콤바인: 기운 방향 · 부피 = 수직 높이 × 넓이", not err and abs(solid.val().Volume() - math.pi * 100 * 20) < 2e-3 * math.pi * 100 * 20,
   (err, solid.val().Volume() if solid else None))
fc["params"].update(d2x=1.0, d2y=0.0, d2z=0.0)
solid, err, _ = M.rebuild(part)
ok("솔리드 콤바인: 평면과 나란한 방향 거절(그 작업만 빨강)", fc["id"] in err, err)
fc["params"].update(d2x=0.0, d2z=0.0)
c2 = Sketch(); c2.circle(200, 0, 5)
part["features"][1]["params"]["sk"] = c2.to_dict()
solid, err, _ = M.rebuild(part)
ok("솔리드 콤바인: 안 겹치면 오류 글", fc["id"] in err, err)
# 구멍 있는 단면: 바깥 사각 + 안 원 → 콤바인에도 구멍
part["features"][1]["params"]["sk"] = c.to_dict()
r2, _ = rect_sketch(40, 20); r2.circle(20, 10, 3)
part["features"][0]["params"]["sk"] = r2.to_dict()
solid, err, _ = M.rebuild(part)
ok("솔리드 콤바인: 첫 스케치 구멍(Ø6 Z 방향)도 뚫림", not err and abs(solid.val().Volume() - (math.pi * 100 * 20 - math.pi * 9 * 20)) < 1e-2 * 6283,
   (err, solid.val().Volume() if solid else None))
# 저장 · 불러오기
import json, tempfile  # noqa: E401,E402
pth = os.path.join(tempfile.gettempdir(), "rc_test.hutia")
M.save(doc, pth); d2 = M.load(pth)
s3, err3, _ = M.rebuild(d2["parts"][0])
ok("저장 · 불러오기 뒤 같은 부피", not err3 and abs(s3.val().Volume() - solid.val().Volume()) < 1e-6, err3)

print(f"\n{sum(res)}/{len(res)} 통과")
sys.exit(0 if all(res) else 1)
