# 살두께 분석(카티아 사출품 Wall Thickness 비슷) — 박철중 2026-12-10(곽두팔 msg_4722c64f)
# 겉면 점마다 안쪽 법선으로 빛을 쏘아 처음 닿는 맞은편 벽까지 거리 = 살두께(광선법).
# 기준보다 얇은 곳 · 두꺼운 곳은 이웃한 점끼리 묶어 「자리」 목록(가장 얇은/두꺼운 값 · 가운데 · 넓이)으로 낸다.
import numpy as np


def mesh_of(shape, tol=0.1, ang=0.3):
    """cadquery 모양 → (점 N×3, 삼각형 M×3, 면 번호 M). 면마다 바깥 쪽으로 감긴 삼각형."""
    pts, tris, fids = [], [], []
    off = 0
    for k, f in enumerate(shape.Faces()):
        v, t = f.tessellate(tol, ang)
        if not t:
            continue
        pts += [p.toTuple() for p in v]; tris += [(a + off, b + off, c + off) for a, b, c in t]; fids += [k] * len(t)
        off += len(v)
    return np.array(pts, float), np.array(tris, int), np.array(fids, int)


def _polydata(pts, tris):
    import hutia_vtk as vtk
    from vtkmodules.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray
    pd = vtk.vtkPolyData(); P = vtk.vtkPoints(); P.SetData(numpy_to_vtk(np.ascontiguousarray(pts), deep=True)); pd.SetPoints(P)
    cells = np.hstack([np.full((len(tris), 1), 3), tris]).ravel()
    ca = vtk.vtkCellArray(); ca.SetCells(len(tris), numpy_to_vtkIdTypeArray(np.ascontiguousarray(cells, dtype=np.int64), deep=True)); pd.SetPolys(ca)
    return pd


def subdivide(pts, tris, h):
    """가장 긴 변이 h 보다 긴 삼각형은 그 변 가운데로 둘로 나눈다(되풀이) — 길쭉한 삼각형도 고른 간격이 되게."""
    pts = [tuple(p) for p in pts]; tris = [tuple(t) for t in tris]
    for _ in range(40):
        P = np.array(pts); T = np.array(tris)
        E = np.linalg.norm(P[T] - P[np.roll(T, -1, 1)], axis=2)   # 변 (0→1, 1→2, 2→0)
        if (E.max(1) <= h).all():
            break
        mid = {}

        def m(a, b):
            k = (min(a, b), max(a, b))
            if k not in mid:
                mid[k] = len(pts); pts.append(tuple((np.array(pts[a]) + np.array(pts[b])) / 2))
            return mid[k]
        out = []
        for t, e in zip(tris, E):
            k = int(np.argmax(e))
            if e[k] <= h:
                out.append(t); continue
            a, b, c = t[k], t[(k + 1) % 3], t[(k + 2) % 3]
            q = m(a, b); out += [(a, q, c), (q, b, c)]
        tris = out
    return np.array(pts, float), np.array(tris, int)


def tri_normals(pts, tris):
    a, b, c = pts[tris[:, 0]], pts[tris[:, 1]], pts[tris[:, 2]]
    n = np.cross(b - a, c - a); L = np.linalg.norm(n, axis=1, keepdims=True); L[L == 0] = 1
    return n / L


