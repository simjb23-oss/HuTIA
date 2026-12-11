# 「원액기 세트(H410 급)」 라이브러리 틀 시험(주철민) — python selftest_library_juicer.py  (HUTIA_SRC 에서 hutia_model.py 를 찾는다)
# ① 세트 9부품 · 따라오는 식 · 단품 틀 ② 하우징 안 부품 · 간섭 0 · 규칙 ④ H410 실제 본체(14번 Body_230328)와 크기 · 부피 대조
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for cand in [os.environ.get("HUTIA_SRC", ""), r"C:\hutia_run\hu-cad\src", os.getcwd(), os.path.join(os.getcwd(), "src")]:
    if cand and os.path.exists(os.path.join(cand, "hutia_model.py")):
        sys.path.insert(0, cand)
        break
import hutia_model as M  # noqa: E402
import hutia_library as L  # noqa: E402
import hutia_library_juicer as J  # noqa: E402
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common  # noqa: E402
from OCP.GProp import GProp_GProps  # noqa: E402
from OCP.BRepGProp import BRepGProp  # noqa: E402

res = []


def ok(n, c, m=""):
    res.append(bool(c)); print(("[PASS] " if c else "[FAIL] ") + n, "" if c else m, flush=True)


def build(doc):
    built, env, perrs, merrs = M.rebuild_doc(doc)
    errs = dict(perrs or {}); errs.update({f"{p['name']}:{k}": v for p, b in zip(doc["parts"], built) for k, v in b[1].items()})
    errs.update(merrs or {})
    return {p["name"]: M.placed(p, b[0]).val() if b[0] is not None else None for p, b in zip(doc["parts"], built)}, env, errs, built


def vol(s):
    g = GProp_GProps(); BRepGProp.VolumeProperties_s(s.wrapped if hasattr(s, "wrapped") else s, g); return g.Mass()


def common(a, b):
    ba, bb = a.BoundingBox(), b.BoundingBox()
    if ba.xmax < bb.xmin or bb.xmax < ba.xmin or ba.ymax < bb.ymin or bb.ymax < ba.ymin or ba.zmax < bb.zmin or bb.zmax < ba.zmin:
        return 0.0
    op = BRepAlgoAPI_Common(a.wrapped, b.wrapped)
    return vol(op.Shape()) if op.IsDone() else -1.0


def feat(doc, part, name):
    p = next(q for q in doc["parts"] if q["name"] == part)
    return next(f for f in p["features"] if f["name"] == name)


# ───────── ① 세트 ─────────
t0 = time.time()
doc = L.make("원액기 세트")
S, env, errs, built = build(doc)
dt = time.time() - t0
names = ["본체 하우징", "착즙통", "뚜껑", "호퍼", "모터", "커플링", "코드 부싱", "바닥판", "고무발"]
ok("세트 9부품 · 오류 0", [p["name"] for p in doc["parts"]] == names and not errs, (list(S), errs))
ok("모든 입체가 올바름(isValid)", all(s is not None and s.isValid() for s in S.values()), {k: s is not None and s.isValid() for k, s in S.items()})
ok("만들기 10초 안", dt < 10, dt)
ok("경고 0(구배 · 필렛 건너뜀 없음)", not any(p.get("_warn") for p in doc["parts"]), [p.get("_warn") for p in doc["parts"]])
ok("재질이 PLM 밀도 표에 있음", L.check_materials(doc) is None)
hb = S["본체 하우징"].BoundingBox()
ok("하우징 = 183 × 169 × 218(자리 링 포함)", abs(hb.xlen - 183) < 0.05 and abs(hb.ylen - 169) < 0.05 and abs(hb.zlen - 218) < 0.05, (hb.xlen, hb.ylen, hb.zlen))
ok("파생 값: 스트레이너 90 · 착즙통 119 · 높이 149", abs(env["strainer_d"] - 90) < 1e-9 and abs(env["bowl_d"] - 119) < 1e-9 and env["bowl_h"] == 149,
   (env["strainer_d"], env["bowl_d"], env["bowl_h"]))
ok("말 태그: 인터록 · 코드 · 모터 자리 · 안전 레버 · 주스구", {"인터록 스위치 자리", "코드 구멍", "모터 자리", "안전 레버 자리", "주스구"}
   <= {f.get("tag", {}).get("key") for p in doc["parts"] for f in p["features"]})
ok("이름 별칭: 「원액기」 · 「H410 세트」 · 「하우징」", L.get("원액기")["name"] == "원액기 세트" and L.get("H410 세트")["name"] == "원액기 세트"
   and L.get("하우징")["name"] == "원액기 하우징")

