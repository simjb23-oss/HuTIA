# 큰 조립 속도(김호철 2026-12-10 조립 6차) — H410 65개: 열기 131초 · 자유도 32초를 줄이려고 앱 함수를 감싼다(앱 파일은 안 고침).
#   ① 면 삼각망: 입체 전체를 한 번에 만들고 STEP 은 디스크 캐시(hutia_fastmesh)
#   ② 면 이름표(auto_face_tags): 같은 입체면 다시 안 잼, STEP 은 캐시 옆 .tags.json · 상자는 M._solid_bb(캐시)
#   ③ 놓인 부품 상자: 자기 좌표 상자(캐시) 꼭짓점 8개를 옮겨 잰다(정확한 상자를 매번 재면 부품마다 0.7초)
import json
import os

import hutia_model as M

_TAGS = __import__("weakref").WeakKeyDictionary()


def world_box(part, raw):
    """놓인 부품의 상자 (lo[3], hi[3]) — 자기 좌표 상자 꼭짓점을 자리로 옮겨서(돌린 부품은 조금 넉넉)."""
    bb = M._solid_bb(raw)
    pts = [M.to_world(part["placement"], (x, y, z)) for x in (bb.xmin, bb.xmax) for y in (bb.ymin, bb.ymax) for z in (bb.zmin, bb.zmax)]
    return [min(p[k] for p in pts) for k in range(3)], [max(p[k] for p in pts) for k in range(3)]


def _wrap_tags(T):
    if getattr(T, "_perf_wrapped", False):
        return
    f0 = T.auto_face_tags

    def auto_face_tags(part, solid, model):
        v = solid.val()
        try:
            hit = _TAGS.get(v)
        except TypeError:
            hit = None
        cf = model._STEP_SRC.get(v) if hit is None and hasattr(model, "_STEP_SRC") else None
        if hit is None and cf and os.path.exists(cf + ".tags.json"):
            try:
                hit = json.load(open(cf + ".tags.json", encoding="utf-8"))
            except Exception:
                hit = None
        if hit is None:
            bb0 = v.BoundingBox
            v.BoundingBox = lambda *a, **k: model._solid_bb(solid)   # 상자는 캐시에서
            try:
                keep = {k: x for k, x in part.get("face_tags", {}).items() if isinstance(x, dict) and x.get("user")}
                part["face_tags"] = {}
                f0(part, solid, model)
                hit = dict(part["face_tags"])
                part["face_tags"].update(keep)
            finally:
                try:
                    del v.BoundingBox
                except Exception:
                    v.BoundingBox = bb0
            if cf:
                try:
                    json.dump(hit, open(cf + ".tags.json", "w", encoding="utf-8"), ensure_ascii=False)
                except Exception:
                    pass
            try:
                _TAGS[v] = hit
            except TypeError:
                pass
            return sorted(part["face_tags"])
        keep = {k: x for k, x in part.get("face_tags", {}).items() if isinstance(x, dict) and x.get("user")}
        part["face_tags"] = dict(hit); part["face_tags"].update(keep)
        return sorted(part["face_tags"])
    T.auto_face_tags = auto_face_tags; T._perf_wrapped = True


def install(app):
    pf0 = app._poly_faces

    def _poly_faces(solid):
        try:
            import hutia_fastmesh as FM
            return FM.polydata(solid), solid.val().Faces()
        except Exception:
            return pf0(solid)
    app._poly_faces = _poly_faces
    try:
        T = app._tags()
        if T:
            _wrap_tags(T)
    except Exception:
        pass


class WB:
    """cq BoundBox 처럼 쓰는 놓인 상자(xmin … · xlen … · center · DiagonalLength)."""
    def __init__(self, lo, hi):
        import cadquery as cq
        self.xmin, self.ymin, self.zmin = lo; self.xmax, self.ymax, self.zmax = hi
        self.xlen, self.ylen, self.zlen = (hi[k] - lo[k] for k in range(3))
        self.center = cq.Vector(*((lo[k] + hi[k]) / 2 for k in range(3)))
        self.DiagonalLength = (self.xlen ** 2 + self.ylen ** 2 + self.zlen ** 2) ** 0.5


def wbb(part, raw):
    return WB(*world_box(part, raw))


# ───────── 빠른 파고듦 검사(움직여 보기 — 6차) ─────────
#   부품 겉면에 2 mm 간격 점(삼각망 위, 바깥 법선)을 뿌려 두고(입체마다 한 번), 움직이는 부품 점이 서 있는 부품 겉면 안쪽으로
#   tol 넘게 들어갔는지 KD 나무로 잰다(양쪽 다). 들어간 점 가운데 가장 깊은 몇 개는 OCC 안/밖 판정으로 다시 확인한다.
#   맞닿은 면(깊이 0)은 겹침이 아니다. H410 움직여 보기 한 칸: 부울 연산 22번 92초 → 이것으로 거른 짝만 정밀.
_SAMP = __import__("weakref").WeakKeyDictionary()
STEP_MM = 2.0
VOX = 0.7          # 점 솎는 격자(mm) — 삼각망이 촘촘한 부품은 점이 100만 개를 넘어 한 짝에 4초 걸려서
TOL_DEPTH = 0.1


