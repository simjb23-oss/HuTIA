# 용어집 시험(곽두팔 2026-12-11)
import hutia_glossary as G
R = []
def ok(n, c): R.append(c); print(("통과 " if c else "실패 ") + n)
E = G.GLOSSARY
ok("150개 이상", len(E) >= 150)
names = [e["catia_en"].lower() for e in E]
ok("카티아 영어 이름 중복 없음", len(names) == len(set(names)))
ok("필수 칸", all(all(k in e for k in ("catia_en", "catia_ko", "hutia", "key", "wb", "desc", "status")) for e in E))
ok("상태 값", all(e["status"] in ("있음", "약함", "없음") for e in E))
for q in ("Pad", "pad", "포켓", "pd_draft_map", "power copy", "Power Copy", "Compass", "revolute"):
    ok(f"find({q!r})", len(G.find(q)) >= 1)
ok("툴팁 모양", "(CATIA: Draft Analysis)" in G.tooltip("pd_draft_map"))
ok("없는 말은 빈 목록", G.find("zzzz없는말") == [])
md = G.to_markdown(); ok("표 만들기", md.count("|") > 500)
print(f"\n{sum(R)}/{len(R)} 통과")
