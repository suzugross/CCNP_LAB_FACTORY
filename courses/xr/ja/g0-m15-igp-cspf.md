# M15 — TE の土台: IGP の拡張と CSPF

このページは RSVP-TE の土台を作ります。トンネルが IGP の最短経路以外の道を通るには、どのルータもリンクについて
メトリック以上のことを知っていて、トンネルの入口のルータがその情報から道を計算できる必要があります。追加の情報は IGP が
運び、計算は CSPF が受け持ちます。

ブループリントの 3.2 の一部にあたり、ラボ XRT-18 の課題 M15-1 で使います。道のシグナリングとトラフィックの誘導は
[トンネルを張る](g2-m15-rsvp-tunnel.html)のページ、明示経路・アフィニティ・優先度・再最適化と帯域の広告のタイミングは
[道を選ぶ](g4-m15-constraints.html)のページで扱います。Fast Reroute には[専用のページ](g6-m15-frr.html)があります。

## 1. 何が嬉しいのか

### 1.1 困りごと: 道は何本もあるのに、IGP は 1 本しか使わない

XRT-18 のプロバイダーのコアは 6 台です。PE1 と PE2 がエッジで、その先に顧客の CE1 と CE2 がいます。P1〜P4 がコアです。
6 台とも IS-IS(インスタンス CORE、レベル 2、ワイド メトリック)を動かしています。線の上の数字は IS-IS のメトリックです。

:::topo
nodes:
  CE1: {at: [0, 1], kind: host, label: "CE1"}
  PE1: {at: [1.8, 1], label: "PE1"}
  P1: {at: [3.6, 0], label: "P1"}
  P2: {at: [5.6, 0], label: "P2"}
  P3: {at: [3.6, 2], label: "P3"}
  P4: {at: [5.6, 2], label: "P4"}
  PE2: {at: [7.4, 1], label: "PE2"}
  CE2: {at: [9.2, 1], kind: host, label: "CE2"}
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
frames:
  - {label: "IS-IS CORE (レベル 2)", nodes: [PE1, P1, P2, P3, P4, PE2]}
:::

PE1 から PE2 へは、上の道(PE1、P1、P2、PE2)のコストが 30、下の道(PE1、P3、P4、PE2)のコストが 60 です。IGP は最短の
道だけを残すので、PE1 が PE2 の方へ送るものは、すべて上の道を通ります。

```console
RP/0/RP0/CPU0:PE1#show route 172.16.2.0/24
...
Routing entry for 172.16.2.0/24
  Known via "isis CORE", distance 115, metric 30, type level-2
  Installed Nov 23 09:27:26.520 for 00:03:33
  Routing Descriptor Blocks
    10.0.13.3, from 10.255.0.2, via GigabitEthernet0/0/0/0
      Route metric is 30
  No advertising protos.
```

ここで、PE1 から PE2 へ 10 Mbps と 95 Mbps の 2 つの流れがあり、1 本のリンクに割り当ててよいのは 100 Mbps までだとします。
合わせて 105 Mbps なので 1 本の道には乗りません。もう 1 本の道は何も載せずに空いています。それでも IGP は両方を上へ
送ります。IGP が知っているのはリンクのメトリックだけで、リンクの混み具合は知りません。

### 1.2 それ以前の手: IGP のメトリックを動かす

昔からの道具はメトリックです。P1→P2 を 10 から 100 に上げると、上の道のコストは 120 になります。ただ、メトリックには
どの流れの話かを指定できません。そのリンクを通っていたすべての宛先の最短経路が、すべてのルータで変わります。P1 自身も、
直接つながっている隣の P2 へ、P3 と P4 を経由してコスト 40 で行くようになります。

この盤面では同点も生まれます。PE1 から PE2 への道のうち 4 本が、そろってコスト 60 になります。数字を 1 つ変えたら答えが
4 つになり、「95 Mbps の流れはこちら、10 Mbps の流れはあちら」と言う方法は、まだありません。

### 1.3 答え: ヘッドエンドが、トンネルごとに道を計算する

MPLS TE では、道の入口のルータ(**ヘッドエンド**)が、「95 Mbps 要る」といった条件をつけて、トンネルごとに道を選びます。
部品は 4 つです。

