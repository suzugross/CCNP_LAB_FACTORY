# J1 — policy-statement: term と評価の順

ラボは JNT-02 です。JUN01 と JUN02 は Junos のルータ(vJunos-Evolved)で、J0 の範囲(アドレス・OSPF・スタティック ルート)と、JUN02 と FRR1 の間の BGP セッションが組んであります。ポリシーは何もありません。FRR1 は ISP の役の FRRouting のルータで、あなたは変更できません。SRV1 はサーバの役で、後ろにサーバのネットワーク 172.16.20.0/24 を持ちます。

:::topo
nodes:
  SRV1: {at: [0, 0], kind: host, label: "SRV1 (サーバ)"}
  JUN01: {at: [2.2, 0], label: "JUN01 (Junos)"}
  JUN02: {at: [4.4, 0], label: "JUN02 (Junos)"}
  FRR1: {at: [6.6, 0], label: "FRR1 (ISP・AS 64500)"}
links:
  - {a: SRV1, b: JUN01, la: "eth1 .10", lb: "et-0/0/1 .1", label: "172.16.10.0/24"}
  - {a: JUN01, b: JUN02, la: "et-0/0/0 .1", lb: "et-0/0/0 .2", label: "10.0.12.0/30"}
  - {a: JUN02, b: FRR1, la: "et-0/0/1 .1", lb: "eth1 .2", label: "10.0.23.0/30 eBGP"}
frames:
  - {label: "AS 65000 (OSPF area 0)", nodes: [JUN01, JUN02]}
:::

## 1. なぜ term に分けて書くのか

### 1.1 困りごと: 1 つの出口で、経路ごとに扱いを変えたい

JUN01 が OSPF へ出したいものを並べると、direct のネットワークはそのまま、スタティック ルートのネットワークは metric を変えて、検証用のネットワークは出さない、です。
出どころも扱いも違う経路を、OSPF という 1 つの出口に、1 つのポリシーで通したい。

### 1.2 それ以前の手

IOS では、出入りを選ぶ道具がプロトコルと向きによって違います。OSPF へ入れるなら `redistribute` に route-map を付け、BGP ネイバーから受け取る経路なら `neighbor … route-map … in` や `prefix-list`、`distribute-list` を使います。

IOS では、出どころごとに `redistribute connected route-map …` と `redistribute static route-map …` を書き分けます。
route-map の中は、シーケンス番号の順に `match` と `set` を書き、`permit` か `deny` で決めます。どのシーケンスにも当たらなければ
暗黙の deny です。

IOS XR の RPL では、`if` … `elseif` … `else` を上から書き、`pass`・`done`・`drop` で決めます。終わりまでに受け入れも
書き換えもされなかった経路は捨てられます。RPL は IOS XR トラックの M5 で見たとおりアタッチ ポイントに当て、ポリシーの無い eBGP ネイバーとは何も交換しません。

### 1.3 Junos の答え

Junos は、どのプロトコルにも同じ仕組みを使います。

- ポリシーは `policy-options` の下に `policy-statement` として 1 度書きます。
- それをプロトコルに **import**(プロトコル → ルーティング テーブル)か **export**(ルーティング テーブル → プロトコル)として当てます。
- どのプロトコルにも**デフォルト ポリシー**があり、自分のポリシーが決めなかった経路を最後に引き受けます。

最後の点が IOS・IOS XR との大きな違いです。自分のポリシーのどこにも当たらなかった経路は、そこで捨てられるとは限りません。そのプロトコルのデフォルト ポリシーに渡ります。

ポリシーの中には、名前を付けた **term** を並べます。各 term は「当たる条件(`from`)」と「当たった時のアクション(`then`)」の組です。
出どころ(`protocol direct`・`protocol static`)も条件の 1 つなので、1 つのポリシーで direct のネットワークもスタティック ルートも扱えます。
term は上から順に調べ、`accept` か `reject` が出たところで止まります。

#### ポリシーが効く 2 つの場所

```mermaid
flowchart LR
  NB1["ネイバー<br>(BGP・OSPF など)"] -- "受け取った経路" --> IMP{{"import<br>ポリシー"}}
  IMP --> RT["ルーティング テーブル inet.0"]
  OWN["自分の経路<br>direct・static・aggregate"] --> RT
  RT --> EXP{{"export<br>ポリシー"}}
  EXP -- "広告する経路" --> NB2["ネイバー"]
```

