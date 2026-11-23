# M6 追補 — まとめ: 部品と流れ

3 つのページで足した部品を、1 枚の図に戻して見直します。

## 1. 1 枚の図で振り返る

図の丸数字は、203.0.113.0/24 の予備の経路が PE1 まで届く順(①〜③)、PE2 が落ちたときに起きる順(④〜⑥)、外との
3 本のセッションとその守り(⑦〜⑨)です。iBGP のセッションはループバックの間で張られているので、①②の経路は P1 を
通りますが、P1 は BGP を話さず、パケットとして運ぶだけです。

:::topo
nodes:
  CE1: [0, 1]
  PE1: {at: [1.5, 1], label: "PE1 (入口)"}
  P1: {at: [3.15, 1], label: "P1 (BGP なし)"}
  RR1: {at: [3.15, 2.4], label: "RR1 (RR)"}
  PE2: {at: [4.65, 0], label: "PE2 (主の出口)"}
  PE3: {at: [4.65, 2], label: "PE3 (予備の出口)"}
  X1: [6.25, 0]
  X2: [6.25, 2]
  T: {at: [7.45, 1], kind: host, label: "T"}
links:
  - [CE1, PE1, "⑦ 経路数の\n上限"]
  - [PE1, P1, "③ 2 本を受け取る\n⑤ 予備へ切り替え"]
  - [P1, PE2, "④ 切れる"]
  - [P1, PE3, "① 予備の経路を送る\n⑤ 切り替え後の道"]
  - [P1, RR1, "② 2 本を反射"]
  - [PE2, X1, "⑧ GTSM\nダンプニング\n集約"]
  - [PE3, X2, "⑥ 切り替え後の道\n⑨ TCP-AO、集約"]
  - [X1, T, ""]
  - [X2, T, "⑥"]
  - [X1, X2, ""]
:::


予備の道が届くまで:

- ① PE3 は、X2 から学習した経路を、予備として RR1 へ送ります(追加パスの send)。
- ② RR1 は、PE2 からの最良と PE3 からの予備の 2 本を、PE1 へ反射します(send と receive)。
- ③ PE1 は 2 本を受け取り、予備を最良の隣に RIB と CEF へ入れておきます(receive と PIC)。

PE2 が落ちた瞬間:

- ④ PE2 と P1 の間のリンクが落ち、IS-IS が PE2 のループバックを消します。
- ⑤ PE1 の CEF が、BGP を待たずに予備へ切り替えます。
- ⑥ パケットは PE3 に届き、PE3 も X2 経由の予備へ切り替えます。PE3 に予備が無ければ、パケットはそこで捨てられます。

外との 3 本のセッション:

- ⑦ CE1–PE1: 経路数の上限(maximum-prefix)。
- ⑧ PE2–X1: GTSM、ダンプニング、集約。
- ⑨ PE3–X2: TCP-AO、集約。

## 2. 3 つの問い

**2 本目の道は、誰が誰に知らせるのか。** PE3 が RR1 に、RR1 が PE1 に知らせます。経路は、送る側が send を、受ける側が
receive を告げた向きにだけ流れ、何を送るかは送る側のルート ポリシーが決めます。

**PE2 が消えたとき、誰が最初に切り替わるのか。** CEF です。BGP は next-hop の追跡の遅延(IPv4 ユニキャストの critical は
既定で 3 秒)を待つので、予備が CEF に無ければ、その間パケットは捨てられます。PE1 にだけ予備を入れても、⑥の PE3 で同じ待ちが
起きるので、途切れは 3 秒ほどのままです。PE3 にも入れると、0.2 秒ほどになります。

**外とのセッションの守りは、それぞれ何を止めるのか。** 5 つの守りは、見ているものも、止めるものも違います。

| 守り | 何を見るか | 何を止めるか |
|---|---|---|
| GTSM | 届いたパケットの TTL | 遠くから送られたパケット(TTL が下限より小さく届く) |
| TCP-AO、MD5 認証 | セグメントごとの MAC やダイジェスト(鍵から計算する) | 鍵を知らない者が作ったセグメント(偽のリセットなど) |
| maximum-prefix | 1 つの相手から受け付けた経路の数 | 決めた数を超える経路。既定ではセッションごと切る |
| ダンプニング | 経路ごとのフラップ(ペナルティ) | フラップを繰り返す経路。しばらく使わず、広告もしない |
| 集約(summary-only) | 集約の範囲に入る経路 | より詳細な経路の広告 |

前の 2 つはセッションを、後ろの 3 つは経路を守ります。GTSM と TCP-AO は両端に設定します。GTSM を片側だけに
入れたときや、TCP-AO の鍵の ID が両端で合わないときは、セッションが確立しません。後ろの 3 つは、設定したルータの中だけで効きます。

## 3. 用語と部品

この追補の用語を並べます。

