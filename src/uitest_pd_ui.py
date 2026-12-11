# 파트 디자인 작업대 화면 시험(주철민) — 앱 창을 띄워 단추를 누르고 값 창에 값을 넣어 미리 보기 · 확인, 트리 오른쪽 단추 · 끌어 놓기 · 여기까지 보기.
# 쓰기: python -X utf8 uitest_pd_ui.py [그림 폴더]
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QDialogButtonBox
from PySide6.QtTest import QTest
from PySide6.QtGui import QDropEvent, QPainter
from PySide6.QtCore import Qt, QPointF
import hutia_app as H
import hutia_model as M
import hutia_partdesign_ui as PDU

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out", "partdesign_ui")
os.makedirs(OUT, exist_ok=True)
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []
def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)

def vol():
    return w.built[0][0].val().Volume()

def shot(name, dlg=None):
    path = os.path.join(OUT, name); w.save_window_shot(path)
    if dlg is not None:  # 떠 있는 값 창을 창 그림 위 제자리에 겹쳐 그린다
        from PySide6.QtGui import QPixmap
        pm = QPixmap(path); p = QPainter(pm)
        tl = dlg.mapToGlobal(dlg.rect().topLeft()) - w.mapToGlobal(w.rect().topLeft())
        p.drawPixmap(tl, dlg.grab()); p.end(); pm.save(path)
    return path

def wait_preview(d):
    QTest.qWait(PDU.PREVIEW_MS + 250); app.processEvents()
    return d.status.text()

def ok_btn(d):
    d.buttons.button(QDialogButtonBox.Ok).click(); QTest.qWait(300)

def face_idx(pred):
    fs = w.built[0][0].val().Faces()
    return [i for i, f in enumerate(fs) if pred(f)]

def edge_idx(pred):
    es = w.built[0][0].val().Edges()
    return [i for i, e in enumerate(es) if pred(e)]

w = H.Hutia(); w.resize(1440, 900); w.show(); w.testing = True; QTest.qWait(300)
bench = PDU.attach(w)
w.tabs.setCurrentIndex(w.wb_keys.index("wb_part")); QTest.qWait(100)
page = w.tabs.widget(w.wb_keys.index("wb_part"))
names = [b.text() for b in bench.buttons.values()]
check("부품 설계 탭에 단추 6개(+ 앱의 패턴 · 대칭 단추 3개를 값 창으로)", len(bench.buttons) == 9 and all(b.parent() is page for b in bench.buttons.values()), str(names))

w.file_new(); w.add_feature("pad", profile="rect"); QTest.qWait(200)  # 50 × 30 × 20 상자
v_box = vol(); check("상자 50×30×20", abs(v_box - 30000) < 1, f"{v_box:.1f}")

# 1) 포켓: 단추 → 값 창 → 값 넣기 → 바로 미리 보기 → 확인
bench.buttons["pocket"].click(); QTest.qWait(200); d = bench.dialog
d.widgets["w"][0].setText("20"); d.widgets["h"][0].setText("10"); d.widgets["depth"][0].setText("5"); d.widgets["z"][0].setText("15")
msg = wait_preview(d)
check("포켓 값 넣으면 바로 미리 보기(부피 −1000)", "-1,000.0" in msg and abs(vol() - 29000) < 1, msg)
shot("01_pocket_preview.png", d)
d.widgets["depth"][0].setText("abc"); msg = wait_preview(d)
check("잘못된 값은 빨간 글 · 확인 막힘", "숫자가 아닙니다" in msg and not d.buttons.button(QDialogButtonBox.Ok).isEnabled(), msg)
d.widgets["depth"][0].setText("5"); wait_preview(d)
d.name.setText("가운데 포켓"); ok_btn(d)
part = w.doc["parts"][0]; fp = part["features"][-1]
check("포켓 확인 → 트리에 「가운데 포켓」", fp["type"] == "pocket" and fp["name"] == "가운데 포켓" and not w.built[0][1] and abs(vol() - 29000) < 1)

# 2) 나사산 구멍: 윗면을 고르고 [고른 면 가운데에 놓기] → 자리 옮김 → M4
bench.buttons["thread_hole"].click(); QTest.qWait(200); d = bench.dialog
top = face_idx(lambda f: f.geomType() == "PLANE" and abs(f.Center().z - 20) < 1e-6 and f.normalAt(f.Center()).z > 0.9)
w.sel_items = [(0, "face", top[0])]; d.btn_place.click()
check("고른 면 가운데에 놓기 → Z=20 · 방향 −Z", d.widgets["z"][0].text() == "20.000" and d.widgets["dir"][0].currentText() == "-Z")
d.widgets["x"][0].setText("18"); d.widgets["y"][0].setText("8"); d.widgets["size"][0].setCurrentText("M4"); d.widgets["depth"][0].setText("10")
msg = wait_preview(d); v_before = 29000
ok_btn(d); ft = part["features"][-1]
check("나사산 구멍 M4 확인", ft["type"] == "thread_hole" and ft["params"]["size"] == "M4" and not w.built[0][1] and vol() < v_before - 70, msg)

