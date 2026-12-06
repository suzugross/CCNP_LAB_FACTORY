# M15 — Fast Reroute

このページは、TE トンネルの経路上のリンクやルータが故障した時の話です。Fast Reroute(FRR)は、故障を迂回する
バックアップ トンネルを前もって張っておき、故障の隣のルータが、ヘッドエンドを待たずにそちらへ切り替えます。

ブループリントの 3.2.c にあたり、ラボ XRT-18 の課題 M15-5 で使います。IGP の拡張と CSPF は
[TE の土台](g0-m15-igp-cspf.html)、RSVP とトンネルは[トンネルを張る](g2-m15-rsvp-tunnel.html)、明示経路・帯域・優先度は
[道を選ぶ](g4-m15-constraints.html)のページで扱います。

## 1. 何が嬉しいのか

### 1.1 困りごと: トンネルの道を変えられるのはヘッドエンドだけ

XRT-18 のコアは 6 台です。上の道 PE1 → P1 → P2 → PE2 は、どのリンクもメトリック 10 です。下の道 PE1 → P3 → P4 → PE2 は
どのリンクも 20 で、P1─P3 と P2─P4 が 10 で上下をつないでいます。このページでは、PE1 の tunnel-te1 が上の道を通って
PE2 へ向かい、CE1 から CE2 へのトラフィックを運びます。

:::topo
nodes:
  CE1: {at: [0, 1], kind: host, label: "CE1"}
  PE1: {at: [1.9, 1], label: "PE1 (ヘッドエンド)"}
  P1: {at: [4, 0], label: "P1"}
  P2: {at: [6.6, 0], label: "P2"}
  P3: {at: [4, 2], label: "P3"}
  P4: {at: [6.6, 2], label: "P4"}
  PE2: {at: [8.7, 1], label: "PE2 (テール)"}
  CE2: {at: [10.6, 1], kind: host, label: "CE2"}
links:
  - {a: CE1, b: PE1}
  - {a: PE1, b: P1, label: "10.0.13.0/24\nメトリック 10"}
  - {a: P1, b: P2, label: "10.0.34.0/24\nメトリック 10"}
  - {a: P2, b: PE2, label: "10.0.24.0/24\nメトリック 10"}
  - {a: PE1, b: P3, label: "10.0.15.0/24\nメトリック 20"}
  - {a: P3, b: P4, label: "10.0.56.0/24\nメトリック 20"}
  - {a: P4, b: PE2, label: "10.0.26.0/24\nメトリック 20"}
  - {a: P1, b: P3, label: "10.0.35.0/24\nメトリック 10"}
  - {a: P2, b: P4, label: "10.0.46.0/24\nメトリック 10"}
  - {a: PE2, b: CE2}
:::

P1 にとって、この LSP はフォワーディング エントリの 1 行です。このラベルで届いたら、あのラベルに替えて、あの
インターフェイスから出す。そのインターフェイスが落ちると、この 1 行は行き先を失います。代わりに P3 へ渡すこともできません。
出ていくラベルは P2 が割り当てたもので、P3 では意味を持たないからです。ラベルは正しいのです。場所が違うだけです。

この道は PE1 が計算してシグナリングしたもので、途中のルータは自分の分を持っているだけです。IS-IS は新しい最短経路を
計算しますが、この LSP のラベルが付いたパケットは、IGP ではなく LSP に沿って進みます。

### 1.2 それ以前の手: ヘッドエンドが張り直すのを待つ

FRR がなければ、直すのはヘッドエンドの仕事で、次の順に進みます。

1. P1 が、P2 向けのインターフェイスが落ちたことを検出する。
2. P1 が RSVP の PathErr で PE1 に知らせる。IS-IS も変化をフラッディングする。
3. PE1 が CSPF を計算し直し、故障を避ける道を探す。
4. PE1 が新しい LSP を RSVP で 1 ホップずつ張り、トラフィックを移す。

手順 4 が終わるまで、PE1 は古い LSP へパケットを送り続け、P1 にはその置き場がありません。1 本のリンクに多くの
ヘッドエンドの LSP が載っていれば、それぞれが手順 3 と 4 を自分で行います。故障は 1 つで、修復はヘッドエンドの数だけ
あります。

### 1.3 答え: 故障のすぐ手前で直す

FRR は、修復を故障のすぐ手前のルータへ移します。これが**ローカル修復**(局所修復、local repair)です。故障を避ける道は
**バックアップ トンネル**として前もって張っておきます。インターフェイスが落ちると、そのルータが自分だけで LSP の
パケットをバックアップ トンネルへ入れます。その時点では、シグナリングも経路の計算もしません。

- **前もって用意する**: バックアップ トンネルは故障の前から張られていて、切り替え先はフォワーディング テーブルに入っている。
- **その場で切り替える**: 動くのは故障の隣のルータだけ。ヘッドエンドには後から知らせる。
- **つなぎである**: ヘッドエンドが、まともな道に新しい LSP を張るまでの間を運ぶ(2.6 節)。

