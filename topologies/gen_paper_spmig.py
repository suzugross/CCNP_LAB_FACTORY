#!/usr/bin/env python3
"""IPv6 への移行と BGP のオリジン検証(BL-296・単元 U-M16 と U-M17 の紙面。2026-12-06 BL-301 で ROV の kind は U-M17 へ)— gen_paper_mcq.py の shape=spmig 素材。

SPCOR 2.7(IPv6 への移行)と 1.5.e(BGPsec・土台の RPKI と ROV)の論点を、計算・実機出力の読解・方式の選択で問う。
CML には触れない(KB ファミリ)。設計= problems/_drafts/SP-PAPER.design.md §5。単元の裏どり= XR-TRACK.design.md §34。

kinds(計算= 値を seed で組む。selftest が実機の記録と突き合わせる):
  map_dest(思考・select)   : MAP-T の BR が IPv4 の宛先アドレスとポートから作る IPv6 の宛先
  map_ports(瞬発・select)  : PSID から使えるポート・ポートの数・一番小さい範囲
  map_len(瞬発・select)    : ルールの長さ・EA ビット・共有比・エンド ユーザ プレフィックスの長さ
  nat64_embed(瞬発・select): RFC 6052 の埋め込み(/32〜/96・ビット 64〜71 を飛ばす)
  nat64_pref(瞬発・select) : 変換用プレフィックスの制約(既知のプレフィックス・長さ・ビット 64〜71)
  rov_state(思考・select/allthat): RFC 6811 の 3 状態
  xlat_pick(瞬発・select)  : 要件から移行の方式を選ぶ(NAT444・NAT64+DNS64・464XLAT・DS-Lite・MAP-T・MAP-E)
kinds(場面= 実機の記録の読解と RFC の知識):
  rov_best(思考・read/allthat): IOS XR で検証の結果が最良経路へどう効くか
  rov_ops(瞬発・select)    : iBGP への伝達・キャッシュの喪失・受信のポリシー
  rpki_chain(瞬発・select) : ROA・キャッシュ・ルータの分担、ROV で防げないもの、BGPsec
  nat444(瞬発・select/allthat): CGN の変換テーブルの読み・共有アドレス空間・記録
  nat64_flow(思考・read/allthat): DNS64 と NAT64 の流れ

図の出力(EX)は記録(poc/xr/*.log)の行を機械で写したもの(selftest が照合)。値を seed で組む問いの図は表で書き、show 出力の形にしない。
正誤に使わない論点(XR-TRACK §34.1・§34.4・§34.9): IOS XE の ROV の既定・XR の ROV の既定の有効/無効・NAT44 と NAT64 を同じ IF に置くこと・
NAT64 の変換の対象(ICMP)・Fragment Header・MAP-T の CE(IOL)・BPA の割り当ての細部・キャッシュを失ってからの正確な秒数。

公開 API は gen_paper_spcore.py と同じ(KINDS/kind_forms/draw/build_choices_*/build_match/question_body/
answer_body/pick_count/CORE/TITLES/selftest)。
"""
import datetime
import glob
import ipaddress
import os
import random
import re

CALC_KINDS = ["map_dest", "map_ports", "map_len", "nat64_embed", "nat64_pref", "rov_state", "xlat_pick"]
SCENE_KINDS = ["rov_best", "rov_ops", "rpki_chain", "nat444", "nat64_flow"]
KINDS = CALC_KINDS + SCENE_KINDS
THINK_KINDS = ["map_dest", "rov_state", "rov_best", "nat64_flow"]
SPEED_KINDS = [k for k in KINDS if k not in THINK_KINDS]
WORLDS = ["-"]
KIND_WORLDS = {k: ["-"] for k in KINDS}
FORMS = {"map_dest": {"select"}, "map_ports": {"select"}, "map_len": {"select"}, "nat64_embed": {"select"},
         "nat64_pref": {"select"}, "rov_state": {"select", "allthat"}, "xlat_pick": {"select"},
         "rov_best": {"read", "allthat"}, "rov_ops": {"select"}, "rpki_chain": {"select"},
         "nat444": {"select", "allthat"}, "nat64_flow": {"read", "allthat"}}
SPEED_FORMS = {k: ["select"] for k in SPEED_KINDS}
DIFF = {"map_dest": 4, "map_ports": 3, "map_len": 3, "nat64_embed": 3, "nat64_pref": 3, "rov_state": 4, "xlat_pick": 3,
        "rov_best": 4, "rov_ops": 3, "rpki_chain": 3, "nat444": 3, "nat64_flow": 4}
TITLES = {"map_dest": "MAP-T の宛先の計算", "map_ports": "MAP のポートの範囲", "map_len": "MAP のルールの長さ",
          "nat64_embed": "IPv4 アドレスの埋め込み", "nat64_pref": "変換用プレフィックスの制約", "rov_state": "オリジン検証の状態",
          "xlat_pick": "IPv6 への移行の方式", "rov_best": "オリジン検証と最良経路", "rov_ops": "オリジン検証の運用",
          "rpki_chain": "RPKI と BGPsec", "nat444": "CGN の変換", "nat64_flow": "NAT64 と DNS64 の流れ"}
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LET = "ABCDEFG"

CORE = {
    "map_dest": ("MAP の CE のアドレスは、IPv4 のアドレスとポートから式で決まる(RFC 7597)。ポートの 16 ビットを、上からオフセット a ビット・"
                 "PSID k ビット・残り m ビットに分け、PSID を取り出す。EA ビットは「IPv4 アドレスのルールより後ろの p ビット」+「PSID の k ビット」の順で、"
                 "ルールの IPv6 プレフィックスの後ろに続ける。インターフェイス ID は、16 ビットの 0・IPv4 アドレス 32 ビット・PSID 16 ビット。"
                 "BR はフローごとのテーブルを持たず、ドメインの規則とこの式で宛先を決める。"),
    "map_ports": ("ポート番号は、上からオフセット a ビット・PSID k ビット・残り m ビット。a が 1 以上なら、オフセットが 0 の範囲(a=6 なら 0〜1023)は割り当てない。"
                  "同じ PSID のポートは、オフセットの値ごとに 2^m 個の連続したブロックで現れ、ブロックは 2^a−1 個ある(a が 1 以上のとき)。1 つの CE が使えるポートは (2^a−1)×2^m 個。"),
    "map_len": ("EA ビットの長さは、IPv4 のルールより後ろの p ビット(32−ルールの長さ)と PSID の k ビット(共有比 2^k)の和。"
                "エンド ユーザ プレフィックスの長さ=ルールの IPv6 プレフィックスの長さ+p+k。1 つのルールで収容できる CE は 2^(p+k) 台。"),
    "nat64_embed": ("IPv4 アドレスの埋め込みは RFC 6052 の形に決まっている。プレフィックスの長さは 32・40・48・56・64・96 のどれかで、"
                    "プレフィックスの直後に IPv4 の 32 ビットを置く。ただしビット 64〜71 は 0 にするので、その位置をまたぐときは 8 ビット飛ばす。"
                    "/96 のときは末尾の 32 ビットがそのまま IPv4 アドレスになる。"),
    "nat64_pref": ("変換用のプレフィックスの長さは 32・40・48・56・64・96 に限られ、ビット 64〜71 は 0 でなければならない(RFC 6052)。"
                   "既知のプレフィックス 64:ff9b::/96 は、プライベート アドレスのようなグローバルでない IPv4 アドレスを表すのに使えない。"
                   "プライベート アドレスを変換するなら、自分の組織のプレフィックス(ネットワーク固有のプレフィックス)を使う。"),
    "rov_state": ("状態は VRP(プレフィックス・最大長・オリジン AS)との照合だけで決まる(RFC 6811)。経路のプレフィックスを覆う VRP が 1 つも無ければ"
                  " NotFound。覆う VRP のうち、長さが最大長以下でオリジン AS も一致するものが 1 つでもあれば Valid。覆うものはあるが一致が無ければ Invalid。"
                  "オリジン AS は AS_PATH の一番右の AS。最後が AS_SET なら「なし」とみなし、どの VRP とも一致しない。"),
    "xlat_pick": ("方式は、加入者の回線(IPv4 か IPv6 だけか)・フローごとの状態を事業者の網の装置が持つか・IPv4 をカプセル化するのか変換するのか・"
                  "加入者側の装置の役割で見分ける。NAT444= IPv4 の回線で NAT を 2 段。NAT64+DNS64= IPv6 だけの端末と名前。464XLAT= 加入者側で"
                  "状態なし・事業者側で状態ありの変換。DS-Lite= IPv6 でカプセル化して AFTR が NAT。MAP-T/MAP-E= CE がポートの範囲で NAT し、BR は状態なし"
                  "(T= 変換、E= カプセル化)。"),
    "rov_best": ("IOS XR では、検証を有効にすると状態が経路に付くが、`bgp bestpath origin-as use validity` を入れるまで最良経路の選択には使われない。"
                 "入れると、Invalid の経路は最良経路の候補から外れ(BGP テーブルには残る)、有効性が AS_PATH の長さより先に比べられる。"
                 "`bgp bestpath origin-as allow invalid` を足すと Invalid も候補に戻るが、同じプレフィックスの Valid の経路と比べれば Valid が選ばれる(weight と local preference が同じとき)。"
                 "NotFound の経路は外れない。"),
    "rov_ops": ("オリジン検証の状態は、eBGP で受けたルータが決め、iBGP へは拡張コミュニティ(0x43・値 0= Valid、1= NotFound、2= Invalid・RFC 8097)で"
                "伝えられる。受け手はキャッシュを持たなくてよい。キャッシュを失ったルータの VRP は、しばらく残った後に捨てられ、経路は NotFound になる。"
                "NotFound の経路は使われるので、検証の保護は外れるが、経路が消えるわけではない。"),
    "rpki_chain": ("ROA は、アドレスの保有者が「このプレフィックスを、この AS がオリジンとして広告してよい」と署名したもの。署名を確かめるのは"
                   "リライング パーティ(キャッシュ)で、ルータは RTR で検証済みの VRP だけを受け取る。ROV が見るのはオリジン AS だけで、AS_PATH の途中は見ない。"
                   "BGPsec は各 AS が次の AS を含めて署名し、AS パスを守る(RFC 8205)。"),
    "nat444": ("NAT444 は、家庭の NAT と事業者の CGN で送信元を 2 回変換する。宛先のサーバから見えるのは CGN のパブリック アドレスで、同じアドレスを"
               "複数の加入者が使う。CGN モードの変換テーブルは宛先を持たない(`---`)。CPE と CGN の間には共有アドレス空間 100.64.0.0/10(RFC 6598)を使い、"
               "事業者の外へは広告しない。加入者を後から特定するには、送信元ポートと時刻の記録が要る。"),
    "nat64_flow": ("DNS64 は、AAAA が無い名前に対して、A から IPv6 アドレスを合成して返す。端末はその宛先へ IPv6 で送り、NAT64 が IPv4 へ変換する。"
                   "本物の AAAA がある名前は合成せず、その通信は NAT64 を通らない。IPv4 のアドレスを直接指定する通信は DNS を通らないので合成が働かない。"
                   "IPv4 の側から始める通信は、対応するバインディングが無ければ届かない。"),
}

