# 휴티아 실시간 실사 렌더링(곽두팔 2026-12-11) — 3DEXPERIENCE 「Live Rendering」처럼 3D 화면에서 바로 실사로 본다. 화면 없이도 쓴다(Qt 없음).
#   재질 PBR(금속성 · 거칠기 · 클리어코트) · 환경광(IBL, 스튜디오 · 야외 · 실내 또는 HDR/JPG 파일) · 바닥 그림자(섀도맵) ·
#   주변광 차폐(SSAO) · 톤매핑(노출) · FXAA 를 VTK 렌더 패스로 묶는다. 켜면 MSAA 는 0(FXAA 가 대신, 패스와 MSAA 를 같이 쓰면 경고가 난다).
#   끄면 전부 원래대로(패스 없음 · 자동 조명 · Phong). 모양 데이터 · 고르기(pick)는 건드리지 않는다 — 바닥 · 하늘 액터는 PickableOff.
import math
import os

import hutia_vtk as vtk
import hutia_engine as E

# 재질별 추가 질감: 클리어코트(플라스틱 광택) · 이방성(헤어라인 금속) — E.PRESETS 의 (색, 금속성, 거칠기)에 얹는다
EXTRA = {"플라스틱(흰색)": {"coat": 0.6}, "플라스틱(검정)": {"coat": 0.8}, "스테인리스": {"aniso": 0.35}, "알루미늄": {"aniso": 0.2},
         "투명 트라이탄(연푸른)": {"opacity": 0.45, "coat": 1.0}}
ENVS = ("studio", "outdoor", "indoor")
ENV_NAMES = {"studio": "스튜디오(부드러운 흰 조명)", "outdoor": "야외(해 · 파란 하늘)", "indoor": "실내(따뜻한 천장등)"}
DEFAULTS = {"render_on": False, "render_env": "studio", "render_skybox": False, "render_ground": True, "render_shadow": True,
            "render_ssao": True, "render_tone": "filmic", "render_exposure": 1.0, "render_fxaa": True, "render_light": 1.0}


# ───────── 환경(빛이 오는 둘레) ─────────
def _equirect(fn, w=256, h=128):
    """경위도 그림(equirectangular) 을 만든다. fn(방위각 θ[0,2π), 고도 φ[-π/2,π/2]) → (r, g, b) 선형 밝기(1 넘는 값 = 강한 빛)."""
    import numpy as np
    from vtkmodules.util.numpy_support import numpy_to_vtk
    th = (np.arange(w) + 0.5) / w * 2 * math.pi
    ph = (np.arange(h) + 0.5) / h * math.pi - math.pi / 2
    T, P = np.meshgrid(th, ph)
    rgb = np.dstack(fn(T, P)).astype(np.float32).reshape(-1, 3)
    img = vtk.vtkImageData(); img.SetDimensions(w, h, 1)
    arr = numpy_to_vtk(rgb, deep=True, array_type=vtk.VTK_FLOAT); arr.SetName("rgb"); img.GetPointData().SetScalars(arr)
    tex = vtk.vtkTexture(); tex.SetInputData(img); tex.SetColorModeToDirectScalars(); tex.MipmapOn(); tex.InterpolateOn()
    return tex


def _soft(x, lo, hi):
    import numpy as np
    return np.clip((x - lo) / max(hi - lo, 1e-6), 0, 1)


def studio_env():
    """흰 소프트박스 둘(왼쪽 위 크게 · 오른쪽 작게) + 회색 바닥 — 제품 사진 스튜디오."""
    import numpy as np
    def fn(T, P):
        up = _soft(P, -0.2, 1.2)
        base = 0.28 + 0.30 * up                                  # 하늘: 위로 갈수록 밝게(너무 밝으면 금속이 하얗게 보인다)
        key = _soft(np.cos(T - 5.4), 0.75, 0.95) * _soft(P, 0.55, 0.75) * (1 - _soft(P, 1.15, 1.3))
        fill = _soft(np.cos(T - 1.3), 0.85, 0.97) * _soft(P, 0.25, 0.4) * (1 - _soft(P, 0.75, 0.9))
        rim = _soft(np.cos(T - 3.4), 0.9, 0.98) * _soft(P, 0.9, 1.1)
        ground = (1 - _soft(P, -0.25, 0.0))
        v = base + 4.5 * key + 1.8 * fill + 2.5 * rim
        v = v * (1 - ground) + ground * (0.16 + 0.08 * _soft(P, -1.5, -0.3))
        return v, v * 0.995, v * 0.99
    return _equirect(fn)


