# 도면 보강 3 자체 시험(김호철 2026-12-11 · 구멍 표 개수 칸 김일) — 용접 기호 · 구멍 표(작업대) · 부분 단면 「구멍 축까지」 · 하나씩 고치기/지우기
# 쓰기: python -X utf8 selftest_drafting_annot.py   (원본 src 에 두거나, src 를 PYTHONPATH 에)
import sys, os, math
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
SRC = os.environ.get("HUTIA_SRC", r"C:\hutia_run\hu-cad\src")
if os.path.isdir(SRC) and SRC not in sys.path:
    sys.path.insert(1, SRC)
import hutia_model as M
import hutia_drafting as DR
import hutia_drafting_more as DM
import hutia_drafting_plus as DP  # noqa: F401  (붙는 차례 그대로)
import hutia_drafting_annot as DA

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "out")
os.makedirs(OUT, exist_ok=True)
ok = []


def check(n, c, m=""):
    ok.append(bool(c)); print(("통과 " if c else "실패 ") + n, "" if c else m, flush=True)


def raises(fn):
    try:
        fn()
    except DR.DraftError as e:
        return str(e)
    return None


doc = M.new_doc(); part = doc["parts"][0]; part["name"] = "판"
M.new_feature(part, "pad", profile="rect", w=120.0, h=60.0, depth=20.0)
M.new_feature(part, "hole", d=10.0, x=-30.0, y=-15.0); M.new_feature(part, "hole", d=8.0, x=30.0, y=15.0)
M.new_feature(part, "hole", d=10.0, x=30.0, y=-15.0)
dw = DR.new_drawing(doc, "판"); DR.sheet(dw)["scale"] = 1.0
fv = DR.add_front_view(dw, doc, "XY", (150, 200))

# ── 구멍 표 ──
rows = DA.hole_rows(dw, doc, fv["id"])
check("구멍 표: 구멍 3개 찾음", len(rows) == 3, rows)
tags = {r["tag"]: r for r in rows}
check("구멍 표: 큰 지름 먼저 A(Ø10 ×2) · B(Ø8)", set(tags) == {"A1", "A2", "B1"} and tags["A1"]["dia"] == 10 and tags["B1"]["dia"] == 8, list(tags))
check("구멍 표: X · Y = 외형 왼쪽 아래에서(A1 30,15 · A2 90,15 · B1 90,45)",
      all(abs(tags[t]["x"] - x) < 1e-3 and abs(tags[t]["y"] - y) < 1e-3 for t, x, y in (("A1", 30, 15), ("A2", 90, 15), ("B1", 90, 45))),
      [(r["tag"], round(r["x"], 3), round(r["y"], 3)) for r in rows])
check("구멍 표: 관통이면 깊이 없음", all(r["depth"] is None for r in rows), [r["depth"] for r in rows])
ht = DA.add_hole_table(dw, doc, fv["id"], (300, 270))
sh = DR.render_sheet(dw, doc)
txt = [it[3] for it in sh.items if it[0] == "text"]
check("구멍 표: 그림에 표 · 기호(A1 · A2 · B1 · Ø10 · 관통)", sh.meta.get("hole_tables") == 1 and all(any(k == t for t in txt) for k in ("A1", "A2", "B1"))
      and any("Ø10" in t for t in txt) and any("관통" in t for t in txt), txt[-20:])
check("구멍 표: 누르면 골라짐(표 안)", DM.pick_item(dw, 310, 265) == ht["id"])
# 개수 칸(김일 2026-12-11): A 묶음 2 · B 묶음 1, 묶음 첫 줄에만
check("구멍 표: 줄마다 개수(A 2 · B 1)", {r["tag"]: r.get("qty") for r in ht["rows"]} == {"A1": 2, "A2": 2, "B1": 1}, [(r["tag"], r.get("qty")) for r in ht["rows"]])
check("구멍 표: 머리 줄에 「개수」 · 그림에 2 · 1", "개수" in txt and "2" in txt and "1" in txt, txt[-24:])
_old = [dict(r) for r in ht["rows"]]
for r in _old: r.pop("qty", None)
class _S:
    def __init__(s): s.items = []
    def rect(s, *a, **k): pass
    def line(s, *a, **k): pass
    def text(s, x, y, t, *a, **k): s.items.append(t)
