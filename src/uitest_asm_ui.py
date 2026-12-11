# 조립 작업대 화면 시험(김호철 2026-12-10) — 앱을 띄워 패널 단추를 누르고, 3D 화면에서 면을 눌러 구속 · 나침반 끌기 · 간섭 빨강 · BOM 창
#   + 조립 안 새 부품(부품 설계 탭 스케치 → 돌아오기 · 따라오기) · 분해도 펼침/접음 순서 · 끌어 놓기(STEP · 라이브러리)
#   + 세 축 돌림(나침반 고리 · orient) · 아무 축 원형 패턴 · 대칭 뒤집기(-L · -R) · 움직여 보기(간섭 각도).
#   + 비스듬한 면 참조(돌면 따라 돎) · 부품 패턴(구멍 따라 · 원형 · 직선 · 대칭, BOM 수량) · 조립 단면(색 · 겹침 빨강 · 화살표 끌기).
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
    """놓인 부품의 정확한 상자 — 보통 BoundingBox 는 삼각망 · 이음매 허용값만큼 넉넉해(원통 STEP 에서 +0.003) 가운데가 어긋나 보인다."""
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    from cadquery.occ_impl.geom import BoundBox
    b = Bnd_Box(); BRepBndLib.AddOptimal_s(M.placed(w.doc["parts"][pi], w.built[pi][0]).val().wrapped, b, False, False)
    return BoundBox(b)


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
check("나침반: 고른 부품에 X · Y · Z 화살표", P.compass_on and len(P.compass_actors) == 6 and P.compass_part == 1)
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
import cadquery as cq
stp0 = os.path.join(tmp, "받침.step"); cq.exporters.export(cq.Workplane().box(10, 10, 4), stp0); P.insert_step(stp0); QTest.qWait(200)
check("STEP 부품 넣기", len(w.doc["parts"]) == n0 + 2)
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
# 12 조립 안 새 부품: [새 부품] → 바닥판 윗면 누름 → 「부품 설계」 탭 · 기준면 스케치(바탕에 바닥판 선) → 돌출 → [조립으로 돌아가기]
import hutia_sketch_ui as SU
from PySide6.QtWidgets import QDialog
seen = {}


def draw_rect(ed):
    """exec 대신: 스케치 화면을 띄우고 마우스로 사각형(-10,-10)~(10,10)을 그리고 확인."""
    seen["tab"] = w.wb_keys[w.tabs.currentIndex()]; seen["bg"] = len(getattr(ed, "background", None) or getattr(ed.canvas, "background", None) or [])
    ed.resize(900, 600); ed.show(); QTest.qWaitForWindowExposed(ed); cv = ed.canvas; cv.fit()

    def ck(x, y):
        p = cv.to_s(x, y).toPoint(); QTest.mouseMove(cv, p); QTest.mouseClick(cv, Qt.LeftButton, Qt.NoModifier, p)
    ed.set_tool("rect"); ck(-10, -10); ck(10, 10); ed.set_tool("select")
    ed.grab().save(os.path.join(OUT, "asm_ctx_sketch.png"))
    return QDialog.Accepted


SU.SketchEditor.exec = draw_rect
bg_n = []; bg_wrap = w._sketch_background
w._sketch_background = lambda pi, fid: (lambda r: (bg_n.append(len(r[0])), r)[1])(bg_wrap(pi, fid))
w.file_new(); w.doc["parts"] = [part("바닥판", 60.0, 60.0, 10.0)]; w.doc["mates"] = []; w.rebuild_all(reset=True)
w.tabs.setCurrentIndex(w.wb_keys.index("wb_asm")); QTest.qWait(150)
click("ins_new"); wait_face = P.ctx_wait
hit = click_face(0, top(0)); QTest.qWait(600)
ni = len(w.doc["parts"]) - 1; NP = w.doc["parts"][ni]
check("새 부품 → 옆 부품 면 누름 → 부품 설계 탭에서 그 면 기준면에 스케치", wait_face and hit and ni == 1 and seen.get("tab") == "wb_part" and NP.get("ctx")
      and NP["features"][0]["type"] == "datum" and any(f["type"] == "sketch" for f in NP["features"]), f"기다림 {wait_face} · 누름 {hit} · 탭 {seen.get('tab')} · 피처 {[f['type'] for f in NP['features']]}")
check("스케치 바탕에 바닥판 윗면 선이 깔림", bg_n and bg_n[-1] >= 4 * 12, f"바탕 선 {bg_n}")
w.add_from_sketch("pad"); QTest.qWait(300)
w.save_window_shot(os.path.join(OUT, "asm_ctx_part.png"))
back = P._back_bar.findChild(QPushButton, "ctx_back") if P._back_bar is not None else None
QTest.mouseClick(back, Qt.LeftButton) if back is not None else None; QTest.qWait(400)
bn = bbox(ni) if w.built[ni][0] is not None else None
check("돌출 → [조립으로 돌아가기]: 조립 탭 · 새 부품이 바닥판 윗면(z 10)에서 시작 · 간섭 잼",
      back is not None and w.wb_keys[w.tabs.currentIndex()] == "wb_asm" and bn is not None and abs(bn.zmin - 10) < 1e-6 and P.ctx_part is None and "조립 안 설계 끝" in P.hint.text(),
      f"탭 {w.wb_keys[w.tabs.currentIndex()]} · z {bn.zmin if bn else None} · {P.hint.text()[:60]}")
