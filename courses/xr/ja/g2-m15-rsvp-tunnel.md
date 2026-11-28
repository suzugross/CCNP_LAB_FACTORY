# M15 — トンネルを張る: RSVP とトラフィックの誘導

このページでは、計算しただけの道を、トラフィックが通る道にします。TE トンネルとは何か、RSVP がそれを 1 ホップずつ
シグナリングしてラベルを配る仕組み、トンネルにトラフィックを入れる 3 つの手を扱います。

ブループリントの 3.2 の一部で、ラボ XRT-18 の課題 M15-2 で使います。IGP の拡張と CSPF は
[TE の土台](g0-m15-igp-cspf.html)、明示経路・帯域・アフィニティ・優先度・再最適化は
[道を選ぶ](g4-m15-constraints.html)、保護は [Fast Reroute](g6-m15-frr.html) のページで扱います。

## 1. 何が嬉しいのか

### 1.1 困りごと: 道は計算できるのに、誰も乗っていない

XRT-18 のコアは IS-IS を動かす 6 台で、リンクの数字はメトリックです。PE1 と PE2 の間には、P1 と P2 を通る上の道(合計 30)と、
P3 と P4 を通る下の道(合計 60)があり、P1─P3 と P2─P4 が 2 つの道をつないでいます。CE1 と CE2 は顧客です。

:::topo
nodes:
  CE1: {at: [0, 1], kind: host, label: "CE1"}
  PE1: {at: [1.8, 1], label: "PE1"}
  P1: {at: [3.7, 0], label: "P1"}
  P2: {at: [5.7, 0], label: "P2"}
  P3: {at: [3.7, 2], label: "P3"}
  P4: {at: [5.7, 2], label: "P4"}
  PE2: {at: [7.6, 1], label: "PE2"}
  CE2: {at: [9.4, 1], kind: host, label: "CE2"}
links:
  - {a: CE1, b: PE1, label: "172.16.1.0/24"}
  - {a: PE1, b: P1, label: "10"}
  - {a: P1, b: P2, label: "10"}
  - {a: P2, b: PE2, label: "10"}
  - {a: PE1, b: P3, label: "20"}
  - {a: P3, b: P4, label: "20"}
  - {a: P4, b: PE2, label: "20"}
  - {a: P1, b: P3, label: "10"}
  - {a: P2, b: P4, label: "10"}
  - {a: PE2, b: CE2, label: "172.16.2.0/24"}
:::

[TE の土台](g0-m15-igp-cspf.html)を終えると、コアのどのルータも TE トポロジを知り、PE1 は制約つきで道を計算できます。
パケットのほうは、その話を聞いていません。CE1 のトラフィックは、今も IGP の最短経路を 1 ホップずつ、素の IP で進みます。

```console
CE1#traceroute 172.16.2.1 source 172.16.1.1 probe 1 timeout 2
Type escape sequence to abort.
Tracing the route to 172.16.2.1
VRF info: (vrf in name/id, vrf out name/id)
  1 172.16.1.254 2 msec
  2 10.0.13.3 1 msec
  3 10.0.34.4 2 msec
  4 10.0.24.2 2 msec
  5 172.16.2.1 3 msec
```

IP の転送には、ここで 2 つの限界があります。ルータはそれぞれ自分で決めるので、PE1 は P1 に「こちらへ送れ」と指示できません。
そして宛先だけで決めるので、同じ宛先へのトラフィックは、何を必要としていても同じ道を通ります。

### 1.2 それ以前の手: メトリックを曲げる

リンクのメトリックを上げれば、トラフィックはそのリンクから移ります。ただし移るのは全部で、そのリンクを最短経路に使っていた
すべてのルータで起きます。CE1 のトラフィックだけを動かすことはできず、移った先の道に何かを予約することもできません。

静的経路なら 1 つの宛先を置けますが、道の上のルータすべてに書き、道を変えるたびに全部書き直します。ホップの数だけ作者がいる
経路です。

### 1.3 答え: 入口が道を決め、ラベルで固定する

- **入口が決める**: PE1 が道全体を計算するか、指定されます。道の上のルータはそれに従い、自分では計算しません。
- **RSVP が敷く**: メッセージが道に沿って進み、帯域を予約し、ホップごとにラベルを配ります。
- **ラベルがパケットを運ぶ**: PE1 が最初のラベルを積むと、P1 と P2 はラベルで転送し、宛先アドレスを使いません。
- **何を入れるかは自分で選ぶ**: トンネルは、何かを経路で向けるまで何も運びません(2.6 節)。

## 2. 仕組み

このページでは、PE1 から PE2 への 1 本のトンネル tunnel-te1(上の道・10 Mbps を要求)を追います。2.1〜2.5 節でトンネルを
立ち上げ、2.6〜2.9 節でトラフィックを入れます。

### 2.1 TE トンネルは片方向の LSP

TE トンネルは、入口のルータが意図して張る LSP(Label Switched Path)です。その上で、ルータは 3 つの役割のどれかを
受け持ちます。

- **ヘッドエンド**: トンネルの始点(PE1)。トンネルが設定にあるのはこのルータだけです。道を計算し、シグナリングを
  始めます。
