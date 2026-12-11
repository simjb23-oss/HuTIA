# 휴티아 0.7 금형 시험(곽두팔) — engine/venv/Scripts/python.exe src/selftest_mold.py [결과 폴더]
import sys, os, tempfile
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
import hutia_mold as M

OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="hutia_mold_")
os.makedirs(OUT, exist_ok=True)
bad = 0


def ok(n, c, m=""):
    global bad
    if not c: bad += 1
    print(("OK   " if c else "FAIL ") + n, m)


def t(n, f):
    try: f()
    except Exception as e:
        import traceback; traceback.print_exc(); ok(n, False, repr(e))


def cup(draft=3.0):
    """위로 빼는 컵 — 바깥 40×40 높이 20, 안쪽 포켓 깊이 15, 벽마다 구배"""
    w = cq.Workplane().rect(40, 40).extrude(20, taper=draft)
    return w.faces(">Z").workplane().rect(30, 30).cutBlind(-15, taper=draft)


def grooved(draft=3.0):
    """구배 준 원통 옆에 홈(z 8~12) — 옆으로 파인 홈은 위아래로 못 빼는 언더컷"""
    body = cq.Workplane().circle(20).extrude(20, taper=draft)
    ring = cq.Workplane().workplane(offset=8).circle(30).circle(16).extrude(4)
    return body.cut(ring)


def t_draft():
    fa = M.draft_analysis(cup())
    sides = [f["side"] for f in fa]
    ok("구배 컵 — 구배 부족 면 0", sides.count("straight") == 0, sides)
    walls = [f for f in fa if f["side"] in ("cavity", "core")]
    ok("구배 컵 — 벽 8면 모두 구배 3°", len(walls) == 8 and all(abs(abs(f["draft_min"]) - 3) < 0.05 for f in walls),
       [round(f["draft_min"], 2) for f in walls])
    # 위로 열린 포켓의 안쪽벽도 법선이 위를 향하니 캐비티(위 판) 쪽 — 코어 쪽은 아래로 빼야 하는 면
    ok("구배 컵 — 위로 열린 컵은 8면 모두 캐비티 쪽", all(f["side"] == "cavity" for f in walls))
    inv = M.draft_analysis(cup(), pull=(0, 0, -1))
    ok("빼는 방향을 뒤집으면 8면 모두 코어 쪽", sum(f["side"] == "core" for f in inv) == 8)
    iss, s = M.check(cup())
    ok("구배 컵 — 점검 문제 0", not iss, iss)
    fb = M.draft_analysis(cq.Workplane().box(40, 40, 20))
    ok("곧은 상자 — 옆면 4개 구배 부족", sum(f["side"] == "straight" for f in fb) == 4)
    iss, _ = M.check(cq.Workplane().box(40, 40, 20))
    ok("곧은 상자 — 점검에 구배 부족 4줄", sum("구배 부족" in x for x in iss) == 4, len(iss))
    ok("구배 1° 기준: 0.5° 벽은 부족, 2° 벽은 통과",
       M.draft_analysis(cq.Workplane().rect(20, 20).extrude(10, taper=0.5))[0]["side"] in ("straight",) or
       any(f["side"] == "straight" for f in M.draft_analysis(cq.Workplane().rect(20, 20).extrude(10, taper=0.5))))
    ok("구배 2° 벽 통과", not any(f["side"] == "straight" for f in M.draft_analysis(cq.Workplane().rect(20, 20).extrude(10, taper=2))))
    fx = M.draft_analysis(cq.Workplane("YZ").rect(40, 20).extrude(30, taper=3), pull=(1, 0, 0))
    ok("빼는 방향 +X 도 맞게 본다", sum(f["side"] == "straight" for f in fx) == 0, [f["side"] for f in fx])


def t_undercut():
    uc = M.undercuts(grooved())
    ok("홈 — 언더컷 찾음", len(uc) >= 2, [u["i"] for u in uc])
    zs = sorted(round(u["center"][2], 1) for u in uc)
    ok("홈 — 언더컷 면은 홈 위아래(z 8·12)", all(7.9 <= z <= 12.1 for z in zs), zs)
    ok("구배 컵 — 언더컷 0", not M.undercuts(cup()))
    iss, s = M.check(grooved())
    ok("홈 — 점검에 언더컷·슬라이드 안내", s["undercut"] >= 2 and any("슬라이드" in x for x in iss))


def t_shrink():
    w, p = M.shrink(cq.Workplane().box(100, 50, 20, centered=False), "PP")
    bb = w.val().BoundingBox()
    ok("PP 수축 1.5% → 100 이 101.5", abs(bb.xlen - 101.5) < 1e-6 and abs(bb.zlen - 20.3) < 1e-6, (bb.xlen, bb.zlen))
    w2, p2 = M.shrink(cq.Workplane().box(10, 10, 10), pct=2.0)
    ok("수축률 직접 2% → 10.2", abs(w2.val().BoundingBox().xlen - 10.2) < 1e-6 and p2 == 2.0)
    ok("재질표에 트라이탄·POM", "트라이탄" in M.SHRINK and "POM" in M.SHRINK)


def t_split():
    part = cq.Workplane().circle(20).extrude(10, taper=3).faces("<Z").workplane().circle(20).extrude(10, taper=3)
    zw = M.widest_z(part)
    ok("양쪽 구배 부품 — 가장 넓은 단면 z≈0", abs(zw) < 1.0, round(zw, 2))
    r = M.split_mold(part, margin=10)
    vc, vk = r["cavity"].val().Volume(), r["core"].val().Volume()
    bx, by, bz = r["block"]
    vp = part.val().Volume()
    ok("코어 + 캐비티 = 블록 − 부품", abs(vc + vk - (bx * by * bz - vp)) < 1e-3 * bx * by * bz, (round(vc), round(vk), round(bx * by * bz - vp)))
    ok("코어·캐비티 둘 다 입체", vc > 0 and vk > 0)
    cq.exporters.export(r["cavity"], os.path.join(OUT, "cavity.step"))
    cq.exporters.export(r["core"], os.path.join(OUT, "core.step"))
    ok("코어·캐비티 STEP 저장", all(os.path.getsize(os.path.join(OUT, f)) > 1000 for f in ("cavity.step", "core.step")))
    r2 = M.split_mold(cup(), parting_z=0.0, margin=10)
    ok("파팅 z 직접 지정", r2["parting_z"] == 0.0 and r2["cavity"].val().Volume() > 0)


def t_report():
    md = M.report_md("시험 홈 부품", grooved(), "PP")
    open(os.path.join(OUT, "mold_report.md"), "w", encoding="utf-8").write(md)
    ok("보고서 — 언더컷 줄", "언더컷" in md and "PP" in md)
    ok("보고서 — 문제 없는 부품", "문제 없음" in M.report_md("컵", cup()))


for n, f in [("구배", t_draft), ("언더컷", t_undercut), ("수축", t_shrink), ("코어/캐비티", t_split), ("보고서", t_report)]:
    t(n, f)
print("결과 폴더:", OUT)
print("결과:", "모두 통과" if not bad else f"실패 {bad}개")
sys.exit(1 if bad else 0)