# ==========================================================================
# 図の出力(実機の記録からの写し・行は記録のまま。selftest が照合する)
# ==========================================================================
EX = {'CPE1_NAT': {'src': 'poc/xr/expMIG-n1t.log',
              'cmd': 'CPE1#show ip nat translations',
              'lines': ['Pro Inside global         Inside local          Outside local         Outside global',
                        'tcp 100.64.0.11:4096      192.168.1.10:24578    203.0.113.1:23        203.0.113.1:23']},
 'CGN1_DEF': {'src': 'poc/xr/expMIG-n1t.log',
              'cmd': 'CGN1#show ip nat translations',
              'lines': ['Pro  Inside global         Inside local          Outside local         Outside global',
                        'tcp  198.51.100.1:4096     100.64.0.11:4096      203.0.113.1:23        203.0.113.1:23',
                        'tcp  198.51.100.1:38402    100.64.0.12:38402     203.0.113.1:23        203.0.113.1:23']},
 'CGN1_MODE': {'src': 'poc/xr/expXRT19-solved.log',
               'cmd': 'CGN1#show ip nat translations',
               'lines': ['Pro  Inside global         Inside local          Outside local         Outside global',
                         'tcp  198.51.100.1:11779    100.64.0.12:11779     ---                   ---',
                         'icmp 198.51.100.1:76       100.64.0.12:76        ---                   ---',
                         'icmp 198.51.100.1:1024     100.64.0.11:1024      ---                   ---']},
 'N64_TR': {'src': 'poc/xr/expXRT19-solved.log',
            'cmd': 'XLAT1#show nat64 translations',
            'lines': ['Proto  Original IPv4         Translated IPv4',
                      '       Translated IPv6       Original IPv6',
                      '----------------------------------------------------------------------------',
                      'tcp    203.0.113.1:23        [2001:db8:64::cb00:7101]:23',
                      '       198.51.100.17:25603   [2001:db8:b::20]:25603']},
 'N64_HOSTS': {'src': 'poc/xr/expMIG-n3b.log',
               'cmd': 'V6H#show hosts',
               'lines': ['NAME  TTL  CLASS   TYPE      DATA/ADDRESS',
                         ' dual.lab.example\t59\tIN\tAAAA\t2001:DB8:101::2',
                         ' v4only.lab.example\t59\tIN\tAAAA\t2001:DB8:64::C000:201',
                         ' www.lab.example\t30\tIN\tAAAA\t2001:DB8:64::CB00:7101']},
 'MAP_DOM': {'src': 'poc/xr/expMIG-n7e.log',
             'cmd': 'CGN1#show nat64 map-t domain 1',
             'lines': ['MAP-T Domain 1',
                       '   Mode MAP',
                       '   Default-mapping-rule',
                       '      Ip-v6-prefix 2001:DB8:46::/64',
                       '   Basic-mapping-rule',
                       '      Ip-v6-prefix 2001:DB8:100::/56',
                       '      Ip-v4-prefix 198.51.100.32/28',
                       '      Port-parameters',
                       '         Share-ratio 16   Contiguous-ports 64   Start-port 1024',
                       '         Share-ratio-bits 4   Contiguous-ports-bits 6   Port-offset-bits 6']},
 'RPKI_TAB': {'src': 'poc/xr/expXRT19-solved.log',
              'cmd': 'RP/0/RP0/CPU0:PE1#show bgp rpki table ipv4',
              'lines': ['  Network                             Maxlen\t\tOrigin-AS\t  Server',
                        '  192.0.2.0/24                         25\t\t65020\t\t  10.0.50.10',
                        '  198.51.100.0/24                      24\t\t65000\t\t  10.0.50.10',
                        '  203.0.113.0/24                       24\t\t65010\t\t  10.0.50.10']},
 'ROV_DEF': {'src': 'poc/xr/expMIG-r3.log',
             'cmd': 'RP/0/RP0/CPU0:PE1#show bgp origin-as validity',
             'lines': ['Origin-AS validation codes: V valid, I invalid, N not-found, D disabled',
                       '    Network            Next Hop            Metric LocPrf Weight Path',
                       'N*  10.99.0.0/16       10.0.101.2                             0 65010 65020 i',
                       'N*>                    10.0.102.2               0             0 65020 i',
                       'V*  192.0.2.0/24       10.0.101.2                             0 65010 65020 i',
                       'V*>                    10.0.102.2               0             0 65020 i',
                       'V*  192.0.2.128/25     10.0.101.2                             0 65010 65020 i',
                       'V*>                    10.0.102.2               0             0 65020 i',
                       'I*  192.0.2.192/26     10.0.101.2                             0 65010 65020 i',
                       'I*>                    10.0.102.2               0             0 65020 i',
                       'V*> 203.0.113.0/24     10.0.101.2               0             0 65010 i',
                       'I*                     10.0.102.2               0             0 65020 i',
                       'I*  203.0.113.128/25   10.0.101.2                             0 65010 65020 i',
                       'I*>                    10.0.102.2               0             0 65020 i']},
 'R4B_DEF': {'src': 'poc/xr/expMIG-r4b.log',
             'cmd': 'RP/0/RP0/CPU0:PE1#show bgp ipv4 unicast 203.0.113.0/24',
             'lines': ['Paths: (2 available, best #2)',
                       '  65010 65010 65010 65010',
                       '      Origin IGP, metric 0, localpref 100, valid, external, group-best',
                       '      Origin-AS validity: valid',
                       '  65020',
                       '      Origin IGP, metric 0, localpref 100, valid, external, best, group-best',
                       '      Origin-AS validity: invalid']},
 'R4B_UV': {'src': 'poc/xr/expMIG-r4b.log',
            'cmd': 'RP/0/RP0/CPU0:PE1#show bgp ipv4 unicast 203.0.113.0/24',
            'lines': ['Paths: (2 available, best #1)',
                      '  65010 65010 65010 65010',
                      '      Origin IGP, metric 0, localpref 100, valid, external, best, group-best',
                      '      Origin-AS validity: valid',
                      '  65020',
                      '      Origin-AS validity: invalid']},
 'UV_129': {'src': 'poc/xr/expMIG-r4.log',
            'cmd': 'RP/0/RP0/CPU0:PE1#show bgp ipv4 unicast 203.0.113.128/25',
            'lines': ['BGP routing table entry for 203.0.113.128/25',
                      'Paths: (2 available, no best path)',
                      '  Not advertised to any peer',
                      '  Not advertised to any peer',
                      '  65010 65020',
                      '    10.0.101.2 from 10.0.101.2 (10.255.1.1)',
                      '      Origin IGP, localpref 100, valid, external',
                      '      Origin-AS validity: invalid',
                      '  Not advertised to any peer',
                      '  65020',
                      '    10.0.102.2 from 10.0.102.2 (10.255.2.2)',
                      '      Origin IGP, metric 0, localpref 100, valid, external',
                      '      Origin-AS validity: invalid']},
 'AI_129': {'src': 'poc/xr/expMIG-r4.log',
            'cmd': 'RP/0/RP0/CPU0:PE1#show bgp ipv4 unicast 203.0.113.128/25',
            'lines': ['BGP routing table entry for 203.0.113.128/25',
                      'Paths: (2 available, best #2)',
                      '  65010 65020',
                      '    10.0.101.2 from 10.0.101.2 (10.255.1.1)',
                      '      Origin IGP, localpref 100, valid, external, group-best',
                      '      Origin-AS validity: invalid',
                      '  65020',
                      '    10.0.102.2 from 10.0.102.2 (10.255.2.2)',
                      '      Origin IGP, metric 0, localpref 100, valid, external, best, group-best',
                      '      Origin-AS validity: invalid']},
 'RPL_NBR': {'src': 'poc/xr/expMIG-r5.log',
             'cmd': 'RP/0/RP0/CPU0:PE1#show bgp ipv4 unicast neighbors 10.0.102.2 routes',
             'lines': ['   Network            Next Hop            Metric LocPrf Weight Path',
                       '*> 10.99.0.0/16       10.0.102.2               0             0 65020 i',
                       '*> 192.0.2.0/24       10.0.102.2               0             0 65020 i',
                       '*> 192.0.2.128/25     10.0.102.2               0             0 65020 i']},
 'RPL_129': {'src': 'poc/xr/expMIG-r5.log',
             'cmd': 'RP/0/RP0/CPU0:PE1#show bgp ipv4 unicast 203.0.113.128/25',
             'lines': ['BGP routing table entry for 203.0.113.128/25',
                       'Paths: (1 available, no best path)',
                       '  65010 65020',
                       '    10.0.101.2 from 10.0.101.2 (10.255.1.1)',
                       '      Origin IGP, localpref 100, valid, external',
                       '      Origin-AS validity: invalid']},
 'CGN_NOSIG': {'src': 'poc/xr/expMIG-r6.log',
               'cmd': 'CGN1#show ip bgp',
               'lines': ['RPKI validation codes: V valid, I invalid, N Not found',
                         '     Network          Next Hop            Metric LocPrf Weight Path',
                         'N*>i  10.99.0.0/16     10.255.0.1               0    100      0 65020 i',
                         'N*>i  192.0.2.0        10.255.0.1               0    100      0 65020 i',
                         'N*>i  192.0.2.128/25   10.255.0.1               0    100      0 65020 i',
                         'N*>i  203.0.113.0      10.255.0.1               0    100      0 65010 i']},
 'CGN_SIG': {'src': 'poc/xr/expMIG-r6b.log',
             'cmd': 'CGN1#show ip bgp',
             'lines': ['RPKI validation codes: V valid, I invalid, N Not found',
                       '     Network          Next Hop            Metric LocPrf Weight Path',
                       'N*>i  10.99.0.0/16     10.255.0.1               0    100      0 65020 i',
                       'V*>i  192.0.2.0        10.255.0.1               0    100      0 65020 i',
                       'V*>i  192.0.2.128/25   10.255.0.1               0    100      0 65020 i',
                       'V*>i  203.0.113.0      10.255.0.1               0    100      0 65010 i']},
 'CGN_SIG1': {'src': 'poc/xr/expMIG-r6b.log',
              'cmd': 'CGN1#show ip bgp 10.99.0.0/16',
              'lines': ['BGP routing table entry for 10.99.0.0/16, version 42',
                        '  65020',
                        '    10.255.0.1 (metric 10) from 10.255.0.1 (10.255.0.1)',
                        '      Origin IGP, metric 0, localpref 100, valid, internal, best',
                        '      Extended Community: 0x4300:0:1',
                        '      path 7FE1156375D0 RPKI State not found']},
 'CGN_SIG0': {'src': 'poc/xr/expMIG-r6b.log',
              'cmd': 'CGN1#show ip bgp 192.0.2.0/24',
              'lines': ['BGP routing table entry for 192.0.2.0/24, version 40',
                        '  65020',
                        '    10.255.0.1 (metric 10) from 10.255.0.1 (10.255.0.1)',
                        '      Origin IGP, metric 0, localpref 100, valid, internal, best',
                        '      Extended Community: 0x4300:0:0',
                        '      path 7FE115637A50 RPKI State valid']}}

# ==========================================================================
# 盤面
# ==========================================================================
BOARDS = {
    "": "",
    "nat": "\n".join([
        "```mermaid", "graph LR",
        '  H1["H1<br/>192.168.1.10"] --- CPE1["CPE1(NAT)<br/>外側 100.64.0.11"]',
        '  CPE1 --- CGN1["CGN1(NAT)<br/>内側 100.64.0.1"]',
        '  CPE2["CPE2(NAT なし)<br/>100.64.0.12"] --- CGN1',
        '  CGN1 --- PE1["PE1(AS 65000)"]',
        '  PE1 --- X1["X1(AS 65010)<br/>203.0.113.1"]',
        "```"]) + "\n\nCGN1 は加入者のアドレス 100.64.0.0/24 を、プール 198.51.100.1〜198.51.100.14 のアドレスへ変換します。",
    "n64": "\n".join([
        "```mermaid", "graph LR",
        '  V6H["V6H(IPv6 だけ)<br/>2001:db8:b::20"] --- XLAT1["XLAT1(NAT64)<br/>プール 198.51.100.17〜.30"]',
        '  XLAT1 --- PE1["PE1(AS 65000)"]',
        '  PE1 --- X1["X1(AS 65010)<br/>203.0.113.1"]',
        '  PE1 --- SRV["SRV(DNS64)<br/>合成用 2001:db8:64::/96"]',
        "```"]) + "\n\nXLAT1 のステートフル NAT64 のプレフィックスは 2001:db8:64::/96 で、V6H の DNS サーバは SRV です。X1 の Web サーバは IPv4 だけで動いています。",
    "rov": "\n".join([
        "```mermaid", "graph LR",
        '  CGN1["CGN1(IOS XE)<br/>AS 65000・10.255.0.2"] ---|"iBGP"| PE1["PE1(IOS XR)<br/>AS 65000・10.255.0.1"]',
        '  PE1 ---|"eBGP・10.0.101.2"| X1["X1<br/>AS 65010"]',
        '  PE1 ---|"eBGP・10.0.102.2"| X2["X2<br/>AS 65020"]',
        '  X1 ---|"eBGP"| X2',
        '  SRV["RPKI キャッシュ<br/>10.0.50.10"] ---|"RTR"| PE1',
        "```"]) + ("\n\nPE1 では、IPv4 のアドレス ファミリでオリジン検証を有効にしています(`bgp origin-as validation enable`)。"
                   "203.0.113.0/24 の正しいオリジンは AS 65010 で、サーバ 203.0.113.129 は X1 の先にあります。"),
}

# ==========================================================================
# 計算(値を seed で組む)
# ==========================================================================


def map_split(port, a, k):
    """ポートの 16 ビット → (オフセットの値, PSID, 残り)。"""
    m = 16 - a - k
    return port >> (16 - a), (port >> m) & ((1 << k) - 1), port & ((1 << m) - 1)


def map_addr(rule6, rule4, k, v4, psid, *, swap=False, iid_psid=None):
    """ルールの IPv6/IPv4 プレフィックス・PSID の長さ k → CE の IPv6 アドレス(RFC 7597 §5.2・§6)。"""
    r6, r4 = ipaddress.IPv6Network(rule6), ipaddress.IPv4Network(rule4)
    p = 32 - r4.prefixlen
    suffix = int(ipaddress.IPv4Address(v4)) & ((1 << p) - 1)
    ea = (psid << p | suffix) if swap else (suffix << k | psid)
    n = int(r6.network_address) | ea << (128 - r6.prefixlen - p - k)
    iid = int(ipaddress.IPv4Address(v4)) << 16 | (psid if iid_psid is None else iid_psid)
    return str(ipaddress.IPv6Address(n | iid))


