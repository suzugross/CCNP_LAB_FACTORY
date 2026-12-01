# M16 — この経路を出してよいのは誰か: RPKI、オリジン検証、BGPsec

BGP は、聞いたことをそのまま伝えます。このページでは、BGP が尋ねない質問、「この経路を生成した AS は、このプレフィックスを
アドバタイズしてよいか」を扱います。答えるデータの RPKI、IOS XR と IOS XE での答えの使い方(オリジン検証)、パスの残りを扱う BGPsec の
順に進みます。

ブループリントの 1.5.e(BGPsec)と、BGPsec の土台になる RPKI にあたります。ラボの課題 M16-4、M16-5、M16-6 で 2 節と 3 節を使います。
単元のほかのページは、[アドレスが足りない](h0-m16-cgn.html)、[IPv6 だけの側から IPv4 へ](h2-m16-nat64.html)、
[アドレスを分け合う](h4-m16-map-t.html) です。

## 1. 何が嬉しいのか

### 1.1 困りごと: 別の AS の経路を、誰も止めない

AS 65000 の PE1 には、上流が 2 つあります。X1(AS 65010)は、ブロック 203.0.113.0/24 と、サーバ 203.0.113.129 を持っています。
X2(AS 65020)が持つのは 192.0.2.0/24 です。X2 はそのほかに、X1 のブロックの半分にあたる 203.0.113.128/25 と、自分のブロックの
細い一切れの 192.0.2.192/26 もアドバタイズします。X1 と X2 は互いの経路を渡し合うので、PE1 は IPv4 の経路を 2 度ずつ聞きます。

:::topo
nodes:
  CGN1: {at: [0, 0], label: "CGN1"}
  XLAT1: {at: [0, 1.8], label: "XLAT1"}
  PE1: {at: [2, 0.9], label: "PE1"}
  SRV: {at: [2, 2.7], kind: host, label: "SRV (RPKI キャッシュ)"}
  X1: {at: [5, 0], label: "X1 (AS 65010)"}
  X2: {at: [5, 1.8], label: "X2 (AS 65020)"}
  T: {at: [7.2, 0], kind: host, label: "サーバ 203.0.113.129"}
links:
  - {a: CGN1, b: PE1, label: "iBGP"}
  - {a: XLAT1, b: PE1, label: "iBGP"}
  - {a: PE1, b: X1, label: "203.0.113.0/24"}
  - {a: PE1, b: X2, label: "203.0.113.128/25\n192.0.2.192/26\n192.0.2.0/24 ほか"}
  - {a: X1, b: X2}
  - {a: PE1, b: SRV, label: "10.0.50.0/24"}
  - {a: X1, b: T}
frames:
  - {label: "AS 65000", nodes: [CGN1, XLAT1, PE1]}
:::

他人のブロックの一部をアドバタイズすることを、経路ハイジャックと呼びます。BGP の中に、それを止めるものはありません。PE1 のテーブルの、
その行です(抜粋)。

```console
RP/0/RP0/CPU0:PE1#show bgp ipv4 unicast
...
   Network            Next Hop            Metric LocPrf Weight Path
...
*  192.0.2.192/26     10.0.101.2                             0 65010 65020 i
*>                    10.0.102.2               0             0 65020 i
...
*> 203.0.113.0/24     10.0.101.2               0             0 65010 i
*                     10.0.102.2                             0 65020 65010 i
*  203.0.113.128/25   10.0.101.2                             0 65010 65020 i
*>                    10.0.102.2               0             0 65020 i
```

203.0.113.129 は、203.0.113.0/24 と 203.0.113.128/25 の両方に含まれます。最長一致で /25 が勝つので、PE1 はパケットを X2
(10.0.102.2)へ送ります。X2 はそのサーバを持っていません。X2 自身の /25 への経路は Null0 です。PE1 から 203.0.113.129 への 5 回の
ping はすべて失敗します(0 パーセント。出力は[付録](h8-m16-appendix.html)に)。どのルータも、自分のテーブルのとおりに動きました。

被害は PE1 で止まりません。PE1 は /25 を iBGP のネイバーへ渡し、CGN1 は /24 の隣に入れます。

```console
CGN1#show ip route 203.0.113.0
Routing entry for 203.0.113.0/24, 2 known subnets
  Variably subnetted with 2 masks
B        203.0.113.0/24 [200/0] via 10.255.0.1, 00:00:21
B        203.0.113.128/25 [200/0] via 10.255.0.1, 00:00:21
```

IPv6 でも同じことが起きます。X1 は 2001:db8:f00::/48 を、X2 はその半分の 2001:db8:f00:8000::/49 をアドバタイズします(3.4 節)。

### 1.2 それ以前の手: セッションごとのフィルタ

- **セッションごとのプレフィックス フィルタ**: ネイバーごとに、アドバタイズしてよいプレフィックスを書き並べます。プレフィックスの
  少ない顧客に対しては、これで足ります。ほかのすべての AS の経路を運ぶ上流に対しては、一覧に自然な終わりがありません。
- **レジストリから作るフィルタ**: どの AS がどのプレフィックスをアドバタイズするかを、事業者がルーティング レジストリ(IRR)に登録し、
  ツールがそれをフィルタに変えます。一覧を手で書かなくて済みますが、フィルタは登録の内容以上には正しくならず、登録が変わるたびに
  作り直し、しかも各ルータの各セッションに置かれたままです。

どちらも、「このネイバーがこのプレフィックスを送ってよいか」に答えます。プレフィックスの保有者が署名した宣言は、どちらも求めません。

### 1.3 答え: 保有者に尋ねる

RPKI(Resource Public Key Infrastructure)は、質問の向きを変えます。アドレスのブロックの保有者が、それをどの AS が生成してよいか、
プレフィックスをどこまで長くしてよいかを、署名付きの宣言として公開します。このデータを持つルータは、eBGP で受信した経路を、
それと照らし合わせます。

- **話すのはネイバーではなく保有者**: 1 つの宣言が、すべてのルータのすべてのセッションで効きます。
- **結果はラベル**: Valid、Invalid、NotFound のどれかです(2.2 節)。それで何をするかは、ルータ自身の設定が決めます(2.3 節)。
- **確かめるのはオリジン AS だけ**: パスのほかの AS は対象の外です。そちらを扱うのが BGPsec です(4 節)。

