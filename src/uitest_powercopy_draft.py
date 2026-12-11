# 구배 분석 창 · 파워카피/UDF 창 화면 시험(주철민 2026-12-11)
# 쓰기: python -X utf8 uitest_powercopy_draft.py [그림 폴더]
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtGui import QColor
import hutia_app as H
import hutia_model as M
import hutia_partdesign_ui as PDU
import hutia_powercopy as PC
from hutia_sketch import Sketch

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out", "powercopy_draft")
os.makedirs(OUT, exist_ok=True)
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)


def vol(pi=0):
    return w.built[pi][0].val().Volume()


w = H.Hutia(); w.resize(1440, 900); w.show(); w.testing = True; QTest.qWait(300)
bench = PDU.attach(w)
w.tabs.setCurrentIndex(w.wb_keys.index("wb_part")); QTest.qWait(100)
w.file_new()
w.add_feature("pad", profile="rect", w=60.0, h=40.0, depth=10.0, draft=2.0); QTest.qWait(200)
check("단추 셋(구배 분석 · 파워카피 · 틀 넣기)", bench.draft_ui.button is not None and {"pc_make", "pc_insert"} <= set(bench.pc_ui.buttons))

# ── 구배 분석 ──
d = bench.draft_ui.open(); QTest.qWait(300)
act = d._actor()
check("구배: 창 열면 부품이 칠해짐", act is not None and act.GetMapper().GetScalarVisibility() == 1 and d.res is not None)
side = [q for q in d.res["faces"] if abs(q["min"] - 2.0) < 0.05]
check("구배: 2° 구배 옆면 4개", len(side) == 4, [(round(q["min"], 2), round(q["max"], 2)) for q in d.res["faces"]])
check("구배: 띠 표 넓이 칸", d.table.rowCount() == 4 and "%" in d.table.item(3, 3).text(), d.table.item(3, 3).text())
w.rw.Render(); w.save_window_shot(os.path.join(OUT, "01_draft_bands.png"))
d.mind.setValue(3.0); QTest.qWait(200)
k = 2  # 0~3° 띠
check("구배: 최소 3° → 옆면이 「부족」 띠", d.res["stats"][k]["pct"] > 10, d.res["stats"])
d.table.item(2, 2).setText("2.5"); QTest.qWait(200)
check("구배: 띠 경계 고치면 이웃도 따라감", d.bands[3]["lo"] == 2.5 and d.res["stats"][2]["pct"] > 10, d.bands)
d._color_auto = QColor(200, 0, 200); d._pick_color(1, 0)
check("구배: 띠 색 바꾸기", abs(d.bands[1]["rgb"][0] - 200 / 255) < 1e-6)
d.mode.setCurrentIndex(1); QTest.qWait(200)
check("구배: 연속 색 모드", d.res["mode"] == "gradient")
w.rw.Render(); w.save_window_shot(os.path.join(OUT, "02_draft_gradient.png"))
d.mode.setCurrentIndex(0); d.mind.setValue(1.0); QTest.qWait(200)
d.pull.setCurrentIndex(1); QTest.qWait(200)   # -Z
check("구배: -Z 로 빼면 옆면 -2°", all(abs(q["min"] + 2.0) < 0.05 for q in d.res["faces"] if abs(abs(q["min"]) - 2.0) < 0.1))
d.pull.setCurrentIndex(0); QTest.qWait(100)
# 마우스 아래 각도(셀 하나)
d.show_at({"angle": 2.0, "face": 1})
check("구배: 마우스 아래 글", "+2.00°" in d.at.text(), d.at.text())
# 3D 에서 고른 평면 = 빼는 방향
faces = w.pick_index[act][2]
top = max(range(len(faces)), key=lambda i: faces[i].Center().z if faces[i].geomType() == "PLANE" else -1e9)
w.sel_items = [(0, "face", top)]
d.pull.setCurrentIndex(6); QTest.qWait(200)
check("구배: 고른 평면 법선을 방향으로", d.pull.currentIndex() == 6 and d.face_pull is not None and abs(d.face_pull[2] - 1) < 1e-6, d.face_pull)
d.pull.setCurrentIndex(0)
# 다시 만들어도 따라 칠함
w.doc["parts"][0]["features"][0]["params"]["draft"] = 4.0; w.rebuild_all(); QTest.qWait(300)
act2 = d._actor()
check("구배: 다시 만들어도 다시 칠함", act2 is not None and act2.GetMapper().GetScalarVisibility() == 1 and any(abs(q["min"] - 4.0) < 0.05 for q in d.res["faces"]))
png = d.save_png(os.path.join(OUT, "03_draft_png.png"))
check("구배: PNG 저장", png and os.path.getsize(png) > 5000)
d.close(); QTest.qWait(100)
check("구배: 닫으면 원래 색", d._actor().GetMapper().GetScalarVisibility() == 0)

