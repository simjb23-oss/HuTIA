# 곡면 설계 작업대 화면 시험 — 앱에 붙여 단추를 누르고, 3D 에서 실제로 눌러 고르고, 보기 메뉴로 줄무늬 · 곡률 색. 창 하나만 찍는다.
# python uitest_gsd.py [그림 폴더]
import sys, os, math, tempfile
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
import hutia_app as H
import hutia_model as M
import hutia_gsd_ui as GU

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "gsd")
os.makedirs(OUT, exist_ok=True)
qa = QApplication(sys.argv); qa.setStyleSheet(H.STYLE)
ok = []
def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)

w = H.Hutia(); w.resize(1500, 920); w.show(); w.testing = True; QTest.qWait(300)
p = GU.install(w); GU.install(w)
check("작업대 탭 · 패널 · 보기 메뉴(두 번 붙여도 하나)", w.tabs.tabText(w.gsd_tab) == "곡면 설계" and sum(1 for i in range(w.tabs.count()) if w.tabs.tabText(i) == "곡면 설계") == 1
      and len(w.gsd_view_actions) == 3)
names = [w.tabs.tabText(i) for i in range(w.tabs.count())]
from PySide6.QtGui import QAction
check("「곡면」 탭은 「곡면 설계」 하나로 합침(로프트 · G2 필렛 · 이음 검사 · 커버 예제 단추 옮김)", "곡면" not in names and "wb_surf" not in w.wb_keys
      and len(w.wb_keys) == w.tabs.count() and {"g2fillet", "cont", "cover_demo"} <= {k for b, k in w.tool_btns if (w.tabs.widget(w.gsd_tab).isAncestorOf(b) if not isinstance(b, QAction) else b in w.gsd_tb_actions.values())}, str(names))
from PySide6.QtWidgets import QToolButton
bar = [b.text() for b in w.tabs.widget(w.gsd_tab).findChildren(QToolButton) if b.parent() is w.tabs.widget(w.gsd_tab)]
check("도구 줄 묶음(만들기 · 선·점·평면 · 고치기 · 옮기기 · 보기·분석) — 밖에 선 단추 24개 이하 · 나머지는 펼침 메뉴", len(bar) <= 24
      and {"만들기", "선 · 점 · 평면", "고치기", "옮기기 · 대칭", "보기 · 분석"} <= set(bar)
      and [a.text() for a in w.gsd_edit_menu.actions()][:2] == ["나누기", "경계 나누기"] and "곡면 띄우기" in [a.text() for a in w.gsd_make_menu.actions()], f"{len(bar)}개 {bar}")
w.tabs.setCurrentIndex(w.wb_keys.index("wb_part")); w.dock_prop.raise_(); QTest.qWait(100)
w.tabs.setCurrentIndex(w.gsd_tab); QTest.qWait(150)
from PySide6.QtWidgets import QTabBar
bars = [tb for tb in w.findChildren(QTabBar) if tb is not w.tabs.tabBar() and any(tb.tabText(i) == "곡면 설계" for i in range(tb.count()))]
check("위 탭 누르면 오른쪽 「곡면 설계」 패널이 앞으로 · 이름 안 잘림", not w.dock_gsd.visibleRegion().isEmpty() and w.dock_prop.visibleRegion().isEmpty()
      and bars and all(tb.elideMode() == Qt.ElideNone for tb in bars), str([tb.tabText(tb.currentIndex()) for tb in bars]))
w.set_lang("en"); en = w.tabs.tabText(w.gsd_tab); w.set_lang("ko")
check("영어 탭 이름 · 옮긴 단추 번역", en == "Surface Design" and w.tabs.tabText(w.gsd_tab) == "곡면 설계", en)
w.file_new(); w.add_feature("pad", profile="rect"); QTest.qWait(300)
box = w.built[0][0].val(); bb = box.BoundingBox()
E = box.Edges()
def eidx(pred):
    return next(i for i, e in enumerate(E) if pred(e.Center()) and e.BoundingBox().zlen < 1e-6 or (pred(e.Center()) and e.BoundingBox().zlen > 1e-6 and False))
top = [i for i, e in enumerate(E) if abs(e.Center().z - bb.zmax) < 1e-6]
check("시험 상자", len(top) == 4, f"{bb.xlen}×{bb.ylen}×{bb.zlen}")

def disp(x, y, z):
    r = w.ren; r.SetWorldPoint(x, y, z, 1.0); r.WorldToDisplay(); d = r.GetDisplayPoint(); return int(round(d[0])), int(round(d[1]))

