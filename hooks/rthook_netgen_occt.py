# 묶은 휴티아에서 netgen 이 OCCT 7.8 DLL(netgen-occt)을 찾게 한다(룰라 2026-12-11, 0.6).
# 원래 netgen.__init__.load_occ_libs 는 netgen-occt 설치 기록의 ../../bin/*.dll 을 찾는데, 묶으면 그 자리가 없어
# KeyError 'tkernel' 로 netgen 자체가 안 들여지고 → 해석(유한요소) 그물 만들기가 안 됐다(0.5).
# build.sh 가 그 DLL 들을 _internal/netgen_occt_bin 에 넣고, 여기서 그 자리를 가리키게 바꾼다.
import os, sys, fnmatch, pathlib
_d = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(sys.executable)), "netgen_occt_bin")
if os.path.isdir(_d):
    os.add_dll_directory(_d)
    import importlib.metadata as _md
    _orig_files = _md.files

    class _F(str):
        def match(self, pat):
            return fnmatch.fnmatch(os.path.basename(self), pat)

        def locate(self):
            return pathlib.Path(self)

    def _files(name):
        if name.lower().replace("_", "-") == "netgen-occt":
            return [_F(os.path.join(_d, f)) for f in os.listdir(_d) if f.lower().endswith(".dll")]
        return _orig_files(name)
    _md.files = _files
