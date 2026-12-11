# 스케치 축선 → 회전(Shaft) · 그루브 자체 시험 (김춘배 2026-12-11, 곽두팔 msg_0e084d31) — 부피로 판정(파푸스 정리)
import sys, os, math, json, time
sys.stdout.reconfigure(encoding="utf-8"); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
import hutia_model as M, hutia_partdesign as P
import hutia_sketch_axis as A
from hutia_sketch import Sketch
t0 = time.time(); ok = []
def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)

def rect(sk, x0, y0, x1, y1):
    ls = [sk.line(x0, y0, x1, y0), sk.line(x1, y0, x1, y1), sk.line(x1, y1, x0, y1), sk.line(x0, y1, x0, y0)]
    for a, b in zip(ls, ls[1:] + ls[:1]):
        sk.add("coincident", sk.lines[a][1], sk.lines[b][0])
    return ls

def part_with(sk, plane="XY", feat="revolve", **kw):
    d = M.new_doc(); pt = d["parts"][0]
    s = M.new_feature(pt, "sketch", plane=plane, sk=A.to_dict(sk))
    if feat:
        M.new_feature(pt, feat, sketch=s["id"], **kw)
    return d, pt, s

def vol(pt):
    s, e, _ = P.build(pt)
    return (s.val().Volume() if s is not None else 0.0), e

PI = math.pi
# 1 세로 축선(x=0) · 축에서 떨어진 사각(5..15 × 0..20) → 속 빈 원통
sk = Sketch(); rect(sk, 5, 0, 15, 20); ax = A.add_axis(sk, 0, -5, 0, 25)
d, pt, _ = part_with(sk, angle=360.0)
v, e = vol(pt); ref = PI * (15 ** 2 - 5 ** 2) * 20
check("세로 축선 → 속 빈 원통", not e and abs(v - ref) < 0.5, f"{v:.2f} / {ref:.2f} {e}")
# 2 축선을 스케치 가운데가 아닌 x=30 에 → 예전 V 축(원점)과 다른 결과여야 한다
sk = Sketch(); rect(sk, 10, 0, 20, 20); A.add_axis(sk, 30, 0, 30, 10)
d, pt, _ = part_with(sk, angle=360.0)
v, e = vol(pt); ref = PI * (20 ** 2 - 10 ** 2) * 20
check("축선 x=30 (원점 밖) → 반지름 10~20", not e and abs(v - ref) < 0.5, f"{v:.2f} / {ref:.2f}")
# 3 가로 축선(y=-5) → 가로축 회전
sk = Sketch(); rect(sk, 0, 0, 20, 10); A.add_axis(sk, -10, -5, 40, -5)
d, pt, _ = part_with(sk, angle=360.0)
v, e = vol(pt); ref = PI * (15 ** 2 - 5 ** 2) * 20
check("가로 축선 y=-5", not e and abs(v - ref) < 0.5, f"{v:.2f} / {ref:.2f}")
# 4 기운 축선(원점 → (1,2)) · 파푸스: 넓이 × 2π × 무게중심 거리
sk = Sketch(); rect(sk, 15, 0, 25, 4); A.add_axis(sk, 0, 0, 1, 2)
d, pt, _ = part_with(sk, angle=360.0)
v, e = vol(pt); dist = abs(20 * 2 - 2 * 1) / math.sqrt(5); ref = 40 * 2 * PI * dist
check("기운 축선 (파푸스)", not e and abs(v - ref) < 0.5, f"{v:.2f} / {ref:.2f}")
# 5 윤곽 한 변이 축선 위(카티아 흔한 반쪽 단면) → 꽉 찬 원기둥
sk = Sketch(); rect(sk, 0, 0, 10, 20); A.add_axis(sk, 0, -2, 0, 22)
d, pt, _ = part_with(sk, angle=360.0)
v, e = vol(pt); ref = PI * 100 * 20
check("윤곽 변이 축선과 겹침 → 원기둥", not e and abs(v - ref) < 0.5, f"{v:.2f} / {ref:.2f}")
# 6 반 바퀴(180°)
sk = Sketch(); rect(sk, 5, 0, 15, 20); A.add_axis(sk, 0, 0, 0, 1)
d, pt, _ = part_with(sk, angle=180.0)
v, e = vol(pt); ref = PI * (15 ** 2 - 5 ** 2) * 20 / 2
check("축선 180°", not e and abs(v - ref) < 0.5, f"{v:.2f} / {ref:.2f}")
# 7 윤곽이 축선을 가로지름 → 그 작업만 오류
sk = Sketch(); rect(sk, -5, 0, 10, 20); A.add_axis(sk, 0, 0, 0, 1)
d, pt, _ = part_with(sk, angle=360.0)
v, e = vol(pt)
check("축선을 가로지르는 윤곽 → 오류", bool(e) and "가로지릅니다" in " ".join(e.values()), f"{e}")
# 8 axis="H" 를 일부러 고르면 예전대로 스케치 가로(원점 X축)
sk = Sketch(); rect(sk, 5, 0, 15, 20); A.add_axis(sk, 0, 0, 0, 1)
d, pt, _ = part_with(sk, angle=360.0, axis="H")
v, e = vol(pt); ref = PI * 20 ** 2 * 10
check("axis=H 는 예전 가로축 그대로", not e and abs(v - ref) < 0.5, f"{v:.2f} / {ref:.2f}")
# 9 축선 두 개 · axis="axis:1" 로 둘째 축선
sk = Sketch(); rect(sk, 5, 0, 15, 20); A.add_axis(sk, 0, 0, 0, 1); A.add_axis(sk, 0, -5, 1, -5)
d, pt, _ = part_with(sk, angle=360.0, axis="axis:1")
v, e = vol(pt); ref = PI * (25 ** 2 - 5 ** 2) * 10
check("둘째 축선 고르기(axis:1)", not e and abs(v - ref) < 0.5, f"{v:.2f} / {ref:.2f}")
# 10 축선 없는 스케치는 예전 V 축 그대로(회귀)
sk = Sketch(); rect(sk, 5, 0, 15, 20)
d, pt, _ = part_with(sk, angle=360.0)
v, e = vol(pt); ref = PI * (15 ** 2 - 5 ** 2) * 20
check("축선 없음 → 예전 V 축(원점)", not e and abs(v - ref) < 0.5, f"{v:.2f} / {ref:.2f}")
# 11 돌출(패드)은 축선을 윤곽에 넣지 않는다
sk = Sketch(); rect(sk, 0, 0, 10, 10); A.add_axis(sk, 0, 0, 0, 30)
d, pt, _ = part_with(sk, feat="pad", depth=5.0)
v, e = vol(pt)
check("패드는 축선을 무시", not e and abs(v - 500) < 1e-3, f"{v:.3f}")
# 12 다른 평면(XZ) 스케치 · 축선 → 3D 축이 평면을 따라감
sk = Sketch(); rect(sk, 5, 0, 15, 20); A.add_axis(sk, 0, 0, 0, 1)
d, pt, _ = part_with(sk, plane="XZ", angle=360.0)
s, e, _ = P.build(pt); bb = s.val().BoundingBox() if s is not None else None
check("XZ 평면 축선 → 부피 · 축 방향", not e and abs(s.val().Volume() - PI * 200 * 20) < 0.5 and abs(bb.xlen - 30) < 1e-3 and abs(bb.zlen - 20) < 1e-3 and abs(bb.ylen - 30) < 1e-3,
      f"{bb.xlen:.2f}×{bb.ylen:.2f}×{bb.zlen:.2f}" if bb else str(e))
