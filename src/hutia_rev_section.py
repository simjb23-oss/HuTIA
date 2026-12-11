"""hutia_rev_section — 메시 단면 곡선 뽑기 (휴티아 역설계 DSE · QSR 2번 조각)

section(pts, tris, origin, normal)  메시를 평면으로 잘라 고리들을 평면 좌표 2D로 돌려준다.
recognize(loop, tol)                고리를 선 · 원호 · 원 · 스플라인으로 나눈다.
to_sketch(prims, sketch)            나눈 결과를 hutia_sketch.Sketch 에 넣는다(없으면 dict).
render_png(path, ...)               결과를 PNG 로 그린다(numpy 만 씀, 글자는 영어).

주고받는 모양: pts (N,3) float · tris (M,3) int.  numpy 만 쓴다.
"""
from __future__ import annotations

import inspect
import math
import struct
import zlib

import numpy as np

__all__ = ["plane_frame", "section", "recognize", "to_sketch", "render_png",
           "fit_circle"]


# ----------------------------------------------------------------- 평면 좌표
def plane_frame(origin, normal):
    """평면의 (origin, u, v, n). u 는 n 과 가장 덜 나란한 축에서 뽑아 늘 같다.
    n 이 +Z 면 u=+X, v=+Y."""
    o = np.asarray(origin, float)
    n = np.asarray(normal, float)
    n = n / np.linalg.norm(n)
    a = np.eye(3)[int(np.argmin(np.abs(n)))]
    u = a - a.dot(n) * n
    u /= np.linalg.norm(u)
    v = np.cross(n, u)
    return o, u, v, n


# ----------------------------------------------------------------- 자르기
def section(pts, tris, origin, normal, return_info=False):
    """메시를 평면으로 잘라 고리 목록을 돌려준다.

    돌려줌: [ (K,2) ndarray, ... ]  — 평면 좌표(plane_frame 의 u, v).
            닫힌 고리는 첫 점을 끝에 다시 넣지 않는다.
    return_info=True 면 (loops, closed_flags, (origin, u, v, n)).
    평면 위에 정확히 놓인 꼭짓점은 아주 조금 + 쪽으로 민다(고리가 끊기지 않게).
    """
    P = np.asarray(pts, float)
    T = np.asarray(tris, np.int64)
    o, u, v, n = plane_frame(origin, normal)
    scale = float(np.ptp(P, axis=0).max()) if len(P) else 1.0
    eps = 1e-9 * max(scale, 1.0)

    d = (P - o) @ n
    d = np.where(np.abs(d) < eps, eps, d)
    s = d > 0
    sa, sb, sc = s[T[:, 0]], s[T[:, 1]], s[T[:, 2]]
    cut = ~((sa == sb) & (sb == sc))

    point_of = {}
    adj = {}

    def key_point(i, j):
        k = (i, j) if i < j else (j, i)
        if k not in point_of:
            t = d[k[0]] / (d[k[0]] - d[k[1]])
            point_of[k] = P[k[0]] + t * (P[k[1]] - P[k[0]])
        return k

    for a, b, c in T[cut]:
        ks = []
        for i, j in ((a, b), (b, c), (c, a)):
            if s[i] != s[j]:
                ks.append(key_point(int(i), int(j)))
        if len(ks) != 2 or ks[0] == ks[1]:
            continue
        k0, k1 = ks
        adj.setdefault(k0, []).append(k1)
        adj.setdefault(k1, []).append(k0)

    loops, closed = [], []
    seen = set()

    def walk(start):
        chain = [start]
        seen.add(start)
        cur = start
        while True:
            nxt = [k for k in adj[cur] if k not in seen]
            if not nxt:
                return chain, len(chain) > 2 and start in adj[cur]
            cur = nxt[0]
            seen.add(cur)
            chain.append(cur)

    ends = [k for k, nb in adj.items() if len(nb) == 1]
    for k in ends:  # 열린 사슬(메시 경계에서 끊긴 것) 먼저
        if k not in seen:
            ch, _ = walk(k)
            loops.append(ch)
            closed.append(False)
    for k in adj:
        if k not in seen:
            ch, cl = walk(k)
            loops.append(ch)
            closed.append(cl)

    out = []
    for ch, cl in zip(loops, closed):
        X = np.array([point_of[k] for k in ch]) - o
        q = np.column_stack([X @ u, X @ v])
        q = _dedupe(q, eps * 10, cl)
        out.append(q)
    keep = [i for i, q in enumerate(out) if len(q) >= 2]
    out = [out[i] for i in keep]
    closed = [closed[i] for i in keep]
    if return_info:
        return out, closed, (o, u, v, n)
    return out


