# 휴티아 원본 대비 비교 — 휴티아로 만든 모델과 기준 모델(원본 STEP 에서 꺼낸 BREP)을 겹쳐 잰다. (담당: 박철중)
#   부피 차(%) · 겉면 최대 어긋남(mm, 양쪽 방향 점→면 정확 거리) · 평균 · 95% · 1mm 안 비율 · 크기(AddOptimal 상자) · 색 지도 PNG
#   점→면 거리는 VTK vtkDistancePolyDataFilter(삼각망 면까지의 진짜 거리, 점↔점 근사 아님). 삼각망 오차는 tol(기본 0.05mm) 안.
#   쓰기: python hutia_compare.py 만든것.(step|brep|hutia) 기준.(step|brep) [--png 지도.png] [--json 결과.json] [--part 이름]
import json, math, os, sys
import cadquery as cq

PASS = {"vol_pct": 3.0, "max_mm": 1.0}  # 곽두팔 합격 기준(부품마다). 스크류 시험은 --vol 2 --max 0.5


def load(path, part=None):
    """STEP · BREP · .hutia(부품 이름, 없으면 첫 부품) → cq.Shape. 큰 STEP 은 옆에 .brep 를 만들어 두고 다음부터 그것을 읽는다."""
    p = str(path)
    low = p.lower()
    if low.endswith(".brep"):
        return cq.Shape.importBrep(p)
    if low.endswith((".step", ".stp")):
        cache = os.path.splitext(p)[0] + ".brep"
        if os.path.exists(cache) and os.path.getmtime(cache) >= os.path.getmtime(p):
            return cq.Shape.importBrep(cache)
        s = cq.importers.importStep(p).val()
        try:
            s.exportBrep(cache)
        except Exception:
            pass
        return s
    if low.endswith(".hutia"):
        import hutia_model as M
        doc = M.load(p)
        env = M.eval_params(doc)[0]
        parts = doc["parts"]
        pt = next((q for q in parts if q["name"] == part), parts[0]) if part else parts[0]
        solid, errs, _ = M.rebuild(pt, env=env, base_dir=os.path.dirname(os.path.abspath(p)))
        if solid is None:
            raise RuntimeError(f"다시 만들기 실패: {errs}")
        return solid.val()
    raise RuntimeError("STEP · BREP · .hutia 만 읽습니다")


def _shape(s):
    return s.val() if isinstance(s, cq.Workplane) else s


def bbox(s):
    """곡면 조정점이 아니라 실제 면으로 잰 상자(AddOptimal) — 곽두팔 msg_5dce5e6e."""
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    b = Bnd_Box()
    BRepBndLib.AddOptimal_s(_shape(s).wrapped, b, False, False)
    x0, y0, z0, x1, y1, z1 = b.Get()
    return {"min": [round(x0, 2), round(y0, 2), round(z0, 2)], "size": [round(x1 - x0, 2), round(y1 - y0, 2), round(z1 - z0, 2)]}


def _poly(s, tol):
    from vtkmodules.vtkCommonCore import vtkPoints
    from vtkmodules.vtkCommonDataModel import vtkPolyData, vtkCellArray
    from vtkmodules.vtkFiltersCore import vtkCleanPolyData, vtkTriangleFilter
    vs, tris = _shape(s).tessellate(tol, 0.3)
    pts = vtkPoints()
    for v in vs:
        pts.InsertNextPoint(v.x, v.y, v.z)
    cells = vtkCellArray()
    for a, b, c in tris:
        cells.InsertNextCell(3); cells.InsertCellPoint(a); cells.InsertCellPoint(b); cells.InsertCellPoint(c)
    pd = vtkPolyData(); pd.SetPoints(pts); pd.SetPolys(cells)
    cl = vtkCleanPolyData(); cl.SetInputData(pd); cl.Update()
    return cl.GetOutput()


def _densify(pd, step):
    """긴 삼각형(원통 옆면 등)은 꼭짓점이 끝에만 있어 가운데 어긋남을 놓친다 — 변 길이 step 아래로 잘게 나눈다."""
    from vtkmodules.vtkFiltersCore import vtkTriangleFilter
    try:
        from vtkmodules.vtkFiltersModeling import vtkAdaptiveSubdivisionFilter
    except ImportError:
        return pd
    f = vtkAdaptiveSubdivisionFilter(); f.SetInputData(pd); f.SetMaximumEdgeLength(step); f.SetMaximumNumberOfPasses(8); f.Update()
    return f.GetOutput()