w.doc["parts"][0]["placement"]["z"] = 5.0; w.rebuild_all(); QTest.qWait(200)
check("바닥판을 +5 올리면 새 부품도 따라 올라감(z 15)", abs(bbox(ni).zmin - 15) < 1e-6, f"z {bbox(ni).zmin:.3f}")
w._sketch_background = bg_wrap
# 13 분해도: 바닥판(고정) · 블록 · 뚜껑을 쌓고 [분해도] → 빼는 순서대로 펼침 → 다시 누르면 거꾸로 접음
w.file_new(); w.doc["parts"] = [part("바닥판", 60.0, 60.0, 10.0), part("블록", 20.0, 20.0, 10.0, z=10.0), part("뚜껑", 10.0, 10.0, 3.0, z=20.0)]
w.doc["mates"] = []; import hutia_assembly as A_; A_.add(w.doc, "fix", None, "바닥판"); w.rebuild_all(reset=True); QTest.qWait(150)


def wait_anim(limit=15.0):
    t = time.time()
    while P._timer.isActive() and time.time() - t < limit:
        QTest.qWait(30)


def pos_of(pi):
    return next(a.GetPosition() for a, info in w.pick_index.items() if info[0] == pi and info[1] == "face")


click("explode"); mid = None
t = time.time()
while P._timer.isActive() and time.time() - t < 15:
    QTest.qWait(30)
    if mid is None and P.exp_T > 0.25 and P.exp_T < 0.45:
        mid = True; w.save_window_shot(os.path.join(OUT, "asm_explode_mid.png"))
wait_anim(); order = list(P.exp_order); log1 = list(P.anim_log)
moved = {n: pos_of(i) for i, n in enumerate(["바닥판", "블록", "뚜껑"])}


def in_order(log, seq):
    """뒤 부품이 움직이기 시작할 때 앞 부품은 이미 다 움직였는지(펼침: 1, 접음은 seq 를 거꾸로 주고 0 으로 봄)."""
    for k in range(1, len(seq)):
        for _, fr in log:
            if 0 < fr[seq[k]] < 1 and not (fr[seq[k - 1]] in (0.0, 1.0)):
                return False
    return True


import hutia_asm_ext as X_
want = [r["part"] for r in X_.disassembly(w.doc, w.built)["order"]]
ok_seq = len(order) == 2 and order == want
check("분해도 펼침: 빼는 순서(disassembly)대로 한 부품씩 움직임 · 바닥판(고정) 제자리",
      P.exp_on and ok_seq and len(log1) > 5 and in_order(log1, order) and moved["바닥판"] == (0.0, 0.0, 0.0)
      and all(abs(moved[n][k] - P.exp_offs[n][k]) < 1e-6 for n in order for k in range(3)),
      f"순서 {order} · 그림 {len(log1)}장 · 벌림 {[(n, tuple(round(v, 1) for v in P.exp_offs[n])) for n in order]}")
w.save_window_shot(os.path.join(OUT, "asm_explode.png"))
bb_b, bb_t = bbox(1), bbox(2)
over = (bb_t.zmin + P.exp_offs["뚜껑"][2]) - (bb_b.zmax + P.exp_offs["블록"][2])
check("펼친 그림에서 뚜껑 · 블록이 서로 떨어짐(벌림 틈 이상)", over >= P.egap.value() - 1e-6, f"틈 {over:.2f} mm")
w.refresh_view(); QTest.qWait(50)
check("다시 그려도 펼친 자리 유지", all(abs(pos_of(1)[k] - P.exp_offs["블록"][k]) < 1e-6 for k in range(3)))
click("explode"); wait_anim(); log2 = list(P.anim_log)
check("다시 누르면 거꾸로 한 부품씩 접혀 제자리", not P.exp_on and P.exp_T == 0 and in_order([(t_, {n: 1 - u for n, u in fr.items()}) for t_, fr in log2], order[::-1])
      and all(pos_of(i) == (0.0, 0.0, 0.0) for i in range(3)), f"그림 {len(log2)}장")
# 14 끌어 놓기: 탐색기 STEP → 바닥판 윗면 위 · 빈 곳, 부품 라이브러리 틀
from PySide6.QtCore import QMimeData, QUrl, QPointF, QPoint
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QApplication as QA
import cadquery as cq
stp = os.path.join(tmp, "볼트머리.step"); cq.exporters.export(cq.Workplane().box(12, 12, 6), stp)
w.file_new(); w.doc["parts"] = [part("바닥판", 60.0, 60.0, 10.0)]; w.doc["mates"] = []; w.rebuild_all(reset=True); w.view_top(); QTest.qWait(150)


def qt_at(world):
    w.ren.SetWorldPoint(*world, 1.0); w.ren.WorldToDisplay(); x, y, _ = w.ren.GetDisplayPoint(); s = w.vtkw.devicePixelRatioF()
    return QPointF(x / s, w.vtkw.height() - 1 - y / s)


