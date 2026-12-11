# 휴티아 곡면 점검 화면 — 곡률 색 지도 · 제브라 줄무늬 · 면 이음(틈 · 꺾임 · 곡률) 표 (박철중)
# 앱 3D 화면의 면 actor(app.pick_index: (부품 번호, "face", 면 목록, polydata))에 꼭짓점 색을 입힌다. 계산은 hutia_surface.
import numpy as np
from PySide6.QtWidgets import QDialog, QVBoxLayout, QTableWidget, QTableWidgetItem, QLabel, QHeaderView, QAbstractItemView, QDialogButtonBox
from PySide6.QtGui import QColor

import hutia_surface as SF

GRADE_RGB = {"G2": (0.10, 0.65, 0.25), "G1": (0.95, 0.70, 0.05), "꺾임(G0)": (0.90, 0.20, 0.10), "틈": (0.85, 0.0, 0.85)}


def _face_actors(app, pi=None):
    for a, info in app.pick_index.items():
        if info[1] == "face" and (pi is None or info[0] == pi):
            yield a, info


def _points_and_faces(pd):
    from vtkmodules.util.numpy_support import vtk_to_numpy
    pts = vtk_to_numpy(pd.GetPoints().GetData()).astype(float)
    fid_cells = vtk_to_numpy(pd.GetCellData().GetArray("face"))
    conn = vtk_to_numpy(pd.GetPolys().GetConnectivityArray()).reshape(-1, 3)
    fids = np.full(len(pts), -1, int)
    fids[conn.ravel()] = np.repeat(fid_cells, 3)
    return pts, fids


def _unplace(app, pi, pts):
    import math
    pl = app.doc["parts"][pi]["placement"]
    q = pts - [pl["x"], pl["y"], pl["z"]]
    if pl.get("rz"):
        t = -math.radians(pl["rz"]); c, s = math.cos(t), math.sin(t)
        q = np.stack([c * q[:, 0] - s * q[:, 1], s * q[:, 0] + c * q[:, 1], q[:, 2]], 1)
    return q


def _paint(actor, pd, rgb, name):
    from vtkmodules.util.numpy_support import numpy_to_vtk
    arr = numpy_to_vtk(np.ascontiguousarray(rgb, dtype=np.uint8), deep=True); arr.SetName(name)
    pd.GetPointData().AddArray(arr)
    m = actor.GetMapper()
    m.SetScalarModeToUsePointFieldData(); m.SelectColorArray(name); m.SetColorModeToDirectScalars(); m.ScalarVisibilityOn(); m.Modified()
    actor.GetProperty().SetOpacity(1.0)


def diverging(v, lim):
    """곡률 색: 음(안으로 오목) 파랑 · 0 흰 · 양(볼록) 빨강, ±lim 에서 끝."""
    t = np.clip(np.asarray(v) / max(lim, 1e-12), -1, 1)
    r = np.where(t > 0, 1.0, 1.0 + t); b = np.where(t < 0, 1.0, 1.0 - t); g = 1.0 - np.abs(t)
    return (np.stack([r, g, b], -1) * 255).astype(np.uint8)


def curvature_colors(app, pi=None, kind="mean"):
    """부품 면에 곡률 색(평균 또는 가우스). 돌려줌 = {부품 번호: (최소, 최대, 색 끝 값)}."""
    out = {}
    for a, info in list(_face_actors(app, pi)):
        p = info[0]; pd = info[3]; solid = app.built[p][0]
        pts, fids = _points_and_faces(pd)
        k = SF.curvature_points(solid, _unplace(app, p, pts), fids)
        v = k[:, 2] if kind == "mean" else k[:, 3]
        lim = float(np.percentile(np.abs(v), 98)) or 1e-6
        _paint(a, pd, diverging(-v, lim), "curv_rgb")  # 바깥 법선 기준 볼록 = 음수 곡률 → 빨강
        out[p] = (float(v.min()), float(v.max()), lim)
    app.rw.Render()
    return out


def zebra_colors(app, pi=None, stripes=14):
    """제브라 줄무늬(지금 시선 기준 반사). 줄이 끊기면 틈, 꺾이면 G1 아님(꺾임), 굵기가 갑자기 바뀌면 G2 아님."""
    import math
    cam = app.ren.GetActiveCamera()
    view = np.array(cam.GetFocalPoint()) - np.array(cam.GetPosition())
    for a, info in list(_face_actors(app, pi)):
        p = info[0]; solid = app.built[p][0]
        pd = fine_poly(app, p)  # 줄무늬는 촘촘한 삼각형 + 곡면의 정확한 법선으로(거친 삼각형 법선이면 얼룩진다)
        a.GetMapper().SetInputData(pd)
        pts, fids = _points_and_faces(pd)
        N = SF.normals_points(solid, _unplace(app, p, pts), fids)
        pl = app.doc["parts"][p]["placement"]
        if pl.get("rz"):
            t = math.radians(pl["rz"]); c, s = math.cos(t), math.sin(t)
            N = np.stack([c * N[:, 0] - s * N[:, 1], s * N[:, 0] + c * N[:, 1], N[:, 2]], 1)
        ph = SF.zebra_phase(N, view, stripes)
        from vtkmodules.util.numpy_support import numpy_to_vtk
        arr = numpy_to_vtk(np.ascontiguousarray(ph, dtype=np.float64), deep=True); arr.SetName("zebra_t")
        pd.GetPointData().AddArray(arr)
        z = (np.floor(ph) % 2).astype(np.uint8)  # 시험 · 다른 쓰임용 0/1
        rgb = np.where(z[:, None] == 1, 20, 245).repeat(3, 1)
        arr2 = numpy_to_vtk(np.ascontiguousarray(rgb, dtype=np.uint8), deep=True); arr2.SetName("zebra_rgb"); pd.GetPointData().AddArray(arr2)
        lut = vtk_lut(2 * stripes)
        m = a.GetMapper(); m.SetLookupTable(lut); m.SetScalarRange(0, 2 * stripes); m.InterpolateScalarsBeforeMappingOn()
        m.SetScalarModeToUsePointFieldData(); m.SelectColorArray("zebra_t"); m.SetColorModeToMapScalars(); m.ScalarVisibilityOn(); m.Modified()
        a.GetProperty().SetOpacity(1.0)
    app.rw.Render()


