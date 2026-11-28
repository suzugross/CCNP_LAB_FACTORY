#!/usr/bin/env python3
"""SP コアの MPLS・RSVP-TE・SR(BL-257・単元 U-M8 / U-M10 / U-M15 の紙面)— gen_paper_mcq.py の shape=spcore 素材。

SPCOR 3.1(MPLS)、3.2(RSVP-TE)、3.3(セグメント ルーティング)の論点を、PoC の実機出力を読ませて問う。
CML には触れない(KB ファミリ)。設計= problems/_drafts/SP-PAPER.design.md §4。

kinds:
  ldp_sync(思考・read/allthat)    : 3.1.a LDP と IGP の同期が無いとき・あるときの転送
  ldp_protect(瞬発・select/allthat): 3.1.b セッション保護の状態(Incomplete / Ready / Protecting)
  ldp_transport(瞬発・select)     : 3.1.c ハローは届くのにセッションが張れない(転送アドレス)
  umpls_stack(思考・read)         : 3.1.d Unified MPLS で 1 区間の上を運ばれるラベル
  sid_label(瞬発・select)         : 3.3.a SRGB とインデックスからラベルの値を求める
  sr_prefer(瞬発・select)         : 3.3.b LDP と SR の併存で、どちらのラベルを積むか
  tilfa_stack(思考・read)         : 3.3.d TI-LFA の修復パスで積むラベル
  srte_stack(思考・read)          : 3.3.c SR ポリシーに乗るパケットと乗らないパケットのラベル
  rsvp_flow(瞬発・select)         : 3.2.b Path と Resv の向き、ERO・LABEL_REQUEST・LABEL、ラベルを割り当てる側、PathErr の向き
  te_cspf(思考・read)             : 3.2.a metric・予約済みの帯域・色から CSPF が選ぶ道(または道が無い)
  te_steer(瞬発・select)          : 3.2   autoroute・静的経路・forwarding adjacency の違い
  te_prio(瞬発・select)           : 3.2.b setup/hold の優先度と押しのけ(PathErr の読み)
  frr_stack(思考・read)           : 3.2.c 故障中に PLR の先の区間を運ばれるラベル(リンク保護・ノード保護)
  frr_role(瞬発・select)          : 3.2.c fast-reroute database と tunnels protection の読み

図の出力(EX)は記録(poc/xr/*.log)の行を機械で写したもの。selftest が記録の中に同じ行が同じ順で在るかを照合し、
場面の正解の根拠(proof= 記録の中の文字列)も確かめる(記録が無い環境では照合を飛ばす)。
公式文書と実機が食い違う論点(VRF import での色付け・SID の衝突の決まり方・保護の既定時間)は正誤に使わない。
M15 も同じ: CSPF の同点の決め方の順序・FRR の切り替え時間・帯域の広告のしきい値の一覧・IOS XE の autoroute と FA の併記・
DS-TE・RDM の分離・OSPF の FA(文書の記述が揺れる)・原因が未確定の事象は正誤に使わない。同点の道が残る盤面では「どの道か」を問わず、selftest が CSPF を計算し直して確かめる。

公開 API は gen_paper_spvpn.py と同じ(KINDS/kind_forms/draw/build_choices_*/build_match/question_body/
answer_body/pick_count/CORE/TITLES/selftest)。
"""
import datetime
import glob
import os
import random
import re

KINDS = ["ldp_sync", "ldp_protect", "ldp_transport", "umpls_stack", "sid_label", "sr_prefer", "tilfa_stack", "srte_stack",
         "rsvp_flow", "te_cspf", "te_steer", "te_prio", "frr_stack", "frr_role"]
SPEED_KINDS = ["ldp_protect", "ldp_transport", "sid_label", "sr_prefer", "rsvp_flow", "te_steer", "te_prio", "frr_role"]
THINK_KINDS = ["ldp_sync", "umpls_stack", "tilfa_stack", "srte_stack", "te_cspf", "frr_stack"]
WORLDS = ["-"]
KIND_WORLDS = {k: ["-"] for k in KINDS}
FORMS = {"ldp_sync": {"read", "allthat"}, "ldp_protect": {"select", "allthat"}, "ldp_transport": {"select"},
         "umpls_stack": {"read"}, "sid_label": {"select"}, "sr_prefer": {"select"}, "tilfa_stack": {"read"},
         "srte_stack": {"read"}, "rsvp_flow": {"select"}, "te_cspf": {"read"}, "te_steer": {"select"},
         "te_prio": {"select"}, "frr_stack": {"read"}, "frr_role": {"select"}}
SPEED_FORMS = {"ldp_protect": ["select"], "ldp_transport": ["select"], "sid_label": ["select"], "sr_prefer": ["select"],
               "rsvp_flow": ["select"], "te_steer": ["select"], "te_prio": ["select"], "frr_role": ["select"]}
DIFF = {"ldp_sync": 4, "ldp_protect": 3, "ldp_transport": 3, "umpls_stack": 4, "sid_label": 2, "sr_prefer": 3,
        "tilfa_stack": 5, "srte_stack": 4, "rsvp_flow": 3, "te_cspf": 4, "te_steer": 3, "te_prio": 3, "frr_stack": 5, "frr_role": 3}
TITLES = {"ldp_sync": "LDP と IGP の同期", "ldp_protect": "LDP セッション保護の状態", "ldp_transport": "LDP の転送アドレス",
          "umpls_stack": "Unified MPLS のラベル", "sid_label": "SRGB とプレフィックス SID", "sr_prefer": "LDP と SR の併存",
          "tilfa_stack": "TI-LFA の修復ラベル", "srte_stack": "SR ポリシーのラベル", "rsvp_flow": "RSVP の信号の向き",
          "te_cspf": "CSPF が選ぶ道", "te_steer": "トンネルへの載せ方", "te_prio": "TE の優先度と押しのけ",
          "frr_stack": "FRR の故障中のラベル", "frr_role": "FRR の状態の読み"}
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CORE = {
    "ldp_sync": ("IGP は LDP の状態を知らないので、リンクに LDP のラベルが無くても最短経路としてそのリンクを選ぶ。BGP を持たない P に"
                 "ラベルなしのパケットが届くと、P は宛先の経路を持たず捨てる。LDP と IGP の同期(RFC 5443)を入れると、リンクの LDP が"
                 "そろうまで IGP がそのリンクを最大メトリック(IS-IS のワイド メトリックでは 16777214)で広告し、通信は別の道へ移る。"
                 "隣接は切らないので、LDP が戻れば元のメトリックに戻る。"),
    "ldp_protect": ("LDP のセッション保護は、リンクのハローに加えてループバック宛ての targeted ハローを交換しておき、リンクのハローが"
                    "途絶えてもセッションと受け取ったラベルの束縛を保つ機能。相手が targeted ハローを受け入れなければ成立しない(Incomplete)。"
                    "両方のハローがあれば Ready、リンクのハローが消えて targeted だけで保っている間は Protecting で、保持時間の残りが表示される。"
                    "リンクが戻ったときにラベルを配り直さずに済むので、復旧が速くなる。"),
    "ldp_transport": ("LDP は UDP のハローで相手を見つけ、ハローが示す転送アドレスの間で TCP のセッションを張る。ハローが届いていても、"
                      "転送アドレスへの経路が無ければセッションは上がらない。転送アドレスの既定は LDP の ID で、通常は IGP に載せた"
                      "ループバックを使う。"),
    "umpls_stack": ("Unified MPLS は IGP の領域を分け、領域をまたぐ PE のループバックを BGP のラベル付きユニキャスト(RFC 8277)で運ぶ。"
                    "境界のルータは next-hop-self で自分をネクスト ホップにし、自分のラベルを広告する。入口 PE は、外側に境界までの LDP の"
                    "ラベル、内側に境界が決めた BGP のラベルを積む。境界は BGP のラベルを、次の領域の LDP のラベルに付け替える。"),
    "sid_label": ("プレフィックス SID はインデックスで広告され、ラベルの値は「次の機器の SRGB の先頭+インデックス」で決まる。"
                  "SRGB が網全体でそろっていれば、同じプレフィックスのラベルはどの機器でも同じ値になる。隣接 SID(adj-SID)は"
                  "1 本のリンクを指すローカルな値で、SRGB の計算には使わない。"),
    "sr_prefer": ("LDP と SR が同じプレフィックスのラベルを持つ移行の途中では、既定で LDP のラベルが使われる(RFC 8661 §6.1 の推奨)。"
                  "IOS XR では IS-IS のアドレス ファミリに `segment-routing mpls sr-prefer` を入れると SR のラベルを積むようになる。"),
    "tilfa_stack": ("TI-LFA はリンクの障害に備え、障害後の最短経路に沿う修復パスを前もって計算する。次の機器がそのまま宛先へ運べるなら"
                    "追加のラベルは要らない(素の LFA)。次の機器が障害のリンクへ戻してしまうなら、戻らない地点(P ノード)までのノード SID を"
                    "積み、P ノードと Q ノードが離れていれば隣接 SID で 1 本のリンクを指定する。次の機器自身のノード SID は PHP で外れるので"
                    "線の上には載らない(表示では ImpNull)。最後に宛先のプレフィックスのラベルが残る。"),
    "srte_stack": ("SR ポリシーは (色, 終点) で識別され、候補パスの SID リストをラベルとして積む。BGP の経路に同じ色と終点が付いていれば、"
                   "その経路の通信がポリシーに乗る(自動ステアリング)。SID リストの先頭が次の機器のノード SID なら PHP で外れる。"
                   "バインディング SID はポリシーを指す入口の機器のローカルなラベルで、線の上には出ない。VPN のラベルは SID リストの下に残る。"),
    "rsvp_flow": ("RSVP-TE の LSP は 2 つのメッセージで張る。ヘッドエンドが Path を下流へ送り、Path には通る道(ERO)とラベルの要求"
                  "(LABEL_REQUEST)が載る。終点は Resv を上流へ返し、各機器は自分が決めたラベルを LABEL に入れて 1 つ上流の機器へ伝える。"
                  "ラベルを決めるのは下流の側で、終点が implicit-null を返すと 1 つ手前の機器がラベルを外す(PHP)。途中で問題が起きると、"
                  "PathErr が上流(ヘッドエンドの向き)へ、ResvErr が下流へ流れる。"),
    "te_cspf": ("CSPF はヘッドエンドが TE トポロジの上で計算する。まず要求を満たさないリンク(未予約帯域が足りないリンク、アフィニティが"
                "合わないリンク)を取り除き、残りで metric の合計が最小の道を選ぶ。metric は既定で TE metric(未設定なら IGP metric と同じ値)で、"
                "`path-selection metric igp` で IGP metric に変わる。帯域と色はリンクの向きごとに持つ。トンネルのアフィニティ `値/マスク` は、"
                "マスクの立ったビットについてリンクの色が値と一致することを求める(既定は 0x0/0xffff)。残るリンクで終点へ届かなければ、"
                "道は無くトンネルは上がらない。"),
    "te_steer": ("トンネルは張っただけでは通信が乗らない。autoroute はヘッドエンドの SPF でトンネルを使わせる機能で、LSP には何も載らず、"
                 "他のルータの経路は変わらない。静的経路は指定した宛先だけをトンネルへ向ける。forwarding adjacency(FA)はトンネルを IGP の"
                 "リンクとして広告するので、トンネルを持たないルータの経路も変わる。FA は両端に設定して初めて SPF に使われる。"),
    "te_prio": ("トンネルの優先度は setup と hold の 2 つで、0 が最高、7 が最低(既定は 7/7)。新しいトンネルの setup が既存のトンネルの hold より"
                "強い(数値が小さい)と、帯域が足りないときに既存の予約を押しのける。押しのけられた側のヘッドエンドには PathErr(flow preempted)が"
                "届く。setup の数値を hold より小さくする設定は受け付けられない。IGP は未予約帯域を優先度 0〜7 の 8 段で広告し、CSPF は自分の setup の"
                "段の値と比べる。"),
    "frr_stack": ("FRR のファシリティ バックアップでは、PLR が障害を検知すると LSP のパケットを予備のトンネルへ入れる。内側のラベルは、"
                  "予備のトンネルの終点(MP)がその LSP で受け取るラベルにする。リンク保護(NHOP)では次の機器が MP なので通常の発ラベルのまま、"
                  "ノード保護(NNHOP)では次の次の機器が MP なので、その機器が割り当てたラベルへ付け替える。外側には予備のトンネルのラベルを積み、"
                  "途中の機器が付け替え、MP の 1 つ手前で PHP により外れる。MP には内側のラベルだけが届く。"),
    "frr_role": ("`show mpls traffic-eng fast-reroute database` は PLR の保護の一覧で、FRR Intf の欄が予備のトンネルとそこへ入れるラベル。"
                 "Ready は予備が準備済みで通信はまだ本来の出口を通っている状態、Active は障害中で通信が予備を通っている状態。"
                 "`tunnels protection` の `to LSP nhop` は次のホップまでの迂回(リンク保護)、`nnhop` は次の次のホップまでの迂回(ノード保護)。"
                 "局所修復をした PLR は、ヘッドエンドへ PathErr(notify / local repair)で知らせる。"),
}

