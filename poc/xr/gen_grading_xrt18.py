#!/usr/bin/env python3
"""XRT-18 の確認(grading.m15t<n>.yml と最終の grading.yml)を組む。確認の中身は CHECKS に 1 か所で持つ。
usage: python3 poc/xr/gen_grading_xrt18.py(リポの根で)。配点= (課題ごとの確認, 最終の確認)。最終が 0 の確認は最終に入れない。
正規表現の文言は実機の記録から採った(poc/xr/expXRT18-*.log・design §33)。"""
import re

import yaml

P = "problems/XRT-18"
PROBE = ".venv/bin/python topologies/te_probe.py XRT-18 run"
G = "GigabitEthernet0/0/0"
TOPO = "show mpls traffic-eng topology brief"
LSPDB = "show isis database verbose"


def t(n):
    return f"show mpls traffic-eng tunnels {n} detail"


FRR = "show mpls traffic-eng fast-reroute database"
TRACE = "traceroute 172.17.2.1 source 172.16.1.1 probe 1 timeout 1"


def probe(*steps, cleanup=()):
    return PROBE + "".join(f" --step '{s}'" for s in steps) + "".join(f" --cleanup '{s}'" for s in cleanup)


def show(node, cmd):
    return f"show:{node}:{cmd}"


def sec(node, cmd):
    """`== SHOW <node>: <cmd>` の出力の塊だけに当てる正規表現の頭(次の `== ` まで)。"""
    return rf"== SHOW {node}: {re.escape(cmd)}\n(?:(?!== )[\s\S])*?"


def head(n, dest):
    """ヘッドエンドの塊(同じ番号のテールの塊に当たらないよう、Name の行から)。"""
    return rf"Name: tunnel-te{n}\s+Destination: {re.escape(dest)}[\s\S]*?"


UP = r"Admin:\s+up Oper:\s+up"
TOPPATH = r"Strict, 10\.0\.13\.3\s+Strict, 10\.0\.34\.4\s+Strict, 10\.0\.24\.2\s+Strict, 10\.255\.0\.2"
LOWPATH = r"Strict, 10\.0\.15\.5\s+Strict, 10\.0\.56\.6\s+Strict, 10\.0\.26\.2\s+Strict, 10\.255\.0\.2"
PE2 = "10.255.0.2"

NEED30 = r"need:PE1|show running-config interface tunnel-te30|destination 10\.255\.0\.2"
# 故障の後に元へ戻す手。IGP が戻るのを待って再最適化し、課題で作ったトンネルが元の道に戻るまで待つ
# (★te40 と te50 は故障の間に押し合い、te50 は一度 down になる。戻りきる前に次の確認を押すと誤って落ちるため)
def back(n, path):
    cond = rf"if:PE1|show running-config interface tunnel-te{n}|destination 10\.255\.0\.2=>"
    return cond + rf"wait:PE1|show mpls traffic-eng tunnels {n} detail|Oper:\s+up[\s\S]*?Path Info:[\s\S]*?{path}|180"


RESTORE = ["sleep:30", "cfg:PE1:@mpls traffic-eng reoptimize", "sleep:20", "cfg:PE1:@mpls traffic-eng reoptimize",
           back(10, LOWPATH), back(40, TOPPATH), back(50, LOWPATH)]
RESTORE_T30 = RESTORE + [
    back(30, TOPPATH),
    r"wait:PE1|show mpls traffic-eng fast-reroute database|tt30\s+\S+\s+tt\d+:\S+\s+Ready|120",
    r"wait:P1|show mpls traffic-eng fast-reroute database|10\.255\.0\.1\s+30\s+\[\d+\]\s+\S+\s+\S+\s+tt\d+:\S+\s+Ready|120"]

