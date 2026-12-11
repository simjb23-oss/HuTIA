# 판금 3차 시험(김일 2026-12-11) — 말린 벽 · 호퍼 · 플랜지 컷아웃 · 브리지 + 감싸기 겹침(more 판금과 같이) · 저장 · 전개도 DXF
#   python selftest_sheetmetal_roll.py [--src <hu-cad 의 src>]   (또는 환경 변수 HUTIA_SRC, 없으면 이 파일 옆)
import math, os, sys, tempfile, json
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass
HERE = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:]
src = os.environ.get("HUTIA_SRC") or HERE
if "--src" in args:
    src = args[args.index("--src") + 1]
sys.path.insert(0, os.path.abspath(src)); sys.path.insert(0, HERE)
import hutia_sheetmetal as S
import hutia_sheetmetal_roll as R

ok = 0; bad = 0


def check(name, cond, info=""):
    global ok, bad
    print(("OK   " if cond else "FAIL ") + name + (f"  ({info})" if str(info) else ""), flush=True)
    ok += bool(cond); bad += (not cond)


R.install(); R.install()
check("감싸기 두 번 불러도 한 번", S._roll_wrapped)
# 보통 판금은 그대로
sm0 = S.new_sheet(100, 60, 1.0, 1.0); S.add_flange(sm0, 0, 20)
v_plain = S.folded(sm0).val().Volume()
ba0 = S.bend_allowance(90, 1.0, 1.0, sm0["k"])
check("새 키 없는 판금은 앞 결과 그대로(점검 통과 · 펼친 부피 = 판 + 띠)", S.check(sm0) == [] and abs(S.flat_pattern(sm0)[0].val().Volume() - (6000 + 100 * (ba0 + 20))) < 1e-6)

# ① 말린 벽 — 원통
sm = R.new_rolled(40, 80, gap=0.5)
f = S.folded(sm).val(); fl, bd = S.flat_pattern(sm)
t, k = sm["t"], sm["k"]
L = 2 * math.pi * (40 + k * t) - 0.5
check("말린 원통: OCC 검사 · 굽힘선 없음", f.isValid() and bd == [])
check("말린 원통: 펼친 길이 = 2π(r + k·t) − 틈", abs(S.flat_size(sm)[0] - L) < 1e-6, f"{S.flat_size(sm)[0]:.4f} vs {L:.4f}")
check("말린 원통: 부피 = π((r+t)² − r²)·h·(1 − 틈 몫)", abs(f.Volume() - math.pi * (41 ** 2 - 40 ** 2) * 80 * (1 - 0.5 / (2 * math.pi * (40 + 0.5)))) < 1.0, f"{f.Volume():.1f}")
bb = f.BoundingBox()
check("말린 원통: 바깥 지름 82 · 높이 80", abs(bb.ylen - 82) < 0.01 and abs(bb.zlen - 80) < 1e-6, (bb.xlen, bb.ylen, bb.zlen))
# 원뿔
smc = R.new_rolled(40, 80, r1=60, gap=0.0)
fc = S.folded(smc).val(); flc, _ = S.flat_pattern(smc)
check("말린 원뿔: OCC 검사(접은 · 펼친)", fc.isValid() and flc.val().isValid())
check("말린 원뿔: 펼친 부피 ≈ 접은 부피(±0.5%)", abs(flc.val().Volume() - fc.Volume()) / fc.Volume() < 0.005, f"{flc.val().Volume():.0f} vs {fc.Volume():.0f}")
beta = math.atan2(20, 80); rn1 = 60 + k * t / math.cos(beta)
Rb = rn1 / math.sin(beta)   # 위로 벌어진 원뿔: 꼭지에서 먼 쪽 = 위
check("말린 원뿔: 부채꼴 바깥 반지름 = 위 중립 반지름 / sinβ", abs(flc.val().BoundingBox().ymax - Rb) < 0.01, f"{flc.val().BoundingBox().ymax:.3f} vs {Rb:.3f}")
check("말린 벽 점검: 반지름 < 5t 를 잡아냄", any("3롤" in s for s in S.check(R.new_rolled(3, 30))))
check("말린 벽 점검: 틈이 둘레보다 크면", any("둘레" in s for s in S.check(R.new_rolled(10, 30, gap=100))))