# ==========================================================================
# 図の出力(PoC の記録からの写し・行は記録のまま。selftest が照合する)
# ==========================================================================
EX = {'LDP_RT_OFF': {'src': 'poc/xr/ldp-e.log',
                'cmd': 'RP/0/RP0/CPU0:XR01#show route 10.255.0.12/32',
                'lines': ['Routing entry for 10.255.0.12/32',
                          '  Known via "isis CORE", distance 115, metric 30, type level-2',
                          '  Routing Descriptor Blocks',
                          '    10.0.1.11, from 10.255.0.12, via GigabitEthernet0/0/0/0',
                          '      Route metric is 30']},
 'LDP_FIB_OFF': {'src': 'poc/xr/ldp-e.log',
                 'cmd': 'RP/0/RP0/CPU0:XR01#show mpls forwarding prefix 10.255.0.12/32',
                 'lines': ['Local  Outgoing    Prefix             Outgoing     Next Hop        Bytes',
                           'Label  Label       or ID              Interface                    Switched',
                           '------ ----------- ------------------ ------------ --------------- ------------',
                           '24001  Unlabelled  10.255.0.12/32     Gi0/0/0/0    10.0.1.11       0']},
 'LDP_PING_OFF': {'src': 'poc/xr/ldp-e.log',
                  'cmd': 'RP/0/RP0/CPU0:XR01#ping 10.20.0.1 source Loopback100 count 5',
                  'lines': ['Type escape sequence to abort.',
                            'Sending 5, 100-byte ICMP Echos to 10.20.0.1 timeout is 2 seconds:',
                            '.....',
                            'Success rate is 0 percent (0/5)']},
 'LDP_SYNC_ON': {'src': 'poc/xr/ldp-e.log',
                 'cmd': 'RP/0/RP0/CPU0:XR01#show mpls ldp igp sync',
                 'lines': ['GigabitEthernet0/0/0/0:',
                           "  VRF: 'default' (0x60000000)",
                           '  Sync delay: Disabled',
                           '  Sync status: Not ready (No hello adjacency)',
                           'GigabitEthernet0/0/0/1:',
                           "  VRF: 'default' (0x60000000)",
                           '  Sync delay: Disabled',
                           '  Sync status: Ready',
                           '    Peers:',
                           '      10.255.0.13:0']},
 'LDP_DB_ON': {'src': 'poc/xr/ldp-e.log',
               'cmd': 'RP/0/RP0/CPU0:XR01#show isis database verbose XR01.00-00',
               'lines': ['LSPID                 LSP Seq Num  LSP Checksum  LSP Holdtime/Rcvd  ATT/P/OL',
                         'XR01.00-00          * 0x00000007   0x3bc2        1187 /*            0/0/0',
                         '  Metric: 16777214   IS-Extended RT01.00',
                         '  Metric: 100        IS-Extended RT03.00',
                         '  Metric: 10         IP-Extended 10.0.1.0/24',
                         '  Metric: 100        IP-Extended 10.0.3.0/24',
                         '  Metric: 0          IP-Extended 10.255.0.1/32']},
 'LDP_RT_ON': {'src': 'poc/xr/ldp-e.log',
               'cmd': 'RP/0/RP0/CPU0:XR01#show route 10.255.0.12/32',
               'lines': ['Routing entry for 10.255.0.12/32',
                         '  Known via "isis CORE", distance 115, metric 210, type level-2',
                         '  Routing Descriptor Blocks',
                         '    10.0.3.13, from 10.255.0.12, via GigabitEthernet0/0/0/1',
                         '      Route metric is 210']},
 'PROT_INC': {'src': 'poc/xr/ldp-f.log',
              'cmd': 'RP/0/RP0/CPU0:XR01#show mpls ldp neighbor 10.255.0.11:0 detail',
              'lines': ['Peer LDP Identifier: 10.255.0.11:0',
                        '  State: Oper; Msgs sent/rcvd: 10/12; Downstream-Unsolicited',
                        '  Up time: 00:01:14',
                        '  LDP Discovery Sources:',
                        '    IPv4: (1)',
                        '      GigabitEthernet0/0/0/0',
                        '    IPv6: (0)',
                        '  Session Protection:',
                        '    Enabled, state: Incomplete',
                        '    Duration: 86400 sec']},
 'PROT_INC_DISC': {'src': 'poc/xr/ldp-f.log',
                   'cmd': 'RP/0/RP0/CPU0:XR01#show mpls ldp discovery',
                   'lines': ['  Targeted Hellos:', '    10.255.0.1 -> 10.255.0.11 (active), xmit']},
 'PROT_RDY': {'src': 'poc/xr/ldp-f.log',
              'cmd': 'RP/0/RP0/CPU0:XR01#show mpls ldp neighbor 10.255.0.11:0 detail',
              'lines': ['Peer LDP Identifier: 10.255.0.11:0',
                        '  State: Oper; Msgs sent/rcvd: 11/13; Downstream-Unsolicited',
                        '  Up time: 00:01:51',
                        '  LDP Discovery Sources:',
                        '    IPv4: (2)',
                        '      GigabitEthernet0/0/0/0',
                        '      Targeted Hello (10.255.0.1 -> 10.255.0.11, active)',
                        '    IPv6: (0)',
                        '  Session Protection:',
                        '    Enabled, state: Ready',
                        '    Duration: 86400 sec']},
 'PROT_ON': {'src': 'poc/xr/ldp-f3.log',
             'cmd': 'RP/0/RP0/CPU0:XR01#show mpls ldp neighbor 10.255.0.11:0 detail',
             'lines': ['Peer LDP Identifier: 10.255.0.11:0',
                       '  State: Oper; Msgs sent/rcvd: 11/13; Downstream-Unsolicited',
                       '  Up time: 00:02:26',
                       '  LDP Discovery Sources:',
                       '    IPv4: (1)',
                       '      Targeted Hello (10.255.0.1 -> 10.255.0.11, active)',
                       '    IPv6: (0)',
                       '  Session Protection:',
                       '    Enabled, state: Protecting',
                       '    Duration: 86400 sec',
                       '    Holdup timer remaining: 86393 sec']},
 'TRANSPORT': {'src': 'poc/xr/expM8-walk1.log',
               'cmd': 'RT01#show mpls ldp discovery detail',
               'lines': [' Local LDP Identifier:',
                         '    10.255.0.11:0',
                         '    Discovery Sources:',
                         '    Interfaces:',
                         '	Ethernet0/0 (ldp): xmit/recv',
                         '	    Enabled: Interface config',
                         '	    Hello interval: 5000 ms; Transport IP addr: 10.255.0.11',
                         '	    LDP Id: 10.255.0.1:0; no route to transport addr',
                         '	      Src IP addr: 10.0.1.1; Transport IP addr: 10.255.255.1',
                         '	      Hold time: 15 sec; Proposed local/peer: 15/15 sec',
                         '	      Password: not required, none, in use',
                         '            Clients: IPv4, mLDP']},
 'UM_RT02_BGP': {'src': 'poc/xr/umpls-d3c.log',
                 'cmd': 'RT02#show ip bgp labels',
                 'lines': ['   Network          Next Hop      In label/Out label',
                           '   10.20.0.0/16     0.0.0.0         imp-null/nolabel',
                           '   10.30.0.0/16     10.255.0.1      nolabel/imp-null',
                           '   10.50.0.0/16     10.255.0.1      nolabel/24006',
                           '   10.255.0.12/32   0.0.0.0         imp-null/nolabel',
                           '   10.255.0.15/32   10.255.0.1      nolabel/24003']},
 'UM_RT02_LFIB': {'src': 'poc/xr/umpls-d3b.log',
                  'cmd': 'RT02#show mpls forwarding-table',
                  'lines': ['Local      Outgoing   Prefix           Bytes Label   Outgoing   Next Hop',
                            'Label      Label      or Tunnel Id     Switched      interface',
                            '16         Pop Label  10.255.0.11/32   270           Et0/0      10.0.12.11',
                            '17         Pop Label  10.0.1.0/24      0             Et0/0      10.0.12.11',
                            '18         Pop Label  10.255.0.13/32   0             Et0/1      10.0.23.13',
                            '19         19         10.0.3.0/24      0             Et0/0      10.0.12.11',
                            '20         20         10.255.0.1/32    156210        Et0/0      10.0.12.11']},
 'UM_RT01_LFIB': {'src': 'poc/xr/umpls-d4.log',
                  'cmd': 'RT01#show mpls forwarding-table',
                  'lines': ['Local      Outgoing   Prefix           Bytes Label   Outgoing   Next Hop',
                            'Label      Label      or Tunnel Id     Switched      interface',
                            '16         Pop Label  10.255.0.12/32   8686          Et0/1      10.0.12.12',
                            '17         Pop Label  10.0.23.0/24     0             Et0/1      10.0.12.12',
                            '18         24000      10.255.0.13/32   0             Et0/0      10.0.1.1',
                            '           18         10.255.0.13/32   0             Et0/1      10.0.12.12',
                            '19         No Label   10.0.3.0/24      0             Et0/0      10.0.1.1',
                            '20         explicit-n 10.255.0.1/32    8551          Et0/0      10.0.1.1']},
 'UM_XR01_LFIB': {'src': 'poc/xr/umpls-d4.log',
                  'cmd': 'RP/0/RP0/CPU0:XR01#show mpls forwarding',
                  'lines': ['Local  Outgoing    Prefix             Outgoing     Next Hop        Bytes',
                            'Label  Label       or ID              Interface                    Switched',
                            '------ ----------- ------------------ ------------ --------------- ------------',
                            '24000  Pop         10.255.0.13/32     Gi0/0/0/1    10.0.3.13       3294',
                            '24001  16          10.255.0.12/32     Gi0/0/0/0    10.0.1.11       7878',
                            '24002  Pop         10.255.0.11/32     Gi0/0/0/0    10.0.1.11       7588',
                            '24003  16          10.255.0.15/32     Gi0/0/0/2    10.0.14.14      5915',
                            '24004  Pop         10.255.0.14/32     Gi0/0/0/2    10.0.14.14      1272',
                            '24005  Pop         10.20.0.0/16                    10.255.0.12     1930',
                            '24006  Pop         10.50.0.0/16                    10.255.0.15     1930']},
 'UM_RT04_LFIB': {'src': 'poc/xr/umpls-d4.log',
                  'cmd': 'RT04#show mpls forwarding-table',
                  'lines': ['Local      Outgoing   Prefix           Bytes Label   Outgoing   Next Hop',
                            'Label      Label      or Tunnel Id     Switched      interface',
                            '16         Pop Label  10.255.0.15/32   6771          Et0/1      10.0.45.15',
                            '17         explicit-n 10.255.0.1/32    6866          Et0/0      10.0.14.1']},
 'SR_DB': {'src': 'poc/xr/sr-b.log',
           'cmd': 'RP/0/RP0/CPU0:XR01#show isis database verbose',
           'lines': ['LSPID                 LSP Seq Num  LSP Checksum  LSP Holdtime/Rcvd  ATT/P/OL',
                     'RT01.00-00            0x00000007   0x5f5f        1159 /1200         0/0/0',
                     '  Router Cap:     10.255.0.11 D:0 S:0',
                     '    Segment Routing: I:1 V:0',
                     '    SRGB Base: 16000 Range: 8000',
                     '  Metric: 10         IS-Extended XR01.00',
                     '    ADJ-SID: F:0 B:0 V:1 L:1 S:0 P:0 weight:0 Adjacency-sid:23',
                     '  Metric: 10         IS-Extended RT02.00',
                     '    ADJ-SID: F:0 B:0 V:1 L:1 S:0 P:0 weight:0 Adjacency-sid:24',
                     '    Prefix-SID Index: 11, Algorithm:0, R:0 N:1 P:0 E:0 V:0 L:0',
                     'RT02.00-00            0x00000005   0x3b0a        1169 /1199         0/0/0',
                     '  Router Cap:     10.255.0.12 D:0 S:0',
                     '    Segment Routing: I:1 V:0',
                     '    SRGB Base: 16000 Range: 8000',
                     '  Metric: 10         IS-Extended RT01.00',
                     '    ADJ-SID: F:0 B:0 V:1 L:1 S:0 P:0 weight:0 Adjacency-sid:26',
                     '  Metric: 100        IS-Extended RT03.00',
                     '    ADJ-SID: F:0 B:0 V:1 L:1 S:0 P:0 weight:0 Adjacency-sid:27',
                     '    Prefix-SID Index: 12, Algorithm:0, R:0 N:1 P:0 E:0 V:0 L:0',
                     'RT03.00-00            0x00000009   0x3066        1177 /1200         0/0/0',
                     '  Router Cap:     10.255.0.13 D:0 S:0',
                     '    Segment Routing: I:1 V:0',
                     '    SRGB Base: 16000 Range: 8000',
                     '  Metric: 100        IS-Extended XR01.00',
                     '    ADJ-SID: F:0 B:0 V:1 L:1 S:0 P:0 weight:0 Adjacency-sid:22',
                     '  Metric: 100        IS-Extended RT02.00',
                     '    ADJ-SID: F:0 B:0 V:1 L:1 S:0 P:0 weight:0 Adjacency-sid:23',
                     '  Metric: 10         IS-Extended XR02.00',
                     '    ADJ-SID: F:0 B:0 V:1 L:1 S:0 P:0 weight:0 Adjacency-sid:24',
                     '    Prefix-SID Index: 13, Algorithm:0, R:0 N:1 P:0 E:0 V:0 L:0']},
 'SR_CEF_LDP': {'src': 'poc/xr/sr-c.log',
                'cmd': 'RP/0/RP0/CPU0:XR01#show cef 10.255.0.12/32 detail',
                'lines': ['10.255.0.12/32, version 29, labeled SR, internal 0x1000001 0x8110 (ptr 0x10641c48) [1], 0x600 (0x107d4c18), '
                          '0xa28 (0xf154ab8)',
                          ' Extensions: context-label:16012',
                          '   via 10.0.1.11/32, GigabitEthernet0/0/0/0, 10 dependencies, weight 0, class 0 [flags 0x0]',
                          '    next hop 10.0.1.11/32',
                          '     local label 24002      labels imposed {16}']},
 'SR_CEF_SR': {'src': 'poc/xr/sr-c.log',
               'cmd': 'RP/0/RP0/CPU0:XR01#show cef 10.255.0.12/32 detail',
               'lines': ['10.255.0.12/32, version 76, labeled SR, internal 0x1000001 0x8310 (ptr 0x10641c48) [1], 0x600 (0x107d6198), '
                         '0xa28 (0xf154398)',
                         '   via 10.0.1.11/32, GigabitEthernet0/0/0/0, 8 dependencies, weight 0, class 0 [flags 0x0]',
                         '    next hop 10.0.1.11/32',
                         '     local label 16012      labels imposed {16012}']},
 'TI_RT01': {'src': 'poc/xr/sr-e3.log',
             'cmd': 'RP/0/RP0/CPU0:XR01#show isis fast-reroute 10.255.0.11/32 detail',
             'lines': ['L2 10.255.0.11/32 [20/115] Label: 16011, medium priority',
                       '     via 10.0.1.11, GigabitEthernet0/0/0/0, Label: ImpNull, RT01, SRGB Base: 16000, Weight: 0',
                       '       Backup path: TI-LFA (link), via 10.0.3.13, GigabitEthernet0/0/0/1 RT03, SRGB Base: 16000, Weight: 0, '
                       'Metric: 220',
                       '         P node: RT02.00 [10.255.0.12], Label: 16012',
                       '         Prefix label: 16011']},
 'TI_RT02': {'src': 'poc/xr/sr-e3.log',
             'cmd': 'RP/0/RP0/CPU0:XR01#show isis fast-reroute 10.255.0.12/32 detail',
             'lines': ['L2 10.255.0.12/32 [30/115] Label: 16012, medium priority',
                       '     via 10.0.1.11, GigabitEthernet0/0/0/0, Label: 16012, RT01, SRGB Base: 16000, Weight: 0',
                       '       Backup path: LFA, via 10.0.3.13, GigabitEthernet0/0/0/1, Label: 16012, RT03, SRGB Base: 16000, Weight: 0, '
                       'Metric: 210']},
 'TI_ADJ': {'src': 'poc/xr/sr-e7b.log',
            'cmd': 'RP/0/RP0/CPU0:XR01#show isis fast-reroute 10.255.0.11/32 detail',
            'lines': ['L2 10.255.0.11/32 [20/115] Label: 16011, medium priority',
                      '     via 10.0.1.11, GigabitEthernet0/0/0/0, Label: ImpNull, RT01, SRGB Base: 16000, Weight: 0',
                      '       Backup path: TI-LFA (link), via 10.0.3.13, GigabitEthernet0/0/0/1 RT03, SRGB Base: 16000, Weight: 0, Metric: '
                      '130',
                      '         P node: RT03.00 [10.255.0.13], Label: ImpNull',
                      '         Q node: RT02.00 [10.255.0.12], Label: 23',
                      '         Prefix label: 16011']},
 'TE_POLICY': {'src': 'poc/xr/sr-fg.log',
               'cmd': 'RP/0/RP0/CPU0:XR01#show segment-routing traffic-eng policy color 100 detail',
               'lines': ['Color: 100, End-point: 10.255.0.12',
                         '  Name: srte_c_100_ep_10.255.0.12',
                         '    Admin: up  Operational: up for 00:00:13 (since Oct 29 23:30:50.259)',
                         '  Candidate-paths:',
                         '    Preference: 100 (configuration) (active)',
                         '      Explicit: segment-list VIA-RT03 (valid)',
                         '        Weight: 1, Metric Type: TE (IANA PCEP/IGP: 2/2)',
                         '          SID[0]: 16013',
                         '          SID[1]: 16012',
                         '      State: Programmed',
                         '      Binding SID: 24003']},
 'TE_CEF_A': {'src': 'poc/xr/sr-fg.log',
              'cmd': 'RP/0/RP0/CPU0:XR01#show cef vrf CUST-A 10.101.2.0/24 detail',
              'lines': ['10.101.2.0/24, version 28, internal 0x5000001 0x30 (ptr 0x10641d08) [1], 0x600 (0x107d6098), 0xa08 (0xf154cf8)',
                        '   via local-label 24003, 5 dependencies, recursive [flags 0x6000]',
                        '    next hop via 24003/0/21',
                        '     next hop srte_c_100_ep_10.255.0.12 labels imposed {ImplNull 22}']},
 'TE_CEF_B': {'src': 'poc/xr/sr-fg.log',
              'cmd': 'RP/0/RP0/CPU0:XR01#show cef vrf CUST-B 10.102.2.0/24 detail',
              'lines': ['10.102.2.0/24, version 17, internal 0x5000001 0x30 (ptr 0x10641b88) [1], 0x600 (0x107d4958), 0xa08 (0xf154338)',
                        '   via 10.255.0.12/32, 3 dependencies, recursive [flags 0x6000]',
                        '    next hop 10.255.0.12/32 via 16012/0/21',
                        '     next hop 10.0.1.11/32 GigabitEthernet0/0/0/0 labels imposed {16012 24}']}}

