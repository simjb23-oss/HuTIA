# 블렌더식 사실 렌더 · 영상(김호철 2026-12-11, 준보 msg_a4510e5c 「블렌더 기능도 넣어라」) — 블렌더 설치 없이 VTK 로
#   render_scene(doc, built, path)   → 조립 전체를 부품마다 재질(PBR 금속성 · 거칠기) + 둘러싼 빛(하늘 · 바닥 반사, IBL) + 바닥 그림자 + SSAO + 톤 매핑
#   turntable(doc, built, path)      → 한 바퀴 도는 영상(MP4 · GIF, FFmpeg)
#   exploded(doc, built, path)       → 부품이 가운데에서 바깥으로 벌어졌다 모이는 분해 영상
# 화면: 렌더 작업대에 [사실 렌더] · [턴테이블] · [분해 영상] 단추
import math
import os
import shutil
import subprocess
import tempfile

import numpy as np

# 재질 이름(부품 속성) → (색, 금속성, 거칠기, 불투명도). 못 찾으면 흰 플라스틱
MATS = [
    (("스테인", "SUS", "STS"), ((0.80, 0.81, 0.83), 1.0, 0.22, 1.0)),
    (("알루미늄", "AL"), ((0.85, 0.86, 0.88), 1.0, 0.35, 1.0)),
    (("구리", "황동"), ((0.90, 0.60, 0.42), 1.0, 0.28, 1.0)),
    (("트라이탄", "TRITAN", "투명", "PC"), ((0.78, 0.90, 0.98), 0.0, 0.05, 0.45)),
    (("검정", "BLACK"), ((0.05, 0.05, 0.06), 0.0, 0.35, 1.0)),
    (("실리콘", "고무", "패킹"), ((0.92, 0.92, 0.90), 0.0, 0.7, 1.0)),
    (("POM", "PP", "ABS", "PA", "흰", "플라스틱"), ((0.94, 0.94, 0.93), 0.0, 0.42, 1.0)),
]
DEFAULT = ((0.94, 0.94, 0.93), 0.0, 0.42, 1.0)


def material(name):
    s = str(name or "").upper()
    for keys, v in MATS:
        if any(k.upper() in s for k in keys):
            return v
    return DEFAULT


def _vtk():
    import hutia_vtk as vtk
    return vtk


def _poly(shape, tol=0.05):
    import hutia_thickness as TH
    vtk = _vtk()
    p, t, _ = TH.mesh_of(shape, tol)
    pts = vtk.vtkPoints(); cells = vtk.vtkCellArray()
    for q in p:
        pts.InsertNextPoint(*q)
    for a, b, c in t:
        cells.InsertNextCell(3); cells.InsertCellPoint(int(a)); cells.InsertCellPoint(int(b)); cells.InsertCellPoint(int(c))
    pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetPolys(cells)
    n = vtk.vtkPolyDataNormals(); n.SetInputData(pd); n.SetFeatureAngle(35); n.SplittingOn(); n.ComputePointNormalsOn(); n.Update()
    return n.GetOutput()


def parts_of(doc, built):
    """[(이름, OCC 모양(놓인 자리), 재질 이름)] — 숨긴 · 꺼진 부품과 아직 못 만든 부품은 뺀다."""
    import hutia_model as M
    out = []
    for i, p in enumerate(doc["parts"]):
        if i >= len(built) or built[i][0] is None or p.get("hidden") or p.get("suppressed"):
            continue
        try:
            s = M.placed(p, built[i][0]).val()
        except Exception:
            s = built[i][0].val()
        out.append((p["name"], s, p.get("material", "")))
    return out