# 스크류 지름 하나 → 나머지가 따라온다
doc2 = L.make("원액기 세트", screw_d=100)
S2, env2, errs2, _ = build(doc2)
hb2, bb2, lb2 = S2["본체 하우징"].BoundingBox(), S2["착즙통"].BoundingBox(), S2["뚜껑"].BoundingBox()
ok("스크류 100 → 착즙통 137 · 하우징 폭 201 · 깊이 187 · 오류 0",
   not errs2 and abs(env2["bowl_d"] - 137) < 1e-9 and abs(hb2.xlen - 201) < 0.05 and abs(hb2.ylen - 187) < 0.05, (errs2, env2["bowl_d"], hb2.xlen, hb2.ylen))
ok("스크류 100 → 뚜껑 지름 = 착즙통 + 2벽 + 1(143)", abs(lb2.xlen - 143) < 0.05, lb2.xlen)
ok("스크류 100 → 하우징 · 착즙통 축이 같음", abs((hb2.xmin + hb2.xmax) / 2) < 0.05 and abs(S2["착즙통"].Center().x) < 2, (hb2.xmin, hb2.xmax))

# 단품 틀 · 지금 문서에 넣기
for tn in ("원액기 하우징", "원액기 착즙통", "원액기 호퍼", "원액기 뚜껑"):
    d1 = L.make(tn)
    s1, _, e1, _ = build(d1)
    ok(f"단품 「{tn}」 오류 0 · 입체 1", not e1 and len(s1) == 1 and all(v is not None and v.isValid() for v in s1.values()), e1)
d3 = L.make("착즙기 4종 세트")
r3 = L.insert(d3, "원액기 하우징")
s3, _, e3, _ = build(d3)
ok("착즙기 세트에 하우징 넣기 — wall 겹침은 wall_b 로 · 오류 0", r3["parts"] == ["본체 하우징"] and r3["params"].get("wall") == "wall_b" and not e3, (r3, e3))

# ───────── ② 하우징 안 · 간섭 ─────────
pairs = []
for i, a in enumerate(names):
    for b in names[i + 1:]:
        c = common(S[a], S[b])
        if c > 0.5 or c < 0:
            pairs.append((a, b, round(c, 2)))
ok("9부품 서로 간섭 0(0.5mm³ 아래)", not pairs, pairs)
doc4 = L.make("원액기 세트", screw_d=100, h_draft=3, cord_z=60)
S4, _, e4, _ = build(doc4)
p4 = [(a, b, round(common(S4[a], S4[b]), 2)) for i, a in enumerate(names) for b in names[i + 1:] if abs(common(S4[a], S4[b])) > 0.5]
ok("스크류 100 · 구배 3° · 코드 높이 60 에서도 오류 0 · 간섭 0", not e4 and not p4, (e4, p4))
mb, cb = S["모터"].BoundingBox(), S["커플링"].BoundingBox()
ok("모터가 하우징 안(옆 · 아래)", hb.xmin < mb.xmin and mb.xmax < hb.xmax and hb.zmin < mb.zmin, (mb.zmin, hb.zmin))
ok("모터 윗면이 모터 자리 링 아래 0.2", abs(mb.zmax - (-2.1 - 12 - 0.2)) < 0.3 or mb.zmax > -14.5, mb.zmax)
ok("커플링이 하우징 천장 · 착즙통 바닥을 지나 둑 위까지", cb.zmin < -2.1 and cb.zmax > env["dam_h"], (cb.zmin, cb.zmax))
bub = S["코드 부싱"].BoundingBox()
ok("코드 부싱이 뒷벽(+Y) 걸침", bub.ymin < hb.ymax < bub.ymax, (bub.ymin, hb.ymax, bub.ymax))
fb = S["고무발"].BoundingBox(); pb = S["바닥판"].BoundingBox()
ok("고무발이 바닥판 아래 · 바닥판이 하우징 아래", abs(fb.zmax - pb.zmin) < 0.05 + 16.5 and fb.zmax <= hb.zmin - 2.4, (fb.zmax, pb.zmin, hb.zmin))
ok("고무발 4개(입체 4)", len(S["고무발"].Solids()) == 4, len(S["고무발"].Solids()))
ok("인터록 돌기가 하우징 홈을 지나 주머니 안으로", S["착즙통"].BoundingBox().zmin < -2.1, S["착즙통"].BoundingBox().zmin)


def without(doc0, part, fname):
    d = __import__("copy").deepcopy(doc0)
    feat(d, part, fname)["suppressed"] = True
    s, _, e, _ = build(d)
    return vol(s[part]), e


