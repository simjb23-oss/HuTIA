# 휴티아 조립 구속 자동 추정 — 원본 자리(STEP 조립 그대로)에 놓인 부품들에서 조립 구속을 찾아 doc["mates"] 로 넣는다.
# 담당: 김호철(2026-12-10, H410 65개 조립). 쓰는 곳: 남의 CAD 조립(STEP)을 휴티아로 가져와 「치수를 고치면 따라오는」 조립으로 바꿀 때.
#   1 features(solid)       부품마다 정확한 상자(AddOptimal) · 부피 · 관성 주값 · 평면/원통 면(번호 = cadquery Faces() 순서)
#   2 groups(F)             같은 부품 묶음(부피 · 겉넓이 · 관성 · 면 수) + 같은 자리에 두 번 들어간 중복
#   3 contacts(F)           맞닿는 평면(마주 봄 · 0.3 mm 틈까지) · 같은 축 원통(끼움 / 같은 축) — 부품 쌍마다
#   4 plan(F, ...)          가장 큰 부품 고정 → 맞닿음 넓이 큰 이음부터 뻗어 나가며 부품마다 3방향을 채우는 구속을 고름.
#                           근거가 없는 방향만 「가운데 맞춤(그 방향만)」으로 잡고 report 에 weak_dirs 로 남긴다.
#   5 apply(doc, plan, part_of, built)  휴티아 문서에 구속을 넣는다(면 고르기 = hutia_model.face_ref, 틈은 휴티아가 고른 면으로 다시 잼)
# 검증은 hutia_assembly.solve: 흩뜨려도 · 기준을 옮겨도 원본 자리(+옮긴 만큼)로 돌아와야 한다.
# F = {부품 번호: features(...) 결과}. 좌표는 모두 원본(조립) 좌표.
import numpy as np

TOL_PLANE = 0.3      # 맞닿음: 두 평면 사이 거리(mm) — 틈까지(틈은 gap 으로 남김)
TOL_PAR = 0.9998     # 평행(코사인)
TOL_AXIS = 0.05      # 같은 축: 축 사이 거리(mm)
FIT_R = 0.6          # 끼움: 축 반지름과 구멍 반지름 차(mm) — 헐거운 끼움까지
MIN_AREA = 2.0       # 이보다 작은 맞닿음(mm²)은 근거로 안 씀


def box_overlap(a, b, e=0.0):
    return all(a[k] - e <= b[k + 3] and b[k] - e <= a[k + 3] for k in range(3))


def groups(F):
    """같은 부품(부피 · 겉넓이 · 관성 주값 · 면 수가 같음)끼리 묶는다. 같은 자리에 둘이면 중복."""
    ids = sorted(F); used = set(); out = []; dups = []
    for i in ids:
        if i in used:
            continue
        g = [i]; used.add(i)
        for j in ids:
            if j in used:
                continue
            a, b = F[i], F[j]
            if a["nfaces"] != b["nfaces"] or abs(a["vol"] - b["vol"]) > 1e-3 * max(a["vol"], 1) or abs(a["area"] - b["area"]) > 1e-3 * a["area"]:
                continue
            if any(abs(x - y) > 5e-3 * max(abs(x), 1) for x, y in zip(a["mom"], b["mom"])):
                continue
            g.append(j); used.add(j)
        out.append(g)
        for x in g:
            for y in g:
                if x < y and np.linalg.norm(np.subtract(F[x]["com"], F[y]["com"])) < 0.01:
                    dups.append((x, y))
    return out, dups


def _arr(faces, t):
    fs = [f for f in faces if f["t"] == t]
    return fs


