# 구속 계산기 자가시험
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hutia_sketch import Sketch, rect_sketch

bad = 0
def ok(n, c, m=""):
    global bad
    if not c: bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)

# 1) 삐뚤게 그린 사각형 → 50 x 30 반듯한 사각형
s, l = rect_sketch(50, 30); good, err = s.solve()
P = s.pts
ok("사각형(수평·수직·치수)", good and abs(P[2][0] - 50) < 1e-6 and abs(P[2][1] - 30) < 1e-6 and s.dof() == 0, f"{[tuple(round(v, 4) for v in p) for p in P]} dof={s.dof()}")

# 2) 치수만 바꿔 다시 풀기(파라메트릭)
s.cons = [c if c[0] != "length" or c[1] != l[0] else ("length", l[0], 80.0) for c in s.cons]; s.solve()
ok("치수 50→80 다시 풀기", abs(s.pts[2][0] - 80) < 1e-6)

# 3) 같은 길이 + 직각 + 평행
s = Sketch()
a = s.line(0, 0, 40, 3); b = s.line(40, 3, 38, 22)
s.fix(s.lines[a][0]); s.add("coincident", s.lines[a][1], s.lines[b][0])
s.add("horizontal", a).add("perpendicular", a, b).add("equal", a, b).add("length", a, 25)
good, err = s.solve(); q = s.pts[s.lines[b][1]]
ok("같은 길이 + 직각", good and abs(q[0] - 25) < 1e-6 and abs(abs(q[1]) - 25) < 1e-6, f"끝점 {q}")

# 4) 동심 + 지름 (원액기 드럼 바닥 구멍 위치 잡기)
s = Sketch()
c0 = s.circle(0, 0, 50); c1 = s.circle(3, -2, 10)
s.fix(s.circles[c0][0]); s.add("concentric", c0, c1).add("diameter", c0, 110).add("diameter", c1, 12)
good, err = s.solve()
ok("동심 + 지름", good and abs(s.circles[c0][1] - 55) < 1e-6 and abs(s.circles[c1][1] - 6) < 1e-6
   and abs(s.pts[s.circles[c1][0]][0]) < 1e-6, f"R={s.circles[c0][1]:.3f},{s.circles[c1][1]:.3f}")

# 5) 각도 30도 + 선-원 접함
s = Sketch()
a = s.line(0, 0, 50, 0); b = s.line(0, 0, 40, 30)
s.fix(s.lines[a][0]); s.add("coincident", s.lines[a][0], s.lines[b][0]); s.add("horizontal", a)
s.add("angle", a, b, 30).add("length", b, 40)
c = s.circle(20, 20, 5); s.add("tangent", a, c).add("radius", c, 8).add("x", s.circles[c][0], 25)
good, err = s.solve(); e = s.pts[s.lines[b][1]]
ok("각도 30° + 접함", good and abs(math.degrees(math.atan2(e[1], e[0])) - 30) < 1e-5 and abs(abs(s.pts[s.circles[c][0]][1]) - 8) < 1e-6,
   f"끝 {e[0]:.3f},{e[1]:.3f} 원중심 y={s.pts[s.circles[c][0]][1]:.3f}")

# 6) 서로 어긋난 구속은 실패로 알려야 함
s, l = rect_sketch(50, 30); s.add("length", l[2], 70)  # 위 변 70 ≠ 아래 변 50
good, err = s.solve()
ok("모순 구속은 실패로 보고", not good, f"남은 오차 {err:.3f}")

print("ALL PASS" if not bad else f"{bad} FAIL")
sys.exit(1 if bad else 0)
