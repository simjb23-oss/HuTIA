# hutia_tags 파라미터 이름 · 이름표 고침 자체 시험 (강명식 2026-12-11) — python selftest_tags_names.py
# 고친 것: ② 「pitch0 12로」 끝 숫자 이름 · 「찌꺼기구 각 90으로」가 관 길이를 고치던 것 ④ index_text 에 이름표 · 범위
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.environ.get("HUTIA_SRC", r"C:\hutia_run\hu-cad\src")
sys.path[:0] = [HERE, SRC]
sys.stdout.reconfigure(encoding="utf-8")
import hutia_app  # noqa: F401  틀 등록
import hutia_library as L, hutia_model as M, hutia_tags as T, hutia_ai as A

ok = 0; bad = []


def check(name, cond, msg=""):
    global ok
    ok += bool(cond)
    if not cond:
        bad.append(name)
    print(("OK   " if cond else "FAIL ") + name, msg, flush=True)


def cmd(d, text):
    try:
        r = T.command(d, text, M.eval_params(d)[0])
        return r["addr"], r["new"]
    except ValueError as e:
        return "X", str(e)[:60]


J = L.make("원액기 세트"); L.insert(J, "원액기 회전부")
B = L.make("믹서기 용기"); L.insert(B, "믹서기 칼날 세트"); L.insert(B, "믹서기 베이스")

# ② 끝 숫자 이름
for t, want in (("pitch0 12로", ("파라미터/pitch0", 12)), ("pitch1 12로", ("파라미터/pitch1", 12)),
                ("core_r0 20으로", ("파라미터/core_r0", 20)), ("screw_d 90으로", ("파라미터/screw_d", 90)),
                ("pitch0 +2", ("파라미터/pitch0", 14))):
    got = cmd(J, t); check(f"「{t}」 → {want}", got[0] == want[0] and abs(got[1] - want[1]) < 1e-9, got)
got = cmd(J, "screw_d_b 90으로")
check("없는 이름 screw_d_b(세트와 회전부가 하나로 합쳐져 사라짐)는 screw_d 로 가지 않고 못 찾음", got[0] == "X", got)
got = cmd(B, "pitch0 12로")
check("문서에 없는 pitch0 은 끝 0 을 값으로 읽지 않음(못 찾음)", got[0] == "X", got)
got = cmd(J, "하우징 모서리 R 25로")
check("한 글자+숫자(R10 · H410)는 가리지 않음 — 기존 말 그대로", got[0] != "X", got)

# ② 이름표로 부르기 · 관 길이 오인
got = cmd(J, "찌꺼기구 각 90으로"); check("「찌꺼기구 각 90으로」 → pulp_a(관 길이 아님)", got == ("파라미터/pulp_a", 90.0), got)
got = cmd(J, "찌꺼기구 관 길이 20으로"); check("「찌꺼기구 관 길이 20」은 그대로 관 길이", got[0] == "착즙통/찌꺼기구.관 길이", got)
got = cmd(J, "아래 피치 12로"); check("「아래 피치 12로」 → pitch0 줄 또는 묶인 스크류 날", got[0] in ("파라미터/pitch0", "스크류/스크류 날.아래 피치"), got)
got = cmd(J, "투입구 지름 50으로"); check("「투입구 지름 50」 — feed_d 와 묶인 뚜껑 투입구가 같은 것이라 애매하지 않음", got[0] != "X" and got[1] == 50, got)
env = M.eval_params(J)[0]; check("  → feed_d 가 50 으로(같이 따라옴)", abs(env["feed_d"] - 50) < 1e-9, env["feed_d"])
got = cmd(B, "날 끝 반지름 37로"); check("믹서기 「날 끝 반지름 37」 → blade_r", got == ("파라미터/blade_r", 37.0), got)
got = cmd(B, "베이스 높이 90으로"); check("믹서기 「베이스 높이 90」 → base_h(또는 base_h 에 묶인 몸통 높이)", got[0] != "X" and abs(M.eval_params(B)[0]["base_h"] - 90) < 1e-9, got)

# ④ index_text 에 이름표 · 단위 · 범위
txt = T.index_text(J, M.eval_params(J)[0])
line = next((l for l in txt.splitlines() if l.startswith("파라미터/pulp_a ")), "")
check("index_text 파라미터 줄에 이름표 · 범위", "찌꺼기구 각(앞에서)" in line and "30~150°" in line, line)
line = next((l for l in txt.splitlines() if l.startswith("파라미터/strainer_d ")), "")
check("따라오는 값(min/max 없음)은 이름표 + 단위만", "스트레이너 지름" in line and "~" not in line.split("—")[-1], line)
check("부품 줄은 그대로(이름표 안 붙임)", all("—" not in l for l in txt.splitlines() if not l.startswith("파라미터/")))
p = A.build_prompt(J, "찌꺼기구를 오른쪽으로")
check("AI 글(build_prompt)에도 이름표가 들어감", "찌꺼기구 각(앞에서)" in p)

# AI 거르기 — 이름표 낱말로 쓴 명령을 엉뚱한 말로 거르지 않음
plan = A.check_plan(J, '{"commands": ["찌꺼기구 각 90으로", "pitch0 12로", "pitch1 12로"]}', rebuild=False)
check("check_plan 이 세 명령 모두 통과", len(plan["ok"]) == 3, plan["bad"])
plan = A.check_plan(J, '{"commands": ["손잡이 각 90으로"]}', rebuild=False)
check("없는 부위(손잡이)는 여전히 거름", len(plan["ok"]) == 0, plan["bad"][:1])

print(f"결과: {'모두 통과' if not bad else f'실패 {len(bad)}개'} ({ok}/{ok + len(bad)})")

# 단위 L — 「용량 1.5L로」를 「L로」 엉뚱한 말로 거르지 않음
B2 = L.make("믹서기 용기")
plan = A.check_plan(B2, '{"commands": ["용량 1.2L로"]}', rebuild=False)
check("「용량 1.2L로」 통과(L 은 단위)", len(plan["ok"]) == 1, plan["bad"])
print(f"결과(덧붙인 것 포함): {'모두 통과' if not bad else f'실패 {len(bad)}개'} ({ok}/{ok + len(bad)})")
