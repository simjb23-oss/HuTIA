# 역설계 곡면 화면 시험(박철중 2026-12-11, 곽두팔 msg_0f698c0d · 단면→스케치 msg_9ed75aae)
# 앱을 처음부터 띄워 곡면 설계 › [만들기] › 「역설계 곡면(STL)」 → STL 열기(잡음 · 구멍 · 떠다니는 조각) → 단면 보기 →
# [적용 ▶] → 면 묶음이 생기고 원본과 거리 → 색 지도 → 값 고쳐 같은 작업 다시 → 되돌리기 · 저장/열기.
import sys, os, tempfile
sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
from PySide6.QtTest import QTest
import numpy as np, cadquery as cq
import hutia_app as H, hutia_gsd_ui as GU, hutia_reverse_dse as D, hutia_thickness as TH

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "docs", "rev")
EX = os.path.join(HERE, "..", "examples", "rev")
os.makedirs(OUT, exist_ok=True); os.makedirs(EX, exist_ok=True)
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)


# 시험 자료: 판 + 원통 보스 + 원뿔 모따기 + 구멍 → 잡음 σ0.01 · 구멍 1 · 떠다니는 조각
shp = (cq.Workplane().box(40, 30, 8).faces(">Z").workplane().circle(7).extrude(10)
       .faces(">Z").edges().chamfer(1.5).faces(">Z").workplane().hole(4)).val()
p, t = D.mesh_of(shp, 0.005); p, t = D.weld(*TH.subdivide(p, t, 2.0), 1e-5)
rng = np.random.default_rng(5)
n = p + rng.normal(0, 0.01, p.shape)
C = n[t].mean(1); hole = np.linalg.norm(C - [15, 10, 4], axis=1) < 1.5
junk = rng.uniform(40, 50, (9, 3))
STL = os.path.join(EX, "rev_boss_scan.stl")
D.write_stl(STL, np.vstack([n, junk]), np.vstack([t[~hole], np.arange(9).reshape(-1, 3) + len(n)]))
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (STL, "STL (*.stl)"))
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)

w = H.Hutia(); w.resize(1500, 980); w.show(); w.testing = True; QTest.qWait(300)
w.tabs.setCurrentIndex(w.gsd_tab); QTest.qWait(100)
act = w.gsd_tb_actions.get("역설계 곡면(STL)")
check("[만들기] 메뉴에 「역설계 곡면(STL)」", act is not None)
act.trigger(); QTest.qWait(100)
P = w.rev_panel
check("값 창이 뜸", w.dock_rev.isVisible())
P.btn_ok.click()
check("파일 없이 적용 → 알림", "STL 을 먼저" in P.msg.text(), P.msg.text())
P.btn_open.click()
check("STL 열기", P.path == STL and "rev_boss_scan" in P.lab.text())
P.tol.setValue(0.02)
P.btn_sec.click()
txt = P.msg.text()
check("단면 보기: 축에 수직 = 원(보스 R7 · 구멍 R2)", "원 2" in txt and "7.0" in txt, txt.splitlines()[0])
check("단면 보기: 축을 지나는 단면 = 선 · 호 없이 선만 많음", "선" in txt.splitlines()[1], txt.splitlines()[1])
check("단면 스케치(Sketch) 2장", len(P.sketches) == 2 and len(P.sketches[0].circles) >= 2)
check("단면 그림", os.path.exists(P.last_png))
# 단면 → 부품 스케치(곽두팔 msg_9ed75aae): [① 스케치로] → 기준면 + 스케치가 지금 부품에 들어가고 스케치 화면이 열림
from PySide6.QtCore import QTimer
import hutia_model as M
check("단면 보기 뒤 [① · ② 스케치로] 켜짐", all(b_.isEnabled() for b_ in P.btn_sk))
seen = {}
def _accept():
    ed = getattr(w, "_sketch_editor", None); seen["ed"] = ed
    if ed is not None:
        ed.accept()
