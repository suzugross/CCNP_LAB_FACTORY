#!/usr/bin/env python3
"""BL-299 XRT-19 v3: M16 のページの CE6 の記述を Linux の CE に書き換える(差し替えの時に 1 回だけ流す)。
出力の例は poc/xr/expXRT19v3-page.log(読み物の値で数えた CE6 の `sudo mapce count`)の逐語。
usage: python3 poc/xr/xrt19v3_pages.py(リポの根で)。置き換えは各 1 か所だけ当たることを確かめる。"""

CNT_2000 = """       0  TCP SYN to 2001:db8:200:2b:0:c633:6465:3 (this CE)
       0  UDP to 2001:db8:200:2b:0:c633:6465:3 (this CE)
       0  other packets to 2001:db8:200:2b:0:c633:6465:3 (this CE)
       0  the rest of 2001:db8:200::/57 (other customer edges)
       3  TCP SYN to 2001:db8:100:1f:0:c633:6421:f (the CE of the reading)
       0  the rest of 2001:db8:100::/56"""
CNT_1088 = """       0  TCP SYN to 2001:db8:200:2b:0:c633:6465:3 (this CE)
       0  UDP to 2001:db8:200:2b:0:c633:6465:3 (this CE)
       0  other packets to 2001:db8:200:2b:0:c633:6465:3 (this CE)
       0  the rest of 2001:db8:200::/57 (other customer edges)
       0  TCP SYN to 2001:db8:100:1f:0:c633:6421:f (the CE of the reading)
       3  the rest of 2001:db8:100::/56"""

OLD_2000 = """IPv6 access list MAP-COUNT
    permit tcp any host 2001:DB8:100:1F:0:C633:6421:F (3 matches) sequence 10
    permit udp any host 2001:DB8:100:1F:0:C633:6421:F sequence 20
    permit ipv6 any 2001:DB8:100::/56 sequence 30
    permit ipv6 any any (1 match) sequence 40"""
OLD_1088 = """IPv6 access list MAP-COUNT
    permit tcp any host 2001:DB8:100:1F:0:C633:6421:F sequence 10
    permit udp any host 2001:DB8:100:1F:0:C633:6421:F sequence 20
    permit ipv6 any 2001:DB8:100::/56 (3 matches) sequence 30
    permit ipv6 any any (3 matches) sequence 40"""


def edit(path, pairs):
    t = open(path, encoding="utf-8").read()
    for old, new in pairs:
        c = t.count(old)
        assert c == 1, (path, c, old[:90])
        t = t.replace(old, new)
    open(path, "w", encoding="utf-8").write(t)
    print("ok", path)


edit("courses/xr/en/h00-m16-map.md", [
    ("IOS XE 17.15 (IOL) on X1, X2, CPE1, CPE2, H1, V6H and CE6,\nand Ubuntu 24.04 on SRV. CE6 stands in for a MAP customer edge: it only counts packets.",
     "IOS XE 17.15 (IOL) on X1, X2, CPE1, CPE2, H1 and V6H,\nand Ubuntu 24.04 on SRV and CE6. CE6 is a MAP-T customer edge (Jool 4.2.0-rc3), with a PC in the home behind it."),
])
edit("courses/xr/ja/h00-m16-map.md", [
    ("X1、X2、CPE1、CPE2、H1、V6H、CE6 が IOS XE 17.15(IOL)、\nSRV が Ubuntu 24.04 です。CE6 は MAP の CE の代わりに置いた装置で、パケットを数えるだけです。",
     "X1、X2、CPE1、CPE2、H1、V6H が IOS XE 17.15(IOL)、\nSRV と CE6 が Ubuntu 24.04 です。CE6 は MAP-T のカスタマー エッジ(Jool 4.2.0-rc3)で、後ろに家の PC があります。"),
])

