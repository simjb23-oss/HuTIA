# -*- coding: utf-8 -*-
"""selftest_materials — 공용 재질표(hutia_materials)와 7개 모듈 연결 시험.  python selftest_materials.py"""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_materials as HM

N = [0, 0]


def ok(name, cond, info=""):
    N[0] += 1; N[1] += bool(cond)
    print(f"[{'PASS' if cond else 'FAIL'}] {name}  {info}")


# 1 표 자체
ok("재질 30개 이상", len(HM.MATERIALS) >= 30, len(HM.MATERIALS))
need = {"PPSU", "PSU", "PEI", "PEEK", "PPS", "트라이탄", "PCTG", "SAN", "PC", "ABS", "PP", "POM", "PA66", "PA66-GF30", "TPE", "실리콘",
        "스테인리스", "STS316", "알루미늄", "ALDC12", "ZDC2"}
ok("원액기 · 블렌더 필수 재질 다 있음", need <= set(HM.MATERIALS), sorted(need - set(HM.MATERIALS)))
for n, m in HM.MATERIALS.items():
    bad = [k for k in ("ko", "kind", "iso", "rho", "E", "nu", "yld", "k", "t_max", "food", "note", "use") if m.get(k) in (None, "")]
    if bad:
        ok(f"{n} 빈 칸", False, bad)
ok("빈 칸 없음", all(not [k for k in ("ko", "kind", "iso", "rho", "E", "nu", "yld", "k", "t_max", "food", "note", "use") if m.get(k) in (None, "")] for m in HM.MATERIALS.values()))
ok("밀도 범위(0.8~9)", all(0.8 <= m["rho"] <= 9.0 for m in HM.MATERIALS.values()))
ok("플라스틱 E 1~15 GPa", all(500 <= m["E"] <= 15000 for m in HM.MATERIALS.values() if m["kind"] == "plastic"))
ok("금속 E 60~210 GPa", all(60000 <= m["E"] <= 210000 for m in HM.MATERIALS.values() if m["kind"] == "metal"))
ok("식품 접촉 값은 적합/주의/부적합", all(m["food"] in ("적합", "주의", "부적합") for m in HM.MATERIALS.values()))
ok("사출 규칙 6칸", all(m["mold"] is None or len(m["mold"]) == 6 for m in HM.MATERIALS.values()))
ok("CTI 군", all(m["cti"] in (None, "I", "II", "IIIa", "IIIb") for m in HM.MATERIALS.values()))

# 2 별명 풀기
for q, want in [("ppsu", "PPSU"), ("피피에스유", "PPSU"), ("폴리페닐설폰", "PPSU"), ("Radel", "PPSU"), ("PPSU ", "PPSU"),
                ("울템", "PEI"), ("Ultem", "PEI"), ("울템(PEI)", "PEI"), ("Tritan", "트라이탄"), ("tritan", "트라이탄"),
                ("SUS304", "스테인리스"), ("스텐", "스테인리스"), ("sus316", "STS316"), ("PC/ABS", "PC+ABS"), ("pa66 gf30", "PA66-GF30"),
                ("adc12", "ALDC12"), ("nylon", "PA66"), ("silicone", "실리콘")]:
    ok(f"별명 {q} → {want}", HM.resolve(q) == want, HM.resolve(q))
ok("없는 재질은 None", HM.resolve("없는재질") is None and HM.get("x") is None)

# 3 PPSU 값(Radel R-5000 대표값 근처)
p = HM.get("PPSU")
ok("PPSU 밀도 1.29", abs(p["rho"] - 1.29) < 0.02, p["rho"])
ok("PPSU 연속 사용 180℃ · 식품 적합", p["t_max"] >= 170 and p["food"] == "적합")
ok("PPSU 스팀 소독 메모", "소독" in p["note"])
ok("describe 한국어 한 장", "폴리페닐설폰" in HM.describe("ppsu") and "사출 규칙" in HM.describe("ppsu"))

