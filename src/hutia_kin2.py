# 휴티아 기구학 2차(카티아 DMU Kinematics 수준) — 김호철 2026-12-10, 곽두팔 msg_de8a8fda
#   ① 구속 → 조인트(Assembly Constraints Conversion): convert(doc, built) → 제안 목록, apply(doc, 제안) → 조인트
#        같은 축 + 축 방향 맞닿음 = 회전 · 같은 축만 = 원통 · 서로 다른 방향 평면 둘 = 미끄럼(두 법선에 수직) ·
#        그보다 많이 묶임(가운데 맞춤 · 각도 · 축에 비스듬한 면 · 세 방향 평면) = 붙음(rigid → 기준 몸을 같이 따라감)
#        방향만 준 가운데 맞춤(axes)은 그 방향만 막는 것으로, 틈 두고 마주본 곡면 점(틈 > 0.05)은 안 막는 것으로 본다
#   ② 한계: 조인트 lo · hi(각 ° 또는 거리 mm), 원통의 거리 쪽은 lo2 · hi2 — limit_hit(doc, 값) 이 넘은 것을 알려 준다
#   ③ 법칙 구동: kin["laws"] = {조인트 id: "360*t"} (원통 거리 쪽은 "J1.2") — 식은 파라미터 표 이름 + t(초)
#   ④ 결과: 점 센서(부품에 붙은 처음 자리 점) → 위치 · 속도 · 가속도(중앙 차분) 그래프 PNG · CSV · 궤적,
#        쓸고 간 부피(움직이는 부품을 칸마다 놓아 합친 입체) STEP
#   ⑤ 영상: 칸마다 그림 PNG → ffmpeg 있으면 MP4, 없으면 GIF
import csv
import math
import os
import shutil
import subprocess
import time

import numpy as np

import hutia_model as M
import hutia_assembly as A
import hutia_kin as K


# ───────── ① 구속 → 조인트 ─────────
def _base_i(doc, m):
    return A._idx(doc, m["base"])


GAP_FREE = 0.05   # 곡면 맞닿음 점의 틈이 이보다 크면 「틈 두고 마주봄」 — 움직임을 막지 않음(mm)


def _plane_normals(doc, built, ms):
    """맞닿음 · 면 맞춤 · 곡면 맞닿음 구속의 기준 쪽 법선(조립 좌표, 단위)."""
    out = []
    for m in ms:
        try:
            a = _base_i(doc, m); pa = doc["parts"][a]
            if m["type"] in ("contact", "flush") and m.get("base_ref"):
                n = A._face(None, m["base_ref"], pa, built[a][0])[1]
                if n is not None:
                    out.append(np.array([n.x, n.y, n.z], float))
            elif m["type"] == "surface":   # 틈 두고 마주본 점(틈 > GAP_FREE)은 닿지 않으니 막지 않는다(1차 followers 와 같은 규칙)
                R = np.array(M.rot_matrix(pa["placement"]))
                for q in m.get("pts", []):
                    if abs(float(q[9])) <= GAP_FREE:
                        out.append(R @ np.array(q[6:9], float))
            elif m["type"] == "center" and m.get("axes"):   # 방향만 맞춘 가운데 맞춤 = 그 방향들만 막음
                for ax in m["axes"]:
                    out.append(np.array(ax, float))
            elif m["type"] in ("stack", "offset", "seat"):
                out.append(np.array([0.0, 0.0, 1.0]))
        except Exception:
            continue
    return [v / (np.linalg.norm(v) or 1.0) for v in out]


def _rank(ns, tol=0.05):
    """법선 묶음이 막는 방향 수(0~3)와 고유 벡터(작은 것부터)."""
    if not ns:
        return 0, np.eye(3)
    N = np.array(ns); C = N.T @ N / len(ns)
    w, V = np.linalg.eigh(C)
    return int((w > tol).sum()), V


def _canon(d):
    """방향 부호를 하나로(가장 큰 성분이 +) — 같은 구속이면 늘 같은 쪽이 + 회전 · + 미끄럼."""
    d = np.asarray(d, float); k = int(np.argmax(np.abs(d)))
    return -d if d[k] < 0 else d