def _dedupe(q, tol, closed):
    if len(q) < 2:
        return q
    keep = [0]
    for i in range(1, len(q)):
        if np.linalg.norm(q[i] - q[keep[-1]]) > tol:
            keep.append(i)
    q = q[keep]
    if closed and len(q) > 2 and np.linalg.norm(q[0] - q[-1]) <= tol:
        q = q[:-1]
    return q


# ----------------------------------------------------------------- 맞춤
def fit_circle(q):
    """2D 점들에 원 맞춤. Kasa 로 시작해 기하 거리 Gauss-Newton 으로 다듬는다.
    돌려줌: (center (2,), r, max_dev)."""
    q = np.asarray(q, float)
    m = q.mean(axis=0)
    x, y = (q - m).T
    A = np.column_stack([x, y, np.ones_like(x)])
    try:
        sol, *_ = np.linalg.lstsq(A, x * x + y * y, rcond=None)
    except np.linalg.LinAlgError:
        return m, np.inf, np.inf
    c = sol[:2] / 2
    r2 = sol[2] + c.dot(c)
    if not np.isfinite(r2) or r2 <= 0:
        return m, np.inf, np.inf
    r = math.sqrt(r2)
    for _ in range(20):
        dxy = (q - m) - c
        dist = np.hypot(dxy[:, 0], dxy[:, 1])
        dist = np.where(dist < 1e-15, 1e-15, dist)
        res = dist - r
        J = np.column_stack([-dxy[:, 0] / dist, -dxy[:, 1] / dist,
                             -np.ones_like(dist)])
        step, *_ = np.linalg.lstsq(J, -res, rcond=None)
        c = c + step[:2]
        r = r + step[2]
        if np.abs(step).max() < 1e-12 * max(1.0, abs(r)):
            break
    dist = np.hypot(*((q - m) - c).T)
    return c + m, abs(r), float(np.abs(dist - abs(r)).max())


def _line_dev(q):
    a, b = q[0], q[-1]
    ab = b - a
    L = np.linalg.norm(ab)
    if L < 1e-12:
        return np.inf
    w = q - a
    return float(np.abs(ab[0] * w[:, 1] - ab[1] * w[:, 0]).max() / L)


def _arc_fit(q, tol):
    """q 가 원호면 dict, 아니면 None. 각도가 한쪽으로만 돌아야 한다."""
    if len(q) < 3:
        return None
    c, r, dev = fit_circle(q)
    if not np.isfinite(r) or dev > tol:
        return None
    if r > 20.0 * np.linalg.norm(q[-1] - q[0]):   # 거의 곧은 큰 원호는 원호로 보지 않는다
        return None
    ang = np.unwrap(np.arctan2(q[:, 1] - c[1], q[:, 0] - c[0]))
    da = np.diff(ang)
    if not (np.all(da > -1e-12) or np.all(da < 1e-12)):
        return None
    sweep = float(ang[-1] - ang[0])
    if abs(sweep) >= 2 * math.pi - 1e-6:
        return None
    mid = c + r * np.array([math.cos((ang[0] + ang[-1]) / 2),
                            math.sin((ang[0] + ang[-1]) / 2)])
    return {"type": "arc", "center": c, "r": r, "p0": q[0].copy(),
            "p1": q[-1].copy(), "pm": mid, "ccw": sweep > 0,
            "sweep": abs(sweep), "dev": dev}


def _fit_piece(q, tol):
    if len(q) == 2 or _line_dev(q) <= tol:
        return {"type": "line", "p0": q[0].copy(), "p1": q[-1].copy(),
                "dev": 0.0 if len(q) == 2 else _line_dev(q)}
    return _arc_fit(q, tol)


def _split(P, i, j, tol, out):
    prim = _fit_piece(P[i:j + 1], tol)
    if prim is not None:
        prim["i0"], prim["i1"] = i, j
        out.append(prim)
        return
    a, b = P[i], P[j]
    ab = b - a
    w = P[i + 1:j] - a
    L = np.linalg.norm(ab)
    if L > 1e-12:
        dist = np.abs(ab[0] * w[:, 1] - ab[1] * w[:, 0]) / L
    else:
        dist = np.linalg.norm(w, axis=1)
    k = i + 1 + int(np.argmax(dist))
    _split(P, i, k, tol, out)
    _split(P, k, j, tol, out)


