# M17 — まとめ: 部品と流れ

この単元は、経路を出してよいのは誰かを、どう確かめるかを扱ってきました。このページでは、部品を 1 枚の図に戻します。

## 1. 1 枚の図で振り返る

丸数字は、起きる順です。装置の名前に付いた番号は、その装置の中で起きることです。

:::topo
nodes:
  CGN1: {at: [0, 0], label: "CGN1"}
  XLAT1: {at: [0, 1.8], label: "XLAT1"}
  PE1: {at: [2.4, 0.9], label: "PE1 (② ③)"}
  SRV: {at: [2.4, 2.7], kind: host, label: "SRV (①)"}
  X1: {at: [5.2, 0], label: "X1 (AS 65010)"}
  X2: {at: [5.2, 1.8], label: "X2 (AS 65020)"}
links:
  - {a: CGN1, b: PE1, label: "④ iBGP: 状態"}
  - {a: XLAT1, b: PE1, label: "④ iBGP: 状態"}
  - {a: PE1, b: X1, label: "203.0.113.0/24\n③ 選ばれる"}
  - {a: PE1, b: X2, label: "② 203.0.113.128/25\nInvalid"}
  - {a: X1, b: X2}
  - {a: PE1, b: SRV, label: "① VRP"}
frames:
  - {label: "AS 65000", nodes: [CGN1, XLAT1, PE1]}
:::

- ① RPKI キャッシュの SRV が、4 つの VRP を RTR で PE1 に渡します。
- ② PE1 が、X2 の 203.0.113.128/25 を VRP と照らし合わせます。覆う VRP はあり、一致する VRP はないので、状態は Invalid です。
- ③ `use validity` があると、/25 には最良経路がありません。203.0.113.129 宛てのパケットは、203.0.113.0/24 に従って X1 へ行きます。
- ④ PE1 が、結果を iBGP で CGN1 と XLAT1 に伝えます。どちらも、キャッシュとのセッションを持ちません。

## 2. 2 つの問い

**経路が Invalid だとして、ルータは何をするのか。** IOS XR では、それだけでは何もしません。PE1 は状態を計算し、表示し、使いません。
`bgp bestpath origin-as use validity` が経路を選択から外し、ルート ポリシーなら、届いた時点で捨てられます。IOS XE は、言われなくても外します。
知ることと、それで動くことには、設定が 1 行ずつ要ります。

**確かめて、何が分かったのか。** オリジン AS と長さが、保有者の宣言と合っていることです。間にいる AS のことは、何も言いません。正しい AS で終わる
偽のパスは、Valid です。BGPsec は AS ごとに 1 つの署名でパスを覆い、パスの形を見る ASPA は標準化の途中です。そして、誰も宣言していない経路は
Invalid ではなく NotFound で、使われます。

## 3. 部品のつながり

各行は、その部品が受け取るものと、渡すものです。リンクは、その部品を説明した節へ行きます。

| 部品 | 場所 | 受け取るもの | 渡すもの |
|---|---|---|---|
| [ROA、バリデータ、VRP](i0-m17-rpki.html#s2-1) | アドレスの保有者からキャッシュまで | 保有者が署名したもの | プレフィックス、最大長、オリジン AS の一覧 |
| [RTR](i0-m17-rpki.html#s2-1) | キャッシュからルータへ | VRP | PE1 自身の写し |
| [オリジン検証(ROV)](i0-m17-rpki.html#s2-2) | PE1 | eBGP で受信した経路と VRP | Valid、Invalid、NotFound のどれか |
| [最良経路](i0-m17-rpki.html#s3-1) | PE1 | 状態 | Invalid の経路は、最良経路なし |
| [ルート ポリシー](i0-m17-rpki.html#s3-2) | PE1(ネイバーごと) | 条件としての状態 | Invalid の経路を受信時に捨てる |
| [iBGP での伝達](i0-m17-rpki.html#s3-3) | PE1 から CGN1、XLAT1 へ | 状態 | 拡張コミュニティと、キャッシュのないルータの先頭の文字 |
| [BGPsec](i0-m17-rpki.html#s4-2) | パスの途中の各 AS | そこまでのパスと次の AS | AS ごとに 1 つの署名 |

## 4. 取り違えやすい点

- **2 つの `valid`。** BGP の経路の `Origin IGP` の行にある語は、パスが使えるという意味です。オリジン AS の確認は `Origin-AS validity` の行か、先頭の文字
  V・I・N で見ます。
- **NotFound と Invalid。** NotFound の経路を覆う VRP はなく、その経路は使われます。Invalid の経路は、一致しない VRP に覆われています。保有者自身の経路が
  Invalid になることもあります。192.0.2.192/26 は、正しい AS から来ていて、最大長より長いからです。
- **`ESTAB` と、確認。** 上がっているキャッシュが示すのは、VRP が届くことです。IOS XR で状態を計算させるには、アドレス ファミリごとに
  `bgp origin-as validation enable` が要り、最良経路にはもう 1 行が要ります。
- **キャッシュがいなくなったとき。** セッションは即座に落ち、VRP はしばらく残ります。パージ時間が 60 秒の PE1 では、経路は 40 秒ではまだ Invalid、75 秒では
  NotFound で、NotFound の経路は使われます。
- **iBGP で届いた状態。** 送り手の言葉で、そのまま受け取られます。PE1 は、CGN1 の 198.51.100.0/28 の状態を自分では計算せず、CGN1 の送ったものを表示します。
  文字は確認の証拠でもありません。CGN1 は、キャッシュなしで、その経路に `V` を付けます。

## 5. 部品ごとの設定の場所

設定例は[本文のページ](i0-m17-rpki.html)にあります。この表は、どの装置の、どこに書くかだけを示します。

| 部品 | IOS XR(PE1) | IOS XE |
|---|---|---|
| キャッシュ | `router bgp` → `rpki server <アドレス>` → `transport tcp port <ポート>`、`refresh-time <秒>` | `router bgp` → `bgp rpki server tcp <アドレス> port <ポート> refresh <秒>` |
| 状態 | `address-family …` → `bgp origin-as validation enable`(アドレス ファミリごと) | キャッシュを設定すると始まる |
| 最良経路 | `address-family …` → `bgp bestpath origin-as use validity` | 足す行はない。`bgp bestpath prefix-validate allow-invalid` で、Invalid の経路も選べるようになる |
| 受信時に捨てる | `if validation-state is invalid then drop` を含む `route-policy` を、`neighbor` → `address-family` に付ける | ルート マップの `match rpki`(文書による。この盤面では使っていない) |
| iBGP での伝達 | `router bgp` の下の `bgp origin-as validation signal ibgp`(ここでは直下。文書にはアドレス ファミリの下の形もある) | アドレス ファミリの `neighbor … send-community extended`、次に `neighbor … announce rpki state`。順番が大事 |

IOS XR のオリジン検証は、プロセスの下のキャッシュの塊 1 つと、アドレス ファミリごとの 2 行です。BGPsec の行はありません。`router bgp` の下では、
IOS XRd も IOS XE(IOL)も `bgpsec` と `bgp bgpsec` を拒否し、探した範囲の Cisco の文書に、これを述べたものは見つかりませんでした。

:::note
出力と測定の出どころは、本文のページの出典にあります。ルート マップの `match rpki` は文書によるものです。何を試し、何を読んだだけかは、
[付録](i2-m17-appendix.html)に並べました。
:::
