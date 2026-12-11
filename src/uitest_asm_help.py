# 조립 6차 화면 시험(김호철 2026-12-10) — 단추 도움말(무엇을 · 어떤 순서로) · 상태 줄 「다음:」 · 원점이 다른 개정판 바꾸기(모양 맞춰 놓기)
import sys, os, time, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QPushButton
from PySide6.QtCore import Qt, QEvent
from PySide6.QtTest import QTest
from PySide6.QtGui import QPixmap, QPainter, QFont, QColor, QPen
import cadquery as cq
import hutia_app as H, hutia_model as M, hutia_assembly as A, hutia_asm_help as HP
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "v10_asm")
os.makedirs(OUT, exist_ok=True); TMP = tempfile.mkdtemp()
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []; T0 = time.time()


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)


def wait_for(cond, ms=20000):
    """8차: 시간(qWait 몇 ms) 대신 상태로 기다린다 — 구속 걸기는 QTimer 로 미뤄 돌아서 바쁠 때 250ms 를 넘는다(가끔 10/11 의 원인)."""
    t = time.time()
    while not cond():
        if (time.time() - t) * 1000 > ms:
            return False
        QTest.qWait(10)
    return True


def face(pi, n):
    return next(k for k, f in enumerate(w.built[pi][0].val().Faces()) if f.geomType() == "PLANE" and f.normalAt(f.Center()).dot(cq.Vector(*n)) > 0.99)



def _obb(shape):
    """정확한 상자 — 보통 BoundingBox 는 이음매 · 삼각망 허용값만큼 넉넉해(돌린 STEP 에서 0.004) 「옛 자리 그대로」 를 못 잰다."""
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    from cadquery.occ_impl.geom import BoundBox
    b = Bnd_Box(); BRepBndLib.AddOptimal_s(shape.wrapped, b, False, False); return BoundBox(b)

w = H.Hutia(); w.resize(1440, 900); w.show(); w.testing = True; QTest.qWait(300)
P = w.asm_panel; T = P.sub
w.tabs.setCurrentIndex(w.wb_keys.index("wb_asm")); QTest.qWait(80)
btns = [b for b in P.findChildren(QPushButton) if b.objectName() and b.isVisible()]
nohelp = [b.objectName() for b in btns if not b.toolTip() or "—" not in b.toolTip()]
check("조립 작업대 단추마다 「무엇 — 순서」 도움말", len(btns) >= 30 and not nohelp, f"{len(btns)}개 · 빠짐 {nohelp}")
check("도움말에 순서 번호(① ②)가 있는 단추가 고르는 단추 모두", all("①" in P.findChild(QPushButton, k).toolTip() for k in ("mate_coin", "mate_contact", "mate_dist", "mate_angle", "grp_make", "replace", "section", "motion")))
check("처음 상태 줄 「다음:」 안내", w.statusBar().currentMessage().startswith("다음:"), w.statusBar().currentMessage())
# 마우스를 올리면 상태 줄에 그 단추 한 줄
b = P.findChild(QPushButton, "mate_contact"); app.sendEvent(b, QEvent(QEvent.Enter)); QTest.qWait(50)
check("단추에 마우스 → 상태 줄에 「접촉 — ① 단추 ② 기준 … ③ …」", w.statusBar().currentMessage().startswith("접촉 — ①"), w.statusBar().currentMessage())
app.sendEvent(b, QEvent(QEvent.Leave)); QTest.qWait(30)
# 부품 둘 놓고 구속 순서 안내 따라가기
w.file_new()
base = M.new_part("바닥판"); M.new_feature(base, "pad", profile="rect", w=160.0, h=100.0, depth=10.0)
blk = M.new_part("블록"); blk["features"] = [{"id": "f1", "type": "step", "name": "STEP 원본", "op": "union", "suppressed": False,
                                              "params": {"path": os.path.join(TMP, "blk_A.step")}}]