- **リンクの情報**: IGP が各リンクの帯域・TE メトリック・属性を全ルータへ運ぶ(2.1〜2.4 節)。
- **道の計算**: ヘッドエンドが、その情報の上で CSPF を動かす(2.5 節と 2.6 節)。
- **シグナリング**: RSVP が、選んだ道をホップごとにラベルつきで張り、帯域を予約する
  ([次のページ](g2-m15-rsvp-tunnel.html))。
- **誘導**: トラフィックをトンネルへ入れる(同じページ)。

このページで扱うのは初めの 2 つです。これらを有効にしても IGP に情報が増えるだけで、パケットは 1 つも動きません。

## 2. 仕組み

この節では、1 本のリンクの片方の向き(P1→P2)を、P1 の設定から PE1 の道の計算まで追います。

### 2.1 TE がリンクについて知りたいこと

最短経路にとって、リンクは 1 つの数字です。TE にはそれでは足りません。

| 情報 | ヘッドエンドが何に使うか |
|---|---|
| 予約できる帯域の上限 | このリンクでそもそもいくら予約してよいかを知る |
| 未予約の帯域(優先度ごと) | あといくら空いているかを知る([優先度](g4-m15-constraints.html)) |
| TE メトリック | 足し合わせて道を比べる |
| 属性(アフィニティ) | 属性でリンクを選ぶ・避ける([アフィニティ](g4-m15-constraints.html)) |
| インターフェイスと相手のアドレス | 計算した道の各ホップを指定する |
| TE ルータ ID | ルータごとに 1 つの安定したアドレスを持つ |

これらはすべて向きごとです。P1→P2 と P2→P1 は別々の項目で、それぞれ、その向きの出口にあたるルータが広告します。P1 から
P2 への予約は、P2 から P1 の帯域を減らしません。

### 2.2 IS-IS: TLV 22 の sub-TLV と TLV 134

もとの IS-IS の隣接の項目である TLV 2 は、メトリックが 6 ビット(0〜63)で、形が決まっており、ほかの情報を置く場所が
ありません。RFC 5305 は **TLV 22**(Extended IS Reachability)を追加しました。3 オクテットのメトリックの後ろに **sub-TLV** を
置く場所があります。これが `metric-style wide` で選ぶ**ワイド メトリック**で、TE の情報はここにしか置けません。

次は、PE1 が持っている P1 の LSP のうち、P2 へのリンクの項目です(抜粋)。

```console
RP/0/RP0/CPU0:PE1#show isis database verbose P1.00-00
...
P1.00-00              0x00000008   0x0696        1132 /1200         0/0/0
  Area Address:   49.0001
  LSP MTU:        1492
  NLPID:          0xcc
  Router ID:      10.255.0.3
  IP Address:     10.255.0.3
  Hostname:       P1
...
  Metric: 10         IS-Extended P2.00
    Local Interface ID: 4, Remote Interface ID: 3
    Interface IP Address: 10.0.34.3
    Neighbor IP Address: 10.0.34.4
    Affinity: 0x00000000
    Physical BW: 1000000 kbits/sec, 125000000 bytes/sec
    Reservable Global pool BW: 100000 kbits/sec
    Global Pool BW Unreserved:
      [0]: 100000   kbits/sec          [1]: 100000   kbits/sec
      [2]: 100000   kbits/sec          [3]: 100000   kbits/sec
      [4]: 100000   kbits/sec          [5]: 100000   kbits/sec
      [6]: 100000   kbits/sec          [7]: 100000   kbits/sec
    Admin. Weight: 10
...
```

各行と RFC の対応は次のとおりです。

| 出力の行 | TLV・sub-TLV | 意味 |
|---|---|---|
| `Router ID:` | TLV 134 | TE ルータ ID |
| `Metric: 10  IS-Extended P2.00` | TLV 22 | 隣接と IGP のメトリック。以下の行はすべてこの中 |
| `Local Interface ID`・`Remote Interface ID` | sub-TLV 4(RFC 5307) | リンクの両端の識別子 |
| `Affinity` | sub-TLV 3 | リンクの属性フラグ |
| `Interface IP Address` | sub-TLV 6 | こちら側のアドレス |
| `Neighbor IP Address` | sub-TLV 8 | 相手側のアドレス |
| `Physical BW` | sub-TLV 9 | リンクの最大帯域 |
| `Reservable Global pool BW` | sub-TLV 10 | 予約できる帯域の上限 |
| `Global Pool BW Unreserved` | sub-TLV 11 | まだ空いている帯域。優先度 0〜7 の 8 個 |
| `Admin. Weight` | sub-TLV 18 | TE メトリック |