def _axis_of(doc, built, m):
    a = _base_i(doc, m); b = A._idx(doc, m["move"])
    if m.get("base_ref"):
        try:
            p, d = A._cyl_axis(doc["parts"][a], built[a][0], m["base_ref"])
            return np.array([p.x, p.y, p.z]), np.array([d.x, d.y, d.z])
        except Exception:
            pass
    p, d = A._axis(M.placed(doc["parts"][b], built[b][0]))
    return np.array([p.x, p.y, p.z]), np.array([d.x, d.y, d.z])


def _classify(doc, built, ms):
    """한 부품 짝의 구속들 → (종류, 축 점, 축 방향, 까닭). 종류: revolute · cylindrical · prismatic · rigid · planar."""
    if any(m["type"] == "angle" or (m["type"] == "center" and not m.get("axes")) for m in ms):
        return "rigid", None, None, "가운데 맞춤 · 각도로 묶임 → 붙음"
    co = [m for m in ms if m["type"] == "coaxial"]
    ns = _plane_normals(doc, built, [m for m in ms if m["type"] != "coaxial"])
    if co:
        o, d = _axis_of(doc, built, co[0]); d = d / (np.linalg.norm(d) or 1.0)
        for m in co[1:]:   # 다른 축이 더 있으면(나란하고 한 줄이 아니면) 돌 수 없다
            o2, d2 = _axis_of(doc, built, m)
            if abs(abs(float(d2 @ d)) - 1) > 1e-3 or np.linalg.norm(np.cross(o2 - o, d)) > 0.05:
                return "rigid", None, None, "축이 둘(한 줄 아님) → 붙음"
        if not ns:
            return "cylindrical", o, _canon(d), "같은 축만 → 원통(돌기 + 축 따라 미끄럼)"
        if all(abs(float(n @ d)) > 0.99 for n in ns):
            d = d if float(ns[0] @ d) > 0 else -d   # 축 방향 = 기준 면이 움직일 부품 쪽을 보는 방향(오른손 + 회전)
            return "revolute", o, d, "같은 축 + 축 방향 맞닿음 → 회전"
        return "rigid", None, None, "같은 축 + 축에 비스듬한 면 → 붙음"
    r, V = _rank(ns)
    if r >= 3:
        return "rigid", None, None, "세 방향 면 → 붙음"
    if r == 2:
        return "prismatic", None, _canon(V[:, 0]), "서로 다른 방향 면 둘 → 미끄럼(두 면에 나란히)"
    if r == 1:
        return "planar", None, None, "한 방향 면만 → 평면 조인트(휴티아에 아직 없음 — 건너뜀)"
    return "none", None, None, "구속이 막는 것이 없음"


def convert(doc, built):
    """[{type, base, move, o, d, why, mates, follow}] — 조인트 제안(문서는 안 바꿈). 이미 조인트로 움직이는 부품 · 고정 부품은 건너뜀.
    붙음(rigid) 짝은 조인트 대신 기준 쪽 몸의 follow 로 들어간다(기준이 움직이면 같이)."""
    ms = doc.get("mates", [])
    fixed = {m["move"] for m in ms if m["type"] == "fix"}
    taken = K.moving_parts(doc)
    pairs = {}
    for k, m in enumerate(ms):
        if m["type"] == "fix" or not m.get("base"):
            continue
        pairs.setdefault((m["base"], m["move"]), []).append(k)
    props, rigid = [], {}
    for (b, mv), ks in pairs.items():
        if mv in fixed or mv in taken:
            continue
        kind, o, d, why = _classify(doc, built, [ms[k] for k in ks])
        if kind == "rigid":   # 같은 축 끼움 · 일부러 건 고정(가운데 맞춤 · 각도)만 기준을 따라감 — 자동 추정의 「근거 없는」 가운데 맞춤으로
            #                    얹히기만 한 덮개는 안 따라감(1차 followers 와 같은 규칙)
            hold = any(ms[k]["type"] == "coaxial" or (ms[k]["type"] in ("center", "angle") and not str(ms[k].get("why", "")).startswith("근거 없는"))
                       for k in ks)
            if hold:
                rigid.setdefault(b, []).append(mv)
            props.append({"type": None, "base": b, "move": mv, "why": why + ("(기준을 따라감)" if hold else "(근거 없는 맞춤뿐 — 안 따라감)"), "mates": ks})
            continue
        if kind not in ("revolute", "cylindrical", "prismatic"):
            props.append({"type": None, "base": b, "move": mv, "why": why, "mates": ks}); continue
        if o is None:   # 미끄럼: 축 점은 움직일 부품 가운데
            c = M.placed(doc["parts"][A._idx(doc, mv)], built[A._idx(doc, mv)][0]).val().BoundingBox().center
            o = np.array([c.x, c.y, c.z])
        props.append({"type": kind, "base": b, "move": mv, "o": [float(x) for x in o], "d": [float(x) for x in d],
                      "why": why, "mates": ks})
    jmoves = {p["move"] for p in props if p["type"]}

    def hang(n, seen):   # n 에 붙은(rigid) 부품을 끝까지 — 자기 조인트가 있는 부품에서 멈춤
        out = []
        for c in rigid.get(n, []):
            if c in seen or c in jmoves or c in fixed:
                continue
            seen.add(c); out.append(c); out += hang(c, seen)
        return out
    for p in props:
        p["_rigid"] = rigid   # apply 에서 넣지 않은 제안의 부품을 붙음으로 돌릴 때 씀
        if p["type"]:
            p["follow"] = hang(p["move"], {p["move"]})
    return props


