"""곡면 연속성 색 지도 · 품질 보고서 자체 시험(김춘배 2026-12-11)."""
import os, sys, time, tempfile
import cadquery as cq
import hutia_surf_quality as Q
import hutia_surface as SF
res = []
def ok(name, cond, info=""):
    res.append(bool(cond)); print(("통과 " if cond else "실패 ") + name, info)
t0 = time.time()
tmp = tempfile.gettempdir()

# ── 연속성 ──
box = cq.Workplane().box(40, 30, 20).val()
cm = Q.cont_map(box)
ok("상자: 모서리 12 모두 날카로움 · 면 등급 「없음」", cm["count"]["날카로움"] == 12 and set(cm["faces"]) == {"없음"}, Q.cont_text(cm))
fb = cq.Workplane().box(40, 30, 20).edges("|Z").fillet(4).val()
cm = Q.cont_map(fb)
ok("세로 모서리 필렛: 접선 이음(G1) 8 · 날카로움 16", cm["count"]["G1"] == 8 and cm["count"]["날카로움"] == 16, Q.cont_text(cm))
ok("필렛 면 · 옆면은 G1 색, 윗면 · 밑면은 「없음」", sum(1 for g in cm["faces"] if g == "G1") == 8 and cm["faces"].count("없음") == 2, cm["faces"])
ok("점별 색이 모서리마다 있음", all(len(r["samples"]) >= 2 for r in cm["edges"]))
sk = SF.skin_solid([SF.superellipse(20, 14, 2.5, z) for z in (0, 15, 30)])
cm = Q.cont_map(sk)
ok("부드러운 로프트(주기 B-스플라인): 이음매 G2, 꺾임 · 틈 0", cm["count"]["꺾임(G0)"] == 0 and cm["count"]["틈"] == 0 and cm["count"]["G2"] >= 1, Q.cont_text(cm))
# 2° 꺾인 두 판(꿰맨 껍질) → 꺾임
import math
a = cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(0, 0, 0), cq.Vector(20, 0, 0), cq.Vector(20, 20, 0), cq.Vector(0, 20, 0)], close=True))
z = 20 * math.tan(math.radians(2))
b = cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(20, 0, 0), cq.Vector(40, 0, z), cq.Vector(40, 20, z), cq.Vector(20, 20, 0)], close=True))
sew = cq.Shell.makeShell([a, b]).fix()
cm = Q.cont_map(sew)
ok("2° 꺾인 두 판: 꺾임 1 · 열린 가장자리 6", cm["count"]["꺾임(G0)"] == 1 and cm["count"]["열림"] == 6, Q.cont_text(cm))
png = os.path.join(tmp, "surfq_cont.png")
try:
    Q.cont_png(fb, png)
    ok("연속성 색 지도 그림 저장", os.path.getsize(png) > 5000, png)
except Exception as e:
    ok("연속성 색 지도 그림 저장", False, repr(e))

# ── 품질 보고서 ──
r = Q.quality(box)
ok("상자: 닫힘 · 정상 · 문제 0 → 통과", r["closed"] and r["valid"] and Q.ok(r) and not Q.rows(r), Q.summary(r))
F = box.Faces()
top = max(F, key=lambda f: f.Center().z)
open_sh = cq.Shell.makeShell([f for f in F if f is not top])
r = Q.quality(open_sh)
ok("윗면 뺀 상자: 열린 가장자리 1고리(4모서리, 길이 140) · 좁은 틈 0", len(r["gaps"]) == 1 and r["gaps"][0]["kind"] == "열린 가장자리" and len(r["gaps"][0]["edges"]) == 4 and abs(r["gaps"][0]["len"] - 140) < 1e-6, Q.summary(r))
side = max(F, key=lambda f: f.Center().x)
gapped = cq.Compound.makeCompound([f for f in F if f is not side] + [side.translate(cq.Vector(0.05, 0, 0))])
from OCP.BRepBuilderAPI import BRepBuilderAPI_Sewing
sw = BRepBuilderAPI_Sewing(1e-4)
for f in gapped.Faces():
    sw.Add(f.wrapped)
