# 휴티아 조립 시험 · 김호철 2026-12-10 (H410 65개 조립 하면서 고친 것들)
#   1 비스듬한 두 면 + 한 방향 가운데 맞춤을 한 번에(최소제곱) · 흩뜨려도 1~2번에 제자리
#   2 원통 면을 골라 같은 축(축이 X 방향이어도)
#   3 1° 기운 면이 있어도 맨 끝 면(ext)을 제대로 찾음(빼기 구배)
#   4 외형 상자는 같은 입체면 한 번만 잰다
#   5 옛 구속(맞붙이기 · 고른 면 없는 같은 축)은 그대로
import math, os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
import hutia_model as M
import hutia_assembly as A

ok = 0; bad = 0


def check(name, cond, info=""):
    global ok, bad
    print(("OK   " if cond else "FAIL ") + name + (f"  ({info})" if info else ""))
    ok += bool(cond); bad += (not cond)


def wedge():
    """윗면(z=10) · 비탈 · 옆면이 있는 쐐기."""
    return cq.Workplane("XZ").polyline([(0, 0), (40, 0), (40, 4), (25, 10), (0, 10)]).close().extrude(-20)


def part(doc, name, solid, x=0, y=0, z=0):
    p = M.new_part(name); p["placement"].update(x=x, y=y, z=z); doc["parts"].append(p)
    return p


def idx_of(solid, pred):
    fs = solid.val().Faces()
    return next(k for k, f in enumerate(fs) if pred(f, f.normalAt(f.Center()) if f.geomType() == "PLANE" else None))


# 1 · 비스듬한 면 둘 + y 가운데 맞춤
W = wedge()
top = idx_of(W, lambda f, n: n is not None and n.z > 0.9999)
slope = idx_of(W, lambda f, n: n is not None and 0.1 < n.z < 0.99 and abs(n.y) < 1e-6)
doc = M.new_doc(); doc["parts"] = []
part(doc, "기준", W); part(doc, "쐐기", W, 7, 3, -4)
built = [(W, {}, {}), (W, {}, {})]
A.add(doc, "fix", None, "기준")
A.add(doc, "flush", "기준", "쐐기", base_ref=M.face_ref(W, top), move_ref=M.face_ref(W, top), gap=2.0)
A.add(doc, "flush", "기준", "쐐기", base_ref=M.face_ref(W, slope), move_ref=M.face_ref(W, slope), gap=2.0)
A.add(doc, "center", "기준", "쐐기", off=[0, 5, 0], axes=[[0, 1, 0]])
want = None
errs = A.solve(doc, built)
pl = doc["parts"][1]["placement"]
# 정답: 윗면 2 위 · 비탈 2 밖 · y 5 → z=2, 비탈 법선 n 으로 n·(x,0,z)=2 → x = (2 - n.z*2)/n.x
n = W.val().Faces()[slope].normalAt(W.val().Faces()[slope].Center())
xw = (2 - n.z * 2) / n.x
check("비스듬한 두 면 + 한 방향 가운데 · 오류 없음", not errs, str(errs))
check("비스듬한 두 면 + 한 방향 가운데 · 제자리", abs(pl["x"] - xw) < 1e-6 and abs(pl["y"] - 5) < 1e-6 and abs(pl["z"] - 2) < 1e-6,
      f"{pl['x']:.6f},{pl['y']:.6f},{pl['z']:.6f} / {xw:.6f},5,2")
rnd = random.Random(3); worst = 0
for _ in range(5):
    pl.update(x=rnd.uniform(-30, 30), y=rnd.uniform(-30, 30), z=rnd.uniform(-30, 30))
    A.solve(doc, built)
    worst = max(worst, abs(pl["x"] - xw), abs(pl["y"] - 5), abs(pl["z"] - 2))
check("흩뜨려 5번 · 모두 제자리", worst < 1e-6, f"최대 {worst:.2e}")
A.PASSES, keep = 1, A.PASSES
pl.update(x=20, y=-20, z=13); A.solve(doc, built); A.PASSES = keep
check("한 번(PASSES=1)에 제자리 · 한꺼번에 풀기", abs(pl["x"] - xw) < 1e-6 and abs(pl["z"] - 2) < 1e-6)