def contacts(F):
    """부품 쌍마다 맞닿는 평면(마주 봄 · 같은 평면 · 겹침)과 축-구멍 끼움(같은 축 · 반지름 비슷 · 길이 방향 겹침)."""
    ids = sorted(F); out = {}
    P = {i: _arr(F[i]["faces"], "P") for i in ids}
    C = {i: _arr(F[i]["faces"], "C") for i in ids}
    PN = {i: (np.array([f["n"] for f in P[i]]).reshape(-1, 3), np.array([f["c"] for f in P[i]]).reshape(-1, 3)) for i in ids}
    for x in ids:
        for y in ids:
            if y <= x or not box_overlap(F[x]["box"], F[y]["box"], 0.2):
                continue
            planes = []
            na, ca = PN[x]; nb, cb = PN[y]
            if len(na) and len(nb):
                dots = na @ nb.T
                ii, jj = np.where(dots < -TOL_PAR)
                for a, b in zip(ii, jj):
                    dist = abs(np.dot(cb[b] - ca[a], na[a]))
                    if dist > TOL_PLANE:
                        continue
                    fa, fb = P[x][a], P[y][b]
                    if not box_overlap(fa["box"], fb["box"], 0.05):
                        continue
                    lo = np.maximum(fa["box"][:3], fb["box"][:3]); hi = np.minimum(fa["box"][3:], fb["box"][3:])
                    ext = np.sort(np.maximum(hi - lo, 0))[1:]  # 평면 안 두 방향
                    ov = float(ext[0] * ext[1])
                    if ov < MIN_AREA:
                        continue
                    gap = float(np.dot(cb[b] - ca[a], na[a]))  # a 면 법선 쪽으로 b 면까지(+ 면 틈)
                    planes.append({"a": fa["k"], "b": fb["k"], "n": fa["n"], "gap": round(gap, 3),
                                   "area": round(min(ov, fa["area"], fb["area"]) * (1.0 if abs(gap) < 0.05 else 0.5), 2)})
            fits = []
            for fa in C[x]:
                for fb in C[y]:
                    if abs(np.dot(fa["d"], fb["d"])) < TOL_PAR or min(fa["r"], fb["r"]) < 1.0:  # R1 밑은 모서리 둥글림 — 축 근거로 안 씀
                        continue
                    fit = fa["convex"] != fb["convex"] and abs(fa["r"] - fb["r"]) <= FIT_R
                    d = np.array(fa["d"]); w = np.subtract(fb["p"], fa["p"])
                    if np.linalg.norm(w - d * np.dot(w, d)) > TOL_AXIS:
                        continue
                    if fit and not box_overlap(fa["box"], fb["box"], 0.6):
                        continue
                    if not fit and min(fa["area"], fb["area"]) < 20:
                        continue
                    fits.append({"a": fa["k"], "b": fb["k"], "d": fa["d"], "r": fa["r"], "dr": round(abs(fa["r"] - fb["r"]), 3), "fit": fit,
                                 "area": round(min(fa["area"], fb["area"]) * (1.0 if fit else 0.2), 2)})
            if planes or fits:
                planes.sort(key=lambda r: -r["area"]); fits.sort(key=lambda r: -r["area"])
                out[(x, y)] = {"planes": planes[:40], "fits": fits[:20],
                               "w": sum(p["area"] for p in planes) + sum(f["area"] for f in fits)}
    return out


def _span(dirs):
    return np.linalg.matrix_rank(np.array(dirs), tol=1e-3) if dirs else 0


def _perp(d):
    d = np.array(d, float); d /= np.linalg.norm(d)
    a = np.array([1, 0, 0]) if abs(d[0]) < 0.9 else np.array([0, 1, 0])
    u = np.cross(d, a); u /= np.linalg.norm(u); v = np.cross(d, u)
    return [u, v]


def _null(dirs):
    if not dirs:
        return [np.eye(3)[k] for k in range(3)]
    _, s, vt = np.linalg.svd(np.array(dirs))
    r = int((s > 1e-3).sum())
    return [vt[k] for k in range(r, 3)]