- **ミッドポイント**: 途中のルータ(P1 と P2)。トンネルの設定は持たず、RSVP でトンネルのことを知ります。
- **テール**: トンネルの終点(PE2)。こちらもトンネルの設定は持ちません。

:::topo
nodes:
  CE1: {at: [0, 1], kind: host, label: "CE1"}
  PE1: {at: [1.8, 1], label: "PE1 (ヘッドエンド)"}
  P1: {at: [3.7, 0], label: "P1 (ミッドポイント)"}
  P2: {at: [5.7, 0], label: "P2 (ミッドポイント)"}
  P3: {at: [3.7, 2], label: "P3"}
  P4: {at: [5.7, 2], label: "P4"}
  PE2: {at: [7.6, 1], label: "PE2 (テール)"}
  CE2: {at: [9.4, 1], kind: host, label: "CE2"}
links:
  - {a: CE1, b: PE1, style: dashed}
  - {a: PE1, b: P1, label: "tunnel-te1 →"}
  - {a: P1, b: P2, label: "tunnel-te1 →"}
  - {a: P2, b: PE2, label: "tunnel-te1 →"}
  - {a: PE1, b: P3, style: dashed}
  - {a: P3, b: P4, style: dashed}
  - {a: P4, b: PE2, style: dashed}
  - {a: P1, b: P3, style: dashed}
  - {a: P2, b: P4, style: dashed}
  - {a: PE2, b: CE2, style: dashed}
:::

どのルータの表示も、トンネルを自分の役割で数えます。P1 はミッドポイント、PE2 はテールとして 1 本です。

```console
RP/0/RP0/CPU0:P1#show mpls traffic-eng tunnels brief

                     TUNNEL NAME         DESTINATION      STATUS  STATE
                          PE1_t1          10.255.0.2          up  up
Displayed 0 (of 0) heads, 1 (of 1) midpoints, 0 (of 0) tails
Displayed 0 up, 0 down, 0 recovering, 0 recovered heads
RP/0/RP0/CPU0:PE2#show mpls traffic-eng tunnels brief

                     TUNNEL NAME         DESTINATION      STATUS  STATE
                          PE1_t1          10.255.0.2          up  up
Displayed 0 (of 0) heads, 0 (of 0) midpoints, 1 (of 1) tails
Displayed 0 up, 0 down, 0 recovering, 0 recovered heads
```

トンネルは片方向です。PE1 から PE2 への tunnel-te1 が上がっていても、PE2 から CE1 のネットワークへは、IGP の経路で物理
インターフェイスから出ます。PE1 から PE2 へのトンネルは、PE2 から PE1 について何も約束していません。

```console
RP/0/RP0/CPU0:PE2#show route 172.16.1.0/24

Routing entry for 172.16.1.0/24
  Known via "isis CORE", distance 115, metric 30, type level-2
  Installed Nov 23 09:27:19.543 for 00:05:00
  Routing Descriptor Blocks
    10.0.24.4, from 10.255.0.1, via GigabitEthernet0/0/0/0
      Route metric is 30
  No advertising protos. 
```

### 2.2 Path は下流へ: トンネルを予告する

道が決まると、PE1 は RSVP の **Path** メッセージを、その道に沿って 1 ホップずつ PE2 へ送ります。Path は、下流の各ルータに
何を張るのかを伝えます。運ぶオブジェクトは次のとおりです。

| オブジェクト | 運ぶもの | このトンネルでは |
|---|---|---|
| SESSION | トンネルの識別: 宛先、トンネル ID、拡張トンネル ID | 10.255.0.2、1、10.255.0.1 |
| SENDER_TEMPLATE | ヘッドエンドのアドレスと LSP ID | 10.255.0.1、LSP 2 |
| SENDER_TSPEC | 要求する帯域 | 10 Mbps |
| LABEL_REQUEST | このトンネル用のラベルの要求 | あり |
| ERO | 道(ホップの並び) | 10.0.13.3、10.0.34.4、10.0.24.2、10.255.0.2 |
| SESSION_ATTRIBUTE | セットアップ優先度とホールド優先度、保護のフラグ、トンネルの名前 | 7 と 7、なし、PE1_t1 |

**ERO**(Explicit Route Object)は、道を書き出したものです。`Strict` は、次のホップが直接つながっていることを求めます。
各ルータは通過済みの項目を外してから Path を次へ送ります。PE1 が送る項目は 4 つ、PE2 に届く ERO は 2 つで、どちらも
PE2 自身のアドレスです。道案内の最後は「ここです」しか書いてありません。

```console
RP/0/RP0/CPU0:PE1#show rsvp session detail
SESSION: IPv4-LSP Addr: 10.255.0.2, TunID: 1, ExtID: 10.255.0.1
...
 LSPId: 2
 Tunnel Name: PE1_t1
  RSVP Path Info:
...
   Explicit Route:
     Strict, 10.0.13.3/32
     Strict, 10.0.34.4/32
     Strict, 10.0.24.2/32
     Strict, 10.255.0.2/32
...
RP/0/RP0/CPU0:PE2#show mpls traffic-eng tunnels 1 detail
...
LSP Tunnel 10.255.0.1 1 [2] is signalled, Signaling State: up
  Tunnel Name: PE1_t1 Tunnel Role: Tail
...
      Incoming:
        Explicit Route:
          Strict, 10.0.24.2
          Strict, 10.255.0.2
```

