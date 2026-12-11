# 화면 삼각형 캐시(박철중 2026-12-11, 곽두팔 가전 대기열 ② 「65부품 조립 2초 안에 열기」)
# 왜: 화면에 그릴 삼각형을 면마다 f.tessellate(파이썬 고리)로 만들어, H410 조립(면 1.4만 개짜리 묶음 포함)은 그리기만 100초 넘게 걸렸다.
# 무엇을:
#   · 처음: BRepMesh 를 모양 전체에 한 번(병렬) 돌리고, 면마다 삼각형을 numpy 로 모은다(파이썬 고리는 점 · 삼각형 읽기만).
#   · 결과(점 · 삼각형 · 면 번호 · 법선)를 모양 지문(면 수 · 상자 · 꼭짓점 몇 개 · 품질값)으로 메모리 + 디스크(.npz)에 둔다.
#   · 다음: 지문이 같으면 .npz 를 읽어 numpy → VTK 로 바로(삼각형 만들기 · 법선 계산 없음).
# 결과 모양은 원래 hutia_options._poly_faces 와 같다: (vtkPolyData(점 법선 · 셀 "face" 배열), 면 목록).
# 끼우기: install(app) — app._poly_faces 만 바꾼다(남의 파일은 고치지 않음). 끄기: app.opt["disp_cache"] = False.
import hashlib
import math
import os
import time

import numpy as np

VER = "disp-1"
_MEM = {}            # 지문 → (pts, tris, fid, nrm)
STATS = {"hit_mem": 0, "hit_disk": 0, "miss": 0, "last_s": 0.0}


def cache_dir():
    for root in (os.environ.get("LOCALAPPDATA"), os.path.join(os.path.expanduser("~"), ".hutia")):
        if not root:
            continue
        d = os.path.join(root, "hutia_cache", "disp")
        try:
            os.makedirs(d, exist_ok=True)
            return d
        except OSError:
            continue
    return None


class LazyShapes(list):
    """면 · 모서리 목록을 처음 쓸 때 만든다(큰 묶음에서 cq 목록 만들기 0.3~0.5초 → 고를 때만). list 처럼 쓴다."""

    def __init__(self, fn):
        super().__init__(); self._fn = fn; self._done = False

    def _fill(self):
        if not self._done:
            self._done = True; super().extend(self._fn())

    def __len__(self):
        self._fill(); return super().__len__()

    def __getitem__(self, i):
        self._fill(); return super().__getitem__(i)

    def __iter__(self):
        self._fill(); return super().__iter__()

    def __reversed__(self):
        self._fill(); return super().__reversed__()

    def __bool__(self):
        self._fill(); return super().__len__() > 0

    def __contains__(self, x):
        self._fill(); return super().__contains__(x)

    def index(self, *a):
        self._fill(); return super().index(*a)

    def count(self, x):
        self._fill(); return super().count(x)


def _count(shape, kind):
    from OCP.TopTools import TopTools_IndexedMapOfShape
    from OCP.TopExp import TopExp
    m = TopTools_IndexedMapOfShape(); TopExp.MapShapes_s(shape.wrapped, kind, m)
    return m.Extent()


def fingerprint(shape, faces, sag, ang):
    """모양 지문 — 면 수 · 경계 상자 · 꼭짓점 앞 64 개 좌표 · 품질값. 같은 STEP 부품을 같은 자리에 놓으면 같다(자리가 바뀌면 상자 · 좌표가 바뀜)."""
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    box = Bnd_Box(); BRepBndLib.Add_s(shape.wrapped, box, False)   # 삼각형을 안 써야 메시 전후 같은 값
    bb = type("B", (), dict(zip(("xmin", "ymin", "zmin", "xmax", "ymax", "zmax"), box.Get())))
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_VERTEX
    from OCP.TopoDS import TopoDS
    from OCP.BRep import BRep_Tool
    ex = TopExp_Explorer(shape.wrapped, TopAbs_VERTEX); co = []
    while ex.More() and len(co) < 256:      # 앞쪽 꼭짓점 256 개만(cq 로 감싸지 않음 — 큰 묶음에서 0.4초 → 0)
        co.append(BRep_Tool.Pnt_s(TopoDS.Vertex_s(ex.Current())).Coord()); ex.Next()
    co = np.array(co, float).round(5)
    h = hashlib.sha1()
    h.update(f"{VER}|{len(faces)}|{sag:.6g}|{ang:.6g}|".encode())
    h.update(np.round([bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax], 5).tobytes())
    h.update(co.tobytes())
    return h.hexdigest()[:24]


