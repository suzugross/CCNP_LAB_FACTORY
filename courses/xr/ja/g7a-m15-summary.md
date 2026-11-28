# M15 — まとめ: 部品と流れ

TE には部品がたくさん出てきましたが、起きることは順に並びます。情報を配る、道を計算する、張る、パケットを乗せる、保つ、壊れたら直す、です。このページでは 1 本のトンネルを追って、部品を元の順に戻します。

## 1. 1 枚の図で振り返る

図は、PE1 から PE2 へ上の道を通る tunnel-te1 が、できてから故障を切り抜けるまでです。丸数字は起きる順番で、機器の名前に付いた番号は、そのルータの中で起きることです。

:::topo
nodes:
  CE1: {at: [0, 1], kind: host, label: "CE1"}
  PE1: {at: [1.9, 1], label: "PE1 (② ⑤ ⑥ ⑨)"}
  P1: {at: [4, 0], label: "P1 = PLR (⑦ ⑧)"}
  P2: {at: [6.6, 0], label: "P2 = MP"}
  P3: {at: [4, 2], label: "P3"}
  P4: {at: [6.6, 2], label: "P4"}
  PE2: {at: [8.7, 1], label: "PE2 (テール)"}
  CE2: {at: [10.6, 1], kind: host, label: "CE2"}
links:
  - {a: CE1, b: PE1}
  - {a: PE1, b: P1, label: "③ Path →\n← ④ Resv"}
  - {a: P1, b: P2, style: dashed, label: "③ ④\n× ⑦ ここが故障"}
  - {a: P2, b: PE2, label: "③ ④"}
  - {a: PE1, b: P3}
  - {a: P3, b: P4, label: "⑦ バックアップ"}
  - {a: P4, b: PE2}
  - {a: P1, b: P3, label: "⑦"}
  - {a: P2, b: P4, label: "⑦"}
  - {a: PE2, b: CE2}
frames:
  - {label: "① IS-IS がリンクの TE の情報を全ルータへ配る", nodes: [PE1, P1, P2, P3, P4, PE2]}
:::

道ができるまで:

- ① 各ルータが、自分から出る向きのリンクの帯域、TE メトリック、色を IS-IS で配ります。全ルータが、それを集めた TE トポロジを持ちます。
- ② PE1 が CSPF を動かします。制約に合わないリンクを落とし、残りで最短を選びます。
- ③ PE1 の Path が、ERO に書いた道を下流へ進みます。
- ④ PE2 の Resv が同じ道を上流へ戻り、ホップごとに帯域を予約して、ラベルを配ります。

パケットを乗せて、保つ:

- ⑤ PE1 の autoroute、静的経路、FA のどれかが、トラフィックをトンネルへ向けます。
- ⑥ 帯域が足りない時は優先度が譲る側を決めます。あとで再最適化が、新しい LSP を張ってから古いほうを消します。

P1 から P2 へのリンクが落ちた時:

- ⑦ PLR の P1 が、ヘッドエンドを待たずにバックアップ トンネルへ切り替えます。MP の P2 が期待するラベルに替え、その上にバックアップのラベルを積みます。
- ⑧ P1 が PathErr(Notify、local repair)で PE1 に知らせます。LSP は up のままです。
- ⑨ PE1 が故障を避ける新しい LSP を張り、そちらへトラフィックを移します。ほかに道がなければ、LSP はバックアップに載ったままです。

## 2. 4 つの問い

**道を決めるのは誰か。** ヘッドエンドだけです。途中のルータは ERO に従い、自分では計算しません。ヘッドエンドが読むのは IGP が広告した帯域なので、しきい値をまたがない変化がまだ届いていなければ、古い値で計算します。

**up のトンネルに、パケットは乗っているのか。** 乗っているとは限りません。`Signalling: connected` が語るのはトンネルのことだけで、トラフィックを入れるのは別の設定です。確かめるのは、経路のネクスト ホップ、ミッドポイントの `Bytes Switched`、CE からの traceroute のラベルです。開通した道路に、車が来ているとは書いてありません。

