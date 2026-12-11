# 휴티아 멀티바디 · 퍼블리케이션(주철민 2026-12-10) — hutia_partdesign 끝에서 import 한 줄로 붙는다(hutia_model · hutia_app 은 고치지 않음).
#
# ── 멀티바디(카티아 PartBody + Body) ──
#   작업 「바디」(body)          : 새 바디를 만든다. 만든 바디가 「작업 중인 바디」(part["work_body"])가 되고,
#                                  그 뒤 새로 넣는 작업은 f["body"] = 그 바디 id 로 그 바디 안에서 만들어진다.
#   작업 「바디 더하기」(body_add) · 「바디 빼기」(body_remove) · 「바디 교차」(body_intersect)
#                                : params body = 넣을 바디 id, target = 받는 바디 id(""=파트 바디). 쓴 바디는 그 뒤로 닫힌다.
#   set_work_body(part, 바디 id | "") — 작업 중인 바디 바꾸기. bodies(part) — 바디 목록. tree 글에 「⟨바디.2⟩」 표시.
#   다시 만들기 결과 = 파트 바디. 아직 합치지 않은 바디가 있으면 함께 보이도록 묶음(compound)으로 돌려주고, 바디마다 입체는 part["_bodies"].
#   upto(여기까지 보기 · 면 고르기) 작업이 다른 바디에 있으면 그 바디 입체를 돌려준다.
#
# ── 퍼블리케이션(카티아 Publication) ──
#   publish(part, 이름, kind, solid, 번호) — kind "face"(면 번호) · "edge"(모서리 번호) · "axis"(원통면 번호 또는 곧은 · 둥근 모서리 번호 — kind_src)
#       part["pubs"] = [{"name", "kind", "src": "face"|"edge", "ref": 면 · 모서리 참조}] — 다시 만들어도 같은 면을 다시 찾는다.
#   다른 부품이 이름으로 쓰기:
#       스케치 · 기준면 평면  plane = "pub:부품.1/윗면"  (같은 부품이면 "pub:윗면")
#       치수 값              "@부품.1/윗면.cz"  또는 식 안 "={부품.1/윗면.cz} + 2"
#                            키: cx cy cz(가운데) · nx ny nz(법선 · 축 방향) · off(n·c) · r · d(원통 · 원) · len · xmin … zmax
#       값은 「쓰는 부품」 자기 좌표로 바뀌어 들어온다(두 부품 placement 를 거침). 조립 구속을 푼 뒤 자리가 바뀌면 한 번 더 다시 만들면 맞는다.
#   pub_face_index(doc, built, "부품.1/윗면") → (부품 번호, 면 번호) — 조립 구속 · 화면에서 그 면을 고를 때.
#   check_pubs(doc, built) — 못 찾는 공개 이름 · 없는 이름을 쓰는 작업 목록. users_of(doc, "부품.1/윗면") — 쓰는 곳.
#   rename_pub(doc, part, 옛 이름, 새 이름) — 쓰는 곳(다른 부품의 「pub:」 · 「@」 · 「{…}」)까지 같이 고친다.
import copy, json, re
import cadquery as cq
import hutia_model as M
import hutia_partdesign as P

MAIN = ""             # 파트 바디(PartBody) id
MAIN_NAME = "파트 바디"
BOOLS = {"body_add": "union", "body_remove": "cut", "body_intersect": "intersect"}
NEW = {
    "body":           ("바디",       {"label": ""}, None),
    "body_add":       ("바디 더하기", {"body": "", "target": ""}, False),
    "body_remove":    ("바디 빼기",   {"body": "", "target": ""}, False),
    "body_intersect": ("바디 교차",   {"body": "", "target": ""}, False),
}
M.FEATURES.update(NEW)


# ───────── 멀티바디: 문서 다루기 ─────────
def _feat(part, fid):
    return next((f for f in part["features"] if f["id"] == fid), None)


def body_name(part, bid):
    if not bid:
        return MAIN_NAME
    f = _feat(part, bid)
    return f["name"] if f else bid


def is_multi(part):
    return any(f["type"] in NEW or f.get("body") for f in part.get("features", []))