### 2.3 Resv は上流へ: ラベルは下流が割り当てる

Path が PE2 に届くと、PE2 は **Resv** メッセージで応え、Resv は同じホップを逆にたどります。RSVP で各ホップの予約を
確定するのは Resv です。IOS XR は Path が通った時点で帯域を短い間保持することがあります(`BW HELD` の列。保持時間は 15 秒)。Resv は **LABEL** オブジェクトも運びます。Resv の送り手が、このトンネルで受け取りたい
ラベルです。つまりラベルは必ず上流へ流れ、それを受け取る側のルータが決めます。

PE2 から順にさかのぼります。

- **PE2** は P2 に、ラベルは要らないと `implicit-null` で伝えます(2.4 節)。
- **P2** は 24000 を割り当て、「入り 24000、出 Pop」を入れて、24000 を載せた Resv を P1 へ送ります。
- **P1** も自分の 24000 を割り当て、「入り 24000、出 24000」を入れて、24000 を載せた Resv を PE1 へ送ります。
- **PE1** は 24000 を受け取ります。これが PE1 の積むラベルです。

```console
RP/0/RP0/CPU0:PE1#show mpls forwarding
Local  Outgoing    Prefix             Outgoing     Next Hop        Bytes       
Label  Label       or ID              Interface                    Switched    
------ ----------- ------------------ ------------ --------------- ------------
24000  24000       TE: 1              Gi0/0/0/0    10.0.13.3       0           
RP/0/RP0/CPU0:P1#show mpls forwarding
...
24000  24000       TE: 1              Gi0/0/0/1    10.0.34.4       0           
RP/0/RP0/CPU0:P2#show mpls forwarding
...
24000  Pop         TE: 1              Gi0/0/0/1    10.0.24.2       0           
```

上の数字はどれも 24000 ですが、1 つのラベルではありません。P2 の 24000 は P2 が、P1 の 24000 は P1 が選んだもので、それぞれ
選んだルータに届いた時にだけ意味を持ちます。PE1 の行は `Outgoing Label` の列を読みます。その 24000 が PE1 の積むラベルです。
番号が同じなだけの他人です。

### 2.4 PHP: 1 つ手前でラベルを外す

PE2 はトンネルの終点なので、届いたラベルは外されるだけで、そのあと PE2 が IP アドレスを引きます。1 パケットに 2 回の検索です。
**PHP**(Penultimate Hop Popping)では、PE2 が `implicit-null` を伝え、1 つ手前の P2 がラベルを外します。PE2 には素の IP が届き、
検索は 1 回で済みます。

```console
RP/0/RP0/CPU0:PE2#show mpls traffic-eng tunnels 1 detail
...
LSP Tunnel 10.255.0.1 1 [2] is signalled, Signaling State: up
  Tunnel Name: PE1_t1 Tunnel Role: Tail
  InLabel: GigabitEthernet0/0/0/0, implicit-null
```

2.3 節の P2 の `Pop` が、この話のもう半分です。PE2 のラベルの要求は、ラベルは要らないという要求です。

### 2.5 ソフト ステート: 更新されないものは消える

RSVP は状態を**ソフト ステート**として持ちます。各ルータが持つ Path と Resv の状態は永続ではなく、隣どうしが一定の間隔で
Path と Resv を送り直し、更新の止まった状態は時間切れで消えます。十分に黙っていれば、トンネルはなくなります。

文書によれば、IOS XR の既定は 45 秒ごとの更新で、取りこぼしは 4 回まで許容します。RFC 2205 の推奨は 30 秒です。更新の詳しい話は
[付録](g8-m15-appendix.html)にあります。

確立に使う 2 つのほかに、RSVP には、時間切れを待たずに状態を消したり、エラーを伝えたりするメッセージが 4 つあります。

| メッセージ | 向き | すること |
|---|---|---|
| Path | 下流へ | パスの状態を作り、更新する |
| Resv | 上流へ | 予約し、ラベルを運び、予約を更新する |
| PathTear | 下流へ | パスの状態を消す |
| ResvTear | 上流へ | 予約を消す |
| PathErr | 上流へ | パスのエラーをヘッドエンドの方へ伝える |
| ResvErr | 下流へ | 予約のエラーをテールの方へ伝える |

### 2.6 上がったトンネルは、何も運ばない

トンネルは上がりましたが、CE1 のトラフィックは動いていません。`AutoRoute` は `disabled` で、CE2 のネットワークへの経路は
今も物理インターフェイスから P1 へ向かう IS-IS の経路です。道路は開通しましたが、車は 1 台も来ていません。

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 1 detail
...
    Admin:    up Oper:   up   Path:  valid   Signalling: connected
...
    AutoRoute: disabled  LockDown: disabled   Policy class: not set
...
RP/0/RP0/CPU0:PE1#show route 172.16.2.0/24

Routing entry for 172.16.2.0/24
  Known via "isis CORE", distance 115, metric 30, type level-2
  Installed Nov 23 09:27:26.520 for 00:03:33
  Routing Descriptor Blocks
    10.0.13.3, from 10.255.0.2, via GigabitEthernet0/0/0/0
      Route metric is 30
  No advertising protos. 
