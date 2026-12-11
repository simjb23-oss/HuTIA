# 곡면 탭 화면 시험 — 커버 예제 · 곡률 색 · 제브라 · 이음 검사 · G2 필렛 단추 · 곡면 작업 속성 창. 창 하나만 찍는다.
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
import hutia_app as H
import hutia_model as M

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "v06", "surface")
os.makedirs(OUT, exist_ok=True)
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []
def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)

w = H.Hutia(); w.resize(1440, 900); w.show(); w.testing = True; QTest.qWait(300)
w.tabs.setCurrentIndex(w.wb_keys.index("wb_gsd")); QTest.qWait(100)
check("곡면 탭(곡면 설계로 합침)", w.tabs.tabText(w.tabs.currentIndex()) == "곡면 설계")
w.load_cover(); QTest.qWait(300)
part = w.doc["parts"][0]
check("커버 예제(오류 없음)", w.built[0][0] is not None and not w.built[0][1] and [f["type"] for f in part["features"]] == ["skin", "skin", "hole", "g2fillet"])
w.save_window_shot(os.path.join(OUT, "cover.png"))
w._surf("curv"); QTest.qWait(200)
act = next(a for a, i in w.pick_index.items() if i[1] == "face")
check("곡률 색", act.GetMapper().GetInput().GetPointData().GetArray("curv_rgb") is not None and act.GetMapper().GetScalarVisibility() == 1, w.statusBar().currentMessage())
w.save_window_shot(os.path.join(OUT, "cover_curvature.png"))
w._surf("zebra"); QTest.qWait(200)
act = next(a for a, i in w.pick_index.items() if i[1] == "face")
check("제브라(촘촘한 삼각형 + 정확한 법선)", act.GetMapper().GetInput().GetPointData().GetArray("zebra_rgb") is not None and act.GetMapper().GetInput().GetNumberOfCells() > 5000, str(act.GetMapper().GetInput().GetNumberOfCells()))
w.save_window_shot(os.path.join(OUT, "cover_zebra.png"))
w._surf("cont"); QTest.qWait(200)
c = w.last_cont.counts
check("이음 검사 표 — 커버는 G1 · 꺾임 · 틈 없음", c["G2"] > 0 and c["G1"] == 0 and c["틈"] == 0, str(c))
check("이음 모서리 색칠", len(w.hl_actors) >= c["G2"])
w.last_cont.show(); QTest.qWait(200); w.last_cont.grab().save(os.path.join(OUT, "continuity_table.png")); w.last_cont.close()
w.save_window_shot(os.path.join(OUT, "cover_continuity.png"))
# 곡면 작업 고르면 속성 창이 열린다(단면 목록 칸)
f0 = part["features"][0]; w.sel_feature = (0, f0["id"]); w.show_props(("feat", 0, f0["id"])); QTest.qWait(100)
from PySide6.QtWidgets import QTableWidget, QPushButton
tbs = w.prop_form_holder.findChildren(QTableWidget)
check("곡면 로프트 속성 창 — 단면 표(4줄 × a b n z 돌림)", tbs and tbs[0].rowCount() == 4 and tbs[0].item(1, 3).text() == "=cover_h*0.3")
tbs[0].item(3, 2).setText("3.2")  # 맨 위 단면을 더 네모나게
btn = next(b for b in w.prop_form_holder.findChildren(QPushButton) if "적용" in b.text()); btn.click(); QTest.qWait(300)
part = w.doc["parts"][0]
check("단면 표 고쳐 [적용] → 다시 만들어짐", part["features"][0]["params"]["sections"][3]["n"] == 3.2 and not w.built[0][1], str(part["features"][0]["params"]["sections"][3]) + " " + str(w.built[0][1]) + " " + w.statusBar().currentMessage())
w.undo(); QTest.qWait(200)
# 파라미터 바꾸면 다시 만들어지고 G2 그대로
w.push_undo(); next(q for q in w.doc["params"] if q["name"] == "cover_h")["expr"] = "115"; w.rebuild_all(); QTest.qWait(200)
w._surf("cont"); c2 = w.last_cont.counts
check("cover_h 100→115 다시 만들어도 G1 · 틈 없음", not w.built[0][1] and c2["G1"] == 0 and c2["틈"] == 0, str(c2))
w.undo(); QTest.qWait(200)
# G2 필렛 단추: 상자 부품에서 모서리 하나 골라 누르기
w.file_new(); w.add_feature("pad", profile="rect"); QTest.qWait(200)
s = w.built[0][0]; es = s.val().Edges()
i = max(range(len(es)), key=lambda k: (es[k].Center().z, es[k].Center().x))
w.sel_items = [(0, "edge", i)]; w.add_g2fillet(); QTest.qWait(300)
f = w.doc["parts"][0]["features"][-1]
check("G2 필렛 단추 → 작업이 들어가고 오류 없음", f["type"] == "g2fillet" and not w.built[0][1] and w.built[0][0].val().Volume() < s.val().Volume())
w._surf("cont"); c3 = w.last_cont.counts
check("상자 G2 필렛 이음 G2", c3["G2"] >= 2 and c3["G1"] == 0, str(c3))
w.save_window_shot(os.path.join(OUT, "box_g2fillet.png"))
print(f"{sum(ok)}/{len(ok)} 통과"); sys.exit(0 if all(ok) else 1)
