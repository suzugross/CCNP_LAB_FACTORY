#!/usr/bin/env python3
"""BL-289 PoC P6: XR トラックで XRv9000 に入れていた模範解の設定を XRd に流し、弾かれる行を数える。

模範解のスクリプト(poc/xr/solve_xrt*.sh)の写しを作り、接続先の表(mgmt_map)を差し替えて流す:
対象の機器(XRv9000 だった機器)= PoC の XRd(XR1)・ほかの機器= 127.0.0.1(つながらない= 流れない)。
各スクリプトの前に XR1 を素の盤面へ commit replace で戻す。SSH の道具は xrsh.py の代わりに、全部の行と返りを記録し、
commit が失敗したら `show configuration failed` を取る版(このファイルを --sh で呼ぶ)を使う。

  drill_live_p6.py run-init       各学習ラボのその機器の初めの設定を先に入れてから流す(模範解は初めの設定に依る)
  drill_live_p6.py run            全部の対象を流して private/cli-drill/live/p6-<日時>.log に記録し、まとめを出す
  drill_live_p6.py --sh <host> 'line' …   (スクリプトから呼ばれる側)
"""
import os
import re
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(REPO, "private/cli-drill/live")
# (スクリプト, XRd に向ける機器)。XRT-02・06 は管理 IP を引数で受ける形。XRT-01(M0・M1)はコンソール経由で
# コミットの履歴の仕込みに依るので外す(M0・M1 の型は P1〜P3 で見た)。
ARG_IP = {"solve_xrt02.sh", "solve_xrt06.sh"}
STEP_ALL = {"solve_xrt17.sh", "solve_xrt18.sh"}   # 課題の段を引数で受ける形(all= 全部)
XRV_LINKS = ["MgmtEth0/RP0/CPU0/0", "donotuse1", "donotuse2"] + [f"GigabitEthernet0/0/0/{i}" for i in range(8)]
TARGETS = [
    ("solve_xrt02.sh", "XR01"), ("solve_xrt06.sh", "XR01"),
    ("solve_xrt09.sh", "XR01"), ("solve_xrt10.sh", "XR01"), ("solve_xrt11.sh", "XR01"),
    ("solve_xrt11.sh", "XR03"), ("solve_xrt14.sh", "XR01"), ("solve_xrt17.sh", "PE1"),
    ("solve_xrt18.sh", "PE1"),
]


def sh_mode(argv):
    """xrsh.py と同じ使い方。全部を P6LOG に書き、commit の失敗は show configuration failed を取る。"""
    import paramiko
    host, lines = argv[0], argv[1:]
    logf = open(os.environ["P6LOG"], "a", encoding="utf-8")
    if host == "127.0.0.1":
        return 0
    prompt = re.compile(r"(\n|^)[\w/.:\-()]+[#>]\s*$")
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(host, username=os.environ["NODE_USER"], password=os.environ["NODE_PASS"],
              look_for_keys=False, allow_agent=False, timeout=15)
    ch = c.invoke_shell(width=250, height=1000)

    def read(timeout=60):
        buf, t0 = "", time.time()
        while time.time() - t0 < timeout:
            if ch.recv_ready():
                buf += ch.recv(65535).decode("utf-8", "replace")
                if prompt.search(buf.replace("\r", "")) or re.search(r"\[(cancel|no|yes)\]:\s*$", buf):
                    time.sleep(0.3)
                    if not ch.recv_ready():
                        return buf.replace("\r", "")
            else:
                time.sleep(0.1)
        return buf.replace("\r", "") + "\n!! timeout"

    read(20)
    ch.send("terminal length 0\n")
    read(10)
    for ln in lines:
        ch.send(ln + "\n")
        out = read(120)
        logf.write(f">>> {ln}\n{out}\n")
        if "Invalid input" in out or re.search(r"^% (?!WARNING: Policy object|No such configuration item)", out, re.M):
            print(f"!!% {ln}: " + " | ".join(x for x in out.split("\n") if x.startswith("%")))
        if "Failed to commit" in out:
            ch.send("show configuration failed\n")
            f = read(60)
            logf.write(f">>> show configuration failed\n{f}\n")
            print("!!% FAILED-COMMIT: " + " | ".join(x.strip() for x in f.split("\n")[2:-1] if x.strip())[:1500])
        if re.search(r"Uncommitted changes found.*\[cancel\]:\s*$", out, re.S):
            ch.send("no\n")
            read(20)
    c.close()
    return 0


