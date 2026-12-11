# 휴티아 조립 넓히기(0.9) — 담당: 김호철. hutia_assembly 위에 얹는다(그 파일은 고치지 않음).
#   틈 점검   clearance(doc, built, min_gap)  → 짝마다 「겹침 · 맞닿음 · 틈 부족」 (상자 → 삼각망 점 거리로 거른 뒤, 가까운 짝만 맞닿는 둘레 면끼리 정확한 거리 · 겹친 부피)
#             pair_gap(a, b, min_gap)        → 짝 하나: 거른 짝은 「간섭 없음(삼각망 기준)」 · method 삼각망|정밀 (2026-12-10, 몸체 짝 110초 → 빠른 길)
#   분해 순서 disassembly(doc, built)          → 빼낼 수 있는 부품부터 하나씩: 방향 · 거리. 빼는 길에서 남은 부품과 부딪히면 그 방향은 못 씀
#   분해도    explode_seq(doc, built, seq)     → 분해 순서대로 그 방향으로 벌린 자리(dx, dy, dz) + trails(): 분해 선(원래 자리 → 벌린 자리)
#   움직임    stroke(...) 곧은 행정 · swing(...) 회전 각도 — 부딪히기 전까지 얼마나 움직일 수 있는지(0.01 mm · 0.05° 까지 좁힘)
#   배치는 바꾸지 않는다 — 결과는 모두 「더해서 쓰는 값」이다.
import math

import cadquery as cq
import json
import os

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


_PAIR_MEM = {}


def _wbox(doc, built, i):
    import hutia_asm_perf as PF
    lo, hi = PF.world_box(doc["parts"][i], built[i][0])
    return np.array(lo), np.array(hi)


def _pkey(doc, built, i):
    p = doc["parts"][i]
    return (p["name"], id(built[i][0].val()), tuple(sorted((k, round(float(v), 9)) for k, v in p["placement"].items() if isinstance(v, (int, float)))))


# 짝 결과 디스크 캐시(6차): 두 부품이 STEP 캐시(.bbrep)에서 온 모양이면 「모양 A · 모양 B · A 에서 본 B 의 자리 · 최소 틈」이
# 같을 때 결과가 같다 → .hutia_cache/clear_pairs.json 에 쌓아 두고 다시 열어도 바로 쓴다(H410 166짝 처음 520초).
_DISK = {}


def _geom_id(raw):
    import hutia_model as M
    c = M._STEP_SRC.get(raw.val()) if hasattr(M, "_STEP_SRC") else None
    return c


def _disk_key(doc, built, i, j, min_gap):
    import hutia_model as M
    ca, cb = _geom_id(built[i][0]), _geom_id(built[j][0])
    if not ca or not cb:
        return None
    pa, pb = doc["parts"][i]["placement"], doc["parts"][j]["placement"]
    Ra, Rb = np.array(M.rot_matrix(pa)), np.array(M.rot_matrix(pb))
    ta, tb = np.array([pa["x"], pa["y"], pa["z"]], float), np.array([pb["x"], pb["y"], pb["z"]], float)
    R = Ra.T @ Rb; t = Ra.T @ (tb - ta)
    rel = ",".join(f"{v:.5f}" for v in list(R.ravel()) + list(t))
    rel = rel.replace("-0.00000", "0.00000")
    return (os.path.dirname(ca), f"{os.path.basename(ca)}|{os.path.basename(cb)}|{rel}|{float(min_gap):g}")


def _disk_file(cdir):
    return os.path.join(cdir, "clear_pairs.json")


def _disk_load(cdir):
    d = _DISK.get(cdir)
    if d is None:
        try:
            d = json.load(open(_disk_file(cdir), encoding="utf-8"))
        except Exception:
            d = {}
        _DISK[cdir] = d
    return d


def _disk_get(dk):
    r = _disk_load(dk[0]).get(dk[1])
    return dict(r) if r else None


def _disk_put(dk, r):
    d = _disk_load(dk[0]); d[dk[1]] = r
    try:
        tmp = _disk_file(dk[0]) + ".tmp"
        json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
        os.replace(tmp, _disk_file(dk[0]))
    except Exception:
        pass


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
MESH_TOL = 0.02   # 삼각망 선 편차(mm)
MESH_STEP = 2.0   # 삼각형 위 점 간격(mm) — 거르는 거리 = min_gap + 2·(편차+간격)
NO_HIT = "간섭 없음(삼각망 기준)"


def _box_near(a, b, m):
    """두 상자가 겹치는 둘레(+m) — 없으면 None."""
    lo, hi = np.maximum(a[0], b[0]) - m, np.minimum(a[1], b[1]) + m
    return None if np.any(lo > hi) else (lo, hi)


