# 스케치 도구 자가시험 — 스플라인 · 오프셋 · 자르기 · 늘이기 (주철민)
# 실행: engine/venv/Scripts/python.exe src/selftest_sketch_tools.py [캡처 폴더]
import sys, os, math
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QInputDialog
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QFont
from PySide6.QtTest import QTest
import hutia_sketch_ui as SU
from hutia_sketch import Sketch

app = QApplication.instance() or QApplication(sys.argv)
app.setFont(QFont("Malgun Gothic", 9))   # 창을 만들기 전에 — 화면 없이 찍을 때도 한글 단추가 안 깨지게
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out", "sketch_ui")
os.makedirs(out, exist_ok=True)
bad = 0


def ok(n, c, m=""):
    global bad
    if not c:
        bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


answers = []
QInputDialog.getText = staticmethod(lambda *a, **k: (answers.pop(0), True))


def ed_new(d=None, **kw):
    e = SU.SketchEditor(None, d or {}, "XY", **kw)
    e.resize(1080, 760); e.show(); QTest.qWaitForWindowExposed(e)
    cv = e.canvas; cv.scale = 4.0; cv.off = QPointF(cv.width() / 2, cv.height() / 2)
    return e


def click(e, x, y, btn=Qt.LeftButton, mod=Qt.NoModifier):
    p = e.canvas.to_s(x, y).toPoint()
    QTest.mouseMove(e.canvas, p); QTest.mouseClick(e.canvas, btn, mod, p)


def shot(e, name):
    app.setFont(QFont("Malgun Gothic", 9)); e.grab().save(os.path.join(out, name))


def line(e, a, b):
    e.set_tool("line"); click(e, *a); click(e, *b); click(e, *b, Qt.RightButton)


def bbox(sk, ids):
    P = [sk.pts[p] for li in ids for p in sk.lines[li]]
    return (min(p[0] for p in P), min(p[1] for p in P), max(p[0] for p in P), max(p[1] for p in P))


near = lambda a, b, t=1e-4: all(near(x, y, t) if isinstance(x, (tuple, list)) else abs(x - y) < t for x, y in zip(a, b))

# 1) 스플라인: 점 3개 → 열린 곡선, 4개 + 첫 점 → 닫힌 곡선
e = ed_new()
e.set_tool("spline")
for p in [(-40, 0), (-25, 15), (-10, 0)]:
    click(e, *p)
click(e, -10, 0, Qt.RightButton)
sk = e.sk
ok("열린 스플라인(점 3)", len(sk.splines) == 1 and len(sk.splines[0]) == 3 and e.canvas.chain == [], str(sk.splines))
sm = sk.spline_samples(0)
ok("곡선이 점을 지나고 매끈함", near(sm[0], (-40, 0)) and near(sm[-1], (-10, 0)) and any(near(q, (-25, 15)) for q in sm) and len(sm) > 20)
for p in [(10, -10), (40, -12), (45, 15), (12, 18), (10, -10)]:
    click(e, *p)
ok("첫 점을 다시 누르면 닫힌 스플라인", len(sk.splines) == 2 and sk.splines[1][0] == sk.splines[1][-1] and len(sk.splines[1]) == 5, str(sk.splines))
cv_default = sk.curves(); cv_sp = sk.curves(splines=True)
ok("curves() 기본은 선 조각만(철중 님 코드 그대로 돌아감)", all(c[0] == "line" for c in cv_default) and len(cv_default) > 40)
ok("curves(splines=True) 는 곡선 그대로", [c[0] for c in cv_sp] == ["spline", "spline"] and cv_sp[1][2] is True and len(cv_sp[1][1]) == 4)
d = e.result_dict(); back = Sketch.from_dict(d)
ok("저장 · 다시 읽기", back.splines == sk.splines and "splines" in d)
# 점 끌기 → 곡선이 따라옴
e.set_tool("select")
pi = sk.splines[0][1]; p0 = e.canvas.to_s(*sk.pts[pi]).toPoint()
QTest.mousePress(e.canvas, Qt.LeftButton, Qt.NoModifier, p0)
QTest.mouseMove(e.canvas, e.canvas.to_s(-25, 25).toPoint())
QTest.mouseRelease(e.canvas, Qt.LeftButton, Qt.NoModifier, e.canvas.to_s(-25, 25).toPoint())
ok("스플라인 점 끌기", abs(e.sk.pts[pi][1] - 25) < 0.5 and any(abs(q[1] - 25) < 0.5 for q in e.sk.spline_samples(0)), str(e.sk.pts[pi]))
# 닫힌 스플라인 오프셋(바깥 +3)
e.select(("s", 1)); answers[:] = ["3"]; e.offset_selected()
sk = e.sk
cx = sum(sk.pts[p][0] for p in sk.splines[1][:-1]) / 4; cy = sum(sk.pts[p][1] for p in sk.splines[1][:-1]) / 4
r_in = [math.hypot(sk.pts[p][0] - cx, sk.pts[p][1] - cy) for p in sk.splines[1][:-1]]
r_out = [math.hypot(sk.pts[p][0] - cx, sk.pts[p][1] - cy) for p in sk.splines[2][:-1]]
ok("스플라인 오프셋은 바깥으로", len(sk.splines) == 3 and sk.splines[2][0] == sk.splines[2][-1] and all(o > i + 2 for i, o in zip(r_in, r_out)), f"{r_in} → {r_out}")
e.canvas.fit(); shot(e, "5_spline_offset.png")
# 스플라인 지우기
e.select(("s", 0)); e.delete_selected()
ok("스플라인 지우기(점도 같이)", len(e.sk.splines) == 2 and len(e.sk.pts) == 8, f"pts={len(e.sk.pts)}")