_s = _S(); DA.hole_table_qty(_s, _old, (0, 100), "기준")
check("구멍 표: 옛 기록(개수 없음)도 같은 글자를 세어 채움", _s.items.count("2") >= 1 and "1" in _s.items, _s.items)
M.new_feature(part, "hole", d=6.0, x=-30.0, y=15.0)
sh = DR.render_sheet(dw, doc)
check("구멍 표: 3D 에 구멍 더하면 표도 4줄(C1 Ø6)", len(ht["rows"]) == 4 and any(r["tag"] == "C1" and r["dia"] == 6 for r in ht["rows"]), [r["tag"] for r in ht["rows"]])
DM.edit_item(dw, doc, ht["id"], origin="center")
check("구멍 표: 기준을 가운데로 → A1 = (-30, -15)", any(r["tag"] == "A1" and abs(r["x"] + 30) < 1e-3 and abs(r["y"] + 15) < 1e-3 for r in ht["rows"]))
check("구멍 표: 모르는 기준은 오류", raises(lambda: DM.edit_item(dw, doc, ht["id"], origin="왼쪽")) is not None)
check("구멍 표: 구멍이 안 보이는 뷰는 거절", raises(lambda: DA.add_hole_table(dw, doc, DR.add_projection_view(dw, doc, "bottom", (150, 90), fv["id"])["id"], (20, 20))) is not None)
part["features"].pop()   # Ø6 구멍 다시 뺌

# ── 용접 기호 ──
w1 = DA.add_weld(dw, (100, 150), (120, 165), wtype="fillet", side="both", size="5", length="50", all_around=True, field=True, tail="CO2")
sh = DR.render_sheet(dw, doc)
wl = [it for it in sh.items if it[0] == "line" and it[5] == "WELD"]
check("용접: 그림에 기선 · 양쪽 필렛 삼각형 2 · 둘레 원 · 깃대 · 꼬리", sh.meta.get("welds") == 1 and len(wl) >= 6, len(wl))
check("용접: 화살표 · 깃발(채움)", sum(1 for it in sh.items if it[0] == "fill") >= 2)
wt = [it[3] for it in sh.items if it[0] == "text" and it[-1] == "WELD"]
check("용접: 크기 5 · 길이 50 양쪽 · 꼬리 CO2", wt.count("5") == 2 and wt.count("50") == 2 and "CO2" in wt, wt)
tri = [it[1] for it in wl if len(it[1]) == 3]
ys = sorted(round(p[1] - 165, 3) for t in tri for p in t if abs(p[1] - 165) > 1e-6)
check("용접: 위(+3.2) · 아래(−3.2) 한 개씩", ys and min(ys) < 0 < max(ys) and abs(max(ys) - DA.SYM_H) < 1e-6, ys)
check("용접: 기선은 화살표 반대쪽(오른쪽)으로 22", any(len(it[1]) == 3 and abs(it[1][2][0] - 142) < 1e-6 for it in wl))
check("용접: 화살 선을 누르면 골라짐", DM.pick_item(dw, 110, 157.5) == w1["id"])
DM.edit_item(dw, doc, w1["id"], wtype="spot", side="arrow", size="", length="", all_around=False, field=False, tail="")
sh = DR.render_sheet(dw, doc)
circ = [it for it in sh.items if it[0] == "line" and it[5] == "WELD" and len(it[1]) == 41]
check("용접: 점 용접으로 고치면 기선 위 가운데 원", len(circ) == 1 and abs(sum(p[1] for p in circ[0][1]) / 41 - 165) < 0.1)
check("용접: 모르는 종류 · 쪽은 오류", raises(lambda: DA.add_weld(dw, (0, 0), (10, 10), wtype="레이저")) is not None
      and raises(lambda: DM.edit_item(dw, doc, w1["id"], side="위")) is not None)
check("용접: 너무 짧은 화살 거절", raises(lambda: DA.add_weld(dw, (0, 0), (1, 1))) is not None)
DM.move_item(dw, w1["id"], 10, 0)
check("용접: 옮기기(끝 · 꺾인 곳 같이)", DM.abs_pt(dw, w1, "p") == (110, 150) and DM.abs_pt(dw, w1, "q") == (130, 165))
w2 = DA.add_weld(dw, (200, 150), (180, 160), view=fv["id"], wtype="v", side="other", size="6")
check("용접: 왼쪽으로 꺾으면 기선도 왼쪽", DA._weld_geo(dw, w2)[2][0] < 180 and DA.weld_label(w2).startswith("V형"))
fv["pos"] = [160, 200]
check("용접: 뷰에 붙인 것은 뷰와 같이 옮겨 감", DM.abs_pt(dw, w2, "p") == (210, 150))
fv["pos"] = [150, 200]
DM.delete_item(dw, w2["id"])
import hutia_drawing as D
D.render(DR.render_sheet(dw, doc), os.path.join(OUT, "selftest_annot_sheet.png"))
dw3 = DR.new_drawing(doc, "판")
for i, (k, _n) in enumerate(DA.WTYPES.items()):   # 종류마다 한 줄(눈 확인용 그림)
    DA.add_weld(dw3, (40, 260 - i * 30), (55, 270 - i * 30), wtype=k, side="both" if k not in DA.ON_LINE else "arrow", size="5", length="50",
                all_around=(i % 2 == 0), field=(i % 3 == 0), tail="CO2" if i == 0 else "")
    DA.add_weld(dw3, (200, 260 - i * 30), (180, 270 - i * 30), wtype=k, side="arrow", size="a4")
    DA.add_weld(dw3, (300, 260 - i * 30), (320, 270 - i * 30), wtype=k, side="other", size="6", length="4×50(100)")
