# 세 축 자리 시험(김호철 2026-12-10) — hutia_model.placed · rot_matrix · set_rot · rigid, hutia_assembly orient(돌려 맞추기),
#   옛 문서(rz 만) 그대로, 몸 대칭 keep=False(뒤집은 모양만).
import sys, os, math, copy, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
import hutia_model as M, hutia_assembly as A

ok = []


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("OK  " if cond else "FAIL"), name, m, flush=True)


def part(name, w, h, d, **pl):
    p = M.new_part(name); M.new_feature(p, "pad", profile="rect", w=w, h=h, depth=d); p["placement"].update(pl); return p


def close(a, b, tol=1e-6):
    return all(abs(x - y) < tol for x, y in zip(a, b))


# 1 옛 문서: rz 만이면 placed · 행렬이 전과 같다
p = part("블록", 20, 10, 5, x=3.0, y=4.0, z=5.0, rz=30.0); raw = M.rebuild(p)[0]
old = raw.rotate((0, 0, 0), (0, 0, 1), 30).translate((3, 4, 5)).val().BoundingBox()
new = M.placed(p, raw).val().BoundingBox()
check("옛 문서(rz 만) 자리 = 전과 같음", close((old.xmin, old.ymin, old.zmin, old.xmax, old.ymax, old.zmax), (new.xmin, new.ymin, new.zmin, new.xmax, new.ymax, new.zmax)))
check("rz 만이면 rx · ry 칸이 생기지 않음", set(M.set_rot(dict(p["placement"]), M.rot_matrix(p["placement"]))) == {"x", "y", "z", "rz"})

# 2 행렬 왕복: 아무 돌림 → set_rot → 같은 행렬
random.seed(3); worst = 0.0
for _ in range(200):
    pl = {"x": 0, "y": 0, "z": 0, "rx": random.uniform(-180, 180), "ry": random.uniform(-89, 89), "rz": random.uniform(0, 360)}
    R = M.rot_matrix(pl); R2 = M.rot_matrix(M.set_rot({}, R))
    worst = max(worst, max(abs(R[i][j] - R2[i][j]) for i in range(3) for j in range(3)))
check("돌림 행렬 → rx · ry · rz → 행렬 왕복 200번", worst < 1e-9, f"최대 {worst:.1e}")
R = M.axis_matrix((0, 1, 0), 90); R2 = M.rot_matrix(M.set_rot({}, R))
check("짐벌 잠김(ry = 90°)도 같은 행렬", max(abs(R[i][j] - R2[i][j]) for i in range(3) for j in range(3)) < 1e-9)

# 3 placed 가 행렬과 같다(꼭짓점 비교)
pl = {"x": 10.0, "y": -5.0, "z": 2.0, "rx": 25.0, "ry": -40.0, "rz": 70.0}; q = {"placement": pl}
vs = raw.val().Vertices(); ws = M.placed(q, raw).val().Vertices(); Rm = M.rot_matrix(pl)
pred = sorted(tuple(round(c + t, 5) for c, t in zip(M.mat_vec(Rm, (v.X, v.Y, v.Z)), (10, -5, 2))) for v in vs)
got = sorted(tuple(round(c, 5) for c in (v.X, v.Y, v.Z)) for v in ws)
check("세 축 placed = 행렬 R·p + t", close([x for t in pred for x in t], [x for t in got for x in t], 1e-4))

# 4 rigid: 점 둘레로 돌린 자리 = 돌린 입체
c = (5.0, 5.0, 0.0); Rx = M.axis_matrix((1, 1, 0), 60)
pl2 = M.rigid(pl, Rx, about=c)
a = M.placed({"placement": pl2}, raw).val().Center()
b = M.placed(q, raw).rotate(c, (c[0] + 1, c[1] + 1, c[2]), 60).val().Center()
check("rigid(점 둘레 돌림) = 입체를 돌린 것", close((a.x, a.y, a.z), (b.x, b.y, b.z), 1e-6), f"{a} / {b}")

