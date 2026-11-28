#!/bin/bash
# XRT-18 の E2E: 白紙で全課題 0 点 → 模範解を 1 課題ずつ入れて確認 → 最終の採点。usage: source poc/xr/env.sh; poc/xr/e2e_xrt18.sh [white] [solve]
cd "$(dirname "$0")/../.."
export LAB_CP_ATTEMPTS=${LAB_CP_ATTEMPTS:-1}
cp() { echo "---- checkpoint $1"; scripts/lab.sh checkpoint XRT-18 "$1" 2>&1 | grep -E 'score|SCORE|点|\[PASS\]|\[FAIL\]|NG|OK:' | cut -c1-170; }
for a in "${@:-white solve}"; do for x in $a; do case $x in
  white) echo "######## 白紙"; for n in 1 2 3 4 5; do cp m15t$n; done;;
  solve) for n in 1 2 3 4 5; do echo "######## $(date +%T) 模範解 s$n"; poc/xr/solve_xrt18.sh s$n | grep -E '% |Failed|!!%'; sleep 35; cp m15t$n; done;;
esac; done; done