# M15(RSVP-TE)の図。poc/xr/expTE-*.log・expXRT18-solved.log の行を行番号で写したもの
EX.update({'RSVP_HEAD': {'src': 'poc/xr/expTE-t1.log',
               'cmd': 'RP/0/RP0/CPU0:PE1#show rsvp session detail',
               'lines': ['SESSION: IPv4-LSP Addr: 10.255.0.2, TunID: 1, ExtID: 10.255.0.1',
                         ' Tunnel Name: PE1_t1',
                         '  RSVP Path Info:',
                         '   Explicit Route:',
                         '     Strict, 10.0.13.3/32',
                         '     Strict, 10.0.34.4/32',
                         '     Strict, 10.0.24.2/32',
                         '     Strict, 10.255.0.2/32',
                         '  RSVP Resv Info:',
                         '   OutLabel: GigabitEthernet0/0/0/0, 24000']},
 'RSVP_P1_FIB': {'src': 'poc/xr/expTE-t1.log',
                 'cmd': 'RP/0/RP0/CPU0:P1#show mpls forwarding',
                 'lines': ['Local  Outgoing    Prefix             Outgoing     Next Hop        Bytes',
                           'Label  Label       or ID              Interface                    Switched',
                           '------ ----------- ------------------ ------------ --------------- ------------',
                           '24000  24000       TE: 1              Gi0/0/0/1    10.0.34.4       0']},
 'RSVP_P2_FIB': {'src': 'poc/xr/expTE-t1.log',
                 'cmd': 'RP/0/RP0/CPU0:P2#show mpls forwarding',
                 'lines': ['Local  Outgoing    Prefix             Outgoing     Next Hop        Bytes',
                           'Label  Label       or ID              Interface                    Switched',
                           '------ ----------- ------------------ ------------ --------------- ------------',
                           '24000  Pop         TE: 1              Gi0/0/0/1    10.0.24.2       0']},
 'RSVP_TAIL': {'src': 'poc/xr/expTE-t3.log',
               'cmd': 'RP/0/RP0/CPU0:PE2#show mpls traffic-eng tunnels 1 detail',
               'lines': ['LSP Tunnel 10.255.0.1 1 [2] is signalled, Signaling State: up',
                         '  Tunnel Name: PE1_t1 Tunnel Role: Tail',
                         '  InLabel: GigabitEthernet0/0/0/0, implicit-null']},
 'PRIO_TE3': {'src': 'poc/xr/expTE-pr.log',
              'cmd': 'RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 3 detail',
              'lines': ['    Admin:    up Oper:   up   Path:  valid   Signalling: connected',
                        '    path option 10,  type dynamic  (Basis for Setup, path weight 30)',
                        '    Bandwidth:    95000 kbps (CT0) Priority:  3  3 Affinity: 0x0/0xffff']},
 'PRIO_TE1': {'src': 'poc/xr/expTE-pr.log',
              'cmd': 'RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 1 detail',
              'lines': ['    Admin:    up Oper: down   Path: not valid   Signalling: Down',
                        '    path option 10,  type dynamic',
                        '    Last PCALC Error: Mon Nov 23 09:39:09 2026',
                        '      Info: No path to destination, 10.255.0.2 (bw)',
                        '      Info: [4] PathErr(2,5)-(Error: Admin (2), Suberror: flow preempted (5)) at 10.0.24.4',
                        '    Bandwidth:    10000 kbps (CT0) Priority:  7  7 Affinity: 0x0/0xffff']},
 'PRIO_ERR_XR': {'src': 'poc/xr/expTE-sh_pri.log',
                 'cmd': 'RP/0/RP0/CPU0:PE1(config-if)#show configuration failed',
                 'lines': ['interface tunnel-te7',
                           ' priority 3 5',
                           '!!% Invalid or corrupt data was supplied to TE: Setup priority may not be higher than hold priority']},
 'PRIO_ERR_IOS': {'src': 'poc/xr/expTE-sh_pri.log',
                  'cmd': 'P3(config-if)#tunnel mpls traffic-eng priority 3 5',
                  'lines': ['% Setup priority (3) may not be higher than hold priority (5)']},
 'PRIO_OK_XR': {'src': 'poc/xr/expTE-sh_pri.log',
                'cmd': 'RP/0/RP0/CPU0:PE1(config-if)#show configuration',
                'lines': ['interface tunnel-te7', ' priority 5 3', '!']},
 'PRIO_UNRES': {'src': 'poc/xr/expTE-t2.log',
                'cmd': 'P3#show isis database verbose PE1.00-00',
                'lines': ['  Metric: 10         IS-Extended P1.00',
                          '    Physical LINK BW: 1000000 kbits/sec',
                          '    Reservable Global Pool BW: 100000 kbits/sec',
                          '    Global Pool BW Unreserved:',
                          '      [0]:   100000 kbits/sec, [1]:   100000 kbits/sec',
                          '      [2]:   100000 kbits/sec, [3]:   100000 kbits/sec',
                          '      [4]:   100000 kbits/sec, [5]:   100000 kbits/sec',
                          '      [6]:   100000 kbits/sec, [7]:    90000 kbits/sec']},
 'STEER_AUTO_RT': {'src': 'poc/xr/expTE-t2.log',
                   'cmd': 'RP/0/RP0/CPU0:PE1#show route 172.16.2.0/24',
                   'lines': ['Routing entry for 172.16.2.0/24',
                             '  Known via "isis CORE", distance 115, metric 30, type level-2',
                             '  Routing Descriptor Blocks',
                             '    10.255.0.2, from 10.255.0.2, via tunnel-te1',
                             '      Route metric is 30']},
 'STEER_AUTO_LSP': {'src': 'poc/xr/expTE-t2.log',
                    'cmd': 'P3#show isis database verbose PE1.00-00',
                    'lines': ['LSPID                 LSP Seq Num  LSP Checksum  LSP Holdtime/Rcvd      ATT/P/OL',
                              'PE1.00-00             0x00000008   0x5A1F                1170/1200      0/0/0',
                              '  Metric: 10         IS-Extended P1.00',
                              '  Metric: 20         IS-Extended P3.00']},
 'STEER_AUTO_P3': {'src': 'poc/xr/expTE-t2.log',
                   'cmd': 'P3#show ip route 172.16.2.0',
                   'lines': ['Routing entry for 172.16.2.0/24',
                             '  Known via "isis", distance 115, metric 30, type level-2',
                             '  Routing Descriptor Blocks:',
                             '  * 10.0.35.3, from 10.255.0.2, 00:12:42 ago, via Ethernet0/1',
                             '      Route metric is 30, traffic share count is 1']},
 'STEER_STATIC': {'src': 'poc/xr/expXRT18-solved.log',
                  'cmd': 'RP/0/RP0/CPU0:PE1#show route 172.17.2.0/24',
                  'lines': ['Routing entry for 172.17.2.0/24',
                            '  Known via "static", distance 1, metric 0 (connected)',
                            '  Routing Descriptor Blocks',
                            '    directly connected, via tunnel-te30',
                            '      Route metric is 0']},
 'STEER_FA_ONE_LSP1': {'src': 'poc/xr/expTE-fa.log',
                       'cmd': 'P3#show isis database verbose PE1.00-00',
                       'lines': ['  Metric: 10         IS-Extended PE2.00',
                                 '  Metric: 10         IS-Extended P1.00',
                                 '  Metric: 20         IS-Extended P3.00']},
 'STEER_FA_ONE_LSP2': {'src': 'poc/xr/expTE-fa.log',
                       'cmd': 'P3#show isis database verbose PE2.00-00',
                       'lines': ['  Metric: 10         IS-Extended P2.00', '  Metric: 20         IS-Extended P4.00']},
 'STEER_FA_ONE_P1': {'src': 'poc/xr/expTE-fa2-isis.log',
                     'cmd': 'RP/0/RP0/CPU0:P1#show route 10.255.0.2/32',
                     'lines': ['  Known via "isis CORE", distance 115, metric 20, type level-2',
                               '    10.0.34.4, from 10.255.0.2, via GigabitEthernet0/0/0/1']},
 'STEER_FA_BOTH_P1': {'src': 'poc/xr/expTE-fa2-isis.log',
                      'cmd': 'RP/0/RP0/CPU0:P1#show route 10.255.0.2/32',
                      'lines': ['  Known via "isis CORE", distance 115, metric 20, type level-2',
                                '    10.0.13.1, from 10.255.0.2, via GigabitEthernet0/0/0/0',
                                '    10.0.34.4, from 10.255.0.2, via GigabitEthernet0/0/0/1']},
 'STEER_FA_BOTH_PE1': {'src': 'poc/xr/expTE-fa2-isis.log',
                       'cmd': 'RP/0/RP0/CPU0:PE1#show route 10.255.0.2/32',
                       'lines': ['  Known via "isis CORE", distance 115, metric 10, type level-2',
                                 '    10.255.0.2, from 10.255.0.2, via tunnel-te1']},
 'CSPF_RSVP_P1': {'src': 'poc/xr/expTE-b1.log',
                  'cmd': 'RP/0/RP0/CPU0:P1#show rsvp interface GigabitEthernet0/0/0/1',
                  'lines': ['Interface                 MaxBW (bps)  MaxFlow (bps) Allocated (bps)      MaxSub (bps)',
                            '------------------------- ------------ ------------- -------------------- -------------',
                            'GigabitEthernet0/0/0/1           100M           100M           15M ( 15%)            0']},
 'CSPF_RES100': {'src': 'poc/xr/expTE-b1.log',
                 'cmd': 'P3#show isis database verbose P1.00-00',
                 'lines': ['  Metric: 10         IS-Extended P2.00',
                           '    Physical LINK BW: 1000000 kbits/sec',
                           '    Reservable Global Pool BW: 100000 kbits/sec']},
 'CSPF_COLOR_P1': {'src': 'poc/xr/expTE-af.log',
                   'cmd': 'RP/0/RP0/CPU0:PE1#show isis database verbose P1.00-00',
                   'lines': ['  Metric: 10         IS-Extended P2.00',
                             '    Interface IP Address: 10.0.34.3',
                             '    Neighbor IP Address: 10.0.34.4',
                             '    Affinity: 0x00000001']},
 'CSPF_COLOR_P2': {'src': 'poc/xr/expTE-af.log',
                   'cmd': 'RP/0/RP0/CPU0:PE1#show isis database verbose P2.00-00',
                   'lines': ['  Metric: 10         IS-Extended P1.00',
                             '    Interface IP Address: 10.0.34.4',
                             '    Neighbor IP Address: 10.0.34.3',
                             '    Affinity: 0x00000000']},
 'CSPF_DEF_AFF': {'src': 'poc/xr/expTE-af3.log',
                  'cmd': 'RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 22 detail',
                  'lines': [' Bandwidth: 1000 kbps (CT0) Priority: 7 7 Affinity: 0x0/0xffff']},
 'CSPF_MASK_AFF': {'src': 'poc/xr/expTE-af2.log',
                   'cmd': 'RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 21 detail',
                   'lines': [' Bandwidth: 1000 kbps (CT0) Priority: 7 7 Affinity: 0x0/0x10000']},
 'CSPF_TE100': {'src': 'poc/xr/expTE-mt.log',
                'cmd': 'RP/0/RP0/CPU0:PE1#show isis database verbose P1.00-00',
                'lines': ['  Metric: 10         IS-Extended P2.00', '    Admin. Weight: 100']},
 'FRR_NHOP': {'src': 'poc/xr/expTE-frr1.log',
              'cmd': 'RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels protection',
              'lines': ['PE1_t1 Tunnel Id: 1',
                        '  LSP Head, Admin: up, Oper: up',
                        '  Src: 10.255.0.1, Dest: 10.255.0.2, Instance: 22',
                        '  Fast Reroute Protection: Requested',
                        '    Outbound: FRR Ready',
                        '     Backup tunnel-te101 to LSP nhop',
                        '      tunnel-te101: out i/f: GigabitEthernet0/0/0/1',
                        '     LSP signalling info:',
                        '      Original: out i/f: GigabitEthernet0/0/0/0, label:  24000, nhop: 10.0.13.3',
                        '      With FRR: out i/f: tunnel-te101, label:  24000',
                        '     LSP bw: 10000 kbps, Backup level: any-class unlimited, type: CT0',
                        'PE1_t101 Tunnel Id: 101',
                        '  LSP Head, Admin: up, Oper: up',
                        '  Src: 10.255.0.1, Dest: 10.255.0.3, Instance: 2']},
 'FRR_NNHOP': {'src': 'poc/xr/expTE-frr4.log',
               'cmd': 'RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels protection',
               'lines': ['PE1_t1 Tunnel Id: 1',
                         '  LSP Head, Admin: up, Oper: up',
                         '  Src: 10.255.0.1, Dest: 10.255.0.2, Instance: 31',
                         '  Fast Reroute Protection: Requested',
                         '    Outbound: FRR Ready',
                         '     Backup tunnel-te104 to LSP nnhop',
                         '      tunnel-te104: out i/f: GigabitEthernet0/0/0/1',
                         '     LSP signalling info:',
                         '      Original: out i/f: GigabitEthernet0/0/0/0, label:  24000, nhop: 10.0.13.3',
                         '      With FRR: out i/f: tunnel-te104, label:  24004',
                         '     LSP bw: 10000 kbps, Backup level: any-class unlimited, type: CT0']},
 'FRR_READY': {'src': 'poc/xr/expTE-frr2.log',
               'cmd': 'RP/0/RP0/CPU0:P1#show mpls traffic-eng fast-reroute database',
               'lines': ['LSP midpoint FRR information:',
                         'LSP identifier                   In-label Out Intf : Label   FRR Intf : Label   Status',
                         '-------------------------------- -------- ------------------ ------------------ -------',
                         '10.255.0.1 1 [26]                24004    Gi0/0/0/1:24004    tt102:24004        Ready']},
 'FRR_ACTIVE': {'src': 'poc/xr/expXRT18-solved.log',
                'cmd': 'RP/0/RP0/CPU0:P1#show mpls traffic-eng fast-reroute database',
                'lines': ['LSP midpoint FRR information:',
                          'LSP identifier                   In-label Out Intf : Label   FRR Intf : Label   Status',
                          '-------------------------------- -------- ------------------ ------------------ -------',
                          '10.255.0.1 30 [13]               24009    tt102:24004                           Active',
                          '10.255.0.1 30 [14]               24010    tt102:24010                           Active']},
 'FRR_NOTIFY': {'src': 'poc/xr/expTE-frr5.log',
                'cmd': 'RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 1 detail',
                'lines': ['    Admin:    up Oper:   up   Path:  valid   Signalling: connected',
                          '    Last Signalled Error : Mon Nov 23 10:17:27 2026',
                          '      Info: [34] PathErr(25,3)-(Error: notify (25), Suberror: local repair (3)) at 10.0.13.3']},
 'FRR_LINK_DB': {'src': 'poc/xr/expTE-frr5.log',
                 'cmd': 'RP/0/RP0/CPU0:P1#show mpls traffic-eng fast-reroute database',
                 'lines': ['10.255.0.1 1 [34]                24004    tt102:24000                           Active']},
 'FRR_LINK_P4': {'src': 'poc/xr/expTE-frr5.log',
                 'cmd': 'P4#show mpls forwarding-table',
                 'lines': ['20         Pop Label  10.255.0.3 102 [3]   \\']},
 'FRR_IOL_DB': {'src': 'poc/xr/expTE-verify.log',
                'cmd': 'P3#show mpls traffic-eng fast-reroute database',
                'lines': ['10.255.0.1 1 [5]               16       Et0/2:19         Tu103:19         active']},
 'FRR_NODE_DB': {'src': 'poc/xr/expXRT18-solved.log',
                 'cmd': 'RP/0/RP0/CPU0:PE1#show mpls traffic-eng fast-reroute database',
                 'lines': ['Tunnel head FRR information:',
                           'Tunnel       Out Intf : Label   FRR Intf : Label   Status',
                           '------------ ------------------ ------------------ -------',
                           'tt30         tt104:24006                           Active']}})

# ==========================================================================
# 盤面
# ==========================================================================
_SQUARE = [
    '  XR01["XR01(PE・IOS XR)<br/>Lo0 10.255.0.1"] ---|"Gi0/0/0/0 / Et0/0<br/>10.0.1.0/24・metric 10"| RT01["RT01(P)<br/>Lo0 10.255.0.11"]',
    '  RT01 ---|"Et0/1 / Et0/0<br/>10.0.12.0/24・metric 10"| RT02["RT02(PE)<br/>Lo0 10.255.0.12"]',
    '  XR01 ---|"Gi0/0/0/1 / Et0/0<br/>10.0.3.0/24・metric 100"| RT03["RT03(P)<br/>Lo0 10.255.0.13"]',
    '  RT03 ---|"Et0/1 / Et0/1<br/>10.0.23.0/24・metric 100"| RT02',
]
BOARDS = {
    "ldp": "\n".join(["```mermaid", "graph LR"] + _SQUARE + ["```"]) + (
        "\n\nコアは IS-IS(メトリックは図のとおり)と LDP で動いています。BGP は XR01 と RT02 だけが持ち、RT01 と RT03 は持ちません。"
        "XR01 の Loopback100 は 10.30.0.1、RT02 の Loopback100 は 10.20.0.1 です。"),
    "umpls": "\n".join([
        "```mermaid", "graph LR",
        '  RT02["RT02(PE)<br/>Lo0 10.255.0.12"] ---|"10.0.12.0/24"| RT01["RT01(P)<br/>Lo0 10.255.0.11"]',
        '  RT01 ---|"Et0/0 / Gi0/0/0/0<br/>10.0.1.0/24"| XR01["XR01(境界)<br/>Lo0 10.255.0.1"]',
        '  XR01 ---|"Gi0/0/0/2 / Et0/0<br/>10.0.14.0/24"| RT04["RT04(P)<br/>Lo0 10.255.0.14"]',
        '  RT04 ---|"Et0/1<br/>10.0.45.0/24"| RT05["RT05(PE)<br/>Lo0 10.255.0.15"]',
        "```"]) + (
        "\n\nXR01 を境に IS-IS の領域が 2 つに分かれ、それぞれの領域で LDP が動いています。RT02 と RT05 は互いのループバックを IGP で"
        "知りません。XR01 は RT02 と RT05 のルート リフレクタで、BGP のラベル付きユニキャストのネクスト ホップを自分に書き換えて反射します。"),
    "sr": "\n".join(["```mermaid", "graph LR"] + _SQUARE + [
        '  RT03 ---|"Et0/2<br/>10.0.33.0/24"| XR02["XR02(ルート リフレクタ)<br/>Lo0 10.255.0.21"]', "```"]) + (
        "\n\nコアは IS-IS で、SR を動かす XR01、RT01、RT02、RT03 の SRGB は既定の 16000〜23999 です。プレフィックス SID のインデックスは XR01 が 1、"
        "RT01 が 11、RT02 が 12、RT03 が 13 です。XR01 と RT02 は L3VPN の PE で、XR02 が VPNv4 のルート リフレクタです。"),
}
_TE_BOARD = [
    '  PE1["PE1(IOS XR)<br/>Lo0 10.255.0.1"] ---|"10.0.13.0/24・metric 10"| P1["P1(IOS XR)<br/>Lo0 10.255.0.3"]',
    '  P1 ---|"10.0.34.0/24・metric 10"| P2["P2(IOS XR)<br/>Lo0 10.255.0.4"]',
    '  P2 ---|"10.0.24.0/24・metric 10"| PE2["PE2(IOS XR)<br/>Lo0 10.255.0.2"]',
    '  PE1 ---|"10.0.15.0/24・metric 20"| P3["P3(IOS XE)<br/>Lo0 10.255.0.5"]',
    '  P3 ---|"10.0.56.0/24・metric 20"| P4["P4(IOS XE)<br/>Lo0 10.255.0.6"]',
    '  P4 ---|"10.0.26.0/24・metric 20"| PE2',
    '  P1 ---|"10.0.35.0/24・metric 10"| P3',
    '  P2 ---|"10.0.46.0/24・metric 10"| P4',
]
BOARDS["te"] = "\n".join(["```mermaid", "graph LR"] + _TE_BOARD + ["```"]) + (
    "\n\nコアは IS-IS で、すべてのリンクで MPLS TE と RSVP が動いています。CE1 は PE1 に、CE2 は PE2 に接続しています。"
    "リンクのアドレスの第 4 オクテットはルータの番号です(PE1 は .1、PE2 は .2、P1 は .3、P2 は .4、P3 は .5、P4 は .6)。"
    "図の metric は IS-IS のメトリックで、特に断らない限り TE metric も同じ値です。")
# 盤面 te のリンク(selftest の CSPF の計算に使う。図の metric と同じ)
_TE_LINKS = {("PE1", "P1"): 10, ("P1", "P2"): 10, ("P2", "PE2"): 10, ("PE1", "P3"): 20, ("P3", "P4"): 20, ("P4", "PE2"): 20,
             ("P1", "P3"): 10, ("P2", "P4"): 10}
BOARD_NOTE_ADJ = "この場面では XR01 と RT03 の間のメトリックを両方向とも 10 に変えています(RT03 と RT02 の間は 100 のままです)。"


def _st(*labels):
    return "`" + " | ".join(str(x) for x in labels) + "`"


NOLABEL = "ラベルなし(IP パケットのまま)"

