# 판금 3차 · 평면 조인트 화면 시험(김일 2026-12-11) — 실제 창을 띄워 단추를 누른다
#   python uitest_sm_kin.py [그림 폴더]   — src 에 hutia_sheetmetal_roll · hutia_kin_planar · hutia_sm_kin_ui 를 두고, hutia_app 에 붙일 줄을 넣은 뒤
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QToolButton, QComboBox
from PySide6.QtTest import QTest
import numpy as np
import hutia_app as H, hutia_model as M, hutia_kin as K
import hutia_sheetmetal as S, hutia_sheetmetal_roll as R, hutia_sm_kin_ui as U

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "v11_sm_kin")
os.makedirs(OUT, exist_ok=True)
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)


w = H.Hutia(); w.resize(1600, 1000); w.show(); w.testing = True; QTest.qWait(300)
U.install(w)   # 앱에 붙였으면 이미 붙어 있다 — 두 번 불러도 한 번
ro = w.roll_ui
check("붙임: app.roll_ui · 판금 감싸기 · 평면 조인트 종류", ro is not None and S._roll_wrapped and "planar" in K.TYPES)
w.tabs.setCurrentIndex(w.wb_keys.index("wb_sheet")); QTest.qWait(80)
KEYS = ("sm_rolled", "sm_hopper", "sm_fcut", "sm_bridge")
page = {k: w.tabs.widget(w.wb_keys.index("wb_sheet")).findChild(QToolButton, k) for k in KEYS}
check("판금 탭에 단추 4개 · 도움말 「무엇 — 순서」", all(b is not None and "—" in b.toolTip() for b in page.values()), [k for k, b in page.items() if b is None])
sh = getattr(w, "catia_shell", None)
right = []
if sh is not None and sh.on:
    sh.fill_right()
    for _ in range(40):
        QTest.qWait(50)
        right = {b.objectName(): b for b in w.findChildren(QToolButton) if b.objectName().startswith("cat_") and b.isVisible()}
        if "cat_sm_rolled" in right:
            break
    check("겉옷 오른쪽 판금 단추줄에 4개", all("cat_" + k in right for k in KEYS), sorted(k for k in right if k.startswith("cat_sm")))
    btns = {k: right.get("cat_" + k) or page[k] for k in KEYS}
else:
    print("참고: 겉옷이 꺼져 있어 탭 단추를 그대로 누름")
    btns = page
# 호퍼: 단추를 눌러(값은 차례로) 새 판금 부품
ro.answers = [60, 40, 120, 80, 70, 0, 0, 1.0, 1.0]
QTest.mouseClick(btns["sm_hopper"], Qt.LeftButton); QTest.qWait(200)
p = w.doc["parts"][w.cur_part]
check("호퍼 단추 → 새 판금 부품(kind hopper) · 오류 없음", p.get("sheet", {}).get("kind") == "hopper" and not (w.built[w.cur_part][1] or {}), w.built[w.cur_part][1])
vs = np.array([v.toTuple() for v in w.built[w.cur_part][0].val().Vertices()])   # 화면이 그물을 입힌 뒤엔 BoundingBox 가 헐거워져 꼭짓점으로 잰다
ext = vs.max(0) - vs.min(0)
check("호퍼 3D 높이 70 · 위 바깥 가로 ≈ 122", abs(ext[2] - 70) < 1e-6 and 122 < ext[0] < 123.5, ext.round(2))
w.view_fit() if hasattr(w, "view_fit") else None
w.rw.Render(); QTest.qWait(150); w.save_window_shot(os.path.join(OUT, "uitest_hopper.png"))

# 말린 벽(원뿔)
ro.answers = [40, 60, 80, 1.0, 0.5]
QTest.mouseClick(btns["sm_rolled"], Qt.LeftButton); QTest.qWait(200)
p2 = w.doc["parts"][w.cur_part]
check("말린 벽 단추 → 새 판금 부품(kind rolled, 원뿔)", p2["sheet"].get("kind") == "rolled" and p2["sheet"]["roll"]["r1"] == 60 and not (w.built[w.cur_part][1] or {}))
w.rw.Render(); QTest.qWait(150); w.save_window_shot(os.path.join(OUT, "uitest_rolled.png"))
tmp = os.path.join(OUT, "uitest_rolled.dxf"); S.export_flat(w._sheet_values(p2["sheet"]), tmp, part_name="말린 벽")
check("말린 벽 전개도 DXF", os.path.getsize(tmp) > 500)

