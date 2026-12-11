# 조립 작업대 화면 시험(김호철 2026-12-10) — 앱을 띄워 패널 단추를 누르고, 3D 화면에서 면을 눌러 구속 · 나침반 끌기 · 간섭 빨강 · BOM 창.
import sys, os, time, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QPushButton
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
import hutia_app as H, hutia_model as M, hutia_asm_ui as AU
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "v10_asm")
os.makedirs(OUT, exist_ok=True)
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []; T0 = time.time()


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)


w = H.Hutia(); w.resize(1440, 900); w.show(); w.testing = True; QTest.qWait(300)
P = getattr(w, "asm_panel", None)
check("앱이 처음 뜰 때 조립 패널이 붙어 있음(hutia_app 등록 줄)", P is not None)
P = P or AU.install(w)
w.tabs.setCurrentIndex(w.wb_keys.index("wb_part")); QTest.qWait(50)
on_part = w.dock_asm.visibleRegion().isEmpty()
w.tabs.setCurrentIndex(w.wb_keys.index("wb_asm")); QTest.qWait(80)
check("위 「조립」 탭을 누르면 조립 패널이 앞으로(부품 설계 탭에선 뒤로)", on_part and not w.dock_asm.visibleRegion().isEmpty())
btn = lambda name: P.findChild(QPushButton, name)


def click(name):
    QTest.mouseClick(btn(name), Qt.LeftButton); QTest.qWait(80)


def part(name, w_, h_, d_, **pl):
    p = M.new_part(name); M.new_feature(p, "pad", profile="rect", w=w_, h=h_, depth=d_); p["placement"].update(pl); return p


def bbox(pi):
    return M.placed(w.doc["parts"][pi], w.built[pi][0]).val().BoundingBox()


def face_idx(pi, pred):
    fs = M.placed(w.doc["parts"][pi], w.built[pi][0]).val().Faces()
    return next(k for k, f in enumerate(fs) if f.geomType() == "PLANE" and pred(f.normalAt(f.Center())))


def click_face(pi, k):
    """그 면 가운데를 3D 화면에서 누른다(앱 pick) — 그 면이 골라졌는지 돌려줌."""
    c = M.placed(w.doc["parts"][pi], w.built[pi][0]).val().Faces()[k].Center()
    w.ren.SetWorldPoint(c.x, c.y, c.z, 1.0); w.ren.WorldToDisplay(); x, y, _ = w.ren.GetDisplayPoint()
    w.pick(int(x), int(y)); got = bool(w.sel_items) and tuple(w.sel_items[-1][:3]) == (pi, "face", k)
    QTest.qWait(60)
    return got


top = lambda pi: face_idx(pi, lambda n: n.z > 0.999)
w.file_new(); w.doc["parts"] = [part("바닥판", 60.0, 60.0, 10.0), part("블록", 20.0, 20.0, 10.0, x=80.0, z=30.0)]; w.doc["mates"] = []
w.rebuild_all(reset=True); QTest.qWait(200)
check("조립 패널이 오른쪽 도크에 붙음", w.dock_asm.isVisible() and btn("mate_coin") is not None)
# 1 일치: 바닥판 윗면 → 블록 윗면(같은 쪽) = 면 맞춤
click("mate_coin"); h1 = click_face(0, top(0)); h2 = click_face(1, top(1)); QTest.qWait(300)
check("일치: 3D 화면에서 두 윗면을 눌러 같은 평면", h1 and h2 and any(m["type"] == "flush" for m in w.doc["mates"]) and abs(bbox(1).zmax - 10) < 1e-6,
      f"고름 {h1},{h2} · 블록 윗면 z {bbox(1).zmax:.3f}")
w.doc["mates"] = []; w.rebuild_all()
# 2 거리 5
P.val.setValue(5.0); click("mate_dist"); click_face(0, top(0)); click_face(1, top(1)); QTest.qWait(300)
check("거리 5: 블록 윗면이 바닥판 윗면 위 5", abs(bbox(1).zmax - 15) < 1e-6, f"z {bbox(1).zmax:.3f} · 구속 {len(w.doc['mates'])}개")
# 3 각도 30
P.val.setValue(30.0); click("mate_angle"); click_face(0, top(0)); click_face(1, top(1)); QTest.qWait(300)
check("각도 30°: 블록 Z 둘레 30°", abs(w.doc["parts"][1]["placement"].get("rz", 0) - 30) < 1e-6, f"rz {w.doc['parts'][1]['placement'].get('rz')}")
w.doc["mates"] = []; w.doc["parts"][1]["placement"].update(rz=0.0, z=0.0); w.rebuild_all(); w.view_iso(); QTest.qWait(150)
# 4 나침반: 블록을 고르고 X 화살표를 끌어 -70
click("compass"); click_face(1, top(1)); QTest.qWait(100)
check("나침반: 고른 부품에 X · Y · Z 화살표", P.compass_on and len(P.compass_actors) == 3 and P.compass_part == 1)
c0 = w.doc["parts"][1]["placement"]["x"]; c, L = P._center_len(1)
tipw = (c[0] + 0.8 * L, c[1], c[2]); x0, y0 = P._disp(tipw)
pressed = P.press_at(int(round(x0)), int(round(y0)))
for k in range(1, 6):  # 화살표 끝 점이 X 로 -70 갈 화면 자리까지 마우스를 5번에 나눠 끈다
    xk, yk = P._disp((tipw[0] - 70 * k / 5, tipw[1], tipw[2])); P.drag_to(int(round(xk)), int(round(yk))); QTest.qWait(20)
