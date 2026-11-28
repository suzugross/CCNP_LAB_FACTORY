#!/usr/bin/env python3
"""BL-289 PoC: XR の素振りを実機(XRd)で行う案。常に起動しておく盤面で、お題ごとに設定を巻き戻せるかを測る。

盤面= problems/_POC-XRDRILLLIVE(XRd 2 台)。設計と結果= problems/_drafts/CLI-DRILL-LIVE.design.md。
資格情報は vault から読む(値は表示しない)。記録は running-config(ユーザの秘密のハッシュを含む)が混じるので
private/cli-drill/live/ に置く(git 除外)。

  drill_live_poc.py base            XR1 の今の running-config を「素の盤面」として控える(最初に 1 回)
  drill_live_poc.py p1              巻き戻し(commit replace)の所要時間と戻り切るか
  drill_live_poc.py p2              解く人が残したセッション(未コミット・確認待ち・exclusive)の後始末
  drill_live_poc.py p2c             P2-c(configure exclusive が残ったまま)のやり直し
  drill_live_poc.py p3              コミットの履歴(同じラベルの繰り返し・履歴を消す手段)
  drill_live_poc.py p5              連続稼働の見張り(30 分おき・96 時間・p5.stop で止まる・記録は p5.log に 1 行ずつ)
"""
import os
import re
import sys
import time

import yaml

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, "topologies"))
from login_probe import Shell, connect  # noqa: E402

PID = os.environ.get("PID", "_POC-XRDRILLLIVE")
OUT = os.path.join(REPO, "private/cli-drill/live")
BASE = os.path.join(OUT, "XR1.base.cfg")
os.makedirs(OUT, exist_ok=True)


def creds():
    from ansible.constants import DEFAULT_VAULT_ID_MATCH
    from ansible.parsing.vault import VaultLib, VaultSecret
    v = VaultLib([(DEFAULT_VAULT_ID_MATCH, VaultSecret(b"CCNP"))])
    d = yaml.safe_load(v.decrypt(open(os.path.join(REPO, "group_vars/all/vault.yml"), "rb").read()))
    return str(d["ansible_user"]), str(d["ansible_ssh_pass"])


USER, PASS = creds()


def ip(node):
    return yaml.safe_load(open(os.path.join(REPO, "topologies/_generated", PID, "mgmt_map.yml")))[node]


class Sess:
    """名前つきのセッション(S= 採点機の側・L= 解く人の役)。送った行と返りを記録に書く。"""

    def __init__(self, name, node="XR1"):
        self.name, self.node = name, node
        self.c = connect(ip(node), USER, PASS)
        self.s = Shell(self.c)

    def send(self, line, timeout=60, until=None, quiet=False):
        t0 = time.time()
        out = self.s.send(line, timeout, until)
        dt = time.time() - t0
        if not quiet:
            log(f"[{self.name}] >>> {line}   ({dt:.1f}s)")
            log(out.strip("\n"))
        return out

    def close(self):
        self.c.close()


LOG = None


def log(msg):
    print(msg, flush=True)
    if LOG:
        LOG.write(msg + "\n")
        LOG.flush()


def clean_running(out):
    """show running-config の出力から、流し直せる設定の行だけを残す(見出し・最終変更の行・end・プロンプトを除く)。"""
    lines = out.split("\n")
    keep, on = [], False
    for ln in lines:
        if "Building configuration" in ln:
            on = True
            continue
        if not on:
            continue
        if ln.strip() == "end":
            break
        if ln.startswith("!!"):
            continue
        keep.append(ln.rstrip())
    return keep


def flatten(lines):
    """字下げの階層を道としてつないだ 1 行 1 文の集合にする(並びの違いを無視して比べる)。"""
    out, stack = set(), []
    for ln in lines:
        if not ln.strip() or ln.strip() in ("!", "exit", "root") or ln.lstrip().startswith("!"):
            continue
        ind = len(ln) - len(ln.lstrip(" "))
        while stack and stack[-1][0] >= ind:
            stack.pop()
        path = " / ".join([p for _, p in stack] + [ln.strip()])
        out.add(path)
        stack.append((ind, ln.strip()))
    # 入れ物だけの行(子を持つ行)は子の道に含まれるので、葉だけを残す
    leaves = {p for p in out if not any(q.startswith(p + " / ") for q in out)}
    return leaves


