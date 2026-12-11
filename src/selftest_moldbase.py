"""selftest_moldbase — 금형 베이스 · 밀핀 자체 시험(주철민 2026-12-11)
돌리기: engine/venv/Scripts/python.exe -I -X utf8 selftest_moldbase.py [hu-cad/src]"""
import itertools
import math
import os
import sys
import time

SRC = sys.argv[1] if len(sys.argv) > 1 else r"C:\hutia_run\hu-cad\src"
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), SRC]
os.chdir(SRC)
import cadquery as cq
import hutia_moldbase as MB

res = []
t0 = time.time()


def ok(name, cond, info=""):
    res.append(bool(cond)); print(("통과 " if cond else "실패 ") + name, info, flush=True)


# 시험 부품: 뒤집힌 쟁반(아래가 열린 80×60×25, 벽 10 · 천장 3) + 위판 가운데 Ø10 구멍 — 코어가 안쪽으로 들어가는 꼴
tray = (cq.Workplane().box(80, 60, 25, centered=(True, True, False))
        .cut(cq.Workplane().box(60, 40, 22, centered=(True, True, False)))
        .cut(cq.Workplane().circle(5).extrude(30)))
part = tray.val()
V = part.Volume()

# 1. 밀핀 자리
pts = MB.place_pins(part, parting_z=0.5, d=4.0, clear=1.0, max_pins=24)
ok("밀핀 자리가 생김", len(pts) >= 4, len(pts))
faces = MB.pin_faces(part, 30.0)
ok("밀 수 있는 면 = 아래를 보는 평면(벽 끝 · 천장 안쪽)", len(faces) >= 2, [round(f.Center().z, 2) for f in faces])
# 파팅면 0.5 → 벽 끝(z=0) 만 코어 쪽
ok("파팅면 아래 면에만", all(abs(z) < 1e-6 for _, _, z in pts), sorted({z for *_, z in pts}))
need = 4.0 / 2 + 1.0
f0 = [f for f in faces if abs(f.Center().z) < 1e-6][0]
ok("모든 핀이 면 둘레에서 d/2+clear 이상", all(MB._dist_to_edges(f0, x, y, z) >= need - 1e-6 for x, y, z in pts))
pitch = max(16.0, 60 / 4)
ok("핀끼리 pitch 이상", all(math.hypot(a[0] - b[0], a[1] - b[1]) >= pitch - 1e-6 for a, b in itertools.combinations(pts, 2)))

# 파팅면을 위로(천장 안쪽 z=22 도 코어 쪽) → Ø10 구멍을 피함
pts2 = MB.place_pins(part, parting_z=24.0, d=4.0, clear=1.0, max_pins=40)
roof = [p for p in pts2 if abs(p[2] - 22) < 1e-6]
ok("천장 안쪽에도 놓임", len(roof) >= 1, len(roof))
ok("Ø10 구멍에서 5+2+1 이상 띄움", all(math.hypot(x, y) >= 8 - 1e-6 for x, y, _ in roof), [round(math.hypot(x, y), 2) for x, y, _ in roof])
ok("max_pins 지킴", len(MB.place_pins(part, 24.0, 4.0, max_pins=3)) <= 3)

# 2. 금형 베이스
r = MB.build(part, parting_z=0.0, pin_d=4.0)
W, L = r["size"]
ok("판 크기가 표준값", W in MB.SIZES and L in MB.SIZES, (W, L))
ok("인서트 둘레 40 이상 남음", W >= 80 + 40 + 80 and L >= 60 + 40 + 80)
names = [n for n, *_ in r["stack"]]
for n in ("하고정판", "스페이서 블록 좌", "스페이서 블록 우", "밀판", "밀판 고정판", "받침판", "B판(코어)", "코어 인서트", "캐비티 인서트", "A판(캐비티)", "상고정판"):
    ok(f"판 있음: {n}", n in names and r["parts"][n].isValid())
# 판끼리 겹치지 않음(인서트 · 핀 · 스프루 빼고)
plates = [n for n in names if n not in ("로케이트 링", "스프루 부시")]
over = []
for a, b in itertools.combinations(plates, 2):
    v = r["parts"][a].intersect(r["parts"][b]).Volume()
    if v > 1e-3:
        over.append((a, b, round(v, 2)))