def drop(md, at):
    e1 = QDragEnterEvent(at.toPoint(), Qt.CopyAction, md, Qt.LeftButton, Qt.NoModifier); QA.sendEvent(w.vtkw, e1)
    e2 = QDropEvent(at, Qt.CopyAction, md, Qt.LeftButton, Qt.NoModifier); QA.sendEvent(w.vtkw, e2); QTest.qWait(600)
    return e1.isAccepted(), e2.isAccepted()


c0 = bbox(0); tgt = (c0.center.x + 12, c0.center.y - 8, c0.zmax)
md = QMimeData(); md.setUrls([QUrl.fromLocalFile(stp)])
acc = drop(md, qt_at(tgt)); n1 = len(w.doc["parts"]) - 1; b = bbox(n1)
check("탐색기 STEP 을 바닥판 윗면에 끌어 놓음 → 그 자리 위에 얹힘", acc == (True, True) and n1 == 1 and abs(b.zmin - 10) < 0.05
      and abs(b.center.x - tgt[0]) < 1.5 and abs(b.center.y - tgt[1]) < 1.5, f"받음 {acc} · 가운데 ({b.center.x:.1f},{b.center.y:.1f}) 바닥 {b.zmin:.2f}")
w.view_top(); QTest.qWait(80)
far = (c0.xmax + 60, c0.ymax + 20, 0.0); acc2 = drop(md, qt_at(far)); n2 = len(w.doc["parts"]) - 1; b2 = bbox(n2)
check("빈 곳에 놓으면 바닥 높이(z 0)의 그 자리에 얹음", acc2 == (True, True) and n2 == 2 and abs(b2.center.x - far[0]) < 1.5 and abs(b2.center.y - far[1]) < 1.5
      and abs(b2.zmin) < 0.05, f"가운데 ({b2.center.x:.1f},{b2.center.y:.1f}) 바닥 {b2.zmin:.2f}")
w.view_iso(); QTest.qWait(80); far3 = (c0.xmin - 40, c0.ymax + 30, 0.0); acc4 = drop(md, qt_at(far3)); b4 = bbox(len(w.doc["parts"]) - 1)
check("비스듬히(3D) 본 화면에서도 빈 곳 그 자리 바닥에", acc4 == (True, True) and abs(b4.center.x - far3[0]) < 1.5 and abs(b4.center.y - far3[1]) < 1.5 and abs(b4.zmin) < 0.05,
      f"가운데 ({b4.center.x:.1f},{b4.center.y:.1f}) 바닥 {b4.zmin:.2f}")
md_bad = QMimeData(); md_bad.setUrls([QUrl.fromLocalFile(os.path.join(tmp, "메모.txt"))])
e_bad = QDragEnterEvent(QPoint(50, 50), Qt.CopyAction, md_bad, Qt.LeftButton, Qt.NoModifier); QA.sendEvent(w.vtkw, e_bad)
check("STEP · .hutia 가 아닌 파일은 안 받음", not e_bad.isAccepted())
lw = w.lib_panel.list_w if getattr(w, "lib_panel", None) is not None else None
if lw is not None:
    w.lib_panel.preview_async = False
    name = lw.item(0).text(); mdl = QMimeData(); mdl.setData(AU.LIB_MIME, name.encode("utf-8"))
    nb = len(w.doc["parts"]); w.view_top(); acc3 = drop(mdl, qt_at((c0.xmin - 80, c0.ymin - 40, 0.0)))
    check("부품 라이브러리 틀을 끌어 놓음 → 넣어짐(라이브러리 목록 끌기 켜짐)", lw.dragEnabled() and acc3 == (True, True) and len(w.doc["parts"]) > nb,
          f"틀 {name} · 부품 {nb}→{len(w.doc['parts'])} · {P.hint.text()[:50]}")
else:
    check("부품 라이브러리 있음", False)
w.view_iso(); QTest.qWait(100); w.save_window_shot(os.path.join(OUT, "asm_drop.png"))
import math
# 15 비스듬한 면 참조: 경사 블록(빗면 법선 (1,1,0)/√2)의 빗면 → [새 부품] → 스케치 · 돌출 → 빗면에서 시작, 경사 블록을 30° 돌리면 따라 돎
import numpy as np
w.file_new()
wedge = M.new_part("경사블록"); M.new_feature(wedge, "pad", profile="poly", pts=[[0.0, 0.0], [40.0, 0.0], [0.0, 40.0]], depth=20.0)
wedge["placement"].update(x=20.0, y=10.0)
w.doc["parts"] = [wedge]; w.doc["mates"] = []; w.rebuild_all(reset=True); w.tabs.setCurrentIndex(w.wb_keys.index("wb_asm")); QTest.qWait(100)
ks = face_idx(0, lambda n: n.x > 0.5 and n.y > 0.5)


def side(pi, nv, off):
    vs = [np.dot(nv, (v.X, v.Y, v.Z)) - off for v in M.placed(w.doc["parts"][pi], w.built[pi][0]).val().Vertices()]
    return min(vs), max(vs)


