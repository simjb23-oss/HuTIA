# 패턴 · 대칭 값 창 + 스케치 3D 요소 투영 + 영어 스케처 한글 0자 시험(주철민 2026-12-10) — 앱을 처음부터 띄워 단추로.
#   1) 구멍 하나 → [원형 패턴] 값 창(3D 에서 구멍 면 → 반복할 작업) 6개 → 2번 건너뛰기 → [대칭] YZ → 그림 한 장(네 칸)
#   2) [직선 패턴] 방향 = 3D 에서 고른 모서리, 간격 · 개수 · 반대 방향
#   3) 윗면 스케치에서 [3D 요소 투영] → 구멍 테두리(원) · 옆 면 모서리(선) → 상자 · 구멍을 바꾸면 투영선이 따라감
#   4) 영어 화면 스케처: 단추 · 글 · 풍선 · 목록 · 아래 줄 알림 모두 한글 0자
# 쓰기: python -X utf8 uitest_pd_pattern.py [그림 폴더]
import sys, os, re, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import (QApplication, QDialogButtonBox, QWidget, QLabel, QAbstractButton, QLineEdit, QListWidget, QComboBox)
from PySide6.QtTest import QTest
from PySide6.QtGui import QPainter, QPixmap, QColor, QFont
from PySide6.QtCore import Qt, QTimer, QRect
import hutia_app as H
import hutia_model as M
import hutia_partdesign_ui as PDU

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out", "pd_pattern")
os.makedirs(OUT, exist_ok=True)
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []
HANGUL = re.compile(r"[가-힣]")
def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)

def vol():
    return w.built[0][0].val().Volume()

def shot(name, dlg=None):
    path = os.path.join(OUT, name); w.save_window_shot(path)
    if dlg is not None:  # 떠 있는 값 창을 창 그림 위 제자리에 겹쳐 그린다
        pm = QPixmap(path); p = QPainter(pm)
        tl = dlg.mapToGlobal(dlg.rect().topLeft()) - w.mapToGlobal(w.rect().topLeft())
        p.drawPixmap(tl, dlg.grab()); p.end(); pm.save(path)
    return path

def wait_preview(d):
    QTest.qWait(PDU.PREVIEW_MS + 300); app.processEvents()
    return d.status.text()

def ok_btn(d):
    d.buttons.button(QDialogButtonBox.Ok).click(); QTest.qWait(400)

def faces(pred):
    return [i for i, f in enumerate(w.built[0][0].val().Faces()) if pred(f)]

def edges(pred):
    return [i for i, e in enumerate(w.built[0][0].val().Edges()) if pred(e)]

HOLE = math.pi * 4 ** 2 * 10   # Ø8 × 두께 10 구멍 하나 부피

w = H.Hutia(); w.resize(1440, 900); w.show(); w.testing = True; QTest.qWait(400)
bench = PDU.attach(w)
w.tabs.setCurrentIndex(w.wb_keys.index("wb_part")); QTest.qWait(100)
page = w.tabs.widget(w.wb_keys.index("wb_part"))
check("앱의 직선 패턴 · 원형 패턴 · 대칭 단추가 값 창으로", all(k in bench.buttons and bench.buttons[k].parent() is page for k in ("lpattern", "cpattern", "mirror")),
      str([bench.buttons[k].text() for k in ("lpattern", "cpattern", "mirror") if k in bench.buttons]))

# ───── 1) 구멍 하나 → 원형 패턴 6 → 하나 건너뛰기 → 대칭 ─────
w.file_new(); w.add_feature("pad", profile="rect", w=160.0, h=80.0, depth=10.0); QTest.qWait(200)
v_box = vol()
w.add_feature("hole", d=8.0, x=-15.0, y=0.0); QTest.qWait(200)
v1 = vol(); check("구멍 하나 Ø8 (-15, 0)", abs(v_box - v1 - HOLE) < 1, f"{v_box - v1:.1f}")
w.view_iso(); QTest.qWait(200); p1 = shot("01_hole.png")
hole_id = w.doc["parts"][0]["features"][-1]["id"]

bench.buttons["cpattern"].click(); QTest.qWait(300); d = bench.dialog
check("원형 패턴 값 창이 열림(모달 아님) · 반복할 작업 기본 = 구멍", d is not None and not d.isModal() and d.widgets["feature"][0].currentData() == hole_id,
      d.windowTitle() if d else "")
