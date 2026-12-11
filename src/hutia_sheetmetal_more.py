# 휴티아 판금 보강(카티아 V5 판금 쪽) — hutia_sheetmetal.py 를 고치지 않고 감싼다.
# sm dict 에 새 키를 더한다(없으면 folded_more = folded, flat_more = flat_pattern 과 같다):
#   "cutouts": [{"on": "base"|플랜지 번호, "seg": 몇째 벽(0 = 바닥판 변의 첫 벽),
#                "type": "circle"(d) | "rect"(w, h, angle) | "slot"(w = 폭, L = 전체 길이, angle),
#                "x", "y"(바닥판) 또는 "a"(벽: 들임 뺀 시작점 s0 에서 변 방향 거리), "v"(벽: 굽힘 끝에서 벽 위로 거리)}…]
#      플랜지 벽 구멍은 펼친 모양에서 s0 + e·a + 바깥법선·(Σ앞(BA+h) + BA + v) 자리로 옮긴다.
#   "stamps": [{"type": "emboss", "shape": "rect"(w, h)|"circle"(d), "x", "y", "height", "dir", "angle"},
#              {"type": "bead", "x", "y", "L", "w", "height", "angle"},      # 긴 둥근끝 돌출(초안: 평평한 윗면)
#              {"type": "louver", "x", "y", "L", "w", "height", "angle"}]…  # 한 긴 변이 붙은 들린 혀
#      접은 모양은 입체, 펼친 모양은 윤곽선만(FORM 레이어, 보라 일점쇄선).
#   "jogs": [{"x": 굽힘 위치(바닥판 X), "h": 바닥면 높이 차(+ 위), "angle": 90, "r": (없으면 sm["r"])}…]
#      Z자 굽힘 두 번 — 펼친 길이 += BA1 + 벽 + BA2. x 를 가로지르는 플랜지는 안 됨.
#   "corners": [{"a": 덮는 플랜지 번호, "b": 맞닿는 플랜지 번호, "gap": 틈}…]  닫힌 모서리(90° 한 단 플랜지만)
#      a 벽을 b 의 (r + t) 만큼, b 벽을 a 의 (r − gap) 만큼 늘린다(굽힘 구역은 열린 채 = 모서리 릴리프).
# recognize(입체) = 일정 두께 상자형 · L형 판금 → sm dict 초안.
import math
import cadquery as cq
import hutia_sheetmetal as S

Z = cq.Vector(0, 0, 1)
BIG = 1e4


def _v(x, y=0.0, z=0.0):
    return cq.Vector(float(x), float(y), float(z))


# ───────── 공통: 구멍 칼 ─────────
def _cutter(C, U, V, N, c, t):
    """C 기준면 점, U·V 판 안 두 방향, N 재료 쪽 법선. 두께 t 를 관통하는 칼."""
    pl = cq.Plane(origin=(C - N * 0.05).toTuple(), xDir=U.toTuple(), normal=N.toTuple())
    sg = 1.0 if pl.yDir.dot(V) > 0 else -1.0  # 손 방향이 뒤집힌 판이면 각을 반대로
    wp = cq.Workplane(pl)
    typ = c.get("type", "circle")
    if typ == "circle":
        wp = wp.circle(float(c["d"]) / 2)
    elif typ == "rect":
        wp = wp.transformed(rotate=(0, 0, sg * float(c.get("angle", 0)))).rect(float(c["w"]), float(c["h"]))
    elif typ == "slot":
        wp = wp.transformed(rotate=(0, 0, sg * float(c.get("angle", 0)))).slot2D(float(c["L"]), float(c["w"]))
    else:
        raise RuntimeError(f"컷아웃 종류 {typ} 모름")
    return wp.extrude(t + 0.1)


