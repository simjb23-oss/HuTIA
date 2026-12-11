# 기구학 화면 시험(김호철 2026-12-10) — H410 스크류를 돌리면 끼워진 부품이 따라 돌고, 구동 중 간섭을 잰다
#   python uitest_kin.py <h410_asm.hutia> [그림 폴더]
import sys, os, time, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QPushButton
from PySide6.QtTest import QTest
import numpy as np
import hutia_app as H, hutia_model as M, hutia_kin as K
HF = sys.argv[1]; OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "v10_asm")
os.makedirs(OUT, exist_ok=True)
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)


w = H.Hutia(); w.resize(1600, 1000); w.show(); w.testing = True; QTest.qWait(300)
P = w.asm_panel; KT = P.kin
w.tabs.setCurrentIndex(w.wb_keys.index("wb_asm")); QTest.qWait(80)
check("기구학 묶음이 조립 작업대에 붙음", KT is not None and KT.box.isVisible())
bs = [KT.box.findChild(QPushButton, k) for k in ("kin_add", "kin_auto", "kin_del", "kin_run", "kin_home")]
check("기구학 단추 5개 · 도움말 「무엇 — 순서」", all(b is not None and "—" in b.toolTip() for b in bs))
t = time.time(); w.file_open(HF); print("열기", round(time.time() - t, 1), flush=True)
doc = w.doc; names = [p["name"] for p in doc["parts"]]
SC = next(n for n in names if n.startswith("P41 "))
j = KT.auto(SC)
fol = [n.split()[0] for n in j["follow"]]
check("자동 회전: 스크류 축 = 세로(Z)", abs(abs(j["d"][2]) - 1) < 1e-3, j["d"])
check("스크류에 끼워진 부품이 같이 움직임(P42 · P43 · P24 · P25 · P23 · P22)", set(fol) == {"P42", "P43", "P24", "P25", "P23", "P22"}, fol)
check("몸체 · 드럼(P33) · 덮개(P45)는 안 따라감", not {"P14", "P33", "P45"} & set(fol))
t = time.time(); fr = KT.run(j["id"], 0.0, 360.0, 6, sync=True); dt = time.time() - t
print("구동", round(dt, 1), "초", flush=True)
mid = fr[2]   # 120°
moved = {names[i].split()[0] for i in mid["pls"]}
check("120° 에서 움직인 부품 = 스크류 + 끼워진 부품 7개", moved == {"P41"} | set(fol), sorted(moved))
o, d = np.array(j["o"]), np.array(j["d"])
R = np.array(M.axis_matrix(tuple(d), 120.0))
errs = []
for i, pl in mid["pls"].items():   # 부품 위 한 점이 스크류 축 둘레로 똑같이 120° 돌았는지
    p0 = np.array(M.to_world(doc["parts"][i]["placement"], (10.0, 5.0, 3.0))); p1 = np.array(M.to_world(pl, (10.0, 5.0, 3.0)))
    errs.append(float(np.linalg.norm(R @ (p0 - o) + o - p1)))
check("따라간 부품 모두 스크류와 같은 각도(점 오차 < 1e-6 mm)", max(errs) < 1e-6, max(errs))
check("360° 에서 처음 자리로 돌아옴", all(np.allclose(M.rot_matrix(pl), M.rot_matrix(doc["parts"][i]["placement"]), atol=1e-9) for i, pl in fr[-1]["pls"].items()) or not fr[-1]["pls"])
check("문서 자리는 안 바뀜(그림만)", doc["parts"][names.index(SC)]["placement"].get("rz", 0.0) == 0.0)
hits = [(f["v"], f["hits"]) for f in fr if f["hits"]]
print("구동 중 간섭", json.dumps(hits, ensure_ascii=False), flush=True)
check("구동 중 간섭 검사가 칸마다 돎(목록 · 상태 줄)", len(fr) == 7 and "끝" in KT.state.text(), KT.state.text())
# 간섭이 실제로 잡히는지: 스크류 몸을 축 따라 아래로 밀면(미끄럼) 드럼 · 몸체에 박힌다
jp = KT.add(type="prismatic", base=None, move=SC, o=j["o"], d=j["d"])
jp["follow"] = list(j["follow"])
frp = KT.run(jp["id"], 0.0, 30.0, 6, sync=True)
hp = [(f["v"], f["hits"]) for f in frp if f["hits"]]
print("밀기 간섭", json.dumps(hp, ensure_ascii=False)[:600], flush=True)
check("스크류를 축 따라 30 mm 밀면 간섭이 잡힘(처음 칸은 없음 · 드럼 P33)", hp and not frp[0]["hits"] and any("P33" in h[1] for _v, hh in hp for h in hh), [(v, len(h)) for v, h in hp])
check("간섭 목록 · 빨강", KT.hl.count() == len(hp) and bool(KT.state.text()), KT.hl.count())
ks = K.kin(doc); ks["joints"] = [x for x in ks["joints"] if x["id"] != jp["id"]]; KT.fill()
# 그림: 스크류와 따라간 부품 · 드럼만 보이게(몸체에 가려서) 120° 자리
keep = {names.index(SC)} | {names.index(n) for n in j["follow"]} | {k for k, n in enumerate(names) if n.startswith("P33 ")}
for act, info in w.pick_index.items():
    act.SetVisibility(info[0] in keep)
KT.show(mid["T"], set()); w.view_iso(); w.view_fit(); QTest.qWait(200)
w.save_window_shot(os.path.join(OUT, "kin_h410_screw120.png"))
KT.show(frp[-1]["T"], {n for h in frp[-1]["hits"] for n in h[:2]}); QTest.qWait(150)
w.save_window_shot(os.path.join(OUT, "kin_h410_push6.png"))
for act in w.pick_index:
    act.SetVisibility(True)
# 기어 · 랙 화면 길: 스크류 회전에 P13(출력축)을 기어로 묶어 보기(비율 −0.5) — 묶은 쪽도 돌아야 함
P13 = next(n for n in names if n.startswith("P13 "))
j2 = KT.add(type="revolute", base=None, move=P13)
g = KT.add(type="gear", j1=j["id"], j2=j2["id"], value=-0.5)
val = K.values(doc, {j["id"]: 90.0})
check("기어 묶음: 스크류 90° → P13 −45°", abs(val[j2["id"]][0] + 45) < 1e-9, val.get(j2["id"]))
check("조인트 목록 3줄", KT.lst.count() == 3, [KT.lst.item(k).text() for k in range(KT.lst.count())])
KT.home()
print(f"결과: {sum(ok)}개 통과 · {len(ok) - sum(ok)}개 실패", flush=True)
json.dump({"follow": j["follow"], "run_s": round(dt, 1), "hits": hits}, open(os.path.join(OUT, "kin_h410.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
app.quit()