FRR はよく「50 ms」と言われます。RFC 4090 にこの数値はなく、書かれているのは「10s of milliseconds」です。50 ms は
IOS XE の文書に、物理の GE と POS インターフェイスでサポートするものとして出てきます。このページは切り替えの時間を
主張せず、状態とラベルを見ます。

## 2. 仕組み

このページでは、PE1 から PE2 へ上の道を通る tunnel-te1 の LSP を 1 本追います。2.1〜2.3 節で部品に名前を付け、2.4 節と
2.5 節でラベルを追い、2.6 節で切り替えの後を見ます。

### 2.1 PLR と MP

ローカル修復には、特別な役のルータが 2 台います。**PLR**(Point of Local Repair、ローカル修復ポイント)は故障のすぐ手前の
ルータで、バックアップ トンネルの始点です。**MP**(Merge Point、マージ ポイント)は、バックアップ トンネルが保護対象の
LSP に合流するルータです。その間、パケットは LSP の道を外れて、バックアップ トンネルの中を進みます。

図では、保護するリンクは P1 から P2 です。P1 が PLR、P2 が MP で、バックアップ トンネルは P1 → P3 → P4 → P2 を通ります。

:::topo
nodes:
  PE1: {at: [0, 0], label: "PE1"}
  P1: {at: [2.4, 0], label: "P1 (PLR)"}
  P2: {at: [5.4, 0], label: "P2 (MP)"}
  PE2: {at: [7.8, 0], label: "PE2"}
  P3: {at: [2.4, 1.7], label: "P3"}
  P4: {at: [5.4, 1.7], label: "P4"}
links:
  - {a: PE1, b: P1, label: "保護される LSP"}
  - {a: P1, b: P2, style: dashed, label: "保護するリンク"}
  - {a: P2, b: PE2, label: "保護される LSP"}
  - {a: P1, b: P3, label: "バックアップ"}
  - {a: P3, b: P4, label: "バックアップ トンネル"}
  - {a: P4, b: P2, label: "バックアップ"}
:::

P3 と P4 は tunnel-te1 のことを何も知りません。バックアップ トンネルのラベルで転送するだけです。自分の運ぶトンネルの中に
別のトンネルが入っていますが、それは彼らの業務の範囲外です。

### 2.2 NHOP と NNHOP: 何を守るか

バックアップがどこで終わるかで、守るものが決まります。**ネクスト ホップ**(NHOP)で終わるバックアップは、リンクを 1 本
迂回します。これが**リンク保護**です。**ネクスト ネクスト ホップ**(NNHOP)で終わるバックアップは、次のルータごと迂回します。
これが**ノード保護**です。NNHOP のバックアップはそのリンクも次のルータも使わないので、リンクの故障にも耐えます。

このページでは、バックアップ トンネルを 3 本使います。

| PLR | 守るもの | 種類 | バックアップ トンネル | 道 | MP |
|---|---|---|---|---|---|
| PE1 | リンク PE1 → P1 | NHOP | tunnel-te101 | PE1 → P3 → P1 | P1 |
| P1 | リンク P1 → P2 | NHOP | tunnel-te102 | P1 → P3 → P4 → P2 | P2 |
| PE1 | ノード P1 | NNHOP | tunnel-te104 | PE1 → P3 → P4 → P2 | P2 |

バックアップは、自分が守るものを通ってはいけません。3 本とも明示経路なのはこのためです。動的な経路に任せると、
tunnel-te104 は PE1 から P2 への最短を取り、それは P1 を通ります。守る相手を経由するバックアップは、必要になった瞬間に
一緒に落ちます。

ヘッドエンドは、Path メッセージの SESSION_ATTRIBUTE オブジェクトで要望を伝えます。*local protection desired* と、さらに
*node protection desired* です。これは要望です。PLR が実際に何を提供するかは、そこに設定されたバックアップ トンネルで
決まります。ここの P1 には NHOP のバックアップしかないので、ノード保護を求めたトンネルも、P1 ではリンク保護になります。

テールは、この方法では守れません。PE2 そのものが落ちると、その先にバックアップの終点にできるルータがありません。

### 2.3 facility backup: 1 本のバックアップで複数の LSP を守る

RFC 4090 は、バックアップの作り方を 2 つ定めています。**ファシリティ バックアップ**(facility backup)は、同じ
インターフェイスから出る複数の LSP を、1 本のバイパス トンネルで守ります。**one-to-one backup** は、保護する LSP ごとに、
PLR が別々のバックアップ LSP を作ります。

IOS XR はファシリティ バックアップだけをサポートし、このページもこれを使います。one-to-one backup と、バックアップ
トンネルを自動で作る auto-tunnel は[付録](g8-m15-appendix.html)で扱います。

1 本に複数の LSP が収まるのは、ラベル スタックのおかげです。バックアップ トンネルは自分のラベルを一番上に 1 枚持ち、
各 LSP は自分のラベルをその下に残します。P3 と P4 は一番上のラベルしか見ないので、守る LSP が 1 本増えても、持つ情報は
増えません。運ぶ量が増えるだけで、知っていることは増えません。

