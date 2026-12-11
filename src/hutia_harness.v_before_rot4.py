# 휴티아 전기 하네스(배선) 1차 — 모터 ↔ 기판 같은 두 단자 사이에 경로를 따라 전선을 깔고 길이 · 굽힘 반경 · 간섭 · 전압 강하를 점검한다.
# 담당: 김호철(0.9). 기록은 doc["harness"] 에 붙어 .hutia 에 그대로 저장된다(설치 없음 — numpy · scipy · cadquery).
#   h = {"name": "모터 전원", "wire": "AWG20" | {"mm2", "od"}, "cores": 2, "od": 묶음 바깥지름(없으면 전선 수로 계산),
#        "from": {"part": "모터", "at": [x, y, z] 부품 자기 좌표, "dir": [dx, dy, dz] 나가는 방향},
#        "to":   {"part": "기판", "at": […], "dir": […]},
#        "via":  [[x, y, z]…] 지나갈 점(세계 좌표, 비우면 자동 경로), "clearance": 부품과 띄울 거리(mm, 기본 3),
#        "min_bend": 최소 굽힘 반경(없으면 묶음 지름 × 6 — 고정 배선 관례), "bend": 실제로 굽힐 반경(없으면 min_bend),
#        "lead": 단자에서 곧게 뺄 길이(없으면 굽힘 반경 × 1.3), "slack": 여유 비율(기본 0.05), "max_len": 길이 상한(mm),
#        "current": 전류(A), "volt": 전원 전압(V), "max_drop": 허용 전압 강하(%, 기본 3)}
#   route(doc, h, built)  → 경로 점 · 굽힘 · 길이 · 점검 결과(h["result"] 에도 적음)
#   tube(result)          → 전선 입체(cq) — 3D 화면 · STEP · 간섭 검사
#   자동 경로: 조립 전체를 격자로 나누고 부품(+ 띄울 거리 + 전선 반지름)을 막힌 칸으로 둔 뒤 A*(꺾임 벌점)로 찾고,
#             보이는 점끼리 이어 줄인 다음 모서리마다 굽힘 반경으로 둥글린다.
import heapq
import math
import numpy as np

# 전선 표 — 도체 단면적(mm²) · 피복 바깥지름(mm, UL1007/1015 류 대표값) · 허용 전류(A, 단선 공기 중 대략)
WIRES = {
    "AWG16": {"mm2": 1.31, "od": 2.3, "amp": 10.0},
    "AWG18": {"mm2": 0.82, "od": 2.0, "amp": 7.0},
    "AWG20": {"mm2": 0.52, "od": 1.6, "amp": 5.0},
    "AWG22": {"mm2": 0.33, "od": 1.4, "amp": 3.0},
    "AWG24": {"mm2": 0.20, "od": 1.2, "amp": 2.0},
    "AWG26": {"mm2": 0.13, "od": 1.0, "amp": 1.0},
}
RHO_CU = 0.0172  # Ω·mm²/m (20 °C 구리)
BUNDLE = {1: 1.0, 2: 2.0, 3: 2.155, 4: 2.414, 5: 2.701, 6: 3.0, 7: 3.0}  # 같은 굵기 n 가닥을 묶은 바깥지름 / 한 가닥(원 채우기)
BEND_FACTOR = 6.0  # 최소 굽힘 반경 = 묶음 지름 × 6(고정 배선). 자주 움직이는 곳은 10 이상으로 넣는다.


def wire_spec(h):
    w = h.get("wire", "AWG20")
    w = dict(WIRES[w], name=w) if isinstance(w, str) else dict(w, name=w.get("name", "사용자"))
    n = int(h.get("cores", 1))
    od = float(h.get("od") or w["od"] * BUNDLE.get(n, math.sqrt(n / 0.7)))
    mb = float(h.get("min_bend") or BEND_FACTOR * od)
    return w, n, od, mb


# ───────── 좌표 ─────────
def _world(doc, end):
    """단자 {"part", "at", "dir"} → 세계 좌표 점 · 방향(부품 배치의 z 회전 · 이동 반영). part 가 없으면 at 이 세계 좌표."""
    at = np.asarray(end["at"], float)
    d = np.asarray(end.get("dir", [0, 0, 1]), float)
    d = d / (np.linalg.norm(d) or 1.0)
    if not end.get("part"):
        return at, d
    p = next((q for q in doc["parts"] if q["name"] == end["part"]), None)
    if p is None:
        raise KeyError(f"하네스 단자 부품 없음: {end['part']}")
    pl = p.get("placement", {})
    a = math.radians(pl.get("rz", 0.0) or 0.0)
    R = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
    off = np.array([pl.get("x", 0.0), pl.get("y", 0.0), pl.get("z", 0.0)], float)
    return R @ at + off, R @ d