# ② 호퍼 — 곧은 사각 관이면 교과서 식
tube = R.new_hopper(80, 50, 80, 50, 60, gap=0.5)
ft = S.folded(tube).val(); flt, bdt = S.flat_pattern(tube)
check("곧은 사각 관: 펼친 길이 = 2(w+d) − 8r + 4·BA(90°) − 틈", abs(S.flat_size(tube)[0] - R.flat_length_formula_tube(tube)) < 1e-6,
      f"{S.flat_size(tube)[0]:.4f} vs {R.flat_length_formula_tube(tube):.4f}")
check("곧은 사각 관: 굽힘 4곳(선 8줄) · 모두 90°", len(bdt) == 8 and all(abs(b["angle"] - 90) < 1e-9 for b in bdt))
hop = R.new_hopper(60, 40, 120, 80, 70)
fh = S.folded(hop).val(); flh, bdh = S.flat_pattern(hop)
check("호퍼: OCC 검사(접은 · 펼친)", fh.isValid() and flh.val().isValid())
check("호퍼: 펼친 부피 ≈ 접은 부피(±2%, 3D 모서리는 날카롭게)", abs(flh.val().Volume() - fh.Volume()) / fh.Volume() < 0.02, f"{flh.val().Volume():.0f} vs {fh.Volume():.0f}")
bbh = fh.BoundingBox()
check("호퍼: 위 바깥 크기 ≈ 120+2t′ · 높이 70", abs(bbh.zlen - 70) < 1e-6 and 122 < bbh.xlen < 123.5, (round(bbh.xlen, 3), round(bbh.ylen, 3), round(bbh.zlen, 3)))
angs = R._bend_angles(*R._hop_pts(hop)[:2])
check("호퍼: 모서리 굽힘 각 4개가 90° 보다 조금 작음(벌어진 깔때기)", all(80 < a < 90 for a in angs), [round(a, 2) for a in angs])
check("호퍼 점검: 통과", S.check(hop) == [], S.check(hop))
check("호퍼 점검: 높이 0 을 잡아냄", any("h" in s for s in S.check(R.new_hopper(60, 40, 120, 80, 0))))
off = R.new_hopper(60, 40, 60, 40, 50, dx=15)
check("호퍼: 위가 옆으로 어긋나도(dx 15) 만들어짐", S.folded(off).val().isValid() and S.flat_pattern(off)[0].val().isValid())

# ③ 플랜지 컷아웃
sm = S.new_sheet(100, 60, 1.0, 1.0); S.add_flange(sm, 0, 20)
v0 = S.folded(sm).val().Volume(); fv0 = S.flat_pattern(sm)[0].val().Volume()
R.add_flange_cutout(sm, 0, 30, 10, d0=3)
v1 = S.folded(sm).val().Volume(); fv1 = S.flat_pattern(sm)[0].val().Volume()
ba = S.bend_allowance(90, 1.0, 1.0, sm["k"])
check("플랜지 컷아웃(벽 끝까지): 펼친 판에서 10 × (3 + BA + 20) 빠짐", abs((fv0 - fv1) - 10 * (3 + ba + 20)) < 0.01, f"{fv0 - fv1:.3f}")
check("플랜지 컷아웃: 접은 쪽 빠진 부피 ≈ 펼친 쪽(±1%)", abs((v0 - v1) - (fv0 - fv1)) / (fv0 - fv1) < 0.01, f"{v0 - v1:.2f} vs {fv0 - fv1:.2f}")
sm2 = S.new_sheet(100, 60, 1.0, 1.0); S.add_flange(sm2, 0, 20); R.add_flange_cutout(sm2, 0, 30, 10, v=8)
check("플랜지 컷아웃(높이 8): 접은 입체 OCC 검사 · 벽 위쪽은 남음", S.folded(sm2).val().isValid() and S.folded(sm2).val().BoundingBox().zlen > 20)
bad_fc = S.new_sheet(100, 60, 1.0, 1.0); S.add_flange(bad_fc, 0, 20); R.add_flange_cutout(bad_fc, 0, 95, 10)
check("플랜지 컷아웃 점검: 플랜지 밖을 잡아냄", any("밖" in s for s in S.check(bad_fc)))

