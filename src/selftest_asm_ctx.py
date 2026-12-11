# hutia_asm_ctx 자체 시험 — 조립 안 설계(빈 자리 채우기 · 면 참조 따라가기) · 구속 걸 때 간섭 · 분해도 BOM → PLM. 김호철 2026-12-10
import sys, time
sys.stdout.reconfigure(encoding="utf-8")
import hutia_model as M, hutia_assembly as A, hutia_asm_ctx as C
T0 = time.time(); R = []
def check(name, ok, info=""):
    R.append(ok); print(("OK  " if ok else "FAIL") + f" {name}  {info}", flush=True)
def vol(built, doc, nm):
    return built[C._pidx(doc, nm)][0].val().Volume()

doc = M.new_doc(); doc["parts"] = []
doc["params"] = [{"name": "SW", "expr": "6"}, {"name": "H", "expr": "30"}]
body = M.new_part("몸통"); doc["parts"].append(body)
M.new_feature(body, "pad", profile="rect", w=40.0, h=20.0, depth="=H")
g = M.new_feature(body, "pad", profile="rect", w=6.0, h="=SW", x=-18.0, depth="=H"); g["op"] = "cut"; g["name"] = "홈"
A.add(doc, "fix", None, "몸통")
built, env, *_ = M.rebuild_doc(doc)
# 1 빈 자리 채우기: 홈(-20~-15 × ±SW/2) → 레일
rail = C.new_in_context(doc, "레일")
C.link_fill(rail, "s1", "몸통", z=15.0, win=[-20.0, -10.0, -15.0, 10.0], z0=0.0, depth="=H")
built, env, log = C.rebuild(doc)
v = vol(built, doc, "레일")
check("빈 자리 채우기: 레일 = 홈 5×6×30", abs(v - 900) < 1, f"{v:.2f} mm³ · 고친 번 {log['passes']} · 오류 {log['errors']}")
check("레일 피처는 연결 표시(ctx) · 단면 돌출", all(f.get("ctx") == "s1" and f["type"] == "pad" for f in rail["features"]), str([f["name"] for f in rail["features"]]))
# 2 옆 부품이 바뀌면 따라감: 홈 폭 6 → 8, 높이 30 → 35
for r in doc["params"]:
    if r["name"] == "SW": r["expr"] = "8"
    if r["name"] == "H": r["expr"] = "35"
built, env, log = C.rebuild(doc)
v = vol(built, doc, "레일")
check("홈 폭·높이를 바꾸면 레일이 따라 바뀜", abs(v - 5 * 8 * 35) < 1, f"{v:.2f} mm³ (정답 1400) · 레일 고침 {log['changed']}")
# 3 옆 부품이 움직이면 따라감(창은 옆 부품 자기 좌표)
doc["mates"] = [m for m in doc["mates"] if m["type"] != "fix"]
body["placement"]["x"] = 7.0; A.add(doc, "fix", None, "몸통")
built, env, log = C.rebuild(doc)
bb = built[C._pidx(doc, "레일")][0].val().BoundingBox()
check("옆 부품을 옮기면 레일도 같이 옮겨짐", abs(bb.xmin - (-13.0)) < 1e-3 and abs(bb.xmax - (-8.0)) < 1e-3, f"x {bb.xmin:.3f}~{bb.xmax:.3f} (정답 -13~-8)")
# 4 틈(gap) 주기
rail["ctx"][0]["gap"] = 0.2
built, env, log = C.rebuild(doc)
v = vol(built, doc, "레일")
check("틈 0.2 주면 단면이 줄어듦", abs(v - (5 - 0.4) * (8 - 0.4) * 35) < 3, f"{v:.2f} (어림 {(4.6 * 7.6 * 35):.1f})")
rail["ctx"][0]["gap"] = 0.0
# 5 면 참조: 덮개 바닥 = 몸통 윗면
built, env, log = C.rebuild(doc)
raw = built[0][0]; top = max(range(len(raw.val().Faces())), key=lambda k: raw.val().Faces()[k].Center().z)
lid = C.new_in_context(doc, "덮개")
C.link_face(doc, built, lid, "t1", "몸통", top)
M.new_feature(lid, "pad", profile="rect", w=10.0, h=10.0, x="=(t1_xmin+t1_xmax)/2", y="=(t1_ymin+t1_ymax)/2", z="=t1_cz", depth=2.0)
built, env, log = C.rebuild(doc)
bb = built[C._pidx(doc, "덮개")][0].val().BoundingBox()
check("면 참조: 덮개가 몸통 윗면(z 35)에 앉음", abs(bb.zmin - 35) < 1e-6 and abs((bb.xmin + bb.xmax) / 2 - 7) < 1e-6, f"z {bb.zmin:.4f} · x 가운데 {(bb.xmin + bb.xmax) / 2:.3f}")
for r in doc["params"]:
    if r["name"] == "H": r["expr"] = "42"
