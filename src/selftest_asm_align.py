# 조립 6차 시험(김호철 2026-12-10) — 원점이 다른 개정판 부품 바꾸기: [모양 맞춰 놓기](상자 · 주축 → 면 짝 맞춤) 뒤 구속 다시 잇기
import sys, os, tempfile, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import cadquery as cq
import hutia_model as M, hutia_assembly as A, hutia_asm_sub as S

ok = []; TMP = tempfile.mkdtemp()


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("OK  " if cond else "FAIL"), name, m, flush=True)


def block(L=50.0, hole_x=-15.0):
    """길이 L(−X 끝은 −25 에 고정), 세로 구멍 하나(−X 쪽) — 앞뒤가 달라 돌려 놓으면 구별된다."""
    b = cq.Workplane("XY").box(L, 20, 12).translate(((L - 50.0) / 2, 0, 0))
    return b.faces(">Z").workplane(centerOption="CenterOfBoundBox").center(hole_x - (L - 50.0) / 2, 0).hole(6.0)


def step_of(wp, name, R=None, t=(0, 0, 0)):
    s = wp.val()
    if R is not None:
        s = s.rotate((0, 0, 0), R[0], R[1])
    s = s.translate(t)
    p = os.path.join(TMP, name + ".step"); cq.exporters.export(cq.Workplane(obj=s), p); return p


def face(raw, n, at=None):
    """법선 n 인 평면(여럿이면 가운데가 at 에 가까운 것)."""
    fs = [(k, f) for k, f in enumerate(raw.val().Faces()) if f.geomType() == "PLANE" and np.dot([f.normalAt(f.Center()).x, f.normalAt(f.Center()).y, f.normalAt(f.Center()).z], n) > 0.99]
    if at is not None:
        fs.sort(key=lambda kf: np.linalg.norm(np.array(kf[1].Center().toTuple()) - at))
    return fs[0][0]


def make_doc():
    base = M.new_part("바닥판"); M.new_feature(base, "pad", profile="rect", w=160.0, h=100.0, depth=10.0)
    blk = M.new_part("블록"); blk["features"] = [{"id": "f1", "type": "step", "name": "STEP 원본", "params": {"path": step_of(block(), "blk_A")}, "op": "union", "suppressed": False}]
    blk["placement"].update(x=30.0, y=10.0, z=40.0)
    doc = {"parts": [base, blk], "mates": [], "params": []}
    built = [M.rebuild(p) for p in doc["parts"]]
    A.add(doc, "fix", None, "바닥판")
    A.add(doc, "contact", "바닥판", "블록", base_ref=M.face_ref(built[0][0], face(built[0][0], (0, 0, 1))), move_ref=M.face_ref(built[1][0], face(built[1][0], (0, 0, -1))))
    A.add(doc, "flush", "바닥판", "블록", base_ref=M.face_ref(built[0][0], face(built[0][0], (0, -1, 0))), move_ref=M.face_ref(built[1][0], face(built[1][0], (0, -1, 0))), gap=-30.0)
    built, env, perr, merr = M.rebuild_doc(doc)
    return doc, built, merr


def wbox(doc, built, i=1):
    bb = M.placed(doc["parts"][i], built[i][0]).val().BoundingBox(); return np.array([bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax])


def hole_world(doc, built, i=1):
    raw = built[i][0]
    for f in raw.val().Faces():
        if f.geomType() == "CYLINDER":
            c = f.Center(); return np.array(M.to_world(doc["parts"][i]["placement"], (c.x, c.y, c.z)))[:2]


doc, built, merr = make_doc()
check("처음 조립: 구속 오류 없음 · 블록이 바닥판 위", not merr and abs(wbox(doc, built)[2] - 10.0) < 1e-6, f"{merr} {wbox(doc, built)}")
box0, hole0 = wbox(doc, built), hole_world(doc, built)

