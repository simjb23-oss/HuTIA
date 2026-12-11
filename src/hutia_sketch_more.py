# 휴티아 스케처 보강(카티아 V5 쪽, 2026-12-11) — 스케치 분석 · 타원 · 코닉 · 3D 교선 · 3D 실루엣 투영.
# hutia_sketch.Sketch 에 메서드로 붙는다(hutia_sketch.py 는 고치지 않음 — hutia_sketch_shapes 와 같은 방식, import 한 줄이면 붙는다).
#   sk.sketch_analysis(tol=1e-6)            — Sketch Analysis: 열린 끝점 · 겹친 요소 · 자기 교차 · 고립 점 · 닫힌 고리 수 · 구속 상태
#                                             → dict(목록) + d["text"] 한국어 보고
#   sk.ellipse(cx, cy, a, b, angle=0, n=32) — 타원(중심 · 장반경 · 단반경 · 장축 각°). 닫힌 스플라인(점 n 개)으로 넣는다 → 돌출 가능
#   sk.conic(start, end, tangent, rho)      — 코닉(시작 · 끝 · 두 접선이 만나는 점 · rho 0~1). 열린 스플라인. start/end 에 점 번호를 주면 그 점을 같이 쓴다
#   sk.intersect_3d(solid, plane)           — Intersect 3D Elements: cadquery 입체와 스케치 평면의 교선을 선 · 호 · 원 · 스플라인으로(고정)
#   sk.project_silhouette(solid, plane)     — Project 3D Silhouette Edges: 원통 · 원뿔 · 구 · 원환 · 회전면의 실루엣 모서리를 평면에 투영(고정)
#   plane: cq.Plane 또는 "XY" · "XZ" · "YZ"(hutia_model.BASE_PLANES 와 같은 축).
# 타원 · 코닉 점은 「offset」 구속으로 중심(코닉은 시작점)에 묶인다 — 중심을 끌면 모양째 따라간다(자유도 2).
# 네트워크 · 파일 쓰기 없음.
import math
import numpy as np
from hutia_sketch import Sketch

PLANES = {"XY": ((0, 0, 0), (1, 0, 0), (0, 0, 1)), "XZ": ((0, 0, 0), (1, 0, 0), (0, -1, 0)),
          "YZ": ((0, 0, 0), (0, 1, 0), (1, 0, 0))}
KIND = {"l": "선", "c": "원·호", "s": "곡선"}


# ───────────────────────── 1) 스케치 분석 ─────────────────────────
def _closed_ref(sk, ref):
    k, i = ref
    if k == "c":
        return not any(a[0] == i for a in sk.arcs)
    if k == "s":
        q = sk.splines[i]
        return len(q) > 2 and q[0] == q[-1]
    return False


def _arc_of(sk, ci):
    return next((a for a in sk.arcs if a[0] == ci), None)


def _ang_in(sk, ci, p, tol=1e-9):
    """점 p 의 각이 원 ci 의 호 범위 안(끝 제외)인가. 온 원이면 늘 True."""
    a = _arc_of(sk, ci)
    if a is None:
        return True
    C = sk.pts[sk.circles[ci][0]]
    ang = lambda q: math.atan2(q[1] - C[1], q[0] - C[0])
    a0 = ang(sk.pts[a[1]]); span = (ang(sk.pts[a[2]]) - a0) % (2 * math.pi) or 2 * math.pi
    t = (ang(p) - a0) % (2 * math.pi)
    return tol < t < span - tol


def _on_interior(sk, ref, p, tol):
    """점 p 가 도형 ref 의 안쪽(끝이 아닌 곳) 위에 있는가."""
    k, i = ref
    if any(math.dist(p, e) < tol for e in sk.ends(ref)):
        return False
    if k == "l":
        a, b = (np.array(sk.pts[q], float) for q in sk.lines[i]); u = b - a; L = np.linalg.norm(u)
        if L < tol:
            return False
        d = np.array(p, float) - a; t = (d @ u) / L
        return tol < t < L - tol and abs(u[0] * d[1] - u[1] * d[0]) / L < tol
    if k == "c":
        c, r = sk.circles[i]; C = sk.pts[c]
        return abs(math.dist(p, C) - r) < tol and _ang_in(sk, i, p)
    sm = sk.spline_samples(i)
    stol = max(tol, 1e-3)   # 곡선은 꺾은선 근사라 조금 넉넉히
    for s0, s1 in zip(sm, sm[1:]):
        a, b = np.array(s0), np.array(s1); u = b - a; L = np.linalg.norm(u)
        if L < 1e-12:
            continue
        d = np.array(p) - a; t = (d @ u) / L
        if -stol <= t <= L + stol and abs(u[0] * d[1] - u[1] * d[0]) / L < stol:
            return True
    return False


