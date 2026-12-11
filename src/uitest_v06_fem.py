# 구조 해석 탭 · 라이브러리 [넣기] 되돌리기 시험 — 창 하나만 찍는다
import sys, os, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QPushButton
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
import hutia_app as H
import hutia_model as M

FULL = "--full" in sys.argv  # 합격 묶음용: 4부품 예제 세트 그대로(곽두팔 msg_d0ed9796) — 빼면 드럼 하나만(빠른 시험)
ARGS = [a for a in sys.argv[1:] if a != "--full"]
OUT = ARGS[0] if ARGS else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "v06", "fem")
os.makedirs(OUT, exist_ok=True)
app = QApplication(sys.argv[:1]); app.setStyleSheet(H.STYLE)
ok = []
def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)

w = H.Hutia(); w.resize(1440, 900); w.show(); QTest.qWait(300)
if FULL:  # 4부품 세트(드럼 · 스트레이너 · 스크류 · 뚜껑 + 조립 구속)에서 해석 탭이 맞게 붙는지
    w.load_demo(); QTest.qWait(200)
else:
    import juicer_parts as J  # 화면이 붙었는지 보는 시험 — 4부품 예제 대신 드럼 하나만(다시 만들기가 4배 빨라짐, 곽두팔 msg_abf9da8f)
    _d = J.juicer_doc(); _d["parts"] = [p for p in _d["parts"] if p["name"] == "드럼"]; _d["mates"] = []
    w.push_undo(); w.doc = _d; w.cur_part = 0; w.path = None; w.rebuild_all(reset=True); QTest.qWait(200)
print("모드:", "--full 4부품 세트" if FULL else "빠른(드럼 하나)", flush=True)
D = next(i for i, p in enumerate(w.doc["parts"]) if p["name"] == "드럼"); w.cur_part = D
check("시험 문서 부품 수", len(w.doc["parts"]) == (4 if FULL else 1), str([p["name"] for p in w.doc["parts"]]))
fp = w.fem_panel
check("구조 해석 도크 · 탭 있음", fp is not None and "wb_fem" in w.wb_keys)
w.tabs.setCurrentIndex(w.wb_keys.index("wb_fem")); QTest.qWait(200)
check("탭을 누르면 해석 도크가 보이고 면 고르기", w.dock_fem.isVisible() and w.pick_mode == "face")

solid = w.built[D][0]; faces = solid.val().Faces()
bottom = min((i for i, f in enumerate(faces) if f.geomType() == "PLANE" and f.normalAt(f.Center()).z < -0.99), key=lambda i: faces[i].Center().z)
side = max((i for i, f in enumerate(faces) if f.geomType() == "CYLINDER"), key=lambda i: faces[i].Area())
# 재질 PP · 격자 3mm(시험이 빠르게)
fp.mat.setCurrentIndex(fp.mat.findData("PP")); fp.h.setText("3")
fp.method.setCurrentIndex(fp.method.findData("voxel"))  # 화면이 붙었는지 보는 시험 — 빠른 칸 격자(김호철 권고 msg_63a666d6)
n_undo = len(w.undo_stack)
w.sel_items = [(D, "face", bottom)]; QTest.mouseClick(fp.findChild(QPushButton, "fem_fix"), Qt.LeftButton)
check("고른 면 → 고정", len(fp.setup()["fixed"]) == 1 and fp.fixed.count() == 1, fp.fixed.item(0).text())
w.undo(); QTest.qWait(100)
check("고정 면 넣기도 Ctrl+Z 로 되돌아감", len(fp.setup()["fixed"]) == 0)
fp.h.setText("3"); fp.method.setCurrentIndex(fp.method.findData("voxel"))  # 되돌리기로 조건이 비면 칸도 비므로 다시
w.sel_items = [(D, "face", bottom)]; fp.add_fixed()
fp.kind.setCurrentIndex(0); fp.val.setValue(50.0); fp.dir.setCurrentText("+X")
w.sel_items = [(D, "face", side)]; QTest.mouseClick(fp.findChild(QPushButton, "fem_load"), Qt.LeftButton)
st = fp.setup()
check("고른 면 → 하중(50N, +X)", len(st["loads"]) == 1 and st["loads"][0]["force"] == 50 and st["loads"][0]["dir"] == [1, 0, 0], fp.loads.item(0).text())
fp.run(wait=True); QTest.qWait(300)
r = fp.last
check("해석 결과", r is not None and r["max_vm"] > 0 and r["max_disp"] > 0, fp.msg.text())
vals = {fp.table.item(i, 0).text(): fp.table.item(i, 1).text() for i in range(fp.table.rowCount())}
check("결과 표(최대 변위 · 최대 응력 · 99% 응력 · 안전율 · 무게)", all(vals[k] not in ("—", "") for k in list(vals)[:5]), str(vals))
check("무게 = 실제 부피 × PP 밀도", r and abs(r["mass_g"] - solid.val().Volume() * 0.905 / 1000) < 0.5, f"{r and r['mass_g']:.1f} g")
act = next(a for a, info in w.pick_index.items() if info[0] == D and info[1] == "face")
check("3D 에 응력 색", act.GetMapper().GetScalarVisibility() == 1 and act.GetMapper().GetInput().GetPointData().GetArray("fem_rgb") is not None)
w.save_window_shot(os.path.join(OUT, "fem_drum.png"))

# 저장 → 다시 열기: 조건 · 결과가 남고, 다시 풀면 같은 값
p = os.path.join(tempfile.gettempdir(), "hutia_fem_test.hutia"); M.save(w.doc, p)
w.file_open(p); w.cur_part = D; fp.sync(); QTest.qWait(200)
st2 = fp.setup()
check("저장 후 다시 열어도 조건이 남음", st2["material"] == "PP" and len(st2["fixed"]) == 1 and len(st2["loads"]) == 1 and st2.get("h") == 3.0 and st2.get("method") == "voxel")
check("저장 후 결과 표도 남음", fp.table.item(1, 1).text() not in ("—", ""))
fp.run(wait=True); QTest.qWait(200)
check("다시 열어 풀어도 같은 값", fp.last and abs(fp.last["max_vm"] - r["max_vm"]) < 1e-6 * max(r["max_vm"], 1))
# 치수를 바꿔도 같은 면(face_ref)으로 다시 풀린다
w.push_undo(); next(q for q in w.doc["params"] if q["name"] == "drum_d")["expr"] = "100"; w.rebuild_all(); w.cur_part = D
fp.run(wait=True); QTest.qWait(200)
check("drum_d 78→100 뒤에도 같은 면으로 풀림", fp.last and "✓" in fp.msg.text(), fp.msg.text())
w.undo()

# 라이브러리 [넣기] ↔ 되돌리기 · 다시 하기
names0 = [q["name"] for q in w.doc["parts"]]; params0 = len(w.doc["params"])
res = w.lib_panel.insert(); QTest.qWait(500)
names1 = [q["name"] for q in w.doc["parts"]]
check("라이브러리 넣기", res and len(names1) > len(names0), " · ".join(res["parts"]) if res else "")
w.undo(); QTest.qWait(300)
check("넣기 → Ctrl+Z 로 그대로 돌아감", [q["name"] for q in w.doc["parts"]] == names0 and len(w.doc["params"]) == params0 and w.lib_panel.doc is w.doc)
w.redo(); QTest.qWait(300)
check("Ctrl+Y 로 다시 들어옴", [q["name"] for q in w.doc["parts"]] == names1 and w.lib_panel.doc is w.doc)
print(f"{sum(ok)}/{len(ok)} 통과"); sys.exit(0 if all(ok) else 1)