def apply(doc, props, pick=None):
    """제안 중 pick(번호 목록, None=모두 · 종류 있는 것만)을 조인트로 넣는다 → 넣은 조인트."""
    out = []
    chosen = [k for k, p in enumerate(props) if p.get("type") and (pick is None or k in pick)]
    # 넣지 않은 제안(조인트 없음)의 부품은 기준 부품에 붙은 것으로 — 스크류만 넣어도 끼운 부품이 같이 돈다(1차와 같게)
    rigid = dict(props[0].get("_rigid") or {}) if props else {}
    for k, p in enumerate(props):   # 넣지 않은 회전 · 원통(같은 축 끼움) 제안만 — 미끄럼은 끼움이 아니라 안 붙임
        if p.get("type") in ("revolute", "cylindrical") and k not in chosen:
            rigid.setdefault(p["base"], []).append(p["move"])
    jm = {props[k]["move"] for k in chosen}
    fixed = {m["move"] for m in doc.get("mates", []) if m["type"] == "fix"}

    def hang(n, seen):
        r = []
        for c in rigid.get(n, []):
            if c in seen or c in jm or c in fixed:
                continue
            seen.add(c); r.append(c); r += hang(c, seen)
        return r
    for k in chosen:
        p = props[k]
        fol = hang(p["move"], {p["move"]})
        j = K.add_joint(doc, p["type"], base=p["base"], move=p["move"], o=p["o"], d=p["d"], follow=fol)
        j["from_mates"] = list(p["mates"]); out.append(j)
    return out


def describe_prop(p):
    if not p.get("type"):
        return f"(건너뜀) {p['base']} ↔ {p['move']}: {p['why']}"
    s = f"{K.TYPES[p['type']]}: {p['base']} ↔ {p['move']} — {p['why']}"
    return s + (f" · 같이 {len(p['follow'])}개" if p.get("follow") else "")


# ───────── ② 한계 ─────────
def set_limit(doc, jid, lo=None, hi=None, second=False):
    """조인트 값 한계. second=True 면 원통 조인트의 거리 쪽(lo2 · hi2). None 은 한계 없음."""
    j = K.joint(doc, jid)
    if j is None or j["type"] not in K.MOTOR:
        raise ValueError("한계는 회전 · 미끄럼 · 원통 · 나사 조인트에만")
    if lo is not None and hi is not None and lo > hi:
        raise ValueError("최소가 최대보다 큽니다")
    a, b = ("lo2", "hi2") if second else ("lo", "hi")
    j[a] = None if lo is None else float(lo); j[b] = None if hi is None else float(hi)
    return j


def _main(j, v):
    """조인트 값 (각, 거리) 중 lo · hi 가 보는 값과 단위."""
    return (v[1], "mm") if j["type"] == "prismatic" else (v[0], "°")


