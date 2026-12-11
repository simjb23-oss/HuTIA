# 조립도 부품 표 ↔ PLM BOM 시험 (주철민) — engine/venv/Scripts/python.exe -I -X utf8 src/selftest_drawing_bom.py [결과 폴더]
# 합격 기준: 세트에 부품을 넣거나 빼면 부품 표와 풍선이 같이 바뀌고, BOM 엑셀(hutia_plm.export_bom)과 부품 표 줄이 하나도 다르지 않다.
# 함께: 드럼 재질은 part["material"] 한 곳 — 도면 · PLM 무게가 같은 값을 읽는다.
import sys, os, re, zipfile
from xml.sax.saxutils import unescape
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_model as M
import hutia_library as L
import hutia_drawing as D
import hutia_drawing_auto as DA
import hutia_plm as P

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out", "drawing_bom")
os.makedirs(OUT, exist_ok=True)
bad = 0


def ok(n, c, m=""):
    global bad
    if not c: bad += 1
    print(("OK   " if c else "FAIL ") + n, m)


def xlsx_rows(path):
    """BOM 엑셀 첫 시트 → 줄 목록(첫 줄 머리 빼고). 칸 = 레벨 · 품번 · 개정 · 이름 · 재질 · 수량 · 단위 무게 · 무게 합 …"""
    z = zipfile.ZipFile(path)
    name = next(n for n in z.namelist() if re.match(r"xl/worksheets/sheet1\.xml$", n))
    xml = z.read(name).decode("utf-8")
    out = []
    for row in re.findall(r"<row [^>]*>(.*?)</row>", xml, re.S):
        cells = {}
        for ref, body in re.findall(r'<c r="([A-Z]+)\d+"[^>]*>(.*?)</c>', row, re.S):
            m = re.search(r"<t[^>]*>(.*?)</t>", body, re.S) or re.search(r"<v>(.*?)</v>", body, re.S)
            cells[ref] = unescape(m.group(1)) if m else ""
        out.append([cells.get(c, "") for c in "ABCDEFGHIJ"])
    return out[1:]


def num(v):
    try:
        return round(float(v), 1)
    except (TypeError, ValueError):
        return None


def same_as_excel(sh, tag):
    """부품 표(meta · 그려진 글) = 엑셀 줄(문서 줄 빼고) — 품번 · 개정 · 이름 · 재질 · 수량 · 무게 합 모두."""
    p = os.path.join(OUT, f"bom_{tag}.xlsx"); P.export_bom(S, p)
    ex = [r for r in xlsx_rows(p) if r[0] != "0"]
    rows = sh.meta["bom"]
    a = [(str(r["level"]), r["pn"], r["rev"], str(r["name"]), str(r["material"]), str(r["qty"]), num(r["mass_g"])) for r in rows]
    b = [(e[0], e[1], e[2], e[3].strip(), e[4], e[5], num(e[7])) for e in ex]
    diff = [(x, y) for x, y in zip(a, b) if x != y]
    ok(f"[{tag}] 부품 표 {len(a)}줄 = BOM 엑셀 {len(b)}줄, 다른 줄 0", len(a) == len(b) and not diff, diff[:3])
    T = [str(it[3]).strip() for it in sh.items if it[0] == "text"]
    drawn = all(r["pn"] in T and str(r["name"])[:24] in T for r in rows)
    ok(f"[{tag}] 그려진 부품 표에 줄마다 품번 · 품명", drawn)
    return rows


