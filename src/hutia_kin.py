# 휴티아 기구학(카티아 DMU Kinematics 같은 것) — 김호철 2026-12-10, 곽두팔 msg_4722c64f
#   조인트  doc["kin"]["joints"] = [{id, type, base, move, o, d, …}] — 축 o · d 는 처음 자리(조립 좌표) 기준
#     revolute(회전 °) · prismatic(미끄럼 mm) · cylindrical(회전 ° + 미끄럼 mm, 값 둘) · screw(회전 ° → 축 따라 pitch mm/바퀴)
#     gear(조인트 j1 회전 → j2 회전 = ratio × j1, 맞물리면 ratio 는 −잇수1/잇수2) · rack(회전 j1 → 미끄럼 j2 = r × 라디안)
#   몸   부품마다 어느 조인트의 move 몸에 붙어 같이 움직이는지 — bodies(doc) (조인트 move + 「같이 움직임」 follow 목록)
#   구동  pose(doc, built, {조인트 id: 값}) → {부품 번호: 새 자리} · simulate(…, drive, steps) → 칸마다 자리 · 간섭
#   H410 처럼 조인트가 없는 조립: auto_revolute(doc, built, 부품) — 가장 넓은 원통 축 둘레 회전 + 끼움 · 맞닿음 구속으로 매달린 부품을 follow 로
import math

import numpy as np

import hutia_model as M
import hutia_assembly as A

TYPES = {"revolute": "회전", "prismatic": "미끄럼", "cylindrical": "원통", "screw": "나사", "gear": "기어", "rack": "랙"}
MOTOR = ("revolute", "prismatic", "cylindrical", "screw")   # 몸을 움직이는 조인트(기어 · 랙은 두 조인트를 묶기만)


def kin(doc):
    return doc.setdefault("kin", {"joints": []})


def _jid(doc):
    ids = {j["id"] for j in kin(doc)["joints"]}
    n = 1
    while f"J{n}" in ids:
        n += 1
    return f"J{n}"


def add_joint(doc, type, base=None, move=None, o=(0, 0, 0), d=(0, 0, 1), follow=(), **kw):
    """조인트 하나 더하기. base=None 이면 바닥(움직이지 않음)에 대한 조인트. 기어 · 랙은 j1 · j2(조인트 id)와 ratio · r."""
    if type not in TYPES:
        raise ValueError(f"모르는 조인트: {type}")
    j = {"id": _jid(doc), "type": type, "base": base, "move": move}
    if type in MOTOR:
        L = math.sqrt(sum(c * c for c in d)) or 1.0
        j.update(o=[float(c) for c in o], d=[float(c) / L for c in d], follow=list(follow))
    if type == "screw":
        j["pitch"] = float(kw.pop("pitch", 1.0))
    if type == "gear":
        j.update(j1=kw.pop("j1"), j2=kw.pop("j2"), ratio=float(kw.pop("ratio", -1.0)))
    if type == "rack":
        j.update(j1=kw.pop("j1"), j2=kw.pop("j2"), r=float(kw.pop("r", 10.0)))
    for k in ("lo", "hi", "lo2", "hi2", "name"):
        if k in kw:
            j[k] = kw.pop(k)
    kin(doc)["joints"].append(j)
    return j


def joint(doc, jid):
    return next((j for j in kin(doc)["joints"] if j["id"] == jid), None)


def describe(j):
    t = TYPES[j["type"]]
    if j["type"] == "gear":
        return f"{j['id']} 기어: {j['j1']} → {j['j2']} × {j['ratio']:g}"
    if j["type"] == "rack":
        return f"{j['id']} 랙: {j['j1']}(회전) → {j['j2']}(미끄럼) 반지름 {j['r']:g} mm"
    s = f"{j['id']} {t}: {j.get('base') or '바닥'} ↔ {j['move']}"
    if j.get("follow"):
        s += f" (같이 {len(j['follow'])}개)"
    if j["type"] == "screw":
        s += f" 피치 {j['pitch']:g} mm"
    return s


