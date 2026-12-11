# H410 스크류 축(p41) 역설계 시험 — 원본 BREP → 스캔처럼 망친 STL(잡음 σ · 떠다니는 조각 · 구멍) → 정리 → 단면 → 곡면 맞춤
# → 원본(촘촘한 점)과 최대 · 평균 차이. 그림: docs/rev/
import sys, os, time, json; sys.path.insert(0, "src")
import numpy as np, cadquery as cq
import hutia_reverse_dse as D, hutia_thickness as TH

REF = sys.argv[1] if len(sys.argv) > 1 else r"C:/Users/USER/OneDrive - 휴롬/HuromHub/다까무라이자쓰_제미나이/work/h410/ref/p41_screw_shaft.brep"
OUT = "docs/rev"; os.makedirs(OUT, exist_ok=True)
SIG, TOL, H = float(os.environ.get("REV_SIG", "0")), 0.03, float(os.environ.get("REV_H", "1.0"))
rng = np.random.default_rng(41)
t0 = time.time(); L = []


def log(s):
    print(f"[{time.time() - t0:.0f}s] {s}", flush=True); L.append(s)


shp = cq.Shape.importBrep(REF)
p, t = D.mesh_of(shp, H * 0.01, 0.1); p, t = D.weld(p, t, 1e-3)   # 면끼리 이음매(1e-5 로는 안 붙는 곳) 붙이기
log(f"원본: 면 {len(shp.Faces())} · 메시 삼각형 {len(t)}")
# 스캔처럼 망치기
noisy = p + rng.normal(0, SIG, p.shape)
C = noisy[t].mean(1); hole = np.zeros(len(t), bool)
for c in p[rng.choice(len(p), 3, replace=False)]:
    hole |= np.linalg.norm(C - c, axis=1) < 1.2
junk = rng.uniform(shp.BoundingBox().xmin - 8, shp.BoundingBox().xmax + 8, (60, 3)) + [0, 0, 250]
tj = np.arange(60).reshape(-1, 3) + len(noisy)
stl = os.path.join(OUT, f"p41_scan_s{SIG:g}.stl")
D.write_stl(stl, np.vstack([noisy, junk]), np.vstack([t[~hole], tj]))
sp_, st_ = D.read_stl(stl)
log(f"망친 STL: 잡음 σ{SIG} · 구멍 {len([l for l in D.boundary_loops(st_) if len(l) <= 400])} · 떠다니는 조각 20 → {stl}")

# 1 정리
pc, tc, rep = D.clean(sp_, st_, denoise=8 if SIG > 0 else 0, log=log)   # 잡음 없으면 다듬지 않는다
# 2 단면
ap = D.auto_planes(pc, tc, n=3)
o, n = ap[1]
sk, ents, polys, fr = D.sections_to_sketch(pc, tc, o, n, tol=0.06)
log("축에 수직 " + D.sketch_text(ents))
D.section_png(polys, ents, os.path.join(OUT, "rev1_section_perp.png"), "H410 p41 section (perpendicular to axis)")
o2, n2 = ap[-1]
sk2, ents2, polys2, _ = D.sections_to_sketch(pc, tc, o2, n2, tol=0.06)
log("축을 지나는 " + D.sketch_text(ents2) + f" · 스케치 선 {len(sk2.lines)} · 호 {len(sk2.arcs)}")
D.section_png(polys2, ents2, os.path.join(OUT, "rev2_section_axial.png"), "H410 p41 section (through axis)")
# 3 곡면 맞춤
t1 = time.time()
pat = D.fit_patches(pc, tc, tol=TOL, log=log)
log(f"맞춤 {time.time() - t1:.1f}초")
if os.environ.get("REV_MERGE", "1") == "1":     # 평면 띠 → 원통(김춘배 merge_strips)
    t1 = time.time()
    pat = D.merge_strip_cylinders(pc, tc, pat, tol=float(os.environ.get("REV_MTOL", "0.05")), log=log)
    log(D.patches_text(pat) + f" · 합치기 {time.time() - t1:.1f}초")
# 4 원본과 차이
pr, tr = D.mesh_of(shp, 0.003)
dv = D.deviation(pat, pc, tc, pr)
log("맞춘 곡면 ↔ 원본 " + D.dev_text(dv, 0.05))
d_in = D.deviation(pat, pc, tc, noisy[np.setdiff1d(np.arange(len(p)), np.unique(t[hole]))][::3])
log("맞춘 곡면 ↔ 망친 STL 점 " + D.dev_text(d_in, 0.05))
D.devmap_png(pr, tr, dv, os.path.join(OUT, f"rev3_devmap_s{SIG:g}.png"), vmax=0.1, view=(35, 20),
             title=f"H410 p41 fitted vs original  max {dv.max():.3f}  mean {dv.mean():.4f} mm")
D.devmap_png(pr, tr, dv, os.path.join(OUT, f"rev4_devmap_back_s{SIG:g}.png"), vmax=0.1, view=(215, -20),
             title=f"back view  max {dv.max():.3f}  mean {dv.mean():.4f} mm")
# 맞춘 곡면 몇 장을 실제 면으로(곡면 설계에 넣는 길)
fn = D.tri_normals(pc, tc); fn /= np.linalg.norm(fn, axis=1, keepdims=True)
nf = ok = 0
for T, m in pat:
    if len(T) < 20:
        continue
    nf += 1
    try:
        ok += D.to_face(m, D._tri_samples(pc, tc[T], fn[T])[0]).isValid()
    except Exception:
        pass
log(f"면 만들기: {ok}/{nf} 장 유효(삼각형 20개 넘는 조각)")
log(f"전체 {time.time() - t0:.1f}초")
json.dump({"max": float(dv.max()), "mean": float(dv.mean()), "rms": float(np.sqrt((dv ** 2).mean())),
           "p99": float(np.percentile(dv, 99)), "in005": float((dv <= 0.05).mean()), "patches": len(pat), "log": L},
          open(os.path.join(OUT, f"h410_p41_result_s{SIG:g}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
