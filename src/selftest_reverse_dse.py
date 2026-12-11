# 역설계(DSE · QSR) 시험 — 답을 아는 모양으로: 정리 · 단면 인식 · 곡면 맞춤 · 조각 맞춤 · 면 만들기 · 다시 짜기 · 병렬
import sys, os, math, tempfile; sys.path.insert(0, "src")
import numpy as np, cadquery as cq
import hutia_reverse_dse as D
ok = bad = 0
rng = np.random.default_rng(7)


def chk(n, c, i=""):
    global ok, bad
    print(("OK  " if c else "FAIL"), n, i); ok += bool(c); bad += (not c)


def vol(p, t):
    a, b, c = p[t[:, 0]], p[t[:, 1]], p[t[:, 2]]
    return float((a * np.cross(b, c)).sum() / 6)


# ── STL ──
box = cq.Workplane().box(40, 30, 20).edges("|Z").fillet(5).val()
import hutia_thickness as TH
p, t = D.mesh_of(box, 0.02); p, t = TH.subdivide(p, t, 1.5)
f = os.path.join(tempfile.gettempdir(), "hutia_rev_t.stl"); D.write_stl(f, p, t)
p2, t2 = D.read_stl(f)
chk("STL 쓰기 · 읽기(점 붙이기)", len(t2) == len(t) and abs(vol(p2, t2) - box.Volume()) / box.Volume() < 0.01, f"{len(p2)}점 부피 {vol(p2, t2):.0f}/{box.Volume():.0f}")
chk("닫힌 모양은 구멍 0", len(D.boundary_loops(t2)) == 0)

# ── 점군 ──
P = np.c_[rng.uniform(0, 50, 4000), rng.uniform(0, 50, 4000), rng.normal(0, 0.01, 4000)]
O = np.c_[rng.uniform(0, 50, 60), rng.uniform(0, 50, 60), rng.uniform(3, 10, 60)]
Q, n_out = D.cloud_denoise(np.vstack([P, O]))
chk("점군 이상점 빼기", n_out >= 55 and (np.abs(Q[:, 2]) < 0.1).mean() > 0.995 and len(Q) > 3900, f"뺀 {n_out} · 남은 {len(Q)}")
R = D.cloud_decimate(P + [0, 0, 1], 2.0)
chk("점군 줄이기(2mm 칸)", 500 < len(R) < 700, f"{len(P)} → {len(R)}")

# ── 떠다니는 조각 · 구멍 ──
junk_p = rng.uniform(60, 70, (30, 3)); junk_t = np.arange(30).reshape(-1, 3) + len(p2)
pj, tj = np.vstack([p2, junk_p]), np.vstack([t2, junk_t])
C = pj[tj].mean(1)
hole = (np.linalg.norm(C[:, :2] - [5, 0], axis=1) < 4) & (C[:, 2] > 9.9)          # 윗면에 구멍 하나
hole2 = (np.linalg.norm(C[:, [0, 2]] - [0, 0], axis=1) < 3) & (C[:, 1] < -14.9)    # 옆면에 구멍 하나
th = tj[~(hole | hole2)]
pc, tc, rep = D.clean(pj, th, denoise=0)
chk("떠다니는 조각 빼기", rep["islands"] == 10, D.clean_text(rep))
chk("구멍 2개 → 0", rep["holes_in"] == 2 and rep["holes_out"] == 0)
chk("메운 뒤 부피(닫힘 · 감김 맞음)", abs(vol(pc, tc) - box.Volume()) / box.Volume() < 0.005, f"{vol(pc, tc):.0f}")