# ==========================================================================
# 場面。ok= 正解 / bad= (誤りの肢, なぜ違うか)。先頭の bad は必ず肢に入れる / notes= 解説の根拠 / proof= (記録, 含まれる文字列)
# ==========================================================================
SCEN = [
    # ---------------- 3.1.a LDP と IGP の同期 ----------------
    dict(id="sync_off", kind="ldp_sync", board="ldp", ex=["LDP_RT_OFF", "LDP_FIB_OFF", "LDP_PING_OFF"],
         lead="RT01 の XR01 側のインターフェイスで LDP だけを止めました。IS-IS の隣接は上がったままです。XR01 には LDP と IGP の同期を設定していません。XR01 で次の出力を得ました。",
         ask="XR01 の Loopback100 から RT02 の Loopback100(10.20.0.1)への ping が失敗している理由として、最も適切なものは次のうちどれですか。",
         ok="XR01 は IS-IS の最短経路どおり RT01 へ送るが、そのリンクに LDP のラベルが無く、BGP を持たない RT01 にラベルなしのパケットが届いて捨てられる。",
         bad=[("XR01 は RT03 経由へ切り替えたが、RT03 がこの宛先のラベルを持たず、BGP を持たない RT03 にラベルなしのパケットが届いて捨てられる。", "経路の次のホップは 10.0.1.11(RT01)で、RT03 へは切り替わっていない。同期が無いので IGP はこのリンクを避けない。"),
              ("XR01 は RT01 との IS-IS の隣接を失って RT02 のループバックへの経路を持たず、次のホップが無いままパケットを送り出せずに捨てている。", "RT02 のループバックへの経路はメトリック 30 で RT01 経由のまま残っている。止めたのは LDP だけ。"),
              ("XR01 は RT01 へ古い LDP のラベルを付けて送り続けているが、RT01 がそのラベルを知らず、転送表に行が無いパケットとして捨てている。", "転送表の Outgoing は Unlabelled で、XR01 はラベルを付けていない。"),
              ("RT01 は 10.20.0.0/16 の経路を持っているが、XR01 から届いた IP パケットだけを ACL で落としており、パケットが RT02 まで届いていない。", "RT01 は BGP を持たず、お客さまの経路を知らない。出力にも ACL を示すものは無い。")],
         notes=["XR01 の 10.255.0.12/32 の経路は RT01 経由(メトリック 30)のままで、転送表の Outgoing は Unlabelled。",
                "RT01 は BGP を持たないので 10.20.0.0/16 を知らず、ラベルなしで届いたパケットを捨てる。"],
         proof=[("poc/xr/ldp-e.log", "24001  Unlabelled  10.255.0.12/32"), ("poc/xr/ldp-e.log", "Success rate is 0 percent (0/5)")]),
    dict(id="sync_on", kind="ldp_sync", board="ldp", ex=["LDP_SYNC_ON", "LDP_DB_ON", "LDP_RT_ON"],
         lead="RT01 の XR01 側のインターフェイスで LDP を止めたまま、XR01 の IS-IS の両方のコア インターフェイスに LDP と IGP の同期を設定しました。XR01 で次の出力を得ました。",
         ask="このときの XR01 の状態として正しいものは、次のうちどれですか。",
         ok="XR01 は RT01 向けのリンクを最大メトリック 16777214 で広告し、RT02 のループバックへは RT03 経由の道を使っている。",
         bad=[("XR01 は RT01 向けのリンクのメトリックを 10 のままにし、RT02 のループバックへは RT01 経由でラベルなしで送っている。", "LSP の RT01 向けは 16777214 で、経路の次のホップは 10.0.3.13(RT03)。同期が RT01 向けのリンクを避けさせている。"),
              ("XR01 は RT01 との IS-IS の隣接を切って LSP から RT01 を消し、RT02 のループバックへは RT03 経由の道を使っている。", "LSP に RT01 が Metric 16777214 で載っている。同期は隣接を切らず、メトリックを上げるだけ。"),
              ("XR01 は同期の遅延の時間が過ぎるまで RT01 向けのメトリックを 10 のままにし、その間は RT01 経由の道を使っている。", "Sync delay は Disabled で、LSP のメトリックは既に 16777214。"),
              ("XR01 は両方のコア リンクを最大メトリックで広告し、RT02 のループバックへは RT03 経由の道を使っている。", "GigabitEthernet0/0/0/1 は Sync status: Ready で、RT03 向けのメトリックは 100 のまま。")],
         trues=["GigabitEthernet0/0/0/0 には LDP のハローの隣接が無い。",
                "XR01 は RT01 向けのリンクを 16777214 で広告している。",
                "RT02 のループバックへの次のホップは RT03(10.0.3.13)である。",
                "GigabitEthernet0/0/0/1 の LDP の同期は完了している。"],
         falses=[("XR01 は RT01 との IS-IS の隣接を切っている状態である。", "LSP に RT01 が載っている。同期は隣接を切らず、メトリックを上げるだけ。"),
                 ("XR01 は RT02 宛てのパケットをラベルなしで RT01 へ送っている。", "経路の次のホップは RT03(10.0.3.13)。"),
                 ("同期の遅延の待ち時間の途中で、メトリックはまだ 10 のままである。", "Sync delay は Disabled で、メトリックは既に 16777214。"),
                 ("XR01 は RT03 向けのリンクも最大メトリックで広告している。", "RT03 向けのメトリックは 100 のまま。")],
         notes=["GigabitEthernet0/0/0/0 は Not ready (No hello adjacency) で、LSP の RT01 向けは Metric 16777214。",
                "RT02 のループバックへの経路は RT03 経由(メトリック 210)に移っている。"],
         proof=[("poc/xr/ldp-e.log", "Sync status: Not ready (No hello adjacency)"), ("poc/xr/ldp-e.log", "Metric: 16777214   IS-Extended RT01.00")]),
    # ---------------- 3.1.b セッション保護 ----------------
    dict(id="prot_inc", kind="ldp_protect", board="ldp", ex=["PROT_INC", "PROT_INC_DISC"],
         lead="XR01 の LDP にセッション保護を設定しました。RT01 には設定を入れていません。XR01 で次の出力を得ました。",
         ask="RT01 とのセッションの保護について、正しいものは次のうちどれですか。",
         ok="XR01 は RT01 へ targeted ハローを送っているが、RT01 から返ってきておらず、保護はまだ成立していない。",
         bad=[("XR01 と RT01 は targeted ハローを交換しており、リンクのハローが途絶えてもセッションを保てる状態になっている。", "state は Incomplete で、targeted ハローは xmit だけ。保護は成立していない。"),
              ("リンクのハローは途絶えており、XR01 は targeted ハローで、保持時間の間だけセッションを保っている。", "Discovery Sources にリンクのインターフェイスがあり、ハローは続いている。保持している状態なら Protecting と出る。"),
              ("RT01 との LDP セッションは確立しておらず、XR01 は targeted ハローだけを送り続けている状態である。", "State は Oper で、セッションは確立している。未成立なのは保護だけ。")],
         trues=["RT01 との LDP セッションは確立している。", "XR01 は targeted ハローを送信している。", "RT01 からの targeted ハローは受信していない。"],
         falses=[("保護は成立しており、リンクが切れてもセッションは保たれる。", "state は Incomplete で、保護は成立していない。"),
                 ("XR01 と RT01 の間のリンクのハローが途絶えている。", "Discovery Sources にリンクのインターフェイスがある。"),
                 ("RT01 との LDP セッションは確立していない。", "State は Oper。")],
         notes=["Session Protection の state は Incomplete で、Discovery Sources はリンクの 1 つだけ。",
                "targeted ハローは `xmit` だけで、RT01 が受け入れていない(RT01 に `mpls ldp discovery targeted-hello accept` を入れると Ready になる)。"],
         proof=[("poc/xr/ldp-f.log", "Enabled, state: Incomplete")]),
    dict(id="prot_rdy", kind="ldp_protect", board="ldp", ex=["PROT_RDY"],
         lead="XR01 の LDP にセッション保護を設定し、RT01 に targeted ハローの受け入れを設定しました。XR01 で次の出力を得ました。",
         ask="RT01 とのセッションの保護について、正しいものは次のうちどれですか。",
         ok="リンクのハローと targeted ハローの両方があり、リンクのハローが途絶えてもセッションを保てる状態になっている。",
         bad=[("リンクのハローは途絶えており、targeted ハローだけで、保持時間の間セッションを保っている状態になっている。", "Discovery Sources にリンクと Targeted Hello の両方があり、state は Ready。リンクが切れた状態なら Protecting と出る。"),
              ("XR01 は targeted ハローを送っているが、RT01 から返ってきておらず、保護はまだ成立していない状態である。", "state は Ready で、保護は成立している。片方向なら Incomplete と出る。"),
              ("リンクのハローと targeted ハローの両方があるが、RT01 から受け取ったラベルは保護の間は使われない。", "保護はセッションと束縛を保つ機能で、ラベルは通常どおり使われる。")],
         trues=["Discovery Sources にリンクと targeted がある。", "RT01 との間のセッション保護は成立している。", "RT01 との LDP セッションは確立している。"],
         falses=[("XR01 と RT01 の間のリンクのハローは途絶えている。", "Discovery Sources にリンクのインターフェイスがある。"),
                 ("セッション保護の保持時間のカウントダウンが動いている。", "Holdup timer remaining の行は無い。動くのは Protecting のとき。"),
                 ("RT01 との targeted ハローは片方向である。", "state は Ready。片方向なら Incomplete。")],
         notes=["Discovery Sources はリンクと Targeted Hello の 2 つで、Session Protection の state は Ready。"],
         proof=[("poc/xr/ldp-f.log", "Enabled, state: Ready")]),
    dict(id="prot_on", kind="ldp_protect", board="ldp", ex=["PROT_ON"],
         lead="セッション保護が Ready の状態で、XR01 と RT01 の間のリンクの通信を止めました。約 20 秒後に XR01 で次の出力を得ました。",
         ask="このときの RT01 とのセッションについて、正しいものは次のうちどれですか。",
         ok="リンクのハローは途絶えているが、targeted ハローでセッションを保ち、RT01 から受け取ったラベルの束縛も保持している。",
         bad=[("リンクのハローが途絶えてセッションは切れ、RT01 から受け取ったラベルの束縛も保持時間を待たずに消えている。", "State は Oper で Up time も続いている。保護はこの間、束縛を保持する。"),
              ("リンクのハローと targeted ハローの両方でセッションを保ち、RT01 から受け取ったラベルの束縛も保持している。", "Discovery Sources は Targeted Hello の 1 つだけで、リンクは消えている。"),
              ("XR01 は targeted ハローを送っているが、RT01 から返ってきておらず、ラベルの束縛を保持できていない。", "state は Protecting で、targeted ハローでセッションを保っている。")],
         trues=["XR01 と RT01 の間のリンクのハローは途絶えている。", "XR01 は targeted ハローでセッションを保っている。", "セッション保護の保持時間のカウントダウンが動いている。"],
         falses=[("RT01 との LDP セッションは切れている。", "State は Oper。"),
                 ("Discovery Sources にリンクが残っている。", "Discovery Sources は Targeted Hello だけ。"),
                 ("RT01 から受け取ったラベルの束縛は消えている。", "保護の間は束縛を保持する。")],
         notes=["Discovery Sources は Targeted Hello だけで、state は Protecting、Holdup timer remaining が減っていく。",
                "リンクが戻っても Up time は連続し、ラベルを配り直さずに済む。"],
         proof=[("poc/xr/ldp-f3.log", "Enabled, state: Protecting"), ("poc/xr/ldp-f3.log", "Holdup timer remaining")]),
    # ---------------- 3.1.c 転送アドレス ----------------
    dict(id="transport", kind="ldp_transport", board="ldp", ex=["TRANSPORT"],
         lead="XR01 と RT01 の間の LDP セッションが上がりません。RT01 で次の出力を得ました(Ethernet0/0 が XR01 側です)。",
         ask="セッションが上がらない原因として、最も適切なものは次のうちどれですか。",
         ok="RT01 は XR01 のハローを受け取っているが、ハローが示す転送アドレス 10.255.255.1 への経路が無く、TCP のセッションを張れない。",
         bad=[("RT01 は XR01 のハローを受け取っているが、ハローの保持時間が両端で一致せず、TCP のセッションを張る前に隣接を捨てている。", "Hold time は 15 秒、Proposed local/peer も 15/15 で一致している。表示の `no route to transport addr` が原因。"),
              ("RT01 は XR01 のハローを受信できておらず、ハローが示す転送アドレスを学べないまま、TCP のセッションを張れない。", "Ethernet0/0 は xmit/recv で、XR01 の LDP Id も見えている。ハローは届いている。"),
              ("RT01 は XR01 のハローを受け取っているが、両端の MD5 パスワードが一致せず、TCP のセッションを張れない。", "Password は not required で、認証は使っていない。"),
              ("RT01 は XR01 のハローを受け取っているが、LDP の ID が XR01 と重複しており、TCP のセッションを張れない。", "RT01 は 10.255.0.11:0、XR01 は 10.255.0.1:0 で重複していない。")],
         notes=["XR01 の行に `LDP Id: 10.255.0.1:0; no route to transport addr` とあり、XR01 の Transport IP addr は 10.255.255.1。",
                "ハローは届いている(xmit/recv)ので、TCP を張る相手のアドレスへの経路が問題になる。"],
         proof=[("poc/xr/expM8-walk1.log", "no route to transport addr")]),
    # ---------------- 3.1.d Unified MPLS ----------------
    dict(id="um_h1", kind="umpls_stack", board="umpls", ex=["UM_RT02_BGP", "UM_RT02_LFIB", "UM_RT01_LFIB", "UM_XR01_LFIB", "UM_RT04_LFIB"],
         lead="RT02 の Loopback0 から RT05 の Loopback0(10.255.0.15)へ ping を送ります。各機器で次の出力を得ました。",
         ask="エコー要求が RT02 から RT01 への線の上を運ばれるとき、付いている MPLS のラベルとして正しいものは次のうちどれですか。ラベルは外側(先頭)から順に、左から書いています。",
         ok=_st(20, 24003),
         bad=[(_st(24003, 20), "外側と内側が逆。外側は XR01 までの LDP のラベル 20、内側が XR01 の決めた BGP のラベル 24003。"),
              (_st(24003), "RT01 は BGP を持たないので 24003 を知らない。外側に XR01 までの LDP のラベルが要る。"),
              (_st(20), "20 だけでは XR01 で RT05 宛てと分からない。内側に XR01 が決めた 24003 を積む。"),
              (_st(0, 24003), "0(explicit null)に付け替えるのは RT01 で、RT01 から XR01 の区間の話。")],
         notes=["RT02 の BGP の表で 10.255.0.15/32 はネクスト ホップ 10.255.0.1(XR01)・Out label 24003。",
                "XR01 のループバックへの LDP のラベルは、RT02 の表の 10.255.0.1/32 の行の Outgoing の 20。"],
         proof=[("poc/xr/umpls-d4.log", "1 10.0.12.11 [MPLS: Labels 20/24003 Exp 0]")]),
    dict(id="um_h2", kind="umpls_stack", board="umpls", ex=["UM_RT02_BGP", "UM_RT02_LFIB", "UM_RT01_LFIB", "UM_XR01_LFIB", "UM_RT04_LFIB"],
         lead="RT02 の Loopback0 から RT05 の Loopback0(10.255.0.15)へ ping を送ります。各機器で次の出力を得ました。",
         ask="エコー要求が RT01 から XR01 への線の上を運ばれるとき、付いている MPLS のラベルとして正しいものは次のうちどれですか。ラベルは外側(先頭)から順に、左から書いています。",
         ok=_st(0, 24003),
         bad=[(_st(24003), "RT01 の表で 10.255.0.1/32 の Outgoing は explicit-n。外側を外さず 0 に付け替える。"),
              (_st(20, 24003), "20 は RT01 自身が決めた番号(Local)。RT01 は Outgoing の列のとおりに付け替える。"),
              (_st(16, 24003), "16 は XR01 が RT04 へ送るときの番号で、この区間のものではない。"),
              (_st(0), "RT01 は外側だけを付け替える。内側の 24003 は XR01 まで残る。")],
         notes=["RT01 の表で Local 20 の行は Outgoing が explicit-n(XR01 が explicit null を広告している)。",
                "内側の 24003 は RT01 が見ないのでそのまま残る。"],
         proof=[("poc/xr/umpls-d4.log", "2 10.0.1.1 [MPLS: Labels 0/24003 Exp 0]")]),
    dict(id="um_h3", kind="umpls_stack", board="umpls", ex=["UM_RT02_BGP", "UM_RT02_LFIB", "UM_RT01_LFIB", "UM_XR01_LFIB", "UM_RT04_LFIB"],
         lead="RT02 の Loopback0 から RT05 の Loopback0(10.255.0.15)へ ping を送ります。各機器で次の出力を得ました。",
         ask="エコー要求が XR01 から RT04 への線の上を運ばれるとき、付いている MPLS のラベルとして正しいものは次のうちどれですか。ラベルは外側(先頭)から順に、左から書いています。",
         ok=_st(16),
         bad=[(_st(16, 24003), "XR01 は 24003 を Outgoing の 16 に付け替える。24003 を残して積み増すのではない。"),
              (_st(24003), "24003 は XR01 自身が決めた番号(Local)。XR01 は Outgoing の列の 16 に付け替える。"),
              (_st(0, 16), "0 は RT01 から XR01 の区間の外側で、XR01 が外す。"),
              (NOLABEL, "XR01 の表で 24003 の行の Outgoing は 16 で、ラベルは残る。")],
         notes=["XR01 は外側の 0 を外し、24003 の行で Outgoing の 16 に付け替えて Gi0/0/0/2 から RT04 へ送る。",
                "16 は RT04 が RT05 のループバックに決めた LDP のラベル(RT04 の表の Local 16)。"],
         proof=[("poc/xr/umpls-d4.log", "24003  16          10.255.0.15/32     Gi0/0/0/2")]),
    dict(id="um_h4", kind="umpls_stack", board="umpls", ex=["UM_RT02_BGP", "UM_RT02_LFIB", "UM_RT01_LFIB", "UM_XR01_LFIB", "UM_RT04_LFIB"],
         lead="RT02 の Loopback0 から RT05 の Loopback0(10.255.0.15)へ ping を送ります。各機器で次の出力を得ました。",
         ask="エコー要求が RT04 から RT05 への線の上を運ばれるとき、付いている MPLS のラベルとして正しいものは次のうちどれですか。ラベルは外側(先頭)から順に、左から書いています。",
         ok=NOLABEL,
         bad=[(_st(16), "RT04 の表で Local 16 の行の Outgoing は Pop Label。RT04 はラベルを外して RT05 へ渡す(PHP)。"),
              (_st(0), "0 を付けるのは Outgoing が explicit-n の行。10.255.0.15/32 の行は Pop Label。"),
              (_st(24003), "24003 は XR01 が 16 に付け替えた時点で消えている。")],
         notes=["RT04 の表で Local 16 の行(10.255.0.15/32)は Outgoing が Pop Label で、RT05 には IP パケットとして届く。"],
         proof=[("poc/xr/umpls-d4.log", "16         Pop Label  10.255.0.15/32")]),
    # ---------------- 3.3.a SRGB とインデックス ----------------
    dict(id="sid_rt01", kind="sid_label", board="sr", ex=["SR_DB"],
         lead="XR01 で IS-IS のデータベースを確認しました。",
         ask="この SR ドメインで、RT01 のプレフィックス SID を指す MPLS ラベルの値は次のうちどれですか。",
         ok="`16011`",
         bad=[("`11`", "11 はインデックス。ラベルは SRGB の先頭 16000 にインデックスを足した値。"),
              ("`16012`", "16012 は RT02(インデックス 12)のラベル。"),
              ("`8011`", "Range の 8000 は SRGB の大きさで、先頭の値ではない。先頭は SRGB Base の 16000。"),
              ("`24`", "24 は RT01 が RT02 向けのリンクに割り当てた隣接 SID。プレフィックス SID ではない。")],
         notes=["RT01 の LSP の Prefix-SID Index は 11、SRGB Base は 16000。16000 + 11 = 16011。"],
         proof=[("poc/xr/sr-e3.log", "L2 10.255.0.11/32 [20/115] Label: 16011")]),
    dict(id="sid_rt02", kind="sid_label", board="sr", ex=["SR_DB"],
         lead="XR01 で IS-IS のデータベースを確認しました。",
         ask="この SR ドメインで、RT02 のプレフィックス SID を指す MPLS ラベルの値は次のうちどれですか。",
         ok="`16012`",
         bad=[("`12`", "12 はインデックス。ラベルは SRGB の先頭 16000 にインデックスを足した値。"),
              ("`16013`", "16013 は RT03(インデックス 13)のラベル。"),
              ("`8012`", "Range の 8000 は SRGB の大きさで、先頭の値ではない。先頭は SRGB Base の 16000。"),
              ("`26`", "26 は RT02 が RT01 向けのリンクに割り当てた隣接 SID。プレフィックス SID ではない。")],
         notes=["RT02 の LSP の Prefix-SID Index は 12、SRGB Base は 16000。16000 + 12 = 16012。"],
         proof=[("poc/xr/sr-e3.log", "L2 10.255.0.12/32 [30/115] Label: 16012")]),
    dict(id="sid_rt03", kind="sid_label", board="sr", ex=["SR_DB"],
         lead="XR01 で IS-IS のデータベースを確認しました。",
         ask="この SR ドメインで、RT03 のプレフィックス SID を指す MPLS ラベルの値は次のうちどれですか。",
         ok="`16013`",
         bad=[("`13`", "13 はインデックス。ラベルは SRGB の先頭 16000 にインデックスを足した値。"),
              ("`16011`", "16011 は RT01(インデックス 11)のラベル。"),
              ("`8013`", "Range の 8000 は SRGB の大きさで、先頭の値ではない。先頭は SRGB Base の 16000。"),
              ("`22`", "22 は RT03 が XR01 向けのリンクに割り当てた隣接 SID。プレフィックス SID ではない。")],
         notes=["RT03 の LSP の Prefix-SID Index は 13、SRGB Base は 16000。16000 + 13 = 16013。"],
         proof=[("poc/xr/sr-fg.log", "SID[0]: 16013")]),
    # ---------------- 3.3.b LDP と SR の併存 ----------------
    dict(id="prefer_ldp", kind="sr_prefer", board="sr", ex=["SR_CEF_LDP"],
         lead="LDP が動いているコアで、XR01、RT01、RT02、RT03 の IS-IS に SR を有効にしました(`sr-prefer` は入れていません)。XR01 で RT02 のループバックの転送を確認しました。",
         ask="XR01 が積むラベルについて、正しいものは次のうちどれですか。",
         ok="SR のラベル 16012 も持っているが、既定で LDP のラベルが優先され、RT01 が LDP で配った 16 を積んでいる。",
         bad=[("RT02 のプレフィックス SID を受け取っておらず、SR のラベルが無いまま、RT01 が LDP で配った 16 を積んでいる。", "出力に context-label:16012 があり、SR のラベルは存在する。既定で LDP が優先されているだけ。"),
              ("SR のラベルを優先しており、RT02 のインデックスと SRGB から計算した値として 16 を積んでいる。", "SRGB 16000 + インデックス 12 は 16012。16 は RT01 が LDP で配った番号。"),
              ("SR のラベル 16012 も持っているが、SRGB の中の値を優先する規則で、SRGB の中にある 16 を積んでいる。", "16 は SRGB(16000〜23999)の外。積んでいるのは LDP のラベル。")],
         notes=["出力の `context-label:16012` が SR のラベルで、`labels imposed {16}` が実際に積むラベル。",
                "IS-IS のアドレス ファミリに `segment-routing mpls sr-prefer` を入れると 16012 に変わる。"],
         proof=[("poc/xr/sr-c.log", "local label 24002      labels imposed {16}")]),
    dict(id="prefer_sr", kind="sr_prefer", board="sr", ex=["SR_CEF_SR"],
         lead="LDP と SR が併存しているコアで、XR01 の IS-IS のアドレス ファミリに `segment-routing mpls sr-prefer` を入れました。XR01 で RT02 のループバックの転送を確認しました。",
         ask="XR01 が RT01 へ送るパケットの外側のラベルについて、正しいものは次のうちどれですか。",
         ok="16012 で、RT01 の SRGB の先頭に RT02 のインデックスを足した値である。",
         bad=[("16 で、RT01 が LDP で RT02 のループバックに割り当てて配った番号である。", "`labels imposed {16012}` に変わっている。sr-prefer で SR のラベルを積む。"),
              ("16012 で、XR01 が RT01 へのリンクに割り当てた隣接 SID の値である。", "16012 は RT02 のプレフィックス SID のラベルで、リンクを指す隣接 SID ではない。"),
              ("12 で、RT02 のインデックスを SRGB の先頭に足さずそのまま積んだ値である。", "インデックスはそのままラベルにしない。SRGB の先頭に足す。")],
         notes=["`labels imposed {16012}` は、次の機器 RT01 の SRGB 16000 + RT02 のインデックス 12。"],
         proof=[("poc/xr/sr-c.log", "local label 16012      labels imposed {16012}")]),
    # ---------------- 3.3.d TI-LFA ----------------
    dict(id="ti_pq", kind="tilfa_stack", board="sr", ex=["TI_RT01"],
         lead="XR01 の両方のコア インターフェイスで TI-LFA を有効にし、RT01 のループバックの保護を確認しました。",
         ask="XR01 と RT01 の間のリンクが切れた直後、XR01 が RT01 のループバック宛てのパケットに付けて RT03 へ送るラベルとして正しいものは次のうちどれですか。ラベルは外側(先頭)から順に、左から書いています。",
         ok=_st(16012, 16011),
         bad=[(_st(16011), "16011 だけで RT03 に渡すと、RT03 から RT01 への最短経路は XR01 経由と RT02 経由が等コスト(110)で、切れたリンクへ戻るおそれがある。P ノード RT02 まで 16012 で運ぶ。"),
              (_st(16013, 16012, 16011), "16013 は次の機器 RT03 のノード SID。次の機器へのラベルは PHP で外れるので線の上には載らない。"),
              (_st(16011, 16012), "外側と内側が逆。先に P ノード RT02 へ運ぶ 16012 が外側で、宛先の 16011 が内側。"),
              (_st(16012), "16012 だけでは RT02 で止まる。RT02 から RT01 へ運ぶ 16011 が内側に要る。")],
         notes=["Backup path は RT03 経由の TI-LFA で、P node は RT02(Label 16012)、Prefix label は 16011。",
                "CEF の予備の経路でも `labels imposed {16012 16011}`。"],
         proof=[("poc/xr/sr-e3.log", "local label 16011      labels imposed {16012 16011}")]),
    dict(id="ti_lfa", kind="tilfa_stack", board="sr", ex=["TI_RT02"],
         lead="XR01 の両方のコア インターフェイスで TI-LFA を有効にし、RT02 のループバックの保護を確認しました。",
         ask="XR01 と RT01 の間のリンクが切れた直後、XR01 が RT02 のループバック宛てのパケットに付けて RT03 へ送るラベルとして正しいものは次のうちどれですか。ラベルは外側(先頭)から順に、左から書いています。",
         ok=_st(16012),
         bad=[(_st(16013, 16012), "RT03 は次の機器なので、RT03 のノード SID は線の上に載らない。"),
              (_st(16011, 16012), "RT01 へは向かわない。RT03 は RT02 への最短経路(メトリック 100)で、XR01 へ戻らずに運べる。"),
              (NOLABEL, "予備の経路の行に Label: 16012 とあり、XR01 は RT02 のラベルを付けて RT03 へ送る。"),
              (_st(16012, 16011), "宛先は RT02 なので、16012 で足りる。RT01 のラベルは要らない。")],
         notes=["Backup path は LFA で、RT03 へ Label 16012。RT03 の最短経路は XR01 へ戻らない(100 < 100 + 20)ので、追加のラベルは要らない。"],
         proof=[("poc/xr/sr-e3.log", "Backup path: LFA, via 10.0.3.13, GigabitEthernet0/0/0/1, Label: 16012")]),
    dict(id="ti_adj", kind="tilfa_stack", board="sr", ex=["TI_ADJ"], extra=BOARD_NOTE_ADJ,
         lead="XR01 の両方のコア インターフェイスで TI-LFA を有効にし、RT01 のループバックの保護を確認しました。",
         ask="XR01 と RT01 の間のリンクが切れた直後、XR01 が RT01 のループバック宛てのパケットに付けて RT03 へ送るラベルとして正しいものは次のうちどれですか。ラベルは外側(先頭)から順に、左から書いています。",
         ok=_st(23, 16011),
         bad=[(_st(16012, 16011), "RT03 から RT02 への最短経路は XR01 経由(10+10+10=30)で、メトリック 100 の直結より短い。16012 だと切れたリンクの方へ戻る。"),
              (_st(16013, 23, 16011), "16013 は次の機器 RT03 のノード SID で、線の上には載らない(表示の ImpNull)。"),
              (_st(23), "23 は RT03 から RT02 へのリンクを指すだけ。RT02 から RT01 へ運ぶ 16011 が内側に要る。"),
              (_st(16011, 23), "外側と内側が逆。RT03 が先に見るのは隣接 SID の 23。")],
         notes=["P node は RT03(ImpNull= 線の上に載らない)、Q node は RT02(Label 23= RT03 から RT02 への隣接 SID)、Prefix label は 16011。",
                "CEF の予備の経路でも `labels imposed {ImplNull 23 16011}`。"],
         proof=[("poc/xr/sr-e7b.log", "labels imposed {ImplNull 23 16011}")]),
    # ---------------- 3.3.c SR ポリシー ----------------
    dict(id="te_a", kind="srte_stack", board="sr", ex=["TE_POLICY", "TE_CEF_A"],
         lead="XR01 に色 100・終点 RT02 の SR ポリシーを設定し、顧客 A の経路(10.101.2.0/24)に色 100 を付けました。RT02 が顧客 A のこの経路に割り当てた VPN のラベルは 22 です。XR01 で次の出力を得ました。",
         ask="顧客 A の 10.101.2.0/24 宛てのパケットが XR01 から出るときの線と、付いている MPLS のラベルとして正しいものは次のうちどれですか。ラベルは外側(先頭)から順に、左から書いています。",
         ok="XR01 から RT03 への線で " + _st(16012, 22),
         bad=[("XR01 から RT03 への線で " + _st(16013, 16012, 22), "16013 は次の機器 RT03 のノード SID で、PHP で外れて線の上には載らない。"),
              ("XR01 から RT03 への線で " + _st(24003, 22), "24003 はポリシーのバインディング SID で、XR01 の中だけの番号。線の上には出ない。"),
              ("XR01 から RT01 への線で " + _st(16012, 22), "色 100 の経路はポリシーに乗り、SID リストの先頭 16013 の RT03 へ向かう。RT01 は IGP の最短経路の場合。"),
              ("XR01 から RT03 への線で " + _st(16012, 24), "24 は顧客 B の経路の VPN のラベル。顧客 A のこの経路は 22。")],
         notes=["ポリシーの SID リストは 16013、16012。先頭の 16013 は次の機器 RT03 のノード SID なので外れ、16012 が外側に残る。",
                "顧客 A の traceroute の RT03 のホップで `Labels 16012/22` を実測。"],
         proof=[("poc/xr/sr-fg.log", "2 10.0.3.13 [AS 64500] [MPLS: Labels 16012/22 Exp 0]")]),
    dict(id="te_b", kind="srte_stack", board="sr", ex=["TE_POLICY", "TE_CEF_B"],
         lead="XR01 に色 100・終点 RT02 の SR ポリシーを設定し、顧客 A の経路にだけ色 100 を付けました。顧客 B の経路(10.102.2.0/24)に色は付けていません。XR01 で次の出力を得ました。",
         ask="顧客 B の 10.102.2.0/24 宛てのパケットが XR01 から出るときの線と、付いている MPLS のラベルとして正しいものは次のうちどれですか。ラベルは外側(先頭)から順に、左から書いています。",
         ok="XR01 から RT01 への線で " + _st(16012, 24),
         bad=[("XR01 から RT03 への線で " + _st(16012, 24), "顧客 B の経路に色は無くポリシーに乗らない。CEF の次のホップは 10.0.1.11(RT01)。"),
              ("XR01 から RT03 への線で " + _st(16013, 16012, 24), "ポリシーに乗るのは色 100 の経路だけ。顧客 B は IGP の最短経路で RT01 へ向かう。"),
              ("XR01 から RT01 への線で " + _st(24003, 24), "24003 はポリシーのバインディング SID で、顧客 B の経路は使わない。"),
              ("XR01 から RT01 への線で " + _st(16012, 22), "22 は顧客 A の経路の VPN のラベル。顧客 B のこの経路は 24。")],
         notes=["顧客 B の経路は色が無く、CEF は `10.0.1.11/32 GigabitEthernet0/0/0/0 labels imposed {16012 24}`。",
                "顧客 B の traceroute の RT01 のホップで `Labels 16012/24` を実測。"],
         proof=[("poc/xr/sr-fg.log", "2 10.0.1.11 [MPLS: Labels 16012/24 Exp 0]")]),
    # ---------------- 3.2.b RSVP の信号 ----------------
    dict(id="flow_label", kind="rsvp_flow", board="te", ex=["RSVP_HEAD", "RSVP_P1_FIB"],
         lead="PE1 から PE2 へ tunnel-te1 を張りました。道は PE1→P1→P2→PE2 です。PE1 と P1 で次の出力を得ました。",
         ask="PE1 の `OutLabel` に表示されている 24000 について、正しいものは次のうちどれですか。",
         ok="P1 が割り当て、Resv の LABEL オブジェクトで PE1 へ伝えた値である。",
         bad=[("PE1 が割り当て、Path の LABEL オブジェクトで P1 へ伝えた値である。", "ラベルは下流の機器が割り当てる。Path が運ぶのは LABEL_REQUEST で、LABEL は Resv に載って上流へ届く。"),
              ("P2 が割り当て、Resv の LABEL オブジェクトで PE1 へ伝えた値である。", "P2 の Resv が届くのは隣の P1 まで。PE1 が使う値は隣の P1 が割り当てる(P2 の値もたまたま同じ 24000)。"),
              ("P1 が割り当て、Path の LABEL_REQUEST で PE1 へ伝えた値である。", "LABEL_REQUEST はラベルを求める印で値を持たず、Path に載って下流へ向かう。"),
              ("PE2 が割り当て、全区間で共通に使う値として PE1 へ伝えた値である。", "RSVP のラベルはリンクごとに下流の機器が決める。全区間で共通の値ではない。")],
         notes=["PE1 の `RSVP Resv Info` の OutLabel が 24000 で、P1 の転送表の Local 24000 がこれを受ける。",
                "ラベルは下流の機器が割り当て、Resv の LABEL オブジェクトで 1 つ上流の機器へ伝える(RFC 3209)。"],
         proof=[("poc/xr/expTE-t1.log", "OutLabel: GigabitEthernet0/0/0/0, 24000"), ("poc/xr/expTE-t1.log", "24000  24000       TE: 1              Gi0/0/0/1")]),
    dict(id="flow_ero", kind="rsvp_flow", board="te", ex=["RSVP_HEAD"],
         lead="PE1 から PE2 へ tunnel-te1 を、path-option を dynamic にして張りました。PE1 で次の出力を得ました。",
         ask="出力の `Explicit Route` の情報について、正しいものは次のうちどれですか。",
         ok="PE1 が計算した道で、Path に載って下流へ向かって運ばれる。",
         bad=[("PE2 が計算した道で、Resv に載って上流へ向かって運ばれる。", "道を計算するのはヘッドエンドの PE1。ERO は Path のオブジェクト。"),
              ("PE1 が計算した道で、Resv に載って上流へ向かって運ばれる。", "Resv は終点から上流へ流れるメッセージで、道の指定(ERO)は運ばない。"),
              ("各機器が順に計算した道で、Path に載って上流へ運ばれる。", "Path は下流へ向かう。ERO はヘッドエンドが CSPF で計算した道。"),
              ("PE1 が計算した道で、IS-IS の LSP に載って全機器へ運ばれる。", "IS-IS が運ぶのはリンクの属性で、個々の TE LSP の道は運ばない。")],
         notes=["出力の `RSVP Path Info` の下に Explicit Route があり、4 つのホップが並ぶ。",
                "動的な path-option では PE1 が CSPF で道を計算し、ERO として Path に入れて下流へ送る(RFC 3209)。"],
         proof=[("poc/xr/expTE-t1.log", "Strict, 10.0.13.3/32")]),
    dict(id="flow_request", kind="rsvp_flow", board="te", ex=["RSVP_HEAD"],
         lead="PE1 から PE2 へ tunnel-te1 を張りました。PE1 で次の出力を得ました。",
         ask="この LSP を張るときの LABEL_REQUEST と LABEL について、正しいものは次のうちどれですか。",
         ok="LABEL_REQUEST は Path で下流へ、LABEL は Resv で上流へ運ばれる。",
         bad=[("LABEL_REQUEST は Resv で上流へ、LABEL は Path で下流へ運ばれる。", "向きが逆。ラベルを求める印は Path で下流へ、ラベルの値は Resv で上流へ流れる。"),
              ("LABEL_REQUEST も LABEL も Path に載り、下流へ運ばれる。", "LABEL は Resv に載る。下流の機器が決めた値を上流へ伝えるオブジェクト。"),
              ("LABEL_REQUEST も LABEL も Resv に載り、上流へ運ばれる。", "LABEL_REQUEST は Path に載る。Path を受けた機器がラベルを用意する合図になる。"),
              ("LABEL_REQUEST は Path で下流へ、LABEL は PathErr で上流へ運ばれる。", "PathErr はエラーの通知。ラベルは Resv で運ばれる。")],
         notes=["RFC 3209: LABEL_REQUEST は Path のオブジェクト、LABEL は Resv のオブジェクト。",
                "出力でも、`RSVP Resv Info` の側に OutLabel(受け取ったラベル)が出ている。"],
         proof=[("poc/xr/expTE-t1.log", "RSVP Resv Info:")]),
    dict(id="flow_php", kind="rsvp_flow", board="te", ex=["RSVP_P2_FIB", "RSVP_TAIL"],
         lead="PE1 から PE2 へ tunnel-te1 を張りました。道は PE1→P1→P2→PE2 です。P2 と PE2 で次の出力を得ました。",
         ask="P2 の転送表で Outgoing が `Pop` になっている理由として、正しいものは次のうちどれですか。",
         ok="PE2 が Resv の LABEL で implicit-null を P2 へ伝えた。",
         bad=[("P2 が Path の LABEL で implicit-null を PE2 へ伝えた。", "ラベルは下流の PE2 が決め、Resv で上流の P2 へ伝える。"),
              ("PE1 が Path の ERO で P2 にラベルを外すよう指示した。", "ERO は道の指定で、ラベルの操作は指示しない。"),
              ("PE2 が PathErr の通知で P2 にラベルを外すよう要求した。", "PathErr はエラーの通知。PHP の指示は Resv の LABEL の implicit-null。"),
              ("P2 が IS-IS の LSP を見て、終点の手前だと自分で判断した。", "P2 の動作は PE2 が Resv で返した LABEL に従うもので、IGP の情報では決めない。")],
         notes=["PE2 の表示は `InLabel: GigabitEthernet0/0/0/0, implicit-null` で、終点が implicit-null を割り当てている。",
                "implicit-null を受けた P2 はラベルを外して PE2 へ渡す(PHP)。"],
         proof=[("poc/xr/expTE-t3.log", "InLabel: GigabitEthernet0/0/0/0, implicit-null"), ("poc/xr/expTE-t1.log", "24000  Pop         TE: 1")]),
    dict(id="flow_patherr", kind="rsvp_flow", board="te", ex=["PRIO_TE1"],
         lead="PE1 の tunnel-te1 が down になりました。PE1 で次の出力を得ました。",
         ask="出力の PathErr について、正しいものは次のうちどれですか。",
         ok="P2(10.0.24.4)が発し、上流へ向かって PE1 まで届いた。",
         bad=[("P2(10.0.24.4)が発し、下流へ向かって PE2 まで届いた。", "PathErr は上流(ヘッドエンドの向き)へ流れる。下流へ流れるのは ResvErr。"),
              ("PE2(10.0.24.2)が発し、上流へ向かって PE1 まで届いた。", "`at` の 10.0.24.4 は P2 のアドレス。PE2 のアドレスは 10.0.24.2。"),
              ("PE1 が発し、P1 を経由して下流の P2 まで届いた。", "PE1 は受け取った側。PathErr は下流へは流れない。"),
              ("P1(10.0.13.3)が発し、上流へ向かって PE1 まで届いた。", "`at` の 10.0.24.4 は P2 のアドレスで、P1 のものではない。")],
         notes=["`PathErr(2,5) ... at 10.0.24.4` の `at` は、エラーを検出した機器のアドレス(第 4 オクテットの 4 は P2)。",
                "PathErr は Path と逆の向き、つまりヘッドエンドの方へ運ばれる(RFC 2205・3209)。"],
         proof=[("poc/xr/expTE-pr.log", "PathErr(2,5)-(Error: Admin (2), Suberror: flow preempted (5)) at 10.0.24.4")]),
    # ---------------- 3.2.a CSPF ----------------
    dict(id="cspf_bw", kind="te_cspf", board="te", ex=["CSPF_RSVP_P1"],
         cspf=dict(src="PE1", dst="PE2", bw=95, used={("PE1", "P1"): 10, ("P1", "P2"): 15, ("P2", "PE2"): 15, ("P3", "P1"): 5},
                   weight=60, path=("PE1", "P3", "P4", "PE2")),
         lead="どのリンクも予約できる帯域は 100 Mbps で、すべてのトンネルの優先度は 7/7 です。PE1 の tunnel-te1(10 Mbps)は PE1→P1→P2→PE2 を、P3 の Tunnel1(5 Mbps)は P3→P1→P2→PE2 を通っており、これらの予約は IGP で広告済みです。P1 で次の出力を得ました。",
         ask="PE1 に 95 Mbps の tunnel-te2(path-option は dynamic)を追加したとき、CSPF が選ぶ道は次のうちどれですか。",
         ok="PE1→P3→P4→PE2(TE metric の合計 60)",
         bad=[("PE1→P1→P2→PE2(TE metric の合計 30)", "PE1→P1 の空きは 90 Mbps、P1→P2 と P2→PE2 の空きは 85 Mbps で、95 Mbps に足りない。"),
              ("PE1→P3→P1→P2→PE2(TE metric の合計 50)", "P1→P2 と P2→PE2 は空きが 85 Mbps で、CSPF が取り除く。"),
              ("PE1→P1→P3→P4→PE2(TE metric の合計 60)", "PE1→P1 は空きが 90 Mbps で、CSPF が取り除く。"),
              ("PE1→P3→P4→P2→PE2(TE metric の合計 60)", "P2→PE2 は空きが 85 Mbps で、CSPF が取り除く。")],
         notes=["95 Mbps に足りないリンク= PE1→P1(空き 90)・P1→P2(空き 85)・P2→PE2(空き 85)。",
                "これらを取り除くと、PE1 から PE2 へ届く道は PE1→P3→P4→PE2 だけになる(TE metric 20+20+20=60)。"],
         proof=[("poc/xr/expTE-pr.log", "Bandwidth:    95000 kbps (CT0) Priority:  7  7"), ("poc/xr/expTE-pr.log", "Strict, 10.0.56.6"),
                ("poc/xr/expTE-b1.log", "GigabitEthernet0/0/0/1           100M           100M           15M ( 15%)")]),
    dict(id="cspf_nopath", kind="te_cspf", board="te", ex=["CSPF_RES100"],
         cspf=dict(src="PE1", dst="PE2", bw=200, weight=None),
         lead="どのリンクも物理帯域は 1 Gbps、予約できる帯域は 100 Mbps です。P3 で、P1 が広告する P1→P2 のリンクを確認しました。",
         ask="PE1 に 200 Mbps の tunnel-te9(path-option は dynamic)を追加したときの結果として、正しいものは次のうちどれですか。",
         ok="帯域を満たすリンクが無く道が見つからず、トンネルは down のままになる。",
         bad=[("物理帯域の 1 Gbps に収まり、PE1→P1→P2→PE2 で確立してトンネルは up になる。", "CSPF が比べるのは物理帯域ではなく、予約できる帯域(未予約帯域)。"),
              ("TE metric が最小の PE1→P1→P2→PE2 で確立し、超えた分の通信だけを落とす。", "帯域を満たさないリンクは計算の前に取り除かれ、Path は送られない。"),
              ("帯域の制約を外して IGP の最短経路で確立し、トンネルは up になる。", "制約を満たす道が無ければトンネルは上がらない。制約を自動で外す動作は無い。"),
              ("要求の帯域を 100 Mbps へ自動で下げて確立し、トンネルは up になる。", "要求の帯域を自動で下げる動作は、この設定には無い。")],
         notes=["どのリンクも予約できる帯域は 100 Mbps なので、200 Mbps の要求ではすべてのリンクが取り除かれる。",
                "実機の表示は `No path to destination, 10.255.0.2 (node unreachable)` で、トンネルは Oper down。"],
         proof=[("poc/xr/expTE-b1.log", "No path to destination, 10.255.0.2 (node unreachable)"), ("poc/xr/expTE-b1.log", "Reservable Global Pool BW: 100000 kbits/sec")]),
    dict(id="cspf_aff_in", kind="te_cspf", board="te", ex=["CSPF_COLOR_P1", "CSPF_COLOR_P2", "CSPF_DEF_AFF"],
         cspf=dict(src="PE1", dst="PE2", ban={("P1", "P2")}, weight=60, avoid=("P1", "P2")),
         lead="P1 の P2 向きのインターフェイスにだけ attribute-flags 0x1 を設定しました。PE1 の tunnel-te22 にはアフィニティを設定していません。PE1 で次の出力を得ました。",
         ask="PE1→PE2 の tunnel-te22(path-option は dynamic)について、CSPF が選ぶ道の TE metric の合計として正しいものは次のうちどれですか。",
         ok="60 で、P1→P2 の向きのリンクは通らない。",
         bad=[("30 で、P1→P2 の向きのリンクを通る。", "既定のマスク 0xffff は色 0x1 のビットを含む。値 0x0 と一致しない P1→P2 は取り除かれる。"),
              ("50 で、P1→P2 の向きのリンクを通る。", "50 の道は PE1→P3→P1→P2→PE2 などで P1→P2 を通る。P1→P2 は取り除かれている。"),
              ("50 で、P1→P2 の向きのリンクは通らない。", "P1→P2 を通らない道の最小は 60。"),
              ("道が無く、tunnel-te22 は down のままになる。", "P1→P2 を取り除いても、P3 と P4 を通る道が残る。")],
         notes=["トンネルの既定のアフィニティは 0x0/0xffff で、下位 16 ビットのどれかに色が付いたリンクを避ける。",
                "P1→P2 を除くと最小は 60(同じ 60 の道が複数あるので、どの道かはこの問題では問わない)。"],
         proof=[("poc/xr/expTE-af3.log", "Accumulative metrics: TE 60 IGP 60"), ("poc/xr/expTE-af3.log", "Affinity: 0x0/0xffff"), ("poc/xr/expTE-af.log", "Affinity: 0x00000001")]),
    dict(id="cspf_aff_out", kind="te_cspf", board="te", ex=["CSPF_DEF_AFF"],
         cspf=dict(src="PE1", dst="PE2", weight=30, path=("PE1", "P1", "P2", "PE2")),
         lead="P1 の P2 向きのインターフェイスにだけ attribute-flags 0x10000 を設定しました。PE1 の tunnel-te22 にはアフィニティを設定していません。PE1 で次の出力を得ました。",
         ask="PE1→PE2 の tunnel-te22(path-option は dynamic)について、CSPF が選ぶ道の TE metric の合計として正しいものは次のうちどれですか。",
         ok="30 で、P1→P2 の向きのリンクを通る。",
         bad=[("60 で、P1→P2 の向きのリンクは通らない。", "既定のマスク 0xffff は 0x10000 のビットを見ない。P1→P2 は取り除かれない。"),
              ("50 で、P1→P2 の向きのリンクを通る。", "P1→P2 を通る道の最小は PE1→P1→P2→PE2 の 30。"),
              ("30 で、P1→P2 の向きのリンクは通らない。", "30 の道は PE1→P1→P2→PE2 だけで、P1→P2 を通る。"),
              ("道が無く、tunnel-te22 は down のままになる。", "どのリンクも取り除かれない。")],
         notes=["色 0x10000 は下位 16 ビットの外にあり、既定のマスク 0xffff では見られない。",
                "P1→P2 は取り除かれず、最短の PE1→P1→P2→PE2(10+10+10=30)を使う。"],
         proof=[("poc/xr/expTE-af3.log", "#### P1→P2 に色 0x10000"), ("poc/xr/expTE-af3.log", "Accumulative metrics: TE 30 IGP 30")]),
    dict(id="cspf_aff_mask", kind="te_cspf", board="te", ex=["CSPF_MASK_AFF"],
         cspf=dict(src="PE1", dst="PE2", ban={("P1", "P2")}, weight=60, avoid=("P1", "P2")),
         lead="P1 の P2 向きのインターフェイスにだけ attribute-flags 0x10000 を設定し、PE1 の tunnel-te21 に `affinity 0x0 mask 0x10000` を設定しました。PE1 で次の出力を得ました。",
         ask="PE1→PE2 の tunnel-te21(path-option は dynamic)について、CSPF が選ぶ道の TE metric の合計として正しいものは次のうちどれですか。",
         ok="60 で、P1→P2 の向きのリンクは通らない。",
         bad=[("30 で、P1→P2 の向きのリンクを通る。", "マスク 0x10000 が色のビットを見るので、値 0x0 と一致しない P1→P2 は取り除かれる。"),
              ("50 で、P1→P2 の向きのリンクを通る。", "50 の道は P1→P2 を通る。P1→P2 は取り除かれている。"),
              ("50 で、P1→P2 の向きのリンクは通らない。", "P1→P2 を通らない道の最小は 60。"),
              ("道が無く、tunnel-te21 は down のままになる。", "P1→P2 を取り除いても、P3 と P4 を通る道が残る。")],
         notes=["`0x0/0x10000` は、ビット 0x10000 が 0 のリンクだけを使う指定。P1→P2 はこのビットが 1 なので使えない。",
                "P1→P2 を除くと最小は 60(同じ 60 の道が複数あるので、どの道かはこの問題では問わない)。"],
         proof=[("poc/xr/expTE-af2.log", "Affinity: 0x0/0x10000"), ("poc/xr/expTE-af2.log", "Accumulative metrics: TE 60 IGP 60")]),
    dict(id="cspf_aff_rev", kind="te_cspf", board="te", ex=["CSPF_COLOR_P1", "CSPF_COLOR_P2"],
         cspf=dict(src="PE2", dst="PE1", ban={("P1", "P2")}, weight=30, path=("PE2", "P2", "P1", "PE1")),
         lead="P1 の P2 向きのインターフェイスにだけ attribute-flags 0x1 を設定しました。PE2 の tunnel-te1(宛先は PE1)にはアフィニティを設定していません。PE1 で次の出力を得ました。",
         ask="PE2→PE1 の tunnel-te1(path-option は dynamic)について、CSPF が選ぶ道は次のうちどれですか。",
         ok="PE2→P2→P1→PE1(TE metric の合計 30)",
         bad=[("PE2→P4→P3→PE1(TE metric の合計 60)", "色が付いているのは P1→P2 の向きだけ。P2→P1 の向きの色は 0 で、取り除かれない。"),
              ("PE2→P2→P4→P3→PE1(TE metric の合計 60)", "P2→P1 は使えるので、合計 30 の道のほうが小さい。"),
              ("PE2→P4→P3→P1→PE1(TE metric の合計 60)", "P2→P1 は使えるので、合計 30 の道のほうが小さい。"),
              ("PE2→P2→P4→P3→P1→PE1(TE metric の合計 60)", "P2→P1 は使えるので、合計 30 の道のほうが小さい。")],
         notes=["リンクの色は向きごとに広告される。P1 の LSP の P2 向きは 0x00000001、P2 の LSP の P1 向きは 0x00000000。",
                "PE2 から PE1 への計算では P2→P1 を使うので、最短の 30 のまま。"],
         proof=[("poc/xr/expTE-af.log", "Strict, 10.0.34.3"), ("poc/xr/expTE-af.log", "Affinity: 0x00000000")]),
    dict(id="cspf_te_metric", kind="te_cspf", board="te", ex=["CSPF_TE100"],
         cspf=dict(src="PE1", dst="PE2", te={("P1", "P2"): 100}, weight=60, avoid=("P1", "P2")),
         lead="P1 の P2 向きのインターフェイスに TE metric(admin-weight)100 を設定しました。IS-IS のメトリックは 10 のままです。PE1 で次の出力を得ました。",
         ask="PE1→PE2 のトンネル(path-option は dynamic・path-selection は既定)を新しく張るとき、CSPF が選ぶ道の TE metric の合計として正しいものは次のうちどれですか。",
         ok="60 で、P1→P2 の向きのリンクは通らない。",
         bad=[("30 で、P1→P2 の向きのリンクを通る。", "30 は IGP metric の合計。既定の CSPF は TE metric で比べる。"),
              ("120 で、P1→P2 の向きのリンクを通る。", "120 は PE1→P1→P2→PE2 の TE metric。P1→P2 を通らない 60 のほうが小さい。"),
              ("50 で、P1→P2 の向きのリンクは通らない。", "P1→P2 を通らない道の最小は 60。"),
              ("140 で、P1→P2 の向きのリンクを通る。", "140 は PE1→P3→P1→P2→PE2 の TE metric で、最小ではない。")],
         notes=["既定の `Metric Type` は TE。P1→P2 の TE metric が 100 なので、上の道は 10+100+10=120。",
                "P1→P2 を通らない道の最小は 60(同じ 60 の道が複数あるので、どの道かはこの問題では問わない)。"],
         proof=[("poc/xr/expTE-diag.log", "Accumulated Metrics: TE: 60, IGP: 60"), ("poc/xr/expTE-mt.log", "Admin. Weight: 100")]),
    dict(id="cspf_igp_metric", kind="te_cspf", board="te", ex=["CSPF_TE100"],
         cspf=dict(src="PE1", dst="PE2", te={("P1", "P2"): 100}, metric="igp", weight=30, path=("PE1", "P1", "P2", "PE2")),
         lead="P1 の P2 向きのインターフェイスに TE metric(admin-weight)100 を設定しました。IS-IS のメトリックは 10 のままです。PE1 のトンネルには `path-selection metric igp` を設定します。PE1 で次の出力を得ました。",
         ask="このトンネル(宛先は PE2・path-option は dynamic)を新しく張るとき、CSPF が選ぶ道は次のうちどれですか。",
         ok="PE1→P1→P2→PE2(IGP の合計 30・TE の合計 120)",
         bad=[("PE1→P3→P4→PE2(IGP の合計 60・TE の合計 60)", "`metric igp` では IGP metric で比べる。IGP の合計は 30 の道のほうが小さい。"),
              ("PE1→P1→P3→P4→PE2(IGP の合計 60・TE の合計 60)", "`metric igp` では IGP metric で比べる。IGP の合計は 30 の道のほうが小さい。"),
              ("PE1→P3→P1→P2→PE2(IGP の合計 50・TE の合計 140)", "IGP の合計 50 は最小ではない。"),
              ("PE1→P1→P2→P4→PE2(IGP の合計 50・TE の合計 140)", "IGP の合計 50 は最小ではない。")],
         notes=["`path-selection metric igp` で、CSPF は IGP metric の合計が最小の道を選ぶ。",
                "選ばれた道の TE metric は 120 のままで、表示は `Accumulative metrics: TE 120 IGP 30`。"],
         proof=[("poc/xr/expTE-diag2.log", "Accumulative metrics: TE 120 IGP 30"), ("poc/xr/expTE-diag2.log", "Metric Type: IGP (interface)")]),
    # ---------------- 3.2 トンネルへの載せ方 ----------------
    dict(id="st_auto", kind="te_steer", board="te", ex=["STEER_AUTO_RT", "STEER_AUTO_LSP", "STEER_AUTO_P3"],
         lead="PE1 の tunnel-te1(PE1→P1→P2→PE2)に `autoroute announce` を設定しました。設定の後に PE1 と P3 で次の出力を得ました。",
         ask="autoroute の効果として、正しいものは次のうちどれですか。",
         ok="PE1 の経路だけがトンネルへ向き、他のルータの経路は変わらない。",
         bad=[("トンネルが PE1 の LSP に隣接として載り、P3 の経路もトンネルへ向く。", "PE1 の LSP の隣接は P1 と P3 のままで、P3 の経路も P1 経由(Ethernet0/1)のまま。"),
              ("トンネルが PE1 の LSP に隣接として載るが、どの経路も変わらない。", "LSP に PE2 は載っておらず、PE1 の経路は tunnel-te1 へ向いている。"),
              ("PE1 の経路は変わらず、P3 の経路だけがトンネルへ向いている。", "向きが逆。変わったのはヘッドエンドの PE1 の経路。"),
              ("PE1 と P3 の両方の経路が、PE2 へのトンネルへ向いている。", "P3 の経路は Ethernet0/1 から P1 へ向いたまま。")],
         notes=["PE1 の経路は `via tunnel-te1`。autoroute はヘッドエンドの SPF でトンネルを使わせる機能。",
                "PE1 の LSP の隣接は P1 と P3 のままで、P3 の経路も変わっていない。"],
         proof=[("poc/xr/expTE-t2.log", "10.255.0.2, from 10.255.0.2, via tunnel-te1"), ("poc/xr/expTE-t2.log", "* 10.0.35.3, from 10.255.0.2, 00:12:42 ago, via Ethernet0/1")]),
    dict(id="st_static", kind="te_steer", board="te", ex=["STEER_STATIC"],
         lead="PE1 の tunnel-te30 の宛先は PE2 です。`router static` で 172.17.2.0/24 の出口を tunnel-te30 に設定しました。autoroute と forwarding adjacency は設定せず、静的経路の再配送もしていません。PE1 で次の出力を得ました。",
         ask="この設定の効果として、正しいものは次のうちどれですか。",
         ok="172.17.2.0/24 宛てだけがトンネルに入り、他のルータの経路は変わらない。",
         bad=[("172.17.2.0/24 が IS-IS に広告され、P1 もこの宛先をトンネルへ向ける。", "静的経路は再配送しない限り IGP に広告されない。P1 は te30 を持たない。"),
              ("PE2 より先のすべての宛先がトンネルに入り、他のルータの経路は変わらない。", "トンネルに入るのは静的経路で指定した宛先だけ。"),
              ("172.17.2.0/24 宛てはトンネルに入らず、IS-IS の最短経路で転送される。", "経路は `directly connected, via tunnel-te30` で、トンネルへ向いている。"),
              ("トンネルが IS-IS のリンクとして広告され、P1 もトンネルを経路に使う。", "リンクとして広告するのは forwarding adjacency で、ここでは設定していない。")],
         notes=["経路は `Known via \"static\"` で `directly connected, via tunnel-te30`。",
                "静的経路はヘッドエンドの中だけの設定で、再配送しない限り他のルータは知らない。"],
         proof=[("poc/xr/expXRT18-solved.log", "directly connected, via tunnel-te30")]),
    dict(id="st_fa_one", kind="te_steer", board="te", ex=["STEER_FA_ONE_LSP1", "STEER_FA_ONE_LSP2", "STEER_FA_ONE_P1"],
         lead="PE1 の tunnel-te1(宛先は PE2)にだけ `forwarding-adjacency` を設定しました。PE2 の tunnel-te1(宛先は PE1)には設定していません。autoroute はどちらも外しています。P3 で PE1 と PE2 の LSP を、トンネルを持たない P1 で PE2 のループバックへの経路を確認しました。",
         ask="P1 の経路が P2 経由のままである理由として、最も適切なものは次のうちどれですか。",
         ok="PE2 の LSP に PE1 への隣接が無く、片方向のリンクは SPF に使われない。",
         bad=[("PE1 の LSP に PE2 が載っておらず、FA の広告そのものが出ていない。", "PE1 の LSP に `IS-Extended PE2.00` がある。広告は出ている。"),
              ("FA はヘッドエンドの経路だけに効き、他のルータの SPF には使われない。", "両端に設定すると P1 も使う。他のルータに効かないのは autoroute。"),
              ("PE1 の LSP に PE2 が載っているが、その metric が P2 経由より大きい。", "FA の隣接の Metric は 10 で、P1 から PE1 経由でも合計 20 になる。"),
              ("P1 自身がトンネルを持たず、autoroute が無いとトンネルを使えない。", "FA が両端にそろえば、トンネルを持たない P1 も IGP のリンクとして使う。")],
         notes=["PE1 の LSP には PE2 への隣接があるが、PE2 の LSP の隣接は P2 と P4 だけ。",
                "片方向のリンクは SPF に使われない。FA は両端に設定して初めて他のルータの経路に効く。"],
         proof=[("poc/xr/expTE-fa.log", "IS-Extended PE2.00"), ("poc/xr/expTE-fa2-isis.log", "==== 片側だけ(PE1 のみ)")]),
    dict(id="st_fa_both", kind="te_steer", board="te", ex=["STEER_FA_BOTH_P1", "STEER_FA_BOTH_PE1"],
         lead="PE1 の tunnel-te1(宛先は PE2)と PE2 の tunnel-te1(宛先は PE1)の両方に `forwarding-adjacency` を設定しました。autoroute はどちらも外しています。トンネルを持たない P1 と PE1 で、PE2 のループバックへの経路を確認しました。",
         ask="P1 の経路が 2 本になった理由として、最も適切なものは次のうちどれですか。",
         ok="トンネルが IS-IS のリンクとして広告され、P1 は PE1 経由と P2 経由を等コストで使う。",
         bad=[("P1 が autoroute でトンネルを使い、PE1 経由と P2 経由を等コストで使う。", "autoroute はヘッドエンドだけの機能で、P1 にはトンネルが無い。"),
              ("PE1 が静的経路を IS-IS へ再配送し、P1 は PE1 経由と P2 経由を等コストで使う。", "静的経路は設定していない。経路は IS-IS(Known via \"isis CORE\")のまま。"),
              ("トンネルが IS-IS のリンクとして広告され、P1 は PE1 経由の道だけを使う。", "P1 の経路は 10.0.13.1(PE1)と 10.0.34.4(P2)の 2 本。"),
              ("トンネルが IS-IS のリンクとして広告され、P1 は P2 経由の道だけを使う。", "P1 の経路は 10.0.13.1(PE1)と 10.0.34.4(P2)の 2 本。")],
         notes=["PE1 から PE2 へはトンネルが metric 10 のリンクになり、P1 から PE1 経由は 10+10=20。",
                "P1 から P2 経由も 10+10=20 で等コストになり、次のホップが 2 つ並ぶ。"],
         proof=[("poc/xr/expTE-fa2-isis.log", "10.0.13.1, from 10.255.0.2, via GigabitEthernet0/0/0/0"), ("poc/xr/expTE-fa2-isis.log", "10.255.0.2, from 10.255.0.2, via tunnel-te1")]),
    # ---------------- 3.2.b 優先度と押しのけ ----------------
    dict(id="prio_reject", kind="te_prio", board="te", ex=["PRIO_ERR_XR"],
         lead="PE1 の tunnel-te7 に `priority 3 5` を設定してコミットしたところ、失敗しました。PE1 で次の出力を得ました。",
         ask="コミットが失敗した理由として、正しいものは次のうちどれですか。",
         ok="setup の 3 が hold の 5 より強い組み合わせは設定できない。",
         bad=[("hold の 5 が setup の 3 より強い組み合わせは設定できない。", "数値が小さいほど強い。3 は 5 より強く、ここで強いのは setup の側。"),
              ("優先度に使える範囲は 0 から 3 までで、5 は設定できない。", "優先度は 0〜7。`priority 5 3` は受け付けられる。"),
              ("setup と hold は必ず同じ値にしなければ設定できない。", "`priority 5 3` のように違う値も設定できる。"),
              ("トンネルに帯域を先に設定しておかないと、優先度は設定できない。", "エラーの文言は優先度の組み合わせについてのもの。")],
         notes=["`priority <setup> <hold>` で、0 が最高、7 が最低。`priority 3 5` は setup が hold より強い。",
                "XR はコミットで拒否する(`Setup priority may not be higher than hold priority`)。IOS も同じ組み合わせを拒否する。"],
         proof=[("poc/xr/expTE-sh_pri.log", "Setup priority may not be higher than hold priority")]),
    dict(id="prio_ios", kind="te_prio", board="te", ex=["PRIO_ERR_IOS"],
         lead="P3 の Tunnel7 で `tunnel mpls traffic-eng priority 3 5` を入力すると、次のメッセージが出て設定されませんでした。",
         ask="この Tunnel7 に設定できる `<setup> <hold>` の組み合わせは、次のうちどれですか。",
         ok="`5 3`",
         bad=[("`3 5`", "メッセージのとおり、setup の数値を hold より小さくはできない。"),
              ("`1 2`", "setup の 1 が hold の 2 より強く、同じ理由で拒否される。"),
              ("`4 6`", "setup の 4 が hold の 6 より強く、同じ理由で拒否される。"),
              ("`6 7`", "setup の 6 が hold の 7 より強く、同じ理由で拒否される。")],
         notes=["setup の数値は hold の数値以上にする。`5 3` は setup が hold より弱いので受け付けられる。"],
         proof=[("poc/xr/expTE-sh_pri.log", "tunnel mpls traffic-eng priority 5 3"), ("poc/xr/expTE-sh_pri.log", "% Setup priority (3) may not be higher than hold priority (5)")]),
    dict(id="prio_meaning", kind="te_prio", board="te", ex=["PRIO_OK_XR"],
         lead="PE1 の tunnel-te7 に `priority 5 3` を設定しました。PE1 で設定を確認しました。",
         ask="帯域が足りない場面での、このトンネルの押しのけについて、正しいものは次のうちどれですか。",
         ok="確立時は hold が 6 か 7 の予約を押しのけ、確立後は setup が 0〜2 の相手に押しのけられる。",
         bad=[("確立時は hold が 4〜7 の予約を押しのけ、確立後は setup が 0〜4 の相手に押しのけられる。", "setup と hold を入れ替えて読んでいる。確立時に使うのは 5、保持に使うのは 3。"),
              ("確立時は hold が 0〜4 の予約を押しのけ、確立後は setup が 4〜7 の相手に押しのけられる。", "数値の大小を逆に読んでいる。0 が最高で、数値が小さいほど強い。"),
              ("確立時は hold が 0〜2 の予約を押しのけ、確立後は setup が 6 か 7 の相手に押しのけられる。", "押しのけられるのは自分より弱い予約で、数値の大きい側。"),
              ("setup と hold の値が違うトンネルでは、確立時も確立後も押しのけは一切起こらない。", "setup は新しい予約を取るとき、hold は取った予約を守るときに使う。")],
         notes=["押しのけは、新しいトンネルの setup が既存のトンネルの hold より強い(数値が小さい)ときに起きる(RFC 3209)。",
                "setup 5 は hold 6・7 に勝ち、hold 3 は setup 0〜2 に負ける。"],
         proof=[("poc/xr/expTE-sh_pri.log", " priority 5 3")]),
    dict(id="prio_preempt", kind="te_prio", board="te", ex=["PRIO_TE3", "PRIO_TE1"],
         lead="PE1 に 95 Mbps・`priority 3 3` の tunnel-te3 を追加しました。既に通っていた tunnel-te1(10 Mbps)の優先度は 7/7 です。PE1 で te3、te1 の順に次の出力を得ました。",
         ask="tunnel-te1 が down になった理由として、最も適切なものは次のうちどれですか。",
         ok="te3 の setup 3 が te1 の hold 7 より強く、P2 で te1 の予約が押しのけられた。",
         bad=[("te1 の setup 7 が te3 の hold 3 より強く、P2 で te3 の予約が押しのけられた。", "数値が小さいほど強い。te3 は up で、押しのけられたのは te1。"),
              ("te3 の hold 3 が te1 の setup 7 より強く、PE1 が te1 を自分で止めた。", "押しのけを判定するのは新しいトンネルの setup と既存の hold。エラーは P2 から届いている。"),
              ("P2 のインターフェイスに障害が起き、その通知の PathErr で te1 が down になった。", "Suberror は flow preempted で、リンクの障害ではない。"),
              ("te1 の 10 Mbps が予約できる帯域を超え、P2 が admission で拒否した。", "エラーは Admin (2) の flow preempted で、admission (1) ではない。")],
         notes=["te3 は Priority 3 3 で up、te1 は Priority 7 7 で down。",
                "te1 には `PathErr(2,5) ... flow preempted ... at 10.0.24.4` が届いている(10.0.24.4 は P2)。"],
         proof=[("poc/xr/expTE-pr.log", "Bandwidth:    95000 kbps (CT0) Priority:  3  3"), ("poc/xr/expTE-pr.log", "Suberror: flow preempted (5)) at 10.0.24.4")]),
    dict(id="prio_unres", kind="te_prio", board="te", ex=["PRIO_UNRES"],
         lead="PE1 の tunnel-te1(10 Mbps・優先度 7/7)が PE1→P1 を通っています。P3 で PE1 の LSP を確認しました。",
         ask="このリンクを通そうとする 95 Mbps・`priority 3 3` の新しいトンネルについて、CSPF の見方として正しいものは次のうちどれですか。",
         ok="優先度 3 の未予約帯域は 100 Mbps で、このリンクは 95 Mbps を満たす。",
         bad=[("優先度 3 の未予約帯域は 90 Mbps で、このリンクは 95 Mbps を満たさない。", "[3] は 100000。10 Mbps の予約は hold 7 なので、[7] だけが減っている。"),
              ("優先度 7 の未予約帯域は 90 Mbps で、このリンクは 95 Mbps を満たさない。", "setup 3 のトンネルが見るのは [3] の欄で、[7] ではない。"),
              ("優先度 7 の未予約帯域は 100 Mbps で、このリンクは 95 Mbps を満たす。", "[7] は 90000。また、setup 3 のトンネルが見るのは [3] の欄。"),
              ("物理帯域は 1 Gbps で、未予約帯域に関わらず 95 Mbps を満たす。", "CSPF が比べるのは物理帯域ではなく、自分の setup の優先度の未予約帯域。")],
         notes=["未予約帯域は優先度 0〜7 の 8 段で広告される。hold 7 の 10 Mbps の予約は [7] だけを減らす。",
                "setup 3 のトンネルは [3] の 100000 kbits/sec と比べる。足りない分は、より弱い予約を押しのけて確保する。"],
         proof=[("poc/xr/expTE-t2.log", "[6]:   100000 kbits/sec, [7]:    90000 kbits/sec"), ("poc/xr/expTE-pr.log", "Bandwidth:    95000 kbps (CT0) Priority:  3  3")]),
    # ---------------- 3.2.c FRR のラベル ----------------
    dict(id="fs_p1p3", kind="frr_stack", board="te", ex=["FRR_LINK_DB", "FRR_LINK_P4"],
         lead="PE1 の tunnel-te1 は PE1→P1→P2→PE2 を通り、P1 がリンク保護の PLR です。予備のトンネル tt102 は P1→P3→P4→P2 を通り、tt102 に P3 が割り当てたラベルは 19、P4 が割り当てたラベルは 20 です。P1→P2 のリンクを切った状態で、P1 と P4 で次の出力を得ました(P1 の行の列は左から LSP、入ラベル、予備のトンネル:ラベル、状態です)。",
         ask="CE1 から CE2 へのパケットが P1 から P3 への線の上を運ばれるとき、付いている MPLS のラベルとして正しいものは次のうちどれですか。ラベルは外側(先頭)から順に、左から書いています。",
         ok=_st(19, 24000),
         bad=[(_st(19, 24004), "24004 は P1 自身の入ラベル。内側には P2 が受け取るラベル 24000 を積む。"),
              (_st(24000, 19), "外側と内側が逆。外側が予備のトンネルのラベル 19。"),
              (_st(19), "19 だけでは、P2 に届いたパケットがどの LSP のものか分からない。"),
              (_st(20, 24000), "20 は P4 が割り当てたラベルで、P3 から P4 の区間のもの。")],
         notes=["P1 の行の `tt102:24000` が、予備のトンネルへ入れるときの内側のラベル。",
                "外側は tt102 の P1→P3 の区間のラベル 19。traceroute の P3 のホップで `Labels 19/24000` を実測。"],
         proof=[("poc/xr/expTE-frr5.log", "3 10.0.35.5 [MPLS: Labels 19/24000 Exp 0]")]),
    dict(id="fs_p3p4", kind="frr_stack", board="te", ex=["FRR_LINK_DB", "FRR_LINK_P4"],
         lead="PE1 の tunnel-te1 は PE1→P1→P2→PE2 を通り、P1 がリンク保護の PLR です。予備のトンネル tt102 は P1→P3→P4→P2 を通り、tt102 に P3 が割り当てたラベルは 19、P4 が割り当てたラベルは 20 です。P1→P2 のリンクを切った状態で、P1 と P4 で次の出力を得ました(P1 の行の列は左から LSP、入ラベル、予備のトンネル:ラベル、状態です)。",
         ask="CE1 から CE2 へのパケットが P3 から P4 への線の上を運ばれるとき、付いている MPLS のラベルとして正しいものは次のうちどれですか。ラベルは外側(先頭)から順に、左から書いています。",
         ok=_st(20, 24000),
         bad=[(_st(19, 24000), "19 は P1 から P3 の区間のラベル。P3 は外側を P4 の割り当てた 20 に付け替える。"),
              (_st(20, 24004), "24004 は P1 の入ラベル。内側は P2 が受け取る 24000。"),
              (_st(24000, 20), "外側と内側が逆。外側が予備のトンネルのラベル 20。"),
              (_st(20), "内側の 24000 は P2 まで残る。")],
         notes=["P3 は外側の 19 を 20 に付け替え、内側の 24000 には触らない。",
                "traceroute の P4 のホップで `Labels 20/24000` を実測。"],
         proof=[("poc/xr/expTE-frr5.log", "4 10.0.56.6 [MPLS: Labels 20/24000 Exp 0]")]),
    dict(id="fs_p4p2", kind="frr_stack", board="te", ex=["FRR_LINK_DB", "FRR_LINK_P4"],
         lead="PE1 の tunnel-te1 は PE1→P1→P2→PE2 を通り、P1 がリンク保護の PLR です。予備のトンネル tt102 は P1→P3→P4→P2 を通り、tt102 に P3 が割り当てたラベルは 19、P4 が割り当てたラベルは 20 です。P1→P2 のリンクを切った状態で、P1 と P4 で次の出力を得ました(P1 の行の列は左から LSP、入ラベル、予備のトンネル:ラベル、状態です)。",
         ask="CE1 から CE2 へのパケットが P4 から P2 への線の上を運ばれるとき、付いている MPLS のラベルとして正しいものは次のうちどれですか。ラベルは外側(先頭)から順に、左から書いています。",
         ok=_st(24000),
         bad=[(_st(20, 24000), "P4 の表で 20 の行は Pop Label。P4 は予備のトンネルのラベルを外して P2 へ渡す(PHP)。"),
              (_st(24004), "24004 は P1 の入ラベルで、P2 が受け取るのは 24000。"),
              (_st(19, 24000), "19 は P1 から P3 の区間のラベル。"),
              (NOLABEL, "内側の 24000 は P2 まで残る。P2 がこのラベルで LSP を見分ける。")],
         notes=["P4 は tt102 の最後から 2 番目の機器で、外側の 20 を外す(PHP)。",
                "P2 には内側の 24000 だけが届き、通常時と同じラベルとして処理される。traceroute の P2 のホップで `Label 24000` を実測。"],
         proof=[("poc/xr/expTE-frr5.log", "5 10.0.46.4 [MPLS: Label 24000 Exp 0]"), ("poc/xr/expTE-frr5.log", "20         Pop Label  10.255.0.3 102 [3]")]),
    dict(id="fs_iol", kind="frr_stack", board="te", ex=["FRR_IOL_DB"],
         lead="PE1 の tunnel-te1 を明示の経路で PE1→P3→P4→PE2 に固定し、P3(IOS XE)がリンク保護の PLR です。予備のトンネル Tu103 は P3→P1→P2→P4 を通り、Tu103 に P1 と P2 が割り当てたラベルはどちらも 24001 です。P3→P4 のリンクを切った状態で、P3 で次の出力を得ました(列は左から LSP、入ラベル、通常の出口:ラベル、予備のトンネル:ラベル、状態です)。",
         ask="CE1 から CE2 へのパケットが P1 から P2 への線の上を運ばれるとき、付いている MPLS のラベルとして正しいものは次のうちどれですか。ラベルは外側(先頭)から順に、左から書いています。",
         ok=_st(24001, 19),
         bad=[(_st(24001, 16), "16 は P3 自身の入ラベル。内側には P4 が受け取るラベル 19 を積む。"),
              (_st(19, 24001), "外側と内側が逆。外側が予備のトンネルのラベル 24001。"),
              (_st(24001), "24001 だけでは、P4 に届いたパケットがどの LSP のものか分からない。"),
              (_st(19), "P1 から P2 の区間はまだ予備のトンネルの途中で、外側のラベルが付いている。")],
         notes=["P3 の行の `Tu103:19` が内側のラベルで、P4 がこの LSP に割り当てた 19。",
                "traceroute の P2 のホップで `Labels 24001/19` を実測。"],
         proof=[("poc/xr/expTE-verify.log", "4 10.0.34.4 [MPLS: Labels 24001/19 Exp 0]")]),
    dict(id="fs_node_in", kind="frr_stack", board="te", ex=["FRR_NNHOP"],
         lead="PE1 の tunnel-te1 は PE1→P1→P2→PE2 を通り、ノード保護を要求しています。予備のトンネル tunnel-te104 の宛先は P2(10.255.0.4)で、PE1→P3→P4→P2 を通ります。PE1 で次の出力を得ました。",
         ask="PE1 と P1 の間のリンクが切れたとき、PE1 が tunnel-te104 へ入れるパケットの内側(予備のトンネルのラベルのすぐ下)のラベルとして正しいものは次のうちどれですか。",
         ok="`24004`",
         bad=[("`24000`", "24000 は P1 が割り当てたラベル。P1 を飛ばすので、P2 が割り当てたラベルへ付け替える。"),
              ("`104`", "104 はトンネルの番号で、ラベルではない。"),
              (NOLABEL, "内側のラベルが無いと、P2 はどの LSP のパケットか分からない。")],
         notes=["`Original` の 24000 は通常時に P1 へ送るラベル、`With FRR` の 24004 は迂回の終点 P2 が受け取るラベル。",
                "ノード保護では P1 を飛ばすので、次の次の機器 P2 が割り当てたラベルを内側に積む。"],
         proof=[("poc/xr/expTE-frr4.log", "With FRR: out i/f: tunnel-te104, label:  24004")]),
    dict(id="fs_node_line", kind="frr_stack", board="te", ex=["FRR_NODE_DB"],
         lead="PE1 の tunnel-te30 は PE1→P1→P2→PE2 を通り、ノード保護を要求しています。予備のトンネル tt104 は PE1→P3→P4→P2 を通り、tt104 に P3 が割り当てたラベルは 23 です。PE1 と P1 の間のリンクを切った状態で、PE1 で次の出力を得ました。",
         ask="tunnel-te30 に載ったパケットが PE1 から P3 への線の上を運ばれるとき、付いている MPLS のラベルとして正しいものは次のうちどれですか。ラベルは外側(先頭)から順に、左から書いています。",
         ok=_st(23, 24006),
         bad=[(_st(24006, 23), "外側と内側が逆。外側が予備のトンネルのラベル 23。"),
              (_st(23), "23 だけでは、P2 に届いたパケットがどの LSP のものか分からない。"),
              (_st(24006), "24006 だけになるのは、予備のトンネルのラベルが外れた後の P4 から P2 の区間。")],
         notes=["`tt104:24006` の 24006 が内側のラベルで、迂回の終点 P2 が受け取るラベル。",
                "traceroute の P3 のホップで `Labels 23/24006` を実測。"],
         proof=[("poc/xr/expXRT18-solved.log", "2 10.0.15.5 [MPLS: Labels 23/24006 Exp 0]")]),
    # ---------------- 3.2.c FRR の読み ----------------
    dict(id="role_nhop", kind="frr_role", board="te", ex=["FRR_NHOP"],
         lead="PE1 の tunnel-te1 は PE1→P1→P2→PE2 を通り、FRR を要求しています。PE1 で次の出力を得ました。",
         ask="tunnel-te101 の役割について、正しいものは次のうちどれですか。",
         ok="PE1→P1 のリンクの障害に備え、次のホップ P1 まで迂回する予備である。",
         bad=[("P1 の障害に備え、P1 を飛ばして次の次のホップ P2 まで迂回する予備である。", "表示は `to LSP nhop` で、宛先は P1(Dest: 10.255.0.3)。"),
              ("PE1→P1 のリンクの障害に備え、終点の PE2 まで迂回する予備である。", "PE1_t101 の Dest は 10.255.0.3(P1)で、PE2 ではない。"),
              ("PE1→P1 のリンクが切れた今、通信が流れている最中の予備である。", "Outbound は FRR Ready で、障害はまだ起きていない。"),
              ("tunnel-te1 と同じ出口を通り、帯域を増やす目的で併用する予備である。", "予備の出口は Gi0/0/0/1 で、元の Gi0/0/0/0 とは別の道。")],
         notes=["`Backup tunnel-te101 to LSP nhop` は、次のホップまでの迂回= リンク保護。",
                "PE1_t101 の Dest は 10.255.0.3(P1)で、内側のラベルは元の 24000 のまま(P1 が受け取るラベル)。"],
         proof=[("poc/xr/expTE-frr1.log", "Backup tunnel-te101 to LSP nhop")]),
    dict(id="role_nnhop", kind="frr_role", board="te", ex=["FRR_NNHOP"],
         lead="PE1 の tunnel-te1 は PE1→P1→P2→PE2 を通り、ノード保護を要求しています。tunnel-te104 の宛先は P2(10.255.0.4)です。PE1 で次の出力を得ました。",
         ask="tunnel-te104 の役割について、正しいものは次のうちどれですか。",
         ok="P1 の障害にも備え、P1 を飛ばして P2 まで迂回する予備である。",
         bad=[("PE1→P1 のリンクの障害だけに備え、P1 まで迂回する予備である。", "表示は `to LSP nnhop` で、宛先は P2。"),
              ("P1 の障害に備え、P1 を飛ばして終点の PE2 まで迂回する予備である。", "tunnel-te104 の宛先は P2 で、PE2 ではない。"),
              ("P2 の障害に備え、P2 を飛ばして PE2 まで迂回する予備である。", "守る対象は次の機器 P1 とそこへのリンク。"),
              ("P1 の障害に備え、P1 を経由して P2 まで迂回する予備である。", "予備の出口は Gi0/0/0/1(P3 向き)で、P1 を通らない。")],
         notes=["`to LSP nnhop` は次の次のホップまでの迂回= ノード保護。リンクの障害にも効く。",
                "内側のラベルは P2 が受け取る 24004 に変わる(`With FRR` の行)。"],
         proof=[("poc/xr/expTE-frr4.log", "Backup tunnel-te104 to LSP nnhop")]),
    dict(id="role_ready", kind="frr_role", board="te", ex=["FRR_READY"],
         lead="P1 は PE1 の tunnel-te1 の途中の機器で、P1→P2 のリンクを守る予備のトンネル tt102 を持っています。P1 で次の出力を得ました。",
         ask="この時点の状態として、正しいものは次のうちどれですか。",
         ok="予備は準備済みで、通信は本来の出口 Gi0/0/0/1 を通っている。",
         bad=[("リンクの障害中で、通信は予備のトンネル tt102 を通っている。", "Status は Ready。障害中なら Active になる。"),
              ("予備のトンネルはまだ張られておらず、障害が起きてから張り始める。", "FRR Intf に tt102 があり、Status は Ready。予備は前もって張ってある。"),
              ("本来の出口と予備の両方へ、同じ通信を複製して送っている。", "FRR は複製しない。Ready の間、通信は本来の出口だけを通る。"),
              ("予備は準備済みで、通信は Gi0/0/0/1 と tt102 に分散している。", "Ready の予備には通信は流れない。")],
         notes=["Ready は、予備のトンネルが選ばれて転送の準備ができている状態。",
                "通信は `Out Intf` の Gi0/0/0/1 を通っている。"],
         proof=[("poc/xr/expTE-frr2.log", "10.255.0.1 1 [26]                24004    Gi0/0/0/1:24004    tt102:24004        Ready")]),
    dict(id="role_active", kind="frr_role", board="te", ex=["FRR_ACTIVE"],
         lead="P1 は PE1 の tunnel-te30 の途中の機器で、P1→P2 のリンクを守る予備のトンネル tt102 を持っています。P1→P2 のリンクを切った後、P1 で次の出力を得ました。",
         ask="この時点の状態として、正しいものは次のうちどれですか。",
         ok="リンクの障害中で、通信は予備のトンネル tt102 を通っている。",
         bad=[("予備は準備済みで、通信は本来の出口を通っている状態である。", "Status は Active で、Out Intf の欄が空になっている。"),
              ("通信は本来の出口と予備のトンネルに分散して流れている。", "本来の出口は切れている。通信は予備だけを通る。"),
              ("ヘッドエンドが新しい道へ張り直し、予備はもう使われていない。", "Status が Active の間は、この LSP の通信が予備を通っている。"),
              ("予備のトンネルがまだ張られておらず、通信は止まっている。", "FRR Intf に tt102 があり、Status は Active。")],
         notes=["Active は、PLR が障害を検知して LSP の通信を予備へ切り替えている状態。",
                "`Out Intf` の欄が消え、`tt102:<ラベル>` だけが残る。"],
         proof=[("poc/xr/expXRT18-solved.log", "10.255.0.1 30 [14]               24010    tt102:24010                           Active")]),
    dict(id="role_notify", kind="frr_role", board="te", ex=["FRR_NOTIFY"],
         lead="PE1 の tunnel-te1 は PE1→P1→P2→PE2 を通り、P1 が P1→P2 のリンクを守る PLR です。P1→P2 のリンクを切った後、ヘッドエンドの PE1 で次の出力を得ました。",
         ask="出力の PathErr について、正しいものは次のうちどれですか。",
         ok="P1(10.0.13.3)が局所修復をしたことを、上流の PE1 へ知らせている。",
         bad=[("P1(10.0.13.3)が局所修復に失敗し、LSP の切断を PE1 へ知らせている。", "Suberror は local repair で、トンネルは Oper up のまま。"),
              ("P2(10.0.34.4)が局所修復をしたことを、上流の PE1 へ知らせている。", "`at` の 10.0.13.3 は P1 のアドレス。"),
              ("PE1 が局所修復をしたことを、P1 を経由して下流へ知らせている。", "PE1 は受け取った側。PathErr は上流へ流れる。"),
              ("P1(10.0.13.3)が帯域の不足を検知し、予約の解放を PE1 へ求めている。", "Error は notify (25)、Suberror は local repair (3) で、admission ではない。")],
         notes=["`PathErr(25,3)` は notify / local repair で、`at` は修復した PLR の P1。",
                "PLR が迂回を始めたことをヘッドエンドへ知らせる通知で、トンネルは up のまま。"],
         proof=[("poc/xr/expTE-frr5.log", "PathErr(25,3)-(Error: notify (25), Suberror: local repair (3)) at 10.0.13.3")]),
]
SCEN_BY_ID = {s["id"]: s for s in SCEN}
LET = "ABCDEFG"
STATEMENT_KINDS = {"ldp_sync", "ldp_protect", "ldp_transport", "sr_prefer",
                   "rsvp_flow", "te_cspf", "te_steer", "te_prio", "frr_role"}  # 文章の肢= 正解だけ長くしない
