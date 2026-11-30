# M16 — まとめ: 部品と流れ

この単元は、1 つの盤面で 2 つの話をしてきました。足りないアドレスをどうやりくりするかと、経路を出してよいのは誰かを、どう
確かめるかです。同じ装置を使い、それ以外はあまり口をききません。このページでは、両方の部品を 1 枚の図に戻します。

## 1. 1 枚の図で振り返る

丸数字はページの順です。①〜⑤ が 1 つ目の話、⑥〜⑨ が 2 つ目の話で、⑥〜⑨ は起きる順に並べました。装置の名前に付いた番号は、
その装置の中で起きることです。

:::topo
nodes:
  H1: {at: [0, 0], kind: host, label: "H1"}
  CPE1: {at: [1.6, 0], label: "CPE1 (①)"}
  CPE2: {at: [1.6, 1], label: "CPE2"}
  SW1: {at: [3.1, 0.5], label: "SW1"}
  CGN1: {at: [4.7, 0.5], label: "CGN1 (②)"}
  V6H: {at: [1.6, 2.5], kind: host, label: "V6H"}
  CE6: {at: [1.6, 3.5], kind: host, label: "CE6"}
  SW2: {at: [3.1, 3], label: "SW2"}
  XLAT1: {at: [4.7, 3], label: "XLAT1 (④ ⑤)"}
  PE1: {at: [7.2, 1.75], label: "PE1 (⑦ ⑧)"}
  X1: {at: [9.8, 0.5], label: "X1 (AS 65010)"}
  X2: {at: [9.8, 3], label: "X2 (AS 65020)"}
  SRV: {at: [7.2, 3.9], kind: host, label: "SRV (③ ⑥)"}
links:
  - {a: H1, b: CPE1}
  - {a: CPE1, b: SW1}
  - {a: CPE2, b: SW1}
  - {a: SW1, b: CGN1}
  - {a: CGN1, b: PE1, label: "② IPv4\n⑨ iBGP: 状態"}
  - {a: V6H, b: SW2}
  - {a: CE6, b: SW2}
  - {a: SW2, b: XLAT1, label: "④ ⑤ IPv6"}
  - {a: XLAT1, b: PE1, label: "④ ⑤ IPv4\n⑨ iBGP: 状態"}
  - {a: PE1, b: X1, label: "203.0.113.0/24\n⑧ 選ばれる"}
  - {a: PE1, b: X2, label: "⑦ 203.0.113.128/25\nInvalid"}
  - {a: X1, b: X2}
  - {a: PE1, b: SRV, label: "③ DNS64\n⑥ VRP"}
frames:
  - {label: "ACCESS A (IPv4)", nodes: [CPE1, CPE2, SW1]}
  - {label: "ACCESS B (IPv6 だけ)", nodes: [V6H, CE6, SW2]}
:::

足りないアドレス:

- ① CPE1 が、家を自分のアドレス 100.64.0.11(共有アドレス空間)の後ろに隠します。1 段目の NAT44 です。
- ② CGN1 が、加入者をパブリック アドレスの後ろに隠します。2 段目です。H1 と CPE2 は、X1 には 198.51.100.1 に見えます。
- ③ DNS64 の SRV にあるのは、`www.lab.example` の A レコードだけです。プレフィックスの後ろに IPv4 アドレスを置いた
  2001:db8:64::cb00:7101 を返します。
- ④ NAT64 の XLAT1 が、プレフィックスを見分け、宛先から 203.0.113.1 を読み取り、V6H にはアドレス 198.51.100.17 を、変換テーブルの
  エントリと一緒に割り当てます。
- ⑤ 今度は MAP-T のボーダー リレーの XLAT1 が、198.51.100.33 のポート 2000 宛ての IPv4 パケットを受け取ります。アドレスとポートから
  2001:db8:100:1f:0:c633:6421:f を計算し、エントリは残しません。