def _merge(P, prims, tol):
    changed = True
    while changed and len(prims) > 1:
        changed = False
        k = 0
        while k < len(prims) - 1:
            a, b = prims[k], prims[k + 1]
            m = _fit_piece(P[a["i0"]:b["i1"] + 1], tol)
            if m is not None:
                m["i0"], m["i1"] = a["i0"], b["i1"]
                prims[k:k + 2] = [m]
                changed = True
            else:
                k += 1
    return prims


def _turn_angles(q):
    a = q - np.roll(q, 1, axis=0)
    b = np.roll(q, -1, axis=0) - q
    cr = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
    dt = (a * b).sum(axis=1)
    return np.abs(np.arctan2(cr, dt))


def _length(p):
    if p["type"] == "line":
        return float(np.linalg.norm(p["p1"] - p["p0"]))
    if p["type"] == "arc":
        return p["r"] * p["sweep"]
    return 0.0


def recognize(loop, tol=0.02, closed=True, spline_frac=0.05, spline_run=4):
    """고리를 선 · 원호 · 원 · 스플라인 조각 목록으로 나눈다.

    tol         허용 오차(mm). 조각과 점 사이 최대 거리.
    spline_frac 둘레의 이 비율보다 짧은 선 · 원호 조각이
    spline_run  이 개수 이상 이어지면 그 구간을 스플라인 하나로 묶는다.

    돌려줌: [{'type': 'line'|'arc'|'circle'|'spline', ...}, ...]
      line   p0 p1
      arc    center r p0 p1 pm(가운데 점) ccw sweep(라디안)
      circle center r
      spline pts (K,2) — 지나는 점
    모든 조각에 dev(최대 오차) 가 붙는다.
    """
    q = np.asarray(loop, float)
    if len(q) < 2:
        return []
    if closed and len(q) >= 3:
        c, r, dev = fit_circle(q)
        if np.isfinite(r) and dev <= tol:
            ang = np.unwrap(np.arctan2(q[:, 1] - c[1], q[:, 0] - c[0]))
            if np.all(np.diff(ang) > 0) or np.all(np.diff(ang) < 0):
                return [{"type": "circle", "center": c, "r": r, "dev": dev}]
        s = int(np.argmax(_turn_angles(q)))   # 이음매를 가장 날카로운 모서리에
        q = np.roll(q, -s, axis=0)
        P = np.vstack([q, q[:1]])
    else:
        P = q

    prims = []
    _split(P, 0, len(P) - 1, tol, prims)
    prims = _merge(P, prims, tol)

    if closed and len(prims) > 1:          # 이음매 넘어 첫 · 끝 조각 합치기
        a, b = prims[-1], prims[0]
        if _fit_piece(np.vstack([P[a["i0"]:-1], P[:b["i1"] + 1]]), tol) is not None:
            q = np.roll(q, -a["i0"], axis=0)   # 이음매를 옮겨 다시 나눈다
            P = np.vstack([q, q[:1]])
            prims = []
            _split(P, 0, len(P) - 1, tol, prims)
            prims = _merge(P, prims, tol)
        if len(prims) == 1 and prims[0]["type"] == "arc":
            c, r, dev = fit_circle(q)
            return [{"type": "circle", "center": c, "r": r, "dev": dev}]

    perim = float(np.linalg.norm(np.diff(P, axis=0), axis=1).sum())
    prims = _splinify(P, prims, perim * spline_frac, spline_run, tol)
    for p in prims:
        p.pop("i0", None)
        p.pop("i1", None)
    return prims


def _splinify(P, prims, short_len, run_min, tol):
    def short(p):
        return p["type"] in ("line", "arc") and _length(p) < short_len

    out, run = [], []

    def flush():
        if len(run) >= run_min:
            i0, i1 = run[0]["i0"], run[-1]["i1"]
            pts = _dp_keep(P[i0:i1 + 1], tol / 2)
            seg = P[i0:i1 + 1]
            out.append({"type": "spline", "pts": pts, "i0": i0, "i1": i1,
                        "dev": _poly_dev(seg, pts)})
        else:
            out.extend(run)
        run.clear()

    for p in prims:
        if short(p):
            run.append(p)
        else:
            flush()
            out.append(p)
    flush()
    return out


