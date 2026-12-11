# 휴티아 3D 공차 의미 검사 시험(주철민) — engine/venv/Scripts/python.exe -I -X utf8 src/selftest_fta_check.py
# 규칙마다 위반 예 · 정상 예 + 실제 드럼 auto_annotate 결과 검사 + 자동 고침 뒤 오류 0
import sys, os, copy
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_fta_check as C

bad = 0
n_ok = 0


def ok(n, c, m=""):
    global bad, n_ok
    if not c: bad += 1
    else: n_ok += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


# ───────── 기본(정상) 주석 — hutia_fta.auto_annotate 와 같은 모양 ─────────
PLANE_A = {"type": "plane", "normal": -1, "z": 0.0}
TOP = {"type": "plane", "normal": 1, "z": 100.0}
CYL_B = {"type": "cyl", "outer": True, "d": 80.0}
HOLES = {"type": "cyl", "outer": False, "d": 4.0, "n": 6}


def base():
    return [
        {"id": "FTA.1", "kind": "datum", "key": "A", "letter": "A", "name": "바닥면", "face": dict(PLANE_A), "status": "ok"},
        {"id": "FTA.2", "kind": "datum", "key": "B", "letter": "B", "name": "바깥 지름 축", "face": dict(CYL_B), "status": "ok"},
        {"id": "FTA.3", "kind": "dim", "key": "height", "value": 100.0, "tol": None,
         "face": {"type": "plane", "normal": -1, "z": 0.0, "pair": 100.0}, "status": "ok"},
        {"id": "FTA.4", "kind": "dim", "key": "outer_d", "value": 80.0, "tol": None, "face": dict(CYL_B), "status": "ok"},
        {"id": "FTA.5", "kind": "gdt", "key": "flatness", "value": 0.05, "datums": [], "dia": False, "face": dict(PLANE_A), "status": "ok"},
        {"id": "FTA.6", "kind": "gdt", "key": "parallelism", "value": 0.1, "datums": ["A"], "dia": False, "face": dict(TOP), "status": "ok"},
        {"id": "FTA.7", "kind": "gdt", "key": "runout", "value": 0.1, "datums": ["B"], "dia": False, "face": dict(CYL_B), "status": "ok"},
        {"id": "FTA.8", "kind": "gdt", "key": "perpendicularity", "value": 0.1, "datums": ["A"], "dia": True, "face": dict(CYL_B), "status": "ok"},
    ]


def get(anns, i):
    return next(a for a in anns if a["id"] == i)


def rules(anns):
    return {i["rule"] for i in C.check(anns)}


def case(rule, mutate, expect=True, name=""):
    an = base(); mutate(an)
    r = rules(an)
    ok(f"{rule} {'위반' if expect else '정상'} — {name}", (rule in r) == expect, sorted(r))


def add(an, **kw):
    a = {"id": f"FTA.{len(an) + 1}", "status": "ok", "kind": "gdt", "dia": False, "datums": []}
    a.update(kw); an.append(a); return a


# 0. 기본은 문제 없음
r = C.check(base())
ok("기본 주석 — 문제 0", r == [], [i["rule"] for i in r])

# D01 형상 공차에 데이텀
case("FTA-D01", lambda an: get(an, "FTA.5").update(datums=["A"]), True, "평면도 | A")
case("FTA-D01", lambda an: add(an, key="cylindricity", value=0.02, face=dict(CYL_B)), False, "원통도 데이텀 없음")
case("FTA-D01", lambda an: add(an, key="circularity", value=0.02, datums=["B"], face=dict(CYL_B)), True, "진원도 | B")
# D02 데이텀 필요
case("FTA-D02", lambda an: get(an, "FTA.6").update(datums=[]), True, "평행도 데이텀 없음")
case("FTA-D02", lambda an: get(an, "FTA.7").update(datums=[]), True, "흔들림 데이텀 없음")
case("FTA-D02", lambda an: None, False, "평행도 | A")
# D03 순서 중복
case("FTA-D03", lambda an: get(an, "FTA.6").update(datums=["A", "A"]), True, "A | A")
case("FTA-D03", lambda an: get(an, "FTA.8").update(datums=["A", "B"]), False, "A | B")
# D04 없는 데이텀
case("FTA-D04", lambda an: get(an, "FTA.6").update(datums=["C"]), True, "C 없음")
case("FTA-D04", lambda an: get(an, "FTA.6").update(datums=["A"]), False, "A 있음")
# D05 자유도 — 구멍 무리 위치도
POS = dict(key="position", value=0.2, dia=True, face=dict(HOLES), ted=True)
case("FTA-D05", lambda an: (add(an, **dict(POS, datums=["A", "B"])), an.append({"id": "FTA.10", "kind": "dim", "key": "hole_d", "value": 4.0, "tol": 0.1, "face": dict(HOLES), "status": "ok"})),
     True, "구멍 무리 A | B — 회전 남음")


