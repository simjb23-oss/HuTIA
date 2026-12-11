import sys, time; sys.path.insert(0, "src")
import cadquery as cq, hutia_compare as C
t = time.time(); ok = bad = 0
def chk(n, c, i=""):
    global ok, bad
    print("OK  " if c else "FAIL", n, i); ok += bool(c); bad += (not c)
ref = cq.Workplane("XY").circle(10).extrude(50).val()
r = C.compare(ref, ref)
chk("같은 것 → 0", r["max_dev"] < 0.02 and abs(r["vol_diff_pct"]) < 0.01, str(r["max_dev"]))
r = C.compare(ref.translate(cq.Vector(0, 0, 0.3)), ref)
chk("0.3mm 옮김 → 0.3", abs(r["max_dev"] - 0.3) < 0.03, str(r["max_dev"]))
big = cq.Workplane("XY").circle(10.5).extrude(50).val()
r = C.compare(big, ref)
chk("지름 +1 → 0.5 · 부피 +10.25%", abs(r["max_dev"] - 0.5) < 0.03 and abs(r["vol_diff_pct"] - 10.25) < 0.1, f'{r["max_dev"]} {r["vol_diff_pct"]}')
bump = cq.Workplane("XY").circle(10).extrude(50).faces(">Z").workplane().circle(2).extrude(3).val()
r = C.compare(ref, bump, png="../h410/selftest_map.png")
chk("빠진 돌기 3mm 찾음(원본 쪽)", abs(r["miss_ref"] - 3.0) < 0.1 and r["worst_side"] == "원본", f'{r["miss_ref"]} {r["worst_at"]}')
chk("크기 AddOptimal", r["size_ref"] == [20.0, 20.0, 53.0], str(r["size_ref"]))
v = C.verdict(dict(r), 3, 1)
chk("판정", v["pass"] is False and "부피" in v["rule"])
print(f"{ok} 통과 / {bad} 실패, {time.time()-t:.1f}s")
