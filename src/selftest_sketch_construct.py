# 스케치 보조선 자체 시험(조태산 2026-12-11) — HUTIA_SRC 에서 hutia_model 을 찾는다
import math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for cand in [os.environ.get("HUTIA_SRC", ""), os.getcwd(), os.path.join(os.getcwd(), "src")]:
    if cand and os.path.exists(os.path.join(cand, "hutia_model.py")):
        sys.path.insert(1, cand); break
import hutia_model as M  # noqa: E402
from hutia_sketch import Sketch  # noqa: E402
import hutia_sketch_construct as SC  # noqa: E402

res = []


def ok(n, c, m=""):
    res.append(bool(c)); print(("[PASS] " if c else "[FAIL] ") + n, m, flush=True)


def rect(sk, w, h, x0=0.0, y0=0.0):
    P = [sk.point(x0, y0), sk.point(x0 + w, y0), sk.point(x0 + w, y0 + h), sk.point(x0, y0 + h)]
    return [sk.line_pts(P[i], P[(i + 1) % 4]) for i in range(4)], P


def part_vol(sk, ftype="pad", **kw):
    doc = M.new_doc(); doc["parts"] = []
    p = M.new_part("시험"); doc["parts"].append(p)
    s = M.new_feature(p, "sketch", plane=kw.pop("plane", "XY"), sk=sk.to_dict())
    M.new_feature(p, ftype, sketch=s["id"], **kw)
    built = M.rebuild_doc(doc)[0]
    sol, err = built[0][0], built[0][1]
    return (sol.val().Volume() if sol is not None else None), err


# 1. 돌출: 사각 40×20 + 가운데 보조 중심선 + 보조 원 → 사각만 돌출
sk = Sketch(); L4, P4 = rect(sk, 40, 20, -20, -10)
cl = SC.add_construct_line(sk, -25, 0, 25, 0)
cc = SC.add_construct_circle(sk, 0, 0, 5)
v, e = part_vol(sk, depth=10.0)
ok("돌출: 보조 중심선 · 보조 원은 빠지고 사각 40×20×10 = 8000", v is not None and abs(v - 8000) < 1e-6 and not e, (v, e))
sk2 = Sketch.from_dict(sk.to_dict()); sk2.construct = set()
v2, _ = part_vol(sk2, depth=10.0)
ok("같은 스케치에서 보조를 끄면 원이 구멍이 됨(8000 − 250π)", v2 is not None and abs(v2 - (8000 - 250 * math.pi)) < 1e-3, v2)

# 2. 저장 · 읽기
d = sk.to_dict(); s3 = Sketch.from_dict(d)
ok("저장 · 읽기: construct 칸이 남음", d.get("construct") == [["c", cc], ["l", cl]] and SC.construct_of(s3) == {("l", cl), ("c", cc)}, d.get("construct"))
ok("윤곽 도형 = 사각 4선", SC.profile_refs(sk) == [("l", i) for i in L4], SC.profile_refs(sk))

# 3. 대칭 · 치수에 보조선을 씀(입체엔 안 들어감)
sk = Sketch(); ax = SC.add_construct_line(sk, 0, -30, 0, 30)   # 세로 중심선
sk.add("vertical", ax); sk.add("x", sk.lines[ax][0], 0.0)
a, b = sk.point(-12, 5), sk.point(15, 5)
c_, d_ = sk.point(-12, 25), sk.point(15, 25)
for p, q in ((a, b), (c_, d_), (a, c_), (b, d_)):
    sk.line_pts(p, q)
sk.add("symmetric", a, b, ax).add("symmetric", c_, d_, ax).add("vertical", ax + 3)   # (a, c) 선 — 가로는 대칭이 정한다(더 걸면 넘침)
sk.add("distance", a, b, 30.0).add("y", a, 5.0).add("y", c_, 25.0)
sk.solve()
ok("대칭: 보조 중심선을 축으로 두 점이 ±15", abs(sk.pts[a][0] + 15) < 1e-6 and abs(sk.pts[b][0] - 15) < 1e-6, (sk.pts[a], sk.pts[b]))
v, e = part_vol(sk, depth=4.0)
ok("그 스케치 돌출 = 30×20×4 = 2400(중심선은 안 들어감)", v is not None and abs(v - 2400) < 1e-6 and not e, (v, e))
sk = Sketch(); base = SC.add_construct_line(sk, -50, 0, 50, 0)
sk.add("horizontal", base).add("y", sk.lines[base][0], 0.0)
L4, P4 = rect(sk, 20, 10, -10, 3)
sk.add("horizontal", L4[0]).add("horizontal", L4[2]).add("vertical", L4[1]).add("vertical", L4[3])
sk.add("line_dist", base, L4[0], 8.0)
sk.solve()
ok("치수: 보조 기준선에서 사각 아래변까지 8", abs(min(sk.pts[p][1] for p in P4) - 8) < 1e-6, [round(sk.pts[p][1], 3) for p in P4])

# 4. 회전: 보조선(기준선) 이 단면 안에 있어도 회전 단면엔 안 들어감
sk = Sketch(); L4, P4 = rect(sk, 10, 30, 20, 0)
SC.add_construct_line(sk, 25, -5, 25, 35)   # 단면 가운데를 지나는 보조선
v, e = part_vol(sk, "revolve", angle=360.0, axis="V", plane="XZ")
exp = math.pi * (30 ** 2 - 20 ** 2) * 30
ok("회전: 보조선은 빠지고 관(안 20 · 밖 30 · 높이 30)", v is not None and abs(v - exp) / exp < 1e-6, (v, exp, e))

# 5. 스윕 · 단면 고르기(only) 에서도 보조선은 빠짐
sk = Sketch(); L4, P4 = rect(sk, 10, 10); c1 = SC.add_construct_line(sk, 0, 0, 10, 10)
SC.hide(sk)
got = sk.curves(only=[["l", i] for i in L4] + [["l", c1]])
ok("only 에 보조선을 섞어도 빠짐 · only 가 보조선뿐이면 빈 목록", len(got) == 4 and sk.curves(only=[["l", c1]]) == [], len(got))

# 6. 번호 당기기(선을 지울 때)
cs = {("l", 1), ("l", 3), ("c", 2), ("s", 0)}
ok("remap: 선 0 · 원 0 지우면 l1→l0 · l3→l2 · c2→c1, 지운 스플라인은 빠짐", SC.remap(cs, 4, 3, 1, dl={0}, dc={0}, ds={0}) == {("l", 0), ("l", 2), ("c", 1)})

# 7. 김춘배 축선과 함께
try:
    import hutia_sketch_axis as AX
    sk = Sketch(); L4, P4 = rect(sk, 10, 30, 20, 0)
    AX.add_axis(sk, 0, -5, 0, 40)
    SC.add_construct_line(sk, 25, -5, 25, 35)
    d = sk.to_dict()
    v, e = part_vol(Sketch.from_dict(d), "revolve", angle=360.0, axis="V", plane="XZ")
    ok("축선 + 보조선이 같이 있어도 둘 다 빠지고 축선 둘레로 회전", v is not None and abs(v - exp) / exp < 1e-6 and "axes" in d and "construct" in d, (v, e))
except ImportError:
    print("[건너뜀] hutia_sketch_axis 없음")

try:
    SC.set_construct(Sketch(), [("l", 0)]); bad = False
except ValueError:
    bad = True
ok("없는 도형을 보조선으로 하면 알림", bad)
print(f"\n{sum(res)}/{len(res)} 통과")
sys.exit(0 if all(res) else 1)
