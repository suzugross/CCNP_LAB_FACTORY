# M15 — 付録

本文で手短にしか扱わなかったことをまとめます。RFC 4090 の 2 つのバックアップ方式、バックアップ トンネルを自動で作る auto-tunnel backup、RSVP の更新の式、OSPF の TE の TLV、DS-TE の入口です。最後に、文書どうしが食い違う所を並べます。

## 1. one-to-one backup と facility backup

RFC 4090 は、ローカル修復のバックアップの作り方を 2 つ定めています。ノードはどちらか一方でも両方でも実装してよく、混在するネットワークでも一緒に動くように作られています。

| | one-to-one backup | facility backup |
|---|---|---|
| バックアップの単位 | 保護する LSP ごとに 1 本(detour) | 1 本のバイパス トンネルで複数の LSP |
| PLR のラベルの扱い | detour を作った時に受け取ったラベルに替える。スタックは深くならない | MP が分かるラベルに替え、その上にバイパス トンネルのラベルを積む。スタックが 1 枚深くなる |
| detour を示すオブジェクト | DETOUR | 使わない |
| N 台を通る LSP を全区間で守る数 | 最大 N−1 本の detour | 最大 N−1 本のバイパス。ただし 1 本で複数の LSP を守る |
| 状態を減らす手 | detour のマージ | 複数の LSP で 1 本を共有する |
| IOS XR | 対応しない | 対応する(本文の方式) |

違いの中心は、バックアップが LSP ごとか、まとめてかです。one-to-one は LSP が増えれば detour も増えるので、RFC 4090 は、detour が保護対象の LSP と同じ出口インターフェイスのルータで交わったら合流(マージ)させて、ネットワークの中の LSP を減らす手を用意しています。増やしてから減らす手順まで、規格に書いてあります。

