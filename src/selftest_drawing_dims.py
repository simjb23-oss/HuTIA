# 연속 · 누적 치수 · 구멍 표 시험(조태산) — python selftest_drawing_dims.py [결과 폴더]
# HUTIA_SRC 환경 변수나 같은 폴더/위 폴더에서 hutia_drawing.py 를 찾는다.
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for cand in [os.environ.get("HUTIA_SRC", ""), os.getcwd(), os.path.join(os.getcwd(), "src")]:
    if cand and os.path.exists(os.path.join(cand, "hutia_drawing.py")):
        sys.path.insert(0, cand)
        break

import cadquery as cq  # noqa: E402
import hutia_drawing as D  # noqa: E402
import hutia_drawing_dims as DD  # noqa: E402

OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="hutia_dims_")
os.makedirs(OUT, exist_ok=True)
res = []


def ok(name, cond, msg=""):
    res.append(bool(cond))
    print(("[PASS] " if cond else "[FAIL] ") + name, msg)


def t(name, f):
    try:
        f()
    except Exception as e:
        import traceback
        traceback.print_exc()
        ok(name, False, repr(e))


def plate():
    """100×60×10 판: 4-Ø6 관통(10,10)(90,10)(10,50)(90,50) + Ø12 깊이 5 막힌 구멍(50,30)."""
    p = cq.Workplane("XY").box(100, 60, 10, centered=False)
    p = p.faces(">Z").workplane(origin=(0, 0, 10)).pushPoints([(10, 10), (90, 10), (10, 50), (90, 50)]).hole(6)
    p = p.faces(">Z").workplane(origin=(0, 0, 10)).pushPoints([(50, 30)]).hole(12, 5)
    return p


def near(a, b, tol=1e-3):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def texts(sh, layer=None):
    return [it[3] for it in sh.items if it[0] == "text" and (layer is None or it[9] == layer)]


S = plate()


def t1():
    rows, o = DD.hole_rows(S)
    ok("hole_rows: 5 holes", len(rows) == 5, len(rows))
    tags = [r["tag"] for r in rows]
    ok("hole_rows: big hole is A1, small ones B1..B4", tags == ["A1", "B1", "B2", "B3", "B4"], tags)
    a1 = rows[0]
    ok("hole_rows: A1 at (50,30) Ø12 depth 5", near((a1["x"], a1["y"], a1["dia"], a1["depth"]), (50, 30, 12, 5)), a1)
    b = [(r["x"], r["y"]) for r in rows[1:]]
    ok("hole_rows: B sorted X then Y", b == sorted(b) and near(b[0], (10, 10)) and near(b[3], (90, 50)), b)
    ok("hole_rows: B through", all(r["depth"] is None for r in rows[1:]))
    rows_c, oc = DD.hole_rows(S, "center")
    ok("hole_rows center origin: A1 at (0,0)", near((rows_c[0]["x"], rows_c[0]["y"]), (0, 0)), oc)


def t2():
    sh = D.part_sheet(S, part_name="판", material="ABS")
    P, bp, s = DD.plan_map(S, sh)
    # part_sheet 가 그린 구멍 십자선(CENTER 가로선) 가운데 = P(구멍 중심) 이어야 한다
    cross = [it[1] for it in sh.items if it[0] == "line" and it[5] == "CENTER" and len(it[1]) == 2 and abs(it[1][0][1] - it[1][1][1]) < 1e-9]
    mids = [((a[0] + b[0]) / 2, a[1]) for a, b in cross]
    hits = 0
    for hx, hy in [(10, 10), (90, 10), (10, 50), (90, 50), (50, 30)]:
        c = P(hx, hy)
        hits += any(near(c, m, 1e-6) for m in mids)
    ok("plan_map: same place as part_sheet crosshairs", hits == 5, f"{hits}/5 scale={s}")


def t3():
    for mode, want_x, want_y in [("chain", [10, 40, 40], [10, 20, 20]),
                                 ("baseline", [10, 50, 90], [10, 30, 50]),
                                 ("ordinate", [10, 50, 90], [10, 30, 50])]:
        sh = D.part_sheet(S, part_name="판", material="ABS")
        n0 = len(sh.items)
        out = DD.add_position_dims(sh, S, mode)
        ok(f"{mode}: x values", near(out["x"], want_x) and len(out["x"]) == 3, out["x"])
        ok(f"{mode}: y values", near(out["y"], want_y) and len(out["y"]) == 3, out["y"])
        added = [it for it in sh.items[n0:]]
        ok(f"{mode}: drawn on DIM layer only", added and all(it[-1] == "DIM" for it in added if it[0] in ("line", "text", "fill")))
        labs = [it[3] for it in added if it[0] == "text"]
        need = [D._n(v) for v in want_x + want_y]
        ok(f"{mode}: labels on sheet", all(n in labs for n in need), labs)
        if mode == "ordinate":
            ok("ordinate: origin 0 written", labs.count("0") == 2, labs)
            # 누진: 화살표는 점마다 하나(양끝 아님) → fill 수 = 값 수
            fills = [it for it in added if it[0] == "fill"]
            ok("ordinate: one arrow per value", len(fills) == 6, len(fills))
        D.render(sh, os.path.join(OUT, f"plate_{mode}.png"))


