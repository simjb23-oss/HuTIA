# 3D 웹 보기 내보내기(hutia_web3d) 시험 — 원액기 예제 + 작은 입체 목록.
# 실행: (src 에서) PYTHONIOENCODING=utf-8 python selftest_web3d.py
import os, re, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import cadquery as cq
import hutia_web3d as W

t0 = time.time(); ok = bad = 0
def chk(n, c, i=""):
    global ok, bad
    print("OK  " if c else "FAIL", n, i); ok += bool(c); bad += (not c)

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out", "web3d")
TMP = tempfile.mkdtemp(prefix="web3d_test_")
SIZE_CAP = 6 * 1024 * 1024  # 원액기 4부품 HTML 상한 6 MB

# ── 1) 원액기 문서 ──
import juicer_parts as J
import hutia_assembly as A
import hutia_model as M
doc = J.juicer_doc()
if hasattr(J, "add_mates"):
    J.add_mates(doc)
built = A.rebuild_doc(doc)[0]
path = os.path.join(OUT, "juicer_web3d.html")
r = W.export_web3d(doc, path, title="휴롬 원액기 — 3D 웹 보기", built=built)
html = open(path, encoding="utf-8").read()
data = W.read_data(path)
src = [(p, M.placed(p, b[0])) for p, b in zip(doc["parts"], built) if b[0] is not None]

chk("HTML 한 파일 생성", html.startswith("<!DOCTYPE html>") and "</html>" in html and r["size"] == os.path.getsize(path), f'{r["size"]:,} B')
chk("부품 수 = 원본", len(data["parts"]) == len(src) == r["parts"] == 4, str(len(data["parts"])))
chk("부품 이름 · 순서 = 원본", [p["name"] for p in data["parts"]] == [p["name"] for p, _ in src], str([p["name"] for p in data["parts"]]))

tri_ok, box_ok, vol_ok, idx_ok, rt_ok, info = True, True, True, True, True, []
for dp, (part, wp) in zip(data["parts"], src):
    sh = wp.val()
    P0, T0 = W.mesh(sh)                       # 같은 허용으로 원본 다시 삼각망
    P, T = W.part_arrays(dp)
    tri_ok &= len(T) == len(T0) == dp["ntri"] and len(P) == len(P0) == dp["nvert"]
    rt_ok &= np.array_equal(P, P0) and np.array_equal(T.astype(np.int64), T0.astype(np.int64))
    idx_ok &= int(T.max()) < len(P) and dp["itype"] == (16 if len(P) < 65536 else 32)
    bb = W.exact_bbox(sh)
    mb = list(P.min(0)) + list(P.max(0))
    tol = W.TOL + 0.02
    box_ok &= all(abs(a - b) <= tol for a, b in zip(mb, bb)) and all(abs(a - b) < 1e-3 for a, b in zip(dp["bbox"], bb))
    a, b, c = P[T[:, 0]].astype(float), P[T[:, 1]].astype(float), P[T[:, 2]].astype(float)
    vm = float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0); vs = sh.Volume()
    vol_ok &= abs(vm - vs) / vs < 0.02
    info.append(f'{dp["name"]}:{len(T)}△ vol {vm:.0f}/{vs:.0f}')
chk("부품별 삼각형 수 = 원본 tessellate", tri_ok, f'합 {data["ntri"]:,}')
chk("부품별 경계 상자 = 원본(±허용)", box_ok)
chk("삼각망 닫힘 · 바깥 향함(부호 부피 ≈ 입체 부피 2%)", vol_ok, "; ".join(info))
chk("삼각형 번호 범위 · 16/32비트 선택", idx_ok)
chk("base64 디코드 = 원본 배열(비트 단위)", rt_ok)
asm = A.assembly_solid(doc, built, include_hidden=True).val()
ab = W.exact_bbox(asm)
chk("전체 경계 상자 = 조립 경계 상자", all(abs(x - y) < 1e-3 for x, y in zip(data["bbox"], ab)), str([round(x, 2) for x in data["bbox"]]))
chk(f"파일 크기 ≤ {SIZE_CAP // 1048576} MB", os.path.getsize(path) <= SIZE_CAP, f"{os.path.getsize(path) / 1048576:.2f} MB")

