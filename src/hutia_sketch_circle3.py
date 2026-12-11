# 휴티아 스케치 세 점 원 · 세 점 호(조태산 2026-12-11) — 카티아 Three Point Circle / Three Point Arc.
# hutia_sketch.Sketch 에 메서드로 붙는다(hutia_sketch.py 는 고치지 않음 — import 한 줄이면 붙는다).
#   sk.circle3(x0, y0, x1, y1, x2, y2)  — 세 점을 지나는 원. 세 점은 스케치 점으로 남고 on_circle 구속으로 원에 묶인다
#                                          (점을 끌거나 다른 도형에 일치시키면 원이 따라온다).
#   sk.arc3(x0, y0, x1, y1, x2, y2)     — 첫 점에서 시작해 둘째 점을 지나 셋째 점에서 끝나는 호.
#                                          호는 반시계로 저장되므로 시계 방향으로 찍으면 시작 · 끝을 바꿔 둔다(지나는 점은 그대로).
# 돌려주는 것: {"circle": 원 번호, "center": 가운데 점, "points": [세 점], "arc": 호 번호(arc3 만)}.
import math
from hutia_sketch import Sketch


def _center(x0, y0, x1, y1, x2, y2):
    d = 2 * (x0 * (y1 - y2) + x1 * (y2 - y0) + x2 * (y0 - y1))
    scale = max(abs(x0), abs(y0), abs(x1), abs(y1), abs(x2), abs(y2), 1.0)
    if abs(d) < 1e-12 * scale * scale:
        raise ValueError("세 점이 한 줄 위에 있어 원을 만들 수 없습니다")
    s0, s1, s2 = x0 * x0 + y0 * y0, x1 * x1 + y1 * y1, x2 * x2 + y2 * y2
    cx = (s0 * (y1 - y2) + s1 * (y2 - y0) + s2 * (y0 - y1)) / d
    cy = (s0 * (x2 - x1) + s1 * (x0 - x2) + s2 * (x1 - x0)) / d
    return cx, cy, math.hypot(x0 - cx, y0 - cy)


def circle3(sk, x0, y0, x1, y1, x2, y2):
    cx, cy, r = _center(x0, y0, x1, y1, x2, y2)
    ci = sk.circle(cx, cy, r)
    ps = [sk.point(x, y) for x, y in ((x0, y0), (x1, y1), (x2, y2))]
    for p in ps:
        sk.add("on_circle", p, ci)
    return {"circle": ci, "center": sk.circles[ci][0], "points": ps}


def arc3(sk, x0, y0, x1, y1, x2, y2):
    cx, cy, r = _center(x0, y0, x1, y1, x2, y2)
    ci = sk.circle(cx, cy, r)
    a, m, b = (sk.point(x, y) for x, y in ((x0, y0), (x1, y1), (x2, y2)))
    # 첫 점 → 셋째 점 반시계 길에 둘째 점이 있으면 그대로, 아니면 뒤집는다
    ang = lambda x, y: math.atan2(y - cy, x - cx) % (2 * math.pi)  # noqa: E731
    t0, t1, t2 = ang(x0, y0), ang(x1, y1), ang(x2, y2)
    ccw = (t1 - t0) % (2 * math.pi) < (t2 - t0) % (2 * math.pi)
    sk.arcs.append([ci, a, b] if ccw else [ci, b, a])
    sk.add("on_circle", m, ci)   # 호 끝점은 sketch 가 늘 원 위에 둔다. 지나는 점만 구속
    return {"circle": ci, "center": sk.circles[ci][0], "points": [a, m, b], "arc": len(sk.arcs) - 1}


Sketch.circle3 = circle3
Sketch.arc3 = arc3