# 3) 변수 필렛: 세로 모서리 하나 고르기 → [3D 에서 고른 것 쓰기] → r1 1 → r2 4
bench.buttons["vfillet"].click(); QTest.qWait(200); d = bench.dialog
e = edge_idx(lambda e: e.geomType() == "LINE" and abs(e.tangentAt(0.5).z) > 0.99 and e.Center().x > 24 and e.Center().y > 14)
w.sel_items = [(0, "edge", e[0])]; d.btn_edges.click()
d.widgets["r1"][0].setText("1"); d.widgets["r2"][0].setText("4"); msg = wait_preview(d)
check("변수 필렛 미리 보기", "미리 보기" in msg and d.widgets["edges"][0].text() == "1개 고름", msg)
shot("02_vfillet_preview.png", d)
ok_btn(d); fv = part["features"][-1]
check("변수 필렛 확인", fv["type"] == "vfillet" and not w.built[0][1])

# 4) 두께 주기: 밑면 골라 +2 → 부피 +3000 근처
v0 = vol()
bench.buttons["thickness"].click(); QTest.qWait(200); d = bench.dialog
msg = wait_preview(d); check("면 안 고르면 「면을 고르세요」", "면을 고르세요" in msg, msg)
bot = face_idx(lambda f: f.geomType() == "PLANE" and abs(f.Center().z) < 1e-6)
w.sel_items = [(0, "face", bot[0])]; d.btn_faces.click(); d.widgets["t"][0].setText("2"); msg = wait_preview(d)
ok_btn(d)
check("두께 주기 +2 (밑면)", part["features"][-1]["type"] == "thickness" and not w.built[0][1] and vol() > v0 + 2500, f"{v0:.0f}→{vol():.0f}")

# 5) 면 지우기: 구멍을 뚫었다가 → 구멍 면을 골라 지우면 → 부피가 돌아온다
v_full = vol()
w.add_feature("hole", d=6.0, x=-15.0, y=0.0); QTest.qWait(200); v_hole = vol()
bench.buttons["remove_face"].click(); QTest.qWait(200); d = bench.dialog
cyl = face_idx(lambda f: f.geomType() == "CYLINDER" and abs(f.Center().x + 15) < 0.01)
w.sel_items = [(0, "face", i) for i in cyl]; d.btn_faces.click(); msg = wait_preview(d)
shot("03_remove_face_preview.png", d)
ok_btn(d)
check("면 지우기로 Ø6 구멍 메움(부피 되돌아옴)", v_hole < v_full - 500 and abs(vol() - v_full) < 1 and not w.built[0][1], f"{v_full:.1f} → 구멍 {v_hole:.1f} → 메움 {vol():.1f}")

# 6) 그루브: 기본 링 단면(반지름 5~7, 높이 0~2)을 Z=-2 로 → 밑면 링 홈
v0 = vol()
bench.buttons["groove"].click(); QTest.qWait(200); d = bench.dialog
d.widgets["z"][0].setText("-2"); msg = wait_preview(d); ok_btn(d)
check("그루브 링 홈", part["features"][-1]["type"] == "groove" and not w.built[0][1] and vol() < v0 - 100, msg)

# 7) 트리 오른쪽 단추 → 고치기: 포켓 깊이 5 → 8
v_edit0 = vol(); it = bench._item(0, fp["id"]); m = bench.menu_for(it)
texts = [a.text() for a in m.actions()]
check("오른쪽 단추 메뉴", all(t in texts for t in ("고치기…", "지우기", "여기까지 보기", "여기 뒤에 넣기", "위로 옮기기")), str(texts))
next(a for a in m.actions() if a.text() == "고치기…").trigger(); QTest.qWait(200); d = bench.dialog
check("고치기 창에 지금 값", d.feat is fp and d.widgets["depth"][0].text() == "5")
v0 = v_edit0; d.widgets["depth"][0].setText("8"); d.widgets["z"][0].setText("12"); wait_preview(d); ok_btn(d)
check("포켓 깊이 8 로 고침 → 다시 계산", fp["params"]["depth"] == 8.0 and not w.built[0][1] and vol() < v0 - 500, f"{v0:.0f}→{vol():.0f}")

