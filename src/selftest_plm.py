# 휴티아 0.8 PLM 1차 시험(김호철) — engine/venv/Scripts/python.exe src/selftest_plm.py [결과 폴더]
# 품번 · 개정 · 재질 · 무게(실제 부피 × 밀도) · BOM 엑셀(세트 → 하위 부품) · 치수 변경 기록(언제 · 무엇 · 이전 → 새)
import sys, os, copy, json, tempfile, zipfile
import xml.etree.ElementTree as ET
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_model as M
import hutia_tags as T
import hutia_library as L
import hutia_plm as P
import hutia_fem as F

OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="hutia_plm_")
os.makedirs(OUT, exist_ok=True)
bad = 0
NS = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def ok(n, c, m=""):
    global bad
    if not c: bad += 1
    print(("OK   " if c else "FAIL ") + n, m)


def t(n, f):
    try: f()
    except Exception as e:
        import traceback; traceback.print_exc(); ok(n, False, repr(e))


def doc4():
    d = L.make("착즙기 4종 세트")
    L.insert(d, "받침 트레이")
    d["name"] = "착즙기 시험"
    return d


S = {}


def ids_and_mass():
    d = doc4()
    built, env, perrs, merrs = M.rebuild_doc(d)
    S.update(d=d, built=built, env=env)
    pns = [p["plm"]["pn"] for p in d["parts"]]
    ok("부품마다 품번 · 개정 A", all(pns) and all(p["plm"]["rev"] == "A" for p in d["parts"]), pns)
    ok("품번 겹치지 않음", len(set(pns)) == len(pns))
    ok("세트 · 문서 품번", d["library"][0].get("pn") and d["plm"]["pn"] == "HT-0000", (d["library"][0].get("pn"), d["plm"]["pn"]))
    errs = []
    for p, b in zip(d["parts"], built):
        real = b[0].val().Volume() * F.MATERIALS[p["material"]]["rho"] / 1000 if p["material"] in F.MATERIALS else None
        if real is None or abs(p["plm"]["mass_g"] - real) > 1e-3:
            errs.append((p["name"], p["material"], p["plm"]["mass_g"], real))
    ok("무게 = 실제 부피 × 밀도(FEM 재질 표와 같은 밀도)", not errs, errs or {p["name"]: p["plm"]["mass_g"] for p in d["parts"]})
    # FEM 이 적는 무게와 같은지(드럼, 굵은 격자로 빨리)
    dr = d["parts"][0]
    F.set_setup(dr, dr["material"], ["바닥면"], [{"face": "바깥 옆면", "force": 10.0, "dir": [1, 0, 0]}], h=6.0)
    r = F.run_part(dr, solid=built[0][0])
    ok("PLM 무게 = FEM 무게", abs(r["mass_g"] - dr["plm"]["mass_g"]) < 1e-3, f"{r['mass_g']:.3f} / {dr['plm']['mass_g']:.3f} g")
    old = dr["plm"]["mass_g"]
    P.set_info(d, dr["name"], material="PP"); M.rebuild_doc(d)
    ok("재질 바꾸면 무게가 밀도 비로", abs(dr["plm"]["mass_g"] / old - F.MATERIALS["PP"]["rho"] / F.MATERIALS[r["material"]]["rho"]) < 1e-6,
       f"{old:.1f} → {dr['plm']['mass_g']:.1f} g")
    try:
        P.set_info(d, dr["name"], pn=d["parts"][1]["plm"]["pn"]); ok("겹치는 품번 막음", False)
    except ValueError as e:
        ok("겹치는 품번 막음", True, str(e))
    ok("개정 다음 글자", P.next_rev("A") == "B" and P.next_rev("Z") == "AA" and P.next_rev("AZ") == "BA")
    nr = P.bump_rev(d, dr["name"], "리브 보강")
    ok("개정 올리기 A → B(기록 남음)", nr == "B" and P.history(d, dr["name"], "개정")[-1]["new"] == "B")


def bom():
    d = S["d"]
    rows = P.bom(d)
    lv = [r["level"] for r in rows]
    ok("BOM 단계: 문서 0 · 세트 1 · 하위 2 × 4 · 단품 1", lv == [0, 1, 2, 2, 2, 2, 1], lv)
    set_row, kids = rows[1], rows[2:6]
    ok("세트 아래 4부품 이름", [k["name"] for k in kids] == ["드럼", "스트레이너", "스크류", "뚜껑"], [k["name"] for k in kids])
    ok("세트 무게 = 하위 합", abs(set_row["total_g"] - sum(k["total_g"] for k in kids)) < 1e-6, set_row["total_g"])
    tot = sum(p["plm"]["mass_g"] for p in d["parts"])
    ok("문서 무게 = 모든 부품 합", abs(rows[0]["total_g"] - tot) < 1e-6, f"{rows[0]['total_g']:.1f} g · 부품 {len(d['parts'])}개")
    ok("BOM 부품 수 = 문서 부품 수", sum(r["qty"] for r in rows if r["level"] == 2 or (r["level"] == 1 and "세트" not in r["note"])) == len(d["parts"]))
    path = P.export_bom(d, os.path.join(OUT, "bom.xlsx"))
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        s1 = ET.fromstring(z.read("xl/worksheets/sheet1.xml")); s2 = ET.fromstring(z.read("xl/worksheets/sheet2.xml"))
        wb = ET.fromstring(z.read("xl/workbook.xml"))
    rws = s1.findall(".//x:row", NS)
    txt = lambda c: "".join(c.itertext())
    ok("엑셀 파일(xlsx) — 시트 BOM · 변경 기록", [s.get("name") for s in wb.findall(".//x:sheet", NS)] == ["BOM", "변경 기록"] and "[Content_Types].xml" in names)
    ok("엑셀 BOM 줄 = 머리 + 7", len(rws) == 8, len(rws))
    ok("엑셀 머리 · 한글", [txt(c) for c in rws[0]][:4] == ["레벨", "품번", "개정", "이름"])
    ok("엑셀 하위 부품 묶음(outlineLevel 1)", [r.get("outlineLevel") for r in rws[3:7]] == ["1"] * 4)
    ok("엑셀 변경 기록 줄 = 기록 수 + 1", len(s2.findall(".//x:row", NS)) == len(d["plm_log"]) + 1, len(d["plm_log"]))