# 1 같은 원점 개정판(그대로) — 맞춰 놓기 안 씀(전과 같음)
p_same = step_of(block(), "blk_same")
rep = S.replace_part(doc, built, 1, p_same)
built, _e, _p, merr = M.rebuild_doc(doc)
check("같은 원점 → 맞춰 놓기 없이 모두 이어짐", rep["aligned"] is None and not rep["broken"] and not merr and np.allclose(wbox(doc, built), box0, atol=1e-5), str(rep))

# 2 원점이 다른 개정판: 같은 모양을 Z 둘레 90° 돌리고 (100, −30, 7) 옮겨 저장
doc, built, merr = make_doc()
p_off = step_of(block(), "blk_off", R=((0, 0, 1), 90.0), t=(100.0, -30.0, 7.0))
rep0 = S.replace_part(*make_doc()[:2], 1, p_off, align=False)
check("맞춰 놓기를 끄면(옛 방식) 원점이 달라 구속이 끊김", len(rep0["broken"]) == 2, str(rep0["broken"]))
rep = S.replace_part(doc, built, 1, p_off)
built, _e, _p, merr = M.rebuild_doc(doc)
check("원점 · 방향이 다른 개정판 → [모양 맞춰 놓기] 뒤 구속 모두 이어짐 · 오류 없음", rep["aligned"] is not None and not rep["broken"] and not merr, f"{rep}  {merr}")
check("맞춰 놓은 뒤 블록이 옛 자리 그대로(상자 차 1e-4 mm 안)", np.allclose(wbox(doc, built), box0, atol=1e-4), f"{wbox(doc, built) - box0}")
check("구멍도 옛 자리(앞뒤를 뒤집지 않음)", np.allclose(hole_world(doc, built), hole0, atol=1e-4), f"{hole_world(doc, built)} {hole0}")
check("맞춘 방법 · 짝 수 기록", rep["aligned"]["pairs"] >= 6 and "면 짝" in rep["aligned"]["how"], str(rep["aligned"]))

# 3 원점이 다르고 +X 쪽으로 5 mm 길어진 개정판(무게 중심도 바뀜)
doc, built, merr = make_doc()
p_long = step_of(block(L=55.0), "blk_long", R=((1, 0, 0), 180.0), t=(-12.5, 40.0, 3.0))
rep = S.replace_part(doc, built, 1, p_long)
built, _e, _p, merr = M.rebuild_doc(doc)
b = wbox(doc, built)
check("원점 다르고 길어진 개정판 → 맞춰 놓고 이어짐 · 구멍 · 바닥 · 옆면 그대로", rep["aligned"] is not None and not rep["broken"] and not merr
      and np.allclose(hole_world(doc, built), hole0, atol=1e-4) and abs(b[2] - box0[2]) < 1e-4, f"{rep} {merr} {b - box0}")

# 4 전혀 다른 모양(원통) — 맞춰 놓아도 안 되면 지금처럼 빨강
doc, built, merr = make_doc()
p_cyl = os.path.join(TMP, "cyl.step"); cq.exporters.export(cq.Workplane("XY").circle(9.0).extrude(30.0).translate((50, 50, 0)), p_cyl)
rep = S.replace_part(doc, built, 1, p_cyl)
built, _e, _p, merr = M.rebuild_doc(doc)
check("전혀 다른 모양 → 맞춰 놓기로도 안 이어진 구속은 빨강(broken) 그대로", rep["broken"] and all(doc["mates"][k].get("broken") for k in rep["broken"]), str(rep))

# 5 맞춤 함수만: 돌림 · 옮김을 되찾음
o = cq.Workplane(obj=block().val()); n = cq.Workplane(obj=block().val().rotate((0, 0, 0), (0, 1, 0), 90).translate((5, 6, 7)))
al = S.align_shape(o, n)
pts = np.array([[1.0, 2, 3], [-20, 5, 4]]); Ry = M.axis_matrix((0, 1, 0), 90.0)
back = [al["R"] @ (np.array(M.mat_vec(Ry, p)) + [5, 6, 7]) + al["t"] for p in pts]
check("align_shape: Y 90° + (5,6,7) 를 되돌림", np.allclose(back, pts, atol=1e-5), str(al["how"]))
print(f"결과: {sum(ok)}/{len(ok)} 통과", flush=True)
