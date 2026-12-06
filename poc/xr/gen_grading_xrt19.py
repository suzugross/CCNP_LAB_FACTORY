#!/usr/bin/env python3
"""XRT-19 と XRT-21 の確認(grading.<課題>.yml と最終の grading.yml)を組む。確認の中身は CHECKS に 1 か所で持つ。
usage: python3 poc/xr/gen_grading_xrt19.py [問題 ID](リポの根で。既定 XRT-19。複製 _E2E-XRT19L にも出せる)。配点= (課題ごとの確認, 最終の確認)。
2026-12-06 BL-301 で単元 M16 を割った: XRT-19= M16-1〜M16-3(移行)・XRT-21= 元の M16-4〜M16-6 を M17-1〜M17-3 として(オリジン検証)。
CHECKS の鍵は元の XRT-19 の課題 ID のまま(m16t4〜6 は XRT-21 の m17t1〜3 へ PLAN で写す)。最終の配点は合計 100 に割り振り直す。
CE6 の形は problem.yml で決まる: node_image_families の CE6 が ubuntu なら Linux の CE(BL-299・`sudo mapce …` で見る)、無ければ IOL の数えるだけの役。
正規表現の文言は実機の記録から採った(poc/xr/expXRT19-*.log・design §34)。道具= topologies/mig_probe.py。"""
import re
import sys

import yaml

PID = sys.argv[1] if len(sys.argv) > 1 else "XRT-19"
P = f"problems/{PID}"
PROBE = f".venv/bin/python topologies/mig_probe.py {PID} run"
LINUX_CE6 = (yaml.safe_load(open(f"{P}/problem.yml", encoding="utf-8")).get("node_image_families") or {}).get("CE6") == "ubuntu"


def probe(*steps, cleanup=()):
    return PROBE + "".join(f" --step '{s}'" for s in steps) + "".join(f" --cleanup '{s}'" for s in cleanup)


def show(node, cmd):
    return f"show:{node}:{cmd}"


def sec(node, cmd):
    """`== SHOW <node>: <cmd>` の出力の塊だけに当てる正規表現の頭(次の `== ` まで)。"""
    return rf"== SHOW {node}: {re.escape(cmd)}\n(?:(?!== )[\s\S])*?"


def lx(node, cmd):
    return f"lx:{node}:{cmd}"


def lsec(node, cmd):
    """`== LX <node> rc=<n>: <cmd>` の出力の塊(mig_probe の lx: の手)。"""
    return rf"== LX {node} rc=\d+: {re.escape(cmd)}\n(?:(?!== )[\s\S])*?"


# ---- 共通の語 ----
NATX = r"198\.51\.100\.(?:6[5-9]|7[0-8])"          # CGN のプール
N64X = r"198\.51\.100\.(?:8[1-9]|9[0-4])"          # NAT64 のプール
PING = "ping 203.0.113.1 repeat 5"
PINGV6 = "ping www.lab.example repeat 5"
V_TAB = "show bgp origin-as validity"
P25 = "show bgp ipv4 unicast 203.0.113.128/25"
P26 = "show bgp ipv4 unicast 192.0.2.192/26"
NOTF = "show bgp ipv4 unicast 10.99.0.0/16"
P129 = "ping 203.0.113.129 count 5"
NBR = "show bgp ipv4 unicast neighbors 10.0.102.2 routes"
V49 = "show bgp ipv6 unicast 2001:db8:f00:8000::/49"
V48 = "show bgp ipv6 unicast 2001:db8:f00::/48"
PV6 = "ping 2001:db8:f00:8000::1 count 5"
NATTAB = "show ip nat translations"
CLR = "clear ipv6 access-list MAP-COUNT"
ACL = "show ipv6 access-list MAP-COUNT"
CE6L1 = r"permit tcp any host 2001:DB8:200:2B:0:C633:6465:3"
CE6L3 = r"permit ipv6 any 2001:DB8:200::/57"
# Linux の CE6(BL-299)。数は raw の PREROUTING(Jool より先)で数える。行の形= `<数>  <説明>`(mapce count)。TCP は SYN だけを数える。
# PC の nc に -N は付けない(入力の終わりで書き込みを閉じ、バナーが出ない回がある・E2E で実発)。X1 に LASTACK が残るのは XRd が FIN のチェックサムを壊すため(XRT19-LINUX-CE §3.1)
MCLR, MCNT = "sudo mapce clear", "sudo mapce count"
MAPROW = r"^\s*[1-9]\d*\s+TCP SYN to 2001:db8:200:2b:0:c633:6465:3 \(this CE\)"
RESTROW = r"^\s*[1-9]\d*\s+the rest of 2001:db8:200::/57"
PCSSH = "sudo mapce pc timeout 6 nc -v 203.0.113.1 22 < /dev/null"
CE6PING = "sudo mapce wan ping -c 5 -W 1 2001:db8:64::cb00:7101"


