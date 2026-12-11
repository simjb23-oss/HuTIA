# 휴티아 AI 다시 만들기 — 원본(STEP/BREP)을 읽어 특징을 글로 뽑고, AI 가 피처 트리를 짜고,
# 원본과 비교(부피 차 · 겉면 어긋남)해 어긋난 곳을 다시 AI 에게 보여 주며 고치게 한다.
# 좋아지면 남기고 나빠지면 되돌린다(점수 = 1 mm 안 겉면 % − 부피 차 %×1.5). 합격: 부피 ±3% · 최대 어긋남 1 mm.
import copy, json, math, re
import cadquery as cq
import hutia_model as M
import hutia_molding as MO

PASS_VOL, PASS_DEV = 3.0, 1.0


# ───────── 원본 읽기 ─────────
def load_ref(path):
    p = str(path)
    if p.lower().endswith(".brep"):
        return cq.Shape.importBrep(p)
    return cq.importers.importStep(p).val()


def optimal_bbox(shape):
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    b = Bnd_Box(); BRepBndLib.AddOptimal_s(shape.wrapped, b, False, False)
    return [round(v, 2) for v in b.Get()]


def probe(ref, max_rows=60):
    """원본을 AI 가 읽을 글로: 크기 · 부피 · 면 종류 · 수평 평면(높이별) · 세로 원통(기둥 · 구멍) · 세운 평면(리브 · 벽)."""
    import collections
    s = ref
    lines = [f"크기(최적 상자) {optimal_bbox(s)} · 부피 {s.Volume():.0f} mm3 · 면 {len(s.Faces())}개 "
             f"{dict(collections.Counter(f.geomType() for f in s.Faces()))}"]
    hz = []; cyl = collections.defaultdict(list); vert = []
    for f in s.Faces():
        t = f.geomType(); bb = f.BoundingBox()
        try:
            n = f.normalAt()
        except Exception:
            continue
        if t == "PLANE" and abs(abs(n.z) - 1) < 1e-3:
            hz.append((f.Area(), bb.zmin, n.z, bb))
        elif t == "PLANE" and abs(n.z) < 0.2 and bb.zlen > 2 and f.Area() > 5:
            vert.append((f.Area(), n, bb))
        elif t == "CYLINDER":
            try:
                c = f._geomAdaptor().Cylinder(); ax = c.Axis().Direction(); l = c.Location()
            except Exception:
                continue
            if abs(ax.Z()) > 0.95:
                cyl[(round(c.Radius(), 2), round(l.X(), 1), round(l.Y(), 1))].append((bb.zmin, bb.zmax))
    lines.append("## 수평 평면(높이 z · 위+/아래- · 넓이 · x범위 · y범위) — 넓은 순")
    for A, z, nz, bb in sorted(hz, key=lambda r: -r[0])[:max_rows]:
        lines.append(f"z{z:.2f} {'+' if nz > 0 else '-'} A{A:.0f} x[{bb.xmin:.1f},{bb.xmax:.1f}] y[{bb.ymin:.1f},{bb.ymax:.1f}]")
    lines.append("## 세로 원통(반지름 · 중심 x,y · z범위) — 기둥 · 보스 · 구멍")
    for (r, x, y), zs in sorted(cyl.items(), key=lambda kv: -kv[0][0])[:max_rows]:
        if r >= 1.0:
            lines.append(f"r{r} ({x},{y}) z[{min(a for a, _ in zs):.1f},{max(b for _, b in zs):.1f}]")
    lines.append("## 세운 평면(넓이 · 법선 · 상자) — 리브 · 벽 · 거싯, 넓은 순")
    for A, n, bb in sorted(vert, key=lambda r: -r[0])[:max_rows]:
        lines.append(f"A{A:.0f} n({n.x:+.2f},{n.y:+.2f}) x[{bb.xmin:.1f},{bb.xmax:.1f}] y[{bb.ymin:.1f},{bb.ymax:.1f}] z[{bb.zmin:.1f},{bb.zmax:.1f}]")
    return "\n".join(lines)


