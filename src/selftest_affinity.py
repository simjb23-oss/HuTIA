# hutia_affinity 시험 (박철중 2026-12-11) — python selftest_affinity.py
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.environ.get("HUTIA_SRC", r"C:\hutia_run\hu-cad\src")
sys.path[:0] = [HERE, SRC]
import cadquery as cq
import hutia_model as M
import hutia_rebuild_cache as RC
RC.install()            # 앱과 같은 순서: 캐시 먼저, 배율 · 비례가 그 위에
import hutia_affinity as A

ok = 0; bad = []


def check(name, cond):
    global ok
    if cond:
        ok += 1
    else:
        bad.append(name)
    print(("통과 " if cond else "실패 ") + name, flush=True)


def near(a, b, tol=1e-3):
    return abs(a - b) <= tol * max(1.0, abs(b))


def bb(s):
    return s.val().BoundingBox()


A.install()
check("피처 3종 등록(배율 · 비례 · 수축 보정)", all(k in M.FEATURES for k in ("scaling", "affinity", "shrink")))

base = cq.Workplane().box(40, 20, 10, centered=(False, False, False)).cut(cq.Workplane().center(10, 10).circle(4).extrude(10))
assert any(f.geomType() == "CYLINDER" for f in base.val().Faces())
V0 = base.val().Volume()


def part_with(ftype, **params):
    """기준 입체를 STEP 대신 「옮기기 없는 몸체」로: 가장 단순하게 _apply 를 바로 부른다."""
    f = {"id": "f9", "type": ftype, "name": ftype, "params": dict(M.FEATURES[ftype][1], **params), "op": "union", "suppressed": False}
    ctx = {"env": {}, "tools": {}, "ops": {}, "sketches": {}, "planes": {}, "base_dir": None}
    return M._apply(base, f, ctx)[0], ctx


s, _ = part_with("scaling", ratio=2.0)
b = bb(s)
check("배율 2(원점 기준): 크기 2배", near(b.xlen, 80) and near(b.ylen, 40) and near(b.zlen, 20) and near(b.xmin, 0))
check("배율 2: 부피 8배", near(s.val().Volume(), 8 * V0))
check("배율: 원통 구멍은 원통 그대로(닮음 변환)", any(f.geomType() == "CYLINDER" for f in s.val().Faces()))
s, _ = part_with("scaling", ratio=0.5, ref="center")
b = bb(s)
check("배율 0.5(가운데 기준): 가운데 그대로", near((b.xmin + b.xmax) / 2, 20) and near((b.zmin + b.zmax) / 2, 5) and near(b.xlen, 20))
s, _ = part_with("scaling", ratio=1.5, ref="point", cx=40, cy=20, cz=10)
b = bb(s)
check("배율(점 기준): 그 점이 그대로", near(b.xmax, 40) and near(b.ymax, 20) and near(b.zmax, 10) and near(b.xlen, 60))
s, _ = part_with("scaling", ratio=3.0, plane="XY")
b = bb(s)
check("배율(XY 평면 기준): 높이만 3배", near(b.xlen, 40) and near(b.ylen, 20) and near(b.zlen, 30))
check("배율 값에 「=식」", near(bb(part_with("scaling", ratio="=1+1")[0]).xlen, 80))

s, _ = part_with("affinity", x=1.5, y=1.0, z=0.5)
b = bb(s)
check("비례 x1.5 · y1 · z0.5", near(b.xlen, 60) and near(b.ylen, 20) and near(b.zlen, 5))
check("비례 부피 = 0.75배", near(s.val().Volume(), 0.75 * V0, 2e-3))
check("비례 뒤도 고체 · 올바름", s.val().isValid() and len(s.val().Solids()) == 1)
s, _ = part_with("affinity", x=2.0, y=1.0, z=1.0, xdir=[0, 1, 0], zdir=[0, 0, 1])
b = bb(s)
check("비례 축계(x 방향 = 문서 Y): Y 만 2배", near(b.xlen, 40) and near(b.ylen, 40) and near(b.zlen, 10))
s, _ = part_with("affinity", x=1.2, y=1.2, z=1.2, ref="center")
check("비례 셋 같으면 배율과 같음(원통 유지)", any(f.geomType() == "CYLINDER" for f in s.val().Faces()) and near(bb(s).xlen, 48))
try:
    part_with("affinity", x=0, y=1, z=1); check("배율 0 은 막음", False)