def t4():
    sh = D.part_sheet(S, part_name="판", material="ABS")
    info = DD.add_hole_table(sh, S)
    tx = texts(sh, "TABLE")
    ok("table: title + heads", any(x.startswith("구멍 표") for x in tx) and all(h in tx for h in ["기호", "X", "Y", "지름", "깊이"]), tx[:8])
    ok("table: rows", all(v in tx for v in ["A1", "B1", "B4", "Ø12", "Ø6", "관통", "5", "90", "50"]), tx)
    tags = [it[3] for it in sh.items if it[0] == "text" and it[9] == "DIM" and it[3] in ("A1", "B1", "B2", "B3", "B4")]
    ok("table: tags next to holes in plan view", sorted(tags) == ["A1", "B1", "B2", "B3", "B4"], tags)
    x0, y0, x1, y1 = info["box"]
    ok("table: inside frame", x0 >= D.MARGIN and y0 >= D.MARGIN and x1 <= sh.w - D.MARGIN and y1 <= sh.h - D.MARGIN, info["box"])
    ok("table: not over drawing", not getattr(sh, "meta_hole_table_overlap", False))
    # 표 칸 안 글자만 표 상자 안에 있다 — 다른 그림이 표 자리에 없어야
    others = DD._bbox_items(D.part_sheet(S, part_name="판", material="ABS"))
    frame = (D.MARGIN, D.MARGIN, sh.w - D.MARGIN, sh.h - D.MARGIN)
    ok("table: free spot really free", not DD._overlaps(info["box"], others, frame))
    for ext in ("png", "pdf", "dxf"):
        p = D.render(sh, os.path.join(OUT, f"plate_table.{ext}"))
        ok(f"render {ext}", os.path.exists(p) and os.path.getsize(p) > 1000, p)


def t5():
    sh0 = D.part_sheet(S, part_name="판", material="ABS", date="2026-12-11")
    sh = DD.part_sheet_plus(S, hole_table=True, position_dims="ordinate", part_name="판", material="ABS", date="2026-12-11")
    ok("part_sheet_plus: original drawing kept as is", sh.items[:len(sh0.items)] == sh0.items)
    ok("part_sheet_plus: meta", len(sh.meta["hole_table"]["rows"]) == 5 and near(sh.meta["position_dims"]["x"], [10, 50, 90]))
    D.render(sh, os.path.join(OUT, "plate_plus.png"))
    D.render(sh, os.path.join(OUT, "plate_plus.pdf"))


def t6():
    box = cq.Workplane("XY").box(40, 30, 8)
    sh = D.part_sheet(box, part_name="민판", material="ABS")
    n0 = len(sh.items)
    info = DD.add_hole_table(sh, box)
    out = DD.add_position_dims(sh, box, "chain")
    ok("no holes: nothing drawn, no error", info["rows"] == [] and info["box"] is None and out == {} and len(sh.items) == n0)


def t7():
    # 구멍 30개(5×6) → 표는 24줄 + 「외 6개」
    p = cq.Workplane("XY").box(120, 100, 6, centered=False)
    pts = [(10 + 20 * i, 10 + 16 * j) for i in range(6) for j in range(5)]
    p = p.faces(">Z").workplane(origin=(0, 0, 6)).pushPoints(pts).hole(4)
    sh = D.part_sheet(p, part_name="타공판", material="ABS")
    info = DD.add_hole_table(sh, p)
    tx = texts(sh, "TABLE")
    ok("many holes: 30 rows kept in meta", len(info["rows"]) == 30, len(info["rows"]))
    ok("many holes: table shows 「외 6개」", "외 6개" in tx and "A24" in tx and "A25" not in tx)
    out = DD.add_position_dims(sh, p, "chain", axes=("x",))
    ok("many holes chain x: 10 then 20s", near(out["x"], [10] + [20] * 5), out["x"])
    D.render(sh, os.path.join(OUT, "perforated.png"))


