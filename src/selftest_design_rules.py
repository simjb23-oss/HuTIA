# 휴티아 설계 규정집 시험 — engine/venv/Scripts/python.exe -X utf8 src/selftest_design_rules.py
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_design_rules as R

bad = cnt = 0
def ok(n, c, m=""):
    global bad, cnt
    cnt += 1
    if not c: bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)

# ISO 2768-1 (원문 표 값)
ok("2768m 25mm", R.iso2768_lin(25) == 0.2)
ok("2768m 100mm", R.iso2768_lin(100) == 0.3)
ok("2768m 488mm", R.iso2768_lin(488) == 0.8)
ok("2768f 10mm", R.iso2768_lin(10, "f") == 0.1)
ok("2768c 200mm", R.iso2768_lin(200, "c") == 1.2)
ok("2768v 2mm 없음", R.iso2768_lin(2, "v") is None)
ok("0.3mm 따로 지시", R.iso2768_lin(0.3) is None)
ok("R 4mm m", R.iso2768_radius(4) == 0.5)
ok("도면 표와 같은 값", all(R.iso2768_lin((a + b) / 2) == t for a, b, t in
    [(0.5, 3, 0.1), (3, 6, 0.1), (6, 30, 0.2), (30, 120, 0.3), (120, 400, 0.5), (400, 1000, 0.8), (1000, 2000, 1.2)]))
# ISO 2768-2
ok("K 평면 50", R.iso2768_geo(50, "K") == 0.2)
ok("H 평면 5", R.iso2768_geo(5, "H") == 0.02)
ok("K 직각 200", R.iso2768_geo(200, "K", "perp") == 0.6)
ok("K 흔들림", R.iso2768_geo(10, "K", "runout") == 0.2)
# IEC 60335-1
ok("공간 기초 1.5", R.clearance() == 1.5)
ok("공간 강화 3.0", R.clearance(insulation="reinforced") == 3.0)
ok("연면 IIIa 2.5", R.creepage() == 2.5)
ok("연면 강화 5.0", R.creepage(insulation="reinforced") == 5.0)
ok("연면 오염3 I 3.2", R.creepage(pollution=3, group="I") == 3.2)
ok("120V 임펄스 1500", R.impulse_voltage(120) == 1500)
# 넘어짐: 200x200 바닥, 무게중심 높이 300 → atan(100/300)=18.4° 합격 / 높이 700 → 8.1° 불합격
base = [(-100, -100), (100, -100), (100, 100), (-100, 100)]
s = R.stability((0, 0, 300), base); ok("넘어짐 합격 18.4°", s["ok"] and abs(s["min_angle"] - 18.43) < 0.05, s["msg"])
s = R.stability((0, 0, 700), base); ok("넘어짐 불합격 8.1°", not s["ok"], s["msg"])
s = R.stability((60, 0, 300), base); ok("치우친 무게중심 7.6°", not s["ok"] and abs(s["min_angle"] - 7.59) < 0.05, s["msg"])
# 손가락
ok("구멍 8mm 안전", R.probe_opening(8)["ok"])
ok("구멍 15mm 위험", not R.probe_opening(15)["ok"])
ok("구멍 15mm 깊이 90 안전", R.probe_opening(15, 90)["ok"])
# 사출
ok("살두께 합격", all(r["ok"] for r in R.check_wall([2.0, 2.2, 2.4])))
ok("살두께 차이 불합격", not R.check_wall([1.5, 3.0])[1]["ok"])
ok("리브 두꺼움", not R.check_rib(1.6, 6, 2.0)[0]["ok"])
ok("리브 합격", all(r["ok"] for r in R.check_rib(1.2, 6, 2.0)))
ok("보스 갈라짐", not R.check_boss(5, 3, 2.0)[0]["ok"])
# 종합
rows = R.check_part(material="ABS", walls=[2.0, 2.2], ribs=[(1.2, 6)], bosses=[(6, 3)], openings=[(30, 40)],
                    com=(0, 0, 250), base_pts=base, gaps=[("모터 단자-겉면", 2.0, 3.0, "basic")])
ok("종합 줄 수", len(rows) == 10, str(len(rows)))
ok("투입구 30mm 잡음", any(r["rule"] == "IEC-PROBE" and not r["ok"] for r in rows))
print(R.report(rows, "예시 원액기 몸통"))
# 모양 구배 검사(cadquery)
try:
    import cadquery as cq
    box = cq.Workplane().box(80, 60, 40)
    ok("상자 수직벽 구배 NG", not R.check_draft(box)[0]["ok"])
    import hutia_molding as MO
    dr = MO.draft(box, angle=1.5)
    ok("구배 넣으면 OK", R.check_draft(dr)[0]["ok"])
except Exception as e:
    ok("구배 검사", False, repr(e))
# 규정집 문서
p = R.write_docs(); txt = open(p, encoding="utf-8").read()
ok("규정집 문서", "IEC 60335-1" in txt and "ISO 2768-1" in txt and len(R.RULES) >= 25, p)
print(f"\n{cnt - bad}/{cnt}")
sys.exit(1 if bad else 0)
