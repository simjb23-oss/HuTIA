"""거리 띠 분석 화면 시험(이명박근혜 2026-12-11) — 실제 휴티아 창을 띄우고 [거리 분석] 단추 · 창으로 칠한다.
원본 src 에서: python uitest_distance_band.py  (공유본에서 돌릴 땐 HUTIA_SHARE 를 준다). 그림은 out_distance_band/ui_*.png"""
import os, sys, time
_paths = [p for p in os.environ.get("HUTIA_PATHS", "").split(";") if p]
if os.environ.get("HUTIA_SHARE"):
    _paths.append(os.path.join(os.environ["HUTIA_SHARE"], "hu-cad", "src"))
for d in reversed(_paths):
    sys.path.insert(0, d)
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass
import hutia_distance_band as D, hutia_distance_band_ui as DU   # 앱보다 먼저 — 새 판 모듈이 쓰이게
import cadquery as cq
from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtGui import QColor
app = QApplication.instance() or QApplication(sys.argv)
import hutia_app as A
import hutia_model as M
QMessageBox.warning = staticmethod(lambda *a, **k: None); QMessageBox.information = staticmethod(lambda *a, **k: None)
OUT = os.path.join(HERE, "out_distance_band"); os.makedirs(OUT, exist_ok=True)
res = []


def ok(name, cond, info=""):
    res.append(bool(cond)); print(("통과 " if cond else "실패 ") + name, info, flush=True)


def snap(name):
    """3D 칸을 VTK 로 직접 찍는다(QWidget.grab 은 GL 칸이 검게 나온다)."""
    import vtk
    w.rw.Render(); f = vtk.vtkWindowToImageFilter(); f.SetInput(w.rw); f.ReadFrontBufferOff(); f.Update()
    o = vtk.vtkPNGWriter(); o.SetFileName(os.path.join(OUT, name)); o.SetInputConnection(f.GetOutputPort()); o.Write()


def pump(n=3):
    for _ in range(n):
        app.processEvents()


# ── 장면: 용기(안 반지름 45 · 벽 3 · 바닥 4 · 안쪽 리브 2mm 4개, 리브는 45° 자리) + 칼날(날 4장 0 · 90 · 180 · 270°, 끝 반지름 41.5)
def jar(R=45.0, wall=3.0, floor=4.0, H=120.0, rib=2.0, rib_w=6.0):
    j = cq.Workplane().circle(R + wall).extrude(H).faces(">Z").workplane().circle(R).cutBlind(-(H - floor))
    for k in range(4):
        r = cq.Workplane().box(rib + 1.0, rib_w, H - floor).translate((R - rib / 2 + 0.5, 0, floor + (H - floor) / 2))
        j = j.union(r.rotate((0, 0, 0), (0, 0, 1), 45 + 90 * k))
    return j


def blade(rt=41.5, z=12.0, t=1.5, w=8.0, n=4):
    b = None
    for k in range(n):
        p = cq.Workplane().box(rt - 4.0, w, t).translate((4.0 + (rt - 4.0) / 2, 0, z)).rotate((0, 0, 0), (0, 0, 1), 360.0 * k / n)
        b = p if b is None else b.union(p)
    b = b.union(cq.Workplane().circle(6).extrude(6).translate((0, 0, z - 3)))
    return b.intersect(cq.Workplane().circle(rt).extrude(40).translate((0, 0, z - 20)))


pj, pb = os.path.join(OUT, "ui_jar.step"), os.path.join(OUT, "ui_blade.step")
cq.exporters.export(jar(), pj); cq.exporters.export(blade(), pb)
t0 = time.time()
w = A.Hutia(); w.resize(1440, 900); w.show(); pump()
DU.install(w); DU.install(w)   # 두 번 불러도 한 번만
ok("조립 · 곡면 탭에 [거리 분석] 단추(탭마다 한 번)", len(w.dist_band_ui.buttons) == 2
   and {b.objectName() for b in w.dist_band_ui.buttons} == {"dist_band_wb_asm", "dist_band_wb_gsd"},
   [b.objectName() for b in w.dist_band_ui.buttons] + [k for k in w.wb_keys if k in ("wb_asm", "wb_gsd", "wb_surf")])
doc = M.new_doc(); doc["parts"] = []
for name, path, mat in (("용기", pj, "투명 PC"), ("칼날", pb, "스테인리스")):
    p = M.new_part(name); p["material"] = mat; M.new_feature(p, "step", path=path); doc["parts"].append(p)
