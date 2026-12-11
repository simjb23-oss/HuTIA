# 휴티아 조립 넓히기(0.9) — 담당: 김호철. hutia_assembly 위에 얹는다(그 파일은 고치지 않음).
#   틈 점검   clearance(doc, built, min_gap)  → 짝마다 「겹침 · 맞닿음 · 틈 부족」 (상자로 먼저 거른 뒤 정확한 거리 · 겹친 부피)
#   분해 순서 disassembly(doc, built)          → 빼낼 수 있는 부품부터 하나씩: 방향 · 거리. 빼는 길에서 남은 부품과 부딪히면 그 방향은 못 씀
#   분해도    explode_seq(doc, built, seq)     → 분해 순서대로 그 방향으로 벌린 자리(dx, dy, dz) + trails(): 분해 선(원래 자리 → 벌린 자리)
#   움직임    stroke(...) 곧은 행정 · swing(...) 회전 각도 — 부딪히기 전까지 얼마나 움직일 수 있는지(0.01 mm · 0.05° 까지 좁힘)
#   배치는 바꾸지 않는다 — 결과는 모두 「더해서 쓰는 값」이다.
import math

import cadquery as cq
import numpy as np

import hutia_assembly as A

CONTACT = 0.02   # 이보다 가까우면 맞닿음(mm)
TOL_V = 1e-3     # 이보다 큰 겹친 부피(mm³)만 겹침


def _solids(doc, built, skip_hidden=True):
    return [None if (built[i][0] is None or (skip_hidden and p.get("hidden"))) else A._placed(doc, i, built)
            for i, p in enumerate(doc["parts"])]


def _bb(s):
    b = s.val().BoundingBox()
    return np.array([b.xmin, b.ymin, b.zmin]), np.array([b.xmax, b.ymax, b.zmax])


def _box_gap(a, b):
    d = np.maximum(0.0, np.maximum(a[0] - b[1], b[0] - a[1]))
    return float(np.linalg.norm(d))


def _common(a, b):
    try:
        return float(a.intersect(b).val().Volume())
    except Exception:
        return 0.0


def _dist(a, b):
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    d = BRepExtrema_DistShapeShape(a.val().wrapped, b.val().wrapped)
    d.Perform()
    return float(d.Value()) if d.IsDone() else float("inf")


# ───────── 틈 점검 ─────────
def clearance(doc, built, min_gap=0.5, skip_hidden=True):
    """[{a, b, kind: 겹침|맞닿음|틈 부족, gap, vol}] — 틈이 min_gap 보다 좁은 짝만(겹침 먼저, 그다음 틈 좁은 순)."""
    S = _solids(doc, built, skip_hidden)
    names = [p["name"] for p in doc["parts"]]
    B = {i: _bb(s) for i, s in enumerate(S) if s is not None}
    out = []
    live = sorted(B)
    for k, i in enumerate(live):
        for j in live[k + 1:]:
            if _box_gap(B[i], B[j]) >= min_gap:
                continue
            g = _dist(S[i], S[j])
            if g >= min_gap:
                continue
            v = _common(S[i], S[j]) if g <= CONTACT else 0.0
            kind = "겹침" if v > TOL_V else ("맞닿음" if g <= CONTACT else "틈 부족")
            out.append({"a": names[i], "b": names[j], "kind": kind, "gap": round(0.0 if v > TOL_V else g, 4), "vol": round(v, 3)})
    rank = {"겹침": 0, "틈 부족": 1, "맞닿음": 2}
    return sorted(out, key=lambda r: (rank[r["kind"]], r["gap"], -r["vol"]))


# ───────── 움직임 한계 ─────────
def _hits(moved, others, tol=TOL_V):
    """moved 가 others(이름, 입체, 상자) 중 겹치는 첫 부품 이름 — 없으면 None."""
    mb = _bb(moved)
    for name, s, b in others:
        if _box_gap(mb, b) > 0:
            continue
        if _common(moved, s) > tol:
            return name
    return None


def _others(doc, built, skip, S=None):
    S = S if S is not None else _solids(doc, built)
    return [(doc["parts"][i]["name"], s, _bb(s)) for i, s in enumerate(S) if s is not None and doc["parts"][i]["name"] not in skip]