edit("courses/xr/en/h4-m16-map-t.md", [
    ("The last two rows belong to this board, where CE6 stands in for every customer edge. They appear only in section 3.",
     "The last two rows belong to this board, where everything for the customer edges of this page arrives at CE6. They appear only in section 3."),
    ("On this board CE6 stands in for all 256 customer edges, so the whole\n/56 points to CE6's address, 2001:db8:b::30.",
     "On this board the whole /56 points to CE6's address,\n2001:db8:b::30, so whatever is sent to any of the 256 customer edges arrives at CE6."),
    ("""The border relay can count, but it does not show where a packet landed. CE6 counts arrivals with an access list that names
the computed address exactly; this is the list for the values of this page.

:::config CE6 — a counter for each kind of arrival
ipv6 access-list MAP-COUNT
 permit tcp any host 2001:db8:100:1f:0:c633:6421:f    ## TCP to the MAP address of the CE: .33, PSID 15
 permit udp any host 2001:db8:100:1f:0:c633:6421:f    ## The same for UDP
 permit ipv6 any 2001:db8:100::/56                    ## Anything else in the domain's prefix
 permit ipv6 any any                                  ## Everything else on the segment
interface Ethernet0/0
 ipv6 traffic-filter MAP-COUNT in                     ## Counts what comes in, and drops nothing
:::

Clear the counters and open a TCP connection from X1 to port 2000 of 198.51.100.33. The first entry counts.""",
     """The border relay can count, but it does not show where a packet landed. On this board CE6 is a customer edge on Linux, set up for
the values of task M16-3, and it counts what arrives on its IPv6 interface before it translates anything. `sudo mapce count` shows
the counts; the last two lines are for the values of this page, whose customer edges are not set up on CE6.

Clear the counters with `sudo mapce clear` and open a TCP connection from X1 to port 2000 of 198.51.100.33. The line for the MAP
address of this page's customer edge counts."""),
    ("```console\n" + OLD_2000 + "\n```", "```console\n" + CNT_2000 + "\n```"),
    ("```console\n" + OLD_1088 + "\n```", "```console\n" + CNT_1088 + "\n```"),
    ("""- **3 matches are one attempt.** Nothing answers, so X1 sends the same SYN again after 2, 6 and 14 seconds. The connection was cut
  after 12 seconds, which leaves 3 packets.
- **The exact entry is the proof.** A match on the first line means that the border relay produced this very address. The /56
  entry only says "somewhere in the domain".
- **The TCP entry matched.**""",
     """- **3 SYNs are one attempt.** Nothing answers, so X1 sends the same SYN again after 2, 6 and 14 seconds. The connection was cut
  after 12 seconds, which leaves 3 packets.
- **The exact line is the proof.** A count on the line of the MAP address means that the border relay produced this very address.
  The /56 line only says "somewhere in the domain".
- **The TCP line counted.**"""),
    ("On this board the border relay is IOS XE on Catalyst 8000V, and the customer side is a counter. No device plays the AFTR.",
     "On this board the border relay is IOS XE on Catalyst 8000V, and the customer edge CE6 is Linux with Jool. No device plays the AFTR."),
    ("result come from the second board.",
     "result come from the second board. In section 3.3, CE6 is Ubuntu 24.04 with Jool 4.2.0-rc3, and the counters are ip6tables rules\nin the raw table, ahead of Jool."),
    ("matches in section 5 were recorded before CE6 had a route for the prefix to Null0.",
     "matches in section 5 were recorded on the board of this unit when CE6 was IOS XE (IOL), before it had a route for the prefix to Null0."),
    ("the customer edge of the third board is Linux for that reason.",
     "the customer edge of the third board, and CE6 on the board of this unit, are Linux for that reason."),
])

