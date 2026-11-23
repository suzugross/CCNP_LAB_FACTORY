# M13 — まとめ: 部品と流れ

4 つのページで足した部品を、SRV01 とルータの間の線に戻して見直します。

## 1. 7 本の線

M13 で扱うのは、SRV01 とルータの間の線です。図の矢印は、接続を始める側から待ち受ける側へ向いています。SRV01 は 2 回
出てきます。左はつなぎに行く道具、右は待ち受ける受け手です。矢印の札は、その線を使う課題と、何のための線かです。

```mermaid
flowchart LR
  subgraph IN["SRV01 がかける"]
    c1["ncclient"]
    c2["Python の requests"]
    c3["gnmic"]
    c4["snmpget、snmpwalk"]
  end
  subgraph DEV["ルータ"]
    s1["XR01: NETCONF<br/>SSH、TCP 830"]
    s2["PE2: RESTCONF<br/>HTTPS、TCP 443"]
    s3["XR01: gNMI<br/>TLS、TCP 57400"]
    s4["XR01: SNMP エージェント<br/>UDP 161"]
    o1["XR01: テレメトリの<br/>ダイヤルアウト"]
    o2["PE2: フロー<br/>エクスポータ"]
    o3["XR01: SNMP トラップ"]
  end
  subgraph OUT["SRV01 が待ち受ける"]
    r1["telegraf<br/>TLS、TCP 57500"]
    r2["nfcapd<br/>UDP 4739"]
    r3["snmptrapd<br/>UDP 162"]
  end
  c1 -->|"M13-1 設定を変える"| s1
  c2 -->|"M13-2 設定を変える"| s2
  c3 -->|"M13-3 状態を読む"| s3
  c4 -->|"M13-6 状態を読む"| s4
  c4 ~~~ o1
  c4 ~~~ o2
  c4 ~~~ o3
  o1 -->|"M13-4 状態を送る"| r1
  o2 -->|"M13-5 フローを送る"| r2
  o3 -->|"M13-6 イベントを知らせる"| r3
```

| 線(課題) | かける側 → 待ち受ける側 | 何のため | 鍵 |
|---|---|---|---|
| NETCONF(M13-1) | SRV01(ncclient)→ XR01 の TCP 830 | 設定を変える | SSH |
| RESTCONF(M13-2) | SRV01(Python の requests)→ PE2 の TCP 443 | 設定を変える | TLS(HTTPS) |
| gNMI(M13-3) | SRV01(gnmic)→ XR01 の TCP 57400 | 状態を読む | TLS(相互 TLS も) |
| SNMP ポーリング(M13-6) | SRV01(snmpget・snmpwalk)→ XR01 の UDP 161 | 状態を読む | なし(v2c) |
| テレメトリのダイヤルアウト(M13-4) | XR01 → SRV01 の TCP 57500(telegraf) | 状態を送る | TLS |
| フロー エクスポート(M13-5) | PE2 → SRV01 の UDP 4739(nfcapd) | 流れを数える | なし |
| SNMP トラップ(M13-6) | XR01 → SRV01 の UDP 162(snmptrapd) | 出来事を知らせる | SNMPv3 の認証と暗号化 |

どの線でも、見るところは 3 つです。どちらがかけるか(2.1 節)、何のための線か(2.2 節)、鍵をかけるか(2.3 節)です。YANG・XML・JSON・GPB は、線の上を流れる中身の書き方です(ページ「モデルで設定する」の 2.1 節)。YANG が帳票の様式、XML・JSON・GPB がその帳票の書き方です。線が 7 本あっても、問いは 3 つのままです。

## 2. 3 つの問い

### 2.1 どちらがかけるか: ダイヤルインとダイヤルアウト、ポーリングとプッシュ

2 つの問いがよく混ざります。1 つ目は**接続を開くのはどちらか**です。ダイヤルインでは、NMS がルータの待ち受けるポートへ
つなぎます。ダイヤルアウトでは、ルータが NMS の待ち受けるポートへつなぐか、UDP ならただ送ります。
2 つ目は**データが流れる時を決めるのはどちらか**です。ポーリングでは NMS が毎回問い合わせ、プッシュではルータが
時間ごとに、または値が変わったときに送ります。

