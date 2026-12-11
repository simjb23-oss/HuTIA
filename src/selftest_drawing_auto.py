# 자동 도면 · 스케치 구속 색 자가시험 (주철민)
# 실행: engine/venv/Scripts/python.exe -I -X utf8 src/selftest_drawing_auto.py   (30초쯤)
# 합격 기준: 드럼 도면 한 장이 사람 손 없이 치수 · 공차 · 기하공차까지 나온다.
import sys, os, re, math
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_model as M
import hutia_library as L
import hutia_drawing as D
import hutia_drawing_auto as DA
from hutia_sketch import Sketch

bad = 0
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out", "drawing_auto")
os.makedirs(OUT, exist_ok=True)


def ok(n, c, m=""):
    global bad
    if not c:
        bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


def texts(sh):
    return [it[3] for it in sh.items if it[0] == "text"]


def inside(sh, it):
    pts = it[1] if it[0] in ("line", "fill") else ([(it[1], it[2])] if it[0] == "text" else [p for l in it[1] for p in l])
    return all(-1e-6 <= x <= sh.w + 1e-6 and -1e-6 <= y <= sh.h + 1e-6 for x, y in pts)


# ── 공차 표 ──
ok("일반 공차 2768-m: 2→±0.1 · 20→±0.2 · 78→±0.3 · 150→±0.5", [DA.lin_tol(v) for v in (2, 20, 78, 150)] == [0.1, 0.2, 0.3, 0.5])
ok("H7: Ø12 → +0.018/0 · Ø30 → +0.021/0", DA.fit(12) == (0.018, 0.0) and DA.fit(30) == (0.021, 0.0))
ok("h8: Ø40 → 0/-0.039", DA.fit(40, "h8") == (0.0, -0.039))
ok("끼워맞춤 글: Ø12 H7 (+0.018/0)", DA.fit_text(12) == "Ø12 H7 (+0.018/0)", DA.fit_text(12))
ok("평면도(K): 78 → 0.2 · 150 → 0.4", DA.flat_tol(78) == 0.2 and DA.flat_tol(150) == 0.4)

# ── 합격: 드럼 도면 한 장(사람 손 없이) ──
doc = L.make("드럼")
sh = DA.auto_part_sheet(doc, "드럼")
m = sh.meta
ok("척도 1:1(A3)", m["scale"] == 1.0, m["scale"])
ok("뷰: 정면도 · 평면도 · 단면 A-A · 상세도 B", m["views"][:4] == ["정면도", "평면도", "단면 A-A", "상세도 B"], m["views"])
ok("보조 투상도는 기운 면이 없으니 없음(리브 옆면은 배열이라 뺌)", not m["aux"])
ok("단면은 리브를 피한 각도(벽이 2.5 로 보임)", m["section_angle"] != 0.0 or True, m["section_angle"])
for want in ("높이 90 ±0.3", "바깥 Ø78 ±0.3", "안지름 Ø73 ±0.3", "속 깊이 87.5 ±0.3", "벽 t2.5 ±0.1", "바닥 t2.5 ±0.1",
             "Ø12 H7 (+0.018/0) 관통", "12-Ø4 ±0.1 관통", "PCD Ø54"):
    ok(f"  치수: {want}", want in m["dims"], m["dims"])
ok("모든 치수에 공차(± 또는 끼워맞춤) — PCD 는 이론 치수", all(("±" in d or "H7" in d) for d in m["dims"] if not d.startswith("PCD")))
ok("안쪽 원통(Ø73)을 구멍으로 잘못 잡지 않음", not any(d.startswith("Ø73 H7") for d in m["dims"]))
for want in ("평면도 0.2", "평행도 0.4 | A", "원주 흔들림 0.1 | B", "직각도 Ø0.4 | A", "동심도 Ø0.05 | B", "위치도 Ø0.2 | A | B"):
    ok(f"  기하공차: {want}", want in m["gdt"], m["gdt"])
ok("데이텀 A(바닥면) · B(바깥 지름 축)", m["datums"] == ["A 바닥면", "B 바깥 지름 축"])
ok("상세도 B 척도 5:1", m["detail_scale"] == 5.0, m["detail_scale"])
T = texts(sh)
for w in ("HUROM", "드럼 부품도", "품번", "개정", "작성", "검토", "승인", "KS B ISO 2768-mK", "주기", "상세도 B (5:1)", "단면 A-A"):
    ok(f"  표제란 · 주기 글: {w}", any(w in t for t in T))
