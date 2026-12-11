# 휴티아 실시간 실사 렌더링 화면(곽두팔 2026-12-11) — 위 메뉴 「렌더링」 + 「도구 → 옵션 → 렌더링」 칸. 계산은 hutia_render.
#   켜면 3D 화면이 그 자리에서 실사(PBR 재질 · 환경광 · 바닥 그림자 · 주변광 차폐 · 톤매핑)로 바뀐다 — 3DEXPERIENCE Live Rendering 처럼.
#   앱 코드는 고치지 않고 refresh_view(모양 바뀜) · hutia_options.apply(설정 바뀜) 를 감싼다. 설정은 옵션 창 SPEC 에 「렌더링」 분류로 붙어 같이 저장된다.
import os
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import QFileDialog, QMessageBox
import hutia_render as R
import hutia_options as O

SPEC_ADD = [
    ("렌더링", "render_on", "실시간 실사 렌더링", "bool", False, None, "3D 화면을 실사(재질 · 환경광 · 그림자)로 — Ctrl+Shift+R"),
    ("렌더링", "render_env", "환경(빛이 오는 둘레)", "combo", "studio", [(R.ENV_NAMES[k], k) for k in R.ENVS] + [("그림 파일(메뉴에서 불러오기)", "file")], "금속 · 광택면에 비치는 둘레. 재질 느낌을 가장 크게 바꿈"),
    ("렌더링", "render_skybox", "환경을 배경으로 보이기", "bool", False, None, "끄면 배경은 그대로(그라데이션)이고 반사에만 쓰임"),
    ("렌더링", "render_ground", "바닥 판(그림자 받음)", "bool", True, None, "모형 바로 아래 연회색 판. 고르기에는 안 잡힘"),
    ("렌더링", "render_shadow", "그림자", "bool", True, None, "주 조명이 만드는 그림자(섀도맵 2048)"),
    ("렌더링", "render_ssao", "주변광 차폐(SSAO)", "bool", True, None, "틈 · 모서리 안쪽이 어두워져 입체감이 남. 느린 PC 는 끔"),
    ("렌더링", "render_tone", "톤매핑", "combo", "filmic", [("필름 느낌(Filmic)", "filmic"), ("Reinhard", "reinhard"), ("끔", "off")], "강한 빛이 하얗게 타지 않게"),
    ("렌더링", "render_exposure", "노출", "float", 1.0, (0.2, 4.0), "밝기. 1 = 기본"),
    ("렌더링", "render_light", "주 조명 세기", "float", 1.0, (0.0, 3.0), "0 이면 환경광만"),
    ("렌더링", "render_fxaa", "가장자리 부드럽게(FXAA)", "bool", True, None, "켜면 MSAA 대신 씀"),
]


def _faces(app):
    """지금 화면의 부품 면 액터 → (액터, 재질, 색). 선 · 점 · 바닥 · 강조 액터는 뺀다."""
    out = []
    for a, (pi, kind, *_rest) in list(app.pick_index.items()):
        if kind in ("face", "instance") and 0 <= pi < len(app.doc["parts"]):
            p = app.doc["parts"][pi]
            out.append((a, p.get("material", "스테인리스"), p.get("color")))
    return out


def _vals(app):
    v = dict(R.DEFAULTS); v.update({k: app.opt.get(k, v[k]) for k in R.DEFAULTS} if getattr(app, "opt", None) else {})
    return v


