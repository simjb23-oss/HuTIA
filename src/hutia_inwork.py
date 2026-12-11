# 휴티아 작업 개체 정의 · 순서 바꾸기(Define In Work Object · Reorder) — 주철민 2026-12-11 (곽두팔 「기능 채우기」 주철민 ④)
#   작업 개체(in work object): 트리 중간 작업을 「작업 개체」로 정하면 다시 만들기가 그 작업까지만 모양을 만들고(뒤 작업은 회색 · 건너뜀),
#     새로 만드는 작업은 맨 끝이 아니라 그 바로 뒤에 끼워지고 새 작업이 작업 개체가 된다(카티아와 같다). 끝으로 돌리면 모두 다시 만든다.
#     부품 part["in_work"] = 작업 id(저장됨). 그 뒤 작업에는 f["after_work"] = True 표식(저장 · 캐시 열쇠에 들어감).
#   순서 바꾸기: move(part, fid, 새 자리) · move_after · move_before · move_up · move_down — 앞 작업을 쓰는 작업(스케치 · 패턴 대상 · 단면 …)보다
#     앞으로 못 가게 막고(ValueError, 사람 말 까닭), 바꾼 뒤 다시 만들어 오류가 늘면 되돌리는 try_move 도 있다.
# 붙이기: hutia_model 다음에 `import hutia_inwork` 한 줄(앱 트리의 오른쪽 단추 메뉴 연결은 앱 몫 — 아래 함수만 부르면 된다).
import hutia_model as M

SKIP_MSG = "작업 개체 뒤 — 아직 만들지 않음"


# ───────── 기대는 작업(앞 작업 id 참조) ─────────
def _ids_in(v, ids, out):
    if isinstance(v, str):
        if v in ids:
            out.add(v)
    elif isinstance(v, dict):
        for x in v.values():
            _ids_in(x, ids, out)
    elif isinstance(v, (list, tuple)):
        for x in v:
            _ids_in(x, ids, out)
    return out


def deps(part):
    """{작업 id: 그 작업이 쓰는 다른 작업 id 집합} — params 안에 작업 id 글자가 그대로 든 곳(스케치 · 대상 · 단면 · 경로 · 기준면 …)."""
    ids = {f["id"] for f in part["features"]}
    return {f["id"]: _ids_in(f.get("params", {}), ids - {f["id"]}, set()) for f in part["features"]}


def users(part, fid):
    """fid 를 쓰는 작업 id 목록."""
    return [k for k, v in deps(part).items() if fid in v]


def _index(part, fid):
    for i, f in enumerate(part["features"]):
        if f["id"] == fid:
            return i
    raise ValueError(f"작업을 찾지 못했습니다: {fid}")


def _name(part, fid):
    return part["features"][_index(part, fid)].get("name", fid)


def check_order(part, order=None):
    """순서(작업 id 목록)가 맞는지 — [(작업 이름, 앞에 있어야 할 작업 이름)] 어긋난 것."""
    order = order or [f["id"] for f in part["features"]]
    pos = {k: i for i, k in enumerate(order)}
    bad = []
    for k, need in deps(part).items():
        for d in need:
            if pos[d] > pos[k]:
                bad.append((_name(part, k), _name(part, d)))
    return bad


# ───────── 순서 바꾸기 ─────────
def move(part, fid, new_index):
    """fid 를 new_index 자리로(0 = 맨 앞). 기대는 순서가 깨지면 ValueError(까닭) — 문서는 그대로."""
    fs = part["features"]
    i = _index(part, fid)
    new_index = max(0, min(int(new_index), len(fs) - 1))
    if i == new_index:
        return part
    order = [f["id"] for f in fs]
    order.insert(new_index, order.pop(i))
    bad = check_order(part, order)
    if bad:
        a, b = bad[0]
        raise ValueError(f"「{a}」 는 「{b}」 를 쓰므로 그 앞으로 갈 수 없습니다")
    f = fs.pop(i); fs.insert(new_index, f)
    _flag(part)
    return part


def move_after(part, fid, target):
    i, j = _index(part, fid), _index(part, target)
    return move(part, fid, j if i < j else j + 1)


def move_before(part, fid, target):
    i, j = _index(part, fid), _index(part, target)
    return move(part, fid, j - 1 if i < j else j)


def move_up(part, fid):
    return move(part, fid, _index(part, fid) - 1)


def move_down(part, fid):
    return move(part, fid, _index(part, fid) + 1)


def try_move(part, fid, new_index, env=None):
    """옮겨 보고 다시 만들어 오류가 늘면 되돌린다. 돌려줌: (옮겼나, 글)."""
    before = [f["id"] for f in part["features"]]
    e0 = set(M.rebuild(part, env=env)[1])
    try:
        move(part, fid, new_index)
    except ValueError as e:
        return False, str(e)
    s, e1, _ = M.rebuild(part, env=env)
    new = set(e1) - e0 - {k for k, v in e1.items() if v == SKIP_MSG}
    if new:
        part["features"].sort(key=lambda f: before.index(f["id"])); _flag(part)
        M.rebuild(part, env=env)
        return False, "옮기면 「" + "」, 「".join(_name(part, k) for k in new) + "」 에 오류가 나서 되돌렸습니다: " + e1[sorted(new)[0]]
    return True, f"「{_name(part, fid)}」 를 {new_index + 1}번째로 옮겼습니다"


# ───────── 작업 개체 ─────────
def _flag(part):
    """작업 개체 뒤 작업에 after_work 표식을 맞춘다."""
    w = part.get("in_work")
    if w and not any(f["id"] == w for f in part["features"]):
        part.pop("in_work", None); w = None
    after = False
    for f in part["features"]:
        if after:
            f["after_work"] = True
        else:
            f.pop("after_work", None)
        if w and f["id"] == w:
            after = True
    if w and part["features"] and part["features"][-1]["id"] == w:   # 맨 끝이면 정하지 않은 것과 같다
        part.pop("in_work", None)


def define_in_work(part, fid=None):
    """fid 를 작업 개체로(None 이면 풂 = 맨 끝까지 만든다)."""
    if fid is None:
        part.pop("in_work", None)
    else:
        _index(part, fid)
        part["in_work"] = fid
    _flag(part)
    return part


def in_work(part):
    """지금 작업 개체 id(정하지 않았으면 맨 끝 작업 id, 작업이 없으면 None)."""
    if part.get("in_work"):
        return part["in_work"]
    return part["features"][-1]["id"] if part["features"] else None


def skipped(part):
    """작업 개체 뒤라서 건너뛰는 작업 id 들."""
    return [f["id"] for f in part["features"] if f.get("after_work")]


# ───────── hutia_model 에 끼우기 ─────────
def install():
    if getattr(M.new_feature, "_inwork", False):
        return
    old_new, old_apply = M.new_feature, M._apply

    def new_feature(part, ftype, **over):
        w = part.get("in_work")
        f = old_new(part, ftype, **over)
        if w and ftype != "asmcut" and any(g["id"] == w for g in part["features"]):   # 조립 피처는 늘 맨 끝
            fs = part["features"]; fs.remove(f)
            fs.insert(_index(part, w) + 1, f)
            part["in_work"] = f["id"]
            _flag(part)
        return f
    new_feature._inwork = True

    def _apply(solid, f, ctx):
        if f.get("after_work"):
            if solid is None and M.FEATURES.get(f["type"], ("", {}, None))[2] is not None:
                raise RuntimeError(SKIP_MSG)
            return solid, None
        return old_apply(solid, f, ctx)
    M.new_feature = new_feature
    M._apply = _apply


install()
