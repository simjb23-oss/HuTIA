import sys, time; sys.path.insert(0, "src")
import cadquery as cq, hutia_molding as M
ok = 0; bad = 0
def chk(name, cond, info=""):
    global ok, bad
    print(("OK  " if cond else "FAIL"), name, info); ok += bool(cond); bad += (not cond)
t0 = time.time()
box = cq.Workplane("XY").box(80, 60, 40, centered=(True, True, False)).edges("|Z").fillet(8)
rep = []
d = M.draft(box, 1.5, report=rep)
chk("구배 걸림", d.val().isValid() and M.draft_check(d)["faces"] == 0, str(M.draft_check(box)) + "→" + str(M.draft_check(d)) + str(rep))
v0 = box.val().Volume(); v1 = d.val().Volume()
chk("구배 뒤 부피 줄어듦(위로 좁아짐)", v1 < v0, f"{v0:.0f}→{v1:.0f}")
rep = []
sh = M.vshell(d, 2.0, ">Z", thick=[("<Z", 3.0)], report=rep)
bb = sh.val().BoundingBox()
# 바닥 두께 확인: 가운데에서 바닥 위 첫 면 높이
fz = M._floor_z(sh, 0, 0, 39)
chk("두께 다른 쉘(바닥 3, 옆 2)", sh.val().isValid() and abs(fz - 3.0) < 0.05, f"바닥 위 {fz:.2f} {rep}")
rep = []
r = M.rib(sh, -30, 0, 30, 0, t=1.6, h=15, draft=1.0, root_r=0.5, report=rep)
chk("구배 리브+뿌리 필렛", r.val().isValid() and r.val().Volume() > sh.val().Volume(), str(rep))
rep = []
b = M.boss(r, 20, 15, od=8, hole=3, h=20, draft=0.5, gussets=4, report=rep)
chk("보스+거싯4+구멍", b.val().isValid() and b.val().Volume() > r.val().Volume(), str(rep))
rep = []
s = M.snap_hook(b, 0, -25, 3.0, L=14, t=1.6, w=6, overhang=1.0, angle=-90, material="ABS", report=rep)
chk("스냅핏 고리", s.val().isValid() and s.val().Volume() > b.val().Volume(), f"변형률 {M.snap_strain(1.6,14,1.0)*100:.2f}% {rep}")
rep = []
s2 = M.snap_hook(b, 0, -25, 3.0, L=6, t=2.5, overhang=1.5, material="ABS", report=rep)
chk("스냅핏 변형률 경고", any("변형률" in x for x in rep), str(rep))
# 강한 필렛: 일부러 너무 큰 반지름 → 줄이거나 건너뛰고 결과는 남는다
rep = []
f = M.safe_fillet(s, s.edges(">Z").vals(), 3.0, report=rep)
chk("필렛 실패 대신 줄이기/건너뛰기", f.val().isValid(), str(rep))
c = M.compare(d, box, n=600)
chk("비교 채점기", c["max_dev"] > 0 and c["vol_diff_pct"] < 0, str(c))
cq.exporters.export(s, "../h410/test_housing.step")
print(f"{ok} 통과 / {bad} 실패, {time.time()-t0:.1f}s")
