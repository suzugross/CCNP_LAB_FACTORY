# SP(SPCOR)の作問方針と紙面問の手本(BL-257)

2026-11-01 ユーザ了承。XR トラック 2 周目(BL-257)で SPCOR 向けの紙面問・ラボ問・知識問を作るときの方針。
§3 のサンプル 5 問は「この雰囲気で」と了承された手本。

## 1. 方針

### 1.1 紙面問(選択式)

- **型**は ENARSI の紙面問と同じ(瞬発・思考・穴埋め・「すべて選べ」・計算)。
  「知識は範囲内・認知は試験超え」と「未提示の前提を消去法で使う」を標準装備にする(既存の作問規約どおり)。
- ★**題材は SPCOR の出題範囲で問われる論点そのもの**(技術の仕組み・設計の判断・出力の読解)。
  **XR と IOS/IOS XE の違いは、SPCOR が問う範囲で使うだけで主題にしない。そればかりにならないようにする**(2026-11-01 ユーザ訂正)。
  図の show 出力は XR のものを使ってよい(XR で設定・確認する論点として問う)。
- **正誤の根拠**は XR トラックの PoC の実測(`poc/xr/*.log`)と公式文書。図に使う show 出力は PoC の記録から抜き出して削るだけにし、手で作らない。
- **版によって変わる挙動・公式文書と実機が食い違う点**は、正誤の根拠にしない(試験側の版では文書どおりに動くかもしれないため)。
  そうした点は解説の補足に留める。
- 問題文は英文、解説は日本語(CLAUDE.md の出題言語のルールどおり)。

### 1.2 ラボ問の予測の見方

- ラボで出るとすれば、出題範囲のうち動詞が「実装」「設定と確認」の項目。「説明」の項目は紙面で受ける。
- 試験のラボも Cisco の配る仮想イメージ(IOL・IOSv・Catalyst 8000V・XRv9000・XRd)で動いている前提で予測する(推測)。
  - 仮想イメージでできないことはラボに出ない(出るなら紙面)と読む。PoC で分かった例= XRv9000 の E-LAN/VPLS と CFM・
    XRd の L2 転送・NSR(RP 1 枚)・FlowSpec の適用・XR の NAT64/MAP-T・MACsec(見込み)。
  - 受験者ごとに機器を立てる費用を考えると、盤面は小さく(XR は 1〜2 台+IOL)、課題は制御プレーン中心
    (設定して show や ping で確かめる)に寄ると見る。今の XR トラックの盤面と同じ形。
  - イメージの癖(XRd が通過する TCP を壊す・IOL-L2 が VLAN の多い盤面で BPDU を落とす等)に当たる題材は、作問側も避けると読む。
- 試験の中身の記憶から問題を起こさない。公開の出題範囲と実機から予測する。

### 1.3 SPCOR の「実装」「設定と確認」項目と CML の対応(2026-11-01 時点)

| 範囲 | CML で | 状態 |
|---|---|---|
| IS-IS・OSPF・BGP・RPL・TS(2.1〜2.6) | ○ | M3〜M6 |
| 高可用性(2.8) | ○ | M7。NSR は不可 |
| MPLS(3.1) | ○ | M8 |
| L3VPN(4.3) | ○ | M9 |
| L2VPN・キャリア イーサネット(4.2) | ○ | E-Line は XR、E-LAN・CFM は Catalyst 8000V(XRT-12) |
| 制御プレーンの保護(1.5) | ○ | M2・M8。BGP の TTL セキュリティ・プレフィックス抑制は未作問。BGPsec は未確認 |
| データプレーンの保護(1.7) | ACL ○・uRPF/RTBH △ | MACsec は不可の見込み |
| マルチキャスト(4.4) | △ | IOL は実績あり。XR は未 PoC |
| QoS(4.5) | △ | IOL は体感ラボ済み。XR は未確認(無ライセンスの XRv9000 は 200 kbps) |
| 自動化(5.7〜5.10) | △ | IOS XE 側は道場済み。XR のテレメトリは未 PoC |

