# 스케치 화면 자가시험 — 마우스를 흉내 내 그리고, 구속 · 치수 · 끌기 · 지우기 · 저장 모양을 확인한다 (주철민)
# 실행: engine/venv/Scripts/python.exe src/selftest_sketch_ui.py [캡처 폴더]
import sys, os, math
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"))  # 화면 밖에서도 한글 글꼴
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QInputDialog
from PySide6.QtCore import Qt, QPointF, QPoint
from PySide6.QtTest import QTest
import hutia_sketch_ui as SU
from hutia_sketch import Sketch

app = QApplication.instance() or QApplication(sys.argv)
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out", "sketch_ui")
os.makedirs(out, exist_ok=True)
bad = 0


def ok(n, c, m=""):
    global bad
    if not c:
        bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


answers = []
QInputDialog.getText = staticmethod(lambda *a, **k: (answers.pop(0), True))   # 값 묻는 창 대신 정해 둔 답


def ed_new(d=None, **kw):
    e = SU.SketchEditor(None, d or {}, "XY", **kw)
    e.resize(1080, 700); e.show(); QTest.qWaitForWindowExposed(e)
    cv = e.canvas; cv.scale = 4.0; cv.off = QPointF(cv.width() / 2, cv.height() / 2)
    return e


def click(e, x, y, btn=Qt.LeftButton, mod=Qt.NoModifier):
    p = e.canvas.to_s(x, y).toPoint()
    QTest.mouseMove(e.canvas, p); QTest.mouseClick(e.canvas, btn, mod, p)


def shot(e, name):
    app.setFont(__import__("PySide6.QtGui", fromlist=["QFont"]).QFont("Malgun Gothic", 9))
    e.grab().save(os.path.join(out, name))


# 1) 선 도구로 삐뚤게 사각형을 이어 그리고 닫기 → 수평·수직이 저절로, 끝점 공유
e = ed_new()
e.set_tool("line")
for x, y in [(0, 0), (40, 0.5), (41, 25), (0.4, 24), (0, 0)]:
    click(e, x, y)
sk = e.sk
ok("선 4개 · 점 4개(끝점 공유)", len(sk.lines) == 4 and len(sk.pts) == 4, f"lines={len(sk.lines)} pts={len(sk.pts)}")
ok("수평·수직 저절로", sum(c[0] in ("horizontal", "vertical") for c in sk.cons) == 4, str([c[0] for c in sk.cons]))
ok("닫히면 그리기 끝", e.canvas.chain == [])

# 2) 원점 고정 + 치수 두 개 → 완전 구속
def mid_line(e, li):
    a, b = e.sk.lines[li]; return ((e.sk.pts[a][0] + e.sk.pts[b][0]) / 2, (e.sk.pts[a][1] + e.sk.pts[b][1]) / 2)
e.set_tool("select")
click(e, *e.sk.pts[0]); e.c_fix()
click(e, *mid_line(e, 0)); answers[:] = ["50"]; e.c_dimension()
click(e, *mid_line(e, 1)); answers[:] = ["30"]; e.c_dimension()
P = e.sk.pts; o = P[0]
far = max(P, key=lambda p: p[0] + p[1])
ok("치수대로 50 x 30", abs(far[0] - o[0] - 50) < 1e-5 and abs(far[1] - o[1] - 30) < 1e-5, f"{far} - {o}")
ok("완전 구속(자유도 0)", e.dof_now == 0, f"dof={e.dof_now}")
shot(e, "1_rect_full.png")

# 3) 식 치수: env 로 =w*2
e2 = ed_new(env={"w": 20.0})
e2.set_tool("line"); click(e2, 0, 0); click(e2, 30, 0.2); click(e2, 30, 0.2, Qt.RightButton)
e2.set_tool("select"); click(e2, 15, 0.1); answers[:] = ["=w*2"]; e2.c_dimension()
d = e2.result_dict()
L = [c for c in d["cons"] if c[0] == "length"]
ok("식 치수는 글자로 저장, 값은 40", L and L[0][-1] == "=w*2" and abs(math.dist(*[e2.sk.pts[i] for i in e2.sk.lines[0]]) - 40) < 1e-5, str(L))
back = Sketch.from_dict(d, env=lambda s: 20.0 * 2 if s == "=w*2" else float(s))
ok("저장 모양을 계산기가 다시 읽음", abs(back.cons[-1][-1] - 40) < 1e-9)