def set_work_body(part, bid):
    """작업 중인 바디(카티아 Define In Work Object). ""/None = 파트 바디."""
    if bid:
        f = _feat(part, bid)
        if f is None or f["type"] != "body":
            raise RuntimeError(f"바디 {bid} 가 없습니다")
        part["work_body"] = bid
    else:
        part.pop("work_body", None)
    return part


def add_body(part, name=None):
    f = M.new_feature(part, "body")
    if name:
        f["name"] = name
    return f


def combine(part, body, op="union", target=MAIN):
    """바디를 다른 바디(기본 파트 바디)에 더하기 · 빼기 · 교차."""
    t = {"union": "body_add", "add": "body_add", "cut": "body_remove", "remove": "body_remove",
         "intersect": "body_intersect"}[op]
    return M.new_feature(part, t, body=body, target=target or MAIN)


def bodies(part):
    """[{id, name, features: [작업 id], consumed_by: 작업 id | None, work: bool}] — 파트 바디가 맨 앞."""
    out = {MAIN: {"id": MAIN, "name": MAIN_NAME, "features": [], "consumed_by": None}}
    for f in part["features"]:
        if f["type"] == "body":
            out[f["id"]] = {"id": f["id"], "name": f["name"], "features": [], "consumed_by": None}
        elif f["type"] in BOOLS:
            b = f["params"].get("body")
            if b in out and not f.get("suppressed"):
                out[b]["consumed_by"] = f["id"]
        else:
            b = f.get("body") or MAIN
            if b in out:
                out[b]["features"].append(f["id"])
    wb = part.get("work_body") or MAIN
    for b in out.values():
        b["work"] = b["id"] == wb
    return list(out.values())


_orig_new_feature = M.new_feature


def _new_feature(part, ftype, **over):
    f = _orig_new_feature(part, ftype, **over)
    wb = part.get("work_body")
    if ftype == "body":
        part["work_body"] = f["id"]          # 새 바디가 작업 중인 바디(카티아와 같음)
    elif ftype in BOOLS:
        if wb and wb == f["params"].get("body"):  # 쓴 바디는 닫히니 받는 바디로 돌아간다
            if f["params"].get("target"):
                part["work_body"] = f["params"]["target"]
            else:
                part.pop("work_body", None)
    elif wb:
        f["body"] = wb
    return f


M.new_feature = _new_feature

_orig_refs_of = P.refs_of


def _refs_of(f):
    out = _orig_refs_of(f)
    if f.get("body"):
        out.add(f["body"])
    if f["type"] in BOOLS:
        for k in ("body", "target"):
            v = f["params"].get(k)
            if isinstance(v, str) and v:
                out.add(v)
    return out


P.refs_of = _refs_of

_orig_tree = P.tree


def _tree(part):
    if not is_multi(part):
        return _orig_tree(part)
    lines = _orig_tree(part).split("\n"); out = []; k = 0
    for ln in lines:
        if ln.startswith("    ──"):
            out.append(ln); continue
        f = part["features"][k]; k += 1
        if f.get("body"):
            ln += f"  ⟨{body_name(part, f['body'])}⟩"
        elif f["type"] in BOOLS:
            ln += f"  ⟨{body_name(part, f['params'].get('body'))} → {body_name(part, f['params'].get('target'))}⟩"
        out.append(ln)
    return "\n".join(out)


P.tree = _tree


# ───────── 퍼블리케이션 ─────────
_NAME_BAD = re.compile(r"[/.{}@\s]")
KEYS = ("cx", "cy", "cz", "nx", "ny", "nz", "off", "r", "d", "len", "xmin", "ymin", "zmin", "xmax", "ymax", "zmax")


def _check_name(name):
    if not name or _NAME_BAD.search(name):
        raise RuntimeError(f"공개 이름 「{name}」 — 비우거나 / . {{ }} @ 빈칸을 넣을 수 없습니다")


def pubs(part):
    return part.setdefault("pubs", [])


def get_pub(part, name):
    return next((q for q in part.get("pubs", []) if q["name"] == name), None)


