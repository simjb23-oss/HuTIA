# hutia_rebuild_cache 자체 시험: 캐시 켬/끔 결과가 같은지(부피 · 경계 상자 · 면 수 · errors · warn · 도구) + 빠른지.
#   python selftest_rebuild_cache.py        → 캐시 시험
#   python selftest_rebuild_cache.py pd     → install() 한 상태로 selftest_partdesign.py · selftest_pd_more.py 돌리기
import copy, os, runpy, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
import hutia_model as M
import hutia_rebuild_cache as C

if len(sys.argv) > 1 and sys.argv[1] == "pd":
    C.install()
    here = os.path.dirname(os.path.abspath(__file__))
    rc = 0
    for name in ("selftest_partdesign.py", "selftest_pd_more.py"):
        print(f"=== {name} (캐시 켬) ===", flush=True)
        try:
            runpy.run_path(os.path.join(here, name), run_name="__main__")
        except SystemExit as e:
            if e.code not in (None, 0):
                rc = 1
                print(f"실패: {name} 끝 코드 {e.code}", flush=True)
    print("캐시:", C.STATS, "크기", C.size(), "M.rebuild 캐시판:", M.rebuild is C.rebuild or getattr(sys.modules.get("hutia_multibody"), "_orig_rebuild", None) is C.rebuild)
    sys.exit(rc)

ok = 0; bad = []


def check(name, cond, info=""):
    global ok
    if cond:
        ok += 1; print("통과", name, info, flush=True)
    else:
        bad.append(name); print("실패", name, info, flush=True)


def sig(out, part):
    s, errs, tools = out
    if s is None:
        geo = None
    else:
        v = s.val(); bb = v.BoundingBox()
        geo = (round(v.Volume(), 6), tuple(round(x, 6) for x in (bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax)), len(v.Faces()))
    ctx = part.get("_ctx") or {}
    return (geo, sorted(errs.items()), sorted((k, str(v)) for k, v in part.get("_warn", {}).items()), sorted(tools),
            sorted(ctx.get("sketches", {})), sorted(ctx.get("planes", {})))


def ref(part, **kw):   # 정답 = 원래 함수(캐시 없음)
    return sig(C._core(part, **kw), part)


def got(part, **kw):
    return sig(M.rebuild(part, **kw), part)


def same(part, **kw):
    a = ref(part, **kw); b = got(part, **kw)
    return a == b, (a if a != b else ""), (b if a != b else "")


def box(heavy=False, env_names=False):
    d = M.new_doc(); p = d["parts"][0]
    F = lambda ty, **k: M.new_feature(p, ty, **k)
    F("pad", profile="rect", w=120.0, h=80.0, depth=40.0)                      # 1 돌출
    F("fillet", r=8.0, sel="|Z")                                               # 2 필렛
    F("draft", angle=1.0, sel="auto")                                          # 3 구배
    F("shell", t="=wall" if env_names else 2.0, open=">Z")                     # 4 쉘
    for x, y in ((-45, -25), (45, -25), (-45, 25), (45, 25)):                  # 5~8 보스 4
        F("mboss", x=float(x), y=float(y), od=8.0, hole=3.0, h=20.0, gussets=4.0 if heavy else 0.0)
    F("mrib", x0=-50.0, y0=0.0, x1=50.0, y1=0.0, t=1.5, h=15.0)               # 9 리브
    F("snap", x=0.0, y=30.0, z0=2.0, angle=90.0)                               # 10 스냅핏
    sl = F("pad", profile="rect", w=30.0, h=2.0, x=0.0, y=-30.0, z=-1.0, depth=5.0)  # 11 슬릿(빼기)
    sl["op"] = "cut"
    F("lpattern", feature=sl["id"], n=10.0 if heavy else 4.0, dx=0.0, dy=5.0, dz=0.0)  # 12 슬릿 패턴
    F("chamfer", d=0.5, sel=">Z")                                              # 13 모따기
    F("hole", d="=hd" if env_names else 5.0, x=30.0, y=0.0)                    # 14 구멍
    return d, p


C.install()
check("install: M.rebuild 바꿔 끼움", M.rebuild is C.rebuild and C._core is not None and C._core.__module__ == "hutia_model",
      f"바꾼 곳 {[(getattr(m, '__name__', m), n) for m, n, _ in C._patched]}")