## 2. 仕組み

### 2.1 アドレスの保有者からルータまで

データは、ブロックの保有者から始まり、4 つの段階を経て、ルータのテーブルに入ります。

:::topo
nodes:
  H: {at: [0, 0], kind: host, label: "アドレスの保有者"}
  R: {at: [2.5, 0], label: "RPKI リポジトリ"}
  V: {at: [5.2, 0], label: "バリデータ"}
  C: {at: [5.2, 1.7], kind: host, label: "キャッシュ (SRV、StayRTR)"}
  PE: {at: [2.5, 1.7], label: "PE1"}
links:
  - {a: H, b: R, label: "ROA\n(署名付き)"}
  - {a: R, b: V, label: "証明書、\nROA"}
  - {a: V, b: C, label: "VRP"}
  - {a: C, b: PE, label: "RTR (TCP 8282)"}
frames:
  - {label: "この盤面にあるもの", nodes: [PE, C]}
:::

1. **ROA**(Route Origin Authorization): 保有者が、オリジン AS を 1 つ、プレフィックスを 1 つ以上、必要ならプレフィックスごとの最大長を
   書いたオブジェクトに署名します。「AS 65010 は、203.0.113.0/24 を、/24 より長くはせずに生成してよい」が ROA です。
2. **リポジトリ**: ROA と、どのブロックを誰が保有するかを証明する証明書を、RPKI リポジトリで公開します。証明書は、地域レジストリなどの
   トラスト アンカーで終わる証明書チェーンになっています。
3. **バリデータ**(リライング パーティのソフトウェア): トラスト アンカー ロケータ(TAL)が示すトラスト アンカーから始めてすべてを集め、
   チェーンをたどって署名を確かめ、確かめられたものだけを残します。残るのは **VRP**(Validated ROA Payload)、プレフィックスと
   最大長とオリジン AS の組の一覧です。証明書は、ここより先へは行きません。
4. **RTR**(RPKI-to-Router プロトコル): キャッシュが、TCP のセッションで VRP をルータへ配ります。ルータは、一覧の全部(Reset Query)か、
   シリアル番号から後の変化(Serial Query)を求め、キャッシュは、変わったことを知らせてもかまいません(Serial Notify)。RFC 8210 は、
   素の TCP を、両者が同じ信頼できる管理下のネットワークにある時だけ認め、TCP-AO を推奨しています。

盤面には、1 から 3 の段階がありません。SRV のキャッシュは StayRTR です。VRP をファイルから読み、TCP のポート 8282 で配ります。ルータには
区別が付きません。RTR が運ぶのは VRP だけだからです。4 つの VRP は次のとおりです。

| VRP のプレフィックス | 最大長 | オリジン AS |
|---|---|---|
| 203.0.113.0/24 | 24 | 65010 |
| 192.0.2.0/24 | 25 | 65020 |
| 198.51.100.0/24 | 24 | 65000 |
| 2001:db8:f00::/48 | 48 | 65010 |

### 2.2 3 つの状態

ルータは、eBGP で受信したプレフィックスを 1 つずつ VRP で引き、2 つの試験をします。

- **覆う**(Covered): VRP のプレフィックスが経路と同じかそれより短く、VRP が決めているビットが同じなら、その VRP は経路を覆います。
- **一致する**(Matched): VRP が経路を覆い、経路が VRP の最大長より長くなく、経路のオリジン AS が VRP の AS と同じなら、その VRP は経路に
  一致します。オリジン AS は、AS パスのいちばん右の番号です。

2 つの結果から、経路の状態が決まります。

| 状態 | 条件 |
|---|---|
| NotFound(表示では `not-found`) | 経路を覆う VRP がない |
| Valid(`valid`) | 少なくとも 1 つの VRP が一致する |
| Invalid(`invalid`) | 少なくとも 1 つの VRP が覆うが、一致するものがない |

盤面の経路を 1 つずつ見ます。

| 経路(ネイバー) | オリジン AS | 覆う VRP | 長さは許されるか | AS は同じか | 状態 |
|---|---|---|---|---|---|
| 203.0.113.0/24(X1) | 65010 | 203.0.113.0/24、最大 24、AS 65010 | /24、許される | 同じ | Valid |
| 203.0.113.0/24(X2、パス 65020 65010) | 65010 | 同上 | /24、許される | 同じ | Valid |
| 203.0.113.128/25(X2) | 65020 | 203.0.113.0/24、最大 24、AS 65010 | /25、許されない | 違う | Invalid |
| 192.0.2.0/24(X2) | 65020 | 192.0.2.0/24、最大 25、AS 65020 | /24、許される | 同じ | Valid |
| 192.0.2.128/25(X2) | 65020 | 192.0.2.0/24、最大 25、AS 65020 | /25、許される | 同じ | Valid |
| 192.0.2.192/26(X2) | 65020 | 192.0.2.0/24、最大 25、AS 65020 | /26、許されない | 同じ | Invalid |
| 10.99.0.0/16(X2) | 65020 | なし | — | — | NotFound |

- **203.0.113.128/25** は、/24 の中にあるので X1 の VRP に覆われますが、「一致する」の両方に落ちます。長さは 24 を超え、65020 は 65010
  ではありません。2 つ間違っています。1 つで足りました。
- **192.0.2.192/26** は、正しい AS から来ていて、それでも Invalid です。最大長の 25 も、宣言のうちです。
- **10.99.0.0/16** を覆う VRP はありません。誤りではなく、保有者が何も言っていないだけです。
- **X2 経由の 203.0.113.0/24** は、X2 がパスにいても Valid です。比べるのはオリジン AS の 65010 で、その前の番号は見ません(4 節)。

状態を計算して、使っている時の PE1 のテーブルです(抜粋)。先頭の文字が状態です。

