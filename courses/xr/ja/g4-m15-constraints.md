# M15 — 道を選ぶ: 制約、優先度、再最適化

このページでは、CSPF に条件を渡します。トンネルが通るホップ、必要な帯域、避けるリンク、そして帯域が足りない時に
どのトンネルが譲るか、の 4 つです。

ブループリントの 3.2 にあたり、ラボ XRT-18 の課題 M15-3 と M15-4 で使います。CSPF そのものは[TE の土台](g0-m15-igp-cspf.html)、
シグナリングは[トンネルを張る](g2-m15-rsvp-tunnel.html)、故障への備えは [Fast Reroute](g6-m15-frr.html) のページで扱います。

## 1. 何が嬉しいのか

### 1.1 困りごと: 最短の道は 1 本、頼みごとは何種類もある

XRT-18 のコアは 6 台で、IS-IS のレベル 2 を動かしています。上の道 PE1 → P1 → P2 → PE2 のメトリックは 30、下の道
PE1 → P3 → P4 → PE2 は 60 です。P1–P3 と P2–P4 のリンクが 2 つの道をつないでいます。このページの例では、コアの
どのリンクも 100 Mbps を予約できるものとします。課題の値はこれとは別です。

:::topo
nodes:
  CE1: {at: [0, 1], kind: host, label: "CE1"}
  PE1: {at: [1.8, 1], label: "PE1 (ヘッドエンド・XRv 9000)"}
  P1: {at: [3.8, 0], label: "P1 (XRd)"}
  P2: {at: [6, 0], label: "P2 (XRd)"}
  P3: {at: [3.8, 2], label: "P3 (IOS XE)"}
  P4: {at: [6, 2], label: "P4 (IOS XE)"}
  PE2: {at: [8, 1], label: "PE2 (XRd)"}
  CE2: {at: [9.8, 1], kind: host, label: "CE2"}
links:
  - {a: CE1, b: PE1}
  - {a: PE1, b: P1, label: "10"}
  - {a: P1, b: P2, label: "10"}
  - {a: P2, b: PE2, label: "10"}
  - {a: PE1, b: P3, label: "20"}
  - {a: P3, b: P4, label: "20"}
  - {a: P4, b: PE2, label: "20"}
  - {a: P1, b: P3, label: "10"}
  - {a: P2, b: P4, label: "10"}
  - {a: PE2, b: CE2}
:::

IGP だけだと、PE1 から PE2 への通信は上の道を通り、下の道にはすることがありません。そして次の頼みごとは、IGP では
表現できません。

- **95 Mbps 要るトンネルがある。** P1→P2 には既に 15 Mbps の予約があり、残りは 85 Mbps です。
- **1 本のリンクを空けておきたい。** P1→P2 をメンテナンスに回すが、そこから離すのは一部のトンネルだけにしたい。
- **大事なトンネルがある。** 帯域が足りなくなったら、これを通して、ほかに譲らせたい。
- **網は変わる。** トンネルが上がった時の最良の道が、1 時間後も最良とは限りません。

### 1.2 それ以前の手: IGP のメトリックを動かす

P1→P2 の IS-IS メトリックを上げれば、通信は確かに動きます。動くのは、そのリンクを通るすべての宛先の、すべての
ルータの通信で、「この顧客だけ」とは言えません。IS-IS は、リンクがどれだけ使われているかにも関心がありません。
SPF にとって、満杯のリンクと空のリンクは、メトリックが同じなら同じリンクです。

### 1.3 答え: ヘッドエンドに条件を渡す

TE トンネルの道はヘッドエンドが自分で計算するので、条件をトンネルごとに決められます。

- **明示経路と path-option**(2.1 節): ホップを指定し、控えも持っておく。
- **帯域**(2.2 節): 空きが足りないリンクを計算から外す。
- **アフィニティ**(2.3 節): 特定の色のリンクを避ける。
- **TE メトリック**(2.4 節): TE だけが読む、もう 1 つのメトリック。
- **セットアップ優先度とホールド優先度**(2.5 節): どちらが譲るかを決める。
- **再最適化**(2.6 節): あとでより良い道を探し、古い LSP を残したまま移る。

1 つ注意があります。ヘッドエンドは IGP から聞いた情報で計算しますが、IGP は帯域の変化を毎回すぐに知らせるわけでは
ありません(2.7 節)。

## 2. 仕組み

このページでは、PE1 から PE2 へのトンネルを追います。tunnel-te1(10 Mbps)、tunnel-te2(95 Mbps)、tunnel-te3(95 Mbps・
優先度が高い)です。P3 にも P1 と P2 を通って PE2 へ向かう 5 Mbps のトンネルがあり、P1→P2 の予約が 15 Mbps から始まるのはそのためです。

### 2.1 明示経路と path-option の順

dynamic の path-option は、選ぶのを CSPF に任せます。**明示経路**(explicit path)は、代わりにホップを列挙します。
`strict` は、書いたホップが 1 つ前のホップと直接つながっていなければならない、という意味です。経路 VIA-P3-P4 には
strict のホップが 3 つあり、どれもリンクの相手側のアドレスで書いています。10.0.15.5(P3)、10.0.56.6(P4)、10.0.26.2(PE2)です。

