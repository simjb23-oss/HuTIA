# 휴티아 기구학 — 평면 조인트(Planar Joint, 카티아 DMU Kinematics) (김일 2026-12-11, 곽두팔 배분 기구학 ③)
#   hutia_kin · hutia_kin2 는 고치지 않고 감싼다(install()). 평면 조인트 = 움직이는 몸이 한 평면 위에서
#   미끄럼 둘(u · v, mm) + 그 평면 법선 둘레 회전 하나(각 °) — 자유도 3.
#   기록: {"type": "planar", "o": 평면 위 점, "d": 평면 법선, "u": 평면 안 첫 방향(없으면 자동), "drive": 0|1|2(한 값 구동 때 쓰는 칸)}
#   구동 값: (각, u, v) 셋 · 또는 수 하나(→ "drive" 칸: 0 = 각 °, 1 = u mm, 2 = v mm).
#   values() 안에서는 (각, (u, v)) 로 들고 다닌다 — hutia_kin.pose_T 의 「a, s = …」 를 안 고치려고.
#   한계: lo · hi = 각, lo2 · hi2 = u, lo3 · hi3 = v.  법칙: "J1" = 각 · "J1.2" = u · "J1.3" = v (식은 t 초).
import math

import numpy as np

import hutia_kin as K
import hutia_model as M

PLANAR = "planar"


def _basis(j):
    d = np.array(j["d"], float); d /= np.linalg.norm(d) or 1.0
    u = j.get("u")
    if u is None:
        a = np.array([1.0, 0, 0]) if abs(d[0]) < 0.9 else np.array([0, 1.0, 0])
        u = a - d * (a @ d)
    u = np.array(u, float); u = u - d * (u @ d); u /= np.linalg.norm(u) or 1.0
    return d, u, np.cross(d, u)


def add_planar(doc, base=None, move=None, o=(0, 0, 0), d=(0, 0, 1), u=None, follow=(), **kw):
    """평면 조인트 하나. o = 평면 위 점, d = 평면 법선, u = 평면 안 첫 방향(없으면 자동)."""
    install()
    j = K.add_joint(doc, PLANAR, base=base, move=move, o=o, d=d, follow=follow, **kw)
    if u is not None:
        j["u"] = list(u)
    _, uu, _ = _basis(j)
    j["u"] = [float(c) for c in uu]; j["drive"] = int(kw.get("drive", 0))
    return j


def split(j, v):
    """구동 값 → (각, u, v)."""
    if isinstance(v, (list, tuple)):
        if len(v) == 2 and isinstance(v[1], (list, tuple)):
            return float(v[0]), float(v[1][0]), float(v[1][1])
        a = list(v) + [0.0] * (3 - len(v))
        return float(a[0]), float(a[1]), float(a[2])
    out = [0.0, 0.0, 0.0]; out[int(j.get("drive", 0))] = float(v)
    return tuple(out)


def planar_T(j, a, uv):
    o = np.array(j["o"], float)
    d, u, w = _basis(j)
    du, dv = (uv if isinstance(uv, (list, tuple)) else (float(uv), 0.0))
    R = np.array(M.axis_matrix(tuple(d), a)) if a else np.eye(3)
    T = np.eye(4); T[:3, :3] = R; T[:3, 3] = o - R @ o + u * du + w * dv
    return T