def _sky(size=256):
    """하늘(위 밝음) · 수평선 · 바닥(어두운 회색) 그라데이션 큐브맵 — 금속이 비출 둘레."""
    vtk = _vtk()
    from vtkmodules.util.numpy_support import numpy_to_vtk
    tex = vtk.vtkTexture(); tex.CubeMapOn(); tex.MipmapOn(); tex.InterpolateOn()
    u = np.linspace(-1, 1, size)
    X, Y = np.meshgrid(u, u)
    # 면 차례 +X −X +Y −Y +Z −Z, 위는 +Z(휴티아 Z 위)
    dirs = [lambda: (np.ones_like(X), -Y, -X), lambda: (-np.ones_like(X), -Y, X), lambda: (X, np.ones_like(X), Y),
            lambda: (X, -np.ones_like(X), -Y), lambda: (X, -Y, np.ones_like(X)), lambda: (-X, -Y, -np.ones_like(X))]
    for k, f in enumerate(dirs):
        dx, dy, dz = f(); L = np.sqrt(dx * dx + dy * dy + dz * dz); up = (dy / L)   # VTK 큐브맵은 +Y 가 위
        sky = np.array([0.80, 0.88, 1.0]); hor = np.array([1.0, 0.98, 0.95]); gnd = np.array([0.35, 0.35, 0.37])
        a = np.clip(up, 0, 1)[..., None]; b = np.clip(-up, 0, 1)[..., None]
        c = hor * (1 - a) * (1 - b) + sky * a + gnd * b
        soft = np.exp(-((dx / L - 0.5) ** 2 + (up - 0.7) ** 2 + (dz / L - 0.3) ** 2) * 12)[..., None]   # 창문 같은 밝은 자리(반사 하이라이트)
        c = np.clip(c + soft * 1.5, 0, 1)
        img = (c * 255).astype(np.uint8).reshape(-1, 3)
        im = vtk.vtkImageData(); im.SetDimensions(size, size, 1)
        im.GetPointData().SetScalars(numpy_to_vtk(img, deep=True, array_type=vtk.VTK_UNSIGNED_CHAR))
        tex.SetInputDataObject(k, im)
    return tex