# 바닥판 판금 + 플랜지 → 플랜지 컷아웃 · 브리지
w.sm_new(); QTest.qWait(100)
sm = w._sheet(); S.add_flange(sm, 0, 20); w.rebuild_all(); QTest.qWait(100)
v0 = w.built[w.cur_part][0].val().Volume()
ro.answers = ["플랜지 0", 30, 10, 0, 3]
w.tabs.setCurrentIndex(w.wb_keys.index("wb_sheet")); QTest.qWait(50)
ro.sm_fcut(); QTest.qWait(200)
v1 = w.built[w.cur_part][0].val().Volume()
check("플랜지 컷아웃 단추 → 기록 · 부피가 ≈ 253 줄어듦", len(sm.get("flange_cutouts", [])) == 1 and 240 < v0 - v1 < 265, round(v0 - v1, 2))
ro.answers = [0, 0, 20, 8, 2, 30]
ro.sm_bridge(); QTest.qWait(200)
bb = w.built[w.cur_part][0].val().BoundingBox()
check("브리지 단추 → 기록 · 오류 없음", len(sm.get("bridges", [])) == 1 and not (w.built[w.cur_part][1] or {}), w.built[w.cur_part][1])
ro.answers = [80, 0, 20, 8, 2, 0]   # 바닥판 밖 → 되돌림이 아니라 점검 경고(만들기는 됨)
check("점검(판금 점검)이 바닥판 밖 브리지를 잡음", any("바닥판 밖" in s for s in S.check(dict(w._sheet_values(sm), bridges=[{"x": 80, "y": 0, "L": 20, "w": 8, "height": 2}]))))
ro.answers = ["플랜지 0", 95, 10, 0, 0]
ro.sm_fcut(); QTest.qWait(200)
check("플랜지 밖 컷아웃은 못 넣고 되돌림", len(sm.get("flange_cutouts", [])) == 1 and "못 넣음" in w.statusBar().currentMessage(), w.statusBar().currentMessage())
w.rw.Render(); QTest.qWait(150); w.save_window_shot(os.path.join(OUT, "uitest_fcut_bridge.png"))
ro.answers = ["플랜지 0", 30, 10, 0, 0]
w.cur_part = 0; ro.sm_fcut(); QTest.qWait(100)
check("호퍼에는 플랜지 컷아웃을 못 넣음(안내)", "넣을 수 없습니다" in w.statusBar().currentMessage() or "플랜지가 없습니다" in w.statusBar().currentMessage(), w.statusBar().currentMessage())

# 기구학: 평면 조인트
w.tabs.setCurrentIndex(w.wb_keys.index("wb_asm")); QTest.qWait(100)
KT = w.asm_panel.kin if w.asm_panel is not None else None
check("기구학 묶음: 종류에 「평면」 · 평면 구동 칸", KT is not None and KT.type.findData("planar") >= 0 and KT.box.findChild(QComboBox, "kin_planar_drive") is not None)
name = w.doc["parts"][1]["name"]
KT.type.setCurrentIndex(KT.type.findData("planar"))
j = KT.add(type="planar", move=name, o=(0, 0, 0), d=(0, 0, 1))
check("평면 조인트 추가 · 목록에 「평면」", j is not None and j["type"] == "planar" and any("평면" in KT.lst.item(i).text() for i in range(KT.lst.count())))
it = next(KT.lst.item(i) for i in range(KT.lst.count()) if KT.lst.item(i).data(0x0100) == j["id"]); it.setSelected(True)
KT.pdrive.setCurrentIndex(1)
check("평면 구동 칸 u → 조인트 drive 1", j["drive"] == 1)
fr = KT.run(j["id"], 0.0, 30.0, 3, sync=True)
T = fr[-1]["T"][name]
check("구동 u 0 → 30: 부품이 X 로 30 · Z 그대로", np.allclose(T[:3, 3], (30, 0, 0)), T[:3, 3])
w.rw.Render(); QTest.qWait(150); w.save_window_shot(os.path.join(OUT, "uitest_planar.png"))
KT.home()
print(f"{sum(ok)}/{len(ok)}")
sys.exit(0 if all(ok) else 1)