def limit_hit(doc, vals, eps=1e-9):
    """values() 결과에서 한계를 넘은 것 → [(조인트 id, 값, 한계, "최소"|"최대", 단위)]."""
    out = []
    for jid, v in vals.items():
        j = K.joint(doc, jid)
        if j is None:
            continue
        x, u = _main(j, v)
        checks = [(x, j.get("lo"), j.get("hi"), u)]
        if j["type"] == "cylindrical":
            checks.append((v[1], j.get("lo2"), j.get("hi2"), "mm"))
        for x, lo, hi, u in checks:
            if lo is not None and x < lo - eps:
                out.append((jid, x, lo, "최소", u))
            if hi is not None and x > hi + eps:
                out.append((jid, x, hi, "최대", u))
    return out


def limit_text(h):
    jid, x, b, side, u = h
    return f"{jid} 한계 넘음: {x:.2f}{u} {'<' if side == '최소' else '>'} {side} {b:g}{u}"


def limits_of(j):
    s = []
    if j.get("lo") is not None or j.get("hi") is not None:
        u = "mm" if j["type"] == "prismatic" else "°"
        s.append(f"{'' if j.get('lo') is None else format(j['lo'], 'g')}~{'' if j.get('hi') is None else format(j['hi'], 'g')}{u}")
    if j.get("lo2") is not None or j.get("hi2") is not None:
        s.append(f"{'' if j.get('lo2') is None else format(j['lo2'], 'g')}~{'' if j.get('hi2') is None else format(j['hi2'], 'g')}mm")
    return " · ".join(s)


# ───────── ③ 법칙 구동 ─────────
def set_law(doc, jid, expr, second=False):
    """조인트 jid 를 시간 식으로(빈 식이면 지움). 식은 바로 한 번 계산해 본다(t=0)."""
    j = K.joint(doc, jid)
    if j is None or j["type"] not in K.MOTOR:
        raise ValueError("법칙은 회전 · 미끄럼 · 원통 · 나사 조인트에만")
    key = jid + (".2" if second else "")
    laws = K.kin(doc).setdefault("laws", {})
    if not str(expr).strip():
        laws.pop(key, None); return None
    env = dict(M.eval_params(doc)[0]); env["t"] = 0.0
    M.safe_eval(expr, env)   # 틀린 식이면 여기서 오류
    laws[key] = str(expr).strip()
    return laws[key]


def law_drive(doc, t, env=None):
    """시각 t(초)의 구동 값 {조인트 id: 값 또는 (각, 거리)}."""
    laws = K.kin(doc).get("laws", {})
    e = dict(env if env is not None else M.eval_params(doc)[0]); e["t"] = float(t)
    drv = {}
    for key, ex in laws.items():
        jid, second = (key[:-2], True) if key.endswith(".2") else (key, False)
        v = M.safe_eval(ex, e)
        j = K.joint(doc, jid)
        if j is None:
            continue
        if j["type"] == "cylindrical":
            a, s = drv.get(jid, (0.0, 0.0))
            drv[jid] = (a, v) if second else (v, s)
        else:
            drv[jid] = v
    return drv


def frame_at(doc, built, drive, base_hits=None, check=True, t=None):
    """한 칸: {t, drive, vals, T, pls, hits, over} — over 는 한계 넘은 것(있으면 이 칸은 쓰지 말 것)."""
    vals = K.values(doc, drive)
    over = limit_hit(doc, vals)
    if over:
        return {"t": t, "drive": drive, "vals": vals, "over": over}
    T = K.pose_T(doc, drive); pls = K.pose(doc, drive)
    hits = K.clashes(doc, built, pls, base_hits) if check else []
    return {"t": t, "drive": drive, "vals": vals, "T": T, "pls": pls, "hits": hits, "over": []}