def _dist(src, dst):
    """src 점마다 dst 겉면까지의 거리(부호 없음)."""
    from vtkmodules.vtkFiltersGeneral import vtkDistancePolyDataFilter  # 거리 계산을 C++ 안에서 한 번에(파이썬 점마다 돌리면 수십 초)
    from vtkmodules.util.numpy_support import vtk_to_numpy
    f = vtkDistancePolyDataFilter(); f.SetInputData(0, src); f.SetInputData(1, dst)
    f.SignedDistanceOff(); f.ComputeSecondDistanceOff(); f.Update()
    return abs(vtk_to_numpy(f.GetOutput().GetPointData().GetArray("Distance")))


def compare(mine, ref, tol=0.05, step=None, png=None, view=(30, 25), vmax=None, keep=False):
    """mine=휴티아로 만든 것, ref=원본. 돌려주는 것: dict(부피 · 어긋남 · 크기 · 가장 크게 어긋난 자리 · 합격 여부).
    keep=True 면 점 · 거리 배열(_pa,_da: 만든 것 → 원본 / _pb,_db: 원본 → 만든 것)도 붙인다 — AI 루프가 어긋난 곳을 칸별로 모을 때."""
    import numpy as np
    A, B = _shape(mine), _shape(ref)
    bb = bbox(B)
    step = step or max(0.5, max(bb["size"]) / 150)
    pa, pb = _densify(_poly(A, tol), step), _densify(_poly(B, tol), step)
    da, db = np.array(_dist(pa, pb)), np.array(_dist(pb, pa))
    va, vb = A.Volume(), B.Volume()
    allv = np.r_[da, db]
    ia, ib = int(da.argmax()), int(db.argmax())
    worst = ("만든 것", pa.GetPoints().GetPoint(ia), float(da[ia])) if da[ia] >= db[ib] else ("원본", pb.GetPoints().GetPoint(ib), float(db[ib]))
    r = {"vol_mine": round(va, 1), "vol_ref": round(vb, 1), "vol_diff_pct": round((va - vb) / vb * 100, 2),
         "max_dev": round(float(allv.max()), 3), "mean_dev": round(float(allv.mean()), 3), "p95_dev": round(float(np.percentile(allv, 95)), 3),
         "within_1mm_pct": round(float((allv <= 1.0).mean() * 100), 1),
         "worst_side": worst[0], "worst_at": [round(c, 2) for c in worst[1]],
         "miss_ref": round(float(db.max()), 3),  # 원본에 있는데 내가 안 만든 것(크면 빠진 피처)
         "extra_mine": round(float(da.max()), 3),  # 내가 만들었는데 원본에 없는 것
         "size_mine": bbox(A)["size"], "size_ref": bb["size"], "points": int(len(allv))}
    r["within_pct"] = r["within_1mm_pct"]  # 옛 이름(hutia_molding.compare)과 같은 열쇠
    if keep:
        from vtkmodules.util.numpy_support import vtk_to_numpy
        r.update(_pa=vtk_to_numpy(pa.GetPoints().GetData()).copy(), _da=da, _pb=vtk_to_numpy(pb.GetPoints().GetData()).copy(), _db=db)
    if png:
        colormap(pb, db, png, view, vmax or max(1.0, PASS["max_mm"]), title=_title(r))
        r["png"] = png
    return r


def verdict(r, vol_pct=None, max_mm=None):
    v = vol_pct if vol_pct is not None else PASS["vol_pct"]; m = max_mm if max_mm is not None else PASS["max_mm"]
    ok_v = abs(r["vol_diff_pct"]) <= v; ok_m = r["max_dev"] <= m
    r["pass"] = ok_v and ok_m
    r["rule"] = f"부피 ±{v}% · 최대 {m}mm"
    return r


def _title(r):
    return f"부피 차 {r['vol_diff_pct']:+.2f}%  최대 어긋남 {r['max_dev']:.2f}mm  평균 {r['mean_dev']:.3f}mm  1mm 안 {r['within_1mm_pct']:.1f}%"


