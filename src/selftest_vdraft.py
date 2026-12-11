# 가변 구배(vdraft) 시험(주철민) — python selftest_vdraft.py  (HUTIA_SRC 에서 hutia_model.py 를 찾는다)
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for cand in [os.environ.get("HUTIA_SRC", ""), r"C:\hutia_run\hu-cad\src", os.getcwd()]:
    if cand and os.path.exists(os.path.join(cand, "hutia_model.py")):
        sys.path.insert(1, cand)
        break
import cadquery as cq  # noqa: E402
import hutia_model as M  # noqa: E402
import hutia_vdraft as V  # noqa: E402

res = []


def ok(n, c, m=""):
    res.append(bool(c)); print(("[PASS] " if c else "[FAIL] ") + n, "" if c else m, flush=True)


def box_part(w=60, h=40, d=30, hole=0.0, circle=False):
    p = M.new_part("상자")
    if circle:
        M.new_feature(p, "pad", profile="circle", d=w, depth=d)
    else:
        M.new_feature(p, "pad", profile="rect", w=w, h=h, depth=d)
    if hole:
        M.new_feature(p, "hole", d=hole, x=0.0, y=0.0)
    return p


def build(p):
    s, errs, _ = M.rebuild(p)
    return s, errs


ok("작업 표에 「가변 구배」", M.FEATURES.get("vdraft", ("",))[0] == "가변 구배")

# ① 둘레를 따라: +X 끝 1° → -X 끝 5° (둘레 길이로 선형, (0,20) 은 t=0.25 → 3°)
p = box_part()
f = M.new_feature(p, "vdraft", mode="along", angles=[[30, 0, 1.0], [-30, 0, 5.0]])
s, errs = build(p)
ok("둘레 구배 오류 0", not errs, errs)
ok("입체가 올바름", s is not None and s.val().isValid())
a1 = V.wall_angle(s, 30, 0, 15); a5 = V.wall_angle(s, -30, 0, 15); a3 = V.wall_angle(s, 0, 20, 15)
ok("+X 끝 각 1°", abs(a1 - 1.0) < 0.15, a1)
ok("-X 끝 각 5°", abs(a5 - 5.0) < 0.15, a5)
ok("중간(0,20) 각 3°(보간)", abs(a3 - 3.0) < 0.3, a3)
bb = s.val().BoundingBox()
ok("바닥(중립면) 크기 그대로 60×40", abs(bb.xlen - 60) < 0.01 and abs(bb.ylen - 40) < 0.01, (bb.xlen, bb.ylen))
top = [q for q in s.val().Faces() if q.geomType() == "PLANE" and q.normalAt(q.Center()).z > 0.99][0].BoundingBox()
ok("윗면 +X 끝이 30·tan1° 만큼 들어감", abs(top.xmax - (30 - 29.999 * math.tan(math.radians(1)))) < 0.05, top.xmax)
ok("윗면 -X 모서리(-30,±20 · t=0.4 → 4.2°)가 30·tan4.2° 만큼 들어감", abs(top.xmin - (-30 + 29.999 * math.tan(math.radians(4.2)))) < 0.05, top.xmin)
ok("부피가 줄었고 높이는 그대로", s.val().Volume() < 60 * 40 * 30 and abs(bb.zlen - 30) < 1e-6, (s.val().Volume(), bb.zlen))

# ② 각 한 점(t 꼴) = 고른 각 · 안쪽 구멍은 그대로
p = box_part(hole=10.0)
M.new_feature(p, "vdraft", mode="along", angles=[[0.0, 2.0]])
s, errs = build(p)
ok("한 각(2°) 오류 0", not errs, errs)
ok("네 벽 모두 2°", all(abs(V.wall_angle(s, x, y, 15) - 2.0) < 0.1 for x, y in ((30, 0), (-30, 0), (0, 20), (0, -20))),
   [round(V.wall_angle(s, x, y, 15), 3) for x, y in ((30, 0), (-30, 0), (0, 20), (0, -20))])
cyl = [q for q in s.val().Faces() if q.geomType() == "CYLINDER"]
ok("가운데 구멍(원통 면) 그대로", len(cyl) == 1 and abs(cyl[0].BoundingBox().xlen - 10) < 1e-3, [c.BoundingBox().xlen for c in cyl])

