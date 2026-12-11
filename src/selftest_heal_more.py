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
# 평면이 아닌 작은 면: 0.3mm 모따기 → (흡수 끔) 치우고 구멍을 채워 닫힘
ch = cq.Workplane().box(40, 30, 20).edges(">Z and >X").chamfer(0.3).val()
small = [f for f in ch.Faces() if f.Area() < 20]
ok("모따기 면 하나(넓이 < 20)", len(small) == 1, [round(f.Area(), 2) for f in small])
s3, r3 = HM.heal_plus(ch.Faces(), tol=0.1, max_tol=1.0, small_area=20, absorb=False)
ok("작은 모따기 면 치움 → 닫힌 입체", r3["small_removed"] == 1 and r3["closed"] and r3["solid"], HM.text(r3))
ok("치운 뒤 부피 ≈ 원래(±0.1%)", abs(s3.Volume() - ch.Volume()) / ch.Volume() < 1e-3, (round(s3.Volume(), 1), round(ch.Volume(), 1)))
# 작은 면 흡수(곽두팔 msg_f4da6cb2): 비스듬한 작은 면을 이웃 면을 늘여 없앤다 → 날카로운 모서리
s4, r4 = HM.heal_plus(ch.Faces(), tol=0.1, max_tol=1.0, small_area=20)
ok("흡수: 0.3 모따기 → 면 6 · 부피 = 각진 상자 24000", r4["absorbed"] == 1 and r4["solid"] and len(s4.Faces()) == 6 and abs(s4.Volume() - 24000) < 0.01, HM.text(r4))
ok("흡수: 채운 면 없음(메움 띠가 남지 않음)", r4["filled"] == 0 and r4["small_left"] == 0)
cv = cq.Workplane().box(40, 30, 20).cut(cq.Workplane(cq.Plane(origin=(20, 15, 9.5), xDir=(1, -1, 0), normal=(1, 1, 1))).rect(20, 20).extrude(5)).val()   # 꼭짓점을 비스듬히 0.5 깎음
s5, r5 = HM.heal_plus(cv.Faces(), small_area=1.0)
ok("흡수: 꼭짓점 세모 모따기 → 각진 상자", r5["absorbed"] == 1 and len(s5.Faces()) == 6 and abs(s5.Volume() - 24000) < 0.01, HM.text(r5))
fl = cq.Workplane().box(40, 30, 20).edges("|Z and >X and >Y").fillet(0.3).val()
s6, r6 = HM.heal_plus(fl.Faces(), small_area=20)
ok("흡수: 작은 둥근 면(R0.3) → 각진 모서리", r6["absorbed"] == 1 and len(s6.Faces()) == 6 and abs(s6.Volume() - 24000) < 0.01, HM.text(r6))
mix = cq.Workplane().box(40, 30, 20).edges(">Z and >X").chamfer(0.3).edges("<Z and <X").chamfer(5).val()
s7, r7 = HM.heal_plus(mix.Faces(), small_area=20)
big = [f for f in s7.Faces() if f.Area() > 20 and abs(f.normalAt().z) > 0.5 and abs(f.normalAt().x) > 0.5]
ok("흡수: 작은 모따기만 · 큰 모따기(5mm)는 그대로", r7["absorbed"] == 1 and len(s7.Faces()) == 7 and len(big) == 1, HM.text(r7))
op = [f for f in ch.Faces() if f.normalAt().z > -0.9]   # 바닥을 뺀 열린 껍질
s8, r8 = HM.heal_plus(op, small_area=20)
ok("열린 곡면은 흡수 안 하고 전처럼 빼고 채우기", r8["absorbed"] == 0 and r8["small_removed"] == 1, HM.text(r8))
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