○= 実機で済み、△= CML でできる見込み・未 PoC。2 周目はマルチキャストと XR の QoS・テレメトリを先に PoC する。

### 1.4 知識問

- 可能な限り充実させる(2026-11-01 ユーザ方針)。実機で測れない「説明」の項目(伝送技術・モビリティ・仮想化・
  MPLS QoS のモデル・TE の帯域モデル・SRv6・BGPsec・IPv6 移行など)も知識問で受ける。
- 根拠は裏どりの信頼順(公式文書 → Cisco の公開技術資料と RFC)。実測が無いぶん、公式文書で断定できない記述は出題しない。
- 器は既存の紙面基盤(`gen_paper_mcq`・cloze の知識ベース)に XR/SP の知識ベースを足す形(XR-SPRI.design.md の方針と同じ)。
- 進め方は、プロジェクト内で薄いところを先に教材(読み物)で補い、その上で問題を足す。

## 2. 進め方

1. 単元ごとに読み物を深める(BL-257 の本文どおり)。
2. その単元の PoC の実測から紙面問を起こす(§1.1)。
3. 「説明」の項目と実機で測れない論点は知識問にする(§1.4)。
4. ラボ問は §1.2 の見方で、試験に出そうな形に寄せる。

## 3. 手本(サンプル 5 問・2026-11-01)

正式な出題の手続き(正解が 1 通りに決まることの機械検証・英文と原文の照合)は通していない。雰囲気の手本として残す。
手本にするのは形式(問いの型・図の出し方・根拠の取り方)。題材の配分は §1.1 に従う。Q1(XR の送る側の AS ループ検査)は
XR と IOS の違いに寄った題材で、こうした問いは全体の一部に留める。

### Q1 〔瞬発・単一選択〕 L3VPN, both sites in the same AS

> **Answer this question without connecting to any device.**

Customer A has two sites, both in AS 65101. XR01 (IOS XR) and RT02 (IOS XE) are PEs in AS 65000. CEA1 connects to XR01
and CEA2 connects to RT02 over eBGP. The administrator reports that CEA1 does not have site 2's prefix 10.101.2.0/24.

```
router bgp 65000
 vrf CUST-A
  rd 10.255.0.1:101
  address-family ipv4 unicast
  neighbor 172.16.11.2
   remote-as 65101
   address-family ipv4 unicast
    route-policy PASS in
    route-policy PASS out
```
```
RP/0/RP0/CPU0:XR01#show bgp vrf CUST-A
   Network            Next Hop            Metric LocPrf Weight Path
Route Distinguisher: 10.255.0.1:101 (default for vrf CUST-A)
*> 10.101.1.0/24      172.16.11.2              0             0 65101 i
*>i10.101.2.0/24      10.255.0.12              0    100      0 65101 i

RP/0/RP0/CPU0:XR01#show bgp vrf CUST-A 10.101.2.0/24
BGP routing table entry for 10.101.2.0/24, Route Distinguisher: 10.255.0.1:101
Paths: (1 available, best #1)
  Not advertised to any peer
  Path #1: Received by speaker 0
  Not advertised to any peer
```

Which statement is correct?

A. XR01 sends 10.101.2.0/24 to CEA1, and CEA1 discards it.
B. Configuring `allowas-in` on CEA1 makes CEA1 install 10.101.2.0/24.
C. Configuring `as-override` for neighbor 172.16.11.2 on XR01 makes CEA1 install 10.101.2.0/24 with the AS_PATH 65000 65000.
D. Changing XR01's outbound policy toward CEA1 to one that prepends 65000 makes CEA1 install 10.101.2.0/24.

**正解 C**。XR は送る側で AS ループを検査し、CE の AS を含む経路を送らない(Not advertised to any peer)。
B は届かないので効かない(CEA1 の受信 0)。D は 65101 が残る。根拠= `poc/xr/l3vpnv-d.log`(XRd でも同じ)。