def three_datums(an):
    an.append({"id": "FTA.20", "kind": "datum", "key": "C", "letter": "C", "name": "기준 구멍",
               "face": {"type": "cyl", "outer": False, "d": 6.0, "xy": [30.0, 0.0]}, "status": "ok"})
    an.append({"id": "FTA.21", "kind": "dim", "key": "hole_d", "value": 6.0, "tol": 0.05, "face": {"type": "cyl", "outer": False, "d": 6.0, "xy": [30.0, 0.0]}, "status": "ok"})
    an.append({"id": "FTA.22", "kind": "dim", "key": "hole_d", "value": 4.0, "tol": 0.1, "face": dict(HOLES), "status": "ok"})
    add(an, **dict(POS, datums=["A", "B", "C"]))


case("FTA-D05", three_datums, False, "A | B | C — 6 자유도 다 막음")
case("FTA-D05", lambda an: add(an, key="concentricity", value=0.05, dia=True, datums=["B"],
                               face={"type": "cyl", "outer": True, "d": 80.0, "at": "center"}), False, "동축 원통은 축 둘레 회전 상관없음")
r = C.dof([PLANE_A, {"type": "plane", "n": [1, 0, 0], "z": 0}, {"type": "plane", "n": [0, 1, 0], "z": 0}])
ok("자유도 평면-평면-평면(직교) = 6 막음", r["locked"] == 6 and r["free"] == 0, r)
r = C.dof([PLANE_A, CYL_B])
ok("자유도 평면-축 = 5 막음(축 둘레 회전 남음)", r["locked"] == 5, r)
# D06 쓸모없는 데이텀(평행한 두 평면)
def d06(an):
    an.append({"id": "FTA.30", "kind": "datum", "key": "D", "letter": "D", "name": "윗면", "face": dict(TOP), "status": "ok"})
    get(an, "FTA.8").update(datums=["A", "D"])
case("FTA-D06", d06, True, "A | D 평행 평면")
case("FTA-D06", lambda an: get(an, "FTA.8").update(datums=["A", "B"]), False, "A | B")
# V01 0 이하
case("FTA-V01", lambda an: get(an, "FTA.5").update(value=0.0), True, "평면도 0")
case("FTA-V01", lambda an: get(an, "FTA.4").update(tol=[0.0, 0.1]), True, "치수 위 0 / 아래 0.1")
case("FTA-V01", lambda an: get(an, "FTA.4").update(tol=[0.1, 0.0]), False, "치수 +0.1/0")
# V02 지나치게 큼
case("FTA-V02", lambda an: get(an, "FTA.7").update(value=12.0), True, "흔들림 12 (Ø80)")
case("FTA-V02", lambda an: get(an, "FTA.7").update(value=0.3), False, "흔들림 0.3")
# M01 크기 형체 아닌 곳에 Ⓜ
case("FTA-M01", lambda an: get(an, "FTA.6").update(modifier="M"), True, "평면 평행도 Ⓜ")
case("FTA-M01", lambda an: get(an, "FTA.8").update(modifier="M"), False, "원통 직각도 Ⓜ")
case("FTA-M01", lambda an: get(an, "FTA.8").update(datums=["A(M)"]), True, "평면 데이텀 A(M)")
case("FTA-M01", lambda an: add(an, key="concentricity", value=0.05, dia=True, datums=["B(M)"], face={"type": "cyl", "outer": True, "d": 80.0, "at": "center"}),
     False, "원통 데이텀 B(M)")
# M02 수식어 못 쓰는 종류
case("FTA-M02", lambda an: get(an, "FTA.7").update(modifier="M"), True, "흔들림 Ⓜ")
case("FTA-M02", lambda an: None, False, "흔들림 수식어 없음")
# T01 TED
def t01(ted):
    def f(an):
        add(an, **dict(POS, datums=["A", "B"], ted=ted))
        an.append({"id": "FTA.40", "kind": "dim", "key": "hole_d", "value": 4.0, "tol": 0.1, "face": dict(HOLES), "status": "ok"})
    return f
