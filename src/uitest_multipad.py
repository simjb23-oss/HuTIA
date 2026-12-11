"""멀티 패드 · 구배 필렛 패드 화면 시험(주철민 2026-12-11) — 실제 창. 단추 자리 · 단추로 더하기 · 트리 · 속성 값 고치기 · 되돌리기.
돌리기: engine/venv/Scripts/python.exe -I -X utf8 uitest_multipad.py [hu-cad/src] [--release]
  --release: 0.5 배포 모양(구배 필렛 패드 숨김)만 본다. 없으면 HUTIA_DFPAD=1 로 둘 다 본다."""
import os, sys, time
RELEASE = "--release" in sys.argv
sys.argv = [a for a in sys.argv if a != "--release"]
os.environ["HUTIA_DFPAD"] = "0" if RELEASE else "1"
SRC = sys.argv[1] if len(sys.argv) > 1 else r"C:\hutia_run\hu-cad\src"
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), SRC]
os.chdir(SRC)
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication.instance() or QApplication(sys.argv)
import hutia_app as A
import hutia_model as M
import hutia_multipad as P
QMessageBox.warning = staticmethod(lambda *a, **k: None); QMessageBox.information = staticmethod(lambda *a, **k: None)
res = []
def ok(name, cond, info=""):
    res.append(bool(cond)); print(("통과 " if cond else "실패 ") + name, info, flush=True)
t0 = time.time()
w = A.Hutia(); w.testing = True; w.show(); app.processEvents()
P.install(w)
hl = w.tabs.widget(w.wb_keys.index("wb_part")).layout()
pad_b = next((b for b, k in w.tool_btns if k in ("pad_sk", "pad") and hl.indexOf(b) >= 0), None)
mb, db = w.multipad_btns.get(P.MP), w.multipad_btns.get(P.DF)
if RELEASE:
    ok("0.5: [패드] 바로 뒤에 [멀티 패드]", pad_b is not None and mb is not None and hl.indexOf(mb) == hl.indexOf(pad_b) + 1)
    ok("0.5: [구배 필렛 패드] 단추 · 메뉴 없음", db is None and P.DF not in w.acts and P.MP in w.acts)
    w.file_new(); app.processEvents(); p = w.doc["parts"][0]
    pts = [[0, 0], [40, 0], [40, 40], [0, 40], [60, 0], [80, 0], [80, 20], [60, 20]]
    lines = [[0, 1], [1, 2], [2, 3], [3, 0], [4, 5], [5, 6], [6, 7], [7, 4]]
    s = M.new_feature(p, "sketch", plane="XY", sk={"pts": pts, "lines": lines, "circles": [], "arcs": [], "splines": [], "cons": [], "fixed": list(range(8))})
    w.rebuild_all(); app.processEvents(); w.sel_feature = (0, s["id"])
    mb.click(); app.processEvents(); f = p["features"][-1]
    ok("0.5: 멀티 패드 단추로 만들어짐", f["type"] == P.MP and w.built[0][0] is not None and w.built[0][0].val().isValid(), w.built[0][1])
    g = M.new_feature(p, P.DF, profile="rect", w=40.0, h=20.0, depth=10.0, draft=5.0, r_side=0.0, r_top=0.0, r_bottom=0.0)
    w.rebuild_all(); app.processEvents()
    ok("0.5: dfpad 가 든 문서도 다시 만들어짐", w.built[0][0] is not None and w.built[0][0].val().isValid() and not w.built[0][1], w.built[0][1])
    w.close(); print(f"\n{sum(res)}/{len(res)} 통과 · {time.time() - t0:.1f}s"); sys.exit(0 if all(res) else 1)
ok("파트 디자인 탭: [패드] 바로 뒤에 [멀티 패드] · [구배 필렛 패드]",
   pad_b is not None and hl.indexOf(mb) == hl.indexOf(pad_b) + 1 and hl.indexOf(db) == hl.indexOf(pad_b) + 2, (mb.text(), db.text()))
ok("편집 메뉴 두 줄", P.MP in w.acts and P.DF in w.acts)

