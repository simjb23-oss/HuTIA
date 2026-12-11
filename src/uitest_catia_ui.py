# 카티아식 화면 시험(곽두팔 2026-12-11) — 파트 보강 2 단추 · 삽입/시작 메뉴 · 옵션 창(마우스 · 배경 · 실행 취소 · 표시 품질 · 단축키 · 찾기 · 내보내기) · 자동 저장
#   사용자의 진짜 설정(레지스트리)을 건드리지 않게 시험용 ini 로 바꿔 끼운다.
import sys, os, tempfile, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QSettings
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
import hutia_app as H, hutia_model as M, hutia_options as O
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "v11_kw")
os.makedirs(OUT, exist_ok=True); TMP = tempfile.mkdtemp()
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)


w = H.Hutia(); w.resize(1440, 900); w.show(); w.testing = True; QTest.qWait(300)
w.settings = QSettings(os.path.join(TMP, "t.ini"), QSettings.IniFormat)
menus = [a.text() for a in w.menuBar().actions()]
check("파트 탭 보강 단추 6개", len(getattr(w, "pdm_btns", {})) == 6 and all(b.toolTip() and "—" in b.toolTip() for b in w.pdm_btns.values()))
check("메뉴: 시작(맨 앞) · 삽입 · 옵션", menus[0] == "시작" and "삽입" in menus and "options" in w.acts, menus)
check("시작 메뉴 = 작업대 수", len(w.menuBar().actions()[0].menu().actions()) == len(w.wb_keys))
# 단추로 분할 넣기
w.file_new(); w.add_feature("pad"); QTest.qWait(50)
w.tabs.setCurrentIndex(w.wb_keys.index("wb_part")); w.pdm_btns["split"].click(); QTest.qWait(100)
f = w.doc["parts"][0]["features"][-1]
check("[분할] 단추 → 작업 추가 · 오류 없음", f["type"] == "split" and not w.built[0][1], w.built[0][1])
# 옵션 창
d = O.OptionsDialog(w)
def setc(k, v):
    typ, wd = d.w[k]
    if typ == "combo": wd.setCurrentIndex(wd.findData(v))
    elif typ in ("int", "float"): wd.setValue(v)
    elif typ == "bool": wd.setChecked(v)
setc("mouse", "catia"); setc("bg_preset", "catia"); setc("undo_depth", 5); setc("sag", 0.5); setc("autosave_min", 0); setc("autosave_dir", None) if False else None
d.w["autosave_dir"][1].setText(TMP)
bold = [lab.text() for _, lab, _, k in d.rows if lab.font().bold()]
check("바뀐 칸은 굵게", "마우스 방식" in bold and "배경" in bold and "화면 언어" not in bold, bold)
d.find.setText("마우스"); QTest.qWait(20)
vis = [lab.text() for _, lab, _, k in d.rows if not lab.isHidden()]
check("설정 찾기 「마우스」", vis and all(("마우스" in t or "휠" in t) for t in vis) and d.stack.currentIndex() == [d.cats.item(i).text() for i in range(d.cats.count())].index("마우스"), vis)
d.find.setText("")
d.cats.setCurrentRow(d.cats.count() - 1); QTest.qWait(50)
d.grab().save(os.path.join(OUT, "options_shortcuts.png"))
d.cats.setCurrentRow([d.cats.item(i).text() for i in range(d.cats.count())].index("마우스")); QTest.qWait(50)
d.grab().save(os.path.join(OUT, "options_mouse.png"))
# 단축키 겹침
i_save, i_open = d.sc_keys.index("save"), d.sc_keys.index("open")
d.sc.cellWidget(i_open, 1).setKeySequence(QKeySequence("Ctrl+S"))
check("단축키 겹침 찾음", {i_save, i_open} <= d._dup())
d.sc.cellWidget(i_open, 1).setKeySequence(QKeySequence("Ctrl+Shift+O"))
check("겹침 풀림", not d._dup())
exp = d.export(os.path.join(TMP, "opt.json"))
check("내보내기 JSON", json.load(open(exp, encoding="utf-8"))["values"]["mouse"] == "catia")
check("적용", d.apply_now())
st = w.iren.GetInteractorStyle()
check("마우스 = 카티아 방식", getattr(st, "_hutia", ("",))[0] == "catia")
scheme, btn, mode, decide = st._hutia
btn.update(M=True, L=False, R=False); a = decide(); btn.update(L=True); b = decide(); btn.update(L=False, R=True); c = decide()
btn.update(M=False, R=False)
check("카티아: 가운데=옮기기 · 가운데+왼쪽=돌리기 · 가운데+오른쪽=확대", (a, b, c) == ("pan", "rot", "zoom"), (a, b, c))
check("왼쪽만 = 고르기(시점 안 움직임)", (btn.update(L=True) or decide()) is None); btn.update(L=False)
bg = w.ren.GetBackground()
check("배경 = 카티아 파랑", abs(bg[0] - 0x9f / 255) < 0.01 and abs(bg[2] - 0xd8 / 255) < 0.01, bg)
check("열기 단축키 Ctrl+Shift+O", w.acts["open"].shortcut().toString() == "Ctrl+Shift+O")
for _ in range(9):
    w.push_undo()
check("실행 취소 단계 5", len(w.undo_stack) == 5, len(w.undo_stack))
w.opt["sag"] = 0.5; w.opt["ang"] = 0.5
w.file_new(); w.add_feature("revolve"); QTest.qWait(50)
n_c2 = w._poly_faces(w.built[0][0])[0].GetNumberOfCells()
w.opt["sag"] = 0.001; w.opt["ang"] = 0.05   # 더 고운 쪽은 이미 만든 모양에도 다시 깔린다(거친 쪽은 다시 만들 때)
n_fine = w._poly_faces(w.built[0][0])[0].GetNumberOfCells(); w.opt["sag"] = 0.05; w.opt["ang"] = 0.2
check("표시 품질: 처짐 작으면 삼각형 많음", n_fine > n_c2 * 2, (n_fine, n_c2))
p = O.autosave_now(w)
check("자동 저장(이름 없는 문서 → 지정 폴더, 원본 안 덮음)", p.startswith(TMP) and p.endswith(".autosave.hutia") and M.load(p)["parts"], p)
# 가져오기 · 기본값
d2 = O.OptionsDialog(w); d2.reset()
check("기본값으로", d2.values()["mouse"] == "hutia" and d2.values()["undo_depth"] == 100)
d2.import_(exp)
check("가져오기", d2.values()["mouse"] == "catia" and d2.sc.cellWidget(d2.sc_keys.index("open"), 1).keySequence().toString() == "Ctrl+Shift+O")
d2.w["mouse"][1].setCurrentIndex(d2.w["mouse"][1].findData("sw")); d2.apply_now()
sc, btn, mode, decide = w.iren.GetInteractorStyle()._hutia
btn.update(M=True); r = decide(); btn.update(M=False)
check("솔리드웍스: 가운데=돌리기", sc == "sw" and r == "rot")
w.grab().save(os.path.join(OUT, "catia_ui_main.png"))
print(f"\n{sum(ok)}/{len(ok)} {'ALL PASS' if all(ok) else 'FAIL'}")
sys.exit(0 if all(ok) else 1)
