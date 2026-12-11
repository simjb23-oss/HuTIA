# 휴티아 블렌더식 메시 모델링(박철중 2026-12-11) — 블렌더의 「메시 추가 · 모디파이어 스택 · 스컬프트」를 휴티아 메시(점, 삼각형)로.
#   추가: cube · uv_sphere · ico_sphere · cylinder · cone · torus · plane_grid
#   모디파이어: subdivide(Loop/선형/Butterfly) · mirror · array · radial_array · solidify · decimate · smooth · displace · boolean · remesh(복셀)
#   스컬프트 붓: draw · inflate · smooth · flatten · pinch · grab (반지름 · 세기 · 부드러운 감쇠)
#   ModifierStack: [(이름, 값)] 차례로 적용(원본은 그대로 — 블렌더처럼 언제든 순서 · 값을 바꿔 다시 적용)
#   to_solid: 닫힌 메시 → cadquery 입체(꿰매기) — 곡면 설계 · 부품 작업으로 넘길 때. 실사 렌더링은 hutia_render(곽두팔).
import math
import numpy as np

# ───────── 공통 ─────────
def _poly(pts, tris):
    import hutia_vtk as vtk
    from vtkmodules.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray
    pd = vtk.vtkPolyData(); p = vtk.vtkPoints(); p.SetData(numpy_to_vtk(np.ascontiguousarray(pts, float), deep=True)); pd.SetPoints(p)
    t = np.asarray(tris, np.int64)
    cells = np.c_[np.full(len(t), 3, np.int64), t].ravel()
    ca = vtk.vtkCellArray(); ca.SetCells(len(t), numpy_to_vtkIdTypeArray(cells, deep=True)); pd.SetPolys(ca)
    return pd


def _unpoly(pd):
    import hutia_vtk as vtk
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from vtkmodules.vtkFiltersCore import vtkTriangleFilter
    tf = vtkTriangleFilter(); tf.SetInputData(pd); tf.PassLinesOff(); tf.PassVertsOff(); tf.Update(); o = tf.GetOutput()
    if o.GetNumberOfPoints() == 0:
        return np.zeros((0, 3)), np.zeros((0, 3), int)
    p = vtk_to_numpy(o.GetPoints().GetData()).astype(float)
    t = vtk_to_numpy(o.GetPolys().GetConnectivityArray()).reshape(-1, 3).astype(int)
    return p, t


def weld(pts, tris, tol=1e-6):
    q = np.round(np.asarray(pts, float) / tol).astype(np.int64)
    _, first, inv = np.unique(q, axis=0, return_index=True, return_inverse=True)
    inv = inv.ravel(); t = inv[np.asarray(tris)]
    t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 2] != t[:, 0])]
    return np.asarray(pts, float)[first], t


def compact(pts, tris):
    u, inv = np.unique(np.asarray(tris).ravel(), return_inverse=True)
    return np.asarray(pts, float)[u], inv.reshape(-1, 3)


def merge(*meshes):
    P, T, n = [], [], 0
    for p, t in meshes:
        P.append(p); T.append(np.asarray(t) + n); n += len(p)
    return np.vstack(P), np.vstack(T)


def vertex_normals(pts, tris):
    f = np.cross(pts[tris[:, 1]] - pts[tris[:, 0]], pts[tris[:, 2]] - pts[tris[:, 0]])   # 넓이 가중
    n = np.zeros_like(pts)
    for k in range(3):
        np.add.at(n, tris[:, k], f)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-30)


def volume(pts, tris):
    a, b, c = pts[tris[:, 0]], pts[tris[:, 1]], pts[tris[:, 2]]
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6)


def area(pts, tris):
    return float(0.5 * np.linalg.norm(np.cross(pts[tris[:, 1]] - pts[tris[:, 0]], pts[tris[:, 2]] - pts[tris[:, 0]]), axis=1).sum())


