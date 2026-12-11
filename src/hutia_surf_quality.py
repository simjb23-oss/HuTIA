# 휴티아 곡면 품질(0.5 뒤) — 연속성 색 지도(G0 · G1 · G2) + 곡면 품질 보고서(틈 · 겹침 · 작은 면) (김춘배 2026-12-11)
#   cont_map(shape, n=16)            모서리마다 점별 이음 등급 + 면마다 가장 나쁜 이음 → 색 지도 자료
#   cont_png(shape, path, rows=None)  색 지도 그림(면 = 가장 나쁜 이음 색, 모서리 = 점별 색, 날카로운 모서리 회색)
#   quality(shape, ...)               품질 보고 — 틈(열린 가장자리 · 좁은 틈) · 겹침(포개진 면 · 서로 뚫는 면) · 작은 면 · 가는 면 · 짧은 모서리 · 형상 오류
#   report_md(r) / report_csv(r, path)  보고서 글 · 표
#   install(app)                       곡면 설계 › 보기 · 분석 펼침에 「연속성 색 지도」 · 「곡면 품질 보고서…」
# 계산은 hutia_surface(박철중)의 _Surf · _sample_edge · grade 를 그대로 쓴다 — 판정 기준이 [이음 검사] 표와 같다.
import csv, math
import numpy as np
import cadquery as cq
from OCP.BRep import BRep_Tool
from OCP.BRepBndLib import BRepBndLib
from OCP.Bnd import Bnd_Box
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.BRepAlgoAPI import BRepAlgoAPI_Section
from OCP.BRepClass import BRepClass_FaceClassifier
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.ShapeAnalysis import ShapeAnalysis_Surface
from OCP.TopAbs import TopAbs_IN, TopAbs_ON, TopAbs_EDGE, TopAbs_VERTEX
from OCP.TopExp import TopExp
from OCP.TopTools import TopTools_IndexedMapOfShape
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Pnt, gp_Pnt2d

import hutia_surface as SF

# 등급 색(hutia_surface_ui.GRADE_RGB 와 같게) — 날카로움은 회색, 열린 가장자리는 검정
RGB = {"G2": (0.10, 0.65, 0.25), "G1": (0.95, 0.70, 0.05), "꺾임(G0)": (0.90, 0.20, 0.10), "틈": (0.85, 0.0, 0.85),
       "날카로움": (0.55, 0.55, 0.58), "열림": (0.05, 0.05, 0.05), "없음": (0.80, 0.82, 0.85)}
ORDER = ["틈", "꺾임(G0)", "G1", "G2"]      # 나쁜 것부터(날카로움 · 열림은 등급 밖)
EN = {"G2": "G2", "G1": "G1", "꺾임(G0)": "G0", "틈": "gap", "날카로움": "sharp", "열림": "open", "없음": "-"}


def _sh(s):
    if isinstance(s, cq.Workplane):
        vs = s.vals()
        return vs[0] if len(vs) == 1 else cq.Compound.makeCompound(vs)
    return s


# ───────── ② 연속성 색 지도 ─────────
def _point_grade(gap, ang, dk, ka, kb, tol_gap, tol_ang):
    return SF.grade({"gap": gap, "angle": ang, "dk": dk, "ka": ka, "kb": kb}, tol_gap, tol_ang)


def _edge_samples(fa, fb, edge, n, tol_gap, tol_ang):
    """모서리 위 점마다 (점, 틈, 꺾임°, 곡률 차, 등급). 주기 곡면 이음매는 hutia_surface 가 따로 다루니 전체 값 하나로."""
    if fa.IsSame(fb):
        r = SF.edge_continuity(fa, fb, edge, n)
        g = SF.grade(r, tol_gap, tol_ang)
        return [(p, r["gap"], r["angle"], r["dk"], g) for p, _ in SF._sample_edge(edge, n)]
    A, B = SF._Surf(fa), SF._Surf(fb)
    out = []
    for p, t in SF._sample_edge(edge, n):
        ua, va = A.uv(p); ub, vb = B.uv(p)
        pa, na, *_ = A.at(ua, va); pb, nb, *_ = B.at(ub, vb)
        if na is None or nb is None:
            continue
        d = np.cross(na, t); d /= max(np.linalg.norm(d), 1e-12)
        ka, kb = A.kn(ua, va, d), B.kn(ub, vb, d)
        gap = float(np.linalg.norm(pa - pb))
        ang = math.degrees(math.acos(max(-1.0, min(1.0, float(np.dot(na, nb))))))
        out.append((p, gap, ang, abs(ka - kb), _point_grade(gap, ang, abs(ka - kb), ka, kb, tol_gap, tol_ang)))
    return out


