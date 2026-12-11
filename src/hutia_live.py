# 휴티아 실시간 협업(곽두팔 2026-12-11) — 3DEXPERIENCE 처럼 여럿이 한 설계를 동시에 열고 고친다. 서버 없이 「공유 공간」 폴더
#   (OneDrive · SharePoint 동기화 폴더 · 사내 공유 드라이브)를 같이 쓴다. 파일을 하나씩 바꾸고 os.replace 로 통째 갈아 끼워
#   동기화 중에 반쯤 쓴 파일을 읽지 않게 한다.
#   공간/presence/<사람>.json   누가 지금 켜 있나 · 어느 부품을 보나(HEARTBEAT 초마다, STALE 초 지나면 나감)
#   공간/locks/<부품>.json       부품 편집 잠금(체크아웃) — 한 사람만. 주인이 나가면(STALE) 남이 가져올 수 있다
#   공간/parts/<부품>.json       마지막에 올린 부품 {"seq", "by", "t", "note", "part"} — 부품 단위로 합친다
#   공간/doc.json                문서 공통(파라미터 · 짝 · 부품 순서) {"seq", "by", "t", "data"}
#   공간/feed.jsonl              무슨 일이 있었나(올림 · 잠금 · 풂 · 코멘트 · 들어옴) — 한 줄 하나
#   공간/comments.jsonl          부품 코멘트 · 표시(점 · 면), 해결 표시
#   내 쪽 기록은 doc["_live"] 에 둔다(밑줄이라 .hutia 에 저장 안 됨): 부품마다 받은 seq 와 그때 모양(해시) — 내가 고친 것인지 가른다.
import hashlib
import json
import os
import re
import time
import uuid

HEARTBEAT, STALE = 5.0, 30.0
_COMMON = ("params", "mates", "units")


class Locked(PermissionError):
    """남이 잠근 부품을 올리려 함."""


class Conflict(RuntimeError):
    """내가 받은 뒤 남이 먼저 올린 부품을 나도 고침 — 받기(pull) 뒤 다시 올리거나 force."""


def _key(name):
    k = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name)).strip("._") or "부품"
    return k[:60] + "-" + hashlib.sha1(str(name).encode("utf-8")).hexdigest()[:8]


def _clean(obj):
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items() if not str(k).startswith("_")}
    if isinstance(obj, list):
        return [_clean(v) for v in obj]
    return obj


def _common(doc):
    return {k: _clean(doc.get(k)) for k in _COMMON}


