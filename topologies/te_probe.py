#!/usr/bin/env python3
"""採点機から MPLS-TE を確かめる道具(BL-257 XR トラック M15・XRT-18)。

採点のチェックで `exec: local` を指定して使う(行き先は管理 IF・資格情報は LAB_USER / LAB_PASS、無ければ NODE_USER / NODE_PASS)。
書いた順に 1 手ずつ進め、途中で失敗しても --cleanup は必ず最後まで流す。故障を起こす確認で、
「IF を落とす → 故障中の状態を見る → 戻す → IGP を待つ → 再最適化 → 元の道に戻るのを待つ」のように順番が要るため。

使い方:
  te_probe.py <ID> run [--step '<手>']… [--cleanup '<手>']…
手:
  cfg:NODE:line;;line   設定を入れる(XR は configure → 行 → commit → end、IOS は configure terminal → 行 → end)。
                        `@` で始まる行は設定を抜けた後に実行モードで打つ(例 `@mpls traffic-eng reoptimize 10`)。
  show:NODE:command     コマンドの出力をそのまま出す(`== SHOW <NODE>: <command>` の後に続ける)。
  wait:NODE|command|REGEX|秒   command の出力が REGEX に合うまで 5 秒ごとに見る(`== WAITFOR <NODE> ok|timeout …`)。
                        ★REGEX に `|` は使えない(区切りと同じ字)。
  sleep:N               N 秒待つ。
  need:NODE|command|REGEX   command の出力が REGEX に合わなければ、そこで止める(`== NEED <NODE> missing`)。--cleanup も流さない。
                        故障を起こす前に置く(課題の設定がまだ無いのに IF を落とし、戻るのを長く待つことがないように)。
  if:NODE|command|REGEX=>手   command の出力が REGEX に合う時だけ、=> の後ろの手を実行する(まだ作っていないトンネルを待たないため)。
  affinity:NODE|TUNNEL|TE_ID|NBR_INTF   NODE の TE トポロジから、ルータ TE_ID のリンクのうち相手のアドレスが NBR_INTF のものの
                        Attribute Flags を読み、NODE の tunnel-te<TUNNEL> のアフィニティ(値/マスク)と突き合わせて判定を出す
                        (`== AFFINITY …` の行。課題が印の値を決めていないので、文字ではなくビット演算で確かめる・BL-293)。
                        アフィニティを設定していないトンネルは 0x0/0xffff として判定する(読み物 g4 §2.3 で実測)。
                        ★`show mpls traffic-eng topology path` は、アフィニティを渡さないと 0x0/0x0(色を見ない)で計算し、
                         `affinity 0x0 mask 0xffff` を渡しても 0x0/0x0 になる(XRd 26.1.1・2026-11-28 実測)。既定のトンネルの代わりには使えない。

★CML のリンク停止は XR が検知しないので、FRR の確認は PLR 自身の IF を shutdown して、故障中の FRR の状態とラベルを見る。
 切り替えにかかった ms では採点しない(実際の断線の時間ではないため・design §33.3 #10)。
"""
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bgpops_probe import apply, session, show, waitfor  # noqa: E402


class Missing(Exception):
    """need の条件に合わなかった(何も変えていないので片付けも要らない)。"""


DEFAULT_AFFINITY = (0x0, 0xFFFF)   # アフィニティを設定していないトンネル(IOS XR の既定)


def link_flags(topo, te_id, nbr):
    """`show mpls traffic-eng topology brief` から、ルータ te_id のリンクのうち相手が nbr のものの Attribute Flags(無ければ None)。"""
    for node in re.split(r"\n(?=IGP Id: )", topo):
        if not re.match(rf"IGP Id: \S+, MPLS TE Id: ?{re.escape(te_id)} ", node):
            continue
        for link in re.split(r"\n(?=\s*[Ll]ink\[\d+\]:)", node):
            if re.search(rf"Nbr Intf Address: ?{re.escape(nbr)}\b", link):
                m = re.search(r"Attribute Flags: ?0x([0-9a-fA-F]+)", link)
                return int(m.group(1), 16) if m else None
    return None