def _dp_keep(q, tol):
    keep = np.zeros(len(q), bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(q) - 1)]
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        a, b = q[i], q[j]
        ab = b - a
        w = q[i + 1:j] - a
        L = np.linalg.norm(ab)
        dist = (np.abs(ab[0] * w[:, 1] - ab[1] * w[:, 0]) / L if L > 1e-12
                else np.linalg.norm(w, axis=1))
        k = int(np.argmax(dist))
        if dist[k] > tol:
            keep[i + 1 + k] = True
            stack += [(i, i + 1 + k), (i + 1 + k, j)]
    return q[keep].copy()


def _poly_dev(q, poly):
    best = np.full(len(q), np.inf)
    for a, b in zip(poly[:-1], poly[1:]):
        ab = b - a
        L2 = ab.dot(ab)
        t = np.clip(((q - a) @ ab) / L2, 0, 1) if L2 > 0 else np.zeros(len(q))
        best = np.minimum(best, np.linalg.norm(q - (a + t[:, None] * ab), axis=1))
    return float(best.max()) if len(q) else 0.0


# ----------------------------------------------------------------- 스케치로
def to_sketch(prims, sketch=None):
    """조각 목록을 스케치에 넣는다.

    sketch=None 이면 {'lines', 'arcs', 'circles', 'splines'} dict 를 돌려준다.
    sketch 가 있으면 메서드 이름(line/add_line, arc/add_arc, circle/add_circle)과
    매개변수 이름을 보고 부른다. 메서드가 없으면 같은 이름의 목록 속성
    (lines · arcs · circles · splines)에 덧붙인다. 스플라인은 늘 splines 에 넣는다.
    """
    d = {"lines": [], "arcs": [], "circles": [], "splines": []}
    for p in prims:
        t = p["type"]
        if t == "line":
            d["lines"].append((tuple(p["p0"]), tuple(p["p1"])))
        elif t == "arc":
            d["arcs"].append({"center": tuple(p["center"]), "r": float(p["r"]),
                              "p0": tuple(p["p0"]), "p1": tuple(p["p1"]),
                              "pm": tuple(p["pm"]), "ccw": bool(p["ccw"])})
        elif t == "circle":
            d["circles"].append((tuple(p["center"]), float(p["r"])))
        elif t == "spline":
            d["splines"].append([tuple(x) for x in p["pts"]])
    if sketch is None:
        return d
    if hasattr(sketch, "line_pts"):          # 휴티아 hutia_sketch.Sketch — 박철중 2026-12-11 묶으며 더함
        return _to_hutia_sketch(prims, sketch)

    for a, b in d["lines"]:
        _call(sketch, ("add_line", "line"), "lines", (a, b),
              {"p0": a, "p1": b, "start": a, "end": b, "a": a, "b": b})
    for arc in d["arcs"]:
        c, r = arc["center"], arc["r"]
        a0 = math.degrees(math.atan2(arc["p0"][1] - c[1], arc["p0"][0] - c[0]))
        a1 = math.degrees(math.atan2(arc["p1"][1] - c[1], arc["p1"][0] - c[0]))
        if not arc["ccw"]:
            a0, a1 = a1, a0
        _call(sketch, ("add_arc", "arc"), "arcs", (arc["p0"], arc["pm"], arc["p1"]),
              {"center": c, "c": c, "r": r, "radius": r,
               "a0": a0, "a1": a1, "start_angle": a0, "end_angle": a1,
               "start_deg": a0, "end_deg": a1,
               "p0": arc["p0"], "p1": arc["p1"], "pm": arc["pm"],
               "start": arc["p0"], "end": arc["p1"], "mid": arc["pm"]})
    for c, r in d["circles"]:
        _call(sketch, ("add_circle", "circle"), "circles", (c, r),
              {"center": c, "c": c, "r": r, "radius": r})
    for sp in d["splines"]:
        fn = getattr(sketch, "add_spline", None) or getattr(sketch, "spline", None)
        if callable(fn):
            fn(sp)
        else:
            if not hasattr(sketch, "splines") or sketch.splines is None:
                sketch.splines = []
            sketch.splines.append(sp)
    return sketch