ni = P.new_in_context(0, ks); QTest.qWait(300)
dt_ = next(f for f in w.doc["parts"][ni]["features"] if f["type"] == "datum")
w.add_from_sketch("pad"); QTest.qWait(300)
w.view_iso(); QTest.qWait(80); w.save_window_shot(os.path.join(OUT, "asm_oblique.png"))
n1 = np.array([1.0, 1.0, 0.0]) / math.sqrt(2); off1 = float(np.dot(n1, (60.0, 10.0, 0.0)))
lo1, hi1 = side(ni, n1, off1) if w.built[ni][0] is not None else (None, None)
check("빗면(축에 안 선 면) 참조 기준면 → 새 부품이 빗면에서 바깥으로", "o" in dt_["params"] and lo1 is not None and abs(lo1) < 1e-4 and hi1 > 1,
      f"기준면 {dt_['params'].get('o')} · 빗면에서 {lo1 if lo1 is None else round(lo1, 5)} ~ {hi1 if hi1 is None else round(hi1, 2)}")
w.doc["parts"][0]["placement"]["rz"] = 30.0; w.rebuild_all(); QTest.qWait(200)
a30 = math.radians(30); Rz = np.array([[math.cos(a30), -math.sin(a30), 0], [math.sin(a30), math.cos(a30), 0], [0, 0, 1]])
n2 = Rz @ n1; off2 = float(np.dot(n2, Rz @ np.array([40.0, 0.0, 0.0]) + np.array([20.0, 10.0, 0.0])))
lo2, hi2 = side(ni, n2, off2)
check("경사 블록을 Z 둘레 30° 돌리면 새 부품도 빗면을 따라 돎", abs(lo2) < 1e-4 and hi2 > 1, f"빗면에서 {lo2:.5f} ~ {hi2:.2f}")
P.back_to_asm(); QTest.qWait(150)
# 16 부품 패턴 · 대칭: 구멍 따라 · 원형 · 직선 · 대칭 → BOM 수량
import hutia_assembly as A_, hutia_plm as PL
pl_stp = os.path.join(tmp, "판4구멍.step"); sc_stp = os.path.join(tmp, "나사.step")
cq.exporters.export(cq.Workplane().box(80, 80, 6).faces(">Z").workplane().pushPoints([(25, 25), (-25, 25), (-25, -25), (25, -25)]).hole(5), pl_stp)
cq.exporters.export(cq.Workplane().circle(2.5).extrude(12), sc_stp)


def stp_part(name, path, **pl):
    p = M.new_part(name); p["features"].append({"id": "f1", "type": "step", "name": "STEP 원본", "params": {"path": path}, "op": "union", "suppressed": False})
    p["placement"].update(pl); return p


w.file_new(); w.doc["parts"] = [stp_part("판", pl_stp), stp_part("나사", sc_stp, x=100.0)]; w.doc["mates"] = []; w.rebuild_all(reset=True); QTest.qWait(100)
cyl = lambda pi, pred: next(k for k, f in enumerate(w.built[pi][0].val().Faces()) if f.geomType() == "CYLINDER" and pred(f.Center()))
A_.add(w.doc, "fix", None, "판")
A_.add(w.doc, "coaxial", "판", "나사", base_ref=M.face_ref(w.built[0][0], cyl(0, lambda c: c.x > 0 and c.y > 0)), move_ref=M.face_ref(w.built[1][0], cyl(1, lambda c: True)))
w.rebuild_all(); QTest.qWait(100)
cen = lambda pi: (round(bbox(pi).center.x, 3), round(bbox(pi).center.y, 3))
w.sel_items = [(1, "face", 0)]; click("pat_holes"); QTest.qWait(300)
got = sorted(cen(i) for i, p in enumerate(w.doc["parts"]) if p["name"].startswith("나사"))
bq = lambda nm: next((r["qty"] for r in PL.bom(w.doc) if r["level"] == 1 and r["name"].split(",")[0] == nm), None)
check("구멍 따라: 나사가 네 구멍에 하나씩 · BOM 나사 수량 4", got == sorted([(25.0, 25.0), (-25.0, 25.0), (-25.0, -25.0), (25.0, -25.0)]) and bq("나사") == 4,
      f"자리 {got} · 수량 {bq('나사')}")
