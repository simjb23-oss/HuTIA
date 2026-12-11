# 스케치 미러 · 직선 패턴 · 원형 패턴 시험(주철민) — engine/venv/Scripts/python.exe -I -X utf8 src/selftest_sketch_pattern.py
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from hutia_sketch import Sketch
bad = 0
def ok(n, c, m=""):
    global bad
    if not c: bad += 1
    print(("OK   " if c else "FAIL ") + n, m)

def half_profile():
    """축(세로 선, 고정) 오른쪽 반 윤곽: 축 위 두 점 + 오른쪽 세 선, 치수로 완전 구속."""
    s = Sketch()
    ax = s.line(0, -20, 0, 30); s.fix(s.lines[ax][0]); s.fix(s.lines[ax][1])
    l1 = s.line(0, 0, 20, 0); l2 = s.line_pts(s.lines[l1][1], s.point(20, 10)); l3 = s.line_pts(s.lines[l2][1], s.point(0, 10))
    p0, p1 = s.lines[l1][0], s.lines[l3][1]
    s.add("on_line", p0, ax).add("on_line", p1, ax).add("y", p0, 0.0).add("horizontal", l1).add("vertical", l2).add("horizontal", l3)
    s.add("length", l1, 20.0).add("length", l2, 10.0)
    return s, ax, [("l", l1), ("l", l2), ("l", l3)]

s, ax, ents = half_profile()
ok("반 윤곽 완전 구속", s.analyze()["state"] == "full", s.analyze()["dof"])
new = s.mirror(ents, ax)
pts = [s.pts[s.lines[i][1]] for _, i in new]
ok("미러: 선 3개 복사", len(new) == 3 and all(k == "l" for k, _ in new))
ok("미러: 축 위 점은 같이 씀(닫힌 윤곽)", s.lines[new[0][1]][0] == s.lines[ents[0][1]][0] and s.lines[new[2][1]][1] == s.lines[ents[2][1]][1])
ok("미러: 자리 x → -x", np.allclose(s.pts[s.lines[new[0][1]][1]], [-20, 0]), s.pts[s.lines[new[0][1]][1]])
a = s.analyze()
ok("미러 뒤에도 완전 구속(넘침 없음)", a["state"] == "full", (a["dof"], a["redundant"], a["conflict"]))
L = s.loop([i for _, i in ents] + [i for _, i in new])
ok("미러: 닫힌 고리 하나", L is not None and len(L) >= 6, L)
# 원본 치수를 고치면 복사본이 따라간다
k = next(i for i, c in enumerate(s.cons) if c[0] == "length" and c[2] == 20.0)
s.cons[k] = ("length", s.cons[k][1], 30.0); okk, err = s.solve()
ok("원본 폭 20 → 30 이면 미러 쪽도 -30", okk and abs(s.pts[s.lines[new[0][1]][1]][0] + 30) < 1e-5, s.pts[s.lines[new[0][1]][1]])

# 원형 패턴: 구멍 원 하나(중심 거리 · 반지름 치수) → 6개
s = Sketch()
o = s.point(0, 0); s.fix(o)
c = s.circle(25, 0, 3); cp = s.circles[c][0]
s.add("distance", o, cp, 25.0).add("y", cp, 0.0).add("radius", c, 3.0)
ok("구멍 하나 완전 구속", s.analyze()["state"] == "full")
cps = s.pattern_circular([("c", c)], o, 6)
ok("원형 패턴: 복사 5벌", len(cps) == 5 and all(len(x) == 1 for x in cps))
ang = sorted(round(math.degrees(math.atan2(s.pts[s.circles[x[0][1]][0]][1], s.pts[s.circles[x[0][1]][0]][0])) % 360) for x in cps)
ok("원형 패턴: 60° 간격", ang == [60, 120, 180, 240, 300], ang)
ok("원형 패턴: 반지름 같게(equal_radius)", all(abs(s.circles[x[0][1]][1] - 3) < 1e-9 for x in cps))
a = s.analyze()
ok("원형 패턴 뒤에도 완전 구속", a["state"] == "full", (a["dof"], a["redundant"], a["conflict"]))
k = next(i for i, q in enumerate(s.cons) if q[0] == "distance"); s.cons[k] = ("distance", o, cp, 40.0)
k = next(i for i, q in enumerate(s.cons) if q[0] == "radius"); s.cons[k] = ("radius", c, 5.0)
okk, _ = s.solve()
rs = [np.hypot(*s.pts[s.circles[x[0][1]][0]]) for x in cps]
ok("원본 거리 25→40 · 반지름 3→5 면 복사본도", okk and np.allclose(rs, 40, atol=1e-6) and all(abs(s.circles[x[0][1]][1] - 5) < 1e-6 for x in cps), [round(r, 4) for r in rs])
cp2 = s.pattern_circular([("c", c)], o, 3, total=90.0)
a2 = [round(math.degrees(math.atan2(s.pts[s.circles[x[0][1]][0]][1], s.pts[s.circles[x[0][1]][0]][0]))) for x in cp2]
ok("원형 패턴 90° 안 3개 → 45° · 90°", a2 == [45, 90], a2)

# 직선 패턴: 슬롯(선 4개) 4개
s = Sketch()
l = [s.line(0, 0, 10, 0)]; l.append(s.line_pts(s.lines[l[0]][1], s.point(10, 4))); l.append(s.line_pts(s.lines[l[1]][1], s.point(0, 4))); l.append(s.line_pts(s.lines[l[2]][1], s.lines[l[0]][0]))
s.fix(s.lines[l[0]][0]); s.add("horizontal", l[0]).add("vertical", l[1]).add("horizontal", l[2]).add("vertical", l[3]).add("length", l[0], 10.0).add("length", l[1], 4.0)
ok("슬롯 완전 구속", s.analyze()["state"] == "full", s.analyze()["dof"])
cps = s.pattern_linear([("l", i) for i in l], 0, 8, 4)
ok("직선 패턴: 복사 3벌 × 선 4", len(cps) == 3 and all(len(x) == 4 for x in cps))
ok("직선 패턴: 세 번째 자리 y=24", np.allclose(s.pts[s.lines[cps[2][0][1]][0]], [0, 24]), s.pts[s.lines[cps[2][0][1]][0]])
a = s.analyze()
ok("직선 패턴 뒤에도 완전 구속", a["state"] == "full", (a["dof"], a["redundant"], a["conflict"]))
ok("복사본 고리도 닫힘", all(s.loop([i for _, i in x]) for x in cps))
# 저장 · 읽기 그대로
s2 = Sketch.from_dict(s.to_dict())
ok("저장 · 읽기 뒤 구속 그대로(offset)", s2.analyze()["state"] == "full" and sum(q[0] == "offset" for q in s2.cons) == sum(q[0] == "offset" for q in s.cons) > 0)
try:
    s.pattern_linear([("l", 0)], 1, 0, 1); ok("개수 1 막음", False)
except ValueError as e:
    ok("개수 1 막음", True, str(e))
print("결과:", "모두 통과" if not bad else f"{bad}개 실패")
sys.exit(1 if bad else 0)
