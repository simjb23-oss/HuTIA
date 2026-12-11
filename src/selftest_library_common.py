# 가전 공통 부품 라이브러리 자가시험(박철중 2026-12-11) — 틀 8개를 기본 · 최소 · 최대로 만들어 오류 없음 · 부피가 손 계산과 맞음 ·
# 값 바꾸면 따라옴 · 설계 규칙 · 다른 문서에 넣기(이름 겹침) · 저장/열기.
import sys, os, copy, math, tempfile, time
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_model as M
import hutia_library as L
import hutia_library_common as C

R = []; t0 = time.time()


def ok(n, c, m=""):
    R.append(bool(c)); print(("OK   " if c else "FAIL ") + n, m, flush=True)


def build(d):
    built, env, pe, me = M.rebuild_doc(copy.deepcopy(d))
    errs = [f"파라미터 {k}: {v}" for k, v in (pe or {}).items()] + [f"{p['name']}/{k}: {v}" for p, b in zip(d["parts"], built) for k, v in b[1].items()]
    vols = {p["name"]: (b[0].val().Volume() if b[0] is not None else None) for p, b in zip(d["parts"], built)}
    shapes = {p["name"]: (b[0].val() if b[0] is not None else None) for p, b in zip(d["parts"], built)}
    errs += [f"{n}: 입체 없음" for n, v in vols.items() if not v]
    return errs, vols, shapes


def ring(ro, ri, h):
    return math.pi * (ro * ro - ri * ri) * h


names = [t["name"] for t in C.COMMON]
ok("틀 8개가 라이브러리 목록에 더해짐", all(n in [t["name"] for t in L.list()] for n in names), names)
# 기본값으로 만들기
for t in C.COMMON:
    d = L.make(t["name"]); e, v, _ = build(d)
    ok(f"{t['name']} 기본값으로 만들기 — 오류 없음 · 재질 {d['parts'][0]['material']}", not e, f"{e[:2]} 부피 {[round(x or 0, 1) for x in v.values()]}")