# ③ 원기둥 둘레: +X 0.5° → -X 4°
p = box_part(w=50, circle=True)
M.new_feature(p, "vdraft", mode="along", angles=[[25, 0, 0.5], [-25, 0, 4.0]])
s, errs = build(p)
ok("원기둥 오류 0 · 올바름", not errs and s.val().isValid(), errs)
b1 = V.wall_angle(s, 25, 0, 10); b4 = V.wall_angle(s, -25, 0, 10)
ok("원기둥 +X 0.5° · -X 4°", abs(b1 - 0.5) < 0.2 and abs(b4 - 4.0) < 0.2, (b1, b4))

# ④ 중립면을 가운데(z=15)로: 아래는 곧게, 위만 기움
p = box_part()
M.new_feature(p, "vdraft", mode="along", angles=[[0.0, 3.0]], neutral=15.0)
s, errs = build(p)
ok("중립 z15 오류 0", not errs, errs)
ok("중립 아래 벽 0°, 위 벽 3°", abs(V.wall_angle(s, 30, 0, 7)) < 0.05 and abs(V.wall_angle(s, 30, 0, 22) - 3) < 0.1,
   (V.wall_angle(s, 30, 0, 7), V.wall_angle(s, 30, 0, 22)))

# ⑤ 식(파라미터) 각
doc = M.new_doc(); doc["params"] = [{"name": "dr", "expr": "2.5"}] if isinstance(doc.get("params"), list) else {"dr": "2.5"}
env, perr = M.eval_params(doc)
p = box_part()
M.new_feature(p, "vdraft", mode="along", angles=[[0.0, "=dr"]])
s, errs, _ = M.rebuild(p, env=env)
ok("각을 식(=dr 2.5)으로", not errs and abs(V.wall_angle(s, 30, 0, 15) - 2.5) < 0.1, (errs, env))

# ⑥ 면마다: +X 면 1°, +Y 면 4°
p = box_part()
s0, _ = build(p)
fi = s0.val().Faces()
ix = next(i for i, q in enumerate(fi) if q.geomType() == "PLANE" and q.normalAt(q.Center()).x > 0.99)
iy = next(i for i, q in enumerate(fi) if q.geomType() == "PLANE" and q.normalAt(q.Center()).y > 0.99)
M.new_feature(p, "vdraft", mode="faces", faces=[[M.face_ref(s0, ix), 1.0], [M.face_ref(s0, iy), 4.0]])
s, errs = build(p)
ok("면마다 오류 0", not errs, errs)
ok("+X 면 1° · +Y 면 4° · -X 면 0°", abs(V.wall_angle(s, 30, 0, 15) - 1) < 0.05 and abs(V.wall_angle(s, 0, 20, 15) - 4) < 0.05
   and abs(V.wall_angle(s, -30, 0, 15)) < 0.05, [round(V.wall_angle(s, *q), 3) for q in ((30, 0, 15), (0, 20, 15), (-30, 0, 15))])

# ⑦ 잘못된 값 → 오류 글(멈추지 않음)
p = box_part()
M.new_feature(p, "vdraft", mode="along", angles=[[0.0, 45.0]])
s, errs = build(p)
ok("45° 는 오류 글로 막음", errs and any("0 ~ 30" in e for e in errs.values()), errs)
p = box_part()
M.new_feature(p, "vdraft", mode="along", angles=[[0.0, 2.0]], neutral=99.0)
s, errs = build(p)
ok("부품 밖 중립면은 오류 글", errs and any("단면" in e for e in errs.values()), errs)

# ⑧ 저장 · 불러오기 뒤 같은 모양
import tempfile  # noqa: E402
doc = M.new_doc(); p = box_part(); doc["parts"] = [p]
M.new_feature(p, "vdraft", mode="along", angles=[[30, 0, 1.0], [-30, 0, 5.0]])
v1 = M.rebuild(p)[0].val().Volume()
fn = os.path.join(tempfile.gettempdir(), "vdraft_test.hutia")
M.save(doc, fn); d2 = M.load(fn)
v2 = M.rebuild(d2["parts"][0])[0].val().Volume()
ok("저장 · 불러오기 뒤 부피 같음", abs(v1 - v2) < 1e-6, (v1, v2))
os.remove(fn)

print(f"\n{sum(res)}/{len(res)} 통과")
sys.exit(0 if all(res) else 1)