ok("판 · 인서트끼리 겹침 없음", not over, over)
# 쌓기 순서
z = {n: (z0, z1) for n, z0, z1, *_ in r["stack"]}
ok("쌓기: 하고정판 < 받침판 < B판 < 파팅 < A판 < 상고정판",
   z["하고정판"][1] <= z["받침판"][0] < z["B판(코어)"][0] < z["B판(코어)"][1] == r["parting_z"] == z["A판(캐비티)"][0] < z["상고정판"][0])
ok("밀판 고정판 위 + 밀어내기 거리 ≤ 받침판 아래(밀 자리 있음)", z["밀판 고정판"][1] + r["stroke"] <= z["받침판"][0] + 1e-6,
   (z["밀판 고정판"][1], r["stroke"], z["받침판"][0]))
# 코어 + 캐비티 + 부품 = 블록
blk = (80 + 40) * (60 + 40) * (25 + 40)
vc = r["parts"]["코어 인서트"].Volume() + r["parts"]["캐비티 인서트"].Volume()
npin = len(r["pins"])
pin_in_core = sum(math.pi * 4 * (p["z"] - (r["parting_z"] - 20)) for p in r["pins"])   # 코어 인서트 안 핀 구멍
ok("코어 + 캐비티 + 부품 + 핀 구멍 = 블록", abs(vc + V + pin_in_core - blk) < 1.0, (round(vc + V + pin_in_core), blk))
# 밀핀
pins = [k for k in r["parts"] if k.startswith("밀핀")]
ok("밀핀 부품 · 개수", pins and npin >= 4 and pins[0] == f"밀핀 {npin}개", pins)
ok("밀핀 끝이 미는 면에 닿고 부품 안으로 안 들어감", r["parts"][pins[0]].intersect(part).Volume() < 1e-3)
ok("밀핀이 코어 인서트와 안 겹침(구멍 뚫림)", r["parts"][pins[0]].intersect(r["parts"]["코어 인서트"]).Volume() < 1e-3)
ok("밀핀 머리는 밀판 고정판 안", all(abs(p["z"] - p["len"] - (z["밀판 고정판"][0] + 3)) < 1e-6 for p in r["pins"]))
ok("가이드 · 리턴 핀 4개씩", len(r["parts"]["가이드 핀"].Solids()) == 4 and len(r["parts"]["리턴 핀"].Solids()) == 4)
ok("리턴 핀이 인서트와 안 겹침", r["parts"]["리턴 핀"].intersect(r["parts"]["코어 인서트"]).Volume() < 1e-3)
ok("가이드 핀이 스페이서 · 밀판과 안 겹침", all(r["parts"]["가이드 핀"].intersect(r["parts"][n]).Volume() < 1e-3 for n in ("밀판", "밀판 고정판")))
ok("경고 없음", not r["warn"], r["warn"])

# 2b. 얇은 벽(3) 끝에는 Ø4 핀이 못 들어감 → 그 면엔 안 놓음
thin = (cq.Workplane().box(80, 60, 25, centered=(True, True, False)).cut(cq.Workplane().box(74, 54, 22, centered=(True, True, False)))).val()
ok("얇은 벽 끝(3mm)엔 Ø4 핀을 안 놓음", MB.place_pins(thin, 0.5, 4.0, clear=1.0) == [])
ok("Ø2 · 여유 0.4 면 벽 끝에도 놓임", len(MB.place_pins(thin, 0.5, 2.0, clear=0.4)) >= 4)

# 3. 보고서
md = MB.report_md(r, "쟁반")
ok("보고서: 판 표 · 밀핀 표", "## 판 쌓기" in md and md.count("| 하고정판 |") == 1 and f"밀핀 {npin}개" in md)

# 4. 평평한 아랫면이 없는 부품(공) → 경고
r2 = MB.build(cq.Workplane().sphere(20).val(), pin_d=3.0)
ok("공: 밀핀 없음 · 경고", not r2["pins"] and any("슬리브" in w for w in r2["warn"]), r2["warn"])

# 5. 큰 부품 → 큰 판 · 두꺼운 판
r3 = MB.build(cq.Workplane().box(260, 200, 40, centered=(True, True, False)).val(), parting_z=0.0)
ok("큰 부품: 판 400 이상 · 고정판 30", r3["size"][0] >= 400 and r3["plates"]["clamp"] == 30.0, r3["size"])

print(f"\nselftest_moldbase {sum(res)}/{len(res)} · {time.time() - t0:.1f}s")
sys.exit(0 if all(res) else 1)
