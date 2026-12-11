# 착즙기 겉 커버(0.6 곡면 합격 예제) — 둥근 사각 단면 4개 + 꼭대기 점을 C2 곡면(skin)으로 잇고, 같은 방식의 안쪽 곡면으로 속을 비운 뒤
# 꼭대기에 투입구를 뚫고 그 테두리에 곡률 연속(G2) 필렛을 건다. 치수는 파라미터 표 하나에 묶여 있다.
import hutia_model as M
import hutia_tags as T


def tag(f, name, aliases=(), dims=None):
    f["name"] = name
    f["tag"] = {"key": name, "aliases": list(aliases), "dims": dict(dims or {}), "user": True}
    return f


def sections(a, b, h, inset="0"):
    """아래→위 단면 4개(식). inset 만큼 안으로(안쪽 곡면)."""
    i = inset
    return [{"a": f"={a} - {i}", "b": f"={a} - {i}", "n": 2.0, "z": f"=0 - ({i})*2", "rot": 0.0},
            {"a": f"={a}*1.03 - {i}", "b": f"={b}*0.97 - {i}", "n": 2.6, "z": f"={h}*0.3", "rot": 0.0},
            {"a": f"={a}*0.97 - {i}", "b": f"={b}*0.85 - {i}", "n": 3.0, "z": f"={h}*0.6", "rot": 0.0},
            {"a": f"={a}*0.77 - {i}", "b": f"={b}*0.66 - {i}", "n": 2.6, "z": f"={h}*0.85 - {i}*0.5", "rot": 0.0}]


def cover_doc(with_fillet=True):
    doc = M.new_doc()
    doc["params"] = [
        {"name": "cover_a", "expr": "60"},     # 바닥 반폭(앞뒤)
        {"name": "cover_b", "expr": "58"},     # 바닥 반폭(좌우)
        {"name": "cover_h", "expr": "100"},    # 높이(꼭대기 점)
        {"name": "wall", "expr": "2.5"},       # 살 두께
        {"name": "feed_d", "expr": "36"},      # 투입구 지름
        {"name": "blend", "expr": "wall*0.7"}, # 투입구 G2 필렛 물러남 거리 — 투입구 벽 높이(살 두께)보다 작아야 한다
    ]
    p = M.new_part("겉 커버"); doc["parts"] = [p]
    p["material"] = "투명 트라이탄(연푸른)"
    tag(M.new_feature(p, "skin", sections=sections("cover_a", "cover_b", "cover_h"), apex=["=0", "=0", "=cover_h"], m=32.0),
        "겉면", ["커버 겉면", "몸통"])
    inner = M.new_feature(p, "skin", sections=sections("cover_a", "cover_b", "cover_h", "wall"), apex=["=0", "=0", "=cover_h - wall"], m=32.0)
    inner["op"] = "cut"; tag(inner, "속 비우기(안쪽 곡면)", ["안쪽", "속"])
    tag(M.new_feature(p, "hole", d="=feed_d", x=0.0, y=0.0), "투입구", ["투입 구멍", "입구"], {"d": "지름"})
    if with_fillet:
        # 투입구 바깥 테두리(겉면과 구멍 벽이 만나는 닫힌 모서리) — 다시 만들어도 같은 모서리를 찾게 edge_ref 로
        s, _, _ = M.rebuild(p, env=M.eval_params(doc)[0])
        es = s.val().Edges()
        i = max(range(len(es)), key=lambda k: (es[k].Center().z if es[k].IsClosed() else -1e9))
        tag(M.new_feature(p, "g2fillet", d="=blend", edges=[M.edge_ref(s, i)]), "투입구 필렛(G2)", ["투입구 라운드", "필렛"], {"d": "크기"})
    return doc