def thickness_mesh(pts, tris, max_t=None, eps=1e-3, idx=None, geo=None):
    """삼각형마다 살두께(mm, 맞은편 벽이 없으면 nan) — 삼각형 가운데에서 안쪽(−법선)으로 쏜 빛이 처음 닿는 맞은편 벽까지.
    맞은편 벽 = 바깥 법선이 쏜 쪽과 마주 보는 면(오목 모서리에서 옆면에 바로 닿는 것은 건너뜀).
    geo = 거리 재기용 (점, 삼각형) — 잘게 나누기 전 삼각형(빠름). idx = 잴 삼각형 번호."""
    import hutia_vtk as vtk
    from vtkmodules.vtkFiltersGeneral import vtkOBBTree
    gp, gt = geo if geo is not None else (pts, tris)
    loc = vtkOBBTree(); loc.SetDataSet(_polydata(gp, gt)); loc.BuildLocator()
    nG = tri_normals(gp, gt)
    n = tri_normals(pts, tris); cen = pts[tris].mean(1)
    idx = np.arange(len(tris)) if idx is None else np.asarray(idx)
    span = float(np.linalg.norm(pts.max(0) - pts.min(0))) if len(pts) else 1.0
    L = max_t or span * 1.01
    hit = vtk.vtkPoints(); ids = vtk.vtkIdList()
    out = np.full(len(idx), np.nan)
    for k_, i in enumerate(idx):
        p, d = cen[i], n[i]
        hit.Reset(); ids.Reset()
        if loc.IntersectWithLine(p - d * eps, p - d * L, hit, ids) == 0:
            continue
        best = None
        for k in range(hit.GetNumberOfPoints()):
            if np.dot(nG[ids.GetId(k)], d) > -0.2:     # 마주 보지 않는 면(오목 모서리 옆면 · 제 면)
                continue
            t = float(np.dot(np.array(hit.GetPoint(k)) - p, -d))
            if t > 2 * eps and (best is None or t < best):
                best = t
        if best is not None:
            out[k_] = best
    return out


def sphere_thickness(pts, tris, h=None, iters=24, idx=None, geo=None):
    """구 방법 — 그 자리에서 안쪽으로 닿는 가장 큰 구의 지름(판 끝면처럼 빛이 멀리 새는 곳을 바로잡음).
    겉면까지 정확한 거리(vtkImplicitPolyDataDistance, 한꺼번에)로 반지름을 반씩 좁혀 찾는다.
    valid = 구가 맞은편 벽에 닿음 · across = 구가 옆 벽에 걸렸을 때 그 옆 벽과 맞은편 벽 사이(판 끝면이면 판 두께)."""
    from vtkmodules.vtkFiltersCore import vtkImplicitPolyDataDistance
    from vtkmodules.vtkCommonDataModel import vtkStaticCellLocator
    from vtkmodules.vtkFiltersGeneral import vtkOBBTree
    from vtkmodules.util.numpy_support import numpy_to_vtk, vtk_to_numpy
    import hutia_vtk as vtk
    gp, gt = geo if geo is not None else (pts, tris)
    pd = _polydata(gp, gt); nG = tri_normals(gp, gt)
    imp = vtkImplicitPolyDataDistance(); imp.SetInput(pd)
    idx = np.arange(len(tris)) if idx is None else np.asarray(idx)
    cen = pts[tris].mean(1)[idx]; n = tri_normals(pts, tris)[idx]
    span = float(np.linalg.norm(pts.max(0) - pts.min(0))) or 1.0

    def dist(q):
        ia = numpy_to_vtk(np.ascontiguousarray(q, dtype=np.float64), deep=True)
        oa = vtk.vtkDoubleArray(); imp.FunctionValue(ia, oa)
        return np.abs(vtk_to_numpy(oa))
    lo = np.zeros(len(cen)); hi = np.full(len(cen), span)
    for _ in range(iters):
        r = (lo + hi) / 2
        good = dist(cen - n * r[:, None]) >= r * 0.995 - 1e-4
        lo = np.where(good, r, lo); hi = np.where(good, hi, r)
    loc = vtkStaticCellLocator(); loc.SetDataSet(pd); loc.BuildLocator()
    obb = vtkOBBTree(); obb.SetDataSet(pd); obb.BuildLocator()
    valid = np.zeros(len(cen), bool); across = np.full(len(cen), np.nan)
    cp = [0.0, 0.0, 0.0]; cid = vtk.reference(0); sub = vtk.reference(0); d2 = vtk.reference(0.0)
    hit = vtk.vtkPoints(); ids = vtk.vtkIdList()
    for i in range(len(cen)):
        r = lo[i]
        if r <= 0:
            continue
        c = cen[i] - n[i] * r
        loc.FindClosestPoint(cen[i] - n[i] * (r * 1.05 + 1e-3), cp, cid, sub, d2)   # 조금 큰 구 — 제 면이 아니라 구를 막은 벽이 가장 가깝게
        n1 = nG[int(cid)]
        if np.dot(n1, n[i]) < -0.5:            # 맞은편 벽에 닿음 = 보통 벽
            valid[i] = True; continue
        if np.dot(n1, n[i]) > 0.5:             # 제 자리에 닿음 — 다른 쪽은 광선이 잰다
            continue
        hit.Reset(); ids.Reset()               # 옆 벽에 닿음 — 반지름 + 반대쪽(−n1) 맞은편 벽까지
        if obb.IntersectWithLine(c, c - n1 * span, hit, ids):
            dd = [float(np.linalg.norm(np.array(hit.GetPoint(k)) - c)) for k in range(hit.GetNumberOfPoints()) if np.dot(nG[ids.GetId(k)], n1) < -0.2]
            dd = [x for x in dd if x > 1e-6]
            if dd:
                across[i] = r + min(dd)
    return 2 * lo, valid, across


