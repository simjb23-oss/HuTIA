"""selftest_step_cache — hutia_step_salvage · hutia_step_cache 시험 (조태산 2026-12-11)

hu-cad\\src 에서:  engine\\venv\\Scripts\\python.exe <이 폴더>\\selftest_step_cache.py [큰.stp ...]
  HUTIA_SRC 환경 변수나 같은 폴더/위 폴더에서 hutia_model.py 를 찾는다.
  큰 STEP 을 주면 처음 · 두 번째 열기 시간도 잰다(H410 등).
"""
import os
import re
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for cand in [os.environ.get("HUTIA_SRC", ""), os.getcwd(), os.path.join(os.getcwd(), "src")]:
    if cand and os.path.exists(os.path.join(cand, "hutia_model.py")):
        sys.path.insert(0, cand)
        break

import cadquery as cq  # noqa: E402
import hutia_assembly as A  # noqa: E402
import hutia_model as M  # noqa: E402
import hutia_step_cache as C  # noqa: E402
import hutia_step_salvage as SV  # noqa: E402

results = []


def check(name, ok, info=""):
    results.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {info}")


def vol(sh):
    from OCP.GProp import GProp_GProps
    from OCP.BRepGProp import BRepGProp
    g = GProp_GProps()
    BRepGProp.VolumeProperties_s(sh.wrapped, g)
    return g.Mass()


def make_asm(path, n=6):
    """부품 n개 조립 STEP(이름 · 자리 있음)."""
    asm = cq.Assembly(name="TOP")
    for i in range(n):
        if i % 3 == 0:
            s = cq.Workplane().box(20 + i, 10, 5)
        elif i % 3 == 1:
            s = cq.Workplane().cylinder(15, 4 + i)
        else:
            s = cq.Workplane().sphere(6 + i).cut(cq.Workplane().box(4, 4, 30))
        asm.add(s, name=f"PART{i}", loc=cq.Location((40 * i, 7 * i, -3 * i), (0, 0, 1), 15 * i))
    asm.save(path, "STEP")
    return path


def truncate(src, dst, frac):
    data = open(src, "rb").read()
    open(dst, "wb").write(data[:int(len(data) * frac)])
    return dst


def dangling(path):
    txt = open(path, encoding="latin-1").read()
    body = txt[txt.find("DATA;") + 5:]
    ids = set(int(x) for x in re.findall(r"^#(\d+)\s*=", body, re.M))
    refs = set(int(x) for x in re.findall(r"#(\d+)", re.sub(r"'(?:[^']|'')*'", "''", body)))
    return len(refs - ids), txt.rstrip().endswith("END-ISO-10303-21;")