帯域の sub-TLV は、線の上ではバイト毎秒で運ばれます。表示は kbit/s に直してあり、`Physical BW` には両方が出ます。未予約の
8 個がどれも 100000 なのは、まだ何も予約していないからです。

予約できる帯域は、リンクの速度より大きくてもかまいません。RFC がオーバーサブスクリプションのために認めています。この盤面の
IOS XE のルータは物理帯域を 10 Mbps と報告しつつ、予約できる帯域を 100 Mbps と広告します。100 Mbps と設定されたからです。
CSPF が読むのは広告の数字で、インターフェイスに会ったことはありません。

### 2.3 OSPF: Type 10 の Opaque LSA

OSPF は同じ情報を別の入れ物で運びます。**Type 10 の Opaque LSA**(エリア内)の Opaque Type 1 です(RFC 3630)。1 つの LSA に
トップレベルの TLV が 1 つ入り、ルータ アドレス(TLV 1)かリンク 1 本(TLV 2)のどちらかで、リンクの詳細は sub-TLV です。
帯域はここでもバイト毎秒で、次の 12500000 は 100 Mbps です。

```console
RP/0/RP0/CPU0:PE1#show ospf database opaque-area adv-router 10.255.0.3
...
    Link connected to Point-to-Point network
      Link ID : 10.255.0.1
      (all bandwidths in bytes/sec)
      Interface Address : 10.0.13.3
      Neighbor Address : 10.0.13.1
      Admin Metric : 10
      Maximum bandwidth : 125000000
      Maximum reservable bandwidth global: 12500000
...
```

TE トポロジと CSPF は、どちらの IGP の上でも同じように動きます。OSPF の TLV の番号は[付録](g8-m15-appendix.html)にあります。
ラボ XRT-18 は IS-IS を使います。

### 2.4 TE トポロジ: 8 本のリンクと 16 個の項目

各ルータは、LSP の中の TE の情報を、専用の表に集めます。これが **TE トポロジ**です。CSPF が読むのはこの表で、ルーティング
テーブルとは別のものです。次は PE1 自身の部分です(抜粋)。

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng topology brief
...
My_System_id: 0100.0000.0001.00 (IS-IS CORE level-2)
...
IGP Id: 0100.0000.0001.00, MPLS TE Id: 10.255.0.1 Router Node  (IS-IS CORE level-2)
 Interface Addresses:  10.255.0.1

  Link[0]:Point-to-Point, Nbr IGP Id:0100.0000.0003.00, Nbr Node Id:3, gen:8
      Frag Id:0, Intf Address:10.0.13.1, Intf Id:6
      Nbr Intf Address:10.0.13.3, Nbr Intf Id:3
      TE Metric:10, IGP Metric:10
...
      Attribute Flags: 0x0
...
      Physical BW:1000000 (kbps), Max Reservable BW Global:100000 (kbps)
...
  Link[1]:Point-to-Point, Nbr IGP Id:0100.0000.0005.00, Nbr Node Id:5, gen:9
      Frag Id:0, Intf Address:10.0.15.1, Intf Id:7
      Nbr Intf Address:10.0.15.5, Nbr Intf Id:1
      TE Metric:20, IGP Metric:20