w.doc = doc; w.cur_part = 1; w.rebuild_all(reset=True); pump()
ok("부품 둘이 그려짐", len({i[0] for i in w.pick_index.values() if i[1] == "face"}) == 2, [b[1] for b in w.built])

# 1. 단추로 열기 — 대상 = 지금 부품(칼날), 기준 = 용기
w.dist_band_ui.buttons[0].click(); pump()
dlg = w.dist_band_ui.dialog
ok("창이 뜨고 대상 = 칼날 · 기준 = 용기", dlg is not None and dlg.isVisible() and dlg.tg.currentText() == "칼날" and dlg.rf.currentText() == "용기")
r = dlg.res
ok("멈춘 칼날: 최소 3.5mm · 규정 3 통과", r is not None and r["ok"] and abs(r["min_exact"] - 3.5) < 0.02, r and r["lines"][0])
ok("판정 줄에 ✅ · 초록", dlg.verdict.text().startswith("✅") and "1b5e20" in dlg.verdict.styleSheet(), dlg.verdict.text())
ta = dlg._face_actor(1)
ok("칼날 원래 그림은 숨기고 색 지도 actor + 표시(공 2 · 선 1)를 얹음", ta.GetVisibility() == 0 and len(dlg.acts) == 4
   and all(w.ren.HasViewProp(a) for a in dlg.acts))
ok("기준(용기) 반투명", abs(dlg._face_actor(0).GetProperty().GetOpacity() - 0.3) < 1e-6)
ok("띠 표 5줄 · 넓이 칸 채움", dlg.table.rowCount() == 5 and "㎟" in dlg.table.item(2, 3).text(), dlg.table.item(2, 3).text())
snap("ui_1_still.png")

# 2. 마우스 아래 거리 — 가장 가까운 자리(날 끝)를 화면 좌표로 바꿔 고른다
ren = w.ren
ren.SetWorldPoint(*r["p_target"], 1.0); ren.WorldToDisplay(); x, y, _ = ren.GetDisplayPoint()
q = dlg.pick_at(int(round(x)), int(round(y)))
ok("마우스 아래(날 끝): 거리 ≈ 3.5mm 를 창 · 아래 줄에", q is not None and abs(q["dist"] - 3.5) < 0.6 and "거리" in dlg.at.text(), dlg.at.text())

# 3. 칼날을 Z 축으로 돌려 봄 — 리브(안으로 2mm)를 지나 1.5mm → 미달
dlg.spin.setChecked(True); pump()
r = dlg.res
ok("돌려 봄: 1.5mm 미달 · 「회전 자취」 · ❌ 빨강", r is not None and not r["ok"] and abs(r["min_mesh"] - 1.5) < 0.12
   and "회전 자취" in r["lines"][0] and dlg.verdict.text().startswith("❌"), r and r["lines"][0])
ok("돌려 봄: 미달 띠(주황) 넓이 > 0", r["stats"][1]["area"] > 0, f"{r['stats'][1]['area']:.1f}㎟")
snap("ui_2_spin.png")

# 4. 규정을 1mm 로 낮추면 통과
dlg.gap.setValue(1.0); pump()
ok("규정 1mm: 돌려도 통과 · 띠 경계가 1 로", dlg.res["ok"] and dlg.bands[1]["hi"] == 1.0, dlg.res["lines"][0])
dlg.gap.setValue(3.0); pump()

# 5. 띠 표 고치기 — 미달 띠 끝을 2 로(이웃 띠 시작도 2) · 색 바꾸기
dlg.table.item(1, 2).setText("2"); pump()
ok("띠 경계 고침: 미달 0~2 · 다음 띠 2~", dlg.bands[1]["hi"] == 2.0 and dlg.bands[2]["lo"] == 2.0, [b["label"] for b in dlg.bands])
dlg._color_auto = QColor(120, 0, 160); dlg._pick_color(1, 0); dlg._color_auto = None; pump()
ok("띠 색 바꿈(보라) → 색표에 반영", abs(dlg.bands[1]["rgb"][0] - 120 / 255) < 1e-3 and abs(dlg.table.item(1, 0).background().color().blue() - 160) <= 1)
c = [0, 0, 0]; dlg.act.GetMapper().GetLookupTable().GetColor(1.0, c)
ok("화면 색표 1mm = 보라", abs(c[0] - 120 / 255) < 0.01 and abs(c[2] - 160 / 255) < 0.01, c)
dlg.gap.setValue(2.5); dlg.gap.setValue(3.0); pump()   # 기본 띠로 되돌림

