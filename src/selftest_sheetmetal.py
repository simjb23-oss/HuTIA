# 휴티아 0.6 판금 시험(김호철) — engine/venv/Scripts/python.exe src/selftest_sheetmetal.py [결과 폴더]
import sys, os, math, tempfile
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
import hutia_sheetmetal as S

OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="hutia_sm_")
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


def box_tray(k=0.5):
    """100×60 바닥, t1 · r1, 네 변 위로 90° 벽 20 — 휴롬 원액기 바닥 받침판 같은 트레이"""
    sm = S.new_sheet(100, 60, t=1.0, r=1.0); sm["k"] = k
    for e in range(4):
        S.add_flange(sm, e, 20.0)
    sm["holes"].append({"d": 6.0, "x": 0.0, "y": 0.0})
    return sm


def a():
    ba = S.bend_allowance(90, 1.0, 1.0, 0.5)
    ok("굽힘 길이 BA = π/2·(r + k·t)", abs(ba - math.pi / 2 * 1.5) < 1e-9, f"{ba:.4f}")
    bd = S.bend_deduction(90, 1.0, 1.0, 0.5)
    ok("굽힘 공제 BD = 2·(r+t) − BA", abs(bd - (4 - ba)) < 1e-9, f"{bd:.4f}")


def b():
    sm = box_tray(0.5)
    f3 = S.folded(sm); bb = f3.val().BoundingBox()
    ok("접은 모양 높이 = t + r + h", abs(bb.zlen - (1 + 1 + 20)) < 1e-6, f"{bb.zlen:.4f}")
    ok("접은 모양 바깥 = 바닥 + 2(r + t)", abs(bb.xlen - 104) < 1e-6 and abs(bb.ylen - 64) < 1e-6, f"{bb.xlen:.3f} x {bb.ylen:.3f}")
    ok("입체 하나(이어짐)", len(f3.solids().vals()) == 1)
    fl, bends = S.flat_pattern(sm)
    W, H = S.flat_size(sm); ba = S.bend_allowance(90, 1, 1, 0.5)
    ok("펼친 크기 = 바닥 + 2(BA + h)", abs(W - (100 + 2 * (ba + 20))) < 1e-6 and abs(H - (60 + 2 * (ba + 20))) < 1e-6, f"{W:.3f} x {H:.3f}")
    v3, v2 = f3.val().Volume(), fl.val().Volume()
    ok("K=0.5 이면 부피가 같다(중립면 = 가운데)", abs(v3 - v2) / v2 < 1e-6, f"{v3:.3f} / {v2:.3f}")
    ok("굽힘선 8줄(굽힘 4곳 × 시작 · 끝)", len(bends) == 8)
    ok("구멍이 펼친 판에도", abs(fl.val().Volume() - (W * H - 4 * (ba + 20) ** 2 - math.pi * 9) * 1) < 1e-3)


def c():
    sm = S.new_sheet(80, 40, t=1.5, r=2.0, material="알루미늄")
    S.add_flange(sm, 0, 15, angle=45)
    S.add_flange(sm, 2, 15, angle=90, direction="down", inset0=10, inset1=10)
    f3 = S.folded(sm); bb = f3.val().BoundingBox()
    ok("아래로 굽힘: 바닥 아래로 r + h", abs(bb.zmin - (-(2.0 + 15))) < 1e-6, f"{bb.zmin:.3f}")
    ok("45° 굽힘 + 들임 입체 하나", len(f3.solids().vals()) == 1)
    W, H = S.flat_size(sm)
    ba45 = S.bend_allowance(45, 2.0, 1.5, sm["k"]); ba90 = S.bend_allowance(90, 2.0, 1.5, sm["k"])
    ok("45° · 90° 펼친 높이", abs(H - (40 + ba45 + 15 + ba90 + 15)) < 1e-6, f"{H:.3f}")
    S.export_flat(sm, os.path.join(OUT, "판금_45도_전개도.png"), part_name="브래킷")


def d():
    sm = box_tray(0.44)
    for ext in ("dxf", "pdf", "png"):
        p = os.path.join(OUT, f"판금_트레이_전개도.{ext}")
        S.export_flat(sm, p, part_name="트레이")
        ok(f"전개도 .{ext}", os.path.getsize(p) > 3000, f"{os.path.getsize(p)} B")
    import ezdxf
    dx = ezdxf.readfile(os.path.join(OUT, "판금_트레이_전개도.dxf"))
    bl = [e for e in dx.modelspace() if e.dxf.layer == "BEND" and e.dxftype() == "LWPOLYLINE"]
    ok("DXF BEND 레이어 굽힘선 8줄", len(bl) == 8, str(len(bl)))
    sh = S.flat_sheet(sm, part_name="트레이")
    tx = [i[3] for i in sh.items if i[0] == "text"]
    ok("굽힘 표기 「위 90° R1」", sum("위 90° R1" in x for x in tx) >= 4)
    import hutia_engine as E
    E.render_png(S.folded(sm), os.path.join(OUT, "판금_트레이_3D.png"))
    import cadquery as cq
    cq.exporters.export(S.folded(sm), os.path.join(OUT, "판금_트레이.step"))
    ok("STEP 내보내기", os.path.getsize(os.path.join(OUT, "판금_트레이.step")) > 1000)