```console
RP/0/RP0/CPU0:PE1#show bgp origin-as validity
...
Origin-AS validation codes: V valid, I invalid, N not-found, D disabled
    Network            Next Hop            Metric LocPrf Weight Path
N*  10.99.0.0/16       10.0.101.2                             0 65010 65020 i
N*>                    10.0.102.2               0             0 65020 i
V*  192.0.2.0/24       10.0.101.2                             0 65010 65020 i
V*>                    10.0.102.2               0             0 65020 i
V*  192.0.2.128/25     10.0.101.2                             0 65010 65020 i
V*>                    10.0.102.2               0             0 65020 i
I*  192.0.2.192/26     10.0.101.2                             0 65010 65020 i
I*                     10.0.102.2               0             0 65020 i
 *> 198.51.100.0/24    0.0.0.0                            32768 i
...
V*> 203.0.113.0/24     10.0.101.2               0             0 65010 i
V*                     10.0.102.2                             0 65020 65010 i
I*  203.0.113.128/25   10.0.101.2                             0 65010 65020 i
I*                     10.0.102.2               0             0 65020 i
```

Invalid の経路は、X1 が渡してきたパスも含めて、両方とも Invalid です。状態を決めるのはプレフィックスとオリジン AS で、ネイバーではありません。
PE1 自身が作る集約経路(198.51.100.0/24)には、文字が付きません。

### 2.3 状態は、ローカルのポリシーが使うまでただのラベル

RFC 6811 は、この順番をはっきり書いています。BGP スピーカが、状態の副作用で経路をテーブルや選択から外してよいのは、そう設定されている時
だけです。知ることと、それで動くことは別で、IOS XR はそれぞれに 1 行ずつの設定を用意しています。行を足していくと、
203.0.113.128/25 は PE1 で次のように見えます。

| PE1 の設定 | PE1 のテーブルの 203.0.113.128/25 | 203.0.113.129 を運ぶ経路 |
|---|---|---|
| キャッシュだけ(`rpki server`) | `Origin-AS validity: (disabled)`、最良は X2 | /25、X2 へ |
| + `bgp origin-as validation enable` | `invalid`、最良は X2 のまま | /25、X2 へ |
| + `bgp bestpath origin-as use validity` | `invalid`、`no best path` | 203.0.113.0/24、X1 へ |
| + `bgp bestpath origin-as allow invalid` | `invalid`、最良は再び X2(/25 に Valid のパスがない) | /25、X2 へ |

覚えておくのは 2 行目です。PE1 はその経路が Invalid だと知っていて、そう表示し、使います。

ラベルの使い道は 3 つあります。最良経路の選択(3.1 節)、届いた経路を捨てるルート ポリシー(3.2 節)、キャッシュと話さないルータの
ための iBGP(3.3 節)です。

## 3. IOS XR での設定と、出力の読み方

### 3.1 キャッシュ、状態、最良経路

IOS XR では、確認が 3 つの部分に分かれ、2 か所にあります。① PE1 がキャッシュと話す。② PE1 が IPv4 の経路を VRP と照らし合わせる。
③ 最良経路の選択が、状態を見る。図は、X2 の経路 203.0.113.128/25 と、そのあとの 203.0.113.129 宛てのパケットを追います。図の番号は、下の設定例の
注記の番号と同じです。図の番号にカーソルを置くと(スマホでは押すと)、その部分の設定が出ます。

:::walk
legend: "上半分: X2 の経路が届き、VRP と照らし合わされ、選択から外れる。下半分: 203.0.113.129 宛てのパケット。青い番号: 設定の部分。"
rows:
  - {node: X2, say: ["~203.0.113.128/25 をアドバタイズ。オリジン AS は 65020"]}
  - {wire: "[[203.0.113.128/25  パス 65020]] _BGP UPDATE"}
  - panel: PE1
    sub: "IOS XRd"
    items:
      - ref: 1
        head: "**VRP** `rpki server 10.0.50.10`"
        say: ["SRV から RTR で受け取り、PE1 自身のテーブルに持つ"]
      - ref: 2
        head: "**状態** `bgp origin-as validation enable`"
        match:
          - ["203.0.113.0/24  max 24  AS 65010", false, "覆う。/25 > 24、65020 は 65010 でない"]
          - ["192.0.2.0/24  max 25  AS 65020", false, "覆わない"]
          - ["198.51.100.0/24  max 24  AS 65000", false, "覆わない"]
        then: ["→ 覆うが一致しない。状態は **Invalid**"]
      - ref: 3
        head: "**選択** `bgp bestpath origin-as use validity`"
        match:
          - ["203.0.113.128/25  invalid  (2 パスとも)", false, "候補でない: no best path"]
          - ["203.0.113.0/24  valid  (X1 から)", true, "候補で、最良経路"]
        then: ["→ 203.0.113.129 の最長一致は、今は /24"]
  - {wire: "[[IP → 203.0.113.129]] _X1 へ"}
  - {node: X1, say: ["~サーバを持っている"]}
  - aside: "③ がないと"
    say: ["~状態は計算され表示されるが、使われない。/25 が最良のままで、パケットは X2 へ行く"]
  - aside: "② がないと"
    say: ["~VRP は届くが、どのパスも `Origin-AS validity: (disabled)`。何も変わらない"]
:::

:::config PE1 — RPKI キャッシュ、IPv4 の経路の状態、最良経路
router bgp 65000
 rpki server 10.0.50.10                      ## ① キャッシュ。この塊は経路そのものには触れない
  transport tcp port 8282                    ## ① TCP 上の RTR。SRV が待ち受けるポート
  refresh-time 30                            ## ① 30 秒ごとに、キャッシュへ変化を尋ねる
 !
 address-family ipv4 unicast
  bgp origin-as validation enable            ## ② IPv4 の経路ごとに状態を計算する。既定はオフ
  bgp bestpath origin-as use validity        ## ③ Invalid の経路を、最良経路の選択から外す
 !
!
:::

受信時に捨てるものはありません。Invalid のパスはテーブルに残るので、見ることができます。

**キャッシュ**: `show bgp rpki server summary` は、セッションと、IPv4 と IPv6 の VRP の数を表示します。

```console
RP/0/RP0/CPU0:PE1#show bgp rpki server summary

Hostname/Address	Transport	State		Time		ROAs (IPv4/IPv6)
10.0.50.10		TCP:8282	ESTAB		00:00:23	3/1
```

`show bgp rpki server 10.0.50.10` は、これにタイマーを足します(抜粋)。

```console
RP/0/RP0/CPU0:PE1#show bgp rpki server 10.0.50.10
...
  Connect state: ESTAB
...
  Protocol state: DATA_END
  Refresh  time: 30 seconds
  Response time: 30 seconds
  Purge time:     60 seconds
...
```

