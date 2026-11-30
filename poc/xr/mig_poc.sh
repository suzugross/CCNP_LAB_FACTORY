#!/bin/bash
# BL-257 PoC= M16 IPv6 への移行と BGPsec(SPCOR 2.7・1.5.e)。盤面 problems/_POC-XRMIG。
#   H1 ─ CPE1(NAT44)─┐
#            CPE2 ───┤ SW1(100.64.0.0/24・2001:db8:a::/64)
#             V6H ───┤
#             CE6 ───┤
#     CGN1 Gi1 ──────┘  CGN1(Cat8000V)Gi2 ─ PE1(XRd)Gi0/0/0/0
#   PE1 Gi0/0/0/1 X1(65010)・Gi0/0/0/2 X2(65020)・Gi0/0/0/3 SRV(10.0.50.10)。X1 e0/1 ─ X2 e0/1
# 記録= design §34。usage: source poc/xr/env.sh; poc/xr/mig_poc.sh <phase…>   出力は標準出力(呼び出し側で poc/xr/expMIG-<段>.log へ)
cd "$(dirname "$0")/../.."
PID=${PID:-_POC-XRMIG}
M=topologies/_generated/$PID/mgmt_map.yml
ip() { awk -v n="$1:" '$1==n{print $2}' "$M"; }
CGN1=$(ip CGN1) PE1=$(ip PE1) X1=$(ip X1) X2=$(ip X2) CPE1=$(ip CPE1) CPE2=$(ip CPE2) H1=$(ip H1) V6H=$(ip V6H) CE6=$(ip CE6) SRV=$(ip SRV)
S() { local h=$1; shift; .venv/bin/python poc/xr/xrsh.py "$h" 'terminal length 0' "$@" 2>&1; }
L() { .venv/bin/python poc/xr/lxsh.py "$SRV" "$@" 2>&1 | sed "s/$NODE_PASS/***/g"; }
H() { echo; echo "######## $(date +%T) $*"; }
XC() { local h=$1; shift; S "$h" configure "$@" commit 'show configuration failed' end; }   # XR: configure → 行 → commit
IC() { local h=$1; shift; S "$h" 'configure terminal' "$@" end; }                           # IOS: configure terminal → 行 → end

a() {
  H "a: 版・IS-IS・BGP・到達性(土台)"
  S "$PE1" 'show version | include Version' 'show isis adjacency' 'show bgp ipv4 unicast summary' 'show bgp ipv6 unicast summary' 'show route ipv4' 'show route ipv6'
  S "$CGN1" 'show version | include Version|License|Cisco IOS' 'show license summary' 'show ip route' 'show ipv6 route' 'show ip bgp summary'
  S "$X1" 'show ip bgp'
  S "$CPE2" 'ping 10.0.12.1' 'ping 203.0.113.1'
  S "$V6H" 'ping 2001:db8:12::1' 'ping 2001:db8:50::10'
  L "ip -br a; ip r; ip -6 r; dpkg -l stayrtr bind9 | tail -2; dig +short AAAA www.lab.example @127.0.0.1; dig +short A www.lab.example @127.0.0.1"
}

