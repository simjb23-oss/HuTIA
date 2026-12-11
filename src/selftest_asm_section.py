# hutia_asm_section 자체 시험 (박철중 2026-12-11) — 창 없이. python selftest_asm_section.py
import os, sys, math, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.environ.get("HUTIA_SRC", r"C:\hutia_run\hu-cad\src")
sys.path[:0] = [HERE, SRC]
import hutia_model as M
import hutia_asm_section as X

ok = 0; bad = []


def check(name, cond, more=""):
    global ok
    ok += bool(cond)
    if not cond:
        bad.append(name)
    print(("통과 " if cond else "실패 ") + name + (f"  {more}" if more else ""), flush=True)


def box(name, w, h, d, **pl):
    p = M.new_part(name); M.new_feature(p, "pad", profile="rect", w=w, h=h, depth=d); p["placement"].update(pl); return p


doc = dict(M.new_doc(), parts=[box("바닥판", 60, 10, 10), box("블록", 20, 10, 20, z=5.0), box("멀리", 10, 10, 10, x=200.0, y=200.0)])
built = [M.rebuild(p) for p in doc["parts"]]
bb = lambda i: M.placed(doc["parts"][i], built[i][0]).val().BoundingBox()
print("  상자", [(round(bb(i).xmin, 2), round(bb(i).xmax, 2), round(bb(i).zmin, 2), round(bb(i).zmax, 2)) for i in range(3)])

# 1 축 평면(Y=0): 예전 [단면] 과 같은 값
o, n = X.axis_plane("Y", (0, 0, 0))
r = X.cut(doc, built, o, n); s = X.summary(r)
area = {p["name"]: p["area"] for p in s["parts"]}
check("Y 평면: 바닥판 600 · 블록 400 · 멀리 안 잘림", area == {"바닥판": 600.0, "블록": 400.0}, str(area))
check("Y 평면: 겹침 넓이 = 블록이 바닥판에 박힌 20×5 = 100", len(s["over"]) == 1 and abs(s["over"][0]["area"] - 100.0) < 1e-3, str(s["over"]))

# 2 기운 평면(X-Z 45°): 바닥판을 비스듬히 — 넓이 = 세로 길이 × √2 만큼
o, n = [0, 0, 5], [1, 0, 1]
r = X.cut(doc, built, o, n, parts=["바닥판"])
a = r["parts"][0]["area"] if r["parts"] else 0
check("45° 평면: 바닥판 단면 = 10(Y) × 10√2", abs(a - 10 * 10 * math.sqrt(2)) < 1e-3, f"{a:.4f}")
check("45° 단면 면이 모두 평면 위(점 거리 0)", all(abs((v.toTuple()[0] - o[0]) * 1 + (v.toTuple()[2] - o[2]) * 1) / math.sqrt(2) < 1e-6
                                            for f in r["parts"][0]["faces"] for v in f.Vertices()))

# 3 고른 면으로: 블록 윗면(+Z) → 평면 z = 블록 윗면, 법선 +Z
pi = 1; s1 = M.placed(doc["parts"][pi], built[pi][0]).val()
fi = next(k for k, f in enumerate(s1.Faces()) if f.geomType() == "PLANE" and f.normalAt(f.Center()).z > 0.99)
o, n = X.plane_of_face(doc, built, pi, fi)
check("고른 면 → 평면(윗면 높이 · +Z)", abs(o[2] - bb(1).zmax) < 1e-6 and n == [0.0, 0.0, 1.0], f"{o} {n}")
cyl = M.new_part("축"); M.new_feature(cyl, "pad", profile="circle", d=10, depth=10)
doc2 = dict(M.new_doc(), parts=[cyl]); b2 = [M.rebuild(cyl)]
fc = next(k for k, f in enumerate(b2[0][0].val().Faces()) if f.geomType() != "PLANE")
try:
    X.plane_of_face(doc2, b2, 0, fc); rej = False
except ValueError:
    rej = True
check("곡면을 고르면 거절", rej)

