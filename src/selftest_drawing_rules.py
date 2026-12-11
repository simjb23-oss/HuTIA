# 도면 검사(DW-01~04: 사이즈 표기 누락 · 재질 표기) 시험 — engine/venv/Scripts/python.exe -X utf8 src/selftest_design_rules_dw.py
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
import hutia_drawing_rules as R

bad = cnt = 0
def ok(n, c, m=""):
    global bad, cnt
    cnt += 1
    if not c: bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)

# 100x80x20 판 + Ø10 구멍 4개 + Ø30 보스
p = (cq.Workplane().box(100, 80, 20).faces(">Z").workplane().rect(70, 50, forConstruction=True).vertices().hole(10)
     .faces(">Z").workplane().circle(15).extrude(10)).val()
req = R.required_sizes(p)
ok("전체 크기 100·80·30", req["overall"] == [100, 80, 30], str(req))
ok("지름 10 · 30", req["diameters"] == [10, 30], str(req))
d, l = R.dim_values(["가로 100 ±0.5", "4-Ø10 H7", "높이 30", "바깥 Ø30 ±0.2", "PCD Ø40"])
ok("글자 → 지름 [10,30,40]", sorted(d) == [10, 30, 40], str(d))
ok("글자 → 길이 [100,30] (공차 · 개수 뺌)", sorted(l) == [30, 100], str(l))

full = ["가로 100 ±0.5", "세로 80 ±0.3", "높이 30 ±0.3", "4-Ø10", "바깥 Ø30 ±0.2"]
iss = {i.rule: i for i in R.drawing_check(p, full, "ABS HF380 흰색", ["재질 각인 >ABS<"])}
ok("다 있으면 오류 없음", all(i.level != "오류" for i in iss.values()), str([i.msg for i in iss.values()]))

iss = {i.rule: i for i in R.drawing_check(p, ["가로 100", "높이 30", "Ø30"], "미정")}
ok("세로 80 누락 잡음", iss["DW-01"].level == "오류" and "세로 80" in iss["DW-01"].msg, iss["DW-01"].msg)
ok("Ø10 누락 잡음", iss["DW-02"].level == "오류" and "Ø10" in iss["DW-02"].msg, iss["DW-02"].msg)
ok("재질 미정 잡음", iss["DW-03"].level == "오류", iss["DW-03"].msg)

iss = {i.rule: i for i in R.drawing_check(p, full, "PP")}
ok("PP 25g 넘는데 각인 지시 없음 → 오류", iss["DW-04"].level == "오류" and ">PP<" in iss["DW-04"].msg, iss["DW-04"].msg)
small = cq.Workplane().box(10, 10, 5).val()
iss = {i.rule: i for i in R.drawing_check(small, ["가로 10", "세로 10", "높이 5"], "PP")}
ok("1g 부품은 각인 검사 안 함", "DW-04" not in iss)
ok("DW 규정 4개 등록", sum(r[0].startswith("DW-") for r in R.RULES) == 4)

print(f"\n{cnt - bad}/{cnt}")
sys.exit(1 if bad else 0)
