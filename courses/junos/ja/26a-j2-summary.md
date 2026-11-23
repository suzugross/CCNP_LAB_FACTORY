# J2 — まとめ: 部品と流れ

3 つのページで足した部品を、1 枚の図に戻して見直します。

## 1. 1 枚の図で振り返る

図の丸数字は、パケットがフィルタに会う場所です。

```mermaid
flowchart LR
  IN["パケットが入る<br>et-0/0/1"] --> IF_IN{{"① 入力フィルタ<br>(input)"}}
  IF_IN --> RT["ルーティング テーブルを引く"]
  RT -- "ほかへ送る(中継)" --> IF_OUT{{"② 出力フィルタ<br>(output)"}}
  IF_OUT --> OUT["パケットが出る<br>et-0/0/0"]
  RT -- "自分宛て" --> LO{{"③ lo0 の入力フィルタ"}}
  LO --> RE["RE<br>(BGP・OSPF・SSH など)"]
  RE -- "RE が送る" --> IF_OUT
```

- ① 入ってきたインターフェースの入力フィルタ。中継するパケットも、RE 行きのパケットも通ります。
- ② 出ていくインターフェースの出力フィルタ。中継するパケットも、RE が送るパケットも通ります。
- ③ lo0 の入力フィルタ。RE 行きのパケットだけが通ります。RE 行きのパケットは、①と③の両方を通ります。

## 2. 3 つの問い

**フィルタは、どこに当てるのか。** フィルタは 1 度書いて、インターフェースの input か output に当てます。RE を守るなら lo0 に当てます。

**どの term で決まるのか。** term は上から調べ、終端アクションで止まります。どれにも当たらなければ捨てます。

**何を自分で書くのか。** firewall filter はステートレスです。戻りの通信も、ルータ自身へ来る通信も、通したいものはすべて自分で書きます。

## 3. 用語と部品

この単元の用語を並べます。

| Junos の用語 | 何か | 身近なたとえ | IOS では | IOS XR では |
|---|---|---|---|---|
| firewall filter | 名前を付けたパケットの規則の集まり。`firewall family inet` の下に書く | 門の通行規則 | 拡張 ACL | ACL(`ipv4 access-list`) |
| term | フィルタの中の 1 つの規則。上から順に調べる | 規則の 1 項目 | ACL の 1 行 | ACL の 1 行 |
| from | 当たる条件(アドレス・プロトコル・ポートなど) | 「次のパケットは」 | 行の中の条件 | 行の中の条件 |
| then | 当たった時のアクション | 「こうする」 | permit・deny | permit・deny |
| accept・discard・reject | 評価を終わらせるアクション(終端アクション)。通す・黙って捨てる・捨てて ICMP を返す | 通す・止める・止めて伝える | permit・deny | permit・deny |
| count・log・syslog | 数える・記録するアクション。評価は終わらない | 通行の記録をつける | ACL の行ごとのカウンタ・`log` | 同じ |
| 末尾の暗黙の discard | どの term にも当たらなかったパケットを捨てる決まり | 規則に無ければ通さない | 暗黙の deny | 暗黙の deny |
| input・output | フィルタを当てる向き | 入口の門・出口の門 | `ip access-group … in`・`out` | `ipv4 access-group … ingress`・`egress` |
| lo0 フィルタ | RE へ届くパケットを絞るフィルタ | 本部の受付 | CoPP・vty の `access-class` | LPTS・MPP |
| フィルタ リスト | 1 つの向きに並べた複数のフィルタ(`input-list`) | 門を 2 つ続けて置く | —(1 か所に 1 つ) | —(1 か所に 1 つ) |

## 4. 取り違えやすい点

- **ルーティング ポリシーと firewall filter は別のもの。**ポリシーは経路を選び、フィルタはパケットを選ぶ。どちらにも term・from・then があるが、書く場所(`policy-options` と `firewall`)も当てる場所も違う。同じ `reject` も、ポリシーでは「経路を受け入れない」、フィルタでは「捨てて ICMP を返す」。
- **当たらなかったパケットは捨てられる。**J1 のデフォルト ポリシーと違い、フィルタの末尾はプロトコルに関係なく暗黙の discard。捨てた数を数えたいなら、最後に `count` と `discard` の term を自分で書く。
- **戻りは自動で通らない。**ステートレスなので、外へ始めた TCP の戻り(SYN と ACK)も、入る向きのフィルタで判断される。
- **RE 行きは、インターフェース フィルタと lo0 フィルタの両方を通る。**片方で通しても、もう片方で捨てれば届かない。
- **`set` で足した term は末尾に付く。**先に「残りすべてを捨てる」term があれば、後から足した term には届かない。並べ替えは `insert`(J1 のポリシーと同じ)。

## 5. 盤面の上での分担

| 機器 | JNT-03 での役 | 練習すること |
|---|---|---|
| JUN01 | 社内のルータ。サーバのネットワーク(172.16.10.0/24)につながる | 読み物の設定例をここで組む |
| JUN02 | ISP との境界 | ISP からの入口(J2-1・J2-2・J2-4)・RE を守る(J2-3)・記録(J2-5) |
| FRR1 | ISP。変えられない | JUN02 と BGP を張る。NET1 へ中継する |
| NET1 | インターネットの端末。変えられない | 送信元を 4 つ使い分けて、外からの通信を送る。8080 番で Web を待つ |
| SRV1 | サーバ。変えられない | 80 番・443 番で Web、22 番で SSH を待つ。中から外への通信を送る |

## 6. 部品ごとの設定の場所

設定例は各ページにあり、この表は、どこに書くかだけを示します。

| 部品 | 書く場所 |
|---|---|
| フィルタ | `firewall family inet filter 名前` の下に term を並べる |
| インターフェースに当てる | `interfaces … unit 0 family inet filter` の `input`・`output` |
| フィルタ リスト | `interfaces … unit 0 family inet filter` の `input-list [ A B ]`・`output-list` |
| RE を守る | `interfaces lo0 unit 0 family inet filter` の `input` |
| 管理ポートのフィルタ(Junos OS Evolved) | `re0:mgmt-0` の論理ユニット |
| アドレスの並び | `policy-options prefix-list 名前`。設定から拾うなら `apply-path "…"` |
| syslog の受け取り | `system syslog file 名前 firewall any` |
| policer | `firewall policer 名前` を作り、term の `then policer 名前` で使う |

:::note
出典: Juniper Networks『Routing Policies, Firewall Filters, and Traffic Policers User Guide』(2026-06-23 発行)の stateless firewall filter の構成要素・評価の順(term に動作が無ければ暗黙の accept・末尾は暗黙の discard)・インターフェースと lo0 への当て方の節。IOS XR の振る舞いは IOS XR トラック M2 と M12 による。出力と測定の出どころは、各ページの出典にあります。
:::