**import** は、プロトコルが受け取った経路をルーティング テーブルに入れる前に効きます。**export** は、ルーティング テーブルの経路をプロトコルが広告する前に効きます。ですから、export で選べるのはルーティング テーブルにある経路です。OSPF への export は、スタティック ルートでも BGP の経路でも、ルーティング テーブルにあるものから選べます。

OSPF と IS-IS はリンク ステートのプロトコルなので、受け取った LSA そのものを import で止めることはできません。OSPF の import ポリシーが選べるのはルーティング テーブルに入れる外部経路だけです。この単元では import は BGP で使います。

## 2. 仕組み

### 2.1 policy-statement の形

設定のツリーの上では、ポリシーはこう並びます(`show policy-options` の形)。

```
policy-options {
    policy-statement 名前 {
        term 名前 {
            from {
                条件;
                条件;
            }
            then {
                動作;
                動作;
            }
        }
        term 名前 { … }
        then 動作;          ← term の後ろの then は、名前の無い最後の term
    }
}
```

- term の名前は自由です(`LAN`・`SRV`・`REST` など)。名前は評価に関係なく、並び順だけが効きます。
- `from` は省けます。`from` の無い term は、すべての経路に当たります。
- term の外の `then` は、最後に置かれる名前の無い term です。どの term にも当たらなかった経路に効きます。

作ったポリシーは 2 つの方法で見られます。設定モードの `show policy-options policy-statement 名前` は設定の形で、運用モードの
`show policy 名前` はルータが読み込んだ形で見せます。後者は、ポリシーがどこかで使われていると `[RESOLVED]` と出ます。

### 2.2 from: 同じ種類は OR、違う種類は AND

`from` に条件を並べると、**違う種類の条件はすべて当たる必要があり(AND)**、**同じ種類の値はどれか 1 つ当たればよい(OR)**
とされます。ただし route-filter・prefix-list・prefix-list-filter は、まとめて 1 つの並びとして最長一致で引かれます
(次のページの 2.3 節・2.5 節)。次の term は「出どころが static **か** aggregate で、**かつ** 172.16.0.0/12 の中」の経路に当たります。

```
term t {
    from {
        protocol [ static aggregate ];
        route-filter 172.16.0.0/12 orlonger;
    }
    then accept;
}
```

この盤面の JUN02 で試すと、当たったのは集約経路 172.16.0.0/16 の 1 本だけでした。JUN02 には 172.16.0.0/12 の中のスタティック ルートが無く、
172.16.10.0/24 と 172.16.20.0/24 は出どころが OSPF だからです。

この単元でよく使う条件は次のとおりです。

| 条件 | 当たるもの |
|---|---|
| `protocol direct`・`static`・`ospf`・`bgp`・`aggregate` | 経路の出どころ。`show route` の `[Direct/0]` などの名前 |
| `route-filter プレフィックス マッチ タイプ` | プレフィックスと長さ(次のページ) |
| `prefix-list 名前` | 名前を付けたプレフィックスの並び(次のページ) |
| `neighbor アドレス` | そのネイバーから受け取った経路 |
| `community 名前` | その community を持つ経路 |

Juniper は、export ポリシーで `from` を省くと思わぬ結果になると注意しています。from の無い `then accept` だけのポリシーを
JUN01 の OSPF に当てると、direct の 172.16.10.0/24 と、スタティック ルートの 172.16.20.0/24・172.16.99.0/24 の 3 本がすべて外部経路として
出ていきました。

### 2.3 then: 3 種類のアクション

| 種類 | アクション | 評価は |
|---|---|---|
| 終端アクション | `accept`・`reject` | そこで終わる(このポリシーも、後ろのポリシーも見ない) |
| 流れの制御 | `next term`・`next policy` | 次の term へ・次のポリシーへ進む |
| 属性を変えるアクション | `metric`・`external type`・`local-preference`・`community add`・`as-path-prepend` など | 書き換えて、**次の term へ進む** |

3 つ目が要です。属性を変えるアクションだけを書いた term は、当たっても評価を終わらせません。JUN01 の OSPF に次のポリシーを当てると、
172.16.20.0/24 は 1 つ目の term で metric 77 を付けられ、2 つ目の term で受け入れられました。

