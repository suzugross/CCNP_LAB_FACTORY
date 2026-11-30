#!/usr/bin/env python3
"""採点機から IPv6 への移行(NAT・NAT64・MAP-T)と BGP のオリジン検証を確かめる道具(BL-257 XR トラック M16・XRT-19)。

採点のチェックで `exec: local` を指定して使う(行き先は管理 IF・資格情報は LAB_USER / LAB_PASS、無ければ NODE_USER / NODE_PASS)。
書いた順に 1 手ずつ進め、途中で失敗しても --cleanup は必ず最後まで流す。

使い方:
  mig_probe.py <ID> run [--step '<手>']… [--cleanup '<手>']…
手(te_probe.py の手はそのまま使える= cfg:・show:・wait:・sleep:・need:・if:。次を足す):
  tcp:NODE|宛先|ポート|秒    IOS の NODE から telnet で TCP をつなぎに行き、秒数だけ放っておく(背景で動く)。
                           つながらなくても SYN は出るので、途中の変換の表や届き先の ACL の数に残る。
  lx:NODE:command         Linux の NODE でコマンドを流して出力を出す(`== LX <NODE> rc=<n>: <command>` の後に続ける)。

ICMP にはポートが無く、変換では識別子がその代わりになる。MAP-T の BR では echo が落ちた(理由は未確認・design §34.3 #6)ので、
MAP-T の確認には TCP を使う。
"""
import os
import re
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bgpops_probe import session  # noqa: E402
from login_probe import connect, mgmt_ip  # noqa: E402
import te_probe  # noqa: E402


def lx(pid, spec, user, pw):
    node, _, cmd = spec.partition(":")
    try:
        c = connect(mgmt_ip(pid, node), user, pw)
        _, out, err = c.exec_command(cmd, timeout=90)
        rc = out.channel.recv_exit_status()
        body = (out.read() + err.read()).decode("utf-8", "replace").strip()
        c.close()
        print(f"== LX {node} rc={rc}: {cmd}\n{body}", flush=True)
    except Exception as e:
        print(f"== LX {node} FAILED: {cmd}: {type(e).__name__}: {e}", flush=True)


def tcp(pid, spec, user, pw):
    """IOS の端末から telnet を打ち、秒数だけ待ってから閉じる(背景)。"""
    node, dst, port, secs = spec.split("|")

    def run():
        try:
            c = connect(mgmt_ip(pid, node), user, pw)
            sh = c.invoke_shell(width=250, height=1000)
            time.sleep(2)
            sh.send(f"telnet {dst} {port}\n")
            time.sleep(int(secs))
            c.close()
        except Exception as e:
            print(f"== TCP {node} FAILED: {type(e).__name__}: {e}", flush=True)

    t = threading.Thread(target=run, daemon=True)
    t.start()
    time.sleep(1)
    print(f"== TCP {node}: telnet {dst} {port} (background, {secs} s)", flush=True)


def step(pid, spec, user, pw):
    kind, _, rest = spec.partition(":")
    if kind == "tcp":
        tcp(pid, rest, user, pw)
    elif kind == "lx":
        lx(pid, rest, user, pw)
    else:
        te_probe.step(pid, spec, user, pw)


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
    except te_probe.Missing:
        missing = True
    finally:
        for s in ([] if missing else cleanup):
            try:
                step(pid, s, user, pw)
            except Exception as e:
                print(f"== CLEANUP FAILED {s}: {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