def _geo(sk, ref):
    """정확 계산용: ("l", a, b) · ("c", 중심, r) — 곡선은 None."""
    k, i = ref
    if k == "l":
        return ("l",) + tuple(np.array(sk.pts[p], float) for p in sk.lines[i])
    if k == "c":
        c, r = sk.circles[i]
        return ("c", np.array(sk.pts[c], float), float(r))
    return None


def _exact_hits(sk, ra, rb, tol):
    """선 · 원/호 둘의 엇갈림 점(정확). 맞닿기(접함)는 뺀다."""
    A, B = _geo(sk, ra), _geo(sk, rb)
    if A[0] == "c" and B[0] == "l":
        A, B, ra, rb = B, A, rb, ra
    on_seg = lambda g, x: (lambda u, L: L > tol and -tol <= (x - g[1]) @ u / L <= L + tol)(g[2] - g[1], np.linalg.norm(g[2] - g[1]))
    pts = []
    if A[0] == "l" and B[0] == "l":
        d0, d1 = A[2] - A[1], B[2] - B[1]; den = d0[0] * d1[1] - d0[1] * d1[0]
        if abs(den) < 1e-12:
            return []
        w = B[1] - A[1]
        t = (w[0] * d1[1] - w[1] * d1[0]) / den; u = (w[0] * d0[1] - w[1] * d0[0]) / den
        if -1e-12 <= t <= 1 + 1e-12 and -1e-12 <= u <= 1 + 1e-12:
            pts = [A[1] + t * d0]
    elif A[0] == "l":
        C, r = B[1], B[2]; d = A[2] - A[1]; f = A[1] - C
        a2, b2, c2 = d @ d, 2 * f @ d, f @ f - r * r
        disc = b2 * b2 - 4 * a2 * c2
        if a2 < 1e-24 or disc <= (1e-9 * max(1.0, b2 * b2)):
            return []   # 안 만남 · 접함
        for s in (1, -1):
            t = (-b2 + s * math.sqrt(disc)) / (2 * a2)
            if -1e-12 <= t <= 1 + 1e-12:
                pts.append(A[1] + t * d)
        pts = [x for x in pts if _ang_in(sk, rb[1], x, -1e-12)]
    else:
        C0, r0, C1, r1 = A[1], A[2], B[1], B[2]; dd = np.linalg.norm(C1 - C0)
        if dd < tol or dd >= r0 + r1 - tol or dd <= abs(r0 - r1) + tol:
            return []
        a = (r0 * r0 - r1 * r1 + dd * dd) / (2 * dd); h = math.sqrt(max(r0 * r0 - a * a, 0.0))
        e = (C1 - C0) / dd; m = C0 + a * e; nrm = np.array([-e[1], e[0]])
        pts = [x for x in (m + h * nrm, m - h * nrm) if _ang_in(sk, ra[1], x, -1e-12) and _ang_in(sk, rb[1], x, -1e-12)]
    if A[0] == "l":
        pts = [x for x in pts if on_seg(A, x)]
    ea, eb = sk.ends(ra), sk.ends(rb)
    return [tuple(float(v) for v in x) for x in pts
            if not (any(math.dist(x, e) < max(tol, 1e-6) for e in ea) and any(math.dist(x, e) < max(tol, 1e-6) for e in eb))]


