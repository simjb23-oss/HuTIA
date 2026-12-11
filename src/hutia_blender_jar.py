# 휴티아 믹서기(블렌더) 용기 틀 — 김춘배 2026-12-11, 곽두팔 주간 일정 「김춘배 ①」(msg_9967c862)
# 용량(L) 하나에서 높이가 저절로 나오는 용기 몸통 · 뚜껑 · 계량 캡. 0.6 · 1.0 · 1.5L 가 같은 틀이다.
#
#   install()                      작업 종류 3개(jar_body · jar_lid · jar_cap) + 식 함수 jar_h() + 라이브러리 틀 「믹서기 용기」
#   jar_height(cap, …)             용량(L) → 몸통 높이(mm). 최대 눈금 = 안쪽 높이 × fill 에서 그 용량이 되게 푼다
#   capacity(cap, …)               거꾸로 — 높이에서 그 눈금까지의 안쪽 부피(L, 리브 뺌)
#   section(a, n, z, spout…)       단면 점(둥근 사각 → 원, 주둥이 쪽은 바깥으로 부풂)
#
# 모양(+Z 위, 손잡이 +X, 주둥이 -X, 눈금 -Y)
#   몸통: 아래 둥근 사각(n_bot, 반폭 bot_a) → 위 둥근 원(n_top, 반폭 top_a) 곡면 로프트(hutia_surface.skin_solid, C2).
#         속은 같은 모양을 벽 두께만큼 줄인 로프트로 판다(바닥 두께 floor_t). 바닥 가운데 칼날 구멍(blade_d) + 받침 고리.
#   와류 리브: 안벽에서 안쪽으로 rib_d 만큼, 바닥부터 rib_h(안쪽 높이 비율)까지. 모서리 쪽(45°+90°k)에 rib_n 개.
#   주둥이: 맨 위 단면의 -X 쪽을 spout_l 만큼 부풀린다(폭 spout_w°) — 아래로 spout_h 에 걸쳐 매끈하게 줄어든다.
#   손잡이: 벽 위 · 아래를 잇는 C 자 스윕(타원 단면 handle_t × handle_b), 벽에서 handle_w 밖으로.
#   눈금: -Y 벽 바깥에 grad_step(L) 마다 각인(깊이 0.3, 큰 눈금은 길게).
# 재질 기본: 트라이탄(투명 · BPA 없음). 칼날 · 베이스는 조태산 님 틀 — 맞물림은 blade_d · ring_h 로만 정한다.
import math

import numpy as np
import cadquery as cq

DEF_BODY = {"cap": 1.5, "bot_a": 45.0, "top_a": 62.0, "n_bot": 3.5, "n_top": 2.3, "wall": 3.0, "floor_t": 4.0, "fill": 0.85,
            "rib_n": 4.0, "rib_d": 6.0, "rib_t": 3.0, "rib_h": 0.6, "rib_draft": 1.0, "spout_l": 14.0, "spout_w": 50.0, "spout_h": 30.0,
            "handle": 1.0, "handle_w": 38.0, "handle_t": 14.0, "handle_b": 24.0, "grad_step": 0.25,
            "blade_d": 56.0, "ring_d": 76.0, "ring_h": 12.0, "m": 48.0}
DEF_LID = {"cap": 1.5, "bot_a": 45.0, "top_a": 62.0, "n_bot": 3.5, "n_top": 2.3, "wall": 3.0, "floor_t": 4.0, "fill": 0.85,
           "spout_l": 14.0, "spout_w": 50.0, "lid_t": 3.0, "plug_h": 12.0, "clear": 0.4, "cap_d": 50.0, "m": 48.0}
DEF_CAP = {"cap": 1.5, "bot_a": 45.0, "top_a": 62.0, "n_bot": 3.5, "n_top": 2.3, "wall": 3.0, "floor_t": 4.0, "fill": 0.85,
           "lid_t": 3.0, "cap_d": 50.0, "cap_ml": 60.0, "clear": 0.4}
SHAPE_KEYS = ("cap", "bot_a", "top_a", "n_bot", "n_top", "wall", "floor_t", "fill")


# ───────── 단면 · 부피 ─────────
def _K(n):
    """둥근 사각 |x/a|^n+|y/a|^n=1 넓이 = 4a²·K(n)."""
    return math.gamma(1 + 1 / n) ** 2 / math.gamma(1 + 2 / n)