...
```

盤面のリンクは 8 本で、トポロジの `Link[…]` は 16 個です。PE1 と PE2 に 2 個ずつ、P1〜P4 に 3 個ずつ並びます。2.1 節のとおり、
1 個が片方の向きです。8 本で 16 個。数え間違いではありません。

`TE Metric` と `IGP Metric` が同じなのは、TE メトリックを設定していないからです。設定するまで、TE メトリックは IGP の
メトリックと同じ値です。

### 2.5 CSPF: 合わない枝を落としてから、最短を選ぶ

**CSPF**(Constrained Shortest Path First)は、ヘッドエンドが自分のトンネルのために動かします。道の途中のルータは何も計算
しません。道を知らされるだけです。CSPF は 2 段階で動きます。

1. **枝を落とす**: このトンネルの制約に合わないリンクを取り除く。トンネルのセットアップ優先度で見た未予約の帯域が足りない、
   属性が合わない、など。
2. **最短経路を選ぶ**: 残ったリンクで、TE メトリックを足し合わせる普通の SPF を動かす。

結果はホップの並びで、RSVP に渡されます。1.1 節の流れで考えます。10 Mbps のトンネルが既に上の道を通っているので、PE1→P1、
P1→P2、P2→PE2 の残りはどれも 90 Mbps 以下です。そこへ新しいトンネルが 95 Mbps を求めます。

:::topo
nodes:
  PE1: {at: [0, 1], label: "PE1"}
  P1: {at: [2.2, 0], label: "P1"}
  P2: {at: [4.6, 0], label: "P2"}
  P3: {at: [2.2, 2], label: "P3"}
  P4: {at: [4.6, 2], label: "P4"}
  PE2: {at: [6.8, 1], label: "PE2"}
links:
  - {a: PE1, b: P1, style: dashed, label: "落とす\n残り 90 以下"}
  - {a: P1, b: P2, style: dashed, label: "落とす\n残り 90 以下"}
  - {a: P2, b: PE2, style: dashed, label: "落とす\n残り 90 以下"}
  - {a: PE1, b: P3, label: "20"}
  - {a: P3, b: P4, label: "20"}
  - {a: P4, b: PE2, label: "20"}
  - {a: P1, b: P3, label: "10"}
  - {a: P2, b: P4, label: "10"}
:::

この 3 本が消えると、PE1 から PE2 へ行く道は PE1、P3、P4、PE2 だけになり、重みは 60 です。CSPF はこれを選びます。IGP なら、
このトラフィックをここへは送りません。

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 2 detail
...
    Admin:    up Oper:   up   Path:  valid   Signalling: connected

    path option 10,  type dynamic  (Basis for Setup, path weight 60)
      Accumulative metrics: TE 60 IGP 60 Delay 900000
...
    Bandwidth:    95000 kbps (CT0) Priority:  7  7 Affinity: 0x0/0xffff
    Metric Type: TE (global)
...
          Strict, 10.0.15.5
          Strict, 10.0.56.6
          Strict, 10.0.26.2
          Strict, 10.255.0.2
```

どのリンクにも無いものを求めると、枝はすべて落ちます。各リンクが 100 Mbps までのこの盤面で 200 Mbps のトンネルを作ると、
SPF を動かす相手が残りません。PE2 がいなくなったわけではなく、そこへ行くリンクが 1 本も残っていないだけです。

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

重みが同じ道が複数あれば、タイブレーカーが 1 本に絞ります。トンネルの詳細には `Tiebreaker: Min-fill (default)` と出ます。
何をどの順に比べるかは、この単元で確かめた Cisco の文書には明記がないので、このページでは順序を書きません。

### 2.6 TE メトリックと IGP のメトリック

CSPF が既定で足し合わせるのは **TE メトリック**です。IGP のメトリックとは別の数字で、sub-TLV 18 で運ばれ、リンクごとに
`admin-weight` で設定できます。設定しても変わるのは TE の道だけで、IGP の経路はそのままです。数字を 2 つ持つ理由はそこに
あります。

P1→P2 の TE メトリックを 100 にしても、IGP から見ると 10 のままです。`show mpls traffic-eng topology path` は、トンネルを
作らずに「今なら CSPF はどの道を選ぶか」を尋ねるコマンドです。次は、PE2 へ 10 Mbps で尋ねた答えです。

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
```

トンネルは `path-selection metric igp` で、IGP のメトリックを使うように指定できます。すると上の道へ戻ります。`path weight` は
IGP のメトリックで数えた 30 で、同じ道を TE メトリックで足すと 120 です。

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 1 detail
...
    path option 10,  type dynamic  (Basis for Setup, path weight 30)
      Accumulative metrics: TE 120 IGP 30 Delay 900000
...
    Metric Type: IGP (interface)
```