low = re.sub(r'(<script type="application/json" id="hutia-data">).*?(</script>)', r"\1\2", html, flags=re.S).lower()  # base64 자료는 빼고 본다
chk("자료 블록 안에도 http 주소 없음", "http://" not in html and "https://" not in html)
ext = re.findall(r"(https?:)?//[a-z0-9.-]+\.[a-z]{2,}", low) + re.findall(r"<script[^>]+src\s*=", low) + re.findall(r"<link[^>]+href\s*=", low) \
    + re.findall(r"@import|url\(|<iframe|<img[^>]+src\s*=|fetch\(|xmlhttprequest|importscripts", low)
chk("외부 URL · 외부 파일 없음", not ext and "http://" not in low and "https://" not in low and "cdn" not in low, str(ext[:5]))
chk("단위 mm · 제목 · 작성일", data["units"] == "mm" and data["title"] == "휴롬 원액기 — 3D 웹 보기" and re.match(r"\d{4}-\d\d-\d\d$", data["date"])
    and "단위" in html and "<title>휴롬 원액기 — 3D 웹 보기</title>" in html, data["date"])
ex = A.explode(doc, built)
chk("분해 방향 = hutia_assembly.explode", all(np.allclose(p["explode"], ex[p["name"]], atol=1e-3) for p in data["parts"])
    and any(np.linalg.norm(p["explode"]) > 1 for p in data["parts"]))
chk("뷰어 기능 들어 있음(트리 · 단면 · 분해 · 거리 · 확대)", all(k in html for k in ('id="tree"', 'id="secPos"', 'id="expl"', 'id="measBtn"', "wheel", "function pick", "getContext('webgl")))

# ── 2) 입체 목록 입력 · 이름 이스케이프 ──
box = cq.Workplane("XY").box(20, 10, 5)
cyl = cq.Workplane("XY").circle(4).extrude(12).translate((30, 0, 0))
p2 = os.path.join(TMP, "list.html")
W.export_web3d([("상자</script><b>", box, (1, 0, 0)), {"name": "원기둥", "solid": cyl, "hidden": True}], p2, title="목록 <시험>")
d2 = W.read_data(p2); h2 = open(p2, encoding="utf-8").read()
chk("입체 목록: 부품 2 · 이름 · 색 · 숨김", len(d2["parts"]) == 2 and d2["parts"][0]["name"] == "상자</script><b>" and d2["parts"][0]["color"] == [1, 0, 0]
    and d2["parts"][1]["hidden"] is True and d2["parts"][0]["ntri"] == 12)
chk("이름에 </script> 가 있어도 HTML 안 깨짐", h2.count("</script>") == 2 and "<title>목록 &lt;시험&gt;</title>" in h2)
P, T = W.part_arrays(d2["parts"][1])
chk("원기둥 경계 상자", np.allclose(list(P.min(0)) + list(P.max(0)), [26, -4, 0, 34, 4, 12], atol=W.TOL + 0.01))
chk("base64 왕복(float32 · uint16 · uint32)", all(np.array_equal(W.b64_decode(W.b64_encode(a), a.dtype), a) for a in
    (np.random.rand(999).astype(np.float32), np.arange(70000, dtype=np.uint32), np.arange(500, dtype=np.uint16))))

# ── 3) 브라우저(있으면): 실제로 열어 JS 가 읽은 부품 · 삼각형 수, 가운데 고르기 ──
if W.find_browser():
    bc = W.browser_check(path) or {}
    chk("헤드리스 크롬: 뷰어가 읽은 부품 · 삼각형 수 = 원본", bc.get("ok") and bc.get("parts") == 4 and bc.get("ntri") == data["ntri"]
        and bc.get("names") == [p["name"] for p in data["parts"]], str({k: bc.get(k) for k in ("ok", "parts", "ntri", "gl2", "error")}))
    pk = bc.get("pick")
    inb = bool(pk) and all(data["parts"][pk["i"]]["bbox"][k] - 0.01 <= pk["p"][k] <= data["parts"][pk["i"]]["bbox"][k + 3] + 0.01 for k in range(3))
    chk("헤드리스 크롬: 화면 가운데 고르기(거리 재기 점) = 부품 위", inb, str(pk))
    png = W.screenshot(path, os.path.join(OUT, "juicer_web3d.png"))
    W.screenshot(path, os.path.join(OUT, "juicer_web3d_section_explode.png"), hash="explode=60&section=Y:0.5:flip")
    chk("캡처 PNG 저장", bool(png), str(png))
else:
    print("SKIP 브라우저 없음 — 크롬 시험 · 캡처 생략")

print(f"{ok} 통과 / {bad} 실패, {time.time() - t0:.1f}s")
sys.exit(1 if bad else 0)