`Purge time` は、あとで効きます。キャッシュがいなくなった後に、PE1 が VRP を持ち続ける時間です(後述)。

**VRP**: `show bgp rpki table ipv4` が一覧を出します。最後の列は、エントリの出どころです(3.4 節)。

```console
RP/0/RP0/CPU0:PE1#show bgp rpki table ipv4

  Network                             Maxlen		Origin-AS	  Server
  192.0.2.0/24                         25		65020		  10.0.50.10
  198.51.100.0/24                      24		65000		  10.0.50.10
  203.0.113.0/24                       24		65010		  10.0.50.10

  Processed 3 RPKI entries
```

**状態**: `show bgp origin-as validity` は、先頭に文字の付いた BGP テーブルです(2.2 節)。素の `show bgp ipv4 unicast` にはこの列がなく、
パスの状態は、詳細の最後の行 `Origin-AS validity` でしか見られません。選ばれた経路のパスには `best` が付き、③ がある時の Invalid の経路には
`no best path` が出ます。

```console
RP/0/RP0/CPU0:PE1#show bgp ipv4 unicast 203.0.113.128/25
...
Paths: (2 available, no best path)
  Not advertised to any peer
  Path #1: Received by speaker 0
  Not advertised to any peer
  65010 65020
    10.0.101.2 from 10.0.101.2 (10.255.1.1)
      Origin IGP, localpref 100, valid, external
      Received Path ID 0, Local Path ID 0, version 0
      Origin-AS validity: invalid
  Path #2: Received by speaker 0
  Not advertised to any peer
  65020
    10.0.102.2 from 10.0.102.2 (10.255.2.2)
      Origin IGP, metric 0, localpref 100, valid, external
      Received Path ID 0, Local Path ID 0, version 0
      Origin-AS validity: invalid
```

`Origin IGP` の行の `valid` は別物で、BGP のどの表示にもある「このパスは使える」という意味です。見るのは `Origin-AS validity` の行です。
`Not advertised to any peer` も、同じ決定の結果です。最良経路のない経路は誰にもアドバタイズされないので、CGN1 と XLAT1 は /25 を聞かなく
なります。

```console
RP/0/RP0/CPU0:PE1#show route ipv4 203.0.113.129

Routing entry for 203.0.113.0/24
  Known via "bgp 65000", distance 20, metric 0
  Tag 65010, type external
...
    10.0.101.2, from 10.0.101.2, BGP external
...
RP/0/RP0/CPU0:PE1#ping 203.0.113.129 count 3
...
!!!
Success rate is 100 percent (3/3), round-trip min/avg/max = 1/2/3 ms
```

**決定の順番**: 状態は AS パスの長さより先か、後か。試験では、1 つのプレフィックスに 2 つのパスを使います。X1 が自分の AS を
3 回プリペンドし、203.0.113.0/24 の Valid のパスは AS 番号 4 つぶんの長さ。X2 も同じ /24 を自分でアドバタイズし、こちらは AS 1 つの Invalid のパスです。

| PE1 の設定 | 203.0.113.0/24 の最良経路 |
|---|---|
| 検証だけ(既定の選択) | Invalid のパス、AS 1 つ |
| + `use validity` | Valid のパス、4 つ(Invalid のパスは候補でない) |
| + `use validity` と `allow invalid` | Valid のパス、4 つ(両方が候補) |

答えは 3 行目です。ここでは両方のパスが候補で、Valid のほうが長いのに勝つので、状態は長さより先に決まります。2 行目からは言えません。
`use validity` だけでは Invalid のパスが外れ、候補が 1 つなら順番は要らないからです。`allow invalid` は、2.3 節の /25(Valid のパスがない)の
ように、Invalid のパスをまた選べるようにします。`use validity` と一緒の時だけ効きます。

**キャッシュがいなくなったら**: VRP は写しで、写しは古びます。SRV のキャッシュを止め、PE1 と、自分の RTR セッション(refresh 60 秒、
3.3 節)を持つ IOS XE のルータで、192.0.2.192/26 を見ました。

| キャッシュを止めてからの時間 | IOS XR(PE1) | IOS XE |
|---|---|---|
| 5 秒 | セッションは `NONE`、`invalid`、最良経路なし | VRP 3 つ、`invalid`、最良経路なし |
| 40 秒 | 同じ | 同じ |
| 75 秒 | `not-found`、**最良経路** | 同じ |
| 110 秒 | 同じ | 同じ |
| 200 秒 | 同じ | VRP 0、`not-found`、**最良経路** |

セッションは即座に落ち、VRP は残ります。パージ時間が 60 秒の PE1 では、経路は 40 秒ではまだ Invalid、75 秒では NotFound です。覆う VRP が
1 つも残らないので NotFound になり、NotFound の経路は使われます。203.0.113.128/25 も同じ立場で、もう何にも覆われません。IOS XE は、もっと
長く VRP を持っていました。`show bgp rpki server summary` では、State の列が `NONE`、ROAs の列が `N/A` になります。経路のほうは、ROA のない
ほかの経路と見分けが付きません。

| コマンド | 見る所 |
|---|---|
| `show bgp rpki server summary` | `ESTAB`、稼働時間、アドレス ファミリごとの VRP の数 |
| `show bgp rpki table ipv4`(または `ipv6`) | 各 VRP のプレフィックス、最大長、オリジン AS、出どころ |
| `show bgp origin-as validity` | 各 IPv4 のパスの先頭の文字 V・I・N と、選択された経路の `>` |
| `show bgp ipv4 unicast <プレフィックス>` | 各パスの `Origin-AS validity:` の行と、`no best path` |

:::drill xr-m16-1 xr-m16-2 xr-m16-3 xr-m16-4

### 3.2 受信時に捨てる

`use validity` は、Invalid の経路をテーブルに残したまま、選択から外します。ルート ポリシーは、もう一歩進んで、届いた時点で捨てられます。状態は
条件として使えるからです。ポリシーは、1 つのネイバーの、1 つのアドレス ファミリに付きます。

:::config PE1 — X2 から届いた Invalid の経路を、受信時に捨てる
route-policy X2-IN
  if validation-state is invalid then       ## `bgp origin-as validation enable` が経路に付けた状態
    drop                                    ## 捨てる。テーブルに入らない
  endif
  pass                                      ## それ以外(Valid と NotFound)は受け入れる
