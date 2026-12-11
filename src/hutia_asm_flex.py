# 휴티아 조립 — 함께 고정(Fix Together) · 유연 하위 조립(Flexible Sub-assembly) (박철중 2026-12-11)
#   함께 고정   doc["fix_together"] = [{"name": "함께 고정.1", "parts": [부품 이름…]}]
#               고른 부품들이 지금 서로 놓인 자리 그대로 한 덩어리가 된다. BOM 층은 바꾸지 않는다(하위 조립과 다름).
#               밖 구속이 안의 한 부품을 끌면 나머지도 같은 만큼 따라오고, 안끼리 걸린 구속은 건너뛴다(함께 고정이 이긴다).
#               하나라도 고정이면 덩어리 전체가 고정 — 밖 구속이 끌면 되돌리고 그 구속에 오류를 단다.
#               한 부품은 한 묶음에만 든다(이미 든 부품을 또 묶으면 두 묶음을 합친다). 하위 조립과 겹치면 둘을 합친 덩어리로 움직인다.
#   유연 하위 조립 doc["groups"][k]["flexible"] = True
#               BOM · 트리 층은 그대로 두고, 풀 때는 통째(강체)로 움직이지 않는다 — 안 부품마다 위 조립의 구속으로 따로 자리를 잡는다.
#               (같은 묶음을 기구 동작 · 다른 자세로 쓸 때. 카티아 Flexible/Rigid Sub-Product)
#               하위 조립 안의 하위 조립은 길 위에서 가장 위의 「강체」 하위 조립 단위로 움직인다.
#   붙이기:   hutia_app 의 조립 패널(asm_panel) 뒤에
#       try: import hutia_asm_flex; hutia_asm_flex.install(self)
#       except Exception as e: print("함께 고정 · 유연 하위 조립을 못 붙임:", e)
#   install() 은 hutia_assembly.solve · rename_part · drop_part 와 hutia_asm_sub.top_group · members · carry · solve_groups 를 감싼다.
import copy

import hutia_model as M

FT_KEY = "fix_together"
UNIT = "⛓"          # 덩어리 가짜 이름 머리(hutia_asm_sub.members · dof 가 이 이름으로 부른다)
SKIP_WHY = "함께 고정 안끼리라 건너뜀"


# ───────── 함께 고정 ─────────
def sets(doc):
    return doc.setdefault(FT_KEY, [])


def set_of(doc, part_name):
    return next((s for s in doc.get(FT_KEY, []) if part_name in s["parts"]), None)


def fix_together(doc, names, name=None):
    """부품 names(2개 이상)를 한 덩어리로. 이미 다른 묶음에 든 부품이 있으면 그 묶음까지 합친다. 새(또는 합친) 묶음을 돌려준다."""
    pnames = [p["name"] for p in doc["parts"]]
    ns = [n for n in dict.fromkeys(names) if n in pnames]
    if len(ns) < 2:
        raise RuntimeError("함께 고정할 부품을 둘 이상 고르세요")
    old = [s for s in doc.get(FT_KEY, []) if any(n in s["parts"] for n in ns)]
    parts = list(ns)
    for s in old:
        parts += [n for n in s["parts"] if n not in parts]
        sets(doc).remove(s)
    if not name:
        name = old[0]["name"] if old else _new_name(doc)
    order = {n: i for i, n in enumerate(pnames)}
    s = {"name": name, "parts": sorted(parts, key=lambda n: order.get(n, 1e9))}
    sets(doc).append(s)
    return s


def _new_name(doc):
    have = {s["name"] for s in doc.get(FT_KEY, [])}
    k = 1
    while f"함께 고정.{k}" in have:
        k += 1
    return f"함께 고정.{k}"


def release(doc, name_or_part):
    """묶음 이름이나 그 안 부품 이름으로 함께 고정을 푼다. 푼 묶음(없으면 None)."""
    s = next((s for s in doc.get(FT_KEY, []) if s["name"] == name_or_part), None) or set_of(doc, name_or_part)
    if s is not None:
        doc[FT_KEY].remove(s)
    return s