# ── 가벼운 14단계 상자: 모든 upto · before 에서 켬/끔 동일
d, p = box()
C.clear()
r_all = all(ref(p, upto=f["id"]) == got(p, upto=f["id"]) for f in p["features"]) and same(p)[0]
check("14단계 상자 모든 upto 켬/끔 동일", r_all)
r_bef = all(ref(p, upto=f["id"], before=True) == got(p, upto=f["id"], before=True) for f in p["features"])
check("14단계 상자 모든 before 켬/끔 동일", r_bef)
a0 = dict(C.STATS); got(p)
check("고친 것 없으면 다시 만들기 0단계", C.STATS["applied"] == a0["applied"], f"{C.STATS}")

# 중간 피처 고침(쉘 두께)
p["features"][3]["params"]["t"] = 2.5
a0 = C.STATS["applied"]; e = same(p)
check("중간 피처(쉘) 고침 후 동일 · 쉘부터만 다시", e[0] and C.STATS["applied"] - a0 == 11, f"다시 한 단계 {C.STATS['applied'] - a0}")
# 끄기
p["features"][8]["suppressed"] = True
check("리브 끄기 후 동일", same(p)[0])
p["features"][8]["suppressed"] = False
a0 = C.STATS["applied"]; e = same(p)
check("다시 켜면 캐시에서 바로(0단계)", e[0] and C.STATS["applied"] == a0)
# 순서 바꾸기(리브 ↔ 스냅핏)
fs = p["features"]; fs[8], fs[9] = fs[9], fs[8]
check("순서 바꾸기(리브↔스냅핏) 후 동일", same(p)[0])
fs[8], fs[9] = fs[9], fs[8]
# 지우기(보스 하나)
gone = fs.pop(5)
check("지우기(보스 하나) 후 동일", same(p)[0])
fs.insert(5, gone)
# 오류 난 피처 뒤 이어 가기
badf = M.new_feature(p, "lpattern", feature="없는것", n=3.0, dx=5.0, dy=0.0, dz=0.0)
fs.insert(6, fs.pop())
e = same(p); r = M.rebuild(p)
check("오류 피처 뒤 이어 가기 동일(오류 표시 유지)", e[0] and badf["id"] in r[1])
fs[13]["params"]["d"] = 0.7    # 오류 뒤 피처 고침
check("오류 피처 뒤쪽 고침 후 동일", same(p)[0] and same(p, upto=fs[10]["id"])[0])
fs.pop(6)

# ── 파라미터 표 값 바꾸기
d, p = box(env_names=True)
d["params"] = [{"name": "wall", "expr": "2"}, {"name": "hd", "expr": "4"}, {"name": "hdd", "expr": "hd + 1"}]
p["features"][-1]["params"]["d"] = "=hdd"
env = M.eval_params(d)[0]
same(p, env=env)
d["params"][1]["expr"] = "6"; env = M.eval_params(d)[0]
a0 = C.STATS["applied"]; e = same(p, env=env)
check("파라미터 hd 바꿈(구멍만 씀) → 동일 · 마지막 1단계만", e[0] and C.STATS["applied"] - a0 == 1, f"{C.STATS['applied'] - a0}단계")
d["params"][0]["expr"] = "3"; env = M.eval_params(d)[0]
a0 = C.STATS["applied"]; e = same(p, env=env)
check("파라미터 wall 바꿈(쉘이 씀) → 동일 · 쉘부터", e[0] and C.STATS["applied"] - a0 == 11, f"{C.STATS['applied'] - a0}단계")

# ── 주서기 문서(스케치 · 스윕 · 원형 패턴 · 이름 치수)
import juicer_parts as J
jd = J.juicer_doc(); jenv = M.eval_params(jd)[0]
ok_j = True
for jp in jd["parts"]:
    for f in jp["features"]:
        if ref(jp, upto=f["id"], env=jenv) != got(jp, upto=f["id"], env=jenv):
            ok_j = False; print("  다름:", jp["name"], f["id"])
check("주서기 부품 4개 모든 upto 켬/끔 동일", ok_j)
for q in jd["params"]:
    if q["name"] == "screw_d":
        q["expr"] = "44"
jenv = M.eval_params(jd)[0]
check("주서기 파라미터 screw_d 바꿈 후 모든 부품 동일", all(same(jp, env=jenv)[0] for jp in jd["parts"]))
jp = jd["parts"][0]; jp["features"][-1]["params"]["d"] = 9.0 if "d" in jp["features"][-1]["params"] else 1.0
check("주서기 드럼 마지막 피처 고침 후 동일", same(jp, env=jenv)[0])

