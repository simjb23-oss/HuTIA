# 3D 바뀌어도 손댄 것 유지 · 중심선 자동 · 데이텀 편집 시험(주철민 2026-12-11)
# 쓰기: python -X utf8 selftest_drafting_assoc.py [그림 폴더]
import sys, os, math, json
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_model as M
import hutia_drafting as DR
import hutia_drafting_more as DM
import hutia_drafting_assoc as DS

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out", "drafting_assoc")
os.makedirs(OUT, exist_ok=True)
good = bad = 0


def ok(n, c, m=""):
    global good, bad
    if c:
        good += 1
    else:
        bad += 1
    print(("통과 " if c else "실패 ") + n, m if not c else "", flush=True)


def raises(fn):
    try:
        fn()
    except DR.DraftError as e:
        return str(e)
    return None


def near(a, b, tol=1e-3):
    return math.dist(a, b) < tol


# 막대 200 × 30 × 20 + 구멍 Ø8 두 개(x = ±80)
doc = M.new_doc(); part = doc["parts"][0]; part["name"] = "막대"
pad = M.new_feature(part, "pad", profile="rect", w=200.0, h=30.0, depth=20.0)
h1 = M.new_feature(part, "hole", d=8.0, x=80.0, y=0.0)
h2 = M.new_feature(part, "hole", d=8.0, x=-80.0, y=0.0)
dw = DR.new_drawing(doc, "막대"); DR.sheet(dw)["scale"] = 1.0
fv = DR.add_front_view(dw, doc, "XZ", (150, 200))
tv = DR.add_projection_view(dw, doc, "top", parent=fv["id"])
DR.generate_dimensions(dw); DR.frame_title_block(dw)
Pf, Pt = DR.P(dw, doc, fv), DR.P(dw, doc, tv)

# ── 1. 이름표 ──
corner = Pf(100, 20)
ln = DM.add_line(dw, corner, (corner[0] + 12, corner[1] + 12), view=fv["id"])
cc = DM.add_circle(dw, Pt(80, 0), 4.0, view=tv["id"], style="--", lw=0.18)        # 구멍 둘레와 같은 원
dm = DM.add_dim(dw, doc, Pt(-80, 0), Pt(80, 0), off=-24, kind="h", view=tv["id"])   # 구멍 사이 160
fr = DM.add_line(dw, (20, 20), (40, 20))                                            # 시트에 그린 것(이름표 없음)
DR.render_sheet(dw, doc)   # 화면은 그릴 때마다 그린다 — 이때 이름표가 달림
DM.add_breakout(dw, doc, fv["id"], [[62, 3], [98, 3], [98, 17], [62, 17]])
DM.add_break(dw, doc, tv["id"], "x", -40, 40)
Pt = DR.P(dw, doc, tv)
dm2 = DM.add_dim(dw, doc, Pt(-80, 0), Pt(80, 0), off=-34, kind="h", view=tv["id"])  # 깬 뒤 다시 그은 160
sh = DR.render_sheet(dw, doc)
tg = ln["tags"]["p"]
ok("이름표: 선 끝 = 꼭짓점", tg["sig"]["t"] == "V" and tg["status"] == "ok" and near(tg["off"], (0, 0)), tg)
ok("이름표: 원 가운데 = 구멍 원 · 반지름 따라감", cc["tags"]["c"]["sig"]["t"] == "C" and abs(cc["tags"]["c"].get("r_k", 0) - 1) < 1e-6, cc["tags"].get("c"))
ok("이름표: 시트 그림엔 없음", not fr.get("tags"))
ok("이름표: 깨기 비율 · 부분 단면 붙음", "tag" in tv["breaks"][0] and fv["breakouts"][0]["tag"]["sig"]["t"] in ("C", "V"), fv["breakouts"][0].get("tag"))
ok("처음 그리기: 떨어짐 0", sh.meta["detached"] == 0, sh.meta["detached"])