end-policy
!
router bgp 65000
 neighbor 10.0.102.2                        ## X2 だけ
  address-family ipv4 unicast
   route-policy X2-IN in                    ## すべて受け入れていたポリシーの代わりに付ける
  !
 !
!
:::

X2 の送る 6 つの経路のうち、2 つがなくなります。

```console
RP/0/RP0/CPU0:PE1#show bgp ipv4 unicast neighbors 10.0.102.2 routes
...
   Network            Next Hop            Metric LocPrf Weight Path
*> 10.99.0.0/16       10.0.102.2               0             0 65020 i
*> 192.0.2.0/24       10.0.102.2               0             0 65020 i
*> 192.0.2.128/25     10.0.102.2               0             0 65020 i
*  203.0.113.0/24     10.0.102.2                             0 65020 65010 i

Processed 4 prefixes, 4 paths
```

X1 が渡してくる /25 は、まだ残っていて、まだ Invalid です。ポリシーは X2 のセッションにあるので、X1 から入ったパスには口を出しません。

```console
RP/0/RP0/CPU0:PE1#show bgp ipv4 unicast 203.0.113.128/25
...
Paths: (1 available, no best path)
...
  65010 65020
    10.0.101.2 from 10.0.101.2 (10.255.1.1)
      Origin IGP, localpref 100, valid, external
      Received Path ID 0, Local Path ID 0, version 0
      Origin-AS validity: invalid
```

1 つのセッションで捨て、ほかでは優先するだけにするのは、なぜでしょうか。

| | `use validity`(最良経路) | ルート ポリシーの `drop` |
|---|---|---|
| 効く場所 | アドレス ファミリのすべてのネイバー | ポリシーを付けたネイバー |
| Invalid のパス | テーブルに残り、選ばれない | テーブルにない |
| 見えるもの | パスとその状態 | 捨てたパスは表示されない |
| アドバタイズ | しない(最良経路がない) | しない |

捨てると、経路と一緒に証拠も捨てることになります。`use validity` はパスを見える所に残し、トラフィックを遠ざけるにはそれで足ります。
どちらも NotFound には触れません。10.99.0.0/16 は今も受け入れられて選ばれ、それで合っています。宣言がないことは、宣言ではありません。

:::drill xr-m16-5

### 3.3 結果を iBGP で運ぶ

CGN1 と XLAT1 は、キャッシュとのセッションを持ちません。PE1 が Invalid の経路を外すと、2 台に Invalid の経路は届きませんが、Valid の経路と、確かめていない
経路の区別は付きません。状態は、経路と一緒に運べます。RFC 8097 は、型 0x43、サブタイプ 0x00 で、状態を値に持つ拡張コミュニティを決めています
(0 が valid、1 が not-found、2 が invalid)。iBGP 用で、eBGP のピアから届いたものは、既定で捨てます。

図は、192.0.2.0/24 が PE1 から CGN1 へ行く道のりです。

:::walk
legend: "Valid の経路が 1 つ、CGN1 へ届くまで。橙: 足された拡張コミュニティ。青い番号: 設定の部分。"
rows:
  - {node: X2, say: ["~192.0.2.0/24 をアドバタイズ"]}
  - {wire: "[[192.0.2.0/24  パス 65020]]"}
  - panel: PE1
    sub: "IOS XRd・VRP を持つ"
    items:
      - say: ["~状態は Valid(最大 25、AS 65020)"]
      - ref: 1
        head: "**状態を付ける** `bgp origin-as validation signal ibgp`"
        say: ["ここでは `router bgp` の下。文書にはアドレス ファミリの下の形もある"]
  - {wire: "[[192.0.2.0/24]] [[!0x4300:0:0]] _valid。iBGP、10.255.0.2 へ"}
  - panel: CGN1
    sub: "IOS XE・キャッシュなし"
    items:
      - ref: 2
        head: "**拡張コミュニティ** `neighbor 10.255.0.1 send-community extended`"
        say: ["先に入れる。無いと ③ は拒否される"]
      - ref: 3
        head: "**状態を使う** `neighbor 10.255.0.1 announce rpki state`"
        say: ["0x4300:0:0 → V、0x4300:0:1 → N。経路の先頭に付く"]
  - aside: "② と ③ がないと"
    say: ["~コミュニティは届いて表示されるが、文字の列は空のまま"]
  - aside: "Invalid の経路"
    say: ["~PE1 はアドバタイズしない(no best path)→ CGN1 に行がない"]
:::

:::config PE1 — 状態を iBGP で送る
router bgp 65000
 bgp origin-as validation signal ibgp        ## ① iBGP の UPDATE に状態を付ける
!
:::

:::config CGN1 と XLAT1 — PE1 が送る状態を使う
router bgp 65000
 address-family ipv4
  neighbor 10.255.0.1 send-community extended   ## ② 状態は拡張コミュニティで運ばれる
  neighbor 10.255.0.1 announce rpki state       ## ③ このネイバーが送る状態を使う
 exit-address-family
!
:::

② と ③ は順番が大事です。② がないと、IOS XE は `announce rpki state` に
`% Configure send-community extended on the same neighbor or template first` と答えます。

② と ③ の前も、CGN1 はコミュニティを受け取って表示しますが、使いません。左の列は空です。

```console
CGN1#show ip bgp 192.0.2.0/24
...
    10.255.0.1 (metric 10) from 10.255.0.1 (10.255.0.1)
      Origin IGP, metric 0, localpref 100, valid, internal, best
      Extended Community: 0x4300:0:0
...
CGN1#show ip bgp
...
RPKI validation codes: V valid, I invalid, N Not found

     Network          Next Hop            Metric LocPrf Weight Path
 *>i  10.99.0.0/16     10.255.0.1               0    100      0 65020 i
 *>i  192.0.2.0        10.255.0.1               0    100      0 65020 i
...
```

入れると、同じテーブルに文字が付きます。

