# hutia_mesh_template 시험 (박철중 2026-12-11) — python selftest_mesh_template.py
import os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.environ.get("HUTIA_SRC", r"C:\hutia_run\hu-cad\src")
sys.path[:0] = [HERE, SRC]
os.environ["HUTIA_MESH_LIB"] = tempfile.mkdtemp(prefix="meshlib_")
import numpy as np
import hutia_model as M
import hutia_library as L
import hutia_blender_mod as B
import hutia_mesh_template as MT

ok = 0; bad = []


def check(name, cond):
    global ok
    if cond:
        ok += 1
    else:
        bad.append(name)
    print(("통과 " if cond else "실패 ") + name, flush=True)


def bb(s):
    b = s.val().BoundingBox() if hasattr(s, "val") else s.BoundingBox()
    return np.array([b.xmin, b.ymin, b.zmin, b.xmax, b.ymax, b.zmax])


n0 = len(L.TEMPLATES)
MT.install()
check("피처 종류 meshmodel 등록", MT.FTYPE in M.FEATURES)

# 블렌더식으로 손잡이 만들기: 토러스 반쪽 대신 — 둥근 막대(원통 + 매끈) 를 반원 배열 없이 단순하게: 토러스를 납작하게
pts, tris = B.torus(R=12, r=3, seg=32, ring=12)
pts = pts * [1.0, 0.6, 1.0]
check("토러스 메시 닫힘", len(B.boundary_edges(tris)) == 0)
fn = MT.save_model("컵 손잡이 A", pts, tris, desc="둥근 고리 손잡이", material="PP")
check("틀 폴더에 npz · json 저장", os.path.exists(fn) and os.path.exists(fn[:-4] + ".json"))
check("틀 표에 올라감(이름으로 찾음)", L.get("컵 손잡이 A")["mesh"] == fn and len(L.TEMPLATES) == n0 + 1)
check("L.list() 에 보임 · 값 4개", any(t["name"] == "컵 손잡이 A" and len(t["params"]) == 4 for t in L.list()))

d = L.make("컵 손잡이 A")
built, env, pe, me = M.rebuild_doc(d)
s = built[0][0]
check("make → 입체 하나, 오류 없음", s is not None and not built[0][1] and not pe)
e = bb(s); size = e[3:] - e[:3]
check(f"원래 크기 그대로 {size.round(2)}", np.allclose(size, pts.max(0) - pts.min(0), atol=0.15))
check("바닥 가운데가 원점(z 최소 0 · x,y 가운데 0)", abs(e[2]) < 1e-3 and abs(e[0] + e[3]) < 0.1 and abs(e[1] + e[4]) < 0.1)
check("재질 PP", d["parts"][0]["material"] == "PP")
vol_mesh = B.volume(pts, tris)
check(f"부피가 메시와 같음({s.val().Volume():.1f} ≈ {vol_mesh:.1f})", abs(s.val().Volume() - vol_mesh) / vol_mesh < 0.01)

pre = next(r["name"] for r in L.get("컵 손잡이 A")["params"] if r["name"].endswith("_sx"))[:-2]
d2 = L.make("컵 손잡이 A", **{pre + "sx": 40.0, pre + "sz": 10.0})
e2 = bb(M.rebuild_doc(d2)[0][0][0]); s2 = e2[3:] - e2[:3]
check(f"값으로 크기 바꾸기 가로 40 · 높이 10 → {s2.round(2)}", abs(s2[0] - 40) < 0.1 and abs(s2[2] - 10) < 0.1)
for r in d2["params"]:
    if r["name"] == pre + "sy":
        r["expr"] = "20"
e3 = bb(M.rebuild_doc(d2)[0][0][0])
check("문서 파라미터 바꾸면 따라옴(세로 20)", abs((e3[4] - e3[1]) - 20) < 0.1)
try:
    L.make("컵 손잡이 A", **{pre + "sx": 1000.0}); check("범위 밖 값은 막음", False)
except ValueError:
    check("범위 밖 값은 막음", True)

d4 = L.make("컵 손잡이 A", **{pre + "smooth": 1})
check("매끈 1단계도 입체", M.rebuild_doc(d4)[0][0][0] is not None)

# 다른 틀(주스 컵)에 붙이기
dc = L.make("주스 컵")
v0 = M.rebuild_doc(dc)[0][0][0].val().Volume()
cup = dc["parts"][0]
f = MT.attach(dc, cup["name"], "컵 손잡이 A", x="=cup_d/2 + 6", y=0, z=40, rz=90, sx=10, sy=24, sz=40)
check("붙이기 피처는 한 번만 들어감", sum(x["type"] == MT.FTYPE for x in cup["features"]) == 1)
b5 = M.rebuild_doc(dc)[0][0]
check("주스 컵에 붙이기 오류 없음", b5[0] is not None and not b5[1])
v1 = b5[0].val().Volume()
check(f"붙이면 부피가 늘어남({v0:.0f} → {v1:.0f})", v1 > v0 + 100)
check("붙인 뒤도 고체 하나", len(b5[0].val().Solids()) == 1)
e5 = bb(b5[0])
check("손잡이가 컵 바깥(+x) 으로 나옴", e5[3] > 80 / 2 + 6)
dc["params"] = [dict(r, expr="100") if r["name"] == "cup_d" else r for r in dc["params"]]
e6 = bb(M.rebuild_doc(dc)[0][0][0])
check("컵 지름 바꾸면 손잡이 자리도 따라옴(식)", e6[3] > 100 / 2 + 6)

# 저장 · 다시 열기 · 틀 폴더 다시 읽기
fn2 = os.path.join(os.environ["HUTIA_MESH_LIB"], "cup.hutia"); M.save(dc, fn2)
dl = M.load(fn2)
check("저장 · 열기 뒤 다시 만들기", M.rebuild_doc(dl)[0][0][0] is not None)
MT.unregister("컵 손잡이 A")
check("unregister 로 틀 표에서 빠짐", "컵 손잡이 A" not in L._BY)
MT.load_all()
check("틀 폴더 다시 읽으면 다시 올라옴", "컵 손잡이 A" in L._BY)

try:
    MT.save_model("열린 판", *B.plane_grid(10, 10, 4, 4)); check("열린 메시는 틀로 저장 안 됨", False)
except ValueError:
    check("열린 메시는 틀로 저장 안 됨", True)

big = B.subdivide(*B.uv_sphere(10, 64, 32), levels=1)
MT.save_model("큰 공", *big)
sb = M.rebuild_doc(L.make("큰 공"))[0][0][0]
check(f"삼각형 많은 메시({len(big[1])})도 줄여서 입체", sb is not None and len(sb.val().Solids()) == 1)

MT.uninstall()
check("uninstall: 피처 · 틀 빠짐", MT.FTYPE not in M.FEATURES and "큰 공" not in L._BY and len(L.TEMPLATES) == n0)

print(f"\nselftest_mesh_template {ok}/{ok + len(bad)}" + (" 실패: " + ", ".join(bad) if bad else ""))
sys.exit(1 if bad else 0)