except RuntimeError:
    check("배율 0 은 막음", True)
try:
    part_with("affinity", x=2, xdir=[0, 0, 1], zdir=[0, 0, 1]); check("x · z 방향 겹치면 막음", False)
except RuntimeError:
    check("x · z 방향 겹치면 막음", True)

# 수축 보정 — 부품 재질에서
check("수축률 표: PP 1.5 · ABS 0.5", A.shrink_pct("PP") == 1.5 and A.shrink_pct("ABS") == 0.5)
doc = M.new_doc(); p = doc["parts"][0]; p["material"] = "PP"
stp = os.path.join(os.environ.get("TEMP", "."), "aff_base.step"); cq.exporters.export(base, stp)
p["features"].append({"id": "f1", "type": "step", "name": "몸", "params": {"path": stp}, "op": "union", "suppressed": False})
f = A.add_shrink(doc, 0)
built = M.rebuild_doc(doc)[0]
s = built[0][0]; b = bb(s)
check("수축 보정(PP 1.5%, 가운데 기준): 40 → 40.6", not built[0][1] and near(b.xlen, 40.6) and near(b.ylen, 20.3) and near(b.zlen, 10.15))
check("수축 보정: 가운데 그대로", near((b.xmin + b.xmax) / 2, 20))
p["material"] = "ABS"
# 캐시를 켠 채(맨 위 RC.install) 비우지 않고 재질만 바꾼다
st0 = dict(RC.STATS)
b = bb(M.rebuild_doc(doc)[0][0][0])
check("재질 ABS 로 바꾸면 0.5%(캐시 켠 채, 옛 PP 값 안 남음)", near(b.xlen, 40.2))
check("재질 바꿈: 몸(STEP) 단계는 캐시에서 다시 씀", RC.STATS["hit"] > st0["hit"])
p["material"] = "PP"
check("재질 PP 로 되돌리면 다시 1.5%", near(bb(M.rebuild_doc(doc)[0][0][0]).xlen, 40.6))
import hutia_mold as MO
old_pp = MO.SHRINK["PP"]; MO.SHRINK["PP"] = 2.0
check("재질표 수축률을 고치면 새 값(2%)", near(bb(M.rebuild_doc(doc)[0][0][0]).xlen, 40.8))
MO.SHRINK["PP"] = old_pp
p["material"] = "ABS"
f["params"].update({"pct": 1.0, "pct_z": 2.0})
b = bb(M.rebuild_doc(doc)[0][0][0])
check("수축률 직접 · 축마다(z 2%)", near(b.xlen, 40.4) and near(b.zlen, 10.2))
f["params"].update({"pct": "", "pct_z": "", "material": "없는재질"})
e = M.rebuild_doc(doc)[0][0][1]
check("모르는 재질은 오류로 알려 줌", f["id"] in e and "수축률" in e[f["id"]])
f["params"].update({"material": "", "pct": 20})
e = M.rebuild_doc(doc)[0][0][1]
check("수축률 범위 밖(20%)은 오류", f["id"] in e)

A.uninstall()
check("uninstall: 피처 빠짐", not any(k in M.FEATURES for k in ("scaling", "affinity", "shrink")))
print(f"\nselftest_affinity {ok}/{ok + len(bad)}" + (" 실패: " + ", ".join(bad) if bad else ""))
sys.exit(1 if bad else 0)