名前を 1 組だけ注意します。IOS XR の設定ガイドには **1:1 path protection** もあり、これはトンネルを端から端まで守る
スタンバイの LSP です。RFC 4090 の one-to-one backup はローカル修復なので、別物です。名前は似ていますが、仕組みは
似ていません。

### 2.4 ラベルを 1 ホップずつ追う: リンク保護

CE1 から CE2 へのパケットを、P1 を PLR、P1 から P2 のリンクを故障として追います。故障の前、LSP はリンクごとに 1 枚の
ラベルを使います。PE1 は 24004 を P1 へ送り、P1 はそれを 24000(P2 が割り当てたラベル)にスワップし、テールの 1 つ手前の
P2 がそれを外します(PHP)。

リンクが落ちると、P1 は各パケットに 2 つのことをします。まず、24004 をいつもどおり 24000 に**スワップ**します。24000 が、
MP の期待するラベルだからです。次に、P3 が割り当てたバックアップ トンネルのラベル 19 を上に**プッシュ**します。図の
ラベルは、左が一番上です。

:::topo
nodes:
  PE1: {at: [0, 0], label: "PE1"}
  P1: {at: [2.6, 0], label: "P1 (PLR)"}
  P2: {at: [5.8, 0], label: "P2 (MP)"}
  PE2: {at: [8.4, 0], label: "PE2"}
  P3: {at: [2.6, 1.8], label: "P3"}
  P4: {at: [5.8, 1.8], label: "P4"}
links:
  - {a: PE1, b: P1, label: "24004"}
  - {a: P1, b: P2, style: dashed, label: "× 故障"}
  - {a: P2, b: PE2, label: "IP"}
  - {a: P1, b: P3, label: "19 | 24000"}
  - {a: P3, b: P4, label: "20 | 24000"}
  - {a: P4, b: P2, label: "24000"}
:::

P3 は一番上のラベルを 19 から 20 にスワップします。P4 はバックアップ トンネルの終点の 1 つ手前なので、一番上のラベルを
外します(PHP)。P2 には、いつもと同じ 24000 が、別のインターフェイスから届き、P2 はいつもどおりに処理します。期待どおりの
ラベルが、期待していない方向から届きます。

MP のラベル空間がルータ全体で共通なら、24000 はどのインターフェイスから届いても同じ意味を持つので、追加のシグナリングなしで
これが成り立ちます。MP がインターフェイスごとのラベル空間を使う場合、RFC 4090 では、PLR が故障の前にバイパス トンネル経由で
Path を送り、使うラベルを知ります。

### 2.5 ノード保護のラベル: 次の次のルータのラベル

ノード保護では、PLR の仕事が難しくなります。今度は PE1 が PLR で、飛ばされるのが P1、MP が P2 です。PE1 がふだん送る
ラベルは P1 が割り当てたもので、P2 には使い道がありません。PE1 に要るのは P2 がこの LSP に割り当てたラベルですが、
通常の Resv メッセージで分かるのは、自分のネクスト ホップのラベルだけです。

そこで **Record Route オブジェクト**(RRO)を使います。ローカル保護を求める LSP では、ヘッドエンドが SESSION_ATTRIBUTE の
*label recording desired* フラグを立て、各ルータは上流へ向かう Resv の RRO に自分の受信ラベルを記録します。PE1 は P2 の
エントリを読んで、ラベルを知ります。この盤面では、トンネルの `fast-reroute` だけで足り、`record-route` の行は入れていません。

あとは PE1 が、値を変えて同じ 2 つのことをします。P1 のラベルの代わりに P2 のラベルを付け、その上に tunnel-te104 の
ラベルをプッシュします。tunnel-te104 の道は PE1 → P3 → P4 → P2 なので、パケットはまず **P3** へ出ます。

:::topo
nodes:
  PE1: {at: [0, 0], label: "PE1 (PLR)"}
  P1: {at: [2.6, 0], label: "P1 (× 故障)"}
  P2: {at: [5.8, 0], label: "P2 (MP)"}
  PE2: {at: [8.4, 0], label: "PE2"}
  P3: {at: [2.6, 1.8], label: "P3"}
  P4: {at: [5.8, 1.8], label: "P4"}
links:
  - {a: PE1, b: P1, style: dashed, label: "×"}
  - {a: P1, b: P2, style: dashed, label: "×"}
  - {a: P2, b: PE2, label: "IP"}
  - {a: PE1, b: P3, label: "te104 | 24004"}
  - {a: P3, b: P4, label: "te104 | 24004"}
  - {a: P4, b: P2, label: "24004"}
:::

P3 は一番上のラベルをスワップします。P4 はバックアップ トンネルの終点の 1 つ手前なので、一番上のラベルを外します(PHP)。
P2 には、自分がこの LSP に割り当てたラベルが、P4 の側から届きます。P1 は飛ばされ、そのラベルも飛ばされます。図の
`te104` は、P3 が tunnel-te104 に割り当てたラベルです。

