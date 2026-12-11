# hutia_live 자체 시험 — 두 사람(철수 · 영희)이 같은 공유 공간을 쓰는 상황을 흉내 낸다.
import copy, os, shutil, sys, tempfile, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_live as L
import hutia_model as M

ok = bad = 0


def check(name, cond, info=""):
    global ok, bad
    if cond:
        ok += 1; print("통과", name, info)
    else:
        bad += 1; print("실패", name, info)


class Clock:
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t


t0 = time.time()
root = tempfile.mkdtemp(prefix="hutia_live_")
clk = Clock()
A, B = L.Space(root, "철수", clk), L.Space(root, "영희", clk)


def doc2():
    d = M.new_doc(); d["parts"].append(M.new_part("뚜껑"))
    M.new_feature(d["parts"][0], list(M.FEATURES)[0]); return d


da = doc2(); db = copy.deepcopy(da)

# 들어옴
A.heartbeat("H410", "부품.1"); B.heartbeat("H410", "뚜껑")
check("두 사람 들어옴", sorted(o["user"] for o in A.online()) == ["영희", "철수"])
r = A.join(da); check("처음 올림 2개", sorted(r["sent"]) == ["뚜껑", "부품.1"], r)
r = B.join(db); check("뒤에 온 사람은 받기만", r["sent"] == [] and sorted(r["pulled"]["updated"]) == ["뚜껑", "부품.1"], r)
check("받은 뒤 고친 것 없음", B.changed(db) == [])

# 잠금
check("철수 잠금", A.lock("부품.1"))
check("영희는 못 잠금", not B.lock("부품.1"))
check("영희는 못 고침", not B.can_edit("부품.1") and A.can_edit("부품.1"))
db["parts"][0]["color"] = "#ff0000"
r = B.publish(db); check("잠긴 부품은 안 올라감", r["locked"] == ["부품.1"] and r["sent"] == [], r)
db["parts"][0]["color"] = None

# 올리기 → 받기
da["parts"][0]["material"] = "PP"; da["parts"][0]["placement"]["x"] = 12.5
r = A.publish(da, note="재질 PP"); check("철수 올림", r["sent"] == ["부품.1"], r)
ev = B.events(); check("영희에게 소식", any(e["kind"] == "올림" and e["part"] == "부품.1" and e["user"] == "철수" for e in ev),
                       [e["kind"] for e in ev])
check("내 소식은 안 보임", all(e["user"] != "영희" for e in ev))
r = B.pull(db); check("영희가 받음", r["updated"] == ["부품.1"] and db["parts"][0]["material"] == "PP"
                      and db["parts"][0]["placement"]["x"] == 12.5, r)
check("다시 받으면 없음", B.pull(db) == {"updated": [], "added": [], "conflict": []})

# 충돌: 둘 다 뚜껑을 고침(잠금 없이)
da["parts"][1]["material"] = "ABS"; db["parts"][1]["material"] = "트라이탄"
check("철수 먼저 올림", A.publish(da)["sent"] == ["뚜껑"])
r = B.pull(db); check("영희 받기 → 충돌(내 고침 지킴)", r["conflict"] == ["뚜껑"] and db["parts"][1]["material"] == "트라이탄", r)
r = B.publish(db); check("영희 올리기 → 충돌", r["conflict"] == ["뚜껑"] and r["sent"] == [], r)
check("남의 것 받기", B.take_theirs(db, "뚜껑") and db["parts"][1]["material"] == "ABS" and B.changed(db) == [])

# 새 부품
da["parts"].append(M.new_part("패킹")); A.publish(da, note="패킹 추가")
r = B.pull(db); check("새 부품 들어옴", r["added"] == ["패킹"] and [p["name"] for p in db["parts"]][-1] == "패킹", r)

# 문서 공통(파라미터)
da["params"] = [{"name": "T", "expr": "2"}]; da["parts"][2]["hidden"] = True
A.publish(da); B.pull(db)
check("파라미터 같이 감", db["params"] == [{"name": "T", "expr": "2"}], db["params"])

# 나간 사람 잠금 가져오기
clk.t += L.STALE + 1; B.heartbeat("H410", "부품.1")
check("철수 나감(시간 지남)", [o["user"] for o in B.online()] == ["영희"])
check("나간 사람 잠금 가져옴", B.lock("부품.1") and B.lock_owner("부품.1") == "영희")
A.heartbeat("H410")
check("철수 돌아와도 영희 잠금", not A.lock("부품.1"))
check("남의 잠금은 못 풂", not A.unlock("부품.1"))
check("영희 풂", B.unlock("부품.1") and B.lock_owner("부품.1") is None)

# 동시에 잠금 — 한 사람만
res = []
sp = [L.Space(root, f"사람{i}", clk) for i in range(8)]
for s in sp: s.heartbeat("H410")
th = [threading.Thread(target=lambda s=s: res.append((s.user, s.lock("스크류")))) for s in sp]
for t in th: t.start()
for t in th: t.join()
check("8명 동시 잠금 → 1명만", sum(1 for _, g in res if g) == 1, res)

# 코멘트
c = B.comment("뚜껑", "살두께 1.2 너무 얇음", at=(10, 0, 5))
A.comment("뚜껑", "1.5로 올리겠습니다", reply_to=c["id"])
check("코멘트 2개", len(A.comments("뚜껑")) == 2)
A.resolve(c["id"])
check("해결하면 안 푼 것 1개", len(B.comments("뚜껑", open_only=True)) == 1)
try:
    A.comment("뚜껑", "  "); check("빈 코멘트 거절", False)
except ValueError:
    check("빈 코멘트 거절", True)

s = A.summary()
check("상황판", set(s["parts"]) == {"부품.1", "뚜껑", "패킹"} and s["parts"]["패킹"]["by"] == "철수" and s["open_comments"].get("뚜껑") == 1, s)

# .hutia 저장에 내 쪽 기록(_live)은 안 들어감
fn = os.path.join(root, "t.hutia"); M.save(db, fn); d2 = M.load(fn)
check("저장 파일에 _live 없음", "_live" not in d2 and d2["parts"][0]["material"] == "PP")

# 나가기
B.lock("뚜껑"); B.leave()
check("나가면 잠금 풀림", A.lock_owner("뚜껑") is None and "영희" not in [o["user"] for o in A.online()])
try:
    L.Space(root, " "); check("이름 없으면 거절", False)
except ValueError:
    check("이름 없으면 거절", True)

shutil.rmtree(root, ignore_errors=True)
print(f"\n{ok}/{ok + bad} 통과 · {time.time() - t0:.1f}s")
sys.exit(1 if bad else 0)