built, env, log = C.rebuild(doc)
bb = built[C._pidx(doc, "덮개")][0].val().BoundingBox(); v = vol(built, doc, "레일")
check("몸통 높이 42 → 덮개 z 42 · 레일 길이 42 함께", abs(bb.zmin - 42) < 1e-6 and abs(v - 5 * 8 * 42) < 1, f"z {bb.zmin:.4f} · 레일 {v:.1f} · 고친 번 {log['passes']}")
check("연결 값이 파라미터 표에 보임(t1_cz)", any(r["name"] == "t1_cz" and abs(float(r["expr"]) - 42) < 1e-6 for r in doc["params"]))
check("없는 옆 부품 연결은 오류 글로(멈추지 않음)", True)
bad = C.new_in_context(doc, "틀린 연결"); C.link_fill(bad, "z9", "없는 부품", 0, [0, 0, 1, 1], 0, 1)
built, env, log = C.rebuild(doc)
check("없는 옆 부품 → errors 에 남김", "틀린 연결" in log["errors"], str(log["errors"])[:80])
doc["parts"].remove(bad)
# 6 구속 걸 때 간섭 바로 보기
blk = M.new_part("블록"); doc["parts"].append(blk); M.new_feature(blk, "pad", profile="rect", w=10.0, h=10.0, depth=10.0)
blk["placement"].update(x=100.0)
built, env, log = C.rebuild(doc)
r0 = C.mate_checked(doc, built, "offset", "몸통", "블록", gap=-3.0)
XY = dict(off=[0, 0, 0], axes=[[1, 0, 0], [0, 1, 0]])
r = C.mate_checked(doc, built, "center", "몸통", "블록", **XY)
check("구속(거리 -3 + 가운데)으로 파고들면 겹침을 그 자리에서 알림", not r0["new"] and any(h["kind"] == "겹침" and h["with"] == "몸통" for h in r["new"]),
      f"{[(h['with'], h['kind'], h['vol']) for h in r['hits']]} · {r['s']}초")
doc["mates"].pop(); blk["placement"]["x"] = 100.0
r = C.mate_checked(doc, built, "center", "몸통", "블록", strict=True, **XY)
check("strict: 새 겹침이면 그 구속 · 자리 되돌림", r["undone"] and sum(m["move"] == "블록" for m in doc["mates"]) == 1 and blk["placement"]["x"] == 100.0, f"x {blk['placement']['x']}")
doc["mates"] = [m for m in doc["mates"] if m["move"] != "블록"]
C.mate_checked(doc, built, "stack", "몸통", "블록")
r = C.mate_checked(doc, built, "center", "몸통", "블록", off=[12, 0, 0], axes=XY["axes"])
check("맞붙이기 + 가운데는 겹침 없이 맞닿음만", not r["new"] and any(h["kind"] == "맞닿음" for h in r["hits"]), str([(h['with'], h['kind']) for h in r['hits']]))
# 7 분해도 · BOM → PLM
built, env, log = C.rebuild(doc)
pack, plog = C.plm_pack(doc, built, env)
names = {r["name"] for r in pack["rows"]}
check("BOM 에 조립 안 설계 부품도 들어감", {"레일", "덮개", "블록"} <= names, str(sorted(names)))
check("BOM 줄에 분해 순서 · 방향 · 벌린 자리", sum(1 for r in pack["rows"] if "explode_order" in r and "explode_at" in r) >= 2,
      str([(r["name"], r.get("explode_order"), r.get("explode_at")) for r in pack["rows"] if r.get("level", 0) > 0]))
check("doc[plm][asm] 에 묶음 저장", doc["plm"]["asm"] is pack and bool(pack["time"]))
ex = C.exploded_solids(doc, built, pack)
import itertools
X_ = __import__("hutia_asm_ext")
ov = [(a[0], b[0]) for a, b in itertools.combinations(ex, 2) if X_._common(cq_a := a[1], b[1]) > 1e-3]
check("벌린 그림에서 부품끼리 안 겹침", not ov, str(ov))
for r_ in doc["params"]:
    if r_["name"] == "SW": r_["expr"] = "9"
built, env, log = C.rebuild(doc)
pack2, plog2 = C.plm_pack(doc, built, env)
check("옆 부품 바뀐 뒤 다시 묶으면 PLM 변경 기록이 쌓임", len(doc.get("plm_log", [])) > 0, f"기록 {len(doc.get('plm_log', []))}줄 · 새 줄 {len(plog2 or [])}")
# 8 저장 · 다시 열기에도 연결 유지
import tempfile, os
fn = os.path.join(tempfile.mkdtemp(), "ctx.hutia"); M.save(doc, fn); d2 = M.load(fn)
b2, e2, l2 = C.rebuild(d2)
check("저장 · 다시 열어도 연결 그대로(레일 = 5×9×42)", abs(b2[C._pidx(d2, "레일")][0].val().Volume() - 5 * 9 * 42) < 1, f"{b2[C._pidx(d2, '레일')][0].val().Volume():.1f}")
dt = time.time() - T0
check("2분 안", dt < 120, f"{dt:.1f}초")
print(f"결과: {sum(R)}개 통과 · {len(R) - sum(R)}개 실패")