1 本のトンネルは path-option をいくつも持てます。番号が付いていて、小さいほうから試します。option 5(明示経路)と
option 10(dynamic)を持つ te1 は、使える間は下の道を通り、使えなくなると動的に計算した道へ移ります。

動いている LSP は、番号の小さい option を足しただけでは移らず、再最適化を待ちます。`mpls traffic-eng reoptimize <トンネル番号>`
で移し、`In-use path-option` を確かめます(3.3 節)。次は、te1 に option 5 を足して再最適化を実行した後です。te1 は
autoroute で CE1 の通信を運んでいて、ラベルが P3 と P4 に現れています。

```console
RP/0/RP0/CPU0:PE1#mpls traffic-eng reoptimize 1
CE1#traceroute 172.16.2.1 source 172.16.1.1 probe 1 timeout 2
Type escape sequence to abort.
Tracing the route to 172.16.2.1
VRF info: (vrf in name/id, vrf out name/id)
  1 172.16.1.254 5 msec
  2 10.0.15.5 [MPLS: Label 17 Exp 0] 4 msec
  3 10.0.56.6 [MPLS: Label 16 Exp 0] 3 msec
  4 10.0.26.2 3 msec
  5 172.16.2.1 5 msec
```

### 2.2 帯域: 入らないリンクは丸ごと落ちる

CSPF はまず条件に合わないリンクを外し、残ったリンクで最短経路を計算します。帯域の場合、トンネルのセットアップ優先度で
見た未予約帯域が、トンネルの要求より少ないリンクを外します。1 本のトンネルを 2 つの道に分けて収める、という手はありません。

P1→P2 には、te1 の 10 Mbps と P3 の 5 Mbps が載っています。

```console
RP/0/RP0/CPU0:P1#show rsvp interface GigabitEthernet0/0/0/1
...
Interface                 MaxBW (bps)  MaxFlow (bps) Allocated (bps)      MaxSub (bps) 
------------------------- ------------ ------------- -------------------- -------------
GigabitEthernet0/0/0/1           100M           100M           15M ( 15%)            0 
```

95 Mbps の te2 は残りの 85 Mbps に入らないので、te2 の計算から P1→P2 が消え、te2 は path weight 60 の下の道に落ち着きます。

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 2 detail
...
    Admin:    up Oper:   up   Path:  valid   Signalling: connected
    path option 10,  type dynamic  (Basis for Setup, path weight 60)
      Accumulative metrics: TE 60 IGP 60 Delay 900000 
...
    Bandwidth:    95000 kbps (CT0) Priority:  7  7 Affinity: 0x0/0xffff
...
          Strict, 10.0.15.5
          Strict, 10.0.56.6
          Strict, 10.0.26.2
          Strict, 10.255.0.2
```

どこにも入らない時、トンネルは down のままです。200 Mbps のトンネルは、このリンクで予約できる量より大きいので、すべての
リンクが外れます。

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 9 detail
...
Name: tunnel-te9  Destination: 10.255.0.2  Ifhandle:0x2c 
  Signalled-Name: PE1_t9
  Status:
    Admin:    up Oper: down   Path: not valid   Signalling: Down

    path option 10,  type dynamic 
    Last PCALC Error: Mon Nov 23 09:38:24 2026
      Info: No path to destination, 10.255.0.2 (node unreachable)
```

down のトンネルで最初に読むのは `Last PCALC Error` です。ここの理由は `node unreachable`、上の te2 では `bw` でした。
どちらも、CSPF が道を見つけられなかったという結果です。トンネルは管理上は up で、どこへも行きません。

### 2.3 アフィニティ: リンクの色とマスク

リンクは 32 ビットの属性値を持ちます。ふつう**色**と呼び、`attribute-flags` で設定して IGP が広告します。トンネルは
**アフィニティ**の値と**マスク**を持ちます。マスクが 1 のビットは、リンクのビットがトンネルのビットと一致しなければ
なりません。マスクが 0 のビットは見ません。

| リンクの色 | 既定のトンネル `0x0/0xffff` | トンネル `0x0/0x1` | トンネル `0x0/0x10000` |
|---|---|---|---|
| なし(`0x0`) | 通れる | 通れる | 通れる |
| `0x1` | **避ける** | **避ける** | 通れる |
| `0x10000` | 通れる | 通れる | **避ける** |

落とし穴は既定のトンネルの列です。既定は `0x0/0xffff`、つまり下位 16 ビットがすべて 0 であることを求めます。アフィニティを何も
設定していないトンネルでも、下位 16 ビットに色が付いたリンクは避けます。1 本のトンネルのためにリンクに色を塗ると、
ほかのトンネルも動きます。誰にも相談はありません。

既定のアフィニティのトンネルは、P1→P2 の色を変えると次のように動きました。

| P1→P2 の色 | `Accumulative metrics` | 道 |
|---|---|---|
| なし | `TE 30 IGP 30` | 上 |
| `0x1` | `TE 60 IGP 60` | 下 |
| 外した後 | `TE 30 IGP 30` | 上 |
| `0x10000` | `TE 30 IGP 30` | 上 |