def _limit(pose, n_lo, hi, step, fine, others):
    """pose(t) 입체를 t=0→hi 로 step 씩 움직이다 처음 부딪힌 칸을 fine 까지 좁힌다. (자유 거리, 부딪힌 부품)."""
    t, last = 0.0, 0.0
    while t < hi - 1e-12:
        t = min(hi, t + step)
        hit = _hits(pose(t), others)
        if hit:
            lo, up = last, t
            while up - lo > fine:
                mid = (lo + up) / 2
                if _hits(pose(mid), others):
                    up = mid
                else:
                    lo = mid
            return round(lo, 4), hit
        last = t
    return round(hi, 4), None


def stroke(doc, built, part, direction, travel, step=1.0, fine=0.01, ignore=()):
    """곧은 행정: part 를 direction 으로 travel 까지 밀며 처음 부딪히는 곳. {free, hit, dir}. hit=None 이면 travel 끝까지 자유."""
    S = _solids(doc, built)
    names = [p["name"] for p in doc["parts"]]
    s = S[names.index(part)]
    d = np.asarray(direction, float); d = d / np.linalg.norm(d)
    oth = _others(doc, built, {part, *ignore}, S)
    free, hit = _limit(lambda t: s.translate(tuple(d * t)), 0, float(travel), step, fine, oth)
    return {"part": part, "dir": d.round(6).tolist(), "free": free, "hit": hit}


def swing(doc, built, part, origin, axis, max_deg, step=2.0, fine=0.05, ignore=()):
    """회전 한계: part 를 origin · axis 둘레로 0→max_deg(음수면 반대) 돌리며 처음 부딪히는 각도. {free_deg, hit}."""
    S = _solids(doc, built)
    names = [p["name"] for p in doc["parts"]]
    s = S[names.index(part)]
    sg = 1.0 if max_deg >= 0 else -1.0
    o, ax = tuple(map(float, origin)), np.asarray(axis, float)
    e = tuple(o[k] + ax[k] for k in range(3))
    oth = _others(doc, built, {part, *ignore}, S)
    free, hit = _limit(lambda t: s.rotate(o, e, sg * t), 0, abs(float(max_deg)), step, fine, oth)
    return {"part": part, "free_deg": round(sg * free, 3), "hit": hit}


# ───────── 분해 순서 · 분해도 ─────────
_AXES = [(0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0)]


def _dirs(doc, i, built, s):
    """빼 볼 방향: 그 부품의 주축(원통 축) ± 를 먼저, 그다음 X · Y · Z ±."""
    out = []
    try:
        pt, ax = A._axis(s)
        v = np.array([ax.x, ax.y, ax.z] if hasattr(ax, "x") else ax, float)
        if np.linalg.norm(v) > 1e-9:
            v = v / np.linalg.norm(v)
            out += [tuple(v), tuple(-v)]
    except Exception:
        pass
    for a in _AXES:
        if all(np.linalg.norm(np.array(a) - np.array(o)) > 1e-6 for o in out):
            out.append(a)
    return out


def _depth(doc):
    parent = {}
    for m in doc.get("mates", []):
        if m["type"] != "fix" and m.get("base") and m["move"] not in parent:
            parent[m["move"]] = m["base"]

    def d(n, k=0):
        while n in parent and k < 50:
            n = parent[n]; k += 1
        return k
    return d