def mesh_faces(shape, faces, sag, ang):
    """모양 전체를 BRepMesh 로 한 번(병렬) → 면마다 삼각형 numpy. → (점, 삼각형, 면 번호)"""
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.BRep import BRep_Tool
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopAbs import TopAbs_REVERSED
    BRepMesh_IncrementalMesh(shape.wrapped, sag, False, ang, True)
    P, T, F, base = [], [], [], 0
    for i, f in enumerate(faces):
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(f.wrapped, loc)
        if tri is None:
            continue
        tr = loc.Transformation()
        n, m = tri.NbNodes(), tri.NbTriangles()
        if loc.IsIdentity():
            p = np.array([tri.Node(j).Coord() for j in range(1, n + 1)], float)
        else:
            p = np.array([tri.Node(j).Transformed(tr).Coord() for j in range(1, n + 1)], float)
        t = np.array([tri.Triangle(j).Get() for j in range(1, m + 1)], np.int64) - 1
        if f.wrapped.Orientation() == TopAbs_REVERSED:
            t = t[:, [0, 2, 1]]
        P.append(p); T.append(t + base); F.append(np.full(m, i, np.int32)); base += n
    if not P:
        return np.zeros((0, 3)), np.zeros((0, 3), np.int64), np.zeros(0, np.int32)
    return np.vstack(P), np.vstack(T), np.concatenate(F)


def _to_vtk(pts, tris, fid, nrm=None):
    import hutia_vtk as vtk
    from vtkmodules.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray
    pd = vtk.vtkPolyData()
    p = vtk.vtkPoints(); p.SetData(numpy_to_vtk(np.ascontiguousarray(pts, np.float32), deep=True)); pd.SetPoints(p)
    cells = np.c_[np.full(len(tris), 3, np.int64), np.asarray(tris, np.int64)].ravel()
    ca = vtk.vtkCellArray(); ca.SetCells(len(tris), numpy_to_vtkIdTypeArray(cells, deep=True)); pd.SetPolys(ca)
    fa = numpy_to_vtk(np.ascontiguousarray(fid, np.int32), deep=True, array_type=vtk.VTK_INT); fa.SetName("face")
    pd.GetCellData().AddArray(fa)
    if nrm is not None:
        na = numpy_to_vtk(np.ascontiguousarray(nrm, np.float32), deep=True); na.SetName("Normals"); pd.GetPointData().SetNormals(na)
    return pd


def _normals(pd):
    """원래 길과 같은 법선(나누지 않음 · 방향 맞춤) — 결과 polydata 와 (점, 삼각형, 면 번호, 법선) numpy."""
    import hutia_vtk as vtk
    from vtkmodules.util.numpy_support import vtk_to_numpy
    n = vtk.vtkPolyDataNormals(); n.SetInputData(pd); n.SplittingOff(); n.ConsistencyOn(); n.Update()
    o = n.GetOutput()
    pts = vtk_to_numpy(o.GetPoints().GetData()).astype(np.float32)
    tris = vtk_to_numpy(o.GetPolys().GetConnectivityArray()).reshape(-1, 3).astype(np.int32)
    fid = vtk_to_numpy(o.GetCellData().GetArray("face")).astype(np.int32)
    nrm = vtk_to_numpy(o.GetPointData().GetNormals()).astype(np.float32)
    return o, (pts, tris, fid, nrm)


def poly_faces(solid, sag=0.05, ang=0.2, use_disk=True):
    """hutia_options._poly_faces 와 같은 결과(빠른 길 + 캐시). solid = cq.Workplane."""
    t0 = time.time()
    from OCP.TopAbs import TopAbs_FACE
    sh = solid.val()
    faces = LazyShapes(sh.Faces)
    key = fingerprint(sh, range(_count(sh, TopAbs_FACE)), sag, ang)
    arr = _MEM.get(key)
    if arr is not None:
        STATS["hit_mem"] += 1
    else:
        d = cache_dir() if use_disk else None
        fn = os.path.join(d, key + ".npz") if d else None
        if fn and os.path.exists(fn):
            try:
                z = np.load(fn)
                arr = (z["pts"], z["tris"], z["fid"], z["nrm"])
                STATS["hit_disk"] += 1
            except Exception:
                arr = None
        if arr is None:
            STATS["miss"] += 1
            p, t, f = mesh_faces(sh, faces, sag, ang)
            _, arr = _normals(_to_vtk(p, t, f))
            if fn:
                try:
                    tmp = fn + ".tmp.npz"
                    np.savez(tmp, pts=arr[0], tris=arr[1], fid=arr[2], nrm=arr[3])
                    os.replace(tmp, fn)
                except OSError:
                    pass
        if len(_MEM) > 400:
            _MEM.clear()
        _MEM[key] = arr
    pd = _to_vtk(*arr)
    STATS["last_s"] = time.time() - t0
    return pd, faces


