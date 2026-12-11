# 믹서기 칼날 회전 — 기구학(hutia_kin · hutia_kin2)으로 돌려 보는 애니메이션(조태산 2026-12-11, 곽두팔 배분 ③)
#   add_blade_motion(doc)   칼날 세트 문서에 회전 조인트 「칼날 회전」(바닥 기준 · Z 축) + 법칙 θ = 360·turns·t 를 넣는다.
#                           칼날 · 칼날 축 · 아래 커플링이 같이 돌고, 하우징 · 베어링 · O-링은 선다(베어링 안 바퀴는 따로 안 나눔).
#   with_jar(blade_doc, jar_doc, jar_z=None)  용기 문서(김춘배 「믹서기 용기」 등)를 칼날 세트 문서에 합친다 — 한 문서에서 돌리며 간섭을 본다.
#                           jar_z 를 안 주면 hutia_blender_parts.jar_z_for(바닥 윗면 = 하우징 윗면 − 하우징 솟음 6mm).
#   spin(doc, built, steps)  법칙 구동 한 바퀴 — 칸마다 {t, 각, 간섭}. 간섭은 기구학 clashes(움직이는 부품 ↔ 서 있는 부품 파고듦).
#                           처음 자리에서 이미 겹친 짝은 기구학이 빼므로 home_hits 로 따로 돌려준다(칼날이 용기를 파고든 채 시작하면 여기).
#                           돌아가는 칼날의 「가장 좁은 틈」은 칸마다 같으므로(회전 대칭 자취) clearance 를 한 번 재서 같이 돌려준다.
#   see_through(app)  화면에서 용기를 반투명으로(영상 찍기 전에).
#   install()   「믹서기 칼날 세트」 틀을 새로 만들면 처음부터 조인트 · 법칙이 들어 있게 한다(조립 작업대 › 기구학 › [법칙 구동] 바로 됨).
# 붙이는 줄(hutia_app, hutia_blender_parts 다음): import hutia_blender_motion; hutia_blender_motion.install()
import copy

import hutia_model as M
import hutia_library as L
import hutia_kin as K
import hutia_kin2 as K2
import hutia_blender_parts as B

JOINT_NAME = "칼날 회전"
SPIN_PARTS = ("칼날", "칼날 축", "아래 커플링")


def blade_joint(doc):
    return next((j for j in K.kin(doc)["joints"] if j.get("name") == JOINT_NAME), None)


def add_blade_motion(doc, turns=1.0, law=True):
    """회전 조인트 + 법칙. 이미 있으면 그것을 돌려준다(두 번 넣지 않음). turns = 1초에 도는 바퀴(그림용 — 실제 rpm 은 너무 빨라 칸이 건너뜀)."""
    j = blade_joint(doc)
    if j is None:
        names = {p["name"] for p in doc["parts"]}
        if "칼날" not in names:
            raise ValueError("칼날 부품이 없는 문서입니다 — 「믹서기 칼날 세트」 틀로 만든 문서에 쓰세요")
        j = K.add_joint(doc, "revolute", base=None, move="칼날", o=(0, 0, 0), d=(0, 0, 1),
                        follow=[n for n in SPIN_PARTS[1:] if n in names], name=JOINT_NAME)
    if law:
        K2.set_law(doc, j["id"], f"360*{float(turns):g}*t")
    return j


