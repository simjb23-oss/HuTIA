# 설계 규정 검사 화면 시험(김호철 2026-12-11, 곽두팔 msg_69099ac0)
# 앱을 띄워 돌출 상자(살 20mm · 구배 0°) → 도구 › 설계 규정 검사 → 표 · □ 목록 · 번역 → 빠른 도면 PDF 출도: 취소 · 사유 적고 계속
# → 개정 표 비고 → 도면 작업대 Save As 도 같은 창이 뜨나
import sys, os, tempfile
sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QDialog, QLineEdit, QPushButton
from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
import hutia_app as H, hutia_design_rules_ui as RU

app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
res = []


def check(name, cond, m=""):
    res.append((name, bool(cond))); print(("통과" if cond else "실패"), name, m, flush=True)


TMP = tempfile.mkdtemp(prefix="hutia_rules_")
w = H.Hutia(); w.resize(1400, 900); w.show(); w.testing = True; QTest.qWait(300)
w.rules_gate_ask = True   # 시험 중에도 출도 창을 띄움
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)

# 1 메뉴 · 번역
a = w.acts.get("design_rules")
check("도구 메뉴에 「설계 규정 검사」", a is not None and a in w.menus["tools"].actions() and a.text() == "설계 규정 검사")
check("번역 키 ko · en · zh", all(len(H.TR[k]) == 3 and all(H.TR[k]) for k in RU.TR_RULES))
w.set_lang("en"); check("영어로 바뀜", a.text() == "Design rule check"); w.set_lang("zh"); check("중국어로 바뀜", a.text() == "设计规范检查"); w.set_lang("ko")

# 2 돌출 상자 검사(재질 없음 → ABS)
w.file_new(); w.add_feature("pad"); QTest.qWait(200)
part = w.doc["parts"][w.cur_part]; part.pop("material", None)
a.trigger(); QTest.qWait(200)
r = w.last_rules; d = w.rules_dialog
lv = {x["rule"]: x["level"] for x in r["rows"]}
check("재질 없음 → ABS", r["material"] == "ABS")
check("구배 0° → 오류", lv.get("MOLD-DRAFT") == "오류", str(lv))
check("살 20mm → 살두께 오류", lv.get("MOLD-WALL") == "오류", next((x["msg"] for x in r["rows"] if x["rule"] == "MOLD-WALL"), ""))
check("표 줄 수 = 결과 줄 수 · 오류가 맨 위", d.table.rowCount() == len(r["rows"]) and d.table.item(0, 0).text() == "오류")
check("등급 셋만", set(x["level"] for x in r["rows"]) <= {"오류", "경고", "정보"} and r["counts"]["정보"] >= 2)
hum = [d.human.item(i).text() for i in range(d.human.count())]
check("사람이 확인할 규정 □ 목록(IEC-FIRE · FOOD-MAT 포함)", len(hum) >= 15 and any("IEC-FIRE" in h for h in hum) and any("FOOD-MAT" in h for h in hum), str(len(hum)))
from PySide6.QtCore import Qt
d.human.item(0).setCheckState(Qt.Checked); QTest.qWait(20)
check("□ 체크가 부품에 남음", part.get("rule_checked") == [d.human.item(0).data(Qt.UserRole)])
SHOT = os.path.join(HERE, "..", "docs", "design_rules"); os.makedirs(SHOT, exist_ok=True)
d.show(); QTest.qWait(100); d.grab().save(os.path.join(SHOT, "rules_dialog.png")); d.close()

import time
t0 = time.time(); r2 = RU.check_part_of(w.doc, part, w.built[w.cur_part][0]); dt = time.time() - t0
check("같은 모양 다시 검사는 저장된 결과(0.5초 안)", dt < 0.5 and r2["counts"] == r["counts"], f"{dt:.3f}s")
part["material"] = "PP"; r3 = RU.check_part_of(w.doc, part, w.built[w.cur_part][0]); part.pop("material")
check("재질 바뀌면 다시 잼", r3["material"] == "PP")

# 3 재질 이름 읽기
check("트라이탄 이름 → Tritan", RU.rule_material("투명 트라이탄(연푸른)") == ("Tritan", True))
check("SUS → ABS(못 찾음)", RU.rule_material("SUS304") == ("ABS", False))


# 4 빠른 도면 PDF 출도 — 취소 · 사유 적고 계속
def answer(reason):
    def f():
        g = QApplication.activeModalWidget()
        if g is None or g.objectName() != "dr_gate":
            QTimer.singleShot(100, f); return
        go = g.findChild(QPushButton, "dr_go")
        g.grab().save(os.path.join(SHOT, "rules_gate.png"))
        res.append(("사유 없으면 계속 단추 꺼짐", not go.isEnabled()))
        if reason:
            g.findChild(QLineEdit, "dr_reason").setText(reason); QTest.qWait(20); go.click()
        else:
            g.findChild(QPushButton, "dr_cancel").click()
    QTimer.singleShot(150, f)


pdf1 = os.path.join(TMP, "cancel.pdf"); pdf2 = os.path.join(TMP, "go.pdf")
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (pdf1, "PDF"))
answer(""); w.drawing("pdf"); QTest.qWait(100)
check("취소 → 파일 안 만듦 · 사유 안 남음", not os.path.exists(pdf1) and not part.get("rule_waivers"))
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (pdf2, "PDF"))
answer("시험 블록 — 사출 안 함"); w.drawing("pdf"); QTest.qWait(100)
wv = part.get("rule_waivers") or []
check("사유 적고 계속 → PDF 나옴", os.path.exists(pdf2) and os.path.getsize(pdf2) > 1000)
check("사유가 부품에 남음(판 · 규정)", wv and wv[-1]["reason"] == "시험 블록 — 사출 안 함" and "MOLD-DRAFT" in wv[-1]["rules"], str(wv))
import hutia_drawing_auto as DA
inf = DA._info(w.doc, part, 1.0, None)
check("개정 표 비고에 사유", any("비고: 시험 블록 — 사출 안 함" in r["what"] for r in inf["revs"]), str(inf["revs"]))

# 5 도면 작업대 Save As 도 같은 검사
dwin = w.open_drafting(); QTest.qWait(300)
pdf3 = os.path.join(TMP, "drafting.pdf")
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (pdf3, "PDF"))
answer(""); dwin.export_dialog(); QTest.qWait(100)
check("도면 작업대 Save As 취소 → 파일 없음", not os.path.exists(pdf3))
answer("작업대 시험"); dwin.export_dialog(); QTest.qWait(100)
check("도면 작업대 Save As 사유 → 파일 나옴", os.path.exists(pdf3) and part["rule_waivers"][-1]["reason"] == "작업대 시험")
dwin.close()

n = sum(ok for _, ok in res)
print(f"\n결과 {n}/{len(res)}")
sys.exit(0 if n == len(res) else 1)
