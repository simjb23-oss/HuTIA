# 휴티아 모델 — 파라메트릭 기록(스펙 트리) · 다시 만들기 · 조립 · 도면
# 문서 = 부품 여러 개, 부품 = 작업(feature) 순서 기록. 앞 작업의 치수를 바꾸면 뒤 작업이 전부 다시 만들어진다.
# 저장 파일(.hutia)은 이 기록(JSON)이고, STEP · IGES · STL 은 내보내기다.
import copy, json, math
import cadquery as cq
import hutia_engine as E

FORMAT = "hutia/1"

# 작업 종류: 이름 · 기본 치수 · 새 입체를 만드는지(op 를 고르는지)
FEATURES = {
    "pad":      ("돌출",       {"profile": "rect", "w": 50.0, "h": 30.0, "d": 40.0, "pts": [], "x": 0.0, "y": 0.0, "z": 0.0, "depth": 20.0, "draft": 0.0}, True),
    "revolve":  ("회전",       {"pts": [[0, 0], [20, 0], [20, 40], [0, 40]], "angle": 360.0, "z": 0.0}, True),
    "screw":    ("스크류 나선", {"outer_r": 15.0, "core_r": 9.0, "pitch": 12.0, "height": 60.0, "z": 0.0}, True),
    "hole":     ("구멍",       {"d": 5.0, "x": 0.0, "y": 0.0}, False),
    "pattern":  ("구멍 패턴",   {"d": 4.0, "cx": 0.0, "cy": 0.0, "r": 20.0, "n": 6.0, "start": 0.0}, False),
    "fillet":   ("필렛",       {"r": 1.0, "sel": "all"}, False),
    "shell":    ("속 비우기",   {"t": 2.0, "open": ">Z"}, False),
    "boss":     ("보스",       {"x": 0.0, "y": 0.0, "dia": 10.0, "h": 8.0, "hole": 3.0}, False),
    "rib":      ("리브",       {"x0": 0.0, "y0": 0.0, "x1": 30.0, "y1": 0.0, "t": 2.0, "h": 10.0}, False),
}
OPS = ["union", "cut", "intersect"]
OP_NAMES = {"union": "합치기", "cut": "빼기", "intersect": "교집합"}


def new_doc():
    return {"format": FORMAT, "units": "mm", "parts": [new_part("부품.1")]}


def new_part(name):
    return {"name": name, "features": [], "placement": {"x": 0.0, "y": 0.0, "z": 0.0, "rz": 0.0},
            "material": "스테인리스", "color": None, "hidden": False}


def new_feature(part, ftype, **over):
    label, defaults, _ = FEATURES[ftype]
    n = sum(1 for f in part["features"] if f["type"] == ftype) + 1
    used = {f["id"] for f in part["features"]}
    i = 1
    while f"f{i}" in used:
        i += 1
    p = copy.deepcopy(defaults); p.update(over)
    f = {"id": f"f{i}", "type": ftype, "name": f"{label}.{n}", "params": p, "op": "union", "suppressed": False}
    part["features"].append(f)
    return f


def _profile(p):
    wp = cq.Workplane("XY").workplane(offset=p.get("z", 0.0)).center(p.get("x", 0.0), p.get("y", 0.0))
    if p["profile"] == "circle":
        return wp.circle(p["d"] / 2)
    if p["profile"] == "poly" and len(p["pts"]) >= 3:
        return wp.polyline([tuple(q) for q in p["pts"]]).close()
    return wp.rect(p["w"], p["h"])


def _tool(f):
    """새 입체를 만드는 작업이면 그 도구 입체를 돌려준다."""
    t, p = f["type"], f["params"]
    if t == "pad":
        return _profile(p).extrude(p["depth"], taper=p["draft"]) if p["draft"] else _profile(p).extrude(p["depth"])
    if t == "revolve":
        wp = cq.Workplane("XZ").polyline([tuple(q) for q in p["pts"]]).close()
        return wp.revolve(p["angle"], (0, 0, 0), (0, 1, 0)).translate((0, 0, p.get("z", 0.0)))
    if t == "screw":
        return E.screw(p["outer_r"], p["core_r"], p["pitch"], p["height"]).translate((0, 0, p.get("z", 0.0)))
    return None


def _apply(solid, f):
    t, p = f["type"], f["params"]
    if t in ("pad", "revolve", "screw"):
        tool = _tool(f)
        if solid is None:
            return tool, tool
        op = f.get("op", "union")
        return getattr(solid, op)(tool), tool
    if solid is None:
        raise RuntimeError("앞에 입체가 없습니다(돌출·회전을 먼저)")
    if t == "hole":
        return E.hole_pattern(solid, p["d"], [(p["x"], p["y"])]), None
    if t == "pattern":
        return E.hole_pattern(solid, p["d"], E.circular_points(p["cx"], p["cy"], p["r"], int(p["n"]), p["start"])), None
    if t == "fillet":
        sel = solid.edges() if p.get("sel", "all") == "all" else solid.edges(p["sel"])
        return sel.fillet(p["r"]), None
    if t == "shell":
        return E.shell_out(solid, p["t"], p.get("open", ">Z")), None
    if t == "boss":
        return E.add_boss(solid, p["x"], p["y"], p["dia"], p["h"], p["hole"]), None
    if t == "rib":
        return E.add_rib(solid, p["x0"], p["y0"], p["x1"], p["y1"], p["t"], p["h"]), None
    raise RuntimeError(f"모르는 작업: {t}")