# 손 계산 부피
V = lambda n, **kw: list(build(L.make(n, **kw))[1].values())[0]
v = V("O-링 홈"); cs, sq = 2.0, 22.0; gd, gw = cs * (1 - sq / 100), cs * 1.35
want = ring(15, 10, 8) - ring(15, 15 - gd, gw)
ok("O-링 홈 부피 = 링 − 홈(손 계산)", abs(v - want) < 1e-3 * want, f"{v:.2f} / {want:.2f} · 홈 깊이 {gd:.2f} 폭 {gw:.2f}")
v = V("베어링 자리"); want = ring(15, 11 - 1.5, 10) - ring(11, 11 - 1.5, 7)
ok("베어링 자리 부피(608 하우징)", abs(v - want) < 1e-3 * want, f"{v:.2f} / {want:.2f}")
v = V("고무발"); h = 8.0; R1, R2 = 10.0, 8.5
want = math.pi * h / 3 * (R1 * R1 + R1 * R2 + R2 * R2) - ring(1.75, 0, 8) - ring(3.5, 1.75, 3)
ok("고무발 부피 = 원뿔대 − 구멍 − 머리 자리", abs(v - want) < 1e-3 * want, f"{v:.2f} / {want:.2f}")
d = L.make("나사 보스"); e, vv, sh = build(d); vb = list(vv.values())[0]
core = ring(3, 1.25, 12); rib = 0.5 * (3 + 0.3) * (12 * 0.7) * 1.0
ok("나사 보스 부피 ≈ 원통 + 리브 4 × 삼각(겹침 빼고 ±3%)", abs(vb - (core + 4 * rib)) < 0.03 * (core + 4 * rib), f"{vb:.2f} / {core + 4 * rib:.2f}")
d = L.make("스플라인 커플링"); e, vv, sh = build(d); vs = list(vv.values())[0]
want = ring(5, 0, 15) + 12 * 1.2 * 1.0 * 15
ok("스플라인 축 부피 ≈ 뿌리 원통 + 이 12 × (폭 × 높이 × 길이)(±3%, 곡면 겹침)", abs(vs - want) < 0.03 * want, f"{vs:.2f} / {want:.2f}")
d = L.make("별 커플링"); e, vv, sh = build(d); vj = list(vv.values())[0]
a = math.radians(180 / 3 - 20)
want = ring(15, 4, 10) + 3 * (a / 2) * (15 ** 2 - 6 ** 2) * 8 * (2 * math.sin(a / 2) / a)  # 허브 − 구멍 + 죠(부채꼴 대신 사다리꼴 → 현 길이 비)
ok("별 커플링: 허브 + 죠 3 개 − 축 구멍(±5%)", not e and abs(vj - want) < 0.05 * want, f"{vj:.2f} / {want:.2f}")
d = L.make("코드 부싱"); e, vv, sh = build(d)
ok("코드 부싱 만들어짐 · 가운데 코드 구멍(지름 6 관통)", not e and sh["코드 부싱"].isInside((0, 0, 5)) is False and sh["코드 부싱"].isInside((4.0, 0, 1.0)))
d = L.make("스냅핏"); e, vv, sh = build(d); bb = sh["스냅핏"].BoundingBox()
ok("스냅핏: 훅 끝이 팔 두께 + 걸림 깊이만큼 나옴", not e and abs(bb.xmax - max(1.5 + 0.8, 4.5)) < 1e-6 and abs(bb.zmax - 12) < 1e-6, f"x {bb.xmax:.2f} z {bb.zmax:.2f}")
# 값 바꾸면 따라옴(문서 파라미터 식)
d = L.make("O-링 홈"); next(p for p in d["params"] if p["name"] == "oring_cs")["expr"] = "3"
e, vv, _ = build(d); gd3, gw3 = 3 * 0.78, 3 * 1.35
want = ring(15, 10, 8) - ring(15, 15 - gd3, gw3)
ok("O-링 단면 2 → 3: 홈 깊이 · 폭이 따라옴", not e and abs(list(vv.values())[0] - want) < 1e-3 * want, f"{list(vv.values())[0]:.2f} / {want:.2f}")
d = L.make("스플라인 커플링", spl_n=24, spl_tw=0.8); e, vv, _ = build(d)
ok("스플라인 이 24개로", not e and abs(list(vv.values())[0] - (ring(5, 0, 15) + 24 * 0.8 * 15)) < 0.04 * (ring(5, 0, 15) + 24 * 0.8 * 15), f"{list(vv.values())[0]:.1f}")
d = L.make("별 커플링", jaw_n=4); e, vv, _ = build(d); ok("죠 4개로", not e and list(vv.values())[0] > vj * 0.9, f"{list(vv.values())[0]:.1f}")
# 규칙
r = C.rules("스냅핏"); ok("스냅 변형률 기본 = 1.5·1.5·0.8/144 = 1.25% · PP 기준 안", abs(r[0][1] - 1.25) < 1e-9 and r[0][3], str(r))
r = C.rules("스냅핏", snap_l=5, snap_y=2); ok("팔 5 · 걸림 2 → 변형률 18% · 기준 넘음", not r[0][3], f"{r[0][1]:.1f}%")
r = C.rules("나사 보스", boss_od=10); ok("보스 10 · 밑구멍 2.5 → 벽 3.75 > 1.5 · 싱크 규칙 걸림", not r[0][3], str(r[0]))
r = C.rules("O-링 홈"); ok("O-링 압축 22% · 채움률 ≤ 85%", all(x[3] for x in r), str([(x[0], round(x[1], 1)) for x in r]))
r = C.rules("베어링 자리"); ok("608 하우징 벽 4 · 받침 턱 1.5 ≤ 3.5", all(x[3] for x in r), str(r))
# 범위 밖
try:
    L.make("스플라인 커플링", spl_n=100); ok("이 100개 → 범위 밖 거름", False)
except ValueError as ex:
    ok("이 100개 → 범위 밖 거름", "범위 밖" in str(ex), str(ex))
ok("별칭: 「오링 홈」 · 「베어링」 · 「부싱」 · 「스냅」", all(L.get(a)["name"] == C.ALIAS[a] for a in ("오링 홈", "베어링", "부싱", "스냅")))
# 다른 문서에 넣기 — 두 번 넣으면 이름 · 파라미터가 겹치지 않게
d = L.make("드럼")
L.insert(d, "베어링 자리"); L.insert(d, "베어링 자리", brg_od=26, brg_w=8)
e, vv, _ = build(d)
pn = [p["name"] for p in d["parts"]]; ps = [p["name"] for p in d["params"]]
ok("드럼 문서에 베어링 자리 두 번 넣기 → 이름 겹침 없음 · 둘 다 만들어짐", not e and len(pn) == 3 and len(set(pn)) == 3 and len(set(ps)) == len(ps), f"{pn} {e[:2]}")
# 저장 · 열기
tmp = os.path.join(tempfile.gettempdir(), "common_parts.hutia"); M.save(d, tmp); d2 = M.load(tmp); e2, vv2, _ = build(d2)
ok("저장 → 열기 후 같은 부피", not e2 and all(abs(vv[k] - vv2[k]) < 1e-6 for k in vv))
n = sum(R); print(f"\n{n}/{len(R)} 통과 · {time.time() - t0:.0f}초")
sys.exit(0 if n == len(R) else 1)
