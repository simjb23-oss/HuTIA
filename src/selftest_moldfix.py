# 사출 기능 고침 시험(2026-12-11): 보스 · 리브 바닥 · 다시 비우기 · 필렛 줄임 빨강 · 엄격 모드
import sys
sys.path.insert(0, r"C:\hutia_run\hu-cad\src")
import hutia_model as M
from hutia_sketch import Sketch
ok = bad = 0


def chk(name, cond, extra=""):
    global ok, bad
    ok += bool(cond); bad += not cond
    print(("PASS " if cond else "FAIL ") + name + (f" · {extra}" if extra else ""))


def cup():
    A = M.new_part("컵")
    M.new_feature(A, "pad", profile="rect", w=100.0, h=100.0, depth=60.0)
    M.new_feature(A, "shell", t=2.5, open=">Z")
    return A


# 1) 보스가 안쪽 바닥(z=2.5) 위에 서고 바닥 아래로 안 삐져나옴
A = cup(); b = M.new_feature(A, "mboss", x=20.0, y=20.0, od=8.0, hole=3.0, h=12.0, draft=0.5, gussets=3.0)
sol, errs, _ = M.rebuild(A); bb = sol.val().BoundingBox()
chk("보스 오류 없음", not errs, errs)
chk("바닥 아래로 안 나옴", bb.zmin > -1e-6, bb.zmin)
top = max(v.Z for v in sol.val().Vertices() if abs(v.X - 20) < 5 and abs(v.Y - 20) < 5)
chk("보스 꼭대기 = 2.5+12", abs(top - 14.5) < 0.05, top)
# 2) 리브도 같은 바닥
A = cup(); M.new_feature(A, "mrib", x0=-40.0, y0=0.0, x1=40.0, y1=0.0, t=1.5, h=8.0, draft=1.0, root_r=0.5)
sol, errs, _ = M.rebuild(A); bb = sol.val().BoundingBox()
chk("리브 바닥 아래로 안 나옴", not errs and bb.zmin > -1e-6, (errs, bb.zmin))
# 3) 필렛을 줄이면 경고가 ⛔ 로 시작, 엄격 모드면 실패
A = cup(); f = M.new_feature(A, "mboss", x=0.0, y=0.0, od=8.0, hole=3.0, h=0.5, gussets=3.0, root_r=2.0)
sol, errs, _ = M.rebuild(A); w = A.get("_warn", {}).get(f["id"], "")
chk("낮은 보스 R2 뿌리는 줄어 ⛔ 경고", not errs and w.startswith("⛔"), w[:80])
f["params"]["strict"] = 1.0
sol, errs, _ = M.rebuild(A)
chk("엄격 모드면 작업 실패", f["id"] in errs and "엄격" in errs[f["id"]], errs.get(f["id"], "")[:80])
chk("엄격 실패 뒤에도 몸통은 남음", sol is not None and M.volume_of(sol.val()) > 1000)
A = cup(); f = M.new_feature(A, "mboss", x=20.0, y=20.0, od=8.0, hole=3.0, h=12.0, root_r=0.4, strict=1.0)
sol, errs, _ = M.rebuild(A)
chk("엄격 + 맞는 R 은 그대로 통과", not errs and not A.get("_warn", {}).get(f["id"]), errs)
# 4) 이미 비운 몸통에 두께 다른 쉘 = 한 번에 비운 것과 같음
def lid(first):
    C = M.new_part("뚜껑")
    M.new_feature(C, "pad", profile="circle", d=130.0, depth=25.0)
    if first:
        M.new_feature(C, "shell", t=2.5, open="<Z")
    dt = M.new_feature(C, "datum", base="XY", offset=25.0, angle=15.0)
    s = Sketch(); c = s.circle(20, 0, 20); s.fix(s.circles[c][0])
    sk = M.new_feature(C, "sketch", plane=dt["id"], sk=s.to_dict())
    M.new_feature(C, "pad", sketch=sk["id"], depth=60.0)
    v = M.new_feature(C, "vshell", t=2.5, open="<Z", thick=[[">Z", 3.0]])
    sol, errs, _ = M.rebuild(C)
    return C, v, sol, errs
C1, v1, s1, e1 = lid(True); C2, v2, s2, e2 = lid(False)
chk("다시 비우기 성공", not e1, e1)
chk("한 번 비운 것과 부피 같음", abs(M.volume_of(s1.val()) - M.volume_of(s2.val())) < 1.0,
    (M.volume_of(s1.val()), M.volume_of(s2.val())))
chk("합쳐 비웠다는 노랑 경고", "합쳐" in C1["_warn"].get(v1["id"], "") and not C1["_warn"][v1["id"]].startswith("⛔"))
# 5) 쉘 하나뿐이면 예전 그대로(경고 없음)
chk("쉘 하나면 경고 없음", not C2["_warn"].get(v2["id"]))
print(f"통과 {ok} / {ok + bad}")