def rebuild(part, upto=None):
    """처음부터 순서대로 다시 만든다. 돌려주는 것: (입체, {작업 id: 오류 글}, {작업 id: 도구 입체})."""
    solid, errors, tools = None, {}, {}
    for f in part["features"]:
        if f.get("suppressed"):
            continue
        try:
            new, tool = _apply(solid, f)
            if new is None or not new.vals():
                raise RuntimeError("결과 입체가 비었습니다")
            solid = new
            if tool is not None:
                tools[f["id"]] = tool
        except Exception as e:  # 카티아처럼 그 작업만 빨갛게 표시하고 나머지는 이어 간다
            errors[f["id"]] = str(e) or type(e).__name__
        if upto and f["id"] == upto:
            break
    return solid, errors, tools


def placed(part, solid):
    pl = part["placement"]
    if solid is None:
        return None
    s = solid
    if pl.get("rz"):
        s = s.rotate((0, 0, 0), (0, 0, 1), pl["rz"])
    return s.translate((pl["x"], pl["y"], pl["z"]))


# ───────── 조립 구속(맞붙이기 · 같은 축 · 거리) ─────────
def constrain_coaxial(doc, base_i, move_i, solids):
    a, b = solids[base_i].val().BoundingBox(), solids[move_i].val().BoundingBox()
    pl = doc["parts"][move_i]["placement"]
    pl["x"] += a.center.x - b.center.x
    pl["y"] += a.center.y - b.center.y


def constrain_stack(doc, base_i, move_i, solids, gap=0.0):
    """맞붙이기: 움직일 부품의 바닥을 기준 부품 윗면(+거리)에 붙인다."""
    a, b = solids[base_i].val().BoundingBox(), solids[move_i].val().BoundingBox()
    doc["parts"][move_i]["placement"]["z"] += (a.zmax + gap) - b.zmin


def interference_report(solids):
    out = []
    for i in range(len(solids)):
        for j in range(i + 1, len(solids)):
            if solids[i] is not None and solids[j] is not None:
                v = E.interference(solids[i], solids[j])
                out.append((i, j, v))
    return out


# ───────── 저장 · 내보내기 ─────────
def save(doc, path):
    with open(path, "w", encoding="utf-8") as fp:
        json.dump(doc, fp, ensure_ascii=False, indent=1)


def load(path):
    with open(path, encoding="utf-8") as fp:
        doc = json.load(fp)
    if doc.get("format") != FORMAT:
        raise RuntimeError("휴티아 파일(.hutia)이 아닙니다")
    return doc


def export(solid, path):
    low = path.lower()
    if low.endswith((".igs", ".iges")):
        from OCP.IGESControl import IGESControl_Writer
        w = IGESControl_Writer("MM", 1); w.AddShape(solid.val().wrapped); w.ComputeModel(); w.Write(path)
    else:
        cq.exporters.export(solid, path)  # .step/.stp/.stl


# ───────── 도면(3면도 + 치수) → PDF · DXF ─────────
def _project(shape, direction, xdir):
    """숨은선 제거 투영(HLR). 보이는 모서리를 2D 선 목록으로 돌려준다."""
    from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape
    from OCP.HLRAlgo import HLRAlgo_Projector
    from OCP.gp import gp_Ax2, gp_Pnt, gp_Dir
    algo = HLRBRep_Algo(); algo.Add(shape)
    algo.Projector(HLRAlgo_Projector(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(*direction), gp_Dir(*xdir))))
    algo.Update(); algo.Hide()
    h = HLRBRep_HLRToShape(algo)
    lines = []
    for comp in (h.VCompound(), h.OutLineVCompound(), h.Rg1LineVCompound()):
        if comp is None or comp.IsNull():
            continue
        for e in cq.Shape.cast(comp).Edges():
            n = 2 if e.geomType() == "LINE" else 24
            pts = [e.positionAt(i / n) for i in range(n + 1)]
            lines.append([(p.x, p.y) for p in pts])
    return lines


def drawing_views(solid):
    s = solid.val().wrapped
    views = {
        "정면도": _project(s, (0, -1, 0), (1, 0, 0)),
        "평면도": _project(s, (0, 0, 1), (1, 0, 0)),
        "우측면도": _project(s, (1, 0, 0), (0, 1, 0)),
    }
    return views


def _bounds(lines):
    xs = [x for l in lines for x, _ in l]; ys = [y for l in lines for _, y in l]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else (0, 0, 1, 1)