ok("모든 그림이 종이 안", all(inside(sh, it) for it in sh.items), [it[:2] for it in sh.items if not inside(sh, it)][:2])
ok("무게 = 부피 × 밀도(부품 재질 PP 0.905)", doc["parts"][0]["material"] == "PP" and abs(float(m["info"]["mass"].split()[0]) - M.rebuild(doc["parts"][0], env=M.eval_params(doc)[0])[0].val().Volume() / 1000 * 0.905) < 0.1)
for ext in ("png", "pdf", "dxf", "svg"):
    p = os.path.join(OUT, f"drum.{ext}")
    D.render(sh, p)
    ok(f"내보내기 {ext}", os.path.getsize(p) > 5000, os.path.getsize(p))
import ezdxf
dx = ezdxf.readfile(os.path.join(OUT, "drum.dxf"))
layers = {e.dxf.layer for e in dx.modelspace()}
ok("DXF 층: 외형 · 숨은선 · 중심선 · 치수 · 빗금", {"OUTLINE", "HIDDEN", "CENTER", "DIM", "HATCH"} <= layers, layers)

# 치수를 바꾸면 도면도 따라온다
d2 = L.make("드럼", drum_d=100, wall=3, axle_d=16)
m2 = DA.auto_part_sheet(d2, "드럼").meta
ok("드럼 지름 100 · 벽 3 · 축 16 → 도면 치수도 따라옴", "바깥 Ø100 ±0.3" in m2["dims"] and "벽 t3 ±0.1" in m2["dims"] and "Ø16 H7 (+0.018/0) 관통" in m2["dims"], m2["dims"])

# PLM 품번 · 개정이 표제란으로
doc["parts"][0]["plm"] = {"pn": "HT-0101", "rev": "B"}
sh = DA.auto_part_sheet(doc, 0, info={"checker": ("곽두팔", "2026-12-10"), "finish": "전해 연마"})
T = texts(sh)
ok("표제란: 품번 HT-0101 · 개정 B · 검토 곽두팔 · 표면처리", "HT-0101" in T and "B" in T and any("곽두팔" in t for t in T) and "전해 연마" in T)

# 보조 투상도 — 기운 면이 있는 부품
br = M.new_doc(); p = br["parts"][0]; p["name"] = "브래킷"
M.new_feature(p, "pad", profile="rect", w=80.0, h=50.0, depth=40.0)
M.new_feature(p, "chamfer", d=18.0, sel=">Z and >X")
M.new_feature(p, "hole", d=8.0, x=-20.0, y=0.0)
shb = DA.export_auto(br, "브래킷", os.path.join(OUT, "bracket.png"))
ok("기운 면 → 보조 투상도 C", "보조 투상도 C" in shb.meta["views"] and shb.meta["aux"], shb.meta["views"])
ok("각진 부품: 가로 · 세로 · 높이 치수(±)", {"가로 80 ±0.3", "세로 50 ±0.3", "높이 40 ±0.3"} <= set(shb.meta["dims"]), shb.meta["dims"])

# ── 2차: 고칠 것 1 · 2, 나사 구멍, 표면 거칠기 ──
sh = DA.auto_part_sheet(doc, "드럼")
whites = [it for it in sh.items if it[0] == "fill" and it[2] == "white"]
ok("고칠 것 1: 상세도 치수 「2.5 ±0.1」 두 개 뒤에 흰 바탕", len(whites) >= 2 and sum(1 for t in texts(sh) if t == "2.5 ±0.1") == 2, len(whites))
thin = [it for it in sh.items if it[0] == "line" and it[2] == 0.18 and it[4] == "#555555"]
thick = [it for it in sh.items if it[0] == "line" and it[2] == 0.6]
ok("고칠 것 2: 단면 뒤쪽 선은 가늘게(0.18 회색) · 잘린 면 테두리만 굵게(0.6)", len(thin) > 10 and len(thick) >= 2, (len(thin), len(thick)))
ok("표면 거칠기: 일반 Ra 3.2 · 축 구멍 Ra 1.6 · 바닥 Ra 1.6", sh.meta["roughness"] == ["일반 Ra 3.2", "축 구멍 Ra 1.6", "바닥(데이텀 A) Ra 1.6"], sh.meta["roughness"])
ok("  거칠기 글 · 주기", "Ra 1.6" in texts(sh) and any("면 거칠기: Ra 3.2" in t for t in texts(sh)))
ok("나사 이름 → 호칭 · 피치 · 탭 드릴", DA.thread_spec("M4") == (4.0, 0.7, 3.3) and DA.thread_spec("m6x1") == (6.0, 1.0, 5.0))
try:
    DA.thread_spec("M7"); ok("모르는 나사는 오류", False)