def cont_map(shape, n=16, tol_gap=0.01, tol_ang=0.5):
    """→ {"edges": [{edge, faces, len, grade, gap, angle, dk, samples:[(xyz, 등급)…]}…], "faces": [등급…], "count": {...}}
    모서리 등급 = 그 모서리 점 가운데 가장 나쁜 것. 면 등급 = 그 면의 매끈해야 할 이음 가운데 가장 나쁜 것(날카로운 모서리 · 열린 가장자리만 있으면 「없음」)."""
    sh = _sh(shape); W = sh.wrapped
    m = SF._faces_of_edges(W)
    fmap = TopTools_IndexedMapOfShape(); TopExp.MapShapes_s(W, SF.TopAbs_FACE, fmap)
    fidx = lambda f: fmap.FindIndex(f) - 1
    nf = fmap.Extent()
    face_g = ["없음"] * nf
    rows = []
    emap = TopTools_IndexedMapOfShape(); TopExp.MapShapes_s(W, TopAbs_EDGE, emap)
    for ei in range(emap.Extent()):
        e = TopoDS.Edge_s(emap(ei + 1))
        if BRep_Tool.Degenerated_s(e):
            continue
        fs = SF._edge_faces(m, e)
        L = cq.Edge(e).Length()
        if not fs:
            continue
        fa = fs[0]; fb = fs[1] if len(fs) > 1 else fs[0]
        ia, ib = fidx(fa), fidx(fb)
        if len(fs) == 1 and not BRep_Tool.IsClosed_s(e, fa):
            pts = [(np.array(p), "열림") for p, _ in SF._sample_edge(e, max(2, n // 2))]
            rows.append(dict(edge=ei, faces=(ia, ia), len=L, grade="열림", gap=0.0, angle=0.0, dk=0.0, samples=pts)); continue
        smp = _edge_samples(fa, fb, e, n, tol_gap, tol_ang)
        if not smp:
            continue
        gap = max(s[1] for s in smp); ang = max(s[2] for s in smp); dk = max(s[3] for s in smp)
        gs = [s[4] for s in smp]
        sharp = sum(1 for g in gs if g == "날카로움")
        if sharp == len(gs) or ang > 5 and sharp * 2 >= len(gs):
            g = "날카로움"; samples = [(s[0], "날카로움") for s in smp]
        else:  # 일부 점만 날카로우면 그 점은 「꺾임」 으로 본다(접선이 끝에서 벌어지는 이음)
            samples = [(s[0], "꺾임(G0)" if s[4] == "날카로움" else s[4]) for s in smp]
            g = min((s[1] for s in samples), key=ORDER.index)
        rows.append(dict(edge=ei, faces=(ia, ib), len=L, grade=g, gap=gap, angle=ang, dk=dk, samples=samples))
        if g in ORDER:
            for fi in {ia, ib}:
                if 0 <= fi < nf and (face_g[fi] not in ORDER or ORDER.index(g) < ORDER.index(face_g[fi])):
                    face_g[fi] = g
    cnt = {g: sum(1 for r in rows if r["grade"] == g) for g in ORDER + ["날카로움", "열림"]}
    return {"edges": rows, "faces": face_g, "count": cnt, "n_faces": nf}


def cont_text(cm):
    c = cm["count"]
    return (f"연속성 — 매끈해야 할 이음 {sum(c[g] for g in ORDER)}곳: G2 {c['G2']} · G1 {c['G1']} · 꺾임 {c['꺾임(G0)']} · 틈 {c['틈']}"
            f" (날카로운 모서리 {c['날카로움']} · 열린 가장자리 {c['열림']})")


def _tess(sh, tol=0.05):
    """면별 삼각망 → (점 N×3, 삼각형 M×3, 삼각형의 면 번호 M)."""
    P, T, F = [], [], []
    base = 0
    for i, f in enumerate(sh.Faces()):
        try:
            vs, ts = f.tessellate(tol, 0.3)
        except Exception:
            continue
        P += [(v.x, v.y, v.z) for v in vs]; T += [(a + base, b + base, c + base) for a, b, c in ts]; F += [i] * len(ts)
        base += len(vs)
    return np.array(P, float).reshape(-1, 3), np.array(T, int).reshape(-1, 3), np.array(F, int)


def map_polydata(shape, cm, tol=0.05):
    """색 지도 → (면 polydata(셀 색 'grade_rgb'), 모서리 polydata(선분 색 'grade_rgb')). 앱 화면 · 그림 둘 다 이것을 그린다."""
    import hutia_vtk as vtk
    from vtkmodules.util.numpy_support import numpy_to_vtk
    sh = _sh(shape)
    P, T, F = _tess(sh, max(tol, max(sh.BoundingBox().xlen, sh.BoundingBox().ylen, sh.BoundingBox().zlen) / 800))
    pts = vtk.vtkPoints(); pts.SetData(numpy_to_vtk(np.ascontiguousarray(P), deep=True))
    polys = vtk.vtkCellArray()
    for a, b, c in T:
        polys.InsertNextCell(3); polys.InsertCellPoint(int(a)); polys.InsertCellPoint(int(b)); polys.InsertCellPoint(int(c))
    pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetPolys(polys)
    rgb = np.array([[int(255 * c) for c in RGB[cm["faces"][f] if f < len(cm["faces"]) else "없음"]] for f in F], np.uint8).reshape(-1, 3)
    # 면은 옅게(흰색 쪽으로 55%) — 굵은 모서리 색이 먼저 보이게
    rgb = (rgb * 0.45 + 255 * 0.55).astype(np.uint8)
    a = numpy_to_vtk(np.ascontiguousarray(rgb), deep=True); a.SetName("grade_rgb"); pd.GetCellData().SetScalars(a)
    lp, ll, lc = vtk.vtkPoints(), vtk.vtkCellArray(), []
    for r in cm["edges"]:
        s = r["samples"]
        for (p, g), (q, h) in zip(s, s[1:]):
            i = lp.InsertNextPoint(*map(float, p)); j = lp.InsertNextPoint(*map(float, q))
            ll.InsertNextCell(2); ll.InsertCellPoint(i); ll.InsertCellPoint(j)
            worse = g if (g in ORDER and (h not in ORDER or ORDER.index(g) <= ORDER.index(h))) else h
            lc.append([int(255 * c) for c in RGB[worse]])
    ed = vtk.vtkPolyData(); ed.SetPoints(lp); ed.SetLines(ll)
    if lc:
        b = numpy_to_vtk(np.ascontiguousarray(np.array(lc, np.uint8)), deep=True); b.SetName("grade_rgb"); ed.GetCellData().SetScalars(b)
    return pd, ed


def cont_png(shape, path, cm=None, view=(30, 25), size=(1200, 900)):
    """연속성 색 지도 그림(화면 없이). 범례 글자는 영어(VTK 기본 글꼴에 한글 없음)."""
    from vtkmodules.vtkRenderingCore import vtkRenderer, vtkRenderWindow, vtkPolyDataMapper, vtkActor, vtkWindowToImageFilter, vtkTextActor
    from vtkmodules.vtkIOImage import vtkPNGWriter
    import vtkmodules.vtkRenderingOpenGL2  # noqa: F401
    import vtkmodules.vtkRenderingFreeType  # noqa: F401
    cm = cm or cont_map(shape)
    pd, ed = map_polydata(shape, cm)
    ren = vtkRenderer(); ren.SetBackground(1, 1, 1)
    for d, line in ((pd, False), (ed, True)):
        mp = vtkPolyDataMapper(); mp.SetInputData(d); mp.SetScalarModeToUseCellData(); mp.SetColorModeToDirectScalars()
        if not line:
            mp.SetResolveCoincidentTopologyToPolygonOffset()
        ac = vtkActor(); ac.SetMapper(mp)
        if line:
            ac.GetProperty().SetLineWidth(4); ac.GetProperty().LightingOff()
        else:
            ac.GetProperty().SetAmbient(0.3); ac.GetProperty().SetDiffuse(0.75)
        ren.AddActor(ac)
    c = cm["count"]
    lines = [f"G2 {c['G2']}", f"G1 {c['G1']}", f"G0(kink) {c['꺾임(G0)']}", f"gap {c['틈']}", f"sharp {c['날카로움']}", f"open {c['열림']}"]
    for k, (g, txt) in enumerate(zip(["G2", "G1", "꺾임(G0)", "틈", "날카로움", "열림"], lines)):
        t = vtkTextActor(); t.SetInput("■ " + txt); tp = t.GetTextProperty(); tp.SetFontSize(22); tp.SetColor(*RGB[g]); tp.BoldOn()
        t.SetPosition(15, size[1] - 40 - 30 * k); ren.AddActor2D(t)
    cam = ren.GetActiveCamera(); az, el = math.radians(view[0]), math.radians(view[1])
    cam.SetFocalPoint(0, 0, 0); cam.SetPosition(math.cos(el) * math.sin(az), -math.cos(el) * math.cos(az), math.sin(el)); cam.SetViewUp(0, 0, 1)
    ren.ResetCamera(); cam.Zoom(1.2)
    w = vtkRenderWindow(); w.SetOffScreenRendering(1); w.SetSize(*size); w.AddRenderer(ren); w.Render()
    f = vtkWindowToImageFilter(); f.SetInput(w); f.Update()
    wr = vtkPNGWriter(); wr.SetFileName(str(path)); wr.SetInputConnection(f.GetOutputPort()); wr.Write()
    return str(path)


# ───────── ③ 곡면 품질 보고서 ─────────
def _area(f):
    g = GProp_GProps(); BRepGProp.SurfaceProperties_s(f, g); return g.Mass()


def _perim(f):
    g = GProp_GProps(); BRepGProp.LinearProperties_s(f, g); return g.Mass()


def _bbox(s, gap=0.0):
    b = Bnd_Box(); BRepBndLib.Add_s(s, b, True)
    if gap:
        b.Enlarge(gap)
    return np.array(b.Get())


def _subs(s, kind, whole):
    """s 의 하위 모양(kind)을 전체 지도 whole 의 번호 집합으로(OCP 7.8 은 HashCode 가 없다)."""
    m = TopTools_IndexedMapOfShape(); TopExp.MapShapes_s(s, kind, m)
    return {whole.FindIndex(m(i + 1)) for i in range(m.Extent())}


def _inside(face, sas, p, tol):
    """점 p 를 면 위로 내려 (거리, 면 안쪽인가)."""
    uv = sas.ValueOfUV(gp_Pnt(*p), tol)
    q = sas.Value(uv)
    d = q.Distance(gp_Pnt(*p))
    c = BRepClass_FaceClassifier(face, gp_Pnt2d(uv.X(), uv.Y()), tol)
    return d, c.State() in (TopAbs_IN,)


def quality(shape, gap_max=1.0, tol=0.01, small_area=1.0, small_width=0.2, small_edge=0.1, overlap_tol=None, max_seconds=180):
    """곡면 품질 보고 — 돌려주는 것 dict:
      faces · edges · area · closed · valid
      gaps     [{edges:[번호], len, width, kind:「좁은 틈」|「열린 가장자리」}] — 열린 가장자리 묶음(같은 고리). 다른 열린 가장자리가 gap_max 안에 있으면 「좁은 틈」(꿰매다 만 곳)
      overlaps [{faces:(i,j), kind:「포개짐」|「뚫음」, area|len, dist}] — 포개짐: 두 면이 같은 자리에 겹침(넓이 어림) · 뚫음: 이웃 아닌 두 면이 서로 가로지름(교선 길이)
      small    [{face, kind:「작은 면」|「가는 면」, area, width}] · short [{edge, len}] · invalid [face 번호]
    """
    import time
    t_start = time.time()
    sh = _sh(shape); W = sh.wrapped
    ov_tol = overlap_tol or max(tol, 0.02)
    fmap = TopTools_IndexedMapOfShape(); TopExp.MapShapes_s(W, SF.TopAbs_FACE, fmap)
    faces = [TopoDS.Face_s(fmap(i + 1)) for i in range(fmap.Extent())]
    emap = TopTools_IndexedMapOfShape(); TopExp.MapShapes_s(W, TopAbs_EDGE, emap)
    vmap = TopTools_IndexedMapOfShape(); TopExp.MapShapes_s(W, TopAbs_VERTEX, vmap)
    m = SF._faces_of_edges(W)
    r = {"faces": len(faces), "edges": emap.Extent(), "gaps": [], "overlaps": [], "small": [], "short": [], "invalid": []}
    # 형상 오류
    an = BRepCheck_Analyzer(W)
    r["valid"] = bool(an.IsValid())
    t_check = time.time() - t_start
    if not r["valid"]:
        r["invalid"] = [i for i, f in enumerate(faces) if not BRepCheck_Analyzer(f).IsValid()]
    # 작은 면 · 가는 면
    areas = []
    for i, f in enumerate(faces):
        a = _area(f); p = _perim(f); areas.append(a)
        w = 2 * abs(a) / p if p > 0 else 0.0     # 띠 너비 어림(넓이 / 반둘레)
        if a < 0:   # 넓이가 음수 = 면 방향 · 경계가 뒤집힌 면(쉘 · 오프셋이 깨질 때)
            r["small"].append({"face": i, "kind": "뒤집힌 면", "area": a, "width": w})
        elif a < small_area:
            r["small"].append({"face": i, "kind": "작은 면", "area": a, "width": w})
        elif w < small_width:
            r["small"].append({"face": i, "kind": "가는 면", "area": a, "width": w})
    r["area"] = float(sum(areas))
    # 짧은 모서리
    for ei in range(emap.Extent()):
        e = TopoDS.Edge_s(emap(ei + 1))
        if BRep_Tool.Degenerated_s(e):
            continue
        L = cq.Edge(e).Length()
        if L < small_edge:
            r["short"].append({"edge": ei, "len": L})
    # 틈 — 열린 가장자리(면 하나에만 붙은 모서리, 주기 곡면 이음매는 뺌)
    free = []
    for ei in range(emap.Extent()):
        e = TopoDS.Edge_s(emap(ei + 1))
        if BRep_Tool.Degenerated_s(e):
            continue
        fs = SF._edge_faces(m, e)
        if len(fs) == 1 and not BRep_Tool.IsClosed_s(e, fs[0]):
            free.append(ei)
    r["closed"] = not free
    if free:
        # 끝점을 나누는 열린 모서리끼리 한 묶음(고리)
        vid = {}
        par = list(range(len(free)))

        def root(i):
            while par[i] != i:
                par[i] = par[par[i]]; i = par[i]
            return i
        for k, ei in enumerate(free):
            for h in _subs(emap(ei + 1), TopAbs_VERTEX, vmap):
                if h in vid:
                    par[root(k)] = root(vid[h])
                else:
                    vid[h] = k
        groups = {}
        for k in range(len(free)):
            groups.setdefault(root(k), []).append(k)
        boxes = [_bbox(emap(ei + 1), gap_max) for ei in free]
        for g in groups.values():
            es = [free[k] for k in g]
            L = sum(cq.Edge(TopoDS.Edge_s(emap(ei + 1))).Length() for ei in es)
            # 좁은 틈: 이 묶음의 모서리 가까이(gap_max 안)에 다른 묶음의 열린 모서리가 있으면 그 거리 = 틈 너비
            width = None
            for k in g:
                b = boxes[k]
                for k2 in range(len(free)):
                    if root(k2) == root(k):
                        continue
                    b2 = boxes[k2]
                    if (b[3:] < b2[:3]).any() or (b2[3:] < b[:3]).any():
                        continue
                    d = BRepExtrema_DistShapeShape(emap(free[k] + 1), emap(free[k2] + 1))
                    if d.IsDone() and d.Value() <= gap_max and (width is None or d.Value() < width):
                        width = d.Value()
            r["gaps"].append({"edges": es, "len": L, "width": width, "kind": "좁은 틈" if width is not None else "열린 가장자리"})
        r["gaps"].sort(key=lambda x: (x["kind"] != "좁은 틈", -(x["len"])))
    # 겹침 — 상자가 겹치는 면 쌍만, 그중 삼각망 꼭짓점이 가까운 쌍만 정밀 계산(면 수천 개 STEP 도 몇 분 안)
    import time
    from scipy.spatial import cKDTree
    t_end = time.time() + max_seconds
    B = np.array([_bbox(f, ov_tol) for f in faces]) if faces else np.zeros((0, 6))
    diag = float(np.linalg.norm(B[:, 3:].max(0) - B[:, :3].min(0))) if len(B) else 1.0
    fsub = [(_subs(f, TopAbs_EDGE, emap), _subs(f, TopAbs_VERTEX, vmap)) for f in faces]
    defl = max(0.02, diag / 2000)
    mesh = []   # 면마다 (꼭짓점 ≤400, KD 나무, 삼각망 polydata, 삼각형 무게중심 ≤49)
    for f in faces:
        try:
            vs, ts = cq.Face(f).tessellate(defl, 0.3)
            V = np.array([(v.x, v.y, v.z) for v in vs], float).reshape(-1, 3); T = np.array(ts, int).reshape(-1, 3)
        except Exception:
            V, T = np.zeros((0, 3)), np.zeros((0, 3), int)
        if len(T):
            C = V[T].mean(1)
            if len(C) > 49:
                C = C[np.linspace(0, len(C) - 1, 49).astype(int)]
            Vs = V if len(V) <= 400 else V[np.linspace(0, len(V) - 1, 400).astype(int)]
            mesh.append([Vs, cKDTree(V), (V, T), C, None])
        else:
            mesh.append([np.zeros((0, 3)), None, None, np.zeros((0, 3)), None])
    r["times"] = {"before_overlap": round(time.time() - t_start, 1)}

    def mdist(P, j, signed=False):
        """점들 → 면 j 삼각망까지 거리(vtk 셀 찾기, 면마다 한 번 만든다). signed=True 면 (거리, 부호 있는 법선 방향 거리, 수직 발인가)."""
        from vtkmodules.vtkCommonDataModel import vtkStaticCellLocator, vtkPolyData, vtkCellArray
        from vtkmodules.vtkCommonCore import vtkPoints, mutable
        from vtkmodules.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray
        if mesh[j][4] is None:
            V, T = mesh[j][2]
            pts = vtkPoints(); pts.SetData(numpy_to_vtk(np.ascontiguousarray(V), deep=True))
            ca = vtkCellArray()
            ca.SetData(numpy_to_vtkIdTypeArray(np.arange(0, 3 * len(T) + 1, 3, dtype=np.int64), deep=True),
                       numpy_to_vtkIdTypeArray(np.ascontiguousarray(T.ravel().astype(np.int64)), deep=True))
            pd = vtkPolyData(); pd.SetPoints(pts); pd.SetPolys(ca)
            loc = vtkStaticCellLocator(); loc.SetDataSet(pd); loc.BuildLocator()
            N = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]); N /= np.maximum(np.linalg.norm(N, axis=1), 1e-300)[:, None]
            mesh[j][4] = (loc, pd, N)
        loc, _, N = mesh[j][4]
        cp = [0.0, 0.0, 0.0]; cid = mutable(0); sid = mutable(0); d2 = mutable(0.0)
        out = np.empty(len(P)); sd = np.empty(len(P)); perp = np.zeros(len(P), bool)
        for k, p in enumerate(P):
            loc.FindClosestPoint([float(p[0]), float(p[1]), float(p[2])], cp, cid, sid, d2)
            d = math.sqrt(float(d2)); out[k] = d
            if signed:
                v = np.asarray(p, float) - cp; h = float(np.dot(v, N[int(cid)])); sd[k] = h
                perp[k] = d < 1e-9 or abs(h) >= 0.99 * d
        return (out, sd, perp) if signed else out
    def crosses(x, y):
        """면 x 삼각망의 변 가운데 면 y 의 양쪽에 걸친 것이 y 삼각망을 꿰뚫는가."""
        V, T = mesh[x][2]
        if len(V) > 1500:
            return False if not len(T) else _cross_sub(x, y, V, T)
        d, h, pp = mdist(V, y, True)
        sg = np.where(pp & (np.abs(h) > tol), np.sign(h), 0)
        E = np.r_[T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]
        E = E[(sg[E[:, 0]] * sg[E[:, 1]]) < 0]
        if not len(E):
            return False
        loc = mesh[y][4][0]
        from vtkmodules.vtkCommonCore import mutable
        t = mutable(0.0); xyz = [0.0, 0.0, 0.0]; pc = [0.0, 0.0, 0.0]; sub = mutable(0)
        for a_, b_ in E[:200]:
            if loc.IntersectWithLine(list(map(float, V[a_])), list(map(float, V[b_])), 1e-6, t, xyz, pc, sub):
                return True
        return False

    def _cross_sub(x, y, V, T):   # 꼭짓점이 많은 면은 삼각형 400 개만 골라서
        k = np.linspace(0, len(T) - 1, min(400, len(T))).astype(int)
        T2 = T[k]; u = np.unique(T2.ravel()); m_ = {int(v): n for n, v in enumerate(u)}
        V2 = V[u]; T2 = np.vectorize(m_.get)(T2)
        d, h, pp = mdist(V2, y, True)
        sg = np.where(pp & (np.abs(h) > tol), np.sign(h), 0)
        E = np.r_[T2[:, [0, 1]], T2[:, [1, 2]], T2[:, [2, 0]]]
        E = E[(sg[E[:, 0]] * sg[E[:, 1]]) < 0]
        loc = mesh[y][4][0]
        from vtkmodules.vtkCommonCore import mutable
        t = mutable(0.0); xyz = [0.0, 0.0, 0.0]; pc = [0.0, 0.0, 0.0]; sub = mutable(0)
        return any(loc.IntersectWithLine(list(map(float, V2[a_])), list(map(float, V2[b_])), 1e-6, t, xyz, pc, sub) for a_, b_ in E[:200])
    near_tol = ov_tol + 2 * defl
    sas = {}
    pairs = 0
    for i in range(len(faces)):
        if time.time() > t_end:
            r["overlap_cut"] = True; break
        hit = np.where(~((B[i, 3:] < B[i + 1:, :3]).any(1) | (B[i + 1:, 3:] < B[i, :3]).any(1)))[0] + i + 1
        for j in hit:
            j = int(j); pairs += 1
            if mesh[i][1] is None or mesh[j][1] is None:
                continue
            share = bool(fsub[i][0] & fsub[j][0]) or bool(fsub[i][1] & fsub[j][1])
            a, b = (i, j) if areas[i] <= areas[j] else (j, i)
            # 포개짐: 작은 쪽 면 안쪽 점 30% 이상이 큰 쪽 삼각망 가까이 → 정밀 투영으로 확인
            Ca = mesh[a][3]
            if len(Ca) and (mdist(Ca, b) <= near_tol).sum() >= max(2, 0.3 * len(Ca)):
                S = sas.get(b) or sas.setdefault(b, ShapeAnalysis_Surface(BRep_Tool.Surface_s(faces[b])))
                on = 0
                for p in Ca:
                    try:
                        d, ins = _inside(faces[b], S, p, ov_tol)
                    except Exception:
                        continue
                    on += d <= ov_tol and ins
                if on >= max(2, 0.3 * len(Ca)):
                    r["overlaps"].append({"faces": (a, b), "kind": "포개짐", "area": areas[a] * on / len(Ca), "dist": 0.0}); continue
            if share:
                continue   # 이웃 면은 닿는 게 맞다
            # 뚫음 후보: 삼각망끼리 닿을 만큼 가깝거나, 한 면의 삼각형 변이 다른 면 삼각망을 실제로 꿰뚫을 때만 정밀 거리 · 교선
            if not (mdist(mesh[i][0], j).min() <= tol + 2 * defl or crosses(i, j) or crosses(j, i)):
                continue
            d = BRepExtrema_DistShapeShape(faces[i], faces[j])
            if not d.IsDone() or d.Value() > tol:
                continue
            sec = BRepAlgoAPI_Section(faces[i], faces[j]); sec.Build()
            L = sum(e.Length() for e in cq.Shape.cast(sec.Shape()).Edges()) if sec.IsDone() else 0.0
            if L > tol:
                r["overlaps"].append({"faces": (i, j), "kind": "뚫음", "len": L, "dist": d.Value()})
    r["pairs"] = pairs
    r["times"]["total"] = round(time.time() - t_start, 1)
    return r


def summary(r):
    gap = [g for g in r["gaps"] if g["kind"] == "좁은 틈"]
    s = ("(겹침 검사는 시간 한도로 중간까지) " if r.get("overlap_cut") else "") + (f"면 {r['faces']} · 모서리 {r['edges']} · " + ("닫힘" if r["closed"] else f"열림(열린 가장자리 {len(r['gaps'])}고리)")
         + f" · 형상 {'정상' if r['valid'] else '오류'} — 좁은 틈 {len(gap)} · 겹침 {len(r['overlaps'])} · 작은/가는 면 {len(r['small'])} · 짧은 모서리 {len(r['short'])}")
    return s


def ok(r):
    return r["valid"] and not r["overlaps"] and not [g for g in r["gaps"] if g["kind"] == "좁은 틈"] and not r["small"]


def report_md(r, name="", cm=None):
    L = [f"# 곡면 품질 보고서{(' — ' + name) if name else ''}", "", "**" + summary(r) + "**", ""]
    L.append(f"판정: {'통과' if ok(r) else '고칠 것 있음'} (기준: 좁은 틈 · 겹침 · 작은 면 0, 형상 정상)")
    if cm:
        L += ["", "## 연속성", cont_text(cm)]
    L += ["", "## 틈", "| # | 종류 | 모서리 | 길이 mm | 틈 너비 mm |", "|---|---|---|---|---|"]
    for k, g in enumerate(r["gaps"], 1):
        L.append(f"| {k} | {g['kind']} | {', '.join(map(str, g['edges'][:8]))}{' …' if len(g['edges']) > 8 else ''} | {g['len']:.2f} | {'' if g['width'] is None else f'{g['width']:.4f}'} |")
    L += ["", "## 겹침", "| # | 종류 | 면 | 넓이 mm² / 교선 mm |", "|---|---|---|---|"]
    for k, o in enumerate(r["overlaps"], 1):
        v = f"{o['area']:.2f} mm²" if o["kind"] == "포개짐" else f"{o['len']:.2f} mm"
        L.append(f"| {k} | {o['kind']} | {o['faces'][0]} · {o['faces'][1]} | {v} |")
    L += ["", "## 작은 면 · 가는 면", "| # | 종류 | 면 | 넓이 mm² | 너비 mm |", "|---|---|---|---|---|"]
    for k, s in enumerate(r["small"], 1):
        L.append(f"| {k} | {s['kind']} | {s['face']} | {s['area']:.4f} | {s['width']:.4f} |")
    L += ["", "## 짧은 모서리", "| # | 모서리 | 길이 mm |", "|---|---|---|"]
    for k, s in enumerate(r["short"], 1):
        L.append(f"| {k} | {s['edge']} | {s['len']:.4f} |")
    if r["invalid"]:
        L += ["", f"## 형상 오류 면: {', '.join(map(str, r['invalid']))}"]
    return "\n".join(L) + "\n"


def rows(r):
    """표 한 줄씩: (분류, 종류, 대상, 값, 단위) — 창 표 · CSV 가 같이 쓴다."""
    out = []
    for g in r["gaps"]:
        out.append(("틈", g["kind"], "모서리 " + ",".join(map(str, g["edges"])), g["width"] if g["width"] is not None else g["len"], "mm(너비)" if g["width"] is not None else "mm(길이)"))
    for o in r["overlaps"]:
        out.append(("겹침", o["kind"], f"면 {o['faces'][0]},{o['faces'][1]}", o.get("area", o.get("len", 0.0)), "mm²" if o["kind"] == "포개짐" else "mm(교선)"))
    for s in r["small"]:
        out.append(("작은 면", s["kind"], f"면 {s['face']}", s["area"], "mm²"))
    for s in r["short"]:
        out.append(("짧은 모서리", "짧은 모서리", f"모서리 {s['edge']}", s["len"], "mm"))
    for i in r["invalid"]:
        out.append(("형상 오류", "형상 오류", f"면 {i}", 0.0, ""))
    return out


def report_csv(r, path):
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh); w.writerow(["분류", "종류", "대상", "값", "단위"])
        for x in rows(r):
            w.writerow([x[0], x[1], x[2], f"{x[3]:.5f}", x[4]])
    return path


