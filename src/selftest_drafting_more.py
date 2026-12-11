# 깨진 뷰 · 부분 단면 · 도면 위 2D 그리기 시험(주철민 2026-12-11)
# 쓰기: python -X utf8 selftest_drafting_more.py [그림 폴더]
import sys, os, math, copy
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_model as M
import hutia_drafting as DR
import hutia_drafting_more as DM

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out", "drafting_more")
os.makedirs(OUT, exist_ok=True)
good = bad = 0


def ok(n, c, m=""):
    global good, bad
    if c:
        good += 1
    else:
        bad += 1
    print(("통과 " if c else "실패 ") + n, m if not c else "", flush=True)


def raises(fn):
    try:
        fn()
    except DR.DraftError as e:
        return str(e)
    return None


# 긴 막대(200 × 30 × 20) + 양 끝 구멍 Ø8
doc = M.new_doc(); part = doc["parts"][0]; part["name"] = "막대"
M.new_feature(part, "pad", profile="rect", w=200.0, h=30.0, depth=20.0)
M.new_feature(part, "hole", d=8.0, x=80.0, y=0.0)
M.new_feature(part, "hole", d=8.0, x=-80.0, y=0.0)
s, e, _ = M.rebuild(part, env={})
ok("부품 만들기", s is not None and not e, e)

dw = DR.new_drawing(doc, "막대")
fv = DR.add_front_view(dw, doc, "XZ", (150, 190))
tv = DR.add_projection_view(dw, doc, "top", parent=fv["id"])
g0 = DR.geometry(dw, doc, fv); f0 = DR.frame(dw, doc, fv); sc = DR.vscale(dw, fv)
rb = g0["bounds"]
ok("정면도 가로 = 200", abs((rb[2] - rb[0]) - 200) < 0.05, rb)

# ── 깨진 뷰 ──
ok("깨기: 뷰 밖 구간 거절", raises(lambda: DM.add_break(dw, doc, fv["id"], "x", -150, 0)) is not None)
ok("깨기: 방향 거절", raises(lambda: DM.add_break(dw, doc, fv["id"], "z", -10, 10)) is not None)
DM.add_break(dw, doc, fv["id"], "x", -60, 60)
g1 = DR.geometry(dw, doc, fv); f1 = DR.frame(dw, doc, fv)
w0, w1 = f0[2] - f0[0], f1[2] - f1[0]
ok("깨기: 틀이 (120 − 틈) 만큼 줄어듦", abs((w0 - w1) - (120 * sc - DM.GAP)) < 0.2, (w0, w1, sc))
ok("깨기: 실물 경계는 그대로", abs(g1["bounds"][2] - g1["bounds"][0] - 200) < 0.05 and g1["broken"], g1["bounds"])
ok("깨기: 자른 자리 곧은 모서리 없음", not any(all(abs(p[0] - c) < 1e-3 for p in l) for l in g1["vis"] + g1["hid"] for c in (-60, 60)))
ok("깨기: 구멍(숨은선) 둘 다 남음", sum(1 for l in g1["hid"] if any(abs(abs(p[0]) - 80) < 4.5 for p in l)) >= 4, len(g1["hid"]))
ok("깨기: 겹치는 구간 거절", raises(lambda: DM.add_break(dw, doc, fv["id"], "x", 50, 70)) is not None)
ok("깨기: 다른 방향 같이 거절", raises(lambda: DM.add_break(dw, doc, fv["id"], "y", -2, 2)) is not None)
rt = all(abs(DM.expand(dw, fv, *DM.compress(dw, fv, x, 3.0))[0] - x) < 1e-9 for x in (-100, -61, -60, -30, 0, 59, 60, 61, 100))
ok("깨기: 줄이기 ↔ 되돌리기 맞음", rt)
Pv = DR.P(dw, doc, fv)
pa, pb = Pv(-100, 0), Pv(100, 0)
back = DR.paper_to_view(dw, doc, fv, *pb)
ok("깨기: 종이 → 실물 되돌림", abs(back[0] - 100) < 1e-6, back)
ok("깨기: 종이 길이 = 80·척도 + 틈", abs((pb[0] - pa[0]) - (80 * sc + DM.GAP)) < 1e-6, pb[0] - pa[0])
DR.generate_dimensions(dw); DR.frame_title_block(dw)
sh = DR.render_sheet(dw, doc)
ok("깨기: 깨진 선 그림 · 치수 · 겹침 0", sh.meta["breaks"] == 1 and sh.meta["dims"] and not sh.meta["overlaps"], (sh.meta["breaks"], sh.meta["overlaps"]))
dl = [t for t in sh.meta["dims"] if t.startswith("가로")]
ok("깨기: 자동 치수는 실제 길이 200", dl and "200" in dl[0], sh.meta["dims"])
ok("깨기: 트리 표시", any("깨짐 1" in t for t in sh.meta["tree"]), sh.meta["tree"])
zig = [it for it in sh.items if it[0] == "line" and it[5] == "BREAK"]
ok("깨기: 깨진 선 2줄(지그재그)", len(zig) == 2 and len(zig[0][1]) == 6, len(zig))
d = DM.add_dim(dw, doc, pa, pb, off=-14, kind="h", view=fv["id"])
ok("치수: 깨진 뷰 건너 실제 길이 200", abs(d["value"] - 200) < 1e-6 and DM.dim_label(d) == "200", d["value"])