def outdoor_env():
    """파란 하늘 · 해 · 연한 지면 — 야외."""
    import numpy as np
    def fn(T, P):
        up = _soft(P, 0.0, 1.5)
        r, g, b = 0.85 - 0.45 * up, 0.9 - 0.3 * up, 1.0
        sun = np.exp(-((T - 4.4) ** 2 + (P - 0.85) ** 2) / 0.004) * 40 + np.exp(-((T - 4.4) ** 2 + (P - 0.85) ** 2) / 0.08) * 1.5
        ground = 1 - _soft(P, -0.12, 0.02)
        gr, gg, gb = 0.32, 0.31, 0.26
        return (r * (1 - ground) + gr * ground + sun, g * (1 - ground) + gg * ground + sun * 0.95,
                b * (1 - ground) + gb * ground + sun * 0.8)
    return _equirect(fn)


def indoor_env():
    """따뜻한 천장 패널등 넷 · 베이지 벽 · 어두운 바닥 — 실내."""
    import numpy as np
    def fn(T, P):
        wall = 0.45 + 0.1 * _soft(P, -0.3, 0.6)
        panels = sum(_soft(np.cos(T - a), 0.6, 0.85) for a in (0.8, 2.4, 3.9, 5.5)) * _soft(P, 0.9, 1.05)
        ground = 1 - _soft(P, -0.2, 0.0)
        v = wall * (1 - ground) + 0.18 * ground + 3.5 * panels
        return v * 1.0, v * 0.93, v * 0.8
    return _equirect(fn)


def load_env(path):
    """HDR(.hdr) 또는 JPG · PNG 경위도 그림을 환경으로. 못 읽으면 ValueError."""
    ext = os.path.splitext(path)[1].lower()
    rd = {".hdr": vtk.vtkHDRReader, ".jpg": vtk.vtkJPEGReader, ".jpeg": vtk.vtkJPEGReader, ".png": vtk.vtkPNGReader}.get(ext)
    if rd is None or not os.path.exists(path):
        raise ValueError(f"환경 그림을 못 읽음: {path} (.hdr · .jpg · .png)")
    r = rd(); r.SetFileName(path); r.Update()
    if r.GetOutput().GetNumberOfPoints() == 0:
        raise ValueError(f"환경 그림이 비었음: {path}")
    tex = vtk.vtkTexture(); tex.SetInputConnection(r.GetOutputPort()); tex.MipmapOn(); tex.InterpolateOn()
    if ext == ".hdr":
        tex.SetColorModeToDirectScalars()
    return tex, ext != ".hdr"   # (텍스처, sRGB 인가)


def make_env(kind, path=None):
    if kind == "file" and path:
        return load_env(path)
    return {"outdoor": outdoor_env, "indoor": indoor_env}.get(kind, studio_env)(), False


# ───────── 재질 ─────────
def material_props(material, color=None):
    """재질 이름 → PBR 값 dict(color · metallic · roughness · coat · aniso · opacity)."""
    col, metal, rough = E.PRESETS.get(material, E.PRESETS["스테인리스"])
    d = {"color": tuple(color or col), "metallic": float(metal), "roughness": float(rough), "coat": 0.0, "aniso": 0.0, "opacity": 1.0}
    d.update(EXTRA.get(material, {}))
    if str(material).startswith("투명") and d["opacity"] >= 1.0:
        d["opacity"] = 0.45
    return d


def style_pbr(actor, material, color=None):
    pr = actor.GetProperty(); d = material_props(material, color)
    pr.SetInterpolationToPBR(); pr.SetColor(*d["color"]); pr.SetMetallic(d["metallic"]); pr.SetRoughness(d["roughness"])
    pr.SetCoatStrength(d["coat"]); pr.SetCoatRoughness(0.1); pr.SetAnisotropy(d["aniso"]); pr.SetOpacity(d["opacity"])
    return d


def style_phong(actor, material, color=None):
    """원래 화면 모양(hutia_app._actor 와 같게)."""
    col, _, _ = E.PRESETS.get(material, E.PRESETS["스테인리스"])
    pr = actor.GetProperty(); pr.SetInterpolationToPhong(); pr.SetColor(*(color or col))
    pr.SetMetallic(0); pr.SetRoughness(0.5); pr.SetCoatStrength(0); pr.SetAnisotropy(0)
    pr.SetSpecular(0.35); pr.SetSpecularPower(40); pr.SetAmbient(0.25); pr.SetDiffuse(0.8)
    pr.SetOpacity(0.35 if str(material).startswith("투명") else 1.0)


