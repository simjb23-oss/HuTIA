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


# ───────── 처음 열기 진행 표시(7차) ─────────
#   캐시(.bbrep · .mesh npz)가 없는 부품을 만드는 동안 상태 줄에 「처음 열기 — 캐시 만드는 중 n/전체」.
#   이벤트는 돌리지 않고 상태 줄만 바로 다시 그린다(열기 도중 누른 단추가 끼어들지 않게).
def _step_parts(doc):
    n = 0
    for p in (doc or {}).get("parts", []):
        t = json.dumps(p, ensure_ascii=False, default=str).lower()
        n += (".step" in t or ".stp" in t)
    return n


def _step_cold(path):
    import hashlib
    try:
        st = os.stat(path)
    except Exception:
        return False
    key = (os.path.abspath(path), st.st_size, st.st_mtime_ns)
    if key in M._STEP_MEM:
        return False
    h = hashlib.sha1(repr(key).encode("utf-8")).hexdigest()[:16]
    return not os.path.exists(os.path.join(os.path.dirname(path), ".hutia_cache", f"{os.path.splitext(os.path.basename(path))[0]}.{h}.bbrep"))


def _open_progress(app):
    if getattr(M, "_perf_open_wrapped", False):
        return
    import hutia_fastmesh as FM
    st = {"doc": None, "tot": 0, "read": 0, "mesh": 0, "cold": False}

    def _cur():
        d = getattr(app, "doc", None)
        if d is not st["doc"]:
            st.update(doc=d, tot=_step_parts(d), read=0, mesh=0, cold=False)
        return st

    def _say(n, what):
        s = _cur(); tot = max(s["tot"], n)
        try:
            sb = app.statusBar(); sb.showMessage(f"처음 열기 — 캐시 만드는 중 {n}/{tot} ({what})"); sb.repaint()
        except Exception:
            pass

    rs0 = M.read_step

    def read_step(path):
        try:   # 진행 표시가 틀려도 읽기는 그대로
            s = _cur(); s["read"] += 1
            if _step_cold(path):
                s["cold"] = True
            if s["cold"]:
                _say(s["read"], "모양 읽기")
        except Exception:
            pass
        return rs0(path)

    me0 = FM.mesh

    def mesh(solid, lin=0.05, ang=0.2):
        try:
            v = solid.val(); hit = FM._MEM.get(v) is not None
            cf = None if hit else FM._cfile(v, lin, ang)
        except Exception:
            hit, cf = True, None
        if not hit and cf and not os.path.exists(cf):
            try:
                s = _cur(); s["mesh"] += 1; _say(s["mesh"], "삼각망")
            except Exception:
                pass
        return me0(solid, lin, ang)

    M.read_step = read_step; FM.mesh = mesh; M._perf_open_wrapped = True


def install(app):
    try:
        _open_progress(app)
    except Exception:
        pass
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
        g = np.floor(pts / VOX).astype(np.int64); g -= g.min(0); m = g.max(0) + 1
        _u, keep = np.unique((g[:, 0] * m[1] + g[:, 1]) * m[2] + g[:, 2], return_index=True)   # VOX 격자 한 칸에 점 하나(한 줄 번호로 — 7차, 줄 단위 unique 보다 10배 빠름)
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


# ───────── 전체 간섭 처음 한 번(7차) ─────────
#   면이 많은 짝(두 부품 면 수 합 > EXACT_FACES)은 정밀(부울 · 면 거리 — 짝 하나 10~40초) 대신 삼각망으로 잰다:
#   깊이 = 한쪽 겉면 점이 다른 쪽 겉면 점 법선 안쪽으로 든 깊이(가장 깊은 몇 점은 OCC 안/밖 판정으로 확인 — 모서리 근처 뒤집힘 막음),
#   틈 = 가장 가까운 겉면 점 몇백 개만 다른 쪽 삼각망까지 정확히(정밀과 0.02 mm 안). 양쪽 다.
#   (vtkImplicitPolyDataDistance 부호 거리는 가끔 프로그램째 죽어서 안 쓴다 — numpy 로 삼각형까지 거리)
EXACT_FACES = 400
MESH_CONTACT = 0.05   # 이 안이면 맞닿음(삼각망 틈은 정밀과 0.02 mm 안 — H410 0.062 mm 틈 짝을 맞닿음으로 잘못 가르지 않게)


