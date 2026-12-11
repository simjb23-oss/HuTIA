# 휴티아 파워카피 · 사용자 피처(UDF)(주철민 2026-12-11) — 카티아 Knowledge 의 PowerCopy · User Feature 자리.
# hutia_partdesign 끝에서 import 한 줄로 붙는다(hutia_model 은 고치지 않음 — M._apply · P.refs_of 를 감쌈).
#
#   make(part, fids, name, doc=None)   고른 작업들(쓰는 스케치는 저절로 같이)을 틀(template dict)로 만든다.
#       inputs  = 고른 작업 바깥을 가리키는 것(스케치 평면 XY · 기준면 · 「pub:」 · 면 위 스케치의 면 · 바깥 작업 · 면/모서리 참조) — 넣을 때 바꿀 자리
#       params  = 고른 작업의 「=식」 이 쓰는 파라미터 표 이름과 지금 식 — 넣을 때 바꿀 값
#   instantiate(part, tpl, inputs, values, doc=None, prefix=None)   파워카피 넣기: 작업들을 새 id 로 펼쳐 붙인다.
#       values 를 주면 파라미터 표에 「prefix_이름」 줄을 새로 만들어 식이 그 이름을 쓰게 한다(넣은 뒤에도 표에서 고칠 수 있음).
#   insert_udf(part, tpl, inputs, values)   UDF 넣기: 트리에 작업 하나(「udf」)로 들어가고 안은 감춰진다. 값은 그 작업 params["values"].
#   explode_udf(part, fid)   UDF 를 보통 작업들로 풀기(카티아 Explode).
#   catalog: doc["powercopies"] 목록 · save_catalog / load_catalog(.hpc.json 파일 — 다른 문서 · 다른 사람과 나눔)
import copy, json, re
import hutia_model as M
import hutia_partdesign as P

PLANE_KEYS = ("plane", "base")                      # 평면을 받는 칸
FEAT_KEYS = P._REF_KEYS                             # 다른 작업 id 를 받는 칸
GEOM_KEYS = ("faces", "edges", "dir_edge", "axis_edge", "plane_face")   # 면 · 모서리 참조(다시 만들 때 모양으로 찾음)
SKETCH_KEYS = ("sketch", "profile", "path", "sections")                 # 이 칸이 가리키는 스케치는 저절로 같이 가져온다
_FID = re.compile(r"^f\d+$")
_NAME = re.compile(r"[A-Za-z_가-힣][A-Za-z0-9_가-힣]*")

from hutia_sketch import VALUE_CONS as _VALUE_CONS  # noqa: E402

M.FEATURES["udf"] = ("사용자 피처", {"tpl": {}, "inputs": {}, "values": {}}, False)


# ───────── 틀 만들기 ─────────
def _is_fid(v):
    return isinstance(v, str) and bool(_FID.match(v))


def _feat(part, fid):
    return next(f for f in part["features"] if f["id"] == fid)


def closure(part, fids):
    """고른 작업 + 그것이 쓰는 스케치(그 스케치가 쓰는 스케치도) — 트리 순서대로."""
    want = set(fids); more = True
    while more:
        more = False
        for f in part["features"]:
            if f["id"] not in want:
                continue
            for k in SKETCH_KEYS:
                v = f["params"].get(k)
                for x in (v if isinstance(v, list) else [v]):
                    if _is_fid(x) and x not in want:
                        g = next((h for h in part["features"] if h["id"] == x), None)
                        if g is not None and g["type"] == "sketch":
                            want.add(x); more = True
    return [f["id"] for f in part["features"] if f["id"] in want]


def _strings(v):
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for x in v.values():
            yield from _strings(x)
    elif isinstance(v, (list, tuple)):
        for x in v:
            yield from _strings(x)


def _expr_names(s):
    """「=식」 글자 속 이름들(「{부품/이름.cz}」 공개 이름 안쪽은 뺀다)."""
    body = re.sub(r"\{[^}]*\}", " ", s.lstrip()[1:] if s.lstrip().startswith("=") else s)
    return set(_NAME.findall(body))


def used_params(feats, doc):
    """작업들이 쓰는 파라미터 표 이름 → 지금 식(표 순서)."""
    rows = (doc or {}).get("params", [])
    names = {r["name"] for r in rows}
    used = set()
    for f in feats:
        for s in _strings({k: v for k, v in f["params"].items() if k != "sk"}):
            if s.lstrip().startswith("="):
                used |= _expr_names(s) & names
        for c in (f["params"].get("sk") or {}).get("cons", []) if f["type"] == "sketch" else []:
            if c and isinstance(c[-1], str):   # 스케치 치수 값 식(「=」 없어도 식)
                used |= _expr_names(c[-1]) & names
    # 그 파라미터가 기대는 다른 파라미터도(식 사슬) — 넣을 때 바꿀 값으로 같이 보인다
    more = True
    while more:
        more = False
        for r in rows:
            if r["name"] in used:
                for n in _expr_names(str(r["expr"])) & names:
                    if n not in used:
                        used.add(n); more = True
    return {r["name"]: r["expr"] for r in rows if r["name"] in used}