LEAK_WORDS = ("故障", "正解", "kind=", "method=", "_works", "_correct", "_state", "_fix")  # gen_paper_mcq の leak_lint と同じ語
RECENT_DAYS = 14
_SESSION = set()


def kind_forms(kind):
    return set(FORMS[kind])


def worlds_for(kind):
    return list(KIND_WORLDS[kind])


def _ex_md(name):
    e = EX[name]
    return "```\n" + e["cmd"] + "\n" + "\n".join(e["lines"]) + "\n```"


def _key_of(d):
    return f"場面 `{d['scen']}`"


def _recent_use():
    """answers/ の直近 RECENT_DAYS 日に出した場面の印 → 最後に出した問題 ID(YYYYMMDD-NNN)。"""
    d0 = (datetime.date.today() - datetime.timedelta(days=RECENT_DAYS)).strftime("%Y%m%d")
    used = {}
    for path in glob.glob(os.path.join(REPO, "answers", "*.md")):
        base = os.path.basename(path)[:-3]
        if not base[:8].isdigit() or base[:8] < d0:
            continue
        try:
            txt = open(path, encoding="utf-8").read()
        except OSError:
            continue
        if "spcore/" not in txt:
            continue
        for m in re.finditer(r"^- 仕込み: (場面 `[A-Za-z0-9_]+`)", txt, re.M):
            used[m.group(1)] = max(used.get(m.group(1), ""), base)
    return used