# ───────── 값 풀기(기어 · 랙으로 묶인 값) ─────────
def values(doc, drive):
    """drive {조인트 id: 값} → 모든 움직임 조인트 값 {id: (각 °, 거리 mm)}. 기어 · 랙은 drive 에 든 쪽에서 남은 쪽으로 흘린다(거꾸로도)."""
    js = kin(doc)["joints"]
    val = {}
    for jid, v in drive.items():
        j = joint(doc, jid)
        if j is None or j["type"] not in MOTOR:
            continue
        if j["type"] == "prismatic":
            val[jid] = (0.0, float(v))
        elif j["type"] == "cylindrical":
            a, s = (v if isinstance(v, (list, tuple)) else (v, 0.0)); val[jid] = (float(a), float(s))
        else:
            val[jid] = (float(v), 0.0)
    for _ in range(len(js) + 1):
        ch = False
        for j in js:
            if j["type"] not in ("gear", "rack"):
                continue
            a, b = j["j1"], j["j2"]
            if j["type"] == "gear":
                if a in val and b not in val:
                    val[b] = (val[a][0] * j["ratio"], 0.0); ch = True
                elif b in val and a not in val and j["ratio"]:
                    val[a] = (val[b][0] / j["ratio"], 0.0); ch = True
            else:   # 랙: 회전 a ° → 미끄럼 b mm
                if a in val and b not in val:
                    val[b] = (0.0, math.radians(val[a][0]) * j["r"]); ch = True
                elif b in val and a not in val and j["r"]:
                    val[a] = (math.degrees(val[b][1] / j["r"]), 0.0); ch = True
        if not ch:
            break
    return val


def _T(R=None, t=(0, 0, 0)):
    T = np.eye(4)
    if R is not None:
        T[:3, :3] = np.array(R, float)
    T[:3, 3] = t
    return T


def _joint_T(j, a, s):
    """조인트 값(각 a °, 거리 s mm)의 움직임(처음 자리 조립 좌표에서 4×4)."""
    o, d = np.array(j["o"]), np.array(j["d"])
    if j["type"] == "screw":
        s = j["pitch"] * a / 360.0
    R = np.array(M.axis_matrix(tuple(d), a)) if a else np.eye(3)
    return _T(R, o - R @ o + d * s)


def pose_T(doc, drive):
    """부품 이름 → 4×4 움직임(처음 자리에서). 조인트 base 몸이 움직이면 move 몸은 그 위에 더 움직인다(사슬)."""
    val = values(doc, drive)
    js = [j for j in kin(doc)["joints"] if j["type"] in MOTOR]
    Tb = {}   # 부품 이름 → 움직임
    done = set()
    for _ in range(len(js) + 1):
        for j in js:
            if j["id"] in done:
                continue
            base_T = np.eye(4)
            if j.get("base"):
                if any(j["base"] in ([k["move"]] + k.get("follow", [])) for k in js if k["id"] not in done and k is not j):
                    continue   # base 몸이 아직 안 풀림
                base_T = Tb.get(j["base"], np.eye(4))
            a, s = val.get(j["id"], (0.0, 0.0))
            T = base_T @ _joint_T(j, a, s)
            for n in [j["move"]] + j.get("follow", []):
                Tb[n] = T
            done.add(j["id"])
    return Tb


def moved_placement(pl, T):
    R = T[:3, :3]; t = T[:3, 3]
    out = dict(pl)
    p = np.array([pl["x"], pl["y"], pl["z"]], float); q = R @ p + t
    out["x"], out["y"], out["z"] = (float(c) for c in q)
    return M.set_rot(out, (R @ np.array(M.rot_matrix(pl))).tolist())


def pose(doc, drive):
    """{부품 번호: 새 자리} — 움직이는 부품만."""
    Tb = pose_T(doc, drive); out = {}
    for i, p in enumerate(doc["parts"]):
        T = Tb.get(p["name"])
        if T is not None and not np.allclose(T, np.eye(4)):
            out[i] = moved_placement(p["placement"], T)
    return out


def moving_parts(doc):
    return {n for j in kin(doc)["joints"] if j["type"] in MOTOR for n in [j["move"]] + j.get("follow", [])}


