# 휴티아 엔진 — 3단계 기능(속 비우기 · 구배 · 패턴 · 보스 · 리브 · 간섭 · 단면 · 나선 스윕) + 렌더링(VTK)
# 로컬에서만 돈다(네트워크 없음).
import math
import cadquery as cq


def shell_out(solid, thickness, open_sel=">Z"):
    """속 비우기: open_sel 면을 열고 thickness 만큼 벽을 남긴다."""
    return solid.faces(open_sel).shell(-abs(thickness))


def taper_extrude(pts, depth, draft_deg):
    """뽑기 구배: 위로 갈수록 draft_deg 만큼 기울여 돌출(사출 빼기 방향)."""
    return cq.Workplane("XY").polyline(pts).close().extrude(depth, taper=draft_deg)


def hole_pattern(solid, dia, points):
    """같은 지름 구멍을 여러 위치에 한 번에(위→아래 관통)."""
    bb = solid.val().BoundingBox()
    h = (bb.zmax - bb.zmin) + 20
    cut = (cq.Workplane("XY").workplane(offset=bb.zmax + 10)
           .pushPoints(points).circle(dia / 2).extrude(-h))
    return solid.cut(cut)


def linear_points(x0, y0, dx, dy, n):
    return [(x0 + i * dx, y0 + i * dy) for i in range(n)]


def circular_points(cx, cy, radius, n, start_deg=0.0):
    return [(cx + radius * math.cos(math.radians(start_deg + 360.0 * i / n)),
             cy + radius * math.sin(math.radians(start_deg + 360.0 * i / n))) for i in range(n)]


def add_boss(solid, x, y, dia, height, hole_dia=0.0):
    """보스: 윗면(zmax)에 원기둥을 세우고, 나사 구멍(hole_dia)이 있으면 뚫는다."""
    zt = solid.val().BoundingBox().zmax
    boss = cq.Workplane("XY").workplane(offset=zt - 0.01).center(x, y).circle(dia / 2).extrude(height + 0.01)
    out = solid.union(boss)
    if hole_dia > 0:
        out = out.cut(cq.Workplane("XY").workplane(offset=zt - 5).center(x, y).circle(hole_dia / 2).extrude(height + 10))
    return out


def add_rib(solid, x0, y0, x1, y1, thickness, height, z0=None):
    """리브: (x0,y0)~(x1,y1) 선을 따라 얇은 벽을 세운다. z0 를 안 주면 맨 윗면에서 위로,
    주면 그 높이에서 위로(위가 열린 컵의 안쪽 바닥에서 세울 때: z0 = 바닥 두께)."""
    zt = solid.val().BoundingBox().zmax if z0 is None else z0
    L = math.hypot(x1 - x0, y1 - y0)
    ang = math.degrees(math.atan2(y1 - y0, x1 - x0))
    rib = (cq.Workplane("XY").box(L, thickness, height + 0.01, centered=(True, True, False))
           .rotate((0, 0, 0), (0, 0, 1), ang).translate(((x0 + x1) / 2, (y0 + y1) / 2, zt - 0.01)))
    return solid.union(rib)


def interference(a, b):
    """간섭 검사: 두 부품이 겹치는 부피(mm3). 0 이면 안 겹침."""
    try:
        return abs(a.intersect(b).val().Volume())
    except Exception:
        return 0.0


def section_cut(solid, plane="XZ", offset=0.0):
    """단면 보기: 평면(XY/XZ/YZ)의 offset 위치에서 한쪽을 잘라 낸다."""
    bb = solid.val().BoundingBox()
    big = max(bb.xlen, bb.ylen, bb.zlen) * 4 + 100
    c = bb.center
    if plane == "XY":
        cutter = cq.Workplane("XY").box(big, big, big, centered=(True, True, False)).translate((c.x, c.y, offset))
    elif plane == "YZ":
        cutter = cq.Workplane("XY").box(big, big, big, centered=(False, True, True)).translate((offset, c.y, c.z))
    else:  # XZ — Y 가 큰 쪽을 자름
        cutter = cq.Workplane("XY").box(big, big, big, centered=(True, False, True)).translate((c.x, offset, c.z))
    return solid.cut(cutter)


def screw(outer_r, core_r, pitch, height, thread_w=None):
    """스크류(맷돌): 중심 기둥 + 나선 날. 원액기 스크류처럼 한 줄 날을 감는다."""
    thread_w = thread_w or pitch * 0.35
    core = cq.Workplane("XY").circle(core_r).extrude(height)
    helix = cq.Wire.makeHelix(pitch, height - pitch, core_r - 0.2)
    prof = (cq.Workplane("XZ").center(core_r - 0.2, 0)
            .polyline([(0, -thread_w / 2), (outer_r - core_r + 0.2, -thread_w / 4),
                       (outer_r - core_r + 0.2, thread_w / 4), (0, thread_w / 2)]).close())
    blade = prof.sweep(cq.Workplane(obj=helix), isFrenet=True)
    return core.union(blade.translate((0, 0, pitch / 2)))


# ───────── 렌더링 (VTK, 화면 없이 PNG) ─────────
PRESETS = {  # 재질: (색, 금속성, 거칠기)
    "스테인리스": ((0.78, 0.80, 0.82), 1.0, 0.25),
    "플라스틱(흰색)": ((0.93, 0.93, 0.92), 0.0, 0.45),
    "플라스틱(검정)": ((0.08, 0.08, 0.09), 0.0, 0.35),
    "알루미늄": ((0.72, 0.74, 0.77), 0.9, 0.4),
    "구리": ((0.85, 0.52, 0.38), 1.0, 0.3),
    "투명 트라이탄(연푸른)": ((0.70, 0.85, 0.95), 0.0, 0.1),
}


