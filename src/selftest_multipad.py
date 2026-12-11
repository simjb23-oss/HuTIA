"""selftest_multipad — 멀티 패드 · 구배 필렛 패드 자체 시험(주철민 2026-12-11)
돌리기: engine/venv/Scripts/python.exe -I -X utf8 selftest_multipad.py [hu-cad/src]
"""
import json
import math
import os
import sys

SRC = sys.argv[1] if len(sys.argv) > 1 else r"C:\hutia_run\hu-cad\src"
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), SRC]
os.chdir(SRC)
import hutia_model as M
import hutia_multipad as P

res = []


def ok(name, cond, info=""):
    res.append(bool(cond)); print(("통과 " if cond else "실패 ") + name, info, flush=True)


def rect(x0, y0, x1, y1, base=0):
    pts = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
    return pts, [[base + i, base + (i + 1) % 4] for i in range(4)]


def sk(*shapes, circles=()):
    pts, lines = [], []
    for x0, y0, x1, y1 in shapes:
        p, l = rect(x0, y0, x1, y1, len(pts)); pts += p; lines += l
    cs = []
    for cx, cy, r in circles:
        pts.append([cx, cy]); cs.append([len(pts) - 1, r])
    return {"pts": pts, "lines": lines, "circles": cs, "arcs": [], "splines": [], "cons": [], "fixed": list(range(len(pts)))}


def part_with(sketch, plane="XY"):
    doc = M.new_doc(); p = M.new_part("부품"); doc["parts"] = [p]
    s = M.new_feature(p, "sketch", plane=plane, sk=sketch)
    return doc, p, s


def build(p, env=None):
    sol, err, _ = M.rebuild(p, env=env or {})
    return sol, err


V = lambda sol: sol.val().Volume()

# 1. 등록
ok("FEATURES 에 multipad · dfpad", M.FEATURES.get("multipad", ("",))[0] == "멀티 패드" and M.FEATURES.get("dfpad", ("",))[0] == "구배 필렛 패드")

# 2. 영역 나누기 — 사각 둘 + 큰 사각 안 구멍 + 구멍 안 섬
closed, _ = M.sketch_wires(M.Sketch.from_dict(sk((0, 0, 40, 40), (60, 0, 80, 20), (10, 10, 30, 30), (15, 15, 25, 25))), M.get_plane("XY", {"planes": {}}, None)) \
    if hasattr(M, "Sketch") else (None, None)
ds = P.domains(closed)
ok("영역 3개(큰 사각 · 작은 사각 · 구멍 속 섬)", len(ds) == 3, [len(i) for _, i in ds])
ok("큰 사각은 구멍 1개, 나머지는 구멍 없음", sorted(len(i) for _, i in ds) == [0, 0, 1])

# 3. 멀티 패드 — 영역마다 길이
doc, p, s = part_with(sk((0, 0, 40, 40), (60, 0, 80, 20), (10, 10, 30, 30), (15, 15, 25, 25)))
f = M.new_feature(p, "multipad", sketch=s["id"], depth=5.0, domains=[[2, 2, 10.0], [70, 10, 30.0], [20, 20, 50.0]])
sol, err = build(p)
want = (1600 - 400) * 10 + 400 * 30 + 100 * 50
ok("영역별 길이 10 · 30 · 50 부피", not err and abs(V(sol) - want) < 1e-3 * want, (round(V(sol)), want))
bb = sol.val().BoundingBox()
ok("가장 높은 것 50", abs(bb.zmax - 50) < 1e-6)

# 4. 맞는 점이 없는 영역은 기본 길이, 0 이면 뺌, 식
f["params"]["domains"] = [[70, 10, "=h2"], [20, 20, 0]]
sol, err = build(p, env={"h2": 12.0})
want = 1200 * 5 + 400 * 12
ok("기본 길이 5 · 식 =h2(12) · 섬 길이 0 은 뺌", not err and abs(V(sol) - want) < 1e-3 * want, (round(V(sol)), want))

# 5. 어느 영역에도 안 드는 점 → 경고만
f["params"]["domains"] = [[500, 500, 9.0]]
sol, err = build(p)
ok("엉뚱한 점은 경고 · 오류 없음", not err and "어느 영역에도" in (p.get("_warn") or {}).get(f["id"], ""), p.get("_warn"))

# 6. 뒤집기 · 빼기(op cut)
f["params"]["domains"] = []; f["params"]["reverse"] = 1.0
sol, err = build(p)
ok("뒤집기 → 아래로", not err and abs(sol.val().BoundingBox().zmin + 5) < 1e-6)
doc, p2, s2 = part_with(sk((0, 0, 10, 10), (20, 0, 30, 10)))
M.new_feature(p2, "pad", profile="rect", w=100.0, h=100.0, depth=20.0, x=15.0, y=5.0, z=-10.0)
# 스케치를 돌출 뒤로 옮겨 놓고 빼기
p2["features"] = [p2["features"][1], p2["features"][0]]
fc = M.new_feature(p2, "multipad", sketch=s2["id"], depth=4.0, domains=[[25, 5, 8.0]]); fc["op"] = "cut"
sol, err = build(p2)
ok("빼기(포켓처럼) 부피", not err and abs(V(sol) - (200000 - 100 * 4 - 100 * 8)) < 1, round(V(sol)))

