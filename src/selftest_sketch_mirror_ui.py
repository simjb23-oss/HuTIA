# 스케치 화면 미러 · 직선 패턴 · 원형 패턴 단추 시험(주철민) — engine/venv/Scripts/python.exe -I -X utf8 src/selftest_sketch_mirror_ui.py [결과 폴더]
# 계산(Sketch.mirror/pattern_*)은 selftest_sketch_pattern 이 본다. 여기서는 단추 → 고른 것 → 구속 · 식 칸 · 되돌리기 · 완전 구속 색이 맞는지.
import sys, os, math
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QInputDialog
from PySide6.QtTest import QTest
import hutia_sketch_ui as SU
from hutia_sketch import Sketch

app = QApplication.instance() or QApplication(sys.argv)
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out", "sketch_mirror_ui")
os.makedirs(out, exist_ok=True)
bad = 0


def ok(n, c, m=""):
    global bad
    if not c:
        bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


answers = []
QInputDialog.getText = staticmethod(lambda *a, **k: (answers.pop(0), True))


def editor(sk):
    e = SU.SketchEditor(None, sk.to_dict(), "XY")
    e.resize(1080, 700); e.show(); QTest.qWaitForWindowExposed(e)
    return e


# ── 미러: 반쪽 윤곽(ㄱ 두 선) + 세로 축 → 대칭 복사, 축 위 점은 같이 써서 닫힌다 ──
sk = Sketch()
a, b, c = sk.point(0, 0), sk.point(20, 0), sk.point(20, 30)
l0 = sk.line_pts(a, b); l1 = sk.line_pts(b, c)
top = sk.point(0, 30); l2 = sk.line_pts(c, top)
ax0, ax1 = sk.point(0, -5), sk.point(0, 40); axis = sk.line_pts(ax0, ax1)
e = editor(sk)
n_lines, n_cons, n_ex = len(e.sk.lines), len(e.sk.cons), len(e.exprs)
e.sel = [("l", l0), ("l", l1), ("l", l2), ("l", axis)]
e.mirror_selected()
ok("미러: 선 3개 복사", len(e.sk.lines) == n_lines + 3, len(e.sk.lines) - n_lines)
ok("미러: 식 칸 = 구속 수(어긋나지 않음)", len(e.exprs) == len(e.sk.cons), (len(e.exprs), len(e.sk.cons)))
sym = [k for k in e.sk.cons[n_cons:] if k[0] == "symmetric"]
ok("미러: 대칭 구속이 걸림", len(sym) >= 1, len(sym))
xs = sorted(round(p[0], 6) for p in e.sk.pts)
ok("미러: 복사 점은 x 가 뒤집힘(-20 생김)", -20.0 in xs, xs)
ok("미러: 축 위 점(0,0)(0,30)은 새로 안 만듦", sum(1 for p in e.sk.pts if abs(p[0]) < 1e-9 and abs(p[1]) < 1e-9) == 1)
# 원본을 끌면 복사본이 따라온다(구속)
e.sk.fix(ax0); e.sk.fix(ax1); e.sk.fix(a); e.sk.drag(b, 25.0, 0.0)   # 축을 고정하지 않으면 풀이가 축을 돌려 버린다(덜 구속)
ok("미러: 원본 점 옮기면 복사도 (-25, 0)", any(abs(p[0] + 25) < 1e-4 and abs(p[1]) < 1e-4 for p in e.sk.pts))
e.undo()
ok("미러: 되돌리기 Ctrl+Z 로 복사 전으로", len(e.sk.lines) == n_lines, len(e.sk.lines))
e.grab().save(os.path.join(out, "01_mirror.png"))

# 축만 고르면 안내만
e.sel = [("l", axis)]; e.mirror_selected()
ok("미러: 축만 고르면 아무것도 안 만듦", len(e.sk.lines) == n_lines)
e.close()

# ── 직선 패턴: 원 하나 → 가로 15 간격 4개 ──
sk = Sketch(); cc = sk.circle(0, 0, 3)
e = editor(sk)
e.sel = [("c", cc)]; answers[:] = ["4", "15", "0"]; e.pattern_linear_selected()
ok("직선 패턴: 원 4개(원본 포함)", len(e.sk.circles) == 4, len(e.sk.circles))
cx = sorted(round(e.sk.pts[ci][0], 6) for ci, _ in e.sk.circles)
ok("직선 패턴: 중심 x = 0 15 30 45", cx == [0, 15, 30, 45], cx)
ok("직선 패턴: 같은 반지름 구속 3개", sum(1 for k in e.sk.cons if k[0] == "equal_radius") == 3)
ok("직선 패턴: 식 칸 = 구속 수", len(e.exprs) == len(e.sk.cons))
e.grab().save(os.path.join(out, "02_linear.png"))
e.close()

# ── 원형 패턴: 선 하나 + 중심 점 → 6개 고르게 ──
sk = Sketch(); o = sk.point(0, 0); fx = sk.line(10, 0, 20, 0)
e = editor(sk)
e.sel = [("l", fx), ("p", o)]; answers[:] = ["6", "360"]; e.pattern_circular_selected()
ok("원형 패턴: 선 6개", len(e.sk.lines) == 6, len(e.sk.lines))
ang = sorted(round(math.degrees(math.atan2(e.sk.pts[l[1]][1], e.sk.pts[l[1]][0])) % 360) for l in e.sk.lines)
ok("원형 패턴: 끝점 각도 0 60 … 300", ang == [0, 60, 120, 180, 240, 300], ang)
ok("원형 패턴: 돌림 구속", sum(1 for k in e.sk.cons if k[0] == "rotated") >= 5)
e.sel = [("l", fx)]; n0 = len(e.sk.lines); answers[:] = []; e.pattern_circular_selected()
ok("원형 패턴: 중심 점 없으면 안 만듦", len(e.sk.lines) == n0)
e.grab().save(os.path.join(out, "03_circular.png"))
e.close()

# ── 완전 구속 표시: 미러한 뒤에도 analyze 가 상태를 낸다(덜 · 완전 · 넘침) ──
sk = Sketch()
a, b = sk.point(0, 0), sk.point(20, 0); l0 = sk.line_pts(a, b)
ax = sk.line(0, -5, 0, 5)
sk.fix(a); sk.fix(sk.lines[ax][0]); sk.fix(sk.lines[ax][1])
sk.add("horizontal", l0); sk.add("length", l0, 20.0)
st0 = sk.analyze()["state"]
sk.mirror([("l", l0)], ax)
st1 = sk.analyze()["state"]
ok("완전 구속: 원본이 완전이면 미러 뒤에도 완전", st0 == "full" and st1 == "full", (st0, st1))
e = editor(sk)
ok("완전 구속: 편집기에 열어도 완전(초록 색 칸)", e.sk.analyze()["state"] == "full")
e.grab().save(os.path.join(out, "04_full.png")); e.close()

print("결과 폴더", os.path.abspath(out))
print("모두 통과" if not bad else f"실패 {bad}개")
sys.exit(1 if bad else 0)
