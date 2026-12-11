"""hutia_rev_mesh — 역설계용 점군 · STL 정리.

주고받는 모양: pts (N,3) float64, tris (M,3) int64.
numpy · scipy 만 씁니다.

    read_stl(path)                    -> pts, tris
    write_stl(path, pts, tris)        -> None (binary 기본, ascii=True 가능)
    denoise(pts, k, std_ratio)        -> pts_clean, keep_mask, report
    boundary_loops(tris)              -> [정점 번호 고리, ...]
    fill_holes(pts, tris, max_len)    -> pts, tris, report (경계 고리 수 전/후)
    decimate(pts, tris, ratio|target) -> pts, tris, report (모양 차이 mm)
    voxel_down(pts, voxel)            -> pts_down, report
    mesh_deviation(src_pts, pts, tris)-> 점마다 메시까지 거리(mm)
"""
from __future__ import annotations

import struct
from collections import defaultdict

import numpy as np
from scipy.spatial import cKDTree

__all__ = [
    "read_stl", "write_stl", "merge_vertices", "clean_mesh", "denoise",
    "boundary_edges", "boundary_loops", "fill_holes", "decimate",
    "voxel_down", "mesh_deviation", "point_triangle_distance", "mesh_stats",
]


# ---------------------------------------------------------------- STL 읽기 · 쓰기