def boundary_edges(tris):
    e = np.sort(np.r_[tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]], axis=1)
    u, c = np.unique(e, axis=0, return_counts=True)
    return u[c == 1]


def _directed_boundary(tris):
    """경계 변(삼각형 방향 그대로) — 이웃이 없는 변."""
    d = np.r_[tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]]
    key = set(map(tuple, d.tolist()))
    return np.array([e for e in d.tolist() if (e[1], e[0]) not in key], int).reshape(-1, 2)


def _rot(axis, ang):
    a = np.asarray(axis, float); a = a / np.linalg.norm(a); c, s = math.cos(ang), math.sin(ang)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) * c + s * K + (1 - c) * np.outer(a, a)


# ───────── 메시 추가(블렌더 Add › Mesh) ─────────
def cube(size=2.0, center=(0, 0, 0)):
    h = size / 2
    p = np.array([[x, y, z] for z in (-h, h) for y in (-h, h) for x in (-h, h)], float) + center
    q = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    t = np.array([tr for a, b, c, d in q for tr in ((a, b, c), (a, c, d))])
    return p, t


def uv_sphere(r=1.0, seg=32, rings=16, center=(0, 0, 0)):
    P = [[0, 0, -r]]
    for i in range(1, rings):
        ph = -math.pi / 2 + math.pi * i / rings
        for j in range(seg):
            th = 2 * math.pi * j / seg
            P.append([r * math.cos(ph) * math.cos(th), r * math.cos(ph) * math.sin(th), r * math.sin(ph)])
    P.append([0, 0, r]); P = np.array(P) + center; top = len(P) - 1
    T = []
    for j in range(seg):
        T.append((0, 1 + (j + 1) % seg, 1 + j))
    for i in range(rings - 2):
        a0, b0 = 1 + i * seg, 1 + (i + 1) * seg
        for j in range(seg):
            j1 = (j + 1) % seg
            T += [(a0 + j, a0 + j1, b0 + j1), (a0 + j, b0 + j1, b0 + j)]
    a0 = 1 + (rings - 2) * seg
    for j in range(seg):
        T.append((a0 + j, a0 + (j + 1) % seg, top))
    return P, np.array(T)


def ico_sphere(r=1.0, level=2, center=(0, 0, 0)):
    g = (1 + 5 ** 0.5) / 2
    p = np.array([[-1, g, 0], [1, g, 0], [-1, -g, 0], [1, -g, 0], [0, -1, g], [0, 1, g], [0, -1, -g], [0, 1, -g],
                  [g, 0, -1], [g, 0, 1], [-g, 0, -1], [-g, 0, 1]], float)
    t = np.array([[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8],
                  [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]])
    if level:
        p, t = subdivide(p, t, level, "linear")
    p = p / np.linalg.norm(p, axis=1, keepdims=True) * r + center
    return p, t


def cylinder(r=1.0, h=2.0, seg=32, center=(0, 0, 0), r_top=None, cap=True):
    """원통(r_top 을 주면 원뿔대, 0 이면 원뿔). 축은 Z, 가운데가 center."""
    rt = r if r_top is None else r_top
    th = 2 * np.pi * np.arange(seg) / seg
    bot = np.c_[r * np.cos(th), r * np.sin(th), np.full(seg, -h / 2)]
    topp = np.c_[rt * np.cos(th), rt * np.sin(th), np.full(seg, h / 2)]
    P = [bot, topp]; T = []
    for j in range(seg):
        j1 = (j + 1) % seg
        T += [(j, j1, seg + j1), (j, seg + j1, seg + j)]
    if cap:
        P.append([[0, 0, -h / 2], [0, 0, h / 2]]); cb, ct = 2 * seg, 2 * seg + 1
        for j in range(seg):
            j1 = (j + 1) % seg
            T += [(cb, j1, j), (ct, seg + j, seg + j1)]
    p, t = np.vstack(P) + center, np.array(T)
    if rt == 0:
        p, t = weld(p, t, 1e-9)
    return p, t