```
term SET {
    from {
        route-filter 172.16.20.0/24 exact;
    }
    then metric 77;           ← accept が無い。評価は次の term へ
}
term ACCEPT {
    from {
        protocol static;
    }
    then accept;
}
```

```console
admin@jun02> show ospf database external extensive
    OSPF AS SCOPE link state database
 Type       ID               Adv Rtr           Seq      Age  Opt  Cksum  Len
Extern   172.16.20.0      192.168.0.1      0x80000003    10  0x22 0x8d9a  36
  mask 255.255.255.0
  Topology default (ID 0)
    Type: 2, Metric: 77, Fwd addr: 0.0.0.0, Tag: 0.0.0.0
  Aging timer 00:59:49
  Installed 00:00:07 ago, expires in 00:59:50
  Last changed 00:00:07 ago, Change count: 3
Extern   172.16.99.0      192.168.0.1      0x80000001    10  0x22 0x2404  36
  mask 255.255.255.0
  Topology default (ID 0)
    Type: 2, Metric: 0, Fwd addr: 0.0.0.0, Tag: 0.0.0.0
```

検証用の 172.16.99.0/24 も 2 つ目の term(出どころが static)に当たり、metric 0 のまま出ています。

### 2.4 評価の順: term → 次のポリシー → デフォルト ポリシー

ポリシーは import や export に**並べて**当てることができます。並べたものを**ポリシー チェーン**と呼びます。

1 つの経路は、次の順に調べられます。

```mermaid
flowchart TD
  R["経路"] --> T1["ポリシー 1 の term を上から"]
  T1 -- "accept か reject" --> END["決まり(ここで終わり)"]
  T1 -- "どれにも当たらない・属性を変えただけ・next policy" --> P2["ポリシー 2 の term を上から"]
  P2 -- "accept か reject" --> END
  P2 -- "決まらない" --> D["デフォルト ポリシー<br>(プロトコルごと)"]
  D --> END
```

Juniper の言い方では「accept か reject のアクションが実行されたところで、ポリシー チェーンの評価は終わる」です。ですから、前のポリシーの最後に
`then accept` があると、後ろのポリシーには何も届きません。JUN02 の BGP の import を `[ A B2 ]` にし、B2 で 10.200.0.0/16 を
拒むように書いても、A の最後に `then accept` がある間は 10.200.0.0/16 が使われました。A の `then accept` を消すと、
10.200.0.0/16 は B2 に拒まれて hidden になりました。

どちらのポリシーも決めなかった経路は、デフォルト ポリシーに渡ります。OSPF の export なら拒まれ、BGP の import なら受け入れられます。

`next policy` は、残りの term を飛ばして次のポリシーへ進めます。`next term` は次の term へ進めますが、これは何も書かない時の
振る舞いと同じなので、明示したい時に使います。

#### デフォルト ポリシーの中身

J0 の表に、この単元で使う向きを足して並べます。

| プロトコル | 既定の import | 既定の export |
|---|---|---|
| OSPF | OSPF の経路をすべて受け入れる | すべて拒む(自分のインターフェースと学んだ経路は、export でなくフラッディングで伝わる) |
| BGP | ネイバーから受け取った経路をすべて受け入れる | 使っている BGP の経路を広告する。受け取ったネイバーと同じ AS の eBGP ネイバーへは返さない。iBGP の決まりも守る |

この表のとおり、ポリシーが無い状態の JUN02 は ISP の 10 本の経路をすべて受け入れ、ISP へは何も広告していません。

```console
admin@jun02> show bgp summary
Threading mode: BGP I/O
Default eBGP mode: advertise - accept, receive - accept
Groups: 1 Peers: 1 Down peers: 0
Table          Tot Paths  Act Paths Suppressed    History Damp State    Pending
inet.0
                      10         10          0          0          0          0
Peer                     AS      InPkt     OutPkt    OutQ   Flaps Last Up/Dwn State|#Active/Received/Accepted/Damped...
10.0.23.2             64500         46         46       0       0       19:40 Establ
  inet.0: 10/10/10/0

admin@jun02> show route advertising-protocol bgp 10.0.23.2

admin@jun02>
```

ピアの下の `inet.0: 10/10/10/0` は、使っている・受け取った・受け入れた・抑えた経路の数です。広告は空です。

#### 1 つの経路を追う: import のポリシー チェーン