経路を出してよいのは誰か:

- ⑥ RPKI キャッシュの SRV が、4 つの VRP を RTR で PE1 に渡します。
- ⑦ PE1 が、X2 の 203.0.113.128/25 を VRP と照らし合わせます。覆う VRP はあり、一致する VRP はないので、状態は Invalid です。
- ⑧ `use validity` があると、/25 には最良経路がありません。203.0.113.129 宛てのパケットは、203.0.113.0/24 に従って X1 へ行きます。
- ⑨ PE1 が、結果を iBGP で CGN1 と XLAT1 に伝えます。どちらも、キャッシュとのセッションを持ちません。

## 2. 4 つの問い

**誰が何を覚えているのか。** NAT444 では、CGN1 が、使われている内側のアドレスとポートごとに 1 つのエントリを、CPE1 が自分の家の分の
エントリを持ちます。NAT64 では XLAT1 が、DS-Lite では AFTR がエントリを持ちます。MAP では、中央は何も持ちません。アドレスとポートがどの加入者かを語り、
NAT44 は、加入者ごとのカスタマー エッジの中にあります。状態は消えていません。もっと狭い部屋に引っ越しただけです。

**相手の側には何が見え、後からたどれるのか。** [CGN のページ](h0-m16-cgn.html#s4-1)の 2 本の telnet は、X1 にはどちらも 198.51.100.1 と見え、
違いはポートだけです。苦情から加入者へ戻るには、ポートと時刻と、記録が要ります。エントリは期限切れになるので、先月のことを CGN1 の
テーブルに聞いても答えはありません。MAP では、ルールとプレフィックスの記録が、どのポートが誰のものかを語り、フローのログは要りません。

**経路が Invalid だとして、ルータは何をするのか。** IOS XR では、それだけでは何もしません。PE1 は状態を計算し、表示し、使いません。
`bgp bestpath origin-as use validity` が経路を選択から外し、ルート ポリシーなら、届いた時点で捨てられます。IOS XE は、言われなくても外します。
知ることと、それで動くことには、設定が 1 行ずつ要ります。

**確かめて、何が分かったのか。** オリジン AS と長さが、保有者の宣言と合っていることです。間にいる AS のことは、何も言いません。正しい AS で終わる
偽のパスは、Valid です。BGPsec は AS ごとに 1 つの署名でパスを覆い、パスの形を見る ASPA は標準化の途中です。そして、誰も宣言していない経路は
Invalid ではなく NotFound で、使われます。

## 3. 部品のつながり

各行は、その部品が受け取るものと、渡すものです。リンクは、その部品を説明した節へ行きます。先にアドレスの話です。

| 部品 | 場所 | 受け取るもの | 渡すもの |
|---|---|---|---|
| [1 段目の NAT44](h0-m16-cgn.html#s2-1) | CPE1 | 家の中のアドレスとポート | 共有アドレス空間のアドレス 1 つ |
| [2 段目の NAT44、CGN](h0-m16-cgn.html#s2-2) | CGN1 | 共有アドレス空間のアドレス | パブリック アドレスとポート。宛先を持たないエントリ |
| [PAP と BPA](h0-m16-cgn.html#s2-3) | CGN1 | プール | 加入者がどのアドレスを使うか、どのポート ブロックが渡るか |
| [プールの広告](h0-m16-cgn.html#s3-3) | CGN1、XLAT1 | どのインターフェイスにもないプール | PE1 のテーブルの、プールへの経路。返事が戻ってくる |
| [DNS64](h2-m16-nat64.html#s2-4) | SRV | A レコード(AAAA がない時) | プレフィックスの付いた AAAA レコード |
| [NAT64](h2-m16-nat64.html#s2-1) | XLAT1 | プレフィックス宛ての IPv6 パケット | プールからの IPv4 パケットと、BIB とセッション テーブルのエントリ |
| [MAP のルール](h4-m16-map-t.html#s2-2) | XLAT1 とすべてのカスタマー エッジ | IPv4 プレフィックス、IPv6 プレフィックス、共有比 | EA ビット、PSID、ポート セット |
| [MAP-T、ボーダー リレー](h4-m16-map-t.html#s2-1) | XLAT1 | IPv4 パケットの宛先アドレスとポート | カスタマー エッジの IPv6 アドレス |
| [MAP-E](h4-m16-map-t.html#s2-3) | ボーダー リレーとカスタマー エッジ | 同じルール | IPv6 パケットの中の IPv4 パケット |
| [DS-Lite](h4-m16-map-t.html#s2-4) | B4 と AFTR | IPv6 のトンネルの中の IPv4 | AFTR の NAT44 が 1 段。テーブルにはトンネルの IPv6 アドレスも入る |

次に、経路の話です。

| 部品 | 場所 | 受け取るもの | 渡すもの |
|---|---|---|---|
| [ROA、バリデータ、VRP](h6-m16-rpki.html#s2-1) | アドレスの保有者からキャッシュまで | 保有者が署名したもの | プレフィックス、最大長、オリジン AS の一覧 |
| [RTR](h6-m16-rpki.html#s2-1) | キャッシュからルータへ | VRP | PE1 自身の写し |
| [オリジン検証(ROV)](h6-m16-rpki.html#s2-2) | PE1 | eBGP で受信した経路と VRP | Valid、Invalid、NotFound のどれか |
| [最良経路](h6-m16-rpki.html#s3-1) | PE1 | 状態 | Invalid の経路は、最良経路なし |
| [ルート ポリシー](h6-m16-rpki.html#s3-2) | PE1(ネイバーごと) | 条件としての状態 | Invalid の経路を受信時に捨てる |
| [iBGP での伝達](h6-m16-rpki.html#s3-3) | PE1 から CGN1、XLAT1 へ | 状態 | 拡張コミュニティと、キャッシュのないルータの先頭の文字 |
| [BGPsec](h6-m16-rpki.html#s4-2) | パスの途中の各 AS | そこまでのパスと次の AS | AS ごとに 1 つの署名 |

## 4. 取り違えやすい点

- **NAT44、NAT444、CGN。** NAT44 は IPv4 アドレスどうしの変換 1 つ、NAT444 はそれが 2 つ並んだもので、間に共有アドレス空間があります。
  CGN は、そのうちプロバイダーの担当する段です。共有アドレス空間の経路を、ほかのプロバイダーへ渡してはならず、広告するのはプールだけです。
- **EIM と EIF。** EIM は出ていく向きの話で、1 つの内側アドレスとポートは、宛先によらず同じ外側のアドレスとポートになります。EIF は入ってくる向きの
  話で、すでにあるマッピングは、どの外側アドレスからでも使えます。
- **DNS64 と NAT64。** 共有するのはプレフィックスだけです。アドレスをすでに持っているホストに DNS64 は要らず、DNS64 は NAT64 にエントリを
  作りません。2 つのプレフィックスが違うと、XLAT1 にとっては、ふつうの IPv6 の宛先になります。
- **既知のプレフィックスとネットワーク固有プレフィックス。** 64:ff9b::/96 は、グローバルでない IPv4 アドレスを表してはなりません。この盤面のサーバは
  文書用のアドレスなので、盤面では 2001:db8:64::/96 を使います。
- **`show nat64 translations` の "Translated IPv4"。** 見出しが名乗るのは変換されたほうのアドレスで、その下の値ではありません。値は IPv6 アドレスです。
- **共有比、PSID、EA ビット。** 共有比 16 のとき、PSID は 4 ビットで、表示は `Share-ratio-bits` と呼びます。EA ビットは IPv4 サフィックスの 4 ビットと
  PSID の 4 ビットの合わせて 8 ビットで、表示のどこにもありません。
- **MAP-T、MAP-E、DS-Lite。** MAP-T は変換し、MAP-E はカプセル化し、どちらもカスタマー エッジの中で NAT をします。DS-Lite もカプセル化
  しますが、NAT は AFTR にあり、テーブルを持ちます。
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

設定例は各ページにあります。この表は、どの装置の、どこに書くかだけを示します。

| 部品 | 装置 | 書く場所 |
|---|---|---|
| 1 段目の NAT44 | CPE1 | `ip nat inside source list … interface … overload`、インターフェイスの `ip nat inside` と `ip nat outside` |
| CGN のモード | CGN1 | グローバルの `ip nat settings mode cgn` と `ip nat settings pap`。ほかより先に |
| プールとルール | CGN1 | グローバルの `ip nat pool …`、`ip access-list standard …`、`ip nat inside source list … pool … overload` |
| 内側と外側 | CGN1 | 加入者側に `ip nat inside`、コア側に `ip nat outside` |
| NAT64 のプレフィックス | XLAT1 | グローバルの `nat64 prefix stateful <プレフィックス>/96`。DNS64 と同じもの |
| NAT64 のプールとルール | XLAT1 | グローバルの `nat64 v4 pool …` と `nat64 v6v4 list … pool … overload`、それに `ipv6 access-list` |
| インターフェイスの NAT64 と MAP-T | XLAT1 | 両側に `nat64 enable` |
| DNS64 | SRV | BIND の `options` の `dns64 <プレフィックス> { … };` |
| MAP-T ドメイン | XLAT1 | `nat64 map-t domain <n>` → `default-mapping-rule`、`basic-mapping-rule` → `ipv6-prefix`、`ipv4-prefix`、`port-parameters share-ratio` |
| プールの広告 | CGN1、XLAT1 | `ip route <プール> <マスク> Null0` と、`router bgp` → `address-family ipv4` の `network … mask …`。MAP-T では、ルールより短い、覆うプレフィックス |
| 変換したパケットを送り出す | XLAT1 | `ipv6 route <ドメインのプレフィックス> <加入者側>` |

| 部品 | IOS XR(PE1) | IOS XE |
|---|---|---|
| キャッシュ | `router bgp` → `rpki server <アドレス>` → `transport tcp port <ポート>`、`refresh-time <秒>` | `router bgp` → `bgp rpki server tcp <アドレス> port <ポート> refresh <秒>` |
| 状態 | `address-family …` → `bgp origin-as validation enable`(アドレス ファミリごと) | キャッシュを設定すると始まる |
| 最良経路 | `address-family …` → `bgp bestpath origin-as use validity` | 足す行はない。`bgp bestpath prefix-validate allow-invalid` で、Invalid の経路も選べるようになる |
| 受信時に捨てる | `if validation-state is invalid then drop` を含む `route-policy` を、`neighbor` → `address-family` に付ける | ルート マップの `match rpki`(文書による。この盤面では使っていない) |
| iBGP での伝達 | `router bgp` の下の `bgp origin-as validation signal ibgp`(ここでは直下。文書にはアドレス ファミリの下の形もある) | アドレス ファミリの `neighbor … send-community extended`、次に `neighbor … announce rpki state`。順番が大事 |

この盤面の IOS XE の NAT は、グローバルの行と、インターフェイスの 1 行ずつです。IOS XR のオリジン検証は、プロセスの下のキャッシュの塊 1 つと、
アドレス ファミリごとの 2 行です。BGPsec の行はありません。`router bgp` の下では、IOS XRd も IOS XE(IOL)も `bgpsec` と `bgp bgpsec` を拒否し、
探した範囲の Cisco の文書に、これを述べたものは見つかりませんでした。

:::note
出力と測定の出どころは、各ページの出典にあります。ルート マップの `match rpki` は文書によるものです。何を試し、何を読んだだけかは、
[付録](h8-m16-appendix.html)に並べました。
:::