| | ポーリング: NMS が毎回問い合わせる | プッシュ: ルータが自分から送る |
|---|---|---|
| **ダイヤルイン**: NMS が接続を開く | SNMP の get と walk、NETCONF の `<get>`、RESTCONF の GET、gNMI の Get、ONCE か POLL の Subscribe | STREAM の gNMI Subscribe(n 秒ごとの SAMPLE か、ON_CHANGE) |
| **ダイヤルアウト**: ルータが開く、またはただ送る | — | テレメトリのダイヤルアウト、IPFIX のエクスポート、SNMP トラップ、syslog |

向きが違うと、仕事を置く場所が変わります。ダイヤルインでは、ルータの設定は小さく、待ち受けを開いて、誰が使ってよいかを
決めるだけです。何をどれだけの頻度で読むかは、NMS が送る要求のほうに入っています。ダイヤルアウトでは、ルータの設定が
すべてを持ちます。何を送るか、どれだけの頻度で、どのアドレスとポートへ、どのエンコードで、どのプロトコルで。ルータは
自分で接続を保ち、コレクタがいなければやり直します。ダイヤルアウトの送り手の設定が、何を送るか、どこへどう送るか、その 2 つを
結ぶもの、のブロックに分かれるのはこのためです(5.3 節)。

向きは、どちらの側がポートを開けておくかも決めます。ダイヤルインではルータが待ち受けます。XR01 は TCP 830 と 57400 と
UDP 161、PE2 は TCP 443 です。ダイヤルアウトでは NMS が待ち受けます。SRV01 は TCP 57500、UDP 4739、UDP 162 です。途中の
アクセス リストやファイアウォールは、接続が開かれる向きに通す必要があります。

### 2.2 何のための線か: 4 つの仕事

線の目的は、設定する・状態を見る・流れを数える・出来事を知る、の 4 つの仕事のどれかです。表の「道」はその仕事に使える方式で、右の列は、この盤面でそれを受け持つ
線です。

| 仕事 | 道 | この盤面では |
|---|---|---|
| 設定する | SSH の上の CLI、NETCONF、RESTCONF、gNMI の Set | XR01: NETCONF(M13-1)。PE2: RESTCONF(M13-2) |
| 状態を見る | SNMP ポーリング、NETCONF と RESTCONF での読み取り、gNMI の Get と Subscribe、テレメトリのダイヤルアウト | XR01: gNMI(M13-3)、テレメトリのダイヤルアウト(M13-4)、SNMPv2c(M13-6) |
| 流れを数える | NetFlow v9、IPFIX | PE2: IPFIX(M13-5) |
| 出来事を知る | SNMP トラップとインフォーム、syslog | XR01: SNMPv3 トラップ(M13-6) |

IOS XR では、設定するどの道も、同じ場所に行き着きます。コミットです(M1)。NETCONF や gNMI での変更も、CLI での変更と同じく
確かめられてコミットされ、どの道から来たかはコミット履歴に残ります(5.4 節)。

### 2.3 鍵をかけるか: SSH、TLS、なし

線を守るものは、線によって違います。NETCONF は SSH、RESTCONF・gNMI・テレメトリのダイヤルアウトは TLS です。SNMPv2c
ポーリングとフロー エクスポートは何もかけず、SNMPv3 は自分で認証と暗号化を持ちます。

TLS では、待ち受ける側(サーバ)が証明書を見せ、つないだ側(クライアント)がそれを確かめます。相互 TLS では、クライアントも証明書を見せ、サーバが確かめます(ページ「証明書と TLS を土台から」の 2.6 節)。

決まりは 2 つです。TLS サーバとクライアントは、どちらがかけたかで決まります。CA 証明書を持つのは、確かめる側です。そのため同じ XR01 が、gNMI ではサーバ(証明書を見せる側。相互 TLS では、クライアントを確かめる側も兼ねる)になり、テレメトリのダイヤルアウトではクライアント(コレクタの証明書を確かめる側)になります。