def section_text(ref, angle=0.0, cx=0.0, cy=0.0, rmax=200.0):
    """(cx,cy) 를 지나는 세로 단면(angle°)의 윤곽 — (반지름, 높이) 선분. 회전체 · 링 윤곽을 읽을 때."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Section
    a = math.radians(angle); d = cq.Vector(math.cos(a), math.sin(a), 0); n = cq.Vector(-math.sin(a), math.cos(a), 0)
    o = cq.Vector(cx, cy, 0)
    pl = cq.Face.makePlane(4 * rmax, 4 * rmax, o, n)
    m = BRepAlgoAPI_Section(ref.wrapped, pl.wrapped); m.Build()
    segs = []
    for e in cq.Shape.cast(m.Shape()).Edges():
        p0, p1 = e.startPoint(), e.endPoint()
        r0, r1 = (p0 - o).dot(d), (p1 - o).dot(d)
        if min(r0, r1) >= -0.01:
            segs.append(f"({r0:.2f},{p0.z:.2f})-({r1:.2f},{p1.z:.2f}) {e.geomType()[:4]}")
    return f"## 단면 {angle}° 중심({cx},{cy}) — (반지름,높이)\n" + "\n".join(sorted(segs))


# ───────── 비교 · 어긋난 곳 ─────────
def score(c):
    return c["within_pct"] - 1.5 * abs(c["vol_diff_pct"])


def passed(c):
    return abs(c["vol_diff_pct"]) <= PASS_VOL and c["max_dev"] <= PASS_DEV


def devmap_text(c, cell=12.0, top=15, thr=1.0):
    """1 mm 넘게 어긋난 점을 칸(cell mm)별로 모아: 원본에만 있는 것(빠뜨림) · 만든 것에만 있는 것(남음)."""
    import collections
    out = []
    for side, P, D in [("원본에만 있음(빠진 모양)", c["_pb"], c["_db"]), ("만든 것에만 있음(남는 모양)", c["_pa"], c["_da"])]:
        m = D > thr
        cells = collections.defaultdict(list)
        for p, dv in zip(P[m], D[m]):
            cells[(int(p[0] // cell), int(p[1] // cell))].append((float(p[2]), float(dv)))
        out.append(f"## {side}: {int(m.sum())}/{len(D)} 점")
        for (i, j), v in sorted(cells.items(), key=lambda kv: -len(kv[1]))[:top]:
            zs = [a for a, _ in v]
            out.append(f"x[{i*cell:.0f},{(i+1)*cell:.0f}] y[{j*cell:.0f},{(j+1)*cell:.0f}] 점{len(v)} z[{min(zs):.1f},{max(zs):.1f}] 최대{max(b for _, b in v):.1f}mm")
    return "\n".join(out)


def summary(c):
    return {k: v for k, v in c.items() if not k.startswith("_")}


# ───────── AI 에게 줄 글 · 답 적용 ─────────
FEATURE_HELP = """피처 종류(type)와 치수(params) — 단위 mm · 도, 빼기 방향 +Z:
- pad: 돌출. profile "circle"(d) | "rect"(w,h) | "poly"(pts [[x,y],...]), x,y = 단면 중심(poly 는 pts 에 더함), z = 시작 높이, depth, draft(°, 위로 좁아짐). op "union"|"cut"
- revolve: 회전. pts [[반지름,높이],...] 닫힌 윤곽, angle, cx,cy = 회전축 위치
- mboss: 나사 보스. x,y,od(뿌리 바깥 지름),hole,hole_depth,h,z0,draft,gussets,root_r
- mrib: 구배 리브. x0,y0,x1,y1,t(뿌리 두께),h(시작 높이),h1(끝 높이 — 주면 삼각 거싯),z0,draft,root_r
- snap: 스냅핏 후크. x,y,z0,L,t,w,overhang,angle,lead,material
- draft: 옆벽 빼기 구배. angle, sel "auto"
- vshell: 속 비우기. t, open ">Z", thick [[면 선택자, 두께],...]
- cpattern: 원형 패턴. feature(앞 피처 id), n, angle, axis "Z", cx, cy  · lpattern: feature,n,dx,dy,dz · mirror: feature, plane "XZ"|"YZ"
- fillet: r, sel(cadquery 선택자) — 실패하면 반지름을 줄이거나 그 모서리만 건너뜀
치수에 "=식" 으로 파라미터 표 이름을 쓸 수 있다(예: "=2*Pr")."""

ANSWER = """답은 JSON 하나만(설명 · 코드 울타리 없이):
{"params": [{"name": "R", "expr": "84.5"}],             // 파라미터 표에 더하거나 고칠 것(없으면 빈 목록)
 "add": [{"type": "pad", "name": "이름", "op": "union", "params": {...}}],   // 맨 뒤에 더할 피처
 "set": {"f12": {"d": 9.0}},                              // 있는 피처 치수 고치기(피처 id → 치수)
 "off": ["f7"],                                           // 끌 피처(지우지 않음)
 "why": "한 줄 이유"}