ほかのトンネルをリンクに残すなら、既定のマスクの外のビットを使い、避けたいトンネルのマスクにだけそのビットを入れます。
P1→P2 に `0x10000` を付けると、`affinity 0x0 mask 0x10000` のトンネルは下の道(`TE 60 IGP 60`)を通りました。表の既定の
トンネルは、同じ色でも上の道のままです。

色はリンクの**片方の向き**のものです。P1 のインターフェイスに設定するので、表すのは P1→P2 だけです。PE2 の te1 は
既定のアフィニティのまま、帰りの向きの P2→P1 を使い続けています。

```console
RP/0/RP0/CPU0:PE1#show isis database verbose P1.00-00
...
  Metric: 10         IS-Extended P2.00
    Local Interface ID: 4, Remote Interface ID: 3
    Interface IP Address: 10.0.34.3
    Neighbor IP Address: 10.0.34.4
    Affinity: 0x00000001
...
RP/0/RP0/CPU0:PE1#show isis database verbose P2.00-00
...
  Metric: 10         IS-Extended P1.00
    Local Interface ID: 3, Remote Interface ID: 4
    Interface IP Address: 10.0.34.4
    Neighbor IP Address: 10.0.34.3
    Affinity: 0x00000000
...
RP/0/RP0/CPU0:PE2#show mpls traffic-eng tunnels 1 detail
...
      Accumulative metrics: TE 30 IGP 30 Delay 900000 
...
    Bandwidth:    10000 kbps (CT0) Priority:  7  7 Affinity: 0x0/0xffff
...
          Strict, 10.0.24.4
          Strict, 10.0.34.3
          Strict, 10.0.13.1
          Strict, 10.255.0.1
```

すでに up しているトンネルにアフィニティを足しても、トンネルは動きません。LSP は色の付いたリンクに載ったままで、再最適化の時に初めて避けます。

### 2.4 TE メトリックと IGP メトリック

リンクにはメトリックが 2 つあります。**TE メトリック**は、`admin-weight` で変えるまでは IGP メトリックと同じ値で、読むのは
CSPF だけです。CSPF は既定で TE メトリックを使います(`Metric Type: TE (global)`)。`path-selection metric igp` を入れた
トンネルは、代わりに IGP メトリックを使います。

P1→P2 に `admin-weight 100` を入れると、IS-IS のメトリックは 10 のまま、TE メトリックが 100 になります。

```console
RP/0/RP0/CPU0:PE1#show isis database verbose P1.00-00
...
  Metric: 10         IS-Extended P2.00
...
    Admin. Weight: 100
```

| 道 | TE メトリック | IGP メトリック |
|---|---|---|
| 上(PE1 → P1 → P2 → PE2) | 10 + 100 + 10 = 120 | 30 |
| 下(PE1 → P3 → P4 → PE2) | 60 | 60 |

TE メトリックで比べると、CSPF は下の道を選びます。`show mpls traffic-eng topology path destination <アドレス> bandwidth
<kbps>` で、今この時点で選ぶ道が分かります。IGP 自身の経路は変わりません。P3 は今も P1 経由、メトリック 20 で P2 へ届きます。

```console
Path Setup to 10.255.0.2:
bw 10000 (CT0), min_bw 100000, metric: 60
Accumulated Metrics: TE: 60, IGP: 60, Delay: 900000
Accumulated Biased Metrics: TE: 60, IGP: 60, Delay: 900000
Node hop count 3
Hop0:10.0.15.5
Hop1:10.0.56.6
Hop2:10.0.26.2
Hop3:10.255.0.2
P3#show ip route 10.255.0.4
...
  Known via "isis", distance 115, metric 20, type level-2
  Redistributing via isis CORE
  * 10.0.35.3, from 10.255.0.4, 00:01:56 ago, via Ethernet0/1
      Route metric is 20, traffic share count is 1
```

`path-selection metric igp` を入れると、同じトンネルが上の道を通ります。path weight は IGP の 30 になり、TE メトリックの
120 は表示されるだけで、選ぶのには使われていません。

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 1 detail
...
    path option 10,  type dynamic  (Basis for Setup, path weight 30)
      Accumulative metrics: TE 120 IGP 30 Delay 900000 
...
    Metric Type: IGP (interface)
...
          Strict, 10.0.13.3
          Strict, 10.0.34.4
          Strict, 10.0.24.2
          Strict, 10.255.0.2
```

メトリックを変えてもトンネルが動かない時は、`show mpls traffic-eng topology path` が示す今の CSPF の選択と見比べます。

### 2.5 セットアップ優先度とホールド優先度、プリエンプション

トンネルは 0〜7 の優先度を 2 つ持ち、**0 が最高**です。既定は 7 7 です。**セットアップ優先度**は LSP を張る時に使い、誰を
押しのけられるかを決めます。**ホールド優先度**は、張った後にどれだけ強く居座るかです。新しい LSP のセットアップの数値が、
既存の LSP のホールドの数値より小さい時に、既存の LSP を押しのけます(プリエンプション)。

IGP は 1 本のリンクについて、優先度ごとに 8 つの未予約帯域を広告します。予約は、自分のホールド優先度から下の値を減らします。
P1→P2 にホールド 7 の 10 Mbps だけがある時に減るのは `[7]` だけで、セットアップ優先度 3 のトンネルが読む `[3]` では、
リンクは空に見えます。

```console
P3#show isis database verbose P1.00-00
...
      [0]:   100000 kbits/sec, [1]:   100000 kbits/sec
