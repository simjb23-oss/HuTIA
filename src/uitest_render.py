"""실시간 실사 렌더링 화면 시험(곽두팔 2026-12-11) — 앱을 띄워 예제 조립을 열고 「렌더링」 메뉴로 켜고 끄기 · 옵션 · 모양 바뀜 · 저장 · 프레임 시간."""
import os, sys, tempfile, time
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication.instance() or QApplication(sys.argv)
import hutia_app as A
import hutia_vtk as vtk
import hutia_options as O
QMessageBox.warning = staticmethod(lambda *a, **k: None); QMessageBox.information = staticmethod(lambda *a, **k: None)
res = []
def _menu(w, title):
    return [a.menu() for a in w.menuBar().actions() if a.menu() and a.menu().title() == title][0]
def _acts(menu):
    out = []
    for a in menu.actions():
        out.append(a)
        if a.menu():
            out += _acts(a.menu())
    return out
def act_starting(w, prefix):
    return [a for a in _acts(_menu(w, "렌더링")) if a.text().startswith(prefix)][0]
def ok(name, cond, info=""):
    res.append(cond); print(("통과 " if cond else "실패 ") + name, info)
t0 = time.time()
w = A.Hutia(); w.show(); app.processEvents()
w.acts["render_on"].setChecked(False); app.processEvents()
LR = w.live_render
ok("메뉴 「렌더링」 붙음", any(a.menu() and a.menu().title() == "렌더링" for a in w.menuBar().actions()))
ok("옵션 창에 「렌더링」 분류", any(c == "렌더링" for c, *_ in O.SPEC) and "render_on" in w.opt)
ex = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "juicer_4parts.hutia")
w.file_open(ex); app.processEvents()
n_face = sum(1 for k in w.pick_index.values() if k[1] == "face")
ok("예제 조립 열림", n_face >= 4, f"면 액터 {n_face}")
aa0 = w.rw.GetMultiSamples()
# 켜기(메뉴 동작 = Ctrl+Shift+R)
w.acts["render_on"].setChecked(True); app.processEvents(); w.rw.Render()
ok("켜짐 · 패스 · IBL", LR.on and w.ren.GetPass() is not None and w.ren.GetUseImageBasedLighting())
ok("부품 면이 PBR", all(a.GetProperty().GetInterpolation() == vtk.VTK_PBR for a, k in w.pick_index.items() if k[1] == "face"))
edges = [a for a, k in w.pick_index.items() if k[1] == "edge"]
ok("선 액터는 그림자 셰이더용으로(주변광 1 · 확산 0.01)", edges and all(a.GetProperty().GetLighting() and a.GetProperty().GetAmbient() == 1.0 and a.GetProperty().GetDiffuse() == 0.01 for a in edges))
ok("바닥 판 · 고르기 안 됨 · 화면 맞춤에 안 들어감", LR.ground is not None and not LR.ground.GetPickable() and not LR.ground.GetUseBounds())
ok("설정 저장됨", str(w.settings.value("opt/render_on")).lower() in ("true", "1"))
ms_on = LR.frame_ms(10)
# 고르기(pick)가 바닥을 안 잡는지: 화면 가운데 찍기
W, H = w.rw.GetSize()
hit = w.picker.Pick(W // 2, H // 2, 0, w.ren); act = w.picker.GetActor()
ok("가운데 찍으면 부품(바닥 아님)", (not hit) or (act is not LR.ground), act)
# 모양 바뀜 → 재질 · 바닥 유지
w.doc["parts"][0]["material"] = "구리"; w.rebuild_all(); app.processEvents()
first = [a for a, k in w.pick_index.items() if k[1] == "face" and k[0] == 0][0]
ok("다시 만들어도 PBR · 바뀐 재질", first.GetProperty().GetInterpolation() == vtk.VTK_PBR and first.GetProperty().GetMetallic() == 1.0 and LR.ground is not None)
# 투명 재질
w.doc["parts"][1]["material"] = "투명 트라이탄(연푸른)"; w.rebuild_all(); app.processEvents()
sec = [a for a, k in w.pick_index.items() if k[1] == "face" and k[0] == 1][0]
ok("투명 부품 반투명", 0 < sec.GetProperty().GetOpacity() < 1)
# 메뉴 옵션들
for key, text in (("render_ssao", "SSAO"), ("render_shadow", "그림자"), ("render_ground", "바닥")):
    act_ = w.render_acts[key]
    act_.setChecked(False); app.processEvents(); w.rw.Render()
    ok(f"{text} 끄기", w.opt[key] is False and LR.on, key)
    act_.setChecked(True); app.processEvents()
ok("바닥 다시 켬", LR.ground is not None)
# 환경 바꾸기 · 하늘
w.render_acts["env_outdoor"].trigger(); app.processEvents(); w.rw.Render()
ok("환경 야외", w.opt["render_env"] == "outdoor" and LR.env_key[0] == "outdoor")
sky = w.render_acts["render_skybox"]
sky.setChecked(True); app.processEvents(); w.rw.Render(); ok("하늘 보임", LR.sky is not None); sky.setChecked(False); app.processEvents()
# 옵션 창 「적용」 경로
w.opt["render_exposure"] = 1.6; O.apply(w, w.opt); app.processEvents(); ok("옵션 적용 경로", LR.opts["render_exposure"] == 1.6 and LR.on)
# 고해상도 저장
out = os.path.join(tempfile.gettempdir(), "hutia_uitest_render.png"); LR.snapshot(out, 2)
rd = vtk.vtkPNGReader(); rd.SetFileName(out); rd.Update(); d = rd.GetOutput().GetDimensions()
ok("2배 PNG 저장", d[0] == 2 * W and d[1] == 2 * H, (d, (W, H)))
keep = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uitest_render.png")
w.view_iso(); w.render_acts["env_studio"].trigger(); app.processEvents(); LR.snapshot(keep, 1)
# 끄기 → 복원
w.acts["render_on"].setChecked(False); app.processEvents(); w.rw.Render()
ms_off = LR.frame_ms(10)
ok("끄면 패스 없음 · MSAA 복원 · 바닥 없음", w.ren.GetPass() is None and w.rw.GetMultiSamples() == aa0 and LR.ground is None)
ok("부품 면 Phong 복원", all(a.GetProperty().GetInterpolation() == vtk.VTK_PHONG for a, k in w.pick_index.items() if k[1] == "face"))
ok("자동 조명 복원", w.ren.GetAutomaticLightCreation())
ok("선 액터 조명 없음 복원", all(not a.GetProperty().GetLighting() for a, k in w.pick_index.items() if k[1] == "edge"))
print(f"프레임: 실사 켬 {ms_on:.1f} ms · 끔 {ms_off:.1f} ms ({W}×{H}, 면 액터 {n_face})")
print(f"\n{sum(res)}/{len(res)} 통과 · {time.time() - t0:.1f}s · 그림 {keep}")
sys.exit(0 if all(res) else 1)
