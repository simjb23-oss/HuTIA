# 휴티아 판금 3차(카티아 V5 판금 쪽) — 말린 벽 · 호퍼 · 플랜지 컷아웃 · 브리지 (김일 2026-12-11, 곽두팔 배분 판금 ①②)
#   hutia_sheetmetal · hutia_sheetmetal_more 는 고치지 않고 S.folded · S.flat_pattern · S.check 를 한 겹 더 감싼다(install()).
#   감싼 순서와 상관없이 겹쳐 돈다: 내 키를 뺀 사본을 앞 함수(원래 것이거나 more 감싼 것)에 넘기고, 그 위에 내 것만 더한다.
#
# ① 말린 벽(Rolled Wall) — sm["kind"] = "rolled", sm["roll"] = {"r0": 아래 안쪽 반지름, "r1": 위 안쪽 반지름(없으면 r0 = 원통),
#        "h": 높이, "gap": 이음 틈(mm, 중립면에서 잰 호 길이)}
#      접은 모양 = 단면(두께 t, 벽에 수직) 회전. 원뿔이면 펼친 모양 = 부채꼴 띠(중립 반지름 r + k·t/cosβ 기준), 원통이면 사각.
# ② 호퍼(Hopper, 사각 → 사각) — sm["kind"] = "hopper", sm["hopper"] = {"w0", "d0": 아래 안쪽 가로 · 세로, "w1", "d1": 위,
#        "h": 높이, "dx", "dy": 위 중심 어긋남, "gap": 이음 틈(앞면 가운데)}
#      네 면은 평면, 모서리 네 곳은 굽힘(각 = 이웃 면 법선 사이 각, 반지름 sm["r"]). 펼친 모양 = 앞면 반쪽 → 오른 → 뒤 → 왼 → 앞면 반쪽,
#      면은 안쪽 날카로운 치수에서 굽힘마다 setback r·tan(θ/2) 를 빼고 그 사이에 BA = θ(r + k·t) 띠를 넣는다(곧은 관이면 교과서 식과 같음).
#      3D 접은 모양은 모서리를 날카롭게 그린다(펼친 길이 · 도면 · 점검은 반지름을 셈).
# ③ 플랜지 컷아웃(Flange cutout) — sm["flange_cutouts"] = [{"flange": 번호, "a": 들임 뺀 시작점부터 변 방향 거리, "w": 폭,
#        "d0": 바닥판 쪽으로 더 판 깊이(0 = 굽힘 시작선까지), "v": 굽힘 끝에서 벽 위로 판 높이(없으면 벽 끝까지 = 홈)}]
#      굽힘을 가로질러 판다(벽 구멍 cutouts 와 달리 굽힘 구역도 따 냄). 첫 굽힘만 — 플랜지 위 플랜지가 있으면 v 를 꼭 준다.
# ④ 브리지(Bridge) — sm["bridges"] = [{"x", "y", "L": 위 평평한 길이, "w": 폭, "height": 높이, "ramp": 비탈 길이(없으면 height),
#        "angle": 바닥판 위 방향 °}]  두 긴 변을 째고(랜스) 가운데 띠를 사다리꼴로 들어 올림. 펼친 모양 = 째는 선 두 줄(틈 0.2).
import copy
import math

import cadquery as cq
import numpy as np

import hutia_sheetmetal as S

MY_KEYS = ("flange_cutouts", "bridges")
KINDS = ("rolled", "hopper")
LANCE = 0.2   # 펼친 판에 그리는 째는 선 폭(레이저 칼 폭 정도)


def _mine(sm):
    return isinstance(sm, dict) and (sm.get("kind") in KINDS or any(sm.get(k) for k in MY_KEYS))


def _strip(sm):
    out = dict(sm)
    for k in MY_KEYS:
        out.pop(k, None)
    return out


def _seg_poly(pts):
    return cq.Workplane("XY").polyline([tuple(map(float, p)) for p in pts]).close()


