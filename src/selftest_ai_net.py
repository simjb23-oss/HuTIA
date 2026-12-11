# AI 모델 부르기 자가시험 — 로컬 가짜 서버로 정상 답 · 401 · 429 · 시간 초과 · 끊김 · 키 없음 · 화면 비동기 (주철민)
# 실행: engine/venv/Scripts/python.exe -I -X utf8 src/selftest_ai_net.py
# 진짜 Anthropic 서버는 부르지 않는다(API_URL 을 127.0.0.1 로 바꾼다). 가짜 키만 쓴다.
import sys, os, json, time, threading, copy, io, contextlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
import hutia_model as M
import hutia_tags as T
import hutia_sketch as S
import hutia_ai as AI
import hutia_command_ui as CU
AI.CLI_OFF = True   # 이 PC 의 Claude 로그인은 이 시험에서 쓰지 않는다(키 길만 시험)

app = QApplication.instance() or QApplication(sys.argv)
bad = 0
FAKE_KEY = "sk-test-0000-fake"


def ok(n, c, m=""):
    global bad
    if not c:
        bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


ANSWER = {"commands": ["드럼 몸통 지름 130으로", "배수 구멍 8개"], "why": "키우고 늘림"}
got = []   # 서버가 받은 (경로, 머리글, 몸)


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("content-length", 0)))
        got.append((self.path, {k.lower(): v for k, v in self.headers.items()}, json.loads(body)))
        if self.path == "/slow":
            time.sleep(2.5)
        code = {"/401": 401, "/429": 429}.get(self.path, 200)
        if self.path == "/garbage":
            out = b"<html>not json"
        elif code == 200:
            out = json.dumps({"id": "msg_x", "type": "message", "role": "assistant",
                              "content": [{"type": "text", "text": json.dumps(ANSWER, ensure_ascii=False)}]}, ensure_ascii=False).encode()
        else:
            out = json.dumps({"type": "error", "error": {"type": "x", "message": "nope"}}).encode()
        try:
            self.send_response(code); self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(out))); self.end_headers(); self.wfile.write(out)
        except OSError:
            pass


srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_address[1]}"


def juicer():
    d = M.new_doc(); d["_path"] = r"C:\Users\철수\비밀\드럼.hutia"
    d["params"] = [{"name": "D", "expr": "110"}, {"name": "T", "expr": "3"}]
    d["parts"] = []
    dr = M.new_part("드럼"); d["parts"].append(dr)
    M.new_feature(dr, "pad", profile="circle", d="=D", depth=100.0)
    M.new_feature(dr, "shell", t="=T", open=">Z")
    M.new_feature(dr, "pattern", d=4.0, r="=D/2-15", n=6.0)
    T.auto_tag(d); S.sync_doc(d)
    return d


def wait_for(cond, ms):
    end = time.time() + ms / 1000
    while not cond() and time.time() < end:
        QTest.qWait(20)
    return cond()


def call(path, **kw):
    AI.API_URL = BASE + path
    try:
        return AI.ask_model(AI.build_prompt(doc, "드럼을 좀 크게 하고 배수 구멍은 늘려 줘")), None
    except Exception as e:
        return None, e


doc = juicer(); orig = copy.deepcopy(doc)
os.environ.pop("HUTIA_AI_MODEL", None)

# 키 없음
os.environ.pop("ANTHROPIC_API_KEY", None)
a, e = call("/ok")
ok("키가 없으면 연결 안 됨(NotImplementedError) · 서버에 안 감", isinstance(e, NotImplementedError) and not got and not AI.connected(), e)

os.environ["ANTHROPIC_API_KEY"] = "sk-가짜 키"
a, e = call("/ok")
ok("키 모양이 이상하면(한글 · 빈칸) 한 줄 안내 · 서버에 안 감", isinstance(e, AI.AIError) and "모양" in str(e) and not got and "가짜" not in str(e), e)
os.environ["ANTHROPIC_API_KEY"] = FAKE_KEY
# 정상
a, e = call("/ok")
ok("정상 답 글을 받음", e is None and json.loads(a) == ANSWER, e)
path, hd, body = got[-1]
ok("머리글: x-api-key · anthropic-version 2023-06-01 · json", hd.get("x-api-key") == FAKE_KEY and hd.get("anthropic-version") == "2023-06-01" and "json" in hd.get("content-type", ""), {k: v for k, v in hd.items() if k != "x-api-key"})
ok("몸: 기본 모델 claude-sonnet-5-5 · max_tokens 1000 · user 글 하나", body["model"] == "claude-sonnet-5-5" and body["max_tokens"] == 1000 and len(body["messages"]) == 1 and body["messages"][0]["role"] == "user", {k: body[k] for k in ("model", "max_tokens")})
sent = json.dumps(body, ensure_ascii=False)
ok("보낸 글에 주소 목록과 사람 말", "드럼/벽.두께" in sent and "배수 구멍은 늘려 줘" in sent)
ok("보낸 글에 파일 경로 · 사용자 이름 · 키 없음", "철수" not in sent and "hutia\\\\" not in sent and ".hutia" not in sent and os.environ.get("USERNAME", "@@") not in sent and FAKE_KEY not in sent)
os.environ["HUTIA_AI_MODEL"] = "claude-haiku-5-5"
call("/ok")
ok("HUTIA_AI_MODEL 로 모델 바꿈", got[-1][2]["model"] == "claude-haiku-5-5")
os.environ.pop("HUTIA_AI_MODEL")