def draw(rnd, kind, world=None, form=None):
    if kind not in KINDS:
        raise ValueError(f"unknown kind {kind}")
    if form is not None and form not in FORMS[kind]:
        raise ValueError(f"{kind} は form {form} を持たない")
    base = {"kind": kind, "world": "-", "form": form, "diff": DIFF[kind]}
    cands = [dict(base, scen=s["id"]) for s in SCEN if s["kind"] == kind and (form != "allthat" or s.get("trues"))]
    if not cands:
        raise ValueError(f"{kind}/{form}: 場面が無い")
    used = _recent_use()
    for k in _SESSION:
        used[k] = "99999999-999"
    score = {i: used.get(_key_of(c), "") for i, c in enumerate(cands)}
    best = min(score.values())
    pick = cands[rnd.choice([i for i, v in score.items() if v == best])]
    _SESSION.add(_key_of(pick))
    return pick


def _single(d, rnd):
    sc = SCEN_BY_ID[d["scen"]]
    if len(sc["bad"]) < 3:
        raise ValueError("誤りの肢が足りない")
    head, rest = sc["bad"][0], sc["bad"][1:]
    picks = [head] + rnd.sample(rest, 2)
    c = [(sc["ok"], True, "")] + [(t, False, w) for t, w in picks]
    rnd.shuffle(c)
    return c