# 6. 연속 색
dlg.mode.setCurrentIndex(1); pump()
ok("연속 색: 띠 번호 없음 · 판정은 그대로", all(b is None for b in dlg.res["band"]) and not dlg.res["ok"])
dlg.mode.setCurrentIndex(0); pump()

# 7. 양쪽 칠하기 — 용기도 칼날(돌림)까지 거리로
dlg.both.setChecked(True); pump()
ok("양쪽: 용기도 색 지도(원래 그림 숨김) · 용기 쪽 최소 ≈ 1.5", dlg.res2 is not None and dlg._face_actor(0).GetVisibility() == 0
   and abs(dlg.res2["min_mesh"] - 1.5) < 0.12, dlg.res2 and dlg.res2["lines"][0])
snap("ui_3_both.png")
p = dlg.save_png(os.path.join(OUT, "ui_4_saved.png"))
ok("[PNG 저장]", p and os.path.getsize(p) > 5000)
dlg.both.setChecked(False); dlg.spin.setChecked(False); pump()

# 8. ⇄ 바꾸기 — 대상 = 용기
dlg.swap(); pump()
ok("⇄: 대상 = 용기 · 기준 = 칼날 · 최소 3.5", dlg.tg.currentText() == "용기" and dlg.rf.currentText() == "칼날"
   and abs(dlg.res["min_exact"] - 3.5) < 0.02, dlg.res["lines"][0])
dlg.swap(); pump()

# 9. 다시 만들기(칼날을 r43 으로 바꿔 끼움) — 창이 떠 있으면 따라 칠한다 → 2mm 미달
cq.exporters.export(blade(43.0), pb)
w.doc["parts"][1]["features"][0]["params"]["path"] = pb
M._STEP_CACHE.clear() if hasattr(M, "_STEP_CACHE") else None
w.doc["parts"][1]["placement"]["z"] = 0.001   # 그림 다시 만들기를 확실히(파일 캐시와 무관하게)
w.rebuild_all(); pump()
r = dlg.res
ok("다시 만들기 뒤에도 칠함 · r43 → 2mm 미달", r is not None and not r["ok"] and abs(r["min_exact"] - 2.0) < 0.05
   and dlg._face_actor(1).GetVisibility() == 0, r and r["lines"][0])

# 10. 닫기 — 원래대로
dlg.close(); pump()
ok("닫으면 색 지도 · 표시 없어지고 원래 그림 · 불투명도로", all(not w.ren.HasViewProp(a) for a in dlg.acts) and not dlg.acts
   and dlg._face_actor(1).GetVisibility() == 1 and dlg._face_actor(0).GetProperty().GetOpacity() == 0.35, dlg._face_actor(0).GetProperty().GetOpacity())
w.rebuild_all(); pump()
ok("닫은 뒤 다시 만들어도 다시 칠하지 않음", dlg.res is not None and all(a.GetVisibility() == 1 for a in w.pick_index if w.pick_index[a][1] == "face"))

# 11. 부품이 하나뿐이면 열지 않고 알림
w.doc["parts"][1]["hidden"] = True; w.refresh_view(); pump()
d2 = w.dist_band_ui.open()
ok("그려진 부품 1개: 창 안 열고 아래 줄에 알림", d2 is None and "2개" in w.statusBar().currentMessage(), w.statusBar().currentMessage())
w.doc["parts"][1]["hidden"] = False; w.refresh_view(); pump()

# 12. 1280×720 에서 창 글자 잘림 없음(단추 · 체크 글이 다 보임)
w.resize(1280, 720); pump()
d3 = w.dist_band_ui.open(1, 0); pump()
cut = [b.text() for b in (d3.spin, d3.both, d3.fade, d3.b_run, d3.b_png) if b.sizeHint().width() > b.width() + 1]
ok("작은 화면(1280×720): 창 글자 안 잘림", not cut, cut)
d3.close(); pump()

print(f"\n화면 시험 {sum(res)}/{len(res)} · {time.time() - t0:.1f}초")
w.close()
sys.exit(0 if all(res) else 1)
