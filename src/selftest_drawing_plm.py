# 표제란 ↔ PLM 시험 (주철민) — engine/venv/Scripts/python.exe -I -X utf8 src/selftest_drawing_plm.py [결과 폴더]
# 합격 기준: 개정을 A → B 로 올리면 도면 표제란 · 개정 표도 B, 승인 전 도면에는 「미승인」, 승인되면 검토 · 승인 칸에 이름 · 날짜.
# 함께: 상세도 B 치수 글이 상세 원 밖(빗금 위가 아님) · 스케처 [나가기] 단추 이름이 잘리지 않음.
import sys, os, math, datetime
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"))
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_model as M
import hutia_library as L
import hutia_drawing as D
import hutia_drawing_auto as DA
import hutia_drafting as DR
import hutia_plm as P
import hutia_plm_flow as W

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out", "drawing_plm")
os.makedirs(OUT, exist_ok=True)
bad = 0
TODAY = datetime.date.today().isoformat()


def ok(n, c, m=""):
    global bad
    if not c: bad += 1
    print(("OK   " if c else "FAIL ") + n, m)


def texts(sh):
    return [str(it[3]) for it in sh.items if it[0] == "text"]


def cell_text(sh, label):
    """표제란 칸 「label」 의 값(같은 칸 아래 글)."""
    its = [it for it in sh.items if it[0] == "text"]
    for it in its:
        if it[3] == label and it[4] == 2.0:
            return next((o[3] for o in its if abs(o[1] - it[1]) < 1e-6 and abs(o[2] - (it[2] - 4.3)) < 1e-6), None)
    return None


def rev_rows(sh):
    """개정 표의 판 칸 글(아래에서 위로 그린 것 중 「판」 머리 아래)."""
    x1 = sh.w - DA.MARGIN; x0 = x1 - DA.TB_W
    return [it[3] for it in sh.items if it[0] == "text" and abs(it[1] - (x0 + 1.2)) < 1e-6 and it[4] == 2.6]


doc = L.make("드럼")
M.rebuild_doc(doc)                      # PLM 품번 · 개정 · 무게가 저절로 붙는다(hutia_plm.after_rebuild)
pl = doc["parts"][0]["plm"]
drum = doc["parts"][0]["name"]
ok("PLM 품번이 붙음(HT-0001 꼴)", str(pl.get("pn", "")).startswith("HT-0"), pl.get("pn"))

# ── 1) 승인 전 A ──
sh = DA.auto_part_sheet(doc, drum)
inf = sh.meta["info"]
ok("표제란 품번 = PLM 품번(「HT-드럼」 아님)", cell_text(sh, "품번") == pl["pn"] and inf["pn"] == pl["pn"], cell_text(sh, "품번"))
ok("표제란 개정 A", cell_text(sh, "개정") == "A")
ok("표제란 재질 · 무게 = PLM", cell_text(sh, "재질") == doc["parts"][0].get("material", "스테인리스") and
   cell_text(sh, "무게") == f"{pl['mass_g']:.1f} g", (cell_text(sh, "재질"), cell_text(sh, "무게"), pl.get("mass_g")))
ok("승인 전 → 「미승인」 도장", "미승인" in texts(sh) and inf.get("unapproved") is True, inf.get("state"))
ok("검토 · 승인 칸 비어 있음(—)", cell_text(sh, "검토") == "—" and cell_text(sh, "승인") == "—")
D.render(sh, os.path.join(OUT, "drum_A_unapproved.png"))

# ── 2) 승인 흐름: 작성 → 검토 → 승인 ──
W.submit(doc, drum, by="주철민")
W.review(doc, drum, by="곽두팔")
sh = DA.auto_part_sheet(doc, drum)
ok("검토만 끝남 → 검토 칸 이름 · 날짜, 아직 「미승인」", cell_text(sh, "검토") == f"곽두팔  {TODAY}" and "미승인" in texts(sh), cell_text(sh, "검토"))
W.approve(doc, drum, by="심준보")
sh = DA.auto_part_sheet(doc, drum)
ok("승인 → 승인 칸 「심준보 날짜」", cell_text(sh, "승인") == f"심준보  {TODAY}", cell_text(sh, "승인"))
ok("승인 → 「미승인」 없음", "미승인" not in texts(sh) and not sh.meta["info"].get("unapproved"))
def rev_by(sh, rev):
    x1 = sh.w - DA.MARGIN; x0 = x1 - DA.TB_W
    its = [it for it in sh.items if it[0] == "text" and it[4] == 2.6]
    row = next(it for it in its if abs(it[1] - (x0 + 1.2)) < 1e-6 and it[3] == rev)
    return next(it[3] for it in its if abs(it[2] - row[2]) < 1e-6 and abs(it[1] - (x0 + 14 + 26 + 100 + 1.2)) < 1e-6)
ok("작성 칸 = 개정 표 A 줄 작성자(PLM)", cell_text(sh, "작성").split()[0] == rev_by(sh, "A"), (cell_text(sh, "작성"), rev_by(sh, "A")))
D.render(sh, os.path.join(OUT, "drum_A_approved.png"))