ISP から来る 198.51.100.128/25 が、JUN02 の import `[ TAG-198 FILTER-IN ]` をどう通るかを追います。route-filter の細かい書き方は次のページで扱います。図の番号にカーソルを置く(スマホは押す)と、そのブロックの設定が小窓に出て、下の設定例の行に色が付きます。

:::walk
legend: 線の上は BGP で届く経路。ポリシーは左から順に評価し、accept か reject が出たところで終わる。
rows:
  - {node: FRR1, say: ["~ISP が UPDATE で経路を送る"]}
  - {wire: "[[経路 198.51.100.128/25]] _AS パス 64500"}
  - panel: JUN02
    sub: ISP との境界
    items:
      - ref: 1
        head: "**group ISP の import** `import [ TAG-198 FILTER-IN ]`"
        say: ["並べた順に評価する。まず TAG-198"]
      - ref: 2
        head: "**TAG-198** 198.51.100.0/24 にタグを付ける"
        match:
          - ["term t  from route-filter 198.51.100.0/24 exact", false, "当たらない(/25 は /24 そのものではない)"]
        then: ["→ どの term にも当たらないまま TAG-198 が終わる → 次のポリシー FILTER-IN へ"]
      - ref: 3
        head: "**FILTER-IN** 受け入れるものを絞る"
        match:
          - ["term PRIVATE  from route-filter 10.0.0.0/8 orlonger …", false, 当たらない]
          - ["term LEN  from route-filter 0.0.0.0/0 prefix-length-range /16-/24", false, "当たらない(長さ /25)"]
          - ["term REST  (from なし) then reject", true, "当たる → `reject`"]
      - {say: ["~ルーティング テーブルには残るが使われない(hidden・Rejected by import policy)"]}
  - {aside: "198.51.100.0/24 なら", say: ["②に当たる → local-preference 150・community 65000:200 を付ける。accept は書いていないので評価は続く → ③の LEN で `accept`"]}
  - {aside: "③の REST を書かないと", say: ["~FILTER-IN の終わりまで当たらない → ポリシー チェーンの終わり → BGP の既定(受け入れ) → /25 が使われる"]}
:::

:::config JUN02 — 受け取る経路にタグを付けてから絞る(import のポリシー チェーン)
set policy-options community CUST members 65000:200                                  ## ② 付ける community に名前を付ける
set policy-options policy-statement TAG-198 term t from route-filter 198.51.100.0/24 exact   ## ② 198.51.100.0/24 そのものだけ
set policy-options policy-statement TAG-198 term t then local-preference 150          ## ② 属性を変えるだけ。accept は書かない
set policy-options policy-statement TAG-198 term t then community add CUST            ## ② 
set policy-options policy-statement FILTER-IN term PRIVATE from route-filter 10.0.0.0/8 orlonger     ## ③ プライベート アドレスの 2 つの範囲
set policy-options policy-statement FILTER-IN term PRIVATE from route-filter 192.168.0.0/16 orlonger ## ③ 
set policy-options policy-statement FILTER-IN term PRIVATE then reject                ## ③ 当たったら拒んで評価を終える
set policy-options policy-statement FILTER-IN term LEN from route-filter 0.0.0.0/0 prefix-length-range /16-/24 ## ③ 長さが /16 から /24
set policy-options policy-statement FILTER-IN term LEN then accept                    ## ③ 当たったら受け入れて評価を終える
set policy-options policy-statement FILTER-IN term REST then reject                   ## ③ 残りすべてを拒む。無ければ BGP の既定(受け入れ)へ
set protocols bgp group ISP import [ TAG-198 FILTER-IN ]                              ## ① 並べた順に評価する
:::

結果の例: 受け入れたのは 4 本で、残りの 6 本は hidden です。

```console
admin@jun02> show route receive-protocol bgp 10.0.23.2 table inet.0

inet.0: 19 destinations, 19 routes (13 active, 0 holddown, 6 hidden)
  Prefix                  Nexthop              MED     Lclpref    AS path
* 172.31.0.0/16           10.0.23.2            0                  64500 I
* 192.0.2.0/24            10.0.23.2            0                  64500 I
* 198.51.100.0/24         10.0.23.2            0                  64500 I
* 203.0.113.0/24          10.0.23.2            0                  64500 I

admin@jun02> show route receive-protocol bgp 10.0.23.2 hidden table inet.0

inet.0: 19 destinations, 19 routes (13 active, 0 holddown, 6 hidden)
  Prefix                  Nexthop              MED     Lclpref    AS path
  0.0.0.0/0               10.0.23.2            0                  64500 I
  10.200.0.0/16           10.0.23.2            0                  64500 I
  100.64.0.0/10           10.0.23.2            0                  64500 I
  192.168.50.0/24         10.0.23.2            0                  64500 I
  198.18.0.0/15           10.0.23.2            0                  64500 I
  198.51.100.128/25       10.0.23.2            0                  64500 I
```