### Q2 〔思考・すべて選べ〕 After an LDP-to-SR migration step

> **Answer this question without connecting to any device.**

The core runs IS-IS level 2 in a ring: XR01–RT01 (metric 10), RT01–RT02 (10), RT02–RT03 (100), RT03–XR01 (100).
SR-MPLS is enabled on all routers, and LDP was running on all routers. RT01 and RT03 (IOS XE) have the same configuration:
`mpls ldp sync` under `router isis`, and `mpls ip` on every core interface.
As one step of the migration, an operator applied `no mpls ldp` on XR01 and committed. No other change was made.

```
RP/0/RP0/CPU0:XR01#show running-config router isis
router isis CORE
 address-family ipv4 unicast
  metric-style wide
  segment-routing mpls sr-prefer
 !
 interface GigabitEthernet0/0/0/0
  address-family ipv4 unicast
   mpls ldp sync
 !
 interface GigabitEthernet0/0/0/1
  address-family ipv4 unicast
   mpls ldp sync
```
```
RP/0/RP0/CPU0:XR01#show isis database verbose   (output trimmed)
XR01.00-00          * 0x0000000a   0x5bcd        1165 /*            0/0/0
  Metric: 16777214   IS-Extended RT01.00
  Metric: 16777214   IS-Extended RT03.00
RT01.00-00            0x00000008   0x7767        1163 /1200         0/0/0
  Metric: 16777214   IS-Extended XR01.00
  Metric: 10         IS-Extended RT02.00
RT02.00-00            0x00000005   0x3b0a        942  /1199         0/0/0
  Metric: 10         IS-Extended RT01.00
  Metric: 100        IS-Extended RT03.00
```

Which statements are true? **Select all that apply.**

A. Removing `mpls ldp sync` from both IS-IS interfaces on XR01 returns the metrics in XR01's LSP to 10 and 100.
B. Removing `mpls ip` from RT01's interface toward XR01 returns the metric toward XR01 in RT01's LSP to 10.
C. At this point, VRF CUST-A traffic between CEA1 (behind XR01) and CEA2 (behind RT02) is dropped.
D. Adding `segment-routing mpls sr-prefer` to IS-IS on XR01 returns the metrics in XR01's LSP to 10 and 100.
E. RT03's LSP advertises the maximum metric toward XR01.

**正解 A・B・E**。C は 16777214 でも SPF に残り、お客さまの ping は 100%(表に出ない故障)。D は既に入っている。
根拠= `poc/xr/sr-c6.log`〜`sr-c8.log`。

### Q3 〔思考・計算〕 TI-LFA repair label stack

> **Answer this question without connecting to any device.**

```
        XR01 ───10─── RT01
         │              │
        100            10
         │              │
        RT03 ──100─── RT02
```

All link metrics are symmetric. The SRGB on every router is 16000–23999, and PHP is in use.
Prefix-SID indexes: XR01 = 1, RT01 = 11, RT02 = 12, RT03 = 13. Adjacency-SIDs: RT03→RT02 = 23, RT02→RT01 = 26.
XR01 has `fast-reroute per-prefix` and `fast-reroute per-prefix ti-lfa` on both core interfaces.

For destination 10.255.0.11/32 (RT01), which backup path does XR01 pre-install to protect against a failure of the link XR01–RT01?

A. via RT03, labels imposed {16011}
B. via RT03, labels imposed {16012 16011}
C. via RT03, labels imposed {16013 16012 16011}
D. via RT03, labels imposed {23 16011}
E. No backup path is installed. The prefix is unprotected.

**正解 B**。RT03 から RT01 へは RT02 経由と XR01 経由が同点(110)なので素の LFA(A)は使えない。RT02 が P と Q を兼ねる。
XR01–RT03 を 10 にした盤面では {ImplNull 23 16011}(adj-SID が要る形)。根拠= `poc/xr/sr-e3.log`。