# ── 3) 새 개정 B ──
nr = W.new_revision(doc, drum, by="주철민", note="벽 두께 변경")
sh = DA.auto_part_sheet(doc, drum)
rows = rev_rows(sh)
ok("새 개정 → 표제란 개정 B", nr == "B" and cell_text(sh, "개정") == "B", (nr, cell_text(sh, "개정")))
ok("개정 표 = 판 · A · B (새 판 B 가 표제란 바로 위)", rows[-1] == "판" and rows[:2] == ["B", "A"] or rows == ["B", "A", "판"] or rows[::-1][:3] == ["판", "A", "B"], rows)
tx = texts(sh)
ok("개정 표 B 줄 내용 「새 개정(벽 두께 변경)」", any("새 개정(벽 두께 변경)" in t for t in tx), [t for t in tx if "개정" in t])
ok("개정 표 A 줄에 「승인 심준보」", any("승인 심준보" in t for t in tx))
ok("B 는 승인 전 → 「미승인」 다시 · 승인 칸 비움", "미승인" in tx and cell_text(sh, "승인") == "—" and cell_text(sh, "검토") == "—")
ok("도장에 개정 · 상태", "개정 B · 작성" in tx, [t for t in tx if t.startswith("개정 ")])
ok("B 작성 칸 = 개정 표 B 줄 작성자 = 주철민(새 개정 연 사람)", cell_text(sh, "작성") == f"주철민  {TODAY}" and rev_by(sh, "B") == "주철민", (cell_text(sh, "작성"), rev_by(sh, "B")))
D.render(sh, os.path.join(OUT, "drum_B_unapproved.png"))

# ── 4) 도면 작업대(hutia_drafting)도 같은 표제란 ──
dw = DR.wizard(doc, drum)
shd = DR.render_sheet(dw, doc)
tx = texts(shd)
ok("도면 작업대 표제란도 개정 B · 품번 · 미승인", pl["pn"] in tx and "미승인" in tx and any("새 개정(벽 두께 변경)" in t for t in tx))

# ── 5) PLM 기록 없는 부품은 예전 그대로 ──
d0 = L.make("드럼"); d0["parts"][0].pop("plm", None)
sh0 = DA.auto_part_sheet(d0, d0["parts"][0]["name"])
ok("PLM 없음 → 「HT-이름」 · A · 미승인 도장 없음", cell_text(sh0, "품번") == f"HT-{d0['parts'][0]['name']}" and cell_text(sh0, "개정") == "A"
   and "미승인" not in texts(sh0) and cell_text(sh0, "작성").startswith("휴티아 자동"), cell_text(sh0, "품번"))
ok("표제란 함수 이름 · 인자 그대로", DA.hurom_title_block.__code__.co_varnames[:2] == ("sh", "info") and
   DA._info.__code__.co_varnames[:5] == ("doc", "part", "scale", "mass_g", "extra"))

# ── 6) 상세도 B 치수 글이 상세 원 밖 ──
(dc, R) = sh.detail_circle
lab = [it for it in sh.items if it[0] == "text" and "±0.1" in str(it[3]) and it[9] == "DIM"]
outs = []
for it in lab:
    x0, y0, x1, y1 = DA.text_box(it)
    near = min(math.hypot(min(max(dc[0], x0), x1) - dc[0], min(max(dc[1], y0), y1) - dc[1]), 1e9)   # 글 상자에서 원 중심까지 가장 가까운 거리
    outs.append(round(near - R, 2))
ok("상세도 B 치수 글 2개 모두 원 밖(빗금 · 원 선과 안 겹침)", len(lab) >= 2 and all(o > 0 for o in outs), outs)
p = os.path.join(OUT, "drum_B_unapproved.png")
from PIL import Image
im = Image.open(p); w, h = im.size; k = w / sh.w
im.crop((int((dc[0] - R - 40) * k), int(h - (dc[1] + R + 12) * k), int((dc[0] + R + 30) * k), int(h - (dc[1] - R - 14) * k))).save(os.path.join(OUT, "detail_B.png"))
im.crop((int((sh.w - DA.MARGIN - DA.TB_W - 2) * k), int(h - (DA.MARGIN + DA.TB_H + 4 * DA.REV_H + 2) * k), w, int(h - (DA.MARGIN - 2) * k))).save(os.path.join(OUT, "title_B.png"))

# ── 7) 스케처 [나가기] 단추 이름이 잘리지 않음 ──
from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication(sys.argv)
import hutia_sketch_ui as SU
from hutia_sketch import Sketch
ed = SU.SketchEditor(None, Sketch().to_dict()); ed.resize(1000, 640); ed.show(); app.processEvents()
b = ed.exit_btn; fm = b.fontMetrics()
need = max(fm.horizontalAdvance(t) for t in b.text().split("\n")) + 16
ok("나가기 단추 두 줄 · 글 폭 ≤ 단추 폭(잘리지 않음)", "\n" in b.text() and need <= b.width(), (b.text().split("\n"), need, b.width()))
ed.grab().save(os.path.join(OUT, "sketch_exit.png"))

print(f"\n결과 폴더 {OUT}")
print("모두 통과" if bad == 0 else f"실패 {bad}개")
sys.exit(1 if bad else 0)