デフォルト ルート(/0)は LEN の長さの範囲に入らないので、REST に拒まれました。172.31.0.0/16 はプライベート アドレスですが、PRIVATE に 172.16.0.0/12 を書いていないので受け入れられています。ポリシーは書いたとおりにしか働きません。

### 2.5 term の順と insert

`set` で term を足すと、そのポリシーの**末尾**に付きます。先に `then reject` だけの term を作ってから受け入れる term を足すと、
受け入れる term は reject の後ろに並び、何も受け入れません。

```console
admin@jun01# show policy-options policy-statement ORDER
term REST {
    then reject;
}
term LAN {
    from {
        route-filter 172.16.10.0/24 exact;
    }
    then accept;
}

admin@jun01# run test policy ORDER 172.16.0.0/16
Policy ORDER: 0 prefix accepted, 8 prefix rejected
```

並べ替えは `insert` です。`insert policy-options policy-statement ORDER term LAN before term REST` で LAN が REST の前に移り、
同じ試しで 3 本が accepted になりました(172.16.10.0/24 が inet.0・inet.2・inet.3 の 3 つのテーブルにあるため。2.8 節)。

ポリシー チェーンにも順があります。`set protocols ospf export 名前` は、すでにある並びの**後ろに足します**。
`export LAN-TO-OSPF` の後に `set protocols ospf export WIDE` を打つと、`export [ LAN-TO-OSPF WIDE ];` になりました。
並びを最初から書き直すなら、`delete protocols ospf export` の後に `set protocols ospf export [ X Y ]` と書きます。
`show configuration | display set` では、並びが 1 行ずつ、評価される順に出ます。

### 2.6 OSPF へ export する: 外部経路のタイプと metric

`set protocols ospf export 名前` で当てたポリシーが受け入れた経路は、OSPF の外部経路(type 5 の LSA)として広告されます。
既定では **type 2・metric 0** です。受け取った側では、外部経路の preference の 150 でルーティング テーブルに入ります。

```console
admin@jun02> show ospf database external extensive
    OSPF AS SCOPE link state database
 Type       ID               Adv Rtr           Seq      Age  Opt  Cksum  Len
Extern   172.16.10.0      192.168.0.1      0x80000001    11  0x22 0xfa86  36
  mask 255.255.255.0
  Topology default (ID 0)
    Type: 2, Metric: 0, Fwd addr: 0.0.0.0, Tag: 0.0.0.0
```

タイプと metric は then で変えます。`then metric 50` と `then external type 1` で type 1・metric 50 になり、JUN02 では
JUN02 までの内部のコスト 1 を足した metric 51 になりました(3.1 節の例)。

```console
admin@jun02> show route 172.16.20.0/24

inet.0: 19 destinations, 19 routes (19 active, 0 holddown, 0 hidden)
+ = Active Route, - = Last Active, * = Both

172.16.20.0/24     *[OSPF/150] 00:00:09, metric 51, tag 0
                    >  to 10.0.12.1 via et-0/0/0.0
```

OSPF を動かしているインターフェースのネットワーク(J0 で area 0 に入れたリンクと lo0)は、export を書かなくても OSPF が自分で伝えます。
export が要るのは、それ以外の経路を外部経路として出す時です。

### 2.7 BGP の経路を OSPF へ

OSPF の export が選ぶのはルーティング テーブルの経路なので、BGP で学んだ経路も選べます。`from protocol bgp` と route-filter で 1 本に絞ると、
その経路が BGP の経路としてルーティング テーブルにある間だけ OSPF に出ます。JUN02 が ISP のネットワーク 203.0.113.0/24 だけを OSPF に出すポリシーは次のとおりです。

