# 자원순환 규정 시험(박철중 2026-12-11, 심준보 msg_28cb303c)
import sys, os; sys.path.insert(0, "src")
import cadquery as cq
import hutia_recycle_rules as R
ok = bad = 0


def chk(n, c, i=""):
    global ok, bad
    print(("OK  " if c else "FAIL"), n, i); ok += bool(c); bad += (not c)


chk("표기 ABS", R.mark("ABS") == ">ABS<")
chk("표기 유리섬유 30%", R.mark("PP", "GF", 30) == ">PP-GF30<")
chk("표기 난연 PC+ABS", R.mark("PC+ABS", fr=True) == ">PC+ABS-FR<")
chk("표기 트라이탄 = PCT", R.mark("Tritan") == ">PCT<")
chk("모르는 재질은 None", R.mark("나무") is None)
box = cq.Workplane().box(40, 30, 20).val()                       # 24 cm³
chk("무게 ABS 24cm³ = 25.2g", abs(R.mass_g(box, "ABS") - 25.2) < 0.01, f"{R.mass_g(box, 'ABS'):.2f}")
chk("무게 PP-GF30 이 PP 보다 무거움", R.mass_g(box, "PP", filler_pct=30) > R.mass_g(box, "PP"))
r = R.check_part(box, "ABS", "커버")
chk("25g 넘는데 표기 없음 → 오류", r[0]["level"] == "오류" and ">ABS<" in r[0]["msg"], r[0]["msg"])
r = R.check_part(box, "ABS", "커버", marked=">ABS<")
chk("표기 맞으면 통과", r[0]["ok"])
r = R.check_part(box, "ABS", "커버", marked=">PP<")
chk("표기 틀리면 오류", not r[0]["ok"] and "틀림" in r[0]["msg"])
small = cq.Workplane().box(10, 10, 10).val()
r = R.check_part(small, "PP", "고리")
chk("25g 아래는 권장(정보)", r[0]["ok"] and r[0]["level"] == "정보")
r = R.check_part(box, "STS304", "칼날")
chk("금속은 대상 아님", r[0]["ok"] and "금속" in r[0]["msg"])
r = R.check_part(box, "PC", "몸통", marked=">PC<", insert_metal=True, glued=True, coated=True)
kinds = {x["rule"] for x in r if not x["ok"]}
chk("인서트 · 접착 · 도장 경고", {"REC-INSERT", "REC-GLUE", "REC-COAT"} <= kinds, str(kinds))
chk("PVC 경고", any(x["rule"] == "REC-PVC" for x in R.check_part(box, "PVC", "선")))
parts = [{"name": "몸통", "solid": box, "material": "ABS", "marked": ">ABS<"},
         {"name": "드럼", "volume": 60000, "material": "Tritan", "marked": ">PCT<"},
         {"name": "스크류", "volume": 40000, "material": "PEI"},
         {"name": "패킹", "volume": 3000, "material": "Silicone"},
         {"name": "칼날", "volume": 2000, "material": "STS304"},
         {"name": "손잡이", "volume": 30000, "material": "PP", "filler": "GF", "filler_pct": 30, "insert_metal": True}]
rows, s = R.check_assembly(parts)
chk("조립: 표기 없는 스크류 · 손잡이 오류 2", s["errors"] == 2, R.report(rows))
chk("조립: 플라스틱 종류 5", len(s["kinds"]) == 5, str(s["kinds"]))
chk("조립: 표기 비율 < 100%", s["marked_share"] < 1.0, str(s["marked_share"]))
chk("조립: 분리 어려운 결합 = 손잡이", any(x["rule"] == "REC-DISASM" and "손잡이" in x["msg"] for x in rows))
chk("규정 11개 · id 겹치지 않음", len(R.RULES) == 11 and len({r[0] for r in R.RULES}) == 11)
p = R.write_md()
txt = open(p, encoding="utf-8").read()
chk("문서(docs/자원순환규정.md)", "ISO 11469" in txt and "`>PP<`" in txt and "WEEE" in txt, p)
print(f"\n{ok}/{ok + bad} 통과")
sys.exit(1 if bad else 0)
