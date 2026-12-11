# 구조 해석 패널 — 「피로 수명」 묶음 화면 시험(김호철 2026-12-11). 실제 화면으로(offscreen 금지).
import sys, os, math
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
SRC = os.environ.get("HUTIA_SRC", r"C:\hutia_run\hu-cad\src")
if os.path.isdir(SRC) and SRC not in sys.path:
    sys.path.insert(1, SRC)
from PySide6.QtWidgets import QApplication, QMainWindow
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
import cadquery as cq
import hutia_model as M
import hutia_fem as F
import hutia_fem_ui as FU
import hutia_fatigue as FT
FT.install()

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "out")
os.makedirs(OUT, exist_ok=True)
app = QApplication.instance() or QApplication(sys.argv)
ok = []


def check(n, c, m=""):
    ok.append(bool(c)); print(("통과 " if c else "실패 ") + n, "" if c else m, flush=True)


class FakeApp(QMainWindow):   # 패널이 쓰는 것만(doc · cur_part · built · env · sel_items · push_undo)
    def __init__(self):
        super().__init__()
        self.doc = M.new_doc(); self.doc["parts"][0]["name"] = "커플링 시험봉"; self.cur_part = 0
        self.built = {}; self.env = {}; self.sel_items = []

    def push_undo(self):
        pass


win = FakeApp(); p = FU.FemPanel(win); win.setCentralWidget(p); win.resize(520, 1000); win.show(); app.processEvents()
check("묶음: 피로 수명 단추 · 사용 조건 3개", p.findChild(type(p.fat_btn), "fem_fatigue") is p.fat_btn and p.fat_preset.count() == 3)
QTest.mouseClick(p.fat_btn, Qt.LeftButton); app.processEvents()
check("해석 전 누르면 알림만", "먼저 [해석]" in p.fat_msg.text() and p.fat_table.rowCount() == 0, p.fat_msg.text())
i = p.fat_preset.findData("커플링"); p.fat_preset.setCurrentIndex(i); app.processEvents()
check("사용 조건 고르면 rpm · 분 · 번 · 연수 채움(커플링 43 · 15 · 1 · 10)",
      (p.fat_rpm.value(), p.fat_min.value(), p.fat_upd.value(), p.fat_years.value()) == (43, 15, 1, 10))
bar = cq.Workplane("XY").box(60, 10, 10)
fx = M.find_face(bar, F.face_by_normal(bar, (-1, 0, 0))); ld = M.find_face(bar, F.face_by_normal(bar, (1, 0, 0)))
p.last = F.run(bar, "POM", [fx], [{"face": ld, "force": 20.0, "dir": (0, 0, -1)}], method="voxel")
QTest.mouseClick(p.fat_btn, Qt.LeftButton); app.processEvents()
rep = getattr(p, "fat_last", None)
check("해석 뒤 누르면 판정 · 표", rep is not None and p.fat_table.rowCount() == 7 + 3 and rep["verdict"] in p.fat_msg.text(), p.fat_msg.text())
check("표 첫 줄 재질 POM", "POM" in p.fat_table.item(0, 1).text(), p.fat_table.item(0, 1).text() if p.fat_table.rowCount() else "")
y0 = rep["life_years"] if rep else 0
p.fat_upd.setValue(4); QTest.mouseClick(p.fat_btn, Qt.LeftButton); app.processEvents()
check("하루 4번으로 늘리면 수명 1/4", rep and abs(p.fat_last["life_years"] * 4 / y0 - 1) < 1e-9, (y0, p.fat_last["life_years"]))
p.fat_stress.setCurrentIndex(p.fat_stress.findData("vm_p99")); QTest.mouseClick(p.fat_btn, Qt.LeftButton); app.processEvents()
check("99% 응력 고르면 기준 응력 바뀜", p.fat_last["stress"] == "vm_p99" and "99%" in p.fat_table.item(1, 1).text())
check("부품에 적힘(.hutia 저장)", win.doc["parts"][0].get("fem", {}).get("fatigue", {}).get("preset") == "커플링")
win.grab().save(os.path.join(OUT, "uitest_fatigue.png"))
print(f"\n합계 통과 {sum(ok)} · 실패 {len(ok) - sum(ok)}")
win.close(); app.processEvents()
sys.exit(0 if all(ok) else 1)