gNMI の仕様は TLS を必須とし、暗号化しないセッションへの切り替えを禁じています。IOS XR は、gRPC サーバで `no-tls` も受け付けます。XR01 が自分の証明書と信頼する CA をどこに置き、どう変えるかは、ページ「状態を流す」の 3.2 節にあります。

### 2.4 1 つの値を、いくつもの線で

1 つの値が、いくつもの線で SRV01 に届きます。コア リンクである XR01 の GigabitEthernet0/0/0/0 の、受信した
バイト数で見てみます。

| 道 | 値の呼び方 | 始める側・書き方・ポート |
|---|---|---|
| CLI | `show interfaces GigabitEthernet0/0/0/0` の `… packets input, … bytes` の行 | 人が SSH で。人が読むテキスト。TCP 22 |
| SNMP | IF-MIB の `ifHCInOctets`: `1.3.6.1.2.1.31.1.1.1.6.<ifIndex>` | SRV01 が問い合わせる。BER。UDP 161 |
| NETCONF | OpenConfig の `interfaces` のツリーへの `<get>`: `…/state/counters/in-octets` | SRV01 が問い合わせる。XML。TCP 830 |
| gNMI | `/interfaces/interface[name=…]/state/counters/in-octets`。1 回読む(Get)か、送り続けてもらう(Subscribe) | SRV01 が開く。JSON_IETF。TCP 57400 |
| テレメトリのダイヤルアウト | 同じ種類の YANG パスを、XR01 の設定にセンサー パスとして書く | XR01 が開いて送る。GPB。SRV01 の TCP 57500 |
| IPFIX | このカウンタではない。CE1 から PE2 に入る、フローごとのバイト数 | PE2 が送る。IPFIX のレコード。SRV01 の UDP 4739 |

SNMP はインターフェイスを番号(ifIndex)で呼ぶので、先にその番号を調べる必要があります(`ifDescr`、
`1.3.6.1.2.1.2.2.1.2`)。YANG はキー、つまり名前で呼びます。gNMI のパスの `…` には `GigabitEthernet0/0/0/0` が入ります。

### 2.5 押さえどころ

- 線は 7 本。どの線でも見るのは 3 つ。どちらがかけるか、何のための線か、鍵をかけるか。
- 接続を開くのはどちらか(ダイヤルイン・ダイヤルアウト)と、データが流れる時を決めるのはどちらか(ポーリング・プッシュ)は
  別の問い。ダイヤルアウトでは、サブスクリプションのすべてがルータの設定にある。
- 仕事は 4 つ。設定する、状態を見る、流れを数える、出来事を知る。IOS XR では、設定するどの道も同じコミットに行き着く。
- TLS サーバは待ち受ける側。CA 証明書を持つのは確かめる側。同じ XR01 が、線によってサーバにもクライアントにもなる。
- 層は 3 つ。モデルはデータが何か(YANG か MIB)、エンコードはどう書くか(XML・JSON・GPB・BER)、プロトコルはどう運ぶか
  (NETCONF・RESTCONF・gNMI・ダイヤルアウト・SNMP)。1 つのモデルを、いくつもの道で運べる。
- インターフェイスのカウンタは量を、フロー レコードは誰が誰と話したかを示す。

## 3. 用語と部品

チェーン店がほぼ同じ仕組みなので、右の列でたとえます。NMS が本部、ルータが店舗です。