def _rename(doc, old, new):
    for s in doc.get(FT_KEY, []):
        s["parts"] = [new if n == old else n for n in s["parts"]]


def _drop(doc, name):
    for s in list(doc.get(FT_KEY, [])):
        if name in s["parts"]:
            s["parts"].remove(name)
            if len(s["parts"]) < 2:
                doc[FT_KEY].remove(s)


# ───────── 유연 하위 조립 ─────────
def _sub():
    import hutia_asm_sub as S
    return S


def set_flexible(doc, gname, on=True):
    g = _sub().group(doc, gname)
    if g is None:
        raise RuntimeError(f"하위 조립이 없습니다: {gname}")
    if on:
        g["flexible"] = True
    else:
        g.pop("flexible", None)
    return g


def is_flexible(doc, gname):
    g = _sub().group(doc, gname)
    return bool(g and g.get("flexible"))


def rigid_group(doc, part_name):
    """부품이 통째로 같이 움직이는 하위 조립 — 부품에서 위로 올라가며 만난 「강체」 하위 조립 가운데 가장 위. 모두 유연이면 None."""
    S = _sub(); g = S.group_of(doc, part_name); top = None; seen = set()
    while g is not None and g["name"] not in seen:
        seen.add(g["name"])
        if not g.get("flexible"):
            top = g
        g = S.group(doc, g["parent"]) if g.get("parent") else None
    return top


# ───────── 덩어리(같이 움직이는 부품들) ─────────
def units(doc):
    """같이 움직이는 부품 묶음들(둘 이상) — 강체 하위 조립과 함께 고정을 이어 붙인 것. [[부품 이름…]…] 문서 순서."""
    S = _sub(); names = [p["name"] for p in doc["parts"]]
    up = {n: n for n in names}

    def root(n):
        while up[n] != n:
            up[n] = up[up[n]]; n = up[n]
        return n

    def join(ns):
        ns = [n for n in ns if n in up]
        for n in ns[1:]:
            up[root(n)] = root(ns[0])
    done = set()
    for n in names:
        g = rigid_group(doc, n)
        if g is not None and g["name"] not in done:
            done.add(g["name"]); join(S.members(doc, g["name"]))
    for s in doc.get(FT_KEY, []):
        join(s["parts"])
    out = {}
    for n in names:
        out.setdefault(root(n), []).append(n)
    return [v for v in out.values() if len(v) > 1]


def unit_of(doc, part_name):
    return next((u for u in units(doc) if part_name in u), None)


def unit_name(u):
    return UNIT + "|".join(u)


def _ft_names(doc):
    return {n for s in doc.get(FT_KEY, []) for n in s["parts"]}


def inner_mates(doc):
    """함께 고정 묶음 안끼리 걸린 구속 번호(풀 때 건너뜀)."""
    out = []
    for k, m in enumerate(doc.get("mates", [])):
        if m["type"] == "fix":
            continue
        s = set_of(doc, m.get("move"))
        if s is not None and m.get("base") in s["parts"]:
            out.append(k)
    return out


def _same(a, b):
    return all(abs(float(a.get(k, 0.0) or 0.0) - float(b.get(k, 0.0) or 0.0)) < 1e-9 for k in ("x", "y", "z", "rx", "ry", "rz"))


def _ix(doc, name):
    return next(i for i, p in enumerate(doc["parts"]) if p["name"] == name)