def make(part, fids, name="파워카피", doc=None, deps=True):
    """고른 작업들 → 틀. 돌려주는 것: {"name","features","inputs","params","source"}."""
    ids = closure(part, fids) if deps else [f["id"] for f in part["features"] if f["id"] in set(fids)]
    if not ids:
        raise ValueError("고른 작업이 없습니다")
    inside = set(ids)
    feats = [copy.deepcopy(_feat(part, i)) for i in ids]
    inputs, seen = [], {}

    def slot(kind, val, label):
        key = json.dumps([kind, val], sort_keys=True, ensure_ascii=False)
        if key not in seen:
            k = f"in{len(inputs) + 1}"
            seen[key] = k; inputs.append({"key": k, "kind": kind, "label": label, "default": copy.deepcopy(val)})
        return {"$in": seen[key]}

    for f in feats:
        p = f["params"]
        for k in list(p):
            v = p[k]
            if k in PLANE_KEYS and k in p and not (_is_fid(v) and v in inside):
                if v not in ("", None):
                    p[k] = slot("plane", v, f"{f['name']} 의 평면")
            elif k == "until" and (isinstance(v, dict) or (_is_fid(v) and v not in inside) or v in M.BASE_PLANES or str(v).startswith("pub:")):
                p[k] = slot("plane", v, f"{f['name']} 의 끝 면")
            elif k in FEAT_KEYS:
                vs = v if isinstance(v, list) else [v]
                if any(_is_fid(x) and x not in inside for x in vs):
                    nv = [slot("feature", x, f"{f['name']} 이 쓰는 작업") if (_is_fid(x) and x not in inside) else x for x in vs]
                    p[k] = nv if isinstance(v, list) else nv[0]
            elif k in GEOM_KEYS and v not in ("", None, []):
                p[k] = slot("faces" if k in ("faces", "plane_face") else "edges", v, f"{f['name']} 의 {'면' if k in ('faces', 'plane_face') else '모서리'}")
        f.pop("body", None)  # 바디는 넣는 자리의 작업 중인 바디를 따른다
    return {"name": name, "features": feats, "inputs": inputs, "params": used_params(feats, doc),
            "source": {"part": part.get("name", ""), "ids": ids}}


def describe(tpl):
    """사람 말 요약(창 · 대화용)."""
    out = [f"「{tpl['name']}」 작업 {len(tpl['features'])}개: " + ", ".join(f["name"] for f in tpl["features"])]
    for i in tpl["inputs"]:
        out.append(f"  넣을 자리 {i['key']} — {i['label']} (지금: {_show(i['default'])})")
    for n, e in tpl["params"].items():
        out.append(f"  값 {n} = {e}")
    return out


def _show(v):
    if isinstance(v, dict) and "face" in v:
        return "고른 면"
    if isinstance(v, list):
        return f"{len(v)}개"
    return str(v)


# ───────── 넣기(공통) ─────────
def _subst_params(v, ren):
    """「=식」 속 이름 바꾸기. ren: {옛 이름: 새 글(이름 또는 「(값)」)}."""
    if isinstance(v, str):
        s = v.lstrip()
        if not s.startswith("=") or not ren:
            return v
        parts = re.split(r"(\{[^}]*\})", s[1:])
        for k, piece in enumerate(parts):
            if piece.startswith("{"):
                continue
            parts[k] = _NAME.sub(lambda m: ren.get(m.group(0), m.group(0)), piece)
        return "=" + "".join(parts)
    if isinstance(v, dict):
        return {k: _subst_params(x, ren) for k, x in v.items()}
    if isinstance(v, list):
        return [_subst_params(x, ren) for x in v]
    return v


def _subst_sketch_exprs(cons, ren):
    """스케치 구속 목록 — 치수 값(맨 끝 글자, 「=」 없이 이름만 써도 식)만 이름을 바꾼다."""
    if not ren:
        return cons
    out = []
    for c in cons:
        c = list(c)
        if c and c[0] in _VALUE_CONS and isinstance(c[-1], str):
            parts = re.split(r"(\{[^}]*\})", c[-1])
            c[-1] = "".join(x if x.startswith("{") else _NAME.sub(lambda m: ren.get(m.group(0), m.group(0)), x) for x in parts)
        out.append(c)
    return out


