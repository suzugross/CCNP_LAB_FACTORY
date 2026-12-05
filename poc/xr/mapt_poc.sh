#!/bin/bash
# BL-299 PoC= MAP-T を往復とも実機で通す(Linux の CE)。盤面 problems/_POC-XRMAPT。
#   家の PC(netns home 192.168.0.10)─ NAPT(netns napt)─ Jool の CE(netns xlat・ens3 2001:db8:b::30)
#     ─ Gi1 XLAT1(8000V の BR)Gi2 ─ X1 10.0.101.2(SSH 22。IOL の HTTP は拒否)
# 値は XRT-19 と h4 と同じ(BMR 2001:db8:100::/56 ↔ 198.51.100.32/28・共有比 16・DMR 2001:db8:46::/64・CE は 198.51.100.33 の PSID 15)。
# usage: source poc/xr/env.sh; poc/xr/mapt_poc.sh <段…>   出力は標準出力(呼び出し側で poc/xr/expMAPT-<段>.log へ)
cd "$(dirname "$0")/../.."
PID=${PID:-_POC-XRMAPT}
M=topologies/_generated/$PID/mgmt_map.yml
ip() { awk -v n="$1:" '$1==n{print $2}' "$M"; }
XLAT1=$(ip XLAT1) X1=$(ip X1) CE=$(ip SRVCE)
S() { local h=$1; shift; .venv/bin/python poc/xr/xrsh.py "$h" 'terminal length 0' "$@" 2>&1; }
L() { .venv/bin/python poc/xr/lxsh.py "$CE" "$@" 2>&1 | sed "s/$NODE_PASS/***/g"; }
H() { echo; echo "######## $(date +%T) $*"; }
IC() { local h=$1; shift; S "$h" 'configure terminal' "$@" end; }
BRSTAT='show nat64 statistics | include MAP-T|dropped|Stats|GigabitEthernet|translated'
# CE の上で捕獲を始める(netns・IF・名前)/止めて表示する。pcap は poc/xr/expMAPT-<名前>.pcap へ持ち帰る
CAP() { L "sudo rm -f /tmp/$3.pcap; sudo setsid nohup ip netns exec $1 timeout 120 tcpdump -U -ni $2 -w /tmp/$3.pcap >/dev/null 2>&1 < /dev/null &"; }
CAPSHOW() {
  L "sudo pkill -INT tcpdump; sleep 1; true"
  for n in "$@"; do
    echo "---- $n"; L "sudo tcpdump -nr /tmp/$n.pcap -vv 2>/dev/null | grep -v -i -E 'solicitation|advertisement|link-address|^[[:space:]]+0x0000:' | head -60"
    .venv/bin/python - "$CE" "/tmp/$n.pcap" "poc/xr/expMAPT-$n.pcap" <<'PY'
import os, sys, paramiko
c = paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(sys.argv[1], username=os.environ["NODE_USER"], password=os.environ["NODE_PASS"], look_for_keys=False, allow_agent=False)
s = c.open_sftp(); s.get(sys.argv[2], sys.argv[3]); print("[get]", sys.argv[3])
PY
  done
}

a() {
  H "a: 版・土台(アドレス・経路)・Jool が入ったか"
  S "$XLAT1" 'show version | include Version' 'show license summary' 'show ipv6 interface brief' 'show ip interface brief' \
    'ping ipv6 2001:db8:b::30 repeat 3' 'ping 10.0.101.2 repeat 3'
  S "$X1" 'show version | include Version' 'show ip route static' 'show ip http server status | include enabled|port'
  L 'cloud-init status' 'uname -r' 'lsb_release -ds' 'ip -br a' 'ip -6 route' 'tail -5 /var/log/jool-build.log' \
    'modinfo jool_mapt | head -5' 'jool_mapt --version' 'jool_mapt global update bmr --help 2>&1 | head -20'
}

