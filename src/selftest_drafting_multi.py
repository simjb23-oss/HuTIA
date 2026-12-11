# 도면 작업대 단면 여러 개 · 상세도 여러 개(add_views_auto) + 부품 도면 글자 겹침 0 · 척도 3:1 · 단 구멍 한 줄 · 재질 미정 시험(주철민)
#   engine/venv/Scripts/python.exe -I -X utf8 src/selftest_drafting_multi.py [결과 폴더]
import sys, os, copy
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_model as M
import hutia_library as L
import hutia_drafting as DR
import hutia_drawing_auto as DA

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out", "drafting_multi")
os.makedirs(OUT, exist_ok=True)
bad = 0


def ok(n, c, m=""):
    global bad
    if not c:
        bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


def coupling():
    """H410 커플링 모양(단 구멍: 아래 Ø9.5 · 가운데 Ø5.2 · 위 Ø8, 아래 12각 소켓 자리는 원통으로 대신)."""
    d = M.new_doc(); p = d["parts"][0]; p["name"] = "커플링"; p["material"] = "미정"
    d["params"] = [{"name": "H", "expr": "20.7"}]
    M.new_feature(p, "revolve", pts=[[0, 0], [9.55, 0], [7.5, 12.5], [7.5, "=H"], [0, "=H"]], angle=360.0)
    c = M.new_feature(p, "revolve", pts=[[0, -1], [6.0, -1], [6.0, 8.3], [4.75, 8.3], [4.75, 13.3], [2.6, 13.3], [2.6, 15.8],
                                         [4.0, 15.8], [4.0, 21.7], [0, 21.7]], angle=360.0)
    c["op"] = "cut"
    return d


# ── 1) 단면 여러 개 · 상세도 여러 개 ──
for name, doc in (("드럼", L.make("드럼")), ("커플링", coupling())):
    dw = DR.new_drawing(doc, doc["parts"][0]["name"])
    try:
        DR.add_views_auto(dw, doc); ok(f"{name}: 정면도 없이 자동 뷰 → 막음", False)
    except DR.DraftError:
        ok(f"{name}: 정면도 없이 자동 뷰 → 막음", True)
    fr = DR.add_front_view(dw, doc, "XZ"); DR.add_projection_view(dw, doc, "top")
    made = DR.add_views_auto(dw, doc, sections=2, details=2)
    labs = [v["label"] for v in made["sections"]]
    ok(f"{name}: 단면 2개(글자 다름)", len(made["sections"]) == 2 and len(set(labs)) == 2, (labs, made["skipped"]))
    ok(f"{name}: 첫 단면은 평면도에서 세로로 · 둘째는 정면도에서 가로로",
       made["sections"][0]["parent"] == "Top view" and made["sections"][1]["parent"] == fr["id"] if len(made["sections"]) == 2 else False)
    ok(f"{name}: 상세도 2개 · 척도가 시트보다 큼", len(made["details"]) == 2 and all(v["scale"] > DR.sheet(dw)["scale"] for v in made["details"]),
       [(v["label"], v["scale"]) for v in made["details"]])
    ok(f"{name}: 뷰 글자 모두 다름", len({v.get("label") for v in DR.sheet(dw)["views"] if v.get("label")}) ==
       len([v for v in DR.sheet(dw)["views"] if v.get("label")]))
    lc = DR.layout_check(dw, doc)
    ok(f"{name}: 뷰끼리 · 표제란과 안 겹침 · 종이 안", not lc, lc)
    for v in made["sections"]:
        ok(f"{name}: 단면 {v['label']}-{v['label']} 빗금 고리", len(DR.geometry(dw, doc, v)["loops"]) >= 1)
    tr = [t for _, t, _ in DR.tree(dw)]
    ok(f"{name}: 트리에 단면 · 상세도", sum("Section view" in t for t in tr) == 2 and sum("Detail view" in t for t in tr) == 2, tr)
    DR.generate_dimensions(dw); DR.frame_title_block(dw)
    path = os.path.join(OUT, f"{name}_views.png"); shv = DR.export(dw, doc, path)
    ok(f"{name}: 그림으로 저장", os.path.exists(path), path)
    ov = DA.overlaps(shv, x_max=shv.w - DA.MARGIN - DA.TB_W - 4)
    ok(f"{name}: 작업대 도면 글자 겹침 0", not ov and shv.meta["overlaps"] == [], [shv.items[i][3] for i in ov][:5])

# ── 2) 부품 도면(자동): 커플링 ──
doc = coupling()
sh = DA.auto_part_sheet(doc, 0)
m = sh.meta
ok("척도 3:1(작은 부품이 종이를 덜 비움)", m["scale"] == 3.0, m["scale"])
ok("재질 미정 · 무게 —(짐작 안 함)", m["info"]["material"] == "미정" and m["info"]["mass"] == "—", (m["info"]["material"], m["info"]["mass"]))
ok("주기에도 재질 미정", any("재질: 미정" in str(it[3]) for it in sh.items if it[0] == "text"))
hole = [d for d in m["dims"] if "깊이" in d or "관통" in d]
ok("단 구멍은 한 줄", len(hole) == 1, hole)
ok("단 구멍 글: Ø9.5 깊이 5(아래) / Ø8 깊이 4.9(위) / Ø5.2 관통",
   hole and hole[0] == "Ø9.5H7 깊이 5(아래) / Ø8H7 깊이 4.9(위) / Ø5.2H7 관통", hole)
ok("글자 겹침 0", m["overlaps"] == [] and DA.overlaps(sh, x_max=sh.w - DA.MARGIN - DA.TB_W - 4) == [], m["overlaps"])
DA.export_auto(doc, 0, os.path.join(OUT, "coupling_sheet.png"))
# 다른 부품도 겹침 0
for tn in ("드럼", "스트레이너", "뚜껑"):
    d = L.make(tn)
    s2 = DA.auto_part_sheet(d, 0)
    ok(f"{tn} 도면 글자 겹침 0", s2.meta["overlaps"] == [], s2.meta["overlaps"][:3])
# 재질을 아는 부품은 예전처럼
d = L.make("드럼"); s3 = DA.auto_part_sheet(d, 0)
ok("재질 아는 부품(드럼 PP)은 재질 · 무게 그대로", s3.meta["info"]["material"] == "PP" and s3.meta["info"]["mass"].endswith(" g"), s3.meta["info"]["mass"])

print("결과 폴더", os.path.abspath(OUT))
print("모두 통과" if not bad else f"실패 {bad}개")
sys.exit(1 if bad else 0)
