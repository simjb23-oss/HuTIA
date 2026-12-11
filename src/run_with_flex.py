# 기존 시험을 함께 고정 · 유연 · 단면 더를 켠 채로 돌린다: python run_with_flex.py <시험.py> [인자…]
import os, sys, runpy
HERE = os.path.dirname(os.path.abspath(__file__)); SRC = os.environ.get("HUTIA_SRC", r"C:\hutia_run\hu-cad\src")
sys.path[:0] = [HERE, SRC]
import hutia_asm_flex; hutia_asm_flex.install_engine()
import hutia_asm_ui as AU
_inst = AU.install
def install(app):
    panel = _inst(app)
    import hutia_asm_flex_ui, hutia_asm_section_ui
    hutia_asm_flex_ui.install(panel); hutia_asm_section_ui.install(panel)
    return panel
AU.install = install
t = sys.argv[1]; sys.argv = sys.argv[1:]
runpy.run_path(os.path.join(SRC, t) if not os.path.isabs(t) else t, run_name="__main__")
