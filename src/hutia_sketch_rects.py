# 휴티아 스케치 사각형 더하기(조태산 2026-12-11) — 중심 사각형 · 기운(3점) 사각형 · 중심 기운 사각형.
# hutia_sketch.Sketch 에 메서드로 붙는다(hutia_sketch.py 는 고치지 않음 — hutia_sketch_shapes 와 같은 방식, import 한 줄이면 붙는다).
#   sk.center_rect(cx, cy, w, h, angle=0.0, dims=True)
#       — 가운데 점 · 가로 · 세로. angle=0 이면 변에 수평 · 수직, 아니면 변끼리 직각만(돌릴 수 있음).
#         가운데는 「대각 꼭짓점이 가운데 점 둘레로 180° 돌린 자리」(rotated 구속 2개)로 묶는다 — 보조선이 필요 없다.
#   sk.rect3(x0, y0, x1, y1, x2, y2, dims=True)
#       — 기운 사각형(카티아 Oriented Rectangle). 첫 두 점이 한 변, 셋째 점이 높이(그 변에서 떨어진 거리 · 쪽).
#         변끼리 직각 3개 + (dims) 두 변 길이.
# 꼭짓점은 늘 반시계로 돌아 sk.loop(lines) 가 바로 닫힌 윤곽이다.
# 돌려주는 것: {"points": 꼭짓점 4, "lines": 변 4(첫 변부터 반시계), "center": 가운데 점(center_rect 만)}.
import math
from hutia_sketch import Sketch


def _corners(cx, cy, w, h, angle):
    a = math.radians(angle); ux, uy = math.cos(a), math.sin(a); vx, vy = -uy, ux
    return [(cx + sx * w / 2 * ux + sy * h / 2 * vx, cy + sx * w / 2 * uy + sy * h / 2 * vy)
            for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


def _box(sk, corners):
    ps = [sk.point(x, y) for x, y in corners]
    ls = [sk.line_pts(ps[k], ps[(k + 1) % 4]) for k in range(4)]
    return ps, ls


def center_rect(sk, cx, cy, w, h, angle=0.0, dims=True):
    if w <= 0 or h <= 0:
        raise ValueError("사각형 가로 · 세로는 0 보다 커야 합니다")
    c = sk.point(cx, cy)
    ps, ls = _box(sk, _corners(cx, cy, w, h, angle))
    sk.add("rotated", ps[0], ps[2], c, 180.0)   # 가운데 = 두 대각선 가운데 → 평행사변형
    sk.add("rotated", ps[1], ps[3], c, 180.0)
    if abs(angle) % 360 < 1e-12:
        sk.add("horizontal", ls[0]).add("vertical", ls[1])
    else:
        sk.add("perpendicular", ls[0], ls[1])
    if dims:
        sk.add("length", ls[0], float(w)).add("length", ls[1], float(h))
    return {"center": c, "points": ps, "lines": ls}


def rect3(sk, x0, y0, x1, y1, x2, y2, dims=True):
    dx, dy = x1 - x0, y1 - y0; w = math.hypot(dx, dy)
    if w < 1e-12:
        raise ValueError("첫 두 점이 같습니다")
    nx, ny = -dy / w, dx / w
    h = (x2 - x0) * nx + (y2 - y0) * ny          # 셋째 점의 높이(부호 = 어느 쪽)
    if abs(h) < 1e-12:
        raise ValueError("셋째 점이 첫 변 위에 있습니다")
    if h > 0:
        cs = [(x0, y0), (x1, y1), (x1 + nx * h, y1 + ny * h), (x0 + nx * h, y0 + ny * h)]
    else:  # 반대쪽이면 순서를 바꿔 반시계를 지킨다
        cs = [(x0 + nx * h, y0 + ny * h), (x1 + nx * h, y1 + ny * h), (x1, y1), (x0, y0)]
    ps, ls = _box(sk, cs)
    for k in range(3):
        sk.add("perpendicular", ls[k], ls[k + 1])
    if dims:
        sk.add("length", ls[0], float(w)).add("length", ls[1], float(abs(h)))
    return {"points": ps, "lines": ls}


Sketch.center_rect = center_rect
Sketch.rect3 = rect3