def _crossings(sk, refs, tol):
    """도형 사이(또는 한 곡선 스스로)의 엇갈림. 선 · 원/호끼리는 정확히, 곡선이 끼면 꺾은선 근사. 끝에서 맞닿는 것은 뺀다."""
    out = []
    exact = [r for r in refs if r[0] in "lc"]
    for x in range(len(exact)):
        for y in range(x + 1, len(exact)):
            out += [(exact[x], exact[y], p) for p in _exact_hits(sk, exact[x], exact[y], tol)]
    curves = [r for r in refs if r[0] == "s"]
    if not curves:
        return out
    S, own, idx = [], [], []
    for r in refs:
        pl = sk.samples(r, n=48) if r[0] == "c" else sk.samples(r)
        for j in range(len(pl) - 1):
            S.append(tuple(pl[j]) + tuple(pl[j + 1])); own.append(r); idx.append(j)
    S = np.array(S, float)
    p, q = S[:, :2], S[:, 2:]; d = q - p
    P0 = p[:, None, :]; D0 = d[:, None, :]; P1 = p[None, :, :]; D1 = d[None, :, :]
    den = D0[..., 0] * D1[..., 1] - D0[..., 1] * D1[..., 0]
    w = P1 - P0
    with np.errstate(divide="ignore", invalid="ignore"):
        t = (w[..., 0] * D1[..., 1] - w[..., 1] * D1[..., 0]) / den
        u = (w[..., 0] * D0[..., 1] - w[..., 1] * D0[..., 0]) / den
    hit = (np.abs(den) > 1e-14) & (t >= 0) & (t < 1) & (u >= 0) & (u < 1)
    sp = np.array([o[0] == "s" for o in own])
    hit &= (sp[:, None] | sp[None, :])   # 곡선이 낀 쌍만(선 · 원끼리는 위에서 정확히 셌다)
    hit = np.triu(hit, 1)
    nseg = {r: own.count(r) for r in curves}
    seen = []
    for a, b in zip(*np.nonzero(hit)):
        ra, rb = own[a], own[b]
        if ra == rb:   # 한 곡선 안: 이웃 토막(닫힌 곡선은 처음 · 끝도 이웃)은 빼기
            if abs(idx[a] - idx[b]) <= 1 or (_closed_ref(sk, ra) and abs(idx[a] - idx[b]) == nseg[ra] - 1):
                continue
        x = tuple(float(v) for v in p[a] + t[a, b] * d[a])
        near = lambda r: any(math.dist(x, e2) < max(tol, 1e-4) for e2 in sk.ends(r))
        if near(ra) and near(rb):
            continue
        if any(math.dist(s, x) < 1e-3 for s in seen):
            continue
        seen.append(x); out.append((ra, rb, x))
    return out


def _overlaps(sk, tol):
    """같은 도형 두 번 · 한 줄 위에서 겹친 선 · 같은 원 위에서 겹친 호/원."""
    out = []
    L = [(i, np.array(sk.pts[a], float), np.array(sk.pts[b], float)) for i, (a, b) in enumerate(sk.lines)]
    for x in range(len(L)):
        i, a, b = L[x]; u = b - a; n = np.linalg.norm(u)
        if n < tol:
            continue
        u = u / n
        for y in range(x + 1, len(L)):
            j, p, q = L[y]
            cr = lambda v: u[0] * v[1] - u[1] * v[0]
            if abs(cr(p - a)) > tol or abs(cr(q - a)) > tol:
                continue   # 한 줄 위가 아님
            s0, s1 = sorted(((p - a) @ u, (q - a) @ u))
            if min(n, s1) - max(0.0, s0) > tol:
                out.append((("l", i), ("l", j)))
    C = list(range(len(sk.circles)))
    for x in C:
        for y in C[x + 1:]:
            (c1, r1), (c2, r2) = sk.circles[x], sk.circles[y]
            if math.dist(sk.pts[c1], sk.pts[c2]) > tol or abs(r1 - r2) > tol:
                continue
            A, B = _arc_of(sk, x), _arc_of(sk, y)
            if A is None or B is None:
                out.append((("c", x), ("c", y))); continue
            mid = lambda ci: sk.samples(("c", ci), n=8)
            if any(_ang_in(sk, y, m) for m in mid(x)[1:-1]) or any(_ang_in(sk, x, m) for m in mid(y)[1:-1]):
                out.append((("c", x), ("c", y)))
    for x in range(len(sk.splines)):
        for y in range(x + 1, len(sk.splines)):
            P = [tuple(sk.pts[k]) for k in sk.splines[x]]; Q = [tuple(sk.pts[k]) for k in sk.splines[y]]
            if len(P) == len(Q) and (all(math.dist(a, b) < tol for a, b in zip(P, Q)) or all(math.dist(a, b) < tol for a, b in zip(P, Q[::-1]))):
                out.append((("s", x), ("s", y)))
    return out