# ── 2. 3D 바꿈: 길이 200 → 260 · 구멍 x ±80 → ±110 ──
pad["params"]["w"] = 260.0; h1["params"]["x"] = 110.0; h2["params"]["x"] = -110.0
sh = DR.render_sheet(dw, doc)
Pf, Pt = DR.P(dw, doc, fv), DR.P(dw, doc, tv)
ok("바꿈: 선 끝이 새 모서리(130, 20)로", near(DM.abs_pt(dw, ln, "p"), Pf(130, 20)), (DM.abs_pt(dw, ln, "p"), Pf(130, 20)))
ok("바꿈: 선 길이 · 방향 그대로", near((DM.abs_pt(dw, ln, "q")[0] - DM.abs_pt(dw, ln, "p")[0], DM.abs_pt(dw, ln, "q")[1] - DM.abs_pt(dw, ln, "p")[1]), (12, 12)))
ok("바꿈: 원이 새 구멍으로", near(DM.abs_pt(dw, cc, "c"), Pt(110, 0)), (DM.abs_pt(dw, cc, "c"), Pt(110, 0)))
ok("바꿈: 치수 다시 잼 = 220", abs(dm2["value"] - 220) < 1e-6 and abs(dm["value"] - 220) < 1e-6, (dm["value"], dm2["value"]))
br = tv["breaks"][0]
ok("바꿈: 깨기 구간 비율대로(-52 ~ 52)", abs(br["a"] + 52) < 1e-6 and abs(br["b"] - 52) < 1e-6, br)
bo = fv["breakouts"][0]
ok("바꿈: 부분 단면이 구멍 따라 +30", abs(bo["pts"][0][0] - 92) < 1e-6 and bo["tag"]["status"] == "ok", bo["pts"])
ok("바꿈: 떨어짐 0", sh.meta["detached"] == 0, sh.meta["detached"])
dl = [t for t in sh.meta["dims"] if t.startswith("가로")]
ok("바꿈: 자동 치수 260(깨진 뷰 · 실제 길이)", dl and "260" in dl[0], sh.meta["dims"])

# 구멍 Ø8 → Ø12: 원 반지름도 따라감
h1["params"]["d"] = 12.0
sh = DR.render_sheet(dw, doc)
ok("바꿈: 구멍 Ø12 → 원 반지름 6", abs(cc["r"] - 6.0) < 1e-6 and cc["tags"]["c"]["status"] == "ok", cc["r"])

# 사람이 끌어 옮기면 새 자리에서 이름표 다시
DM.move_item(dw, ln["id"], 0, -40)
sh = DR.render_sheet(dw, doc)
ok("옮김: 빈 곳 → 이름표 뗌(뷰만 따라감)", "p" not in ln["tags"] and not ln.get("lost"), ln["tags"])
DM.move_item(dw, ln["id"], 0, 40)
sh = DR.render_sheet(dw, doc)
ok("옮김: 다시 모서리 → 이름표 다시", ln["tags"]["p"]["sig"]["t"] == "V", ln["tags"])

# ── 3. 구멍을 지움 → 빨간 떨어짐 ──
h1["suppressed"] = True
sh = DR.render_sheet(dw, doc)
ok("지움: 원 · 치수 떨어짐", cc.get("lost") and dm.get("lost"), (cc.get("lost"), dm.get("lost")))
ok("지움: 부분 단면 이름표 떨어짐", fv["breakouts"][0]["tag"]["status"] == "lost")
red = [it for it in sh.items if it[0] == "line" and it[4] == DS.LOST]
ok("지움: 빨간 선 · 「떨어짐」 글", red and any(it[0] == "text" and it[3] == "떨어짐" for it in sh.items), len(red))
ok("지움: 떨어짐 수 · 트리 ⚠", sh.meta["detached"] >= 3 and any("⚠ 떨어짐" in t for t in sh.meta["tree"]), (sh.meta["detached"], sh.meta["tree"]))
ok("지움: 남은 선은 그대로", not ln.get("lost"))
p_lost = DM.abs_pt(dw, cc, "c")
h1["suppressed"] = False
sh = DR.render_sheet(dw, doc)
ok("되살림: 구멍이 돌아오면 다시 붙음", not cc.get("lost") and near(DM.abs_pt(dw, cc, "c"), DR.P(dw, doc, tv)(110, 0)), cc["tags"])
h1["suppressed"] = True; sh = DR.render_sheet(dw, doc)
Pt = DR.P(dw, doc, tv)
DM.move_item(dw, cc["id"], Pt(-110, 0)[0] - p_lost[0], Pt(-110, 0)[1] - p_lost[1])
sh = DR.render_sheet(dw, doc)
ok("떨어진 원을 다른 구멍으로 끌면 다시 붙음", not cc.get("lost") and cc["tags"]["c"]["sig"]["t"] == "C", cc["tags"])
h1["suppressed"] = False; h1["params"]["d"] = 8.0