def cone(r=1.0, h=2.0, seg=32, center=(0, 0, 0)):
    return cylinder(r, h, seg, center, r_top=0.0)


def torus(R=1.0, r=0.25, seg=48, ring=16, center=(0, 0, 0)):
    u = 2 * np.pi * np.arange(seg) / seg; v = 2 * np.pi * np.arange(ring) / ring
    U, V = np.meshgrid(u, v, indexing="ij")
    P = np.c_[((R + r * np.cos(V)) * np.cos(U)).ravel(), ((R + r * np.cos(V)) * np.sin(U)).ravel(), (r * np.sin(V)).ravel()] + center
    T = []
    for i in range(seg):
        for j in range(ring):
            a, b = i * ring + j, ((i + 1) % seg) * ring + j
            c, d = ((i + 1) % seg) * ring + (j + 1) % ring, i * ring + (j + 1) % ring
            T += [(a, b, c), (a, c, d)]
    return P, np.array(T)


def plane_grid(sx=2.0, sy=2.0, nx=10, ny=10, center=(0, 0, 0)):
    x = np.linspace(-sx / 2, sx / 2, nx + 1); y = np.linspace(-sy / 2, sy / 2, ny + 1)
    X, Y = np.meshgrid(x, y, indexing="ij"); P = np.c_[X.ravel(), Y.ravel(), np.zeros(X.size)] + center
    T = []
    for i in range(nx):
        for j in range(ny):
            a, b, c, d = i * (ny + 1) + j, (i + 1) * (ny + 1) + j, (i + 1) * (ny + 1) + j + 1, i * (ny + 1) + j + 1
            T += [(a, b, c), (a, c, d)]
    return P, np.array(T)


PRIMS = {"cube": cube, "uv_sphere": uv_sphere, "ico_sphere": ico_sphere, "cylinder": cylinder, "cone": cone, "torus": torus,
         "plane": plane_grid}


# ───────── 모디파이어 ─────────
def subdivide(pts, tris, levels=1, kind="loop"):
    """서브디비전 서피스. loop = 부드럽게(블렌더 Catmull-Clark 의 삼각형판) · linear = 모양 그대로 잘게 · butterfly = 점을 지나며 부드럽게."""
    from vtkmodules import vtkFiltersModeling as M
    if levels <= 0:
        return np.asarray(pts, float), np.asarray(tris)
    f = {"loop": M.vtkLoopSubdivisionFilter, "linear": M.vtkLinearSubdivisionFilter, "butterfly": M.vtkButterflySubdivisionFilter}[kind]()
    f.SetNumberOfSubdivisions(int(levels)); f.SetInputData(_poly(pts, tris)); f.Update()
    return _unpoly(f.GetOutput())


def mirror(pts, tris, axis="x", origin=0.0, merge_tol=1e-4, bisect=True):
    """대칭(블렌더 Mirror). bisect 면 반대쪽에 걸친 삼각형은 버리고(그 쪽 점은 거울면으로 붙임) 거울 복사본과 잇는다."""
    k = "xyz".index(axis); p = np.asarray(pts, float).copy(); t = np.asarray(tris)
    if bisect:
        side = p[:, k] - origin
        keep = ~(side[t] < -merge_tol).all(1)
        t = t[keep]; p[:, k] = np.where(side < 0, origin, p[:, k])
        p, t = compact(p, t)
    q = p.copy(); q[:, k] = 2 * origin - q[:, k]
    P, T = merge((p, t), (q, t[:, ::-1]))
    return weld(P, T, merge_tol)


def array(pts, tris, count=3, offset=(2.0, 0, 0), merge_tol=None):
    """배열(블렌더 Array, 일정 간격). merge_tol 을 주면 맞닿은 점을 붙인다."""
    off = np.asarray(offset, float)
    P, T = merge(*[(np.asarray(pts, float) + i * off, tris) for i in range(int(count))])
    return weld(P, T, merge_tol) if merge_tol else (P, T)


