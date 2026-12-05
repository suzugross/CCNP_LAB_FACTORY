# MAP-E のラボ(BL-300)

2026-12-05 ユーザ「MAP-E のラボを特別に作りたい。日本でよくみかけるので押さえておきたい」。

## 1. ねらい

日本の IPv4 over IPv6(v6プラスなどの MAP-E)を、家のルータ(CE)の側から押さえる。学ぶ側は CE を設定し、BR はプロバイダの機器として据え付ける。
押さえたいこと(案): ルール(BMR)から自分の共有 IPv4 アドレス・ポートの範囲・トンネルの送信元(MAP アドレス)が決まる計算・NAT44 が使えるポートが限られること・
IPv4 が IPv6 に包まれて BR へ行くこと(MTU 1460)・IPv6 は包まずにそのまま出ること・ポートの制限で起きること(特定のポートを使うアプリ・外からの着信)。

## 2. 裏どり(2026-12-05)

| 論点 | 資料 |
|---|---|
| IOS XE の MAP-E は CE の役(17.2.1 から)。`nat64 map-e domain` の下に `border-relay-address`・`basic-mapping-rule`(`ipv4-prefix`・`ipv6-prefix`・`port-parameters share-ratio N port-offset-bits N start-port N no-eabits N`・`port-set-id`)。共有比 1 ならオフセットは 6・開始 1024 に固定。制限= BMR 1 つ・BMR のプレフィックス長 64 は非対応・フラグメントと自分で作るパケットは非対応・DMR /128 を先に | IP Addressing Configuration Guide, Cisco IOS XE 17.x「Mapping of Address and Port Using Encapsulation」 |
| 設定例の CE= NAT44(`ip nat inside source route-map … pool … overload`)＋`nat64 route 0.0.0.0/0 <WAN>`＋`nat64 settings fragmentation header disable`＋BMR に `port-set-id`・`local-ipv4-prefix` | 同上 |
| 日本向けの自動設定 `nat64 provisioning mode jp01`(ルール サーバ・アドレス解決サーバ・`version draft-ietf-softwire-map-03`) | Catalyst SD-WAN Qualified Command Reference「NAT Commands」・IOS 15M&T の同じ章 |
| ヤマハ RT の v6プラス: ルールはサーバから自動で取る・トンネル MTU 1460・使えるポートは限られ、表示例は 4096 おきに 15 区画・HGW 配下の DHCPv6-PD で /60 だとルールを当てられない | ヤマハ「v6プラス対応機能」($Date 2026/11/17) |
| 8000V の BR の役(文書に無い)は転送するが RFC 7597 §8.1 の送信元の検査をしない | BL-299 の PoC(XR-TRACK §34.10.1) |

## 3. PoC(2026-12-05・盤面 `problems/_POC-MAPE`・手順 `poc/xr/mape_lab_poc.sh`・記録 `poc/xr/expMAPELAB-*`)

盤面= H1(家・IOL)─ CE1(8000V 17.15.1a= CE)─ ACCESS 2001:db8:40c8:1200::/64 ─ BR1(8000V= プロバイダの IPv6 ルータ＋BR)─ X1(IOL= 203.0.113.1・2001:db8:f00::1)。
ルール= 198.51.100.0/24 ↔ 2001:db8:4000::/40・`share-ratio 256 port-offset-bits 4`・CE= 198.51.100.200 の PSID 18(EUP 2001:db8:40c8:1200::/56)・BR 2001:db8:ff::1。