# ───────── 앱 화면 ─────────
def _target(app):
    """고른 면 · 곡면(곡면 설계) → 그것들, 아무것도 안 골랐으면 지금 부품 입체(놓인 자리로)."""
    try:
        import hutia_gsd_ui as GU
        sel = [x for x in GU.selection(app) if x["kind"] == "face"]
        if sel:
            got = []
            for x in sel:
                sub, whole = GU.resolve(app, x)
                y = whole if x.get("src") == "gsd" and whole is not None else sub
                if y is not None:
                    got.append(y)
            if got:
                vs = []
                for y in got:
                    vs += (y.vals() if isinstance(y, cq.Workplane) else [y])
                return (vs[0] if len(vs) == 1 else cq.Compound.makeCompound(vs)), "고른 곡면"
    except Exception:
        pass
    pi = getattr(app, "cur_part", 0)
    if pi is None or pi >= len(app.built) or app.built[pi][0] is None:
        return None, ""
    import hutia_model as M
    return M.placed(app.doc["parts"][pi], app.built[pi][0]).val(), app.doc["parts"][pi]["name"]


def _msg(app, s):
    app.statusBar().showMessage(s)
    p = getattr(app, "gsd_panel", None)
    if p is not None and getattr(p, "report", None) is not None:
        p.report.setText(s)