CHECKS = {
 "m15t1": [
  dict(name="M15-1 All six core routers and all eight core links are in the TE topology (seen from PE1 and from P3)", pts=(50, 8),
       command=probe(show("PE1", TOPO), show("P3", TOPO)),
       raw=[*[{"regex": sec("PE1", TOPO) + rf"MPLS TE Id: 10\.255\.0\.{i} "} for i in range(1, 7)],
            {"regex": sec("PE1", TOPO) + r"(?:Link\[\d+\]:Point-to-Point[\s\S]*?){16}"},
            {"regex": sec("P3", TOPO) + r"(?:link\[\d+\]: Point-to-Point[\s\S]*?){16}"}]),
  dict(name="M15-1 Every core link advertises 200 Mbps of reservable bandwidth", pts=(30, 6),
       command=probe(show("P3", LSPDB)),
       raw=[{"regex": r"(?:Reservable Global Pool BW: 200000 kbits/sec[\s\S]*?){16}"},
            {"not_regex": r"Reservable Global Pool BW: (?!200000 )"}]),
  dict(name="M15-1 IS-IS is still up and CE1 still reaches CE2", pts=(20, 2),
       command=probe(show("P3", "show isis neighbors"), show("P4", "show isis neighbors"), show("P3", TOPO),
                     show("CE1", "ping 172.16.2.1 source 172.16.1.1 repeat 5 timeout 1")),
       raw=[{"regex": sec("P3", "show isis neighbors") + r"(?:\bUP\b[\s\S]*?){3}"},
            {"regex": sec("P4", "show isis neighbors") + r"(?:\bUP\b[\s\S]*?){3}"},
            {"regex": sec("P3", TOPO) + r"MPLS TE Id:10\.255\.0\.1 "},
            {"regex": r"Success rate is 100 percent"}]),
 ],
 "m15t2": [
  dict(name="M15-2 tunnel-te10 is up in both directions and reserves 20 Mbps", pts=(50, 10),
       command=probe(show("PE1", t(10)), show("PE2", t(10))),
       raw=[{"regex": sec("PE1", t(10)) + head(10, PE2) + UP + r"[\s\S]*?Bandwidth:\s+20000 kbps"},
            {"regex": sec("PE2", t(10)) + head(10, "10.255.0.1") + UP + r"[\s\S]*?Bandwidth:\s+20000 kbps"}]),
  dict(name="M15-2 Traffic between CE1 and CE2 uses the tunnels, and PE1 does not advertise the tunnel into IS-IS", pts=(50, 8),
       command=probe(show("PE1", "show route 172.16.2.0/24"), show("PE2", "show route 172.16.1.0/24"),
                     show("CE1", "traceroute 172.16.2.1 source 172.16.1.1 probe 1 timeout 1"),
                     show("CE2", "traceroute 172.16.1.1 source 172.16.2.1 probe 1 timeout 1"),
                     show("P3", f"{LSPDB} PE1.00-00")),
       raw=[{"regex": sec("PE1", "show route 172.16.2.0/24") + r"via tunnel-te10"},
            {"regex": sec("PE2", "show route 172.16.1.0/24") + r"via tunnel-te10"},
            {"regex": sec("CE1", "traceroute 172.16.2.1 source 172.16.1.1 probe 1 timeout 1") + r"MPLS: Label"},
            {"regex": sec("CE2", "traceroute 172.16.1.1 source 172.16.2.1 probe 1 timeout 1") + r"MPLS: Label"},
            {"regex": sec("P3", f"{LSPDB} PE1.00-00") + r"IS-Extended P1\.00"},
            {"not_regex": r"IS-Extended PE2\.00"}]),
 ],
 "m15t3": [
  dict(name="M15-3 tunnel-te10 on PE1 uses the explicit path through P3 and P4, with a dynamic path as the fallback", pts=(40, 8),
       command=probe(show("PE1", t(10))),
       raw=[{"regex": head(10, PE2) + UP + r"[\s\S]*?path option \d+,\s+type explicit \S+ \(Basis for Setup[\s\S]*?path option \d+,\s+type dynamic"},
            {"regex": head(10, PE2) + r"[\s\S]*?Path Info:[\s\S]*?" + LOWPATH}]),
  # 印の値は解く人が選ぶ(BL-293)。印とアフィニティの突き合わせは te_probe の affinity の手がビット演算で行う
  # (PE1 の TE トポロジで P1→P2 の Attribute Flags を読む)。アフィニティを渡さない topology path の問い合わせは色を見ない
  # (0x0/0x0)ので、「印を避けると指定していないトンネルが使える」の確かめには使えない(2026-11-28 実測)。
  dict(name="M15-3 tunnel-te20 avoids the marked link P1 to P2, and tunnels without the constraint can still use it", pts=(35, 6),
       command=probe(show("PE1", t(20)), "affinity:PE1|20|10.255.0.3|10.0.34.4"),
       raw=[{"regex": head(20, PE2) + UP + r"[\s\S]*?path option \d+,\s+type dynamic\s+\(Basis for Setup[\s\S]*?Bandwidth:\s+30000 kbps"},
            {"regex": head(20, PE2) + r"[\s\S]*?Path Info:[\s\S]*?Strict, 10\.255\.0\.2"},
            {"not_regex": sec("PE1", t(20)) + r"Strict, 10\.0\.34\.4"},
            {"regex": r"== AFFINITY link 10\.255\.0\.3->10\.0\.34\.4 flags 0x0*[1-9a-f]"},
            {"regex": r"== AFFINITY tunnel-te20 avoids the link: yes"},
            {"regex": r"== AFFINITY a tunnel with no affinity configured avoids the link: no"}]),
  dict(name="M15-3 When the link from P3 to P4 is down, tunnel-te10 comes up on the dynamic path and CE1 still reaches CE2", pts=(25, 0),
       command=probe(r"need:PE1|show running-config interface tunnel-te10|path-option \d+ explicit", "cfg:P3:interface Ethernet0/2;;shutdown",
                     r"wait:PE1|show mpls traffic-eng tunnels 10 detail|path option \d+,\s+type dynamic\s+\(Basis for Setup|90",
                     show("PE1", t(10)), show("CE1", "ping 172.16.2.1 source 172.16.1.1 repeat 5 timeout 1"),
                     cleanup=["cfg:P3:interface Ethernet0/2;;no shutdown"] + RESTORE +
                              [r"wait:PE1|show mpls traffic-eng tunnels 10 detail|type explicit \S+ \(Basis for Setup|120"]),
       raw=[{"regex": sec("PE1", t(10)) + head(10, PE2) + UP + r"[\s\S]*?path option \d+,\s+type dynamic\s+\(Basis for Setup"},
            {"regex": r"Success rate is 100 percent"}]),
 ],
 "m15t4": [
  dict(name="M15-4 tunnel-te40 (100 Mbps, priority 4/4) is up on the path through P1 and P2", pts=(45, 8),
       command=probe(show("PE1", t(40))),
       raw=[{"regex": head(40, PE2) + UP + r"[\s\S]*?Bandwidth:\s+100000 kbps \(CT0\) Priority:\s+4\s+4"},
            {"regex": head(40, PE2) + r"[\s\S]*?Path Info:[\s\S]*?" + TOPPATH}]),
  dict(name="M15-4 tunnel-te50 (120 Mbps, default priority) is up on the path through P3 and P4", pts=(35, 6),
       command=probe(show("PE1", t(50))),
       raw=[{"regex": head(50, PE2) + UP + r"[\s\S]*?Bandwidth:\s+120000 kbps \(CT0\) Priority:\s+7\s+7"},
            {"regex": head(50, PE2) + r"[\s\S]*?Path Info:[\s\S]*?" + LOWPATH}]),
  dict(name="M15-4 PE1 reoptimizes its tunnels every 300 seconds", pts=(20, 4),
       command=probe(show("PE1", "show running-config mpls traffic-eng"), show("PE1", t(40))),
       raw=[{"regex": r"reoptimize 300"}, {"regex": head(40, PE2) + UP}]),
 ],
 "m15t5": [
  dict(name="M15-5 tunnel-te30 is up on the path through P1 and P2, asks for node protection, and carries the traffic to 172.17.2.0/24", pts=(30, 8),
       command=probe(show("PE1", t(30)), show("PE1", "show route 172.17.2.0/24"),
                     show("CE1", "ping 172.17.2.1 source 172.16.1.1 repeat 5 timeout 1")),
       raw=[{"regex": head(30, PE2) + UP + r"[\s\S]*?Bandwidth:\s+30000 kbps[\s\S]*?Protection Desired: Node"},
            {"regex": head(30, PE2) + r"[\s\S]*?Path Info:[\s\S]*?" + TOPPATH},
            {"regex": sec("PE1", "show route 172.17.2.0/24") + r"via tunnel-te30"},
            {"regex": r"Success rate is 100 percent"}]),
  dict(name="M15-5 PE1 holds a next-next-hop backup and P1 a next-hop backup for tunnel-te30, both ready", pts=(20, 8),
       command=probe(show("PE1", FRR), show("PE1", "show mpls traffic-eng tunnels protection"), show("P1", FRR),
                     show("P1", "show mpls traffic-eng tunnels protection")),
       raw=[{"regex": sec("PE1", FRR) + rf"tt30\s+{re.escape('Gi0/0/0/0')}:\S+\s+tt\d+:\S+\s+Ready"},
            {"regex": sec("PE1", "show mpls traffic-eng tunnels protection") + r"PE1_t30 Tunnel Id: 30[\s\S]*?Backup tunnel-te\d+ to LSP nnhop"},
            {"regex": sec("P1", FRR) + r"10\.255\.0\.1\s+30\s+\[\d+\]\s+\S+\s+Gi0/0/0/1:\S+\s+tt\d+:\S+\s+Ready"},
            {"regex": sec("P1", "show mpls traffic-eng tunnels protection") + r"PE1_t30 Tunnel Id: 30[\s\S]*?Backup tunnel-te\d+ to LSP nhop"}]),
  dict(name="M15-5 When the link from P1 to P2 fails, P1 repairs locally: traffic crosses P3 with the backup label on top", pts=(25, 9),
       command=probe(NEED30, f"cfg:P1:interface {G}/1;;shutdown", show("P1", FRR), show("CE1", TRACE),
                     cleanup=[f"cfg:P1:interface {G}/1;;no shutdown"] + RESTORE_T30),
       raw=[{"regex": sec("P1", FRR) + r"10\.255\.0\.1\s+30\s+\[\d+\]\s+\S+\s+tt\d+:\S+\s+Active"},
            {"regex": sec("CE1", TRACE) + r"10\.0\.35\.5 \[MPLS: Labels \d+/\d+ "}]),
  dict(name="M15-5 When the link from PE1 to P1 fails, PE1 repairs locally around P1: traffic crosses P3 with the backup label on top", pts=(25, 9),
       command=probe(NEED30, f"cfg:PE1:interface {G}/0;;shutdown", show("PE1", FRR), show("CE1", TRACE),
                     cleanup=[f"cfg:PE1:interface {G}/0;;no shutdown"] + RESTORE_T30),
       raw=[{"regex": sec("PE1", FRR) + r"tt30\s+tt\d+:\S+\s+Active"},
            {"regex": sec("CE1", TRACE) + r"10\.0\.15\.5 \[MPLS: Labels \d+/\d+ "},
            {"not_regex": r"10\.0\.35\.3 "}]),  # 予備が P1 を通らない(NHOP の予備だと P3 → P1 と進む)
 ],
}

