# 휴티아 조립 — 얕은 겹침 뒤에서 정밀 확인(8차, 김호철 2026-12-10)
#   전체 간섭(빠른 길)에서 「맞닿음 · 깊이 0.1 mm 아래 겹침일 수 있음(삼각망)」 으로 나온 짝만 따로 프로세스에서
#   정밀 pair_gap(면 짝 BRepExtrema + 겹친 부피)으로 다시 잰다. OCC 계산은 파이썬 GIL 을 잡고 있어 같은 프로세스
#   스레드로는 화면이 멈춘다 → 자식 프로세스(QProcess)로 돌리고 한 줄(JSON)씩 받아 목록 · 상태 줄을 바꾼다.
#   jobs(doc, built, rows, min_gap) → 일 목록 · write_jobs(…) → 일 파일 · worker(일 파일) → 줄마다 {"k", 결과, "s"}
#   결과는 _PAIR_MEM · 디스크 캐시(clear_pairs.json)에도 넣어 다음에 열면 처음부터 정밀 값이 나온다.
import json
import os
import sys
import tempfile
import time


def is_shallow(r):
    """뒤에서 정밀하게 다시 잴 짝 — 삼각망으로 맞닿음(얕은 겹침일 수 있음)."""
    return r.get("method") == "삼각망" and r.get("kind") == "맞닿음"


def jobs(doc, built, rows, min_gap):
    """rows 중 다시 잴 짝 → [{a, b, ia, ib, key, dk}] (key · dk 는 잴 때의 캐시 열쇠 — 그사이 부품이 움직여도 섞이지 않게)."""
    import hutia_asm_ext as X
    names = [p["name"] for p in doc["parts"]]
    out = []
    for r in rows:
        if not is_shallow(r):
            continue
        i, j = names.index(r["a"]), names.index(r["b"])
        out.append({"a": r["a"], "b": r["b"], "ia": i, "ib": j,
                    "key": (X._pkey(doc, built, i), X._pkey(doc, built, j), float(min_gap)),
                    "dk": X._disk_key(doc, built, i, j, min_gap)})
    return out


def write_jobs(doc, built, js, min_gap):
    """자식에게 줄 일 파일(JSON). STEP 캐시(.bbrep)에서 온 부품은 그 파일 + 자리만, 아니면 놓인 입체를 임시 BRep 으로."""
    import hutia_asm_ext as X
    import hutia_model as M
    from OCP.BinTools import BinTools
    tmp = tempfile.mkdtemp(prefix="hutia_refine_")
    parts = {}
    for jb in js:
        for i in (jb["ia"], jb["ib"]):
            if i in parts:
                continue
            c = X._geom_id(built[i][0])
            if c and os.path.exists(c):
                parts[i] = {"brep": c, "placement": dict(doc["parts"][i]["placement"])}
            else:
                f = os.path.join(tmp, f"p{i}.bbrep")
                BinTools.Write_s(M.placed(doc["parts"][i], built[i][0]).val().wrapped, f)
                parts[i] = {"brep": f, "placement": None}
    job = {"min_gap": min_gap, "parts": {str(k): v for k, v in parts.items()},
           "pairs": [[jb["ia"], jb["ib"]] for jb in js]}
    path = os.path.join(tmp, "jobs.json")
    json.dump(job, open(path, "w", encoding="utf-8"), ensure_ascii=False)
    return path


def command(job_path):
    """(프로그램, 인자) — 묶은 실행 파일(HuTIA.exe)이면 자기 자신을 --asm-refine 으로, 아니면 이 파이썬으로 이 파일."""
    if getattr(sys, "frozen", False):
        return sys.executable, ["--asm-refine", job_path]
    return sys.executable, ["-I", os.path.abspath(__file__), job_path]


def worker(job_path):
    import cadquery as cq
    from OCP.BinTools import BinTools
    from OCP.TopoDS import TopoDS_Shape
    import hutia_model as M
    import hutia_asm_ext as X
    job = json.load(open(job_path, encoding="utf-8"))
    S = {}

    def solid(i):
        if i not in S:
            p = job["parts"][str(i)]
            sh = TopoDS_Shape(); BinTools.Read_s(sh, p["brep"])
            w = cq.Workplane().add(cq.Shape.cast(sh))
            S[i] = M.placed({"placement": p["placement"]}, w) if p["placement"] else w
        return S[i]

    for k, (i, j) in enumerate(job["pairs"]):
        t = time.perf_counter()
        try:
            r = X.pair_gap(solid(i), solid(j), job["min_gap"])
        except Exception as e:   # 이 짝만 못 잼 — 삼각망 값을 그대로 둔다
            r = {"error": str(e)[:200]}
        r["k"] = k; r["s"] = round(time.perf_counter() - t, 1)
        sys.stdout.write(json.dumps(r) + "\n"); sys.stdout.flush()


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    worker(sys.argv[1])
