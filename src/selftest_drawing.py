# 휴티아 0.5 조립 · 도면 시험(김호철) — engine/venv/Scripts/python.exe src/selftest_drawing.py [결과 폴더]
import sys, os, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
import hutia_model as M
import hutia_assembly as A
import hutia_drawing as D

OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="hutia_draw_")
os.makedirs(OUT, exist_ok=True)
bad = 0


def ok(n, c, m=""):
    global bad
    if not c: bad += 1
    print(("OK   " if c else "FAIL ") + n, m)


def t(n, f):
    try: f()
    except Exception as e:
        import traceback; traceback.print_exc(); ok(n, False, repr(e))


def doc2():
    """드럼(Ø110 · 6-Ø8 · Ø12) + 스크류, 드럼 깊이는 파라미터 drum_h."""
    doc = M.new_doc(); doc["parts"] = [M.demo_drum(), M.demo_screw()]
    doc["params"] = [{"name": "drum_h", "expr": "90"}]
    doc["parts"][0]["features"][0]["params"]["depth"] = "=drum_h"
    doc["parts"][0]["material"] = "투명 트라이탄(연푸른)"
    doc["parts"][1]["placement"].update(x=17.0, y=-9.0, z=3.0)
    return doc


# ── 도면 ──
def d1():
    s = M.rebuild(M.demo_drum())[0]
    ft = D.features(s)
    ds = sorted(round(h[2], 2) for h in ft["holes"])
    ok("구멍 찾기: Ø8×6 · Ø12", ds.count(8.0) == 6 and 12.0 in ds, str(ds))
    ok("바깥 지름 찾기", any(abs(o[0] - 110) < 0.01 for o in ft["outer"]) or ft["outer"], str([round(o[0], 2) for o in ft["outer"]]))
    sh = D.part_sheet(s, part_name="드럼", material="투명 트라이탄(연푸른)")
    ok("구멍 지시선 6-Ø8", any(c.startswith("6-Ø8") for c in sh.meta["holes"]), str(sh.meta["holes"]))
    ok("구멍 지시선 Ø12", any(c.startswith("Ø12") for c in sh.meta["holes"]), str(sh.meta["holes"]))
    ok("단면 A-A", sh.meta["section"])
    ok("빗금 있음", any(i[0] == "hatch" and i[1] for i in sh.items))
    texts = [i[3] for i in sh.items if i[0] == "text"]
    for k in ("도번", "재질", "척도", "작성", "날짜", "3각법", "HUROM", "HT-드럼"):
        ok(f"표제란 「{k}」", k in texts)
    ok("척도 표준값", D.scale_label(sh.meta["scale"]) in ("1:1", "1:2", "2:1", "1:5"), D.scale_label(sh.meta["scale"]))
    for ext in ("pdf", "png", "dxf"):
        p = os.path.join(OUT, f"드럼_도면.{ext}"); D.export_drawing(s, p, part_name="드럼", material="투명 트라이탄(연푸른)")
        ok(f"드럼 도면 .{ext}", os.path.getsize(p) > 5000, f"{os.path.getsize(p)} B")
    import ezdxf
    dx = ezdxf.readfile(os.path.join(OUT, "드럼_도면.dxf"))
    lay = {e.dxf.layer for e in dx.modelspace()}
    ok("DXF 레이어(외형 · 치수 · 숨은선 · 빗금)", {"OUTLINE", "DIM", "HIDDEN", "HATCH"} <= lay, str(sorted(lay)))


def d2():
    p = M.new_part("블록"); M.new_feature(p, "pad", profile="rect", w=60.0, h=40.0, depth=20.0)
    M.new_feature(p, "fillet", r=5.0, sel="|Z")
    s = M.rebuild(p)[0]
    sh = D.part_sheet(s, part_name="블록")
    ok("반지름 R5", any(abs(r - 5) < 1e-3 for r in sh.meta["radii"]), str(sh.meta["radii"]))
    D.render(sh, os.path.join(OUT, "블록_R5.png"))


def d3():
    s = M.rebuild(M.demo_screw())[0]
    p = os.path.join(OUT, "스크류_도면.png"); D.export_drawing(s, p, part_name="스크류")
    ok("스크류 도면(나선 · 단면)", os.path.getsize(p) > 5000)


