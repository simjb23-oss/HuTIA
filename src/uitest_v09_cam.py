# 가공 탭 · [도면] 자동 도면 시험 — 창 하나만 찍는다 (박철중)
import sys, os, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QPushButton, QFileDialog
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
import hutia_app as H
import hutia_model as M

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "v09", "cam")
os.makedirs(OUT, exist_ok=True)
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []
def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)

w = H.Hutia(); w.resize(1440, 900); w.show(); QTest.qWait(300); w.testing = True
w.load_demo(); QTest.qWait(200)
D = 0; w.cur_part = D
cp = w.cam_panel
check("가공 도크 · 탭 있음", cp is not None and "wb_cam" in w.wb_keys)
w.tabs.setCurrentIndex(w.wb_keys.index("wb_cam")); QTest.qWait(200)
check("탭을 누르면 가공 도크가 보임", w.dock_cam.isVisible() and w.dock_cam.windowTitle() == "가공")
check("탭 단추 3개(경로 만들기 · G코드 저장 · 선 지우기)", all(any(k == x for _b, k in w.tool_btns) for x in ("cam_make", "cam_save", "cam_clear")))
cp.tool_d.setValue(6); cp.step_down.setValue(10); cp.c_contour.setChecked(True); cp.c_pocket.setChecked(False); cp.c_drill.setChecked(True)
check("경로 전엔 G코드 저장 꺼짐", not cp.save_btn.isEnabled())
cp.make(wait=True); QTest.qWait(300)
check("경로 만들어짐(윤곽 · 드릴)", cp.ops and cp.ops[0]["passes"] and cp.ops[-1]["type"] == "drill", cp.msg.text().replace("\n", " / "))
holes = cp.ops[-1]["holes"]
check("드럼 배수 구멍 Ø4 12개(예제 cpattern n=12)", sum(1 for h in holes if abs(h["d"] - 4) < 1e-6) == 12, str([(h["d"]) for h in holes]))
check("점검 — 파먹음 없음", cp.rep["gouge"] == 0, str(cp.rep))
check("3D 에 경로 선(자르는 길 · 드릴)", len(w.cam_actors) == 2 and all(a.GetMapper().GetInput().GetNumberOfLines() > 0 for a in w.cam_actors))
check("G코드 저장 켜짐", cp.save_btn.isEnabled())
w.save_window_shot(os.path.join(OUT, "cam_drum.png"))
nc = os.path.join(tempfile.gettempdir(), "hutia_cam_test.nc")
cp.save_gcode(nc)
txt = open(nc, encoding="ascii").read()
check("G코드 파일(G21 · G81 · M30 · 첫 줄 품번 HT-xxxx REV, 한글 ? 없음)", "(HT-" in txt.splitlines()[1] and " REV " in txt.splitlines()[1] and "?" not in txt and "G21" in txt and "G81" in txt and txt.rstrip().endswith("%") and "M30" in txt, f"{len(txt.splitlines())}줄")
check("조건이 부품에 적힘", w.doc["parts"][D]["cam"]["setup"]["tool_d"] == 6)
p = os.path.join(tempfile.gettempdir(), "hutia_cam_test.hutia"); M.save(w.doc, p)
w.file_open(p); w.cur_part = D; cp.sync(); QTest.qWait(200)
check("저장 후 다시 열어도 조건이 남음", cp.step_down.value() == 10 and cp.c_drill.isChecked())
w._camui("clear"); QTest.qWait(100)
check("선 지우기", len(w.cam_actors) == 0)
# 포켓 바닥을 안 넣으면 막는다
cp.c_pocket.setChecked(True); cp.z_pocket.setText(""); cp.make(wait=True)
check("포켓 바닥 없으면 막음", "포켓 바닥" in cp.msg.text())
cp.c_pocket.setChecked(False)
# 다른 부품을 고르면 이전 경로로 저장하지 않음
w.cur_part = 1; cp.sync()
check("다른 부품으로 바꾸면 저장 꺼짐", not cp.save_btn.isEnabled())
# 언어 바꾸기
w.set_lang("en"); QTest.qWait(100)
check("영어 탭 이름", w.tabs.tabText(w.wb_keys.index("wb_cam")) == "Machining" and w.dock_cam.windowTitle() == "Machining")
w.set_lang("ko")

