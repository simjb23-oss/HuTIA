# 조립 작업대 4차 화면 시험(김호철 2026-12-10) — 앱을 처음부터 띄워: 하위 조립 묶기 · 트리 층 · 통째 구속 · 통째 옮기기 · BOM 층 · 풀기,
#   자유도(화살표 · 고리 · 트리 색), 부품 바꾸기(이어짐 · 끊긴 구속 빨강)
import sys, os, time, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QPushButton
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtGui import QPixmap, QPainter, QFont, QColor
import cadquery as cq
import hutia_app as H, hutia_model as M, hutia_assembly as A, hutia_asm_sub as S, hutia_asm_ui as AU
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "v10_asm")
os.makedirs(OUT, exist_ok=True); TMP = tempfile.mkdtemp()
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []; T0 = time.time()


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)


def part(name, w_, h_, d_, **pl):
    p = M.new_part(name); M.new_feature(p, "pad", profile="rect", w=w_, h=h_, depth=d_); p["placement"].update(pl); return p


def items(kind=None):
    out = []

    def walk(it):
        d = it.data(0, Qt.UserRole)
        if d and (kind is None or d[0] == kind):
            out.append(it)
        for k in range(it.childCount()):
            walk(it.child(k))
    for k in range(w.tree.topLevelItemCount()):
        walk(w.tree.topLevelItem(k))
    return out


def face(pi, nz):
    return next(k for k, f in enumerate(w.built[pi][0].val().Faces()) if f.geomType() == "PLANE" and f.normalAt(f.Center()).z * nz > 0.99)


w = H.Hutia(); w.resize(1440, 900); w.show(); w.testing = True; QTest.qWait(300)
P = w.asm_panel; T = getattr(P, "sub", None)
check("앱이 처음 뜰 때 4차 도구(하위 조립 · 자유도 · 부품 바꾸기)가 조립 패널에", T is not None and P.findChild(QPushButton, "grp_make") is not None and P.findChild(QPushButton, "dof") is not None)
w.tabs.setCurrentIndex(w.wb_keys.index("wb_asm")); QTest.qWait(80)
w.file_new()
w.doc["parts"] = [part("바닥판", 160.0, 100.0, 10.0), part("나사1", 8.0, 8.0, 25.0, x=-40.0, z=40.0), part("나사2", 8.0, 8.0, 25.0, x=-20.0, z=45.0),
                  part("나사3", 8.0, 8.0, 25.0, x=0.0, z=50.0), part("블록", 30.0, 20.0, 12.0, x=45.0, y=10.0, z=30.0)]