# 2) 사각형 오프셋: 모서리가 맞고, 거리 구속 값을 고치면 그쪽 변만 따라옴
e = ed_new()
e.set_tool("rect"); click(e, 0, 0); click(e, 40, 20); e.sk.fixed |= {0, 1, 2, 3}   # 원래 사각형은 고정(오프셋 쪽만 움직이게)
e.set_tool("select")
for k, p in enumerate([(20, 0), (40, 10), (20, 20), (0, 10)]):
    click(e, *p, mod=Qt.ShiftModifier if k else Qt.NoModifier)
answers[:] = ["5"]; e.offset_selected()
sk = e.sk
ok("사각형 오프셋 → 선 8 · 점 8", len(sk.lines) == 8 and len(sk.pts) == 8, f"lines={len(sk.lines)} pts={len(sk.pts)}")
ok("바깥으로 5 (모서리 맞음)", near(bbox(sk, range(4, 8)), (-5, -5, 45, 25)), str(bbox(sk, range(4, 8))))
row = next(i for i, c in enumerate(sk.cons) if c[0] == "line_dist" and c[1] == 1)   # 오른쪽 변
e.cons_list.setCurrentRow(row); answers[:] = ["8"]; e.edit_value(e.cons_list.currentItem())
ok("선 사이 거리 5→8: 오른쪽만 45→48", near(bbox(e.sk, range(4, 8)), (-5, -5, 48, 25)), str(bbox(e.sk, range(4, 8))))
shot(e, "6_rect_offset.png")

# 3) 원 오프셋: 반지름 차 구속 — 원 지름을 바꾸면 따라옴
e = ed_new()
e.set_tool("circle"); click(e, 0, 0); click(e, 10, 0)
e.set_tool("select"); click(e, 10, 0.3); answers[:] = ["5"]; e.offset_selected()
ok("원 오프셋 r 10→15, 같은 중심", len(e.sk.circles) == 2 and e.sk.circles[1][0] == e.sk.circles[0][0] and abs(e.sk.circles[1][1] - 15) < 1e-6)
click(e, 10, 0.3); answers[:] = ["30"]; e.c_dimension()
ok("원 지름 30 → 오프셋 원 r 20", abs(e.sk.circles[1][1] - 20) < 1e-6, str(e.sk.circles))

# 4) 자르기: 십자에서 오른쪽 토막 → 선이 교점까지 줄고 교점에 묶임
e = ed_new()
line(e, (-20, 0), (20, 0)); line(e, (0, -20), (0, 20))
e.set_tool("trim"); click(e, 12, 0)
sk = e.sk; a, b = sk.lines[0]
ok("끝 토막 자르기 → (-20,0)~(0,0)", len(sk.lines) == 2 and near(sorted([tuple(sk.pts[a]), tuple(sk.pts[b])]), [(-20, 0), (0, 0)]),
   str([sk.pts[a], sk.pts[b]]))
