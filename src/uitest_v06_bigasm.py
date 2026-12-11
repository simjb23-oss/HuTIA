# 큰 조립 시험 — 1,000개 놓기(인스턴스) · 가볍게 보이기 · 바깥 부품 부분 불러오기 · 저장/열기. 창 하나만 찍는다.
import sys, os, time, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
import hutia_app as H
import hutia_model as M
import hutia_bigasm as B
import juicer_parts as J

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "v06", "bigasm")
os.makedirs(OUT, exist_ok=True)
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []
def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)

w = H.Hutia(); w.resize(1440, 900); w.show(); w.testing = True; QTest.qWait(300)
# 바깥 부품 파일 4개(착즙기 부품 하나씩)를 만들어 둔다
tmp = tempfile.mkdtemp(prefix="hutia_big_")
src = J.add_mates(J.juicer_doc())
files = []
for p in src["parts"]:
    d = M.new_doc(); d["params"] = src["params"]; d["parts"] = [p]; d["mates"] = []
    f = os.path.join(tmp, p["name"] + ".hutia"); M.save(d, f); files.append(f)

# 1) 1,000개: 작은 부품(나사 모양 축) 하나를 10×10×10
w.file_new(); w.add_feature("pad", profile="circle", d=6.0, depth=20.0); QTest.qWait(100)
w.doc["parts"][0]["name"] = "핀"
t = time.time(); B.grid_instances(w.doc, "핀", 10, 10, 10, (15.0, 15.0, 30.0)); w.rebuild_all(reset=True); QTest.qWait(200); dt = time.time() - t
st = w.big_stats
check("1,000개 놓기 — 모양은 한 번만 만들고 그림을 같이 씀", st["placed"] == 1000 and st["shared"] == 999 and len(w.built) == 1, str(st))
check("1,000개 가볍게(굵은 삼각형 · 모서리 선 없음)", st["light"] and st["unique_tri"] < 500, f"삼각형 {st['unique_tri']}개 × 1000")
check("1,000개 다시 그리기 2초 안", dt < 2.0 and st["time_s"] < 2.0, f"다시 만들기+그리기 {dt:.2f}초 · 그리기 {st['time_s']}초")
t = time.time()
for _ in range(10):
    w.ren.GetActiveCamera().Azimuth(10); w.rw.Render()
fps = 10 / (time.time() - t)
check("돌려 보기 초당 5장 넘게", fps > 5, f"{fps:.1f} 장/초")
w.save_window_shot(os.path.join(OUT, "pins_1000.png"))

# 2) 바깥 부품 부분 불러오기: 4개를 「안 불러온」 채로 넣고(상자만), 2개만 불러오기
w.file_new()
for k, f in enumerate(files):
    w.ext_add(f)
w.doc["parts"] = [p for p in w.doc["parts"] if p.get("external")]; w.rebuild_all(reset=True)
for k, p in enumerate(w.doc["parts"]):
    p["placement"]["x"] = k * 150.0
w.rebuild_all(reset=True); QTest.qWait(200)
c = B.counts(w.doc)
check("바깥 부품 4개 — 열 때는 상자만(불러오지 않음)", c["ext_waiting"] == 4 and w.big_stats["boxes"] == 4 and all(b[0] is None for b in w.built), str(c))
t = time.time(); w.ext_load([w.doc["parts"][0], w.doc["parts"][2]]); dt = time.time() - t
c = B.counts(w.doc)
check("고른 2개만 불러오기", c["ext_loaded"] == 2 and c["ext_waiting"] == 2 and w.built[0][0] is not None and w.built[1][0] is None and w.big_stats["boxes"] == 2,
      f"{dt:.1f}초 · {c}")
w.save_window_shot(os.path.join(OUT, "external_partial.png"))
# 인스턴스와 같이: 불러온 드럼을 3×3 으로
B.grid_instances(w.doc, w.doc["parts"][0]["name"], 3, 3, 1, (140.0, 140.0, 0.0), origin=(0.0, 200.0, 0.0)); w.rebuild_all()
check("불러온 바깥 부품도 여러 개 놓기", w.big_stats["placed"] == 12 and w.big_stats["shared"] >= 8, str(w.big_stats))
# 저장 → 열기: 바깥 부품은 다시 「안 불러온」 상태(부분 불러오기), 인스턴스는 그대로
p = os.path.join(tmp, "big.hutia"); M.save(w.doc, p)
w.file_open(p); QTest.qWait(200)
c = B.counts(w.doc)
check("저장 · 열기: 바깥 부품은 다시 상자, 인스턴스 그대로", c["ext_waiting"] == 4 and len(w.doc["instances"]) == 8 and w.big_stats["placed"] == 12, str(c))
w.ext_load(); c = B.counts(w.doc)
check("[불러오기] 고른 것 없으면 모두", c["ext_loaded"] == 4 and all(b[0] is not None for b in w.built), str(c))
w.ext_unload(); c = B.counts(w.doc)
check("[내려놓기] 메모리에서 빼고 상자로", c["ext_waiting"] == 4 and all(b[0] is None for b in w.built))
# 일반 문서는 예전 그리기 그대로
w.load_demo(); QTest.qWait(200)
check("부품 4개 예제는 큰 조립 모드 아님(예전 그리기)", not w._big() and any(i[1] == "edge" for i in w.pick_index.values()))
print(f"{sum(ok)}/{len(ok)} 통과"); sys.exit(0 if all(ok) else 1)