def build_choices_read(d, rnd):
    if "read" not in FORMS[d["kind"]]:
        raise ValueError(f"{d['kind']} に read は無い")
    return _single(d, rnd)


def build_choices_select(d, rnd):
    if "select" not in FORMS[d["kind"]]:
        raise ValueError(f"{d['kind']} に select は無い")
    return _single(d, rnd)


def build_choices_allthat(d, rnd):
    sc = SCEN_BY_ID[d["scen"]]
    if "allthat" not in FORMS[d["kind"]] or not sc.get("trues"):
        raise ValueError(f"{d['scen']} に allthat は無い")
    n_true = rnd.randint(1, min(3, len(sc["trues"])))
    n_false = min(5 - n_true, len(sc["falses"]))
    c = [(t, True, "") for t in rnd.sample(sc["trues"], n_true)]
    c += [(t, False, w) for t, w in rnd.sample(sc["falses"], n_false)]
    rnd.shuffle(c)
    return c


def build_choices_select2(d, rnd):
    raise ValueError("spcore に select2 は無い")


def build_choices_fix(d, rnd):
    raise ValueError("spcore に fix は無い")


def build_choices_cause(d, rnd):
    raise ValueError("spcore に cause は無い")


def build_match(d, rnd):
    raise ValueError("spcore に match は無い")


