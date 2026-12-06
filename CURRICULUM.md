# CURRICULUM.md — NW 単元カバレッジ台帳(紙面×ラボ)

**役割**: 4 資格(CCNA 200-301 v1.1 / ENCOR 350-401 v1.2 / ENARSI 300-410 v1.1 / CCIE EI v1.1 Lab)の
ブループリントを**単元(unit)** に再編し、単元ごとに「紙面」「ラボ」の作り込み状態を持つ台帳。
`BACKLOG.md` は雑多 TODO(課題単位)、**本台帳は単元単位の到達度**。両者は `BL-` 番号と `U-` 番号で相互リンクする。

制定: 2026-09-21(ユーザ指示「ブループリントで抜けている単元を紙面・ラボ両方で洗い出し、単元ごとに作り込む」)。
ブループリント原典(Cisco 公開 PDF の抽出テキスト)は `private/blueprints/` に保管(取得 2026-09-21)。
ENCOR は **v1.2(2025)** を正とする(v1.1 との差= 無線が全面削除・PTP 追加・MSDP/bidir 追加・
Catalyst Center の AI ワークフロー追加・ハードウェア/ソフトウェアスイッチング項の削除)。

## 運用ルール

1. **更新タイミング**: 紙面ファミリ・ラボ生成器・固定問題が「実機検証済・出題可」になった時
   (= `problems/CATALOG.md` へ追記するのと同じタイミング)に、該当単元の紙面/ラボ欄と「資産」欄を更新し、
   §5 の作り込み記録に 1 行追記する。
2. **着手時**: 単元を作り込み始めたら、まず BACKLOG に `BL-` を起票(または既存行を更新)し、
   本台帳の該当行「関連BL」に番号を書く。台帳の行に作業ログは書かない(BACKLOG/design.md へ)。
3. **段階**(2026-09-21 ユーザ合意・単元ごとにこの順で埋める):
   - 紙面 **P1**= 網羅的な解説穴埋め(shape=cloze・単元の知識項目表 `curriculum/<U>-<名>.md` を全セクション被覆して初めて ◎)
     → **P2**= 試験形式の選択問(問題集/Cisco 調・既存の shape 群)
   - ラボ **L1**= 最小限の基本形の構築(難 2・2〜4 台) → **L2**= 実務規模の構築(要件書駆動・難 4) → **L3**= 実務規模の TS(生成器・難 4〜5)
     → **L4**= 他単元との組合せ・応用(連鎖 TS・キャンパス等)
   - **対象の絞り**: P1/P2 と L1 は全単元。L2/L3 はブループリントが configure/verify/troubleshoot 級の単元だけ
     (describe 級・実機不可は `—`)。L4 は機会があれば。L2 と L3 は同じ盤面を共有してよい(構築問と `--broken` TS を 1 生成器から)。
4. **判定の物差し**(段階ごと):
   - `◎` 厚い= 生成器または複数ファミリがあり、故障種/kind が 6 以上・seed で盤面が変わる
   - `○` ある= 出題可の資産が 1 本以上あるが kind/故障種が少ない、または固定問題のみ
   - `△` 薄い= 他単元の副産物・1 kind・PoC 止まり・設計書のみ
   - `✗` 空白= 資産なし
   - `—` 対象外/実機不可(紙面のみ受け皿、または本 PJ の範囲外と決めたもの)
5. **範囲**: 4 資格のブループリント外でも、掲載単元に関連するものは範囲内(例: IS-IS の AD、
   VyOS/FRR/Junos での同一単元、Linux 側 DNS/DHCP/RADIUS)。「周辺」列に書く。
6. **PVT 系**は本台帳に出自を書かない(`private/CATALOG.md` 参照とだけ書く)。
7. **機械可読の対応表**: 単元→紙面 shape/kind・ラボ genre/ID は `topologies/units.yml`(BL-213)。
   パックは `scripts/pack.sh new --profile ccna|encor|enarsi|ccie|vendor|U-xx,…` でこの表から範囲を絞る。
   資産を足したら units.yml の該当単元にも 1 行足す(台帳の「資産」欄と同時)。
8. **年次見直し**: ブループリント改版時に `private/blueprints/` を更新し、§4 の対応表を差し替える。

凡例(段階列)= P1 穴埋め / P2 選択問 / L1 最小構築 / L2 実務構築 / L3 実務 TS / L4 複合。凡例(資格列)= 該当項番。`(d)`= describe/explain 級(知識のみ・紙面が主戦場)、無印= configure/verify/troubleshoot 級。

## 1. 単元カバレッジ表

### A. L2 / キャンパススイッチング

| U | 単元 | CCNA | ENCOR | ENARSI | CCIE | P1 | P2 | L1 | L2 | L3 | L4 | 資産(現状) | 抜け・薄い点 | 関連BL |
|---|------|------|-------|--------|------|----|----|----|----|----|----|-----------|-------------|--------|
| U-A1 | VLAN/トランク(802.1Q・native・DTP・VTP・pruning・voice VLAN) | 2.1 2.2 | 3.1.a | — | 1.1.c | ✗ | ✗ | ○ | ○ | △ | ○ | CAMPUS-TS-01 内(vtp transparent)・**L4= gen_enterprise.py(GEN-ENT・拠点構築)**・PVT 構築問 2 本(DTP/VTP/許可 VLAN・6 台／VTP プルーニング・2 台・private/CATALOG.md 参照) | 専用問なし。DTP/native 不一致・VTP 事故・allowed vlan 絞りの TS が空白 | BL-225 BL-231 |
| U-A2 | EtherChannel(LACP/PAgP/static・L2/L3・負荷分散・misconfig guard) | 2.4 | 3.1.b | — | 1.1.d | ✗ | ✗ | ○ | ✗ | ○ | ○ | ENCOR-LAG-01/LAG-TS-01・gen_l2_troubleshoot・**L4= gen_enterprise.py(GEN-ENT・拠点構築)**・PVT 構築問 1 本(PAgP/ネゴなし/負荷分散/L3・4 台・private/CATALOG.md 参照) | 紙面ゼロ。misconfig guard 未 | BL-003 BL-225 BL-244 |
| U-A3 | STP(PVST+/RSTP/MST・root/port priority・cost・timers・PortFast/BPDU guard/filter・loop/root guard) | 2.5 | 3.1.c | — | 1.1.e | ◎ | ◎ | ◎ | ◎ | ◎ | ◎ | **L1〜L4= gen_stp.py(build L1・build L2・ts・--world mst= MST+旧機境界・**--world 3tier= 3 層キャンパス 構築/TS(難5・BL-221)・保護機構の記述方式 port/global/any(BL-222)**)**・**L3= gen_stp.py(GEN-STP・故障 10 種・E2E 済)**・**P1= cloze_kb_stp.py 6 セクション(t_basics/t_rstp/t_modes/t_tuning/t_guard/t_read 世界)・知識項目表 curriculum/U-A3-stp.md 47+5 項目**・**P2= gen_paper_stp.py 10 kind(瞬発 s_basic/s_rstp/s_modes・思考 s_elect/s_read/s_mst/s_tuning/s_guard/s_ts/s_rolemap=全ポート記入・計算器 stp_model.py)**・照合表 curriculum/U-A3-stp.sources.md・CAMPUS-TS-01 内・PoC 済(poc/stp 第1・2回)・PVT 構築問 3 本(802.1D= タイマー/UplinkFast/BackboneFast/グローバル PortFast・BPDU フィルタ/ルートガード／Rapid PVST+= 下流を触らず VLAN 別に上りを振り分け／MST= 2 リージョン・CIST ルートとリージョナルルート・いずれも IOSvL2 6 台・private/CATALOG.md 参照) | ラボは L1〜L4 完了(2026-09-22)。実行中の pvst→rapid 移行は IOL が不安定で出題しない。P2 未被覆= #10 TCN・#51 誤接続・summary 読解。構築の要件構成が固定(BL-220)・盤面が DS2+AS2 の 1 系のみ=難2 と難5 の段が無い(BL-221) | BL-076 BL-214 BL-216 BL-220 BL-221 BL-226 BL-227 BL-245 |
| U-A4 | スイッチ管理(MAC テーブル・errdisable recovery・L2 MTU・CDP/LLDP・UDLD) | 1.13 2.3 | — | — | 1.1.a 1.1.b | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | なし | errdisable 復旧・UDLD・CDP/LLDP 読解はすべて空白 | — |
| U-A5 | L2 セキュリティ(DHCP snooping/option 82・DAI・IPSG・port security・storm control・PVLAN・VACL/PACL) | 5.7 | — | — | 4.2.a | ✗ | ✗ | ○ | △ | ✗ | ✗ | ENCOR-VACL-01/02 | VACL 以外空白。**ioll2 のデータプレーン遮断が不発の前例**(IPv6 FHS)→ DHCP snooping/DAI/IPSG は PoC で可否を先に確認 | — |
| U-A6 | FHRP(HSRP/VRRP/GLBP・IPv6 RS/RA 冗長・track 連携) | 3.5 | 3.3.c | — | 4.5.a | ✗ | ○ | ○ | ○ | ✗ | ○ | ENCOR-FHRP-01・UM2-BUILD・CAMPUS-TS・**P2= gen_paper_fhrp.py(h_path 往路/復路の全記入・h_acl SVI ACL 込み)**・**L4= gen_enterprise.py(GEN-ENT・拠点構築)** | P1(穴埋め)無し。VRRP/GLBP・IPv6 HSRP・track が未 | BL-228 BL-225 |
| U-A7 | トラフィックキャプチャ(SPAN/RSPAN/ERSPAN・Embedded Packet Capture) | — | 4.3 | — | 4.7.a | ✗ | ✗ | ○ | ✗ | ✗ | ✗ | ENCOR-SPAN-01/RSPAN-01 | ERSPAN・EPC 未。「答えが pcap の中にしかない」TS は構想のみ | BL-062 |

### B. ルーティング基礎・経路制御

| U | 単元 | CCNA | ENCOR | ENARSI | CCIE | P1 | P2 | L1 | L2 | L3 | L4 | 資産(現状) | 抜け・薄い点 | 関連BL |
|---|------|------|-------|--------|------|----|----|----|----|----|----|-----------|-------------|--------|
| U-B1 | 経路表/転送判断(AD・最長一致・メトリック・GW of last resort・static/floating・v4/v6) | 3.1 3.2 3.3 | — | 1.1 | 1.2.a 1.2.b | △ | ○ | ○ | — | ✗ | — | rtbasic・ring AD 世界・cloze order(AD 表)・各ラボ | IPv6 static/floating の紙面・「static のマルチキャスト」は周辺 | — |
| U-B2 | ルートフィルタ/route-map/prefix-list/distribute-list/offset-list | — | 3.2.b | 1.2 | 1.2.g | ✗ | ◎ | ○ | ◎ | ◎ | ◎ | chain/ring/ospfv3pl/name_clash・RTCTL・道場 | 飽和 | — |
| U-B3 | 再配送(全プロトコル・ループ防止・タグ・seed metric) | — | — | 1.3 1.4 | 1.2.h | ✗ | ◎ | ○ | ○ | ◎ | ◎ | 7 shape・gen_redist_field ほか | 飽和(**主役でない=現状維持**) | BL-117 |
| U-B4 | 集約(EIGRP summary/leak-map・OSPF range/summary-address・BGP aggregate/as-set/suppress-map・auto-summary) | — | 3.2.b | 1.5 | 1.3.e 1.5.e | ✗ | ○ | ○ | ✗ | △ | ✗ | leakmap・eigrpkb autosum・ospfv3pl summarize・GEN-AGG・BGP-AGGREGATE-01 | BGP aggregate の as-set/suppress-map/attribute-map・OSPF summary-address(ASBR 側)の紙面 | BL-096 BL-117① |
| U-B5 | PBR(IPv4/IPv6・local policy・set ip next-hop verify-availability) | — | 3.2.d(d) | 1.6 | 1.2.c | ✗ | ○ | ○ | ○ | ✗ | ✗ | pbr 紙面・ENCOR-PBR-01/02 | IPv6 PBR・track 連携 PBR | BL-037 BL-082 |
| U-B6 | VRF-Lite / VRF-aware ルーティング / VRF 間リーク(route-map・VASI) | 1.12(d) | 2.2.a | 1.7 1.9 1.11 | 1.2.d 1.2.e 1.2.f | ✗ | ✗ | ○ | ○ | ◎ | ○ | VRF-LEAK/VRF-TS/VRF-NAT・EIGRP-VRF・H 型(private)・VRFMAZE | **紙面ゼロ**(1.7 明示)。VASI・BGP 版 H 型未 | BL-117④ BL-102② |
| U-B7 | BFD(各プロトコル・timers・echo) | — | — | 1.8(d) | 1.2.j | ✗ | △ | ○ | — | ✗ | — | bfd variant(12 問)・svc bfd kind(1) | 紙面ゼロ(describe 級=紙面向き)。OSPFv3/BGP の bfd 変種 | BL-035 |
| U-B8 | ルーティング認証(OSPF/EIGRP/BGP/RIP・key chain・SHA) | — | — | 1.9.b 1.10.b 1.11.b | 1.2.i | ✗ | ○ | ○ | — | ○ | ✗ | ospfdbg auth_*・bgpdbg pw_*・OSPF-AUTH-01・複合 TS | EIGRP 認証の紙面・key chain ローテーション・OSPFv3 IPsec 認証の紙面 | — |
| U-B9 | L3 MTU / パス MTU(OSPF MTU・GRE/IPsec・MPLS コア) | — | — | — | 1.2.k | △ | △ | ✗ | — | △ | ✗ | ospfdbg mtu・cloze d_ MTU | MPLS コア MTU ブラックホール TS・tcp adjust-mss の効果採点 | BL-053 |