QTimer.singleShot(400, _accept)
P.btn_sk[0].click(); QTest.qWait(100)
part = w.doc["parts"][w.cur_part]
dt = [f_ for f_ in part["features"] if f_["type"] == "datum" and f_["name"] == "역설계 단면 1"]
sf = [f_ for f_ in part["features"] if f_["type"] == "sketch" and f_["name"] == "역설계 스케치 1"]
check("기준면(단면 평면 틀) + 스케치가 부품에 들어감", len(dt) == 1 and len(sf) == 1 and sf[0]["params"]["plane"] == dt[0]["id"])
check("스케치 화면이 열렸다 닫힘(확인)", seen.get("ed") is not None)
check("부품 작업대로 옮김", w.tabs.currentIndex() == w.wb_keys.index("wb_part"))
pl = M._datum(dt[0]["params"], None, None)
skd = sf[0]["params"]["sk"]
cen = [pl.toWorldCoords(tuple(skd["pts"][c])) for c, r_ in skd["circles"] if abs(r_ - 7.0) < 0.1]
check("스케치 원 R7 이 보스 축(0,0) 위", len(cen) == 1 and abs(cen[0].x) < 0.05 and abs(cen[0].y) < 0.05,
      f"{[(round(c_.x, 3), round(c_.y, 3)) for c_ in cen]}")
_, errs, _ = M.rebuild(part)
check("부품 다시 만들기 오류 없음", not errs, str(errs))
QTimer.singleShot(400, _accept)
P.btn_sk[1].click(); QTest.qWait(100)
sf2 = [f_ for f_ in part["features"] if f_["name"] == "역설계 스케치 2"]
check("② 축을 지나는 단면 스케치(선 여러 개)", len(sf2) == 1 and len(sf2[0]["params"]["sk"]["lines"]) >= 4, f"선 {len(sf2[0]['params']['sk']['lines']) if sf2 else 0}")
w.tabs.setCurrentIndex(w.gsd_tab); QTest.qWait(50)
P.btn_ok.click()
o = GU._gsd(w)[-1]
s, m = w.gsd_built.get(o["id"], (None, "?"))
check("적용 → 「역설계 곡면」 작업", o["op"] == "revfit" and s is not None, m)
r = w.rev_last
kinds = {mm["kind"] for _, mm in r["patches"]}
check("원통 · 원뿔 · 평면을 알아봄", {"plane", "cylinder", "cone"} <= kinds, D.patches_text(r["patches"]))
check("정리: 떠다니는 조각 3 · 구멍 1 메움", r["rep"]["islands"] == 3 and r["rep"]["filled"] == 1, D.clean_text(r["rep"]))
check("맞춘 곡면 ↔ STL 최대 0.08 · 평균 0.02 안", r["dev"].max() < 0.08 and r["dev"].mean() < 0.02, D.dev_text(r["dev"]))
check("면 묶음 10장(평면 7 · 원통 2 · 원뿔 1), 모두 유효", len(s.Faces()) == 10 and all(f.isValid() for f in s.Faces()), f"{len(s.Faces())}장")
png = P.btn_map.click() or P.last_png
check("색 지도 그림", P.last_png.endswith("_devmap.png") and os.path.getsize(P.last_png) > 10000, P.msg.text().splitlines()[-1])
n_ops = len(GU._gsd(w))
P.tol.setValue(0.03); P.btn_ok.click()
check("값 고쳐 같은 작업 다시(새 작업 안 생김)", len(GU._gsd(w)) == n_ops and abs(GU._gsd(w)[-1]["params"]["tol"] - 0.03) < 1e-9)
w.gsd_panel.edit(o["id"])
check("목록에서 두 번 누르기 → 값 창(그 작업)", P.sid == o["id"] and abs(P.tol.value() - 0.03) < 1e-9)
w.undo(); QTest.qWait(50)
check("되돌리기 → 허용 0.02", abs(GU._gsd(w)[-1]["params"]["tol"] - 0.02) < 1e-9)
import hutia_model as M
f = os.path.join(tempfile.gettempdir(), "rev_ui.hutia")
n_faces = len(w.gsd_built[o["id"]][0].Faces())
M.save(w.doc, f); w.file_new(); QTest.qWait(100); w.doc = M.load(f); w.rebuild_all(); w.refresh_view(); QTest.qWait(200)
o2 = [x for x in GU._gsd(w) if x["op"] == "revfit"]
s2 = w.gsd_built.get(o2[0]["id"], (None, ""))[0] if o2 else None
check("저장 → 열기 → 다시 만들어짐", s2 is not None and len(s2.Faces()) == n_faces, f"{len(s2.Faces()) if s2 else 0}장")
w.dock_rev.show(); w.dock_rev.raise_(); QTest.qWait(200)
w.rw.Render(); QTest.qWait(150); w.save_window_shot(os.path.join(OUT, "rev5_ui.png"))
print(f"\n{sum(ok)}/{len(ok)} 통과")
sys.exit(0 if all(ok) else 1)
