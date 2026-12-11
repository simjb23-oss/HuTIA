"""곡면 설계 보강 화면 시험(곽두팔 2026-12-11) — 메뉴 항목 · 구 · 원통 · 평면 나선 · 축별 크기 · 좌표계 작업을 앱에서 만든다."""
import os, sys, time
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication.instance() or QApplication(sys.argv)
import hutia_app as A
import hutia_gsd_ui as GU
QMessageBox.warning = staticmethod(lambda *a, **k: None); QMessageBox.information = staticmethod(lambda *a, **k: None)
res = []
def ok(name, cond, info=""):
    res.append(cond); print(("통과 " if cond else "실패 ") + name, info)
t0 = time.time()
w = A.Hutia(); w.show(); app.processEvents()
ok("메뉴 항목 9개", all(t in w.gsd_tb_actions for t in ("구 곡면", "원통 곡면", "연결 곡선", "평면 나선", "힐링", "곡면 꿰매기", "축별 크기", "조합 곡선", "척추선")), sorted(w.gsd_tb_actions)[:30])
ok("작업 이름표", all(k in GU.OPS for k in ("sphere", "cylinder", "connect", "affinity", "heal", "sew", "spiral", "combine", "spine")))
ok("삽입 → 좌표계", "axis_system" in w.acts)
def built(o):
    return w.gsd_built.get(o["id"], (None, "?"))
# 구 · 원통(고른 것 없이)
w._extra_answer = {"r": 12.0}; o = w.gsd_extra["sphere"](); b = built(o)
ok("구 곡면", b[0] is not None and abs(b[0].Area() - 4 * 3.14159 * 144) < 2, b[1])
w._extra_answer = {"r": 5.0, "l1": 10.0}; o = w.gsd_extra["cylinder"](); b = built(o)
ok("원통 곡면", b[0] is not None and abs(b[0].Area() - 2 * 3.14159 * 5 * 10) < 1, b[1])
# 평면 나선(고른 것 없이 → 원점 XY)
w._extra_answer = {"mode": "angle_radius", "r0": 5.0, "r1": 30.0, "turns": 3.0}; o = w.gsd_extra["spiral"](); b = built(o)
exp = 3.14159 * (5 + 30) * 3   # 아르키메데스 나선 길이 어림(평균 반지름 × 2π × 바퀴)
ok("평면 나선", b[0] is not None and abs(b[0].Length() - exp) / exp < 0.02, (b[1], round(exp, 1)))
# 조합 곡선(조태산 hutia_gsd_combine): 원통 아래 원(Z 법선) × 구의 자오선(Y 법선)
w._extra_answer = {"r": 5.0, "l1": 10.0}; oc = w.gsd_extra["cylinder"]()
w._extra_answer = {"r": 12.0}; osp = w.gsd_extra["sphere"]()
def _pick_edge(o, want):
    sh = built(o)[0]
    for i, e in enumerate(sh.Edges()):
        if want(e):
            return i
ic = _pick_edge(oc, lambda e: e.geomType() == "CIRCLE" and abs(e.Center().z) < 1e-6)
im = _pick_edge(osp, lambda e: e.geomType() == "CIRCLE")
w.sel_items = []; w.gsd_sel = [(oc["id"], "edge", ic), (osp["id"], "edge", im)]; w.gsd_seq = {}
o = w.gsd_extra["combine"](); b = built(o)
ok("조합 곡선", o is not None and b[0] is not None and len(b[0].Edges()) > 0, b[1])
w.gsd_sel = [(oc["id"], "edge", ic)]; o = w.gsd_extra["combine"]()
ok("조합 곡선: 곡선 하나면 안내", o is None and "조합 곡선" in w.statusBar().currentMessage())
# 척추선: 점 셋(좌표) → 그 점들을 지나는 매끈한 선
pids = [GU.add_op(w, "point", [], {"mode": "xyz", "x": x, "y": 0.0, "z": z})["id"] for x, z in ((0, 0), (10, 5), (20, 0))]
w.gsd_sel = [(i, "vertex", 0) for i in pids]; o = w.gsd_extra["spine"](); b = built(o)
ok("척추선(점 3개)", b[0] is not None and 21 < b[0].Length() < 26, b[1])
w.gsd_sel = []
# 축별 크기: 예제 조립을 열고 부품 면 하나 고르고
w.file_open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "juicer_4parts.hutia")); app.processEvents()
w.sel_items = [(0, "face", 0)]; w.gsd_pos = {}; w._extra_answer = {"sx": 2.0, "sy": 1.0, "sz": 1.0}
vol0 = w.built[0][0].val().Volume(); o = w.gsd_extra["affinity"](); b = built(o)
ok("축별 크기 2×1×1 → 부피 약 2배", b[0] is not None and abs(b[0].Volume() - 2 * vol0) / (2 * vol0) < 0.03, (b[1], round(b[0].Volume() / vol0, 3) if b[0] is not None else None))   # 비균일 배율은 곡면을 근사해 1~2% 차이
# 입력이 모자라면 알림만
w.sel_items = []; o = w.gsd_extra["connect"](); ok("연결 곡선: 고른 것 없으면 안내", o is None and "연결 곡선" in w.statusBar().currentMessage())
o = w.gsd_extra["heal"](); ok("힐링: 고른 것 없으면 안내", o is None and "힐링" in w.statusBar().currentMessage())
# 좌표계 작업(삽입 메뉴)
n0 = len(w.doc["parts"][0]["features"]); w.acts["axis_system"].trigger(); app.processEvents()
feats = w.doc["parts"][0]["features"]
ok("좌표계 작업 추가", len(feats) == n0 + 1 and feats[-1]["type"] == "axis", [f["type"] for f in feats])
nerr = sum(len(b_[1]) for b_ in w.built)
ok("다시 만들어도 오류 없음", nerr == 0, nerr)
# 스케치 축선 화면 모듈 붙음
import hutia_sketch_ui as SU
ok("스케치 축선 화면(춘배) 붙음", getattr(SU.SketchEditor, "_axis_patched", False))
print(f"\n{sum(res)}/{len(res)} 통과 · {time.time() - t0:.1f}s")
sys.exit(0 if all(res) else 1)