def tunnel_affinity(detail, tunnel):
    """`show mpls traffic-eng tunnels <n> detail` から、ヘッドエンドの tunnel-te<n> の設定のアフィニティ (値, マスク)。
    無ければ None・読めなければ "unparsed"。Config Parameters の行を優先する(上の行は使っている path option のもの)。"""
    m = re.search(rf"Name: tunnel-te{tunnel}\s+Destination:[\s\S]*?(?=\nName: |\Z)", detail)
    if not m:
        return None
    block = m.group(0)
    cp = block.split("Config Parameters:", 1)
    for part in ([cp[1]] if len(cp) > 1 else []) + [block]:
        a = re.search(r"Affinity: ?0x([0-9a-fA-F]+)/0x([0-9a-fA-F]+)", part)
        if a:
            return int(a.group(1), 16), int(a.group(2), 16)
    return "unparsed"


def excludes(flags, aff):
    """アフィニティ (値, マスク) のトンネルが、この印のリンクを計算から落とすか(マスクのビットで値と一致しなければ落とす)。"""
    val, mask = aff
    return (flags & mask) != (val & mask)


def affinity(pid, spec, user, pw):
    node, tunnel, te_id, nbr = spec.split("|")
    sh = session(pid, node, user, pw)
    topo = sh.send("show mpls traffic-eng topology brief", timeout=90)
    detail = sh.send(f"show mpls traffic-eng tunnels {tunnel} detail", timeout=90)
    sh.sh.close()
    flags = link_flags(topo, te_id, nbr)
    aff = tunnel_affinity(detail, tunnel)
    link = f"{te_id}->{nbr}"
    if flags is None:
        print(f"== AFFINITY link {link} not found", flush=True)
        return
    print(f"== AFFINITY link {link} flags 0x{flags:x}")
    if aff is None or aff == "unparsed":
        print(f"== AFFINITY tunnel-te{tunnel} {'not found' if aff is None else 'affinity unparsed'}")
    else:
        print(f"== AFFINITY tunnel-te{tunnel} 0x{aff[0]:x}/0x{aff[1]:x}")
        print(f"== AFFINITY tunnel-te{tunnel} avoids the link: {'yes' if excludes(flags, aff) else 'no'}")
    print(f"== AFFINITY a tunnel with no affinity configured avoids the link: "
          f"{'yes' if excludes(flags, DEFAULT_AFFINITY) else 'no'}", flush=True)


def step(pid, spec, user, pw):
    kind, _, rest = spec.partition(":")
    if kind == "cfg":
        apply(pid, rest, user, pw)
    elif kind == "show":
        show(pid, rest, user, pw)
    elif kind == "wait":
        waitfor(pid, rest, user, pw)
    elif kind == "sleep":
        time.sleep(int(rest))
    elif kind == "affinity":
        affinity(pid, rest, user, pw)
    elif kind == "if":
        cond, _, then = rest.partition("=>")
        node, cmd, rx = cond.split("|", 2)
        sh = session(pid, node, user, pw)
        out = sh.send(cmd, timeout=60)
        sh.sh.close()
        if re.search(rx, out, re.M):
            step(pid, then, user, pw)
    elif kind == "need":
        node, cmd, rx = rest.split("|", 2)
        sh = session(pid, node, user, pw)
        out = sh.send(cmd, timeout=60)
        sh.sh.close()
        if not re.search(rx, out, re.M):
            print(f"== NEED {node} missing: {cmd}", flush=True)
            raise Missing()
    else:
        raise ValueError(f"unknown step {spec}")


def main():
    args = sys.argv[1:]
    if len(args) < 2 or args[1] != "run":
        print(__doc__)
        sys.exit(2)
    pid = args[0]
    user = os.environ.get("LAB_USER") or os.environ.get("NODE_USER")
    pw = os.environ.get("LAB_PASS") or os.environ.get("NODE_PASS")
    steps, cleanup = [], []
    i = 2
    while i < len(args):
        if args[i] == "--step":
            steps.append(args[i + 1])
        elif args[i] == "--cleanup":
            cleanup.append(args[i + 1])
        else:
            print(f"unknown option {args[i]}")
            sys.exit(2)
        i += 2
    missing = False
    try:
        for s in steps:
            step(pid, s, user, pw)
    except Missing:
        missing = True
    finally:
        for s in ([] if missing else cleanup):
            try:
                step(pid, s, user, pw)
            except Exception as e:  # 片付けは続ける
                print(f"== CLEANUP FAILED {s}: {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
