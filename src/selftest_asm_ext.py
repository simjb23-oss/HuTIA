# 휴티아 조립 넓히기 시험 · 김호철 2026-12-10 — hutia_asm_ext
#   1 틈 점검: 겹침 부피 100 mm³ · 핀-구멍 틈 0.2 · 핀-덮개 맞닿음
#   2 분해 순서: 막힌 구멍에 꽂힌 핀은 덮개를 뺀 뒤 +Z 로, 고정 부품은 남김
#   3 분해도: 벌린 자리에서 겹침 0 · 먼저 빠진 부품이 더 멀리 · 분해 선 수
#   4 곧은 행정: 벽까지 25 mm(±0.01)
#   5 회전 한계: 기둥에 닿는 각도 80.41°(±0.1)
import math, os, sys, time
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
import hutia_model as M
import hutia_assembly as A
import hutia_asm_ext as X

ok = 0; bad = 0


def check(name, cond, info=""):
    global ok, bad
    print(("OK   " if cond else "FAIL ") + name + (f"  ({info})" if info else ""), flush=True)
    ok += bool(cond); bad += (not cond)


def doc_of(items):
    d = M.new_doc(); d["parts"] = []; built = []
    for name, s, (x, y, z) in items:
        p = M.new_part(name); p["placement"].update(x=x, y=y, z=z); d["parts"].append(p); built.append((s, {}, {}))
    return d, built


t0 = time.time()
# 판(가운데 막힌 구멍 Ø10.4 깊이 8) · 핀 Ø10 · 덮개
plate = cq.Workplane("XY").box(100, 100, 10).faces(">Z").workplane().hole(10.4, 8)
pin = cq.Workplane("XY").circle(5).extrude(23)
cap = cq.Workplane("XY").box(40, 40, 5)
block = cq.Workplane("XY").box(10, 10, 10)

# 1 · 틈 점검
d, b = doc_of([("판", plate, (0, 0, 0)), ("핀", pin, (0, 0, -3)), ("덮개", cap, (0, 0, 22.5)), ("블록", block, (54, 0, 0))])
A.add(d, "fix", None, "판")
rows = X.clearance(d, b, min_gap=0.5)
by = {frozenset((r["a"], r["b"])): r for r in rows}
r = by.get(frozenset(("판", "블록")))
check("겹침: 판-블록 100 mm³", r is not None and r["kind"] == "겹침" and abs(r["vol"] - 100) < 0.5, str(r))
r = by.get(frozenset(("판", "핀")))
check("핀 바닥은 구멍 바닥에 맞닿음(판-핀 맞닿음)", r is not None and r["kind"] == "맞닿음", str(r))
r = by.get(frozenset(("핀", "덮개")))
check("핀-덮개 맞닿음", r is not None and r["kind"] == "맞닿음" and r["vol"] == 0, str(r))
check("겹침이 맨 앞", rows and rows[0]["kind"] == "겹침", rows[0]["kind"] if rows else "")
check("떨어진 짝(덮개-블록)은 없음", frozenset(("덮개", "블록")) not in by)
# 핀 옆 틈만 따로: 바닥을 0.1 띄우면 맞닿음 대신 틈 0.1 (옆 틈 0.2 보다 좁음)
d2, b2 = doc_of([("판", plate, (0, 0, 0)), ("핀", pin, (0, 0, -2.9))])
r = X.clearance(d2, b2, min_gap=0.5)
check("틈 부족: 핀 바닥 0.1 mm", len(r) == 1 and r[0]["kind"] == "틈 부족" and abs(r[0]["gap"] - 0.1) < 1e-3, str(r))

