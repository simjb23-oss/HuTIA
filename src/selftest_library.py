# 0.9 부품 라이브러리 자가시험 — 틀 목록 · 기본/최소/최대로 만들기 · 범위 밖 거르기 · 넣기(이름 겹침) · AI 명령 · 저장/열기 · 패널 (주철민)
# 실행: engine/venv/Scripts/python.exe -I -X utf8 src/selftest_library.py   (1~2분 — 최대값 세트가 무겁다)
import sys, os, copy, json, tempfile
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.pop("ANTHROPIC_API_KEY", None)
import hutia_model as M
import hutia_tags as T
import hutia_ai as AI
AI.CLI_OFF = True   # 이 PC 의 Claude 로그인은 시험에서 쓰지 않는다
import hutia_library as L

bad = 0
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out", "library")
os.makedirs(OUT, exist_ok=True)


def ok(n, c, m=""):
    global bad
    if not c:
        bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


def build(d):
    """다시 만들기 → (오류 목록, {부품: 부피})."""
    built, env, pe, me = M.rebuild_doc(copy.deepcopy(d))
    errs = [f"파라미터 {k}: {v}" for k, v in (pe or {}).items()] + [f"{p['name']}/{k}: {v}" for p, b in zip(d["parts"], built) for k, v in b[1].items()] \
        + [f"구속 {k}: {v}" for k, v in (me or {}).items()]
    vols = {p["name"]: (round(b[0].val().Volume(), 3) if b[0] is not None else None) for p, b in zip(d["parts"], built)}
    errs += [f"{n}: 입체 없음" for n, v in vols.items() if not v]
    return errs, vols


def plain(d):
    return json.dumps(AI._plain(d), sort_keys=True, ensure_ascii=False)


# ── 틀 목록 ──
TL = L.list()
names = [t["name"] for t in TL]
ok("틀 9개: 드럼 · 스크류 · 스트레이너 · 뚜껑 · 착즙기 4종 세트 · 받침 트레이 · 회전솔 · 착즙통 받침 · 주스 컵",
   {"드럼", "스크류", "스트레이너", "뚜껑", "착즙기 4종 세트", "받침 트레이", "회전솔", "착즙통 받침", "주스 컵"} <= set(names), names)   # 공통 부품 틀이 더해짐(박철중 2026-12-11 — hutia_library_common, 시험은 selftest_library_common)
ok("틀마다 이름 · 한 줄 설명 · 파라미터 표(기본값 · 단위 · 최소 · 최대)",
   all(t["desc"] and t["params"] and all({"name", "label", "unit", "default", "min", "max"} <= set(r) and r["min"] <= r["default"] <= r["max"] for r in t["params"]) for t in TL))
ok("세트는 따라오는 값(스트레이너 · 드럼 지름 식)", {d["name"] for d in next(t for t in TL if t["name"] == "착즙기 4종 세트")["derived"]} >= {"strainer_d", "drum_d", "drum_h"})
ok("list() 는 사본(고쳐도 표 그대로)", (TL[0]["params"].clear() or True) and L.list()[0]["params"])

# ── 기본 · 최소 · 최대 ──
for t in L.list():
    for tag, vals in (("기본", {}), ("최소", {r["name"]: r["min"] for r in t["params"]}), ("최대", {r["name"]: r["max"] for r in t["params"]})):
        d = L.make(t["name"], **vals)
        e, v = build(d)
        ok(f"{t['name']} {tag}값: 오류 없이 만들어짐", not e, e[:2])
        if tag == "기본":
            d2 = copy.deepcopy(d); d2["params"][0]["expr"] = f"{float(d2['params'][0]['expr']) * 1.05:g}"
            e2, v2 = build(d2)
            ok(f"{t['name']} 다시 만들기(첫 파라미터 +5%): 오류 없음 · 모양 바뀜", not e2 and v2 != v, e2[:2])