def _closest_on_tri(p, a, b, c):
    """점 p[k] 에서 삼각형 (a,b,c)[k] 위 가장 가까운 점(Ericson 5.1.5, 한꺼번에)."""
    import numpy as np
    ab, ac, ap = b - a, c - a, p - a
    d1, d2 = np.einsum("ij,ij->i", ab, ap), np.einsum("ij,ij->i", ac, ap)
    bp = p - b; d3, d4 = np.einsum("ij,ij->i", ab, bp), np.einsum("ij,ij->i", ac, bp)
    cp = p - c; d5, d6 = np.einsum("ij,ij->i", ab, cp), np.einsum("ij,ij->i", ac, cp)
    va, vb, vc = d3 * d6 - d5 * d4, d5 * d2 - d1 * d6, d1 * d4 - d3 * d2
    den = va + vb + vc; den = np.where(np.abs(den) < 1e-300, 1e-300, den)
    v, w = vb / den, vc / den
    out = a + ab * v[:, None] + ac * w[:, None]          # 안쪽
    eps = 1e-30
    m = (vc <= 0) & (d1 >= 0) & (d3 <= 0); t = d1 / np.where(np.abs(d1 - d3) < eps, eps, d1 - d3)
    out[m] = (a + ab * t[:, None])[m]                     # ab 모서리
    m = (vb <= 0) & (d2 >= 0) & (d6 <= 0); t = d2 / np.where(np.abs(d2 - d6) < eps, eps, d2 - d6)
    out[m] = (a + ac * t[:, None])[m]                     # ac 모서리
    m = (va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0)
    t = (d4 - d3) / np.where(np.abs((d4 - d3) + (d5 - d6)) < eps, eps, (d4 - d3) + (d5 - d6))
    out[m] = (b + (c - b) * t[:, None])[m]                # bc 모서리
    out[(d1 <= 0) & (d2 <= 0)] = a[(d1 <= 0) & (d2 <= 0)]
    out[(d3 >= 0) & (d4 <= d3)] = b[(d3 >= 0) & (d4 <= d3)]
    out[(d6 >= 0) & (d5 <= d6)] = c[(d6 >= 0) & (d5 <= d6)]
    return out


_TRI = __import__("weakref").WeakKeyDictionary()


def _tri_cr(raw):
    """입체마다 한 번: (점, 삼각형, 가운데, 반지름) — 가까운 삼각형만 골라 쓰려고."""
    import numpy as np
    import hutia_fastmesh as FM
    v = raw.val()
    try:
        hit = _TRI.get(v)
    except TypeError:
        hit = None
    if hit is None:
        P, T, _F = FM.mesh(raw)
        if len(T):
            tri = P[T]; c = tri.mean(1); r = np.max(np.linalg.norm(tri - c[:, None], axis=2), axis=1)
        else:
            c, r = np.zeros((0, 3)), np.zeros(0)
        hit = (P, T, c, r)
        try:
            _TRI[v] = hit
        except TypeError:
            pass
    return hit


def _tri_dist(raw, q, d0):
    """점 q[k](b 자기 좌표)마다 b 삼각망까지 가장 가까운 거리. 겉면 점(samples)이 삼각망 위에 있으니 답은 d0 안 →
    가운데가 (d0 + 반지름) 안인 삼각형만 잰다(점 수백 개 — 틈 후보만)."""
    import numpy as np
    from scipy.spatial import cKDTree
    P, T, c, r = _tri_cr(raw)
    best = np.full(len(q), np.inf)
    if not len(T) or not len(q):
        return best
    rq = float(d0.max()) + 1e-6
    lo, hi = q.min(0) - rq, q.max(0) + rq
    sel = np.where(np.all(c + r[:, None] >= lo, axis=1) & np.all(c - r[:, None] <= hi, axis=1))[0]
    if not len(sel):
        return best
    dq, _ = cKDTree(q).query(c[sel], distance_upper_bound=float(r[sel].max()) + rq, workers=-1)
    sel = sel[dq <= r[sel] + rq]
    if not len(sel):
        return best
    tri = P[T[sel]]; cc, rr = c[sel], r[sel]
    cls = np.ceil(np.log2(np.maximum(rr, 0.25))).astype(int)
    for k in np.unique(cls):
        g = np.where(cls == k)[0]; R = float(rr[g].max())
        cand = cKDTree(cc[g]).query_ball_point(q, d0 + R + 1e-6, workers=-1)
        cnt = np.fromiter((len(x) for x in cand), np.int64, len(cand))
        if not cnt.sum():
            continue
        qi = np.repeat(np.arange(len(q)), cnt); ti = g[np.fromiter((t for x in cand for t in x), np.int64, int(cnt.sum()))]
        cpt = _closest_on_tri(q[qi], tri[ti, 0], tri[ti, 1], tri[ti, 2])
        np.minimum.at(best, qi, np.linalg.norm(q[qi] - cpt, axis=1))
    return best


_CLS = __import__("weakref").WeakKeyDictionary()
N_CHECK = 12   # 깊다고 나온 점 가운데 OCC 안/밖으로 다시 확인할 수(깊은 6 + 고르게 6)
N_GAP = 150    # 틈을 삼각망으로 정확히 잴 점 수(가장 가까운 것부터)


