# 배선 탭 시험 — 모터 · 칸막이 · 기판, 고른 면을 단자로 → 경로 깔기 → 3D 전선 (박철중)
import sys, os, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QPushButton
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
import hutia_app as H
import hutia_model as M

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "v09", "wire")
os.makedirs(OUT, exist_ok=True)
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []
def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)

d = M.new_doc(); d["parts"] = []
mo = M.new_part("모터"); d["parts"].append(mo); M.new_feature(mo, "pad", profile="circle", d=40.0, depth=50.0)
wl = M.new_part("칸막이"); d["parts"].append(wl); M.new_feature(wl, "pad", profile="rect", w=4.0, h=80.0, depth=60.0); wl["placement"].update(x=75.0)
pc = M.new_part("기판"); d["parts"].append(pc); M.new_feature(pc, "pad", profile="rect", w=60.0, h=40.0, depth=2.0); pc["placement"].update(x=150.0, z=10.0)
src = os.path.join(tempfile.gettempdir(), "hutia_wire_rig.hutia"); M.save(d, src)

w = H.Hutia(); w.resize(1440, 900); w.show(); QTest.qWait(300); w.testing = True
w.file_open(src); QTest.qWait(200)
wp = w.wire_panel
check("배선 도크 · 탭 있음", wp is not None and "wb_wire" in w.wb_keys)
w.tabs.setCurrentIndex(w.wb_keys.index("wb_wire")); QTest.qWait(200)
check("탭을 누르면 배선 도크 · 면 고르기", w.dock_wire.isVisible() and w.pick_mode == "face")

def top(pi):
    fs = w.built[pi][0].val().Faces()
    return max((i for i, f in enumerate(fs) if f.geomType() == "PLANE" and f.normalAt(f.Center()).z > 0.99), key=lambda i: fs[i].Center().z)
w.sel_items = [(0, "face", top(0))]; QTest.mouseClick(wp.findChild(QPushButton, "wire_from"), Qt.LeftButton)
check("모터 윗면 → 시작 단자", wp.ends["from"]["part"] == "모터" and wp.ends["from"]["dir"] == [0, 0, 1] and abs(wp.ends["from"]["at"][2] - 50) < 1e-6, wp.from_lbl.text())
w.sel_items = [(2, "face", top(2))]; w._wireui("to")
check("기판 윗면 → 끝 단자", wp.ends["to"]["part"] == "기판", wp.to_lbl.text())
wp.name.setText("모터 전원"); wp.wire.setCurrentText("AWG20"); wp.cores.setValue(2); wp.current.setValue(2.0); wp.volt.setValue(12.0)
n_undo = len(w.undo_stack)
QTest.mouseClick(wp.findChild(QPushButton, "wire_add"), Qt.LeftButton)
check("배선 더하기 → doc['harness']", len(w.doc.get("harness", [])) == 1 and wp.list.count() == 1 and len(w.undo_stack) == n_undo + 1)
w.undo(); QTest.qWait(100)
check("Ctrl+Z 로 배선 빠짐", len(w.doc.get("harness", [])) == 0 and wp.list.count() == 0)
w.redo(); QTest.qWait(100)
check("Ctrl+Y 로 다시 들어옴", len(w.doc.get("harness", [])) == 1 and wp.list.count() == 1)
wp.route(wait=True); QTest.qWait(300)
r = wp.results and wp.results[0][1]
check("경로 깔림 · 점검 결과", r and r["length"] > 0 and set(r["checks"]) >= {"굽힘 반경", "허용 전류", "전압 강하", "간섭"}, wp.msg.text().replace("\n", " / "))
check("칸막이를 피해 넘어감(간섭 없음)", r and r["checks"]["간섭"] and max(p[2] for p in r["points"]) > 60, f"최고 z {r and max(p[2] for p in r['points']):.1f}")
check("3D 에 전선 입체", len(w.wire_actors) == 1 and w.wire_actors[0].GetMapper().GetInput().GetNumberOfCells() > 0)
check("기록에 결과(자를 길이)", (w.doc["harness"][0].get("result") or {}).get("cut_length", 0) > 0 and "✓" in wp.list.item(0).text() or "⚠" in wp.list.item(0).text(), wp.list.item(0).text())
w.view_iso(); QTest.qWait(100)
w.save_window_shot(os.path.join(OUT, "wire_rig.png"))
p = os.path.join(tempfile.gettempdir(), "hutia_wire_test.hutia"); M.save(w.doc, p)
w.file_open(p); QTest.qWait(200)
check("저장 후 다시 열어도 배선 · 결과 남음", len(w.doc.get("harness", [])) == 1 and w.doc["harness"][0].get("result", {}).get("cut_length") == r["cut_length"])
w._wireui("clear")
check("선 지우기", len(w.wire_actors) == 0)
wp.list.setCurrentRow(0); QTest.mouseClick(wp.findChild(QPushButton, "wire_del"), Qt.LeftButton)
check("고른 배선 지우기", len(w.doc.get("harness", [])) == 0)
w.sel_items = []; wp.set_end("from")
check("면 없이 단자 누르면 막음", "먼저 고르세요" in wp.msg.text())
w.set_lang("en"); QTest.qWait(100)
check("영어 탭 이름", w.tabs.tabText(w.wb_keys.index("wb_wire")) == "Harness" and w.dock_wire.windowTitle() == "Harness")
w.set_lang("ko")
# ── 묶음 · 길이표(주철민 hutia_harness_bundle) ──
import csv
for nm, wire in (("모터-기판 A", "AWG20"), ("모터-기판 B", "AWG22")):
    w.sel_items = [(0, "face", top(0))]; wp.set_end("from"); w.sel_items = [(2, "face", top(2))]; wp.set_end("to")
    wp.name.setText(nm); wp.wire.setCurrentText(wire); wp.add()
