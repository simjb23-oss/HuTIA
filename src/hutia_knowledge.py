# 휴티아 지식설계(곽두팔 2026-12-10) — 카티아 Knowledgeware 처럼: 설계표 · 규칙 검사 · 측정 값.
#   hutia_model 의 파라미터 표(doc["params"])를 그대로 쓰고, 문서에 두 칸을 더한다(없어도 된다).
#     doc["checks"]   = [{"name": "벽두께", "expr": "t >= 1.5", "msg": "벽이 너무 얇음", "level": "error"|"warn"}]
#     doc["measures"] = [{"name": "V1", "part": 0, "what": "volume"|"area"|"mass"|"dx"|"dy"|"dz"|"cx"|"cy"|"cz"}]
#   측정 값은 이름으로 규칙 검사에 쓸 수 있다(예: 「mass < 250」).
#   설계표: CSV · XLSX 첫 줄 = 파라미터 이름(맨 앞 칸 「이름」 · 「config」 는 줄 이름), 한 줄 = 한 가지 치수 조합.
import ast, copy, csv, math, os
import hutia_model as M

WHAT = {"volume": "부피 mm³", "area": "겉넓이 mm²", "mass": "무게 g", "dx": "X 길이", "dy": "Y 길이", "dz": "Z 길이",
        "cx": "무게중심 X", "cy": "무게중심 Y", "cz": "무게중심 Z"}
_NAME_COLS = ("이름", "name", "config", "구성", "#")


# ───────── 측정 ─────────
def measure(solid, material=None):
    """입체 하나의 부피 · 겉넓이 · 상자 · 무게중심 · 무게(재질 밀도를 알면). solid 는 cq.Workplane."""
    from OCP.GProp import GProp_GProps
    from OCP.BRepGProp import BRepGProp
    sh = solid.val().wrapped
    gv, ga = GProp_GProps(), GProp_GProps()
    BRepGProp.VolumeProperties_s(sh, gv); BRepGProp.SurfaceProperties_s(sh, ga)
    c = gv.CentreOfMass(); bb = solid.val().BoundingBox()
    out = {"volume": gv.Mass(), "area": ga.Mass(), "dx": bb.xlen, "dy": bb.ylen, "dz": bb.zlen,
           "cx": c.X(), "cy": c.Y(), "cz": c.Z(), "mass": None}
    if material:
        try:
            import hutia_plm as P
            d = P.density(material)
            if d:
                out["mass"] = out["volume"] / 1000.0 * d  # mm³ → cm³ × g/cm³
        except ImportError:
            pass
    return out


def measure_values(doc, built):
    """doc["measures"] 를 계산해 {이름: 값}, {이름: 오류}."""
    vals, errs, cache = {}, {}, {}
    for m in doc.get("measures", []):
        try:
            pi = int(m.get("part", 0)); solid = built[pi][0]
            if solid is None:
                raise ValueError("부품 모양이 없음")
            if pi not in cache:
                cache[pi] = measure(solid, doc["parts"][pi].get("material"))
            v = cache[pi][m["what"]]
            if v is None:
                raise ValueError("재질 밀도를 몰라 무게를 못 냄")
            vals[m["name"]] = v
        except Exception as e:
            errs[m["name"]] = str(e) or type(e).__name__
    return vals, errs


# ───────── 규칙 검사 ─────────
_CMP = {ast.Lt: lambda a, b: a < b, ast.LtE: lambda a, b: a <= b, ast.Gt: lambda a, b: a > b,
        ast.GtE: lambda a, b: a >= b, ast.Eq: lambda a, b: abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b)),
        ast.NotEq: lambda a, b: abs(a - b) > 1e-9 * max(1.0, abs(a), abs(b))}


def check_eval(expr, env):
    """「t >= 1.5 and D/t < 40」 같은 참/거짓 식. 계산은 M.safe_eval(eval 안 씀)."""
    tree = ast.parse(str(expr).strip().lstrip("="), mode="eval").body

    def num(n):
        return M.safe_eval(ast.unparse(n), env)

    def ev(n):
        if isinstance(n, ast.BoolOp):
            r = [ev(v) for v in n.values]
            return all(r) if isinstance(n.op, ast.And) else any(r)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not):
            return not ev(n.operand)
        if isinstance(n, ast.Compare):
            left = num(n.left)
            for op, rn in zip(n.ops, n.comparators):
                right = num(rn)
                if type(op) not in _CMP:
                    raise ValueError("쓸 수 없는 비교")
                if not _CMP[type(op)](left, right):
                    return False
                left = right
            return True
        raise ValueError("규칙은 비교식이어야 합니다(예: t >= 1.5)")
    return ev(tree)


def run_checks(doc, env):
    """[(규칙, 결과)] — 결과는 "ok" · "fail" · "오류: …"."""
    out = []
    for c in doc.get("checks", []):
        try:
            out.append((c, "ok" if check_eval(c["expr"], env) else "fail"))
        except Exception as e:
            out.append((c, f"오류: {e}"))
    return out