| 用語 | 何か | チェーン店なら |
|---|---|---|
| NMS | ルータを設定し、監視するサーバ。この盤面では SRV01 | 本部 |
| データ モデル(YANG) | データの定義。名前、型、入れ子の形、設定できるものと読むだけのもの | 報告用の印刷された用紙。どんな欄があり、それぞれに何を書くか |
| ネイティブ、ユニファイド モデル、OpenConfig | XR 独自のモデル、XR の CLI と同じ形に並べたモデル、ベンダーの間で共通のモデル | 会社の古い用紙、店舗の帳簿と同じ並びの新しい用紙、業界団体の共通の用紙 |
| エンコード(XML・JSON・GPB) | データをバイトの並びとしてどう書くか | 用紙を言葉で書き込むか、短い符号で書き込むか |
| プロトコル(NETCONF・RESTCONF・gNMI・SNMP) | 一方が出せる要求と、それを運ぶセッション | 配送の業者と、頼める仕事 |
| トランスポート(SSH・HTTPS・HTTP/2 の上の gRPC・UDP) | その下の接続と、それが与える守り | 配送の車と、鍵がかかるかどうか |
| MIB、OID | SNMP 独自のモデル。番号で名付けたオブジェクトのツリー | 欄に名前でなく番号が振ってある古い用紙 |
| ポーリング | NMS が、欲しいときに毎回値を問い合わせる | 本部が電話で「今日の売上は?」と聞く |
| プッシュ(テレメトリ) | ルータが、時間ごとに、または値が変わったときに送る | 店舗が、聞かれなくても 1 時間ごとに数字を送る |
| ダイヤルイン、ダイヤルアウト | 接続を開くのが NMS か、ルータか | どちらが電話をかけるか |
| トラップ | 何かが起きたときに、ルータがすぐ送る知らせ | シャッターが壊れたら、店舗から電話がある |
| フロー レコード(NetFlow・IPFIX) | 会話ごとに 1 行。誰が、誰へ、どのポートで、どれだけ | レシート。インターフェイスのカウンタはレジの合計 |
| 証明書、CA | 名前を署名付きで述べたもの。それに署名する機関 | 身分証と、身分証を発行する役所 |
| TLS、相互 TLS | クライアントがサーバの証明書を確かめる。相互 TLS では、サーバもクライアントの証明書を確かめる | 配達員の身分証を確かめる。互いに確かめ合う |

## 4. 取り違えやすい点

- **YANG はプロトコルではなく、NETCONF はデータの書式ではない。** 層は 3 つです。モデルはデータが何か、エンコードはどう書くか、プロトコルはどう運ぶかを決めます(ページ「モデルで設定する」の 2.1 節)。
- **gRPC、gNMI、テレメトリは別々の言葉。** gRPC は、プログラムどうしが HTTP/2 の上で呼び合うための汎用の仕組みで、メッセージは protobuf で書きます。gNMI は gRPC の上に定義されたサービスの 1 つで、呼び出しは Capabilities・Get・Set・Subscribe の 4 つです。モデル駆動型テレメトリは、ルータが状態を時間ごとに、または変化のたびに送ることです。gNMI の Subscribe(ダイヤルイン)でも、ルータがコレクタへつなぐ形(ダイヤルアウト)でも行えます。ダイヤルアウトは gRPC、ただの TCP、UDP のどれかに乗ります。XR01 では、これらを別々の場所で設定します。`grpc` の設定は、gNMI に答えるサーバ(ダイヤルイン)です。ダイヤルアウトは `telemetry model-driven` の下で、宛先・ポート・プロトコルを自分で持って設定します。
- **カウンタとフロー レコードは別のもの。** インターフェイスのカウンタは、インターフェイスごとに 1 つの数です。パケットとバイトがどれだけ通ったか。量はわかっても、誰かはわかりません。フロー レコードは、会話ごとに 1 行です。送信元と宛先のアドレス、プロトコルとポート、入ってきたインターフェイス、パケット数とバイト数。誰が誰と、どれだけ話したかがわかります(実際のレコードは、ページ「フローを数え、問い合わせる」の 2.1 節)。
- **エンコードはルータが対応するものに**: XR01 の gNMI が対応するのは JSON_IETF だけです(Capabilities の答えの
  `supported encodings`)。JSON を求める Get は `unsupported get-request encoding: JSON` で断られます。
- **TLS の相手には TLS で。名前はクライアントが確かめる**: TLS を使わない gNMI のクライアントには
  `error reading server preface: EOF` しか返りません。10.0.50.1 へつないで名前を確かめるクライアントは、XR01 の証明書に
  `ems.cisco.com` しか見つけられず、`doesn't contain any IP SANs` で止まります(ページ「状態を流す」)。