def plan(F, names, G, CT, root=None):
    """기준 부품(가장 큰 것) 고정 → 맞닿음 넓이가 큰 이음부터 뻗어 나가며(Prim) 부품마다 구속을 고른다.
    구속은 이미 놓인 부품과의 끼움(축에 수직 2방향) · 맞닿음(법선 1방향)을 넓이 순으로 골라 세 방향을 채우고,
    못 채운 방향만 「가운데 맞춤(그 방향만)」으로 잡는다(근거 약함으로 표시)."""
    ids = sorted(F)
    root = root or max(ids, key=lambda i: F[i]["vol"])
    adj = {i: {} for i in ids}
    for (x, y), c in CT.items():
        adj[x][y] = c["w"]; adj[y][x] = c["w"]
    placed = [root]; parent = {root: None}
    left = set(ids) - {root}
    while left:
        best = None
        for i in left:
            for j in placed:
                w = adj[i].get(j, 0)
                if w > 0 and (best is None or w > best[0]):
                    best = (w, i, j)
        if best is None:  # 아무것과도 안 닿음 → 가장 가까운(무게중심) 놓인 부품
            i = min(left, key=lambda i: min(np.linalg.norm(np.subtract(F[i]["com"], F[j]["com"])) for j in placed))
            j = min(placed, key=lambda j: np.linalg.norm(np.subtract(F[i]["com"], F[j]["com"])))
            best = (0, i, j)
        _, i, j = best
        placed.append(i); parent[i] = j; left.discard(i)
    mates = [{"type": "fix", "move": root, "why": "기준(가장 큰 부품)"}]
    report = {}
    for i in placed[1:]:
        before = placed[:placed.index(i)]
        cands = []
        for j in before:
            key = (min(i, j), max(i, j)); c = CT.get(key)
            if not c:
                continue
            flip = key[0] != j  # key=(a,b): a 쪽 면 번호가 "a". 기준 j 가 a 이면 그대로
            bonus = 1.5 if j == parent[i] else 1.0
            for f in c["fits"]:
                cands.append((f["area"] * bonus * 2, "coaxial", j, f["b"] if flip else f["a"], f["a"] if flip else f["b"], f["d"], f))
            for p in c["planes"]:
                cands.append((p["area"] * bonus, "contact", j, p["b"] if flip else p["a"], p["a"] if flip else p["b"], p["n"], p))
        cands.sort(key=lambda r: -r[0])
        dirs = []; got = []
        for w, t, j, kb, km, d, raw in cands:
            new = _perp(d) if t == "coaxial" else [np.array(d, float)]
            if _span(dirs + new) > _span(dirs):
                dirs += new
                got.append({"type": t, "base": j, "move": i, "base_face": kb, "move_face": km,
                            "gap": (0.0 if t == "coaxial" else raw["gap"]),
                            "why": ((f"축-구멍 끼움 R{raw['r']} (반지름 차 {raw['dr']})" if raw["fit"] else f"같은 축(R{raw['r']} 원통끼리)") if t == "coaxial"
                                    else (f"면 맞닿음 {raw['area']} mm²" + (f" 틈 {abs(raw['gap'])}" if abs(raw["gap"]) >= 0.05 else "")))})
            if _span(dirs) == 3:
                break
        weak = _null(dirs) if _span(dirs) < 3 else []
        if weak:
            got.append({"type": "center", "base": parent[i], "move": i, "axes": [list(map(float, v)) for v in weak],
                        "why": f"근거 없는 {len(weak)}방향 — 원본 자리 그대로 가운데 맞춤"})
        mates += got
        report[i] = {"parent": parent[i], "n_evidence": len(got) - (1 if weak else 0), "weak_dirs": len(weak)}
    return root, placed, mates, report