:::config JUN02 — BGP で学んだ 1 本の経路を OSPF へ
set policy-options policy-statement ISPNET-TO-OSPF term t from protocol bgp                   ## 出どころが BGP の経路
set policy-options policy-statement ISPNET-TO-OSPF term t from route-filter 203.0.113.0/24 exact ## そのうち 203.0.113.0/24 だけ(AND)
set policy-options policy-statement ISPNET-TO-OSPF term t then accept                          ## 
set protocols ospf export ISPNET-TO-OSPF                                                       ## ほかの BGP の経路は OSPF の既定(拒む)へ
:::

JUN01 は、これを OSPF の外部経路として学びます。

```console
admin@jun01> show route 203.0.113.0/24

inet.0: 10 destinations, 10 routes (10 active, 0 holddown, 0 hidden)
+ = Active Route, - = Last Active, * = Both

203.0.113.0/24     *[OSPF/150] 00:00:09, metric 0, tag 0
                    >  to 10.0.12.2 via et-0/0/0.0
```

ISP の group を `deactivate` して commit すると、JUN02 の BGP の経路が消え、JUN02 はこの外部経路を取り下げます
(`show ospf database external` で Age が 3600 になる)。JUN01 のルーティング テーブルからも消えました。group を `activate` すると戻りました。
出す経路が BGP の経路そのものなので、ISP とのセッションに付いてきます。

`from protocol bgp` だけで route-filter を書かないと、ISP から受け取ったすべての経路が OSPF に出ます。

### 2.8 test policy の読み方と罠

`test policy 名前 プレフィックス` は、ルーティング テーブルの中でそのプレフィックスに含まれる経路を、ポリシーに通して見せます。
当てる前に試せる便利な道具ですが、3 つのことに気を付けます。

- **デフォルトのアクションを常に accept として数えます。**Juniper の文書も「test policy は常に accept をデフォルト ポリシーとして使う」と書いています。
  OSPF の export なら拒まれる経路も、accepted に入ります。
- **inet.0 のほかのテーブルも数えます。**inet.2・inet.3・mgmt_junos.inet.0 の経路も評価します。
- **使われていない(hidden の)経路は評価しません。**import で拒んだ経路を試すには、import を外してから試します。

3.1 節のポリシー(スタティック ルート 172.16.20.0/24 だけを出す)を JUN01 で試すと、8 本が accepted になります。実際に OSPF に出るのは
1 本です。

```console
admin@jun01> test policy SRV-TO-OSPF 172.16.0.0/16

inet.0: 9 destinations, 9 routes (9 active, 0 holddown, 0 hidden)
+ = Active Route, - = Last Active, * = Both

172.16.10.0/24     *[Direct/0] 00:20:06
                    >  via et-0/0/1.0
172.16.10.1/32     *[Local/0] 00:20:06
                       Local via et-0/0/1.0
172.16.20.0/24     *[Static/5] 00:20:06
                    >  to 172.16.10.10 via et-0/0/1.0
172.16.99.0/24     *[Static/5] 00:21:12
                       Discard

inet.2: 5 destinations, 5 routes (5 active, 0 holddown, 0 hidden)
+ = Active Route, - = Last Active, * = Both

172.16.10.0/24     *[Direct/0] 00:20:06
                    >  via et-0/0/1.0
172.16.10.1/32     *[Local/0] 00:20:06
                       Local via et-0/0/1.0

inet.3: 5 destinations, 5 routes (5 active, 0 holddown, 0 hidden)
+ = Active Route, - = Last Active, * = Both

172.16.10.0/24     *[Direct/0] 00:20:06
                    >  via et-0/0/1.0
172.16.10.1/32     *[Local/0] 00:20:06
                       Local via et-0/0/1.0

Policy SRV-TO-OSPF: 8 prefix accepted, 0 prefix rejected
```

結果を確かめるなら、当てた後の出口を見ます。OSPF への export なら、ネイバーでの `show ospf database external`、BGP の export なら
`show route advertising-protocol bgp ネイバー`、BGP の import なら `show route receive-protocol bgp ネイバー` と、`hidden` を付けた同じものです。

### 2.9 commit で見つかる誤り

まだ無いポリシーや prefix-list を指定すると、commit(と `commit check`)がはじきます。

```console
admin@jun01# set protocols ospf export NO-SUCH-POLICY

admin@jun01# commit check
[edit protocols]
  'ospf'
    warning: requires 'OSPF' license
  'policy-options'
    Policy error: Policy NO-SUCH-POLICY referenced but not defined
error: configuration check-out failed
```