- **どの道も 1 つの設定を変える**: NETCONF セッションが確認つきコミットを握っている間、CLI でのコミットは
  `Another configuration session had a lock on the running configuration` で失敗します。
- **NETCONF は CLI より多く書けることがある**: Programmability Configuration Guide は、NETCONF でのアクセスは既定で書き込みの
  権限を与え、CLI では読み取りだけのユーザでもそうなる、と注意しています。NETCONF に届く人を絞ってください。
- **待ち受けは要る所でだけ開く**: NETCONF は `ssh server netconf vrf` に書いた VRF でだけ答えます。ほかのサービスも、答える
  場所を MPP とアクセス リストで絞ります(ページ「管理プレーンの保護」の 2 節)。

## 5. 部品ごとの設定の場所

### 5.1 仕事ごとの設定の場所

| 仕事 | XR01(IOS XR) | PE2(IOS XE) | SRV01(道具) |
|---|---|---|---|
| NETCONF | `ssh server netconf vrf …`、`netconf-yang agent` → `ssh` | —(この盤面では使わない) | ncclient(Python) |
| RESTCONF | —(XRd と XRv 9000 には無い) | `ip http secure-server`、`restconf`、権限 15 のローカル ユーザ | Python の requests、curl |
| gNMI(ダイヤルイン) | `grpc`: `port`、`address-family`、TLS か `no-tls`、`tls-mutual` | — | gnmic |
| テレメトリのダイヤルアウト | `telemetry model-driven`: `sensor-group`、`destination-group`、`subscription` | — | telegraf |
| フロー レコード | —(`flow exporter-map`・`flow monitor-map`・`sampler-map` はハードウェアの機種にあり、XRd と XRv 9000 には無い) | `flow record`、`flow exporter`、`flow monitor`。インターフェイスに `ip flow monitor … input` | nfcapd、nfdump |
| SNMP ポーリング | `snmp-server community`、`view`、`group`、`user` | — | snmpget、snmpwalk |
| SNMP トラップ | `snmp-server host`、`snmp-server traps …` | — | snmptrapd |

### 5.2 NMS が始める道: ルータは待ち受けるだけ

ダイヤルインでのルータの側は、待ち受けと、誰が使ってよいかの決まりです。例では、XR01 で NETCONF サーバと gRPC サーバを開きます。
課題 M13-1 と M13-3 の始めの部分と同じ形なので、折りたたんであります。

:::config fold XR01 — NMS からの NETCONF と gNMI を受け付ける
ssh server netconf vrf default                ## NETCONF は SSH サーバに乗る。この VRF(グローバル テーブル)で答える
netconf-yang agent
 ssh                                          ## NETCONF エージェント。SSH で TCP 830(既定のポート)に来る
!
grpc                                          ## gNMI に答える gRPC サーバ。no-tls を書かなければ TLS が有効
 port 57400                                   ## 既定は 57400(57344〜57999 を使える)
 address-family ipv4                          ## IPv4 で待ち受ける
!
:::

PE2 には、Web サーバと、その上の RESTCONF のサービスと、設定を変えてよいアカウントが要ります。例のアカウントは課題 M13-2 の
ものではありませんが、形が同じなので折りたたんであります。

:::config fold PE2(IOS XE)— NMS からの RESTCONF を受け付ける
username nms-ops privilege 15 secret Ops-Pass-15   ## ローカル アカウント。権限 1 だと RESTCONF は 403(access denied)を返す
no ip http server                                  ## 平文の HTTP は閉じたまま
ip http secure-server                              ## RESTCONF が乗る HTTPS サーバ(TCP 443)
restconf                                           ## RESTCONF のサービス。答え始めるのは約 1 分後
:::

この例のどこにも、NMS が何を読み、何を変えるかは書いてありません。それは要求のほうにあります。NETCONF の `<edit-config>` の
XML、RESTCONF の要求の URL と本文、gNMI の Get のパスです。