| # | 論点 | 結果 |
|---|---|---|
| 1 | port-parameters の書き方 | `share-ratio 256 port-offset-bits 4` は通る(`start-port` は `port-offset-bits` と同時に書けない= `% Invalid input`)。表示= `Share-ratio 256 Contiguous-ports 16 Start-port 4096`・`Share-ratio-bits 8 Contiguous-ports-bits 4 Port-offset-bits 4`(= 4096 おきに 15 区画 × 16 ポート = 240 ポート) |
| 2 | CE の設定(ガイドの例の形) | `nat64 settings map-e ce`・domain に `border-relay-address`・BMR に `port-set-id 18`・`local-ipv4-prefix 192.168.1.0/24`・`nat64 route 0.0.0.0/0 GigabitEthernet1`・両 IF に `nat64 enable`。NAT44 は `ip nat inside/outside` なしで `ip nat inside source list … pool … overload` が効く。★プールの `prefix-length 32` は `% Invalid input`(`netmask 255.255.255.0` で通る)。IPv4 の既定経路が NVI0 に向く |
| 3 | ★CE の WAN の MAP アドレス | BR の戻りは CE の MAP アドレス宛て(RFC 7597 の形 `2001:db8:40c8:1200:0:c633:64c8:12`= 0・IPv4・PSID)。WAN にこのアドレスが無いと ND で解けず戻りが届かない(X1 は SYNRCVD のまま)。WAN に付けると往復が通る(ヤマハの例も WAN に「プレフィックス::インターフェース ID」を付ける)。`draft-ietf-softwire-map-03: FALSE` が既定 |
| 4 | 往復 | H1 → 203.0.113.1:22 で SSH のバナーが返る・X1 は `198.51.100.200.4384 ESTAB`。CE → BR は IPIP(送信元 MAP アドレス → BR)、戻りは BR が Fragment Header 付き(X1 の DF なし)。BR・CE とも `show nat64 translations` は 0 |
| 5 | ★NAT44 はポート セットの中から選ぶ | 4384・4385・4386・4387(= A=1・PSID 18・j=0〜3)。ICMP の識別子も 4384 に |
| 6 | IPv6 | 家の端末から 2001:db8:f00::1 へはトンネルを通らずそのまま(1500 バイトも通る) |
| 7 | ★大きさの上限 | 家の端末 → X1 の IPv4 は 1240 バイトまで通り、1241 から(DF の有無に関わらず)黙って落ちる(CE の LAN 側 IF の `Packets dropped` が増える・ICMP の通知なし)。1240+40 = 1280(IPv6 の最小 MTU)。ガイドの制限「フラグメントは非対応」。実際の v6プラスのトンネル MTU 1460(ヤマハ)とは違う= この仮想機の値として扱う。TCP は MSS の調整が要る |
| 8 | CE 自身の ping | 既定の送信元では通らず(WAN に IPv4 が無い・ガイドの制限「自分で作るパケットは非対応」)、`source GigabitEthernet2` なら通る |

## 4. ラボの形(2026-12-05 ユーザの選択= M16 の追補の学習ラボ・短い読み物を日英で・隣の家を Linux で据え付け)

- 盤面: 家 2 軒(CE1= 8000V を学ぶ側が設定・CE2= 同じ共有アドレスの別の PSID の「隣の家」を Linux の ip6tnl で据え付け)・BR1(据え付け)・インターネット側のサーバ(IPv4 と IPv6)。X1 から見て、2 軒が同じ IPv4 アドレスでポートの範囲だけ違うのが見える。
- 課題の案: ①マップ ルール(プロバイダが渡す表の形)から、共有アドレス・PSID・ポートの範囲・MAP アドレスを求めて WAN に付ける ②CE の MAP-E と NAT44 を設定して IPv4 を通す(IPv6 はそのまま)
  ③大きいデータが流れない(MTU)→ MSS の調整 ④外からの着信(ポート転送)は自分の範囲のポートでしか作れない ⑤TS: PSID の取り違え・MAP アドレスの付け忘れ。
- 読み物: 既存の h4(MAP-T のページ)の MAP-E の節を入口にするか、MAP-E だけの短い読み物(日英)を足すか。

## 5. ラボ XRT-20 の作り(2026-12-05)

- 盤面: H1(IOL・家の端末 192.168.1.10)─ Gi2 CE1(8000V・学ぶ側)Gi1 ─ ACCESS-1 2001:db8:40c8:1200::/64 ─ Gi1 BR1(8000V・据え付け= IPv6 ルータ＋MAP-E の BR)
  Gi2 ─ ACCESS-2 2001:db8:40c8:1300::/64 ─ CE2(Ubuntu・隣の家= PSID 19。ip6tnl＋NAPT44・家の PC は名前空間)。BR1 Gi3 ─ SRV(Ubuntu・203.0.113.1・2001:db8:f00::1・HTTP と大きいファイル)。
- ルール(v6プラスの形): 198.51.100.0/24 ↔ 2001:db8:4000::/40・共有比 256・オフセット 4・BR 2001:db8:ff::1。CE1= 198.51.100.200 の PSID 18(EUP 2001:db8:40c8:1200::/56・
  MAP アドレス 2001:db8:40c8:1200:0:c633:64c8:12・ポート 4384〜4399, 8480〜8495, …)。CE2= 同じアドレスの PSID 19(EUP 2001:db8:40c8:1300::/56・ポート 4400〜4415, …)。
