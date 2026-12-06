#!/bin/bash
# XRT-21(M17 BGP のオリジン検証・BL-301)の E2E。usage: source poc/xr/env.sh; poc/xr/e2e_xrt21.sh [blank] [solve] [reset]
#   blank= 白紙で課題ごと(m17t1〜3)と最終(mfinal)の確認 → 0 点のはず
#   solve= learn.yml の模範解を逐語で 1 課題ずつ流し、確かめ方の例(verify)のコマンドの出力を取り、確認 → 100 点のはず。最後に最終の確認
#   reset= lab.sh reset → 課題ごとの確認 → 0 点のはず
# 記録= poc/xr/expXRT21-*.log。最終の確認は grading.yml の写し grading.mfinal.yml を使い、終わったら消す(ノルマに記録しないため)。
cd "$(dirname "$0")/../.."
P=XRT-21
L=poc/xr/expXRT21
PE1=$(awk '$1=="PE1:"{print $2}' topologies/_generated/$P/mgmt_map.yml)
ck() { scripts/lab.sh checkpoint $P "$1" 2>&1; }
summ() { grep -E '\[PASS\]|\[FAIL\]|合計' "$1" | sed 's/未充足(raw):.*/未充足…/' | cut -c1-140; }
show() { local a=(); for s in "$@"; do a+=(--step "show:$s"); done; .venv/bin/python topologies/mig_probe.py $P run "${a[@]}"; }
final() { command cp problems/$P/grading.yml problems/$P/grading.mfinal.yml; ck mfinal > "$1"; rm -f problems/$P/grading.mfinal.yml; summ "$1" | tail -1; }
for x in "${@:-blank solve reset}"; do case $x in
  blank)
    for n in 1 2 3; do echo "#### $(date +%T) 白紙 m17t$n"; ck m17t$n > $L-blank-m17t$n.log; summ $L-blank-m17t$n.log | tail -1; done
    echo "#### 白紙 最終"; final $L-blank-mfinal.log;;
  solve)
    for n in 1 2 3; do
      echo "#### $(date +%T) 模範解 m17t$n"
      .venv/bin/python poc/xr/verbatim.py $P "$PE1" m17t$n | tee $L-verbatim-m17t$n.log
      sleep 60
      case $n in
        1) show "PE1:show bgp rpki server summary" "PE1:show bgp rpki table ipv4" "PE1:show bgp rpki server 10.0.50.10" \
                "PE1:show bgp origin-as validity" "PE1:show bgp ipv4 unicast 203.0.113.128/25" "PE1:ping 203.0.113.129 count 5" \
                "PE1:show bgp ipv4 unicast 10.99.0.0/16" "PE1:ping 203.0.113.1" > $L-verify-m17t1.log 2>&1;;
        2) show "PE1:show running-config route-policy X2-IN" "PE1:show bgp ipv4 unicast neighbors 10.0.102.2 routes" \
                "PE1:show bgp ipv4 unicast 203.0.113.128/25" "CGN1:show ip bgp" "CGN1:show ip bgp 192.0.2.0/24" "XLAT1:show ip bgp" \
                "XLAT1:show ip bgp 192.0.2.0/24" "PE1:show bgp ipv4 unicast summary" "PE1:ping 203.0.113.1" > $L-verify-m17t2.log 2>&1;;
        3) show "PE1:show running-config router bgp" "PE1:show bgp rpki table ipv6" "PE1:ping 2001:db8:f00:8000::1 count 5" \
                "PE1:show bgp ipv6 unicast 2001:db8:f00:8000::/49" "PE1:show bgp ipv6 unicast 2001:db8:f00::/48" \
                "PE1:show bgp origin-as validity" "PE1:ping 203.0.113.129 count 5" > $L-verify-m17t3.log 2>&1;;
      esac
      ck m17t$n > $L-cp-m17t$n.log; summ $L-cp-m17t$n.log
    done
    echo "#### $(date +%T) 最終"; final $L-cp-mfinal.log
    .venv/bin/python poc/xr/xrsh.py "$PE1" 'terminal length 0' 'show running-config router bgp' 'show running-config route-policy' > $L-solved.log 2>&1;;
  reset)
    echo "#### $(date +%T) やり直し"; scripts/lab.sh reset $P > $L-reset.log 2>&1; tail -3 $L-reset.log | cut -c1-140; sleep 60
    for n in 1 2 3; do ck m17t$n > $L-afterreset-m17t$n.log; summ $L-afterreset-m17t$n.log | tail -1; done;;
esac; done