def _layout(views):
    """3각법(KS) 배치: 정면도 왼쪽 아래, 평면도 위, 우측면도 오른쪽."""
    b = {k: _bounds(v) for k, v in views.items()}
    fw = b["정면도"][2] - b["정면도"][0]; fh = b["정면도"][3] - b["정면도"][1]
    gap = max(fw, fh) * 0.35 + 10
    off = {"정면도": (-b["정면도"][0], -b["정면도"][1]),
           "평면도": (-b["평면도"][0], fh + gap - b["평면도"][1]),
           "우측면도": (fw + gap - b["우측면도"][0], -b["우측면도"][1])}
    return b, off


def _n(v):
    return f"{v:.1f}".rstrip("0").rstrip(".")


def export_drawing(solid, path, title="휴티아 도면", part_name="부품"):
    views = drawing_views(solid)
    b, off = _layout(views)
    bb = solid.val().BoundingBox()
    dims = {"정면도": (bb.xlen, bb.zlen), "평면도": (bb.xlen, bb.ylen), "우측면도": (bb.ylen, bb.zlen)}
    if path.lower().endswith(".dxf"):
        import ezdxf
        doc = ezdxf.new("R2010", setup=True); msp = doc.modelspace()
        doc.layers.add("OUTLINE", color=7); doc.layers.add("DIM", color=3)
        for k, lines in views.items():
            ox, oy = off[k]
            for l in lines:
                msp.add_lwpolyline([(x + ox, y + oy) for x, y in l], dxfattribs={"layer": "OUTLINE"})
            x0, y0, x1, y1 = b[k]
            dw = msp.add_linear_dim(base=(x0 + ox, y0 + oy - 8), p1=(x0 + ox, y0 + oy), p2=(x1 + ox, y0 + oy),
                                    dxfattribs={"layer": "DIM"}); dw.render()
            dh = msp.add_linear_dim(base=(x1 + ox + 8, y0 + oy), p1=(x1 + ox, y0 + oy), p2=(x1 + ox, y1 + oy), angle=90,
                                    dxfattribs={"layer": "DIM"}); dh.render()
            msp.add_text(k, height=3, dxfattribs={"layer": "DIM"}).set_placement((x0 + ox, y1 + oy + 4))
        doc.saveas(path)
        return path
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    for fn in ("Malgun Gothic", "NanumGothic"):
        if any(fn == f.name for f in font_manager.fontManager.ttflist):
            plt.rcParams["font.family"] = fn; break
    fig = plt.figure(figsize=(11.69, 8.27))  # A4 가로
    ax = fig.add_axes([0.04, 0.12, 0.92, 0.82]); ax.set_aspect("equal"); ax.axis("off")
    for k, lines in views.items():
        ox, oy = off[k]
        for l in lines:
            ax.plot([x + ox for x, _ in l], [y + oy for _, y in l], color="black", lw=0.7)
        x0, y0, x1, y1 = b[k]; w, h = dims[k]
        ax.annotate("", (x0 + ox, y0 + oy - 6), (x1 + ox, y0 + oy - 6), arrowprops=dict(arrowstyle="<->", lw=0.5, color="#0a7a3d"))
        ax.text((x0 + x1) / 2 + ox, y0 + oy - 9, _n(w), ha="center", va="top", fontsize=7, color="#0a7a3d")
        ax.annotate("", (x1 + ox + 6, y0 + oy), (x1 + ox + 6, y1 + oy), arrowprops=dict(arrowstyle="<->", lw=0.5, color="#0a7a3d"))
        ax.text(x1 + ox + 8, (y0 + y1) / 2 + oy, _n(h), va="center", rotation=90, fontsize=7, color="#0a7a3d")
        ax.text(x0 + ox, y1 + oy + 4, k, fontsize=8)
    tb = fig.add_axes([0.6, 0.02, 0.38, 0.08]); tb.axis("off")
    tb.add_patch(plt.Rectangle((0, 0), 1, 1, fill=False, lw=1))
    tb.text(0.02, 0.62, f"{title}  ·  {part_name}", fontsize=9)
    tb.text(0.02, 0.2, f"단위 mm  ·  3각법  ·  외형 {bb.xlen:.1f} x {bb.ylen:.1f} x {bb.zlen:.1f}  ·  HUROM", fontsize=7)
    fig.savefig(path); plt.close(fig)
    return path


# ───────── 원액기 예제 부품(시험 · 시연용) ─────────
def demo_screw():
    part = new_part("스크류")
    new_feature(part, "revolve", pts=[[0, 0], [22, 0], [22, 6], [12, 10], [10, 70], [0, 70]], angle=360.0)
    new_feature(part, "screw", outer_r=20.0, core_r=11.0, pitch=14.0, height=56.0, z=10.0)
    f = new_feature(part, "pad", profile="rect", w=8.0, h=8.0, depth=15.0, z=60.0); f["op"] = "cut"; f["name"] = "축 사각 홈"
    return part


def demo_drum():
    part = new_part("드럼")
    new_feature(part, "pad", profile="circle", d=110.0, depth=90.0, draft=1.0)
    new_feature(part, "shell", t=2.5, open=">Z")
    new_feature(part, "pattern", d=8.0, cx=0.0, cy=0.0, r=30.0, n=6.0, start=0.0)
    new_feature(part, "hole", d=12.0, x=0.0, y=0.0)
    return part
