# 7차 시험 · 김호철 2026-12-10 — 처음 전체 간섭 빠른 판정(hutia_asm_perf.mesh_gap · hutia_asm_ext.fast_pair) · 처음 열기 진행 표시
#   1 삼각망 틈: 상자 두 개 0.2 mm 틈 → 0.2(±0.02) · 맞닿음 0 · 1 mm 파고듦 → 깊이 약 1(±0.15)
#   2 돌린 부품도 같은 값(Z 30°)
#   3 fast_pair: 먼 짝 「간섭 없음(삼각망 기준)」 · 면 적은 짝 정밀 · 면 많은 짝(EXACT_FACES=0 으로) 삼각망 · 통째로 든 부품 겹침
#   4 정밀(pair_gap)과 같은 종류 — 틈 부족 · 맞닿음 · 겹침
#   5 처음 열기 진행 표시: 캐시 없는 STEP 을 읽으면 「처음 열기 — 캐시 만드는 중 n/전체」, 캐시가 있으면 안 뜸
import os, sys, tempfile, shutil
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
import hutia_model as M
import hutia_asm_perf as PF
import hutia_asm_ext as X

ok = 0; bad = 0


def check(name, cond, info=""):
    global ok, bad
    print(("OK   " if cond else "FAIL ") + name + (f"  ({info})" if info else ""), flush=True)
    ok += bool(cond); bad += (not cond)


def pl(x=0.0, y=0.0, z=0.0, rz=0.0):
    return {"x": x, "y": y, "z": z, "rz": rz}


A_ = cq.Workplane().box(20, 20, 20)          # 가운데 0, ±10
B_ = cq.Workplane().box(20, 20, 20)
# 1
d, g = PF.mesh_gap(A_, pl(), B_, pl(x=20.2)); check("틈 0.2", d == 0 and g is not None and abs(g - 0.2) < 0.02, f"{d} {g}")
d, g = PF.mesh_gap(A_, pl(), B_, pl(x=20.0)); check("맞닿음 0", d == 0 and g is not None and g < PF.MESH_CONTACT, f"{d} {g}")
d, g = PF.mesh_gap(A_, pl(), B_, pl(x=19.0)); check("파고듦 1 mm", abs(d - 1.0) < 0.15, f"{d} {g}")
d, g = PF.mesh_gap(A_, pl(), B_, pl(x=25.0)); check("먼 짝 틈 5 → near 밖", d == 0 and g is None, f"{d} {g}")
# 2
C_ = cq.Workplane().cylinder(20, 5)           # 반지름 5
d, g = PF.mesh_gap(A_, pl(), C_, pl(x=15.3, rz=30)); check("원기둥 돌려도 틈 0.3", d == 0 and g is not None and abs(g - 0.3) < 0.03, f"{d} {g}")
d, g = PF.mesh_gap(A_, pl(), C_, pl(x=14.5, rz=30)); check("원기둥 파고듦 0.5", abs(d - 0.5) < 0.1, f"{d} {g}")


def doc_of(items):
    dd = M.new_doc(); dd["parts"] = []; built = []
    for name, s, p in items:
        q = M.new_part(name); q["placement"].update(p); dd["parts"].append(q); built.append((s, {}, {}))
    return dd, built


def fp(items, min_gap=0.3):
    dd, built = doc_of(items)
    S = X._solids(dd, built); B = {i: X._wbox(dd, built, i) for i in range(len(items))}
    return X.fast_pair(dd, built, S, B, 0, 1, min_gap)


# 3
r = fp([("a", A_, pl()), ("b", B_, pl(x=22))]); check("먼 짝 거름", r["kind"] == X.NO_HIT and r["method"] == "삼각망", str(r))
r = fp([("a", A_, pl()), ("b", B_, pl(x=20.1))]); check("면 적은 짝 정밀 틈 부족", r["kind"] == "틈 부족" and r["method"] == "정밀" and abs(r["gap"] - 0.1) < 1e-3, str(r))
r = fp([("a", A_, pl()), ("b", B_, pl(x=19.0))]); check("면 적은 짝 정밀 겹침 부피", r["kind"] == "겹침" and abs(r["vol"] - 400) < 1, str(r))
in_ = cq.Workplane().box(4, 4, 4)
r = fp([("a", A_, pl()), ("b", in_, pl())]); check("통째로 든 부품 겹침", r["kind"] == "겹침" and abs(r["vol"] - 64) < 0.5, str(r))
old = PF.EXACT_FACES; PF.EXACT_FACES = 0
try:
    r = fp([("a", A_, pl()), ("b", B_, pl(x=19.0))]); check("면 많은 짝 → 깊이 약(삼각망)", r["kind"] == "겹침" and r["method"] == "삼각망" and "깊이 약" in r.get("note", ""), str(r))
    r = fp([("a", A_, pl()), ("b", B_, pl(x=20.1))]); check("면 많은 짝 틈 부족(삼각망)", r["kind"] == "틈 부족" and abs(r["gap"] - 0.1) < 0.02, str(r))
    r = fp([("a", A_, pl()), ("b", B_, pl(x=20.0))]); check("면 많은 짝 맞닿음(삼각망)", r["kind"] == "맞닿음", str(r))
    r = fp([("a", A_, pl()), ("b", B_, pl(x=20.6))]); check("면 많은 짝 틈 충분", r["kind"] in ("틈 충분", X.NO_HIT), str(r))
finally:
    PF.EXACT_FACES = old
# 4 clearance 한 번에(정밀과 같은 종류)
dd, built = doc_of([("a", A_, pl()), ("b", B_, pl(x=19.0)), ("c", B_, pl(y=20.1)), ("d", B_, pl(y=-20.0)), ("e", B_, pl(z=40))])
rows = X.clearance(dd, built, min_gap=0.3); kinds = {(r["a"], r["b"]): r["kind"] for r in rows}
check("clearance 겹침 · 틈 부족 · 맞닿음", kinds.get(("a", "b")) == "겹침" and kinds.get(("a", "c")) == "틈 부족" and kinds.get(("a", "d")) == "맞닿음", str(kinds))
# 5 처음 열기 진행 표시
tmp = tempfile.mkdtemp()
try:
    stp = os.path.join(tmp, "p1.step"); cq.exporters.export(cq.Workplane().box(3, 4, 5), stp)

    class SB:
        def __init__(self): self.m = []
        def showMessage(self, s): self.m.append(s)
        def repaint(self): pass

    class App:
        def __init__(self): self.sb = SB(); self.doc = {"parts": [{"name": "p1", "features": [{"type": "step", "path": stp}]}]}
        def statusBar(self): return self.sb
    app = App(); PF._open_progress(app)
    M.read_step(stp)
    check("캐시 없는 STEP → 진행 표시", any(m.startswith("처음 열기 — 캐시 만드는 중 1/1") for m in app.sb.m), str(app.sb.m))
    M._STEP_MEM.clear(); app.doc = {"parts": list(app.doc["parts"])}; app.sb.m.clear()
    M.read_step(stp)
    check("캐시 있으면 안 뜸", not app.sb.m, str(app.sb.m))
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print(f"결과: {ok}개 통과 · {bad}개 실패")
sys.exit(1 if bad else 0)