def _measure(pts, tris, idx, hh, tmax, max_t, geo):
    """삼각형 idx 마다 (살두께, 모서리 띠 여부) — 광선 + 구를 합친 값."""
    idx = np.asarray(idx)
    ray = thickness_mesh(pts, tris, max_t, idx=idx, geo=geo)
    sph, valid, across = sphere_thickness(pts, tris, hh, idx=idx, geo=geo)
    # 기본은 광선. 구가 맞은편 벽에 닿으면 광선과 구 지름 가운데 작은 쪽.
    # 구가 옆 벽에 걸리면(판 끝면 · 리브 끝) 그 옆 벽과 맞은편 벽 사이가 광선의 반보다 짧을 때만 그것을 살두께로 — 볼록 모서리 옆은 광선 그대로
    t = np.where(valid, np.fmin(ray, sph), ray)
    use = ~np.isnan(across) & (np.isnan(ray) | (across < 0.5 * ray))
    t = np.where(use, across, t)
    t = np.where(np.isnan(t) & valid, sph, t)
    # 빛이 새는 곳(광선이 그 자리 구 지름의 4배 넘게 멀리 감 — 벽 윗면 · 벽과 바닥이 만나는 볼록 모서리 띠): 두 방법 모두 믿을 수 없어
    # 「잴 수 없음(회색)」으로 두고 최소 · 최대 · 목록에서 뺀다(edge_pct 로 넓이 비율만 알림)
    leak = ~use & ~valid & ~np.isnan(ray) & (ray > 4 * sph) & (ray > 2 * tmax)
    return t, leak


def _incidence(pts, tris, weld=1e-4):
    """삼각형 × 꼭짓점(겹친 점은 하나로) 희소 행렬."""
    from scipy.sparse import csr_matrix
    key = np.round(pts / weld).astype(np.int64)
    _, uid = np.unique(key, axis=0, return_inverse=True); uid = uid.ravel()
    rows = np.repeat(np.arange(len(tris)), 3)
    return csr_matrix((np.ones(len(rows)), (rows, uid[tris].ravel())), shape=(len(tris), int(uid.max()) + 1))


def _klass(t, leak, tmin, tmax):
    k = np.full(len(t), 1, np.int8)
    k[t < tmin] = 0; k[t > tmax] = 2; k[np.isnan(t)] = 4; k[leak] = 3
    return k


def _border(Mi, k, rings=1):
    """색 갈래가 다른 이웃이 있는 삼각형(+ rings 겹 둘레)."""
    b = np.zeros(len(k), bool)
    for c in np.unique(k):
        a = (k == c).astype(float); vin = Mi.T @ a; vout = Mi.T @ (1 - a)
        b |= (Mi @ ((vin > 0) & (vout > 0)).astype(float)) > 0
    for _ in range(rings):
        b = (Mi @ ((Mi.T @ b.astype(float)) > 0).astype(float)) > 0
    return b