既に張られているトンネルは、メトリックが変わっただけでは動きません。上のコマンドが 60 と答えている間も、トンネルは重み 120 の
もとの道にとどまり、再最適化されて初めて移りました([道を選ぶ](g4-m15-constraints.html))。

## 3. IOS XR での設定

### 3.1 IOS XR の設定例

各ルータに入れる塊は 4 つで、1 本のリンクの情報に次の順で効きます。① 予約できる帯域を決める。② インターフェイスを TE の
リンクにする。③ IS-IS に運ばせる。④ ルータの名前を決める。その結果を PE1 が CSPF で使います。

図は、P1→P2 の項目を P1 から PE1 まで追います。図の番号は、この節と次の節の設定例の注記の番号と同じです。図の番号に
カーソルを置くと(スマホでは押すと)、その部分の設定が出ます。

:::walk
legend: "P1 の設定が PE1 の P1→P2 の項目になり、10 Mbps のトンネルが上の道にある時に、CSPF が 95 Mbps のトンネルの計算に使うまで。青い番号: 設定の塊。"
rows:
  - panel: P1
    sub: P1→P2 の向きを広告する
    items:
      - ref: 1
        head: "**予約できる帯域** `rsvp`"
        say: ["インターフェイスの下の `bandwidth 100000` → sub-TLV 10 と 11"]
      - ref: 2
        head: "**TE のリンクにする** `mpls traffic-eng`"
        say: ["ここに並べたインターフェイスが TE メトリックと属性を持つ → sub-TLV 18 と 3"]
      - ref: 3
        head: "**IS-IS に運ばせる** `mpls traffic-eng level-2-only`"
        say: ["sub-TLV をレベル 2 の LSP の TLV 22 に載せる(ワイド メトリック)"]
      - ref: 4
        head: "**ルータの名前** `mpls traffic-eng router-id Loopback0`"
        say: ["10.255.0.3 を TLV 134 に載せる"]
  - wire:
      - "[[LSP P1.00-00]] _レベル 2 の全ルータへフラッディング"
      - "[[TLV 134  10.255.0.3]] [[TLV 22  P2  TE 10  100M]]"
  - panel: PE1
    sub: ヘッドエンド
    items:
      - say: ["~TE トポロジ: 6 台と 16 個の片道のリンク。これもその 1 つ"]
      - ref: 1
        head: "**CSPF の 1 段目: 合わない枝を落とす**(95 Mbps を要求)"
        match:
          - ["PE1→P1", false, "残り 90 以下: 落とす"]
          - ["P1→P2", false, "残り 90 以下: 落とす"]
          - ["P2→PE2", false, "残り 90 以下: 落とす"]
          - ["PE1→P3, P3→P4, P4→PE2", true, "95 が入る: 残す"]
      - say: ["~CSPF の 2 段目: 残りで SPF(TE メトリック)", "~PE1 → P3 → P4 → PE2、重み 60"]
  - {wire: "[[10.0.15.5  10.0.56.6  10.0.26.2  10.255.0.2]] _ホップの並びを RSVP へ"}
  - aside: "③ が無いと(IS-IS が P1 の TE の情報を運ばない)"
    say: ["~P1 のリンクは PE1 の TE トポロジに届かず、CSPF は使えない"]
  - aside: "トンネルが ① を超えて求めると(200 Mbps)"
    say: ["~全部のリンクが落ちる → `No path to destination, 10.255.0.2 (node unreachable)`"]
:::

P1 にはコアのインターフェイスが 3 つあるので、どちらの一覧も 3 行ずつです。ほかの IOS XR のルータも、自分のインターフェイスで
同じ形です。`rsvp` と `mpls traffic-eng` は別の塊で、それぞれにインターフェイスを書きます。

:::config fold P1 — コアの 3 本を TE のリンクにし、それぞれ 100 Mbps を予約できるようにする
rsvp                                          ## ① 予約できる帯域。インターフェイスごとに kbit/s で書く
 interface GigabitEthernet0/0/0/0
  bandwidth 100000
 !
 interface GigabitEthernet0/0/0/1
  bandwidth 100000
 !
 interface GigabitEthernet0/0/0/2
  bandwidth 100000
 !