def colormap(pd, dist, path, view=(30, 25), vmax=1.0, size=(1200, 900), title=""):
    """원본 겉면에 어긋남을 색으로(파랑 0 → 초록 → 노랑 → 빨강 vmax 이상). 빨간 곳 = 고칠 곳."""
    from vtkmodules.vtkCommonCore import vtkDoubleArray, vtkLookupTable
    from vtkmodules.vtkRenderingCore import vtkRenderer, vtkRenderWindow, vtkPolyDataMapper, vtkActor, vtkWindowToImageFilter, vtkTextActor
    from vtkmodules.vtkRenderingAnnotation import vtkScalarBarActor
    from vtkmodules.vtkIOImage import vtkPNGWriter
    from vtkmodules.vtkFiltersCore import vtkPolyDataNormals
    import vtkmodules.vtkRenderingOpenGL2  # noqa: F401
    import vtkmodules.vtkRenderingFreeType  # noqa: F401
    arr = vtkDoubleArray(); arr.SetName("dev")
    for d in dist:
        arr.InsertNextValue(min(d, vmax))
    pd.GetPointData().SetScalars(arr)
    nm = vtkPolyDataNormals(); nm.SetInputData(pd); nm.SetFeatureAngle(40); nm.Update()
    lut = vtkLookupTable(); lut.SetHueRange(0.667, 0.0); lut.SetTableRange(0, vmax); lut.Build()
    mp = vtkPolyDataMapper(); mp.SetInputConnection(nm.GetOutputPort()); mp.SetLookupTable(lut); mp.SetScalarRange(0, vmax)
    mp.SetScalarModeToUsePointData()
    ac = vtkActor(); ac.SetMapper(mp); ac.GetProperty().SetAmbient(0.25); ac.GetProperty().SetDiffuse(0.8)
    ren = vtkRenderer(); ren.AddActor(ac); ren.SetBackground(1, 1, 1)
    bar = vtkScalarBarActor(); bar.SetLookupTable(lut); bar.SetTitle("mm"); bar.SetNumberOfLabels(5)
    bar.GetTitleTextProperty().SetColor(0, 0, 0); bar.GetLabelTextProperty().SetColor(0, 0, 0)
    bar.SetWidth(0.08); bar.SetHeight(0.6); bar.SetPosition(0.9, 0.2)
    ren.AddActor2D(bar)
    if title:
        t = vtkTextActor(); t.SetInput(_ascii(title)); t.GetTextProperty().SetFontSize(20); t.GetTextProperty().SetColor(0, 0, 0)
        t.SetPosition(15, 15); ren.AddActor2D(t)
    cam = ren.GetActiveCamera()
    az, el = math.radians(view[0]), math.radians(view[1])
    cam.SetFocalPoint(0, 0, 0); cam.SetPosition(math.cos(el) * math.sin(az), -math.cos(el) * math.cos(az), math.sin(el)); cam.SetViewUp(0, 0, 1)
    ren.ResetCamera(); cam.Zoom(1.25)
    w = vtkRenderWindow(); w.SetOffScreenRendering(1); w.SetSize(*size); w.AddRenderer(ren); w.Render()
    f = vtkWindowToImageFilter(); f.SetInput(w); f.Update()
    wr = vtkPNGWriter(); wr.SetFileName(path); wr.SetInputConnection(f.GetOutputPort()); wr.Write()
    return path


def _ascii(s):  # VTK 기본 글꼴은 한글이 없다 — 그림 글자는 영어로
    return (s.replace("부피 차", "vol").replace("최대 어긋남", "max").replace("평균", "mean").replace("1mm 안", "<=1mm"))


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(description="휴티아 원본 대비 비교")
    ap.add_argument("mine"); ap.add_argument("ref")
    ap.add_argument("--part", default=None); ap.add_argument("--png", default=None); ap.add_argument("--json", default=None)
    ap.add_argument("--vol", type=float, default=None); ap.add_argument("--max", type=float, default=None)
    ap.add_argument("--tol", type=float, default=0.05)
    a = ap.parse_args(argv)
    r = verdict(compare(load(a.mine, a.part), load(a.ref), tol=a.tol, png=a.png, vmax=a.max), a.vol, a.max)
    out = json.dumps(r, ensure_ascii=False, indent=1)
    if a.json:
        open(a.json, "w", encoding="utf-8").write(out)
    print(out)
    return 0 if r["pass"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