def sketch_analysis(sk, tol=1e-6):
    """카티아 Sketch Analysis 와 같은 점검. 돌려주는 dict:
    open_ends [(x, y)] · overlaps [(ref, ref)] · crossings [(ref, ref, (x, y))] · touches [(ref 끝이 닿은 다른 ref, (x, y))]
    isolated [점 번호](도형에도 구속에도 안 쓰임) · construction [점 번호](구속에만 쓰이는 보조점) · zero_length [ref]
    branches [(x, y)](세 갈래 이상) · loops 닫힌 고리 수 · open_chains 열린 줄 수
    constraint {"state": "under"|"full"|"over", "dof", "redundant", "conflict"} · ok(돌출 가능) · issues [한국어] · text(보고)"""
    refs = sk.refs()
    # 노드(끝점 좌표 묶음)
    nodes = []
    def node(p):
        for k, q in enumerate(nodes):
            if math.dist(p, q) < tol:
                return k
        nodes.append(p); return len(nodes) - 1
    deg, edges, zero = {}, [], []
    loops = 0
    for r in refs:
        if _closed_ref(sk, r):
            loops += 1; continue
        e = sk.ends(r)
        if len(e) != 2:
            continue
        if r[0] == "l" and math.dist(e[0], e[1]) < tol:
            zero.append(r); continue
        a, b = node(e[0]), node(e[1])
        deg[a] = deg.get(a, 0) + 1; deg[b] = deg.get(b, 0) + 1; edges.append((a, b))
    open_ends = [nodes[k] for k, d in sorted(deg.items()) if d == 1]
    branches = [nodes[k] for k, d in sorted(deg.items()) if d >= 3]
    # 이어진 덩어리마다 닫힘 · 열림
    par = list(range(len(nodes)))
    def f(x):
        while par[x] != x:
            par[x] = par[par[x]]; x = par[x]
        return x
    for a, b in edges:
        par[f(a)] = f(b)
    comps = {}
    for k in deg:
        comps.setdefault(f(k), []).append(k)
    open_chains = 0
    for ks in comps.values():
        if all(deg[k] == 2 for k in ks):
            loops += 1
        elif any(deg[k] == 1 for k in ks):
            open_chains += 1
        else:   # 갈래만 있고 열린 끝 없는 덩어리: 독립 고리 수(E - V + 1)만큼
            ne = sum(1 for a, b in edges if f(a) == f(ks[0]))
            loops += ne - len(ks) + 1
    overlaps = _overlaps(sk, tol)
    ov = {frozenset(o) for o in overlaps}
    crossings = [c for c in _crossings(sk, refs, tol) if frozenset((c[0], c[1])) not in ov]
    # 끝이 다른 도형 가운데에 닿은 곳(T 자)
    touches = []
    for r in refs:
        for e in sk.ends(r):
            for o in refs:
                if o != r and frozenset((r, o)) not in ov and _on_interior(sk, o, e, max(tol, 1e-6)):
                    touches.append((r, o, tuple(e)))
    # 고립 점
    geo = set()
    for a, b in sk.lines:
        geo.update((a, b))
    for c, _ in sk.circles:
        geo.add(c)
    for _, a, b in sk.arcs:
        geo.update((a, b))
    for q in sk.splines:
        geo.update(q)
    used = set()
    for c in sk.cons:
        for t, a in zip(Sketch.ARGS.get(c[0], ""), c[1:]):
            if t == "p":
                used.add(a)
    loose = [i for i in range(len(sk.pts)) if i not in geo]
    isolated = [i for i in loose if i not in used]
    construction = [i for i in loose if i in used]
    # 구속 상태
    try:
        A = sk.analyze()
        cst = {"state": A["state"], "dof": A["dof"], "redundant": A["redundant"], "conflict": A["conflict"]}
    except Exception as ex:   # 모르는 구속 등
        cst = {"state": "error", "dof": None, "redundant": [], "conflict": [], "error": str(ex)}
    issues = []
    fmt = lambda p: f"({p[0]:.3f}, {p[1]:.3f})"
    nm = lambda r: f"{KIND[r[0]]} {r[1]}"
    if open_ends:
        issues.append(f"열린 끝점 {len(open_ends)}곳: " + ", ".join(fmt(p) for p in open_ends[:6]) + (" …" if len(open_ends) > 6 else ""))
    if overlaps:
        issues.append(f"겹친 요소 {len(overlaps)}쌍: " + ", ".join(f"{nm(a)}={nm(b)}" for a, b in overlaps[:6]))
    if crossings:
        issues.append(f"자기 교차 {len(crossings)}곳: " + ", ".join(f"{nm(a)}×{nm(b)} {fmt(x)}" for a, b, x in crossings[:6]))
    if touches:
        issues.append(f"끝이 다른 요소 가운데에 닿음(T 자) {len(touches)}곳: " + ", ".join(f"{nm(a)}→{nm(b)} {fmt(x)}" for a, b, x in touches[:6]))
    if branches:
        issues.append(f"세 갈래 이상 갈림 점 {len(branches)}곳: " + ", ".join(fmt(p) for p in branches[:6]))
    if zero:
        issues.append(f"길이 0 인 선 {len(zero)}개: " + ", ".join(nm(r) for r in zero))
    if isolated:
        issues.append(f"고립 점 {len(isolated)}개: 점 " + ", ".join(str(i) for i in isolated))
    if cst["state"] == "over":
        issues.append(f"구속 넘침: 겹치는 구속 {cst['redundant']} · 어긋난 구속 {cst['conflict']}")
    elif cst["state"] == "error":
        issues.append("구속 계산 실패: " + cst.get("error", ""))
    ok = loops > 0 and not (open_ends or overlaps or crossings or touches or branches or zero)
    state_ko = {"under": f"덜 구속(남은 자유도 {cst['dof']})", "full": "완전 구속", "over": "넘친 구속", "error": "계산 실패"}[cst["state"]]
    lines = ["스케치 분석",
             f"- 요소: 선 {len(sk.lines)} · 원/호 {len(sk.circles)} · 곡선 {len(sk.splines)} · 점 {len(sk.pts)}",
             f"- 닫힌 고리 {loops}개 · 열린 줄 {open_chains}개",
             f"- 열린 끝점: {len(open_ends) or '없음'}" + (f" — {', '.join(fmt(p) for p in open_ends[:6])}" if open_ends else ""),
             f"- 겹친 요소: {len(overlaps) or '없음'}" + (f" — {', '.join(f'{nm(a)}={nm(b)}' for a, b in overlaps[:6])}" if overlaps else ""),
             f"- 자기 교차: {len(crossings) + len(touches) or '없음'}",
             f"- 고립 점: {len(isolated) or '없음'}" + (f" (보조점 {len(construction)}개는 구속에 쓰여 괜찮음)" if construction else ""),
             f"- 구속 상태: {state_ko}",
             "판정: " + ("돌출 가능(닫힌 윤곽 이상 없음)" if ok else ("고칠 것: " + "; ".join(issues) if issues else "닫힌 윤곽이 없습니다"))]
    return {"open_ends": open_ends, "overlaps": overlaps, "crossings": crossings, "touches": touches, "isolated": isolated,
            "construction": construction, "zero_length": zero, "branches": branches, "loops": loops, "open_chains": open_chains,
            "constraint": cst, "ok": ok, "issues": issues, "text": "\n".join(lines)}