def e():
    sm = S.new_sheet(50, 30, t=2.0, r=1.0)  # 스테인리스 최소 r = 1t = 2 → 경고
    S.add_flange(sm, 0, 3.0)                 # 벽 3 < 2t + r = 5 → 경고
    S.add_flange(sm, 0, 10.0)                # 같은 변 둘 → 경고
    sm["holes"].append({"d": 4.0, "x": 0.0, "y": -13.0})  # 굽힘선 가까운 구멍
    w = S.check(sm)
    ok("규칙: 최소 굽힘 반지름", any("최소" in x and "반지름" in x for x in w))
    ok("규칙: 짧은 벽", any("너무 짧아" in x for x in w))
    ok("규칙: 같은 변 둘", any("둘입니다" in x for x in w))
    ok("규칙: 굽힘선 가까운 구멍", any("가까워" in x for x in w), "\n".join(w))
    ok("규칙: 괜찮은 판은 통과", S.check(box_tray(0.44)) == [], str(S.check(box_tray(0.44))))
    try:
        S.add_flange(sm, 9, 10); S.folded(sm); ok("없는 변 오류", False)
    except RuntimeError as ex:
        ok("없는 변 오류", "변이 없습니다" in str(ex))


def f():
    """기록이라 치수를 바꾸면 접은 모양 · 펼친 모양이 같이 바뀐다 · 시계 방향 바닥판도 받는다"""
    sm = box_tray(0.44); W0, _ = S.flat_size(sm)
    sm["flanges"][1]["h"] = 30.0
    W1, _ = S.flat_size(sm)
    ok("벽 20→30 이면 펼친 폭 +10", abs(W1 - W0 - 10) < 1e-6, f"{W0:.3f} → {W1:.3f}")
    sm2 = box_tray(0.44); sm2["base"] = sm2["base"][::-1]
    ok("시계 방향 바닥판", abs(S.folded(sm2).val().Volume() - S.folded(box_tray(0.44)).val().Volume()) < 1e-3)


def one_wall(k=0.5):
    """100×60 바닥, t1 · r1, 0번 변(아래, -Y)에만 위로 90° 벽 20"""
    sm = S.new_sheet(100, 60, t=1.0, r=1.0); sm["k"] = k
    S.add_flange(sm, 0, 20.0)
    return sm


def same_vol(sm):
    """K = 0.5 이면 중립면이 가운데라 접은 부피 = 펼친 부피(굽힘 줄 전체가 맞게 이어졌는지)"""
    v1 = S.folded(sm).val().Volume(); v2 = S.flat_pattern(sm)[0].val().Volume()
    return abs(v1 - v2) / v2 < 1e-6, f"{v1:.3f} / {v2:.3f}"


def g():
    """플랜지 위 플랜지: 벽 20 끝에서 다시 위로 90° 10 → 안쪽으로 꺾인 턱(ㄱ자)"""
    sm = one_wall(); S.add_flange_on(sm, 0, 10.0)
    f3 = S.folded(sm); bb = f3.val().BoundingBox()
    ok("2단 높이 = h + 2(r + t)", abs(bb.zmax - (20 + 2 * 2)) < 1e-6, f"{bb.zmax:.4f}")
    ok("2단 턱이 안쪽으로(바깥 Y 는 그대로)", abs(bb.ymin - (-32)) < 1e-6, f"{bb.ymin:.4f}")
    ok("2단 입체 하나", len(f3.solids().vals()) == 1)
    ba = S.bend_allowance(90, 1, 1, 0.5)
    _, H = S.flat_size(sm)
    ok("2단 펼친 길이 = 60 + 2BA + 20 + 10", abs(H - (60 + 2 * ba + 30)) < 1e-6, f"{H:.4f}")
    ok("2단 접은 부피 = 펼친 부피(K 0.5)", *same_vol(sm))
    _, bends = S.flat_pattern(sm)
    ok("2단 굽힘선 4줄 · 2단 표시", len(bends) == 4 and bends[2]["step"] == 2)
    sm2 = one_wall(); S.add_flange_on(sm2, 0, 10.0, angle=90, direction="down")
    bb2 = S.folded(sm2).val().BoundingBox()
    ok("2단 아래로: 바깥으로 꺾임(r + t + r + 10)", abs(bb2.ymin - (-(30 + 2 + 1 + 10))) < 1e-6, f"{bb2.ymin:.4f}")