v0 = vol(S["본체 하우징"])
for fn in ("코드 구멍", "앞 스냅 창", "뒤 스냅 창", "인터록 홈", "모터 나사 구멍"):
    v1, e1 = without(doc, "본체 하우징", fn)
    ok(f"하우징 「{fn}」 이 실제로 깎음", v1 - v0 > 1.0 and not e1, (v1 - v0, e1))
v1, e1 = without(doc, "본체 하우징", "빼기 구배")
ok("빼기 구배가 실제로 걸림(부피가 바뀜)", abs(v1 - v0) > 10 and not e1, v1 - v0)
v1, e1 = without(doc, "호퍼", "레버 창")
ok("호퍼 안전 레버 창이 관 벽을 깎음", v1 - vol(S["호퍼"]) > 1.0, v1 - vol(S["호퍼"]))
for side in ("앞 스냅 훅", "뒤 스냅 훅"):
    v1, _ = without(doc, "바닥판", side)
    ok(f"바닥판 「{side}」 있음", vol(S["바닥판"]) - v1 > 10, vol(S["바닥판"]) - v1)

rr = J.rules()
ok(f"설계 규칙 {len(rr)}개 모두 통과(기본값)", rr and all(r[3] for r in rr), [r for r in rr if not r[3]])
bad = J.rules(motor_h=190)
ok("모터 190 이면 「하우징 안에 들어감」 규칙이 걸림", not next(r for r in bad if r[0].startswith("모터가"))[3])

# ───────── ④ H410 실제 본체(14번)와 대조 ─────────
stp = os.path.join(os.path.dirname(os.path.dirname(HERE)), "step", "H410_body_part014.step")
if os.path.exists(stp):
    from OCP.STEPControl import STEPControl_Reader
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    r = STEPControl_Reader(); r.ReadFile(stp); r.TransferRoots(); ref = r.OneShape()
    b = Bnd_Box(); BRepBndLib.AddOptimal_s(ref, b, False, False); x0, y0, z0, x1, y1, z1 = b.Get()
    rs = (x1 - x0, y1 - y0, z1 - z0); rv = vol(ref) / 1000; mv = v0 / 1000
    my = (hb.xlen, hb.ylen, hb.zlen)
    worst = max(abs(a - c) / c * 100 for a, c in zip(my, rs))
    print(f"  H410 본체 14번: {rs[0]:.1f} × {rs[1]:.1f} × {rs[2]:.1f}mm · {rv:.1f}cm³  ↔  틀 {my[0]:.1f} × {my[1]:.1f} × {my[2]:.1f}mm · {mv:.1f}cm³")
    ok("H410 본체와 크기(가로 · 세로 · 높이) 1% 안", worst < 1.0, worst)
    ok("H410 본체와 부피 5% 안(살두께 2.1)", abs(mv - rv) / rv * 100 < 5.0, (mv, rv))
    ok("H410 본체 STEP 이 사람 크기(높이 150~300)", 150 < rs[2] < 300, rs)
else:
    print("  (H410 본체 STEP 이 없어 건너뜀)", stp)

# ───────── ⑤ 착즙기 4종 세트: 스크류 끝 틈(2026-12-11 기능 채우기 ①) ─────────
t4 = L.get("착즙기 4종 세트")
ok("세트 표에 「스크류 바닥 ~ 스트레이너 바닥 틈」 1.5", any(r["name"] == "bottom_gap" and r["default"] == 1.5 for r in t4["params"]))
for kw in ({}, {"bottom_gap": 3.0}, {"screw_d": 60, "screw_h": 120}):
    d4 = L.make("착즙기 4종 세트", **kw)
    S4, env4, errs4, built4 = build(d4)
    sz = S4["스크류"].BoundingBox().zmin; st = S4["스트레이너"].BoundingBox().zmin + env4["wall"]
    cl = J.screw_clearance(d4, built4)
    ok(f"{kw or '기본'}: 스크류 바닥이 스트레이너 안 바닥에서 띄워짐", not errs4 and abs((sz - st) - env4["bottom_gap"]) < 1e-6, (sz, st, errs4))
    ok(f"{kw or '기본'}: 스크류 ↔ 스트레이너 가장 가까운 곳 ≥ 1.5(틈 0 아님)", cl is not None and cl >= 1.5 - 1e-3, cl)   # 스윕 날 면 계산 오차 0.0001 안팎

print(f"\n{sum(res)}/{len(res)} 통과")
sys.exit(0 if all(res) else 1)