次の出力で、`Out Intf` の `24000` は PE1 がふだん P1 へ送るラベル、`FRR Intf` の `24004` は P2 のラベルです。LSP を
張り直すとラベルが変わるので、番号は 2.4 節と違います。

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng fast-reroute database
Tunnel head FRR information:
Tunnel       Out Intf : Label   FRR Intf : Label   Status 
------------ ------------------ ------------------ -------
tt1          Gi0/0/0/0:24000    tt104:24004        Ready  
```

### 2.6 切り替えの後: PLR が知らせ、ヘッドエンドが張り直す

バックアップ トンネルは、つなぎです。CSPF がこの LSP のために選んだ道ではなく、このページのバックアップは帯域も予約して
いません。そこで PLR は切り替えた後、PathErr メッセージでヘッドエンドに知らせます。エラー コード 25(Notify)、サブコード
3(Tunnel locally repaired)です。LSP は up のままです。エラーのメッセージで、中身は「エラーは片付けました」です。

バックアップを使っている間、PLR は LSP の Path メッセージをバックアップ トンネル経由で MP へ送り、RSVP の状態を保ちます。
知らせを受けたヘッドエンドは、故障を避ける新しい LSP を張ろうとし、そちらへトラフィックを移します
(再最適化は[道を選ぶ](g4-m15-constraints.html)のページ)。

ほかに道がなければ、LSP はバックアップに載ったままです。次の出力では、tunnel-te1 の path-option が故障したリンクを通る
明示経路だけです。トンネルは `Oper: up` のままで、`No path to destination` は経路計算の結果、PathErr の送り主は
P1(10.0.13.3)です。

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 1 detail
...
    Admin:    up Oper:   up   Path:  valid   Signalling: connected
...
      Info: No path to destination, 10.255.0.2 (unknown, Flags: 0)
...
    Last Signalled Error : Mon Nov 23 10:17:27 2026
      Info: [34] PathErr(25,3)-(Error: notify (25), Suberror: local repair (3)) at 10.0.13.3
...
    Fast Reroute: Enabled, Protection Desired: Node
...
```

## 3. IOS XR での設定

### 3.1 FRR の設定例

設定は 2 台の 5 つの塊です。① PE1 がトンネルで保護を求める。② P1 がバックアップ トンネルを作り、③ 守るインターフェイスに
結び付ける。④ PE1 が自分のバックアップ トンネルを作り、⑤ 結び付ける。①②③ は図で追うリンクの故障に効き、④⑤ は 2.5 節の
ノード保護です。

図の上半分は故障の前のパケット、下半分は P1 の P2 向けのリンクが落ちている間の同じパケットです。図の番号は、下の設定例の
注記の番号と同じです。図の番号にカーソルを置くと(スマホでは押すと)、その部分の設定が出ます。