### Q4 〔思考・単一選択〕 EVPN-VPWS, up on one side only

> **Answer this question without connecting to any device.**

The design for an EVPN-VPWS service with EVI 110: XR01 (10.255.0.1) uses AC-ID 1 for its attachment circuit, and XR02
(10.255.0.21) uses AC-ID 4. XR03 is the route reflector for l2vpn evpn. RD and RT are assigned automatically.
Exactly one parameter in the network differs from the design.

```
RP/0/RP0/CPU0:XR02#show l2vpn xconnect
XConnect                   Segment 1                       Segment 2
Group      Name       ST   Description            ST       Description            ST
------------------------   -----------------------------   -----------------------------
EL         CE4-CE1    DN   Gi0/0/0/1.111          UP       EVPN 110,9,None        DN

RP/0/RP0/CPU0:XR02#show l2vpn xconnect group EL xc-name CE4-CE1 detail | include "state is|EVPN:"
Group EL, XC CE4-CE1, state is down; Interworking none
  AC: GigabitEthernet0/0/0/1.111, state is up
  EVPN: neighbor None, PW ID: evi 110, ac-id 9, state is down ( local ready )

RP/0/RP0/CPU0:XR01#show l2vpn xconnect group EL xc-name CE1-CE4 detail | include "state is|EVPN:"
Group EL, XC CE1-CE4, state is up; Interworking none
  AC: GigabitEthernet0/0/0/2.110, state is up
  EVPN: neighbor 10.255.0.21, PW ID: evi 110, ac-id 4, state is up ( established )

RP/0/RP0/CPU0:XR01#show bgp l2vpn evpn rd 10.255.0.21:110
   Network            Next Hop            Metric LocPrf Weight Path
Route Distinguisher: 10.255.0.21:110
*>i[1][0000.0000.0000.0000.0000][4]/120
                      10.255.0.21                   100      0 i
```

Which parameter differs from the design?

A. On XR01, `source` is not 1.
B. On XR01, `target` is not 4.
C. On XR02, `source` is not 4.
D. On XR02, `target` is not 1.
E. The route targets of EVI 110 differ between XR01 and XR02.
F. XR03 does not reflect XR01's route to XR02.

**正解 D**。`PW ID: evi 110, ac-id N` の N は相手側の AC-ID(target)。XR01 の BGP に AC-ID 4 が届いている → C ではない、
XR01 は 4 を待って UP → B ではない、9 は target → 設計の 1 と違う。E・F は「違いは 1 か所」の前提で消える。
根拠= `poc/xr/l2vpn-h.log`(h-4・h-5)。

### Q5 〔穴埋め〕 Shared services and Internet access on IOS XR

> **Answer this question without connecting to any device.**

For each of the blanks ① through ④, select one term from choices A through G. No term is used in two blanks.
Some terms fit no blank.

```
route-policy SVC-EXPORT
  if destination in (10.99.1.0/24) then
    set extcommunity rt (65000:900) ［①］
  endif
  pass
end-policy
!
vrf SVC
 address-family ipv4 unicast
  export route-policy SVC-EXPORT
  export route-target
   65000:999
!
vrf CUST-A
 address-family ipv4 unicast
  import from default-vrf route-policy DEFAULT-ONLY ［②］
  export to default-vrf route-policy CUST-A-PUBLIC ［③］
```

XR01 exports 10.99.1.0/24 from VRF SVC with RT 65000:900 in addition to the VRF's export RT 65000:999.
Without ［①］, the route leaves with 65000:900 only.
VRF CUST-A takes a default route from the global table. With ［②］, the route is also sent to the other PE as a VPNv4 route.
Without it, only CEA1 receives it.
CUST-A's public prefixes are copied into the global table. With ［③］, the prefixes that CUST-A learned from the other PE are copied too.
An export route-policy cannot ［④］ a route. A route that the policy does not pass still leaves the VRF with the VRF's route targets.