def with_jar(blade_doc, jar_doc, jar_z=None, jar_parts=("용기",)):
    """칼날 세트 문서 사본에 용기 문서의 부품(jar_parts, None 이면 전부) · 파라미터를 더한다. 용기는 jar_z 만큼 올려 놓는다."""
    if jar_z is None:
        jar_z = B.jar_z_for(blade_doc, jar_doc)
    d = copy.deepcopy(blade_doc)
    have = {q["name"] for q in d.get("params", [])}
    clash = [q["name"] for q in jar_doc.get("params", []) if q["name"] in have
             and str(q["expr"]) != str(next(x["expr"] for x in d["params"] if x["name"] == q["name"]))]
    if clash:
        raise ValueError(f"두 문서의 파라미터 이름이 겹칩니다(값이 다름): {', '.join(clash)}")
    d["params"] += [copy.deepcopy(q) for q in jar_doc.get("params", []) if q["name"] not in have]
    pnames = {p["name"] for p in d["parts"]}
    for p in jar_doc["parts"]:
        if jar_parts and p["name"] not in jar_parts:
            continue
        q = copy.deepcopy(p)
        if q["name"] in pnames:
            q["name"] += " (용기)"
        pl = q.setdefault("placement", {"x": 0.0, "y": 0.0, "z": 0.0})
        pl["z"] = float(pl.get("z", 0.0)) + float(jar_z)
        d["parts"].append(q)
    d["jar_z"] = float(jar_z)
    return d


def spin(doc, built=None, steps=24, t1=1.0, check=True, clearance=True):
    """법칙 구동(t: 0 → t1)을 steps 칸. → {"frames": [{t, angle, hits}], "hit_frames", "stop", "gap"(clearance 결과 또는 None)}"""
    if blade_joint(doc) is None:
        add_blade_motion(doc)
    if built is None:
        built = M.rebuild_doc(doc)[0]
    home = {}
    if check:   # 기구학 간섭은 「처음 자리에서 이미 겹친 짝」을 빼고 더 깊어진 것만 센다 — 칼날은 돌아도 겹침이 같아 안 잡히므로 따로 알린다
        mv = set(K.moving_parts(doc))
        home = {tuple(sorted(k)): round(v, 2) for k, v in K.home_hits(doc, built).items() if set(k) & mv and not set(k) <= mv}
        sol = {p["name"]: M.placed(p, b[0]).val() for p, b in zip(doc["parts"], built) if b[0] is not None}
        for k in list(home):   # 메시로 잰 파고듦은 맞닿은 원통(축-베어링)에서 헛잡힐 수 있다 — 참 입체 겹침 부피로 다시 본다
            try:
                v = sol[k[0]].intersect(sol[k[1]]).Volume()
            except Exception:
                v = 1.0
            if v < 1e-3:
                home.pop(k)
    fr, stop = K2.run_law(doc, built, 0.0, t1, steps, check=check)
    jid = blade_joint(doc)["id"]
    frames = [{"t": f["t"], "angle": f["vals"][jid][0], "hits": f["hits"], "T": f["T"]} for f in fr]
    gap = None
    if clearance:
        names = [p["name"] for p in doc["parts"]]
        jar = [n for n in names if n.startswith("용기")]
        if jar and "칼날" in names:
            sol = {p["name"]: M.placed(p, b[0]).val() for p, b in zip(doc["parts"], built) if b[0] is not None}
            gap = B.clearance(sol["칼날"], sol[jar[0]])
    return {"frames": frames, "hit_frames": sum(1 for f in frames if f["hits"]), "home_hits": home, "stop": stop, "gap": gap,
            "ok": not home and not any(f["hits"] for f in frames) and (gap is None or gap["ok"])}


def see_through(app, prefix="용기", opacity=0.25):
    """화면에서 용기(이름이 prefix 로 시작하는 부품)를 반투명으로 — 안쪽 칼날이 도는 것을 보며 구동 · 영상(문서는 안 바뀜). 바뀐 액터 수."""
    names = [p["name"] for p in app.doc["parts"]]; n = 0
    for act, info in app.pick_index.items():
        if 0 <= info[0] < len(names) and names[info[0]].startswith(prefix):
            act.GetProperty().SetOpacity(float(opacity)); n += 1
    app.rw.Render()
    return n


def install():
    """「믹서기 칼날 세트」 틀이 만들 때 조인트 · 법칙까지 넣게 감싼다(두 번 불러도 한 번)."""
    t = L._BY.get("믹서기 칼날 세트")
    if t is None or getattr(t["build"], "_with_motion", False):
        return
    old = t["build"]

    def build(doc):
        old(doc)
        add_blade_motion(doc)
    build._with_motion = True
    t["build"] = build