# 13 그루브(빼기 회전)도 축선을 잡는다: 원기둥 R10 H20 에 축선 x=0 · 사각 8..10 × 9..11
d = M.new_doc(); pt = d["parts"][0]; M.new_feature(pt, "revolve", pts=[[0, 0], [10, 0], [10, 20], [0, 20]], angle=360.0)
sk = Sketch(); rect(sk, 8, 9, 12, 11); A.add_axis(sk, 0, 0, 0, 1)
g = M.new_feature(pt, "sketch", plane="XZ", sk=A.to_dict(sk))
P.insert_feature(pt, "groove", sketch=g["id"], angle=360.0)
v, e = vol(pt); ref = PI * 100 * 20 - PI * (100 - 64) * 2
check("그루브도 축선 사용", not e and abs(v - ref) < 0.5, f"{v:.2f} / {ref:.2f} {e}")
# 14 구속이 축선에도 걸린다: 축선 수직 + 사각 왼쪽 변과 거리 — 기울게 그린 축선이 풀리면 바로 섬
sk = Sketch(); ls = rect(sk, 5, 0, 15, 20); ax = A.add_axis(sk, 0.4, 0, -0.3, 20)
sk.add("vertical", ax); sk.fix(sk.lines[ax][0]); sk.pts[sk.lines[ax][0]] = [0.0, 0.0]
d, pt, _ = part_with(sk, angle=360.0)
v, e = vol(pt); ref = PI * (15 ** 2 - 5 ** 2) * 20
check("축선에 수직 구속 → 풀린 뒤 회전", not e and abs(v - ref) < 0.5, f"{v:.2f} / {ref:.2f} {e}")
# 15 저장 · 읽기: JSON 왕복 뒤에도 축선 유지 · 옛 Sketch.from_dict 는 axes 칸을 무시(깨지지 않음)
sk = Sketch(); rect(sk, 5, 0, 15, 20); A.add_axis(sk, 0, 0, 0, 1)
js = json.loads(json.dumps(A.to_dict(sk)))
sk2 = A.from_dict(js); old = Sketch.from_dict(js)
check("저장 · 읽기 축선 유지", A.axes_of(sk2) == [4] and len(old.lines) == 5, f"{A.axes_of(sk2)}")
# 16 feature_add_axis · set_axis 되돌리기
d = M.new_doc(); pt = d["parts"][0]; s = M.new_feature(pt, "sketch", plane="XY", sk=A.to_dict((lambda k: (rect(k, 5, 0, 15, 20), k)[1])(Sketch())))
i = A.feature_add_axis(s, -5, 0, -5, 1); M.new_feature(pt, "revolve", sketch=s["id"], angle=360.0)
v1, e1 = vol(pt)
k = A.from_dict(s["params"]["sk"]); A.set_axis(k, i, False); s["params"]["sk"] = A.to_dict(k)
v2, e2 = vol(pt)
check("feature_add_axis(x=-5) → 회전 / 축선 끄면 예전 V", not e1 and abs(v1 - PI * (20 ** 2 - 10 ** 2) * 20) < 0.5 and not e2 and abs(v2 - PI * 200 * 20) < 0.5 and A.axes_of(k) == [], f"{v1:.1f} {v2:.1f}")
try:
    A.add_axis(Sketch(), 1, 1, 1, 1); bad = False
except ValueError:
    bad = True
check("같은 두 점 축선 → 거절", bad)

print(f"\n{sum(ok)}/{len(ok)} 통과 · {time.time() - t0:.1f}s")
sys.exit(0 if all(ok) else 1)
