# 스케치 화면 축선 단추 시험 — 그리기 · 고른 선을 축선으로 · 지울 때 번호 맞춤 · 되돌리기 · 결과 dict · 점쇄선 (김춘배 2026-12-11)
# 실행: python src/uitest_sketch_axis.py
import sys, os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt, QPointF
from PySide6.QtTest import QTest
import hutia_sketch_ui as SU
import hutia_sketch_axis as AX
import hutia_sketch_axis_ui as AXU
from hutia_sketch import Sketch

app = QApplication.instance() or QApplication(sys.argv)
bad = 0


def ok(n, c, m=""):
    global bad
    if not c:
        bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


def ed_new(d=None, cls=SU.SketchEditor):
    e = cls(None, d or {}, "XY")
    e.resize(1080, 700); e.show(); QTest.qWaitForWindowExposed(e)
    cv = e.canvas; cv.scale = 4.0; cv.off = QPointF(cv.width() / 2, cv.height() / 2)
    return e


def click(e, x, y):
    p = e.canvas.to_s(x, y).toPoint()
    QTest.mouseMove(e.canvas, p); QTest.mouseClick(e.canvas, Qt.LeftButton, Qt.NoModifier, p)


def L_shape():
    """사각형 윤곽(선 0~3) + 축선이 될 선 4(세로, x=-10)."""
    sk = Sketch()
    P = [sk.point(*q) for q in ((0, 0), (20, 0), (20, 30), (0, 30))]
    for k in range(4):
        sk.line_pts(P[k], P[(k + 1) % 4])
    sk.line(-10, -5, -10, 40)
    return sk


# 1. 단추가 붙었나
e = ed_new()
ok("단추 두 개", set(getattr(e, "axis_btns", {})) == {"draw", "toggle"})
ok("그리기 단추가 도구 묶음에", e.axis_btns["draw"] in e.tool_btns.buttons())

# 2. 축선 그리기(세로 → 자동 수직)
e.axis_btns["draw"].click()
ok("도구 = axis", e.canvas.tool == "axis" and e.axis_btns["draw"].isChecked())
click(e, -10, -5); click(e, -10, 40)
ok("축선 1개", AX.axes_of(e.sk) == [0], str(AX.axes_of(e.sk)))
ok("자동 수직 구속", ("vertical", 0) in [tuple(c) for c in e.sk.cons])
img = e.canvas.grab(); ok("그리기 오류 없음(점쇄선)", not img.isNull())
d = e.result_dict(); ok("결과 dict 에 axes", d.get("axes") == [0], str(d.get("axes")))
e.undo(); ok("되돌리면 축선도 빠짐", AX.axes_of(e.sk) == [] and len(e.sk.lines) == 0)
e.close()

# 3. 고른 선을 축선으로 / 되돌리기
e = ed_new(L_shape().to_dict())
e.sel = [("l", 4)]; e.axis_btns["toggle"].click()
ok("선 4 → 축선", AX.axes_of(e.sk) == [4])
e.sel = [("l", 4)]; e.axis_btns["toggle"].click()
ok("다시 누르면 보통 선", AX.axes_of(e.sk) == [])
e.undo(); ok("되돌리기로 축선 복구", AX.axes_of(e.sk) == [4], str(AX.axes_of(e.sk)))

# 4. 앞 번호 선을 지우면 축선 번호가 당겨짐
e.sel = [("l", 1)]; e.delete_selected()
ok("선 1 지우고 축선 4 → 3", AX.axes_of(e.sk) == [3], str(AX.axes_of(e.sk)))
a, b = e.sk.lines[3]
ok("당긴 번호가 같은 선(x=-10)", abs(e.sk.pts[a][0] + 10) < 1e-6 and abs(e.sk.pts[b][0] + 10) < 1e-6)
e.undo(); ok("되돌리면 축선 4", AX.axes_of(e.sk) == [4])

# 5. 점을 지워 선이 따라 지워져도 맞춤
e.sel = [("p", 0)]; e.delete_selected()   # 점 0 → 선 0 · 3 이 같이 지워짐
ok("점 0 지우고 축선 4 → 2", AX.axes_of(e.sk) == [2], str((AX.axes_of(e.sk), len(e.sk.lines))))
e.undo()

# 6. 축선 자체를 지우면 목록에서 빠짐
e.sel = [("l", 4)]; e.delete_selected()
ok("축선 지우면 axes 비움", AX.axes_of(e.sk) == [] and len(e.sk.lines) == 4)
e.undo()

# 7. 빠른 자르기(_remove 를 거침) 뒤에도 축선 유지
e.set_tool("trim"); click(e, 10, 0)   # 아래 변을 통째로(만나는 데 없음 → 지움) 또는 자름
ax = AX.axes_of(e.sk)
ok("자른 뒤에도 축선 1개 · 같은 선", len(ax) == 1 and abs(e.sk.pts[e.sk.lines[ax[0]][0]][0] + 10) < 1e-6, str(ax))
e.close()

# 8. 구속 화면(CstSketchEditor)도 같은 단추
try:
    import hutia_sketch_cst_ui as CU
    c = ed_new(L_shape().to_dict(), cls=CU.CstSketchEditor)
    ok("구속 화면에도 단추", hasattr(c, "axis_btns"))
    c.sel = [("l", 4)]; c.axis_btns["toggle"].click(); c.sel = [("l", 0)]; c.delete_selected()
    ok("구속 화면 지우기 번호 맞춤", AX.axes_of(c.sk) == [3], str(AX.axes_of(c.sk)))
    ok("구속 화면 결과 dict", c.result_dict().get("axes") == [3])
    c.close()
except ImportError as ex:
    ok("구속 화면 불러오기", False, str(ex))

print("FAIL", bad) if bad else print("ALL OK")
sys.exit(1 if bad else 0)