# ───────── 앱 [영상 저장] 단추로 칼날 회전 영상 한 번에(조태산 2026-12-11, 곽두팔 msg_f4da6cb2) ─────────
#   칼날 세트 문서에서 조립 작업대 › 기구학 2 › [영상 저장] 을 누르면:
#     ① 구동 · 법칙 구동을 안 했으면(찍을 칸이 없으면) — 조인트 「칼날 회전」이 없는 옛 문서는 넣고 — 법칙 구동 한 바퀴(24칸)를 먼저 돌린다
#     ② 찍는 동안 용기를 반투명(see_through)으로, 다 찍으면 원래대로 돌려놓는다
#   칼날 부품이 없는 문서(다른 기구)에서는 원래 [영상 저장] 그대로다(먼저 구동하라는 안내).
def _is_blade_doc(doc):
    return any(p["name"] == "칼날" for p in doc.get("parts", []))


def _opacity_back(app, saved):
    for act, op in saved:
        act.GetProperty().SetOpacity(op)
    app.rw.Render()


def hook_video(k2):
    """기구학 2 도구(Kin2Tools)의 video 를 감싼다(두 번 불러도 한 번). 돌려줌: 감쌌으면 True."""
    if getattr(k2.video, "_blade", False):
        return False
    old = k2.video

    def video(fps=12, out=None):
        a = k2.app
        if not _is_blade_doc(a.doc):
            return old(fps=fps, out=out)
        if not k2.last:
            if not K.kin(a.doc).get("laws") or blade_joint(a.doc) is None:
                add_blade_motion(a.doc)
                if hasattr(k2.kt, "fill"):
                    k2.kt.fill()
            k2._say("칼날 회전 영상: 법칙 구동 한 바퀴를 먼저 돌리는 중…"); a.repaint()
            k2.run_law(sync=True)
            if not k2.last:
                return None
        names = [p["name"] for p in a.doc["parts"]]
        saved = [(act, act.GetProperty().GetOpacity()) for act, info in a.pick_index.items()
                 if 0 <= info[0] < len(names) and names[info[0]].startswith("용기")]
        see_through(a)
        try:
            r = old(fps=fps, out=out)
        finally:
            _opacity_back(a, saved)
        k2.last_video = r
        return r
    video._blade = True
    k2.video = video
    # 단추는 만들 때 lambda: fn() 으로 묶였으므로(옛 함수를 잡음) 단추 연결도 새 함수로 바꾼다
    try:
        from PySide6.QtWidgets import QPushButton
        b = k2.box.findChild(QPushButton, "kin_video")
        if b is not None:
            b.clicked.disconnect()
            b.clicked.connect(lambda _=False: k2.video())
            b.setToolTip(b.toolTip() + " · 칼날 세트 문서는 구동 안 했으면 한 바퀴 돌리고, 용기를 반투명으로 찍음")
    except Exception:
        pass
    return True


def install_app(app):
    """앱의 기구학 2 [영상 저장] 에 칼날 회전을 잇는다. 붙이는 줄(hutia_app, 조립 패널 만든 뒤): hutia_blender_motion.install_app(self)"""
    k2 = getattr(getattr(getattr(app, "asm_panel", None), "kin", None), "k2", None)
    if k2 is None:
        return False
    return hook_video(k2)


def _hook_kin2_install():
    """hutia_kin2_ui.install 을 감싸 앞으로 만들어지는 기구학 2 도구마다 hook_video — 앱 파일에 줄을 더하지 않아도 된다."""
    try:
        import hutia_kin2_ui as K2U
    except Exception:   # 화면 없는 시험(PySide6 없음)
        return False
    if getattr(K2U.install, "_blade", False):
        return False
    old = K2U.install

    def inst(kt):
        k2 = old(kt)
        try:
            hook_video(k2)
        except Exception:
            pass
        return k2
    inst._blade = True
    K2U.install = inst
    return True


install()
_hook_kin2_install()