```console
CGN1#show ip bgp
...
     Network          Next Hop            Metric LocPrf Weight Path
N*>i  10.99.0.0/16     10.255.0.1               0    100      0 65020 i
V*>i  192.0.2.0        10.255.0.1               0    100      0 65020 i
V*>i  192.0.2.128/25   10.255.0.1               0    100      0 65020 i
V*>   198.51.100.0/28  0.0.0.0                  0         32768 i
N*>i  198.51.100.0     10.255.0.1                    100      0 i
V*>i  203.0.113.0      10.255.0.1               0    100      0 65010 i
CGN1#show ip bgp 192.0.2.0/24
...
      Origin IGP, metric 0, localpref 100, valid, internal, best
      Extended Community: 0x4300:0:0
      path 771058CA8D18 RPKI State valid
...
```

コミュニティの付いた経路では、文字は送り手の言ったことです。付いていない経路では、CGN1 が自分で埋めます。iBGP の経路は `N`(PE1 の集約経路
198.51.100.0/24。コミュニティなしで届いているようです)、自分の 198.51.100.0/28 は `V` です。CGN1 に、キャッシュの設定はありません。

逆の向きでも同じです。CGN1 自身の経路は状態 0 で PE1 に届き、PE1 は、iBGP で受け取った印を付けて表示します。

```console
RP/0/RP0/CPU0:PE1#show bgp ipv4 unicast 198.51.100.0/28
...
      Origin IGP, metric 0, localpref 100, valid, internal, best, group-best
      Received Path ID 0, Local Path ID 1, version 87
      Extended community: VALIDITY:0 
      Origin-AS validity: valid (iBGP signalled)
```

PE1 自身の 198.51.100.0/24 の VRP は最大長が 24 なので、/28 は一致しません。CGN1 に ② と ③ を入れる前、PE1 はこの iBGP の経路に文字を付けて
いませんでした。IOS XRd 26.1.1 は、この経路の状態を計算せず、CGN1 の送った状態を表示します。通知された状態は、そのまま受け取られます。

**自分のキャッシュとセッションを持つ IOS XE のルータ** は、動きが違います。キャッシュを設定するとすぐに検証を始め、既定で Invalid の経路を選びません。

:::config IOS XE のルータ — 自分のキャッシュとのセッション(課題では使わない)
router bgp 65010
 bgp rpki server tcp 10.0.50.10 port 8282 refresh 60     ## キャッシュ。状態はすぐに計算される
 bgp bestpath prefix-validate allow-invalid              ## Invalid の経路をまた選べるようにする時だけ
:::

```console
X1#show ip bgp 203.0.113.128/25
BGP routing table entry for 203.0.113.128/25, version 24
Paths: (1 available, no best path)
  Not advertised to any peer
  Refresh Epoch 1
  65020
    10.0.112.2 from 10.0.112.2 (10.255.2.2)
      Origin IGP, metric 0, localpref 100, valid, external
      path 727F2ECA2978 RPKI State invalid
...
```

`allow-invalid` を入れると、同じ経路が `show ip bgp` で `I*>` になります。Invalid で、選ばれています。

:::drill xr-m16-6

### 3.4 IPv6 と、ルータ自身の認可

3.1 節の確認は、アドレス ファミリごとです。キャッシュは共有で、1 本の RTR セッションが IPv4 と IPv6 の VRP を運びます。それで動かす 2 行は
共有ではなく、アドレス ファミリごとにあります。

:::config PE1 — IPv6 の経路の状態と、最良経路
router bgp 65000
 address-family ipv6 unicast
  bgp origin-as validation enable            ## IPv6 の経路ごとに状態を計算する
  bgp bestpath origin-as use validity        ## Invalid の IPv6 の経路を、選択から外す
 !
!
:::

このページでは、IPv6 の経路の状態を、経路の詳細で見ます。`show bgp origin-as validity` は IPv4 の一覧で、後に `ipv6 unicast` を付けると
拒否されます。X2 の 2001:db8:f00:8000::/49 は、最大長が 48 で AS が 65010 の VRP 2001:db8:f00::/48 に覆われるので、Invalid です。

ルータは、キャッシュなしで、自分自身の認可を持つこともできます。`rpki route` は、最大長とオリジン AS を付けた認可を、手で足します。

:::config PE1 — ルータに打ち込んだ認可
router bgp 65000
 rpki route 2001:db8:f00:8000::/49 max 49 origin 65020     ## ルータ自身の VRP。キャッシュのものと並ぶ
!
:::

これは、キャッシュの VRP と同じに扱われます。下の抜粋では、キャッシュの VRP が表にあり、IPv6 のアドレス ファミリには 2 行とも入っていますが、
X2 の経路は Valid です。一致する認可が 1 つあれば足ります。

```console
RP/0/RP0/CPU0:PE1#show bgp rpki table ipv6

  Network                             Maxlen		Origin-AS	  Server
  2001:db8:f00::/48                    48		65010		  10.0.50.10
  2001:db8:f00:8000::/49               49		65020		  0.0.0.0

  Processed 2 RPKI entries
RP/0/RP0/CPU0:PE1#show bgp ipv6 unicast 2001:db8:f00:8000::/49
...
Paths: (1 available, best #1)
...
  65020
    2001:db8:102::2 from 2001:db8:102::2 (10.255.2.2)
      Origin IGP, metric 0, localpref 100, valid, external, best, group-best
      Received Path ID 0, Local Path ID 1, version 9
      Origin-AS validity: valid
```

出どころは `Server` の列で分かります。ルータ自身のエントリは、サーバが `0.0.0.0` です。キャッシュのどのエントリも、それを取り消せません。
PE1 の表は出どころの合計で、そのうち 1 つはキーボードでした。

:::drill xr-m16-7 xr-m16-8

## 4. パスの残り: BGPsec と ASPA

### 4.1 オリジン検証が確かめないもの

オリジン検証が読むのは、AS パスの番号 1 つです。X2 が 203.0.113.0/24 について見せるパスは `65020 65010` で、状態は Valid です。この X2 は正直で、X1 の
経路をそのまま渡しています。嘘つきも、同じパスを書けます。どの AS でも、65010 で終わるパスを付けて 203.0.113.0/24 をアドバタイズできて、
AS 65010 がその経路を渡したことを証明するものは、オリジン検証にはありません。

| 攻撃 | オリジン検証 |
|---|---|
| 別の AS からプレフィックスをアドバタイズ(65020 から 203.0.113.128/25) | Invalid。捕まえる |
| 最大長より長いプレフィックスをアドバタイズ | Invalid。捕まえる |
| 正しい AS で終わる、偽のパスを付けてアドバタイズ | Valid。捕まえない |
| 渡してはいけない経路を渡す(経路リーク) | 見ない |

