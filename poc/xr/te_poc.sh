#!/bin/bash
# BL-257 PoC= M15 トラフィック エンジニアリング(RSVP-TE・SPCOR 3.2)。盤面 problems/_POC-XRTE。
#   CE1 ─ PE1(XRv9000)─10─ P1(XRd)─10─ P2(XRd)─10─ PE2(XRd)─ CE2
#            └────20──── P3(IOL)─20─ P4(IOL)────20────┘    P1─P3 10・P2─P4 10
#   XR は PE1 /0 P1・/1 P3・/2 CE1   P1 /0 PE1・/1 P2・/2 P3   P2 /0 P1・/1 PE2・/2 P4   PE2 /0 P2・/1 P4・/2 CE2
#   IOL は P3 e0/0 PE1・e0/1 P1・e0/2 P4   P4 e0/0 P3・e0/1 P2・e0/2 PE2
#   Lo0= PE1 10.255.0.1・PE2 .2・P1 .3・P2 .4・P3 .5・P4 .6
# 記録= design §33。usage: source poc/xr/env.sh; poc/xr/te_poc.sh <phase…>   出力は標準出力(呼び出し側で poc/xr/expTE-<段>.log へ)
cd "$(dirname "$0")/../.."
PID=${PID:-_POC-XRTE}
M=topologies/_generated/$PID/mgmt_map.yml
ip() { awk -v n="$1:" '$1==n{print $2}' "$M"; }
PE1=$(ip PE1) PE2=$(ip PE2) P1=$(ip P1) P2=$(ip P2) P3=$(ip P3) P4=$(ip P4) CE1=$(ip CE1) CE2=$(ip CE2)
S() { local h=$1; shift; .venv/bin/python poc/xr/xrsh.py "$h" 'terminal length 0' "$@" 2>&1; }
H() { echo; echo "######## $(date +%T) $*"; }
XC() { local h=$1; shift; S "$h" configure "$@" commit 'show configuration failed' end; }   # XR: configure → 行 → commit
IC() { local h=$1; shift; S "$h" 'configure terminal' "$@" end; }                           # IOS: configure terminal → 行 → end
XRS="$PE1 $P1 $P2 $PE2"
IOLS="$P3 $P4"
name() { case $1 in $PE1) echo PE1;; $PE2) echo PE2;; $P1) echo P1;; $P2) echo P2;; $P3) echo P3;; $P4) echo P4;; $CE1) echo CE1;; $CE2) echo CE2;; esac; }
G=GigabitEthernet0/0/0

a() {
  H "a: 版・IS-IS の隣接・経路・CE 間の道(土台)"
  for h in $XRS; do echo "==== $(name $h)"; S "$h" 'show version | include Version' 'show isis adjacency' 'show route isis'; done
  for h in $IOLS; do echo "==== $(name $h)"; S "$h" 'show version | include Version' 'show isis neighbors' 'show ip route isis'; done
  S "$CE1" 'ping 172.16.2.1 source 172.16.1.1 repeat 5' 'traceroute 172.16.2.1 source 172.16.1.1 probe 1 timeout 2'
}

help() {
  H "help: ? の一覧(TE の設定の木が機種ごとにあるか)"
  for h in $PE1 $P1; do echo "==== $(name $h)"
    S "$h" configure 'mpls traffic-eng ?' 'rsvp ?' 'interface tunnel-te 99' '?' 'abort'
  done
  echo "==== P3"; S "$P3" 'configure terminal' 'mpls traffic-eng ?' 'interface Tunnel99' 'tunnel mode mpls traffic-eng ?' 'tunnel mpls traffic-eng ?' 'no interface Tunnel99' end
}

# XR の 1 台に TE を入れる。xr_te <host> <IF の番号…>(塊ごとに root で最上位へ戻す)
xr_te() { local h=$1 i; shift; local l=()
  for i in "$@"; do l+=("rsvp interface $G/$i bandwidth 100000" root "mpls traffic-eng interface $G/$i" root); done
  XC "$h" "${l[@]}" 'router isis CORE address-family ipv4 unicast' 'mpls traffic-eng level-2-only' 'mpls traffic-eng router-id Loopback0' root
}

te() {
  H "te: コアの全 IF で TE と RSVP を有効にする(予約できる帯域 100 Mbps)"
  xr_te "$PE1" 0 1; xr_te "$PE2" 0 1; xr_te "$P1" 0 1 2; xr_te "$P2" 0 1 2
  for h in $IOLS; do
    IC "$h" 'mpls traffic-eng tunnels' \
      'interface Ethernet0/0' 'mpls traffic-eng tunnels' 'ip rsvp bandwidth 100000' \
      'interface Ethernet0/1' 'mpls traffic-eng tunnels' 'ip rsvp bandwidth 100000' \
      'interface Ethernet0/2' 'mpls traffic-eng tunnels' 'ip rsvp bandwidth 100000' \
      'router isis CORE' 'mpls traffic-eng router-id Loopback0' 'mpls traffic-eng level-2'
  done
}

topo() {
  H "topo: TE のトポロジと IS-IS の TE 拡張(TLV 22 の sub-TLV)"
  for h in $XRS; do echo "==== $(name $h)"; S "$h" 'show mpls traffic-eng topology brief' 'show rsvp interface' 'show mpls traffic-eng link-management summary'; done
  echo "==== PE1 の LSP(P1 の TE の広告)"; S "$PE1" 'show isis database verbose P1.00-00'
  for h in $IOLS; do echo "==== $(name $h)"; S "$h" 'show mpls traffic-eng topology brief' 'show ip rsvp interface' 'show mpls traffic-eng link-management summary'; done
  echo "==== P3 の LSP(P1 の TE の広告)"; S "$P3" 'show isis database verbose P1.00-00'
}

t1() {
  H "t1: PE1→PE2 の tunnel-te1(動的・10 Mbps・autoroute なし)"
  XC "$PE1" 'interface tunnel-te1' 'ipv4 unnumbered Loopback0' 'destination 10.255.0.2' 'signalled-bandwidth 10000' 'path-option 10 dynamic'
  sleep 20
  S "$PE1" 'show mpls traffic-eng tunnels 1 detail' 'show rsvp session detail' 'show mpls forwarding'
  for h in $P1 $P2 $PE2; do echo "==== $(name $h)"; S "$h" 'show rsvp session' 'show mpls forwarding' 'show mpls traffic-eng tunnels brief'; done
  echo "==== 経路(autoroute なし= まだ IGP のまま)"; S "$PE1" 'show route 172.16.2.0/24' 'show cef 172.16.2.0/24'
}