def h():
    """헴: 벽 20 끝을 180° 안쪽으로 접어 8 겹침 · 틈 1(열린 헴) / 틈 0(맞붙은 헴)"""
    sm = one_wall(); S.add_hem(sm, 8.0, gap=1.0, flange=0)
    f3 = S.folded(sm); bb = f3.val().BoundingBox()
    ok("열린 헴 높이 = t + r + h + gap/2 + t", abs(bb.zmax - (1 + 1 + 20 + 0.5 + 1)) < 1e-6, f"{bb.zmax:.4f}")
    v = f3.val()  # 벽 안쪽 면(y = -31)과 헴 판(y -30 ~ -29) 사이 틈 가운데는 비어 있어야
    ok("열린 헴 틈 1 이 비어 있음", not v.isInside(cq.Vector(0, -30.5, 18)) and v.isInside(cq.Vector(0, -29.5, 18)) and v.isInside(cq.Vector(0, -31.5, 18)))
    ok("열린 헴 접은 부피 = 펼친 부피(K 0.5)", *same_vol(sm))
    ba90, ba180 = S.bend_allowance(90, 1, 1, 0.5), S.bend_allowance(180, 0.5, 1, 0.5)
    _, H = S.flat_size(sm)
    ok("헴 펼친 길이 = 60 + BA90 + 20 + BA180 + 8", abs(H - (60 + ba90 + 20 + ba180 + 8)) < 1e-6, f"{H:.4f}")
    sm2 = one_wall(0.44); S.add_hem(sm2, 8.0, gap=0.0, flange=0)
    f4 = S.folded(sm2)
    ok("맞붙은 헴 입체 하나", len(f4.solids().vals()) == 1)
    ok("맞붙은 헴 BA = π·k·t", abs(S.flat_pattern(sm2)[1][2]["ba"] - math.pi * 0.44) < 1e-9)
    sm3 = S.new_sheet(100, 60, t=1.0, r=1.0); S.add_hem(sm3, 10.0, gap=0.0, edge=1)
    ok("바닥판 변에 바로 헴 · 규칙 통과", len(S.folded(sm3).solids().vals()) == 1 and S.check(sm3) == [], str(S.check(sm3)))
    sm4 = one_wall(); S.add_hem(sm4, 2.0, flange=0)
    ok("규칙: 짧은 헴(4t)", any("헴" in x and "4t" in x for x in S.check(sm4)))
    p = os.path.join(OUT, "판금_헴.dxf"); S.export_flat(sm, p, part_name="헴")
    import ezdxf
    tx = [e.dxf.text for e in ezdxf.readfile(p).modelspace().query("TEXT")]
    ok("전개도 「헴 위 180°」 표기", any("헴 위 180°" in x for x in tx), str([x for x in tx if "180" in x][:3]))
    S.export_flat(sm, os.path.join(OUT, "판금_헴.png"), part_name="헴")
    cq.exporters.export(f3, os.path.join(OUT, "판금_헴.step"))


def i():
    """릴리프: 2번 변(위, +Y) 플랜지를 양끝 10씩 들임 → 굽힘 끝 바닥판을 폭 1 · 깊이 2.5 따 냄"""
    def mk():
        sm = S.new_sheet(100, 60, t=1.0, r=1.0); sm["k"] = 0.5
        S.add_flange(sm, 2, 15.0, inset0=10, inset1=10)
        return sm
    sm0 = mk()
    ok("규칙: 들임에 릴리프 없음 경고", any("릴리프" in x for x in S.check(sm0)))
    sm = mk(); S.set_relief(sm, 0, "rect", w=1.0, d=2.5)
    ok("네모 릴리프 규칙 통과", S.check(sm) == [], str(S.check(sm)))
    dv = S.folded(sm0).val().Volume() - S.folded(sm).val().Volume()
    ok("네모 릴리프: 접은 판에서 2 × 1 × 2.5 × t 빠짐", abs(dv - 5.0) < 1e-3, f"{dv:.4f}")
    df = S.flat_pattern(sm0)[0].val().Volume() - S.flat_pattern(sm)[0].val().Volume()
    ok("네모 릴리프: 전개도에서도 같은 만큼", abs(df - 5.0) < 1e-3, f"{df:.4f}")
    ok("릴리프 접은 부피 = 펼친 부피(K 0.5)", *same_vol(sm))
    sm2 = mk(); S.set_relief(sm2, 0, "round", w=2.0, d=3.0)
    dv2 = S.folded(sm0).val().Volume() - S.folded(sm2).val().Volume()
    want = 2 * (2.0 * 2.0 + math.pi * 1.0 ** 2 / 2)  # 네모(폭 2 × 깊이 3 − 1) + 반원
    ok("둥근 릴리프 부피", abs(dv2 - want) < 1e-2, f"{dv2:.4f} / {want:.4f}")
    sm3 = mk(); S.set_relief(sm3, 0, "rect", w=0.5, d=1.0)
    w3 = S.check(sm3)
    ok("규칙: 릴리프 폭 · 깊이 모자람", any("폭" in x for x in w3) and any("깊이" in x for x in w3), "\n".join(w3))
    S.export_flat(sm2, os.path.join(OUT, "판금_릴리프.png"), part_name="릴리프")


t("굽힘 계산", a)
t("트레이(네 변 90°)", b)
t("45° · 아래 굽힘 · 들임", c)
t("전개도 내보내기", d)
t("설계 규칙", e)
t("치수 바꾸기", f)
t("플랜지 위 플랜지", g)
t("헴", h)
t("릴리프", i)
print(f"\n결과 폴더: {OUT}")
print("모두 통과" if bad == 0 else f"실패 {bad}개")
sys.exit(1 if bad else 0)