def evaluate(doc, built, env):
    """측정 값을 env 에 더해 규칙을 돌린다. 돌려주는 것: (규칙 결과, 측정 값, 측정 오류)."""
    mv, me = measure_values(doc, built)
    full = dict(env); full.update(mv)
    return run_checks(doc, full), mv, me


# ───────── 설계표 ─────────
def load_table(path):
    """CSV · XLSX → (줄 이름 목록, 파라미터 이름 목록, [{이름: 값}])."""
    low = path.lower()
    if low.endswith((".xlsx", ".xlsm")):
        try:
            import openpyxl
        except ImportError:
            raise ValueError("XLSX 를 읽을 openpyxl 이 없습니다 — 표를 CSV(UTF-8)로 저장해 넣어 주세요")
        ws = openpyxl.load_workbook(path, read_only=True, data_only=True).active
        rows = [[("" if v is None else v) for v in r] for r in ws.iter_rows(values_only=True)]
    else:
        with open(path, newline="", encoding="utf-8-sig") as f:
            rows = list(csv.reader(f))
    rows = [r for r in rows if any(str(v).strip() for v in r)]
    if not rows:
        raise ValueError("빈 표")
    head = [str(h).strip() for h in rows[0]]
    has_name = head[0].lower() in _NAME_COLS
    cols = head[1:] if has_name else head
    names, data = [], []
    for i, r in enumerate(rows[1:], 1):
        r = list(r) + [""] * (len(head) - len(r))
        names.append(str(r[0]).strip() if has_name and str(r[0]).strip() else f"구성{i}")
        vals = r[1:] if has_name else r
        data.append({c: v for c, v in zip(cols, vals) if c and str(v).strip() != ""})
    return names, cols, data


def save_table(path, names, cols, data):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(["이름"] + list(cols))
        for n, d in zip(names, data):
            w.writerow([n] + [d.get(c, "") for c in cols])


def table_from_doc(doc):
    """지금 파라미터 표를 한 줄짜리 설계표로(새 표를 만들 때 바탕)."""
    cols = [r["name"] for r in doc.get("params", [])]
    return ["지금"], cols, [{r["name"]: r["expr"] for r in doc.get("params", [])}]


def apply_row(doc, row):
    """설계표 한 줄을 문서 파라미터에 넣는다(제자리). 돌려주는 것: 표에 있지만 문서에 없는 이름 목록."""
    idx = {r["name"]: r for r in doc.setdefault("params", [])}
    unknown = []
    for k, v in row.items():
        if k in idx:
            idx[k]["expr"] = str(v).strip()
        else:
            unknown.append(k)
    return unknown


def run_table(doc, names, data, out_dir=None, fmt="step", progress=None):
    """구성마다 사본 문서로 다시 만들고 측정 · 규칙 검사(원본은 그대로). out_dir 를 주면 부품마다 STEP 으로 내보낸다.
    돌려주는 것: [{"name", "unknown", "param_errs", "build_errs", "checks", "measures", "files"}]."""
    res = []
    for i, (nm, row) in enumerate(zip(names, data)):
        if progress:
            progress(i, len(names), nm)
        d = copy.deepcopy({k: v for k, v in doc.items() if not k.startswith("_")})
        if doc.get("_path"):
            d["_path"] = doc["_path"]
        r = {"name": nm, "unknown": apply_row(d, row), "files": []}
        built, env, perrs, _ = M.rebuild_doc(d)
        r["param_errs"] = perrs
        r["build_errs"] = {d["parts"][pi]["name"]: b[1] for pi, b in enumerate(built) if b[1] or b[0] is None}
        r["checks"], r["measures"], r["measure_errs"] = evaluate(d, built, env)
        r["parts"] = []
        for pi, b in enumerate(built):
            if b[0] is None:
                continue
            try:
                r["parts"].append((d["parts"][pi]["name"], measure(b[0], d["parts"][pi].get("material"))))
            except Exception:
                pass
            if out_dir:
                os.makedirs(out_dir, exist_ok=True)
                safe = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in f"{nm}_{d['parts'][pi]['name']}")
                fp = os.path.join(out_dir, f"{safe}.{fmt}")
                M.export(M.placed(d["parts"][pi], b[0]), fp); r["files"].append(fp)
        res.append(r)
    return res


def summary(r):
    """구성 하나의 한 줄 결과."""
    bad = [c["name"] for c, s in r["checks"] if s != "ok"]
    errs = len(r["param_errs"]) + len(r["build_errs"]) + len(r["unknown"])
    if errs:
        return f"✗ 오류 {errs}개"
    return "✓ 규칙 모두 통과" if not bad else "✗ 규칙 어긋남: " + ", ".join(bad)


def report_csv(path, results):
    """설계표 돌린 결과를 CSV 로(구성 · 부품 · 부피 · 무게 · 규칙)."""
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(["구성", "부품", "부피 mm³", "무게 g", "X", "Y", "Z", "결과"])
        for r in results:
            for pn, m in r["parts"] or [("", {})]:
                w.writerow([r["name"], pn, round(m.get("volume", 0), 2) if m else "",
                            round(m["mass"], 2) if m and m.get("mass") is not None else "",
                            *(round(m.get(k, 0), 2) if m else "" for k in ("dx", "dy", "dz")), summary(r)])