:::walk
legend: "上半分: 故障の前の、tunnel-te1 を通る CE1 から CE2 へのパケット。下半分: P1 の P2 向けのリンクが落ちている間の、P1 から先の同じパケット。ラベルは左が一番上。橙: バックアップ トンネルのラベル。青い番号: 設定の塊。"
rows:
  - {node: CE1, kind: host, say: ["~CE2 へ送る"]}
  - {wire: "[[IP → 172.16.2.1]]"}
  - panel: PE1
    sub: ヘッドエンド
    items:
      - ref: 1
        head: "**保護を求める** `fast-reroute protect node`"
        say: ["Path に local protection と node protection の要望を載せる"]
      - ref: 4
        head: "**自分のバックアップ** `interface tunnel-te104`"
        say: ["PE1 → P3 → P4 → P2 で P1 を迂回。故障の前から張っておく"]
      - ref: 5
        head: "**結び付ける** `backup-path tunnel-te 104`"
        say: ["Gi0/0/0/0 の下に。P1 へのリンクか P1 自身の故障に備える"]
  - {wire: "[[=24004]] [[IP → 172.16.2.1]] _PE1 → P1"}
  - panel: P1
    sub: P2 へのリンクの PLR(故障の前)
    items:
      - ref: 2
        head: "**バックアップ トンネル** `interface tunnel-te102`"
        say: ["P1 → P3 → P4 → P2 でリンクを迂回。故障の前から張っておく"]
      - ref: 3
        head: "**結び付ける** `backup-path tunnel-te 102`"
        say: ["Gi0/0/0/1 の下に。状態は `Ready`"]
      - say: ["~24004 を 24000 にスワップして Gi0/0/0/1 から出す"]
  - {wire: "[[=24000]] [[IP → 172.16.2.1]] _P1 → P2"}
  - {node: P2, say: ["~PE2 の 1 つ手前なのでラベルを外す"]}
  - {wire: "[[IP → 172.16.2.1]] _P2 → PE2"}
  - {node: PE2, say: ["~CE2 へ"]}
  - aside: "P1 の Gi0/0/0/1 が落ちる"
    say: ["~ここから下は、P1 に届く同じパケット"]
    gap: 14
  - panel: P1
    sub: PLR(Gi0/0/0/1 が落ちている間)
    items:
      - say: ["[[=24004]] [[IP → 172.16.2.1]] _PE1 から、いつもどおり"]
      - ref: 3
        head: "**ラベル 24004 を転送する**"
        match:
          - ["Gi0/0/0/1:24000", false, "インターフェイスが落ちている"]
          - ["tt102:24000", true, "当たる → `Active`"]
        then: ["→ 24004 を、P2 の期待する 24000 にスワップ", "→ tunnel-te102 のラベル 19 をプッシュ"]
  - {wire: "[[!19]] [[=24000]] [[IP → 172.16.2.1]] _P1 → P3"}
  - {node: P3, say: ["~バックアップ トンネルしか知らない。19 を 20 にスワップ"]}
  - {wire: "[[!20]] [[=24000]] [[IP → 172.16.2.1]] _P3 → P4"}
  - {node: P4, say: ["~バックアップの P2 の 1 つ手前なので、一番上を外す"]}
  - {wire: "[[=24000]] [[IP → 172.16.2.1]] _P4 → P2。別のインターフェイスから"}
  - {node: P2, say: ["~MP。期待どおりのラベルなので、いつもどおり外す"]}
  - {wire: "[[IP → 172.16.2.1]] _P2 → PE2"}
  - {node: PE2, say: ["~CE2 へ"]}
  - aside: "PE1 が PLR の時(④⑤: P1 自身が落ちる)"
    say: ["~PE1 は P1 のラベルの代わりに P2 のラベルを付け、上に tunnel-te104 のラベルを積む", "~P2 のラベルは RRO から知る(2.5 節)"]
  - aside: "③ が無いと"
    say: ["~tunnel-te102 は張れていても何にも結び付かない → LSP は保護されない", "~PE1 が新しい LSP を張るまで、パケットは失われる"]
:::

PE1 では、トンネルで保護を求めます。`fast-reroute` だけならローカル保護の要望で、`protect node` がノード保護の要望を足します。

:::config fold PE1 — 保護するトンネルで、ノード保護つきの FRR を求める
interface tunnel-te1              ## ① 保護するトンネル
 fast-reroute protect node        ## ① ローカル保護とノード保護を求める
!
:::

P1 には、リンクを迂回する明示経路と、その上のバックアップ トンネルと、それを保護するインターフェイスに結び付ける行を
入れます。バックアップには `signalled-bandwidth` が無いので、帯域を予約しません。

:::config fold P1 — P2 へのリンクを、P3 と P4 を通るバックアップで守る
explicit-path name BK-NHOP-P2                          ## ② リンクを迂回する道
 index 10 next-address strict ipv4 unicast 10.0.35.5   ## P3
 index 20 next-address strict ipv4 unicast 10.0.56.6   ## P4
 index 30 next-address strict ipv4 unicast 10.0.46.4   ## P2 の P4 向けのインターフェイス
!
interface tunnel-te102                                 ## ② バックアップ トンネル
 ipv4 unnumbered Loopback0
 destination 10.255.0.4                                ## LSP のネクスト ホップの P2 で終わる(NHOP)
 path-option 10 explicit name BK-NHOP-P2               ## 上の道を通る
!
mpls traffic-eng
 interface GigabitEthernet0/0/0/1                      ## ③ 保護するインターフェイス。LSP はここから出る
  backup-path tunnel-te 102                            ## ③ ここが落ちたら tunnel-te102 を使う
 !
!
:::

PE1 にも同じ 3 つを入れますが、バックアップの終点は P1 の先の P2 です。

:::config fold PE1 — ノード P1 を、P3 と P4 を通るバックアップで守る
explicit-path name BK-NNHOP-P2                         ## ④ P1 を迂回する道
 index 10 next-address strict ipv4 unicast 10.0.15.5   ## P3
 index 20 next-address strict ipv4 unicast 10.0.56.6   ## P4
 index 30 next-address strict ipv4 unicast 10.0.46.4   ## P2 の P4 向けのインターフェイス
!
interface tunnel-te104                                 ## ④ バックアップ トンネル
 ipv4 unnumbered Loopback0
 destination 10.255.0.4                                ## LSP のネクスト ネクスト ホップの P2 で終わる(NNHOP)
 path-option 10 explicit name BK-NNHOP-P2              ## 上の道を通る
!
mpls traffic-eng
 interface GigabitEthernet0/0/0/0                      ## ⑤ 保護するインターフェイス(P1 向け)
  backup-path tunnel-te 104                            ## ⑤ ここか P1 が落ちたら tunnel-te104 を使う
 !
!
:::

PE1 から P1 へのリンクだけを守るなら、バックアップの終点を P1 にします。形は同じで、変わるのは終点と道だけです。