# ── 돌려준 것을 고쳐도 캐시가 안 다침
d, p = box()
r1 = got(p); out = M.rebuild(p); out[2].clear(); p["_ctx"]["sketches"]["x"] = 1; p["_warn"]["zz"] = "x"
check("돌려준 dict 를 고쳐도 다음 결과 그대로", got(p) == r1)

# ── STEP 파일이 바뀌면 다시 읽음
tmp = tempfile.mkdtemp(); sp = os.path.join(tmp, "블록.step")
cq.exporters.export(cq.Workplane().box(10, 10, 10), sp)
sd = M.new_doc(); spp = sd["parts"][0]; M.new_feature(spp, "step", path=sp); M.new_feature(spp, "hole", d=2.0, x=0.0, y=0.0)
got(spp, base_dir=tmp)
time.sleep(0.05); cq.exporters.export(cq.Workplane().box(20, 10, 10), sp)
check("STEP 파일 바뀜 → 새로 읽어 동일", same(spp, base_dir=tmp)[0] and got(spp, base_dir=tmp)[0][0] > 1900)

# ── LRU 크기 제한
C.MAX_STEPS = 5; C.clear()
d, p = box(); e = same(p); d, p = box(); p["features"][3]["params"]["t"] = 3.0; e2 = same(p)
check("LRU 크기 제한(5) 지킴 · 결과 동일", e[0] and e2[0] and C.size() <= 5, f"크기 {C.size()}")
C.MAX_STEPS = 300

# ── 끄기 스위치
C.ENABLED = False; d, p = box(); b0 = C.STATS["bypass"]; e = same(p); C.ENABLED = True
check("ENABLED=False 면 원래 함수 그대로", e[0] and C.STATS["bypass"] == b0 + 1)

# ── 무거운 14단계 사출 상자(거싯 보스 · 슬릿 10개): 속도
C.clear()
d, p = box(heavy=True)
def timed(fn):  # 다시 만들기 시간만(부피 · 면 수 재기는 빼고)
    t = time.time(); out = fn(p); return out, time.time() - t
o, t_full = timed(M.rebuild); r0 = sig(o, p)
p["features"][-1]["params"]["d"] = 6.0                # 마지막 피처(구멍 지름) 고침
o, t_last = timed(M.rebuild); r1 = sig(o, p)
p["features"][-1]["params"]["x"] = 25.0               # 한 번 더
o, t_last2 = timed(M.rebuild); r2 = sig(o, p)
o, t_ref = timed(C._core); rr = sig(o, p)
check("무거운 상자 마지막 피처 고침 결과 동일", rr == r2)
check("무거운 상자 마지막 피처 고침 5배 이상 빠름", t_full / max(t_last, t_last2) >= 5,
      f"처음 전체 {t_full:.2f}초 · 캐시 없이 다시 {t_ref:.2f}초 → 마지막 단계 고침 {t_last:.2f}초 / {t_last2:.2f}초 ({t_full / max(t_last, t_last2):.0f}배)")
p["features"][9]["params"]["L"] = 11.0                # 스냅핏(10번째) 고침 — 뒤 4단계만
o, t_mid = timed(M.rebuild); r3 = sig(o, p)
check("무거운 상자 10번째(스냅핏) 고침 동일", ref(p) == r3, f"{t_mid:.2f}초")

# ── 빼기 · 다시 끼우기 · hutia_multibody(원래 함수를 따로 든 모듈)와 함께
C.uninstall()
check("uninstall: 원래 M.rebuild 로", M.rebuild is C._core)
import hutia_partdesign as P  # noqa: E402  (hutia_multibody 가 M.rebuild 를 감쌈)
MB = sys.modules["hutia_multibody"]
C.install()
check("multibody 뒤에 install: 감싼 것 아래(MB._orig_rebuild)에 끼움", MB._orig_rebuild is C.rebuild and M.rebuild is MB._rebuild)
d, p = box(); e = same(p); e2 = (sig(P.build(p), p) == got(p))
check("multibody 감싼 상태에서도 동일", e[0] and e2)
C.uninstall()
check("uninstall 뒤 MB._orig_rebuild 도 원래대로", MB._orig_rebuild is C._core)

print(f"\n결과 {ok}/{ok + len(bad)}", "실패: " + ", ".join(bad) if bad else "전부 통과", flush=True)
sys.exit(1 if bad else 0)
