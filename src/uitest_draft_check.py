# 구배 분석 화면 시험(주철민 2026-12-11) — 앱을 띄워 상자 → 도구 › 구배 분석 → 색 · 표 · 강조 · 구배 주기 · 방향 X · 고른 면 방향
import os
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
for cand in [os.environ.get("HUTIA_SRC", ""), r"C:\hutia_run\hu-cad\src"]:
    if cand and os.path.exists(os.path.join(cand, "hutia_app.py")):
        sys.path.insert(0, cand); os.chdir(cand); break
import numpy as np  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
import hutia_app as H  # noqa: E402
import hutia_draft_check as DC  # noqa: E402
import hutia_draft_check_ui as DCU  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv); app.setStyleSheet(H.STYLE)
res = []


def check(n, c, m=""):
    res.append(bool(c)); print(("통과 " if c else "실패 ") + n, "" if c else m, flush=True)


def colors(w, p):
    """그 부품 면 actor 의 cell 색 → {면 번호: 색 집합}."""
    from vtkmodules.util.numpy_support import vtk_to_numpy
    out = {}
    for a, info in w.pick_index.items():
        if info[1] == "face" and info[0] == p:
            pd = info[3]; arr = pd.GetCellData().GetArray("draft_rgb")
            if arr is None:
                return {}
            rgb = vtk_to_numpy(arr); f = vtk_to_numpy(pd.GetCellData().GetArray("face"))
            for c, i in zip(map(tuple, rgb), f):
                out.setdefault(int(i), set()).add(c)
    return out


w = H.Hutia(); w.resize(1400, 900); w.show(); w.testing = True; QTest.qWait(300)
P = DCU.install(w)
check("도크 · 도구 메뉴 「구배 분석」", w.dock_draft is not None and w.acts.get("draft_check") is not None
      and (not isinstance(getattr(w, "menus", None), dict) or w.acts["draft_check"] in w.menus["tools"].actions()))
check("두 번 붙여도 하나", DCU.install(w) is P)
w.acts["draft_check"].trigger(); QTest.qWait(100)
check("기본값: 빼기 방향 Z · 최소 각 1°", P.dir.currentData() == "Z" and abs(P.min.value() - 1) < 1e-9)

w.file_new(); w.add_feature("pad"); QTest.qWait(200)
pi = w.cur_part
r = P.run(); QTest.qWait(100)
check("상자 분석: 옆 4 노랑 · 위 초록 · 바닥", r and r["counts"] == {"green": 1, "yellow": 4, "red": 0, "bottom": 1}, r and r["counts"])
col = colors(w, pi)
Y, G, B = DC.COLORS["yellow"], DC.COLORS["green"], DC.COLORS["bottom"]
check("화면 색: 옆면 노랑 · 윗면 초록 · 바닥 회색", col and sorted(len(v) for v in col.values()) == [1] * 6
      and sum(1 for v in col.values() if v == {Y}) == 4 and sum(1 for v in col.values() if v == {G}) == 1 and sum(1 for v in col.values() if v == {B}) == 1,
      col)
check("표: 6줄 · 노랑 먼저", P.table.rowCount() == 6 and P.table.item(0, 2).text() == DC.NAMES["yellow"])
check("파팅 후보 선 그려짐(바닥 모서리)", P.line_actor is not None and len(r["parting"]["edges"]) == 4)
P.pick_row(0); QTest.qWait(50)
hl = P.table.item(0, 0).data(0x0100)
check("노랑 줄 누르면 그 면만 하늘색", colors(w, pi).get(hl) == {DCU.HILITE} and sum(1 for v in colors(w, pi).values() if DCU.HILITE in v) == 1)
check("[구배 주기] 켜짐", P.draft_btn.isEnabled())

n0 = len(w.doc["parts"][pi]["features"])
f = P.give_draft(); QTest.qWait(200)
check("구배 주기: 작업 하나 늘고 오류 없음", f is not None and len(w.doc["parts"][pi]["features"]) == n0 + 1 and not w.built[pi][1], w.built[pi][1])
check("구배 주기 뒤 다시 재면 네 옆면 초록", P.result["counts"]["green"] == 5 and P.result["counts"]["yellow"] == 0, P.result["counts"])
check("구배 주기 뒤 [구배 주기] 꺼짐", not P.draft_btn.isEnabled())

P.dir.setCurrentIndex(P.dir.findData("X")); r = P.run(); QTest.qWait(50)
check("빼기 방향 X: 판정 바뀜", r["counts"] != {"green": 5, "yellow": 0, "red": 0, "bottom": 1} and r["counts"]["bottom"] == 1, r["counts"])
P.dir.setCurrentIndex(P.dir.findData("vec")); P.vx.setValue(0); P.vy.setValue(0); P.vz.setValue(-1); r = P.run()
check("직접 입력 (0,0,−1): 윗면이 바닥, 옆면 빨강", r["counts"]["bottom"] == 1 and r["counts"]["red"] == 4, r["counts"])
top = next(x["index"] for x in DC.analyze(w.built[pi][0], "Z")["faces"] if x["min"] > 89)
w.sel_items = [(pi, "face", top)]
P.dir.setCurrentIndex(P.dir.findData("face")); r = P.run()
check("고른 면(윗면) 법선 = Z 와 같은 판정", r and r["counts"]["green"] == 5, r and r["counts"])
w.sel_items = []
check("면을 안 고르면 글로 알림", P.run() is None and "면" in P.info.text(), P.info.text())
P.clear(); QTest.qWait(50)
check("색 지우기: 선 · 표 비움", P.line_actor is None and P.table.rowCount() == 0 and colors(w, pi) == {})

print(f"\n{sum(res)}/{len(res)} 통과")
sys.exit(0 if all(res) else 1)