:::config fold PE1 — P1 へのリンクだけを守る
explicit-path name BK-NHOP-P1                          ## リンクを迂回する道
 index 10 next-address strict ipv4 unicast 10.0.15.5   ## P3
 index 20 next-address strict ipv4 unicast 10.0.35.3   ## P1 の P3 向けのインターフェイス
!
interface tunnel-te101                                 ## バックアップ トンネル
 ipv4 unnumbered Loopback0
 destination 10.255.0.3                                ## LSP のネクスト ホップの P1 で終わる(NHOP)
 path-option 10 explicit name BK-NHOP-P1
!
mpls traffic-eng
 interface GigabitEthernet0/0/0/0
  backup-path tunnel-te 101                            ## tunnel-te104 の代わりに
 !
!
:::

:::drill xr-m15-8 xr-m15-9

### 3.2 IOS XE の場合

IOS XE にも同じ 3 つの部品があり、名前が違います。例は、LSP が PE1 → P3 → P4 → PE2 を通る時の P3 です。P3 が PLR で、
P4 へのリンクを、P1 と P2 を通るバックアップで守ります。

:::config P3(IOS XE)— P4 へのリンクを、P1 と P2 を通るバックアップで守る
ip explicit-path name BK-NHOP-P4 enable       ## リンクを迂回する道
 next-address 10.0.35.3                       ## P1
 next-address 10.0.34.4                       ## P2
 next-address 10.0.46.6                       ## P4 の P2 向けのインターフェイス
!
interface Tunnel103                           ## バックアップ トンネル
 ip unnumbered Loopback0
 tunnel mode mpls traffic-eng
 tunnel destination 10.255.0.6                ## LSP のネクスト ホップの P4 で終わる(NHOP)
 tunnel mpls traffic-eng path-option 10 explicit name BK-NHOP-P4
!
interface Ethernet0/2                         ## 保護するインターフェイス
 mpls traffic-eng backup-path Tunnel103       ## ここが落ちたら Tunnel103 を使う
!
:::

| 何をするか | IOS XR | IOS XE |
|---|---|---|
| トンネルで FRR を求める | `fast-reroute` | `tunnel mpls traffic-eng fast-reroute` |
| ノード保護も求める | `fast-reroute protect node` | `tunnel mpls traffic-eng fast-reroute node-protect` |
| バックアップ トンネル | `interface tunnel-te<n>` | `interface Tunnel<n>` と `tunnel mode mpls traffic-eng` |
| 保護するインターフェイスに結び付ける | `mpls traffic-eng` → `interface <IF>` → `backup-path tunnel-te <n>` | `interface <IF>` → `mpls traffic-eng backup-path Tunnel<n>` |
| 状態を見る | `show mpls traffic-eng fast-reroute database` | `show mpls traffic-eng fast-reroute database` |

データベースの中身は同じで、並びが違い、状態は小文字です。

```console
P3#show mpls traffic-eng fast-reroute database
P2P Headend FRR information:
Protected tunnel               In-label Out intf/label   FRR intf/label   Status
---------------------------    -------- --------------   --------------   ------

P2P LSP midpoint frr information:
LSP identifier                 In-label Out intf/label   FRR intf/label   Status
---------------------------    -------- --------------   --------------   ------
10.255.0.1 1 [30]              20       Et0/2:16         Tu103:16         ready 
...
```

### 3.3 出力の読み方

**`show mpls traffic-eng fast-reroute database`**: 保護する LSP ごとに 1 行です。列は左から、LSP の識別子(送信元、トンネル
ID、`[LSP ID]`)、`In-label`、`Out Intf : Label`、`FRR Intf : Label`、`Status` です。次の 2 つは P1 の同じ LSP の、故障の前と
故障中です。

```console
RP/0/RP0/CPU0:P1#show mpls traffic-eng fast-reroute database
...
10.255.0.1 1 [34]                24004    Gi0/0/0/1:24000    tt102:24000        Ready  
RP/0/RP0/CPU0:P1#show mpls traffic-eng fast-reroute database
...
10.255.0.1 1 [34]                24004    tt102:24000                           Active 
```

- `Ready`: バックアップは用意できていて、まだ使っていない。`FRR Intf : Label` が切り替え先で、tunnel-te102 へ入れ、その下に
  24000 を残す。
- `Active`: パケットはバックアップの上にある。物理インターフェイスが行から消え、`tt102:24000` が `Out Intf : Label` の列へ移る。

**`show mpls traffic-eng tunnels protection`**: 同じ事実を LSP ごとに、より詳しく出します。前半は NNHOP のバックアップを持つ
PE1、後半は NHOP のバックアップを持つ P1 です。上の出力とは別の時点のものなので、ラベルの番号が違います。

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels protection
PE1_t1 Tunnel Id: 1 
  LSP Head, Admin: up, Oper: up
  Src: 10.255.0.1, Dest: 10.255.0.2, Instance: 31
  Fast Reroute Protection: Requested
    Outbound: FRR Ready
     Backup tunnel-te104 to LSP nnhop
      tunnel-te104: out i/f: GigabitEthernet0/0/0/1
     LSP signalling info:
      Original: out i/f: GigabitEthernet0/0/0/0, label:  24000, nhop: 10.0.13.3
      With FRR: out i/f: tunnel-te104, label:  24004
     LSP bw: 10000 kbps, Backup level: any-class unlimited, type: CT0 