# [도면] 단추 → 주철민 자동 도면(auto_part_sheet)
import hutia_drawing_auto as DA
called = {}
orig = DA.export_auto
def spy(doc, part, path, **kw):
    called["part"] = part; return orig(doc, part, path, **kw)
DA.export_auto = spy
w.cur_part = D
for kind in ("pdf", "dxf"):
    f = os.path.join(tempfile.gettempdir(), f"hutia_auto_draw.{kind}")
    if os.path.exists(f): os.remove(f)
    QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (f, ""))
    w.drawing(kind)
    check(f"[도면] {kind.upper()} → 자동 도면", called.get("part") == D and os.path.getsize(f) > 1000, f"{os.path.getsize(f):,} 바이트")
DA.export_auto = orig

# ── 스케치 들어가기(카티아처럼) ──
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog
seen = []
def close_editor():
    e = getattr(w, "_sketch_editor", None)
    seen.append(e.windowTitle() if e is not None and e.isVisible() else None)
    if e is not None: e.reject()
w.cur_part = D; w._sketch_editor = None
s0 = w.built[D][0].val(); fs = s0.Faces()
top = max((i for i, f in enumerate(fs) if f.geomType() == "PLANE"), key=lambda i: fs[i].Center().z)
n_feat = len(w.doc["parts"][D]["features"])
w.sel_items = [(D, "face", top)]
QTimer.singleShot(600, close_editor); w.new_sketch(); QTest.qWait(200)
check("면을 고르고 [Sketch] → 바로 스케처", seen and seen[-1] is not None, str(seen[-1:]))
check("스케처를 닫으면(취소) 스케치가 남지 않음", len(w.doc["parts"][D]["features"]) == n_feat)
w.sel_items = []; w.sel_feature = None; w.set_pick("edge")
w.new_sketch(); QTest.qWait(200)
bar = getattr(w, "_plane_bar", None)
check("고른 게 없으면 [Sketch] → 평면 기다리기(면 고르기 · 평면 단추)", w._plane_wait and bar is not None and bar.isVisible() and w.pick_mode == "face"
      and bar.findChild(QPushButton, "plane_XY") is not None, f"wait={w._plane_wait} bar={bar is not None} vis={bar is not None and bar.isVisible()} pick={w.pick_mode}")
# 3D 에서 윗면을 누른 것처럼(앱 pick 끝에서 부르는 길)
w.sel_items = [(D, "face", top)]; seen.clear()
QTimer.singleShot(600, close_editor); w._plane_picked(); QTest.qWait(200)
check("기다리다 3D 평평한 면을 누르면 스케처", seen and seen[-1] is not None and not w._plane_wait)
side = max((i for i, f in enumerate(fs) if f.geomType() == "CYLINDER"), key=lambda i: fs[i].Area())
w.sel_items = []; w.new_sketch(); w.sel_items = [(D, "face", side)]; w._plane_picked()
check("둥근 면은 받지 않고 계속 기다림", w._plane_wait and "평평한 면" in w.st_sel.text())
seen.clear(); QTimer.singleShot(600, close_editor)
QTest.mouseClick(w._plane_bar.findChild(QPushButton, "plane_XZ"), Qt.LeftButton); QTest.qWait(200)
check("평면 단추(XZ) → 스케처 · 띠 사라짐", seen and seen[-1] is not None and getattr(w, "_plane_bar", None) is None)
w.new_sketch(); QTest.mouseClick(w._plane_bar.findChild(QPushButton, "plane_cancel"), Qt.LeftButton)
check("[취소] → 기다리기 끝", not w._plane_wait and w._plane_bar is None)