# 5 orient: 기울어진 핀을 판 구멍에 같은 축(orient) → 축이 맞고 들어감
base = M.new_part("판"); M.new_feature(base, "pad", profile="rect", w=60, h=60, depth=10); M.new_feature(base, "hole", x=0, y=0, d=8, depth=10)
pin = M.new_part("핀"); M.new_feature(pin, "pad", profile="circle", d=8, depth=30)
pin["placement"].update(x=50.0, y=20.0, z=30.0, rx=35.0, ry=20.0)
doc = {"parts": [base, pin], "mates": [], "params": []}
built = [M.rebuild(p) for p in doc["parts"]]
cyl = lambda s: next(k for k, f in enumerate(s.val().Faces()) if f.geomType() == "CYLINDER")
A.add(doc, "fix", None, "판")
A.add(doc, "coaxial", "판", "핀", base_ref=M.face_ref(built[0][0], cyl(built[0][0])), move_ref=M.face_ref(built[1][0], cyl(built[1][0])), orient=True)
errs = A.solve(doc, built)
_, da = A._cyl_axis(doc["parts"][0], built[0][0], doc["mates"][1]["base_ref"]); pb, db = A._cyl_axis(doc["parts"][1], built[1][0], doc["mates"][1]["move_ref"])
check("orient 같은 축: 기운 핀(rx 35 · ry 20)이 구멍 축과 나란 · 축 위", not errs and abs(abs(da.dot(db)) - 1) < 1e-9 and math.hypot(pb.x, pb.y) < 1e-6,
      f"오류 {errs} · 축 {db} · 점 {pb}")
doc2 = copy.deepcopy(doc); doc2["mates"][1].pop("orient"); doc2["parts"][1]["placement"].update(x=50.0, y=20.0, z=30.0, rx=35.0, ry=20.0, rz=0.0)
errs2 = A.solve(doc2, [M.rebuild(p) for p in doc2["parts"]])
check("orient 없는 옛 구속은 전처럼 「평행하지 않음」 오류(돌리지 않음)", errs2 and "평행" in list(errs2.values())[0] and doc2["parts"][1]["placement"]["rx"] == 35.0, str(errs2))

# 6 orient 맞닿음: 기운 블록 바닥을 판 윗면에
blk = part("블록", 20, 20, 10, x=0.0, y=0.0, z=40.0, rx=30.0)
doc = {"parts": [part("판", 60, 60, 10), blk], "mates": [], "params": []}; built = [M.rebuild(p) for p in doc["parts"]]
fz = lambda s, sg: next(k for k, f in enumerate(s.val().Faces()) if f.geomType() == "PLANE" and f.normalAt(f.Center()).z * sg > 0.999)
A.add(doc, "fix", None, "판")
A.add(doc, "contact", "판", "블록", base_ref=M.face_ref(built[0][0], fz(built[0][0], 1)), move_ref=M.face_ref(built[1][0], fz(built[1][0], -1)), orient=True)
errs = A.solve(doc, built); bb = M.placed(doc["parts"][1], built[1][0]).val().BoundingBox()
check("orient 맞닿음: 30° 기운 블록이 바로 서서 판 윗면에 앉음", not errs and abs(bb.zmin - 10) < 1e-6 and abs(bb.zlen - 10) < 1e-6 and not M.tilted(doc["parts"][1]["placement"]),
      f"오류 {errs} · zmin {bb.zmin:.4f} · 높이 {bb.zlen:.4f} · 자리 {doc['parts'][1]['placement']}")

# 7 몸 대칭 keep=False: 뒤집은 모양만(부피 같음, 가운데 반대)
L = M.new_part("ㄱ자"); M.new_feature(L, "pad", profile="rect", w=40, h=10, depth=5, x=20.0)
M.new_feature(L, "pad", profile="rect", w=10, h=30, depth=5, x=35.0, y=10.0)
s0 = M.rebuild(L)[0]; L2 = copy.deepcopy(L); L2["features"].append({"id": "flip_lr", "type": "mirror", "name": "대칭 뒤집기", "params": {"feature": "", "plane": "YZ", "keep": False}})
s1, e1, _ = M.rebuild(L2); c0, c1 = s0.val().Center(), s1.val().Center()
check("몸 대칭 keep=False: 원본 없이 뒤집은 모양만(부피 같음 · X 반대)", not e1 and abs(s0.val().Volume() - s1.val().Volume()) < 1e-6 and abs(c0.x + c1.x) < 1e-6 and abs(c0.y - c1.y) < 1e-6,
      f"오류 {e1} · 부피 {s0.val().Volume():.1f}/{s1.val().Volume():.1f} · 가운데 x {c0.x:.2f}/{c1.x:.2f}")
L3 = copy.deepcopy(L); L3["features"].append({"id": "m", "type": "mirror", "params": {"feature": "", "plane": "YZ"}})
check("keep 없는 옛 몸 대칭은 전처럼 합침(부피 2배)", abs(M.rebuild(L3)[0].val().Volume() - 2 * s0.val().Volume()) < 1e-3)

print(f"\n{sum(ok)} 통과 · {len(ok) - sum(ok)} 실패")