# warm= 最初の ping は ARP と表の立ち上がりで落ちることがあるので、2 発の暖機の後に 5 発で確かめる
WARMH = show("H1", "ping 203.0.113.1 repeat 2")
WARMC = show("CPE2", "ping 203.0.113.1 repeat 2")

CHECKS = {
 "m16t1": [
  ("H1 and CPE2 reach 203.0.113.1", (6, 6),
   probe(WARMH, WARMC, show("H1", PING), show("CPE2", PING)),
   [sec("H1", PING) + r"Success rate is 100 percent", sec("CPE2", PING) + r"Success rate is 100 percent"], []),
  ("CGN1 translates to the pool and keeps no destination in the table", (4, 4),
   probe(WARMH, WARMC, "tcp:CPE2|203.0.113.1|23|15", "sleep:4", show("CGN1", NATTAB)),
   [sec("CGN1", NATTAB) + rf"icmp\s+{NATX}:\d+\s+100\.64\.0\.11:\d+\s+---\s+---",
    sec("CGN1", NATTAB) + rf"tcp\s+{NATX}:\d+\s+100\.64\.0\.12:\d+\s+---\s+---"],
   [rf"(?m)^(?:icmp|tcp|udp)\s+\S+\s+100\.64\.\d+\.\d+:\d+\s+(?!---)\S"]),
  ("CGN1 runs the CGN mode, pairs each subscriber with one address, and limits an address to 60 subscribers", (4, 4),
   probe(show("CGN1", "show running-config | include ip nat settings")),
   [r"ip nat settings mode cgn", r"ip nat settings pap limit 60\b"], []),
  ("The pool is advertised, and 100.64.0.0/10 is not", (1, 1),
   probe(show("PE1", "show bgp ipv4 unicast 198.51.100.64/28"), show("X1", "show ip bgp"), show("PE1", "show bgp ipv4 unicast")),
   [sec("PE1", "show bgp ipv4 unicast 198.51.100.64/28") + r"10\.255\.0\.2"],
   [r"100\.64\.\d+\.\d+"]),
 ],
 "m16t2": [
  ("V6H reaches www.lab.example by name", (8, 8),
   probe(show("V6H", "ping www.lab.example repeat 2"), show("V6H", PINGV6)),
   [sec("V6H", PINGV6) + r"Success rate is 100 percent"], []),
  ("XLAT1 translates with the DNS64 prefix and the IPv4 pool", (4, 4),
   probe(show("V6H", "ping www.lab.example repeat 2"), show("XLAT1", "show nat64 translations"), show("XLAT1", "show nat64 prefix stateful global")),
   [sec("XLAT1", "show nat64 translations") + rf"{N64X}:\d+\s+\[2001:db8:b::20\]",
    r"Global Stateful Prefix: is valid, 2001:DB8:64::/96"], []),
  ("Only V6H is translated, and the pool is advertised", (3, 3),
   probe(show("V6H", "ping www.lab.example repeat 2"), show("V6H", PINGV6),
         lx("CE6", CE6PING) if LINUX_CE6 else show("CE6", "ping 2001:db8:64::cb00:7101 repeat 5"),
         show("PE1", "show bgp ipv4 unicast 198.51.100.80/28")),
   [sec("V6H", PINGV6) + r"Success rate is 100 percent",
    (lsec("CE6", CE6PING) + r"100% packet loss") if LINUX_CE6 else (sec("CE6", "ping 2001:db8:64::cb00:7101 repeat 5") + r"Success rate is 0 percent"),
    sec("PE1", "show bgp ipv4 unicast 198.51.100.80/28") + r"10\.255\.0\.3"], []),
 ],
 "m16t3": ([
  ("A PC in the home behind CE6 reaches X1 through the customer edge and the border relay", (10, 10),
   probe(lx("CE6", PCSSH)),
   [lsec("CE6", PCSSH) + r"SSH-2\.0-"], []),
  ("TCP port 5510 of 198.51.100.101 arrives at the MAP address of the CE on CE6, and only there", (8, 8),
   probe(lx("CE6", MCLR), "tcp:X1|198.51.100.101|5510|12", "sleep:9", lx("CE6", MCNT)),
   ["(?m)" + lsec("CE6", MCNT) + MAPROW], ["(?m)" + lsec("CE6", MCNT) + RESTROW]),
  ("Port 6000 of 198.51.100.101 goes to another customer edge", (6, 6),
   probe(lx("CE6", MCLR), "tcp:X1|198.51.100.101|6000|12", "sleep:9", lx("CE6", MCNT)),
   ["(?m)" + lsec("CE6", MCNT) + RESTROW], ["(?m)" + lsec("CE6", MCNT) + MAPROW]),
 ] if LINUX_CE6 else [
  ("TCP port 5510 of 198.51.100.101 arrives at the MAP address of the CE on CE6, and only there", (12, 12),
   probe(show("CE6", CLR), "tcp:X1|198.51.100.101|5510|12", "sleep:9", show("CE6", ACL)),
   [sec("CE6", ACL) + CE6L1 + r" \([1-9]\d* match"],
   [sec("CE6", ACL) + CE6L3 + r" \([1-9]\d* match"]),
  ("Port 6000 of 198.51.100.101 goes to another customer edge", (8, 8),
   probe(show("CE6", CLR), "tcp:X1|198.51.100.101|6000|12", "sleep:9", show("CE6", ACL)),
   [sec("CE6", ACL) + CE6L3 + r" \([1-9]\d* match"],
   [sec("CE6", ACL) + CE6L1 + r" \([1-9]\d* match"]),
 ]),
 "m16t4": [
  ("PE1 is connected to the RPKI cache with the required timers", (4, 4),
   probe(show("PE1", "show bgp rpki server summary"), show("PE1", "show bgp rpki server 10.0.50.10")),
   [r"10\.0\.50\.10\s+TCP:8282\s+ESTAB", r"Refresh\s+time: 60 seconds", r"Purge time:\s+300 seconds"], []),
  ("The states of the IPv4 routes are computed (valid, invalid and not-found)", (6, 6),
   probe(show("PE1", V_TAB)),
   [r"(?m)^I\*[> ]?\s+203\.0\.113\.128/25\s", r"(?m)^I\*[> ]?\s+192\.0\.2\.192/26\s",
    r"(?m)^V\*[> ]?\s+192\.0\.2\.0/24\s", r"(?m)^N\*[> ]?\s+10\.99\.0\.0/16\s"], []),
  ("The invalid routes stay in the table but are not selected", (3, 3),
   probe(show("PE1", P25), show("PE1", P26)),
   [sec("PE1", P25) + r"no best path[\s\S]*?Origin-AS validity: invalid",
    sec("PE1", P26) + r"no best path[\s\S]*?Origin-AS validity: invalid"], []),
  ("Routes with no authorization are used, and PE1 reaches 203.0.113.129", (2, 2),
   probe(show("PE1", NOTF), show("PE1", P129)),
   [sec("PE1", NOTF) + r"best #\d", sec("PE1", P129) + r"Success rate is 100 percent"], []),
 ],
 "m16t5": [
  ("PE1 prefers another path to the routes of X2 that cannot be checked", (3, 3),
   probe(show("PE1", NOTF)),
   [sec("PE1", NOTF) + r"10\.0\.101\.2 from 10\.0\.101\.2[\s\S]*?localpref 100, valid, external, best", sec("PE1", NOTF) + r"10\.0\.102\.2 from 10\.0\.102\.2[\s\S]*?localpref 80,"], []),
  ("PE1 drops the invalid routes from X2 and keeps the other routes of X2", (4, 4),
   probe(show("PE1", NBR)),
   [sec("PE1", NBR) + r"192\.0\.2\.0/24\s", sec("PE1", NBR) + r"10\.99\.0\.0/16\s"],
   [sec("PE1", NBR) + r"203\.0\.113\.128/25", sec("PE1", NBR) + r"192\.0\.2\.192/26"]),
  ("The invalid routes that came through X1 are still in the table", (3, 3),
   probe(show("PE1", P25), show("PE1", P26)),
   [sec("PE1", P25) + r"10\.0\.101\.2 from 10\.0\.101\.2[\s\S]*?Origin-AS validity: invalid",
    sec("PE1", P26) + r"10\.0\.101\.2 from 10\.0\.101\.2[\s\S]*?Origin-AS validity: invalid"], []),
  ("CGN1 and XLAT1 show the result of the check for the routes of PE1", (5, 5),
   probe(show("CGN1", "show ip bgp"), show("CGN1", "show ip bgp 10.99.0.0/16"), show("XLAT1", "show ip bgp"), show("XLAT1", "show ip bgp 192.0.2.0/24")),
   [sec("CGN1", "show ip bgp") + r"\nV\*>i\s+192\.0\.2\.0\s",
    sec("CGN1", "show ip bgp") + r"\nN\*>i\s+10\.99\.0\.0/16\s",
    sec("XLAT1", "show ip bgp") + r"\nV\*>i\s+192\.0\.2\.0\s",
    sec("CGN1", "show ip bgp 10.99.0.0/16") + r"0x4300:0:1", sec("XLAT1", "show ip bgp 192.0.2.0/24") + r"0x4300:0:0"], []),
 ],
 "m16t6": [
  ("PE1 reaches 2001:db8:f00:8000::1", (8, 8),
   probe(show("PE1", PV6)), [sec("PE1", PV6) + r"Success rate is 100 percent"], []),
  ("The route toward X2 is in the table, invalid and not selected", (7, 7),
   probe(show("PE1", V49)),
   [sec("PE1", V49) + r"no best path[\s\S]*?Origin-AS validity: invalid"], []),
  ("IPv4 is checked as before, and the IPv6 route of X1 is selected", (5, 5),
   probe(show("PE1", V_TAB), show("PE1", P129), show("PE1", V48)),
   [r"(?m)^I\*[> ]?\s+203\.0\.113\.128/25\s", sec("PE1", P129) + r"Success rate is 100 percent",
    sec("PE1", V48) + r"best #\d[\s\S]*?Origin-AS validity: valid"], []),
 ],
}

