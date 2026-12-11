# 휴티아 3D 웹 보기 내보내기 — 카티아 「3D PDF / 3D XML 공유」 대신.
# export_web3d(doc 또는 입체 목록, "보기.html") → 인터넷 없이 열리는 HTML 한 파일.
#   부품별 삼각망(cadquery tessellate) 을 float32 / uint16·uint32 base64 로 파일 안에 넣고,
#   아주 작은 자체 WebGL 뷰어(외부 라이브러리 · CDN 없음)로 돌리기 · 확대 · 이동, 부품 트리(보이기/숨기기),
#   단면 평면 슬라이더, 두 점 거리 재기(mm), 분해 슬라이더, 제목 · 작성일을 보여 준다.
# 새 파일만 씀(기존 모듈은 읽기만): 문서는 hutia_assembly.rebuild_doc(없으면 hutia_model.rebuild_doc) 로 만들고
#   hutia_model.placed 로 조립 자리에 놓은 모양을 삼각망으로 만든다. 분해 방향은 hutia_assembly.explode.
import base64
import datetime
import html
import json
import os
import shutil
import subprocess
import tempfile

import numpy as np
import cadquery as cq

TOL = 0.1        # 삼각망 현 높이 허용(mm)
ANG_TOL = 0.2    # 각도 허용(rad)
PALETTE = [(0.36, 0.55, 0.80), (0.90, 0.55, 0.25), (0.45, 0.70, 0.40), (0.80, 0.35, 0.40),
           (0.60, 0.48, 0.78), (0.35, 0.72, 0.74), (0.85, 0.75, 0.30), (0.62, 0.62, 0.66)]


# ───────── 모양 꺼내기 ─────────
def _shape(s):
    """Workplane · Shape · OCP 모양 → cq.Shape(여러 개면 Compound)."""
    if s is None:
        return None
    if isinstance(s, cq.Workplane):
        vals = [v for v in s.vals() if isinstance(v, cq.Shape)]
        if not vals:
            return None
        return vals[0] if len(vals) == 1 else cq.Compound.makeCompound(vals)
    if isinstance(s, cq.Shape):
        return s
    return cq.Shape.cast(s)  # TopoDS_Shape


def exact_bbox(shape):
    """허용 오차로 부풀리지 않은 경계 상자 (xmin, ymin, zmin, xmax, ymax, zmax)."""
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    b = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape.wrapped, b, False, False)
    return tuple(float(v) for v in b.Get())


def _material_color(material):
    try:
        import hutia_engine as E
        return tuple(E.PRESETS[material][0]) if material in E.PRESETS else None
    except Exception:
        return None


