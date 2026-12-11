# 곽두팔 4개 기능 화면 시험(김호철 2026-12-11) — hutia_more_ui: 판금 보강 단추 · DXF 왕복 · 원액기 점검 · 용어집 툴팁 · 05 v2 묶음
import sys, os, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QToolButton
from PySide6.QtCore import QSettings
from PySide6.QtTest import QTest
import hutia_app as H, hutia_sheetmetal as S
OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp()
os.makedirs(OUT, exist_ok=True); TMP = tempfile.mkdtemp()
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)


w = H.Hutia(); w.resize(1440, 900); w.show(); w.testing = True; QTest.qWait(300)
w.settings = QSettings(os.path.join(TMP, "t.ini"), QSettings.IniFormat)
mo = getattr(w, "more_ui", None)
check("hutia_more_ui 붙음", mo is not None)
keys = {k: b for b, k in w.tool_btns}
new0 = 0
new = ["sm_cutout", "sm_emboss", "sm_bead", "sm_louver", "sm_jog", "sm_corner", "sm_recog", "dxf_in", "dxf_out", "juicer_check"]
check("새 단추 10개", all(k in keys for k in new), [k for k in new if k not in keys])
check("단추 글자(한국어)", keys["sm_cutout"].text() == "컷아웃" and keys["dxf_in"].text() == "DXF 불러오기", keys["sm_cutout"].text())
check("툴팁 = 용어집 tooltip(키)", "CATIA:" in keys["pad_sk"].toolTip() and mo.n_tips >= 20, (keys["pad_sk"].toolTip(), mo.n_tips))
menus = [a.text() for a in w.menuBar().actions()]
check("메뉴: 도움말 · 원액기", "도움말" in menus and "원액기" in menus, menus)

# 겉옷 오른쪽 단추줄(05 v2 자리)
sh = getattr(w, "catia_shell", None) or getattr(w, "shell", None)
i_sheet = w.wb_keys.index("wb_sheet")
w.tabs.setCurrentIndex(i_sheet)
for _ in range(40):   # 단추줄은 탭을 바꾼 뒤 한 박자 늦게 다시 채워진다(바쁠 때 더 늦음)
    QTest.qWait(50)
    right = [b.objectName() for b in w.findChildren(QToolButton) if b.objectName().startswith("cat_") and b.isVisible()]
    if "cat_sm_cutout" in right:
        break
if right:
    check("겉옷 판금 단추줄에 보강 7개", all("cat_" + k in right for k in new[:7]), right)
else:
    print("참고: 겉옷이 꺼져 있어 오른쪽 단추줄 확인은 건너뜀")

# 판금: 새 부품 → 플랜지 2개 → 컷아웃 · 엠보스 · 닫힌 모서리
w.sm_new(); sm = w.doc["parts"][w.cur_part]["sheet"]
w.push_undo(); S.add_flange(sm, 0, 20, 90, "up"); S.add_flange(sm, 1, 20, 90, "up"); w.rebuild_all(); QTest.qWait(50)
v0 = w.built[w.cur_part][0].val().Volume()
mo.answers = ["바닥판", "원", 8.0, 0.0, 0.0]; mo.sm_cutout()
v1 = w.built[w.cur_part][0].val().Volume()
check("컷아웃 → 3D 부피 줄어듦(접은 모양이 새 키를 따름)", len(sm.get("cutouts", [])) == 1 and v1 < v0 - 1, (v0, v1, w.built[w.cur_part][1]))
mo.answers = ["플랜지 0", "사각", 6.0, 8.0, 20.0, 6.0]; mo.sm_cutout()
check("플랜지 벽 컷아웃", len(sm["cutouts"]) == 2 and not w.built[w.cur_part][1], w.built[w.cur_part][1])
mo.answers = ["원", 10.0, -20.0, 10.0, 2.0]; mo.sm_emboss()
check("엠보스", len(sm.get("stamps", [])) == 1 and not w.built[w.cur_part][1], w.built[w.cur_part][1])
mo.answers = [30.0, 5.0, 10.0, -15.0, 2.0]; mo.sm_bead()
check("비드", len(sm["stamps"]) == 2 and not w.built[w.cur_part][1], w.built[w.cur_part][1])
mo.answers = ["플랜지 0", "플랜지 1", 0.3]; mo.sm_corner()
check("닫힌 모서리", len(sm.get("corners", [])) == 1 and not w.built[w.cur_part][1], w.built[w.cur_part][1])
fp = os.path.join(OUT, "more_flat.dxf"); S.export_flat(w._sheet_values(sm), fp, part_name="시험")
txt = open(fp, encoding="utf-8", errors="ignore").read()
check("전개도 DXF 에 FORM 레이어(엠보스 · 비드)", os.path.getsize(fp) > 1000 and "FORM" in txt)
check("판금 점검(닫힌 모서리 포함) 돌아감", isinstance(S.check(w._sheet_values(sm)), list))
w.grab().save(os.path.join(OUT, "more_sheet.png"))
# 판금 인식: 지금 판금(플랜지 2개)의 입체를 판금으로 다시 읽기
w.push_undo(); sm.pop("cutouts"); sm.pop("stamps"); sm.pop("corners"); w.rebuild_all()
n_parts = len(w.doc["parts"]); mo.sm_recog()
check("판금 인식 → 새 판금 부품", len(w.doc["parts"]) == n_parts + 1 and w.doc["parts"][-1].get("sheet"), w.statusBar().currentMessage())