```

トラフィックを入れる手は 3 つあります。違いは、何がトンネルに入るかと、ほかの誰がそれを知るかです。

### 2.7 autoroute announce: ヘッドエンドだけが知る近道

`autoroute announce` は、ヘッドエンドの IGP に、テールとテールの先にある宛先のネクスト ホップとしてトンネルを使わせます。
経路は IS-IS の経路のままで、メトリックも同じ 30 です。変わるのはネクスト ホップです。P2 のループバックは道の上にありますが、
テールの先ではないので、物理インターフェイスのままです。

```console
RP/0/RP0/CPU0:PE1#show route 172.16.2.0/24

Routing entry for 172.16.2.0/24
  Known via "isis CORE", distance 115, metric 30, type level-2
  Installed Nov 23 09:31:46.915 for 00:00:19
  Routing Descriptor Blocks
    10.255.0.2, from 10.255.0.2, via tunnel-te1
      Route metric is 30
  No advertising protos. 
RP/0/RP0/CPU0:PE1#show route 10.255.0.4/32

Routing entry for 10.255.0.4/32
  Known via "isis CORE", distance 115, metric 20, type level-2
  Installed Nov 23 09:27:26.520 for 00:04:40
  Routing Descriptor Blocks
    10.0.13.3, from 10.255.0.4, via GigabitEthernet0/0/0/0
      Route metric is 20
  No advertising protos. 
```

このことは広告されません。P3 から読んだ PE1 の LSP は、変更の前と後でシーケンス番号もチェックサムも同じで(下の 1 つ目が前、
2 つ目が後)、P3 の CE2 のネットワークへの経路も P1 経由のままです。PE1 は近道を見つけて、誰にも言っていません。

```console
P3#show isis database verbose PE1.00-00
...
LSPID                 LSP Seq Num  LSP Checksum  LSP Holdtime/Rcvd      ATT/P/OL
PE1.00-00             0x00000008   0x5A1F                1196/1200      0/0/0
...
P3#show isis database verbose PE1.00-00
...
LSPID                 LSP Seq Num  LSP Checksum  LSP Holdtime/Rcvd      ATT/P/OL
PE1.00-00             0x00000008   0x5A1F                1170/1200      0/0/0
...
  Metric: 10         IS-Extended P1.00
...
  Metric: 20         IS-Extended P3.00
...
P3#show ip route 172.16.2.0
Routing entry for 172.16.2.0/24
  Known via "isis", distance 115, metric 30, type level-2
  Redistributing via isis CORE
  Last update from 10.0.35.3 on Ethernet0/1, 00:12:42 ago
  Routing Descriptor Blocks:
  * 10.0.35.3, from 10.255.0.2, 00:12:42 ago, via Ethernet0/1
      Route metric is 30, traffic share count is 1
```

### 2.8 静的経路: 1 つの宛先だけを入れる

静的経路は、出口にトンネルを指定できます。トンネルに入るのはその宛先だけで、ほかの経路には影響しません。経路の表示は
`Known via "static", distance 1, metric 0 (connected)` と `directly connected, via tunnel-te1` です。

autoroute と同じく、ヘッドエンドの中だけの話です。静的経路は IGP に広告されないので、ほかのルータは何も聞かされず、
何も変えません。

### 2.9 forwarding adjacency: トンネルを IGP のリンクにする

`forwarding-adjacency`(FA)は、トンネルをヘッドエンドとテールの間のリンクとして IGP に広告します。autoroute と違い、ほかの
ルータにも見え、SPF で使えます。

両端に必要です。PE1 だけに入れると、PE1 の LSP には隣接 PE2 が載りますが、PE2 の LSP に PE1 は載らず、P1 の PE2 への経路も
変わりません。SPF は両端から広告されたリンクだけを使うので、片側だけの広告はただのうわさです。

```console
P3#show isis database verbose PE1.00-00
...
  Metric: 10         IS-Extended PE2.00
  Metric: 10         IS-Extended P1.00
...
  Metric: 20         IS-Extended P3.00
...
P3#show isis database verbose PE2.00-00
...
  Metric: 10         IS-Extended P2.00
...
  Metric: 20         IS-Extended P4.00
...
RP/0/RP0/CPU0:P1#show route 10.255.0.2/32
...
  Known via "isis CORE", distance 115, metric 20, type level-2
...
    10.0.34.4, from 10.255.0.2, via GigabitEthernet0/0/0/1
```

両端に入れると、どちらの LSP にも相手が載ります。メトリックは 10 で、物理リンクにある TE の sub-TLV は付いていません。P1 には
PE2 への等コストの道が 2 つできます。P2 経由(10 + 10)と、PE1 とトンネル経由(10 + 10)です。

```console
P3#show isis database verbose PE1.00-00
...
  Metric: 10         IS-Extended PE2.00
  Metric: 10         IS-Extended P1.00
    Local Interface ID: 6, Remote Interface ID: 3
    Interface IP Address: 10.0.13.1
    Neighbor IP Address: 10.0.13.3
...
P3#show isis database verbose PE2.00-00
...
  Metric: 10         IS-Extended PE1.00
  Metric: 10         IS-Extended P2.00
    Local Interface ID: 3, Remote Interface ID: 4
    Interface IP Address: 10.0.24.2
    Neighbor IP Address: 10.0.24.4