...
RP/0/RP0/CPU0:P1#show mpls traffic-eng tunnels protection
PE1_t1 Tunnel Id: 1 
  LSP Midpoint, signaled, connection up
  Src: 10.255.0.1, Dest: 10.255.0.2, Instance: 26
  Fast Reroute Protection: Requested
    Inbound: FRR Inactive
     LSP signalling info:
      Original: in i/f: GigabitEthernet0/0/0/0, label:  24004, phop: 10.0.13.1
    Outbound: FRR Ready
     Backup tunnel-te102 to LSP nhop
      tunnel-te102: out i/f: GigabitEthernet0/0/0/2
     LSP signalling info:
      Original: out i/f: GigabitEthernet0/0/0/1, label:  24004, nhop: 10.0.34.4
      With FRR: out i/f: tunnel-te102, label:  24004
     LSP bw: 10000 kbps, Backup level: any-class unlimited, type: CT0 
...
```

- `Fast Reroute Protection: Requested`: ヘッドエンドが FRR を求めている。`None` なら求めていない。
- `Outbound: FRR Ready`: このルータはこの LSP の PLR で、バックアップが用意できている。
- `Backup tunnel-te104 to LSP nnhop`: どのバックアップか、その種類(`nhop` か `nnhop`)。
- `Original` と `With FRR`: 故障がない時のラベルと、バックアップの下に残すラベル。`nnhop` では `With FRR` が P2 のラベルなので
  値が違い、`nhop` では同じ。P1 の受信ラベルと送信ラベルも、たまたま同じ 24004 だが、割り当てたルータは別。
- `Backup level: any-class unlimited`: `backup-bw` を設定しない時の既定で、どのクラス タイプでも、帯域の上限なし、の意味。
  予約ではなく、このバックアップは何も予約していない。

**故障中の traceroute**: データベースはバックアップが `Active` だと言い、CE1 からの traceroute は、パケットが実際にそこを
通ることを見せます。各ホップには、そのルータが受け取った時のラベルが、一番上から順に出ます。1 回目が故障の前、2 回目が故障中です。

```console
CE1#traceroute 172.16.2.1 source 172.16.1.1 probe 1 timeout 1
...
  1 172.16.1.254 2 msec
  2 10.0.13.3 [MPLS: Label 24004 Exp 0] 3 msec
  3 10.0.34.4 [MPLS: Label 24000 Exp 0] 3 msec
  4 10.0.24.2 3 msec
  5 172.16.2.1 3 msec
CE1#traceroute 172.16.2.1 source 172.16.1.1 probe 1 timeout 1
...
  1 172.16.1.254 2 msec
  2 10.0.13.3 [MPLS: Label 24004 Exp 0] 3 msec
  3 10.0.35.5 [MPLS: Labels 19/24000 Exp 0] 3 msec
  4 10.0.56.6 [MPLS: Labels 20/24000 Exp 0] 3 msec
  5 10.0.46.4 [MPLS: Label 24000 Exp 0] 4 msec
  6 10.0.24.2 3 msec
  7 172.16.2.1 4 msec