A. additive　B. allow-imported-vpn　C. advertise-as-vpn　D. stop　E. change the route targets of　F. as-override　G. route-reflector-client

**正解 ①A ②C ③B ④D**。E は誤り(export のポリシーは RT を変えられる。① がその例)。
根拠= `poc/xr/l3vpn-*.log`(XRT-09 の PoC)とコマンド リファレンス。

## 4. MPLS・SR の紙面 `spcore`(2026-11-23・BL-257 の紙面の第 1 弾)

ユーザ判断(2026-11-23)= 稼働中のラボ(XRT-17)を撤去せず、CML に触れない形で紙面を増やす。最初の題材は MPLS・SR(SPCOR 3.1・3.3)。

器= `topologies/gen_paper_spcore.py`(`gen_paper_mcq` の KB ファミリ・shape `spcore`)。問題文は日本語で生成し、出題時に英訳する。

| kind | 枠 | SPCOR | 問うこと | 場面 | 実機の根拠 | 文書の根拠 |
|---|---|---|---|---|---|---|
| `ldp_sync` | 思考 | 3.1.a | 同期が無いと黒穴になる・あると最大メトリックで避ける | 2 | `ldp-e.log` | RFC 5443・IS-IS CR(XR-TRACK §20.5) |
| `ldp_protect` | 瞬発 | 3.1.b | Incomplete / Ready / Protecting の読み | 3 | `ldp-f.log`・`ldp-f3.log` | IOS XE CG・RFC 5036 §3.5.2(§20.5) |
| `ldp_transport` | 瞬発 | 3.1.c | ハローは届くが転送アドレスへの経路が無い | 1 | `expM8-walk1.log` | MPLS CR(§20.5) |
| `umpls_stack` | 思考 | 3.1.d | 領域をまたぐ 4 区間のラベル | 4 | `umpls-d3b/d3c/d4.log`(traceroute で 2 区間を実測・残りは表から) | RFC 8277・§21.2 の資料 |
| `sid_label` | 瞬発 | 3.3.a | SRGB+インデックス | 3 | `sr-b.log`・`sr-e3.log`・`sr-fg.log` | RFC 8660・SR CG(§23.5) |
| `sr_prefer` | 瞬発 | 3.3.b | 併存の既定と `sr-prefer` | 2 | `sr-c.log` | RFC 8661 §6.1・TechNote 215215(§23.5) |
| `tilfa_stack` | 思考 | 3.3.d | P ノードのみ・素の LFA・隣接 SID の修復 | 3 | `sr-e3.log`・`sr-e7b.log` | RFC 9855・SR CG(§23.5) |
| `srte_stack` | 思考 | 3.3.c | 色で乗る経路・乗らない経路のラベル | 2 | `sr-fg.log`(traceroute で実測) | RFC 9256・SR CG(§23.5) |
| `rsvp_flow` | 瞬発 | 3.2.b | Path と Resv の向き、ERO・LABEL_REQUEST・LABEL、ラベルを割り当てる側、PathErr の向き | 5 | `expTE-t1/t3/pr.log` | RFC 3209・2205(XR-TRACK §33.1) |
| `te_cspf` | 思考 | 3.2.a | metric・予約済みの帯域・色から CSPF が選ぶ道(または道が無い) | 8 | `expTE-b1/pr/af/af2/af3/mt/diag/diag2.log` | RFC 3209・5305、XR の MPLS CR(§33.1) |
| `te_steer` | 瞬発 | 3.2 | autoroute・静的経路・FA(IS-IS)の違い、FA を片側だけにした時 | 4 | `expTE-t2/fa/fa2-isis.log`・`expXRT18-solved.log` | XR の CR/CG・XE の FA(§33.1) |
| `te_prio` | 瞬発 | 3.2.b | setup/hold(0 が最高・setup の数値を hold より小さくできない)、押しのけ、優先度ごとの未予約帯域 | 5 | `expTE-sh_pri/pr/t2.log` | RFC 3209・XR CR・IOS CR(§33.1) |
| `frr_stack` | 思考 | 3.2.c | 故障中に PLR の先の区間を運ばれるラベル(リンク保護・ノード保護) | 6 | `expTE-frr4/frr5/verify.log`・`expXRT18-solved.log`(traceroute で実測) | RFC 4090・XR CG・XE の FRR(§33.1) |
| `frr_role` | 瞬発 | 3.2.c | fast-reroute database と tunnels protection の読み(NHOP・NNHOP・Ready・Active・local repair) | 5 | `expTE-frr1/frr2/frr4/frr5.log`・`expXRT18-solved.log` | RFC 4090・XR CG(§33.1) |