def run_law(doc, built, t0=0.0, t1=1.0, steps=24, check=True, log=None):
    """법칙 구동: t0 → t1 을 steps 칸. 한계를 넘으면 그 앞 칸에서 멈춘다. → (칸 목록, 멈춘 까닭 또는 None)."""
    env = M.eval_params(doc)[0]
    base = K.home_hits(doc, built) if check else {}
    out = []
    for k in range(steps + 1):
        t = t0 + (t1 - t0) * k / steps
        f = frame_at(doc, built, law_drive(doc, t, env), base, check, t)
        if f["over"]:
            return out, f["over"]
        out.append(f)
        if log:
            log(k, steps, f)
    return out, None


# ───────── ④ 결과: 센서 · 그래프 · 궤적 · 쓸고 간 부피 ─────────
def add_sensor(doc, part, p, name=None):
    """부품 part 에 붙은 점(처음 자리, 조립 좌표) 센서."""
    ss = K.kin(doc).setdefault("sensors", [])
    s = {"name": name or f"점{len(ss) + 1}", "part": part, "p": [float(c) for c in p]}
    ss.append(s)
    return s


def track(frames, sensor):
    """센서 점의 칸마다 (t, 위치 n×3). T 가 없는 부품은 안 움직인 것."""
    p = np.r_[np.array(sensor["p"], float), 1.0]
    ts, P = [], []
    for k, f in enumerate(frames):
        T = f.get("T", {}).get(sensor["part"])
        q = (np.asarray(T) @ p)[:3] if T is not None else p[:3]
        ts.append(f["t"] if f.get("t") is not None else k); P.append(q)
    return np.array(ts, float), np.array(P, float)


def derivs(t, P):
    """속도 · 가속도(시간 미분, 중앙 차분 · 끝은 2차 한쪽)."""
    if len(t) < 3:
        z = np.zeros_like(P); return z, z
    V = np.gradient(P, t, axis=0, edge_order=2)
    Acc = np.gradient(V, t, axis=0, edge_order=2)
    return V, Acc


def plot(t, P, V, Acc, path, title=""):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = "Malgun Gothic"; plt.rcParams["axes.unicode_minus"] = False
    fig, ax = plt.subplots(3, 1, figsize=(8, 8), sharex=True)
    for a_, Y, lab, u in ((ax[0], P - P[0], "위치 변화", "mm"), (ax[1], V, "속도", "mm/s"), (ax[2], Acc, "가속도", "mm/s²")):
        for c, (nm, col) in enumerate((("X", "#d62728"), ("Y", "#2ca02c"), ("Z", "#1f77b4"))):
            a_.plot(t, Y[:, c], color=col, lw=1.4, label=nm)
        if a_ is not ax[0]:
            a_.plot(t, np.linalg.norm(Y, axis=1), color="#333", lw=1.2, ls="--", label="크기")
        a_.set_ylabel(f"{lab} ({u})"); a_.grid(alpha=0.3); a_.legend(loc="best", fontsize=8, ncol=4)
    ax[2].set_xlabel("시간 t (s)"); ax[0].set_title(f"{title} — 처음 자리 ({P[0][0]:.1f}, {P[0][1]:.1f}, {P[0][2]:.1f}) mm 기준", fontsize=10)
    fig.tight_layout(); fig.savefig(path, dpi=110); plt.close(fig)
    return path


def save_csv(t, P, V, Acc, path):
    with open(path, "w", newline="", encoding="utf-8-sig") as fp:
        w = csv.writer(fp)
        w.writerow(["t(s)", "x", "y", "z", "vx", "vy", "vz", "|v|", "ax", "ay", "az", "|a|"])
        for k in range(len(t)):
            w.writerow([f"{t[k]:.6g}"] + [f"{x:.6g}" for x in P[k]] + [f"{x:.6g}" for x in V[k]] + [f"{np.linalg.norm(V[k]):.6g}"]
                       + [f"{x:.6g}" for x in Acc[k]] + [f"{np.linalg.norm(Acc[k]):.6g}"])
    return path


EXACT_FACES = 200   # 움직인 부품 면 수 합이 이 안이고 면이 모두 평면 · 원통 · 원뿔 · 구 · 원환이면 정확한 합치기, 아니면 삼각망(복셀)
#                     — H410 스크류(나선 BSPLINE 면) 12자리 합치기는 30분 넘어도 안 끝났다


def _wmat(pl):
    W = np.eye(4); W[:3, :3] = np.array(M.rot_matrix(pl)); W[:3, 3] = (pl["x"], pl["y"], pl["z"]); return W