```

- ホップ 2 は、どちらも P1 で 24004。PLR より手前は何も変わらない。
- ホップ 3(`10.0.35.5`、P3): `Labels 19/24000` は、P2 の期待するラベルの上に載ったバックアップ トンネルのラベル。
- ホップ 4(`10.0.56.6`、P4): `Labels 20/24000`。P3 は一番上だけをスワップした。
- ホップ 5(`10.0.46.4`、P2 の P4 向けのインターフェイス): `Label 24000`。P4 が一番上を外し、P2 は故障の前と同じラベルを受け取った。

| コマンド | 何を見るか |
|---|---|
| `show mpls traffic-eng fast-reroute database` | `Ready` か `Active` か、通常とバックアップのラベル |
| `show mpls traffic-eng tunnels protection` | FRR を求めているか、どのバックアップか、`nhop` か `nnhop` か、`Original` と `With FRR` |
| `show mpls traffic-eng tunnels <n> detail` | ヘッドエンドで: `Protection Desired`、`Last Signalled Error` の PathErr |
| 故障中の CE1 からの `traceroute` | バックアップの道での 2 枚のラベル スタック |

### 3.4 落とし穴

- **守るものを通るバックアップ**: PE1 から P2 への動的な経路は P1 を通る(2.2 節)。バックアップには明示経路を与える。
- **インターフェイスの取り違え**: `backup-path` は PLR の、保護する LSP が出ていくインターフェイスの下に書く。バックアップ
  トンネル自身の出口のインターフェイスに書いても、この LSP には何も効かない。
- **設定が半分だけ**: `fast-reroute` のないトンネルは、バックアップがあっても `Fast Reroute Protection: None`。`fast-reroute`
  があっても、PLR に `backup-path` がなければ使うバックアップがない。
- **`protect node` はバックアップを作らない**: これは要望。バックアップがネクスト ホップで終わっていれば、出力は
  `to LSP nhop` で、次のルータは守られない。
- **`Ready` は試験ではない**: 用意できているという意味にすぎない。実際に通るかは、インターフェイスを落として `Active` と
  traceroute のラベルを見る。
- **このラボでの故障の起こし方**: CML でリンクを止めても、この仮想ルータの IOS XR のインターフェイスは落ちず、FRR は故障に
  気づかない。PLR 自身のインターフェイスを `shutdown` する。

### 3.5 SR の TI-LFA と比べる

[TI-LFA](a2-m10-ti-lfa.html) も同じ困りごとを同じ考え方で解きます。故障の隣のルータが、前もって用意した道へ切り替えます。
違うのは、その道がどこに置かれているかです。

| | RSVP-TE の FRR | SR の TI-LFA |
|---|---|---|
| バックアップの正体 | RSVP でシグナリングしたトンネル | PLR が IGP の情報から計算したラベル スタック |
| 迂回する道の上の状態 | P3 と P4 がバックアップ トンネルの RSVP の状態を持つ | 迂回のための状態はない |
| 設定するもの | PLR ごとに、保護するインターフェイスごとのバックアップ トンネル | インターフェイスごとに、IS-IS の下の 2 行 |
| 守るもの | FRR を求め、合うバックアップがある LSP | IGP の宛先 |
| 迂回の道 | 書いたとおりのバックアップ トンネルの道 | 収束後のパス |

RSVP-TE は、トンネルごとの状態を道の上の全ルータに持たせ、その代わりにバックアップの道を自分で決められます。TI-LFA は
迂回の道に状態を持たせず、道は IGP に任せます。どちらも PLR で切り替わり、どちらも故障を[検出する](a2-m10-ti-lfa.html#s3)までは
切り替わりません。

ラボ **XRT-18** で課題 M15-5 に取り組みます。ラボの初めの状態では、FRR もバックアップ トンネルも、どこにも設定されていません。

<p class="tolab"><a href="/_learn?id=XRT-18&amp;step=m15t5">ワークスペースで課題 M15-5 を開く</a> — <a href="g7-m15-practice-4.html">課題</a></p>

:::note
2.4 節のラベルと、2.5 節・2.6 節・3.2 節・3.3 節の出力は、XRT-18 と同じ名前とアドレスを持つ検証用の盤面で取得しました(PE1 は
IOS XRv 9000 26.1.1、P1・P2・PE2 は IOS XRd 26.1.1、P3・P4・CE1・CE2 は IOS XE 17.15 の IOL)。LSP を張り直すとラベルが変わるので、
出力ごとに番号が違います。
故障は PLR 自身のインターフェイスの `shutdown` で起こしました。CML のリンクの停止では、この仮想機の IOS XR のインターフェイスは
落ちないためです。実際の断線とは検出の仕方が違うので、切り替えの時間は載せていません。
故障中のラベルは、P1(IOS XRd)、PE1(IOS XRv 9000)、P3(IOS XE)が PLR の時に読みました。IOS XE のヘッドエンドのコマンド
(`tunnel mpls traffic-eng fast-reroute node-protect`)は CLI が受け付けましたが、IOS XE のヘッドエンドでの切り替えは試していません。
出典: RFC 4090(facility backup と one-to-one backup、PLR、MP、NHOP と NNHOP、ラベルの記録と RRO、MP のラベル空間、バイパス
トンネル経由の Path、Notify の PathErr、「10s of milliseconds」)。RFC 3209。MPLS Configuration Guide for Cisco ASR 9000 Series
Routers, IOS XR 7.11.x と 26.x の「Implementing MPLS Traffic Engineering」(Facility 方式のみ、バックアップ トンネルの要件、
ヘッドエンドの新しい LSP、パス保護)。MPLS Command Reference for Cisco ASR 9000 Series Routers(`fast-reroute`、`backup-path`、`backup-bw` の既定)。
MPLS Configuration Guide, Cisco IOS XE 17.x の「MPLS Traffic Engineering—Fast Reroute Link and Node Protection」(コマンド、
多対一の保護、RRO、物理の GE と POS での 50 ms)。いずれも 2026 年 11 月に確認。
ほかに道が無い時、LSP は見ていた 104 秒間バックアップに載ったままで通信も通りました(機器の表示は
`Path-invalidation timeout: 10000 msec (default), Action: Tear (default)`)。それより長い時間は測っていません。
文書に記述が無い所: IOS XRd と IOS XRv 9000 のリリース ノートには、FRR の個別の記述がありません。
:::