def _r(a, n, th):
    """둥근 사각에서 각 th(라디안) 쪽 중심 거리."""
    c, s = abs(math.cos(th)), abs(math.sin(th))
    return a * (c ** n + s ** n) ** (-1.0 / n)


def _lerp(H, z, lo, hi):
    t = min(max(z / H, 0.0), 1.0)
    return lo + (hi - lo) * t


def _area_in(z, H, bot_a, top_a, n_bot, n_top, wall):
    a = _lerp(H, z, bot_a, top_a) - wall
    return 4 * a * a * _K(_lerp(H, z, n_bot, n_top))


def capacity(H, bot_a, top_a, n_bot, n_top, wall, floor_t, fill, ribs=(0, 0, 0, 0)):
    """몸통 높이 H 에서 최대 눈금까지 안쪽 부피(L). 눈금 높이 = floor_t + (H - floor_t)·fill. ribs=(n, d, t, h 비율) 를 빼 준다."""
    zf = floor_t + (H - floor_t) * fill
    k = 40
    zs = np.linspace(floor_t, zf, 2 * k + 1); w = np.ones_like(zs); w[1:-1:2] = 4; w[2:-1:2] = 2
    v = sum(wi * _area_in(z, H, bot_a, top_a, n_bot, n_top, wall) for z, wi in zip(zs, w)) * (zf - floor_t) / (6 * k)
    rn, rd, rt, rh = ribs
    if rn:
        v -= rn * rd * rt * min((H - floor_t) * rh, zf - floor_t)
    return v / 1e6


def jar_height(cap, bot_a, top_a, n_bot, n_top, wall, floor_t, fill):
    """용량(L) → 몸통 높이(mm). 이분법."""
    lo, hi = floor_t + 10.0, 2000.0
    if capacity(hi, bot_a, top_a, n_bot, n_top, wall, floor_t, fill) < cap:
        raise RuntimeError(f"용량 {cap}L 는 이 폭으로 만들 수 없습니다(너무 큼)")
    for _ in range(60):
        mid = (lo + hi) / 2
        if capacity(mid, bot_a, top_a, n_bot, n_top, wall, floor_t, fill) < cap:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def section(a, n, z, m=48, spout_l=0.0, spout_w=50.0):
    """단면 점 [(x, y, z)] — 첫 점 +X. 주둥이는 -X(각 π) 쪽 ±spout_w/2 안을 cos² 모양으로 spout_l 만큼 밖으로."""
    pts = []
    half = math.radians(spout_w) / 2
    for i in range(int(m)):
        t = 2 * math.pi * i / m
        c, s = math.cos(t), math.sin(t)
        x = a * math.copysign(abs(c) ** (2.0 / n), c); y = a * math.copysign(abs(s) ** (2.0 / n), s)
        d = abs(((t - math.pi) + math.pi) % (2 * math.pi) - math.pi)
        if spout_l and d < half:
            r = math.hypot(x, y); k = 1 + spout_l * math.cos(d / half * math.pi / 2) ** 2 / r
            x, y = x * k, y * k
        pts.append((x, y, z))
    return pts


def _loft(rows):
    import hutia_surface as SF
    return SF.skin_solid(rows)


def _body_rows(H, p, inset=0.0, z0=0.0, z1=None):
    """몸통 단면 줄(아래→위). inset = 벽 두께만큼 줄이기. 주둥이는 맨 위 spout_h 안에서만."""
    z1 = H if z1 is None else z1
    m = int(p.get("m", 48))
    sh = min(float(p.get("spout_h", 30.0)), 0.4 * H)
    # 줄을 고르게 많이 — 보간 곡면이 주둥이 쪽에서 출렁이지 않게(구배가 0 에 가까워지는 곳이 생겼다)
    zs = [z0 + (H - sh - z0) * k / 5 for k in range(6)] + [H - sh * 0.6, H - sh * 0.3, H]
    if z1 > H:
        zs.append(z1)
    rows = []
    for z in zs:
        a = _lerp(H, z, p["bot_a"], p["top_a"]) - inset
        n = _lerp(H, z, p["n_bot"], p["n_top"])
        sl = 0.0
        if z > H - sh + 1e-6:
            sl = p.get("spout_l", 0.0) * min((z - (H - sh)) / sh, 1.0 + (z - H) / sh) ** 2
        rows.append(section(a, n, z, m, sl, p.get("spout_w", 50.0)))
    return rows


def _H(p):
    return jar_height(*[float(p[k]) for k in SHAPE_KEYS])