def radial_array(pts, tris, count=6, axis=(0, 0, 1), center=(0, 0, 0), angle=360.0):
    """원형 배열(블렌더 Array + Empty 회전)."""
    c = np.asarray(center, float); step = math.radians(angle) / (count if abs(angle - 360) < 1e-9 else max(count - 1, 1))
    return merge(*[((np.asarray(pts, float) - c) @ _rot(axis, i * step).T + c, tris) for i in range(int(count))])


def solidify(pts, tris, thickness=0.1, offset=-1.0, rim=True):
    """두께 주기(블렌더 Solidify): 면을 법선으로 띄운 안쪽 껍질 + 가장자리 테두리. offset -1 = 안쪽으로, 1 = 바깥, 0 = 양쪽 반씩."""
    p = np.asarray(pts, float); t = np.asarray(tris); n = vertex_normals(p, t)
    a = p + n * thickness * (offset + 1) / 2; b = p + n * thickness * (offset - 1) / 2
    N = len(p); P = np.vstack([a, b]); T = [t, t[:, ::-1] + N]
    if rim:
        e = _directed_boundary(t)
        if len(e):
            T.append(np.c_[e[:, 1], e[:, 0], e[:, 0] + N]); T.append(np.c_[e[:, 1], e[:, 0] + N, e[:, 1] + N])
    return P, np.vstack(T)


def decimate(pts, tris, ratio=0.5):
    """줄이기(블렌더 Decimate Collapse) — 삼각형을 ratio 만큼만 남긴다(모양 오차가 작은 쪽부터 접음)."""
    from vtkmodules.vtkFiltersCore import vtkQuadricDecimation
    f = vtkQuadricDecimation(); f.SetInputData(_poly(pts, tris)); f.SetTargetReduction(float(1 - ratio)); f.VolumePreservationOn(); f.Update()
    return _unpoly(f.GetOutput())


def smooth(pts, tris, iters=20, pass_band=0.1, keep_boundary=True):
    """부드럽게(블렌더 Smooth / Laplacian Smooth) — 줄어들지 않는 창 sinc 필터."""
    from vtkmodules.vtkFiltersCore import vtkWindowedSincPolyDataFilter
    f = vtkWindowedSincPolyDataFilter(); f.SetInputData(_poly(pts, tris)); f.SetNumberOfIterations(int(iters)); f.SetPassBand(pass_band)
    f.SetBoundarySmoothing(not keep_boundary); f.FeatureEdgeSmoothingOff(); f.NonManifoldSmoothingOn(); f.NormalizeCoordinatesOn(); f.Update()
    out = _unpoly(f.GetOutput())
    return out if len(out[1]) == len(tris) else (out[0], np.asarray(tris))


def displace(pts, tris, strength=0.1, scale=1.0, seed=0, fn=None):
    """변위(블렌더 Displace) — 점을 법선으로 밀기. fn(점들) → 값(-1~1) 을 주거나, 없으면 부드러운 잡음(사인 합)."""
    p = np.asarray(pts, float); n = vertex_normals(p, tris)
    if fn is None:
        rng = np.random.default_rng(seed); W = rng.normal(size=(6, 3)) / scale; ph = rng.uniform(0, 2 * np.pi, 6)
        v = np.sin(p @ W.T + ph).mean(1)
    else:
        v = np.asarray(fn(p), float)
    return p + n * (strength * v)[:, None], np.asarray(tris)


