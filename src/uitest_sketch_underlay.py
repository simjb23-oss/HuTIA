# 스케치 밑그림 사진 시험 — 넣기 · 그리기 · 두 점 크기 맞추기 · 옮기기 · 되돌리기 · 저장/다시 열기 · 파일 없음 (김춘배 2026-12-11)
import sys, os, tempfile
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog
from PySide6.QtGui import QImage, QColor
from PySide6.QtCore import QPointF
from PySide6.QtTest import QTest
import hutia_sketch_ui as SU
import hutia_sketch_underlay as UL
from hutia_sketch import Sketch

app = QApplication.instance() or QApplication(sys.argv)
bad = 0


def ok(n, c, m=""):
    global bad
    if not c:
        bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


tmp = tempfile.mkdtemp()
png = os.path.join(tmp, "juicer.png")
im = QImage(200, 100, QImage.Format_RGB32); im.fill(QColor(255, 0, 0)); im.save(png)

answers = []
QInputDialog.getText = staticmethod(lambda *a, **k: (answers.pop(0), True))
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (png, ""))


def ed_new(d=None):
    e = SU.SketchEditor(None, d or {}, "XY")
    e.resize(1080, 700); e.show(); QTest.qWaitForWindowExposed(e)
    cv = e.canvas; cv.scale = 2.0; cv.off = QPointF(cv.width() / 2, cv.height() / 2)
    return e


def px(e, x, y):
    img = e.canvas.grab().toImage(); p = e.canvas.to_s(x, y).toPoint()
    return img.pixelColor(p)


e = ed_new()
ok("단추 다섯 개", len(getattr(e, "underlay_btns", {})) == 5)
answers[:] = ["100"]; e.underlay_btns["do_insert"].click()
u = e.underlay
ok("넣기: 폭 100 · 가운데 0,0", u and u["w"] == 100 and u["x"] == 0 and u["path"].endswith("juicer.png"), str(u))
e.canvas.scale = 2.0; e.canvas.off = QPointF(e.canvas.width() / 2, e.canvas.height() / 2)
c_in, c_out = px(e, 10, 10), px(e, 80, 10)
ok("그림 안은 붉게 · 밖은 그대로", c_in.red() > c_in.blue() + 40 and not (c_out.red() > c_out.blue() + 40), f"{c_in.name()} {c_out.name()}")
# 두 점: 그림 왼끝 (-50,0) · 오른끝 (50,0) → 실제 200 mm
a = e.sk.point(-50, 0); b = e.sk.point(50, 0); e.sel = [("p", a), ("p", b)]
answers[:] = ["200"]; e.underlay_btns["do_calibrate"].click()
ok("두 점 맞추기: 폭 200", abs(e.underlay["w"] - 200) < 1e-9, str(e.underlay))
ok("기준점 그대로 · 둘째 점 150", e.sk.pts[a][0] == -50 and abs(e.sk.pts[b][0] - 150) < 1e-6, str(e.sk.pts[b]))
ok("가운데도 같이(50,0)", abs(e.underlay["x"] - 50) < 1e-9)
answers[:] = ["5, -3, 30"]; e.underlay_btns["do_move"].click()
ok("옮기기 · 돌리기", (e.underlay["x"], e.underlay["y"], e.underlay["rot"]) == (5, -3, 30))
e.undo(); ok("되돌리면 앞 위치", e.underlay["x"] == 50 and e.underlay["rot"] == 0, str(e.underlay))
answers[:] = ["80"]; e.underlay_btns["do_opacity"].click(); ok("진하기 80%", abs(e.underlay["opacity"] - 0.8) < 1e-9)
d = e.result_dict(); ok("결과 dict 에 underlay", d.get("underlay", {}).get("w") == 200)
ok("Sketch 는 모르는 칸 무시", len(Sketch.from_dict(d).pts) == len(e.sk.pts))
e.close()
e2 = ed_new(d); ok("다시 열면 밑그림 그대로", e2.underlay and e2.underlay["w"] == 200 and UL._img(e2) is not None)
e2.underlay_btns["do_remove"].click(); ok("빼기", e2.underlay is None and "underlay" not in e2.result_dict())
e2.close()
d["underlay"]["path"] = os.path.join(tmp, "없음.png")
e3 = ed_new(d); ok("파일 없으면 알림만", "없습니다" in e3.msg.text() and not e3.canvas.grab().isNull())
e3.close()
try:
    import hutia_sketch_cst_ui as CU
    c = CU.CstSketchEditor(None, d, "XY"); ok("구속 화면에도 단추", hasattr(c, "underlay_btns")); c.close()
except ImportError as ex:
    ok("구속 화면", False, str(ex))
print("FAIL", bad) if bad else print("ALL OK")
sys.exit(1 if bad else 0)