ok("잘린 끝은 세로선 위에 묶임 · 남는 점 없음", any(c[0] == "on_line" and c[2] == 1 for c in sk.cons) and len(sk.pts) == 4, f"{sk.cons} pts={len(sk.pts)}")
e.undo()
ok("되돌리기", near(sorted(tuple(e.sk.pts[p]) for p in e.sk.lines[0]), [(-20, 0), (20, 0)]))
# 가운데 토막: 세로선 2개 사이
e = ed_new()
line(e, (-30, 0), (30, 0)); line(e, (-10, -15), (-10, 15)); line(e, (10, -15), (10, 15))
e.set_tool("trim"); click(e, 0, 0)
sk = e.sk
segs = sorted(sorted((round(sk.pts[a][0], 6), round(sk.pts[b][0], 6))) for a, b in sk.lines if abs(sk.pts[a][1]) < 1e-6 and abs(sk.pts[b][1]) < 1e-6)
ok("가운데 토막 자르기 → 두 선", segs == [[-30, -10], [10, 30]], str(segs))
ok("나눈 두 선은 한 줄 위(수평 유지)", e.dof_now is not None and all(abs(sk.pts[p][1]) < 1e-6 for l in sk.lines[:1] + sk.lines[3:] for p in l))

# 5) 원 자르기 → 호, 호 가운데 자르기 → 호 둘
e = ed_new()
e.set_tool("circle"); click(e, 0, 0); click(e, 20, 0)
line(e, (-30, 0), (30, 0))
e.set_tool("trim"); click(e, 0, -20)   # 아래 반원을 지움
sk = e.sk
ok("원 → 위쪽 반원 호", len(sk.arcs) == 1 and near(sk.pts[sk.arcs[0][1]], (20, 0)) and near(sk.pts[sk.arcs[0][2]], (-20, 0)),
   str([sk.pts[p] for p in sk.arcs[0][1:]]) if sk.arcs else "호 없음")
line(e, (0, -5), (0, 30))
e.set_tool("trim"); click(e, 20 * math.cos(1.2), 20 * math.sin(1.2))   # 세로선 오른쪽 호 토막(0~90도 사이)
sk = e.sk
spans = sorted((round(math.degrees(SU._arc_span(sk, a)[0]) % 360), round(math.degrees(SU._arc_span(sk, a)[1]))) for a in sk.arcs)
ok("호 한쪽 끝 토막 자르기 → 90~180도 호", spans == [(90, 90)], str(spans))
e.set_tool("trim"); click(e, 15, 0)   # 가로선의 오른쪽 토막
ok("잘려 나간 끝점은 남지 않음", len(e.sk.pts) == 7 and all(c[1] < len(e.sk.pts) for c in e.sk.cons if c[0] == "on_line"), f"pts={len(e.sk.pts)}")
e.canvas.fit(); shot(e, "7_trim.png")

# 6) 늘이기: 선 끝을 세로선까지, 호 끝을 선까지
e = ed_new()
line(e, (0, 0), (10, 0)); line(e, (30, -10), (30, 10))
e.set_tool("extend"); click(e, 9, 0)
sk = e.sk
ok("선 늘이기 → (30,0)", near(sk.pts[sk.lines[0][1]], (30, 0)) and any(c[0] == "on_line" for c in sk.cons), str(sk.pts[sk.lines[0][1]]))
click(e, 1, 0)
ok("반대쪽은 만나는 게 없어 그대로", near(sk.pts[sk.lines[0][0]], (0, 0)))
e2 = ed_new()
e2.set_tool("arc"); click(e2, 0, 0); click(e2, 20, 0); click(e2, 0, 20)
line(e2, (-40, -5), (-40, 40)); line(e2, (-25, -5), (-25, 30))
e2.set_tool("extend"); click(e2, 20 * math.cos(1.5), 20 * math.sin(1.5))
sk = e2.sk; end = sk.pts[sk.arcs[0][2]]
ok("호 늘이기 → 가까운 세로선(x=-25 는 안 만남, x=-40 도 안 만남 → 그대로)", near(end, (0, 20)), str(end))
line(e2, (-12, -5), (-12, 40))
e2.set_tool("extend"); click(e2, 20 * math.cos(1.5), 20 * math.sin(1.5))
end = e2.sk.pts[e2.sk.arcs[0][2]]
ok("호 늘이기 → x=-12 선 위 반지름 20", abs(end[0] + 12) < 1e-5 and abs(math.hypot(*end) - 20) < 1e-5 and end[1] > 0, str(end))

# 7) 3D 쪽: 닫힌 스플라인이 닫힌 윤곽이 되는지(철중 님 sketch_wires 그대로)
try:
    import hutia_model as M
    s = Sketch()
    q = [s.point(*p) for p in [(0, 0), (40, -5), (45, 25), (5, 30)]]
    s.splines.append(q + [q[0]])
    closed, opened = M.sketch_wires(s, M.cq.Plane.named("XY"))
    face = M.cq.Face.makeFromWires(closed[0]) if closed else None
    ok("닫힌 스플라인 → 닫힌 윤곽 1개(면적 있음)", len(closed) == 1 and not opened and face.Area() > 800, f"closed={len(closed)} open={len(opened)}")