HEAD = {
 "m15t1": "M15-1: TE の土台。白紙= TE なし → 0 点(3 つ目も TE のトポロジを条件にした)。",
 "m15t2": "M15-2: トンネルと autoroute。白紙= トンネルなし → 0 点。",
 "m15t3": "M15-3: 明示経路と控えの動的経路・色で避ける。3 つ目は P3→P4 を落として戻す(1〜2 分)。",
 "m15t4": "M15-4: 優先度と定期の再最適化。白紙= なし → 0 点。",
 "m15t5": "M15-5: FRR。確認は P1→P2 と PE1→P1 を順に shutdown し、故障中の FRR の状態とラベルを見る(ms では採点しない・合わせて数分)。",
}


def checks(step, final):
    out = []
    for c in CHECKS[step]:
        pts = c["pts"][1 if final else 0]
        if pts == 0:
            continue
        out.append({"name": c["name"], "node": "PE1", "exec": "local", "command": c["command"], "raw": c["raw"], "points": pts})
    return out


def dump(path, head_line, data):
    with open(path, "w", encoding="utf-8") as f:
        f.write(head_line)
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False, width=200)


for step in CHECKS:
    cs = checks(step, False)
    assert sum(c["points"] for c in cs) == 100, step
    dump(f"{P}/grading.{step}.yml",
         f"# {HEAD[step]}\n# 確認は poc/xr/gen_grading_xrt18.py で組んだ(中身を直したら組み直す)。道具= topologies/te_probe.py。\n",
         {"problem": "XRT-18", "total_points": 100, "checks": cs})
allc = [c for step in CHECKS for c in checks(step, True)]
assert sum(c["points"] for c in allc) == 100, sum(c["points"] for c in allc)
dump(f"{P}/grading.yml", "# XRT-18 の最終の確認(M15-1〜M15-5)。poc/xr/gen_grading_xrt18.py で組んだ。\n",
     {"problem": "XRT-18", "total_points": 100, "checks": allc})
print("ok", len(allc), "checks")