# ── 잡음 빼기 · 줄이기 ──
cyl = cq.Workplane().circle(10).extrude(30).val()
pcy, tcy = D.mesh_of(cyl, 0.01); pcy, tcy = D.weld(*TH.subdivide(pcy, tcy, 1.0), 1e-5)
side = (np.abs(pcy[:, 2]) > 0.5) & (np.abs(pcy[:, 2] - 30) > 0.5)
noisy = pcy + rng.normal(0, 0.05, pcy.shape)
e0 = np.abs(np.hypot(noisy[side, 0], noisy[side, 1]) - 10).mean()
dn = D.denoise_mesh(noisy, tcy)
e1 = np.abs(np.hypot(dn[side, 0], dn[side, 1]) - 10).mean()
top = np.abs(pcy[:, 2] - 30) < 1e-6
chk("잡음 빼기(원통 옆면 평균 오차 절반 아래)", e1 < e0 * 0.5, f"{e0:.4f} → {e1:.4f} mm")
chk("잡음 빼기가 모서리를 안 깎음(윗면 높이)", abs(np.median(dn[top, 2]) - 30) < 0.03, f"{np.median(dn[top, 2]):.3f}")
pd_, td_ = D.decimate(p2, t2, 0.3)
d = D.distance(D.fit_plane(pd_[np.abs(pd_[:, 2] - 10) < 1e-3]), pd_[np.abs(pd_[:, 2] - 10) < 1e-3]) if (np.abs(pd_[:, 2] - 10) < 1e-3).sum() > 3 else np.zeros(1)
chk("줄이기(30%) · 부피 지킴", len(td_) <= 0.32 * len(t2) and abs(vol(pd_, td_) - box.Volume()) / box.Volume() < 0.01, f"{len(t2)} → {len(td_)}")

# ── 단면 ──
part = (cq.Workplane().box(60, 40, 10).edges("|Z").fillet(6).faces(">Z").workplane()
        .hole(12).faces(">Z").workplane().center(20, 0).hole(5)).val()
pp, tp = D.mesh_of(part, 0.005)
sk, ents, polys, fr = D.sections_to_sketch(pp, tp, (0, 0, 0), (0, 0, 1), tol=0.02)
txt = D.sketch_text(ents)
c = {k: sum(1 for E in ents for e in E if e[0] == k) for k in ("line", "arc", "circle")}
rs = sorted(round(e[2], 2) for E in ents for e in E if e[0] in ("arc", "circle"))
chk("단면 고리 3개(바깥 · 구멍 2)", len(ents) == 3, txt)
chk("바깥 = 선 4 · 호 4(R6)", c["line"] == 4 and c["arc"] == 4 and all(abs(r - 6) < 0.02 for r in rs if r > 5.5), txt)
chk("구멍 = 원 R6 · R2.5", c["circle"] == 2 and any(abs(r - 2.5) < 0.02 for r in rs), str(rs))
chk("스케치로 받음(바깥 끝점 공유: 점 8 + 중심 4 + 원 2)", len(sk.lines) == 4 and len(sk.arcs) == 4 and len(sk.circles) == 6 and len(sk.pts) == 14, f"점 {len(sk.pts)}")
ap = D.auto_planes(*D.mesh_of(cyl, 0.05), n=3)
chk("자를 평면 자동(원통 축 = Z)", abs(abs(ap[0][1][2]) - 1) < 1e-3 and len(ap) == 4)

# ── 곡면 맞춤 ──
def cyl_pts(r, axis, base, n=3000, h=40, noise=0.01, span=2 * math.pi):
    a = np.asarray(axis, float); a /= np.linalg.norm(a); u, v = D._perp(a)
    th = rng.uniform(0, span, n); z = rng.uniform(0, h, n)
    N = np.outer(np.cos(th), u) + np.outer(np.sin(th), v)
    return np.asarray(base) + np.outer(z, a) + r * N + rng.normal(0, noise, (n, 3)), N