def embed(pfx, v4):
    """RFC 6052 §2.2。"""
    net = ipaddress.IPv6Network(pfx)
    b = net.network_address.packed[:net.prefixlen // 8]
    for octet in ipaddress.IPv4Address(v4).packed:
        if len(b) == 8:
            b += b"\0"
        b += bytes([octet])
    if len(b) == 8:
        b += b"\0"
    return str(ipaddress.IPv6Address(b.ljust(16, b"\0")))


def extract(addr, plen):
    b = ipaddress.IPv6Address(addr).packed
    out, i = [], plen // 8
    while len(out) < 4:
        if i == 8:
            i += 1
        out.append(b[i])
        i += 1
    return ".".join(str(x) for x in out)


def rov(vrps, prefix, path):
    """RFC 6811。vrps= [(prefix, maxlen, asn)]、path= 左から右の AS の列(AS_SET は frozenset)。"""
    net = ipaddress.ip_network(prefix)
    origin = path[-1] if path and not isinstance(path[-1], frozenset) else None
    covered = False
    for vp, ml, asn in vrps:
        v = ipaddress.ip_network(vp)
        if v.version != net.version or not net.subnet_of(v):
            continue
        covered = True
        if net.prefixlen <= ml and origin is not None and asn != 0 and asn == origin:
            return "Valid"
    return "Invalid" if covered else "NotFound"


def _v4rule(rnd, plen):
    base = rnd.choice(["198.51.100", "203.0.113", "192.0.2"])
    size = 1 << (32 - plen)
    return f"{base}.{rnd.randrange(0, 256, size)}/{plen}"


def _v6rule(rnd, plen):
    """2001:db8::/32 の中の、長さ plen のルール。"""
    n = int(ipaddress.IPv6Address("2001:db8::")) | rnd.randrange(1, 1 << 24) << 72
    return str(ipaddress.IPv6Network((n >> (128 - plen) << (128 - plen), plen)))


def _map_params(rnd):
    while True:
        a = rnd.choice([4, 5, 6, 6, 6])
        k = rnd.choice([2, 3, 4, 5, 6])
        p4 = rnd.choice([24, 25, 26, 27, 28])
        p = 32 - p4
        eu = rnd.choice([56, 60, 64])
        r6 = eu - p - k
        if 40 <= r6 <= 56 and 16 - a - k >= 4:
            rule4 = _v4rule(rnd, p4)
            net = ipaddress.IPv4Network(rule4)
            v4 = str(net.network_address + rnd.randrange(1, net.num_addresses - 1))
            return dict(a=a, k=k, m=16 - a - k, p=p, eu=eu, rule6=_v6rule(rnd, r6), rule4=rule4, v4=v4)


def _map_table(q, *, hide_eu=True):
    rows = ["| 項目 | 値 |", "|---|---|", f"| ルールの IPv6 プレフィックス | `{q['rule6']}` |",
            f"| ルールの IPv4 プレフィックス | `{q['rule4']}` |", f"| 共有比(1 つの IPv4 アドレスを分け合う CE の数) | {1 << q['k']} |",
            f"| 最初のポート(これより小さいポートは割り当てない) | {1 << (16 - q['a'])} |",
            f"| 連続するポートの数 | {1 << q['m']} |"]
    if not hide_eu:
        rows.append(f"| エンド ユーザ プレフィックスの長さ | /{q['eu']} |")
    return "\n".join(rows)


def _bits(q, port):
    b = f"{port:016b}"
    return f"{b[:q['a']]} {b[q['a']:q['a'] + q['k']]} {b[q['a'] + q['k']:]}"


def _uniq(ok, cands, n=3):
    """正解と重ならず、互いに重ならない誤答を前から n 個。"""
    out, seen = [], {ok}
    for t, w in cands:
        if t not in seen:
            seen.add(t)
            out.append((t, w))
    if len(out) < n:
        raise ValueError("誤りの肢が足りない")
    return out


def gen_map_dest(rnd, form):
    q = _map_params(rnd)
    a, k, m = q["a"], q["k"], q["m"]
    for _ in range(200):
        port = rnd.randrange(1 << (16 - a), 65536)
        _, psid, _ = map_split(port, a, k)
        top, low = port >> (16 - k), port & ((1 << k) - 1)
        if psid and len({psid, top, low}) == 3:
            break
    else:
        raise ValueError("値が決まらない")
    f = lambda ps, **kw: map_addr(q["rule6"], q["rule4"], k, q["v4"], ps, **kw)
    ok = f(psid)
    bad = _uniq(ok, [
        (f(top), f"ポートの先頭の {k} ビットを PSID にした値。先頭の {a} ビットはオフセットで、PSID はその後ろ({_bits(q, port)} の中央 = {psid})。"),
        (f(psid, swap=True), "EA ビットの順が逆。IPv4 アドレスの後ろのビットが先、PSID が後。"),
        (f(psid, iid_psid=0), "インターフェイス ID の末尾の 16 ビットに PSID が入っていない。"),
        (f(low), f"ポートの末尾の {k} ビットを PSID にした値。末尾の {m} ビットはブロックの中の番号。"),
    ])
    lead = (f"事業者の境界の BR は MAP-T(RFC 7599)で動いており、次の規則のドメインを持っています。\n\n{_map_table(q)}\n\n"
            f"EA ビットとインターフェイス ID は RFC 7597 のとおりに作り、エンド ユーザ プレフィックスより後ろからインターフェイス ID までのビットは 0 です。")
    return dict(lead=lead, ask=f"インターネット側から、宛先 `{q['v4']}`・TCP ポート `{port}` のパケットが BR に届きました。BR が作る IPv6 パケットの宛先アドレスは、次のうちどれですか。",
                ok=f"`{ok}`", bad=[(f"`{t}`", w) for t, w in bad], key="map_dest",
                notes=[f"ポート {port} を 2 進数にすると `{_bits(q, port)}`(オフセット {a} ビット・PSID {k} ビット・残り {m} ビット)。PSID は {psid}(16 進で {psid:x})。",
                       f"EA ビットは {q['v4']} の後ろ {q['p']} ビット+PSID {k} ビットで、`{q['rule6']}` の後ろに続けると長さは /{q['eu']}。",
                       f"インターフェイス ID は `0:{int(ipaddress.IPv4Address(q['v4'])) >> 16:x}:{int(ipaddress.IPv4Address(q['v4'])) & 0xffff:x}:{psid:x}`。"])


def gen_map_ports(rnd, form):
    v = rnd.choice(["which", "which", "count", "first", "show"])
    q = _map_params(rnd)
    if v == "show":
        q.update(a=6, k=4, m=6)
    a, k, m = q["a"], q["k"], q["m"]
    psid = rnd.randrange(1, (1 << k) - 1)
    blk = lambda off, ps: off << (16 - a) | ps << m
    table = f"MAP のドメインの規則は次のとおりです。\n\n{_map_table(q)}"
    if v == "show":
        table = "MAP-T の BR で次の出力を得ました。出力は一部を省略しています。\n\n" + _ex_md("MAP_DOM")
    n_off = (1 << a) - 1
    cap = f"ポート番号は上からオフセット {a} ビット・PSID {k} ビット・残り {m} ビット。"
    if v in ("which", "show"):
        off = rnd.randrange(1, n_off + 1)
        ok = blk(off, psid) + rnd.randrange(1 << m)
        near = (psid + rnd.choice([-1, 1])) % (1 << k)
        c1 = blk(rnd.randrange(1, n_off + 1), near) + rnd.randrange(1 << m)
        c2 = blk(0, psid) + rnd.randrange(1 << m)
        c3 = blk(rnd.randrange(1, n_off + 1), (psid + 2) % (1 << k)) + rnd.randrange(1 << m)
        tp = psid << (16 - k) | rnd.randrange(1 << (16 - k))
        cands = []
        for c in (c1, c2, tp, c3):
            o, ps, _ = map_split(c, a, k)
            if ps == psid and o:
                continue
            cands.append((str(c), (f"`{_bits(q, c)}` で PSID は {ps}。" if o else f"`{_bits(q, c)}` はオフセットが 0。0〜{(1 << (16 - a)) - 1} は割り当てない。")))
        bad = _uniq(str(ok), cands)
        ask = f"PSID が {psid} の CE が、送信元ポートとして使えるポートは次のうちどれですか。"
        notes = [f"{cap}ポート {ok} は `{_bits(q, ok)}` で、オフセット {off}・PSID {psid}。"]
    elif v == "count":
        ok = n_off << m
        bad = _uniq(str(ok), [(str((1 << a) << m), f"オフセットが 0 のブロックも数えている。0〜{(1 << (16 - a)) - 1} は割り当てない。"),
                              (str(1 << m), "連続するブロック 1 つ分の数。ブロックはオフセットの値ごとに 1 つずつある。"),
                              (str(n_off << k), "共有比をブロックの大きさとして掛けている。ブロックの大きさは連続するポートの数。"),
                              (str(n_off << (k + m)), "1 つの IPv4 アドレスを分け合うすべての CE の合計。")])
        ask = "1 台の CE が、1 つの IPv4 アドレスについて送信元ポートとして使えるポートは、いくつですか。"
        notes = [f"{cap}ブロックは 2^{a}−1 = {n_off} 個、1 つのブロックは 2^{m} = {1 << m} 個で、{n_off}×{1 << m} = {ok}。"]
    else:
        s = blk(1, psid)
        rng = lambda x: f"{x}〜{x + (1 << m) - 1}"
        ok = rng(s)
        bad = _uniq(ok, [(rng(blk(0, psid)), f"オフセットが 0 のブロック。0〜{(1 << (16 - a)) - 1} は割り当てない。"),
                         (rng(blk(1, (psid + 1) % (1 << k))), f"PSID が {(psid + 1) % (1 << k)} のブロック。"),
                         (rng(blk(1, (psid - 1) % (1 << k))), f"PSID が {(psid - 1) % (1 << k)} のブロック。"),
                         (rng(psid << (16 - k)), f"先頭の {k} ビットを PSID とみなしたブロック。PSID はオフセットの後ろ。")])
        ask = f"PSID が {psid} の CE が使えるポートのうち、番号が一番小さいブロックは次のうちどれですか。"
        notes = [f"{cap}一番小さいブロックはオフセット 1 で、先頭は 1×{1 << (16 - a)}+{psid}×{1 << m} = {s}。"]
    return dict(lead=table, ask=ask, ok=str(ok), bad=bad, key=f"map_ports_{v}", notes=notes)


def gen_map_len(rnd, form):
    v = rnd.choice(["eu", "rule", "ratio", "ces"])
    q = _map_params(rnd)
    k, p, eu = q["k"], q["p"], q["eu"]
    r6, r4 = ipaddress.IPv6Network(q["rule6"]).prefixlen, 32 - p
    ea = p + k
    note = f"EA ビットは p+k = {p}+{k} = {ea} ビット(p = 32−{r4}、共有比 {1 << k} = 2^{k})。"
    if v == "eu":
        lead = f"MAP のドメインを設計しています。ルールの IPv6 プレフィックスは `{q['rule6']}`、ルールの IPv4 プレフィックスは `{q['rule4']}`、共有比は {1 << k} です。"
        ask = "各 CE に渡すエンド ユーザ プレフィックスの長さは、次のうちどれですか。"
        ok = f"/{eu}"
        c = [(f"/{r6 + p}", "PSID の分を足していない。"), (f"/{r6 + k}", "IPv4 アドレスの後ろのビットの分を足していない。"),
             (f"/{r6 + r4}", "IPv4 のルールの長さを足している。足すのは後ろの p ビットと PSID。"), (f"/{eu + 4}", "足すビットが多い。"), (f"/{eu - 1}", "足すビットが 1 つ足りない。")]
    elif v == "rule":
        lead = f"MAP のドメインを設計しています。ルールの IPv4 プレフィックスは `{q['rule4']}`、共有比は {1 << k} で、各 CE には /{eu} の IPv6 プレフィックスを渡します。"
        ask = "ルールの IPv6 プレフィックスの長さは、次のうちどれにしますか。"
        ok = f"/{r6}"
        c = [(f"/{eu - p}", "PSID の分を引いていない。"), (f"/{eu - k}", "IPv4 アドレスの後ろのビットの分を引いていない。"),
             (f"/{eu - r4}", "IPv4 のルールの長さを引いている。引くのは後ろの p ビットと PSID。"), (f"/{r6 + 1}", "EA ビットが 1 つ足りなくなる。"), (f"/{r6 - 1}", "EA ビットが 1 つ余る。")]
    elif v == "ratio":
        lead = f"MAP のドメインの規則は、ルールの IPv6 プレフィックスが `{q['rule6']}`、ルールの IPv4 プレフィックスが `{q['rule4']}` で、各 CE には /{eu} の IPv6 プレフィックスを渡しています。"
        ask = "1 つの IPv4 アドレスを分け合う CE の数(共有比)は、次のうちどれですか。"
        ok = str(1 << k)
        c = [(str(1 << (k + 1)), "PSID を 1 ビット多く数えている。"), (str(1 << (k - 1)), "PSID を 1 ビット少なく数えている。"),
             (str(1 << ea), "EA ビットの全部を PSID とみなしている。IPv4 アドレスの後ろの p ビットを除く。"), (str(1 << p), "IPv4 アドレスの後ろのビットの数で計算している。")]
    else:
        lead = f"MAP のドメインの規則は、ルールの IPv6 プレフィックスが `{q['rule6']}`、ルールの IPv4 プレフィックスが `{q['rule4']}`、共有比が {1 << k} です。"
        ask = "この 1 つのルールで区別できる CE の数は、次のうちどれですか。"
        ok = str(1 << ea)
        c = [(str(1 << p), "IPv4 アドレスの数だけ。1 つのアドレスを共有比の数の CE が分け合う。"), (str(1 << k), "1 つの IPv4 アドレスを分け合う CE の数。"),
             (str((1 << p) + (1 << k)), "足し算ではなく掛け算。"), (str(1 << (ea - 1)), "EA ビットを 1 つ少なく数えている。"), (str(1 << (ea + 1)), "EA ビットを 1 つ多く数えている。")]
    return dict(lead=lead, ask=ask, ok=ok, bad=_uniq(ok, [x for x in c if not x[0].startswith("/") or int(x[0][1:]) <= 64]), key=f"map_len_{v}",
                notes=[note, f"ルールの IPv6 プレフィックス /{r6}+{ea} = エンド ユーザ プレフィックス /{eu}。区別できる CE は 2^{ea} = {1 << ea}。"])


def _hexdec(v4):
    return [int(x, 16) if len(x) < 3 and int(x, 16) < 256 else None for x in v4.split(".")]


def gen_nat64_embed(rnd, form):
    v = rnd.choice(["to6", "to6", "to4"])
    plen = rnd.choice([96, 96, 64, 56, 48, 40, 32])
    n = int(ipaddress.IPv6Address("2001:db8::"))
    if plen > 32:
        n |= rnd.randrange(1, 1 << 8) << (128 - 40)
    if plen > 40:
        n |= rnd.randrange(1, 1 << 8) << (128 - 48)
    if plen > 48:
        n |= rnd.randrange(1, 1 << 8) << (128 - 56)
    if plen > 56:
        n |= rnd.randrange(1, 1 << 8) << (128 - 64)
    pfx = str(ipaddress.IPv6Network((n, plen)))
    v4 = rnd.choice(["203.0.113", "198.51.100", "192.0.2", "10.20.30", "172.16.5"]) + f".{rnd.randrange(11, 250)}"
    good = embed(pfx, v4)
    raw = int(ipaddress.IPv4Address(v4))
    tail = str(ipaddress.IPv6Address(n | raw))
    nou = str(ipaddress.IPv6Address(n | raw << (96 - plen))) if plen < 96 else None
    rev = embed(pfx, ".".join(reversed(v4.split("."))))
    hd = _hexdec(v4)
    dec = embed(pfx, ".".join(str(x) for x in hd)) if all(x is not None for x in hd) else None
    v4hex = ":".join(f"{raw >> s & 0xffff:x}" for s in (16, 0))
    note = [f"{v4} は 16 進で `{v4hex}`。プレフィックスの長さは /{plen} で、" +
            ("末尾の 32 ビットがそのまま IPv4 アドレスになる。" if plen == 96 else
             "プレフィックスの直後に IPv4 アドレスを置く" + ("(ビット 64〜71 は 0 にして飛ばす)。" if 32 < plen <= 64 else "。ビット 64〜71 は 0。"))]
    if v == "to6":
        cands = []
        if plen < 96:
            cands.append((tail, f"末尾の 32 ビットに置いている。それは /96 のときで、/{plen} ではプレフィックスの直後に置く。"))
            if nou != good:
                cands.append((nou, "ビット 64〜71 を飛ばしていない。この 8 ビットは 0 にする。"))
        cands.append((rev, "オクテットの順が逆。"))
        if dec:
            cands.append((dec, "10 進の数字をそのまま 16 進の桁として書いている。"))
        cands.append((embed(pfx, str(ipaddress.IPv4Address(raw ^ 0x00010000))), "2 番目のオクテットが違う。"))
        cands.append((embed(pfx, str(ipaddress.IPv4Address((raw << 16 | raw >> 16) & 0xffffffff))), "前半と後半の 16 ビットが入れ替わっている。"))
        return dict(lead=f"DNS64 と NAT64 が、変換用のプレフィックス `{pfx}` を使っています。アドレスの形は RFC 6052 に従います。",
                    ask=f"A レコードが `{v4}` だけの名前に対して、DNS64 が合成して返す AAAA レコードは、次のうちどれですか。",
                    ok=f"`{good}`", bad=[(f"`{t}`", w) for t, w in _uniq(good, cands)], key=f"embed_to6_{'96' if plen == 96 else 'short'}", notes=note)
    back = [extract(good, pl) for pl in (32, 40, 48, 56, 64) if pl != plen]
    cands = [(".".join(str(b) for b in ipaddress.IPv6Address(good).packed[-4:]), "末尾の 32 ビットを読んだ値。それは /96 のとき。")] if plen < 96 else []
    cands = [c for c in cands if c[0] != "0.0.0.0"]
    cands += [(".".join(reversed(v4.split("."))), "オクテットの順が逆。"),
              (str(ipaddress.IPv4Address((raw << 16 | raw >> 16) & 0xffffffff)), "前半と後半の 16 ビットが入れ替わっている。")]
    o = [f"{raw >> s & 0xff:x}" for s in (24, 16, 8, 0)]
    if all(x.isdigit() for x in o):
        cands.append((".".join(str(int(x)) for x in o), "16 進の桁を 10 進として読んでいる。"))
    cands += [(b, "読み始める位置が違う。プレフィックスの長さの直後から、ビット 64〜71 を飛ばして読む。") for b in back]
    cands.append((str(ipaddress.IPv4Address(raw ^ 0x00100000)), "2 番目のオクテットの 16 進の読み違い。"))
    return dict(lead=f"NAT64 の装置が、変換用のプレフィックス `{pfx}` を使っています。アドレスの形は RFC 6052 に従います。",
                ask=f"IPv6 の側から、宛先 `{good}` のパケットが届きました。変換後の IPv4 パケットの宛先は、次のうちどれですか。",
                ok=f"`{v4}`", bad=[(f"`{t}`", w) for t, w in _uniq(v4, cands)], key="embed_to4", notes=note)


def gen_nat64_pref(rnd, form):
    pub = rnd.choice(["インターネットの公開サーバ(グローバルな IPv4 アドレス)"])
    priv = rnd.choice(["10.0.0.0/8 のサーバ", "172.16.0.0/12 のサーバ", "192.168.0.0/16 のサーバ"])
    x = f"{rnd.randrange(0x10, 0xff):x}"
    good = [(f"`64:ff9b::/96` を使い、{pub}宛ての通信を変換する", ""),
            (f"`2001:db8:{x}::/96` を使い、{priv}宛ての通信を変換する", ""),
            (f"`2001:db8:{x}:100::/56` を使い、{priv}宛ての通信を変換する", ""),
            (f"`2001:db8:{x}:a::/64` を使い、{pub}宛ての通信を変換する", "")]
    bad = [(f"`64:ff9b::/96` を使い、{priv}宛ての通信を変換する", "既知のプレフィックスは、グローバルでない IPv4 アドレスを表すのに使えない(RFC 6052 §3.1)。"),
           (f"`2001:db8:{x}:a::/80` を使い、{pub}宛ての通信を変換する", "長さ 80 は認められていない(32・40・48・56・64・96 のどれか)。"),
           (f"`2001:db8:{x}:b00::/72` を使い、{priv}宛ての通信を変換する", "長さ 72 は認められていない(32・40・48・56・64・96 のどれか)。"),
           (f"`2001:db8:{x}:a:c00::/96` を使い、{pub}宛ての通信を変換する", "ビット 64〜71 が 0 でない(5 番目の 16 ビットの上位 8 ビットが 0c)。"),
           (f"`2001:db8:{x}:a::/104` を使い、{priv}宛ての通信を変換する", "長さ 104 は認められていない(32・40・48・56・64・96 のどれか)。")]
    ok = rnd.choice(good)
    rest = [bad[0]] + rnd.sample(bad[1:], len(bad) - 1)
    return dict(lead="ステートフル NAT64 と DNS64 を導入します。変換用のプレフィックスの候補を、RFC 6052 に照らして確かめています。",
                ask="RFC 6052 で認められる使い方は、次のうちどれですか。", ok=ok[0], bad=rest, key="pref",
                notes=["長さは 32・40・48・56・64・96 に限られる。ビット 64〜71 は 0。",
                       "64:ff9b::/96 はグローバルな IPv4 アドレスだけに使う。プライベート アドレスには自分の組織のプレフィックスを使う。"])


# ---------------- オリジン検証の状態 ----------------
_ST_WHY = {"Valid": "覆う VRP のうち、長さとオリジン AS が一致するものがある。", "NotFound": "覆う VRP が 1 つも無い。",
           "Invalid": "覆う VRP はあるが、長さとオリジン AS の両方が一致するものが無い。"}


def _path_txt(path):
    return " ".join("{" + " ".join(str(x) for x in sorted(h)) + "}" if isinstance(h, frozenset) else str(h) for h in path)


def _rov_world(rnd):
    a, b, c, d, x, y = rnd.sample(range(64496, 64511), 6)
    blocks = rnd.sample(["203.0.113.0/24", "198.51.100.0/24", "192.0.2.0/24", "198.18.0.0/16", "198.19.0.0/16"], 3)
    A, B, C = blocks
    la, lb = ipaddress.ip_network(A).prefixlen, ipaddress.ip_network(B).prefixlen
    v6 = f"2001:db8:{rnd.randrange(0x100, 0xfff):x}::/48"
    vrps = [(A, la, a), (B, lb + 2, b), (C, ipaddress.ip_network(C).prefixlen, c), (C, ipaddress.ip_network(C).prefixlen, d), (v6, 48, a)]
    if rnd.random() < 0.5:
        z = rnd.choice(["100.64.0.0/10"] + [x for x in ("203.0.113.0/24", "198.51.100.0/24", "192.0.2.0/24") if x not in blocks])
        vrps.append((z, 32, 0))
    else:
        z = None
    sub = lambda n, pl, i=0: str(list(ipaddress.ip_network(n).subnets(new_prefix=pl))[i])
    r = [(A, [y, a]), (A, [a, a, a]), (A, [x]), (A, [a, x]), (sub(A, la + 1, 1), [y, a]), (sub(A, la + 1), [x]),
         (sub(B, lb + 1, 1), [y, b]), (sub(B, lb + 2, 3), [b]), (sub(B, lb + 3, 5), [b]), (sub(B, lb + 2, 2), [b, x]), (B, [x, y]),
         (C, [c]), (C, [x, d]), (C, [a]), (sub(C, ipaddress.ip_network(C).prefixlen + 1), [c]),
         (v6, [y, a]), (sub(v6, 49, 1), [a]), (sub(v6, 49), [x]), (v6, [b]),
         (A, [y, frozenset([a, x])]), (str(ipaddress.ip_network(A).supernet()), [y, a]), (str(ipaddress.ip_network(v6).supernet(new_prefix=40)), [a]),
         ("2001:db8:ffff::/48", [x])]
    if z:
        r += [(z, [x]), (sub(z, ipaddress.ip_network(z).prefixlen + 2), [b])]
    out = []
    for p, path in r:
        st = rov(vrps, p, path)
        out.append((p, path, st))
    rnd.shuffle(vrps)
    return vrps, out


def _rov_why(vrps, p, path, st):
    net = ipaddress.ip_network(p)
    cov = [(vp, ml, asn) for vp, ml, asn in vrps if ipaddress.ip_network(vp).version == net.version and net.subnet_of(ipaddress.ip_network(vp))]
    o = "オリジン AS はなし(最後が AS_SET)" if isinstance(path[-1], frozenset) else f"オリジンは AS {path[-1]}"
    if not cov:
        return f"{st}。{p} を覆う VRP が無い。"
    txt = "・".join(f"{vp} 最大長 {ml} AS {asn}" for vp, ml, asn in cov)
    if isinstance(path[-1], frozenset):
        o += "。AS_SET を含む経路の広告は RFC 9774 で禁じられたが、判定は RFC 6811 のとおり"
    return f"{st}。覆う VRP は {txt}、経路の長さは /{net.prefixlen}、{o}。"


def gen_rov_state(rnd, form):
    vrps, routes = _rov_world(rnd)
    by = {s: [r for r in routes if r[2] == s] for s in ("Valid", "Invalid", "NotFound")}
    want = rnd.choice(["Invalid", "Invalid", "Valid", "NotFound"])
    others = [r for s, rs in by.items() if s != want for r in rs]
    txt = lambda r: f"`{r[0]}`(AS_PATH `{_path_txt(r[1])}`)"
    tab = "\n".join(["| VRP のプレフィックス | 最大長 | オリジン AS |", "|---|---|---|"] + [f"| {p} | {m} | {a} |" for p, m, a in vrps])
    lead = ("ルータは RPKI のキャッシュから次の VRP を受け取り、RFC 6811 に従ってオリジン検証を行います。\n\n" + tab +
            "\n\n選択肢は、eBGP で受けた経路のプレフィックスと AS_PATH(左が隣の AS)です。波かっこは AS_SET です。")
    base = dict(lead=lead, key=f"rov_{want}", notes=[f"{want}= {_ST_WHY[want]}"])
    if form == "allthat":
        n_true = rnd.randint(1, min(3, len(by[want])))
        t = rnd.sample(by[want], n_true)
        fl = []
        for r in rnd.sample(others, len(others)):      # 同じプレフィックスばかりにしない
            if len(fl) < 5 - n_true and all(r[:2] != z[:2] for z in fl):
                fl.append(r)
        base.update(ask=f"検証の状態が {want} になる経路を、すべて選んでください。", trues=[txt(r) for r in t],
                    falses=[(txt(r), _rov_why(vrps, *r)) for r in fl], why_true={txt(r): _rov_why(vrps, *r) for r in t}, n_true=n_true, ok="", bad=[])
        return base
    t = rnd.choice(by[want])
    # 誤答は 2 つの別の状態から混ぜる
    o1, o2 = [s for s in by if s != want]
    pool = rnd.sample(by[o1], min(2, len(by[o1]))) + rnd.sample(by[o2], min(2, len(by[o2])))
    rnd.shuffle(pool)
    base.update(ask=f"検証の状態が {want} になる経路は、次のうちどれですか。", ok=txt(t), bad=[(txt(r), _rov_why(vrps, *r)) for r in pool[:3]])
    base["notes"].append("" + _rov_why(vrps, *t))
    return base


# ---------------- 方式の選択 ----------------
MECH = ["NAT444(CPE と CGN の 2 段)", "NAT64 と DNS64", "464XLAT", "DS-Lite", "MAP-T", "MAP-E"]
REQS = [  # (要件の文, 満たす方式, 満たさない方式の理由)
    ("加入者の回線では IPv6 だけを通す。", {"NAT64 と DNS64", "464XLAT", "DS-Lite", "MAP-T", "MAP-E"}, "加入者の回線は IPv4(100.64.0.0/10 など)のまま。"),
    ("事業者の網の装置は、フローごとの変換の状態を持たない。", {"MAP-T", "MAP-E"}, "事業者の網の装置(CGN・NAT64・PLAT・AFTR)がフローごとの状態を持つ。"),
    ("アドレスの変換は、事業者の網の装置がフローごとの状態を持って行う。", {MECH[0], "NAT64 と DNS64", "464XLAT", "DS-Lite"}, "BR は状態を持たず、状態は CE の NAPT44 が持つ。"),
    ("加入者側の装置が、IPv4 パケットを IPv6 でカプセル化して送り出す。", {"DS-Lite", "MAP-E"}, "加入者側の装置は IPv6 でカプセル化しない。"),
    ("加入者側の装置が、IPv4 パケットのヘッダーを IPv6 に変換して送り出す(カプセル化しない)。", {"464XLAT", "MAP-T"}, "加入者側の装置は IPv4 のヘッダーを IPv6 に変換しない。"),
    ("IPv4 アドレスを直接指定するアプリケーションも使えるようにする。", {MECH[0], "464XLAT", "DS-Lite", "MAP-T", "MAP-E"}, "名前を引かない通信では DNS64 の合成が働かない。"),
    ("加入者側の装置が行うアドレスの変換は、NAT44(IPv4 から IPv4)だけである。", {MECH[0], "MAP-E"}, "加入者側の装置は NAT44 を行わないか、IPv6 への変換も行う。"),
    ("加入者側の装置が、割り当てられたポートの範囲の中で NAPT44 を行う。", {"MAP-T", "MAP-E"}, "ポートの範囲を CE に割り当てる方式ではない。"),
    ("加入者側の装置では、IPv4 アドレスの変換を行わない。", {"DS-Lite", "NAT64 と DNS64"}, "加入者側の装置が変換を行う。"),
    ("加入者側の装置に、トンネル(カプセル化)の機能を置かない。", {MECH[0], "NAT64 と DNS64", "464XLAT", "MAP-T"}, "加入者側の装置がカプセル化を行う。"),
]


def gen_xlat_pick(rnd, form):
    for _ in range(400):
        target = rnd.choice(MECH)
        idx = [i for i, r in enumerate(REQS) if target in r[1]]
        n = rnd.choice([2, 3])
        if len(idx) < n:
            continue
        ch = sorted(rnd.sample(idx, n))
        left = set(MECH)
        for i in ch:
            left &= REQS[i][1]
        if left != {target}:
            continue
        # どの要件も要る(1 つ外すと答えが 1 つに決まらない)
        if any(len(set.intersection(set(MECH), *[REQS[j][1] for j in ch if j != i])) == 1 for i in ch):
            continue
        break
    else:
        raise ValueError("要件の組が作れない")
    score = lambda m: sum(m in REQS[i][1] for i in ch)
    others = sorted((m for m in MECH if m != target), key=lambda m: (-score(m), rnd.random()))[:4]
    bad = []
    for m in others:
        i = next(i for i in ch if m not in REQS[i][1])
        bad.append((m, REQS[i][2]))
    rnd.shuffle(ch)
    return dict(lead="事業者が、IPv4 アドレスの不足に備えて加入者の収容の方式を選んでいます。要件は次のとおりです。\n\n" + "\n".join(f"- {REQS[i][0]}" for i in ch),
                ask="すべての要件を満たす方式は、次のうちどれですか。", ok=target, bad=bad[:3], key=f"pick_{MECH.index(target)}",
                notes=["要件ごとの絞り込み: " + "／".join(f"「{REQS[i][0].rstrip('。')}」→ {'・'.join(m for m in MECH if m in REQS[i][1])}" for i in ch)])


CALC = {"map_dest": gen_map_dest, "map_ports": gen_map_ports, "map_len": gen_map_len, "nat64_embed": gen_nat64_embed,
        "nat64_pref": gen_nat64_pref, "rov_state": gen_rov_state, "xlat_pick": gen_xlat_pick}

# ==========================================================================
# 場面(実機の記録の読解と RFC の知識)
# ==========================================================================
SCEN = [
    # ---------------- 1.5 オリジン検証と最良経路(XR) ----------------
    dict(id="best_use", kind="rov_best", board="rov", ex=["ROV_DEF"],
         lead="PE1 では、最良経路の選択に関する設定は既定のままです。PE1 で次の出力を得ました。",
         ask="PE1 の IPv4 ユニキャストのアドレス ファミリに `bgp bestpath origin-as use validity` を追加しました。PE1 から 203.0.113.129 へのパケットは、どのように転送されますか。",
         ok="203.0.113.0/24 の経路に従い、X1(10.0.101.2)へ送られる。",
         bad=[("203.0.113.128/25 の経路に従い、X1(10.0.101.2)へ送られる。", "203.0.113.128/25 は 2 つのパスとも Invalid。どちらも最良経路の候補から外れる。"),
              ("203.0.113.128/25 の経路に従い、X2(10.0.102.2)へ送られる。", "それは既定の状態(`I*>`)。use validity で Invalid は候補から外れる。"),
              ("203.0.113.0/24 の経路に従い、X2(10.0.102.2)へ送られる。", "X2 からの 203.0.113.0/24 は Invalid。Valid の X1 のパスが最良。"),
              ("宛先に一致する経路が 1 つも無くなり、PE1 でパケットが廃棄される。", "203.0.113.0/24 の Valid の経路が残っている。")],
         trues=["203.0.113.128/25 の最良経路は Invalid の経路である。",
                "192.0.2.128/25 の 2 つの経路は、どちらも Valid である。",
                "10.99.0.0/16 を覆う VRP は、PE1 に 1 つも無い。"],
         falses=[("203.0.113.0/24 の最良経路は、X2 から受けた経路である。", "最良は X1(10.0.101.2)の Valid の経路。"),
                 ("192.0.2.192/26 の経路は、最良経路の候補から外れている。", "`I*>` で、X2 のパスが最良経路になっている。"),
                 ("10.99.0.0/16 の経路は、検証されず、転送に使われていない。", "NotFound は検証した結果で、経路は使われている(`N*>`)。"),
                 ("Invalid の経路は、PE1 の BGP テーブルから削除されている。", "Invalid の経路も表に載っている。")],
         notes=["既定では状態が付くだけで、最良経路の選択には使われない(`I*>` の行がある)。",
                "use validity を入れると 203.0.113.128/25 は最良経路が無くなり、203.0.113.129 への経路は 203.0.113.0/24(X1)になる。"],
         proof=[("poc/xr/expMIG-r4.log", "Paths: (2 available, no best path)"), ("poc/xr/expMIG-r4.log", "Routing entry for 203.0.113.0/24")]),
    dict(id="best_len", kind="rov_best", board="rov", ex=["R4B_DEF"],
         lead="X1 が、PE1 へ広告する 203.0.113.0/24 の AS_PATH に 65010 を 3 つ追加しました。PE1 では、最良経路の選択に関する設定は既定のままです。PE1 で次の出力を得ました。",
         ask="PE1 の IPv4 ユニキャストのアドレス ファミリに `bgp bestpath origin-as use validity` と `bgp bestpath origin-as allow invalid` の両方を追加しました。203.0.113.0/24 の最良経路について、正しいものは次のうちどれですか。",
         ok="AS_PATH が長くても、Valid の X1 の経路が最良経路になる。",
         bad=[("AS_PATH が短い、Invalid の X2 の経路が最良経路のままになる。", "use validity があると、有効性が AS_PATH の長さより先に比べられる。allow invalid は Invalid を候補に残すだけ。"),
              ("Invalid の経路が 1 つでもあると、最良経路は選ばれなくなる。", "Valid の経路があるので、それが最良になる。"),
              ("AS_PATH の長さが違う 2 つの経路が、どちらも最良経路になる。", "最良経路は 1 つ。マルチパスの設定もしていない。"),
              ("allow invalid が use validity を打ち消し、既定の動作に戻る。", "allow invalid は Invalid を候補に戻すだけで、有効性の比較は残る。")],
         trues=["最良経路は、AS_PATH が短い X2 の経路である。",
                "X1 の経路の状態は、Valid と表示されている。",
                "状態は、最良経路の選択に使われていない。"],
         falses=[("X2 の経路を覆う VRP は、PE1 に 1 つも無い。", "覆う VRP が無ければ not-found。invalid は覆う VRP があり一致が無い状態。"),
                 ("X1 の経路は、最良経路の候補から外されている。", "`valid, external, group-best` で候補に残っている。AS_PATH の長さで負けた。"),
                 ("X1 の経路には、オリジン AS が 4 つある。", "オリジン AS は AS_PATH の一番右の 1 つ。")],
         notes=["既定では AS_PATH の長さで X2(Invalid)が勝つ。use validity と allow invalid の両方を入れると X1(Valid)が最良になる。",
                "有効性の比較は AS_PATH の長さの比較より先に行われる。"],
         proof=[("poc/xr/expMIG-r4b.log", "==== use validity+allow invalid"), ("poc/xr/expMIG-r4b.log", "Paths: (2 available, best #1)")]),
    dict(id="best_none", kind="rov_best", board="rov", ex=["UV_129"],
         lead="PE1 には `bgp bestpath origin-as use validity` を設定しています。PE1 で次の出力を得ました。",
         ask="203.0.113.128/25 の経路の扱いとして、正しいものは次のうちどれですか。",
         ok="BGP テーブルには残るが、ルーティング テーブルに入らず、広告もされない。",
         bad=[("BGP テーブルに残り、ルーティング テーブルにはバックアップとして入る。", "最良経路が無い経路は、ルーティング テーブルに入らない。"),
              ("ルーティング テーブルには入るが、ほかの BGP の相手には広告されない。", "no best path で、最良経路が無い経路はルーティング テーブルに入らない。"),
              ("BGP テーブルに残り、X1 から受けたパスだけがルーティング テーブルに入る。", "2 つのパスとも invalid で、どちらも最良ではない。"),
              ("ルーティング テーブルに入り、iBGP の相手だけに広告される。", "Not advertised to any peer。")],
         trues=["2 つの経路は、どちらもオリジンが AS 65020 である。",
                "2 つの経路は、どちらも最良経路の候補から外れている。",
                "203.0.113.129 への転送に、この経路は使われない。"],
         falses=[("2 つの経路は、どちらも PE1 で受信時に廃棄されている。", "BGP テーブルに残っている。"),
                 ("X1 から受けた経路のオリジンは、AS 65010 である。", "AS_PATH は 65010 65020 で、オリジンは右端の 65020。"),
                 ("この経路は、iBGP の CGN1 へだけ広告されている。", "Not advertised to any peer。")],
         notes=["no best path で、広告先も無い。203.0.113.129 は、覆う別の経路(203.0.113.0/24)で転送される。"],
         proof=[("poc/xr/expMIG-r4.log", "Paths: (2 available, no best path)")]),
    dict(id="best_allow", kind="rov_best", board="rov", ex=["AI_129"],
         lead="PE1 には `bgp bestpath origin-as use validity` を設定しています。ほかに設定の変更が 1 つあり、その後、PE1 で次の出力を得ました。203.0.113.0/24 は X1 から受けた Valid の経路が最良経路です。",
         ask="この出力から分かることとして、正しいものは次のうちどれですか。",
         ok="Invalid も候補に残す設定があり、203.0.113.129 へのパケットは X2 へ送られる。",
         bad=[("Invalid も候補に残す設定があり、203.0.113.129 へのパケットは X1 へ送られる。", "最良経路は #2 の X2(10.0.102.2)。より長い /25 の経路が転送に使われる。"),
              ("Invalid も候補に残す設定があるが、203.0.113.0/24 の Valid の経路が転送に使われる。", "転送は最長一致。有効性の比較は、同じプレフィックスの経路の間だけで行われる。"),
              ("検証が止まって状態が更新されておらず、203.0.113.129 へのパケットは X2 へ送られる。", "状態は invalid と表示されている。検証が止まれば disabled か not-found になる。"),
              ("203.0.113.128/25 を Valid とする VRP が追加され、X2 の経路が最良になっている。", "2 つのパスとも invalid のまま。")],
         trues=["最良経路は、X2 から直接受けた Invalid の経路である。",
                "203.0.113.129 へのパケットは、10.0.102.2 へ送られる。",
                "2 つの経路を Valid にする VRP は、PE1 に無い。"],
         falses=[("203.0.113.129 は、203.0.113.0/24 の経路で転送される。", "転送は最長一致で、/25 が使われる。有効性は同じプレフィックスの経路どうしで比べる。"),
                 ("2 つの経路のオリジン AS は、互いに違っている。", "どちらも右端が 65020。"),
                 ("X1 から受けた経路は、AS_PATH が短いほうの経路である。", "X1 の経路は 65010 65020 で、X2 の経路より長い。")],
         notes=["use validity だけなら Invalid は候補から外れて no best path になる。best になっているので `allow invalid` が入っている。",
                "/25 と /24 は別のプレフィックスで、有効性の比較は起きない。転送は最長一致の /25。"],
         proof=[("poc/xr/expMIG-r4.log", "bgp bestpath origin-as allow invalid"), ("poc/xr/expMIG-r4.log", "Paths: (2 available, best #2)")]),
    dict(id="best_rpl", kind="rov_best", board="rov", ex=["RPL_NBR", "RPL_129"],
         lead=("PE1 には `bgp bestpath origin-as use validity` を設定しています。X2 は 10.99.0.0/16、192.0.2.0/24、192.0.2.128/25、192.0.2.192/26、203.0.113.0/24、203.0.113.128/25 を"
               "オリジンとして広告しています。10.99.0.0/16 を覆う VRP はありません。X2 からの受信のポリシーを変更した後、PE1 で次の出力を得ました。"),
         ask="X2 からの受信のポリシーとして、この出力と合うものは次のうちどれですか。",
         ok="状態が Invalid の経路だけを廃棄し、ほかの経路を受け入れる。",
         bad=[("状態が Valid の経路だけを受け入れ、ほかの経路を廃棄する。", "NotFound の 10.99.0.0/16 が受け入れられている。"),
              ("状態が NotFound の経路だけを廃棄し、ほかの経路を受け入れる。", "NotFound の 10.99.0.0/16 は残り、Invalid の 203.0.113.128/25 が消えている。"),
              ("長さが /25 以上の経路だけを廃棄し、それより短いすべての経路を受け入れる。", "192.0.2.128/25 が受け入れられている。"),
              ("状態にかかわらずすべて受け入れ、Invalid の経路の優先度だけを下げる。", "X2 の経路の表に 203.0.113.128/25 が無い。廃棄されている。")],
         notes=["X2 から残ったのは 10.99.0.0/16(NotFound)と 192.0.2.0/24・192.0.2.128/25(Valid)。Invalid の 3 つが消えている。",
                "203.0.113.128/25 は X1 経由のパスだけが残り、use validity で最良にならない。受信のポリシーは相手ごとに効く。"],
         proof=[("poc/xr/expMIG-r5.log", "validation-state is invalid"), ("poc/xr/expMIG-r5.log", "Processed 3 prefixes, 3 paths")]),
    # ---------------- 1.5 運用 ----------------
    dict(id="ops_nosig", kind="rov_ops", board="rov", ex=["CGN_NOSIG"],
         lead="CGN1 には RPKI のキャッシュを設定せず、PE1 への iBGP で `send-community extended` と `announce rpki state` を設定しました。PE1 の CGN1 への送信のポリシーは、経路を変更せずに通します。PE1 では、これらの経路に Valid と NotFound の両方の状態が付いています。CGN1 で次の出力を得ました。",
         ask="すべての経路が N と表示されている理由として、最も適切なものは次のうちどれですか。",
         ok="PE1 が、検証の状態を iBGP の相手に伝える設定になっていない。",
         bad=[("PE1 が、CGN1 へ広告する経路の拡張コミュニティを削除している。", "削除ではなく、付けていない。XR では `bgp origin-as validation signal ibgp` で伝える。"),
              ("CGN1 に RPKI のキャッシュが無く、状態を受け取っても使えない。", "受け手はキャッシュを持たなくてよい。伝えられた状態が使われる。"),
              ("CGN1 が受けた経路は、どれも覆う VRP が PE1 に無い経路である。", "PE1 では Valid の経路もある。")],
         notes=["PE1 に `bgp origin-as validation signal ibgp` を入れると、CGN1 の表示は V と N に分かれる。",
                "状態は拡張コミュニティ(RFC 8097)で運ばれ、受け手はキャッシュを持たなくてよい。"],
         proof=[("poc/xr/expMIG-r6b.log", "bgp origin-as validation signal ibgp"), ("poc/xr/expMIG-r6b.log", "V*>i  192.0.2.0        10.255.0.1")]),
    dict(id="ops_comm0", kind="rov_ops", board="rov", ex=["CGN_SIG0"],
         lead="PE1 は、オリジン検証の状態を iBGP の相手へ伝えています。CGN1 は RPKI のキャッシュを持ちません。CGN1 で次の出力を得ました。",
         ask="この出力について、正しいものは次のうちどれですか。",
         ok="PE1 が付けた拡張コミュニティの値 0 が、Valid を表している。",
         bad=[("X2 が付けた拡張コミュニティの値 0 が、Valid を表している。", "eBGP から受けたこのコミュニティは、既定では捨てられる(RFC 8097)。付けたのは iBGP の PE1。"),
              ("CGN1 が経路を受けて検証し、値 0 を自分で付けている。", "CGN1 はキャッシュを持たない。状態は PE1 から伝えられた。"),
              ("PE1 が付けた値 0 は、状態がまだ決まっていないことを表す。", "0= Valid、1= NotFound、2= Invalid。")],
         notes=["拡張コミュニティ 0x43 の最後の値が状態で、0= Valid、1= NotFound、2= Invalid(RFC 8097)。"],
         proof=[("poc/xr/expMIG-r6b.log", "Extended Community: 0x4300:0:0"), ("poc/xr/expMIG-r6b.log", "RPKI State valid")]),
    dict(id="ops_comm1", kind="rov_ops", board="rov", ex=["CGN_SIG1"],
         lead="PE1 は、オリジン検証の状態を iBGP の相手へ伝えています。CGN1 で次の出力を得ました。",
         ask="10.99.0.0/16 について、この出力から分かることは次のうちどれですか。",
         ok="10.99.0.0/16 を覆う VRP が、PE1 に 1 つも無かった。",
         bad=[("10.99.0.0/16 を覆う VRP のオリジン AS が、65020 だった。", "一致があれば Valid で、値は 0。"),
              ("10.99.0.0/16 を覆う VRP の最大長が、16 より短かった。", "覆う VRP があって一致が無ければ Invalid で、値は 2。"),
              ("10.99.0.0/16 を覆う VRP のオリジン AS が、65020 と違った。", "覆う VRP があって一致が無ければ Invalid で、値は 2。")],
         notes=["0x4300:0:1 の 1 は NotFound。覆う VRP が 1 つも無い状態で、Invalid とは違う。"],
         proof=[("poc/xr/expMIG-r6b.log", "Extended Community: 0x4300:0:1"), ("poc/xr/expMIG-r6b.log", "RPKI State not found")]),
    dict(id="ops_ebgp", kind="rov_ops", board="", ex=[],
         lead="AS 65000 のルータが、eBGP の相手から、オリジン検証の状態の拡張コミュニティ(値は Valid)が付いた経路を受信しました。eBGP の相手は別の事業者で、このコミュニティを扱う特別な設定はしていません。",
         ask="RFC 8097 に従う受信側の既定の動作は、次のうちどれですか。",
         ok="コミュニティを処理せずに捨て、自分の VRP で経路を検証する。",
         bad=[("コミュニティを信頼して、検証を省いて経路を Valid とする。", "eBGP から受けたこのコミュニティは、既定で処理せずに捨てる。"),
              ("コミュニティを残したまま、iBGP の相手へ経路を転送する。", "処理せずに捨てる。iBGP へ状態を伝える設定なら、付けるのは自分の検証の結果。"),
              ("コミュニティがあることを理由に、その経路を Invalid とする。", "状態は VRP との照合だけで決まる。")],
         notes=["RFC 8097 §2: 既定では、eBGP から受けたこのコミュニティを、それ以上処理せずに捨てなければならない(MUST)。"],
         proof=[]),
    dict(id="ops_cache", kind="rov_ops", board="rov", ex=[],
         lead="PE1 には `bgp bestpath origin-as use validity` を設定しています。RPKI のキャッシュが停止し、PE1 は受け取っていた VRP をすべて捨てました。静的な認可は設定していません。停止する前、X2 がオリジンの 203.0.113.128/25 は Invalid でした。",
         ask="203.0.113.129 へのパケットの転送について、正しいものは次のうちどれですか。",
         ok="203.0.113.128/25 が NotFound になり、その経路で転送される。",
         bad=[("203.0.113.128/25 が Invalid のままで、203.0.113.0/24 で転送される。", "VRP を捨てると、覆う VRP が無いので NotFound になる。"),
              ("すべての経路が Invalid になり、宛先へのパケットはどれも廃棄される。", "VRP が無い経路は NotFound で、Invalid ではない。"),
              ("検証が止まる間は状態が更新されず、203.0.113.0/24 で転送される。", "VRP を捨てると状態は計算し直され、最良経路も変わる。")],
         notes=["キャッシュを失ってしばらく(XR では `purge-time`)は VRP が残り、その後に捨てられる。捨てた後は NotFound になり、最良経路になれる。",
                "通信は止まらないが、検証の保護は外れる。キャッシュを 2 台置くのはこの理由。"],
         proof=[("poc/xr/expMIG-r8.log", "Origin-AS validity: not-found"), ("poc/xr/expMIG-r8.log", "Paths: (1 available, best #1)")]),
    # ---------------- RPKI・BGPsec の知識 ----------------
    dict(id="chain_roa", kind="rpki_chain", board="", ex=[],
         lead="RPKI を使ったオリジン検証の仕組みを整理しています。",
         ask="ROA を作成して署名する者として、正しいものは次のうちどれですか。",
         ok="そのアドレス ブロックの保有者",
         bad=[("その経路を受信するルータの管理者", "受信する側は、ROA を検証して使う側。"),
              ("その経路を中継する事業者", "中継する AS は ROA に署名しない。"),
              ("RPKI のキャッシュの管理者", "キャッシュは ROA を集めて検証する側。")],
         notes=["ROA は、アドレスの保有者が「この AS がオリジンになってよい」と許可する署名付きの記録(RFC 6480・9582)。"], proof=[]),
    dict(id="chain_router", kind="rpki_chain", board="", ex=[],
         lead="RPKI を使ったオリジン検証の仕組みを整理しています。",
         ask="オリジン検証を行うルータの役割として、正しいものは次のうちどれですか。",
         ok="RTR で検証済みの VRP を受け取り、経路と照合する。",
         bad=[("RTR で ROA を受け取り、署名を検証して経路と照合する。", "署名の検証はリライング パーティ(キャッシュ)の仕事。ルータは検証済みの VRP だけを受け取る。"),
              ("RPKI のリポジトリから証明書を集め、VRP を作る。", "それはリライング パーティ(キャッシュ)の仕事。"),
              ("自分の AS の経路に署名し、隣の AS へ広告する。", "経路に署名するのは BGPsec。オリジン検証では署名しない。")],
         notes=["証明書と ROA の検証はリライング パーティが行い、ルータには検証済みのデータだけが RTR(RFC 8210)で渡る。"], proof=[]),
    dict(id="chain_forged", kind="rpki_chain", board="", ex=[],
         lead="203.0.113.0/24 の ROA は、最大長 24・オリジン AS 65010 です。攻撃者の AS 65020 が、203.0.113.0/24 を AS_PATH `65020 65010` で広告しました。受信する AS は、オリジン検証で Invalid の経路を廃棄しています。BGPsec は使っていません。",
         ask="この広告の扱いとして、正しいものは次のうちどれですか。",
         ok="オリジン AS が一致して Valid になり、廃棄されない。",
         bad=[("隣の AS が ROA と一致せず Invalid になり、廃棄される。", "ROV は隣の AS を見ない。オリジン(右端の 65010)だけを見る。"),
              ("AS_PATH に 2 つの AS があり NotFound になり、廃棄されない。", "AS_PATH の長さは状態に関係しない。"),
              ("オリジンが偽装と判定され Invalid になり、廃棄される。", "ROV は、AS_PATH の右端が偽装かどうかを確かめない。")],
         notes=["ROV が確かめるのは AS_PATH の右端の AS だけ。右端に正しい AS を書かれると Valid になる(RFC 9319 の forged-origin hijack)。",
                "AS パスを守るのは BGPsec(各 AS の署名)の役目。"], proof=[]),
    dict(id="chain_maxlen", kind="rpki_chain", board="", ex=[],
         lead="AS 65010 は 203.0.113.0/24 だけを広告しています。203.0.113.0/24 の ROA は、最大長 28・オリジン AS 65010 です。BGPsec は使っていません。",
         ask="攻撃者の AS 65020 が行う広告のうち、オリジン検証で Valid になり、最長一致で通信を引き込めるものは次のうちどれですか。",
         ok="203.0.113.0/25 を、AS_PATH `65020 65010` で広告する。",
         bad=[("203.0.113.0/25 を、AS_PATH `65020` で広告する。", "オリジンが 65020 で、覆う VRP と一致しない(Invalid)。"),
              ("203.0.113.0/24 を、AS_PATH `65020 65010` で広告する。", "Valid だが、本物と同じ長さなので最長一致では引き込めない。"),
              ("203.0.113.0/29 を、AS_PATH `65020 65010` で広告する。", "最大長 28 を超えるので Invalid。"),
              ("203.0.112.0/23 を、AS_PATH `65020 65010` で広告する。", "覆う VRP が無いので NotFound。本物より短い。")],
         notes=["使っていない長さまで最大長を広げると、オリジンを偽った長いプレフィックスが Valid になる。",
                "RFC 9319 は、実際に広告するプレフィックスだけを許可する ROA(minimal ROA)を勧めている。"], proof=[]),
    dict(id="chain_as0", kind="rpki_chain", board="", ex=[],
         lead="アドレスの保有者が、203.0.113.0/24 について、オリジン AS 0・最大長 32 の ROA だけを登録しました。",
         ask="この ROA の効果として、正しいものは次のうちどれですか。",
         ok="203.0.113.0/24 とその内側の経路は、Invalid になる。",
         bad=[("203.0.113.0/24 とその内側の経路は、NotFound になる。", "覆う VRP があるので NotFound にはならない。"),
              ("どの AS がオリジンでも、203.0.113.0/24 は Valid になる。", "AS 0 の VRP は、どの経路とも一致しない。"),
              ("203.0.113.0/24 を含む、より短い経路も Invalid になる。", "VRP は自分より短いプレフィックスを覆わない。")],
         notes=["AS 0 の ROA は「このプレフィックスとその内側は、経路として使ってはならない」という宣言(RFC 6483 §4)。",
                "別の ROA と一致する経路があれば、そちらが Valid になる。"], proof=[]),
    dict(id="chain_bgpsec", kind="rpki_chain", board="", ex=[],
         lead="オリジン検証(ROV)と BGPsec(RFC 8205)を比べています。",
         ask="BGPsec の説明として、正しいものは次のうちどれですか。",
         ok="各 AS が送り先の AS まで含めて署名し、AS パスを守る。",
         bad=[("オリジンの AS だけが署名し、途中の AS は検証だけを行う。", "途中の AS も、自分の署名を足して渡す。"),
              ("AS_PATH を残したまま、署名を別の属性で追加して運ぶ。", "BGPsec_PATH と AS_PATH は、どちらか一方だけ(RFC 8205)。"),
              ("隣のルータとの間の TCP を暗号化し、盗聴を防いでいる。", "守るのは AS パス。セッションの保護は TCP-AO などの役目。")],
         notes=["各 AS は「送り先の AS」を含めて署名するので、途中の AS を抜いたり差し替えたりすると検証に失敗する。",
                "BGPsec_PATH は AS_PATH の代わりに使う属性で、両方は載せない。"], proof=[]),
    dict(id="chain_aggr", kind="rpki_chain", board="", ex=[],
         lead="BGPsec を使うルータが、複数の AS から受けた経路を 1 つに集約し、AS_SET を含む経路を広告しようとしています。",
         ask="RFC 8205 に従う動作は、次のうちどれですか。",
         ok="BGPsec_PATH を外し、通常の UPDATE で広告する。",
         bad=[("BGPsec_PATH に AS_SET を入れ、署名して広告する。", "AS_SET が要る経路には BGPsec_PATH を付けてはならない。"),
              ("集約する前の署名をすべて束ね、BGPsec_PATH に入れて広告する。", "BGPsec_PATH は取り除く。"),
              ("AS_PATH から AS_SET を外し、自分の署名を付けて広告する。", "AS パスの情報を変えて署名することはできない。")],
         notes=["AS_SET を含む経路になるなら、受け取った BGPsec_PATH を取り除き、従来の(BGPsec でない)UPDATE を作る(RFC 8205 §4.1)。",
                "AS_SET を含む経路の広告そのものは、その後 RFC 9774(2025 年)で禁じられた。"], proof=[]),
    # ---------------- 2.7 NAT444 ----------------
    dict(id="nat_seen", kind="nat444", board="nat", ex=["CPE1_NAT", "CGN1_DEF"],
         lead="H1 と CPE2 から X1(203.0.113.1)へ telnet を 1 本ずつ開きました。次の出力を得ました。",
         ask="X1 から見た、H1 の telnet の送信元は次のうちどれですか。",
         ok="198.51.100.1:4096",
         bad=[("100.64.0.11:4096", "CPE1 で変換した後の送信元。CGN1 がさらに変換する。"),
              ("198.51.100.1:38402", "CPE2 の telnet の送信元。"),
              ("198.51.100.1:24578", "24578 は H1 が使った元のポート。CPE1 で 4096 に変わっている。")],
         trues=["H1 の telnet の送信元は、2 回変換されている。",
                "X1 から見ると、2 本の telnet の送信元アドレスは同じである。",
                "CGN1 は、X1 からの戻りを宛先ポートで振り分ける。"],
         falses=[("CPE2 の telnet の送信元は、2 回変換されている。", "CPE2 は自分では NAT をしない。変換は CGN1 の 1 回。"),
                 ("CGN1 は、H1 の 192.168.1.10 を変換テーブルに持つ。", "CGN1 から見える送信元は 100.64.0.11。"),
                 ("X1 から見た、H1 の送信元ポートは 24578 である。", "CPE1 で 4096 に変わり、CGN1 はそのまま使った。")],
         notes=["H1 は 192.168.1.10:24578 → CPE1 で 100.64.0.11:4096 → CGN1 で 198.51.100.1:4096。",
                "CPE2 の 100.64.0.12 も同じ 198.51.100.1 に変換され、X1 ではポートだけが違う。"],
         proof=[("poc/xr/expMIG-n1t.log", "198.51.100.1.4096"), ("poc/xr/expMIG-n1t.log", "198.51.100.1.38402")]),
    dict(id="nat_mode", kind="nat444", board="nat", ex=["CGN1_MODE"],
         lead="CGN1 の NAT を CGN モードに変更し、H1 と CPE2 から 203.0.113.1 へ通信しました。CGN1 で次の出力を得ました。",
         ask="Outside local と Outside global が `---` である理由として、最も適切なものは次のうちどれですか。",
         ok="CGN モードは、送信元の変換だけを記録して宛先を持たない。",
         bad=[("CGN モードは、応答が届いた後に初めて宛先を記録する。", "応答の有無に関わらず、宛先を記録しない。"),
              ("宛先が変換の対象外で、静的な変換の行だけが残っている。", "動的な変換の行で、送信元のポートまで記録されている。"),
              ("宛先のアドレスは、ルーティング テーブルから補われる。", "宛先を補う動作は無い。テーブルに宛先を持たない。")],
         trues=["CPE2 の送信元は、198.51.100.1 に変換されている。",
                "2 つの加入者は、同じ 198.51.100.1 を使っている。",
                "テーブルには、通信の宛先が記録されていない。"],
         falses=[("CGN1 には、静的な変換のエントリがある。", "どれも動的に作られた、ポートまで記録したエントリ。"),
                 ("H1 の 192.168.1.10 が、CGN1 の表に載っている。", "載っているのは CPE1 の外側の 100.64.0.11。"),
                 ("H1 と CPE2 の ICMP は、同じポートに変換されている。", "1024 と 76 で違う。")],
         notes=["CGN モードでは、内側の送信元(アドレスとポート)だけを記録する。宛先ごとにエントリが増えることは無い。"],
         proof=[("poc/xr/expXRT19-solved.log", "ip nat settings mode cgn"), ("poc/xr/expXRT19-solved.log", "100.64.0.12:11779     ---")]),
    dict(id="nat_shared", kind="nat444", board="", ex=[],
         lead="事業者が、CPE の WAN 側と CGN の間に共有アドレス空間 100.64.0.0/10 を使います。",
         ask="RFC 6598 が想定する共有アドレス空間の使い方は、次のうちどれですか。",
         ok="CPE と CGN の間で使い、事業者の外へは広告しない。",
         bad=[("CPE と CGN の間で使い、ピアの事業者へ広告する。", "事業者の境界を越えて広告しない。"),
              ("CGN の外側のプールとして使い、サーバへ届ける。", "外側のプールにはグローバルなアドレスが要る。"),
              ("宅内の LAN のアドレスとして、CPE の内側で使う。", "宅内には RFC 1918 のアドレスを使う。CGN の両側でアドレスが重なると問題が起きやすい。")],
         notes=["100.64.0.0/10 は、CPE の WAN 側と CGN の内側の間のためのアドレス。RFC 1918 と別に用意したのは、宅内の LAN と重ならないようにするため。"], proof=[]),
    dict(id="nat_log", kind="nat444", board="", ex=[],
         lead="CGN で 1 つのパブリック アドレスを多数の加入者が分け合っており、加入者に割り当てるポートは時間とともに変わります。外部のサーバの管理者から、不正なアクセスの記録が届きました。",
         ask="どの加入者の通信だったかを CGN の記録から特定するために、サーバの記録に必要なものは次のうちどれですか。",
         ok="送信元アドレス、送信元ポート、正確な時刻",
         bad=[("送信元アドレス、宛先ポート、正確な時刻", "送信元ポートが無いと、同じアドレスを分け合う加入者を区別できない。"),
              ("送信元アドレス、送信元ポート、宛先 URL", "時刻が無いと、どの時点の割り当てと突き合わせるかが分からない。"),
              ("送信元アドレス、逆引きの名前、正確な時刻", "名前はアドレスから引くもので、加入者を区別しない。")],
         notes=["RFC 6302 は、インターネットに面したサーバに、送信元アドレスのほか送信元ポートと時刻(秒まで)を記録するよう勧めている。",
                "サーバがそうしていれば、CGN が宛先を記録する必要は無い(RFC 6888 REQ-12)。"], proof=[]),
    dict(id="nat_bulk", kind="nat444", board="", ex=[],
         lead="CGN の変換の記録が多すぎるため、ポートの割り当て方を見直します。",
         ask="加入者を後から特定できるまま、記録の量を減らす方法は次のうちどれですか。",
         ok="加入者ごとにポート ブロックを割り当て、ブロックの単位で記録する。",
         bad=[("変換ごとに記録し、宛先のアドレスとポートも記録に追加する。", "記録の量は増える。宛先の記録は勧められていない(RFC 6888 REQ-12)。"),
              ("加入者ごとのポートは決めず、加入者ごとの変換の件数だけを記録する。", "件数だけでは、どの変換がどの加入者のものか分からない。"),
              ("変換エントリの保持時間を短くし、同時に存在するエントリを減らす。", "エントリが減っても、変換ごとの記録の数は減らない。")],
         notes=["RFC 6888 REQ-14 は、記録の量が少なくなる割り当て方を勧めている。ブロックで割り当てれば、変換ごとではなくブロックごとに 1 件で済む。"], proof=[]),
    # ---------------- 2.7 NAT64・DNS64 ----------------
    dict(id="n64_src", kind="nat64_flow", board="n64", ex=["N64_TR"],
         lead="V6H から `www.lab.example` へ telnet を開きました。この名前は A レコードだけを持ちます。XLAT1 で次の出力を得ました。",
         ask="V6H が送ったパケットの宛先と、X1 が受け取ったパケットの送信元の組として、正しいものは次のうちどれですか。",
         nolen=True, ok="宛先 2001:db8:64::cb00:7101 / 送信元 198.51.100.17",
         bad=[("宛先 203.0.113.1 / 送信元 198.51.100.17", "V6H は IPv6 だけを持つ。宛先は DNS64 が合成した IPv6 アドレス。"),
              ("宛先 2001:db8:64::cb00:7101 / 送信元 2001:db8:b::20", "X1 には IPv4 で届く。XLAT1 が送信元も変換する。"),
              ("宛先 2001:db8:b::20 / 送信元 203.0.113.1", "2001:db8:b::20 は V6H 自身、203.0.113.1 は X1 のアドレス。"),
              ("宛先 198.51.100.17 / 送信元 2001:db8:64::cb00:7101", "198.51.100.17 は変換後の送信元で、V6H はこれを知らない。")],
         trues=["V6H の送信元は、X1 に 198.51.100.17 として見える。",
                "V6H が送った宛先は、2001:db8:64::/96 に含まれる。",
                "宛先の末尾の 32 ビットは、203.0.113.1 を表している。"],
         falses=[("V6H は、203.0.113.1 を宛先として送信している。", "V6H の宛先は合成された IPv6 アドレス。"),
                 ("X1 は、V6H の 2001:db8:b::20 を送信元として見る。", "送信元は 198.51.100.17 に変換されている。"),
                 ("合成した AAAA は、X1 のインターフェイスにある。", "合成したアドレスはどの機器のインターフェイスにも無い。")],
         notes=["cb00:7101 は 203.0.113.1 の 16 進。DNS64 が 2001:db8:64::/96 の後ろに付けた。",
                "XLAT1 は宛先を 203.0.113.1 に、送信元を 198.51.100.17 に変換する。"],
         proof=[("poc/xr/expXRT19-solved.log", "3 vty 1                idle                 00:00:11 198.51.100.17"), ("poc/xr/expXRT19-solved.log", "2001:DB8:64::CB00:7101")]),
    dict(id="n64_dual", kind="nat64_flow", board="n64", ex=["N64_HOSTS"],
         lead="V6H で 3 つの名前を引きました。SRV の DNS64 は既定の動作です。V6H で次の出力を得ました。",
         ask="`dual.lab.example` の通信について、正しいものは次のうちどれですか。",
         ok="本物の AAAA が返っており、その通信は NAT64 を通らない。",
         bad=[("合成した AAAA が返っており、その通信は NAT64 を通る。", "2001:DB8:101::2 は 2001:db8:64::/96 の外。合成していない。"),
              ("本物の AAAA が返っているが、その通信は NAT64 を通る。", "宛先が NAT64 のプレフィックスに含まれない。"),
              ("本物の AAAA と合成した AAAA の両方が、返されている。", "本物の AAAA があるとき、既定では合成しない(RFC 6147 §5.1.1)。")],
         trues=["`dual.lab.example` には、AAAA レコードがある。",
                "`v4only.lab.example` の IPv4 アドレスは、192.0.2.1 である。",
                "`www.lab.example` への通信は、NAT64 を通る。"],
         falses=[("`dual.lab.example` の応答は、DNS64 が合成したものである。", "2001:DB8:101::2 は合成用のプレフィックスの外。"),
                 ("`v4only.lab.example` の IPv4 アドレスは、12.0.2.1 である。", "c000:201 は c0.00.02.01 = 192.0.2.1。"),
                 ("`v4only.lab.example` には、本物の AAAA レコードがある。", "2001:DB8:64:: で始まる合成した AAAA。")],
         notes=["DNS64 は、本物の AAAA がある名前では合成しない(RFC 6147 §5.1.1)。",
                "合成したアドレスは 2001:db8:64::/96 に含まれ、末尾の 32 ビットが IPv4 アドレス。"],
         proof=[("poc/xr/expMIG-n3b.log", "dual.lab.example.\t60\tIN\tAAAA\t2001:db8:101::2")]),
    dict(id="n64_literal", kind="nat64_flow", board="n64", ex=[],
         lead="V6H のアプリケーションのうち、1 つは名前ではなく IPv4 アドレス `203.0.113.1` を直接指定し、IPv4 のソケットで通信しようとして失敗します。名前で X1 へアクセスするアプリケーションは動作しています。",
         ask="加入者の回線を IPv6 だけのままにして、このアプリケーションを動作させる方法は次のうちどれですか。",
         ok="V6H の側に CLAT を置き、XLAT1 を PLAT とする 464XLAT にする。",
         bad=[("SRV の DNS64 で、203.0.113.1 の逆引きの名前から AAAA を合成する。", "名前を引かない通信なので、DNS64 は働かない。"),
              ("XLAT1 に、203.0.113.1 を変換後の宛先とする静的な変換を追加する。", "V6H は IPv4 パケットを送り出せない。XLAT1 に届く前の段階で失敗している。"),
              ("XLAT1 と SRV の変換用のプレフィックスを、既知のプレフィックスに替える。", "プレフィックスを替えても、IPv4 のソケットの通信は IPv6 にならない。")],
         notes=["464XLAT の CLAT は、端末(または CPE)で IPv4 を IPv6 へ状態なしで変換し、PLAT(NAT64)が IPv4 へ戻す(RFC 6877)。IPv4 アドレスを直接指定する通信もこれで通る。"], proof=[]),
    dict(id="n64_inbound", kind="nat64_flow", board="n64", ex=["N64_TR"],
         lead="XLAT1 は、V6H の側から始まる通信をプールのアドレスとポートで変換しています(静的バインディングはありません)。XLAT1 で次の出力を得ました。",
         ask="X1 の側から V6H の TCP ポート 80 へ通信を始める場合について、正しいものは次のうちどれですか。",
         ok="XLAT1 に対応するバインディングが無く、このままでは届かない。",
         bad=[("X1 が宛先を 198.51.100.17、ポートを 80 にすれば届く。", "198.51.100.17 のポート 80 に対応するバインディングが無い。"),
              ("X1 が宛先を 2001:db8:64::cb00:7101 にすれば届く。", "これは V6H から見た X1 のアドレス。V6H 宛てではない。"),
              ("X1 が V6H の名前を引けば、DNS64 が合成した A で届く。", "DNS64 が合成するのは A から AAAA の向き。")],
         notes=["ステートフル NAT64 のバインディングは、IPv6 の側から始まる通信で作られるか、静的に設定する(RFC 6146)。IPv4 の側から始める通信は、対応するバインディング(既にある動的なものか、静的なもの)が無ければ届かない。"], proof=[]),
]
SCEN_BY_ID = {s["id"]: s for s in SCEN}
STATEMENT_KINDS = {"rov_best", "rov_ops", "rpki_chain", "nat444", "nat64_flow"}    # 文章の肢= 正解だけ長くしない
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
        if "spmig/" not in txt:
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
    if kind in CALC:
        # 値は形が決まってから組む(select と allthat で肢の作りが違う)。同じ d なら同じ値
        return dict(base, scen=kind, seed=rnd.randrange(1 << 30))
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


def scene(d, form):
    """場面(固定)か、計算の問い(seed から組む)を返す。"""
    if d["kind"] not in CALC:
        return SCEN_BY_ID[d["scen"]]
    if d.get("_sc_form") != form:
        d["_sc"] = CALC[d["kind"]](random.Random(d["seed"]), form)
        d["_sc_form"] = form
    return d["_sc"]


def _single(d, rnd, form):
    sc = scene(d, form)
    if len(sc["bad"]) < 3:
        raise ValueError("誤りの肢が足りない")
    picks = [sc["bad"][0]] + rnd.sample(sc["bad"][1:], 2)
    c = [(sc["ok"], True, "")] + [(t, False, w) for t, w in picks]
    rnd.shuffle(c)
    return c


def build_choices_read(d, rnd):
    if "read" not in FORMS[d["kind"]]:
        raise ValueError(f"{d['kind']} に read は無い")
    return _single(d, rnd, "read")


def build_choices_select(d, rnd):
    if "select" not in FORMS[d["kind"]]:
        raise ValueError(f"{d['kind']} に select は無い")
    return _single(d, rnd, "select")


def build_choices_allthat(d, rnd):
    if "allthat" not in FORMS[d["kind"]]:
        raise ValueError(f"{d['kind']} に allthat は無い")
    sc = scene(d, "allthat")
    if not sc.get("trues"):
        raise ValueError(f"{d['scen']} に allthat は無い")
    n_true = sc.get("n_true") or rnd.randint(1, min(3, len(sc["trues"])))
    n_false = min(5 - n_true, len(sc["falses"]))
    c = [(t, True, "") for t in rnd.sample(sc["trues"], n_true)]
    c += [(t, False, w) for t, w in rnd.sample(sc["falses"], n_false)]
    rnd.shuffle(c)
    return c


def build_choices_select2(d, rnd):
    raise ValueError("spmig に select2 は無い")


def build_choices_fix(d, rnd):
    raise ValueError("spmig に fix は無い")


def build_choices_cause(d, rnd):
    raise ValueError("spmig に cause は無い")


def build_match(d, rnd):
    raise ValueError("spmig に match は無い")


def question_body(d, choices, form):
    sc = scene(d, form)
    parts = [BOARDS[sc.get("board", "")]] if sc.get("board") else []
    parts.append(sc["lead"] + ("出力は一部を省略しています。" if sc.get("ex") else ""))
    if sc.get("ex"):
        parts.append("\n\n".join(_ex_md(n) for n in sc["ex"]))
    before = "\n\n".join(parts)
    if form == "allthat":
        ask = sc["ask"] if d["kind"] in CALC else "この出力から分かることとして、正しいものをすべて選んでください。"
    else:
        ask = sc["ask"] + "(1つを選択してください)"
    ch_md = "\n\n".join(f"{LET[i]}. {t}" for i, (t, _, _) in enumerate(choices))
    return before, ask, ch_md, ""


def answer_body(d, choices, form):
    sc = scene(d, form)
    keys = [k for k, (t, ok, w) in zip(LET, choices) if ok]
    lines = ["## 正解", "", "**" + "、".join(keys) + "**", "", "## 各選択肢の判定", ""]
    for k, (t, ok, w) in zip(LET, choices):
        extra = sc.get("why_true", {}).get(t, "")
        lines.append(f"- **{k}**: {('(正解)' + extra) if ok else w}")
    lines += ["", "## 解説", "", CORE[d["kind"]], ""]
    lines += [f"- {n}" for n in sc["notes"]]
    lines += ["", f"- 仕込み: {_key_of(d)}"]
    return "\n".join(lines)


def pick_count(form, choices):
    return -1 if form == "allthat" else 1


# ==========================================================================
# selftest
# ==========================================================================
def _read(rel):
    path = os.path.join(REPO, rel)
    return open(path, encoding="utf-8", errors="ignore").read() if os.path.exists(path) else None


def _check_ex_against_logs():
    bad, checked = [], 0
    for name, e in EX.items():
        txt = _read(e["src"])
        if txt is None:
            continue
        src = [ln.rstrip() for ln in txt.split("\n")]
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
            txt = _read(rel)
            if txt is None:
                continue
            checked += 1
            if needle not in txt:
                bad.append(f"{sc['id']}: {rel} に {needle!r} が無い")
    return checked, bad


def _check_calc_against_logs():
    """計算の関数を、実機の記録(パケット・ACL の一致・検証の表)と突き合わせる。"""
    bad, n = [], 0
    txt = _read("poc/xr/expMIG-n7e.log")
    if txt:
        for dst, port in re.findall(r"> (2001:db8:100:[0-9a-f:]+): frag \(0\|32\) \d+ > (\d+):", txt):
            n += 1
            got = map_addr("2001:db8:100::/56", "198.51.100.32/28", 4, "198.51.100.33", map_split(int(port), 6, 4)[1])
            if got != dst:
                bad.append(f"MAP {port}: {got} != {dst}")
            s = re.search(r"IP6 (\S+) > " + re.escape(dst), txt).group(1)
            if embed("2001:db8:46::/64", "10.0.101.2") != s:
                bad.append(f"DMR の埋め込み {s}")
    # v2 のラボ: /28 .96・共有比 8・ルール /57・PSID 3・ポート 5510
    for rel in ("poc/xr/expXRT19v2-solved.log",):
        txt = _read(rel)
        if txt:
            n += 1
            m = re.search(r"permit tcp any host (2001:DB8:\S+) \((\d+) match", txt)
            if not m:
                bad.append("v2 の ACL の行が無い")
            else:
                rule = re.search(r"Ip-v6-prefix (2001:DB8:(?!46)\S+/57)", txt)
                r4 = re.search(r"Ip-v4-prefix (198\.51\.100\.96/28)", txt)
                tcp = re.search(r"TCP X1: telnet (198\.51\.100\.\d+) (\d+)", txt)
                if not (rule and r4 and tcp):
                    bad.append("v2 のドメインか telnet の行が無い")
                else:
                    ps = map_split(int(tcp.group(2)), 6, 3)[1]
                    got = map_addr(rule.group(1).lower(), r4.group(1), 3, tcp.group(1), ps)
                    if ipaddress.ip_address(got) != ipaddress.ip_address(m.group(1)):
                        bad.append(f"v2 の MAP: {got} != {m.group(1)}")
    txt = _read("poc/xr/expMIG-n3b.log")
    if txt:
        for name, v4 in (("www", "203.0.113.1"), ("v4only", "192.0.2.1")):
            n += 1
            m = re.search(rf"^ {name}\.lab\.example\s+\d+\s+IN\s+AAAA\s+(\S+)", txt, re.M)
            if not m or ipaddress.ip_address(m.group(1)) != ipaddress.ip_address(embed("2001:db8:64::/96", v4)):
                bad.append(f"DNS64 {name}")
    tab, vt = _read("poc/xr/expMIG-r3.log"), _read("poc/xr/expXRT19-solved.log")
    if tab and vt:
        vrps = [(p, int(ml), int(a)) for p, ml, a in re.findall(r"^  (\d\S+/\d+)\s+(\d+)\s+(\d+)\s+10\.0\.50\.10", vt, re.M)]
        cur, name = None, {"V": "Valid", "I": "Invalid", "N": "NotFound"}
        for ln in tab.split("show bgp origin-as validity")[1].split("Processed")[0].split("\n"):
            m = re.match(r"^([VIN])[ s]?\*.{2}(\d+\.\d+\.\d+\.\d+/\d+)?\s+10\.\S+\s+(?:0\s+)?0 (\d[\d ]*) i$", ln)
            if not m:
                continue
            cur = m.group(2) or cur
            n += 1
            st = rov(vrps, cur, [int(x) for x in m.group(3).split()])
            if st != name[m.group(1)]:
                bad.append(f"ROV {cur} {m.group(3)}: {st} != {m.group(1)}")
        if n < 10:
            bad.append("ROV の表の行が読めていない")
    for plen in (32, 40, 48, 56, 64, 96):      # 埋め込み → 読み出しで元に戻る・ビット 64〜71 が 0
        n += 1
        pfx = str(ipaddress.IPv6Network(("2001:db8:a100:b200:c::", plen), strict=False)) if plen != 96 else "2001:db8:a1:b2::/96"
        if plen == 64:
            pfx = "2001:db8:a1:b2::/64"
        x = embed(pfx, "203.0.113.77")
        if extract(x, plen) != "203.0.113.77" or ipaddress.IPv6Address(x).packed[8]:
            bad.append(f"埋め込み /{plen}: {x}")
    # RFC 6052 §2.4 の例(192.0.2.33)
    for pfx, want in (("2001:db8::/32", "2001:db8:c000:221::"), ("2001:db8:100::/40", "2001:db8:1c0:2:21::"),
                      ("2001:db8:122::/48", "2001:db8:122:c000:2:2100::"), ("2001:db8:122:300::/56", "2001:db8:122:3c0:0:221::"),
                      ("2001:db8:122:344::/64", "2001:db8:122:344:c0:2:2100::"), ("2001:db8:122:344::/96", "2001:db8:122:344::192.0.2.33")):
        n += 1
        if ipaddress.ip_address(embed(pfx, "192.0.2.33")) != ipaddress.ip_address(want):
            bad.append(f"RFC 6052 の例 {pfx}: {embed(pfx, '192.0.2.33')} != {want}")
    # RFC 7597 付録 A の例 1・2(2001:db8:0012:3400::/56・192.0.2.18・PSID 0x34)
    n += 1
    if ipaddress.ip_address(map_addr("2001:db8::/40", "192.0.2.0/24", 8, "192.0.2.18", 0x34)) != ipaddress.ip_address("2001:db8:12:3400:0:c000:212:34"):
        bad.append("RFC 7597 の例: " + map_addr("2001:db8::/40", "192.0.2.0/24", 8, "192.0.2.18", 0x34))
    if map_split(1232, 6, 8)[1] != 0x34 or map_split(1235, 6, 8)[1] != 0x34 or map_split(1236, 6, 8)[1] == 0x34:
        bad.append("RFC 7597 の例のポート(1232-1235)")
    return n, bad


def selftest(seeds=120):
    ng = n = 0
    checked, exbad = _check_ex_against_logs()
    pchecked, pbad = _check_proofs()
    cchecked, cbad = _check_calc_against_logs()
    for msg in exbad + pbad + cbad:
        print("  NG", msg)
        ng += 1
    for sc in SCEN:
        msgs = []
        msgs += [f"図が無い {x}" for x in sc["ex"] if x not in EX]
        texts = [sc["ok"]] + [t for t, _ in sc["bad"]]
        if len(set(texts)) != len(texts) or len(sc["bad"]) < 3:
            msgs.append("肢の重複か不足")
        if not sc.get("nolen") and len(sc["ok"]) > 1.25 * min(len(t) for t, _ in sc["bad"]):
            msgs.append(f"正解の肢だけが長い {len(sc['ok'])} {[len(t) for t, _ in sc['bad']]}")
        if len(sc["ok"]) * 1.6 < min(len(t) for t, _ in sc["bad"]):
            msgs.append("正解の肢だけが短い")
        if sc.get("trues"):
            lens = [len(t) for t in sc["trues"]] + [len(t) for t, _ in sc["falses"]]
            if max(lens) > 1.6 * min(lens):
                msgs.append(f"すべて選べの肢の長さ {lens}")
            if set(sc["trues"]) & {t for t, _ in sc["falses"]}:
                msgs.append("正誤の肢が重なる")
        for m in msgs:
            print("  NG", sc["id"], m)
            ng += 1
    builders = {"select": build_choices_select, "allthat": build_choices_allthat, "read": build_choices_read}
    bad, keys = {}, {}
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
                        assert 1 <= n_true <= 3 and len(choices) >= 4, f"allthat {n_true}/{len(choices)}"
                    else:
                        assert n_true == 1 and len(choices) == 4, f"{form} {n_true}/{len(choices)}"
                    texts = [x[0] for x in choices]
                    assert len(set(texts)) == len(texts), "選択肢の重複"
                    assert not any(re.search(r"(ため|ので)[、。]", t) for t in texts), "肢に因果"
                    q = "\n".join(question_body(d, choices, form)[:3])
                    assert not any(w in q for w in LEAK_WORDS), "漏えいの語"
                    ans = answer_body(d, choices, form)
                    assert "## 正解" in ans and all(w for _, ok, w in choices if not ok), "誤答の理由が無い"
                    if kind in CALC:
                        keys.setdefault(kind, {}).setdefault(scene(d, form)["key"], 0)
                        keys[kind][scene(d, form)["key"]] += 1
                        if kind == "rov_state":
                            want = re.search(r"状態が (\w+) になる", scene(d, form)["ask"]).group(1)
                            for t, ok, w in choices:      # 肢ごとに RFC 6811 で計算し直す
                                p, path = re.match(r"`(\S+)`\(AS_PATH `([^`]+)`\)", t).groups()
                                as_ = [frozenset(int(y) for y in x[1:-1].split()) if x[0] == "{" else int(x) for x in re.findall(r"\{[^}]*\}|\d+", path)]
                                vr = [(a, int(b), int(c)) for a, b, c in re.findall(r"^\| (\S+/\d+) \| (\d+) \| (\d+) \|", q, re.M)]
                                assert (rov(vr, p, as_) == want) == ok, f"状態の計算 {t}"
                except (AssertionError, ValueError, KeyError, IndexError, AttributeError) as exc:
                    ng += 1
                    bad.setdefault((kind, form), [0, repr(exc)])[0] += 1
    _SESSION.clear()
    for (k, f), (cnt, ex) in sorted(bad.items()):
        print(f"  NG {k}/{f}: {cnt} 件 (例: {ex})")
    for k, v in keys.items():
        print("  変種", k, dict(sorted(v.items())))
    print(f"spmig selftest: {n} 件中 NG {ng}(図の照合 {checked}/{len(EX)}・根拠の照合 {pchecked}・計算の照合 {cchecked}・場面 {len(SCEN)})")
    return ng == 0


if __name__ == "__main__":
    import sys
    sys.exit(0 if selftest() else 1)