def samples(raw):
    """(점 N×3, 바깥 법선 N×3, KD 나무) — 부품 자기 좌표. 점은 삼각형 안쪽(가운데 + STEP_MM 간격)에만 두고 법선은 그 삼각형 것
    (꼭짓점 · 모서리 위 점은 법선이 흐려 안/밖을 잘못 가르므로 뺀다)."""
    import numpy as np
    from scipy.spatial import cKDTree
    v = raw.val()
    try:
        hit = _SAMP.get(v)
    except TypeError:
        hit = None
    if hit is not None:
        return hit
    import os
    import hutia_fastmesh as FM
    cf = M._STEP_SRC.get(v) if hasattr(M, "_STEP_SRC") else None
    cf = f"{cf}.samp1_{STEP_MM:g}_{VOX:g}.npz" if cf else None
    if cf and os.path.exists(cf):   # STEP 부품은 디스크에 적어 둔 점
        try:
            z = np.load(cf); hit = (z["p"], z["n"], cKDTree(z["p"]))
            try:
                _SAMP[v] = hit
            except TypeError:
                pass
            return hit
        except Exception:
            pass
    P, T, _F = FM.mesh(raw)
    if len(T) == 0:
        hit = (np.zeros((0, 3)), np.zeros((0, 3)), None)
    else:
        tri = P[T]; nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]); ln = np.linalg.norm(nrm, axis=1)
        ok = ln > 1e-12; tri, nrm = tri[ok], nrm[ok] / ln[ok][:, None]
        L = np.max(np.linalg.norm(tri - np.roll(tri, 1, axis=1), axis=2), axis=1)
        N = np.minimum(np.maximum(1, np.ceil(L / STEP_MM)).astype(int), 60)
        Q, NN = [], []
        for n in np.unique(N):
            ij = np.array([(i + 1 / 3, j + 1 / 3) for i in range(n) for j in range(n - i)], float) / n   # 작은 삼각형 가운데들
            w = np.c_[1 - ij.sum(1), ij]; sel = N == n
            Q.append(np.einsum("kw,twc->tkc", w, tri[sel]).reshape(-1, 3)); NN.append(np.repeat(nrm[sel], len(w), axis=0))
        pts, nr = np.vstack(Q), np.vstack(NN)
        _u, keep = np.unique(np.floor(pts / VOX).astype(np.int64), axis=0, return_index=True)   # VOX 격자 한 칸에 점 하나
        pts, nr = pts[keep], nr[keep]
        hit = (pts, nr, cKDTree(pts))
        if cf:
            try:
                np.savez(cf, p=pts, n=nr)
            except Exception:
                pass
    try:
        _SAMP[v] = hit
    except TypeError:
        pass
    return hit


def _xf(pl):
    import numpy as np
    return np.array(M.rot_matrix(pl), float), np.array([pl.get("x", 0.0), pl.get("y", 0.0), pl.get("z", 0.0)], float)


def _box(raw, pl):
    import numpy as np
    lo, hi = world_box({"placement": pl}, raw); return np.array(lo), np.array(hi)


def _depth_one(raw_a, pl_a, raw_b, pl_b, tol, box):
    """a 겉면 점(두 부품 상자가 겹친 곳만, 0.5 mm 격자로 솎음)이 b 겉면 안쪽으로 들어간 깊이.
    돌려줌 (깊이 — 들어간 점 셋째로 깊은 것, 가장 가까운 거리)."""
    import numpy as np
    pa, _na, _ = samples(raw_a); pb, nb, tb = samples(raw_b)
    if tb is None or len(pa) == 0:
        return 0.0, 9e9
    Ra, ta = _xf(pl_a); Rb, tb_ = _xf(pl_b)
    w = pa @ Ra.T + ta
    w = w[np.all((w >= box[0]) & (w <= box[1]), axis=1)]
    if len(w) == 0:
        return 0.0, 9e9
    q = (w - tb_) @ Rb
    d, i = tb.query(q, distance_upper_bound=LIM_NEAR * 4, workers=-1)
    fin = np.isfinite(d)
    if not fin.any():
        return 0.0, 9e9
    q, d, i = q[fin], d[fin], i[fin]
    s = np.einsum("ij,ij->i", q - pb[i], nb[i])   # 바깥 법선 쪽이면 +, 안쪽이면 −
    bad = (s < -tol) & (-s >= 0.8 * d)
    dep = float(np.sort(-s[bad])[-3]) if bad.sum() >= 3 else 0.0
    return dep, float(d.min())


LIM_NEAR = 2 * (0.05 + VOX * 1.8)   # 삼각망 점 거리가 이보다 멀면 닿지 않은 것이 확실(편차 + 점 간격)


def penetration(raw_a, pl_a, raw_b, pl_b, tol=TOL_DEPTH):
    """(깊이 mm, 가까움) — 깊이: 삼각망 기준 tol 넘게 파고든 깊이(아니면 0) · 가까움: 겉면이 LIM_NEAR 안(맞닿음일 수 있음)."""
    import numpy as np
    A0, A1 = _box(raw_a, pl_a); B0, B1 = _box(raw_b, pl_b)
    box = (np.maximum(A0, B0) - LIM_NEAR, np.minimum(A1, B1) + LIM_NEAR)
    if np.any(box[0] > box[1]):
        return 0.0, False
    best, near = 0.0, False
    for ra, pa, rb, pb in ((raw_a, pl_a, raw_b, pl_b), (raw_b, pl_b, raw_a, pl_a)):
        dep, dmin = _depth_one(ra, pa, rb, pb, tol, box)
        best = max(best, dep); near = near or dmin < LIM_NEAR
    return best, near
