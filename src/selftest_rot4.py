# 세 축 자리를 다른 곳도 같은 행렬로(김호철 2026-12-10) — 배선 단자 · 곡면 되돌리기/법선 · 큰 조립 vtk 변환 · 각도 구속 · 자리 대칭 · STEP 왕복
import sys, os, math, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import cadquery as cq
import hutia_model as M, hutia_assembly as A, hutia_harness as HN, hutia_surface_ui as SU, hutia_bigasm as BA

ok = []


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("OK  " if cond else "FAIL"), name, m, flush=True)


def part(name, w, h, d, **pl):
    p = M.new_part(name); M.new_feature(p, "pad", profile="rect", w=w, h=h, depth=d); p["placement"].update(pl); return p


PL = {"x": 12.0, "y": -7.0, "z": 30.0, "rx": 35.0, "ry": -20.0, "rz": 110.0}
p = part("기운", 20, 10, 6, **PL); raw = M.rebuild(p)[0]
v = raw.val().Vertices()[3]; loc = (v.X, v.Y, v.Z)
w_ref = M.placed(p, raw).val().Vertices()[3]; w_ref = (w_ref.X, w_ref.Y, w_ref.Z)
check("to_world = placed 꼭짓점", np.allclose(M.to_world(PL, loc), w_ref, atol=1e-6), f"{M.to_world(PL, loc)} {w_ref}")
check("to_local(to_world) = 처음", np.allclose(M.to_local(PL, M.to_world(PL, loc)), loc, atol=1e-9))

# 배선 단자: 자기 좌표 at · dir → 세계
doc = {"parts": [p]}
at, d = HN._world(doc, {"part": "기운", "at": list(loc), "dir": [0, 0, 1]})
check("배선 단자 자리(세 축)", np.allclose(at, w_ref, atol=1e-6), str(at))
check("배선 단자 방향(세 축)", np.allclose(d, M.mat_vec(M.rot_matrix(PL), (0, 0, 1)), atol=1e-9))
p_old = part("옛", 20, 10, 6, x=1.0, y=2.0, z=3.0, rz=40.0); at2, _ = HN._world({"parts": [p_old]}, {"part": "옛", "at": [5, 0, 0]})
check("배선 단자 옛 문서(rz 만) 같음", np.allclose(at2, [1 + 5 * math.cos(math.radians(40)), 2 + 5 * math.sin(math.radians(40)), 3], atol=1e-9))

# 곡면 화면: 놓인 점 → 자기 좌표, 법선 자기 → 세계
class _App: pass
app = _App(); app.doc = doc
q = SU._unplace(app, 0, np.array([w_ref]))
check("곡면 되돌리기(세 축)", np.allclose(q[0], loc, atol=1e-6), str(q[0]))

# 큰 조립: vtk 변환 = placed
import hutia_vtk as vtk
t = BA._xform(PL); wv = t.TransformPoint(*loc)
check("큰 조립 vtk 변환(세 축)", np.allclose(wv, w_ref, atol=1e-6), str(wv))
t0 = BA._xform(p_old["placement"]); w0 = t0.TransformPoint(5, 0, 0)
check("큰 조립 옛 문서(rz 만) 같음", np.allclose(w0, [1 + 5 * math.cos(math.radians(40)), 2 + 5 * math.sin(math.radians(40)), 3], atol=1e-9))
d_ins = {"parts": [p], "instances": [{"part": "기운", "x": 1.0, "y": 2.0, "z": 3.0, "rz": 10.0, "rx": 5.0}]}
check("큰 조립 인스턴스 rx · ry 유지", BA.all_instances(d_ins)[1][1].get("rx") == 5.0)

# 각도 구속: 기운 a 기준 b = Z 둘레 angle · a
a_ = part("a", 10, 10, 4, **PL); b_ = part("b", 10, 10, 4, x=50.0, y=0.0, z=0.0, rz=0.0)
d2 = {"parts": [a_, b_], "params": [], "mates": [{"type": "fix", "base": None, "move": "a"}, {"type": "angle", "base": "a", "move": "b", "angle": 25.0}]}
b2 = [M.rebuild(q) for q in d2["parts"]]
er = A.solve(d2, b2, {})
R_want = M.mat_mul(M.axis_matrix((0, 0, 1), 25.0), M.rot_matrix(PL))
check("각도 구속(기운 기준) = Z 둘레 25° · 기준 돌림", not er and np.allclose(M.rot_matrix(d2["parts"][1]["placement"]), R_want, atol=1e-6), str(er))
a2 = part("a", 10, 10, 4, x=0.0, y=0.0, z=0.0, rz=30.0); b2_ = part("b", 10, 10, 4, x=50.0, y=0.0, z=0.0, rz=0.0)
d5 = {"parts": [a2, b2_], "params": [], "mates": [{"type": "fix", "base": None, "move": "a"}, {"type": "angle", "base": "a", "move": "b", "angle": 25.0}]}
A.solve(d5, [M.rebuild(q) for q in d5["parts"]], {})
check("각도 구속 옛 문서(rz 만) = rz 55 · rx/ry 칸 없음", abs(d5["parts"][1]["placement"]["rz"] - 55.0) < 1e-9 and not M.tilted(d5["parts"][1]["placement"]))

# STEP 왕복(기운 두 부품)
tmp = tempfile.mkdtemp()
c_ = part("c", 8, 30, 12, x=-20.0, y=5.0, z=2.0, rx=90.0, rz=15.0)
d3 = {"parts": [p, c_], "mates": [], "params": []}
b3 = [M.rebuild(q) for q in d3["parts"]]
sp = os.path.join(tmp, "rt.step"); A.export_step(d3, b3, sp)
d4 = A.import_step_asm(sp, os.path.join(tmp, "parts"))
names = [q["name"] for q in d4["parts"]]
check("STEP 왕복 부품 이름", names == ["기운", "c"], str(names))
for q0, q1 in zip(d3["parts"], d4["parts"]):
    e = max(abs(x - y) for x, y in zip(M.to_world(q0["placement"], (7, 3, 2)), M.to_world(q1["placement"], (7, 3, 2))))
    check(f"STEP 왕복 자리 {q0['name']} < 0.01 mm", e < 0.01, f"{e:.2e}")
b4 = [M.rebuild(q, base_dir=tmp) for q in d4["parts"]]
bb0 = M.placed(c_, b3[1][0]).val().BoundingBox(); bb1 = M.placed(d4["parts"][1], b4[1][0]).val().BoundingBox()
check("STEP 왕복 놓인 모양 상자 같음", np.allclose([bb0.xmin, bb0.ymax, bb0.zmax], [bb1.xmin, bb1.ymax, bb1.zmax], atol=0.01))
cq_s = cq.importers.importStep(sp)
check("STEP 을 통째로 읽어도 놓인 자리(옛 읽개 호환)", abs(cq_s.val().BoundingBox().zmax - max(M.placed(q, b[0]).val().BoundingBox().zmax for q, b in zip(d3["parts"], b3))) < 0.01)

print(f"\n{sum(ok)}/{len(ok)}", "ALL PASS" if all(ok) else "FAIL")