# ───────── 새 부품 ─────────
def new_rolled(r0=40.0, h=80.0, r1=None, t=1.0, r=1.0, gap=0.5, material="스테인리스"):
    """말린 벽 판금 부품 기록(원통 · 원뿔)."""
    sm = S.new_sheet(10, 10, t, r, material)
    sm.update(kind="rolled", roll={"r0": float(r0), "r1": float(r0 if r1 is None else r1), "h": float(h), "gap": float(gap)})
    return sm


def new_hopper(w0=60.0, d0=40.0, w1=120.0, d1=80.0, h=70.0, dx=0.0, dy=0.0, t=1.0, r=1.0, gap=0.5, material="스테인리스"):
    """호퍼 판금 부품 기록(아래 사각 → 위 사각)."""
    sm = S.new_sheet(10, 10, t, r, material)
    sm.update(kind="hopper", hopper={"w0": float(w0), "d0": float(d0), "w1": float(w1), "d1": float(d1), "h": float(h),
                                     "dx": float(dx), "dy": float(dy), "gap": float(gap)})
    return sm


def add_flange_cutout(sm, flange, a, w, v=None, d0=0.0):
    c = {"flange": int(flange), "a": float(a), "w": float(w), "d0": float(d0)}
    if v is not None:
        c["v"] = float(v)
    sm.setdefault("flange_cutouts", []).append(c)
    return c


def add_bridge(sm, x, y, L, w, height, angle=0.0, ramp=None):
    b = {"x": float(x), "y": float(y), "L": float(L), "w": float(w), "height": float(height), "angle": float(angle)}
    if ramp is not None:
        b["ramp"] = float(ramp)
    sm.setdefault("bridges", []).append(b)
    return b


# ───────── ① 말린 벽 ─────────
def _roll(sm):
    g = sm["roll"]; t, k = float(sm["t"]), float(sm["k"])
    r0, r1, h = float(g["r0"]), float(g.get("r1", g["r0"])), float(g["h"])
    beta = math.atan2(r1 - r0, h)                # 벽이 세로에서 기운 각(+ = 위로 벌어짐)
    off = t / math.cos(beta)                     # 수평으로 잰 두께
    rn0, rn1 = r0 + k * off, r1 + k * off        # 중립 반지름(아래 · 위)
    rm = (rn0 + rn1) / 2
    phi = 2 * math.pi - float(g.get("gap", 0.0)) / rm
    return t, k, r0, r1, h, beta, off, rn0, rn1, phi


def rolled_folded(sm):
    t, k, r0, r1, h, beta, off, rn0, rn1, phi = _roll(sm)
    prof = cq.Workplane("XZ").polyline([(r0, 0), (r0 + off, 0), (r1 + off, h), (r1, h)]).close()
    body = prof.revolve(math.degrees(phi), (0, 0, 0), (0, 1, 0))
    return body.rotate((0, 0, 0), (0, 0, 1), math.degrees((2 * math.pi - phi) / 2))  # 이음 틈을 +X 쪽 가운데에


def rolled_flat(sm):
    t, k, r0, r1, h, beta, off, rn0, rn1, phi = _roll(sm)
    s = h / math.cos(beta)                       # 빗변(벽) 길이
    if abs(r1 - r0) < 1e-9:
        L = phi * rn0
        face = _seg_poly([(0, 0), (L, 0), (L, h), (0, h)]).extrude(t)
        return face, []
    sb = abs(math.sin(beta))
    Rb, Rt = rn0 / sb, rn1 / sb                  # 원뿔 꼭지에서 아래 · 위 중립선까지(빗변 방향)
    th = phi * sb                                # 부채꼴 각
    a0, a1 = math.pi / 2 - th / 2, math.pi / 2 + th / 2
    P = lambda R, a: (R * math.cos(a), R * math.sin(a))
    w = (cq.Workplane("XY").moveTo(*P(Rb, a0)).threePointArc(P(Rb, math.pi / 2), P(Rb, a1))
         .lineTo(*P(Rt, a1)).threePointArc(P(Rt, math.pi / 2), P(Rt, a0)).close())
    return w.extrude(t), []