def _hash(obj):
    return hashlib.sha1(json.dumps(_clean(obj), ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _write(path, data):
    tmp = f"{path}.{uuid.uuid4().hex[:6]}.tmp"
    with open(tmp, "w", encoding="utf-8") as fp:
        json.dump(data, fp, ensure_ascii=False)
    for i in range(20):  # 윈도에서 남이 막 읽는 중이면 잠깐 막힌다
        try:
            os.replace(tmp, path); return
        except PermissionError:
            time.sleep(0.05 * (i + 1))
    os.remove(tmp); raise PermissionError(f"쓰지 못함: {path}")


def _read(path, default=None):
    for i in range(5):
        try:
            with open(path, encoding="utf-8") as fp:
                return json.load(fp)
        except FileNotFoundError:
            return default
        except (PermissionError, json.JSONDecodeError):  # 동기화 · 쓰기 중 — 잠깐 뒤 다시
            time.sleep(0.05 * (i + 1))
    return default


class Space:
    """공유 공간 하나. user = 내 이름(사람마다 달라야 한다)."""

    def __init__(self, root, user, clock=time.time):
        if not user or not str(user).strip():
            raise ValueError("내 이름이 필요합니다")
        self.root, self.user, self.now = root, str(user).strip(), clock
        for d in ("presence", "locks", "parts"):
            os.makedirs(os.path.join(root, d), exist_ok=True)
        self.feed_path = os.path.join(root, "feed.jsonl")
        self.cmt_path = os.path.join(root, "comments.jsonl")
        self._feed_pos = 0

    # ───────── 들어와 있는 사람 ─────────
    def heartbeat(self, doc_name="", part=None, note=""):
        p = os.path.join(self.root, "presence", _key(self.user) + ".json")
        first = not os.path.exists(p) or self.now() - (_read(p, {}) or {}).get("t", 0) > STALE
        _write(p, {"user": self.user, "t": self.now(), "doc": doc_name, "part": part, "note": note})
        if first:
            self._event("들어옴", None, doc_name)

    def leave(self):
        p = os.path.join(self.root, "presence", _key(self.user) + ".json")
        for name in self.my_locks():
            self.unlock(name)
        if os.path.exists(p):
            os.remove(p)
        self._event("나감", None, "")

    def online(self):
        out, d = [], os.path.join(self.root, "presence")
        for f in sorted(os.listdir(d)):
            r = _read(os.path.join(d, f)) if f.endswith(".json") else None
            if r and self.now() - r.get("t", 0) <= STALE:
                out.append(r)
        return out

    def _alive(self, user):
        if user == self.user:
            return True
        r = _read(os.path.join(self.root, "presence", _key(user) + ".json"))
        return bool(r) and self.now() - r.get("t", 0) <= STALE

    # ───────── 부품 잠금(체크아웃) ─────────
    def _lock_path(self, part):
        return os.path.join(self.root, "locks", _key(part) + ".json")

    def lock_owner(self, part):
        r = _read(self._lock_path(part))
        return r.get("user") if r else None

    def lock(self, part, take_stale=True):
        """잠금. 성공하면 True. 남이 잡고 있으면 False(그 사람이 나갔으면 take_stale 로 가져옴)."""
        p = self._lock_path(part)
        data = json.dumps({"part": part, "user": self.user, "t": self.now()}, ensure_ascii=False)
        try:
            fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            owner = self.lock_owner(part)
            if owner == self.user:
                return True
            if owner and self._alive(owner):
                return False
            if not take_stale:
                return False
            _write(p, {"part": part, "user": self.user, "t": self.now()})
            self._event("잠금 가져옴", part, f"{owner or '?'} 나감")
            return self.lock_owner(part) == self.user
        with os.fdopen(fd, "w", encoding="utf-8") as fp:
            fp.write(data)
        self._event("잠금", part, "")
        return True

    def unlock(self, part):
        if self.lock_owner(part) != self.user:
            return False
        try:
            os.remove(self._lock_path(part))
        except FileNotFoundError:
            pass
        self._event("풂", part, "")
        return True

    def locks(self):
        d = os.path.join(self.root, "locks")
        return {r["part"]: r["user"] for r in (_read(os.path.join(d, f)) for f in os.listdir(d) if f.endswith(".json")) if r}

    def my_locks(self):
        return [p for p, u in self.locks().items() if u == self.user]

    def can_edit(self, part):
        owner = self.lock_owner(part)
        return owner in (None, self.user) or not self._alive(owner)

    # ───────── 올리기 · 받기 ─────────
    @staticmethod
    def _state(doc):
        return doc.setdefault("_live", {"seq": {}, "hash": {}, "doc_seq": 0, "doc_hash": None})

    def _remote(self, part):
        return _read(os.path.join(self.root, "parts", _key(part) + ".json"))

    def changed(self, doc):
        """내가 받은 뒤(또는 처음부터) 고친 부품 이름들."""
        st = self._state(doc)
        return [p["name"] for p in doc["parts"] if st["hash"].get(p["name"]) != _hash(p)]

    def publish(self, doc, parts=None, note="", force=False):
        """고친 부품을 공간에 올린다. 돌려줌 {"sent": [...], "locked": [...], "conflict": [...]}.
        남이 잠근 부품은 안 올림(locked). 내가 받은 뒤 남이 먼저 올렸으면 안 올림(conflict) — pull 뒤 다시, 또는 force."""
        st, res = self._state(doc), {"sent": [], "locked": [], "conflict": []}
        want = set(parts) if parts is not None else set(self.changed(doc))
        for p in doc["parts"]:
            name = p["name"]
            if name not in want:
                continue
            if not self.can_edit(name):
                res["locked"].append(name); continue
            r = self._remote(name)
            if r and r["seq"] > st["seq"].get(name, 0) and r.get("by") != self.user and not force:
                res["conflict"].append(name); continue
            seq = (r["seq"] if r else 0) + 1
            _write(os.path.join(self.root, "parts", _key(name) + ".json"),
                   {"seq": seq, "by": self.user, "t": self.now(), "note": note, "part": _clean(p)})
            st["seq"][name], st["hash"][name] = seq, _hash(p)
            res["sent"].append(name)
            self._event("올림", name, note, seq=seq)
        h = _hash(_common(doc))
        if res["sent"] or (h != st.get("doc_hash") and parts is None):
            common = _common(doc) | {"order": [p["name"] for p in doc["parts"]]}
            r = _read(os.path.join(self.root, "doc.json"))
            if r and r["seq"] > st.get("doc_seq", 0) and r.get("by") != self.user and not force:
                res["conflict"].append("(문서 공통)")
            else:
                seq = (r["seq"] if r else 0) + 1
                _write(os.path.join(self.root, "doc.json"), {"seq": seq, "by": self.user, "t": self.now(), "data": common})
                st["doc_seq"], st["doc_hash"] = seq, h
        return res

    def pull(self, doc):
        """남이 올린 새 부품을 내 문서에 합친다. 내가 고치는 중인 부품은 건드리지 않고 conflict 로 돌려준다.
        돌려줌 {"updated": [...], "added": [...], "conflict": [...]}."""
        st, res = self._state(doc), {"updated": [], "added": [], "conflict": []}
        mine = {p["name"]: i for i, p in enumerate(doc["parts"])}
        d = os.path.join(self.root, "parts")
        for f in sorted(os.listdir(d)):
            r = _read(os.path.join(d, f)) if f.endswith(".json") else None
            if not r:
                continue
            name = r["part"]["name"]
            if r["seq"] <= st["seq"].get(name, 0):
                continue
            if name in mine:
                cur = doc["parts"][mine[name]]
                edited = st["hash"].get(name) not in (None, _hash(cur)) or (name not in st["hash"] and _hash(cur) != _hash(r["part"]))
                if edited and _hash(cur) != _hash(r["part"]):
                    res["conflict"].append(name); continue
                keep = {k: v for k, v in cur.items() if k.startswith("_") and k not in ("_built", "_cache")}
                doc["parts"][mine[name]] = dict(r["part"], **keep)
                res["updated"].append(name)
            else:
                doc["parts"].append(dict(r["part"])); mine[name] = len(doc["parts"]) - 1
                res["added"].append(name)
            st["seq"][name], st["hash"][name] = r["seq"], _hash(r["part"])
        r = _read(os.path.join(self.root, "doc.json"))
        if r and r["seq"] > st.get("doc_seq", 0):
            if st.get("doc_hash") not in (None, _hash(_common(doc))) and _hash(_common(doc)) != _hash({k: r["data"].get(k) for k in _COMMON}):
                res["conflict"].append("(문서 공통)")
            else:
                for k in _COMMON:
                    if k in r["data"] and r["data"][k] is not None:
                        doc[k] = r["data"][k]
                order = {n: i for i, n in enumerate(r["data"].get("order", []))}
                doc["parts"].sort(key=lambda p: order.get(p["name"], len(order)))
                st["doc_seq"], st["doc_hash"] = r["seq"], _hash(_common(doc))
        return res

    def take_theirs(self, doc, name):
        """충돌 난 부품을 남의 것으로 바꾼다(내 고침 버림)."""
        r = self._remote(name)
        if not r:
            return False
        for i, p in enumerate(doc["parts"]):
            if p["name"] == name:
                doc["parts"][i] = dict(r["part"])
        st = self._state(doc)
        st["seq"][name], st["hash"][name] = r["seq"], _hash(r["part"])
        return True

    def join(self, doc):
        """처음 들어올 때: 공간에 있는 것을 받고, 공간에 없는 내 부품은 올린다."""
        got = self.pull(doc)
        have = {f for f in os.listdir(os.path.join(self.root, "parts"))}
        new = [p["name"] for p in doc["parts"] if _key(p["name"]) + ".json" not in have]
        sent = self.publish(doc, parts=new, note="처음 올림") if new else {"sent": []}
        return {"pulled": got, "sent": sent["sent"]}

    # ───────── 소식 · 코멘트 ─────────
    def _append(self, path, rec):
        line = json.dumps(rec, ensure_ascii=False) + "\n"
        for i in range(20):
            try:
                with open(path, "a", encoding="utf-8") as fp:
                    fp.write(line)
                return rec
            except PermissionError:
                time.sleep(0.05 * (i + 1))
        return rec

    def _event(self, kind, part, text, **kw):
        return self._append(self.feed_path, dict({"t": self.now(), "user": self.user, "kind": kind, "part": part, "text": text}, **kw))

    def events(self, only_new=True, others=True):
        """소식. only_new 면 지난번 읽은 뒤 것만. others 면 남이 한 일만."""
        if not os.path.exists(self.feed_path):
            return []
        with open(self.feed_path, "rb") as fp:
            if only_new:
                fp.seek(self._feed_pos)
            raw = fp.read()
        end = raw.rfind(b"\n") + 1  # 쓰는 중인 마지막 줄은 다음에
        self._feed_pos = (self._feed_pos if only_new else 0) + end
        out = []
        for ln in raw[:end].decode("utf-8", "replace").splitlines():
            try:
                e = json.loads(ln)
            except json.JSONDecodeError:
                continue
            if not others or e.get("user") != self.user:
                out.append(e)
        return out

    def comment(self, part, text, at=None, reply_to=None):
        """부품 코멘트. at = (x, y, z) 같은 표시 자리(없어도 됨)."""
        if not str(text).strip():
            raise ValueError("코멘트가 비었습니다")
        rec = {"id": uuid.uuid4().hex[:10], "t": self.now(), "user": self.user, "part": part, "text": str(text).strip(),
               "at": list(at) if at else None, "reply_to": reply_to}
        self._append(self.cmt_path, rec)
        self._event("코멘트", part, rec["text"][:80], cid=rec["id"])
        return rec

    def resolve(self, cid):
        self._append(self.cmt_path, {"id": cid, "t": self.now(), "user": self.user, "resolved": True})
        self._event("해결", None, cid)

    def comments(self, part=None, open_only=False):
        if not os.path.exists(self.cmt_path):
            return []
        recs, done = [], set()
        with open(self.cmt_path, encoding="utf-8") as fp:
            for ln in fp:
                try:
                    r = json.loads(ln)
                except json.JSONDecodeError:
                    continue
                if r.get("resolved"):
                    done.add(r["id"])
                else:
                    recs.append(r)
        out = []
        for r in recs:
            r["resolved"] = r["id"] in done
            if (part is None or r["part"] == part) and not (open_only and r["resolved"]):
                out.append(r)
        return out

    def summary(self):
        """한눈 보기(상황판): 들어온 사람 · 잠금 · 부품마다 마지막 올림 · 안 푼 코멘트 수."""
        d = os.path.join(self.root, "parts")
        parts = {}
        for f in os.listdir(d):
            r = _read(os.path.join(d, f)) if f.endswith(".json") else None
            if r:
                parts[r["part"]["name"]] = {"seq": r["seq"], "by": r["by"], "t": r["t"], "note": r.get("note", "")}
        open_c = {}
        for c in self.comments(open_only=True):
            open_c[c["part"]] = open_c.get(c["part"], 0) + 1
        return {"online": [o["user"] for o in self.online()], "locks": self.locks(), "parts": parts, "open_comments": open_c}