- 課題の案: E1 マップ ルールから MAP アドレスを求めて WAN に付ける(確認= BR1 から ping)・E2 MAP-E と NAT44(確認= H1 が SRV から小さいファイルを取れる・SRV の記録の送信元ポートが PSID 18 の範囲・隣の家も通る)・
  E3 大きいファイルが止まる → MSS(確認= 大きいファイルを取り切る)・E4 外から H1 の telnet へ(自分の範囲のポートで静的 NAT)。
- PoC の残り(この盤面で確かめる): MAP-E と静的 NAT(ポート指定)・MSS の調整で大きいダウンロードが通るか・CE2(Linux)と CE1 の同居。

### 5.1 XRT-20 の盤面での PoC(2026-12-05・記録 `poc/xr/expXRT20-*`)

- 据え付け: BR1 の nat64 の行は段階を上げた後に 4/4 そろった(xe_license.py の欠けの数え方を nat64 に広げた)。CE2(Linux)は MAP-E で SRV に届く(ポート 4414 = PSID 19)。H1 は IPv6 では届き、IPv4 は課題の前なので届かない。
- E1(MAP アドレスを WAN に)→ BR1 から ping 100%。E2(MAP-E＋NAT44)→ H1 の IPv4 が届き、SRV の記録に `client=198.51.100.200 port=4384`(PSID 18)。IPv6 はそのまま。
- ★下り(SRV → H1 の 1 MiB)は MSS の調整なしで最後まで届く。★上り(H1 → SRV の 1 MiB の PUT)は止まる: CE1 は既定(`show nat64 settings` の
  `fragmentation header: FALSE`)で、包んだ IPv6 を Fragment Header を付けて 1224＋16 に分けて送り、BR1 が受け付けない(CE1–BR1 の pcap)。
  `nat64 settings fragmentation header disable`(ガイドの設定例の行。表示は `TRUE` になる= 向きが紛らわしい)を入れると、CE1 は H1 に
  ICMP「need to frag (mtu 1240)」を返し、H1 の経路のキャッシュが `mtu 1240` になって上りが通る(PMTUD)。分割ヘッダーを付けたままでも MSS 1160 なら通る(1200 では止まる)。
  → 課題 M16E-3 は「上りを送り切る」(解= 分割ヘッダーを止める。MSS を下げても通る)。
- ★外からの着信(静的 NAT `ip nat inside source static tcp 192.168.1.10 22 198.51.100.200 8480`・`extendable`・`ip nat inside/outside` も)は、
  BR1 が包んで CE1 まで届くが、CE1 が捨てる(`Out-to-in drops`・QFP の `NatOut2in`)。ガイドに記述なし → **課題にしない**(読み物で「この CE では外から IPv4 で入れなかった」と書く。ヤマハの資料も「LAN 側のサーバへ WAN 側からのアクセスは困難」)。
- 課題は 3 つ: M16E-1 MAP アドレス・M16E-2 MAP-E と NAT44・M16E-3 上り。

## 6. 実装(2026-12-05)

- ラボ `problems/XRT-20`(problem.yml・initial・task.md/task.en.md・learn.yml・grading は `poc/xr/gen_grading_xrt20.py` で組む)。課題 3 本・最終 100 点(M16E-1 25・M16E-2 45・M16E-3 30)。
- E2E(`poc/xr/expXRT20-*`): reset → 白紙(M16E-1 0・M16E-2 41= 壊していないかの確認だけ通る・M16E-3 0)→ 模範解を逐語で流して課題ごと 100 → 最終 100/100。
  誤答: PSID 19 → M16E-2 41・分割ヘッダーを既定に戻す → M16E-3 23。reset で M16E-1 0。確かめ方の例の出力は `-solved.log`・`-poc12.log`・`-poc3c.log` から。
- 読み物(日英・段落の数一致): `h9-m16-mape-map`(入口)・`h9a-m16-mape`(本文: 1 何が嬉しいか・2 ルールとアドレス/ポート/1 本の往復の :::walk・3 CE の設定の :::walk と :::config・上りと分割ヘッダー・外からの着信・4 落とし穴)・
  `h9b-m16-mape-practice`(course.sh が課題文から作る)・`h9c-m16-mape-summary`(まとめ)。book.yml の pages と labs・practice.yml に足した。
- 基盤の直し: ubuntu のノードは名前に関わらず server(gen_cml_lab・group_vars の node_role・gen_reading の盤面の小窓)。xe_license.py は day0 の nat64 の行も欠けを数える。
- 残り: 書き手と別の査読(M16 本編では実施)は未実施。
