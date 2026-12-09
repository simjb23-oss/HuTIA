import sys, os, math, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
import hutia_engine as E

bad = 0
def ok(n, c, m=""):
    global bad
    if not c: bad += 1
    print(("OK   " if c else "FAIL ") + n, m)

def t(n, f):
    try: f()
    except Exception as e: ok(n, False, repr(e))

box = cq.Workplane("XY").box(60, 40, 30, centered=(False, False, False))
def a():
    v = E.shell_out(box, 3).val().Volume(); exp = 60*40*30 - 54*34*27
    ok("속 비우기", abs(v-exp) < 5, f"{v:.0f} vs {exp}")
def b():
    v = E.taper_extrude([(0,0),(50,0),(50,30),(0,30)], 20, 3).val().Volume()
    ok("구배", 30000*0.7 < v < 30000, f"{v:.0f}")
def c():
    v = E.hole_pattern(box, 4, E.circular_points(30,20,12,6)).val().Volume(); exp = 72000 - 6*math.pi*4*30
    ok("원형 패턴 구멍", abs(v-exp) < 5, f"{v:.0f} vs {exp:.0f}")
def d():
    ok("보스", E.add_boss(box, 10, 10, 8, 10, 3).val().Volume() > 72000)
    v = E.add_rib(box, 5, 20, 55, 20, 2, 10).val().Volume()
    ok("리브", abs(v-(72000+50*2*10)) < 5, f"{v:.0f}")
def e():
    other = cq.Workplane("XY").box(20,20,20).translate((60,40,25))
    ok("간섭 검사", E.interference(box, other) > 0 and E.interference(box, other.translate((100,0,0))) == 0, f"{E.interference(box, other):.0f}")
    ok("단면", abs(E.section_cut(box, "XZ", 20).val().Volume()-36000) < 5)
def f():
    s = E.screw(15, 9, 12, 60)
    ok("스크류 나선", s.val().isValid() and s.val().Volume() > math.pi*81*60, f"{s.val().Volume():.0f}")
    for i, m in enumerate(("스테인리스", "투명 트라이탄(연푸른)")):
        p = os.path.join(tempfile.gettempdir(), f"hutia_render{i}.png"); E.render_png(s, p, m)
        ok("렌더 "+m, os.path.getsize(p) > 20000, f"{os.path.getsize(p)}B {p}")
for n, fn in (("a", a), ("b", b), ("c", c), ("d", d), ("e", e), ("f", f)): t(n, fn)
print("ALL PASS" if bad == 0 else f"{bad} FAIL")
sys.exit(1 if bad else 0)