# ── 부분 단면 ──
dw2 = DR.new_drawing(doc, "막대")
v2 = DR.add_front_view(dw2, doc, "XZ", (200, 180))
gA = DR.geometry(dw2, doc, v2)
ok("부분 단면: 점 둘 거절", raises(lambda: DM.add_breakout(dw2, doc, v2["id"], [[0, 0], [1, 1]])) is not None)
ok("부분 단면: 깊이 밖 거절", raises(lambda: DM.add_breakout(dw2, doc, v2["id"], [[60, -5], [100, -5], [100, 25], [60, 25]], depth=99)) is not None)
DM.add_breakout(dw2, doc, v2["id"], [[62, 3], [98, 3], [98, 17], [62, 17]])   # 오른쪽 구멍 둘레, 두께 가운데(15)까지
gB = DR.geometry(dw2, doc, v2)
ok("부분 단면: 바닥 빗금 고리", len(gB["loops"]) >= 1, len(gB["loops"]))
xs = [p[0] for l in gB["loops"] for p in l]
AMP = 0.55 / DR.vscale(dw2, v2)   # 물결 높이(실물)
ok("부분 단면: 빗금이 테두리(물결 폭 포함) 안", xs and min(xs) >= 62 - AMP - 1e-3 and max(xs) <= 98 + AMP + 1e-3, (min(xs), max(xs)) if xs else None)
wl = gB["wavy"][0]
dev = max(min(abs(p[1] - 3), abs(p[1] - 17), abs(p[0] - 62), abs(p[0] - 98)) for p in wl) * DR.vscale(dw2, v2)
ok("부분 단면: 테두리가 물결(종이에서 0.3 mm 넘게 출렁)", dev > 0.3, dev)
edge = [l for l in gB["vis"] if all(min(abs(p[1] - 3), abs(p[1] - 17)) < 1e-3 and 62 - 1e-3 <= p[0] <= 98 + 1e-3 for p in l)]
ok("부분 단면: 곧은 테두리 굵은 선 없음", not edge, edge[:2])
ok("부분 단면: 빗금 바닥 = 물결 테두리", any(len(l) > 40 for l in gB["loops"]), [len(l) for l in gB["loops"]])
vis_hole = [l for l in gB["vis"] if all(76 - 1e-3 <= p[0] <= 84 + 1e-3 for p in l) and len(l) == 2 and abs(l[0][0] - l[1][0]) < 1e-6]
ok("부분 단면: 구멍 벽 선 끝이 물결 위", vis_hole and all(min(DM._wave_d(p, wl + [wl[0]]) for p in l) < 1e-3 for l in vis_hole[:2]), vis_hole[:2])
ok("부분 단면: 구멍 벽이 보이는 선으로", len(vis_hole) >= 2, len(vis_hole))
ok("부분 단면: 경계는 그대로", abs((gB["bounds"][2] - gB["bounds"][0]) - 200) < 0.05)
DM.add_breakout(dw2, doc, v2["id"], [[-98, 3], [-62, 3], [-62, 17], [-98, 17]], depth=5)
gC = DR.geometry(dw2, doc, v2)
lp = [l for l in gC["loops"] if max(q[0] for q in l) < 0]
ok("부분 단면: 얕은 깊이 바닥 = 물결 네모(넓이 36×14 ±8%)", len(lp) == 1 and abs(abs(DM._area(lp[0])) - 36 * 14) < 0.08 * 36 * 14, [(len(l), abs(DM._area(l))) for l in lp])
sh2 = DR.render_sheet(dw2, doc)
ok("부분 단면: 두 군데 · 물결 테두리", sh2.meta["breakouts"] == 2 and sum(1 for it in sh2.items if it[0] == "hatch") >= 1)
bl = [it for it in sh2.items if it[0] == "line" and it[5] == "BREAK"]
ok("부분 단면: 종이 테두리 = 가는 물결 닫힌 선", len(bl) == 2 and all(it[2] <= 0.2 and len(it[1]) > 20 and it[1][0] == it[1][-1] for it in bl), [(it[2], len(it[1])) for it in bl])
ok("부분 단면: 상세도는 거절", raises(lambda: DM.add_breakout(dw2, doc, DR.add_detail_view(dw2, doc, (80, 10), 12, 2.0, (330, 90), v2["id"])["id"], [[0, 0], [1, 0], [0, 1]])) is not None)
# 단면도에 깨기
dw3 = DR.new_drawing(doc, "막대"); v3 = DR.add_front_view(dw3, doc, "XY", (200, 200))
sv = DR.add_section_view(dw3, doc, (-110, 0), (110, 0), (200, 120), v3["id"])
n_loops = len(DR.geometry(dw3, doc, sv)["loops"])
DM.add_break(dw3, doc, sv["id"], "x", -50, 50)
gS = DR.geometry(dw3, doc, sv)
ok("단면도 깨기: 빗금 두 토막", len(gS["loops"]) >= 2 and len(gS["loops"]) > n_loops - 1, (n_loops, len(gS["loops"])))
DM.add_break(dw3, doc, v3["id"], "x", -50, 50)
sh3 = DR.render_sheet(dw3, doc)
ok("단면도 깨기: 그리기", sh3.meta["breaks"] == 2)
ok("깨기 지우기", DM.clear_breaks(dw3, sv["id"]) == 1 and "broken" not in DR.geometry(dw3, doc, sv))

