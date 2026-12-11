# 휴티아 구배 색 지도(주철민 2026-12-11) — 카티아 Part Design 「Draft Analysis」 자리. 계산은 곽두팔 hutia_mold(남의 파일, 안 고침)를 꺼내 쓴다.
#   면 단위가 아니라 삼각형(점) 단위로 칠한다 — 곡면 한 장 안에서도 구배가 바뀌는 자리가 보인다(카티아처럼).
#   pull = 빼는 방향(세계 좌표). 구배각 = 90° − (법선과 pull 사이 각) = asin(법선·pull) — hutia_mold.draft_of 와 같은 정의.
#   mode "bands"(기본, 카티아 빠른 모드): 색 띠 [{"lo","hi","rgb","label"}] — 사람이 띠 경계 · 색을 고칠 수 있다.
#   mode "gradient"(카티아 전체 모드): −90°(파랑) … 0°(노랑) … +90°(초록) 연속 색, |구배|<최소 구배 자리는 빨강 테두리 띠.
#   undercut=True 면 hutia_mold.undercuts 로 막힌 면을 빨강으로 덮는다(느림 — 면마다 선 쏘기).
import math
import hutia_mold as HM

MIN_DRAFT = HM.MIN_DRAFT
UNDERCUT_RGB = (0.86, 0.15, 0.15)


def default_bands(min_draft=MIN_DRAFT):
    """카티아 기본처럼 네 띠: 코어 OK · 부족(−) · 부족(+) · 캐비티 OK."""
    m = float(min_draft)
    return [
        {"lo": -90.0, "hi": -m, "rgb": (0.11, 0.36, 0.78), "label": f"코어 쪽 구배 ≥ {m:g}°"},
        {"lo": -m, "hi": 0.0, "rgb": (0.96, 0.55, 0.12), "label": f"구배 부족(-{m:g}°~0°)"},
        {"lo": 0.0, "hi": m, "rgb": (0.98, 0.82, 0.10), "label": f"구배 부족(0°~{m:g}°)"},
        {"lo": m, "hi": 90.0, "rgb": (0.18, 0.61, 0.31), "label": f"캐비티 쪽 구배 ≥ {m:g}°"},
    ]


def band_of(angle, bands):
    """각도 → 띠 번호(경계는 위 띠, 맨 끝 90° 는 마지막 띠). 어느 띠에도 안 들면 None."""
    for k, b in enumerate(bands):
        if b["lo"] <= angle < b["hi"] or (k == len(bands) - 1 and angle == b["hi"]):
            return k
    return None


def gradient_rgb(angle, min_draft=MIN_DRAFT):
    """연속 색: −90 파랑 → 0 노랑 → +90 초록, 구배 부족 자리는 붉은 기."""
    a = max(-90.0, min(90.0, angle))
    if abs(a) < min_draft:
        return (0.92, 0.30, 0.20)
    t = abs(a) / 90.0
    yel = (0.98, 0.85, 0.15)
    end = (0.18, 0.61, 0.31) if a > 0 else (0.11, 0.36, 0.78)
    return tuple(yel[i] + (end[i] - yel[i]) * t for i in range(3))


def _unit(v):
    return HM._unit(v)


def _tri_normal(p0, p1, p2):
    ax, ay, az = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
    bx, by, bz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
    n = (ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx)
    a2 = math.sqrt(n[0] ** 2 + n[1] ** 2 + n[2] ** 2)
    return (n[0] / a2, n[1] / a2, n[2] / a2) if a2 > 1e-15 else None, a2 / 2.0


def _solid(shape):
    return shape.val() if hasattr(shape, "val") else shape


def tessellate(shape, tol=0.05, ang=0.2):
    """면마다 삼각형 — 앱 _poly_faces 와 같은 tessellate(0.05, 0.2) 라 cell 순서가 앱 그림과 같다.
    돌려주는 것: pts[(x,y,z)], tris[(a,b,c)], face_of[셀→면 번호], faces."""
    s = _solid(shape)
    faces = s.Faces()
    pts, tris, face_of = [], [], []
    for i, f in enumerate(faces):
        vs, ts = f.tessellate(tol, ang)
        base = len(pts)
        pts += [(v.x, v.y, v.z) for v in vs]
        for a, b, c in ts:
            tris.append((base + a, base + b, base + c)); face_of.append(i)
    return pts, tris, face_of, faces


