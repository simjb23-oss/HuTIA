# 조립 8차 시험(김호철 2026-12-10) — 얕은 겹침 뒤 정밀 확인 자식 프로세스: 일 파일 → 파이썬 자식 · 앱 진입점(--asm-refine) 둘 다 같은 답
import sys, os, json, subprocess, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
from OCP.BinTools import BinTools
import hutia_asm_refine as RF
ok = []


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)


T = tempfile.mkdtemp()
shapes = {"a": cq.Workplane().box(20, 20, 10), "b": cq.Workplane().box(10, 10, 10).translate((0, 0, 9.95)),   # 0.05 mm 얕은 겹침
          "c": cq.Workplane().box(10, 10, 10).translate((0, 0, 10.0))}                                        # 딱 맞닿음
for k, s in shapes.items():
    BinTools.Write_s(s.val().wrapped, os.path.join(T, k + ".bbrep"))
parts = {"0": {"brep": os.path.join(T, "a.bbrep"), "placement": None}, "1": {"brep": os.path.join(T, "b.bbrep"), "placement": None},
         "2": {"brep": os.path.join(T, "c.bbrep"), "placement": {"x": 0.0, "y": 0.0, "z": 0.0}},
         "3": {"brep": os.path.join(T, "b.bbrep"), "placement": {"x": 0.0, "y": 0.0, "z": 0.05}}}           # 자리로 0.05 올림 → 맞닿음
job = os.path.join(T, "jobs.json")
json.dump({"min_gap": 0.3, "parts": parts, "pairs": [[0, 1], [0, 2], [0, 3]]}, open(job, "w", encoding="utf-8"))
env = dict(os.environ, PYTHONIOENCODING="utf-8")
outs = {}
for name, cmd in (("파이썬 자식", RF.command(job)), ("앱 진입점 --asm-refine", (sys.executable, [os.path.join(os.path.dirname(os.path.abspath(__file__)), "hutia_app.py"), "--asm-refine", job]))):
    r = subprocess.run([cmd[0]] + cmd[1], capture_output=True, env=env, timeout=300)
    rows = [json.loads(l) for l in r.stdout.decode().splitlines() if l.strip().startswith("{")]
    outs[name] = rows
    check(f"{name}: 줄마다 한 짝 · 3줄", r.returncode == 0 and [x["k"] for x in rows] == [0, 1, 2], r.stderr.decode("utf-8", "replace")[-300:])
    if len(rows) == 3:
        check(f"{name}: 0.05 mm 얕은 겹침 → 정밀 겹침(부피 10×10×0.05 = 5 mm³)", rows[0]["kind"] == "겹침" and abs(rows[0]["vol"] - 5.0) < 0.01, rows[0])
        check(f"{name}: 딱 맞닿음 → 맞닿음", rows[1]["kind"] == "맞닿음", rows[1])
        check(f"{name}: 자리(placement)로 올린 부품 → 맞닿음", rows[2]["kind"] == "맞닿음", rows[2])
check("두 길 답 같음", [(x["kind"], x["vol"]) for x in outs["파이썬 자식"]] == [(x["kind"], x["vol"]) for x in outs["앱 진입점 --asm-refine"]])
check("얕은 겹침 고르기: 삼각망 맞닿음만", RF.is_shallow({"method": "삼각망", "kind": "맞닿음"}) and not RF.is_shallow({"method": "정밀", "kind": "맞닿음"})
      and not RF.is_shallow({"method": "삼각망", "kind": "겹침"}))
print(f"결과: {sum(ok)}개 통과 · {len(ok) - sum(ok)}개 실패", flush=True)
