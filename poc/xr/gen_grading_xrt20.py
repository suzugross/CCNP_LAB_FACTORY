#!/usr/bin/env python3
"""XRT-20(M16 の追補 MAP-E・BL-300)の確認(grading.m16e<n>.yml と最終の grading.yml)を組む。確認の中身は CHECKS に 1 か所で持つ。
usage: python3 poc/xr/gen_grading_xrt20.py [問題 ID](リポの根で。既定 XRT-20)。配点= (課題ごとの確認, 最終の確認)。
道具= topologies/mig_probe.py(show:= IOS XE・lx:= Linux)。家 1 のポート= PSID 18・オフセット 4・PSID 8 ビット(A×4096 + 18×16 + j)。"""
import re
import sys

import yaml

PID = sys.argv[1] if len(sys.argv) > 1 else "XRT-20"
P = f"problems/{PID}"
PROBE = f".venv/bin/python topologies/mig_probe.py {PID} run"

MAPADDR = "2001:db8:40c8:1200:0:c633:64c8:12"
PORTS18 = "|".join(str(a * 4096 + 18 * 16 + j) for a in range(1, 16) for j in range(16))


def probe(*steps):
    return PROBE + "".join(f" --step '{s}'" for s in steps)


def show(node, cmd):
    return f"show:{node}:{cmd}"


def lx(node, cmd):
    return f"lx:{node}:{cmd}"


def sec(node, cmd):
    return rf"== SHOW {node}: {re.escape(cmd)}\n(?:(?!== )[\s\S])*?"


def lsec(node, cmd):
    return rf"== LX {node} rc=\d+: {re.escape(cmd)}\n(?:(?!== )[\s\S])*?"


PINGW = f"ping ipv6 {MAPADDR} repeat 2"
PING = f"ping ipv6 {MAPADDR} repeat 5"
CLR = "sudo truncate -s 0 /var/log/websrv.log"
LOG = "cat /var/log/websrv.log"
GET4 = "curl -4 -s -m 8 http://203.0.113.1/small.txt"
GET6 = "curl -6 -s -m 8 http://[2001:db8:f00::1]/small.txt"
GET2 = "sudo mapce2 pc curl -4 -s -m 8 http://203.0.113.1/small.txt"
MKUP = "head -c 1048576 /dev/zero > /tmp/up.bin"
UP = "curl -4 -s -m 25 -T /tmp/up.bin http://203.0.113.1/upload"
BIG = "curl -4 -s -m 25 -o /dev/null -w size=%{size_download} http://203.0.113.1/big.bin"

CHECKS = {
 "m16e1": [
  ("BR1 reaches CE1 at the MAP address of home 1", (10, 25),
   probe(show("BR1", PINGW), show("BR1", PING)),
   [sec("BR1", PING) + r"Success rate is 100 percent"], []),
 ],
 "m16e2": [
  ("H1 reaches SRV over IPv4, seen as the shared address and a port of home 1", (10, 25),
   probe(lx("SRV", CLR), lx("H1", GET4), lx("SRV", LOG)),
   [lsec("H1", GET4) + r"small-ok", lsec("SRV", LOG) + rf"client=198\.51\.100\.200 port=(?:{PORTS18}) "],
   [lsec("SRV", LOG) + r"client=192\.168\."]),
  ("IPv6 between home 1 and SRV stays native", (4, 10),
   probe(lx("SRV", CLR), lx("H1", GET6), lx("SRV", LOG)),
   [lsec("H1", GET6) + r"small-ok", lsec("SRV", LOG) + r"client=2001:db8:40c8:1201::10 "], []),
  ("Home 2 keeps working", (3, 10),
   probe(lx("CE2", GET2)),
   [lsec("CE2", GET2) + r"small-ok"], []),
 ],
 "m16e3": [
  ("H1 uploads 1 MiB to SRV over IPv4 to the end", (10, 25),
   probe(lx("H1", MKUP), lx("H1", UP)),
   [lsec("H1", UP) + r"received 1048576\b"], []),
  ("Downloads from SRV still reach H1 to the end", (3, 5),
   probe(lx("H1", BIG)),
   [lsec("H1", BIG) + r"size=1048576\b"], []),
 ],
}

TITLES = {"m16e1": "M16E-1", "m16e2": "M16E-2", "m16e3": "M16E-3"}


def check(step, name, pts, cmd, rx, nrx):
    c = {"name": f"{TITLES[step]} {name}", "node": "BR1", "exec": "local", "command": cmd, "raw": []}
    c["raw"] += [{"regex": r} for r in rx]
    c["raw"] += [{"not_regex": r} for r in nrx]
    c["points"] = pts
    return c


def dump(path, checks, total):
    body = yaml.safe_dump({"problem": PID, "total_points": total, "checks": checks}, allow_unicode=True, sort_keys=False, width=200)
    open(path, "w", encoding="utf-8").write("# 確認は poc/xr/gen_grading_xrt20.py で組んだ(中身を直したら組み直す)。道具= topologies/mig_probe.py。\n" + body)


def scaled(points, total=100):
    s0 = sum(points)
    raw = [x * total / s0 for x in points]
    out = [int(x) for x in raw]
    order = sorted(range(len(raw)), key=lambda i: raw[i] - out[i], reverse=True)
    for i in order[: total - sum(out)]:
        out[i] += 1
    return out


final = []
for step, rows in CHECKS.items():
    per = scaled([p[0] for _, p, *_ in rows])
    dump(f"{P}/grading.{step}.yml", [check(step, n, pt, cmd, rx, nrx) for (n, pts, cmd, rx, nrx), pt in zip(rows, per)], 100)
    for n, pts, cmd, rx, nrx in rows:
        final.append(check(step, n, pts[1], cmd, rx, nrx))
tot = sum(c["points"] for c in final)
dump(f"{P}/grading.yml", final, tot)
print("final total", tot, "checks", len(final))