def boolean(A, B, op="union"):
    """불리언(블렌더 Boolean): union 합 · difference 빼기 · intersection 겹침. 닫힌 메시끼리만(열린 곳이 있으면 결과가 틀림)."""
    from vtkmodules.vtkFiltersGeneral import vtkBooleanOperationPolyDataFilter
    from vtkmodules.vtkFiltersCore import vtkCleanPolyData
    f = vtkBooleanOperationPolyDataFilter()
    {"union": f.SetOperationToUnion, "difference": f.SetOperationToDifference, "intersection": f.SetOperationToIntersection}[op]()
    for i, m in enumerate((A, B)):
        c = vtkCleanPolyData(); c.SetInputData(_poly(*subdivide(*m, 0))); c.Update(); f.SetInputData(i, c.GetOutput())
    f.SetTolerance(1e-6); f.Update()
    return weld(*_unpoly(f.GetOutput()), 1e-6)


def remesh(pts, tris, voxel=0.1):
    """복셀 다시 짜기(블렌더 Remesh Voxel) — 닫힌 메시를 고른 삼각형으로(구멍 · 겹침도 하나로 녹인다). 모서리는 voxel 만큼 둥글어진다."""
    import hutia_vtk as vtk
    from vtkmodules.vtkFiltersCore import vtkFlyingEdges3D
    from vtkmodules.vtkFiltersCore import vtkImplicitPolyDataDistance
    from vtkmodules.util.numpy_support import numpy_to_vtk
    p = np.asarray(pts, float); lo = p.min(0) - 2 * voxel; hi = p.max(0) + 2 * voxel
    dims = np.ceil((hi - lo) / voxel).astype(int) + 1
    if np.prod(dims) > 8e6:
        raise ValueError(f"복셀이 너무 많음({int(np.prod(dims))}) — voxel 을 키우세요")
    g = np.stack(np.meshgrid(*[lo[i] + voxel * np.arange(dims[i]) for i in range(3)], indexing="ij"), -1).reshape(-1, 3)
    d = vtkImplicitPolyDataDistance(); d.SetInput(_poly(p, tris))
    from vtkmodules.util.numpy_support import vtk_to_numpy
    out = vtk.vtkDoubleArray(); pts_v = vtk.vtkPoints(); pts_v.SetData(numpy_to_vtk(g, deep=True))
    d.FunctionValue(pts_v.GetData(), out)
    s = vtk_to_numpy(out)
    img = vtk.vtkImageData(); img.SetDimensions(*[int(x) for x in dims]); img.SetSpacing(voxel, voxel, voxel); img.SetOrigin(*lo)
    img.GetPointData().SetScalars(numpy_to_vtk(np.ascontiguousarray(s.reshape(dims).transpose(2, 1, 0).ravel()), deep=True))
    fe = vtkFlyingEdges3D(); fe.SetInputData(img); fe.SetValue(0, 0.0); fe.ComputeNormalsOff(); fe.Update()
    q, t = _unpoly(fe.GetOutput())
    q, t = weld(q, t, 1e-3 * voxel)
    if len(t) and volume(q, t) < 0:
        t = t[:, ::-1]
    return q, t


MODS = {"subdivide": subdivide, "mirror": mirror, "array": array, "radial_array": radial_array, "solidify": solidify,
        "decimate": decimate, "smooth": smooth, "displace": displace, "remesh": remesh}
MOD_NAMES = {"subdivide": "서브디비전", "mirror": "대칭", "array": "배열", "radial_array": "원형 배열", "solidify": "두께",
             "decimate": "줄이기", "smooth": "부드럽게", "displace": "변위", "remesh": "복셀 다시 짜기", "boolean": "불리언"}