# ── 태그: 처음부터 사람 말 ──
S = L.make("착즙기 4종 세트")
idx = {x["addr"] for x in T.index(S, M.eval_params(S)[0])}
for a in ("드럼/몸통.지름", "드럼/배수 구멍.개수", "드럼/벽.두께", "드럼/리브 배열.리브 개수", "스크류/스크류 날.피치",
          "뚜껑/투입구.지름", "스트레이너/거름 구멍 단.단 수"):
    ok(f"  주소 {a}", a in idx)
tags = [f["tag"] for p in S["parts"] for f in p["features"] if f.get("tag")]
ok("태그는 사람이 단 것(user) — auto_tag 가 덮지 않음", tags and all(t.get("user") for t in tags) and T.auto_tag(S) == 0)
ok("다른 말: 투입구 · 스크류 날 · 배수 구멍", any("투입 구멍" in t["aliases"] for t in tags) and any("나선 날" in t["aliases"] for t in tags) and any("즙 구멍" in t["aliases"] for t in tags))
ok("파라미터 표에 말 · 단위 · 범위", all("label" in r for r in S["params"]) and next(r for r in S["params"] if r["name"] == "pitch")["max"] == 30.0)

# ── 범위 밖 · 이상한 값 ──
for *args, want in ((("드럼",), {"drum_d": 10}, "범위 밖"), (("드럼",), {"drum_d": 1000}, "범위 밖"), (("드럼",), {"드럼 지름": 59.9}, "범위 밖"),
                   (("드럼",), {"손잡이": 3}, "없는 값"), (("드럼",), {"drum_d": "크게"}, "숫자가 아닙니다"),
                   (("드럼",), {"drain_n": 8.5}, "정수"), (("믹서기",), {}, "없는 틀"), (("받침 트레이",), {"tray_t": 0}, "범위 밖")):
    try:
        L.make(*args[0], **args[1]); ok(f"걸러냄: {args[0][0]} {args[1]}", False)
    except ValueError as e:
        ok(f"걸러냄: {args[0][0]} {args[1]} → {want}", want in str(e), e)
d = L.make("드럼", **{"드럼 지름": 100, "배수 구멍 개수": 8})
ok("값은 말(「드럼 지름」)로도", next(r["expr"] for r in d["params"] if r["name"] == "drum_d") == "100" and next(r["expr"] for r in d["params"] if r["name"] == "drain_n") == "8")
ok("다른 이름으로도 틀 찾기(트레이 · 세트)", L.make("트레이")["parts"][0]["name"] == "받침 트레이" and len(L.make("세트")["parts"]) == 4)

# ── 세트 넣은 뒤 AI 명령 ──
doc = M.new_doc(); r = L.insert(doc, "착즙기 4종 세트")
ok("빈 문서에 세트 넣기: 빈 「부품.1」 자리를 씀 · 4부품 · 구속 6", [p["name"] for p in doc["parts"]] == ["드럼", "스트레이너", "스크류", "뚜껑"] and len(doc["mates"]) == 6 and not r["params"], r)
base = plain(doc)
p = AI.check_plan(doc, ["드럼 지름 130으로"])
ok("AI 「드럼 지름 130으로」: 통과 · 파라미터 drum_d", len(p["ok"]) == 1 and p["ok"][0]["result"]["addr"] == "드럼/몸통.지름" and p["ok"][0]["result"]["target"] == "param" and plain(doc) == base, p)
AI.run_plan(doc, p, text="드럼 지름 130으로")
env = M.eval_params(doc)[0]
e, v = build(doc)
ok("실행: drum_d 130 · 뚜껑도 따라옴 · 오류 없음", env["drum_d"] == 130 and not e, e[:2])
lid_r = M.resolve("=drum_d/2 + 2", env)
ok("뚜껑 반지름 = 130/2 + 2", lid_r == 67)
for c, want in (("배수 구멍 8개", ("드럼/배수 구멍.개수", 8)), ("스크류 피치 +2", ("스크류/스크류 날.피치", 16)),
                ("뚜껑 투입구 지름 25로", ("뚜껑/투입구.지름", 25)), ("드럼 리브 10개", ("드럼/리브 배열.리브 개수", 10)),
                ("드럼 벽 두께 3으로", ("드럼/벽.두께", 3))):
    p = AI.check_plan(doc, [c])
    good = len(p["ok"]) == 1 and p["ok"][0]["result"]["addr"] == want[0] and p["ok"][0]["result"]["new"] == want[1]
    ok(f"  AI 「{c}」 → {want[0]} = {want[1]}", good, p["bad"] or p["ok"][0]["result"])
    if good:
        AI.run_plan(doc, p, text=c)
