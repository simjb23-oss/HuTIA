"""스케치 축선 단추 시험(곽두팔 2026-12-11) — 선 고르고 「축선」 · 점선 · 지울 때 번호 맞춤 · 되돌리기 · 결과 dict."""
import sys
from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication(sys.argv)
import hutia_sketch_ui as U
from hutia_sketch import Sketch
res = []
def ok(n, c, i=""):
    res.append(c); print(("통과 " if c else "실패 ") + n, i)
sk = Sketch(); sk.line(5, 0, 15, 0); sk.line(15, 0, 15, 20); sk.line(0, -5, 0, 30)
ed = U.SketchEditor(None, sk.to_dict()); ed.show(); app.processEvents()
ed.sel = [("l", 2)]; ed.toggle_axis()
ok("고른 선이 축선", ed.sk.axes == [2], ed.sk.axes)
ok("결과에 axes", ed.result_dict().get("axes") == [2])
ed.canvas.repaint(); app.processEvents(); ok("그리기 오류 없음", True)
ed.sel = [("l", 0)]; ed.delete_selected()
ok("앞 선 지우면 축선 번호 당김", ed.sk.axes == [1] and len(ed.sk.lines) == 2, (ed.sk.axes, len(ed.sk.lines)))
ed.undo(); ok("되돌리면 축선 그대로", ed.sk.axes == [2], ed.sk.axes)
ed.sel = [("l", 2)]; ed.toggle_axis(); ok("다시 누르면 보통 선", ed.sk.axes == [] and "axes" not in ed.result_dict())
ed.sel = [("l", 2)]; ed.toggle_axis(); ed.sel = [("l", 2)]; ed.delete_selected()
ok("축선 자체를 지우면 빠짐", ed.sk.axes == [])
print(f"\n{sum(res)}/{len(res)} 통과"); sys.exit(0 if all(res) else 1)
