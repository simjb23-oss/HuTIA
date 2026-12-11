# 기구학 2차 화면 시험(김호철 2026-12-10) — H410: 구속→조인트 · 한계에서 멈춤 · 법칙 구동 · 센서 그래프 · 궤적 · 쓸고 간 부피 STEP · 영상
#   python uitest_kin2.py <h410_asm.hutia> [결과 폴더]
import sys, os, time, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QPushButton
from PySide6.QtTest import QTest
import numpy as np
import hutia_app as H, hutia_model as M, hutia_kin as K, hutia_kin2 as K2
HF = sys.argv[1]; OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "v10_asm")
os.makedirs(OUT, exist_ok=True)
FF = r"C:\Users\USER\.genteam\agents\agent_n0aqb8ehx1bh\tools\ffmpeg\bin\ffmpeg.exe"
if os.path.exists(FF):
    os.environ["HUTIA_FFMPEG"] = FF
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []; info = {}


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)


w = H.Hutia(); w.resize(1600, 1000); w.show(); w.testing = True; QTest.qWait(300)
P = w.asm_panel; KT = P.kin; K2T = getattr(KT, "k2", None)
w.tabs.setCurrentIndex(w.wb_keys.index("wb_asm")); QTest.qWait(80)
check("기구학 2 묶음이 조립 작업대에 붙음", K2T is not None and K2T.box.isVisible())
keys = ("kin_conv", "kin_conv_apply", "kin_lim", "kin_law_set", "kin_law_run", "kin_sensor", "kin_graph", "kin_swept", "kin_video")
bs = [K2T.box.findChild(QPushButton, k) for k in keys]
check("2차 단추 9개 · 도움말 「무엇 — ① ②」", all(b is not None and "—" in b.toolTip() and "①" in b.toolTip() for b in bs))
t = time.time(); w.file_open(HF); print("열기", round(time.time() - t, 1), flush=True)
doc = w.doc; names = [p["name"] for p in doc["parts"]]; short = lambda n: n.split()[0]
# ① 구속 → 조인트
t = time.time(); props = K2T.convert(); info["변환 초"] = round(time.time() - t, 1)
info["제안"] = [(p["type"], short(p["base"]), short(p["move"]), [short(x) for x in p.get("follow", [])]) for p in props if p.get("type")]
info["건너뜀"] = len([p for p in props if not p.get("type")])
for x in info["제안"]:
    print("   제안", x, flush=True)
kinds = {p["type"] for p in props if p.get("type")}
check("H410 구속 → 조인트 제안(회전 · 원통 등)과 건너뛴 까닭", "revolute" in kinds and K2T.pl.count() == len(props), (info["변환 초"], len(info["제안"]), info["건너뜀"]))
ks = [k for k, p in enumerate(props) if p.get("type") and short(p["move"]) == "P41"]
check("스크류(P41)는 회전 제안 · 축 세로", ks and props[ks[0]]["type"] == "revolute" and abs(abs(props[ks[0]]["d"][2]) - 1) < 1e-3, ks and props[ks[0]])
dr = [p for p in props if p.get("type") and short(p["move"]) == "P33"]
info["드럼 제안"] = [(p["type"], p["why"]) for p in dr]
js = K2T.apply(pick=ks)   # 드럼(P33)은 넣지 않음 — 기어비가 확인될 때까지 고정(곽두팔 2026-12-10)
J = js[0]["id"]
check("제안 넣기(스크류만) → 조인트 목록 1줄 · 드럼은 고정", KT.lst.count() == 1 and not any(short(n) == "P33" for n in K.moving_parts(doc)), [KT.lst.item(k).text() for k in range(KT.lst.count())])
info["스크류 같이 움직임"] = [short(x) for x in js[0]["follow"]]
check("넣지 않은 제안의 끼운 부품(P42 · P43 · P24 …)은 스크류에 붙어 같이 돎 · 드럼 P33 은 안 따라감", {"P42", "P43", "P24"} <= set(info["스크류 같이 움직임"]) and "P33" not in info["스크류 같이 움직임"], info["스크류 같이 움직임"])
# ② 한계 — 구동 0→360° 12칸, 최대 270° 에서 멈춤
KT.lst.setCurrentRow(0); KT.lst.item(0).setSelected(True)
K2T.lo.setText("0"); K2T.hi.setText("270"); K2T.set_limit()
check("한계 정하기 → 목록에 [0~270°]", "0~270°" in KT.lst.item(0).text(), KT.lst.item(0).text())
fr = KT.run(J, 0.0, 360.0, 12, sync=True)
check("구동 0→360° 가 270° 칸에서 멈춤 · 빨강 줄 「한계 넘음」", len(fr) == 10 and abs(fr[-1]["v"] - 270) < 1e-9 and "한계 넘음" in KT.state.text() and KT.hl.count() >= 1, (len(fr), KT.state.text()))
# ③ 법칙 구동(한계 걸린 채로 → 멈춤, 한계 풀고 → 끝까지)
K2T.law.setText("360*t"); K2T.set_law()
lf = K2T.run_law(1.0, 12, sync=True)
check("법칙 θ=360·t 도 270° 에서 멈춤(t=0.75 까지 10칸)", len(lf) == 10 and K2T.stop and "멈춤" in K2T.state.text(), (len(lf), K2T.state.text()))
K2T.lo.setText(""); K2T.hi.setText(""); K2T.set_limit()
K2T.set_law(expr="360*t")
t = time.time(); lf = K2T.run_law(1.0, 24, sync=True); info["법칙 구동 초(25칸 · 간섭 포함)"] = round(time.time() - t, 1)
check("한계 풀고 법칙 구동 25칸 끝까지 · 상태 줄 「끝」", len(lf) == 25 and "끝" in K2T.state.text() and abs(lf[-1]["vals"][J][0] - 360) < 1e-9, K2T.state.text())
info["법칙 구동 간섭 칸"] = [(round(f["t"], 3), f["hits"]) for f in lf if f["hits"]][:5]
# ④ 센서: 스크류 겉면에서 축에서 가장 먼 점을 「누른 점」으로
import hutia_fastmesh as FM
si = names.index(next(n for n in names if short(n) == "P41")); o, d = np.array(js[0]["o"]), np.array(js[0]["d"])
pts = np.array([M.to_world(doc["parts"][si]["placement"], tuple(q)) for q in FM.mesh(w.built[si][0])[0][::7]])
rr = np.linalg.norm(np.cross(pts - o, d), axis=1); k = int(rr.argmax()); best = (float(rr[k]), 0, pts[k])
KT.show(lf[8]["T"], set())   # 그림이 돌아간 채로 눌러도 처음 자리 점으로 되돌리는지
Tn = np.asarray(lf[8]["T"][names[si]]); w._kin_pick_xyz = tuple((Tn @ np.r_[pts[k], 1.0])[:3])
w.sel_items = [(si, "face", 0)]
s = K2T.add_sensor()
check("돌아간 그림에서 누른 점 → 처음 자리 점으로 센서", np.allclose(s["p"], pts[k], atol=1e-6), (s["p"], pts[k]))
g = K2T.graph(show=True); QTest.qWait(200)
sp = np.linalg.norm(g["V"], axis=1)[2:-2]; dth = 2 * np.pi / 24
want = 2 * np.pi * best[0] * np.sin(dth) / dth   # 중앙 차분은 두 칸 현(chord) — 칸 15° 면 참값의 0.9886배
info["센서 반지름 mm"] = round(float(best[0]), 2); info["속력 평균 mm/s"] = round(float(sp.mean()), 2); info["ω·r"] = round(float(want), 2)
check("센서 속력 = ω·r(칸 현 보정, 0.1% 안) · 그래프 PNG · CSV", abs(sp.mean() - want) / want < 0.001 and os.path.getsize(g["png"]) > 10000 and os.path.exists(g["csv"]), (info["속력 평균 mm/s"], info["ω·r"]))
check("궤적 선 · 센서 점이 3D 창에", len(K2T.actors) >= 2)
# 그림: 스크류 · 따라간 부품만 보이고 궤적
keep = {si} | {names.index(n) for n in js[0]["follow"]}
for act, inf in w.pick_index.items():
    act.SetVisibility(inf[0] in keep)