def swept_mesh(doc, built, frames, names, ks, path=None, cells=2e6, target=20000, log=None):
    """삼각망 길: 칸마다 놓은 삼각망을 한 격자(복셀)에 채워 합치고(OR) 겉면을 다시 뽑아 STEP(삼각형 면).
    격자 한 칸 h 는 전체 크기에 맞춰 칸 수 cells 안으로. 부피는 겉면으로 잰다(오차는 대략 h 의 겉넓이 배)."""
    import hutia_fastmesh as FM
    from vtkmodules.util import numpy_support as ns
    from vtkmodules.vtkCommonCore import vtkPoints
    from vtkmodules.vtkCommonDataModel import vtkPolyData, vtkCellArray, vtkImageData
    from vtkmodules.vtkImagingStencil import vtkPolyDataToImageStencil, vtkImageStencilToImage
    from vtkmodules.vtkFiltersCore import vtkFlyingEdges3D, vtkQuadricDecimation, vtkMassProperties, vtkWindowedSincPolyDataFilter
    t0 = time.perf_counter()
    say = (lambda m: log(f"{m} ({time.perf_counter() - t0:.1f}초)")) if log else (lambda m: None)
    idx = [i for i, p in enumerate(doc["parts"]) if p["name"] in names and built[i][0] is not None]
    meshes = {i: FM.mesh(built[i][0])[:2] for i in idx}
    say(f"삼각망 {sum(len(m[1]) for m in meshes.values())}개")
    copies = []
    for k in ks:
        T = frames[k].get("T", {})
        for i in idx:
            Mx = np.asarray(T.get(doc["parts"][i]["name"], np.eye(4))) @ _wmat(doc["parts"][i]["placement"])
            p, t = meshes[i]; copies.append(((p @ Mx[:3, :3].T) + Mx[:3, 3], t))
    allp = np.vstack([c[0] for c in copies]); lo, hi = allp.min(0), allp.max(0)
    h = max(float(np.prod(hi - lo) / cells) ** (1 / 3), 0.05)
    lo = lo - 2 * h; n = np.ceil((hi + 2 * h - lo) / h).astype(int) + 1
    acc = np.zeros((n[2], n[1], n[0]), np.uint8)
    for c, (p, t) in enumerate(copies):
        pd = vtkPolyData(); pts = vtkPoints(); pts.SetData(ns.numpy_to_vtk(np.ascontiguousarray(p), deep=True)); pd.SetPoints(pts)
        ca = vtkCellArray(); ca.SetData(3, ns.numpy_to_vtkIdTypeArray(np.ascontiguousarray(t.astype(np.int64).ravel()), deep=True)); pd.SetPolys(ca)
        st = vtkPolyDataToImageStencil(); st.SetInputData(pd); st.SetOutputOrigin(*lo); st.SetOutputSpacing(h, h, h)
        st.SetOutputWholeExtent(0, n[0] - 1, 0, n[1] - 1, 0, n[2] - 1); st.SetTolerance(0.0)
        im = vtkImageStencilToImage(); im.SetInputConnection(st.GetOutputPort()); im.SetInsideValue(1); im.SetOutsideValue(0)
        im.SetOutputScalarTypeToUnsignedChar(); im.Update()
        acc |= ns.vtk_to_numpy(im.GetOutput().GetPointData().GetScalars()).reshape(acc.shape)
        say(f"격자 채우기 {c + 1}/{len(copies)}")
    img = vtkImageData(); img.SetDimensions(*n); img.SetOrigin(*lo); img.SetSpacing(h, h, h)
    img.GetPointData().SetScalars(ns.numpy_to_vtk(acc.ravel().astype(np.float32), deep=True))
    fe = vtkFlyingEdges3D(); fe.SetInputData(img); fe.SetValue(0, 0.5); fe.ComputeNormalsOff(); fe.Update()
    sm = vtkWindowedSincPolyDataFilter(); sm.SetInputConnection(fe.GetOutputPort()); sm.SetNumberOfIterations(15); sm.SetPassBand(0.1)
    sm.NonManifoldSmoothingOn(); sm.NormalizeCoordinatesOn(); sm.Update()
    out = sm.GetOutput(); nt = out.GetNumberOfPolys(); say(f"겉면 {nt}개")
    if nt > target:
        dc = vtkQuadricDecimation(); dc.SetInputData(out); dc.SetTargetReduction(1 - target / nt); dc.Update(); out = dc.GetOutput()
    mp = vtkMassProperties(); mp.SetInputData(out); mp.Update()
    P = ns.vtk_to_numpy(out.GetPoints().GetData()).astype(float)
    Tr = ns.vtk_to_numpy(out.GetPolys().GetConnectivityArray()).reshape(-1, 3)
    if path:
        say("STEP 쓰는 중"); _tri_step(P, Tr, path); say("STEP 끝")
    return {"vol": float(mp.GetVolume()), "h": round(h, 3), "tris": int(len(Tr)), "voxels": int(acc.sum())}