# 2 · 원통 면 골라 같은 축(X 방향 축)
tube = cq.Workplane("YZ").circle(10).circle(6).extrude(30)
shaft = cq.Workplane("YZ").circle(6).extrude(50).translate((0, 0, 0))
from OCP.BRepAdaptor import BRepAdaptor_Surface
rad = lambda f: BRepAdaptor_Surface(f.wrapped).Cylinder().Radius()
ti = idx_of(tube, lambda f, n: f.geomType() == "CYLINDER" and abs(rad(f) - 6) < 1e-6)
si = idx_of(shaft, lambda f, n: f.geomType() == "CYLINDER")
doc = M.new_doc(); doc["parts"] = []
part(doc, "관", tube, 0, 20, 30); part(doc, "축", shaft, -10, 3, -7)
built = [(tube, {}, {}), (shaft, {}, {})]
A.add(doc, "fix", None, "관")
A.add(doc, "coaxial", "관", "축", base_ref=M.face_ref(tube, ti), move_ref=M.face_ref(shaft, si))
errs = A.solve(doc, built); pl = doc["parts"][1]["placement"]
check("원통 면 같은 축(X 축)", not errs and abs(pl["y"] - 20) < 1e-6 and abs(pl["z"] - 30) < 1e-6 and abs(pl["x"] + 10) < 1e-9,
      f"{pl} {errs}")

# 3 · 1° 기운 면이 더 높이 솟아도 윗면(max)은 윗면
T = cq.Workplane("XZ").polyline([(0, 0), (60, 0), (60, 10 + 30 * math.tan(math.radians(1))), (30, 10), (0, 10)]).close().extrude(-20)
fs = T.val().Faces()
k_top = [k for k, f in enumerate(fs) if f.normalAt(f.Center()).z > 0.99999]
k_tilt = [k for k, f in enumerate(fs) if 0.999 < f.normalAt(f.Center()).z < 0.9999]
if k_top and k_tilt:
    r = M.face_ref(T, k_top[0])
    f = M.find_face(T, r)
    check("1° 기운 면 옆에서 맨 끝 평면 찾기", f.normalAt(f.Center()).z > 0.99999, f"ext={r.get('ext')}")
else:
    check("1° 기운 면 시험 모양", False, f"top {k_top} tilt {k_tilt}")

# 4 · 외형 상자 한 번만
import time
big = cq.Workplane("XY").box(10, 10, 10)
b1 = M._solid_bb(big); b2 = M._solid_bb(big)
check("외형 상자 다시 안 잼", b1 is b2)

# 5 · 옛 구속
doc = M.new_doc(); doc["parts"] = []
cup = cq.Workplane("XY").circle(30).extrude(40).faces(">Z").shell(-3)
ball = cq.Workplane("XY").circle(10).extrude(15)
part(doc, "컵", cup); part(doc, "통", ball, 50, 50, 80)
built = [(cup, {}, {}), (ball, {}, {})]
A.add(doc, "fix", None, "컵"); A.add(doc, "coaxial", "컵", "통"); A.add(doc, "stack", "컵", "통")
errs = A.solve(doc, built); pl = doc["parts"][1]["placement"]
check("옛 구속(같은 축 + 맞붙이기)", not errs and abs(pl["x"]) < 1e-6 and abs(pl["y"]) < 1e-6 and abs(pl["z"] - 40) < 1e-6, f"{pl} {errs}")
doc["mates"][-1] = {"type": "seat", "base": "컵", "move": "통", "gap": 0.0}
errs = A.solve(doc, built)
check("옛 구속(안쪽 바닥 앉히기)", not errs and abs(pl["z"] - 3) < 1e-6, f"{pl['z']} {errs}")