- **図**: 記録の行を行番号で機械的に写す(手で打たない)。selftest が同じ行が同じ順で記録に在るかを照合し、場面ごとの正解の根拠(`proof`)も記録の中で確かめる。
- **正誤に使わない論点**: VRF import での色付け(公式は match だけ・26.1.1 は set が通る)・SID の衝突の決まり方(XR と IOL で異なる)・保護の既定時間(文書の間で異なる)。
- **未作問(次の候補)**: 3.1.e MPLS OAM・1.5.d LDP の認証とラベルの絞り込み・3.3.e PCE・3.3.f Flex-Algo・3.3.g SRv6・3.3.b の BGP と OSPF の SR。P1(穴埋め)。
- **確認済み**: selftest 400 件 NG 0(図の照合 25/25・根拠の照合 23)。作業用ディレクトリで全 8 kind と `speed`・`mixed` の `--only-kinds 'spcore/*'` を生成し、解説ページで生成の情報が消えることを確認。CML は生成の前後で XRT-17 だけが稼働。
- **初回パックの確認(2026-11-23・`PACK-20261123`・8 kind を 1 問ずつ)**: 英語版 8/8 が機械照合 OK・全ページ HTTP 200。採点は複製した作業用ディレクトリで通した(7/8 の解答で正誤判定・report.html・生成情報の除去を確認。本物の記録は変更なし)。実ブラウザでの図の描画と言語切替は未確認。
- **この確認で直した欠陥**: ①文章の肢で正解だけが長く具体的だった → 誤りの肢を同じ粒度に書き直し、selftest に長さの検査を追加(単一選択= 正解 ≤ 最短の誤答 × 1.25・すべて選べ= 最長 ≤ 最短 × 1.6)。②`sr-prefer` の問題が「前の状態から」と別の問題を前提にしていた → 単独で読める文に修正。
- **採点後に直した解説(2026-11-23・`srte_stack` の場面 `te_a`)**: 肢の理由に「16013 が PHP で外れた印が CEF の `ImplNull`」と書いていたのを削除。SR ポリシーに乗った経路の `labels imposed {ImplNull <VPN ラベル>}` は PHP の印ではない。根拠= Segment Routing Configuration Guide for Cisco ASR 9000, IOS XR 7.9.x「Configure SR-TE Policies」の例で、同じ BSID 24036 に CEF `{ImplNull 24012}` とポリシーの転送 `Outgoing Label: 16009`・`Label Stack { 16009, 16008 }` が載る(先頭の SID が線に載っていても `ImplNull`)。Cisco 8000 の 24.x の同じ節も同じ形。`ImplNull` の定義は読んだ範囲の文書に無く、26.1.1 の実機では未確認なので、この表示の意味は正誤にも解説にも使わない。線上のラベルの根拠は traceroute(`poc/xr/sr-fg.log` の `Labels 16012/22`)。TI-LFA の `ImpNull` は実機の表示が P ノードのラベルとして示すもので、別の話として残す。
- **M15 の追加(2026-11-23・単元 U-M15・SPCOR 3.2)**: 上の表の 6 kind・33 場面(`spcore` 全体で 14 kind・53 場面)。盤面は XRT-18 と同じ 6 台(記録= XR-TRACK §33)。
  - **M15 で正誤に使わない論点**: CSPF の同点の決め方の順序・FRR の切り替え時間(ms)・帯域の広告のしきい値の一覧・IOS XE で autoroute と FA を併記した時の動作・DS-TE・RDM の分離・OSPF の FA(文書の記述が揺れる= §33.2 #4)・§33.3 #4 と #8 の原因が未確定の事象。P1→P2 を除くと 60 の道が 4 本同点になるので、その盤面では「どの道か」を問わず重みだけを問う。
  - **selftest に足した検査**: CSPF を盤面から計算し直す(`_check_cspf`。道を問う場面は最短が 1 本に決まること、重みを問う場面は同点のどの道も除いたリンクを通らないこと)。問題側の文に `leak_lint` の語が無いこと(`_check_leak_words`)。
  - **確認済み**: selftest 640 件 NG 0(図の照合 60/60・根拠の照合 75・CSPF の照合 8)。既存 8 kind は変更前の生成器と 2,000 件の出力を比べて差分なし。作業用ディレクトリで 6 kind を `gen_paper_mcq` から生成し、`spcore`・`speed`・`mixed` の経路と生成情報の除去を確認。33 場面の設問・肢・理由を通読。
  - **通読と生成で直した欠陥**: ①問題側の「故障」が `leak_lint` に当たり生成が止まった → 「障害」へ替え、selftest で検査。②OSPF の FA の場面は文書の記述が揺れる論点なので外した。③TE metric の 2 場面を「新しく張るとき」に限定(既存のトンネルが動く時機= §33.3 #8 に触れない)。④押しのけの問に「帯域が足りない場面」と明記。⑤宛先の書かれていない設問を、トンネルに載ったパケットの問いに直した。⑥正解の肢だけが長い 5 場面をそろえた。
  - **未確認**: パックでの図の描画と英訳の機械照合(パックを作っていない)。setup/hold の境界は `3 5`・`5 3`・`3 3`・`7 7` だけを実測し、ほかの組み合わせと LABEL_REQUEST・ResvErr の向きは文書(RFC 3209・2205)が根拠。

## 5. IPv6 への移行と BGP のオリジン検証の紙面 `spmig`(2026-11-30・BL-296・単元 U-M16・SPCOR 2.7・1.5.e)

器= `topologies/gen_paper_spmig.py`(`gen_paper_mcq` の KB ファミリ・shape `spmig`)。`spcore` と違い、**計算の kind は値を seed で組む**(毎回違う問題になる)。
CML には触れない。計算の図は表で書き、show 出力の形にしない。show 出力は PoC の記録の行の写しだけ。

| kind | 枠 | 形 | 問うこと | 根拠 |
|---|---|---|---|---|
| `map_dest` | 思考 | 計算 | MAP-T の BR が IPv4 の宛先とポートから作る IPv6 の宛先(EA ビット・PSID・インターフェイス ID) | RFC 7597 §5・§6、`expMIG-n7e.log`・`expXRT19v2-solved.log` と一致 |
| `map_ports` | 瞬発 | 計算 | PSID から使えるポート・ポートの数・一番小さいブロック(`show nat64 map-t domain` から読む変種あり) | RFC 7597 付録 A・`expMIG-n7e.log` |
| `map_len` | 瞬発 | 計算 | ルールの長さ・EA ビット・共有比・エンド ユーザ プレフィックス・収容できる CE の数 | RFC 7597 §5.2 |
| `nat64_embed` | 瞬発 | 計算 | RFC 6052 の埋め込み(/32〜/96・ビット 64〜71 を飛ばす・逆向き) | RFC 6052 §2.4 の例・`expMIG-n3b.log`・n7e(DMR の /64) |
| `nat64_pref` | 瞬発 | 計算 | 変換用プレフィックスの制約(既知のプレフィックスとプライベート アドレス・長さ・ビット 64〜71) | RFC 6052 §2.2・§3.1 |
| `rov_state` | 思考 | 計算(select・allthat) | RFC 6811 の 3 状態(長すぎる・AS_PATH の中ほど・AS_SET・AS 0・複数の VRP・短い経路・IPv6) | RFC 6811・6483 §4、`expMIG-r3.log` の表と一致 |
| `xlat_pick` | 瞬発 | 計算 | 要件から方式を選ぶ(NAT444・NAT64+DNS64・464XLAT・DS-Lite・MAP-T・MAP-E)。どの要件も外すと決まらない組だけを使う | RFC 6888・6146・6147・6877・6333・7599・7597 |
| `rov_best` | 思考 | 場面 5 | XR の既定・use validity・allow invalid・no best path・受信のポリシー | `expMIG-r3/r4/r4b/r5.log` |
| `rov_ops` | 瞬発 | 場面 5 | iBGP への伝達・拡張コミュニティの値・eBGP から来た時・キャッシュを失った後 | `expMIG-r6/r6b/r8.log`・RFC 8097 |
| `rpki_chain` | 瞬発 | 場面 7 | ROA の署名者・ルータの役・オリジンの偽装・最大長・AS 0・BGPsec | RFC 6480・8210・9319・6483・8205 |
| `nat444` | 瞬発 | 場面 5 | 2 段の変換の読み・CGN モードの `---`・100.64.0.0/10・記録 | `expMIG-n1t.log`・`expXRT19-solved.log`・RFC 6598・6302・6888 |
| `nat64_flow` | 思考 | 場面 4 | DNS64 と NAT64 の流れ・本物の AAAA・IPv4 の直接指定(464XLAT)・IPv4 の側から始める通信 | `expXRT19-solved.log`・`expMIG-n3b.log`・RFC 6147・6146・6877 |

- **正誤に使わない論点**(XR-TRACK §34.1・§34.4・§34.9): IOS XE の ROV の既定(BACKLOG の題にあった「XR と IOS XE の既定」は、文書の自己矛盾が分かったので外した)・
  XR で検証が既定で有効か・NAT44 と NAT64 を同じ IF に置くこと・NAT64 の変換の対象(ICMP)・Fragment Header・IOL の MAP-T CE・BPA の細部・キャッシュを失ってからの秒数。
- **selftest**(1,920 件 NG 0): 図の照合 18・根拠の照合 24・計算の照合 31(実機のパケットの宛先 3 件、v2 のラボの ACL の一致、DNS64 の応答、ROV の表の 14 行、
  RFC 6052 §2.4 の 6 例、RFC 7597 付録 A の例)。`rov_state` は肢ごとに状態を計算し直す。問題側の `leak_lint` の語・肢の長さ・因果も検査。
- **査読**(書き手と別・鍵を見ずに 75 問を解く): 鍵との食い違い 0。直したこと= ①`xlat_pick` で「変換して運ぶ」が NAT64 の戻りの向きにも当てはまり正解が 2 つになる・
  NAT444 の名が CPE の NAT を含むか曖昧 → 要件の文を「加入者側の装置が…送り出す」に、名を「NAT444(CPE と CGN の 2 段)」に、1 つの要件だけで決まる要件を外した
  ②`best_rpl` の前提の不足(10.99.0.0/16 を覆う VRP は無い)③`ops_cache` の見出しの無い図を外した ④互いに否定の肢・捨てやすい肢を替えた
  ⑤用語(フローごと・ポート ブロック・バインディング・AS パス・カプセル化)を読み物にそろえた ⑥言い切りすぎの解説(バインディング・weight と local preference・AS_SET と RFC 9774)。
- **確認済み**: 作業用の複製で `--shape spmig` 12 kind、`speed`・`mixed` の `--only-kinds 'spmig/*'` を生成。稼働中の XRT-19 には触れていない。
- **未確認・未作問**: パックでの図の描画と英訳の機械照合(パックを作っていない)・P1(穴埋め)。
