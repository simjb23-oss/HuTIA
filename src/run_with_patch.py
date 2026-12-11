"""덧씌운 채로 원래 시험 하나를 돌린다(시험마다 따로 프로세스 — 앞 시험이 틀 목록을 바꿔 놓는 것을 피한다).
쓰기: python -I -X utf8 run_with_patch.py <src> <시험 파일>"""
import os, runpy, sys
src, test = sys.argv[1], sys.argv[2]
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), src]
os.chdir(src)
import hutia_safe_load as S
S.install()
sys.argv = [test]
runpy.run_path(test, run_name="__main__")
