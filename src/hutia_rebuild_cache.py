# 휴티아 다시 만들기 캐시 — 카티아처럼 「바뀐 단계부터만」 다시 만든다.
# hutia_model.rebuild 를 고치지 않고, install() 로 같은 일을 하는 캐시판을 끼운다(uninstall() 로 원래대로).
#
# 방식: 피처마다 그 뒤의 (입체, ctx 얕은 사본 — 각 dict 복사, errors 사본) 을 저장한다.
#   키 = 해시 사슬: k0 = H(세대 표식 · 판금 기록 · 그것이 쓰는 파라미터 값 · base_dir)
#                   k(i) = H(k(i-1) · 피처 i 의 json(정렬, "_" 로 시작하는 키 뺌) · 그 피처가 쓰는 파라미터 값 · STEP 파일 표식)
#   다시 만들 때 가장 긴 일치 앞부분의 스냅샷에서 이어 간다. upto · before 의미는 원래와 같다.
#   「쓰는 파라미터 값」 = 피처 글 안에 나오는 이름 중 파라미터 표에 있는 것만 → 표 값을 바꾸면 그 이름을 쓰는 첫 피처부터 다시.
# 캐시를 안 쓰는 경우(원래 함수로 그대로): 멀티바디 · 공개 이름(pub)을 쓰는 부품(다른 부품 입체에 기대므로),
#   곡면 입체(gsd_body — 바깥 곡면 묶음에 기댐), 키를 만들 수 없는 기록.
# 세대 표식: M._apply · M._tool · M.get_plane · M.resolve · M.resolve_sheet 의 정체와 FEATURES 수.
#   다른 모듈이 나중에 작업 종류를 더해 끼우면 옛 결과(「모르는 작업」 오류 등)를 다시 쓰지 않는다.
# 피처 글 밖의 값에 기대는 피처(예: 수축 보정 → 부품 재질 · 재질표 수축률)는 KEY_EXTRA[종류] = fn(f, part, env) → 글 로
#   그 값을 키에 더한다. 안 더하면 재질만 바꿨을 때 옛 입체를 다시 쓴다(박철중 2026-12-11).
import hashlib, json, os, re, sys, threading
from collections import OrderedDict

import hutia_model as M

MAX_STEPS = 300          # LRU 크기(스냅샷 개수). 입체는 참조만 들고 있으므로 가볍지만 옛 판 입체가 메모리에 남는다
ENABLED = True
NOCACHE_TYPES = {"gsd_body"}
KEY_EXTRA = {}           # 피처 종류 → fn(f, part, env) → str (위 설명)
STATS = {"hit": 0, "miss": 0, "applied": 0, "reused": 0, "bypass": 0}

_cache = OrderedDict()   # 키 → (solid, ctx 스냅샷, errors 사본)
_lock = threading.RLock()
_core = None             # hutia_model 원래 rebuild
_patched = []            # [(모듈/객체, 속성 이름, 원래 값)]
_TOK = re.compile(r"[^\W\d]\w*")


# ───────── 키 ─────────
def _dump(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, default=repr, separators=(",", ":"))


def _h(*parts):
    m = hashlib.sha1()
    for p in parts:
        m.update(p.encode("utf-8", "surrogatepass"))
        m.update(b"\x00")
    return m.hexdigest()


def _env_used(text, env):
    if not env:
        return "{}"
    names = set(_TOK.findall(text))
    return _dump({k: env[k] for k in env if k in names})


def _step_stamp(f, env, base_dir):
    if f.get("type") != "step":
        return ""
    try:
        p = M.safe_path(M.resolve(f["params"].get("path", ""), env), base_dir)
        st = os.stat(p)
        return f"{p}|{st.st_size}|{st.st_mtime_ns}"
    except Exception as e:
        return "err:" + repr(e)


def _gen():
    return repr((id(M._apply), id(getattr(M, "_tool", None)), id(M.get_plane), id(M.resolve),
                 id(M.resolve_sheet), len(M.FEATURES)))


def _base_key(part, env, base_dir):
    sj = _dump(part.get("sheet")) if part.get("sheet") else ""
    return _h("base", _gen(), sj, _env_used(sj, env), repr(base_dir))


def _extra(f, part, env):
    fn = KEY_EXTRA.get(f.get("type"))
    if fn is None:
        return ""
    try:
        return str(fn(f, part or {}, env))
    except Exception as e:
        return "err:" + repr(e)


def _feat_key(prev, f, env, base_dir, part=None):
    fj = _dump({k: v for k, v in f.items() if not str(k).startswith("_")})
    return _h(prev, fj, _env_used(fj, env), _step_stamp(f, env, base_dir), _extra(f, part, env))


def _bypass(part):
    if any(f.get("type") in NOCACHE_TYPES for f in part.get("features", [])):
        return True
    mb = sys.modules.get("hutia_multibody")
    if mb is not None:
        try:
            if mb.is_multi(part):
                return True
        except Exception:
            return True
    s = _dump(part.get("features", []))
    return "pub:" in s or '"@' in s or "={" in s or '"pub"' in s


# ───────── 스냅샷 ─────────
def _snap(ctx):
    return {k: (dict(v) if isinstance(v, dict) else v) for k, v in ctx.items() if k != "env"}