def _smooth_mask(Mi, m, area, iters=2):
    """꼭짓점마다 둘레 삼각형 넓이로 다수결 → 삼각형은 세 꼭짓점 평균이 반을 넘으면 참. 톱니 이빨(외톨이 삼각형)이 없어진다."""
    m = m.copy(); deg = Mi.T @ area
    for _ in range(iters):
        fv = (Mi.T @ (m * area)) / np.maximum(deg, 1e-15)
        m2 = (Mi @ fv) / 3.0 > 0.5
        if (m2 == m).all():
            break
        m = m2
    return m


def _areas(pts, tris):
    a, b, c = pts[tris[:, 0]], pts[tris[:, 1]], pts[tris[:, 2]]
    return 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)


def regions(pts, tris, t, mask, worst="min", weld=1e-4, join=0.0):
    """mask 인 삼각형들을 꼭짓점을 함께 쓰는 덩어리로 묶는다(면 경계에서 겹친 점도 같은 자리로). → 자리 목록(나쁜 순)."""
    if not mask.any():
        return []
    key = np.round(pts / weld).astype(np.int64)
    _, uid = np.unique(key, axis=0, return_inverse=True); uid = uid.ravel()
    parent = np.arange(uid.max() + 1)

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    sel = np.nonzero(mask)[0]
    for i in sel:
        a, b, c = (find(uid[v]) for v in tris[i])
        parent[b] = a; parent[find(c)] = find(a)
    ar = _areas(pts, tris); cen = pts[tris].mean(1)
    if join > 0 and len(sel) > 1:   # 회색 띠 한 줄을 사이에 두고 갈라진 같은 자리(모서리 옆 조각)는 하나로
        from scipy.spatial import cKDTree
        root = np.array([find(uid[tris[i][0]]) for i in sel])
        pr = cKDTree(cen[sel]).query_pairs(join, output_type="ndarray")
        if len(pr):
            ra_, rb_ = root[pr[:, 0]], root[pr[:, 1]]; d_ = ra_ != rb_
            for a, b in np.unique(np.sort(np.c_[ra_[d_], rb_[d_]], 1), axis=0):   # 서로 다른 자리 짝만(몇 개 안 됨)
                a, b = find(a), find(b)
                if a != b:
                    parent[b] = a
    groups = {}
    for i in sel:
        groups.setdefault(find(uid[tris[i][0]]), []).append(i)
    out = []
    for g in groups.values():
        g = np.array(g); tv = t[g]
        j = g[np.nanargmin(tv)] if worst == "min" else g[np.nanargmax(tv)]
        w = ar[g]
        out.append({"t": round(float(t[j]), 3), "at": [round(float(x), 2) for x in cen[j]],
                    "center": [round(float(x), 2) for x in (cen[g] * w[:, None]).sum(0) / max(w.sum(), 1e-12)],
                    "area": round(float(w.sum()), 2), "n": int(len(g)), "idx": g.tolist()})
    out.sort(key=lambda r: r["t"] if worst == "min" else -r["t"])
    return out


def samples(pts, tris, nmax):
    """잴 삼각형 고르기 — nmax 보다 많으면 공간 칸(+ 법선 쪽)마다 하나씩(넓은 곳도 고르게, 얇은 벽 두 쪽은 따로)."""
    if len(tris) <= nmax:
        return np.arange(len(tris))
    cen = pts[tris].mean(1); n = tri_normals(pts, tris)
    area = float(_areas(pts, tris).sum())
    v = (area / nmax) ** 0.5
    for _ in range(8):
        key = np.hstack([np.floor(cen / v).astype(np.int64), np.round(n * 1.5).astype(np.int64)])
        _, first = np.unique(key, axis=0, return_index=True)
        if len(first) <= nmax * 1.15:
            return np.sort(first)
        v *= 1.25
    return np.sort(first)