except Exception as ex:
    ok("닫힌 스플라인 → 닫힌 윤곽", False, repr(ex))

# 8) 스플라인 자르기 · 늘이기
e = ed_new()
e.set_tool("spline")
for p in [(-30, 0), (-15, 12), (0, 0), (15, -12), (30, 0)]:
    click(e, *p)
click(e, 30, 0, Qt.RightButton)
line(e, (-10, -20), (-10, 20)); line(e, (10, -20), (10, 20))
e.set_tool("trim"); click(e, *min(e.sk.spline_samples(0), key=lambda q: abs(q[0]) + 99 * (abs(q[0]) > 1)))
sk = e.sk
ends = sorted([tuple(sk.pts[q[0]]) for q in sk.splines] + [tuple(sk.pts[q[-1]]) for q in sk.splines])
xs = sorted(round(p[0], 4) for p in ends)
ok("스플라인 가운데 자르기 → 곡선 둘(x -30~-10, 10~30)", len(sk.splines) == 2 and xs == [-30, -10, 10, 30], str(xs))
ok("잘린 끝은 세로선 위에 묶임 · 가운데 점은 빠짐", sum(c[0] == "on_line" for c in sk.cons) == 2 and not any(abs(p[0]) < 1e-6 and abs(p[1]) < 1e-6 for p in sk.pts), f"{sk.cons}")
e.set_tool("trim"); click(e, *[q for q in e.sk.spline_samples(1) if q[0] > 20][0])
sk = e.sk
ok("한쪽 끝 자르기 → 남은 곡선 하나는 x 10 에서 끝", len(sk.splines) == 1 or all(max(sk.pts[p][0] for p in q) < 30 - 1e-6 for q in sk.splines[1:]), str([[sk.pts[p] for p in q] for q in sk.splines]))
# 늘이기: 열린 곡선 끝을 세로선까지
e = ed_new()
e.set_tool("spline")
for p in [(0, 0), (10, 5), (20, 0)]:
    click(e, *p)
click(e, 20, 0, Qt.RightButton)
line(e, (40, -30), (40, 30))
e.set_tool("extend"); click(e, *e.sk.spline_samples(0)[-2])
sk = e.sk; endp = sk.pts[sk.splines[0][-1]]
ok("스플라인 늘이기 → x=40 선 위에 새 끝", abs(endp[0] - 40) < 1e-6 and len(sk.splines[0]) == 4 and any(c[0] == "on_line" for c in sk.cons), str(endp))
# 닫힌 곡선 자르기 → 열린 곡선
e = ed_new()
e.set_tool("spline")
for p in [(-20, -20), (20, -20), (20, 20), (-20, 20), (-20, -20)]:
    click(e, *p)
line(e, (-40, 0), (40, 0))
e.set_tool("trim"); click(e, *min(e.sk.spline_samples(0), key=lambda q: q[1]))
sk = e.sk; q = sk.splines[0]
ok("닫힌 곡선 아래 반 자르기 → 위쪽 열린 곡선", len(sk.splines) == 1 and q[0] != q[-1] and all(sk.pts[p][1] > -1e-6 for p in q), str([sk.pts[p] for p in q]))
e.canvas.fit(); shot(e, "8_spline_trim.png")

# 9) 스윕 길 · 로프트 단면 고르기 화면
import hutia_sketch_pick as PK
prof = Sketch()   # 사각형 고리 하나 + 따로 떨어진 원 하나
c4 = [prof.point(*p) for p in [(-5, -5), (5, -5), (5, 5), (-5, 5)]]
for k in range(4):
    prof.line_pts(c4[k], c4[(k + 1) % 4])