def _fill(v, inputs):
    if isinstance(v, dict):
        if set(v) == {"$in"}:
            return copy.deepcopy(inputs[v["$in"]])
        return {k: _fill(x, inputs) for k, x in v.items()}
    if isinstance(v, list):
        return [_fill(x, inputs) for x in v]
    return v


def _inputs_of(tpl, given):
    out = {}
    for i in tpl["inputs"]:
        v = (given or {}).get(i["key"], i["default"])
        out[i["key"]] = v
    return out


def _check_values(tpl, values):
    for n in values or {}:
        if n not in tpl["params"]:
            raise ValueError(f"틀에 없는 값 이름: {n} (있는 것: {', '.join(tpl['params']) or '없음'})")


def _expand(tpl, inputs, ren, idmap):
    """틀 작업들을 자리 · 값 · 새 id 로 채운 사본 목록."""
    out = []
    for f in tpl["features"]:
        g = copy.deepcopy(f)
        g["params"] = _fill(g["params"], inputs)
        g["params"] = _subst_params(g["params"], ren)
        if g["type"] == "sketch" and isinstance(g["params"].get("sk"), dict):
            sk = g["params"]["sk"]
            if "cons" in sk:
                sk["cons"] = _subst_sketch_exprs(sk["cons"], ren)
        for k in list(g["params"]):
            v = g["params"][k]
            if k in FEAT_KEYS or k in PLANE_KEYS or k == "until":
                if isinstance(v, list):
                    g["params"][k] = [idmap.get(x, x) if isinstance(x, str) else x for x in v]
                elif isinstance(v, str):
                    g["params"][k] = idmap.get(v, v)
        g["id"] = idmap[f["id"]]
        out.append(g)
    return out


def _free_ids(part, n):
    used = {f["id"] for f in part["features"]}; out = []; i = 1
    while len(out) < n:
        if f"f{i}" not in used:
            out.append(f"f{i}"); used.add(f"f{i}")
        i += 1
    return out


def instantiate(part, tpl, inputs=None, values=None, doc=None, prefix=None):
    """파워카피 넣기 — 작업들을 펼쳐 붙인다(되돌림 자리가 있으면 그 뒤). 돌려주는 것: 새 작업 목록."""
    _check_values(tpl, values)
    ins = _inputs_of(tpl, inputs)
    ren = {}
    if values:
        if doc is None:
            raise ValueError("값을 바꾸려면 문서(doc)가 있어야 파라미터 표에 새 줄을 만듭니다")
        rows = doc.setdefault("params", [])
        names = {r["name"] for r in rows}
        n = 1
        while prefix is None or any(f"{prefix}_{k}" in names for k in tpl["params"]):
            prefix = f"{_safe(tpl['name'])}{n}"; n += 1
        for k, expr in tpl["params"].items():   # 바꾸지 않은 값도 새 이름으로(틀 안 식 사슬이 같이 따라가게)
            ren[k] = f"{prefix}_{k}"
        for k, expr in tpl["params"].items():
            v = values.get(k, expr)
            if isinstance(v, (int, float)):
                e = f"{float(v):g}"
            else:   # 식 — 틀 안 다른 값 이름은 새 이름으로
                e = _subst_params("=" + str(v).strip().lstrip("="), ren)[1:]
            rows.append({"name": ren[k], "expr": e})
    ids = _free_ids(part, len(tpl["features"]))
    idmap = {f["id"]: ids[k] for k, f in enumerate(tpl["features"])}
    new = _expand(tpl, ins, ren, idmap)
    tag = prefix or tpl["name"]
    for g in new:
        g["name"] = f"{g['name']}({tag})"
        g["powercopy"] = tpl["name"]
        if part.get("work_body") and g["type"] != "sketch":
            g["body"] = part["work_body"]
    rb = part.get("rollback")
    if rb:
        at = P._index(part, rb) + 1
        part["features"][at:at] = new
        part["rollback"] = new[-1]["id"]
    else:
        part["features"].extend(new)
    return new


def _safe(s):
    s = re.sub(r"[^A-Za-z0-9_가-힣]", "", str(s))
    return s if s and not s[0].isdigit() else "pc" + s


# ───────── UDF(작업 하나로) ─────────
def insert_udf(part, tpl, inputs=None, values=None, name=None):
    _check_values(tpl, values)
    f = M.new_feature(part, "udf", tpl=copy.deepcopy(tpl), inputs=_inputs_of(tpl, inputs), values=dict(values or {}))
    n = sum(1 for g in part["features"] if g["type"] == "udf" and g.get("params", {}).get("tpl", {}).get("name") == tpl["name"])
    f["name"] = name or f"{tpl['name']}.{n}"
    if part.get("work_body"):
        f["body"] = part["work_body"]
    rb = part.get("rollback")
    if rb:
        part["features"].pop()
        part["features"].insert(P._index(part, rb) + 1, f)
        part["rollback"] = f["id"]
    return f