d.widgets["feature"][0].setCurrentIndex(0)   # 일부러 다른 것 → 3D 에서 구멍 면을 눌러 다시 고름
cyl = faces(lambda f: f.geomType() == "CYLINDER")
w.sel_items = [(0, "face", cyl[0])]; got = d.use_face_feature()
check("3D 에서 구멍 안쪽 면 → [3D 에서 고른 면의 작업] = 구멍", got == hole_id, str(got))
d.widgets["n"][0].setText("6"); d.widgets["cx"][0].setText("-40"); d.widgets["cy"][0].setText("0")
msg = wait_preview(d)
check("6개 미리 보기(사본 5개만큼 부피 줄어듦)", d.result is not None and abs(v1 - d.result.val().Volume() - 5 * HOLE) < 1 and "6/6" in msg, msg)
p2 = shot("02_cpattern6.png", d)
d.widgets["skip"][0].setText("2"); msg = wait_preview(d)
check("2번 건너뛰기 → 낱개 5/6 · 구멍 하나 덜 뚫림", d.result is not None and abs(v1 - d.result.val().Volume() - 4 * HOLE) < 1 and "5/6" in msg and "2" in msg, msg)
p3 = shot("03_skip2.png", d)
ok_btn(d)
cp = w.doc["parts"][0]["features"][-1]
check("확인 → 트리에 원형 패턴(건너뜀 [2] 저장)", cp["type"] == "cpattern" and cp["params"].get("skip") == [2] and cp["params"]["feature"] == hole_id, str(cp["params"]))
v2 = vol(); check("만든 뒤 부피 = 구멍 5개", abs(v_box - v2 - 5 * HOLE) < 1, f"{(v_box - v2) / HOLE:.2f} 개")
d = bench.edit(0, cp["id"]); QTest.qWait(300)
check("다시 열면 건너뛸 번호 「2」", d.widgets["skip"][0].text() == "2", d.widgets["skip"][0].text()); d.reject(); QTest.qWait(200)

bench.buttons["mirror"].click(); QTest.qWait(300); d = bench.dialog
d.widgets["feature"][0].setCurrentIndex(d.widgets["feature"][0].findData(cp["id"])); d.widgets["plane"][0].setCurrentText("YZ")
msg = wait_preview(d)
check("대칭(YZ) 미리 보기 — 건너뛴 자리까지 그대로 반대쪽에 구멍 5개", d.result is not None and abs(v2 - d.result.val().Volume() - 5 * HOLE) < 1, msg)
ok_btn(d)
w.view_iso(); QTest.qWait(200); p4 = shot("04_mirror.png")
v3 = vol(); check("대칭 뒤 구멍 10개", abs(v_box - v3 - 10 * HOLE) < 1, f"{(v_box - v3) / HOLE:.2f}")
cz = [w.built[0][0].val().Faces()[i].Center() for i in faces(lambda f: f.geomType() == "CYLINDER")]
check("반대쪽 고리 중심 (+40, 0) — 오른쪽 구멍 5개", sum(1 for c in cz if c.x > 0 and abs(math.hypot(c.x - 40, c.y) - 25) < 1e-3) == 5, str(len(cz)))