def publish(part, name, kind, solid, idx, src=None):
    """solid(이 부품 다시 만든 입체)의 면 · 모서리 idx 번에 이름을 붙여 공개한다. 같은 이름이 있으면 새 자리로 바꾼다."""
    _check_name(name)
    if kind not in ("face", "edge", "axis"):
        raise RuntimeError("kind 는 face · edge · axis")
    src = src or ("edge" if kind == "edge" else "face")
    if src == "face":
        fc = solid.val().Faces()[idx]
        if kind == "axis" and fc.geomType() not in ("CYLINDER", "CONE"):
            raise RuntimeError("축은 원통 · 원뿔 면이나 곧은 · 둥근 모서리에서만 공개할 수 있습니다")
        ref = M.face_ref(solid, idx)
    else:
        e = solid.val().Edges()[idx]
        if kind == "axis" and e.geomType() not in ("LINE", "CIRCLE"):
            raise RuntimeError("축은 원통 · 원뿔 면이나 곧은 · 둥근 모서리에서만 공개할 수 있습니다")
        ref = M.edge_ref(solid, idx)
    q = {"name": name, "kind": kind, "src": src, "ref": ref}
    L = pubs(part)
    for i, old in enumerate(L):
        if old["name"] == name:
            L[i] = q; return q
    L.append(q)
    return q


def unpublish(part, name):
    n = len(part.get("pubs", []))
    part["pubs"] = [q for q in part.get("pubs", []) if q["name"] != name]
    return len(part["pubs"]) < n


def _shape_of(solid, q):
    if q["src"] == "face":
        return M.find_face(solid, q["ref"])
    return M.find_edges(solid, [q["ref"]])[0]


def _info(solid, q):
    """자기 좌표의 기하 정보: c(가운데 · 축 위 점) · n(법선 · 축 방향) · r · len · bb."""
    sh = _shape_of(solid, q)
    t = sh.geomType(); bb = sh.BoundingBox()
    out = {"type": t, "r": 0.0, "len": 0.0, "bb": (bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax)}
    if q["src"] == "face":
        c = sh.Center()
        if t not in ("CYLINDER", "CONE"):  # 원통 가운데는 축 위라 법선을 못 구한다
            n = sh.normalAt(c)
        else:
            ad = sh._geomAdaptor()
            g = ad.Cylinder() if t == "CYLINDER" else ad.Cone()
            ax = g.Axis(); d = ax.Direction(); o = ax.Location()
            n = cq.Vector(d.X(), d.Y(), d.Z())
            o = cq.Vector(o.X(), o.Y(), o.Z())
            c = o + n * (c - o).dot(n)            # 축 위로 내린 가운데
            out["r"] = g.Radius() if t == "CYLINDER" else g.RefRadius()
        out["len"] = sh.Area()
    else:
        out["len"] = sh.Length()
        if t == "CIRCLE":
            ad = sh._geomAdaptor().Circle(); ax = ad.Axis(); d = ax.Direction(); o = ax.Location()
            c = cq.Vector(o.X(), o.Y(), o.Z()); n = cq.Vector(d.X(), d.Y(), d.Z()); out["r"] = ad.Radius()
        else:
            c = sh.positionAt(0.5); n = sh.tangentAt(0.5)
    out["c"] = (c.x, c.y, c.z); out["n"] = tuple(cq.Vector(*(n.x, n.y, n.z)).normalized().toTuple())
    return out


def _move_info(info, src_pl, dst_pl):
    """src 부품 자기 좌표 → 조립 좌표 → dst 부품 자기 좌표."""
    if src_pl is dst_pl:
        return info
    def pt(p):
        w = M.to_world(src_pl, p) if src_pl is not None else p
        return M.to_local(dst_pl, w) if dst_pl is not None else w
    o = pt((0.0, 0.0, 0.0))
    c = pt(info["c"]); e = pt(info["n"]); n = tuple(a - b for a, b in zip(e, o))
    xs = [pt((x, y, z)) for x in info["bb"][0::3] for y in info["bb"][1::3] for z in info["bb"][2::3]]
    out = dict(info); out["c"] = c; out["n"] = n
    out["bb"] = tuple(min(p[i] for p in xs) for i in range(3)) + tuple(max(p[i] for p in xs) for i in range(3))
    return out


