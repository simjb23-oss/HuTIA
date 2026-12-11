# 휴티아 스케치 도형 더하기(주철민 2026-12-10) — 슬롯 · 다각형 · 코너(스케치 필렛) · 스케치 모따기.
# hutia_sketch.Sketch 에 메서드로 붙는다(hutia_sketch.py 는 고치지 않음, hutia_partdesign 끝에서 import 한 줄).
#   sk.slot(x0, y0, x1, y1, r)           — 두 가운데 점 · 반지름. 위아래 선 + 양 끝 반원, 선은 두 원에 접함 · 두 원 같은 반지름
#   sk.polygon(cx, cy, r, n, angle=0)     — 정 n 각형(꼭짓점이 반지름 r 원 위). 변 같은 길이 · 바깥각 360/n · 가운데 점에서 세 꼭짓점까지 r
#   sk.corner(l1, l2, r)                  — 맞닿은 두 선 사이를 반지름 r 호로 둥글게. 원래 꼭짓점은 두 선 연장 위에 남는다(치수가 그대로 걸림)
#   sk.chamfer(l1, l2, d1, d2=None)       — 맞닿은 두 선 사이를 d1 · d2 만큼 잘라 빗변 선으로
# 돌려주는 것은 만든 것 번호 dict. 걸린 구속은 그대로 sk.cons 에 들어가 값을 고치면 따라온다.
import math
from hutia_sketch import Sketch


def _unit(ax, ay, bx, by):
    dx, dy = bx - ax, by - ay; n = math.hypot(dx, dy)
    if n < 1e-12:
        raise ValueError("길이가 0 인 선입니다")
    return dx / n, dy / n, n


def slot(sk, x0, y0, x1, y1, r):
    if r <= 0:
        raise ValueError("슬롯 반지름은 0 보다 커야 합니다")
    ux, uy, L = _unit(x0, y0, x1, y1)
    nx, ny = -uy, ux
    c0 = sk.circle(x0, y0, r); c1 = sk.circle(x1, y1, r)
    a0 = sk.point(x0 + nx * r, y0 + ny * r); a1 = sk.point(x1 + nx * r, y1 + ny * r)
    b0 = sk.point(x0 - nx * r, y0 - ny * r); b1 = sk.point(x1 - nx * r, y1 - ny * r)
    top = sk.line_pts(a0, a1); bot = sk.line_pts(b1, b0)
    sk.arcs.append([c1, b1, a1])   # 끝 쪽 반원(반시계: 아래 → 위)
    sk.arcs.append([c0, a0, b0])   # 시작 쪽 반원(위 → 아래)
    for l in (top, bot):
        for c in (c0, c1):
            sk.add("tangent", l, c)
    sk.add("equal_radius", c0, c1); sk.add("radius", c0, float(r))
    return {"lines": [top, bot], "circles": [c0, c1], "centers": [sk.circles[c0][0], sk.circles[c1][0]]}


def polygon(sk, cx, cy, r, n, angle=0.0):
    n = int(n)
    if n < 3:
        raise ValueError("다각형은 꼭짓점이 3개 이상이어야 합니다")
    if r <= 0:
        raise ValueError("다각형 반지름은 0 보다 커야 합니다")
    c = sk.point(cx, cy)
    a0 = math.radians(angle)
    vs = [sk.point(cx + r * math.cos(a0 + 2 * math.pi * k / n), cy + r * math.sin(a0 + 2 * math.pi * k / n)) for k in range(n)]
    ls = [sk.line_pts(vs[k], vs[(k + 1) % n]) for k in range(n)]
    for k in range(1, n):
        sk.add("equal", ls[0], ls[k])
    for k in range(n - 1):
        sk.add("angle", ls[k], ls[k + 1], 360.0 / n)
    for k in range(3):  # 세 꼭짓점이 가운데에서 r — 크기와 가운데가 함께 정해진다(둘이면 크기가 안 정해짐)
        sk.add("distance", c, vs[k], float(r))
    return {"center": c, "points": vs, "lines": ls}


def _shared(sk, l1, l2, tol=1e-6):
    """두 선이 맞닿은 끝: (선1 끝 번호 0|1, 선2 끝 번호 0|1, 같은 점인가)."""
    A, B = sk.lines[l1], sk.lines[l2]
    for i in (0, 1):
        for j in (0, 1):
            if A[i] == B[j]:
                return i, j, True
    for i in (0, 1):
        for j in (0, 1):
            if math.dist(sk.pts[A[i]], sk.pts[B[j]]) < tol:
                return i, j, False
    raise ValueError("두 선이 한 점에서 맞닿아 있어야 합니다")