`from prefix-list NO-SUCH-LIST` も、`Policy error: NO-SUCH-LIST prefix-list referenced (in term t) but not defined` で止まります。
名前の打ち間違いは、動かしてから気づくのでなく、commit の時点で分かります。

## 3. 設定例

### 3.1 OSPF へスタティック ルートを 1 つ、type 1 で

JUN01 のスタティック ルートのうち、サーバのネットワーク 172.16.20.0/24 だけを、type 1・metric 50 の外部経路として OSPF へ出します。

:::config JUN01 — スタティック ルートを 1 つ選んで OSPF へ
set policy-options policy-statement SRV-TO-OSPF term SRV from protocol static                  ## 出どころがスタティック ルート
set policy-options policy-statement SRV-TO-OSPF term SRV from route-filter 172.16.20.0/24 exact ## そのうち 172.16.20.0/24 だけ(AND)
set policy-options policy-statement SRV-TO-OSPF term SRV then metric 50                        ## 外部経路の metric
set policy-options policy-statement SRV-TO-OSPF term SRV then external type 1                  ## type 1(内部のコストを足して比べる)
set policy-options policy-statement SRV-TO-OSPF term SRV then accept                           ## ここで決める。ほかは OSPF の既定(拒む)へ
set protocols ospf export SRV-TO-OSPF                                                          ## OSPF の出口に当てる
:::

```console
admin@jun02> show ospf database external extensive
    OSPF AS SCOPE link state database
 Type       ID               Adv Rtr           Seq      Age  Opt  Cksum  Len
Extern   172.16.20.0      192.168.0.1      0x80000001     9  0x22 0xfec6  36
  mask 255.255.255.0
  Topology default (ID 0)
    Type: 1, Metric: 50, Fwd addr: 0.0.0.0, Tag: 0.0.0.0
  Aging timer 00:59:50
  Installed 00:00:08 ago, expires in 00:59:51
  Last changed 00:00:08 ago, Change count: 1
```

### 3.2 IOS・IOS XR から Junos へ

| IOS では | IOS XR では | Junos では |
|---|---|---|
| `route-map 名前 permit 10` | `route-policy 名前` | `policy-statement 名前 term 名前` |
| `match ip address prefix-list P` | `if destination in P then` | `from route-filter …`・`from prefix-list P` |
| `match` に出どころは無い。`redistribute static route-map …` で出どころごとに分ける | アタッチ ポイントごとに分ける | `from protocol static` |
| `set metric 50`・`set metric-type type-1` | `set …` | `then metric 50`・`then external type 1` |
| permit・deny | `done`・`drop` | `then accept`・`then reject` |
| どのシーケンスにも当たらない: 暗黙の deny | 終わりまで受け入れなし: 破棄 | ポリシー チェーンの終わり: プロトコルのデフォルト ポリシー |
| `router ospf 1` の `redistribute static subnets route-map 名前` | `router ospf` の `redistribute static route-policy 名前` | `set protocols ospf export 名前` |

## 実践

ラボ **JNT-02** に移り、課題 J1-1 と J1-2 に取り組みます。

<p class="tolab"><a href="/_learn?id=JNT-02">ワークスペースでラボ JNT-02 を開く</a> — <a href="12-j1-practice.html">課題</a></p>

:::note
出典: Juniper Networks『Routing Policies, Firewall Filters, and Traffic Policers User Guide』(2026-06-23)のポリシーの構造・
term・終端アクションと流れの制御・連鎖の評価の節、「Testing a Routing Policy」(test policy は常に accept を既定として使う)。
『OSPF User Guide』(2026-06-18)の import と export の節(既定の export は拒む・export で from を省くと思わぬ結果になる・
既定は type 2 の外部 metric)。既定の import と export の表は『Routing Policies, Firewall Filters, and Traffic Policers User Guide』の「Default Routing Policies」、連鎖が accept か reject で終わることは『OSPF User Guide』の import と export の節、ポリシーの無い eBGP の既定(受け取りも広告も許す)と、受け取った経路を同じ AS の eBGP の隣へ返さない決まりは『BGP User Guide』(2026-07-09)による。IOS XR の振る舞いは IOS XR トラック M5 による。出力は containerlab の vJunos-Evolved
(Junos OS Evolved 26.2R1.7)で取ったものです。
:::