def _wall(sm, f, j):
    """플랜지 f 의 j 째 곧은 벽: (기준면 시작 (u, w), 방향 (du, dw), 벽 길이 h, 펼친 거리 cum = Σ앞(BA+h) + BA_j)."""
    t, k = float(sm["t"]), float(sm["k"])
    segs = S.segments(sm, f)
    if not 0 <= j < len(segs):
        raise RuntimeError(f"플랜지에 {j}째 벽이 없습니다")
    _, ops = S._chain_profile(t, segs)
    i = 0; cum = 0.0
    for jj, (ang, r, h, dr, hem) in enumerate(segs):
        arc = ops[i]; i += 1
        ba = S.bend_allowance(ang, r, t, k)
        if jj == j:
            if h <= 1e-9:
                raise RuntimeError("벽 길이 0 에는 구멍을 낼 수 없습니다")
            p0, p1 = arc[1][1], ops[i][1][1]
            d = ((p1[0] - p0[0]) / h, (p1[1] - p0[1]) / h)
            return p0, d, h, cum + ba
        cum += ba + h
        if h > 1e-9:
            i += 1


def _flange_frame(sm, f):
    pts = S._base(sm)
    p0, p1, e, nrm, L = S._edge(pts, f["edge"])
    s0, s1, Ls = S._span(f, p0, p1, e, L)
    return s0, s1, _v(*e), _v(*nrm), Ls


def _cut_place(sm, c, flat):
    """컷아웃 하나 → (C, U, V, N) 판 위 자리. flat=True 면 펼친 자리."""
    if c.get("on", "base") == "base":
        return _v(c["x"], c["y"]), _v(1), _v(0, 1), Z
    f = sm["flanges"][int(c["on"])]
    s0, s1, e, n, Ls = _flange_frame(sm, f)
    a, v = float(c["a"]), float(c["v"])
    p, d, h, cum = _wall(sm, f, int(c.get("seg", 0)))
    base = _v(*s0) + e * a
    if flat:
        return base + n * (cum + v), e, n, Z
    loc = lambda uw: n * uw[0] + Z * uw[1]
    C = base + loc((p[0] + d[0] * v, p[1] + d[1] * v))
    return C, e, loc(d), loc((-d[1], d[0]))


def cutout_center(sm, c, flat=False):
    C, _, _, _ = _cut_place(sm, c, flat)
    return C


# ───────── 스탬핑 ─────────
def _fp(st, o):
    """스탬프 발자국(원점 중심, 바깥으로 o 만큼 키움) → Workplane 함수."""
    typ = st["type"]
    if typ == "emboss":
        if st.get("shape", "rect") == "circle":
            return lambda wp: wp.circle(float(st["d"]) / 2 + o)
        return lambda wp: wp.rect(float(st["w"]) + 2 * o, float(st["h"]) + 2 * o)
    if typ == "bead":
        return lambda wp: wp.slot2D(float(st["L"]) + 2 * o, float(st["w"]) + 2 * o)
    raise RuntimeError(typ)


def _place(sol, st):
    return sol.rotate((0, 0, 0), (0, 0, 1), float(st.get("angle", 0))).translate((float(st["x"]), float(st["y"]), 0))


def _stamp_solids(st, t):
    """(바닥판에서 뺄 것, 더할 것) — 원점에 만들어 돌리고 옮긴다."""
    hh = float(st["height"])
    if st["type"] in ("emboss", "bead"):
        up = st.get("dir", "up") != "down"
        f0, ft = _fp(st, 0.0), _fp(st, t)
        if up:
            outer = ft(cq.Workplane("XY")).extrude(hh + t)
            inner = f0(cq.Workplane("XY").workplane(offset=-1)).extrude(hh + 1)
        else:
            outer = ft(cq.Workplane("XY").workplane(offset=-hh)).extrude(hh + t)
            inner = f0(cq.Workplane("XY").workplane(offset=t - hh)).extrude(hh + 1)
        cut = f0(cq.Workplane("XY").workplane(offset=-0.01)).extrude(t + 0.02)
        return _place(cut, st), _place(outer.cut(inner), st)
    if st["type"] == "louver":
        L, w = float(st["L"]), float(st["w"])
        cut = cq.Workplane("XY").workplane(offset=-0.01).rect(L, w).extrude(t + 0.02)
        y0 = -w / 2 - 0.5 * t  # 붙은 변 쪽으로 반 t 겹쳐 이어 붙인다
        prof = [(y0, 0.0), (w / 2, hh), (w / 2, hh + t), (y0, t)]
        tongue = cq.Workplane("YZ").workplane(offset=-L / 2).polyline(prof).close().extrude(L)
        return _place(cut, st), _place(tongue, st)
    raise RuntimeError(f"스탬핑 종류 {st['type']} 모름")