def balloons_match(sh, tag, want):
    rows = sh.meta["bom"]
    byname = {n: r["no"] for r in rows for n in r["parts"]}
    bl = sh.meta["balloons"]
    good = all(no is not None and byname.get(nm) == no for no, nm in bl)
    sep = set(sh.meta.get("separate") or [])   # 별도 부품(주스 컵)은 표에만 — 풍선 없음
    nos = sorted(r["no"] for r in rows if not r["set"] and not set(r["parts"]) <= sep)
    ok(f"[{tag}] 풍선 {len(bl)}개 · 번호 = 부품 표 번호 {nos}", good and len(bl) == want and sorted(no for no, _ in bl) == nos, bl)
    inside = all(DA.MARGIN <= it[2] <= sh.h - DA.MARGIN for it in sh.items if it[0] == "text" and it[4] == 3.5 and str(it[3]).isdigit())
    ok(f"[{tag}] 풍선이 모두 종이 테두리 안", inside)
    T = [str(it[3]) for it in sh.items if it[0] == "text" and it[4] == 3.5 and str(it[3]).isdigit()]   # 풍선 글(3.5 · 숫자)
    ok(f"[{tag}] 풍선 글 = 번호 1~{len(nos)}", sorted(T, key=int) == [str(n) for n in nos], T)


# ── 1) 착즙기 4종 세트 ──
S = L.make("착즙기 4종 세트")
sh = DA.auto_assembly_sheet(S)
D.render(sh, os.path.join(OUT, "asm_4.png"))
rows = same_as_excel(sh, "4종")
ok("[4종] 세트 줄 1 + 부품 4줄(세트 줄은 번호 없음)", len(rows) == 5 and rows[0]["set"] and rows[0]["no"] == "" and [r["no"] for r in rows[1:]] == [1, 2, 3, 4],
   [(r["no"], r["name"]) for r in rows])
ok("[4종] 품번이 PLM(HT-0001 꼴) · 개정 A", all(str(r["pn"]).startswith("HT-") and r["pn"][3:].isdigit() for r in rows) and all(r["rev"] == "A" for r in rows),
   [r["pn"] for r in rows])
balloons_match(sh, "4종", 4)
drum = next(p for p in S["parts"] if p["name"] == "드럼")
dr = next(r for r in rows if r["name"] == "드럼")
ok("드럼 재질 PP 한 곳 — 부품 표 · PLM", drum["material"] == "PP" and dr["material"] == "PP" and abs(dr["mass_g"] - drum["plm"]["mass_g"]) < 1e-6, (dr["material"], dr["mass_g"]))
psh = DA.auto_part_sheet(S, "드럼")
ok("드럼 부품도 재질 · 무게 = PLM(PP 0.905)", psh.meta["info"]["material"] == "PP" and psh.meta["info"]["mass"] == f"{drum['plm']['mass_g']:.1f} g",
   (psh.meta["info"]["material"], psh.meta["info"]["mass"], drum["plm"]["mass_g"]))
ok("PLM 밀도 = 해석 재질 표(PP)", P.density("PP") == __import__("hutia_fem").MATERIALS["PP"]["rho"])

# ── 2) 부품 넣기: 회전솔 · 주스 컵 ──
L.insert(S, "회전솔", into_set=True); L.insert(S, "주스 컵", into_set=True)
sh = DA.auto_assembly_sheet(S)
D.render(sh, os.path.join(OUT, "asm_add.png"))
rows = same_as_excel(sh, "넣기")
names = [r["name"] for r in rows if not r["set"]]
ok("[넣기] 부품 표에 새 부품 줄이 생김", any("회전솔" in n or "솔" in n for n in names) and any("컵" in n for n in names), names)
balloons_match(sh, "넣기", len([n for r in rows for n in r["parts"] if not (lambda q: q.get("hidden") or q.get("separate"))(next(p for p in S["parts"] if p["name"] == n))]))
# 넣기 그림 고침(곽두팔 msg_e189b4322f8e420495cc1b53a30e859c) — 재질 · 자리 · 세트 아래
WANT = {"드럼": "PP", "스트레이너": "PEI", "스크류": "PEI", "뚜껑": "트라이탄", "회전솔": "PP", "주스 컵": "트라이탄"}
got = {p["name"]: p["material"] for p in S["parts"]}
ok("[재질] 틀마다 재질(PEI · 트라이탄 · PP)", all(got.get(k) == v for k, v in WANT.items()), got)
cupr = next(r for r in rows if r["name"] == "주스 컵")
ok("[재질] 주스 컵 트라이탄 무게 < 200 g(스테인리스 547 g 아님)", cupr["mass_g"] is not None and cupr["mass_g"] < 200, cupr["mass_g"])
try:
    bad_doc = {"parts": [dict(M.new_part("시험"), material="언옵타늄")]}
    L.check_materials(bad_doc); ok("[재질] 밀도 표에 없는 재질은 오류", False)