d = P._drag_end() if pressed else 0.0; QTest.qWait(200)
check("나침반 X 화살표 끌기 → 블록 X 로 약 -70 옮김(1 mm 칸)", pressed and abs(d + 70) <= 1.0 and abs(w.doc["parts"][1]["placement"]["x"] - (c0 + d)) < 1e-9,
      f"눌림 {pressed} · 옮김 {d} · x {w.doc['parts'][1]['placement']['x']}")
w.save_window_shot(os.path.join(OUT, "asm_compass.png"))
# 5 이제 바닥판과 겹침(블록 z 0~10 이 바닥판 안) → 빨강 · 목록
reds = [a.GetProperty().GetColor() for a, info in w.pick_index.items() if info[1] == "face" and info[0] in (0, 1)]
check("끌어 놓자 바닥판과 겹침 → 두 부품 빨강 · 목록", P.red == {0, 1} and reds and all(abs(c_[0] - AU.RED[0]) < 1e-6 for c_ in reds) and P.lst.count() >= 1,
      f"빨강 {P.red} · 목록 {[P.lst.item(i).text() for i in range(P.lst.count())]}")
w.dock_asm.raise_(); QTest.qWait(50); w.save_window_shot(os.path.join(OUT, "asm_red.png"))
# 6 +Z 10 한 칸 → 맞닿음만(빨강 없어짐)
P.snap.setValue(10.0); click("nudge_Zp"); QTest.qWait(200)
check("+Z 10 옮기면 겹침 풀림(빨강 없음 · 맞닿음)", not P.red and any(h[1]["kind"] == "맞닿음" for h in P.hits), str([h[1]["kind"] for h in P.hits]))
# 7 겹치면 취소(strict): 거리 -8(바닥판 속으로) → 되돌림
P.strict.setChecked(True); P.val.setValue(-8.0); click("mate_dist"); n_m = len(w.doc["mates"]); x_b = dict(w.doc["parts"][1]["placement"])
P.picks = [(0, top(0))]; w.sel_items = [(1, "face", top(1))]; P.on_pick(); QTest.qWait(300)
check("겹치면 취소 켜면 파고드는 구속은 되돌림(구속 · 자리 그대로)", len(w.doc["mates"]) == n_m and w.doc["parts"][1]["placement"] == x_b and "취소" in P.hint.text(), P.hint.text()[:70])
P.strict.setChecked(False); P.toggle_compass(False)
# 8 접촉: 블록을 바닥판 옆(+X)에, 바닥판 +X 옆면 ↔ 블록 −X 옆면
w.doc["mates"] = []; w.doc["parts"][1]["placement"].update(x=60.0, y=0.0, z=0.0); w.rebuild_all(); w.view_iso(); QTest.qWait(150)
kA = face_idx(0, lambda n: n.x > 0.999); kB = face_idx(1, lambda n: n.x < -0.999)
click("mate_contact"); hA = click_face(0, kA); hB = click_face(1, kB)
if not (hA and hB):  # 옆면이 가려 화면에서 못 누르면 고른 것으로 넣어 같은 길을 탄다
    P.picks = [(0, kA)]; w.sel_items = [(1, "face", kB)]; P.on_pick()
QTest.qWait(300)
b0, b1 = bbox(0), bbox(1)
check("접촉: 블록 −X 면이 바닥판 +X 면에 닿음 · 맞닿음만", abs(b1.xmin - b0.xmax) < 1e-6 and not P.red and any(h[1]["kind"] == "맞닿음" for h in P.hits),
      f"화면 누름 {hA},{hB} · 틈 {b1.xmin - b0.xmax:.4f} · {[h[1]['kind'] for h in P.hits]}")
