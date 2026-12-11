# hutia_remesh_sharp 시험 (박철중 2026-12-11) — python selftest_remesh_sharp.py
import os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.environ.get("HUTIA_SRC", r"C:\hutia_run\hu-cad\src")
sys.path[:0] = [HERE, SRC]
import numpy as np
import cadquery as cq
import hutia_reverse_dse as D
import hutia_remesh_sharp as R

ok = 0; bad = []


def check(name, cond):
    global ok
    if cond:
        ok += 1
    else:
        bad.append(name)
    print(("통과 " if cond else "실패 ") + name, flush=True)


def case(shp, sig, h, seed=3):
    p, t = D.mesh_of(shp, 0.01, 0.1); p, t = D.weld(p, t, 1e-3)
    tp, tt = D.mesh_of(shp, 0.003, 0.05)
    noisy = p + np.random.default_rng(seed).normal(0, sig, p.shape)

    def dev(q, qt):
        a = np.linalg.norm(D.project_to(q, qt, tp) - tp, axis=1)
        b = np.linalg.norm(D.project_to(tp, tt, q) - q, axis=1)
        return max(a.max(), b.max()), np.r_[a, b].mean()
    p2, t2 = D.remesh(noisy, t, h)
    p3, n = R.sharpen(p2, t2, noisy, t, h)
    return dev(p2, t2), dev(p3, t2), n, (p2, t2, p3)


box = cq.Workplane().box(20, 12, 8).faces(">Z").workplane().rect(6, 4).cutBlind(-3).val()
(m0, a0), (m1, a1), n, _ = case(box, 0.01, 0.4)
print(f"  상자+포켓 σ0.01 h0.4: 최대 {m0:.3f}→{m1:.3f} · 평균 {a0:.4f}→{a1:.4f} · 옮김 {n}")
check("상자: 모서리 점을 옮김", n > 200)
check("상자: 최대 어긋남이 반 넘게 줄어듦", m1 < 0.5 * m0)
check("상자: 평균도 나빠지지 않음", a1 <= a0 + 1e-4)

(m0, a0), (m1, a1), n, _ = case(box, 0.0, 0.4)
check(f"잡음 없음: 최대 {m0:.3f}→{m1:.3f}", m1 < 0.5 * m0)

cyl = cq.Workplane().circle(8).extrude(15).val()
(m0, a0), (m1, a1), n, (p2, t2, p3) = case(cyl, 0.01, 0.4)
print(f"  원통 σ0.01 h0.4: 최대 {m0:.3f}→{m1:.3f} · 평균 {a0:.4f}→{a1:.4f} · 옮김 {n}")
check("원통: 둥근 옆면은 건드리지 않음(윗 · 아랫 테두리만)", m1 <= m0 + 0.01 and a1 <= a0 + 1e-4)
check("원통: 테두리 날이 살아남", m1 < m0)

fil = cq.Workplane().box(20, 12, 8).edges("|Z").fillet(3).val()
(m0, a0), (m1, a1), n, _ = case(fil, 0.01, 0.4)
print(f"  필렛 R3 상자: 최대 {m0:.3f}→{m1:.3f} · 평균 {a0:.4f}→{a1:.4f}")
check("필렛(R3 > h) 은 둥근 채로(나빠지지 않음)", m1 <= m0 + 0.01 and a1 <= a0 + 2e-4)

thin = cq.Workplane().box(20, 12, 0.6).val()
(m0, a0), (m1, a1), n, _ = case(thin, 0.01, 0.4)
print(f"  얇은 판 0.6: 최대 {m0:.3f}→{m1:.3f}")
check("얇은 판(두께 < 2h)에서도 나빠지지 않음", m1 <= m0 + 0.01)

_, _, _, (p2, t2, p3) = case(box, 0.01, 0.4)
check("삼각형 · 점 수 그대로(점만 옮김)", p3.shape == p2.shape)

f0, c0 = D.remesh, D.clean
R.install()
check("install: D.clean 이 모서리 살리기판 · D.remesh 는 그대로", D.clean is not c0 and D.remesh is f0 and "모서리 살리기" in (D.clean.__doc__ or ""))
p, t = D.mesh_of(box, 0.01, 0.1); p, t = D.weld(p, t, 1e-3)
a = D.clean(p, t, denoise=0, remesh_h=0.4, sharp=True); b = D.clean(p, t, denoise=0, remesh_h=0.4, sharp=False); c = c0(p, t, denoise=0, remesh_h=0.4)
check("sharp=False 는 원래 clean 과 같음", np.allclose(b[0], c[0]) and np.array_equal(b[1], c[1]))
b2 = D.clean(p, t, denoise=0, remesh_h=0.4)
check("기본(sharp 안 줌)은 DEFAULT_ON 을 따름", np.allclose(b2[0], (a if R.DEFAULT_ON else c)[0]))
check("sharp=True 면 모서리 점을 옮김", a[0].shape == c[0].shape and not np.allclose(a[0], c[0]))
d0 = c0(p, t, denoise=0); d1 = D.clean(p, t, denoise=0, sharp=True)
check("remesh_h 없으면 그대로", np.allclose(d0[0], d1[0]))
check("clean 이 끝나면 D.remesh 원래대로", D.remesh is f0)
q, _ = R.sharpen(c[0], c[1], p, t, 0.4, max_edge=0.8)
E = c[1][:, [1, 2, 0]]
L0 = np.linalg.norm(c[0][E] - c[0][c[1]], axis=2).max(); L2 = np.linalg.norm(q[E] - q[c[1]], axis=2).max()
check(f"max_edge=0.8 주면 가장 긴 변이 0.8(또는 원래) 안 — {L0:.2f} → {L2:.2f}", L2 <= max(0.8, L0) + 1e-9)
# 모서리 이웃까지 재기(deviation_near): 두 평면 조각이 만나는 모서리 — 모서리 옆 점을 옆 조각에 붙여도 가까운 곡면으로
_P = np.array([[0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0], [0, 0, 0.0], [0, 10, 0], [0, 10, 10], [0, 0, 10]], float)
_T = np.array([[0, 1, 2], [0, 2, 3], [4, 6, 5], [4, 7, 6]])
_pat = [(np.array([0, 1]), {"kind": "plane", "normal": np.array([0, 0, 1.0]), "origin": np.zeros(3)}),
        (np.array([2, 3]), {"kind": "plane", "normal": np.array([1.0, 0, 0]), "origin": np.zeros(3)})]
try:
    _q = np.array([[0.3, 5, 0.0], [0.0, 5, 0.3]])   # 둘 다 곡면 위(거리 0)
    _dn = R.deviation_near(_pat, _P, _T, _q, k=4)
    check("deviation_near: 모서리 옆 점은 가까운 곡면으로(0)", np.allclose(_dn, 0, atol=1e-9))
except Exception as _e:
    check(f"deviation_near: 평면 조각 형식 다름({_e})", False)
check("기본 켜짐(DEFAULT_ON)", R.DEFAULT_ON is True)
R.uninstall()
check("uninstall: 원래대로", D.clean is c0 and D.remesh is f0)

print(f"\nselftest_remesh_sharp {ok}/{ok + len(bad)}" + (" 실패: " + ", ".join(bad) if bad else ""))
sys.exit(1 if bad else 0)