# ---- IPv6 への移行(2.7)----
# ★V6H・CE6 の Et0/0 は IPv4 が無いので day0 の最後に shutdown される(IOL の既知の癖)→ 構築後に no shutdown が要る。
n0() {
  H "n0: 機能の有無(XRd の CGN・IOL の NAT64・IOS XE の DS-Lite の語)"
  echo "==== PE1(XRd)"; XC "$PE1" 'service cgn cgn1' 'service cgv6 cgv6-1'
  echo "==== CE6(IOL)"; IC "$CE6" 'interface Ethernet0/0' 'nat64 enable' 'exit' 'nat64 settings map-t ce' 'nat64 map-t domain 1'
  echo "==== CGN1(8000V)"; S "$CGN1" 'show running-config | include nat' 'show ip nat statistics' 'show nat64 statistics'
}
n1() {
  H "n1: NAT444(家庭の NAT+CGN の既定のモード)"
  IC "$CGN1" 'ip access-list standard SUBSCRIBERS' 'permit 100.64.0.0 0.63.255.255' 'exit' \
     'ip nat pool CGN-POOL 198.51.100.1 198.51.100.14 prefix-length 28' \
     'ip nat inside source list SUBSCRIBERS pool CGN-POOL overload' \
     'interface GigabitEthernet1' 'ip nat inside' 'interface GigabitEthernet2' 'ip nat outside' 'exit' \
     'ip route 198.51.100.0 255.255.255.240 Null0' 'router bgp 65000' 'address-family ipv4' 'network 198.51.100.0 mask 255.255.255.240'
  sleep 20
  S "$X1" 'show ip route 198.51.100.0' 'show ip bgp 198.51.100.0/24'
  S "$H1" 'ping 203.0.113.1 repeat 3'
  S "$CPE2" 'ping 203.0.113.1 repeat 3' 'ping 203.0.113.1 repeat 3 source 100.64.0.12'
  S "$CPE1" 'show ip nat translations'
  S "$CGN1" 'show ip nat translations' 'show ip nat translations verbose' 'show ip nat statistics'
}
n1t() {
  H "n1t: TCP の流れ(H1 と CPE2 から X1 へ telnet・開いたまま表を見る)"
  # telnet は開いたままにする: xrsh は各行の後にプロンプトを待つ= telnet の先の Password: で止まる → 別の接続で表を見る
  ( S "$H1" 'telnet 203.0.113.1' > /dev/null & ) ; ( S "$CPE2" 'telnet 203.0.113.1' > /dev/null & ); sleep 12
  S "$CPE1" 'show ip nat translations'
  S "$CGN1" 'show ip nat translations' 'show ip nat statistics'
  S "$X1" 'show tcp brief all' 'show users'
}
n2() {
  H "n2: CGN のモード・PAP・BPA(8000V で通るか・表の形)"
  S "$CGN1" 'clear ip nat translation *'
  IC "$CGN1" 'ip nat settings mode cgn' 'no ip nat settings support mapping outside' 'ip nat settings pap' 'ip nat settings pap bpa set-size 512 step-size 8'
  S "$CGN1" 'show running-config | include ip nat'
  S "$H1" 'ping 203.0.113.1 repeat 3'
  S "$CPE2" 'ping 203.0.113.1 repeat 3'
  S "$CGN1" 'show ip nat translations' 'show ip nat translations verbose' 'show ip nat bpa' 'show ip nat pool name CGN-POOL' 'show ip nat statistics'
}
n3() {
  H "n3: ステートフル NAT64(NAT44 と同じ IF に入れようとする → 拒否されるか)"
  IC "$CGN1" 'ipv6 access-list NAT64-SRC' 'permit ipv6 2001:db8:a::/64 any' 'exit' \
     'nat64 prefix stateful 2001:db8:64::/96' 'nat64 v4 pool NAT64-POOL 198.51.100.17 198.51.100.30' \
     'nat64 v6v4 list NAT64-SRC pool NAT64-POOL overload' \
     'interface GigabitEthernet1' 'nat64 enable' 'interface GigabitEthernet2' 'nat64 enable' 'exit' \
     'ip route 198.51.100.16 255.255.255.240 Null0' 'router bgp 65000' 'address-family ipv4' 'network 198.51.100.16 mask 255.255.255.240'
  S "$CGN1" 'show running-config interface GigabitEthernet1' 'show running-config interface GigabitEthernet2' 'show nat64 prefix stateful global' 'show nat64 prefix stateful interfaces'
}
n3b() {
  H "n3b: V6H → DNS64 → NAT64 → X1(NAT44 も同じ IF に残したまま= n3a で両方動いた)"
  IC "$X1" 'ipv6 route 2001:db8::/32 2001:db8:101::1'
  S "$V6H" 'ping www.lab.example' 'ping v4only.lab.example' 'ping dual.lab.example' 'show hosts'
  ( S "$V6H" 'telnet www.lab.example' > /dev/null & ); sleep 12
  S "$CGN1" 'show nat64 translations' 'show nat64 translations verbose' 'show nat64 statistics' 'show nat64 timeouts' 'show nat64 prefix stateful static-routes'
  S "$X1" 'show tcp brief' 'show users'
  L "dig AAAA www.lab.example @127.0.0.1 +noall +answer; dig AAAA dual.lab.example @127.0.0.1 +noall +answer; dig AAAA v4only.lab.example @127.0.0.1 +noall +answer"
}