| 用語 | 何か |
|---|---|
| 追加パス(ADD-PATH) | 1 つのプレフィックスについて、最良の経路のほかに 2 本目以上も相手へ送る BGP の拡張(RFC 7911)。能力は OPEN メッセージで、アドレス ファミリごとに、送信(send)と受信(receive)の向きを分けて交換する |
| パス ID | 追加パスで送る経路ごとに付ける識別子。同じプレフィックスの別々の経路を、受け手が区別できる(`Received Path ID`、`Local Path ID`) |
| 予備の経路(バックアップ パス) | 最良の経路と同じネクスト ホップを持つ経路をすべて除き、残りから選び直した最良。IOS XR はルート ポリシーの `set path-selection backup 1` で計算する |
| best-external | 自分の最良が iBGP の経路のとき、eBGP で学習した経路の中の最良を iBGP の相手へ広告する機能。Cisco の文書が載せているのは VPN、VRF、ラベル付きユニキャストのアドレス ファミリで、ラベルの無い経路ではループのおそれがあるとしている。この追補では使わない(付録) |
| PIC | 予備の経路を最良の隣にフォワーディング テーブルへ入れておき、最良のネクスト ホップが使えなくなった時点で、プレフィックスの数によらず切り替える仕組み。出口の PE やリンクが落ちたときの PIC Edge と、コアの中の道が変わったときの PIC Core があり、この追補で設定するのは PIC Edge(違いは付録) |
| next-hop の追跡 | BGP がネクスト ホップへの IGP の経路を見張り、変わったら経路選択をやり直す仕組み。やり直す前に遅延(trigger delay)を置く。IOS XR の IPv4 ユニキャストの既定は critical 3 秒、non-critical 10 秒 |
| GTSM(TTL セキュリティ) | 両端が TTL 255 で送り、受け手は TTL が下限より小さいパケットを捨てる仕組み(RFC 5082)。ルータを 1 つ通るたびに TTL が 1 減ることを使う |
| MD5 認証 | TCP のセグメントに、共有のパスワードから計算した MD5 のダイジェストを付ける方式(RFC 2385)。IOS XR はネイバーの `password`、IOS XE は `neighbor … password` |
| TCP-AO | MD5 認証に代わる TCP の認証オプション(RFC 5925)。キー チェーンの鍵とアルゴリズム(AES-128-CMAC-96 など)で MAC を計算する。鍵を切り替えられる |
| キー チェーン | 鍵の一覧。鍵ごとに ID、キー文字列、アルゴリズム、有効期間を持つ |
| KeyID、SendID、ReceiveID | KeyID は、TCP-AO のセグメントが運ぶ鍵の番号。送り手は自分の SendID を入れ、受け手はそれを自分の ReceiveID として探す。自分の SendID は相手の ReceiveID にそろえる |
| maximum-prefix(経路数の上限) | 1 つの相手から受け付ける経路の数の上限と、警告を出すしきい値(既定 75%)。上限を超えると、既定では Cease の通知を送ってセッションを切る |
| ルート フラップ ダンプニング | フラップを繰り返す経路にペナルティを積み、しきい値を超えたら抑制(suppress)して、使わず広告もしない仕組み(RFC 2439) |
| ペナルティ、半減期 | フラップ 1 回ごとに 1000 加わる値と、それが半分に減るまでの時間(既定 15 分) |
| suppress、reuse、最大抑制時間 | 抑制を始めるペナルティ(既定 2000)、抑制を解くペナルティ(既定 750)、抑制を続ける最長の時間(既定は半減期の 4 倍、60 分) |
| 集約(`aggregate-address`) | 範囲の中の経路が BGP の表にあるとき、範囲全体の経路を 1 本作って広告する |
| summary-only、suppress-route | summary-only は、より詳細な経路の広告をすべて止める。suppress-route は、集約のルート ポリシーの中で選んだ経路だけを止める(IOS の suppress-map にあたる) |
| atomic-aggregate | 集約で、より詳細な経路の情報(AS パスなど)が失われたことを示す属性。`as-set` を付けない集約に付く |

## 4. 取り違えやすい点

- **能力は、セッションを張るときにしか交換されない。** 追加パスの send と receive は OPEN メッセージで告げるので、設定を
  足しただけでは、張られているセッションには効きません。張り直すには `clear bgp <ネイバー>` を使います。
  `clear bgp ipv4 unicast <ネイバー>` は後ろに `soft` か `long-lived-stale` を求め、それだけでは `% Incomplete command.` です。
- **send と receive は、ルータごとの向き。** 経路が流れるのは、送る側が send を、受ける側が receive を告げた向きだけです。
  この盤面では、PE3 が send、RR1 が両方、PE1 が receive です。send は能力を告げるだけで、どの経路を送るかは
  `additional-paths selection` のルート ポリシーが決めます。
- **advertise と install。** `set path-selection backup 1` の後ろの `advertise` は予備を相手へ広告し、`install` は予備を自分の
  RIB と CEF に入れます。RR1 は道の外にいるので広告だけ、PE1 は入れるだけ、PE3 は両方です。
- **追加パスと PIC は別の層。** 追加パスはコントロール プレーンの機能で、BGP で相手へ何本送るかを変えます。PIC は
  フォワーディング プレーンの機能で、CEF に何を入れておくかを変えます。PIC は予備になる経路が表にあることを前提にしていて、
  この盤面でそれを PE1 へ届けるのが追加パスです。