# DXF: 스케치 → DXF → 다시 불러오기
w.file_new(); w.tabs.setCurrentIndex(w.wb_keys.index("wb_sketch"))
import hutia_dxf as X
src = os.path.join(TMP, "in.dxf")
X.export_elements([{"type": "line", "layer": "0", "p0": (0, 0), "p1": (40, 0)}, {"type": "line", "layer": "0", "p0": (40, 0), "p1": (40, 20)},
                   {"type": "line", "layer": "0", "p0": (40, 20), "p1": (0, 20)}, {"type": "line", "layer": "0", "p0": (0, 20), "p1": (0, 0)},
                   {"type": "circle", "layer": "0", "c": (20, 10), "r": 4}], src)
f = mo.dxf_in(src)
sk = f and f["params"]["sk"]
check("DXF 불러오기 → 스케치(선 4 · 원 1)", sk and len(sk["lines"]) == 4 and len(sk["circles"]) == 1 and not w.built[0][1], w.built[0][1])
w.sel_feature = (0, f["id"]); out = mo.dxf_out(os.path.join(OUT, "more_out.dxf"))
back = X.dxf_to_sketch(out)
check("스케치 → DXF → 다시 읽어 같음", len(back.lines) == 4 and len(back.circles) == 1)

# 원액기 점검
Sj = mo.juicer_check()
check("원액기 점검(압축비 · 처리량 · 틈)", Sj and Sj["compression_ratio"] > 0 and Sj["flow_ml_min"] > 0 and "min_gap" in Sj, Sj)

# FTA 의미 검사 · 조립 공차 · 3D 웹 보기
w.file_new(); w.add_feature("pad"); QTest.qWait(50)
r = mo.fta_check()
check("FTA 의미 검사(주석 없으면 자동 주석 → 검사)", isinstance(r, dict) and r and "3D 공차 의미 검사" in mo.last_text, str(r)[:200])
r = mo.tol_stack()
check("조립 공차 분석(원액기 예제)", r and r["mc"]["std"] > 0 and "MC(" in mo.last_text, mo.last_text[:200] if r else "")
hp = mo.web3d(os.path.join(OUT, "more_web3d.html"))
check("3D 웹 보기 HTML", hp and os.path.getsize(hp) > 10000 and "<canvas" in open(hp, encoding="utf-8").read().lower())
check("파일 메뉴에 3D 웹 보기 · 단추 fta_check · tol_stack", "web3d" in w.acts and "fta_check" in keys and "tol_stack" in keys)
# 다시 만들기 캐시 · 스킨 · 새 피처 등록
import hutia_rebuild_cache as RC, hutia_model as M
check("다시 만들기 캐시 켜짐", RC.installed(), RC.size())
import hutia_partdesign
check("pd_more2 · sketch_more 피처 등록(import 됨)", "hutia_pd_more2" in sys.modules and "hutia_sketch_more" in sys.modules)
check("스킨 붙음(옵션 「스킨」 또는 도구 ▸ 스킨)", "hutia_skin" in sys.modules)

# 용어집 창
d = mo.glossary(); n_all = d.table.rowCount(); d.q.setText("Pad")
check("용어집 창: 전체 → 「Pad」 찾기", n_all >= 250 and 0 < d.table.rowCount() < n_all and "Pad" in d.table.item(0, 0).text(),
      (n_all, d.table.rowCount()))
d.q.setText("포켓"); check("용어집 창: 「포켓」 찾기", d.table.rowCount() > 0, d.table.rowCount()); d.close()
# 언어 바꾸기: 위 메뉴 제목 번역 · 키 글자 안 남음
for code, want in (("en", ["Start", "Knowledgeware", "Help", "Juicer"]), ("zh", ["开始", "知识工程", "帮助", "原汁机"]),
                   ("ko", ["시작", "지식설계", "도움말", "원액기"])):
    w.set_lang(code); QTest.qWait(30)
    ms = [x.text() for x in w.menuBar().actions()]
    raw = [t for t in ms if t in H.TR or t.startswith("menu_")]
    check(f"언어 {code}: 메뉴 제목", all(t in ms for t in want) and not raw, ms)
check("언어 바꿔도 툴팁 유지 · 시작 메뉴 = 탭 이름", "CATIA:" in keys["pad_sk"].toolTip()
      and w.menus["menu_start"].actions()[0].text() == w.tabs.tabText(0), w.menus["menu_start"].actions()[0].text())
w.file_new(); w.close()
print(f"결과 {sum(ok)}/{len(ok)}"); sys.exit(0 if all(ok) else 1)
