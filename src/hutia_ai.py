# 휴티아 AI 다리 — 사람이 자유롭게 쓴 말 한 줄 → T.command 명령 여러 줄 (주철민)
# 2026-12-11 강명식: _vocab 이 파라미터 이름표 낱말도 받는다(이름표로 부른 명령을 「엉뚱한 말」로 거르지 않게).
# 「드럼을 좀 크게 하고 배수 구멍은 늘려 줘」 → ["드럼 몸통 지름 130으로", "배수 구멍 8개"]
#   build_prompt(doc, 말)   모델에게 줄 글(주소 목록 · 명령 문법 · 답 형식)
#   ask_model(prompt)       모델 부르기 — 아직 비워 둠(API 키 · 모델은 준보 님께 여쭌 뒤). 시험은 가짜 함수를 넘긴다
#   parse_answer(답)        모델 답(JSON) → 명령 목록
#   check_plan(doc, 답)     문서 사본에 하나씩 돌려 보고 못 찾는 주소 · 숫자 없음 · 범위 밖을 거른다
#   run_plan(doc, 계획)     거른 명령만 실제 문서에 — 중간에 실패하면 처음으로 되돌린다
# 네트워크는 ask_model 하나만(Anthropic Messages API, 표준 urllib). 키는 환경 변수 ANTHROPIC_API_KEY 에서만 읽고 어디에도 남기지 않는다. 파일 쓰기 없음.
# 키가 없으면 이 PC 의 Claude Code CLI 로그인(claude.ai 구독)으로 묻는다 — cli_status() · cli_login() · ask_cli() (곽두팔).
#   도구 · MCP · 설정 파일 · 세션 저장을 모두 끈 채 글만 주고받는다(claude -p --tools ""). 로그인 정보는 CLI 가 가지고 휴티아는 보지 않는다.
#   HUTIA_AI_BACKEND=api|cli 로 한쪽만 쓰게 할 수 있다.
import re, json, copy, math, os, socket, datetime, urllib.request, urllib.error, shutil, subprocess, tempfile

import hutia_model as M
import hutia_tags as T

MAX_COMMANDS = 20
MAX_COUNT = 1000
# 0 이하가 될 수 있는 치수(위치 · 각 · 구배 · 간격). 나머지(두께 · 지름 · 높이 · 피치 · 개수 …)는 0 보다 커야 한다
SIGNED_DIMS = {"x", "y", "z", "start", "angle", "draft", "dx", "dy", "offset"}
SIGNED_CONS = {"x", "y", "angle"}
ZERO_OK = {"gussets", "root_r", "top_r", "phase"}   # 0 이 「없음」인 치수(거싯 0개 · 뿌리 R 0) — 0 은 되고 음수만 거른다   # 스케치 이름 치수 중 부호가 있는 구속

GRAMMAR = """명령 한 줄 = 「고칠 곳 + 값」. 고칠 곳은 아래 주소 목록의 말을 띄어 쓴 것(예: 주소 「드럼/벽.두께」 → 「드럼 벽 두께」, 「파라미터/D」 → 「D」).
값 쓰는 법:
  4로 · 130으로        그 값으로
  8개                  개수
  +2 · -5              지금 값에 더하기 · 빼기
  2배 · 0.5배          지금 값에 곱하기
  30도                 각도
한 줄에 한 곳만 고친다. 숫자는 꼭 쓴다. 목록에 없는 곳은 고치지 않는다.

작업 더하기 · 빼기 · 다시 켜기(아래 「작업 목록」 의 작업 단위):
  {"add": "구멍", "part": "뚜껑", "params": {"지름": 5, "x": 20, "y": 0}}   작업 하나 더하기(JSON 묶음으로 쓴다)
  "뚜껑 모따기 빼"         그 작업을 끈다(지우지 않는다 — 다시 켤 수 있다)
  "뚜껑 모따기 다시 켜"    꺼 둔 작업을 다시 켠다
더할 수 있는 종류와 치수 이름:
{KINDS}
치수를 빼면 기본값. 목록에 없는 종류 · 부품은 쓰지 않는다."""

ANSWER_FORM = """답은 JSON 하나만 쓴다(설명 글 · 코드 울타리 없이):
{"commands": ["드럼 몸통 지름 130으로", "배수 구멍 8개", {"add": "구멍", "part": "뚜껑", "params": {"지름": 5, "x": 20, "y": 0}}, "뚜껑 모따기 빼"], "why": "한 줄 이유"}
고칠 수 없는 말이면 {"commands": [], "why": "까닭"}.
「좀 크게」 같은 막연한 말은 지금 값의 10~20% 쯤으로 정하고, 같은 파라미터에 묶인 곳은 그 파라미터 하나만 고친다."""


def build_prompt(doc, text, env=None):
    """모델에게 줄 글 하나. 주소 목록은 지금 값과 함께."""
    env = env if env is not None else M.eval_params(doc)[0]
    return "\n\n".join([
        "너는 원액기 3D 설계 프로그램 휴티아의 도우미다. 사람이 한 말을 아래 명령들로 바꾼다.",
        "## 고칠 수 있는 곳(주소 = 지금 값)\n" + T.index_text(doc, env),
        "## 작업 목록(부품/작업 · 꺼진 것은 (꺼짐))\n" + feature_list(doc),
        "## 명령 문법\n" + GRAMMAR.replace("{KINDS}", kinds_text()),
        "## 답 형식\n" + ANSWER_FORM,
        "## 사람이 한 말\n" + text.strip(),
    ])


API_URL = "https://api.anthropic.com/v1/messages"   # 시험은 이 값을 로컬 가짜 서버로 바꾼다(환경 변수로는 못 바꾼다 — 키가 딴 곳으로 새지 않게)
API_VERSION = "2023-06-01"
DEFAULT_MODEL = "claude-sonnet-5-5"
TIMEOUT = 30          # 초
MAX_TOKENS = 1000


class AIError(Exception):
    """모델 부르기 실패 — 글은 화면에 그대로 띄울 한 줄(키는 들어가지 않는다)."""


