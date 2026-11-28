#!/bin/bash
# XRT-18 の模範解(E2E 用・M15-1〜M15-5)。usage: source poc/xr/env.sh; poc/xr/solve_xrt18.sh <s1|s2|s3|s4|s5|all>…
# 値は課題文(problems/XRT-18/task.md)のとおり。読み物の設定例は値をずらしてある(PoC の記録= 100 Mbps・tunnel-te1 など)。
cd "$(dirname "$0")/../.."
PID=${PID:-XRT-18}
M=topologies/_generated/$PID/mgmt_map.yml
ip() { awk -v n="$1:" '$1==n{print $2}' "$M"; }
PE1=$(ip PE1) PE2=$(ip PE2) P1=$(ip P1) P2=$(ip P2) P3=$(ip P3) P4=$(ip P4)
G=GigabitEthernet0/0/0
S() { local h=$1; shift; .venv/bin/python poc/xr/xrsh.py "$h" "$@" 2>&1; }
H() { echo; echo "######## $(date +%T) $*"; }
XC() { local h=$1; shift; S "$h" configure "$@" commit 'show configuration failed' end; }
IC() { local h=$1; shift; S "$h" 'configure terminal' "$@" end; }

xr_te() { local h=$1 i; shift; local l=()
  for i in "$@"; do l+=("rsvp interface $G/$i bandwidth 200000" root "mpls traffic-eng interface $G/$i" root); done
  XC "$h" "${l[@]}" 'router isis CORE address-family ipv4 unicast' 'mpls traffic-eng level-2-only' 'mpls traffic-eng router-id Loopback0' root
}
ios_te() { IC "$1" 'mpls traffic-eng tunnels' \
    'interface Ethernet0/0' 'mpls traffic-eng tunnels' 'ip rsvp bandwidth 200000' \
    'interface Ethernet0/1' 'mpls traffic-eng tunnels' 'ip rsvp bandwidth 200000' \
    'interface Ethernet0/2' 'mpls traffic-eng tunnels' 'ip rsvp bandwidth 200000' \
    'router isis CORE' 'mpls traffic-eng router-id Loopback0' 'mpls traffic-eng level-2'; }

s1() {
  H "s1: TE の土台(6 台・予約できる帯域 200 Mbps)"
  xr_te "$PE1" 0 1; xr_te "$PE2" 0 1; xr_te "$P1" 0 1 2; xr_te "$P2" 0 1 2; ios_te "$P3"; ios_te "$P4"
}
s2() {
  H "s2: tunnel-te10(PE1→PE2 と PE2→PE1・20 Mbps・動的・autoroute)"
  XC "$PE1" 'interface tunnel-te10' 'ipv4 unnumbered Loopback0' 'destination 10.255.0.2' 'signalled-bandwidth 20000' 'autoroute announce' 'path-option 10 dynamic'
  XC "$PE2" 'interface tunnel-te10' 'ipv4 unnumbered Loopback0' 'destination 10.255.0.1' 'signalled-bandwidth 20000' 'autoroute announce' 'path-option 10 dynamic'
}
s3() {
  H "s3: te10 を P3・P4 経由の明示経路に(動的は控え)・P1→P2 に色・te20 はその色を避ける"
  XC "$PE1" 'explicit-path name VIA-P3-P4' 'index 10 next-address strict ipv4 unicast 10.0.15.5' \
    'index 20 next-address strict ipv4 unicast 10.0.56.6' 'index 30 next-address strict ipv4 unicast 10.0.26.2' root \
    'interface tunnel-te10' 'path-option 5 explicit name VIA-P3-P4'
  S "$PE1" 'mpls traffic-eng reoptimize 10'
  XC "$P1" "mpls traffic-eng interface $G/1" 'attribute-flags 0x40000'
  sleep 10
  XC "$PE1" 'interface tunnel-te20' 'ipv4 unnumbered Loopback0' 'destination 10.255.0.2' 'signalled-bandwidth 30000' 'affinity 0x0 mask 0x40000' 'path-option 10 dynamic'
}
s4() {
  H "s4: te50(120M・既定の優先度)と te40(100M・4/4)・定期の再最適化 300 秒"
  XC "$PE1" 'interface tunnel-te50' 'ipv4 unnumbered Loopback0' 'destination 10.255.0.2' 'signalled-bandwidth 120000' 'path-option 10 dynamic'
  sleep 15
  XC "$PE1" 'interface tunnel-te40' 'ipv4 unnumbered Loopback0' 'destination 10.255.0.2' 'signalled-bandwidth 100000' 'priority 4 4' 'path-option 10 dynamic' root \
    'mpls traffic-eng reoptimize 300'
}
s5() {
  H "s5: te30(上の道・ノード保護を要求)・静的経路・P1 のリンク保護・PE1 のノード保護"
  XC "$PE1" 'explicit-path name VIA-P1-P2' 'index 10 next-address strict ipv4 unicast 10.0.13.3' \
    'index 20 next-address strict ipv4 unicast 10.0.34.4' 'index 30 next-address strict ipv4 unicast 10.0.24.2' root \
    'interface tunnel-te30' 'ipv4 unnumbered Loopback0' 'destination 10.255.0.2' 'signalled-bandwidth 30000' 'fast-reroute protect node' 'path-option 10 explicit name VIA-P1-P2' root \
    'router static address-family ipv4 unicast 172.17.2.0/24 tunnel-te30' root \
    'explicit-path name BK-NNHOP-P2' 'index 10 next-address strict ipv4 unicast 10.0.15.5' \
    'index 20 next-address strict ipv4 unicast 10.0.56.6' 'index 30 next-address strict ipv4 unicast 10.0.46.4' root \
    'interface tunnel-te104' 'ipv4 unnumbered Loopback0' 'destination 10.255.0.4' 'path-option 10 explicit name BK-NNHOP-P2' root \
    "mpls traffic-eng interface $G/0" 'backup-path tunnel-te 104'
  XC "$P1" 'explicit-path name BK-NHOP-P2' 'index 10 next-address strict ipv4 unicast 10.0.35.5' \
    'index 20 next-address strict ipv4 unicast 10.0.56.6' 'index 30 next-address strict ipv4 unicast 10.0.46.4' root \
    'interface tunnel-te102' 'ipv4 unnumbered Loopback0' 'destination 10.255.0.4' 'path-option 10 explicit name BK-NHOP-P2' root \
    "mpls traffic-eng interface $G/1" 'backup-path tunnel-te 102'
}
for p in "$@"; do case $p in all) s1; sleep 25; s2; sleep 20; s3; sleep 20; s4; sleep 20; s5;; *) "$p";; esac; done