# ── 파워카피 ──
part = w.doc["parts"][0]
w.doc["params"] = [{"name": "R", "expr": "5"}, {"name": "H", "expr": "8"}]
dt = M.new_feature(part, "datum", base="XY", offset=10.0)
sk = Sketch(); c = sk.circle(10, 5, 5); sk.fix(sk.circles[c][0]); sk.add("radius", c, "R")
s1 = M.new_feature(part, "sketch", plane=dt["id"], sk=sk.to_dict())
b1 = M.new_feature(part, "pad", profile="sketch", sketch=s1["id"], depth="=H")
w.rebuild_all(); QTest.qWait(200)
v1 = vol()
md = bench.pc_ui.run("pc_make", pre=(b1["id"],)); QTest.qWait(200)
check("PC: 만들기 창 — 스케치 저절로 · 자리 · 값", md.tpl is not None and len(md.tpl["features"]) == 2 and len(md.tpl["inputs"]) == 1 and set(md.tpl["params"]) == {"R", "H"},
      "\n".join(PC.describe(md.tpl)) if md.tpl else "")
md.name.setText("보스")
w.save_window_shot(os.path.join(OUT, "04_pc_make.png"))
tpl = md.save(); QTest.qWait(100)
check("PC: 목록에 저장", PC.get(w.doc, "보스") is not None)
fn = md.export(os.path.join(OUT, "보스.hpc.json"))
check("PC: 파일로 내보내기", fn and os.path.exists(fn))

# 다른 부품에 넣기(파워카피)
w.doc["parts"].append(M.new_part("판.2")); pi2 = 1
p2 = w.doc["parts"][pi2]
M.new_feature(p2, "pad", profile="rect", w=80.0, h=50.0, depth=12.0)
dt2 = M.new_feature(p2, "datum", base="XY", offset=12.0)
w.rebuild_all(); w.cur_part = pi2; QTest.qWait(200)
v2a = vol(pi2)
idlg = bench.pc_ui.run("pc_insert"); QTest.qWait(200)
iw = idlg.ins["in1"][1]
iw.setCurrentIndex(iw.findData(dt2["id"]))
idlg.vals["R"][1].setText("3"); idlg.vals["H"][1].setText("6"); idlg.prefix.setText("b1")
w.save_window_shot(os.path.join(OUT, "05_pc_insert.png"))
idlg.accept(); QTest.qWait(300)
check("PC: 넣기 → 부피", abs(vol(pi2) - (v2a + math.pi * 9 * 6)) < 1, vol(pi2) - v2a)
check("PC: 파라미터 표 b1_R · b1_H", w.env.get("b1_R") == 3 and w.env.get("b1_H") == 6)
# UDF 로 넣기
w.sel_items = []
idlg = bench.pc_ui.run("pc_insert"); QTest.qWait(200)
idlg.mode.setCurrentIndex(1); QTest.qWait(50)
iw = idlg.ins["in1"][1]; iw.setCurrentIndex(iw.findData(dt2["id"]))
idlg.vals["R"][1].setText("5"); idlg.vals["H"][1].setText("10")   # 같은 자리 · 같은 가운데 — 파워카피 원기둥(R3 · H6)을 감싸게
v2b = vol(pi2) - math.pi * 9 * 6
idlg.accept(); QTest.qWait(300)
u = p2["features"][-1]
check("UDF: 작업 하나로 · 부피", u["type"] == "udf" and abs(vol(pi2) - (v2b + math.pi * 25 * 10)) < 1, (u["type"], vol(pi2) - v2b))
it = bench._item(pi2, u["id"])
check("UDF: 트리에 한 줄", it is not None and "보스" in it.text(0), it.text(0) if it else "")
m = bench.menu_for(it)
acts = [a.text() for a in m.actions()]
check("UDF: 오른쪽 단추 값 고치기 · 풀기", "UDF 값 고치기…" in acts and "UDF 풀기(Explode)" in acts, acts)
ed = bench.edit(pi2, u["id"]); QTest.qWait(200)
check("UDF: 고치기 창에 지금 값", ed.vals["R"][1].text() in ("5.0", "5"), ed.vals["R"][1].text())
ed.vals["R"][1].setText("4"); ed.accept(); QTest.qWait(300)
check("UDF: 값 고치면 다시 만듦", abs(vol(pi2) - (v2b + math.pi * 16 * 10)) < 1, vol(pi2) - v2b)
n0 = len(p2["features"])
bench.pc_ui.explode(pi2, u["id"]); QTest.qWait(300)
check("UDF: 풀기 → 작업 2개 · 부피 같음", len(p2["features"]) == n0 + 1 and abs(vol(pi2) - (v2b + math.pi * 16 * 10)) < 1)
it = bench._item(pi2, p2["features"][1]["id"])
acts = [a.text() for a in bench.menu_for(it).actions()]
check("PC: 보통 작업 오른쪽 단추 「파워카피로 만들기」", "파워카피로 만들기…" in acts, acts)
# 파일에서 읽기
w.doc["powercopies"] = []
idlg = bench.pc_ui.run("pc_insert"); QTest.qWait(100)
n = idlg.load(fn)
check("PC: 파일에서 읽기", n == 1 and idlg.pick.currentText() == "보스")
idlg.reject()
w.save_window_shot(os.path.join(OUT, "06_after.png"))

n = sum(ok); print(f"\n{n}/{len(ok)} 통과")
app.quit()
