"""거리 띠 분석 자체 시험(이명박근혜 2026-12-11).  python selftest_distance_band.py  (공유본에서 돌릴 땐 HUTIA_SHARE 를 준다)
그림은 out_distance_band/ 에 남긴다."""
import os, sys, math, time
_paths = [p for p in os.environ.get("HUTIA_PATHS", "").split(";") if p]
if os.environ.get("HUTIA_SHARE"):
    _paths.append(os.path.join(os.environ["HUTIA_SHARE"], "hu-cad", "src"))
for d in reversed(_paths):
    sys.path.insert(0, d)
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass
import numpy as np
import cadquery as cq
import hutia_distance_band as D

OUT = os.path.join(HERE, "out_distance_band"); os.makedirs(OUT, exist_ok=True)
res = []


def ok(name, cond, info=""):
    res.append(bool(cond)); print(("통과 " if cond else "실패 ") + name, info, flush=True)


def box(x, y, z, at=(0, 0, 0)):
    return cq.Workplane().box(x, y, z).translate(at).val()


# ── 믹서기 장면(시험용 틀): 용기 = 안 반지름 R · 벽 3 · 바닥 4, 안쪽 리브(높이 rib) 4개 · 칼날 = 날 4장(끝 반지름 rt, 두께 1.5, 폭 8)
def jar(R=45.0, wall=3.0, floor=4.0, H=120.0, rib=0.0, rib_w=6.0):
    j = cq.Workplane().circle(R + wall).extrude(H).faces(">Z").workplane().circle(R).cutBlind(-(H - floor))
    if rib > 0:
        for k in range(4):
            r = cq.Workplane().box(rib + 1.0, rib_w, H - floor).translate((R - rib / 2 + 0.5, 0, floor + (H - floor) / 2))
            j = j.union(r.rotate((0, 0, 0), (0, 0, 1), 45 + 90 * k))
    return j.val()


def blade(rt=42.0, z=12.0, t=1.5, w=8.0, n=4):
    b = None
    for k in range(n):
        p = cq.Workplane().box(rt - 4.0, w, t).translate((4.0 + (rt - 4.0) / 2, 0, z)).rotate((0, 0, 0), (0, 0, 1), 360.0 * k / n)
        b = p if b is None else b.union(p)
    hub = cq.Workplane().circle(6).extrude(6).translate((0, 0, z - 3))
    b = b.union(hub)
    # 날 끝 반지름이 정확히 rt 가 되도록 rt 원기둥으로 깎는다
    return b.intersect(cq.Workplane().circle(rt).extrude(40).translate((0, 0, z - 20))).val()


t_all = time.time()
# 1. 띠 기본
b = D.default_bands(3.0)
ok("기본 띠 5개(겹침 · 미달 · 빠듯 · 넉넉 · 범위 밖)", len(b) == 5 and b[1]["hi"] == 3.0 and b[3]["hi"] == 15.0, [x["label"] for x in b])
ok("띠 경계는 위 띠", D.band_of(3.0, b) == 2 and D.band_of(2.999, b) == 1 and D.band_of(-0.1, b) == 0 and D.band_of(99, b) == 4)
ok("연속 색: 0 빨강 · 3 노랑 · 겹침 진빨강", D.gradient_rgb(0)[0] > 0.9 and D.gradient_rgb(0)[1] < 0.3 and D.gradient_rgb(3.0)[1] > 0.8
   and D.gradient_rgb(-1) == D.OVERLAP_RGB)

# 2. 떨어진 상자 둘 — 정확히 5mm
a = box(10, 10, 10); c = box(10, 10, 10, (15, 0, 0))
r = D.analyze(a, c)
ok("떨어진 상자: 정확 최소 5.000", abs(r["min_exact"] - 5.0) < 1e-6, r["lines"][0])
ok("떨어진 상자: 점 최소도 5", abs(r["min_mesh"] - 5.0) < 1e-6)
ok("떨어진 상자: 규정 3 통과", r["ok"])
ok("떨어진 상자: 가까운 두 자리 x=5 · x=10", abs(r["p_target"][0] - 5) < 1e-6 and abs(r["p_ref"][0] - 10) < 1e-6)
fr = [q for q in r["faces"] if abs(q["min"] - 5.0) < 1e-6 and abs(q["max"] - 5.0) < 1e-6]
ok("마주 보는 면 하나는 어디나 5mm", len(fr) == 1)
ok("옆면은 쪼개져 5→15 로 이어짐(삼각형 > 12)", len(r["cell_d"]) > 12, len(r["cell_d"]))