def stamp_outline(st, n=48):
    """펼친 모양에 그릴 윤곽선 점 목록(닫힘)."""
    typ = st["type"]
    if typ == "louver" or (typ == "emboss" and st.get("shape", "rect") == "rect"):
        a, b = (float(st["L"]), float(st["w"])) if typ == "louver" else (float(st["w"]), float(st["h"]))
        loc = [(-a / 2, -b / 2), (a / 2, -b / 2), (a / 2, b / 2), (-a / 2, b / 2)]
    elif typ == "emboss":
        r = float(st["d"]) / 2
        loc = [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n)) for i in range(n)]
    else:  # bead = 긴 구멍 모양
        L, w = float(st["L"]), float(st["w"]); r = w / 2; c = L / 2 - r
        loc = [(c + r * math.cos(-math.pi / 2 + math.pi * i / 24), r * math.sin(-math.pi / 2 + math.pi * i / 24)) for i in range(25)] + \
              [(-c + r * math.cos(math.pi / 2 + math.pi * i / 24), r * math.sin(math.pi / 2 + math.pi * i / 24)) for i in range(25)]
    A = math.radians(float(st.get("angle", 0))); x0, y0 = float(st["x"]), float(st["y"])
    pts = [(x0 + x * math.cos(A) - y * math.sin(A), y0 + x * math.sin(A) + y * math.cos(A)) for x, y in loc]
    return pts + [pts[0]]


# ───────── 조그 ─────────
def _jog_segs(sm, jg, hw):
    r = float(jg.get("r", sm["r"])); ang = float(jg.get("angle", 90))
    a, b = ("up", "down") if float(jg["h"]) >= 0 else ("down", "up")
    return [(ang, r, hw, a, False), (ang, r, 0.0, b, False)]


def _jog_end(sm, segs):
    _, ops = S._chain_profile(float(sm["t"]), segs)
    return ops[-1][1][1]


def jog_geom(sm, jg):
    """(segs, 벽 길이 hw, 가로 이동 dx, 높이 dz, 펼친 길이 = BA1 + hw + BA2)."""
    t, k = float(sm["t"]), float(sm["k"])
    H = float(jg["h"]); ang = float(jg.get("angle", 90))
    e0 = _jog_end(sm, _jog_segs(sm, jg, 0.0))
    hw = (abs(H) - abs(e0[1])) / math.sin(math.radians(ang))
    if hw < -1e-9:
        raise RuntimeError(f"조그 높이 {H} 가 굽힘 두 번 최소 높이 {abs(e0[1]):.3f} 보다 작습니다")
    hw = max(hw, 0.0)
    segs = _jog_segs(sm, jg, hw)
    dx, dz = _jog_end(sm, segs)
    r = segs[0][1]
    return segs, hw, dx, dz, 2 * S.bend_allowance(ang, r, t, k) + hw


def _y_span(pts, x0):
    ys = []
    for i in range(len(pts)):
        (xa, ya), (xb, yb) = pts[i - 1], pts[i]
        if (xa - x0) * (xb - x0) < 0:
            ys.append(ya + (yb - ya) * (x0 - xa) / (xb - xa))
        elif abs(xb - x0) < 1e-9:
            ys.append(yb)
    if len(ys) < 2:
        raise RuntimeError(f"조그 x = {x0} 가 바닥판을 가로지르지 않습니다")
    return min(ys), max(ys)


def _jog_ok(sm, x0):
    for i, f in enumerate(sm["flanges"]):
        s0, s1, *_ = _flange_frame(sm, f)
        if min(s0[0], s1[0]) < x0 - 1e-6 and max(s0[0], s1[0]) > x0 + 1e-6:
            raise RuntimeError(f"플랜지 {i} 가 조그 x = {x0} 를 가로지릅니다")


def _halves(body, x0):
    bb = body.val().BoundingBox()
    lo = cq.Workplane("XY").box(BIG, BIG, BIG, centered=(False, True, True)).translate((x0 - BIG, 0, 0))
    hi = cq.Workplane("XY").box(BIG, BIG, BIG, centered=(False, True, True)).translate((x0, 0, 0))
    return body.intersect(lo), body.intersect(hi)