# ───────── 몸통 ─────────
def body_tool(p):
    p = {k: float(v) for k, v in p.items()}
    H = _H(p); w, ft = p["wall"], p["floor_t"]
    if w <= 0.5 or ft <= 0.5:
        raise RuntimeError("믹서기 용기: 벽 · 바닥 두께가 너무 얇습니다")
    outer = _loft(_body_rows(H, p))
    inner = _loft(_body_rows(H, p, inset=w, z0=ft, z1=H + 5.0))
    s = cq.Workplane(obj=outer.cut(inner))
    # 와류 리브 — 모서리 쪽(45°), 안벽에 묻히게
    rn = int(round(p["rib_n"]))
    if rn > 0 and p["rib_d"] > 0:
        hr = (H - ft) * p["rib_h"]
        for k in range(rn):
            th = math.radians(45.0 + 360.0 * k / rn)
            n0, n1 = p["n_bot"], _lerp(H, ft + hr, p["n_bot"], p["n_top"])
            r0 = _r(p["bot_a"] - w, n0, th); r1 = _r(_lerp(H, ft + hr, p["bot_a"], p["top_a"]) - w, n1, th)
            # 구배 리브 — 코어가 위로 빠지게 위로 갈수록 얇게(한쪽 rib_draft°)
            t0 = p["rib_t"] / 2; t1 = max(0.4, t0 - hr * math.tan(math.radians(p.get("rib_draft", 1.0))))
            def quad(ri, ro, tt, z):
                return cq.Wire.makePolygon([cq.Vector(ri, -tt, z), cq.Vector(ro, -tt, z), cq.Vector(ro, tt, z), cq.Vector(ri, tt, z)], close=True)
            rib = cq.Workplane(obj=cq.Solid.makeLoft([quad(r0 - p["rib_d"], r0 + w * 0.5, t0, ft - 0.5),
                                                      quad(r1 - p["rib_d"] * 0.6, r1 + w * 0.5, t1, ft + hr)], True)
                               ).rotate((0, 0, 0), (0, 0, 1), math.degrees(th))
            s = s.union(rib)
    # 바닥 칼날 구멍 + 받침 고리(조태산 님 칼날 · 베이스가 여기에 물린다)
    if p["blade_d"] > 0:
        if p["ring_h"] > 0 and p["ring_d"] > p["blade_d"]:
            ring = (cq.Workplane("XY").workplane(offset=-p["ring_h"]).circle(p["ring_d"] / 2).circle(p["blade_d"] / 2)
                    .extrude(p["ring_h"] + 0.5))
            s = s.union(ring)
        s = s.cut(cq.Workplane("XY").workplane(offset=-p["ring_h"] - 1).circle(p["blade_d"] / 2).extrude(ft + p["ring_h"] + 2))
    # 손잡이(+X, handle<0 이면 -X 대신 +Y)
    if p["handle"]:
        s = s.union(_handle(H, p))
    # 눈금(-Y 벽, 깊이 0.3)
    if p["grad_step"] > 0:
        s = _grads(s, H, p)
    return s


def _handle(H, p):
    w = p["wall"]
    z1, z2 = H * 0.82, H * 0.22
    def xo(z):  # +X 쪽 바깥 벽
        return _lerp(H, z, p["bot_a"], p["top_a"])
    zm = (z1 + z2) / 2
    pts = [cq.Vector(xo(z1) - w * 0.4, 0, z1), cq.Vector(xo(z1) + p["handle_w"] * 0.7, 0, z1 - 0.15 * (z1 - z2)),
           cq.Vector(xo(zm) + p["handle_w"], 0, zm), cq.Vector(xo(z2) + p["handle_w"] * 0.7, 0, z2 + 0.15 * (z1 - z2)),
           cq.Vector(xo(z2) - w * 0.4, 0, z2)]
    # 끝은 수평으로 벽에 꽂는다(끝면이 세로 — 기울면 안쪽으로 삐져나와 코어에 걸린다)
    path = cq.Wire.assembleEdges([cq.Edge.makeSpline(pts, tangents=[cq.Vector(1, 0, 0), cq.Vector(-1, 0, 0)])])
    # 평면 길의 프레네 틀은 옆축(Y)이 늘 같다 — 단면이 뒤틀리지 않아 옆 금형에 걸리지 않는다
    pl = cq.Plane(origin=pts[0], xDir=cq.Vector(0, 1, 0), normal=cq.Vector(1, 0, 0))
    hd = cq.Workplane(pl).ellipse(p["handle_b"] / 2, p["handle_t"] / 2).sweep(cq.Workplane(obj=path), isFrenet=True)
    return hd