class ModifierStack:
    """모디파이어 스택(블렌더처럼 위에서 아래로 적용, 원본은 안 바뀜). 켜고 끄기 · 순서 바꾸기 · 값 고치기 뒤 apply() 를 다시 부른다.
    불리언은 ("boolean", {"other": (점, 삼각형), "op": "difference"})."""

    def __init__(self, mods=None):
        self.mods = [list(m) + [True] if len(m) == 2 else list(m) for m in (mods or [])]   # [이름, 값, 켜짐]

    def add(self, name, **kw):
        if name not in MODS and name != "boolean":
            raise KeyError(f"모르는 모디파이어: {name}")
        self.mods.append([name, kw, True]); return self

    def move(self, i, j):
        self.mods.insert(j, self.mods.pop(i)); return self

    def toggle(self, i, on=None):
        self.mods[i][2] = (not self.mods[i][2]) if on is None else bool(on); return self

    def apply(self, pts, tris, log=None):
        p, t = np.asarray(pts, float), np.asarray(tris)
        for name, kw, on in self.mods:
            if not on:
                continue
            if name == "boolean":
                kw = dict(kw); p, t = boolean((p, t), kw.pop("other"), **kw)
            else:
                p, t = MODS[name](p, t, **kw)
            if log:
                log(f"{MOD_NAMES.get(name, name)}: 삼각형 {len(t)}")
        return p, t

    def text(self):
        return " → ".join(("" if on else "(끔)") + MOD_NAMES.get(n, n) for n, _, on in self.mods)


# ───────── 스컬프트(블렌더 Sculpt Mode 붓) ─────────
def _falloff(d, r, kind="smooth"):
    x = np.clip(d / r, 0, 1)
    if kind == "sharp":
        return (1 - x) ** 2
    if kind == "const":
        return (x < 1).astype(float)
    return 1 - x * x * (3 - 2 * x)       # smoothstep


def _neighbors(tris, n):
    e = np.r_[tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]]
    e = np.r_[e, e[:, ::-1]]
    from scipy.sparse import coo_matrix
    A = coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)).tocsr(); A.data[:] = 1
    return A


def sculpt(pts, tris, center, radius, strength=0.5, brush="draw", direction=None, falloff="smooth", invert=False):
    """붓 한 번 찍기. center 둘레 radius 안 점이 감쇠(가운데 1 → 가장자리 0)만큼 움직인다. 세기 단위는 radius 의 비율.
    draw 법선으로 쌓기 · inflate 점마다 자기 법선으로 부풀리기 · smooth 이웃 평균 · flatten 평균 평면으로 · pinch 가운데로 모으기 ·
    grab direction(벡터)만큼 끌기. invert 면 반대로(파기 · 오그리기)."""
    p = np.asarray(pts, float).copy(); t = np.asarray(tris); c = np.asarray(center, float)
    d = np.linalg.norm(p - c, axis=1); sel = d < radius
    if not sel.any():
        return p, t
    w = _falloff(d[sel], radius, falloff) * strength * (-1 if invert else 1)
    if brush in ("draw", "inflate", "flatten"):
        n = vertex_normals(p, t)
    if brush == "draw":
        nn = n[sel] * _falloff(d[sel], radius, falloff)[:, None]; na = nn.sum(0); na /= max(np.linalg.norm(na), 1e-30)
        p[sel] += np.outer(w * radius * 0.2, na)
    elif brush == "inflate":
        p[sel] += n[sel] * (w * radius * 0.2)[:, None]
    elif brush == "smooth":
        A = _neighbors(t, len(p)); deg = np.asarray(A.sum(1)).ravel()
        avg = (A @ p) / np.maximum(deg, 1)[:, None]
        p[sel] += (avg[sel] - p[sel]) * np.clip(np.abs(w), 0, 1)[:, None]
    elif brush == "flatten":
        q = p[sel]; cen = np.average(q, axis=0, weights=np.abs(w) + 1e-12)
        nn = n[sel].mean(0); nn /= max(np.linalg.norm(nn), 1e-30)
        h = (q - cen) @ nn
        p[sel] -= np.outer(h * np.clip(w, -1, 1), nn)
    elif brush == "pinch":
        p[sel] += (c - p[sel]) * (np.clip(w, -1, 1) * 0.5)[:, None]
    elif brush == "grab":
        p[sel] += np.outer(_falloff(d[sel], radius, falloff), np.asarray(direction, float)) * (-1 if invert else 1)
    else:
        raise KeyError(f"모르는 붓: {brush}")
    return p, t