def analyze(shape, pull=(0, 0, 1), min_draft=MIN_DRAFT, bands=None, mode="bands", undercut=False, mesh=None):
    """삼각형마다 구배각과 색. 돌려주는 것(dict):
      angles[셀] · rgb[셀] · band[셀](gradient 면 None) · face_of[셀] · area[셀]
      bands(쓴 띠) · stats[띠마다 {"label","area","pct"}] · faces[면마다 {"i","min","max","area"}]
      undercuts(hutia_mold.undercuts 결과, undercut=True 일 때) · pull · min_draft · mode · lines(사람 말 요약)."""
    pu = _unit(pull)
    bands = bands if bands is not None else default_bands(min_draft)
    pts, tris, face_of, faces = mesh if mesh is not None else tessellate(shape)
    # 면 방향 확인: 면 한 장마다 가장 큰 삼각형 하나를 면 법선(normalAt — 면 방향 반영)과 견주어, 반대면 그 면 삼각형을 모두 뒤집는다
    flip = {}
    best = {}
    norms, areas = [], []
    for k, (a, b, c) in enumerate(tris):
        n, ar = _tri_normal(pts[a], pts[b], pts[c])
        norms.append(n); areas.append(ar)
        i = face_of[k]
        if n is not None and (i not in best or ar > best[i][1]):
            best[i] = (k, ar)
    import cadquery as cq
    for i, (k, _) in best.items():
        a, b, c = tris[k]
        cen = cq.Vector(*[(pts[a][j] + pts[b][j] + pts[c][j]) / 3.0 for j in range(3)])
        try:
            fn = faces[i].normalAt(cen)
            n = norms[k]
            flip[i] = (fn.x * n[0] + fn.y * n[1] + fn.z * n[2]) < 0
        except Exception:
            flip[i] = False
    angles, rgb, band = [], [], []
    for k, n in enumerate(norms):
        if n is None:  # 넓이 0 삼각형 — 이웃과 같게 보이도록 면 가운데 법선으로
            fn = faces[face_of[k]].normalAt()
            n = (fn.x, fn.y, fn.z)
        elif flip.get(face_of[k]):
            n = (-n[0], -n[1], -n[2])
        d = max(-1.0, min(1.0, n[0] * pu[0] + n[1] * pu[1] + n[2] * pu[2]))
        a = math.degrees(math.asin(d))
        angles.append(a)
        if mode == "gradient":
            band.append(None); rgb.append(gradient_rgb(a, min_draft))
        else:
            bk = band_of(a, bands); band.append(bk)
            rgb.append(bands[bk]["rgb"] if bk is not None else (0.6, 0.6, 0.6))
    uc = []
    if undercut:
        uc = HM.undercuts(shape, pu, min_draft=min_draft)
        bad = {u["i"] for u in uc}
        rgb = [UNDERCUT_RGB if face_of[k] in bad else c for k, c in enumerate(rgb)]
    tot = sum(areas) or 1.0
    stats = []
    for bk, b in enumerate(bands):
        ar = sum(areas[k] for k in range(len(tris)) if band[k] == bk)
        stats.append({"label": b["label"], "area": ar, "pct": 100.0 * ar / tot, "rgb": b["rgb"]})
    per = {}
    for k in range(len(tris)):
        i = face_of[k]; q = per.setdefault(i, {"i": i, "min": 90.0, "max": -90.0, "area": 0.0})
        q["min"] = min(q["min"], angles[k]); q["max"] = max(q["max"], angles[k]); q["area"] += areas[k]
    res = {"angles": angles, "rgb": rgb, "band": band, "face_of": face_of, "area": areas, "bands": bands, "stats": stats,
           "faces": [per[i] for i in sorted(per)], "undercuts": uc, "pull": tuple(pu), "min_draft": float(min_draft), "mode": mode,
           "mesh": (pts, tris, face_of, faces)}
    res["lines"] = summary_lines(res)
    return res


def short_faces(res):
    """구배 부족 면(어느 점이라도 |구배| < 최소 구배이고 빼는 방향과 수직(±90°)이 아닌 면) — 큰 것부터."""
    m = res["min_draft"]; out = []
    for q in res["faces"]:
        lo, hi = q["min"], q["max"]
        if lo >= 89.0 or hi <= -89.0:
            continue
        if (lo < m and hi > -m):
            out.append(q)
    return sorted(out, key=lambda q: -q["area"])


def summary_lines(res):
    m = res["min_draft"]; p = res["pull"]
    out = [f"빼는 방향 ({p[0]:.3g}, {p[1]:.3g}, {p[2]:.3g}) · 최소 구배 {m:g}° · " + ("띠 색" if res["mode"] != "gradient" else "연속 색")]
    if res["mode"] != "gradient":
        for s in res["stats"]:
            out.append(f"  {s['label']}: {s['area']:.0f}㎟ ({s['pct']:.1f}%)")
    sf = short_faces(res)
    out.append(f"구배 부족 면 {len(sf)}개" + (" — " + ", ".join(f"면 {q['i']}({q['min']:.1f}°~{q['max']:.1f}°)" for q in sf[:6]) if sf else ""))
    if res["undercuts"]:
        out.append(f"언더컷 면 {len(res['undercuts'])}개 — " + ", ".join(f"면 {u['i']}" for u in res["undercuts"][:6]))
    return out


def angle_at(res, cell):
    """마우스 아래 삼각형(셀 번호)의 구배각 · 면 번호 — 카티아처럼 커서 자리 각도를 보여 줄 때."""
    if cell is None or cell < 0 or cell >= len(res["angles"]):
        return None
    return {"angle": res["angles"][cell], "face": res["face_of"][cell]}