def _grads(s, H, p):
    ft, fill = p["floor_t"], p["fill"]
    zf = ft + (H - ft) * fill
    v = p["grad_step"]; k = 1
    while v <= p["cap"] + 1e-9:
        lo, hi = ft, zf
        for _ in range(40):   # 그 부피가 되는 높이
            mid = (lo + hi) / 2
            fz = (mid - ft) / (H - ft)
            if capacity(H, p["bot_a"], p["top_a"], p["n_bot"], p["n_top"], p["wall"], ft, fz) < v:
                lo = mid
            else:
                hi = mid
        z = (lo + hi) / 2
        a = _lerp(H, z, p["bot_a"], p["top_a"])
        L = 16.0 if (k % 2 == 0 or abs(v - p["cap"]) < 1e-9) else 9.0
        s = s.cut(cq.Workplane("XY").box(L, 1.2, 1.0).translate((0, -a - 0.3, z)))   # 벽 속으로 0.3
        v = round(v + p["grad_step"], 6); k += 1
    return s


# ───────── 뚜껑 · 계량 캡 ─────────
def lid_tool(p):
    p = {k: float(v) for k, v in p.items()}
    p.setdefault("spout_h", 30.0)
    H = _H(p); m = int(p.get("m", 48))
    top = section(p["top_a"], p["n_top"], H, m, p["spout_l"], p["spout_w"])
    top2 = [(x, y, H + p["lid_t"]) for x, y, _ in top]
    plate = _loft([top, top2])
    ai = p["top_a"] - p["wall"] - p["clear"]
    a_lo = _lerp(H, H - p["plug_h"], p["bot_a"], p["top_a"]) - p["wall"] - p["clear"]
    plug = _loft([section(a_lo, p["n_top"], H - p["plug_h"], m), section(ai, p["n_top"], H + 0.5, m)])
    plug_in = _loft([section(a_lo - 2.0, p["n_top"], H - p["plug_h"] - 1, m), section(ai - 2.0, p["n_top"], H - 0.01, m)])
    s = cq.Workplane(obj=plate.fuse(plug).cut(plug_in))
    if p["cap_d"] > 0:
        s = s.cut(cq.Workplane("XY").workplane(offset=H - p["plug_h"] - 2).circle(p["cap_d"] / 2).extrude(p["plug_h"] + p["lid_t"] + 4))
    return s


def lid_top(p):
    """뚜껑 윗면 높이(계량 캡 자리) — 조립 · 시험용."""
    return _H({k: float(v) for k, v in p.items()}) + float(p["lid_t"])


def cap_tool(p):
    """계량 캡: 뚜껑 구멍에 끼는 컵(cap_ml) + 위 테두리. 뒤집어 계량컵으로 쓴다."""
    p = {k: float(v) for k, v in p.items()}
    H = _H(p); top = H + p["lid_t"]
    r = p["cap_d"] / 2 - p["clear"]; t = 2.0
    h_in = p["cap_ml"] * 1000 / (math.pi * (r - t) ** 2)
    cup = cq.Workplane("XY").workplane(offset=top - h_in - t).circle(r).extrude(h_in + t)
    cup = cup.cut(cq.Workplane("XY").workplane(offset=top - h_in).circle(r - t).extrude(h_in + 1))
    rim = cq.Workplane("XY").workplane(offset=top).circle(r + 6).circle(r - t).extrude(3.0)
    return cup.union(rim)


# ───────── 끼우기 ─────────
TAGS = {
    "jar_body": ("용기 몸통", ["믹서기 용기", "블렌더 용기", "저그", "jar", "용기"],
                 {"cap": "용량", "bot_a": "바닥 반폭", "top_a": "윗 반폭", "wall": "벽 두께", "rib_n": "리브 개수",
                  "spout_l": "주둥이 길이", "handle_w": "손잡이 폭", "blade_d": "칼날 구멍 지름"}),
    "jar_lid": ("용기 뚜껑", ["믹서기 뚜껑", "뚜껑"], {"cap_d": "계량 캡 구멍 지름", "lid_t": "뚜껑 두께"}),
    "jar_cap": ("계량 캡", ["캡", "계량컵", "작은 뚜껑"], {"cap_ml": "계량 캡 용량"}),
}