# 실패들 — 한 줄 안내, 키는 안 보임
for p, want in (("/401", "401"), ("/429", "429"), ("/garbage", "읽지 못했습니다")):
    a, e = call(p)
    ok(f"{p[1:]} → AIError 한 줄 「{want}」", isinstance(e, AI.AIError) and want in str(e) and "\n" not in str(e) and FAKE_KEY not in str(e), e)
AI.TIMEOUT = 1
t0 = time.time(); a, e = call("/slow")
ok("시간 초과 → AIError 「초 안에 답이 없습니다」", isinstance(e, AI.AIError) and "초 안에 답이 없습니다" in str(e) and time.time() - t0 < 2.4, (e, round(time.time() - t0, 2)))
AI.TIMEOUT = 30
AI.API_URL = "http://127.0.0.1:9/none"   # 닫힌 자리
try:
    AI.ask_model("x"); e = None
except Exception as ex:
    e = ex
ok("서버에 닿지 못하면 AIError 「닿지 못했습니다」", isinstance(e, AI.AIError) and "닿지 못했습니다" in str(e), e)

# 화면 — 따로 부르기(비동기)
bar = CU.CommandBar(None, doc); bar.resize(900, 260); bar.show()
ok("화면은 기본이 비동기", bar.ai_async is True and bar.ask_model is AI.ask_model)
AI.API_URL = BASE + "/ok"
bar.ai_edit.setText("드럼을 좀 크게 하고 배수 구멍은 늘려 줘"); t0 = time.time(); r = bar.ai_plan()
ok("묻는 동안 화면은 바로 돌아옴 · 묻는 중 안내", r is None and "묻는 중" in bar.ai_lbl.text() and not bar.ai_btn.isEnabled() and time.time() - t0 < 0.5)
wait_for(lambda: bar.ai_plan_now is not None, 5000)
ok("답이 오면 계획 2개 · 실행 단추 켜짐", bar.ai_plan_now and len(bar.ai_plan_now["ok"]) == 2 and bar.ai_run_btn.isEnabled() and bar.ai_btn.isEnabled(), bar.ai_lbl.text())
ok("계획만으로는 문서 그대로", json.dumps(doc, sort_keys=True) == json.dumps(orig, sort_keys=True))
bar.ai_run()
ok("모두 실행 → D 130 · 구멍 8개", doc["params"][0]["expr"] == "130" and doc["parts"][0]["features"][2]["params"]["n"] == 8.0)
bar.undo()
ok("되돌리면 처음과 같음", json.dumps(doc, sort_keys=True) == json.dumps(orig, sort_keys=True))
for p, want in (("/401", "401"), ("/slow", "초 안에")):
    AI.API_URL = BASE + p; AI.TIMEOUT = 1
    bar.ai_edit.setText("드럼 키워 줘"); bar.ai_plan()
    wait_for(lambda: bar.ai_btn.isEnabled(), 5000)
    ok(f"화면 {p[1:]} → 한 줄 안내 · 계획 없음 · 문서 그대로", want in bar.ai_lbl.text() and bar.ai_plan_now is None and not bar.ai_run_btn.isEnabled()
       and json.dumps(doc, sort_keys=True) == json.dumps(orig, sort_keys=True), bar.ai_lbl.text())
AI.TIMEOUT = 30
os.environ.pop("ANTHROPIC_API_KEY")
bar.ai_edit.setText("드럼 키워 줘"); bar.ai_plan(); wait_for(lambda: bar.ai_btn.isEnabled(), 3000)
ok("화면 키 없음 → 연결 안 됨 안내", "연결되지 않았습니다" in bar.ai_lbl.text(), bar.ai_lbl.text())
# 늦게 온 옛 답은 버림
AI.API_URL = BASE + "/ok"; os.environ["ANTHROPIC_API_KEY"] = FAKE_KEY
bar._ai_seq = 5; bar._ai_got(4, json.dumps(ANSWER), None)
ok("늦게 온 옛 답은 버림", bar.ai_plan_now is None)
os.environ.pop("ANTHROPIC_API_KEY")

# 키가 파일 · 화면에 남지 않음
src = open(AI.__file__, encoding="utf-8").read()
ok("소스에 키 모양 글 없음 · 키는 환경 변수에서만", "sk-ant" not in src and 'os.environ.get("ANTHROPIC_API_KEY"' in src)
ok("화면 글에 키 없음", FAKE_KEY not in bar.ai_lbl.text() + bar.result_lbl.text())

srv.shutdown()
print("결과:", "모두 통과" if not bad else f"실패 {bad}개")
sys.exit(1 if bad else 0)