# ───────── 모서리 선(캐시) ─────────
def _edge_lines(edges):
    """모서리마다 점 몇 개(직선 2 · 나머지 25, 매개변수 고르게) → (점, 셀마다 점 수)."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    P, N = [], []
    for e in edges:
        c = BRepAdaptor_Curve(e.wrapped); a, b = c.FirstParameter(), c.LastParameter()
        n = 1 if e.geomType() == "LINE" else 24
        P.extend(c.Value(a + (b - a) * k / n).Coord() for k in range(n + 1)); N.append(n + 1)
    return np.array(P, np.float32).reshape(-1, 3), np.array(N, np.int64)


def _lines_vtk(pts, counts):
    import hutia_vtk as vtk
    from vtkmodules.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray
    pd = vtk.vtkPolyData()
    p = vtk.vtkPoints(); p.SetData(numpy_to_vtk(np.ascontiguousarray(pts, np.float32), deep=True)); pd.SetPoints(p)
    starts = np.r_[0, np.cumsum(counts)[:-1]]
    ids = np.arange(int(counts.sum()), dtype=np.int64)
    cells = np.insert(ids, np.repeat(starts, 1), counts) if len(counts) else np.zeros(0, np.int64)
    ca = vtk.vtkCellArray(); ca.SetCells(len(counts), numpy_to_vtkIdTypeArray(np.ascontiguousarray(cells, np.int64), deep=True)); pd.SetLines(ca)
    return pd


def poly_edges(solid, use_disk=True):
    """hutia_app._poly_edges 와 같은 결과(모서리마다 선 셀 하나, 셀 번호 = 모서리 번호) — 캐시 길."""
    from OCP.TopAbs import TopAbs_EDGE
    sh = solid.val(); edges = LazyShapes(sh.Edges)
    key = "E" + fingerprint(sh, range(_count(sh, TopAbs_EDGE)), 0, 0)
    arr = _MEM.get(key)
    if arr is None:
        d = cache_dir() if use_disk else None
        fn = os.path.join(d, key + ".npz") if d else None
        if fn and os.path.exists(fn):
            try:
                z = np.load(fn); arr = (z["pts"], z["counts"])
            except Exception:
                arr = None
        if arr is None:
            arr = _edge_lines(edges)
            if fn:
                try:
                    tmp = fn + ".tmp.npz"; np.savez(tmp, pts=arr[0], counts=arr[1]); os.replace(tmp, fn)
                except OSError:
                    pass
        _MEM[key] = arr
    return _lines_vtk(*arr), edges


def install(app):
    """app._poly_faces 를 캐시 길로 바꾼다(옵션 sag · ang 그대로). 실패하면 원래 길로."""
    orig = getattr(app, "_poly_faces", None)
    if orig is None or getattr(app, "_dispcache_on", False):
        return
    app._dispcache_on = True

    def pf(solid):
        opt = getattr(app, "opt", {}) or {}
        if opt.get("disp_cache", True) is False:
            return orig(solid)
        try:
            return poly_faces(solid, float(opt.get("sag", 0.05)), float(opt.get("ang", 0.2)))
        except Exception:
            import traceback; traceback.print_exc()
            return orig(solid)
    app._poly_faces = pf
    orig_e = getattr(app, "_poly_edges", None)

    def pe(solid):
        if (getattr(app, "opt", {}) or {}).get("disp_cache", True) is False or orig_e is None:
            return orig_e(solid)
        try:
            return poly_edges(solid)
        except Exception:
            import traceback; traceback.print_exc()
            return orig_e(solid)
    if orig_e is not None:
        app._poly_edges = pe


# ───────── 빠른 놓기(자리) — 기하를 베끼지 않고 OCC 자리(Location)만 붙인다 ─────────
def placed_fast(part, solid):
    """hutia_model.placed 와 같은 자리(rx → ry → rz → 옮김)인데 모양을 복사하지 않는다(면 1.4만 개 묶음 0.9초 → 0).
    결과는 같은 모양 + 자리라 부피 · 내보내기 · 불리언 · 면 고르기 모두 같다."""
    import cadquery as cq
    from OCP.gp import gp_Trsf, gp_Ax1, gp_Pnt, gp_Dir, gp_Vec
    pl = part["placement"]
    if solid is None:
        return None
    T = gp_Trsf()
    for key, ax in (("rx", (1, 0, 0)), ("ry", (0, 1, 0)), ("rz", (0, 0, 1))):
        a = float(pl.get(key) or 0.0)
        if a:
            r = gp_Trsf(); r.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(*ax)), math.radians(a)); T = r.Multiplied(T)
    x, y, z = float(pl.get("x", 0) or 0), float(pl.get("y", 0) or 0), float(pl.get("z", 0) or 0)
    if x or y or z:
        t = gp_Trsf(); t.SetTranslation(gp_Vec(x, y, z)); T = t.Multiplied(T)
    loc = cq.Location(T)
    return solid.newObject([o.moved(loc) if isinstance(o, cq.Shape) else o for o in solid.objects])


def install_placed(M):
    if getattr(M, "_placed_orig", None) is None:
        M._placed_orig = M.placed
        M.placed = placed_fast
