# hutia_render 자체 시험(화면 없이 VTK 창만) — 재질 · 환경 · 바닥 그림자 · SSAO · 톤매핑 · 켜고 끄기 복원 · 고해상도 저장 · 환경 파일.
import os, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
import hutia_vtk as vtk
import hutia_engine as E
import hutia_render as R

ok = bad = 0
def check(name, cond, info=""):
    global ok, bad
    if cond: ok += 1; print("통과", name, info)
    else: bad += 1; print("실패", name, info)

t0 = time.time(); out = tempfile.mkdtemp(prefix="hutia_render_")
rw = vtk.vtkRenderWindow(); rw.SetSize(640, 480); rw.SetMultiSamples(4); rw.SetWindowName("hutia_render selftest")
ren = vtk.vtkRenderer(); ren.SetBackground(0.86, 0.90, 0.93); ren.SetBackground2(1, 1, 1); ren.GradientBackgroundOn(); rw.AddRenderer(ren)

def actor(solid, mat):
    pd = E._to_polydata(solid); m = vtk.vtkPolyDataMapper(); m.SetInputData(pd); a = vtk.vtkActor(); a.SetMapper(m)
    col, _, _ = E.PRESETS[mat]; a.GetProperty().SetColor(*col); a.GetProperty().SetInterpolationToPhong(); ren.AddActor(a); return a
shapes = [(cq.Workplane().box(40, 40, 20).edges("|Z").fillet(6), "스테인리스"),
          (cq.Workplane().sphere(14).translate((45, 0, 14)), "플라스틱(흰색)"),
          (cq.Workplane().circle(12).extrude(30).translate((-45, 0, 0)), "투명 트라이탄(연푸른)"),
          (cq.Workplane().box(20, 60, 8).translate((0, 55, 4)).edges("|X").fillet(3), "구리")]
faces = [(actor(s, m), m, None) for s, m in shapes]
ren.ResetCamera(); cam = ren.GetActiveCamera(); cam.Azimuth(35); cam.Elevation(25); ren.ResetCamera(); rw.Render()
# 재질 표
for m in E.PRESETS:
    d = R.material_props(m); check(f"재질 {m}", 0 <= d["metallic"] <= 1 and 0 < d["roughness"] <= 1 and 0 < d["opacity"] <= 1, d)
check("투명은 반투명", R.material_props("투명 트라이탄(연푸른)")["opacity"] < 1)
check("부품 색 우선", R.material_props("구리", (0.1, 0.2, 0.3))["color"] == (0.1, 0.2, 0.3))
# 켜기
LR = R.LiveRender(ren, rw)
on = LR.apply({"render_on": True}, faces); rw.Render()
check("켜짐", on and LR.on and ren.GetPass() is not None and ren.GetUseImageBasedLighting())
check("MSAA 0 (FXAA 대신)", rw.GetMultiSamples() == 0)
check("PBR 재질", all(a.GetProperty().GetInterpolation() == vtk.VTK_PBR for a, _, _ in faces))
check("금속성 반영", faces[0][0].GetProperty().GetMetallic() == 1.0 and faces[1][0].GetProperty().GetMetallic() == 0.0)
check("클리어코트", faces[1][0].GetProperty().GetCoatStrength() > 0)
check("바닥 판 있음 · 고르기 안 됨", LR.ground is not None and not LR.ground.GetPickable())
gb = LR.ground.GetBounds(); bb = LR.bb
check("바닥이 모형 아래 · 더 넓음", gb[5] <= bb[4] and gb[0] < bb[0] and gb[1] > bb[1], (gb, bb))
check("주 조명 하나", ren.GetLights().GetNumberOfItems() == 1 and not ren.GetAutomaticLightCreation())
ms = LR.frame_ms(10); check("프레임 시간 잼", ms > 0, f"{ms:.1f} ms/프레임(640×480, 전부 켬)")
# 투명 부품이 보이는가(투명 패스가 체인에 있어야 한다): 원통 가운데 픽셀이 배경색과 다름
def pixel_at(xf, yf):
    w2i = vtk.vtkWindowToImageFilter(); w2i.SetInput(rw); w2i.ReadFrontBufferOff(); w2i.Update(); img = w2i.GetOutput()
    W, H = img.GetDimensions()[:2]; x, y = int(W * xf), int(H * yf)
    return tuple(img.GetScalarComponentAsDouble(x, y, 0, c) for c in range(3))