# ───────────────────────── 2) 타원 · 코닉 ─────────────────────────
def ellipse(sk, cx, cy, a, b, angle=0.0, n=32, constrain=True):
    """타원 → 닫힌 스플라인(점 n 개, 첫 점 = 장축 끝). constrain 이면 각 점을 중심에 offset 구속(중심 따라 움직임)."""
    if a <= 0 or b <= 0:
        raise ValueError("타원 반경은 0 보다 커야 합니다")
    if b > a:
        a, b, angle = b, a, angle + 90.0
    n = max(8, int(n))
    th = math.radians(angle); ca, sa = math.cos(th), math.sin(th)
    c = sk.point(cx, cy)
    ps = []
    for k in range(n):
        t = 2 * math.pi * k / n
        x, y = a * math.cos(t), b * math.sin(t)
        dx, dy = x * ca - y * sa, x * sa + y * ca
        p = sk.point(cx + dx, cy + dy); ps.append(p)
        if constrain:
            sk.add("offset", c, p, float(dx), float(dy))
    sk.splines.append(ps + [ps[0]])
    return {"center": c, "points": ps, "spline": len(sk.splines) - 1, "a": float(a), "b": float(b), "angle": float(angle)}


def _xy(sk, p):
    return (tuple(map(float, sk.pts[p])), p) if isinstance(p, (int, np.integer)) else ((float(p[0]), float(p[1])), None)


