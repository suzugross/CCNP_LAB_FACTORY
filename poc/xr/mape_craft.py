#!/usr/bin/env python3
"""BL-299 PoC(MAP-E): CE の MAP アドレスから BR へ、IPv4 の SYN を IPv6 で包んで送る(NAPT を通さない)。BR の送信元ポートの検査を見るため。
SRVCE の netns xlat で `python3 mape_craft.py <BR> <送信元ポート> …`。"""
import sys

from scapy.all import IP, IPv6, TCP, send

SRC6 = "2001:db8:100:1f:0:c633:6421:f"   # 198.51.100.33・PSID 15
br = sys.argv[1]
for sport in map(int, sys.argv[2:]):
    send(IPv6(src=SRC6, dst=br, nh=4) / IP(src="198.51.100.33", dst="10.0.101.2", ttl=64) / TCP(sport=sport, dport=22, flags="S", seq=1000 + sport),
         iface="ens3", verbose=0)
    print("sent", SRC6, "->", br, "inner 198.51.100.33", sport, "-> 10.0.101.2 22")
