"""hutia_blender_jar 자체 시험 — 0.6 · 1.0 · 1.5L 용기가 한 틀로 만들어지고, 용량 · 간섭 · 식이 맞는지."""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cadquery as cq
import hutia_model as M
import hutia_library as L
import hutia_blender_jar as J

R = []


def ok(n, c, info=""):
    R.append(bool(c)); print(("통과 " if c else "실패 ") + n + (f" — {info}" if info else ""), flush=True)


def t(n, fn):
    try:
        fn()
    except Exception as e:
        import traceback; traceback.print_exc(); ok(n, False, repr(e))


J.install(); J.install()
ok("① 설치 두 번 — 작업 3종 · 식 jar_h · 틀 「믹서기 용기」", all(k in M.FEATURES for k in ("jar_body", "jar_lid", "jar_cap"))
   and "jar_h" in M._FUNCS and L.get("믹서기 용기")["name"] == "믹서기 용기" and L.get("블렌더 용기")["name"] == "믹서기 용기"
   and sum(1 for x in L.TEMPLATES if x["name"] == "믹서기 용기") == 1)

H15 = J.jar_height(1.5, 45, 62, 3.5, 2.3, 3.0, 4.0, 0.85)
ok("② 용량 ↔ 높이 거꾸로 맞음(1.5L)", abs(J.capacity(H15, 45, 62, 3.5, 2.3, 3.0, 4.0, 0.85) - 1.5) < 1e-4, f"높이 {H15:.1f}mm")


def build(cap):
    d = L.make("믹서기 용기", 용량=cap)
    env, errs = M.eval_params(d)
    out = {}
    for p in d["parts"]:
        s, e, _ = M.rebuild(p, env=env)
        out[p["name"]] = (s, e)
    return d, env, out


RES = {}
for cap in (0.6, 1.0, 1.5):
    def one(cap=cap):
        t0 = time.time()
        d, env, out = build(cap)
        body, eb = out["용기"]; lid, el = out["뚜껑"]; cp, ec = out["계량 캡"]
        ok(f"③ {cap}L 세 부품 오류 없이", not eb and not el and not ec and body is not None and lid is not None and cp is not None, f"{eb}{el}{ec}")
        b = body.val(); l = lid.val(); c = cp.val()
        ok(f"④ {cap}L 몸통 · 뚜껑 · 캡 올바른 입체 · 몸통 한 덩어리(손잡이 붙음)",
           b.isValid() and l.isValid() and c.isValid() and len(body.solids().vals()) == 1)
        # 용량: 바깥 모양(속 채움) − 몸통 → 바닥부터 최대 눈금까지
        p = {k: env[k] for k in J.SHAPE_KEYS}; p.update({k: v for k, v in J.DEF_BODY.items() if k not in p})
        H = env["jar_hh"]; zf = p["floor_t"] + (H - p["floor_t"]) * p["fill"]
        full = J._loft(J._body_rows(H, p))
        cav = full.cut(b).intersect(cq.Solid.makeBox(400, 400, zf - p["floor_t"], cq.Vector(-200, -200, p["floor_t"])))
        v = cav.Volume() / 1e6
        ok(f"⑤ {cap}L 실제 안쪽 부피(최대 눈금까지) ±2%", abs(v / cap - 1) < 0.02, f"{v:.3f}L · 높이 {H:.0f}mm · 폭 {2 * p['top_a']:.0f}mm")
        ok(f"⑥ {cap}L 간섭 없음(몸통-뚜껑 · 뚜껑-캡)", b.intersect(l).Volume() < 1.0 and l.intersect(c).Volume() < 1.0,
           f"{b.intersect(l).Volume():.2f} · {l.intersect(c).Volume():.2f} mm³")
        RES[cap] = (H, b.Volume(), time.time() - t0)
        print(f"   {cap}L {time.time() - t0:.1f}s", flush=True)
    t(f"{cap}L", one)

if len(RES) == 3:
    hs = [RES[c][0] for c in (0.6, 1.0, 1.5)]
    ok("⑦ 용량이 크면 높이도 큼", hs[0] < hs[1] < hs[2], " < ".join(f"{h:.0f}" for h in hs))


def change():
    d = L.make("믹서기 용기", 용량=1.0)
    h1 = M.eval_params(d)[0]["jar_hh"]
    for r in d["params"]:
        if r["name"] == "cap":
            r["expr"] = "1.2"
    h2 = M.eval_params(d)[0]["jar_hh"]
    ok("⑧ 파라미터 표에서 용량만 바꾸면 높이 · 폭이 따라감", h2 > h1, f"{h1:.1f} → {h2:.1f}mm")
t("⑧", change)


def wrong():
    try:
        L.make("믹서기 용기", 용량=5)
        ok("⑨ 범위 밖 용량(5L) 걸러냄", False)
    except ValueError as e:
        ok("⑨ 범위 밖 용량(5L) 걸러냄", "범위" in str(e), str(e))
t("⑨", wrong)


def save():
    import tempfile
    d = L.make("믹서기 용기", 용량=0.6)
    pth = os.path.join(tempfile.mkdtemp(), "jar.hutia"); M.save(d, pth); d2 = M.load(pth)
    ok("⑩ 저장 · 읽기 뒤 같은 높이", abs(M.eval_params(d2)[0]["jar_hh"] - M.eval_params(d)[0]["jar_hh"]) < 1e-9)
t("⑩", save)

print(f"\n결과 {sum(R)}/{len(R)}")
sys.exit(0 if all(R) else 1)