# 4 모듈 표 모양
ok("fem_props 모양", set(HM.fem_props("PPSU")) == {"E", "nu", "rho", "yield", "note"})
ok("thermal_props 모양", set(HM.thermal_props("PPSU")) == {"k", "t_max"})
ok("recycle_entry", HM.recycle_entry("PPSU") == ("PPSU", 1.29))
ok("cam_params 에 name", HM.cam_params("PPSU")["name"] == "폴리페닐설폰" and HM.cam_params("TPE") is None)
ok("food_entry 모양", set(HM.food_entry("PPSU")) == {"food", "max_c", "note", "alias"})
ok("금속엔 수축 · 스냅핏 없음", HM.shrink("STS316") is None and HM.allow_strain("스테인리스") is None)

# 5 fill — 있는 값은 안 바꾸고 빠진 것만
t = {"ABS": {"E": 1.0, "nu": 0.3, "rho": 1.0, "yield": 1.0, "note": "내 값"}}
added = HM.fill(t, "fem")
ok("fill: 있는 ABS 그대로", t["ABS"]["E"] == 1.0 and t["ABS"]["note"] == "내 값")
ok("fill: PPSU 들어옴", "PPSU" in t and "ABS" not in added and "PPSU" in added)
t2 = {}
HM.fill(t2, "recycle", keys=["PPSU", "ppsu", "없음"], upper=True)
ok("fill: upper 열쇠 · 중복 · 없는 이름", t2 == {"PPSU": ("PPSU", 1.29)}, t2)

# 6 실제 모듈이 PPSU 를 받는지
try:
    import hutia_fem as F, hutia_fem_thermal as T, hutia_mold as MO, hutia_molding as ML, hutia_design_rules as DR
    import hutia_recycle_rules as RR, hutia_cam_more as CM, hutia_juicer as JU
    ok("hutia_fem PPSU", F.MATERIALS["PPSU"]["E"] == 2340.0 and F.MATERIALS["ABS"]["E"] == 2300.0)
    ok("hutia_fem_thermal PPSU", T.THERMAL["PPSU"]["t_max"] == 180.0)
    ok("hutia_mold PPSU 수축", MO.SHRINK["PPSU"] == 0.7 and MO.SHRINK["PP"] == 1.5)
    ok("hutia_molding PPSU 스냅핏", ML.ALLOW_STRAIN["PPSU"] == 0.05)
    r = DR.molding_rules("PPSU")
    ok("hutia_design_rules PPSU 살 1.5 · CTI IIIb(2026-12-11 PLC 4 → IIIb)", r["wall_min"] == 1.5 and DR.CTI_GROUP["PPSU"] == "IIIb")
    ok("hutia_design_rules ABS 그대로", DR.molding_rules("ABS")["wall_min"] == 1.2)
    ok("hutia_recycle PPSU · PA66-GF30 · 금속 아님", RR.is_plastic("PPSU") and RR.MATERIALS.get("PA66GF30") == ("PA66-GF30", 1.37) and not RR.is_plastic("STS316"))
    ok("hutia_recycle 표기 >PPSU<", RR.mark("PPSU") == ">PPSU<")
    ok("hutia_cam_more PPSU", CM.MATERIALS["PPSU"]["vc"] == 180)
    j = JU.check_material("피피에스유", 150)
    ok("hutia_juicer PPSU 150℃ 식품 OK", j["ok"] and j["material"] == "PPSU")
    ok("hutia_juicer SAN 뜨거운 것 X", not JU.check_material("SAN", 95)["ok"])
except Exception as e:
    ok("모듈 연결", False, repr(e))

# 7 표 문서
md = HM.table_md()
ok("table_md 줄 수", md.count("\n") >= len(HM.MATERIALS) + 1 and ">PPSU<" in md)

print(f"\nRESULT {N[1]}/{N[0]} {'ALL PASS' if N[0] == N[1] else 'FAIL'}")
sys.exit(0 if N[0] == N[1] else 1)
