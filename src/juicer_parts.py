# 휴롬 착즙기 부품 4개(스크류 · 드럼 · 스트레이너 · 뚜껑)를 휴티아 작업 기록만으로 처음부터 만든다.
# 파라미터 표 하나(피치 · 드럼 지름 …)에 모두 묶여 있어서, 값 하나를 바꾸면 부품 · 조립 · 도면이 같이 따라온다.
import hutia_model as M
from hutia_sketch import Sketch


def sk_rect(x0, y0, x1, y1):
    s = Sketch()
    p = [s.point(x0, y0), s.point(x1, y0), s.point(x1, y1), s.point(x0, y1)]
    for i in range(4):
        s.line_pts(p[i], p[(i + 1) % 4])
    return s


def sk_poly(pts):
    s = Sketch(); ids = [s.point(*q) for q in pts]
    for i in range(len(ids)):
        s.line_pts(ids[i], ids[(i + 1) % len(ids)])
    return s


def sketch(part, plane, s, name=None):
    f = M.new_feature(part, "sketch", plane=plane, sk=s.to_dict())
    if name:
        f["name"] = name
    return f


def tag(f, name, key=None, aliases=(), dims=None):
    """작업 이름 + 사람 말 태그(user=True — auto_tag 가 덮지 않음). AI 는 이 이름(「리브」 · 「배수 구멍」 · 「투입구」)으로 알아듣는다."""
    f["name"] = name
    f["tag"] = {"key": key or name, "aliases": list(aliases), "dims": dict(dims or {}), "user": True}
    return f