# 2 · 분해 순서
d, b = doc_of([("판", plate, (0, 0, 0)), ("핀", pin, (0, 0, -3)), ("덮개", cap, (0, 0, 22.5))])
A.add(d, "fix", None, "판"); A.add(d, "coaxial", "판", "핀"); A.add(d, "stack", "핀", "덮개")
seq = X.disassembly(d, b)
names = [o["part"] for o in seq["order"]]
check("분해 순서: 덮개 → 핀", names == ["덮개", "핀"], str(seq["order"]))
pin_dir = seq["order"][1]["dir"] if len(seq["order"]) > 1 else None
check("핀은 +Z 로 빠짐(아래는 구멍 바닥에 막힘)", pin_dir is not None and abs(pin_dir[2] - 1) < 1e-6, str(pin_dir))
check("핀 거리 ≥ 꽂힌 깊이 8 + 남는 몸", seq["order"][1]["dist"] >= 8, str(seq["order"][1]["dist"]) if pin_dir else "")
check("고정 부품은 남고 못 빼는 것 없음", seq["fixed"] == ["판"] and not seq["stuck"], str(seq))
# 덮개를 핀에 꿰면(덮개에 구멍 · 핀이 뚫고 지나감) 덮개도 핀 축 방향으로만
capH = cq.Workplane("XY").box(40, 40, 5).faces(">Z").workplane().hole(10.4)
pinL = cq.Workplane("XY").circle(5).extrude(33)
d3, b3 = doc_of([("판", plate, (0, 0, 0)), ("핀", pinL, (0, 0, -3)), ("덮개", capH, (0, 0, 22.5))])
A.add(d3, "fix", None, "판")
s3 = X.disassembly(d3, b3)
o3 = {o["part"]: o for o in s3["order"]}
check("꿰인 덮개 · 덮개 구멍을 지나는 핀 모두 +Z 로(옆으로는 핀에 막힘)", set(o3) == {"핀", "덮개"} and all(abs(o["dir"][2] - 1) < 1e-6 for o in s3["order"]), str(s3["order"]))

# 3 · 분해도
offs = X.explode_seq(d, b, seq, gap=5)
ex = X.exploded_solids(d, b, offs)
worst = 0.0
for i in range(len(ex)):
    for j in range(i + 1, len(ex)):
        worst = max(worst, X._common(ex[i][1], ex[j][1]))
check("벌린 자리 겹침 0", worst <= X.TOL_V, f"{worst:.4f} mm³")
check("먼저 빠진 덮개가 핀보다 멀리", offs["덮개"][2] > offs["핀"][2] > 0, str(offs))
check("고정 판은 그대로", offs["판"] == (0.0, 0.0, 0.0))
tr = X.trails(d, b, offs)
check("분해 선 2개(움직인 부품만)", len(tr) == 2 and all(abs(t[2][2] - t[1][2]) > 1 for t in tr), str([(t[0], round(t[2][2] - t[1][2], 2)) for t in tr]))

# 4 · 곧은 행정
slider = cq.Workplane("XY").box(10, 10, 10)
wall = cq.Workplane("XY").box(10, 40, 20)
d, b = doc_of([("판", plate, (0, 0, 0)), ("슬라이더", slider, (0, 0, 10)), ("벽", wall, (35, 0, 15))])
r = X.stroke(d, b, "슬라이더", (1, 0, 0), 60, step=2.0)
check("행정: 벽까지 25 mm", r["hit"] == "벽" and abs(r["free"] - 25) <= 0.011, str(r))
r = X.stroke(d, b, "슬라이더", (0, 1, 0), 30, step=2.0)
check("행정: 옆으로는 끝까지 자유(판 위에 맞닿아도)", r["hit"] is None and r["free"] == 30, str(r))
r = X.stroke(d, b, "슬라이더", (1, 0, 0), 60, step=2.0, ignore=("벽",))
check("행정: 무시한 부품은 건너뜀", r["hit"] is None, str(r))

# 5 · 회전 한계
lever = cq.Workplane("XY").box(40, 4, 4).translate((20, 0, 0))
post = cq.Workplane("XY").circle(3).extrude(10).translate((0, 0, -5))
d, b = doc_of([("레버", lever, (0, 0, 0)), ("기둥", post, (0, 30, 0))])
want = 90 - math.degrees(math.asin(5 / 30))
r = X.swing(d, b, "레버", (0, 0, 0), (0, 0, 1), 180, step=3.0)
check("회전: 기둥에 닿는 각도", r["hit"] == "기둥" and abs(r["free_deg"] - want) <= 0.1, f"{r} 정답 {want:.3f}")
r = X.swing(d, b, "레버", (0, 0, 0), (0, 0, 1), -90, step=3.0)
check("회전: 반대로 90° 는 자유", r["hit"] is None and r["free_deg"] == -90, str(r))

dt = time.time() - t0
check("2분 안", dt < 120, f"{dt:.1f}초")
print(f"결과: {ok}개 통과 · {bad}개 실패")
sys.exit(1 if bad else 0)