def t8():
    try:
        import hutia_model as M
    except Exception as e:
        ok("demo drum (skip: hutia_model 없음)", True, repr(e))
        return
    s = M.rebuild(M.demo_drum())[0]
    rows, _ = DD.hole_rows(s, "center")
    dias = sorted(round(r["dia"], 2) for r in rows)
    ok("demo drum: 6-Ø8 + Ø12", dias.count(8.0) == 6 and 12.0 in dias, dias)
    sh = DD.part_sheet_plus(s, hole_table=True, position_dims="baseline", hole_origin="center", part_name="드럼", material="ABS")
    ok("demo drum: table rows", len(sh.meta["hole_table"]["rows"]) == len(rows))
    D.render(sh, os.path.join(OUT, "drum_plus.png"))


def t9():
    # 낱개 함수: 좁은 칸(종이 7mm 미만)도 그린다 — 화살표 바깥
    sh = D.Sheet("A4")
    P = lambda u, v: (50 + u, 50 + v)  # noqa: E731
    out = DD.chain_dims(sh, P, [(0, 0), (3, 0), (40, 0)], "x")
    ok("chain narrow gap: values", near(out, [3, 37]))
    fills = [it for it in sh.items if it[0] == "fill"]
    ok("chain narrow gap: 4 arrows", len(fills) == 4)
    out = DD.baseline_dims(sh, P, [(0, 0), (0, 12), (0, 30)], "y", side=-1)
    ys = [it[1][0][0] for it in sh.items if it[0] == "line" and len(it[1]) == 2 and abs(it[1][0][0] - it[1][1][0]) < 1e-9 and it[1][0][0] < 50]
    ok("baseline y: values + stacked lines", near(out, [12, 30]) and len(set(round(x, 3) for x in ys)) >= 2, sorted(set(round(x, 3) for x in ys)))


def t10():
    # 구멍이 많고 촘촘한 드럼(척도 1:2) — 누진 치수 값 글자가 서로 겹치지 않아야
    try:
        import hutia_model as M
    except Exception as e:
        ok("dense ordinate (skip: hutia_model 없음)", True, repr(e))
        return
    s = M.rebuild(M.demo_drum())[0]
    sh = D.part_sheet(s, part_name="드럼", material="ABS")
    n0 = len(sh.items)
    DD.add_position_dims(sh, s, "ordinate")
    tx = [it for it in sh.items[n0:] if it[0] == "text"]
    xs = sorted(it[1] for it in tx if it[7] == 90)          # x 축 값(세워 쓴 글자)
    ys = sorted(it[2] for it in tx if it[7] == 0)           # y 축 값
    gx = min((b - a for a, b in zip(xs, xs[1:])), default=99)
    gy = min((b - a for a, b in zip(ys, ys[1:])), default=99)
    ok("dense ordinate: x labels apart ≥ 3.5mm", gx >= 3.5 - 1e-6, f"min gap {gx:.2f} · {len(xs)} labels")
    ok("dense ordinate: y labels apart ≥ 3.5mm", gy >= 3.5 - 1e-6, f"min gap {gy:.2f} · {len(ys)} labels")
    D.render(sh, os.path.join(OUT, "drum_ordinate.png"))
    ok("spread keeps order and pitch", DD._spread([0, 1, 2, 10], 3.6) == sorted(DD._spread([0, 1, 2, 10], 3.6)) and
       all(b - a >= 3.6 - 1e-9 for a, b in zip(DD._spread([0, 1, 2, 10], 3.6), DD._spread([0, 1, 2, 10], 3.6)[1:])))


def test_blind_bore():
    """바닥 가운데에 축 구멍이 있는 막힌 보어(곽두팔 데모 드럼 Ø73) — 관통이 아니라 깊이로 적혀야."""
    s = (cq.Workplane("XY").circle(50).extrude(40)
         .faces(">Z").workplane().hole(73, 30)
         .faces("<Z").workplane().hole(12)
         .faces("<Z").workplane().pushPoints([(40, 0), (-40, 0)]).hole(4))
    rows, _ = DD.hole_rows(s, "center")
    big = [r for r in rows if abs(r["dia"] - 73) < 0.01]
    ok("막힌 보어 Ø73(바닥에 Ø12 축 구멍): 관통 아님 · 깊이 30", len(big) == 1 and big[0]["depth"] is not None and abs(big[0]["depth"] - 30) < 1e-3,
       [(round(r["dia"], 1), r["depth"]) for r in rows])
    ok("같은 부품의 Ø12 · Ø4 는 관통 그대로", all(r["depth"] is None for r in rows if r["dia"] < 20) and sum(1 for r in rows if r["dia"] < 20) == 3,
       [(round(r["dia"], 1), r["depth"]) for r in rows])


for i, f in enumerate([t1, t2, t3, t4, t5, t6, t7, t8, t9, t10, test_blind_bore], 1):
    t(f"t{i}", f)
print(f"\n{sum(res)}/{len(res)} passed  (그림: {OUT})")
sys.exit(0 if all(res) else 1)