def rolled_check(sm):
    t, k, r0, r1, h, beta, off, rn0, rn1, phi = _roll(sm)
    out = []
    if min(r0, r1) <= 0: out.append("말린 벽: 반지름은 0보다 커야 합니다")
    if h <= 0: out.append("말린 벽: 높이는 0보다 커야 합니다")
    if float(sm["roll"].get("gap", 0)) < 0: out.append("말린 벽: 이음 틈은 0 이상")
    if phi <= 0: out.append("말린 벽: 이음 틈이 둘레보다 큽니다")
    if abs(math.degrees(beta)) > 80: out.append(f"말린 벽: 벽이 {abs(math.degrees(beta)):.0f}° 기울어 거의 평판입니다(80° 이하)")
    mr = 5 * t
    if min(r0, r1) < mr: out.append(f"말린 벽: 반지름 {min(r0, r1):g} 이 5t = {mr:g} 보다 작아 3롤로 말기 어렵습니다")
    return out


# ───────── ② 호퍼 ─────────
def _hop_pts(sm):
    g = sm["hopper"]
    w0, d0, w1, d1, h = (float(g[k]) for k in ("w0", "d0", "w1", "d1", "h"))
    dx, dy = float(g.get("dx", 0)), float(g.get("dy", 0))
    b = np.array([(-w0 / 2, -d0 / 2, 0), (w0 / 2, -d0 / 2, 0), (w0 / 2, d0 / 2, 0), (-w0 / 2, d0 / 2, 0)], float)
    tp = np.array([(dx - w1 / 2, dy - d1 / 2, h), (dx + w1 / 2, dy - d1 / 2, h), (dx + w1 / 2, dy + d1 / 2, h), (dx - w1 / 2, dy + d1 / 2, h)], float)
    return b, tp, h


def _normals(b, tp):
    ns = []
    for i in range(4):
        j = (i + 1) % 4
        n = np.cross(b[j] - b[i], tp[i] - b[i]); ns.append(n / np.linalg.norm(n))   # 바깥(앞면 = −Y)
    return ns


def _offset_pts(b, tp, h, d):
    """네 면을 바깥으로 d 만큼 민 면들의 아래(z 0) · 위(z h) 꼭짓점."""
    ns = _normals(b, tp)
    ds = [float(ns[i] @ b[i]) + d for i in range(4)]
    out = []
    for z in (0.0, h):
        q = []
        for i in range(4):
            A_ = np.array([ns[i - 1], ns[i], [0, 0, 1.0]]); rhs = np.array([ds[i - 1], ds[i], z])
            q.append(np.linalg.solve(A_, rhs))
        out.append(np.array(q))
    return out[0], out[1]


def _bend_angles(b, tp):
    ns = _normals(b, tp)
    return [math.degrees(math.acos(max(-1.0, min(1.0, float(ns[i - 1] @ ns[i]))))) for i in range(4)]   # i = 모서리 i(면 i−1 과 면 i 사이)


def hopper_folded(sm):
    t = float(sm["t"]); b, tp, h = _hop_pts(sm)
    ob, ot = _offset_pts(b, tp, h, t)

    def frustum(lo, hi, z0=-0.0, z1=None):
        w0 = cq.Wire.makePolygon([cq.Vector(*p) for p in lo], close=True)
        w1 = cq.Wire.makePolygon([cq.Vector(*p) for p in hi], close=True)
        return cq.Workplane(obj=cq.Solid.makeLoft([w0, w1], True))
    # 안쪽은 위아래로 조금 늘려 깨끗이 뺀다
    ext = lambda lo, hi, e: (lo + (lo - hi) * e / h, hi + (hi - lo) * e / h)
    ib, it = ext(b, tp, 1.0)
    body = frustum(ob, ot).cut(frustum(ib, it))
    gap = float(sm["hopper"].get("gap", 0.0))
    if gap > 0:   # 앞면(면 0) 가운데 이음
        ns = _normals(b, tp)
        mb, mt = (b[0] + b[1]) / 2, (tp[0] + tp[1]) / 2
        e = (b[1] - b[0]) / np.linalg.norm(b[1] - b[0])
        up = mt - mb; L = float(np.linalg.norm(up))
        pl = cq.Plane(origin=tuple(mb + up / 2 - ns[0] * t * 2), xDir=tuple(e), normal=tuple(ns[0]))
        body = body.cut(cq.Workplane(pl).rect(gap, L * 1.5).extrude(t * 4))
    return body