act41 = next(act for act, inf in w.pick_index.items() if inf[0] == si)
z0 = act41.GetBounds()[4:6]; KT.show(lf[6]["T"], set()); z1 = act41.GetBounds()[4:6]
check("돌린 그림도 제자리 높이(액터 자리 변환 × 움직임 — 1차 그림 버그 바로잡음)", np.allclose(z0, z1, atol=1e-3), (z0, z1))
w.view_iso(); w.view_fit(); QTest.qWait(200)
w.save_window_shot(os.path.join(OUT, "kin2_trace.png"))
# ⑤ 쓸고 간 부피 — 스크류만 12칸
w.statusBar().messageChanged.connect(lambda m: print("   ", m, flush=True) if m.startswith("쓸고 간") else None)
t = time.time(); sw = K2T.swept(names=[names[si]], max_n=12); info["쓸고 간 부피"] = {k: sw[k] for k in ("vol", "n", "parts", "s", "method", "path")}
v1 = w.built[si][0].val().Volume()
check("쓸고 간 부피 STEP(스크류 12자리, 면 많아 삼각망) > 스크류 하나 · 파일", sw["vol"] > v1 * 1.01 and os.path.getsize(sw["path"]) > 10000, (round(v1), round(sw["vol"]), sw["s"], sw["method"]))
# ⑥ 영상
t = time.time(); vd = K2T.video(fps=12, out=os.path.join(OUT, "kin2_video")); info["영상"] = {"path": vd["path"], "칸": vd["n"], "초": round(time.time() - t, 1)}
check("영상 저장: 25장 PNG + MP4(ffmpeg) 또는 GIF", vd["n"] == 25 and os.path.getsize(vd["path"]) > 20000 and len([f for f in os.listdir(vd["dir"]) if f.endswith(".png")]) == 25, vd["path"])
for act in w.pick_index:
    act.SetVisibility(True)
# 문서 자리는 안 바뀜
check("문서 자리는 그대로(그림만 움직임)", doc["parts"][si]["placement"].get("rz", 0.0) == 0.0)
check("상태 줄 오류 없음", "오류" not in K2T.state.text(), K2T.state.text())
KT.home(); w.save_window_shot(os.path.join(OUT, "kin2_panel.png"))
check("처음 자리 → 액터 변환 되돌림", np.allclose(act41.GetBounds()[4:6], z0, atol=1e-3))
print(f"결과: {sum(ok)}개 통과 · {len(ok) - sum(ok)}개 실패", flush=True)
json.dump(info, open(os.path.join(OUT, "kin2_h410.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
app.quit()