tmp = tempfile.mkdtemp(prefix="stepcache_")
try:
    full = make_asm(os.path.join(tmp, "asm6.step"))
    ref = A.read_step_asm(full)

    # ── 1. 캐시: 결과가 원래 함수와 같다
    C.clear(full)
    t = time.time(); a1 = C.read_step_asm(full); t1 = time.time() - t
    check("cache first open = original (parts)", len(a1) == len(ref) == 6, f"{len(a1)}/{len(ref)}")
    same = all(n1 == n2 and abs(vol(s1) - vol(s2)) < 1e-6 * max(1, vol(s2)) and
               all(abs(float(p1[k]) - float(p2[k])) < 1e-9 for k in ("x", "y", "z"))
               for (n1, s1, p1), (n2, s2, p2) in zip(a1, ref))
    check("cache first open = original (names · volume · position)", same)
    d = C.cache_dir(full)
    check("cache written", d and os.path.exists(os.path.join(d, "manifest.pkl")), str(d))
    C._MEM.clear()
    t = time.time(); a2 = C.read_step_asm(full); t2 = time.time() - t
    same2 = all(n1 == n2 and abs(vol(s1) - vol(s2)) < 1e-6 * max(1, vol(s2)) and p1 == p2
                for (n1, s1, p1), (n2, s2, p2) in zip(a2, a1))
    check("cache second open = first (from disk)", len(a2) == 6 and same2, f"first {t1:.2f}s second {t2:.3f}s")
    # 처음 열기가 1초 아래인 작은 파일은 시계 오차가 더 커서 속도는 재지 않는다(큰 파일 속도는 아래 big 시험에서).
    check("cache second open faster", t1 < 1.0 or t2 < t1, f"{t1 / max(t2, 1e-6):.1f}x" + (" (1초 아래 작은 파일, 속도 비교 건너뜀)" if t1 < 1.0 else ""))

    # ── 1b. 하위 조립 · 고체 여럿 든 부품: 두 번째 열기의 부품 트리 · 고체 수가 원래 함수와 같다
    nested = os.path.join(tmp, "nested.step")
    sub2 = cq.Assembly(name="SUB2")
    sub2.add(cq.Workplane().box(5, 5, 5), name="LEAF_A", loc=cq.Location((1, 2, 3)))
    sub2.add(cq.Workplane().cylinder(6, 2), name="LEAF_B", loc=cq.Location((10, 0, 0), (1, 0, 0), 30))
    sub1 = cq.Assembly(name="SUB1")
    sub1.add(sub2, name="SUB2", loc=cq.Location((0, 20, 0)))
    multi = cq.Workplane().pushPoints([(0, 0), (12, 0), (24, 0)]).box(8, 8, 8)  # 한 부품에 고체 3개
    sub1.add(multi, name="MULTI", loc=cq.Location((0, 0, 15), (0, 0, 1), 45))
    top = cq.Assembly(name="TOP")
    top.add(sub1, name="SUB1", loc=cq.Location((100, 0, 0)))
    top.add(sub1, name="SUB1_COPY", loc=cq.Location((-100, 0, 0), (0, 0, 1), 90))  # 같은 하위 조립 두 번
    top.add(cq.Workplane().sphere(4), name="BALL")
    top.save(nested, "STEP")
    refn = A.read_step_asm(nested)
    C.clear(nested); C._MEM.clear()
    n1 = C.read_step_asm(nested); C._MEM.clear()
    n2 = C.read_step_asm(nested)
    sol_ref = sum(C._solids(s) for _, s, _ in refn)
    check("nested: original walks into sub-assemblies", len(refn) == 7 and sol_ref == 11, f"parts {len(refn)} solids {sol_ref}")
    check("nested: second open tree = original (names · solids · place)", C.tree_sig(n2) == C.tree_sig(refn) == C.tree_sig(n1),
          f"parts {len(n2)} solids {sum(C._solids(s) for _, s, _ in n2)}")
    vok = all(abs(vol(a) - vol(b)) < 1e-6 * max(1, vol(b)) for (_, a, _), (_, b, _) in zip(n2, refn))
    check("nested: second open volumes = original", vok)
    pr = C.profile(nested)
    check("profile reports solids + tree", pr["solids_first"] == pr["solids_second"] == 11 and pr["tree_same"], str({k: pr[k] for k in ("parts", "solids_first", "solids_second", "tree_same")}))

    # ── 2. 원본이 바뀌면 새로 읽는다
    os.utime(full, None)
    st = os.stat(full)
    os.utime(full, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))
    check("changed file → new key", C.cache_dir(full) is None)
    C._MEM.clear()
    a3 = C.read_step_asm(full)
    check("changed file re-read ok", len(a3) == 6 and C.cache_dir(full) is not None)

    # ── 3. 망가진 캐시는 버리고 다시 읽는다
    d = C.cache_dir(full)
    open(os.path.join(d, "p0000.bbrep"), "wb").write(b"garbage")
    C._MEM.clear()
    try:
        a4 = C.read_step_asm(full); ok = len(a4) == 6
    except Exception as e:
        ok = False; print("   ", e)
    check("corrupt cache → re-read", ok)

    # ── 4. 잘린 파일: 고친 STEP 에 끊긴 참조가 없고, 온전한 고체만 들어온다
    full_txt = open(full, encoding="latin-1").read()
    seen_partial = False
    for frac in (0.98, 0.9, 0.8, 0.7):
        tp = truncate(full, os.path.join(tmp, f"cut{int(frac * 100)}.step"), frac)
        check(f"cut {frac:.0%}: detected", SV.check(tp)["truncated"])
        fixed = os.path.join(tmp, f"cut{int(frac * 100)}.fixed.step")
        rep = SV.salvage(tp, fixed)
        nd, ended = dangling(fixed)
        check(f"cut {frac:.0%}: no dangling refs · proper end", nd == 0 and ended, f"dangling={nd}")
        check(f"cut {frac:.0%}: ok+broken = total", rep["solids_ok"] + rep["solids_broken"] == rep["solids_total"],
              f"ok={rep['solids_ok']} broken={rep['solids_broken']} total={rep['solids_total']} orphans={len(rep['orphans'])}")
        C._MEM.clear()
        try:
            parts = C.read_step_asm(tp)
            n_sol = sum(len(s.Solids()) for _, s, _ in parts)
            w = C.warnings_for(tp)
            check(f"cut {frac:.0%}: solids read = solids_ok", n_sol == rep["solids_ok"], f"read={n_sol}")
            check(f"cut {frac:.0%}: warning 「일부만 읽음 · 깨진 고체 n개」",
                  w and w[0].startswith(f"일부만 읽음 · 깨진 고체 {rep['solids_broken']}개"), (w or [""])[0].splitlines()[0])
            seen_partial |= 0 < rep["solids_ok"] < 6
        except RuntimeError as e:
            check(f"cut {frac:.0%}: nothing readable → clear error", rep["solids_ok"] == 0 and "다시 받아" in str(e),
                  str(e).splitlines()[0])
    check("some cut gave partial read (1..5 solids)", seen_partial)

    # ── 4b. 조립 자리(표현)까지 잘려 어느 표현에도 안 걸린 고체 → 원점에 넣고 경고
    lines = full_txt.splitlines(True)
    k = next(i for i, l in enumerate(lines) if "ADVANCED_BREP_SHAPE_REPRESENTATION" in l)
    orphan_src = "".join(lines[:k] + lines[k + 1:])
    orphan_src = orphan_src[:orphan_src.rfind("ENDSEC;")]
    tp = os.path.join(tmp, "orphan.step")
    open(tp, "w", encoding="latin-1", newline="").write(orphan_src[:-5])
    rep = SV.salvage(tp)
    C._MEM.clear()
    parts = C.read_step_asm(tp)
    n_sol = sum(len(s.Solids()) for _, s, _ in parts)
    names = [n for n, _, _ in parts if n.startswith("잘린파일_고체_")]
    w = C.warnings_for(tp)
    check("orphan solid: found and read at origin", len(rep["orphans"]) >= 1 and len(names) == len(rep["orphans"])
          and n_sol == rep["solids_ok"], f"orphans={len(rep['orphans'])} read={n_sol} ok={rep['solids_ok']}")
    check("orphan solid: warning says placed at origin", w and "원점" in w[0])

    # ── 5. 다 잘려 고체가 없으면 알아듣게 실패
    tp = truncate(full, os.path.join(tmp, "cut05.step"), 0.05)
    try:
        C._MEM.clear(); C.read_step_asm(tp); ok = False; msg = ""
    except RuntimeError as e:
        ok = "고체가 하나도 없습니다" in str(e); msg = str(e).splitlines()[0]
    check("cut 5%: no solids → clear error", ok, msg)

    # ── 6. 부품 하나짜리 STEP 이 잘려도 hutia_model.read_step 으로 열린다
    one = os.path.join(tmp, "one.step")
    cq.exporters.export(cq.Workplane().box(10, 20, 30).union(cq.Workplane().cylinder(40, 3)), one)
    C.install()
    try:
        sh = M.read_step(one)
        check("install: model.read_step normal file", abs(vol(sh) - vol(cq.importers.importStep(one).val())) < 1e-6)
        # 고체를 두 개 넣은 부품 파일을 잘라 하나만 남게
        two = os.path.join(tmp, "two.step")
        cq.exporters.export(cq.Workplane().box(10, 10, 10).add(cq.Workplane().sphere(5).translate((30, 0, 0))), two)
        ok_any = False
        for frac in (0.95, 0.9, 0.85, 0.8, 0.75, 0.7, 0.6):
            tp = truncate(two, os.path.join(tmp, f"two{int(frac * 100)}.step"), frac)
            try:
                s = M.read_step(tp)
                ok_any = ok_any or (s is not None and C.warnings_for(tp))
            except Exception:
                pass
        check("install: model.read_step truncated part opens with warning", ok_any)

        # ── 7. import_step_asm: 두 번째에는 부품 STEP 을 다시 쓰지 않고, 부품 .bbrep 가 미리 깔린다
        out = os.path.join(tmp, "parts")
        doc = A.import_step_asm(full, out)
        files = sorted(f for f in os.listdir(out) if f.endswith(".step"))
        mt = {f: os.stat(os.path.join(out, f)).st_mtime_ns for f in files}
        check("import_step_asm: 6 parts", len(doc["parts"]) == 6 and len(files) == 6, f"{len(files)}")
        pre = all(os.path.exists(C._part_bbrep_path(os.path.join(out, f))) for f in files)
        check("import_step_asm: part .bbrep pre-seeded", pre)
        C._MEM.clear()
        doc2 = A.import_step_asm(full, out)
        check("import_step_asm again: part STEP not rewritten",
              all(os.stat(os.path.join(out, f)).st_mtime_ns == mt[f] for f in files) and len(doc2["parts"]) == 6)
        M._STEP_MEM.clear()
        v_ok = all(abs(vol(M.read_step(os.path.join(out, f))) - vol(s)) < 1e-6 * max(1, vol(s))
                   for f, (_, s, _) in zip(sorted(files), sorted(C.read_step_asm(full), key=lambda x: x[0])))
        check("part read via seeded cache = same volume", v_ok)
    finally:
        C.uninstall()
    check("uninstall restores originals", A.read_step_asm is not C.read_step_asm and M.read_step is not C.read_step)

    # ── 7b. 고체 없는 부품: 빈 것은 빼고, 곡면만 있는 것은 표시
    box = cq.Workplane().box(5, 5, 5).val()
    sheet = cq.Workplane().rect(10, 10).extrude(1).faces(">Z").val()   # 면 하나(껍데기)
    wire = cq.Edge.makeLine(cq.Vector(0, 0, 0), cq.Vector(5, 0, 0))
    empty = cq.Compound.makeCompound([])
    check("shape_kind: solid · surface · wire · empty",
          [C.shape_kind(x) for x in (box, sheet, wire, empty)] == ["solid", "surface", "wire", "empty"],
          str([C.shape_kind(x) for x in (box, sheet, wire, empty)]))
    fake = os.path.join(tmp, "kinds.step"); open(fake, "w").write("x")
    pl0 = {"x": 0.0, "y": 0.0, "z": 0.0}
    real_read = C.read_step_asm
    C.read_step_asm = lambda pth: [("BOX", box, dict(pl0)), ("SHEET", sheet, dict(pl0)), ("블록 29 01", empty, dict(pl0)), ("COMPOUND", empty, dict(pl0))]
    try:
        dk = C.import_step_asm(fake, os.path.join(tmp, "kinds_out"))
    finally:
        C.read_step_asm = real_read
    names = [q["name"] for q in dk["parts"]]
    check("import: empty parts dropped", names == ["BOX", "SHEET"], str(names))
    check("import: surface-only part marked", dk["parts"][1].get("shape_note") == "곡면만(고체 없음)" and "shape_note" not in dk["parts"][0])
    check("import: warning lists dropped parts", any("2개" in w and "블록 29 01" in w for w in C.warnings_for(fake)), str(C.warnings_for(fake)))

    # ── 8. 큰 실제 STEP(주면)
    for big in sys.argv[1:]:
        C._MEM.clear()
        pr = C.profile(big)
        print(f"   {os.path.basename(big)}: {pr}")
        check(f"big {os.path.basename(big)}: second open much faster",
              pr["second_open_s"] < pr["first_open_s"] / 5, f"{pr['first_open_s']}s → {pr['second_open_s']}s")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

n = sum(results)
print(f"\n{n}/{len(results)} passed")
sys.exit(0 if n == len(results) else 1)