# ── 4. 중심선 · 축선 ──
sh = DR.render_sheet(dw, doc)
cl = [it for it in sh.items if it[0] == "line" and it[5] == "CENTER"]
ok("중심선: 생김", sh.meta["centerlines"] >= 4, sh.meta["centerlines"])
Pf, Pt = DR.P(dw, doc, fv), DR.P(dw, doc, tv)
c = Pt(110, 0)
ok("중심선: 평면도 구멍 십자(반지름 + 2.5)", any(abs(it[1][0][1] - c[1]) < 1e-6 and abs(abs(it[1][1][0] - it[1][0][0]) - 2 * (4 + 2.5)) < 1e-6 for it in cl), c)
ax = [it for it in cl if abs(it[1][0][0] - Pf(110, 0)[0]) < 1e-6 and abs(it[1][1][0] - it[1][0][0]) < 1e-6]
ok("축선: 정면도 구멍 축(높이 20 + 2.5×2)", ax and abs(abs(ax[0][1][1][1] - ax[0][1][0][1]) - 25) < 1e-6, [it[1] for it in ax])
DS.set_centerlines(dw, fv["id"], False)
n_off = DR.render_sheet(dw, doc).meta["centerlines"]
ok("중심선: 뷰마다 끄기", n_off == sh.meta["centerlines"] - 2, (n_off, sh.meta["centerlines"]))
DS.set_centerlines(dw, fv["id"], True)

# 축(원통)을 옆으로 눕혀 깨진 뷰에서 축선이 끊김
doc2 = M.new_doc(); p2 = doc2["parts"][0]; p2["name"] = "축"
M.new_feature(p2, "pad", profile="circle", d=30.0, depth=160.0)
M.new_feature(p2, "hole", d=10.0, x=0.0, y=0.0)
dw2 = DR.new_drawing(doc2, "축"); DR.sheet(dw2)["scale"] = 1.0
f2 = DR.add_front_view(dw2, doc2, "YZ", (150, 120)); t2 = DR.add_projection_view(dw2, doc2, "top", parent=f2["id"])
ax0 = DS.axes(DR.geometry(dw2, doc2, f2)["shape"])
ok("축 찾기: 바깥 · 구멍 같은 축 하나", len(ax0) == 1 and abs(ax0[0][3][1] - ax0[0][3][0] - 160) < 1e-6, ax0)
DM.add_break(dw2, doc2, f2["id"], "y", 40, 120)
sh2 = DR.render_sheet(dw2, doc2)
P2 = DR.P(dw2, doc2, f2)
fr2 = sh2.frames[f2["id"]]
vl = [it for it in sh2.items if it[0] == "line" and it[5] == "CENTER" and abs(it[1][0][0] - P2(0, 80)[0]) < 1e-6 and fr2[1] - 5 <= it[1][0][1] <= fr2[3] + 5]
ok("축선: 깨진 구간에서 두 토막", len(vl) == 2, [it[1] for it in vl])
ok("중심선: 원으로 보이는 뷰 십자 하나(겹치지 않음)", sum(1 for it in sh2.items if it[0] == "line" and it[5] == "CENTER") == 4)