# ── 도면 위 2D 그리기 ──
dw4 = DR.new_drawing(doc, "막대"); v4 = DR.add_front_view(dw4, doc, "XZ", (200, 200))
l1 = DM.add_line(dw4, (40, 40), (120, 40))
c1 = DM.add_circle(dw4, (300, 60), 10, style="-.")
a1 = DM.add_arc(dw4, (200, 60), 12, 0, 90)
c3, r3, (s0, s1) = DM.arc3((10, 0), (0, 10), (-10, 0))
ok("세 점 호", abs(r3 - 10) < 1e-9 and abs(c3[0]) < 1e-9 and abs(s0) < 1e-9 and abs(s1 - 180) < 1e-9, (c3, r3, s0, s1))
a3 = DM.add_arc3(dw4, (230, 60), (240, 70), (250, 60))
ok("세 점 호 — 위로 볼록", abs(a3["c"][1] - 60) < 1e-9 and abs(a3["a0"]) < 1e-9 and abs(a3["a1"] - 180) < 1e-9, (a3["a0"], a3["a1"]))
ok("선 · 점 같음 거절", raises(lambda: DM.add_line(dw4, (1, 1), (1, 1))) is not None)
ok("원 반지름 0 거절", raises(lambda: DM.add_circle(dw4, (1, 1), 0)) is not None)
ok("세 점 한 줄 거절", raises(lambda: DM.add_arc3(dw4, (0, 0), (1, 1), (2, 2))) is not None)
x1 = DM.add_ext(dw4, (40, 40), (40, 30))
dd = DM.add_dim(dw4, doc, (40, 40), (120, 40), off=-12)
ok("시트 치수 = 종이 / 척도", abs(dd["value"] - 80 / (DR.sheet(dw4)["scale"] or 1.0)) < 1e-9, dd["value"])
dd2 = DM.add_dim(dw4, doc, (40, 40), (120, 70), off=10, kind="v", text="30±0.1")
ok("세로 치수 · 글 직접", abs(dd2["value"] - 30 / (DR.sheet(dw4)["scale"] or 1.0)) < 1e-9 and DM.dim_label(dd2) == "30±0.1")
Pv4 = DR.P(dw4, doc, v4)
q1, q2 = Pv4(-100, 0), Pv4(-100, 20)
vd = DM.add_dim(dw4, doc, q1, q2, off=-10, kind="v", view=v4["id"])
ok("뷰에 붙인 치수 = 실물 20", abs(vd["value"] - 20) < 1e-6, vd["value"])
vl = DM.add_line(dw4, q1, Pv4(100, 0), view=v4["id"], style="-.", lw=0.18)
ok("2D 그림 9개 · id", [it["id"] for it in DR.sheet(dw4)["sketch"]] == [f"g{i}" for i in range(1, 10)], [it["id"] for it in DR.sheet(dw4)["sketch"]])
sh4 = DR.render_sheet(dw4, doc)
ok("그리기: SKETCH 층 · 치수 글", sum(1 for it in sh4.items if it[0] == "line" and it[5] == "SKETCH") == 5 and any(it[0] == "text" and it[3] == "30±0.1" for it in sh4.items))
ok("트리: 2D 그림 줄", any("2D 그림(Geometry) 9개" in t for t in sh4.meta["tree"]), sh4.meta["tree"])
ok("고르기: 선 위", DM.pick_item(dw4, 80, 40.5) in (l1["id"], dd["id"], x1["id"]))
ok("고르기: 원 둘레", DM.pick_item(dw4, 310, 60) == c1["id"])
ok("고르기: 빈 곳 없음", DM.pick_item(dw4, 380, 270) is None)
DM.move_item(dw4, c1["id"], 5, -5)
ok("옮기기", DM.abs_pt(dw4, DM.item(dw4, c1["id"]), "c") == (305, 55))
DM.edit_item(dw4, doc, c1["id"], r=15, style="--")
ok("고치기: 반지름 · 모양", DM.item(dw4, c1["id"])["r"] == 15 and DM.item(dw4, c1["id"])["style"] == "--")
DM.edit_item(dw4, doc, dd["id"], q=(140, 40))
ok("고치기: 치수 점 → 값 다시", abs(DM.item(dw4, dd["id"])["value"] - 100 / (DR.sheet(dw4)["scale"] or 1.0)) < 1e-9)
ok("고치기: 모르는 칸 거절", raises(lambda: DM.edit_item(dw4, doc, c1["id"], color="red")) is not None)
before = DM.abs_pt(dw4, vl, "p")
DR.move_view(dw4, v4["id"], 220, 210)
after = DM.abs_pt(dw4, DM.item(dw4, vl["id"]), "p")
ok("뷰 옮기면 붙은 그림도", abs(after[0] - before[0] - 20) < 1e-9 and abs(after[1] - before[1] - 10) < 1e-9, (before, after))
ok("뷰 옮겨도 치수 값 그대로", abs(DM.edit_item(dw4, doc, vd["id"])["value"] - 20) < 1e-6)
DM.delete_item(dw4, a1["id"])
ok("지우기", all(it["id"] != a1["id"] for it in DR.sheet(dw4)["sketch"]))
DR.delete_view(dw4, v4["id"])
ok("뷰 지우면 붙은 그림도", all(not it.get("view") for it in DR.sheet(dw4)["sketch"]) and len(DR.sheet(dw4)["sketch"]) == 6)
cp = copy.deepcopy(dw4); import json
ok("JSON 저장 가능", json.loads(json.dumps(DR.save(dw4)))["sheets"][0]["sketch"] == cp["sheets"][0]["sketch"])
# 내보내기 · 그림
p1 = os.path.join(OUT, "01_broken_breakout.png")
DM.delete_item(dw, d["id"]); DR.sheet(dw)["scale"] = 1.0; DR.move_view(dw, fv["id"], 140, 120); DM.add_break(dw, doc, tv["id"], "x", -60, 60)
Pv = DR.P(dw, doc, fv)
DM.add_breakout(dw, doc, fv["id"], [[62, 3], [98, 3], [98, 17], [62, 17]])
DM.add_line(dw, Pv(-100, 25), Pv(100, 25), view=fv["id"], style="-.", lw=0.18)
DR.export(dw, doc, p1)
DR.export(dw, doc, os.path.join(OUT, "01_broken_breakout.dxf"))
p2 = os.path.join(OUT, "02_sketch2d.png")
dw5 = DR.new_drawing(doc, "막대"); DR.sheet(dw5)["scale"] = 1.0
v5 = DR.add_front_view(dw5, doc, "XY", (170, 190)); P5 = DR.P(dw5, doc, v5)
DM.add_line(dw5, P5(-110, 0), P5(110, 0), view=v5["id"], style="-.", lw=0.18)            # 중심선
for hx in (-80, 80):
    DM.add_line(dw5, P5(hx, -20), P5(hx, 20), view=v5["id"], style="-.", lw=0.18)
    DM.add_circle(dw5, P5(hx, 0), 7, view=v5["id"], style="--", lw=0.18)               # 자리파기 표시
