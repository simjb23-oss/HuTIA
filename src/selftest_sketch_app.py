# 스케치 화면 ↔ 부품 엔진 시험 — 앱 open_sketch 와 같은 순서(SketchEditor 열기 → result_dict 를 sk 에 넣기 → 돌출)로 입체까지 만든다 (주철민)
# 3D 창(VTK)은 화면 밖 모드에서 OpenGL 을 못 얻어 띄우지 않는다. 실제 창 시험은 곽두팔 합격 시험에서.
import sys, os, math
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QInputDialog, QDialog
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
import hutia_sketch_ui as SU
import hutia_model as M

app = QApplication.instance() or QApplication(sys.argv)
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out", "sketch_ui"); os.makedirs(out, exist_ok=True)
bad = 0


def ok(n, c, m=""):
    global bad
    if not c:
        bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


answers = []
QInputDialog.getText = staticmethod(lambda *a, **k: (answers.pop(0), True))


def draw_and_accept(ed):
    """exec 대신: 화면에 띄우고 마우스로 사각형 → 원점 고정 → 가로 =w · 세로 30 → 확인."""
    ed.resize(1000, 650); ed.show(); QTest.qWaitForWindowExposed(ed)
    cv = ed.canvas; cv.fit()

    def click(x, y, mod=Qt.NoModifier):
        p = cv.to_s(x, y).toPoint(); QTest.mouseMove(cv, p); QTest.mouseClick(cv, Qt.LeftButton, mod, p)
    ed.set_tool("rect"); click(0, 0); click(40, 20)
    ed.set_tool("select")
    click(*ed.sk.pts[0]); ed.c_fix()
    L = ed.sk.lines
    mid = lambda li: [(ed.sk.pts[L[li][0]][k] + ed.sk.pts[L[li][1]][k]) / 2 for k in (0, 1)]
    click(*mid(0)); answers[:] = ["=w"]; ed.c_dimension()
    click(*mid(1)); answers[:] = ["30"]; ed.c_dimension()
    ed.grab().save(os.path.join(out, "5_in_app.png"))
    return QDialog.Accepted


SU.SketchEditor.exec = draw_and_accept

doc = M.new_doc(); doc["params"] = [{"name": "w", "expr": "60"}]
part = doc["parts"][0]
env, _ = M.eval_params(doc)
f = M.new_feature(part, "sketch", plane="XY")
ed = SU.SketchEditor(None, f["params"].get("sk") or {}, "XY 평면", background=[], env=env)   # 앱과 같은 인자
okd = ed.exec() == QDialog.Accepted
f["params"]["sk"] = ed.result_dict()
sk = f["params"]["sk"]
ok("스케치 열고 확인", okd and len(sk["lines"]) == 4, f"lines={len(sk['lines'])}")
ok("식 치수 =w 가 문서에 남음", any(c[0] == "length" and c[-1] == "=w" for c in sk["cons"]))
M.new_feature(part, "pad", sketch=f["id"])
built = M.rebuild_doc(doc)[0]
bb = built[0][0].val().BoundingBox()
ok("[돌출]로 입체 생성 60 x 30", abs(bb.xlen - 60) < 1e-3 and abs(bb.ylen - 30) < 1e-3, f"{bb.xlen:.3f} x {bb.ylen:.3f}")
doc["params"][0]["expr"] = "80"
bb = M.rebuild_doc(doc)[0][0][0].val().BoundingBox()
ok("파라미터 w 60→80 → 입체 가로 80", abs(bb.xlen - 80) < 1e-3, f"{bb.xlen:.3f}")
print("결과:", "모두 통과" if bad == 0 else f"{bad}개 실패", flush=True)
sys.exit(1 if bad else 0)
