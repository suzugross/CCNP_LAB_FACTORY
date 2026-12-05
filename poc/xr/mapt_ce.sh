#!/bin/bash
# BL-299 PoC: Ubuntu を MAP-T の CE にする(Jool 4.2.0-rc3)。SRVCE で sudo bash に渡す。
#   netns home (家の PC 192.168.0.10) ─h0/n0─ netns napt (NAPT44: SNAT 198.51.100.33:<範囲>) ─to_global/to_napt─ netns xlat (Jool の CE・ens3)
# Jool は netns xlat に置く(--netfilter は入ってくる IPv4 を全部見に行く= 管理 IF のある既定の netns から離す)。
# usage: mapt_ce.sh up [ポートの範囲 既定 1984-2047] | snat <範囲> | down
set -x
EUP=2001:db8:100:1f::/64          # この CE のエンドユーザ プレフィックス(198.51.100.33・PSID 15)
BMR6=2001:db8:100::/56 BMR4=198.51.100.32/28 EA=8 A=6
DMR=2001:db8:46::/64
X() { ip netns exec "$@"; }

snat() {
  X napt iptables -t nat -F POSTROUTING
  for p in tcp udp; do
    X napt iptables -t nat -A POSTROUTING -s 192.168.0.0/24 -o to_global -p $p -j SNAT --to-source "198.51.100.33:$1"
  done
  X napt iptables -t nat -S POSTROUTING
  X napt conntrack -F 2>/dev/null || true
}

case "$1" in
up)
  modprobe jool_mapt || exit 1
  for n in home napt xlat; do ip netns add $n; X $n ip link set lo up; done
  # 家 ⇔ NAPT
  ip link add h0 netns home type veth peer name n0 netns napt
  X home ip addr add 192.168.0.10/24 dev h0; X home ip link set h0 up; X home ip route add default via 192.168.0.1
  X napt ip addr add 192.168.0.1/24 dev n0; X napt ip link set n0 up
  # NAPT ⇔ 変換(10.0.0.0/24 は CE の中だけ)
  ip link add to_global netns napt type veth peer name to_napt netns xlat
  X napt ip addr add 10.0.0.2/24 dev to_global; X napt ip link set to_global up; X napt ip route add default via 10.0.0.1
  X xlat ip addr add 10.0.0.1/24 dev to_napt; X xlat ip link set to_napt up
  # 加入者の区画 B(IPv6 だけ)を変換の netns へ(移すとアドレスは消える→付け直す)
  ip link set ens3 netns xlat
  X xlat sysctl -qw net.ipv6.conf.ens3.accept_ra=0
  X xlat ip -6 addr add 2001:db8:b::30/64 dev ens3 nodad; X xlat ip link set ens3 up
  X xlat ip -6 route add 2001:db8::/32 via 2001:db8:b::1
  # 区画の他の CE 宛ては捨てる(戻すと BR との間で回る= h4 §5)。自分の /64 は Jool が経路より先に取る
  X xlat ip -6 route add blackhole $BMR6
  X xlat ip route add 198.51.100.33/32 via 10.0.0.2
  # NAPT の表に無い 198.51.100.33 宛て(頼んでいない着信)は NAPT で捨てる。表にあるものは経路より先に宛先が戻る
  X napt ip route add blackhole 198.51.100.32/28
  for n in napt xlat; do X $n sysctl -qw net.ipv4.conf.all.forwarding=1; done
  X xlat sysctl -qw net.ipv6.conf.all.forwarding=1
  snat "${2:-1984-2047}"
  # Jool の CE
  X xlat jool_mapt instance add CE --netfilter --dmr $DMR
  X xlat jool_mapt -i CE global update end-user-ipv6-prefix $EUP
  X xlat jool_mapt -i CE global update bmr $BMR6 $BMR4 $EA $A
  X xlat jool_mapt -i CE global update map-t-type CE
  X xlat jool_mapt -i CE global display
  ;;
snat) snat "$2" ;;
down)
  X xlat jool_mapt instance remove CE
  X xlat ip link set ens3 netns 1
  for n in home napt xlat; do ip netns del $n; done
  netplan apply
  ;;
esac