DM.add_ext(dw5, P5(100, 15), P5(100, 32), view=v5["id"]); DM.add_ext(dw5, P5(80, 4), P5(80, 32), view=v5["id"])
dm5 = DM.add_dim(dw5, doc, P5(80, 4), P5(100, 15), off=17, kind="h", view=v5["id"])
DM.add_dim(dw5, doc, P5(-80, 0), P5(80, 0), off=-35, kind="h", view=v5["id"], tol="±0.1")
DM.add_arc3(dw5, P5(-100, 15), P5(-108, 0), P5(-100, -15), view=v5["id"], style="--", lw=0.18)
c0 = P5(0, 0); DM.add_line(dw5, (c0[0] + 60, 80), (c0[0] + 140, 80)); DM.add_arc(dw5, (c0[0] + 140, 95), 15, -90, 90)
DM.add_line(dw5, (c0[0] + 140, 110), (c0[0] + 60, 110)); DM.add_arc3(dw5, (c0[0] + 60, 110), (c0[0] + 45, 95), (c0[0] + 60, 80))
DM.add_dim(dw5, doc, (c0[0] + 60, 80), (c0[0] + 140, 80), off=-8, kind="h"); DM.add_dim(dw5, doc, (c0[0] + 140, 80), (c0[0] + 140, 110), off=22, kind="v")
sh5 = DR.export(dw5, doc, p2)
ok("뷰에 그린 치수 = 실물 20 · 160", abs(dm5["value"] - 20) < 1e-6 and any(it[0] == "text" and it[3] == "160 ±0.1" for it in sh5.items))
ok("PNG · DXF 내보내기", all(os.path.getsize(p) > 3000 for p in (p1, p2, os.path.join(OUT, "01_broken_breakout.dxf"))))

print(f"\n{good}/{good + bad} 통과")
sys.exit(0 if bad == 0 else 1)
