#!/usr/bin/env python3
"""BL-299 PoC: CE の MAP アドレスから X1 宛ての TCP SYN を Jool を通さずに組んで送る(BR の送信元ポートの検査を見るため)。
SRVCE の netns xlat で `python3 mapt_craft.py <送信元ポート> …`。CE の Jool は範囲外のポートを自分で止める(JSTAT_MAPT_PSID)ので、
BR の検査はこの手でしか確かめられない。"""
import sys

from scapy.all import IPv6, TCP, send

SRC = "2001:db8:100:1f:0:c633:6421:f"   # 198.51.100.33・PSID 15 の CE の MAP アドレス
DST = "2001:db8:46:0:a:65:200:0"        # 10.0.101.2(X1)を DMR の /64 に埋めた形
for sport in map(int, sys.argv[1:]):
    send(IPv6(src=SRC, dst=DST, hlim=64) / TCP(sport=sport, dport=22, flags="S", seq=1000 + sport), iface="ens3", verbose=0)
    print("sent", SRC, sport, "->", DST, 22)