def stroke(pts, tris, path, radius, strength=0.3, brush="draw", spacing=0.25, **kw):
    """붓 긋기: path(점 여럿)를 따라 radius·spacing 간격으로 찍는다."""
    path = np.asarray(path, float); p = np.asarray(pts, float)
    pos = [path[0]]
    for a, b in zip(path[:-1], path[1:]):
        L = np.linalg.norm(b - a); k = max(1, int(L / (radius * spacing)))
        pos += [a + (b - a) * (i / k) for i in range(1, k + 1)]
    for c in pos:
        p, tris = sculpt(p, tris, c, radius, strength, brush, **kw)
    return p, tris


# ───────── 휴티아로 넘기기 ─────────
def pieces(pts, tris):
    """이어진 덩어리마다 삼각형 번호."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    t = np.asarray(tris); n = len(pts)
    e = np.r_[t[:, [0, 1]], t[:, [1, 2]]]
    _, lab = connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)), directed=False)
    tl = lab[t[:, 0]]
    return [np.where(tl == k)[0] for k in np.unique(tl)]


def to_solid(pts, tris, tol=1e-6):
    """닫힌 메시 → cadquery 입체. 덩어리가 여럿이면(배열 · 두께로 생긴 속 껍질) 바깥 껍질은 입체, 뒤집힌 속 껍질은 그 입체에서 뺀다."""
    import cadquery as cq
    P = pieces(pts, tris)
    if len(P) == 1:
        return _one_solid(pts, tris, tol)
    outs, holes = [], []
    for T in P:
        (holes if volume(pts, np.asarray(tris)[T]) < 0 else outs).append(T)
    sol = [_one_solid(pts, np.asarray(tris)[T], tol) for T in outs]
    for T in holes:
        h = _one_solid(pts, np.asarray(tris)[T][:, ::-1], tol); c = h.Center()
        k = next((i for i, s in enumerate(sol) if s.isInside(c)), None)
        if k is not None:
            sol[k] = sol[k].cut(h)
    return sol[0] if len(sol) == 1 else cq.Compound.makeCompound(sol)


def _one_solid(pts, tris, tol=1e-6):
    """닫힌 메시 → cadquery 입체(삼각형 면을 꿰맴). 삼각형이 많으면 느리니 decimate 뒤에(2만 개 아래 권장)."""
    import cadquery as cq
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Sewing, BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakeSolid
    from OCP.gp import gp_Pnt
    from OCP.TopoDS import TopoDS
    from OCP.TopAbs import TopAbs_SHELL
    from OCP.TopExp import TopExp_Explorer
    sew = BRepBuilderAPI_Sewing(tol)
    for a, b, c in np.asarray(tris):
        pg = BRepBuilderAPI_MakePolygon(gp_Pnt(*pts[a]), gp_Pnt(*pts[b]), gp_Pnt(*pts[c]), True)
        sew.Add(BRepBuilderAPI_MakeFace(pg.Wire(), True).Face())
    sew.Perform()
    ex = TopExp_Explorer(sew.SewedShape(), TopAbs_SHELL)
    if not ex.More():
        raise ValueError("꿰매기 실패 — 닫힌 메시가 아님")
    s = cq.Solid(BRepBuilderAPI_MakeSolid(TopoDS.Shell_s(ex.Current())).Solid())
    if s.Volume() < 0:
        s = cq.Solid(s.wrapped.Reversed())
    return s


def from_shape(shape, tol=0.05, ang=0.2):
    """cadquery 모양 → 메시(스컬프트 · 모디파이어 시작점)."""
    v, f = shape.tessellate(tol, ang)
    return weld(np.array([x.toTuple() for x in v]), np.array(f), 1e-6)