def _flat_quad(q):
    """3D 평면 사각 [p0 왼아래, p1 오른아래, p2 오른위, p3 왼위] → 2D(p0 원점, p0→p1 = +x)."""
    o = q[0]; ex = q[1] - q[0]; ex = ex / np.linalg.norm(ex)
    nz = np.cross(q[1] - q[0], q[3] - q[0]); nz /= np.linalg.norm(nz); ey = np.cross(nz, ex)
    return [np.array([float((p - o) @ ex), float((p - o) @ ey)]) for p in q]


def _isect(p, d, a, b):
    """직선 p + s·d 와 선분 a→b 직선의 만나는 점."""
    M_ = np.array([d, a - b]).T
    s, _ = np.linalg.solve(M_, a - p)
    return p + d * s


def _trim(q2, s_left, s_right):
    """2D 사각의 왼(p0-p3) · 오른(p1-p2) 변을 안쪽으로 s 만큼 민 사각."""
    p0, p1, p2, p3 = q2
    out = [p0, p1, p2, p3]
    for (a, c), s, (bot_i, top_i) in (((p0, p3), s_left, (0, 3)), ((p1, p2), -s_right, (1, 2))):
        if abs(s) < 1e-12:
            continue
        d = (c - a) / np.linalg.norm(c - a); n = np.array([d[1], -d[0]])   # 왼 변이면 n 은 +x 쪽(안쪽)
        a2 = a + n * s
        out[bot_i] = _isect(a2, d, p0, p1); out[top_i] = _isect(a2, d, p3, p2)
    return out


def _place(q2, P1, P2, off):
    """q2 의 왼 변(p0→p3)을 앞 사각 오른 변(P1→P2)에서 바깥으로 off 떨어진 곳에 맞춘다."""
    d_new = q2[3] - q2[0]; d_old = P2 - P1
    a = math.atan2(d_old[1], d_old[0]) - math.atan2(d_new[1], d_new[0])
    R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    u = d_old / np.linalg.norm(d_old); n = np.array([u[1], -u[0]])
    o = P1 + n * off
    return [o + R @ (p - q2[0]) for p in q2]


def hopper_layout(sm):
    """펼친 사각들(2D, 다듬은 것)과 굽힘선 목록. 앞면 반쪽(가운데 → 모서리 1) · 면 1 · 2 · 3 · 앞면 반쪽(모서리 0 → 가운데)."""
    t, k, r = float(sm["t"]), float(sm["k"]), float(sm["r"])
    b, tp, h = _hop_pts(sm)
    gap = float(sm["hopper"].get("gap", 0.0))
    angs = _bend_angles(b, tp)
    e0 = (b[1] - b[0]) / np.linalg.norm(b[1] - b[0]); e0t = (tp[1] - tp[0]) / np.linalg.norm(tp[1] - tp[0])
    mb, mt = (b[0] + b[1]) / 2, (tp[0] + tp[1]) / 2
    quads = [[mb + e0 * gap / 2, b[1], tp[1], mt + e0t * gap / 2],
             [b[1], b[2], tp[2], tp[1]], [b[2], b[3], tp[3], tp[2]], [b[3], b[0], tp[0], tp[3]],
             [b[0], mb - e0 * gap / 2, mt - e0t * gap / 2, tp[0]]]
    bend_at = [1, 2, 3, 0]   # quads[i] 와 quads[i+1] 사이 모서리 번호
    sb = lambda c: r * math.tan(math.radians(angs[c]) / 2)
    flat = []; bends = []
    for i, q in enumerate(quads):
        q2 = _flat_quad(q)
        q2 = _trim(q2, sb(bend_at[i - 1]) if i > 0 else 0.0, sb(bend_at[i]) if i < 4 else 0.0)
        if i > 0:
            c = bend_at[i - 1]; ba = S.bend_allowance(angs[c], r, t, k)
            P1, P2 = flat[-1][1], flat[-1][2]
            q2 = _place(q2, P1, P2, ba)
            for j, (a_, c_) in enumerate(((P1, P2), (q2[0], q2[3]))):
                bends.append({"p0": tuple(map(float, a_)), "p1": tuple(map(float, c_)), "angle": angs[c], "dir": "up", "r": r,
                              "ba": ba, "edge": f"모서리 {c}", "step": 1, "hem": False, "center": j == 0})
        flat.append(q2)
    return flat, bends


