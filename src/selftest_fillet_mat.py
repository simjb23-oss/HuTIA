# 필렛 실패 모서리 알림 · 재질 기본값 · 밀도 한 곳(곽두팔 2026-12-10 msg_e189b432) — 김호철
import os, sys, time
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
import hutia_molding as MO
import hutia_model as M
import hutia_fem as F
import hutia_plm as P
import hutia_drawing as D
import hutia_drawing_auto as DA
ok_n = bad_n = 0
def ok(name, cond, extra=""):
    global ok_n, bad_n
    print(("OK  " if cond else "FAIL") + f" {name} {extra}"); ok_n += bool(cond); bad_n += (not cond)

# 1) 필렛: 얇은 벽(1mm) 위 모서리는 R2 가 안 들어감 → 그 모서리만 줄이거나 건너뛰고, 어디인지 알려 준다
base = cq.Workplane().box(40, 40, 10).translate((0, 0, 5))
wall = cq.Workplane().box(1.0, 30, 6).translate((0, 0, 13))
s = base.union(wall)
edges = s.edges(">Z").vals() + s.edges("|Y").vals()
rep, det = [], []
t = time.time(); out = MO.safe_fillet(s, edges, 2.0, rep, detail=det); dt = time.time() - t
ok("필렛 결과가 유효한 입체", out.val().isValid() and out.val().Volume() > 0, f"{dt:.1f}s")
bad = [d for d in det if d["status"] != "그대로"]
ok("문제 모서리를 짚음", len(bad) >= 1, str([(d['status'], d['c'], d.get('r')) for d in bad][:4]))
ok("짚은 모서리가 얇은 벽 위(|x|<=0.6, z=16)", all(abs(d["c"][0]) <= 0.6 + 1e-6 and d["c"][2] > 12 for d in bad))
ok("나머지 모서리는 R2 그대로", any(d["status"] == "그대로" and d["r"] == 2.0 for d in det))
ok("글 보고에 위치 · 까닭", any("#" in r and ("줄여" in r or "건너뜀" in r) for r in rep), rep[-1][:120] if rep else "")
