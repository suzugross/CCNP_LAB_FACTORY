#!/bin/bash
# XRT-18: learn.yml の模範解を逐語で流して課題ごとに確認し、最後に組み直す(コミット履歴に模範解を残さない)。
# usage: source poc/xr/env.sh; poc/xr/e2e_verbatim_xrt18.sh
cd "$(dirname "$0")/../.."
export LAB_CP_ATTEMPTS=1
PE1=$(awk '$1=="PE1:"{print $2}' topologies/_generated/XRT-18/mgmt_map.yml)
cp() { scripts/lab.sh checkpoint XRT-18 "$1" 2>&1 | grep -E '\[FAIL\]|合計' | cut -c1-120; }
echo "#### reset"; scripts/lab.sh reset XRT-18 2>&1 | tail -2 | cut -c1-120; sleep 30
for n in 1 2 3 4 5; do cp m15t$n | tail -1; done
for n in 1 2 3 4 5; do
  echo "#### $(date +%T) 模範解 m15t$n"
  .venv/bin/python poc/xr/verbatim.py XRT-18 "$PE1" m15t$n
  [ "$n" = 3 ] && { sleep 8; .venv/bin/python poc/xr/verbatim.py XRT-18 "$PE1" m15t3 > /dev/null; .venv/bin/python poc/xr/xrsh.py "$PE1" 'mpls traffic-eng reoptimize' > /dev/null; }
  sleep 40; cp m15t$n
done
command cp problems/XRT-18/grading.yml problems/XRT-18/grading.finalcheck.yml
echo "#### 最終"; cp finalcheck; rm -f problems/XRT-18/grading.finalcheck.yml
.venv/bin/python topologies/te_probe.py XRT-18 run --step 'show:PE1:show mpls traffic-eng tunnels 20 detail' --step 'show:PE1:show mpls traffic-eng tunnels 40 detail' --step 'show:PE1:show mpls traffic-eng tunnels 50 detail' --step 'show:P1:show running-config mpls traffic-eng' --step 'show:PE1:show mpls traffic-eng topology' > poc/xr/expXRT18-solved2.log 2>&1
echo "#### 組み直し"; scripts/lab.sh teardown XRT-18 2>&1 | tail -1 | cut -c1-100; scripts/lab.sh provision XRT-18 2>&1 | tail -1 | cut -c1-120
for n in 1 2 3 4 5; do cp m15t$n | tail -1; done
.venv/bin/python poc/xr/xrsh.py "$PE1" 'terminal length 0' 'show configuration commit list' | tail -4 | cut -c1-90