def features(solid, i=0):
    """cadquery 입체(원본 자리) → 특징 dict."""
    import cadquery as cq
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GProp import GProp_GProps
    from OCP.BRepGProp import BRepGProp
    from OCP.GeomAbs import GeomAbs_Plane, GeomAbs_Cylinder

    def obox(shape):
        bb = Bnd_Box(); BRepBndLib.AddOptimal_s(shape, bb, False, False)
        return [round(v, 4) for v in bb.Get()]
    s = solid.val() if hasattr(solid, "val") else solid
    g = GProp_GProps(); BRepGProp.VolumeProperties_s(s.wrapped, g)
    c = g.CentreOfMass(); m1, m2, m3 = g.PrincipalProperties().Moments()
    faces = []
    for k, f in enumerate(s.Faces()):
        ad = BRepAdaptor_Surface(f.wrapped); ty = ad.GetType()
        if ty not in (GeomAbs_Plane, GeomAbs_Cylinder):
            continue
        ar = f.Area()
        if ar < 0.5:
            continue
        cc = f.Center()
        rec = {"k": k, "area": round(ar, 3), "c": [round(cc.x, 4), round(cc.y, 4), round(cc.z, 4)], "box": obox(f.wrapped)}
        if ty == GeomAbs_Plane:
            n = f.normalAt(cc); rec.update(t="P", n=[round(n.x, 6), round(n.y, 6), round(n.z, 6)])
        else:
            cy = ad.Cylinder(); ax = cy.Axis(); p, d = ax.Location(), ax.Direction()
            dv = cq.Vector(d.X(), d.Y(), d.Z()); pv = cq.Vector(p.X(), p.Y(), p.Z())
            try:
                n = f.normalAt(cc); radial = (cc - pv) - dv * (cc - pv).dot(dv); convex = bool(n.dot(radial) > 0)
            except Exception:  # 통 원통(무게중심이 축 위) — 방향으로 판단
                convex = f.wrapped.Orientation() == 0
            rec.update(t="C", p=[round(p.X(), 4), round(p.Y(), 4), round(p.Z(), 4)], d=[round(d.X(), 6), round(d.Y(), 6), round(d.Z(), 6)],
                       r=round(cy.Radius(), 4), convex=convex)
        faces.append(rec)
    return {"i": i, "box": obox(s.wrapped), "vol": round(g.Mass(), 3), "area": round(s.Area(), 3),
            "com": [round(c.X(), 4), round(c.Y(), 4), round(c.Z(), 4)], "mom": [round(v, 1) for v in sorted([m1, m2, m3])],
            "nfaces": len(s.Faces()), "faces": faces}


def infer(F, root=None):
    """특징 → {"root", "order", "groups", "dups", "mates", "report"} (mates 의 base · move 는 부품 번호)."""
    G, dups = groups(F)
    CT = contacts(F)
    root, order, mates, rep = plan(F, None, G, CT, root)
    return {"root": root, "order": order, "groups": G, "dups": dups, "mates": mates, "report": rep, "n_contacts": len(CT)}


def apply(doc, res, name_of, built, idx_of):
    """추정 결과를 휴티아 문서에 구속으로 넣는다. name_of[i] = 부품 이름, idx_of[i] = doc["parts"] 번호.
    부품은 원본 자리(placement)에 놓여 있어야 한다. 돌려줌 = 건너뛴 [(부품, 까닭)]."""
    import cadquery as cq
    import hutia_model as M
    import hutia_assembly as A
    A._FIND.clear()
    F_c = {}

    def ref(i, k):
        raw = built[idx_of[i]][0]
        return M.face_ref(raw, k)
    skipped = []
    for m in res["mates"]:
        t = m["type"]
        if t == "fix":
            A.add(doc, "fix", None, name_of[m["move"]], why=m["why"]); continue
        kw = {"why": m["why"]}
        if t in ("contact", "coaxial"):
            try:
                kw["base_ref"] = ref(m["base"], m["base_face"]); kw["move_ref"] = ref(m["move"], m["move_face"])
            except Exception as e:
                skipped.append((m["move"], str(e))); continue
        if t == "center":
            a, b = idx_of[m["base"]], idx_of[m["move"]]
            Ab = A._bbox(doc, a, built, A._placed(doc, a, built)); Bb = A._bbox(doc, b, built, A._placed(doc, b, built))
            kw["off"] = [Bb.center.x - Ab.center.x, Bb.center.y - Ab.center.y, Bb.center.z - Ab.center.z]
            kw["axes"] = m["axes"]
        mm = A.add(doc, t, name_of[m["base"]], name_of[m["move"]], **kw)
        if t == "contact":  # 틈은 휴티아가 고른 두 면으로 다시 잰다(살짝 기운 면은 면 가운데 높이가 달라서)
            a, b = idx_of[m["base"]], idx_of[m["move"]]
            ca, na = A._face(None, kw["base_ref"], doc["parts"][a], built[a][0])
            cb, _ = A._face(None, kw["move_ref"], doc["parts"][b], built[b][0])
            mm["gap"] = round((cb - ca).dot(na), 6)
    return skipped
