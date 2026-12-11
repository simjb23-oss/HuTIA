# 도면 작업대(카티아 Drafting 순서) 자가시험 (주철민)
# 실행: engine/venv/Scripts/python.exe -I -X utf8 src/selftest_drafting.py   (1분쯤, OPENBLAS_NUM_THREADS=1 권장)
import sys, os, json
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_library as L
import hutia_drafting as DR

bad = 0
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out", "drafting")
os.makedirs(OUT, exist_ok=True)


def ok(n, c, m=""):
    global bad
    if not c:
        bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


def raises(fn):
    try:
        fn()
    except DR.DraftError as e:
        return str(e)
    return None


doc = L.make("드럼")
dw = DR.new_drawing(doc, "드럼")
ok("새 도면: Drawing.1 / Sheet.1(A3 · ISO)", [t for _, t, _ in DR.tree(dw)][:2] == ["Drawing.1", "Sheet.1  (A3 · - · ISO 3각법)  ◀ 활성"], DR.tree(dw)[:2])
# 카티아처럼 순서를 지킨다
ok("정면도 없이 투상도 → 막음", raises(lambda: DR.add_projection_view(dw, doc, "top")) is not None)
ok("정면도 없이 단면도 → 막음", raises(lambda: DR.add_section_view(dw, doc)) is not None)
ok("정면도 없이 치수 생성 → 막음", raises(lambda: DR.generate_dimensions(dw)) is not None)
ok("없는 기준 평면 → 막음", raises(lambda: DR.add_front_view(dw, doc, "AB")) is not None)

fr = DR.add_front_view(dw, doc, "XZ")
ok("정면도(zx 평면) · 활성 뷰 · 척도 1:1", fr["id"] == "Front view" and dw["active_view"] == "Front view" and DR.sheet(dw)["scale"] == 1.0, DR.sheet(dw)["scale"])
top = DR.add_projection_view(dw, doc, "top")
ok("투상도: 평면도(Top view)는 정면도 위 · 같은 가로 자리(3각법)", top["pos"][0] == fr["pos"][0] and top["pos"][1] > fr["pos"][1])
ok("평면도는 위에서 봄(보는 방향 +Z)", tuple(top["dir"]) == (0.0, 0.0, 1.0), top["dir"])
rv = DR.add_projection_view(dw, doc, pos=(fr["pos"][0] + 150, fr["pos"][1] + 5))
ok("누른 자리로 방향 정하기: 오른쪽 → Right view · 세로 자리 맞춤", rv["side"] == "right" and rv["pos"][1] == fr["pos"][1], rv["id"])
ok("우측면도는 +X 에서 봄", tuple(rv["dir"]) == (1.0, 0.0, 0.0))
gone = DR.delete_view(dw, rv["id"])
ok("뷰 지우기", gone == ["Right view"] and all(v["id"] != "Right view" for v in DR.sheet(dw)["views"]))
DR.activate(dw, top["id"])
sec = DR.add_section_view(dw, doc)
ok("단면도 A-A: 평면도에서 자름 · 앞에서 봄 · 리브 피한 각도", sec["id"] == "Section view A-A" and sec["parent"] == "Top view", (sec["dir"], sec["cut"]))
g = DR.geometry(dw, doc, sec)
ok("단면도에 빗금 고리", len(g["loops"]) >= 1, len(g["loops"]))
ok("단면도는 정면도 오른쪽 같은 높이", abs(sec["pos"][1] - fr["pos"][1]) < 1e-6 and sec["pos"][0] > fr["pos"][0], sec["pos"])
DR.activate(dw, sec["id"])
det = DR.add_detail_view(dw, doc)
ok("상세도 B: 단면에서 · 척도 5:1 · 벽과 바닥 모서리", det["label"] == "B" and det["scale"] == 5.0 and det["parent"] == sec["id"], det["center"])
ok("상세도 안에 또 상세도 → 막음", raises(lambda: DR.add_detail_view(dw, doc, parent=det["id"])) is not None)
ok("드럼은 기운 면이 없어 보조 투상도를 막음", raises(lambda: DR.add_auxiliary_view(dw, doc, parent=fr["id"])) is not None)
DR.activate(dw, fr["id"])
DR.generate_dimensions(dw); DR.frame_title_block(dw)
sh = DR.render_sheet(dw, doc)
m = sh.meta
ok("트리: Drawing → Sheet → 만든 차례의 뷰 → Background", m["tree"][2:] == ["Front view(정면도)  ◀ 활성 뷰", "Top view(평면도)", "Section view A-A(단면도)",
                                                                    "Detail view B(상세도)  [5:1]", "Background view(표제란 · 개정 표 · 주기)"], m["tree"])
