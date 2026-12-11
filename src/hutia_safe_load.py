"""hutia_safe_load — 파일을 읽다가 코드가 돌지 않게 막는 덧씌우기 (주철민 2026-12-11, 준보 님 「2번 보안 구멍 막기」)

왜:
  1) hutia_step_cache 는 manifest.pkl · report.pkl 을 pickle.load 로 읽는다. pickle 은 읽는 순간 아무 함수나
     부를 수 있다. 캐시는 이 PC 로컬에 없으면 「STEP 옆 .hutia_cache/stepasm/」 도 뒤진다 —
     공유 폴더 STEP 옆에 누가 manifest.pkl 하나를 심어 두면(열쇠는 경로 · 크기 · 고친 때라 밖에서 계산된다)
     동료가 그 조립을 여는 순간 그 PC 에서 코드가 돈다.
  2) hutia_library_common · hutia_library_juicer 의 _num 은 eval(식, {"__builtins__": {}}) 이다.
     builtins 를 비워도 ().__class__.__base__.__subclasses__() 로 빠져나갈 수 있다. 지금은 틀 안 고정 식만
     들어가지만 틀이 파일로 저장 · 공유되기 시작하면(블렌더식 틀 등) 구멍이 된다.

무엇을(남의 파일은 고치지 않는다 — install() 이 바꿔 끼우기만, 되돌리기 uninstall()):
  - SafeUnpickler: dict · list · tuple · set · str · 수 · None · bool · bytes 만 받는다. 클래스 · 함수가 나오면
    UnpicklingError → hutia_step_cache 가 원래대로 「캐시 없음」으로 보고 STEP 을 새로 읽는다(기능은 그대로).
  - 캐시 읽기는 이 PC 로컬 자리만. STEP 옆 캐시는 HUTIA_STEP_CACHE_SHARED=1 일 때만 본다(쓰기 자리는 그대로).
  - _num 을 hutia_model.safe_eval(사칙 · 괄호 · math 함수 · 이름만, eval 안 씀)로 바꾼다.
  - scan_cache(): 이미 있는 캐시 중 안전 검사에 걸리는 파일 목록(지우지는 않는다).

붙이는 줄(hutia_step_cache.install 과 라이브러리 import 뒤 아무 데나):
  try: import hutia_safe_load; hutia_safe_load.install(self)
  except Exception as e: print("안전 읽기를 못 붙임:", e)
"""
from __future__ import annotations

import io
import os
import pickle

_ORIG = {}
_OK_BUILTINS = {"dict", "list", "tuple", "set", "frozenset", "str", "bytes", "bytearray",
                "int", "float", "complex", "bool", "NoneType"}


class SafeUnpickler(pickle.Unpickler):
    """기본 자료형만 되살린다. 클래스 · 함수 이름이 나오면 거절."""

    def find_class(self, module, name):
        if module in ("builtins", "__builtin__") and name in _OK_BUILTINS:
            import builtins
            return getattr(builtins, name)
        raise pickle.UnpicklingError(f"안전하지 않은 캐시: {module}.{name} 을 부르려 함")


def safe_load(f):
    return SafeUnpickler(f).load()


def safe_loads(b):
    return SafeUnpickler(io.BytesIO(b)).load()


class _PickleShim:
    """hutia_step_cache 의 pickle 자리에 끼운다. 쓰기(dump)는 원래 것, 읽기만 안전하게."""
    load = staticmethod(safe_load)
    loads = staticmethod(safe_loads)
    dump = staticmethod(pickle.dump)
    dumps = staticmethod(pickle.dumps)
    UnpicklingError = pickle.UnpicklingError
    HIGHEST_PROTOCOL = pickle.HIGHEST_PROTOCOL

    def __getattr__(self, k):
        return getattr(pickle, k)


# ───────── STEP 캐시 ─────────
def _patch_step_cache():
    try:
        import hutia_step_cache as SC
    except ImportError:
        return False
    if "sc_pickle" in _ORIG:
        return True
    _ORIG["sc_pickle"] = SC.pickle
    _ORIG["sc_cache_dir"] = SC.cache_dir
    SC.pickle = _PickleShim()
    orig_cache_dir = SC.cache_dir

    def cache_dir(path, create=False):
        if create or os.environ.get("HUTIA_STEP_CACHE_SHARED") == "1":
            return orig_cache_dir(path, create)
        # 읽기: 이 PC 로컬 자리(첫 자리)만
        stem = os.path.splitext(os.path.basename(path))[0]
        root = next(SC._roots(path))
        d = os.path.join(root, f"{stem}.{SC._key(path)}")
        return d if os.path.exists(os.path.join(d, "manifest.pkl")) else None

    SC.cache_dir = cache_dir
    return True


# ───────── 라이브러리 식 ─────────
_LIB_MODS = ("hutia_library_common", "hutia_library_juicer")


def _safe_num_for(mod):
    import math
    from hutia_model import safe_eval
    fns = {k: getattr(math, k) for k in ("sin", "cos", "tan", "sqrt", "radians", "pi")}

    def _num(e):
        if not isinstance(e, str):
            return float(e)
        env = {k: v for k, v in mod._D.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
        env.setdefault("pi", fns["pi"])
        return float(safe_eval(e, env))
    return _num


def _patch_library():
    import importlib
    done = []
    for name in _LIB_MODS:
        try:
            mod = importlib.import_module(name)
        except ImportError:
            continue
        if ("num", name) in _ORIG or not hasattr(mod, "_num"):
            continue
        _ORIG[("num", name)] = mod._num
        mod._num = _safe_num_for(mod)
        done.append(name)
    return done


# ───────── 붙이기 · 떼기 ─────────
def install(app=None):
    out = {"step_cache": _patch_step_cache(), "library": _patch_library()}
    if app is not None:
        try:
            app.statusBar().showMessage("안전 읽기 켜짐(캐시 pickle · 틀 식)", 3000)
        except Exception:
            pass
    return out


def uninstall():
    import importlib
    import sys
    if "sc_pickle" in _ORIG and "hutia_step_cache" in sys.modules:
        SC = sys.modules["hutia_step_cache"]
        SC.pickle = _ORIG.pop("sc_pickle")
        SC.cache_dir = _ORIG.pop("sc_cache_dir")
    for name in _LIB_MODS:
        f = _ORIG.pop(("num", name), None)
        if f is not None:
            importlib.import_module(name)._num = f


def scan_cache(base=None):
    """로컬 STEP 캐시의 pickle 을 안전 검사한다 → [(파일, 까닭)]. 지우지는 않는다."""
    base = base or os.environ.get("HUTIA_STEP_CACHE") or os.path.join(
        os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "hutia_cache", "stepasm")
    bad = []
    for root, _, files in os.walk(base):
        for fn in files:
            if fn.endswith(".pkl"):
                p = os.path.join(root, fn)
                try:
                    with open(p, "rb") as f:
                        safe_load(f)
                except Exception as e:
                    bad.append((p, str(e)))
    return bad