# 7. 모든 길이 0 → 오류
f["params"]["depth"] = 0.0; f["params"]["domains"] = []
_, err = build(p)
ok("길이가 모두 0 이면 그 작업만 오류", f["id"] in err)

# 8. 스케치 영역 목록(화면이 domains 칸 채울 때)
doc, p3, s3 = part_with(sk((0, 0, 40, 40), (60, 0, 80, 20)))
M.rebuild(p3)
lst = P.sketch_domains(s3["id"], dict(p3["_ctx"]))
ok("sketch_domains: 2개 · 넓이 1600 · 400", sorted(round(a) for *_, a in lst) == [400, 1600], lst)

# 9. 구배 필렛 패드 — 사각 단면, 구배만
doc = M.new_doc(); q = M.new_part("부품"); doc["parts"] = [q]
g = M.new_feature(q, "dfpad", profile="rect", w=40.0, h=20.0, depth=10.0, draft=5.0, r_side=0.0, r_top=0.0, r_bottom=0.0)
sol, err = build(q)
t = 10 * math.tan(math.radians(5))
want = 10 / 3 * (800 + (40 - 2 * t) * (20 - 2 * t) + math.sqrt(800 * (40 - 2 * t) * (20 - 2 * t)))
ok("구배 5° 각뿔대 부피", not err and abs(V(sol) - want) < 1e-3 * want, (round(V(sol)), round(want)))
top = max(sol.val().Faces(), key=lambda x: x.Center().z)
ok("윗면이 줄어듦", abs(top.Area() - (40 - 2 * t) * (20 - 2 * t)) < 0.05)
# 중립면 위
g["params"]["neutral"] = "top"
sol, _ = build(q)
top = max(sol.val().Faces(), key=lambda x: x.Center().z)
ok("중립면 top → 윗면이 스케치 크기", abs(top.Area() - 800) < 0.05 and abs(sol.val().BoundingBox().zmax - 10) < 1e-6, round(top.Area(), 2))
g["params"]["neutral"] = "bottom"

# 10. 필렛 — 옆 R3 · 위 R1 · 아래 R0
g["params"].update(r_side=3.0, r_top=1.0)
sol, err = build(q)
fs = sol.val().Faces()
ok("옆 · 위 필렛 걸림(면 늘어남)", not err and len(fs) > 6 and sol.val().isValid(), len(fs))
ok("필렛 뒤 부피 줄어듦", V(sol) < want)
ok("바닥은 평평한 사각 그대로", abs(min(fs, key=lambda x: x.Center().z).Area() - (800 - (4 - math.pi) * 9)) < 1.0,
   round(min(fs, key=lambda x: x.Center().z).Area(), 1))
# 아래도
g["params"]["r_bottom"] = 0.5
sol2, err = build(q)
ok("아래 필렛 R0.5 도", not err and len(sol2.val().Faces()) > len(fs))

# 11. 너무 큰 반지름 → 그 필렛만 건너뜀 · 경고
g["params"].update(r_side=3.0, r_top=8.0, r_bottom=0.0)
sol, err = build(q)
ok("윗 필렛 R8 은 건너뛰고 경고", not err and "위 필렛" in (q.get("_warn") or {}).get(g["id"], ""), q.get("_warn"))

# 12. 스케치 단면(원 + 구멍) · 식
doc, p4, s4 = part_with(sk(circles=[(0, 0, 20.0), (0, 0, 8.0)]))
h = M.new_feature(p4, "dfpad", sketch=s4["id"], depth="=hh", draft="=dr", r_side=0.0, r_top=1.0, r_bottom=0.0)
sol, err = build(p4, env={"hh": 15.0, "dr": 2.0})
ok("스케치 원 + 구멍 · 식 길이 15", not err and abs(sol.val().BoundingBox().zlen - 15) < 1e-6 and sol.val().isValid(), err)
inner = [x for x in sol.val().Faces() if x.geomType() == "CONE" and abs(x.Center().x) < 1e-6]
ok("구멍 벽도 구배(원뿔면)", len(inner) >= 2, [x.geomType() for x in sol.val().Faces()])

# 13. 저장 · 열기
path = os.path.join(os.environ.get("TEMP", "."), "selftest_multipad.hutia")
v0 = V(sol)
M.save(doc, path); doc2 = M.load(path)
sol3, err3, _ = M.rebuild(doc2["parts"][0], env={"hh": 15.0, "dr": 2.0})
ok("저장 · 열기 뒤 같은 부피", not err3 and abs(V(sol3) - v0) < 1e-6)
os.remove(path)

print(f"\nselftest_multipad {sum(res)}/{len(res)}")
sys.exit(0 if all(res) else 1)