ping_ce() { S "$CE1" 'ping 172.16.2.1 source 172.16.1.1 repeat 200 timeout 1' 'traceroute 172.16.2.1 source 172.16.1.1 probe 1 timeout 2'; }

t2() {
  H "t2: autoroute announce(PE1 の経路だけが変わるか・LSP に出るか)"
  echo "==== 入れる前の PE1 の LSP(P3 から)"; S "$P3" 'show isis database verbose PE1.00-00'
  XC "$PE1" 'interface tunnel-te1' 'autoroute announce'
  sleep 15
  S "$PE1" 'show route 172.16.2.0/24' 'show route 10.255.0.2/32' 'show route 10.255.0.4/32' 'show cef 172.16.2.0/24' 'show mpls traffic-eng autoroute'
  echo "==== 入れた後の PE1 の LSP(P3 から)"; S "$P3" 'show isis database verbose PE1.00-00'
  echo "==== P3 の経路(変わらない見込み)"; S "$P3" 'show ip route 172.16.2.0'
  ping_ce
  S "$PE1" 'show mpls traffic-eng tunnels 1 detail | include Out'
  for h in $P1 $P2; do echo "==== $(name $h)"; S "$h" 'show mpls forwarding'; done
}

t3() {
  H "t3: XRd がヘッドエンド(PE2→PE1・動的・autoroute)。トンネルは片方向"
  S "$PE2" 'show route 172.16.1.0/24'
  XC "$PE2" 'interface tunnel-te1' 'ipv4 unnumbered Loopback0' 'destination 10.255.0.1' 'signalled-bandwidth 10000' 'autoroute announce' 'path-option 10 dynamic'
  sleep 20
  S "$PE2" 'show mpls traffic-eng tunnels 1 detail' 'show route 172.16.1.0/24' 'show mpls forwarding'
  S "$CE2" 'ping 172.16.1.1 source 172.16.2.1 repeat 200 timeout 1' 'traceroute 172.16.1.1 source 172.16.2.1 probe 1 timeout 2'
  S "$PE2" 'show mpls traffic-eng tunnels 1 detail | include Out'
  for h in $P2 $P1; do echo "==== $(name $h)"; S "$h" 'show mpls forwarding'; done
}

t4() {
  H "t4: IOL がヘッドエンド(P3→PE2・動的・autoroute)"
  IC "$P3" 'interface Tunnel1' 'ip unnumbered Loopback0' 'tunnel mode mpls traffic-eng' 'tunnel destination 10.255.0.2' \
    'tunnel mpls traffic-eng bandwidth 5000' 'tunnel mpls traffic-eng path-option 10 dynamic' 'tunnel mpls traffic-eng autoroute announce'
  sleep 20
  S "$P3" 'show mpls traffic-eng tunnels Tunnel1' 'show ip route 172.16.2.0' 'show mpls forwarding-table' \
    'ping 172.16.2.1 source Loopback0 repeat 100 timeout 1' 'traceroute 172.16.2.1 source Loopback0 probe 1 timeout 2' 'show interfaces Tunnel1 | include packets'
}

e1() {
  H "e1: 明示の経路(PE1→P3→P4→PE2・IOL が中継)。優先の高い path-option を足す"
  XC "$PE1" 'explicit-path name VIA-P3-P4' 'index 10 next-address strict ipv4 unicast 10.0.15.5' \
    'index 20 next-address strict ipv4 unicast 10.0.56.6' 'index 30 next-address strict ipv4 unicast 10.0.26.2' root \
    'interface tunnel-te1' 'path-option 5 explicit name VIA-P3-P4'
  sleep 10
  echo "==== 足した直後(再最適化の前)"; S "$PE1" 'show mpls traffic-eng tunnels 1 detail | include path option|Strict|Instance'
  S "$PE1" 'mpls traffic-eng reoptimize 1'
  sleep 15
  echo "==== 再最適化の後"; S "$PE1" 'show mpls traffic-eng tunnels 1 detail | include path option|Strict|Instance|Accumulative'
  for h in $P3 $P4; do echo "==== $(name $h)"; S "$h" 'show mpls forwarding-table' 'show ip rsvp reservation'; done
  ping_ce
  for h in $P3 $P4; do echo "==== $(name $h)"; S "$h" 'show mpls forwarding-table'; done
}

# トンネルの要点(ヘッドエンドの塊だけ)。★XR の | include に | は使えないので手元で絞る
tun() { local h=$1 n=$2; echo "-- $(name $h) tunnel-te$n"
  S "$h" "show mpls traffic-eng tunnels $n detail" | awk '/Persistent Forwarding/{exit} 1' \
    | grep -E 'Admin:|path option|Accumulative metrics|Strict,|Instance:|Bandwidth:|Metric Type|Last PCALC|Reason|No path|fail|Fail|preempt' | grep -v 'Soft Preemption' | cut -c1-110; }
reopt() { S "$PE1" 'mpls traffic-eng reoptimize' > /dev/null; sleep "${1:-${REOPT_WAIT:-12}}"; }

# P3 から見た P1→P2 の未予約帯域(優先度 0 と 7)
unres() { S "$P3" 'show isis database verbose P1.00-00' | grep -A14 'IS-Extended P2' | grep -E '\[0\]|\[6\]' | cut -c1-70; }

fl() {
  H "fl: 予約の変化はいつ広告されるか(しきい値と手動の flood)"
  S "$P1" "show mpls traffic-eng link-management bandwidth-allocation interface $G/1" 'show mpls traffic-eng link-management advertisements' | sed -n 1,45p | cut -c1-100
  S "$P1" "show rsvp interface $G/1" | grep -E 'Gigabit'
  echo "==== P3 から見た P1→P2(手動の flood の前)"; unres
  S "$P1" 'mpls traffic-eng link-management flood' > /dev/null; sleep 6
  echo "==== 手動の flood の後"; unres
  XC "$PE1" 'interface tunnel-te4' 'ipv4 unnumbered Loopback0' 'destination 10.255.0.2' 'signalled-bandwidth 20000' 'path-option 10 dynamic' > /dev/null; sleep 12
  S "$P1" "show rsvp interface $G/1" | grep -E 'Gigabit'
  echo "==== 20M を足した後(35%= しきい値をまたぐ・手動の flood なし)"; unres
  XC "$PE1" 'no interface tunnel-te4' > /dev/null; sleep 12
  S "$P1" "show rsvp interface $G/1" | grep -E 'Gigabit'
  echo "==== 20M を外した後(手動の flood なし)"; unres
}