def juicer_doc():
    doc = M.new_doc()
    doc["params"] = [
        {"name": "pitch", "expr": "14"},            # 스크류 날 피치
        {"name": "screw_d", "expr": "40"},          # 스크류 날 바깥 지름
        {"name": "screw_h", "expr": "70"},          # 스크류 높이
        {"name": "gap", "expr": "1.5"},             # 스크류 날 ~ 스트레이너 안쪽 틈
        {"name": "wall", "expr": "2.5"},            # 드럼 · 스트레이너 벽 두께
        {"name": "strainer_d", "expr": "screw_d + 2*gap + 2*wall"},
        {"name": "drum_d", "expr": "strainer_d + 30"},
        {"name": "drum_h", "expr": "screw_h + 20"},
    ]
    doc["parts"] = []

    # ── 드럼: 원 돌출 → 속 비우기 → 안쪽 리브 8개(원형 패턴) → 바닥 즙 구멍 원형 패턴 + 가운데 축 구멍
    drum = M.new_part("드럼"); doc["parts"].append(drum)
    s = Sketch(); c = s.circle(0, 0, 60); s.fix(s.circles[c][0]); s.add("diameter", c, "=drum_d")
    sketch(drum, "XY", s, "바닥 원")
    tag(M.new_feature(drum, "pad", sketch="f1", depth="=drum_h"), "몸통", aliases=["드럼 몸통", "외통", "본체"], dims={"depth": "높이"})
    tag(M.new_feature(drum, "shell", t="=wall", open=">Z"), "벽", aliases=["살두께", "드럼 벽"], dims={"t": "두께"})
    s = sk_rect(0, -1.2, 6, 1.2)
    rs = sketch(drum, "XY", s, "리브 단면")
    rib = tag(M.new_feature(drum, "pad", sketch=rs["id"], depth="=drum_h - 15"), "리브", aliases=["안쪽 리브", "날개벽"], dims={"depth": "리브 높이"})
    # 리브를 안쪽 벽에 붙인다: 스케치를 (드럼 반지름 - 벽 - 6) 만큼 옮기는 구속 — x 고정 값을 식으로
    rs["params"]["sk"]["cons"] = [["x", 0, "=drum_d/2 - wall - 6"], ["y", 0, -1.2], ["horizontal", 0], ["vertical", 1],
                                  ["horizontal", 2], ["vertical", 3], ["length", 0, 6.5], ["length", 1, 2.4]]
    tag(M.new_feature(drum, "cpattern", feature=rib["id"], n=8, angle=360), "리브 배열", aliases=["리브", "리브들"], dims={"n": "리브 개수"})
    # 배수 구멍은 리브(45° 마다)와 겹치지 않게 7.5° 돌려 놓는다 — 12개(30° 마다)라 15° 면 45° · 135° … 에서 다시 리브 밑(곽두팔 msg_d6301681)
    h = tag(M.new_feature(drum, "hole", d=4.0, x="=(strainer_d/2 + 6) * cos(radians(7.5))", y="=(strainer_d/2 + 6) * sin(radians(7.5))"), "배수 구멍", aliases=["즙 구멍", "바닥 구멍"], dims={"d": "구멍 지름"})
    tag(M.new_feature(drum, "cpattern", feature=h["id"], n=12, angle=360), "배수 구멍 배열", aliases=["구멍들", "배수 구멍들"], dims={"n": "개수"})
    tag(M.new_feature(drum, "hole", d=12.0, x=0.0, y=0.0), "축 구멍", aliases=["가운데 구멍", "축구멍"], dims={"d": "구멍 지름"})

    # ── 스트레이너: 두 동심원(고리) 돌출 + 바닥 → 옆벽 구멍(YZ 스케치 포켓) → 원형 패턴 → 높이로 직선 패턴
    st = M.new_part("스트레이너"); doc["parts"].append(st)
    s = Sketch(); a = s.circle(0, 0, 25); b = s.circle(0, 0, 22)
    s.fix(s.circles[a][0]); s.add("concentric", a, b).add("diameter", a, "=strainer_d").add("diameter", b, "=strainer_d - 2*wall")
    sketch(st, "XY", s, "벽 고리")
    tag(M.new_feature(st, "pad", sketch="f1", depth="=screw_h"), "몸통", aliases=["거름망", "망", "본체"], dims={"depth": "높이"})
    s = Sketch(); c = s.circle(0, 0, 25); s.fix(s.circles[c][0]); s.add("diameter", c, "=strainer_d")
    sketch(st, "XY", s, "바닥")
    tag(M.new_feature(st, "pad", sketch="f3", depth="=wall"), "바닥", aliases=["바닥판"], dims={"depth": "두께"})
    s = Sketch(); c = s.circle(0, 12, 1); s.add("x", s.circles[c][0], 0).add("y", s.circles[c][0], 12).add("diameter", c, 2.0)
    sk = sketch(st, "YZ", s, "거름 구멍")
    pk = M.new_feature(st, "pad", sketch=sk["id"], depth="=strainer_d + 10", mid=1.0); pk["op"] = "cut"; tag(pk, "거름 구멍", aliases=["망 구멍", "거름망 구멍"])
    cp = tag(M.new_feature(st, "cpattern", feature=pk["id"], n=12, angle=180), "거름 구멍 둘레", aliases=["둘레 구멍"], dims={"n": "둘레 개수"})  # 양쪽으로 관통하니 180°에 12개 = 둘레 24개
    tag(M.new_feature(st, "lpattern", feature=cp["id"], n=5, dx=0, dy=0, dz=10), "거름 구멍 단", aliases=["구멍 단", "단"], dims={"n": "단 수", "dz": "단 간격"})

    # ── 스크류: 축(회전) + 나선 날(스윕, 피치=파라미터) + 윗면 위 사각 축 홈(면 위 스케치 포켓) + 모서리 필렛 · 모따기
    sc = M.new_part("스크류"); doc["parts"].append(sc)
    s = sk_poly([(0, 0), (14, 0), (14, 4), (9, 8), (9, 70), (0, 70)])
    s.add("y", 4, "=screw_h")  # 꼭대기 높이 = screw_h
    s.add("y", 5, "=screw_h")
    sketch(sc, "XZ", s, "축 단면")
    tag(M.new_feature(sc, "revolve", sketch="f1", angle=360, axis="V"), "축", aliases=["스크류 축", "심", "샤프트"])
    s = Sketch()
    q = [s.point(8.8, -2.6), s.point(20, -1.2), s.point(20, 1.2), s.point(8.8, 2.6)]
    for i in range(4):
        s.line_pts(q[i], q[(i + 1) % 4])
    s.add("x", q[1], "=screw_d/2").add("x", q[2], "=screw_d/2")
    sketch(sc, "XZ", s, "날 단면")
    tag(M.new_feature(sc, "sweep", profile="f3", helix=1.0, pitch="=pitch", height="=screw_h - 22", radius=8.8, z=10.0), "스크류 날",
        aliases=["날", "나선 날", "날개", "나선"], dims={"pitch": "피치", "height": "높이"})
    tag(M.new_feature(sc, "fillet", r=0.6, sel=">Z"), "윗 모서리 필렛", "필렛", ["라운드", "모서리 둥글기"], {"r": "반지름"})
    tag(M.new_feature(sc, "chamfer", d=0.8, sel="<Z"), "아래 모따기", "모따기", ["C면", "챔퍼"], {"d": "크기"})

    # ── 뚜껑: 회전(돔) → 윗면 위 스케치로 투입구 포켓 → 투입구 둘레 필렛
    lid = M.new_part("뚜껑"); doc["parts"].append(lid)
    s = sk_poly([(0, 0), (50, 0), (50, 12), (36, 22), (0, 22)])  # 꼭대기는 평평(투입구 자리)
    s.add("x", 1, "=drum_d/2 + 2").add("x", 2, "=drum_d/2 + 2")
    sketch(lid, "XZ", s, "뚜껑 단면")
    tag(M.new_feature(lid, "revolve", sketch="f1", angle=360, axis="V"), "몸통", aliases=["뚜껑 몸통", "돔", "커버"])
    tag(M.new_feature(lid, "shell", t="=wall", open="<Z"), "벽", aliases=["살두께", "뚜껑 벽"], dims={"t": "두께"})
    # 투입구: 뚜껑 꼭대기 평평한 면을 골라 그 위에 원을 그리고 아래로 뚫는다(면 참조 — 뚜껑 치수가 바뀌어도 같은 면)
    top, _, _ = M.rebuild(lid, env=M.eval_params(doc)[0])
    idx = max(range(len(top.val().Faces())), key=lambda k: top.val().Faces()[k].Center().z)
    s = Sketch(); c = s.circle(15, 0, 8); s.add("x", s.circles[c][0], 15).add("y", s.circles[c][0], 0).add("diameter", c, 22)
    fs = sketch(lid, {"face": M.face_ref(top, idx)}, s, "투입구(윗면 위)")
    pk = M.new_feature(lid, "pad", sketch=fs["id"], depth=30, reverse=1.0); pk["op"] = "cut"; tag(pk, "투입구", aliases=["투입 구멍", "입구", "재료 넣는 곳"], dims={"depth": "깊이"})
    return doc


def add_mates(doc):
    names = [p["name"] for p in doc["parts"]]
    i = names.index
    M.add_mate(doc, "coaxial", i("드럼"), i("스트레이너"))
    M.add_mate(doc, "offset", i("드럼"), i("스트레이너"), "=-(drum_h - wall)")
    M.add_mate(doc, "coaxial", i("드럼"), i("스크류"))
    M.add_mate(doc, "offset", i("드럼"), i("스크류"), "=-(drum_h - wall) + wall")
    M.add_mate(doc, "coaxial", i("드럼"), i("뚜껑"))
    M.add_mate(doc, "stack", i("드럼"), i("뚜껑"))
    return doc