def changes():
    d = S["d"]
    n0 = len(d["plm_log"])
    r = T.command(d, "screw_h 80으로"); M.rebuild_doc(d)
    new = d["plm_log"][n0:]
    e = next((x for x in new if x["what"] == "파라미터/screw_h"), None)
    ok("말 명령으로 치수 바꾸면 기록(이전 → 새)", e is not None and str(e["old"]) == "70" and str(e["new"]) == "80" and len(e["t"]) == 19,
       e)
    # 따라 바뀐 식 값도 같은 줄에 숫자로
    ok("기록에 계산값(이전 → 새)", e and e.get("old_v") == 70 and e.get("new_v") == 80, (e or {}).get("old_v"))
    ok("식이 그대로인 파라미터(drum_h)는 따로 기록 안 함", not any(x["what"] == "파라미터/drum_h" for x in new))
    # 작업 치수를 숫자로 직접(화면 칸에서 고친 것처럼)
    tray = next(p for p in d["parts"] if p["name"].startswith("받침"))
    f = next(f for f in d["parts"][0]["features"] if f["type"] == "hole")
    n1 = len(d["plm_log"]); old = f["params"]["d"]; f["params"]["d"] = "=axle_d + 2"; M.rebuild_doc(d)
    e = d["plm_log"][n1:]
    ok("작업 치수 바꾸면 「부품/부위.치수」 로 기록", len(e) == 1 and e[0]["part"] == "드럼" and e[0]["old"] == old and e[0]["new"] == "=axle_d + 2", e)
    sm = tray.get("sheet")
    if sm:
        n2 = len(d["plm_log"]); sm["t"] = 1.5; M.rebuild_doc(d)
        e = d["plm_log"][n2:]
        ok("판금 두께 바꾸면 기록", any("판금.t" in x["what"] and x["new"] == 1.5 for x in e), e)
    # 아무것도 안 바꾸고 다시 만들면 기록 없음
    n3 = len(d["plm_log"]); M.rebuild_doc(d); M.rebuild_doc(d)
    ok("안 바꾸면 기록 안 늘어남", len(d["plm_log"]) == n3)
    # 되돌리기: 옛 사본이 돌아와도 기록은 남고 「되돌린 변경」 도 한 줄
    before = copy.deepcopy(d)
    n4 = len(d["plm_log"])
    T.command(d, "screw_h 90으로"); M.rebuild_doc(d)
    d2 = before; M.rebuild_doc(d2)
    log2 = d2["plm_log"]
    ok("되돌리기 뒤에도 기록 보존 + 되돌림 한 줄", len(log2) == n4 + 2 and log2[-2]["new"] == "90" and log2[-1]["new"] == "80",
       [(x["old"], x["new"]) for x in log2[n4:]])
    S["d"] = d2
    # 부품 추가 · 삭제
    n5 = len(d2["plm_log"]); L.insert(d2, "드럼"); M.rebuild_doc(d2)
    ok("부품 넣으면 「부품 추가」", any(x["what"] == "부품 추가" for x in d2["plm_log"][n5:]), [x["part"] for x in d2["plm_log"][n5:] if x["kind"] == "부품"])
    ok("새 부품도 품번", all(p.get("plm", {}).get("pn") for p in d2["parts"]))


def save_load():
    d = S["d"]
    pth = os.path.join(OUT, "plm.hutia"); M.save(d, pth)
    raw = json.load(open(pth, encoding="utf-8"))
    ok("저장 파일에 품번 · 무게 · 기록", raw["parts"][0]["plm"]["pn"] and raw["parts"][0]["plm"]["mass_g"] and len(raw["plm_log"]) == len(d["plm_log"]))
    ok("저장 파일에 기억 사본(_plm_snap) 없음", "_plm_snap" not in raw)
    d2 = M.load(pth); n = len(d2["plm_log"]); M.rebuild_doc(d2)
    ok("다시 열어 만들어도 헛기록 없음", len(d2["plm_log"]) == n, d2["plm_log"][n:])
    T.command(d2, "screw_h 75로"); M.rebuild_doc(d2)
    ok("다시 연 뒤 고친 것도 기록", d2["plm_log"][-1]["what"] == "파라미터/screw_h" and d2["plm_log"][-1]["new"] == "75", d2["plm_log"][-1])
    P.export_bom(d2, os.path.join(OUT, "bom_after.xlsx"))
    for e in d2["plm_log"][-6:]:
        print("     ", e["t"], e["kind"], e["what"], e.get("old"), "→", e.get("new"))


for n, f in [("품번 · 무게", ids_and_mass), ("BOM", bom), ("변경 기록", changes), ("저장", save_load)]:
    t(n, f)
print(f"\n결과 폴더 {OUT}")
print("모두 통과" if bad == 0 else f"실패 {bad}개")
sys.exit(1 if bad else 0)