# 9 부품 넣기
tmp = tempfile.mkdtemp(); d0 = M.new_doc(); d0["parts"] = [part("덮개", 30.0, 30.0, 3.0)]; f = os.path.join(tmp, "덮개.hutia"); M.save(d0, f)
n0 = len(w.doc["parts"]); P.insert_hutia(f); QTest.qWait(200)
check(".hutia 부품 넣기 → 조립 오른쪽에", len(w.doc["parts"]) == n0 + 1 and bbox(len(w.doc["parts"]) - 1).xmin > b1.xmax, f"부품 {len(w.doc['parts'])}")
click("ins_new"); QTest.qWait(200)
check("새 부품 단추", len(w.doc["parts"]) == n0 + 2)
# 10 전체 간섭
w.doc["parts"][n0]["placement"].update(x=0.0, y=0.0, z=5.0); w.rebuild_all(); click("interf_all"); QTest.qWait(200)
check("전체 간섭: 겹친 짝 빨강 · 목록", len(P.red) >= 2 and any("겹침" in P.lst.item(i).text() for i in range(P.lst.count())), P.hint.text()[:70])
w.save_window_shot(os.path.join(OUT, "asm_interf_all.png"))
w.doc["parts"][n0]["placement"].update(z=10.0); w.rebuild_all(); click("interf_clear")
# 10-2 고정 · 구속 목록 · 값 고치기 · 지우기 · 트리 두 번 누르기
w.doc["mates"] = []; w.doc["parts"][1]["placement"].update(x=60.0, y=0.0, z=0.0); w.rebuild_all()
w.sel_items = [(0, "face", top(0))]; click("mate_fix")
check("고정 단추: 고른 부품에 고정 구속 · 목록에 보임", any(m["type"] == "fix" and m["move"] == "바닥판" for m in w.doc["mates"]) and P.mlist.count() == 1, P.mlist.item(0).text() if P.mlist.count() else "")
P.val.setValue(4.0); click("mate_dist"); P.picks = [(0, top(0))]; w.sel_items = [(1, "face", top(1))]; P.on_pick(); QTest.qWait(300)
k = len(w.doc["mates"]) - 1
tr = [w.tree.topLevelItem(0).child(i) for i in range(w.tree.topLevelItem(0).childCount())]
mr = next((t for t in tr if t.text(0) == "조립 구속"), None)
check("왼쪽 트리 「조립 구속」 에 2줄", mr is not None and mr.childCount() == 2, str([mr.child(i).text(0) for i in range(mr.childCount())]) if mr else "")
w.tabs.setCurrentIndex(w.wb_keys.index("wb_part")); QTest.qWait(30)
P.tree_pick(mr.child(k)); QTest.qWait(50)
check("트리 구속 줄 두 번 누르기 → 조립 패널 목록에서 골라짐 · 패널 앞으로", P.mlist.currentRow() == k and not w.dock_asm.visibleRegion().isEmpty())
P.val.setValue(12.0); click("mate_edit"); QTest.qWait(200)
check("값 고치기 4 → 12: 블록 윗면이 바닥판 위 12", abs(bbox(1).zmax - 22) < 1e-6 and w.doc["mates"][k]["gap"] == 12.0, f"z {bbox(1).zmax:.3f}")
click("mate_del"); QTest.qWait(200)
check("지우기: 구속 1개만 남음(고정)", len(w.doc["mates"]) == 1 and w.doc["mates"][0]["type"] == "fix" and P.mlist.count() == 1)
w.sel_items = [(0, "face", top(0))]; click("mate_unfix")
check("고정 풀기", not w.doc.get("mates"), str(w.doc.get("mates")))
w.save_window_shot(os.path.join(OUT, "asm_mates.png"))
# 11 BOM 창 · PLM 묶기 · 엑셀
click("bom"); QTest.qWait(300); dlg = P.bom_dlg
check("BOM 창: 부품 줄", dlg.isVisible() and dlg.tbl.rowCount() >= 4, f"{dlg.tbl.rowCount()}줄")
QTest.mouseClick(dlg.findChild(QPushButton, "bom_plm"), Qt.LeftButton); QTest.qWait(300)
filled = sum(1 for i in range(dlg.tbl.rowCount()) if dlg.tbl.item(i, 7) and dlg.tbl.item(i, 7).text())
check("PLM 에 묶기: 분해 순서 칸 · doc[plm][asm]", filled >= 2 and "asm" in w.doc.get("plm", {}), dlg.msg.text())
xl = dlg.xlsx(os.path.join(tmp, "bom.xlsx"))
check("BOM 엑셀 저장", bool(xl) and os.path.getsize(xl) > 1000, str(xl))
dlg.grab().save(os.path.join(OUT, "asm_bom.png")); dlg.close()
w.save_window_shot(os.path.join(OUT, "asm_panel.png"))
dt = time.time() - T0
check("2분 안", dt < 120, f"{dt:.1f}초")
print(f"결과: {sum(ok)}개 통과 · {len(ok) - sum(ok)}개 실패", flush=True)
app.quit()