b1() {
  H "b1: 帯域の制約(上の道に 10M がある所へ 95M を足す・どの道にも入らない 200M)"
  XC "$PE1" 'interface tunnel-te1' 'no path-option 5' root 'no explicit-path name VIA-P3-P4' > /dev/null; reopt
  tun "$PE1" 1
  XC "$PE1" 'interface tunnel-te2' 'ipv4 unnumbered Loopback0' 'destination 10.255.0.2' 'signalled-bandwidth 95000' 'path-option 10 dynamic' > /dev/null
  sleep 15; tun "$PE1" 1; tun "$PE1" 2
  echo "==== 未予約の帯域(P1→P2・P3→P4)"
  S "$P1" 'show rsvp interface GigabitEthernet0/0/0/1'
  S "$P3" 'show ip rsvp interface Ethernet0/2'
  S "$P3" 'show isis database verbose P1.00-00' | grep -A9 'IS-Extended P2' | cut -c1-80
  XC "$PE1" 'interface tunnel-te9' 'ipv4 unnumbered Loopback0' 'destination 10.255.0.2' 'signalled-bandwidth 200000' 'path-option 10 dynamic' > /dev/null
  sleep 12; echo "==== 200M(どの道にも入らない)"
  S "$PE1" 'show mpls traffic-eng tunnels 9 detail' | awk '/Persistent Forwarding/{exit} 1' | sed -n 1,16p | cut -c1-115
  XC "$PE1" 'no interface tunnel-te9' > /dev/null
}

pr() {
  H "pr: 優先度で押しのける(te3= 95M・priority 3 3。te1 10M・P3 の 5M・te2 95M は 7/7)"
  S "$PE1" 'show mpls traffic-eng tunnels brief' | grep -E 'NAME|PE1_t|P3_t'
  XC "$PE1" 'interface tunnel-te3' 'ipv4 unnumbered Loopback0' 'destination 10.255.0.2' 'signalled-bandwidth 95000' 'priority 3 3' 'path-option 10 dynamic' > /dev/null
  sleep 20
  S "$PE1" 'show mpls traffic-eng tunnels brief' | grep -E 'NAME|PE1_t|P3_t'
  tun "$PE1" 3; tun "$PE1" 1; tun "$PE1" 2
  S "$PE1" 'show logging last 25' | grep -iE 'preempt|TUNNEL|DOWN|tunnel-te' | cut -c1-150
  S "$P3" 'show mpls traffic-eng tunnels Tunnel1 brief' | grep -E 'P3_t|Tunnel1' | cut -c1-100
  S "$P3" 'show logging | include RSVP|TUNNEL|preempt' | tail -8 | cut -c1-140
  XC "$PE1" 'no interface tunnel-te3' 'no interface tunnel-te2' > /dev/null; sleep 5; reopt
  echo "==== 外した後"; S "$PE1" 'show mpls traffic-eng tunnels brief' | grep -E 'NAME|PE1_t|P3_t'; tun "$PE1" 1
}

sh_pri() {
  H "sh: setup と hold(setup の数値を hold より小さくできるか)"
  echo "==== XR priority 3 5"; S "$PE1" configure 'interface tunnel-te7' 'priority 3 5' commit 'show configuration failed' abort
  echo "==== XR priority 5 3"; S "$PE1" configure 'interface tunnel-te7' 'priority 5 3' 'show configuration' abort
  echo "==== IOS priority 3 5"; S "$P3" 'configure terminal' 'interface Tunnel7' 'tunnel mode mpls traffic-eng' 'tunnel mpls traffic-eng priority 3 5' 'do show running-config interface Tunnel7' 'no interface Tunnel7' end
  echo "==== IOS priority 5 3"; S "$P3" 'configure terminal' 'interface Tunnel7' 'tunnel mode mpls traffic-eng' 'tunnel mpls traffic-eng priority 5 3' 'do show running-config interface Tunnel7' 'exit' 'no interface Tunnel7' end
}

af() {
  H "af: アフィニティ(P1→P2 の向きにだけ色 0x1・te1 は 0x1 を避ける)"
  XC "$P1" "mpls traffic-eng interface $G/1" 'attribute-flags 0x1' > /dev/null; sleep 10
  S "$PE1" 'show isis database verbose P1.00-00' | grep -A4 'IS-Extended P2' | cut -c1-70
  S "$PE1" 'show isis database verbose P2.00-00' | grep -A4 'IS-Extended P1' | cut -c1-70
  XC "$PE1" 'interface tunnel-te1' 'affinity 0x0 mask 0x1' > /dev/null; sleep 5
  echo "==== 入れて再最適化の前"; tun "$PE1" 1; reopt; echo "==== 再最適化の後"; tun "$PE1" 1
  echo "==== 逆向きの PE2 の te1(色なしの向き)"; tun "$PE2" 1
  XC "$PE1" 'interface tunnel-te1' 'no affinity' > /dev/null
  XC "$P1" "mpls traffic-eng interface $G/1" 'no attribute-flags' > /dev/null; sleep 8; reopt
  echo "==== 外した後"; tun "$PE1" 1
}

mt() {
  H "mt: TE metric と IGP metric(P1→P2 の TE metric だけ 100 に)"
  XC "$P1" "mpls traffic-eng interface $G/1" 'admin-weight 100' > /dev/null; sleep 10
  S "$PE1" 'show isis database verbose P1.00-00' | grep -E 'IS-Extended P2|Admin. Weight' | sed -n 1,4p | cut -c1-70
  reopt; echo "==== 既定(TE metric で選ぶ)"; tun "$PE1" 1
  echo "==== IGP の最短は変わらない(P3 から PE2 の経路)"; S "$P3" 'show ip route 10.255.0.4' | grep -E 'metric|via'
  XC "$PE1" 'interface tunnel-te1' 'path-selection metric igp' > /dev/null; sleep 5; reopt
  echo "==== path-selection metric igp"; tun "$PE1" 1
  XC "$PE1" 'interface tunnel-te1' 'no path-selection metric' > /dev/null
  XC "$P1" "mpls traffic-eng interface $G/1" 'no admin-weight' > /dev/null; sleep 8; reopt
  echo "==== 外した後"; tun "$PE1" 1
}