def model_name():
    return os.environ.get("HUTIA_AI_MODEL", "").strip() or DEFAULT_MODEL


def connected():
    return backend() is not None


# ── Claude Code CLI 로그인으로 묻기 ──
CLI_OFF = False        # 시험이 True 로 — 이 PC 에 로그인된 CLI 가 있어도 쓰지 않는다
CLI_TIMEOUT = 90       # 초(CLI 는 띄우는 데 몇 초 더 걸린다)
CLI_SYSTEM = "너는 원액기 3D 설계 프로그램 휴티아의 도우미다. 도구를 쓰지 말고, 받은 글의 「답 형식」대로 JSON 하나만 답한다."
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_cli_cache = {"t": 0.0, "st": None}


def cli_exe():
    """claude 실행 파일 경로(없으면 None). Windows 는 npm 의 claude.cmd 를 찾는다."""
    if CLI_OFF:
        return None
    return shutil.which("claude") or shutil.which("claude.cmd")


def _cli_env():
    env = dict(os.environ)
    env.pop("ANTHROPIC_API_KEY", None)   # CLI 가 API 키 대신 로그인(구독)을 쓰게
    return env


def cli_status(fresh=False):
    """{"installed", "loggedIn", "email", "method", "expires"} — claude auth status 를 30초마다 한 번만 부른다."""
    import time
    if not fresh and _cli_cache["st"] is not None and time.time() - _cli_cache["t"] < 30:
        return _cli_cache["st"]
    exe = cli_exe()
    st = {"installed": bool(exe), "loggedIn": False, "email": "", "method": "", "expires": ""}
    if exe:
        try:
            r = subprocess.run([exe, "auth", "status", "--json"], capture_output=True, timeout=20, env=_cli_env(),
                               creationflags=_NO_WINDOW, encoding="utf-8", errors="replace")
            d = json.loads(r.stdout or "{}")
            st.update(loggedIn=bool(d.get("loggedIn")), email=d.get("email") or "", method=d.get("authMethod") or "",
                      expires=d.get("loginExpiresAt") or "")
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
    _cli_cache.update(t=time.time(), st=st)
    return st


def cli_text(st=None):
    """화면 한 줄 — 「Claude: si***@gmail.com 로그인됨」(메일은 가림) · 「Claude: 로그인 필요」 · 「Claude CLI 없음」."""
    st = st or cli_status()
    if not st["installed"]:
        return "Claude CLI 없음 — 휴런처에서 Claude 엔진을 깔아 주세요(깐 뒤 [Claude 로그인])"
    if not st["loggedIn"]:
        return "Claude: 로그인 필요 — [Claude 로그인]을 누르면 브라우저가 열립니다"
    return f"Claude: {mask_email(st['email']) or '계정'} 로그인됨"


def mask_email(e):
    """화면에 찍혀도 되게 — 앞 두 글자만 남기고 가린다(simjb23@gmail.com → si***@gmail.com)."""
    if not e or "@" not in e:
        return e
    name, dom = e.split("@", 1)
    return f"{name[:2]}***@{dom}"