except ValueError as e:
    ok("[재질] 밀도 표에 없는 재질은 오류", "밀도 표에 없습니다" in str(e), str(e))
ok("[재질] PEI 밀도 1.27 = 해석 재질 표", P.density("PEI") == __import__("hutia_fem").MATERIALS["PEI"]["rho"] == 1.27)
lv = {r["name"]: r["level"] for r in rows}
ok("[세트] 회전솔 · 주스 컵이 세트 아래(레벨 2)", lv.get("회전솔") == 2 and lv.get("주스 컵") == 2, lv)
setr = rows[0]; kids = [r for r in rows if r["level"] == 2]
ok("[세트] 세트 무게 = 하위 6개 합(새 부품 포함)", setr["set"] and len(kids) == 6 and abs(setr["mass_g"] - sum(k["mass_g"] for k in kids)) < 0.05,
   (setr["mass_g"], round(sum(k["mass_g"] for k in kids), 1)))
ok("[자리] 주스 컵 = 별도 부품(단면에 없음 · 표에만)", sh.meta["separate"] == ["주스 컵"] and "주스 컵" not in sh.meta["section_parts"]
   and any("별도 부품" in str(it[3]) for it in sh.items if it[0] == "text"), (sh.meta["separate"], sh.meta["section_parts"]))
ok("[자리] 회전솔은 단면 안(드럼 안 조립 구속)", "회전솔" in sh.meta["section_parts"] and not any("회전솔" in (a + b) for a, b, _ in sh.meta["interference"]),
   sh.meta["interference"])
built2 = M.rebuild_doc(S)[0]
bb = {p["name"]: M.placed(p, b[0]).val().BoundingBox() for p, b in zip(S["parts"], built2)}
ok("[자리] 회전솔 축 = 드럼 축, 드럼 안", abs(bb["회전솔"].center.x - bb["드럼"].center.x) < 0.05 and abs(bb["회전솔"].center.y - bb["드럼"].center.y) < 0.05
   and bb["회전솔"].zmin >= bb["드럼"].zmin and bb["회전솔"].zmax <= bb["드럼"].zmax + 0.01, (round(bb["회전솔"].center.x, 2), round(bb["회전솔"].zmin, 1), round(bb["회전솔"].zmax, 1)))
vb = sh.meta["view_box"]
ok("[자리] 척도 1:2 이상", sh.meta["scale"] >= 0.5, D.scale_label(sh.meta["scale"]))
ok("[자리] 뷰가 종이(그릴 칸)의 50% 이상", vb["frac"] >= 0.5, f"{vb['frac']:.2f}")

# ── 3) 부품 빼기: 주스 컵 · 뚜껑 ──
for nm in [p["name"] for p in S["parts"] if "컵" in p["name"]] + ["뚜껑"]:
    S["parts"] = [p for p in S["parts"] if p["name"] != nm]
    for e in S.get("library", []):
        if nm in e.get("parts", []):
            e["parts"].remove(nm)
    S["constraints"] = [c for c in S.get("constraints", []) if nm not in str(c)]
sh = DA.auto_assembly_sheet(S)
D.render(sh, os.path.join(OUT, "asm_remove.png"))
rows = same_as_excel(sh, "빼기")
names = [n for r in rows for n in r["parts"]]
ok("[빼기] 뺀 부품(주스 컵 · 뚜껑) 줄이 없어짐", "뚜껑" not in names and not any("컵" in n for n in names), names)
balloons_match(sh, "빼기", len(names))

print(f"\n결과 폴더 {OUT}")
print("모두 통과" if bad == 0 else f"실패 {bad}개")
sys.exit(1 if bad else 0)