facility backup では、[Fast Reroute](g6-m15-frr.html#s3-3) の traceroute のとおり、バックアップの区間でラベルが 1 枚増えました(`Labels 19/24000`)。one-to-one backup ではこの増加がありません。その代わり、保護する LSP の数だけ detour の状態が道の上に載ります。

IOS XR の TE は、P2P も P2MP も facility の方式だけに対応します。この単元のラボも facility backup だけを使います。

## 2. auto-tunnel backup(文書の範囲)

本文のバックアップ トンネルは、PLR ごと、保護するインターフェイスごとに手で書きました。リンクが増えれば、書く量も同じだけ増えます。auto-tunnel backup は、TE トンネルが出ていくインターフェイスに、ルータがバックアップ トンネルを自動で作る機能です。

IOS XR の文書は、次のように書いています。

- P2P の NHOP と NNHOP、P2MP の NHOP の障害を守る。割り当てでは、ノード保護がリンク保護より優先される。
- インターフェイスの `auto-tunnel backup nhop-only` で NHOP だけにできる。これはリンク保護だけになる。
- トンネル ID の範囲の設定が必須で、無いとトンネルは作られない。
- 手で書いたバックアップと auto-tunnel backup は、同じインターフェイス(リンク)に共存できない。
- 使っていない自動のトンネルは、タイマー(`timers removal unused`)で消える。`clear mpls traffic-eng auto-tunnel backup unused` は、それをその場で行う。

文書の例の形は次のとおりです。

:::config 文書の例の形 — インターフェイスのバックアップを自動で作る
ipv4 unnumbered mpls traffic-eng Loopback0        ## 自動のトンネルが使うアドレス
mpls traffic-eng
 auto-tunnel backup timers removal unused 20      ## 使っていない自動のトンネルを消すタイマー
 auto-tunnel backup tunnel-id min 6000 max 6500   ## 自動のトンネルの番号の範囲。無いと作られない
 interface GigabitEthernet0/0/0/1
  auto-tunnel backup                              ## このインターフェイスのバックアップを自動で作る
   attribute-set ab                               ## トンネルの属性のテンプレート(定義は別に要る)
  !
 !
!
:::

コマンドの入口は、この盤面の機器にもあります。IOS XR にも IOS XE にも `auto-tunnel` の行が出ます。

```console
RP/0/RP0/CPU0:PE1(config)#mpls traffic-eng ?
...
  auto-tunnel                    Automatically created tunnel configuration
...
P3(config)#mpls traffic-eng ?
...
  auto-tunnel        Configure automatic TE tunnels
...
```

## 3. RSVP の更新: R と K

本文では、RSVP の状態はソフト ステートで、更新が止まると時間切れで消える、と書きました。RFC 2205 の 3.7 節は、その時間を 3 つの値で決めています。

- **R**: 更新を送る間隔。実際の送信タイマーは、0.5R から 1.5R の間の乱数にする。
- **K**: 状態が更新の取りこぼしに何回耐えるかを決める小さな整数。推奨は 3。
- **L**: 状態の寿命。**L ≥ (K + 0.5) × 1.5 × R** を満たす必要がある。

式の 1.5R は、送信の間隔の最長の値です。RFC 2205 は結果を、最悪の場合でも K-1 回連続の取りこぼしまでは状態が消えない、と書いています。K = 3 なら 2 回連続までです。

| | R | K | 式の L の下限 |
|---|---|---|---|
| RFC 2205 の推奨 | 30 秒 | 3 | (3 + 0.5) × 1.5 × 30 = 157.5 秒 |
| IOS XR の既定を式に入れる | 45 秒 | 4 | (4 + 0.5) × 1.5 × 45 = 303.75 秒 |

IOS XR の値は、`rsvp` → `interface …` の下の `signalling refresh interval <秒>` と `signalling refresh missed <回数>` で変えます。文書は既定を 45 秒と 4 回としていますが、状態をこの式の時間で消すとは書いていません。表の下の行は式に入れた計算です。

## 4. OSPF の TE の TLV

IS-IS の TLV と sub-TLV の対応は[本文の 2.2 節](g0-m15-igp-cspf.html#s2-2)にあります。OSPF は Type 10 の Opaque LSA(Opaque Type 1)で同じ情報を運び、1 つの LSA にトップレベルの TLV が 1 つ入ります。TLV 1 が Router Address、TLV 2 が Link です。Link の中身は次の 9 個の sub-TLV です(RFC 3630)。

| sub-TLV | 名前 | 長さ(オクテット) | 下の出力の行 |
|---|---|---|---|
| 1 | Link type | 1 | `Link connected to Point-to-Point network` |
| 2 | Link ID | 4 | `Link ID` |
| 3 | Local interface IP address | 4N | `Interface Address` |
| 4 | Remote interface IP address | 4N | `Neighbor Address` |
| 5 | Traffic engineering metric | 4 | `Admin Metric` |
| 6 | Maximum bandwidth | 4 | `Maximum bandwidth` |
| 7 | Maximum reservable bandwidth | 4 | `Maximum reservable bandwidth global` |
| 8 | Unreserved bandwidth | 32 | `Priority 0`〜`Priority 7` |
| 9 | Administrative group | 4 | `Affinity Bit` |

次は、PE1 が持っている P1 の LSA のうち、P1→PE1 の向きの 1 本です(抜粋)。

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
      Number of Priority : 8
      Priority 0 :             12500000  Priority 1 :             12500000
      Priority 2 :             12500000  Priority 3 :             12500000
      Priority 4 :             12500000  Priority 5 :             12500000
      Priority 6 :             12500000  Priority 7 :             11250000
      Affinity Bit : 0
      IGP Metric : 10
...
```

帯域はバイト毎秒です。12500000 は 100 Mbps で、`Priority 7` だけが 11250000(90 Mbps)なのは、ホールド優先度 7 の予約が 10 Mbps 載っているからです。`IGP Metric` の行は、RFC 3630 の 9 個に入っていません。

## 5. DS-TE の入口(文書の範囲)

本文の出力には、DS-TE の用語が既に混ざっています。トンネルの `Bandwidth: … (CT0)` と、リンクの `Reservable Global pool BW` です。DS-TE の考え方と、帯域制約モデルの MAM と RDM は、[M12 の付録の 1 節](d6-m12-appendix.html#s1)にあります。ここでは、この単元の部品とのつながりだけを見ます。

つながる場所は、未予約帯域の 8 個の値です。本文では優先度 0〜7 ごとの値でした。DS-TE(RFC 4124)は、同じ 8 個を **TE-Class** ごとの値に読み替えます。TE-Class は CT と優先度の組で、i 番目の値は、TE-Class[i] の CT を持ち、その優先度をセットアップ優先度とする LSP が読みます。LSP の CT とセットアップ優先度の組、CT とホールド優先度の組は、どちらも設定した TE-Class のどれかでなければなりません。

IOS XR のコマンド リファレンスでは、DS-TE の既定は prestandard のモードで、帯域制約モデルの既定は RDM です。`mpls traffic-eng` の下の `ds-te mode ietf` で IETF のモードに、`ds-te bc-model mam` で MAM にします。CT は 0 と 1 の 2 つで、IETF のモードの既定の割り当ては次のとおりです。

| TE-Class | CT | 優先度 |
|---|---|---|
| 0 | 0 | 7 |
| 1 | 1 | 7 |
| 2 | 未使用 | — |
| 3 | 未使用 | — |
| 4 | 0 | 0 |
| 5 | 1 | 0 |
| 6 | 未使用 | — |
| 7 | 未使用 | — |

コマンドの入口は、この盤面の機器にもあります。

```console
RP/0/RP0/CPU0:PE1(config)#mpls traffic-eng ?
...
  ds-te                          Diff-Serv Traffic-Engineering Parameters
...
P3(config)#mpls traffic-eng ?
...
  ds-te              Configure standard DS-TE parameters
...
```

## 6. 文書どうしの食い違い

文書を読み比べると、次の 4 点が食い違うか、紛らわしくなっています。この教材はここを正誤の根拠にしません。

- **RDM とクラスの分離。** RFC 4127 は、プリエンプションを使わない場合について「RDM cannot guarantee isolation across Class-Types」と書いています。IOS XR の設定ガイドの注記は「Although RDM ensures bandwidth efficiency and protection against QoS degradation of class types, it does guarantee isolation across class types」で、文意が逆です。同じ注記はプリエンプションを使えない環境で RDM を使わないよう勧めているので、RFC と同じことを言おうとしたようにも読めますが、文書からは断定できません。この教材は RFC に沿って書きます。
- **「four class types」。** 同じガイドの本文は、既定の割り当てを「The default mapping includes four class types」と書いています。隣の表で使われている Class Type は 0 と 1 の 2 つで、4 つあるのは TE クラス(0、1、4、5)です。コマンド リファレンスの class-type の範囲も 0〜1 です。この教材は「CT は 2 つ、既定で使う TE-Class は 4 つ」と書きます。
- **CT と BC の数。** RFC 4124 と RFC 4127 の上限は、CT も BC も 8 個です。IOS XR のガイドは、MAM も RDM も「up to two bandwidth pools」としています。規格の上限と、この実装の上限の違いなので、分けて読みます。
- **1:1 path protection と one-to-one backup。** IOS XR の設定ガイドの path protection は、トンネルを端から端まで守るスタンバイの LSP です。RFC 4090 の one-to-one backup は、PLR が LSP ごとに作るローカル修復です。名前は似ていますが、守る範囲も仕組みも別です。

:::note
1 節の表と説明は RFC 4090(3.1 節、3.2 節、4.1 節、4.2 節、6.1 節)によります。one-to-one backup はこの単元で動かしていません。
2 節は MPLS Configuration Guide for Cisco ASR 9000 Series Routers, IOS XR 7.11.x の「Implementing MPLS Traffic Engineering」(Backup AutoTunnels)、ASR 9000 MPLS Command Reference(`auto-tunnel backup`、`clear mpls traffic-eng auto-tunnel backup unused`)、MPLS Configuration Guide for Cisco NCS 540 Series Routers, IOS XR 24.x によります。設定例は文書の例の形で、値も文書のものです。実測は `?` の一覧だけで、IOS XRv 9000 26.1.1 と IOS XE 17.15(IOL)の出力を載せています(IOS XRd 26.1.1 も同じ `auto-tunnel` と `ds-te` の行を出します)。
3 節は RFC 2205 の 3.7 節と、ASR 9000 の MPLS Configuration Guide と MPLS Command Reference(RSVP)によります。更新のタイマーは測っていません。
4 節は RFC 3630 によります。出力は、IS-IS の代わりに OSPF を動かした検証用の盤面(XRT-18 と同じ機器とアドレス)で取得しました。sub-TLV の番号と出力の行の対応は、RFC の定義と出力の項目名を突き合わせたもので、機器が番号を表示するわけではありません。
5 節は RFC 4124、ASR 9000 MPLS Command Reference(`ds-te mode`、`ds-te bc-model`、`ds-te te-classes`)によります。DS-TE は設定も測定もしていません。表の値は文書のものです。
6 節は RFC 4090、RFC 4124、RFC 4127 と、ASR 9000 の MPLS Configuration Guide, IOS XR 7.11.x によります。4 点とも機器では確かめていません。いずれも 2026 年 11 月に確認。
:::