### 4.2 BGPsec: どの AS も、次の AS へ署名する

BGPsec(RFC 8205)は、パスそのものを覆う、BGP の拡張です。UPDATE は AS_PATH の代わりに BGPsec_PATH を運び、経路を渡す AS が、それぞれ署名を
1 つ足します。署名は、それより前のすべてと、UPDATE を送る先の AS(ターゲット AS)も覆います。

:::topo
nodes:
  X1: {at: [0, 0], label: "AS 65010 (オリジン)"}
  X2: {at: [3.6, 0], label: "AS 65020"}
  PE: {at: [7, 0], label: "AS 65000"}
links:
  - {a: X1, b: X2, label: "署名 1\n65010 が 65020 宛てに"}
  - {a: X2, b: PE, label: "署名 1 と 2\n2 は 65020 が 65000 宛てに"}
:::

1. AS 65010 が 203.0.113.0/24 を生成します。プレフィックスに、自分の AS 番号と、ターゲット AS 65020 を添えて署名します。
2. AS 65020 は、この経路を渡すことにします。自分の AS 番号を足し、その前のすべてに、ターゲット AS 65000 を添えて署名します。
3. AS 65000 のルータは、2 つの AS の公開鍵で、2 つの署名を確かめます。署名が欠けているか、署名した AS 番号と合わなければ、
   その UPDATE は Not Valid です。

嘘つきは、1 つ目の署名を、自分の UPDATE へ写せません。署名 1 は「AS 65020 宛て」と言っていて、鍵を持つのは AS 65010 だけです。それがターゲット AS の
役目です。別の人宛ての署名は、自分の役に立ちません。

| 部品 | 内容 |
|---|---|
| BGPsec_PATH | 属性 33。オプションで非推移的。BGPsec の UPDATE は AS_PATH を同時に運んではならない |
| 鍵 | 曲線 P-256 の ECDSA と SHA-256(RFC 8608)。秘密鍵で署名し、秘密鍵は AS の中に置く |
| 証明書 | 鍵を AS 番号に結び付ける RPKI のルータ証明書(RFC 8209) |
| ルータが公開鍵を得る方法 | RTR バージョン 1 の Router Key PDU(RFC 8210)。VRP と同じように、キャッシュから |
| ケーパビリティ | BGPsec は、OPEN で、向きとアドレス ファミリごとにネゴシエートする。4 バイト AS のケーパビリティが必須 |
| 決定に足すもの | Valid か Not Valid。使い方は、オリジン検証の状態と同じく、ローカルのポリシー |

制約と費用は、署名から出てきます。1 つの UPDATE は、プレフィックスを 1 つだけ運びます。AS_SET(集約)が必要な UPDATE は、BGPsec_PATH を
運べません。署名は 1 つのターゲット AS のためのものなので、ピア AS ごとに別の UPDATE になり、受け手はパスの AS の数だけ署名を確かめます。
パスの途中に BGPsec を話さない AS がいると、署名はそこで終わり、保証が残るのは、その手前の AS だけです。保証そのものにも限りがあります。
UPDATE が、並んだ AS を本当に通ったことは言えますが、パケットが通ることは言えません。渡してはいけない経路も、ほかと同じように署名されます。

`router bgp` の下で、IOS XRd 26.1.1 も IOS XE 17.15(IOL)も、`bgpsec` と `bgp bgpsec` を拒否します。

```console
RP/0/RP0/CPU0:PE1(config-bgp)#bgpsec
                                 ^
% Invalid input detected at '^' marker.
RP/0/RP0/CPU0:PE1(config-bgp)#bgp bgpsec
                                   ^
% Invalid input detected at '^' marker.
X1(config-router)#bgpsec
                     ^
% Invalid input detected at '^' marker.

X1(config-router)#bgp bgpsec
                       ^
% Invalid input detected at '^' marker.
```

探した範囲の Cisco の文書に、この 2 つの OS の BGPsec 対応を述べたものは見つかりませんでした。ブループリントは BGPsec を 1.5 の下に置いていて、
1.5 はコントロールプレーンのセキュリティの設定と確認です。ここには打つものがないので、残るのは説明できることです。何に署名し、オリジン検証が
何を覆わないか、です。

### 4.3 ASPA: もう 1 つの確認、標準化の途中

ASPA(Autonomous System Provider Authorization)は、RPKI の、別の署名付きオブジェクトです。AS が、自分のプロバイダーにあたる AS を並べて宣言し、
受け手は、ありえないパス(いったん顧客へ下りて、また上がるパスなど)を見分けます。RFC ではなく、IETF でドラフトとして標準化の途中です。
ほかの確認の代わりにはなりません。オリジン検証はオリジン AS を、ASPA はパスの形を、BGPsec はパスに沿った署名を見ます。

## 5. 落とし穴と、比べてみる

### 5.1 落とし穴

- **キャッシュにつながっていても、確認とは限らない**: IOS XR では、`ESTAB` と 3 つの VRP が、どのパスも `Origin-AS validity: (disabled)` の状態と
  平気で並びます。確認にはアドレス ファミリごとの 1 行、最良経路にはもう 1 行が要ります。
- **状態は `show bgp ipv4 unicast` に出ない**: `show bgp origin-as validity` か、`show bgp ipv4 unicast <プレフィックス>` の各パスの最後の行を使います。
  見た目に普通の BGP テーブルが、Invalid の経路だらけのことがあります。
- **最大長は、保有者自身にも効く**: 192.0.2.192/26 は正しい AS から来ていて、ROA が 25 と言うので Invalid です。ブロックを分けるなら、先に ROA を
  変えます。逆に、最大長が必要以上に広いと、誰もしていないアドバタイズまで認めることになるので、RFC 9319 は、必要なく使うことを勧めていません。
- **NotFound は Invalid ではない**: どの VRP にも覆われない経路は使われ、使われるのが正しい動きです。ROA がなければ、比べるものがありません。
  NotFound を捨てると、10.99.0.0/16 と、誰も署名していないすべてを捨てることになります。
- **キャッシュがいなくなると、保護もしばらくして消える**: パージ時間が 60 秒の PE1 では、経路は 40 秒ではまだ Invalid、75 秒では NotFound で、使われて
  いました。RTR セッションの状態を見張ります。