def running(sess):
    return clean_running(sess.send("show running-config", timeout=120, quiet=True))


def replace(sess, cfg, label):
    """configure → 設定を流す(20 行ずつ)→ commit replace → yes。所要時間と結果を返す。"""
    t0 = time.time()
    sess.send("configure", quiet=True)
    # 一番上の end・exit は流さない(テンプレートの末尾の end が commit replace の前に「未コミットの変更」の問いを出す)
    body = [ln for ln in cfg if ln.strip() and not ln.lstrip().startswith("!") and ln.strip() not in ("end", "exit")]
    errs = []
    for i in range(0, len(body), 20):
        out = sess.send("\n".join(body[i:i + 20]), timeout=60, quiet=True)
        if "Invalid input" in out or re.search(r"^% (?!WARNING: Policy object)", out, re.M):
            errs.append(out)
    t1 = time.time()
    out = sess.send("commit replace", timeout=120, quiet=True)
    if re.search(r"\[no\]:\s*$", out):
        out += sess.send("yes", timeout=180, quiet=True)
    t2 = time.time()
    ok = not re.search(r"(?i)fail|error|% ", out)
    tail = sess.send("end" if ok else "abort", timeout=30, quiet=True)   # 失敗した時は流した分を捨てて EXEC へ
    log(f"== replace[{label}] lines={len(body)} paste={t1 - t0:.1f}s commit={t2 - t1:.1f}s total={t2 - t0:.1f}s ok={ok}")
    if errs:
        log("!! paste errors:\n" + "\n".join(errs)[:3000])
    if not ok:
        log("!! commit output:\n" + out[-3000:])
    if "Uncommitted changes" in tail:
        log("!! end asked about uncommitted changes:\n" + tail)
        sess.send("no", quiet=True)
    return ok, t2 - t0


def compare(sess, want, label):
    have = flatten(running(sess))
    w = flatten(want)
    extra, miss = sorted(have - w), sorted(w - have)
    same = not extra and not miss
    log(f"== compare[{label}] same={same} extra={len(extra)} missing={len(miss)}")
    for p in extra[:40]:
        log(f"   + {p}")
    for p in miss[:40]:
        log(f"   - {p}")
    return same


def base_cfg():
    return [ln.rstrip("\n") for ln in open(BASE, encoding="utf-8")]


# お題 B の盤面= 素の盤面に IS-IS・BGP・Loopback を足したもの(set-overload-bit は「同じ形の置き換えは rollback で戻らない」の確かめ)
EXTRA_B = """interface Loopback40
 description DRILL-B
 ipv4 address 10.40.40.40 255.255.255.255
!
router isis DRILL
 set-overload-bit
 is-type level-2-only
 net 49.0001.0000.0000.0001.00
 address-family ipv4 unicast
  metric-style wide
 !
 interface Loopback0
  passive
  address-family ipv4 unicast
  !
 !
 interface GigabitEthernet0/0/0/0
  point-to-point
  address-family ipv4 unicast
  !
 !
!
router bgp 65000
 bgp router-id 10.255.0.1
 address-family ipv4 unicast
 !
 neighbor 10.255.0.2
  remote-as 65000
  update-source Loopback0
  address-family ipv4 unicast
  !
 !
!""".split("\n")

# 解く人の残しそうな汚れ(同じ形の置き換え・口の停止・名前の変更・新しい口・既存の行の削除)
DIRT = [
    "router isis DRILL set-overload-bit on-startup wait-for-bgp",
    "interface Loopback99 ipv4 address 10.99.99.99 255.255.255.255",
    "interface GigabitEthernet0/0/0/1 shutdown",
    "no interface GigabitEthernet0/0/0/0 description",
    "hostname DIRTY",
    "router bgp 65000 neighbor 10.255.0.2 description dirt",
]