# 片道の欠落を測る。sla <表示名 A:B> <故障させる機器(= PLR)> <IF> <xr|ios>。★CML のリンク停止は XR が検知しないので PLR 自身の IF を shutdown
sla() { local tag=$1 h=$2 ifn=$3 kind=$4 c u
  if [ "$kind" = ios ]; then
    c=".venv/bin/python poc/xr/xrsh.py $h 'configure terminal' 'interface $ifn' shutdown end"
    u=".venv/bin/python poc/xr/xrsh.py $h 'configure terminal' 'interface $ifn' 'no shutdown' end"
  else
    c=".venv/bin/python poc/xr/xrsh.py $h configure 'interface $ifn' shutdown commit end"
    u=".venv/bin/python poc/xr/xrsh.py $h configure 'interface $ifn' 'no shutdown' commit end"
  fi
  .venv/bin/python poc/xr/sla_loss.py "$PID" CE1 172.16.2.1 172.16.1.1 --fail "$tag" --how cmd --cmd "$c" --undo "$u" --at 3 --packets "${PKTS:-3000}" --interval 10 \
    | grep -E '== |Number of|Loss Period'
}
# 故障を戻した後、IS-IS と te1 が落ち着くのを待って上の道へ戻す
settle() { sleep "${1:-40}"; S "$PE1" 'mpls traffic-eng reoptimize' > /dev/null; sleep 30; tun "$PE1" 1 | grep -E 'Admin:|Strict' | head -5; }
frrdb() { for h in "$@"; do echo "==== $(name $h)"; S "$h" 'show mpls traffic-eng fast-reroute database' 'show mpls traffic-eng tunnels protection' | grep -vE '^(Mon Nov|terminal)' | cut -c1-105 | head -30; done; }

frr0() {
  H "frr0: 基準= FRR なしで PE1→P1 を落とす(ヘッドエンドが張り直すまでの欠落)"
  tun "$PE1" 1 | grep -E 'Admin:|Strict'
  sla PE1:P1 "$PE1" "$G/0" xr; settle
}

frr1() {
  H "frr1: PLR= PE1(XRv9000)・リンク保護(NHOP= P1 へ P3 経由)"
  XC "$PE1" 'explicit-path name BK-NHOP-P1' 'index 10 next-address strict ipv4 unicast 10.0.15.5' 'index 20 next-address strict ipv4 unicast 10.0.35.3' root \
    'interface tunnel-te101' 'ipv4 unnumbered Loopback0' 'destination 10.255.0.3' 'path-option 10 explicit name BK-NHOP-P1' root \
    "mpls traffic-eng interface $G/0" 'backup-path tunnel-te 101' root 'interface tunnel-te1' 'fast-reroute' | grep -E 'Failed|!!%'
  sleep 25; S "$PE1" 'mpls traffic-eng reoptimize 1' > /dev/null; sleep 25
  frrdb "$PE1"; tun "$PE1" 101 | grep -E 'Admin:|Strict'
  S "$PE1" 'show mpls forwarding tunnels 1 detail' | grep -vE '^(Mon Nov|terminal)' | cut -c1-105 | head -24
  sla PE1:P1 "$PE1" "$G/0" xr; settle
}

frr2b() {
  H "frr2b: 基準= 途中の P1→P2 を FRR の予備なしで落とす(ヘッドエンドが PathErr を受けて張り直す)"
  tun "$PE1" 1 | grep -E 'Admin:|Strict' | head -5
  PKTS=4000 sla P1:P2 "$P1" "$G/1" xr; settle
}

frr2() {
  H "frr2: PLR= P1(XRd)・リンク保護(NHOP= P2 へ P3・P4 経由)"
  XC "$P1" 'explicit-path name BK-NHOP-P2' 'index 10 next-address strict ipv4 unicast 10.0.35.5' 'index 20 next-address strict ipv4 unicast 10.0.56.6' 'index 30 next-address strict ipv4 unicast 10.0.46.4' root \
    'interface tunnel-te102' 'ipv4 unnumbered Loopback0' 'destination 10.255.0.4' 'path-option 10 explicit name BK-NHOP-P2' root \
    "mpls traffic-eng interface $G/1" 'backup-path tunnel-te 102' | grep -E 'Failed|!!%'
  sleep 25; frrdb "$P1"; tun "$P1" 102 | grep -E 'Admin:|Strict'
  sla P1:P2 "$P1" "$G/1" xr; settle
}

frr3() {
  H "frr3: PLR= P3(IOL)・リンク保護。te5= PE1→P3→P4→PE2 の明示経路。P3→P4 を P1・P2 経由で守る"
  XC "$PE1" 'explicit-path name VIA-P3-P4' 'index 10 next-address strict ipv4 unicast 10.0.15.5' 'index 20 next-address strict ipv4 unicast 10.0.56.6' 'index 30 next-address strict ipv4 unicast 10.0.26.2' root \
    'interface tunnel-te1' 'path-option 5 explicit name VIA-P3-P4' | grep -E 'Failed|!!%'
  S "$PE1" 'mpls traffic-eng reoptimize 1' > /dev/null; sleep 25; tun "$PE1" 1 | grep -E 'Admin:|Strict' | head -5
  IC "$P3" 'ip explicit-path name BK-NHOP-P4 enable' 'next-address 10.0.35.3' 'next-address 10.0.34.4' 'next-address 10.0.46.6' 'exit' \
    'interface Tunnel103' 'ip unnumbered Loopback0' 'tunnel mode mpls traffic-eng' 'tunnel destination 10.255.0.6' 'tunnel mpls traffic-eng path-option 10 explicit name BK-NHOP-P4' 'exit' \
    'interface Ethernet0/2' 'mpls traffic-eng backup-path Tunnel103' | grep -E '% '
  sleep 25; S "$P3" 'show mpls traffic-eng fast-reroute database' 'show mpls traffic-eng tunnels Tunnel103 brief' | cut -c1-105 | head -18
  sla P3:P4 "$P3" Ethernet0/2 ios; sleep 40
  XC "$PE1" 'interface tunnel-te1' 'no path-option 5' root 'no explicit-path name VIA-P3-P4' > /dev/null; settle
}

