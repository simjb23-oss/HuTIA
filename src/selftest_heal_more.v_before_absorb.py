"""곡면 힐링(틈 · 작은 면) 자체 시험(김춘배 2026-12-11) — 순수 계산."""
import sys
import cadquery as cq
from OCP.BRepAlgoAPI import BRepAlgoAPI_Splitter
from OCP.TopTools import TopTools_ListOfShape
import hutia_heal_more as HM

bad = []
def ok(name, cond, info=""):
    print(("OK   " if cond else "FAIL ") + name, info)
    if not cond:
        bad.append(name)

def split_face(face, tools):
    sp = BRepAlgoAPI_Splitter(); a = TopTools_ListOfShape(); a.Append(face.wrapped); t = TopTools_ListOfShape()
    for x in tools:
        t.Append(x.wrapped)
    sp.SetArguments(a); sp.SetTools(t); sp.Build()
    return cq.Shape.cast(sp.Shape()).Faces()

box = cq.Workplane().box(40, 30, 20).val()
F = box.Faces()
top = max(F, key=lambda f: f.Center().z); rest = [f for f in F if f is not top]
# 윗면을 잘게(같은 평면 조각 4 + 가장자리 0.05mm 띠 하나)
cuts = [cq.Face.makePlane(100, 100, (0, 0, 0), (1, 0, 0)), cq.Face.makePlane(100, 100, (0, 0, 0), (0, 1, 0)),
        cq.Face.makePlane(100, 100, (19.95, 0, 0), (1, 0, 0))]
pieces = split_face(top, cuts)
ok("윗면이 5조각(띠 포함)", len(pieces) == 6 or len(pieces) == 5, len(pieces))
# 옆면 하나를 0.05mm 띄워 틈
side = max(rest, key=lambda f: f.Center().x); others = [f for f in rest if f is not side]
moved = side.translate(cq.Vector(0.05, 0, 0))
faces = others + [moved] + pieces
s, r = HM.heal_plus(faces, tol=0.1, max_tol=1.0, small_area=3.0)
ok("틈 메움 + 같은 면 합침 → 입체", r["solid"] and s.isValid(), HM.text(r))
ok("면 수 = 6(상자)", r["faces_after"] == 6, r["faces_after"])
ok("부피 ≈ 40×30×20", abs(s.Volume() - 24000) < 60, round(s.Volume(), 1))
ok("작은 면 남지 않음", r["small_left"] == 0)
# 같은 면 합치기 끄면 조각이 남는다
s2, r2 = HM.heal_plus(faces, tol=0.1, max_tol=1.0, small_area=0, unify=False)
ok("unify 끄면 조각 그대로(면 > 6)", r2["faces_after"] > 6 and r2["closed"], r2["faces_after"])
# 평면이 아닌 작은 면: 0.3mm 모따기 → 치우고 구멍을 채워 닫힘
ch = cq.Workplane().box(40, 30, 20).edges(">Z and >X").chamfer(0.3).val()
small = [f for f in ch.Faces() if f.Area() < 20]
ok("모따기 면 하나(넓이 < 20)", len(small) == 1, [round(f.Area(), 2) for f in small])
s3, r3 = HM.heal_plus(ch.Faces(), tol=0.1, max_tol=1.0, small_area=20)
ok("작은 모따기 면 치움 → 닫힌 입체", r3["small_removed"] == 1 and r3["closed"] and r3["solid"], HM.text(r3))
ok("치운 뒤 부피 ≈ 원래(±0.1%)", abs(s3.Volume() - ch.Volume()) / ch.Volume() < 1e-3, (round(s3.Volume(), 1), round(ch.Volume(), 1)))
# 고른 것 없음
try:
    HM.heal_plus([]); ok("빈 입력 거절", False)
except RuntimeError:
    ok("빈 입력 거절", True)
# run_op 로 곡면 설계 작업
try:
    import os; os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import hutia_gsd_ui as GU
    HM.install()
    ok("작업 이름표 heal2", GU.OPS.get("heal2") == HM.LABEL and "heal2" in GU.G_EDIT)
except ImportError as ex:
    print("SKIP", ex)
print("FAIL", bad) if bad else print("ALL OK")
sys.exit(1 if bad else 0)