...
RP/0/RP0/CPU0:P1#show route 10.255.0.2/32
...
  Known via "isis CORE", distance 115, metric 20, type level-2
...
    10.0.13.1, from 10.255.0.2, via GigabitEthernet0/0/0/0
...
    10.0.34.4, from 10.255.0.2, via GigabitEthernet0/0/0/1
```

隣接のメトリックは 10 で、乗っている上の道のメトリックは 30 です。だから P1 は、PE1 とトンネルを PE2 への道に数えます。
トンネル自身の道が P1 を通っていれば、P1 が PE1 へ渡した分は、ラベルを積まれて P1 へ戻ってきます。P1 を 2 回訪ねる、丁寧な
遠回りです。

3 つの手を並べます。

| | `autoroute announce` | 静的経路 | forwarding adjacency |
|---|---|---|---|
| トンネルに入るもの | テールとその先の宛先 | 書いた宛先だけ | SPF がそのリンクへ向けたもの |
| 使うルータ | ヘッドエンド | ヘッドエンド | IGP のどのルータも |
| LSP に出るか | 出ない | 出ない | 隣接として出る |
| 設定する場所 | ヘッドエンド | ヘッドエンド | 両端(向きごとに 1 本) |

## 3. IOS XR での設定

### 3.1 トンネルと autoroute

トンネルの土台は、[TE の土台](g0-m15-igp-cspf.html)で入れた、コアの全インターフェイスの TE と RSVP の設定です。その上の設定は
4 つの塊で、次の順に効きます。① PE1 が道を計算する。② 帯域を要求し、RSVP がトンネルを上げる。③ `autoroute announce` が
トラフィックを入れる。④ PE2 が帰りの分を同じように作る。

図は、1 本のトンネルが上がる所と、そこを 1 つのパケットが通る所を追います。図の番号は、下の設定例の注記の番号と同じです。
図の番号にカーソルを置くと(スマホでは押すと)、その部分の設定が出ます。

:::walk
legend: "上半分: tunnel-te1 が上がる(Path が下り、Resv が戻る)。下半分: CE1 から CE2 へのパケットが乗る。青い番号: 設定の塊。"
rows:
  - panel: PE1
    sub: ヘッドエンド
    items:
      - ref: 1
        head: "**道** `destination 10.255.0.2`・`path-option 10 dynamic`"
        say: ["CSPF が PE1 → P1 → P2 → PE2 を選び、ERO に書く"]
      - ref: 2
        head: "**帯域** `signalled-bandwidth 10000`"
        say: ["10 Mbps を Path に載せる"]
  - wire:
      - "[[Path  LABEL_REQUEST  ERO: P1 P2 PE2]] _下流へ"
      - "[[SESSION_ATTRIBUTE  7/7  PE1_t1]] _優先度と名前"
  - {node: P1, say: ["~ミッドポイント。トンネルの設定はない", "~ERO から自分を外して Path を次へ"]}
  - wire:
      - "[[Path  LABEL_REQUEST  ERO: P2 PE2]] _下流へ"
      - "[[SESSION_ATTRIBUTE  7/7  PE1_t1]]"
  - {node: P2, say: ["~ミッドポイント。同じことをする"]}
  - wire:
      - "[[Path  LABEL_REQUEST  ERO: PE2]] _下流へ"
      - "[[SESSION_ATTRIBUTE  7/7  PE1_t1]]"
  - {node: PE2, say: ["~テール。Path はここまで。Resv を返す", "~P2 にラベルは要らないと伝える: implicit-null"]}
  - {wire: "[[Resv  LABEL implicit-null]] _上流へ。PE2 → P2"}
  - {node: P2, say: ["~24000 を割り当てる。入り 24000、出 Pop"]}
  - {wire: "[[Resv  LABEL 24000]] _上流へ。P2 → P1"}
  - {node: P1, say: ["~自分の 24000 を割り当てる。入り 24000、出 24000"]}
  - {wire: "[[Resv  LABEL 24000]] _上流へ。P1 → PE1"}
  - panel: PE1
    sub: ヘッドエンド(トンネルが上がった後)
    items:
      - ref: 3
        head: "**トラフィックを入れる** `autoroute announce`"
        say: ["テールとその先の宛先が tunnel-te1 を使う"]
      - say: ["[[IP 172.16.1.1 → 172.16.2.1]] _CE1 から届く"]
      - ref: 3
        head: "**172.16.2.1 の経路を引く**"
        match:
          - ["172.16.2.0/24 via tunnel-te1", true, "当たる → 24000 を積む"]
  - {wire: "[[=24000]] [[IP → 172.16.2.1]] _P1 へ"}
  - {node: P1, say: ["~ラベルで付け替える: 24000 → 24000"]}
  - {wire: "[[=24000]] [[IP → 172.16.2.1]] _P2 へ"}
  - {node: P2, say: ["~ラベルを外す(PHP)"]}
  - {wire: "[[IP → 172.16.2.1]] _PE2 へ。ラベルなし"}
  - {node: PE2, say: ["~IP を 1 回引いて CE2 へ"]}
  - aside: "③ が無いと"
    say: ["~トンネルは上がったまま空。CE1 のパケットは素の IP で IGP の道を進む"]
  - aside: "④ が無いと(PE2 からのトンネルなし)"
    say: ["~CE2 からの帰りは IGP の道を進む"]
:::

PE1 にトンネルを入れます。P1、P2、PE2 にトンネルの設定は要りません。RSVP のメッセージに従って動きます。

:::config fold PE1 — PE2 へのトンネルと、autoroute でのトラフィックの誘導
interface tunnel-te1                       ## トンネルのインターフェイス。ヘッドエンドだけが持つ
 ipv4 unnumbered Loopback0                 ## ① トンネルに Loopback0 のアドレスを使わせる
 destination 10.255.0.2                    ## ① テール= PE2 の Loopback0
 signalled-bandwidth 10000                 ## ② 10 Mbps を要求する(単位は kbps)
 autoroute announce                        ## ③ テールとその先の宛先がトンネルを使う
 path-option 10 dynamic                    ## ① オプション番号 10。`dynamic` は道を CSPF に任せる
:::

PE2 にも同じ部品を、宛先を PE1 にして入れます。

:::config fold PE2 — 帰りの向きの、自分のトンネル
interface tunnel-te1                       ## ④ 逆向きの別のトンネル
 ipv4 unnumbered Loopback0                 ## ④ トンネルに Loopback0 のアドレスを使わせる
 destination 10.255.0.1                    ## ④ テールは今度は PE1
 signalled-bandwidth 10000                 ## ④ 10 Mbps を要求する
 autoroute announce                        ## ④ PE2 から PE1 とその先への経路がこれを使う
 path-option 10 dynamic                    ## ④ この道は PE2 の CSPF が計算する
:::

:::drill xr-m15-3 xr-m15-10

### 3.2 静的経路と forwarding adjacency

静的経路は、出口にトンネルを書きます。この例では、CE2 のネットワークだけを tunnel-te1 に入れます。

:::config fold PE1 — 1 つの宛先をトンネルへ
router static
 address-family ipv4 unicast
  172.16.2.0/24 tunnel-te1                 ## この宛先だけがトンネルに入る。広告はされない
 !
!
:::

FA にするには、`autoroute announce` を外し、両端のそれぞれのトンネルに入れます。

:::config PE1 と PE2 — トンネルを IS-IS のリンクとして広告する
interface tunnel-te1                       ## PE1 と PE2 の両方で
 no autoroute announce                     ## IOS XR は 1 本のトンネルに両方を受け付けない
 forwarding-adjacency                      ## トンネルが IGP のリンクになる
:::

`autoroute announce` を残したままだと、コミットは失敗します(抜粋。長い行は途中までです)。

```console
% Failed to commit one or more configuration items during a pseudo-atomic operation. All changes made have bee
...
!!% Invalid or corrupt data was supplied to TE: Tunnel is autoroute announced. Forwarding adjacency and autoro
```

:::drill xr-m15-11 xr-m15-4

### 3.3 IOS XE の場合

IOS XE は、同じ部品を普通の `Tunnel` インターフェイスに、たいていの行の頭に `tunnel` を付けて入れます。次は同じ網の、P3 から
PE2 へのトンネルです。

:::config P3 — IOS XE の TE トンネル
interface Tunnel1                                 ## 普通のトンネル インターフェイス
 ip unnumbered Loopback0                          ## トンネルに Loopback0 のアドレスを使わせる
 tunnel mode mpls traffic-eng                     ## TE トンネルにする
 tunnel destination 10.255.0.2                    ## テール= PE2 の Loopback0
 tunnel mpls traffic-eng bandwidth 5000           ## 5 Mbps を要求する(単位は kbps)
 tunnel mpls traffic-eng path-option 10 dynamic   ## 道は CSPF が計算する
 tunnel mpls traffic-eng autoroute announce       ## トラフィックを入れる
:::

表示には同じ部品が、別の並びで出ます(抜粋)。

```console
P3#show mpls traffic-eng tunnels Tunnel1