def solve_units(doc, built, env, solve_one):
    """덩어리가 있으면: 한 번 풀고 → 밖 구속에 끌린 부품의 움직임을 덩어리 전체에(풀기 전 자리 기준) → 다시(최대 3번).
    함께 고정 안끼리 구속은 건너뛰고, 안에서만 움직였으면(밖에서 끈 것 없음) 함께 고정 덩어리는 제자리로."""
    S = _sub(); us = units(doc)
    if not us:
        return solve_one(doc, built, env)
    mates = doc.get("mates", []); ftn = _ft_names(doc)
    skip = [k for k in inner_mates(doc) if not mates[k].get("broken")]
    for k in skip:
        mates[k]["broken"] = SKIP_WHY
    try:
        errs = {}
        for _ in range(3):
            before = {p["name"]: copy.deepcopy(p["placement"]) for p in doc["parts"]}
            errs = solve_one(doc, built, env)
            changed = False
            for u in us:
                ns = set(u)
                fixed = any(m["type"] == "fix" and m.get("move") in ns for m in mates)
                drivers = [m["move"] for k, m in enumerate(mates) if m["type"] != "fix" and m.get("move") in ns and m.get("base") not in ns
                           and k not in errs]
                d = next((n for n in drivers if not _same(before[n], doc["parts"][_ix(doc, n)]["placement"])), None)
                if d is None:
                    if ns & ftn:   # 함께 고정: 안에서만 움직였으면 되돌림
                        for n in ns:
                            if not _same(before[n], doc["parts"][_ix(doc, n)]["placement"]):
                                doc["parts"][_ix(doc, n)]["placement"] = before[n]
                    continue
                if fixed:
                    for n in ns:
                        doc["parts"][_ix(doc, n)]["placement"] = before[n]
                    for k, m in enumerate(mates):
                        if m.get("move") in ns and m.get("base") not in ns and m["type"] != "fix":
                            errs[k] = "덩어리(하위 조립 · 함께 고정)가 고정이라 움직일 수 없습니다"
                    continue
                R, t = S._delta(before[d], doc["parts"][_ix(doc, d)]["placement"])
                for n in ns:
                    if n != d:
                        doc["parts"][_ix(doc, n)]["placement"] = M.rigid(before[n], R, shift=t)
                changed = True
            if not changed:
                break
    finally:
        for k in skip:
            mates[k].pop("broken", None)
    for k in skip:
        errs.pop(k, None)
    return errs


def carry(doc, name, old, new, before=None, skip=()):
    """부품 name 이 old → new 로 움직였을 때 같은 덩어리 나머지도 같은 만큼."""
    u = unit_of(doc, name)
    if u is None:
        return []
    R, t = _sub()._delta(old, new); moved = []
    for p in doc["parts"]:
        n = p["name"]
        if n == name or n in skip or n not in u:
            continue
        p["placement"] = M.rigid((before or {}).get(n, p["placement"]), R, shift=t)
        moved.append(n)
    return moved


# ───────── 붙이기 ─────────
def install_engine():
    """hutia_assembly · hutia_asm_sub 를 감싼다(여러 번 불러도 한 번만)."""
    import hutia_assembly as A
    S = _sub()
    if getattr(A, "_flex_on", False):
        return
    A._flex_on = True
    rename0, drop0, members0 = A.rename_part, A.drop_part, S.members

    def solve(doc, built, env=None):
        if doc.get("groups") or doc.get(FT_KEY):
            return solve_units(doc, built, env, A._solve_one)
        return A._solve_one(doc, built, env)

    def rename_part(doc, old, new):
        rename0(doc, old, new); _rename(doc, old, new)

    def drop_part(doc, name):
        r = drop0(doc, name); _drop(doc, name); return r

    def top_group(doc, part_name):
        u = unit_of(doc, part_name)
        if not u:
            return None
        g = rigid_group(doc, part_name)   # 덩어리가 하위 조립 하나 그대로면 그 하위 조립(예전과 같은 이름)
        if g is not None and set(members0(doc, g["name"])) == set(u):
            return g
        return {"name": unit_name(u), "parts": list(u), "parent": None}

    def members(doc, name):
        if isinstance(name, str) and name.startswith(UNIT):
            return name[len(UNIT):].split("|")
        return members0(doc, name)

    def solve_groups(doc, built, env, solve_one):
        return solve_units(doc, built, env, solve_one)
    A.solve, A.rename_part, A.drop_part = solve, rename_part, drop_part
    S.top_group, S.members, S.carry, S.solve_groups = top_group, members, carry, solve_groups


def install(app=None):
    install_engine()
    if app is None:
        return None
    panel = getattr(app, "asm_panel", None)
    if panel is None:
        return None
    import hutia_asm_flex_ui as FU
    return FU.install(panel)