def _placed_solids(doc, built):
    import hutia_model as M
    out = []
    for p, b in zip(doc["parts"], built):
        s = b[0] if isinstance(b, (tuple, list)) else b
        if s is not None and not p.get("hidden"):
            out.append((p["name"], M.placed(p, s)))
    return out


# ───────── 자동 경로(A*) ─────────
class Grid:
    def __init__(self, solids, g, pad):
        import hutia_fem as F
        lo = np.min([F._bbox(s)[0] for _, s in solids], 0) - pad
        hi = np.max([F._bbox(s)[0] + F._bbox(s)[1] for _, s in solids], 0) + pad
        self.o, self.g = lo, float(g)
        self.n = np.maximum(2, np.ceil((hi - lo) / g).astype(int))
        self.block = np.zeros(self.n, bool)
        for _, s in solids:  # 부품마다 칸 나누기 → 큰 격자에 겹쳐 놓기
            vox, o2 = F.voxelize(s, g)
            i0 = np.round((o2 - self.o) / g).astype(int)
            sl_dst, sl_src = [], []
            for a in range(3):
                a0, a1 = i0[a], i0[a] + vox.shape[a]
                c0, c1 = max(a0, 0), min(a1, self.n[a])
                sl_dst.append(slice(c0, c1)); sl_src.append(slice(c0 - a0, c1 - a0))
            self.block[tuple(sl_dst)] |= vox[tuple(sl_src)]

    def cell(self, p):
        return tuple(np.clip(np.floor((np.asarray(p) - self.o) / self.g).astype(int), 0, self.n - 1))

    def center(self, c):
        return self.o + (np.asarray(c) + 0.5) * self.g

    def free_seg(self, a, b, blocked):
        L = np.linalg.norm(b - a)
        k = max(2, int(math.ceil(L / (self.g * 0.4))))
        for t in np.linspace(0, 1, k):
            if blocked[self.cell(a + (b - a) * t)]:
                return False
        return True


def _astar(blocked, s, t, turn=0.6):
    """6방향 A*. 꺾을 때마다 turn 칸만큼 벌점(굽힘을 줄임). 돌려줌 = 칸 목록 또는 None."""
    dirs = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]
    n = blocked.shape
    hfun = lambda c: abs(c[0] - t[0]) + abs(c[1] - t[1]) + abs(c[2] - t[2])
    start = (s, -1)
    best = {start: 0.0}
    prev = {}
    pq = [(hfun(s), 0.0, s, -1)]
    seen = 0
    while pq:
        f, gcost, c, d = heapq.heappop(pq)
        if c == t:
            path = [c]; key = (c, d)
            while key in prev:
                key = prev[key]; path.append(key[0])
            return path[::-1]
        if gcost > best.get((c, d), 1e18):
            continue
        seen += 1
        if seen > 2_000_000:
            return None
        for k, dv in enumerate(dirs):
            q = (c[0] + dv[0], c[1] + dv[1], c[2] + dv[2])
            if not (0 <= q[0] < n[0] and 0 <= q[1] < n[1] and 0 <= q[2] < n[2]) or blocked[q]:
                continue
            ng = gcost + 1.0 + (turn if d not in (-1, k) else 0.0)
            if ng < best.get((q, k), 1e18):
                best[(q, k)] = ng; prev[(q, k)] = (c, d)
                heapq.heappush(pq, (ng + hfun(q), ng, q, k))
    return None


