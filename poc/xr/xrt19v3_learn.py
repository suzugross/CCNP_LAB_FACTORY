#!/usr/bin/env python3
"""BL-299 XRT-19 v3: learn.yml の CE6 の行を Linux の CE(`sudo mapce …`)に書き換える。出力の例は poc/xr/expXRT19v3-solved.log の逐語。
usage: python3 poc/xr/xrt19v3_learn.py problems/<ID>/learn.yml(置き換えは各 1 か所だけ当たることを確かめる)。"""
import sys

P = sys.argv[1]
t = open(P, encoding="utf-8").read()


def rep(old, new):
    global t
    c = t.count(old)
    assert c == 1, (c, old[:90])
    t = t.replace(old, new)


t = t.replace("出力の例は実機の記録(poc/xr/expXRT19-solved.log)から逐語で抜いた。",
              "出力の例は実機の記録(poc/xr/expXRT19-solved.log。CE6 は v3 の poc/xr/expXRT19v3-solved.log)から逐語で抜いた。", 1)

# M16-2 の負の確認
rep("`ping 2001:db8:64::cb00:7101 repeat 5` on CE6: `Success rate is 0 percent` (its traffic is not translated).",
    "On CE6, `sudo mapce wan ping -c 5 2001:db8:64::cb00:7101`: `100% packet loss` (its traffic is not translated).")
rep("CE6 で `ping 2001:db8:64::cb00:7101 repeat 5`。`Success rate is 0 percent`(CE6 のトラフィックは変換されません)。",
    "CE6 で `sudo mapce wan ping -c 5 2001:db8:64::cb00:7101`。`100% packet loss`(CE6 のトラフィックは変換されません)。")

# M16-3(en)
rep("""        **2. Send and count** (X1, CE6)

        - On CE6, `clear ipv6 access-list MAP-COUNT`. On X1, `telnet 198.51.100.101 5510`. `show ipv6 access-list MAP-COUNT` on CE6: the first entry has matches (the TCP packets arrived at the MAP address of the CE on CE6). The last octet group of that address is the PSID 3, and 5510 is inside the port set of PSID 3. Example (excerpt):

        ```
            permit tcp any host 2001:DB8:200:2B:0:C633:6465:3 (3 matches) sequence 1
            permit udp any host 2001:DB8:200:2B:0:C633:6465:3 sequence 2
            permit ipv6 any 2001:DB8:200::/57 sequence 3
        ```

        - Clear again and try port 6000 (PSID 6): now the third entry has matches and the first has none.

        **3. Look where it arrives** (CE6)

        - The same access list is on the interface where the packets arrive. The first entry names the exact address, so a match is the proof.
""", """        **2. Send and count** (CE6, X1)

        - On CE6, `sudo mapce pc nc -v 203.0.113.1 22`: the PC in the home connects, and the SSH banner of X1 comes back through the customer edge and the border relay. Ctrl-C closes it. Example:

        ```
        Connection to 203.0.113.1 22 port [tcp/ssh] succeeded!
        SSH-2.0-Cisco-1.25
        ```

        - On CE6, `sudo mapce clear`. On X1, `telnet 198.51.100.101 5510`. `sudo mapce count` on CE6: the first line counts (the SYNs arrived at the MAP address of the CE on CE6). The last group of that address is the PSID 3, and 5510 is inside the port set of PSID 3. Example (excerpt):

        ```
               3  TCP SYN to 2001:db8:200:2b:0:c633:6465:3 (this CE)
               0  UDP to 2001:db8:200:2b:0:c633:6465:3 (this CE)
               0  the rest of 2001:db8:200::/57 (other customer edges)
        ```

        - Clear again and try port 6000 (PSID 6): now the line for the rest of 2001:db8:200::/57 counts, and the first line stays at 0.

        **3. Look where it arrives** (X1, CE6)

        - Keep a connection from the PC open in the background (`sudo mapce pc nc 203.0.113.1 22 < /dev/null &` on CE6) and run `show tcp brief all` on X1. The line in ESTAB has the foreign address 198.51.100.101 with a port from 1408 to 1535; the address of the PC, 192.168.6.10, does not leave the home. `sudo mapce napt` on CE6 shows the pair. Example (excerpt):

        ```
        736285EABF40  203.0.113.1.22             198.51.100.101.1440         ESTAB
        ```

        ```
        tcp      6 431993 ESTABLISHED src=192.168.6.10 dst=203.0.113.1 sport=50050 dport=22 src=203.0.113.1 dst=198.51.100.101 sport=22 dport=1440 [ASSURED] mark=0 use=1
        ```

        - `sudo mapce count` counts the packets as they arrive on the IPv6 interface of CE6, before the customer edge translates them. The first line names the exact address, so a count there is the proof.
""")