def commit_lines(sess, lines, extra="commit"):
    sess.send("configure", quiet=True)
    for ln in lines:
        sess.send(ln, quiet=True)
    out = sess.send(extra, timeout=120)
    sess.send("end", quiet=True)
    return out


def cmd_base():
    s = Sess("S")
    cfg = running(s)
    with open(BASE, "w", encoding="utf-8") as fh:
        fh.write("\n".join(cfg) + "\n")
    log(f"saved {BASE} ({len(cfg)} lines)")
    s.send("show configuration commit list", timeout=60)


def cmd_p1():
    s = Sess("S")
    A = base_cfg()
    B = A + EXTRA_B
    for rnd in range(1, 4):
        log(f"\n######## round {rnd}")
        replace(s, B, f"B r{rnd}")
        compare(s, B, f"after B r{rnd}")
        commit_lines(s, DIRT)
        s.close()
        s = Sess("S")   # hostname を変えたのでつなぎ直す(プロンプトが変わる)
        replace(s, A, f"A r{rnd}")
        compare(s, A, f"after A r{rnd}")
        s.send("show running-config router isis", timeout=30)
    s.send("show configuration commit list", timeout=60)


def sessions(s):
    out = s.send("show configuration sessions", timeout=30)
    return re.findall(r"^(\S{8}-\S{8}-\S{8})\s", out, re.M)


def cmd_p2():
    A = base_cfg()
    B = A + EXTRA_B
    s = Sess("S")
    replace(s, A, "A start")

    log("\n######## P2-a: 解く人が未コミットの変更を開いたまま")
    L = Sess("L")
    L.send("configure")
    L.send("interface Loopback77 ipv4 address 10.77.77.77 255.255.255.255")
    sessions(s)
    replace(s, B, "B while L dirty")
    out = L.send("commit", timeout=120)
    if re.search(r"\[no\]:\s*$|\[yes\]", out):
        L.send("no")
    L.send("end")
    L.send("show running-config interface Loopback77")
    L.close()

    log("\n######## P2-a2: 片付けてから(clear configuration sessions)")
    replace(s, A, "A")
    L = Sess("L")
    L.send("configure")
    L.send("interface Loopback77 ipv4 address 10.77.77.77 255.255.255.255")
    ids = sessions(s)
    s.send("clear configuration sessions ?", timeout=30)
    for sid in ids:
        s.send(f"clear configuration sessions {sid}", timeout=30)
    sessions(s)
    replace(s, B, "B after clear")
    L.send("commit", timeout=120)
    L.send("end")
    L.send("show running-config interface Loopback77")
    L.close()

    log("\n######## P2-b: 確認待ちのコミット(commit confirmed)が残ったまま")
    replace(s, A, "A")
    L = Sess("L")
    L.send("configure")
    L.send("interface Loopback78 ipv4 address 10.78.78.78 255.255.255.255")
    L.send("commit confirmed 300", timeout=120)
    sessions(s)
    s.send("show configuration commit list", timeout=30)
    replace(s, B, "B while trial")
    ids = sessions(s)
    for sid in ids:
        s.send(f"clear configuration sessions {sid}", timeout=30)
    sessions(s)
    replace(s, B, "B after clear (trial)")
    s.send("show running-config interface Loopback78", timeout=30)
    L.send("show configuration commit list", timeout=30)
    L.send("end")
    L.close()
    s.send("show configuration commit list", timeout=30)

    log("\n######## P2-b2: 確認待ちのまま解く人のセッションが切れた")
    replace(s, A, "A")
    L = Sess("L")
    L.send("configure")
    L.send("interface Loopback79 ipv4 address 10.79.79.79 255.255.255.255")
    L.send("commit confirmed 60", timeout=120)
    L.close()
    time.sleep(3)
    sessions(s)
    ok, _ = replace(s, B, "B after L dropped (trial)")
    if not ok:
        s.send("rollback configuration last 1", timeout=120)
        replace(s, B, "B after rollback last 1")
    s.send("show running-config interface Loopback79", timeout=30)

    log("\n######## P2-c: configure exclusive が残ったまま")
    replace(s, A, "A")
    L = Sess("L")
    L.send("configure exclusive")
    sessions(s)
    replace(s, B, "B while exclusive")
    ids = sessions(s)
    for sid in ids:
        s.send(f"clear configuration sessions {sid}", timeout=30)
    replace(s, B, "B after clear (exclusive)")
    L.send("end")
    L.close()
    replace(s, A, "A end")
    compare(s, A, "final A")