# 3. 공 위의 판: 점마다 거리 = z(해석값)
s = cq.Workplane().sphere(10).translate((0, 0, 20)).val(); pl = box(200, 200, 10, (0, 0, -5))
r = D.analyze(s, pl, max_dist=40)
P = r["mesh"][0]
err = float(np.abs(r["point_d"] - P[:, 2]).max())
ok("공 → 판: 점 거리 = 높이(오차 < 1e-6)", err < 1e-6, f"{err:.2e}")
ok("공 → 판: 최소 10mm", abs(r["min_exact"] - 10.0) < 1e-4, r["min_exact"])

# 4. 판 → 공(굽은 기준): 판 윗면 점 거리 = |p − 중심| − 10, 삼각망 오차 0.05 안 · 가운데 넓은 면도 쪼개서 잼
r = D.analyze(pl, s, max_dist=30)
P = r["mesh"][0]; top = np.abs(P[:, 2]) < 1e-9
an = np.linalg.norm(P[top] - np.array([0, 0, 20]), axis=1) - 10.0
err = float(np.abs(r["point_d"][top] - an).max())
ok("판 → 공: 점 거리 = 해석값(삼각망 오차 < 0.015)", err < 0.015, f"{err:.4f}")
ok("판 → 공: 넓은 윗면도 가운데 점이 생김(최소 점 ≈ 10)", abs(r["min_mesh"] - 10.0) < 0.015, r["min_mesh"])
ok("판 → 공: 정확 최소 10", abs(r["min_exact"] - 10.0) < 1e-4)

# 5. 겹침 — 음수 · 빨강 · 미달
c2 = box(10, 10, 10, (7, 0, 0))
r = D.analyze(a, c2)
ok("겹친 상자: 겹친 부피 300", abs(r["overlap"] - 300.0) < 1e-3, r["overlap"])
ok("겹친 상자: 안에 든 점은 음수(−3)", abs(r["min_mesh"] + 3.0) < 1e-6, r["min_mesh"])
ok("겹친 상자: 겹침 띠 넓이 > 0 · 미달", r["stats"][0]["area"] > 0 and not r["ok"], r["lines"][0])

# 6. 맞닿음 — 0, 겹침 아님
c3 = box(10, 10, 10, (10, 0, 0))
r = D.analyze(a, c3)
ok("맞닿은 상자: 최소 0 · 겹친 부피 0 · 음수 없음", abs(r["min_exact"]) < 1e-6 and r["overlap"] < 1e-3 and r["point_d"].min() >= 0)
ok("맞닿은 상자: 미달", not r["ok"])

# 7. 믹서기: 칼날 끝 ~ 용기 벽 3mm
J = jar(); t0 = time.time()
fld = D.Field(J, 0.01)
for rt, want in ((41.5, True), (42.0, True), (42.5, False)):
    r = D.analyze(blade(rt), J, 3.0, field=fld, spin=None)
    ok(f"칼날 끝 r{rt:g}: 옆 틈 {45 - rt:g}mm → {'통과' if want else '미달'}", r["ok"] == want and abs(r["min_exact"] - (45 - rt)) < 0.02,
       r["lines"][0])