**帯域が足りないとき、誰が譲るのか。** 新しい LSP のセットアップの数値が、既存の LSP のホールドの数値より小さいとき、既存の LSP が押しのけられます。優先度は 0 が最高です。押しのけられたトンネルは、入る道ができるまで down のままです。

**壊れたとき、誰が最初に動くのか。** 故障のすぐ手前の PLR です。ヘッドエンドは後から知らされます。`Ready` は用意ができているという表示で、実際に通るかは、インターフェイスを落として `Active` と traceroute のラベルを見るまで分かりません。

## 3. 部品のつながり

上から順に、前の部品の結果が次の部品の材料になります。

| 部品 | 動くルータ | 受け取るもの | 渡すもの |
|---|---|---|---|
| [IGP の拡張](g0-m15-igp-cspf.html)(IS-IS の TLV 22、OSPF の Type 10) | 全ルータ | 各リンクの帯域、TE メトリック、色 | TE トポロジ |
| [制約](g4-m15-constraints.html)(明示経路、帯域、アフィニティ) | ヘッドエンド | トンネルの設定 | CSPF が落とすリンク、通るホップ |
| [優先度](g4-m15-constraints.html#s2-5) | ヘッドエンドが指定し、道の上のルータが比べる | セットアップとホールドの数値 | CSPF が読む未予約帯域の段、誰が譲るか |
| [CSPF](g0-m15-igp-cspf.html#s2-5) | ヘッドエンド | TE トポロジと制約 | ホップの並び(ERO) |
| [RSVP](g2-m15-rsvp-tunnel.html) | 道の上の全ルータ | ERO、要求する帯域 | 予約と、ホップごとのラベル |
| [トンネル](g2-m15-rsvp-tunnel.html#s2-1) | 設定があるのはヘッドエンドだけ | RSVP の結果 | 片方向の LSP |
| [誘導の 3 手](g2-m15-rsvp-tunnel.html#s2-6)(autoroute、静的経路、FA) | autoroute と静的経路はヘッドエンド、FA は両端 | up のトンネル | トンネルへ向かう経路 |
| [再最適化](g4-m15-constraints.html#s2-6) | ヘッドエンド | 今の TE トポロジ | より良い道の新しい LSP(make-before-break) |
| [FRR](g6-m15-frr.html) | PLR | 前もって張ったバックアップ トンネル | 新しい LSP ができるまでの迂回 |

この表で道を変えられるのは、ふだんはヘッドエンドだけです。例外は FRR で、故障の時に限り、隣の PLR がパケットの通り道を変えます。

## 4. 取り違えやすい点

- **autoroute と FA。** autoroute はヘッドエンドの中だけの話で、LSP は変わらず、ほかのルータは何も知りません。FA はトンネルを IGP のリンクとして広告し、ほかのルータの SPF も使います。FA は両端に要り、片側だけではほかのルータは使いません。IOS XR は、1 本のトンネルへの併記をコミットで拒否します。
- **NHOP と NNHOP。** NHOP で終わるバックアップはリンクを、NNHOP で終わるバックアップは次のルータごと迂回します。NNHOP の時、PLR は次の次のルータのラベルに替えます。そのラベルは RRO から知ります。`protect node` は要望で、バックアップを作りません。PLR に NHOP のバックアップしかなければ、ノード保護を求めたトンネルも、そこではリンク保護です。
- **setup と hold。** セットアップは張る時に相手を押しのける強さ、ホールドは張った後に居座る強さです。どちらも数値が小さいほど強く、セットアップの数値をホールドより小さくする設定は、IOS XR も IOS XE も拒否します。
- **既定のマスク。** アフィニティを何も設定していないトンネルも `0x0/0xffff` を持ち、下位 16 ビットに色が付いたリンクを避けます。1 本のトンネルのために下位のビットで色を塗ると、既定のトンネルも一緒に動きます。ほかのトンネルをそのリンクに残すなら、既定のマスクの外のビットを使い、避けたいトンネルのマスクにだけそのビットを入れます。
- **TE メトリックと IGP メトリック。** CSPF が既定で足すのは TE メトリックで、`admin-weight` を設定するまでは IGP メトリックと同じ値です。`admin-weight` が動かすのは TE の道だけで、IGP の経路はそのままです。`path weight` は道を選ぶのに使ったほうの合計、`Accumulative metrics` は両方の合計です。

## 5. 部品ごとの設定の場所

設定例は各ページにあり、この表は、どのルータのどこに書くかだけを示します。

| 部品 | ルータ | IOS XR | IOS XE |
|---|---|---|---|
| 予約できる帯域 | コアの全ルータ | `rsvp` → `interface …` → `bandwidth <kbps>` | インターフェイスの `ip rsvp bandwidth <kbps>` |
| TE のリンク | コアの全ルータ | `mpls traffic-eng` → `interface …` | グローバルとインターフェイスの `mpls traffic-eng tunnels` |
| IS-IS に運ばせる | コアの全ルータ | アドレス ファミリの `mpls traffic-eng level-2-only` と `mpls traffic-eng router-id …` | `router isis` の `mpls traffic-eng level-2` と `mpls traffic-eng router-id …` |
| リンクの色 | その向きの出口のルータ | `mpls traffic-eng` → `interface …` → `attribute-flags <値>` | インターフェイスの `mpls traffic-eng attribute-flags <値>` |
| TE メトリック | その向きの出口のルータ | `mpls traffic-eng` → `interface …` → `admin-weight <値>` | インターフェイスの `mpls traffic-eng administrative-weight <値>` |
| トンネル | ヘッドエンド | `interface tunnel-te<n>` | `interface Tunnel<n>` と `tunnel mode mpls traffic-eng` |
| 道 | ヘッドエンド | `path-option <番号> dynamic` か `path-option <番号> explicit name <名前>` | `tunnel mpls traffic-eng path-option …` |
| 帯域の要求 | ヘッドエンド | `signalled-bandwidth <kbps>` | `tunnel mpls traffic-eng bandwidth <kbps>` |
| アフィニティ | ヘッドエンド | `affinity <値> mask <マスク>` | `tunnel mpls traffic-eng affinity <値> mask <マスク>` |
| メトリックの選択 | ヘッドエンド | `path-selection metric igp` | `tunnel mpls traffic-eng path-selection metric igp` |
| 優先度 | ヘッドエンド | `priority <setup> <hold>` | `tunnel mpls traffic-eng priority <setup> <hold>` |
| autoroute | ヘッドエンド | `autoroute announce` | `tunnel mpls traffic-eng autoroute announce` |
| 静的経路 | ヘッドエンド | `router static` の下に `<プレフィックス> tunnel-te<n>` | `ip route <プレフィックス> <マスク> Tunnel<n>` |
| FA | 両端 | `forwarding-adjacency` | `tunnel mpls traffic-eng forwarding-adjacency` |
| 周期の再最適化 | ヘッドエンド | `mpls traffic-eng` の下の `reoptimize <秒>` | `mpls traffic-eng reoptimize timers frequency <秒>` |
| FRR の要望 | ヘッドエンド | `fast-reroute`(ノード保護は `fast-reroute protect node`) | `tunnel mpls traffic-eng fast-reroute`(ノード保護は `node-protect`) |
| バックアップ トンネル | PLR | `interface tunnel-te<n>` と明示経路 | `interface Tunnel<n>` と明示経路 |
| バックアップの結び付け | PLR | `mpls traffic-eng` → `interface <IF>` → `backup-path tunnel-te <n>` | `interface <IF>` → `mpls traffic-eng backup-path Tunnel<n>` |

IOS XR では、リンクの話は `rsvp` と `mpls traffic-eng` の下に、トンネルの話は `interface tunnel-te<n>` の下に入ります。同じインターフェイスの名前を 2 つの塊に書くのは、そのためです。

:::note
出力と測定の出どころは、各ページの出典にあります。このページの IOS XE の行のうち、各ページの出典で「この盤面では実行していない」としたコマンドは、文書と CLI の `?` によるものです。
:::
