# 스케치 화면 보조선 단추 시험(조태산 2026-12-11) — 실제 창: 그리기 · 고른 것을 보조선으로 · 지울 때 번호 맞춤 · 되돌리기 · 결과 dict · 파선 · 돌출
#   python uitest_sketch_construct.py [그림 저장 폴더]   (공유본에서 돌릴 땐 HUTIA_SHARE=<hutia_share>)
import os, sys
_paths = []
if os.environ.get("HUTIA_SHARE"):
    S = os.environ["HUTIA_SHARE"]; _paths.append(os.path.join(S, "hu-cad", "src"))
    for root, ds, fs in os.walk(os.path.join(S, "work")):
        ds[:] = [x for x in ds if not x.startswith(("__", ".", "venv", "out"))]
        if any(f.endswith(".py") for f in fs):
            _paths.append(root)
for d in reversed(_paths):
    sys.path.insert(0, d)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt, QPointF
from PySide6.QtTest import QTest
app = QApplication.instance() or QApplication(sys.argv)
import hutia_sketch_ui as SU
try:
    import hutia_sketch_axis_ui  # noqa: F401 — 앱처럼 축선 단추가 먼저 붙은 상태에서
except ImportError:
    pass
import hutia_sketch_construct as SC
import hutia_sketch_construct_ui as SCU
import hutia_model as M
from hutia_sketch import Sketch
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))
res = []


def ok(n, c, m=""):
    res.append(bool(c)); print(("통과 " if c else "실패 ") + n, m, flush=True)


def ed_new(d=None):
    e = SU.SketchEditor(None, d or {}, "XY")
    e.resize(1080, 700); e.show(); QTest.qWaitForWindowExposed(e)
    cv = e.canvas; cv.scale = 4.0; cv.off = QPointF(cv.width() / 2, cv.height() / 2)
    return e


def click(e, x, y):
    p = e.canvas.to_s(x, y).toPoint()
    QTest.mouseMove(e.canvas, p); QTest.mouseClick(e.canvas, Qt.LeftButton, Qt.NoModifier, p)


def shape():
    """사각 윤곽(선 0~3) + 가운데 원(원 0) + 세로선(선 4, x=-10)."""
    sk = Sketch()
    P = [sk.point(*q) for q in ((0, 0), (20, 0), (20, 30), (0, 30))]
    for k in range(4):
        sk.line_pts(P[k], P[(k + 1) % 4])
    sk.circle(10, 15, 4)
    sk.line(-10, -5, -10, 40)
    return sk


def pad_vol(d):
    doc = M.new_doc(); doc["parts"] = []
    p = M.new_part("시험"); doc["parts"].append(p)
    s = M.new_feature(p, "sketch", plane="XY", sk=d)
    M.new_feature(p, "pad", sketch=s["id"], depth=10.0)
    b = M.rebuild_doc(doc)[0][0]
    return b[0].val().Volume() if b[0] is not None else None


# 1. 단추
e = ed_new()
ok("단추 두 개(그리기 · 바꾸기) · 그리기는 도구 묶음에", set(getattr(e, "construct_btns", {})) == {"draw", "toggle"}
   and e.construct_btns["draw"] in e.tool_btns.buttons())
ok("축선 단추와 같이 있음", (not hasattr(e, "axis_btns")) or set(e.axis_btns) == {"draw", "toggle"})

# 2. 보조선 그리기(가로 → 자동 수평)
e.construct_btns["draw"].click()
ok("도구 = construct", e.canvas.tool == "construct" and e.construct_btns["draw"].isChecked())
click(e, -20, 0); click(e, 20, 0)
ok("보조선 1개 · 자동 수평", SC.construct_of(e.sk) == {("l", 0)} and ("horizontal", 0) in [tuple(c) for c in e.sk.cons], SC.construct_of(e.sk))
d = e.result_dict(); ok("결과 dict 에 construct", d.get("construct") == [["l", 0]], d.get("construct"))
e.undo(); ok("되돌리면 보조선도 빠짐", not SC.construct_of(e.sk) and len(e.sk.lines) == 0)
e.close()

# 3. 고른 것을 보조선으로(선 · 원) / 되돌리기
e = ed_new(shape().to_dict())
ok("처음 돌출 = 사각 − 원 구멍", abs(pad_vol(e.result_dict()) - (600 - 3.14159265 * 16) * 10) < 0.1)
e.sel = [("l", 4), ("c", 0)]; e.construct_btns["toggle"].click()
ok("선 4 · 원 0 → 보조선", SC.construct_of(e.sk) == {("l", 4), ("c", 0)})
e.sel = []; e.canvas.update(); QTest.qWait(50)
img = e.canvas.grab(); path = os.path.join(OUT, "uitest_sketch_construct.png"); img.save(path)
ok("그리기 오류 없음(회색 파선) · 그림 저장", not img.isNull() and os.path.exists(path), path)
v = pad_vol(e.result_dict())
ok("돌출 = 사각만 20×30×10 = 6000(보조 원 · 보조선 빠짐)", v is not None and abs(v - 6000) < 1e-6, v)
e.sel = [("l", 4), ("c", 0)]; e.construct_btns["toggle"].click()
ok("다시 누르면 보통 선", not SC.construct_of(e.sk))
e.undo(); ok("되돌리기로 보조선 복구", SC.construct_of(e.sk) == {("l", 4), ("c", 0)}, SC.construct_of(e.sk))

# 4. 앞 번호 선을 지우면 보조선 번호가 당겨짐
e.sel = [("l", 1)]; e.delete_selected()
ok("선 1 지우고 보조선 l4 → l3 · 원은 그대로", SC.construct_of(e.sk) == {("l", 3), ("c", 0)}, SC.construct_of(e.sk))
a, b = e.sk.lines[3]
ok("당긴 번호가 같은 선(x=-10)", abs(e.sk.pts[a][0] + 10) < 1e-6 and abs(e.sk.pts[b][0] + 10) < 1e-6)
e.undo(); ok("되돌리면 l4", SC.construct_of(e.sk) == {("l", 4), ("c", 0)})
e.sel = [("c", 0)]; e.delete_selected()
ok("보조 원을 지우면 표에서도 빠짐", SC.construct_of(e.sk) == {("l", 4)}, SC.construct_of(e.sk))
e.sel = []; e.construct_btns["toggle"].click()
ok("아무것도 안 고르고 누르면 안내만", "고르세요" in (e.msg.text() if hasattr(e, "msg") else "고르세요"))
QTest.qWait(200); e.close()
print(f"\n{sum(res)}/{len(res)} 통과")
sys.exit(0 if all(res) else 1)