def read_stl(path, merge_tol=1e-6):
    """STL(binary · ascii)을 읽어 겹친 정점을 합친 pts, tris 를 돌려줍니다."""
    with open(path, "rb") as f:
        data = f.read()
    tri_xyz = None
    if len(data) >= 84:
        n = struct.unpack_from("<I", data, 80)[0]
        if 84 + n * 50 == len(data):
            rec = np.frombuffer(data, dtype=np.dtype([
                ("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]),
                count=n, offset=84)
            tri_xyz = rec["v"].astype(np.float64)
    if tri_xyz is None:
        vs = []
        for line in data.decode("utf-8", "ignore").splitlines():
            s = line.strip().split()
            if len(s) == 4 and s[0].lower() == "vertex":
                vs.append([float(s[1]), float(s[2]), float(s[3])])
        if len(vs) % 3:
            raise ValueError(f"STL 정점 수가 3의 배수가 아님: {path}")
        tri_xyz = np.asarray(vs, dtype=np.float64).reshape(-1, 3, 3)
    pts, tris = merge_vertices(tri_xyz.reshape(-1, 3),
                               np.arange(len(tri_xyz) * 3).reshape(-1, 3),
                               tol=merge_tol)
    return clean_mesh(pts, tris)


def write_stl(path, pts, tris, ascii=False, name="hutia"):
    pts = np.asarray(pts, dtype=np.float64)
    tris = np.asarray(tris, dtype=np.int64)
    v = pts[tris]
    nrm = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
    ln = np.linalg.norm(nrm, axis=1, keepdims=True)
    nrm = np.divide(nrm, ln, out=np.zeros_like(nrm), where=ln > 0)
    if ascii:
        with open(path, "w", encoding="ascii") as f:
            f.write(f"solid {name}\n")
            for n_, t in zip(nrm, v):
                f.write(f" facet normal {n_[0]:.6e} {n_[1]:.6e} {n_[2]:.6e}\n  outer loop\n")
                for p in t:
                    f.write(f"   vertex {p[0]:.6e} {p[1]:.6e} {p[2]:.6e}\n")
                f.write("  endloop\n endfacet\n")
            f.write(f"endsolid {name}\n")
        return
    rec = np.zeros(len(tris), dtype=np.dtype([
        ("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    rec["n"] = nrm
    rec["v"] = v
    with open(path, "wb") as f:
        f.write(name.encode("ascii", "ignore")[:80].ljust(80, b"\0"))
        f.write(struct.pack("<I", len(tris)))
        f.write(rec.tobytes())


# ---------------------------------------------------------------- 메시 손질

def merge_vertices(pts, tris, tol=1e-6):
    """tol 격자로 같은 자리 정점을 하나로 합칩니다."""
    pts = np.asarray(pts, dtype=np.float64)
    key = np.round(pts / tol).astype(np.int64)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    inv = inv.reshape(-1)
    return pts[first], inv[np.asarray(tris, dtype=np.int64)]


def clean_mesh(pts, tris):
    """찌그러진(정점 겹친) · 중복 삼각형과 안 쓰는 정점을 뺍니다."""
    tris = np.asarray(tris, dtype=np.int64).reshape(-1, 3)
    ok = (tris[:, 0] != tris[:, 1]) & (tris[:, 1] != tris[:, 2]) & (tris[:, 0] != tris[:, 2])
    tris = tris[ok]
    if len(tris):
        _, idx = np.unique(np.sort(tris, axis=1), axis=0, return_index=True)
        tris = tris[np.sort(idx)]
    used = np.unique(tris)
    remap = -np.ones(len(pts), dtype=np.int64)
    remap[used] = np.arange(len(used))
    return np.asarray(pts, dtype=np.float64)[used], remap[tris]


def mesh_stats(pts, tris):
    loops = boundary_loops(tris)
    v = pts[tris]
    area = 0.5 * np.linalg.norm(np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]), axis=1).sum()
    return {"points": int(len(pts)), "triangles": int(len(tris)),
            "boundary_loops": len(loops), "area_mm2": float(area)}


# ---------------------------------------------------------------- 잡음 거르기

def denoise(pts, k=12, std_ratio=2.5, radius=None, min_neighbors=3):
    """이웃 거리로 튀는 점을 뺍니다.

    기본: 점마다 가까운 k 개까지의 평균 거리 d 를 재고,
          d > median(d) + std_ratio * 1.4826 * MAD(d) 이면 튀는 점.
    radius 를 주면: 반지름 안 이웃이 min_neighbors 보다 적은 점도 뺍니다.
    """
    pts = np.asarray(pts, dtype=np.float64)
    n = len(pts)
    if n <= k:
        return pts.copy(), np.ones(n, bool), {"before": n, "after": n, "removed": 0}
    tree = cKDTree(pts)
    dist, _ = tree.query(pts, k=k + 1)
    d = dist[:, 1:].mean(axis=1)
    med = np.median(d)
    mad = np.median(np.abs(d - med)) * 1.4826
    thr = med + std_ratio * max(mad, 1e-12)
    keep = d <= thr
    if radius is not None:
        cnt = np.array([len(c) - 1 for c in tree.query_ball_point(pts, r=radius)])
        keep &= cnt >= min_neighbors
    rep = {"before": n, "after": int(keep.sum()), "removed": int((~keep).sum()),
           "threshold_mm": float(thr), "median_spacing_mm": float(med)}
    return pts[keep], keep, rep


# ---------------------------------------------------------------- 경계 · 구멍

def boundary_edges(tris):
    """한 삼각형에만 쓰인 방향 모서리 (a→b, 삼각형 감김 방향) 를 돌려줍니다."""
    tris = np.asarray(tris, dtype=np.int64)
    e = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
    s = np.sort(e, axis=1)
    _, inv, cnt = np.unique(s, axis=0, return_inverse=True, return_counts=True)
    return e[cnt[inv.reshape(-1)] == 1]


def boundary_loops(tris):
    """경계 모서리를 이어 닫힌 고리(정점 번호 목록)로 돌려줍니다."""
    be = boundary_edges(tris)
    nxt = defaultdict(list)
    for a, b in be:
        nxt[int(a)].append(int(b))
    loops = []
    while nxt:
        start = next(iter(nxt))
        loop = [start]
        cur = start
        while True:
            outs = nxt.get(cur)
            if not outs:
                break
            b = outs.pop()
            if not outs:
                del nxt[cur]
            if b == start:
                break
            loop.append(b)
            cur = b
            if len(loop) > len(be) + 1:
                break
        loops.append(loop)
    return loops


def fill_holes(pts, tris, max_len=None, max_edges=None):
    """경계 고리를 메웁니다(가운데 점 + 부채꼴, 1회 고르게 다듬기).

    max_len: 고리 둘레(mm)가 이보다 길면 남깁니다(바깥 가장자리 보호).
    max_edges: 고리 모서리 수가 이보다 많으면 남깁니다.
    report: loops_before, loops_after, filled, added_points, added_triangles
    """
    pts = np.asarray(pts, dtype=np.float64)
    tris = np.asarray(tris, dtype=np.int64)
    loops = boundary_loops(tris)
    new_pts = [pts]
    new_tris = [tris]
    nid = len(pts)
    filled = 0
    added_tris = 0
    for loop in loops:
        L = np.asarray(loop)
        if len(L) < 3:
            continue
        ring = pts[L]
        perim = np.linalg.norm(np.roll(ring, -1, axis=0) - ring, axis=1).sum()
        if max_len is not None and perim > max_len:
            continue
        if max_edges is not None and len(L) > max_edges:
            continue
        if len(L) == 3:
            # 경계 감김 a→b 의 반대로 붙입니다.
            new_tris.append(np.array([[L[0], L[2], L[1]]]))
            added_tris += 1
        else:
            c = ring.mean(axis=0)
            new_pts.append(c[None])
            a = L
            b = np.roll(L, -1)
            new_tris.append(np.stack([b, a, np.full(len(L), nid)], axis=1))
            added_tris += len(L)
            nid += 1
        filled += 1
    pts2 = np.concatenate(new_pts)
    tris2 = np.concatenate(new_tris)
    after = len(boundary_loops(tris2))
    rep = {"loops_before": len(loops), "loops_after": after, "filled": filled,
           "added_points": int(len(pts2) - len(pts)), "added_triangles": int(added_tris)}
    return pts2, tris2, rep


# ---------------------------------------------------------------- 거리

def point_triangle_distance(p, a, b, c):
    """점 p(N,3) 과 삼각형 (a,b,c)(N,3) 사이 최단 거리 (Ericson 방식, 벡터화)."""
    ab = b - a; ac = c - a; ap = p - a
    d1 = (ab * ap).sum(1); d2 = (ac * ap).sum(1)
    bp = p - b; d3 = (ab * bp).sum(1); d4 = (ac * bp).sum(1)
    cp = p - c; d5 = (ab * cp).sum(1); d6 = (ac * cp).sum(1)
    va = d3 * d6 - d5 * d4; vb = d5 * d2 - d1 * d6; vc = d1 * d4 - d3 * d2
    eps = 1e-30
    denom = va + vb + vc
    v = vb / np.where(np.abs(denom) < eps, eps, denom)
    w = vc / np.where(np.abs(denom) < eps, eps, denom)
    q = a + ab * v[:, None] + ac * w[:, None]  # 면 안
    # 모서리 · 꼭짓점 영역
    def seg(p0, p1):
        d = p1 - p0
        t = np.clip(((p - p0) * d).sum(1) / np.maximum((d * d).sum(1), eps), 0, 1)
        return p0 + d * t[:, None]
    outside = (va <= 0) | (vb <= 0) | (vc <= 0)
    if outside.any():
        cands = np.stack([seg(a, b), seg(b, c), seg(c, a)])
        dd = np.linalg.norm(cands - p[None], axis=2)
        best = cands[dd.argmin(0), np.arange(len(p))]
        q = np.where(outside[:, None], best, q)
    return np.linalg.norm(p - q, axis=1)


def mesh_deviation(src_pts, pts, tris, k=16):
    """src_pts 각 점에서 메시(pts, tris) 표면까지 거리(mm)."""
    src_pts = np.asarray(src_pts, dtype=np.float64)
    v = pts[tris]
    cen = v.mean(axis=1)
    k = min(k, len(tris))
    _, idx = cKDTree(cen).query(src_pts, k=k)
    idx = idx.reshape(len(src_pts), -1)
    best = np.full(len(src_pts), np.inf)
    for j in range(idx.shape[1]):
        t = v[idx[:, j]]
        best = np.minimum(best, point_triangle_distance(src_pts, t[:, 0], t[:, 1], t[:, 2]))
    return best


# ---------------------------------------------------------------- 줄이기

def _cluster(pts, tris, cell):
    key = np.floor((pts - pts.min(0)) / cell).astype(np.int64)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    m = inv.max() + 1
    # 칸마다 대표점: 칸 안 정점 평균
    rep = np.zeros((m, 3)); cnt = np.zeros(m)
    np.add.at(rep, inv, pts); np.add.at(cnt, inv, 1)
    rep /= cnt[:, None]
    return clean_mesh(rep, inv[tris])


def decimate(pts, tris, ratio=0.25, target=None, iters=30, measure=True):
    """삼각형 수를 줄입니다(정점 격자 묶기, 칸 크기를 이분 탐색으로 맞춤).

    ratio: 남길 삼각형 비율(0~1), target 을 주면 그 수에 맞춥니다.
    report: tris_before, tris_after, cell_mm, max_dev_mm, mean_dev_mm
            (원본 정점 → 줄인 면, 줄인 정점 → 원본 면 양쪽 중 큰 값)
    """
    pts = np.asarray(pts, dtype=np.float64)
    tris = np.asarray(tris, dtype=np.int64)
    n0 = len(tris)
    goal = int(target if target is not None else max(4, round(n0 * ratio)))
    if goal >= n0:
        return pts.copy(), tris.copy(), {"tris_before": n0, "tris_after": n0,
                                         "cell_mm": 0.0, "max_dev_mm": 0.0, "mean_dev_mm": 0.0}
    e = pts[tris[:, 1]] - pts[tris[:, 0]]
    lo = float(np.median(np.linalg.norm(e, axis=1))) * 0.5
    hi = float(np.ptp(pts, axis=0).max())
    best = None
    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        p2, t2 = _cluster(pts, tris, mid)
        if len(t2) > goal:
            lo = mid
        else:
            hi = mid
            best = (p2, t2, mid)
        if best is not None and abs(len(best[1]) - goal) <= max(2, goal * 0.02):
            break
    if best is None:
        p2, t2 = _cluster(pts, tris, hi)
        best = (p2, t2, hi)
    p2, t2, cell = best
    rep = {"tris_before": n0, "tris_after": int(len(t2)), "cell_mm": float(cell)}
    if measure and len(t2):
        d1 = mesh_deviation(pts, p2, t2)
        d2 = mesh_deviation(p2, pts, tris)
        rep["max_dev_mm"] = float(max(d1.max(), d2.max()))
        rep["mean_dev_mm"] = float(d1.mean())
    return p2, t2, rep


def voxel_down(pts, voxel):
    """voxel(mm) 칸마다 점 평균 하나로 줄입니다."""
    pts = np.asarray(pts, dtype=np.float64)
    key = np.floor((pts - pts.min(0)) / voxel).astype(np.int64)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    m = inv.max() + 1
    out = np.zeros((m, 3)); cnt = np.zeros(m)
    np.add.at(out, inv, pts); np.add.at(cnt, inv, 1)
    out /= cnt[:, None]
    return out, {"before": int(len(pts)), "after": int(m), "voxel_mm": float(voxel)}