# 問題ごとの課題= {出す課題 ID: (CHECKS の鍵, 表示の番号)}
PLAN = {
 "transition": {"m16t1": ("m16t1", "M16-1"), "m16t2": ("m16t2", "M16-2"), "m16t3": ("m16t3", "M16-3")},
 "rov": {"m17t1": ("m16t4", "M17-1"), "m17t2": ("m16t5", "M17-2"), "m17t3": ("m16t6", "M17-3")},
}
STEPS = PLAN["rov" if PID.replace("-", "").startswith("XRT21") else "transition"]


def check(title, name, pts, cmd, rx, nrx):
    c = {"name": f"{title} {name}", "node": "PE1", "exec": "local", "command": cmd, "raw": []}
    c["raw"] += [{"regex": r} for r in rx]
    c["raw"] += [{"not_regex": r} for r in nrx]
    c["points"] = pts
    return c


def dump(path, checks, total):
    body = yaml.safe_dump({"problem": PID, "total_points": total, "checks": checks}, allow_unicode=True, sort_keys=False, width=200)
    open(path, "w", encoding="utf-8").write("# 確認は poc/xr/gen_grading_xrt19.py で組んだ(中身を直したら組み直す)。道具= topologies/mig_probe.py。\n" + body)


def scaled(points, total=100):
    """points を合計 total の整数に割り振る(大きい余りから 1 ずつ足す)。"""
    s0 = sum(points)
    raw = [x * total / s0 for x in points]
    out = [int(x) for x in raw]
    order = sorted(range(len(raw)), key=lambda i: raw[i] - out[i], reverse=True)
    for i in order[: total - sum(out)]:
        out[i] += 1
    return out


final, fpts = [], []
for step, (key, title) in STEPS.items():
    rows = CHECKS[key]
    per = scaled([p[1] for _, p, *_ in rows])
    cs = [check(title, n, pt, cmd, rx, nrx) for (n, pts, cmd, rx, nrx), pt in zip(rows, per)]
    dump(f"{P}/grading.{step}.yml", cs, 100)
    for n, pts, cmd, rx, nrx in rows:
        final.append(check(title, n, pts[1], cmd, rx, nrx))
        fpts.append(pts[1])
for c, pt in zip(final, scaled(fpts)):
    c["points"] = pt
dump(f"{P}/grading.yml", final, 100)
print(PID, "steps", list(STEPS), "final checks", len(final), {s: sum(p[1] for _, p, *_ in CHECKS[k]) for s, (k, _) in STEPS.items()})