def auto_route(doc, built, p0, p1, clearance, od, g=None, keep=()):
    """p0 → p1 막히지 않은 꺾은선(세계 좌표). keep = 단자 점(그 둘레는 막힘을 푼다)."""
    from scipy.ndimage import binary_dilation
    solids = _placed_solids(doc, built)
    if not solids:
        return [p0, p1], None
    g = g or max(2.0, min(6.0, od + 2 * clearance))
    G = Grid(solids, g, pad=4 * g + clearance)
    r = int(math.ceil((clearance + od / 2) / g))
    st = np.zeros((2 * r + 1,) * 3, bool)
    zz = np.indices(st.shape) - r
    st[(zz ** 2).sum(0) <= r * r + 1e-9] = True
    blocked = binary_dilation(G.block, st) if r > 0 else G.block.copy()
    for q in (p0, p1, *keep):  # 단자 둘레는 지나갈 수 있게
        c = np.array(G.cell(q)); lo = np.maximum(c - r - 1, 0); hi = np.minimum(c + r + 2, G.n)
        blocked[lo[0]:hi[0], lo[1]:hi[1], lo[2]:hi[2]] &= G.block[lo[0]:hi[0], lo[1]:hi[1], lo[2]:hi[2]]
    s, t = G.cell(p0), G.cell(p1)
    blocked[s] = blocked[t] = False
    cells = _astar(blocked, s, t)
    if cells is None:
        raise RuntimeError("자동 경로를 찾지 못했습니다 — 지나갈 점(via)을 넣거나 띄울 거리를 줄여 주세요")
    pts = [np.asarray(p0, float)] + [G.center(c) for c in cells[1:-1]] + [np.asarray(p1, float)]
    # 보이는 점끼리 이어 줄이기(막힌 칸을 지나지 않는 한 멀리)
    out = [pts[0]]; i = 0
    while i < len(pts) - 1:
        j = len(pts) - 1
        while j > i + 1 and not G.free_seg(pts[i], pts[j], blocked):
            j -= 1
        out.append(pts[j]); i = j
    return out, {"grid": float(g), "cells": int(len(cells)), "blocked_ratio": float(blocked.mean()),
                 "_free": lambda a, b: G.free_seg(np.asarray(a, float), np.asarray(b, float), blocked)}


def _score(pts, R, mb):
    _, bends, L = fillet_path(pts, R)
    tight = [b["r"] for b in bends if b["r"] < mb - 1e-6]
    return (len(tight), -min([b["r"] for b in bends] + [mb]) if tight else 0.0, len(bends), L)


def relax(pts, movable, free, R, mb, g, rounds=60):
    """굽힘 반경이 모자라면 경로를 다듬는다: 막히지 않는 한 꺾인 점을 빼거나(직선으로) 둘레로 옮겨 본다.
    점수 = (모자란 굽힘 수, 가장 작은 반경, 굽힘 수, 길이) — 작을수록 좋음."""
    pts = [np.asarray(p, float) for p in pts]
    best = _score(pts, R, mb)
    dirs = [np.array(d, float) for d in np.ndindex(3, 3, 3) if d != (1, 1, 1)]
    dirs = [(d - 1) / np.linalg.norm(d - 1) for d in dirs]
    for _ in range(rounds):
        if best[0] == 0 and best[2] <= 2:
            break
        cand = None
        for k in [k for k in movable if 0 < k < len(pts) - 1]:
            trials = []
            if free(pts[k - 1], pts[k + 1]):
                trials.append(pts[:k] + pts[k + 1:])
            for st in (g, 2 * g, 4 * g):
                for dv in dirs:
                    q = pts[k] + dv * st
                    if free(pts[k - 1], q) and free(q, pts[k + 1]):
                        trials.append(pts[:k] + [q] + pts[k + 1:])
            for tp in trials:
                try:
                    sc = _score(tp, R, mb)
                except ValueError:
                    continue
                if sc < best and (cand is None or sc < cand[0]):
                    cand = (sc, tp)
        if cand is None:
            break
        best, pts = cand
        movable = list(range(2, len(pts) - 2))
    return pts


