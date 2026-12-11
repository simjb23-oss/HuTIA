# 지식설계 작업대 화면 시험(곽두팔 2026-12-10) — 도크 · 메뉴 · 규칙 빨강 · 측정 값 · 설계표 돌리기 · 구성 적용 · 그림
import sys, os, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
import hutia_app as H, hutia_model as M, hutia_knowledge as K
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "v11_kw")
os.makedirs(OUT, exist_ok=True); TMP = tempfile.mkdtemp()
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)


w = H.Hutia(); w.resize(1440, 900); w.show(); w.testing = True; QTest.qWait(300)
P = getattr(w, "kw_panel", None)
check("지식설계 도크가 붙음", P is not None and w.dock_kw is not None)
check("위 메뉴 「지식설계」", any(a.text() == "지식설계" for a in w.menuBar().actions()))
w.file_new()
d = w.doc
d["params"] = [{"name": "W", "expr": "40"}, {"name": "H", "expr": "20"}, {"name": "T", "expr": "10"}]
p = d["parts"][0]; p["material"] = "스테인리스"
M.new_feature(p, "pad", w="=W", h="=H", depth="=T")
d["checks"] = [{"name": "두께", "expr": "T >= 12", "msg": "두께 12 미만", "level": "error"},
               {"name": "비율", "expr": "W/H <= 3", "msg": "너무 납작", "level": "warn"}]
d["measures"] = [{"name": "V", "part": 0, "what": "volume"}, {"name": "G", "part": 0, "what": "mass"}]
w.rebuild_all(); QTest.qWait(100)
check("규칙 결과: 두께 어긋남 · 비율 통과", P.chk.item(0, 4).text() == "두께 12 미만" and P.chk.item(1, 4).text() == "통과",
      (P.chk.item(0, 4).text(), P.chk.item(1, 4).text()))
check("탭 이름에 어긋난 수", P.tabs.tabText(1) == "규칙 검사 ✗1", P.tabs.tabText(1))
check("상태 줄 규칙 경고", "규칙 어긋남: 두께" in w.statusBar().currentMessage(), w.statusBar().currentMessage())
check("측정 값 부피 8000", P.ms.item(0, 3).text() == "8,000.000", P.ms.item(0, 3).text())
check("지금 부품 측정 줄", "부피 8,000.0" in P.cur.text() and "무게" in P.cur.text(), P.cur.text())
# 규칙 칸을 고치면 바로 다시 봄
P.chk.item(0, 1).setText("T >= 5"); QTest.qWait(50)
check("규칙 고치면 바로 통과", d["checks"][0]["expr"] == "T >= 5" and P.chk.item(0, 4).text() == "통과")
# 설계표
P.table = K.table_from_doc(d); P._fill_table(); P.add_row(); P.add_row()
P.tbl.item(1, 0).setText("넓은것"); P.tbl.item(1, 1).setText("90")
P.tbl.item(2, 0).setText("얇은것"); P.tbl.item(2, 3).setText("2")
rs = P.run()
check("설계표 3개 돌림", len(rs) == 3, [r["name"] for r in rs])
col = P.tbl.columnCount() - 1
check("넓은것 = 비율 어긋남(빨강)", "비율" in P.tbl.item(1, col).text(), P.tbl.item(1, col).text())
check("얇은것 = 두께 어긋남", "두께" in P.tbl.item(2, col).text(), P.tbl.item(2, col).text())
check("돌려 봐도 문서 그대로", d["params"][0]["expr"] == "40")
P.tbl.setCurrentCell(1, 0); P.apply(); QTest.qWait(100)
check("구성 적용 → 문서 W=90 · 다시 만듦", d["params"][0]["expr"] == "90" and abs(w.built[0][0].val().BoundingBox().xlen - 90) < 1e-6)
w.undo() if hasattr(w, "undo") else None; QTest.qWait(100)
check("되돌리기로 W=40", w.doc["params"][0]["expr"] == "40", w.doc["params"][0]["expr"])
# 그림
w.dock_kw.show(); w.dock_kw.raise_(); P.tabs.setCurrentIndex(0); QTest.qWait(200)
w.grab().save(os.path.join(OUT, "kw_table.png"))
P.tabs.setCurrentIndex(1); QTest.qWait(100); w.grab().save(os.path.join(OUT, "kw_checks.png"))
print(f"\n{sum(ok)}/{len(ok)} {'ALL PASS' if all(ok) else 'FAIL'}")
sys.exit(0 if all(ok) else 1)