# 4) 원 + 지름 + 동심, 호
e3 = ed_new()
e3.set_tool("circle"); click(e3, 0, 0); click(e3, 30, 0)
e3.set_tool("circle"); click(e3, 2, 1); click(e3, 12, 1)
e3.set_tool("select"); click(e3, 30, 0); click(e3, 12, 1, mod=Qt.ShiftModifier); e3.c_two("concentric", "cc")
c0, c1 = e3.sk.circles
ok("동심", math.dist(e3.sk.pts[c0[0]], e3.sk.pts[c1[0]]) < 1e-6)
click(e3, e3.sk.pts[c0[0]][0] + c0[1], e3.sk.pts[c0[0]][1]); answers[:] = ["110"]; e3.c_dimension()
ok("지름 110", abs(e3.sk.circles[0][1] - 55) < 1e-6, f"r={e3.sk.circles[0][1]}")
e3.set_tool("arc"); click(e3, 80, 0); click(e3, 100, 0); click(e3, 80, 20)
ok("호(원 + 끝점 2)", len(e3.sk.arcs) == 1 and abs(math.dist(e3.sk.pts[e3.sk.arcs[0][2]], (80, 0)) - 20) < 1e-6)
e3.canvas.fit(); shot(e3, "2_circles_arc.png")

# 5) 끌기: 구속을 지키며 따라옴(가로 50 고정이라 세로만 바뀜 — 1번 사각형에서 세로 치수를 지우고 끈다)
row = next(i for i, c in enumerate(e.sk.cons) if c[0] == "length" and abs(c[-1] - 30) < 1e-9)
e.cons_list.setCurrentRow(row); e.delete_constraint()
ok("세로 치수 지우면 자유도 1", e.dof_now == 1, f"dof={e.dof_now}")
far_i = max(range(len(e.sk.pts)), key=lambda i: e.sk.pts[i][0] + e.sk.pts[i][1])
p0 = e.canvas.to_s(*e.sk.pts[far_i]).toPoint()
QTest.mousePress(e.canvas, Qt.LeftButton, Qt.NoModifier, p0)
for k in range(1, 6):
    QTest.mouseMove(e.canvas, e.canvas.to_s(o[0] + 50, o[1] + 30 + 4 * k).toPoint())
QTest.mouseRelease(e.canvas, Qt.LeftButton, Qt.NoModifier, e.canvas.to_s(o[0] + 50, o[1] + 50).toPoint())
fp = e.sk.pts[far_i]
ok("끌기: 높이만 따라오고 가로 50 유지", abs(fp[0] - o[0] - 50) < 1e-4 and abs(fp[1] - o[1] - 50) < 1.0, f"{fp}")
hs = [c for c in e.sk.cons if c[0] == "horizontal"]
ok("끈 뒤에도 수평 유지", all(abs(e.sk.pts[e.sk.lines[c[1]][0]][1] - e.sk.pts[e.sk.lines[c[1]][1]][1]) < 1e-5 for c in hs))
shot(e, "3_dragged.png")

# 6) 어긋나는 구속은 넣지 않음
n = len(e.sk.cons)
click(e, *mid_line(e, 0)); click(e, *mid_line(e, 2), mod=Qt.ShiftModifier); e.c_two("perpendicular", "ll")
ok("평행한 두 선에 직각 → 거절", len(e.sk.cons) == n)

# 7) 지우기: 선 하나 지우면 그 선의 구속도 사라지고 번호가 맞게 당겨짐
click(e, *mid_line(e, 3)); e.delete_selected()
ok("선 지우기", len(e.sk.lines) == 3 and all(c[1] < 3 for c in e.sk.cons if SU.SCHEMA[c[0]][0] == "l"), f"{e.sk.cons}")
e.undo()
ok("되돌리기", len(e.sk.lines) == 4)

# 8) 바탕선(면 위 스케치)과 빈 스케치 열기
e4 = ed_new(background=[(-10, -10, 60, -10), (60, -10, 60, 40)])
ok("빈 스케치 + 바탕선", e4.result_dict()["pts"] == [] and len(e4.bg) == 2)
shot(e4, "4_background.png")

print("결과:", "모두 통과" if bad == 0 else f"{bad}개 실패", flush=True)
sys.exit(1 if bad else 0)