def show_map(app):
    """[연속성 색 지도]: 면은 가장 나쁜 이음 색(옅게), 모서리는 점마다 색(굵게)."""
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import Qt
    sh, name = _target(app)
    if sh is None:
        _msg(app, "연속성 색 지도: 부품을 만들거나 곡면을 고르세요"); return None
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        try:  # 정밀판(서버_일출 hutia_continuity_map 1211b, 0.6 붙임 룰라) — 큰 STEP 은 60초에서 끊음
            import hutia_continuity_map as _CM
            cm = _CM.to_cont_map(_CM.analyze(sh, max_seconds=60), sh)
        except ImportError:
            cm = cont_map(sh)
        pd, ed = map_polydata(sh, cm)
        try:
            import hutia_gsd_ui as GU
            GU.clear_analysis(app)
        except Exception:
            pass
        acts = []
        for d, line in ((pd, False), (ed, True)):
            a = app._actor(d, (1, 1, 1), line=line)
            mp = a.GetMapper(); mp.ScalarVisibilityOn(); mp.SetScalarModeToUseCellData(); mp.SetColorModeToDirectScalars()
            if line:
                a.GetProperty().SetLineWidth(5)
            else:
                mp.SetRelativeCoincidentTopologyPolygonOffsetParameters(-1, -1)
            app.ren.AddActor(a); acts.append(a)
        app._gsd_ana = list(getattr(app, "_gsd_ana", [])) + acts
        app.last_cont_map = cm
        app.rw.Render()
        _msg(app, f"{name}: {cont_text(cm)} — 초록 G2 · 노랑 G1 · 빨강 꺾임 · 보라 틈 · 회색 날카로움 · 검정 열림 ([색 끄기]로 지움)")
        return cm
    finally:
        QApplication.restoreOverrideCursor()


