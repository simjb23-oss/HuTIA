cd /c/hutia_run/hu-cad/src
PY=../engine/venv/Scripts/python.exe
export PYTHONUTF8=1
for t in selftest_freestyle selftest_thickness uitest_freestyle uitest_gsd_multisec uitest_gsd_e2e selftest_gsd selftest_gsd_tools selftest_gsd_sweep selftest_gsd_wire selftest_gsd_fillet uitest_gsd uitest_gsd_sweep uitest_gsd_wire uitest_gsd_tools uitest_gsd_tools2 uitest_asm_sub uitest_asm_ui uitest_pd_ui uitest_v06_surface; do
  [ -f $t.py ] || { echo "$t 없음"; continue; }
  s=$(date +%s)
  timeout 420 $PY $t.py > _log_$t.txt 2>&1; rc=$?
  te=$(grep -c "TypeError\|Traceback" _log_$t.txt)
  echo "$t rc=$rc $(grep -E '합계|^[0-9]+/[0-9]+|passed|통과 [0-9]+/' _log_$t.txt | tail -1) 실패줄=$(grep -c '^실패' _log_$t.txt) 오류줄=$te $(( $(date +%s)-s ))s"
done
echo 끝