_FBOX = {}


def _faces_in(s, box):
    """box 와 닿는 면들. 면 상자는 입체마다 한 번만(빠른 Bnd_Box — cq BoundingBox 는 면 1,700개에 13초)."""
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    hit = _FBOX.get(id(s))
    if hit is None or hit[0] is not s:
        fs = s.val().Faces(); lo, hi = [], []
        for f in fs:
            b = Bnd_Box(); BRepBndLib.Add_s(f.wrapped, b, True)
            x0, y0, z0, x1, y1, z1 = b.Get(); lo.append((x0, y0, z0)); hi.append((x1, y1, z1))
        if len(_FBOX) > 200:
            _FBOX.clear()
        hit = _FBOX[id(s)] = (s, fs, np.array(lo).reshape(-1, 3), np.array(hi).reshape(-1, 3))
    _, fs, lo, hi = hit
    ok = np.all((lo <= box[1]) & (hi >= box[0]), axis=1)
    return [f for f, k in zip(fs, ok) if k]


_PTS = {}


def _face_pts(f, step=MESH_STEP, tol=MESH_TOL):
    """면 하나의 삼각망 위 점(step 간격) — 같은 면은 한 번만 만든다(몸체는 여러 짝에 나온다)."""
    key = (f.hashCode() if hasattr(f, "hashCode") else hash(f), step, tol)
    q = _PTS.get(key)
    if q is not None:
        return q
    q = np.zeros((0, 3))
    try:
        v, t = f.tessellate(tol, 0.2)
    except Exception:
        t = None
    if t:
        V = np.array([v_.toTuple() for v_ in v]); T = V[np.array(t)]
        L = np.max(np.linalg.norm(T - np.roll(T, 1, axis=1), axis=2), axis=1)
        N = np.maximum(1, np.ceil(L / step)).astype(int)
        Q = []
        for n in np.unique(N):
            ij = np.array([(i, j) for i in range(n + 1) for j in range(n + 1 - i)], float) / n
            w = np.c_[1 - ij.sum(1), ij]
            Q.append(np.einsum("kw,twc->tkc", w, T[N == n]).reshape(-1, 3))
        q = np.unique(np.round(np.vstack(Q), 4), axis=0)
    if len(_PTS) > 20000:
        _PTS.clear()
    _PTS[key] = q
    return q


def _pts(faces, box, step=MESH_STEP, tol=MESH_TOL):
    """면들의 삼각망 위에 step 간격으로 뿌린 점 중 box 안의 것 → (점, 면 번호)."""
    P, F = [], []
    for k, f in enumerate(faces):
        q = _face_pts(f, step, tol)
        q = q[np.all((q >= box[0]) & (q <= box[1]), axis=1)]
        P.append(q); F.append(np.full(len(q), k))
    if not P:
        return np.zeros((0, 3)), np.zeros(0, int)
    return np.vstack(P), np.concatenate(F)


def _compound(faces):
    return cq.Workplane().add(cq.Compound.makeCompound(faces))


_CLS_W = __import__("weakref").WeakKeyDictionary()


def _box_in(a, b):
    return bool(np.all(np.asarray(a[0]) >= np.asarray(b[0]) - 1.0) and np.all(np.asarray(a[1]) <= np.asarray(b[1]) + 1.0))   # 돌린 부품 상자는 조금 넉넉해서 1 mm 여유


def _inside(a, b, ba, bb):
    """상자가 겹치는데 면이 안 닿는 짝: 한 부품이 다른 부품 안에 통째로 들었는지(꼭짓점 하나를 안/밖 판정) → 겹친 부피, 아니면 0."""
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.TopAbs import TopAbs_IN
    if _box_gap(ba, bb) > 0:
        return 0.0
    for p, q, bp, bq in ((a, b, ba, bb), (b, a, bb, ba)):
        if not _box_in(bp, bq):   # 7차: 상자가 다른 상자 안에 들지 않으면 통째로 들 수 없다(판정기 만들기가 큰 부품은 0.3초)
            continue
        try:
            v = p.val().Vertices()[0]
            qv = q.val()
            try:
                c = _CLS_W.get(qv)
            except TypeError:
                c = None
            if c is None:   # 7차: 판정기는 입체마다 한 번(큰 몸체는 만들 때 0.25초 — 나사 짝마다 다시 만들었다)
                c = BRepClass3d_SolidClassifier(qv.wrapped)
                try:
                    _CLS_W[qv] = c
                except TypeError:
                    pass
            c.Perform(v.toPnt() if hasattr(v, "toPnt") else __import__("OCP.gp", fromlist=["gp_Pnt"]).gp_Pnt(v.X, v.Y, v.Z), 1e-6)
            if c.State() == TopAbs_IN:
                return _common(a, b)
        except Exception:
            pass
    return 0.0