Pc, Nc = cyl_pts(7.5, (0.2, 0.3, 1), (3, -2, 5))
m = D.fit(Pc, Nc)
chk("자동 → 원통 R7.5(기울어진 축)", m["kind"] == "cylinder" and abs(m["r"] - 7.5) < 0.005 and abs(abs(m["axis"] @ (np.array([0.2, 0.3, 1]) / np.linalg.norm([0.2, 0.3, 1]))) - 1) < 1e-4, D.model_text(m))
Pc2, Nc2 = cyl_pts(20, (1, 0, 0), (0, 0, 0), span=math.radians(70))
m = D.fit(Pc2, Nc2)
chk("70° 만 있는 원통 조각도 원통", m["kind"] == "cylinder" and abs(m["r"] - 20) < 0.02, D.model_text(m))
Pp = np.c_[rng.uniform(-20, 20, 2000), rng.uniform(-20, 20, 2000), rng.normal(0, 0.01, 2000)] @ np.linalg.qr(rng.normal(size=(3, 3)))[0]
m = D.fit(Pp, np.tile(D.fit_plane(Pp)["normal"], (len(Pp), 1)))
chk("자동 → 평면", m["kind"] == "plane" and m["rms"] < 0.012, D.model_text(m))
u_ = rng.normal(size=(3000, 3)); u_ /= np.linalg.norm(u_, axis=1, keepdims=True); u_ = u_[u_[:, 2] > 0]
m = D.fit(np.array([1, 2, 3]) + 12 * u_ + rng.normal(0, 0.01, u_.shape), u_)
chk("자동 → 구 R12", m["kind"] == "sphere" and abs(m["r"] - 12) < 0.01, D.model_text(m))
th = rng.uniform(0, 2 * math.pi, 3000); z = rng.uniform(5, 30, 3000); hf = math.radians(12)
Pk = np.c_[z * math.tan(hf) * np.cos(th), z * math.tan(hf) * np.sin(th), z] + rng.normal(0, 0.01, (3000, 3))
Nk = np.c_[np.cos(th) * math.cos(hf), np.sin(th) * math.cos(hf), -math.sin(hf) * np.ones(3000)]
m = D.fit(Pk, Nk)
chk("자동 → 원뿔 반각 12°(꼭지 원점)", m["kind"] == "cone" and abs(math.degrees(m["half"]) - 12) < 0.05 and np.linalg.norm(m["apex"]) < 0.1, D.model_text(m))
X = rng.uniform(-15, 15, (4000, 2)); Zs = 0.02 * X[:, 0] ** 2 - 0.01 * X[:, 1] ** 2 + 0.3 * np.sin(X[:, 0] / 4)
Pf = np.c_[X, Zs + rng.normal(0, 0.005, 4000)]
gx = 0.04 * X[:, 0] + 0.3 / 4 * np.cos(X[:, 0] / 4); gy = -0.02 * X[:, 1]
Nf = np.c_[-gx, -gy, np.ones(4000)]; Nf /= np.linalg.norm(Nf, axis=1, keepdims=True)
m = D.fit(Pf, Nf)
chk("자동 → 자유곡면(안장 + 물결)", m["kind"] == "freeform" and m["rms"] < 0.01, D.model_text(m))
for mm, PP in ((D.fit(Pc, Nc), Pc), (D.fit(Pf, Nf), Pf), (D.fit(Pk, Nk), Pk)):
    fc = D.to_face(mm, PP)
    q = PP[::50]
    dd = [cq.Vertex.makeVertex(*x).distance(fc) for x in q]
    chk(f"면 만들기({mm['kind']}) — 점과 면 거리", fc.isValid() and max(dd) < 0.06, f"최대 {max(dd):.4f} · 넓이 {fc.Area():.0f}")

# ── 조각 나누기 + 맞춤(QSR) ──
shp = (cq.Workplane().box(50, 30, 12).faces(">Z").workplane().circle(8).extrude(15)
       .faces(">Z").workplane().hole(6).edges("|Z").fillet(3)).val()