# ───────── 간섭(움직이는 동안) ─────────
def clashes(doc, built, pls, base_hits=None, tol=0.1):
    """자리 pls(바뀐 부품만)에서 움직이는 부품 ↔ 다른 부품(다른 몸) 파고듦. 처음 자리에서 이미 겹친 짝(base_hits)은
    더 깊어졌을 때만. [(a, b, 깊이 mm)]"""
    import hutia_asm_perf as PF
    names = [p["name"] for p in doc["parts"]]
    body = {}
    for j in kin(doc)["joints"]:
        if j["type"] in MOTOR:
            for n in [j["move"]] + j.get("follow", []):
                body[n] = j["id"]
    live = [i for i, (p, b) in enumerate(zip(doc["parts"], built)) if b[0] is not None and not p.get("hidden")]
    P = {i: pls.get(i, doc["parts"][i]["placement"]) for i in live}
    box = {i: PF.wbb({"placement": P[i]}, built[i][0]) for i in live}

    def over(A_, B_):
        return A_.xmin <= B_.xmax and B_.xmin <= A_.xmax and A_.ymin <= B_.ymax and B_.ymin <= A_.ymax and A_.zmin <= B_.zmax and B_.zmin <= A_.zmax
    out = []
    mv = [i for i in live if i in pls]
    for i in mv:
        for j in live:
            if j == i or (j in pls and j < i) or body.get(names[i]) == body.get(names[j]) or not over(box[i], box[j]):
                continue
            dep, _near = PF.penetration(built[i][0], P[i], built[j][0], P[j], tol)
            b0 = (base_hits or {}).get(frozenset((names[i], names[j])), 0.0)
            if dep > max(tol, b0 + tol):
                out.append((names[i], names[j], round(dep, 2)))
    return out


def home_hits(doc, built, tol=0.1):
    """처음 자리에서 움직일 부품이 이미 파고든 깊이(원본 겹침은 움직임 탓이 아니다)."""
    import hutia_asm_perf as PF
    names = [p["name"] for p in doc["parts"]]; mv = moving_parts(doc); out = {}
    live = [i for i, (p, b) in enumerate(zip(doc["parts"], built)) if b[0] is not None and not p.get("hidden")]
    for i in live:
        if names[i] not in mv:
            continue
        bi = PF.wbb(doc["parts"][i], built[i][0])
        for j in live:
            if j == i:
                continue
            bj = PF.wbb(doc["parts"][j], built[j][0])
            if not (bi.xmin <= bj.xmax and bj.xmin <= bi.xmax and bi.ymin <= bj.ymax and bj.ymin <= bi.ymax and bi.zmin <= bj.zmax and bj.zmin <= bi.zmax):
                continue
            dep, _ = PF.penetration(built[i][0], doc["parts"][i]["placement"], built[j][0], doc["parts"][j]["placement"], tol)
            if dep > 0:
                out[frozenset((names[i], names[j]))] = dep
    return out


def simulate(doc, built, jid, v0, v1, steps=12, check=True, log=None):
    """구동 명령: 조인트 jid 를 v0 → v1 로 steps 칸. 칸마다 {v, pls, hits}. 처음 자리 겹침은 빼고 새로 생긴 간섭만."""
    base = home_hits(doc, built) if check else {}
    out = []
    for k in range(steps + 1):
        v = v0 + (v1 - v0) * k / steps
        pls = pose(doc, {jid: v})
        hits = clashes(doc, built, pls, base) if check else []
        out.append({"v": v, "pls": pls, "hits": hits})
        if log:
            log(k, steps, out[-1])
    return out


# ───────── 조인트 없는 조립에서 회전 조인트 만들기(H410 스크류 등) ─────────
FIT = ("coaxial", "contact")


def followers(doc, root):
    """root 에 끼움(같은 축) · 맞닿음 구속으로 매달린 부품 — 그 부품의 강한 구속(가운데 맞춤 · 틈 둔 곡면 말고) 기준이 모두
    이미 같이 움직이는 부품이고, 같은 축 구속이 하나는 있어야 한다(덮개처럼 얹히기만 한 부품은 안 딸려 감)."""
    ms = doc.get("mates", []); got = [root]; ch = True
    fixed = {m["move"] for m in ms if m["type"] == "fix"}
    while ch:
        ch = False
        for p in doc["parts"]:
            n = p["name"]
            if n in got or n in fixed:
                continue
            strong = [m for m in ms if m["move"] == n and m.get("base") and m["type"] in FIT]
            if strong and all(m["base"] in got for m in strong) and any(m["type"] == "coaxial" for m in strong):
                got.append(n); ch = True
    return got[1:]


def auto_revolute(doc, built, name):
    """부품 name 을 가장 넓은 원통 축 둘레 회전 조인트로(바닥 = 그 부품의 같은 축 구속 기준) + 매달린 부품 follow."""
    i = A._idx(doc, name)
    p, d = A._axis(M.placed(doc["parts"][i], built[i][0]))
    base = next((m["base"] for m in doc.get("mates", []) if m["move"] == name and m["type"] == "coaxial"), None)
    return add_joint(doc, "revolute", base=base if base and base in {m["move"] for m in doc.get("mates", []) if m["type"] == "fix"} else None,
                     move=name, o=(p.x, p.y, p.z), d=(d.x, d.y, d.z), follow=followers(doc, name))