### C. EIGRP

| U | 単元 | CCNA | ENCOR | ENARSI | CCIE | P1 | P2 | L1 | L2 | L3 | L4 | 資産(現状) | 抜け・薄い点 | 関連BL |
|---|------|------|-------|--------|------|----|----|----|----|----|----|-----------|-------------|--------|
| U-C1 | 隣接/認証/K 値/AS/パッシブ(EIGRP 版 debug 読解) | — | 3.2.a | 1.9.b | 1.3.a | ✗ | ✗ | ○ | — | ◎ | ✗ | gen_eigrp_complex_ts・H 型 | **ospfdbg/bgpdbg はあるのに eigrpdbg が無い** | — |
| U-C2 | ベストパス(RD/FD/FC/successor/FS・classic/wide metrics) | — | 3.2.a | 1.9.c 1.9.f | 1.3.b | ✗ | ○ | ○ | — | ✗ | ✗ | pref(fc/fs/variance 4 kind)・ENCOR-EIGRP-VARIANCE-01 | wide metrics(named mode 64bit・`metric rib-scale`)・トポロジ表読解 | — |
| U-C3 | stub / leak-map / query 境界 / SIA / graceful shutdown | — | — | 1.9.d | 1.3.c 1.3.e | ✗ | △ | ✗ | ✗ | ○ | ✗ | leakmap 紙面・ENARSI-EIGRP-SIA-01 | stub の紙面(receive-only/connected/summary)・SIA 紙面・graceful shutdown | BL-096 |
| U-C4 | named mode / AF / VRF / PE-CE | — | — | 1.9 | 1.3.d | ✗ | ○ | ○ | ✗ | ◎ | ✗ | eigrpkb named_mode・EIGRP-VRF-01・gen_eigrp_vrf_ts・H 型 | PE-CE(MPLS 内 EIGRP・SoO) | BL-070③ BL-052 |
| U-C5 | 負荷分散(ECMP/variance/maximum-paths) | — | 3.2.a | 1.9.e | 1.3.b | ✗ | ○ | ○ | — | ✗ | — | pref variance_*・VARIANCE-01 | — | — |
| U-C6 | EIGRPv6 | — | — | 1.9.a | — | ✗ | △ | ✗ | ✗ | ○ | ✗ | v6redist・gen_eigrpv6_complex_ts | 紙面は再配送文脈のみ | BL-033 |

### D. OSPF

| U | 単元 | CCNA | ENCOR | ENARSI | CCIE | P1 | P2 | L1 | L2 | L3 | L4 | 資産(現状) | 抜け・薄い点 | 関連BL |
|---|------|------|-------|--------|------|----|----|----|----|----|----|-----------|-------------|--------|
| U-D1 | 隣接/認証(hello/dead・area・MTU・nettype・auth・RID 重複・prio 0・passive・単方向) | 3.4 | 3.2.b | 1.10.b | 1.4.a | ✗ | ◎ | ○ | ○ | ◎ | ○ | ospfdbg 12 変種・GEN-TS・OSPF-MADJ-01・OSPF-AUTH-01 | 飽和 | — |
| U-D2 | ネットワーク種別/エリア種別/ルータ種別/仮想リンク/LSA タイプ | 3.4 | 3.2.a 3.2.b | 1.10.c | 1.4.c | ✗ | △ | ○ | ✗ | △ | ✗ | ospfdbg nettype/stub・OSPF-STUB/NSSA-01・MADJ | **LSA タイプ読解(LSDB)・仮想リンク・totally stubby/NSSA の紙面**が薄い(cloze 次候補) | — |
| U-D3 | パス選好(intra>inter>E1>E2・cost・forward metric・FA) | — | 3.2.a | 1.10.d | 1.4.d | ✗ | ○ | ✗ | ✗ | ○ | ✗ | pref(OSPF 4 kind)・GEN-PATH | forwarding address 罠 | BL-029 |
| U-D4 | OSPFv3 / AF 方式 / IPv6 | — | 3.2.b | 1.10.a | 1.4.b | ✗ | ○ | ○ | ○ | ○ | ✗ | ospfv3pl・v6redist・OSPFV3-01/AREA-01・gen_ospfv3_complex_ts | OSPFv3 AF 方式 vs 従来構文の混在は紙面未 | BL-035 |
| U-D5 | 最適化(default-information originate・stub router max-metric・LSA throttle/SPF tuning・prefix suppression・GTSM・graceful shutdown) | — | — | — | 1.4.e 1.4.f | ✗ | ✗ | ✗ | — | ✗ | ✗ | なし | **CCIE 帯の完全空白** | — |
| U-D6 | 集約・フィルタ(area range・summary-address・filter-list・dl in) | — | 3.2.b | 1.5 | 1.2.g | ✗ | ○ | ○ | ✗ | ○ | ✗ | ospfv3pl・GEN-AGG・GEN-TWIST | — | — |
| U-D7 | OSPF×VRF / PE-CE(sham-link・DN bit・domain-id・capability vrf-lite) | — | — | 1.7 | 1.2.e | ✗ | ✗ | ○ | ✗ | ○ | ✗ | VRFLITE-DNBIT-01・H 型 OSPF 版(private) | sham-link/backdoor 族は設計書のみ | BL-140 |

### E. BGP

| U | 単元 | CCNA | ENCOR | ENARSI | CCIE | P1 | P2 | L1 | L2 | L3 | L4 | 資産(現状) | 抜け・薄い点 | 関連BL |
|---|------|------|-------|--------|------|----|----|----|----|----|----|-----------|-------------|--------|
| U-E1 | 隣接/認証(update-source・multihop・ttl-security・peer group/template・dynamic neighbor・4-byte/private AS・timers・active/passive・states) | — | 3.2.c | 1.11.b | 1.5.a | ✗ | ○ | ○ | ✗ | ◎ | ○ | bgpdbg 6 変種・gen_bgp_complex_ts 26 故障・ENARSI-BGP-01 mh-auth | peer group/template・dynamic neighbor・ttl-security・timers・4-byte AS 表記(asdot)は両方薄い | BL-061 |
| U-E2 | ベストパス/属性(weight/LP/origin/MED/AS-path・multipath・deterministic-med) | — | 3.2.c | 1.11.c | 1.5.b | △ | ○ | ○ | ○ | ◎ | ✗ | bgpbest 10 kind・cloze order・BGP-POLICY-01・ring・GEN-BGPBEST | multipath(iBGP/eBGP)・always-compare-med・deterministic-med | — |
| U-E3 | ポリシー(in/out フィルタ・community std/ext・conditional advertisement・ORF・multihoming) | — | — | 1.11.e | 1.5.c | ✗ | △ | ○ | ✗ | ○ | ✗ | bgppol 2 kind・BGP-COMM-01・ring prefix_steer・道場 | **conditional advertisement・ORF・extended community(MPLS 外)・multihoming 設計**が空白 | BL-060 |
| U-E4 | AS-path 操作(local-as・allowas-in・remove-private-as・prepend・regexp) | — | — | 1.11.e | 1.5.d | ✗ | △ | ○ | ✗ | ✗ | ✗ | 道場 aspath・L3VPN-05 allowas-in・mpls as-override | local-as/remove-private-as 両方空白・regexp は道場のみ | — |
| U-E5 | RR / スケール(cluster・originator・RR 配下の next-hop) | — | — | 1.11.d | 1.5.e | ✗ | ✗ | ✗ | ✗ | ○ | ◎ | GEN-BGPRR・GEN-CHAIN | 紙面ゼロ(1.11.d 明示) | — |
| U-E6 | 集約(aggregate-address・as-set・summary-only・suppress/unsuppress-map) | — | — | 1.5 | 1.5.e | ✗ | ✗ | ○ | ✗ | ✗ | ✗ | BGP-AGGREGATE-01 | 紙面ゼロ | — |
| U-E7 | 運用(soft-reconfig/route refresh・dampening・sync・next-hop-self/tracking・clear の要否) | — | — | 1.11.b | 1.5.f | △ | △ | ✗ | ✗ | ○ | ✗ | BGP-SYNC-01・NHSELF-01・cloze 一部 | soft-reconfig/route refresh・dampening の紙面 | BL-004 |
| U-E8 | BGP AF(IPv6・VPNv4/v6)・BGP×VRF-Lite | — | — | 1.11.a 1.11 | 1.5 | △ | △ | ○ | ✗ | ✗ | ○ | BGP-IPV6-01・MPLS 群・mpls 紙面 | H 型 BGP 版・IPv6 eBGP の紙面 | BL-102② |

### F. マルチキャスト

| U | 単元 | CCNA | ENCOR | ENARSI | CCIE | P1 | P2 | L1 | L2 | L3 | L4 | 資産(現状) | 抜け・薄い点 | 関連BL |
|---|------|------|-------|--------|------|----|----|----|----|----|----|-----------|-------------|--------|
| U-F1 | IGMP v2/v3・IGMP snooping/querier/filter・PIM snooping・MLD | — | 3.3.d(d) | — | 1.6.a | ◎ | ✗ | ✗ | ✗ | ✗ | ✗ | **P1= cloze_kb_mcast.py(g_basics/g_igmp/g_l2)**・知識項目表 curriculum/U-F-mcast.md・PoC poc/mcast | P2・ラボが空白。IGMP filter は ioll2 に無い(文書ベース) | BL-077 BL-217 |
| U-F2 | PIM SM/SSM/bidir・RP(static/BSR/Auto-RP)・RPF・boundary・anycast RP(MSDP)・multipath | — | 3.3.d(d) | — | 1.6.b 1.6.c | ◎ | ✗ | ✗ | ✗ | ✗ | ✗ | **P1= cloze_kb_mcast.py(g_pim/g_rp/g_ssm/g_rpf/g_read 世界)**・知識項目表 curriculum/U-F-mcast.md・PoC poc/mcast(PIM-SM/BSR/Auto-RP/SSM/bidir/MSDP 実測) | P2・ラボ L1〜L3 が空白。PIM snooping・PIMv6 anycast・J/P の 3.5 倍は未(資料割れ/未実測) | BL-077 BL-217 |

### G. VPN / トランスポート / オーバーレイ

| U | 単元 | CCNA | ENCOR | ENARSI | CCIE | P1 | P2 | L1 | L2 | L3 | L4 | 資産(現状) | 抜け・薄い点 | 関連BL |
|---|------|------|-------|--------|------|----|----|----|----|----|----|-----------|-------------|--------|
| U-G1 | GRE(p2p・keepalive・MTU/MSS・recursive routing) | — | 2.2.b | — | 3.1 | △ | ✗ | ○ | ✗ | ✗ | ○ | GRE-01/02・WANHA・cloze d_ MTU | 再帰ルーティング(tunnel 自壊)の TS・紙面 | — |
| U-G2 | IPsec(IKEv1/v2・sVTI/crypto map/profile・PSK/証明書・NAT-T) | 5.5(d) | 2.2.b | 2.3.c | 3.3.a | ○ | ✗ | ○ | ◎ | ○ | ○ | cloze d_ IPsec 連鎖/IKE 表・IPSEC-VTI/IKEV2/GREIPSEC-MAP・S2SVPN+D2 | 証明書認証・NAT-T・crypto map hub 折返し | BL-209 |
| U-G3 | DMVPN(Phase 1/2/3・NHRP・spoke-to-spoke・dual hub・IPsec/IKEv2 PSK・EIGRP/OSPF 注意点) | — | — | 2.3 | 3.3 | ○ | ○ | ○ | ○ | ◎ | ○ | dmvpn 紙面 4 kind+cloze d_ 10・PHASE3/DMVPN-BGP/DMVPN-IPSEC・gen_dmvpn_ts 16・wreck | **dual hub**(CCIE 明記)・IPv6 オーバーレイ・per-tunnel QoS が両方空白 | BL-037 |
| U-G4 | MPLS 基礎(label stack・LSR・LSP・LDP・mpls ping/traceroute) | — | — | 2.1(d) | 3.2.a | ○ | ○ | ○ | ✗ | ○ | ✗ | mpls 紙面 t_/l_・cloze m_ 21・L3VPN-01・GEN-MPLSTS | **LDP の中身が薄い**(session/transport/MD5/IGP sync/label filtering/TTL propagate/mpls ping・traceroute) | BL-021 |
| U-G5 | MPLS L3VPN(RD/RT/VPNv4/v6・PE-CE BGP/OSPF/EIGRP/static・as-override/allowas-in/SoO・extranet・RR・hub&spoke) | — | — | 2.2(d) | 3.2.b | ○ | ○ | ○ | ○ | ◎ | ○ | mpls 紙面 v_/p_・L3VPN-01〜06・gen_mpls_ts(--pece ebgp) | **12 台問が主でパックに載りにくい**(CML 20 上限)→ 5〜7 台版が無い。VPNv6/6VPE・PE-CE OSPF/EIGRP・SoO・VPNv4 RR・Inter-AS・CE 視点 TS が空白 | BL-016 BL-017 BL-018 BL-052 BL-053 BL-070③ BL-140 |
| U-G6 | LISP / VXLAN / EVPN(概念・制御/データプレーン) | — | 2.3(d) | — | 2.1.b | ✗ | ✗ | ○ | ✗ | ✗ | ✗ | SDA-LISP-01・EVPN-VXLAN-01 | 紙面ゼロ(ENCOR describe → 紙面必須) | — |
| U-G7 | SD-WAN(vManage/vBond/vSmart・OMP/TLOC・templates・centralized/localized policy・AAR) | — | 1.2(d) | — | 2.2 | ✗ | ✗ | △ | — | — | ✗ | FGT-SDWAN-01(非 Cisco)・BL-050 PoC 退避中 | **ENCOR describe + CCIE 25% 帯の半分が空白**。紙面(用語・OMP 属性・ポリシー読解)から | BL-050 |
| U-G8 | SD-Access(underlay/overlay・LISP/BGP CP・VXLAN・TrustSec/SGT/SGACL・fabric roles・border handoff/fusion・extended node) | — | 1.3(d) | — | 2.1 | ✗ | ✗ | △ | ✗ | ✗ | ✗ | SDA-LISP-01(ガイド付き) | 紙面ゼロ。fusion router handoff・SGT は空白 | — |