for want in ("높이 90 ±0.3", "바깥 Ø78 ±0.3", "안지름 Ø73 ±0.3", "속 깊이 87.5 ±0.3", "벽 t2.5 ±0.1", "바닥 t2.5 ±0.1",
             "Ø12 H7 (+0.018/0) 관통", "12-Ø4 ±0.1 관통", "PCD Ø54"):
    ok(f"  치수 생성: {want}", want in m["dims"], m["dims"])
for want in ("평면도 0.2", "평행도 0.4 | A", "원주 흔들림 0.1 | B", "직각도 Ø0.4 | A", "동심도 Ø0.05 | B", "위치도 Ø0.2 | A | B"):
    ok(f"  기하공차: {want}", want in m["gdt"], m["gdt"])
T = [it[3] for it in sh.items if it[0] == "text"]
for w in ("HUROM", "드럼 부품도", "정면도", "평면도", "단면 A-A", "상세도 B (5:1)", "주기"):
    ok(f"  종이에 글: {w}", any(w in t for t in T))
fr_ = sh.frames
ok("뷰 틀이 서로 겹치지 않음", all(not DR._overlap(fr_[a], fr_[b], 0) for a in fr_ for b in fr_ if a < b), fr_)
ok("모든 그림이 종이 안", all(0 <= x <= sh.w and 0 <= y <= sh.h for it in sh.items if it[0] == "line" for x, y in it[1]))
# 정면도를 옮기면 평면도가 줄을 맞춰 따라옴
DR.move_view(dw, fr["id"], fr["pos"][0] + 10, fr["pos"][1])
ok("정면도를 옮기면 평면도가 따라옴(정렬 유지)", top["pos"][0] == fr["pos"][0])
DR.move_view(dw, top["id"], 0, top["pos"][1] + 3)
ok("평면도는 위아래로만 움직임", top["pos"][0] == fr["pos"][0])
DR.move_view(dw, fr["id"], fr["pos"][0] - 10, fr["pos"][1]); DR.move_view(dw, top["id"], 0, top["pos"][1] - 3)
# 저장 · 다시 열기
dw2 = json.loads(json.dumps(DR.save(dw)))
sh2 = DR.render_sheet(dw2, doc)
ok("JSON 저장 뒤 다시 그려도 같은 치수", sh2.meta["dims"] == m["dims"])
# 치수가 모양을 따라옴
d2 = L.make("드럼", drum_d=100, wall=3, axle_d=16)
sh3 = DR.render_sheet(json.loads(json.dumps(DR.save(dw))), d2)
ok("같은 도면 기록에 드럼 지름 100 · 벽 3 → 치수도 따라옴(Update)", "바깥 Ø100 ±0.3" in sh3.meta["dims"] and "벽 t3 ±0.1" in sh3.meta["dims"], sh3.meta["dims"])
for ext in ("pdf", "dxf", "png"):
    p = os.path.join(OUT, f"drum_drafting.{ext}")
    DR.export(dw, doc, p)
    ok(f"내보내기 {ext}", os.path.getsize(p) > 5000, os.path.getsize(p))