def cli_login(wait=180):
    """claude auth login(구독) — 브라우저 로그인 창이 열리고, 끝나면 상태를 돌려준다. 화면 스레드 밖에서 부른다."""
    exe = cli_exe()
    if not exe:
        raise AIError("Claude CLI 가 없습니다 — 휴런처에서 Claude 엔진을 깔아 주세요")
    try:
        subprocess.run([exe, "auth", "login", "--claudeai"], timeout=wait, env=_cli_env(),
                       stdin=subprocess.DEVNULL, capture_output=True, creationflags=_NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise AIError(f"{wait}초 안에 로그인이 끝나지 않았습니다 — 다시 눌러 주세요") from None
    except OSError as e:
        raise AIError(f"Claude 로그인을 띄우지 못했습니다: {e}") from None
    return cli_status(fresh=True)


def cli_logout():
    exe = cli_exe()
    if exe:
        subprocess.run([exe, "auth", "logout"], timeout=30, env=_cli_env(), capture_output=True, creationflags=_NO_WINDOW)
    return cli_status(fresh=True)


def ask_cli(prompt):
    """prompt 를 Claude Code CLI(로그인한 계정)로 묻고 답 글을 돌려준다. 도구 · MCP · 설정 · 세션 저장 없이 빈 임시 폴더에서 돈다."""
    exe = cli_exe()
    if not exe:
        raise NotImplementedError("AI 모델이 아직 연결되지 않았습니다(API 키 · Claude CLI 둘 다 없음)")
    cmd = [exe, "-p", "--output-format", "json", "--model", model_name(), "--tools", "", "--strict-mcp-config",
           "--setting-sources", "", "--no-session-persistence", "--system-prompt", CLI_SYSTEM]
    try:
        with tempfile.TemporaryDirectory(prefix="hutia_ai_") as cwd:
            r = subprocess.run(cmd, input=prompt, capture_output=True, timeout=CLI_TIMEOUT, cwd=cwd, env=_cli_env(),
                               creationflags=_NO_WINDOW, encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        raise AIError(f"{CLI_TIMEOUT}초 안에 답이 없습니다 — 잠시 뒤 다시 해 주세요") from None
    except OSError as e:
        raise AIError(f"Claude CLI 를 띄우지 못했습니다: {e}") from None
    try:
        d = json.loads(r.stdout)
    except ValueError:
        d = {}
    text = d.get("result") if isinstance(d.get("result"), str) else ""
    if d.get("is_error") or r.returncode != 0 or not text.strip():
        low = ((text or "") + " " + (r.stderr or "") + " " + (r.stdout or "")[:500]).lower()
        if "log in" in low or "login" in low or "not logged" in low or "authenticat" in low:
            _cli_cache["st"] = None
            raise AIError("Claude 로그인이 필요합니다 — [Claude 로그인]을 눌러 주세요")
        if "limit" in low:
            raise AIError("Claude 사용 한도에 닿았습니다 — 잠시 뒤 다시 해 주세요")
        raise AIError("Claude CLI 가 답하지 못했습니다" + (f": {text.strip()[:120]}" if text.strip() else ""))
    return text


def backend():
    """지금 쓸 길 — "api"(ANTHROPIC_API_KEY) · "cli"(Claude 로그인) · None. HUTIA_AI_BACKEND 로 고정할 수 있다."""
    want = os.environ.get("HUTIA_AI_BACKEND", "").strip().lower()
    has_key = bool(os.environ.get("ANTHROPIC_API_KEY", "").strip())
    if want == "api":
        return "api" if has_key else None
    if want != "cli" and has_key:
        return "api"
    if cli_exe() and cli_status()["loggedIn"]:
        return "cli"
    return None


def ask_model(prompt):
    """키가 있으면 API, 없고 Claude CLI 에 로그인돼 있으면 CLI 로 묻는다."""
    if backend() == "cli":
        return ask_cli(prompt)
    return ask_api(prompt)


def ask_api(prompt):
    """prompt 를 Anthropic Messages API 에 보내고 답 글을 돌려준다. 키가 없으면 NotImplementedError(연결 안 됨),
    네트워크 · 401 · 429 · 시간 초과 등은 AIError(한 줄 안내). 보내는 것은 prompt(주소 목록 + 사람 말)와 모델 이름뿐."""
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        raise NotImplementedError("AI 모델이 아직 연결되지 않았습니다(API 키 없음 · Claude 로그인 안 됨)")
    if not key.isascii() or any(ch.isspace() for ch in key):
        raise AIError("API 키 모양이 맞지 않습니다 — ANTHROPIC_API_KEY 를 다시 넣어 주세요")
    body = json.dumps({"model": model_name(), "max_tokens": MAX_TOKENS,
                       "messages": [{"role": "user", "content": prompt}]}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(API_URL, data=body, method="POST", headers={
        "x-api-key": key, "anthropic-version": API_VERSION, "content-type": "application/json"})
    del key
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        msg = {400: "요청이 맞지 않습니다(400) — 모델 이름을 확인해 주세요", 401: "API 키가 맞지 않습니다(401)",
               403: "이 키로는 쓸 수 없습니다(403)", 404: "모델을 찾지 못했습니다(404) — HUTIA_AI_MODEL 을 확인해 주세요",
               429: "요청이 많습니다(429) — 잠시 뒤 다시 해 주세요", 529: "AI 서버가 붐빕니다(529) — 잠시 뒤 다시 해 주세요"}
        raise AIError(msg.get(e.code, f"AI 서버 오류({e.code})")) from None
    except (socket.timeout, TimeoutError):
        raise AIError(f"{TIMEOUT}초 안에 답이 없습니다 — 잠시 뒤 다시 해 주세요") from None
    except urllib.error.URLError as e:
        if isinstance(e.reason, (socket.timeout, TimeoutError)):
            raise AIError(f"{TIMEOUT}초 안에 답이 없습니다 — 잠시 뒤 다시 해 주세요") from None
        raise AIError("AI 서버에 닿지 못했습니다 — 네트워크를 확인해 주세요") from None
    except (OSError, ValueError):
        raise AIError("AI 서버의 답을 읽지 못했습니다") from None
    text = "".join(b.get("text", "") for b in data.get("content", []) if isinstance(b, dict) and b.get("type") == "text")
    if not text.strip():
        raise AIError("AI 가 빈 답을 보냈습니다")
    return text


def parse_answer(ans):
    """모델 답 → (명령 목록, 이유). 글(JSON) · dict · list 다 받는다. 코드 울타리(```)는 벗긴다."""
    why = ""
    if isinstance(ans, str):
        s = ans.strip()
        s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s)
        m = re.search(r"[\[{].*[\]}]", s, re.S)
        if not m:
            raise ValueError("답에서 JSON 을 찾지 못했습니다")
        ans = json.loads(m.group(0))
    if isinstance(ans, dict):
        why = str(ans.get("why", ""))
        ans = ans.get("commands", [])
    if not isinstance(ans, list):
        raise ValueError("명령 목록이 아닙니다")
    out = []
    for c in ans:
        if isinstance(c, dict):
            out.append(c)
        elif str(c).strip():
            out.append(str(c).strip())
    return out, why


def _intended(text, old):
    """T.command 와 같은 셈으로, 개수 자르기(1~1000) 전의 새 값."""
    m = re.search(r"([+\-]?\d+(?:\.\d+)?)\s*(배)?", text)
    num, mul = float(m.group(1)), bool(m.group(2))
    rel = m.group(1)[0] in "+-" and not mul
    return old * num if mul else (old + num if rel else num)


def _signed(doc, r):
    """이 주소의 값이 0 이하가 돼도 되나."""
    part, rest = r["addr"].split("/", 1)
    if part == "파라미터":
        return True   # 파라미터는 쓰는 곳마다 뜻이 달라 여기서 막지 않는다(쓰는 치수는 아래 연쇄 검사로 잡힌다)
    dim = rest.rsplit(".", 1)[-1]
    f = next((f for p in doc["parts"] if p["name"] == part for f in p["features"] if f.get("tag", {}).get("key") == rest.rsplit(".", 1)[0]), None)
    if f is not None and f["type"] == "sketch":
        import hutia_sketch as S
        i = S.named_dims(f["params"]["sk"]).get(dim)
        return i is not None and f["params"]["sk"]["cons"][i][0] in SIGNED_CONS
    if f is not None:
        for d, w in f["tag"]["dims"].items():
            if w == dim:
                return d in SIGNED_DIMS
    return False


JOSA = ("으로", "로", "을", "를", "은", "는", "이", "가", "의")


def _vocab(doc, addr):
    """그 주소를 부를 수 있는 말들(부품 · 부위 · 다른 말 · 치수 · 치수의 다른 말) — 붙여 쓴 꼴."""
    part, rest = addr.split("/", 1)
    key, dim = rest.rsplit(".", 1) if "." in rest else (rest, "")
    words = [key] if part == "파라미터" else [part, key, dim]
    if part == "파라미터":   # 이름표(「찌꺼기구 각(앞에서)」)의 낱말로 불러도 된다(강명식 2026-12-11)
        lb = next((r.get("label") or "" for r in doc.get("params", []) if r.get("name") == key), "")
        words += re.split(r"[\s()（）·,]+", lb)
    if part != "파라미터":
        for p in doc["parts"]:
            for f in p["features"] if p["name"] == part else []:
                if (f.get("tag") or {}).get("key") == key:
                    words += f["tag"].get("aliases", [])
        if " " not in dim:
            words += T.DIM_WORDS.get(dim, [])
    return [T._norm(w) for w in words if T._norm(w)]


def _stray_words(doc, cmd, addr):
    """명령 속 낱말 중 그 주소와 상관없는 말 — AI 가 지어낸 부위(「손잡이」)를 비슷한 주소로 잘못 고치는 것을 막는다."""
    vocab = _vocab(doc, addr)
    rest = re.sub(r"[+\-]?\d+(?:\.\d+)?\s*(?:(?:mL|ml|L|리터)(?:으로|로)?|으로|로|mm|개|배|°|도)?", " ", cmd)   # 「1.5L로」의 L 도 단위(강명식)
    out = []
    for w in rest.split():
        n = T._norm(w)
        cands = [n] + [n[:-len(j)] for j in JOSA if n.endswith(j) and len(n) > len(j)]
        if n and not any(c and any(c in v for v in vocab) for c in cands):
            out.append(w)
    return out


def _bad_values(doc, env, skip=()):
    """지금 문서에서 0 이하가 된 치수 · 1000 넘는 개수 주소들."""
    out = []
    for x in T.index(doc, env):
        v = x["value"] if isinstance(x["value"], (int, float)) else (x["expr"] if isinstance(x["expr"], (int, float)) else None)
        if x["dim"] is None or v is None or x["addr"] in skip:
            continue
        if x["dim"] == "n" and not 1 <= v <= MAX_COUNT:
            out.append((x["addr"], v))
        elif (math.isnan(v) or v < 0 or (v == 0 and x["dim"] not in ZERO_OK)) and x["part"] is not None and not _signed(doc, x):
            out.append((x["addr"], v))
    return out


def _plain(x):
    """「_」 로 시작하는 열기 정보(_path · _ctx)를 뺀 사본 모양."""
    if isinstance(x, dict):
        return {k: _plain(v) for k, v in x.items() if not str(k).startswith("_")}
    if isinstance(x, list):
        return [_plain(v) for v in x]
    return x


def _errors(doc, parts=None):
    """다시 만들기 오류 {(부품, 작업 id): 글} + 파라미터 오류. parts = 다시 만들 부품 이름(None 이면 전부)."""
    env, perrs = M.eval_params(doc)
    out = {("파라미터", str(i)): str(x) for i, x in enumerate(perrs or [])}
    for p in doc["parts"]:
        if parts is not None and p["name"] not in parts:
            continue
        _, errs, _ = M.rebuild(p, env=env)
        p.pop("_ctx", None)
        out.update({(p["name"], k): v for k, v in errs.items()})
    return out


def _exprs(x):
    """안에 든 「=식」 글 모두(스케치 구속 값까지)."""
    if isinstance(x, dict):
        for v in x.values():
            yield from _exprs(v)
    elif isinstance(x, list):
        for v in x:
            yield from _exprs(v)
    elif isinstance(x, str) and x.strip().startswith("="):
        yield x


def _touched(a, b):
    """두 문서 사이에 다시 만들어야 할 부품 이름 — 바뀐 부품 + 값이 바뀐 파라미터를 식에 쓰는 부품."""
    pa = {p["name"]: p for p in a["parts"]}
    out = {p["name"] for p in b["parts"] if json.dumps(p, sort_keys=True, default=str) != json.dumps(pa.get(p["name"], {}), sort_keys=True, default=str)}
    if a.get("params") != b.get("params"):
        ea, eb = M.eval_params(a)[0], M.eval_params(b)[0]
        names = [k for k in set(ea) | set(eb) if ea.get(k) != eb.get(k)]
        if names:
            pat = re.compile(r"(?<![\w가-힣])(" + "|".join(re.escape(n) for n in names) + r")(?![\w가-힣])")
            out |= {p["name"] for p in b["parts"] if any(pat.search(e) for e in _exprs(p))}
    return out


def check_plan(doc, ans, env=None, rebuild=True):
    """답(모델 글 · 목록)을 문서 사본에 하나씩 돌려 본다. 원래 문서는 바꾸지 않는다.
    rebuild=True 면 명령마다 바뀐 부품을 사본에서 다시 만들어 보고 새 오류가 나면 거른다.
    반환 {"ok": [{"cmd", "item", "result"}…], "bad": [{"cmd", "why"}…], "why": 모델 이유}. ok 는 실행할 차례 그대로."""
    try:
        cmds, why = parse_answer(ans)
    except (ValueError, json.JSONDecodeError) as e:
        return {"ok": [], "bad": [{"cmd": str(ans)[:80], "why": f"답을 읽지 못했습니다: {e}"}], "why": ""}
    d = copy.deepcopy(_plain(doc))
    base_err = _errors(copy.deepcopy(d)) if rebuild else {}
    ok, bad = [], []
    for i, item in enumerate(cmds):
        c = cmd_text(item)
        if i >= MAX_COMMANDS:
            bad.append({"cmd": c, "why": f"명령은 한 번에 {MAX_COMMANDS}개까지"}); continue
        trial = copy.deepcopy(d)
        kind = command_kind(item)
        if kind == "dim":
            if not re.search(r"\d", c):
                bad.append({"cmd": c, "why": "숫자가 없습니다"}); continue
            try:
                e = M.eval_params(trial)[0]
                before = set(a for a, _ in _bad_values(trial, e))
                r = T.command(trial, c, e)
            except Exception as ex:
                bad.append({"cmd": c, "why": str(ex).splitlines()[0]}); continue
            stray = _stray_words(trial, c, r["addr"])
            if stray:
                bad.append({"cmd": c, "why": f"주소 목록에 없는 말: {', '.join(stray)} (가까운 곳 {r['addr']} 로 잘못 고칠 수 있어 뺌)"}); continue
            raw = _intended(c, r["old"])
            if _dim_of(trial, r) == "n" and not 1 <= raw <= MAX_COUNT:   # T.command 는 개수를 1~1000 으로 잘라 넣으니 자르기 전 값으로 본다
                bad.append({"cmd": c, "why": f"개수 {raw:g} 은 1~{MAX_COUNT} 밖"}); continue
            try:
                e2 = M.eval_params(trial)[0]
            except Exception as ex:
                bad.append({"cmd": c, "why": f"파라미터 계산 오류: {ex}"}); continue
            newly = [(a, v) for a, v in _bad_values(trial, e2) if a not in before]
            if newly:
                bad.append({"cmd": c, "why": "범위 밖: " + ", ".join(f"{a} = {v:g}" for a, v in newly[:3])}); continue
        else:
            try:
                r = apply_command(trial, item)
            except Exception as ex:
                bad.append({"cmd": c, "why": str(ex).splitlines()[0]}); continue
            if kind == "add":
                e2 = M.eval_params(trial)[0]
                newly = [(a, v) for a, v in _bad_values(trial, e2) if a.startswith(r["addr"] + ".")]
                if newly:
                    bad.append({"cmd": c, "why": "범위 밖: " + ", ".join(f"{a} = {v:g}" for a, v in newly[:3])}); continue
        if rebuild:
            parts = _touched(d, trial)
            errs = _errors(copy.deepcopy(trial), parts)
            new_errs = [f"{p}/{_fname(trial, p, k)}: {v}" for (p, k), v in errs.items() if (p, k) not in base_err]
            if new_errs:
                bad.append({"cmd": c, "why": "다시 만들기 실패 — " + new_errs[0].splitlines()[0][:120]}); continue
            base_err = {k: v for k, v in base_err.items() if k[0] not in parts and k[0] != "파라미터"}
            base_err.update(errs)
        d = trial
        ok.append({"cmd": c, "item": item, "result": r})
    return {"ok": ok, "bad": bad, "why": why}


def _fname(doc, part, fid):
    for p in doc["parts"]:
        if p["name"] == part:
            for f in p["features"]:
                if f["id"] == fid:
                    return (f.get("tag") or {}).get("key") or f["name"]
    return fid


def _dim_of(doc, r):
    for x in T.index(doc):
        if x["addr"] == r["addr"]:
            return x["dim"]
    return None


MAX_LOG = 100


def run_plan(doc, plan, text=""):
    """check_plan 이 거른 ok 명령만 실제 문서에. 하나라도 실패하면 처음 문서로 되돌리고 ValueError.
    잘 되면 doc["ai_log"] 에 한 줄(시각 · 말 · 명령 · 결과 · 바뀐 것)을 남긴다 — 키 · 경로는 넣지 않는다. 결과 목록."""
    before = copy.deepcopy(_plain(doc))
    done = []
    try:
        for it in plan["ok"]:
            done.append(apply_command(doc, it.get("item", it["cmd"]), M.eval_params(doc)[0]))
    except Exception as e:
        restore(doc, before)
        raise ValueError(f"「{it['cmd']}」 에서 멈춰 처음으로 되돌렸습니다: {e}")
    log = doc.setdefault("ai_log", [])
    log.append({"time": datetime.datetime.now().isoformat(timespec="seconds"), "text": text.strip()[:500],
                "commands": [it["cmd"] for it in plan["ok"]], "results": [result_text(r) for r in done],
                "changes": _diff(before, _plain(doc))})
    del log[:-MAX_LOG]
    return done


def _diff(a, b):
    """문서 a → b 에서 바뀐 것: 파라미터 식 · 더한 작업 · 작업 params · 켜짐/꺼짐. 되돌릴 때 쓴다."""
    out = []
    pa = {r["name"]: r["expr"] for r in a.get("params", [])}
    pb = {r["name"]: r["expr"] for r in b.get("params", [])}
    for n in sorted(set(pa) | set(pb)):
        if pa.get(n) != pb.get(n):
            out.append({"param": n, "old": pa.get(n), "new": pb.get(n)})
    fa = {(p["name"], f["id"]): f for p in a["parts"] for f in p["features"]}
    for p in b["parts"]:
        for f in p["features"]:
            k = (p["name"], f["id"])
            if k not in fa:
                out.append({"part": p["name"], "fid": f["id"], "added": f["type"]})
                continue
            for key in ("suppressed", "params"):
                if fa[k].get(key) != f.get(key):
                    out.append({"part": p["name"], "fid": f["id"], "key": key, "old": copy.deepcopy(fa[k].get(key)), "new": copy.deepcopy(f.get(key))})
    return out


def revert_log(doc, index=-1):
    """「아까 그거 취소」 — ai_log 의 한 줄을 되돌린다. 그 뒤에 또 고친 곳은 건드리지 않고 skipped 로 알린다.
    반환 {"reverted": 되돌린 수, "skipped": [까닭…], "entry": 그 줄}."""
    log = doc.get("ai_log") or []
    if not log:
        raise ValueError("AI 기록이 없습니다")
    ent = log[index]
    if ent.get("reverted"):
        raise ValueError(f"이미 되돌린 기록입니다({ent['reverted']})")
    feats = {(p["name"], f["id"]): (p, f) for p in doc["parts"] for f in p["features"]}
    prm = {r["name"]: r for r in doc.get("params", [])}
    n, skipped, done = 0, [], []
    for ch in reversed(ent["changes"]):
        if "param" in ch:
            r = prm.get(ch["param"])
            if r is None or r["expr"] != ch["new"]:
                skipped.append(f"파라미터 {ch['param']} — 그 뒤에 바뀜"); continue
            r["expr"] = ch["old"]; n += 1
        elif "added" in ch:
            pf = feats.get((ch["part"], ch["fid"]))
            if pf is None:
                skipped.append(f"{ch['part']}/{ch['fid']} — 이미 없음"); continue
            pf[0]["features"].remove(pf[1]); n += 1
        else:
            pf = feats.get((ch["part"], ch["fid"]))
            if pf is None or pf[1].get(ch["key"]) != ch["new"]:
                skipped.append(f"{ch['part']}/{_fname(doc, ch['part'], ch['fid'])} — 그 뒤에 바뀜"); continue
            pf[1][ch["key"]] = copy.deepcopy(ch["old"]); n += 1
        done.append(ch)
    ent["reverted"] = datetime.datetime.now().isoformat(timespec="seconds")
    return {"reverted": n, "skipped": skipped, "entry": ent, "done": done}


# 「아까 그거 취소」 · 「방금 거 되돌려」 — 모델에 묻지 않고 마지막 AI 기록을 되돌리는 말
_REVERT = re.compile(r"^(?:아까|방금|조금\s*전|마지막|직전)\s*(?:에\s*)?(?:ai\s*가?\s*)?(?:그거|그것|그걸|거|것|걸|꺼|한\s*거|한\s*것|고친\s*거|고친\s*것)?\s*(?:을|를|은|는)?\s*"
                     r"(?:취소|되돌려|되돌리기|되돌림|되돌리|돌려\s*놔|무르기|물러|원래대로)\s*(?:해|하자|해\s*줘|줘|주세요|해\s*주세요)?\s*[.!?~]*$", re.I)


def is_revert_text(text):
    return bool(_REVERT.match((text or "").strip()))


def _on_off(v):
    return "꺼짐" if v else "켜짐"


def change_text(doc, ch, back=True):
    """ai_log 의 바뀐 것 한 줄을 사람 말로. back=True 면 되돌리는 쪽(새 → 옛)."""
    a, b = (ch.get("new"), ch.get("old")) if back else (ch.get("old"), ch.get("new"))
    if "param" in ch:
        return f"파라미터/{ch['param']} : {a} → {b}"
    name = f"{ch['part']}/{_fname(doc, ch['part'], ch['fid'])}"
    if "added" in ch:
        return f"{name} : 지움 (AI 가 더한 {M.FEATURES.get(ch['added'], (ch['added'],))[0]})" if back else f"{name} : 새로"
    if ch.get("key") == "suppressed":
        return f"{name} : {_on_off(a)} → {_on_off(b)}"
    a, b = a or {}, b or {}
    diff = [f"{k} {a.get(k)} → {b.get(k)}" for k in sorted(set(a) | set(b), key=str) if a.get(k) != b.get(k)]
    return f"{name} : " + (" · ".join(diff[:4]) if diff else "치수 되돌림")


def revert_preview(doc, index=-1):
    """「아까 그거 취소」 계획 — 사본에 revert_log 를 돌려 볼 뿐 문서는 바꾸지 않는다.
    반환은 check_plan 과 같은 모양 + "revert"(기록 번호) · "entry". ok = 되돌릴 곳, bad = 건드리지 않을 곳(skipped)."""
    log = doc.get("ai_log") or []
    if not log:
        raise ValueError("AI 기록이 없습니다 — 되돌릴 것이 없습니다")
    idx = index if index >= 0 else len(log) + index
    r = revert_log(copy.deepcopy(_plain(doc)), idx)
    ok = [{"cmd": change_text(doc, ch), "item": None, "result": None} for ch in r["done"]]
    bad = [{"cmd": s.split(" — ")[0], "why": (s.split(" — ", 1) + [""])[1] + " (건드리지 않음)"} for s in r["skipped"]]
    ent = log[idx]
    why = f"{ent.get('time', '')[11:16]} 「{ent.get('text') or ' · '.join(ent.get('commands', []))[:40]}」 되돌리기"
    return {"ok": ok, "bad": bad, "why": why, "revert": idx, "entry": ent}


def log_lines(doc):
    """AI 기록 목록(새것 먼저) — 화면에 보일 줄들."""
    out = []
    for i, e in reversed(list(enumerate(doc.get("ai_log") or []))):
        t = e.get("time", "")
        s = f"{i + 1}. {t[5:10].replace('-', '/')} {t[11:16]}  「{e.get('text') or '(말 없음)'}」 — 명령 {len(e.get('commands', []))}개"
        if e.get("reverted"):
            s += f"  (되돌림 {e['reverted'][11:16]})"
        out.append(s)
    return out


# ───────── 작업 더하기 · 빼기 · 다시 켜기 ─────────
ADDABLE = ["hole", "pattern", "fillet", "chamfer", "shell", "boss", "rib",
           "draft", "vshell", "mrib", "mboss", "snap", "helix_blade", "cone_body"]
# 사출 기능(hutia_molding) · 나선 날(hutia_rotary) 의 말 이름 — AI 가 {"add": "<이름>", "params": {"<치수 이름>": 값}} 로 부른다.
# 태그 표(hutia_tags.DEFAULT)에 없으면 여기서 채운다(곽두팔 파일은 안 고침).
KIND_NAMES = {
    "draft":  ("빼기 구배", ["구배", "드래프트", "뽑기 구배", "빼기구배"], {"angle": "각도", "neutral": "중립면 높이"}),
    "vshell": ("고른 두께 쉘", ["두께 다른 쉘", "살빼기", "속 비우기 사출", "고른 살두께"], {"t": "두께"}),
    "mrib":   ("구배 리브", ["사출 리브", "보강 리브", "리브 구배"],
               {"x0": "시작 x", "y0": "시작 y", "x1": "끝 x", "y1": "끝 y", "t": "두께", "h": "높이", "z0": "바닥 높이",
                "draft": "구배", "root_r": "뿌리 R"}),
    "mboss":  ("나사 보스", ["사출 보스", "스크류 보스", "체결 보스"],
               {"x": "x", "y": "y", "od": "바깥 지름", "hole": "구멍 지름", "h": "높이", "z0": "바닥 높이", "draft": "구배",
                "gussets": "거싯 개수", "root_r": "뿌리 R"}),
    "snap":   ("스냅핏", ["스냅", "후크", "걸쇠", "스냅 후크"],
               {"x": "x", "y": "y", "z0": "바닥 높이", "L": "길이", "t": "두께", "w": "폭", "overhang": "걸림", "angle": "방향 각도",
                "lead": "들어가는 각"}),
    "helix_blade": ("나선 날", ["스크류 날", "나선 리브", "날개 나선"],
                    {"z": "시작 높이", "height": "높이", "core_r0": "아래 심 반지름", "core_r1": "위 심 반지름",
                     "outer_r0": "아래 날 반지름", "outer_r1": "위 날 반지름", "pitch0": "아래 피치", "pitch1": "위 피치",
                     "t_root": "뿌리 두께", "t_tip": "끝 두께", "starts": "날 수", "hand": "나선 방향", "phase": "시작각"}),
}
KIND_NAMES["cone_body"] = ("원뿔 몸체", ["원뿔 몸통", "원뿔 심", "테이퍼 몸통", "스크류 심"],
                           {"z": "시작 높이", "height": "높이", "r0": "아래 반지름", "r1": "위 반지름", "bore": "속 구멍 지름",
                            "bot_r": "아래 축 반지름", "bot_h": "아래 축 길이", "top_r": "위 축 반지름", "top_h": "위 축 길이"})
KIND_HINT = {
    "cone_body": "아래/위 반지름이 다른 회전 몸통(스크류 심 · 드럼) — 새 입체, 나선 날은 그 위에 helix_blade 로",
    "draft": "옆벽 전부에 각도(°) — 금형은 위(+Z)로 열린다고 본다",
    "vshell": "윗면을 열고 고른 두께로 속 비우기(곳마다 다른 두께는 화면에서)",
    "mrib": "두 점(x0,y0)→(x1,y1) 사이 바닥에서 세우는 리브, 위로 좁아지게 구배",
    "mboss": "(x,y) 에 나사 보스 — 바깥 지름 · 구멍 지름 · 거싯 개수",
    "snap": "(x,y,z0) 에서 세우는 스냅핏 후크 — 길이 · 두께 · 걸림(재질은 부품 재질과 따로 ABS 기본)",
    "helix_blade": "스크류 나선 날 — 아래/위 심 · 날 반지름, 아래/위 피치(달라도 됨), 날 수, 나선 방향 1(오른) · -1(왼)",
}
for _k, _v in KIND_NAMES.items():
    T.DEFAULT.setdefault(_k, _v)
_OFF = re.compile(r"^(.+?)\s*(?:을|를)?\s*(?:빼\s*줘|빼기|빼|꺼\s*줘|끄기|꺼|끄)\s*$")
_ON = re.compile(r"^(.+?)\s*(?:을|를)?\s*(?:다시\s*켜\s*줘|다시\s*켜|켜\s*줘|켜기|켜|다시\s*살려|살려)\s*$")


def command_kind(item):
    """명령 종류: dim(치수 고치기) · add · off · on · bad."""
    if isinstance(item, dict):
        for k in ("add", "off", "on"):
            if k in item:
                return k
        return "bad"
    if re.search(r"\d", item):
        return "dim"
    if _ON.match(item):
        return "on"
    if _OFF.match(item):
        return "off"
    return "dim"


def cmd_text(item):
    """명령을 사람이 읽을 한 줄로."""
    if isinstance(item, str):
        return item
    if "add" in item:
        ps = " ".join(f"{k} {v:g}" if isinstance(v, (int, float)) else f"{k} {v}" for k, v in (item.get("params") or {}).items())
        return f"{item.get('part', '?')} 에 {item['add']} 더하기" + (f" ({ps})" if ps else "")
    for k, w in (("off", "빼"), ("on", "다시 켜")):
        if k in item:
            return f"{item[k]} {w}"
    return json.dumps(item, ensure_ascii=False)[:80]


def result_text(r):
    if r.get("kind") in ("add", "off", "on"):
        return r.get("text") or f"{r['addr']} {r['old']} → {r['new']}"
    return f"{r['addr']} : {r['old']:g} → {r['new']:g}"


def _num(v):
    return f"{v:g}" if isinstance(v, (int, float)) else str(v)


def spec_text(f):
    """더한 작업의 치수 한 줄 — 구멍이면 「Ø5, x20 y0」."""
    t, p = f["type"], f["params"]
    names = T.DEFAULT.get(t, ("", [], {}))[2]
    out, pos = [], []
    for k, dv in M.FEATURES[t][1].items():
        if not isinstance(dv, (int, float)) or k not in p:
            continue
        if k in ("x", "y", "z"):
            pos.append(f"{k}{_num(p[k])}")
        elif k in ("d", "dia") and names.get(k) == "지름":
            out.insert(0, f"Ø{_num(p[k])}")
        else:
            out.append(f"{names.get(k, k)} {_num(p[k])}")
    if pos:
        out.append(" ".join(pos))
    return ", ".join(out)


def _kind_of(word):
    w = T._norm(word)
    for t in ADDABLE:
        names = [t, M.FEATURES[t][0]] + ([T.DEFAULT[t][0]] + T.DEFAULT[t][1] if t in T.DEFAULT else [])
        if any(T._norm(n) == w for n in names):
            return t
    return None


def _param_key(t, word):
    """「지름」 · 「직경」 · 「d」 · 「x 위치」 → 그 종류의 치수 키."""
    w = T._norm(word)
    defaults = M.FEATURES[t][1]
    if word in defaults:
        return word
    for k, name in T.DEFAULT.get(t, ("", [], {}))[2].items():
        if T._norm(name) == w or any(T._norm(s) == w for s in T.DIM_WORDS.get(name, [])):
            return k
    if w.endswith("위치") and w[:-2] in defaults:
        return w[:-2]
    return None


def kinds_text():
    out = []
    for t in ADDABLE:
        dims = T.DEFAULT.get(t, ("", [], {}))[2]
        keys = [dims.get(k, k) for k, v in M.FEATURES[t][1].items()
                if (isinstance(v, (int, float)) or (v == "" and k in dims)) and (t not in KIND_NAMES or k in dims)]   # 새 종류는 이름 붙은 치수만
        name = T.DEFAULT[t][0] if t in KIND_NAMES else M.FEATURES[t][0]
        out.append(f"  {name}: " + " · ".join(keys) + (f"   — {KIND_HINT[t]}" if t in KIND_HINT else ""))
    return "\n".join(out)


def feature_list(doc):
    out = []
    for p in doc["parts"]:
        for f in p["features"]:
            if f["type"] in ("sketch", "datum"):
                continue
            key = (f.get("tag") or {}).get("key") or f["name"]
            out.append(f"{p['name']}/{key}" + (" (꺼짐)" if f.get("suppressed") else ""))
    return "\n".join(out)


def _find_feature(doc, target):
    """「뚜껑/모따기」 · 「뚜껑 모따기」 · 「모따기」 → (부품, 작업). 없거나 둘 이상이면 ValueError."""
    tn = T._norm(re.sub(r"(을|를)$", "", target.strip()))
    hits = []
    for p in doc["parts"]:
        pn = T._norm(p["name"])
        for f in p["features"]:
            tag = f.get("tag") or {}
            names = [n for n in [tag.get("key"), f["name"], *tag.get("aliases", [])] if n]
            if any(T._norm(n) == tn or pn + T._norm(n) == tn for n in names):
                hits.append((p, f))
    if not hits:
        raise ValueError(f"작업 목록에 없습니다: {target}")
    if len(hits) > 1:
        raise ValueError("어느 것인지 애매합니다: " + " · ".join(f"{p['name']}/{(f.get('tag') or {}).get('key') or f['name']}" for p, f in hits[:4]))
    return hits[0]


def add_feature(doc, part, kind, params=None, env=None):
    """부품에 작업 하나 더하기. 종류 · 치수 이름은 한국말(「구멍」 · 「지름」)도 받는다."""
    p = next((p for p in doc["parts"] if p["name"] == part), None)
    if p is None:
        raise ValueError(f"부품이 없습니다: {part}")
    t = _kind_of(kind)
    if t is None:
        raise ValueError(f"더할 수 없는 작업 종류: {kind} (되는 것: {', '.join(M.FEATURES[x][0] for x in ADDABLE)})")
    env = env if env is not None else M.eval_params(doc)[0]
    over = {}
    for k, v in (params or {}).items():
        key = _param_key(t, k)
        if key is None:
            raise ValueError(f"{M.FEATURES[t][0]} 에 없는 치수: {k}")
        dv = M.FEATURES[t][1][key]
        if isinstance(dv, (int, float)):
            if isinstance(v, str) and v.strip().startswith("="):
                M.resolve(v.strip(), env)   # 식이 맞는지
                v = v.strip()
            else:
                try:
                    v = float(v)
                except (TypeError, ValueError):
                    raise ValueError(f"{k} 값이 숫자가 아닙니다: {v}") from None
                if not math.isfinite(v):
                    raise ValueError(f"{k} 값이 이상합니다: {v}")
        elif isinstance(dv, list):
            raise ValueError(f"{k} 는 말로 정할 수 없습니다(화면에서 골라 주세요)")
        elif dv == "" and isinstance(v, (int, float)):   # 비워 두면 자동인 칸(바닥 높이 z0 · 중립면): 숫자도 받는다
            v = float(v)
        elif isinstance(dv, str) and not isinstance(v, str):
            raise ValueError(f"{k} 값은 글이어야 합니다")
        over[key] = v
    f = M.new_feature(p, t, **over)
    T.auto_tag(doc)
    key = f["tag"]["key"] if f.get("tag") else f["name"]
    spec = spec_text(f)
    new = "새로" + (f" ({spec})" if spec else "")
    return {"kind": "add", "addr": f"{part}/{key}", "part": part, "fid": f["id"], "note": "더함", "old": "없음", "new": new,
            "text": f"{part}/{key} {new}"}


def set_suppressed(doc, target, off):
    """작업 끄기(빼기) · 다시 켜기 — 지우지 않는다."""
    p, f = _find_feature(doc, target)
    key = (f.get("tag") or {}).get("key") or f["name"]
    if bool(f.get("suppressed")) == off:
        raise ValueError(f"{p['name']}/{key} 는 이미 {'꺼져' if off else '켜져'} 있습니다")
    f["suppressed"] = off
    old, new = _on_off(not off), _on_off(off)
    return {"kind": "off" if off else "on", "addr": f"{p['name']}/{key}", "part": p["name"], "fid": f["id"],
            "note": "뺌(꺼 둠 — 다시 켤 수 있음)" if off else "다시 켬", "old": old, "new": new,
            "text": f"{p['name']}/{key} {old} → {new}"}


def apply_command(doc, item, env=None):
    """명령 하나 실행: 치수 고치기(T.command) · 더하기 · 빼기 · 다시 켜기."""
    kind = command_kind(item)
    if kind == "dim":
        return T.command(doc, item, env if env is not None else M.eval_params(doc)[0])
    if kind == "add":
        return add_feature(doc, str(item.get("part", "")), str(item["add"]), item.get("params") or {}, env)
    if kind in ("off", "on"):
        target = item[kind] if isinstance(item, dict) else (_ON if kind == "on" else _OFF).match(item).group(1)
        return set_suppressed(doc, str(target), kind == "off")
    raise ValueError(f"모르는 명령: {cmd_text(item)}")


def restore(doc, snap):
    """앱이 쥔 문서 객체는 그대로 두고 속만 snap 으로."""
    for k in list(doc):
        if k not in snap:
            del doc[k]
    doc.update(copy.deepcopy(snap))


def plan(doc, text, model=None):
    """말 한 줄 → 검사한 계획. model(prompt) 가 없으면 ask_model(아직 연결 안 됨)."""
    ans = (model or ask_model)(build_prompt(doc, text))
    return check_plan(doc, ans)