### H. セキュリティ

| U | 単元 | CCNA | ENCOR | ENARSI | CCIE | P1 | P2 | L1 | L2 | L3 | L4 | 資産(現状) | 抜け・薄い点 | 関連BL |
|---|------|------|-------|--------|------|----|----|----|----|----|----|-----------|-------------|--------|
| U-H1 | AAA(RADIUS/TACACS+/local・method list・authorization・accounting・deadtime) | 5.8(d) | 5.1.b | 3.1 | 4.1.b | ○ | ◎ | ○ | ○ | ✗ | ○ | aaa 15 故障 9 形・cloze a_ 9・GEN-AAAGRP/RADIUS・EDGE-HARDEN | **TACACS+ 空白**(ユーザ決定で後回し・tac_plus は Linux で可)・accounting 薄い | BL-103 BL-105 BL-108 |
| U-H2 | IPv4 ACL(standard/extended/named/sequence/**time-based**・object-group・established・適用点) | 5.6 | 5.2.a | 3.2.a | 4.2.b | ✗ | ◎ | ○ | ○ | ✗ | ○ | acl 紙面・ACL 道場・ENCOR-ACL-*・hardmode acl_wall・**L4= gen_enterprise.py(GEN-ENT・拠点構築)** | **time-based ACL 空白**(ENARSI 3.2.a 明記)・適用点主題化 | BL-109 BL-121 BL-225 |
| U-H3 | IPv6 traffic filter | — | — | 3.2.b | 4.2.b | ✗ | ◎ | ✗ | ✗ | ○ | ✗ | aclv6 6 kind・gen_v6addr_ts acl_blocks_ra | — | — |
| U-H4 | uRPF(strict/loose/allow-default/ACL 例外・IPv6 uRPF) | — | — | 3.2.c | 4.2.b | ✗ | ◎ | ○ | ✗ | ○ | ✗ | urpf 紙面・ENARSI-URPF-01・gen_urpf_ts | IPv6 uRPF | BL-031 BL-032 |
| U-H5 | CoPP / CPPr(control plane protection) | — | 5.2.b | 3.3 | 4.1.a | ✗ | ◎ | ○ | ○ | ✗ | ○ | copp 12 kind・COPP-01/02/03 | CPPr(host/transit/cef-exception サブIF)空白 | — |
| U-H6 | IPv6 FHS(RA guard・DHCPv6 guard・binding table・device tracking・ND inspection・source guard) | — | — | 3.4(d) | 4.2.c | ○ | ○ | ○ | ○ | ○ | ✗ | fhs 紙面 3 kind・cloze f_ 9・gen_v6addr_build(fhs) | **source/prefix/destination guard は ioll2 で遮断不発**(文書ベース維持)・IOSvL2 は FHS 非機能 | BL-036 BL-146 |
| U-H7 | デバイスアクセス(line/local user・privilege level・parser view・SSH v2・SCP・HTTP(S)・login block・password 種別) | 2.8 5.3 | 5.1.a | 4.1 | 4.3.a | ✗ | ○ | ○ | ✗ | ✗ | ✗ | svc ssh/copy・aaa line/vty/con/enable・EDGE-HARDEN | privilege level/parser view・login block-for・SCP・HTTPS サーバ・enable secret 種別(type 5/8/9) | — |
| U-H8 | ネットワークセキュリティ設計(NGFW・IPS・endpoint・TrustSec/MACsec・802.1X/MAB/WebAuth) | 1.1.c(d) 5.1 5.2(d) | 5.4(d) | — | — | ✗ | ✗ | △ | — | — | — | ASAv/FGT 問(非 Cisco・周辺) | **ENCOR describe が紙面ゼロ**。802.1X はラボ化候補(FreeRADIUS+ioll2・要 PoC) | BL-041 BL-045 |
| U-H9 | 無線セキュリティ(WPA/2/3・PSK/EAP・WLAN GUI) | 5.9 5.10 | — | — | — | ✗ | ✗ | — | — | — | — | なし | CCNA のみ(ENCOR v1.2 で無線は削除)。実機不可→紙面のみ | — |
| U-H10 | REST API セキュリティ(認証方式・トークン・TLS) | 6.5(d) | 5.3(d) | — | — | ✗ | ✗ | — | — | — | — | なし | 紙面のみの受け皿 | — |

### I. インフラサービス / 運用

| U | 単元 | CCNA | ENCOR | ENARSI | CCIE | P1 | P2 | L1 | L2 | L3 | L4 | 資産(現状) | 抜け・薄い点 | 関連BL |
|---|------|------|-------|--------|------|----|----|----|----|----|----|-----------|-------------|--------|
| U-I1 | NTP(client/server/master/auth/source/stratum)・**PTP** | 4.2 | 3.3.a | — | 4.5.b | ✗ | ○ | ✗ | ✗ | ✗ | △ | svc ntp・EDGE-HARDEN 一部 | NTP 専用 TS ラボ無し・**PTP は ENCOR v1.2 新規で空白**(紙面) | — |
| U-I2 | NAT/PAT(static/dynamic/PAT/policy/VRF-aware/VASI・overlapping) | 4.1 | 3.3.b | — | 4.5.d | ✗ | ✗ | ✗ | ○ | ✗ | ○ | VRF-NAT-01・INTEGRATED-01・S2SVPN D2(overlapping)・**L4= gen_enterprise.py(GEN-ENT・拠点構築)** | **紙面ゼロ**・NAT 専用 TS 生成器無し・VASI 空白 | BL-225 |
| U-I3 | DHCPv4(server/relay/options/client・helper・conflict) | 4.3 4.6 | — | 4.4 | 4.5.c | ✗ | △ | ○ | ✗ | ◎ | ○ | svc light dhcp_helper・DHCP-01・gen_dhcp_ts・(private) リレー連鎖・**L4= gen_enterprise.py(GEN-ENT・拠点構築)** | **紙面が 1 kind のみ**(4.4 は 25% 帯)。ラボ資産の紙面転用が未 | BL-069 BL-225 |
| U-I4 | DHCPv6/SLAAC(stateless/stateful・M/O flag・relay・**PD**) | — | — | 4.4 | 4.5.c | ✗ | ○ | ○ | ○ | ◎ | ✗ | dhcp6 紙面・DHCPV6-01・gen_v6addr_ts/build | PD は両方空白 | BL-034 |
| U-I5 | SNMP v2c/v3(view/group/user・trap/inform・ACL・engineID) | 4.4(d) | 4.1 | 4.2 | 4.3.b | ○ | ○ | ○ | ✗ | ○ | ✗ | svc snmp・cloze s_・gen_snmpv3_ts・Zabbix 構築 | v2c community/ACL の TS・engineID 変更で user 消失の罠 | — |
| U-I6 | ロギング/デバッグ(local/buffered/syslog・severity・timestamps・conditional debug・config change notification・archive) | 4.5(d) | 4.1 | 4.3 | 4.3.c | △ | ○ | ✗ | ✗ | ✗ | ✗ | svc log/archive・ospfdbg/bgpdbg 読解・cloze order syslog | **conditional debug(`debug condition`/`debug platform condition`)** 両方空白・config change logging 空白 | — |
| U-I7 | IP SLA / track / track list(ICMP/UDP jitter/TCP/HTTP・responder・boolean list・threshold) | — | 4.4 | 4.5 | 4.6.a 4.6.b | ✗ | △ | ○ | ○ | ◎ | ○ | svc ipsla_sched/light・IPSLA-01/02・gen_ipsla_ts・WANHA・**L4= gen_enterprise.py(GEN-ENT・拠点構築)** | 紙面が薄い(4.5 は 25% 帯)。track list・jitter/UDP プローブ(responder)空白 | BL-148 BL-225 |
| U-I8 | NetFlow v5/v9 / FNF(record/exporter/monitor/sampler・top-talkers) | — | 4.2 | 4.6 | 4.6.c | ○ | △ | ○ | ✗ | ◎ | ✗ | cloze s_ FNF 4・svc light・FNF-01・gen_fnf_ts | sampler・IPv6 FNF | — |
| U-I9 | EEM(applet・event syslog/cli/timer/track・action) | — | 6.6 | — | 5.2.a | ✗ | ✗ | ○ | ✗ | ✗ | ✗ | ENCOR-EEM-01 | **紙面ゼロ**(ENCOR「applet を構成せよ」→ fix/read 形が要る) | BL-237 |
| U-I10 | Catalyst Center(assurance・device 360・path trace・PnP/LAN automation・AI ワークフロー) | — | 4.5(d) | 4.7 | 2.1.a | ✗ | △ | — | — | — | — | svc dnac 1 kind | 実機不可→**紙面が唯一の受け皿なのに 1 kind** | — |
| U-I11 | QoS MQC(classification/marking・trust boundary・NBAR・policing/shaping・LLQ/CBWFQ/WRED・HQoS・DSCP/CoS map・PHB) | 4.7(d) | 1.4 | — | 4.4 | △ | ✗ | ○ | ✗ | ✗ | ✗ | QOS-CLASS/POLICE/LLQ-01 | **紙面ゼロ**(ENCOR「QoS 設定を解釈せよ」→ read 形が本命)。shaping/WRED/HQoS/NBAR・生成器 | BL-025 BL-026 |
| U-I12 | ファイル/イメージ管理((T)FTP/SCP・copy/archive・boot system・ROMMON・パスワード復旧・ライセンス) | 4.9(d) | — | 4.1.c | — | ✗ | △ | ✗ | — | ✗ | — | svc copy/archive | ラボ無し(IOL で copy tftp/scp は可) | — |
| U-I13 | CEF/RIB/FIB/隣接・スイッチング概念(MAC 学習/フラッディング) | 1.13 3.2 | — | — | — | ✗ | ○ | — | — | — | — | svc cef 3 形 | CCNA の基礎読解(MAC テーブル・フレーム転送)は空白 | — |
| U-I14 | 診断ツール(ping/traceroute 拡張オプション・packet-trace・EPC・IOS-XE data path) | — | 4.1 | 4.3 | 4.7.b | ✗ | ✗ | ✗ | — | ✗ | ✗ | なし | 完全空白(CCIE 4.7.b・cat8000v で可) | BL-062 |

### J. IPv6 基礎

| U | 単元 | CCNA | ENCOR | ENARSI | CCIE | P1 | P2 | L1 | L2 | L3 | L4 | 資産(現状) | 抜け・薄い点 | 関連BL |
|---|------|------|-------|--------|------|----|----|----|----|----|----|-----------|-------------|--------|
| U-J1 | IPv6 アドレス種別/EUI-64/LL/anycast/multicast/prefix/計算 | 1.8 1.9 | — | — | — | ✗ | ✗ | ○ | — | ✗ | — | IPV6-STATIC-01・SLAAC-STATIC-01 | 紙面ゼロ(CCNA 基礎・瞬発枠向き) | — |
| U-J2 | ND/RS/RA/DAD/RA フラグ(M/O/A)・RA 冗長 | — | — | 4.4 | 4.5.a | ○ | ○ | ○ | — | ○ | ✗ | aclv6 nd・fhs・dhcp6 mode・v6addr | — | — |
| U-J3 | IPv6 トンネリング/6PE/6VPE/NAT64(周辺) | — | — | — | — | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | なし | 範囲外寄り(遠期) | BL-021 |

### K. 自動化 / プログラマビリティ / AI

| U | 単元 | CCNA | ENCOR | ENARSI | CCIE | P1 | P2 | L1 | L2 | L3 | L4 | 資産(現状) | 抜け・薄い点 | 関連BL |
|---|------|------|-------|--------|------|----|----|----|----|----|----|-----------|-------------|--------|
| U-K1 | データ形式(JSON/XML/YAML/Jinja)・Python 基礎読解 | 6.7 | 6.1 6.2 | — | 5.1 | ✗ | ✗ | △ | — | — | — | ANSIBLE-04-VARS | 紙面ゼロ(JSON 読解・Python スクリプト読解は ENCOR 明示) | BL-010 |
| U-K2 | REST API(CRUD/verbs/status code/認証)・Catalyst Center API・SD-WAN Manager API | 6.5(d) | 6.4 6.5 | — | 5.3.a 5.3.b | ✗ | ✗ | △ | — | — | — | NETAUTO-03-RESTCONF | **紙面ゼロ**。DNAC/vManage は実機無し→紙面 or DevNet sandbox | — |
| U-K3 | NETCONF/RESTCONF/YANG | — | 4.6 6.3 | — | 4.3.a 5.3 | ✗ | ✗ | ○ | ✗ | — | — | NETAUTO-03-RESTCONF | NETCONF ラボ・YANG 読解紙面 | BL-008 |
| U-K4 | オンボックス自動化(EEM Python・guest shell・CLI Python module) | — | — | — | 5.2.b | ✗ | ✗ | ✗ | — | — | — | なし | cat8000v family で可・IOL 不可 | — |
| U-K5 | 構成管理ツール(Ansible 実技・agent vs agentless 比較・Terraform/Puppet/Chef) | 6.6(d) | 6.7(d) | — | — | ✗ | ✗ | ◎ | ○ | — | ○ | ANSIBLE-01〜05・AUTO-OSPF/BGP | 比較紙面ゼロ・netmiko/pyATS | BL-009 BL-011 |
| U-K6 | モデル駆動テレメトリ(gRPC dial-out・on-change subscription) | — | — | — | 5.3.c | ✗ | ✗ | ✗ | ✗ | — | — | なし | 完全空白(cat8000v+telegraf/gNMI で可) | — |
| U-K7 | SDN 概念(overlay/underlay/fabric・CP/DP 分離・NB/SB API)・AI/ML in NetOps | 6.2 6.3 6.4 | 4.5(d) | — | — | ✗ | ✗ | — | — | — | — | なし | 紙面のみ受け皿・CCNA v1.1 で AI 項が新設 | — |

### L. 基礎概念(主に CCNA・紙面のみ)

| U | 単元 | CCNA | ENCOR | ENARSI | CCIE | P1 | P2 | L1 | L2 | L3 | L4 | 資産(現状) | 抜け・薄い点 | 関連BL |
|---|------|------|-------|--------|------|----|----|----|----|----|----|-----------|-------------|--------|
| U-L1 | 構成要素/トポロジ/ケーブル/PoE/インタフェース障害(collision・duplex/speed) | 1.1〜1.4 | 1.1(d) | — | — | ✗ | ✗ | △ | — | — | — | (duplex 不一致は IOSvL2 で再現可・未作問) | 紙面ゼロ | — |
| U-L2 | TCP/UDP・IPv4 サブネッティング/VLSM・private 空間 | 1.5〜1.7 | — | — | — | ✗ | ✗ | — | — | — | — | なし | **サブネット計算ドリル**(瞬発枠の素材) | — |
| U-L3 | 仮想化(hypervisor 1/2・VM・vSwitch・コンテナ)・クラウド/オンプレ | 1.2.f 1.12 | 2.1(d) | — | — | ✗ | ✗ | — | — | — | — | なし | 紙面のみ | — |
| U-L4 | 無線基礎(RF/チャネル/SSID・AP モード/WLC・roaming・GUI) | 1.11 2.6〜2.9 | — | — | — | ✗ | ✗ | — | — | — | — | なし | CCNA のみ・実機不可・紙面のみ | — |
| U-L5 | 高可用設計(2/3 tier・SSO/NSF・冗長)・アーキテクチャ比較 | 1.2 | 1.1(d) | — | — | ✗ | ✗ | — | — | — | — | なし | 紙面のみ | — |
| U-L6 | クライアント OS の IP 確認(Windows/Mac/Linux) | 1.10 | — | — | — | ✗ | ✗ | — | — | — | — | alpine/ubuntu ノードを含むラボ | 紙面のみ | — |

### M. IOS XR(XR トラック・SPCOR 350-501 寄り)

4 資格の表の外。IOS XR を「読み物 → ワークスペースで実践」で学ぶ系列(BL-246)。単元の並びと SPCOR 項番の対応は
[XR-TRACK.design.md](problems/_drafts/XR-TRACK.design.md) §5。資格列は該当なし(`—`)、SPCOR の項番は単元名に書く。

| U | 単元 | CCNA | ENCOR | ENARSI | CCIE | P1 | P2 | L1 | L2 | L3 | L4 | 資産(現状) | 抜け・薄い点 | 関連BL |
|---|------|------|-------|--------|------|----|----|----|----|----|----|-----------|-------------|--------|
| U-M0 | IOS XR 入り方と調べ方(構造・IF 名と既定状態・階層構成・部分表示・ルート表・調べ方。SPCOR 1.2) | — | — | — | — | ✗ | ✗ | ○ | — | — | — | 読み物 `courses/xr/`(M0・日英)・XRT-01 の M0 課題 4 本(学習モード) | 紙面なし(対比表を穴埋めにできる) | BL-246 |
| U-M1 | IOS XR 設定の管理(ターゲット/実行・履歴・ラベル・ロールバック・確認つきコミット・失敗の読み方・排他・全体差し替え) | — | — | — | — | ✗ | ✗ | ○ | — | ○ | — | 読み物 `courses/xr/`(M1・日英)・XRT-01 の M1 課題 7 本(履歴を使った TS・変更の完全な取り消しを含む) | 紙面なし。TS は 1 本(履歴に仕込む変更を増やせば生成器にできる) | BL-246 |
| U-M2 | IOS XR 管理プレーンの保護(タスク ID・タスク/ユーザグループ・describe・MPP・TACACS+ の AAA(方式リスト・送信元・サーバの task 属性・保留)・LPTS・ACL。SPCOR 1.5.a 1.6.b 1.7.b) | — | — | — | — | ✗ | ✗ | ○ | — | — | — | 読み物 `courses/xr/`(M2・日英)・XRT-02 の M2 課題 5 本(学習モード・採点機から実際にログインして許可/拒否を見る) | 紙面なし。TS なし(送信元 IF 抜け・方式リストの順・保留を故障にすれば TS にできる) | BL-246 |
| U-M3 | IOS XR の OSPF(階層 CLI と継承・passive の継承・OSPFv3・スタブ/完全スタブ・range。SPCOR 2.2 2.6) | — | — | — | — | ✗ | ✗ | ○ | — | ○ | — | 読み物 `courses/xr/`(M3・日英)・XRT-02 の M3 課題 3 本(継承した passive の TS を含む) | 紙面なし。NSSA・仮想リンク・認証(キーチェーン)は未作問 | BL-246 |
| U-M4 | IOS XR の IS-IS(NET とエリア・レベルと隣接・p2p と DIS・LSP と TLV・ATT ビットと L2→L1 の漏らし(up/down ビット)・narrow/wide・単一/マルチトポロジ・XR の設定の木(IF の AF が無いと動かない)・漏らしに RPL。SPCOR 2.1 2.6) | — | — | — | — | ✗ | ✗ | ○ | — | ○ | — | 読み物 `courses/xr/`(M4・日英・技術そのものを厚く+2 周目の「さらに深く」= 認証・DIS・要約・エリア アドレス)・XRT-04 の M4 課題 4 本(書きかけの TS・metric-style の食い違いの TS を含む)・XRT-05 の M4 追補 4 本(認証の TS・LAN と DIS・要約・エリアの無停止の付け替え)(XR01 はいずれも XRd) | 紙面なし。オーバーロード ビット・タイマー・BFD・NSF は M7 で拾う計画(IGP は IS-IS に統一・design §19)。再配布・メッシュ グループ・LSP の分割は未作問 | BL-246 |
| U-M5 | IOS XR のルーティング ポリシー言語(eBGP の既定の拒否・set と判定の規則・pass/drop/done・引数と apply・付け所と確認・変更時のコミット検査。SPCOR 2.5) | — | — | — | — | ✗ | ✗ | ○ | — | ○ | — | 読み物 `courses/xr/`(M5・日英)・XRT-03 の M5 課題 4 本(pass の無い方針の TS を含む・XR01 は XRd) | 紙面なし。OSPF/IS-IS 側の付け所・extcommunity は未作問 | BL-246 |
| U-M6 | IOS XR の BGP(設定の木構造・ループバック間 iBGP と next-hop-self・iBGP に既定の拒否が無いこと・再配送に RPL・プリペンドと apply の罠・neighbor-group/af-group と継承の確認・bestpath-compare。★追補(2026-11-21)= 追加パス(能力の交渉と張り直し・selection の advertise/install)・PIC(予備の install・ラベルなしでは予備の出口も要る)・GTSM・MD5/TCP-AO・maximum-prefix・ダンプニング・集約(summary-only/suppress-route)。SPCOR 2.3 2.4(2.4.g 2.4.h)2.6 1.5.b 1.5.c) | — | — | — | — | ✗ | ✗ | ○ | — | ○ | — | 読み物 `courses/xr/`(M6・日英)・XRT-03 の M6 課題 4 本(iBGP の TS を含む・XR01 は XRd)・★追補= 読み物 62〜69(見取り図+3 ページ+付録・日英)・`XRT-17`(XRv9000 1 台+XRd 4 台+IOL 4 台・課題 M6-5〜M6-10)・用語集 glossary/bgp-ops.yml | 紙面なし。コンフェデレーション・マルチパス・BGP の IPv6/VPN は未作問。素振り台のお題は BL-285 | BL-246・BL-257 |
| U-M7 | IOS XR の高可用性(Bundle-Ether と LACP のモード・最低本数・LACP の周期・L2 込みの MTU とハローのパディング・IS-IS に BFD(エコー方式・RFC 6213 で BFD Required)・オーバーロード ビット(手動・on-startup wait-for-bgp)・IS-IS の NSF(ietf/cisco)・BGP のグレースフル リスタート・NSR(RP 2 枚)。SPCOR 2.8) | — | — | — | — | ✗ | ✗ | ○ | — | ○ | — | 読み物 `courses/xr/`(M7・日英)・XRT-06 の M7 課題 5 本(束の TS・OL の消し忘れの TS を含む・XR01 は XRv9000・束の相手は Cat8000v) | 紙面なし。束の上の BFD(BoB/BLB)・NSR・起動時の OL の挙動はラボ化せず読み物だけ(相手の Cat8000v が Port-channel で BFD を持たない・RP 1 枚・NSF 中は on-startup が効かない) | BL-246 |
| U-M8 | IOS XR の MPLS と LDP(BGP フリー コアとラベル・PHP と implicit/explicit null・LDP のディスカバリとセッション・LDP ID と転送アドレス・MD5 認証(ネイバーごと・既定のパスワード)・ラベル割り当ての絞り込み(host-routes)・LDP と IS-IS の同期(16777214・遅延)・セッション保護(targeted hello・ACL・保持時間)・MPLS OAM(LSP ping/traceroute・`mpls oam`)・ラベルと MTU。・Unified MPLS(IGP の分割・境界の 2 インスタンス・BGP ラベル付きユニキャスト・RR の next-hop-self と enforce-modifications・allocate-label・階層型 LSP)。SPCOR 3.1 a/b/c/d/e・1.5.d) | — | — | — | — | ✗ | ○ | ○ | — | ○ | — | 読み物 `courses/xr/`(M8 と M8 Unified MPLS・日英)・XRT-07 の M8 課題 5 本(転送アドレスの TS・MD5 とホスト経路・同期と遅延(採点中に RT01 の LDP を止める)・RT01 だけのセッション保護(採点中に CML のリンク条件)・OAM と explicit-null)(XR01 は XRd)・**紙面 P2= `spcore`**(ldp_sync・ldp_protect・ldp_transport・umpls_stack。2026-11-23・BL-257) | 紙面は P2 のうち同期・セッション保護・転送アドレス・Unified MPLS のラベルだけ(MPLS OAM・LDP の認証とラベルの絞り込みは未作問)。P1(穴埋め)なし。Unified MPLS(3.1.d)は M8 追補 `XRT-08`(2026-10-24・課題 3 本= アクセス網への参加・BGP ラベル付きユニキャストの TS・ループバックだけのラベル)。ラベルの広告/受け入れの絞り込み・LDP の GR・MTU・BGP の FEC の LSP ping はラボ化せず読み物だけ | BL-246・BL-257 |
| U-M9 | IOS XR の L3VPN(VRF・RD・RT の置き場(RT は vrf・RD は BGP)・コミット時の順序の検査(全体の vpnv4 AF・RD が先)・PE-CE の eBGP と RPL・VPNv4 と VPN ラベル(per-prefix 既定・per-vrf)・RT のふるいと Failed RT match・新しい VRF での Route refresh・VPNv4 のルート リフレクタ(AF ごとのクライアント・retain route-target)・as-override(XR は送らない)・site-of-origin・エクストラネット(export route-policy と additive・輸出の方針は落とせない・同じ PE の VRF どうし)・VRF とグローバル(import from/export to default-vrf・advertise-as-vpn・allow-imported-vpn・静的での受け渡し)・Inter-AS オプション A/B/C と CSC(describe)。SPCOR 4.3 a/b・4.1 b/c) | — | — | — | — | ✗ | ○ | ○ | — | ○ | — | 読み物 `courses/xr/`(M9・日英・2026-11-07 に 3 ページ+付録へ書き直し= 何が嬉しいか→仕組み→設定例)・XRT-09 の M9 課題 4 本(拠点 1 の収容・RR の TS と as-override・共有サービス・インターネット)(XR01 は XRv9000・XR02 は XRd)・**紙面 P2= `spvpn`**(l3_stack・owner・lfib= 1 区間のラベルの積み方・ラベルの持ち主・ラベル表の読み。2026-11-07・BL-261 ④) | 紙面は P2 のうちラベルと表の読みだけ(故障の出力から原因を当てる問題は BL-263)。P1(穴埋め)なし。Inter-AS/CSC・PE-CE の OSPF/静的・site-of-origin・import route-policy・ラベルの割り当て方はラボ化せず読み物だけ(やってみる)。横断の見直し= 読み物の章 C0(サービスを並べて見る・組み立て順)+`XRT-13`(白紙から 5 つのサービス・8000V×3+XRv9000) | BL-246 |・BL-261・BL-263 
| U-M10 | IOS XR のセグメント ルーティング(SID の種類= prefix/node・anycast・adjacency・BGP の prefix/peering・binding・SRGB とインデックス・SRLB・N/P/E フラグ・XR の設定の木(IS-IS の AF の segment-routing mpls が先)・小さすぎる SRGB(黙ってラベルを作らない)・LDP との併存(既定は LDP 優先・sr-prefer/sr-label-preferred)・LDP の撤去と同期の消し忘れ(最大メトリック)・SID の衝突(XR と IOS で選ぶ側が違う)・mapping server・TI-LFA(P/Q 空間・P ノードと adj-SID)・BFD と検出時間・microloop avoidance・SR ポリシー(色・終点・候補パス・BSID)・自動ステアリングと色を付ける場所・ODN と affinity・distribute link-state・PCE と PCC(XRd)・disjointness・Flex-Algo・SRv6(describe)。SPCOR 3.3 a〜g) | — | — | — | — | ✗ | ○ | ○ | — | ○ | — | 読み物 `courses/xr/`(M10・日英・やってみる 7 つ)・XRT-10 の M10 課題 5 本(SR への参加と SRGB の TS・LDP の撤去・TI-LFA と microloop・ODN で A だけ迂回・PCE で離した 2 本)(XR01 は XRv9000・XR02 は XRd)・**紙面 P2= `spcore`**(sid_label・sr_prefer・tilfa_stack・srte_stack。2026-11-23・BL-257) | 紙面は P2 のうち SID の計算・LDP との併存・TI-LFA・SR ポリシーのラベルだけ(PCE・Flex-Algo・SRv6・BGP と OSPF の SR は未作問)。P1(穴埋め)なし。Flex-Algo はやってみる(IOL も参加できる= 課題化は 2 周目 BL-257)・SRv6 と mapping server と BGP の SID は読み物だけ。TI-LFA の効き目は状態で採点(欠落は BFD の検出時間に埋もれる) | BL-246・BL-257 |
| U-M11 | IOS XR の L2VPN とキャリア イーサネット(L3VPN との違い・MEF のサービスの型 E-Line/E-LAN/E-Tree/E-Access・AC と疑似回線とクロスコネクト・ラベルの包み方(トランスポート+疑似回線)・targeted LDP と FEC 128(PW ID・MTU・PW タイプ・コントロール ワード)・XR は LDP の設定なしで targeted のセッションを張る・l2transport と rewrite(pop/translate/push・symmetric)・PW タイプ 4/5 と IOS の autosense・AC の MTU の数え方(L2 込み・残すタグ)とポートの MTU・コアの MTU・EVPN-VPWS(EVI・source/target・種類 1 の経路・自動の RD/RT・RR・MTU を比べない)・食い違いの表示(MTU mismatched/PW type mismatched/illegal control word/片側だけ DN/UP で不通)・Q-in-Q と 802.1ad(拾う形= exact・second-dot1q any)・E-LAN(VPLS・EVPN)・マルチホーム(ESI・DF・エイリアシング)・E-Tree・CFM と Y.1731・G.8032・802.1ah(describe)。SPCOR 4.1.a 4.2) | — | — | — | — | ✗ | ○ | ○ | — | ○ | — | 読み物 `courses/xr/`(M11・日英・3 ページ+付録・やってみる 3 つ)・XRT-11 の M11 課題 5 本(LDP の疑似回線/MTU の TS/EVPN-VPWS と RR/EVPN-VPWS の TS/Q-in-Q)(XR01・XR03 は XRv9000・XR02 は XRd)・**追補 XRT-12**(Catalyst 8000V 3 台+IOL 5 台・課題 M11-6〜9= VPLS の TS/EVPN の E-LAN/all-active のマルチホーム/CFM と Y.1731)+読み物の追補 3 ページ(やってみる 4 つ)・**紙面 P2= `spvpn`**(l2_stack・owner・lfib= 1 区間のラベルの積み方・ラベルの持ち主・ラベル表の読み。2026-11-07・BL-261 ④) | 紙面は P2 のうちラベルと表の読みだけ(故障の出力から原因を当てる問題は BL-263)。P1(穴埋め)なし。XRv9000 は VPWS だけ・CFM なし→ E-LAN・マルチホーム・CFM は追補(XRT-12・Catalyst 8000V・design §25)で実践。E-Tree・G.8032・802.1ah は付録だけ。XR⇔IOS XE の EVPN-VPWS はこの環境では通らない。横断の見直し= 読み物の章 C0(サービスを並べて見る・組み立て順)+`XRT-13`(白紙から 5 つのサービス・8000V×3+XRv9000) | BL-246 |・BL-261・BL-263 
| U-M12 | IOS XR のデータプレーンの保護と QoS(DiffServ と IntServ・DSCP と PHB(EF・AF・CS)・信頼の境界・EXP(TC)と E-LSP/L-LSP・既定の写し(DSCP の上位 3 ビット→積むラベル全部)・MQC(class-map/policy-map・end-class-map・match-all)・imposition/topmost・qos-group(入力で付けて出力で読む)・1 クラスの印は 2 種類まで・3 つのモデル(ユニフォーム・パイプ・ショート パイプ)・PHP で付け替えが消える→ explicit null・TTL のモデル(ip-ttl-propagate)・ポリサ(1 速度 2 色・2 速度 3 色・付け替え・既定のバースト)・シェーパとキュー・優先と上限・階層の QoS・WRED・uRPF(厳格/緩い/allow-default)・インフラ ACL(4 部構成・hardware-count・object-group)・RTBH(宛先・送信元・no-export・BLACKHOLE)・set next-hop discard と uRPF の Null0 への再帰・ABF・FlowSpec・MACsec・DS-TE(MAM/RDM)・CBTS/PBTS・IPv6 のフロー ラベル(describe)。SPCOR 1.4・1.7・4.5) | — | — | — | — | ✗ | ✗ | ○ | — | ○ | — | 読み物 `courses/xr/`(M12・日英・3 ページ+付録・やってみる 3 つ・設定例 `:::config` 14)・XRT-14 の M12 課題 5 本(信頼の境界とマーキング/2 速度 3 色/出口 PE のユニフォームと整形/uRPF とインフラ ACL/RTBH の TS)(XR01 は XRv9000・RR1 は XRd) | 紙面なし(BL-264 の知識問の題材①= MPLS の QoS のモデル)。XRv9000 の制約= シェーパのキューは 1 個分(遅れでは採点しない)・WRED は数が出ない・MACsec なし・FlowSpec の client 不可・object-group 不可→ WRED・MACsec・FlowSpec・DS-TE・CBTS/PBTS は読み物だけ。公式と実機の食い違い(無ライセンスの 200 kbps と約 4 Mbps)は正誤に使わない | BL-246 |
| U-M13 | IOS XR の自動化とアシュアランス(管理の 3 つの道= 設定する・状態を見る・流れを数える+出来事・モデル/エンコード/プロトコルの 3 層・接続をどちらが始めるか(ダイヤルイン/アウト・ポーリング/プッシュ)・YANG(ネイティブ/統一モデル/OpenConfig・deviation)・NETCONF(SSH 830・hello と能力・candidate と commit・確認つきコミット・コミット履歴の Line netconf)・RESTCONF(IOS XE・HTTPS・権限 15・XR に無い)・外部スクリプトの読解・gRPC/gNMI(Capabilities/Get/Set/Subscribe・JSON_IETF だけ・ONCE/SAMPLE/ON_CHANGE)・テレメトリのダイヤルアウト(センサー/宛先グループ・サブスクリプション・Resolved/NA/Active・TCP/gRPC/TLS)・TLS と相互 TLS(ems.pem・ca.cert・dialout.pem・emsd の再起動・名前の照合)・NetFlow/IPFIX(フロー キャッシュ・タイムアウト・テンプレート・IOS XE の FNF・XR の exporter-map は参考)・SNMP(v2c と ACL・v3 の USM/VACM・エンジン ID・トラップ/インフォーム・通知のビュー)・NSO・Ansible/Terraform・セキュア ZTP(describe)。SPCOR 5.1〜5.10) | — | — | — | — | ✗ | ✗ | ○ | — | ○ | — | 読み物 `courses/xr/`(M13・日英・見取り図+3 ページ+付録)・XRT-15 の M13 課題 6 本(NETCONF/RESTCONF/gNMI の相互 TLS/テレメトリの TS/IPFIX/SNMP の TS)(XR01 は XRd・PE2 は Cat8000V)・出典の照合表 `curriculum/U-M13-automation.sources.md`(108 項目・確定 98) | 紙面なし(BL-264 の照合表から作る)。XR(XRd・XRv9000 26.1.1)に RESTCONF と NetFlow が無い→ PE2 で。公式と実機の食い違い= SNMPv3 の通知のビュー(リファレンスは host が自動で作ると書く・実機は作らない= ユーザ判断待ち・出題しない)・SNMP の帯域内の応答。版固有の癖= SNMP の host の auth→priv が動作に反映されない(出題しない) | BL-246 |
| U-M14 | IOS XR のマルチキャスト(1 本の流れを各リンク 1 部で届ける・グループ アドレス(224/4・239/8・232/8・FF00::/8)・IGMP v1/v2/v3 と MLD(クエリア= 小さいアドレス・XR の既定 v3/IOS XE の既定 v2・ホストの古い版への切り替え)・RPF チェック・PIM-SM(DR= 大きいアドレス・RP・共有ツリー・Register と Decapstunnel・最短パス ツリーへの切り替え(既定は即時)と spt-threshold infinity・下流の IOS の (S,G) の Join)・XR の有効化(multicast-routing の interface all enable・router pim だけでは何も動かない)・静的 RP と一覧・SSM(IGMPv3 の (S,G)・既定 232/8・範囲は置き換え・IOS の ip pim ssm と IGMPv3)・双方向 PIM(DF・(S,G) なし・IOS の bidir-enable)・重なる静的 RP(XR は長い範囲・IOS は大きい RP アドレス)・BSR(候補 BSR は priority の大→ IP の大・候補 RP は最長一致→ priority の小→ハッシュ→ IP の大・既定 XR 192/IOS 0)・Auto-RP(224.0.1.39/40・XR はデンスで流す)・静的と動的の優先(override)・PIMv6 と MLDv2(リンクローカルの DR)・accept-register・切り分け(受信者から根へ・新しいグループで測る)・Assert・MSDP/Anycast RP・mVPN(describe)。SPCOR 4.4 a/b) | — | — | — | — | ✗ | ✗ | ○ | — | ○ | — | 読み物 `courses/xr/`(M14・日英・見取り図+3 ページ+付録)・XRT-16 の M14 課題 6 本(PIM-SM と静的 RP/共有ツリーに留める/SSM/双方向 PIM/BSR/IPv6 の TS)(XR は XRd 4 台・PE4 は IOL) | 紙面なし。mVPN は SPRI(BL-256)の段で。XRd のマルチキャストの転送は文書に記述なし(実機だけが根拠)。公式と実機の食い違い・不確か= XR の accept-register で一覧に一致しない Register の扱い(文書に無く実機は通す= ユーザ判断待ち・出題しない)・IOS の bidir-enable の既定(Cat9600 の文書は有効・IOL 17.15 は無効)・Cisco 8000 の文書は双方向 PIM を非対応と書く・querier timeout(文書 120・実機 125)・候補 RP の既定(CR の本文 1・ガイドと実機 192)。素振り台のお題= BL-283 | BL-257 |・BL-283 
| U-M15 | IOS XR のトラフィック エンジニアリング(IGP の最短経路の困りごと・IS-IS の TE 拡張(TLV 22 の sub-TLV・TLV 134)と OSPF の Type 10・TE トポロジ・CSPF(枝刈りと TE metric)・RSVP の Path/Resv とラベル・片方向のトンネル・autoroute/静的経路/FA・明示経路と path-option・帯域・アフィニティ(既定のマスク)・優先度と押しのけ・再最適化・帯域の広告のしきい値・FRR(PLR/MP/NHOP/NNHOP・facility・ラベルの積み方)。SPCOR 3.2) | — | — | — | — | ✗ | ○ | ○ | — | — | — | 読み物 `courses/xr/`(M15・日英・入口+4 ページ+まとめ+付録)・XRT-18(課題 5 本)・紙面 `spcore` の 6 kind・用語集 `glossary/te.yml` | DS-TE は読み物(付録)だけで未測定。故障の切り分け(L3)の課題なし。素振り台は BL-288 | BL-257・BL-288 |
| U-M16 | IPv6 への移行(IPv4 の枯渇と NAT444・共有アドレス空間 100.64/10・CGN モードの表(宛先を持たない)・ペア アドレス・BPA と記録・ステートフル NAT64 と BIB・DNS64・プレフィックスの規定(RFC 6052・WKP の制限)・SIIT と IPv6 のフラグメント ヘッダー・464XLAT・MAP-T(BR の計算・EA ビット・PSID・ポートの範囲・DMR/BMR)・MAP-E・DS-Lite(B4・AFTR)。SPCOR 2.7) | — | — | — | — | ✗ | ○ | ○ | — | — | — | 読み物 `courses/xr/`(M16・日英・入口+3 ページ+まとめ+付録)・XRT-19(課題 3 本)・XRT-20(追補 MAP-E・課題 3 本・読み物 h9〜h9c)・用語集 `glossary/transition.yml`・紙面 `spmig` の 8 kind | 紙面の P1(穴埋め)なし。MAP-T の CE(IOL は変換せず)・DS-Lite(文書に見当たらず)は読み物だけ。素振り台なし(CGN・NAT64・MAP-T は XRd に機能が無い) | BL-257・BL-296・BL-300・BL-301 |
| U-M17 | BGP のオリジン検証(RPKI(ROA・VRP・RTR)・ROV の 3 状態と maxLength・XR(`validation enable`・`use validity`・静的 ROA)と XE の既定の違い・受信時の廃棄・iBGP への伝達(RFC 8097)・BGPsec と ASPA。SPCOR 1.5.e。2026-12-06 に U-M16 から分けた) | — | — | — | — | ✗ | ○ | ○ | — | — | — | 読み物 `courses/xr/`(M17・日英・入口+1 ページ+まとめ+付録)・XRT-21(課題 3 本・M17-3 は TS。中身は元の XRT-19 の M16-4〜6)・紙面 `spmig` の 4 kind・素振り台 8 本(`iosxr-m16.yml`)・用語集は `glossary/transition.yml` に同居 | 紙面の P1(穴埋め)なし。故障の切り分けは M17-3 の 1 本だけ | BL-257・BL-295・BL-296・BL-301 |

## 2. 空白・薄層の一覧(優先順の提案・2026-09-21)

判断軸= ①複数資格にまたがる ②配点帯が大きい ③本人の弱点(2026-08-01 不合格の内訳= Security 36%・VPN 67%・Services 80%)
④既存資産で初速が出る。**A 群= 完全空白で複数資格が要求、B 群= 資産はあるが片翼(紙面 or ラボ)が無い、
C 群= 既存単元の薄い層。**

### A 群: 完全空白(紙面もラボも無い)

| 順 | U | 単元 | 要求資格 | 所見 |
|----|---|------|----------|------|
| A1 | U-A3 | STP(RSTP/MST・guard 系) | CCNA/ENCOR/CCIE | **P1 完了(2026-09-21)・P2 完了(2026-09-22)・L1〜L4 完了(2026-09-22)**。旧記述: L1〜L3(PoC 済 poc/stp・設計書 STP-SERIES.design.md) |
| A2 | U-F1/F2 | マルチキャスト(IGMP/PIM/RP/RPF) | ENCOR(d)/CCIE | **P1 完了(2026-09-22)**・PoC 済(poc/mcast: PIM-SM/BSR/Auto-RP/SSM/bidir/MSDP すべて IOL で可)。残= P2・L1〜L3 |
| A3 | U-I11 | QoS 設定読解(MQC) | CCNA(d)/ENCOR/CCIE | ラボ 3 問あり→紙面 read 形(policy-map を読んで挙動を答える)。ENCOR 1.4 は「解釈せよ」 |
| A4 | U-G7 | SD-WAN(OMP/TLOC/policy) | ENCOR(d)/CCIE 25%帯 | 実機は BL-050 停滞→まず紙面(用語・OMP 属性・ポリシー読解・cloze 向き) |
| A5 | U-D5 | OSPF 最適化(stub router/LSA throttle/prefix suppression/GTSM) | CCIE | IOL で全部可。ospfdbg の変種追加+ラボ故障種追加で安く埋まる |
| A6 | U-A5 | L2 セキュリティ(DHCP snooping/DAI/IPSG/port security/storm control) | CCNA/CCIE | **ioll2 の可否 PoC が先**(FHS の前例)。可なら構築+TS 生成器 |
| A7 | U-A4 | スイッチ管理(errdisable/UDLD/CDP・LLDP/L2 MTU) | CCNA/CCIE | A1/A6 と同じ盤面に故障種として同居させる |
| A8 | U-I14 | 診断ツール(EPC/packet-trace/debug platform condition) | ENCOR/CCIE | cat8000v 必要。BL-062 と合流 |
| A9 | U-K6/K4 | テレメトリ・guest shell | CCIE | cat8000v。優先低(CCIE 着手時) |
| A10 | U-H9/L4 | 無線 | CCNA のみ | 実機不可。CCNA 受験を決めた時に紙面のみ |

### B 群: 片翼が空白(資産の転用で初速が出る)

| 順 | U | 単元 | 空白側 | 所見 |
|----|---|------|--------|------|
| B1 | U-I3 | DHCPv4 | 紙面 | gen_dhcp_ts の 8 故障を紙面 cause/fix/read に転用(4.4・25% 帯) |
| B2 | U-I7 | IP SLA/track | 紙面 | gen_ipsla_ts 13 故障を転用+track list の知識形(4.5) |
| B3 | U-B6 | VRF-Lite | 紙面 | 1.7 明示。VRF-LEAK/H 型の盤面で read/fix(route leak・vrf forwarding で IP 剥がれ) |
| B4 | U-I2 | NAT/PAT | 紙面+専用ラボ | overlapping/policy NAT の read 形・NAT TS 生成器 |
| B5 | U-E5/E6 | BGP RR・集約 | 紙面 | 1.11.d 明示。GEN-BGPRR の故障を紙面化・aggregate as-set/summary-only 読解 |
| B6 | U-I9 | EEM | 紙面 | applet の fix/read(ENCOR 6.6) |
| B7 | U-A2/A6/A7 | EtherChannel・FHRP・SPAN | 紙面 | ラボあり→show 出力読解の read 形 |
| B8 | U-G6/G8 | LISP/VXLAN/SD-Access | 紙面 | ENCOR describe。SDA-LISP/EVPN の実測 show を素材に cloze |
| B9 | U-C1 | EIGRP 隣接 debug 読解 | 紙面 | ospfdbg の EIGRP 版(K 値/AS/認証/passive) |
| B10 | U-B7 | BFD | 紙面 | describe 級・cloze 向き |
| B11 | U-I10/K2 | Catalyst Center・REST API | 紙面 | 実機無し・紙面が唯一の受け皿 |
| B12 | U-K1/K7/L2/L3/L5/J1 | JSON/Python 読解・SDN 概念・サブネット計算・仮想化・IPv6 アドレス | 紙面 | CCNA/ENCOR の知識帯。瞬発枠(speed)の素材に向く |

### C 群: 既存単元の薄い層(層を厚くする)

| 順 | U | 単元 | 薄い層 |
|----|---|------|--------|
| C1 | U-G4/G5 | **MPLS** | LDP の中身(session/transport/MD5/IGP sync/label filter/TTL)・mpls ping/traceroute・**5〜7 台版でパックに載る形**・VPNv6/6VPE・PE-CE OSPF(sham-link)/EIGRP(SoO)・VPNv4 RR・Inter-AS Option A・CE 視点 TS |
| C2 | U-G3 | DMVPN | dual hub(CCIE 明記)・IPv6 オーバーレイ・per-tunnel QoS |
| C3 | U-H2 | ACL | time-based(ENARSI 明記)・object-group・適用点主題化(BL-109) |
| C4 | U-H1 | AAA | TACACS+(tac_plus)・accounting |
| C5 | U-E1/E3/E4 | BGP | peer group/template・dynamic neighbor・ttl-security・conditional advertisement・ORF・local-as/remove-private-as・multipath |
| C6 | U-H7 | デバイスアクセス | privilege level/parser view・login block-for・SCP/HTTPS・secret 種別 |
| C7 | U-H5 | CoPP | CPPr |
| C8 | U-I6 | ロギング | conditional debug・config change notification |
| C9 | U-D2 | OSPF | LSA タイプ/LSDB 読解・仮想リンク・totally stubby/NSSA 紙面 |
| C10 | U-C3 | EIGRP | stub 種別・SIA 紙面・graceful shutdown・wide metrics |
| C11 | U-I4 | DHCPv6 | PD |
| C12 | U-H6 | IPv6 FHS | ハード制約の記録済(source/prefix/dest guard 不発)。紙面で補う |

## 3. 紙面 shape / ラボ生成器 → 単元 逆引き

| 紙面 shape | 単元 | | ラボ生成器/固定問 | 単元 |
|-----------|------|-|------------------|------|
| chain/ring/mploop/riploop/ospfbgp | U-B3 | | gen_redist_field/arena/mp/loop/ripospf/mutual | U-B3 |
| leakmap / eigrpkb | U-B4 U-C3 U-C4 | | gen_route_ctrl・gen_list_dojo | U-B2 |
| ospfv3pl / v6redist | U-D4 U-D6 U-C6 | | gen_troubleshoot/ospf_complex/ospfv3_complex | U-D1 U-D4 |
| ospfdbg / pref(OSPF) | U-D1 U-D3 | | gen_aggregate/pathctrl/twist | U-B4 U-D3 U-D6 |
| pref(EIGRP) | U-C2 U-C5 | | gen_eigrp_complex/eigrpv6_complex/eigrp_vrf | U-C1 U-C4 U-C6 |
| bgpdbg / bgpbest / bgppol | U-E1 U-E2 U-E3 | | gen_bgp_*(troubleshoot/pathts/ring/rrts/complex/bgpbest) | U-E1〜E5 |
| pbr | U-B5 | | gen_chain_ts | U-B3 U-E5 |
| rtbasic / cloze order | U-B1 | | gen_mpls_ts・L3VPN-01〜06 | U-G4 U-G5 |
| mpls / cloze m_ | U-G4 U-G5 | | gen_dmvpn_ts/wreck・DMVPN-* | U-G3 |
| dmvpn / cloze d_ | U-G3 U-G2 | | gen_s2svpn・IPSEC-* | U-G2 |
| aaa / cloze a_ | U-H1 | | gen_aaa_build/radius_build | U-H1 |
| acl / aclv6 / urpf / copp | U-H2 U-H3 U-H4 U-H5 | | gen_urpf_ts・COPP-* | U-H4 U-H5 |
| fhs / cloze f_ / dhcp6 | U-H6 U-I4 U-J2 | | gen_v6addr_ts/build・DHCPV6-01 | U-I4 U-H6 U-J2 |
| svc / cloze s_ | U-I1 U-I5 U-I6 U-I8 U-I13 U-H7 | | gen_snmpv3_ts/fnf_ts/ipsla_ts/dhcp_ts | U-I5 U-I8 U-I7 U-I3 |
| cloze g_ | U-F1 U-F2 | | (マルチキャストのラボは未・PoC 盤面 _POC-MCAST) | U-F1 U-F2 |
| stp / fhrp / cloze t_ | U-A3 U-A6 | | gen_stp(build L1/L2・ts・--world mst・--world 3tier)・CAMPUS-TS-01 | U-A3 |
| speed(型プール 26) | 横断 | | gen_l2_troubleshoot・LAG/FHRP/SPAN/VACL | U-A2 U-A6 U-A7 U-A5 |
| (private) shimen | 横断 | | SDA-LISP/EVPN-VXLAN/UM2/CAMPUS/FGT/ASAv | U-G6 U-G8 U-A6 U-H8 |
| | | | ANSIBLE-*/NETAUTO-03 | U-K5 U-K3 |

## 4. ブループリント原典と改版メモ

| 資格 | 版 | 取得日 | 保管 | 備考 |
|------|----|--------|------|------|
| CCNA 200-301 | v1.1 | 2026-09-21 | private/blueprints/200-301-CCNA-v1.1.txt | 6.4 に AI/ML 項。無線は残る |
| ENCOR 350-401 | **v1.2** | 2026-09-21 | private/blueprints/350-401-ENCOR-v1.2.txt | 無線全削除・PTP 追加(3.3.a)・MSDP/bidir(3.3.d)・Catalyst Center AI(4.5)・HW/SW スイッチング項削除 |
| ENARSI 300-410 | v1.1 | 2026-09-21 | private/blueprints/300-410-ENARSI-v1.1.txt | 1.0 35% / 2.0 20% / 3.0 20% / 4.0 25%(v1.2 は未公開・要再確認) |
| CCIE EI Lab | v1.1 | 2026-09-21 | private/blueprints/CCIE-EI-v1.1-lab.txt | 1.0 30% / 2.0 SD 25% / 3.0 15% / 4.0 15% / 5.0 15% |
| SPRI 300-510 | v1.1 | 2026-10-27 | private/blueprints/300-510-SPRI-v1.1.txt | 1.0 ユニキャスト 35% / 2.0 マルチキャスト 15% / 3.0 ポリシー 25% / 4.0 MPLS・SR 25%(SRv6 を含む)。XR トラックとの突き合わせ= BL-256 |

## 5. 作り込み記録(単元ごとの履歴・新しい順)

| 日付 | U | 段階 | 成果物 | 備考 |
|------|---|------|--------|------|
| 2026-12-06 | U-M16 U-M17 | 分割 | 単元 M16 を IPv6 への移行(M16・XRT-19 は課題 M16-1〜3)と BGP のオリジン検証(M17・新しい XRT-21 に元の M16-4〜6 を M17-1〜3 として写す)に分けた。読み物は章 H0 と I0・紙面 spmig の ROV の 4 kind を U-M17 へ・素振り台の表示を M17 へ | BL-301。XRT-21 の E2E= 白紙 0 → 課題ごと 100・最終 100 → reset で 0 |
| 2026-11-30 | U-M16 | P2 | 紙面 `gen_paper_mcq --shape spmig`(`gen_paper_spmig.py`)= 計算 7 kind+場面 5 kind(26 場面)。units.yml に載せて毎日のパックと `--profile sp` に入る | BL-296。計算は実機の記録(MAP-T のパケット・DNS64・ROV の表)と RFC の例に照合。書き手と別の査読(鍵を見ずに 75 問・食い違い 0)の指摘を反映。設計= SP-PAPER §5 |
| 2026-11-30 | U-M16 | L1 | `XRT-19`(Catalyst 8000V 2 台+XRd 1 台+IOL 7 台+Ubuntu・学習モード・課題 6 本)＋読み物 `courses/xr/`(M16・日英)＋用語集 `glossary/transition.yml` | BL-257。先に PoC(design §34.1〜34.4・盤面 `_POC-XRMIG`)= 8000V で CGN モード・PAP・NAT64・MAP-T の BR が動き、XRd の ROV と IOS XE の既定の差・キャッシュの落ち方を実測。査読(79 件)を受けて課題の値・条件・TS の故障を読み物の設定例と別にした v2 の E2E= 白紙 0 → 模範解だけで全課題 100・誤答 9 種 |
| 2026-12-05 | U-M16 | L1 | `XRT-20`(M16 の追補 MAP-E= 8000V の CE を学ぶ側が設定・BR は据え付け・隣の家は Linux)＋読み物 h9〜h9c(日英) | BL-300。PoC= `_POC-MAPE`・XRT-20 の盤面で E2E(MAPE-LAB.design.md) |
| 2026-11-23 | U-M15 | P2 L1 | `XRT-18`(XRv9000 1 台+XRd 3 台+IOL 4 台・学習モード・課題 5 本)＋読み物 `courses/xr/`(M15・日英)＋用語集 `glossary/te.yml`＋紙面 `spcore` の 6 kind(33 場面) | BL-257。先に PoC(design §33.3・盤面 `_POC-XRTE`)= 3 機種とも RSVP-TE と FRR が動く。E2E= 白紙 0・模範解を逐語で流して各 100・最終 100・誤答 4 種で落ちる。公式と実機の食い違い 2 点(design §33.5b)は出題に使わない |
| 2026-11-23 | U-M8・U-M10 | P2 | 紙面 `gen_paper_mcq --shape spcore`(`gen_paper_spcore.py`)= 思考 `ldp_sync`・`umpls_stack`・`tilfa_stack`・`srte_stack`+瞬発 `ldp_protect`・`ldp_transport`・`sid_label`・`sr_prefer`(場面 20)。units.yml に載せて単元ローテーションへ合流+`--profile sp` | BL-257。CML に触れない。図は PoC の記録の写し(selftest が照合)。公式と実機が食い違う論点は正誤に使わない。設計= SP-PAPER.design.md §4 |
| 2026-11-21 | U-M6 | L1 L3 | 追補 `XRT-17`(XRv9000 1 台(入口 PE1)+XRd 4 台(PE2・PE3・P1・RR1)+IOL 4 台(CE1・X1・X2・T)・学習モード・課題 M6-5〜M6-10)＋読み物 `courses/xr/`(M6 追補・日英・見取り図+3 ページ+付録)＋用語集 `glossary/bgp-ops.yml` | BL-257(2 周目の 2 つ目の一手= SPCOR 2.4.g・2.4.h・1.5.b・1.5.c は読み物に言及が無かった)。先に PoC(design §32.3〜32.4・盤面 `_POC-XRBGP`)= PIC は入口だけでは効かない(ラベルなしなので予備の出口も install が要る)・遠くの PE の故障で XRd の入口は BGP を待った → 入口は XRv9000・素の IPv4 の best-external は公式と食い違うので追加パスで代える(ユーザ判断= 推奨)。実機 E2E= 白紙 0 → 模範解 100(課題ごと・最終 12 項目)。素振り台は BL-285 |
| 2026-11-18 | U-M14 | L1 L3 | `XRT-16`(XRd 4 台+IOL 4 台(PE4 とホスト役 3 台)・学習モード・課題 6 本)＋読み物 `courses/xr/`(M14・日英・見取り図+3 ページ+付録)＋用語集 `glossary/multicast.yml` | BL-257(2 周目の最初の一手= SPCOR に丸ごと無かった 4.4)。先に PoC(design §31.3〜31.5・盤面 `_POC-XRMCAST`= XRv9000×2+XRd×2+IOL)= XRd もマルチキャストを転送する→ XRd だけで組んだ。ラボで分かったこと(design §31.8)= IOS は重なる静的 RP の一覧で大きい RP アドレスを選ぶ(XR は長い範囲)・IOL の bidir-enable は既定で無効・XR の accept-register は一致しない Register を通す(故障は deny が先の並び順に)。採点の道具 `topologies/mcast_probe.py`(確認ごとに乱数のグループ)。実機 E2E= 白紙 0(課題ごと)→ 模範解 100(課題ごと)・逐語の模範解・誤答の判別(RP の一覧なし 60・PE4 に SPT の止めなし 40・PE4 に SSM なし 30・PE4 の一覧の重なり 60・PE4 の priority 既定 30・PE4 の RP の直し忘れ 50)・reset 後 0 |
| 2026-11-10 | U-M13 | L1 L3 | `XRT-15`(XRd 1 台+Cat8000V 1 台+IOL 1 台+Ubuntu の NMS・学習モード・課題 6 本)＋読み物 `courses/xr/`(M13・日英・見取り図+3 ページ+付録)＋照合表 `curriculum/U-M13-automation.sources.md` | BL-246。PoC(design §30.4・§30.9・盤面 `_POC-XRAUTO` と XRT-15)= XRv9000 と XRd に差なし→ XRd/XR に RESTCONF・NetFlow なし→ 8000V/gNMI は JSON_IETF だけ・相互 TLS は ca.cert の差し替え+emsd の再起動・ダイヤルアウトの CA は dialout.pem・XR はダイヤルアウトでクライアント証明書を出さない/SNMPv3 のトラップは通知のビューが無いと出ない(公式と食い違い・出題しない)。採点の道具 `topologies/nms_probe.py`。実機 E2E= 白紙 0 → 模範解 100(課題ごと・最終)・誤答の判別・reset 後 0(design §30.11) |
| 2026-11-07 | U-M12 | L1 L3 | `XRT-14`(XRv9000 1 台+XRd 1 台(RR 兼 RTBH の起点)+IOL 7 台・学習モード・課題 5 本)＋読み物 `courses/xr/`(M12・日英・3 ページ+付録) | BL-246。先に PoC(design §27.3・盤面 `_POC-XRQOS`)= XRv9000 は分類・マーキング・ポリサ・uRPF・ACL・ABF・RTBH(set next-hop discard)が効く/シェーパは量を絞るがキューは 1 個分・WRED は数が 0・MACsec なし・FlowSpec は受けるが当たらない・object-group 不可/PHP で P の付け替えが消える(explicit null)/送信元の RTBH は discard でだけ効く(192.0.2.1 への再帰は緩い uRPF が通す= TAC 116386)。公式と実機の食い違い(200 kbps と約 4 Mbps)は正誤に使わない。採点の道具 `topologies/qos_probe.py`(数を消す→流す→待つ→数える)。実機 E2E= 白紙 0 → 模範解 100(課題ごと)・誤答の判別・逐語・reset 後 0(design §27.7) |
| 2026-11-07 | U-M9・U-M11 | P2 | 紙面 `gen_paper_mcq --shape spvpn`(`gen_paper_spvpn.py`)= 思考 `l3_stack`・`l2_stack`(1 区間のラベルの積み方)+瞬発 `owner`・`lfib`。units.yml に載せて毎日のパックの単元ローテーションへ合流+`--profile sp` | BL-261 ④。盤面は 5 サービスの盤面(11-04)と M9 の盤面(11-07)の実測だけ(図は記録の写し・selftest が照合・線の上は CML の捕獲 13 場面)。故障の読み方は BL-263 へ見送り(ユーザ決定)。設計 XR-TRACK.design.md §26.13 |
| 2026-11-03 | U-M9・U-M11 | L1 | `XRT-13`(Catalyst 8000V 3 台+XRv9000 1 台+IOL 6 台(2026-11-04 に RR を P1 から RR1 へ分離)・白紙から・学習モード・課題 5 本= L3VPN・LDP の VPWS・VPLS・EVPN の E-LAN・EVPN-VPWS)＋読み物の章 C0(サービスを並べて見る・組み立て順・日英) | BL-261。ユーザ申告「MPLS が身についていない」(重点= サービスの違いと組み立て順)を受けた横断の見直し。先に PoC(design §26.5〜26.6・盤面 `_POC-XRSVC`・リンクのキャプチャで線の上のラベルを実測)。実機 E2E= 白紙 0 → 模範解 100・誤答の判別・reset 後 0 |
| 2026-11-01 | U-M11 | L1 L3 | 追補 `XRT-12`(Catalyst 8000V 3 台+IOL 5 台・学習モード・課題 M11-6〜9)＋読み物の追補 3 ページ(E-LAN/EVPN のマルチホーム/イーサネット OAM・日英) | BL-246。§24.5b のユーザ判断(8000V だけの小さなラボで追補)を実装。XR は入らない。基盤= `xe_license.py`・`telnet_keygen.py`・`xr_reset.py` の IOS XE 対応(configure replace)。実機 E2E= 白紙 0 → 模範解 100(課題ごと・最終・逐語)・reset(configure replace)後に白紙 0(4 回)・誤答の判別(M11-6 rewrite だけ 35・メッシュだけ 30/M11-7 拠点 3 を dot1q 30・replication-type なし 0・PE どうしの直接のセッション 85/M11-8 lacp device-id が片側 0・ESI 違い 55/M11-9 CC の間隔が既定 60・ethernet cfm global なし 0)(design §25) |
| 2026-10-29 | U-M10 | L1 L3 | `XRT-10`(XRv9000 1 台+XRd 1 台(RR・PCE)+IOL 9 台・XRT-09 を解き終えた状態から・学習モード・課題 5 本)＋読み物 `courses/xr/`(M10・日英) | BL-246。先に PoC(design §23.4・盤面 `_POC-XRSR`)= IOL 17.15 も SR-MPLS・TI-LFA・Flex-Algo に参加。XR は既定で LDP 優先・LDP を止めても同期の設定が残ると最大メトリック・SRGB の範囲外は黙ってラベルを作らない・ODN は distribute link-state なしで黙って最短経路。公式と実機の食い違い(VRF import で色の set が効く)はユーザ判断で挙動だけ採点。SID の衝突で XR と IOS が別の側を選ぶ(RFC は許す)は読み物だけ。実機 E2E= 白紙 0(課題ごと・最終)→ 模範解 100(課題ごと・最終)・誤答の判別(SRGB を直さない 20・sr-prefer なし 55・同期の消し忘れ 65・素の LFA だけ 20・distribute link-state なし 0・離す条件なし 50・PCE にトポロジなし 25・固定の経路 75)・逐語でも 100・別解(SRGB を範囲で書く・VRF の import で色)100・reset 後に白紙 0。やってみる 7 つは解く側と同じ手順で測った(design §23.8) |
| 2026-11-01 | U-M11 | L1 L3 | `XRT-11`(XRv9000 2 台+XRd 1 台(RR・PCE)+IOL 10 台・XRT-10 を解き終えた状態から・学習モード・課題 5 本)＋読み物 `courses/xr/`(M11・日英) | BL-246。先に PoC 2 つ(design §24.3・§24.5b= 盤面 `_POC-XRL2VPN`・`_POC-XRL2XE`)= XRv9000 は VPWS だけ・CFM なし/XRd は L2 を転送しない/IOL・8000V と XR の EVPN-VPWS はデータが通らない/8000V(ライセンスの段階を上げて)なら E-LAN・VPLS・マルチホーム・CFM が動く。ユーザ判断= XR は VPWS に絞る・XRT-10 の続き・課題 5 本・8000V は別の追補ラボで。実機 E2E= 白紙 0 → 模範解 100(課題ごと・最終・逐語)・誤答の判別(コアに LDP 75・ジャンボだけ外す 0・直接のセッション 65・識別子の入れ違い 75・420 の直し忘れ 65・外側だけ 65・内側の列挙 55)・別解(`mpls ldp` だけ・rewrite なしの Q-in-Q)100・reset 後に白紙 0(design §24.8) |
| 2026-10-27 | U-M9 | L1 L3 | `XRT-09`(XRv9000 1 台+XRd 1 台(RR)+IOL 9 台・XRT-07 を解き終えた状態から・学習モード・課題 4 本)＋読み物 `courses/xr/`(M9・日英) | BL-246。先に PoC(design §22.3〜22.4・盤面 `_POC-XRL3VPN`= XRd/`_POC-XRL3VPNV`= XR01 だけ XRv9000)= 制御プレーンは両機種同じ・XRd の PE はお客さまから受けてラベルを付ける向きと通り抜けで TCP/UDP を壊す→ XR01 は XRv9000。公式と実機の食い違い(アドレスの付いた IF の VRF 変更)はユーザ判断で採点しない。実機 E2E= 白紙 0(課題ごと・最終)→ 模範解 100(課題ごと・最終・逐語)・誤答の判別(RR だけ直す 55・additive なし 85・900 を VRF 全体に 70・advertise-as-vpn なし 65・allow-imported-vpn なし 50)・別解(XR02 の不要な行を消す・RT をすべて set)100・reset 後に白紙 0 |
| 2026-10-24 | U-M8 | L1 L3 | `XRT-07`(XRd 1 台+IOL 3 台の四角形・学習モード・課題 5 本)＋読み物 `courses/xr/`(M8・日英) | BL-246。先に PoC(design §20.4〜20.6・盤面 `_POC-XRLDP`= XRv9000 26.1.1/`_POC-XRLDPD`= XRd 26.1.1)= 同じ手順で全項目一致→ XRd。XRd はラベル付きの通過なら TCP も正常(ラベルなしの通過だけ L4 チェックサムを壊す)。実機 E2E= 白紙 0(課題ごと・最終)→ 模範解 100(逐語でも)・誤答の判別(IF だけ 20・全体の既定パスワードで M8-1 が 40/M8-2 が 50・遅延なし 75・全員に保護 80・`mpls oam` だけ 50・保護なし/同期なしでその課題 0)・別解(IS-IS の auto-config・転送アドレスの明示)100・reset 後に白紙 0 |
| 2026-10-24 | U-M8 | L1 L3 | `XRT-08`(XRd 1 台+IOL 5 台・XRT-07 を解き終えた状態から・学習モード・課題 3 本)＋読み物 `courses/xr/`(M8 — Unified MPLS・日英) | BL-246。PoC(design §21・盤面 `_POC-XRUMPLS`)で XRd のまま成立(ラベル付きで通り抜ける TCP も正常)。★XR の RR は `ibgp policy out enforce-modifications` が無いと反映する経路に next-hop-self が効かず、`allocate-label` が無いとラベル付きで送らない(公式 TAC 文書どおり)。公式の IS-IS ガイドが「1 IF 1 インスタンス」と「共有可」で割れている点はユーザ判断で採点を挙動だけにした。実機 E2E= 白紙 0 → 模範解 100(課題ごと・最終・逐語)・別解(Lo0 を 2 インスタンス)100・誤答(Lo0 なし 40・コアの経路をアクセスへ 80・enforce だけ/allocate だけ 0・送る経路だけ絞る 70)・reset 後 0 |
| 2026-10-23 | U-M7 | L1 L3 | `XRT-06`(XRv9000 26.1.1 1 台+Cat8000v+IOL+非管理スイッチ・学習モード・課題 5 本)＋読み物 `courses/xr/`(M7・日英) | BL-246。先に PoC(design §19.6・盤面 `_POC-XRHA`)= IOL ルータの LACP は壊れている→ 束の相手は Cat8000v。採点で故障を起こす(RT01 のポートを一時停止・CML のリンク条件で loss 100・XR01 で process restart)= `login_probe.py` に ping-loss・log-delta・watch・--fail-link・--post-settle。実機 E2E= 白紙 0 → 模範解 100(逐語でも)・誤答の判別(最低本数だけ 30・LACP の周期だけ 0・OL を外すだけ/on-startup 60 は 70・BFD なしは欠落 22・GR のやり直しなし 40)・reset 後に白紙 0。★XR の rollback は set-overload-bit の形の置き換えを戻さない→ problem.yml の `xr_reset_exec` で入れ直す |
| 2026-10-21 | U-M4 | L1 L3 | `XRT-04`(XRd 1 台+IOL 3 台・学習モード・課題 4 本)＋読み物 `courses/xr/`(M4・日英) | BL-246。先に XRv9000/XRd の比較 PoC(design §17.4)= IS-IS は全出力一致→ XRd。実機 E2E= 白紙 0 → 模範解 100(課題ごとの確認 4 本も同じ)。実測= IF に AF が無いと Disabled・narrow/wide の食い違いで ATT ビットが下りて L1 の既定経路も消える・narrow は 63 に切り詰め・IOS の隣接チェック・XR の既定はマルチトポロジ・IF メトリックは AF ごと |
| 2026-10-22 | U-M4 | L1 L3 | `XRT-05`(XRd 1 台+IOL 3 台+共有セグメント・学習モード・M4 追補 4 本)＋読み物 `courses/xr/`(M4 の 2 周目「さらに深く」・日英) | BL-246。PoC(design §18.5)= XRd でも LAN の DIS 選出が成立・キー チェーンはアルゴリズムと有効期間が無いとコミットは通るが使われない(公式は「設定時に拒否」= 食い違いはユーザ了承のうえ実機に合わせ注記)・レベルなしの lsp-password は RT01 の新しい LSP を捨てる(遅れて効く)・NET の 1 コミット入れ替えで全隣接が張り直される。実機 E2E= 白紙 0 → 模範解 100(逐語でも 100)・誤答 75/0/60 を判別 |
| 2026-10-18 | U-M6 | L1 L3 | `XRT-03` に RT04(社内・OSPF+iBGP)を足して M6 を同居(配点 M5 50 / M6 50)＋読み物 `courses/xr/`(M6・日英) | BL-246。実機 E2E= 白紙 0 → M5〜M6 の模範解 100(課題ごとの確認 8 本も同じ)。実測= apply の後の set が未決の経路を受け入れて漏らす(if apply で防ぐ)・prepend 0 は無効果・running-config は継承値を出さず show bgp neighbor X configuration が出どころを示す |
| 2026-10-18 | U-M5 | L1 L3 | `XRT-03`(XRd 1 台+IOL 3 台・学習モード)＋読み物 `courses/xr/`(M5・日英) | BL-246。先に XRv9000/XRd の比較 PoC(design §14)= RPL/BGP は一致→ XRd を採用。実機 E2E= 作り直したラボで白紙 0 → 模範解 100。実測= set は暗黙の pass・変更は clear なしで効く・付け所のパラメータ数不一致はコミット失敗 |
| 2026-10-18 | U-M3 | L1 L3 | `XRT-02` に RT02 とリンク 2 本を足して M3 を同居(配点 M2 60 / M3 40)＋読み物 `courses/xr/`(M3・日英) | BL-246。実機 E2E= 作り直したラボで白紙 0 → 模範解 100。実測= inheritance detail が継承 passive を注記しない・IPv6 表で OSPFv3 は "ospf 1" 表示 |
| 2026-10-18 | U-M2 | L1 | `XRT-02`(XR 1 台+IOL 1 台+Ubuntu の TACACS+ サーバ・学習モード)＋読み物 `courses/xr/`(M2・日英)＋採点の `exec: local`(`topologies/login_probe.py`) | BL-246 第二弾。実機 E2E= 作り直したラボで白紙 0 → 模範解 100。実測と公式の照合は XR-TRACK.design.md §12 |
| 2026-10-12 | U-M0 U-M1 | L1 L3 | `XRT-01`(XR 1 台+IOL 2 台・学習モード)＋読み物 `courses/xr/`(M0・M1・日英)＋基盤(XR の機器プロファイル・初期設定・履歴の仕込み `xr_bringup.py`・ワークスペースの学習モード) | BL-246 第一弾。領域 M(IOS XR)を新設。実機 E2E= 白紙 0 → M0 後 55 → 全課題後 100。実測の記録は poc/xr/README.md |
| 2026-10-12 | U-A3 | L2 | PVT 構築問 1 本(private/CATALOG.md 参照) | BL-245。MST の 2 リージョン構成(対応表が違えば別リージョン)・CIST ルート・リージョンごとのインスタンスのルート・CIST リージョナルルート。採点はリージョンが 1 つにまとまっていることを実際のルートポートで確認。IOSvL2 実機で白紙 0→模範解 100→誤答 86 |
| 2026-10-12 | U-A3 | L2 | PVT 構築問 1 本(private/CATALOG.md 参照) | BL-245。Rapid PVST+ で、下流スイッチを変更せずに VLAN ごとに 4 本の上りを 1 本ずつ使わせる(上流の VLAN 別ポート優先度とコスト)。IOSvL2 実機で白紙 0→模範解 100→誤答 78。同日、802.1D の 1 本も IOSvL2 へ載せ替え(白紙 0→模範解 100→誤答 96) |
| 2026-10-12 | U-A3 | L2 | PVT 構築問 1 本(private/CATALOG.md 参照) | BL-245。802.1D(VLAN 単位)・転送遅延タイマー・予備ルート・上流側のポート優先度・VLAN 別コスト・グローバル PortFast と BPDU フィルタ/ガード・UplinkFast・BackboneFast・ルートガード。ioll2 実機で白紙 0→模範解 100→別解 100→誤答 96 |
| 2026-10-11 | U-D6 | L1 | `gen_twist.py` v2(GEN-TWIST・資産は既存) | BL-242。中継点でのフィルタで到達性が欠ける盤面を残し、到達性を能動 ping で採点。手段(OSPF のデフォルト)は問題文に書かない。U-B2 にも掛かる |
| 2026-10-12 | U-A2 | L1 | PVT 構築問 1 本(private/CATALOG.md 参照) | BL-244。PAgP の応答側/開始側・ネゴなしの束・負荷分散方式・レイヤ 3 の束。ioll2 実機で白紙 0→模範解 100・プロトコル取り違えの誤解法 68 |
| 2026-10-08 | U-A1 | L1 | PVT 構築問 1 本(private/CATALOG.md 参照) | BL-231。VTP プルーニングの有効化と対象リストの操作(単独/add/none/既定/remove)。中間チェック 4 本。採点は表示形でなく実際に刈られた VLAN で見る。ioll2 実機で白紙 0→模範解 100 |
| 2026-09-30 | U-A1 | L2 | PVT 構築問 1 本(private/CATALOG.md 参照) | BL-231。DTP 4 モード・encap dot1q/isl/negotiate・VTP 伝播・許可 VLAN の only/add/remove/none/except/all。ioll2 実機で白紙 0→模範解 100 |
| 2026-09-27 | U-A1 U-A2 U-A6 U-H2 U-I2 U-I3 U-I7 | L4 | `gen_enterprise.py`(GEN-ENT・エンタープライズ拠点構築・難5・20 ノード)＋`ent_ops.py`(採点前フック=回線切替試験) | BL-225。U-H2 は ACL の実務構築(SVI×送信元 VLAN・境界 WAN/LAN・命名規約)として L2 も ○。E2E 3→100・誤解法 63。残り(ハード・TS・世界 B・パック)= BL-229 |
| 2026-09-27 | U-A6 | P2 | `gen_paper_fhrp.py`(shape fhrp・h_path/h_acl)= U-A6 初の紙面 | BL-228。STP の盤面＋HSRP で往路・復路を全記入・ハードは SVI ACL。実機 PoC(poc/fhrp)で選出・preempt・非対称・ACL の効き方を確定 |
| 2026-09-27 | U-A3 | P2 | `gen_paper_stp.py` に `s_rolemap`(ラボと同じ盤面で全ポートの役割を記入・全空欄一致で正答) | BL-226。表内プルダウン(穴埋め形の UI)・正解は stp_model。試用= PACK-TEST-ROLEMAP。派生案は BL-227 |
| 2026-09-27 | U-A3 | L4 | `gen_stp.py --world 3tier --mode ts`(故障 12 種)＋`--guard-style {port,global,any}`＋パック `stp3ts` | BL-221(T4 TS)・BL-222。PoC 第6回(guard 行の書式・既定と明示の優先関係・3 故障の実挙動)。採点を実効状態へ移行。E2E 4 バッチ＋day0 全て 100 に復帰・方式の取り違えは 90 |
| 2026-09-26 | U-A3 | L4 | `gen_stp.py --world 3tier`(`gen_stp_3tier.py`・3 層キャンパス構築・難5)＋パック `stp3build` | BL-221 の T4。層が 3 つ・保護は方針で与えポートを列挙しない・分配の 36864 で 2 段の負荷分散。実機 E2E 16→100、誤解法 78(MAC 任せ)/82(guard 上下逆) |
| 2026-09-22 | U-A3 | L4 | `gen_stp.py --world mst`(`gen_stp_mst.py`・ts 故障 13 種・build)＋パック `stpts`(pvst/mst 抽選) | BL-076 完了。PoC 第4回(MST 境界・PVST シミュレーション・region 不一致・移行の向き)。全故障 E2E 済 |
| 2026-09-22 | U-A3 | L1 L2 | `gen_stp.py --mode build --level 1/2`＋パック構築ジャンル `stpbuild` | BL-076。E2E L1 23→100・L2 19→100・誤解法降格。持ち込み機器は駐車 VLAN・初期は全台 rapid(IOL の移行不安定を回避) |
| 2026-09-22 | U-A3 | L3 | `gen_stp.py`(GEN-STP・ts モード・故障 10 種・selftest 2200 NG0)＋`stp_ops.py`＋PoC 第3回(poc/stp・4 台盤面) | BL-076。全故障 実機 E2E 済・誤解法降格確認。build(L1/L2)・MST(L4)は同じ生成器の次段 |
| 2026-09-22 | U-F1 U-F2 | P1 | `cloze_kb_mcast.py`(8 kind・selftest 4800 NG0)＋`curriculum/U-F-mcast.md`(41 項目)＋照合表 `U-F-mcast.sources.md`＋PoC `poc/mcast`(IOL 8+ioll2) | BL-217。問題集(Drive)に教材なし= 置かれたら照合追加。実パック初出題は未 |
| 2026-09-22 | U-A3 | P2 | `gen_paper_stp.py`(9 kind・selftest 1280 NG0)＋`stp_model.py`(選出の計算器・実機一致を含む selftest)＋照合表 `curriculum/U-A3-stp.sources.md` | BL-216。作問の裏どりルールの初適用(3 ソース+実機 PoC 第2回)。実パック初出題= 2026-09-22 |
| 2026-09-21 | U-A3 | P1 | `cloze_kb_stp.py`(6 kind・selftest 4320 NG0)＋`curriculum/U-A3-stp.md`(47 項目) | BL-214。初の「知識項目表→穴埋め」型。実パック初出題= 2026-09-22 |
| 2026-09-21 | (台帳) | — | CURRICULUM.md 制定・全単元の初期判定・段階列(P1/P2/L1〜L4)化・units.yml・--profile | BL-212/213。初期判定は CATALOG/生成器/メモリからの棚卸し |