def disassembly(doc, built, margin=2.0, samples=6, skip_hidden=True):
    """빼낼 수 있는 부품부터 차례로 뺀다. 거리 = 남은 부품들 상자 밖으로 완전히 나갈 만큼 + margin.
    빼는 길은 samples 칸으로 나눠 그 자리마다 남은 부품과 겹침을 잰다(칸 사이 얇은 벽은 칸 수로 조절).
    돌려줌 {"order": [{part, dir, dist}], "stuck": [이름], "fixed": [이름]} — order 는 빼는 순서(조립은 거꾸로)."""
    S = _solids(doc, built, skip_hidden)
    names = [p["name"] for p in doc["parts"]]
    fixed = [m["move"] for m in doc.get("mates", []) if m["type"] == "fix"]
    left = [i for i, s in enumerate(S) if s is not None]
    depth = _depth(doc)
    order = []
    while True:
        movable = [i for i in left if names[i] not in fixed]
        if not movable:
            break
        movable.sort(key=lambda i: (-depth(names[i]), i))   # 구속 나무 끝(자식)부터
        done = None
        for i in movable:
            s = S[i]
            rest = [(names[j], S[j], _bb(S[j])) for j in left if j != i]
            if not rest:
                done = (i, (0, 0, 1), 0.0); break
            lo = np.min([r[2][0] for r in rest], axis=0); hi = np.max([r[2][1] for r in rest], axis=0)
            mb = _bb(s)
            for d in _dirs(doc, i, built, s):
                dv = np.array(d, float)
                # 이 방향으로 남은 부품 상자 묶음 밖으로 나갈 거리
                need = max(((hi[k] - mb[0][k]) if dv[k] > 1e-9 else (mb[1][k] - lo[k]) if dv[k] < -1e-9 else 0.0) / abs(dv[k])
                           if abs(dv[k]) > 1e-9 else 0.0 for k in range(3))
                dist = max(need, 0.0) + margin
                n = max(2, int(samples))
                if all(_hits(s.translate(tuple(dv * dist * k / n)), rest) is None for k in range(1, n + 1)):
                    done = (i, tuple(float(round(x, 6)) + 0.0 for x in dv), float(round(dist, 3))); break
            if done:
                break
        if not done:
            break
        i, d, dist = done
        order.append({"part": names[i], "dir": list(d), "dist": dist})
        left.remove(i)
    stuck = [names[i] for i in left if names[i] not in fixed]
    return {"order": order, "stuck": stuck, "fixed": [names[i] for i in left if names[i] in fixed]}


def explode_seq(doc, built, seq=None, gap=5.0, tries=40):
    """분해 순서대로 벌린 자리 {이름: (dx, dy, dz)}. 나중에 빠지는 부품부터 자리를 잡고, 먼저 빠지는 부품은
    그 방향으로 이미 벌린 부품들과 gap 이상 떨어질 때까지 더 민다(벌린 그림에서 서로 겹치지 않게).
    seq 가 없으면 disassembly() 를 부른다. 못 빼는 부품 · 고정 부품은 (0, 0, 0)."""
    seq = seq or disassembly(doc, built)
    S = _solids(doc, built)
    names = [p["name"] for p in doc["parts"]]
    out = {p["name"]: (0.0, 0.0, 0.0) for p in doc["parts"]}
    moved = {n for n in (r["part"] for r in seq["order"])}
    placed = [(n, S[i], _bb(S[i])) for i, n in enumerate(names) if S[i] is not None and n not in moved]
    for r in reversed(seq["order"]):
        i = names.index(r["part"]); d = np.array(r["dir"], float)
        t = r["dist"] + gap
        for _ in range(tries):
            s = S[i].translate(tuple(d * t))
            bb = _bb(s)
            if all(_box_gap(bb, b) >= gap or (_box_gap(bb, b) > 0 and _dist(s, o) >= gap) for _, o, b in placed):
                break
            t += gap
        out[r["part"]] = tuple(float(x) * t for x in d)
        placed.append((r["part"], s, bb))
    return out


def trails(doc, built, offs):
    """분해 선: [(이름, 원래 가운데, 벌린 가운데)] — 움직인 부품만."""
    S = _solids(doc, built)
    out = []
    for i, p in enumerate(doc["parts"]):
        o = offs.get(p["name"])
        if S[i] is None or not o or max(abs(x) for x in o) < 1e-9:
            continue
        c = S[i].val().BoundingBox().center
        a = (c.x, c.y, c.z)
        out.append((p["name"], a, tuple(a[k] + o[k] for k in range(3))))
    return out


def exploded_solids(doc, built, offs):
    """벌린 자리의 입체들 [(이름, 입체)] — 그림 · 분해도 STEP 용."""
    S = _solids(doc, built)
    return [(p["name"], S[i].translate(tuple(offs.get(p["name"], (0, 0, 0))))) for i, p in enumerate(doc["parts"]) if S[i] is not None]