case("FTA-T01", t01(False), True, "위치도 TED 없음")
case("FTA-T01", t01(["PCD 60"]), False, "위치도 TED PCD 60")
# X01 중복
case("FTA-X01", lambda an: add(an, key="parallelism", value=0.2, datums=["A"], face=dict(TOP)), True, "윗면 평행도 둘")
case("FTA-X01", lambda an: add(an, key="flatness", value=0.05, face=dict(TOP)), False, "윗면 평행도 + 평면도")
# S01 크기 공차 없는 형체
case("FTA-S01", lambda an: add(an, key="position", value=0.2, dia=True, datums=["A", "B"], ted=True, face=dict(HOLES)), True, "구멍 무리 지름 치수 없음")
case("FTA-S01", lambda an: an.remove(get(an, "FTA.4")), True, "데이텀 B 원통 지름 치수 없음")
case("FTA-S01", lambda an: None, False, "바깥 Ø80 치수 있음")
# R01 흔들림 데이텀은 축
case("FTA-R01", lambda an: get(an, "FTA.7").update(datums=["A"]), True, "흔들림 | A(평면)")
case("FTA-R01", lambda an: get(an, "FTA.7").update(datums=["A", "B"]), False, "흔들림 | A | B")
# R02 흔들림 대상 회전체
case("FTA-R02", lambda an: get(an, "FTA.7").update(face={"type": "plane", "n": [1, 0, 0], "z": 0}), True, "옆 평면에 흔들림")
case("FTA-R02", lambda an: get(an, "FTA.7").update(face=dict(TOP)), False, "끝면(축 수직) 흔들림")
ok("끝면 흔들림 | B — 자유도 경고 없음", "FTA-D05" not in rules([a if a["id"] != "FTA.7" else dict(a, face=dict(TOP)) for a in base()]))
# L01 끊김
case("FTA-L01", lambda an: get(an, "FTA.6").update(status="끊김"), True, "끊긴 평행도")

# ───────── 보고 글 · 자동 고침 ─────────
an = base()
get(an, "FTA.5").update(datums=["A"]); get(an, "FTA.6").update(datums=["A", "A"]); get(an, "FTA.7").update(modifier="M", datums=["A"])
before = copy.deepcopy(an)
iss = C.check(an)
rep = C.report(iss, "시험 부품")
ok("보고 글 — 한국어 머리 · 규칙 · 고칠 방법 · 판정", rep[0].startswith("3D 공차 의미 검사") and any("고칠 방법" in x for x in rep) and "불합격" in rep[-1], rep[0])
fixed = C.apply_fixes(an, iss)
ok("자동 고침 — 원본 안 바뀜", an == before)
s = C.summary(C.check(fixed))
ok("자동 고침 뒤 오류 0", s["errors"] == 0, C.report(C.check(fixed)))
ok("자동 고침 — 평면도 데이텀 비움 · 흔들림 Ⓜ 지움 · B 로", get(fixed, "FTA.5")["datums"] == [] and not get(fixed, "FTA.7").get("modifier")
   and get(fixed, "FTA.7")["datums"] == ["B"], get(fixed, "FTA.7"))
ok("문제 없음 보고", C.report([])[-1].startswith("문제 없음"))
ok("규칙 표 — id · 심각도 · 설명 · 고칠 방법", all(len(v) == 4 and v[0] in ("오류", "경고") for v in C.RULES.values()), len(C.RULES))

# ───────── 실제 부품(드럼) auto_annotate 결과 ─────────
try:
    import hutia_library as Lb
    import hutia_fta as F
    d = Lb.make("착즙기 4종 세트")
    F.auto_annotate(d, "드럼")
    dr = next(p for p in d["parts"] if p["name"] == "드럼")
    iss = C.check(dr)
    print("\n".join(C.report(iss, "드럼")))
    got = {i["rule"] for i in iss}
    ok("드럼 자동 주석 — 데이텀 규칙(D01~D04) 위반 없음", not ({"FTA-D01", "FTA-D02", "FTA-D03", "FTA-D04", "FTA-R01", "FTA-M01"} & got), sorted(got))
    ok("드럼 위치도(배수 구멍) — TED 없음 오류 · 회전 자유도 경고 잡음", {"FTA-T01", "FTA-D05"} <= got, sorted(got))
    fx = C.apply_fixes(dr)
    ok("드럼 자동 고침 뒤 오류 0", C.summary(C.check(fx))["errors"] == 0, C.report(C.check(fx), "드럼(고친 뒤)"))
    ok("check_doc — fta 있는 부품만", list(C.check_doc(d)) == ["드럼"])
except Exception as e:
    import traceback; traceback.print_exc(); ok("실제 부품 검사", False, repr(e))

print(f"\n{n_ok}/{n_ok + bad} 통과", "— 모두 통과" if not bad else f"— 실패 {bad}")
sys.exit(1 if bad else 0)
