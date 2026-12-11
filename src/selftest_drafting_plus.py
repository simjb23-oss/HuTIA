# 도면 보강 2 자체 시험(김호철 2026-12-11) — 계단 단면 · 지름 · 반지름 · 각도 치수 · 공차 표기
# 쓰기: python -X utf8 selftest_drafting_plus.py   (원본 src 에 두거나, src 를 PYTHONPATH 에)
import sys, os, math
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
SRC = os.environ.get("HUTIA_SRC", r"C:\hutia_run\hu-cad\src")
if os.path.isdir(SRC) and SRC not in sys.path:
    sys.path.insert(1, SRC)
import hutia_model as M
import hutia_drafting as DR
import hutia_drafting_more as DM
import hutia_drafting_plus as DP

ok = []


def check(n, c, m=""):
    ok.append(bool(c)); print(("통과 " if c else "실패 ") + n, "" if c else m, flush=True)


doc = M.new_doc(); part = doc["parts"][0]; part["name"] = "판"
M.new_feature(part, "pad", profile="rect", w=120.0, h=60.0, depth=20.0)
M.new_feature(part, "hole", d=10.0, x=-30.0, y=-15.0); M.new_feature(part, "hole", d=8.0, x=30.0, y=15.0)
dw = DR.new_drawing(doc, "판"); DR.sheet(dw)["scale"] = 1.0
fv = DR.add_front_view(dw, doc, "XY", (150, 200))
solid, _ = DR.solid_of(doc, dw); V0 = solid.val().Volume()

# ── 계단 단면 ──
for bad, why in (([(-70, -15), (70, -15)], "두 점"), ([(-70, -15), (0, -15), (-10, 15), (70, 15)], "뒤로")):
    try:
        DP.add_offset_section(dw, doc, bad); check(f"계단 단면: {why} 막음", False)
    except DR.DraftError as e:
        check(f"계단 단면: {why} 막음", True, str(e))
path = [(-70, -15), (0, -15), (0, 15), (70, 15)]
sv = DP.add_offset_section(dw, doc, path, (150, 90))
check("계단 단면: 뷰가 생김(type section · path)", sv["type"] == "section" and sv.get("path") == [list(map(float, p)) for p in path])
g = DR.geometry(dw, doc, sv)
want = (60 * 45 + 60 * 15) * 20 - (math.pi * 25 / 2 + math.pi * 16 / 2) * 20
got = g["shape"].val().Volume()
check("계단 단면: 남은 입체 부피 = 꺾은선 뒤쪽", abs(got - want) < 1.0, (got, want))
check("계단 단면: 자르는 마디 2개 · 빗금 고리 둘 이상", g["cuts"] == 2 and len(g["loops"]) >= 2, (g["cuts"], len(g["loops"])))
xs = sorted({round(p[0], 1) for l in g["loops"] for p in l})
check("계단 단면: 빗금이 두 구멍 사이로 끊김(구멍 Ø10 · Ø8 자리 비움)",
      not any(-34.9 < x < -25.1 for x in xs) and not any(26.1 < x < 33.9 for x in xs), xs[:40])
check("계단 단면: 꺾인 자리(x=0) 세로선 없음", not any(all(abs(x) < 1e-4 for x, _ in l) for l in g["vis"]))
sh = DR.render_sheet(dw, doc)
check("계단 단면: 렌더 — 부모 뷰에 꺾은 자른 선 1개", sh.meta.get("offset_sections") == 1, sh.meta.get("offset_sections"))
check("계단 단면: 렌더 — 빗금 있음", any(it[0] == "hatch" for it in sh.items))
check("계단 단면: 렌더 뒤 parent 되돌림", sv.get("parent") == fv["id"])
check("계단 단면: 트리에 보임", any("Section view" in t for _, t, _ in DR.tree(dw)))
try:
    DP.add_offset_section(dw, doc, [(-70, 40), (0, 40), (0, 45), (70, 45)]); check("계단 단면: 부품 밖 막음", False)
except DR.DraftError as e:
    check("계단 단면: 부품 밖 막음", True, str(e))
check("계단 단면: 실패한 뷰는 남지 않음", len(DR.sheet(dw)["views"]) == 2, [v["id"] for v in DR.sheet(dw)["views"]])

# ── 공차 글 ──
check("공차: H7 Ø10 → +0.015/0", DP.tol_label(10.0, "H7") == "H7 (+0.015/0)", DP.tol_label(10.0, "H7"))
check("공차: h8 Ø20 → 0/-0.033", DP.tol_label(20.0, "h8") == "h8 (0/-0.033)", DP.tol_label(20.0, "h8"))
check("공차: ± · 위아래 · 모르는 끼워맞춤은 글자 그대로",
      DP.tol_label(5, {"pm": 0.1}) == "±0.1" and DP.tol_label(5, {"up": 0.1, "lo": -0.05}) == "+0.1/-0.05" and DP.tol_label(5, "g6") == "g6"
      and DP.tol_label(5, "±0.2") == "±0.2", [DP.tol_label(5, {"pm": 0.1}), DP.tol_label(5, {"up": 0.1, "lo": -0.05}), DP.tol_label(5, "g6")])