# ── 도면 작업대(주철민 DraftingWindow) ──
check("[도면] 작업대 단추 · 빠른 도면 이름", any(k == "drafting" for _b, k in w.tool_btns) and w.t("draw_pdf") == "빠른 도면 PDF")
w.cur_part = D; dwin = w.open_drafting(); QTest.qWait(300)
check("도면 창이 열림", dwin is not None and dwin.isVisible(), dwin.windowTitle())
dwin.wizard(); QTest.qWait(300)
n_dims = len(dwin.sh.meta["dims"])
check("[한 번에] → 치수 9개 · 배수 구멍 「12-Ø4」 한 줄", n_dims == 9 and any(d.startswith("12-Ø4") for d in dwin.sh.meta["dims"]), f"{n_dims}개 " + str(dwin.sh.meta["dims"]))
dwin.grab().save(os.path.join(OUT, "drafting_from_app.png"))
p2 = os.path.join(tempfile.gettempdir(), "hutia_draft_test.hutia"); w.path = p2; w.file_save()
dwin.close(); QTest.qWait(100)
w.file_open(p2); QTest.qWait(200); w.cur_part = D
check("저장 파일에 도면 기록", any(d.get("part") == w.doc["parts"][D]["name"] for d in w.doc.get("drawings", [])))
dwin2 = w.open_drafting(); QTest.qWait(300)
check("다시 열어도 치수 그대로(개수 · 글)", dwin2 is not dwin and len(dwin2.sh.meta["dims"]) == n_dims and dwin2.sh.meta["dims"] == dwin.sh.meta["dims"],
      str(len(dwin2.sh.meta["dims"])))
dwin2.close()

# ── 구멍 뚫림 점검: 예제는 경고 없음 · 배수 구멍을 리브 밑(0°)으로 되돌리면 4/12 경고 ──
w.load_demo(); QTest.qWait(200)
check("예제 드럼 — 구멍 뚫림 경고 없음", w.hole_warns == [], str(w.hole_warns))
hf = next(f for f in w.doc["parts"][0]["features"] if f.get("name") == "배수 구멍")
w.push_undo(); hf["params"]["x"] = "=strainer_d/2 + 6"; hf["params"]["y"] = 0.0; w.rebuild_all(); QTest.qWait(200)
hw = w.hole_warns
check("리브 밑 구멍 → 경고 4/12 · 75mm", len(hw) == 1 and hw[0]["n"] == 4 and hw[0]["of"] == 12 and hw[0]["max"] == 75 and hw[0]["depth"] == 2.5,
      w.statusBar().currentMessage())
check("상태 줄에 경고 글", "구멍 뚫림" in w.statusBar().currentMessage())
w.undo(); QTest.qWait(200)
check("되돌리면 경고 사라짐", w.hole_warns == [])

# ── 기구 운동 단추 ──
import hutia_motion as MO
check("[조립] 탭에 [기구 운동] 단추", any(k == "motion" for _b, k in w.tool_btns))
w.push_undo(); w.doc = MO.juicer_with_brush(); w.cur_part = 0; w.rebuild_all(); QTest.qWait(200)
check("돌릴 부품 = 스크류 · 회전솔(반대 방향)", [(d["part"], d["ratio"]) for d in w.motion_drivers()] == [("스크류", 1.0), ("회전솔", -1.0)])
r = w.motion_study(steps=6, wait=True); QTest.qWait(600)
check("기구 운동: 간섭 0 · 가장 좁은 틈 0.5", r and r["max_interf"] == 0 and abs(r["min_gap"]["gap"] - 0.5) <= 0.02, w.statusBar().currentMessage())
check("결과가 문서에 남음(doc[motion])", w.doc.get("motion", {}).get("max_interf") == 0 and w.doc["motion"]["summary"])
pi_s = [p["name"] for p in w.doc["parts"]].index("스크류")
check("3D 에서 돌려 보임(스크류 actor 에 회전)", any(a.GetUserTransform() is not None for a, info in w.pick_index.items() if info[0] == pi_s))
w.save_window_shot(os.path.join(OUT, "motion_juicer.png"))
QTest.qWait(3000)
print(f"\n{sum(ok)}/{len(ok)} 통과")
sys.exit(0 if all(ok) else 1)
