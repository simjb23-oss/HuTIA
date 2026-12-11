# hutia_partdesign 자체 시험(주철민 2026-12-10): 기능마다 부피로 판정
import sys, math, time
import cadquery as cq
import hutia_model as M, hutia_partdesign as P
ok = 0; bad = []
def check(name, cond, info=""):
    global ok
    if cond: ok += 1; print("통과", name, info, flush=True)
    else: bad.append(name); print("실패", name, info, flush=True)
def block():
    d = M.new_doc(); pt = d["parts"][0]
    M.new_feature(pt, "pad", profile="rect", w=40.0, h=20.0, z=0.0, depth=10.0)
    return d, pt
def vol(pt):
    s, e, _ = P.build(pt); return (s.val().Volume() if s is not None else 0.0), e
B = 40 * 20 * 10
# 1 포켓 깊이
d, pt = block(); P.insert_feature(pt, "pocket", profile="rect", w=10.0, h=6.0, z=7.0, depth=3.0)
v, e = vol(pt); check("포켓(깊이 3)", not e and abs(v - (B - 180)) < 1e-3, f"{v:.1f}")
# 2 포켓 끝까지(구멍 + 위치)
d, pt = block(); P.insert_feature(pt, "pocket", profile="circle", d=6.0, x=10.0, y=0.0, z=0.0, depth=1.0, through=1.0)
v, e = vol(pt); check("포켓(끝까지)", not e and abs(v - (B - math.pi * 9 * 10)) < 0.5, f"{v:.1f}")
# 3 포켓 poly
d, pt = block(); P.insert_feature(pt, "pocket", profile="poly", pts=[[0, 0], [8, 0], [0, 6]], z=8.0, depth=2.0)
v, e = vol(pt); check("포켓(다각형)", not e and abs(v - (B - 48)) < 1e-3, f"{v:.1f}")
# 4 그루브: 원기둥 R10 H20 에 폭 2 · 깊이 1 둥근 홈
d = M.new_doc(); pt = d["parts"][0]; M.new_feature(pt, "revolve", pts=[[0, 0], [10, 0], [10, 20], [0, 20]], angle=360.0)
P.insert_feature(pt, "groove", pts=[[9, 9], [11, 9], [11, 11], [9, 11]], angle=360.0)
v, e = vol(pt); ref = math.pi * 100 * 20 - math.pi * (100 - 81) * 2
check("그루브", not e and abs(v - ref) < 0.5, f"{v:.1f} / {ref:.1f}")
# 5 두께 주기 +
d, pt = block(); P.insert_feature(pt, "thickness", t=1.5, sel=">Z")
v, e = vol(pt); check("두께 주기(+1.5 윗면)", not e and abs(v - (B + 800 * 1.5)) < 1e-3, f"{v:.1f}")
# 6 두께 주기 - (면 고르기를 face_ref 로)
d, pt = block(); s, _, _ = P.build(pt)
idx = [i for i, f in enumerate(s.val().Faces()) if f.normalAt(f.Center()).x > 0.99][0]
P.insert_feature(pt, "thickness", t=-2.0, faces=[M.face_ref(s, idx)])
v, e = vol(pt); check("두께 주기(-2 옆면, 면 기억)", not e and abs(v - (B - 200 * 2)) < 1e-3, f"{v:.1f}")
# 7 면 지우기: 구멍 면을 지우면 구멍이 메워진다
d, pt = block(); M.new_feature(pt, "hole", d=6.0, x=0.0, y=0.0); P.insert_feature(pt, "remove_face", sel="%CYLINDER")
v, e = vol(pt); check("면 지우기(구멍 메움)", not e and abs(v - B) < 0.5, f"{v:.1f}")
# 8 면 지우기: 필렛 면 지우기
d, pt = block(); M.new_feature(pt, "fillet", r=3.0, sel="|Z"); P.insert_feature(pt, "remove_face", sel="%CYLINDER")
v, e = vol(pt); check("면 지우기(필렛 없앰)", not e and abs(v - B) < 0.5, f"{v:.1f}")
# 9 변수 필렛: 길이 40 모서리 r 1→3, 부피 감소는 고정 r1 · r3 사이
d, pt = block(); P.insert_feature(pt, "vfillet", sel=">Z and >Y", r1=1.0, r2=3.0)
v, e = vol(pt); lo = B - (1 - math.pi / 4) * 9 * 40; hi = B - (1 - math.pi / 4) * 1 * 40
check("변수 필렛(1→3)", not e and lo < v < hi, f"{v:.1f} ({lo:.1f}~{hi:.1f})")
# 10 나사산 구멍(표시만): M3 드릴 2.459 깊이 8 + 118° 끝
d, pt = block(); f = P.insert_feature(pt, "thread_hole", size="M3", x=5.0, y=0.0, depth=8.0)
s, e, _ = P.build(pt); v = s.val().Volume(); r = 2.4588 / 2; ref = B - math.pi * r * r * 8 - math.pi * r * r * (r / math.tan(math.radians(59))) / 3
th = pt["_ctx"]["threads"][f["id"]]
check("나사산 구멍(M3 표시)", not e and abs(v - ref) < 0.05 and th["pitch"] == 0.5, f"{v:.2f} / {ref:.2f} {th}")
# 11 나사산 구멍(모델 나사산): 드릴보다 더 파이고 M3 민구멍보다는 덜
d, pt = block(); P.insert_feature(pt, "thread_hole", size="M3", x=5.0, y=0.0, depth=8.0, thread_depth=6.0, modeled=1.0)
v2, e = vol(pt); plain = B - math.pi * 1.5 ** 2 * 8
check("나사산 구멍(M3 모델)", not e and plain < v2 < v - 1.0, f"{v2:.2f} (민구멍 {plain:.2f} · 표시 {v:.2f})")
# 12 순서 바꾸기 + 막기
d, pt = block(); sk = M.new_feature(pt, "pocket", profile="rect", w=4.0, h=4.0, z=6.0, depth=4.0)
lp = M.new_feature(pt, "lpattern", feature=sk["id"], n=3.0, dx=10.0)
try:
    P.move_feature(pt, lp["id"], 0); check("순서 막기(쓰는 작업 앞으로)", False)