# ── 지름 · 반지름 · 각도 ──
pc = DP.pick_circle(dw, doc, fv["id"], *DR.P(dw, doc, fv)(-30 + 5, -15))
check("원 고르기: Ø10 구멍(실물 반지름 5)", pc is not None and abs(pc[2] - 5.0) < 1e-6, pc)
check("원 고르기: 멀리 누르면 없음", DP.pick_circle(dw, doc, fv["id"], *DR.P(dw, doc, fv)(0, 0)) is None)
c, rp, _ = pc
d1 = DP.add_diameter(dw, doc, c, (c[0] + rp * 0.7071, c[1] + rp * 0.7071), fv["id"], "H7")
check("지름 치수: 값 10 · 글 「Ø10 H7 (+0.015/0)」", abs(d1["value"] - 10) < 1e-3 and DM.dim_label(d1) == "Ø10 H7 (+0.015/0)", (d1["value"], DM.dim_label(d1)))
pc2 = DP.pick_circle(dw, doc, fv["id"], *DR.P(dw, doc, fv)(30 + 4, 15))
r1 = DP.add_radius(dw, doc, pc2[0], (pc2[0][0], pc2[0][1] + pc2[1]), fv["id"], {"pm": 0.05})
check("반지름 치수: 값 4 · 글 「R4 ±0.05」", abs(r1["value"] - 4) < 1e-3 and DM.dim_label(r1) == "R4 ±0.05", DM.dim_label(r1))
Pv = DR.P(dw, doc, fv)
a1 = DP.add_angle(dw, doc, Pv(-60, -30), Pv(0, -30), Pv(-60, 30), 12, fv["id"])
check("각도 치수: 판 모서리 90°", abs(a1["value"] - 90) < 1e-6 and DM.dim_label(a1) == "90°", DM.dim_label(a1))
a2 = DP.add_angle(dw, doc, (0, 0), (10, 0), (10, 10), 5)
check("각도 치수: 45° · 반대쪽 큰 각 안 잼", abs(a2["value"] - 45) < 1e-6)
try:
    DP.add_angle(dw, doc, (0, 0), (10, 0), (20, 0)); check("각도 치수: 한 줄 막음", False)
except DR.DraftError:
    check("각도 치수: 한 줄 막음", True)
l1 = DM.add_dim(dw, doc, Pv(-60, -30), Pv(60, -30), -10, "h", fv["id"], tol="h8")
DP.set_prefix(dw, l1["id"], "Ø")
check("직선 치수: 끼워맞춤 h8 · 앞 기호 Ø → 「Ø120 h8 (0/-0.054)」", DM.dim_label(l1) == "Ø120 h8 (0/-0.054)", DM.dim_label(l1))
DM.edit_item(dw, doc, d1["id"], tol="±0.1")
check("고치기: 지름 공차 글 바꿈 → 「Ø10 ±0.1」 · 값 그대로", DM.dim_label(d1) == "Ø10 ±0.1" and abs(d1["value"] - 10) < 1e-3, DM.dim_label(d1))
DR.move_view(dw, fv["id"], 160, 205)
check("뷰 옮기면 지름 치수도 같이(값 그대로)", abs(DM.dim_value(dw, doc, d1) - 10) < 1e-3)
sh = DR.render_sheet(dw, doc)
txt = [it for it in sh.items if it[0] == "text"]
alltxt = " ".join(str(x) for it in txt for x in it[1:] if isinstance(x, str))
check("렌더: 지름 · 반지름 · 각도 · 직선 글이 종이에", all(s in alltxt for s in ("Ø10 ±0.1", "R4 ±0.05", "90°", "Ø120 h8")), alltxt[:300])
check("고르기: 지름 치수선 누르면 그 치수", DM.pick_item(dw, *DM.abs_pt(dw, d1, "c")) == d1["id"], DM.pick_item(dw, *DM.abs_pt(dw, d1, "c")))
out = os.path.join(HERE, "out"); os.makedirs(out, exist_ok=True)
try:
    DR.export(dw, doc, os.path.join(out, "drafting_plus.png"))
    check("PNG 내보내기", os.path.getsize(os.path.join(out, "drafting_plus.png")) > 5000)
except Exception as e:
    check("PNG 내보내기", False, repr(e))
print(f"\n합계 통과 {sum(ok)} · 실패 {len(ok) - sum(ok)}")
sys.exit(0 if all(ok) else 1)