br() {
  H "br: XLAT1 に MAP-T の BR の規則(h4 §3.1 の設定例と同じ行)"
  IC "$XLAT1" 'nat64 map-t domain 1' ' default-mapping-rule 2001:db8:46::/64' ' basic-mapping-rule' \
     '  ipv6-prefix 2001:db8:100::/56' '  ipv4-prefix 198.51.100.32/28' '  port-parameters share-ratio 16' ' exit' 'exit' \
     'interface GigabitEthernet1' ' nat64 enable' 'exit' 'interface GigabitEthernet2' ' nat64 enable' 'exit'
  S "$XLAT1" 'show running-config | section map-t' 'show nat64 map-t domain 1' 'show ip route 198.51.100.33' 'show ipv6 route 2001:db8:100::/56'
}

ce() {
  H "ce: SRVCE を MAP-T の CE に(netns 3 つ・NAPT44 は 198.51.100.33:1984-2047・Jool の CE)"
  L --put poc/xr/mapt_ce.sh:/tmp/mapt_ce.sh 'sudo bash /tmp/mapt_ce.sh up 1984-2047 2>&1'
  L 'sudo ip netns exec xlat ip -br a' 'sudo ip netns exec xlat ip route' 'sudo ip netns exec xlat ip -6 route' \
    'sudo ip netns exec xlat ping -c 2 2001:db8:b::1' 'sudo ip netns exec home ping -c 2 192.168.0.1'
}

# ★表示の絞り込みで `0x0000` を消すと、BR からの戻り(Fragment Header の ID が 0x0000… で始まる)の行まで消える(2026-12-05 に一度取り違えた)。
#   16 進ダンプの行だけを消すこと(行頭の空白＋0x0000:)。
CMLCAP() { .venv/bin/python poc/xr/cml_cap.py "$PID" "$@" 2>&1 | tail -1; }
SHOWPCAP() { echo "---- $1"; tcpdump -nr "poc/xr/expMAPT-$1.pcap" -vv 2>/dev/null | grep -v -i -E "solicitation|advertisement|link-address|^[[:space:]]+0x0000:" | head -60; }

rt() {
  # X1(IOL)の HTTP サーバは素の IPv4 でも接続を拒む(MAP-T と無関係・2026-12-05)→ 宛先は SSH の 22 番(バナーが返る= 両向きにデータが流れる)
  H "rt: 家の PC → X1:22 の往復(捕獲= 家・NAPT の後・IPv6 の区画・XLAT1–X1)"
  S "$XLAT1" 'clear nat64 statistics'
  # IPv6 の区画は CE の中(netns xlat の ens3)で捕る(CML のリンクの捕獲でも同じに写る)。
  # IPv4 の側(XLAT1–X1)は X1 の TCP の表で見る(線の上の形は rt4 で別に捕る)
  CAP home h0 rt-home; CAP napt to_global rt-napt; CAP xlat ens3 rt-v6
  sleep 3
  # 1 本目= 開いたままにする(X1 と NAPT と BR の表を見る)。2 本目= バナーを受け取って閉じる
  L "sudo setsid nohup ip netns exec home timeout 40 nc -p 50000 10.0.101.2 22 >/dev/null 2>&1 < /dev/null &"
  sleep 5
  S "$X1" 'show tcp brief' 'show ssh'
  L 'sudo ip netns exec napt conntrack -L -p tcp 2>/dev/null' 'sudo ip netns exec xlat jool_mapt -i CE stats display 2>&1 | head -40'
  S "$XLAT1" "$BRSTAT" 'show nat64 translations'
  L "sudo ip netns exec home sh -c 'timeout 6 nc -p 50010 10.0.101.2 22 < /dev/null; echo rc=\$?'"
  sleep 12
  S "$XLAT1" "$BRSTAT"
  CAPSHOW rt-home rt-napt rt-v6
}