w.doc["mates"] = []; w.rebuild_all(reset=True); w.view_iso(); QTest.qWait(150)
A.add(w.doc, "fix", None, "바닥판")
# 1 묶기: 3D 에서 나사 셋을 고르고 [묶기]
w.sel_items = [(1, "face", 0), (2, "face", 0), (3, "face", 0)]
g = T.make_group(name="스크류 묶음"); QTest.qWait(150)
gi = [it for it in items("group") if it.data(0, Qt.UserRole)[2] == "스크류 묶음"]
kids = sorted(gi[0].child(k).text(0) for k in range(gi[0].childCount())) if gi else []
check("[묶기] → 트리에 「▣ 스크류 묶음」 아래 나사1~3", g is not None and len(gi) == 1 and kids == ["나사1", "나사2", "나사3"], str(kids))
# 2 하위 조립에 구속: 나사1 바닥 ↔ 바닥판 윗면 맞닿음 → 셋이 같이
A.add(w.doc, "contact", "바닥판", "나사1", base_ref=M.face_ref(w.built[0][0], face(0, 1)), move_ref=M.face_ref(w.built[1][0], face(1, -1)))
w.rebuild_all(); QTest.qWait(150)
zs = [round(w.doc["parts"][i]["placement"]["z"], 6) for i in (1, 2, 3)]
check("하위 조립에 건 구속 → 셋이 통째로 내려앉음(높이 차 그대로 0 · 5 · 10)", not w.mate_errs and zs == [10.0, 15.0, 20.0], f"{zs} {w.mate_errs}")
# 3 통째로 옮기기: 나사2 를 +X 5 → 나사1 · 3 도
P.compass_part = 2; P.snap.setValue(5.0); QTest.mouseClick(P.findChild(QPushButton, "nudge_Xp"), Qt.LeftButton); QTest.qWait(200)
xs = [round(w.doc["parts"][i]["placement"]["x"], 6) for i in (1, 2, 3)]
check("± 단추로 나사2 +X 5 → 하위 조립 통째(나사1 · 3 도 +5)", xs == [-35.0, -15.0, 5.0], str(xs))
T.whole.setChecked(False); QTest.mouseClick(P.findChild(QPushButton, "nudge_Xp"), Qt.LeftButton); QTest.qWait(200)
xs2 = [round(w.doc["parts"][i]["placement"]["x"], 6) for i in (1, 2, 3)]
check("「통째로」 끄면 그 부품만", xs2 == [-35.0, -10.0, 5.0], str(xs2)); T.whole.setChecked(True)
# 4 BOM 층
QTest.mouseClick(P.findChild(QPushButton, "bom"), Qt.LeftButton); QTest.qWait(300); dlg = P.bom_dlg
rows = [(dlg.tbl.item(i, 0).text(), dlg.tbl.item(i, 3).text()) for i in range(dlg.tbl.rowCount())]
check("BOM 창 층: 스크류 묶음 1단계 · 나사 2단계 · 바닥판 1단계", ("1", "스크류 묶음") in rows and all(("2", f"나사{k}") in rows for k in (1, 2, 3)) and ("1", "바닥판") in rows, str(rows))
QTest.qWait(150)
w.save_window_shot(os.path.join(TMP, "a.png"))
pm = QPixmap(os.path.join(TMP, "a.png")); pn = QPainter(pm); pn.drawPixmap(pm.width() - dlg.width() - 360, pm.height() - dlg.height() - 60, dlg.grab()); pn.end(); pm.save(os.path.join(TMP, "a.png")); dlg.close()
# 5 자유도: 바닥판 초록 · 하위 조립 주황(이동 2 · 돌림 1) · 블록 주황(6)
QTest.mouseClick(P.findChild(QPushButton, "dof"), Qt.LeftButton); QTest.qWait(300)
st = T.dof_info
col = {it.text(0): it.foreground(0).color().name() for it in items("part")}
gcol = items("group")[0].foreground(0).color().name() if items("group") else ""
check("자유도: 바닥판 완전 · 나사 덜 묶임(이동 2 · 돌림 1) · 블록 6", st["바닥판"]["state"] == "full" and st["나사3"]["state"] == "under"
      and len(st["나사3"]["t"]) == 2 and len(st["나사3"]["r"]) == 1 and st["블록"]["n"] == 6, str({k: v["why"] for k, v in st.items()}))
check("트리 색: 바닥판 초록 · 나사 · 블록 주황 · 하위 조립 주황", col.get("바닥판") == "#2e7d32" and col.get("블록") == "#e08a00" and col.get("나사1") == "#e08a00" and gcol == "#e08a00", f"{col} {gcol}")
n_act = len(T.dof_actors)
check("3D 에 남은 자유도 화살표 · 고리(나사 3 × (2×2+1) + 블록 3×2+3 = 24)", n_act == 24, str(n_act))
w.save_window_shot(os.path.join(TMP, "b.png"))
# 블록을 완전 구속(면 맞닿음 + 가운데 + 각도) → 초록 · 화살표 그만큼 줄어듦
A.add(w.doc, "contact", "바닥판", "블록", base_ref=M.face_ref(w.built[0][0], face(0, 1)), move_ref=M.face_ref(w.built[4][0], face(4, -1)))
A.add(w.doc, "center", "바닥판", "블록", axes=[[1, 0, 0], [0, 1, 0]], off=[45.0, 10.0, 0.0]); A.add(w.doc, "angle", "바닥판", "블록", angle=0.0)
w.rebuild_all(); QTest.qWait(200); st = T.dof_info
col = {it.text(0): it.foreground(0).color().name() for it in items("part")}
by = dict(T.dof_by)
check("블록 완전 구속 → 트리 초록 · 블록 화살표 0개", st["블록"]["state"] == "full" and col.get("블록") == "#2e7d32" and by.get("블록", 0) == 0 and not w.mate_errs,
      f"{st['블록']['why']} {col.get('블록')} {by} {w.mate_errs}")
check("남은 15개는 아직 덜 묶인 나사 1~3 것(나사마다 이동 2×2 + 돌림 1 = 5) · 바닥판 0", len(T.dof_actors) == 15 and all(by.get(f"나사{k}") == 5 and st[f"나사{k}"]["state"] == "under" for k in (1, 2, 3))
      and by.get("바닥판", 0) == 0 and sum(by.values()) == 15, str(by))