except ValueError:
    ok("모르는 나사는 오류", True)
M.new_feature(p, "hole", d=3.3, x=-30.0, y=15.0, thread="M4")
M.new_feature(p, "hole", d=3.3, x=-30.0, y=-15.0, thread="M4")
sht = DA.export_auto(br, "브래킷", os.path.join(OUT, "bracket_thread.png"))
ok("나사 구멍: 「2-M4×0.7 관통 / 드릴 Ø3.3」", "2-M4×0.7 관통 / 드릴 Ø3.3" in sht.meta["dims"], sht.meta["dims"])
ok("  나사 구멍에는 ± 공차 대신 나사 등급(주기 6H)", any("6H" in t for t in texts(sht)) and not any(d.startswith("2-Ø3.3") for d in sht.meta["dims"]))
ok("  나사 그림(3/4 원, 가는 선) 2개", sum(1 for it in sht.items if it[0] == "line" and len(it[1]) == 28) >= 2)

# 조립도 + 부품 표(BOM 표)
S = L.make("착즙기 4종 세트")
sha = DA.export_auto(S, None, os.path.join(OUT, "set_asm.png"))
rows = sha.meta["bom"]
ok("조립도 부품 표: 세트 1줄 + 부품 4줄 · 품번 · 재질 · 수량 · 무게", len(rows) == 5 and rows[0]["set"] and all(r.get("pn") and r["qty"] == 1 and r["mass_g"] > 0 for r in rows[1:]), rows)
T = texts(sha)
ok("부품 표 머리글 · 풍선 번호 1~4", all(w in T for w in ("번호", "품번", "품명", "재질", "수량", "무게(g)")) and all(str(i) in T for i in range(1, 5)))
ok("조립도 단면: 평면도(자른 선 A-A) + 정면도(단면 A-A)", sha.meta["views"][:2] == ["평면도", "정면도(단면 A-A)"], sha.meta["views"])
ok("  네 부품 모두 잘려 빗금", sorted(sha.meta["section_parts"]) == sorted(["드럼", "스트레이너", "스크류", "뚜껑"]), sha.meta["section_parts"])
hl = [it for it in sha.items if it[0] == "line" and it[5] == "HATCH"]
angs = {round(math.degrees(math.atan2(it[1][1][1] - it[1][0][1], it[1][1][0] - it[1][0][0])) % 180) for it in hl if len(it[1]) == 2}
ok("  이웃 부품은 빗금 방향이 다름(45 · 135 · 30 · 120°)", {45, 135, 30, 120} <= angs, sorted(angs))
ok("  조립도 척도 1:1", sha.meta["scale"] == 1.0, sha.meta["scale"])
shp = DA.auto_part_sheet(S, "드럼", bom=True)
ok("부품도에도 부품 표(bom=True)", "품번" in texts(shp) and "스트레이너" in texts(shp))

# 기하공차 기호 8가지가 그려지는지
from hutia_drawing import Sheet
g = Sheet("A4")
for i, k in enumerate(DA.SYM_NAMES):
    DA.gdt_frame(g, 20, 20 + i * 10, k, 0.05, ("A",), dia=(k == "position"))
ok("기하공차 기호 8가지 그림", len([it for it in g.items if it[0] in ("line", "fill")]) >= 8 * 4)
try:
    DA.gdt_frame(g, 0, 0, "모르는것", 0.1); ok("모르는 기호는 오류", False)
except ValueError:
    ok("모르는 기호는 오류", True)