# 다시 만드는 동안의 문서(다른 부품 이름을 찾기 위해) — rebuild_doc 이 채운다. 직접 쓸 때는 use_doc(doc).
_S = {"doc": None, "env": {}, "built": {}, "busy": [], "cur": []}


def use_doc(doc, built=None):
    """이 문서의 부품 이름으로 퍼블리케이션을 찾게 한다(rebuild_doc 밖에서 부품 하나만 다시 만들 때). built 를 주면 그 입체를 쓴다."""
    _S["doc"] = doc; _S["built"] = {}
    if built:
        for p, b in zip(doc["parts"], built):
            if b and b[0] is not None:
                _S["built"][id(p)] = b[0]
    return doc


def _split(text):
    """"부품.1/윗면" → ("부품.1", "윗면"), "윗면" → (None, "윗면")."""
    text = text.strip()
    if "/" in text:
        a, b = text.rsplit("/", 1); return a.strip(), b.strip()
    return None, text


def _owner(pname):
    doc = _S["doc"]
    if doc is None:
        raise RuntimeError(f"다른 부품 「{pname}」 의 공개 이름은 조립 문서 안에서만 쓸 수 있습니다")
    for p in doc["parts"]:
        if p["name"] == pname:
            return p
    raise RuntimeError(f"조립에 「{pname}」 부품이 없습니다")


def _owner_solid(part):
    s = _S["built"].get(id(part))
    if s is not None:
        return s
    if id(part) in _S["busy"]:
        raise RuntimeError(f"「{part['name']}」 과 서로 공개 이름을 물고 돕니다(순환 참조)")
    s, errs, _ = M.rebuild(part, env=_S["env"], base_dir=None)
    if s is None:
        why = next(iter(errs.values()), "") if errs else ""
        raise RuntimeError(f"「{part['name']}」 을 만들지 못했습니다" + (f" — {why}" if why else "(입체 없음)"))
    return s


def resolve_pub(text, solid=None, reader=None):
    """공개 이름 → 쓰는 부품(reader) 자기 좌표의 기하 정보. 같은 부품 이름이면 solid(지금 만들고 있는 입체)에서 찾는다."""
    pname, name = _split(text)
    reader = reader if reader is not None else (_S["cur"][-1]["part"] if _S["cur"] else None)
    if pname is None or (reader is not None and pname == reader["name"]):
        own = reader
        if own is None:
            raise RuntimeError(f"「{text}」 — 어느 부품의 이름인지 모릅니다(「부품/이름」 꼴로)")
        q = get_pub(own, name)
        if q is None:
            raise RuntimeError(f"「{own['name']}」 에 공개 이름 「{name}」 이 없습니다")
        s = solid if solid is not None else (_S["cur"][-1]["solid"] if _S["cur"] else None)
        if s is None:
            raise RuntimeError(f"공개 이름 「{name}」 을 찾을 입체가 앞에 없습니다")
        return _info(s, q)
    owner = _owner(pname)
    q = get_pub(owner, name)
    if q is None:
        raise RuntimeError(f"「{pname}」 에 공개 이름 「{name}」 이 없습니다(지워졌거나 이름이 바뀜)")
    try:
        info = _info(_owner_solid(owner), q)
    except RuntimeError as e:
        raise RuntimeError(f"「{pname}/{name}」 — {e}")
    return _move_info(info, owner.get("placement"), reader.get("placement") if reader else None)


def value_of(info, key):
    c, n, bb = info["c"], info["n"], info["bb"]
    d = {"cx": c[0], "cy": c[1], "cz": c[2], "nx": n[0], "ny": n[1], "nz": n[2], "off": sum(a * b for a, b in zip(c, n)),
         "r": info["r"], "d": 2 * info["r"], "len": info["len"],
         "xmin": bb[0], "ymin": bb[1], "zmin": bb[2], "xmax": bb[3], "ymax": bb[4], "zmax": bb[5]}
    if key not in d:
        raise RuntimeError(f"「.{key}」 은 없는 값입니다 — {' · '.join(KEYS)}")
    return float(d[key])


def pub_value(text, solid=None, reader=None):
    """「부품.1/윗면.cz」 → 숫자."""
    a, key = text.strip().rsplit(".", 1)
    return value_of(resolve_pub(a, solid, reader), key)