# 6 부품 바꾸기: 개정판(더 긺)이면 모두 이어짐 / 윗면 「면 맞춤」 이 있는데 키 낮은 STEP 이면 그 구속만 빨강
lo = M.rebuild(part("x", 30.0, 20.0, 8.0))[0]; p_lo = os.path.join(TMP, "블록_낮음.step"); cq.exporters.export(lo, p_lo)
lg = M.rebuild(part("x", 50.0, 20.0, 12.0))[0]; p_lg = os.path.join(TMP, "블록_rev_B.step"); cq.exporters.export(lg, p_lg)
P2 = 4
rep = T.replace(path=p_lg, pi=P2); QTest.qWait(200)
check("개정판 STEP(더 긺)으로 바꾸기 → 구속 모두 이어짐 · 오류 없음 · 이름 그대로", rep and not rep["broken"] and not w.mate_errs and w.doc["parts"][P2]["name"] == "블록", f"{rep} {w.mate_errs}")
w.undo(); QTest.qWait(150)
mk = len(w.doc["mates"]); A.add(w.doc, "flush", "나사1", "블록", base_ref=M.face_ref(w.built[1][0], face(1, 1)), move_ref=M.face_ref(w.built[P2][0], face(P2, 1)), gap=-13.0)
w.rebuild_all(); QTest.qWait(150)
e_before = dict(w.mate_errs)
rep = T.replace(path=p_lo, pi=P2); QTest.qWait(250)
red = [P.mlist.item(k).foreground().color().name() for k in range(P.mlist.count())]
check("키 낮은 STEP 으로 바꾸기 → 윗면 「면 맞춤」 만 이어지지 않음 · 구속 목록 그 줄만 빨강", rep and list(rep["broken"]) == [mk] and mk in w.mate_errs
      and [k for k, c in enumerate(red) if c == "#ff0000"] == [mk], f"{e_before} {rep} {red}")
tm = [it for it in items("mate") if it.data(0, Qt.UserRole)[2] == mk]
check("트리 「조립 구속」 에서도 그 줄 빨강 · 까닭 툴팁 · 블록은 넘침", bool(tm) and tm[0].foreground(0).color().name() == "#c62828" and "이어지지 않음" in tm[0].toolTip(0)
      and T.dof_info["블록"]["state"] == "over", T.dof_info["블록"]["why"])
w.view_iso(); QTest.qWait(150); w.save_window_shot(os.path.join(TMP, "c.png"))
# 7 풀기
it = items("group")[0]; w.tree.setCurrentItem(it); QTest.mouseClick(P.findChild(QPushButton, "grp_break"), Qt.LeftButton); QTest.qWait(200)
check("[풀기] → 트리에서 하위 조립 줄 없어지고 나사는 다시 맨 위 층", not items("group") and not w.doc.get("groups") and sum(1 for x in items("part") if x.parent() is w.tree.topLevelItem(0)) == 5)
# 8 저장 · 열기에 하위 조립이 남음
w.undo(); QTest.qWait(100); pth = os.path.join(TMP, "sub.hutia"); M.save(w.doc, pth); d2 = M.load(pth)
check(".hutia 저장 → 열기에 하위 조립 · 끊긴 구속 표시가 그대로", bool(d2.get("groups")) and d2["groups"][0]["name"] == "스크류 묶음" and bool(d2["mates"][mk].get("broken")))
# 한 장으로
ims = [QPixmap(os.path.join(TMP, f)) for f in ("a.png", "b.png", "c.png")]
cap = ["① 하위 조립 「스크류 묶음」 — 트리 층 · 통째 구속 · BOM 층", "② 자유도 — 화살표 = 남은 이동 · 고리 = 남은 돌림 · 트리 색",
       "③ 부품 바꾸기(키 낮은 STEP) — 이어지지 않은 구속만 빨강"]
sw = 960; sh = int(ims[0].height() * sw / ims[0].width())
dt = time.time() - T0
check("3분 안", dt < 180, f"{dt:.1f}초")
sheet = QPixmap(sw * 2, (sh + 40) * 2); sheet.fill(QColor("white")); pn = QPainter(sheet); f = QFont("Malgun Gothic", 16); f.setBold(True); pn.setFont(f)
for i, (im, t) in enumerate(zip(ims, cap)):
    x, y = (i % 2) * sw, (i // 2) * (sh + 40)
    pn.drawText(x + 12, y + 28, t); pn.drawPixmap(x, y + 40, im.scaled(sw, sh, Qt.KeepAspectRatio, Qt.SmoothTransformation))
pn.setFont(QFont("Malgun Gothic", 14)); pn.drawText(sw + 20, sh + 90, f"화면 시험 uitest_asm_sub {sum(ok)}/{len(ok)} 통과")
pn.end(); sheet.save(os.path.join(OUT, "asm_v15_sub_dof_replace.png"))
print(f"결과: {sum(ok)}개 통과 · {len(ok) - sum(ok)}개 실패", flush=True)
app.quit()