# MAP-T: DMR 2001:db8:46::/64・BMR 2001:db8:100::/56 ⇔ 198.51.100.32/28。共有比 1(PSID 0 ビット)→ EA 4 ビット → 利用者の接頭辞 /60。
#   期待値(RFC 7597 の計算)= 198.51.100.33 → 2001:db8:100:10::/60・CE のアドレス 2001:db8:100:10:0:c633:6421:0。203.0.113.1 → 2001:db8:46:0:cb:71:100:0
n5() {
  H "n5: MAP-T の BR(CGN1)"
  IC "$CGN1" 'nat64 map-t domain 1' 'default-mapping-rule 2001:db8:46::/64' 'basic-mapping-rule' 'ipv6-prefix 2001:db8:100::/56' 'ipv4-prefix 198.51.100.32/28' 'port-parameters share-ratio 1' 'exit' 'exit' \
     'ip route 198.51.100.32 255.255.255.240 Null0' 'ipv6 route 2001:db8:100::/56 2001:db8:a::30' \
     'router bgp 65000' 'address-family ipv4' 'network 198.51.100.32 mask 255.255.255.240'
  S "$CGN1" 'show running-config | section map-t' 'show nat64 map-t domain 1' 'show nat64 statistics | include MAP-T'
}
n6() {
  H "n6: MAP-T の CE(CE6= IOL)。LAN の代わりに Loopback1 192.168.6.1/24"
  IC "$CE6" 'interface Loopback1' 'ip address 192.168.6.1 255.255.255.0' 'exit' \
     'nat64 settings map-t ce' 'nat64 map-t domain 1' 'default-mapping-rule 2001:db8:46::/64' 'basic-mapping-rule' 'ipv6-prefix 2001:db8:100::/56' 'ipv4-prefix 198.51.100.32/28' 'port-parameters share-ratio 1' 'port-set-id 0' 'local-ipv4-prefix 192.168.6.0/24' 'exit' 'exit' \
     'interface Ethernet0/0' 'nat64 enable' 'interface Loopback1' 'nat64 enable'
  S "$CE6" 'show running-config | section map-t|nat64|Loopback1' 'show nat64 map-t domain 1' 'show ipv6 interface brief' 'show ip route'
}

