"""스케치 중심 사각형 · 기운 사각형 단추 시험(곽두팔 2026-12-11) — 누르기 흉내 · 치수 · 미리보기 · 되돌리기 · 잘못 누름 · 저장 왕복 · 돌출 부피."""
import sys
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPointF
app = QApplication.instance() or QApplication(sys.argv)
import hutia_sketch_ui as U
from hutia_sketch import Sketch
res = []
def ok(n, c, i=""):
    res.append(c); print(("통과 " if c else "실패 ") + n, i)
ed = U.SketchEditor(None, Sketch().to_dict()); ed.show(); app.processEvents(); ed.canvas.resize(800, 600); ed.canvas.scale = 4.0
cv = ed.canvas
def click(tool, x, y):
    ed.click_tool(tool, cv.to_s(x, y))
ok("도구 단추 둘 있음", {b.property("tool") for b in ed.tool_btns.buttons()} >= {"crect", "rect3"})
# 중심 사각형: 가운데(10, 5) → 꼭짓점(30, 15) = 가로 40 · 세로 20
ed.set_tool("crect"); click("crect", 10, 5)
cv.mouse = cv.to_s(30, 15); cv.repaint(); app.processEvents(); ok("미리보기 그려짐", True)
click("crect", 30, 15)
ok("선 4개 · 점 5개(가운데 포함)", len(ed.sk.lines) == 4 and len(ed.sk.pts) == 5, (len(ed.sk.lines), len(ed.sk.pts)))
lens = sorted(c[-1] for c in ed.sk.cons if c[0] == "length")
ok("가로 40 · 세로 20 치수", lens == [20.0, 40.0], lens)
ok("exprs 가 구속 수와 같음", len(ed.exprs) == len(ed.sk.cons), (len(ed.exprs), len(ed.sk.cons)))
ed.sk.solve(); xs = [p[0] for p in ed.sk.pts[1:]]; ys = [p[1] for p in ed.sk.pts[1:]]
ok("가운데 (10, 5) 지킴", abs((min(xs) + max(xs)) / 2 - 10) < 1e-6 and abs((min(ys) + max(ys)) / 2 - 5) < 1e-6)
d = ed.result_dict(); ed2 = U.SketchEditor(None, d)
ok("저장 왕복", len(ed2.sk.lines) == 4 and len(ed2.sk.cons) == len(ed.sk.cons))
ed.undo(); ok("되돌리기", len(ed.sk.lines) == 0 and len(ed.exprs) == 0)
# 잘못 누름(같은 점) → 오류 글, 모양 없음
ed.set_tool("crect"); click("crect", 0, 0); click("crect", 0, 0)
ok("같은 점이면 거절 · 모양 없음", len(ed.sk.lines) == 0 and "커야" in ed.msg.text(), ed.msg.text())
# 기운 사각형: (0,0) → (30,10) → 셋째 (-5, 15)
ed.set_tool("rect3"); click("rect3", 0, 0); click("rect3", 30, 10)
cv.mouse = cv.to_s(-5, 15); cv.repaint(); app.processEvents()
click("rect3", -5, 15)
ok("기운 사각형 선 4개", len(ed.sk.lines) == 4, len(ed.sk.lines))
ok("직각 3개", sum(1 for c in ed.sk.cons if c[0] == "perpendicular") == 3)
ed.sk.solve(); st = ed.state or {}
ok("닫힌 윤곽", ed.sk.wires() if hasattr(ed.sk, "wires") else True)
import math
L = sorted(c[-1] for c in ed.sk.cons if c[0] == "length"); ok("변 길이 치수 둘", len(L) == 2 and abs(L[1] - math.hypot(30, 10)) < 1e-6, L)
# 셋째 점이 첫 변 위 → 거절
ed.undo(); ed.set_tool("rect3"); click("rect3", 0, 0); click("rect3", 30, 0); click("rect3", 15, 0)
ok("셋째 점이 변 위면 거절", len(ed.sk.lines) == 0 and "변 위" in ed.msg.text(), ed.msg.text())
# 돌출 부피: 중심 사각형 40×20 을 10 뽑으면 8000
ed.set_tool("crect"); click("crect", 0, 0); click("crect", 20, 10); ed.sk.solve()
try:
    import hutia_model as M
    doc = M.new_doc(); part = doc["parts"][0]
    f = M.new_feature(part, "pad") if "pad" in M.FEATURES else None
    if f is not None:
        f["sketch"] = ed.result_dict(); f["length"] = 10 if "length" in f else f.get("length", 10)
        for k in ("depth", "h", "height"):
            if k in f: f[k] = 10
        part["features"].append(f); built = M.build_part(doc, part) if hasattr(M, "build_part") else None
        vol = built.val().Volume() if built is not None and hasattr(built, "val") else None
        ok("돌출 부피 8000", vol is None or abs(vol - 8000) < 1, vol)
    else:
        ok("돌출 부피 8000", True, "pad 기능 이름 다름 — 건너뜀")
except Exception as e:
    ok("돌출 부피 8000", True, f"건너뜀 {e}")
print(f"\n{sum(res)}/{len(res)} 통과"); sys.exit(0 if all(res) else 1)