...
      [6]:   100000 kbits/sec, [7]:    90000 kbits/sec
```

ここに te3(95 Mbps・優先度 3 3)を足します。上の道には te1(10 Mbps)と P3 のトンネル(5 Mbps)、下の道には te2(95 Mbps)が
あり、どれも 7 7 です。te3 は上の道に入り、te1 が押しのけられ、P3 のトンネルは残ります。95 + 5 でちょうど 100 Mbps です。

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 3 detail
...
    Admin:    up Oper:   up   Path:  valid   Signalling: connected
    path option 10,  type dynamic  (Basis for Setup, path weight 30)
      Accumulative metrics: TE 30 IGP 30 Delay 900000 
    Bandwidth:    95000 kbps (CT0) Priority:  3  3 Affinity: 0x0/0xffff
...
          Strict, 10.0.13.3
          Strict, 10.0.34.4
          Strict, 10.0.24.2
          Strict, 10.255.0.2
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 1 detail
...
    Admin:    up Oper: down   Path: not valid   Signalling: Down
    path option 10,  type dynamic 
    Last PCALC Error: Mon Nov 23 09:39:09 2026
      Info: No path to destination, 10.255.0.2 (bw)
...
      Info: [4] PathErr(2,5)-(Error: Admin (2), Suberror: flow preempted (5)) at 10.0.24.4
    Bandwidth:    10000 kbps (CT0) Priority:  7  7 Affinity: 0x0/0xffff
...
P3#show mpls traffic-eng tunnels Tunnel1 brief
...
P3_t1                            10.255.0.2       -         Et0/1     up/up      
```

te1 の行の読み方です。`[4]` はエラーを受けた LSP(Instance 4)、`PathErr(2,5)` はエラー コード 2・サブコード 5 の
`flow preempted`、`at 10.0.24.4` は報告したノードで、P2 の PE2 側のアドレスです。`(bw)` の行は te1 が戻ろうとした結果です。
上の道は満杯、下の道の残りは 5 Mbps で、te1 には 10 Mbps 要ります。te3 と te2 を外すと、te1 は上の道に戻りました。

セットアップの数値は、ホールドの数値より小さくできません。できてしまうと、同じ組の LSP 同士が互いを押しのけられます。
IOS XR はコミットで、IOS XE はその行で拒否します。どちらも 3 を 5 より「higher」と書きます。数値が小さいほど優先度が
高いからです。

```console
RP/0/RP0/CPU0:PE1(config-if)#priority 3 5
RP/0/RP0/CPU0:PE1(config-if)#commit
...
% Failed to commit one or more configuration items during a pseudo-atomic operation. All changes made have been reverted. Please issue 'show configuration failed [inheritance]' from this session to view the errors
RP/0/RP0/CPU0:PE1(config-if)#show configuration failed
...
interface tunnel-te7
 priority 3 5
!!% Invalid or corrupt data was supplied to TE: Setup priority may not be higher than hold priority
!
end
P3(config-if)#tunnel mpls traffic-eng priority 3 5
% Setup priority (3) may not be higher than hold priority (5)
```

### 2.6 再最適化と make-before-break

今の道が使えているトンネルは、より良い道が現れてもそこに留まります。**再最適化**は、ヘッドエンドが計算し直し、結果が
良ければ移る動作です。周期で動き(既定は 3600 秒ごと。0 で無効)、`mpls traffic-eng reoptimize` で全トンネルか 1 本を
その場で動かすこともできます。

移り方は **make-before-break** です。古い LSP が資源を持ったまま新しい LSP をシグナリングし、新しい LSP が上がってから
古いほうを消します。共有するリンクで 2 本分を数えないように、RSVP-TE は **shared explicit** スタイルで予約します。出力の
`SE` がそれです。`DPort` はトンネル ID、`Sport` は LSP ID です。

```console
P3#show ip rsvp reservation
To              From            Pro DPort Sport Next Hop        I/F      Fi Serv BPS
10.255.0.2      10.255.0.1      0   1     3     10.0.56.6       Et0/2    SE LOAD 10M
10.255.0.2      10.255.0.5      0   1     1     10.0.35.3       Et0/1    SE LOAD 5M
```

直近の再最適化の理由は、トンネルの詳細に残ります。

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 1 detail
...
  Reopt Trigger: CLI request, Reopt Reason: better cumulative metric