# 8) 여기까지 보기 → 회색 · 끝 표시 → 그 뒤에 넣기 → 끝까지 보기
it = bench._item(0, fp["id"]); m = bench.menu_for(it)
next(a for a in m.actions() if a.text() == "여기까지 보기").trigger(); QTest.qWait(300)
v_rb = M.rebuild(part, upto=fp["id"], env=w.env)[0].val().Volume()
it = bench._item(0, fp["id"]); after = bench._item(0, ft["id"])
check("여기까지 보기 → 포켓까지만 보임", abs(vol() - v_rb) < 1e-6 and "◀ 여기까지 보기" in it.text(0) and after.text(0).startswith("· "), f"{vol():.0f} {it.text(0)}")
shot("04_rollback.png")
d = bench.insert_after(0, fp["id"], "pocket"); QTest.qWait(200)
d.widgets["w"][0].setText("6"); d.widgets["h"][0].setText("6"); d.widgets["x"][0].setText("-18"); d.widgets["y"][0].setText("-8")
d.widgets["z"][0].setText("17"); d.widgets["depth"][0].setText("3"); wait_preview(d); d.name.setText("끼워 넣은 포켓"); ok_btn(d)
ids = [g["id"] for g in part["features"]]; fn = next(g for g in part["features"] if g["name"] == "끼워 넣은 포켓")
check("되돌린 자리 바로 뒤에 넣기", ids.index(fn["id"]) == ids.index(fp["id"]) + 1 and part.get("rollback") == fn["id"])
bench.rollback(0, None); QTest.qWait(300)
check("끝까지 보기 → 전부 다시", not part.get("rollback") and abs(vol() - M.rebuild(part, env=w.env)[0].val().Volume()) < 1e-6 and not w.built[0][1])

# 9) 끌어 놓기: 나사산 구멍을 포켓 위로
tree = w.tree; src = bench._item(0, ft["id"]); dst = bench._item(0, fp["id"])
tree.setCurrentItem(src); mime = tree.mimeData([src])
pos = tree.visualItemRect(dst).center(); pos.setY(pos.y() - 3)
from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent
for ev in (QDragEnterEvent(pos, Qt.MoveAction, mime, Qt.LeftButton, Qt.NoModifier), QDragMoveEvent(pos, Qt.MoveAction, mime, Qt.LeftButton, Qt.NoModifier),
           QDropEvent(QPointF(pos), Qt.MoveAction, mime, Qt.LeftButton, Qt.NoModifier)):  # 마우스로 끌어 들어와 → 움직여 → 놓기
    QApplication.sendEvent(tree.viewport(), ev); app.processEvents()
QTest.qWait(300)
ids = [g["id"] for g in part["features"]]
check("끌어 놓기로 나사산 구멍을 포켓 앞으로", ids.index(ft["id"]) == ids.index(fp["id"]) - 1 and not w.built[0][1]
      and bench._item(0, ft["id"]) is not None, str([g["name"] for g in part["features"]]))
shot("05_drag_reorder.png")

# 10) 스케치를 쓰는 작업은 스케치 앞으로 못 감 · 쓰이는 스케치는 못 지움
sk = M.new_feature(part, "sketch", plane="XY", sk={"pts": [[-5, -14], [5, -14], [5, -10], [-5, -10]], "lines": [[0, 1], [1, 2], [2, 3], [3, 0]],
                                                  "circles": [], "arcs": [], "cons": [], "fixed": [0, 1, 2, 3]})
w.rebuild_all()
bench.buttons["pocket"].click(); QTest.qWait(200); d = bench.dialog
d.widgets["profile"][0].setCurrentText("sketch"); d.widgets["sketch"][0].setCurrentIndex(d.widgets["sketch"][0].findData(sk["id"]))
d.widgets["through"][0].setChecked(True); msg = wait_preview(d); ok_btn(d); fs = part["features"][-1]
check("스케치 포켓(끝까지)", fs["type"] == "pocket" and fs["params"]["sketch"] == sk["id"] and not w.built[0][1], msg)
i_sk = [g["id"] for g in part["features"]].index(sk["id"])
check("스케치 앞으로 옮기기 거절", bench.move_to(0, fs["id"], i_sk) is False and "옮기지 못함" in w.statusBar().currentMessage(), w.statusBar().currentMessage())
check("쓰이는 스케치 지우기 거절", bench.delete(0, sk["id"]) is False and "지울 수 없습니다" in w.statusBar().currentMessage())

# 11) 끄기 · 되돌리기(Ctrl+Z)
v0 = vol(); n0 = len(part["features"])
bench.toggle(0, fs["id"]); QTest.qWait(200)
check("끄기 → 그 작업 빼고 만듦", fs["params"] and w.doc["parts"][0]["features"][-1].get("suppressed") and vol() > v0)
w.undo(); QTest.qWait(200)
check("되돌리기 → 다시 켜짐", not w.doc["parts"][0]["features"][-1].get("suppressed") and abs(vol() - v0) < 1e-6)
shot("06_final.png")

print(f"{sum(ok)}/{len(ok)}", "ALL PASS" if all(ok) else "FAIL", flush=True)
w.close()
sys.exit(0 if all(ok) else 1)