def vtk_lut(n):
    """흰 · 검 번갈아 n 칸(칸마다 64 단계라 경계가 칼같이)."""
    import hutia_vtk as vtk
    lut = vtk.vtkLookupTable(); k = 64 * n; lut.SetNumberOfTableValues(k); lut.SetRange(0, n)
    for i in range(k):
        c = 0.08 if (i // 64) % 2 else 0.96
        lut.SetTableValue(i, c, c, c, 1.0)
    lut.Build()
    return lut


def fine_poly(app, pi):
    """제브라용 촘촘한 삼각형(각도 0.05 rad). 면 번호(cell "face")는 그대로."""
    import hutia_vtk as vtk
    import hutia_model as M
    s = M.placed(app.doc["parts"][pi], app.built[pi][0])
    pts, polys, fid = vtk.vtkPoints(), vtk.vtkCellArray(), vtk.vtkIntArray(); fid.SetName("face")
    for i, f in enumerate(s.val().Faces()):
        vs, ts = f.tessellate(0.01, 0.05)
        base = pts.GetNumberOfPoints()
        for v in vs:
            pts.InsertNextPoint(v.x, v.y, v.z)
        for x, y, z in ts:
            polys.InsertNextCell(3); polys.InsertCellPoint(base + x); polys.InsertCellPoint(base + y); polys.InsertCellPoint(base + z)
            fid.InsertNextValue(i)
    pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetPolys(polys); pd.GetCellData().AddArray(fid)
    n = vtk.vtkPolyDataNormals(); n.SetInputData(pd); n.SplittingOff(); n.Update()
    return n.GetOutput()


def continuity_rows(app, pi):
    return SF.continuity(app.built[pi][0])


def draw_continuity(app, pi, rows):
    """이음 등급별로 모서리를 굵게 색칠(G2 초록 · G1 노랑 · 꺾임 빨강 · 틈 보라). 날카로운 모서리는 그대로."""
    from OCP.TopoDS import TopoDS  # noqa: F401
    import hutia_model as M
    solid = M.placed(app.doc["parts"][pi], app.built[pi][0])
    edges = solid.val().Edges()
    for r in rows:
        col = GRADE_RGB.get(r["grade"])
        if col is None:
            continue
        app._highlight_shape(edges[r["edge"]], "edge", add=True)
        a = app.hl_actors[-1]; a.GetProperty().SetColor(*col); a.GetProperty().SetLineWidth(5)
    app.rw.Render()


class ContinuityDialog(QDialog):
    def __init__(self, app, pi, rows):
        super().__init__(app)
        self.setWindowTitle(f"면 이음 검사 — {app.doc['parts'][pi]['name']}")
        lay = QVBoxLayout(self)
        smooth = [r for r in rows if r["grade"] != "날카로움"]
        cnt = {g: sum(1 for r in smooth if r["grade"] == g) for g in ("G2", "G1", "꺾임(G0)", "틈")}
        lay.addWidget(QLabel(f"매끈해야 할 이음 {len(smooth)}곳 — G2(곡률 이어짐) {cnt['G2']} · G1(접선만) {cnt['G1']} · 꺾임 {cnt['꺾임(G0)']} · 틈 {cnt['틈']}"
                             f"  (날카로운 모서리 {len(rows) - len(smooth)}곳은 뺌)"))
        t = QTableWidget(len(smooth), 7); t.setHorizontalHeaderLabels(["등급", "모서리", "면", "길이 mm", "틈 mm", "꺾임 °", "곡률 차 1/mm"])
        t.verticalHeader().hide(); t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        for i, r in enumerate(sorted(smooth, key=lambda r: ["틈", "꺾임(G0)", "G1", "G2"].index(r["grade"]))):
            vals = [r["grade"], str(r["edge"]), f"{r['faces'][0]} · {r['faces'][1]}" + (" (이음매)" if r["seam"] else ""), f"{r['len']:.1f}",
                    f"{r['gap']:.4f}", f"{r['angle']:.3f}", f"{r['dk']:.5f}"]
            for j, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if j == 0:
                    c = GRADE_RGB[r["grade"]]; it.setBackground(QColor(int(c[0] * 255), int(c[1] * 255), int(c[2] * 255)))
                t.setItem(i, j, it)
        lay.addWidget(t)
        lay.addWidget(QLabel("판정: 틈 > 0.01mm · 꺾임 > 0.5° · 곡률 차 > max(0.002, 두 면 곡률의 10%) 이면 한 단계 아래로."))
        bb = QDialogButtonBox(QDialogButtonBox.Close); bb.rejected.connect(self.reject); bb.accepted.connect(self.accept); lay.addWidget(bb)
        self.resize(720, 420)
        self.table = t; self.counts = cnt
