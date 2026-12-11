# 「면까지」 값 창 · 스케처 슬롯/다각형/코너/모따기 단추 화면 시험(주철민 2026-12-10)
# 쓰기: python -X utf8 uitest_upto_shapes.py [그림 폴더]
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QDialogButtonBox
from PySide6.QtTest import QTest
import hutia_app as H
import hutia_model as M
import hutia_partdesign_ui as PDU
import hutia_sketch_ui as SU
from hutia_sketch import rect_sketch

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out", "upto_shapes")
os.makedirs(OUT, exist_ok=True)
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)


def vol():
    return w.built[0][0].val().Volume()


def wait(d):
    QTest.qWait(PDU.PREVIEW_MS + 300); app.processEvents(); return d.status.text()


w = H.Hutia(); w.resize(1440, 900); w.show(); w.testing = True; QTest.qWait(300)
bench = PDU.attach(w)
w.tabs.setCurrentIndex(w.wb_keys.index("wb_part")); QTest.qWait(100)
w.file_new(); w.add_feature("pad", profile="rect"); QTest.qWait(200)    # 50 × 30 × 20
check("상자", abs(vol() - 30000) < 1)

bench.buttons["pocket"].click(); QTest.qWait(200); d = bench.dialog
check("포켓 창에 끝 칸 셋", all(k in d.widgets for k in ("until", "until_face", "until_offset")))
d.widgets["z"][0].setText("20"); d.widgets["depth"][0].setText("-5"); d.widgets["until"][0].setCurrentText("다음 면까지")
msg = wait(d)
check("다음 면까지 미리 보기(끝까지 뚫림)", abs(vol() - (30000 - 100 * 20)) < 1, msg)
d.widgets["until"][0].setCurrentText("XY"); d.widgets["until_offset"][0].setText("5"); msg = wait(d)
check("XY + 5 까지(깊이 15)", abs(vol() - (30000 - 100 * 15)) < 1, msg)
d.widgets["until"][0].setCurrentText("고른 면까지"); msg = wait(d)
check("고른 면까지 — 면 없으면 막힘", not d.buttons.button(QDialogButtonBox.Ok).isEnabled() or "고르고" in msg, msg)
bot = [i for i, f in enumerate(d.base_solid.val().Faces()) if f.geomType() == "PLANE" and abs(f.Center().z) < 1e-6]
d.widgets["until_offset"][0].setText("0")
w.sel_items = [(0, "face", bot[0])] if bot else []
d.btn_until_face.click(); msg = wait(d)
check("고른 면(바닥)까지 → 끝까지", abs(vol() - (30000 - 100 * 20)) < 1, msg)
d.widgets["until"][0].setCurrentText("XY"); d.widgets["until_offset"][0].setText("5"); wait(d)
w.save_window_shot(os.path.join(OUT, "01_pocket_until.png"))
d.buttons.button(QDialogButtonBox.Ok).click(); QTest.qWait(300)
fp = w.doc["parts"][0]["features"][-1]
check("확인 → until 은 XY 로 저장", fp["params"].get("until") == "XY" and fp["params"].get("until_offset") == 5.0 and abs(vol() - 28500) < 1,
      str({k: fp["params"].get(k) for k in ("until", "until_offset")}))
# 다시 열면 그대로 보임
d = bench.edit(0, fp["id"]); QTest.qWait(200)
check("다시 열면 XY · 5", d.widgets["until"][0].currentText() == "XY" and d.widgets["until_offset"][0].text() == "5")
d.reject(); QTest.qWait(100)
# 돌출(패드)도 트리 「고치기」 로 값 창
pad = w.doc["parts"][0]["features"][0]
d = bench.edit(0, pad["id"]); QTest.qWait(200)
check("돌출 고치기 → 값 창(끝 칸 포함)", d is not None and d.ftype == "pad" and "until" in d.widgets and "draft" in d.widgets)
d.widgets["depth"][0].setText("25"); msg = wait(d)
check("돌출 깊이 25 미리 보기(그 작업까지)", "37,500.0" in msg, msg)
d.reject(); QTest.qWait(300)
check("취소 → 그대로", abs(vol() - 28500) < 1)

# ── 스케처 단추 ──
sk, L = rect_sketch(40, 20); sk.solve()
ed = SU.SketchEditor(w, sk.to_dict()); ed.resize(1080, 700); ed.show(); QTest.qWait(200)
check("스케처 단추 넷", set(getattr(ed, "shape_btns", {})) == {"slot_tool", "polygon_tool", "corner_tool", "chamfer_tool"})
import hutia_upto_ui as UU
ed.sel = [("l", L[0]), ("l", L[1])]; UU.corner_tool(ed, 3.0)
check("코너 단추 → 호 하나", len(ed.sk.arcs) == 1 and len(ed.exprs) == len(ed.sk.cons))
ed.sel = [("l", L[2]), ("l", L[3])]; UU.chamfer_tool(ed, 4.0)
check("모따기 단추 → 선 5개", len(ed.sk.lines) == 5 and len(ed.exprs) == len(ed.sk.cons))
ed._shape_auto = {"가운데1 X": 60, "가운데1 Y": 10, "가운데2 X": 90, "가운데2 Y": 10, "반지름": 5}; UU.slot_tool(ed)
check("슬롯 단추", len(ed.sk.arcs) == 3)
ed._shape_auto = {"가운데 X": 20, "가운데 Y": 45, "반지름(꼭짓점까지)": 10, "꼭짓점 수": 6, "돌림(°)": 0}; UU.polygon_tool(ed)
check("다각형 단추 → 선 6 더", len(ed.sk.lines) == 5 + 2 + 6)
ed.sel = [("l", L[0])]; UU.corner_tool(ed, 3.0)
check("선 하나만 고르면 안내", "두 개" in ed.statusBar().currentMessage() if hasattr(ed, "statusBar") else True)
ok_solve, err = ed.sk.solve()
check("전부 풀림", ok_solve, f"{err:.2g}")
ed.canvas.fit(); QTest.qWait(200); ed.grab().save(os.path.join(OUT, "02_sketch_shapes.png"))
ed.undo(); QTest.qWait(100)
check("되돌리기 → 다각형 빠짐", len(ed.sk.lines) == 7)
ed.reject()

n = sum(ok); print(f"\n{n}/{len(ok)} 통과")
app.quit()