class Scene:
    """부품 액터 · 바닥 · 빛 · 카메라를 한 번 만들고 render(azim, offsets) 로 여러 장."""

    def __init__(self, parts, size=(1600, 1200), quality="high"):
        vtk = _vtk()
        self.vtk = vtk; self.size = size
        self.ren = ren = vtk.vtkRenderer()
        self.actors = []
        lo = np.array([1e18] * 3); hi = -lo
        for name, shape, mat in parts:
            pd = _poly(shape, 0.03 if quality == "high" else 0.1)
            b = np.array(pd.GetBounds()).reshape(3, 2); lo = np.minimum(lo, b[:, 0]); hi = np.maximum(hi, b[:, 1])
            m = vtk.vtkPolyDataMapper(); m.SetInputData(pd)
            a = vtk.vtkActor(); a.SetMapper(m)
            col, metal, rough, op = material(mat)
            pr = a.GetProperty(); pr.SetInterpolationToPBR(); pr.SetColor(*col); pr.SetMetallic(metal); pr.SetRoughness(rough)
            pr.SetOpacity(op)
            ren.AddActor(a); self.actors.append((name, a, (b[:, 0] + b[:, 1]) / 2))
        self.lo, self.hi = lo, hi
        self.c = (lo + hi) / 2; self.diag = float(np.linalg.norm(hi - lo)) or 1.0
        c, d = self.c, self.diag
        # 둥근 받침(사진관 바닥) — 그림자 받는 자리만. 가장자리는 배경 아래쪽 색과 맞춰 녹게
        fl = vtk.vtkDiskSource(); fl.SetInnerRadius(0); fl.SetOuterRadius(2.2 * d); fl.SetCircumferentialResolution(160)
        fm = vtk.vtkPolyDataMapper(); fm.SetInputConnection(fl.GetOutputPort())
        self.floor = fa = vtk.vtkActor(); fa.SetMapper(fm); fa.SetPosition(c[0], c[1], lo[2] - 0.002 * d)
        fp = fa.GetProperty(); fp.SetInterpolationToPBR(); fp.SetColor(0.97, 0.97, 0.97); fp.SetMetallic(0); fp.SetRoughness(0.85)
        ren.AddActor(fa)
        ren.SetBackground(0.66, 0.66, 0.67); ren.SetBackground2(0.95, 0.95, 0.96); ren.GradientBackgroundOn()
        try:
            ren.UseImageBasedLightingOn(); ren.SetEnvironmentTexture(_sky(), False)
        except Exception:
            pass
        ren.RemoveAllLights()
        for pos, inten, cone in (((1.0, -0.8, 1.6), 0.9, 40), ((-1.2, -0.4, 0.8), 0.35, 60), ((-0.2, 1.3, 1.0), 0.5, 50)):   # 주 · 보조 · 뒤 빛
            L = vtk.vtkLight(); L.SetLightTypeToSceneLight(); L.SetPositional(False)   # 해 같은 평행광 — 바닥에 둥근 빛 자국이 안 남음
            L.SetPosition(*(c + np.array(pos) * d * 1.6)); L.SetFocalPoint(*c); L.SetIntensity(inten); ren.AddLight(L)
        self.win = win = vtk.vtkRenderWindow(); win.SetOffScreenRendering(1); win.SetSize(*size); win.AddRenderer(ren)
        self._passes(quality)

    def _passes(self, quality):
        """둘러싼 빛 가림(SSAO — 바닥에 닿는 곳 · 틈이 어두워짐) + 필름 톤 + 계단 지우기. 그림자 지도(vtkShadowMapPass)는
        바닥에 띠 · 얼룩이 생겨 뺐다(김호철 2026-12-11 시험 캡처)."""
        vtk = self.vtk
        try:
            last = vtk.vtkRenderStepsPass()
            try:
                ss = vtk.vtkSSAOPass(); ss.SetRadius(0.06 * self.diag); ss.SetKernelSize(256 if quality == "high" else 128)
                ss.SetBias(0.002 * self.diag); ss.BlurOn(); ss.SetDelegatePass(last); last = ss
            except Exception:
                pass
            try:
                tm = vtk.vtkToneMappingPass(); tm.SetToneMappingType(vtk.vtkToneMappingPass.GenericFilmic); tm.SetGenericFilmicDefaultPresets()
                tm.SetExposure(1.1); tm.SetDelegatePass(last); last = tm
            except Exception:
                pass
            fx = vtk.vtkOpenGLFXAAPass(); fx.SetDelegatePass(last)
            self.ren.SetPass(fx)
        except Exception:
            self.win.SetMultiSamples(8)

    def _bounds(self):
        lo = np.array([1e18] * 3); hi = -lo
        for _, a, _ in self.actors:
            b = np.array(a.GetBounds()).reshape(3, 2); lo = np.minimum(lo, b[:, 0]); hi = np.maximum(hi, b[:, 1])
        return lo, hi

    def camera(self, azim=35.0, elev=22.0, zoom=1.0):
        """지금 놓인 부품(분해로 옮긴 것 포함)이 다 들어오게."""
        lo, hi = self._bounds(); c = (lo + hi) / 2; d = float(np.linalg.norm(hi - lo)) or 1.0
        cam = self.ren.GetActiveCamera()
        a, e = math.radians(azim), math.radians(elev)
        r = d * 0.5 / math.tan(math.radians(15)) * 1.15
        cam.SetFocalPoint(*c); cam.SetViewUp(0, 0, 1)
        cam.SetPosition(c[0] + r * math.cos(e) * math.sin(a), c[1] - r * math.cos(e) * math.cos(a), c[2] + r * math.sin(e))
        cam.SetViewAngle(30); self.ren.ResetCameraClippingRange(); cam.Zoom(zoom)

    def explode(self, k):
        """k=0 제자리 · 1 다 벌어짐. 옆으로는 가운데에서 부품 가운데 쪽으로, 위로는 낮은 부품부터 차례로 쌓듯(바닥 아래로는 안 감)."""
        zs = sorted(pc[2] for _, _, pc in self.actors)
        for _, a, pc in self.actors:
            v = (pc - self.c) * np.array([1, 1, 0]); n = np.linalg.norm(v)
            side = v / n * 0.5 * self.diag if n > 0.05 * self.diag else np.zeros(3)
            up = np.array([0, 0, zs.index(pc[2]) * 0.45 * self.diag])
            a.SetPosition(*((side + up) * k))

    def shot(self, path):
        vtk = self.vtk
        self.win.Render()
        w2i = vtk.vtkWindowToImageFilter(); w2i.SetInput(self.win); w2i.ReadFrontBufferOff(); w2i.Update()
        wr = vtk.vtkPNGWriter(); wr.SetFileName(path); wr.SetInputConnection(w2i.GetOutputPort()); wr.Write()
        return path