frr4() {
  H "frr4: ノード保護= PLR PE1(XRv9000)が P1 を飛ばして P2 へ(NNHOP= P3・P4 経由)"
  XC "$PE1" 'explicit-path name BK-NNHOP-P2' 'index 10 next-address strict ipv4 unicast 10.0.15.5' 'index 20 next-address strict ipv4 unicast 10.0.56.6' 'index 30 next-address strict ipv4 unicast 10.0.46.4' root \
    'interface tunnel-te104' 'ipv4 unnumbered Loopback0' 'destination 10.255.0.4' 'path-option 10 explicit name BK-NNHOP-P2' root \
    "mpls traffic-eng interface $G/0" 'no backup-path tunnel-te 101' 'backup-path tunnel-te 104' root 'interface tunnel-te1' 'fast-reroute protect node' | grep -E 'Failed|!!%'
  sleep 25; S "$PE1" 'mpls traffic-eng reoptimize 1' > /dev/null; sleep 25
  frrdb "$PE1"; tun "$PE1" 104 | grep -E 'Admin:|Strict'
  S "$PE1" 'show mpls traffic-eng tunnels 1 detail' | awk '/Persistent/{exit} 1' | grep -iE 'Fast Reroute|Protection Desired|Session Attr|Node Prot' | cut -c1-105
  sla PE1:P1 "$PE1" "$G/0" xr; settle
}

frr5() {
  H "frr5: 故障中に本当に予備を通るか(te1 を明示経路に固定= ヘッドエンドが別の道へ逃げない間に、P1 の FRR の状態とラベルを見る)"
  XC "$PE1" 'explicit-path name TOP' 'index 10 next-address strict ipv4 unicast 10.0.13.3' 'index 20 next-address strict ipv4 unicast 10.0.34.4' 'index 30 next-address strict ipv4 unicast 10.0.24.2' root \
    'interface tunnel-te1' 'path-option 5 explicit name TOP' 'no path-option 10' | grep -E 'Failed|!!%'
  S "$PE1" 'mpls traffic-eng reoptimize 1' > /dev/null; sleep 25
  echo "==== 故障の前"; S "$P1" 'show mpls traffic-eng fast-reroute database' | grep -E 'Ready|Active|tt1' | cut -c1-100
  S "$CE1" 'traceroute 172.16.2.1 source 172.16.1.1 probe 1 timeout 1' | grep -E '^ +[0-9]+ ' | cut -c1-80
  S "$CE1" 'ping 172.16.2.1 source 172.16.1.1 repeat 50 timeout 1' > /dev/null
  echo "==== P4 の転送表(故障の前)"; S "$P4" 'show mpls forwarding-table' | grep -E '^[0-9]+' | cut -c1-90
  XC "$P1" "interface $G/1" shutdown > /dev/null
  echo "==== 故障中: P1 の FRR"; S "$P1" 'show mpls traffic-eng fast-reroute database' | grep -E 'Ready|Active|tt1' | cut -c1-100
  echo "==== 故障中: CE1 からの traceroute(ラベルの積み方)"; S "$CE1" 'traceroute 172.16.2.1 source 172.16.1.1 probe 1 timeout 1' | grep -E '^ +[0-9]+ ' | cut -c1-90
  S "$CE1" 'ping 172.16.2.1 source 172.16.1.1 repeat 50 timeout 1' | grep 'Success'
  echo "==== 故障中: P4 の転送表"; S "$P4" 'show mpls forwarding-table' | grep -E '^[0-9]+' | cut -c1-90
  echo "==== 故障中: PE1 の te1"; S "$PE1" 'show mpls traffic-eng tunnels 1 detail' | awk '/Persistent/{exit} 1' | grep -E 'Admin:|Last Signalled|Info:|FRR|Fast Reroute' | cut -c1-110
  XC "$P1" "interface $G/1" 'no shutdown' > /dev/null; sleep 40
  XC "$PE1" 'interface tunnel-te1' 'path-option 10 dynamic' 'no path-option 5' root 'no explicit-path name TOP' | grep -E 'Failed|!!%'
  settle
}

fa() {
  H "fa: forwarding adjacency(IS-IS)。autoroute は LSP に出ないが FA は出るか"
  echo "==== 前: P3 から見た PE1 の隣接"; S "$P3" 'show isis database verbose PE1.00-00' | grep 'IS-Extended' | cut -c1-60
  echo "==== autoroute と FA の併記(XR)"; S "$PE1" configure 'interface tunnel-te1' 'forwarding-adjacency' 'show configuration' commit 'show configuration failed' abort | grep -E 'forwarding|autoroute|Failed|!!%' | cut -c1-110
  S "$PE1" 'show running-config interface tunnel-te1' | grep -E 'autoroute|forwarding'
  XC "$PE1" 'interface tunnel-te1' 'no autoroute announce' 'no forwarding-adjacency' 'forwarding-adjacency' | grep -E 'Failed|!!%'
  sleep 20; echo "==== 片側だけ FA(PE1 のみ)"; S "$P3" 'show isis database verbose PE1.00-00' | grep 'IS-Extended' | cut -c1-60
  S "$P3" 'show isis database verbose PE2.00-00' | grep 'IS-Extended' | cut -c1-60
  XC "$PE2" 'interface tunnel-te1' 'no autoroute announce' 'forwarding-adjacency' | grep -E 'Failed|!!%'
  sleep 20; echo "==== 両側 FA"; for n in PE1 PE2; do S "$P3" "show isis database verbose $n.00-00" | grep -A8 "IS-Extended PE" | cut -c1-60; done
  echo "==== P3 の経路(CE2 向け)"; S "$P3" 'show ip route 172.16.2.0' | grep -E 'metric|via'
  S "$PE1" 'show route 172.16.2.0/24' | grep -E 'via|metric'
  XC "$PE1" 'interface tunnel-te1' 'no forwarding-adjacency' 'autoroute announce' | grep -E 'Failed|!!%'
  XC "$PE2" 'interface tunnel-te1' 'no forwarding-adjacency' 'autoroute announce' | grep -E 'Failed|!!%'
  sleep 15; echo "==== 戻した後"; S "$P3" 'show isis database verbose PE1.00-00' | grep 'IS-Extended' | cut -c1-60; S "$PE1" 'show route 172.16.2.0/24' | grep -E 'via'
}