# 한 번에(View Creation Wizard)도 같은 순서
wz = DR.wizard(doc, "드럼")
ok("한 번에: 정면도 → 평면도 → 단면 → 상세", [v["id"] for v in DR.sheet(wz)["views"]] == ["Front view", "Top view", "Section view A-A", "Detail view B"])
ok("단계 기록이 카티아 순서", wz["steps"][:5] == ["New Drawing", "Front View", "Projection View", "Section View", "Detail View"], wz["steps"])

# ── 화면 ──
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
app = QApplication.instance() or QApplication(sys.argv)
import hutia_drafting_ui as DU
w = DU.DraftingWindow(None, doc, "드럼")
w.resize(1360, 820); w.show(); app.processEvents()
names = [b.text() for b in w.tool_btns.values()]
ok("화면: 카티아 이름(Front View · Projection View · Section View · Detail View)", all(any(k in t for t in names) for k in ("Front View", "Projection View", "Section View", "Detail View")), names)
w.next_plane = "XZ"; w.set_tool("front"); w.paper_click(80, 90)
ok("화면: [정면도] → 종이 누르기 → 트리에 Front view", any("Front view" in w.tree.topLevelItem(0).child(0).child(i).text(0) for i in range(w.tree.topLevelItem(0).child(0).childCount())))
fv = DR.view(w.dw, "Front view")
w.set_tool("projection"); w.paper_click(fv["pos"][0], fv["pos"][1] + 120)
ok("화면: [투상도] 정면도 위를 누르면 Top view", any(v["id"] == "Top view" for v in DR.sheet(w.dw)["views"]))
tv = DR.view(w.dw, "Top view")
w.activate("Top view")
ok("화면: 두 번 누르기 = 활성 뷰(트리 빨강)", w.dw["active_view"] == "Top view")
w.set_tool("section"); cx, cy = tv["pos"]
w.paper_click(cx - 30, cy); w.paper_click(cx + 30, cy); w.paper_click(fv["pos"][0] + 120, fv["pos"][1])
ok("화면: [단면도] 두 점 → 놓을 자리 → Section view A-A", any(v["id"] == "Section view A-A" for v in DR.sheet(w.dw)["views"]), w.msg.text())
w.activate("Section view A-A")
w.set_tool("detail"); sv = DR.view(w.dw, "Section view A-A")
c0 = DR.P(w.dw, doc, sv)(*DR._inner_corner(w.dw, doc, sv)[:2])
w.paper_click(*c0); w.paper_click(c0[0] + 7, c0[1]); w.paper_click(320, 150)
ok("화면: [상세도] 가운데 → 둘레 → 놓을 자리 → Detail view B", any(v["id"] == "Detail view B" for v in DR.sheet(w.dw)["views"]), w.msg.text())
w.activate("Front view"); w.gen_dims(); w.title_block(); app.processEvents()
ok("화면: [치수 생성] · [표제란] 뒤 치수가 종이에", "높이 90 ±0.3" in w.sh.meta["dims"] and "HUROM" in [it[3] for it in w.sh.items if it[0] == "text"])
n = len(DR.sheet(w.dw)["views"])
w.undo(); w.undo()
ok("화면: Ctrl+Z 두 번 → 표제란 · 치수 빠짐", not DR.sheet(w.dw)["dims"] and not DR.sheet(w.dw)["title_block"])
w.redo(); w.redo()
ok("화면: Ctrl+Y 두 번 → 다시 들어옴", DR.sheet(w.dw)["dims"] and DR.sheet(w.dw)["title_block"])
w.sel = None; w.pick("Detail view B"); w.delete_selected()
ok("화면: 트리에서 고르고 Del → 상세도 지움", len(DR.sheet(w.dw)["views"]) == n - 1)
w.undo()
w.pick("Section view A-A"); w.paper.fit(); app.processEvents()
w.grab().save(os.path.join(OUT, "drafting_window.png"))
ok("화면 사진 drafting_window.png", os.path.getsize(os.path.join(OUT, "drafting_window.png")) > 20000)

print("결과:", "모두 통과" if not bad else f"실패 {bad}개")
sys.exit(1 if bad else 0)