def conic_point(P0, P2, T, rho, t):
    """코닉(유리 2차 베지어, 무게 w = rho/(1-rho)) 위 점."""
    w = rho / (1.0 - rho)
    b0, b1, b2 = (1 - t) ** 2, 2 * w * t * (1 - t), t * t
    s = b0 + b1 + b2
    return ((b0 * P0[0] + b1 * T[0] + b2 * P2[0]) / s, (b0 * P0[1] + b1 * T[1] + b2 * P2[1]) / s)


def conic(sk, start, end, tangent, rho=0.5, n=17, constrain=True):
    """코닉(카티아 Conic: 두 끝 · 접선 교점 · rho). rho<0.5 타원 호, =0.5 포물선, >0.5 쌍곡선.
    start · end 는 (x, y) 또는 이미 있는 점 번호(선과 이어 닫힌 윤곽 만들 때). 속 점은 시작점에 offset 구속."""
    if not 0.0 < rho < 1.0:
        raise ValueError("rho 는 0 과 1 사이여야 합니다")
    (P0, i0), (P2, i2) = _xy(sk, start), _xy(sk, end)
    T = (float(tangent[0]), float(tangent[1]))
    cr = (P2[0] - P0[0]) * (T[1] - P0[1]) - (P2[1] - P0[1]) * (T[0] - P0[0])
    if abs(cr) < 1e-12:
        raise ValueError("접선 교점이 시작 · 끝과 한 줄 위에 있으면 코닉을 만들 수 없습니다")
    n = max(5, int(n))
    a = i0 if i0 is not None else sk.point(*P0)
    b = i2 if i2 is not None else sk.point(*P2)
    q = [a]
    for k in range(1, n - 1):
        x, y = conic_point(P0, P2, T, rho, k / (n - 1))
        p = sk.point(x, y); q.append(p)
        if constrain:
            sk.add("offset", a, p, x - P0[0], y - P0[1])
    q.append(b)
    sk.splines.append(q)
    return {"start": a, "end": b, "points": q, "spline": len(sk.splines) - 1, "rho": float(rho)}


# ───────────────────────── 3) 4) 3D → 스케치 ─────────────────────────
def as_plane(plane):
    import cadquery as cq
    if isinstance(plane, str):
        o, x, z = PLANES[plane]
        return cq.Plane(cq.Vector(*o), cq.Vector(*x), cq.Vector(*z))
    return plane


def _section(shape, origin, normal):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Section
    from OCP.gp import gp_Pln, gp_Pnt, gp_Dir
    import cadquery as cq
    s = BRepAlgoAPI_Section(shape.wrapped if hasattr(shape, "wrapped") else shape,
                            gp_Pln(gp_Pnt(*origin), gp_Dir(*normal)), False)
    s.Build()
    if not s.IsDone():
        return []
    return cq.Shape.cast(s.Shape()).Edges()