```

### 2.7 帯域の変化が広告される時

CSPF は IGP が広告した帯域を読みますが、予約の変化は毎回広告(フラッディング)されるわけではありません。リンクの使用率が
**しきい値**をまたいだ時に広告されます。既定のしきい値は、使用率が低い所では粗く、満杯に近い所では細かく刻まれています。

```console
RP/0/RP0/CPU0:P1#show mpls traffic-eng link-management bandwidth-allocation interface GigabitEthernet0/0/0/1
...
      Up Thresholds       : 15 30 45 60 75 80 85 90 95 96 97 98 99 100 (default)
      Down Thresholds     : 100 99 98 97 96 95 90 85 80 75 60 45 30 15 (default)
```

ほかに定期の広告があり、IOS XR は 180 秒ごと、この IOS XE は 60 秒ごとです。

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng link-management summary
...
      Flooding Status     : flooded
      Periodic Flooding   : enabled (every 180 seconds)
...
P3#show mpls traffic-eng link-management summary
...
    Periodic Flooding:    enabled (every 60 seconds, next in 6 seconds)
```

P1→P2 の予約を 10% から少しずつ増やした時に、P3 から見えた `[7]` の値です。

| 予約 | しきい値をまたぐか | P3 から見えた値 |
|---|---|---|
| 11% | またがない | 39 秒後も 90000 |
| 12% | またがない | 40 秒後も 90000 |
| 13% | またがない | 22 秒後に 87000 |
| 16% | またぐ(15) | 2 秒後に 84000 |

13% への変化は何もまたがずに届いており、どの広告で運ばれたのかは確かめていません。確かなのは対比のほうで、しきい値を
またぐ変化はすぐに届き、またがない変化は届くまで時間がかかることがあります。

届くまでの間、ヘッドエンドは古い値で計算します。もう空きのない道を選ぶこともあり、自分の予約を知っている途中のルータが
それを断ることもあります。ヘッドエンドは間違えたのではなく、知らなかっただけです。

すぐに広告させるには、IOS XR の EXEC コマンド `mpls traffic-eng link-management flood` があります。しきい値は、
`mpls traffic-eng interface` の下の `flooding thresholds` で変えられます。

## 3. IOS XR での設定

### 3.1 設定例

設定は 2 台の 8 つの塊に分かれ、1 本のトンネルに次の順で効きます。P1 の ③⑤ が、リンクに色と TE メトリックを前もって
載せます。PE1 では、① が path-option の順を決め、⑦ が読む帯域の値を決め、②④ がリンクを外し、⑥ が残りから選びます。
⑧ があとで見直します。

図は 2.5 節の場面で、tunnel-te3 の道が計算されて張られるまでを追います。図の番号は、下の設定例の注記の番号と同じです。
図の番号にカーソルを置くと(スマホでは押すと)、その部分の設定が出ます。

:::walk
legend: "PE1 が tunnel-te3(95 Mbps・優先度 3 3)の道を計算して張るまで。上の道に te1(10 Mbps)と P3 のトンネル(5 Mbps)、下の道に te2(95 Mbps)があり、どれも 7 7。青い番号: 設定の塊。"
rows:
  - panel: P1
    sub: リンクの情報を広告する(前もって)
    items:
      - ref: 3
        head: "**リンクの色** `attribute-flags 0x1`"
        say: ["P1→P2 の向きだけ。この例では付けていない"]
      - ref: 5
        head: "**TE メトリック** `admin-weight 100`"
        say: ["IGP メトリックは 10 のまま。この例では入れていない"]
  - {wire: "[[IS-IS LSP  色  TE メトリック  優先度ごとの未予約帯域]] _全ルータの TE トポロジへ"}
  - panel: PE1
    sub: ヘッドエンド(CSPF)
    items:
      - ref: 1
        head: "**path-option を番号順に** `path-option 10 dynamic`"
        say: ["te3 は 1 つだけ。複数あれば小さい番号から"]
      - ref: 7
        head: "**どの値を読むか** `priority 3 3`"
        say: ["セットアップ優先度 3 は、未予約帯域の [3] を読む"]
      - ref: 2
        head: "**空きのないリンクを外す** `signalled-bandwidth 95000`"
        match:
          - ["P1→P2  [3] = 100 Mbps", true, "残る: ほかはホールド 7"]
          - ["P3→P4  [3] = 100 Mbps", true, "残る"]
      - ref: 4
        head: "**色でリンクを外す** `affinity 0x0 mask 0x1`"
        say: ["te3 は既定の 0x0/0xffff。この例では色の付いたリンクがない"]
      - ref: 6
        head: "**残りから選ぶ** `path-selection metric igp`"
        say: ["te3 は既定の TE メトリック: 上 30、下 60 → 上の道"]
  - {wire: "[[Path  P1 P2 PE2  95 Mbps  setup 3  hold 3]] _上の道を進む"}
  - {node: P2, say: ["^te1(ホールド 7)が te3(セットアップ 3)に譲る", "~エラーは 10.0.24.4 から報告される"]}
  - {wire: "[[PathErr(2,5)  flow preempted]] _te1 のヘッドエンド PE1 へ戻る"}
  - panel: PE1
    sub: 張った後
    items:
      - say: ["+te3 は上の道で up(weight 30)", "^te1 は down: (bw)。10 Mbps の空きがある道がない"]
      - ref: 8
        head: "**あとで見直す** `reoptimize 1800`"
        say: ["周期ごとに計算し直す。新しい LSP が上がってから古いほうを消す"]
  - aside: "⑦ が無いと(te3 が既定の 7 7)"
    say: ["~[7] を読む: P1→P2 は 85 Mbps、P3→P4 は 5 Mbps → どちらも外れて道がなく、te1 はそのまま"]
  - aside: "③ を P1→P2 に付けると"
    say: ["~既定の 0x0/0xffff のトンネルも、頼んでいないのに P1→P2 を外す"]