sw.Perform(); gs = cq.Shape.cast(sw.SewedShape())
r = Q.quality(gs)
narrow = [g for g in r["gaps"] if g["kind"] == "좁은 틈"]
ok("옆면 0.05 띄움: 좁은 틈 찾음 · 너비 0.05", narrow and abs(min(g["width"] for g in narrow) - 0.05) < 1e-3, Q.summary(r))
ok("좁은 틈 → 통과 아님", not Q.ok(r))
dup = cq.Compound.makeCompound(list(F) + [top.copy()])   # 같은 TShape 는 한 면으로 세어지니 사본으로
r = Q.quality(dup)
ov = [o for o in r["overlaps"] if o["kind"] == "포개짐"]
ok("윗면 두 번: 포개짐 1 · 넓이 ≈ 1200", len(ov) == 1 and abs(ov[0]["area"] - 1200) < 1, r["overlaps"])
p1 = cq.Face.makePlane(40, 40, basePnt=(0, 0, 0), dir=(0, 0, 1))
p2 = cq.Face.makePlane(40, 40, basePnt=(0, 0, 0), dir=(1, 0, 0))
r = Q.quality(cq.Compound.makeCompound([p1, p2]))
cut = [o for o in r["overlaps"] if o["kind"] == "뚫음"]
ok("서로 가로지르는 두 판: 뚫음 1 · 교선 40", len(cut) == 1 and abs(cut[0]["len"] - 40) < 1e-3, r["overlaps"])
ch = cq.Workplane().box(40, 30, 20).edges(">Z and >X").chamfer(0.02).val()
r = Q.quality(ch, small_area=1.0, small_edge=0.05)
ok("0.02 모따기: 작은 면 1 · 짧은 모서리 2", len([s for s in r["small"] if s["kind"] == "작은 면"]) == 1 and len(r["short"]) == 2, Q.summary(r))
sl = cq.Workplane().box(40, 30, 20).edges(">Z and >X").chamfer(0.1).val()
r = Q.quality(sl, small_area=1.0, small_width=0.2)
ok("0.1 × 30 모따기 띠(넓이 4.2): 가는 면 1", [s["kind"] for s in r["small"]] == ["가는 면"], r["small"])
md = Q.report_md(r, "시험", Q.cont_map(sl))
p = os.path.join(tmp, "surfq.csv"); Q.report_csv(r, p)
txt = open(p, encoding="utf-8-sig").read()
ok("보고서 글 · CSV", "## 작은 면" in md and "## 연속성" in md and "가는 면" in txt and txt.startswith("분류"), p)
# 큰 모양(속도) · 깨진 쉘(OCC 쉘이 윗면을 뒤집어 만든 것)을 찾는가
big = cq.Workplane().box(80, 60, 40).edges().fillet(5).val()
t1 = time.time(); r = Q.quality(big); cm = Q.cont_map(big); dt = time.time() - t1
ok(f"모든 모서리 필렛 상자(면 {r['faces']}): 통과 · 이음 48 모두 G1 · 60초 안", dt < 60 and Q.ok(r) and cm["count"]["G1"] == 48, f"{dt:.1f}s · {Q.summary(r)} · {Q.cont_text(cm)}")
bad = cq.Workplane().box(80, 60, 40).edges().fillet(5).faces(">Z").shell(-2).val()
r = Q.quality(bad); cm = Q.cont_map(bad)
ok("깨진 쉘: 형상 오류 · 뒤집힌 면 1 · 그 면 둘레 이음 「틈」 4", not r["valid"] and [s["kind"] for s in r["small"]] == ["뒤집힌 면"] and r["invalid"] == [r["small"][0]["face"]] and cm["count"]["틈"] == 4, Q.summary(r))
print(f"\n{sum(res)}/{len(res)} 통과 · {time.time() - t0:.1f}s")
sys.exit(0 if all(res) else 1)