e, v = build(doc)
ok("명령 5개 더 실행한 뒤에도 오류 없음", not e, e[:2])
p = AI.check_plan(doc, ["뚜껑 모따기 빼", "스크류 모따기 빼"])
ok("빼기: 없는 것은 거르고 있는 것은 통과", len(p["ok"]) == 1 and p["ok"][0]["result"]["addr"] == "스크류/모따기", p)

# ── 2차: 새 틀 3개 — 말 명령 ──
for tname, cmds in (("회전솔", (("회전솔 지름 90으로", "회전솔/고리.지름", "brush_d", 90), ("회전솔 솔대 4개", "회전솔/솔대 배열.솔대 개수", "arm_n", 4),
                                ("회전솔 고리 높이 8로", "회전솔/고리.고리 높이", "ring_h", 8))),
                    ("착즙통 받침", (("착즙통 받침 지름 120으로", "착즙통 받침/몸통.지름", "base_d", 120), ("받침 주스 출구 지름 12로", "착즙통 받침/주스 출구.출구 지름", "out_d", 12),
                                    ("착즙통 받침 벽 두께 3으로", "착즙통 받침/벽.두께", "wall", 3))),
                    ("주스 컵", (("주스 컵 지름 90으로", "주스 컵/몸통.지름", "cup_d", 90), ("컵 높이 130으로", "주스 컵/몸통.높이", "cup_h", 130),
                                ("주스 컵 벽 두께 2.5로", "주스 컵/벽.두께", "wall", 2.5)))):
    dn = M.new_doc(); L.insert(dn, tname)
    if tname == "주스 컵":
        L.insert(dn, "착즙통 받침")   # 다른 부품이 같이 있어도 맞는 곳을 고르나
    for c, addr, pname, val in cmds:
        p = AI.check_plan(dn, [c])
        good = len(p["ok"]) == 1 and p["ok"][0]["result"]["addr"] == addr
        ok(f"  {tname}: 「{c}」 → {addr}", good, p["bad"] or p["ok"][0]["result"]["addr"])
        if good:
            AI.run_plan(dn, p, text=c)
            ok(f"    {pname} = {val:g}", M.eval_params(dn)[0][pname] == val, M.eval_params(dn)[0][pname])
    e, v = build(dn)
    ok(f"  {tname}: 명령 3개 뒤 다시 만들기 오류 없음", not e, e[:2])
b = L.make("회전솔"); bb = M.rebuild(b["parts"][0], env=M.eval_params(b)[0])[0].val().BoundingBox()
ok("회전솔: 위 고리가 꼭대기(높이 = brush_h)", abs(bb.zmax - 80) < 1e-6 and abs(bb.xlen - 72) < 1e-6, (bb.zmax, bb.xlen))
c = L.make("주스 컵"); cb = M.rebuild(c["parts"][0], env=M.eval_params(c)[0])[0].val().BoundingBox()
ok("주스 컵: 손잡이가 컵 밖으로(가로 = 지름/2 + 반지름 + 손잡이 폭)", abs(cb.xmax - (40 + 22)) < 1e-6 and abs(cb.xmin + 40) < 1e-6, (cb.xmin, cb.xmax))

# 받침 트레이 — 테두리 높이 · 물 빠짐 구멍도 식(2차)
tr = L.make("받침 트레이")
sm = tr["parts"][0]["sheet"]
ok("트레이 기록: 플랜지 h = =tray_h · 구멍 d = =tray_hole", all(f["h"] == "=tray_h" for f in sm["flanges"]) and sm["holes"][0]["d"] == "=tray_hole")
def tray_box(d):
    s = M.rebuild(d["parts"][0], env=M.eval_params(d)[0])[0].val()
    return round(s.BoundingBox().zlen, 6), round(s.Volume(), 3), len(s.Faces())