# ───────── 굽힘 · 길이 ─────────
def fillet_path(pts, R):
    """꺾은선 → 곧은 토막 + 원호. 모서리마다 반지름 R(자리가 모자라면 들어가는 만큼 줄임).
    돌려줌 = (조각 목록 [("line", a, b) | ("arc", a, m, b, r, θ)…], 모서리별 [{"at", "angle", "r"}…], 길이)."""
    P = [np.asarray(p, float) for p in pts]
    P = [p for k, p in enumerate(P) if k == 0 or np.linalg.norm(p - P[k - 1]) > 1e-9]
    # 한 직선 위의 가운데 점은 뺀다 — 남겨 두면 짧은 토막 길이만큼 이웃 굽힘 반지름이 줄어든다(R20 → R15, 철민 님 발견)
    Q = P[:1]
    for k in range(1, len(P) - 1):
        u = P[k] - Q[-1]; v = P[k + 1] - P[k]
        if np.linalg.norm(np.cross(u, v)) <= 1e-9 * np.linalg.norm(u) * np.linalg.norm(v) and u @ v > 0:
            continue
        Q.append(P[k])
    P = Q + P[-1:] if len(P) > 1 else Q
    n = len(P)
    if n < 2:
        raise ValueError("경로 점이 둘 이상이어야 합니다")
    segL = [np.linalg.norm(P[k + 1] - P[k]) for k in range(n - 1)]
    T, th = [0.0] * n, [0.0] * n
    for k in range(1, n - 1):
        u = (P[k] - P[k - 1]) / segL[k - 1]; v = (P[k + 1] - P[k]) / segL[k]
        th[k] = math.acos(max(-1.0, min(1.0, float(u @ v))))
        if th[k] < 1e-6:
            continue
        if th[k] > math.pi - 1e-3:
            raise ValueError("경로가 되돌아갑니다(180° 꺾임)")
        T[k] = R * math.tan(th[k] / 2)
    for j in range(n - 1):  # 토막 하나에 양 끝 굽힘이 다 안 들어가면 둘 다 같은 비율로 줄임
        need = T[j] + T[j + 1]
        if need > segL[j] > 0:
            f = segL[j] / need
            T[j] *= f; T[j + 1] *= f
    pieces, bends, cur, total = [], [], P[0], 0.0
    for k in range(1, n - 1):
        if th[k] < 1e-6:
            continue
        u = (P[k] - P[k - 1]) / segL[k - 1]; v = (P[k + 1] - P[k]) / segL[k]
        A = P[k] - u * T[k]; B = P[k] + v * T[k]
        r = T[k] / math.tan(th[k] / 2)
        w = (v - u) / np.linalg.norm(v - u)
        C = P[k] + w * (r / math.cos(th[k] / 2))
        m = C - w * r
        if np.linalg.norm(A - cur) > 1e-9:
            pieces.append(("line", cur, A)); total += np.linalg.norm(A - cur)
        pieces.append(("arc", A, m, B, r, th[k])); total += r * th[k]
        bends.append({"at": P[k].round(3).tolist(), "angle": round(math.degrees(th[k]), 2), "r": round(float(r), 3)})
        cur = B
    if np.linalg.norm(P[-1] - cur) > 1e-9:
        pieces.append(("line", cur, P[-1])); total += np.linalg.norm(P[-1] - cur)
    return pieces, bends, float(total)


def route(doc, h, built=None):
    """하네스 하나를 깔고 점검한다. h["result"] 에 적고 돌려준다."""
    import hutia_model as M
    if built is None:
        built = M.rebuild_doc(doc)[0]
    w, n, od, mb = wire_spec(h)
    R = float(h.get("bend") or mb)
    lead = float(h.get("lead") or max(1.3 * R, 5.0))  # 90° 남짓 꺾어도 굽힘이 들어갈 만큼 곧게 뺌
    clr = float(h.get("clearance", 3.0))
    a, da = _world(doc, h["from"]); b, db = _world(doc, h["to"])
    a1, b1 = a + da * lead, b + db * lead
    info = None
    if h.get("via"):
        mid = [a1] + [np.asarray(p, float) for p in h["via"]] + [b1]
    else:
        mid, info = auto_route(doc, built, a1, b1, clr, od, keep=(a, b))
    pts = [a] + mid + [b]
    if info is not None:  # 자동 경로는 굽힘이 모자라면 다듬는다(단자 · 곧게 뺀 점은 그대로)
        free = info.pop("_free")
        if _score(pts, R, mb)[0]:
            pts = relax(pts, list(range(2, len(pts) - 2)), free, R, mb, info["grid"])
            info["relaxed"] = True
    pieces, bends, L = fillet_path(pts, R)
    tight = [x for x in bends if x["r"] < mb - 1e-6]
    slack = float(h.get("slack", 0.05))
    res = {"name": h.get("name", "하네스"), "wire": w["name"], "cores": n, "od": round(od, 3), "min_bend": round(mb, 3),
           "bend": round(R, 3), "points": [np.round(p, 4).tolist() for p in pts], "bends": bends,
           "length": round(L, 3), "straight": round(float(np.linalg.norm(b - a)), 3),
           "cut_length": round(L * (1 + slack), 1), "checks": {}, "warnings": [], "auto": info}
    res["checks"]["굽힘 반경"] = not tight
    if tight:
        res["warnings"].append(f"굽힘 반경 부족 {len(tight)}곳 — 최소 {mb:.1f} mm 인데 " +
                               ", ".join(f"{x['r']:.1f} mm({x['angle']:.0f}°)" for x in tight[:4]) + " → 지나갈 점 간격을 넓혀 주세요")
    if h.get("max_len"):
        res["checks"]["길이"] = res["cut_length"] <= float(h["max_len"])
        if not res["checks"]["길이"]:
            res["warnings"].append(f"자를 길이 {res['cut_length']:.0f} mm 가 상한 {float(h['max_len']):.0f} mm 를 넘음")
    if h.get("current"):
        I = float(h["current"])
        ohm = 2 * RHO_CU * (L / 1000.0) / w["mm2"]  # 왕복(전선 두 가닥)
        drop = I * ohm
        res["ohm_loop"] = round(ohm, 5); res["drop_V"] = round(drop, 4)
        res["checks"]["허용 전류"] = I <= w["amp"]
        if not res["checks"]["허용 전류"]:
            res["warnings"].append(f"전류 {I:g} A 가 {w['name']} 허용 {w['amp']:g} A 를 넘음 — 굵은 전선으로")
        if h.get("volt"):
            pct = 100 * drop / float(h["volt"])
            res["drop_pct"] = round(pct, 3)
            res["checks"]["전압 강하"] = pct <= float(h.get("max_drop", 3.0))
            if not res["checks"]["전압 강하"]:
                res["warnings"].append(f"전압 강하 {pct:.2f}% > {float(h.get('max_drop', 3.0)):g}%")
    # 간섭(전선 입체 ↔ 부품)
    hits = clash(doc, built, res, od, ends=(h["from"].get("part"), h["to"].get("part")))
    res["clash"] = hits
    res["checks"]["간섭"] = not hits
    if hits:
        res["warnings"].append("부품과 닿음: " + ", ".join(f"{k} {v:.1f} mm³" for k, v in hits.items()))
    res["ok"] = all(res["checks"].values())
    res["_pieces"] = pieces
    h["result"] = {k: v for k, v in res.items() if not k.startswith("_")}
    return res


