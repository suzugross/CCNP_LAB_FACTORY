#!/bin/bash
# BL-300 PoC= MAP-E のラボの下調べ。盤面 problems/_POC-MAPE(CE1・BR1= 8000V、H1・X1= IOL)。
#   ルール 198.51.100.0/24 ↔ 2001:db8:4000::/40・共有比 256・オフセット 4・CE= 198.51.100.200 の PSID 18・BR 2001:db8:ff::1
# usage: source poc/xr/env.sh; poc/xr/mape_lab_poc.sh <段…>   出力は標準出力(呼び出し側で poc/xr/expMAPELAB-<段>.log へ)
cd "$(dirname "$0")/../.."
PID=${PID:-_POC-MAPE}
M=topologies/_generated/$PID/mgmt_map.yml
ip() { awk -v n="$1:" '$1==n{print $2}' "$M"; }
CE1=$(ip CE1) BR1=$(ip BR1) H1=$(ip H1) X1=$(ip X1)
S() { local h=$1; shift; .venv/bin/python poc/xr/xrsh.py "$h" 'terminal length 0' "$@" 2>&1; }
H() { echo; echo "######## $(date +%T) $*"; }
IC() { local h=$1; shift; S "$h" 'configure terminal' "$@" end; }
CMLCAP() { .venv/bin/python poc/xr/cml_cap.py "$PID" "$@" 2>&1 | tail -1; }

a() {
  H "a: 版・土台(IPv6 の ACCESS・インターネット側・家の LAN)"
  S "$CE1" 'show version | include Version' 'ping ipv6 2001:db8:40c8:1200::1 repeat 3' 'ping 192.168.1.10 repeat 3'
  S "$BR1" 'ping 10.0.101.2 repeat 3' 'ping ipv6 2001:db8:f00::1 repeat 3'
  S "$H1" 'ping ipv6 2001:db8:f00::1 repeat 3'
}

br() {
  H "br: BR1 を MAP-E の BR に(v6プラスに寄せた値)"
  IC "$BR1" 'nat64 settings map-e br' 'nat64 map-e domain 1' ' border-relay-address 2001:db8:ff::1' ' basic-mapping-rule' \
     '  ipv6-prefix 2001:db8:4000::/40' '  ipv4-prefix 198.51.100.0/24' '  port-parameters share-ratio 256 port-offset-bits 4' ' exit' 'exit' \
     'interface GigabitEthernet1' ' nat64 enable' 'exit' 'interface GigabitEthernet2' ' nat64 enable' 'exit'
  S "$BR1" 'show running-config | section map-e' 'show nat64 map-e domain 1' 'show ip route 198.51.100.200' 'show ipv6 route 2001:db8:ff::1'
}

ce() {
  H "ce: CE1 をガイドの例の形で MAP-E の CE に(NAT44 は inside/outside を付けない形から)"
  IC "$CE1" 'ip access-list standard HOME' ' permit 192.168.1.0 0.0.0.255' 'exit' \
     'ip nat pool MAPE 198.51.100.200 198.51.100.200 netmask 255.255.255.0' 'ip nat inside source list HOME pool MAPE overload' \
     'nat64 settings map-e ce' 'nat64 settings fragmentation header disable' \
     'nat64 map-e domain 1' ' border-relay-address 2001:db8:ff::1' ' basic-mapping-rule' \
     '  ipv6-prefix 2001:db8:4000::/40' '  ipv4-prefix 198.51.100.0/24' '  port-parameters share-ratio 256 port-offset-bits 4' \
     '  port-set-id 18' '  local-ipv4-prefix 192.168.1.0/24' ' exit' 'exit' \
     'nat64 route 0.0.0.0/0 GigabitEthernet1' \
     'interface GigabitEthernet1' ' nat64 enable' 'exit' 'interface GigabitEthernet2' ' nat64 enable' 'exit'
  S "$CE1" 'show running-config | section map-e|nat64|ip nat' 'show nat64 map-e domain 1' 'show nat64 settings' 'show ip route' 'show ipv6 route'
}

rt() {
  H "rt: H1 → X1(203.0.113.1:22)。X1 から見た送信元・CE1 の NAT の表・CE1–BR1 の線の上"
  S "$BR1" 'clear nat64 statistics'; S "$CE1" 'clear nat64 statistics' 'clear ip nat translation *'
  CMLCAP CE1 BR1 start
  sleep 3
  ( S "$H1" 'telnet 203.0.113.1 22' > /dev/null & ); sleep 8
  S "$X1" 'show tcp brief all'
  S "$CE1" 'show ip nat translations' 'show ip nat statistics' 'show nat64 statistics | include MAP-E|dropped|Gigabit'
  S "$BR1" 'show nat64 statistics | include MAP-E|dropped|Gigabit' 'show nat64 translations'
  S "$H1" 'ping ipv6 2001:db8:f00::1 repeat 2'
  sleep 2; CMLCAP CE1 BR1 stop poc/xr/expMAPELAB-rt.pcap
  tcpdump -nr poc/xr/expMAPELAB-rt.pcap -v 2>/dev/null | grep -v -i -E "solicitation|advertisement|link-address|^[[:space:]]+0x0000:" | head -40
}

for p in "$@"; do "$p"; done