# ── 5. 데이텀 편집 ──
ok("데이텀: 자동 = A 바닥면", [d["letter"] for d in DS.datums(dw, doc)] == ["A"])
Pf = DR.P(dw, doc, fv)
top = Pf(-60, 20)
B = DS.add_datum(dw, doc, fv["id"], top[0], top[1] + 0.4)
ok("데이텀: 윗면 B", B["letter"] == "B" and B["name"] == "윗면" and B["sig"]["t"] == "PLANE", B)
hc = Pf(-110 - 4, 10)
C = DS.add_datum(dw, doc, fv["id"], hc[0] - 0.2, hc[1], name="구멍 축")
ok("데이텀: 구멍 원통 C", C["letter"] == "C" and C["sig"]["t"] == "CYLINDER" and abs(C["sig"]["r"] - 4) < 1e-6, C["sig"])
ok("데이텀: 같은 글자 거절", raises(lambda: DS.add_datum(dw, doc, fv["id"], top[0], top[1], letter="B")) is not None)
ok("데이텀: 빈 곳 거절", raises(lambda: DS.add_datum(dw, doc, fv["id"], top[0], top[1] + 30)) is not None)
ok("기준 체계: 평면도에 데이텀 거절", raises(lambda: DS.set_frame(dw, doc, "flatness", ["A"])) is not None)
ok("기준 체계: 같은 글자 두 번 거절", raises(lambda: DS.set_frame(dw, doc, "parallelism", ["A", "A"])) is not None)
ok("기준 체계: 없는 글자 거절", raises(lambda: DS.set_frame(dw, doc, "parallelism", ["Z"])) is not None)
ok("기준 체계: 넷 거절", raises(lambda: DS.set_frame(dw, doc, "position", ["A", "B", "C", "D"])) is not None)
DS.set_frame(dw, doc, "parallelism", ["A"])   # B 는 윗면 = 평행도가 가리키는 면이라 쓸 수 없음(자기 면 기준)
DS.set_frame(dw, doc, "position", ["A", "B", "C"])
sh = DR.render_sheet(dw, doc)
ok("기준 체계: 평행도 | A", any(t.startswith("평행도") and t.endswith("| A") for t in sh.meta["gdt"]), sh.meta["gdt"])
ok("기준 체계: 위치도 | A | B | C", any("| A | B | C" in t for t in sh.meta["gdt"]), sh.meta["gdt"])
ok("데이텀: 주기 · 기호 3개", sh.meta["datums"] == ["A: 바닥면", "B: 윗면", "C: 구멍 축"] and
   sum(1 for it in sh.items if it[0] == "text" and it[3] in ("A", "B", "C") and it[4] == 3.2) == 3, sh.meta["datums"])
DS.rename_datum(dw, doc, "B", "D")
ok("글자 바꿈: 기준 체계도 같이", DS._gdt(dw)["frames"]["position"] == ["A", "D", "C"])
DS.rename_datum(dw, doc, "D", "B")
ok("글자 바꿈: 이미 있는 글자 거절", raises(lambda: DS.rename_datum(dw, doc, "B", "A")) is not None)
# 3D 바꿈에도 데이텀 따라감
pad["params"]["depth"] = 26.0
sh = DR.render_sheet(dw, doc); Pf = DR.P(dw, doc, fv)
Bd = DS._datum(dw, "B")
ok("바꿈: 윗면 B 가 높이 26 으로", Bd["status"] == "ok" and abs(Bd["last"][0][1] - Pf(0, 26)[1]) < 1e-6, Bd.get("last"))
# 구멍을 지우면 C 떨어짐(빨강) · 위치도 틀 빨강
h2["suppressed"] = True
sh = DR.render_sheet(dw, doc)
ok("지움: 데이텀 C 떨어짐", sh.meta["datum_lost"] == ["C"], sh.meta["datum_lost"])
h2["suppressed"] = False
# 지운 데이텀을 쓰던 틀은 빨갛게
uses = DS.delete_datum(dw, doc, "C")
sh = DR.render_sheet(dw, doc)
ok("데이텀 지움: 쓰던 틀 알림 · 빨강", uses == ["position"] and "position" in sh.meta["bad_frames"], (uses, sh.meta["bad_frames"]))
DS.set_frame(dw, doc, "position", ["A", "B"])
sh = DR.render_sheet(dw, doc)
ok("기준 체계 고침: 빨강 없음", not sh.meta["bad_frames"], sh.meta["bad_frames"])
DS.move_datum(dw, doc, "B", fv["id"], *Pf(-60, 0))
ok("데이텀 옮김: 바닥 → 이름 바닥면", DS._datum(dw, "B")["name"] == "바닥면")
DS.move_datum(dw, doc, "B", fv["id"], Pf(-60, 26)[0], Pf(-60, 26)[1] + 0.3)
# 3D 주석(FTA)과 같은 기준
import hutia_fta as F
F.auto_annotate(doc, part); DS.set_frame(dw, doc, "parallelism", ["A"])   # B 는 다시 윗면 → A
ok("FTA 와 같이: 평행도 데이텀 A", next(a for a in part["fta"] if a["key"] == "parallelism")["datums"] == ["A"])
ok("윗면 평행도에 윗면 데이텀 B 거절", raises(lambda: DS.set_frame(dw, doc, "parallelism", ["B", "A"])) is not None)
DS.set_frame(dw, doc, "position", ["B", "A"])
ok("JSON 저장", json.loads(json.dumps(DR.save(dw)))["gdt"]["frames"]["position"] == ["B", "A"])

