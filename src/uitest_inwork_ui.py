# 작업 개체 트리 메뉴 화면 시험(주철민 2026-12-11) — 실제 창(VTK). 돌리기: python -I -X utf8 uitest_inwork_ui.py [src 경로]
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1] if len(sys.argv) > 1 else r"C:\hutia_run\hu-cad\src"
sys.path[:0] = [HERE, SRC]
os.chdir(SRC)
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
import hutia_app as H, hutia_model as M, hutia_inwork as W
import hutia_inwork_ui as UI

app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)


w = H.Hutia(); w.resize(1280, 800); w.show(); w.testing = True; QTest.qWait(300)
p = M.new_part("판")
M.new_feature(p, "pad", profile="rect", w=60.0, h=40.0, depth=10.0)   # f1
M.new_feature(p, "hole", d=10.0, x=0.0, y=0.0)                         # f2
M.new_feature(p, "fillet", r=1.0, sel="|Z")                            # f3
w.doc["parts"] = [p]; w.cur_part = 0; w.rebuild_all(); QTest.qWait(100)
ui = UI.install(w)
check("install 두 번 불러도 하나", UI.install(w) is ui)
ids = lambda: [f["id"] for f in w.doc["parts"][0]["features"]]


def menu(fid):
    return w.pd_bench.menu_for(ui._item(0, fid))


def act(fid, text_or_name):
    m = menu(fid)
    a = next((a for a in m.actions() if a.objectName() == text_or_name or a.text() == text_or_name), None)
    return m, a


m, a = act("f2", "inwork_define")
check("메뉴에 「작업 개체로 정의」", a is not None and a.isEnabled())
check("원래 메뉴 항목도 그대로(고치기 · 여기까지 보기)", {"고치기…", "여기까지 보기"} <= {x.text() for x in m.actions()})
check("작업 개체가 없으면 「풀기」 없음", not any(x.objectName() == "inwork_clear" for x in m.actions()))
a.trigger(); QTest.qWait(50)
part = w.doc["parts"][0]
check("f2 가 작업 개체", part.get("in_work") == "f2")
check("f3 은 건너뜀(after_work)", W.skipped(part) == ["f3"])
it2, it3 = ui._item(0, "f2"), ui._item(0, "f3")
check("트리: 작업 개체 줄 표시 · 굵게", it2.text(0).endswith(UI.TAG) and it2.font(0).bold(), it2.text(0))
check("트리: 뒤 작업 회색 「· 」", it3.text(0).startswith("· ") and it3.foreground(0).color().name() == "#9e9e9e", it3.text(0))
check("상태 줄 안내", "작업 개체" in w.statusBar().currentMessage(), w.statusBar().currentMessage())
check("되돌리기 한 칸 쌓임", len(w.undo_stack) >= 1)
m, a = act("f2", "inwork_define")
check("이미 작업 개체인 줄에선 「정의」 꺼짐", a is not None and not a.isEnabled())

# 새 작업은 작업 개체 바로 뒤
f = M.new_feature(w.doc["parts"][0], "chamfer", d=1.0, sel=">Z"); w.rebuild_all(); QTest.qWait(50)
check("새 작업은 작업 개체 바로 뒤 · 새 작업 개체", ids()[2] == f["id"] and w.doc["parts"][0]["in_work"] == f["id"], ids())

# 작업 개체 바로 뒤로 옮기기 — f1 은 다른 작업이 기대므로 막혀야 한다
m, a = act("f1", "inwork_move")
n_undo = len(w.undo_stack)
a.trigger(); QTest.qWait(50)
check("기대는 작업이 있는 f1 은 못 옮김 · 순서 그대로", ids()[0] == "f1", ids())
check("못 옮기면 빨간 상태 줄", "fdecea" in w.statusBar().styleSheet(), w.statusBar().currentMessage())
check("못 옮기면 되돌리기 칸이 안 늘어남", len(w.undo_stack) == n_undo)

check("못 옮겨도 작업 개체는 그대로", w.doc["parts"][0].get("in_work") == f["id"], w.doc["parts"][0].get("in_work"))

# 풀기
m, a = act("f2", "inwork_clear")
check("작업 개체가 있으면 「풀기」 보임", a is not None)
a.trigger(); QTest.qWait(50)
part = w.doc["parts"][0]
check("풀면 in_work 없음 · 건너뜀 없음", part.get("in_work") is None and not W.skipped(part))
check("풀면 오류 없이 다시 만듦", not {k: v for k, v in w.built[0][1].items() if v != W.SKIP_MSG}, w.built[0][1])
check("트리 표시 지워짐", not any(ui._item(0, x).text(0).endswith(UI.TAG) for x in ids()))

# 위로 · 아래로는 안전한 옮기기로
# (풀고 난 뒤) f1 f2 f4(모따기 >Z) f3(필렛 |Z)
m, a = act("f3", "위로 옮기기")
a.trigger(); QTest.qWait(50)
check("모따기를 깨는 위로 옮기기는 되돌림 · 빨간 줄", ids() == ["f1", "f2", "f4", "f3"] and "fdecea" in w.statusBar().styleSheet(), ids())
m, a = act("f4", "위로 옮기기")
a.trigger(); QTest.qWait(50)
check("f4 위로 → 구멍 앞", ids() == ["f1", "f4", "f2", "f3"], ids())
check("옮기면 초록 상태 줄", "e8f5ec" in w.statusBar().styleSheet(), w.statusBar().currentMessage())
m, a = act("f4", "아래로 옮기기")
a.trigger(); QTest.qWait(50)
check("f4 아래로 → 제자리", ids() == ["f1", "f2", "f4", "f3"], ids())
check("옮긴 뒤 오류 없음", not w.built[0][1], w.built[0][1])

# 되돌리기
w.undo(); QTest.qWait(50)
check("되돌리기 → 옮기기 전 순서", ids() == ["f1", "f4", "f2", "f3"], ids())

print(f"\nuitest_inwork_ui {sum(ok)}/{len(ok)}")
w.close()
sys.exit(0 if all(ok) else 1)