ps, ts = D.mesh_of(shp, 0.005)
pat = D.fit_patches(ps, ts, tol=0.01)
pr, tr = D.mesh_of(shp, 0.001); pr, tr = TH.subdivide(pr, tr, 1.0)   # 다른 촘촘한 점으로 잰다
dv = D.deviation(pat, ps, ts, pr)
kinds = {m["kind"] for _, m in pat}
chk("조각 맞춤: 평면 · 원통이 나옴", {"plane", "cylinder"} <= kinds, D.patches_text(pat))
chk("조각 맞춤: 원본 대비 최대 0.02 · 평균 0.005 안", dv.max() < 0.02 and dv.mean() < 0.005, D.dev_text(dv))
png = os.path.join(tempfile.gettempdir(), "hutia_rev_dev.png")
D.devmap_png(pr, tr, dv, png, vmax=0.02, title="selftest")
chk("색 지도 그림", os.path.getsize(png) > 10000)


# ── 고르게 다시 짜기(remesh) · 해석 미분 · 병렬 (곽두팔 msg_9ed75aae 2026-12-11) ──
import time
cyl = cq.Workplane().circle(8.45).extrude(36).val()
pc_, tc_ = D.mesh_of(cyl, 0.01, 0.1)                  # CAD 식: 옆면이 길이 36mm 가는 띠
pn_ = pc_ + rng.normal(0, 0.01, pc_.shape)
e_ = np.linalg.norm(pn_[tc_[:, [1, 2, 0]]] - pn_[tc_], axis=2)
pm, tm = D.remesh(pn_, tc_, 0.4)
em = np.linalg.norm(pm[tm[:, [1, 2, 0]]] - pm[tm], axis=2)
chk("다시 짜기: 가장 긴 변 36mm → 0.8 안 · 중간 0.4 안팎", e_.max() > 30 and em.max() < 0.8 and 0.3 < np.median(em) < 0.5,
    f"{e_.max():.1f} → 최대 {em.max():.2f} · 중간 {np.median(em):.2f}")
chk("다시 짜기: 닫힌 메시 · 한 덩어리", len(D.boundary_loops(tm)) == 0 and D.components(tm, len(pm)).max() == 0)
chk("다시 짜기: 부피 0.5% 안", abs(vol(pm, tm) - cyl.Volume()) / cyl.Volume() < 0.005, f"{vol(pm, tm):.0f}/{cyl.Volume():.0f}")
pm = D.denoise_mesh(pm, tm, iters=4)
pat_ = D.fit_patches(pm, tm, tol=0.03)
side = [m for T, m in pat_ if m["kind"] == "cylinder"]
chk("다시 짠 잡음 원통 → 원통 1장 R8.45(±0.02)", len(side) == 1 and abs(side[0]["r"] - 8.45) < 0.02, D.patches_text(pat_))
th = rng.uniform(0, 2 * np.pi, 600); z = rng.uniform(0, 20, 600)
P = np.c_[(2 + 0.3 * z) * np.cos(th), (2 + 0.3 * z) * np.sin(th), z]
mc = D.fit_cone(P, np.c_[np.cos(th), np.sin(th), -0.3 * np.ones_like(z)])
chk("원뿔 맞춤(해석 미분) 반각 atan 0.3", abs(mc["half"] - math.atan(0.3)) < 1e-4, f"{math.degrees(mc['half']):.4f}°")
t0 = time.time(); a1 = D.fit_patches(ps, ts, tol=0.01); t1 = time.time() - t0
t0 = time.time(); a2 = D.fit_patches_par(ps, ts, tol=0.01, min_par=0, workers=4); t2 = time.time() - t0
d2 = D.deviation(a2, ps, ts, pr)
chk("병렬 맞춤: 결과 같은 꼴 · 원본 대비 최대 0.02", sorted(m["kind"] for _, m in a1) == sorted(m["kind"] for _, m in a2) and d2.max() < 0.02,
    f"{D.patches_text(a2)} · {t1:.1f}초 / 병렬 {t2:.1f}초 · {D.dev_text(d2)}")
cov = np.zeros(len(ts), int)
for T, _ in a2:
    cov[T] += 1
chk("병렬 맞춤: 삼각형마다 조각 하나", (cov == 1).all())

print(f"\n{ok}/{ok + bad} 통과")
sys.exit(1 if bad else 0)