def _tri_step(P, Tr, path):
    """삼각형 겉면 → 삼각형 면으로 된 입체 STEP(카티아 쓸고 간 부피도 삼각망)."""
    from OCP.Poly import Poly_Triangulation, Poly_Triangle
    from OCP.gp import gp_Pnt
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeShapeOnMesh, BRepBuilderAPI_MakeSolid
    from OCP.TopoDS import TopoDS
    from OCP.TopExp import TopExp_Explorer
    from OCP.STEPControl import STEPControl_Writer, STEPControl_AsIs
    tri = Poly_Triangulation(len(P), len(Tr), False)
    for k, q in enumerate(P, 1):
        tri.SetNode(k, gp_Pnt(*map(float, q)))
    for k, (a, b, c) in enumerate(Tr, 1):
        tri.SetTriangle(k, Poly_Triangle(int(a) + 1, int(b) + 1, int(c) + 1))
    mk = BRepBuilderAPI_MakeShapeOnMesh(tri); mk.Build(); faces = mk.Shape()   # 삼각형마다 면(모서리는 이웃과 같이 씀)
    from OCP.BRep import BRep_Builder
    from OCP.TopoDS import TopoDS_Shell
    from OCP.TopAbs import TopAbs_FACE
    from OCP.ShapeFix import ShapeFix_Solid
    bb = BRep_Builder(); shell = TopoDS_Shell(); bb.MakeShell(shell)
    ex = TopExp_Explorer(faces, TopAbs_FACE)
    while ex.More():
        bb.Add(shell, ex.Current()); ex.Next()
    shell.Closed(True)
    sh = shell
    try:
        so = BRepBuilderAPI_MakeSolid(shell)
        if so.IsDone():
            fx = ShapeFix_Solid(so.Solid()); fx.Perform(); sh = fx.Solid()   # 안 · 밖 방향 바로잡기
    except Exception:
        pass
    w = STEPControl_Writer(); w.Transfer(sh, STEPControl_AsIs); w.Write(path)
    return path