!
mpls traffic-eng                              ## ② ここに並べたインターフェイスが TE のリンクになる
 interface GigabitEthernet0/0/0/0
 !
 interface GigabitEthernet0/0/0/1
 !
 interface GigabitEthernet0/0/0/2
 !
!
router isis CORE
 address-family ipv4 unicast
  metric-style wide                           ## ③ TLV 22 を使う(この盤面は初めから入っている)
  mpls traffic-eng level-2-only               ## ③ レベル 2 の LSP に TE の情報を載せる
  mpls traffic-eng router-id Loopback0        ## ④ TE ルータ ID(TLV 134)
 !
!
:::

2.6 節の TE メトリックとメトリックの種類は、どちらも 1 行です。`admin-weight` はその向きの出口のインターフェイスに、
`path-selection metric` はトンネルに書きます。

:::config P1 と PE1 — 片方の向きの TE メトリックと、IGP のメトリックを使うトンネル
mpls traffic-eng
 interface GigabitEthernet0/0/0/1
  admin-weight 100                            ## P1 で: P1→P2 の TE メトリック。IGP のメトリックは 10 のまま
 !
!
interface tunnel-te1
 path-selection metric igp                    ## PE1 で: このトンネルは IGP のメトリックを足し合わせる
!
:::

:::drill xr-m15-1 xr-m15-2 xr-m15-12

### 3.2 IOS XE の設定例

IOS XE では、インターフェイスの下に書くものが増えます。`mpls traffic-eng tunnels` はグローバルと各インターフェイスの
2 か所に書き、RSVP の帯域はインターフェイスのコマンドで、IS-IS のコマンドは `router isis` の直下です。

:::config fold P3 — 同じ 4 つの塊を IOS XE で
mpls traffic-eng tunnels                      ## ② ルータで TE を有効にする
!
interface Ethernet0/0
 mpls traffic-eng tunnels                     ## ② このインターフェイスを TE のリンクにする
 ip rsvp bandwidth 100000                     ## ① 予約できる帯域(kbit/s)
!
interface Ethernet0/1
 mpls traffic-eng tunnels                     ## ②
 ip rsvp bandwidth 100000                     ## ①
!
interface Ethernet0/2
 mpls traffic-eng tunnels                     ## ②
 ip rsvp bandwidth 100000                     ## ①
!
router isis CORE
 metric-style wide                            ## ③ TLV 22 を使う(この盤面は初めから入っている)
 mpls traffic-eng router-id Loopback0         ## ④ TE ルータ ID(TLV 134)
 mpls traffic-eng level-2                     ## ③ レベル 2 の LSP に TE の情報を載せる
!
:::

| 何をするか | IOS XR | IOS XE |
|---|---|---|
| 予約できる帯域 | `rsvp` → `interface …` → `bandwidth 100000` | インターフェイスの `ip rsvp bandwidth 100000` |
| リンクの TE | `mpls traffic-eng` → `interface …` | グローバルとインターフェイスの `mpls traffic-eng tunnels` |
| IS-IS に運ばせる | アドレス ファミリの `mpls traffic-eng level-2-only` | `router isis` の `mpls traffic-eng level-2` |
| TE ルータ ID | アドレス ファミリの `mpls traffic-eng router-id Loopback0` | `router isis` の `mpls traffic-eng router-id Loopback0` |
| リンクの TE メトリック | `mpls traffic-eng` → `interface …` の `admin-weight` | インターフェイスの `mpls traffic-eng administrative-weight` |

### 3.3 出力の読み方

**`show rsvp interface`**: インターフェイスごとの予約できる量(`MaxBW`)と、今予約されている量(`Allocated`)です。IOS XE では
`show ip rsvp interface` です。

```console
RP/0/RP0/CPU0:PE1#show rsvp interface
...
Interface                 MaxBW (bps)  MaxFlow (bps) Allocated (bps)      MaxSub (bps)
------------------------- ------------ ------------- -------------------- -------------
GigabitEthernet0/0/0/0           100M           100M             0 (  0%)            0
GigabitEthernet0/0/0/1           100M           100M             0 (  0%)            0
P3#show ip rsvp interface
interface    rsvp       allocated  i/f max  flow max sub max  VRF
Et0/0        ena        0          100M     100M     0
Et0/1        ena        0          100M     100M     0
Et0/2        ena        0          100M     100M     0
```