sh3 = DR.render_sheet(dw3, doc)
check("용접: 종류 7 × 3 = 21개 그림", sh3.meta.get("welds") == 21, sh3.meta.get("welds"))
D.render(sh3, os.path.join(OUT, "selftest_annot_welds.png"))

# ── 부분 단면: 구멍 축까지 ──
dw2 = DR.new_drawing(doc, "판"); DR.sheet(dw2)["scale"] = 1.0
v2 = DR.add_front_view(dw2, doc, "XZ", (200, 180))
front, back = DM._depth_range(dw2, doc, v2)
d_s = DR._dot((0, -15, 0), v2["dir"])  # 구멍 축 y = −15(이 뷰에서는 직각)
want = front - d_s
x2, z2 = DR.to2d(v2, (-30, -15, 10))
poly = [[x2 - 8, z2 - 8], [x2 + 8, z2 - 8], [x2 + 8, z2 + 8], [x2 - 8, z2 + 8]]
dd = DA.hole_depth(dw2, doc, v2, poly)
check("부분 단면: 구멍 축까지 깊이 = 앞면 − 축 자리", dd is not None and abs(dd - want) < 1e-6, (dd, want, front, back))
DM.add_breakout(dw2, doc, v2["id"], poly, "hole")
bo = v2["breakouts"][-1]
check("부분 단면: 「구멍」으로 넣으면 depth_to 기록 · 숫자 깊이", bo.get("depth_to") == "hole" and abs(bo["depth"] - want) < 1e-6)
g = DR.geometry(dw2, doc, v2)
check("부분 단면: 빗금 고리 생김", len(g["loops"]) >= 1)
part["features"][1]["params"]["y"] = -10.0 if "params" in part["features"][1] else None
if "params" not in part["features"][1]:
    part["features"][1]["y"] = -10.0
DR.geometry(dw2, doc, v2)
want2 = front - DR._dot((0, -10, 0), v2["dir"])
check("부분 단면: 3D 에서 구멍을 옮기면 깊이가 따라감", abs(bo["depth"] - want2) < 1e-6, (bo["depth"], want2))
check("부분 단면: 구멍 없는 테두리는 「구멍」 거절", raises(lambda: DM.add_breakout(dw2, doc, v2["id"], [[x2 + 20, z2 - 3], [x2 + 26, z2 - 3], [x2 + 26, z2 + 3]], "hole")) is not None)
DM.add_breakout(dw2, doc, v2["id"], [[x2 + 40, z2 - 5], [x2 + 50, z2 - 5], [x2 + 50, z2 + 5], [x2 + 40, z2 + 5]], 4.0)
check("부분 단면: 두 개", len(v2["breakouts"]) == 2)
DM.edit_breakout(dw2, doc, v2["id"], 1, depth=8.0)
check("부분 단면: 하나만 깊이 고침(8) · 첫째는 그대로", v2["breakouts"][1]["depth"] == 8.0 and v2["breakouts"][0].get("depth_to") == "hole")
DM.edit_breakout(dw2, doc, v2["id"], 0, depth=None)
check("부분 단면: 숫자로 바꾸면 「구멍」 꼬리표 뺌(빈칸 = 두께 가운데)", v2["breakouts"][0]["depth"] is None and "depth_to" not in v2["breakouts"][0])
check("부분 단면: 깊이 밖 · 없는 번호 거절", raises(lambda: DM.edit_breakout(dw2, doc, v2["id"], 1, depth=999)) is not None
      and raises(lambda: DM.edit_breakout(dw2, doc, v2["id"], 5, depth=3)) is not None)
check("부분 단면: 하나 지우면 하나 남음", DM.delete_breakout(dw2, v2["id"], 0) == 1 and len(v2["breakouts"]) == 1)
DM.delete_breakout(dw2, v2["id"], 0)
check("부분 단면: 다 지우면 기록도 없음", "breakouts" not in v2)
sh2 = DR.render_sheet(dw2, doc)
check("부분 단면 뒤 그림 정상", sh2.meta.get("breakouts", 0) == 0)
print(f"\n합계 통과 {sum(ok)} · 실패 {len(ok) - sum(ok)}")
sys.exit(0 if all(ok) else 1)