def _restore(snap, env, base_dir):
    ctx = {k: (dict(v) if isinstance(v, dict) else v) for k, v in snap.items()}
    ctx["env"] = env or {}
    ctx["base_dir"] = base_dir
    return ctx


def _put(key, solid, ctx, errors):
    with _lock:
        _cache[key] = (solid, _snap(ctx), dict(errors))
        _cache.move_to_end(key)
        while len(_cache) > MAX_STEPS:
            _cache.popitem(last=False)


def clear():
    with _lock:
        _cache.clear()
    for k in STATS:
        STATS[k] = 0


def size():
    return len(_cache)


# ───────── 다시 만들기(캐시판) ─────────
def rebuild(part, upto=None, env=None, before=False, base_dir=None):
    """hutia_model.rebuild 와 같은 일 · 같은 결과. 바뀐 피처부터만 다시 만든다."""
    if not ENABLED or _core is None or _bypass(part):
        STATS["bypass"] += 1
        return (_core or M.rebuild)(part, upto=upto, env=env, before=before, base_dir=base_dir)
    envd = env or {}
    seq = []
    for f in part["features"]:
        if before and upto and f["id"] == upto:
            break
        seq.append(f)
        if upto and f["id"] == upto:
            break
    try:
        keys = [_base_key(part, envd, base_dir)]
        for f in seq:
            keys.append(_feat_key(keys[-1], f, envd, base_dir, part))
    except Exception:
        STATS["bypass"] += 1
        return _core(part, upto=upto, env=env, before=before, base_dir=base_dir)

    start, hit = None, None
    with _lock:
        for i in range(len(keys) - 1, -1, -1):
            hit = _cache.get(keys[i])
            if hit is not None:
                _cache.move_to_end(keys[i])
                start = i
                break
    if start is None:
        STATS["miss"] += 1
        solid, errors = None, {}
        ctx = {"env": envd, "tools": {}, "ops": {}, "sketches": {}, "planes": {}, "base_dir": base_dir}
        if part.get("sheet"):
            try:
                import hutia_sheetmetal as S
                solid = S.folded(M.resolve_sheet(part["sheet"], ctx["env"]))
            except Exception as e:
                errors["sheet"] = f"판금: {e}"
        _put(keys[0], solid, ctx, errors)
        start, prev = 0, keys[0]
    else:
        STATS["hit"] += 1
        solid, snap, errs = hit
        ctx, errors, prev = _restore(snap, env, base_dir), dict(errs), keys[start]
    STATS["reused"] += start

    for f in seq[start:]:
        if not f.get("suppressed"):
            STATS["applied"] += 1
            try:
                new, tool = M._apply(solid, f, ctx)
                if M.FEATURES[f["type"]][2] is not None and (new is None or not new.vals() or M._empty(new, f["type"])):
                    raise RuntimeError("결과 입체가 비었습니다")
                solid = new
                if tool is not None:
                    ctx["tools"][f["id"]] = tool
                    ctx["ops"].setdefault(f["id"], f.get("op", "union"))
            except Exception as e:
                errors[f["id"]] = str(e) or type(e).__name__
        try:  # 적용 중 기록이 바뀌었을 수 있다(스케치 이름 치수 맞추기) → 바뀐 뒤 모양으로 저장
            prev = _feat_key(prev, f, envd, base_dir, part)
        except Exception:
            break
        _put(prev, solid, ctx, errors)

    part["_warn"] = ctx.get("warn", {})
    part["_ctx"] = M._Ctx(ctx)
    return solid, errors, ctx["tools"]


# ───────── 끼우기 · 빼기 ─────────
def _find_core():
    cands = [M.rebuild] + [getattr(m, "_orig_rebuild", None) for m in list(sys.modules.values()) if m is not None]
    for c in cands:
        if callable(c) and getattr(c, "__module__", "") == "hutia_model" and getattr(c, "__name__", "") == "rebuild":
            return c
    return None


def install():
    """M.rebuild(그리고 원래 함수를 따로 들고 있는 곳: hutia_multibody._orig_rebuild,
    `from hutia_model import rebuild` 로 가져간 이름)을 캐시판으로 바꾼다. 이미 끼웠으면 그대로."""
    global _core
    if _patched:
        return True
    core = _find_core()
    if core is None:
        return False
    _core = core
    for mod in list(sys.modules.values()):
        if mod is None or mod is sys.modules.get(__name__):
            continue
        try:
            items = list(vars(mod).items())
        except TypeError:
            continue
        for name, val in items:
            if val is core:
                _patched.append((mod, name, core))
                setattr(mod, name, rebuild)
    return True


def uninstall():
    """끼운 곳을 원래 함수로 되돌린다. 끼운 뒤에 캐시판을 가져간 모듈(예: 나중에 import 된 hutia_multibody._orig_rebuild)도."""
    _patched.clear()
    if _core is not None:
        for mod in list(sys.modules.values()):
            if mod is None or mod is sys.modules.get(__name__):
                continue
            try:
                items = list(vars(mod).items())
            except TypeError:
                continue
            for name, val in items:
                if val is rebuild:
                    setattr(mod, name, _core)
    clear()


def installed():
    return bool(_patched)
