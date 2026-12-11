# hutia_design_rules_fix 자체 시험 — 곡면 구배 · 두께 고름 · install
import sys

import numpy as np
import cadquery as cq

import hutia_design_rules as R
import hutia_design_rules_ui as RU
import hutia_molding as MO
import hutia_design_rules_fix as F

ok_n, bad_n = 0, 0


def chk(name, cond, info=""):
    global ok_n, bad_n
    if cond:
        ok_n += 1; print("통과", name, info)
    else:
        bad_n += 1; print("실패", name, info)


# ① 곡면 구배
cyl = cq.Workplane("XY").circle(20).extrude(50)                                  # 곧은 원통(Z) — 옛 검사는 0면
old = MO.draft_check(cyl, angle_min=0.5, pull=(0, 0, 1))
new = F.draft_faces(cyl, 0.5, (0, 0, 1))
chk("곧은 원통: 옛 검사는 못 봄", old["faces"] == 0, str(old))
chk("곧은 원통: 새 검사는 곡면 1면", new["curved"] == 1 and new["plane"] == 0 and new["area"] > 6000, str(new))
cone = cq.Workplane("XY").circle(20).workplane(offset=50).circle(20 - 50 * np.tan(np.radians(1.0))).loft()
d = F.draft_faces(cone, 0.5, (0, 0, 1))
chk("1° 구배 원뿔: 합격", d["faces"] == 0, str(d))
sph = cq.Workplane("XY").sphere(20)
d = F.draft_faces(sph, 0.5, (0, 0, 1))
chk("공(파팅선 지나감): 세지 않음", d["faces"] == 0, str(d))
hcyl = cq.Workplane("YZ").circle(15).extrude(60)                                # 가로 누운 원통(X)
d = F.draft_faces(hcyl, 0.5, (0, 0, 1))
chk("누운 원통 Z 방향: 옆면 안 셈 · 끝 평면 2", d["curved"] == 0 and d["plane"] == 2, str(d))
p, a = F.guess_pull(hcyl)
chk("누운 원통 빼기 방향 짐작 ≠ X(X 로 빼면 옆면이 곧음)", p != (1, 0, 0), str(a))
box = cq.Workplane("XY").rect(60, 40).extrude(30).edges("|Z").fillet(5)
d = F.draft_faces(box, 0.5, (0, 0, 1))
chk("세운 상자 + 세운 R5: 평면 4 · 곡면 4", d["plane"] == 4 and d["curved"] == 4, str(d))
tbox = cq.Workplane("XY").rect(60, 40).extrude(30, taper=2)
tbox = tbox.edges(cq.selectors.BoxSelector((-40, -30, 5), (40, 30, 25))).fillet(3)
d = F.draft_faces(tbox, 0.5, (0, 0, 1))
chk("2° 구배 상자 + 모서리 R: 합격", d["faces"] == 0, str(d))
rows = F.check_draft(cyl, "ABS", (0, 0, 1))
chk("check_draft 줄: MOLD-DRAFT 불합격 · 곡면 1", rows[0]["rule"] == "MOLD-DRAFT" and not rows[0]["ok"] and "곡면 1" in rows[0]["msg"], rows[0]["msg"])

# ② 두께 고름
st = F.wall_stats(np.full(100, 2.0), np.ones(100))
chk("고른 2mm: 합격", all(r["ok"] for r in F.check_wall(st, "ABS")), str(st))
t = np.r_[np.full(70, 2.0), np.full(20, 3.2), np.full(10, 6.0)]                  # 리브 뿌리 · 보스(옛 기준이면 경고)
st = F.wall_stats(t, np.ones(100))
old = R.check_wall([float(np.percentile(t, 5)), 2.0, float(np.percentile(t, 95))], "ABS")
chk("리브 · 보스 섞인 2mm 벽: 옛 기준 경고", not old[1]["ok"], str(old[1]["value"]))
rw = F.check_wall(st, "ABS")
chk("같은 벽: 새 기준 합격(70% 띠 안) · 두꺼운 곳 적음", rw[1]["ok"] and st["thick_frac"] == 0.3 and "두꺼운 곳" in rw[1]["msg"], str(st))
t = np.r_[np.full(50, 1.5), np.full(50, 3.0)]
st = F.wall_stats(t, np.ones(100))
chk("1.5 / 3.0 반반: 새 기준도 경고", not F.check_wall(st, "ABS")[1]["ok"], str(st))
st = F.wall_stats(np.r_[np.full(90, 2.0), np.full(10, 0.4)], np.ones(100))
chk("얇은 곳 0.4mm: MOLD-WALL 오류", not F.check_wall(st, "ABS")[0]["ok"], str(st))
st = F.wall_stats(np.r_[np.full(50, 2.0), np.full(50, np.nan)], np.ones(100))
chk("못 잰 곳(nan)은 뺌", st["in_frac"] == 1.0, str(st))
chk("모두 nan → None", F.wall_stats(np.full(5, np.nan), np.ones(5)) is None)

# install · 묶음 검사
F.install(); F.install()
chk("install: RU.check · guess_pull · R.check_draft 바뀜", RU.check is F.check and RU.guess_pull is F.guess_pull and R.check_draft is F.check_draft)
shell = cq.Workplane("XY").rect(60, 40).extrude(30, taper=2).faces(">Z").shell(-2)
res = RU.check_part_of(None, {"material": "ABS"}, shell)
rr = {r["rule"]: r for r in res["rows"]}
chk("구배 상자 껍데기: 구배 합격", rr["MOLD-DRAFT"]["ok"], rr["MOLD-DRAFT"]["msg"])
chk("구배 상자 껍데기: 살두께 합격", rr["MOLD-WALL"]["ok"] and rr["MOLD-WALL-VAR"]["ok"], rr["MOLD-WALL-VAR"]["msg"])
chk("빼기 방향 Z", res["pull"] == (0, 0, 1), str(res["pull"]))
chk("등급 · 개수 모양 같음", set(res["counts"]) == set(RU.LEVELS) and res["human"], str(res["counts"]))
cshell = cq.Workplane("XY").circle(20).extrude(40).faces(">Z").shell(-2)
res = RU.check(cshell, "PP")
rr = {r["rule"]: r for r in res["rows"]}
chk("곧은 컵(PP): 곡면 구배 오류로 잡힘", not rr["MOLD-DRAFT"]["ok"] and rr["MOLD-DRAFT"]["level"] == "오류", rr["MOLD-DRAFT"]["msg"])
chk("곧은 컵: 빼기 방향 Z(옆으로 빼면 속이 언더컷)", res["pull"] == (0, 0, 1), [r["msg"] for r in res["rows"] if r["rule"] == "측정"][0])
res = RU.check(cshell, "PP", walls=[2.0, 2.0, 2.1])
chk("살두께 숫자로 주면 원래 규정", any(r["rule"] == "MOLD-WALL" and r["value"] == (2.0, 2.1) for r in res["rows"]))

print(f"\n합계 통과 {ok_n} · 실패 {bad_n}")
sys.exit(1 if bad_n else 0)
