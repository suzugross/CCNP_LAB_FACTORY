#!/bin/bash
# BL-299 PoC(続き): SRVCE を MAP-E の CE にする(Linux の ip6tnl = IPv4 in IPv6 のトンネル)。mapt_ce.sh up の後で使う(netns と NAPT44 はそのまま)。
#   CE の MAP アドレス(2001:db8:100:1f:0:c633:6421:f)を ens3 に付け、BR のアドレスへトンネルを張る。IPv4 の外向きはトンネルへ。
# usage: mape_ce.sh up <BR の IPv6 アドレス> | down
set -x
MAPADDR=2001:db8:100:1f:0:c633:6421:f
X() { ip netns exec xlat "$@"; }
case "$1" in
up)
  X jool_mapt instance remove CE 2>/dev/null
  X ip -6 addr add $MAPADDR/128 dev ens3 nodad
  X ip -6 tunnel add mape mode ipip6 local $MAPADDR remote "$2" dev ens3 encaplimit none
  X ip link set mape up
  X ip route add 10.0.101.0/24 dev mape
  X ip -d link show mape; X ip -6 tunnel show; X ip route
  ;;
down)
  X ip link del mape
  X ip -6 addr del $MAPADDR/128 dev ens3
  ;;
esac