# ── 그림 ──
pad["params"]["depth"] = 20.0
h1["params"]["d"] = 8.0
cc2 = DM.add_circle(dw, Pt(-110, 0), 7.0, view=tv["id"], style="--", lw=0.18)
h3 = M.new_feature(part, "hole", d=6.0, x=0.0, y=8.0)
dw_pic = dw
DR.render_sheet(dw_pic, doc)
pk = DR.P(dw, doc, tv)(0, 8)
cc3 = DM.add_circle(dw, pk, 3.0, view=tv["id"], lw=0.18)   # 이 구멍을 지워 떨어짐을 보여 줌
DR.render_sheet(dw_pic, doc)
h3["suppressed"] = True
DM.delete_item(dw, dm["id"]); DR.sheet(dw)["scale"] = 0.6; DR.move_view(dw, fv["id"], 135, 95); DR.move_view(dw, tv["id"], 135, 190)   # 척도 · 자리를 바꿔도 붙은 것은 따라감
p1 = os.path.join(OUT, "03_assoc_after_change.png")
sh = DR.export(dw_pic, doc, p1)
ok("그림 1: 바뀐 뒤 · 떨어짐 하나", cc3.get("lost") and os.path.getsize(p1) > 3000, cc3.get("lost"))
ok("척도 0.6: 원 가운데는 구멍 위(반지름은 둘레와 달라 그대로)", near(DM.abs_pt(dw, cc, "c"), DR.P(dw, doc, tv)(-110, 0)) and abs(cc["r"] - 6) < 1e-6, (cc["r"],))
ok("척도 0.6: 둘레와 같던 원(Ø7 자리파기 아님)도 가운데 따라감", near(DM.abs_pt(dw, cc2, "c"), DR.P(dw, doc, tv)(-110, 0)))
p2 = os.path.join(OUT, "04_centerline_datum.png")
DR.generate_dimensions(dw2); DR.frame_title_block(dw2)
P2 = DR.P(dw2, doc2, f2)
DS.add_datum(dw2, doc2, f2["id"], P2(8, 160)[0], P2(8, 160)[1] + 0.3)   # 윗 끝면 → C
ok("자기 면 기준 거절: 흔들림(바닥 끝면) | A(바닥면)", raises(lambda: DS.set_frame(dw2, doc2, "runout", ["B", "A"])) is not None)
DS.set_frame(dw2, doc2, "runout", ["B"])
ok("자기 면 기준 거절: 평행도(윗면) | C(윗면)", raises(lambda: DS.set_frame(dw2, doc2, "parallelism", ["C"])) is not None)
DS.set_frame(dw2, doc2, "parallelism", ["A"])
sh2 = DR.export(dw2, doc2, p2)
ok("공차 틀이 가리키는 면 ≠ 그 틀의 데이텀 면", DS.self_refs(dw2, doc2) == [] and sh2.meta["self_ref"] == [] and not sh2.meta["bad_frames"],
   (DS.self_refs(dw2, doc2), sh2.meta.get("self_ref")))
_g = DS._gdt(dw2); _g["frames"]["parallelism"] = ["C"]   # 파일에서 읽은 옛 판처럼 이미 들어 있으면 → 그릴 때 빨강
_sh3 = DR.render_sheet(dw2, doc2)
ok("이미 자기 면 기준이면 그릴 때 빨강 표시", _sh3.meta["self_ref"] == ["parallelism"] and "parallelism" in _sh3.meta["bad_frames"], _sh3.meta.get("self_ref"))
_g["frames"]["parallelism"] = ["A"]
_sh3 = DR.render_sheet(dw2, doc2)
ok("안 쓰는 데이텀 잡음: C(윗면)는 어느 틀에도 없음", _sh3.meta["unused_datums"] == ["C"], _sh3.meta.get("unused_datums"))
DS.delete_datum(dw2, doc2, "C")   # 안 쓰는 데이텀은 도면만 복잡하게 함 → 뺌
sh2 = DR.export(dw2, doc2, p2)
ok("선언한 데이텀은 공차 틀 어딘가에서 한 번은 씀", sh2.meta["unused_datums"] == [] and DS.unused_datums(dw2, sh2) == [], sh2.meta.get("unused_datums"))
ok("그림 2: 중심선 · 데이텀(C 없음)", os.path.getsize(p2) > 3000 and sh2.meta["centerlines"] >= 1 and not any(t.startswith("C:") for t in sh2.meta["datums"]),
   sh2.meta.get("datums"))

print(f"\n{good}/{good + bad} 통과")
sys.exit(0 if bad == 0 else 1)
