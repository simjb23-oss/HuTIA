"""selftest_safe_load — hutia_safe_load 시험 (주철민 2026-12-11)
돌리기: engine/venv/Scripts/python.exe -I -X utf8 selftest_safe_load.py <hu-cad/src 경로>
"""
import os
import pickle
import runpy
import shutil
import sys
import tempfile

SRC = sys.argv[1] if len(sys.argv) > 1 else r"C:\hutia_run\hu-cad\src"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, SRC]
os.chdir(SRC)

import hutia_safe_load as S

ok = fail = 0


def check(name, cond, extra=""):
    global ok, fail
    if cond:
        ok += 1
        print("  OK  ", name)
    else:
        fail += 1
        print("  실패", name, extra)


TMP = tempfile.mkdtemp(prefix="safe_load_")
MARK = os.path.join(TMP, "pwned.txt")


class Evil:
    def __reduce__(self):
        return (open, (MARK, "w"))      # 읽는 순간 파일이 생기면 코드가 돈 것


# 1. 나쁜 pickle 은 거절, 표시 파일이 안 생긴다
evil = pickle.dumps({"ver": "stepasm-1", "x": Evil()})
try:
    S.safe_loads(evil)
    check("나쁜 pickle 거절", False)
except pickle.UnpicklingError:
    check("나쁜 pickle 거절", True)
check("나쁜 pickle 이 코드를 못 돌림", not os.path.exists(MARK))
for mod, nm in (("os", "system"), ("subprocess", "Popen"), ("builtins", "eval"), ("builtins", "getattr"), ("nt", "system")):
    try:
        S.SafeUnpickler.find_class(S.SafeUnpickler(open(os.devnull, "rb")), mod, nm)
        check(f"{mod}.{nm} 거절", False)
    except pickle.UnpicklingError:
        check(f"{mod}.{nm} 거절", True)

# 2. 정상 캐시 모양은 그대로 읽힌다
good = {"ver": "stepasm-1", "src": "C:/a.stp", "warnings": ["w"], "read_seconds": 1.5, "made": "2026",
        "parts": [{"name": "축", "file": "p0000.bbrep", "pl": {"pos": (1.0, 2.0, 3.0), "rot": [0, 0, 1, 0], "n": None}}],
        "s": {1, 2}, "b": b"x", "t": True}
for proto in range(4, pickle.HIGHEST_PROTOCOL + 1):   # 캐시는 기본(5)으로 쓴다
    check(f"정상 manifest 그대로(프로토콜 {proto})", S.safe_loads(pickle.dumps(good, protocol=proto)) == good)

# 3. STEP 캐시 덧씌우기 — 공유 자리 캐시는 안 읽고, 로컬 캐시는 읽는다
import hutia_step_cache as SC
os.environ["HUTIA_STEP_CACHE"] = os.path.join(TMP, "local")
step = os.path.join(TMP, "share", "asm.stp")
os.makedirs(os.path.dirname(step))
open(step, "w").write("ISO-10303-21;\nEND-ISO-10303-21;\n")
shared_root = os.path.join(TMP, "share", ".hutia_cache", "stepasm")
name = f"asm.{SC._key(step)}"
os.makedirs(os.path.join(shared_root, name))
with open(os.path.join(shared_root, name, "manifest.pkl"), "wb") as f:
    f.write(evil)
check("덧씌우기 전엔 공유 자리 캐시를 찾음(구멍 확인)", SC.cache_dir(step) == os.path.join(shared_root, name))
r = S.install()
check("install: STEP 캐시", r["step_cache"] is True)
check("install: 라이브러리 2개", sorted(r["library"]) == ["hutia_library_common", "hutia_library_juicer"], r)
check("공유 자리 캐시는 안 봄", SC.cache_dir(step) is None)
os.environ["HUTIA_STEP_CACHE_SHARED"] = "1"
d = SC.cache_dir(step)
check("HUTIA_STEP_CACHE_SHARED=1 이면 봄", d == os.path.join(shared_root, name))
try:
    SC._load_manifest(d)
    check("공유 캐시를 봐도 나쁜 pickle 은 거절", False)
except pickle.UnpicklingError:
    check("공유 캐시를 봐도 나쁜 pickle 은 거절", True)
check("여전히 코드 안 돎", not os.path.exists(MARK))
del os.environ["HUTIA_STEP_CACHE_SHARED"]
local = next(SC._roots(step))
os.makedirs(os.path.join(local, name))
with open(os.path.join(local, name, "manifest.pkl"), "wb") as f:
    pickle.dump(good, f)
check("로컬 캐시는 읽음", SC.cache_dir(step) == os.path.join(local, name))
check("쓰기 자리(create=True)는 그대로", SC.cache_dir(step, create=True) == os.path.join(local, name))
check("scan_cache: 정상만 있으면 빈 목록", S.scan_cache(os.path.join(TMP, "local")) == [])
check("scan_cache: 나쁜 것 찾음", len(S.scan_cache(shared_root)) == 1)

# 4. 라이브러리 식 — 빠져나가기 식은 막히고 보통 식은 같은 값
import hutia_library_common as LC
import hutia_library_juicer as LJ
for mod in (LC, LJ):
    try:
        mod._num("=().__class__.__base__.__subclasses__()")
        check(f"{mod.__name__}: 빠져나가기 식 막음", False)
    except Exception:
        check(f"{mod.__name__}: 빠져나가기 식 막음", True)
    try:
        mod._num("=__import__('os').system('echo x')")
        check(f"{mod.__name__}: __import__ 막음", False)
    except Exception:
        check(f"{mod.__name__}: __import__ 막음", True)
    check(f"{mod.__name__}: 보통 식", abs(mod._num("=2*(3+4)/7 + sqrt(16) + max(1,2)") - 8.0) < 1e-9)
    check(f"{mod.__name__}: 수는 그대로", mod._num(5) == 5.0)

# 5. 덧씌운 채로 원래 시험이 다 통과하는지(시험마다 따로 프로세스)
import subprocess
for t in ("selftest_library_common.py", "selftest_library_juicer.py", "selftest_library.py", "selftest_step_cache.py"):
    if not os.path.exists(os.path.join(SRC, t)):
        continue
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", os.path.join(HERE, "run_with_patch.py"), SRC, t],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    check(f"덧씌운 채 {t}", r.returncode == 0, r.stdout[-400:] + r.stderr[-400:])

S.uninstall()
check("uninstall: 되돌림", SC.pickle is pickle and LC._num is not None)
shutil.rmtree(TMP, ignore_errors=True)
print(f"\nselftest_safe_load {ok}/{ok + fail}")
sys.exit(1 if fail else 0)
