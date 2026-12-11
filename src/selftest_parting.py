# 시험: 금형 2(hutia_parting) — 파팅 라인 · 계단 파팅 코어/캐비티
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
import hutia_parting as P
bad = 0


def ok(n, c, m=""):
    global bad
    bad += 0 if c else 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


def vol(w):
    return sum(s.Volume() for s in w.vals()) if w.vals() else 0.0


# 1) 구배 컵(위로 열림): 계단 없는 기본
cup = cq.Workplane().rect(40, 40).extrude(20, taper=3).faces(">Z").shell(-2)
r = P.core_cavity(cup)
bx, by, bz = r["block"]
vp = cup.val().Volume()
vc, vk = vol(r["core"]), vol(r["cavity"])
ok("컵 — 코어 + 캐비티 = 블록 − 부품", abs(vc + vk - (bx * by * bz - vp)) < 1e-3 * bx * by * bz, (round(vc), round(vk), round(bx * by * bz - vp)))
ok("컵 — 코어 · 캐비티 둘 다 입체", vc > 0 and vk > 0)
ok("컵 — 코어와 캐비티가 겹치지 않음", vol(r["core"].intersect(r["cavity"])) < 1e-3 * vp)
ok("컵 — 파팅 라인 있음", len(r["line"]) >= 4, len(r["line"]))
# 2) 계단 부품: 높이가 다른 두 덩어리(구배 3°) — 평면 파팅으로는 못 나눔
a = cq.Workplane().rect(30, 30).extrude(10, taper=3)
b = cq.Workplane().center(28, 0).rect(26, 30).extrude(22, taper=3).translate((0, 0, -12))
step = a.union(b)
r2 = P.core_cavity(step)
bx, by, bz = r2["block"]
vp2 = step.val().Volume()
vc2, vk2 = vol(r2["core"]), vol(r2["cavity"])
ok("계단 — 코어 + 캐비티 = 블록 − 부품", abs(vc2 + vk2 - (bx * by * bz - vp2)) < 2e-3 * bx * by * bz, (round(vc2), round(vk2), round(bx * by * bz - vp2)))
ok("계단 — 겹침 없음", vol(r2["core"].intersect(r2["cavity"])) < 1e-3 * vp2)
zs = sorted({round(e.Center().z, 1) for e in r2["line"]})
ok("계단 — 파팅 라인 높이가 둘 이상(평면 아님)", len(zs) >= 2, zs)
# 3) 캐비티를 +Z 로 들어 올리면 부품과 부딪히지 않음(빠짐 시험: 1 mm 씩 올려 겹침 0)
cav = r2["cavity"]
hit = max(vol(cav.translate((0, 0, d)).intersect(step)) for d in (1.0, 5.0, 20.0))
ok("계단 — 캐비티를 위로 빼면 부품과 안 부딪힘", hit < 1e-3 * vp2, round(hit, 3))
hit2 = max(vol(r2["core"].translate((0, 0, -d)).intersect(step)) for d in (1.0, 5.0, 20.0))
ok("계단 — 코어를 아래로 빼면 부품과 안 부딪힘", hit2 < 1e-3 * vp2, round(hit2, 3))
print("FAIL", bad) if bad else print("ALL OK")
sys.exit(1 if bad else 0)