prof.circle(30, 0, 4)
path = Sketch()   # L 자 길 + 엉뚱한 선 하나
a, b, c = path.point(0, 0), path.point(0, 60), path.point(40, 100)
path.line_pts(a, b); path.circles.append([path.point(40, 60), 40.0]); path.arcs.append([0, b, c])
path.line(80, 0, 90, 0)
sks = [("F1", "스케치.1", prof), ("F2", "스케치.2", path)]
ok("이어진 선 묶기(chain_of)", sorted(path.chain_of(("l", 0))) == [("c", 0), ("l", 0)] and len(prof.chain_of(("l", 2))) == 4)
d = PK.SweepPicker(None, sks, {"profile": "F1", "path": "F2", "helix": 0.0})
d.show(); QTest.qWaitForWindowExposed(d)
v = d.prof.view; QTest.mouseClick(v, Qt.LeftButton, Qt.NoModifier, v.to_s(5, 0).toPoint())
v2 = d.path.view; QTest.mouseClick(v2, Qt.LeftButton, Qt.NoModifier, v2.to_s(0, 30).toPoint())
r = d.result()
ok("스윕: 사각형 고리 · L 자 길만 골림", sorted(map(tuple, r["profile_edges"])) == [("l", i) for i in range(4)] and sorted(map(tuple, r["path_edges"])) == [("c", 0), ("l", 0)]
   and r["profile"] == "F1" and r["path"] == "F2" and r["helix"] == 0.0, str(r))
d.grab().save(os.path.join(out, "9_sweep_pick.png"))
QTest.mouseClick(v, Qt.LeftButton, Qt.ShiftModifier, v.to_s(5, 0).toPoint())
ok("Shift 로 하나 빼면 열림 → 단면으로 안 받음", not PK.is_closed(prof, d.prof.view.sel))
d.path.combo.setCurrentIndex(0)
ok("나선을 고르면 helix=1, 길 없음", d.result()["helix"] == 1.0 and d.result()["path"] == "")
d.close()
top = Sketch(); top.circle(0, 0, 10)
dl = PK.LoftPicker(None, [("F1", "스케치.1", prof), ("F3", "스케치.3", top)], {"sections": ["F3", "F1"]})
dl.show(); QTest.qWaitForWindowExposed(dl)
dl.lw.setCurrentRow(1)   # F1
QTest.mouseClick(dl.view, Qt.LeftButton, Qt.NoModifier, dl.view.to_s(-5, 0).toPoint())
dl.move(-1)
r = dl.result()
ok("로프트: 순서 바꾸기 · 단면마다 고리", r["sections"] == ["F1", "F3"] and len(r["section_edges"][0]) == 4 and r["section_edges"][1] == [], str(r))
dl.grab().save(os.path.join(out, "10_loft_pick.png"))
dl.close()

# 10) 엔진 쪽 약속: curves(splines=True, only=고른 것) 로 선을 만들면 스윕 · 로프트가 된다(철중 님 붙일 모양 그대로)
try:
    import cadquery as cq

    def wire_of(sk, edges, plane):
        W = lambda p: plane.toWorldCoords((p[0], p[1]))
        es = []
        for c in sk.curves(splines=True, only=edges):
            if c[0] == "line":
                es.append(cq.Edge.makeLine(W(c[1]), W(c[2])))
            elif c[0] == "arc":
                from hutia_sketch import arc_mid
                es.append(cq.Edge.makeThreePointArc(W(c[2]), W(arc_mid(c[1], c[2], c[3])), W(c[3])))
            elif c[0] == "circle":
                es.append(cq.Edge.makeCircle(c[2], W(c[1]), plane.zDir))
            else:
                es.append(cq.Edge.makeSpline([W(p) for p in c[1]], periodic=c[2]))
        return cq.Wire.combine(es, tol=1e-5)[0]
    pw = wire_of(prof, [["l", i] for i in range(4)], cq.Plane.named("XY"))
    tw = wire_of(path, [["l", 0], ["c", 0]], cq.Plane.named("XZ"))
    solid = cq.Solid.sweep(pw, [], tw, True, True)
    ok("고른 사각형 + L 자 길로 스윕 → 입체", solid.isValid() and abs(solid.Volume()) > 100 * 100, f"V={solid.Volume():.0f} (부호는 면 방향, 크기만 봄)")
    sp = Sketch(); q = [sp.point(*p) for p in [(-8, -6), (8, -7), (9, 6), (-7, 8)]]; sp.splines.append(q + [q[0]])
    top_pl = cq.Plane(origin=(0, 0, 30), xDir=(1, 0, 0), normal=(0, 0, 1))
    loft = cq.Solid.makeLoft([wire_of(prof, [["l", i] for i in range(4)], cq.Plane.named("XY")), wire_of(sp, [["s", 0]], top_pl)])
    ok("사각형 → 닫힌 스플라인 로프트 → 입체", loft.isValid() and loft.Volume() > 1000, f"V={loft.Volume():.0f}")
except Exception as ex:
    ok("엔진 쪽 스윕 · 로프트", False, repr(ex))

print("결과:", "모두 통과" if bad == 0 else f"{bad}개 실패", flush=True)
sys.exit(1 if bad else 0)