# 1 채우기(G0): 상자 윗 모서리 4개
w.sel_items = [(0, "edge", i) for i in top]; p.cont.setCurrentText("G0"); p.btn["fill"].click(); QTest.qWait(200)
o1 = w.doc["gsd"][-1]; s1 = w.gsd_built[o1["id"]][0]
check("[채우기] 윗면 구멍 → 면 1500 mm²", s1 is not None and abs(s1.Area() - bb.xlen * bb.ylen) < 1.0, w.gsd_built[o1["id"]][1])
# 2 늘이기: 3D 에서 실제로 곡면을 누르고(면) → Ctrl+모서리(y=-15) 누르기
w.view_iso(); QTest.qWait(100)
w.set_pick("face"); x, y = disp(0, 0, bb.zmax); w.pick(x, y)
check("3D 누르기 → 곡면 세트 면이 먼저 골라짐", w.gsd_sel == [(o1["id"], "face", 0)], str(w.gsd_sel))
w.set_pick("edge"); x, y = disp(0, bb.ymin, bb.zmax); w.pick(x, y, add=True)
ek = [k for k in w.gsd_sel if k[1] == "edge"]
ed = s1.Edges()[ek[0][2]] if ek else None
check("Ctrl+누르기 → 곡면 모서리(y=-15) 더해짐", ed is not None and abs(ed.Center().y - bb.ymin) < 1e-3, str(w.gsd_sel))
p.length.setValue(10.0); p.btn["extend"].click(); QTest.qWait(200)
o2 = w.doc["gsd"][-1]; s2 = w.gsd_built[o2["id"]][0]
check("[늘이기] y 쪽으로 10 → 넓이 2000, 앞 곡면은 숨김", s2 is not None and abs(s2.Area() - bb.xlen * (bb.ylen + 10)) < 2.0 and o1["id"] in w.gsd_hidden,
      w.gsd_built[o2["id"]][1])
# 3 돌출 곡면: 상자 바닥 모서리(y=-15) 를 Z 로 40
bi = next(i for i, e in enumerate(E) if abs(e.Center().z - bb.zmin) < 1e-6 and abs(e.Center().y - bb.ymin) < 1e-6)
w.sel_items = [(0, "edge", bi)]; p.dir.setCurrentText("Z"); p.length.setValue(40.0); p.btn["extrude"].click(); QTest.qWait(200)
o3 = w.doc["gsd"][-1]; s3 = w.gsd_built[o3["id"]][0]
check("[돌출 곡면] 바닥 모서리 → 벽 2000 mm²", s3 is not None and abs(s3.Area() - bb.xlen * 40) < 1.0)
# 4 나누기: 늘인 면을 벽으로
w.gsd_sel = [(o2["id"], "face", 0), (o3["id"], "face", 0)]; p.btn["split"].click(); QTest.qWait(200)
o4 = w.doc["gsd"][-1]; s4 = w.gsd_built[o4["id"]][0]
check("[나누기] 2조각(넓이 합 그대로)", s4 is not None and len(s4.Faces()) == 2 and abs(sum(f.Area() for f in s4.Faces()) - s2.Area()) < 1.0,
      [round(f.Area(), 1) for f in s4.Faces()] if s4 else w.gsd_built[o4["id"]][1])
w.undo(); QTest.qWait(200)
check("되돌리기 → 나누기 없어짐", not any(o["op"] == "split" for o in w.doc["gsd"]))
# 5 자르기: 남길 쪽 = 늘인 면의 상자 위쪽 · 벽의 아래쪽
w.gsd_sel = [(o2["id"], "face", 0), (o3["id"], "face", 0)]
w.gsd_pos[("gsd", o2["id"], "face", 0)] = (0.0, 0.0, bb.zmax); w.gsd_pos[("gsd", o3["id"], "face", 0)] = (0.0, bb.ymin, 5.0)
p.btn["trim"].click(); QTest.qWait(200)
o5 = w.doc["gsd"][-1]; s5 = w.gsd_built[o5["id"]][0]
check("[자르기] 윗면 + 벽 아래 = 면 2, 넓이 1500+1000", s5 is not None and len(s5.Faces()) == 2 and abs(s5.Area() - (bb.xlen * bb.ylen + bb.xlen * bb.zmax)) < 2.0,
      w.gsd_built[o5["id"]][1])
