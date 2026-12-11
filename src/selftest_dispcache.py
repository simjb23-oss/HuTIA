# 화면 캐시 · 빠른 놓기 자가시험(박철중 2026-12-11, 곽두팔 가전 대기열 ②)
import sys, os, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()      # 캐시를 빈 곳에
import numpy as np, cadquery as cq
import hutia_dispcache as DC, hutia_model as M

R = []


def ok(n, c, m=""):
    R.append(bool(c)); print(("OK   " if c else "FAIL ") + n, m, flush=True)


s = cq.Workplane().box(20, 30, 10).faces(">Z").hole(6).edges("|Z").fillet(2)
pd, faces = DC.poly_faces(s, 0.05, 0.2)
fid = np.array([pd.GetCellData().GetArray("face").GetValue(i) for i in range(pd.GetNumberOfPolys())])
ok("면 번호가 모든 면에(0 … 면 수−1)", set(fid.tolist()) == set(range(len(faces))), f"면 {len(faces)} · 삼각형 {pd.GetNumberOfPolys()}")
ok("법선이 있음", pd.GetPointData().GetNormals() is not None)
# 넓이: 삼각형 넓이 합 ≈ 모양 넓이
from vtkmodules.util.numpy_support import vtk_to_numpy
P = vtk_to_numpy(pd.GetPoints().GetData()).astype(float); T = vtk_to_numpy(pd.GetPolys().GetConnectivityArray()).reshape(-1, 3)
A = 0.5 * np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1).sum()
ok("삼각형 넓이 합 ≈ 모양 넓이(0.5%)", abs(A / s.val().Area() - 1) < 0.005, f"{A:.2f} / {s.val().Area():.2f}")
# 면 i 의 삼각형 넓이 ≈ 면 i 넓이
i = int(np.argmax([f.Area() for f in faces])); Ai = 0.5 * np.linalg.norm(np.cross(P[T[fid == i, 1]] - P[T[fid == i, 0]], P[T[fid == i, 2]] - P[T[fid == i, 0]]), axis=1).sum()
ok("면 번호가 바른 면을 가리킴(가장 큰 면 넓이)", abs(Ai / faces[i].Area() - 1) < 0.005)
st0 = dict(DC.STATS); DC._MEM.clear()
pd2, _ = DC.poly_faces(s, 0.05, 0.2)
ok("두 번째(메모리 비움)는 디스크 캐시에서 · 같은 삼각형", DC.STATS["hit_disk"] == st0["hit_disk"] + 1 and pd2.GetNumberOfPolys() == pd.GetNumberOfPolys())
s2 = s.translate((5, 0, 0)); DC.poly_faces(s2, 0.05, 0.2)
ok("자리가 바뀌면 새로 만든다(지문이 다름)", DC.STATS["miss"] == st0["miss"] + 1)
DC.poly_faces(s, 0.01, 0.2)
ok("품질값이 바뀌면 새로 만든다", DC.STATS["miss"] == st0["miss"] + 2)
ep, edges = DC.poly_edges(s)
ok("모서리: 선 셀 수 = 모서리 수 · 직선은 점 2 · 곡선은 25", ep.GetNumberOfLines() == len(edges)
   and sorted({ep.GetCell(k).GetNumberOfPoints() for k in range(ep.GetNumberOfLines())}) == [2, 25])
lz = DC.LazyShapes(lambda: [1, 2, 3])
ok("늦은 목록: 처음 쓸 때 채움 · len · 인덱스 · 반복", not lz._done and len(lz) == 3 and lz[1] == 2 and list(lz) == [1, 2, 3] and bool(lz))
for pl in ({"x": 5, "y": -3, "z": 7, "rz": 30}, {"x": 1, "y": 2, "z": 3, "rx": 15, "ry": -40, "rz": 70}):
    a, b = M.placed({"placement": pl}, s).val(), DC.placed_fast({"placement": pl}, s).val()
    ok(f"빠른 놓기 = 원래 놓기 {pl}", abs(a.Volume() - b.Volume()) < 1e-6 and (a.Center() - b.Center()).Length < 1e-9 and a.cut(b).Volume() < 1e-6)
n = sum(R); print(f"\n{n}/{len(R)} 통과")
sys.exit(0 if n == len(R) else 1)