- **iBGP で届いた状態は、送り手の言葉**: PE1(26.1.1)は、計算し直しませんでした。そして IOS XE では、`announce rpki state` の前に `send-community extended` が要ります。
  対がそろわないと、コミュニティは表示されるだけで使われません。

### 5.2 IOS XR と IOS XE

| | IOS XR 26.1.1 | IOS XE 17.15 |
|---|---|---|
| キャッシュ | `rpki server <アドレス>` と `transport tcp port <ポート>` | `bgp rpki server tcp <アドレス> port <ポート> refresh <秒>` |
| 検証が始まる時 | アドレス ファミリごとの `bgp origin-as validation enable` | キャッシュを設定した時 |
| 最良経路での Invalid(既定) | ほかと同じに選ばれる。`bgp bestpath origin-as use validity` があれば選ばれない | 選ばれない。`bgp bestpath prefix-validate allow-invalid` で選べる |
| 記号 | `show bgp origin-as validity`(V・I・N)。`show bgp` には無い | `show ip bgp` の先頭の列(V・I・N)。空でも列はある |
| 1 つのパスの状態 | `Origin-AS validity: invalid` | `RPKI State invalid` |
| ネイバーごと | ルート ポリシーの `if validation-state is invalid then drop` | ルート マップの `match rpki`(文書による。ここでは使っていない) |
| iBGP へ | `bgp origin-as validation signal ibgp` | `neighbor … send-community extended`、次に `neighbor … announce rpki state` |
| キャッシュを失った時 | パージ時間 60 秒。40 秒では Invalid、75 秒では NotFound | refresh 60 秒。VRP は 110 秒ではまだあり、200 秒では無い |

IOS XR の既定は、RFC 6811 の求めるとおりです。状態だけでは、何も除外されません。IOS XE は、言われなくても Invalid の経路を除外します。2 種類のルータの
あるネットワークには、同じ経路について意見が 2 つあり、誰かが設定でそろえるまでそのままです。

ラボ **XRT-19** で課題 M16-4、M16-5、M16-6 に取り組みます。M16-4 と M16-5 は、IPv4 のオリジン検証がない PE1 から始まります。M16-6 は
IPv6 の課題です。

<p class="tolab"><a href="/_learn?id=XRT-19">ワークスペースでラボ XRT-19 を開く</a> — <a href="h7-m16-practice-4.html">課題 M16-4、M16-5、M16-6</a></p>

:::note
このページの出力は、IOS XRd 26.1.1(PE1)、Catalyst 8000V 17.15.1a(CGN1、XLAT1)、IOS XE 17.15 の IOL(X1、X2)で、RPKI キャッシュ StayRTR 0.6.4 を
使って取得しました。抜粋では行とタイムスタンプを省き、プロンプトとコマンドは 1 行にまとめています。
次のものは、別の盤面で取得しました。その盤面では、X2 が 203.0.113.0/24 もアドバタイズし、CGN1 と XLAT1 の役を 1 台が兼ね、キャッシュの VRP は IPv4 の
3 つだけでした(3.4 節のブロックでは IPv6 のものを足しています)。2.3 節の表の、キャッシュだけ・`validation enable`・`allow invalid` の行。
`show bgp rpki server 10.0.50.10` の出力。プリペンドの試験。キャッシュを失った時(192.0.2.192/26)。自分のキャッシュとのセッションを持つ IOS XE のルータ。
3.4 節のブロック。`bgpsec` の拒否。
203.0.113.129 へのパケットが X2 で終わることは、X2 の設定から分かることです。PE1 の集約経路が、拡張コミュニティなしで CGN1 に届くことは、その文字から
の推定です。
出典: RFC 6480(RPKI)、RFC 6482 と RFC 9582(ROA。後者が前者を置き換える)、RFC 8630(TAL)、RFC 6811(オリジン検証、3 つの状態、設定しない限り除外しない)、
RFC 8481(どの経路を評価するか)、RFC 8097(iBGP での状態)、RFC 8210(RTR)、RFC 8205(BGPsec)、RFC 8608(アルゴリズム。RFC 8208 を置き換える)、
RFC 8209(ルータ証明書)、RFC 9319(最大長)。Cisco: Cisco 8000 BGP Configuration Guide の「BGP prefix origin validation mechanisms」、ASR 9000 Routing
Configuration Guide 7.10.x の「Implementing BGP」、NCS 5500 BGP Command Reference、ホワイトペーパー「BGP RPKI with XR7 on Cisco 8000」(IOS XR 7.3.1)、
IOS XE の「BGP—Origin AS Validation」(XE 16)と BGP Command Reference(IOS XE)。この話題の IOS XR 26.1.1 のガイドは使っていません。いずれも 2026 年 11 月に確認。
文書と機器が食い違う所: IOS XE の既定について、コンフィギュレーション ガイドもコマンド リファレンスも、両方の記述(Invalid の経路は既定で選ばれない/
Invalid を認めるのが既定の動作である)を持っています。機器は Invalid の経路を選びませんでした。ASR 9000 のガイドは、オリジン検証を、ある所では既定で有効、
別の所では 6.5.1 から既定で無効としています。IOS XRd 26.1.1 は無効でした。RFC 8481 は、設定しない限り、どこから来た経路も評価しなければならないと
しています。ホワイトペーパーは、iBGP の経路は検証されず、拡張コミュニティがなければ NotFound になるとしています。PE1 はこれらの経路に文字を付けませんでした。
ホワイトペーパーの `signal ibgp` はアドレス ファミリの下にあり、ここでは `router bgp` の下に入れました。
測っていないもの: IOS XE が VRP を忘れる正確な時点(110 秒から 200 秒の間)、IOS XE の `match rpki`、IPv6 の経路がある時の `show bgp ipv6 unicast origin-as validity`
の出力(コマンドは受け付けられます)。探した範囲の Cisco の文書に、この 2 つの OS の BGPsec 対応を述べたものは見つかりませんでした。2026 年 11 月 30 日の時点で、
IETF Datatracker は、ASPA の 2 つのドラフト(draft-ietf-sidrops-aspa-profile と draft-ietf-sidrops-aspa-verification)を IETF Last Call としていました。RFC では
ありません。
:::