def _udf_values(p, env):
    """UDF 값: 값 칸(숫자 · 「=식」, 파라미터 표 이름 써도 됨)을 숫자로, 안 준 것은 틀의 식을 표 값으로."""
    tpl = p["tpl"]; out = {}
    for k, expr in tpl["params"].items():
        v = p.get("values", {}).get(k, None)
        if v is None or v == "":
            v = env.get(k)
            if v is None:
                v = M.safe_eval(str(expr), {**env, **out})
        elif isinstance(v, str):
            s = v.lstrip()
            v = M.safe_eval(s[1:] if s.startswith("=") else s, {**env, **out})
        out[k] = float(v)
    return out


def udf_features(f, env=None):
    """UDF 안 작업들(값이 숫자로 박힌 사본). 안 작업 id 는 「UDF id_원래 id」."""
    p = f["params"]; tpl = p["tpl"]
    vals = _udf_values(p, env or {})
    ren = {k: f"({v!r})" for k, v in vals.items()}
    idmap = {g["id"]: f"{f['id']}_{g['id']}" for g in tpl["features"]}
    return _expand(tpl, _inputs_of(tpl, p.get("inputs")), ren, idmap)


_prev_apply = M._apply


def _apply(solid, f, ctx):
    if f["type"] != "udf":
        return _prev_apply(solid, f, ctx)
    inner = udf_features(f, ctx["env"])
    if not inner:
        raise RuntimeError("UDF 안에 작업이 없습니다")
    for g in inner:
        if g.get("suppressed"):
            continue
        try:
            new, tool = M._apply(solid, g, ctx)
        except Exception as e:
            raise RuntimeError(f"UDF 안 「{g['name']}」: {e}") from e
        if M.FEATURES[g["type"]][2] is not None and (new is None or not new.vals()):
            raise RuntimeError(f"UDF 안 「{g['name']}」: 결과 입체가 비었습니다")
        solid = new
        if tool is not None:
            ctx["tools"][g["id"]] = tool
    return solid, None


M._apply = _apply

_prev_refs = P.refs_of


def refs_of(f):
    """UDF 는 넣을 자리로 받은 바깥 작업(기준면 · 스케치 등)도 「쓰는 작업」으로 센다 — 트리 순서 지키기 · 지우기 막기."""
    out = _prev_refs(f)
    if f.get("type") == "udf":
        for v in f["params"].get("inputs", {}).values():
            for x in (v if isinstance(v, list) else [v]):
                if _is_fid(x):
                    out.add(x)
    return out


P.refs_of = refs_of


def explode_udf(part, fid, env=None):
    """UDF 를 보통 작업들로 풀어 그 자리에 놓는다(값은 지금 숫자로 박힘). 돌려주는 것: 새 작업 목록."""
    i = P._index(part, fid); f = part["features"][i]
    if f["type"] != "udf":
        raise ValueError("UDF 가 아닙니다")
    env = env or {}
    inner = udf_features(f, env)
    ids = _free_ids(part, len(inner))
    mp = {g["id"]: ids[k] for k, g in enumerate(inner)}
    out = []
    for g in inner:
        g = copy.deepcopy(g)
        for k in list(g["params"]):
            v = g["params"][k]
            if isinstance(v, list):
                g["params"][k] = [mp.get(x, x) if isinstance(x, str) else x for x in v]
            elif isinstance(v, str):
                g["params"][k] = mp.get(v, v)
        g["id"] = mp[g["id"]]; g["name"] = f"{g['name']}({f['name']})"
        if f.get("body"):
            g["body"] = f["body"]
        out.append(g)
    part["features"][i:i + 1] = out
    if part.get("rollback") == fid:
        part["rollback"] = out[-1]["id"]
    return out


# ───────── 목록 · 파일 ─────────
def catalog(doc):
    return doc.setdefault("powercopies", [])


def add_to_catalog(doc, tpl):
    cat = catalog(doc)
    cat[:] = [t for t in cat if t["name"] != tpl["name"]] + [tpl]
    return tpl


def get(doc, name):
    t = next((t for t in catalog(doc) if t["name"] == name), None)
    if t is None:
        raise KeyError(f"파워카피 「{name}」 이 없습니다")
    return t


def save_catalog(path, tpls):
    with open(path, "w", encoding="utf-8") as fp:
        json.dump({"hutia_powercopy": 1, "items": tpls}, fp, ensure_ascii=False, indent=1)
    return path


def load_catalog(path):
    with open(path, encoding="utf-8") as fp:
        d = json.load(fp)
    if not isinstance(d, dict) or "items" not in d:
        raise ValueError("휴티아 파워카피 파일이 아닙니다")
    return d["items"]