def _inside_pts(raw, q):
    """점(raw 자기 좌표)마다 OCC 로 입체 안인지 — 점 법선으로 가른 안/밖이 모서리 근처에서 뒤집히는 것을 걸러 낸다."""
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.TopAbs import TopAbs_IN
    from OCP.gp import gp_Pnt
    v = raw.val()
    try:
        c = _CLS.get(v)
    except TypeError:
        c = None
    if c is None:
        c = BRepClass3d_SolidClassifier(v.wrapped)
        try:
            _CLS[v] = c
        except TypeError:
            pass
    out = []
    for x, y, z in q:
        c.Perform(gp_Pnt(float(x), float(y), float(z)), 1e-6); out.append(c.State() == TopAbs_IN)
    return out


def _one_way(raw_a, pl_a, raw_b, pl_b, box, near, tol):
    """a 겉면 점 → b: (확인된 깊이, 틈). 깊이는 점 법선으로 안쪽인 점 가운데 OCC 로도 안인 가장 깊은 것, 틈은 가까운 점만 삼각망까지."""
    import numpy as np
    pa, _na, _ = samples(raw_a); pb, nb, kb = samples(raw_b)
    if len(pa) == 0 or kb is None:
        return 0.0, None
    Ra, ta = _xf(pl_a); Rb, tb = _xf(pl_b)
    w = pa @ Ra.T + ta
    w = w[np.all((w >= box[0]) & (w <= box[1]), axis=1)]
    if len(w) == 0:
        return 0.0, None
    q = (w - tb) @ Rb
    d0, i0 = kb.query(q, distance_upper_bound=near + LIM_NEAR, workers=-1)
    ok = np.isfinite(d0); q, d0, i0 = q[ok], d0[ok], i0[ok]
    if not len(q):
        return 0.0, None
    s0 = np.einsum("ij,ij->i", q - pb[i0], nb[i0])
    dep = 0.0
    k = np.where((s0 < -tol) & (-s0 >= 0.8 * d0))[0]
    if len(k):
        k = k[np.argsort(s0[k])]
        pick = list(dict.fromkeys(list(k[:N_CHECK // 2]) + list(k[np.linspace(0, len(k) - 1, N_CHECK // 2).astype(int)])))
        inn = [i for i, y in zip(pick, _inside_pts(raw_b, q[pick])) if y]
        if inn:   # 깊이는 안쪽으로 확인된 점에서 b 삼각망까지 정확한 거리로(점 법선 깊이는 조금 크게 나온다)
            inn = np.array(inn); dep = float(np.max(np.minimum(-s0[inn], _tri_dist(raw_b, q[inn], d0[inn]))))
            dep = dep if dep > tol else 0.0
    g = np.argsort(d0)[:N_GAP]
    gap = float(np.min(_tri_dist(raw_b, q[g], d0[g])))
    return dep, gap


def mesh_gap(raw_a, pl_a, raw_b, pl_b, near=3.0, tol=TOL_DEPTH):
    """(깊이 mm, 틈 mm) — 삼각망 기준. 깊이 > 0 이면 파고듦(겉면 점 기준 · OCC 안/밖 확인), 틈은 겉면 사이 가장 가까운 거리
    (삼각망까지 정확히 — 정밀과 0.02 mm 안, near 넘으면 None)."""
    import numpy as np
    A0, A1 = _box(raw_a, pl_a); B0, B1 = _box(raw_b, pl_b)
    box = (np.maximum(A0, B0) - near, np.minimum(A1, B1) + near)
    if np.any(box[0] > box[1]):
        return 0.0, None
    dep, gap = 0.0, None
    for ra, pa, rb, pb in ((raw_a, pl_a, raw_b, pl_b), (raw_b, pl_b, raw_a, pl_a)):
        d, g = _one_way(ra, pa, rb, pb, box, near, tol)
        dep = max(dep, d)
        if g is not None and np.isfinite(g):
            gap = g if gap is None else min(gap, g)
    return dep, (gap if gap is not None and gap <= near else None)


def pen_dmin(raw_a, pl_a, raw_b, pl_b, tol=TOL_DEPTH):
    """(깊이, 가장 가까운 겉면 점 거리) — penetration 과 같은 겉면 점 검사. 거리는 참 틈보다 조금 크다(H410 166짝: 0 ~ 0.25 mm)."""
    import numpy as np
    A0, A1 = _box(raw_a, pl_a); B0, B1 = _box(raw_b, pl_b)
    box = (np.maximum(A0, B0) - LIM_NEAR, np.minimum(A1, B1) + LIM_NEAR)
    if np.any(box[0] > box[1]):
        return 0.0, 9e9
    best, dmin = 0.0, 9e9
    for ra, pa, rb, pb in ((raw_a, pl_a, raw_b, pl_b), (raw_b, pl_b, raw_a, pl_a)):
        dep, d = _depth_one(ra, pa, rb, pb, tol, box)
        best = max(best, dep); dmin = min(dmin, d)
    return best, dmin