def _to_polydata(solid, tol=0.05):
    import hutia_vtk as vtk
    verts, tris = solid.val().tessellate(tol, 0.2)
    pts = vtk.vtkPoints()
    for v in verts:
        pts.InsertNextPoint(v.x, v.y, v.z)
    cells = vtk.vtkCellArray()
    for a, b, c in tris:
        cells.InsertNextCell(3); cells.InsertCellPoint(a); cells.InsertCellPoint(b); cells.InsertCellPoint(c)
    pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetPolys(cells)
    n = vtk.vtkPolyDataNormals(); n.SetInputData(pd); n.SetFeatureAngle(40); n.SplittingOn(); n.Update()
    return n.GetOutput()


def render_png(solid, path, material="스테인리스", size=(1280, 960), azim=35, elev=25, bg=(0.93, 0.95, 0.98)):
    """그림자·반사 있는 PBR 렌더링을 PNG 로 저장."""
    import hutia_vtk as vtk
    col, metal, rough = PRESETS.get(material, PRESETS["스테인리스"])
    pd = _to_polydata(solid)
    mapper = vtk.vtkPolyDataMapper(); mapper.SetInputData(pd)
    actor = vtk.vtkActor(); actor.SetMapper(mapper)
    pr = actor.GetProperty()
    pr.SetInterpolationToPhong(); pr.SetColor(*col)  # 환경맵 없는 PBR 금속은 까맣게 나와 Phong+반사광으로 표현
    pr.SetAmbient(0.35); pr.SetDiffuse(0.75 - 0.4 * metal); pr.SetSpecular(0.4 + 0.5 * metal)
    pr.SetSpecularPower(10 + 70 * (1 - rough)); pr.SetSpecularColor(*(tuple(0.6 + 0.4 * c for c in col) if metal > 0.5 else (1, 1, 1)))
    if material.startswith("투명"):
        pr.SetOpacity(0.55)

    ren = vtk.vtkRenderer(); ren.AddActor(actor)
    ren.SetBackground(*bg); ren.SetBackground2(1, 1, 1); ren.GradientBackgroundOn()
    bb = pd.GetBounds()
    cx, cy, cz = (bb[0] + bb[1]) / 2, (bb[2] + bb[3]) / 2, (bb[4] + bb[5]) / 2
    diag = math.sqrt((bb[1] - bb[0]) ** 2 + (bb[3] - bb[2]) ** 2 + (bb[5] - bb[4]) ** 2) or 1.0

    plane = vtk.vtkCubeSource()  # 그림자를 받는 바닥 판
    plane.SetBounds(cx - diag * 0.9, cx + diag * 0.9, cy - diag * 0.9, cy + diag * 0.9, bb[4] - 0.5, bb[4] - 0.01)
    pm = vtk.vtkPolyDataMapper(); pm.SetInputConnection(plane.GetOutputPort())
    pa = vtk.vtkActor(); pa.SetMapper(pm)
    pp = pa.GetProperty(); pp.SetColor(0.96, 0.96, 0.97); pp.SetAmbient(0.6); pp.SetDiffuse(0.5); pp.SetSpecular(0.0)
    ren.AddActor(pa)

    ren.RemoveAllLights()
    key = vtk.vtkLight(); key.SetLightTypeToSceneLight(); key.SetPosition(cx + diag, cy - diag, cz + diag * 1.5)
    key.SetFocalPoint(cx, cy, cz); key.SetIntensity(1.0)
    fill = vtk.vtkLight(); fill.SetLightTypeToSceneLight(); fill.SetPosition(cx - diag, cy + diag * 0.5, cz + diag * 0.5)
    fill.SetFocalPoint(cx, cy, cz); fill.SetIntensity(0.45)
    ren.AddLight(key); ren.AddLight(fill)

    cam = ren.GetActiveCamera()
    cam.SetFocalPoint(cx, cy, cz); cam.SetPosition(cx + 1, cy - 1, cz + 0.6); cam.SetViewUp(0, 0, 1)
    cam.Azimuth(azim - 35); cam.Elevation(elev - 25)
    ren.ResetCamera(); cam.Dolly(1.6)

    win = vtk.vtkRenderWindow(); win.SetOffScreenRendering(1); win.SetSize(*size); win.SetMultiSamples(8)
    win.AddRenderer(ren)
    try:  # 그림자 — 지원 안 되는 PC 에서는 건너뜀
        shadows = vtk.vtkShadowMapPass()
        seq = vtk.vtkSequencePass(); passes = vtk.vtkRenderPassCollection()
        passes.AddItem(shadows.GetShadowMapBakerPass()); passes.AddItem(shadows); seq.SetPasses(passes)
        cp = vtk.vtkCameraPass(); cp.SetDelegatePass(seq)
        ren.SetPass(cp)
    except Exception:
        pass
    win.Render()
    w2i = vtk.vtkWindowToImageFilter(); w2i.SetInput(win); w2i.ReadFrontBufferOff(); w2i.Update()
    wr = vtk.vtkPNGWriter(); wr.SetFileName(path); wr.SetInputConnection(w2i.GetOutputPort()); wr.Write()
    return path