# 6 잇기: 채운 면 가장자리(x=+25, z20) ↔ 바닥 모서리(x=+25)를 -X 로 30 민 띠(상자 밑)의 가장자리(x=25, z0) — 바깥으로 둥근 코
xi = next(i for i, e in enumerate(E) if abs(e.Center().z - bb.zmin) < 1e-6 and abs(e.Center().x - bb.xmax) < 1e-6)
w.sel_items = [(0, "edge", xi)]; p.dir.setCurrentText("X"); p.length.setValue(-30.0); p.btn["extrude"].click(); QTest.qWait(200)
o6 = w.doc["gsd"][-1]; s6 = w.gsd_built[o6["id"]][0]
ea = next(i for i, e in enumerate(s1.Edges()) if abs(e.Center().x - bb.xmax) < 1e-6)
eb = next(i for i, e in enumerate(s6.Edges()) if abs(e.Center().x - bb.xmax) < 1e-6)
w.gsd_sel = [(o1["id"], "edge", ea), (o6["id"], "edge", eb)]; p.btn["blend"].click(); QTest.qWait(200)
o7 = w.doc["gsd"][-1]; s7, msg7 = w.gsd_built[o7["id"]]
g1 = float(msg7.split("꺾임 ")[1].split("°")[0]) if s7 is not None else 99
check("[잇기] 양쪽 면에 접선 이어짐(꺾임 < 0.5°)", s7 is not None and g1 < 0.5, msg7)
# 7 붙이기 · 입체로: 상자 옆 · 바닥 5면 + 채운 면 → 입체
others = [i for i, f in enumerate(box.Faces()) if f.Center().z < bb.zmax - 1e-6]
w.sel_items = [(0, "face", i) for i in others]; w.gsd_sel = [(o1["id"], "face", 0)]; p.btn["solid"].click(); QTest.qWait(200)
o8 = w.doc["gsd"][-1]; s8, msg8 = w.gsd_built[o8["id"]]
check("[입체로] 상자 5면 + 채운 면 → 부피 = 상자", s8 is not None and abs(s8.Volume() - box.Volume()) < 1.0, msg8)
w.gsd_sel = [(o7["id"], "face", 0), (o6["id"], "face", 0)]; p.btn["join"].click(); QTest.qWait(200)
o9 = w.doc["gsd"][-1]; s9, msg9 = w.gsd_built[o9["id"]]
check("[붙이기] 잇기 면 + 띠 → 한 껍질(면 2)", s9 is not None and len(s9.Faces()) == 2, msg9)
# 8 부품을 바꾸면 그 면을 참조한 곡면이 따라 바뀜(채우기 = 상자 윗면 넓이)
w.push_undo(); w.doc["parts"][0]["features"][0]["params"]["w"] = 70.0; w.rebuild_all(); QTest.qWait(300)
s1b = w.gsd_built[o1["id"]][0]
check("상자 폭 50→70 → 채운 면도 2100 mm²(참조 따라감)", s1b is not None and abs(s1b.Area() - 70 * bb.ylen) < 1.0, round(s1b.Area(), 1) if s1b else "")
w.undo(); QTest.qWait(300)
# 9 보기 메뉴: 줄무늬 · 곡률 색
w.view_iso(); w.refresh_view(); QTest.qWait(100)
w.gsd_view_actions[0].trigger(); QTest.qWait(200)
za = [a for a, i in w.gsd_pick.items() if i[1] == "face" and a.GetMapper().GetInput().GetPointData().GetArray("zebra_t") is not None]
check("보기 메뉴 → 줄무늬(곡면 세트에 칠함)", len(za) >= 2, w.statusBar().currentMessage())
w.save_window_shot(os.path.join(OUT, "gsd_zebra.png"))
w.gsd_view_actions[1].trigger(); QTest.qWait(200)
ca = [a for a, i in w.gsd_pick.items() if i[1] == "face" and a.GetMapper().GetInput().GetPointData().GetArray("curv_rgb") is not None]
check("보기 메뉴 → 곡률 색", len(ca) >= 2, w.statusBar().currentMessage())
w.save_window_shot(os.path.join(OUT, "gsd_curvature.png"))
w.gsd_view_actions[2].trigger(); QTest.qWait(100)
# 10 목록: 오류 없음 · 오른쪽 단추 숨기기 · 지우기
check("곡면 세트 목록 = 작업 수, 빨간 줄 없음", p.list.count() == len(w.doc["gsd"]) and all(w.gsd_built[o["id"]][0] is not None for o in w.doc["gsd"]),
      [p.list.item(i).text()[:40] for i in range(p.list.count())])
n0 = len(w.doc["gsd"]); p.toggle(o9["id"]); QTest.qWait(100)
check("숨기기", o9["id"] not in [i[0] for i in w.gsd_pick.values()])
p.delete(o9["id"]); QTest.qWait(100)
check("지우기", len(w.doc["gsd"]) == n0 - 1)
# 11 저장 → 열기: 곡면 세트가 같이 저장되고 다시 계산됨
fn = os.path.join(tempfile.gettempdir(), "uitest_gsd.hutia"); M.save(w.doc, fn)
w.doc = M.load(fn); w.rebuild_all(); QTest.qWait(300)
check("저장 → 열기 후 곡면 세트 그대로 다시 계산", len(w.doc["gsd"]) == n0 - 1 and all(w.gsd_built[o["id"]][0] is not None for o in w.doc["gsd"]))
# 12 잘못 고르면 알림(오류로 죽지 않음)
w.sel_items = []; w.gsd_sel = []; p.btn["blend"].click()
check("고른 것이 모자라면 알림 글", p.report.text().startswith("⚠"), p.report.text())
w.set_pick("face"); w.view_iso(); w.refresh_view(); QTest.qWait(200)
w.save_window_shot(os.path.join(OUT, "gsd_workbench.png"))
print(f"\n화면 시험 {sum(ok)}/{len(ok)} 통과")
sys.exit(0 if all(ok) else 1)