w.file_new(); w.doc["parts"] = [part("받침판", 100.0, 100.0, 5.0), part("핀", 6.0, 6.0, 10.0, x=30.0, z=20.0)]; w.doc["mates"] = []
w.rebuild_all(reset=True); QTest.qWait(100)
P.val.setValue(0.0); click("mate_dist"); P.picks = [(0, top(0))]; w.sel_items = [(1, "face", face_idx(1, lambda n: n.z < -0.999))]; P.on_pick(); QTest.qWait(300)
w.sel_items = [(1, "face", top(1))]; P.pn.setValue(6); P.pstep.setValue(0.0); click("pat_circ"); QTest.qWait(300)
pins = [i for i, p in enumerate(w.doc["parts"]) if p["name"].startswith("핀")]
angs = sorted(round(math.degrees(math.atan2(bbox(i).center.y, bbox(i).center.x)) % 360, 3) for i in pins)
rads = {round(math.hypot(bbox(i).center.x, bbox(i).center.y), 3) for i in pins}
check("원형 6개: 받침판 가운데 Z 축 둘레 60° 마다 · 반지름 같음", angs == [0.0, 60.0, 120.0, 180.0, 240.0, 300.0] and rads == {30.0} and bq("핀") == 6, f"각 {angs} · 반지름 {rads} · 수량 {bq('핀')}")
w.doc["parts"][1]["placement"]["x"] = 35.0; w.rebuild_all(); QTest.qWait(150)
rads = {round(math.hypot(bbox(i).center.x, bbox(i).center.y), 3) for i in pins}
check("원본 핀을 옮기면 사본이 따라옴(반지름 30 → 35)", rads == {35.0}, str(rads))
w.sel_items = [(1, "face", top(1))]; P.pn.setValue(3); P.pstep.setValue(15.0); P.pax.setCurrentText("Y"); click("pat_lin"); QTest.qWait(300)
ly = sorted(round(bbox(i).center.y, 3) for i, p in enumerate(w.doc["parts"]) if p.get("pattern", {}).get("kind") == "lin")
check("직선 3개: Y 로 15 · 30", ly == [15.0, 30.0], str(ly))
w.sel_items = [(1, "face", top(1))]; P.pax.setCurrentText("X"); click("pat_mirror"); QTest.qWait(300)
mx = [cen(i) for i, p in enumerate(w.doc["parts"]) if p.get("pattern", {}).get("kind") == "mirror"]
check("대칭: X 에 수직인 면(받침판 가운데)에 → x -35 · BOM 핀 수량 9", mx == [(-35.0, 0.0)] and bq("핀") == 9, f"{mx} · 수량 {bq('핀')}")
w.view_iso(); QTest.qWait(80); w.save_window_shot(os.path.join(OUT, "asm_pattern.png"))
click("bom"); QTest.qWait(300); dlg = P.bom_dlg
qcol = [t for _, t in AU.BomDialog.COLS].index("수량")
qq = [dlg.tbl.item(i, qcol).text() for i in range(dlg.tbl.rowCount()) if dlg.tbl.item(i, 3) and dlg.tbl.item(i, 3).text().startswith("핀")]
check("BOM 창에도 핀 수량 9", qq == ["9"], str(qq)); dlg.close()
# 17 조립 단면: Y 평면으로 자르면 부품마다 색 · 겹친 곳 빨강, 화살표를 끌어 옮김
w.file_new(); w.doc["parts"] = [part("바닥판", 60.0, 60.0, 10.0), part("블록", 20.0, 20.0, 10.0, z=5.0)]; w.doc["mates"] = []
w.rebuild_all(reset=True); w.view_iso(); QTest.qWait(150)
P.sax.setCurrentText("Y"); click("section"); QTest.qWait(300); si = P.sec_info
areas = {r["name"]: round(r["area"], 2) for r in si["parts"]}; cols = {r["color"] for r in si["parts"]}
clipped = all(act.GetMapper().GetClippingPlanes() is not None and act.GetMapper().GetClippingPlanes().GetNumberOfItems() == 1 for act in w.actors)
check("단면 Y: 두 부품 자른 면 · 색 다름 · 겹침 100 mm² 빨강 · 모든 부품 잘림",
      P.sec_on and areas == {"바닥판": 600.0, "블록": 200.0} and len(cols) == 2 and len(si["over"]) == 1 and abs(si["over"][0]["area"] - 100) < 1e-3 and clipped,
      f"넓이 {areas} · 겹침 {si['over']} · 잘림 {clipped}")
w.save_window_shot(os.path.join(OUT, "asm_section.png"))
P.snap.setValue(1.0); x0, y0 = P.sec_tip(); pressed = P.press_at(int(round(x0)), int(round(y0)))
tw = list(P.sec_tip_world())
for k in range(1, 6):
    xk, yk = P._disp((tw[0], tw[1] + 20 * k / 5, tw[2])); P.drag_to(int(round(xk)), int(round(yk))); QTest.qWait(20)
d = P._drag_end() if pressed else 0.0; QTest.qWait(300); si = P.sec_info
check("단면 화살표 끌기 → 평면 y 20 · 블록은 안 잘림 · 겹침 없음", pressed and abs(P.sec["o"][1] - 20) <= 1.0 and [r["name"] for r in si["parts"]] == ["바닥판"] and not si["over"],
      f"눌림 {pressed} · y {P.sec['o'][1]} · 잘린 {[r['name'] for r in si['parts']]}")
w.save_window_shot(os.path.join(OUT, "asm_section_moved.png"))
click("section"); QTest.qWait(100)
check("단면 끄면 자르기 풀림", not P.sec_on and all(act.GetMapper().GetClippingPlanes() is None or act.GetMapper().GetClippingPlanes().GetNumberOfItems() == 0 for act in w.actors) and not P.cap_actors)
import math
# 18 세 축 돌림: 나침반 회전 고리(Z · X)를 끌어 돌림 → 자리 rz · rx
w.file_new(); w.doc["parts"] = [part("바닥판", 60.0, 60.0, 10.0), part("블록", 30.0, 10.0, 10.0, x=80.0, z=20.0)]; w.doc["mates"] = []
w.rebuild_all(reset=True); w.view_iso(); QTest.qWait(150)
if not P.compass_on:
    click("compass")