def hopper_flat(sm):
    t = float(sm["t"])
    flat, bends = hopper_layout(sm)
    lo = []; hi = []
    for q in flat:
        lo += [q[0], q[1]]; hi += [q[3], q[2]]
    ring = lo + hi[::-1]
    face = _seg_poly([tuple(p) for p in ring]).extrude(t)
    return face, bends


def hopper_check(sm):
    g = sm["hopper"]; t, r = float(sm["t"]), float(sm["r"])
    out = []
    for k in ("w0", "d0", "w1", "d1", "h"):
        if float(g[k]) <= 0: out.append(f"호퍼: {k} 는 0보다 커야 합니다")
    if out:
        return out
    b, tp, h = _hop_pts(sm)
    mr = S.MIN_R.get(sm.get("material"), 0.5) * t
    if r < mr - 1e-9:
        out.append(f"호퍼: 굽힘 반지름 {r:g} 이 {sm.get('material')} 최소 {mr:.2f} 보다 작아 갈라질 수 있습니다")
    for c, a in enumerate(_bend_angles(b, tp)):
        if not 1.0 <= a <= 135.0:
            out.append(f"호퍼 모서리 {c}: 굽힘 각 {a:.1f}° — 1° ~ 135° 밖")
    flat, _ = hopper_layout(sm)
    for i, q in enumerate(flat):
        if np.linalg.norm(q[1] - q[0]) < 2 * t or np.linalg.norm(q[2] - q[3]) < 0:
            out.append(f"호퍼 면 {i}: 굽힘을 빼고 남은 평평한 폭이 {np.linalg.norm(q[1] - q[0]):.2f} 로 너무 좁습니다(최소 2t)")
    if float(g.get("gap", 0)) < 0: out.append("호퍼: 이음 틈은 0 이상")
    return out


# ───────── ③ 플랜지 컷아웃 ─────────
def _fc_geom(sm, c):
    pts = S._base(sm)
    fl = sm["flanges"]
    i = int(c["flange"])
    if not 0 <= i < len(fl):
        raise RuntimeError(f"플랜지 컷아웃: 플랜지 {i} 가 없습니다(0~{len(fl) - 1})")
    f = fl[i]
    p0, p1, e, nrm, L = S._edge(pts, f["edge"])
    s0, s1, Ls = S._span(f, p0, p1, e, L)
    segs = S.segments(sm, f)
    ang, r, h, dr, hem = segs[0]
    a, w, d0 = float(c["a"]), float(c["w"]), float(c.get("d0", 0.0))
    if a < -1e-9 or a + w > Ls + 1e-9 or w <= 0:
        raise RuntimeError(f"플랜지 컷아웃: 자리 {a:g} + 폭 {w:g} 가 플랜지 길이 {Ls:.2f} 밖입니다")
    v = c.get("v")
    whole = v is None or float(v) >= h - 1e-9
    if whole and len(segs) > 1:
        raise RuntimeError("플랜지 컷아웃: 플랜지 위 플랜지가 있으면 높이 v 를 벽 길이보다 작게 주세요")
    v = h + 1.0 if whole else float(v)
    return f, s0, e, nrm, (ang, r, h, dr, hem), a, w, d0, v, whole


