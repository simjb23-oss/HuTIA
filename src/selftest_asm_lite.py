# hutia_asm_lite 시험 (박철중 2026-12-11) — python selftest_asm_lite.py (src 를 HUTIA_SRC 또는 C:\hutia_run\hu-cad\src 에서 찾음)
import os, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.environ.get("HUTIA_SRC", r"C:\hutia_run\hu-cad\src")
sys.path[:0] = [HERE, SRC]
import cadquery as cq
import hutia_model as M
import hutia_dispcache as D
import hutia_asm_lite as L

ok = 0; bad = []


def check(name, cond):
    global ok
    if cond:
        ok += 1
    else:
        bad.append(name)
    print(("통과 " if cond else "실패 ") + name, flush=True)


tmp = tempfile.mkdtemp(prefix="asmlite_")
box_step = os.path.join(tmp, "box.step"); shell_step = os.path.join(tmp, "shell.step")
cq.exporters.export(cq.Workplane().box(20, 10, 5), box_step)
cq.exporters.export(cq.Workplane(obj=cq.Workplane().rect(30, 30).extrude(10).val().Faces()[0]), shell_step)


def part(name, path, x=0.0, note=None):
    p = M.new_part(name)
    p["features"].append({"id": "f1", "type": "step", "name": "STEP", "params": {"path": path}, "op": "union", "suppressed": False})
    p["placement"]["x"] = x
    if note:
        p["shape_note"] = note
    return p


def doc():
    return {"format": 1, "units": "mm", "params": [], "mates": [],
            "parts": [part("껍질", shell_step, note="곡면만(고체 없음)"), part("상자", box_step), part("상자2", box_step, x=50)]}


reads = []   # 껍질 STEP 을 실제로 읽었는지는 read_step 부름으로 본다(곡면만 STEP 은 기본 만들기에서도 None 이 될 수 있음)
_rs = M.read_step
M.read_step = lambda path, *a, **k: (reads.append(os.path.basename(path)), _rs(path, *a, **k))[1]


def read_shell(fn):
    reads.clear(); fn(); return "shell.step" in reads


f0, f1, fp0 = M.rebuild_doc, M.rebuild, D.fingerprint
L.install()
check("install: rebuild_doc · rebuild · fingerprint 바뀜", M.rebuild_doc is L._rebuild_doc and M.rebuild is L._rebuild_part and D.fingerprint is L.fingerprint)
L.install()
check("install 두 번 해도 한 겹", L._orig is f0 and L._orig_part is f1)

d = doc()
built, env, pe, me = M.rebuild_doc(d)
check("부품 수 · 순서 그대로(3개)", len(built) == 3)
check("껍질 부품은 읽지 않음(None)", built[0][0] is None and d["parts"][0].get("_shell_skipped"))
check("고체 부품은 그대로 만들어짐", built[1][0] is not None and built[2][0] is not None and not d["parts"][1].get("_shell_skipped"))
check("고체 부품 부피 20×10×5", abs(built[1][0].val().Volume() - 1000) < 1e-3)
check("skipped() 가 이름을 돌려줌", L.skipped(d) == ["껍질"])
check("오류 없음", not any(b[1] for b in built) and not pe)

check("문서 다시 만들기에서는 껍질 STEP 을 안 읽음", not read_shell(lambda: M.rebuild_doc(d)) and "box.step" in reads)
check("rebuild 하나만 부르면 껍질도 읽는다(문서 밖)", read_shell(lambda: M.rebuild(d["parts"][0])))

d["show_shells"] = True
check("show_shells=True → 껍질도 읽음", read_shell(lambda: M.rebuild_doc(d)) and not d["parts"][0].get("_shell_skipped"))
d["show_shells"] = False

d2 = doc(); d2["mates"] = [{"type": "offset", "base": "상자", "move": "상자2", "gap": 0.0}]
try:
    b3, _, _, merr = M.rebuild_doc(d2)
    check("구속이 껍질 뒤 번호로도 풀림(오류 없음)", not merr)
except Exception as e:
    print("  구속 예외:", e); check("구속이 껍질 뒤 번호로도 풀림(오류 없음)", False)

s1 = cq.Workplane().box(20, 10, 5).val(); s2 = cq.Workplane().box(20, 10, 5).val()
k1 = L.fingerprint(s1, range(6), 0.05, 0.2)
check("지문: 같은 모양 같은 값", k1 == L.fingerprint(s2, range(6), 0.05, 0.2))
check("지문: 옮기면 달라짐", k1 != L.fingerprint(s1.moved(cq.Location(cq.Vector(1, 0, 0))), range(6), 0.05, 0.2))
check("지문: 크기 바뀌면 달라짐", k1 != L.fingerprint(cq.Workplane().box(20, 10, 6).val(), range(6), 0.05, 0.2))
check("지문: 품질값 바뀌면 달라짐", k1 != L.fingerprint(s1, range(6), 0.1, 0.2))
big = cq.Workplane().box(50, 50, 10).faces(">Z").workplane().rarray(5, 5, 8, 8).hole(2).val()
k2 = L.fingerprint(big, range(len(big.Faces())), 0.05, 0.2)
far = big.cut(cq.Workplane().box(2, 2, 2).translate((24, 24, 5)).val())
check("지문: 꼭짓점 많은 모양에서 끝쪽만 바뀌어도 달라짐", k2 != L.fingerprint(far, range(len(far.Faces())), 0.05, 0.2))
t = time.time(); [L.fingerprint(big, range(len(big.Faces())), 0.05, 0.2) for _ in range(20)]
check(f"지문 빠름(20번 {time.time() - t:.3f}초 < 1)", time.time() - t < 1)

os.environ["LOCALAPPDATA"] = tmp
pd1, fl1 = D.poly_faces(cq.Workplane(obj=s1))
pd2, fl2 = D.poly_faces(cq.Workplane(obj=s2))
check("화면 캐시: 새 지문으로 그려짐(삼각형 있음)", pd1.GetNumberOfCells() > 0 and pd1.GetNumberOfCells() == pd2.GetNumberOfCells())

L.uninstall()
check("uninstall: 원래대로", M.rebuild_doc is f0 and M.rebuild is f1 and D.fingerprint is fp0)
check("빼면 껍질도 다시 읽음", read_shell(lambda: M.rebuild_doc(doc())))

print(f"\nselftest_asm_lite {ok}/{ok + len(bad)}" + (" 실패: " + ", ".join(bad) if bad else ""))
sys.exit(1 if bad else 0)