wp = cq.Workplane("XY").box(50, 20, 12).faces(">Z").workplane(centerOption="CenterOfBoundBox").center(-15, 0).hole(6.0)
cq.exporters.export(wp, os.path.join(TMP, "blk_A.step")); blk["placement"].update(x=30.0, y=10.0, z=40.0)
w.doc["parts"] = [base, blk]; w.doc["mates"] = []; w.rebuild_all(reset=True); w.view_iso(); QTest.qWait(150)
A.add(w.doc, "fix", None, "바닥판")
QTest.mouseClick(P.findChild(QPushButton, "mate_contact"), Qt.LeftButton); wait_for(lambda: P.mode and w.statusBar().currentMessage().startswith("다음:"))
s1 = w.statusBar().currentMessage()
check("[접촉] 누름 → 「다음: 기준 부품의 면을 누르세요」", s1 == "다음: 기준 부품의 면을 누르세요", s1)
w.sel_items = [(0, "face", face(0, (0, 0, 1)))]; P.on_pick(); wait_for(lambda: len(P.picks) == 1)
s2 = w.statusBar().currentMessage()
check("기준 면 누름 → 「다음: 움직일 부품의 면을 누르세요」", s2 == "다음: 움직일 부품의 면을 누르세요", s2)
w.save_window_shot(os.path.join(TMP, "a.png"))
n_m = len(w.doc.get("mates", []))
w.sel_items = [(1, "face", face(1, (0, 0, -1)))]; P.on_pick(); wait_for(lambda: len(w.doc.get("mates", [])) > n_m and not P.picks); QTest.qWait(30)
s3 = w.statusBar().currentMessage()
check("움직일 면 누름 → 구속 걸림 · 「다음:」 안내 지움", "맞닿음" in s3 or "접촉" in s3 or "←" in s3, s3)
A.add(w.doc, "flush", "바닥판", "블록", base_ref=M.face_ref(w.built[0][0], face(0, (0, -1, 0))), move_ref=M.face_ref(w.built[1][0], face(1, (0, -1, 0))), gap=-30.0)
w.rebuild_all(); QTest.qWait(150)
bb0 = _obb(M.placed(w.doc["parts"][1], w.built[1][0]).val())
# 원점 · 방향이 다른 개정판으로 바꾸기
p_off = os.path.join(TMP, "blk_B_원점다름.step")
cq.exporters.export(cq.Workplane(obj=wp.val().rotate((0, 0, 0), (0, 0, 1), 90).translate((100, -30, 7))), p_off)
rep = T.replace(path=p_off, pi=1); QTest.qWait(250)
bb1 = _obb(M.placed(w.doc["parts"][1], w.built[1][0]).val())
same = max(abs(getattr(bb0, k) - getattr(bb1, k)) for k in ("xmin", "ymin", "zmin", "xmax", "ymax", "zmax"))
msg = T.info.text()
check("원점이 다른 STEP 으로 바꾸기 → 모양 맞춰 놓고 구속 모두 이어짐 · 옛 자리 그대로", rep and rep["aligned"] and not rep["broken"] and not w.mate_errs and same < 1e-4, f"{rep} {same}")
check("알림에 「원점이 달라 모양 맞춰 놓음(면 짝 n/m)」", "모양 맞춰 놓음" in msg, msg)
w.save_window_shot(os.path.join(TMP, "b.png"))
# 그래도 안 되면 빨강(전혀 다른 모양)
w.undo(); QTest.qWait(150)
p_cyl = os.path.join(TMP, "원통.step"); cq.exporters.export(cq.Workplane("XY").circle(9.0).extrude(30.0).translate((50, 50, 0)), p_cyl)
rep2 = T.replace(path=p_cyl, pi=1); QTest.qWait(250)
red = [k for k in range(P.mlist.count()) if P.mlist.item(k).foreground().color().name() == "#ff0000"]
check("맞춰 놓아도 안 되는 모양 → 그 구속 빨강(지금처럼)", rep2 and rep2["broken"] and not rep2["aligned"] and sorted(red) == sorted(rep2["broken"]), f"{rep2} {red}")
dt = time.time() - T0
check("1분 안", dt < 60, f"{dt:.1f}초")
# 한 장: 단추 도움말 목록 + 화면 둘
ims = [QPixmap(os.path.join(TMP, f)) for f in ("a.png", "b.png")]
sw = 960; sh = int(ims[0].height() * sw / ims[0].width())
sheet = QPixmap(sw * 2, sh + 40 + 520); sheet.fill(QColor("white")); pn = QPainter(sheet)
f = QFont("Malgun Gothic", 15); f.setBold(True); pn.setFont(f)
for i, (im, t) in enumerate(zip(ims, ("① [접촉] 다음 안내 — 상태 줄 「다음: 움직일 부품의 면을 누르세요」", "② 원점 · 방향 다른 STEP 으로 바꾸기 → 모양 맞춰 놓고 다시 이음"))):
    pn.drawText(i * sw + 12, 28, t); pn.drawPixmap(i * sw, 40, im.scaled(sw, sh, Qt.KeepAspectRatio, Qt.SmoothTransformation))
pn.setFont(QFont("Malgun Gothic", 11)); y = sh + 70
pn.drawText(12, y, "③ 단추 도움말(마우스를 올리면 툴팁 · 상태 줄) — 일부"); y += 24
for k in ("mate_coin", "mate_contact", "mate_dist", "mate_angle", "compass", "motion", "section", "interf_all", "bom", "grp_make", "grp_break", "replace", "dof", "pat_circ", "pat_holes", "ins_new"):
    pn.drawText(24 + (0 if y < sh + 70 + 24 * 10 else sw), y if y < sh + 70 + 24 * 10 else y - 24 * 9, f"· {HP.HELP[k][0]}")
    y += 24
pn.setFont(QFont("Malgun Gothic", 13)); pn.drawText(sw + 24, sh + 40 + 500, f"화면 시험 uitest_asm_help {sum(ok)}/{len(ok)} 통과")
pn.end(); sheet.save(os.path.join(OUT, "asm_v16_help_align.png"))
print(f"결과: {sum(ok)}개 통과 · {len(ok) - sum(ok)}개 실패", flush=True)
app.quit()