def pair_gap(a, b, min_gap=0.5, ba=None, bb=None):
    """짝 하나의 틈. {"gap", "vol", "method": 상자|삼각망|정밀, "kind": 겹침|맞닿음|틈 부족|간섭 없음(삼각망 기준)|틈 충분, "faces": [가까운 면 짝, 정밀하게 잰 면 짝]}.
    삼각망 점 거리는 참 거리보다 최대 2·(편차+간격) 크다 → 그보다 먼 점만 가진 면은 min_gap 밖이 확실하다.
    가까운 점이 하나도 없으면 「간섭 없음(삼각망 기준)」(정밀 계산 안 함), 있으면 그 점이 놓인 면끼리만 정확한 거리
    (몸체 전체 BRepExtrema 는 짝 하나 90초), 맞닿았으면 겹친 부피."""
    from scipy.spatial import cKDTree
    ba = ba if ba is not None else _bb(a); bb = bb if bb is not None else _bb(b)
    if _box_gap(ba, bb) >= min_gap:
        return {"gap": None, "vol": 0.0, "method": "상자", "kind": "틈 충분"}
    lim = min_gap + 2 * (MESH_TOL + MESH_STEP)
    box = _box_near(ba, bb, lim)
    fa, fb = _faces_in(a, box), _faces_in(b, box)
    pa, ia = _pts(fa, box); pb, ib = _pts(fb, box)
    if not len(pa) or not len(pb):
        v = _inside(a, b, ba, bb)
        if v > TOL_V:
            return {"gap": 0.0, "vol": round(v, 3), "method": "정밀(통째)", "kind": "겹침"}
        return {"gap": None, "vol": 0.0, "method": "삼각망", "kind": NO_HIT}
    # 점마다 가장 가까운 상대 점 → 면 짝(가까운 순). 면 짝마다 정확한 거리를 재되, 남은 짝의 점 거리 - 2·(편차+간격)가
    # 지금까지 찾은 최소보다 크면 멈춘다(그 짝은 더 가까울 수 없다). 맞닿음(CONTACT)을 찾으면 바로 멈춘다.
    pr = {}
    for P, I, Q, J, flip in ((pa, ia, pb, ib, False), (pb, ib, pa, ia, True)):
        d, k = cKDTree(Q).query(P, distance_upper_bound=lim)
        ok = d <= lim
        x, y, dd = I[ok], J[k[ok]], d[ok]
        if not len(dd):
            continue
        if flip:
            x, y = y, x
        key = x.astype(np.int64) * 1000003 + y
        o = np.lexsort((dd, key)); key, dd = key[o], dd[o]
        first = np.r_[True, key[1:] != key[:-1]]
        for kk, d0 in zip(key[first].tolist(), dd[first].tolist()):
            kk = divmod(kk, 1000003)
            if d0 < pr.get(kk, 9e9):
                pr[kk] = d0
    if not pr:
        v = _inside(a, b, ba, bb)
        if v > TOL_V:
            return {"gap": 0.0, "vol": round(v, 3), "method": "정밀(통째)", "kind": "겹침"}
        return {"gap": None, "vol": 0.0, "method": "삼각망", "kind": NO_HIT}
    slack = 2 * (MESH_TOL + MESH_STEP)
    g, n = float("inf"), 0
    for (x, y), dd in sorted(pr.items(), key=lambda kv: kv[1]):
        if dd - slack >= min(g, min_gap) or g <= CONTACT:
            break
        g = min(g, _dist(cq.Workplane().add(fa[x]), cq.Workplane().add(fb[y]))); n += 1
    nf = [len(pr), n]
    if g >= min_gap:
        v = _inside(a, b, ba, bb)
        if v > TOL_V:
            return {"gap": 0.0, "vol": round(v, 3), "method": "정밀(통째)", "kind": "겹침", "faces": nf}
        return {"gap": round(g, 4), "vol": 0.0, "method": "정밀", "kind": "틈 충분", "faces": nf}
    v = _common(a, b) if g <= CONTACT else 0.0
    kind = "겹침" if v > TOL_V else ("맞닿음" if g <= CONTACT else "틈 부족")
    return {"gap": round(0.0 if v > TOL_V else g, 4), "vol": round(v, 3), "method": "정밀", "kind": kind, "faces": nf}