# M16-3(ja)
rep("""        **2. 流して数える**(X1、CE6)

        - CE6 で `clear ipv6 access-list MAP-COUNT`。X1 で `telnet 198.51.100.101 5510`。CE6 の `show ipv6 access-list MAP-COUNT` で、最初のエントリに一致が出ます(TCP パケットが、CE6 の MAP アドレスに届きました)。そのアドレスの最後の部分が PSID 3 で、ポート 5510 は PSID 3 のポート セットに入っています。例(抜粋):

        ```
            permit tcp any host 2001:DB8:200:2B:0:C633:6465:3 (3 matches) sequence 1
            permit udp any host 2001:DB8:200:2B:0:C633:6465:3 sequence 2
            permit ipv6 any 2001:DB8:200::/57 sequence 3
        ```

        - もう一度クリアして、ポート 6000(PSID 6)を試します。今度は 3 つ目のエントリに一致が出て、最初のエントリには出ません。

        **3. 届いた先**(CE6)

        - 同じアクセス リストは、パケットが届くインターフェイスに付いています。最初のエントリはアドレスそのものを指定しているので、一致が証拠です。
""", """        **2. 流して数える**(CE6、X1)

        - CE6 で `sudo mapce pc nc -v 203.0.113.1 22`。家の PC が接続し、X1 の SSH のバナーが、カスタマー エッジとボーダー リレーを通って返ってきます。Ctrl-C で閉じます。例:

        ```
        Connection to 203.0.113.1 22 port [tcp/ssh] succeeded!
        SSH-2.0-Cisco-1.25
        ```

        - CE6 で `sudo mapce clear`。X1 で `telnet 198.51.100.101 5510`。CE6 の `sudo mapce count` で、最初の行が数えます(SYN が、CE6 の MAP アドレスに届きました)。そのアドレスの最後の部分が PSID 3 で、ポート 5510 は PSID 3 のポート セットに入っています。例(抜粋):

        ```
               3  TCP SYN to 2001:db8:200:2b:0:c633:6465:3 (this CE)
               0  UDP to 2001:db8:200:2b:0:c633:6465:3 (this CE)
               0  the rest of 2001:db8:200::/57 (other customer edges)
        ```

        - もう一度クリアして、ポート 6000(PSID 6)を試します。今度は 2001:db8:200::/57 の残りの行が数え、最初の行は 0 のままです。

        **3. 届いた先**(X1、CE6)

        - 家の PC からの接続を裏で開いたままにして(CE6 で `sudo mapce pc nc 203.0.113.1 22 < /dev/null &`)、X1 で `show tcp brief all`。ESTAB の行の相手のアドレスは 198.51.100.101 で、ポートは 1408 ～ 1535 のどれかです。PC のアドレス 192.168.6.10 は家の外に出ません。CE6 の `sudo mapce napt` に、この組が出ます。例(抜粋):

        ```
        736285EABF40  203.0.113.1.22             198.51.100.101.1440         ESTAB
        ```

        ```
        tcp      6 431993 ESTABLISHED src=192.168.6.10 dst=203.0.113.1 sport=50050 dport=22 src=203.0.113.1 dst=198.51.100.101 sport=22 dport=1440 [ASSURED] mark=0 use=1
        ```

        - `sudo mapce count` は、カスタマー エッジが変換する前の、CE6 の IPv6 インターフェイスに届いた時点のパケットを数えます。最初の行はアドレスそのものを指定しているので、そこに数が出れば証拠です。
""")

open(P, "w", encoding="utf-8").write(t)
print("ok", P)
