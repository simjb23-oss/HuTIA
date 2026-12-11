# 지식설계(hutia_knowledge) 자체 시험 — python selftest_knowledge.py
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_model as M
import hutia_knowledge as K

ok = fail = 0


def chk(name, cond, info=""):
    global ok, fail
    if cond:
        ok += 1; print("PASS", name)
    else:
        fail += 1; print("FAIL", name, info)


def make_doc():
    d = M.new_doc()
    d["params"] = [{"name": "W", "expr": "40"}, {"name": "H", "expr": "20"}, {"name": "T", "expr": "10"},
                   {"name": "HD", "expr": "W/8"}]
    p = d["parts"][0]; p["material"] = "스테인리스"
    M.new_feature(p, "pad", w="=W", h="=H", depth="=T")
    M.new_feature(p, "hole", d="=HD")
    d["checks"] = [{"name": "두께", "expr": "T >= 5", "msg": "너무 얇음", "level": "error"},
                   {"name": "구멍 여유", "expr": "HD < H/2 and HD > 1", "msg": "구멍이 벽에 닿음", "level": "warn"},
                   {"name": "무게", "expr": "G < 50", "msg": "무거움", "level": "warn"}]
    d["measures"] = [{"name": "V", "part": 0, "what": "volume"}, {"name": "G", "part": 0, "what": "mass"},
                     {"name": "LX", "part": 0, "what": "dx"}]
    return d


# 1. 비교식
env = {"t": 2.0, "D": 50.0}
chk("비교 참", K.check_eval("t >= 1.5", env))
chk("비교 거짓", not K.check_eval("D/t < 20", env))
chk("이어 비교", K.check_eval("1 < t < 3", env))
chk("and/or/not", K.check_eval("not (t > 5) and (D == 50 or t < 0)", env))
try:
    K.check_eval("__import__('os')", env); chk("함수 호출 막음", False)
except Exception:
    chk("함수 호출 막음", True)
try:
    K.check_eval("t + 1", env); chk("비교 아닌 식 거절", False)
except ValueError:
    chk("비교 아닌 식 거절", True)

# 2. 측정
d = make_doc()
built, env, perrs, _ = M.rebuild_doc(d)
chk("기본 만들기", built[0][0] is not None and not built[0][1] and not perrs, (built[0][1], perrs))
m = K.measure(built[0][0], "스테인리스")
v_exp = 40 * 20 * 10 - 3.14159265 * (5 / 2) ** 2 * 10
chk("부피", abs(m["volume"] - v_exp) < 0.5, m["volume"])
chk("상자", abs(m["dx"] - 40) < 1e-6 and abs(m["dy"] - 20) < 1e-6 and abs(m["dz"] - 10) < 1e-6, (m["dx"], m["dy"], m["dz"]))
chk("겉넓이 양수", m["area"] > 2 * (40 * 20 + 40 * 10 + 20 * 10) - 50, m["area"])
chk("무게(밀도)", m["mass"] is not None and abs(m["mass"] - m["volume"] / 1000 * 7.9) < 5, m["mass"])
chk("모르는 재질은 무게 없음", K.measure(built[0][0], "없는재질")["mass"] is None)

# 3. 규칙 + 측정 값 이름
res, mv, me = K.evaluate(d, built, env)
st = {c["name"]: s for c, s in res}
chk("측정 값 이름", abs(mv["LX"] - 40) < 1e-6 and not me, (mv, me))
chk("규칙 통과", st["두께"] == "ok" and st["구멍 여유"] == "ok", st)
chk("측정으로 규칙(무게 62g < 50 은 어긋남)", st["무게"] == "fail", (st, mv.get("G")))

# 4. 설계표 CSV
tmp = tempfile.mkdtemp(prefix="hk_")
csvp = os.path.join(tmp, "table.csv")
K.save_table(csvp, ["작은것", "큰것", "얇은것"], ["W", "T"], [{"W": 30, "T": 8}, {"W": "=60", "T": 12}, {"W": 40, "T": 3}])
names, cols, data = K.load_table(csvp)
chk("CSV 읽기", names == ["작은것", "큰것", "얇은것"] and cols == ["W", "T"] and data[1]["W"] == "=60", (names, cols, data))
before = [dict(r) for r in d["params"]]
out = os.path.join(tmp, "out")
rs = K.run_table(d, names, data, out_dir=out)
chk("원본 문서 그대로", d["params"] == before)
chk("구성 3개", len(rs) == 3)
vol = [r["parts"][0][1]["volume"] for r in rs]
chk("구성마다 부피 다름(작은<큰)", vol[0] < vol[1], vol)
chk("큰것 X 길이 60", abs(rs[1]["parts"][0][1]["dx"] - 60) < 1e-6)
chk("얇은것 규칙 어긋남", dict((c["name"], s) for c, s in rs[2]["checks"])["두께"] == "fail")
chk("STEP 3개", all(len(r["files"]) == 1 and os.path.getsize(r["files"][0]) > 1000 for r in rs), [r["files"] for r in rs])
chk("한 줄 결과", K.summary(rs[2]).startswith("✗ 규칙") and "두께" in K.summary(rs[2]), K.summary(rs[2]))

# 5. 없는 이름 · XLSX · 결과 CSV
rs2 = K.run_table(d, ["엉뚱"], [{"ZZ": 3}])
chk("없는 이름 알림", rs2[0]["unknown"] == ["ZZ"] and "오류" in K.summary(rs2[0]))
try:
    import openpyxl
    wb = openpyxl.Workbook(); ws = wb.active
    ws.append(["config", "W", "H"]); ws.append(["A", 25, 15]); ws.append([None, 35, None])
    xp = os.path.join(tmp, "t.xlsx"); wb.save(xp)
    n2, c2, d2 = K.load_table(xp)
    chk("XLSX 읽기 · 빈칸은 그대로", n2 == ["A", "구성2"] and c2 == ["W", "H"] and d2[1] == {"W": 35}, (n2, c2, d2))
except ImportError:
    chk("XLSX 읽기(openpyxl 없음 — 건너뜀)", True)
rp = os.path.join(tmp, "report.csv"); K.report_csv(rp, rs)
chk("결과 CSV", open(rp, encoding="utf-8-sig").read().count("\n") == 4)
n0, c0, d0 = K.table_from_doc(d)
chk("지금 값으로 표 바탕", c0 == ["W", "H", "T", "HD"] and d0[0]["HD"] == "W/8")

print(f"\n{ok}/{ok + fail} {'ALL PASS' if not fail else 'FAIL'}")
sys.exit(1 if fail else 0)
