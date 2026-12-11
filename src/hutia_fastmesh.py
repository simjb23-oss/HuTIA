# 빠른 면 삼각망(김호철 2026-12-10 조립 6차 — H410 65개 열기 131초 중 76초가 면마다 삼각망 만들기였다)
#   입체 전체를 한 번에(여러 코어) 삼각망으로 만들고 면별로 읽는다. STEP 에서 읽은 입체는 캐시(.bbrep) 옆 .mesh.npz 에 적어 두고
#   다음에 열 때 읽기만 한다. 면 번호는 solid.val().Faces() 순서 그대로(고르기 · 구속이 쓰는 번호).
import os

import numpy as np

import hutia_model as M

_MEM = __import__("weakref").WeakKeyDictionary()   # 입체 → (점, 삼각형, 면 번호)
VER = 1


def _cfile(v, lin, ang):
    c = M._STEP_SRC.get(v) if hasattr(M, "_STEP_SRC") else None
    return f"{c}.mesh{VER}_{lin:g}_{ang:g}.npz" if c else None


def _build(v, lin, ang):
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.BRep import BRep_Tool
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopAbs import TopAbs_REVERSED
    BRepMesh_IncrementalMesh(v.wrapped, lin, False, ang, True)
    P, T, F = [], [], []; base = 0
    for i, f in enumerate(v.Faces()):
        loc = TopLoc_Location(); tri = BRep_Tool.Triangulation_s(f.wrapped, loc)
        if tri is None:
            continue
        tr = loc.Transformation(); n = tri.NbNodes()
        pts = np.empty((n, 3))
        for k in range(1, n + 1):
            p = tri.Node(k).Transformed(tr); pts[k - 1] = (p.X(), p.Y(), p.Z())
        m = tri.NbTriangles(); ts = np.empty((m, 3), np.int64)
        rev = f.wrapped.Orientation() == TopAbs_REVERSED
        for k in range(1, m + 1):
            a, b, c = tri.Triangle(k).Get()
            ts[k - 1] = (a - 1, c - 1, b - 1) if rev else (a - 1, b - 1, c - 1)
        P.append(pts); T.append(ts + base); F.append(np.full(m, i, np.int32)); base += n
    if not P:
        return np.zeros((0, 3)), np.zeros((0, 3), np.int64), np.zeros(0, np.int32)
    return np.vstack(P), np.vstack(T), np.concatenate(F)


def mesh(solid, lin=0.05, ang=0.2):
    """(점 N×3, 삼각형 M×3, 면 번호 M) — 같은 입체면 메모리, STEP 입체면 디스크 캐시."""
    v = solid.val()
    try:
        got = _MEM.get(v)
    except TypeError:
        got = None
    if got is not None:
        return got
    cf = _cfile(v, lin, ang); got = None
    if cf and os.path.exists(cf):
        try:
            z = np.load(cf); got = (z["p"], z["t"], z["f"])
        except Exception:
            got = None
    if got is None:
        got = _build(v, lin, ang)
        if cf:
            try:
                np.savez(cf, p=got[0], t=got[1], f=got[2])
            except Exception:
                pass
    try:
        _MEM[v] = got
    except TypeError:
        pass
    return got


def polydata(solid, lin=0.05, ang=0.2):
    """vtkPolyData(면 번호 cell 배열 "face") — 앱 _poly_faces 와 같은 모양."""
    import vtk
    from vtkmodules.util import numpy_support as ns
    p, t, f = mesh(solid, lin, ang)
    pts = vtk.vtkPoints(); pts.SetData(ns.numpy_to_vtk(np.ascontiguousarray(p, dtype=np.float64), deep=True))
    cells = np.hstack([np.full((len(t), 1), 3, np.int64), t.astype(np.int64)]).ravel()
    polys = vtk.vtkCellArray(); polys.SetCells(len(t), ns.numpy_to_vtkIdTypeArray(cells, deep=True))
    fid = ns.numpy_to_vtk(f.astype(np.int32), deep=True, array_type=vtk.VTK_INT); fid.SetName("face")
    pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetPolys(polys); pd.GetCellData().AddArray(fid)
    n = vtk.vtkPolyDataNormals(); n.SetInputData(pd); n.SplittingOff(); n.ConsistencyOn(); n.Update()
    return n.GetOutput()