GROUP_RGB = {"틈": (0.85, 0.0, 0.85), "겹침": (0.90, 0.15, 0.10), "작은 면": (0.95, 0.60, 0.0), "짧은 모서리": (0.2, 0.4, 0.9), "형상 오류": (0.5, 0.0, 0.0)}


def _dialog_cls():
    from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, QLabel, QHeaderView,
                                   QAbstractItemView, QPushButton, QFileDialog, QFormLayout, QDoubleSpinBox)
    from PySide6.QtGui import QColor

    class QualityDialog(QDialog):
        """품질 보고서 창 — 줄을 누르면 그 면 · 모서리를 강조, [보고서 저장]은 .md 와 같은 이름 .csv 둘 다."""
        def __init__(self, app, shape, name, params=None):
            super().__init__(app)
            self.app, self.shape, self.name = app, shape, name
            self.params = dict(PARAMS, **(params or {}))
            self.setWindowTitle(f"곡면 품질 보고서 — {name}")
            lay = QVBoxLayout(self)
            fl = QFormLayout(); self.ws = {}
            for k, t, lo, hi in (("gap_max", "좁은 틈으로 볼 거리 mm", 1e-4, 100), ("small_area", "작은 면 넓이 mm²", 0, 1e6),
                                 ("small_width", "가는 면 너비 mm", 0, 100), ("small_edge", "짧은 모서리 mm", 0, 100)):
                w = QDoubleSpinBox(); w.setDecimals(4); w.setRange(lo, hi); w.setValue(float(self.params[k])); fl.addRow(t, w); self.ws[k] = w
            lay.addLayout(fl)
            self.head = QLabel(); self.head.setWordWrap(True); lay.addWidget(self.head)
            self.table = QTableWidget(0, 5); self.table.setHorizontalHeaderLabels(["분류", "종류", "대상", "값", "단위"])
            self.table.verticalHeader().hide(); self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
            self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
            self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
            self.table.itemSelectionChanged.connect(self._pick)
            lay.addWidget(self.table)
            hb = QHBoxLayout()
            b1 = QPushButton("다시 검사"); b1.clicked.connect(self.run); hb.addWidget(b1)
            b2 = QPushButton("보고서 저장…"); b2.clicked.connect(self.save); hb.addWidget(b2)
            b3 = QPushButton("닫기"); b3.clicked.connect(self.reject); hb.addWidget(b3)
            lay.addLayout(hb)
            self.resize(760, 520)
            self.run()

        def run(self):
            for k, w in self.ws.items():
                self.params[k] = w.value()
            self.r = quality(self.shape, **self.params)
            self.rows = rows(self.r)
            self.head.setText(("✔ 통과 — " if ok(self.r) else "✖ 고칠 것 있음 — ") + summary(self.r))
            t = self.table; t.setRowCount(len(self.rows))
            for i, x in enumerate(self.rows):
                for j, v in enumerate((x[0], x[1], x[2], f"{x[3]:.4f}", x[4])):
                    it = QTableWidgetItem(v)
                    if j == 0:
                        c = GROUP_RGB.get(x[0], (0.8, 0.8, 0.8)); it.setBackground(QColor(int(c[0] * 255), int(c[1] * 255), int(c[2] * 255)))
                    t.setItem(i, j, it)
            return self.r

        def _pick(self):
            i = self.table.currentRow()
            if i < 0 or i >= len(self.rows):
                return
            self.highlight(i)

        def highlight(self, i):
            x = self.rows[i]; app = self.app
            kind, ids = x[2].split(" ")[0], [int(v) for v in x[2].split(" ")[1].split(",") if v.strip().isdigit()]
            try:
                fmap = TopTools_IndexedMapOfShape(); TopExp.MapShapes_s(self.shape.wrapped, SF.TopAbs_FACE if kind == "면" else TopAbs_EDGE, fmap)
                first = True
                for k in ids:
                    s = cq.Shape.cast(fmap(k + 1))
                    app._highlight_shape(s, "face" if kind == "면" else "edge", add=not first); first = False
                app.rw.Render()
            except Exception as e:
                _msg(app, f"강조 못 함: {e}")

        def save(self, path=None):
            if path is None:
                path, _ = QFileDialog.getSaveFileName(self, "보고서 저장", f"{self.name}_곡면품질.md", "보고서 (*.md)")
                if not path:
                    return None
            cm = getattr(self.app, "last_cont_map", None)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(report_md(self.r, self.name, cm))
            report_csv(self.r, path[:-3] + ".csv" if path.endswith(".md") else path + ".csv")
            _msg(self.app, f"곡면 품질 보고서 저장: {path}")
            return path
    return QualityDialog