def _to_hutia_sketch(prims, sk):
    """hutia_sketch.Sketch 모양: 점 번호를 나눠 쓰는 선(line_pts) · 호 [원 번호, 시작점, 끝점](반시계) ·
    원 [중심 점, r] · 스플라인 [점 번호…]. 이어진 조각의 끝점은 같은 점이라 끌면 같이 움직인다."""
    idx = {}

    def pt(q):
        key = (round(float(q[0]), 6), round(float(q[1]), 6))
        if key not in idx:
            idx[key] = sk.point(*key)
        return idx[key]
    for p in prims:
        t = p["type"]
        if t == "line":
            sk.line_pts(pt(p["p0"]), pt(p["p1"]))
        elif t == "arc":
            c = sk.point(*map(float, p["center"])); sk.circles.append([c, float(p["r"])])
            a, b = pt(p["p0"]), pt(p["p1"])
            sk.arcs.append([c, a, b] if p["ccw"] else [c, b, a])
        elif t == "circle":
            sk.circle(float(p["center"][0]), float(p["center"][1]), float(p["r"]))
        elif t == "spline":
            sk.splines.append([pt(q) for q in p["pts"]])
    return sk


def _call(sketch, names, listname, posargs, kw):
    for nm in names:
        fn = getattr(sketch, nm, None)
        if callable(fn):
            try:
                params = [p for p in inspect.signature(fn).parameters.values()
                          if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
            except (TypeError, ValueError):
                params = []
            names_ = [p.name for p in params]
            if names_ and all(n in kw for n in names_
                              if params[names_.index(n)].default is inspect._empty):
                return fn(**{n: kw[n] for n in names_ if n in kw})
            return fn(*posargs)
    lst = getattr(sketch, listname, None)
    if lst is None:
        lst = []
        setattr(sketch, listname, lst)
    lst.append(posargs)


# ----------------------------------------------------------------- PNG
_COL = {"line": (30, 110, 230), "arc": (230, 120, 20), "circle": (20, 170, 80),
        "spline": (200, 40, 160), "pts": (150, 150, 150)}

_FONT = {  # 5x7, 줄마다 5비트
    "A": "01110 10001 10001 11111 10001 10001 10001",
    "B": "11110 10001 10001 11110 10001 10001 11110",
    "C": "01110 10001 10000 10000 10000 10001 01110",
    "D": "11110 10001 10001 10001 10001 10001 11110",
    "E": "11111 10000 10000 11110 10000 10000 11111",
    "F": "11111 10000 10000 11110 10000 10000 10000",
    "G": "01110 10001 10000 10111 10001 10001 01111",
    "H": "10001 10001 10001 11111 10001 10001 10001",
    "I": "01110 00100 00100 00100 00100 00100 01110",
    "K": "10001 10010 10100 11000 10100 10010 10001",
    "L": "10000 10000 10000 10000 10000 10000 11111",
    "M": "10001 11011 10101 10101 10001 10001 10001",
    "N": "10001 11001 10101 10011 10001 10001 10001",
    "O": "01110 10001 10001 10001 10001 10001 01110",
    "P": "11110 10001 10001 11110 10000 10000 10000",
    "R": "11110 10001 10001 11110 10100 10010 10001",
    "S": "01111 10000 10000 01110 00001 00001 11110",
    "T": "11111 00100 00100 00100 00100 00100 00100",
    "U": "10001 10001 10001 10001 10001 10001 01110",
    "V": "10001 10001 10001 10001 10001 01010 00100",
    "W": "10001 10001 10001 10101 10101 10101 01010",
    "X": "10001 10001 01010 00100 01010 10001 10001",
    "Y": "10001 10001 01010 00100 00100 00100 00100",
    "Z": "11111 00001 00010 00100 01000 10000 11111",
    "0": "01110 10001 10011 10101 11001 10001 01110",
    "1": "00100 01100 00100 00100 00100 00100 01110",
    "2": "01110 10001 00001 00010 00100 01000 11111",
    "3": "11110 00001 00001 01110 00001 00001 11110",
    "4": "00010 00110 01010 10010 11111 00010 00010",
    "5": "11111 10000 11110 00001 00001 10001 01110",
    "6": "00110 01000 10000 11110 10001 10001 01110",
    "7": "11111 00001 00010 00100 01000 01000 01000",
    "8": "01110 10001 10001 01110 10001 10001 01110",
    "9": "01110 10001 10001 01111 00001 00010 01100",
    ".": "00000 00000 00000 00000 00000 01100 01100",
    ":": "00000 01100 01100 00000 01100 01100 00000",
    "=": "00000 00000 11111 00000 11111 00000 00000",
    "-": "00000 00000 00000 11111 00000 00000 00000",
    "/": "00001 00010 00010 00100 01000 01000 10000",
    "(": "00010 00100 01000 01000 01000 00100 00010",
    ")": "01000 00100 00010 00010 00010 00100 01000",
    " ": "00000 00000 00000 00000 00000 00000 00000",
}


class _Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.img = np.full((h, w, 3), 255, np.uint8)

    def dot(self, x, y, col, rad=1):
        x, y = int(round(x)), int(round(y))
        self.img[max(0, y - rad):min(self.h, y + rad + 1),
                 max(0, x - rad):min(self.w, x + rad + 1)] = col

    def line(self, a, b, col, rad=1):
        n = int(max(abs(b[0] - a[0]), abs(b[1] - a[1]))) + 1
        for t in np.linspace(0, 1, n + 1):
            self.dot(a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]), col, rad)

    def text(self, x, y, s, col=(0, 0, 0), k=2):
        for ch in s.upper():
            rows = _FONT.get(ch, _FONT[" "]).split()
            for r, bits in enumerate(rows):
                for c, bit in enumerate(bits):
                    if bit == "1":
                        self.img[y + r * k:y + (r + 1) * k,
                                 x + c * k:x + (c + 1) * k] = col
            x += 6 * k

    def save(self, path):
        raw = b"".join(b"\x00" + self.img[r].tobytes() for r in range(self.h))

        def chunk(tag, data):
            return (struct.pack(">I", len(data)) + tag + data +
                    struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))
        png = (b"\x89PNG\r\n\x1a\n" +
               chunk(b"IHDR", struct.pack(">IIBBBBB", self.w, self.h, 8, 2, 0, 0, 0)) +
               chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
        with open(path, "wb") as f:
            f.write(png)


def _prim_poly(p, n=96):
    if p["type"] == "line":
        return np.array([p["p0"], p["p1"]])
    if p["type"] == "circle":
        t = np.linspace(0, 2 * math.pi, n)
        return p["center"] + p["r"] * np.column_stack([np.cos(t), np.sin(t)])
    if p["type"] == "arc":
        c = p["center"]
        a0 = math.atan2(p["p0"][1] - c[1], p["p0"][0] - c[0])
        sw = p["sweep"] if p["ccw"] else -p["sweep"]
        t = a0 + np.linspace(0, sw, n)
        return c + p["r"] * np.column_stack([np.cos(t), np.sin(t)])
    return np.asarray(p["pts"])


def render_png(path, panels, title="", size=(1200, 520)):
    """panels: [(caption, loop_points (K,2), prims), ...] 를 가로로 그린다."""
    W, H = size
    cv = _Canvas(W, H)
    cv.text(16, 12, title, (0, 0, 0), 3)
    n = len(panels)
    pw = W // n
    top, bot = 60, 80
    for i, (cap, loop, prims) in enumerate(panels):
        x0 = i * pw
        allp = [np.asarray(loop)] + [_prim_poly(p) for p in prims]
        A = np.vstack(allp)
        lo, hi = A.min(0), A.max(0)
        span = max(hi - lo) or 1.0
        s = min(pw - 40, H - top - bot) / span
        cx = x0 + pw / 2 - s * (lo[0] + hi[0]) / 2
        cy = top + (H - top - bot) / 2 + s * (lo[1] + hi[1]) / 2

        def tr(q):
            return (cx + s * q[0], cy - s * q[1])
        for p in prims:
            poly = _prim_poly(p)
            for a, b in zip(poly[:-1], poly[1:]):
                cv.line(tr(a), tr(b), _COL[p["type"]], 2)
        for q in np.asarray(loop)[::max(1, len(loop) // 200)]:
            cv.dot(*tr(q), _COL["pts"], 0)
        cv.text(x0 + 12, H - bot + 10, cap, (0, 0, 0), 2)
        cnt = {}
        for p in prims:
            cnt[p["type"]] = cnt.get(p["type"], 0) + 1
        cv.text(x0 + 12, H - bot + 36,
                " ".join(f"{k[:3]}={v}" for k, v in sorted(cnt.items())),
                (60, 60, 60), 2)
    lx = W - 4 * 110
    for j, k in enumerate(("line", "arc", "circle", "spline")):
        cv.line((lx + j * 110, 22), (lx + j * 110 + 24, 22), _COL[k], 3)
        cv.text(lx + j * 110 + 30, 16, k, _COL[k], 2)
    cv.save(path)
    return path