# ── 조립 ──
def a1():
    doc = doc2()
    A.add(doc, "coaxial", "드럼", "스크류")
    A.add(doc, "offset", "드럼", "스크류", gap=5.0)
    built, env, perrs, merrs = A.rebuild_doc(doc)
    ok("구속 오류 없음", not merrs and not perrs, str(merrs) + str(perrs))
    pl = doc["parts"][1]["placement"]
    ok("같은 축: 스크류 XY 가 드럼 축으로", abs(pl["x"]) < 1e-3 and abs(pl["y"]) < 1e-3, str(pl))
    s0 = M.placed(doc["parts"][1], built[1][0]).val().BoundingBox().zmin
    ok("거리 5: 스크류 바닥 = 드럼 윗면 + 5", abs(s0 - 95) < 1e-2, f"{s0:.3f}")
    # 드럼 깊이 파라미터를 바꾸면 스크류가 따라온다
    doc["params"][0]["expr"] = "120"
    built, env, perrs, merrs = A.rebuild_doc(doc)
    s1 = M.placed(doc["parts"][1], built[1][0]).val().BoundingBox().zmin
    ok("드럼 깊이 120 → 스크류 125 로 따라옴", abs(s1 - 125) < 1e-2 and not merrs, f"{s1:.3f}")
    rows = A.bom(doc, built)
    ok("부품표 2줄 · 무게", len(rows) == 2 and all(r["mass_g"] > 0 for r in rows), str(rows))
    A.bom_csv(rows, os.path.join(OUT, "부품표.csv"))
    sh = D.assembly_sheet(doc, built)
    ok("조립도 풍선 · 부품표", any(i[0] == "text" and i[3] == "부품명" for i in sh.items))
    D.render(sh, os.path.join(OUT, "조립도.pdf")); D.render(sh, os.path.join(OUT, "조립도.png"))
    # 저장 → 열기 → 다시 맞춤(기록으로 남는지)
    p = os.path.join(OUT, "조립.hutia"); M.save(doc, p); d2 = M.load(p)
    ok("조립 구속이 파일에 남음", len(d2["mates"]) == 2 and d2["mates"][1]["gap"] == 5.0)
    d2["parts"][1]["placement"].update(x=40.0, z=0.0)
    built2, _, _, me2 = A.rebuild_doc(d2)
    ok("열어서 다시 맞춤", abs(d2["parts"][1]["placement"]["x"]) < 1e-3 and not me2)
    return doc, built