check("묶음 칸에 배선 2개가 체크 목록으로", wp.b_members.count() == 2)
w.sel_items = [(1, "face", top(1))]; QTest.mouseClick(wp.findChild(QPushButton, "bundle_pt"), Qt.LeftButton)
check("고른 면 가운데 → 줄기 점(세계 좌표)", wp.b_trunk.text() == "75,0,60", wp.b_trunk.text())
wp.b_trunk.setText("25,0,95; 75,0,95; 125,0,95")
wp.b_members.item(0).setCheckState(Qt.Checked)
QTest.mouseClick(wp.findChild(QPushButton, "bundle_add"), Qt.LeftButton)
check("하나만 체크하면 막음", "두 개 이상" in wp.msg.text() and not w.doc.get("bundles"))
wp.b_members.item(1).setCheckState(Qt.Checked); wp.b_name.setText("모터 묶음")
n_undo = len(w.undo_stack)
QTest.mouseClick(wp.findChild(QPushButton, "bundle_add"), Qt.LeftButton)
check("묶음 더하기 → doc['bundles']", len(w.doc.get("bundles", [])) == 1 and w.doc["bundles"][0]["members"] == ["모터-기판 A", "모터-기판 B"]
      and len(w.doc["bundles"][0]["trunk"]) == 3 and wp.b_list.count() == 1 and len(w.undo_stack) == n_undo + 1, wp.msg.text())
w.undo(); QTest.qWait(100)
check("Ctrl+Z 로 묶음 빠짐", not w.doc.get("bundles") and wp.b_list.count() == 0)
w.redo(); QTest.qWait(100)
wp.route(wait=True); QTest.qWait(300)
b = w.doc["bundles"][0]; br = b.get("result") or {}
check("경로 깔기 → 묶음 결과(줄기 길이 · 묶음 지름)", br.get("length", 0) > 99 and br.get("od", 0) > 0, wp.msg.text().replace("\n", " / "))
check("두 배선이 묶음을 따라 깔림", all(h.get("bundle") == "모터 묶음" and (h.get("result") or {}).get("length") for h in w.doc["harness"]))
check("3D 에 배선 2 + 묶음 줄기 1", len(w.wire_actors) == 3, str(len(w.wire_actors)))
w.view_iso(); QTest.qWait(100); w.save_window_shot(os.path.join(OUT, "wire_bundle.png"))
csvp = os.path.join(tempfile.gettempdir(), "hutia_wire_table.csv")
if os.path.exists(csvp): os.remove(csvp)
wp.save_table(csvp)
rows = list(csv.reader(open(csvp, encoding="utf-8-sig")))
check("[길이표] → CSV(머리 + 배선 2 + 묶음 1, 엑셀용 BOM)", len(rows) == 4 and rows[0][0] == "번호" and rows[3][1] == "묶음"
      and open(csvp, "rb").read(3) == b"\xef\xbb\xbf", " / ".join(",".join(r[:4] + r[9:11]) for r in rows[1:]))
check("[길이표] 단추가 있음", wp.findChild(QPushButton, "wire_table") is not None)
wp.b_list.setCurrentRow(0); QTest.mouseClick(wp.findChild(QPushButton, "bundle_del"), Qt.LeftButton)
check("고른 묶음 지우기 → 배선의 묶음 표시도 빠짐", not w.doc.get("bundles") and not any(h.get("bundle") or h.get("via") for h in w.doc["harness"]))
print(f"\n{sum(ok)}/{len(ok)} 통과")
sys.exit(0 if all(ok) else 1)