# 6 · 자동 추정(hutia_asm_infer): 원본 자리에 놓인 컵 · 축 · 뚜껑 → 구속 추정 → 흩뜨려도 제자리
import hutia_asm_infer as I
cup = cq.Workplane("XY").circle(30).extrude(40).faces(">Z").shell(-3)            # 바닥 z=0..3, 벽 r27~30, 높이 40
shaft = cq.Workplane("XY").circle(5).extrude(60).translate((0, 0, 3))           # 바닥 위에 선 축
lid = cq.Workplane("XY").circle(30).circle(5).extrude(4).translate((0, 0, 40))  # 컵 위 · 축이 뚫고 지나감
world = {1: cup, 2: shaft, 3: lid}
F = {i: I.features(s, i) for i, s in world.items()}
res = I.infer(F)
doc = M.new_doc(); doc["parts"] = []
for i in res["order"]:
    part(doc, f"P{i}", world[i])
idx = {i: k for k, i in enumerate(res["order"])}
built = [(world[i], {}, {}) for i in res["order"]]
sk = I.apply(doc, res, {i: f"P{i}" for i in world}, built, idx)
check("자동 추정 · 기준은 컵", res["root"] == 1, str(res["root"]))
check("자동 추정 · 모든 부품 3방향 근거", all(r["weak_dirs"] == 0 for r in res["report"].values()), str(res["report"]))
check("자동 추정 · 원본 자리에서 안 움직임", not A.solve(doc, built) and all(abs(p["placement"][c]) < 1e-6 for p in doc["parts"] for c in "xyz"))
rnd = random.Random(7)
for p in doc["parts"][1:]:
    p["placement"].update(x=rnd.uniform(-20, 20), y=rnd.uniform(-20, 20), z=rnd.uniform(-20, 20))
errs = A.solve(doc, built)
worst = max(abs(p["placement"][c]) for p in doc["parts"] for c in "xyz")
check("자동 추정 · 흩뜨려도 제자리", not errs and worst < 1e-6, f"최대 {worst:.2e} {errs}")



# 7 · 곡면 맞닿음(surface): 공(R10)이 45° 원뿔 자리에 세 점으로 앉음 — 법선 셋이 3방향을 묶어 흩뜨려도 제자리
import hutia_plm as P
r = 10.0; C = cq.Vector(0, 0, 20); s2 = math.sqrt(0.5); pts = []
for k in range(3):
    t = math.radians(120 * k); n = cq.Vector(-math.cos(t) * s2, -math.sin(t) * s2, s2)  # 자리 면 바깥 법선(공 쪽)
    pl, q = n * -r, C - n * r
    pts.append([pl.x, pl.y, pl.z, q.x, q.y, q.z, n.x, n.y, n.z, 0.0])
doc = M.new_doc(); doc["parts"] = []
seat = cq.Workplane("XY").box(60, 60, 20); ball = cq.Workplane("XY").sphere(r)
part(doc, "자리", seat); part(doc, "공", ball, 0, 0, 20)
built = [(seat, {}, {}), (ball, {}, {})]
A.add(doc, "fix", None, "자리"); A.add(doc, "surface", "자리", "공", pts=pts)
check("곡면 맞닿음 · 원본 자리에서 안 움직임", not A.solve(doc, built) and abs(doc["parts"][1]["placement"]["z"] - 20) < 1e-9)
doc["parts"][1]["placement"].update(x=7.0, y=-4.0, z=31.0)
errs = A.solve(doc, built); pl = doc["parts"][1]["placement"]
worst = max(abs(pl["x"]), abs(pl["y"]), abs(pl["z"] - 20))
check("곡면 맞닿음 · 흩뜨려도 제자리(법선 3방향)", not errs and worst < 1e-6, f"최대 {worst:.2e} {errs}")
doc["parts"][0]["placement"]["z"] += 5.0; errs = A.solve(doc, built)
check("곡면 맞닿음 · 기준을 옮기면 따라옴", not errs and abs(doc["parts"][1]["placement"]["z"] - 25) < 1e-6, str(doc["parts"][1]["placement"]))

# 8 · 참고 부품(reference)은 모양 · 조립에 남고 BOM 에서만 빠짐
doc["parts"][1]["reference"] = True; doc["parts"][1]["hidden"] = True
rows = P.bom(doc)
check("참고 부품 · BOM 에서 빠짐", [r["name"] for r in rows[1:]] == ["자리"] and "참고 1개" in rows[0]["note"], str([(r["name"], r["note"]) for r in rows]))


print(f"\n{ok} 통과 · {bad} 실패")
sys.exit(1 if bad else 0)