# 투명 원통만 남기고 보기
for a, _, _ in faces[:2] + faces[3:]: a.VisibilityOff()
LR.apply({"render_on": True, "render_ground": False}, faces); ren.ResetCamera(); rw.Render()
# 배경만 그린 값과 견준다
for a, _, _ in faces: a.VisibilityOff()
rw.Render(); bg = pixel_at(0.5, 0.5)
faces[2][0].VisibilityOn(); rw.Render(); px = pixel_at(0.5, 0.5)
check("투명 부품이 보임", max(abs(px[i] - bg[i]) for i in range(3)) > 8, (px, bg))
for a, _, _ in faces: a.VisibilityOn()
# 환경 셋 · 하늘 · 설정 조합
for env in R.ENVS:
    LR.apply({"render_on": True, "render_env": env, "render_skybox": True}, faces); rw.Render()
    check(f"환경 {env} + 하늘", LR.sky is not None and LR.env_key[0] == env and not LR.sky.GetPickable())
LR.apply({"render_on": True, "render_skybox": False}, faces); check("하늘 끄기", LR.sky is None)
for o in ({"render_shadow": False}, {"render_ssao": False}, {"render_tone": "off"}, {"render_tone": "reinhard"}, {"render_fxaa": False},
          {"render_shadow": False, "render_ssao": False, "render_tone": "off", "render_fxaa": False}, {"render_exposure": 2.0, "render_light": 0.5}):
    oo = {"render_on": True}; oo.update(o); LR.apply(oo, faces); rw.Render(); check(f"설정 {o}", ren.GetPass() is not None or not any(oo.get(k, R.DEFAULTS[k]) for k in ("render_shadow", "render_ssao", "render_fxaa")))
check("바닥 끄기", LR.apply({"render_on": True, "render_ground": False}, faces) and LR.ground is None)
# 고해상도 저장
LR.apply({"render_on": True}, faces); ren.ResetCamera(); cam.Azimuth(35); cam.Elevation(25); ren.ResetCamera(); rw.Render()
png = os.path.join(out, "scene.png"); LR.snapshot(png, scale=2)
rd = vtk.vtkPNGReader(); rd.SetFileName(png); rd.Update(); dims = rd.GetOutput().GetDimensions()
check("고해상도 PNG 2배", dims[0] == 1280 and dims[1] == 960, dims)
keep = os.path.join(os.path.dirname(os.path.abspath(__file__)), "selftest_render.png"); LR.snapshot(keep, scale=1)
# 환경 파일: 스튜디오 환경을 PNG 로 떠서 다시 읽기
tex = R.studio_env(); tex.Update(); img = tex.GetInput()
cast = vtk.vtkImageShiftScale() if hasattr(vtk, "vtkImageShiftScale") else None
envpng = os.path.join(out, "env.png")
try:
    import numpy as np
    from vtkmodules.util.numpy_support import vtk_to_numpy, numpy_to_vtk
    arr = np.clip(vtk_to_numpy(img.GetPointData().GetScalars()) / 2.0 * 255, 0, 255).astype(np.uint8)
    im8 = vtk.vtkImageData(); im8.SetDimensions(*img.GetDimensions()); v = numpy_to_vtk(arr, deep=True, array_type=vtk.VTK_UNSIGNED_CHAR); v.SetNumberOfComponents(3); im8.GetPointData().SetScalars(v)
    wr = vtk.vtkPNGWriter(); wr.SetFileName(envpng); wr.SetInputData(im8); wr.Write()
    o = LR.set_env_file(envpng); LR.apply(o, faces); rw.Render()
    check("환경 파일(PNG) 읽어 씀", LR.env_key == ("file", envpng))
except Exception as e:
    check("환경 파일(PNG) 읽어 씀", False, e)
try:
    LR.set_env_file(os.path.join(out, "없음.hdr")); check("없는 환경 파일 거절", False)
except ValueError:
    check("없는 환경 파일 거절", True)
# 끄기 → 전부 복원
LR.apply({"render_on": False}, faces); rw.Render()
check("끄면 패스 없음 · IBL 꺼짐", ren.GetPass() is None and not ren.GetUseImageBasedLighting())
check("MSAA 복원", rw.GetMultiSamples() == 4)
check("바닥 · 하늘 치움", LR.ground is None and LR.sky is None and ren.GetActors().GetNumberOfItems() == 4)
check("자동 조명 복원", ren.GetAutomaticLightCreation())
check("Phong 복원", all(a.GetProperty().GetInterpolation() == vtk.VTK_PHONG for a, _, _ in faces) and faces[2][0].GetProperty().GetOpacity() == 0.35)
LR.apply({"render_on": True}, faces); LR.apply({"render_on": False}, faces); check("두 번 켜고 꺼도 됨", ren.GetPass() is None and rw.GetMultiSamples() == 4)
print(f"\n{ok}/{ok + bad} 통과 · {time.time() - t0:.1f}s · 그림 {keep}")
sys.exit(1 if bad else 0)