def install():
    """hutia_kin · hutia_kin2 에 평면 조인트를 더한다(두 번 불러도 한 번)."""
    if getattr(K, "_planar", False):
        return
    K.TYPES[PLANAR] = "평면"
    if PLANAR not in K.MOTOR:
        K.MOTOR = tuple(K.MOTOR) + (PLANAR,)
    o_values, o_jT, o_desc = K.values, K._joint_T, K.describe

    def values(doc, drive):
        pl = {}; rest = {}
        for jid, v in drive.items():
            j = K.joint(doc, jid)
            (pl if j is not None and j["type"] == PLANAR else rest)[jid] = v
        val = o_values(doc, rest)
        for jid, v in pl.items():
            a, du, dv = split(K.joint(doc, jid), v)
            val[jid] = (a, (du, dv))
        return val

    def _joint_T(j, a, s):
        if j["type"] == PLANAR:
            return planar_T(j, a, s)
        return o_jT(j, a, s)

    def describe(j):
        if j["type"] == PLANAR:
            s = f"{j['id']} 평면: {j.get('base') or '바닥'} ↔ {j['move']} 법선 ({', '.join(f'{c:.2g}' for c in j['d'])})"
            if j.get("follow"):
                s += f" (같이 {len(j['follow'])}개)"
            return s + " · 구동 " + ("각", "u", "v")[int(j.get("drive", 0))]
        return o_desc(j)
    K.values, K._joint_T, K.describe = values, _joint_T, describe
    try:
        import hutia_kin2 as K2
        _wrap_kin2(K2)
    except Exception as e:   # 2차가 없는 판에서도 1차는 돈다
        print("평면 조인트: 기구학 2차를 못 감쌈 —", e)
    K._planar = True


def _wrap_kin2(K2):
    o_limit, o_law, o_set_limit, o_set_law = K2.limit_hit, K2.law_drive, K2.set_limit, K2.set_law

    def limit_hit(doc, vals, eps=1e-9):
        rest = {k: v for k, v in vals.items() if (K.joint(doc, k) or {}).get("type") != PLANAR}
        out = o_limit(doc, rest, eps)
        for jid, v in vals.items():
            j = K.joint(doc, jid)
            if j is None or j["type"] != PLANAR:
                continue
            a, (du, dv) = v
            for x, lo, hi, unit in ((a, j.get("lo"), j.get("hi"), "°"), (du, j.get("lo2"), j.get("hi2"), "mm"), (dv, j.get("lo3"), j.get("hi3"), "mm")):
                if lo is not None and x < lo - eps:
                    out.append((jid, x, lo, "최소", unit))
                if hi is not None and x > hi + eps:
                    out.append((jid, x, hi, "최대", unit))
        return out

    def set_limit(doc, jid, lo=None, hi=None, second=False, third=False):
        j = K.joint(doc, jid)
        if j is None or j["type"] != PLANAR or not third:
            return o_set_limit(doc, jid, lo, hi, second)
        if lo is not None and hi is not None and lo > hi:
            raise ValueError("최소가 최대보다 큽니다")
        j["lo3"] = None if lo is None else float(lo); j["hi3"] = None if hi is None else float(hi)
        return j

    def set_law(doc, jid, expr, second=False, third=False):
        j = K.joint(doc, jid)
        if j is None or j["type"] != PLANAR or not third:
            return o_set_law(doc, jid, expr, second)
        laws = K.kin(doc).setdefault("laws", {}); key = jid + ".3"
        if not str(expr).strip():
            laws.pop(key, None); return None
        env = dict(M.eval_params(doc)[0]); env["t"] = 0.0
        M.safe_eval(expr, env)
        laws[key] = str(expr).strip()
        return laws[key]

    def law_drive(doc, t, env=None):
        laws = K.kin(doc).get("laws", {})
        pk = {k: v for k, v in laws.items() if (K.joint(doc, k.split(".")[0]) or {}).get("type") == PLANAR}
        if not pk:
            return o_law(doc, t, env)
        kin = K.kin(doc); saved = kin["laws"]
        kin["laws"] = {k: v for k, v in laws.items() if k not in pk}
        try:
            drv = o_law(doc, t, env)
        finally:
            kin["laws"] = saved
        e = dict(env if env is not None else M.eval_params(doc)[0]); e["t"] = float(t)
        for key, ex in pk.items():
            jid, _, n = key.partition(".")
            cur = list(split(K.joint(doc, jid), drv.get(jid, (0.0, 0.0, 0.0))))
            cur[{"": 0, "2": 1, "3": 2}.get(n, 0)] = float(M.safe_eval(ex, e))
            drv[jid] = tuple(cur)
        return drv
    K2.limit_hit, K2.law_drive, K2.set_limit, K2.set_law = limit_hit, law_drive, set_limit, set_law