def install(app):
    """메뉴 「렌더링」 · 옵션 칸 · refresh_view 감싸기. 두 번 불러도 한 번만."""
    if getattr(app, "live_render", None) is not None:
        return app.live_render
    if not any(k == "render_on" for _, k, *_ in O.SPEC):
        O.SPEC.extend(SPEC_ADD)
    if getattr(app, "opt", None) is not None:   # 옵션이 먼저 깔렸으면 내 기본값을 채운다
        for k, v in R.DEFAULTS.items():
            app.opt.setdefault(k, v)
    LR = R.LiveRender(app.ren, app.rw); app.live_render = LR
    LR.env_path = app.settings.value("opt/render_env_file", "") or None

    def redo(msg=None):
        try:
            LR.apply(_vals(app), _faces(app)); app.rw.Render()
            if msg:
                app.statusBar().showMessage(msg)
        except Exception as e:
            print("실사 렌더링 실패:", e); app.statusBar().showMessage(f"실사 렌더링 실패: {e}")
            try:
                LR.off(_faces(app)); app.rw.Render()
            except Exception:
                pass

    def set_opt(k, v, msg=None):
        app.opt[k] = v; O.save(app.settings, {k: v}); redo(msg)
        for a in acts.values():
            a.blockSignals(True)
        _sync();
        for a in acts.values():
            a.blockSignals(False)

    # 모양이 바뀌면 재질 · 바닥 · 조명을 다시
    orig_refresh = app.refresh_view

    def refresh_view(*a, **k):
        if not LR.on:
            return orig_refresh(*a, **k)
        import hutia_vtk as vtk
        vtk.vtkObject.GlobalWarningDisplayOff()   # 새 액터의 첫 프레임은 VTK 가 FBO 경고를 찍는다(다음 프레임부터 정상) — 다시 그리는 동안만 조용히
        try:
            r = orig_refresh(*a, **k)
            try:
                LR.update_scene(_faces(app)); app.rw.Render()
            except Exception as e:
                print("실사 렌더링 갱신 실패:", e)
        finally:
            vtk.vtkObject.GlobalWarningDisplayOn()
        app.rw.Render()
        return r
    app.refresh_view = refresh_view
    # 옵션 창에서 적용하면 같이
    orig_apply = O.apply

    def apply(app_, vals=None):
        r = orig_apply(app_, vals)
        if app_ is app:
            redo(); _sync()
        return r
    O.apply = apply

    m = app.menuBar().addMenu("렌더링"); acts = {}
    a = QAction("실시간 실사 렌더링", app, checkable=True); a.setShortcut(QKeySequence("Ctrl+Shift+R"))
    a.setToolTip("3D 화면을 그 자리에서 실사로(재질 · 환경광 · 그림자 · 주변광 차폐) — 모양은 그대로, 고르기도 그대로")
    a.toggled.connect(lambda on: set_opt("render_on", bool(on), "실사 렌더링 켬 — 「렌더링」 메뉴에서 환경 · 그림자 · 노출을 바꿀 수 있습니다" if on else "실사 렌더링 끔"))
    m.addAction(a); acts["render_on"] = a; app.acts["render_on"] = a
    m.addSeparator()
    for key, text in (("render_ground", "바닥 판(그림자 받음)"), ("render_shadow", "그림자"), ("render_ssao", "주변광 차폐(SSAO)"),
                      ("render_skybox", "환경을 배경으로 보이기"), ("render_fxaa", "가장자리 부드럽게(FXAA)")):
        b = QAction(text, app, checkable=True); b.toggled.connect(lambda on, k=key: set_opt(k, bool(on))); m.addAction(b); acts[key] = b
    env = m.addMenu("환경"); grp = QActionGroup(app); grp.setExclusive(True)
    for k in R.ENVS:
        b = QAction(R.ENV_NAMES[k], app, checkable=True); b.triggered.connect(lambda _=False, k=k: set_opt("render_env", k)); grp.addAction(b); env.addAction(b); acts["env_" + k] = b
    b = QAction("그림 파일(HDR · JPG · PNG)…", app, checkable=True); grp.addAction(b); env.addAction(b); acts["env_file"] = b

    def pick_env(_=False):
        path, _f = QFileDialog.getOpenFileName(app, "환경 그림(경위도 파노라마)", LR.env_path or "", "환경 그림 (*.hdr *.jpg *.jpeg *.png)")
        if not path:
            _sync(); return
        try:
            LR.set_env_file(path)
        except ValueError as e:
            QMessageBox.warning(app, "렌더링", str(e)); _sync(); return
        app.settings.setValue("opt/render_env_file", path); set_opt("render_env", "file", f"환경: {os.path.basename(path)}")
    b.triggered.connect(pick_env)
    tone = m.addMenu("톤매핑"); tg = QActionGroup(app); tg.setExclusive(True)
    for k, text in (("filmic", "필름 느낌(Filmic)"), ("reinhard", "Reinhard"), ("off", "끔")):
        b = QAction(text, app, checkable=True); b.triggered.connect(lambda _=False, k=k: set_opt("render_tone", k)); tg.addAction(b); tone.addAction(b); acts["tone_" + k] = b
    m.addSeparator()
    m.addAction("노출 올리기  Ctrl+Shift+]", lambda: set_opt("render_exposure", round(min(4.0, float(app.opt["render_exposure"]) * 1.25), 3), f"노출 {app.opt['render_exposure']}"))
    m.addAction("노출 내리기  Ctrl+Shift+[", lambda: set_opt("render_exposure", round(max(0.2, float(app.opt["render_exposure"]) / 1.25), 3), f"노출 {app.opt['render_exposure']}"))
    m.actions()[-2].setShortcut(QKeySequence("Ctrl+Shift+]")); m.actions()[-1].setShortcut(QKeySequence("Ctrl+Shift+["))
    m.addSeparator()

    def save_png(_=False):
        if not LR.on:
            set_opt("render_on", True)
        name = os.path.splitext(os.path.basename(app.path or "hutia"))[0] + "_render.png"
        path, _f = QFileDialog.getSaveFileName(app, "고해상도 렌더 저장(화면의 2배)", name, "PNG (*.png)")
        if path:
            LR.snapshot(path, 2); app.statusBar().showMessage(f"렌더 저장: {path}")
    m.addAction("고해상도 렌더 PNG 저장…", save_png)
    m.addAction("프레임 시간 재기", lambda: app.statusBar().showMessage(f"프레임 {LR.frame_ms(10):.1f} ms(약 {1000 / max(LR.frame_ms(10), 0.01):.0f} fps) — {'실사 켬' if LR.on else '실사 끔'}"))
    m.addAction("렌더 설정…", lambda: _open_opts(app))

    def _sync():
        v = _vals(app)
        for k in ("render_on", "render_ground", "render_shadow", "render_ssao", "render_skybox", "render_fxaa"):
            acts[k].setChecked(bool(v[k]))
        for k in R.ENVS:
            acts["env_" + k].setChecked(v["render_env"] == k)
        acts["env_file"].setChecked(v["render_env"] == "file")
        for k in ("filmic", "reinhard", "off"):
            acts["tone_" + k].setChecked(v["render_tone"] == k)
    app._render_sync = _sync; app.render_acts = acts   # 시험 · 다른 모듈이 메뉴 항목을 찾을 때
    if getattr(app, "opt", None) is not None:
        for a_ in acts.values():
            a_.blockSignals(True)
        _sync()
        for a_ in acts.values():
            a_.blockSignals(False)
        if app.opt.get("render_on"):
            redo()
    return LR


def _open_opts(app):
    d = O.OptionsDialog(app)
    for i in range(d.cats.count()):
        if d.cats.item(i).text() == "렌더링":
            d.cats.setCurrentRow(i)
    d.exec()