r_ok = D.analyze(blade(41.5), J, 3.0, field=fld)
tip = r_ok["point_d"][np.hypot(r_ok["mesh"][0][:, 0], r_ok["mesh"][0][:, 1]) > 41.4]
ok("칼날 끝 점은 빠듯 띠(3~6mm, 노랑)", len(tip) and all(D.band_of(x, r_ok["bands"]) == 2 for x in tip), f"{tip.min():.2f}~{tip.max():.2f}")
r_bad = D.analyze(blade(42.5), J, 3.0, field=fld)
tf = D.tight_faces(r_bad)
ok("r42.5: 규정보다 가까운 면 = 날 끝 4장", len(tf) >= 4 and all(abs(q["min"] - 2.5) < 0.015 for q in tf[:4]), [round(q["min"], 3) for q in tf[:6]])
ok("r42(정확히 3mm): 규정보다 가까운 면 없음(삼각망 오차는 봐줌)", not D.tight_faces(D.analyze(blade(42.0), J, 3.0, field=fld)))
ok("r42.5: 미달 띠(주황) 넓이 > 0", r_bad["stats"][1]["area"] > 0, f"{r_bad['stats'][1]['area']:.1f}㎟")
r_big = D.analyze(blade(46.0), J, 3.0, field=fld)
ok("r46: 벽을 뚫음 → 겹침 · 빨강", r_big["overlap"] > 0 and r_big["stats"][0]["area"] > 0 and not r_big["ok"], r_big["lines"][0])
D.render_png(r_ok, os.path.join(OUT, "blade_r41.5_ok.png"), ref=J, view=(0.2, -1, 1.4))
D.render_png(r_bad, os.path.join(OUT, "blade_r42.5_tight.png"), ref=J, view=(0.2, -1, 1.4))

# 8. 회전: 리브 있는 용기 — 멈춘 칼날(날은 리브 사이 0·90°)은 벽까지 3.5, 돌리면 리브(안으로 2mm)를 지나 1.5
JR = jar(rib=2.0)
fr_ = D.Field(JR, 0.01)
bl = blade(41.5)
r_still = D.analyze(bl, JR, 3.0, field=fr_)
r_spin = D.analyze(bl, JR, 3.0, field=fr_, spin=((0, 0, 0), (0, 0, 1)), spin_steps=180)
ok("리브 용기 · 멈춤: 3.5mm 통과", r_still["ok"] and abs(r_still["min_exact"] - 3.5) < 0.02, r_still["lines"][0])
ok("리브 용기 · 회전: 1.5mm 미달(리브를 지남)", (not r_spin["ok"]) and abs(r_spin["min_mesh"] - 1.5) < 0.03, r_spin["lines"][0])
ok("회전 요약에 「회전 자취」", "회전 자취" in r_spin["lines"][0])
ok("회전: OCC 로 좁힌 정확값 1.500(±0.005)", abs(r_spin["min_exact"] - 1.5) < 0.005, r_spin["min_exact"])
bl2 = blade(44.0)
r_hit = D.analyze(bl2, JR, 3.0, field=fr_, spin=((0, 0, 0), (0, 0, 1)), spin_steps=180)
ok("리브 용기 · r44 회전: 리브와 부딪힘(음수)", r_hit["min_mesh"] < 0 and not r_hit["ok"], r_hit["lines"][0])
D.render_png(r_spin, os.path.join(OUT, "blade_spin_rib.png"), ref=JR, view=(0.2, -1, 1.4))

print(f"  (여기까지 {time.time() - t_all:.1f}초)", flush=True)
# 9. 양쪽 칠하기: 용기 안쪽을 칼날(돌림)까지 거리로 — 용기 쪽은 리브 자리가 가장 빨갛다
rj = D.analyze(JR, bl, 3.0, max_dist=20, spin=((0, 0, 0), (0, 0, 1)), spin_steps=180)
ok("용기 → 도는 칼날: 리브 끝 1.5mm", abs(rj["min_mesh"] - 1.5) < 0.05, rj["lines"][0])
D.render_png(rj, os.path.join(OUT, "jar_vs_spinning_blade.png"), view=(0.3, -1, 1.1), clip=((0, 0, 0), (0, 1, 0)))
D.render_png(r_spin, os.path.join(OUT, "both_sides.png"), extra=[rj], view=(0.3, -1, 1.1), clip=((0, 0, 0), (0, 1, 0)))