except RuntimeError as ex:
    check("순서 막기(쓰는 작업 앞으로)", True, str(ex)[:40])
h = M.new_feature(pt, "hole", d=2.0, x=-15.0, y=5.0); v_a, _ = vol(pt)
P.move_feature(pt, h["id"], 1); v_b, e = vol(pt)
check("순서 바꾸기(구멍을 앞으로)", not e and [f["type"] for f in pt["features"]] == ["pad", "hole", "pocket", "lpattern"] and abs(v_a - v_b) < 1e-6, f"{v_b:.1f}")
# 13 되돌려 보기
P.rollback_to(pt, pt["features"][1]["id"]); v_r, _ = vol(pt)
check("되돌려 보기(2단계까지)", abs(v_r - (B - math.pi * 10)) < 0.1, f"{v_r:.1f}\n" + P.tree(pt))
# 14 되돌린 자리에 넣기 → 풀고 다시
ins = P.insert_feature(pt, "pocket", profile="rect", w=2.0, h=2.0, x=15.0, y=-5.0, z=9.0, depth=1.0)
P.rollback_clear(pt); v_i, e = vol(pt)
check("되돌린 자리에 넣기", not e and pt["features"][2]["id"] == ins["id"] and abs(v_i - (v_b - 4)) < 1e-3, f"{v_i:.1f}")
# 15 앞 단계 고친 뒤 다시 계산: 바닥 판 두께 10→12, 포켓 · 패턴은 그대로(z 를 식으로)
d, pt = block(); d["params"] = [{"name": "T", "expr": "10"}]; pt["features"][0]["params"]["depth"] = "=T"
pk = M.new_feature(pt, "pocket", profile="rect", w=4.0, h=4.0, z="=T-2", depth=2.0); M.new_feature(pt, "lpattern", feature=pk["id"], n=3.0, dx=8.0)
env = M.eval_params(d)[0]; s0, _, v0, _ = P.edit_feature(pt, pt["features"][0]["id"], env=env)
d["params"][0]["expr"] = "12"; env = M.eval_params(d)[0]
s1, e, _, _ = P.edit_feature(pt, pt["features"][0]["id"], env=env)
v1 = s1.val().Volume()
check("앞 단계 고쳐 다시 계산(T 10→12)", not e and abs(v0 - (B - 96)) < 1e-3 and abs(v1 - (40 * 20 * 12 - 96)) < 1e-3, f"{v0:.1f} → {v1:.1f}")
# 16 저장 · 열기 뒤에도 새 작업이 그대로
M.save(d, "_pd_test.hutia"); d2 = M.load("_pd_test.hutia"); import os; os.remove("_pd_test.hutia")
s2, e, _ = P.build(d2["parts"][0], M.eval_params(d2)[0])
check("저장 · 열기", not e and abs(s2.val().Volume() - v1) < 1e-6)
print(f"자체 시험 {ok}/{ok + len(bad)} 통과", "실패: " + ", ".join(bad) if bad else "")
