# 구조 해석 패널 — 「좌굴(Buckling)」 묶음 화면 시험(김호철 2026-12-11). 실제 화면으로(offscreen 금지).
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
SRC = os.environ.get("HUTIA_SRC", r"C:\hutia_run\hu-cad\src")
if os.path.isdir(SRC) and SRC not in sys.path:
    sys.path.insert(1, SRC)
from PySide6.QtWidgets import QApplication, QMainWindow
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
import hutia_model as M
import hutia_fem as F
import hutia_fem_ui as FU
import hutia_buckling as BK
BK.install()

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "out")
os.makedirs(OUT, exist_ok=True)
app = QApplication.instance() or QApplication(sys.argv)
ok = []


def check(n, c, m=""):
    ok.append(bool(c)); print(("통과 " if c else "실패 ") + n, "" if c else m, flush=True)


class FakeApp(QMainWindow):   # 패널이 쓰는 것만(doc · cur_part · built · env · sel_items · push_undo)
    def __init__(self):
        super().__init__()
        self.doc = M.new_doc(); part = self.doc["parts"][0]; part["name"] = "스탠드 다리"
        M.new_feature(part, "pad", profile="rect", w=10.0, h=10.0, depth=200.0)
        solid, _e, _c = M.rebuild(part)
        self.cur_part = 0; self.built = {0: (solid,)}; self.env = {}; self.sel_items = []

    def push_undo(self):
        pass


win = FakeApp(); p = FU.FemPanel(win); win.setCentralWidget(p); win.resize(560, 1100); win.show(); app.processEvents()
got = []
p.colored.connect(lambda pi, d: got.append((pi, d)))
check("묶음: 좌굴 단추 · 모드 수 칸", p.findChild(type(p.bk_btn), "fem_buckling") is p.bk_btn and p.bk_n.value() == 3)
QTest.mouseClick(p.bk_btn, Qt.LeftButton); app.processEvents()
check("조건 없이 누르면 알림만", "고정 면과 하중 면" in p.bk_msg.text() and p.bk_table.rowCount() == 0, p.bk_msg.text())
part = win.doc["parts"][0]; solid = win.built[0][0]
F.set_setup(part, "스테인리스", [F.face_by_normal(solid, (0, 0, -1))],
            [{"face": F.face_by_normal(solid, (0, 0, 1)), "force": 1.0, "dir": [0, 0, -1]}], h=5.0)
p.sync(); app.processEvents()
p.bk_n.setValue(2)
rep = p.buckling_run(wait=True); app.processEvents()
Pe = BK.euler(193000.0, 10 ** 4 / 12, 200, "고정-자유")
check("누르면 판정 · 표(재질 · 판정 · 먼저 · 응력 · 격자 + 배수 2줄)", rep is not None and p.bk_table.rowCount() == 5 + 2, p.bk_msg.text())
check("1차 배수 = 오일러 2% 안", rep and abs(rep["factor"] / Pe - 1) < 0.02, rep and rep["factors"])
check("판정 글: 통과", p.bk_msg.text().startswith("통과"), p.bk_msg.text())
check("3D 색: 1차 모드 모양을 보냄(0~1)", got and got[-1][0] == 0 and abs(float(got[-1][1]["vm"].max()) - 1) < 1e-9)
check("부품에 적힘(.hutia 저장)", (part.get("fem") or {}).get("buckling", {}).get("factors") == rep["factors"])
check("단추 다시 켜짐", p.bk_btn.isEnabled() and not p.bk_busy)
# 당기기로 바꾸면 좌굴 없음
F.set_setup(part, "스테인리스", [F.face_by_normal(solid, (0, 0, -1))],
            [{"face": F.face_by_normal(solid, (0, 0, 1)), "force": 1.0, "dir": [0, 0, 1]}], h=5.0)
p.last = None; p.sync(); n0 = len(got)
rep2 = p.buckling_run(wait=True); app.processEvents()
check("당기기면 「좌굴 없음」 · 색 안 바꿈", rep2 and rep2["factor"] is None and p.bk_msg.text().startswith("좌굴 없음") and len(got) == n0, p.bk_msg.text())
p.bk_table.scrollToTop()
win.grab().save(os.path.join(OUT, "uitest_buckling.png"))
print(f"\n합계 통과 {sum(ok)} · 실패 {len(ok) - sum(ok)}")
win.close(); app.processEvents()
sys.exit(0 if all(ok) else 1)