# 처음 한 번 빠르게(7차, H410 166짝 정밀 491초): ① 겉면 점(삼각망) 검사로 먼 짝은 거름 ② 면 수 합 EXACT_FACES 안 짝만 정밀(pair_gap)
#   ③ 면이 많은 짝은 삼각망 부호 거리 — 겹침은 「깊이 약 x mm(삼각망)」, 틈 · 맞닿음은 삼각망 거리(정밀과 0.02 mm 안).
FAR_SLACK = 1.0   # 겉면 점 거리가 min_gap + 이것보다 멀면 거른다(H410 에서 점 거리 - 참 틈 ≤ 0.25 mm)


def fast_pair(doc, built, S, B, i, j, min_gap):
    import hutia_asm_perf as PF
    ri, rj = built[i][0], built[j][0]
    pi, pj = doc["parts"][i]["placement"], doc["parts"][j]["placement"]
    try:
        dep, dmin = PF.pen_dmin(ri, pi, rj, pj)
    except Exception:
        return pair_gap(S[i], S[j], min_gap, B[i], B[j])
    if dep <= 0 and dmin >= min_gap + FAR_SLACK:
        if _box_in(B[i], B[j]) or _box_in(B[j], B[i]):   # 통째로 든 부품은 겉면이 멀어도 겹침
            v = _inside(S[i], S[j], B[i], B[j])
            if v > TOL_V:
                return {"gap": 0.0, "vol": round(v, 3), "method": "정밀(통째)", "kind": "겹침"}
        return {"gap": None, "vol": 0.0, "method": "삼각망", "kind": NO_HIT}
    nf = len(ri.val().Faces()) + len(rj.val().Faces())
    if nf <= PF.EXACT_FACES:
        return pair_gap(S[i], S[j], min_gap, B[i], B[j])
    try:
        dep, gap = PF.mesh_gap(ri, pi, rj, pj)
    except Exception:
        return pair_gap(S[i], S[j], min_gap, B[i], B[j])
    if dep > PF.TOL_DEPTH:
        return {"gap": 0.0, "vol": 0.0, "depth": round(dep, 2), "method": "삼각망", "kind": "겹침",
                "note": f"깊이 약 {dep:.2f} mm(삼각망)"}
    if gap is None or gap >= min_gap:
        return {"gap": None if gap is None else round(gap, 3), "vol": 0.0, "method": "삼각망", "kind": "틈 충분" if gap is not None else NO_HIT}
    if gap <= PF.MESH_CONTACT:
        return {"gap": round(gap, 3), "vol": 0.0, "method": "삼각망", "kind": "맞닿음",
                "note": "맞닿음 · 깊이 0.1 mm 아래 겹침일 수 있음(삼각망)"}
    return {"gap": round(gap, 3), "vol": 0.0, "method": "삼각망", "kind": "틈 부족", "note": f"틈 약 {gap:.2f} mm(삼각망)"}


def clearance(doc, built, min_gap=0.5, skip_hidden=True, every=False, log=None):
    """[{a, b, kind: 겹침|맞닿음|틈 부족, gap, vol, method}] — 틈이 min_gap 보다 좁은 짝만(겹침 먼저, 그다음 틈 좁은 순).
    every=True 면 상자로 못 거른 짝을 모두(삼각망으로 거른 「간섭 없음(삼각망 기준)」 · 정밀 「틈 충분」 포함) · log(n, total, row) 진행 알림."""
    S = _solids(doc, built, skip_hidden)
    names = [p["name"] for p in doc["parts"]]
    B = {i: _wbox(doc, built, i) for i, s in enumerate(S) if s is not None}   # 6차: 캐시 상자 꼭짓점(정확한 상자는 부품마다 0.7초)
    live = sorted(B)
    pairs = [(i, j) for k, i in enumerate(live) for j in live[k + 1:] if _box_gap(B[i], B[j]) < min_gap]
    out = []
    for n, (i, j) in enumerate(pairs, 1):
        key = (_pkey(doc, built, i), _pkey(doc, built, j), float(min_gap))
        got = _PAIR_MEM.get(key)
        dk = _disk_key(doc, built, i, j, min_gap) if got is None else None
        if got is None and dk:
            got = _disk_get(dk)
        if got is None:   # 6차: 안 움직인 짝은 지난 결과(부품 하나 옮긴 뒤 다시 재면 그 부품 짝만 잰다)
            got = fast_pair(doc, built, S, B, i, j, min_gap)
            if dk:
                _disk_put(dk, got)
        _PAIR_MEM[key] = got
        r = {"a": names[i], "b": names[j], **got}
        if log:
            log(n, len(pairs), r)
        if every or r["kind"] in ("겹침", "맞닿음", "틈 부족"):
            out.append(r)
    rank = {"겹침": 0, "틈 부족": 1, "맞닿음": 2, "틈 충분": 3, NO_HIT: 4}
    return sorted(out, key=lambda r: (rank[r["kind"]], r["gap"] if r["gap"] is not None else 9e9, -r["vol"]))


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