# 10. 연속 색 · 마우스 자리 · 그림
rg = D.analyze(blade(42.5), J, 3.0, field=fld, mode="gradient")
ok("연속 색: band 모두 None · 요약에 띠 줄 없음", all(x is None for x in rg["band"]) and not any("㎟" in l for l in rg["lines"]))
q = D.dist_at(r_bad, 0)
ok("마우스 자리 거리 · 면 번호", q is not None and q["face"] == int(r_bad["face_of"][0]) and D.dist_at(r_bad, 10 ** 9) is None)
pts, tris = r_bad["mesh"][0], r_bad["mesh"][1]
cen = pts[tris[5]].mean(axis=0)
q = D.dist_at(r_bad, 5, cen)
ok("마우스 자리: 무게 중심 보간 = 세 점 평균", abs(q["dist"] - r_bad["point_d"][tris[5]].mean()) < 1e-9)
pd = D.polydata(r_bad)
ok("polydata 점 · 셀 수 = 계산", pd.GetNumberOfPoints() == len(pts) and pd.GetNumberOfCells() == len(tris)
   and pd.GetPointData().GetArray("dist_mm") is not None)
lt = D.lookup_table(r_bad)
rgb = [0, 0, 0]; lt.GetColor(1.0, rgb)
ok("색표: 1mm = 미달 주황", abs(rgb[0] - 0.96) < 0.01 and abs(rgb[1] - 0.52) < 0.01, rgb)
lt.GetColor(4.0, rgb); ok("색표: 4mm = 빠듯 노랑", abs(rgb[1] - 0.84) < 0.01)
p = D.render_png(rg, os.path.join(OUT, "gradient.png"), ref=J, view=(0.2, -1, 1.4))
ok("PNG 그림 저장", os.path.getsize(p) > 5000)
mk = D.marker_actors(r_ok)
ok("가장 가까운 자리 표시(공 2 + 선 1)", len(mk) == 3)

# 11. 고친 띠(사람이 경계 바꿈) — 2mm 규정 띠로 다시 칠하기
b2 = D.default_bands(2.0, 10.0)
r2 = D.analyze(blade(42.5), J, 2.0, field=fld, bands=b2)
ok("규정 2mm 로 바꾸면 r42.5(2.5mm) 통과", r2["ok"], r2["lines"][0])

# 12. 실제 휴티아 용기(김춘배 jar_body 틀)가 있으면 그것으로도 — 앱 좌표 그대로
try:
    import hutia_model as M
    import hutia_blender_jar as BJ
    BJ.install()
    doc = M.new_doc(); part = doc["parts"][0]; M.new_feature(part, "jar_body")
    sj = M.rebuild(part)[0]
    sj = sj.val() if hasattr(sj, "val") else sj
    bb = sj.BoundingBox()
    t1 = time.time(); fj = D.Field(sj)
    ok("휴티아 용기 틀: 큰 부품은 앱과 같은 0.05 삼각망(빠름)", fj.tol == 0.1 and time.time() - t1 < 60, f"{time.time() - t1:.1f}초 · 삼각형 {fj.pd.GetNumberOfCells()}")
    bz = float(BJ.DEF_BODY["floor_t"]) + 8.0          # 용기 z=0 = 바닥 아랫면, 바닥 윗면 = floor_t
    bl_r = D.analyze(blade(36.0, z=bz), sj, 3.0, max_dist=20, field=fj)
    ok("휴티아 용기 틀 vs 멈춘 칼날 r36: 거리 잼(겹침 아님)", bl_r["min_exact"] is not None and bl_r["overlap"] < 1e-3, bl_r["lines"][0])
    sp_r = D.analyze(blade(36.0, z=bz), sj, 3.0, max_dist=20, field=fj, spin=((0, 0, 0), (0, 0, 1)), spin_steps=120)
    ok("휴티아 용기 틀 vs 도는 칼날: 정확값(OCC) ≤ 멈춘 칼날 · 삼각망 값과 0.3 안", sp_r["min_exact"] <= bl_r["min_exact"] + 1e-6
       and abs(sp_r["min_exact"] - sp_r["min_mesh"]) < 0.3, f"{sp_r['lines'][0]} · 삼각망 {sp_r['min_mesh']:.3f}")
    D.render_png(sp_r, os.path.join(OUT, "real_jar_body_spin.png"), ref=sj, view=(0.2, -1, 1.4))
except ImportError as e:
    print("건너뜀 — 휴티아 src 가 길에 없음:", e)
except Exception as e:
    ok("휴티아 믹서기 용기 틀 vs 칼날", False, repr(e)[:200])

print(f"\n자체 시험 {sum(res)}/{len(res)} · {time.time() - t_all:.1f}초")
sys.exit(0 if all(res) else 1)