def swept(doc, built, frames, names=None, max_n=24, path=None, method="auto", log=None):
    """움직이는 부품(names, 없으면 조인트로 움직이는 모두)을 칸마다(최대 max_n 칸 고르게) 놓아 하나로 합친 입체 = 쓸고 간 부피.
    카티아도 시뮬레이션 칸의 자리를 모아 만든다 — 칸이 촘촘할수록 실제 쓸린 모양에 가깝다. → {vol, n, s, path, method}
    method: auto(면 수 EXACT_FACES 안이면 정확한 합치기, 넘으면 삼각망) · exact · mesh"""
    import cadquery as cq
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
    from OCP.TopTools import TopTools_ListOfShape
    from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
    t0 = time.perf_counter()
    names = set(names or K.moving_parts(doc))
    idx = [i for i, p in enumerate(doc["parts"]) if p["name"] in names and built[i][0] is not None]
    if not idx or not frames:
        raise ValueError("움직인 부품 · 칸이 없습니다(먼저 구동하세요)")
    ks = sorted(set(np.linspace(0, len(frames) - 1, min(max_n, len(frames))).round().astype(int).tolist()))
    fs = [f.geomType() for i in idx for f in built[i][0].val().Faces()]; nf = len(fs)
    simple = all(g in ("PLANE", "CYLINDER", "CONE", "SPHERE", "TORUS") for g in fs)   # 나선 · 자유 곡면(BSPLINE)은 합치기가 몇십 분
    if method == "mesh" or (method == "auto" and (nf > EXACT_FACES or not simple)):
        r = swept_mesh(doc, built, frames, names, ks, path, log=log)
        return {"vol": r["vol"], "n": len(ks), "parts": len(idx), "s": round(time.perf_counter() - t0, 1), "path": path,
                "method": f"삼각망(격자 {r['h']} mm · 삼각형 {r['tris']})", "faces": nf, "shape": None}
    shapes = []
    for k in ks:
        pls = frames[k].get("pls", {})
        for i in idx:
            pl = pls.get(i, doc["parts"][i]["placement"])
            shapes.append(M.placed({"placement": pl}, built[i][0]).val().wrapped)
    method = "합침"
    try:
        args = TopTools_ListOfShape(); args.Append(shapes[0]); tools = TopTools_ListOfShape()
        for s in shapes[1:]:
            tools.Append(s)
        f = BRepAlgoAPI_Fuse(); f.SetArguments(args); f.SetTools(tools); f.SetRunParallel(True); f.SetFuzzyValue(1e-4); f.Build()
        if not f.IsDone():
            raise RuntimeError("합치기 실패")
        res = f.Shape()
        try:
            u = ShapeUpgrade_UnifySameDomain(res, True, True, False); u.Build(); res = u.Shape()
        except Exception:
            pass
        sh = cq.Shape.cast(res)
    except Exception:
        sh = cq.Compound.makeCompound([cq.Shape.cast(s) for s in shapes]); method = "묶음(합치기 실패)"
    vol = float(sh.Volume())
    if path:
        cq.exporters.export(cq.Workplane().add(sh), path)
    return {"vol": vol, "n": len(ks), "parts": len(idx), "s": round(time.perf_counter() - t0, 1), "path": path, "method": method, "faces": nf, "shape": sh}


# ───────── ⑤ 영상 ─────────
def ffmpeg_path():
    p = os.environ.get("HUTIA_FFMPEG")
    if p and os.path.exists(p):
        return p
    import sys
    c = os.path.join(os.path.dirname(sys.executable), "engine", "ffmpeg.exe")   # 설치 폴더 {app}/engine/ffmpeg.exe(0.6.1)
    if os.path.exists(c):
        return c
    p = shutil.which("ffmpeg")
    if p:
        return p
    for c in (os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "engine", "ffmpeg.exe"),
              os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "ffmpeg", "ffmpeg.exe"),):
        if os.path.exists(c):
            return c
    return None


def encode(png_dir, out_base, fps=12):
    """png_dir 의 frame_0000.png … → MP4(ffmpeg 있으면) 또는 GIF. 돌려주는 것: 만든 파일 경로."""
    pngs = sorted(f for f in os.listdir(png_dir) if f.startswith("frame_") and f.endswith(".png"))
    if not pngs:
        raise ValueError("그림이 없습니다")
    ff = ffmpeg_path()
    if ff:
        out = out_base + ".mp4"
        for cv in ("libx264", "libopenh264", "h264_mf", "mpeg4"):   # 묶은 판 FFmpeg 는 LGPL — libx264 없음(룰라 0.6.1)
            q = [] if cv == "libx264" else (["-q:v", "3"] if cv == "mpeg4" else ["-b:v", "8M"])
            r = subprocess.run([ff, "-y", "-loglevel", "error", "-framerate", str(fps), "-i", os.path.join(png_dir, "frame_%04d.png"),
                                "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-pix_fmt", "yuv420p", "-c:v", cv, *q, out],
                               capture_output=True, timeout=600, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if r.returncode == 0 and os.path.exists(out) and os.path.getsize(out) > 0:
                return out
    from PIL import Image
    ims = [Image.open(os.path.join(png_dir, f)).convert("P", palette=Image.ADAPTIVE) for f in pngs]
    out = out_base + ".gif"
    ims[0].save(out, save_all=True, append_images=ims[1:], duration=int(1000 / fps), loop=0)
    return out