rt4() {
  H "rt4: 同じ往復の IPv4 の側(XLAT1–X1 の線の上)だけを捕る"
  CMLCAP XLAT1 X1 start 'tcp port 22'
  sleep 3
  L "sudo ip netns exec home sh -c 'timeout 6 nc -p 50060 10.0.101.2 22 < /dev/null; echo rc=\$?'"
  sleep 2; CMLCAP XLAT1 X1 stop poc/xr/expMAPT-rt4-v4.pcap
  SHOWPCAP rt4-v4
}

bad() {
  H "bad: NAPT が自分の範囲の外のポート(5000= PSID 14)を使う → CE の Jool が自分で止める(JSTAT_MAPT_PSID)"
  L 'sudo bash /tmp/mapt_ce.sh snat 5000 2>&1 | tail -2' 'sudo ip netns exec xlat jool_mapt -i CE stats display 2>&1 | grep MAPT'
  S "$XLAT1" 'clear nat64 statistics'
  CAP home h0 bad-home; CAP napt to_global bad-napt; CAP xlat ens3 bad-v6
  sleep 4
  L "sudo ip netns exec home sh -c 'timeout 8 nc -v -p 50020 10.0.101.2 22 < /dev/null; echo rc=\$?'"
  sleep 2
  L 'sudo ip netns exec xlat jool_mapt -i CE stats display 2>&1 | grep MAPT'
  S "$XLAT1" 'show nat64 statistics | include MAP-T|dropped|GigabitEthernet'
  CAPSHOW bad-home bad-napt bad-v6
  L 'sudo bash /tmp/mapt_ce.sh snat 1984-2047 2>&1 | tail -2'
}

brchk() {
  H "brchk: BR の送信元ポートの検査(Jool を通さず scapy で組んだ SYN: 2000= PSID 15 の範囲・5000= PSID 14・1000= 0〜1023)"
  S "$XLAT1" 'clear nat64 statistics' 'show platform hardware qfp active statistics drop | include Nat64'
  # IPv6 の区画は CE の中で捕る。IPv4 の側は BR の数と X1 の表で見る
  CAP xlat ens3 brchk-v6
  sleep 3
  L --put poc/xr/mapt_craft.py:/tmp/mapt_craft.py 'sudo ip netns exec xlat python3 /tmp/mapt_craft.py 2000 5000 1000 2>&1 | grep -v Warning'
  sleep 3
  S "$XLAT1" 'show nat64 statistics | include MAP-T|dropped|GigabitEthernet' 'show platform hardware qfp active statistics drop | include Nat64'
  S "$X1" 'show tcp brief all'
  CAPSHOW brchk-v6
}

rt2000() {
  H "rt2000: NAPT を 198.51.100.33:2000 に固定して 1 往復(h4 の 2.2 の例と同じポート。家 50000 → X1:22)"
  L 'sudo bash /tmp/mapt_ce.sh snat 2000 2>&1 | tail -2'
  S "$XLAT1" 'clear nat64 statistics'
  CAP home h0 rt2000-home; CAP napt to_global rt2000-napt; CAP xlat ens3 rt2000-v6
  CMLCAP XLAT1 X1 start 'tcp port 22'
  sleep 4
  L "sudo setsid nohup ip netns exec home timeout 30 nc -p 50000 10.0.101.2 22 >/dev/null 2>&1 < /dev/null &"
  sleep 5
  S "$X1" 'show tcp brief'
  L 'sudo ip netns exec napt conntrack -L -p tcp 2>/dev/null'
  S "$XLAT1" "$BRSTAT" 'show nat64 translations'
  CAPSHOW rt2000-home rt2000-napt rt2000-v6
  sleep 1; CMLCAP XLAT1 X1 stop poc/xr/expMAPT-rt2000-v4.pcap
  SHOWPCAP rt2000-v4
  L 'sudo bash /tmp/mapt_ce.sh snat 1984-2047 2>&1 | tail -2'
}

for p in "$@"; do "$p"; done