# XR の 1 台を IS-IS の TE から OSPF の TE へ。xr_ospf <host> <rid> <IF:cost…>
xr_ospf() { local h=$1 rid=$2 x; shift 2; local l=('router ospf 1' "router-id $rid" 'mpls traffic-eng router-id Loopback0' 'area 0' 'mpls traffic-eng' 'interface Loopback0' passive exit)
  for x in "$@"; do l+=("interface $G/${x%%:*}" 'network point-to-point' "cost ${x##*:}" exit); done
  XC "$h" 'router isis CORE address-family ipv4 unicast' 'no mpls traffic-eng level-2-only' 'no mpls traffic-eng router-id' root "${l[@]}" root | grep -E 'Failed|!!%'; }
ios_ospf() { local h=$1 rid=$2 c0=$3 c1=$4 c2=$5
  IC "$h" 'router isis CORE' 'no mpls traffic-eng level-2' 'no mpls traffic-eng router-id' exit 'router ospf 1' "router-id $rid" 'mpls traffic-eng router-id Loopback0' 'mpls traffic-eng area 0' exit \
    'interface Loopback0' 'ip ospf 1 area 0' \
    'interface Ethernet0/0' 'ip ospf 1 area 0' 'ip ospf network point-to-point' "ip ospf cost $c0" \
    'interface Ethernet0/1' 'ip ospf 1 area 0' 'ip ospf network point-to-point' "ip ospf cost $c1" \
    'interface Ethernet0/2' 'ip ospf 1 area 0' 'ip ospf network point-to-point' "ip ospf cost $c2" | grep -E '^% '; }

ospf() {
  H "ospf: TE の情報を OSPF で運ぶ(Type 10)。FA も OSPF で試す"
  xr_ospf "$PE1" 10.255.0.1 0:10 1:20; xr_ospf "$P1" 10.255.0.3 0:10 1:10 2:10; xr_ospf "$P2" 10.255.0.4 0:10 1:10 2:10; xr_ospf "$PE2" 10.255.0.2 0:10 1:20
  ios_ospf "$P3" 10.255.0.5 20 10 20; ios_ospf "$P4" 10.255.0.6 20 10 20
  sleep 50
  S "$PE1" 'show ospf neighbor' | grep -E 'FULL' | cut -c1-80
  echo "==== Type 10 の一覧(PE1)"; S "$PE1" 'show ospf database opaque-area' | grep -E 'Link ID|Opaque|^ *1\.0\.0' | cut -c1-80 | sed -n 1,16p
  echo "==== P1 の Link TLV(1 本分)"; S "$PE1" 'show ospf database opaque-area adv-router 10.255.0.3' | grep -m1 -A34 'Link connected' | cut -c1-80
  echo "==== P3(IOL)から見た TE の相手"; S "$P3" 'show mpls traffic-eng topology brief' | grep -E 'IGP Id|link\[' | cut -c1-80 | sed -n 1,12p
  S "$PE1" 'mpls traffic-eng reoptimize' > /dev/null; sleep 25
  tun "$PE1" 1 | grep -E 'Admin:|Strict|Accumulative'; S "$PE1" 'show mpls traffic-eng tunnels 1 detail' | grep -m1 'Signaling Area'
  ping_ce | grep -E 'Success|MPLS'
  echo "==== OSPF の FA(両側)"; S "$P3" 'show ip ospf database router 10.255.0.1' | grep -cE 'Link connected'
  XC "$PE1" 'interface tunnel-te1' 'no autoroute announce' 'forwarding-adjacency' | grep -E 'Failed|!!%'
  XC "$PE2" 'interface tunnel-te1' 'no autoroute announce' 'forwarding-adjacency' | grep -E 'Failed|!!%'
  sleep 25; S "$P3" 'show ip ospf database router 10.255.0.1' | grep -E 'Link connected|Link ID|TOS 0 Metrics' | cut -c1-70
  S "$PE1" 'show ospf interface brief' | cut -c1-90
  XC "$PE1" 'interface tunnel-te1' 'no forwarding-adjacency' 'autoroute announce' | grep -E 'Failed|!!%'
  XC "$PE2" 'interface tunnel-te1' 'no forwarding-adjacency' 'autoroute announce' | grep -E 'Failed|!!%'
}

fa2() {
  H "fa2: FA を他のルータが使うか(トンネルを持たない P1 の PE2 向け= P2 経由 20・PE1+FA 経由 20)と、片側だけの FA"
  echo "==== FA なし"; S "$P1" 'show route 10.255.0.2/32' | grep -E 'Known|, via|from'
  XC "$PE1" 'interface tunnel-te1' 'no autoroute announce' 'forwarding-adjacency' | grep -E 'Failed|!!%'
  sleep 20; echo "==== 片側だけ(PE1 のみ)"; S "$P1" 'show route 10.255.0.2/32' | grep -E 'Known|, via|from'
  XC "$PE2" 'interface tunnel-te1' 'no autoroute announce' 'forwarding-adjacency' | grep -E 'Failed|!!%'
  sleep 20; echo "==== 両側"; S "$P1" 'show route 10.255.0.2/32' | grep -E 'Known|, via|from'
  S "$PE1" 'show route 10.255.0.2/32' | grep -E 'Known|, via'
  XC "$PE1" 'interface tunnel-te1' 'no forwarding-adjacency' 'autoroute announce' | grep -E 'Failed|!!%'
  XC "$PE2" 'interface tunnel-te1' 'no forwarding-adjacency' 'autoroute announce' | grep -E 'Failed|!!%'
  sleep 15; echo "==== 戻した後"; S "$P1" 'show route 10.255.0.2/32' | grep -E 'Known|, via|from'
}

back() {
  H "back: OSPF を外し、TE を IS-IS へ戻す"
  for h in $XRS; do XC "$h" 'no router ospf 1' 'router isis CORE address-family ipv4 unicast' 'mpls traffic-eng level-2-only' 'mpls traffic-eng router-id Loopback0' root | grep -E 'Failed|!!%'; done
  for h in $IOLS; do IC "$h" 'interface Loopback0' 'no ip ospf 1 area 0' \
    'interface Ethernet0/0' 'no ip ospf 1 area 0' 'no ip ospf network point-to-point' 'no ip ospf cost' \
    'interface Ethernet0/1' 'no ip ospf 1 area 0' 'no ip ospf network point-to-point' 'no ip ospf cost' \
    'interface Ethernet0/2' 'no ip ospf 1 area 0' 'no ip ospf network point-to-point' 'no ip ospf cost' exit \
    'no router ospf 1' 'router isis CORE' 'mpls traffic-eng router-id Loopback0' 'mpls traffic-eng level-2' | grep -E '^% '; done
  sleep 45; S "$PE1" 'mpls traffic-eng reoptimize' > /dev/null; sleep 25
  tun "$PE1" 1 | grep -E 'Admin:|Strict'; S "$PE1" 'show mpls traffic-eng tunnels 1 detail' | grep -m1 'Signaling Area'
  S "$PE1" 'show mpls traffic-eng tunnels brief' | grep -E 'tunnel-te|PE1_t|PE2_t|P3_t' | cut -c1-80
  ping_ce | grep -E 'Success|MPLS'
}