w.sel_items = [(1, "face", top(1))]; P.on_pick(); QTest.qWait(100)
check("나침반 회전 고리 세 개(화살표 3 + 고리 3)", P.compass_on and sorted(v for v in P.compass_actors.values()) == ["X", "Y", "Z", "rX", "rY", "rZ"])


def ring_drag(key, deg, a0=45.0):
    x0, y0 = P.ring_point(key, a0); pr = P.press_at(int(round(x0)), int(round(y0)))
    for k in range(1, 7):
        xk, yk = P.ring_point(key, a0 + deg * k / 6); P.drag_to(int(round(xk)), int(round(yk))); QTest.qWait(15)
    return pr, (P._drag_end() if pr else 0.0)


P.asnap.setValue(15.0); c_before = P._center_len(1)[0]
pr, d = ring_drag("rZ", 88.0); QTest.qWait(200); pl = w.doc["parts"][1]["placement"]; c_after = P._center_len(1)[0]
check("Z 고리 끌기 → Z 둘레 90°(각 칸 15) · 가운데 그대로", pr and abs(d - 90) < 1e-9 and abs(pl["rz"] - 90) < 1e-6 and max(abs(a_ - b_) for a_, b_ in zip(c_before, c_after)) < 1e-6,
      f"눌림 {pr} · 각 {d} · 자리 {pl}")
pr, d = ring_drag("rX", 60.0); QTest.qWait(200); pl = w.doc["parts"][1]["placement"]
Rm = M.rot_matrix(pl); want = M.mat_mul(M.axis_matrix((1, 0, 0), 60), M.axis_matrix((0, 0, 1), 90))
check("X 고리 끌기 → X 둘레 60° 더함(자리에 rx · ry 생김, 행렬 = Rx60·Rz90)", pr and abs(d - 60) < 1e-9 and M.tilted(pl) and max(abs(Rm[i][j] - want[i][j]) for i in range(3) for j in range(3)) < 1e-9,
      f"각 {d} · 자리 { {k: round(v, 3) for k, v in pl.items()} }")
w.save_window_shot(os.path.join(OUT, "asm_rot3.png"))
p_props = w.doc["parts"][1]["placement"]
# 19 orient: 기운 블록 윗면을 바닥판 윗면에 일치 → 바로 섬
click("compass"); w.doc["parts"][1]["placement"] = {"x": 80.0, "y": 0.0, "z": 20.0, "rz": 0.0, "rx": 30.0}; w.rebuild_all(); QTest.qWait(150)
tilt_top = face_idx(1, lambda n: n.z > 0.8 and abs(n.z) < 0.99)
click("mate_coin"); h1 = click_face(0, top(0)); h2 = click_face(1, tilt_top); QTest.qWait(300)
mt = w.doc["mates"][-1] if w.doc["mates"] else {}; bb1 = bbox(1)
check("일치(orient): 30° 기운 블록 윗면을 바닥판 윗면에 → 돌려 맞춤 · 같은 평면", h1 and h2 and mt.get("orient") and mt.get("type") == "flush" and not M.tilted(w.doc["parts"][1]["placement"]) and abs(bb1.zmax - 10) < 1e-6,
      f"고름 {h1},{h2} · 구속 {mt.get('type')} · 자리 {w.doc['parts'][1]['placement']} · zmax {bb1.zmax:.4f}")
# 20 아무 축 원형 패턴: 누운 원통(X 축) 둘레로 4개 · 축 부품을 옮기면 따라옴 · 모서리 축
shaft = M.new_part("축대"); M.new_feature(shaft, "pad", profile="circle", d=10.0, depth=100.0); shaft["placement"].update(x=-50.0, z=40.0, ry=90.0)
w.file_new(); w.doc["parts"] = [shaft, part("날개", 10.0, 10.0, 6.0, x=0.0, y=-5.0, z=60.0)]; w.doc["mates"] = []
w.rebuild_all(reset=True); w.view_iso(); QTest.qWait(150)
cyl_i = next(k for k, f in enumerate(w.built[0][0].val().Faces()) if f.geomType() == "CYLINDER")
w.sel_items = [(0, "face", cyl_i)]; click("pat_pickaxis")
check("축 고르기: 원통 면 → 원형 축", P.pat_axis_ref is not None and "face" in P.pat_axis_ref and P.axbtn.isChecked(), P.axlbl.text())
w.sel_items = [(1, "face", top(1))]; P.pn.setValue(4); P.pstep.setValue(0.0); click("pat_circ"); QTest.qWait(300)
cps = [i for i, p in enumerate(w.doc["parts"]) if p.get("pattern", {}).get("kind") == "circ"]


def cen(i):
    c = bbox(i).center; return (c.x, c.y, c.z)