Name: P3_t1                               (Tunnel1) Destination: 10.255.0.2
  Status:
    Admin: up         Oper: up     Path: valid       Signalling: connected
    path option 10, type dynamic (Basis for Setup, path weight 30)
...
  OutLabel : Ethernet0/1, 24002
  Next Hop : 10.0.35.3
  RSVP Signalling Info:
       Src 10.255.0.5, Dst 10.255.0.2, Tun_Id 1, Tun_Instance 1
    RSVP Path Info:
      My Address: 10.0.35.5   
      Explicit Route: 10.0.35.3 10.0.34.4 10.0.24.2 10.255.0.2 
```

| 何をするか | IOS XR | IOS XE |
|---|---|---|
| インターフェイス | `interface tunnel-te1` | `interface Tunnel1` と `tunnel mode mpls traffic-eng` |
| アドレス | `ipv4 unnumbered Loopback0` | `ip unnumbered Loopback0` |
| テール | `destination <アドレス>` | `tunnel destination <アドレス>` |
| 帯域(kbps) | `signalled-bandwidth <kbps>` | `tunnel mpls traffic-eng bandwidth <kbps>` |
| 道 | `path-option 10 dynamic` | `tunnel mpls traffic-eng path-option 10 dynamic` |
| autoroute | `autoroute announce` | `tunnel mpls traffic-eng autoroute announce` |
| 静的経路 | `router static` の下に `<プレフィックス> tunnel-te1` | `ip route <プレフィックス> <マスク> Tunnel1` |
| forwarding adjacency | `forwarding-adjacency` | `tunnel mpls traffic-eng forwarding-adjacency` |

### 3.4 出力の読み方

**`show mpls traffic-eng tunnels <番号> detail`**: ヘッドエンドから見たトンネルです(抜粋)。

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 1 detail

Name: tunnel-te1  Destination: 10.255.0.2  Ifhandle:0x1c 
  Signalled-Name: PE1_t1
  Status:
    Admin:    up Oper:   up   Path:  valid   Signalling: connected

    path option 10,  type dynamic  (Basis for Setup, path weight 30)
...
    Bandwidth Requested: 10000 kbps  CT0
...
  Current LSP Info: 
    Instance: 2, Signaling Area: IS-IS CORE level-2
    In-use path-option: 10
...
    Outgoing Interface: GigabitEthernet0/0/0/0, Outgoing Label: 24000
    Router-IDs: local      10.255.0.1
                downstream 10.255.0.3
...
    Path Info:
      Outgoing:
        Explicit Route:
          Strict, 10.0.13.3
          Strict, 10.0.34.4
          Strict, 10.0.24.2
          Strict, 10.255.0.2
```