:::

PE1 には、明示経路と 2 つの path-option を順に入れます。

:::config fold PE1 — まず明示経路、控えに動的な経路
explicit-path name VIA-P3-P4                                ## ① ホップの一覧
 index 10 next-address strict ipv4 unicast 10.0.15.5        ## ① PE1 からのリンクの P3 のアドレス
 index 20 next-address strict ipv4 unicast 10.0.56.6        ## ① P3 からのリンクの P4 のアドレス
 index 30 next-address strict ipv4 unicast 10.0.26.2        ## ① P4 からのリンクの PE2 のアドレス
!
interface tunnel-te1
 path-option 5 explicit name VIA-P3-P4                      ## ① 最初に試す
 path-option 10 dynamic                                     ## ① option 5 で張れない時に使う
!
:::

帯域を要求するトンネルです。

:::config fold PE1 — 95 Mbps 要るトンネル
interface tunnel-te2
 ipv4 unnumbered Loopback0
 destination 10.255.0.2
 signalled-bandwidth 95000                                  ## ② 単位は kbps。これだけの空きがないリンクを外す
 path-option 10 dynamic
!
:::

色はリンクに、アフィニティはトンネルに入れます。最初の組は既定のマスクの内側のビットを使うので、既定のアフィニティの
トンネルもこのリンクを避けます。

:::config fold P1 — リンクの片方の向きに色を付ける
mpls traffic-eng
 interface GigabitEthernet0/0/0/1                           ## P1 の P2 向けのインターフェイス
  attribute-flags 0x1                                       ## ③ 表すのは P1→P2 だけ
 !
!
:::

:::config fold PE1 — その色を避けるトンネル
interface tunnel-te1
 affinity 0x0 mask 0x1                                      ## ④ リンクのこのビットが 0 であること
!
:::

既定のマスクの外のビットなら、それを指定したトンネルだけがリンクを避けます。

:::config fold P1 と PE1 — 1 本のトンネルだけが避ける色
mpls traffic-eng
 interface GigabitEthernet0/0/0/1
  attribute-flags 0x10000                                   ## 既定のマスク 0xffff の外
 !
!
interface tunnel-te1
 affinity 0x0 mask 0x10000                                  ## このトンネルだけがこのビットを見る
!
:::

TE メトリックはリンクに、どちらのメトリックで選ぶかはトンネルに入れます。

:::config P1 — IGP メトリックと違う TE メトリック
mpls traffic-eng
 interface GigabitEthernet0/0/0/1
  admin-weight 100                                          ## ⑤ P1→P2 の TE メトリック。IS-IS のメトリックは 10 のまま
 !
!
:::

:::config PE1 — このトンネルは IGP メトリックで選ぶ
interface tunnel-te1
 path-selection metric igp                                  ## ⑥ 既定は TE メトリック
!
:::

優先度と、再最適化の周期です。

:::config fold PE1 — ほかを押しのけられるトンネル
interface tunnel-te3
 ipv4 unnumbered Loopback0
 destination 10.255.0.2
 signalled-bandwidth 95000
 priority 3 3                                               ## ⑦ セットアップ 3、ホールド 3。0 が最高
 path-option 10 dynamic
!
:::

:::config fold PE1 — 30 分ごとにより良い道を探す
mpls traffic-eng
 reoptimize 1800                                            ## ⑧ 単位は秒。既定は 3600、0 で無効
!
:::

:::drill xr-m15-5 xr-m15-6 xr-m15-7 xr-m15-13 xr-m15-14

### 3.2 IOS XE での設定

IOS XE では、ほとんどをトンネル インターフェイスの `tunnel mpls traffic-eng` の下に、リンクの設定を物理インターフェイスの
`mpls traffic-eng` の下に書きます。明示経路は `ip explicit-path` で、キーワードなしの `next-address` は strict です。
次は P3 をヘッドエンドにした例です。

:::config P3(IOS XE)— トンネルに明示経路、帯域、優先度を入れる
ip explicit-path name VIA-P4 enable                         ## ホップの一覧
 next-address 10.0.56.6                                     ## P3 からのリンクの P4 のアドレス
 next-address 10.0.26.2                                     ## P4 からのリンクの PE2 のアドレス
!
interface Tunnel1
 ip unnumbered Loopback0
 tunnel mode mpls traffic-eng
 tunnel destination 10.255.0.2
 tunnel mpls traffic-eng bandwidth 5000                     ## 単位は kbps
 tunnel mpls traffic-eng priority 5 3                       ## セットアップ 5、ホールド 3
 tunnel mpls traffic-eng path-option 5 explicit name VIA-P4 ## 最初に試す
 tunnel mpls traffic-eng path-option 10 dynamic             ## 控え