rad = [math.hypot(cen(i)[1] - 0.0, cen(i)[2] - 40.0) for i in [1] + cps]
xs = [round(cen(i)[0], 6) for i in [1] + cps]
check("원형 4개: X 축(원통) 둘레 — 축까지 거리 같음 · X 같음 · 사본 기움(rx)", len(cps) == 3 and max(rad) - min(rad) < 1e-6 and len(set(xs)) == 1
      and all(M.tilted(w.doc["parts"][i]["placement"]) for i in cps), f"거리 {[round(r, 3) for r in rad]} · x {xs}")
w.save_window_shot(os.path.join(OUT, "asm_pattern_axis.png"))
w.doc["parts"][0]["placement"]["z"] = 50.0; w.rebuild_all(); QTest.qWait(200)
rad2 = [math.hypot(cen(i)[1], cen(i)[2] - 50.0) for i in [1] + cps]
check("축 부품을 10 올리면 사본 돌림 가운데도 따라 옮김(새 축까지 거리 같음)", max(rad2) - min(rad2) < 1e-6 and abs(rad2[0] - rad[0]) > 1, f"{[round(r, 3) for r in rad2]}")
click("pat_pickaxis"); edge_i = next(k for k, e in enumerate(w.built[1][0].val().Edges()) if e.geomType() == "LINE")
ref = P.pick_axis((1, "edge", edge_i)); o, dvec = P._axis_world(ref) if ref else ((0, 0, 0), (0, 0, 0))
e = M.placed(w.doc["parts"][1], w.built[1][0]).val().Edges()[edge_i]; t = e.tangentAt(0.5)
check("축 고르기: 곧은 모서리 → 그 선 방향", ref is not None and "edge" in ref and abs(abs(t.x * dvec[0] + t.y * dvec[1] + t.z * dvec[2]) - 1) < 1e-9, f"{dvec}")
P.pick_axis(); check("축 고르기 다시 누르면 풀림(Z)", P.pat_axis_ref is None and not P.axbtn.isChecked())
# 21 대칭 뒤집기: ㄱ자 브래킷 → 왼쪽(-L) 새 부품(모양까지 뒤집힘 · 품번 -L)
br = M.new_part("브래킷"); M.new_feature(br, "pad", profile="rect", w=40.0, h=10.0, depth=5.0, x=20.0); M.new_feature(br, "pad", profile="rect", w=10.0, h=30.0, depth=5.0, x=35.0, y=10.0)
br["placement"].update(x=30.0, y=0.0, z=0.0); br["plm"] = {"pn": "HT-0101", "rev": "A"}
w.file_new(); w.doc["parts"] = [part("바닥판", 20.0, 20.0, 5.0), br]; w.doc["mates"] = []
w.rebuild_all(reset=True); w.view_iso(); QTest.qWait(150)
w.sel_items = [(1, "face", top(1))]; P.pax.setCurrentText("X"); P.pflip.setCurrentIndex(1); click("pat_mirror"); QTest.qWait(400)
fl = [i for i, p in enumerate(w.doc["parts"]) if p.get("pattern", {}).get("flip")]
if fl:
    s0 = M.placed(w.doc["parts"][1], w.built[1][0]).val(); s1 = M.placed(w.doc["parts"][fl[0]], w.built[fl[0]][0]).val()
    c0, c1 = s0.Center(), s1.Center(); np_ = w.doc["parts"][fl[0]]
    same = abs(s0.Volume() - s1.Volume()) < 1e-6 and abs(c0.x + c1.x) < 1e-6 and abs(c0.y - c1.y) < 1e-6 and abs(c0.z - c1.z) < 1e-6
    hit = s1.intersect(s0.mirror("YZ")).Volume()
    check("대칭 뒤집기 -L: 새 부품 「브래킷-L」 · 품번 HT-0101-L · 모양이 X 거울상(겹친 부피 = 부피)",
          np_["name"] == "브래킷-L" and np_["plm"]["pn"] == "HT-0101-L" and np_["features"][-1]["id"] == "flip_lr" and same and abs(hit - s0.Volume()) < 1e-3,
          f"이름 {np_['name']} · 품번 {np_['plm'].get('pn')} · 가운데 {c0.x:.2f},{c0.y:.2f} → {c1.x:.2f},{c1.y:.2f} · 거울상 겹침 {hit:.1f}/{s0.Volume():.1f}")
    w.doc["parts"][1]["features"][1]["params"]["h"] = 40.0; w.rebuild_all(); QTest.qWait(200)
    check("원본 피처를 고치면 -L 도 따라 바뀜(부피 같음)", abs(w.built[1][0].val().Volume() - w.built[fl[0]][0].val().Volume()) < 1e-6 and w.built[1][0].val().Volume() > 3001)
else:
    check("대칭 뒤집기 -L: 새 부품", False, "안 생김")