# ---- 読み物の裏どり(2026-11-23)。PID=XRT-18 の盤面で流し、終わったら組み直す ----
v1() {
  H "v1: 優先の高い path-option を足しても再最適化まで動かないか(足す前後と 25 秒後を比べる)"
  iv() { S "$PE1" 'show mpls traffic-eng tunnels 1 detail' | awk '/Persistent/{exit} 1' | grep -E 'Basis for Setup|Instance:|Strict,' | head -6 | cut -c1-90; }
  echo "==== 足す前"; iv
  XC "$PE1" 'explicit-path name VIA-P3-P4' 'index 10 next-address strict ipv4 unicast 10.0.15.5' 'index 20 next-address strict ipv4 unicast 10.0.56.6' 'index 30 next-address strict ipv4 unicast 10.0.26.2' root 'interface tunnel-te1' 'path-option 5 explicit name VIA-P3-P4' | grep -E 'Failed|!!%'
  sleep 25; echo "==== 足して 25 秒後(再最適化の前)"; iv
  S "$PE1" 'mpls traffic-eng reoptimize 1' > /dev/null; sleep 25; echo "==== 再最適化の後"; iv
  XC "$PE1" 'interface tunnel-te1' 'no path-option 5' root 'no explicit-path name VIA-P3-P4' | grep -E 'Failed|!!%'
  S "$PE1" 'mpls traffic-eng reoptimize 1' > /dev/null; sleep 25; echo "==== 戻した後"; iv
}

v2() {
  H "v2: XR の affinity の消し方(値まで書く)"
  XC "$PE1" 'interface tunnel-te1' 'affinity 0x0 mask 0x1' | grep -E 'Failed|!!%'
  echo "==== 入れた後"; S "$PE1" 'show running-config interface tunnel-te1' | grep -E 'affinity'
  XC "$PE1" 'interface tunnel-te1' 'no affinity 0x0 mask 0x1' | grep -E 'Failed|!!%|Incomplete'
  echo "==== 値まで書いて消した後(何も出なければ消えている)"; S "$PE1" 'show running-config interface tunnel-te1' | grep -E 'affinity'
  S "$PE1" 'show mpls traffic-eng tunnels 1 detail' | grep -m1 -oE 'Affinity: 0x[0-9a-f]+/0x[0-9a-f]+'
}

v3() {
  H "v3: IOS XE の読み物の設定(トンネル・静的経路・FA・administrative-weight・優先度・明示経路・path-selection・再最適化の周期)"
  IC "$P3" 'ip explicit-path name VIA-P4 enable' 'next-address 10.0.56.6' 'next-address 10.0.26.2' 'exit' \
    'interface Tunnel1' 'ip unnumbered Loopback0' 'tunnel mode mpls traffic-eng' 'tunnel destination 10.255.0.2' 'tunnel mpls traffic-eng bandwidth 5000' \
    'tunnel mpls traffic-eng priority 5 3' 'tunnel mpls traffic-eng path-option 5 explicit name VIA-P4' 'tunnel mpls traffic-eng path-option 10 dynamic' 'tunnel mpls traffic-eng autoroute announce' | grep -E '^%'
  sleep 20; S "$P3" 'show mpls traffic-eng tunnels Tunnel1' | grep -E 'Admin:|path option|Prio|setup|Explicit Route|10\.0\.' | cut -c1-90
  echo "==== 静的経路"; IC "$P3" 'ip route 192.0.2.0 255.255.255.0 Tunnel1' | grep -E '^%'; S "$P3" 'show ip route 192.0.2.0' | grep -E 'Known|via|directly' | cut -c1-80; IC "$P3" 'no ip route 192.0.2.0 255.255.255.0 Tunnel1' | grep -E '^%'
  echo "==== autoroute と FA の併記"; S "$P3" 'configure terminal' 'interface Tunnel1' 'tunnel mpls traffic-eng forwarding-adjacency' 'do show running-config interface Tunnel1' end | grep -E '^%|forwarding|autoroute' | cut -c1-110
  S "$P3" 'configure terminal' 'interface Tunnel1' 'no tunnel mpls traffic-eng forwarding-adjacency' 'no tunnel mpls traffic-eng autoroute announce' 'tunnel mpls traffic-eng forwarding-adjacency' 'do show running-config interface Tunnel1' 'no tunnel mpls traffic-eng forwarding-adjacency' 'tunnel mpls traffic-eng autoroute announce' end | grep -E '^%|forwarding' | cut -c1-110
  echo "==== administrative-weight"; IC "$P3" 'interface Ethernet0/2' 'mpls traffic-eng administrative-weight 50' | grep -E '^%'; S "$P3" 'mpls traffic-eng link-management flood' > /dev/null 2>&1; sleep 8
  S "$PE1" 'show isis database verbose P3.00-00' | grep -E 'IS-Extended P4|Admin. Weight' | cut -c1-60; IC "$P3" 'interface Ethernet0/2' 'no mpls traffic-eng administrative-weight' | grep -E '^%'
  echo "==== path-selection・再最適化の周期"; S "$P3" 'configure terminal' 'interface Tunnel1' 'tunnel mpls traffic-eng path-selection metric igp' 'do show running-config interface Tunnel1' 'no tunnel mpls traffic-eng path-selection metric igp' 'exit' 'mpls traffic-eng reoptimize timers frequency 600' 'do show running-config | include reoptimize' 'no mpls traffic-eng reoptimize timers frequency 600' end | grep -E '^%|path-selection|reoptimize timers' | cut -c1-90
  echo "==== FRR の要求"; S "$P3" 'configure terminal' 'interface Tunnel1' 'tunnel mpls traffic-eng fast-reroute node-protect' 'do show running-config interface Tunnel1' 'no tunnel mpls traffic-eng fast-reroute' end | grep -E '^%|fast-reroute' | cut -c1-90
  IC "$P3" 'no interface Tunnel1' 'no ip explicit-path name VIA-P4' | grep -E '^%'
}