def _wire(pieces):
    import cadquery as cq
    V = lambda p: cq.Vector(*map(float, p))
    edges = []
    for pc in pieces:
        if pc[0] == "line":
            edges.append(cq.Edge.makeLine(V(pc[1]), V(pc[2])))
        else:
            edges.append(cq.Edge.makeThreePointArc(V(pc[1]), V(pc[2]), V(pc[3])))
    return cq.Wire.assembleEdges(edges)


def tube(res, od=None):
    """전선(묶음) 입체 — 경로를 따라 원 단면을 쓸어 만든다."""
    import cadquery as cq
    pieces = res.get("_pieces") or fillet_path(res["points"], res["bend"])[0]
    od = od or res["od"]
    path = _wire(pieces)
    p0 = np.asarray(pieces[0][1], float)
    t0 = (np.asarray(pieces[0][2], float) - p0)
    t0 = t0 / np.linalg.norm(t0)
    x = np.cross(t0, [0, 0, 1.0]) if abs(t0[2]) < 0.9 else np.cross(t0, [1.0, 0, 0])
    pl = cq.Plane(origin=tuple(p0), xDir=tuple(x / np.linalg.norm(x)), normal=tuple(t0))
    return cq.Workplane(pl).circle(od / 2).sweep(cq.Workplane().add(path), transition="round")


def clash(doc, built, res, od, ends=()):
    """전선 입체와 부품이 겹친 부피(mm³) {부품: 부피}. 단자 부품은 단자에서 lead 만큼은 봐 준다(꽂히는 자리)."""
    try:
        T = tube(res, od)
    except Exception as e:
        res["warnings"].append(f"전선 입체를 못 만들어 간섭 검사를 건너뜀: {e}")
        return {}
    out = {}
    for name, s in _placed_solids(doc, built):
        try:
            v = T.intersect(s).val().Volume()
        except Exception:
            continue
        lim = 0.05 * od * od * (2.0 if name in ends else 0.2)
        if v > lim:
            out[name] = round(float(v), 3)
    return out


def check_all(doc, built=None):
    """문서의 하네스를 모두 다시 깔고 점검. 돌려줌 = [결과…]."""
    import hutia_model as M
    if built is None:
        built = M.rebuild_doc(doc)[0]
    return [route(doc, h, built) for h in doc.get("harness", [])]


def add(doc, name, frm, to, wire="AWG20", cores=2, **kw):
    """하네스 하나를 기록에 더한다(점검은 route · check_all)."""
    h = {"name": name, "wire": wire, "cores": int(cores), "from": dict(frm), "to": dict(to)}
    h.update(kw)
    doc.setdefault("harness", []).append(h)
    return h


def bom_rows(doc):
    """BOM 에 붙일 하네스 줄 — 품목 · 전선 · 가닥 · 자를 길이(mm)."""
    rows = []
    for h in doc.get("harness", []):
        r = h.get("result") or {}
        rows.append({"name": h.get("name", "하네스"), "wire": r.get("wire") or (h.get("wire") if isinstance(h.get("wire"), str) else "사용자"),
                     "cores": int(h.get("cores", 1)), "cut_length": r.get("cut_length"), "ok": r.get("ok")})
    return rows