def pub_plane(text, solid=None, reader=None):
    """공개 면 · 축 → cq.Plane(면: 그 면 위, 원점은 원점을 내린 점 · 축: 축에 수직, 원점은 축 위 가운데)."""
    info = resolve_pub(text, solid, reader)
    n = cq.Vector(*info["n"]).normalized(); c = cq.Vector(*info["c"])
    if info["type"] == "PLANE":
        o = n * c.dot(n)
    else:
        o = c
    xd = cq.Vector(1, 0, 0) if abs(n.x) < 0.9 else cq.Vector(0, 1, 0)
    xd = (xd - n * xd.dot(n)).normalized()
    return cq.Plane(o, xd, n)


# ── hutia_model 고리: 평면 · 값 ──
_orig_get_plane = M.get_plane


def _get_plane(ref, ctx, solid):
    if isinstance(ref, str) and ref.startswith("pub:"):
        return pub_plane(ref[4:], solid)
    if isinstance(ref, dict) and "pub" in ref:
        return pub_plane(ref["pub"], solid)
    return _orig_get_plane(ref, ctx, solid)


M.get_plane = _get_plane

_orig_resolve = M.resolve
_BRACE = re.compile(r"\{([^{}]+)\}")


def _resolve(v, env):
    if isinstance(v, str):
        s = v.strip()
        if s.startswith("@"):
            return pub_value(s[1:])
        if s.startswith("=") and "{" in s:
            s = _BRACE.sub(lambda m: f"({pub_value(m.group(1))!r})", s)
            return M.safe_eval(s, env)
    return _orig_resolve(v, env)


M.resolve = _resolve


def _uses_pub(part):
    s = json.dumps(part.get("features", []), ensure_ascii=False)
    return "pub:" in s or '"@' in s or "={" in s or ('"pub"' in s)


# ───────── 다시 만들기 ─────────
_orig_rebuild = M.rebuild
_orig_rebuild_doc = M.rebuild_doc


def _combine(solids, consumed, f, p):
    src, tgt = p.get("body") or "", p.get("target") or MAIN
    if not src:
        raise RuntimeError("넣을 바디를 고르세요")
    if src not in solids:
        raise RuntimeError(f"바디 {src} 를 찾지 못했습니다(이 작업보다 앞에 있어야 함)")
    if src == tgt:
        raise RuntimeError("자기 자신에게는 더할 수 없습니다")
    for b in (src, tgt):
        if b in consumed:
            raise RuntimeError(f"바디 {b or MAIN_NAME} 는 이미 앞 작업에서 다른 바디에 들어갔습니다")
    if tgt not in solids:
        raise RuntimeError(f"받는 바디 {tgt} 를 찾지 못했습니다")
    a, b = solids[tgt], solids[src]
    if b is None:
        raise RuntimeError("넣을 바디가 비었습니다")
    op = BOOLS[f["type"]]
    if a is None:
        if op != "union":
            raise RuntimeError("받는 바디가 비어 있어 빼기 · 교차를 할 수 없습니다")
        new = b
    else:
        new = getattr(a, op)(b)
    if new is None or not new.vals() or new.val().Volume() < 1e-9:
        raise RuntimeError("결과 입체가 비었습니다(두 바디가 겹치지 않거나 다 깎임)")
    return new, b, op, src, tgt