w.save_window_shot(os.path.join(OUT, "asm_mirror_flip.png"))
w.sel_items = [(1, "face", top(1))]; P.pax.setCurrentText("Z"); P.pflip.setCurrentIndex(2); click("pat_mirror"); QTest.qWait(400)
fr = [i for i, p in enumerate(w.doc["parts"]) if p.get("pattern", {}).get("flip") == "R"]
if fr:
    s0 = M.placed(w.doc["parts"][1], w.built[1][0]).val(); s1 = M.placed(w.doc["parts"][fr[0]], w.built[fr[0]][0]).val(); oz = bbox(0).center.z
    hit = s1.intersect(s0.mirror("XY")).Volume()
    check("대칭 뒤집기 -R(Z 면): 품번 HT-0101-R · 자리 기움(rx/ry) · 거울상", w.doc["parts"][fr[0]]["plm"]["pn"] == "HT-0101-R" and M.tilted(w.doc["parts"][fr[0]]["placement"]) and abs(hit - s0.Volume()) < 1e-3,
          f"{w.doc['parts'][fr[0]]['placement']} · 겹침 {hit:.1f}/{s0.Volume():.1f}")
else:
    check("대칭 뒤집기 -R", False, "안 생김")
P.pflip.setCurrentIndex(0)
# 22 움직여 보기: 축에 꽂힌 팔을 한 바퀴 — 벽에 닿는 각도 빨강
axle = M.new_part("축"); M.new_feature(axle, "pad", profile="circle", d=20.0, depth=30.0)
arm = M.new_part("팔"); M.new_feature(arm, "pad", profile="circle", d=30.0, depth=5.0); M.new_feature(arm, "pad", profile="rect", w=60.0, h=8.0, depth=5.0, x=30.0)
M.new_feature(arm, "hole", d=20.4, x=0.0, y=0.0); arm["placement"].update(x=3.0, y=2.0, z=12.0)
wall = part("벽", 20.0, 10.0, 30.0, y=40.0)
w.file_new(); w.doc["parts"] = [axle, arm, wall]; w.doc["mates"] = []; w.rebuild_all(reset=True); QTest.qWait(100)
cyl = lambda pi, r: next(k for k, f in enumerate(w.built[pi][0].val().Faces()) if f.geomType() == "CYLINDER" and abs(f._geomAdaptor().Cylinder().Radius() - r) < 1e-3)
import hutia_assembly as A
A.add(w.doc, "fix", None, "축"); A.add(w.doc, "fix", None, "벽")
A.add(w.doc, "coaxial", "축", "팔", base_ref=M.face_ref(w.built[0][0], cyl(0, 10.0)), move_ref=M.face_ref(w.built[1][0], cyl(1, 10.2)))
w.rebuild_all(); w.view_iso(); QTest.qWait(200)
pl0 = dict(w.doc["parts"][1]["placement"])
click("motion"); QTest.qWait(200); dlg = getattr(P, "motion_dlg", None)
okk = dlg is not None and dlg.choose(2, "rot")
bad = dlg.sweep(36) if okk else []
check("움직여 보기: 같은 축 회전 0~360 훑기 — 벽에 닿는 각도(90° 둘레)만", okk and 90.0 in [round(b_) for b_ in bad] and not any(abs(b_ - v) < 1e-6 for b_ in bad for v in (0.0, 180.0, 270.0)) and len(bad) >= 3,
      f"겹친 각 {bad}")
hs = dlg.set_value(90.0) if okk else []
red_ok = okk and all(tuple(round(c, 3) for c in act.GetProperty().GetColor()) == tuple(round(c, 3) for c in AU.RED) for act, info in w.pick_index.items() if info[1] == "face" and info[0] in (1, 2))
check("90° 에서 팔 ↔ 벽 겹침 · 둘 다 빨강 · 창에 그 각도", okk and hs and hs[0][:2] == ("팔", "벽") and red_ok and "90.0°" in dlg.state.text(), dlg.state.text() if okk else "")
dlg.move(w.x() + w.width() - dlg.width() - 30, w.y() + 120); QTest.qWait(150)
from PySide6.QtGui import QPainter
pm = w.grab(); w.save_window_shot(os.path.join(OUT, "_tmp_motion.png"))
from PySide6.QtGui import QPixmap
pm = QPixmap(os.path.join(OUT, "_tmp_motion.png")); pnt = QPainter(pm); pnt.drawPixmap(pm.width() - dlg.width() - 340, 90, dlg.grab()); pnt.end()
pm.save(os.path.join(OUT, "asm_motion.png")); os.remove(os.path.join(OUT, "_tmp_motion.png"))
hs0 = dlg.set_value(0.0) if okk else ["x"]
check("0° 로 돌아오면 겹침 없음", okk and not hs0, dlg.state.text() if okk else "")
okk2 = okk and dlg.choose(2, "slide")
hs2 = dlg.set_value(10.0) if okk2 else ["x"]
check("미끄럼(축 방향) 10 mm: 겹침 없음 · 그림만 움직임", okk2 and not hs2 and abs(dlg.value() - 10) < 0.05, dlg.state.text() if okk2 else "")
dlg.close(); QTest.qWait(150)
check("창을 닫으면 문서 자리는 그대로", w.doc["parts"][1]["placement"] == pl0)
dt = time.time() - T0
check("3분 안", dt < 180, f"{dt:.1f}초")
print(f"결과: {sum(ok)}개 통과 · {len(ok) - sum(ok)}개 실패", flush=True)
app.quit()