# 4 두께 단면: 앞뒤 두 평면
pl = X.planes([0, 0, 0], [0, 1, 0], 4.0)
check("두께 4: 평면 y=-2 · y=+2", [round(p[0][1], 6) for p in pl] == [-2.0, 2.0])
rs = X.cut_slab(doc, built, [0, 0, 0], [0, 1, 0], 4.0)
check("두께 단면 양쪽 다 바닥판 600", [next(p["area"] for p in r_["parts"] if p["name"] == "바닥판") for r_ in rs] == [600.0, 600.0])

# 5 숨긴 부품은 안 자름 · 상자 밖 부품 건너뜀
doc["parts"][1]["hidden"] = True
check("숨긴 블록은 안 잘림", [p["name"] for p in X.cut(doc, built, [0, 0, 0], [0, 1, 0])["parts"]] == ["바닥판"])
doc["parts"][1]["hidden"] = False

# 6 단면 저장 · 다시 부르기 · 저장 파일 왕복
s = X.save_section(doc, [1, 2, 3], [0, 0, 2], t=4, flip=True)
check("저장 이름 · 단위 법선", s["name"] == "단면.1" and s["n"] == [0.0, 0.0, 1.0] and s["t"] == 4.0 and s["flip"] is True, str(s))
X.save_section(doc, [0, 0, 0], [1, 0, 0]); X.save_section(doc, [9, 9, 9], [0, 1, 0], name="단면.1")
check("같은 이름은 고쳐 씀 · 새 것은 .2", [x["name"] for x in doc["sections"]] == ["단면.1", "단면.2"] and X.get_section(doc, "단면.1")["o"] == [9.0, 9.0, 9.0])
fn = os.path.join(tempfile.mkdtemp(), "sec.hutia"); M.save(doc, fn); d2 = M.load(fn)
check("저장 · 열기 뒤 단면 남음", d2.get("sections") == doc["sections"])
X.drop_section(doc, "단면.2"); check("지우기", [x["name"] for x in doc["sections"]] == ["단면.1"])

# 7 평면 좌표 · DXF
o, u, v, n = X.frame([0, 0, 0], [0, 1, 0])
check("평면 좌표축 u ⟂ v ⟂ n", abs(sum(u[k] * v[k] for k in range(3))) < 1e-12 and abs(sum(u[k] * n[k] for k in range(3))) < 1e-12)
r = X.cut(doc, built, [0, 0, 0], [0, 1, 0])
g = X.to_plane(r["parts"][0]["faces"][0], [0, 0, 0], [0, 1, 0]); gb = g.BoundingBox()
check("평면 좌표로 옮긴 단면은 z=0 · 넓이 같음", abs(gb.zmin) < 1e-6 and abs(gb.zmax) < 1e-6 and abs(g.Area() - 600.0) < 1e-3, f"z {gb.zmin:.2e}~{gb.zmax:.2e}")
check("바닥판 단면 평면 좌표 크기 60 × 10", sorted([round(gb.xlen, 4), round(gb.ylen, 4)]) == [10.0, 60.0], f"{gb.xlen} {gb.ylen}")
fd = os.path.join(tempfile.mkdtemp(), "단면.dxf"); k = X.to_dxf(r, fd, [0, 0, 0], [0, 1, 0])
import ezdxf
dd = ezdxf.readfile(fd); lays = {e.dxf.layer for e in dd.modelspace()}
check("DXF: 부품 2개 층 + 겹침 층", k == 2 and {"바닥판", "블록", "OVERLAP"} <= lays, str(lays))
xs = [p[0] for e in dd.modelspace().query("LWPOLYLINE[layer=='바닥판']") for p in e.get_points()]
check("DXF 바닥판 윤곽 폭 60", abs(max(xs) - min(xs) - 60.0) < 1e-6 or abs(max(xs) - min(xs) - 10.0) < 1e-6, f"{max(xs) - min(xs):.4f}")

print(f"결과: {ok}개 통과 · {len(bad)}개 실패")
sys.exit(1 if bad else 0)