v4() {
  H "v4: PLR= P3(IOL)の故障中の FRR の状態とラベル(te1 を P3→P4 の明示経路に固定)"
  XC "$PE1" 'explicit-path name VIA-P3-P4' 'index 10 next-address strict ipv4 unicast 10.0.15.5' 'index 20 next-address strict ipv4 unicast 10.0.56.6' 'index 30 next-address strict ipv4 unicast 10.0.26.2' root \
    'interface tunnel-te1' 'fast-reroute' 'path-option 5 explicit name VIA-P3-P4' 'no path-option 10' | grep -E 'Failed|!!%'
  S "$PE1" 'mpls traffic-eng reoptimize 1' > /dev/null
  IC "$P3" 'ip explicit-path name BK-NHOP-P4 enable' 'next-address 10.0.35.3' 'next-address 10.0.34.4' 'next-address 10.0.46.6' 'exit' \
    'interface Tunnel103' 'ip unnumbered Loopback0' 'tunnel mode mpls traffic-eng' 'tunnel destination 10.255.0.6' 'tunnel mpls traffic-eng path-option 10 explicit name BK-NHOP-P4' 'exit' \
    'interface Ethernet0/2' 'mpls traffic-eng backup-path Tunnel103' | grep -E '^%'
  sleep 25; echo "==== 故障の前"; S "$P3" 'show mpls traffic-eng fast-reroute database' | grep -E 'Tu103|ready|active' | cut -c1-90
  S "$CE1" 'traceroute 172.16.2.1 source 172.16.1.1 probe 1 timeout 1' | grep -E '^ +[0-9]+ ' | cut -c1-80
  IC "$P3" 'interface Ethernet0/2' shutdown > /dev/null
  echo "==== 故障中"; S "$P3" 'show mpls traffic-eng fast-reroute database' | grep -E 'Tu103|ready|active' | cut -c1-90
  S "$CE1" 'traceroute 172.16.2.1 source 172.16.1.1 probe 1 timeout 1' | grep -E '^ +[0-9]+ ' | cut -c1-80
  IC "$P3" 'interface Ethernet0/2' 'no shutdown' > /dev/null
}

v5() {
  H "v5: 色が付いたリンクに、後からアフィニティを入れたトンネルは、再最適化なしで動くか(色は既定のマスクの外の 0x10000)"
  iv() { S "$PE1" 'show mpls traffic-eng tunnels 1 detail' | awk '/Persistent/{exit} 1' | grep -E 'Affinity:|Instance:|Strict,' | head -6 | tr -s ' ' | cut -c1-70 | tr '\n' ';'; echo; }
  XC "$P1" "mpls traffic-eng interface $G/1" 'attribute-flags 0x10000' | grep -E 'Failed|!!%'; sleep 15
  echo "==== 色を付けた後(te1 は上の道のまま)"; iv
  XC "$PE1" 'interface tunnel-te1' 'affinity 0x0 mask 0x10000' | grep -E 'Failed|!!%'
  for t in 3 10 20 40; do sleep $([ $t = 3 ] && echo 3 || echo 10); echo "==== affinity を入れて約 ${t} 秒(再最適化なし)"; iv; done
  XC "$PE1" 'interface tunnel-te1' 'no affinity 0x0 mask 0x10000' | grep -E 'Failed|!!%'
  XC "$P1" "mpls traffic-eng interface $G/1" 'no attribute-flags 0x10000' | grep -E 'Failed|!!%'; sleep 12
  S "$PE1" 'mpls traffic-eng reoptimize 1' > /dev/null; sleep 25; echo "==== 戻した後"; iv
}

v6() {
  H "v6: ほかに道が無い時、FRR 中の LSP はいつまで保たれるか(te1= 明示経路だけ・P1 が PLR・P1→P2 を落として 90 秒見る)"
  XC "$PE1" 'explicit-path name TOP' 'index 10 next-address strict ipv4 unicast 10.0.13.3' 'index 20 next-address strict ipv4 unicast 10.0.34.4' 'index 30 next-address strict ipv4 unicast 10.0.24.2' root \
    'interface tunnel-te1' 'fast-reroute' 'path-option 5 explicit name TOP' 'no path-option 10' | grep -E 'Failed|!!%'
  S "$PE1" 'mpls traffic-eng reoptimize 1' > /dev/null
  XC "$P1" 'explicit-path name BK-NHOP-P2' 'index 10 next-address strict ipv4 unicast 10.0.35.5' 'index 20 next-address strict ipv4 unicast 10.0.56.6' 'index 30 next-address strict ipv4 unicast 10.0.46.4' root \
    'interface tunnel-te102' 'ipv4 unnumbered Loopback0' 'destination 10.255.0.4' 'path-option 10 explicit name BK-NHOP-P2' root \
    "mpls traffic-eng interface $G/1" 'backup-path tunnel-te 102' | grep -E 'Failed|!!%'
  sleep 30; echo "==== 故障の前"; S "$P1" 'show mpls traffic-eng fast-reroute database' | grep -E 'Ready|Active' | cut -c1-90
  S "$PE1" 'show mpls traffic-eng tunnels 1 detail' | grep -E 'Path-invalidation' | cut -c1-100
  XC "$P1" "interface $G/1" shutdown > /dev/null; t0=$(date +%s)
  for i in 1 2 3 4 5 6 7 8 9 10 11 12; do
    o=$(S "$PE1" 'show mpls traffic-eng tunnels 1 detail' | awk '/Persistent/{exit} 1' | grep -m1 -E 'Admin:' | tr -s ' ' | cut -c1-60)
    f=$(S "$P1" 'show mpls traffic-eng fast-reroute database' | grep -cE 'Active')
    p=$(S "$CE1" 'ping 172.16.2.1 source 172.16.1.1 repeat 5 timeout 1' | grep -oE 'Success rate is [0-9]+')
    echo "+$(( $(date +%s)-t0 ))s |$o | P1 Active の行 $f | $p"; sleep 3
  done
  S "$PE1" 'show mpls traffic-eng tunnels 1 detail' | awk '/Persistent/{exit} 1' | grep -E 'Info:|Last Signalled|Path-invalidation' | cut -c1-110
  XC "$P1" "interface $G/1" 'no shutdown' > /dev/null
}

for p in "$@"; do "$p"; done