def _multi_rebuild(part, upto=None, env=None, before=False, base_dir=None):
    errors = {}
    ctx = {"env": env or {}, "tools": {}, "ops": {}, "sketches": {}, "planes": {}, "base_dir": base_dir}
    solids = {MAIN: None}; consumed = {}
    if part.get("sheet"):
        try:
            import hutia_sheetmetal as S
            solids[MAIN] = S.folded(M.resolve_sheet(part["sheet"], ctx["env"]))
        except Exception as e:
            errors["sheet"] = f"판금: {e}"
    cur = {"part": part, "solid": None}; _S["cur"].append(cur)
    show = None
    try:
        for f in part["features"]:
            stop_before = before and upto and f["id"] == upto
            t = f["type"]
            b = (f["params"].get("target") or MAIN) if t in BOOLS else (f.get("body") or MAIN)
            if upto and f["id"] == upto:
                show = b
            if stop_before:
                break
            if not f.get("suppressed"):
                try:
                    if t == "body":
                        solids.setdefault(f["id"], None)
                    elif t in BOOLS:
                        new, tool, op, src, tgt = _combine(solids, consumed, f, M.resolved_params(f, ctx["env"]))
                        solids[tgt] = new; consumed[src] = f["id"]
                        ctx["tools"][f["id"]] = tool; ctx["ops"][f["id"]] = op
                    else:
                        if b in consumed:
                            raise RuntimeError(f"바디 「{body_name(part, b)}」 는 이미 다른 바디에 들어가 닫혔습니다")
                        if b not in solids:
                            raise RuntimeError(f"바디 {b} 를 찾지 못했습니다(바디 작업이 꺼졌거나 이 작업보다 뒤에 있음)")
                        cur["solid"] = solids[b]
                        new, tool = M._apply(solids[b], f, ctx)
                        if M.FEATURES[t][2] is not None and (new is None or not new.vals() or M._empty(new, t)):
                            raise RuntimeError("결과 입체가 비었습니다")
                        solids[b] = new
                        if tool is not None:
                            ctx["tools"][f["id"]] = tool
                            ctx["ops"].setdefault(f["id"], f.get("op", "union"))
                except Exception as e:
                    errors[f["id"]] = str(e) or type(e).__name__
            if upto and f["id"] == upto:
                break
    finally:
        _S["cur"].pop()
    part["_warn"] = ctx.get("warn", {})
    part["_ctx"] = M._Ctx(ctx)
    part["_bodies"] = M._Ctx({k: v for k, v in solids.items() if k not in consumed})
    if show not in (None, MAIN) and show in solids:
        return solids[show], errors, ctx["tools"]
    main = solids[MAIN]
    extra = [v.val() for k, v in solids.items() if k != MAIN and k not in consumed and v is not None]
    if extra and show is None:  # 아직 합치지 않은 바디도 보이게(카티아처럼) — 묶음으로
        allv = ([main.val()] if main is not None else []) + extra
        return cq.Workplane(obj=cq.Compound.makeCompound(allv)), errors, ctx["tools"]
    return main, errors, ctx["tools"]


def _rebuild(part, upto=None, env=None, before=False, base_dir=None):
    if env:
        _S["env"] = env
    _S["busy"].append(id(part))
    try:
        if is_multi(part):
            out = _multi_rebuild(part, upto, env, before, base_dir)
        elif _uses_pub(part):  # 같은 부품 공개 이름을 쓰는 작업을 위해 지금 입체를 따라간다
            cur = {"part": part, "solid": None}; _S["cur"].append(cur)
            keep = M._apply

            def tap(solid, f, ctx):
                if _S["cur"] and _S["cur"][-1] is cur:
                    cur["solid"] = solid
                return keep(solid, f, ctx)
            M._apply = tap
            try:
                out = _orig_rebuild(part, upto=upto, env=env, before=before, base_dir=base_dir)
            finally:
                M._apply = keep; _S["cur"].pop()
        else:
            out = _orig_rebuild(part, upto=upto, env=env, before=before, base_dir=base_dir)
    finally:
        _S["busy"].remove(id(part))
    if not upto and not before and out[0] is not None and _S["doc"] is not None:
        _S["built"][id(part)] = out[0]
    return out


M.rebuild = _rebuild


def _rebuild_doc(doc):
    _S["doc"] = doc; _S["built"] = {}
    env, _ = M.eval_params(doc); _S["env"] = env
    return _orig_rebuild_doc(doc)


M.rebuild_doc = _rebuild_doc


# ───────── 조립 · 점검 ─────────
def pub_face_index(doc, built, text):
    """"부품.1/윗면" → (부품 번호, 그 부품 built 입체에서의 면 번호 · 모서리면 모서리 번호, "face"|"edge")."""
    pname, name = _split(text)
    pi = next((i for i, p in enumerate(doc["parts"]) if p["name"] == pname), None)
    if pi is None:
        raise RuntimeError(f"조립에 「{pname}」 부품이 없습니다")
    q = get_pub(doc["parts"][pi], name)
    if q is None:
        raise RuntimeError(f"「{pname}」 에 공개 이름 「{name}」 이 없습니다")
    s = built[pi][0]; sh = _shape_of(s, q)
    lst = s.val().Faces() if q["src"] == "face" else s.val().Edges()
    return pi, next(i for i, x in enumerate(lst) if x.isSame(sh)), q["src"]