# ---- RPKI(1.5.e の土台)----
# VRP: 203.0.113.0/24 は AS65010(maxLength 24)・192.0.2.0/24 は AS65020(maxLength 25)。198.51.100.0/24 は AS65000。それ以外は NotFound。
r0() {
  H "r0: stayrtr に VRP を渡して起動(RTR 8282/tcp)"
  L "sudo tee /etc/rpki-lab/vrps.json >/dev/null <<'J'
{\"metadata\":{\"buildtime\":\"2026-11-30T00:00:00Z\"},\"roas\":[
 {\"prefix\":\"203.0.113.0/24\",\"maxLength\":24,\"asn\":\"AS65010\"},
 {\"prefix\":\"192.0.2.0/24\",\"maxLength\":25,\"asn\":\"AS65020\"},
 {\"prefix\":\"198.51.100.0/24\",\"maxLength\":24,\"asn\":\"AS65000\"}
]}
J" \
    "sudo pkill stayrtr; true" \
    "sudo bash -c 'setsid nohup stayrtr -cache /etc/rpki-lab/vrps.json -bind :8282 -checktime=false -refresh 30 > /var/log/stayrtr.log 2>&1 < /dev/null &'; sleep 3; ss -ltnp | grep 8282; tail -5 /var/log/stayrtr.log"
}

r1() {
  H "r1: 試験の経路(X2= AS 65020 が出す)。VRP= 203.0.113.0/24 AS65010 max 24・192.0.2.0/24 AS65020 max 25"
  #  192.0.2.0/24(Valid)・192.0.2.128/25(Valid= max 25 以内)・192.0.2.192/26(Invalid= 長すぎる)
  #  203.0.113.0/24(Invalid= 他人の接頭辞)・203.0.113.128/25(Invalid= 長い接頭辞の乗っ取り)・10.99.0.0/16(NotFound)
  IC "$X2" 'ip route 192.0.2.128 255.255.255.128 Null0' 'ip route 192.0.2.192 255.255.255.192 Null0' 'ip route 203.0.113.0 255.255.255.0 Null0' \
     'ip route 203.0.113.128 255.255.255.128 Null0' 'ip route 10.99.0.0 255.255.0.0 Null0' \
     'router bgp 65020' 'address-family ipv4' 'network 192.0.2.128 mask 255.255.255.128' 'network 192.0.2.192 mask 255.255.255.192' \
     'network 203.0.113.0' 'network 203.0.113.128 mask 255.255.255.128' 'network 10.99.0.0 mask 255.255.0.0'
  sleep 20
  S "$PE1" 'show bgp ipv4 unicast' 'show route ipv4 203.0.113.129'
}
r2() {
  H "r2: XR(PE1)にキャッシュを設定(検証はまだ有効にしない)"
  XC "$PE1" 'router bgp 65000' 'rpki server 10.0.50.10' 'transport tcp port 8282' 'refresh-time 30'
  sleep 20
  S "$PE1" 'show bgp rpki server summary' 'show bgp rpki server 10.0.50.10' 'show bgp rpki table ipv4' 'show bgp ipv4 unicast' 'show bgp ipv4 unicast 203.0.113.128/25' 'show running-config router bgp'
}
r3() {
  H "r3: XR で検証を有効に(既定の最良経路の扱い)"
  XC "$PE1" 'router bgp 65000' 'address-family ipv4 unicast' 'bgp origin-as validation enable'
  sleep 15
  S "$PE1" 'show bgp ipv4 unicast' 'show bgp ipv4 unicast 203.0.113.0/24' 'show bgp ipv4 unicast 203.0.113.128/25' 'show bgp ipv4 unicast 192.0.2.192/26' 'show bgp origin-as validity' 'show route ipv4 203.0.113.129'
}
r4() {
  H "r4: XR で use validity(Invalid を最良経路から外す)→ allow invalid"
  XC "$PE1" 'router bgp 65000' 'address-family ipv4 unicast' 'bgp bestpath origin-as use validity'
  sleep 15
  S "$PE1" 'show bgp ipv4 unicast' 'show bgp ipv4 unicast 203.0.113.0/24' 'show bgp ipv4 unicast 203.0.113.128/25' 'show route ipv4 203.0.113.129'
  XC "$PE1" 'router bgp 65000' 'address-family ipv4 unicast' 'bgp bestpath origin-as allow invalid'
  sleep 15
  S "$PE1" 'show bgp ipv4 unicast' 'show bgp ipv4 unicast 203.0.113.128/25'
  XC "$PE1" 'router bgp 65000' 'address-family ipv4 unicast' 'no bgp bestpath origin-as allow invalid'
}
r4b() {
  H "r4b: 正しい経路の AS パスが長い時(X1 が PE1 へ 3 回プリペンド)。既定・use validity・allow invalid で 203.0.113.0/24 の最良経路"
  IC "$X1" 'route-map PREPEND permit 10' 'set as-path prepend 65010 65010 65010' 'exit' 'router bgp 65010' 'address-family ipv4' 'neighbor 10.0.101.1 route-map PREPEND out'
  S "$X1" 'clear ip bgp 10.0.101.1 soft out'; sleep 20
  echo "==== use validity(r4 の後の状態)"; S "$PE1" 'show bgp ipv4 unicast 203.0.113.0/24' | grep -E 'Paths|^  [0-9]|best|validity'
  XC "$PE1" 'router bgp 65000' 'address-family ipv4 unicast' 'bgp bestpath origin-as allow invalid'; sleep 10
  echo "==== use validity+allow invalid"; S "$PE1" 'show bgp ipv4 unicast 203.0.113.0/24' | grep -E 'Paths|^  [0-9]|best|validity'
  XC "$PE1" 'router bgp 65000' 'address-family ipv4 unicast' 'no bgp bestpath origin-as allow invalid' 'no bgp bestpath origin-as use validity'; sleep 10
  echo "==== 既定(validity を最良経路に使わない)"; S "$PE1" 'show bgp ipv4 unicast 203.0.113.0/24' | grep -E 'Paths|^  [0-9]|best|validity'
  XC "$PE1" 'router bgp 65000' 'address-family ipv4 unicast' 'bgp bestpath origin-as use validity'
  IC "$X1" 'router bgp 65010' 'address-family ipv4' 'no neighbor 10.0.101.1 route-map PREPEND out'
  S "$X1" 'clear ip bgp 10.0.101.1 soft out'
}
r5() {
  H "r5: XR の RPL で Invalid を落とす(受信の方針)"
  XC "$PE1" 'route-policy RPKI-IN' '  if validation-state is invalid then' '    drop' '  endif' '  pass' 'end-policy' \
     'router bgp 65000' 'neighbor 10.0.102.2' 'address-family ipv4 unicast' 'route-policy RPKI-IN in'
  sleep 20
  S "$PE1" 'show bgp ipv4 unicast' 'show bgp ipv4 unicast neighbors 10.0.102.2 routes' 'show bgp ipv4 unicast 203.0.113.128/25'
}
r6() {
  H "r6: iBGP への状態の伝達(XR の signal ibgp → CGN1 の announce rpki state)"
  XC "$PE1" 'router bgp 65000' 'neighbor 10.0.102.2' 'address-family ipv4 unicast' 'route-policy PASS in' 'exit' 'exit' 'exit' 'bgp origin-as validation signal ibgp'
  sleep 15
  S "$CGN1" 'show ip bgp' 'show ip bgp 203.0.113.128/25' 'show ip bgp 192.0.2.0/24'
  IC "$CGN1" 'router bgp 65000' 'address-family ipv4' 'neighbor 10.255.0.1 send-community extended' 'neighbor 10.255.0.1 announce rpki state'
  S "$CGN1" 'clear ip bgp 10.255.0.1 soft in'; sleep 15
  S "$CGN1" 'show ip bgp' 'show ip bgp 203.0.113.128/25' 'show ip bgp 192.0.2.0/24' 'show ip bgp 10.99.0.0/16'
}
r7() {
  H "r7: IOS XE(X1)で検証(eBGP で X2 から受ける)。既定で Invalid が最良経路になるか"
  IC "$X1" 'ip route 10.0.50.0 255.255.255.0 10.0.101.1' 'router bgp 65010' 'bgp rpki server tcp 10.0.50.10 port 8282 refresh 60'
  sleep 25
  S "$X1" 'show ip bgp rpki servers' 'show ip bgp rpki table' 'show ip bgp' 'show ip bgp 203.0.113.128/25' 'show ip bgp 192.0.2.192/26' 'show ip route 203.0.113.129'
  IC "$X1" 'router bgp 65010' 'bgp bestpath prefix-validate allow-invalid'
  sleep 15
  S "$X1" 'show ip bgp' 'show ip bgp 203.0.113.128/25'
  IC "$X1" 'router bgp 65010' 'no bgp bestpath prefix-validate allow-invalid'
}
r8() {
  H "r8: キャッシュが落ちた時(stayrtr を止めて、XR と IOS XE の VRP と状態の変わり方を時間で追う)"
  L "sudo pkill stayrtr; date +%T"
  T0=$(date +%s)
  for t in 5 40 75 110 200 320; do
    while [ $(( $(date +%s) - T0 )) -lt $t ]; do sleep 1; done
    echo "==== 停止から $(( $(date +%s) - T0 )) 秒"
    S "$PE1" 'show bgp rpki server summary' 'show bgp ipv4 unicast 192.0.2.192/26' | grep -E 'ESTAB|CONNECT|IDLE|NONE|TCP:|Paths|validity'
    S "$X1" 'show ip bgp rpki servers' 'show ip bgp rpki table' 'show ip bgp 192.0.2.192/26' | grep -E 'state is|Prefixes|entries|Paths|RPKI State|best'
  done
  L "sudo bash -c 'setsid nohup stayrtr -cache /etc/rpki-lab/vrps.json -bind :8282 -checktime=false -refresh 30 > /var/log/stayrtr.log 2>&1 < /dev/null &'; sleep 2; ss -ltn | grep 8282"
}
r10() {
  H "r10: IPv6 の ROV と、ルータの静的 ROA(rpki route)。X1 が 2001:db8:f00::/48・X2 が乗っ取りの 2001:db8:f00:8000::/49"
  L "sudo python3 - <<'PY'
import json; p='/etc/rpki-lab/vrps.json'; d=json.load(open(p))
d['roas']=[r for r in d['roas'] if ':' not in r['prefix']]+[{'prefix':'2001:db8:f00::/48','maxLength':48,'asn':'AS65010'}]
json.dump(d,open(p,'w'))
PY
cat /etc/rpki-lab/vrps.json"
  IC "$X1" 'interface Loopback11' 'ipv6 address 2001:db8:f00::1/64' 'interface Loopback12' 'ipv6 address 2001:db8:f00:8000::1/64' 'exit' \
     'ipv6 route 2001:db8:f00::/48 Null0' 'router bgp 65010' 'neighbor 2001:db8:101::1 remote-as 65000' 'address-family ipv6' 'network 2001:db8:f00::/48' 'neighbor 2001:db8:101::1 activate'
  IC "$X2" 'ipv6 route 2001:db8:f00:8000::/49 Null0' 'router bgp 65020' 'neighbor 2001:db8:102::1 remote-as 65000' 'address-family ipv6' 'network 2001:db8:f00:8000::/49' 'neighbor 2001:db8:102::1 activate'
  XC "$PE1" 'router bgp 65000' 'address-family ipv6 unicast' 'bgp origin-as validation enable' 'exit' \
     'neighbor 2001:db8:101::2' 'remote-as 65010' 'address-family ipv6 unicast' 'route-policy PASS in' 'route-policy PASS out' 'exit' 'exit' \
     'neighbor 2001:db8:102::2' 'remote-as 65020' 'address-family ipv6 unicast' 'route-policy PASS in' 'route-policy PASS out'
  sleep 40
  echo "==== validation enable だけ(use validity なし)"
  S "$PE1" 'show bgp rpki table ipv6' 'show bgp ipv6 unicast origin-as validity' 'show bgp ipv6 unicast 2001:db8:f00:8000::/49' 'ping 2001:db8:f00:8000::1 repeat 3'
  XC "$PE1" 'router bgp 65000' 'address-family ipv6 unicast' 'bgp bestpath origin-as use validity'; sleep 15
  echo "==== use validity"
  S "$PE1" 'show bgp ipv6 unicast 2001:db8:f00:8000::/49' 'ping 2001:db8:f00:8000::1 repeat 3'
  XC "$PE1" 'router bgp 65000' 'rpki route 2001:db8:f00:8000::/49 max 49 origin 65020'; sleep 15
  echo "==== 静的 ROA(rpki route)を足した後"
  S "$PE1" 'show running-config router bgp' 'show bgp rpki table ipv6' 'show bgp ipv6 unicast 2001:db8:f00:8000::/49' 'ping 2001:db8:f00:8000::1 repeat 3' 'show bgp origin-as validity ipv6 unicast'
}
r9() {
  H "r9: BGPsec の語(XR・IOS XE の CLI にあるか)"
  XC "$PE1" 'router bgp 65000' 'bgpsec' 'bgp bgpsec'
  IC "$X1" 'router bgp 65010' 'bgpsec' 'bgp bgpsec'
}

for p in "$@"; do "$p"; done