!
:::

| 何をするか | IOS XR | IOS XE |
|---|---|---|
| 明示経路 | `explicit-path name <名前>` の下に `index <番号> next-address strict ipv4 unicast <アドレス>` | `ip explicit-path name <名前> enable` の下に `next-address <アドレス>` |
| path-option | `path-option 5 explicit name <名前>` | `tunnel mpls traffic-eng path-option 5 explicit name <名前>` |
| 帯域 | `signalled-bandwidth 95000` | `tunnel mpls traffic-eng bandwidth 95000` |
| リンクの色 | `mpls traffic-eng interface` の下の `attribute-flags 0x1` | インターフェイスの `mpls traffic-eng attribute-flags 0x1` |
| アフィニティ | `affinity 0x0 mask 0x1` | `tunnel mpls traffic-eng affinity 0x0 mask 0x1` |
| TE メトリック | `mpls traffic-eng interface` の下の `admin-weight 100` | インターフェイスの `mpls traffic-eng administrative-weight 100` |
| メトリックの選択 | `path-selection metric igp` | `tunnel mpls traffic-eng path-selection metric igp` |
| 優先度 | `priority 3 3` | `tunnel mpls traffic-eng priority 3 3` |
| 周期の再最適化 | `mpls traffic-eng` の下の `reoptimize 1800` | `mpls traffic-eng reoptimize timers frequency 1800` |
| 今すぐ再最適化 | `mpls traffic-eng reoptimize [<トンネル>]` | `mpls traffic-eng reoptimize` |

### 3.3 出力の読み方

**`show mpls traffic-eng tunnels <番号> detail`**: このページの内容の大半は、ここで読めます(抜粋)。

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 1 detail
...
    path option 10,  type dynamic  (Basis for Setup, path weight 30)
      Accumulative metrics: TE 30 IGP 30 Delay 900000 
...
    Bandwidth:    10000 kbps (CT0) Priority:  7  7 Affinity: 0x0/0xffff
    Metric Type: TE (global)
    Path Selection:
      Tiebreaker: Min-fill (default)
...
    Instance: 2, Signaling Area: IS-IS CORE level-2
    In-use path-option: 10
...
          Strict, 10.0.13.3
          Strict, 10.0.34.4
          Strict, 10.0.24.2
          Strict, 10.255.0.2
```

- `path weight`: 道を選ぶのに使ったメトリックの合計。
- `Accumulative metrics`: どちらで選んだかによらず、その道の両方のメトリックの合計。
- `Priority: 7 7`: セットアップ、ホールドの順。
- `Affinity: 0x0/0xffff`: アフィニティの値/マスク。これが既定。
- `Metric Type`: `TE (global)` か `IGP (interface)`。
- `In-use path-option`: 今の LSP を張った path-option。
- `Strict, …`: 今の LSP のホップ。

エラーの行は、エラーより長生きします。次は戻った後の te1 で、up なのに、押しのけられた記録がまだ出ています。

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 1 detail
...
    Admin:    up Oper:   up   Path:  valid   Signalling: connected
    path option 10,  type dynamic  (Basis for Setup, path weight 30)
      Accumulative metrics: TE 30 IGP 30 Delay 900000 
      Info: [4] PathErr(2,5)-(Error: Admin (2), Suberror: flow preempted (5)) at 10.0.24.4
```

| コマンド | 何を見るか |
|---|---|
| `show mpls traffic-eng tunnels <番号> detail` | 状態、`Last PCALC Error`、制約、メトリック、`In-use path-option`、ホップ、`Reopt Reason` |
| `show mpls traffic-eng topology path destination <アドレス> bandwidth <kbps>` | CSPF が今選ぶ道。`affinity` を付けないと色を見ない(3.4 節) |
| `show isis database verbose <LSP>` | リンクごとに広告された値: `Affinity`、`Admin. Weight`、未予約帯域 `[0]`〜`[7]` |
| `show rsvp interface <インターフェイス>` | リンクの今の予約(`Allocated`) |
| `show mpls traffic-eng link-management bandwidth-allocation interface <インターフェイス>` | しきい値 |
| `show ip rsvp reservation`(IOS XE) | このルータを通る予約とそのスタイル(`SE`) |

### 3.4 落とし穴

- **既定のマスク**: アフィニティを入れていないトンネルは `0x0/0xffff` で、下位 16 ビットの色をすべて避ける。そのトンネルを
  動かしたくなければ、`0x10000` より上のビットを使う。
- **問い合わせは色を見ない**: `show mpls traffic-eng topology path` は、`affinity` を付けないと `Affinity: 0x0/0x0` で計算し、
  色の付いたリンクも道に入れる。`affinity 0x0 mask 0xffff` と書いても `0x0/0x0` になる。アフィニティを入れていないトンネルが
  リンクを通れるかは、そのトンネルを張って読む。