# ───────── 닫힌 모서리 ─────────
def _corner_pair(sm, cn):
    """(A, B, A 가 늘어나는 끝 'end1'|'end0', ext_a, ext_b)."""
    t = float(sm["t"]); n = len(S._base(sm))
    A, B = sm["flanges"][int(cn["a"])], sm["flanges"][int(cn["b"])]
    for f in (A, B):
        if f.get("next") or abs(float(f["angle"]) - 90) > 1e-6:
            raise RuntimeError("닫힌 모서리는 90° 한 단 플랜지만 됩니다")
    if A.get("dir", "up") != B.get("dir", "up"):
        raise RuntimeError("닫힌 모서리 두 플랜지 방향이 다릅니다")
    if B["edge"] == (A["edge"] + 1) % n:
        endA = "end1"
    elif A["edge"] == (B["edge"] + 1) % n:
        endA = "end0"
    else:
        raise RuntimeError("닫힌 모서리 두 플랜지가 이웃 변이 아닙니다")
    if float(A.get("inset1" if endA == "end1" else "inset0", 0)) or float(B.get("inset0" if endA == "end1" else "inset1", 0)):
        raise RuntimeError("닫힌 모서리 쪽 끝에 들임이 있으면 안 됩니다")
    rA, rB = float(A.get("r", sm["r"])), float(B.get("r", sm["r"]))
    return A, B, endA, rB + t, rA - float(cn.get("gap", 0.0))


def _wall_ext(sm, f, end, ext):
    """플랜지 f 의 곧은 벽만 end 쪽으로 ext 만큼 늘린 덩어리(굽힘 구역은 열림)."""
    t = float(sm["t"])
    s0, s1, e, n, Ls = _flange_frame(sm, f)
    _, ops = S._chain_profile(t, S.segments(sm, f))
    q = [ops[0][1][1], ops[1][1][1], ops[1][2][1], ops[0][2][1]]
    org = (_v(*s1) + e * ext) if end == "end1" else _v(*s0)
    pl = cq.Plane(origin=org.toTuple(), xDir=n.toTuple(), normal=(-e).toTuple())
    return cq.Workplane(pl).polyline(q).close().extrude(ext)


def _tab_flat(sm, f, end, ext):
    t, k = float(sm["t"]), float(sm["k"])
    s0, s1, e, n, Ls = _flange_frame(sm, f)
    ba = S.bend_allowance(float(f["angle"]), float(f.get("r", sm["r"])), t, k); h = float(f["h"])
    at, sg = (_v(*s1), 1.0) if end == "end1" else (_v(*s0), -1.0)
    q = [at + n * ba, at + e * (sg * ext) + n * ba, at + e * (sg * ext) + n * (ba + h), at + n * (ba + h)]
    return cq.Workplane("XY").polyline([(p.x, p.y) for p in q]).close().extrude(t)


def _flat_strip(sm, f):
    t, k = float(sm["t"]), float(sm["k"])
    s0, s1, e, n, Ls = _flange_frame(sm, f)
    L = sum(S.bend_allowance(a, r, t, k) + h for a, r, h, _, _ in S.segments(sm, f))
    q = [_v(*s0), _v(*s1), _v(*s1) + n * L, _v(*s0) + n * L]
    return cq.Workplane("XY").polyline([(p.x, p.y) for p in q]).close().extrude(t)


def corner_parts(sm, cn):
    """닫힌 모서리 하나: (a 벽 늘림, b 벽 늘림, a 펼친 혀, b 펼친 혀)."""
    A, B, endA, ea, eb = _corner_pair(sm, cn)
    endB = "end0" if endA == "end1" else "end1"
    if eb <= 1e-9:
        return _wall_ext(sm, A, endA, ea), None, _tab_flat(sm, A, endA, ea), None
    return _wall_ext(sm, A, endA, ea), _wall_ext(sm, B, endB, eb), _tab_flat(sm, A, endA, ea), _tab_flat(sm, B, endB, eb)


def _vol(w):
    try:
        return sum(s.Volume() for s in w.solids().vals())
    except Exception:
        return 0.0


