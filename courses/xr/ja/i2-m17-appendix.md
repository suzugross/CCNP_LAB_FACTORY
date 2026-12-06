# M17 — 付録

本文から外したことをまとめます。この機器で試したことと読んだだけのこと、オリジン検証(ROV)の前の 2 つの出力、RPKI キャッシュがいなくなった時のこと、
SLURM と ASPA を数行、そして文書どうし、または文書と機器が食い違う所です。

## 1. 試したことと、読んだだけのこと

この単元には、盤面に文章としてしか存在しない部品があります。表は、2 種類の根拠を分けたものです。「拒否」は、ルータが
`% Invalid input detected` と答えたことを指します。

| 部品 | 試したこと | 読んだだけのこと |
|---|---|---|
| BGPsec | `router bgp` の下の `bgpsec` と `bgp bgpsec`(IOS XRd 26.1.1 と IOS XE 17.15 の IOL): 拒否。Catalyst 8000V と、設定のほかの場所は試していない | RFC 8205 とその関連。探した Cisco の文書に、これを述べたものは見つからなかった |
| IOS XE の `match rpki` | なし | IOS XE のガイド |

拒否が言うのは、このイメージがこのコマンドを受け付けないことです。その機能が非対応だとは言っていません。「見つからない」も、探すのを終えたという
報告で、文書が存在しないという報告ではありません。どちらか片方しかないページには、どちらなのかが書いてあります。

## 2. オリジン検証の前の、2 つの出力

[RPKI のページ](i0-m17-rpki.html)には、言葉で書いただけの場面が 2 つあります。これがその出力です。1 つ目は、PE1 に IPv4 のオリジン検証がなく、X2 の
203.0.113.128/25 が最良経路の時です(抜粋)。

```console
RP/0/RP0/CPU0:PE1#ping 203.0.113.129 count 5
...
.....
Success rate is 0 percent (0/5)
RP/0/RP0/CPU0:PE1#show route ipv4 203.0.113.129
...
Routing entry for 203.0.113.128/25
  Known via "bgp 65000", distance 20, metric 0
  Tag 65020, type external
...
    10.0.102.2, from 10.0.102.2, BGP external
...
```

最長一致は、ping を X2 へ送り、何も返りません。正しい X1 への経路は、同じテーブルの中に、短い長さで入っています。

2 つ目は、IOS XE の iBGP の 2 行の順番です。`send-community extended` がないと、`announce rpki state` は拒否され、その後の running-config にも
その行はありません。

```console
XLAT1(config-router-af)#neighbor 10.255.0.1 announce rpki state
% Configure send-community extended on the same neighbor or template first
```

## 3. キャッシュがいなくなったとき

RFC 8210 では、キャッシュが 3 つの値をルータへ伝えます。End of Data PDU に入っていて、1 つ目と 3 つ目のカウントダウンは、その PDU を受け取った
時に始まります。

| タイマー | 意味 | 範囲 | 推奨の既定 |
|---|---|---|---|
| Refresh | 次にキャッシュへ尋ねる時 | 1〜86,400 秒 | 3,600 秒 |
| Retry | 失敗した問い合わせを繰り返すまでの時間 | 1〜7,200 秒 | 600 秒 |
| Expire | 問い合わせに成功しないままデータを使える時間。それを過ぎて持ってはならない | 600〜172,800 秒 | 7,200 秒 |

この盤面のキャッシュは、推奨の値で始まります。

```console
time="2026-11-30T12:53:43Z" level=info msg="StayRTR Server started (sessionID:39600, refresh:3600, retry:600, expire:7200)"
```

