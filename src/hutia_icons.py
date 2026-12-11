# 휴티아 카티아 V5식 아이콘 — 24x24 SVG. 색은 V5 느낌(노랑 몸 · 파랑 스케치 · 초록 구속 · 주황 고름)
Y, YD, B, BD, G, R, O, GR = "#f2c230", "#a77d10", "#2f6fc0", "#1b4680", "#2e9b4f", "#d23a2a", "#ff8c00", "#6b7380"

def box(x=5, y=10, w=12, h=8, c=Y, d=YD):
    # 등각 블록
    return (f'<path d="M{x} {y} l4 -4 h{w} l-4 4 z" fill="#fff2b8" stroke="{d}" stroke-width=".8"/>'
            f'<path d="M{x+w} {y} l4 -4 v{h} l-4 4 z" fill="{d}" stroke="{d}" stroke-width=".8"/>'
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{c}" stroke="{d}" stroke-width=".8"/>')

def arrow(x1, y1, x2, y2, c=B):
    return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{c}" stroke-width="1.6"/>'
            f'<circle cx="{x2}" cy="{y2}" r="1.6" fill="{c}"/>')

ICONS = {
    # 파트 디자인
    "sketch":  '<rect x="3" y="12" width="16" height="9" fill="#dfe9f7" stroke="#7c95b8" stroke-width=".8" transform="skewX(-25) translate(6 0)"/>'
               '<path d="M6 18 Q11 9 18 14" stroke="' + B + '" stroke-width="1.6" fill="none"/>'
               '<path d="M15 3 l5 5 -9 9 -6 1 1 -6z" fill="#ffd27a" stroke="' + YD + '" stroke-width=".8"/>',
    "pad":     box() + arrow(11, 9, 11, 2),
    "pocket":  box() + '<rect x="8" y="12" width="6" height="4" fill="#7a5a08"/>' + arrow(11, 2, 11, 10, R),
    "shaft":   '<ellipse cx="12" cy="7" rx="6" ry="2.2" fill="#fff2b8" stroke="' + YD + '" stroke-width=".8"/>'
               '<path d="M6 7 v10 a6 2.2 0 0 0 12 0 v-10" fill="' + Y + '" stroke="' + YD + '" stroke-width=".8"/>'
               '<path d="M2 12 a10 4 0 0 0 20 0" stroke="' + B + '" stroke-width="1.4" fill="none" stroke-dasharray="2 1.5"/>',
    "groove":  '<path d="M6 7 v10 a6 2.2 0 0 0 12 0 v-10" fill="' + Y + '" stroke="' + YD + '" stroke-width=".8"/>'
               '<ellipse cx="12" cy="7" rx="6" ry="2.2" fill="#fff2b8" stroke="' + YD + '" stroke-width=".8"/>'
               '<rect x="5" y="11" width="14" height="2.5" fill="#7a5a08"/>',
    "hole":    box(4, 10, 14, 9) + '<ellipse cx="11" cy="12" rx="3" ry="1.4" fill="#3b2a00"/>' + arrow(11, 2, 11, 9, R),
    "rib":     '<path d="M3 20 C8 6 16 6 21 14" stroke="' + B + '" stroke-width="1.2" fill="none"/>'
               '<path d="M3 17 C8 3 16 3 21 11 l0 4 C16 7 8 7 3 21z" fill="' + Y + '" stroke="' + YD + '" stroke-width=".8"/>',
    "slot":    '<path d="M3 20 C8 6 16 6 21 14" stroke="' + B + '" stroke-width="1.2" fill="none"/>'
               '<path d="M3 17 C8 3 16 3 21 11 l0 4 C16 7 8 7 3 21z" fill="#7a5a08"/>',
    "fillet":  '<path d="M4 20 V10 h4 a8 8 0 0 0 8 -6 h4 v16z" fill="' + Y + '" stroke="' + YD + '" stroke-width=".8"/>'
               '<path d="M8 10 a8 8 0 0 0 8 -6" stroke="' + O + '" stroke-width="2" fill="none"/>',
    "chamfer": '<path d="M4 20 V10 h4 l8 -6 h4 v16z" fill="' + Y + '" stroke="' + YD + '" stroke-width=".8"/>'
               '<path d="M8 10 l8 -6" stroke="' + O + '" stroke-width="2"/>',
    "draft":   '<path d="M6 20 L9 5 h6 l3 15z" fill="' + Y + '" stroke="' + YD + '" stroke-width=".8"/>'
               '<line x1="12" y1="2" x2="12" y2="22" stroke="' + B + '" stroke-dasharray="2 1.5"/>',
    "shell":   '<path d="M3 9 l4 -4 h14 v12 l-4 4 H3z" fill="' + Y + '" stroke="' + YD + '" stroke-width=".8"/>'
               '<path d="M6 10 l3 -3 h9 v8 l-3 3 H6z" fill="#7a5a08"/>',
    "thick":   box() + '<rect x="5" y="15" width="12" height="3" fill="' + O + '"/>',
    "rpattern":''.join(box(2 + 9 * (i % 2), 7 + 9 * (i // 2), 5, 4) for i in range(4)),
    "cpattern":''.join(f'<circle cx="{12+7*__import__("math").cos(a*1.5708)}" cy="{12+7*__import__("math").sin(a*1.5708)}" r="2.8" fill="{Y}" stroke="{YD}" stroke-width=".8"/>' for a in range(4))
               + '<circle cx="12" cy="12" r="1.5" fill="' + B + '"/>',
    "mirror":  box(2, 10, 6, 8) + '<line x1="12" y1="2" x2="12" y2="22" stroke="' + B + '" stroke-dasharray="2 1.5"/>'
               '<rect x="14" y="10" width="6" height="8" fill="#fff2b8" stroke="' + YD + '" stroke-width=".8" stroke-dasharray="1.5 1"/>',
    "boolean": '<circle cx="9" cy="12" r="6" fill="' + Y + '" stroke="' + YD + '" stroke-width=".8"/>'
               '<circle cx="15" cy="12" r="6" fill="#d7a621" fill-opacity=".8" stroke="' + YD + '" stroke-width=".8"/>',
    "measure": '<rect x="2" y="9" width="20" height="7" fill="#fff" stroke="' + GR + '" stroke-width=".8"/>'
               + ''.join(f'<line x1="{4+3*i}" y1="9" x2="{4+3*i}" y2="{12 if i%2 else 14}" stroke="{GR}"/>' for i in range(7)),
    # 스케처
    "line":    '<line x1="4" y1="19" x2="20" y2="5" stroke="' + B + '" stroke-width="1.8"/><circle cx="4" cy="19" r="1.8" fill="' + BD + '"/><circle cx="20" cy="5" r="1.8" fill="' + BD + '"/>',
    "profile": '<path d="M3 19 V8 l6 -4 h8 l4 6 v9z" fill="none" stroke="' + B + '" stroke-width="1.8"/>',
    "rect":    '<rect x="4" y="6" width="16" height="12" fill="none" stroke="' + B + '" stroke-width="1.8"/>',
    "circle":  '<circle cx="12" cy="12" r="7.5" fill="none" stroke="' + B + '" stroke-width="1.8"/><path d="M11 12h2M12 11v2" stroke="' + BD + '"/>',
    "arc":     '<path d="M4 17 A9 9 0 0 1 20 17" fill="none" stroke="' + B + '" stroke-width="1.8"/>',
    "spline":  '<path d="M3 18 C7 2 12 22 21 6" fill="none" stroke="' + B + '" stroke-width="1.8"/>',
    "point":   '<path d="M8 12h8M12 8v8" stroke="' + BD + '" stroke-width="1.6"/>',
    "constraint": '<line x1="3" y1="20" x2="13" y2="4" stroke="' + B + '" stroke-width="1.4"/><line x1="11" y1="20" x2="21" y2="4" stroke="' + B + '" stroke-width="1.4"/>'
               '<rect x="8" y="9" width="8" height="6" rx="1" fill="#fff" stroke="' + G + '"/><path d="M10 11h4M10 13h4" stroke="' + G + '"/>',
    "dimension": '<path d="M3 16 h18" stroke="' + G + '" stroke-width="1.2"/><path d="M3 13v6M21 13v6" stroke="' + G + '"/>'
               '<path d="M3 16 l3 -2v4zM21 16l-3 -2v4z" fill="' + G + '"/><text x="12" y="11" font-size="8" text-anchor="middle" fill="' + G + '" font-family="Arial">25</text>',
    "trim":    '<line x1="3" y1="12" x2="21" y2="12" stroke="' + B + '" stroke-width="1.6"/><line x1="12" y1="3" x2="12" y2="21" stroke="' + B + '" stroke-width="1.6" stroke-dasharray="2 2"/>'
               '<path d="M15 4 l4 4 M19 4 l-4 4" stroke="' + R + '" stroke-width="1.6"/>',
    "offset":  '<path d="M4 18 C8 6 16 6 20 18" fill="none" stroke="' + B + '" stroke-width="1.6"/><path d="M4 12 C8 1 16 1 20 12" fill="none" stroke="' + B + '" stroke-width="1.2" stroke-dasharray="2 1.5"/>',
    "exit":    '<path d="M4 4 h10 v4 M14 16 v4 H4z" fill="#dfe9f7" stroke="' + BD + '" stroke-width="1.2"/>'
               '<path d="M4 4v16" stroke="' + BD + '" stroke-width="1.2"/>'
               '<path d="M9 12 h12 M17 8 l4 4 -4 4" stroke="' + G + '" stroke-width="2" fill="none"/>',
    # 조립
    "newcomp": '<rect x="3" y="4" width="18" height="16" rx="2" fill="#e8eef7" stroke="' + BD + '" stroke-width=".8"/>' + box(6, 11, 8, 6),
    "existing":'<path d="M3 7 h7 l2 2 h9 v11 H3z" fill="#ffe08a" stroke="' + YD + '" stroke-width=".8"/>' + box(8, 12, 7, 5),
    "manip":   box(3, 12, 9, 7) + '<path d="M14 6 h7 M18 3 l3 3 -3 3 M17 6 v9" stroke="' + R + '" stroke-width="1.6" fill="none"/>',
    "coinc":   '<line x1="2" y1="12" x2="22" y2="12" stroke="' + G + '" stroke-width="1.6" stroke-dasharray="4 1.5 1 1.5"/>'
               '<rect x="5" y="6" width="5" height="12" fill="' + Y + '" stroke="' + YD + '" stroke-width=".8"/><rect x="14" y="6" width="5" height="12" fill="#9cc3ea" stroke="' + BD + '" stroke-width=".8"/>',
    "contact": '<rect x="3" y="4" width="18" height="7" fill="' + Y + '" stroke="' + YD + '" stroke-width=".8"/><rect x="3" y="13" width="18" height="7" fill="#9cc3ea" stroke="' + BD + '" stroke-width=".8"/>'
               '<path d="M3 12 h18" stroke="' + G + '" stroke-width="2"/>',
    "offsetc": '<rect x="3" y="3" width="18" height="6" fill="' + Y + '" stroke="' + YD + '" stroke-width=".8"/><rect x="3" y="15" width="18" height="6" fill="#9cc3ea" stroke="' + BD + '" stroke-width=".8"/>'
               '<path d="M12 9 v6" stroke="' + G + '" stroke-width="1.4"/><path d="M12 9l-2 2h4zM12 15l-2 -2h4z" fill="' + G + '"/>',
    "angle":   '<path d="M3 20 h18 M3 20 L17 6" stroke="' + BD + '" stroke-width="1.6"/><path d="M11 20 A8 8 0 0 0 9 14" fill="none" stroke="' + G + '" stroke-width="1.6"/>',
    "fix":     box(5, 9, 12, 8) + '<path d="M8 22 l3 -5 3 5z" fill="' + G + '"/><path d="M3 22 h18" stroke="' + G + '" stroke-width="1.4"/>',
    "update":  '<path d="M18 8 A7 7 0 1 0 19 14" fill="none" stroke="' + G + '" stroke-width="2"/><path d="M14 8 h5 v-5" fill="none" stroke="' + G + '" stroke-width="2"/>',
    "explode": box(8, 10, 8, 6) + '<path d="M3 3 l4 4 M21 3 l-4 4 M3 21 l4 -4 M21 21 l-4 -4" stroke="' + R + '" stroke-width="1.6"/>',
    "clash":   box(3, 10, 10, 8) + '<rect x="10" y="6" width="10" height="9" fill="#9cc3ea" fill-opacity=".85" stroke="' + BD + '" stroke-width=".8"/>'
               '<rect x="10" y="10" width="3" height="5" fill="' + R + '"/>',
    # 도면 · 기구학
    "view2d":  '<rect x="3" y="3" width="18" height="18" fill="#fff" stroke="' + GR + '"/><rect x="6" y="7" width="6" height="5" fill="none" stroke="' + B + '"/><rect x="6" y="14" width="6" height="4" fill="none" stroke="' + B + '"/><rect x="14" y="7" width="4" height="5" fill="none" stroke="' + B + '"/>',
    "section": '<rect x="3" y="5" width="18" height="14" fill="#fff" stroke="' + GR + '"/>' + ''.join(f'<line x1="{5+3*i}" y1="17" x2="{9+3*i}" y2="7" stroke="{B}" stroke-width=".8"/>' for i in range(4)),
    "dim2d":   '<path d="M3 16 h18" stroke="' + B + '" stroke-width="1.2"/><path d="M3 12v8M21 12v8" stroke="' + B + '"/><path d="M3 16 l3 -2v4zM21 16l-3 -2v4z" fill="' + B + '"/><text x="12" y="11" font-size="8" text-anchor="middle" fill="' + B + '" font-family="Arial">50</text>',
    "joint":   '<circle cx="8" cy="12" r="5" fill="' + Y + '" stroke="' + YD + '" stroke-width=".8"/><rect x="11" y="10" width="11" height="4" fill="#9cc3ea" stroke="' + BD + '" stroke-width=".8"/><circle cx="8" cy="12" r="1.6" fill="' + R + '"/>',
    "simulate":'<path d="M5 4 v16 l14 -8z" fill="' + G + '"/>',
    # 아래 보기 단추줄
    "fit":     '<rect x="3" y="3" width="18" height="18" fill="none" stroke="' + GR + '" stroke-dasharray="2 1.5"/>' + box(7, 11, 8, 6),
    "pan":     '<path d="M12 2 v20 M2 12 h20" stroke="' + BD + '" stroke-width="1.6"/><path d="M12 2l-3 3h6zM12 22l-3 -3h6zM2 12l3 -3v6zM22 12l-3 -3v6z" fill="' + BD + '"/>',
    "rotate":  '<ellipse cx="12" cy="12" rx="9" ry="4" fill="none" stroke="' + BD + '" stroke-width="1.6"/><path d="M19 8 l3 2 -3 2" fill="none" stroke="' + BD + '" stroke-width="1.6"/>' + box(8, 11, 6, 4),
    "zoomin":  '<circle cx="10" cy="10" r="6" fill="#fff" stroke="' + BD + '" stroke-width="1.6"/><path d="M14.5 14.5 l6 6" stroke="' + BD + '" stroke-width="2.4"/><path d="M7 10h6M10 7v6" stroke="' + G + '" stroke-width="1.6"/>',
    "zoomout": '<circle cx="10" cy="10" r="6" fill="#fff" stroke="' + BD + '" stroke-width="1.6"/><path d="M14.5 14.5 l6 6" stroke="' + BD + '" stroke-width="2.4"/><path d="M7 10h6" stroke="' + R + '" stroke-width="1.6"/>',
    "normal":  '<rect x="4" y="9" width="12" height="10" fill="#dfe9f7" stroke="' + BD + '" stroke-width=".8" transform="skewY(-10)"/><path d="M10 13 V2" stroke="' + R + '" stroke-width="1.6"/><path d="M10 2l-2 3h4z" fill="' + R + '"/>',
    "multiview":'<rect x="2" y="2" width="9" height="9" fill="#dfe9f7" stroke="' + BD + '"/><rect x="13" y="2" width="9" height="9" fill="#dfe9f7" stroke="' + BD + '"/><rect x="2" y="13" width="9" height="9" fill="#dfe9f7" stroke="' + BD + '"/><rect x="13" y="13" width="9" height="9" fill="#dfe9f7" stroke="' + BD + '"/>',
    "iso":     box(5, 10, 10, 9) + '<text x="20" y="22" font-size="7" fill="' + BD + '" font-family="Arial">▾</text>',
    "shading": box(5, 10, 10, 9) + '<path d="M5 10 h10 v9 H5z M15 10 l4 -4 v9 l-4 4 M5 10 l4 -4 h10" fill="none" stroke="#000" stroke-width="1"/>',
    "hide":    '<path d="M2 12 Q12 3 22 12 Q12 21 2 12z" fill="#fff" stroke="' + BD + '" stroke-width="1.2"/><circle cx="12" cy="12" r="3" fill="' + BD + '"/><path d="M4 20 L20 4" stroke="' + R + '" stroke-width="1.8"/>',
    "swap":    '<rect x="3" y="3" width="10" height="10" fill="#dfe9f7" stroke="' + BD + '"/><rect x="11" y="11" width="10" height="10" fill="#c6c6c6" stroke="' + GR + '"/><path d="M15 5 a5 5 0 0 1 4 4" fill="none" stroke="' + G + '" stroke-width="1.6"/>',
    "save":    '<rect x="3" y="3" width="18" height="18" rx="1" fill="#3a5f9a"/><rect x="6" y="3" width="12" height="7" fill="#fff"/><rect x="7" y="14" width="10" height="7" fill="#c9d6ea"/>',
    "open":    '<path d="M2 7 h7 l2 2 h10 v11 H2z" fill="#ffd56b" stroke="' + YD + '" stroke-width=".8"/>',
    "new":     '<path d="M5 2 h10 l4 4 v16 H5z" fill="#fff" stroke="' + GR + '"/><path d="M15 2 v4 h4" fill="none" stroke="' + GR + '"/>',
    "undo":    '<path d="M8 6 L3 11 l5 5" fill="none" stroke="' + BD + '" stroke-width="1.8"/><path d="M3 11 h11 a6 6 0 0 1 0 12" fill="none" stroke="' + BD + '" stroke-width="1.8"/>',
    "redo":    '<path d="M16 6 L21 11 l-5 5" fill="none" stroke="' + BD + '" stroke-width="1.8"/><path d="M21 11 h-11 a6 6 0 0 0 0 12" fill="none" stroke="' + BD + '" stroke-width="1.8"/>',
    "update2": '<path d="M18 8 A7 7 0 1 0 19 14" fill="none" stroke="' + G + '" stroke-width="2"/><path d="M14 8 h5 v-5" fill="none" stroke="' + G + '" stroke-width="2"/>',
}


# 추가 9종(2026-12-11, 두팔 보강 6 · 철민 3) — 같은 모양 규칙
ICONS.update({
    # 분할: 블록을 주황 평면이 가르고, 잘린 쪽은 점선
    "split":   box(3, 11, 12, 8) + '<path d="M2 9 l6 -6 h14 l-6 6z" fill="' + O + '" fill-opacity=".55" stroke="' + O + '" stroke-width=".8"/>'
               '<rect x="3" y="11" width="6" height="8" fill="#fff2b8" stroke="' + YD + '" stroke-width=".8" stroke-dasharray="1.5 1"/>',
    # 사용자 패턴: 흩어진 점 위에 같은 블록
    "upattern": box(2, 6, 5, 4) + box(12, 3, 5, 4) + box(8, 15, 5, 4)
               + '<circle cx="20" cy="18" r="1.6" fill="' + B + '"/><circle cx="4" cy="20" r="1.6" fill="' + B + '"/>'
               '<path d="M4 20 L10 17 M20 18 L15 8" stroke="' + B + '" stroke-dasharray="1.5 1"/>',
    # 바디 옮기기: 블록 + 이동 화살표
    "movebody": box(2, 12, 9, 7) + '<path d="M12 9 h9 M18 6 l3 3 -3 3" fill="none" stroke="' + G + '" stroke-width="1.8"/>'
               '<rect x="13" y="13" width="7" height="6" fill="none" stroke="' + YD + '" stroke-dasharray="1.5 1"/>',
    # 덩어리 지우기: 큰 블록 옆 작은 덩어리에 빨간 X
    "removelump": box(2, 10, 10, 9) + '<circle cx="18" cy="16" r="3" fill="' + Y + '" stroke="' + YD + '" stroke-width=".8"/>'
               '<path d="M14 4 l7 7 M21 4 l-7 7" stroke="' + R + '" stroke-width="2"/>',
    # 기준점: 3D 점(파랑 십자 + 노랑 원)
    "refpoint": '<path d="M3 21 L21 21 M3 21 L3 3" stroke="' + GR + '" stroke-width=".8"/>'
               '<path d="M12 6 v12 M6 12 h12" stroke="' + BD + '" stroke-width="1.6"/><circle cx="12" cy="12" r="2.6" fill="' + Y + '" stroke="' + YD + '"/>',
    # 기준 축: 점선 축 + 양 끝점
    "refaxis": '<line x1="4" y1="20" x2="20" y2="4" stroke="' + BD + '" stroke-width="1.6" stroke-dasharray="4 1.5 1 1.5"/>'
               '<circle cx="4" cy="20" r="2" fill="' + Y + '" stroke="' + YD + '"/><circle cx="20" cy="4" r="2" fill="' + Y + '" stroke="' + YD + '"/>',
    # 구배 분석: 녹·황·적 면 + 당김 방향
    "draftanalysis": '<path d="M4 20 L7 6 h4 l-1 14z" fill="#3fb34f" stroke="' + GR + '" stroke-width=".6"/>'
               '<path d="M10 20 l1 -14 h4 l1 14z" fill="#f2c230" stroke="' + GR + '" stroke-width=".6"/>'
               '<path d="M16 20 l-1 -14 h4 l3 14z" fill="#e2412b" stroke="' + GR + '" stroke-width=".6"/>'
               '<path d="M12 5 V1 M10 3 l2 -2 2 2" fill="none" stroke="' + BD + '" stroke-width="1.4"/>',
    # 파워카피: 블록 두 개 + 번개(묶음 복사)
    "powercopy": box(2, 12, 8, 6) + '<rect x="10" y="4" width="8" height="6" fill="#fff2b8" stroke="' + YD + '" stroke-width=".8" stroke-dasharray="1.5 1"/>'
               '<path d="M18 11 l-3 5 h3 l-2 6 5 -8 h-3 l2 -3z" fill="' + O + '" stroke="#b35a00" stroke-width=".6"/>',
    # 틀 넣기(템플릿 불러오기): 문서 틀 + 노랑 블록 + 아래 화살표
    "template": '<path d="M3 2 h10 l3 3 v8 H3z" fill="#fff" stroke="' + GR + '"/><path d="M5 6h6M5 9h8" stroke="' + GR + '"/>'
               + box(8, 15, 9, 5) + '<path d="M19 4 v8 M16.5 9.5 l2.5 2.5 2.5 -2.5" fill="none" stroke="' + G + '" stroke-width="1.6"/>',
})

def svg(name, size=24):
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 24 24">{ICONS[name]}</svg>'

# 작업대 아이콘(오른쪽 위, 40px)
WB = {
    "part":   ("파트 디자인", box(3, 9, 13, 10) + '<path d="M18 3 l3 3 -7 7 -4 1 1 -4z" fill="#ffd27a" stroke="' + YD + '" stroke-width=".8"/>'),
    "sketch": ("스케처", ICONS["sketch"]),
    "asm":    ("조립 디자인", ICONS["coinc"]),
    "draw":   ("도면", ICONS["view2d"]),
    "kin":    ("기구학", ICONS["joint"]),
    "surf":   ("곡면", '<path d="M2 18 C6 6 12 20 22 6 v6 C12 26 6 12 2 22z" fill="#9fd8b0" stroke="' + G + '" stroke-width=".8"/>'),
    "fem":    ("구조 해석", '<rect x="3" y="6" width="18" height="12" fill="url(#)" stroke="' + GR + '"/><rect x="3" y="6" width="6" height="12" fill="#2f6fc0"/><rect x="9" y="6" width="6" height="12" fill="#3fb34f"/><rect x="15" y="6" width="6" height="12" fill="#e2412b"/>'),
}


# ───── 작업대 전체 단추 아이콘(2026-12-11) — hutia_app.py 의 wbs 단추 키를 모두 덮는다 ─────
def _doc(c="#fff", s=GR):
    return f'<path d="M5 2 h10 l4 4 v16 H5z" fill="{c}" stroke="{s}"/><path d="M15 2 v4 h4" fill="none" stroke="{s}"/>'

def _tag(t, c, x=12, y=19, fs=7):
    return f'<rect x="{x-8}" y="{y-7}" width="16" height="9" rx="1" fill="{c}"/><text x="{x}" y="{y}" font-size="{fs}" font-family="Arial" font-weight="700" fill="#fff" text-anchor="middle">{t}</text>'

def _plane(c="#dfe9f7", s="#7c95b8"):
    return f'<path d="M2 17 l6 -8 h14 l-6 8z" fill="{c}" stroke="{s}" stroke-width=".8"/>'

def _cyl(x=12, top=7, h=10, rx=6, c=Y, d=YD):
    return (f'<path d="M{x-rx} {top} v{h} a{rx} 2.2 0 0 0 {2*rx} 0 v-{h}" fill="{c}" stroke="{d}" stroke-width=".8"/>'
            f'<ellipse cx="{x}" cy="{top}" rx="{rx}" ry="2.2" fill="#fff2b8" stroke="{d}" stroke-width=".8"/>')

ICONS.update({
    # 스케치 · 파트
    "sketch_face": box(3, 11, 13, 8) + '<path d="M8 3 l5 5 -6 6 -4 1 1 -4z" fill="#ffd27a" stroke="' + YD + '" stroke-width=".8"/><rect x="3" y="11" width="13" height="8" fill="none" stroke="' + O + '" stroke-width="1.6"/>',
    "datum":   _plane() + '<path d="M8 9 l6 -6" stroke="' + R + '" stroke-width="1.4"/>',
    "params":  '<rect x="2" y="4" width="20" height="16" rx="2" fill="#fff" stroke="' + GR + '"/><text x="12" y="16.5" font-size="10" font-style="italic" font-family="Times New Roman" font-weight="700" fill="' + BD + '" text-anchor="middle">f(x)</text>',
    "sweep":   '<path d="M3 20 C6 8 14 16 20 4" stroke="' + B + '" stroke-width="1.2" fill="none" stroke-dasharray="2 1.5"/>'
               '<path d="M3 20 C6 8 14 16 20 4" stroke="' + Y + '" stroke-width="5" fill="none" opacity=".85"/><circle cx="3" cy="20" r="2.6" fill="#fff2b8" stroke="' + YD + '"/>',
    "loft":    '<rect x="3" y="16" width="10" height="5" fill="none" stroke="' + B + '" stroke-width="1.4"/><circle cx="16" cy="6" r="4" fill="none" stroke="' + B + '" stroke-width="1.4"/>'
               '<path d="M3 16 L12 4 M13 16 L20 7 M13 21 L20 9" stroke="' + YD + '" stroke-width=".9"/><path d="M3 16 L12 4 L20 7 L13 16z" fill="' + Y + '" opacity=".6"/>',
    "screw":   _cyl(12, 4, 15, 3) + ''.join(f'<path d="M5 {7+i*3.5} L19 {5+i*3.5}" stroke="{YD}" stroke-width="1.6"/>' for i in range(4)),
    "vshell":  '<path d="M3 9 l4 -4 h14 v12 l-4 4 H3z" fill="' + Y + '" stroke="' + YD + '" stroke-width=".8"/><path d="M5 10 l3 -3 h11 v8 l-4 4 H9z" fill="#7a5a08"/>'
               '<path d="M3 21 h2 M3 9 h2" stroke="' + O + '" stroke-width="1.6"/>',
    "mrib":    box(3, 15, 16, 5) + '<path d="M9 15 l1.5 -11 h1.5 l1.5 11z" fill="' + Y + '" stroke="' + YD + '" stroke-width=".8"/><path d="M16 4 l-2 11" stroke="' + B + '" stroke-dasharray="1.5 1"/>',
    "mboss":   box(3, 15, 16, 5) + _cyl(11, 6, 9, 4) + '<ellipse cx="11" cy="6" rx="1.6" ry=".8" fill="#3b2a00"/>',
    "snap":    box(3, 14, 8, 6) + '<path d="M11 14 V5 h3 l3 4 h-3 v5" fill="' + Y + '" stroke="' + YD + '" stroke-width=".8"/><path d="M19 12 l2 2 -2 2" fill="none" stroke="' + G + '" stroke-width="1.4"/>',
    # 조립
    "ext_add":   _doc() + '<path d="M9 13 h6 M12 10 v6" stroke="' + G + '" stroke-width="1.8"/>',
    "ext_load":  _doc("#fff2b8", YD) + '<path d="M12 8 v8 M9 13 l3 3 3 -3" fill="none" stroke="' + G + '" stroke-width="1.8"/>',
    "ext_unload": _doc("#eee", GR) + '<path d="M12 16 v-8 M9 11 l3 -3 3 3" fill="none" stroke="' + R + '" stroke-width="1.8"/>',
    "inst_add":  box(2, 12, 7, 6) + box(11, 7, 7, 6) + '<path d="M13 20 h6 M16 17 v6" stroke="' + G + '" stroke-width="1.6"/>',
    "seat":      _cyl(12, 4, 6, 4) + '<rect x="3" y="15" width="18" height="6" fill="#c9d6ea" stroke="' + BD + '" stroke-width=".8"/><path d="M8 15 v-2 h8 v2" fill="#7a5a08"/><path d="M20 4 v8 M18 10 l2 2 2 -2" fill="none" stroke="' + G + '" stroke-width="1.4"/>',
    # 판금
    "sm_new":    '<path d="M2 16 l6 -6 h14 l-6 6z" fill="#cfd8e3" stroke="' + GR + '" stroke-width=".8"/><path d="M2 16 v2 h14 l6 -6 v-2" fill="#8d99a6" stroke="' + GR + '" stroke-width=".8"/>',
    "sm_flange": '<path d="M2 18 l5 -5 h10 l-5 5z" fill="#cfd8e3" stroke="' + GR + '" stroke-width=".8"/><path d="M12 18 l5 -5 V4 l-5 5z" fill="#8d99a6" stroke="' + GR + '" stroke-width=".8"/><path d="M12 18 a3 3 0 0 0 0 0" stroke="' + O + '"/><circle cx="12" cy="17" r="1.6" fill="' + O + '"/>',
    "sm_flat":   '<rect x="2" y="9" width="20" height="7" fill="#cfd8e3" stroke="' + GR + '" stroke-width=".8"/><path d="M9 9 v7 M15 9 v7" stroke="' + B + '" stroke-dasharray="1.5 1"/>',
    "sm_check":  '<path d="M2 16 l6 -6 h14 l-6 6z" fill="#cfd8e3" stroke="' + GR + '" stroke-width=".8"/><circle cx="17" cy="8" r="5" fill="' + G + '"/><path d="M14.5 8 l2 2 3.5 -4" fill="none" stroke="#fff" stroke-width="1.6"/>',
    # 도면
    "drafting":  '<rect x="2" y="3" width="20" height="18" fill="#fff" stroke="' + GR + '"/><rect x="14" y="16" width="8" height="5" fill="none" stroke="' + GR + '"/>'
                 '<rect x="5" y="7" width="7" height="6" fill="none" stroke="' + BD + '" stroke-width="1.2"/><path d="M5 15 h7" stroke="' + G + '"/><path d="M5 14 v2 M12 14 v2" stroke="' + G + '"/>',
    "draw_pdf":  _doc() + _tag("PDF", "#c62828"),
    "draw_dxf":  _doc() + _tag("DXF", BD),
    "draw_asm":  '<rect x="2" y="3" width="20" height="18" fill="#fff" stroke="' + GR + '"/>' + box(6, 11, 7, 5) + box(11, 7, 5, 4) + '<path d="M17 15 l3 -3" stroke="' + B + '" stroke-dasharray="1.5 1"/>',
    "bom":       '<rect x="3" y="3" width="18" height="18" fill="#fff" stroke="' + GR + '"/>' + ''.join(f'<path d="M3 {7+i*4} h18" stroke="{GR}" stroke-width=".7"/>' for i in range(4)) + '<path d="M8 3 v18" stroke="' + GR + '" stroke-width=".7"/><rect x="3" y="3" width="18" height="4" fill="' + B + '" opacity=".35"/>',
    "asm_step":  box(3, 6, 9, 6) + box(9, 3, 6, 4) + _tag("STEP", G, 12, 21, 6),
    # 렌더
    "render_png": '<rect x="2" y="4" width="20" height="16" rx="2" fill="#2b3540"/><circle cx="12" cy="12" r="5.5" fill="url(#g)" stroke="#fff" stroke-width=".6"/>'
                  '<defs><radialGradient id="g" cx=".35" cy=".35"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="' + Y + '"/></radialGradient></defs><path d="M19 5 l1 2 2 .3 -1.5 1.4 .4 2 -1.9 -1 -1.9 1 .4 -2 -1.5 -1.4 2 -.3z" fill="#ffd56b"/>',
    # 곡면
    "skin":      '<path d="M2 18 C6 6 12 20 22 6 v6 C12 26 6 12 2 22z" fill="#9fd8b0" stroke="' + G + '" stroke-width=".8"/><path d="M2 18 C6 6 12 20 22 6" stroke="' + B + '" stroke-width="1.2" fill="none"/>',
    "g2fillet":  '<path d="M4 20 V10 h4 a8 8 0 0 0 8 -6 h4 v16z" fill="#9fd8b0" stroke="' + G + '" stroke-width=".8"/><path d="M8 10 a8 8 0 0 0 8 -6" stroke="' + O + '" stroke-width="2" fill="none"/><text x="8" y="19" font-size="7" font-family="Arial" font-weight="700" fill="' + BD + '">G2</text>',
    "curv":      '<path d="M2 20 C6 4 18 4 22 20z" fill="url(#cv)"/><defs><linearGradient id="cv"><stop offset="0" stop-color="#2f6fc0"/><stop offset=".5" stop-color="#3fb34f"/><stop offset="1" stop-color="#e2412b"/></linearGradient></defs>',
    "zebra":     '<clipPath id="zb"><path d="M2 20 C6 4 18 4 22 20z"/></clipPath><g clip-path="url(#zb)">' + ''.join(f'<rect x="{i*4}" y="0" width="2" height="24" fill="#222" transform="rotate(20 12 12)"/>' for i in range(-2, 8)) + '</g><path d="M2 20 C6 4 18 4 22 20z" fill="none" stroke="' + GR + '"/>',
    "cont":      '<path d="M2 16 C6 6 10 6 12 12" stroke="' + B + '" stroke-width="2" fill="none"/><path d="M12 12 C14 18 18 18 22 8" stroke="' + G + '" stroke-width="2" fill="none"/><circle cx="12" cy="12" r="2.6" fill="#fff" stroke="' + O + '" stroke-width="1.6"/>',
    "clearcolor": box(5, 10, 12, 8, "#e4e7eb", GR) + '<path d="M14 2 l6 6 -5 5 -6 -6z" fill="#f4b6c2" stroke="#a3566a" stroke-width=".8"/>',
    "cover_demo": '<path d="M3 18 C3 8 21 8 21 18z" fill="#9fd8b0" stroke="' + G + '" stroke-width=".8"/><rect x="3" y="18" width="18" height="3" fill="#cfd8e3" stroke="' + GR + '" stroke-width=".6"/><text x="12" y="16" font-size="6" font-family="Arial" fill="' + BD + '" text-anchor="middle">예제</text>',
    # 구조 해석
    "fem_fix":   box(9, 6, 11, 9) + '<path d="M4 4 v18" stroke="#333" stroke-width="1.6"/>' + ''.join(f'<path d="M4 {6+i*4} l-3 3" stroke="#333"/>' for i in range(4)) + '<path d="M4 10 h5" stroke="#333"/>',
    "fem_load":  box(3, 13, 14, 7) + ''.join(f'<path d="M{6+i*4} 2 v8 M{4.5+i*4} 8 l1.5 2 1.5 -2" fill="none" stroke="{R}" stroke-width="1.4"/>' for i in range(3)),
    "fem_run":   '<rect x="3" y="6" width="14" height="12" fill="#3fb34f"/><rect x="3" y="6" width="5" height="12" fill="#2f6fc0"/><rect x="12" y="6" width="5" height="12" fill="#e2412b"/><path d="M15 9 v12 l8 -6z" fill="#fff" stroke="' + BD + '" stroke-width="1"/>',
    # 배선
    "wire_from": box(3, 12, 10, 8) + '<circle cx="18" cy="8" r="4.5" fill="' + G + '"/><text x="18" y="10.5" font-size="7" font-family="Arial" font-weight="700" fill="#fff" text-anchor="middle">A</text>',
    "wire_to":   box(3, 12, 10, 8) + '<circle cx="18" cy="8" r="4.5" fill="' + R + '"/><text x="18" y="10.5" font-size="7" font-family="Arial" font-weight="700" fill="#fff" text-anchor="middle">B</text>',
    "wire_add":  '<path d="M3 18 C8 18 8 6 13 6 S18 14 21 14" stroke="#e07a00" stroke-width="2.4" fill="none"/><path d="M15 20 h6 M18 17 v6" stroke="' + G + '" stroke-width="1.6"/>',
    "wire_route": '<path d="M3 19 h6 v-10 h6 v-5 h6" stroke="#e07a00" stroke-width="2.4" fill="none"/><circle cx="3" cy="19" r="2" fill="' + G + '"/><circle cx="21" cy="4" r="2" fill="' + R + '"/>',
    # 가공
    "cam_make":  box(2, 15, 16, 5, "#cfd8e3", GR) + '<rect x="15" y="2" width="4" height="9" fill="#b0bec5" stroke="#455a64"/><path d="M17 11 l-1.5 3 h3z" fill="#455a64"/><path d="M3 13 h4 v-2 h4 v2 h5" stroke="' + G + '" stroke-width="1.2" fill="none" stroke-dasharray="2 1"/>',
    "cam_save":  _doc() + '<text x="12" y="17" font-size="8" font-family="Consolas,monospace" font-weight="700" fill="' + G + '" text-anchor="middle">G01</text>',
})

# 작업대 아이콘 더하기(판금 · 렌더 · 배선 · 가공)
WB.update({
    "sheet":  ("판금", ICONS["sm_flange"]),
    "render": ("렌더", ICONS["render_png"]),
    "wire":   ("배선", ICONS["wire_route"]),
    "cam":    ("가공", ICONS["cam_make"]),
})

# hutia_app.py wbs 단추 키 → 아이콘 이름. 지금 글자 아이콘(_icon(glyph)) 자리에 svg(ICON_MAP[key]) 를 쓰면 된다.
ICON_MAP = {
    # 스케치
    "sketch_new": "sketch", "sketch_face": "sketch_face", "datum": "datum", "params": "params", "rect": "rect", "circle": "circle",
    # 파트
    "pad_sk": "pad", "pocket": "pocket", "rev_sk": "shaft", "sweep": "sweep", "loft": "loft", "hole": "hole",
    "fillet": "fillet", "chamfer": "chamfer", "shell": "shell", "lpattern": "rpattern", "cpattern": "cpattern", "mirror": "mirror",
    "screw": "screw", "rib": "rib", "draft": "draft", "vshell": "vshell", "mrib": "mrib", "mboss": "mboss", "snap": "snap",
    # 두팔 보강 · 철민 추가
    "split": "split", "upattern": "upattern", "movebody": "movebody", "removelump": "removelump", "refpoint": "refpoint", "refaxis": "refaxis",
    "draftanalysis": "draftanalysis", "powercopy": "powercopy", "template": "template",
    # 조립
    "add_part": "newcomp", "import_step": "existing", "motion": "simulate", "ext_add": "ext_add", "ext_load": "ext_load", "ext_unload": "ext_unload",
    "inst_add": "inst_add", "coax": "coinc", "stack": "contact", "offset": "offsetc", "seat": "seat", "interf": "clash", "section": "section",
    # 판금
    "sm_new": "sm_new", "sm_flange": "sm_flange", "sm_flat": "sm_flat", "sm_check": "sm_check",
    # 도면
    "drafting": "drafting", "draw_pdf": "draw_pdf", "draw_dxf": "draw_dxf", "draw_asm": "draw_asm", "bom": "bom", "asm_step": "asm_step",
    # 렌더
    "render_png": "render_png",
    # 곡면
    "skin": "skin", "g2fillet": "g2fillet", "curv": "curv", "zebra": "zebra", "cont": "cont", "surf_clear": "clearcolor", "cover_demo": "cover_demo",
    # 해석
    "fem_fix": "fem_fix", "fem_load": "fem_load", "fem_run": "fem_run", "fem_clear": "clearcolor",
    # 배선
    "wire_from": "wire_from", "wire_to": "wire_to", "wire_add": "wire_add", "wire_route": "wire_route", "wire_clear": "clearcolor",
    # 가공
    "cam_make": "cam_make", "cam_save": "cam_save", "cam_clear": "clearcolor",
    # 보기(아래 단추줄)
    "front": "normal", "top": "normal", "side": "normal", "iso": "iso", "fit": "fit", "edges": "shading",
}


# ───── 기구학 조인트 아이콘(2026-12-11, hutia_kin2: revolute · prismatic · cylindrical · rigid · gear · rack · planar) ─────
def _pin():
    return '<path d="M12 2 v20" stroke="' + B + '" stroke-dasharray="3 1 1 1"/>'

ICONS.update({
    "j_rev":    '<rect x="3" y="12" width="8" height="9" fill="' + Y + '" stroke="' + YD + '" stroke-width=".8"/><rect x="13" y="5" width="8" height="9" fill="#d7a621" stroke="' + YD + '" stroke-width=".8"/>'
                '<circle cx="12" cy="12" r="3" fill="#fff" stroke="' + BD + '" stroke-width="1.4"/><path d="M5 6 a8 8 0 0 1 8 -3" fill="none" stroke="' + G + '" stroke-width="1.4"/><path d="M12 1 l1.5 2 -2 1" fill="none" stroke="' + G + '" stroke-width="1.4"/>',
    "j_pris":   '<rect x="2" y="13" width="20" height="6" fill="' + Y + '" stroke="' + YD + '" stroke-width=".8"/><rect x="7" y="7" width="8" height="6" fill="#d7a621" stroke="' + YD + '" stroke-width=".8"/>'
                '<path d="M3 4 h18 M6 2 l-3 2 3 2 M18 2 l3 2 -3 2" fill="none" stroke="' + G + '" stroke-width="1.4"/>',
    "j_cyl":    '<rect x="2" y="10" width="20" height="5" rx="2.5" fill="#cfd8e3" stroke="' + GR + '" stroke-width=".8"/><rect x="8" y="7" width="8" height="11" rx="2" fill="' + Y + '" stroke="' + YD + '" stroke-width=".8"/>'
                '<path d="M3 4 h18 M6 2 l-3 2 3 2 M18 2 l3 2 -3 2" fill="none" stroke="' + G + '" stroke-width="1.2"/><path d="M6 21 a7 3 0 0 0 12 0" fill="none" stroke="' + G + '" stroke-width="1.2"/>',
    "j_rigid":  box(2, 12, 8, 7) + box(11, 8, 8, 7) + '<path d="M9 9 l3 3 M12 9 l-3 3" stroke="' + R + '" stroke-width="1.6"/><path d="M6 14 h10" stroke="' + BD + '" stroke-width="2"/>',
    "j_gear":   ''.join(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{c}" stroke="{YD}" stroke-width="{w}" stroke-dasharray="{d}"/>' for cx, cy, r, c, w, d in
                        ((8, 13, 6, Y, 2.2, "1.6 1.2"), (17.5, 8, 4, "#d7a621", 2, "1.4 1.1")))
                + '<circle cx="8" cy="13" r="1.5" fill="' + BD + '"/><circle cx="17.5" cy="8" r="1.2" fill="' + BD + '"/>',
    "j_rack":   '<rect x="2" y="17" width="20" height="4" fill="#d7a621" stroke="' + YD + '" stroke-width=".8"/>' + ''.join(f'<rect x="{3+i*3.5}" y="15" width="1.8" height="2" fill="{YD}"/>' for i in range(6))
                + '<circle cx="12" cy="9" r="5.5" fill="' + Y + '" stroke="' + YD + '" stroke-width="2" stroke-dasharray="1.5 1.1"/><circle cx="12" cy="9" r="1.4" fill="' + BD + '"/>',
    "j_planar": _plane("#fff2b8", YD) + box(9, 8, 6, 4) + '<path d="M4 21 l3 -3 M19 21 l2 -3" stroke="' + G + '" stroke-width="1.2"/>',
    "kin_fix":  box(5, 7, 12, 9) + '<path d="M2 20 h20" stroke="#333" stroke-width="1.6"/>' + ''.join(f'<path d="M{4+i*4} 20 l-3 3" stroke="#333"/>' for i in range(5)) + '<path d="M11 16 v4" stroke="#333" stroke-width="1.6"/>',
    "kin_cmd":  '<circle cx="12" cy="12" r="9" fill="#fff" stroke="' + BD + '" stroke-width="1.2"/><path d="M12 12 L17 6" stroke="' + R + '" stroke-width="2"/><circle cx="12" cy="12" r="1.8" fill="' + BD + '"/>'
                + ''.join(f'<path d="M{12+8*__import__("math").cos(a)} {12+8*__import__("math").sin(a)} L{12+6.5*__import__("math").cos(a)} {12+6.5*__import__("math").sin(a)}" stroke="{BD}"/>' for a in [i * 0.785 for i in range(8)]),
    "envelope": box(3, 11, 9, 7) + '<path d="M3 11 l4 -4 h9 l5 5 v7 l-4 4 h-5" fill="none" stroke="' + B + '" stroke-width="1.2" stroke-dasharray="2 1.2"/><path d="M14 9 l5 5" stroke="' + G + '" stroke-width="1.4"/>',
})

WB["kin"] = ("기구학", ICONS["j_rev"])
ICON_MAP.update({
    "revolute": "j_rev", "prismatic": "j_pris", "cylindrical": "j_cyl", "rigid": "j_rigid", "gear": "j_gear", "rack": "j_rack", "planar": "j_planar",
    "kin_fix": "kin_fix", "kin_cmd": "kin_cmd", "kin_sim": "simulate", "kin_env": "envelope", "kin_clash": "clash",
})


# ───── 2차 추가(2026-12-11): 판금 7 · 도면 8 · 곡면 2 ─────
def _sheet(x=2, y=14, c="#cfd8e3"):
    return f'<path d="M{x} {y} l6 -6 h14 l-6 6z" fill="{c}" stroke="{GR}" stroke-width=".8"/><path d="M{x} {y} v2 h14 l6 -6 v-2" fill="#8d99a6" stroke="{GR}" stroke-width=".8"/>'

def _paper():
    return '<rect x="2" y="3" width="20" height="18" fill="#fff" stroke="' + GR + '"/>'

ICONS.update({
    # 판금
    "sm_cutout": _sheet() + '<path d="M9 11 l2 -2 h5 l-2 2z" fill="#3b4652"/><path d="M12 2 v6 M10 6 l2 2 2 -2" fill="none" stroke="' + R + '" stroke-width="1.4"/>',
    "sm_bead":   _sheet() + '<path d="M5 13 C7 9 15 9 19 9" stroke="#fff" stroke-width="2.6" fill="none"/><path d="M5 13 C7 9 15 9 19 9" stroke="' + B + '" stroke-width="1" fill="none"/>',
    "sm_louver": _sheet() + ''.join(f'<path d="M{7+i*4} 12 l3 -3 v-2.5 l-3 3z" fill="#fff" stroke="{BD}" stroke-width=".7"/>' for i in range(3)),
    "sm_emboss": _sheet() + '<path d="M9 12 l1.5 -3 h5 l1.5 3" fill="#e6ecf2" stroke="' + BD + '" stroke-width=".9"/><path d="M10.5 9 l1.5 -1.5 h3" fill="none" stroke="' + BD + '" stroke-width=".7"/>',
    "sm_jog":    '<path d="M2 18 h7 l3 -5 h10" fill="none" stroke="#8d99a6" stroke-width="3.2"/><path d="M2 18 h7 l3 -5 h10" fill="none" stroke="' + GR + '" stroke-width=".8"/><path d="M14 20 v-5" stroke="' + G + '" stroke-width="1.2"/><path d="M12.5 17 l1.5 -2 1.5 2" fill="none" stroke="' + G + '" stroke-width="1.2"/>',
    "sm_corner": '<path d="M3 20 V8 h5 v7 h7 v5z" fill="#cfd8e3" stroke="' + GR + '" stroke-width=".8"/><path d="M8 8 l7 7" stroke="' + O + '" stroke-width="1.8"/><path d="M15 5 a6 6 0 0 1 4 4" fill="none" stroke="' + G + '" stroke-width="1.4"/><path d="M19 9 l.5 -3 -3 .5" fill="none" stroke="' + G + '" stroke-width="1.2"/>',
    "sm_recog":  _sheet(2, 16) + '<circle cx="16" cy="7" r="4.5" fill="#fff" stroke="' + BD + '" stroke-width="1.4"/><path d="M19.2 10.2 l3 3" stroke="' + BD + '" stroke-width="2"/><path d="M14 7 h4" stroke="' + O + '" stroke-width="1.4"/>',
    # 도면
    "dxf_in":    _doc() + _tag("DXF", BD, 12, 14) + '<path d="M12 22 v-4 M10 20 l2 2 2 -2" fill="none" stroke="' + G + '" stroke-width="1.4"/>',
    "dwg_io":    _doc() + _tag("DWG", "#6a1b9a", 12, 14) + '<path d="M8 22 v-4 M6 20 l2 2 2 -2 M16 18 v4 M14 20 l2 -2 2 2" fill="none" stroke="' + G + '" stroke-width="1.2"/>',
    "d2_line":   _paper() + '<line x1="5" y1="17" x2="19" y2="7" stroke="#111" stroke-width="1.6"/><circle cx="5" cy="17" r="1.4" fill="' + O + '"/><circle cx="19" cy="7" r="1.4" fill="' + O + '"/>',
    "d2_circle": _paper() + '<circle cx="12" cy="12" r="6" fill="none" stroke="#111" stroke-width="1.6"/><path d="M11 12h2M12 11v2" stroke="' + O + '"/>',
    "d2_arc":    _paper() + '<path d="M5 17 A8 8 0 0 1 19 17" fill="none" stroke="#111" stroke-width="1.6"/><circle cx="12" cy="17" r="1.2" fill="' + O + '"/>',
    "d2_extline":_paper() + '<path d="M7 18 v-10 M17 18 v-10" stroke="' + G + '" stroke-width=".9"/><path d="M7 10 h10" stroke="' + G + '" stroke-width="1.1"/><path d="M7 10 l2 -1 v2z M17 10 l-2 -1 v2z" fill="' + G + '"/><rect x="5" y="15" width="14" height="4" fill="none" stroke="#111"/>',
    "d2_brkout": _paper() + '<rect x="5" y="6" width="14" height="12" fill="none" stroke="#111" stroke-width="1.2"/><path d="M11 6 C8 10 14 12 11 18 L19 18 V6z" fill="url(#hb)"/>'
                 '<defs><pattern id="hb" width="3" height="3" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="3" stroke="' + BD + '" stroke-width=".8"/></pattern></defs><path d="M11 6 C8 10 14 12 11 18" fill="none" stroke="#111"/>',
    "d2_broken": _paper() + '<rect x="4" y="9" width="6" height="6" fill="#dfe9f7" stroke="#111"/><rect x="14" y="9" width="6" height="6" fill="#dfe9f7" stroke="#111"/><path d="M10 9 l1 2 -1 2 1 2 M14 9 l-1 2 1 2 -1 2" fill="none" stroke="#111"/>',
    # 곡면
    "fs_ctrl":   '<path d="M3 18 C7 6 15 20 21 8" fill="none" stroke="' + G + '" stroke-width="1.8"/><path d="M3 18 L7 6 L15 20 L21 8" fill="none" stroke="' + GR + '" stroke-dasharray="1.5 1"/>'
                 + ''.join(f'<rect x="{x-1.8}" y="{y-1.8}" width="3.6" height="3.6" fill="{O if i==1 else "#fff"}" stroke="{BD}"/>' for i, (x, y) in enumerate(((3, 18), (7, 6), (15, 20), (21, 8)))),
    "thick_an":  '<path d="M2 8 C8 4 16 4 22 8 v8 C16 12 8 12 2 16z" fill="url(#ta)" stroke="' + GR + '" stroke-width=".7"/><defs><linearGradient id="ta"><stop offset="0" stop-color="#2f6fc0"/><stop offset=".5" stop-color="#3fb34f"/><stop offset="1" stop-color="#e2412b"/></linearGradient></defs><path d="M12 5 v8" stroke="#fff" stroke-width="1"/><path d="M11 6 l1 -1.5 1 1.5 M11 12 l1 1.5 1 -1.5" fill="none" stroke="#fff"/>',
})
ICON_MAP.update({k: k for k in ("sm_cutout", "sm_bead", "sm_louver", "sm_emboss", "sm_jog", "sm_corner", "sm_recog",
                                "dxf_in", "dwg_io", "d2_line", "d2_circle", "d2_arc", "d2_extline", "d2_brkout", "d2_broken", "fs_ctrl", "thick_an")})