def question_body(d, choices, form):
    sc = SCEN_BY_ID[d["scen"]]
    parts = [BOARDS[sc["board"]]]
    if sc.get("extra"):
        parts.append(sc["extra"])
    parts.append(sc["lead"] + "出力は一部を省略しています。")
    parts.append("\n\n".join(_ex_md(n) for n in sc["ex"]))
    before = "\n\n".join(parts)
    if form == "allthat":
        ask = "この出力から分かることとして、正しいものをすべて選んでください。"
    else:
        ask = sc["ask"] + "(1つを選択してください)"
    ch_md = "\n\n".join(f"{LET[i]}. {t}" for i, (t, _, _) in enumerate(choices))
    return before, ask, ch_md, ""


def answer_body(d, choices, form):
    sc = SCEN_BY_ID[d["scen"]]
    keys = [k for k, (t, ok, w) in zip(LET, choices) if ok]
    lines = ["## 正解", "", "**" + "、".join(keys) + "**", "", "## 各選択肢の判定", ""]
    for k, (t, ok, w) in zip(LET, choices):
        lines.append(f"- **{k}**: {'(正解)' if ok else w}")
    lines += ["", "## 解説", "", CORE[d["kind"]], ""]
    lines += [f"- {n}" for n in sc["notes"]]
    lines += ["", f"- 仕込み: {_key_of(d)}"]
    return "\n".join(lines)


def pick_count(form, choices):
    return -1 if form == "allthat" else 1


# ==========================================================================
# selftest
# ==========================================================================
def _check_ex_against_logs():
    bad, checked = [], 0
    for name, e in EX.items():
        path = os.path.join(REPO, e["src"])
        if not os.path.exists(path):
            continue
        src = [ln.rstrip() for ln in open(path, encoding="utf-8", errors="ignore").read().split("\n")]
        i = 0
        for ln in e["lines"]:
            while i < len(src) and src[i] != ln.rstrip():
                i += 1
            if i >= len(src):
                bad.append(f"{name}: 記録に無い行 {ln!r}")
                break
            i += 1
        checked += 1
    return checked, bad


def _check_proofs():
    bad, checked = [], 0
    for sc in SCEN:
        for rel, needle in sc["proof"]:
            path = os.path.join(REPO, rel)
            if not os.path.exists(path):
                continue
            checked += 1
            if needle not in open(path, encoding="utf-8", errors="ignore").read():
                bad.append(f"{sc['id']}: {rel} に {needle!r} が無い")
    return checked, bad


def _cspf(src, dst, bw=0, used=None, ban=(), te=None, metric="te", cap=100):
    """盤面 te の上の CSPF。戻り= (最小の重み, その重みの道の一覧)。道が無ければ (None, [])。"""
    used, te = used or {}, te or {}
    adj = {}
    for (a, b), m in _TE_LINKS.items():
        for u, v in ((a, b), (b, a)):
            if (u, v) in ban or cap - used.get((u, v), 0) < bw:
                continue
            adj.setdefault(u, []).append((v, te.get((u, v), m) if metric == "te" else m))
    found = []

    def walk(node, path, w):
        if node == dst:
            found.append((w, tuple(path)))
            return
        for nxt, m in adj.get(node, []):
            if nxt not in path:
                walk(nxt, path + [nxt], w + m)
    walk(src, [src], 0)
    if not found:
        return None, []
    best = min(w for w, _ in found)
    return best, [p for w, p in found if w == best]


def _check_cspf():
    """te_cspf の正解を計算し直す。path= 最短が 1 本に決まること、avoid= 同点のどの道もそのリンクを通らないこと。"""
    bad, checked = [], 0
    for sc in SCEN:
        if sc["kind"] != "te_cspf":
            continue
        c = sc.get("cspf")
        if not c:
            bad.append(f"{sc['id']}: cspf の指定が無い")
            continue
        checked += 1
        w, paths = _cspf(**{k: v for k, v in c.items() if k not in ("weight", "path", "avoid")})
        if w != c["weight"]:
            bad.append(f"{sc['id']}: 重み {w} != {c['weight']}")
        if c.get("path") and paths != [c["path"]]:
            bad.append(f"{sc['id']}: 道が 1 本に決まらない {paths}")
        if not c.get("path") and w is not None and not c.get("avoid"):
            bad.append(f"{sc['id']}: path も avoid も無い")
        if c.get("avoid") and any(c["avoid"] == pair for p in paths for pair in zip(p, p[1:])):
            bad.append(f"{sc['id']}: 同点の道が {c['avoid']} を通る")
        if w is not None and str(w) not in sc["ok"]:
            bad.append(f"{sc['id']}: 正解の肢に重み {w} が無い")
    return checked, bad


def _check_leak_words():
    """問題側の文に gen_paper_mcq の漏えい検査の語が無いこと(あると生成が止まる)。"""
    bad = []
    for sc in SCEN:
        texts = [sc["lead"], sc["ask"], sc["ok"], sc.get("extra", ""), BOARDS[sc["board"]]]
        texts += [t for t, _ in sc["bad"]] + list(sc.get("trues", [])) + [t for t, _ in sc.get("falses", [])]
        for name in sc["ex"]:
            texts += [EX[name]["cmd"]] + EX[name]["lines"] if name in EX else []
        for w in LEAK_WORDS:
            if any(w in t for t in texts):
                bad.append(f"{sc['id']}: 問題側に {w!r}")
    return bad


def selftest(seeds=40):
    ng = n = 0
    checked, exbad = _check_ex_against_logs()
    pchecked, pbad = _check_proofs()
    cchecked, cbad = _check_cspf()
    for msg in exbad + pbad + cbad + _check_leak_words():
        print("  NG", msg)
        ng += 1
    for sc in SCEN:
        for name in sc["ex"]:
            if name not in EX:
                print("  NG", sc["id"], "図が無い", name)
                ng += 1
        texts = [sc["ok"]] + [t for t, _ in sc["bad"]]
        if len(set(texts)) != len(texts):
            print("  NG", sc["id"], "肢の重複")
            ng += 1
        if len(sc["bad"]) < 3:
            print("  NG", sc["id"], "誤りの肢が足りない")
            ng += 1
        if sc["kind"] in STATEMENT_KINDS and len(sc["ok"]) > 1.25 * min(len(t) for t, _ in sc["bad"]):
            print("  NG", sc["id"], "正解の肢だけが長い")
            ng += 1
        if sc.get("trues"):
            lens = [len(t) for t in sc["trues"]] + [len(t) for t, _ in sc["falses"]]
            if max(lens) > 1.6 * min(lens):
                print("  NG", sc["id"], "すべて選べの肢の長さがそろっていない")
                ng += 1
        if sc.get("trues") and set(sc["trues"]) & {t for t, _ in sc["falses"]}:
            print("  NG", sc["id"], "正誤の肢が重なる")
            ng += 1
    for kind in KINDS:
        if not any(s["kind"] == kind for s in SCEN):
            print("  NG", kind, "場面が無い")
            ng += 1
    builders = {"select": build_choices_select, "allthat": build_choices_allthat, "read": build_choices_read}
    bad = {}
    for kind in KINDS:
        for form in sorted(FORMS[kind]):
            for s in range(seeds):
                n += 1
                rnd = random.Random(f"{kind}/{form}/{s}")
                try:
                    _SESSION.clear()
                    d = draw(random.Random(f"d/{kind}/{form}/{s}"), kind, None, form)
                    choices = builders[form](d, rnd)
                    n_true = sum(1 for x in choices if x[1])
                    if form == "allthat":
                        assert 1 <= n_true <= 3, f"allthat 正解数 {n_true}"
                        assert len(choices) >= 4, "allthat の肢が少ない"
                    else:
                        assert n_true == 1 and len(choices) == 4, f"{form} 正解数 {n_true}・肢 {len(choices)}"
                    texts = [x[0] for x in choices]
                    assert len(set(texts)) == len(texts), "選択肢の重複"
                    assert not any(re.search(r"(ため|ので)[、。]", t) for t in texts), "肢に因果"
                    question_body(d, choices, form)
                    assert "## 正解" in answer_body(d, choices, form)
                except (AssertionError, ValueError, KeyError) as exc:
                    ng += 1
                    bad.setdefault((kind, form), [0, repr(exc)])[0] += 1
    _SESSION.clear()
    for (k, f), (cnt, ex) in sorted(bad.items()):
        print(f"  NG {k}/{f}: {cnt} 件 (例: {ex})")
    print(f"spcore selftest: {n} 件中 NG {ng}(図の照合 {checked}/{len(EX)} 件・根拠の照合 {pchecked} 件・CSPF の照合 {cchecked} 件・場面 {len(SCEN)})")
    return ng == 0


if __name__ == "__main__":
    import sys
    sys.exit(0 if selftest() else 1)