# ───────── 장면 ─────────
class LiveRender:
    """렌더러 하나에 실사 렌더링을 켜고 끈다. apply(opts, face_actors) 를 켜거나 설정이 바뀔 때마다, update_scene(face_actors) 를 모양이 바뀔 때마다."""

    def __init__(self, ren, rw):
        self.ren, self.rw = ren, rw
        self.on = False; self.env_key = None; self.env_tex = None; self.env_path = None
        self.ground = None; self.sky = None; self.key_light = None; self.msaa_restore = None
        self.opts = dict(DEFAULTS); self.last_frame_ms = None; self._pass = None; self._obs = None; self._marked = []; self._normals_added = []

    # 환경 텍스처는 같은 종류면 다시 만들지 않는다(프리필터 계산이 비싸다)
    def _env(self, kind, path):
        key = (kind, path if kind == "file" else None)
        if key != self.env_key or self.env_tex is None:
            self.env_tex, srgb = make_env(kind, path); self.env_key = key
            self.ren.SetEnvironmentTexture(self.env_tex, srgb)
            if self.sky is not None:
                self.sky.SetTexture(self.env_tex)
        return self.env_tex

    def _passes(self, o):
        if o["render_shadow"]:
            sh = vtk.vtkShadowMapPass(); seq = vtk.vtkSequencePass(); pc = vtk.vtkRenderPassCollection()
            sh.GetShadowMapBakerPass().SetResolution(2048)   # 기본 256 은 그림자 가장자리가 계단 · 얼룩
            pc.AddItem(sh.GetShadowMapBakerPass()); pc.AddItem(sh)
            pc.AddItem(vtk.vtkLightsPass()); pc.AddItem(vtk.vtkTranslucentPass()); pc.AddItem(vtk.vtkOverlayPass())  # 투명 부품 · 겹쳐 그리는 것도
            seq.SetPasses(pc); cam = vtk.vtkCameraPass(); cam.SetDelegatePass(seq); top = cam
        else:
            top = vtk.vtkRenderStepsPass()
        if o["render_ssao"]:
            ss = vtk.vtkSSAOPass(); ss.SetRadius(self._radius()); ss.SetBias(self._radius() * 0.06); ss.SetKernelSize(64); ss.BlurOn()
            ss.SetDelegatePass(top); top = ss
        if o["render_tone"] != "off":
            tm = vtk.vtkToneMappingPass()
            tm.SetToneMappingType(vtk.vtkToneMappingPass.GenericFilmic if o["render_tone"] == "filmic" else vtk.vtkToneMappingPass.Reinhard)
            if o["render_tone"] == "filmic":
                tm.SetGenericFilmicDefaultPresets()
            tm.SetExposure(float(o["render_exposure"])); tm.SetDelegatePass(top); top = tm
        if o["render_fxaa"]:
            fx = vtk.vtkOpenGLFXAAPass(); fx.SetDelegatePass(top); top = fx
        return top

    def _bounds(self, actors):
        b = [1e30, -1e30, 1e30, -1e30, 1e30, -1e30]
        for a in actors:
            ab = a.GetBounds()
            if ab is None or ab[0] > ab[1]:
                continue
            b = [min(b[0], ab[0]), max(b[1], ab[1]), min(b[2], ab[2]), max(b[3], ab[3]), min(b[4], ab[4]), max(b[5], ab[5])]
        if b[0] > b[1]:
            b = [-50, 50, -50, 50, -50, 50]
        self.bb = b
        return b

    def _radius(self):
        b = getattr(self, "bb", None) or [-50, 50, -50, 50, -50, 50]
        return max(0.5, 0.03 * math.dist(b[0::2], b[1::2]))

    def apply(self, opts, face_actors=()):
        """설정을 적용한다. opts 에 render_* 키(없으면 기본값). face_actors = (액터, 재질, 색) 목록."""
        o = dict(DEFAULTS); o.update({k: v for k, v in opts.items() if k in DEFAULTS}); self.opts = o
        if not o["render_on"]:
            return self.off(face_actors)
        if not self.on:
            self.msaa_restore = self.rw.GetMultiSamples(); self.on = True
        self.rw.SetMultiSamples(0)
        self._env(o["render_env"], self.env_path)
        self.ren.UseImageBasedLightingOn()
        if hasattr(self.ren, "UseSphericalHarmonicsOn"):
            self.ren.UseSphericalHarmonicsOn()
        # 하늘(환경을 배경으로)
        if o["render_skybox"] and self.sky is None:
            self.sky = vtk.vtkSkybox(); self.sky.SetProjectionToSphere(); self.sky.SetTexture(self.env_tex); self.sky.PickableOff(); self.sky.UseBoundsOff()
            self.ren.AddActor(self.sky)
        elif not o["render_skybox"] and self.sky is not None:
            self.ren.RemoveActor(self.sky); self.sky = None
        self._set_pass(self._passes(o))
        if self._obs is None:
            self._obs = self.ren.AddObserver("StartEvent", self._on_start)
        self.update_scene(face_actors)
        self._on_start(); self.warm_render()
        return True

    def _set_pass(self, p):
        old = self._pass
        self.ren.SetPass(p); self._pass = p
        if old is not None and old is not p:
            try:
                old.ReleaseGraphicsResources(self.rw)
            except Exception:
                pass

    def update_scene(self, face_actors=()):
        """모양이 바뀐 뒤: 부품 재질 · 바닥 판 · 조명 자리를 다시 맞춘다."""
        if not self.on:
            for a, mat, col in face_actors:
                style_phong(a, mat, col)
            return
        for a, mat, col in face_actors:
            style_pbr(a, mat, col)
        b = self._bounds([a for a, _, _ in face_actors]); o = self.opts
        cx, cy = (b[0] + b[1]) / 2, (b[2] + b[3]) / 2; diag = max(1.0, math.dist(b[0::2], b[1::2]))
        # 바닥 판(그림자 받는 판) — 모형 바로 아래, 지름의 3배
        if o["render_ground"]:
            if self.ground is None:
                src = vtk.vtkPlaneSource(); src.SetResolution(24, 24)   # 삼각형 둘짜리 큰 판은 SSAO 에 이음선이 보인다
                m = vtk.vtkPolyDataMapper(); m.SetInputConnection(src.GetOutputPort())
                g = vtk.vtkActor(); g.SetMapper(m); g.PickableOff(); g.UseBoundsOff(); pr = g.GetProperty()
                if hasattr(vtk.vtkShadowMapBakerPass, "RECEIVER"):   # 그림자를 받기만(섀도맵 계산에서 뺌) — 파이썬에 키가 안 나온 VTK 는 그냥 둔다
                    keys = vtk.vtkInformation(); keys.Set(vtk.vtkShadowMapBakerPass.RECEIVER(), 1); g.SetPropertyKeys(keys)
                pr.SetInterpolationToPBR(); pr.SetColor(0.82, 0.83, 0.85); pr.SetMetallic(0.0); pr.SetRoughness(0.85)
                self.ground, self.ground_src = g, src; self.ren.AddActor(g)
            r = diag * 4.0; z = b[4] - diag * 0.002
            self.ground_src.SetOrigin(cx - r, cy - r, z); self.ground_src.SetPoint1(cx + r, cy - r, z); self.ground_src.SetPoint2(cx - r, cy + r, z)
            self.ground_src.Update()
        elif self.ground is not None:
            self.ren.RemoveActor(self.ground); self.ground = None
        # 조명: 주 조명 하나(그림자를 만든다) — 모형 왼쪽 앞 위에서. 나머지 밝기는 환경광이 준다
        self.ren.AutomaticLightCreationOff(); self.ren.RemoveAllLights()
        L = vtk.vtkLight(); L.SetLightTypeToSceneLight(); L.PositionalOff()
        L.SetPosition(cx - diag * 0.9, cy - diag * 1.1, b[5] + diag * 1.6); L.SetFocalPoint(cx, cy, (b[4] + b[5]) / 2)
        L.SetIntensity(0.9 * float(o["render_light"])); L.SetColor(1.0, 0.98, 0.95)
        self.ren.AddLight(L); self.key_light = L

    def _drop_obs(self):
        if self._obs is not None:
            self.ren.RemoveObserver(self._obs); self._obs = None

    def _on_start(self, *_):
        """그리기 직전마다: ① 선 액터(모서리 선 · 강조 선 · 스케치 · 카메라 철사)를 그림자 패스에서도 그려지게 손본다 — 섀도맵 패스는 모든 액터의
        셰이더에 그림자 코드(vertexVC 씀)를 끼워 넣는데, 법선 없는 선은 VTK 가 조명 없는 셰이더(vertexVC 없음)를 만들어 컴파일이 깨져 그 선이 사라진다.
        그래서 선 폴리데이터에 법선(0,0,1)을 넣고 「조명 있음 + 주변광 1 + 확산 0.01」로 바꾼다 — 보이는 색은 그대로(주변광 = 색). 조명 없는 액터도
        같이 바꾼다. 강조 선처럼 뒤늦게 생기는 액터도 있어 매 프레임 본다. 끌 때 원래대로 돌린다.
        ② 바닥은 화면 맞춤에서 뺐으므로(UseBoundsOff) 먼 쪽 클리핑에 잘린다 — 바닥 끝까지 늘린다."""
        acts = self.ren.GetActors(); acts.InitTraversal()
        for _ in range(acts.GetNumberOfItems()):
            a = acts.GetNextActor()
            if a is None or a is self.ground or a is self.sky:
                continue
            pr = a.GetProperty(); m = a.GetMapper()
            pd = m.GetInput() if m is not None and hasattr(m, "GetInput") else None
            lines = pd is not None and hasattr(pd, "GetNumberOfLines") and pd.GetNumberOfLines() > 0
            if lines and pd.GetPointData().GetNormals() is None:
                n = vtk.vtkFloatArray(); n.SetNumberOfComponents(3); n.SetName("Normals"); n.SetNumberOfTuples(pd.GetNumberOfPoints())
                n.FillComponent(0, 0.0); n.FillComponent(1, 0.0); n.FillComponent(2, 1.0)
                pd.GetPointData().SetNormals(n); self._normals_added.append(pd)
            if not pr.GetLighting() or (pr.GetDiffuse() == 0 and pr.GetSpecular() == 0):
                self._marked.append((a, pr.GetLighting(), pr.GetAmbient(), pr.GetDiffuse(), pr.GetSpecular()))
                pr.LightingOn(); pr.SetAmbient(1.0); pr.SetDiffuse(0.01); pr.SetSpecular(0.0)
        self._extend_clip()

    def _extend_clip(self):
        g = self.ground
        if g is None:
            return
        cam = self.ren.GetActiveCamera(); n, f = cam.GetClippingRange(); p = cam.GetPosition(); b = g.GetBounds()
        far = max(math.dist(p, (x, y, b[4])) for x in (b[0], b[1]) for y in (b[2], b[3]))
        if far * 1.05 > f:
            cam.SetClippingRange(n, far * 1.05)

    def off(self, face_actors=()):
        if self.on:
            self._drop_obs()
            for a, lit, amb, dif, spec in self._marked:   # 선 · 점 액터 조명 설정 복원
                try:
                    pr = a.GetProperty(); pr.SetLighting(lit); pr.SetAmbient(amb); pr.SetDiffuse(dif); pr.SetSpecular(spec)
                except Exception:
                    pass
            self._marked = []
            for pd in self._normals_added:   # 선에 넣은 가짜 법선 빼기
                try:
                    pd.GetPointData().SetNormals(None)
                except Exception:
                    pass
            self._normals_added = []
            self._set_pass(None); self.ren.UseImageBasedLightingOff()
            if self.msaa_restore is not None:
                self.rw.SetMultiSamples(self.msaa_restore)
            for a in (self.ground, self.sky):
                if a is not None:
                    self.ren.RemoveActor(a)
            self.ground = self.sky = None
            self.ren.RemoveAllLights(); self.ren.AutomaticLightCreationOn()
            self.on = False
        for a, mat, col in face_actors:
            style_phong(a, mat, col)
        return False

    def set_env_file(self, path):
        """환경 그림 파일을 쓴다(render_env 를 'file' 로). 못 읽으면 ValueError 를 올리고 전 설정 그대로."""
        load_env(path)   # 먼저 읽어 본다
        self.env_path = path; self.env_key = None
        o = dict(self.opts); o["render_env"] = "file"; return o

    def warm_render(self):
        """새 패스 체인 · 새 액터의 첫 프레임은 VTK 가 선 액터 셰이더를 한 번 잘못 짜고(다음 프레임부터 정상) FBO 경고를 찍는다 — 그 한 장은 조용히 그린다."""
        if not self.on:
            return
        vtk.vtkObject.GlobalWarningDisplayOff()
        try:
            self.rw.Render()
        finally:
            vtk.vtkObject.GlobalWarningDisplayOn()

    def frame_ms(self, n=10):
        """프레임 시간(ms) — 지금 설정으로 n 번 그려 평균."""
        import time
        self.rw.Render(); t = time.time()
        for _ in range(n):
            self.rw.Render()
        self.last_frame_ms = (time.time() - t) / n * 1000
        return self.last_frame_ms

    def snapshot(self, path, scale=2):
        """지금 화면을 scale 배 크기 PNG 로 저장(고해상도 렌더)."""
        w2i = vtk.vtkWindowToImageFilter(); w2i.SetInput(self.rw); w2i.SetInputBufferTypeToRGB(); w2i.ReadFrontBufferOff()
        try:
            w2i.SetScale(int(scale), int(scale))
        except Exception:
            pass
        w2i.Update(); wr = vtk.vtkPNGWriter(); wr.SetFileName(path); wr.SetInputConnection(w2i.GetOutputPort()); wr.Write()
        self.rw.Render()
        return path
