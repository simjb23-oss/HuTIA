# FreeStyle 제어점 고치기 시험(박철중 2026-12-10)
import sys, os, math; sys.stdout.reconfigure(encoding="utf-8"); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, cadquery as cq
import hutia_freestyle as FS
ok = fail = 0
def check(name, cond, extra=""):
    global ok, fail
    if cond: ok += 1; print("통과", name, extra)
    else: fail += 1; print("실패", name, extra)
# 굽은 곡면 하나(4×4 제어점, 3차) — 스플라인 단면 두 개를 잇기
c1 = cq.Edge.makeSpline([cq.Vector(0, 0, 0), cq.Vector(10, 0, 3), cq.Vector(20, 0, 0), cq.Vector(30, 0, 2)])
c2 = cq.Edge.makeSpline([cq.Vector(0, 20, 1), cq.Vector(10, 20, 4), cq.Vector(20, 20, 1), cq.Vector(30, 20, 0)])
F = cq.Face.makeRuledSurface(c1, c2)
s, _ = FS.bspline(F); I = FS.info(s)
check("1 면 → B-스플라인(차수 · 제어점 수 · 매듭)", I["poles"][0] >= 2 and I["poles"][1] >= 2, str(I))
# 차수 올리기 · 매듭 넣기 — 모양은 그대로
g, r = FS.edit(F, {"deg": [I["deg"][0] + 1, 3], "uins": [0.5], "vins": [0.3, 0.7]})
d = max(g.distance(cq.Vertex.makeVertex(*F.positionAt(u, v).toTuple())) for u in np.linspace(0, 1, 7) for v in np.linspace(0, 1, 7))
check("2 차수 올리기 · 매듭 넣기 — 모양 그대로(0.001 mm)", r["deg"] == (I["deg"][0] + 1, 3) and len(r["vknots"]) == len(I["vknots"]) + 2 and d < 1e-3, f"{r['deg']} 매듭 v {len(I['vknots'])}→{len(r['vknots'])} 어긋남 {d:.2e}")
nu, nv = r["poles"]
P0 = FS.poles(FS.bspline(g)[0])
# 가운데 제어점 옮기기
i, j = nu // 2, nv // 2
g2, r2 = FS.edit(F, {"deg": [I["deg"][0] + 1, 3], "uins": [0.5], "vins": [0.3, 0.7], "moves": [[i, j, 0, 0, 5]]})
P1 = FS.poles(FS.bspline(g2)[0])
check("3 제어점 옮기기 — 그 점만 +5 mm(z)", r2["moved"] == 1 and abs(P1[i, j, 2] - P0[i, j, 2] - 5) < 1e-6 and np.abs(np.delete((P1 - P0).reshape(-1, 3), i * nv + j, 0)).max() < 1e-9)
def mid(face, a=0.5, b=0.5):   # 면 범위 비율 (a, b) 자리 점
    sf, (k0, k1, l0, l1) = FS.bspline(face); return np.array(sf.Value(k0 + (k1 - k0) * a, l0 + (l1 - l0) * b).Coord())
bb0 = F.BoundingBox()
dz = mid(g2)[2] - mid(F)[2]
check("4 곡면이 따라 부풂(가운데가 올라감)", dz > 0.5, f"가운데 +{dz:.2f} mm")
# 이음 지키기: umin 쪽 G1 → 줄 0 · 1 은 안 움직임, 경계 틈 0 · 각 0
mv = [[a, b, 0, 0, 3] for a in range(nu) for b in range(nv)]
g3, r3 = FS.edit(F, {"deg": [I["deg"][0] + 1, 3], "uins": [0.5], "vins": [0.3, 0.7], "moves": mv, "lock": {"umin": "G1", "vmax": "G0"}})
k = r3["keep"]
check("5 이음 지키기 G1(umin) — 잠긴 점은 건너뜀", len([x for x in r3["skipped"] if x[2] == "이음 지킴"]) == r3["locked_n"] and r3["locked_n"] == 2 * nv + nu - 2, f"잠김 {r3['locked_n']}")
check("6 G1 쪽 경계 틈 0 · 법선 각 0(이웃 면과 이음 그대로)", k["umin"]["gap"] < 1e-6 and k["umin"]["ang"] < 1e-3, str(k["umin"]))
check("7 G0 쪽(vmax) 경계 틈 0 · 각은 바뀔 수 있음", k["vmax"]["gap"] < 1e-6, str(k["vmax"]))
g4, r4 = FS.edit(F, {"deg": [I["deg"][0] + 1, 3], "uins": [0.5], "vins": [0.3, 0.7], "moves": mv, "lock": {"umin": "G2"}})
check("8 G2 지키기 — 곡률 차도 0", r4["keep"]["umin"]["dk"] < 1e-6 and r4["keep"]["umin"]["ang"] < 1e-3, str(r4["keep"]["umin"]))
g5, r5 = FS.edit(F, {"deg": [I["deg"][0] + 1, 3], "uins": [0.5], "vins": [0.3, 0.7], "moves": mv})
check("9 안 지키면 경계도 움직임(비교)", g5.BoundingBox().zmin > bb0.zmin + 2.9)
# 곡면 위 점 끌기
g6, r6 = FS.edit(F, {"deg": [3, 3], "drag": [[0.5, 0.5, 0, 0, 4]]})
d6 = mid(g6) - mid(F)
check("10 곡면 위 점 끌기 — 그 자리가 4 mm 올라감", abs(d6[2] - 4) < 0.01 and abs(d6[0]) < 0.01, f"{d6.round(3)}")
# 매듭 빼기(넣은 것을 되돌림)
s7, _ = FS.bspline(g); n7 = s7.NbUKnots()
g7, r7 = FS.edit(g, {"uremove": list(range(2, n7))})
check("11 매듭 빼기 — 모양 그대로면 빠짐", r7["removed"] >= 1 and len(r7["uknots"]) < n7, f"{n7}→{len(r7['uknots'])}")
# 원통 면(B-스플라인 아님)도 바꿔서 고침
cyl = cq.Solid.makeCylinder(10, 20).Faces()[0]
cyl = next(f for f in cq.Solid.makeCylinder(10, 20).Faces() if f.geomType() == "CYLINDER")
g8, r8 = FS.edit(cyl, {"moves": [[1, 1, 2, 0, 0]]})
check("12 원통 면 → B-스플라인 바꿔 고침", r8["moved"] == 1 and g8.geomType() == "BSPLINE", f"{r8['poles']} {g8.geomType()}")
print(f"\n합계 {ok}/{ok + fail}")