# ④ 브리지
sb = S.new_sheet(100, 60, 1.0, 1.0); R.add_bridge(sb, 0, 0, 20, 8, 2, angle=30)
fb = S.folded(sb).val(); flb = S.flat_pattern(sb)[0].val()
check("브리지: OCC 검사 · 높이 = t + height", fb.isValid() and abs(fb.BoundingBox().zmax - 3) < 1e-6, fb.BoundingBox().zmax)
check("브리지: 펼친 판에 째는 선 두 줄(구멍 2개)", len(flb.Faces()) > 6 and abs(flb.Volume() - (6000 - 2 * 24 * 0.2)) < 0.05, f"{flb.Volume():.2f}")
check("브리지 점검: 높이 > 4t · 바닥판 밖", (lambda s: any("4t" in x for x in s) and any("바닥판 밖" in x for x in s))(
    S.check((lambda q: (R.add_bridge(q, 45, 0, 20, 8, 5), q)[1])(S.new_sheet(100, 60, 1.0, 1.0)))))

# 감싸기 겹침: more 판금(컷아웃 · 엠보스)과 같이
try:
    import hutia_sheetmetal_more as SM
    import importlib
    smm = S.new_sheet(100, 60, 1.0, 1.0); S.add_flange(smm, 0, 20)
    smm["cutouts"] = [{"on": "base", "type": "circle", "d": 6, "x": -30, "y": 0}]
    R.add_flange_cutout(smm, 0, 30, 10)
    full = SM.folded_more(smm).val()
    check("more 판금 키 + 내 키 같이: 접은 입체 OCC 검사", full.isValid())
    fm = SM.flat_more(smm)[0].val()
    check("more 판금 키 + 내 키 같이: 펼친 판에 구멍 · 컷아웃 둘 다", abs(fm.Volume() - (S.flat_pattern(_x := dict(smm, cutouts=[]))[0].val().Volume() - math.pi * 9)) < 0.05,
          f"{fm.Volume():.2f}")
except ImportError as e:
    check("more 판금 없음 — 건너뜀", True, e)

# 모델 다시 만들기 · 저장 · 열기 · 전개도
import hutia_model as M
doc = M.new_doc(); p = M.new_part("호퍼"); p["sheet"] = R.new_hopper(60, 40, 120, 80, 70); doc["parts"] = [p]
sol, err, _ = M.rebuild(p)
check("모델: 판금 부품(호퍼) 다시 만들기 오류 없음", sol is not None and not err, err)
tmp = tempfile.mkdtemp(prefix="smroll_"); pth = os.path.join(tmp, "h.hutia"); M.save(doc, pth)
d2 = M.load(pth)
check("저장 · 열기: 호퍼 기록 같음", d2["parts"][0]["sheet"]["hopper"] == p["sheet"]["hopper"] and d2["parts"][0]["sheet"]["kind"] == "hopper")
pr = M.new_part("식"); pr["sheet"] = R.new_rolled(40, 80); pr["sheet"]["roll"]["h"] = "=hh"
sol2, err2, _ = M.rebuild(pr, env={"hh": 50.0})
check("말린 벽 높이에 식(=hh) — 다시 만들기 50", sol2 is not None and not err2 and abs(sol2.val().BoundingBox().zlen - 50) < 1e-6, err2)
for nm, smx in (("hopper", hop), ("rolled", smc), ("bridge", sb)):
    out = os.path.join(tmp, f"{nm}.dxf")
    try:
        S.export_flat(smx, out, part_name=nm)
        check(f"전개도 DXF ({nm})", os.path.getsize(out) > 500, os.path.getsize(out))
    except Exception as e:
        check(f"전개도 DXF ({nm})", False, e)
print(f"{ok}/{ok + bad}")
sys.exit(0 if bad == 0 else 1)