한 번에 너무 많이 바꾸지 말고 어긋난 곳이 큰 것부터 고친다. 처음(피처가 없을 때)은 큰 몸통부터 add 로 트리를 짠다."""


def tree_text(doc):
    rows = []
    for f in doc["parts"][0]["features"]:
        p = {k: v for k, v in f["params"].items() if v not in ("", [], None)}
        rows.append(f"{f['id']} {f['type']} «{f['name']}» op={f.get('op','union')}{' (꺼짐)' if f.get('suppressed') else ''} {json.dumps(p, ensure_ascii=False)}")
    params = ", ".join(f"{r['name']}={r['expr']}" for r in doc.get("params", []))
    return f"파라미터: {params or '없음'}\n" + ("\n".join(rows) or "(피처 없음)")


def build_prompt(goal, probe_txt, doc, c=None, dev_txt="", errors=None, history=()):
    parts = ["너는 휴롬 원액기 부품을 3D CAD(휴티아) 피처 트리로 다시 만드는 설계자다. 원본을 그대로 베끼지 않고 사출 설계 피처로 짠다.",
             "## 사람이 한 말\n" + goal.strip(),
             "## 원본 특징\n" + probe_txt,
             "## 지금 피처 트리\n" + tree_text(doc)]
    if c:
        parts.append(f"## 원본 대비 점수\n부피 차 {c['vol_diff_pct']}% · 최대 어긋남 {c['max_dev']}mm · 평균 {c['mean_dev']}mm · "
                     f"1mm 안 겉면 {c['within_pct']}% (합격: 부피 ±{PASS_VOL}% · 최대 {PASS_DEV}mm)\n" + dev_txt)
    if errors:
        parts.append("## 다시 만들기 오류(피처 id: 까닭)\n" + "\n".join(f"{k}: {v}" for k, v in errors.items()))
    if history:
        parts.append("## 지난 시도\n" + "\n".join(history[-6:]))
    parts += ["## 피처\n" + FEATURE_HELP, "## 답 형식\n" + ANSWER]
    return "\n\n".join(parts)


def parse(ans):
    if isinstance(ans, dict):
        return ans
    s = ans.strip()
    s = re.sub(r"^```(?:json)?|```$", "", s, flags=re.M).strip()
    i, j = s.find("{"), s.rfind("}")
    if i < 0 or j < 0:
        raise ValueError("JSON 답이 아닙니다")
    s = re.sub(r"//[^\n]*", "", s[i:j + 1])
    return json.loads(s)


MAX_ADD = 40


def apply_plan(doc, plan):
    """AI 답을 문서에 적용(제자리). 모르는 종류 · 없는 id · 너무 많은 추가는 거른다. 돌려주는 것: 바뀐 줄 목록."""
    part = doc["parts"][0]; done = []
    names = {r["name"]: r for r in doc.setdefault("params", [])}
    for r in plan.get("params") or []:
        n, e = str(r.get("name", "")).strip(), str(r.get("expr", "")).strip()
        if not re.match(r"^[A-Za-z_가-힣][\w가-힣]*$", n) or not e:
            continue
        if n in names:
            names[n]["expr"] = e
        else:
            doc["params"].append({"name": n, "expr": e}); names[n] = doc["params"][-1]
        done.append(f"파라미터 {n}={e}")
    ids = {f["id"]: f for f in part["features"]}
    for fid, ch in (plan.get("set") or {}).items():
        if fid in ids and isinstance(ch, dict):
            for k, v in ch.items():
                if k in ids[fid]["params"] or k in M.FEATURES[ids[fid]["type"]][1]:
                    ids[fid]["params"][k] = v
            done.append(f"{fid} 고침 {ch}")
    for fid in plan.get("off") or []:
        if fid in ids:
            ids[fid]["suppressed"] = True; done.append(f"{fid} 끔")
    for a in (plan.get("add") or [])[:MAX_ADD]:
        t = a.get("type")
        if t not in M.FEATURES or t in ("step", "sketch"):
            done.append(f"모르는 종류 건너뜀: {t}"); continue
        known = M.FEATURES[t][1]
        prm = {k: v for k, v in (a.get("params") or {}).items() if k in known or k in ("cx", "cy", "h1", "hole_depth")}
        f = M.new_feature(part, t, **prm)
        if a.get("op") in M.OPS:
            f["op"] = a["op"]
        if a.get("name"):
            f["name"] = str(a["name"])[:40]
        done.append(f"{f['id']} 더함 {t} «{f['name']}»")
    return done


def build(doc):
    env, perr = M.eval_params(doc)
    solid, errs, _ = M.rebuild(doc["parts"][0], env=env)
    errs = dict(errs); errs.update({f"파라미터 {k}": v for k, v in perr.items()})
    return solid, errs


def fit_loop(doc, ref, goal, rounds=6, ask=None, n=40000, log=print, probe_txt=None):
    """AI 다시 만들기: (doc 은 빈 문서여도 됨) → 매 회 비교 · 어긋난 곳을 보여 주고 AI 가 고침 → 좋아지면 남김.
    ask(prompt)->글 은 기본 hutia_ai.ask_model(Claude). 돌려주는 것: (가장 좋은 doc, 그 비교 결과, 기록)."""
    if ask is None:
        import hutia_ai as AI
        AI.MAX_TOKENS = max(AI.MAX_TOKENS, 8000)  # 트리 전체를 쓸 수 있게
        ask = AI.ask_model
    probe_txt = probe_txt or probe(ref)
    best, best_c, hist = copy.deepcopy(doc), None, []
    solid, errs = build(best) if best["parts"][0]["features"] else (None, {})
    if solid is not None and solid.vals():
        best_c = MO.compare(solid, ref, n=n)
    for k in range(rounds):
        dev = devmap_text(best_c) if best_c else ""
        prompt = build_prompt(goal, probe_txt, best, best_c, dev, errs, hist)
        try:
            plan = parse(ask(prompt))
        except Exception as e:
            hist.append(f"{k+1}회: 답을 못 읽음({e})"); log(hist[-1]); continue
        trial = copy.deepcopy(best)
        changes = apply_plan(trial, plan)
        solid, terrs = build(trial)
        if solid is None or not solid.vals():
            hist.append(f"{k+1}회: 입체가 안 나옴 — 되돌림 ({plan.get('why','')})"); log(hist[-1]); errs = terrs; continue
        c = MO.compare(solid, ref, n=n)
        good = best_c is None or score(c) > score(best_c)
        hist.append(f"{k+1}회 {'남김' if good else '되돌림'}: 부피 {c['vol_diff_pct']}% · 최대 {c['max_dev']} · 1mm안 {c['within_pct']}% · "
                    f"{plan.get('why','')[:80]} · 바뀐 것 {len(changes)}")
        log(hist[-1])
        if good:
            best, best_c, errs = trial, c, terrs
            if passed(c):
                hist.append("합격"); log("합격"); break
    return best, best_c, hist


if __name__ == "__main__":  # 명령 줄: python hutia_reverse.py 원본.step "H410 Base 를 사출 피처로" [회수] [시작.hutia] [저장.hutia]
    import sys
    ref = load_ref(sys.argv[1])
    start = M.load(sys.argv[4]) if len(sys.argv) > 4 and sys.argv[4] != "-" else M.new_doc()
    best, c, hist = fit_loop(start, ref, sys.argv[2], rounds=int(sys.argv[3]) if len(sys.argv) > 3 else 6)
    M.save(best, sys.argv[5] if len(sys.argv) > 5 else "ai_result.hutia")
    print(json.dumps(summary(c) if c else {}, ensure_ascii=False))