- **GTSM の書き方は OS で違う。** IOS XR の `ttl-security` は hop の数を取らず、TTL 255 だけを受け付けます。IOS XE の
  `neighbor … ttl-security hops <n>` は 255−n 以上を受け付けます(`hops 1` なら 254 以上)。送るのはどちらも TTL 255 です。
  IOS XE の文書は送りには効かないと書いていますが、IOS XE 17.15 は 255 で送ります。
- **IOS XR のネイバーの `keychain` は、MD5 認証ではない。** IOS XR で RFC 2385 の MD5 認証にあたるのはネイバーの
  `password` で、IOS XE の `neighbor … password` とつながります。ネイバーの `keychain` は別の方式で、IOS XE の `password` とは
  つながりません。TCP-AO はネイバーの `ao` です。1 つのネイバーに使えるのは、この 3 つのどれか 1 つです。
- **maximum-prefix は、既定では切ったまま。** 上限を超えて切ったセッションは、`restart` を付けていなければ、
  `clear bgp <ネイバー>` まで落ちたままです。`warning-only` は記録だけ、`discard-extra-paths` はセッションを保って超えた分を
  捨てます。上限は守られますが、切ったセッションの経路は全部消えます。
- **ダンプニングは、ピアのリセットを数えない。** ペナルティが加わるのは経路のフラップで、相手とのセッションのリセットで
  経路が消えても加わりません。抑制した経路は、ペナルティが reuse を下回るか、最大抑制時間がたつか、
  `clear bgp ipv4 unicast dampening` で戻ります。
- **summary-only は、より詳細な経路も止める。** `aggregate-address` だけなら、集約した経路と、より詳細な経路の両方を
  広告します。`summary-only` を付けると、より詳細な経路はどの相手にも広告されなくなります(`show bgp` の行頭の `s`)。
  一部だけを止めるなら、集約のルート ポリシーの `suppress-route` です。

## 5. 部品ごとの設定の場所

設定例は各ページにあり、この表は、どのルータのどこに書くかだけを示します。IOS XR の行は `router bgp 65000` の下、
IOS XE の行は `router bgp 65100` の下です(キー チェーンと IOS XR の `tcp ao` はグローバル)。

| 部品 | ルータ | 書く場所 |
|---|---|---|
| 追加パスの送信 | PE3 | `route-policy`(`set path-selection backup 1 …`)と、`address-family ipv4 unicast` の `additional-paths send`、`additional-paths selection route-policy <名前>` |
| 追加パスの受信と送信 | RR1 | `route-policy`(同上)と、`address-family ipv4 unicast` の `additional-paths receive`、`additional-paths send`、`additional-paths selection route-policy <名前>` |
| 追加パスの受信 | PE1 | `address-family ipv4 unicast` の `additional-paths receive` |
| 予備のインストール(PIC) | PE1、PE3 | `install` を含む `route-policy` を、`address-family ipv4 unicast` の `additional-paths selection route-policy <名前>` で付ける |
| GTSM | PE2 | `neighbor 172.16.2.1` の `ttl-security` |
| GTSM | X1 | `neighbor 172.16.2.254 ttl-security hops <n>` |
| TCP-AO | PE3 | グローバルの `key chain <名前>` → `key <ID>`(キー文字列、アルゴリズム、有効期間)、グローバルの `tcp ao` → `keychain <名前>` → `key <ID> SendID <n> ReceiveID <n>`、`neighbor 172.16.3.1` の `ao <名前> include-tcp-options …` |
| TCP-AO | X2 | グローバルの `key chain <名前> tcp` → `key <ID>`(`send-id`、`recv-id`、キー文字列、アルゴリズム)、`neighbor 172.16.3.254 ao <名前> …` |
| MD5 認証(この盤面では使わない) | — | IOS XR はネイバーの `password`、IOS XE は `neighbor … password` |
| maximum-prefix | PE1 | `neighbor 172.16.1.1` → `address-family ipv4 unicast` の `maximum-prefix <上限> <しきい値 %> …` |
| ダンプニング | PE2 | `address-family ipv4 unicast` の `bgp dampening …` |
| 集約 | PE2、PE3 | `address-family ipv4 unicast` の `aggregate-address <プレフィックス> …` |

IOS XR では、BGP の部品は `router bgp` の中の 3 つの階層のどこかに入ります。セッションを守るものはネイバーの直下、経路の数は
ネイバーのアドレス ファミリ、追加パス・PIC・ダンプニング・集約はプロセスのアドレス ファミリです。M6 で見た置き場の決まり
(セッションの設定はネイバーの直下、経路に関わる設定はアドレス ファミリの下)と同じです。例外は、グローバルに置く
キー チェーンと `tcp ao` くらいです。

:::note
出力と測定の出どころは、各ページの出典にあります。設定の置き場は、XRT-17(PE1 が IOS XRv 9000 26.1.1、ほかの XR が
IOS XRd 26.1.1)で、課題の値を使って確かめました。
:::