def _fc_cutter(sm, c):
    t = float(sm["t"]); m = 0.1
    f, s0, e, nrm, (ang, r, h, dr, hem), a, w, d0, v, whole = _fc_geom(sm, c)
    o = (s0[0] + e[0] * (a + w), s0[1] + e[1] * (a + w))
    pl = cq.Plane(origin=(o[0], o[1], -m), xDir=(nrm[0], nrm[1], 0), normal=(-e[0], -e[1], 0))
    rr = max(r - m, 0.01)
    cut = S._chain_solid(pl, t + 2 * m, [(ang, rr, v, dr, False)], w)
    q0 = (s0[0] + e[0] * a, s0[1] + e[1] * a)
    base = [(q0[0] - nrm[0] * d0, q0[1] - nrm[1] * d0), (q0[0] + nrm[0] * 0.01, q0[1] + nrm[1] * 0.01)]
    base = base + [(p[0] + e[0] * w, p[1] + e[1] * w) for p in base[::-1]]
    box = _seg_poly(base).extrude(t + 2 * m).translate((0, 0, -m))
    return cut.union(box)


def _fc_flat(sm, c):
    t, k = float(sm["t"]), float(sm["k"])
    f, s0, e, nrm, (ang, r, h, dr, hem), a, w, d0, v, whole = _fc_geom(sm, c)
    ba = S.bend_allowance(ang, r, t, k)
    top = ba + (h + 1.0 if whole else v)
    q0 = (s0[0] + e[0] * a, s0[1] + e[1] * a)
    P = lambda s, u: (q0[0] + e[0] * s + nrm[0] * u, q0[1] + e[1] * s + nrm[1] * u)
    return _seg_poly([P(0, -d0), P(w, -d0), P(w, top), P(0, top)]).extrude(t + 0.2).translate((0, 0, -0.1))


# ───────── ④ 브리지 ─────────
def _br(b, t):
    L, w, hgt = float(b["L"]), float(b["w"]), float(b["height"])
    rp = float(b.get("ramp", hgt)); A_ = L / 2 + rp
    return L, w, hgt, rp, A_


def _br_place(sol, b):
    return sol.rotate((0, 0, 0), (0, 0, 1), float(b.get("angle", 0))).translate((float(b["x"]), float(b["y"]), 0))


def _br_solids(b, t):
    L, w, hgt, rp, A_ = _br(b, t)
    cut = cq.Workplane("XY").rect(2 * A_, w).extrude(t + 0.2).translate((0, 0, -0.1))
    prof = [(-A_, 0), (-L / 2, hgt), (L / 2, hgt), (A_, 0), (A_, t), (L / 2, hgt + t), (-L / 2, hgt + t), (-A_, t)]
    strip = cq.Workplane("XZ").polyline(prof).close().extrude(w / 2, both=True)
    return _br_place(cut, b), _br_place(strip, b)


def _br_lances(b, t):
    L, w, hgt, rp, A_ = _br(b, t)
    out = []
    for sg in (-1, 1):
        y = sg * (w / 2 + LANCE / 2)
        out.append(_br_place(cq.Workplane("XY").center(0, y).rect(2 * A_, LANCE).extrude(t + 0.2).translate((0, 0, -0.1)), b))
    return out


def bridge_outline(b):
    L, w, hgt, rp, A_ = _br(b, 0)
    a = math.radians(float(b.get("angle", 0))); ca, sa = math.cos(a), math.sin(a)
    return [(float(b["x"]) + x * ca - y * sa, float(b["y"]) + x * sa + y * ca) for x, y in
            ((-A_, -w / 2), (A_, -w / 2), (A_, w / 2), (-A_, w / 2), (-A_, -w / 2))]