PARAMS = {"gap_max": 1.0, "small_area": 1.0, "small_width": 0.2, "small_edge": 0.1}


def show_report(app):
    sh, name = _target(app)
    if sh is None:
        _msg(app, "곡면 품질 보고서: 부품을 만들거나 곡면을 고르세요"); return None
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import Qt
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        dlg = _dialog_cls()(app, sh, name)
    finally:
        QApplication.restoreOverrideCursor()
    app.last_quality = dlg
    _msg(app, "곡면 품질: " + summary(dlg.r))
    if not getattr(app, "testing", False):
        dlg.show()
    return dlg


def install(app=None):
    """곡면 설계 탭 「보기 · 분석」 펼침에 두 줄(색 끄기 위). 앱이 없으면 아무것도 안 함."""
    if app is None or getattr(app, "_surfq_ui", False):
        return
    app._surfq_ui = True
    app.surf_cont_map = lambda: show_map(app)
    app.surf_quality = lambda: show_report(app)
    m = getattr(app, "gsd_view_menu", None)
    if m is None:
        return
    acts = m.actions()
    before = next((a for a in acts if a.text() == "색 끄기"), None)
    for text, fn in (("연속성 색 지도(G0 · G1 · G2)", app.surf_cont_map), ("곡면 품질 보고서…", app.surf_quality)):
        from PySide6.QtGui import QAction
        a = QAction(text, m); a.triggered.connect(lambda *_, f=fn: f())
        if before is not None:
            m.insertAction(before, a)
        else:
            m.addAction(a)
        getattr(app, "gsd_tb_actions", {})[text] = a