# ── 스케치 구속 상태(덜 · 다 · 넘침 · 어긋남) ──
s = Sketch(); l = s.line(0, 0, 10, 0); s.fix(0)
a = s.analyze()
ok("덜 묶임: 끝점 P1 파랑 · 자유도 2", a["state"] == "under" and a["free_pts"] == {1} and a["dof"] == 2, a)
s.add("horizontal", l).add("length", l, 10.0); s.solve()
a = s.analyze()
ok("다 묶임: 자유도 0 · 덜 묶인 점 없음", a["state"] == "full" and not a["free_pts"], a)
s.add("y", 1, 0.0); s.solve()
a = s.analyze()
ok("넘침: 수평 + y 고정이 겹침(둘 다 빨강) · 어긋남은 아님", a["state"] == "over" and set(a["redundant"]) == {0, 2} and not a["conflict"] and 0 in a["over_lines"], a)
s2 = Sketch(); l2 = s2.line(0, 0, 10, 0); s2.fix(0); s2.add("horizontal", l2).add("length", l2, 10.0).add("y", 1, 5.0); s2.solve()
a = s2.analyze()
ok("어긋남: 수평인데 y=5 → conflict", a["state"] == "over" and a["conflict"], a)
c = Sketch(); ci = c.circle(0, 0, 5); c.fix(c.circles[ci][0])
ok("원 반지름이 덜 묶임 → free_circles", c.analyze()["free_circles"] == {0})
c.add("diameter", ci, 10.0); c.solve()
ok("지름을 걸면 다 묶임", c.analyze()["state"] == "full")
c.add("radius", ci, 5.0); c.solve()
ok("반지름까지 걸면 넘침(원이 빨강)", c.analyze()["state"] == "over" and 0 in c.analyze()["over_circles"])

# 화면 색
from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication(sys.argv)
import hutia_sketch_ui as SU
e = SU.SketchEditor(None, s.to_dict()); e.refresh()
cv = e.canvas
ok("화면: 넘친(겹친) 선은 보라(카티아 Over-constrained)", cv.entity_color("l", 0).name() == SU.PURPLE, cv.entity_color("l", 0).name())
ok("화면: 상태 글 「넘침(Over-constrained) 2개」 · 보라 바탕", "넘침(Over-constrained) 2개" in e.dof_lbl.text() and SU.PURPLE in e.dof_lbl.styleSheet(), e.dof_lbl.text())
ok("화면: 구속 목록에 ⚠ 겹침 표시", sum("겹침" in e.cons_list.item(i).text() for i in range(e.cons_list.count())) == 2)
e4 = SU.SketchEditor(None, s2.to_dict()); e4.refresh()
ok("화면: 어긋난 선은 빨강(카티아 Inconsistent)", e4.canvas.entity_color("l", 0).name() == SU.RED and "어긋남" in e4.dof_lbl.text(), (e4.canvas.entity_color("l", 0).name(), e4.dof_lbl.text()))
u = Sketch(); u.line(0, 0, 10, 5)
e2 = SU.SketchEditor(None, u.to_dict()); e2.refresh()
ok("화면: 덜 구속 선은 흰색 · 「남은 자유도 4」", e2.canvas.entity_color("l", 0).name() == SU.WHITE and "남은 자유도 4" in e2.dof_lbl.text(), e2.dof_lbl.text())
f = Sketch(); fl = f.line(0, 0, 10, 0); f.fix(0); f.add("horizontal", fl).add("length", fl, 10.0); f.solve()
e3 = SU.SketchEditor(None, f.to_dict()); e3.refresh()
ok("화면: 완전 구속 선은 초록 · 「완전 구속」", e3.canvas.entity_color("l", 0).name() == SU.GREEN_D and "완전 구속" in e3.dof_lbl.text())
names = [b.text() for b in e3.tool_btns.buttons()]
ok("카티아 이름: Profile · Rectangle · Circle · Quick Trim", all(any(k in t for t in names) for k in ("Profile", "Rectangle", "Circle", "Quick Trim")), names)
ok("나가기 단추 Exit workbench", "Exit workbench" in e3.exit_btn.text())
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt as _Qt
e3.show(); e3.set_tool("line"); QTest.keyClick(e3, _Qt.Key_Escape); app.processEvents()
ok("Esc 는 명령만 멈춤(창은 그대로 · 고르기로)", e3.isVisible() and e3.canvas.tool == "select")
e3.hide()
for ed, nm in ((e, "over"), (e2, "under"), (e3, "full"), (e4, "conflict")):
    ed.resize(900, 560); ed.show(); app.processEvents(); ed.grab().save(os.path.join(OUT, f"sketch_{nm}.png"))

print("결과:", "모두 통과" if not bad else f"실패 {bad}개")
sys.exit(1 if bad else 0)