### 5.3 ルータが始める道: サブスクリプションのすべてをルータが持つ

ダイヤルアウトでは、ルータの設定が、何を送るか、どこへどう送るかを述べ、その 2 つを結びます。この盤面の 3 つの送り手は
どれもその形で、部品は名前で互いを参照します。

| 送り手 | 何を送るか | どこへ、どう送るか | 2 つを結んで動かすもの |
|---|---|---|---|
| テレメトリのダイヤルアウト(XR01) | `sensor-group`: センサー パス(YANG パス) | `destination-group`: アドレス、ポート、エンコード、プロトコル、TLS | `subscription`: センサー グループと間隔、宛先グループ、送信元インターフェイス |
| フロー エクスポート(PE2) | `flow record`: `match`(フローを分ける項目)と `collect`(数えるもの) | `flow exporter`: 宛先、送信元、UDP ポート、NetFlow v9 か IPFIX | `flow monitor`: レコード、エクスポータ、キャッシュのタイマー。それをインターフェイスと向きに `ip flow monitor` で当てる |
| SNMP トラップ(XR01) | `snmp-server traps …`: どの出来事か | `snmp-server host`: アドレス、バージョン、ユーザ | `snmp-server user`・`group`・`view`: トラップを送るときの SNMPv3 のセキュリティ |

それぞれの送り手を部品ごとにどう組むかは、テレメトリはページ「状態を流す」で、フロー エクスポートとトラップはページ
「フローを数え、問い合わせる」で扱います。

### 5.4 出力の読み方: どの道で設定が変わったか

IOS XR のコミット履歴は、変更がどう入ってきたかを示します。`Line` が道、`Client` がクライアントの種類です。

```console
RP/0/RP0/CPU0:XR01#show configuration commit list 4
SNo. Label/ID              User      Line                Client      Time Stamp
~~~~ ~~~~~~~~              ~~~~      ~~~~                ~~~~~~      ~~~~~~~~~~
1    1000000007            SUZUKI    rollback            Rollback    Tue Nov 10 13:03:11 2026
2    1000000006            SUZUKI    netconf             YANG Frame  Tue Nov 10 13:03:07 2026
3    1000000005            SUZUKI    netconf             YANG Frame  Tue Nov 10 13:02:42 2026
4    1000000004            SUZUKI    vty0:node0_RP0_CPU  CLI         Tue Nov 10 13:02:19 2026
```

- `vty…` と `CLI`: CLI で打ち込んだ変更。
- `netconf` と `YANG Frame`: NETCONF で送った変更。gNMI の Set で送った変更は `ems`(gRPC サーバのプロセス)と `YANG Frame`
  になる。
- `rollback` と `Rollback`: XR01 が自分で変更を取り消した。2 番は NETCONF で送った確認つきコミット(confirmed commit)で、
  確認されないままセッションが閉じ、その 4 秒後に XR01 が取り消した。

道が開いているかどうかは、両端で読めます。

| 道 | ルータで | SRV01 で |
|---|---|---|
| NETCONF | `show netconf-yang clients`、`show netconf-yang statistics` | NETCONF セッションの hello(ncclient) |
| RESTCONF(PE2) | `show platform software yang-management process`(`nginx` と `confd` が Running) | 要求の HTTP ステータス コード |
| gNMI | `show grpc` | `gnmic … capabilities` |
| テレメトリのダイヤルアウト | `show telemetry model-driven subscription`、`show telemetry model-driven destination` | コレクタのファイル |
| フロー エクスポート(PE2) | `show flow exporter`、`show flow monitor … cache` | `nfdump` |
| SNMP | `show snmp` | `snmpget`、トラップの受け手のログ |

`show grpc` は、gRPC サーバが TLS を使っているか、どの証明書を使うかを示します。

```console
RP/0/RP0/CPU0:XR01#show grpc | include "TLS|Certificate"
TLS                                     : enabled
TLS mutual                              : disabled
Certificate Authentication              : disabled
Certificate common name                 : ems.cisco.com
...
```