z0, v0, f0 = tray_box(tr)
for r in tr["params"]:
    if r["name"] == "tray_h":
        r["expr"] = "25"
z1, v1, f1 = tray_box(tr)
ok("tray_h 15 → 25: 테두리가 10 높아짐", abs((z1 - z0) - 10) < 1e-6 and v1 > v0, (z0, z1))
p = AI.check_plan(tr, ["tray_h 30으로"])
ok("말로도: 「tray_h 30으로」", len(p["ok"]) == 1 and p["ok"][0]["result"]["addr"] == "파라미터/tray_h", p["bad"])
for r in tr["params"]:
    if r["name"] == "tray_hole":
        r["expr"] = "0"
z2, v2, f2 = tray_box(tr)
ok("tray_hole 0 → 구멍 없음(면 하나 줄고 부피 늘어남)", f2 == f1 - 1 and v2 > v1, (f1, f2))
ok("resolve_sheet: 원본 기록은 식 그대로", sm["flanges"][0]["h"] == "=tray_h" and M.resolve_sheet(sm, M.eval_params(tr)[0])["flanges"][0]["h"] == 25.0)
ok("「테두리 높이(만들 때만)」 꼬리표 없어짐", next(r for r in L.list() if r["name"] == "받침 트레이")["params"][3]["label"] == "테두리 높이")

# ── 넣기: 이름 겹침 ──
r = L.insert(doc, "드럼", drum_d=90)
ok("드럼 하나 더: 부품 「드럼 2」", r["parts"] == ["드럼 2"] and doc["parts"][-1]["name"] == "드럼 2", r)
ok("겹친 파라미터는 _b 로", r["params"].get("drum_d") == "drum_d_b" and r["params"].get("wall") == "wall_b" and "pitch" not in r["params"], r["params"])
f = doc["parts"][-1]["features"]
ok("새 드럼의 식도 새 이름(=drum_d_b) · 리브 스케치 구속까지", f[0]["params"]["d"] == "=drum_d_b" and "drum_d_b" in json.dumps(f[2]["params"]["sk"]["cons"]) and "wall_b" in f[2]["params"]["sk"]["cons"][0][2])
env = M.eval_params(doc)[0]
ok("값: drum_d 130 그대로 · drum_d_b 90", env["drum_d"] == 130 and env["drum_d_b"] == 90)
ok("새 부품은 옆에(x +200)", doc["parts"][-1]["placement"]["x"] >= 200)
e, v = build(doc)
ok("넣은 뒤 다시 만들기 오류 없음", not e, e[:2])
p = AI.check_plan(doc, ["드럼 2 지름 100으로"])
ok("「드럼 2 지름 100으로」 → 드럼 2 의 지름만 100(부품 이름 속 숫자는 건너뜀)", len(p["ok"]) == 1 and p["ok"][0]["result"]["addr"] == "드럼 2/몸통.지름" and p["ok"][0]["result"]["new"] == 100, p)
p = AI.check_plan(doc, ["drum_d_b 100으로"])
ok("새 드럼은 파라미터 이름으로 고침(drum_d_b 100으로)", len(p["ok"]) == 1 and p["ok"][0]["result"]["addr"] == "파라미터/drum_d_b", p["bad"] or p["ok"][0]["result"]["addr"])
r = L.insert(doc, "착즙기 4종 세트")
ok("세트 한 번 더: 「드럼 3」 · 「스크류 2」 … · 구속도 새 이름", r["parts"] == ["드럼 3", "스트레이너 2", "스크류 2", "뚜껑 2"]
   and {m["base"] for m in doc["mates"][6:]} == {"드럼 3"} and doc["mates"][7]["gap"] == "=-(drum_h_c - wall_c)", (r["parts"], doc["mates"][7]))