- `Admin`・`Oper`・`Path`・`Signalling`: 4 つとも up、valid、connected であること。
- `path weight 30`: CSPF が選んだ道のメトリック。
- `Outgoing Label: 24000`: PE1 が積むラベル。P1 から Resv で受け取ったもの。
- `Explicit Route`: PE1 が送る ERO。

**`show rsvp session detail`**: 1 台のルータが持つ RSVP の状態です(PE1 の抜粋)。

```console
RP/0/RP0/CPU0:PE1#show rsvp session detail
SESSION: IPv4-LSP Addr: 10.255.0.2, TunID: 1, ExtID: 10.255.0.1
 PSBs: 1, RSBs: 1, Requests: 0
 LSPId: 2
 Tunnel Name: PE1_t1
  RSVP Path Info:
   InLabel: No intf, No label
   Incoming Address: Unknown
...
   Tspec: avg rate=10M, burst=1K, peak rate=10M
  RSVP Resv Info:
   OutLabel: GigabitEthernet0/0/0/0, 24000
...
   Fspec: avg rate=10M, burst=1K, peak rate=10M
```

- `SESSION`: 2.2 節の宛先、トンネル ID、拡張トンネル ID。
- `PSBs`・`RSBs`: このセッションについて持っている Path の状態と Resv の状態。
- `InLabel: No intf, No label`: PE1 はヘッドエンドなので、このトンネルで上流から届くものはない。
- `OutLabel`: Resv で受け取ったラベルと、それを使うインターフェイス。

**`show mpls forwarding`**: 使われているラベルです。CE1 から 200 回 ping した後、P1 と P2 はトラフィックを数えています。PE1 の
トンネルの詳細の `Out Packets` は、同じ ping の直後でも 0 のままだったので、確かめるならミッドポイントのこちらです。

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 1 detail | include Out
    Outgoing Interface: GigabitEthernet0/0/0/0, Outgoing Label: 24000
      Outgoing:
    Out Bytes: 0
    Out Packets: 0
RP/0/RP0/CPU0:P1#show mpls forwarding
Local  Outgoing    Prefix             Outgoing     Next Hop        Bytes       
Label  Label       or ID              Interface                    Switched    
------ ----------- ------------------ ------------ --------------- ------------
24000  24000       TE: 1              Gi0/0/0/1    10.0.34.4       21068       
RP/0/RP0/CPU0:P2#show mpls forwarding
Local  Outgoing    Prefix             Outgoing     Next Hop        Bytes       
Label  Label       or ID              Interface                    Switched    
------ ----------- ------------------ ------------ --------------- ------------
24000  Pop         TE: 1              Gi0/0/0/1    10.0.24.2       20392       
```

PE2 にもトンネルを作ると、P1 と P2 には向きごとに 1 行ずつ並びます。どちらの行も `TE: 1` です。トンネル ID はヘッドエンドごとの
番号で、この 2 行は PE1 のものと PE2 のものです。

```console
RP/0/RP0/CPU0:P2#show mpls forwarding
Local  Outgoing    Prefix             Outgoing     Next Hop        Bytes       
Label  Label       or ID              Interface                    Switched    
------ ----------- ------------------ ------------ --------------- ------------
24000  Pop         TE: 1              Gi0/0/0/1    10.0.24.2       40824       
24001  24001       TE: 1              Gi0/0/0/0    10.0.34.3       22372       
```

**`traceroute`**(CE1 から): 各ホップには、パケットが届いた時のラベルが出ます。P1 と P2 は 24000、PE2 は P2 が外したので
ラベルなしです。

```console
CE1#traceroute 172.16.2.1 source 172.16.1.1 probe 1 timeout 2
Type escape sequence to abort.
Tracing the route to 172.16.2.1
VRF info: (vrf in name/id, vrf out name/id)
  1 172.16.1.254 2 msec
  2 10.0.13.3 [MPLS: Label 24000 Exp 0] 4 msec
  3 10.0.34.4 [MPLS: Label 24000 Exp 0] 3 msec
  4 10.0.24.2 3 msec
  5 172.16.2.1 7 msec