def corner_check(sm):
    """닫힌 모서리 겹침 검사: 접은 벽끼리 · 펼친 띠끼리. 돌려주는 것: 경고 글 목록."""
    out = []
    t = float(sm["t"])
    for i, cn in enumerate(sm.get("corners", [])):
        try:
            A, B, endA, ea, eb = _corner_pair(sm, cn)
        except RuntimeError as ex:
            out.append(f"모서리 {i + 1}: {ex}"); continue
        g = float(cn.get("gap", 0.0))
        if eb <= 1e-9:
            out.append(f"모서리 {i + 1}: 틈 {g} 가 반지름보다 커서 b 벽을 늘릴 수 없습니다")
        wa, wb, ta, tb = corner_parts(sm, cn)
        segA, segB = S.segments(sm, A), S.segments(sm, B)
        # 접은 모양: 각 플랜지(굽힘+벽) + 늘림 덩어리끼리
        def solid3(f, ext):
            s0, s1, e, n, Ls = _flange_frame(sm, f)
            pl = cq.Plane(origin=s1, xDir=n.toTuple(), normal=(-e).toTuple())
            body = S._chain_solid(pl, t, S.segments(sm, f), Ls)
            return body.union(ext) if ext is not None else body
        v3 = _vol(solid3(A, wa).intersect(solid3(B, wb)))
        if v3 > 1e-6:
            out.append(f"모서리 {i + 1}: 접은 벽이 {v3:.3f} mm³ 겹칩니다(틈 {g})")
        fa = _flat_strip(sm, A).union(ta)
        fb = _flat_strip(sm, B).union(tb) if tb is not None else _flat_strip(sm, B)
        v2 = _vol(fa.intersect(fb))
        if v2 > 1e-6:
            out.append(f"모서리 {i + 1}: 펼친 띠가 {v2 / t:.3f} mm² 겹칩니다")
    return out


def check_more(sm):
    return S.check(sm) + corner_check(sm)


# ───────── 접은 모양 · 펼친 모양 ─────────
def folded_more(sm):
    t = float(sm["t"])
    body = S.folded(sm)
    for c in sm.get("cutouts", []):
        body = body.cut(_cutter(*_cut_place(sm, c, False), c, t))
    for st in sm.get("stamps", []):
        cut, add = _stamp_solids(st, t)
        body = body.cut(cut).union(add)
    for cn in sm.get("corners", []):
        wa, wb, _, _ = corner_parts(sm, cn)
        body = body.union(wa)
        if wb is not None:
            body = body.union(wb)
    pts = S._base(sm)
    for jg in sorted(sm.get("jogs", []), key=lambda j: -float(j["x"])):
        x0 = float(jg["x"]); _jog_ok(sm, x0)
        segs, hw, dx, dz, _ = jog_geom(sm, jg)
        y0, y1 = _y_span(pts, x0)
        lo, hi = _halves(body, x0)
        pl = cq.Plane(origin=(x0, y1, 0), xDir=(1, 0, 0), normal=(0, -1, 0))
        body = lo.union(S._chain_solid(pl, t, segs, y1 - y0)).union(hi.translate((dx, 0, dz)))
    return body


def flat_more(sm):
    """(펼친 입체, 굽힘선, 덧그림 {"forms": [{type, pts}…]}). 새 키 없으면 flat_pattern 과 같다."""
    t, k = float(sm["t"]), float(sm["k"])
    face, bends = S.flat_pattern(sm)
    bends = [dict(b) for b in bends]
    for c in sm.get("cutouts", []):
        face = face.cut(_cutter(*_cut_place(sm, c, True), c, t))
    forms = [{"type": st["type"], "pts": stamp_outline(st)} for st in sm.get("stamps", [])]
    for cn in sm.get("corners", []):
        _, _, ta, tb = corner_parts(sm, cn)
        face = face.union(ta)
        if tb is not None:
            face = face.union(tb)
    pts = S._base(sm)
    for jg in sorted(sm.get("jogs", []), key=lambda j: -float(j["x"])):
        x0 = float(jg["x"]); _jog_ok(sm, x0)
        segs, hw, dx, dz, Lj = jog_geom(sm, jg)
        y0, y1 = _y_span(pts, x0)
        lo, hi = _halves(face, x0)
        strip = cq.Workplane("XY").polyline([(x0, y0), (x0 + Lj, y0), (x0 + Lj, y1), (x0, y1)]).close().extrude(t)
        face = lo.union(strip).union(hi.translate((Lj, 0, 0)))
        sh = lambda p: (p[0] + Lj, p[1]) if p[0] > x0 + 1e-9 else p
        for b in bends:
            if (b["p0"][0] + b["p1"][0]) / 2 > x0 + 1e-9:
                b["p0"], b["p1"] = (b["p0"][0] + Lj, b["p0"][1]), (b["p1"][0] + Lj, b["p1"][1])
        for fm in forms:
            if sum(p[0] for p in fm["pts"]) / len(fm["pts"]) > x0:
                fm["pts"] = [(p[0] + Lj, p[1]) for p in fm["pts"]]
        cum = 0.0
        for j, (ang, r, h, dr, hem) in enumerate(segs):
            ba = S.bend_allowance(ang, r, t, k)
            for off in (cum, cum + ba):
                bends.append({"p0": (x0 + off, y0), "p1": (x0 + off, y1), "angle": ang, "dir": dr, "r": r, "ba": ba,
                              "edge": "조그", "step": j + 1, "hem": False, "center": off == cum})
            cum += ba + h
    return face, bends, {"forms": forms}