# 그림 한 장(네 칸)
pms = [QPixmap(p) for p in (p1, p2, p3, p4)]
W, Hh = pms[0].width() // 2, pms[0].height() // 2
board = QPixmap(W * 2, Hh * 2 + 0); board.fill(QColor("white")); g = QPainter(board)
cap = ["① 구멍 하나 Ø8", "② 원형 패턴 6개(값 창 · 미리 보기)", "③ 2번 건너뛰기 → 5/6", "④ 대칭(YZ) → 구멍 10개"]
f = QFont("Malgun Gothic", 16, QFont.Bold); g.setFont(f)
for k, pm in enumerate(pms):
    x, y = (k % 2) * W, (k // 2) * Hh
    g.drawPixmap(QRect(x, y, W, Hh), pm)
    g.fillRect(QRect(x + 8, y + Hh - 44, 470, 36), QColor(0, 0, 0, 170)); g.setPen(QColor("#ffd27f")); g.drawText(x + 18, y + Hh - 18, cap[k])
g.end(); board.save(os.path.join(OUT, "pattern_flow.png"))

# ───── 2) 직선 패턴: 방향 = 3D 모서리 ─────
bench.buttons["lpattern"].click(); QTest.qWait(300); d = bench.dialog
d.widgets["feature"][0].setCurrentIndex(d.widgets["feature"][0].findData(hole_id))
ye = edges(lambda e: e.geomType() == "LINE" and abs(abs(e.tangentAt(0.5).y) - 1) < 1e-6 and abs(e.Center().x - 80) < 1e-6 and abs(e.Center().z - 10) < 1e-6)
w.sel_items = [(0, "edge", ye[0])]; d.btn_dir_edge.click()
d.widgets["n"][0].setText("3"); d.widgets["step"][0].setText("12")
msg = wait_preview(d)
check("방향 모서리를 고르면 방향 칸 = edge · 3개(사본 2)", d.widgets["dir"][0].currentText() == "edge" and d.result is not None and abs(v3 - d.result.val().Volume() - 2 * HOLE) < 1, msg + " dir=" + d.widgets["dir"][0].currentText())
ys1 = sorted(round(w.built[0][0].val().Faces()[i].Center().y, 3) for i in faces(lambda f: f.geomType() == "CYLINDER" and abs(f.Center().x + 15) < 1e-6))
d.widgets["reverse"][0].setChecked(True); msg = wait_preview(d)
ys2 = sorted(round(d.result.val().Faces()[i].Center().y, 3) for i, f in enumerate(d.result.val().Faces()) if f.geomType() == "CYLINDER" and abs(f.Center().x + 15) < 1e-6)
check("[반대 방향] → 사본이 반대쪽(±12 · ±24)", sorted(abs(y) for y in ys2) == [0.0, 12.0, 24.0], str(ys2))
d.widgets["skip"][0].setText("1"); msg = wait_preview(d)
check("1번(원본) 건너뛰기는 막힘(빨강 · 확인 꺼짐)", d.error and "원본" in msg and not d.buttons.button(QDialogButtonBox.Ok).isEnabled(), msg)
d.widgets["skip"][0].setText("3"); msg = wait_preview(d)
check("3번 건너뛰기 → 2/3", d.result is not None and "2/3" in msg, msg)
ok_btn(d)

# ───── 3) 윗면 스케치에서 3D 요소 투영 → 모양 바꾸면 따라감 ─────
res = {}
top = faces(lambda f: f.geomType() == "PLANE" and f.normalAt(f.Center()).z > 0.99)
def proj_flow():
    e = w._sketch_editor; cv = e.canvas; QTest.qWait(300)
    res["enabled"] = e.proj_btn.isEnabled()
    e.proj_btn.click(); QTest.qWait(80)
    cv.fit(); QTest.qWait(80)
    # 구멍 테두리(-15, 0) 원 · 옆 면(x=+80) 모서리
    p = cv.to_s(-15 + 4, 0).toPoint(); QTest.mouseClick(cv, Qt.LeftButton, Qt.NoModifier, p); QTest.qWait(120)
    p = cv.to_s(80, 10).toPoint(); QTest.mouseClick(cv, Qt.LeftButton, Qt.NoModifier, p); QTest.qWait(120)
    QTest.mouseClick(cv, Qt.LeftButton, Qt.NoModifier, p); QTest.qWait(120)   # 같은 모서리 또 → 「이미」
    res["again"] = e.msg.text()
    res["proj"] = [(r["kind"], [tuple(round(v, 4) for v in e.sk.pts[i]) for i in r["pts"]]) for r in e.proj]
    res["fixed"] = all(i in e.sk.fixed for r in e.proj for i in r["pts"])
    e.grab().save(os.path.join(OUT, "05_project_edit.png"))
    e.proj_btn.click(); QTest.qWait(60)
    e.exit_btn.click()
QTimer.singleShot(300, proj_flow)
w._start_sketch({"face": M.face_ref(w.built[0][0], top[0])}); QTest.qWait(300)
check("투영 단추 켜짐(앞에 입체)", res.get("enabled"))
pr = res.get("proj", [])
check("구멍 테두리 → 원(중심 -15,0) · 옆 면 모서리 → 선(x = 80)", len(pr) == 2 and pr[0][0] == "circle" and pr[0][1][0] == (-15.0, 0.0)
      and pr[1][0] == "line" and all(abs(q[0] - 80) < 1e-6 for q in pr[1][1]), str(pr))
check("투영 점은 고정 · 같은 모서리 두 번은 「이미」", res.get("fixed") and "이미" in res.get("again", ""), res.get("again", ""))
part = w.doc["parts"][0]
skf = next(g for g in part["features"] if g["type"] == "sketch")
check("스케치에 proj 기록 2개 저장", len(skf["params"]["sk"].get("proj", [])) == 2)
pad = part["features"][0]; hole = next(g for g in part["features"] if g["id"] == hole_id)
w.push_undo(); pad["params"]["w"] = 200.0; hole["params"]["x"] = -10.0; w.rebuild_all(); QTest.qWait(300)
sk = skf["params"]["sk"]; r0, r1 = sk["proj"]
c0 = sk["pts"][r0["pts"][0]]; l0 = [sk["pts"][i] for i in r1["pts"]]
errs = w.built[0][1]
check("상자 200 · 구멍 x=-10 으로 바꾸면 투영선이 따라감(원 중심 -10 · 선 x = 100)", abs(c0[0] + 10) < 1e-6 and all(abs(q[0] - 100) < 1e-6 for q in l0) and skf["id"] not in errs,
      f"{c0} {l0} {errs.get(skf['id'])}")
w.undo(); QTest.qWait(300)

# ───── 4) 영어 화면 스케처: 한글 0자 ─────
w.set_lang("en"); QTest.qWait(200)
said = []
def all_text(e):
    out = [e.windowTitle()]
    for x in e.findChildren(QWidget):
        if x.toolTip():
            out.append(x.toolTip())
        if isinstance(x, (QLabel, QAbstractButton)) and x.text():
            out.append(x.text())
        if isinstance(x, QLineEdit):
            out += [x.text(), x.placeholderText()]
        if isinstance(x, QListWidget):
            out += [x.item(k).text() for k in range(x.count())]
        if isinstance(x, QComboBox):
            out += [x.itemText(k) for k in range(x.count())]
    return [t for t in out if t]

def en_flow():
    e = w._sketch_editor; cv = e.canvas; QTest.qWait(300)
    orig = e.msg.setText
    def rec(t):
        said.append(t); orig(t)
    e.msg.setText = rec
    said.append(e.msg.text())
    for key in ("select", "line", "rect", "circle", "arc", "spline", "trim", "extend"):
        [b for b in e.tool_btns.buttons() if b.property("tool") == key][0].click(); QTest.qWait(30)
    [b for b in e.tool_btns.buttons() if b.property("tool") == "rect"][0].click()
    for x, y in ((0, 0), (40, 30)):
        p = cv.to_s(x, y).toPoint(); QTest.mouseClick(cv, Qt.LeftButton, Qt.NoModifier, p); QTest.qWait(80)
    [b for b in e.tool_btns.buttons() if b.property("tool") == "select"][0].click()
    e.select(None)
    for t in ("⊡", "⊙", "∥", "⌒", "⋯", "⇹", "⚓", "⧉", "⇋", "⋮⋮", "✲"):   # 아무것도 안 고르고 누르면 나오는 알림
        b = next((b for b in e.findChildren(type(e.exit_btn)) if b.text().startswith(t)), None)
        if b is not None:
            b.click(); QTest.qWait(30)
    e.toggle_constraint(); e.delete_constraint(); e.undo()
    e.proj_btn.click(); QTest.qWait(60)
    p = cv.to_s(-15 + 4, 0).toPoint(); QTest.mouseClick(cv, Qt.LeftButton, Qt.NoModifier, p); QTest.qWait(120)
    p = cv.to_s(-200, -200).toPoint(); QTest.mouseClick(cv, Qt.LeftButton, Qt.NoModifier, p); QTest.qWait(60)
    e.proj_btn.click(); QTest.qWait(60)
    if e.sk.cons:
        e.start_inline(next((i for i, c in enumerate(e.sk.cons) if c[0] in ("radius", "length")), 0)) if any(c[0] in ("radius", "length") for c in e.sk.cons) else None
        e._close_inline()
    res["en_all"] = all_text(e)
    res["en_said"] = list(said)
    e.grab().save(os.path.join(OUT, "06_en_sketcher.png"))
    e.reject()
QTimer.singleShot(300, en_flow)
w._start_sketch({"face": M.face_ref(w.built[0][0], top[0])}); QTest.qWait(300)
w.set_lang("ko")
han = [t for t in res.get("en_all", ["?한"]) if HANGUL.search(t)]
check("영어 화면 스케처 전체 창(제목 · 단추 · 글 · 풍선 · 목록 · 입력 칸)에 한글 0자", not han and res.get("en_all"), str(han[:8]))
hs = [t for t in res.get("en_said", ["?한"]) if HANGUL.search(t)]
check(f"영어 화면 아래 줄 알림 {len(res.get('en_said', []))}개에 한글 0자", not hs and len(res.get("en_said", [])) > 15, str(hs[:8]))

print(f"{sum(ok)}/{len(ok)}", "ALL PASS" if all(ok) else "FAIL", flush=True)
w.close()
sys.exit(0 if all(ok) else 1)