```

| コマンド | 何を見るか |
|---|---|
| `show mpls traffic-eng tunnels <番号> detail` | 状態の 4 語、パス オプション、出のラベル、ERO |
| `show mpls traffic-eng tunnels brief` | このルータが見ているトンネルと、その役割 |
| `show rsvp session detail` | セッションの識別、Path と Resv の状態、ラベル |
| `show mpls forwarding` | 入りと出のラベル、`Pop`、転送したバイト数 |
| `show mpls traffic-eng autoroute` | autoroute が宛先ごとに使うトンネル |
| `show route <プレフィックス>` | ネクスト ホップがトンネルかどうか |
| CE からの `traceroute` | 通った道と、ホップごとのラベル |

### 3.5 落とし穴

- **片方向**: トンネルが運ぶのは片方向だけ。PE2 に自分のトンネルが無ければ、帰りは IGP の道を通る。
- **上がっている＝使われている、ではない**: `Signalling: connected` はトラフィックについて何も言っていない。パケットを入れる手が別に要る。
- **autoroute はヘッドエンドの中だけ**: LSP は変わらず、ほかのルータのトラフィックはトンネルへ移らない。
- **FA は両端に要る**: 片側だけでは、ほかのルータはそのリンクを使わない。
- **autoroute と FA の併記**: IOS XR はコミットを拒否する。先に `autoroute announce` を外す。
- **FA のメトリック**: 隣接はメトリック 30 の道の上に 10 で広告され、P1 は PE1 経由にもトラフィックを分けるようになった。新しい
  リンクをほかのルータがどう使うかを確かめる。
- **同じ番号のラベル**: 2 台のルータの同じ番号は、別々のラベル。ルータごとに追う。
- **ヘッドエンドのカウンタ**: PE1 の `Out Packets` は、トラフィックが通った直後でも 0 だった。ミッドポイントの `Bytes Switched`
  か traceroute で確かめる。

ラボ **XRT-18** で課題 M15-2 に取り組みます。課題の始めの時点で、コアには課題 M15-1 の TE の土台があり、トンネルはありません。

<p class="tolab"><a href="/_learn?id=XRT-18">ワークスペースでラボ XRT-18 を開く</a> — <a href="g3-m15-practice-2.html">課題 M15-2</a></p>

:::note
このページの出力は、XRT-18 と同じルータ・リンク・アドレスの盤面で取得しました(PE1 は IOS XRv 9000 26.1.1、P1・P2・PE2 は
IOS XRd 26.1.1、P3・P4・CE1・CE2 は IOS XE 17.15 の IOL)。リンクごとの予約可能帯域は 100 Mbps で、トンネルの値はこのページの
とおりです。1.1 節の traceroute は TE を設定する前のものです。3.2 節の長いエラーの 2 行は、記録の時点で 110 字で切れています。
3.2 節の静的経路の宛先は例です。その試験の記録には、2.8 節に引用した出力の 2 行はありますが、プレフィックスは残っていません。
forwarding adjacency は IOS XR 26.1.1 の IS-IS と OSPF の両方で試し、同じ結果でした(片側だけ: P1 は変わらず。両側: P1 が
等コスト)。PE1 の `Out Packets` が ping の直後に 0 だった理由は調べていません。PE2 のカウンタは、ping の約 1 分後の読み取りで
数えていました。
出典: MPLS Configuration Guide, ASR 9000, IOS XR 26.x の「Implementing MPLS-TE」。ASR 9000 MPLS Command Reference(TE と RSVP。
更新の間隔 45 秒と取りこぼし 4 回、`autoroute announce`、`forwarding-adjacency`)。IOS XE の文書「MPLS TE Path Calculation and
Setup」(16.12)と「Forwarding Adjacency」(16。両方向の設定が必要、autoroute と併用しない)。IOS MPLS Command Reference。
RFC 2205(RSVP、ソフト ステート、推奨の更新 30 秒、メッセージの向き)。RFC 3209(RSVP-TE: LABEL_REQUEST、LABEL、ERO、
SESSION_ATTRIBUTE、LSP トンネルのセッション)。いずれも 2026 年 11 月に確認。
次は実測によるものです: 表示の役割、ERO がホップごとに短くなること、ラベルと `Pop`、テールの `implicit-null`、autoroute の前後の
経路、変わらない LSP、静的経路の出力、拒否されたコミット、FA の隣接と経路。
IOS XE 17.15(IOL)では、`Tunnel1` への静的経路を実行して `directly connected, via Tunnel1` を確かめました。forwarding adjacency の
行も受け付けましたが、ほかのルータへの効果は測っていません。文書と機器が食い違う所: IOS XE の Forwarding Adjacency の文書は autoroute と
併用しないとしていますが、この IOL は 1 本のトンネルに両方の行を受け付けました。併用時の動作は試していないので、このページは文書に従います。
測っていないもの: RSVP の更新のタイマー(値は文書のもの)。autoroute がほかのルータへ広告されないことを明記した Cisco の文書は見つかっていません。この記述は、ここに示した
LSP と経路に基づきます。
:::