def _cut_ends(sk, l1, l2, d1, d2):
    """맞닿은 꼭짓점 V 에서 두 선을 따라 d1 · d2 만큼 들어간 새 끝점을 만들고 선을 거기까지 줄인다. 원래 V 는 두 선 연장 위에 남긴다."""
    i, j, same = _shared(sk, l1, l2)
    A, B = list(sk.lines[l1]), list(sk.lines[l2])
    V1, V2 = A[i], B[j]; O1, O2 = A[1 - i], B[1 - j]
    vx, vy = sk.pts[V1]
    u1x, u1y, L1 = _unit(vx, vy, *sk.pts[O1]); u2x, u2y, L2 = _unit(vx, vy, *sk.pts[O2])
    if d1 >= L1 - 1e-9 or d2 >= L2 - 1e-9:
        raise ValueError("잘라 낼 길이가 선보다 깁니다")
    T1 = sk.point(vx + u1x * d1, vy + u1y * d1); T2 = sk.point(vx + u2x * d2, vy + u2y * d2)
    # 줄이기 전 선 길이 치수는 원래 꼭짓점까지의 거리로 바꾼다(카티아처럼 치수가 가상 꼭짓점에 남음, 구속 자리는 그대로)
    for k, c in enumerate(sk.cons):
        if c[0] == "length" and c[1] in (l1, l2):
            sk.cons[k] = ("distance", V1 if c[1] == l1 else V2, O1 if c[1] == l1 else O2) + tuple(c[2:])
    A[i] = T1; B[j] = T2
    sk.lines[l1] = tuple(A); sk.lines[l2] = tuple(B)
    sk.add("on_line", V1, l1); sk.add("on_line", V2, l2)
    if not same and not any(c[0] == "coincident" and {c[1], c[2]} == {V1, V2} for c in sk.cons):
        sk.add("coincident", V1, V2)
    return V1, T1, T2, (u1x, u1y), (u2x, u2y)


def corner(sk, l1, l2, r):
    if r <= 0:
        raise ValueError("코너 반지름은 0 보다 커야 합니다")
    i, j, _ = _shared(sk, l1, l2)
    vx, vy = sk.pts[sk.lines[l1][i]]
    u1x, u1y, _ = _unit(vx, vy, *sk.pts[sk.lines[l1][1 - i]]); u2x, u2y, _ = _unit(vx, vy, *sk.pts[sk.lines[l2][1 - j]])
    th = math.acos(max(-1.0, min(1.0, u1x * u2x + u1y * u2y)))
    if th < 1e-6 or abs(th - math.pi) < 1e-6:
        raise ValueError("한 줄로 이어진(또는 겹친) 두 선에는 코너를 넣을 수 없습니다")
    t = r / math.tan(th / 2)
    V, T1, T2, _, _ = _cut_ends(sk, l1, l2, t, t)
    bx, by = u1x + u2x, u1y + u2y; bn = math.hypot(bx, by)
    h = r / math.sin(th / 2)
    ci = sk.circle(vx + bx / bn * h, vy + by / bn * h, r)
    C = sk.pts[sk.circles[ci][0]]
    p, q = sk.pts[T1], sk.pts[T2]
    cross = (p[0] - C[0]) * (q[1] - C[1]) - (p[1] - C[1]) * (q[0] - C[0])
    sk.arcs.append([ci, T1, T2] if cross > 0 else [ci, T2, T1])
    sk.add("tangent", l1, ci); sk.add("tangent", l2, ci); sk.add("radius", ci, float(r))
    return {"circle": ci, "ends": [T1, T2], "vertex": V}


def chamfer(sk, l1, l2, d1, d2=None):
    d2 = d1 if d2 is None else d2
    if d1 <= 0 or d2 <= 0:
        raise ValueError("모따기 길이는 0 보다 커야 합니다")
    V, T1, T2, _, _ = _cut_ends(sk, l1, l2, d1, d2)
    ln = sk.line_pts(T1, T2)
    sk.add("distance", V, T1, float(d1)); sk.add("distance", V, T2, float(d2))
    return {"line": ln, "ends": [T1, T2], "vertex": V}


Sketch.slot = slot
Sketch.polygon = polygon
Sketch.corner = corner
Sketch.chamfer = chamfer