IOS XR は、自分の値を表示します。リフレッシュ時間、レスポンス時間、パージ時間(キャッシュがいなくなった後、VRP を持ち続ける時間)です。設定したのは
`refresh-time 30` だけです。IOS XE のリフレッシュ時間は、[RPKI のページの 3.3 節](i0-m17-rpki.html#s3-3)にあります。

```console
RP/0/RP0/CPU0:PE1#show bgp rpki server 10.0.50.10
...
  Refresh  time: 30 seconds
  Response time: 30 seconds
  Purge time:     60 seconds
...
```

キャッシュを止めると、PE1 の 192.0.2.192/26 は、40 秒ではまだ `invalid`、75 秒では `not-found` で、パージ時間の 60 秒と合います。IOS XE は、110 秒では
3 つの VRP をまだ持ち、200 秒では 1 つも持っていませんでした。その間のどこかは分かりません。どちらも 7,200 秒は待っていませんが、RFC の値は
データを持ってよい時間の上限なので、破られてはいません。データは別々の時に効かなくなり、どちらのルータも、そのことで演説はしませんでした。

RFC 8210 では、ルータが複数のキャッシュを、優先順位を付けて持つこともできます。1 つを失ったルータは、別のものからデータの全体がそろうまで、
いま持っているデータを保つべきで、検証の時に、出どころで区別してはなりません。

## 4. SLURM と ASPA

- **SLURM**(RFC 8416)は、バリデータに与える、ローカルな例外のファイルです。検証済みの宣言をふるい落とし、ローカルの宣言を足してから、RTR で
  ルータへ渡します。例外は 1 か所にあり、すべてのルータに見え、ファイル名も付いています。
- **ASPA** は、RPKI の別の署名付きオブジェクトで、AS が、自分のプロバイダーにあたる AS を並べます。IETF のドラフトで、RFC ではありません
  ([RPKI のページの 4.3 節](i0-m17-rpki.html#s4-3))。

## 5. 文書どうしの食い違い

ここでは文書が、それぞれの言い分を述べ、互いに食い違います。1 つ目の点では、ページは機器に従います。ほかの点は、正誤の根拠にしません。

- **IOS XE のオリジン検証の既定。** コンフィギュレーション ガイドもコマンド リファレンスも、両方の記述を持っています。ガイドは、Invalid のプレフィックスは
  既定でどのピアにも広告されず、"will not be flagged as a bestpath" としながら、`allow-invalid` の項目では、Invalid のプレフィックスを最良経路に使うことを
  "is the default behavior" としています。コマンド リファレンスは、使用上の説明で、Invalid のプレフィックスは "will never be installed in the routing table" と書き、
  `bgp bestpath prefix-validate` の既定を "Invalid prefixes are allowed to be used as the best path" としています。IOS XE 17.15 では、Invalid の経路に最良経路は
  ありませんでした。
- **ASR 9000 のオリジン検証。** ガイドの、ある所では既定で有効、別の所では 6.5.1 から既定で無効です。IOS XRd 26.1.1 は、無効で始まります。
- **IOS XR の iBGP の経路。** RFC 8481 は、設定しない限り、iBGP を含めて、どこから来た経路も評価しなければならないとしています。IOS XR のホワイトペーパーは、
  iBGP の経路は検証されず、拡張コミュニティがなければ NotFound になるとしています。PE1 は、CGN1 が状態を送るまで、これらの経路に文字を付けませんでした。
- **`signal ibgp` を入れる所。** ホワイトペーパーの `bgp origin-as validation signal ibgp` は、アドレス ファミリの下にあります。PE1 は、`router bgp` の下で
  受け付けました。

:::note
1 節は、本文のページの出典に書いたことをまとめました。拒否は、単元 M16 の盤面に似た盤面での試験の記録によります。
2 節は、単元 M16 の盤面で、オリジン検証の課題の前に取得しました(IOS XRd 26.1.1 と Catalyst 8000V 17.15.1a。コアと上流の設定は、このラボと同じです)。
タイムスタンプは省き、プロンプトとコマンドは 1 行にまとめています。
3 節は RFC 8210(6 節と 10 節)によります。出力と時間は、もう 1 つの盤面(IOS XRd 26.1.1、IOS XE 17.15(IOL)、StayRTR 0.6.4)のもので、
キャッシュを止めてから、それぞれ自分のセッションを持つ 2 台のルータを、5、40、75、110、200、320 秒に読みました。どちらの OS も、データを忘れる正確な時点は
測っていません。
4 節は RFC 8416 と、2026 年 11 月 30 日の IETF Datatracker によります。
5 節: 「BGP—Origin AS Validation」(IOS XE 16)、Cisco IOS IP Routing: BGP Command Reference(`bgp bestpath prefix-validate`)、Routing Configuration Guide
for Cisco ASR 9000, IOS XR 7.10.x の「Implementing BGP」、ホワイトペーパー「BGP RPKI with XR7 on Cisco 8000」(IOS XR 7.3.1)、RFC 8481(4 節)。
いずれも 2026 年 11 月に確認。
:::