## 6. ページとブループリント

この単元は、CCNP Service Provider のブループリントの 5.0(自動化とアシュアランス)にあたります。ラボで設定するのは、5.7 の gRPC と gNMI(ダイヤルイン/ダイヤルアウト、TCP、TLS と mTLS の証明書)、5.8 の NetFlow と IPFIX、5.9 の NETCONF と RESTCONF、5.10 の SNMP v2c と v3 の 4 つです。5.1 のプログラマブルな API、5.2 の REST API で機器を設定する外部スクリプトの読み方、5.4 の YANG もページの中で説明します。5.3(NSO)、5.5(Ansible と Terraform)、5.6(セキュア ZTP)は付録で扱い、付録では 5.1 と 5.4 も掘り下げます。

| ページ | 中身 | 課題 |
|---|---|---|
| モデルで設定する: YANG・NETCONF・RESTCONF | データ モデルで何が嬉しいか、IOS XR の YANG モデルの種類、NETCONF の candidate と commit、IOS XE の RESTCONF、スクリプトの読み方 | M13-1、M13-2 |
| 証明書と TLS を土台から | 鍵ペア・署名・証明書・CA、TLS で確かめる 4 つ、相互 TLS と線ごとの役 | — |
| 状態を流す: gNMI・テレメトリ・TLS | gNMI で状態を読む、ルータが自分から状態を送る(ダイヤルアウト)、証明書と相互 TLS | M13-3、M13-4 |
| フローを数え、問い合わせる: NetFlow/IPFIX と SNMP | フロー レコードとそのエクスポート、SNMPv2c と v3、トラップ | M13-5、M13-6 |
| 付録 | プログラマブルなインタフェースの比較、YANG の掘り下げ、NSO、Ansible と Terraform、セキュア ZTP | — |

課題は 6 つで、ラボ **XRT-15** にあり、「モデルで設定する」「状態を流す」「フローを数え、問い合わせる」の 3 つのページの後に、
2 つずつ取り組みます。作業の多くは SRV01 の上で
行います。ワークスペースのコンソールから、ラボのアカウントでログインしてください。

<p class="tolab"><a href="/_learn?id=XRT-15">ワークスペースでラボ XRT-15 を開く</a></p>

:::note
このページの出力は、IOS XRd 26.1.1(XRT-15 の XR01)と Catalyst 8000V の IOS XE 17.15.1a(PE2)、Ubuntu 24.04 の gnmic 0.49.1・
ncclient・telegraf 1.32.3・nfdump(SRV01)で取得しました。PoC の盤面では、IOS XRv 9000 26.1.1 と IOS XRd 26.1.1 は NETCONF・
gNMI・テレメトリ・SNMP で同じように動き、どちらにも RESTCONF と NetFlow はありませんでした。出典: RFC 3535(2.1 節・2.4 節・
5 節)、RFC 6241、RFC 6242、RFC 7950、RFC 7951(6.1 節)、RFC 8040、gNMI の仕様(openconfig。2.3 節・3.1 節・3.5 節)、
RFC 3417(3.2 節・8 節)、RFC 2863(IF-MIB)、RFC 1901、RFC 7011、RFC 3954。IOS XR の Programmability Configuration Guide
(Cisco 8000 の累積版と ASR 9000 26.x。モデルの種類、gRPC のサーバとその認証の方式、NETCONF の権限についての注意)、System
Management Configuration Guide(ASR 9000 26.x の NETCONF、NCS 5500 26.x の SNMP)、Telemetry Configuration Guide(Cisco 8000 の
累積版と NCS 5500 26.x。ダイヤルインとダイヤルアウト、エンコード、TLS)、NetFlow の設定ガイド(ASR 9000 26.x、IOS XE 17.x)。
いずれも 2026 年 11 月に確認。コミット履歴、hello の数、gNMI が対応するエンコード、エラーの
文、フロー レコード、RESTCONF が答え始めるまでの遅れと権限 1 のユーザへの答えは、PoC の盤面と XRT-15 での実測です。
:::