def initial_cfg(script, node, base):
    """その学習ラボの、その機器の初めの設定(XRv9000 の口の名前で描く)＋素の盤面の管理まわり(口の設定は除く)。"""
    import jinja2
    lab = "XRT-" + re.search(r"xrt(\d+)", script).group(1)
    path = os.path.join(REPO, "problems", lab, "initial", f"{node}.cfg.j2")
    if not os.path.exists(path):
        return None
    body = jinja2.Template(open(path, encoding="utf-8").read()).render(links=XRV_LINKS)
    keep, skip = [], False
    for ln in base:
        if ln and not ln.startswith(" ") and not ln.startswith("!"):
            skip = bool(re.match(r"interface (Loopback|GigabitEthernet)", ln))
        if not skip:
            keep.append(ln)
    return keep + [ln for ln in body.split("\n") if not ln.startswith("!!")]


def run(init=False):
    sys.path.insert(0, os.path.join(REPO, "poc/xr"))
    import drill_live_poc as d
    stamp = time.strftime("%Y%m%d-%H%M%S")
    log = os.path.join(OUT, f"p6-{stamp}.log")
    d.LOG = open(os.path.join(OUT, f"p6-replace-{stamp}.log"), "w", encoding="utf-8")
    env = dict(os.environ, NODE_USER=d.USER, NODE_PASS=d.PASS, P6LOG=log)
    xrd = d.ip("XR1")
    base = d.base_cfg()
    work = os.path.join(OUT, "p6-work")
    os.makedirs(work, exist_ok=True)
    summary = []
    for script, node in TARGETS:
        s = d.Sess("S")
        cfg = initial_cfg(script, node, base) if init else None
        ok, _ = d.replace(s, cfg or base, f"{'initial' if cfg else 'base'} before {script} {node}")
        s.close()
        if not ok:
            print(f"== {script} {node}: SKIPPED (the starting config did not commit)", flush=True)
            continue
        src = open(os.path.join(REPO, "poc/xr", script), encoding="utf-8").read()
        nodes = set(re.findall(r'ipof\s+"?(\w+)"?\)', src)) | set(re.findall(r'\bip\s+"?(\w+)"?\)', src))
        mapf = os.path.join(work, f"{script}.{node}.map.yml")
        with open(mapf, "w") as fh:
            for n in sorted(nodes | {node}):
                fh.write(f"{n}: {xrd if n == node else '127.0.0.1'}\n")
        body = re.sub(r'cd "\$\(dirname "\$0"\)/\.\./\.\."', f"cd {REPO}", src)
        body = re.sub(r"topologies/_generated/\$\{PID:-[^}]*\}/mgmt_map\.yml", mapf, body)
        body = body.replace("topologies/_generated/$PID/mgmt_map.yml", mapf)
        body = body.replace("poc/xr/xrsh.py", f"{os.path.abspath(__file__)} --sh")
        tmp = os.path.join(work, f"{script}.{node}.sh")
        open(tmp, "w").write(body)
        with open(log, "a") as fh:
            fh.write(f"\n########## {script} {node} → XRd\n")
        t0 = time.time()
        argv = ["bash", tmp] + ([xrd] if script in ARG_IP else []) + (["all"] if script in STEP_ALL else [])
        p = subprocess.run(argv, cwd=REPO, env=env, capture_output=True, text=True, timeout=1800)
        errs = [x for x in p.stdout.split("\n") if x.startswith("!!%")]
        summary.append((script, node, errs, time.time() - t0))
        print(f"== {script} {node}: {len(errs)} error lines ({time.time() - t0:.0f}s)", flush=True)
        for e in errs:
            print("   " + e[:600], flush=True)
        if p.returncode:
            print(f"   (exit {p.returncode}) {p.stderr[-500:]}", flush=True)
    s = d.Sess("S")
    d.replace(s, base, "base end")
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--sh":
        sys.exit(sh_mode(sys.argv[2:]))
    if len(sys.argv) > 1 and sys.argv[1] == "run":
        sys.exit(run())
    if len(sys.argv) > 1 and sys.argv[1] == "run-init":   # 学習ラボの初めの設定を先に入れてから流す(2 巡目)
        sys.exit(run(init=True))
    print(__doc__)