def install():
    import hutia_model as M
    if "jar_body" not in M.FEATURES:
        M.FEATURES["jar_body"] = ("믹서기 용기 몸통", dict(DEF_BODY), True)
        M.FEATURES["jar_lid"] = ("믹서기 용기 뚜껑", dict(DEF_LID), True)
        M.FEATURES["jar_cap"] = ("계량 캡", dict(DEF_CAP), True)
        old = M._tool

        def _tool(f, p, ctx, solid):
            t = f["type"]
            if t == "jar_body":
                return body_tool(p)
            if t == "jar_lid":
                return lid_tool(p)
            if t == "jar_cap":
                return cap_tool(p)
            return old(f, p, ctx, solid)
        M._tool = _tool
        M._FUNCS["jar_h"] = lambda *a: jar_height(*a)
        try:
            import hutia_tags as T
            for k, v in TAGS.items():
                T.DEFAULT.setdefault(k, v)
        except Exception:
            pass
    _install_library()


# ───────── 라이브러리 틀 「믹서기 용기」 ─────────
_SHAPE_EXPR = {k: f"={k}" for k in SHAPE_KEYS}


def _jar_doc(doc):
    import hutia_model as M
    import hutia_library as L
    b = M.new_part("용기"); doc["parts"].append(b); b["material"] = "트라이탄"
    L._feat(b, "jar_body", "용기 몸통", "용기 몸통", TAGS["jar_body"][1], TAGS["jar_body"][2],
            **_SHAPE_EXPR, rib_n="=rib_n", spout_l="=spout_l", handle_w="=handle_w", blade_d="=blade_d")
    d = M.new_part("뚜껑"); doc["parts"].append(d); d["material"] = "PP"   # 시판 뚜껑은 PP · TPE — 공용 재질표에 TPE 가 있으면 바꿔도 된다
    L._feat(d, "jar_lid", "뚜껑", "용기 뚜껑", TAGS["jar_lid"][1], TAGS["jar_lid"][2],
            **_SHAPE_EXPR, spout_l="=spout_l", cap_d="=cap_d")
    c = M.new_part("계량 캡"); doc["parts"].append(c); c["material"] = "트라이탄"
    L._feat(c, "jar_cap", "계량 캡", "계량 캡", TAGS["jar_cap"][1], TAGS["jar_cap"][2],
            **_SHAPE_EXPR, cap_d="=cap_d", cap_ml="=cap_ml")


def _known(mat):
    try:
        import hutia_plm as P
        P.density(mat); return True
    except Exception:
        return False


def _install_library():
    import hutia_library as L
    if "믹서기 용기" in L._BY:
        return
    P = L._P
    t = {"name": "믹서기 용기", "desc": "믹서기(블렌더) 용기 — 용량(L)에서 높이가 나온다. 둥근 사각→원 로프트 · 와류 리브 · 주둥이 · 손잡이 · 눈금 · 뚜껑 · 계량 캡",
         "build": _jar_doc,
         "params": [P("cap", "용량", 1.5, 0.3, 2.5, "L"), P("wall", "벽 두께", 3.0, 2.0, 5.0),
                    P("rib_n", "리브 개수", 4, 0, 8, "개"), P("spout_l", "주둥이 길이", 14.0, 0.0, 30.0),
                    P("handle_w", "손잡이 폭(벽 밖으로)", 38.0, 25.0, 60.0), P("blade_d", "칼날 구멍 지름", 56.0, 30.0, 90.0),
                    P("cap_d", "계량 캡 구멍 지름", 50.0, 30.0, 70.0), P("cap_ml", "계량 캡 용량", 60.0, 20.0, 120.0, "mL")],
         # 크기는 1.5L 시판 용기(바닥 반폭 45 · 위 62)에서 세제곱근으로 줄이고 늘린다 — 다른 값을 쓰려면 식을 고치면 된다
         "derived": [("bot_a", "45*(cap/1.5)**(1/3)", "바닥 반폭"), ("top_a", "62*(cap/1.5)**(1/3)", "윗 반폭"),
                     ("n_bot", "3.5", "바닥 사각 정도"), ("n_top", "2.3", "위 사각 정도"),
                     ("floor_t", "4", "바닥 두께"), ("fill", "0.85", "최대 눈금 높이 비"),
                     ("jar_hh", "jar_h(cap, bot_a, top_a, n_bot, n_top, wall, floor_t, fill)", "몸통 높이(용량에서)")]}
    L.TEMPLATES.append(t); L._BY[t["name"]] = t
    for a in ("믹서기", "블렌더 용기", "믹서기 용기 세트", "저그", "용기"):
        L._ALIAS.setdefault(a, "믹서기 용기")
