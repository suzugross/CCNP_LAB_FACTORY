#!/usr/bin/env python3
"""再配送 机上4択問題ジェネレータ (BL-080 Step1)。

紙面だけで解く ENARSI 筆記読解ドリル。gen_redist_field.py(chain) の抽選・故障注入を
そのまま素材にし、実機(CML)から show を収集して4択 Markdown を出力、ラボは必ず破棄する。

パイプライン(1問):
  1. 故障種別(missing / no_seed / filter)に合う sub-seed を探索(grf.draw リトライ)
  2. 使い捨て問題パック problems/PAPER-RD-<subseed>/ を書き出し(day0=故障入り)
  3. scripts/lab.sh provision → ブート/収束待ち → playbooks/paper_collect.yml で show 収集
  4. scripts/lab.sh teardown ＋ 問題パック削除(失敗時も必ず)
  5. questions/YYYYMMDD-NNN.md / answers/YYYYMMDD-NNN.md を生成

使い方:
  .venv/bin/python3 topologies/gen_paper_mcq.py --repo . --seed 1234 --count 3
  --no-lab      : CML に触れず文面だけ生成(show は PLACEHOLDER。テンプレ調整用)
  --keep-pack   : デバッグ用に problems/PAPER-RD-* を残す

冪等性: 同一 --seed → 同一のトポロジ・故障・選択肢・正解位置。
        show の生テキストのみ収集時刻依存(uptime 等)で揺れる。
"""
import argparse
import datetime
import glob
import json
import os
import random
import re
import zlib
import shutil
import subprocess
import sys
import tempfile
import time

import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_redist_field as grf  # noqa: E402  (chain 抽選・config 描画を素材として流用)
import gen_redist_arena as gra  # noqa: E402  (ring=再配送ループ抽選・config 描画を流用)
import gen_redist_mp_ts as gmp  # noqa: E402  (mploop=同AD・メトリック差ループの盤面を流用)
import gen_redist_ripospf_ts as gro  # noqa: E402  (riploop=RIP⇄OSPF 対策不全・BL-116)
import gen_paper_pbr as gpp     # noqa: E402  (pbr=PBR×ワイルドカードACL・BL-081)
import gen_paper_urpf as gpu    # noqa: E402  (urpf=uRPF×ACL・BL-084)
import gen_paper_bgpdbg as gpb  # noqa: E402  (bgpdbg=BGP debug 読解・記述式・BL-085)
import gen_paper_leakmap as gpk  # noqa: E402  (leakmap=EIGRP集約×リーク・BL-095)
import gen_paper_acl as gpl     # noqa: E402  (acl=ACL単独読解・BL-106)
import gen_paper_aclv6 as gp6   # noqa: E402  (aclv6=IPv6フィルタ・BL-106 P3)
import gen_paper_ospfv3pl as gpo  # noqa: E402  (ospfv3pl=OSPFv3 prefix-list・BL-097)
import gen_paper_v6redist as gpv  # noqa: E402  (v6redist=OSPFv3⇄EIGRPv6 相互再配送・BL-098)
import gen_paper_aaa as gpa    # noqa: E402  (aaa=IOS AAA(RADIUS)読解・BL-101)
import gen_paper_bgpbest as gbb  # noqa: E402  (bgpbest=BGPベストパス読解・BL-112)
import gen_paper_copp as gpc   # noqa: E402  (copp=CoPP 分類→police 読解/是正・BL-125)
import gen_paper_mpls as gpm   # noqa: E402  (mpls=MPLS L3VPN 知識+VRF 構成読解・BL-169)
import gen_paper_svc as gsv   # noqa: E402  (svc=Services 即答形・BL-170)
import gen_paper_fhs as gpf   # noqa: E402  (fhs=IPv6 First-Hop Security 紙面・BL-146)
import gen_paper_ospfdbg as god   # noqa: E402  (ospfdbg=OSPF 隣接 debug 読解・BL-177)
import gen_paper_dhcp6 as gd6   # noqa: E402  (dhcp6=DHCPv6/SLAAC モード・BL-178)
import gen_paper_dmvpn as gdm   # noqa: E402  (dmvpn=DMVPN 構文/意味/フェーズ・BL-179)
import gen_paper_eigrpkb as gek   # noqa: E402  (eigrpkb=EIGRP named-mode/auto-summary・BL-180)
import gen_paper_bgppol as gbp   # noqa: E402  (bgppol=BGP out ポリシー・BL-182)
import gen_paper_rtbasic as grt   # noqa: E402  (rtbasic=経路選択の基礎 AD/RIB・BL-184)
import gen_paper_cloze as gcl  # noqa: E402  (cloze=解説穴埋め形・BL-191)
import gen_paper_stp as gst  # noqa: E402  (stp=STP 選択問・単元 U-A3 の P2・BL-216)
import gen_paper_fhrp as gfh  # noqa: E402  (fhrp=FHRP の経路全記入・単元 U-A6・BL-228)
import gen_paper_spvpn as gsp  # noqa: E402  (spvpn=MPLS のサービスとラベル・単元 U-M9/U-M11・BL-261)
import gen_paper_spcore as gspc  # noqa: E402  (spcore=SP コアの MPLS と SR・単元 U-M8/U-M10・BL-257)
import gen_paper_spmig as gspm  # noqa: E402  (spmig=IPv6 への移行と BGP のオリジン検証・単元 U-M16/U-M17・BL-296)
# ★svc 型ファミリ(事実ベース＋小さな真偽関数・紙面専用)の共通レジストリ(2026-09-18・BL-176 計画)。
#   shape 名 → module。新ファミリはここに 1 行足すだけで pick/forms/render/lint/obfuscate/
#   瞬発力枠(--shape speed)/思考系枠(mixed の kbthink)の全経路に乗る。module の規約は
#   gen_paper_svc.py の docstring(KINDS/kind_forms/draw/build_choices_*/question_body/
#   answer_body/pick_count/CORE/TITLES)＋ SPEED_KINDS / THINK_KINDS(任意。無ければ全 kind が瞬発力枠)
#   ＋ SPEED_FORMS={kind: [forms]}(任意。瞬発力枠でその kind に使う形を絞る・BL-186)。
KB_FAMILIES = {"svc": gsv, "fhs": gpf, "ospfdbg": god, "dhcp6": gd6, "dmvpn": gdm, "eigrpkb": gek,
               "bgppol": gbp, "rtbasic": grt, "cloze": gcl, "stp": gst, "fhrp": gfh, "spvpn": gsp, "spcore": gspc, "spmig": gspm}
import gen_paper_pref as gpr   # noqa: E402  (pref=OSPF/EIGRP 経路選好・BL-127)
import gen_paper_ospfbgp as gob  # noqa: E402  (ospfbgp=OSPF→BGP 再配送の範囲・BL-163)

KINDS = ["missing", "no_seed", "filter", "wrong_id", "name_clash"]
# ring(ループ)の正解法軸。arena の method をそのまま借りるが、tag は紙面専用の追加軸
# (初期 config は method に依存しない=どの解法でも同じ盤面。要件文で正解を一意化する)。
RING_KINDS = ["distance", "filter", "tag"]

# 基準(社内標準)の可変軸(exam・chain)。値も付与方式も抽選し、config・選択肢・要件を
# 連動させる。「default-metric は常にハズレ」等のメタ知識を封じるのが狙い。
METRIC_POOL = ["100000 100 255 1 1500", "1000000 100 255 1 1500",
               "10000 10 255 1 1500"]
ORIG_METRIC = grf.EIGRP_METRIC


def draw_policy(subseed):
    prnd = random.Random(subseed ^ 0x9019)
    return {"metric": prnd.choice(METRIC_POOL),
            "style": prnd.choice(["inline", "defmet"])}


def apply_seed_policy(lines, d, r, pol):
    """defmet ポリシー: BR の eigrp セクションで redistribute の inline metric を剥がし
    default-metric を注入する(no_seed 故障の対象セクションには入れない=それが故障)。"""
    if not pol or pol["style"] != "defmet":
        return lines
    f = d["faults"][0]
    is_br = r in d["brs"]
    out, cur_eigrp = [], None
    for ln in lines:
        if ln.startswith("router eigrp "):
            cur_eigrp = int(ln.split()[2])
            out.append(ln)
            fault_here = (r == f["br"] and f["kind"] == "no_seed"
                          and d["doms"][f["into"]]["type"] == "eigrp"
                          and d["doms"][f["into"]]["id"] == cur_eigrp)
            if is_br and not fault_here:
                out.append(f" default-metric {grf.EIGRP_METRIC}")
            continue
        if ln.startswith("router "):
            cur_eigrp = None
        if cur_eigrp and ln.startswith(" redistribute "):
            ln = ln.replace(f" metric {grf.EIGRP_METRIC}", "")
        out.append(ln)
    return out

# --exam の拠点オーバーレイ用(実試験の「拠点語彙で症状を語る」流儀の再現)
SITE_POOL = ["ロンドン", "フランクフルト", "シンガポール", "ダラス", "シドニー",
             "トロント", "サンパウロ", "ムンバイ", "ソウル", "ドバイ",
             "アムステルダム", "ヨハネスブルグ", "チューリッヒ", "オースティン"]


def assign_sites(d, rnd):
    """役割 -> 都市名。ルータ=拠点の代表(Loopback0 が拠点網の代弁)という約束。"""
    return dict(zip(d["roles"], rnd.sample(SITE_POOL, len(d["roles"]))))


# --------------------------------------------------------------------------
# 抽選: 故障種別に合う sub-seed を探索
# --------------------------------------------------------------------------
def pick_draw(qseed, kind, hard=False):
    """qseed 起点で決定的に探索し、kind の故障1本が成立する draw を返す。
    hard=True は K=3 固定(台数・設定ノイズ増)。故障は1本のまま(単一選択を保つ)。"""
    for k in range(300):
        s = qseed + k * 101
        try:
            d = grf.draw(random.Random(s), faults_n=1, fault_kind=kind, hard=hard)
        except SystemExit:
            continue
        if len(d["faults"]) == 1 and d["faults"][0]["kind"] == kind:
            return s, d
    raise SystemExit(f"kind={kind} が成立する seed が見つかりません(起点 {qseed})")


# --------------------------------------------------------------------------
# 使い捨て問題パック(展開用) — gen_redist_field.py main の chain 分岐と同形式
# --------------------------------------------------------------------------
def write_pack(repo, prob_id, d, subseed, extra=None, pol=None):
    m = d["m"]
    pdir = f"{repo}/problems/{prob_id}"
    os.makedirs(f"{pdir}/initial", exist_ok=True)
    lab_links = []
    for (ra, rb, _), seg in zip(d["links"], d["segs"]):
        sa = [s for s, sg, _, _ in grf.node_links(d, ra) if sg == seg][0]
        sb = [s for s, sg, _, _ in grf.node_links(d, rb) if sg == seg][0]
        lab_links.append({"a": m[ra], "a_if": sa, "b": m[rb], "b_if": sb})
    problem = {"id": prob_id,
               "title": f"机上問題スナップショット(使い捨て) seed={subseed}",
               "exam": "ENARSI", "topics": ["generated", "paper-mcq"],
               "difficulty": 4, "topology": "generated", "access": "ssh",
               "target_nodes": sorted(m.values()), "points": 100,
               "lab": {"links": lab_links}}
    with open(f"{pdir}/problem.yml", "w", encoding="utf-8") as fh:
        fh.write(f"# 自動生成 (gen_paper_mcq.py) 机上問題用・撤収後に削除される\n")
        yaml.safe_dump(problem, fh, sort_keys=False, allow_unicode=True)
    for r in d["roles"]:
        body = "\n".join(apply_seed_policy(grf.render_node(d, r), d, r, pol))
        if extra and m[r] in extra:
            body += "\n" + "\n".join(extra[m[r]])
        with open(f"{pdir}/initial/{m[r]}.cfg.j2", "w", encoding="utf-8") as fh:
            fh.write(body + "\n")
    return pdir


# --------------------------------------------------------------------------
# トポロジ多様化(exam・chain): 図の見慣れ対策。ドメイン内冗長リンク(三角形化)と
# 葉ノードを追加し、名前・リンク順・描画方向を振り直す。ドメイン間の注入点は
# 一切変えないので、grf.draw が保証する故障の決定性(木=リング不成立)は無傷。
# --------------------------------------------------------------------------
def augment_topology(d, rnd):
    deg = {r: 0 for r in d["roles"]}
    for a, b, _ in d["links"]:
        deg[a] += 1
        deg[b] += 1

    def new_seg():
        while True:
            p, q = rnd.randint(0, 254), rnd.randint(0, 254)
            seg = f"10.{p}.{q}"
            if (p, q) != (1, 10) and seg not in d["segs"]:
                return seg

    # 1) 葉ノード追加(0〜2台・IOLデータIF3本の範囲内)
    for i in range(rnd.choice([0, 1, 1, 2])):
        di = rnd.randrange(d["K"])
        anchors = [r for r in d["members"][di] if deg[r] < 3]
        if not anchors or len(d["roles"]) >= 9:
            continue
        anchor = rnd.choice(anchors)
        nr = f"XN{i + 1}"
        d["roles"].append(nr)
        d["members"][di].append(nr)
        d["links"].append((anchor, nr, di))
        d["segs"].append(new_seg())
        deg[nr] = 1
        deg[anchor] += 1
        used = {v.split(".")[0] for v in d["lo"].values()}
        while True:
            k = rnd.randint(1, 99)
            if k != 10 and str(k) not in used:
                d["lo"][nr] = f"{k}.{k}.{k}.{k}"
                break
    # 2) ドメイン内の冗長リンク(0〜2本=三角形/メッシュ化。ECMP が経路表に現れる)
    for _ in range(rnd.choice([0, 1, 1, 2])):
        di = rnd.randrange(d["K"])
        mem = d["members"][di]
        cands = [(x, y) for xi, x in enumerate(mem) for y in mem[xi + 1:]
                 if deg[x] < 3 and deg[y] < 3
                 and not any({a, b} == {x, y} for a, b, _ in d["links"])]
        if not cands:
            continue
        x, y = rnd.choice(cands)
        d["links"].append((x, y, di))
        d["segs"].append(new_seg())
        deg[x] += 1
        deg[y] += 1
    # 3) リンク順(=スロット割当)と名前の振り直し・描画方向の抽選
    order = list(range(len(d["links"])))
    rnd.shuffle(order)
    d["links"] = [d["links"][i] for i in order]
    d["segs"] = [d["segs"][i] for i in order]
    names = [f"RT{i:02d}" for i in range(1, len(d["roles"]) + 1)]
    rnd.shuffle(names)
    d["m"] = dict(zip(d["roles"], names))
    d["_mmdir"] = rnd.choice(["LR", "LR", "TD", "RL"])


# --------------------------------------------------------------------------
# 赤ニシン(exam): 見た目は怪しいが実害ゼロの設定ノイズ。実機に流してから収集する
# ため「効いてしまったら経路表に出る」= 無害性を実機で保証できる。
# --------------------------------------------------------------------------
def _herring_objects(rnd, n, tgt_pool):
    """未適用の prefix-list / ACL / route-map 一式(グローバル定義のみ=無害)。"""
    lines, names = [], []
    for i in range(n):
        nm = f"{rnd.choice(['LEGACY', 'BACKUP', 'MIGR', 'OLD', 'STG'])}{i + 1}"
        tgt = rnd.choice(tgt_pool)
        acl = rnd.randint(10, 99)
        lines += [f"ip prefix-list PL-{nm} seq 5 deny {tgt}",
                  "ip prefix-list PL-" + nm + " seq 10 permit 0.0.0.0/0 le 32",
                  f"access-list {acl} deny   {tgt.split('/')[0]}",
                  f"access-list {acl} permit any",
                  f"route-map RM-{nm} deny 10",
                  f" match ip address prefix-list PL-{nm}",
                  f"route-map RM-{nm} permit 20", "!"]
        names.append(f"RM-{nm}")
    return lines, names


def _herring_noop_section(rnd, proto, pid):
    """適用済みだが定常状態に無害な行(passive Lo0 / タイマー変更=非既定で表示される)。"""
    if proto == "ospf":
        extra = rnd.choice([" timers throttle spf 50 200 5000", None])
    else:
        extra = rnd.choice([" timers active-time 5", None])
    return ([f"router {proto} {pid}", " passive-interface Loopback0"]
            + ([extra] if extra else []) + ["!"])


def herrings_chain(d, rnd):
    """chain 用: 全BR+ランダム1〜2台に赤ニシンを撒く。戻り値=(追記dict, BR上のRM名)。"""
    m = d["m"]
    pool = [f"{d['lo'][r]}/32" for r in d["roles"]]
    targets = list(dict.fromkeys(
        list(d["brs"]) + rnd.sample(d["roles"], min(2, len(d["roles"])))))
    extra, br_decoy = {}, None
    for r in targets:
        lines, names = _herring_objects(rnd, rnd.choice([1, 2]), pool)
        my = sorted({di for _, _, _, di in grf.node_links(d, r)})
        dom = d["doms"][rnd.choice(my)]
        lines += _herring_noop_section(rnd, dom["type"], dom["id"])
        extra[m[r]] = lines
        if r == d["faults"][0]["br"]:
            br_decoy = names[0]
    return extra, br_decoy


def herrings_ring(d, rnd):
    """ring 用: RC/RB(+ノイズ1台)に撒く。被害プレフィクスを deny する未適用リスト含む。"""
    m = d["m"]
    pool = [f"{v}/32" for v in d["lo"].values()] + [f"{d['p_net']}.0/24"]
    noise = [r for r in d["roles"] if r.startswith("NO")]
    targets = ["RC", "RB"] + (rnd.sample(noise, 1) if noise else [])
    extra, rc_decoy = {}, None
    for r in targets:
        lines, names = _herring_objects(rnd, rnd.choice([1, 2]), pool)
        proto, pid = (("eigrp", d["eigrp_as"]) if r == "RC"
                      else ("ospf", d["ospf_pid"]))
        lines += _herring_noop_section(rnd, proto, pid)
        extra[m[r]] = lines
        if r == "RC":
            rc_decoy = names[0]
    return extra, rc_decoy


# --------------------------------------------------------------------------
# 証拠セット(故障種別ごとの「見せる show」カタログ) — BL-080 設計の中核
# --------------------------------------------------------------------------
def _prefer_internal(cands):
    ints = [r for r in cands if not r.startswith("BR")]
    return ints or cands


def evidence_plan(d, rnd, hard=False, exam=False):
    """観測ノード・設定抜粋ノード・checks(node×command) を決める。
    hard=True は BR の show ip protocols を出さない(Redistributing 節が実効状態を
    ほぼ明かすため。route 表と config の突き合わせだけで切り分けさせる)。
    exam=True はさらに証拠ダイエット: 答えに直行する targeted show
    (show ip route <victim>)も出さない。full の経路表と config から自分で欠落に気づく。"""
    f = d["faults"][0]
    br, into, src = f["br"], f["into"], f["src"]
    # 症状ノード = 注入先ドメインの非BRメンバ(居なければ同ドメインの他BR)
    sym_c = [r for r in d["members"][into] if r != br]
    symptom = rnd.choice(_prefer_internal(sym_c))
    # 対比ノード = 出自側(こちらは対岸が見えている)。filter は被害者以外を優先
    con_c = [r for r in grf._side_roles(d, br, src) if r != br]
    if f["kind"] == "filter":
        non_v = [r for r in con_c if r != f["victim"]]
        con_c = non_v or con_c
    contrast = rnd.choice(_prefer_internal(con_c))
    # 設定抜粋: 通常= 全BR + 出自側内部1台(+足りなければ症状ノード)。
    # exam= 全ルータ(図からプロトコル情報を消すので、ドメイン再構築の材料を全量渡す)
    if exam:
        cfg_nodes = sorted(d["roles"], key=lambda r: d["m"][r])
    else:
        cfg_nodes = list(d["brs"]) + [contrast]
        if len(cfg_nodes) < 3 and symptom not in cfg_nodes:
            cfg_nodes.append(symptom)
    m = d["m"]
    checks = [{"node": m[symptom], "command": "show ip route"},
              {"node": m[contrast], "command": "show ip route"}]
    if exam:
        # 情報量を上げる: 無関係ルータの full 経路表を1枚混ぜる(重要な表の選別も仕事に)
        extra_c = [r for r in d["roles"] if r not in (symptom, contrast, br)]
        if extra_c:
            checks.append({"node": m[rnd.choice(extra_c)], "command": "show ip route"})
    if not (hard or exam):
        checks.append({"node": m[br], "command": "show ip protocols"})
    if exam:
        # 全種別で無名のポリシー show を出す(「RM の show がある=filter問」のメタ封じ。
        # 赤ニシンの未適用 RM/PL/ACL もここに写る)
        for cmd in ("show route-map", "show ip prefix-list", "show access-lists"):
            checks.append({"node": m[br], "command": cmd, "optional": True})
    elif f["kind"] == "filter":
        vlo = d["lo"][f["victim"]]
        checks.append({"node": m[symptom], "command": f"show ip route {vlo}"})
        checks.append({"node": m[br], "command": "show route-map RM-SVC"})
        checks.append({"node": m[br], "command": "show ip prefix-list PL-SVC"})
    elif f["kind"] == "name_clash":
        # ★決め手は `show route-map` の `ip address (access-lists): SVC` の1行。
        #   同名の2つ(prefix-list SVC / ACL SVC)も並べて出す。
        checks.append({"node": m[br], "command": "show route-map RM-SVC"})
        checks.append({"node": m[br], "command": "show ip prefix-list SVC"})
        checks.append({"node": m[br], "command": "show access-lists SVC"})
    for n in cfg_nodes:
        checks.append({"node": m[n], "command": "show running-config | section router"})
    return {"symptom": symptom, "contrast": contrast, "cfg_nodes": cfg_nodes,
            "checks": checks}


# --------------------------------------------------------------------------
# 選択肢(故障種別ごとのテンプレ+seed差し替え)
# --------------------------------------------------------------------------
_CLI_RE = re.compile(r"^(\S+) の (router \S+ \S+) 配下[でに]?(?:の)?.*?「([^」]+)」")


def _with_cli(d, ch):
    """説明形の選択肢から設定コマンド列を導出して4要素目に付ける(導出不能は None)。"""
    if len(ch) > 3:
        return ch
    txt, ok, why = ch[0], ch[1], ch[2]
    m = _CLI_RE.match(txt)
    if m and not txt.startswith("no "):
        node, parent, cmd = m.groups()
        # 「no <誤行>」を実行してから設定する型。★_CLI_RE の 「...」 は非貪欲なので
        #   この型では先頭の no 行を掴んでいる(cmd が no 行と同一になる) →
        #   設定行は「を実行し」の後ろから別途取る(取れなければ no 行だけにする)。
        m2 = re.search(r"「(no [^」]+)」を実行し(?:、)?「([^」]+)」", txt)
        lines = [m2.group(1), m2.group(2)] if m2 else [cmd]
        return (txt, ok, why, [parent] + [f" {x}" for x in lines])
    if "clear ip route" in txt:
        return (txt, ok, why, ["clear ip route *"])
    if "passive-interface" in txt:
        m3 = re.match(r"^(\S+) の (router \S+ \S+) 配下", txt)
        if m3:
            return (txt, ok, why, [m3.group(2), " no passive-interface <上流IF>"])
    if "route-map RM-SVC" in txt or "prefix-list PL-SVC" in txt:
        return (txt, ok, why, None)
    return (txt, ok, why, None)


def _cli_lines(parent, lines, pre=None):
    """設定コマンド列(親ブロック配下にぶら下げる)。"""
    return (pre or []) + [parent] + [f" {x}" for x in lines]


def build_choices(d, rnd, plan=None, exam=False, pol=None):
    """[(text, is_correct, why_wrong), ...] を正解位置シャッフル済みで返す。
    exam=True は6択: 既存4(同ジャンル)+異ジャンルの尤もらしい修正2。
    pol.style=defmet では正解/標準外が反転する(default-metric が正・inline が標準外)。"""
    f = d["faults"][0]
    br, into, src = d["m"][f["br"]], f["into"], f["src"]
    tgt, srcd = d["doms"][into], d["doms"][src]
    tgt_p = f"router {'ospf' if tgt['type'] == 'ospf' else 'eigrp'} {tgt['id']}"
    rev_p = f"router {'ospf' if srcd['type'] == 'ospf' else 'eigrp'} {srcd['id']}"
    good = grf._redist_line(d, f["br"], into)
    wrong = grf._redist_line(d, f["br"], into, wrong=True)
    rev = grf._redist_line(d, f["br"], src)
    dm = ("default-metric " + (grf.EIGRP_METRIC if tgt["type"] == "eigrp"
                               else "20"))
    # defmet ポリシー(exam抽選): 標準= default-metric 集約。正解行は inline metric 無し・
    # inline 指定版は「直るが標準外」ディストラクタへ反転する。
    defmet = bool(pol and pol.get("style") == "defmet" and tgt["type"] == "eigrp")
    good_inline = good
    if defmet:
        good = grf._redist_line(d, f["br"], into, no_metric=True)
        wrong = grf._redist_line(d, f["br"], into, wrong=True, no_metric=True)
    if f["kind"] == "missing":
        if defmet:
            std_d = (f"{br} の {tgt_p} 配下に「{good_inline}」を追加する", False,
                     "経路は注入される(症状は改善する)が、seed metric の個別指定は"
                     "要件「default-metric への集約」に反する。")
        else:
            std_d = (f"{br} の {tgt_p} 配下に「{dm}」を追加する", False,
                     "default-metric は redistribute 文が存在して初めて意味を持つ。"
                     "注入そのものが欠落している本問では何も起きない。")
        c = [(f"{br} の {tgt_p} 配下に「{good}」を追加する", True, ""),
             (f"{br} の {tgt_p} 配下に「{wrong}」を追加する", False,
              "参照するプロセス/AS 番号が実在しない。IOS はエラーを出さず受理するが、"
              "対象プロセスが存在しないため経路は1本も注入されない。"),
             (f"{br} の {rev_p} 配下に「{rev}」を追加する", False,
              "逆方向の再配送は設定済みで正常(対比側の経路表で確認できる)。"
              "症状の原因である方向には作用しない。"),
             std_d]
    elif f["kind"] == "no_seed":
        # 既存行の引用は表示形(IOS は into-OSPF の subnets を暗黙化し表示しない)
        rev_d = (f"{br} の {rev_p} 配下の「{rev.replace(' subnets', '')}」に metric 20 を追加する",
                 False,
                 "逆方向(OSPF への注入)の設定であり、EIGRP 側で経路が広報されない"
                 "本問の症状には作用しない。逆方向は現に正常である。")
        if defmet:
            c = [(f"{br} の {tgt_p} 配下に「{dm}」を追加する", True, ""),
                 (f"{br} の {tgt_p} 配下で「{good_inline}」を設定する", False,
                  "経路は広報される(症状は改善する)が、seed metric の個別指定は"
                  "要件「default-metric への集約」に反する。"),
                 rev_d,
                 (f"{br} の {tgt_p} 配下に「redistribute connected」を追加する", False,
                  "境界ルータの接続セグメントしか対象にならない上、seed metric が"
                  "無効なままでは connected の注入も広告されない。")]
        else:
            c = [(f"{br} の {tgt_p} 配下で「{good}」を設定する", True, ""),
                 (f"{br} の {tgt_p} 配下に「{dm}」を追加する", False,
                  "経路は広報されるようになる(症状は改善する)が、要件"
                  "「seed metric の redistribute 文への直接指定」を満たさない。"),
                 rev_d,
                 (f"{br} の {tgt_p} 配下に「redistribute connected metric {grf.EIGRP_METRIC}」"
                  "を追加する", False,
                  "境界ルータの接続セグメントしか注入されない。対岸ドメインの Loopback 群は"
                  "connected ではないため症状は解消しない。")]
    elif f["kind"] == "wrong_id":
        bad_ref = (f"redistribute "
                   f"{'ospf' if srcd['type'] == 'ospf' else 'eigrp'} {srcd['id'] + 7}")
        rev_disp = rev.replace(" subnets", "")
        if defmet:
            wrong_inline = grf._redist_line(d, f["br"], into, wrong=True)
            metric_d = (f"{br} の {tgt_p} 配下の redistribute を「{wrong_inline}」に"
                        "置き換える", False,
                        "参照先のプロセス/AS が実在しない以上メトリックを与えても"
                        "注入は発生せず、個別指定は要件「default-metric への集約」にも反する。")
        else:
            metric_d = None
        c = [(f"{br} の {tgt_p} 配下で「no {bad_ref}」を実行し「{good}」を設定する",
              True, ""),
             (f"{br} の {tgt_p} 配下に「{good}」を追加する(既存行はそのまま)",
              False,
              "経路は注入されるようになる(症状は改善する)が、実在しないプロセス/AS への"
              "参照が残置され、要件「実在しないプロセスへの参照残置の禁止」を満たさない。"),
             metric_d if metric_d else
             (f"{br} の {tgt_p} 配下に「{dm}」を追加する", False,
              "参照先のプロセス/AS が実在しない以上、メトリックを与えても注入は発生しない。"
              "症状は解消しない。"),
             (f"{br} の {rev_p} 配下の「{rev_disp}」を削除して参照 ID を見直す", False,
              "逆方向の再配送は参照 ID も含めて正常(対比側の経路表で確認できる)。"
              "削除すればかえって逆方向の到達性を壊す。")]
    elif f["kind"] == "name_clash":
        # ★BL-162: 「知識としては正しいが要件に反する」修正をディストラクタの筆頭に置く。
        src_word = (f"ospf {srcd['id']}" if srcd["type"] == "ospf"
                    else f"eigrp {srcd['id']}")
        keep = d["lo"][f["keeper"]]
        c = [(f"{br} の {tgt_p} 配下で redistribute から route-map RM-SVC を外し、"
              "route-map・プレフィックスリスト・アクセスリストを削除する", True, "",
              [tgt_p, f" no redistribute {src_word}", f" {good}",
               "no route-map RM-SVC", "no ip prefix-list SVC",
               "no ip access-list standard SVC"]),
             ("route-map RM-SVC の match を「match ip address prefix-list SVC」に"
              "書き換える", False,
              "参照先がプレフィックスリストに切り替わるため症状は解消する。"
              "しかし再配送へのフィルタ適用が残るため、要件"
              "「再配送へのフィルタ適用禁止」を満たさない。",
              ["route-map RM-SVC permit 10", " no match ip address SVC",
               " match ip address prefix-list SVC"]),
             ("ip prefix-list SVC に「permit 0.0.0.0/0 le 32」を追加する", False,
              "プレフィックスリスト SVC は、そもそも route-map から参照されていない"
              "(match はキーワードが無いため同名のアクセスリストに束縛されている)。"
              "何を追加しても実効が無く、症状は変わらない。",
              ["ip prefix-list SVC seq 100 permit 0.0.0.0/0 le 32"]),
             (f"アクセスリスト SVC に、残りの拠点網の permit を追加する"
              f"(現在は `{keep}` の 1 行のみ)", False,
              "症状は緩和しうるが、フィルタ適用が残るため要件を満たさない。"
              "また列挙した網以外は暗黙の deny で落ち続ける(将来の追加でも再発する)。",
              ["ip access-list standard SVC"]
              + [f" permit {d['lo'][r]}"
                 for r in sorted(grf._side_roles(d, f["br"], src),
                                 key=lambda x: d["lo"][x])
                 if r not in (f["br"], f["keeper"])])]
    else:  # filter
        src_word = (f"ospf {srcd['id']}" if srcd["type"] == "ospf"
                    else f"eigrp {srcd['id']}")
        c = [(f"{br} の {tgt_p} 配下で redistribute から route-map RM-SVC を外し、"
              "route-map / prefix-list を削除する", True, "",
              [tgt_p, f" no redistribute {src_word}", f" {good}",
               "no route-map RM-SVC", "no ip prefix-list PL-SVC"]),
             ("route-map RM-SVC のシーケンス 10 を deny から permit に変更する", False,
              "到達性は回復する(症状は改善する)が、再配送へのフィルタ適用が残る。"
              "要件「再配送へのフィルタ適用禁止」を満たさない。",
              ["no route-map RM-SVC deny 10", "route-map RM-SVC permit 10",
               " match ip address prefix-list PL-SVC"]),
             ("ip prefix-list PL-SVC に「seq 10 permit 0.0.0.0/0 le 32」を追加する", False,
              "PL-SVC は deny 節の match に使われているため、permit-all を足すと"
              "全経路が deny 10 に一致し全面遮断へ悪化する(被害の拡大)。",
              ["ip prefix-list PL-SVC seq 10 permit 0.0.0.0/0 le 32"]),
             (f"{br} の {rev_p} 配下の redistribute にも route-map RM-SVC を適用する", False,
              "フィルタの適用範囲を広げるだけで到達性は悪化しうる。"
              "要件「再配送へのフィルタ適用禁止」にも真っ向から反する。",
              [rev_p, f" {rev.replace(' subnets', '')} route-map RM-SVC"])]
    if exam and plan:
        sym = d["m"][plan["symptom"]]
        tgt_word = "OSPF" if tgt["type"] == "ospf" else "EIGRP"
        c += [(f"{sym} の {tgt_p} 配下で「no passive-interface <上流IF>」を設定する",
               False,
               "隣接関係は確立しており内部経路も学習済み。passive は本事象と無関係。"),
              (f"{br} で「clear ip route *」を実行する", False,
               "設定上の欠陥が原因であり、再計算しても状態は変わらない。")]
    c = [_with_cli(d, x) for x in c]
    order = list(range(len(c)))
    rnd.shuffle(order)
    return [c[i] for i in order]


# --------------------------------------------------------------------------
# Markdown 生成
# --------------------------------------------------------------------------
def mermaid(d, sites=None, blind=False):
    """blind=True(=exam): 図からプロトコル情報を消す。ドメイン境界の再構築は
    config(全ルータ提示)から解答者にやらせる — 「跨ぎルータ=容疑者」の即バレ防止。"""
    m, doms = d["m"], d["doms"]
    lines = ["```mermaid", f"graph {d.get('_mmdir', 'LR')}"]
    for r in sorted(d["roles"], key=lambda x: m[x]):
        my = sorted({di for _, _, _, di in grf.node_links(d, r)})
        protos = ("" if blind else
                  "<br/>" + " / ".join(grf._dom_label(doms[i]) for i in my))
        site = f"{sites[r]}<br/>" if sites else ""
        lines.append(f'  {m[r]}["{site}{m[r]}<br/>Lo0: {d["lo"][r]}/32{protos}"]')
    for (a, b, di), seg in zip(d["links"], d["segs"]):
        sa = [s for s, sg, _, _ in grf.node_links(d, a) if sg == seg][0]
        sb = [s for s, sg, _, _ in grf.node_links(d, b) if sg == seg][0]
        lab = f"{seg}.0/30<br/>{m[a]}:E0/{sa}=.1 {m[b]}:E0/{sb}=.2"
        if not blind:
            lab += f"<br/>{grf._dom_label(doms[di])}"
        lines.append(f'  {m[a]} ---|"{lab}"| {m[b]}')
    lines.append("```")
    return "\n".join(lines)


MESSY_MGMT_LABEL = "管理スイッチ<br/>10.1.10.0/26 (VRF MGMT)<br/>各機 E0/3 収容"


def messy_mermaid(block):
    """図の「読みやすすぎ」を殺す後処理(BL-087・ユーザ要望「もっとへんてこに・リアル寄りに」)。

    ★正確さは落とさない: 直下の**リンク一覧(表)が正典**で、図はその劣化コピー、
      という関係にする。図から情報を削っても解答に必要な事実は表に全部ある。
    - 宣言とエッジを混ぜてシャッフルし、一部のエッジは端点を反転 →
      dagre の配置が崩れて交差の多い図になる(整った木構造にならない)
    - エッジ・ラベルの粒度を不揃いに(全部 / セグメントのみ / IF のみ) →
      実際の構成図にある「描いた人の気分で情報量が違う」癖
    - 帯域外管理セグメント(実在: 各機の E0/3・VRF MGMT)を確率で描き足す →
      本物だが解には一切関係しない配線が増え、star 状に視線が散る
    決定的: block 本文の CRC から乱数を起こすので、同じ問題は毎回同じ図になる。
    """
    lines = block.splitlines()
    if len(lines) < 3 or not lines[0].startswith("```mermaid"):
        return block
    rnd = random.Random(zlib.crc32(block.encode("utf-8")))
    e_re = re.compile(r'^\s*(\S+)\s+---\|"(.*)"\|\s+(\S+)\s*$')
    d_re = re.compile(r'^\s*(\S+)\[(".*")\]\s*$')
    decls, edges, passthru = [], [], []
    for ln in lines[2:]:
        if ln.startswith("```") or not ln.strip():
            continue
        m = e_re.match(ln)
        if m:
            edges.append([m.group(1), m.group(2), m.group(3)])
            continue
        m = d_re.match(ln)
        if m:
            decls.append([m.group(1), m.group(2)])
            continue
        passthru.append(ln)

    # 機器の箱の形を一部だけ変える(実務の図が機種・作図者ごとに不揃いなのを真似る)
    base = rnd.choice(["[{}]", "({})", "[{}]"])
    alt = "({})" if base == "[{}]" else "[{}]"
    out_decl = [f"  {i}{(alt if rnd.random() < 0.3 else base).format(lab)}"
                for i, lab in decls]

    # ★エッジ・ラベルは描かない(2026-08-05・ユーザ指摘2回目で方針転換)。
    #   mermaid はラベルをエッジの**中点に固定**で置くため、宣言順シャッフルと
    #   端点反転でエッジがレイアウトを横断すると、中点がノードの箱の上に来るのを
    #   防ぐ手段が無い(短くしても発生確率が下がるだけ)。
    #   → 図は「どこがどこと繋がっているか」だけを負い、アドレス情報は
    #      直下のリンク一覧(表)に一本化する。衝突は構造的に起きなくなり、
    #      かつ「図だけ眺めて当たりを付ける」ことも出来なくなる(元々の狙いに合致)。
    out_edge = []
    for a, _lab, b in edges:
        if rnd.random() < 0.4:                            # 端点反転で back-edge を作る
            a, b = b, a
        out_edge.append(f"  {a} --- {b}")

    body = out_decl + out_edge
    rnd.shuffle(body)                                     # 宣言とエッジを混ぜる
    node_ids = [i for i, _ in decls]
    tail = []
    if len(node_ids) >= 4 and rnd.random() < 0.5:
        tail = ['  subgraph OOB["帯域外管理"]',
                f'    MGMTSW(["{MESSY_MGMT_LABEL}"])',
                '  end'] + [f"  {n} -.- MGMTSW" for n in node_ids]
    direction = rnd.choice(["LR", "TD", "RL", "BT", lines[1].split()[-1]])
    return "\n".join(["```mermaid", f"graph {direction}"]
                      + body + passthru + tail + ["```"])


def topo_tables(d, sites=None, blind=False):
    """Mermaid 非対応プレビューでも解けるようにするテキスト表現(表＋リンク一覧)。
    sites 指定時は拠点列を先頭に足す(拠点網の代表 = そのルータの Loopback0 という約束)。
    blind=True はプロトコル情報を表からも消す(config から再構築させる)。"""
    m, doms = d["m"], d["doms"]
    rows = []
    for r in d["roles"]:
        my = sorted({di for _, _, _, di in grf.node_links(d, r)})
        protos = ("" if blind else
                  " " + " / ".join(grf._dom_label(doms[i]) for i in my) + " |")
        pre = f"| {sites[r]} " if sites else ""
        rows.append(f"{pre}| {m[r]} |{protos} `{d['lo'][r]}/32` |")
    edges = []
    for (a, b, di), seg in zip(d["links"], d["segs"]):
        sa = [s for s, sg, _, _ in grf.node_links(d, a) if sg == seg][0]
        sb = [s for s, sg, _, _ in grf.node_links(d, b) if sg == seg][0]
        dom_txt = "" if blind else f"{grf._dom_label(doms[di])} / "
        edges.append(f"  {m[a]}:E0/{sa}(.1) ── {m[b]}:E0/{sb}(.2)   "
                     f"{dom_txt}{seg}.0/30")
    if sites and blind:
        head = ("| 拠点 | ルータ | 拠点網 |\n"
                "|------|--------|----------------------|\n")
    elif sites:
        head = ("| 拠点 | ルータ | 参加プロトコル | 拠点網 |\n"
                "|------|--------|----------------|----------------------|\n")
    else:
        head = ("| ルータ | 参加プロトコル | Loopback0 |\n"
                "|--------|----------------|-----------|\n")
    return (head + "\n".join(sorted(rows))
            + "\n\nリンク一覧:\n```\n"
            + "\n".join(edges) + "\n```")


def _trim_route_table(text):
    """show ip route の凡例(Codes: ブロック)を落として抜粋らしくする。"""
    out, skipping = [], False
    for ln in text.splitlines():
        if ln.startswith("Codes:"):
            skipping = True
            continue
        if skipping:
            if ln.strip() == "" or not ln.startswith(" "):
                skipping = False
            else:
                continue
        out.append(ln.rstrip())
    return "\n".join([l for l in out if l.strip() != ""]).strip()


SYMPTOM_TEXT = {
    "missing": "いくつかのサイトの間において、通信が確立されることができない、"
               "ということが、報告されています。",
    "no_seed": "いくつかのルートが、期待されているとおりには、広告されていません。",
    "wrong_id": "いくつかのサイトの間において、通信が確立されることができない、"
                "ということが、報告されています。",
    "filter": None,  # victim を埋め込むため question_md 内で組み立て
    # BL-162: ACL に載っている 1 本だけが通り、残りが全喪失する形
    "name_clash": "対岸のドメインにおいて、ほとんどのルートが、学習されていません。"
                  "一方で、一部のルートについては、正常に学習されています。",
}

FIXED_NOTE = "> **本問は機器に接続せずに解答すること。追加の show 実行は認めない。**"

def render_options(choices, style="prose"):
    """選択肢の提示。style='cli' は設定コマンドのみを列挙する(ユーザ要望の第2形式)。
    choices の要素は (text, ok, why) または (text, ok, why, cli_lines)。"""
    letters = [chr(65 + i) for i in range(len(choices))]
    out = []
    for l, ch in zip(letters, choices):
        cli = ch[3] if len(ch) > 3 else None
        if style == "cli" and cli:
            body = "\n".join(cli)
            out.append(f"**{l}.**\n```\n{body}\n```")
        elif "\n" in ch[0]:
            # ★本文そのものが複数行(patch 形のコマンド列など)。素で並べると
            #   Markdown が段落に畳んで**一列に潰れる**(2026-08-08 ユーザ指摘)。
            #   CLI 行の配列を持たない選択肢もここで必ずコードブロックに入れる。
            out.append(f"**{l}.**\n```\n{ch[0]}\n```")
        else:
            out.append(f"{l}. {ch[0]}")
    # ★空行で区切る(2026-08-08): 改行1つだと Markdown が連続行を1段落に畳み、
    # 選択肢が全部つながって表示される(VSCode プレビュー・HTML とも)。
    return "\n\n".join(out)


def choice_style(rnd, choices, form):
    """提示形式の抽選: fix 形かつ全候補が CLI を持つときのみ 50% で cli。"""
    if form != "fix" or not all(len(c) > 3 and c[3] for c in choices):
        return "prose"
    return "cli" if rnd.random() < 0.5 else "prose"


# --------------------------------------------------------------------------
# 「Cisco 語」= 公式和訳の逐語訳調(conventions.md「問題文の文体規約」)。
# ★訳さなくてよい所を訳し / 訳してほしい所を訳さず / 同じ語の訳が文脈で揺れる。
# 訳語は seed で抽選し、問題ごと・箇所ごとに不統一を作る。
# --------------------------------------------------------------------------
TERMS = {
    "iface": ["インターフェイス", "インタフェース"],
    "route": ["ルート", "経路"],
    "config": ["構成", "コンフィギュレーション"],
    "verify": ["検証する", "確認する"],
    "network": ["ネットワーク", "網"],
    "reach": ["到達可能性", "リーチアビリティ"],
    "site": ["サイト", "拠点"],
    "device": ["デバイス", "装置"],
}


def cisco_terms(rnd):
    """訳語を抽選(主/副の2種を持ち、箇所により使い分けて不統一を演出する)。"""
    t = {}
    for k, v in TERMS.items():
        a = rnd.choice(v)
        b = [x for x in v if x != a][0]
        t[k], t[k + "2"] = a, b
    return t

# --------------------------------------------------------------------------
# 「不親切化」(BL-088・ユーザ要望): 括弧の補足を落とし、日本語版 Cisco 試験に
# ありがちな直訳調へ寄せる。★適用は要件文・導入文・症状文のみ。
# show 出力 / 表 / 選択肢 / コマンドには一切触れない(採点と再現性に関わるため)。
# --------------------------------------------------------------------------
_JA = re.compile(r"[ぁ-んァ-ヶ一-龥]")
_PAREN = re.compile(r"[(（]([^()（）]*)[)）]")
# 中黒でつないだカタカナ複合語(Cisco 和訳は中黒でなく空白か無区切りが多い)
_KATA_NAKAGURO = re.compile(r"([ァ-ヶー]{2,})・([ァ-ヶー]{2,})")
_LONG_VOWEL = [("ルータ", "ルーター"), ("フィルタ", "フィルター"),
               ("パラメータ", "パラメーター"), ("ヘッダ", "ヘッダー")]


def strip_parens(s):
    """括弧の補足を落とす。短い記法( (/32) (.254) )だけ残す。
    ★落として良いのは「本文だけで辛うじて読み取れる」補足に限る
      (制約の唯一の担い手になっている括弧は、事前に本文へ畳んである)。"""
    def rep(m):
        inner = m.group(1)
        if len(inner) <= 4 and not _JA.search(inner):
            return m.group(0)          # (/32) (.1) (.254) 等は残す
        return ""
    out = _PAREN.sub(rep, s)
    return re.sub(r"[、。]\s*(?=[、。])", "", out).replace(" 、", "、").strip()


def terse_jp(s, rnd=None):
    """括弧を落としたうえで、和訳版 Cisco 試験の癖を軽く混ぜる。
    ★揺らぎは箇所ごとに独立(文書内で不統一なのが本物の癖)。"""
    if rnd is None:
        rnd = random.Random(zlib.crc32(s.encode("utf-8")))
    s = strip_parens(s)
    if rnd.random() < 0.5:             # 中黒 → 半角スペース(問題単位で寄せる)
        s = _KATA_NAKAGURO.sub(r"\1 \2", s)
        s = _KATA_NAKAGURO.sub(r"\1 \2", s)      # 3語連結の2回目
    for a, b in _LONG_VOWEL:           # 長音の揺れ(出現ごとに独立に抽選)
        if a in s:
            s = "".join(
                (b if (x == a and rnd.random() < 0.35) else x)
                for x in re.split(f"({a})", s))
    # 述語の直訳化(受動+義務の言い回しを混ぜる)
    if rnd.random() < 0.45:
        s = s.replace("されなければなりません", "される必要があります")
    if rnd.random() < 0.35:
        # ★「が…することはできません」は主体がずれて読める(態の崩れ)。
        #   受動を保った直訳形にする(Cisco 和訳の「〜されることはできません」)。
        s = s.replace("されてはなりません", "されることはできません")
    if rnd.random() < 0.3:
        s = s.replace("しなければなりません", "する必要があります")
    return s


# --------------------------------------------------------------------------
# 「道標(signpost)の除去」(BL-088・ユーザ要望「ぱっと見、何を問われているのかすら
# 分からないレベルに」)。★情報は1ビットも減らさない — 触るのは配置と道標だけで、
# 要件の中身・証拠・選択肢は現状維持(正解が一意に決まる性質を保つ)。
# 完成した Markdown に対する後処理として独立させてある(将来ラボ問の task.md にも
# 同じ関数を掛けられるように)。
# --------------------------------------------------------------------------
LEAD_IN = [
    "あなたは、ネットワークの運用を担当しています。",
    "あなたは、下記のネットワークの保守を担当する技術者です。",
    "あなたの組織は、下記に示されているところのネットワークを運用しています。",
]
DIRECTIVE = [
    "あなたは、示されているところの出力および構成に基づいて、その構成が、"
    "下記において記述されているとおりに動作していない理由を、判断する必要があります。",
    "あなたは、提示されているところの情報のみを使用して、要求されている状態が"
    "満たされていない理由を、特定しなければなりません。",
    "示されているところの出力および構成に基づいて、要求されているところの動作が"
    "得られていない理由が、判断されなければなりません。",
]
VAGUE_SYMPTOM = [
    "いくつかの宛先への通信について、報告が上がっています。",
    "一部の通信が、意図されているとおりに動作していない、という報告があります。",
    "ユーザーから、通信に関する事象が、報告されています。",
    "通信の一部において、想定されていない挙動が、観測されています。",
]
GENERIC_ASK = "次のうち、正しいものは、どれですか。"
# 導入から機構の名指しを抜く(config を読めば分かる=情報は失われない)
INTRO_DENAME = [
    ("そして、相互の再配送という手段によって、", "そして、"),
    ("相互の再配送という手段によって、", ""),
    ("ており、そして、境界のいずれかにおいて、再配送が実施されています。", "ています。"),
    ("そして、それぞれの境界において、\n相互の再配送が実施されている、というものです。",
     "そして、それらは境界において接続されています。"),
    ("そして、それぞれの境界において、相互の再配送が実施されている、というものです。",
     "そして、それらは境界において接続されています。"),
    ("ポリシー・ベース・ルーティングという手段によって、", ""),
    ("ポリシー ベース ルーティングという手段によって、", ""),
]


def _split_sections(md):
    """'## 見出し' 単位に (見出し, 本文行list) へ分解。先頭は ('', 前文)。"""
    out, cur, body = [], "", []
    for ln in md.splitlines():
        if ln.startswith("## "):
            out.append((cur, body)); cur, body = ln[3:].strip(), []
        else:
            body.append(ln)
    out.append((cur, body))
    return out


_TBL_SEP = re.compile(r"^\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+$")


def _prose_and_rest(lines):
    """節の本文を (先頭の散文, 残り=図/表/出力) に割る。

    ★表の見出し行は `|` で始まらないことがある(`観測 | サーバへの到達`)。
      次の行が区切り行(`--- | ---`)ならそこから先は表として扱う。
      ここを散文と誤判定すると、**節の先頭が表の形では表が丸ごと消える**
      (BL-109 の filter evidence 形で発覚= 症状表が失われて解答不能になっていた)。
    """
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("```") or ln.startswith("|"):
            break
        if "|" in ln and i + 1 < len(lines) and _TBL_SEP.match(lines[i + 1]):
            break
        i += 1
    return lines[:i], lines[i:]


def _fenced_blocks(lines):
    """``` で囲まれた塊のリストと、それ以外の行を返す。"""
    blocks, other, buf, inside = [], [], [], False
    for ln in lines:
        if ln.startswith("```"):
            buf.append(ln)
            if inside:
                blocks.append(buf); buf = []
            inside = not inside
            continue
        (buf if inside else other).append(ln)
    if buf:
        blocks.append(buf)
    # ★空行を全部捨てると、表 → 見出し行 → 表 のような塊が 1 つに潰れ、
    #   **2 つ目以降の表が表として描画されない**(aaa に全断の観測表を足して発覚)。
    #   前後の空行だけ落とし、**内部の空行は残す**(全 shape に効く)。
    while other and not other[0].strip():
        other.pop(0)
    while other and not other[-1].strip():
        other.pop()
    return blocks, other


def obfuscate_md(md, rnd, essay=False, keep_ask=False):
    """①タイトル無機質化 ②設問の抽象化 ④症状の抽象化 ⑦直訳の前置き=常時 /
    ③シナリオへの散文統合(⑤機構名の除去を含む) ⑥出力順のランダム化=50%。

    ★keep_ask: 設問文と症状本文を**そのまま残す**。BL-088 の不変条件は
    「情報は1ビットも減らさない」であり、evidence 形(aaa)のように
    **設問文と症状文そのものが情報の担い手**(対立する2仮説の提示)である形では、
    設問の統一・症状の抽象化を掛けると解答不能になるため。
    ★dbgconf 形も同様。選択肢が構成そのものなので、設問を汎用文
    「次のうち、正しいものは、どれですか」に均すと「要件に適合する構成はどれか」
    という**別の設問に化ける**(2026-08-08 実装時に検出)。
    """
    md = re.sub(r"^(# 問題 \S+)\s*:.*$", r"\1", md, count=1, flags=re.M)
    if essay:
        return md
    out_md = _obfuscate_body(md, rnd, keep_ask=keep_ask)
    _assert_no_loss(md, out_md)
    return out_md


def _must_survive(md):
    """不親切化を通しても**必ず残っていなければならない行**。

    = コード フェンスの中身と表の行(実機出力・観測表)。散文は再構成されるので対象外。
    ★BL-088 の不変条件「情報は1ビットも減らさない」を**言葉ではなく検査で**守る。
      これが無かったため、節の先頭が表の形で表が丸ごと消えても気付けなかった
      (BL-109 の filter evidence 形)。
    """
    keep, inside = [], False
    for ln in md.splitlines():
        if ln.startswith("```"):
            inside = not inside
            continue
        if inside or ("|" in ln and ln.strip()):
            if ln.strip() and not _TBL_SEP.match(ln):
                keep.append(ln.strip())
    return keep


def _assert_no_loss(src, dst):
    lost = [l for l in _must_survive(src) if l not in dst]
    if lost:
        raise AssertionError(
            "不親切化で出力/表の行が失われた(BL-088 不変条件違反): "
            + " / ".join(lost[:3]) + (f" ...他{len(lost) - 3}行" if len(lost) > 3
                                      else ""))


# --------------------------------------------------------------------------
# Cisco 語 v2(BL-207・2026-09-21 ユーザの本試験所感)= **量ではなく構文で**読みにくくする。
# 前置き・症状の定型文・指示文(水増し)を出さず、要件を「〜という条件において、」の
# 長い一文に畳んで設問へつなげる。出力ブロックは常時シャッフル・見出しなし。
# 図・リンク一覧はそのまま(本試験の図はアドレスが充実している)。
# ★v1 と v2 は同じ問題に対する文体バリエーション。抽選は md から導いた独立の乱数で行い、
#   v1 側の乱数列(prose_mode 等)を消費しない= v1 の出方は従来と同一。
# 設計= problems/_drafts/EXAM-STYLE-V2.design.md
# --------------------------------------------------------------------------
STYLE_MODE = "mix"          # v1 / v2 / mix(--style で上書き)
P_STYLE_V2 = 0.5
LAST_STYLE = "v1"           # 直前の obfuscate_md が選んだ文体(解答 md へ記録する)

# 水増しの理由付け・判断の指示文(情報を持たない)は v2 では落とす
V2_COMPRESS = [
    (re.compile(r"^本作業は、日中の時間帯において実施されるという理由により、"), ""),
]
# 導入・症状の中の水増し文(情報を持たない)= v2 では落とす
V2_PROSE_DROP = [
    re.compile(r"ルーティングの設計の詳細は、示されているところの[^。]*?から、読み取られることが、期待されています。"),
    re.compile(r"示されているところの出力を、参照してください。"),
    re.compile(r"これは、意図された動作ではありません。"),
    re.compile(r"導入されているところの保護の構成について、その挙動のレビューが、実施されています。"),
    re.compile(r"経路の選好に関する挙動のレビューが、実施されています。"),
    re.compile(r"示されているところの出力は、その時点で、採取されたものです。"),
]
V2_PROSE_FIX = [
    # INTRO_DENAME の置換跡(「接続され、そして、それらは境界において接続されています」)
    (re.compile(r"によって接続され、そして、それらは境界において接続されています。"),
     "によって接続されています。"),
]


def v2_prose(s):
    for pat in V2_PROSE_DROP:
        s = pat.sub("", s)
    for pat, rep in V2_PROSE_FIX:
        s = pat.sub(rep, s)
    return s


V2_DROP = re.compile(r"^示されているところの出力、?\s*および、?\s*構成に基づいて、判断すること。$")
# 五段の未然形 → 終止形
_GODAN_A2U = dict(zip("わかがさたなばまら", "うくぐすつぬぶむる"))


def _v2_plain_from_nakereba(stem):
    """「〜なければなりません」の語幹(未然形) → 終止形。変換できなければ None。"""
    if not stem:
        return None
    last = stem[-1]
    if last == "し":
        return stem[:-1] + "する"
    if last in _GODAN_A2U:
        return stem[:-1] + _GODAN_A2U[last]
    if last in "きけせてねへめれえげべい":
        return stem + "る"
    return None


def _v2_neg_from_te(stem):
    """「〜てはなりません」の語幹(連用形) → 否定の終止形。五段の音便は None。"""
    if not stem or stem[-1] in "っんい":
        return None
    return stem + "ない"


def v2_clause(s):
    """要件 1 文 → ('pos'|'neg', 終止形の節) / ('other', 元の文) / ('drop', '')。

    ★意味は変えない(述語の形だけを変える)。複数文の要件・未知の文末は other=原文のまま。
    """
    s = s.strip()
    for pat, rep in V2_COMPRESS:
        s = pat.sub(rep, s)
    if V2_DROP.match(s):
        return ("drop", "")
    s = re.sub(r"^ただし、", "", s)
    if s.count("。") != 1 or not s.endswith("。"):
        return ("other", s)
    body = s[:-1]
    plain = None
    m = re.match(r"^(.*?)(?:することが|することは)できません$", body)
    if m:
        plain = m.group(1) + "しない"
    if plain is None:
        m = re.match(r"^(.*?)ることは(?:、)?できません$", body)
        if m:
            plain = m.group(1) + "ない"
    if plain is None:
        m = re.match(r"^(.*)なければなりません$", body)
        if m:
            plain = _v2_plain_from_nakereba(m.group(1))
            if plain is None:
                return ("other", s)
    if plain is None:
        m = re.match(r"^(.*)てはなりません$", body)
        if m:
            plain = _v2_neg_from_te(m.group(1))
            if plain is None:
                return ("other", s)
    if plain is None:
        m = re.match(r"^(.*る)必要があります$", body)
        if m:
            plain = m.group(1)
    if plain is None:
        m = re.match(r"^(.*て)いません$", body)
        if m:
            plain = m.group(1) + "いない"
    if plain is None and body.endswith("こと"):
        plain = body[:-2]
        if not plain.endswith(("る", "ない", "う", "く", "す", "つ", "ぶ", "む", "ぐ")):
            return ("other", s)
    if plain is None:
        return ("other", s)
    return ("neg" if plain.endswith("ない") else "pos", plain)


def _v2_renyo_neg(plain):
    """否定の終止形 → 連用中止(「〜ず」)。「ていない」→「ておらず」。"""
    if plain.endswith("ていない"):
        return plain[:-4] + "ておらず"
    if plain.endswith("しない"):
        return plain[:-3] + "せず"
    if plain.endswith("ない"):
        return plain[:-2] + "ず"
    return plain


def v2_condition(reqs, rnd):
    """要件の列 → (条件句= 「…という条件において、」まで, 後置文のリスト)。"""
    parsed, seen = [], set()
    for r in reqs:
        k, c = v2_clause(r)
        # ★表記ゆれ(中黒/空白)だけ違う同じ要件は 1 回にする(要件の要素は各 1 回)
        key = re.sub(r"[\s・]", "", c)
        if key in seen:
            continue
        seen.add(key)
        parsed.append((k, c))
    pos = [c for k, c in parsed if k == "pos"]
    neg = [c for k, c in parsed if k == "neg"]
    other = [c for k, c in parsed if k == "other"]
    cond_items, trail = (pos, neg) if pos else (neg, [])
    joiner = rnd.choice(["、そして、", "、かつ、"])
    cond = (joiner.join(cond_items) + "という条件において、") if cond_items else ""
    tail = []
    if trail:
        body = "、".join(_v2_renyo_neg(c) for c in trail[:-1])
        body = (body + "、" if body else "") + trail[-1]
        tail.append(body + rnd.choice(["ものとします。", "ことが求められます。"]))
    return cond, tail + other


def _style_is_v2(md):
    if STYLE_MODE in ("v1", "v2"):
        return STYLE_MODE == "v2"
    return random.Random(zlib.crc32(md.encode("utf-8")) ^ 0x5717).random() < P_STYLE_V2


def _obfuscate_body_v2(md, rnd, keep_ask=False):
    secs = _split_sections(md)
    get = {k: v for k, v in secs}
    head = secs[0][1]
    topo_prose, topo_rest = _prose_and_rest(get.get("トポロジ", []))
    intro = "".join(x.strip() for x in topo_prose if x.strip())
    for a, b in INTRO_DENAME:
        intro = intro.replace(a.replace("\\n", "\n"), b)
    reqs = [re.sub(r"^\d+\.\s*", "", x.strip())
            for x in get.get("要件", []) if x.strip()]
    st_prose, st_rest = _prose_and_rest(get.get("現在の状態", []))
    state_blocks, state_other = _fenced_blocks(st_rest)
    cfg_blocks, _ = _fenced_blocks(get.get("設定抜粋", []))
    opts = "\n".join(get.get("選択肢", [])).strip()

    if keep_ask:
        # ★設問文・症状文が情報の担い手の形(個数・対象・前提)はそのまま残す
        ask = "\n".join(x for x in get.get("設問", []) if x.strip()).strip()
        symptom = "".join(x.strip() for x in st_prose if x.strip())
    else:
        symptom = ""
        # 選択肢がすべて構成(コード)なら「必要な設定」を問う形に揃える(R5)
        letters = re.findall(r"^\*\*[A-J]\.\*\*", opts, flags=re.M)
        fences = opts.count("```") // 2
        if letters and fences >= len(letters):
            ask = rnd.choice(["必要な設定を、下記の項目から選択しなさい。",
                              "必要とされる設定を、下記から選択しなさい。"])
        else:
            ask = rnd.choice(["下記の項目から、正しいものを選択しなさい。",
                              "正しいものを、下記から選択しなさい。"])
    intro, symptom = v2_prose(intro), v2_prose(symptom)
    cond, tail = v2_condition(reqs, rnd)
    # ★設問文が個数の指示「(1つを選択してください)」で終わる形は、その後ろに
    #   制約を置くと指示が文の途中に埋もれる → 制約を条件句の前へ回す
    if re.search(r"[)）]\s*$", ask):
        para = intro + symptom + "".join(tail) + cond + ask
    else:
        para = intro + symptom + cond + ask + "".join(tail)

    out = state_blocks + cfg_blocks
    rnd.shuffle(out)
    parts = ["\n".join(head).rstrip(), "", "## 設問", "", para, ""]
    if "".join(topo_rest).strip():
        parts += ["\n".join(topo_rest).strip(), ""]
    if state_other:
        parts += state_other + [""]
    parts += ["\n".join(b) for b in out]
    parts += ["", "## 選択肢", "", opts, ""]
    return "\n".join(parts)


def _obfuscate_body(md, rnd, keep_ask=False):
    global LAST_STYLE
    if _style_is_v2(md):
        LAST_STYLE = "v2"
        return _obfuscate_body_v2(md, rnd, keep_ask=keep_ask)
    LAST_STYLE = "v1"
    prose_mode = rnd.random() < 0.5
    shuffle_out = rnd.random() < 0.5
    secs = _split_sections(md)
    get = {k: v for k, v in secs}
    head = secs[0][1]

    topo_prose, topo_rest = _prose_and_rest(get.get("トポロジ", []))
    intro = "".join(x.strip() for x in topo_prose if x.strip())
    for a, b in INTRO_DENAME:
        intro = intro.replace(a.replace("\\n", "\n"), b)
    reqs = [re.sub(r"^\d+\.\s*", "", x.strip())
            for x in get.get("要件", []) if x.strip()]
    st_prose, st_rest = _prose_and_rest(get.get("現在の状態", []))
    state_blocks, state_other = _fenced_blocks(st_rest)
    cfg_blocks, _ = _fenced_blocks(get.get("設定抜粋", []))
    vague = rnd.choice(VAGUE_SYMPTOM)
    ask = GENERIC_ASK
    if keep_ask:
        ask = "\n".join(x for x in get.get("設問", []) if x.strip()).strip()
        vague = "".join(x.strip() for x in st_prose if x.strip())

    if prose_mode:
        out = state_blocks + cfg_blocks
        # ★出す物が1つも無い形(select= これから書く行を選ぶ)では、
        #   症状の定型文も「示されている出力に基づいて」という指示文も**書かない**。
        #   見出しを消すだけでは足りず、散文に残ると
        #   **存在しない物を参照する文**になる(select の初出題で見出しだけ直し、
        #   散文側が残っていたのを 2026-08-11 に発見)。
        has_out = bool(out or state_other)
        scenario = (rnd.choice(LEAD_IN) + intro
                    + (vague if has_out else "")
                    + ("" if keep_ask or not has_out
                       else rnd.choice(DIRECTIVE))
                    + "".join(reqs))
        if shuffle_out:
            rnd.shuffle(out)
        parts = ["\n".join(head).rstrip(), "", "## シナリオ", "", scenario, ""]
        parts += ["\n".join(topo_rest).strip(), ""]
        # ★出す物が1つも無い形(select= これから書く行を選ぶ)では
        #   「## 出力」見出しを作らない。空見出しは道標になるうえ、
        #   症状の定型文が「示されている出力に基づいて」と**存在しない物を参照**する
        #   (BL-106 初出題2問目で発覚・AAA の「(該当する行はない)」と同型の欠陥)。
        if out or state_other:
            parts += ["## 出力", ""]
        # ★フェンスに入っていない状態ブロック(表など)も必ず載せる。
        #   ここを落とすと「情報は1ビットも減らさない」(BL-088 の不変条件)に反し、
        #   症状そのものが消えて解答不能になる(aaa の cause 形で発覚・2026-08-08)。
        if state_other:
            parts += state_other + [""]
        parts += ["\n".join(b) for b in out]
        parts += ["", "## 設問", "", ask, "", "## 選択肢",
                  "\n".join(get.get("選択肢", [])).strip(), ""]
        return "\n".join(parts)

    # 見出しは残すが、道標だけ抜く形
    if shuffle_out:
        rnd.shuffle(state_blocks)
    rebuilt = ["\n".join(head).rstrip(), "", "## トポロジ", "",
               rnd.choice(LEAD_IN) + intro, "",
               "\n".join(topo_rest).strip(), "",
               "## 要件", ""] + [f"{i}. {x}" for i, x in enumerate(reqs, 1)]
    # ★同上= 見せる観測が1つも無い形では「## 現在の状態」を作らない。
    #   症状の定型文も出さない(そもそも「壊れている」形ではない)。
    if state_other or state_blocks or cfg_blocks:
        lead = vague + ("" if keep_ask else rnd.choice(DIRECTIVE))
        # ★keep_ask 形(設問文が情報の担い手)では導入文が空になることがある。
        #   空行だけを置くと「何か抜けている」ように見えるので出さない。
        rebuilt += ["", "## 現在の状態", ""] + ([lead, ""] if lead.strip() else [])
    rebuilt += state_other + [""] if state_other else []
    rebuilt += ["\n".join(b) for b in state_blocks]
    if cfg_blocks:                      # ★空の見出しを残さない
        rebuilt += ["", "## 設定抜粋", ""] + ["\n".join(b) for b in cfg_blocks]
    rebuilt += ["", "## 設問", "", ask, "", "## 選択肢",
                "\n".join(get.get("選択肢", [])).strip(), ""]
    return "\n".join(rebuilt)


PBR_INTRO = (
    "コアのルータにおいて、ポリシー・ベース・ルーティングという手段によって、"
    "それぞれのサイトの LAN から、本社のデータ・センターのサービスのネットワークへの"
    "転送が、制御されています。コアは、サービスのネットワークへのルーティングの情報を"
    "保持しておらず、そして、ポリシーに一致したトラフィックのみが、ネクスト・ホップへ"
    "転送されます。")

URPF_INTRO = (
    "あなたの会社のエッジのルータは、2つのアップリンクによって、"
    "2つのサービス・プロバイダへ接続されている、というものです。"
    "顧客のネットワーク {a}.0/24 および {b}.0/24 は、"
    "それぞれのプロバイダを経由して、広告されています。")


def finalize_reqs(core, rnd):
    """要件リストの仕上げ: 不親切化 → 連番付与。"""
    return [f"{i}. {terse_jp(t, rnd)}" for i, t in enumerate(core, 1)]


# 要件の言い換えバリアント(意味は同一=正解一意性の装置は保つ)。exam では表現・並び・
# ダミー要件を seed で揺らし、「要件欄がいつも同じ」の暗記を封じる。{M}=seed metric。
REQ_VARIANTS = {
    "reach": [
        "すべてのルータのループバック・インターフェイス 0 (/32) が、"
        "すべてのドメインの間で、相互に到達可能であること。",
        "各サイトのネットワーク(ループバック 0)は、ドメインをまたいで、"
        "すべてのサイトから、到達されることができること。",
        "いずれのサイトからも、他のすべてのサイトのネットワークへの、"
        "IP リーチアビリティが、確保されていること。"],
    "seed": [
        "EIGRP へのルートの注入においては、redistribute のステートメントにおいて、"
        "シード・メトリック `{M}` が、直接に指定されなければなりません"
        "(default-metric による代替は、社内の標準の外にあるものです)。",
        "EIGRP へ再配送される際の初期のメトリックは `{M}` とし、そして、それぞれの "
        "redistribute のステートメントに、直接に記述されなければなりません"
        "(default-metric の使用は、認められていません)。",
        "シード・メトリック `{M}` は、redistribute のステートメントごとに、"
        "個別に指定されなければなりません"
        "(default-metric への集約は、監査に適合しません)。"],
    "seed_defmet": [
        "EIGRP へのルートの注入におけるシード・メトリックは、プロセスの配下の "
        "default-metric `{M}` によって、与えられなければなりません"
        "(redistribute のステートメントへの個別の指定は、社内の標準の外にあるものです)。",
        "EIGRP の初期のメトリックは、default-metric `{M}` へ集約されなければなりません"
        "(redistribute のステートメントごとの個別の指定は、監査に適合しません)。",
        "シード・メトリック `{M}` の付与は、default-metric の方式に統一されなければ"
        "なりません(redistribute のステートメントへの直接の記述は、認められていません)。"],
    "nofilter": [
        "再配送に対するフィルタ(route-map / distribute-list)の適用は、"
        "禁止されているところのものです。",
        "ルートの再配送に対して、フィルタ(route-map / distribute-list)が、"
        "適用されてはなりません。",
        "再配送される経路の、選択的な制限(route-map / distribute-list の適用)は、"
        "実施されてはなりません。"],
    "idmatch": [
        "redistribute によって参照されるところのプロセス ID / AS 番号は、"
        "その境界に実在する隣接のドメインのものと一致させられ、そして、"
        "実在しないプロセスへの参照が、残置されてはなりません。",
        "redistribute の参照先は、実在する隣接のプロセス/AS に限定され、"
        "無効な参照のステートメントが、コンフィギュレーションに残されてはなりません。",
        "存在しないプロセス/AS を参照するところの構成のステートメントが、"
        "残置されてはなりません(参照は、隣接のドメインの実際の ID に一致させます)。"],
}
REQ_DECOYS = [
    "スタティック・ルートおよび既定のルートによる迂回は、実施されてはなりません。",
    "ルーティング・プロトコルの種別およびプロセスの配置(ドメインの構成)は、"
    "変更されてはなりません。",
    "インタフェースの IP アドレッシングは、変更されてはなりません。",
    "管理のための構成(SSH / SNMP / NTP)に対して、変更が加えられてはなりません。",
    "本作業は、日中の時間帯において実施されるという理由により、"
    "対象外であるところのデバイスに対する構成の変更は、許可されていません。",
]


def chain_requirements(rnd, style="inline"):
    """exam 用: 言い換え抽選+ダミー1〜2+並びシャッフルの要件リスト(番号付き文字列)。
    style=defmet は seed metric の社内標準が「default-metric 集約」の世界(基準の可変)。"""
    seed_key = "seed_defmet" if style == "defmet" else "seed"
    reqs = [rnd.choice(REQ_VARIANTS[k]).replace("{M}", grf.EIGRP_METRIC)
            for k in ("reach", seed_key, "nofilter", "idmatch")]
    reqs += rnd.sample(REQ_DECOYS, rnd.choice([1, 2]))
    rnd.shuffle(reqs)
    return finalize_reqs(reqs, rnd)


def exam_symptom_chain(d, plan, sites):
    """--exam: 症状を拠点語彙で語る(プレフィックス・対象ルータを書かない)。"""
    f = d["faults"][0]
    if f["kind"] == "filter":
        sv = sites[f["victim"]]
        return (f"複数のサイトから、{sv}のサイトへ到達することが、できない、"
                f"ということが、報告されています。{sv}のサイトが関与しないところの"
                "サイトの間の通信は、正常である、とのことです。")
    sA, sB = sites[plan["symptom"]], sites[plan["contrast"]]
    others = [r for r in d["members"][f["into"]]
              if r not in (f["br"], plan["symptom"])]
    extra = (f"{sites[others[0]]}のサイトからも、同様の申告が、上げられています。"
             if others else "影響を受けている範囲の全体は、まだ把握されていません。")
    return (f"{sA}のサイトのユーザーが、{sB}のサイトへ到達することが、できない、"
            f"ということが、報告されています。{extra}")


def build_cause_choices(d, plan, rnd, decoy=None, pol=None):
    """原因特定形の選択肢(6択): 正因1 + 同ジャンル(再配送系)の偽原因2〜3 + 異ジャンル2〜3。
    4故障型は相互排他な主張なので、同ジャンル偽原因は config 精読でしか消せない
    (=「再配送の問題」と分かってからが本番)。decoy=赤ニシン RM 名(未適用)があれば
    「その RM が拒否している」偽原因も混ぜる。全て提示済み証拠から消去可能。"""
    f = d["faults"][0]
    m = d["m"]
    br, into = m[f["br"]], f["into"]
    tgt = d["doms"][into]
    tgt_p = f"router {'ospf' if tgt['type'] == 'ospf' else 'eigrp'} {tgt['id']}"
    tgt_word = ("OSPF" if tgt["type"] == "ospf" else "EIGRP")
    sym, con = m[plan["symptom"]], m[plan["contrast"]]
    # 同ジャンルの主張カタログ(4故障型=相互排他。正因はそのまま、他2つは偽原因に使う)
    claim = {
        "missing": f"{br} の {tgt_p} 配下に redistribute が設定されていない",
        "wrong_id": f"{br} の {tgt_p} 配下の redistribute が、実在しないプロセス/AS を"
                    "参照している",
        "no_seed": f"{br} の {tgt_p} への redistribute に seed metric が指定されていない",
        "filter": f"{br} の redistribute に適用された route-map が特定の拠点網を"
                  " deny している",
        "name_clash": f"{br} の route-map の match が、プレフィックスリストではなく、"
                      "同じ名前のアクセスリストを参照している",
    }
    defmet = bool(pol and pol.get("style") == "defmet" and tgt["type"] == "eigrp")
    if defmet:
        claim["no_seed"] = f"{br} の {tgt_p} に default-metric が設定されていない"
    refute = {
        "missing": "設定抜粋のとおり、当該境界の redistribute 文は存在する(欠落ではない)。",
        "wrong_id": ("redistribute 文自体が存在しないため誤参照の問題ではない。"
                     if f["kind"] == "missing" else
                     "参照 ID は隣接ドメインの実在プロセスと一致している。"),
        "no_seed": ("当該プロセスには default-metric が設定されている。" if defmet
                    else "当該 redistribute 行には seed metric が指定されている。"),
        "filter": "redistribute に route-map は適用されておらず、定義も存在しない。",
        "name_clash": "redistribute に適用された route-map の match は、"
                      "`prefix-list` を明示して参照しており、同名のアクセスリストも"
                      "存在しない。",
    }
    if f["kind"] == "name_clash":
        # この盤面では route-map は「適用されている・permit のみ」なので、
        # filter 主張の反証は「deny 節が無い」でなければならない。
        refute["filter"] = ("適用されている route-map は permit のみで構成されており、"
                            "特定の拠点網を名指しで deny する節は存在しない。")
    in_genre = {"missing": ["wrong_id", "filter"],
                "wrong_id": ["missing", "filter"],
                "no_seed": ["missing", "wrong_id"],
                "filter": ["missing", "wrong_id"],
                "name_clash": ["filter", "missing"]}[f["kind"]]
    pool = [
        (f"{sym} と隣接ルータの間で {tgt_word} のネイバー(隣接関係)が確立していない",
         f"{sym} の経路表に同一ドメインの内部経路(タイマー進行中)が載っており、"
         "隣接関係は確立している。"),
        (f"{sym} の {tgt_p} で、上流側インタフェースが passive-interface に"
         "設定されている",
         f"passive なら隣接自体が確立せず内部経路も学習できないが、{sym} の経路表には"
         "内部経路が存在する。"),
        (f"{sym} の {tgt_p} に Loopback0 の network 文が設定されていない",
         f"対向側 {con} の経路表には {sym} の拠点網が外部経路として載っており、"
         "広告は行われている(逆方向は健全)。"),
        (f"{br} と {sym} 側ドメインの間のリンクで MTU が一致していない",
         "経路表の経過タイマーが安定して進行しており、フラップの形跡がない。"),
    ]
    c = [(claim[f["kind"]], True, "")]
    c += [(claim[k], False, refute[k]) for k in in_genre]
    n_pool = 3
    if decoy and f["kind"] not in ("filter", "name_clash"):
        c.append((f"{br} の route-map {decoy} が対象の経路を拒否している", False,
                  f"route-map {decoy} は定義されているだけで、どの redistribute にも"
                  "適用されていない(実効なし)。"))
        n_pool = 2
    c += [(t, False, why) for t, why in rnd.sample(pool, n_pool)]
    order = list(range(len(c)))
    rnd.shuffle(order)
    return [c[i] for i in order]


def question_md(d, plan, choices, collected, stamp, sites=None, blind=False,
                form="fix", reqs=None, style="prose"):
    f = d["faults"][0]
    m = d["m"]
    dom_words = " / ".join(grf._dom_label(x) for x in d["doms"])
    if sites:
        symptom = exam_symptom_chain(d, plan, sites)
    elif f["kind"] == "filter":
        symptom = (f"サーバ {d['lo'][f['victim']]} への到達性が一部の拠点で失われている"
                   "と報告されています。他の宛先への到達性は正常です。")
    else:
        symptom = SYMPTOM_TEXT[f["kind"]]
    # 現在の状態(show 抜粋) / 設定抜粋 の描画
    state, cfg = [], []
    for chk in plan["checks"]:
        body = collected.get((chk["node"], chk["command"]), "(未収集)")
        if chk["command"].startswith("show ip route"):
            body = _trim_route_table(body)
        block = f"```\n{chk['node']}# {chk['command']}\n{body.strip()}\n```"
        if chk["command"].startswith("show running-config"):
            cfg.append(block)
        else:
            state.append(block)
    if form == "cause":
        q = ("この事象の原因である可能性が、最も高いものは、どれですか。"
             "(1つを選択してください)")
    elif style == "cli":
        q = ("示されているところのすべての要件が満たされることを確実にするために、"
             "適用されなければならない構成は、どれですか。(1つを選択してください)")
    else:
        q = ("この問題を解決し、そして、示されているところのすべての要件が"
             "満たされることを確実にするために、必要とされる手順は、どれですか。"
             "(1つを選択してください)")
    opts = render_options(choices, style)
    T = cisco_terms(random.Random(zlib.crc32(stamp.encode()) & 0xFFFF))
    if blind:
        intro = ("あなたの会社のネットワークは、複数のルーティング・ドメインが、"
                 "境界のルータによって接続され、\nそして、相互の再配送という手段によって、"
                 f"すべての{T['site']}の{T['reach']}が提供されている、というものです。\n"
                 f"ルーティングの設計の詳細は、示されているところの{T['config']}から、"
                 "読み取られることが、期待されています。")
    else:
        intro = (f"あなたの会社のネットワークは、{d['K']} つのルーティング・ドメイン"
                 f"({dom_words})が、境界のルータによって接続され、\n"
                 f"そして、相互の再配送という手段によって、すべての{T['site']}の"
                 f"{T['reach']}が提供されている、というものです。")
    if sites:
        intro += (f"\n各{T['site']}のルータと、{T['site']}の{T['network']}との対応は、"
                  f"下記の表に示されているとおりです({T['site']}の{T['network']}の代表は、"
                  "当該ルータのループバック 0 です)。")
    if reqs is None:
        reqs = [
            "1. 全ルータの Loopback0 (/32) が、すべてのドメイン間で相互に到達可能であること。",
            f"2. EIGRP への経路注入は、redistribute 文で seed metric `{grf.EIGRP_METRIC}` "
            "を直接指定すること(default-metric による代替は社内標準外)。",
            "3. 再配送に対するフィルタ(route-map / distribute-list)の適用は禁止されていること。",
            "4. redistribute が参照するプロセス ID / AS 番号は、その境界に実在する隣接ドメインの"
            "ものと一致させ、実在しないプロセスへの参照を残置しないこと。"]
    return f"""# 問題 {stamp} : ルーティング到達性の分析

{FIXED_NOTE}

## トポロジ

{terse_jp(intro)}

{messy_mermaid(mermaid(d, sites, blind))}

{topo_tables(d, sites, blind)}

## 要件

{chr(10).join(reqs)}

## 現在の状態

{symptom}これは、意図された動作ではありません。示されているところの出力を、参照してください。

{chr(10).join(state)}

## 設定抜粋

{chr(10).join(cfg)}

## 設問

{q}

## 選択肢

{opts}
"""


def answer_md(d, plan, choices, stamp, master_seed, subseed, kind, prob_id,
              herr=None, pol=None):
    f = d["faults"][0]
    m = d["m"]
    letters = [chr(65 + i) for i in range(len(choices))]
    correct = [l for l, c in zip(letters, choices) if c[1]][0]
    tgt = d["doms"][f["into"]]
    parent = f"router {'ospf' if tgt['type'] == 'ospf' else 'eigrp'} {tgt['id']}"
    kind_note = {
        "missing": "一方向の redistribute が丸ごと欠落(片側ドメインが対岸を全喪失)",
        "no_seed": "OSPF→EIGRP 注入の metric 欠落(∞メトリックで不広告。config は存在)",
        "filter": "redistribute に route-map が付き特定 Loopback だけ deny(部分喪失)",
        "wrong_id": "redistribute の参照プロセス/AS が誤り(config は一見完備・無言で経路ゼロ)",
        "name_clash": "route-map の match が同名の ACL に束縛され(prefix-list は"
                      "参照されず)、ACL の 1 本以外が暗黙 deny で全喪失",
    }[kind]
    wrongs = "\n".join(f"- **{l}**: {'(正解)' if c[1] else c[2]}"
                        for l, c in zip(letters, choices))
    victim = (f"\n- フィルタ被害者: {m[f['victim']]} ({d['lo'][f['victim']]}/32)"
              if kind == "filter" else "")
    if kind == "name_clash":
        victim = (f"\n- 生き残る 1 本(ACL SVC の permit): {m[f['keeper']]} "
                  f"({d['lo'][f['keeper']]}/32)。決め手は "
                  "`show route-map` の `ip address (access-lists): SVC` の行"
                  "(prefix-list を参照していれば `(prefix-lists)` と表示される)")
    if herr:
        victim += ("\n- 赤ニシン: " + "・".join(sorted(herr))
                   + " に未適用の route-map/prefix-list/ACL と無害な適用行"
                   "(passive-interface Lo0 等)を混入(実害なし)")
    if pol:
        victim += (f"\n- 適用基準(可変): seed metric=`{pol['metric']}` / 付与方式="
                   f"{'default-metric 集約' if pol['style'] == 'defmet' else 'redistribute 文へ直接指定'}")
    fp = "D EX (external, AD 170)" if tgt["type"] == "eigrp" else "O E2"
    return f"""# 解答 {stamp}

## 正解

**{correct}**

## 注入した故障

- 種別: `{kind}` — {kind_note}
- 対象: {m[f['br']]} の {parent} への注入方向({grf._dom_label(d['doms'][f['src']])} 出自){victim}
- 生成: `gen_paper_mcq.py --seed {master_seed}`(sub-seed {subseed} / 展開パック {prob_id}・撤収済)

## 各選択肢の判定

{wrongs}

## 検証コマンドと期待される出力

- `show ip protocols`({m[f['br']]}): 対象プロセスの Redistributing 節に出自プロトコルが
  正しい ID・(EIGRP なら) metric 付きで載ること。
- `show ip route`(症状側 {m[plan['symptom']]}): 対岸 Loopback 群が `{fp}` として
  現れること。是正前は当該経路が不在(対比側 {m[plan['contrast']]} には最初からある)。
- 是正後に反映が遅い場合は境界ルータで `clear ip route *`。

## ENARSI ブループリント

- 1.0 Layer 3 Technologies — Troubleshoot redistribution (OSPF/EIGRP 間の相互再配送)
- 同 — Troubleshoot route filtering / seed metric・administrative distance の基本動作

## 教育核心

再配送の故障は「無い」「参照が違う」「seed が無い」「絞りすぎ」の4型がほとんど。
config の見た目の完備と実効(show ip route / show ip protocols の Redistributing 節)を
突き合わせるのが切り分けの型(紙面でも同じ)。
"""


# --------------------------------------------------------------------------
# shape=ring — 再配送ループ(gen_redist_arena 流用・BL-080 Step2)
# --------------------------------------------------------------------------
def write_pack_ring(repo, prob_id, d, subseed, extra=None):
    m = d["m"]
    pdir = f"{repo}/problems/{prob_id}"
    os.makedirs(f"{pdir}/initial", exist_ok=True)
    problem = {"id": prob_id,
               "title": f"机上問題スナップショット(使い捨て) seed={subseed}",
               "exam": "ENARSI", "topics": ["generated", "paper-mcq"],
               "difficulty": 5, "topology": "generated", "access": "ssh",
               "target_nodes": sorted(m.values()), "points": 100,
               "lab": {"links": [{"a": m[x], "a_if": sa, "b": m[y], "b_if": sb}
                                 for x, sa, y, sb, _ in gra.links_of(d)]}}
    with open(f"{pdir}/problem.yml", "w", encoding="utf-8") as fh:
        fh.write("# 自動生成 (gen_paper_mcq.py) 机上問題用・撤収後に削除される\n")
        yaml.safe_dump(problem, fh, sort_keys=False, allow_unicode=True)
    for r in d["roles"]:
        body = "\n".join(gra.render_node(d, r))
        if extra and m[r] in extra:
            body += "\n" + "\n".join(extra[m[r]])
        with open(f"{pdir}/initial/{m[r]}.cfg.j2", "w", encoding="utf-8") as fh:
            fh.write(body + "\n")
    return pdir


def _ring_protos(d, r):
    return {"RE": f"BGP AS {d['bgp_as']}",
            "RC": "BGP / EIGRP / OSPF",
            "RA": f"EIGRP AS {d['eigrp_as']} / OSPF {d['ospf_pid']}",
            }.get(r, f"OSPF {d['ospf_pid']}")


def _ring_lo(d, r):
    return (f"{d['p_net']}.1/24 (`{d['p_net']}.0/24` を広告)"
            if r == "RE" else f"{d['lo'][r]}/32")


def mermaid_ring(d, sites=None, blind=False):
    m = d["m"]
    ospf_lbl = f"OSPF {d['ospf_pid']}"
    dom = {"ec": f"iBGP AS {d['bgp_as']}", "ca": f"EIGRP AS {d['eigrp_as']}"}
    lines = ["```mermaid", f"graph {d.get('_mmdir', 'LR')}"]
    for r in sorted(d["roles"], key=lambda x: m[x]):
        site = ""
        if sites:
            site = f"{sites[r]}{'(本社)' if r == 'RE' else ''}<br/>"
        protos = "" if blind else f"<br/>{_ring_protos(d, r)}"
        lines.append((f'  {m[r]}["{site}{m[r]}<br/>Lo0: {_ring_lo(d, r)}'
                      f'{protos}"]').replace("`", ""))
    for a, sa, b, sb, s in gra.links_of(d):
        label = f"{d['seg'][s]}.0/30<br/>{m[a]}:E0/{sa}=.1 {m[b]}:E0/{sb}=.2"
        if not blind:
            label += f"<br/>{dom.get(s, ospf_lbl)}"
        lines.append(f'  {m[a]} ---|"{label}"| {m[b]}')
    lines.append("```")
    return "\n".join(lines)


def topo_tables_ring(d, sites=None, blind=False):
    m = d["m"]
    ospf_lbl = f"OSPF {d['ospf_pid']} area 0"
    dom = {"ec": f"iBGP AS {d['bgp_as']}", "ca": f"EIGRP AS {d['eigrp_as']}"}
    rows = []
    for r in d["roles"]:
        pre = ""
        if sites:
            pre = f"| {sites[r]}{'(本社)' if r == 'RE' else ''} "
        protos = "" if blind else f" {_ring_protos(d, r)} |"
        rows.append(f"{pre}| {m[r]} |{protos} {_ring_lo(d, r)} |")
    edges = []
    for a, sa, b, sb, s in gra.links_of(d):
        dom_txt = "" if blind else f"{dom.get(s, ospf_lbl)} / "
        edges.append(f"  {m[a]}:E0/{sa}(.1) ── {m[b]}:E0/{sb}(.2)   "
                     f"{dom_txt}{d['seg'][s]}.0/30")
    if sites and blind:
        head = ("| 拠点 | ルータ | 拠点網 / 広告網 |\n"
                "|------|--------|------------------|\n")
    elif sites:
        head = ("| 拠点 | ルータ | 参加プロトコル | 拠点網 / 広告網 |\n"
                "|------|--------|----------------|------------------|\n")
    else:
        head = ("| ルータ | 参加プロトコル | Loopback0 / 広告網 |\n"
                "|--------|----------------|--------------------|\n")
    return (head + "\n".join(sorted(rows))
            + "\n\nリンク一覧:\n```\n"
            + "\n".join(edges) + "\n```")


def evidence_plan_ring(d, rnd, exam=False):
    """ループ問の証拠セット: リング3点の経路詳細＋RC の BGP 表＋traceroute＋設定4枚。
    exam=True は証拠ダイエット: targeted 詳細ビュー3枚をやめ、RC の full 経路表1枚に
    (被害プレフィクスの行を自分で拾わせる)。"""
    m, p = d["m"], d["p_net"]
    if exam:
        checks = [{"node": m["RC"], "command": "show ip route"}]
        for cmd in ("show route-map", "show ip prefix-list", "show access-lists"):
            checks.append({"node": m["RC"], "command": cmd, "optional": True})
    else:
        checks = [{"node": m[r], "command": f"show ip route {p}.0"}
                  for r in ("RC", "RA", "RB")]
    checks.append({"node": m["RC"], "command": "show ip bgp"})
    # ★BL-118: 実効 AD の読取り素材。adworld の有無に関わらず常時提示する
    #   (この行の有無で「AD がいじられている世界か」を割らせないため)。
    checks.append({"node": m["RC"],
                   "command": "show ip protocols | include Routing Protocol|Distance"})
    noise = [r for r in d["roles"] if r.startswith("NO")]
    tracer = rnd.choice(noise) if noise else "RB"
    checks.append({"node": m[tracer],
                   "command": f"traceroute {p}.1 probe 1 timeout 1 ttl 1 8",
                   "optional": True})   # 症状の生映像(取れなければ黙って落とす)
    for r in ("RC", "RA", "RB", "RE"):
        checks.append({"node": m[r], "command": "show running-config | section router"})
    return {"tracer": tracer, "checks": checks}


def ring_ad_remnant(d):
    """BL-118 P1a: AD操作世界の残骸(前任者の distance 設定)。adworld=none は None。
    ★成立条件= どの世界でも「RC の勝者(戻り外部経路)が変わらない」こと。ring は
    生成時に実機へ展開して証拠を収集するため、ループが定常であり続ける残骸=
    値・場所・対象プロトコルのいずれかが誤っていて「効いていない」ものに限る。
    (「正しい値の残骸+clear 忘れ」の世界は day0 適用=起動時から有効になるため
    実機では作れない。紙面合成 shape に移植する時の候補として設計メモに記録。)"""
    w = d.get("adworld", "none")
    if w == "none":
        return None
    inj_e = d["ring"] == "inject_eigrp"
    return_ad = 110 if inj_e else 170
    off, m = d["ad_off"], d["m"]
    if w == "stale_value":
        # RC 自身の distance bgp だが、内部距離が戻り AD に届いていない(惜しい値)。
        # return_ad < val < 200 なので iBGP は依然として負ける=ループ不変。
        val = return_ad + off
        return {"role": "RC", "node": m["RC"], "val": val,
                "parent": f"router bgp {d['bgp_as']}",
                "line": f"distance bgp 20 {val} {val}"}
    if w == "stale_target":
        # 戻りドメインの中継ルータに「値は効きそうな」distance(場所が誤り)。
        # そのルータは当該網を単一情報源からしか学習しない=完全 no-op。
        val = 200 + off
        if inj_e:
            return {"role": "RB", "node": m["RB"], "val": val,
                    "parent": f"router ospf {d['ospf_pid']}",
                    "line": f"distance ospf external {val}"}
        return {"role": "RA", "node": m["RA"], "val": val,
                "parent": f"router eigrp {d['eigrp_as']}",
                "line": f"distance eigrp 90 {val}"}
    # stale_proto: RC 自身だが、対象が注入側プロトコル(戻り側でない)= no-op。
    val = 200 + off
    if inj_e:
        return {"role": "RC", "node": m["RC"], "val": val,
                "parent": f"router eigrp {d['eigrp_as']}",
                "line": f"distance eigrp 90 {val}"}
    return {"role": "RC", "node": m["RC"], "val": val,
            "parent": f"router ospf {d['ospf_pid']}",
            "line": f"distance ospf external {val}"}


def build_choices_ring(d, rnd, exam=False):
    """ループ問の選択肢(method=正解法)。exam=True は6択。"""
    m, p = d["m"], d["p_net"]
    rc, ra, rb = m["RC"], m["RA"], m["RB"]
    bas, eas, pid = d["bgp_as"], d["eigrp_as"], d["ospf_pid"]
    inj_e = d["ring"] == "inject_eigrp"
    return_ad = 110 if inj_e else 170
    # RC から見た「戻り経路の IGP」と「BGP を注入している IGP」
    ret_p = f"router ospf {pid}" if inj_e else f"router eigrp {eas}"
    inj_p = f"router eigrp {eas}" if inj_e else f"router ospf {pid}"
    # RA の再注入(出自が一周する箇所)。tag 解でここに match tag deny を置く
    ra_p = ret_p
    ra_line = (f"redistribute eigrp {eas}" if inj_e else f"redistribute ospf {pid}")
    dist_line = f"distance bgp 20 {return_ad - 5} {return_ad - 5}"
    dist_choice = (f"{rc} の router bgp {bas} 配下に「{dist_line}」を設定し、"
                   "clear ip route * を実行する")
    cli = {
        "dist": [f"router bgp {bas}", f" {dist_line}", "end", "clear ip route *"],
        "filt": [f"ip prefix-list PL-BLOCK seq 5 deny {p}.0/24",
                 "ip prefix-list PL-BLOCK seq 10 permit 0.0.0.0/0 le 32",
                 ret_p, " distribute-list prefix PL-BLOCK in"],
        "wrong_tgt": ([f"router ospf {pid}", f" distance ospf external {return_ad + 95}"]
                      if inj_e else
                      [f"router eigrp {eas}", f" distance eigrp 90 {return_ad + 35}"]),
        "no_ri": [f"router bgp {bas}", " no bgp redistribute-internal"],
        "clear": ["clear ip bgp *", "clear ip route *"],
        "rm_inj": [f"ip prefix-list PL-X seq 5 deny {p}.0/24",
                   "ip prefix-list PL-X seq 10 permit 0.0.0.0/0 le 32",
                   "route-map RM-INJ permit 10",
                   " match ip address prefix-list PL-X",
                   inj_p, f" redistribute bgp {bas} route-map RM-INJ"],
        "rm_ra": ["! " + ra + " 側で両方向の redistribute に deny route-map を適用",
                  "route-map RM-BLK deny 10",
                  f" match ip address prefix-list PL-BLK",
                  "route-map RM-BLK permit 20"],
        "tag": [f"! {rc}", "route-map RM-ORIGIN permit 10",
                f" set tag {bas}",
                inj_p, f" redistribute bgp {bas} route-map RM-ORIGIN",
                f"! {ra}", "route-map RM-NOBACK deny 10",
                f" match tag {bas}",
                "route-map RM-NOBACK permit 20",
                ra_p, f" {ra_line} route-map RM-NOBACK"],
    }
    filt_choice = (f"{rc} で `{p}.0/24` のみ deny(他は permit)の prefix-list PL-BLOCK "
                   f"を作成し、{ret_p} 配下に「distribute-list prefix PL-BLOCK in」を適用する")
    # 対象違い: 戻り経路側ドメインの別ルータで AD を操作(RC の経路選択は変わらない)
    if inj_e:
        wrong_tgt = (f"{rb} の router ospf {pid} 配下に「distance ospf external "
                     f"{return_ad + 95}」を設定する")
        wrong_tgt_why = (f"{rb} 自身の RIB の選好が変わるだけで、ループの分岐点である "
                         f"{rc} の経路選択(iBGP か戻り外部経路か)には影響しない。")
    else:
        wrong_tgt = (f"{ra} の router eigrp {eas} 配下に「distance eigrp 90 "
                     f"{return_ad + 35}」を設定する")
        wrong_tgt_why = (f"{ra} は当該外部経路の広告側で、自身の RIB 選好を変えても"
                         f"ループの分岐点である {rc} の経路選択には影響しない。")
    no_ri = (f"{rc} の router bgp {bas} 配下から「bgp redistribute-internal」を削除する",
             "iBGP 学習経路の IGP への注入が止まりループは解消するが、IGP 側の全ルータが "
             f"`{p}.0/24` への経路を失い、要件「全拠点からの到達性」を満たさない。")
    clear_only = (f"{rc} で「clear ip bgp *」および「clear ip route *」を実行する",
                  "定常ループは経路の構造(戻り外部経路の AD が iBGP に勝つ)に起因するため、"
                  "再収束後も同一の状態に戻る。一時対処にもならない。")
    rm_inj = (f"{rc} の {inj_p} 配下の「redistribute bgp {bas} ...」に "
              f"`{p}.0/24` を deny する route-map を適用する")
    rm_inj_why = ("BGP から IGP への注入そのものを止めるため、IGP 側の全ルータが "
                  f"`{p}.0/24` への経路を失い、要件「全拠点からの到達性」を満たさない(戻りの遮断と"
                  "注入の遮断の混同)。")
    rm_ra = (f"{ra} の相互再配送(redistribute)の両方向に `{p}.0/24` を deny する "
             "route-map を適用する")
    rm_ra_why = (f"出自の一周は止まるが、{ra} の先のドメインの各ルータが "
                 f"`{p}.0/24` への経路を失い、要件「全拠点からの到達性」を満たさない。")
    tag_choice = (f"{rc} の {inj_p} 配下の redistribute に「set tag {bas}」を付与する "
                  f"route-map を適用し、{ra} の {ra_p} 配下の再配送に「match tag {bas}」を "
                  "deny する route-map を適用する")
    tag_why = ("出自のタグは付くが、一周した経路を落とす側の deny が無いため、"
               "戻り外部経路はそのまま学習され、ループは解消しない。")
    # ★BL-122: 方向反転の錯乱肢(set と deny の場所を入れ替えた「逆向きの対」)。
    #   印が付くのは一周の**後**で、deny の適用先(BGP→IGP の注入)を戻り経路は
    #   通らないため、決定的に無効=正解と鏡像の見た目だが機構が破綻している。
    tag_rev = (f"{ra} の {ra_p} 配下の再配送に「set tag {bas}」を付与する "
               f"route-map を適用し、{rc} の {inj_p} 配下の redistribute に"
               f"「match tag {bas}」を deny する route-map を適用する")
    tag_rev_why = (f"守る向きが逆。タグが付くのは {ra} で出自が一周した後であり、"
                   f"{rc} の deny の適用先(BGP から IGP への注入)を戻り経路は"
                   f"通らない。{rc} の RIB では戻り外部経路(AD {return_ad})が "
                   "iBGP に勝ったまま残り、ループは解消しない。")
    cli["tag_rev"] = [f"! {ra}", "route-map RM-MARK permit 10", f" set tag {bas}",
                      ra_p, f" {ra_line} route-map RM-MARK",
                      f"! {rc}", "route-map RM-DROP deny 10",
                      f" match tag {bas}", "route-map RM-DROP permit 20",
                      inj_p, f" redistribute bgp {bas} route-map RM-DROP"]
    ad = ring_ad_remnant(d)
    if d["method"] == "distance" and ad:
        # ★BL-118 P1a: AD操作世界の fix 形。残骸の「読解」が選択肢の主戦場になる。
        w, val, ad_node = d["adworld"], ad["val"], ad["node"]
        if w == "stale_value":
            dist_fix = (f"{rc} の router bgp {bas} 配下の残存する distance bgp を"
                        f"「{dist_line}」へ修正し、clear ip route * を実行する")
            del_dist = (f"{rc} の router bgp {bas} 配下から残存する distance bgp を"
                        "削除し、clear ip route * を実行する", False,
                        f"削除すると iBGP の管理距離は既定の 200 に戻り、戻り経路"
                        f"({return_ad}) にさらに大きく負ける。値が不足しているのであって、"
                        "設定の存在が原因ではない。",
                        [f"router bgp {bas}", " no distance bgp", "end",
                         "clear ip route *"])
            c = [(dist_fix, True, "", cli["dist"]), del_dist,
                 (clear_only[0], False,
                  f"反映待ちではない。設定されている内部距離({val})は戻り経路の"
                  f"管理距離({return_ad})より依然として大きく、再計算しても勝者は"
                  "変わらない。", cli["clear"]),
                 (wrong_tgt, False, wrong_tgt_why, cli["wrong_tgt"])]
            if exam:
                c += [(no_ri[0], False, no_ri[1], cli["no_ri"]),
                      (rm_inj, False, rm_inj_why, cli["rm_inj"])]
        elif w == "stale_target":
            retgt = (f"{ad_node} の {ad['parent']} 配下の残存する distance の値を "
                     f"{val + 20} へ引き上げる", False,
                     "distance は設定したルータ自身の経路選択にのみ作用する。値を"
                     f"変えても、ループの分岐点である {rc} の比較(戻り {return_ad} 対 "
                     "iBGP 200)は変わらない。",
                     [ad["parent"], f" {ad['line'].rsplit(' ', 1)[0]} {val + 20}"])
            clear_t = (f"{ad_node} で clear ip route * を実行する", False,
                       f"反映待ちではない。{ad_node} の distance は {rc} の経路選択に"
                       "作用しないため、どの時点で再計算しても事象は解消しない。",
                       ["clear ip route *"])
            c = [(dist_choice, True, "", cli["dist"]), retgt, clear_t,
                 (no_ri[0], False, no_ri[1], cli["no_ri"])]
            if exam:
                c += [(rm_inj, False, rm_inj_why, cli["rm_inj"]),
                      (clear_only[0], False, clear_only[1], cli["clear"])]
        else:  # stale_proto
            wrongp = "EIGRP" if inj_e else "OSPF"
            retp_word = "OSPF" if inj_e else "EIGRP"
            raisep = (f"{rc} の {ad['parent']} 配下の残存する distance の値をさらに"
                      "引き上げ、clear ip route * を実行する", False,
                      f"残存する distance が対象とするのは {wrongp} の外部経路であり、"
                      f"戻り経路は {retp_word} の外部経路(管理距離 {return_ad})として"
                      "学習されている。対象が誤っている以上、値を変えても勝者は"
                      "変わらない。",
                      [ad["parent"], f" {ad['line'].rsplit(' ', 1)[0]} {val + 20}",
                       "end", "clear ip route *"])
            c = [(dist_choice, True, "", cli["dist"]), raisep,
                 (clear_only[0], False, clear_only[1], cli["clear"]),
                 (wrong_tgt, False, wrong_tgt_why, cli["wrong_tgt"])]
            if exam:
                c += [(no_ri[0], False, no_ri[1], cli["no_ri"]),
                      (rm_inj, False, rm_inj_why, cli["rm_inj"])]
    elif d["method"] == "distance":
        c = [(dist_choice, True, "", cli["dist"]),
             (wrong_tgt, False, wrong_tgt_why, cli["wrong_tgt"]),
             (no_ri[0], False, no_ri[1], cli["no_ri"]),
             (clear_only[0], False, clear_only[1], cli["clear"])]
        if exam:
            c += [(rm_inj, False, rm_inj_why, cli["rm_inj"]),
                  (rm_ra, False, rm_ra_why, cli["rm_ra"])]
    elif d["method"] == "tag":   # 監査で distance 禁止 かつ プレフィクス個別列挙も禁止
        c = [(tag_choice, True, "", cli["tag"]),
             (tag_rev, False, tag_rev_why, cli["tag_rev"]),   # ★BL-122 方向反転
             (filt_choice, False,
              "到達性・ループとも解消する(症状は直る)が、被害プレフィックスを個別に"
              "列挙する形であり、要件「遮断は経路の出自に基づくこと"
              "(プレフィックスの列挙による指定は不可)」を満たさない。", cli["filt"]),
             (dist_choice, False,
              "到達性・ループとも解消する(症状は直る)が、監査要件"
              "「管理距離(distance)の変更禁止」に違反する。", cli["dist"]),
             (rm_ra, False, rm_ra_why, cli["rm_ra"])]
        if exam:
            c += [(f"{rc} の {inj_p} 配下の redistribute に「set tag {bas}」を付与する "
                   "route-map を適用する", False, tag_why,
                   [f"route-map RM-ORIGIN permit 10", f" set tag {bas}",
                    inj_p, f" redistribute bgp {bas} route-map RM-ORIGIN"]),
                  (no_ri[0], False, no_ri[1], cli["no_ri"])]
    else:  # filter(監査で distance 禁止)
        c = [(filt_choice, True, "", cli["filt"]),
             (dist_choice, False,
              "到達性・ループとも解消する(症状は直る)が、監査要件"
              "「管理距離(distance)の変更禁止」に違反する。", cli["dist"]),
             (rm_inj, False, rm_inj_why, cli["rm_inj"]),
             (rm_ra, False, rm_ra_why, cli["rm_ra"])]
        if exam:
            c += [(no_ri[0], False, no_ri[1], cli["no_ri"]),
                  (clear_only[0], False, clear_only[1], cli["clear"])]
    order = list(range(len(c)))
    rnd.shuffle(order)
    return [c[i] for i in order]


def build_cause_choices_ring(d, rnd, exam=False):
    """ring の原因特定形(BL-086②③)。正因1 + 偽原因。
    ★偽原因には「そもそもループではない」機構(等コスト分散・遠回り)と、
    「結果を原因と取り違える」もの(RIB-failure)を必ず含める。
    ring の fix 形は traceroute の周回を見た時点で「ループだ」と即断できてしまうため、
    cause 形ではその即断を潰す(= traceroute だけでは肢を絞れない)。"""
    m, p = d["m"], d["p_net"]
    rc, ra, rb, re_n = m["RC"], m["RA"], m["RB"], m["RE"]
    inj_e = d["ring"] == "inject_eigrp"
    return_ad = 110 if inj_e else 170
    ext_word = "OSPF の外部経路" if inj_e else "EIGRP の外部経路"
    inj_word = "EIGRP" if inj_e else "OSPF"
    # ★正解肢だけ長く具体的にしない(数値・因果を書くと形で割れる)。
    #   他肢と同じ粒度の「観測された状態の言明」に揃える。
    correct = (f"{rc} が、一周して戻ってきた外部経路を iBGP の経路より優先して"
               "採用している", True, "")
    pool = [
        (f"{ra} と {rb} の間で等コストの複数経路が成立し、パケットが分散されている",
         False,
         "等コスト分散であれば宛先には到達する。示された traceroute は同一のホップ列を"
         "反復しており、分散ではなく周回である。"),
        (f"{rc} の BGP テーブルにおいて当該経路が RIB-failure となり、"
         "ベストパスが選出できていない",
         False,
         "`r>` の `>` はベストパス選出済みを示し、RIB-failure は選出後に RIB へ"
         "載せられなかったという表示。これは原因ではなく、原因(他プロトコルが RIB を"
         "占有していること)の結果である。"),
        (f"{re_n} からの広告が {rc} に到達していない",
         False,
         f"{rc} の BGP テーブルに当該プレフィックスが存在する(広告は届いている)。"),
        (f"BGP から {inj_word} への再配送に seed metric が指定されておらず、"
         "経路が広告されていない",
         False,
         "IGP 側の各ルータは当該プレフィックスを学習している(経路表に存在する)。"
         "広告そのものは成立している。"),
        (f"{ra} の相互再配送において経路が収束せず、振動している",
         False,
         "経路表の経過時間は単調に進行しており、再学習(タイマーのリセット)の痕跡がない。"
         "定常状態のループである。"),
        (f"当該プレフィックスの next-hop が最適でなく、遠回りの経路が選択されている",
         False,
         "遠回りであっても宛先には到達する。到達していない以上、"
         "経路の優劣ではなく転送の周回が生じている。"),
        (f"{rc} において当該プレフィックスの外部経路タイプが E2 であり、"
         "内部コストが加算されていない",
         False,
         "外部経路タイプは同一プロトコル内の優劣に影響するに過ぎず、"
         "iBGP と IGP 外部経路の比較は管理距離で決まる。"),
    ]
    # ★BL-118 P1a: AD操作世界では「残骸こそが原因」と誤認させる肢を必ず混ぜる。
    #   真の機構(既定でも AD で負けている)は残骸より前から成立しており、
    #   残骸は効いていない=事象の原因ではない。値・場所・対象の読解で落とす。
    must = [correct]
    ad = ring_ad_remnant(d)
    if ad:
        w, val = d["adworld"], ad["val"]
        if w == "stale_value":
            must.append((
                f"{rc} に設定されている distance が iBGP の管理距離を引き上げており、"
                "そのために戻ってきた外部経路が優先されている", False,
                f"当該の distance は内部距離を既定の 200 から {val} へ「引き下げる」"
                f"方向の設定である。既定の 200 のままでも戻り経路({return_ad})には"
                "負けており、この設定は事象の原因ではない(値が不足しているだけの"
                "是正の残骸である)。"))
        elif w == "stale_target":
            must.append((
                f"{ad['node']} に設定されている distance によって {ad['node']} の"
                "転送先が変更され、周回が生じている", False,
                f"{ad['node']} は当該網を単一の情報源からのみ学習しており、管理距離は"
                "複数の情報源の優劣が存在して初めて作用する。転送先は変わっておらず、"
                f"周回の分岐点は {rc} である。"))
        else:  # stale_proto
            inj_word2 = "EIGRP" if inj_e else "OSPF"
            ret_word2 = "OSPF" if inj_e else "EIGRP"
            must.append((
                f"{rc} に設定されている distance が {inj_word2} の外部経路の管理距離を"
                f"{val} へ引き上げたことにより、経路が {ret_word2} 側へ迂回し、"
                "周回が生じている", False,
                f"{rc} が戻り経路として学習しているのは {ret_word2} の外部経路であり、"
                f"その管理距離は既定({return_ad})のまま iBGP(200) に勝っている。"
                "当該の distance の有無はこの比較に関与していない。"))
    rnd.shuffle(pool)
    c = must + pool[:((6 if exam else 4) - len(must))]
    order = list(range(len(c)))
    rnd.shuffle(order)
    return [c[i] for i in order]


def build_select2_ring(d, rnd):
    """BL-120 #8 複数選択(kind=tag 限定・exam 専用・6択で正解2)。
    タグ解は本質的に「注入側の set tag」+「一周箇所の match tag deny」の
    2アクションなので、Choose two が最も自然に成立する。"""
    m, p = d["m"], d["p_net"]
    rc, ra, rb = m["RC"], m["RA"], m["RB"]
    bas, eas, pid = d["bgp_as"], d["eigrp_as"], d["ospf_pid"]
    inj_e = d["ring"] == "inject_eigrp"
    return_ad = 110 if inj_e else 170
    ret_p = f"router ospf {pid}" if inj_e else f"router eigrp {eas}"
    inj_p = f"router eigrp {eas}" if inj_e else f"router ospf {pid}"
    ra_line = (f"redistribute eigrp {eas}" if inj_e
               else f"redistribute ospf {pid}")
    dist_line = f"distance bgp 20 {return_ad - 5} {return_ad - 5}"
    c = [
        (f"{rc} の {inj_p} 配下の redistribute bgp {bas} に、「set tag {bas}」を"
         "行う route-map を適用する", True, "",
         ["route-map RM-ORIGIN permit 10", f" set tag {bas}",
          inj_p, f" redistribute bgp {bas} route-map RM-ORIGIN"]),
        (f"{ra} の {ret_p} 配下の {ra_line} に、「match tag {bas}」を deny する"
         " route-map を適用する", True, "",
         ["route-map RM-NOBACK deny 10", f" match tag {bas}",
          "route-map RM-NOBACK permit 20",
          ret_p, f" {ra_line} route-map RM-NOBACK"]),
        (f"{rc} で `{p}.0/24` のみ deny の prefix-list を作成し、{ret_p} 配下に"
         "「distribute-list prefix in」を適用する", False,
         "到達性・ループとも解消する(症状は直る)が、被害プレフィックスを個別に"
         "列挙する形であり、要件「遮断は経路の出自に基づくこと(列挙による指定は"
         "不可)」を満たさない。",
         [f"ip prefix-list PL-BLOCK seq 5 deny {p}.0/24",
          "ip prefix-list PL-BLOCK seq 10 permit 0.0.0.0/0 le 32",
          ret_p, " distribute-list prefix PL-BLOCK in"]),
        (f"{rc} の router bgp {bas} 配下に「{dist_line}」を設定し、"
         "clear ip route * を実行する", False,
         "到達性・ループとも解消する(症状は直る)が、監査要件「管理距離(distance)"
         "の変更禁止」に違反する。",
         [f"router bgp {bas}", f" {dist_line}", "end", "clear ip route *"]),
        (f"{ra} の {ret_p} 配下から {ra_line} を削除する", False,
         "出自の一周は止まるが、要件「既存の再配送設計の維持」に違反し、"
         f"{ra} の先のドメインが `{p}.0/24` への経路を失う。",
         [ret_p, f" no {ra_line}"]),
        (f"{rb} で「clear ip route *」を実行する", False,
         "定常状態は経路の構造に起因するため、再計算しても同一の状態に戻る。",
         ["clear ip route *"]),
    ]
    order = list(range(len(c)))
    rnd.shuffle(order)
    return [c[i] for i in order]


def build_read_choices_ring(d, rnd):
    """BL-120 #3 read/予測形(exam 専用・6択)。故障の物語なし・config のみを提示し、
    被害網宛の転送の帰結を選ばせる。★選択肢は観測される帰結のみ(因果を書かない)。
    ★「振動」錯乱肢の why は二重再配送(供給が絶えない)で潰す= config から導ける。"""
    m, p = d["m"], d["p_net"]
    rc, ra, rb, re_n = m["RC"], m["RA"], m["RB"], m["RE"]
    inj_e = d["ring"] == "inject_eigrp"
    # ★adworld stale_value では iBGP の実効 AD が 200 でない(解説の数値を合わせる)
    ad = ring_ad_remnant(d)
    ibgp_ad = ad["val"] if (ad and d["adworld"] == "stale_value") else 200
    return_ad = 110 if inj_e else 170
    cyc = (f"{rc} → {rb} → {ra}" if inj_e else f"{rc} → {ra} → {rb}")
    correct = (f"{cyc} → {rc} の順の転送が繰り返され、TTL の満了によって"
               "破棄される", True, "")
    pool = [
        (f"{rc} から {re_n} へ転送され、宛先に到達する", False,
         f"{rc} は当該網を iBGP(管理距離 {ibgp_ad})でも学習するが、再配送で"
         f"一周して戻る外部経路(管理距離 {return_ad})がそれを下回るため、"
         f"{re_n} 方向は選択されない。"),
        (f"{rc} が当該宛先への経路を保持せず、{rc} において破棄される", False,
         f"{rc} は当該網を iBGP と戻りの外部経路の両方で学習しており、"
         "経路は存在する(破棄ではなく転送される)。"),
        (f"{rc} と {re_n} の間で等コストの分散が行われ、一部のパケットのみが"
         "宛先に到達する", False,
         "iBGP と戻り外部経路は管理距離が異なる別プロトコルの経路であり、"
         "等コスト分散の関係にならない。"),
        (f"{ra} が転送先を交互に切り替え、断続的に宛先に到達する", False,
         f"{rc} は BGP と戻り側 IGP の両方を注入側 IGP へ再配送しており、"
         "経路の供給が絶えないため定常状態になる(交互選択・振動は生じない)。"),
        (f"{re_n} が当該網を広告しておらず、いずれのルータにおいても宛先が"
         "不明となる", False,
         f"{re_n} の BGP には network 文が存在し、{rc} は iBGP で当該網を"
         "受信している(BGP テーブルには存在する)。"),
    ]
    rnd.shuffle(pool)
    c = [correct] + pool[:5]
    order = list(range(len(c)))
    rnd.shuffle(order)
    return [c[i] for i in order]


def build_impact_choices_ring(d, rnd):
    """BL-120 #4 変更影響形(exam 専用・6択)。「本日の工事の変更一覧」を選択肢として
    提示し、事象(ループ)の引き金を選ばせる。正解= 出自の一周を閉じた再注入側の
    redistribute(リングの最後の辺)。誤答= 盤面に実在する/性質上無害な変更。"""
    m, p = d["m"], d["p_net"]
    rc, ra, rb, re_n = m["RC"], m["RA"], m["RB"], m["RE"]
    bas, eas, pid = d["bgp_as"], d["eigrp_as"], d["ospf_pid"]
    inj_e = d["ring"] == "inject_eigrp"
    if inj_e:
        culp = (f"{ra}: router ospf {pid} 配下に「redistribute eigrp {eas} "
                "subnets」を追加", True, "",
                [f"router ospf {pid}", f" redistribute eigrp {eas} subnets"])
    else:
        culp = (f"{ra}: router eigrp {eas} 配下に「redistribute ospf {pid}」"
                "(seed metric 付き)を追加", True, "",
                [f"router eigrp {eas}",
                 f" redistribute ospf {pid} metric {gra.EIGRP_METRIC}"])
    pool = [
        (f"{rc}: router bgp {bas} 配下に「network {d['lo']['RC']} mask "
         "255.255.255.255」を追加", False,
         f"{rc} 自身の Loopback の広告であり、`{p}.0/24` の経路選択・再配送には"
         "関与しない。",
         [f"router bgp {bas}", f" network {d['lo']['RC']} mask 255.255.255.255"]),
        (f"{rb}: router ospf {pid} 配下に「network {d['lo']['RB']} 0.0.0.0 "
         "area 0」を追加", False,
         f"{rb} 自身の Loopback の広告であり、被害網の転送とは無関係。",
         [f"router ospf {pid}", f" network {d['lo']['RB']} 0.0.0.0 area 0"]),
        (f"{rc}: router bgp {bas} 配下に「bgp log-neighbor-changes」を追加",
         False, "隣接の状態変化をログへ通知する設定であり、経路選択に影響しない。",
         [f"router bgp {bas}", " bgp log-neighbor-changes"]),
        (f"{re_n}: 時刻同期(NTP)のサーバ参照設定を追加", False,
         "時刻同期の設定であり、ルーティングに影響しない。",
         ["ntp server 10.1.10.1"]),
        (f"{rb}: 対向リンクのインタフェースに description を追加", False,
         "表示のための設定であり、動作に影響しない。",
         ["interface Ethernet0/0", " description TO-CORE"]),
    ]
    rnd.shuffle(pool)
    c = [culp] + pool[:5]
    order = list(range(len(c)))
    rnd.shuffle(order)
    return [c[i] for i in order]


def ring_requirements(d, rnd, form="fix"):
    """exam 用(ring): 言い換え抽選+ダミー+並びシャッフル。監査要件(distance禁止/
    出自ベース遮断)は fix 形での正解一意性の装置なので、その時だけ載せる。
    ★cause 形では載せない: 修正手段を問わない上、「遮断は出自に基づくこと」は
    原因(出自が一周している)を示唆してしまい、ヒントになる(BL-086)。"""
    p, re_name = d["p_net"], d["m"]["RE"]
    core = [
        rnd.choice([
            f"すべてのルータが、`{p}.0/24` を含むところのすべての宛先"
            "(それぞれのループバック)へ、到達することができること。",
            f"顧客のネットワーク `{p}.0/24` を含むすべての宛先への到達可能性が、"
            "すべてのサイトにおいて、確保されていること。"]),
        rnd.choice([
            f"`{p}.0/24` 宛のパケットが、広告元である {re_name} の方向へ転送され、"
            "そして、転送のループが存在していないこと。",
            f"`{p}.0/24` 宛のトラフィックが {re_name} へ配送され、"
            "経路の周回(転送のループ)が、発生していないこと。"]),
        rnd.choice([
            "それぞれのドメインの間の再配送の設計は、維持されなければなりません"
            "(redistribute の削除・停止、または、スタティック・ルートによる回避は、"
            "許可されていません)。",
            "既存の再配送の設計(それぞれの境界の redistribute)が、変更または撤去"
            "されてはなりません。スタティック・ルートによる回避も、許可されていません。"]),
    ]
    if form in ("fix", "select2") and d["method"] in ("filter", "tag"):
        core.append(rnd.choice([
            "管理距離(administrative distance)の変更は、監査のポリシーによって、"
            "禁止されているところのものです。",
            "distance コマンドによる管理距離の操作は、監査のポリシー上、"
            "使用されることができません。"]))
    if form in ("fix", "select2") and d["method"] == "tag":
        core.append(rnd.choice([
            "経路の遮断は、当該の経路の出自に基づいて、実施されなければなりません"
            "(個々のプレフィックスを列挙する形式の指定は、将来における網の追加に際して"
            "境界の再構成を要するという理由により、認められていません)。",
            "遮断の条件は、プレフィックスの列挙によるものであってはならず、"
            "その経路がどこから来たものであるか、という属性によって、"
            "表現されなければなりません。"]))
    if d.get("adworld", "none") != "none":
        # ★BL-118: AD操作世界の口実(症状文は不親切化で消えるため要件チャネルに)。
        core.append(rnd.choice([
            "過去の障害への対応において投入された設定が、ルータの一部に、"
            "残存しています。それらの設定の見直しは、実施されていません。",
            "以前の障害の対応の際に追加された設定が、一部のルータにおいて、"
            "そのまま残されています。当該の設定の棚卸しは、行われていません。"]))
    core += rnd.sample([x for x in REQ_DECOYS if "静的経路" not in x],
                       rnd.choice([1, 2]))
    rnd.shuffle(core)
    return finalize_reqs(core, rnd)


def question_md_ring(d, plan, choices, collected, stamp, sites=None, blind=False,
                     reqs=None, style="prose", form="fix"):
    m, p = d["m"], d["p_net"]
    state, cfg = [], []
    for chk in plan["checks"]:
        body = collected.get((chk["node"], chk["command"]), "(未収集)")
        if chk.get("optional") and _bad(body):
            continue
        if chk["command"].startswith("show ip route"):
            body = _trim_route_table(body)
        block = f"```\n{chk['node']}# {chk['command']}\n{body.strip()}\n```"
        (cfg if chk["command"].startswith("show running-config") else state).append(block)
    if reqs is None:
        reqs = [f"1. すべてのルータが `{p}.0/24` を含む全宛先(各 Loopback)へ到達できること。",
                f"2. `{p}.0/24` 宛のパケットが広告元 {m['RE']} の方向へ転送され、"
                "転送ループが存在しないこと。",
                "3. 各ドメイン間の再配送設計は維持すること"
                "(redistribute の削除・停止や静的経路による回避は不可)。"]
        if form == "fix" and d["method"] in ("filter", "tag"):
            reqs.append("4. 管理距離(administrative distance)の変更は監査ポリシーにより"
                        "禁止されていること。")
        if form == "fix" and d["method"] == "tag":
            reqs.append("5. 遮断は経路の出自に基づくこと"
                        "(プレフィックスの列挙による指定は不可)。")
        if d.get("adworld", "none") != "none":
            # ★BL-118: AD操作世界の口実(値は伏せる)。無言の恣意的 AD は理不尽に
            #   寄るため、残骸の存在だけを予告する(2026-08-14 合意)。症状文は
            #   不親切化で定型文に差し替えられるため、要件チャネルに載せる。
            reqs.append("4. 過去の障害への対応において投入された設定が、ルータの一部に"
                        "残存しています。それらの設定の見直しは、実施されていません。")
    opts = render_options(choices, style)
    ask = ("この問題を解決し、上記の要件をすべて満たすために必要な手順はどれですか。"
           "(1つ選択)" if form == "fix" else
           "示されているところの事象を説明しているものとして、最も適切なものは、"
           "どれですか。(1つを選択してください)")
    # ★BL-120 Tier1 の形式別の設問(不親切化を keep_ask で通すので原文が残る)
    if form == "select2":
        ask = ("この問題を解決し、上記の要件をすべて満たすために、適用されなければ"
               "ならない構成の変更は、どれとどれですか。(2つを選択してください)")
    elif form == "read":
        src = d.get("_read_src", m["RB"])
        ask = (f"{src} から、`{p}.0/24` 内のホスト宛に送信されるパケットの転送に"
               "ついて、正しい記述は、どれですか。(1つを選択してください)")
    elif form == "impact":
        ask = ("示されているところの変更のうち、この事象の原因であるものは、"
               "どれですか。(1つを選択してください)")
    if sites:
        hq = sites["RE"]
        intro = (f"本社({hq})の顧客のネットワークは、BGP AS {d['bgp_as']} の "
                 f"{m['RE']} によって、広告されています。\n"
                 "あなたの会社の内部は、BGP / EIGRP / OSPF という 3 つのドメインから"
                 "構成されており、そして、境界のいずれかにおいて、再配送が実施されています。\n"
                 "サイトと、ルータおよびアドレスとの対応は、下記の表に示されているとおりです。")
        symptom = (f"複数のサイトから、本社({hq})の顧客のネットワーク宛の通信が、"
                   "タイムアウトする、ということが、報告されています。\n"
                   "サイトの間(サイトのネットワークどうし)の通信は、正常です。\n"
                   "これは、意図された動作ではありません。示されているところの出力を、"
                   "参照してください。")
    else:
        intro = (f"本社の顧客のネットワーク `{p}.0/24` は、BGP AS {d['bgp_as']} の "
                 f"{m['RE']} によって、広告されています。\n"
                 "あなたの会社の内部は、BGP / EIGRP / OSPF という 3 つのドメインから"
                 "構成されており、そして、境界のいずれかにおいて、再配送が実施されています。")
        symptom = (f"複数のサイトから、`{p}.0/24` 宛の通信が、タイムアウトする、"
                   "ということが、報告されています。\n各ルータのループバック宛の通信は、"
                   "正常です。\nこれは、意図された動作ではありません。"
                   "示されているところの出力を、参照してください。")
    # ★BL-120 Tier1 の形式別の症状文(keep_ask で不親切化後も原文が残る)
    if form == "read":
        # read は故障の物語を出さない(帰結そのものが設問)
        symptom = ("示されているところの構成は、現在、稼働中のネットワークから、"
                   "取得されたものです。到達性に関する報告は、この時点では、"
                   "確認されていません。")
    elif form == "impact":
        symptom = ("本日の作業の時間帯において、下記の選択肢に示されている変更が、"
                   "適用されました。作業の完了の直後から、複数のサイトにおいて、"
                   f"`{p}.0/24` 宛の通信が、タイムアウトしています。")
    return f"""# 問題 {stamp} : ルーティング到達性の分析

{FIXED_NOTE}

## トポロジ

{terse_jp(intro)}

{messy_mermaid(mermaid_ring(d, sites, blind))}

{topo_tables_ring(d, sites, blind)}

## 要件

{chr(10).join(reqs)}

## 現在の状態

{terse_jp(symptom)}

{chr(10).join(state)}

## 設定抜粋

{chr(10).join(cfg)}

## 設問

{ask}

## 選択肢

{opts}
"""


def answer_md_ring(d, plan, choices, stamp, master_seed, subseed, prob_id,
                   herr=None, form="fix"):
    m, p = d["m"], d["p_net"]
    letters = [chr(65 + i) for i in range(len(choices))]
    correct = "・".join(l for l, c in zip(letters, choices) if c[1])
    inj_e = d["ring"] == "inject_eigrp"
    return_ad = 110 if inj_e else 170
    herr_note = ""
    if herr:
        herr_note = ("\n- 赤ニシン: " + "・".join(sorted(herr))
                     + " に未適用の route-map/prefix-list/ACL と無害な適用行を混入(実害なし)")
    ad = ring_ad_remnant(d)
    if ad:
        herr_note += (f"\n- AD操作世界(BL-118): adworld={d['adworld']} — 前任者の残骸= "
                      f"{ad['node']} の {ad['parent']} に「{ad['line']}」。"
                      "効いていない(ループの勝者は不変)。既定 AD の暗記では解けず、"
                      "show ip protocols / 設定抜粋からの実効 AD の読取りが決め手。")
    victim = "O E2 (AD 110)" if inj_e else "D EX (AD 170)"
    loop_word = (f"{m['RC']} → {m['RB']} → {m['RA']} → {m['RC']}" if inj_e
                 else f"{m['RC']} → {m['RA']} → {m['RB']} → {m['RC']}")
    form_note = {
        "fix": "是正手順を選ばせる",
        "cause": "機構(原因)を選ばせる。錯乱肢に「そもそもループでない」機構="
                 "等コスト分散・遠回りと、結果を原因と取り違える RIB-failure を混入",
        "read": "config のみから転送の帰結を予測させる(BL-120 #3・故障の物語なし)",
        "select2": "タグ解の2アクションを複数選択で(BL-120 #8・正解2つ)",
        "impact": "工事の変更一覧から事象の引き金を選ばせる(BL-120 #4)",
    }[form]
    wrongs = "\n".join(f"- **{l}**: {'(正解)' if c[1] else c[2]}"
                        for l, c in zip(letters, choices))
    return f"""# 解答 {stamp}

## 正解

**{correct}**

## 仕込んだ状態(故障ではなく設計の帰結)

- 種別: `ring/{d['method']}` — 再配送リングの定常ループ(ring={d['ring']})
- 機構: `{p}.0/24` は {m['RE']} が BGP 起点広告 → {m['RC']} が iBGP(AD 200) で学習。
  {m['RC']} が BGP を {'EIGRP' if inj_e else 'OSPF'} へ再配送し、{m['RA']} の相互再配送で
  出自が一周。戻ってきた {victim} が iBGP(200) に勝って {m['RC']} が採用
  → 定常転送ループ {loop_word}。
- 出題形式: {form}({form_note})
- 正解法: {d['method']}(distance=iBGP の AD を戻り {return_ad} 未満へ /
  filter=戻り経路を学習段で遮断(distribute-list) /
  tag=注入時に出自タグを付け、一周する箇所で match tag deny。監査要件で出し分け)
- 生成: `gen_paper_mcq.py --shape ring --seed {master_seed}`
  (sub-seed {subseed} / 展開パック {prob_id}・撤収済){herr_note}

## 各選択肢の判定

{wrongs}

## 検証コマンドと期待される出力

- {m['RC']}: `show ip route {p}.0` が `Known via "bgp {d['bgp_as']}"` に変わること
  (是正前は `Known via "{'ospf' if inj_e else 'eigrp'}"`)。
- 任意ルータから `traceroute {p}.1` が {m['RE']} まで一直線(是正前はリングを周回)。
- distance 解の場合、投入だけでは BGP 表の `r>`(RIB-failure) が残るため
  `clear ip route *`(または clear ip bgp)で再計算が要る。
- tag 解の場合、{m['RC']} で `Known via "bgp"` に変わり、かつ {m['RA']} は当該網を
  引き続き保持していること(戻りの再注入だけが止まる)を見る。
  タグの付与だけでは何も変わらない(deny 側が本体)。

## ENARSI ブループリント

- 1.0 Layer 3 Technologies — Troubleshoot redistribution / routing loops
- 同 — Administrative distance の操作とその影響範囲(distance bgp / distance ospf external)

## 教育核心

既定 AD の並び(eBGP 20 / EIGRP内 90 / OSPF 110 / EIGRP外 170 / **iBGP 200**)。
再配送リングでは出自が一周して「自分が注いだ経路」が外部経路として戻り、
iBGP より強い AD で勝ってしまう。切り分けの型は
「`show ip bgp` の r>(RIB-failure) × `show ip route <prefix>` の Known via 不一致」。
"""


# --------------------------------------------------------------------------
# shape=mploop — 多点相互再配送の「同AD・メトリック差」誤選択ループ(BL-086 ④a)
#   ring(AD 反転)とは診断の型が別物: 候補が両方 D EX(AD 170)で、
#   管理距離を見ても答えが出ない。決め手は seed metric の付き方。
#   盤面は BL-058 の実機検証済みトポロジ(gen_redist_mp_ts)をそのまま借りる。
# --------------------------------------------------------------------------
MPLOOP_KINDS = list(gmp.MODES)      # acl / prefix / routemap / distance


def mploop_names(rnd):
    """RA..RF を RT01..RT06 へシャッフル割当(役割が名前から割れないように)。"""
    tags = [f"RT{i:02d}" for i in range(1, len(gmp.NODES) + 1)]
    rnd.shuffle(tags)
    return dict(zip(gmp.NODES, tags))


MPLOOP_LINKS = [("RA", 0, "RB", 0), ("RA", 1, "RC", 0), ("RB", 1, "RD", 0),
                ("RC", 1, "RD", 1), ("RD", 2, "RE", 0), ("RE", 1, "RF", 0)]
MPLOOP_SEG = {("RA", "RB"): "seg_o1", ("RA", "RC"): "seg_o2",
              ("RB", "RD"): "seg_e11", ("RC", "RD"): "seg_e12",
              ("RD", "RE"): "seg_e31", ("RE", "RF"): "seg_e41"}


def write_pack_mploop(repo, prob_id, p, names, subseed, extra=None):
    pdir = f"{repo}/problems/{prob_id}"
    os.makedirs(f"{pdir}/initial", exist_ok=True)
    os.makedirs(f"{pdir}/params", exist_ok=True)
    with open(f"{pdir}/params/base.yml", "w", encoding="utf-8") as fh:
        fh.write(f"# 自動生成 (gen_paper_mcq.py shape=mploop) seed={subseed}\n")
        yaml.safe_dump(p, fh, sort_keys=False, allow_unicode=True)
    problem = {"id": prob_id,
               "title": f"机上問題スナップショット(使い捨て) seed={subseed}",
               "exam": "ENARSI", "topics": ["generated", "paper-mcq"],
               "difficulty": 5, "topology": "generated", "access": "ssh",
               "target_nodes": sorted(names.values()), "points": 100,
               "lab": {"links": [{"a": names[a], "a_if": ia, "b": names[b], "b_if": ib}
                                 for a, ia, b, ib in MPLOOP_LINKS]}}
    with open(f"{pdir}/problem.yml", "w", encoding="utf-8") as fh:
        fh.write("# 自動生成 (gen_paper_mcq.py) 机上問題用・撤収後に削除される\n")
        yaml.safe_dump(problem, fh, sort_keys=False, allow_unicode=True)
    for role in gmp.NODES:
        # 役割を書いた先頭コメント(! GEN-REDISTMP 初期 RB : ...)は落とす
        body = [ln for ln in gmp.render_node(role)
                if not ln.startswith("! GEN-REDISTMP")]
        if extra and names[role] in extra:
            body += extra[names[role]]
        with open(f"{pdir}/initial/{names[role]}.cfg.j2", "w", encoding="utf-8") as fh:
            fh.write("\n".join(body) + "\n")
    return pdir


def _mploop_lo(p, role):
    return (f"{p['p_net']}.6/24 (`{p['p_net']}.0/24` を広告)" if role == "RF"
            else f"{p[role.lower() + '_lo']}/32")


def mermaid_mploop(p, names, sites=None, blind=True):
    lines = ["```mermaid", f"graph {p.get('_mmdir', 'LR')}"]
    for role in sorted(gmp.NODES, key=lambda r: names[r]):
        site = f"{sites[role]}<br/>" if sites else ""
        lines.append((f'  {names[role]}["{site}{names[role]}<br/>'
                      f'Lo0: {_mploop_lo(p, role)}"]').replace("`", ""))
    for a, ia, b, ib in MPLOOP_LINKS:
        seg = p[MPLOOP_SEG[(a, b)]]
        lines.append(f'  {names[a]} ---|"{seg}.0/24<br/>'
                     f'{names[a]}:E0/{ia}=.{gmp.HOST[a]} '
                     f'{names[b]}:E0/{ib}=.{gmp.HOST[b]}"| {names[b]}')
    lines.append("```")
    return "\n".join(lines)


def topo_tables_mploop(p, names, sites=None):
    head = ("| 拠点 | ルータ | 拠点網 / 広告網 |\n"
            "|------|--------|------------------|\n") if sites else \
           ("| ルータ | 拠点網 / 広告網 |\n|--------|------------------|\n")
    rows = []
    for role in gmp.NODES:
        pre = f"| {sites[role]} " if sites else ""
        rows.append(f"{pre}| {names[role]} | {_mploop_lo(p, role)} |")
    edges = [f"  {names[a]}:E0/{ia}(.{gmp.HOST[a]}) ── "
             f"{names[b]}:E0/{ib}(.{gmp.HOST[b]})   {p[MPLOOP_SEG[(a, b)]]}.0/24"
             for a, ia, b, ib in MPLOOP_LINKS]
    return (head + "\n".join(sorted(rows))
            + "\n\nリンク一覧:\n```\n" + "\n".join(edges) + "\n```")


def evidence_plan_mploop(p, names, rnd):
    """誤選択の現場 RD の経路表＋EIGRP トポロジ(=メトリック比較の一次証拠)、
    正規経路側 RE の経路表(対比)、OSPF 側 RA の経路表、周回の生映像、全 config。"""
    victim = f"{p['p_net']}.0"
    checks = [{"node": names["RD"], "command": "show ip route"},
              {"node": names["RD"],
               "command": f"show ip eigrp topology {victim} 255.255.255.0",
               "optional": True},
              {"node": names["RE"], "command": "show ip route"},
              {"node": names["RA"], "command": "show ip route"},
              # ★BL-118: 実効 AD の読取り素材。adworld の有無に関わらず常時提示
              #   (この行の有無で「AD がいじられている世界か」を割らせない)。
              {"node": names["RD"],
               "command": "show ip protocols | include Routing Protocol|Distance"},
              {"node": names["RA"],
               "command": f"traceroute {p['p_net']}.6 probe 1 timeout 1 ttl 1 8",
               "optional": True}]
    for role in gmp.NODES:
        checks.append({"node": names[role],
                       "command": "show running-config | section router"})
    return {"checks": checks}


def mploop_ad_remnant(p, names):
    """BL-118 P1a: mploop の AD操作世界(stale_rd)。adworld=none は None。
    残骸= RD の `distance eigrp 90 <200+off>`。RD が比較する 2 候補は
    **どちらも同一 AS の EIGRP 外部**なので、外部距離を何に変えても両候補が
    同値に動き、優劣(=複合メトリック差)は不変=ループ定常のまま(実機収集の前提)。
    既存の shape 固有錯乱肢「RD で distance を触る」を盤面の事実に昇格させた形。
    ★境界(RB/RC)への残骸は置かない: 鏡像の向きが収束レースで非保証のため、
    どちらの境界が再注入源かを seed から確定できず、実機で勝者が変わり得る。"""
    if p.get("adworld", "none") == "none":
        return None
    val = 200 + p["ad_off"]
    return {"role": "RD", "node": names["RD"], "val": val,
            "parent": f"router eigrp {p['asn']}",
            "line": f"distance eigrp 90 {val}"}


def _mploop_fix_text(p, names, mode):
    """mode ごとの是正内容(RB/RC 両方に対で入れるのが正解)。gmp.fix_filters と整合。"""
    pid, asn, v = p["pid"], p["asn"], p["p_net"]
    b, c = names["RB"], names["RC"]
    if mode == "acl":
        body = (f"`access-list {p['acl_no']} deny {v}.0 0.0.0.255` / "
                f"`permit any` を作成し、router eigrp {asn} 配下に "
                f"`distribute-list {p['acl_no']} out ospf {pid}` を適用する")
        cli = [f"access-list {p['acl_no']} deny {v}.0 0.0.0.255",
               f"access-list {p['acl_no']} permit any",
               f"router eigrp {asn}",
               f" distribute-list {p['acl_no']} out ospf {pid}"]
    elif mode == "prefix":
        body = (f"`{gmp.PFX_NAME}` に `{v}.0/24` を deny・他を permit で作成し、"
                f"router eigrp {asn} 配下に "
                f"`distribute-list prefix {gmp.PFX_NAME} out ospf {pid}` を適用する")
        cli = [f"ip prefix-list {gmp.PFX_NAME} seq 5 deny {v}.0/24",
               f"ip prefix-list {gmp.PFX_NAME} seq 10 permit 0.0.0.0/0 le 32",
               f"router eigrp {asn}",
               f" distribute-list prefix {gmp.PFX_NAME} out ospf {pid}"]
    elif mode == "routemap":
        body = (f"EIGRP→OSPF 再配送で `set tag {p['tag']}` を付与し、"
                f"OSPF→EIGRP 再配送で `match tag {p['tag']}` を deny する")
        cli = ["route-map SET-TAG permit 10", f" set tag {p['tag']}",
               "route-map DENY-TAG deny 10", f" match tag {p['tag']}",
               "route-map DENY-TAG permit 20",
               f"router ospf {pid}",
               f" redistribute eigrp {asn} subnets route-map SET-TAG",
               f"router eigrp {asn}",
               f" redistribute ospf {pid} metric {gmp.SEED_METRIC} route-map DENY-TAG"]
    else:
        body = f"router ospf {pid} 配下に `distance ospf external 180` を設定する"
        cli = [f"router ospf {pid}", " distance ospf external 180"]
    return (f"{b} と {c} の両方で、{body}",
            ["! " + b + " と " + c + " の両方に投入"] + cli,
            body)   # ★BL-120: 3要素目= 片ルータ分の本文(select2 で使う)


def build_choices_mploop(p, names, mode, rnd, exam=False):
    """是正手順形。★この shape 固有の錯乱肢= 「片側の境界にだけ入れる」(鏡像ループ残存)と
    「RD で distance を触る」(候補が両方 D EX 170 なので効かない)。"""
    pid, asn, v = p["pid"], p["asn"], p["p_net"]
    b, c, dd, ff = names["RB"], names["RC"], names["RD"], names["RF"]
    good_txt, good_cli, _ = _mploop_fix_text(p, names, mode)
    others = [m for m in gmp.MODES if m != mode]
    alt = rnd.choice(others)
    alt_txt, alt_cli, _ = _mploop_fix_text(p, names, alt)
    alt_word = {"acl": "番号付き標準 ACL の distribute-list",
                "prefix": "prefix-list の distribute-list",
                "routemap": "経路タグ(route-map)",
                "distance": "管理距離(distance)の変更"}[alt]
    one_side_txt = good_txt.replace(f"{b} と {c} の両方で、", f"{b} でのみ、")
    ad = mploop_ad_remnant(p, names)
    if ad:
        # ★BL-118: 残骸が既に RD に在る世界では「RD に distance を入れる」肢は
        #   成立しない(もう在る)。「残骸の値を直す」肢に置き換える。
        rd_choice = (f"{dd} の {ad['parent']} 配下の残存する distance の外部距離を "
                     "169 以下へ引き下げ、clear ip route * を実行する",
                     False,
                     f"{dd} が比較している 2 つの候補はいずれも EIGRP 外部であり、"
                     "外部距離をどの値に変えても両候補が同値に動く。同一プロトコル・"
                     "同一 AD の間では管理距離は優劣を決めず、選択はメトリックのまま。",
                     [ad["parent"], " distance eigrp 90 165", "end",
                      "clear ip route *"])
    else:
        rd_choice = (f"{dd} の router eigrp {asn} 配下に `distance eigrp 90 200` を"
                     "設定する",
                     False,
                     f"{dd} が比較している 2 つの候補はいずれも EIGRP 外部(AD 170)であり、"
                     "同一プロトコル・同一 AD の間では管理距離は優劣を決めない。"
                     "何も変わらない。",
                     [f"router eigrp {asn}", " distance eigrp 90 200"])
    c_list = [
        (good_txt, True, "", good_cli),
        (one_side_txt, False,
         "片方の境界にだけ入れると、もう一方の境界を起点とする鏡像の再注入が残り、"
         "ループは解消しない(2 つの境界が役割を分担して周回を維持している)。",
         [f"! {b} にのみ投入"] + good_cli[1:]),
        (alt_txt, False,
         f"到達性・ループとも解消する(症状は直る)が、{alt_word} は変更凍結の対象であり、"
         "指定されている実装手段に反する。", alt_cli),
        rd_choice,
    ]
    if mode == "routemap":
        # ★BL-122: 方向反転の錯乱肢(set と deny の向きを逆にした鏡像の対)。
        #   有害な再注入(OSPF→EIGRP)は許可されたままタグが付くだけで、
        #   deny が効くのは2周目の EIGRP→OSPF に限られる=決定的に無効。
        rev_txt = (f"{b} と {c} の両方で、OSPF→EIGRP 再配送で `set tag {p['tag']}` "
                   f"を付与し、EIGRP→OSPF 再配送で `match tag {p['tag']}` を "
                   "deny する")
        rev_cli = ["route-map MARK permit 10", f" set tag {p['tag']}",
                   "route-map DROP deny 10", f" match tag {p['tag']}",
                   "route-map DROP permit 20",
                   f"router eigrp {asn}",
                   f" redistribute ospf {pid} metric {gmp.SEED_METRIC} "
                   "route-map MARK",
                   f"router ospf {pid}",
                   f" redistribute eigrp {asn} subnets route-map DROP"]
        c_list.insert(2, (rev_txt, False,
                          "守る向きが逆。有害な再注入(OSPF→EIGRP)は許可されたまま"
                          "タグが付くだけで、deny が効くのはその先(EIGRP→OSPF)に"
                          f"限られる。{dd} の誤選択の原因である再注入の候補は"
                          "残り、周回は解消しない。", rev_cli))
    if exam:
        c_list += [
            (f"{ff} の router eigrp {asn} 配下の `redistribute rip` の seed metric を"
             "より小さい値へ変更する",
             False,
             "正規経路側のメトリックを下げれば当面の選択は変わりうるが、"
             "再注入の経路そのものは残るため構造的な解決にならず、"
             "トポロジ変化で容易に再発する。",
             [f"router eigrp {asn}", f" redistribute rip metric 100 1 255 1 1500"]),
            (f"{dd} で `clear ip route *` を実行する", False,
             "設定に起因する定常状態であり、再計算しても同じ選択に戻る。",
             ["clear ip route *"]),
        ]
    order = list(range(len(c_list)))
    rnd.shuffle(order)
    return [c_list[i] for i in order]


def build_select2_mploop(p, names, mode, rnd):
    """BL-120 #8(mploop・exam 専用・6択で正解2)。「両方の境界に対で入れる」が
    この shape の本質なので、境界ごとの2アクションを選ばせる複数選択が最も自然。"""
    asn = p["asn"]
    b, c, dd, ff = names["RB"], names["RC"], names["RD"], names["RF"]
    _, good_cli, body = _mploop_fix_text(p, names, mode)
    alt = rnd.choice([m for m in gmp.MODES if m != mode])
    _, alt_cli, alt_body = _mploop_fix_text(p, names, alt)
    c_list = [
        (f"{b} で、{body}", True, "", [f"! {b} に投入"] + good_cli[1:]),
        (f"{c} で、{body}", True, "", [f"! {c} に投入"] + good_cli[1:]),
        (f"{b} で、{alt_body}", False,
         "症状は解消しうるが、指定されている実装手段(変更の凍結)に反する。"
         "また片方の境界だけでは鏡像の再注入が残る。",
         [f"! {b} に投入"] + alt_cli[1:]),
        (f"{dd} の router eigrp {asn} 配下に「distance eigrp 90 200」を設定する",
         False,
         f"{dd} が比較している 2 つの候補はいずれも EIGRP 外部(AD 170)であり、"
         "同一プロトコル・同一 AD の間では管理距離は優劣を決めない。",
         [f"router eigrp {asn}", " distance eigrp 90 200"]),
        (f"{ff} の redistribute rip の seed metric を、より小さい値へ変更する",
         False,
         "当面の選択は変わりうるが、再注入の経路そのものは残るため構造的な"
         "解決にならず、トポロジ変化で容易に再発する。",
         [f"router eigrp {asn}", " redistribute rip metric 100 1 255 1 1500"]),
        (f"{dd} で「clear ip route *」を実行する", False,
         "設定に起因する定常状態であり、再計算しても同じ選択に戻る。",
         ["clear ip route *"]),
    ]
    order = list(range(len(c_list)))
    rnd.shuffle(order)
    return [c_list[i] for i in order]


def build_read_choices_mploop(p, names, rnd):
    """BL-120 #3(mploop・exam 専用・6択)。config のみから帰結を予測させる。
    ★鏡像の向き(どちらの境界が再注入源か)は収束レースで非保証のため、
    正解肢は周回の向きを書かず「構成員の集合」で表現する。"""
    dd, b, c, e, ff, a = (names["RD"], names["RB"], names["RC"], names["RE"],
                          names["RF"], names["RA"])
    correct = (f"{a}・{b}・{c}・{dd} の間で転送が繰り返され、宛先に到達しない",
               True, "")
    pool = [
        (f"{dd} から {e} を経由して {ff} へ転送され、宛先に到達する", False,
         f"{dd} が比較する 2 つの候補はいずれも EIGRP 外部(AD 170)で、境界で "
         "seed metric が付け直される再注入側が複合メトリックで勝つため、"
         f"{e} 方向は選択されない。"),
        (f"{dd} が {e} 方向と境界方向の等コスト分散を行い、一部のパケットのみが"
         "宛先に到達する", False,
         "2 つの候補の複合メトリックは境界での付け直しにより 1 ホップ分異なり、"
         "等コストにならない。"),
        (f"{ff} が当該網を広告しておらず、{dd} において宛先が不明となる", False,
         f"{ff} は別プロトコルで学習した当該網を seed metric 付きで EIGRP へ"
         "再配送しており、広告は成立している。"),
        ("境界の 2 台が経路を交互に選択し、断続的に宛先に到達する", False,
         "2 つの境界は「注入する側/再注入する側」の役割を分担して固定される"
         "(非対称平衡)ため、定常状態になる。"),
        (f"{dd} において当該宛先への経路が存在せず、{dd} で破棄される", False,
         f"{dd} は当該網を EIGRP 外部として学習しており、経路は存在する。"),
    ]
    rnd.shuffle(pool)
    c_list = [correct] + pool[:5]
    order = list(range(len(c_list)))
    rnd.shuffle(order)
    return [c_list[i] for i in order]


def build_cause_choices_mploop(p, names, rnd, exam=False):
    """原因特定形。★AD ではなくメトリックが争点、という一点を問う。"""
    dd, b, c, e, f6 = (names["RD"], names["RB"], names["RC"],
                       names["RE"], names["RF"])
    # ★正解肢の長さを誤答肢に揃える(形で割れないように)
    correct = (f"{dd} が、境界から再注入された経路を正規の経路より良いものとして"
               "選択している", True, "")
    pool = [
        (f"{dd} において、再注入された経路の管理距離が正規の経路より小さい", False,
         "いずれも EIGRP 外部(AD 170)であり、管理距離は同一。優劣はメトリックで決まっている。"),
        (f"{f6} からの再配送に seed metric が指定されておらず、経路が広告されていない",
         False,
         "当該プレフィックスは各ルータの経路表に存在する。広告そのものは成立している。"),
        (f"{b} と {c} の間で OSPF の隣接が確立しておらず、経路情報が同期していない",
         False,
         "両者は同一エリアの経路を保持しており、隣接は確立している。"),
        (f"{e} が当該プレフィックスを広告しておらず、正規の経路が存在しない", False,
         f"{e} の経路表には正規の経路が存在する(そちらが選ばれていないだけ)。"),
        (f"{dd} と境界の間で等コストの複数経路が成立し、パケットが分散されている", False,
         "等コスト分散であれば宛先には到達する。示された経路は同一区間を反復している。"),
        (f"当該プレフィックスの経路が収束せず、境界の間で振動している", False,
         "経路表の経過時間は単調に進行しており、再学習の痕跡がない。定常状態である。"),
        (f"{dd} において当該プレフィックスの外部経路タイプが誤っている", False,
         "外部経路の種別は EIGRP では優劣に関与せず、比較は複合メトリックで行われる。"),
    ]
    # ★BL-118: AD操作世界では「RD の残骸こそが原因」と誤認させる肢を必ず混ぜる。
    #   真の機構(同AD・メトリック差)は残骸の有無と無関係に成立している。
    must = [correct]
    ad = mploop_ad_remnant(p, names)
    if ad:
        must.append((
            f"{dd} に設定されている distance が、再注入された経路を正規の経路より"
            "優先させる原因となっている", False,
            f"当該の distance は {dd} の EIGRP 外部経路の全てに同値で適用される。"
            "2 つの候補はいずれも EIGRP 外部であり、優劣は複合メトリックで決まって"
            "いる。この設定の導入の前後で、選択は変わっていない。"))
    rnd.shuffle(pool)
    cs = must + pool[:((6 if exam else 4) - len(must))]
    order = list(range(len(cs)))
    rnd.shuffle(order)
    return [cs[i] for i in order]


MPLOOP_POLICY = {
    "acl": "是正は、番号付き標準アクセス・リストと、再配送点における distribute-list に"
           "よって、実装されなければなりません(prefix-list / route-map の新設、および"
           "管理距離の変更は、変更の凍結により、使用することができません)。",
    "prefix": "是正は、prefix-list と、再配送点における distribute-list によって、"
              "実装されなければなりません(番号による ACL、route-map の新設、および"
              "管理距離の変更は、使用することができません)。",
    "routemap": "是正は、経路の出自に対するマーキング(タグ)によって、実装されなければ"
                "なりません(distribute-list / prefix-list、および管理距離の変更は、"
                "使用することができません)。",
    "distance": "フィルタの新設(ACL / prefix-list / route-map / distribute-list)は、"
                "変更の凍結により、使用することができません。是正は、管理距離の調整"
                "のみによって、実装されなければなりません。",
}


def mploop_requirements(p, names, mode, rnd, form="fix"):
    v, ff = p["p_net"], names["RF"]
    core = [
        rnd.choice([
            f"すべてのサイトから、`{v}.0/24` を含むところのすべての宛先へ、"
            "到達することができること。",
            f"顧客のネットワーク `{v}.0/24` への到達可能性が、"
            "すべてのサイトにおいて、確保されていること。"]),
        rnd.choice([
            f"`{v}.0/24` 宛のパケットが、広告元である {ff} の方向へ転送され、"
            "そして、転送のループが存在していないこと。",
            f"`{v}.0/24` 宛のトラフィックが {ff} へ配送され、"
            "経路の周回が、発生していないこと。"]),
        "スタティック・ルートおよび既定のルートによる迂回は、実施されてはなりません。",
        "既存の相互再配送の設計(それぞれの境界の redistribute)が、削除または停止"
        "されてはなりません。",
    ]
    if form in ("fix", "select2"):
        core.append(MPLOOP_POLICY[mode])
    if p.get("adworld", "none") != "none":
        # ★BL-118: AD操作世界の口実(症状文は不親切化で消えるため要件チャネルに)。
        core.append(rnd.choice([
            "過去の障害への対応において投入された設定が、ルータの一部に、"
            "残存しています。それらの設定の見直しは、実施されていません。",
            "以前の障害の対応の際に追加された設定が、一部のルータにおいて、"
            "そのまま残されています。当該の設定の棚卸しは、行われていません。"]))
    core += rnd.sample([x for x in REQ_DECOYS if "静的経路" not in x],
                       rnd.choice([1, 2]))
    rnd.shuffle(core)
    return finalize_reqs(core, rnd)


def question_md_mploop(p, names, plan, choices, collected, stamp, sites=None,
                       reqs=None, style="prose", form="fix"):
    state, cfg = [], []
    for chk in plan["checks"]:
        body = collected.get((chk["node"], chk["command"]), "(未収集)")
        if chk.get("optional") and _bad(body):
            continue
        if chk["command"].startswith("show ip route"):
            body = _trim_route_table(body)
        block = f"```\n{chk['node']}# {chk['command']}\n{body.strip()}\n```"
        (cfg if chk["command"].startswith("show running-config")
         else state).append(block)
    opts = render_options(choices, style)
    ask = ("この問題を解決し、そして、示されているところのすべての要件が満たされることを"
           "確実にするために、適用されなければならない構成は、どれですか。"
           "(1つを選択してください)" if form == "fix" else
           "示されているところの事象を説明しているものとして、最も適切なものは、"
           "どれですか。(1つを選択してください)")
    # ★BL-120 Tier1 の形式別の設問(keep_ask で不親切化後も原文が残る)
    if form == "select2":
        ask = ("この問題を解決し、そして、示されているところのすべての要件が"
               "満たされることを確実にするために、適用されなければならない構成の"
               "変更は、どれとどれですか。(2つを選択してください)")
    elif form == "read":
        src = names["RA"]
        ask = (f"{src} から、`{p['p_net']}.0/24` 内のホスト宛に送信されるパケット"
               "の転送について、正しい記述は、どれですか。(1つを選択してください)")
    hq = sites["RF"] if sites else "本社"
    intro = (f"あなたの会社のネットワークは、OSPF のドメインと EIGRP のドメインとが、"
             "2 つの境界のルータによって接続され、そして、それぞれの境界において、"
             "相互の再配送が実施されている、というものです。\n"
             f"顧客のネットワーク `{p['p_net']}.0/24` は、{hq} のサイトにおいて、"
             "別のルーティング・プロトコルによって学習され、そして、"
             "再配送によって、社内へ持ち込まれています。\n"
             "ルーティングの設計の詳細は、示されているところのコンフィギュレーション"
             "から、読み取られることが、期待されています。")
    symptom = (f"複数のサイトから、`{p['p_net']}.0/24` 宛の通信が、タイムアウトする、"
               "ということが、報告されています。\n"
               "サイトの間(それぞれのループバック宛)の通信は、正常です。\n"
               "これは、意図された動作ではありません。"
               "示されているところの出力を、参照してください。")
    if form == "read":
        # ★BL-120 #3: read は故障の物語を出さない(帰結そのものが設問)
        symptom = ("示されているところの構成は、現在、稼働中のネットワークから、"
                   "取得されたものです。到達性に関する報告は、この時点では、"
                   "確認されていません。")
    return f"""# 問題 {stamp} : ルーティング到達性の分析

{FIXED_NOTE}

## トポロジ

{terse_jp(intro)}

{messy_mermaid(mermaid_mploop(p, names, sites))}

{topo_tables_mploop(p, names, sites)}

## 要件

{chr(10).join(reqs)}

## 現在の状態

{terse_jp(symptom)}

{chr(10).join(state)}

## 設定抜粋

{chr(10).join(cfg)}

## 設問

{ask}

## 選択肢

{opts}
"""


def answer_md_mploop(p, names, mode, choices, stamp, master_seed, subseed,
                     prob_id, form="fix"):
    letters = [chr(65 + i) for i in range(len(choices))]
    correct = "・".join(l for l, ch in zip(letters, choices) if ch[1])
    wrongs = "\n".join(f"- **{l}**: {'(正解)' if ch[1] else ch[2]}"
                        for l, ch in zip(letters, choices))
    b, c, dd, e, f6 = (names["RB"], names["RC"], names["RD"],
                       names["RE"], names["RF"])
    ad_note = ""
    if (ad := mploop_ad_remnant(p, names)):
        ad_note = (f"\n- AD操作世界(BL-118): adworld={p['adworld']} — 前任者の残骸= "
                   f"{ad['node']} の {ad['parent']} に「{ad['line']}」。"
                   "効いていない(両候補は同一プロトコルの外部経路なので同値に動き、"
                   "優劣はメトリックのまま=ループ不変)。「AD をいじった形跡がある→"
                   "それが原因」という即断を封じる。")
    return f"""# 解答 {stamp}

## 正解

**{correct}**

## 仕込んだ状態(故障ではなく設計の帰結)

- 種別: `mploop/{mode}` — 多点相互再配送の**同AD・メトリック差**による誤選択ループ
  (BL-058 の実機検証済み盤面を紙面化・BL-086 ④a)
- 出題形式: {form}
- 機構: `{p['p_net']}.0/24` は {f6} が別プロトコルで学習し、seed metric
  `{gmp.SEED_METRIC}` を付けて EIGRP へ注入。正規経路は {f6} → {e} → {dd}。
  一方 {b}/{c} は EIGRP→OSPF→EIGRP と再注入し、その際に**境界で seed metric が
  付け直される**ため、{dd} から見て 1 ホップ分だけ良いメトリックの候補になる。
  **どちらも D EX(AD 170)で管理距離は同じ**なので、{dd} は複合メトリックで
  再注入側を選び、周回が成立する。
- 正解法: {mode}(要件のポリシーで出し分け。**{b} と {c} の両方**に入れるのが必須で、
  片側だけでは鏡像の再注入が残る)
- 生成: `gen_paper_mcq.py --shape mploop --seed {master_seed}`
  (sub-seed {subseed} / 展開パック {prob_id}・撤収済){ad_note}

## 各選択肢の判定

{wrongs}

## 検証コマンドと期待される出力

- {dd}: `show ip route {p['p_net']}.0` の next-hop が {e} 方向へ戻ること。
- {dd}: `show ip eigrp topology {p['p_net']}.0 255.255.255.0` の successor が
  境界側から正規経路側へ入れ替わること。
- 任意のサイトから `traceroute {p['p_net']}.6` が {f6} まで一直線に届くこと。

## ENARSI ブループリント

- 1.0 Layer 3 Technologies — Troubleshoot redistribution / routing loops
- 同 — 経路選択における「管理距離 → メトリック」の順序と、その診断

## 教育核心

ring 形(AD 反転)との違いはここ: **候補が両方とも同じプロトコル・同じ AD** なので、
管理距離をいくら眺めても答えが出ない。決め手は「再配送のたびに seed metric が
付け直される」という性質で、これにより**遠い経路が近く見える**。
2 点相互再配送では、フィルタ/タグは**両方の境界に対で**入れないと、
役割が入れ替わった鏡像のループが残る。
"""


# --------------------------------------------------------------------------
# shape=riploop — RIP⇄OSPF 二点相互再配送「対策が効いていない」型 (BL-116)
#   ring(AD 反転)・mploop(同AD・メトリック差)に続く第3の診断型。盤面は
#   gen_redist_ripospf_ts(GEN-REDISTRO・6台)を流用し、
#   「対策は構成に存在する(した)のに機能していない」を読ませる:
#     wrong_tag_filter : タグ運用実装済みだが deny の match tag 不一致(素通り→周回)
#     half_fix         : 前任者対策(distance)が片方の境界のみ(遠回り残存)
#     stale_filter     : RIP out に残骸 distribute-list(片系依存・偏り)
#     seed_loop        : 素の設計→ハブで同値 ECMP タイ(cause 形専用)
#   ★症状が3種(周回/遠回り/偏り)に分かれるのが狙い。「traceroute が回って
#   いる→ループ」の即断も「ループ問→AD」の即断も封じる。
# --------------------------------------------------------------------------
RIPLOOP_KINDS = ["seed_loop", "wrong_tag_filter", "half_fix", "stale_filter"]
# (role_a, if_a, role_b, if_b, segキー, a側ホスト部, b側ホスト部)
#   ★gro.render の焼き込み(IF slot・.1/.2 の向き)と一致させること。
RIPLOOP_LINKS = [("RT06", 0, "RT01", 0, "16", 2, 1),
                 ("RT01", 1, "RT02", 0, "12", 1, 2),
                 ("RT01", 2, "RT03", 0, "13", 1, 2),
                 ("RT02", 1, "RT04", 0, "24", 1, 2),
                 ("RT04", 1, "RT05", 0, "45", 1, 2),
                 ("RT03", 1, "RT05", 1, "35", 1, 2)]
RIPLOOP_DOM = {"16": "RIP v2", "12": "RIP v2", "13": "RIP v2",
               "24": "OSPF 1 area 0", "45": "OSPF 1 area 0",
               "35": "OSPF 1 area 0"}


def _riploop_seg(d, key):
    return d["rseg"][key] if key in ("16", "12", "13") else d["oseg"][key]


def pick_draw_riploop(qseed, kind):
    """値抽選＋役割→名前シャッフル＋支社網の第3オクテット抽選(記憶封じ)。"""
    rnd = random.Random(qseed)
    lo, rseg, oseg = gro.rand_values(rnd)
    used_p = {int(v.split(".")[1]) for v in rseg.values()}
    while True:
        b3 = rnd.randint(2, 250)        # 10.<b3>.0/24, 10.<b3>.1/24 (1=mgmt回避)
        if b3 not in used_p:
            break
    tags = [f"RT{i:02d}" for i in range(1, len(gro.NODES) + 1)]
    rnd.shuffle(tags)
    d = {"kind": kind, "lo": lo, "rseg": rseg, "oseg": oseg,
         "branch3": b3, "branch": [f"10.{b3}.0", f"10.{b3}.1"],
         "names": dict(zip(gro.NODES, tags)),
         "_mmdir": rnd.choice(["LR", "TD", "RL"])}
    # ★BL-118 P3: タグ値の抽選(既定 120/110/typo100 の定数暗記対策・BL-116 残)。
    #   値は driver が gro のモジュール値へ per-question 適用する(gro.BRANCH と
    #   同じパターン)。wrong_tag_filter の核心=「deny が実タグと不一致」を保つため、
    #   typo は実タグの「惜しい」近傍(桁ずれ・±1・±10)から選び、実タグとも
    #   相手タグとも一致させない。
    tag_pool = [10, 20, 30, 50, 90, 100, 110, 120, 150, 180, 200, 210, 220,
                101, 111, 121, 202, 300, 310, 320]
    t_rip = rnd.choice(tag_pool)
    t_ospf = rnd.choice([t for t in tag_pool if t != t_rip])
    near = [t_rip + 1, t_rip - 1, t_rip + 10, t_rip - 10,
            t_rip * 10, t_rip // 10]
    d["tag_rip"], d["tag_ospf"] = t_rip, t_ospf
    d["tag_typo"] = rnd.choice(
        [t for t in near if t > 0 and t not in (t_rip, t_ospf)])
    return qseed, d


def write_pack_riploop(repo, prob_id, d, subseed):
    n = d["names"]
    pdir = f"{repo}/problems/{prob_id}"
    os.makedirs(f"{pdir}/initial", exist_ok=True)
    problem = {"id": prob_id,
               "title": f"机上問題スナップショット(使い捨て) seed={subseed}",
               "exam": "ENARSI", "topics": ["generated", "paper-mcq"],
               "difficulty": 5, "topology": "generated", "access": "ssh",
               "target_nodes": sorted(n.values()), "points": 100,
               "lab": {"links": [{"a": n[x], "a_if": ia, "b": n[y], "b_if": ib}
                                 for x, ia, y, ib, _s, _pa, _pb
                                 in RIPLOOP_LINKS]}}
    with open(f"{pdir}/problem.yml", "w", encoding="utf-8") as fh:
        fh.write("# 自動生成 (gen_paper_mcq.py) 机上問題用・撤収後に削除される\n")
        yaml.safe_dump(problem, fh, sort_keys=False, allow_unicode=True)
    orig_branch = gro.BRANCH
    gro.BRANCH = d["branch"]            # 支社網の抽選値を gro に一時適用
    try:
        for role in gro.NODES:
            # 役割を書いた先頭コメント(! RT06 初期構成 …)は落とす
            body = [ln for ln in gro.render(role, d["lo"], d["rseg"],
                                            d["oseg"], d["kind"])
                    if not ln.startswith("! ")]
            # ★紙面版 wrong_tag_filter は seed metric 5(gro のラボ版は 1)。
            #   ★実測(2026-08-13・GEN-REDISTRO-990116)= seed 1 のままだと
            #   境界2台の状態が入れ替わり続ける**振動**(経路消失の窓・ping
            #   0%⇄100%)になり、cause 形の錯乱肢「振動している」が真になる。
            #   seed 5 なら安定した「素通り+片境界遠回り」で一意性が保てる。
            if d["kind"] == "wrong_tag_filter":
                body = [ln.replace(
                    "redistribute ospf 1 metric 1 route-map OSPF2RIP",
                    f"redistribute ospf 1 metric {gro.SEED_OK} "
                    "route-map OSPF2RIP") for ln in body]
            with open(f"{pdir}/initial/{n[role]}.cfg.j2", "w",
                      encoding="utf-8") as fh:
                fh.write("\n".join(body) + "\n")
    finally:
        gro.BRANCH = orig_branch
    return pdir


def _riploop_lo(d, role):
    if role == "RT06":
        return (f"{d['branch'][0]}.1/24, {d['branch'][1]}.1/24 "
                f"(`{d['branch'][0]}.0/24` `{d['branch'][1]}.0/24` を広告)")
    return f"{d['lo'][role]}/32"


def _riploop_protos(role):
    return {"RT06": "RIP v2", "RT01": "RIP v2", "RT02": "RIP v2 / OSPF 1",
            "RT03": "RIP v2 / OSPF 1", "RT04": "OSPF 1", "RT05": "OSPF 1"}[role]


def mermaid_riploop(d, sites=None, blind=False):
    n = d["names"]
    lines = ["```mermaid", f"graph {d.get('_mmdir', 'LR')}"]
    for role in sorted(gro.NODES, key=lambda r: n[r]):
        site = ""
        if sites:
            site = f"{sites[role]}{'(支社)' if role == 'RT06' else ''}<br/>"
        protos = "" if blind else f"<br/>{_riploop_protos(role)}"
        lines.append((f'  {n[role]}["{site}{n[role]}<br/>'
                      f'Lo: {_riploop_lo(d, role)}{protos}"]').replace("`", ""))
    for a_, ia, b_, ib, s, pa, pb in RIPLOOP_LINKS:
        seg = _riploop_seg(d, s)
        label = f"{seg}.0/30<br/>{n[a_]}:E0/{ia}=.{pa} {n[b_]}:E0/{ib}=.{pb}"
        if not blind:
            label += f"<br/>{RIPLOOP_DOM[s]}"
        lines.append(f'  {n[a_]} ---|"{label}"| {n[b_]}')
    lines.append("```")
    return "\n".join(lines)


def topo_tables_riploop(d, sites=None, blind=False):
    n = d["names"]
    rows = []
    for role in gro.NODES:
        pre = ""
        if sites:
            pre = f"| {sites[role]}{'(支社)' if role == 'RT06' else ''} "
        protos = "" if blind else f" {_riploop_protos(role)} |"
        rows.append(f"{pre}| {n[role]} |{protos} {_riploop_lo(d, role)} |")
    edges = []
    for a_, ia, b_, ib, s, pa, pb in RIPLOOP_LINKS:
        seg = _riploop_seg(d, s)
        dom_txt = "" if blind else f"{RIPLOOP_DOM[s]} / "
        edges.append(f"  {n[a_]}:E0/{ia}(.{pa}) ── {n[b_]}:E0/{ib}(.{pb})   "
                     f"{dom_txt}{seg}.0/30")
    if sites and blind:
        head = ("| 拠点 | ルータ | Loopback / 広告網 |\n"
                "|------|--------|--------------------|\n")
    elif sites:
        head = ("| 拠点 | ルータ | 参加プロトコル | Loopback / 広告網 |\n"
                "|------|--------|----------------|--------------------|\n")
    elif blind:
        head = ("| ルータ | Loopback / 広告網 |\n"
                "|--------|--------------------|\n")
    else:
        head = ("| ルータ | 参加プロトコル | Loopback / 広告網 |\n"
                "|--------|----------------|--------------------|\n")
    return (head + "\n".join(sorted(rows))
            + "\n\nリンク一覧:\n```\n" + "\n".join(edges) + "\n```")


def evidence_plan_riploop(d, rnd, exam=False):
    """kind 別の証拠セット。★「対策の実在」が読める材料(show route-map /
    show ip protocols)を必ず入れる=『対策が効いていない』を紙面で成立させる鍵。
    ★half_fix は片方の境界の config を意図的に出さない(未提示前提=BL-113。
    遠回りの症状と、もう一方の config から一意に補完できる)。"""
    n, k, v = d["names"], d["kind"], d["branch"][0]
    hub, b2, b3 = n["RT01"], n["RT02"], n["RT03"]
    checks = []
    if k == "seed_loop":
        checks.append({"node": hub,
                       "command": ("show ip route" if exam
                                   else f"show ip route {v}.0")})
        bx = rnd.choice([b2, b3])
        d["_shown_b"] = bx
        checks.append({"node": bx, "command": f"show ip route {v}.0"})
        tracer = rnd.choice([n["RT04"], n["RT05"]])
        checks.append({"node": tracer,
                       "command": f"traceroute {v}.1 probe 1 timeout 1 ttl 1 8",
                       "optional": True})   # 症状の生映像(取れなければ落とす)
        for x in (b2, b3):
            checks.append({"node": x,
                           "command": "show running-config | section router"})
    elif k == "wrong_tag_filter":
        # ★安定盤面(seed 5)= どちらの境界が O E2 側に落ちるかは収束レースで
        #   非決定なので、**両方の境界**の経路詳細を見せる(非対称そのものが
        #   証拠)。route-map も両方(=「片側のみ実装」仮説を消す)。
        checks.append({"node": hub,
                       "command": ("show ip route" if exam
                                   else f"show ip route {v}.0")})
        checks += [{"node": b2, "command": f"show ip route {v}.0"},
                   {"node": b3, "command": f"show ip route {v}.0"},
                   {"node": b2, "command": "show route-map"},
                   {"node": b3, "command": "show route-map"}]
        tracer = rnd.choice([n["RT04"], n["RT05"]])
        checks.append({"node": tracer,
                       "command": f"traceroute {v}.1 probe 1 timeout 1 ttl 1 8",
                       "optional": True})
        for x in (b2, b3):
            checks.append({"node": x,
                           "command": "show running-config | section router"})
    elif k == "half_fix":
        checks += [
            {"node": b3, "command": ("show ip route" if exam
                                     else f"show ip route {v}.0")},
            {"node": b2, "command": f"show ip route {v}.0"},
            {"node": hub, "command": f"show ip route {d['lo']['RT04']}"},
            {"node": b3,
             "command": f"traceroute {v}.1 probe 1 timeout 1 ttl 1 8",
             "optional": True},
            {"node": b2, "command": "show running-config | section router"}]
    else:                                   # stale_filter
        checks += [
            {"node": hub, "command": ("show ip route" if exam
                                      else f"show ip route {d['lo']['RT04']}")},
            {"node": hub, "command": f"show ip route {d['lo']['RT02']}"},
            {"node": b2, "command": "show ip protocols"},
            {"node": b2, "command": "show access-lists"},
            {"node": b2, "command": "show running-config | section router"}]
    return {"checks": checks}


def build_choices_riploop(d, rnd, exam=False):
    """是正手順形(kind 別)。★この shape 固有の錯乱肢=「既に実装済みの対策を
    もう一度提案する」(構成が読めているか)と「片側だけ直す/揃える向きが逆」。"""
    n, k = d["names"], d["kind"]
    hub, b2, b3 = n["RT01"], n["RT02"], n["RT03"]
    tr, to = gro.TAG_RIP, gro.TAG_OSPF
    if k == "wrong_tag_filter":
        bx = d.get("_shown_b", b2)
        c_list = [
            (f"{b2} と {b3} の両方で、route-map `OSPF2RIP` の deny エントリの "
             f"match tag を、RIP 発の経路に付与されているタグ({tr})へ修正する",
             True, "",
             [f"! {b2} と {b3} の両方に投入", "route-map OSPF2RIP deny 10",
              f" no match tag {gro.TAG_TYPO}", f" match tag {tr}"]),
            (f"{bx} でのみ、route-map `OSPF2RIP` の deny エントリの match tag を "
             f"{tr} へ修正する", False,
             "もう一方の境界の遮断は壊れたままであり、「両方の境界で機能させる」"
             "という要件を満たさない(境界の役割が入れ替われば再注入も再発する)。",
             [f"! {bx} にのみ投入", "route-map OSPF2RIP deny 10",
              f" no match tag {gro.TAG_TYPO}", f" match tag {tr}"]),
            (f"{b2} と {b3} の両方の router ospf 1 配下に "
             "`distance ospf external 180` を設定する", False,
             "境界の選好は正されるが、管理距離は変更の凍結の対象であり、"
             "また出自による遮断(タグ)が機能していない状態は残る。",
             [f"! {b2} と {b3} の両方に投入", "router ospf 1",
              " distance ospf external 180"]),
            (f"{b2} と {b3} の OSPF→RIP の再配送の seed metric を、"
             "より大きな値へ変更する", False,
             "経路の劣後は強まるが、フィードバックの経路が RIP へ広告される"
             "こと自体は続き、再配送の時点での拒否という要件を満たさない。",
             [f"! {b2} と {b3} の両方に投入", "router rip",
              " redistribute ospf 1 metric 20 route-map OSPF2RIP"]),
        ]
        if exam:
            c_list += [
                (f"{b2} と {b3} の route-map `RIP2OSPF` の deny エントリの "
                 f"match tag を {tr} へ変更する", False,
                 "修正の対象が逆方向の route-map であり、問題の再注入(OSPF→RIP)は"
                 "そのまま残る。さらに OSPF 発の経路への遮断が壊れる。",
                 [f"! {b2} と {b3} の両方に投入", "route-map RIP2OSPF deny 10",
                  f" no match tag {to}", f" match tag {tr}"]),
                (f"{hub} で `clear ip route *` を実行する", False,
                 "構成に起因する定常状態であり、再計算しても同じ選択に戻る。",
                 ["clear ip route *"]),
            ]
    elif k == "half_fix":
        c_list = [
            (f"{b3} の router ospf 1 配下に `distance ospf external 180` を"
             "設定する", True, "",
             [f"! {b3} にのみ投入", "router ospf 1",
              " distance ospf external 180"]),
            (f"{b2} の `distance ospf external 180` を削除し、両方の境界の"
             "構成を一致させる", False,
             "構成は対称になるが、境界がフィードバックの外部経路を優先しうる"
             "状態が両方に広がる方向であり、遠回りは解消しない。",
             [f"! {b2} に投入", "router ospf 1",
              " no distance ospf external 180"]),
            (f"{b3} の route-map `OSPF2RIP` に、再注入を拒否する deny エントリを"
             "追加する", False,
             "出自による遮断は既に両方の境界で機能している(経路の周回が発生して"
             "いないことからも読み取れる)。事象は経路の選好の層で起きている。",
             [f"! {b3} に投入", "route-map OSPF2RIP deny 10",
              f" match tag {tr}"]),
            (f"{n['RT04']} と {n['RT05']} の router ospf 1 配下に "
             "`distance ospf external 180` を設定する", False,
             "選好の競合が起きているのは境界であり、OSPF 内部のルータには"
             "競合する RIP の経路が存在しない。何も変わらない。",
             [f"! {n['RT04']} と {n['RT05']} に投入", "router ospf 1",
              " distance ospf external 180"]),
        ]
        if exam:
            c_list += [
                (f"{b3} の `redistribute rip` を削除する", False,
                 "遠回り自体は変化しうるが、二点相互再配送による冗長の設計を破る"
                 "(要件に反する)。",
                 [f"! {b3} に投入", "router ospf 1", " no redistribute rip"]),
                (f"{b3} で `clear ip ospf process` を実行する", False,
                 "構成に起因する定常状態であり、再計算しても同じ選択に戻る。",
                 ["clear ip ospf process"]),
            ]
    else:                                   # stale_filter
        c_list = [
            (f"{b2} の router rip 配下の `distribute-list 10 out` を削除し、"
             "参照されている access-list 10 も撤去する", True, "",
             [f"! {b2} に投入", "router rip", " no distribute-list 10 out",
              "!", "no access-list 10"]),
            (f"{b3} の router rip 配下にも `distribute-list 10 out` を追加し、"
             "両方の境界の構成を一致させる", False,
             "残置物の側に揃える方向であり、双方の境界からの RIP の広告が"
             "抑止され、支社側が本社側の経路をすべて失う。",
             [f"! {b3} に投入", "access-list 10 deny any", "router rip",
              " distribute-list 10 out"]),
            (f"{b2} の access-list 10 の末尾に `permit any` を追加する", False,
             "先頭の deny any がすべてのアップデートに一致するため、後段に "
             "permit を追加しても効果がない。",
             [f"! {b2} に投入", "access-list 10 permit any"]),
            (f"{b2} の OSPF→RIP の再配送の seed metric を引き上げる", False,
             "広告が抑止されている原因は distribute-list であり、メトリックの"
             "値は関係しない。",
             [f"! {b2} に投入", "router rip",
              " redistribute ospf 1 metric 10 route-map OSPF2RIP"]),
        ]
        if exam:
            c_list += [
                (f"{hub} の router rip 配下に `maximum-paths 2` を設定する",
                 False,
                 "等コストの分散は既定で有効であり、片系に偏っている原因は"
                 "一方の境界からの広告の抑止にある。",
                 [f"! {hub} に投入", "router rip", " maximum-paths 2"]),
                (f"{hub} で `clear ip route *` を実行する", False,
                 "構成に起因する定常状態であり、再計算しても同じ状態に戻る。",
                 ["clear ip route *"]),
            ]
    order = list(range(len(c_list)))
    rnd.shuffle(order)
    return [c_list[i] for i in order]


def build_select2_riploop(d, rnd):
    """BL-120 #8(riploop・kind=wrong_tag_filter 限定・exam 専用・6択で正解2)。
    「両方の境界で deny を実タグへ修正する」を境界ごとの2アクションで選ばせる。"""
    n = d["names"]
    hub, b2, b3 = n["RT01"], n["RT02"], n["RT03"]
    tr = gro.TAG_RIP

    def fixcli(_node):
        return ["route-map OSPF2RIP deny 10",
                f" no match tag {gro.TAG_TYPO}", f" match tag {tr}"]

    c_list = [
        (f"{b2} で、route-map `OSPF2RIP` の deny エントリの match tag を、"
         f"RIP 発の経路に付与されているタグ({tr})へ修正する", True, "",
         [f"! {b2} に投入"] + fixcli(b2)),
        (f"{b3} で、route-map `OSPF2RIP` の deny エントリの match tag を "
         f"{tr} へ修正する", True, "",
         [f"! {b3} に投入"] + fixcli(b3)),
        (f"{b2} で、route-map `RIP2OSPF` の deny エントリの match tag を "
         f"{tr} へ変更する", False,
         "対象が逆方向の route-map であり、問題の再注入(OSPF→RIP)はそのまま残る。"
         "さらに OSPF 発の経路への遮断が壊れる。",
         [f"! {b2} に投入", "route-map RIP2OSPF deny 10", f" match tag {tr}"]),
        (f"{b3} の router ospf 1 配下に「distance ospf external 180」を設定する",
         False,
         "管理距離の変更は、変更の凍結により使用できない。また出自による遮断が"
         "機能していない状態は残る。",
         ["router ospf 1", " distance ospf external 180"]),
        (f"{b2} で、OSPF→RIP の再配送の seed metric を、より大きな値へ変更する",
         False,
         "経路の劣後は強まるが、フィードバックの経路が RIP へ広告されること自体は"
         "続き、再配送の時点での拒否という要件を満たさない。",
         ["router rip", " redistribute ospf 1 metric 12 route-map OSPF2RIP"]),
        (f"{hub} で「clear ip route *」を実行する", False,
         "構成に起因する状態であり、再計算しても同一の状態に戻る。",
         ["clear ip route *"]),
    ]
    order = list(range(len(c_list)))
    rnd.shuffle(order)
    return [c_list[i] for i in order]


def build_cause_choices_riploop(d, rnd, exam=False):
    """原因特定形。★正解肢は数値・因果の詳細を書かず他肢と同粒度(BL-086 規約)。
    錯乱肢には他 kind の機構(AD/抑止/欠落/振動)を node スコープ付きで混ぜ、
    盤面の証拠で消せるものだけを置く。"""
    n, k = d["names"], d["kind"]
    hub, b2, b3, r6 = n["RT01"], n["RT02"], n["RT03"], n["RT06"]
    if k == "seed_loop":
        correct = (f"{hub} が、境界で再注入された経路を、{r6} からの正規の経路"
                   "と等価に扱っている", True, "")
        pool = [
            (f"{hub} において、再注入された経路の管理距離が、正規の経路のそれ"
             "より小さい", False,
             f"{hub} はいずれの経路も RIP(AD 120)として学習しており、管理距離は"
             "同一。等価な負荷分散が周回の入口になっている。"),
            (f"{b2} と {b3} の間で OSPF の隣接が確立しておらず、経路情報が"
             "同期していない", False,
             "両方の境界とも OSPF ドメインの経路を保持しており、隣接は確立"
             "している。"),
            ("支社網の経路が収束せず、境界の間で振動している", False,
             "経路表の経過時間は単調に進行しており、定常状態である。"),
            (f"{r6} が支社網を広告しておらず、正規の経路が存在しない", False,
             f"{hub} の経路表には {r6} 方向の正規の経路が存在する"
             "(単独では選ばれていないだけ)。"),
            ("境界の OSPF→RIP の再配送でメトリックが無限大となり、経路が"
             "広告されていない", False,
             "経路は広告されている。事象は広告の欠落ではなく、広告された経路の"
             "扱われ方にある。"),
            ("等コストの複数経路による正常な負荷分散であり、事象は仕様どおり"
             "である", False,
             "分散された一方の経路は広告元へ向かっておらず、同一の区間を反復"
             "している。"),
        ]
    elif k == "wrong_tag_filter":
        correct = ("再注入を遮断するための route-map の deny エントリの条件が、"
                   "経路に実際に付与されているタグと一致していない", True, "")
        pool = [
            ("route-map が redistribute のステートメントに適用されておらず、"
             "遮断そのものが行われていない", False,
             "route-map は両方向の redistribute に適用されている。問題は条件の"
             "値にある。"),
            ("経路へのタグの付与(set tag)が実装されておらず、遮断の条件に一致"
             "する経路が存在しない", False,
             "set tag は実装されており、経路はタグを保持したまま境界に到達"
             "している。"),
            ("対策が片方の境界にのみ実装されており、もう一方の境界が素通りに"
             "なっている", False,
             "両方の境界に同じ route-map が存在している。実装の範囲ではなく、"
             "条件の値に問題がある。"),
            (f"{hub} において、再注入された経路の管理距離が、正規の経路のそれ"
             "より小さい", False,
             "いずれも RIP(AD 120)であり、管理距離は同一である。"),
            ("支社網の経路が収束せず、境界の間で振動している", False,
             "経路表の経過時間は単調に進行しており、定常状態である。"),
            ("一方の境界の RIP の広告が distribute-list によって抑止され、"
             "経路が片系に偏っている", False,
             "そのようなフィルタは存在しない。事象は広告の抑止ではなく、"
             "遮断されるべき経路が広告され続けていることにある。"),
        ]
    elif k == "half_fix":
        correct = (f"{b3} が、フィードバックの外部経路を、支社からの正規の経路"
                   "より優先している", True, "")
        pool = [
            ("出自のタグによる遮断が機能しておらず、経路が周回している", False,
             "転送の周回は発生していない(事象は遠回りであり、TTL の超過では"
             "ない)。"),
            (f"{b3} の redistribute が欠落しており、OSPF ドメインが支社網の"
             "経路を喪失している", False,
             f"{b3} は支社網の経路を保持しており、到達も可能である(喪失では"
             "ない)。"),
            (f"{b3} の OSPF の隣接が不安定であり、経路の学習が断続している",
             False,
             "経路は安定して保持されており、経過時間も単調に進行している。"),
            ("残置されたフィルタが、一方の境界からの広告を抑止している", False,
             f"広告は両方の境界から行われている({hub} は本社側の経路を両方の"
             "境界を経由して保持している)。"),
            (f"{hub} において、両方の境界からの経路の管理距離が異なっている",
             False,
             f"{hub} はいずれも RIP として学習しており、管理距離は同一である。"
             f"事象は {hub} ではなく境界で起きている。"),
            ("支社網の経路が収束せず、境界の間で振動している", False,
             "定常状態であり、振動の痕跡はない。"),
        ]
    else:                                   # stale_filter
        correct = (f"{b2} からの RIP の広告が、適用されているフィルタによって、"
                   "すべて抑止されている", True, "")
        pool = [
            (f"{b2} の redistribute ospf 1 が構成から欠落している", False,
             "redistribute は構成に存在している。また、その場合に失われるのは"
             "再配送された経路だけで、ネイティブの広告は継続するはずである。"),
            (f"{hub} と {b2} の間のリンクに障害があり、RIP のアップデートが"
             "届いていない", False,
             "当該のリンクは稼働している(直結のセグメントへは到達できる)。"),
            ("OSPF→RIP の再配送に seed metric が指定されておらず、無限大の"
             "メトリックで広告されない", False,
             "seed metric は指定されている。また、その場合でも抑止されるのは"
             "再配送された経路のみで、ネイティブの経路の広告は継続する。"),
            ("route-map `OSPF2RIP` の deny エントリが、すべての経路に一致して"
             "いる", False,
             "route-map が影響するのは再配送された経路のみで、ネイティブの"
             "広告は継続する。事象はネイティブの経路も含めた全面的な欠落で"
             "ある。"),
            ("支社網の経路が収束せず、境界の間で振動している", False,
             "定常状態であり、振動の痕跡はない。"),
            (f"{hub} の等コスト分散が無効化されており、片方の経路だけが"
             "使用されている", False,
             "等コストの分散は既定で有効である。もう一方の経路は、そもそも"
             "学習されていない。"),
        ]
    rnd.shuffle(pool)
    cs = [correct] + pool[:(5 if exam else 3)]
    order = list(range(len(cs)))
    rnd.shuffle(order)
    return [cs[i] for i in order]


RIPLOOP_POLICY = {
    # ★fix 形の一意性の担い手。cause 形では出さない(原因のリーク防止)。
    "wrong_tag_filter": [
        "経路の出自に基づく遮断(タグ)が、両方の境界において、意図どおりに"
        "機能させられること(フィードバックの経路は、再配送の時点で、拒否"
        "されなければなりません)。",
        "管理距離の変更は、変更の凍結により、使用することができません。"],
    "half_fix": [
        "フィルタおよび route-map の新設は、変更の凍結により、使用することが"
        "できません。",
        "経路は、最短の転送パスを取ること(境界のルータの Loopback 宛の、"
        "管理距離に由来する遠回りは、この限りではありません)。"],
    "stale_filter": [
        "支社側のルータにおいて、本社側の経路が、両方の境界を経由する等価な"
        "経路として、保持されていること。",
        "フィルタの新設は、変更の凍結により、使用することができません。"],
    "seed_loop": [],
}


def riploop_requirements(d, rnd, form="fix"):
    n = d["names"]
    v0, v1, r6 = d["branch"][0], d["branch"][1], n["RT06"]
    core = [
        rnd.choice([
            f"すべてのサイトから、支社のネットワーク `{v0}.0/24` および "
            f"`{v1}.0/24` を含むところの、すべての宛先へ、到達することが"
            "できること。",
            f"支社のネットワーク `{v0}.0/24` / `{v1}.0/24` への到達可能性が、"
            "すべてのサイトにおいて、確保されていること。"]),
        rnd.choice([
            f"支社のネットワーク宛のパケットが、広告元である {r6} の方向へ"
            "転送され、そして、転送のループが存在していないこと。",
            f"支社のネットワーク宛のトラフィックが {r6} へ配送され、"
            "経路の周回が、発生していないこと。"]),
        "二点相互再配送(それぞれの境界における redistribute)による、冗長の"
        "設計が、維持されなければなりません。",
        "スタティック・ルートおよび既定のルートによる迂回は、実施されては"
        "なりません。",
    ]
    if form in ("fix", "select2"):
        core += RIPLOOP_POLICY[d["kind"]]
    core += rnd.sample([x for x in REQ_DECOYS if "スタティック" not in x],
                       rnd.choice([1, 2]))
    rnd.shuffle(core)
    return finalize_reqs(core, rnd)


RIPLOOP_SYMPTOM = {
    "seed_loop":
        "いくつかのサイトから、支社のネットワーク宛の通信が、タイムアウトする、"
        "ということが、報告されています。\n他の宛先への通信は、正常です。\n"
        "これは、意図された動作ではありません。"
        "示されているところの出力を、参照してください。",
    "wrong_tag_filter":
        "過去に、経路の再注入に対する対策が、実装された、という記録が、"
        "残されています。\nしかしながら、定期の監査において、OSPF から RIP へ"
        "戻る方向の経路の広告が、依然として観測されており、また、一方の境界の"
        "ルータからの、支社のネットワークへの経路が、遠回りになっています。\n"
        "到達そのものは、可能です。"
        "示されているところの出力を、参照してください。",
    "half_fix":
        "過去の障害への対応として、対策が実施された、ということが、記録されて"
        "います。\nしかしながら、一方の境界のルータからの、支社のネットワーク"
        "への経路が、遠回りのままである、ということが、報告されています。\n"
        "到達そのものは、可能です。"
        "示されているところの出力を、参照してください。",
    "stale_filter":
        "到達性に関する問題は、報告されていません。\nしかしながら、支社側の"
        "ルータにおいて、本社側への経路が、一方の境界に偏っており、設計どおり"
        "の冗長が、確認されることができません。\n"
        "示されているところの出力を、参照してください。",
}


def question_md_riploop(d, plan, choices, collected, stamp, sites=None,
                        blind=False, reqs=None, style="prose", form="fix"):
    n = d["names"]
    v0, v1, r6 = d["branch"][0], d["branch"][1], n["RT06"]
    state, cfg = [], []
    for chk in plan["checks"]:
        body = collected.get((chk["node"], chk["command"]), "(未収集)")
        if chk.get("optional") and _bad(body):
            continue
        if chk["command"].startswith("show ip route"):
            body = _trim_route_table(body)
        block = f"```\n{chk['node']}# {chk['command']}\n{body.strip()}\n```"
        (cfg if chk["command"].startswith("show running-config")
         else state).append(block)
    opts = render_options(choices, style)
    ask = ("この問題を解決し、そして、示されているところのすべての要件が満た"
           "されることを確実にするために、適用されなければならない構成は、"
           "どれですか。(1つを選択してください)" if form == "fix" else
           "示されているところの事象を説明しているものとして、最も適切なものは、"
           "どれですか。(1つを選択してください)")
    if form == "select2":
        # ★BL-120 #8(keep_ask で不親切化後も原文が残る)
        ask = ("この問題を解決し、そして、示されているところのすべての要件が"
               "満たされることを確実にするために、適用されなければならない構成の"
               "変更は、どれとどれですか。(2つを選択してください)")
    intro = (f"あなたの会社のネットワークは、支社のドメイン(RIP バージョン 2)と、"
             "本社のコアのドメイン(OSPF)とが、2 台の境界のルータによって接続"
             "され、そして、それぞれの境界において、相互の再配送が実施されて"
             "いる、というものです。\n"
             f"支社のネットワーク `{v0}.0/24` および `{v1}.0/24` は、{r6} に"
             "よって、広告されています。\n"
             "どちらの境界が失われた場合においても、通信が継続されることが"
             "できるように、設計されています。\n"
             "ルーティングの設計の詳細は、示されているところの出力から、"
             "読み取られることが、期待されています。")
    symptom = RIPLOOP_SYMPTOM[d["kind"]]
    cfg_sec = ""
    if cfg:
        cfg_sec = f"\n## 設定抜粋\n\n{chr(10).join(cfg)}\n"
    return f"""# 問題 {stamp} : ルーティング到達性の分析

{FIXED_NOTE}

## トポロジ

{terse_jp(intro)}

{messy_mermaid(mermaid_riploop(d, sites, blind=blind))}

{topo_tables_riploop(d, sites, blind=blind)}

## 要件

{chr(10).join(reqs)}

## 現在の状態

{terse_jp(symptom)}

{chr(10).join(state)}
{cfg_sec}
## 設問

{ask}

## 選択肢

{opts}
"""


def answer_md_riploop(d, choices, stamp, master_seed, subseed, prob_id,
                      form="fix"):
    n, k = d["names"], d["kind"]
    hub, b2, b3, r6 = n["RT01"], n["RT02"], n["RT03"], n["RT06"]
    v = d["branch"][0]
    letters = [chr(65 + i) for i in range(len(choices))]
    correct = "・".join(l for l, ch in zip(letters, choices) if ch[1])
    wrongs = "\n".join(f"- **{l}**: {'(正解)' if ch[1] else ch[2]}"
                       for l, ch in zip(letters, choices))
    mech = {
        "seed_loop":
            f"支社網 `{v}.0/24` 系は {r6} が RIP で広告し、両方の境界"
            f"({b2}/{b3})が OSPF へ再配送する。対策(タグ・distance・常識的な "
            "seed metric)が無い素の二点相互再配送のため、(1)一方の境界が、"
            "他方が生成した O E2(AD 110)を RIP(120)より優先し【第1層=AD】、"
            f"(2)それを seed metric 1 で RIP へ再注入するため、{hub} で "
            f"{r6} 方向のネイティブ [120/1] と再注入 [120/1] が**同値の等コスト"
            "**になる【第2層=seed metric】。分散の片割れが境界へ向かい、"
            f"{hub}→境界→OSPF→もう一方の境界→{hub} の定常周回になる。",
        "wrong_tag_filter":
            f"タグ運用は実装済み(RIP 発= {gro.TAG_RIP} / OSPF 発= "
            f"{gro.TAG_OSPF} を set tag)だが、OSPF→RIP の deny エントリが "
            f"`match tag {gro.TAG_TYPO}` を参照しており、実際に経路へ付与されるタグ "
            f"{gro.TAG_RIP} と一致しない。遮断が素通りになり、(1)一方の境界が "
            "O E2(AD 110)のフィードバックを RIP(120)より優先して遠回りになり、"
            "(2)その境界がフィードバックを RIP へ再広告し続ける"
            "(**対策が存在するのに効いていない**のが本題)。"
            "★実測(2026-08-13)= ラボ版の seed metric 1 だと両境界の状態が"
            "入れ替わる振動になるため、紙面盤面は seed 5 で安定化してある。",
        "half_fix":
            f"前任者の対策(タグ+seed metric {gro.SEED_OK}+distance ospf "
            f"external 180)が {b2} で完結している一方、{b3} には distance が"
            f"入っていない。{b3} は {b2} が生成した O E2(AD 110)を RIP(120)"
            "より優先し、支社網宛が OSPF 経由の遠回りになる。タグは両方の境界で"
            "機能しているため、再注入による周回は起きない。",
        "stale_filter":
            f"{b2} の router rip に残骸の `distribute-list 10 out`"
            f"(access-list 10 = deny any)が残っており、{b2} からの RIP の広告"
            f"(再配送経路もネイティブの経路も)がすべて抑止される。{hub} は"
            f"本社側の経路を {b3} 経由のみで学習し、片系依存になる"
            f"({b2} 自身の Loopback さえ {b3} 経由で学習される)。",
    }[k]
    seikai = {
        "seed_loop":
            f"(cause 形専用)是正の定石は、出自タグ両方向+seed metric "
            f"{gro.SEED_OK}+`distance ospf external 180` を**両方の境界**に"
            "入れる(GEN-REDISTRO の模範解と同一)。",
        "wrong_tag_filter":
            f"{b2} と {b3} の両方で `route-map OSPF2RIP deny 10` の match tag "
            f"を {gro.TAG_RIP} へ修正する(タグ設計を意図どおりに機能させる)。",
        "half_fix":
            f"{b3} に `distance ospf external 180` を投入し、対策を両方の境界で"
            "完成させる。",
        "stale_filter":
            f"{b2} の `distribute-list 10 out` と access-list 10 の残骸を"
            "撤去する。",
    }[k]
    verify = {
        "seed_loop": [
            f"{hub}: `show ip route {v}.0` の候補が {r6} 方向の1本になること"
            "(是正後)。",
            f"OSPF 側の任意のルータから `traceroute {v}.1` が {r6} まで"
            "一直線に届くこと。"],
        "wrong_tag_filter": [
            "是正後、O E2 側だった境界の経路詳細から `Advertised by rip` の"
            "行が消えること(再広告の停止)。",
            f"{hub} が受信する {v}.0/24 の RIP 広告が {r6} 方向の1本になる"
            "こと。※境界の O E2 選好(遠回り)自体は AD の層の問題として残る"
            "(完全な健全形には distance ospf external 180 も要る=定石)。"],
        "half_fix": [
            f"{b3}: `show ip route {v}.0` が R(RIP)・{hub} 方向へ入れ替わる"
            "こと。",
            f"{b3}: `traceroute {v}.1` が {hub} 経由の最短になること。"],
        "stale_filter": [
            f"{hub}: `show ip route {d['lo']['RT04']}` が両方の境界 via の"
            "等コスト2本に戻ること。",
            f"{hub}: {b2} の Loopback({d['lo']['RT02']})を {b2} 直行で学習"
            "すること。"],
    }[k]
    vtxt = "\n".join(f"- {x}" for x in verify)
    return f"""# 解答 {stamp}

## 正解

**{correct}**

## 仕込んだ状態

- 種別: `riploop/{k}` — RIP⇄OSPF 二点相互再配送の「対策が効いていない」型
  (GEN-REDISTRO 盤面の紙面化・BL-116)
- 出題形式: {form}
- 機構: {mech}
- 正解法: {seikai}
- 生成: `gen_paper_mcq.py --shape riploop --seed {master_seed}`
  (sub-seed {subseed} / 展開パック {prob_id}・撤収済)

## 各選択肢の判定

{wrongs}

## 検証コマンドと期待される出力

{vtxt}

## ENARSI ブループリント

- 1.0 Layer 3 Technologies — Troubleshoot redistribution between any pair of
  routing protocols / route filtering
- 同 — AD・経路タグ・distribute-list による再配送ループ防止と、その運用上の劣化

## 教育核心

ring(AD 反転)・mploop(同AD・メトリック差)と違い、この形は**対策そのものは
構成に存在する**(あるいは存在した痕跡がある)。読み筋は、症状の型で層を
当てること — **周回(TTL 超過)**ならタグ/seed の層、**遠回り**なら選好(AD)の層、
**偏り**なら広告の抑止。そのうえで「対策が機能している証拠」(match tag の一致・
適用の範囲・残置物)を、config と `show route-map` / `show ip protocols` で
突き合わせる。二点相互再配送の対策は**両方の境界に対**で入って初めて完成する。
"""


# --------------------------------------------------------------------------
# shape=pbr — PBR×ワイルドカードACL(gen_paper_pbr 流用・BL-081)
# --------------------------------------------------------------------------
def pick_draw_pbr(qseed, kind):
    """一意性検証(verify_choices)に通る draw を決定的に探索。"""
    for kk in range(200):
        s = qseed + kk * 131
        try:
            return s, gpp.draw(random.Random(s), kind=kind)
        except ValueError:
            continue
    raise SystemExit(f"pbr kind={kind} が成立する seed が見つかりません({qseed})")


# --------------------------------------------------------------------------
# shape=acl — ACL 単独読解 (gen_paper_acl 流用・BL-106)
# ★紙面専用: 挙動は実機確定表(poc/acl/README.md)の写像モデルから決定的に生成。
# --------------------------------------------------------------------------
def pick_draw_aclv6(qseed, kind, forms=None, worlds=None):
    ws = [w for w in (worlds or []) if w in gp6.worlds_for(kind)] or None
    for kk in range(400):
        s = qseed + kk * 151
        try:
            d = gp6.draw(random.Random(s), kind=kind,
                         world=(random.Random(s ^ 0x5A).choice(ws)
                                if ws else None))
        except ValueError:
            continue
        if not forms or (set(forms) & set(gp6.forms_for(d))):
            return s, d
    raise SystemExit(f"aclv6 kind={kind} forms={forms} worlds={worlds} が"
                     f"成立する seed が見つかりません({qseed})")


def aclv6_requirements(d, rnd):
    m = d["m"]
    tg = "、".join(f"`{gp6.net6(d, o)}/64`" for o in d["target"])
    # ★BL-121: 排他の担い手が世界ごとに違う。
    #   「のみ」を付ける= exact系/lean_only(のみが排他を担う)。
    #   付けない= one_line(正解の /62 集約が4本目を通すため「のみ」と矛盾する
    #   =従来からの潜在的な緊張を今回解消)・lean_hole(名指し禁止網が排他を担う)。
    only = "のみ" if d["world"] not in ("one_line", "lean_hole") else ""
    core = [f"{m['DUT']} において、{tg} のネットワークからの通信{only}が、"
            f"`{d['srv_host']}` の TCP ポート {d['port']} に到達できなければなりません。"]
    if d["fourth_forbidden"]:
        core.append(f"`{gp6.net6(d, d['fourth'])}/64` からの通信は、"
                    "許可されてはなりません。")
    core.append(f"`{gp6.net6(d, d['outsider'])}/64` からの通信は、"
                "許可されてはなりません。")
    core.append({"one_line": "アクセス・リストのエントリは、1行で構成されなければ"
                             "なりません。",
                 "exact_no_deny": "対象としていないネットワークが、一致の対象に"
                                  "含まれてはなりません。また、拒否のエントリを"
                                  "使用してはなりません。",
                 "exact_min": "対象としていないネットワークが、一致の対象に"
                              "含まれてはなりません。また、エントリの行数は、"
                              "最小でなければなりません。",
                 # ★BL-121 リーン世界: 明文の非包含なし。deny 禁止1点のみ。
                 "lean_only": "拒否のエントリを使用してはなりません。",
                 "lean_hole": "拒否のエントリを使用してはなりません。",
                 }[d["world"]])
    core += rnd.sample([x for x in REQ_DECOYS if "スタティック" not in x], 1)
    rnd.shuffle(core)
    return finalize_reqs(core, rnd)


def aclv6_evidence(d, rnd, form):
    """★select 形では現在の ACL を出さない(これから書く行を選ぶ形のため)。"""
    m = d["m"]
    if form == "select":
        return [], []
    state, cfg = [], []
    state.append(f"```\n{m['DUT']}# show ipv6 access-list\n"
                 + gp6.show_text(d) + "\n```")
    if form == "cause":
        rows = ["観測 | サーバへの到達", "--- | ---"]
        for text, ok in gp6.read_items(d):
            rows.append(f"{text} | {'到達可' if ok else '到達不可'}")
        state.append("\n".join(rows))
        # ★隣接の状態は近隣探索が落ちる故障(v6_explicit_deny_nd)の**指紋**。
        #   常に出す(壊れている盤面だけ出すと、表の有無が道標になる)。
        state.append(f"```\n{m['DUT']}# show ipv6 neighbors\n"
                     + gp6.neighbor_text(d) + "\n```")
    cfg.append(f"```\n{m['DUT']}# show running-config | section "
               f"ipv6 access-list|traffic-filter\n"
               + (gp6.config_text(d) + "\n" if gp6.config_text(d) else "")
               + f"interface Ethernet0/0\n"
               f" ipv6 traffic-filter {d['acl_name']} in\n```")
    return state, cfg


def question_md_aclv6(d, blocks, choices, stamp, form="cause", reqs=None,
                      style="prose"):
    m = d["m"]
    state_blocks, cfg_blocks = blocks
    if reqs is None:
        reqs = aclv6_requirements(d, random.Random(0))
    if form == "cause":
        q = ("この事象の原因である可能性が、最も高いものは、どれですか。"
             "(1つを選択してください)")
    elif form == "select":
        q = ("示されているところのすべての要件を満たすものは、どれですか。"
             "(1つを選択してください)")
    elif form == "counter":
        q = (f"{d['_counter_probe']['text']} が処理されるとき、"
             "一致のカウンタが増加するのは、どの行ですか。(1つを選択してください)")
    else:
        want = d.get("_read_want", 1)
        subj = ("転送されるもの" if d.get("_read_polarity") == "pass"
                else "破棄されるもの")
        q = (f"示されているところの構成において、{subj}は、どれですか。"
             f"({'2つ' if want == 2 else '1つ'}を選択してください)")
    opts = render_options(choices, style)
    intro = (f"ある企業のネットワークにおいて、{m['DUT']} は、顧客の側の"
             "ネットワークと、サーバの側のネットワークとの間に配置されており、"
             "IPv6 によって運用されています。")
    body_state = "\n".join(state_blocks) if state_blocks else ""
    sec_state = f"## 現在の状態\n\n{body_state}\n" if body_state else ""
    sec_cfg = f"## 設定抜粋\n\n{chr(10).join(cfg_blocks)}\n" if cfg_blocks else ""
    return f"""# 問題 {stamp} : IPv6 のトラフィック・フィルタの分析

{FIXED_NOTE}

## トポロジ

{terse_jp(intro)}

{mermaid_acl_chain(m)}

## 要件

{chr(10).join(reqs)}

{sec_state}{sec_cfg}## 設問

{q}

## 選択肢

{opts}
"""


def answer_md_aclv6(d, choices, stamp, master_seed, subseed, form):
    letters = [chr(65 + i) for i in range(len(choices))]
    correct = ", ".join(l for l, c in zip(letters, choices) if c[1])
    wrongs = "\n".join(f"- **{l}**: {'(正解)' if c[1] else c[2]}"
                        for l, c in zip(letters, choices))
    kind_note = {
        "v6_prefix_too_short": "プレフィックス長が短く、対象外まで許可している",
        "v6_prefix_too_long": "プレフィックス長が長く、対象の一部が漏れている",
        "v6_wildcard_habit": "★IPv4 の癖でワイルドカードを書き、その行が受理されずに"
                             "存在していない",
        "v6_undef_ref": "★未定義の参照 → 全許可(IPv6 では空のリストは保持されないので"
                        "「空」と同一の状態)",
        "v6_order_shadow": "先行の広い permit が後続を影にしている",
        "v6_explicit_deny_nd": "★★末尾に明示の `deny ipv6 any any` を書いたため、"
                               "暗黙の `permit icmp any any nd-na` / `nd-ns` が失われ、"
                               "近隣探索ごと落ちて隣接が解決できない"
                               "(`show ipv6 neighbors` が INCMP)",
    }[d["kind"]]
    world_note = {"one_line": "1行で書く", "exact_no_deny": "過剰許可なし＋deny 禁止",
                  "exact_min": "過剰許可なし＋行数最小",
                  "lean_only": "★リーン要件(BL-121)= 非包含の明文なし。"
                               "「のみ」+deny 禁止から排他を導出させる(読解型)",
                  "lean_hole": "★リーン要件・穴配置(BL-121)= 「のみ」も無し。"
                               "名指し禁止網(4本目)が集約の踏み絵(計算型)",
                  }[d["world"]]
    lean_note = ""
    if d["world"] == "lean_only":
        lean_note = ("\n- 導出チェーン: deny 禁止 ⇒ permit 一致=通過 ⇒ "
                     "「のみ」⇒ 対象外を一致対象に含められない(/62 は4本目を"
                     "通すので失格)。明文の非包含要件は deny 許可世界でしか"
                     "非冗長でない、が本世界の主題。")
    elif d["world"] == "lean_hole":
        lean_note = ("\n- 導出チェーン: 排他の明文は無い。名指しの禁止網"
                     "(4本目=対象の直後)を踏まずに3対象を被覆できるのは"
                     "正確被覆のみ(/62・/61 は禁止網を踏む)。各候補の"
                     "プレフィックスが禁止網を覆うかのビット計算が本題。")
    return f"""# 解答 {stamp}

## 正解

**{correct}**

## 仕込んだ状態

- 種別: `aclv6/{d['kind']}` — {kind_note}
- 要件世界: {world_note}
- 出題形: {form}{lean_note}
- 生成: `gen_paper_mcq.py --shape aclv6 --seed {master_seed}` (sub-seed {subseed})

## 各選択肢の判定

{wrongs}

## ★IPv4 との差分(BL-106 P3 実測・poc/acl/README.md §14)

1. **ワイルドカードは使えない**。`permit ipv6 2001:DB8:x::/64 0.0.3.255 any` は
   `% Invalid input detected` で拒否され、**その行は存在しないまま**になる。
   指定は**プレフィックス長**で行う。
2. 適用は `ip access-group` ではなく **`ipv6 traffic-filter`**。
3. **`show` では `sequence` が行末**に出るが、**running-config では行頭**に出る。
4. **`resequence` に相当するコマンドが無い**。
5. **空のリストは保持されない**（作っても `show` にも running-config にも現れない）。
   したがって IPv6 では「未定義」と「空」は**同一の状態**である。
6. ★★**末尾には暗黙で `permit icmp any any nd-na` / `permit icmp any any nd-ns` が
   存在する**。したがって**明示的に `deny ipv6 any any` を記述すると、その暗黙の許可が
   失われ、近隣探索ごと落ちて隣接が解決できなくなる**（`show ipv6 neighbors` が
   **INCMP**・リンク層アドレスが `-` になる）。回復させるには、明示の拒否の**手前に**
   `permit icmp any any nd-ns` および `permit icmp any any nd-na` を記述する。

## ENARSI ブループリント

- 3.2.b IPv6 トラフィック・フィルタ
"""


def pick_draw_acl(qseed, kind, forms=None, worlds=None):
    """★forms を指定すると、**その形が成立する盤面**が出るまで sub-seed を進める。
    (形は盤面ごとに成立可否が変わる= gpl.forms_for)。
    ★worlds を指定すると要件世界も絞る(その種が持たない世界は無視する)。"""
    ws = [w for w in (worlds or []) if w in gpl.worlds_for(kind)] or None
    for kk in range(400):
        s = qseed + kk * 149
        try:
            d = gpl.draw(random.Random(s), kind=kind,
                         world=(random.Random(s ^ 0x5A).choice(ws)
                                if ws else None))
        except ValueError:
            continue
        if not forms or (set(forms) & set(gpl.forms_for(d))):
            return s, d
    raise SystemExit(f"acl kind={kind} forms={forms} worlds={worlds} が"
                     f"成立する seed が見つかりません({qseed})")


def acl_topo(d):
    """★BL-109 以降はインターフェイス名を図に出す。

    要件文が `Ethernet<s>/0` を名指しするので、どの IF が顧客の側なのかが
    図から読めないと適用点の設問が成立しない。
    """
    m, o = d["m"], f"{d['oct1']}.{d['oct2']}"
    fig = [mermaid_acl_chain(m, mgmt=(d["role"] == "filter"))]
    rows = ["| 区間 | 被験デバイス側のインターフェイス | ネットワーク |",
            "|------|----------------------------------|--------------|"]
    if d["role"] != "filter":
        # 適用点を問わないロールでは、従来どおり IF 名を出さない
        rows += [f"| {m['DN']}（顧客の側） ⇔ {m['DUT']} | — | {o}.253.0/24 |",
                 f"| {m['DUT']} ⇔ {m['UP']}（サーバの側） | — | {o}.254.0/24 |"]
    else:
        # ★BL-109: 要件文が IF 名を名指しするので、どれが顧客の側かを必ず示す
        rows += [f"| {m['DN']}（顧客の側） ⇔ {m['DUT']} | `{d['if_dn']}` |"
                 f" {o}.253.0/24 |",
                 f"| {m['DUT']} ⇔ {m['UP']}（サーバの側） | `{d['if_up']}` |"
                 f" {o}.254.0/24 |",
                 f"| {m['DUT']} ⇔ 管理セグメント | `{d['if_mgmt']}` |"
                 f" {o}.{d['mgmt_o3']}.0/24 |"]
    return "\n".join(fig) + "\n\n" + "\n".join(rows)


def acl_apply_block(d):
    """適用点の提示(BL-109)。

    ★filter ロールは `show running-config | section ^interface` に差し替える。
      従来の `| section access-list|access-group|...` は
      **インターフェイス名を出さない**(IOS の section は子行がマッチしても親を
      出さない)ため、適用点を読み取る手段が盤面に存在しなかった。
    ★他ロールは従来形のまま。ただし正規表現から `access-list` を落とす=
      実機は同じ正規表現で **ACL 本体まで出す**(番号付きも running-config では
      `ip access-list extended NNN` 形式)ので、そのままでは提示が実機と食い違う
      (実測 poc/acl §16-1)。
    """
    m = d["m"]
    if d["role"] == "filter":
        return ("```\n"
                f"{m['DUT']}# show running-config | section ^interface\n"
                + "\n".join(gpl.interface_blocks(d)) + "\n```")
    _ents, _is_std, name = gpl.current_entries(d)
    lines = [f"{m['DUT']}# show running-config | section "
             f"access-group|distribute-list|"
             f"verify unicast|ip nat|access-class|class-map",
             " " + gpl.ROLE_APPLY[d["role"]].format(n=name)]
    return "```\n" + "\n".join(lines) + "\n```"


def acl_evidence(d, rnd, form):
    """紙面に出すブロック群。select 形では**現在の ACL を出さない**
    (これから書くべき行を選ぶ形なので、既設の誤りは提示物に含めない)。

    ★apply 形(BL-109 段B)は構築系= **まだ壊れていない**ので症状を出さない。
      出すのは「書けている ACL」と「まだどこにも適用されていない IF 構成」の2つ。
    """
    m = d["m"]
    state, cfg = [], []
    if form == "select":
        # ★est_build(復路用リストを書く構築系)は、**往路用リストと適用の状態**を
        #   見せないと「どちら向きのリストを書くのか」が決まらない。
        if d["kind"] in gpl.EST_BUILD_KINDS:
            return ([f"```\n{m['DUT']}# show ip access-lists\n"
                     f"{gpl.show_acl_text(d)}\n```"],
                    [acl_apply_block(d)])
        return state, cfg
    if form == "apply":
        return ([f"```\n{m['DUT']}# show ip access-lists\n"
                 f"{gpl.show_acl_text(d)}\n```"],
                [acl_apply_block(d)])
    acl_txt = gpl.show_acl_text(d)
    if acl_txt:
        state.append(f"```\n{m['DUT']}# show ip access-lists\n{acl_txt}\n```")
    else:
        # ★未定義のときは実機も**何も出さない**。説明文を足さないこと
        #   (BL-088 の不変条件= 出力ブロックに実機が出さない文字列を入れない)。
        state.append(f"```\n{m['DUT']}# show ip access-lists\n```")
    cfg.append(acl_apply_block(d))
    # ★症状そのものを観測に出す(BL-103 ③の教訓=「観測に現れない故障」を作らない)。
    #   read / counter 形は症状表が答えそのものになるので出さない。
    if form in ("cause", "patch", "fix"):
        state.append(acl_symptom_block(d))
    return state, cfg


def acl_evidence_lead(d):
    """★evidence 形は**候補の仮説を明示する**(AAA の evidence 形と同じ)。

    これが無いと、解答の理由文が「候補を2つまでしか絞り込めない」と言っているのに
    **その候補集合が問題文に存在しない**ことになる(出題 20260811-016 で発覚)。
    正解の種が先頭に来ないよう、提示順は盤面から決定的に並べ替える。
    """
    hyps = gpl.evidence_hyps(d)
    shown = sorted(hyps, key=lambda k: zlib.crc32(f"{d['kind']}/{k}".encode()))
    joined = " と ".join(f"**{gpl.CLAIMS[k]}**" for k in shown)
    return ("要求されているところの動作が、得られていない、ということが、"
            f"報告されています。原因として、{joined} の {len(shown)} つが、"
            "想定されています。機器の構成は、まだ取得されていません。")


def acl_evidence_blocks(d, rnd):
    """evidence 形= **候補の仮説＋症状だけ**を出す。構成を出すと仮説が割れてしまう
    (どの出力を取りに行くかを問う形なので、答えになる出力は提示しない)。"""
    return [acl_evidence_lead(d), acl_symptom_block(d)], []


def acl_logread_blocks(d, rnd):
    """logread 形= ACL と syslog を出す。★log の有無が読解の鍵になる。"""
    m = d["m"]
    name, ents, _lg = gpl.logread_board(d)
    acl = [f"Extended IP access list {name}"]
    for e in ents:
        line = "    " + gpl._render_entry(e, False)
        if e["seq"] in _lg:
            line += " log"
        acl.append(line)
    logs = gpl.logread_lines(d)
    state = ["```\n" + f"{m['DUT']}# show logging | include SEC-6\n"
             + "\n".join(logs) + "\n```"]
    cfg = ["```\n" + f"{m['DUT']}# show ip access-lists {name}\n"
           + "\n".join(acl) + "\n```"]
    return state, cfg


def acl_symptom_block(d):
    """症状の観測。★判定と同じ関数(gpl.read_items)から描く= 提示と判定の一本化。"""
    m = d["m"]
    if d["role"] != "routefilter":
        col, tw, fw, _s1, _s2 = gpl.read_labels(d)
        rows = [f"観測 | {col}", "--- | ---"]
        for text, ok in gpl.read_items(d):
            rows.append(f"{text} | {tw if ok else fw}")
        return "\n".join(rows)
    out = [f"```\n{m['DUT']}# show ip route eigrp | begin Gateway",
           "Gateway of last resort is not set", ""]
    shown = [(d["nb_up"], o, 24) for o in d["target"]] + \
            [(d["nb_dn"], d["target"][0], 28), (d["nb_up"], d["outsider"], 24)]
    kept = [(adv, o, pl) for adv, o, pl in shown if gpl.route_kept(d, adv, o, pl)]
    if kept:
        o2 = f"{d['oct1']}.{d['oct2']}.0.0"
        out.append(f"      {o2}/16 is variably subnetted, "
                   f"{len(kept)} subnets, {len({p for _a, _o, p in kept})} masks")
        for adv, o, pl in kept:
            out.append(f"D        {gpl.net(d, o)}/{pl} [90/409600] "
                       f"via {adv}, 00:04:11, Ethernet0/1")
    out.append("```")
    return "\n".join(out)


def acl_requirements_apply(d, rnd):
    """★apply 形(BL-109 段B)。「どちら向きの通信を絞るのか」が世界で入れ替わり、
    それによって**正解のインターフェイスが反転**する。

    制約「不要なトラフィックは可能なかぎり早い段階で破棄する」は常時1行入れる=
    出口側に置く解も意味的には成立してしまうため(実測 poc/acl §16-5 (iv))。
    """
    m = d["m"]
    # ★src_server 以外は「ネットワーク」なので /24 を付ける(family の他の要件文と揃える)
    _sfx = "" if d["world"] == "src_server" else "/24"
    hosts = "、".join(f"`{h}{_sfx}`" for h in gpl.place_hosts(d))
    if d["world"] == "deny_to_mgmt":
        # ★定石から外れる世界= 標準 ACL は送信元しか見ないので、
        #   入口(顧客側の in)に置くとサーバ宛まで巻き添えになる。
        #   「早い段階で破棄」の制約は**入れない**(正解と矛盾する)。
        mseg = f"{d['oct1']}.{d['oct2']}.{d['mgmt_o3']}.0/24"
        core = [f"{hosts} のネットワークから、管理のためのセグメントである "
                f"`{mseg}` への通信は、拒否されなければなりません。",
                f"{hosts} のネットワークから、サーバの側のネットワークへの通信には、"
                "影響を与えてはなりません。",
                f"上記以外のネットワークから `{mseg}` への通信には、"
                "影響を与えてはなりません。",
                "示されているところのアクセス・リストは、変更されてはなりません。"]
        core += rnd.sample([x for x in REQ_DECOYS if "スタティック" not in x], 1)
        rnd.shuffle(core)
        return finalize_reqs(core, rnd)
    if d["world"] == "src_server":
        core = [f"サーバの側のネットワークから、顧客の側のネットワークへ向かう通信は、"
                f"送信元が {hosts} であるものに限り、許可されなければなりません。",
                "顧客の側のネットワークから、サーバの側のネットワークへ向かう通信には、"
                "影響を与えてはなりません。"]
    else:
        core = [f"顧客の側のネットワークから、サーバの側のネットワークへ向かう通信は、"
                f"送信元が {hosts} のネットワークにあるものに限り、"
                "許可されなければなりません。",
                "サーバの側のネットワークから、顧客の側のネットワークへ向かう通信には、"
                "影響を与えてはなりません。"]
    core.append("示されているところのアクセス・リストは、変更されてはなりません。")
    # ★一意化は文体上の制約ではなく**構造**で行う(BL-109・2026-08-11 の改訂)。
    #   管理セグメントとの通信を要件に入れると、出口側に置く解は
    #   **関係のない通信を巻き添えにする**ので意味的に成立しなくなる。
    mseg = f"{d['oct1']}.{d['oct2']}.{d['mgmt_o3']}.0/24"
    core.append(f"管理のためのセグメントである `{mseg}` と、"
                "顧客の側およびサーバの側のネットワークとの間の通信には、"
                "影響を与えてはなりません。")
    core += rnd.sample([x for x in REQ_DECOYS if "スタティック" not in x], 1)
    rnd.shuffle(core)
    return finalize_reqs(core, rnd)


def acl_requirements_est(d, rnd):
    """★戻り通信の盤面(BL-109 P2-⑤)。要件が**双方向**になる。

    「顧客→サーバのセッションは張れること」と
    「サーバ→顧客の**新規**は許可しないこと」の両立が主題。
    """
    m = d["m"]
    tg = "、".join(f"`{gpl.net(d, o)}/24`" for o in d["target"])
    core = [
        f"{m['DUT']} において、{tg} のネットワークから、サーバである "
        f"`{d['srv_host']}` の TCP ポート {d['port']} への通信は、"
        "セッションを確立できなければなりません。",
        "サーバの側のネットワークから、顧客の側のネットワークへ"
        "**新たに開始される**通信は、許可されてはなりません。",
        f"顧客の側のインターフェイスである `{d['if_dn']}` と、"
        f"サーバの側のインターフェイスである `{d['if_up']}` の双方において、"
        "着信の方向にアクセス・リストが適用されています。",
        "示されているところのアクセス・リストの適用は、"
        "変更されてはなりません。",
    ]
    core += rnd.sample([x for x in REQ_DECOYS if "スタティック" not in x], 1)
    rnd.shuffle(core)
    return finalize_reqs(core, rnd)


def acl_requirements_est_build(d, rnd):
    """★復路用リストを書く構築系。要件は est の観測4本と字面で対応させる。"""
    m = d["m"]
    tg = "、".join(f"`{gpl.net(d, o)}/24`" for o in d["target"])
    core = [
        f"{m['DUT']} において、{tg} のネットワークから、サーバである "
        f"`{d['srv_host']}` の TCP ポート {d['port']} への通信は、"
        "セッションを確立できなければなりません。",
        "サーバの側から**新たに開始される**通信は、"
        "許可されてはなりません。",
        f"当該のサーバの他のポートからの通信、および `{d['other_host']}` "
        "からの通信は、許可されてはなりません。",
        f"往路のアクセス・リストは `{d['if_dn']}` に適用済みです。"
        f"サーバの側のインターフェイスである `{d['if_up']}` に、"
        "着信の方向で適用するアクセス・リストを構成します。",
    ]
    core += rnd.sample([x for x in REQ_DECOYS if "スタティック" not in x], 1)
    rnd.shuffle(core)
    return finalize_reqs(core, rnd)


def acl_requirements(d, rnd, form):
    m = d["m"]
    if d["kind"] in gpl.EST_BUILD_KINDS:
        return acl_requirements_est_build(d, rnd)
    if d["kind"] in gpl.EST_KINDS:
        return acl_requirements_est(d, rnd)
    # ★対象が7本になる世界(nb_*)は列挙すると冗長なので**範囲**で書く。
    #   「ビット境界に載らないレンジ」を扱う世界なので、範囲表記のほうが題意にも合う。
    nb = d["world"] in gpl.NB_WORLDS
    tg = ((f"`{gpl.net(d, d['target'][0])}/24` から "
           f"`{gpl.net(d, d['target'][-1])}/24` までの範囲にあるネットワーク") if nb
          else "、".join(f"`{gpl.net(d, o)}/24`" for o in d["target"])
          + " のネットワーク")
    core = []
    if form == "apply":
        return acl_requirements_apply(d, rnd)
    if d["role"] == "filter":
        # ★★要件は **ACL の形式に追随させる**(BL-101 の教訓=
        #   評価モデルが守る対象と、問題文が要求する対象は字面で一致させる)。
        #   標準 ACL は送信元しか見ないので、宛先やポートを要件に書いてはならない
        #   (書くと「正解の行でも要件を字面どおり満たせない」問題になる)。
        if d["kind"] == "dense_list":
            # ★多エントリ読解は「意図した方針」を要件として述べ、
            #   実際にどう振る舞うかを読ませる(故障の特定ではない)。
            core = [
                f"{m['DUT']} には、社内の複数のネットワークからサーバ "
                f"`{d['srv_host']}` および DNS サーバ `{d['dns']}` へのアクセスを"
                "制御するためのアクセス・リストが構成されています。",
                "アクセス・リストは、示されているところの内容から変更されていません。",
            ]
            rnd.shuffle(core)
            return finalize_reqs(core, rnd)
        # ★BL-121: 「のみ」の有無は世界で決まる。one_line は正解(過剰被覆
        #   キューブ)が4本目を通すため「のみ」と矛盾(従来からの潜在的緊張を解消)。
        #   lean_hole は排他を名指し禁止網だけに担わせるため「のみ」を落とす。
        _only = "のみ" if d["world"] not in ("one_line", "lean_hole") else ""
        if d.get("aclform") == "ext":
            core.append(f"{m['DUT']} において、{tg}からの通信{_only}が、"
                        f"サーバである `{d['srv_host']}` の TCP ポート "
                        f"{d['port']} に到達できなければなりません。")
            core.append(f"当該のサーバの他のポート"
                        f"(たとえば TCP ポート {d['other_port']})への通信、"
                        f"および当該のサーバ以外の宛先"
                        f"(たとえば `{d['other_host']}`)への通信は、"
                        "許可されてはなりません。")
        else:
            core.append(f"{m['DUT']} において、{tg}からの通信{_only}が、"
                        "許可されなければなりません。")
        if d["fourth_forbidden"]:
            core.append(f"`{gpl.net(d, d['fourth'])}/24` からの通信は、"
                        "許可されてはなりません。")
        core.append(f"`{gpl.net(d, d['outsider'])}/24` からの通信は、"
                    "許可されてはなりません。")
        _one = "アクセス・リストのエントリは、1行で構成されなければなりません。"
        w = {"one_line": _one,
             # ★ワイルドカードの組み立てが主題の世界。要件文は**列挙のまま**にして
             #   「偶数だけ」「飛び地」といった性質は**受験者に気付かせる**
             #   (性質を書くと組み立ての手掛かりを与えすぎる)。
             "wc_even": _one, "wc_odd": _one, "wc_split": _one,
             "wc_block": _one,
             # ★1行では書けないレンジ。deny を使ってよいかで正解が反転する。
             "nb_min": "対象としていないネットワークが、一致の対象に"
                       "含まれてはなりません。また、エントリの行数は、"
                       "最小でなければなりません。",
             "nb_no_deny": "対象としていないネットワークが、一致の対象に"
                           "含まれてはなりません。拒否のエントリを使用しては"
                           "なりません。また、エントリの行数は、"
                           "最小でなければなりません。",
             "exact_no_deny": "対象としていないネットワークが、"
                              "一致の対象に含まれてはなりません。"
                              "また、拒否のエントリを使用してはなりません。",
             "exact_min": "対象としていないネットワークが、"
                          "一致の対象に含まれてはなりません。"
                          "また、エントリの行数は、最小でなければなりません。",
             # ★BL-121 リーン世界: 明文の非包含なし。deny 禁止1点のみ。
             "lean_only": "拒否のエントリを使用してはなりません。",
             "lean_hole": "拒否のエントリを使用してはなりません。",
             }[d["world"]]
        core.append(w)
        # ★適用点の要件(BL-109)。これが無いと「どこにどの向きで付いているべきか」の
        #   基準が盤面に存在せず、適用点の故障が判定できない。
        #   全ての filter 盤面に入れる(適用点の故障のときだけ足すと目印になる)。
        core.append(f"アクセス・リストは、顧客の側のインターフェイスである "
                    f"`{d['if_dn']}` において、着信の方向に適用されなければ"
                    "なりません。")
    elif d["role"] in ("copp", "urpf", "nat", "vty"):
        goal = {
            "copp": f"{m['DUT']} において、管理のためのトラフィックが、"
                    "意図されたクラスにおいて処理されなければなりません。",
            "urpf": f"{m['DUT']} において、着信インターフェイスと一致しない送信元を"
                    "持つところのトラフィックが、破棄されなければなりません。",
            "nat": f"{m['DUT']} において、{tg}からの通信のみが、"
                   "アドレスの変換の対象とされなければなりません。",
            "vty": f"{m['DUT']} への管理のための接続は、"
                   f"{tg}からのみ、受理されなければなりません。",
        }[d["role"]]
        core.append(goal)
        core.append({"protect_mgmt": "管理のための端末からの接続および運用に、"
                                     "影響を与えてはなりません。",
                     "least_change": "変更は、必要最小限に留められなければなりません。",
                     }[d["world"]])
    else:
        core.append(f"{m['DUT']} は、{tg}のルートのみを、"
                    "ルーティング・テーブルに保持しなければなりません。")
        w = {"prefixlen_no_rm": "プレフィックスの長さが異なるルートは、"
                                "区別して扱われなければなりません。"
                                "ルート・マップを使用してはなりません。",
             "prefixlen_via_rm": "プレフィックスの長さが異なるルートは、"
                                 "区別して扱われなければなりません。"
                                 "プレフィックス・リストを使用してはなりません。",
             "by_neighbor": "フィルタリングは、ルートを広告している"
                            "ネイバーに基づいて、行われなければなりません。",
             "keep_others": "上記以外のルートの受理には、"
                            "影響を与えてはなりません。",
             }[d["world"]]
        core.append(w)
    core += rnd.sample([x for x in REQ_DECOYS if "スタティック" not in x], 1)
    rnd.shuffle(core)
    return finalize_reqs(core, rnd)


def acl_requirements_patch(d, rnd):
    """★patch は要件と判定の対象を**字面で一致**させる(BL-101 の教訓=
    「評価モデルが守る対象と、問題文が要求する対象は一致していなければならない」)。
    判定に使う観測集合(gpl.patch_targets)そのものを要件文に書く。"""
    m = d["m"]
    keep = "、".join(f"`{gpl.net(d, o)}/24`" for o in d["target"])
    core = [
        f"`{gpl.net(d, d['outsider'])}/24` からの通信は、"
        f"{m['DUT']} において拒否されなければなりません。",
        f"{keep} からの通信には、影響を与えてはなりません。",
        "既存のエントリを、削除または変更してはなりません"
        "(追加のみが認められています)。",
    ]
    rnd.shuffle(core)
    return finalize_reqs(core, rnd)


def acl_requirements_fix(d, rnd):
    """★fix も同様に、残すルート・落とすルートを**判定に使う集合そのもの**で書く。"""
    m = d["m"]
    keep = [f"`{gpl.net(d, o)}/{pl}`" for _a, o, pl, k in gpl.fix_routes(d) if k]
    drop = [f"`{gpl.net(d, o)}/{pl}`" for _a, o, pl, k in gpl.fix_routes(d)
            if not k]
    core = [
        f"{m['DUT']} は、{'、'.join(keep)} のルートを、"
        "ルーティング・テーブルに保持しなければなりません。",
        f"{'、'.join(drop)} のルートは、受理されてはなりません。",
    ]
    if d["world"] == "prefixlen_no_rm":
        core.append("プレフィックスの長さが異なるルートは、"
                    "区別して扱われなければなりません。"
                    "ルート・マップを使用してはなりません。")
    elif d["world"] == "prefixlen_via_rm":
        core.append("プレフィックスの長さが異なるルートは、"
                    "区別して扱われなければなりません。"
                    "プレフィックス・リストを使用してはなりません。")
    else:
        core.append("フィルタリングは、ルートを広告しているネイバーに基づいて、"
                    "行われなければなりません。")
    rnd.shuffle(core)
    return finalize_reqs(core, rnd)


def question_md_acl(d, blocks, choices, stamp, form="cause", reqs=None,
                    style="prose"):
    m = d["m"]
    state_blocks, cfg_blocks = blocks
    if reqs is None:
        reqs = acl_requirements(d, random.Random(0), form)
    if form == "cause":
        q = ("この事象の原因である可能性が、最も高いものは、どれですか。"
             "(1つを選択してください)")
    elif form == "compare":
        cp = d["_compare"]
        body = "\n".join(f"{i}. {t}" for i, t in enumerate(cp, 1))
        q = (f"次の{len(cp)}つの通信について、示されているところの構成において"
             "正しく述べているものは、どれですか。(1つを選択してください)\n\n"
             + body)
    elif form == "counter":
        pr = d["_counter_probe"]["text"]
        q = (f"{pr} が処理されるとき、一致のカウンタが増加するのは、どの行ですか。"
             "(1つを選択してください)")
    elif form == "patch":
        q = ("既存のエントリを変更することなく、1つのエントリを追加することによって、"
             "示されているところの要件を満たすものは、どれですか。"
             "(1つを選択してください)")
    elif form == "fix":
        q = ("示されているところのすべての要件が満たされることを確実にするために、"
             "適用されなければならない構成は、どれですか。(1つを選択してください)")
    elif form == "evidence":
        q = ("この事象の原因を特定するために、次に取得するべき出力として、"
             "最も多くの候補を除外できるものは、どれですか。(1つを選択してください)")
    elif form == "logread":
        q = ("示されているところの記録および構成から読み取ることができるものは、"
             "どれですか。(2つを選択してください)")
    elif form == "select":
        q = ("示されているところのすべての要件を満たすものは、どれですか。"
             "(1つを選択してください)")
    elif form == "apply":
        q = ("示されているところのすべての要件を満たすためには、"
             "当該のアクセス・リストを、どこに、どの方向に適用しなければ"
             "なりませんか。(1つを選択してください)")
    else:
        want = d.get("_read_want", 1)
        _c, _t, _f, s_true, s_false = gpl.read_labels(d)
        subj = s_true if d.get("_read_polarity") == "pass" else s_false
        n = f"{want}つ"
        q = (f"示されているところの構成において、{subj}は、どれですか。"
             f"({n}を選択してください)")
    opts = render_options(choices, style)
    intro = (f"ある企業のネットワークにおいて、{m['DUT']} は、顧客の側の"
             f"ネットワークと、サーバの側のネットワークとの間に、"
             f"配置されています。")
    if d["role"] == "routefilter":
        intro += (f"{m['DUT']} は、{m['UP']} および {m['DN']} の両方から、"
                  "ルーティング・プロトコルによってルートを学習しています。")
    body_state = ("\n".join(state_blocks) if state_blocks else "")
    sec_state = (f"## 現在の状態\n\n{body_state}\n" if body_state else "")
    sec_cfg = (f"## 設定抜粋\n\n{chr(10).join(cfg_blocks)}\n" if cfg_blocks else "")
    return f"""# 問題 {stamp} : アクセス・リストの分析

{FIXED_NOTE}

## トポロジ

{terse_jp(intro)}

{acl_topo(d)}

## 要件

{chr(10).join(reqs)}

{sec_state}{sec_cfg}## 設問

{q}

## 選択肢

{opts}
"""


def answer_md_acl(d, choices, stamp, master_seed, subseed, form):
    letters = [chr(65 + i) for i in range(len(choices))]
    correct = ", ".join(l for l, c in zip(letters, choices) if c[1])
    wrongs = "\n".join(f"- **{l}**: {'(正解)' if c[1] else c[2]}"
                       for l, c in zip(letters, choices))
    kind_note = {
        "wc_narrow": "ワイルドカードが狭く、対象の一部が一致しない",
        "wc_wide": "ワイルドカードが広く、対象外まで一致する",
        "wc_bits": "非連続ワイルドカードで一致が飛び地になる",
        "mask_as_wildcard": "★ワイルドカード欄にサブネット・マスクを記述"
                            "(実機は受理するが、アドレスが正規化されて別集合になる)",
        "order_shadow": "先行の広い permit が後続を影にする",
        "port_swap": "★拡張 ACL でポートの演算子を**送信元側**に書いた"
                     "(実クライアントの送信元ポートは任意なので一致しない)",
        "proto_ip_not_tcp": "プロトコルが ip なのでポートの制限が効かず、"
                            "同一サーバの他ポートまで通る",
        "dst_any_too_wide": "宛先が any なのでサーバ以外の宛先まで通る",
        "dense_list": "★多エントリ読解(6〜8行)。先行 deny による影・ポート演算子"
                      "(eq/range)・ICMP タイプ・established を1行ずつ突き合わせる",
        "apply_wrong_acl": "★適用点(BL-109)= ACL は2枚あり、`ip access-group` は"
                           "**要件どおりでないほう**を指している",
        "apply_missing": "★適用点(BL-109)= ACL の中身は要件どおりだが、"
                         "どのインターフェイスにも適用されていない → 全許可",
        "est_build": "★戻り通信の**構築系**(BL-109 P2-⑤)= 復路用リストを書く。"
                     "`established` を省くと**送信元ポートを当該サービスに合わせた"
                     "新規接続**まで通る(実測 §17)。一意性は構造から出る"
                     "(4つの観測= セッション成立／サーバ発の新規／別ポートからの戻り／"
                     "別サーバからの戻り)",
        "est_ret_narrow": "★戻り通信(BL-109 P2-⑤)= 復路用リストの範囲が狭く、"
                          "**往路は全部通るのに一部の顧客網だけセッションが張れない**"
                          "(read/compare が成立する唯一の est 種)",
        "est_missing": "★戻り通信(BL-109 P2-⑤・論点14)= 復路用リストに "
                       "`established` の行が無く、**戻りが暗黙の拒否で落ちる**。"
                       "往路は通るのにセッションが張れない(実測 §17)",
        "est_wrong_side": "★戻り通信(BL-109 P2-⑤)= `established` を**往路側**に"
                          "書いた。**SYN には ACK が無いので一致せず**、"
                          "最初のパケットから落ちる(実測 §17 (a))",
        "apply_direction": "★適用点(BL-109 段B)= 同じインターフェイスで**向きだけ逆**"
                           "(顧客側の out)。往路は素通りだが、要件どおりの ACL には"
                           "暗黙の拒否があるので**復路が落ちて疎通しない**(実測 §16-10)",
        "apply_iface_swap": "★適用点(BL-109 段B)= **サーバ側の in** に適用。"
                            "やはり往路には当たらず復路が落ちる",
        "apply_place": "★apply 形(BL-109 段B)= 構築系「どこに・どの向きで適用するか」。"
                       "6択すべてが**実質的な理由**で決まる(2026-08-11 改訂= "
                       "管理セグメントとの通信を要件に入れ、"
                       "出口側の解は**関係のない通信を巻き添えにする**ので落ちる。"
                       "以前は「早い段階で破棄」という文体上の制約で落としていた)。"
                       "★実機ではさらに、出口側に置くと自機の EIGRP hello が"
                       "暗黙の拒否に食われて**25 秒後にルーティングが壊れる**(実測 §16-11)",
        "apply_other_iface": "★適用点(BL-109)= 対象外のインターフェイス"
                             "(管理セグメント側)に適用されている → 全許可",
        "filter_undef_ref": "★適用行が未定義の ACL を指している → 全許可"
                            "(実測 §1。参照しても ACL は自動生成されない)",
        "filter_empty_acl": "★適用されている ACL の中身が空 → 全許可(実測 §2)",
        "std_len_blind": "★標準 ACL はプレフィックス長を区別できない",
        "ext_named_rejected": "★名前付き拡張 ACL は distribute-list に指定できず、"
                              "フィルタ自体が適用されない",
        "ext_src_is_network": "★拡張 ACL の src は「広告元のルータ」であって"
                              "「ネットワーク」ではない",
        "undef_ref": "★未定義の ACL を参照 → 全許可",
        "empty_acl": "★空の ACL → 全許可",
        "copp_deny_to_default": "★CoPP の deny は「通す」ではなく class-default 行き",
        "urpf_undef_exempt": "★uRPF の例外 ACL が未定義 → 全免除(検証が無力化)",
        "nat_deny_scope": "NAT の変換対象を選ぶ ACL で、deny の範囲が広すぎる",
        "vty_wc_wrong": "access-class の許可範囲が管理端末を含んでいない",
    }[d["kind"]]
    world_note = {
        "src_customer": "顧客 → サーバ を絞る(正解= 顧客側の IF の in。"
                        "★出口側は管理セグメントとの通信を巻き添えにするので不可)",
        "src_server": "サーバ → 顧客 を絞る(★正解が反転= サーバ側の IF の in)",
        "deny_to_mgmt": "★定石から外れる世界= 標準 ACL で「顧客→管理セグメントだけ拒否・"
                        "顧客→サーバは維持」。標準は送信元しか見ないので入口では"
                        "巻き添えになり、**宛先側(管理 IF)の out** が唯一解",
        "ret_established": "復路用リストを書く(★`established` が正解・構造で一意)",
        "one_line": "1行で書く(過剰被覆キューブが正解)",
        "wc_even": "★WCトリック= 第3オクテットが**偶数**の4本 → `0.0.6.255`",
        "wc_odd": "★WCトリック= 第3オクテットが**奇数**の4本 → base を +1 して `0.0.6.255`",
        "wc_split": "★WCトリック= **飛び地**2ブロック → **非連続**の `0.0.5.255`",
        "wc_block": "★WCトリック= 連続4本(/22 相当) → `0.0.3.255`(厳密)",
        "nb_min": "★1行では書けないレンジ(7本)・deny 可・行数最小 → "
                  "**過剰被覆＋deny 先行の2行**",
        "nb_no_deny": "★1行では書けないレンジ(7本)・deny 禁止 → "
                      "**大きさの違うキューブ3つに分解**(集約の本題)",
        "exact_no_deny": "過剰許可なし＋deny 禁止(厳密列挙が正解)",
        "exact_min": "過剰許可なし＋行数最小(deny 先行が正解)",
        "lean_only": "★リーン要件(BL-121)= 非包含の明文なし。「のみ」+deny 禁止から"
                     "排他を導出させる(読解型・厳密列挙が正解)",
        "lean_hole": "★リーン要件・穴配置(BL-121)= 「のみ」も無し。名指し禁止網"
                     "(4本目)が集約の踏み絵(計算型・厳密列挙が正解)",
        "prefixlen_no_rm": "長さを区別する(ルート・マップ禁止)→ prefix-list が正解",
        "prefixlen_via_rm": "長さを区別する(prefix-list 禁止)→ ★route-map 経由の拡張 ACL が正解",
        "by_neighbor": "広告元のネイバーに基づいて絞る",
        "keep_others": "他のルートに影響を与えない",
        "protect_mgmt": "管理のための接続・運用に影響を与えない",
        "least_change": "変更は必要最小限",
    }[d["world"]]
    works = (f"(「要件を無視すれば成立する候補」= "
             f"{', '.join(d.get('_select_works', []))} のうち要件適合は1つ)"
             if form == "select" else "")
    return f"""# 解答 {stamp}

## 正解

**{correct}**

## 仕込んだ状態

- 種別: `acl/{d['kind']}`(ロール= {d['role']}) — {kind_note}
- 要件世界: {world_note}{works}
- 出題形: {form}
- 生成: `gen_paper_mcq.py --shape acl --seed {master_seed}` (sub-seed {subseed})

## 各選択肢の判定

{wrongs}

## ★この分野の最重要知見(BL-106 PoC 実測・poc/acl/README.md)

1. **未定義の ACL を参照したときの帰結は、ロールによって違う**。
   インターフェイス(`ip access-group`)・`distribute-list`・uRPF の例外リストは
   **全許可**になる。一方 CoPP の `match access-group` と NAT の `source list` は
   **どれにも一致しない**。**空の ACL も全許可**であり、「暗黙 deny だけが残って
   全断」ではない。
2. ★★**`distribute-list` における拡張 ACL の意味は、参照の経路によって切り替わる**
   (実測 poc/acl §4・§16):
   - **直接指定** `distribute-list <番号> in` …
     **src = ルートを広告してきた隣接ルータ / dst = 広告されたネットワーク**
     (プレフィックスの長さは見ない)
   - **ルート・マップ経由** `distribute-list route-map <名前> in` …
     **src = ネットワーク / dst = サブネット・マスク**(いわゆる教科書の形)。
     こちらには「広告元」の概念が無い。
   同じアクセス・リストでも、**どちらから参照されるかで意味が変わる**。
3. したがって**プレフィックスの長さを区別する手段は2つある**=
   **prefix-list** と、**ルート・マップ経由の拡張 ACL**(`... host 255.255.255.0`)。
   一方、**直接指定の拡張 ACL では長さを区別できない**
   (同じネットワーク・アドレスの /24 と /28 は必ず道連れになる)。
   また **名前付きの拡張 ACL は、先に定義してから参照すると拒否される**が、
   **先に参照してから定義すると受理される**(投入の順序に依存する)。
4. ワイルドカードの欄に**サブネット・マスクを書いても IOS は受理する**が、
   don't care 側のビットがアドレスから落とされるため、
   `10.0.0.0 255.0.0.0` は `0.0.0.0, wildcard bits 255.0.0.0` として扱われる
   (= 「10.x.x.x」ではなく「第2〜4オクテットが 0.0.0 の全アドレス」)。

## ENARSI ブループリント

- 3.2.a IPv4 アクセス・コントロール・リスト(標準/拡張)
- 1.2 ルート・マップ / フィルタリング(distribute-list)
"""


def pick_draw_urpf(qseed, kind):
    for kk in range(200):
        s = qseed + kk * 137
        try:
            return s, gpu.draw(random.Random(s), kind=kind)
        except ValueError:
            continue
    raise SystemExit(f"urpf kind={kind} が成立する seed が見つかりません({qseed})")


def write_pack_pbr(repo, prob_id, d, subseed):
    m = d["m"]
    pdir = f"{repo}/problems/{prob_id}"
    os.makedirs(f"{pdir}/initial", exist_ok=True)
    problem = {"id": prob_id,
               "title": f"机上問題スナップショット(使い捨て) seed={subseed}",
               "exam": "ENARSI", "topics": ["generated", "paper-mcq"],
               "difficulty": 4, "topology": "generated", "access": "ssh",
               "target_nodes": sorted(m.values()), "points": 100,
               "lab": {"links": gpp.lab_links(d)}}
    with open(f"{pdir}/problem.yml", "w", encoding="utf-8") as fh:
        fh.write("# 自動生成 (gen_paper_mcq.py) 机上問題用・撤収後に削除される\n")
        yaml.safe_dump(problem, fh, sort_keys=False, allow_unicode=True)
    for r in d["roles"]:
        with open(f"{pdir}/initial/{m[r]}.cfg.j2", "w", encoding="utf-8") as fh:
            fh.write("\n".join(gpp.render_node(d, r)) + "\n")
    return pdir


def _pbr_site(d, sites, r):
    if not sites:
        return None
    suffix = {"DST": "(本社DC)", "HUB": "(コア)"}.get(r, "")
    return f"{sites[r]}{suffix}"


def pbr_requirements(d, rnd, sites):
    m = d["m"]
    a = _pbr_site(d, sites, "CLA") or m["CLA"]
    b = _pbr_site(d, sites, "CLB") or m["CLB"]
    t_txt = "・".join(f"`172.16.{o}.0/24`" for o in d["T"])
    e_txt = "・".join(f"`172.16.{o}.0/24`" for o in d["E"])
    core = [
        f"{a} および {b} のそれぞれのサイトから、業務のサービスのネットワーク "
        f"{t_txt} へ、到達することができること。",
        f"検証および隔離のためのネットワーク {e_txt} へは、ポリシーによる転送が、"
        "実施されてはなりません(到達が不可能であることが、正しい状態です)。",
        ("ポリシーの対象の指定は、1つのアクセス・リストのエントリによって、"
         "まかなわれなければなりません。"
         if d["world"] == "single" else
         "アクセス・リストは、対象であるところのネットワークのみに、一致させなければ"
         "なりません(対象外を含む指定は、監査に適合しません)。"),
        "PBR が適用されるポイント(インターフェイス)およびネクスト・ホップの設計は、"
        "変更されてはなりません。",
    ]
    core += rnd.sample([x for x in REQ_DECOYS if "静的経路" not in x], 1)
    rnd.shuffle(core)
    return finalize_reqs(core, rnd)


def mermaid_pbr(d, sites=None):
    m = d["m"]
    lines = ["```mermaid", f"graph {d.get('_mmdir', 'LR')}"]
    lo_txt = "<br/>".join(f"172.16.{o}.0/24" for o in d["all_nets"])
    labels = {
        "HUB": f"{m['HUB']}",
        "DST": f"{m['DST']}<br/>{lo_txt}",
        "CLA": f"{m['CLA']}<br/>LAN 192.168.{d['lan_a']}.0/24",
        "CLB": f"{m['CLB']}<br/>LAN 192.168.{d['lan_b']}.0/24",
    }
    for r in d["roles"]:
        site = f"{_pbr_site(d, sites, r)}<br/>" if sites else ""
        lines.append(f'  {m[r]}["{site}{labels[r]}"]')
    seg = f"192.168.{d['seg']}.0/29"
    lines.append(f'  {m["HUB"]} ---|"{seg}<br/>{m["HUB"]}=.1 {m["DST"]}=.2"| {m["DST"]}')
    lines.append(f'  {m["HUB"]} ---|"192.168.{d["lan_a"]}.0/24 (.254)"| {m["CLA"]}')
    lines.append(f'  {m["HUB"]} ---|"192.168.{d["lan_b"]}.0/24 (.254)"| {m["CLB"]}')
    lines.append("```")
    return "\n".join(lines)


def topo_links_pbr(d):
    """pbr のリンク一覧。図からエッジ・ラベルを外した(BL-087)ぶん、
    配線とアドレスはここが正典になる。"""
    m = d["m"]
    return ("リンク一覧:\n```\n"
            + f"  {m['HUB']}(.1) ── {m['DST']}(.2)   192.168.{d['seg']}.0/29\n"
            + f"  {m['HUB']}(.254) ── {m['CLA']}      192.168.{d['lan_a']}.0/24\n"
            + f"  {m['HUB']}(.254) ── {m['CLB']}      192.168.{d['lan_b']}.0/24\n"
            + "```")


def question_md_pbr(d, plan, choices, collected, stamp, sites=None, form="fix",
                    reqs=None, style="prose"):
    m = d["m"]
    state, cfg = [], []
    for chk in plan["checks"]:
        body = collected.get((chk["node"], chk["command"]), "(未収集)")
        if chk.get("optional") and _bad(body):
            continue
        block = f"```\n{chk['node']}# {chk['command']}\n{body.strip()}\n```"
        (cfg if chk["command"].startswith("show running-config") else state).append(block)
    a = _pbr_site(d, sites, "CLA") or m["CLA"]
    b = _pbr_site(d, sites, "CLB") or m["CLB"]
    symptom = (f"{a}のサイトのサービスへの到達可能性が、要件において示されているとおり"
               f"ではない、ということが、報告されています。{b}のサイトは、"
               "要件のとおりに、動作しています。")
    if reqs is None:
        reqs = pbr_requirements(d, random.Random(0), sites)
    if form == "cause":
        q = ("この事象の原因である可能性が、最も高いものは、どれですか。"
             "(1つを選択してください)")
    else:
        q = ("この問題を解決し、そして、示されているところのすべての要件が"
             "満たされることを確実にするために、必要とされる手順は、どれですか。"
             "(1つを選択してください)")
    opts = render_options(choices, style)
    return f"""# 問題 {stamp} : ポリシーによるルーティングのための分析

{FIXED_NOTE}

## トポロジ

{terse_jp(PBR_INTRO)}

{messy_mermaid(mermaid_pbr(d, sites))}

{topo_links_pbr(d)}

## 要件

{chr(10).join(reqs)}

## 現在の状態

{symptom}これは、意図された動作ではありません。示されているところの出力を、参照してください。

{chr(10).join(state)}

## 設定抜粋

{chr(10).join(cfg)}

## 設問

{q}

## 選択肢

{opts}
"""


def answer_md_pbr(d, plan, choices, stamp, master_seed, subseed, prob_id):
    m = d["m"]
    letters = [chr(65 + i) for i in range(len(choices))]
    correct = [l for l, c in zip(letters, choices) if c[1]][0]
    wrongs = "\n".join(f"- **{l}**: {'(正解)' if c[1] else c[2]}"
                        for l, c in zip(letters, choices))
    kind_note = {
        "wc_narrow": "ワイルドカードが狭く対象の一部を取りこぼす(雛型ラボの 0.0.3.255 型)",
        "wc_wide": "ワイルドカードが広く隔離網まで一致(過剰転送)",
        "wc_bits": "非連続ワイルドカード(+16 ビット)で対象外に一致・対象の一部を欠落",
        "acl_dir": "extended ACL の送信元/宛先が逆(何にも一致しない)",
        "rm_no_match": "route-map に match が無く全トラフィックを吸引",
        "match_plist": "PBR で prefix-list を match(match 節が無視され全一致・PoC実測)",
    }[d["kind"]]
    return f"""# 解答 {stamp}

## 正解

**{correct}**

## 注入した故障

- 種別: `pbr/{d['kind']}` — {kind_note}
- 要件世界: {'1エントリ集約' if d['world'] == 'single' else '厳密一致(過剰マッチ禁止)'}
  (「直る候補」= {', '.join(d['_fixers']) or 'addmatch のみ'} のうち要件適合は1つ)
- 対象/隔離: T={{{', '.join(str(o) for o in d['T'])}}} / E={{{', '.join(str(o) for o in d['E'])}}}
  (第3オクテット・被覆はビット展開で機械検証済)
- 生成: `gen_paper_mcq.py --shape pbr --seed {master_seed}`
  (sub-seed {subseed} / 展開パック {prob_id}・撤収済)

## 各選択肢の判定

{wrongs}

## 検証コマンドと期待される出力

- クライアント発 ping: 対象網は `!!!!!`(100%)・隔離網は `U.U.U`(0%・コアが unreachable
  応答)となること。
- {m['HUB']}: `show access-lists` のマッチ数と `show route-map` の
  Policy routing matches が ping 発数に整合すること(0 のままなら match 不成立)。
- 是正後は対象網のみカウンタが増えること。

## ENARSI ブループリント

- 1.0 Layer 3 Technologies — Path control (PBR) / ACL・ワイルドカードマスク

## 教育核心

ワイルドカードは「範囲」でなく**ビットのすくい取り**(0.0.16.255 は {{X, X+16}} だけに
一致する)。PBR は match 不一致なら通常ルーティングに落ちる——本問の構成では
コアが経路を持たないため不達になり、ACL の被覆がそのまま到達性に写る。
また PBR の match に prefix-list を書くと match 節が無視され全トラフィックが
policy 適用される(IOL 17.15 実測)。カウンタ(ACL matches / Policy routing matches)が
切り分けの最短路。
"""


# --------------------------------------------------------------------------
# shape=urpf — uRPF×ACL (gen_paper_urpf 流用・BL-084)
# ★実機展開はしない(紙面専用): 証拠は PoC 実証済みの挙動から決定的に生成する。
#   (verification drops は「未設定なら統計行自体が無い」ため捏造でなく仕様の再現)
# --------------------------------------------------------------------------
def urpf_evidence(d, rnd):
    """紙面に出す show 出力を状態から決定的に組み立てる。"""
    st = gpu.state(d)
    m = d["m"]
    e, a, b = m["EDGE"], m["ISPA"], m["ISPB"]
    ifa, ifb = "Ethernet0/0", "Ethernet0/1"
    n_spoof, n_asym = 10, 10

    def ifblock(name, ip, mode, acl, applied, drops, suppressed):
        L = [f"{name} is up, line protocol is up",
             f"  Internet address is {ip}/30"]
        if applied:
            acl_txt = f" {acl}" if acl else ""
            L += [f"  IP verify source reachable-via {mode.upper()}{acl_txt}",
                  f"   {drops} verification drops",
                  f"   {suppressed} suppressed verification drops"]
        else:
            L.append("  IP verify source reachable-via is disabled")
        return "\n".join(L)

    # ISP-A 側: 対称のみ着信・スプーフ(IF不一致)が来る
    a_drop = n_spoof if gpu.spoof_dropped(d, st, "a") else 0
    # ISP-B 側: 非対称の正規フロー + 完全未広告スプーフ
    b_drop = 0
    b_sup = 0
    if st["b_applied"]:
        if gpu.spoof_dropped(d, st, "b"):
            b_drop += n_spoof
        if not gpu.flow_ok(d, st, "asym"):
            b_drop += n_asym                  # 正規フローまで破棄されている
        elif st["b_mode"] == "rx" and st["b_acl"]:
            b_sup = n_asym                    # ACL 許可= suppressed 側に計上
    blocks = [
        f"```\n{e}# show ip interface {ifa}\n" +
        ifblock(ifa, f"{d['link_a']}.1", st["a_mode"], st["a_acl"], True,
                a_drop, 0) + "\n```",
        f"```\n{e}# show ip interface {ifb}\n" +
        ifblock(ifb, f"{d['link_b']}.1", st["b_mode"], st["b_acl"],
                st["b_applied"], b_drop, b_sup) + "\n```",
    ]
    # 経路表(非対称の根拠: 非対称網は ISP-A 向き・実トラフィックは ISP-B 着信)
    rt = [f"{e}# show ip route | begin Gateway", "Gateway of last resort is not set",
          f"      {d['cust_sym']}.0/24 is subnetted, 1 subnets",
          f"O E2     {d['cust_sym']}.0 [110/20] via {d['link_b']}.2, {ifb}",
          f"      {d['cust_asym']}.0/24 is subnetted, 1 subnets",
          f"O E2     {d['cust_asym']}.0 [110/20] via {d['link_a']}.2, {ifa}"]
    blocks.append("```\n" + "\n".join(rt) + "\n```")
    # ACL(定義されているもの・無ければ「存在しない」ことが読めるよう空出力)
    acl_txt = "\n".join(gpu.acl_blocks(d, st)) or "(出力なし)"
    blocks.append(f"```\n{e}# show access-lists\n{acl_txt}\n```")
    # 構成抜粋
    cfg = [f"interface {ifa}", f" ip address {d['link_a']}.1 255.255.255.252"]
    if st["a_acl"]:
        cfg.append(f" ip verify unicast source reachable-via {st['a_mode']} {st['a_acl']}")
    else:
        cfg.append(f" ip verify unicast source reachable-via {st['a_mode']}")
    cfg += [f"interface {ifb}", f" ip address {d['link_b']}.1 255.255.255.252"]
    if st["b_applied"]:
        if st["b_acl"]:
            cfg.append(f" ip verify unicast source reachable-via {st['b_mode']} "
                       f"{st['b_acl']}")
        else:
            cfg.append(f" ip verify unicast source reachable-via {st['b_mode']}")
    blocks.append(f"```\n{e}# show running-config | section interface\n" +
                  "\n".join(cfg) + "\n```")
    return blocks, st


def urpf_requirements(d, rnd, sites):
    m = d["m"]
    h1, h2 = d["exc_host"], d["exc_host2"]
    core = [
        "エッジのルータの両方のアップリンクのインターフェイスにおいて、"
        "送信元アドレスの検証(anti-spoofing)が、有効にされていなければなりません。",
        f"監視のためのホストである {h1} および {h2} からの、"
        "正規のトラフィックが、破棄されてはなりません。",
        "着信のインターフェイスと一致しない送信元を持つところのトラフィックは、"
        "破棄されなければなりません。",
    ]
    if d["world"] == "host_exception":
        core.append("検証に対する例外は、個々のホストのアドレスに限定して、"
                    "アクセス・リストによって明示的に許可されなければなりません"
                    "(ネットワーク単位での許可は、認められていません)。")
    elif d["world"] == "net_exception":
        core.append("検証に対する例外は、当該のネットワークの単位で、"
                    "アクセス・リストによって許可されなければなりません"
                    "(個々のホストの列挙による運用は、認められていません)。")
    else:
        core.append("例外のリスト(アクセス・リスト)の運用は、"
                    "実施されてはなりません。検証のモードの選択によって対処すること。")
    core += rnd.sample([x for x in REQ_DECOYS if "スタティック" not in x], 1)
    rnd.shuffle(core)
    return finalize_reqs(core, rnd)


def mermaid_urpf(d):
    """uRPF の構成図。エッジ1台＋上流 ISP 2台(2本のアップリンク)。"""
    e, a, b = d["m"]["EDGE"], d["m"]["ISPA"], d["m"]["ISPB"]
    return "\n".join([
        "```mermaid",
        f"graph {d.get('_mmdir', 'TD')}",
        f'  EDGE["{e}<br/>エッジ・被験のデバイス"]',
        f'  ISPA["{a}<br/>ISP-A"]',
        f'  ISPB["{b}<br/>ISP-B"]',
        "  EDGE --- ISPA",
        "  EDGE --- ISPB",
        "```"])


def topo_links_urpf(d):
    """図の正典となるリンク一覧(アップリンクのIFとネットワーク)。"""
    e, a, b = d["m"]["EDGE"], d["m"]["ISPA"], d["m"]["ISPB"]
    return "\n".join([
        "| 区間 | エッジ側インターフェイス | ネットワーク |",
        "|------|--------------------------|--------------|",
        f"| {e} ⇔ {a}（ISP-A） | Ethernet0/0 | {d['link_a']}.0/30 |",
        f"| {e} ⇔ {b}（ISP-B） | Ethernet0/1 | {d['link_b']}.0/30 |"])


def mermaid_acl_chain(m, mgmt=False):
    """ACL 系の直列3台(顧客側 --- 被験デバイス --- サーバ側)の構成図。

    acl / aclv6 で共用する。トポロジ自体は主題ではないので役割だけを示し、
    インターフェイス名とアドレスは直下のリンク一覧(正典)に持たせる。
    mgmt=True で管理セグメントの枝を足す(acl の filter ロール)。
    """
    lines = ["```mermaid", "graph LR",
             f'  DN["{m["DN"]}<br/>顧客の側"]',
             f'  DUT["{m["DUT"]}<br/>被験のデバイス"]',
             f'  UP["{m["UP"]}<br/>サーバの側"]',
             "  DN --- DUT",
             "  DUT --- UP"]
    if mgmt:
        lines += ['  MGMT(["管理セグメント"])', "  DUT --- MGMT"]
    lines.append("```")
    return "\n".join(lines)


def question_md_urpf(d, blocks, choices, stamp, sites=None, form="fix", reqs=None,
                     style="prose"):
    m = d["m"]
    e, a, b = m["EDGE"], m["ISPA"], m["ISPB"]
    state_blocks = blocks[:4]
    cfg_blocks = blocks[4:]
    if reqs is None:
        reqs = urpf_requirements(d, random.Random(0), sites)
    if form == "cause":
        q = ("この事象の原因である可能性が、最も高いものは、どれですか。"
             "(1つを選択してください)")
    elif style == "cli":
        q = ("示されているところのすべての要件が満たされることを確実にするために、"
             "適用されなければならない構成は、どれですか。(1つを選択してください)")
    else:
        q = ("この問題を解決し、そして、示されているところのすべての要件が"
             "満たされることを確実にするために、必要とされる手順は、どれですか。"
             "(1つを選択してください)")
    opts = render_options(choices, style)
    topo = mermaid_urpf(d) + "\n\n" + topo_links_urpf(d)
    return f"""# 問題 {stamp} : 送信元アドレスの検証のための分析

{FIXED_NOTE}

## トポロジ

{terse_jp(URPF_INTRO.format(a=d['cust_sym'], b=d['cust_asym']))}

{topo}

- 監視のためのホスト `{d['exc_host']}` および `{d['exc_host2']}` は、ISP-B を経由して着信します。

## 要件

{chr(10).join(reqs)}

## 現在の状態

いくつかの事象が、報告されています。示されているところの出力を、参照してください。

{chr(10).join(state_blocks)}

## 設定抜粋

{chr(10).join(cfg_blocks)}

## 設問

{q}

## 選択肢

{opts}
"""


def answer_md_urpf(d, choices, stamp, master_seed, subseed):
    letters = [chr(65 + i) for i in range(len(choices))]
    correct = [l for l, c in zip(letters, choices) if c[1]][0]
    wrongs = "\n".join(f"- **{l}**: {'(正解)' if c[1] else c[2]}"
                        for l, c in zip(letters, choices))
    kind_note = {
        "strict_on_asym": "非対称に広告される網の着信 IF に rx(strict) → 正規業務断",
        "loose_everywhere": "両 IF が any → RPF IF 不一致のスプーフが素通り",
        "acl_num_mismatch": "uRPF が参照する ACL 番号と定義された ACL 番号が不一致",
        "acl_wrong_host": "ACL の許可ホストが対象と違う",
        "acl_extended_form": "拡張番号帯・any→host(宛先側)に一致する形",
        "missing_on_uplink": "片側 IF に未適用",
    }[d["kind"]]
    world_note = {"host_exception": "例外はホスト単位の ACL のみ",
                  "net_exception": "例外はネットワーク単位の ACL",
                  "no_acl_ops": "例外リスト運用なし(モード選択で対処)"}[d["world"]]
    return f"""# 解答 {stamp}

## 正解

**{correct}**

## 仕込んだ状態

- 種別: `urpf/{d['kind']}` — {kind_note}
- 要件世界: {world_note}(「直る候補」= {', '.join(d['_works'])} のうち要件適合は1つ)
- 生成: `gen_paper_mcq.py --shape urpf --seed {master_seed}` (sub-seed {subseed})

## 各選択肢の判定

{wrongs}

## 検証コマンドと期待される出力

- `show ip interface <IF>`: `IP verify source reachable-via` の行と、
  **`N verification drops`** の増分。ACL で許可された分は
  `suppressed verification drops` に計上される。
- 正規の非対称フロー(監視ホスト発)の ping が 100% であること。

## ★この分野の最重要知見(BL-027 PoC 実証)

**偽装 ping の「失敗」を根拠にしてはならない。** 経路の無い送信元は uRPF が無くても
echo-reply が戻れず必ず 0% になる。ドロップの証拠は per-IF の
`verification drops` カウンタ一択(未設定なら統計行自体が存在しない)。
また **非対称ルーティング下で rx を無思慮に入れると正規通信が死ぬ**。

## ENARSI ブループリント

- 3.0 Infrastructure Security — uRPF (strict / loose)・ACL
"""


# --------------------------------------------------------------------------
# --------------------------------------------------------------------------
# shape=ospfbgp — OSPF→BGP 再配送の範囲(match オプション)・BL-163
# ★紙面専用: 挙動は実機確定表(poc/ospfbgp/README.md の遷移表)の写像モデル。
# --------------------------------------------------------------------------
def pick_draw_ospfbgp(qseed, kind, worlds=None):
    for k in range(400):
        sd = qseed + k * 157
        rnd = random.Random(sd)
        w = rnd.choice(worlds) if worlds else None
        try:
            d = gob.draw(rnd, kind=kind, world=w)
        except ValueError:
            continue
        return sd, d
    raise SystemExit(f"ospfbgp kind={kind} が成立する seed が見つかりません({qseed})")


def mermaid_ospfbgp(d):
    m = d["m"]
    return "\n".join([
        "```mermaid", "graph LR",
        f'  {m["RCV"]}["{m["RCV"]}<br/>BGP AS {d["asn"]}"]',
        f'  {m["DUT"]}["{m["DUT"]}<br/>BGP AS {d["asn"]} / OSPF {d["pid"]}"]',
        f'  {m["ABR"]}["{m["ABR"]}<br/>OSPF {d["pid"]} (エリア 0 / エリア {d["area"]})<br/>RIP との境界"]',
        f'  {m["EDGE"]}["{m["EDGE"]}<br/>RIP"]',
        f'  {m["RCV"]} ---|"{d["link_bgp"]}/24"| {m["DUT"]}',
        f'  {m["DUT"]} ---|"{d["link_ospf"]}/24"| {m["ABR"]}',
        f'  {m["ABR"]} ---|"{d["link_rip"]}/24"| {m["EDGE"]}',
        "```"])


def ospfbgp_evidence(d, rnd, form):
    m = d["m"]
    blocks = [f"```\n{m['DUT']}# show ip route ospf\n{gob.ospf_table(d)}\n```",
              f"```\n{m['DUT']}# show running-config | section router\n"
              f"{gob.dut_cfg(d)}\n```"]
    if form != "read":
        # 結果(受信側の BGP テーブル)を見せて、そこから設定を逆算させる
        blocks.append(f"```\n{m['RCV']}# show ip bgp\n"
                      f"{gob.bgp_table(d, gob.STATE_OF[d['kind']])}\n```")
    return blocks


def question_md_ospfbgp(d, blocks, choices, stamp, form="fix", reqs=None,
                        style="prose"):
    m = d["m"]
    q = {"fix": ("要件が満たされるために、"
                 f"{m['DUT']} において適用されなければならない構成は、どれですか。"
                 "(1つを選択してください)"),
         "cause": ("この事象が発生している理由として、最も適切なものは、どれですか。"
                   "(1つを選択してください)"),
         "read": (f"この構成のとき、{m['RCV']} の BGP テーブルとして正しいものは、"
                  "どれですか。(1つを選択してください)")}[form]
    sym = {
        "default_only": (f"{m['RCV']} において、{m['ABR']} の配下にあるネットワークの"
                         "うちの一部が、学習されていない、ということが、"
                         "報告されています。"),
        "ext_only": (f"{m['RCV']} において、OSPF のエリア内およびエリア間の"
                     "ネットワークが、学習されていない、ということが、"
                     "報告されています。"),
        "int_ext1": (f"{m['RCV']} において、外部タイプ 2 のネットワークだけが、"
                     "学習されていない、ということが、報告されています。"),
        "ext2_only": (f"{m['RCV']} において、外部タイプ 2 のネットワーク以外が、"
                      "学習されていない、ということが、報告されています。"),
    }[d["kind"]]
    head = [f"# 問題 {stamp}", "", FIXED_NOTE, "", "## トポロジ", "",
            f"{m['RCV']} と {m['DUT']} は同一の AS({d['asn']})に属し、iBGP で"
            f"ピアリングしています。{m['DUT']} は OSPF {d['pid']} にも参加し、"
            f"{m['ABR']} を経由して、エリア {d['area']} および RIP のドメインへ"
            "接続しています。", "",
            mermaid_ospfbgp(d), ""]
    if form != "read":
        head += ["## 症状", "", sym, ""]
    if reqs:
        head += ["## 要件", ""] + list(reqs) + [""]
    # ★節名は不親切化(BL-088)が拾う正規の名前でなければならない
    #   (「現在の状態」/「設定抜粋」以外に置くとフェンスが再構成で落ちる)。
    head += ["## 現在の状態", ""] + blocks + ["", "## 設問", "", q, "",
                                            "## 選択肢", ""]
    return "\n".join(head) + "\n" + render_options(choices, style) + "\n"


def answer_md_ospfbgp(d, choices, stamp, master_seed, subseed, form):
    letters = [chr(65 + i) for i in range(len(choices))]
    correct = [l for l, c in zip(letters, choices) if c[1]][0]
    wrongs = "\n".join(f"- **{l}**: {'(正解)' if c[1] else c[2]}"
                        for l, c in zip(letters, choices))
    kind_note = {
        "default_only": "既定のまま(=内部ルートのみ)。外部が BGP に入らない",
        "ext_only": "`match external 1 external 2` のみ(=内部が入らない)",
        "int_ext1": "`match internal external 1`(=外部タイプ 2 だけ入らない)",
        "ext2_only": "`match external 2` のみ(=外部タイプ 2 だけ入る)",
    }[d["kind"]]
    world_note = {"all": "すべて(内部＋外部の両タイプ)",
                  "internal_only": "内部ルートのみ",
                  "ext1_only": "外部タイプ 1 のみ"}[d["world"]]
    return f"""# 解答 {stamp}

## 正解

**{correct}**

## 盤面

- 現状の設定: `{gob.disp(d['pid'], gob.STATE_OF[d['kind']])}` — {kind_note}
- 要件(世界): **{world_note}**{"（read 形では未提示）" if form == "read" else ""}
- 生成: `gen_paper_mcq.py --shape ospfbgp --seed {master_seed}` (sub-seed {subseed})

## 各選択肢の判定

{wrongs}

## この分野の最重要知見(BL-163 PoC 実測・poc/ospfbgp/README.md)

1. **OSPF から BGP への再配送は、既定ではエリア内(O)とエリア間(O IA)だけが対象**。
   外部(O E1 / O E2)を入れるには `match external 1 external 2` の明示が要る。
   ★接続セグメント(OSPF のエリア内経路)も一緒に入る。
2. **`match` 付きの再発行はマージ(置換ではない)**。既定だった `internal` は、
   外部を足した時点で `match internal external 1` のように**明示表示**へ変わる。
3. ★**`match` を伴わない `redistribute ospf <pid>` の再発行は、対象を既定へ
   「リセット」する**(マージではない)。外部を指定済みの構成でこれを出すと、
   外部の指定が消える。
4. **`no redistribute ospf <pid> match <種別>`** は、その種別だけを対象から外す
   (行ごと消えるのではなく、残りの指定は保たれる)。
5. ★★**外部だけを再配送すると、next-hop の解決に必要なエリア内のセグメントも
   一緒に落ちる**ため、受信側では `(inaccessible)` となり
   `Paths: (1 available, no best path)` — **BGP テーブルには載るが、
   ルーティング テーブルには入らない**(`* i` のまま `>` が付かない)。
"""


# shape=leakmap — EIGRP 集約×リーク 手段選択 (gen_paper_leakmap 流用・BL-095)
# ★紙面専用: 挙動は実機確定表(poc/leakmap/README.md)の写像モデルから決定的に生成。
# --------------------------------------------------------------------------
def pick_draw_leakmap(qseed, kind):
    for kk in range(200):
        s = qseed + kk * 139
        try:
            return s, gpk.draw(random.Random(s), kind=kind)
        except ValueError:
            continue
    raise SystemExit(f"leakmap kind={kind} が成立する seed が見つかりません({qseed})")


def _lm_classful(pfx):
    a = int(pfx.split(".")[0])
    o = pfx.split(".")
    if a < 128:
        return f"{o[0]}.0.0.0", 8
    if a < 192:
        return f"{o[0]}.{o[1]}.0.0", 16
    return f"{o[0]}.{o[1]}.{o[2]}.0", 24


def _lm_v(ip):
    a = [int(x) for x in ip.split(".")]
    return (a[0] << 24) | (a[1] << 16) | (a[2] << 8) | a[3]


def leakmap_table(d, recvmap, upt):
    """RCV 側 show ip route eigrp | begin Gateway の忠実な描画(実測書式)。"""
    lines = ["Gateway of last resort is not set"]
    groups = {}
    for p, (code, plen, met) in recvmap.items():
        major, clen = _lm_classful(p)
        groups.setdefault((major, clen), []).append((p, code, plen, met))
    for (major, clen), ents in sorted(groups.items(),
                                      key=lambda kv: _lm_v(kv[0][0])):
        plens = {e[2] for e in ents}
        if len(plens) == 1:
            pl = plens.pop()
            lines.append(f"      {major}/{pl} is subnetted, {len(ents)} subnets")
            sfx = False
        else:
            lines.append(f"      {major}/{clen} is variably subnetted, "
                         f"{len(ents)} subnets, {len(plens)} masks")
            sfx = True
        for p, code, plen, met in sorted(ents, key=lambda e: _lm_v(e[0])):
            addr = f"{p}/{plen}" if sfx else p
            lines.append(f"{code:<9}{addr} {met} via {d['link']}.1, "
                         f"{upt}, {d['ifname']}")
    return "\n".join(lines)


def leakmap_cfg(d, st):
    """ADV 側 running-config 抜粋(乱立リスト込み・現在状態の忠実な描画)。"""
    a, S, w = d["asn"], d["block"], d["mask"]
    L = []
    for i, lo in enumerate(d["los"]):
        L += [f"interface Loopback{i}", f" ip address {lo} 255.255.255.255"]
    L += ["interface Loopback10",
          f" ip address {d['ops_lo']} 255.255.255.255"]
    L += [f"interface {d['ifname']}",
          f" description === to {d['m']['RCV']} ===",
          f" ip address {d['link']}.1 255.255.255.252"]
    if st["summary"]:
        lk = st["summary"]["leak"]
        L.append(f" ip summary-address eigrp {a} {S} {w}"
                 + (f" leak-map {lk}" if lk else ""))
    L += ["!", f"router eigrp {a}"]
    for p in st["inject"]:
        L.append(f" network {p} 0.0.0.0")
    L.append(f" network {d['link']}.0 0.0.0.3")
    if st["redist_static"]:
        L.append(" redistribute static")
    if st["redist_conn"] is not None:
        L.append(f" redistribute connected route-map "
                 f"{st.get('redist_rm') or 'RM-CONN'}")
    L.append("!")
    if st["null0"]:
        L += [f"ip route {S} {w} Null0", "!"]
    for name, ents in sorted(st["pls"].items()):
        for i, e in enumerate(ents, 1):
            L.append(f"ip prefix-list {name} seq {i * 5} permit {e}")
    for num, hosts in sorted(st["acls"].items()):
        for h in hosts:
            L.append(f"access-list {num} permit {h}")
    L.append("!")
    for name, ents in sorted(st["rmaps"].items()):
        for i, ent in enumerate(ents, 1):
            act, mtype = ent[0], ent[1]
            ref = ent[2] if len(ent) > 2 else None
            L.append(f"route-map {name} {act} {i * 10}")
            if mtype == "pl":
                L.append(f" match ip address prefix-list {ref}")
            elif mtype == "acl":
                L.append(f" match ip address {ref}")
    L.append("!")
    return "\n".join(L)


def leakmap_evidence(d, rnd, form):
    """紙面に出すブロック群(state=経路表 / cfg=構成)。read 形は経路表を出さない。"""
    st = gpk.state(d)
    adv, rcv = d["m"]["ADV"], d["m"]["RCV"]
    upt = f"00:{rnd.randint(0, 20):02d}:{rnd.randint(10, 59):02d}"
    state_blocks = []
    if form != "read":
        state_blocks.append(
            f"```\n{rcv}# show ip route eigrp | begin Gateway\n"
            + leakmap_table(d, gpk.recv(d, st), upt) + "\n```")
    cfg_blocks = [f"```\n{adv}# show running-config\n"
                  "Building configuration...\n!\n" + leakmap_cfg(d, st) + "\n```"]
    return state_blocks, cfg_blocks


def leakmap_requirements(d, rnd):
    S, T = d["block"], d["target"]
    rcv = d["m"]["RCV"]
    world_txt = {
        "no_redist": "ルートの再配送(redistribute)は、いかなる形においても、"
                     "使用されてはなりません。",
        "no_network_lo": "ブロックのループバックのインターフェイスを、network の"
                         "ステートメントによって EIGRP へ参加させることは、"
                         "認められていません。",
        "internal_only": "集約のルートおよび明細のルートは、いずれも、EIGRP の"
                         "内部のルート(アドミニストレーティブ・ディスタンス 90)"
                         "として受信されなければなりません。",
        "no_if_summary": "インターフェイスにおける集約"
                         "(ip summary-address)の構成は、過去の障害の経緯という"
                         "理由により、認められていません。",
    }[d["world"]]
    core = [
        f"{rcv} に対して、ブロック {S}/{d['wid']} は、集約のルートとして"
        "広告されなければなりません。",
        "ブロックの内部の明細のルートは、広告されてはなりません。",
        f"ただし、監視のためのホストである {T} (/32) の明細のルートは、"
        "集約とともに、受信されなければなりません。",
        f"運用のためのループバック {d['ops_lo']} (/32) は、引き続き"
        "受信されなければなりません。",
        world_txt,
    ]
    core += rnd.sample([x for x in REQ_DECOYS if "スタティック" not in x], 1)
    rnd.shuffle(core)
    return finalize_reqs(core, rnd)


def build_choices_read(d, rnd):
    """read 形: RCV の経路表そのものを選択肢にする(描画で重複排除)。"""
    upt = f"00:{rnd.randint(0, 20):02d}:{rnd.randint(10, 59):02d}"
    cur, alts = gpk.read_variants(d)
    # ★設問が汎用化(obfuscate)されても自立して読めるよう、プロンプト行を含める
    pr = f"{d['m']['RCV']}# show ip route eigrp | begin Gateway\n"
    correct_txt = pr + leakmap_table(d, cur, upt)
    seen = {correct_txt}
    c = [(correct_txt, True, "")]
    rnd.shuffle(alts)
    for label, rm in alts:
        txt = pr + leakmap_table(d, rm, upt)
        if txt in seen:
            continue
        seen.add(txt)
        c.append((txt, False, f"別の状態({label})の観測結果である。"))
        if len(c) == 4:
            break
    if len(c) < 3:
        raise ValueError("leakmap read: 選択肢が畳まれすぎ")
    order = list(range(len(c)))
    rnd.shuffle(order)
    return [c[i] for i in order]


LEAKMAP_INTRO = (
    "拠点のルータ {adv} は、複数のループバック・インターフェイスによって、"
    "サービスのためのアドレスのブロック {S}/{wid} を収容しています。"
    "{adv} と {rcv} は、1本のリンクによって直接に接続されており、そして、"
    "EIGRP {asn} が構成されています。")


def mermaid_leakmap(d):
    """leakmap の構成図。v6redist と同じ流儀(図は接続だけ・アドレスは表が正典)。

    ★エッジにアドレスを描かない: mermaid はラベルをエッジの中点に固定で置くため、
      箱と衝突する(BL-087 の実測)。数値は直下のリンク一覧で読む。
    """
    adv, rcv = d["m"]["ADV"], d["m"]["RCV"]
    return "\n".join([
        "```mermaid",
        f"graph {d.get('_mmdir', 'TD')}",
        f'  ADV["{adv}<br/>集約・リークの実施点"]',
        f'  RCV["{rcv}<br/>受信側"]',
        "  ADV --- RCV",
        "```"])


def topo_links_leakmap(d):
    """図の正典となるテキスト表現(ループバックとリンクの一覧)。"""
    adv, rcv = d["m"]["ADV"], d["m"]["RCV"]
    rows = ["| 対象 | 内容 |", "|------|------|",
            f"| {adv} のループバック | {', '.join(d['los'])} |",
            f"| {adv} の運用系ループバック | {d['ops_lo']} |",
            f"| {adv} ⇔ {rcv} のリンク | {d['link']}.0/24"
            f"（{adv}={d['link']}.1 / {rcv}={d['link']}.2・{d['ifname']}） |"]
    return "\n".join(rows)


def question_md_leakmap(d, blocks, choices, stamp, form="fix", reqs=None,
                        style="prose"):
    adv, rcv = d["m"]["ADV"], d["m"]["RCV"]
    state_blocks, cfg_blocks = blocks
    if reqs is None:
        reqs = leakmap_requirements(d, random.Random(0))
    if form == "cause":
        q = ("この事象の原因である可能性が、最も高いものは、どれですか。"
             "(1つを選択してください)")
        opts = render_options(choices, "prose")
    elif form == "read":
        q = (f"示されているところの構成に基づいて、{rcv} において観測される"
             "ところの出力は、どれですか。(1つを選択してください)")
        letters = [chr(65 + i) for i in range(len(choices))]
        opts = "\n".join(f"**{l}.**\n```\n{c[0]}\n```"
                         for l, c in zip(letters, choices))
    elif style == "cli":
        q = ("示されているところのすべての要件が満たされることを確実にするために、"
             "適用されなければならない構成は、どれですか。(1つを選択してください)")
        opts = render_options(choices, style)
    else:
        q = ("この問題を解決し、そして、示されているところのすべての要件が"
             "満たされることを確実にするために、必要とされる手順は、どれですか。"
             "(1つを選択してください)")
        opts = render_options(choices, style)
    topo = mermaid_leakmap(d) + "\n\n" + topo_links_leakmap(d)
    fam_missing = d["kind"] in ("no_leakmap", "rmap_undefined",
                                "pl_wrong_prefix", "not_injected",
                                "shared_map_wrong_target")
    if form == "read":
        sympt = "構成の変更の適用後の、観測の結果が、確認されようとしています。"
    elif fam_missing:
        sympt = (f"監視のためのホスト {d['target']} の /32 の明細のルートが、"
                 f"{rcv} の経路テーブルに存在しない、ということが、"
                 "報告されています。")
    else:
        sympt = ("抑止されているはずであるところのブロックの明細のルートが、"
                 f"{rcv} において受信されている、ということが、報告されています。")
    intro = LEAKMAP_INTRO.format(adv=adv, rcv=rcv, S=d["block"],
                                 wid=d["wid"], asn=d["asn"])
    return f"""# 問題 {stamp} : EIGRP の集約とリークの分析

{FIXED_NOTE}

## トポロジ

{terse_jp(intro)}

{topo}

## 要件

{chr(10).join(reqs)}

## 現在の状態

{terse_jp(sympt)}

{chr(10).join(state_blocks)}

## 設定抜粋

{chr(10).join(cfg_blocks)}

## 設問

{q}

## 選択肢

{opts}
"""


def answer_md_leakmap(d, choices, stamp, master_seed, subseed, form):
    letters = [chr(65 + i) for i in range(len(choices))]
    correct = [l for l, c in zip(letters, choices) if c[1]][0]
    wrongs = "\n".join(f"- **{l}**: {'(正解)' if c[1] else c[2]}"
                       for l, c in zip(letters, choices))
    kind_note = {
        "no_leakmap": "summary-address に leak-map 未指定 → リークなし",
        "rmap_undefined": "leak-map の参照 route-map がタイポで未定義 → "
                          "★リークなし(全リークではない・実測)",
        "pl_undefined": "route-map は在るが参照リストが未定義 → ★全リーク(実測)",
        "pl_wrong_prefix": "リストの許可対象が別 Lo → 対象は漏れず別明細が漏れる",
        "permit_no_match": "permit 節に match なし → 全リーク",
        "not_injected": "対象 Lo が EIGRP に未参加 → リークなし"
                        "(★集約経由で ping は通る=広告と到達の乖離)",
        "shared_map_wrong_target": "★エコ形(redistribute×leak-map が同一 RM 共用)"
                                   "の編集副作用 → 対象は投入ごと消失・別 Lo が "
                                   "D EX で漏れる(実測 V5)",
    }[d["kind"]]
    world_note = {
        "no_redist": "再配送禁止 → network 投入+leak-map が唯一適合",
        "no_network_lo": "Lo の network 参加禁止 → redistribute connected 投入"
                         "+leak-map(明細は D EX で届く・実測)",
        "internal_only": "内部ルート(AD90)限定 → network 投入+leak-map",
        "no_if_summary": "IF 集約禁止 → static Null0+redistribute static"
                         "(集約は D EX [170/281600]・実測)",
    }[d["world"]]
    return f"""# 解答 {stamp}

## 正解

**{correct}**

## 仕込んだ状態

- 種別: `leakmap/{d['kind']}` — {kind_note}
- 要件世界: `{d['world']}` — {world_note}
- 出題形: {form}(機能的に「直る候補」= {', '.join(d['_works'])})
- 生成: `gen_paper_mcq.py --shape leakmap --seed {master_seed}` (sub-seed {subseed})

## 各選択肢の判定

{wrongs}

## 検証コマンドと期待される出力

- 受信側 `show ip route eigrp`: 集約 `{d['block']}/{d['wid']}` と、リークされた
  `{d['target']}/32` の**両方**が存在すること(他の明細が存在しないこと)。
- 広告側 `show ip eigrp topology {d['block']}/{d['wid']}`: Null0 サクセサの
  集約エントリ(summary-address 使用時)。

## ★この分野の最重要知見(BL-095 PoC 実測・poc/leakmap/README.md)

**「投入・集約・リーク」は独立した3レバー**であり、リークには「成分がトポロジ・
テーブルに存在する」かつ「leak-map の route-map が permit する」の両方が必要。
そして挙動は非対称: **route-map ごと未定義なら「何も漏れない」が、route-map の
器だけ在って中身が空振り(未定義リスト参照・match なし permit)だと「全部漏れる」**。
また、network に参加していないブロック内アドレスも、集約に吸われて到達自体は
できてしまう(広告されていない=届かない、ではない)。

## ENARSI ブループリント

- 1.0 Layer 3 Technologies — EIGRP summarization / route filtering
"""


# --------------------------------------------------------------------------
# shape=ospfv3pl — OSPFv3 マルチエリア prefix-list (gen_paper_ospfv3pl 流用・BL-097)
# ★紙面専用: 挙動は実機確定表(poc/ospfv3-pl/README.md)の写像モデルから決定的に生成。
# --------------------------------------------------------------------------
def pick_draw_ospfv3pl(qseed, kind):
    for kk in range(200):
        s = qseed + kk * 139
        try:
            return s, gpo.draw(random.Random(s), kind=kind)
        except ValueError:
            continue
    raise SystemExit(f"ospfv3pl kind={kind} が成立する seed が見つかりません({qseed})")


def _o3pl_ll(d, dev):
    """観測ルータから見た R2 のリンクローカル(実測書式・d から決定的に導出)。"""
    bb = 0x20 + (d["s"] * 29 + d["a1"] * 7 + d["proc"]) % 0xC0
    port = "00" if dev == "R1" else "20"
    return f"FE80::A8BB:CCFF:FE01:{bb:02X}{port}"


def o3pl_table(d, rows, dev):
    """`show ipv6 route ospf | include ^O|via` の忠実な描画(実測書式)。"""
    ll = _o3pl_ll(d, dev)
    lines = []
    for (val, plen), met in sorted(rows.items()):
        lines.append(f"OI  {gpo.fmt_v(val, plen)} [110/{met}]")
        lines.append(f"     via {ll}, Ethernet0/0")
    return "\n".join(lines)


def ospfv3pl_cfg(d, st, omit=()):
    """R2 running-config 抜粋(現在状態の忠実な描画・乱立リスト込み)。

    omit: **R2 のものではない** prefix-list 名(= R1 の distribute-list が参照して
    いる実リスト)。R2 の全文 running-config にそれを混ぜると「そのリストは R2 の
    ものだ」と読めてしまい、選択肢が R1 側で `no ipv6 prefix-list <名前>` と
    書いているのと矛盾する(2026-08-17 ユーザ指摘・BL-128)。
    """
    p, a1, a2 = d["proc"], d["a1"], d["a2"]
    L = []
    for ifn, lkey, area in [("Ethernet0/0", "a1", a1),
                            ("Ethernet0/1", "a0", 0),
                            ("Ethernet0/2", "a2", a2)]:
        net = gpo.fmt(*d["lnk"][lkey], 64)[:-3]      # "…::" 形
        L += [f"interface {ifn}", " no ip address",
              f" ipv6 address {net}2/64", " ipv6 enable",
              f" ipv6 ospf {p} area {area}", "!"]
    L += [f"router ospfv3 {p}", " router-id 2.2.2.2", " !",
          " address-family ipv6 unicast"]
    for fl in st["fl"]:
        L.append("  " + gpo._fl_line(d, fl))
    if st["range"]:
        L.append("  " + gpo._range_line(d, st["range"]))
    if st["dl"] and st["dl"][0] == "R2":
        L.append(f"  distribute-list prefix-list {st['dl'][1]} in")
    L += [" exit-address-family", "!"]
    for name in sorted(st["pls"]):
        if name in omit:
            continue
        for i, ent in enumerate(st["pls"][name], 1):
            L.append(gpo.ent_cli(name, i * 5, ent))
        L.append("!")
    return "\n".join(L)


def ospfv3pl_pl_r1(d, st):
    """R1 が持つ prefix-list(= R1 の distribute-list が参照している実リスト)。"""
    name = st["dl"][1]
    return "\n".join(gpo.ent_cli(name, i * 5, ent)
                     for i, ent in enumerate(st["pls"][name], 1))


def ospfv3pl_cfg_r1(d, st):
    """R1 側の ospfv3 セクション(distribute-list が R1 に載る盤面のみ提示)。"""
    L = [f"router ospfv3 {d['proc']}", " router-id 1.1.1.1", " !",
         " address-family ipv6 unicast"]
    if st["dl"] and st["dl"][0] == "R1":
        L.append(f"  distribute-list prefix-list {st['dl'][1]} in")
    L += [" exit-address-family"]
    return "\n".join(L)


def ospfv3pl_evidence(d, rnd, form):
    """紙面に出すブロック群。read 形は経路表を出さない(逆引きのため)。"""
    st = gpo.state(d)
    m = gpo.model(d, st)
    state_blocks = []
    if form != "read":
        state_blocks.append(
            "```\nR1# show ipv6 route ospf | include ^O|via\n"
            + o3pl_table(d, m["t1"], "R1") + "\n```")
        state_blocks.append(
            "```\nR3# show ipv6 route ospf | include ^O|via\n"
            + o3pl_table(d, m["t3"], "R3") + "\n```")
    # ★distribute-list が R1 に載る盤面では、参照している prefix-list は
    #   **R1 のもの**。R2 の全文から外し、R1 側の抜粋として提示する
    #   (提示と判定の食い違いの是正・BL-128)。
    own_r1 = ({st["dl"][1]} if st["dl"] and st["dl"][0] == "R1" else set())
    cfg_blocks = [f"```\nR2# show running-config\n"
                  "Building configuration...\n!\n"
                  + ospfv3pl_cfg(d, st, omit=own_r1) + "\n```"]
    if own_r1:
        cfg_blocks.append(
            "```\nR1# show running-config | section router ospfv3\n"
            + ospfv3pl_cfg_r1(d, st) + "\n```")
        cfg_blocks.append(
            "```\nR1# show running-config | include ipv6 prefix-list\n"
            + ospfv3pl_pl_r1(d, st) + "\n```")
    return state_blocks, cfg_blocks


def ospfv3pl_requirements(d, rnd):
    a1, a2 = d["a1"], d["a2"]
    pair_t = (f"{gpo.fmt(d['pair'], d['pair'], 64)} および "
              f"{gpo.fmt(d['pair'] + 1, d['pair'] + 1, 64)}")
    tgt = gpo.fmt(d["target"], d["target"], 64)
    world_reqs = {
        "area10_only": [
            f"エリア {a1} のルータの経路テーブルには、ループバックに由来する"
            f"エリア間のルートとして、{pair_t} のみが存在しなければなりません。"
            + ("リンクのネットワークのルートは、引き続き受信されなければ"
               "なりません。" if d["keep_links"] else
               "その他のエリア間のルートは、存在してはなりません。"),
            f"エリア {a2} のルータの経路テーブルは、いかなる影響も"
            "受けてはなりません。",
            f"この制御は、エリア {a1} に今後追加されるところの、いかなる"
            "ルータに対しても、等しく適用されなければなりません。",
        ],
        "hide_all": [
            f"{tgt} のルートは、バックボーン以外のすべてのエリアから、"
            "隠されなければなりません。",
            "その他のルートの広告は、いかなる影響も受けてはなりません。",
            "適用は、単一のステートメントの追加によって、実現されなければ"
            "なりません。",
            "R2 自身の経路テーブルは、影響を受けてはなりません。",
        ],
        "rib_only": [
            f"R1 の経路テーブルから、{tgt} のルートが、除外されなければ"
            "なりません。",
            f"エリア {a1} へ広告される LSA(データベースの内容)は、"
            "維持されなければなりません。",
            "他のいかなるルータの経路テーブルにも、影響が及んでは"
            "なりません。",
        ],
        "summarize": [
            "4本のループバックのプレフィックスは、単一の集約のルートとして、"
            "他のエリアへ広告されなければなりません。",
            "集約は、対象を包含するところの、最長のプレフィックス長"
            "(最小の範囲)でなければなりません。",
            "ループバックの明細のルートは、広告されてはなりません。",
            "リンクのネットワークの広告は、影響を受けてはなりません。",
        ],
        "suppress_all": [
            "4本のループバックのプレフィックスは、集約としても、明細としても、"
            "いかなるエリアへも広告されてはなりません。",
            "新たなプレフィックス・リストの定義は、認められていません。",
            "R2 自身の経路テーブルは、影響を受けてはなりません。",
        ],
        "dual_select": [
            f"エリア {a1} へ配布されるループバック由来のエリア間のルートは、"
            f"{pair_t} に限定されなければなりません。リンクのネットワークの"
            "ルートは、引き続き受信される必要があります。",
            f"ただし、{tgt} のルートは、障害の対応という理由により、"
            "**すべてのエリアにおいて**、一時的に停止されなければなりません。",
            f"エリア {a2} においては、{tgt} を除くいかなるルートの受信にも、"
            "影響が及んではなりません。",
            f"この制御は、エリア {a1} に今後追加されるところの、いかなる"
            "ルータに対しても、等しく適用されなければなりません。",
        ],
    }[d["world"]]
    core = list(world_reqs) + rnd.sample(REQ_DECOYS, 1)
    rnd.shuffle(core)
    return finalize_reqs(core, rnd)


def build_choices_read_o3pl(d, rnd):
    """read 形: R1 の経路表そのものを選択肢にする(描画で重複排除)。"""
    cur, alts = gpo.read_variants(d)
    pr = "R1# show ipv6 route ospf | include ^O|via\n"
    correct_txt = pr + o3pl_table(d, cur, "R1")
    seen = {correct_txt}
    c = [(correct_txt, True, "")]
    rnd.shuffle(alts)
    for label, rows in alts:
        txt = pr + o3pl_table(d, rows, "R1")
        if txt in seen:
            continue
        seen.add(txt)
        c.append((txt, False, f"別の解釈({label})に基づく出力である。"))
        if len(c) == 4:
            break
    if len(c) < 3:
        raise ValueError("ospfv3pl read: 選択肢が畳まれすぎ")
    order = list(range(len(c)))
    rnd.shuffle(order)
    return [c[i] for i in order]


O3PL_SYMPTOM = {
    "none": "要件は、まだ実装されていません。構成の変更が、計画されています。",
    "mask_off": {
        "dual_select": "意図されていないところのエリア間のルートが、R1 において"
                       "受信され続けている、ということが、報告されています。",
        "area10_only": "意図されていないところのエリア間のルートが、R1 において"
                       "受信され続けている、ということが、報告されています。",
        "hide_all": "対象ではないところのルートまでもが、複数のエリアにおいて"
                    "失われている、ということが、報告されています。",
        "rib_only": "対象ではないところのルートまでもが、R1 の経路テーブルから"
                    "失われている、ということが、報告されています。",
        "summarize": "一部の明細のルートが、引き続き広告されている、ということが、"
                     "報告されています。",
        "suppress_all": "一部の明細のルートが、引き続き広告されている、ということが、"
                        "報告されています。",
    },
    "le_missing": "R1 において、ループバックに由来するエリア間のルートが、"
                  "すべて経路テーブルから消失している、ということが、"
                  "報告されています。",
    "le_off": "R1 において、ループバックに由来するエリア間のルートが、"
              "すべて経路テーブルから消失している、ということが、"
              "報告されています。",
    "tail_default": {
        "hide_all": "すべてのエリアにおいて、エリア間のルートが、経路テーブルから"
                    "消失している、ということが、報告されています。",
        "rib_only": "R1 において、すべての OSPF のルートが、経路テーブルから"
                    "消失している、ということが、報告されています。",
    },
    "seq_shadow": "変更の適用の後においても、停止されているはずであるところの"
                  "ルートが、受信され続けている、ということが、報告されています。",
    "dir_swap": {
        "area10_only": "エリア {a2} のルータにおいても、ルートの欠落が発生している、"
                       "ということが、報告されています。",
        "hide_all": "エリア {a2} のルータにおいて、対象のルートが、受信され続けて"
                    "いる、ということが、報告されています。",
    },
    "dl_abr": "対象のルートが、R2 自身、および、エリア {a2} のルータからも、"
              "消失している、ということが、報告されています。",
    "block_off": "期待されているところのルートが不足し、そして、対象ではない"
                 "ところのルートが受信されている、ということが、報告されています。",
    "mask_narrow": "配布されるべきであるところのルートの一部が、経路テーブルに"
                   "存在しない、ということが、報告されています。",
    "dual_swap": "エリア {a2} において、対象外のルートの欠落が発生し、そして、"
                 "停止されているはずであるところのルートは、受信され続けている、"
                 "ということが、報告されています。",
}


def _o3pl_symptom(d):
    s = O3PL_SYMPTOM[d["kind"]]
    if isinstance(s, dict):
        s = s[d["world"]]
    return s.format(a2=d["a2"])


O3PL_INTRO = (
    "拠点の集約ルータ Ra は、サービスのためのプレフィックスを、4つの"
    "ループバック・インターフェイスによって収容しています。R2 は、"
    "エリア {a1}・エリア 0・エリア {a2} を接続するところの ABR であり、"
    "そして、すべてのルータにおいて、OSPFv3 のプロセス {p} が構成されています。")


def mermaid_ospfv3pl(d):
    """OSPFv3 エリア間フィルタの構成図。R2 を ABR とする3エリアの星形。

    ★アドレスはエッジに描かず、直下のリンク一覧を正典にする(BL-087 の流儀)。
      エリアはノードのラベルに入れる(区間の帰属が図から読めることが要点)。
    """
    return "\n".join([
        "```mermaid",
        f"graph {d.get('_mmdir', 'LR')}",
        f'  R1["R1<br/>Area {d["a1"]}"]',
        f'  R2["R2<br/>ABR<br/>Area {d["a1"]} / 0 / {d["a2"]}"]',
        '  RA["Ra<br/>Area 0<br/>ループバック収容"]',
        f'  R3["R3<br/>Area {d["a2"]}"]',
        "  R1 --- R2",
        "  R2 --- RA",
        "  R2 --- R3",
        "```"])


def topo_links_ospfv3pl(d):
    """図の正典となるリンク一覧(アドレス・インターフェイス・エリア)。"""
    los_t = ", ".join(gpo.fmt(h, h, 64) for h in d["los"])
    rows = ["| 区間 | インターフェイス | ネットワーク | エリア |",
            "|------|------------------|--------------|--------|",
            f"| R1 ⇔ R2 | E0/0 | {gpo.fmt(*d['lnk']['a1'], 64)} | {d['a1']} |",
            f"| R2 ⇔ Ra | E0/1 | {gpo.fmt(*d['lnk']['a0'], 64)} | 0 |",
            f"| R2 ⇔ R3 | E0/2 | {gpo.fmt(*d['lnk']['a2'], 64)} | {d['a2']} |",
            "",
            f"- R1 の E0/0 セカンダリ: {gpo.fmt(*d['lnk']['a1b'], 64)}"
            f"（Area {d['a1']}）",
            f"- Ra のループバック: {los_t}（Area 0）"]
    return "\n".join(rows)


def question_md_ospfv3pl(d, blocks, choices, stamp, form="fix", reqs=None,
                         style="prose"):
    state_blocks, cfg_blocks = blocks
    if reqs is None:
        reqs = ospfv3pl_requirements(d, random.Random(0))
    if form == "read":
        q = ("示されているところの構成に基づいて、R1 において観測される"
             "ところの出力は、どれですか。(1つを選択してください)")
        letters = [chr(65 + i) for i in range(len(choices))]
        opts = "\n".join(f"**{l}.**\n```\n{c[0]}\n```"
                         for l, c in zip(letters, choices))
    elif form == "patch":
        q = ("示されているところのすべての要件が満たされることを確実にするために、"
             "適用されなければならない修正は、どれですか。(1つを選択してください)")
        letters = [chr(65 + i) for i in range(len(choices))]
        opts = "\n".join(f"**{l}.**\n```\n" + "\n".join(c[3]) + "\n```"
                         for l, c in zip(letters, choices))
    elif style == "cli":
        q = ("示されているところのすべての要件が満たされることを確実にするために、"
             "適用されなければならない構成は、どれですか。(1つを選択してください)")
        opts = render_options(choices, style)
    else:
        q = ("この問題を解決し、そして、示されているところのすべての要件が"
             "満たされることを確実にするために、必要とされる手順は、どれですか。"
             "(1つを選択してください)")
        opts = render_options(choices, style)
    topo = mermaid_ospfv3pl(d) + "\n\n" + topo_links_ospfv3pl(d)
    if form == "read":
        sympt = "構成の適用後の、観測の結果が、確認されようとしています。"
    else:
        sympt = _o3pl_symptom(d)
    intro = O3PL_INTRO.format(a1=d["a1"], a2=d["a2"], p=d["proc"])
    return f"""# 問題 {stamp} : OSPFv3 のエリア間ルート・フィルタリング

{FIXED_NOTE}

## トポロジ

{terse_jp(intro)}

{topo}

## 要件

{chr(10).join(reqs)}

## 現在の状態

{terse_jp(sympt)}

{chr(10).join(blocks[0])}

## 設定抜粋

{chr(10).join(cfg_blocks)}

## 設問

{q}

## 選択肢

{opts}
"""


def answer_md_ospfv3pl(d, choices, stamp, master_seed, subseed, form):
    letters = [chr(65 + i) for i in range(len(choices))]
    correct = [l for l, c in zip(letters, choices) if c[1]][0]
    wrongs = "\n".join(f"- **{l}**: {'(正解)' if c[1] else c[2]}"
                       for l, c in zip(letters, choices))
    kind_note = {
        "none": "フィルタ未適用(構築問)",
        "mask_off": "一致範囲のマスク長違い(巻き添え/取り漏らし)",
        "le_missing": "le 欠落 → 当該長そのものにのみ一致=全滅(実測 E5)",
        "le_off": "le 63 → /64 を拾えず全滅(実測・追測)",
        "tail_default": "permit ::/0 の le 128 欠落 → デフォルトのみ一致=全滅"
                        "(実測 P9)",
        "seq_shadow": "広い permit が先行し deny が死に文(先勝ち)",
        "dir_swap": "in/out の取り違え(out は全他エリアに作用・実測 P1/P2)",
        "dl_abr": "ABR への distribute-list → Type-3 生成ごと停止(実測 P4)",
        "block_off": "範囲ずれ(隣の /47 ブロックを許可・16進の読み違い)",
        "mask_narrow": "狭すぎ(/48 で片割れ欠け)",
        "dual_swap": "方向逆(2枚のリストの in/out 取り違え)",
    }[d["kind"]]
    world_note = {
        "area10_only": "対象エリアだけに効かせる → area <a1> filter-list in"
                       "(out は第3エリアを巻き込む・dl は単一ルータのみ)",
        "hide_all": "全非バックボーンから1行で隠す → area 0 filter-list out",
        "rib_only": "RIB のみ・LSDB 維持 → R1 で distribute-list in"
                    "(ABR 適用は波及・filter-list は LSA ごと消す)",
        "summarize": "最小範囲の集約 → area 0 range(/45 か /46 かは"
                     "4値の並びの LCP で決まる)",
        "suppress_all": "PL 新設禁止で全停止 → area 0 range not-advertise",
        "dual_select": "★両掛け(手組ラボの主題): in=配布の限定(permit形・エリア"
                       "単位) × out=特定ルートの全域停止(deny形)の役割分担。"
                       "in だけでは第3エリアに停止が及ばず、out だけでは配布の"
                       "限定ができない",
    }[d["world"]]
    cover = gpo.fmt(gpo.block_base(d["s"], d["minlen"]), 0, d["minlen"])
    return f"""# 解答 {stamp}

## 正解

**{correct}**

## 仕込んだ状態

- 種別: `ospfv3pl/{d['kind']}` — {kind_note}
- 要件世界: `{d['world']}` — {world_note}
- 盤面: Lo 第3ヘクステット = {', '.join(f"{h:X}" for h in d['los'])}
  (最小被覆 = {cover})
- 出題形: {form}(機能的に成立する候補 = {', '.join(d['_works'])})
- 生成: `gen_paper_mcq.py --shape ospfv3pl --seed {master_seed}` (sub-seed {subseed})

## 各選択肢の判定

{wrongs}

## 検証コマンドと期待される出力

- R1/R3 `show ipv6 route ospf`: 要件どおりの OI ルートのみが存在すること。
- R2 `show ipv6 ospf database inter-area prefix`: フィルタ後に生成されている
  Type-3 の一覧(distribute-list と filter-list の効く層の違いを確認できる)。

## ★この分野の最重要知見(BL-097 PoC 実測・poc/ospfv3-pl/README.md)

- `area X filter-list out` は X 発の Type-3 を**全他エリア**で遮断し、`in` は
  当該エリアへの流入だけを遮断する(第3エリアがあると in/out は非等価)。
- distribute-list in は内部ルータでは RIB のみ(LSDB 残存)だが、
  **ABR に掛けると Type-3 の生成ごと止まり下流全域から消える**(生成は RIB 依存)。
- prefix-list の ge/le は厳密に len < ge ≤ le。le を欠くエントリは当該長のみ、
  `permit ::/0` はデフォルトのみ、`::/0 ge 1` はデフォルト以外の全部に一致する。
- /44〜/47 のヘクステット中間マスクは、第3ヘクステットを2進展開して判定する
  (1bit で被覆が 16/8/4/2 本と反転する)。

## ENARSI ブループリント

- 1.0 Layer 3 Technologies — OSPFv3 / route filtering (filter-list,
  distribute-list, area range)
"""


# --------------------------------------------------------------------------
# shape=bgpdbg — BGP debug 読解 BL-085(記述式)→ BL-124 で選択式化
# 選択式(dbgconf/select2/fix/read)が既定。essay は --forms essay の明示時のみ
# (採点を自動化しない自由記述。answers/ にルーブリックを出し、Claude が採点する)。
# --------------------------------------------------------------------------
def question_md_bgpdbg(d, stamp, rnd, form="essay", choices=None, reqs=None):
    A, B = d["A"], d["B"]
    a_lines, b_lines = gpb.debug_blocks(d, rnd)
    ebgp = d["variant"] in ("ebgp_multihop", "remote_as_wrong")
    as_txt = (f"{A} は AS {d['as_a']}、{B} は AS {d['as_b']} に所属しています。"
              if ebgp else f"両ルータは、同一の AS {d['as_a']} に所属しています。")
    # ★remote_as_wrong は物理アドレス間のピア(probe2 実測の体裁)。他はループバック間
    phy_peer = d["variant"] == "remote_as_wrong"
    peer_txt = ("直接に接続されたインターフェイスのアドレスを使用して"
                if phy_peer else
                "それぞれのループバック・インターフェイスを使用して")
    reach_line = ("" if phy_peer else
                  f"\n- 対向のループバックへの到達性は、{d['igp']}によって"
                  "提供されています。")
    # ★症状の1文: asym_up は「壊れていない」(Established)ので、確立の障害を
    #   示唆する定型文を使わない(存在しない事象の参照を避ける・acl apply と同旨)。
    #   essay は従来文面を維持する(BL-085 の原形を変えない)。
    if form == "essay" or d["variant"] != "asym_up":
        sympt = ("ネイバーの状態に関する事象が、報告されています。調査のために、"
                 "両方のルータにおいて `debug ip bgp` が有効にされ、そして、"
                 "ログが採取されました。")
    else:
        sympt = ("ピアは Established であると報告されていますが、ログには、"
                 "接続の拒否が、繰り返し記録されています。調査のために、"
                 "両方のルータにおいて `debug ip bgp` が有効にされ、そして、"
                 "ログが採取されました。")
    board = f"""## トポロジ

2台のルータが、1本のリンクによって直接に接続されており、そして、
{peer_txt}、BGP のピアが構成されています。
{as_txt}

```
  [{A}]  Lo0={d['lo_a']}          [{B}]  Lo0={d['lo_b']}
    {d['ip_a']} ────────────────── {d['ip_b']}   ({d['link']}.0/30)
```
{reach_line}

## 現在の状態

{sympt}

```
{A}# show logging | include BGP:
{chr(10).join(a_lines)}
```
```
{B}# show logging | include BGP:
{chr(10).join(b_lines)}
```
```
{gpb.extra_block(d)}
```"""
    if form == "essay":
        qs = gpb.questions(d)
        return f"""# 問題 {stamp} : BGP ピアの確立に関する分析(記述式)

> **本問は機器に接続せずに解答すること。追加の show 実行は認めない。**
> **本問は選択式ではありません。求められている内容を、文章で記述してください。**

{board}

## 設問(記述式)

{chr(10).join(qs)}

---
> 解答は、この問題文の下に追記するか、チャットに記述してください。
> 採点は、示されているところの根拠に基づいて行われます。
"""
    # ---- 選択式(BL-124) ----
    if form == "dbgconf":
        q = ("示されているところの出力を生じさせている、両ルータの BGP の"
             "ネイバーの構成として、正しいものは、どれですか。"
             "(1つを選択してください)")
        opts = render_options(choices, "cli")
        premise = "\n" + gpb.PREMISE
    elif form == "read":
        q = ("示されているところの出力、および、ネイバーの状態に関する記述と"
             "して、正しいものは、どれとどれですか。(2つを選択してください)")
        opts = render_options(choices, "prose")
        premise = "\n" + gpb.PREMISE
    elif form == "select2":
        q = ("示されているところのすべての要件が満たされることを確実にするため"
             "に、行われなければならない構成の変更は、どれとどれですか。"
             "(2つを選択してください)")
        opts = render_options(choices, "cli")
        premise = ""
    else:                                  # fix(単一選択・asym_up)
        q = ("示されているところのすべての要件が満たされることを確実にするため"
             "に、行われなければならない構成の変更は、どれですか。"
             "(1つを選択してください)")
        opts = render_options(choices, "cli")
        premise = ""
    # ★素の文のまま並べる(obfuscate_md の構造化モードが番号を付ける。
    #   こちらで「- 」を付けると「1. - 」の二重装飾になる)
    req_sec = f"\n## 要件\n\n{chr(10).join(reqs)}\n" if reqs else ""
    return f"""# 問題 {stamp} : BGP ピアの確立 の 分析

{FIXED_NOTE}

{board}{premise}
{req_sec}
## 設問

{q}

## 選択肢

{opts}
"""


_BGPDBG_POC_NOTE = """## 出題素材の根拠(実機 PoC・poc/bgpdbg/README.md)

- `open active, local address <X>` … その機がどの送信元で開きに行ったか
  = **update-source の有無**が両側それぞれについて確定する。
- 行頭のピアアドレス … その機の **neighbor 文の宛先**(ループバック宛か物理宛か)。
- `open failed: Connection refused by remote host` … 相手がその送信元を neighbor として
  **持っていない**(TCP RST)。到達性の障害ではない。
- `Active open failed - no route to peer` … eBGP の**シングルホップ検査**の失敗。
  経路が存在していても出る(字面に釣られると誤診する)。
- ★片側だけ update-source が欠けている場合、**セッションは確立してしまう**
  (update-source を持つ側が開いた接続が受理されるため)。

追加変種の指紋(BL-136(b)・poc/bgpdbg/results-probe2.md・IOL 実測):

- `%TCP-6-BADAUTH: Invalid MD5 digest` … **双方が異なるキー**で digest を付けている
  (password の不一致)。両側に周期的に出て、Connection timed out で Idle へ。
- `%TCP-6-BADAUTH: No MD5 digest` … 受けたパケットに digest が**無い**
  = 相手側に password の構成が無い。★**password を持つ側にしか出ない**。
- `bad OPEN, remote AS is X, expected Y` + `NOTIFICATION 2/2 (peer in wrong AS)` …
  remote-as の誤り。**sent の側= 期待が誤っている側 / received の側= 健全**。
- summary の `Idle (Admin)` + debug 無音 … neighbor shutdown(FSM が動かない)。
  対向には Connection refused の周期が出る。
"""

_BGPDBG_VNOTE = {
    "addr_mismatch": "両側の neighbor 宛先が食い違う(Lo宛 vs 物理宛)",
    "ebgp_multihop": "eBGP ループバック・ピアで ebgp-multihop 欠落",
    "asym_up": "片側 update-source 欠けだが Established(接続レース)",
    # BL-136(b)(2026-08-23・probe2 実測)
    "pw_mismatch": "MD5 password 不一致(両側に Invalid MD5 digest)",
    "pw_oneside": "片側だけ password(No MD5 digest は持つ側にだけ出る)",
    "remote_as_wrong": "remote-as 誤り(NOTIFICATION 2/2 の sent/received で犯人が割れる)",
    "nbr_shutdown": "neighbor shutdown 残骸(debug 無音+Idle (Admin))"}


def answer_md_bgpdbg(d, choices, stamp, master_seed, subseed, form="essay"):
    v_note = _BGPDBG_VNOTE[d["variant"]]
    if form == "essay":
        rb = gpb.rubric(d)
        items = "\n".join(f"- **{t}**" for t, _p in rb["項目"])
        minus = "\n".join(f"- {x}" for x in rb["減点"])
        return f"""# 解答・採点ルーブリック {stamp}

## 出題の仕込み

- variant: `{d['variant']}` — {v_note}(難易度 {gpb.DIFF[d['variant']]})
- {d['A']}: Lo0={d['lo_a']} / 物理={d['ip_a']} / AS {d['as_a']}
- {d['B']}: Lo0={d['lo_b']} / 物理={d['ip_b']} / AS {d['as_b']}
- 生成: `gen_paper_mcq.py --shape bgpdbg --seed {master_seed}` (sub-seed {subseed})

## 採点項目(計 {rb['総点']} 点)

{items}

## 減点の観点

{minus}

{_BGPDBG_POC_NOTE}"""
    # ---- 選択式(BL-124)。★「ルーブリック」の語を書かない: gen_pack の
    #   key_of() がこの語で記述式と判定し、自動採点(キー突合)から外れるため。
    letters = [chr(65 + i) for i in range(len(choices))]
    hits = [l for l, c in zip(letters, choices) if c[1]]
    correct = "・".join(hits)
    why = "\n".join(f"- **{l}**: {c[2]}" for l, c in zip(letters, choices)
                    if c[2])
    form_note = {
        "dbgconf": "逆問題(この出力を生じさせている構成はどれか)",
        "select2": "是正の2アクションを複数選択で(正解2つ)",
        "fix": "是正手段の単一選択",
        "read": "状態の事実文を2つ選ぶ(出力の読解)",
    }[form]
    return f"""# 解答 {stamp}

## 正解

**{correct}**

## 解説(各選択肢)

{why}

## 出題の仕込み

- 種別: `bgpdbg/{d['variant']}` — {v_note}(難易度 {gpb.DIFF[d['variant']]})
- 出題形: {form}({form_note})
- {d['A']}: Lo0={d['lo_a']} / 物理={d['ip_a']} / AS {d['as_a']}
- {d['B']}: Lo0={d['lo_b']} / 物理={d['ip_b']} / AS {d['as_b']}
- 生成: `gen_paper_mcq.py --shape bgpdbg --seed {master_seed}` (sub-seed {subseed})

{_BGPDBG_POC_NOTE}"""


# --------------------------------------------------------------------------
# shape=v6redist — OSPFv3 ⇄ EIGRPv6 相互再配送 手段選択 (gen_paper_v6redist・BL-098)
# ★紙面専用: 挙動は実機確定表(poc/v6redist/README.md)の写像モデルから決定的に生成。
# --------------------------------------------------------------------------
def pick_draw_v6redist(qseed, kind):
    for kk in range(200):
        s = qseed + kk * 139
        try:
            return s, gpv.verify_choices(gpv.draw(random.Random(s), kind=kind))
        except ValueError:
            continue
    raise SystemExit(f"v6redist kind={kind} が成立する seed が見つかりません({qseed})")


def v6redist_evidence(d, rnd, form):
    """紙面に出すブロック群(状態=経路表/ping・構成=ASBR の running-config)。"""
    st = gpv.state(d)
    state_blocks = []
    if form == "read":
        # 逆引き: 経路表は選択肢側にあるので、症状は ping だけを見せる
        state_blocks.append("```\n" + gpv.trace_block(d, st) + "\n```")
    elif form == "trace":
        # ping の読み分けが設問なので、証拠は経路表のみ
        for n in ("C1", "RB"):
            state_blocks.append(f"```\n{n}# {gpv.table_cmd(n)}\n"
                                + gpv.route_table(d, st, n) + "\n```")
    else:
        for n in ("C1", "RB"):
            state_blocks.append(f"```\n{n}# {gpv.table_cmd(n)}\n"
                                + gpv.route_table(d, st, n) + "\n```")
        state_blocks.append("```\n" + gpv.trace_block(d, st) + "\n```")
    cfg_blocks = [f"```\n{d['m']['ASBR']}# show running-config\n"
                  "Building configuration...\n!\n" + gpv.cfg_block(d, st) + "\n```"]
    return state_blocks, cfg_blocks


def v6redist_requirements(d, rnd):
    core = list(gpv.requirements(d))
    core += rnd.sample([x for x in REQ_DECOYS if "スタティック" not in x], 1)
    head, tail = core[0], core[1:]
    rnd.shuffle(tail)
    return finalize_reqs([head] + tail, rnd)


def build_choices_read_v6(d, rnd):
    """read 形: 観測ノードの経路表そのものを選択肢にする(描画で重複排除)。"""
    node, cur, alts = gpv.read_variants(d)
    pr = f"{node}# {gpv.table_cmd(node)}\n"
    correct_txt = pr + cur
    seen = {correct_txt}
    c = [(correct_txt, True, "")]
    rnd.shuffle(alts)
    for label, tx in alts:
        txt = pr + tx
        if txt in seen:
            continue
        seen.add(txt)
        c.append((txt, False, f"別の状態({label})の観測結果である。"))
        if len(c) == 4:
            break
    if len(c) < 3:
        raise ValueError("v6redist read: 選択肢が畳まれすぎ")
    order = list(range(len(c)))
    rnd.shuffle(order)
    return [c[i] for i in order]


def build_choices_trace_v6(d, rnd):
    """trace 形(★この盤面固有): ping の 3 値の 組合せを読み分けさせる。"""
    cur, alts = gpv.trace_variants(d)
    seen = {cur}
    c = [(cur, True, "")]
    rnd.shuffle(alts)
    for label, tx in alts:
        if tx in seen:
            continue
        seen.add(tx)
        c.append((tx, False, f"別の状態({label})において観測される結果である。"))
        if len(c) == 4:
            break
    if len(c) < 3:
        raise ValueError("v6redist trace: 選択肢が畳まれすぎ")
    order = list(range(len(c)))
    rnd.shuffle(order)
    return [c[i] for i in order]


def mermaid_v6redist(d):
    """v6redist の構成図。house の流儀に従い**エッジにラベルを描かない**
    (mermaid はラベルを中点固定で置くため箱と衝突する)。アドレスは直下の
    リンク一覧(表)が正典で、図は「どこが繋がっているか」だけを負う。"""
    a = d["m"]["ASBR"]
    lines = ["```mermaid", f"graph {d.get('_mmdir', 'LR')}",
             f'  C1["C1<br/>クライアント<br/>OSPFv3 {d["ospf_pid"]}"]',
             '  RA["RA<br/>中継"]',
             f'  RTC["{a}<br/>ASBR<br/>双方向の再配送"]',
             '  RB["RB<br/>中継"]',
             f'  C2["C2<br/>クライアント<br/>EIGRP AS {d["eigrp_as"]}"]',
             '  C1 ---|"a"| RA',
             '  RA ---|"b"| RTC',
             '  RTC ---|"c"| RB',
             '  RB ---|"d"| C2',
             "```"]
    return "\n".join(lines)


def topo_tables_v6redist(d):
    """Mermaid 非対応プレビューでも解ける正典のテキスト表現(表＋リンク一覧)。"""
    a = d["m"]["ASBR"]
    rows = [
        f"| C1 | クライアント | OSPFv3 {d['ospf_pid']} area 0 |",
        f"| RA | 中継 | OSPFv3 {d['ospf_pid']} area 0 |",
        f"| {a} | **ASBR(2 つの ドメイン の 境界)** | 双方向の 再配送 |",
        f"| RB | 中継 | EIGRP {d['eigrp_name']} AS {d['eigrp_as']} |",
        f"| C2 | クライアント | EIGRP {d['eigrp_name']} AS {d['eigrp_as']} |",
    ]
    head = ("| ルータ | 位置づけ | 参加プロトコル |\n"
            "|--------|----------|----------------|\n")
    raw = [
        ("(a)", "C1:Et0/0", "RA:Et0/1", d["c1lan"], f"C1 = {d['c1lan']}2"),
        ("(b)", "RA:Et0/0", f"{a}:{d['oif']}", d["otran"], ""),
        ("(c)", f"{a}:{d['eif']}", "RB:Et0/0", d["etran"], ""),
        ("(d)", "RB:Et0/1", "C2:Et0/0", d["c2lan"], f"C2 = {d['c2lan']}2"),
    ]
    wl = max(len(x[1]) for x in raw)
    wr = max(len(x[2]) for x in raw)
    wp = max(len(x[3]) + 3 for x in raw)
    edges = [f"  {tag} {lhs:<{wl}} ── {rhs:<{wr}}   "
             f"{pfx + '/64':<{wp}}{('   ' + note) if note else ''}".rstrip()
             for tag, lhs, rhs, pfx, note in raw]
    return (head + "\n".join(rows)
            + "\n\nリンク一覧:\n```\n" + "\n".join(edges) + "\n```\n"
            + f"\nOSPFv3 の ドメイン には、RA によって注入されたところの"
              f" 外部の ルート `{d['ext']}/64` が存在する。")


V6R_INTRO = (
    # ★先頭に「あなたの組織は…運用しています」を置かない: obfuscate_md が
    #   LEAD_IN を前置するため、同一文が二重になることがある。
    "クライアントである C1 は OSPFv3 の ドメイン に、そして、C2 は EIGRP の"
    " ドメイン に、それぞれ収容されています。{asbr} は、2 つの ドメイン の"
    "境界に位置しており、双方向の 再配送 が構成されています。")


def question_md_v6redist(d, blocks, choices, stamp, form="fix", reqs=None,
                         style="prose"):
    asbr = d["m"]["ASBR"]
    state_blocks, cfg_blocks = blocks
    if reqs is None:
        reqs = v6redist_requirements(d, random.Random(0))
    if form == "cause":
        q = ("この事象の原因である可能性が、最も高いものは、どれですか。"
             "(1つを選択してください)")
        opts = render_options(choices, "prose")
    elif form in ("read", "trace"):
        q = (("示されているところの構成に基づいて、観測されるところの出力は、"
              "どれですか。(1つを選択してください)"))
        letters = [chr(65 + i) for i in range(len(choices))]
        opts = "\n".join(f"**{l}.**\n```\n{c[0]}\n```"
                         for l, c in zip(letters, choices))
    elif style == "cli":
        q = ("示されているところのすべての要件が満たされることを確実にするために、"
             "適用されなければならない構成は、どれですか。(1つを選択してください)")
        opts = render_options(choices, style)
    else:
        q = ("この問題を解決し、そして、示されているところのすべての要件が"
             "満たされることを確実にするために、必要とされる手順は、どれですか。"
             "(1つを選択してください)")
        opts = render_options(choices, style)
    if form in ("read", "trace"):
        sympt = "構成の変更の適用後の、観測の結果が、確認されようとしています。"
    else:
        sympt = ("C1 と C2 の 間の 通信 が成立しない、ということが、"
                 "報告されています。示されているところの出力および構成に基づいて、"
                 "要求されているところの動作が得られていない理由が、"
                 "判断されなければなりません。")
    return f"""# 問題 {stamp} : IPv6 の 相互 再配送 の 分析

{FIXED_NOTE}

## トポロジ

{terse_jp(V6R_INTRO.format(asbr=asbr))}

{messy_mermaid(mermaid_v6redist(d))}

{topo_tables_v6redist(d)}

## 要件

{chr(10).join(reqs)}

## 現在の状態

{terse_jp(sympt)}

{chr(10).join(state_blocks)}

## 設定抜粋

{chr(10).join(cfg_blocks)}

## 設問

{q}

## 選択肢

{opts}
"""


def answer_md_v6redist(d, choices, stamp, master_seed, subseed, form):
    letters = [chr(65 + i) for i in range(len(choices))]
    correct = [l for l, c in zip(letters, choices) if c[1]][0]
    wrongs = "\n".join(f"- **{l}**: {'(正解)' if c[1] else c[2]}"
                       for l, c in zip(letters, choices))
    kind_note = {
        "pl_transit_only": "双方の prefix-list が隣接リンクのみを許可 "
                           "→ ★include-connected が拾ったトランジットだけが渡る"
                           "(ユーザ手組みラボの原型)",
        "pl_one_side": "片方向の prefix-list のみ客先 LAN を許可 → "
                       "★NOROUTE と タイムアウト の非対称が出る",
        "rm_typo": "redistribute の参照 route-map がタイポで未定義 → "
                   "★全拒否(全許可ではない・実測)",
        "no_metric": "EIGRP 側 redistribute の metric 欠落 → "
                     "★広告ゼロ(named mode でも必要・実測)",
        "no_incl": "include-connected 欠落 → 両ドメインとも受信ゼロ(実測 E4)",
        "rm_deny_first": "route-map の先頭 deny が客先 LAN を先取り(seq 影)",
    }[d["kind"]]
    world_note = {
        "hide_transit": "トランジット秘匿 → prefix-list の**置換**が唯一適合"
                        "(★include-connected 由来の経路も route-map に従う・実測 E3)",
        "filter_frozen": "フィルタ凍結＋RT-C 以外変更禁止 → "
                         "default-information originate always + EIGRP ::/0 集約",
        "detail_static": "フィルタ凍結＋IGP でのデフォルト生成禁止 → "
                         "静的 + クライアント既定 GW(★中継だけでは伝播しない・実測 E13)",
        "default_only": "明細を持たない → デフォルト配布のみが適合(実測 E12)",
        "explicit_only": "明示許可のみ＋トランジット維持＋静的/デフォルト禁止 → "
                         "prefix-list への**追記**",
        "internal_ad": "トランジットを内部(AD90)で受ける → "
                       "af-interface の shutdown 解除(実測 E9)",
        "e1_type": "タイプ 1 の外部経路 → metric-type 1"
                   "(★E1 はコストが経路上で累積・実測 E15)",
        "pass_external": "OSPF 外部も渡す → match internal external"
                         "(★match internal は外部を落とす・実測 E10)",
    }[d["world"]]
    return f"""# 解答 {stamp}

## 正解

**{correct}**

## 仕込んだ状態

- 種別: `v6redist/{d['kind']}` — {kind_note}
- 要件世界: `{d['world']}` — {world_note}
- 出題形: {form}(機能的に「直る候補」= {', '.join(d['_works'])})
- 生成: `gen_paper_mcq.py --shape v6redist --seed {master_seed}` (sub-seed {subseed})

## 各選択肢の判定

{wrongs}

## 検証コマンドと期待される出力

- `C1# show ipv6 route ospf` に {d['c2lan']}/64(または `::/0`)が存在すること。
- `C2# show ipv6 route eigrp` に {d['c1lan']}/64(または `::/0`)が存在すること。
- `C1# ping {d['c2lan']}2` および `C2# ping {d['c1lan']}2` が、いずれも成功すること。

## ★この分野の最重要知見(BL-098 PoC 実測・poc/v6redist/README.md)

**この盤面の核心**: 再配送は両方向とも「動いて」おり、経路も 1 本ずつ渡っている。
だが渡っているのは `include-connected` が拾った **ASBR 自身の足元のリンク**だけで、
本来届けたい**客先 LAN は prefix-list に落ちている**。`show ipv6 protocols` には
両方向の Redistribution 行が正常に出るため、**壊れているように見えない**。

実測で確定した 4 つの非対称:

1. **外したつもりが外れていない** — `redistribute` は**再発行でマージ**され、
   `route-map` 節を省いて打ち直しても route-map は外れない。外すには
   `no redistribute <proto> <id>` の前置が必須(`metric` / `match` も同様)。
2. **器が無い=全拒否 / 中身が空振り=全許可** — route-map ごと未定義なら何も
   再配送されず、route-map は在って参照 prefix-list が未定義なら全部通る。
   BL-095(EIGRP leak-map)の非対称と**完全に同型**。
3. **片方向だけ修理の指紋** — 未修理側からの ping は `% No valid route`、
   修理済み側からは `..`。★`source` を指定すると `% No valid route` が
   `..` に化けて、経路欠落の証拠が消える。
4. **広告と到達は別** — 中継(RA/RB)だけに静的を置いてもクライアントには
   伝播しない。「静的ルートを設定する」は置き場所を誤ると半正解にしかならない。

その他: EIGRP 側は metric 省略で広告ゼロ(`default-metric` で救済可)/
`default-information originate` は `always` 必須(→ `OE2 [110/1]`)/
EIGRP の `summary-address ::/0` は more-specific を全抑止し ASBR 自身に
**AD 5 の Null0** を作る(上流を持たない構成ではブラックホール)。

## ENARSI ブループリント

- 1.0 Layer 3 Technologies — Configure and verify redistribution between any routing protocols
- 1.0 Layer 3 Technologies — Configure and verify routing protocol authentication / filtering (route-map, prefix-list)
"""


# --------------------------------------------------------------------------
# shape=aaa — IOS AAA(RADIUS) の読解 (gen_paper_aaa・BL-101 P1a)
# ★紙面専用: 挙動は実機確定表(poc/aaa/README.md)の写像である aaa_model.py から生成。
# ★P1a の形は read / cause / trace / evidence(fix・patch は P1b)。
# --------------------------------------------------------------------------
def pick_draw_aaa(qseed, kind):
    for kk in range(200):
        s = qseed + kk * 149
        try:
            return s, gpa.verify_choices(gpa.draw(random.Random(s), kind=kind))
        except ValueError:
            continue
    raise SystemExit(f"aaa kind={kind} が成立する seed が見つかりません({qseed})")


def aaa_evidence_blocks(d, rnd, form):
    """紙面に出すブロック群。

    ★evidence 形だけは**機器の構成を出さない**。構成を見せてしまうと
    「次に何を見るか」が自明になり、設問が成立しないため(症状とサーバ仕様のみ提示)。
    """
    state, cfg = [], []
    if form == "read":
        # 結果表そのものが選択肢なので、症状側は test aaa だけ見せる
        state.append("```\n" + gpa.trace_block(d) + "\n```")
    elif form == "trace":
        # ★BL-131(2026-08-21): 観測は出さない。従前は render_obs を出しており、
        #   選択肢が問う「結果+所要時間」が観測表に既出=表の転記で正解できた
        #   (PACK-20260820 Q2 ユーザ指摘)。構成+サーバ仕様から導出させる。
        #   導出可能性は build_choices_trace_aaa の trace_underivable が保証。
        pass
    elif form == "evidence":
        state.append(gpa.render_obs(d))
        state.append("```\n" + gpa.trace_block(d) + "\n```")
    elif form in ("patch", "patchseq"):
        # ★移行途中の構成のみを見せる(症状はまだ起きていないので出さない)
        for site in ("A", "B"):
            cfg.append(f"```\n{d['rt'][site]}# show running-config | section aaa\n"
                       + gpa.patch_state_block(d, site) + "\n```")
        return state, cfg
    elif form == "authread":
        # ★enable の debug と、enable 認証まわりの構成だけを見せる。
        #   ログイン層の観測は関係しない(遍歴が出るのは service=ENABLE だけ)。
        site = "B" if d["scope"] == "B" else "A"
        a = d["_auth"]
        state.append(f"```\n{d['rt'][site]}# debug aaa authentication\n"
                     + gpa.enable_debug_block(d, site, pw_ok=a["pw_ok"],
                                              with_list=a["with_list"],
                                              on_console=a["on_console"])
                     + "\n```")
        cfg.append(f"```\n{d['rt'][site]}# show running-config | section aaa\n"
                   + gpa.enable_cfg_block(d, site, with_list=a["with_list"])
                   + "\n```")
        return state, cfg
    elif form in ("dbgread", "dbgconf"):
        # ★debug から構成を読ませる形。症状も構成も出さない
        #   (dbgconf は構成そのものが選択肢なので、なおさら出せない)
        site = "B" if d["scope"] == "B" else "A"
        state.append(f"```\n{d['rt'][site]}# debug radius authentication\n"
                     + gpa.debug_block(d, site) + "\n```")
    else:                                   # cause
        state.append(gpa.render_obs(d))
        state.append("```\n" + gpa.trace_block(d) + "\n```")
    if form not in ("evidence", "dbgread", "dbgconf", "patch"):
        # ★両拠点の構成を出す。片方だけだと「他拠点は健全」という前提が
        #   問題文のどこにも無く、結果表を一意に決められない(出題前検分で検出)。
        for site in ("A", "B"):
            cfg.append(f"```\n{d['rt'][site]}# show running-config | section aaa\n"
                       + gpa.cfg_block(d, site) + "\n```")
    return state, cfg


def aaa_requirements(d, rnd, form=None):
    core = list(gpa.requirements(d, form))
    head, tail = core[0], core[1:]
    rnd.shuffle(tail)
    return finalize_reqs([head] + tail, rnd)


def build_choices_read_aaa(d, rnd):
    """read 形: 「誰がどこから入れるか」の結果表そのものを選択肢にする。"""
    cur, alts = gpa.read_variants(d)
    seen = {cur}
    c = [(cur, True, "")]
    rnd.shuffle(alts)
    for label, tx in alts:
        if tx in seen:
            continue
        seen.add(tx)
        c.append((tx, False, f"別の状態({label})において観測される結果である。"))
        if len(c) == 4:
            break
    if len(c) < 3:
        raise ValueError("aaa read: 選択肢が畳まれすぎ")
    order = list(range(len(c)))
    rnd.shuffle(order)
    return [c[i] for i in order]


def build_choices_trace_aaa(d, rnd):
    """trace 形: `test aaa` の文言と所要時間の組合せを読み分けさせる。

    ★BL-131: 観測表は伏せる(aaa_evidence_blocks 参照)ので、紙面材料(構成+
    サーバ仕様)だけから観測を導出できない盤面では成立しない → ValueError で
    呼び出し側が別形へ落とす。"""
    bad = gpa.trace_underivable(d)
    if bad:
        raise ValueError(f"aaa trace: 材料から観測を導出できない(同材料異観測: {bad})")
    cur, alts = gpa.trace_variants(d)
    seen = {cur}
    c = [(cur, True, "")]
    rnd.shuffle(alts)
    for label, tx in alts:
        if tx in seen:
            continue
        seen.add(tx)
        c.append((tx, False, f"別の状態({label})において観測される結果である。"))
        if len(c) == 4:
            break
    if len(c) < 3:
        raise ValueError("aaa trace: 選択肢が畳まれすぎ")
    order = list(range(len(c)))
    rnd.shuffle(order)
    return [c[i] for i in order]


AAA_INTRO = ("2 つの拠点のルータが、共通の認証サーバ群を用いて、"
             "管理者の認証を行うように構成されています。"
             "一方のルータはサーバと直結しており、"
             "他方はそのルータを経由してサーバに到達します。")


def mermaid_aaa(d):
    a, b = d["rt"]["A"], d["rt"]["B"]
    return "\n".join([
        "```mermaid", f"graph {d.get('_mmdir', 'LR')}",
        '  S1["SRV01<br/>認証サーバ"]', '  S2["SRV02<br/>認証サーバ"]',
        f'  A["{a}"]', f'  B["{b}"]',
        '  S1 ---|"a"| A', '  S2 ---|"b"| A', '  A ---|"c"| B',
        "```",
    ])


def question_md_aaa(d, blocks, choices, stamp, form="read", reqs=None):
    state_blocks, cfg_blocks = blocks
    if reqs is None:
        reqs = aaa_requirements(d, random.Random(0), form)
    if form == "cause":
        q = ("この事象の原因である可能性が、最も高いものは、どれですか。"
             "(1つを選択してください)")
        opts = render_options(choices, "prose")
    elif form == "patch":
        q = ("現在の接続が失われることなく、移行を進めるために、次に適用されなければ"
             "ならない構成は、どれですか。(1つを選択してください)")
        opts = render_options(choices, "cli")
    elif form == "patchseq":
        # ★BL-123: 手順列の構築形。順序ラベル(①/②)が選択肢に付く。
        q = ("現在の接続が失われることなく、移行を完了するために、実施されなければ"
             "ならない操作を、実施の順序とともに、2つ選択してください。")
        opts = render_options(choices, "prose")
    elif form == "fix":
        q = ("示されているところのすべての要件が満たされることを確実にするために、"
             "適用されなければならない構成は、どれですか。(1つを選択してください)")
        opts = render_options(choices, "cli")
    elif form == "dbgread":
        q = ("示されているところの出力から読み取ることができる構成は、どれですか。"
             "(1つを選択してください)")
        opts = render_options(choices, "prose")
    elif form == "authread":
        q = ("示されているところの出力について、正しい記述は、どれですか。"
             "(2つを選択してください)")
        opts = render_options(choices, "prose")
    elif form == "dbgconf":
        q = ("示されているところの出力を生じさせる構成は、どれですか。"
             "(1つを選択してください)")
        letters = [chr(65 + i) for i in range(len(choices))]
        opts = "\n".join(f"**{l}.**\n```\n{c[0]}\n```"
                         for l, c in zip(letters, choices))
    elif form == "evidence":
        nh = len(gpa.evidence_variants(d)[0])
        q = (("想定されているところの原因の、いずれであるかを、判断するために、"
              "**最も多くの候補を除外できる**出力は、どれですか。"
              "(1つを選択してください)") if nh > 2 else
             ("2 つの原因の、いずれであるかを、判断するために、"
              "次に取得されなければならない出力は、どれですか。"
              "(1つを選択してください)"))
        opts = render_options(choices, "prose")
    else:
        q = ("示されているところの構成に基づいて、観測されるところの結果は、"
             "どれですか。(1つを選択してください)")
        letters = [chr(65 + i) for i in range(len(choices))]
        opts = "\n".join(f"**{l}.**\n```\n{c[0]}\n```"
                         for l, c in zip(letters, choices))
    if form in ("patch", "patchseq"):
        # ★BL-123: 前提の明文化(「台帳・構成は示されているものが全て」)。
        #   これが無いと「書いてないことは未実施か」が不明瞭になる(20260815-003)。
        sympt = ("ローカルの認証から、認証サーバ群を用いる認証への移行が、"
                 "実施されようとしています。作業は、遠隔からの接続によって"
                 "行われています。認証サーバの利用者台帳、および、機器の構成は、"
                 "示されているものが、全てです。")
    elif form == "fix":
        sympt = ("一部の利用者が、意図されたとおりに機器を操作できない、"
                 "ということが、報告されています。")
    elif form == "authread":
        sympt = ("特権レベルへの昇格が試行された際の、デバッグの出力が、"
                 "採取されました。")
    elif form in ("dbgread", "dbgconf"):
        sympt = ("認証の動作を確認するために、デバッグの出力が、採取されました。")
    elif form == "evidence":
        hyps = gpa.evidence_variants(d)[0]
        # ★正解が先頭に来ないよう、仮説の提示順は seed で並べ替える
        # ★hash() はプロセスごとに塩が変わり決定性を壊す(監査1) → crc32 で安定化
        shown = sorted(hyps, key=lambda k: zlib.crc32(f"{d['kind']}/{k}".encode()))
        joined = " と ".join(f"**{gpa.CLAIMS[k]}**" for k in shown)
        sympt = ("利用者の認証が、意図されたとおりに行われていない、ということが、"
                 f"報告されています。原因として、{joined} の {len(shown)} つが、"
                 "想定されています。機器の構成は、まだ取得されていません。")
    elif form in ("read", "trace"):
        sympt = "構成の適用後の、観測の結果が、確認されようとしています。"
    else:
        sympt = ("一部の利用者が、機器にログインできない、ということが、"
                 "報告されています。示されているところの出力および構成に基づいて、"
                 "要求されているところの動作が得られていない理由が、"
                 "判断されなければなりません。")
    cfg_sec = ("\n## 設定抜粋\n\n" + chr(10).join(cfg_blocks)) if cfg_blocks else ""
    return f"""# 問題 {stamp} : 認証 の 分析

{FIXED_NOTE}

## トポロジ

{terse_jp(AAA_INTRO)}

{messy_mermaid(mermaid_aaa(d))}

### 認証サーバの仕様

{gpa.server_spec(d)}

### ルータのアドレス

{gpa.addr_table(d)}

## 要件

{chr(10).join(reqs)}

## 現在の状態

{terse_jp(sympt)}

{chr(10).join(state_blocks)}
{cfg_sec}

## 設問

{q}

## 選択肢

{opts}
"""


def answer_md_aaa(d, choices, stamp, master_seed, subseed, form):
    letters = [chr(65 + i) for i in range(len(choices))]
    # ★複数正解(authread は 2 つ選択)に対応。単一正解のときは従来どおり 1 文字。
    hits = [l for l, c in zip(letters, choices) if c[1]]
    correct = "・".join(hits)
    why = "\n".join(f"- **{l}**: {c[2]}" for l, c in zip(letters, choices) if c[2])
    # ★patch 形は盤面を no_lockout 世界(移行前・機器側に欠陥なし)へ組み直すため、
    #   抽選された故障種は盤面に存在しない。種別行にそのまま出すと
    #   「この故障が盤面にある」と誤読される(2026-08-16 レビュー誤導で実害)。
    kind_line = (f"- 種別: `aaa/{form}`(移行順序。抽選種 `{d['kind']}` は"
                 "盤面に**含まれない**=機器側の構成に欠陥は無い)"
                 if form in ("patch", "patchseq") else
                 f"- 種別: `aaa/{d['kind']}` — 要件世界 `{d['world']}` / "
                 f"故障拠点 `{d['scope']}`")
    patch_note = ("\n- 本質: **ローカル DB とサーバ台帳の差分、または console 専用"
                  "リストの欠落**。前提が欠けたまま切り替えると Reject は local に"
                  "落ちず、締め出される。「切っても誰も切れない」状態を先に作る手"
                  "(patchseq では ①前提作業→②切替 の順序)だけが正解になる。"
                  if form in ("patch", "patchseq") else "")
    return f"""# 解答 {stamp}

## 正解

**{correct}**

## 解説

{kind_line}
- 形式: `{form}`{patch_note}
- 生成: `gen_paper_mcq.py --shape aaa --seed {master_seed}` (sub-seed {subseed})

{why}

## ★この分野の最重要知見(BL-101 PoC 実測・poc/aaa/README.md)

**拒否(Reject)と無応答(timeout)は、まったく別のものである。**

- `group <G> local` の `local` は、**サーバが応答しないときにだけ**使われる。
  サーバが**拒否を返した場合は、後段の手段へは進まない**。
  local に登録されている利用者であっても、サーバが拒否すればログインできない。
- この原則は **認証・認可・特権昇格の 3 層すべて**で成立する。
  昇格を `group <G> enable` とした場合も、サーバに `$enab15$` が無ければ拒否となり、
  enable secret へは落ちない。
- **権限レベルは認可が与える。** 認可の方式リストが無ければ、
  `username X privilege 15` の利用者であっても権限レベルは 1 になる。
- 応答が無い場合の待ち時間は
  `timeout × (retransmit + 1) × 到達できないサーバ数` で決まる。
- **共有鍵の不一致と、送信元アドレスの誤りは、`test aaa` と `show aaa servers`
  では区別できない。** いずれも `No authoritative response from any server.` となり、
  所要時間も同じになる。**区別できるのは `debug radius authentication` である。**
  鍵の不一致では応答が届いており `Response (n) failed decrypt` が出る。
  送信元の誤りでは `cfg_addr=0.0.0.0` と
  `RADIUS/ENCODE: Best Local IP-Address ...` が出て、要求の送信元が
  意図した Loopback ではないことが読み取れる。
- **未定義の方式リストを参照した回線は、既定の方式リストで動作する。**
  そのため「リストを適用し忘れた場合」と「未定義のリストを参照した場合」は、
  症状がまったく同じになる。

## ENARSI ブループリント

- 3.0 Infrastructure Security — Troubleshoot device security using IOS AAA (TACACS+, RADIUS, local database)
"""


# --------------------------------------------------------------------------
# shape=bgpbest — BGP ベストパス読解 (gen_paper_bgpbest・BL-112)
# ★紙面専用: 表・detail は poc/bgpbest 実測の byte 写し(レンダラ selftest で保証)。
# ★決定リストの挙動は bgpbest_model.py(B番号= poc/bgpbest/README.md)。
# --------------------------------------------------------------------------
def pick_draw_bgpbest(qseed, kind, forms=None, worlds=None):
    for kk in range(200):
        s = qseed + kk * 149
        rnd = random.Random(s)
        world = None
        if worlds and gbb.worlds_for(kind):
            cand = [w for w in gbb.worlds_for(kind) if w in worlds]
            if not cand:
                raise SystemExit(
                    f"bgpbest kind={kind} は worlds {worlds} を持ちません")
            world = rnd.choice(cand)
        try:
            return s, gbb.verify_choices(gbb.draw(rnd, kind=kind, world=world))
        except ValueError:
            continue
    raise SystemExit(f"bgpbest kind={kind} が成立する seed がありません({qseed})")


def bgpbest_blocks(d, rnd, form):
    """紙面に出すブロック(state, cfg)。

    ★detail は「それでしか読めない情報」がある盤面で必ず出す(igp= (metric N)/
    rid= RID と BGP Bestpath: 行/ nh_invalid= (inaccessible)/ oldest= Updated on)。
    表だけで足りる盤面でも 35% は detail を添えて情報過多にする(簡単すぎ防止)。
    """
    v = d["vname"]
    # ★read 形は「取り下げ直後・選出前」(B1 実測の no best path 過渡)で見せる。
    #   `>` を出すと答えが表に書いてあるため。
    nb = form == "read"
    state = [f"```\n{v}# show ip bgp\n{gbb.render_table(d, nobest=nb)}\n```"]
    if d["detail_need"] or d["kind"] in ("med_cross", "lp_ebgp") \
            or rnd.random() < 0.35:
        state.append(f"```\n{v}# show ip bgp {d['prefix']}\n"
                     f"{gbb.render_detail(d, nobest=nb)}\n```")
    if d["kind"] == "remote_lp":
        rv = gbb.remote_view(d)
        # ★「次の抜粋」と書かない(出力順のランダム化で別ブロックの直前に来ると
        #   存在しない物を指す文になる)。PE01 を名指しして位置非依存にする。
        state.append("PE01 の抜粋は、対向 AS の運用者から、提供を受けたもの"
                     "です。\n"
                     f"```\nPE01# show ip bgp {d['own_prefix']}\n"
                     f"{gbb.render_detail(rv)}\n```")
    cfg = [f"```\n{v}# show running-config | section router bgp\n"
           f"{gbb.bgp_cfg_block(d)}\n```"]
    rm = gbb.rmap_cfg_block(d)
    if rm:
        cfg.append(f"```\n{v}# show running-config | section route-map\n"
                   f"{rm}\n```")
    st = gbb.static_cfg_block(d)
    if st:
        cfg.append(f"```\n{v}# show running-config | include ip route\n"
                   f"{st}\n```")
    bc = gbb.border_cfg_block(d)
    if bc:
        cfg.append(f"```\n{d['bname']['c1']}# show running-config | "
                   f"section router bgp\n{bc}\n```")
    return state, cfg


def bgpbest_symptom(d, form):
    # ★oldest 決着の盤面は「クリア/リフレッシュ未実施」を明記する。
    #   Updated on はソフト・リフレッシュでも更新されてしまう(B16 で確認)ので、
    #   これを言わないと受信順が厳密には読めない(poc/bgpbest/README.md)。
    fresh = ("なお、各経路の受信の後、セッションのクリア、および、ソフト・"
             "リフレッシュは、実施されていません。"
             if d["expect"] == "oldest" else "")
    if form == "read":
        return ("外部との 1 つのセッションが失われ、それまで使用されていた"
                "ところの経路は、取り下げられました。ルータは、残るところの"
                "経路からの、ベストパスの選出を、行おうとしています。"
                "示されているところの出力は、その時点で、採取されたものです。"
                + fresh)
    if form == "why":
        return ("ベストパスの選出の結果について、その根拠が、"
                "確認されようとしています。") + fresh
    if form == "fix":
        if d["world"] in ("return_med", "return_prepend"):
            return (f"対向 AS({d['as_a']})からの、戻りのトラフィックが、"
                    f"{d['ip']['a1']} 側のリンクに、集中しています。"
                    "なお、対向 AS 内の経路選択は、既定値のままです。")
        return (f"現在、{d['prefix']}/24 への転送は、要件に適合しないところの"
                "経路を、使用しています。")
    k = d["kind"]
    if k == "med_cross":
        return ("事業者との合意に基づき、MED の値によって、経路の優先が、"
                "表現されています。しかしながら、ベストパスの選出の結果は、"
                "その値を、反映していません。")
    if k == "weight_remote":
        return (f"運用チームは、AS 全体のトラフィックを {d['ispa']} 経由と"
                f"することを意図して、境界ルータ {d['bname']['c1']} に、"
                f"示されているところの設定を、投入しました。しかしながら、"
                f"{d['vname']} のベストパスは、変更されていません。")
    if k == "lp_ebgp":
        return ("運用チームは、対向 AS の経路選択に影響を与えることを意図して、"
                "示されているところの route-map を、外部の近隣に対して、"
                "適用しました。しかしながら、対向 AS から受信するところの"
                "トラフィックの経路は、変更されていません。")
    if k == "remote_lp":
        return (f"運用チームは、戻りのトラフィックを {d['ip']['a2']} 側の"
                "リンクへ移すことを意図して、示されているところの MED を、"
                "設定しました。対向 AS の機器において、値が受信されていることは、"
                "確認できています。しかしながら、トラフィックは、"
                "変更されていません。")
    if k == "nh_invalid":
        return (f"境界ルータ {d['bname']['c1']} を経由するところの経路が、"
                "優先されるように、意図されています。しかしながら、"
                "その経路は、選択されていません。")
    return "ベストパスの選出が、意図されたとおりに、行われていません。"


def bgpbest_intro(d):
    lines = [f"自社(AS {d['own_as']})のルータ {d['vname']} は、"
             f"外部のネットワーク {d['prefix']}/24 への到達性を、"
             "複数の経路を通じて、確立しています。"]
    keys = {p["key"] for p in d["paths"]}
    if keys & {"a1", "a2"}:
        lines.append(f"{d['ispa']}(AS {d['as_a']}) とは、"
                     + ("2 本のリンクで、" if {"a1", "a2"} <= keys else "")
                     + "接続されています。")
    if "b1" in keys:
        lines.append(f"{d['ispb']}(AS {d['as_b']}) とも、接続されています。")
    if keys & {"c1", "c2"}:
        lines.append("一部の経路は、自 AS 内の境界ルータから、iBGP で、"
                     "学習されています。")
    if d["kind"] == "remote_lp" or d.get("world") in ("return_med",
                                                      "return_prepend"):
        lines.append(f"自社は、{d['own_prefix']}/24 を、両方のリンクを通じて、"
                     "広告しています。")
    return " ".join(lines)


def question_md_bgpbest(d, blocks, choices, stamp, form="read", reqs=None):
    state_blocks, cfg_blocks = blocks
    if reqs is None:
        reqs = gbb.requirements(d, random.Random(0), form)
    if form == "fix":
        q = ("示されているところのすべての要件が満たされることを確実にするために、"
             "適用されなければならない構成は、どれですか。(1つを選択してください)")
        opts = render_options(choices, "cli")
    elif form == "cause":
        q = ("この事象の原因である可能性が、最も高いものは、どれですか。"
             "(1つを選択してください)")
        opts = render_options(choices, "prose")
    elif form == "why":
        q = ("示されているところの出力において、ベストパスの選出を決定づけた"
             "要素は、どれですか。(1つを選択してください)")
        opts = render_options(choices, "prose")
    else:
        q = (f"示されているところの出力に基づいて、この後、{d['prefix']}/24 の"
             "ベストパスとして選出され、転送に使用されるところの経路は、"
             "どれですか。(1つを選択してください)")
        opts = render_options(choices, "prose")
    sympt = bgpbest_symptom(d, form)
    cfg_sec = ("\n## 設定抜粋\n\n" + chr(10).join(cfg_blocks)) if cfg_blocks else ""
    return f"""# 問題 {stamp} : BGP 経路選択 の 分析

{FIXED_NOTE}

## トポロジ

{terse_jp(bgpbest_intro(d))}

{messy_mermaid(gbb.mermaid_bgpbest(d))}

## 要件

{chr(10).join(reqs)}

## 現在の状態

{terse_jp(sympt)}

{chr(10).join(state_blocks)}
{cfg_sec}

## 設問

{q}

## 選択肢

{opts}
"""


def answer_md_bgpbest(d, choices, stamp, master_seed, subseed, form):
    letters = [chr(65 + i) for i in range(len(choices))]
    hits = [l for l, c in zip(letters, choices) if c[1]]
    correct = "・".join(hits)
    why = "\n".join(f"- **{l}**: {c[2]}" for l, c in zip(letters, choices)
                    if c[2])
    import bgpbest_model as bm
    steps = []
    for step, _sv, killed in d["trace"]:
        names = "、".join(gbb.path_label(d, k) for k in killed)
        steps.append(f"- {bm.STEP_JA[step]} — ここで {names} が除外される。")
    trace_md = "\n".join(steps) if steps else "- (候補が 1 本しかない)"
    world = d.get("world") or "-"
    return f"""# 解答 {stamp}

## 正解

**{correct}**

## 解説

- 種別: `bgpbest/{d['kind']}` — 要件世界 `{world}` / 決め手 `{d['expect']}`
- 形式: `{form}`
- 生成: `gen_paper_mcq.py --shape bgpbest --seed {master_seed}` (sub-seed {subseed})

### 消去の遍歴(決定リストの適用)

{trace_md}

決め手= **{bm.STEP_JA.get(d['expect'], d['expect'])}**。

{why}

## ★この分野の最重要知見(BL-112 PoC 実測・poc/bgpbest/README.md)

**ベストパスは weight → LOCAL_PREF → 自機起源 → AS-PATH 長 → origin → MED →
eBGP/iBGP → IGP メトリック → (最古) → RID の順で、最初に差が付いた段で決まる。**

- **weight はローカル専用**であり、設定したルータの外には作用しない(伝播しない)。
- **LOCAL_PREF は iBGP でのみ交換される。** eBGP の近隣へ set しても送信されない
  (設定は無警告で受理される= 「設定はあるのに効かない」型の罠・B16 実測)。
- **MED は同一の隣接 AS から受信した経路の間でしか比較されない**(B8/P4 実測)。
  異なる AS 間で比較させるには `bgp always-compare-med` が要る(clear 不要で反転)。
- **next-hop が解決できない経路は、候補にすら入らない。** ★表(`show ip bgp`)では
  `*`(valid) のまま表示され見分けが付かない。detail の `(inaccessible)` が唯一の
  証拠(B15 実測)。
- eBGP 同士の全段タイは**最も古い経路が勝ち続ける**(新しい等価経路は奪えない・
  B13b 実測)。`bgp bestpath compare-routerid` を入れるとこの段は使われなくなり、
  RID 最小で決定化される(clear 不要・11 秒・B13c 実測)。
- detail の `(metric N)` は **next-hop への IGP メトリック**(段8 の唯一の観測点)。
  MED 欠落の経路は Metric 列が空欄になり、detail では `metric` 句ごと消える(B17)。

## ENARSI ブループリント

- 1.0 Layer 3 — Troubleshoot BGP path preference (attributes and best-path) (1.11.c)
"""


# --------------------------------------------------------------------------
# shape=copp — コントロール・プレーン・ポリシング (gen_paper_copp 流用・BL-125)
# ★紙面専用: 証拠は PoC 実測(poc/copp/probes P0〜P6・IOL 17.15)の byte 写し。
#   カウンタは分類→police モデル(gen_paper_copp.outcomes)から決定的に導く。
# --------------------------------------------------------------------------
def pick_draw_copp(qseed, kind):
    for kk in range(200):
        s = qseed + kk * 139
        try:
            return s, gpc.draw(random.Random(s), kind=kind)
        except ValueError:
            continue
    raise SystemExit(f"copp kind={kind} が成立する seed が見つかりません({qseed})")


# --------------------------------------------------------------------------
# shape=mpls — MPLS L3VPN の知識(term 群)と VRF 構成の読解(vrfcfg 群)(gen_paper_mpls・BL-169)
# ★紙面専用。term 群は事実ベース(タグ排他)、vrfcfg 群は rt_model(RT 集合→到達)で一意性を機械検証。
#   独自の節構成(シナリオ/設問/対応させる項目/選択肢)なので obfuscate_md はタイトルだけ触る。
# --------------------------------------------------------------------------
def pick_draw_mpls(qseed, kind, forms=None, worlds=None):
    for kk in range(200):
        s = qseed + kk * 139
        rnd = random.Random(s)
        ws = [w for w in gpm.worlds_for(kind) if not worlds or w in worlds] \
            or gpm.worlds_for(kind)
        world = None if ws == ["-"] else rnd.choice(ws)
        try:
            return s, gpm.draw(rnd, kind, world)
        except ValueError:
            continue
    raise SystemExit(f"mpls kind={kind} が成立する seed が見つかりません({qseed})")


def question_md_mpls(d, choices, stamp, form):
    before, ask, ch_md, terms_md = gpm.question_body(d, choices, form)
    title = ("MPLS の用語と動作" if d["kind"] in gpm.TERM_KINDS
             else "MPLS L3VPN の VRF 構成の分析")
    parts = [f"# 問題 {stamp} : {title}", "", FIXED_NOTE, ""]
    if before:
        parts += ["## シナリオ", "", before, ""]
    parts += ["## 設問", "", ask, ""]
    if terms_md:
        parts += [terms_md, ""]
    parts += ["## 選択肢", "", ch_md, ""]
    return "\n".join(parts)


def answer_md_mpls(d, choices, stamp, master_seed, subseed, form):
    body = gpm.answer_body(d, choices, form)
    form_note = {"allthat": "(数非明示= 正解の数は設問に示さない・正解集合は事実ベースから機械決定)",
                 "match": "(組合せ形= 解答UIは BL-168・正解は全単射)",
                 "fix": "(works>=2・規約適合==1 を draw 時に機械検証)",
                 "select2": "(正解ちょうど2・「真だが設問外」の肢を含み得る)"}.get(form, "")
    return f"""# 解答 {stamp}

{body}

## 仕込んだ状態

- 種別: `mpls/{d['kind']}` — {gpm.CORE[d['kind']]}
- 要件世界: `{d['world']}`
- 出題形: {form}{form_note}
- 生成: `gen_paper_mcq.py --shape mpls --seed {master_seed}` (sub-seed {subseed})
"""


# --------------------------------------------------------------------------
# shape=svc — Services 即答形(SNMP/SSH/syslog/NTP/archive/CEF/転送/DNAC・BL-170)
# ★紙面専用。知識形は事実ベース(タグ排他)、分析形は小さな真偽関数＋実測 exhibit。
#   独自の節構成なので obfuscate_md はタイトルだけ触る(mpls と同様)。
# --------------------------------------------------------------------------
def pick_draw_kb(shape, qseed, kind, forms=None):
    """svc 型ファミリ共通: kind が成立する seed を探して draw する。"""
    mod = KB_FAMILIES[shape]
    for kk in range(200):
        s = qseed + kk * 149
        rnd = random.Random(s)
        try:
            return s, mod.draw(rnd, kind)
        except ValueError:
            continue
    raise SystemExit(f"{shape} kind={kind} が成立する seed が見つかりません({qseed})")


SVC_TITLES = {
    "ssh": "SSH の有効化と vty の構成", "snmp": "SNMP の動作の分析",
    "log": "syslog のレベルとタイムスタンプ", "ntp": "NTP の同期の分析",
    "archive": "構成の管理(archive)", "cef": "CEF の出力の読解",
    "copy": "ファイル転送", "dnac": "Cisco DNA Center の Assurance",
    "light": "監視・可用性の構成の点検",
    "dbgpkt": "debug ip packet の出力の読解", "prec": "IP precedence と DSCP の指定", "bfd": "BFD の間隔とネゴシエーション",
}


KB_TITLES = {"svc": SVC_TITLES, "fhs": gpf.TITLES, "ospfdbg": god.TITLES, "dhcp6": gd6.TITLES, "dmvpn": gdm.TITLES, "eigrpkb": gek.TITLES,
             "bgppol": gbp.TITLES, "rtbasic": grt.TITLES, "cloze": gcl.TITLES, "stp": gst.TITLES, "fhrp": gfh.TITLES, "spvpn": gsp.TITLES, "spcore": gspc.TITLES, "spmig": gspm.TITLES}


def question_md_kb(shape, d, choices, stamp, form):
    mod = KB_FAMILIES[shape]
    before, ask, ch_md, terms_md = mod.question_body(d, choices, form)
    title = KB_TITLES[shape].get(d["kind"], "ネットワーク・サービス")
    parts = [f"# 問題 {stamp} : {title}", "", FIXED_NOTE, ""]
    if before:
        parts += ["## シナリオ", "", before, ""]
    parts += ["## 設問", "", ask, ""]
    if terms_md:
        parts += [terms_md, ""]
    parts += ["## 選択肢", "", ch_md, ""]
    return "\n".join(parts)


def answer_md_kb(shape, d, choices, stamp, master_seed, subseed, form):
    mod = KB_FAMILIES[shape]
    body = mod.answer_body(d, choices, form)
    form_note = {"allthat": "(数非明示= 正解の数は設問に示さない・正解集合は事実ベースから機械決定)",
                 "match": ("(穴埋め形= 解答UIは BL-168 の組合せ形を流用・語群 8 のうち正解 4・全単射ではない)"
                           if shape == "cloze" else
                           "(全ポート記入= 表のセルに穴埋め形の UI(BL-198)・記号は何度でも使う・全空欄が正しいときだけ正答・BL-226)"
                           if d.get("kind") in ("s_rolemap", "h_path", "h_acl") else "(組合せ形= 解答UIは BL-168・正解は全単射)"),
                 "select2": "(正解ちょうど2・「真だが設問外」の肢を含み得る)",
                 "read": "(exhibit は poc/svc-paper の実測書式)",
                 "fix": "(真偽関数で「直る候補==1」を draw 時に機械検証)"}.get(form, "")
    return f"""# 解答 {stamp}

{body}

## 仕込んだ状態

- 種別: `{shape}/{d['kind']}` — {mod.CORE[d['kind']]}
- 出題形: {form}{form_note}
- 生成: `gen_paper_mcq.py --shape {shape} --seed {master_seed}` (sub-seed {subseed})
"""


def copp_counters(d, st, rnd):
    """`show policy-map control-plane` の忠実な描画(実測書式 P0〜P6)。
    ★書式罠を再現: bc 1500/burst 2 は自動既定が show にだけ出る・
    pps ポリサは bytes 欄がパケット数・瞬時レート行は bps のみ 4 桁 0 詰め。"""
    vs = gpc.vectors(d)
    n = {"ssh": rnd.randint(15, 60), "mon": rnd.randint(8, 30),
         "ospf": rnd.randint(20, 90), "flood": rnd.randint(220, 380)}
    cls_of = {}
    for name, v in vs.items():
        if not v["punt"]:
            continue
        c = gpc.classify(d, st, v)
        cls_of[name] = c["name"] if c else None

    def police_lines(pol, matched):
        total = sum(n[m] for m in matched)
        exc = 0
        if any(vs[m]["rate"] == "high" for m in matched):
            exc = max(1, n["flood"] * (9 + rnd.randint(0, 5)) // 100)
        conf = total - exc
        if pol["unit"] == "pps":
            head = f"          rate {pol['rate']} pps, burst 2 packets"
            cb, eb = conf, exc             # ★PoC P5: bytes 欄=パケット数(書式罠)
            tail = "        conformed 0 pps, exceeded 0 pps"
        else:
            head = "          cir 8000 bps, bc 1500 bytes"
            fac = (114 if any(vs[m]["proto"] == "icmp" for m in matched)
                   else rnd.choice([64, 92, 156]))
            cb, eb = conf * fac, exc * fac
            r = (rnd.choice([2000, 3000, 4000])
                 if any(vs[m]["rate"] == "high" for m in matched) else 0)
            tail = f"        conformed {r:04d} bps, exceeded 0000 bps"
        return ["      police:", head,
                f"        conformed {conf} packets, {cb} bytes; actions:",
                f"          {pol['conform']} ",
                f"        exceeded {exc} packets, {eb} bytes; actions:",
                f"          {pol['exceed']} ",
                tail]

    L = ["Control Plane ", "", f"  Service-policy input: {d['pm']}"]
    for c in st["classes"]:
        matched = [m for m, cn in cls_of.items() if cn == c["name"]]
        L += ["", f"    Class-map: {c['name']} (match-all)  ",
              f"      Match: access-group {c['acl']}"]
        if c["police"]:
            L += police_lines(c["police"], matched)
    matched_def = [m for m, cn in cls_of.items() if cn is None]
    L += ["", "    Class-map: class-default (match-any)  ", "      Match: any"]
    if st["cdefault"]:
        L += police_lines(st["cdefault"], matched_def)
    return "\n".join(L)


def copp_evidence(d, rnd, form):
    """紙面に出すブロック群(state=カウンタ / cfg=構成)。"""
    st = gpc.state(d)
    dut, ext = d["m"]["DUT"], d["m"]["EXT"]
    state_blocks = [f"```\n{dut}# show policy-map control-plane\n"
                    + copp_counters(d, st, rnd) + "\n```"]
    cfg_blocks = [f"```\n{dut}# show running-config | section control-plane\n"
                  f"control-plane\n service-policy input {d['pm']}\n```"]
    acl_txt = "\n".join(gpc.acl_show(num, st["acls"][num])
                        for num in sorted(st["acls"])) or "(出力なし)"
    cfg_blocks.append(f"```\n{dut}# show access-lists\n{acl_txt}\n```")
    cfg_blocks.append(
        f"```\n{dut}# show running-config | section interface\n"
        f"interface {d['ifaces']['out']}\n"
        f" description === to {ext} ===\n"
        f" ip address {d['out_ip']} 255.255.255.252\n"
        f"interface {d['ifaces']['in']}\n"
        f" ip address {d['in_ip']} 255.255.255.0\n```")
    # ★vty は常設(曖昧要件世界の一意補完の錨= transport input ssh。
    #   曖昧盤面だけに出すと存在自体が指紋になるため、常に出す)
    cfg_blocks.append(
        f"```\n{dut}# show running-config | section line\n"
        "line con 0\n logging synchronous\nline vty 0 4\n login local\n"
        " transport input ssh\n```")
    return state_blocks, cfg_blocks


def copp_requirements(d, rnd, form):
    nms, att = d["nms"], d["att"]
    core = [
        "ルータ自身に宛てられた(コントロール・プレーンにおいて処理される)"
        "トラフィックの保護は、control-plane の input のサービス・ポリシーに"
        "よって、実装されなければなりません。",
        f"管理のステーション {nms} からの SSH によるアクセス、および、"
        "ルーティング・プロトコルの隣接関係は、影響を受けてはなりません。",
    ]
    world_txt = {
        "w_block": [
            f"攻撃元 {att} からの、ルータ自身に宛てられた ICMP は、レートに"
            "関わらず、完全に破棄されなければなりません。",
            f"監視のためのホスト {nms} からの ping による死活監視は、"
            "安定して維持されなければなりません。",
            "ルータを通過するところのトラフィックの転送に、影響が"
            "与えられてはなりません。"],
        "w_limit": [
            "問題となっているトラフィックへの対処のための分類において、"
            "特定の発信元のアドレスを名指しにするところのエントリの使用は、"
            "認められていません(対策は、汎用のものとすること)。",
            "ルータ自身に宛てられた ICMP は、専用の class において帯域が"
            "制限され、そして、超過するトラフィックは破棄されなければ"
            "なりません。",
            "class-default の扱いは、変更されてはなりません。",
            "ルータを通過するところのトラフィックの転送に、影響が"
            "与えられてはなりません。"],
        "w_protect": [
            "SSH およびルーティング・プロトコルのトラフィックは、明示の "
            "class によって分類され、いかなる制限も受けてはなりません。",
            "上記以外の、ルータ自身に宛てられたトラフィックは、class-default "
            "において帯域が制限され、超過は破棄されなければなりません。",
            "特定の用途または発信元ごとの class の追加は、認められていません。",
            "ルータを通過するところのトラフィックの転送に、影響が"
            "与えられてはなりません。"],
        "w_monitor": [
            "導入の第1段階として、いかなるトラフィックも、破棄されては"
            "なりません。",
            "ルータ自身に宛てられた ICMP は、police の統計によって計測され"
            "なければなりません。"],
    }[d["world"]]
    # ★曖昧要件(BL-113 の3条件下・P2): 管理アクセスのプロトコル名を落とす。
    #   盤面の vty(transport input ssh)が一意補完の錨= 管理アクセス=SSH。
    if d.get("vague"):
        core[1] = ("運用のために必要とされる、ルータへの管理のアクセス、"
                   "および、ルーティング・プロトコルの隣接関係は、影響を"
                   "受けてはなりません。")
        if d["world"] == "w_protect":
            world_txt = list(world_txt)
            world_txt[0] = ("運用のために必要とされる管理のアクセス、および、"
                            "ルーティング・プロトコルのトラフィックは、明示の "
                            "class によって分類され、いかなる制限も受けては"
                            "なりません。")
    core += world_txt
    # ★「管理のための構成(SSH/SNMP/NTP)を変更しない」ダミーは、管理 class の
    #   是正候補と紛れるため使わない
    core += rnd.sample([x for x in REQ_DECOYS if "SSH" not in x], 1)
    rnd.shuffle(core)
    return finalize_reqs(core, rnd)


def copp_symptom(d):
    att, nms, srv = d["att"], d["nms"], d["srv"]
    k, w = d["kind"], d["world"]
    if w == "w_monitor" and k in ("undef_acl", "deny_misread"):
        tgt = ("計測の目的で導入されたポリシーのカウンタが、まったく増加して"
               "いない" if k == "undef_acl" else
               f"発信元 {att} からの、ルータ自身に宛てられた ICMP が、"
               "ポリシーの統計にまったく計上されていない")
        return f"{tgt}、ということが、報告されています。"
    return {
        "undef_acl":
            f"外部の発信元 {att} からの、ルータ自身に宛てられた大量の ICMP "
            "が、制限されずに処理され続けている、ということが、報告されて"
            "います。CPU の使用率は高いままであり、そして、ポリシーの"
            "カウンタは増加していません。",
        "deny_misread":
            f"攻撃元 {att} を拒否するためのエントリが追加された直後から、"
            "当該の発信元からの、ルータ自身に宛てられた ICMP が、まったく"
            "制限されなくなった、ということが、報告されています。その他の"
            "発信元からの ICMP は、想定のとおり制限されています。",
        "exceed_transmit":
            "ポリシーのカウンタは増加しているにもかかわらず、超過する"
            "トラフィックが破棄されていない、ということが、報告されています。",
        "conform_drop":
            f"{nms} からの SSH のセッションが、確立されることができない、"
            "ということが、報告されています。ICMP に対する制限は、想定の"
            "とおり動作しています。",
        "class_order":
            f"攻撃元 {att} からの、ルータ自身に宛てられた ICMP は、帯域は"
            "制限されているものの、完全には破棄されていない、ということが、"
            "報告されています。",
        "cdefault_police":
            "外部からの大量の ICMP の発生の時間帯において、SSH のセッションが"
            "断続的に切断され、そして、ルーティング・プロトコルの隣接関係が"
            "フラップする、ということが、報告されています。",
        "transit_expect":
            f"サーバ {srv} に宛てられた大量の ICMP が、構成されている"
            "ポリシーによって制限されることが期待されたにもかかわらず、"
            "まったく制限されていない、ということが、報告されています。"
            "ルータ自身に宛てられたトラフィックへの制限は、動作しています。",
    }[k]


COPP_INTRO = (
    "あなたの会社の拠点のルータ {dut} は、上流のルータ {ext} を経由して、"
    "外部のネットワークへ接続されています。社内の LAN には、管理のステーション "
    "{nms} およびサーバ {srv} が存在し、そして、{dut} と {ext} の間では、"
    "ルーティング・プロトコルの隣接関係が確立されています。{dut} には、"
    "コントロール・プレーンを保護するためのサービス・ポリシーが、"
    "構成されています。")


def mermaid_copp(d):
    dut, ext = d["m"]["DUT"], d["m"]["EXT"]
    return "\n".join([
        "```mermaid",
        f"graph {d.get('_mmdir', 'LR')}",
        f'  ATT(["外部 {d["att"]}"])',
        f'  EXT["{ext}<br/>上流のルータ"]',
        f'  DUT["{dut}<br/>被験のデバイス"]',
        f'  LAN(["社内 LAN<br/>{d["nms"]} / {d["srv"]}"])',
        "  ATT --- EXT",
        "  EXT --- DUT",
        "  DUT --- LAN",
        "```"])


def topo_links_copp(d):
    dut, ext = d["m"]["DUT"], d["m"]["EXT"]
    return "\n".join([
        "| 対象 | 内容 |",
        "|------|------|",
        f"| {dut} ⇔ {ext}（外部側） | {d['ifaces']['out']}・"
        f"{d['out_net']}.0/30（{dut}={d['out_ip']} / {ext}={d['ext_ip']}） |",
        f"| {dut} ⇔ 社内 LAN | {d['ifaces']['in']}・{d['in_net']}.0/24"
        f"（{dut}={d['in_ip']}） |",
        f"| 管理のステーション（NMS） | {d['nms']}（SSH / ping の発信元） |",
        f"| サーバ | {d['srv']} |",
        f"| 外部の発信元 | {d['att']} |"])


def question_md_copp(d, blocks, choices, stamp, form="fix", reqs=None,
                     style="prose"):
    dut = d["m"]["DUT"]
    state_blocks, cfg_blocks = blocks
    if reqs is None:
        reqs = copp_requirements(d, random.Random(0), form)
    if form == "cause":
        q = ("この事象の原因である可能性が、最も高いものは、どれですか。"
             "(1つを選択してください)")
        opts = render_options(choices, "prose")
    elif form == "read":
        q = (f"{d['_read_target']}は、示されているところの構成のもとで、"
             "どのように扱われますか。(1つを選択してください)")
        opts = render_options(choices, "prose")
    elif form == "select2":
        q = ("示されているところの構成の挙動に関する記述として、正しいものは、"
             "どれとどれですか。(2つを選択してください)")
        opts = render_options(choices, "prose")
    elif form == "allthat":
        # ★数非明示(all-that-apply・§0): 選ぶ個数は示さない
        q = ("次のトラフィックのうち、示されているところのポリシーの police の"
             "アクション(適合・超過としての計数と処理)の対象になるものを、"
             "すべて選んでください。")
        opts = render_options(choices, "prose")
    elif style == "cli":
        q = ("示されているところのすべての要件が満たされることを確実にするために、"
             "適用されなければならない構成は、どれですか。(1つを選択してください)")
        opts = render_options(choices, style)
    else:
        q = ("この問題を解決し、そして、示されているところのすべての要件が"
             "満たされることを確実にするために、必要とされる手順は、どれですか。"
             "(1つを選択してください)")
        opts = render_options(choices, style)
    # ★読解系(read/select2/allthat)は「壊れの訴え」を語らない(挙動レビューの体)
    sympt = ("導入されているところの保護の構成について、その挙動のレビューが、"
             "実施されています。" if form in ("read", "select2", "allthat")
             else copp_symptom(d))
    intro = COPP_INTRO.format(dut=dut, ext=d["m"]["EXT"], nms=d["nms"],
                              srv=d["srv"])
    topo = mermaid_copp(d) + "\n\n" + topo_links_copp(d)
    return f"""# 問題 {stamp} : コントロール・プレーンの保護の分析

{FIXED_NOTE}

## トポロジ

{terse_jp(intro)}

{topo}

## 要件

{chr(10).join(reqs)}

## 現在の状態

{terse_jp(sympt)}

{chr(10).join(state_blocks)}

## 設定抜粋

{chr(10).join(cfg_blocks)}

## 設問

{q}

## 選択肢

{opts}
"""


def answer_md_copp(d, choices, stamp, master_seed, subseed, form):
    letters = [chr(65 + i) for i in range(len(choices))]
    correct = "・".join(l for l, c in zip(letters, choices) if c[1])
    wrongs = "\n".join(f"- **{l}**: {'(正解)' if c[1] else c[2]}"
                       for l, c in zip(letters, choices))
    kind_note = {
        "undef_acl": "class の参照 ACL が未定義 → ★どの punt にも一致しない"
                     "(0 match のサイレント失効・IF 適用の全許可と逆・PoC P4)",
        "deny_misread": "★ACL の deny=「拒否」ではなく「class に乗せない」→ "
                        "除外された発信元だけ class-default で無制限(PoC P3)",
        "exceed_transmit": "exceed-action transmit → 数えつつ転送="
                           "何も制限されない(PoC P6)",
        "conform_drop": "conform/exceed のアクション取り違え → 適合する"
                        "低レートのトラフィックまで drop=サービス断",
        "class_order": "広い一致の class が先に評価され、後続の遮断 class に"
                       "トラフィックが到達しない(制限どまり)",
        "cdefault_police": "明示の保護 class なしで class-default を police → "
                           "管理・ルーティングの punt が道連れに制限される",
        "transit_expect": "★構成は健全。CoPP は punt トラフィックのみ対象"
                          "(transit は 100% 素通し・カウンタ不変・PoC P2)",
    }[d["kind"]]
    world_note = {
        "w_block": "攻撃元の完全遮断+監視 ping 安定+transit 無影響 → "
                   "遮断 class を先頭に置く形が唯一適合",
        "w_limit": "発信元の名指し禁止+専用 class での制限+class-default "
                   "不変更 → 汎用 ICMP class の超過 drop が唯一適合",
        "w_protect": "保護対象の明示 class 化+その他は class-default で制限 → "
                     "protect class+class-default police が唯一適合",
        "w_monitor": "第1段階=計測のみ・破棄禁止 → conform/exceed とも "
                     "transmit が唯一適合",
    }[d["world"]]
    form_note = {
        "fix": "", "cause": "",
        "read": "(対象パケットの帰結をモデルから機械決定)",
        "select2": "(6択・正解ちょうど2=スロット極性の構成的保証)",
        "allthat": "★数非明示(all-that-apply)= 正解の数は設問に示さない。"
                   "正解集合= 分類→policer の有無からの機械決定",
    }[form]
    vague_note = ("\n- ★曖昧要件: 管理アクセスのプロトコルは未提示。盤面の "
                  "`line vty / transport input ssh` から SSH に一意補完する"
                  + ("(telnet 保護の錯乱肢は管理アクセスを保護しない)"
                     if form == "fix" else "")
                  if d.get("vague") else "")
    works = (f"(機能的に「直る候補」= {', '.join(d['_works'])})"
             if "_works" in d and form == "fix" else form_note)
    return f"""# 解答 {stamp}

## 正解

**{correct}**

## 仕込んだ状態

- 種別: `copp/{d['kind']}` — {kind_note}
- 要件世界: `{d['world']}` — {world_note}
- 出題形: {form}{works}{vague_note}
- policer 単位: {d['unit']}(★pps ポリサは counters の bytes 欄がパケット数に
  なる書式罠・PoC P5)
- 生成: `gen_paper_mcq.py --shape copp --seed {master_seed}` (sub-seed {subseed})

## 各選択肢の判定

{wrongs}

## 検証コマンドと期待される出力

- `show policy-map control-plane`: 各 class の `conformed/exceeded N packets` と
  actions 行。**構成に書いていない `bc 1500 bytes` / `burst 2 packets` は
  自動の既定値が show にだけ現れる**(PoC P0/P5)。
- 攻撃のトラフィックへの対処は、**DUT 側のカウンタの増分**で確認する
  (発信側の ping の成功率は、exceed transmit では 100% のまま=判定に使えない)。

## ★この分野の最重要知見(BL-125 PoC 実測・poc/copp/README.md)

**CoPP はルータ自身に宛てられた(punt)トラフィックのみを対象とする。**
通過(transit)のトラフィックは policer 稼働中でも 100% 素通し・カウンタ完全不変。
そして class 分類の ACL は意味が反転して見える: **permit=分類対象/deny=分類除外**
であり、deny は「拒否」ではない。参照 ACL が未定義の class は**どの punt にも
一致せず**(IF 適用の「全許可」と逆)、通信は困らないまま保護だけが黙って失効する。

## ENARSI ブループリント

- 3.0 Infrastructure Security — 3.3 Troubleshoot control plane policing (CoPP)
"""


# --------------------------------------------------------------------------
# shape=pref — 経路選好 OSPF 1.10.d × EIGRP 1.9.c (gen_paper_pref 流用・BL-127)
# ★紙面専用: 証拠は PoC 実測(poc/pref/README.md・IOL 17.15)の byte 写し。
#   勝者・搭載集合は決定リストの純関数モデル(ospfpref_model / eigrpfs_model)。
#   ユーザ判断(2026-08-16)= OSPF 系と EIGRP 系を **1 つの shape** に統合し、
#   kinds で系を分ける。
# --------------------------------------------------------------------------
def pick_draw_pref(qseed, kind, forms=None):
    for kk in range(400):
        s = qseed + kk * 149
        try:
            d = gpr.draw(random.Random(s), kind=kind)
        except ValueError:
            continue
        if forms and not (gpr.forms_for(d) & set(forms)):
            continue
        return s, d
    raise SystemExit(f"pref kind={kind} が成立する seed が見つかりません({qseed})")


def pref_evidence(d, rnd, form):
    """紙面に出すブロック群(state=状態の show / cfg=構成)。

    ★read 形では **RIB(show ip route)を出さない**(答えそのもの)。
      OSPF= LSA 断片+`show ip ospf border-routers`(ASBR/ABR までの内部コスト)、
      EIGRP= `show ip eigrp topology all-links`(variance 構成前)。
    """
    obs = d["obs"]
    if d["fam"] == "ospf":
        state = []
        if d["kind"] == "type_intra":
            state.append(f"```\n{obs}# show ip ospf database summary "
                         f"{d['pfx']}\n{gpr.ospf_db_summary(d)}\n```")
        else:
            state.append(f"```\n{obs}# show ip ospf database external "
                         f"{d['pfx']}\n{gpr.ospf_db_external(d)}\n```")
        state.append(f"```\n{obs}# show ip ospf border-routers\n"
                     f"{gpr.ospf_border_routers(d)}\n```")
        cfg = [f"```\n{obs}# show running-config | section router ospf\n"
               f"router ospf {d['proc']}\n router-id {d['obs_rid']}\n"
               + "".join(f" network {n['net'].replace('/24', '')} "
                         f"0.0.0.255 area 0\n" for n in d["nbrs"])
               + "```"]
        cfg.append("```\n" + f"{obs}# show running-config | section interface\n"
                   + "\n".join(f"interface {n['iface']}\n"
                               f" description === to {n['name']} ===\n"
                               f" ip address {n['nh'].rsplit('.', 1)[0]}.1 "
                               "255.255.255.0\n"
                               f" ip ospf cost {n['cost']}"
                               for n in d["nbrs"]) + "\n```")
        return state, cfg
    state = [f"```\n{obs}# show ip eigrp topology all-links\n"
             f"{gpr.eigrp_topology(d, all_links=True)}\n```"]
    cfg = [f"```\n{obs}# show running-config | section router eigrp\n"
           f"router eigrp {d['asn']}\n eigrp router-id {d['obs_rid']}\n"
           f" network {d['net']}.0.0 0.0.255.255\n no auto-summary\n```"]
    cfg.append("```\n" + f"{obs}# show running-config | section interface\n"
               + "\n".join(f"interface {p['iface']}\n"
                           f" description === to {p['name']} ===\n"
                           f" ip address {p['nh'].rsplit('.', 1)[0]}.1 "
                           "255.255.255.0\n"
                           f" delay {p['near']}"
                           for p in d["paths"]) + "\n```")
    return state, cfg


# ★要件世界= 制約の束(gpr.WORLD_RULES と 1 対 1 に対応させること。
#   文面と機械判定がずれると、fix の一意性の保証が嘘になる)。
PREF_WORLD_TXT = {
    "w_freeze_area": [
        "エリアの構成(どのネットワークが、どのエリアに属するか)は、"
        "変更されてはなりません。",
        "構成の変更は、1 箇所に限られなければなりません。"],
    "w_no_e1": [
        "外部の経路として再配送されるときの、メトリックの型(タイプ 1 または"
        "タイプ 2)は、変更されてはなりません。",
        "構成の変更は、1 箇所に限られなければなりません。"],
    "w_variance_cap": [
        "不等コストのロード・バランシングのために用いられる倍率は、"
        "示されている値を超えて拡大されてはなりません。",
        "構成の変更は、1 箇所に限られなければなりません。"],
    "w_single_touch": [
        "構成の変更は、1 箇所に限られなければなりません。",
        "現在の最良の経路のメトリックは、悪化させられてはなりません。"],
    "w_local_only": [
        "構成の変更は、1 箇所に限られなければなりません。",
        "構成の変更は、対象のルータ自身においてのみ、実施されなければ"
        "なりません(他のデバイスの構成は、変更されてはなりません)。",
        "現在の最良の経路のメトリックは、悪化させられてはなりません。"],
    "w_target_only": [
        "構成の変更は、1 箇所に限られなければなりません。",
        "現在選好されているところの経路の側の構成(その経路を広告している"
        "ルータ、および、その経路に向かうインタフェース)は、変更されては"
        "なりません。"],
}


def pref_requirements(d, rnd, form):
    core = [
        f"{d['obs']} における {d['pfx_len']} への転送のパスは、"
        "運用の設計の意図と一致していなければなりません。",
        "既存の隣接関係(アジャセンシー)は、維持されなければなりません。",
    ]
    core += PREF_WORLD_TXT[d["world"]]
    # ★「対象外であるところのデバイスの変更は不可」のダミーは、w_local_only
    #   と同じことを言ってしまい、他の世界では一意性を壊す(remote 候補を
    #   機械判定の外で禁止してしまう)ので、この shape では使わない。
    core += rnd.sample([x for x in REQ_DECOYS
                        if "対象外であるところのデバイス" not in x], 1)
    rnd.shuffle(core)
    return finalize_reqs(core, rnd)


PREF_INTRO_OSPF = (
    "拠点のルータ {obs} は、複数の隣接するルータを経由して、"
    "{pfx} への経路を学習しています。ネットワークは単一の OSPF の"
    "ドメインとして運用されており、そして、{obs} は当該のプレフィックスを"
    "複数の経路によって受け取っています。")
PREF_INTRO_EIGRP = (
    "拠点のルータ {obs} は、複数の隣接するルータを経由して、"
    "{pfx} への経路を学習しています。ネットワークは単一の EIGRP の"
    "オートノマス・システム({asn})として運用されており、そして、"
    "冗長なパスの活用が検討されています。")


def mermaid_pref(d):
    L = ["```mermaid", f"graph {d.get('_mmdir', 'LR')}",
         f'  OBS["{d["obs"]}<br/>観測点"]']
    nodes = (d["nbrs"] if d["fam"] == "ospf" else d["paths"])
    for i, n in enumerate(nodes):
        L.append(f'  N{i}["{n["name"]}"]')
    L.append(f'  DST(["{d["pfx_len"]}"])')
    for i, n in enumerate(nodes):
        L.append(f"  OBS --- N{i}")
        L.append(f"  N{i} --- DST")
    L.append("```")
    return "\n".join(L)


def topo_links_pref(d):
    """★type_intra はエリア内のコストの内訳を、ここだけが持つ(証拠の一部)。"""
    L = ["| 対象 | 内容 |", "|------|------|"]
    if d["fam"] == "ospf":
        for n in d["nbrs"]:
            L.append(f"| {d['obs']} ⇔ {n['name']} | {n['iface']}・{n['net']}"
                     f"（{d['obs']} 側の OSPF のコスト = {n['cost']}） |")
        if d["kind"] == "type_intra":
            adv = [p for p in d["paths"] if p["kind"] == "intra"][0]
            L.append(f"| {adv['nbr']['name']} における {d['pfx_len']} | "
                     f"当該のプレフィックスを持つインタフェースは、エリア 0 に"
                     f"属し、その OSPF のコストは {d['stub_cost']} |")
            L.append(f"| {d['abr']['name']} | エリア 0 と エリア {d['area']} の"
                     "境界のルータ（ABR）。エリア "
                     f"{d['area']} 側にも、同一のプレフィックスが存在する |")
        else:
            for p in d["paths"]:
                L.append(f"| {p['nbr']['name']} | 外部の経路を再配送している"
                         "ルータ（ASBR） |")
    else:
        for p in d["paths"]:
            L.append(f"| {d['obs']} ⇔ {p['name']} | {p['iface']}・"
                     f"{p['nh'].rsplit('.', 1)[0]}.0/24"
                     f"（{d['obs']} 側の delay = {p['near']}） |")
        L.append(f"| 宛先 | {d['pfx_len']}（すべての隣接から到達可能） |")
    return "\n".join(L)


def question_md_pref(d, blocks, choices, stamp, form="read", reqs=None,
                     style="prose"):
    state_blocks, cfg_blocks = blocks
    if reqs is None:
        reqs = pref_requirements(d, random.Random(0), form)
    q = {"read": gpr.read_question, "why": gpr.why_question,
         "fix": gpr.fix_question, "cause": gpr.cause_question,
         "allthat": gpr.allthat_question}[form](d)
    opts = render_options(choices, "prose")
    intro = (PREF_INTRO_OSPF if d["fam"] == "ospf" else PREF_INTRO_EIGRP)
    intro = intro.format(obs=d["obs"], pfx=d["pfx_len"], asn=d.get("asn"))
    sympt = ("経路の選好に関する挙動のレビューが、実施されています。")
    topo = mermaid_pref(d) + "\n\n" + topo_links_pref(d)
    return f"""# 問題 {stamp} : 経路の選好の分析

{FIXED_NOTE}

## トポロジ

{terse_jp(intro)}

{topo}

## 要件

{chr(10).join(reqs)}

## 現在の状態

{terse_jp(sympt)}

{chr(10).join(state_blocks)}

## 設定抜粋

{chr(10).join(cfg_blocks)}

## 設問

{q}

## 選択肢

{opts}
"""


PREF_KIND_NOTE = {
    "type_intra": "★エリア内 > エリア間の型優先。**コストの大小より先に型が"
                  "効く**(PoC 実測: コスト 510 の intra が コスト 21 の "
                  "inter に勝つ)",
    "type_e1e2": "★E1 > E2 の型優先。E2 の表示メトリックが小さくても覆らない"
                 "(PoC 実測: E1 累積 110 が E2 10 に勝つ)",
    "e2_fwd": "E2 同値 → forward metric(ASBR までの内部コスト)の第2段"
              "(PoC 実測: 10 vs 100 で決着・detail に `forward metric` 句)",
    "e1_accum": "E1 のメトリックは 外部メトリック + ASBR までの内部コスト"
                "(PoC 実測: 内部 10→60 で 110→160)",
    "fc_strict": "★★FC は厳密不等号。**RD == サクセサの FD は不成立**"
                 "(PoC 実測: variance 4 でも載らず、FD がより大きい FS の"
                 "ほうが載る)",
    "fs_allthat": "FS の定義(サクセサを除き FC を満たすもの)の列挙",
    "variance_bound": "FS でも FD が variance × サクセサの FD を超えると"
                      "載らない(PoC 実測: 倍率 2 で不可・3 で可)",
    "variance_nonfc": "★FC 不成立の経路は、倍率をいくら上げても載らない",
}
PREF_WORLD_NOTE = {
    "w_freeze_area": "エリア構成の凍結+1箇所 → エリア移動による是正を殺す",
    "w_no_e1": "メトリック型の変更禁止+1箇所 → metric-type 化の是正を殺す",
    "w_variance_cap": "倍率を上げない+1箇所 → 倍率で解く手を殺し、"
                      "FC/範囲を作る側へ寄せる",
    "w_single_touch": "1箇所+最良経路を悪化させない → 2箇所解と"
                      "「サクセサを悪化させて条件を作る」解を殺す",
    "w_local_only": "1箇所+観測点のみ+悪化させない → 隣接側の変更を殺す",
    "w_target_only": "1箇所+現在の勝者側は触らない → 「勝っている側を"
                     "劣化させる」解を殺す",
}


def answer_md_pref(d, choices, stamp, master_seed, subseed, form):
    form_note = {
        "fix": (f"(機能的に「目的を達成する候補」= {', '.join(d.get('_fix_works', []))}"
                f" / 要件に適合するのは `{d.get('_fix_correct')}` のみ)"),
        "allthat": "(★数非明示(all-that-apply)= 正解の数は設問に示さない。"
                   "正解集合= FC(RD < サクセサの FD)の整数比較で機械決定)",
        "read": "(搭載される集合をモデルから機械決定)",
        "why": "(決め手の段/搭載されない唯一の理由をモデルから機械決定)",
        "cause": "",
    }.get(form, "")
    vague_note = ("\n- ★曖昧要件: 対象の経路を名指ししない。"
                  + ("盤面で唯一「より小さい外部メトリックが広告されている側」"
                     "として一意に補完する" if d["fam"] == "ospf" else
                     "盤面で唯一「搭載されていない冗長なパス」として一意に補完する")
                  if d.get("vague") else "")
    letters = [chr(65 + i) for i in range(len(choices))]
    correct = "・".join(l for l, c in zip(letters, choices) if c[1])
    wrongs = "\n".join(f"- **{l}**: {'(正解)' if c[1] else c[2]}"
                       for l, c in zip(letters, choices))
    if d["fam"] == "ospf":
        detail = "\n".join(
            f"- {p['nbr']['name']}({p['nh'] if 'nh' in p else p['nbr']['nh']})"
            f"経由: 型={opm_type_ja(p['kind'])} / 実効メトリック="
            f"{gpr.opm.metric_eff(p)}"
            + (f"(外部 {p['ext']} + 内部 {p['fwd']})"
               if p["kind"] in ("e1", "n1") else
               f"(外部 {p['ext']} 固定・forward metric {p['fwd']})"
               if p["kind"] in ("e2", "n2") else "")
            for p in d["paths"])
        model = (f"- 決め手の段: `{d['_step']}` — "
                 f"{gpr.opm.STEP_JA[d['_step']]}\n- 勝者: {d['_winner']}")
        verify = (f"`show ip route {d['pfx']}` の detail 1 行目で型を読む"
                  "(`type intra area` / `type inter area` / `type extern 1` / "
                  "`type extern 2, forward metric N`)。"
                  "★**forward metric の句は外部タイプ 2 にしか現れない**。")
    else:
        detail = "\n".join(
            f"- {p['name']}({p['nh']})経由: RD={p['rd']} / FD="
            f"{gpr.efs.fd(p)} / 位置づけ="
            f"{gpr.efs.ROLE_JA[d['_roles'][p['key']]]}"
            for p in sorted(d["paths"], key=gpr.efs.fd))
        model = (f"- サクセサの FD = {gpr.efs.fd_succ(d['paths'])} / "
                 f"variance {d['variance']} の範囲 = "
                 f"{d['variance'] * gpr.efs.fd_succ(d['paths'])}\n"
                 f"- 搭載される経路: {len(d['_installed'])} 本")
        verify = (f"`show ip eigrp topology all-links` の via 行は **(FD/RD)** "
                  "の順。`show ip eigrp topology` は**サクセサと FS しか"
                  "出さない**(FC 不成立の経路は all-links にしか出ない)。"
                  "variance を入れると `N successors` の N が搭載本数に変わる。")
    return f"""# 解答 {stamp}

## 正解

**{correct}**

## 仕込んだ状態

- 種別: `pref/{d['kind']}` — {PREF_KIND_NOTE[d['kind']]}
- 要件世界: `{d['world']}` — {PREF_WORLD_NOTE[d['world']]}
- 出題形: {form}{form_note}{vague_note}
- 生成: `gen_paper_mcq.py --shape pref --seed {master_seed}` (sub-seed {subseed})

## 盤面の内訳

{detail}

{model}

## 各選択肢の判定

{wrongs}

## 検証コマンドと期待される出力

- {verify}

## ★この分野の最重要知見(BL-127 PoC 実測・poc/pref/README.md)

**OSPF の選好は「型が先・メトリックは後」**。コストが小さいエリア間の経路は、
コストが大きいエリア内の経路に勝てない。外部の経路では、タイプ 1 が
タイプ 2 に先行し、タイプ 1 のメトリックだけが ASBR までの内部のコストを累積する。

**EIGRP のフィージビリティの条件は厳密な不等号**であり、RD が現在のサクセサの
FD と**等しい**経路は、フィージブル・サクセサにならない。実測では、
その経路(FD 460800)が variance 4 でも搭載されず、**FD がより大きい**
フィージブル・サクセサ(FD 486400)のほうが搭載された。
variance は、FC を満たす経路の中から倍率の範囲に収まるものを乗せる機構であって、
FC を満たさない経路を乗せる機構ではない。

## ENARSI ブループリント

- 1.0 Layer 3 Technologies — 1.10.d OSPF のパスの選好 /
  1.9.c EIGRP の FD・FS・variance
"""


def opm_type_ja(kind):
    return gpr.opm.TYPE_JA[kind]


# --------------------------------------------------------------------------
# 展開・収集・撤収
# --------------------------------------------------------------------------
def sh(repo, args, **kw):
    print(f"  $ {' '.join(args)}", flush=True)
    return subprocess.run(args, cwd=repo, check=True, **kw)


def collect(repo, prob_id, checks, tag):
    """paper_collect.yml で show を収集し {(node, command): stdout} を返す。"""
    gen = f"{repo}/topologies/_generated/{prob_id}"
    os.makedirs(gen, exist_ok=True)
    cf, of = f"{gen}/paper_{tag}.json", f"{gen}/paper_{tag}_out.json"
    with open(cf, "w", encoding="utf-8") as fh:
        json.dump(checks, fh, ensure_ascii=False)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as vf:
        vf.write("CCNP\n")
        vpath = vf.name
    try:
        with open(f"{gen}/paper_collect.log", "a", encoding="utf-8") as lg:
            sh(repo, [f"{repo}/.venv/bin/ansible-playbook",
                      f"{repo}/playbooks/paper_collect.yml",
                      "-e", f"problem={prob_id}", "-e", f"checks_file={cf}",
                      "-e", f"out_file={of}", "--vault-password-file", vpath],
               stdout=lg, stderr=subprocess.STDOUT)
    finally:
        os.unlink(vpath)
    out = json.load(open(of, encoding="utf-8"))
    return {(c["node"], c["command"]): c.get("stdout", "") for c in out}


def _bad(text):
    return (not text.strip() or "console connect error" in text
            or "console execute error" in text or "not in testbed" in text)


def deploy_and_collect(repo, prob_id, d, plan, boot_wait, settle, tries=8,
                       nodes=None):
    """provision → ブート待ち → 収束待ち → 本収集。teardown は呼び元 finally で。
    nodes: 生存確認をかけるノード名の明示指定(shape=mploop のように d が
    roles/m を持たない盤面用)。省略時は d["roles"]/d["m"] から導く。"""
    sh(repo, [f"{repo}/scripts/lab.sh", "provision", prob_id])
    print(f"  boot 待ち {boot_wait}s ...", flush=True)
    time.sleep(boot_wait)
    node_names = nodes if nodes else [d["m"][r] for r in d["roles"]]
    probe = [{"node": n, "command": "show ip protocols | include Routing Protocol"}
             for n in node_names]
    for t in range(tries):
        got = collect(repo, prob_id, probe, f"probe{t}")
        bad = [n for (n, _), v in got.items() if _bad(v)]
        if not bad:
            break
        print(f"  未応答 {bad} → 45s 後に再試行 ({t + 1}/{tries})", flush=True)
        time.sleep(45)
    else:
        raise RuntimeError(f"ブート待ちタイムアウト: {prob_id}")
    print(f"  収束待ち {settle}s ...", flush=True)
    time.sleep(settle)
    got = collect(repo, prob_id, plan["checks"], "final")
    optional = {(c["node"], c["command"]) for c in plan["checks"] if c.get("optional")}
    bad = [(n, c) for (n, c), v in got.items() if _bad(v) and (n, c) not in optional]
    if bad:
        raise RuntimeError(f"収集失敗: {bad}")
    return got


def teardown(repo, prob_id):
    """CML ラボと作業コピーを必ず破棄する(問題パックの削除は呼び元が最後に行う)。"""
    subprocess.run([f"{repo}/scripts/lab.sh", "teardown", prob_id], cwd=repo,
                   check=False)


# --------------------------------------------------------------------------
# 出題ファイル命名・漏えいリント
# --------------------------------------------------------------------------
def rebalance_position(repo, choices):
    """正解記号の3連続を防ぐ(直近2問の answers/ から正解記号を読み、同記号が続くなら
    選択肢を1つ回転)。分布はほぼ一様のまま「迷ったらC」的なメタ読みだけ潰す。"""
    if not choices:
        return choices
    files = sorted(glob.glob(f"{repo}/answers/*.md"))[-2:]
    recent = []
    for fp in files:
        # ★複数正解(`**B・C**`)も拾えるようにする。拾えないと直近2問の窓が
        #   欠けて 3 連続防止が効かなくなる(監査指摘)。判定には先頭の記号を使う。
        # ★記号は A〜J まで(BL-099 で 7択超に対応済み)。ここだけ A〜H のままだと
        #   選択肢が8を超える形(拡張の select= 9択)で IndexError になる。
        mt = re.search(r"## 正解\n\n\*\*([A-J])(?:[・,、] ?[A-J])*\*\*",
                       open(fp, encoding="utf-8").read())
        if mt:
            recent.append(mt.group(1))
    hits = [i for i, c in enumerate(choices) if c[1]]
    if len(hits) != 1:
        return choices          # ★複数正解の形(authread)では回転しない
    if hits[0] >= 26:
        return choices          # 記号が尽きる形では回転しない(安全側)
    cur = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"[hits[0]]
    if len(recent) == 2 and recent[0] == recent[1] == cur:
        return choices[1:] + choices[:1]
    return choices


def next_stamp(repo, date):
    used = [int(mt.group(1)) for p in glob.glob(f"{repo}/questions/{date}-*.md")
            if (mt := re.search(rf"{date}-(\d{{3}})\.md$", p))]
    return f"{date}-{(max(used) + 1) if used else 1:03d}"


def leak_lint(text, tokens):
    hits = [t for t in tokens if t in text]
    if hits:
        raise RuntimeError(f"問題側に漏えいの疑い: {hits}")


def recent_kind_dates(repo, shape, days):
    """★BL-136: answers/ の `種別: \\`shape/kind\\`` 行から、当該 shape の
    kind ごとの最終出題日(YYYYMMDD)を集める(直近 days 日ぶんのみ)。

    紙面にはラボの「同一90日・ファミリ21日」に相当する反復回避が無く、
    変種3つの bgpdbg で ebgp_multihop が4連続した(2026-08-22 ユーザ指摘)。"""
    import datetime as _dt
    import glob as _glob
    today = _dt.date.today()
    floor = (today - _dt.timedelta(days=days)).strftime("%Y%m%d")
    ceil = today.strftime("%Y%m%d")
    last = {}
    pat = re.compile(r"種別:\s*`?" + re.escape(shape) + r"/([a-z0-9_]+)")
    # ★chain の答案は歴史的に `種別: \`missing\`` と素の kind 名(quota 互換の
    #   ため書式は変えない)。shape=chain のときだけ bare 形式も拾う。
    bare = (re.compile(r"種別:\s*`?(missing|no_seed|filter|wrong_id)`")
            if shape == "chain" else None)
    for path in _glob.glob(os.path.join(repo, "answers", "*.md")):
        stamp = os.path.basename(path)[:8]
        # ★未来日付は除外(20261229-* は BL-103 の検証アーティファクト)
        if not (stamp.isdigit() and floor <= stamp <= ceil):
            continue
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            continue
        m = pat.search(text) or (bare.search(text) if bare else None)
        if m:
            k = m.group(1)
            last[k] = max(last.get(k, ""), stamp)
    return last


# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=".")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--avoid-recent-days", type=int, default=0,
                    help="★BL-136: answers/ の種別履歴を見て、直近 N 日に出た "
                         "kind を抽選順の後ろへ回す(0=無効・既定。mixed は対象外)")
    ap.add_argument("--date", default=None, help="YYYYMMDD(既定=今日)")
    ap.add_argument("--shape",
                    choices=["chain", "ring", "pbr", "urpf", "bgpdbg", "mploop",
                             "riploop", "leakmap", "ospfv3pl", "v6redist",
                             "aaa", "acl", "aclv6", "bgpbest", "copp", "pref",
                             "ospfbgp", "mpls", "svc", "fhs", "ospfdbg", "dhcp6", "dmvpn", "eigrpkb", "bgppol", "rtbasic", "cloze", "stp", "fhrp", "spvpn", "spcore", "spmig", "speed", "mixed"],
                    default="chain",
                    help="chain=再配送欠落/誤設定系(既定) / ring=再配送リングの定常ループ(難5)"
                         " / riploop=RIP⇄OSPF 対策が効いていない型(BL-116)"
                         " / pbr=PBR×ワイルドカードACL(BL-081)"
                         " / urpf=uRPF×ACL(BL-084・紙面専用)"
                         " / bgpdbg=BGP debug読解(BL-085→BL-124 選択式化。"
                         "記述式は --forms essay)"
                         " / mploop=多点相互再配送の同AD・メトリック差ループ(難5)"
                         " / leakmap=EIGRP集約×リーク手段選択(BL-095・紙面専用)"
                         " / ospfv3pl=OSPFv3エリア間prefix-list(BL-097・紙面専用)"
                         " / v6redist=OSPFv3⇄EIGRPv6相互再配送の手段選択"
                         "(BL-098・紙面専用)"
                         " / bgpbest=BGPベストパス読解(BL-112・紙面専用)"
                         " / copp=CoPP 分類→police(BL-125・紙面専用・"
                         "5形= fix/cause/read/select2/allthat)"
                         " / pref=経路選好 OSPF 1.10.d×EIGRP 1.9.c"
                         "(BL-127・紙面専用・P1= read/why)"
                         " / ospfbgp=OSPF→BGP 再配送の範囲(match オプション)"
                         "(BL-163・紙面専用・fix/cause/read)"
                         " / mpls=MPLS L3VPN の知識と VRF 構成の読解(BL-169・"
                         "紙面専用・select/select2/allthat/match/fix/cause/read)"
                         " / svc=Services 即答形(SNMP/SSH/syslog/NTP/archive/"
                         "CEF/ファイル転送/DNAC・BL-170・紙面専用・"
                         "select/select2/allthat/match/read/fix/cause)"
                         " / fhs=IPv6 First-Hop Security(BL-146 紙面・紙面専用・"
                         "term/pick=瞬発 select/select2/allthat/match・policy=思考 read/cause/fix)"
                         " / ospfdbg=OSPF 隣接 debug 読解(BL-177・紙面専用・12 故障種×read/cause/fix＋which=瞬発)"
                         " / dhcp6=DHCPv6/SLAAC モード(BL-178・紙面専用・mode=瞬発 select/select2/read・trouble=思考 cause/fix/read)"
                         " / dmvpn=DMVPN 構文(実機 ?)・キーワードの意味・フェーズ判定(BL-179・紙面専用)"
                         " / eigrpkb=EIGRP named-mode のモード対応(瞬発)・auto-summary 境界(思考)(BL-180・紙面専用)"
                         " / bgppol=BGP out ポリシー(暗黙 deny/非トランジット DL)(BL-182・紙面専用・思考)"
                         " / rtbasic=経路選択の基礎(floating static の閾値世界/AD で勝つ経路/EIGRP topology→RIB)(BL-184・紙面専用・思考)"
                         " / speed=瞬発力枠(svc 型ファミリの即答 kind を問題ごとに抽選)"
                         " / mixed=問題ごとに形・種別を抽選(ごちゃまぜ)")
    ap.add_argument("--forms", default="",
                    help="出題形を絞る(カンマ区切り)。shape=acl: select,read,"
                         "cause,counter,patch,fix,evidence,logread,compare / "
                         "shape=aclv6: select,read,cause,counter / "
                         "shape=bgpbest: read,why,fix,cause / "
                         "shape=bgpdbg: dbgconf,select2,fix,read,essay / "
                         "shape=copp: fix,cause,read,select2,allthat / "
                         "shape=pref: read,why / "
                         "shape=mpls: select,select2,allthat,match,fix,cause,read / "
                         "shape=svc: select,select2,allthat,match,read,fix,cause。"
                         "指定した形が成立する盤面を seed 探索で選ぶ。"
                         "他の shape では無視される。")
    ap.add_argument("--worlds", default="",
                    help="要件世界を絞る(カンマ区切り・shape=acl/aclv6 のみ)。"
                         "acl の filter= one_line,exact_no_deny,exact_min,"
                         "wc_even,wc_odd,wc_split,wc_block / "
                         "apply 形= src_customer,src_server,deny_to_mgmt / "
                         "routefilter= prefixlen_no_rm,prefixlen_via_rm,"
                         "by_neighbor,keep_others / "
                         "bgpbest= one_router,whole_as,return_med,"
                         "return_prepend,respect_med,igp_frozen,bgp_frozen。"
                         "指定した世界を持つ故障種だけに絞り込む。")
    ap.add_argument("--exclude-kinds", default="",
                    help="speed 枠で引かない種別(カンマ区切りの shape/kind。gen_pack が思考系で出した kind を渡す・BL-185)")
    ap.add_argument("--only-kinds", default="",
                    help="この種別だけを引く(カンマ区切りの shape/kind グロブ。`cloze/t_*`・`acl/*` 等。"
                         "gen_pack --profile が units.yml から渡す・BL-213)。mixed/speed/cloze/単一 shape のどれでも効く")
    ap.add_argument("--kinds", default=None,
                    help=f"カンマ区切りで種別を明示(chain: {','.join(KINDS)} / "
                         f"ring: {','.join(RING_KINDS)}。既定=seedシャッフル巡回)")
    ap.add_argument("--hard", action="store_true",
                    help="chain 用高難度: K=3固定＋BRの show ip protocols を出さない")
    ap.add_argument("--exam", action="store_true",
                    help="実試験風: 症状を拠点語彙で記述(拠点オーバーレイ)＋証拠ダイエット"
                         "(targeted show 廃止・full 経路表と config のみ)")
    ap.add_argument("--no-lab", action="store_true",
                    help="CML に触れず文面のみ生成(show は PLACEHOLDER)")
    ap.add_argument("--keep-pack", action="store_true")
    ap.add_argument("--boot-wait", type=int, default=100)
    ap.add_argument("--settle", type=int, default=60)
    ap.add_argument("--style", choices=["v1", "v2", "mix"], default="mix",
                    help="問題文の文体(BL-207): v1=従来の Cisco 語 / v2=Cisco 語 v2"
                         "(構文で読みにくく・情報最小・長い一文) / mix=問題ごとに抽選(既定)")
    a = ap.parse_args()
    global STYLE_MODE
    STYLE_MODE = a.style
    repo = os.path.abspath(a.repo)
    date = a.date or datetime.date.today().strftime("%Y%m%d")
    os.makedirs(f"{repo}/questions", exist_ok=True)
    os.makedirs(f"{repo}/answers", exist_ok=True)

    # 既定は種別の巡回順も seed で混ぜる(--count 1 でも型が割れないように)。
    # qseeds の再現性を保つため base とは別の rng を使う。
    if a.shape in ("mixed", "speed"):
        kinds = None   # 問題ごとに shape/種別を抽選(--kinds は無視)
    else:
        pool = {"ring": RING_KINDS, "pbr": gpp.PBR_KINDS,
                "urpf": gpu.URPF_KINDS, "mploop": MPLOOP_KINDS,
                "riploop": RIPLOOP_KINDS,
                "bgpdbg": gpb.VARIANTS, "leakmap": gpk.KINDS,
                "ospfv3pl": gpo.KINDS, "v6redist": gpv.KINDS,
                "aaa": gpa.KINDS, "acl": gpl.KINDS,
                "aclv6": gp6.KINDS, "bgpbest": gbb.KINDS,
                "copp": gpc.KINDS, "pref": gpr.KINDS,
                "ospfbgp": gob.KINDS, "mpls": gpm.KINDS,
                **{k: m.KINDS for k, m in KB_FAMILIES.items()}}.get(a.shape, KINDS)
        kinds = (a.kinds.split(",") if a.kinds
                 else random.Random(a.seed ^ 0x5EED).sample(pool, len(pool)))
        if not set(kinds) <= set(pool):
            raise SystemExit(f"--kinds({a.shape}) は {pool} から選ぶこと: {kinds}")
        # ★BL-136: 履歴参照の反復回避(オプトイン)。直近に出た kind ほど後ろへ
        #   並べ替える(kind は kinds[i % len] で先頭から使われるため、count=1 なら
        #   「最も長く出ていない kind」が選ばれる)。未出は最前・同日内は
        #   シャッフル順を保持(sort は安定)。既定 0=無効なので同 seed 再現性は
        #   既定挙動では不変(gen_pack がフラグを渡した時だけ効く)。
        if a.avoid_recent_days and not a.kinds:
            last = recent_kind_dates(a.repo, a.shape, a.avoid_recent_days)
            kinds.sort(key=lambda k: last.get(k, ""))
            if last:
                print(f"[i] 反復回避: 直近{a.avoid_recent_days}日の既出 "
                      f"{sorted(last)} を後回し → 先頭 {kinds[0]}", flush=True)
    want_forms = [x.strip() for x in a.forms.split(",") if x.strip()]
    want_worlds = [x.strip() for x in a.worlds.split(",") if x.strip()]
    if want_forms and a.shape not in ("acl", "aclv6", "bgpbest", "bgpdbg",
                                      "copp", "pref", "mpls", *KB_FAMILIES,
                                      "mixed", "speed"):
        print(f"[!] --forms は shape={a.shape} では無視されます", flush=True)
    if want_worlds and a.shape not in ("acl", "aclv6", "bgpbest", "mpls", "mixed"):
        print(f"[!] --worlds は shape={a.shape} では無視されます", flush=True)
    # ★--worlds 指定時は**故障種のプールも絞る**(--forms と同じ理由=
    #   その世界を持たない種を先に引くと詰む)。
    if want_worlds and kinds is not None and a.shape in ("acl", "aclv6",
                                                         "bgpbest", "mpls"):
        mod = {"acl": gpl, "aclv6": gp6, "bgpbest": gbb, "mpls": gpm}[a.shape]
        keep = [k for k in kinds if set(want_worlds) & set(mod.worlds_for(k))]
        if not keep:
            raise SystemExit(
                f"--worlds {a.worlds} を持つ故障種がありません。利用可能= "
                + ", ".join(sorted({w for k in kinds
                                    for w in mod.worlds_for(k)})))
        if len(keep) < len(kinds):
            print(f"[i] --worlds により故障種を {len(keep)}/{len(kinds)} に限定",
                  flush=True)
        kinds = keep
    # ★--forms 指定時は**故障種のプールも絞る**。形は種ごとに取り得るものが
    #   違うので(例: compare は dense_list だけ・fix は routefilter だけ)、
    #   種を先に決めてから形を探すと「その形を持たない種」で詰む。
    if want_forms and kinds is not None and a.shape in ("acl", "aclv6",
                                                        "bgpbest", "bgpdbg",
                                                        "copp", "pref", "mpls",
                                                        *KB_FAMILIES):
        mod = {"acl": gpl, "aclv6": gp6, "bgpbest": gbb,
               "bgpdbg": gpb, "copp": gpc, "pref": gpr, "mpls": gpm,
               **KB_FAMILIES}[a.shape]
        keep = [k for k in kinds if set(want_forms) & mod.kind_forms(k)]
        if not keep:
            raise SystemExit(
                f"--forms {a.forms} を出せる故障種がありません。"
                f"利用可能= " + ", ".join(
                    sorted({f for k in kinds for f in mod.kind_forms(k)})))
        dropped = [k for k in kinds if k not in keep]
        if dropped:
            print(f"[i] --forms により故障種を {len(keep)}/{len(kinds)} に限定"
                  f"(除外: {len(dropped)}種)", flush=True)
        kinds = keep
    exclude_kinds = {x.strip() for x in (getattr(a, "exclude_kinds", "") or "").split(",") if x.strip()}
    # ★BL-213: --only-kinds(shape/kind グロブ)。単一 shape の kinds はここで絞り、mixed/speed は抽選後に検査する
    import fnmatch as _fnm
    only_kinds = [x.strip() for x in (getattr(a, "only_kinds", "") or "").split(",") if x.strip()]

    def _allowed(shape_, kind_):
        if not only_kinds:
            return True
        key = f"{shape_}/{kind_}"
        return any(_fnm.fnmatchcase(key, g) for g in only_kinds)
    if only_kinds and kinds is not None:
        keep = [k for k in kinds if _allowed(a.shape, k)]
        if not keep:
            raise SystemExit(f"--only-kinds {a.only_kinds} に合う種別が shape={a.shape} にありません")
        if len(keep) < len(kinds):
            print(f"[i] --only-kinds により種別を {len(keep)}/{len(kinds)} に限定", flush=True)
        kinds = keep
    base = random.Random(a.seed)
    # ★BL-205(2026-09-20): 予備の qseed を後ろに足す。--exclude-kinds で弾かれた
    #   設問は捨てて次の qseed へ進むため、予備が無いと要求数に届かない。
    #   先頭 count 個の値は従来と同一なので、除外指定が無い場合の再現性は変わらない。
    qseeds = [base.randint(10**6, 10**7 - 1)
              for _ in range(a.count + (16 if exclude_kinds else 0) + (200 if only_kinds else 0))]
    # ★BL-216(2026-09-22): mixed で許可された種別が svc 型ファミリの思考系 kind だけのとき
    #   (例 `--only-kinds stp/*`)は、4% の kbthink 枠を当てに待つと 0 問になるので、許可された
    #   (shape, kind) から直接引く。通常の紙面 shape も許可に含まれる場合の抽選は従来どおり。
    kb_think_pool = []
    if a.shape == "mixed" and only_kinds:
        kb_think_pool = [(sh, k) for sh, m in sorted(KB_FAMILIES.items())
                         for k in (getattr(m, "THINK_KINDS", None) or []) if _allowed(sh, k)]
        _plain = ["ring", "riploop", "pbr", "urpf", "mploop", "leakmap", "ospfv3pl", "v6redist", "aaa", "acl",
                  "aclv6", "bgpbest", "bgpdbg", "copp", "pref", "ospfbgp", "mpls", "chain"]
        if any(_fnm.fnmatchcase(f"{sh}/x", g.split("/")[0] + "/x") for sh in _plain for g in only_kinds):
            kb_think_pool = []
    results = []
    seen_q = set()          # ★BL-185: 同一設問の重複排除(speed 枠)
    speed_used = set()      # ★BL-185 二次是正: speed 枠は同じ (shape, kind) を 1 実行で 2 度引かない
    think_used = set()      # ★BL-261(2026-11-07): 許可された思考系 kind から直接引くときも、1 実行の中で同じ kind を続けて引かない
    for i, qseed in enumerate(qseeds):
        if len(results) >= a.count:
            break
        speed_forms = None
        if a.shape == "mixed":
            roll = random.Random(qseed ^ 0xC0FE)
            r = roll.random()
            # ★配分(2026-08-16 CoPP 合流 BL-125 で再調整)= 概ね 5〜8%。
            #   copp の 7% は pbr/urpf/mploop/leakmap/ospfv3pl/v6redist/aaa から
            #   1% ずつ捻出(Security 20% の空白解消= BL-100 優先題材④。
            #   再配送系は飽和= BL-111 に整合)。
            #   経緯= bgpdbg 5%(BL-124)は pbr/urpf/leakmap/ospfv3pl/chain から・
            #   bgpbest の枠(2026-08-12)は再配送系を薄めて捻出・
            #   riploop(BL-116)の枠は ring を割って捻出。
            #   ★pref の 5%(BL-127・2026-08-16)は pbr/urpf/leakmap/
            #   ospfv3pl/bgpbest から 1% ずつ捻出した**暫定枠**。
            #   ★ospfbgp の 3%(BL-163・2026-09-12)は chain の枠(5%)を割って捻出
            #   (chain は実機展開を伴い重い・ospfbgp は紙面専用で軽い)。
            #   全体の再配分はユーザ判断により後日まとめて行う。
            #   ★mpls の 5%(BL-169・2026-09-13)は pbr/urpf/leakmap/ospfv3pl/
            #   v6redist から 1% ずつ捻出した**暫定枠**(2.0 VPN の紙面空白解消)。
            #   ★svc(BL-170)は mixed に入れない(2026-09-13 ユーザ指示)。
            #   即答形は gen_pack の**瞬発力枠**(--speed・既定15問・BL-186)で別枠に出すため、
            #   mixed に混ぜると「思考系 N 問」の枠が即答形で埋まってしまう。
            #   ★kbthink の 4%(BL-176・2026-09-18)は pbr/urpf/leakmap/ospfv3pl から
            #   1% ずつ捻出した**暫定枠**= svc 型ファミリの思考系 kind(THINK_KINDS:
            #   fhs.policy など)を family 均等→kind 均等で抽選する。svc は入れない。
            shape_i = ("ring" if r < 0.06 else "riploop" if r < 0.11
                       else "pbr" if r < 0.16
                       else "urpf" if r < 0.21 else "mploop" if r < 0.28
                       else "leakmap" if r < 0.33 else "ospfv3pl" if r < 0.38
                       else "v6redist" if r < 0.44
                       else "aaa" if r < 0.51
                       else "acl" if r < 0.57
                       else "aclv6" if r < 0.62
                       else "bgpbest" if r < 0.69
                       else "bgpdbg" if r < 0.74
                       else "copp" if r < 0.81
                       else "pref" if r < 0.86
                       else "ospfbgp" if r < 0.89
                       else "mpls" if r < 0.94
                       else "kbthink" if r < 0.98 else "chain")
            if kb_think_pool:
                shape_i = "kbthink_direct"
            if shape_i == "kbthink_direct":
                _fresh = [x for x in kb_think_pool if x not in think_used] or kb_think_pool
                if not [x for x in kb_think_pool if x not in think_used]:
                    think_used.clear()
                shape_i, kind = roll.choice(_fresh)
                think_used.add((shape_i, kind))
            elif shape_i == "kbthink":
                fams = sorted(sh for sh, m in KB_FAMILIES.items()
                              if getattr(m, "THINK_KINDS", None))
                shape_i = roll.choice(fams)
                kind = roll.choice(KB_FAMILIES[shape_i].THINK_KINDS)
            else:
                kind = None
            kind = kind or roll.choice({"ring": RING_KINDS, "pbr": gpp.PBR_KINDS,
                                "urpf": gpu.URPF_KINDS, "mploop": MPLOOP_KINDS,
                                "riploop": RIPLOOP_KINDS,
                                "leakmap": gpk.KINDS, "ospfv3pl": gpo.KINDS,
                                "v6redist": gpv.KINDS,
                                "aaa": gpa.KINDS,
                                "acl": gpl.KINDS,
                                "aclv6": gp6.KINDS,
                                "bgpbest": gbb.KINDS,
                                "bgpdbg": gpb.VARIANTS,
                                "copp": gpc.KINDS,
                                "pref": gpr.KINDS,
                                "ospfbgp": gob.KINDS,
                                "mpls": gpm.KINDS,
                                **{k: m.KINDS for k, m in KB_FAMILIES.items()}
                                }.get(shape_i, KINDS))
        elif a.shape == "speed":
            # ★瞬発力枠(BL-176・2026-09-18): svc 型ファミリの即答 kind(SPEED_KINDS・
            #   無ければ全 kind)を family 均等→kind 均等で抽選。gen_pack --speed-shape speed。
            roll = random.Random(qseed ^ 0x5EED5)
            # ★BL-186: mpls の用語 kind(gpm.SPEED_KINDS)も瞬発力枠の 1 ファミリとして混ぜる
            # ★BL-185 二次是正(2026-09-19): 1 実行内で同じ (shape, kind) を 2 度引かない・
            #   --exclude-kinds(思考系で既に出した kind)も外す。残り kind を持つ family から均等抽選。
            fams = {f: list(mm.KINDS if getattr(mm, "SPEED_KINDS", None) is None else mm.SPEED_KINDS)
                    for f, mm in KB_FAMILIES.items()}
            fams = {f: ks for f, ks in fams.items() if ks}   # ★BL-191: SPEED_KINDS=[] (cloze) は瞬発力枠に出さない
            fams["mpls"] = list(gpm.SPEED_KINDS)
            cands = {f: [k for k in ks if (f, k) not in speed_used and f"{f}/{k}" not in exclude_kinds
                         and _allowed(f, k)]
                     for f, ks in fams.items()}
            cands = {f: ks for f, ks in cands.items() if ks}
            if not cands:                      # 全 kind を使い切ったら解放(count が kind 総数を超える場合)
                cands = {f: [k for k in ks if _allowed(f, k)] for f, ks in fams.items()}
                cands = {f: ks for f, ks in cands.items() if ks}
            if not cands:
                raise SystemExit(f"--only-kinds {a.only_kinds} に合う瞬発力 kind がありません")
            shape_i = roll.choice(sorted(cands))
            kind = roll.choice(cands[shape_i])
            m = None if shape_i == "mpls" else KB_FAMILIES[shape_i]
            # ★BL-186: kind の中で即答の形だけを使う(module の SPEED_FORMS・任意)
            speed_forms = (getattr(m, "SPEED_FORMS", None) or {}).get(kind) if m else None
        else:
            shape_i = a.shape
            # ★BL-205: 同日の別パックで既に出した kind は外す(全部除外なら解放)
            pool = [k for k in kinds if f"{shape_i}/{k}" not in exclude_kinds] or kinds
            kind = pool[i % len(pool)]
        if a.shape == "mixed" and (f"{shape_i}/{kind}" in exclude_kinds or not _allowed(shape_i, kind)):
            # ★BL-205: 同日の別パックと同じ型になったのでこの設問は捨てる(予備 qseed へ)
            # ★BL-213: --only-kinds に合わない型も同様に捨てる
            continue
        if shape_i == "mploop":
            subseed = qseed
            mp_rnd = random.Random(subseed)
            d = gmp.rand_values(mp_rnd)
            d["_mmdir"] = mp_rnd.choice(["LR", "TD", "RL"])
            mp_names = mploop_names(mp_rnd)
            # ★BL-118 P1a: AD操作世界(stale_rd)。kind=distance の時のみ
            #   (他 kind は監査ポリシーが distance 使用を禁止しており残骸と干渉)。
            #   設計制約は mploop_ad_remnant() の docstring を参照。
            ad_rnd = random.Random(subseed ^ 0xADAD)
            d["adworld"] = "none"
            if kind == "distance" and ad_rnd.random() < 0.6:
                d["adworld"] = "stale_rd"
                d["ad_off"] = ad_rnd.choice([3, 5, 8, 12])
        elif shape_i == "riploop":
            subseed, d = pick_draw_riploop(qseed, kind)
            # ★BL-118 P3: 抽選したタグ値を gro へ per-question 適用。以降の
            #   config 描画・選択肢・解答が全てこの値で揃う(gro の既定値は
            #   ラボ生成器の byte 再現性のため触らない。restore は不要=
            #   riploop の読み手はここで毎回設定し直すため)。
            gro.TAG_RIP, gro.TAG_OSPF = d["tag_rip"], d["tag_ospf"]
            gro.TAG_TYPO = d["tag_typo"]
        elif shape_i == "ring":
            subseed = qseed
            # ★tag 解は ring=inject_ospf に限定する(BL-086)。
            #   inject_eigrp では出自が一周する箇所が RA の EIGRP→OSPF 再配送であり、
            #   そこを tag で落とすと OSPF ドメイン(RB＋ノイズ葉)が当該網への経路を
            #   丸ごと失う=到達性要件を破る。inject_ospf なら一周箇所は
            #   RA の OSPF→EIGRP で、EIGRP 側の構成員は RC/RA のみのため副作用が無い。
            d = gra.draw(random.Random(subseed), method=kind,
                         ring=("inject_ospf" if kind == "tag" else None))
            # ★BL-118 P1a: AD操作世界(前任者の distance 残骸)の抽選。
            #   method=distance の時のみ(filter/tag は監査要件「distance 変更禁止」と
            #   残骸の存在が干渉するため v1 では対象外)。残骸の設計制約は
            #   ring_ad_remnant() の docstring を参照(実機収集でループ定常が前提)。
            ad_rnd = random.Random(subseed ^ 0xADAD)
            d["adworld"] = "none"
            if kind == "distance" and ad_rnd.random() < 0.6:
                d["adworld"] = ad_rnd.choice(["stale_value", "stale_target",
                                              "stale_proto"])
                d["ad_off"] = ad_rnd.choice([3, 5, 8, 12])
        elif shape_i == "pbr":
            subseed, d = pick_draw_pbr(qseed, kind)
        elif shape_i == "urpf":
            subseed, d = pick_draw_urpf(qseed, kind)
        elif shape_i == "leakmap":
            subseed, d = pick_draw_leakmap(qseed, kind)
        elif shape_i == "ospfbgp":
            subseed, d = pick_draw_ospfbgp(qseed, kind)
        elif shape_i == "ospfv3pl":
            subseed, d = pick_draw_ospfv3pl(qseed, kind)
        elif shape_i == "v6redist":
            subseed, d = pick_draw_v6redist(qseed, kind)
        elif shape_i == "aaa":
            subseed, d = pick_draw_aaa(qseed, kind)
        elif shape_i == "bgpbest":
            subseed, d = pick_draw_bgpbest(qseed, kind, forms=want_forms,
                                           worlds=want_worlds)
        elif shape_i == "acl":
            subseed, d = pick_draw_acl(qseed, kind, forms=want_forms,
                                       worlds=want_worlds)
        elif shape_i == "aclv6":
            subseed, d = pick_draw_aclv6(qseed, kind, forms=want_forms,
                                         worlds=want_worlds)
        elif shape_i == "bgpdbg":
            subseed = qseed
            d = gpb.draw(random.Random(subseed), variant=kind)
        elif shape_i == "copp":
            subseed, d = pick_draw_copp(qseed, kind)
        elif shape_i == "pref":
            subseed, d = pick_draw_pref(qseed, kind, forms=want_forms)
        elif shape_i == "mpls":
            subseed, d = pick_draw_mpls(qseed, kind, forms=want_forms,
                                        worlds=want_worlds)
        elif shape_i in KB_FAMILIES:
            subseed, d = pick_draw_kb(shape_i, qseed, kind, forms=want_forms)
        else:
            subseed, d = pick_draw(qseed, kind, hard=a.hard)
        prob_id = f"PAPER-RD-{subseed}"
        rnd = random.Random(subseed ^ 0xA5A5)
        # 基準(社内標準)の可変軸: exam×chain で seed metric 値・付与方式を抽選。
        # grf.EIGRP_METRIC を差し替えると config 描画・選択肢・要件が一括で追随する。
        grf.EIGRP_METRIC = ORIG_METRIC
        pol = None
        if a.exam and shape_i == "chain":
            pol = draw_policy(subseed)
            grf.EIGRP_METRIC = pol["metric"]
            augment_topology(d, random.Random(subseed ^ 0x70B0))
        elif a.exam:
            d["_mmdir"] = random.Random(subseed ^ 0x70B0).choice(["LR", "TD", "RL"])
        if shape_i == "mploop":
            plan = evidence_plan_mploop(d, mp_names, rnd)
            choices = build_choices_mploop(d, mp_names, kind, rnd, exam=a.exam)
        elif shape_i == "riploop":
            plan = evidence_plan_riploop(d, rnd, exam=a.exam)
            choices = (build_cause_choices_riploop(d, rnd, exam=a.exam)
                       if d["kind"] == "seed_loop"
                       else build_choices_riploop(d, rnd, exam=a.exam))
        elif shape_i == "ring":
            plan = evidence_plan_ring(d, rnd, exam=a.exam)
            choices = build_choices_ring(d, rnd, exam=a.exam)
        elif shape_i == "pbr":
            plan = gpp.evidence_plan(d, rnd)
            choices = gpp.build_choices_fix(d, rnd)
        elif shape_i == "urpf":
            plan = {"checks": []}          # 紙面専用(実機展開なし)
            choices = gpu.build_choices_fix(d, rnd)
        elif shape_i == "leakmap":
            plan = {"checks": []}          # 紙面専用(実機確定表の写像モデル)
            choices = gpk.build_choices_fix(d, rnd)
        elif shape_i == "ospfbgp":
            plan = {"checks": []}          # 紙面専用(実機確定表の写像モデル)
            choices = gob.build_choices_fix(d, rnd)
        elif shape_i == "ospfv3pl":
            plan = {"checks": []}          # 紙面専用(実機確定表の写像モデル)
            choices = gpo.build_choices_fix(d, rnd)
        elif shape_i == "v6redist":
            plan = {"checks": []}          # 紙面専用(実機確定表の写像モデル)
            choices = gpv.build_choices_fix(d, rnd)
        elif shape_i == "aaa":
            plan = {"checks": []}          # 紙面専用(実機確定表の写像モデル)
            choices = build_choices_read_aaa(d, rnd)   # 既定形= read
        elif shape_i == "bgpbest":
            plan = {"checks": []}          # 紙面専用(実測写しレンダラ)
            _bf = gbb.forms_for(d)
            choices = (gbb.build_choices_cause(d, rnd) if _bf == ["cause"]
                       else gbb.build_choices_read(d, rnd) if "read" in _bf
                       else gbb.build_choices_why(d, rnd))
        elif shape_i == "acl":
            plan = {"checks": []}          # 紙面専用(実機確定表の写像モデル)
            # ★既定形はその盤面で成立する形から採る。
            #   dense_list(多エントリ読解)は cause 形を持たないので固定できない。
            _av = gpl.forms_for(d)
            choices = (gpl.build_choices_apply(d, rnd) if _av == ["apply"]
                       else gpl.build_choices_cause(d, rnd) if "cause" in _av
                       else gpl.build_choices_read(d, rnd))
        elif shape_i == "aclv6":
            plan = {"checks": []}          # 紙面専用(実機確定表の写像モデル)
            choices = gp6.build_choices_cause(d, rnd)
        elif shape_i == "copp":
            plan = {"checks": []}          # 紙面専用(分類→police モデルの写像)
            choices = None                 # ★形の抽選後に一括で組む(P2・下記)
        elif shape_i == "pref":
            plan = {"checks": []}          # 紙面専用(決定リスト・モデルの写像)
            choices = None                 # ★形の抽選後に組む(下記)
        elif shape_i == "mpls":
            plan = {"checks": []}          # 紙面専用(事実ベース＋rt_model の写像)
            choices = None                 # ★形の抽選後に組む(下記)
        elif shape_i in KB_FAMILIES:
            plan = {"checks": []}          # 紙面専用(事実ベース＋真偽関数の写像・BL-170/BL-176)
            choices = None                 # ★形の抽選後に組む(下記)
        elif shape_i == "bgpdbg":
            plan = {"checks": []}          # 紙面専用(実機 PoC 出力の写し)
            # ★BL-124: 選択式が既定。essay(記述式)は --shape bgpdbg --forms essay
            #   の明示時のみ(mixed には出さない。BL-111 の MPLS 記述式が流用予定)。
            bgpdbg_form = gpb.pick_form(
                d, rnd,
                allowed=(want_forms if (a.shape == "bgpdbg" and want_forms)
                         else None))
            choices = ([] if bgpdbg_form == "essay"
                       else gpb.build_choices_dbgconf(d, rnd)
                       if bgpdbg_form == "dbgconf"
                       else gpb.build_choices_read(d, rnd)
                       if bgpdbg_form == "read"
                       else gpb.build_choices_fix(d, rnd))
        else:
            plan = evidence_plan(d, rnd, hard=a.hard, exam=a.exam)
            choices = build_choices(d, rnd, plan=plan, exam=a.exam, pol=pol)
        if a.exam and shape_i == "mploop":
            sites = dict(zip(gmp.NODES, rnd.sample(SITE_POOL, len(gmp.NODES))))
        elif a.exam and shape_i == "riploop":
            sites = dict(zip(gro.NODES, rnd.sample(SITE_POOL, len(gro.NODES))))
        else:
            sites = (assign_sites(d, rnd)
                     if (a.exam and shape_i not in ("bgpdbg", "leakmap",
                                                    "ospfv3pl", "v6redist",
                                                    "aaa", "acl", "aclv6",
                                                    "bgpbest", "copp",
                                                    "pref", "ospfbgp", "mpls",
                                                    *KB_FAMILIES))
                     else None)
        # 赤ニシン(exam): 未適用ポリシー+無害な適用行を config に混入(pbr は素で騒がしい)
        herr, decoy = None, None
        if a.exam and shape_i in ("chain", "ring"):
            herr, decoy = (herrings_ring(d, rnd) if shape_i == "ring"
                           else herrings_chain(d, rnd))
        # exam: 出題形式も seed で抽選(fix=是正手順 / cause=原因特定)。
        # cause 形は選択肢が別サブシステムの原因仮説になり、語彙で領域が割れない。
        form = "fix"
        if shape_i == "bgpdbg":
            form = bgpdbg_form             # ★BL-124: 抽選済みの形(exam に依らない)
        if shape_i == "copp":
            # ★P2: 成立する形(gpc.kind_forms)から抽選/指定。--forms 対応。
            #   非 exam の既定= fix(無い kind は cause)。
            avail = sorted(gpc.kind_forms(d["kind"]))
            if want_forms:
                avail = [f for f in avail if f in want_forms] or avail
            if a.exam:
                wts = {"fix": 40, "cause": 20, "read": 15, "select2": 15,
                       "allthat": 10}
                r_w = rnd.random() * sum(wts[f] for f in avail)
                for f in ("fix", "cause", "read", "select2", "allthat"):
                    if f not in avail:
                        continue
                    r_w -= wts[f]
                    if r_w < 0:
                        form = f
                        break
            elif want_forms:
                form = rnd.choice(avail)   # 明示指定時は指定内から抽選
            else:
                form = ("fix" if "fix" in avail
                        else "cause" if "cause" in avail else avail[0])
            choices = {"cause": gpc.build_choices_cause,
                       "read": gpc.build_choices_read,
                       "select2": gpc.build_choices_select2,
                       "allthat": gpc.build_choices_allthat,
                       "fix": gpc.build_choices_fix}[form](d, rnd)
        if shape_i == "pref":
            # ★P2: 盤面で成立する形(gpr.forms_for= fix は一意性検証に通った
            #   盤面だけ)から抽選/指定。--forms 対応。
            avail = sorted(gpr.forms_for(d))
            if want_forms:
                avail = [f for f in avail if f in want_forms] or avail
            if a.exam:
                # ★allthat(数非明示)は fs_allthat 盤面にしか無いので、
                #   出現させたい割合まで重みを上げる(全体の 3〜4%)。
                wts = {"fix": 35, "cause": 20, "read": 20, "why": 15,
                       "allthat": 40}
                r_w = rnd.random() * sum(wts[f] for f in avail)
                for f in ("fix", "cause", "read", "why", "allthat"):
                    if f not in avail:
                        continue
                    r_w -= wts[f]
                    if r_w < 0:
                        form = f
                        break
            elif want_forms:
                form = rnd.choice(avail)
            else:
                form = "fix" if "fix" in avail else "read"
            choices = {"read": gpr.build_choices_read,
                       "why": gpr.build_choices_why,
                       "fix": gpr.build_choices_fix,
                       "cause": gpr.build_choices_cause,
                       "allthat": gpr.build_choices_allthat}[form](d, rnd)
        if shape_i == "mpls":
            # ★BL-169: 成立する形(gpm.kind_forms)から抽選/指定。--forms 対応。
            avail = sorted(gpm.kind_forms(d["kind"]))
            if want_forms:
                avail = [f for f in avail if f in want_forms] or avail
            if a.exam:
                wts = {"fix": 40, "cause": 30, "read": 25, "select": 20,
                       "select2": 20, "allthat": 15, "match": 15}
                r_w = rnd.random() * sum(wts[f] for f in avail)
                for f in ("fix", "cause", "read", "select", "select2",
                          "allthat", "match"):
                    if f not in avail:
                        continue
                    r_w -= wts[f]
                    if r_w < 0:
                        form = f
                        break
            elif want_forms:
                form = rnd.choice(avail)
            else:
                form = ("fix" if "fix" in avail else "cause" if "cause" in avail
                        else "read" if "read" in avail else "select")
            choices = (gpm.build_match(d, rnd) if form == "match" else
                       {"select": gpm.build_choices_select,
                        "select2": gpm.build_choices_select2,
                        "allthat": gpm.build_choices_allthat,
                        "fix": gpm.build_choices_fix,
                        "read": gpm.build_choices_read,
                        "cause": gpm.build_choices_cause}[form](d, rnd))
        if shape_i in KB_FAMILIES:
            # ★BL-170/BL-176: 成立する形(mod.kind_forms)から抽選/指定。--forms 対応。
            _kb = KB_FAMILIES[shape_i]
            avail = sorted(_kb.kind_forms(d["kind"]))
            if want_forms:
                avail = [f for f in avail if f in want_forms] or avail
            if speed_forms:
                avail = [f for f in avail if f in speed_forms] or avail
            if a.exam:
                wts = {"fix": 35, "cause": 30, "read": 30, "select": 25,
                       "select2": 20, "allthat": 20, "match": 15}
                r_w = rnd.random() * sum(wts[f] for f in avail)
                for f in ("fix", "cause", "read", "select", "select2",
                          "allthat", "match"):
                    if f not in avail:
                        continue
                    r_w -= wts[f]
                    if r_w < 0:
                        form = f
                        break
            elif want_forms:
                form = rnd.choice(avail)
            else:
                form = ("read" if "read" in avail else "fix" if "fix" in avail
                        else "cause" if "cause" in avail
                        else "select" if "select" in avail else avail[0])
            # ★BL-176: 形と盤面の組合せが成立しない(モジュールが ValueError)ときは
            #   別 seed で盤面を引き直す(kind は保持・形は再抽選しない)。
            for _try in range(80):
                try:
                    choices = (_kb.build_match(d, rnd) if form == "match" else
                               {"select": _kb.build_choices_select,
                                "select2": _kb.build_choices_select2,
                                "allthat": _kb.build_choices_allthat,
                                "fix": _kb.build_choices_fix,
                                "read": _kb.build_choices_read,
                                "cause": _kb.build_choices_cause}[form](d, rnd))
                    break
                except ValueError:
                    subseed, d = pick_draw_kb(shape_i, subseed + 7919, kind, forms=want_forms)
                    rnd = random.Random(subseed ^ 0xA5A5)
                    prob_id = f"PAPER-RD-{subseed}"
            else:
                raise SystemExit(f"{shape_i}/{kind}/{form}: 成立する盤面が見つかりません")
        # ★紙面専用 shape は既定形が fix ではない。form は解答 md の「出題形」欄
        #   だけでなく**提示物の出し分け**(acl_evidence)にも使われるので、
        #   ここで実際に組んだ形に合わせておく(既定= cause / 無ければ read)。
        if not a.exam and shape_i in ("acl", "aclv6"):
            _fm = gpl if shape_i == "acl" else gp6
            _af = _fm.forms_for(d)
            form = ("apply" if _af == ["apply"]
                    else "cause" if "cause" in _af else "read")
        if not a.exam and shape_i == "bgpbest":
            _bf = gbb.forms_for(d)
            form = ("cause" if _bf == ["cause"]
                    else "read" if "read" in _bf else "why")
        if not a.exam and shape_i == "riploop" and d["kind"] == "seed_loop":
            form = "cause"      # seed_loop は cause 形専用(fix は定石一式で長大)
        if a.exam and shape_i == "chain" and rnd.random() < 0.3:
            # ★BL-122: chain も fix 70%(cause 30%)へ
            form = "cause"
            choices = build_cause_choices(d, plan, rnd, decoy=decoy, pol=pol)
        elif a.exam and shape_i == "ring":
            # ★BL-120 Tier1: 形式抽選。本番実在形(fix/cause/select2)を7割超に維持。
            #   select2 は kind=tag 限定(タグ解=2アクションで Choose two が自然)。
            # ★BL-122(2026-08-16 ユーザ要望)= config で解決させる形(fix+select2)を
            #   合計 ~70% へ増量(tag: select2 22+fix 50 / 他: fix 70)。
            roll = rnd.random()
            _tag = d["method"] == "tag"
            if _tag and roll < 0.22:
                form = "select2"
                choices = build_select2_ring(d, rnd)
            elif roll < (0.34 if _tag else 0.18):
                form = "cause"
                choices = build_cause_choices_ring(d, rnd, exam=True)
            elif roll < (0.42 if _tag else 0.24):
                form = "read"
                choices = build_read_choices_ring(d, rnd)
                noise = [r for r in d["roles"] if r.startswith("NO")]
                d["_read_src"] = d["m"][rnd.choice(noise) if noise else "RB"]
                # read は config のみ提示(経路表・traceroute は帰結そのもの)
                plan = {"tracer": None,
                        "checks": [{"node": d["m"][r],
                                    "command":
                                        "show running-config | section router"}
                                   for r in ("RC", "RA", "RB", "RE")]}
            elif roll < (0.50 if _tag else 0.30):
                form = "impact"
                choices = build_impact_choices_ring(d, rnd)
            # それ以外は fix のまま(tag 50% / 他 70%)
        elif a.exam and shape_i == "mploop":
            # ★BL-122: fix+select2 を ~73% へ(select2 15/cause 18/read 9/fix 58)
            roll = rnd.random()
            if roll < 0.15:
                form = "select2"
                choices = build_select2_mploop(d, mp_names, kind, rnd)
            elif roll < 0.33:
                form = "cause"
                choices = build_cause_choices_mploop(d, mp_names, rnd, exam=True)
            elif roll < 0.42:
                form = "read"
                choices = build_read_choices_mploop(d, mp_names, rnd)
                plan = {"checks": [{"node": mp_names[r],
                                    "command":
                                        "show running-config | section router"}
                                   for r in gmp.NODES]}
        elif a.exam and shape_i == "riploop":
            if d["kind"] == "seed_loop":
                form = "cause"
                choices = build_cause_choices_riploop(d, rnd, exam=True)
            else:
                # ★BL-122: fix+select2 を ~70% へ
                #   (wrong_tag: select2 20/cause 30/fix 50・他: cause 30/fix 70)
                roll = rnd.random()
                if d["kind"] == "wrong_tag_filter" and roll < 0.20:
                    form = "select2"
                    choices = build_select2_riploop(d, rnd)
                elif roll < (0.50 if d["kind"] == "wrong_tag_filter" else 0.30):
                    form = "cause"
                    choices = build_cause_choices_riploop(d, rnd, exam=True)
        elif a.exam and shape_i == "pbr" and rnd.random() < 0.5:
            form = "cause"
            choices = gpp.build_choices_cause(d, rnd)
        elif a.exam and shape_i == "urpf" and rnd.random() < 0.5:
            form = "cause"
            choices = gpu.build_choices_cause(d, rnd)
        elif shape_i == "ospfbgp" and (a.exam or rnd.random() < 0.45):
            # ★BL-163: fix 45% / cause 35% / read 20%(非 exam でも形を抽選)
            r_form = rnd.random()
            if r_form < 0.35:
                form = "cause"
                choices = gob.build_choices_cause(d, rnd)
            elif r_form < 0.55:
                form = "read"
                choices = gob.build_choices_read(d, rnd)
        elif a.exam and shape_i == "leakmap":
            r_form = rnd.random()          # fix / cause / read の3形を抽選
            if r_form < 0.34:
                form = "cause"
                choices = gpk.build_choices_cause(d, rnd)
            elif r_form < 0.62:
                form = "read"
                choices = build_choices_read(d, rnd)
        elif a.exam and shape_i == "ospfv3pl":
            r_form = rnd.random()
            if d["world"] == "dual_select" and d["kind"] != "none" \
                    and r_form < 0.5:
                form = "patch"             # ★両掛けTS(最小修正の切り分け)
                choices = gpo.build_choices_patch(d, rnd)
            elif r_form < 0.45 or (d["world"] == "dual_select"
                                   and d["kind"] != "none" and r_form < 0.8):
                try:                       # 表が畳まれる盤面は fix に戻す
                    choices = build_choices_read_o3pl(d, rnd)
                    form = "read"
                except ValueError:
                    pass
        elif a.exam and shape_i == "v6redist":
            r_form = rnd.random()      # fix / cause / read / trace の4形を抽選
            if r_form < 0.25:
                form = "cause"
                choices = gpv.build_choices_cause(d, rnd)
            elif r_form < 0.42:
                try:                       # 表が畳まれる盤面は fix に戻す
                    choices = build_choices_read_v6(d, rnd)
                    form = "read"
                except ValueError:
                    pass
            elif r_form < 0.57:
                try:                   # ★trace=ping の3値の読み分け(本 shape 固有)
                    choices = build_choices_trace_v6(d, rnd)
                    form = "trace"
                except ValueError:
                    pass
        elif a.exam and shape_i == "aclv6":
            avail = gp6.forms_for(d)
            if want_forms:
                avail = [f for f in avail if f in want_forms] or avail
            form = rnd.choice(avail)
            if form == "select":
                choices = gp6.build_choices_select(d, rnd)
            elif form == "counter":
                choices = gp6.build_choices_counter(d, rnd)
            elif form == "read":
                want = 2 if rnd.random() < 0.3 else 1
                try:
                    choices = gp6.build_choices_read(d, rnd, want=want)
                except ValueError:
                    form = "cause"
                    choices = gp6.build_choices_cause(d, rnd)
        elif a.exam and shape_i == "acl":
            # ★成立する形だけから選ぶ(gen_paper_acl.forms_for)。
            #   フィルタが実質不在になる故障種は「全部素通り」が正解なので
            #   read 形が成立しない(対比が作れない)。
            avail = gpl.forms_for(d)
            if want_forms:
                avail = [f for f in avail if f in want_forms] or avail
            form = rnd.choice(avail)
            if form == "select":
                choices = gpl.build_choices_select(d, rnd)
            elif form == "apply":
                choices = gpl.build_choices_apply(d, rnd)
            elif form == "counter":
                choices = gpl.build_choices_counter(d, rnd)
            elif form == "patch":
                choices = gpl.build_choices_patch(d, rnd)
            elif form == "fix":
                choices = gpl.build_choices_fix(d, rnd)
            elif form == "evidence":
                choices = gpl.build_choices_evidence(d, rnd)
            elif form == "logread":
                choices = gpl.build_choices_logread(d, rnd, want=2)
            elif form == "compare":
                choices = gpl.build_choices_compare(d, rnd)
            elif form == "read":
                # ★多エントリ盤面(dense_list)は**複数選択を主**にする。
                #   1行ずつ突き合わせる作業量が本題なので、単一選択だと
                #   消去法で当たってしまう(2つ選べ×6択なら当てずっぽうは 1/15)。
                if d["kind"] in gpl.DENSE_KINDS:
                    want = rnd.choice([2, 3, 3])   # ★3つ選べを主に
                else:
                    want = 2 if rnd.random() < 0.35 else 1
                for w in (want, 2, 1):
                    try:
                        choices = gpl.build_choices_read(d, rnd, want=w)
                        break
                    except ValueError:
                        continue
                else:
                    # ★cause を持たない盤面(dense)では cause に落とさない
                    if "cause" in avail:
                        form = "cause"
                        choices = gpl.build_choices_cause(d, rnd)
                    else:
                        form = "counter"
                        choices = gpl.build_choices_counter(d, rnd)
        elif a.exam and shape_i == "bgpbest":
            # read / why / fix / cause — 成立する形からのみ抽選
            avail = gbb.forms_for(d)
            if "fix" in avail and "fix" not in d:
                avail = [f for f in avail if f != "fix"]
            if want_forms:
                avail = [f for f in avail if f in want_forms] or avail
            form = rnd.choice(avail)
            if form == "read":
                choices = gbb.build_choices_read(d, rnd)
            elif form == "why":
                choices = gbb.build_choices_why(d, rnd)
            elif form == "fix":
                choices = gbb.build_choices_fix(d, rnd)
            else:
                form = "cause"
                choices = gbb.build_choices_cause(d, rnd)
        elif a.exam and shape_i == "aaa":
            # read / cause / trace / evidence / dbgread / dbgconf / fix / patch
            r_form = rnd.random()
            form = "read"
            if r_form < 0.22:
                form = "cause"
                choices = gpa.build_choices_cause(d, rnd)
            elif r_form < 0.42:
                try:
                    choices = build_choices_trace_aaa(d, rnd)
                    form = "trace"
                except ValueError:
                    pass
            elif r_form < 0.58:
                try:                    # ★evidence=「次に何を見るか」(本 shape の目玉)
                    choices = gpa.build_choices_evidence(d, rnd)
                    form = "evidence"
                except ValueError:
                    pass
            elif r_form < 0.68:
                try:                    # ★dbgread= debug から構成値を推測(ユーザ要望)
                    choices = gpa.build_choices_dbgread(d, rnd)
                    form = "dbgread"
                except ValueError:
                    pass
            elif r_form < 0.74:
                try:                    # ★dbgconf= 逆問題「この出力を生む構成はどれか」
                    choices = gpa.build_choices_dbgconf(d, rnd)
                    form = "dbgconf"
                except ValueError:
                    pass
            elif r_form < 0.84:
                # ★authread= enable の方式リスト遍歴を読む(複数選択・BL-103 ⑥)。
                #   到達可否は盤面の稼働状態から決まるので、リスト有りの枝では
                #   全断を抽選して ERROR→ENABLE の遍歴も出せるようにする。
                # ★`console × 方式リスト有り` は実測が無い(監査指摘)。
                #   コンソールは方式リスト無しの枝に限る。
                _wl = rnd.random() < 0.6
                d["_auth"] = {"with_list": _wl, "pw_ok": rnd.random() < 0.5,
                              "on_console": (not _wl) and rnd.random() < 0.4}
                if d["_auth"]["with_list"] and rnd.random() < 0.5:
                    d["all_down"] = True
                try:
                    choices = gpa.build_choices_authread(d, rnd)
                    form = "authread"
                except ValueError:
                    d.pop("all_down", None)
            elif r_form < 0.92:
                w = gpa.fix_world(d)    # ★P1b fix= 是正手段(成立する世界を選び直す)
                if w:
                    d["world"] = w
                    choices = gpa.build_choices_fix(d, rnd)
                    form = "fix"
            else:
                try:                    # ★P1b patch= 切らずに移行する順序
                    # ★BL-123: 50% で patchseq((順番,操作)ペアの複数選択)。
                    #   「次の一手」の現在地推定を排し、手順列を構築させる。
                    if rnd.random() < 0.5:
                        choices = gpa.build_choices_patchseq(d, rnd)
                        d["world"] = "no_lockout"
                        form = "patchseq"
                    else:
                        choices = gpa.build_choices_patch(d, rnd)
                        d["world"] = "no_lockout"
                        form = "patch"
                except ValueError:
                    pass
        if choices:
            if not (shape_i in ("mpls", *KB_FAMILIES) and form == "match"):   # ★組合せ形は (terms, 説明, 対応) の組
                choices = rebalance_position(repo, choices)
        opt_style = (choice_style(rnd, choices, form)
                     if choices and not (shape_i in ("mpls", *KB_FAMILIES) and form == "match")
                     else "prose")
        if shape_i == "ospfbgp" and form == "fix":
            # ★BL-163: 選択肢は全て設定コマンド。散文と混在すると
            #   1行の候補だけ地の文になり、提示が不揃いになる
            opt_style = "cli"
        if shape_i == "aclv6" and form == "select":
            opt_style = "cli"          # ★プレフィックス長が読めるようそのまま出す
        if shape_i == "acl" and form == "patch":
            opt_style = "cli"          # ★挿入位置が本題なのでコマンドのまま出す
        if shape_i == "acl" and form == "select":
            # ★select は「ACL の行そのもの」を選ばせる形。散文に均すと
            #   ワイルドカードが読めなくなるので常にコマンドのまま提示する。
            opt_style = "cli"
        if shape_i == "v6redist" and form == "fix":
            # ★v6redist の fix は常に CLI 提示にする。手段の散文表現では
            # 「参照やメトリックの是正も含むのか」が曖昧になり、提示と
            # 要件適合の判定がずれるため(CLI は状態収束形で完全に explicit)。
            opt_style = "cli"
        reqs = None
        if a.exam and shape_i != "bgpdbg":
            if shape_i == "mploop":
                reqs = mploop_requirements(d, mp_names, kind, rnd, form=form)
            elif shape_i == "riploop":
                reqs = riploop_requirements(d, rnd, form=form)
            elif shape_i == "ring":
                reqs = ring_requirements(d, rnd, form=form)
            elif shape_i == "pbr":
                reqs = pbr_requirements(d, rnd, sites)
            elif shape_i == "urpf":
                reqs = urpf_requirements(d, rnd, sites)
            elif shape_i == "leakmap":
                reqs = leakmap_requirements(d, rnd)
            elif shape_i == "ospfbgp":
                # ★read 形は「この設定なら表はどうなるか」なので要件は出さない
                #   (要件を出すと「要件を満たす表」を選ぶ別の設問に化ける)
                reqs = None if form == "read" else gob.requirements(d, rnd, form)
            elif shape_i == "mpls":
                reqs = None            # ★BL-169: 要件は question_body が本文に埋める
            elif shape_i in KB_FAMILIES:
                reqs = None            # ★BL-170/BL-176: 紙面専用(exhibit と設問に自足)
            elif shape_i == "copp":
                reqs = copp_requirements(d, rnd, form)
            elif shape_i == "pref":
                reqs = pref_requirements(d, rnd, form)
            elif shape_i == "ospfv3pl":
                reqs = ospfv3pl_requirements(d, rnd)
            elif shape_i == "v6redist":
                reqs = v6redist_requirements(d, rnd)
            elif shape_i == "aaa":
                reqs = aaa_requirements(d, rnd, form)
            elif shape_i == "bgpbest":
                reqs = gbb.requirements(d, rnd, form)
            elif shape_i == "aclv6":
                reqs = aclv6_requirements(d, rnd)
            elif shape_i == "acl":
                reqs = (acl_requirements_patch(d, rnd) if form == "patch"
                        else acl_requirements_fix(d, rnd) if form == "fix"
                        else acl_requirements(d, rnd, form))
            else:
                reqs = chain_requirements(
                    rnd, style=pol["style"] if pol else "inline")
        if shape_i == "riploop" and reqs is None:
            # ★riploop の要件は fix 形の一意性の担い手なので非 exam でも必須
            reqs = riploop_requirements(d, rnd, form=form)
        if shape_i == "mploop" and reqs is None:
            # ★mploop も同様(監査ポリシーが fix 一意性の担い手)。従来は exam 専用
            #   運用で非 exam は reqs=None のまま TypeError になっていた(BL-118 で検出)。
            reqs = mploop_requirements(d, mp_names, kind, rnd, form=form)
        if shape_i == "copp" and reqs is None:
            # ★copp の要件は世界=fix 一意性の担い手(非 exam でも必須)
            reqs = copp_requirements(d, rnd, form)
        if shape_i == "ospfbgp" and reqs is None and form != "read":
            # ★BL-163: 要件世界が fix/cause の一意性の担い手(非 exam でも必須)
            reqs = gob.requirements(d, rnd, form)
        if shape_i == "pref" and reqs is None:
            # ★pref の要件世界は P2 の fix 一意性の担い手(非 exam でも常設)
            reqs = pref_requirements(d, rnd, form)
        if shape_i == "bgpdbg" and form in ("select2", "fix"):
            # ★BL-124: bgpdbg の要件は是正形の一意性の担い手(exam に依らず必須。
            #   「設計の維持」「開始側への非依存」が錯乱肢の決定的な排除条件)。
            reqs = gpb.requirements(d, form)
        # 進行表示に故障種別・対象ルータは出さない(実行者=解答者のネタバレ防止)
        print(f"[{i + 1}/{a.count}] sub-seed={subseed} "
              f"nodes={6 if shape_i in ('mploop', 'riploop') else len(d.get('roles', [d.get('A'), d.get('B')]))}", flush=True)

        if shape_i in ("urpf", "bgpdbg", "leakmap", "ospfv3pl", "v6redist",
                       "aaa", "acl", "aclv6", "bgpbest", "copp", "pref",
                       "ospfbgp", "mpls", *KB_FAMILIES):
            collected = {}                 # 紙面専用: 実機展開・収集を行わない
        elif a.no_lab:
            collected = {(c["node"], c["command"]): "(PLACEHOLDER: --no-lab)"
                         for c in plan["checks"]}
        else:
            if shape_i == "mploop":
                # ★BL-118: AD操作世界の残骸を初期 config へ合流。
                extra_mp = None
                if (adm := mploop_ad_remnant(d, mp_names)):
                    extra_mp = {adm["node"]:
                                [adm["parent"], f" {adm['line']}", "!"]}
                write_pack_mploop(repo, prob_id, d, mp_names, subseed,
                                  extra=extra_mp)
            elif shape_i == "riploop":
                write_pack_riploop(repo, prob_id, d, subseed)
            elif shape_i == "ring":
                # ★BL-118: AD操作世界の残骸を初期 config へ合流(赤ニシンと同じ経路)。
                extra_ring = {k: list(v) for k, v in (herr or {}).items()}
                if (adr := ring_ad_remnant(d)):
                    extra_ring.setdefault(adr["node"], []).extend(
                        [adr["parent"], f" {adr['line']}", "!"])
                write_pack_ring(repo, prob_id, d, subseed,
                                extra=extra_ring or None)
            elif shape_i == "pbr":
                write_pack_pbr(repo, prob_id, d, subseed)
            else:
                write_pack(repo, prob_id, d, subseed, extra=herr, pol=pol)
            attempts, collected, err = 2, None, None
            for att in range(attempts):
                try:
                    collected = deploy_and_collect(
                        repo, prob_id, d, plan, a.boot_wait, a.settle,
                        nodes=(sorted(mp_names.values())
                               if shape_i == "mploop"
                               else sorted(d["names"].values())
                               if shape_i == "riploop" else None))
                    break
                except Exception as e:
                    err = e
                    print(f"  展開/収集失敗({att + 1}/{attempts}): {e}", flush=True)
                finally:
                    teardown(repo, prob_id)   # ラボは成功/失敗を問わず必ず破棄
            if collected is None:
                # 失敗した問題のパックは原因調査用に残す(成功時は下で削除)
                print(f"  ★この問題はスキップ(sub-seed {subseed}): {err}", flush=True)
                print(f"    調査用に problems/{prob_id} を残しています", flush=True)
                continue
            if not a.keep_pack:
                shutil.rmtree(f"{repo}/problems/{prob_id}", ignore_errors=True)
                shutil.rmtree(f"{repo}/topologies/_generated/{prob_id}",
                              ignore_errors=True)

        stamp = next_stamp(repo, date)
        lint = [prob_id, "PAPER-RD", f"seed={subseed}", f"seed={a.seed}",
                "故障", "正解", "kind=", "method="]
        if shape_i == "mploop":
            q_md = question_md_mploop(d, mp_names, plan, choices, collected, stamp,
                                      sites=sites, reqs=reqs, style=opt_style,
                                      form=form)
            a_md = answer_md_mploop(d, mp_names, kind, choices, stamp, a.seed,
                                    subseed, prob_id, form=form)
            lint += ["mploop", "seg_o1", "rand_values",
                     "adworld", "stale_rd", "前任者", "残骸", "効いていない"]
        elif shape_i == "riploop":
            q_md = question_md_riploop(d, plan, choices, collected, stamp,
                                       sites=sites, blind=a.exam, reqs=reqs,
                                       style=opt_style, form=form)
            a_md = answer_md_riploop(d, choices, stamp, a.seed, subseed,
                                     prob_id, form=form)
            # 「周回」「フィードバック」は要件・選択肢に正当に現れるため対象外
            lint += ["riploop", "seed_loop", "wrong_tag", "half_fix",
                     "stale_filter", "残骸", "rand_values", "GEN-REDISTRO"]
        elif shape_i == "ring":
            q_md = question_md_ring(d, plan, choices, collected, stamp, sites=sites,
                                    blind=a.exam, reqs=reqs, style=opt_style,
                                    form=form)
            a_md = answer_md_ring(d, plan, choices, stamp, a.seed, subseed, prob_id,
                                  herr=herr, form=form)
            # 「ループ」「RIB-failure」は要件文・show ip bgp 凡例に正当に現れるため対象外
            # (「残存」は adworld の口実・選択肢に正当に現れるため対象外)
            lint += ["ring=", "inject_eigrp", "inject_ospf", "震源",
                     "adworld", "stale_value", "stale_target", "stale_proto",
                     "前任者", "残骸", "効いていない"]
        elif shape_i == "bgpdbg":
            q_md = question_md_bgpdbg(d, stamp, rnd, form=form,
                                      choices=choices, reqs=reqs)
            a_md = answer_md_bgpdbg(d, choices, stamp, a.seed, subseed,
                                    form=form)
            lint += list(gpb.VARIANTS) + ["variant=", "ルーブリック"]
        elif shape_i == "aclv6":
            blocks = aclv6_evidence(d, rnd, form)
            q_md = question_md_aclv6(d, blocks, choices, stamp, form=form,
                                     reqs=reqs, style=opt_style)
            a_md = answer_md_aclv6(d, choices, stamp, a.seed, subseed, form)
            lint += list(gp6.KINDS) + ["world=", "_select_works",
                                       "_select_correct"]
        elif shape_i == "acl":
            blocks = (acl_evidence_blocks(d, rnd) if form == "evidence"
                      else acl_logread_blocks(d, rnd) if form == "logread"
                      else acl_evidence(d, rnd, form))
            q_md = question_md_acl(d, blocks, choices, stamp, form=form,
                                   reqs=reqs, style=opt_style)
            a_md = answer_md_acl(d, choices, stamp, a.seed, subseed, form)
            lint += list(gpl.KINDS) + ["world=", "_select_works",
                                       "_select_correct", "role="]
        elif shape_i == "urpf":
            blocks, _st = urpf_evidence(d, rnd)
            q_md = question_md_urpf(d, blocks, choices, stamp, sites=sites,
                                    form=form, reqs=reqs, style=opt_style)
            a_md = answer_md_urpf(d, choices, stamp, a.seed, subseed)
            lint += list(gpu.URPF_KINDS) + ["world=", "_works"]
        elif shape_i == "ospfbgp":
            blocks = ospfbgp_evidence(d, rnd, form)
            q_md = question_md_ospfbgp(d, blocks, choices, stamp, form=form,
                                       reqs=reqs, style=opt_style)
            a_md = answer_md_ospfbgp(d, choices, stamp, a.seed, subseed, form)
            lint += list(gob.KINDS) + ["world=", "STATE_OF", "_works"]
        elif shape_i == "leakmap":
            blocks = leakmap_evidence(d, rnd, form)
            q_md = question_md_leakmap(d, blocks, choices, stamp, form=form,
                                       reqs=reqs, style=opt_style)
            a_md = answer_md_leakmap(d, choices, stamp, a.seed, subseed, form)
            lint += list(gpk.KINDS) + ["world=", "_works", "_correct"]
        elif shape_i == "copp":
            blocks = copp_evidence(d, rnd, form)
            q_md = question_md_copp(d, blocks, choices, stamp, form=form,
                                    reqs=reqs, style=opt_style)
            a_md = answer_md_copp(d, choices, stamp, a.seed, subseed, form)
            lint += list(gpc.KINDS) + ["world=", "_works", "_correct"]
        elif shape_i == "mpls":
            q_md = question_md_mpls(d, choices, stamp, form)
            a_md = answer_md_mpls(d, choices, stamp, a.seed, subseed, form)
            lint += list(gpm.KINDS) + list(gpm.WORLDS) + ["world=", "_works"]
        elif shape_i in KB_FAMILIES:
            q_md = question_md_kb(shape_i, d, choices, stamp, form)
            a_md = answer_md_kb(shape_i, d, choices, stamp, a.seed, subseed, form)
            # ★svc 型は kind 名が本文の正規語彙なので kind 名は lint しない(内部キーだけ)
            lint += ["_works", "ssh_missing", "_correct", "_state", "_fix", "_match_keys"]
        elif shape_i == "pref":
            blocks = pref_evidence(d, rnd, form)
            q_md = question_md_pref(d, blocks, choices, stamp, form=form,
                                    reqs=reqs, style=opt_style)
            a_md = answer_md_pref(d, choices, stamp, a.seed, subseed, form)
            # ★"サクセサの FD" は why 形の選択肢に正当に現れるので lint しない
            lint += list(gpr.KINDS) + ["world=", "_winner", "_step",
                                       "_installed", "_roles", "_why_target"]
        elif shape_i == "ospfv3pl":
            blocks = ospfv3pl_evidence(d, rnd, form)
            q_md = question_md_ospfv3pl(d, blocks, choices, stamp, form=form,
                                        reqs=reqs, style=opt_style)
            a_md = answer_md_ospfv3pl(d, choices, stamp, a.seed, subseed, form)
            lint += [k for k in gpo.KINDS if k != "none"] \
                + ["world=", "_works", "_correct"]
        elif shape_i == "aaa":
            blocks = aaa_evidence_blocks(d, rnd, form)
            q_md = question_md_aaa(d, blocks, choices, stamp, form=form, reqs=reqs)
            a_md = answer_md_aaa(d, choices, stamp, a.seed, subseed, form)
            lint += list(gpa.KINDS) + ["world=", "scope="]
        elif shape_i == "bgpbest":
            blocks = bgpbest_blocks(d, rnd, form)
            q_md = question_md_bgpbest(d, blocks, choices, stamp, form=form,
                                       reqs=reqs)
            a_md = answer_md_bgpbest(d, choices, stamp, a.seed, subseed, form)
            # ★lint は長い kind 名だけ(短い "lp"/"med"/"rid" は localpref /
            #   always-compare-med / compare-routerid に正当に含まれ誤爆する)
            lint += ["med_cross", "nh_invalid", "weight_remote", "lp_ebgp",
                     "remote_lp", "localorig", "world=", "expect",
                     "foil_winner", "決め手"]
        elif shape_i == "v6redist":
            blocks = v6redist_evidence(d, rnd, form)
            q_md = question_md_v6redist(d, blocks, choices, stamp, form=form,
                                        reqs=reqs, style=opt_style)
            a_md = answer_md_v6redist(d, choices, stamp, a.seed, subseed, form)
            lint += list(gpv.KINDS) + ["world=", "_works", "_correct"]
        elif shape_i == "pbr":
            q_md = question_md_pbr(d, plan, choices, collected, stamp, sites=sites,
                                   form=form, reqs=reqs, style=opt_style)
            a_md = answer_md_pbr(d, plan, choices, stamp, a.seed, subseed, prob_id)
            lint += ["wc_narrow", "wc_wide", "wc_bits", "acl_dir", "rm_no_match",
                     "match_plist", "world=", "fixer"]
        else:
            q_md = question_md(d, plan, choices, collected, stamp, sites=sites,
                               blind=a.exam, form=form, reqs=reqs, style=opt_style)
            a_md = answer_md(d, plan, choices, stamp, a.seed, subseed, kind, prob_id,
                             herr=herr, pol=pol)
            lint += ["missing", "no_seed", "wrong_id"]
        # 道標の除去(BL-088)。essay(bgpdbg --forms essay)はタイトルのみ触る。
        q_md = obfuscate_md(q_md, random.Random(subseed ^ 0x0BF0),
                            # ★BL-169: mpls は独自の節構成(知識・読解)。標準5節の
                            #   再構成は当てはまらないのでタイトルの無機質化だけ行う。
                            essay=((shape_i == "bgpdbg" and form == "essay")
                                   or shape_i in ("mpls", *KB_FAMILIES)),
                            # ★patch も設問文が情報の担い手(「接続を失わずに」「移行の途中」)
                            # ★acl の read も同様(BL-106・4例目)= 設問文が
                            #   **向き**(転送される/破棄される)と**選ぶ個数**を担っており、
                            #   汎用文に均すと解答不能になる。
                            keep_ask=(form in ("evidence", "patch", "patchseq",
                                               "dbgconf", "authread")
                                      # ★BL-120 Tier1: 新形式は設問文・症状文が
                                      #   情報の担い手(read=対象トラフィック/
                                      #   select2=「2つ選択」/impact=工事の物語)。
                                      #   汎用文に均すと解答不能または誤誘導になる。
                                      or (shape_i in ("ring", "mploop", "riploop")
                                          and form in ("read", "select2",
                                                       "impact"))
                                      # ★apply(BL-109 段B)は構築系=
                                      #   **壊れていない**。汎用の症状文を被せると
                                      #   「動作していない理由を判断せよ」という
                                      #   **存在しない事象**を参照してしまう。
                                      or (shape_i == "acl"
                                          and form in ("read", "counter",
                                                       "patch", "logread",
                                                       "evidence", "compare",
                                                       "apply"))
                                      # ★est_build は select だが**構築系**=
                                      #   壊れていないので症状の定型文を付けない
                                      or (shape_i == "acl" and form == "select"
                                          and d["kind"] in gpl.EST_BUILD_KINDS)
                                      or (shape_i == "aclv6"
                                          and form in ("read", "counter"))
                                      # ★bgpbest は全形 keep_ask。read/why/fix は
                                      #   壊れていない(読解・構築系)ので汎用の症状文が
                                      #   存在しない障害を参照してしまい、cause は
                                      #   錯乱肢に「一般則としては真」の記述
                                      #   (MED は異AS間で比較されない等)を含むため、
                                      #   「正しいものはどれ」へ均すと**二重正解**になる
                                      #   (2026-08-12 E2E 検証で検出)。原因を問う
                                      #   設問文と意図の症状文が一意性の担い手。
                                      or shape_i == "bgpbest"
                                      # ★BL-124: bgpdbg の選択式も全形 keep_ask。
                                      #   asym_up は「壊れていない」(汎用の症状文が
                                      #   存在しない障害を参照する)・select2/read は
                                      #   選ぶ個数が、dbgconf は前提文(示されている
                                      #   出力が全て)が設問側の情報の担い手。
                                      or (shape_i == "bgpdbg"
                                          and form != "essay")
                                      # ★BL-125: transit_expect は構成が健全で、
                                      #   「通過トラフィックが制限されない」という
                                      #   症状文だけが情報の担い手(証拠からは
                                      #   何も壊れていないことしか読めない)。
                                      #   P2 の read/select2/allthat も設問文が
                                      #   情報の担い手(対象パケットの指定/選ぶ個数/
                                      #   数非明示の「すべて選べ」)+非故障の
                                      #   レビュー文言(汎用の症状文が存在しない
                                      #   障害を参照してしまう)。
                                      or (shape_i == "copp"
                                          and (d["kind"] == "transit_expect"
                                               or form in ("read", "select2",
                                                           "allthat")))
                                      # ★BL-127: pref は全形 keep_ask。盤面は
                                      #   **壊れていない**(選好の読解)ので汎用の
                                      #   症状文は存在しない障害を参照してしまい、
                                      #   設問文が対象(どのプレフィックス・どの
                                      #   経路・variance をいくつ構成した場合か)
                                      #   を担っているため、汎用文に均すと解答不能。
                                      or shape_i == "pref"))
        if a.shape == "speed":
            # ★BL-185: 瞬発力枠は同じ設問文(シナリオ+設問+選択肢)を 1 パックに 2 度出さない。
            #   重複なら qseed を足して引き直す(上限= count の 4 倍)
            import hashlib as _hl
            _body = re.sub(r"^# 問題 .*$", "", q_md, flags=re.M)
            _body = re.sub(r"## 選択肢.*", "", _body, flags=re.S)     # 選択肢の並び/錯乱肢が違っても同じ設問なら重複
            _key = _hl.md5(_body.encode("utf-8")).hexdigest()
            if _key in seen_q:
                if len(qseeds) < a.count * 4:
                    qseeds.append((qseed * 7919 + len(qseeds)) % (10**7) + 10**6)
                print(f"  重複(同一設問)→ 引き直し", flush=True)
                continue
            seen_q.add(_key)
            speed_used.add((shape_i, kind))
        if not ((shape_i == "bgpdbg" and form == "essay")
                or shape_i in ("mpls", *KB_FAMILIES)):
            a_md = a_md.rstrip("\n") + ("\n\n## 文体\n\n"
                    + ("Cisco 語 v2(BL-207)" if LAST_STYLE == "v2" else "Cisco 語 v1")
                    + "\n")
        leak_lint(q_md, lint)
        with open(f"{repo}/questions/{stamp}.md", "w", encoding="utf-8") as fh:
            fh.write(q_md)
        with open(f"{repo}/answers/{stamp}.md", "w", encoding="utf-8") as fh:
            fh.write(a_md)
        results.append((stamp, kind))
        print(f"  wrote questions/{stamp}.md + answers/{stamp}.md", flush=True)

    print("\n== 生成結果 ==")
    for stamp, _ in results:   # 種別は書かない(実行者が中身を推測できないように)
        print(f"  questions/{stamp}.md")
    if len(results) < a.count:
        print(f"  ★{a.count - len(results)} 問は展開失敗でスキップ(別 seed で再試行を)")


if __name__ == "__main__":
    main()
