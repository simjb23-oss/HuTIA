# 휴티아 자동 격자 시험 · 김호철 2026-12-10 (H410 65개 격자 하면서 넣은 것)
#   1 작은 모양 고르기: h/2 아래 구멍 · 필렛 면만 고르고 큰 면은 남김
#   2 지우기: 부피 변화 3% 안 · 면 번호 대응표로 원래 면 번호를 찾음
#   3 시간 제한 격자: 넘으면 「격자 시간 넘음」으로 끊김(자식 프로세스까지)
#   4 hutia_fem.run 자동 길: 사면체가 시간 안에 안 되면 복셀로 실제로 풀고 경고를 남김
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
import hutia_fem as F
import hutia_fem_tet as T

ok = 0; bad = 0


def check(name, cond, info=""):
    global ok, bad
    print(("OK   " if cond else "FAIL ") + name + (f"  ({info})" if info else ""))
    ok += bool(cond); bad += (not cond)


# 판 60×40×8 + 작은 구멍 Ø1.2 네 개 + 모서리 필렛 R0.5 — h=4 면 구멍 · 필렛이 작은 모양
blk = (cq.Workplane("XY").box(60, 40, 8).edges("|Z").fillet(0.5)
       .faces(">Z").workplane().rarray(20, 15, 2, 2).hole(1.2))
h = 4.0
ks = T.small_faces(blk, h)
faces = blk.val().Faces()
big = max(range(len(faces)), key=lambda k: faces[k].Area())
check("작은 모양 고르기 · 구멍 4 + 필렛 4 면", len(ks) == 8 and big not in ks, f"{len(ks)}개")

r, info, n2o = T.defeature(blk, h)
V0, V1 = blk.val().Volume(), r.val().Volume()
check("지우기 · 8면 지움 · 부피 변화 3% 안", info.get("removed") == 8 and abs(V1 - V0) / V0 < 0.03, str(info))
check("지우기 · 지운 모양 면 수 줄어듦", len(r.val().Faces()) < len(faces) and n2o is not None, f"{len(faces)}→{len(r.val().Faces())}")

t = time.time(); m, log = T.auto_mesh(blk, h=h, time_limit=120)
check("시간 제한 자동 격자 · 지운 모양으로 · 면 번호는 원래 번호", log.get("defeat", {}).get("removed") == 8 and m.tri_face.max() < len(faces),
      f"요소 {len(m.conn)} · {log.get('defeat')} · {time.time() - t:.1f}s")
T._check_faces(blk, m)
check("시간 제한 자동 격자 · 면 대응 확인 통과", True)

t = time.time()
try:
    T.mesh_timed(cq.Workplane("XY").sphere(30), 0.25, 2.0)
    check("시간 제한 · 2초 넘으면 끊김", False, "끝까지 돌았음")
except RuntimeError as e:
    check("시간 제한 · 2초 넘으면 끊김", "시간 넘음" in str(e) and time.time() - t < 15, f"{e} · {time.time() - t:.1f}s")

# 자동 길: 시간 상한을 아주 짧게 → 사면체 포기 · 복셀로 풀림
keep = T.AUTO_TIME_LIMIT; T.AUTO_TIME_LIMIT = 0.5
try:
    bot = min(faces, key=lambda f: f.Center().z); top = max(faces, key=lambda f: f.Center().z)
    res = F.run(blk, "PP", [bot], [{"face": top, "force": 10.0, "dir": (0, 0, -1)}])
    check("자동 길 · 사면체 시간 넘으면 복셀로 풀림", res.get("fallback") == "voxel" and res.get("max_disp", 0) > 0,
          f"{res.get('fallback')} · {res.get('warnings', [''])[0][:60]}")
finally:
    T.AUTO_TIME_LIMIT = keep

print(f"\n{ok} 통과 · {bad} 실패")
sys.exit(1 if bad else 0)