**`show mpls traffic-eng link-management summary`**: このルータが TE のリンクを広告しているかを見ます。PE1 にはリンクが 2 本
あり、どちらもフラッディング済みで、IGP の隣接は 2 つです。

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng link-management summary
...
  System Information::
      Links Count         : 2 (Maximum Links Supported 800)
      Flooding System     : enabled
      IGP Areas Count     : 1

  IGP Areas
  ----------

  IGP Area[1]:: IS-IS CORE level 2
      Flooding Protocol   : IS-IS
      Flooding Status     : flooded
      Periodic Flooding   : enabled (every 180 seconds)
      Flooded Links       : 2
      IGP System ID       : 0100.0000.0001
      MPLS TE Router ID   : 10.255.0.1
      IGP Neighbors       : 2
```

**`show mpls traffic-eng topology brief`**: CSPF が読む表です。ルータ(`MPLS TE Id`)と `Link[…]` の数を数え、リンクごとの
メトリックと帯域を読みます。次は PE1 から見た P3 のリンクの 1 つです。2.2 節のとおり、`Physical BW` は 10 Mbps、
`Max Reservable BW Global` は 100 Mbps です。

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng topology brief
...
IGP Id: 0100.0000.0005.00, MPLS TE Id: 10.255.0.5 Router Node  (IS-IS CORE level-2)
...
  Link[0]:Point-to-Point, Nbr IGP Id:0100.0000.0001.00, Nbr Node Id:1, gen:18
      Frag Id:0, Intf Address:10.0.15.5, Intf Id:0
      Nbr Intf Address:10.0.15.1, Nbr Intf Id:0
      TE Metric:20, IGP Metric:20
...
      Physical BW:10000 (kbps), Max Reservable BW Global:100000 (kbps)
```

| コマンド | 何を見るか |
|---|---|
| `show rsvp interface`(IOS XE は `show ip rsvp interface`) | `MaxBW`、`Allocated` |
| `show mpls traffic-eng link-management summary` | `Flooding Status`、`Flooded Links`、`MPLS TE Router ID` |
| `show mpls traffic-eng topology brief` | `MPLS TE Id` が 6 つ、`Link[…]` が 16 個、`TE Metric`、`Max Reservable BW Global` |
| `show isis database verbose <LSP>` | `Router ID` と、各 `IS-Extended` の下の sub-TLV の行 |
| `show mpls traffic-eng topology path destination <アドレス> bandwidth <kbps>` | 今なら CSPF がどの道を選ぶか(`metric` と `Hop` の行) |

:::try
TE メトリックが、IGP を動かさずに道だけを動かすところを見ます。課題 M15-1 の後に行い、最後にメトリックを元に戻します。

1. PE1 で `show mpls traffic-eng topology path destination 10.255.0.2 bandwidth 1000` を実行し、`metric` とホップを控えます。
2. P1 の `mpls traffic-eng`、`interface GigabitEthernet0/0/0/1` の下に `admin-weight 100` を設定してコミットします。
3. 15 秒ほど待って、PE1 で同じコマンドと `show route 10.255.0.2/32` を実行します。CSPF の答えは変わり、IGP の経路は変わりません。
4. P1 で `no admin-weight` を入れてコミットし、元に戻します。
:::

### 3.4 落とし穴

- **1 本のリンクに 2 つの塊(IOS XR)**: 帯域は `rsvp` の下、TE のリンクは `mpls traffic-eng` の下で、それぞれに
  インターフェイスを書く。
- **ナロー メトリック**: TLV 2 には sub-TLV を置く場所がない。TE には `metric-style wide` が要る(このラボは入っている)。
- **片側だけ**: 各向きは、その向きの出口のルータが広告する。P1 だけに設定すると、P2→P1 の向きが TE トポロジに出ない。
- **予約できる帯域は容量ではない**: `Max Reservable BW Global` は設定した数字で、リンクの速度より大きくてもよい(P3 の
  リンクは物理 10 Mbps、予約できる帯域 100 Mbps)。