edit("courses/xr/ja/h4-m16-map-t.md", [
    ("最後の 2 行はこの盤面のもので、この盤面では CE6 がすべてのカスタマー エッジの代わりを務めます。出てくるのは 3 章だけです。",
     "最後の 2 行はこの盤面のもので、この盤面では、このページのカスタマー エッジ宛てのものはすべて CE6 に届きます。出てくるのは 3 章だけです。"),
    ("この盤面では CE6 が 256 台のカスタマー エッジすべての代わりを務めるので、\n/56 の全体を CE6 のアドレス 2001:db8:b::30 へ向けています。",
     "この盤面では /56 の全体を CE6 のアドレス\n2001:db8:b::30 へ向けていて、256 台のどのカスタマー エッジ宛てのものも CE6 に届きます。"),
    ("""ボーダー リレーは数えられますが、パケットがどこへ着いたかは表示しません。この盤面の CE6 は、計算したアドレスをそのまま指定したアクセス リストで、
届いたパケットを数えます。ここでは、このページの値の場合のリストを示します。

:::config CE6 — 届いた種類ごとのカウンタ
ipv6 access-list MAP-COUNT
 permit tcp any host 2001:db8:100:1f:0:c633:6421:f    ## CE の MAP アドレス(.33・PSID 15)への TCP
 permit udp any host 2001:db8:100:1f:0:c633:6421:f    ## 同じく UDP
 permit ipv6 any 2001:db8:100::/56                    ## ドメインのプレフィックスのうち、それ以外
 permit ipv6 any any                                  ## セグメントのその他すべて
interface Ethernet0/0
 ipv6 traffic-filter MAP-COUNT in                     ## 入ってくるものを数える。何も捨てない
:::

カウンタをクリアして、X1 から 198.51.100.33 のポート 2000 へ TCP 接続を開きます。最初のエントリが数えます。""",
     """ボーダー リレーは数えられますが、パケットがどこへ着いたかは表示しません。この盤面の CE6 は Linux のカスタマー エッジで、課題 M16-3 の値で
設定してあり、何かを変換する前に、IPv6 インターフェイスに届いたものを数えます。数は `sudo mapce count` で見ます。最後の 2 行がこのページの値の
ためのもので、このページのカスタマー エッジは CE6 に設定していません。

`sudo mapce clear` でカウンタをクリアして、X1 から 198.51.100.33 のポート 2000 へ TCP 接続を開きます。このページのカスタマー エッジの
MAP アドレスの行が数えます。"""),
    ("```console\n" + OLD_2000 + "\n```", "```console\n" + CNT_2000 + "\n```"),
    ("```console\n" + OLD_1088 + "\n```", "```console\n" + CNT_1088 + "\n```"),
    ("""- **3 つの一致は 1 回の試みです。** 答える相手がいないので、X1 は同じ SYN を 2 秒、6 秒、14 秒後に送り直します。接続は 12 秒で切ったので、
  パケットは 3 つです。
- **そのアドレスのエントリが証拠です。** 1 行目の一致は、ボーダー リレーがまさにこのアドレスを作ったことを意味します。/56 のエントリが言えるのは
  「ドメインのどこか」までです。
- **TCP のエントリに一致しました。**""",
     """- **3 つの SYN は 1 回の試みです。** 答える相手がいないので、X1 は同じ SYN を 2 秒、6 秒、14 秒後に送り直します。接続は 12 秒で切ったので、
  パケットは 3 つです。
- **そのアドレスの行が証拠です。** MAP アドレスの行の数は、ボーダー リレーがまさにこのアドレスを作ったことを意味します。/56 の行が言えるのは
  「ドメインのどこか」までです。
- **TCP の行が数えました。**"""),
    ("この盤面のボーダー リレーは Catalyst 8000V の IOS XE で、加入者の側はカウンタです。AFTR の役の機器はありません。",
     "この盤面のボーダー リレーは Catalyst 8000V の IOS XE で、カスタマー エッジの CE6 は Jool の Linux です。AFTR の役の機器はありません。"),
    ("ただし共有比 1 の出力、Null0 の経路、BGP の結果は、もう 1 つの盤面のものです。",
     "ただし共有比 1 の出力、Null0 の経路、BGP の結果は、もう 1 つの盤面のものです。3.3 節の CE6 は Ubuntu 24.04 の上の Jool 4.2.0-rc3 で、\nカウンタは、Jool より先に働く raw テーブルの ip6tables の規則です。"),
    ("CE6 がこのプレフィックスの Null0 への経路を持つ前の記録です。",
     "この単元の盤面の CE6 が IOS XE(IOL)だった時の、このプレフィックスの Null0 への経路を持つ前の記録です。"),
    ("3 つ目の盤面のカスタマー エッジが Linux なのは、そのためです。",
     "3 つ目の盤面のカスタマー エッジと、この単元の盤面の CE6 が Linux なのは、そのためです。"),
])