def flat_size_more(sm):
    bb = flat_more(sm)[0].val().BoundingBox()
    return bb.xlen, bb.ylen


def flat_holes(face, t=None):
    """펼친 판 윗면의 안쪽 고리(구멍) 중심 · 크기 [(cx, cy, w, h)…]."""
    sol = face.val()
    zt = sol.BoundingBox().zmax
    out = []
    for f in sol.Faces():
        if f.geomType() == "PLANE" and abs(f.Center().z - zt) < 1e-6 and f.normalAt().z > 0.99:
            for w in f.innerWires():
                bb = w.BoundingBox()
                out.append(((bb.xmin + bb.xmax) / 2, (bb.ymin + bb.ymax) / 2, bb.xlen, bb.ylen))
    return out


def flat_sheet_more(sm, **kw):
    """S.flat_sheet 를 그대로 쓰되 펼친 모양을 flat_more 로 바꾸고, 스탬핑 윤곽을 FORM 레이어로 덧그린다."""
    import hutia_drawing as D
    face, bends, extra = flat_more(sm)
    old = S.flat_pattern
    S.flat_pattern = lambda _sm: (face, bends)
    try:
        sh = S.flat_sheet(sm, **kw)
    finally:
        S.flat_pattern = old
    lines = D.project(face.val().wrapped, *D.VIEW_DIRS["평면도"])
    b = D._bounds(lines); W, H = b[2] - b[0], b[3] - b[1]; s = sh.meta["scale"]
    ox = D.MARGIN + 30 + (sh.w - 2 * D.MARGIN - 70 - W * s) / 2
    oy = D.MARGIN + D.TB_H + 30 + (sh.h - 2 * D.MARGIN - D.TB_H - 80 - H * s) / 2
    P = lambda x, y: (ox + (x - b[0]) * s, oy + (y - b[1]) * s)
    names = {"emboss": "엠보스", "bead": "비드", "louver": "루버"}
    for fm in extra["forms"]:
        sh.line([P(*p) for p in fm["pts"]], 0.3, "-.", "#8e44ad", "FORM")
        cx = sum(p[0] for p in fm["pts"]) / len(fm["pts"]); cy = max(p[1] for p in fm["pts"])
        sh.text(*P(cx, cy), names.get(fm["type"], fm["type"]), 2.5, "center", "bottom", 0.0, "#8e44ad", "FORM")
    sh.meta["forms"] = extra["forms"]
    return sh


def export_flat_more(sm, path, **kw):
    import hutia_drawing as D
    D.render(flat_sheet_more(sm, **kw), path)
    return path


# ───────── 판금 인식(초안) ─────────
def _chain_wire(w):
    eds = [(e.startPoint(), e.endPoint()) for e in w.Edges()]
    pts = [eds[0][0], eds[0][1]]; used = {0}
    while len(used) < len(eds):
        last = pts[-1]
        for i, (a, b) in enumerate(eds):
            if i in used: continue
            if (a - last).Length < 1e-6: pts.append(b); used.add(i); break
            if (b - last).Length < 1e-6: pts.append(a); used.add(i); break
        else:
            break
    return [(round(p.x, 6), round(p.y, 6)) for p in pts[:-1]]