def render_scene(doc, built, path, size=(1600, 1200), azim=35.0, elev=22.0, quality="high", explode=0.0):
    parts = parts_of(doc, built)
    if not parts:
        raise ValueError("렌더할 부품이 없습니다")
    sc = Scene(parts, size, quality); sc.explode(explode); sc.camera(azim, elev)
    return sc.shot(path)


# 영상 코덱 — 묶은 판의 FFmpeg 는 LGPL 이라 libx264 가 없다 → 되는 것을 차례로(룰라 0.6.1)
H264_CODECS = ("libx264", "libopenh264", "h264_mf", "mpeg4")


def ffmpeg():
    here = os.path.dirname(os.path.abspath(__file__))
    import sys
    for p in (os.path.join(os.path.dirname(sys.executable), "engine", "ffmpeg.exe"),   # 설치 폴더 {app}/engine/ffmpeg.exe(0.6.1)
              shutil.which("ffmpeg"), os.path.join(here, "..", "engine", "ffmpeg.exe"),
              os.path.expanduser(r"~\.genteam\agents\agent_n0aqb8ehx1bh\tools\ffmpeg\bin\ffmpeg.exe")):
        if p and os.path.exists(p):
            return p
    return None


def _encode(frames_dir, path, fps):
    ff = ffmpeg()
    if ff is None:
        raise RuntimeError("FFmpeg 가 없어 영상으로 못 묶습니다(그림은 " + frames_dir + " 에 있음)")
    src = os.path.join(frames_dir, "f%04d.png")
    if path.lower().endswith(".gif"):
        cmd = [ff, "-y", "-framerate", str(fps), "-i", src, "-vf", "fps=%d,scale=720:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse" % fps, path]
    else:
        err = None
        for cv in H264_CODECS:
            q = ["-crf", "18"] if cv == "libx264" else (["-q:v", "3"] if cv == "mpeg4" else ["-b:v", "8M"])
            cmd = [ff, "-y", "-framerate", str(fps), "-i", src, "-c:v", cv, "-pix_fmt", "yuv420p", *q, "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", path]
            r = subprocess.run(cmd, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if r.returncode == 0 and os.path.exists(path) and os.path.getsize(path) > 0:
                return path
            err = r.stderr.decode("utf-8", "replace")[-300:]
        raise RuntimeError("FFmpeg 로 영상을 못 묶었습니다: " + (err or ""))
    subprocess.run(cmd, check=True, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return path


def _movie(doc, built, path, frames, fps, size, quality, step, progress=None):
    parts = parts_of(doc, built)
    if not parts:
        raise ValueError("렌더할 부품이 없습니다")
    sc = Scene(parts, size, quality)
    tmp = tempfile.mkdtemp(prefix="hutia_movie_")
    for i in range(frames):
        step(sc, i / frames)
        sc.shot(os.path.join(tmp, f"f{i:04d}.png"))
        if progress:
            progress(i + 1, frames)
    out = _encode(tmp, path, fps)
    shutil.rmtree(tmp, ignore_errors=True)
    return out


def turntable(doc, built, path, seconds=6, fps=30, size=(1280, 960), quality="normal", elev=20.0, progress=None):
    return _movie(doc, built, path, int(seconds * fps), fps, size, quality, lambda sc, t: sc.camera(35 + 360 * t, elev), progress)


def exploded(doc, built, path, seconds=6, fps=30, size=(1280, 960), quality="normal", progress=None):
    def step(sc, t):
        k = 0.5 - 0.5 * math.cos(2 * math.pi * min(1.0, t * 1.25))   # 벌어졌다 모임(끝 20% 는 멈춤)
        sc.explode(k); sc.camera(35 + 40 * t, 22)
    return _movie(doc, built, path, int(seconds * fps), fps, size, quality, step, progress)


# ───────── 화면 ─────────
TR_BL = {
    "bl_render": ("사실 렌더", "Photoreal render", "真实感渲染"),
    "bl_turn": ("턴테이블", "Turntable", "转台动画"),
    "bl_explode": ("분해 영상", "Exploded video", "爆炸动画"),
}


def _run(app, kind):
    from PySide6.QtWidgets import QFileDialog, QMessageBox, QApplication, QProgressDialog
    from PySide6.QtCore import Qt
    name = {"render": ("render.png", "PNG (*.png)"), "turn": ("turntable.mp4", "MP4 (*.mp4);;GIF (*.gif)"),
            "explode": ("exploded.mp4", "MP4 (*.mp4);;GIF (*.gif)")}[kind]
    path, _ = QFileDialog.getSaveFileName(app, app.t("bl_" + kind), name[0], name[1])
    if not path:
        return None
    dlg = None
    if kind != "render" and not getattr(app, "testing", False):
        dlg = QProgressDialog("그림을 만드는 중…", None, 0, 100, app); dlg.setWindowModality(Qt.WindowModal); dlg.show()

    def prog(i, n):
        if dlg is not None:
            dlg.setValue(int(100 * i / n)); QApplication.processEvents()
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        if kind == "render":
            render_scene(app.doc, app.built, path)
        elif kind == "turn":
            turntable(app.doc, app.built, path, progress=prog)
        else:
            exploded(app.doc, app.built, path, progress=prog)
    except Exception as e:
        QApplication.restoreOverrideCursor()
        QMessageBox.warning(app, "휴티아", f"만들지 못했습니다: {e}"); return None
    finally:
        if dlg is not None:
            dlg.close()
    QApplication.restoreOverrideCursor()
    app.statusBar().showMessage(f"저장: {path}")
    return path


def install(app):
    if getattr(app, "blender_ui", False):
        return
    import hutia_app as H
    from PySide6.QtWidgets import QToolButton
    from PySide6.QtCore import Qt, QSize
    for k, v in TR_BL.items():
        H.TR.setdefault(k, v)
    page = app.tabs.widget(app.wb_keys.index("wb_render")) if "wb_render" in app.wb_keys else None
    app.bl_buttons = {}
    for key, glyph, kind in (("bl_render", "◐", "render"), ("bl_turn", "↻", "turn"), ("bl_explode", "✣", "explode")):
        if page is None:
            break
        hl = page.layout()
        at = next((i for i in range(hl.count()) if hl.itemAt(i).spacerItem() is not None), hl.count())
        b = QToolButton(); b.setIcon(app._icon(glyph)); b.setIconSize(QSize(30, 30)); b.setText(app.t(key))
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setAutoRaise(True); b.setMinimumWidth(62); b.setObjectName(key)
        b.clicked.connect(lambda _=False, k=kind: _run(app, k))
        hl.insertWidget(at, b); app.tool_btns.append((b, key)); app.bl_buttons[key] = b
    app.blender_ui = True
