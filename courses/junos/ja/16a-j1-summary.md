# J1 — まとめ: 部品と流れ

3 つのページで足した部品を、1 枚の図に戻して見直します。

## 1. 1 枚の図で振り返る

図の丸数字は、ポリシーを当てる場所です。① は JUN01 の OSPF への export(J1-1)、② は JUN02 の OSPF への export(J1-2)、③ は JUN02 の BGP の import(J1-3・J1-5)、④ は JUN02 の BGP の export と集約(J1-4)です。

:::topo
nodes:
  SRV1: {at: [0, 0], kind: host, label: "SRV1 (サーバ)"}
  JUN01: {at: [2.2, 0], label: "JUN01 (Junos)"}
  JUN02: {at: [4.4, 0], label: "JUN02 (Junos)"}
  FRR1: {at: [6.6, 0], label: "FRR1 (ISP・AS 64500)"}
links:
  - [SRV1, JUN01, ""]
  - [JUN01, JUN02, "① JUN01 の export\n② JUN02 の export"]
  - [JUN02, FRR1, "③ BGP の import\n④ BGP の export と集約"]
frames:
  - {label: "AS 65000 (OSPF area 0)", nodes: [JUN01, JUN02]}
:::

機器ごとの分担は次のとおりです。

| 機器 | JNT-02 での役 | 練習すること |
|---|---|---|
| JUN01 | サーバのネットワーク(direct の 172.16.10.0/24・スタティックの 172.16.20.0/24)と検証用のネットワーク(スタティック・discard の 172.16.99.0/24)を持つ | OSPF への export(J1-1) |
| JUN02 | ISP との境界 | OSPF への export(J1-2)・BGP の import(J1-3・J1-5)・BGP の export と集約(J1-4) |
| FRR1 | ISP。変えられない | 経路を 10 本送ってくる。デフォルト ルート・パブリック アドレス・プライベート アドレス・/25 が混ざる |
| SRV1 | サーバ | 端から端まで届くかの確かめ(J1-4) |

## 2. 3 つの問い

**ポリシーは、どこに書いて、どこで効くのか。** ポリシーは 1 度書いて、import か export に当てます。どのプロトコルでも同じ書き方です。import は受け取った経路がルーティング テーブルに入る前に、export はルーティング テーブルの経路が広告される前に効きます。

**1 つの経路は、どの順に評価されるのか。** 評価は term の順、ポリシー チェーンの順です。`accept` か `reject` で止まり、止まらなければデフォルト ポリシーへ進みます。

**どのポリシーも決めなかった経路は、どうなるのか。** デフォルト ポリシーはプロトコルごとに違います。BGP の import なら受け入れ、OSPF の export なら拒むので、何を拒み、何を受け入れるかは、最後まで自分で書き切ります。

## 3. 用語と部品

この単元の用語を並べます。

| Junos の用語 | 何か | 身近なたとえ | IOS では | IOS XR では |
|---|---|---|---|---|
| policy-statement | 名前を付けたポリシー。`policy-options` の下に書く | 手順書 | route-map | route-policy |
| term | ポリシーの中の 1 つの規則。上から順に調べる | 手順書の 1 項目 | route-map の 1 つのシーケンス | `if` の 1 つの節 |
| from | 当たる条件 | 「次の場合は」 | `match` | `if` の条件 |
| then | 当たった時のアクション | 「こうする」 | `set` と permit・deny | `then` の中の文 |
| accept・reject | 評価を終わらせるアクション(終端アクション) | 判子を押す | permit・deny | `done`・`drop` |
| 属性を変えるアクション | metric・local-preference・community などを書き換える。評価は終わらない | 付箋を貼る | `set` | `set` |
| next term・next policy | 評価を次の term・次のポリシーへ進める(流れの制御) | 「次の項へ」 | `continue` に近い | —(文はそのまま次へ続く) |
| import・export | ポリシーを当てる向き | 入口と出口の検問 | `neighbor … in`・`redistribute` | `route-policy … in`・`out` |
| ポリシー チェーン | import・export に並べた複数のポリシー | 検問所の列 | —(1 か所に 1 つ) | —(1 か所に 1 つ。`apply` で呼ぶ) |
| デフォルト ポリシー | ポリシー チェーンの最後に控える、プロトコルごとの決まり | 最後の窓口 | 暗黙の deny(ここが違う) | 終わりで破棄(ここが違う) |
| route-filter | プレフィックスと長さの条件 | 宛名の範囲 | prefix-list の `ge`・`le` | prefix-set |

## 4. 取り違えやすい点

- **当たらなかった経路は、ポリシーの終わりで捨てられるとは限らない。**ポリシー チェーンの終わりで、そのプロトコルのデフォルト ポリシーに渡る。BGP の import なら受け入れ、OSPF の export なら拒む。拒みたいなら、最後に `then reject` だけの term を書く。
- **属性を変えても評価は終わらない。**metric や local-preference を書いた term に当たっても、`accept` か `reject` が出るまで次の term、次のポリシーへ進む。
- **ポリシー チェーンの前のポリシーが accept すると、後ろのポリシーは見られない。**タグを付けるポリシーは、受け入れるポリシーより前に置く。
- **`set` で足した term は末尾に付く。**先に `then reject` だけの term があれば、後から足した term には届かない。並べ替えは `insert`。
- **`test policy` は当てた時の結果と違うことがある。**デフォルトのアクションを常に accept として数える([policy-statement のページの 2.8 節](11-j1-policy-statement.html#s2-8))。

## 5. 部品ごとの設定の場所

設定例は各ページにあり、この表は、どのルータのどこに書くかだけを示します。

| 部品 | ルータ | 書く場所 |
|---|---|---|
| ポリシーの本体 | JUN01、JUN02 | `policy-options` の下の `policy-statement <名前>` |
| community、prefix-list | JUN02 | `policy-options` の下の `community <名前>`、`prefix-list <名前>` |
| OSPF への export | JUN01、JUN02 | `protocols ospf` の `export <名前>` |
| BGP の import、export | JUN02 | `protocols bgp` の直下、`group` の下、`neighbor` の下のどれか。neighbor は group を、group は全体を置き換える |
| 集約経路 | JUN02 | `routing-options aggregate route <プレフィックス>`。出すには export ポリシーの `from protocol aggregate` |
| 自分の AS 番号 | JUN02 | `routing-options autonomous-system` |

:::note
出典は各ページにあります。用語の表の IOS XR の欄は、IOS XR トラック M5 によります。
:::
