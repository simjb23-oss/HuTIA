#!/bin/sh
# 휴티아 exe 묶기(onedir) — 1~10분
cd "$(dirname "$0")"
engine/venv/Scripts/python.exe -m PyInstaller --noconfirm --clean --windowed --name HuTIA --icon src/hutia.ico \
  --paths src --hidden-import hucad --hidden-import hutia_engine --hidden-import hutia_model \
  --collect-all cadquery --collect-all OCP --collect-submodules vtkmodules --collect-data matplotlib \
  --distpath dist --workpath build_tmp/pyi src/hutia_app.py