def collect(src, built=None, tol=TOL, ang_tol=ANG_TOL):
    """doc(dict) 또는 입체 목록 → [{name, color, material, hidden, shape, explode}] (삼각망 전)."""
    items = []
    if isinstance(src, dict) and "parts" in src:
        doc = src
        if built is None:
            try:
                import hutia_assembly as A
                built = A.rebuild_doc(doc)[0]
            except ImportError:
                import hutia_model as M
                built = M.rebuild_doc(doc)[0]
        import hutia_model as M
        try:
            import hutia_assembly as A
            ex = A.explode(doc, built)
        except Exception:
            ex = {}
        mats = [p.get("material", "") for p in doc["parts"]]
        same_mat = len(set(mats)) <= 1  # 재질이 다 같으면(예: 전부 스테인리스) 부품 구별이 안 되므로 팔레트 색
        for i, (p, b) in enumerate(zip(doc["parts"], built)):
            sh = _shape(M.placed(p, b[0])) if b and b[0] is not None else None
            if sh is None:
                continue
            col = p.get("color") or (None if same_mat else _material_color(p.get("material"))) or PALETTE[i % len(PALETTE)]
            items.append({"name": p["name"], "color": list(col)[:3], "material": p.get("material", ""),
                          "hidden": bool(p.get("hidden")), "shape": sh, "explode": ex.get(p["name"])})
    else:
        for i, it in enumerate(src):
            if isinstance(it, dict):
                d = dict(it); sh = _shape(d.pop("solid", None) or d.pop("shape", None))
            elif isinstance(it, (tuple, list)):
                d = {"name": it[0]}; sh = _shape(it[1])
                if len(it) > 2:
                    d["color"] = it[2]
            else:
                d = {}; sh = _shape(it)
            if sh is None:
                continue
            items.append({"name": str(d.get("name") or f"부품.{i + 1}"), "color": list(d.get("color") or PALETTE[i % len(PALETTE)])[:3],
                          "material": d.get("material", ""), "hidden": bool(d.get("hidden")), "shape": sh, "explode": d.get("explode")})
    # 분해 방향이 없으면 조립 가운데에서 바깥으로(hutia_assembly.explode 와 같은 식, 나무 깊이 없이)
    if any(it["explode"] is None for it in items) and items:
        boxes = [exact_bbox(it["shape"]) for it in items]
        cen = np.array([[(b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2] for b in boxes])
        big = max(float(np.linalg.norm(np.array(b[3:]) - np.array(b[:3]))) for b in boxes)
        c0 = cen.mean(axis=0)
        for it, c in zip(items, cen):
            if it["explode"] is None:
                d = c - c0; L = float(np.linalg.norm(d))
                d = d / L if L > 1e-6 else np.array([0, 0, 1.0])
                it["explode"] = tuple(float(x) for x in d * (L * 0.6 + 0.15 * big)) if len(items) > 1 else (0.0, 0.0, 0.0)
    return items


def mesh(shape, tol=TOL, ang_tol=ANG_TOL):
    """cadquery tessellate → (꼭짓점 float32 (n,3), 삼각형 uint32 (m,3))."""
    v, t = shape.tessellate(tol, ang_tol)
    P = np.array([(p.x, p.y, p.z) for p in v], dtype=np.float32).reshape(-1, 3)
    T = np.array(t, dtype=np.uint32).reshape(-1, 3)
    return P, T


# ───────── base64 ─────────
def b64_encode(arr):
    return base64.b64encode(np.ascontiguousarray(arr).tobytes()).decode("ascii")


def b64_decode(s, dtype):
    return np.frombuffer(base64.b64decode(s), dtype=dtype)


def build_data(src, title="휴티아 3D 보기", built=None, tol=TOL, ang_tol=ANG_TOL, date=None):
    """HTML 에 넣을 자료(dict). 부품마다 pos(float32 b64) · idx(uint16/uint32 b64) · 삼각형 수 · 경계 상자 · 분해 방향."""
    items = collect(src, built=built, tol=tol, ang_tol=ang_tol)
    parts = []
    for it in items:
        P, T = mesh(it["shape"], tol, ang_tol)
        it16 = len(P) < 65536
        bb = exact_bbox(it["shape"])
        parts.append({"name": it["name"], "color": [round(float(c), 4) for c in it["color"]], "material": it["material"],
                      "hidden": it["hidden"], "nvert": int(len(P)), "ntri": int(len(T)), "itype": 16 if it16 else 32,
                      "bbox": [round(x, 4) for x in bb], "explode": [round(float(x), 4) for x in (it["explode"] or (0, 0, 0))],
                      "pos": b64_encode(P), "idx": b64_encode(T.astype(np.uint16 if it16 else np.uint32))})
    if parts:
        bbs = np.array([p["bbox"] for p in parts])
        box = [float(x) for x in list(bbs[:, :3].min(0)) + list(bbs[:, 3:].max(0))]
    else:
        box = [0.0] * 6
    return {"format": "hutia-web3d/1", "title": title, "date": date or datetime.date.today().isoformat(), "units": "mm",
            "tol": tol, "bbox": box, "ntri": sum(p["ntri"] for p in parts), "parts": parts}


def read_data(path):
    """만든 HTML 에서 자료(dict)를 다시 읽는다(시험 · 다른 도구용)."""
    with open(path, encoding="utf-8") as f:
        s = f.read()
    a = s.index('<script type="application/json" id="hutia-data">') + len('<script type="application/json" id="hutia-data">')
    b = s.index("</script>", a)
    return json.loads(s[a:b])


def part_arrays(p):
    """자료의 부품 하나 → (꼭짓점 (n,3) float32, 삼각형 (m,3))."""
    P = b64_decode(p["pos"], np.float32).reshape(-1, 3)
    T = b64_decode(p["idx"], np.uint16 if p["itype"] == 16 else np.uint32).reshape(-1, 3)
    return P, T


# ───────── HTML ─────────
def export_web3d(src, path, title=None, built=None, tol=TOL, ang_tol=ANG_TOL, date=None):
    """doc 또는 입체 목록 → 혼자 열리는 HTML 한 파일. 돌려줌: 자료 요약 dict(path · size · parts · ntri)."""
    if title is None:
        title = (src.get("title") or src.get("name") or os.path.splitext(os.path.basename(src.get("_path", "")))[0]
                 if isinstance(src, dict) else None) or "휴티아 3D 보기"
    data = build_data(src, title=title, built=built, tol=tol, ang_tol=ang_tol, date=date)
    js = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/").replace("<!--", "<\\!--")
    out = _TEMPLATE.replace("%%TITLE%%", html.escape(title)).replace("%%DATA%%", js).replace("%%JS%%", _VIEWER_JS)
    d = os.path.dirname(os.path.abspath(path))
    os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(out)
    return {"path": os.path.abspath(path), "size": os.path.getsize(path), "parts": len(data["parts"]), "ntri": data["ntri"]}


# ───────── 헤드리스 크롬(있으면): 캡처 · DOM 확인 ─────────
def find_browser():
    for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"):
        if os.path.exists(p):
            return p
    return shutil.which("chrome") or shutil.which("msedge") or shutil.which("chromium")


def _chrome(html_path, extra, timeout=90, hash=""):
    exe = find_browser()
    if not exe:
        return None
    prof = tempfile.mkdtemp(prefix="hutia_web3d_")
    url = "file:///" + os.path.abspath(html_path).replace("\\", "/") + ("#" + hash if hash else "")
    cmd = [exe, "--headless=new", "--no-first-run", "--no-default-browser-check", f"--user-data-dir={prof}",
           "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--hide-scrollbars",
           "--virtual-time-budget=8000"] + extra + [url]
    try:
        return subprocess.run(cmd, capture_output=True, timeout=timeout)
    except Exception:
        return None
    finally:
        shutil.rmtree(prof, ignore_errors=True)


def screenshot(html_path, png_path, size=(1400, 860), hash=""):
    """헤드리스 크롬으로 PNG 캡처(hash: 처음 화면 예 "explode=60&section=Y:0.5"). 브라우저가 없거나 실패하면 None."""
    png_path = os.path.abspath(png_path)
    if os.path.exists(png_path):
        os.remove(png_path)
    _chrome(html_path, [f"--window-size={size[0]},{size[1]}", f"--screenshot={png_path}"], hash=hash)
    return png_path if os.path.exists(png_path) and os.path.getsize(png_path) > 1000 else None


def browser_check(html_path, hash="selftest=1"):
    """헤드리스 크롬으로 열어 뷰어가 읽은 결과(body data-ready JSON)를 돌려준다. 브라우저가 없으면 None."""
    r = _chrome(html_path, ["--window-size=1000,700", "--dump-dom"], hash=hash)
    if r is None:
        return None
    dom = r.stdout.decode("utf-8", "replace")
    import re
    m = re.search(r'data-ready="([^"]*)"', dom)
    if not m:
        return {"ok": False, "error": (re.search(r'data-error="([^"]*)"', dom) or [None, "data-ready 없음"])[1]}
    return json.loads(html.unescape(m.group(1)))


# ───────── 뷰어(HTML · CSS · JS) — 외부 파일 없음 ─────────
_TEMPLATE = r"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="generator" content="Hutia web3d">
<title>%%TITLE%%</title>
<style>
*{box-sizing:border-box}html,body{margin:0;height:100%;overflow:hidden;font:13px/1.4 "Malgun Gothic","Apple SD Gothic Neo",system-ui,sans-serif;color:#1f2933;background:#e9edf2}
#top{position:absolute;left:0;right:0;top:0;height:46px;display:flex;align-items:center;gap:16px;padding:0 14px;background:#1f2a37;color:#f1f5f9}
#top h1{font-size:16px;margin:0;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#top .meta{font-size:12px;color:#b7c3d0;white-space:nowrap}#top .sp{flex:1}
#left,#right{position:absolute;top:46px;bottom:28px;width:236px;background:#f8fafc;overflow:auto;padding:10px 12px}
#left{left:0;border-right:1px solid #d5dbe3}#right{right:0;border-left:1px solid #d5dbe3}
#view{position:absolute;top:46px;bottom:28px;left:236px;right:236px}
#view canvas{position:absolute;left:0;top:0;width:100%;height:100%;display:block}#gl{cursor:grab}#ov{pointer-events:none}
#status{position:absolute;left:0;right:0;bottom:0;height:28px;padding:5px 12px;font-size:12px;background:#f1f4f8;border-top:1px solid #d5dbe3;color:#52606d;white-space:nowrap;overflow:hidden}
h2{font-size:12px;margin:12px 0 6px;color:#52606d;font-weight:600;letter-spacing:.02em}h2:first-child{margin-top:0}
.row{display:flex;align-items:center;gap:6px;margin:4px 0}.row label{flex:1}
.part{display:flex;align-items:center;gap:6px;padding:4px 4px;border-radius:4px;cursor:pointer}.part:hover{background:#e7edf5}.part.sel{background:#dbe7f7}
.part .sw{width:12px;height:12px;border-radius:2px;border:1px solid #0003;flex:none}.part .nm{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.part .n{font-size:11px;color:#7b8794}
button{font:inherit;padding:4px 8px;border:1px solid #c4cdd6;border-radius:4px;background:#fff;cursor:pointer;color:#1f2933}
button:hover{background:#eef3f8}button.on{background:#2563eb;color:#fff;border-color:#2563eb}
.btns{display:flex;flex-wrap:wrap;gap:4px}input[type=range]{width:100%}select{font:inherit}
.val{font-variant-numeric:tabular-nums;color:#334e68}#meas{font-variant-numeric:tabular-nums;background:#fff;border:1px solid #d5dbe3;border-radius:4px;padding:6px;min-height:52px;white-space:pre-line}
.info{font-size:12px;color:#52606d;font-variant-numeric:tabular-nums;white-space:pre-line}
#err{position:absolute;left:50%;top:40%;transform:translate(-50%,-50%);background:#fff;padding:16px 20px;border:1px solid #e0a0a0;border-radius:6px;display:none;color:#9b1c1c}
</style></head>
<body>
<div id="top"><h1 id="ttl">%%TITLE%%</h1><span class="meta" id="date"></span><span class="meta" id="unit"></span><span class="sp"></span><span class="meta" id="tot"></span></div>
<div id="left"><h2>부품 트리</h2><div class="btns" style="margin-bottom:6px"><button id="allOn">모두 보이기</button><button id="allOff">모두 숨기기</button></div><div id="tree"></div>
<h2>선택한 부품</h2><div class="info" id="selinfo">부품을 누르면 정보가 나옵니다.</div></div>
<div id="view"><canvas id="gl"></canvas><canvas id="ov"></canvas><div id="err"></div></div>
<div id="right">
<h2>보기</h2><div class="btns"><button data-v="fit">맞춤</button><button data-v="iso">등각</button><button data-v="front">정면</button><button data-v="top">위</button><button data-v="right">오른쪽</button></div>
<div class="row" style="margin-top:6px"><label><input type="checkbox" id="ortho"> 평행 투영</label><label><input type="checkbox" id="edges" checked> 모서리선</label></div>
<h2>단면</h2><div class="row"><label><input type="checkbox" id="secOn"> 단면 켜기</label><select id="secAx"><option>X</option><option>Y</option><option selected>Z</option></select><button id="secFlip" title="남길 쪽 뒤집기">⇅</button></div>
<input type="range" id="secPos" min="0" max="1000" value="500"><div class="row"><span>위치</span><span class="val" id="secVal"></span></div>
<h2>분해</h2><input type="range" id="expl" min="0" max="100" value="0"><div class="row"><span>분해 정도</span><span class="val" id="explVal">0%</span></div>
<h2>거리 재기 (mm)</h2><div class="btns"><button id="measBtn">두 점 재기</button><button id="measClr">지우기</button></div>
<div id="meas" style="margin-top:6px">버튼을 누르고 모델 위 두 점을 누르세요.</div>
<h2>전체</h2><div class="info" id="allinfo"></div>
</div>
<div id="status">왼쪽 끌기: 돌리기 · 오른쪽/가운데 끌기(또는 Shift+왼쪽): 이동 · 휠: 확대/축소 · 두 번 누르기: 그 점을 가운데로 · 단위 mm</div>
<script type="application/json" id="hutia-data">%%DATA%%</script>
<script>
%%JS%%
</script>
</body></html>
"""

_VIEWER_JS = r"""
(function(){
"use strict";
var D, parts=[], gl, isGL2=false, prog, lineProg, cv, ov, ctx2;
function $(i){return document.getElementById(i);}
function fail(msg){var e=$('err');e.style.display='block';e.textContent='3D 보기를 열지 못했습니다: '+msg;document.body.setAttribute('data-error',String(msg));}
function b64(s){var bin=atob(s),n=bin.length,u=new Uint8Array(n);for(var i=0;i<n;i++)u[i]=bin.charCodeAt(i);return u.buffer;}
function f2(v){return (Math.round(v*100)/100).toFixed(2);}
// ── 벡터 · 행렬(열 우선 4x4) ──
function sub(a,b){return [a[0]-b[0],a[1]-b[1],a[2]-b[2]];} function add(a,b){return [a[0]+b[0],a[1]+b[1],a[2]+b[2]];}
function mul(a,s){return [a[0]*s,a[1]*s,a[2]*s];} function dot(a,b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
function cross(a,b){return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];}
function len(a){return Math.sqrt(dot(a,a));} function norm(a){var l=len(a)||1;return [a[0]/l,a[1]/l,a[2]/l];}
function mm(a,b){var r=new Float32Array(16);for(var i=0;i<4;i++)for(var j=0;j<4;j++){var s=0;for(var k=0;k<4;k++)s+=a[k*4+j]*b[i*4+k];r[i*4+j]=s;}return r;}
function lookAt(e,t,u){var f=norm(sub(t,e)),s=norm(cross(f,u)),q=cross(s,f);
 return new Float32Array([s[0],q[0],-f[0],0, s[1],q[1],-f[1],0, s[2],q[2],-f[2],0, -dot(s,e),-dot(q,e),dot(f,e),1]);}
function persp(fy,a,n,f){var t=1/Math.tan(fy/2);return new Float32Array([t/a,0,0,0, 0,t,0,0, 0,0,(f+n)/(n-f),-1, 0,0,2*f*n/(n-f),0]);}
function ortho(h,a,n,f){var w=h*a;return new Float32Array([1/w,0,0,0, 0,1/h,0,0, 0,0,-2/(f-n),0, 0,0,-(f+n)/(f-n),1]);}

// ── 상태 ──
var cam={t:[0,0,0],dist:100,yaw:-0.9,pitch:0.55,fov:35*Math.PI/180,ortho:false};
var box, diag, sec={on:false,ax:2,flip:false,pos:0}, explT=0, showEdges=true, sel=-1;
var meas={on:false,pts:[]}, dirty=true, VP=null, eye=[0,0,0];

function init(){
 D=JSON.parse($('hutia-data').textContent);
 $('date').textContent='작성일 '+D.date; $('unit').textContent='단위: '+D.units;
 box=D.bbox; diag=len(sub(box.slice(3),box.slice(0,3)))||1;
 cv=$('gl'); ov=$('ov'); ctx2=ov.getContext('2d');
 gl=cv.getContext('webgl2',{antialias:true,preserveDrawingBuffer:true});
 if(gl)isGL2=true;else{gl=cv.getContext('webgl',{antialias:true,preserveDrawingBuffer:true})||cv.getContext('experimental-webgl');}
 if(!gl){fail('이 브라우저는 WebGL 을 지원하지 않습니다');return;}
 if(!isGL2&&!gl.getExtension('OES_element_index_uint')){D.parts.forEach(function(p){if(p.itype===32)fail('큰 부품(32비트 번호)을 그릴 수 없는 브라우저입니다');});}
 var tri=0;
 D.parts.forEach(function(p,i){
  var P=new Float32Array(b64(p.pos)), I=p.itype===16?new Uint16Array(b64(p.idx)):new Uint32Array(b64(p.idx));
  var nv=P.length/3, N=new Float32Array(P.length);
  for(var k=0;k<I.length;k+=3){var a=I[k]*3,b=I[k+1]*3,c=I[k+2]*3;
   var ux=P[b]-P[a],uy=P[b+1]-P[a+1],uz=P[b+2]-P[a+2],vx=P[c]-P[a],vy=P[c+1]-P[a+1],vz=P[c+2]-P[a+2];
   var nx=uy*vz-uz*vy,ny=uz*vx-ux*vz,nz=ux*vy-uy*vx;
   N[a]+=nx;N[a+1]+=ny;N[a+2]+=nz;N[b]+=nx;N[b+1]+=ny;N[b+2]+=nz;N[c]+=nx;N[c+1]+=ny;N[c+2]+=nz;}
  // 면 경계선: 삼각망은 면마다 꼭짓점을 따로 가지므로 한 삼각형에만 쓰인 변 = B-rep 모서리
  var cnt=new Map(), E=[];
  for(var k2=0;k2<I.length;k2+=3)for(var e=0;e<3;e++){var a2=I[k2+e],b2=I[k2+(e+1)%3],key=a2<b2?a2*nv+b2:b2*nv+a2;cnt.set(key,(cnt.get(key)||0)+1);}
  cnt.forEach(function(v,key){if(v===1){E.push(Math.floor(key/nv),key%nv);}});
  var EI=p.itype===16?new Uint16Array(E):new Uint32Array(E);
  var o={d:p,P:P,I:I,vis:!p.hidden,nt:I.length/3,ne:EI.length/2,
   vb:buf(gl.ARRAY_BUFFER,P),nb:buf(gl.ARRAY_BUFFER,N),ib:buf(gl.ELEMENT_ARRAY_BUFFER,I),eb:buf(gl.ELEMENT_ARRAY_BUFFER,EI),
   it:p.itype===16?gl.UNSIGNED_SHORT:gl.UNSIGNED_INT};
  tri+=o.nt; parts.push(o);
 });
 prog=mkprog(VS,FS);
 $('tot').textContent='부품 '+parts.length+'개 · 삼각형 '+tri.toLocaleString();
 $('allinfo').textContent='크기 X '+f2(box[3]-box[0])+' × Y '+f2(box[4]-box[1])+' × Z '+f2(box[5]-box[2])+' mm\n삼각망 허용 '+D.tol+' mm';
 buildTree(); bindUI(); resize(); view('iso');
 // 주소 뒤 #explode=60&section=Y:0.5&view=front — 공유 링크로 처음 화면을 정한다
 var H={};location.hash.replace(/^#/,'').split('&').forEach(function(kv){var s=kv.split('=');if(s[0])H[s[0]]=decodeURIComponent(s[1]||'');});
 if(H.explode){$('expl').value=+H.explode;$('expl').oninput();}
 if(H.section){var q=H.section.split(':');$('secOn').checked=true;$('secAx').value=(q[0]||'Z').toUpperCase();$('secPos').value=Math.round((+(q[1]||0.5))*1000);sec.flip=q[2]==='flip';$('secAx').onchange();}
 if(H.view)view(H.view);
 fit();
 window.addEventListener('resize',function(){resize();dirty=true;});
 frame(); draw();
 var st=null;if(H.selftest){var hp=pick(cv.clientWidth/2,cv.clientHeight/2);st=hp?{i:hp.i,p:hp.p}:false;}  // 시험용: 화면 가운데 고르기
 document.body.setAttribute('data-ready',JSON.stringify({ok:true,parts:parts.length,ntri:tri,gl2:isGL2,pick:st,
  names:parts.map(function(o){return o.d.name;}),edges:parts.reduce(function(s,o){return s+o.ne;},0)}));
}
function buf(t,a){var b=gl.createBuffer();gl.bindBuffer(t,b);gl.bufferData(t,a,gl.STATIC_DRAW);return b;}
var VS='attribute vec3 aP;attribute vec3 aN;uniform mat4 uVP;uniform vec3 uOff;varying vec3 vW;varying vec3 vN;'+
 'void main(){vec3 w=aP+uOff;vW=w;vN=aN;gl_Position=uVP*vec4(w,1.0);}';
var FS='precision highp float;uniform vec3 uCol;uniform vec4 uClip;uniform float uClipOn;uniform vec3 uEye;uniform float uLine;uniform float uHi;'+
 'varying vec3 vW;varying vec3 vN;'+
 'void main(){if(uClipOn>0.5&&dot(vW,uClip.xyz)>uClip.w)discard;'+
 'if(uLine>0.5){gl_FragColor=vec4(uCol,1.0);return;}'+
 'vec3 c=mix(uCol,vec3(1.0,0.62,0.1),uHi*0.55);'+
 'if(!gl_FrontFacing&&uClipOn>0.5){float h=step(0.5,fract((gl_FragCoord.x+gl_FragCoord.y)/8.0));gl_FragColor=vec4(mix(c*0.45,vec3(0.85,0.2,0.2),0.35+0.15*h),1.0);return;}'+
 'vec3 n=normalize(vN);if(!gl_FrontFacing)n=-n;vec3 v=normalize(uEye-vW);'+
 'vec3 l1=normalize(v+vec3(0.0,0.0,0.35));vec3 l2=normalize(vec3(-0.4,0.5,0.8));'+
 'float d=max(dot(n,l1),0.0)*0.62+max(dot(n,l2),0.0)*0.25;vec3 h=normalize(l1+v);float s=pow(max(dot(n,h),0.0),48.0)*0.28;'+
 'gl_FragColor=vec4(c*(0.28+d)+vec3(s),1.0);}';
function mkprog(vs,fs){
 function sh(t,s){var o=gl.createShader(t);gl.shaderSource(o,s);gl.compileShader(o);if(!gl.getShaderParameter(o,gl.COMPILE_STATUS))throw new Error(gl.getShaderInfoLog(o));return o;}
 var p=gl.createProgram();gl.attachShader(p,sh(gl.VERTEX_SHADER,vs));gl.attachShader(p,sh(gl.FRAGMENT_SHADER,fs));
 gl.bindAttribLocation(p,0,'aP');gl.bindAttribLocation(p,1,'aN');gl.linkProgram(p);
 if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw new Error(gl.getProgramInfoLog(p));
 var u={};['uVP','uOff','uCol','uClip','uClipOn','uEye','uLine','uHi'].forEach(function(n){u[n]=gl.getUniformLocation(p,n);});p.u=u;return p;}

// ── 부품 트리 ──
function hex(c){return '#'+c.map(function(x){return ('0'+Math.round(Math.max(0,Math.min(1,x))*255).toString(16)).slice(-2);}).join('');}
function buildTree(){
 var t=$('tree');t.innerHTML='';
 parts.forEach(function(o,i){
  var r=document.createElement('div');r.className='part';r.title=o.d.name+(o.d.material?' · '+o.d.material:'');
  var cb=document.createElement('input');cb.type='checkbox';cb.checked=o.vis;cb.title='보이기/숨기기';
  cb.addEventListener('click',function(ev){ev.stopPropagation();o.vis=cb.checked;dirty=true;});
  var sw=document.createElement('span');sw.className='sw';sw.style.background=hex(o.d.color);
  var nm=document.createElement('span');nm.className='nm';nm.textContent=o.d.name;
  var n=document.createElement('span');n.className='n';n.textContent=o.nt.toLocaleString()+'△';
  r.appendChild(cb);r.appendChild(sw);r.appendChild(nm);r.appendChild(n);
  r.addEventListener('click',function(){select(sel===i?-1:i);});
  o.row=r;o.cb=cb;t.appendChild(r);
 });
}
function select(i){sel=i;parts.forEach(function(o,k){o.row.classList.toggle('sel',k===i);});
 if(i<0){$('selinfo').textContent='부품을 누르면 정보가 나옵니다.';}
 else{var d=parts[i].d,b=d.bbox;$('selinfo').textContent=d.name+(d.material?'\n재질: '+d.material:'')+'\n크기: '+f2(b[3]-b[0])+' × '+f2(b[4]-b[1])+' × '+f2(b[5]-b[2])+' mm'+
  '\n최소: '+f2(b[0])+', '+f2(b[1])+', '+f2(b[2])+'\n최대: '+f2(b[3])+', '+f2(b[4])+', '+f2(b[5])+'\n삼각형: '+parts[i].nt.toLocaleString();}
 dirty=true;}

// ── 화면 ──
function resize(){var r=cv.parentNode.getBoundingClientRect(),k=window.devicePixelRatio||1;
 [cv,ov].forEach(function(c){c.width=Math.max(1,Math.round(r.width*k));c.height=Math.max(1,Math.round(r.height*k));});}
function camEye(){var cp=Math.cos(cam.pitch);return add(cam.t,mul([cp*Math.cos(cam.yaw),cp*Math.sin(cam.yaw),Math.sin(cam.pitch)],cam.dist));}
function basis(){var e=camEye(),f=norm(sub(cam.t,e)),r=norm(cross(f,[0,0,1]));if(len(cross(f,[0,0,1]))<1e-6)r=[1,0,0];return {e:e,f:f,r:r,u:cross(r,f)};}
function offOf(o){return mul(o.d.explode,explT);}
function clipPlane(){var n=[0,0,0];n[sec.ax]=sec.flip?-1:1;return [n[0],n[1],n[2],sec.flip?-sec.pos:sec.pos];}
function draw(){
 dirty=false;var W=cv.width,H=cv.height,a=W/H;gl.viewport(0,0,W,H);
 gl.clearColor(0.913,0.929,0.949,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.enable(gl.DEPTH_TEST);gl.disable(gl.CULL_FACE);
 eye=camEye();var near=Math.max(cam.dist-diag*3,cam.dist*0.002),far=cam.dist+diag*4;
 var P=cam.ortho?ortho(cam.dist*Math.tan(cam.fov/2),a,cam.dist-diag*4,cam.dist+diag*4):persp(cam.fov,a,near,far);
 VP=mm(P,lookAt(eye,cam.t,[0,0,1]));
 gl.useProgram(prog);var u=prog.u;gl.uniformMatrix4fv(u.uVP,false,VP);gl.uniform3fv(u.uEye,eye);
 gl.uniform4fv(u.uClip,clipPlane());gl.uniform1f(u.uClipOn,sec.on?1:0);
 gl.enableVertexAttribArray(0);
 parts.forEach(function(o,i){if(!o.vis)return;
  gl.uniform3fv(u.uOff,offOf(o));gl.uniform3fv(u.uCol,o.d.color);gl.uniform1f(u.uHi,i===sel?1:0);gl.uniform1f(u.uLine,0);
  gl.bindBuffer(gl.ARRAY_BUFFER,o.vb);gl.vertexAttribPointer(0,3,gl.FLOAT,false,0,0);
  gl.enableVertexAttribArray(1);gl.bindBuffer(gl.ARRAY_BUFFER,o.nb);gl.vertexAttribPointer(1,3,gl.FLOAT,false,0,0);
  gl.enable(gl.POLYGON_OFFSET_FILL);gl.polygonOffset(1,1);
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,o.ib);gl.drawElements(gl.TRIANGLES,o.I.length,o.it,0);
  gl.disable(gl.POLYGON_OFFSET_FILL);
  if(showEdges&&o.ne){gl.disableVertexAttribArray(1);gl.vertexAttrib3f(1,0,0,1);gl.uniform1f(u.uLine,1);
   gl.uniform3fv(u.uCol,i===sel?[0.75,0.35,0.0]:mul(o.d.color,0.3));
   gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,o.eb);gl.drawElements(gl.LINES,o.ne*2,o.it,0);}
 });
 overlay();
}
function proj(p){var x=VP[0]*p[0]+VP[4]*p[1]+VP[8]*p[2]+VP[12],y=VP[1]*p[0]+VP[5]*p[1]+VP[9]*p[2]+VP[13],w=VP[3]*p[0]+VP[7]*p[1]+VP[11]*p[2]+VP[15];
 return [(x/w*0.5+0.5)*ov.width,(0.5-y/w*0.5)*ov.height,w];}
function overlay(){
 var c=ctx2,k=window.devicePixelRatio||1;c.clearRect(0,0,ov.width,ov.height);
 // 축 표시(왼쪽 아래)
 var b=basis(),O=[46*k,ov.height-46*k],L=30*k;c.lineWidth=2*k;c.font=(11*k)+'px sans-serif';
 [[1,0,0,'#d64545','X'],[0,1,0,'#3f9142','Y'],[0,0,1,'#2f6fd6','Z']].forEach(function(a){var v=[a[0],a[1],a[2]],x=dot(v,b.r),y=dot(v,b.u);
  c.strokeStyle=a[3];c.fillStyle=a[3];c.beginPath();c.moveTo(O[0],O[1]);c.lineTo(O[0]+x*L,O[1]-y*L);c.stroke();c.fillText(a[4],O[0]+x*L*1.25-3*k,O[1]-y*L*1.25+4*k);});
 var pts=meas.pts.map(function(m){return add(m.p,mul(parts[m.i].d.explode,explT));});
 if(pts.length===2){var A=proj(pts[0]),B=proj(pts[1]);c.strokeStyle='#d97706';c.lineWidth=2*k;c.setLineDash([6*k,4*k]);c.beginPath();c.moveTo(A[0],A[1]);c.lineTo(B[0],B[1]);c.stroke();c.setLineDash([]);
  var t=f2(len(sub(pts[1],pts[0])))+' mm',mx=(A[0]+B[0])/2,my=(A[1]+B[1])/2;c.font='bold '+(13*k)+'px sans-serif';var w=c.measureText(t).width;
  c.fillStyle='rgba(255,255,255,.92)';c.fillRect(mx-w/2-5*k,my-11*k,w+10*k,20*k);c.fillStyle='#92400e';c.fillText(t,mx-w/2,my+4*k);}
 pts.forEach(function(p,j){var s=proj(p);if(s[2]<=0)return;c.fillStyle=j?'#2563eb':'#16a34a';c.strokeStyle='#fff';c.lineWidth=2*k;c.beginPath();c.arc(s[0],s[1],5*k,0,7);c.fill();c.stroke();});
}
function frame(){if(dirty)draw();requestAnimationFrame(frame);}

// ── 시점 ──
function fit(){var vis=parts.filter(function(o){return o.vis;});if(!vis.length)vis=parts;
 var lo=[1e30,1e30,1e30],hi=[-1e30,-1e30,-1e30];
 vis.forEach(function(o){var b=o.d.bbox,f=offOf(o);for(var k=0;k<3;k++){lo[k]=Math.min(lo[k],b[k]+f[k]);hi[k]=Math.max(hi[k],b[k+3]+f[k]);}});
 cam.t=mul(add(lo,hi),0.5);var r=len(sub(hi,lo))/2||1,a=cv.width/cv.height;
 cam.dist=r/Math.sin(cam.fov/2)/Math.min(1,a)*1.05;dirty=true;}
function view(v){var Y={iso:[-0.9,0.55],front:[-Math.PI/2,0],top:[-Math.PI/2,Math.PI/2-1e-4],right:[0,0]}[v];if(Y){cam.yaw=Y[0];cam.pitch=Y[1];}dirty=true;}

// ── 고르기(광선 · 삼각형) ──
function ray(x,y){var b=basis(),nx=x/cv.clientWidth*2-1,ny=1-y/cv.clientHeight*2,a=cv.width/cv.height,h=Math.tan(cam.fov/2);
 if(cam.ortho){var H=cam.dist*h;return {o:add(add(b.e,mul(b.r,nx*H*a)),mul(b.u,ny*H)),d:b.f};}
 return {o:b.e,d:norm(add(b.f,add(mul(b.r,nx*h*a),mul(b.u,ny*h))))};}
function pick(x,y){var R=ray(x,y),best=null,cp=clipPlane();
 parts.forEach(function(o,i){if(!o.vis)return;var f=offOf(o),O=sub(R.o,f),Dd=R.d,P=o.P,I=o.I;
  var b=o.d.bbox,t0=-1e30,t1=1e30;   // 상자 먼저
  for(var k=0;k<3;k++){if(Math.abs(Dd[k])<1e-12){if(O[k]<b[k]||O[k]>b[k+3])return;}else{var ta=(b[k]-O[k])/Dd[k],tb=(b[k+3]-O[k])/Dd[k];if(ta>tb){var s=ta;ta=tb;tb=s;}t0=Math.max(t0,ta);t1=Math.min(t1,tb);}}
  if(t0>t1+1e-6||t1<0)return;
  for(var k2=0;k2<I.length;k2+=3){var a=I[k2]*3,bb=I[k2+1]*3,c=I[k2+2]*3;
   var e1x=P[bb]-P[a],e1y=P[bb+1]-P[a+1],e1z=P[bb+2]-P[a+2],e2x=P[c]-P[a],e2y=P[c+1]-P[a+1],e2z=P[c+2]-P[a+2];
   var px=Dd[1]*e2z-Dd[2]*e2y,py=Dd[2]*e2x-Dd[0]*e2z,pz=Dd[0]*e2y-Dd[1]*e2x,det=e1x*px+e1y*py+e1z*pz;
   if(Math.abs(det)<1e-12)continue;var inv=1/det,tx=O[0]-P[a],ty=O[1]-P[a+1],tz=O[2]-P[a+2],uu=(tx*px+ty*py+tz*pz)*inv;if(uu<0||uu>1)continue;
   var qx=ty*e1z-tz*e1y,qy=tz*e1x-tx*e1z,qz=tx*e1y-ty*e1x,vv=(Dd[0]*qx+Dd[1]*qy+Dd[2]*qz)*inv;if(vv<0||uu+vv>1)continue;
   var t=(e2x*qx+e2y*qy+e2z*qz)*inv;if(t<=0||(best&&t>=best.t))continue;
   var hp=add(O,mul(Dd,t)),wp=add(hp,f);if(sec.on&&dot(wp,cp)>cp[3])continue;
   best={t:t,i:i,p:hp};}
 });return best;}

// ── 입력 ──
function bindUI(){
 var drag=null;
 cv.addEventListener('contextmenu',function(e){e.preventDefault();});
 cv.addEventListener('mousedown',function(e){drag={x:e.clientX,y:e.clientY,b:(e.button===0&&!e.shiftKey)?0:1,moved:false};cv.style.cursor='grabbing';});
 window.addEventListener('mousemove',function(e){if(!drag)return;var dx=e.clientX-drag.x,dy=e.clientY-drag.y;if(Math.abs(dx)+Math.abs(dy)>2)drag.moved=true;drag.x=e.clientX;drag.y=e.clientY;
  if(drag.b===0){cam.yaw-=dx*0.008;cam.pitch=Math.max(-1.5707,Math.min(1.5707,cam.pitch+dy*0.008));}
  else{var b=basis(),s=2*cam.dist*Math.tan(cam.fov/2)/cv.clientHeight;cam.t=add(cam.t,add(mul(b.r,-dx*s),mul(b.u,dy*s)));}dirty=true;});
 window.addEventListener('mouseup',function(e){if(!drag)return;var d=drag;drag=null;cv.style.cursor=meas.on?'crosshair':'grab';
  if(!d.moved&&e.button===0){var r=cv.getBoundingClientRect(),h=pick(e.clientX-r.left,e.clientY-r.top);
   if(meas.on){if(h){if(meas.pts.length>=2)meas.pts=[];meas.pts.push(h);showMeas();}}
   else{select(h?h.i:-1);}dirty=true;}});
 cv.addEventListener('dblclick',function(e){var r=cv.getBoundingClientRect(),h=pick(e.clientX-r.left,e.clientY-r.top);if(h){cam.t=add(h.p,offOf(parts[h.i]));dirty=true;}});
 cv.addEventListener('wheel',function(e){e.preventDefault();cam.dist*=Math.exp(e.deltaY*0.0012);cam.dist=Math.max(diag*0.01,Math.min(diag*50,cam.dist));dirty=true;},{passive:false});
 // 터치: 한 손가락 돌리기, 두 손가락 확대
 var tp=null;cv.addEventListener('touchstart',function(e){tp=Array.prototype.map.call(e.touches,function(t){return [t.clientX,t.clientY];});},{passive:true});
 cv.addEventListener('touchmove',function(e){e.preventDefault();var n=Array.prototype.map.call(e.touches,function(t){return [t.clientX,t.clientY];});
  if(tp&&n.length===1&&tp.length===1){cam.yaw-=(n[0][0]-tp[0][0])*0.008;cam.pitch=Math.max(-1.57,Math.min(1.57,cam.pitch+(n[0][1]-tp[0][1])*0.008));}
  else if(tp&&n.length===2&&tp.length===2){var d0=Math.hypot(tp[0][0]-tp[1][0],tp[0][1]-tp[1][1]),d1=Math.hypot(n[0][0]-n[1][0],n[0][1]-n[1][1]);if(d0>0&&d1>0)cam.dist*=d0/d1;}
  tp=n;dirty=true;},{passive:false});
 $('allOn').onclick=function(){parts.forEach(function(o){o.vis=true;o.cb.checked=true;});dirty=true;};
 $('allOff').onclick=function(){parts.forEach(function(o){o.vis=false;o.cb.checked=false;});dirty=true;};
 Array.prototype.forEach.call(document.querySelectorAll('[data-v]'),function(b){b.onclick=function(){var v=b.getAttribute('data-v');if(v==='fit')fit();else{view(v);fit();}};});
 $('ortho').onchange=function(){cam.ortho=this.checked;dirty=true;};
 $('edges').onchange=function(){showEdges=this.checked;dirty=true;};
 function secUpd(){sec.on=$('secOn').checked;sec.ax='XYZ'.indexOf($('secAx').value);var lo=box[sec.ax],hi=box[sec.ax+3],m=(hi-lo)*0.02+0.01;
  sec.pos=lo-m+($('secPos').value/1000)*(hi-lo+2*m);$('secVal').textContent='XYZ'[sec.ax]+' = '+f2(sec.pos)+' mm';dirty=true;}
 $('secOn').onchange=secUpd;$('secAx').onchange=secUpd;$('secPos').oninput=secUpd;$('secFlip').onclick=function(){sec.flip=!sec.flip;secUpd();};secUpd();
 $('expl').oninput=function(){explT=this.value/100;$('explVal').textContent=this.value+'%';dirty=true;};
 $('measBtn').onclick=function(){meas.on=!meas.on;this.classList.toggle('on',meas.on);cv.style.cursor=meas.on?'crosshair':'grab';if(meas.on){meas.pts=[];}showMeas();dirty=true;};
 $('measClr').onclick=function(){meas.pts=[];showMeas();dirty=true;};
 window.addEventListener('keydown',function(e){if(e.key==='Escape'){meas.on=false;$('measBtn').classList.remove('on');cv.style.cursor='grab';}if(e.key==='f'||e.key==='F')fit();});
}
function showMeas(){var m=$('meas'),q=meas.pts;
 if(!q.length){m.textContent=meas.on?'첫 번째 점을 누르세요.':'버튼을 누르고 모델 위 두 점을 누르세요.';return;}
 var a=add(q[0].p,mul(parts[q[0].i].d.explode,explT));
 if(q.length===1){m.textContent='점 1 ('+parts[q[0].i].d.name+')\n'+f2(a[0])+', '+f2(a[1])+', '+f2(a[2])+'\n두 번째 점을 누르세요.';return;}
 var b=add(q[1].p,mul(parts[q[1].i].d.explode,explT)),d=sub(b,a);
 m.textContent='거리 '+f2(len(d))+' mm\nΔX '+f2(d[0])+'  ΔY '+f2(d[1])+'  ΔZ '+f2(d[2])+'\n('+parts[q[0].i].d.name+' → '+parts[q[1].i].d.name+')';}
try{init();}catch(e){fail(e&&e.message?e.message:e);}
window.__hutia={parts:parts,cam:cam,sec:sec,pick:pick,draw:draw};
})();
"""


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import juicer_parts as J
    doc = J.juicer_doc()
    if hasattr(J, "add_mates"):
        J.add_mates(doc)
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out", "web3d")
    r = export_web3d(doc, os.path.join(out, "juicer_web3d.html"), title="휴롬 원액기 — 3D 웹 보기")
    print(r)
    print("PNG:", screenshot(r["path"], os.path.join(out, "juicer_web3d.png")))
    print("PNG:", screenshot(r["path"], os.path.join(out, "juicer_web3d_section_explode.png"), hash="explode=60&section=Y:0.5:flip"))