def cmd_p3():
    A = base_cfg()
    s = Sess("S")
    replace(s, A, "A start")
    s.send("show configuration commit list", timeout=30)
    log("\n######## P3-a: 同じラベルの繰り返し")
    commit_lines(s, ["interface Loopback42 ipv4 address 10.42.42.42 255.255.255.255"], "commit label DRILL-1 comment add lo42")
    replace(s, A, "A")
    commit_lines(s, ["interface Loopback42 ipv4 address 10.42.42.42 255.255.255.255"], "commit label DRILL-1 comment add lo42")
    s.send("show configuration commit list", timeout=30)
    log("\n######## P3-b: 履歴を消す手段")
    s.send("clear configuration commits ?", timeout=30)
    s.send("clear configuration commits oldest ?", timeout=30)
    s.send("clear configuration commits diskspace ?", timeout=30)


def cmd_p2c():
    """P2-c のやり直し(初回は P2-b2 の確認待ちが残っていて configure exclusive に入れなかった)。"""
    A = base_cfg()
    B = A + EXTRA_B
    s = Sess("S")
    replace(s, A, "A start")
    L = Sess("L")
    L.send("configure exclusive")
    L.send("interface Loopback81 ipv4 address 10.81.81.81 255.255.255.255")
    sessions(s)
    replace(s, B, "B while exclusive")
    for sid in sessions(s):
        s.send(f"clear configuration sessions {sid}", timeout=30)
    replace(s, B, "B after clear (exclusive)")
    compare(s, B, "B after clear (exclusive)")
    L.send("commit", timeout=60)
    L.close()
    replace(s, A, "A end")
    compare(s, A, "final A")


def cmd_p5():
    """連続稼働の見張り。30 分おきに両機へログインし、XR1 で B → A の巻き戻しを 1 往復して 1 行ずつ記録する。
    96 時間で終わる。private/cli-drill/live/p5.stop を置けば次の回で止まる。"""
    A = base_cfg()
    B = A + EXTRA_B
    path = os.path.join(OUT, "p5.log")
    stop = os.path.join(OUT, "p5.stop")
    t_end = time.time() + 96 * 3600
    while time.time() < t_end and not os.path.exists(stop):
        row = [time.strftime("%Y-%m-%dT%H:%M:%S")]
        for node in ("XR1", "XR2"):
            try:
                t0 = time.time()
                s = Sess("S", node)
                up = re.search(r"uptime is (.+)", s.send("show version", timeout=60, quiet=True))
                row.append(f"{node} login={time.time() - t0:.1f}s up={up.group(1).strip() if up else '?'}")
                if node == "XR1":
                    ok1, t1 = replace(s, B, "p5 B")
                    same1 = compare(s, B, "p5 B")
                    ok2, t2 = replace(s, A, "p5 A")
                    same2 = compare(s, A, "p5 A")
                    row.append(f"replace B={t1:.1f}s/{ok1 and same1} A={t2:.1f}s/{ok2 and same2}")
                s.close()
            except Exception as e:  # noqa: BLE001 — 見張りは止めずに記録する
                row.append(f"{node} ERROR {type(e).__name__}: {e}")
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("  ".join(row) + "\n")
        time.sleep(1800)


def main():
    global LOG
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    fn = {"base": cmd_base, "p1": cmd_p1, "p2": cmd_p2, "p2c": cmd_p2c, "p3": cmd_p3, "p5": cmd_p5}.get(cmd)
    if not fn:
        print(__doc__)
        return 2
    LOG = open(os.path.join(OUT, f"{cmd}-{time.strftime('%Y%m%d-%H%M%S')}.log"), "w", encoding="utf-8")
    fn()
    return 0


if __name__ == "__main__":
    sys.exit(main())