# 스케치 하나에 사각 두 개(40×40, 20×20) — 고른 스케치로 멀티 패드
w.file_new(); app.processEvents(); p = w.doc["parts"][0]
pts = [[0, 0], [40, 0], [40, 40], [0, 40], [60, 0], [80, 0], [80, 20], [60, 20]]
lines = [[0, 1], [1, 2], [2, 3], [3, 0], [4, 5], [5, 6], [6, 7], [7, 4]]
s = M.new_feature(p, "sketch", plane="XY", sk={"pts": pts, "lines": lines, "circles": [], "arcs": [], "splines": [], "cons": [], "fixed": list(range(8))})
w.rebuild_all(); app.processEvents()
n_undo = len(w.undo_stack)
w.sel_feature = (0, s["id"])
mb.click(); app.processEvents()
f = p["features"][-1]
ok("트리에 「멀티 패드.1」 · 그 스케치", f["type"] == P.MP and f["name"] == "멀티 패드.1" and f["params"]["sketch"] == s["id"], f["name"])
ok("영역 두 개가 기본 길이로 채워짐", len(f["params"]["domains"]) == 2 and all(r[2] == 20.0 for r in f["params"]["domains"]), f["params"]["domains"])
sol = w.built[0][0].val()
ok("오류 없이 두 덩어리 · 부피 (1600+400)×20", not w.built[0][1] and abs(sol.Volume() - 40000) < 1, round(sol.Volume()))
ok("앱 되돌리기 한 칸", len(w.undo_stack) == n_undo + 1)
items = w.tree.findItems("멀티 패드.1", A.Qt.MatchContains | A.Qt.MatchRecursive) if hasattr(A, "Qt") else []
if not items:
    from PySide6.QtCore import Qt
    items = w.tree.findItems("멀티 패드.1", Qt.MatchContains | Qt.MatchRecursive)
ok("트리 줄이 보임", len(items) == 1)

# 작은 사각만 길이 35 로 고치기(속성 값) → 다시 계산
small = next(r for r in f["params"]["domains"] if r[0] > 50)
small[2] = 35.0
w.rebuild_all(); app.processEvents()
ok("작은 영역만 35 로", abs(w.built[0][0].val().Volume() - (1600 * 20 + 400 * 35)) < 1 and abs(w.built[0][0].val().BoundingBox().zmax - 35) < 1e-6)

# 구배 필렛 패드 — 같은 스케치를 골라 단추
w.sel_feature = (0, s["id"])
db.click(); app.processEvents()
g = p["features"][-1]
ok("트리에 「구배 필렛 패드.1」 · 스케치 단면", g["type"] == P.DF and g["name"] == "구배 필렛 패드.1" and g["params"]["sketch"] == s["id"], g["name"])
err = w.built[0][1]
ok("오류 없음 · 입체 올바름", not err and w.built[0][0].val().isValid(), err)
# 빼기로 바꾸면 부피가 줄어든다
v_add = w.built[0][0].val().Volume()
g["op"] = "cut"; g["params"]["depth"] = 10.0; g["params"]["z"] = 0.0
w.rebuild_all(); app.processEvents()
ok("빼기로 바꾸면 부피 줄어듦", not w.built[0][1] and w.built[0][0].val().Volume() < v_add - 1000, round(w.built[0][0].val().Volume()))

# 되돌리기 두 번 → 둘 다 없어짐
w.undo(); app.processEvents(); w.undo(); app.processEvents()
ok("되돌리기 → 멀티 패드 · 구배 필렛 패드 없음", not any(x["type"] in (P.MP, P.DF) for x in w.doc["parts"][0]["features"]))

# 스케치 없는 새 문서: 멀티 패드는 안내만, 구배 필렛 패드는 사각 단면으로
w.file_new(); app.processEvents(); n = len(w.doc["parts"][0]["features"])
mb.click(); app.processEvents()
ok("스케치 없으면 멀티 패드 안 생김", len(w.doc["parts"][0]["features"]) == n)
db.click(); app.processEvents()
g2 = w.doc["parts"][0]["features"][-1]
ok("스케치 없으면 사각 단면 구배 필렛 패드", g2["type"] == P.DF and not w.built[0][1] and w.built[0][0] is not None and w.built[0][0].val().isValid(), w.built[0][1])
w.close()
print(f"\n{sum(res)}/{len(res)} 통과 · {time.time() - t0:.1f}s")
sys.exit(0 if all(res) else 1)