def _texts(f):
    out = []

    def walk(v):
        if isinstance(v, str):
            out.append(v.strip())
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
    walk(f["params"])
    return out


def _used_names(part, f):
    """이 작업이 쓰는 공개 이름 「부품/이름」 목록(같은 부품 이름은 「자기 부품/이름」 으로)."""
    raw = []
    for s in _texts(f):
        if s.startswith("pub:"):
            raw.append(s[4:])
        elif s.startswith("@"):
            raw.append(s[1:].rsplit(".", 1)[0])
        elif s.startswith("="):
            raw += [m.rsplit(".", 1)[0] for m in _BRACE.findall(s)]
    pl = f["params"].get("plane")
    if isinstance(pl, dict) and "pub" in pl:
        raw.append(pl["pub"])
    out = []
    for t in raw:
        pn, nm = _split(t); out.append(f"{pn or part['name']}/{nm}")
    return out


def users_of(doc, text):
    """공개 이름 「부품/이름」 을 쓰는 곳: [(부품 이름, 작업 id, 작업 이름)]."""
    pn, nm = _split(text); key = f"{pn}/{nm}"
    return [(p["name"], f["id"], f["name"]) for p in doc["parts"] for f in p.get("features", []) if key in _used_names(p, f)]


def check_pubs(doc, built=None):
    """깨진 퍼블리케이션: [{"part", "name", "error"}](공개한 쪽 · 면을 못 찾음) + [{"part", "feature", "uses", "error"}](쓰는 쪽 · 없는 이름)."""
    out = []
    use_doc(doc, built)
    for i, p in enumerate(doc["parts"]):
        s = built[i][0] if built and i < len(built) else None
        for q in p.get("pubs", []):
            try:
                if s is None:
                    raise RuntimeError("입체가 없습니다")
                _shape_of(s, q)
            except Exception as e:
                out.append({"part": p["name"], "name": q["name"], "error": str(e)})
    names = {f"{p['name']}/{q['name']}" for p in doc["parts"] for q in p.get("pubs", [])}
    for p in doc["parts"]:
        for f in p.get("features", []):
            for u in _used_names(p, f):
                if u not in names:
                    out.append({"part": p["name"], "feature": f["id"], "uses": u, "error": f"없는 공개 이름 「{u}」"})
    return out


def rename_pub(doc, part, old, new):
    """공개 이름 바꾸기 — 다른 부품 · 이 부품 작업에서 쓰는 글도 같이 고친다. 돌려줌: 고친 작업 수."""
    _check_name(new)
    q = get_pub(part, old)
    if q is None:
        raise RuntimeError(f"「{part['name']}」 에 공개 이름 「{old}」 이 없습니다")
    if get_pub(part, new):
        raise RuntimeError(f"「{new}」 은 이미 있습니다")
    q["name"] = new
    full_old, full_new = f"{part['name']}/{old}", f"{part['name']}/{new}"
    n = 0
    def fix(v, own):
        if isinstance(v, str):
            w = v.replace(f"pub:{full_old}", f"pub:{full_new}").replace(f"@{full_old}.", f"@{full_new}.").replace(
                f"{{{full_old}.", f"{{{full_new}.")
            if own:
                w = re.sub(rf"(pub:|@|\{{){re.escape(old)}(?=$|[.\s}}\"])", lambda m: m.group(1) + new, w)
            return w
        if isinstance(v, dict):
            return {k: fix(x, own) for k, x in v.items()}
        if isinstance(v, list):
            return [fix(x, own) for x in v]
        return v
    for p in doc["parts"] if doc else [part]:
        for f in p.get("features", []):
            nv = fix(f["params"], p is part)
            if nv != f["params"]:
                f["params"] = nv; n += 1
    return n