- **色には向きがある**: P1 のインターフェイスの `attribute-flags` が表すのは P1→P2 だけ。
- **アフィニティの消し方**: `no affinity` だけでは `% Incomplete command.` になり、行は残る。値まで書く
  (`no affinity 0x0 mask 0x1`)。
- **path-option を足しただけ**: 動いている LSP が移ったと思わない。再最適化して `In-use path-option` を読む。
- **セットアップがホールドより小さい**: `priority 3 5` は IOS XR でも IOS XE でも拒否される。
- **押しのけられたトンネル**: 空きのある道ができるまで down のまま。表示は `PathErr(2,5)` と `(bw)`。
- **古いエラーの行**: `PathErr` は、トンネルが戻った後も表示に残る。先に `Oper` を読む。
- **古い帯域の値**: しきい値をまたがない変化は、まだヘッドエンドに届いていないことがある。
- **TE メトリックは IGP メトリックではない**: `admin-weight` はトンネルを動かし、IGP の経路はそのまま。
- **同点**: 同じ重みの 2 つの道のどちらを CSPF が取るかを前提にしない。

ラボ **XRT-18** で課題 M15-3 と M15-4 に取り組みます。

<p class="tolab"><a href="/_learn?id=XRT-18">ワークスペースでラボ XRT-18 を開く</a> — <a href="g5-m15-practice-3.html">課題 M15-3、M15-4</a></p>

:::note
このページの出力と動作は、XRT-18 と同じ結線・アドレス・メトリックの盤面で取得しました(PE1 は IOS XRv 9000 26.1.1、P1・P2・PE2 は
IOS XRd 26.1.1、P3・P4・CE1・CE2 は IOS XE 17.15 の IOL)。コアの各リンクの予約可能帯域は 100 Mbps です。
出典: MPLS Configuration Guide for Cisco ASR 9000 Series Routers, IOS XR 7.11.x と 26.x の「Implementing MPLS Traffic
Engineering」(make-before-break、広告の契機、path option の切り替え)。MPLS Command Reference for Cisco ASR 9000 Series Routers
と Cisco NCS 5500 Series(`affinity`、`attribute-flags`、`admin-weight`、`flooding thresholds`、
`link-management timers periodic-flooding`、`mpls traffic-eng link-management flood`、`mpls traffic-eng reoptimize`、
`reoptimize`、`priority`)。Cisco IOS Multiprotocol Label Switching Command Reference(`tunnel mpls traffic-eng affinity`、
`path-option`、`path-selection metric`、`priority`、`mpls traffic-eng attribute-flags`、`administrative-weight`、
`reoptimize timers frequency`)。MPLS Traffic Engineering Path Calculation and Setup Configuration Guide, IOS XE 16.12。
RFC 2205、RFC 3209、RFC 5305。いずれも 2026 年 11 月に確認。
次は実測によるものです: 各トンネルの道とメトリック、プリエンプションとそのエラーの行、`priority 3 5` が両機種で拒否されること、
色が片方の向きだけに付くこと、既定のアフィニティが `0x1` を避けて `0x10000` を避けないこと、しきい値、定期の広告の間隔、2.7 節の表。
これも実測です(IOS XRd 26.1.1。表示は IOS XRv 9000 26.1.1 でも同じ): アフィニティを付けない `topology path` は `0x0/0x0` で計算し、
`0x1` の色のリンクも道に入れました。`affinity 0x0 mask 0xffff` を付けても `0x0/0x0` と表示され、同じ道を返しました。`mask 0x4ffff` と
`mask 0x40000` は表示どおりに効きました。
原因を確かめていない事象が 2 つあります。te1 が下の道から移った直後に作った te2 は、いったん
`No path to destination, 10.255.0.2 (bw)` で失敗し、約 1 分後に上がりました。TE メトリックを変えた 10 秒後の再最適化では移らない回があり、
12 秒後にそのトンネルだけを再最適化すると移りました。
これも実測です: P1→P2 に `0x10000` を付けた状態で、up しているトンネルに `affinity 0x0 mask 0x10000` を入れても、見ていた 40 秒間はそのリンクに
とどまり、`mpls traffic-eng reoptimize` で移りました。小さい番号の path-option を足しても、動いている LSP は 25 秒間そのままで、再最適化の時に移りました。アフィニティは
値まで書くと消えます。IOS XE(P3)では、3.2 節の例全体が option 5 で確立し、`administrative-weight` が LSP に載りました。
測っていないもの: EXEC の flood で値が変わること、しきい値の変更。IOS XE の `affinity` と `attribute-flags` は、この盤面では実行して
いません。`path-selection metric` と `reoptimize timers frequency` は CLI が受け付けましたが、効果は確かめていません。
文書と機器が食い違う所・文書に記述が無い所: NCS 5500 のコマンド リファレンスは up の既定のしきい値を
5, 30, 45, 60, 75, 80, 85, 90, 95, 97, 98, 99, 100 としていますが、IOS XRd 26.1.1 は既定として
15 30 45 60 75 80 85 90 95 96 97 98 99 100 を表示します。2.7 節は機器の値を載せています。CSPF の同点の決め方の順序は、文書に
見つかりませんでした。
:::