# ───────── 감싸는 함수 ─────────
def folded_roll(sm, prev):
    kind = sm.get("kind")
    if kind == "rolled":
        return rolled_folded(sm)
    if kind == "hopper":
        return hopper_folded(sm)
    t = float(sm["t"])
    body = prev(_strip(sm))
    for c in sm.get("flange_cutouts", []):
        body = body.cut(_fc_cutter(sm, c))
    for b in sm.get("bridges", []):
        cut, add = _br_solids(b, t)
        body = body.cut(cut).union(add)
    return body


def flat_roll(sm, prev):
    kind = sm.get("kind")
    if kind == "rolled":
        return rolled_flat(sm)
    if kind == "hopper":
        return hopper_flat(sm)
    t = float(sm["t"])
    face, bends = prev(_strip(sm))
    for c in sm.get("flange_cutouts", []):
        face = face.cut(_fc_flat(sm, c))
    for b in sm.get("bridges", []):
        for ln in _br_lances(b, t):
            face = face.cut(ln)
    return face, bends


def check_roll(sm, prev):
    kind = sm.get("kind")
    if kind == "rolled":
        return rolled_check(sm)
    if kind == "hopper":
        return hopper_check(sm)
    out = list(prev(_strip(sm)))
    t = float(sm["t"])
    for i, c in enumerate(sm.get("flange_cutouts", [])):
        try:
            f, s0, e, nrm, (ang, r, h, dr, hem), a, w, d0, v, whole = _fc_geom(sm, c)
            if a > 1e-9 and a < 2 * t: out.append(f"플랜지 컷아웃 {i}: 플랜지 끝에서 {a:g} — 2t 보다 가까워 남는 살이 찢어질 수 있습니다")
        except Exception as ex:
            out.append(str(ex))
    pts = S._base(sm)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    for i, b in enumerate(sm.get("bridges", [])):
        L, w, hgt, rp, A_ = _br(b, t)
        if hgt > 4 * t: out.append(f"브리지 {i}: 높이 {hgt:g} 가 4t = {4 * t:g} 를 넘어 비탈이 찢어질 수 있습니다")
        if rp < hgt * 0.5: out.append(f"브리지 {i}: 비탈 {rp:g} 가 높이의 절반보다 짧습니다")
        ol = bridge_outline(b)
        if min(p[0] for p in ol) < min(xs) or max(p[0] for p in ol) > max(xs) or min(p[1] for p in ol) < min(ys) or max(p[1] for p in ol) > max(ys):
            out.append(f"브리지 {i}: 바닥판 밖으로 나갑니다")
    return out


def install():
    """S.folded · S.flat_pattern · S.check · S.flat_size 를 감싼다(두 번 불러도 한 번)."""
    if getattr(S, "_roll_wrapped", False):
        return
    o_fold, o_flat, o_check = S.folded, S.flat_pattern, S.check

    def folded(sm, *a, **kw):
        return folded_roll(sm, o_fold) if _mine(sm) else o_fold(sm, *a, **kw)

    def flat_pattern(sm, *a, **kw):
        return flat_roll(sm, o_flat) if _mine(sm) else o_flat(sm, *a, **kw)

    def check(sm, *a, **kw):
        return check_roll(sm, o_check) if _mine(sm) else o_check(sm, *a, **kw)
    S.folded, S.flat_pattern, S.check = folded, flat_pattern, check
    S._roll_wrapped = True


def flat_length_formula_tube(sm):
    """곧은 사각 관(w0=w1, d0=d1)의 교과서 펼친 길이: 2(w+d) − 8r + 4·BA(90°) − 틈 — 시험용."""
    g = sm["hopper"]; t, k, r = float(sm["t"]), float(sm["k"]), float(sm["r"])
    return 2 * (float(g["w0"]) + float(g["d0"])) - 8 * r + 4 * S.bend_allowance(90, r, t, k) - float(g.get("gap", 0))
