# 멀티바디 · 퍼블리케이션 화면 시험(주철민 2026-12-10) — 앱 창에서 [바디] · [불리언] · [공개] 단추, 트리 표시 · 오른쪽 단추.
# 쓰기: python -X utf8 uitest_multibody.py [그림 폴더]
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QDialogButtonBox
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
import hutia_app as H
import hutia_model as M
import hutia_multibody as MB
import hutia_partdesign_ui as PDU

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out", "multibody")
os.makedirs(OUT, exist_ok=True)
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)


def vol():
    return w.built[0][0].val().Volume()


def tree_texts():
    out = []; stack = [w.tree.topLevelItem(i) for i in range(w.tree.topLevelItemCount())]
    while stack:
        it = stack.pop(0); out.append(it.text(0)); stack += [it.child(i) for i in range(it.childCount())]
    return out


def shot(name, dlg=None):
    from PySide6.QtGui import QPixmap, QPainter
    path = os.path.join(OUT, name); w.save_window_shot(path)
    if dlg is not None:
        pm = QPixmap(path); p = QPainter(pm)
        tl = dlg.mapToGlobal(dlg.rect().topLeft()) - w.mapToGlobal(w.rect().topLeft())
        p.drawPixmap(tl, dlg.grab()); p.end(); pm.save(path)
    return path


w = H.Hutia(); w.resize(1440, 900); w.show(); w.testing = True; QTest.qWait(300)
bench = PDU.attach(w); ui = bench.mb_ui
w.tabs.setCurrentIndex(w.wb_keys.index("wb_part")); QTest.qWait(100)
page = w.tabs.widget(w.wb_keys.index("wb_part"))
check("단추 3개(바디 · 불리언 · 공개)", set(ui.buttons) == {"mb_body", "mb_bool", "mb_pub"} and all(b.parent() is page for b in ui.buttons.values()))
check("작업대 단추 9개 그대로", len(bench.buttons) == 9)

w.file_new(); w.add_feature("pad", profile="rect"); QTest.qWait(200)   # 50 × 30 × 20
part = w.doc["parts"][0]
v0 = vol(); check("상자 50×30×20", abs(v0 - 30000) < 1, f"{v0:.1f}")
ui.buttons["mb_body"].click(); QTest.qWait(200)
bf = part["features"][-1]
check("[바디] → 바디.1 · 작업 중", bf["type"] == "body" and part.get("work_body") == bf["id"])
cyl = M.new_feature(part, "pad", profile="circle", d=10.0, x=0.0, y=0.0, z=-5.0, depth=30.0); w.rebuild_all(); QTest.qWait(200)
check("새 작업이 바디.1 안", cyl.get("body") == bf["id"])
check("합치기 전: 두 바디가 같이 보임", len(w.built[0][0].val().Solids()) == 2)
tt = tree_texts()
check("트리에 ⟨바디.1⟩ · 작업 중 표시", any("⟨바디.1⟩" in t for t in tt) and any("✎ 작업 중" in t for t in tt), " | ".join(tt[-4:]))
shot("01_two_bodies.png")

ui.buttons["mb_bool"].click(); QTest.qWait(200); d = ui.dialog
check("불리언 창: 넣을 바디 = 바디.1", d.src.currentData() == bf["id"] and d.dst.currentData() == "")
d.op.setCurrentIndex(d.op.findData("cut")); shot("02_bool_dialog.png", d)
d.findChild(QDialogButtonBox).button(QDialogButtonBox.Ok).click(); QTest.qWait(300)
ref = 30000 - math.pi * 25 * 20
check("바디 빼기 → 구멍", not w.built[0][1] and abs(vol() - ref) < 0.5, f"{vol():.1f}")
check("빼기 뒤 파트 바디로", not part.get("work_body"))
w.undo(); QTest.qWait(300)
check("되돌리기 → 바디 둘", len(w.doc["parts"][0]["features"]) == 3 and len(w.built[0][0].val().Solids()) == 2)
w.redo(); QTest.qWait(300); part = w.doc["parts"][0]
check("다시 하기 → 구멍", abs(vol() - ref) < 0.5)

# 트리 오른쪽 단추: 작업 중인 바디로
it = bench._item(0, bf["id"])
m = bench.menu_for(it); acts = [a.text() for a in m.actions()]
check("다 쓴 바디에는 「작업 중인 바디로」 없음", "작업 중인 바디로" not in acts, str(acts[-3:]))
ui.buttons["mb_body"].click(); QTest.qWait(200); part = w.doc["parts"][0]; b2 = part["features"][-1]
ui.set_work(0, ""); it = bench._item(0, b2["id"])
acts = [a.text() for a in bench.menu_for(it).actions()]
check("새 바디에 「작업 중인 바디로」", "작업 중인 바디로" in acts)
next(a for a in bench.menu_for(it).actions() if a.text() == "작업 중인 바디로").trigger(); QTest.qWait(100)
check("오른쪽 단추로 작업 바디 바꿈", w.doc["parts"][0].get("work_body") == b2["id"])

# 공개: 윗면을 고르고 이름 붙이기
part = w.doc["parts"][0]
top = [i for i, f in enumerate(w.built[0][0].val().Faces()) if f.geomType() == "PLANE" and f.normalAt(f.Center()).z > 0.99]
w.sel_items = [(0, "face", top[0])]
ui.buttons["mb_pub"].click(); QTest.qWait(200); d = ui.dialog
d.name.setText("윗면"); d.accept(); QTest.qWait(100)
check("[공개] → 윗면", [q["name"] for q in w.doc["parts"][0].get("pubs", [])] == ["윗면"] and d.list.count() == 1, d.status.text())
cy = [i for i, f in enumerate(w.built[0][0].val().Faces()) if f.geomType() == "CYLINDER"]
w.sel_items = [(0, "face", cy[0])]; d.reject()
ui.buttons["mb_pub"].click(); QTest.qWait(200); d = ui.dialog
check("원통면 고르면 종류 = 축", d.kind.currentData() == "axis")
d.name.setText("구 멍"); d.accept()
check("빈칸 든 이름은 거절", "넣을 수 없습니다" in d.status.text(), d.status.text())
d.name.setText("구멍축"); d.accept(); QTest.qWait(100)
shot("03_publish.png", d); d.reject()
# 다른 부품이 이름으로 씀
p2 = M.new_part("뚜껑"); w.doc["parts"].append(p2)
M.new_feature(p2, "pad", profile="circle", d="@부품.1/구멍축.d", z="@부품.1/윗면.cz", depth=3.0)
w.rebuild_all(); QTest.qWait(300)
bb = w.built[1][0].val().BoundingBox() if w.built[1][0] is not None else None
check("다른 부품이 공개 이름으로(지름 10 · 높이 20)", bb is not None and abs(bb.xlen - 10) < 1e-6 and abs(bb.zmin - 20) < 1e-6,
      f"{w.built[1][1]}")
w.cur_part = 0; ui.buttons["mb_pub"].click(); QTest.qWait(200); d = ui.dialog
check("공개 목록에 쓰는 곳", any("뚜껑/" in d.list.item(i).text() for i in range(d.list.count())))
d.list.setCurrentRow(0); d.remove()
check("쓰이는 이름은 못 지움", "쓰고 있어" in d.status.text(), d.status.text())
d.reject()
shot("04_used.png")

n = sum(ok); print(f"\n{n}/{len(ok)} 통과")
app.quit()
