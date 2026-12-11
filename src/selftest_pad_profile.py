# pad 단면 이름 검사: 모르는 이름 · 점 모자란 poly 는 그 작업만 오류(조용히 사각형으로 만들지 않음)
import hutia_model as M

def run(prof, **kw):
    d = M.new_doc(); part = d["parts"][0]; M.new_feature(part, "pad", profile=prof, **kw)
    s, e, _ = M.rebuild(part)
    return s, e

ok = 0; cases = 0
def check(name, cond):
    global ok, cases
    cases += 1; ok += bool(cond); print(("PASS " if cond else "FAIL ") + name)

s, e = run("rect"); check("rect 30000", not e and abs(s.val().Volume() - 30000) < 1)
s, e = run("circle", d=20.0); check("circle", not e and abs(s.val().Volume() - 6283.2) < 1)
s, e = run("poly", pts=[[0, 0], [10, 0], [0, 10]]); check("poly 삼각형", not e and abs(s.val().Volume() - 1000) < 1)
s, e = run(""); check("빈 이름은 rect(옛 파일)", not e)
for bad in ("hexagon", "square", "Circle", "rectangle"):
    s, e = run(bad); check(f"「{bad}」 오류", e and "모릅니다" in list(e.values())[0] and "rect, circle, poly" in list(e.values())[0])
s, e = run("poly", pts=[[0, 0], [1, 0]]); check("poly 점 2개 오류", e and "3개 이상" in list(e.values())[0])
print(f"{ok}/{cases}", "ALL PASS" if ok == cases else "FAIL")