def pull_of_face(face):
    """평면 면을 고르면 그 법선을 빼는 방향으로(카티아 「Direction: 면 고르기」)."""
    import cadquery as cq
    if face.geomType() != "PLANE":
        raise ValueError("빼는 방향은 평면 면으로 고르세요")
    n = face.normalAt()
    return (n.x, n.y, n.z)


# ── VTK(화면 · PNG) ──
def polydata(res):
    """색 지도 polydata — cell 마다 "draft_rgb"(0~255) · "draft_deg" · "face"."""
    import vtk
    pts, tris, face_of, _ = res["mesh"]
    vp, polys = vtk.vtkPoints(), vtk.vtkCellArray()
    for q in pts:
        vp.InsertNextPoint(*q)
    for a, b, c in tris:
        polys.InsertNextCell(3); polys.InsertCellPoint(a); polys.InsertCellPoint(b); polys.InsertCellPoint(c)
    pd = vtk.vtkPolyData(); pd.SetPoints(vp); pd.SetPolys(polys)
    _put_arrays(pd, res)
    fid = vtk.vtkIntArray(); fid.SetName("face")
    for i in face_of:
        fid.InsertNextValue(i)
    pd.GetCellData().AddArray(fid)
    return pd


def _put_arrays(pd, res):
    import vtk
    col = vtk.vtkUnsignedCharArray(); col.SetName("draft_rgb"); col.SetNumberOfComponents(3)
    deg = vtk.vtkFloatArray(); deg.SetName("draft_deg")
    for c, a in zip(res["rgb"], res["angles"]):
        col.InsertNextTuple3(int(c[0] * 255), int(c[1] * 255), int(c[2] * 255)); deg.InsertNextValue(a)
    cd = pd.GetCellData(); cd.RemoveArray("draft_rgb"); cd.RemoveArray("draft_deg"); cd.AddArray(col); cd.AddArray(deg)


def color_actor(actor, res):
    """앱 부품 actor(앱 _poly_faces 그림 — 셀 순서가 tessellate 와 같다)에 색 지도를 입힌다. res=None 이면 원래 색."""
    m = actor.GetMapper(); pd = m.GetInput()
    if res is None:
        m.ScalarVisibilityOff(); m.Modified(); return False
    if pd.GetNumberOfCells() != len(res["angles"]):
        raise ValueError(f"그림 삼각형 수({pd.GetNumberOfCells()})와 계산({len(res['angles'])})이 다릅니다 — 다시 계산하세요")
    _put_arrays(pd, res)
    m.SetScalarModeToUseCellFieldData(); m.SelectColorArray("draft_rgb"); m.SetColorModeToDirectScalars(); m.ScalarVisibilityOn()
    m.Modified()
    return True


def render_png(res, path, size=(720, 540), view=(1, -1.3, 0.9), legend=True):
    """색 지도를 화면 밖에서 그려 PNG 로(보고서 · 시험용). 왼쪽 위에 띠 범례 글."""
    import vtk
    pd = polydata(res)
    m = vtk.vtkPolyDataMapper(); m.SetInputData(pd)
    m.SetScalarModeToUseCellFieldData(); m.SelectColorArray("draft_rgb"); m.SetColorModeToDirectScalars(); m.ScalarVisibilityOn()
    a = vtk.vtkActor(); a.SetMapper(m)
    r = vtk.vtkRenderer(); r.SetBackground(0.98, 0.99, 0.98); r.AddActor(a)
    if legend:
        y = size[1] - 24
        rows = [(s["label"] + f"  {s['pct']:.0f}%", s["rgb"]) for s in res["stats"]] if res["mode"] != "gradient" else \
            [("+90° 캐비티", (0.18, 0.61, 0.31)), ("0° 수직 벽", (0.98, 0.85, 0.15)), ("-90° 코어", (0.11, 0.36, 0.78)),
             (f"|구배| < {res['min_draft']:g}°", (0.92, 0.30, 0.20))]
        if res["undercuts"]:
            rows.append(("언더컷", UNDERCUT_RGB))
        for text, c in rows:
            import os
            for x, s_, col in ((10, "■", c), (30, text, (0.15, 0.17, 0.2))):
                t = vtk.vtkTextActor(); t.SetInput(s_); t.SetPosition(x, y)
                tp = t.GetTextProperty(); tp.SetFontSize(15); tp.SetColor(*col)
                if os.path.exists("C:/Windows/Fonts/malgun.ttf"):
                    tp.SetFontFamily(vtk.VTK_FONT_FILE); tp.SetFontFile("C:/Windows/Fonts/malgun.ttf")
                r.AddActor2D(t)
            y -= 22
    rw = vtk.vtkRenderWindow(); rw.SetOffScreenRendering(1); rw.AddRenderer(r); rw.SetSize(*size)
    cam = r.GetActiveCamera(); cam.SetPosition(*view); cam.SetFocalPoint(0, 0, 0); cam.SetViewUp(0, 0, 1); r.ResetCamera()
    rw.Render()
    w = vtk.vtkWindowToImageFilter(); w.SetInput(rw); w.Update()
    out = vtk.vtkPNGWriter(); out.SetFileName(path); out.SetInputConnection(w.GetOutputPort()); out.Write()
    return path