- **単位**: `bandwidth` と `ip rsvp bandwidth` は kbit/s。OSPF の LSA の表示はバイト毎秒。
- **メトリックが 2 つ**: `admin-weight` が動かすのは TE の道だけ。トンネルの `path weight` がおかしく見えたら、
  `Metric Type` を確かめ、`TE Metric` と `IGP Metric` を比べる。
- **IOS XE の `Unsupported`**: P3 の `show isis database verbose` では、P1 の各リンクの最後に
  `Sub TLV code: 252 (Unsupported)` の行が出る。それでも P3 の TE トポロジは 6 台・16 個そろう。
- **計算と確立は別**: `show mpls traffic-eng topology path` は質問にすぎない。既に張られたトンネルは、再最適化まで動かない。

ラボ **XRT-18** で課題 M15-1 に取り組みます。ラボの初めの状態では、コアは IS-IS だけで、TE も RSVP もトンネルもありません。

<p class="tolab"><a href="/_learn?id=XRT-18">ワークスペースでラボ XRT-18 を開く</a> — <a href="g1-m15-practice.html">課題 M15-1</a></p>

:::note
このページの出力は、XRT-18 と同じルータ・アドレス・IS-IS のメトリックを持ち、どのリンクも 100 Mbps を予約できる盤面で取得しました
(PE1 は IOS XRv 9000 26.1.1、PE2・P1・P2 は IOS XRd 26.1.1、P3・P4 は IOS XE 17.15 の IOL)。
2.3 節の OSPF の出力は、同じ盤面で IS-IS の代わりに OSPF を動かしたもので、P1→PE1 の向きです。
2.5 節の 95 Mbps のトンネル: 上の道に 10 Mbps のトンネルがあり、P3 発の 5 Mbps のトンネルも P1→P2 を通っていました(そこの予約は
15 Mbps)。10 Mbps のトンネルを上の道へ戻した直後に設定すると、最初は `No path to destination, 10.255.0.2 (bw)` で、約 1 分後に
up しました。この遅れの原因は確かめていません。
1.2 節の 4 本の同点と P1 のコスト 40 は、盤面のメトリックからの計算で、機器の IGP のメトリックは変えていません。2.6 節の
`Path Setup` の出力は、P1→P2 の TE メトリックを 100 にして 10 Mbps で計算したものです。
出典: RFC 5305(TLV 22、TLV 134、sub-TLV 3・6・8・9・10・11・18、その単位、既定のメトリックへのフォールバック、オーバーサブスクリプションの
ためにリンクの帯域を超える予約可能帯域)。RFC 5307(sub-TLV 4)。RFC 3630(Type 10、Opaque Type 1、LSA ごとにトップレベルの TLV が 1 つ、
Router Address と Link の TLV)。MPLS Configuration Guide for Cisco ASR 9000 Series Routers, IOS XR 24.x と 26.x の「Implementing MPLS
Traffic Engineering」(フラッディングされた情報によるヘッドエンドでの道の計算、インターフェイスでの TE の有効化)。ASR 9000 MPLS Command
Reference(既定の道の選択のメトリックが TE メトリックであること)。MPLS Configuration Guide, Cisco IOS XE 17.x の「MPLS Traffic Engineering
and Enhancements」(`metric-style wide`、`mpls traffic-eng level-2`、`mpls traffic-eng router-id`、`mpls traffic-eng tunnels`、
`ip rsvp bandwidth`)。Cisco IOS MPLS Command Reference(`mpls traffic-eng administrative-weight`。P3 でも実行し、LSP に載ることを確かめました)。
いずれも 2026 年 11 月に確認。
次は実測によるものです: 設定した IOS XR の IS-IS のコマンド、両機種の LSP の中身、TE トポロジの 16 個の項目、枝が落ちる場合と届かない場合、
トンネルが再最適化まで元の道にとどまること。
出力の行と TLV・sub-TLV の番号の対応は、RFC の定義と出力の項目名・値を突き合わせたものです。機器が番号を表示するわけではありません。
文書に記述が無い所: 確かめた Cisco の文書に、CSPF の同点の比較の順序は書かれていません。`Tiebreaker: Min-fill (default)` は機器の表示です。
IOS XE が 252 と報告する sub-TLV の中身は確かめていません。
:::