def recognize(shape, material="스테인리스"):
    """일정 두께 상자형 · L형(바닥판 Z 아래, 90° 플랜지) 입체 → sm dict 초안. dict["warnings"] 에 못 맞춘 것."""
    sol = shape.val() if hasattr(shape, "val") else shape
    faces = sol.Faces()
    planes = [f for f in faces if f.geomType() == "PLANE"]
    bot = max((f for f in planes if f.normalAt().z < -0.999), key=lambda f: f.Area())
    z0 = bot.Center().z
    tops = [f for f in planes if f.normalAt().z > 0.999 and f.Center().z > z0 + 1e-6]
    t = round(min(tops, key=lambda f: (f.Center().z, -f.Area())).Center().z - z0, 6)
    base = _chain_wire(bot.outerWire())
    if S._area(base) < 0:
        base = base[::-1]
    i0 = min(range(len(base)), key=lambda i: (base[i][1], base[i][0]))  # 맨 아래 · 왼쪽 점부터(new_sheet 와 같은 변 번호)
    base = base[i0:] + base[:i0]
    holes = []
    for w in bot.innerWires():
        if all(e.geomType() == "CIRCLE" for e in w.Edges()):
            bb = w.BoundingBox()
            holes.append({"d": round(bb.xlen, 6), "x": round((bb.xmin + bb.xmax) / 2, 6), "y": round((bb.ymin + bb.ymax) / 2, 6)})
    cyls = []
    for f in faces:
        if f.geomType() == "CYLINDER":
            cy = f._geomAdaptor().Cylinder(); ax = cy.Axis()
            loc, dr = ax.Location(), ax.Direction()
            cyls.append((cq.Vector(loc.X(), loc.Y(), loc.Z()), cq.Vector(dr.X(), dr.Y(), dr.Z()), cy.Radius()))
    sm = {"t": t, "r": None, "k": S.K_TABLE.get(material, 0.44), "material": material, "base": [list(p) for p in base],
          "holes": holes, "flanges": [], "warnings": []}
    rs = []
    for i in range(len(base)):
        p0, p1, e, nrm, L = S._edge(base, i)
        E, Nv, P0 = _v(*e), _v(*nrm), _v(*p0, z0)
        hit = [(loc, rad) for loc, dr, rad in cyls if abs(abs(dr.dot(E)) - 1) < 1e-6
               and abs((loc - P0).dot(Nv)) < 1e-6 and abs((loc - P0).cross(E).Length - abs((loc - P0).dot(Z))) < 1e-6]
        if not hit:
            continue
        r = min(rad for _, rad in hit); zc = hit[0][0].z - z0
        up = zc > t / 2
        walls = [f for f in planes if abs(f.normalAt().dot(Nv) - 1) < 1e-6
                 and abs((f.Center() - P0).dot(Nv) - (r + t)) < 1e-5]
        if not walls:
            sm["warnings"].append(f"{i}번 변: 굽힘은 있는데 90° 벽을 못 찾았습니다"); continue
        wf = max(walls, key=lambda f: f.Area()); bb = wf.BoundingBox()
        h = (bb.zmax - z0 - (r + t)) if up else (z0 - r - bb.zmin)
        proj = [(cq.Vector(*v.toTuple()) - P0).dot(E) for v in wf.Vertices()]
        fl = {"edge": i, "h": round(h, 6), "angle": 90.0, "dir": "up" if up else "down", "r": round(r, 6)}
        a, b = min(proj), L - max(proj)
        if a > 1e-6: fl["inset0"] = round(a, 6)
        if b > 1e-6: fl["inset1"] = round(b, 6)
        sm["flanges"].append(fl); rs.append(r)
    sm["r"] = round(min(rs), 6) if rs else t
    for fl in sm["flanges"]:
        if abs(fl["r"] - sm["r"]) < 1e-6: del fl["r"]
    vol = S.folded(sm).val().Volume()
    if abs(vol - sol.Volume()) > 1e-3 * sol.Volume():
        sm["warnings"].append(f"다시 접은 부피 {vol:.2f} ≠ 원래 {sol.Volume():.2f} — 판금이 아니거나 아직 못 읽는 모양")
    return sm