def analyze(shape=None, tmin=1.0, tmax=4.0, tol=0.1, mesh=None, max_t=None, h=None, min_area=0.0, nmax=15000):
    """살두께 분석 → dict(pts, tris(잘게 나눈 것), t(삼각형마다), thin[자리], thick[자리], min, max, mean, nan_pct, tmin, tmax).
    h = 재는 간격(삼각형 변 최대, 기본 = 기준 아래 두께 tmin 과 크기/60 중 작은 것). min_area 보다 작은 자리는 목록에서 뺀다."""
    pts, tris = (mesh[0], mesh[1]) if mesh is not None else mesh_of(shape, tol)[:2]
    span = float(np.linalg.norm(pts.max(0) - pts.min(0))) if len(pts) else 1.0
    hh = h or max(min(span / 40, tmin), span / 300)
    tris = tris[_areas(pts, tris) > 1e-9]   # 넓이 0 인 찌꺼기 삼각형(법선이 없음) 빼기
    geo = (pts, tris)                        # 거리 재기는 나누기 전 삼각형으로(같은 모양 · 빠름)
    pts, tris = subdivide(pts, tris, hh)
    smp = samples(pts, tris, nmax)
    t, leak = _measure(pts, tris, smp, hh, tmax, max_t, geo)
    budget = [max(2 * nmax, 40000)]   # 경계 다시 재기 · 잘게 나누기에 더 쓰는 삼각형 수(처음 재기의 두 배 또는 4만 곳)
    if len(smp) < len(tris):   # 표본 → 모든 삼각형(가까운 표본 · 같은 쪽 법선)
        from scipy.spatial import cKDTree
        cen = pts[tris].mean(1); nn = tri_normals(pts, tris); w_ = 3 * hh
        _, j = cKDTree(np.hstack([cen[smp], nn[smp] * w_])).query(np.hstack([cen, nn * w_]))
        t, leak = t[j], leak[j]
        # 색 경계(회색 띠 · 얇음 · 두꺼움이 바뀌는 곳) 둘레는 가까운 값으로 채우면 톱니가 되므로 그 삼각형만 따로 잰다(곽두팔 msg_e560dc60)
        Mi = _incidence(pts, tris); done = np.zeros(len(tris), bool); done[smp] = True
        for _ in range(2):
            todo = _border(Mi, _klass(t, leak, tmin, tmax), rings=1) & ~done
            if not todo.any():
                break
            ii = np.nonzero(todo)[0][:max(0, budget[0] // 2)]
            if not len(ii):
                break
            budget[0] -= len(ii)
            t[ii], leak[ii] = _measure(pts, tris, ii, hh, tmax, max_t, geo)
            done[ii] = True
    else:
        Mi = _incidence(pts, tris)
    # 색 경계에 걸친 삼각형은 통째로 한 색이라 경계가 삼각형 크기만 한 톱니가 된다 — 경계 삼각형만 ⅓ · ⅑ 로 잘게 나눠 다시 잰다
    for lvl in (1, 2):
        b = _border(Mi, _klass(t, leak, tmin, tmax), rings=0)
        if not b.any() or b.sum() * 3 ** lvl * 2 > budget[0]:   # 잘게 나누면 삼각형이 3^lvl·2 배쯤
            break
        keep = np.nonzero(~b)[0]
        P2, T2 = subdivide(pts, tris[b], hh / 3 ** lvl)
        tris = np.vstack([tris[keep], T2]); pts = P2
        budget[0] -= len(T2)
        tn, ln = _measure(pts, tris, np.arange(len(keep), len(tris)), hh / 3 ** lvl, tmax, max_t, geo)
        t = np.r_[t[keep], tn]; leak = np.r_[leak[keep], ln]
        Mi = _incidence(pts, tris)
    leak2 = _smooth_mask(Mi, leak, _areas(pts, tris))   # 삼각형 한두 개짜리 이빨을 꼭짓점 다수결로 다듬기
    back = leak & ~leak2                                  # 회색에서 빠진 이빨 — 제 값(새는 광선)이 아니라 이웃 보통 자리 값으로
    if back.any() and (~leak2 & ~back).any():
        from scipy.spatial import cKDTree
        cen = pts[tris].mean(1); nn = tri_normals(pts, tris); w_ = 3 * hh; src = np.nonzero(~leak2 & ~back)[0]
        _, j = cKDTree(np.hstack([cen[src], nn[src] * w_])).query(np.hstack([cen[back], nn[back] * w_]))
        t[back] = t[src[j]]
    leak = leak2
    t = np.where(leak, np.nan, t)
    ok = ~np.isnan(t); ar = _areas(pts, tris)
    # 얇은 곳은 재는 간격² / 4 보다 작은 자리를 뺀다(삼각형 한두 개짜리 잡음 — 면이 맞닿은 실금 등)
    thin = [g for g in regions(pts, tris, t, ok & (t < tmin) & ~leak, "min", join=1.5 * hh) if g["area"] >= max(min_area, 0.25 * hh * hh)]
    # 두꺼운 곳은 재는 간격² × 4 보다 작은 자리를 뺀다 — 세운 모서리 끝(구가 두 끝면에 같이 걸리는 곳)에서 광선이 멀리 새는 잡음
    thick = [g for g in regions(pts, tris, t, ok & (t > tmax), "max", join=1.5 * hh) if g["area"] >= max(min_area, 4 * hh * hh)]
    wa = ar[ok]
    return {"pts": pts, "tris": tris, "t": t, "thin": thin, "thick": thick, "tmin": tmin, "tmax": tmax,
            "min": float(np.nanmin(t)) if ok.any() else float("nan"), "max": float(np.nanmax(t)) if ok.any() else float("nan"),
            "mean": float((t[ok] * wa).sum() / wa.sum()) if ok.any() else float("nan"),
            "h": hh, "edge_pct": round(100.0 * ar[leak].sum() / max(ar.sum(), 1e-12), 2), "nan_pct": round(100.0 * (1 - ar[ok].sum() / max(ar.sum(), 1e-12)) - 100.0 * ar[leak].sum() / max(ar.sum(), 1e-12), 2) if len(t) else 0.0}


def colors(t, tmin, tmax):
    """살두께 색: 기준보다 얇으면 빨강 · 기준 안은 노랑→초록→하늘 · 두꺼우면 파랑 · 모르는 곳 회색."""
    t = np.asarray(t, float); out = np.full((len(t), 3), 150, np.uint8)
    ok = ~np.isnan(t)
    s = np.clip((t - tmin) / max(tmax - tmin, 1e-9), 0, 1)
    ramp = np.array([[245, 200, 40], [60, 190, 80], [70, 170, 230]], float)   # 얇은 쪽 → 두꺼운 쪽(기준 안)
    seg = np.where(s < 0.5, 0, 1); f = np.where(s < 0.5, s * 2, (s - 0.5) * 2)
    rgb = ramp[seg] * (1 - f)[:, None] + ramp[seg + 1] * f[:, None]
    out[ok] = rgb[ok].astype(np.uint8)
    out[ok & (t < tmin)] = (215, 40, 40)
    out[ok & (t > tmax)] = (40, 60, 200)
    return out


def report_text(r, limit=8):
    lines = [f"살두께 {r['min']:.2f} ~ {r['max']:.2f} mm (평균 {r['mean']:.2f}) · 기준 {r['tmin']:g} ~ {r['tmax']:g} mm"]
    lines.append(f"얇은 곳 {len(r['thin'])}자리 · 두꺼운 곳 {len(r['thick'])}자리" + (f" · 모서리 띠(잴 수 없음, 회색) {r.get('edge_pct', 0)}%" if r.get("edge_pct") else "")
                 + (f" · 맞은편 없음 {r['nan_pct']}%" if r["nan_pct"] > 0.01 else ""))
    for k, g in enumerate(r["thin"][:limit]):
        lines.append(f"  얇음 {k + 1}: {g['t']:.2f} mm @ ({g['at'][0]}, {g['at'][1]}, {g['at'][2]}) · 넓이 {g['area']:.1f} mm²")
    for k, g in enumerate(r["thick"][:limit]):
        lines.append(f"  두꺼움 {k + 1}: {g['t']:.2f} mm @ ({g['at'][0]}, {g['at'][1]}, {g['at'][2]}) · 넓이 {g['area']:.1f} mm²")
    return "\n".join(lines)