ok("따라오는 식도 새 이름: drum_d_c = strainer_d_b + 30", next(x["expr"] for x in doc["params"] if x["name"] == "drum_d_c") == "strainer_d_b + 30")
ok("기록: doc[\"library\"] 3줄", [x["template"] for x in doc["library"]] == ["착즙기 4종 세트", "드럼", "착즙기 4종 세트"])
try:
    L.insert(doc, "드럼", drum_d=5); ok("넣기도 범위 밖 거름", False)
except ValueError as e:
    ok("넣기도 범위 밖 거름 · 문서 그대로", "범위 밖" in str(e) and len(doc["parts"]) == 9)

# ── 저장 · 열기 ──
tmp = tempfile.mkdtemp(); pa = os.path.join(tmp, "lib.hutia")
before = build(doc)
M.save(doc, pa); dl = M.load(pa)
ok("저장 · 열기: 기록이 같음", plain(dl) == plain(doc))
after = build(dl)
ok("저장 · 열기: 다시 만든 부피가 같음 · 오류 없음", after == before and not after[0], after[0][:2])
tr = L.make("받침 트레이"); pt = os.path.join(tmp, "tray.hutia"); M.save(tr, pt)
ok("판금 트레이도 저장 · 열기 같음", plain(M.load(pt)) == plain(tr) and build(M.load(pt)) == build(tr))

# ── 패널 ──
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont
app = QApplication.instance() or QApplication(sys.argv)
app.setFont(QFont("Malgun Gothic", 9))
import hutia_library_ui as LU
d0 = M.new_doc()
lib = LU.LibraryPanel(None, d0); lib.preview_async = False; lib.resize(300, 720)
ok("패널: 틀 17개 이상(기존 9 + 공통 부품 8 + 뒤에 더해지는 틀)", lib.list_w.count() >= 17)   # 공통 부품(박철중 2026-12-11) — 개수 고정하지 않음
lib.list_w.setCurrentRow(names.index("드럼"))
ok("드럼 고르면 값 칸 7개(기본값)", len(lib.edits) == 7 and lib.values()["drum_d"] == 78.0 and lib.values()["drain_n"] == 12)
lib.preview()
ok("미리 보기 그림", lib.pic.pixmap() is not None and not lib.pic.pixmap().isNull() and "선" in lib.msg.text(), lib.msg.text())
lib.edits["drum_d"].setValue(5000)
ok("값 칸은 범위로 묶임(5000 → 160)", lib.values()["drum_d"] == 160.0)
lib.edits["drum_d"].setValue(100); lib.preview()
seen = []
lib.inserting.connect(lambda n: seen.append(("before", n, len(d0["parts"][0]["features"]))))
lib.inserted.connect(lambda r: seen.append(("after", r["parts"])))
res = lib.insert()
ok("[넣기]: 빈 문서 → 드럼(지름 100) · 신호 차례", res and [p["name"] for p in d0["parts"]] == ["드럼"] and M.eval_params(d0)[0]["drum_d"] == 100
   and seen == [("before", "드럼", 0), ("after", ["드럼"])], (seen, lib.msg.text()))
lib.show(); app.processEvents(); lib.grab().save(os.path.join(OUT, "01_drum.png"))
lib.list_w.setCurrentRow(names.index("착즙기 4종 세트")); app.processEvents(); lib.grab().save(os.path.join(OUT, "02_set.png"))
res = lib.insert()
ok("[넣기] 세트: 드럼 2 · 겹친 파라미터 이름 바뀜 안내", res and "드럼 2" in res["parts"] and "→" in lib.msg.text(), lib.msg.text())
lib.list_w.setCurrentRow(names.index("받침 트레이")); app.processEvents(); lib.grab().save(os.path.join(OUT, "03_tray.png"))
lib.list_w.setCurrentRow(names.index("스크류")); app.processEvents(); lib.grab().save(os.path.join(OUT, "04_screw.png"))
e, v = build(d0)
ok("패널로 넣은 문서도 오류 없음", not e, e[:2])

print("결과:", "모두 통과" if not bad else f"실패 {bad}개")
sys.exit(1 if bad else 0)