def _add_edges(sk, edges, plane, fix=True, tol=1e-6):
    """3D 선들을 평면에 내려(평면 좌표 x, y) 스케치 요소로. 같은 자리 끝점은 한 점으로 같이 쓴다. 돌려주는 것 [ref…]."""
    L = lambda v: (lambda q: (q.x, q.y))(plane.toLocalCoords(v))
    pmap = []
    def P(xy):
        for (q, i) in pmap:
            if math.dist(q, xy) < tol * 10:
                return i
        i = sk.point(*xy); pmap.append((xy, i))
        if fix:
            sk.fix(i)
        return i
    out, seen = [], []
    for e in edges:
        a, b = L(e.startPoint()), L(e.endPoint()); m = L(e.positionAt(0.5))
        key = (a, b, m)
        if any(all(math.dist(x, y) < 1e-5 for x, y in zip(key, s)) or
               (math.dist(a, s[1]) < 1e-5 and math.dist(b, s[0]) < 1e-5 and math.dist(m, s[2]) < 1e-5) for s in seen):
            continue   # 같은 선 두 번(이음매 등)
        seen.append(key)
        gt = e.geomType()
        closed = math.dist(a, b) < 1e-7
        if gt == "LINE":
            if math.dist(a, b) > 1e-7:
                out.append(("l", sk.line_pts(P(a), P(b))))
        elif gt == "CIRCLE" and abs(e.normal().dot(plane.zDir)) > 1 - 1e-6:
            C = L(e.arcCenter()); r = e.radius()
            if closed:
                ci = sk.circle(*C, r)
            else:
                ci = sk.circle(*C, r); pa, pb = P(a), P(b)
                # 시작→끝 반시계가 가운데 점을 지나는 쪽으로
                a0 = math.atan2(a[1] - C[1], a[0] - C[0]); a1 = math.atan2(b[1] - C[1], b[0] - C[0]); am = math.atan2(m[1] - C[1], m[0] - C[0])
                ccw = (am - a0) % (2 * math.pi) < (a1 - a0) % (2 * math.pi)
                sk.arcs.append([ci, pa, pb] if ccw else [ci, pb, pa])
            if fix:
                sk.fix(sk.circles[ci][0])
                sk.add("radius", ci, float(r))
            out.append(("c", ci))
        else:   # 타원 · 스플라인 · 기울어진 원 → 지나는 점 스플라인
            n = 33
            pts = [L(e.positionAt(k / (n - 1))) for k in range(n)]
            if closed:
                q = [P(p) for p in pts[:-1]]
                q.append(q[0])
            else:
                q = [P(p) for p in pts]
            sk.splines.append(q); out.append(("s", len(sk.splines) - 1))
    return out


def intersect_3d(sk, solid, plane, fix=True):
    """카티아 Intersect 3D Elements — 입체(또는 면 · 셸)와 스케치 평면이 만나는 선을 스케치 요소로(기본 고정). 돌려주는 것 [ref…]."""
    pl = as_plane(plane)
    o, z = pl.origin, pl.zDir
    edges = _section(solid, (o.x, o.y, o.z), (z.x, z.y, z.z))
    return _add_edges(sk, edges, pl, fix)


def _rev_axis(face):
    """회전면이면 (종류, 축 위 점, 축 방향, 구인가) — 아니면 None."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Cone, GeomAbs_Sphere, GeomAbs_Torus, GeomAbs_SurfaceOfRevolution
    s = BRepAdaptor_Surface(face.wrapped)
    t = s.GetType()
    if t == GeomAbs_Cylinder:
        ax, k = s.Cylinder().Axis(), "원통"
    elif t == GeomAbs_Cone:
        ax, k = s.Cone().Axis(), "원뿔"
    elif t == GeomAbs_Sphere:
        ax, k = s.Sphere().Position().Axis(), "구"
    elif t == GeomAbs_Torus:
        ax, k = s.Torus().Axis(), "원환"
    elif t == GeomAbs_SurfaceOfRevolution:
        ax, k = s.AxeOfRevolution(), "회전면"
    else:
        return None
    p, d = ax.Location(), ax.Direction()
    return k, (p.X(), p.Y(), p.Z()), (d.X(), d.Y(), d.Z()), k == "구"


def project_silhouette(sk, solid, plane, fix=True):
    """카티아 Project 3D Silhouette Edges — 축이 스케치 평면과 나란한 회전면(원통 · 원뿔 · 구 · 원환 · 회전체)의
    실루엣 모서리를 스케치 평면에 투영. 실루엣 = 축을 품고 시선(평면 법선)에 수직인 평면으로 자른 자오선.
    돌려주는 것 (ref 목록, 건너뛴 면 설명 목록)."""
    pl = as_plane(plane)
    n = (pl.zDir.x, pl.zDir.y, pl.zDir.z)
    edges, skipped = [], []
    for fi, face in enumerate(solid.Faces()):
        r = _rev_axis(face)
        if r is None:
            continue
        k, o, d, sphere = r
        if not sphere and abs(sum(a * b for a, b in zip(d, n))) > 1e-6:
            skipped.append(f"면 {fi}({k}): 축이 스케치 평면과 나란하지 않아 실루엣을 만들 수 없습니다")
            continue
        edges += _section(face, o, n)
    return _add_edges(sk, edges, pl, fix), skipped


Sketch.sketch_analysis = sketch_analysis
Sketch.ellipse = ellipse
Sketch.conic = conic
Sketch.intersect_3d = intersect_3d
Sketch.project_silhouette = project_silhouette