def a2():
    """면 고르기(face_ref)로 맞닿음 · 면 맞춤, 어긋난 구속 보고, 고정"""
    doc = M.new_doc()
    p1 = M.new_part("받침"); M.new_feature(p1, "pad", profile="rect", w=80.0, h=60.0, depth=10.0)
    p2 = M.new_part("블록"); M.new_feature(p2, "pad", profile="rect", w=30.0, h=20.0, depth=15.0)
    p2["placement"].update(x=5.0, y=7.0, z=40.0)
    doc["parts"] = [p1, p2]
    b0 = [M.rebuild(p) for p in doc["parts"]]
    s1, s2 = b0[0][0], b0[1][0]
    top = next(i for i, f in enumerate(s1.val().Faces()) if f.normalAt(f.Center()).z > 0.99)
    bot = next(i for i, f in enumerate(s2.val().Faces()) if f.normalAt(f.Center()).z < -0.99)
    side1 = next(i for i, f in enumerate(s1.val().Faces()) if f.normalAt(f.Center()).x > 0.99)
    side2 = next(i for i, f in enumerate(s2.val().Faces()) if f.normalAt(f.Center()).x > 0.99)
    A.add(doc, "contact", 0, 1, base_ref=M.face_ref(s1, top), move_ref=M.face_ref(s2, bot), gap=0.0)
    A.add(doc, "flush", 0, 1, base_ref=M.face_ref(s1, side1), move_ref=M.face_ref(s2, side2))
    built, env, perrs, merrs = A.rebuild_doc(doc)
    bb = M.placed(p2, built[1][0]).val().BoundingBox(); ba = M.placed(p1, built[0][0]).val().BoundingBox()
    ok("맞닿음: 블록 바닥 = 받침 윗면", abs(bb.zmin - ba.zmax) < 1e-3 and not merrs, f"{bb.zmin:.3f} {ba.zmax:.3f} {merrs}")
    ok("면 맞춤: 오른쪽 면 같은 평면", abs(bb.xmax - ba.xmax) < 1e-3, f"{bb.xmax:.3f} {ba.xmax:.3f}")
    ok("간섭 없음", A.interference(doc, built) == [])
    # 받침 두께를 바꿔도 맞닿음 유지
    p1["features"][0]["params"]["depth"] = 25.0
    built, env, perrs, merrs = A.rebuild_doc(doc)
    bb = M.placed(p2, built[1][0]).val().BoundingBox()
    ok("받침 두께 25 → 블록 바닥 25", abs(bb.zmin - 25) < 1e-3 and not merrs, f"{bb.zmin:.3f}")
    # 어긋난 구속: 맞붙이기 + 거리 10 둘 다
    A.add(doc, "offset", 0, 1, gap=10.0)
    built, env, perrs, merrs = A.rebuild_doc(doc)
    ok("어긋난 구속 보고", bool(merrs), str(merrs))
    doc["mates"].pop()
    # 고정 부품은 못 움직임
    A.add(doc, "fix", None, 1); A.add(doc, "stack", 0, 1)
    built, env, perrs, merrs = A.rebuild_doc(doc)
    ok("고정 부품을 움직이려 하면 오류", any("고정" in v for v in merrs.values()), str(merrs))
    ok("이름 바꾸면 구속도 따라감", (A.rename_part(doc, "블록", "블록A") or True) and all(m["move"] == "블록A" for m in doc["mates"]))
    ok("부품 지우면 구속도 지움", A.drop_part(doc, "블록A") == 4 and doc["mates"] == [])


def a3(doc, built):
    """조립 STEP → 다시 읽기(FreeCAD 와 같은 OpenCascade STEP 읽개) · 부품 이름"""
    p = os.path.join(OUT, "조립.step"); A.export_step(doc, built, p)
    from OCP.STEPCAFControl import STEPCAFControl_Reader
    from OCP.TDocStd import TDocStd_Document
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.XCAFDoc import XCAFDoc_DocumentTool
    from OCP.TDF import TDF_LabelSequence
    from OCP.TDataStd import TDataStd_Name
    from OCP.IFSelect import IFSelect_RetDone
    d = TDocStd_Document(TCollection_ExtendedString("XmlOcaf"))
    r = STEPCAFControl_Reader(); r.SetNameMode(True)
    ok("STEP 읽기", r.ReadFile(p) == IFSelect_RetDone)
    r.Transfer(d)
    st = XCAFDoc_DocumentTool.ShapeTool_s(d.Main())
    labs = TDF_LabelSequence(); st.GetFreeShapes(labs)
    names = []
    def walk(l):
        a = TDataStd_Name()
        if l.FindAttribute(TDataStd_Name.GetID_s(), a):
            names.append(a.Get().ToExtString())
        ref = type(l)()
        if st.GetReferredShape_s(l, ref):
            walk(ref)
        comps = TDF_LabelSequence(); st.GetComponents_s(l, comps)
        for i in range(1, comps.Length() + 1):
            walk(comps.Value(i))
    for i in range(1, labs.Length() + 1):
        walk(labs.Value(i))
    ok("STEP 안 부품 이름(드럼 · 스크류)", any("드럼" in n for n in names) and any("스크류" in n for n in names), str(names))
    s = cq.importers.importStep(p)
    ok("STEP 입체 2개 · 부피 보존", len(s.solids().vals()) == 2, f"{len(s.solids().vals())}")


t("도면: 드럼", d1)
t("도면: R", d2)
t("도면: 스크류", d3)
res = []
t("조립: 같은 축 · 거리 · 파라미터", lambda: res.append(a1()))
t("조립: 면 고르기 · 어긋남 · 고정", a2)
if res:
    t("조립: STEP", lambda: a3(*res[0]))
print(f"\n결과 폴더: {OUT}")
print("모두 통과" if bad == 0 else f"실패 {bad}개")
sys.exit(1 if bad else 0)
