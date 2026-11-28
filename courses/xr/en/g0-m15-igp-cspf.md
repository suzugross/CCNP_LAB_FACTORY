# M15 — The TE foundation: IGP extensions and CSPF

This page lays the ground for RSVP-TE. Before a tunnel can take a path other than the IGP's shortest one, every router
must know more about each link than its metric, and the router at the start of the tunnel must be able to compute a
path from that knowledge. The IGP carries the extra information, and CSPF does the computing.

It is part of 3.2 of the blueprint, and Task M15-1 of lab XRT-18 uses it. Signalling the path and steering traffic into
it are on [Building a tunnel](g2-m15-rsvp-tunnel.html). Explicit paths, affinity, priorities, reoptimization and the
timing of bandwidth advertisements are on [Choosing the path](g4-m15-constraints.html). Fast Reroute has
[its own page](g6-m15-frr.html).

## 1. What it is good for

### 1.1 The problem: several paths, and the IGP uses one

The provider core on XRT-18 has six routers. PE1 and PE2 are the edges, with the customers CE1 and CE2 behind them, and
P1 to P4 are the core. All six run IS-IS (instance CORE, level 2, wide metrics). The numbers on the links are the IS-IS
metrics.

:::topo
nodes:
  CE1: {at: [0, 1], kind: host, label: "CE1"}
  PE1: {at: [1.8, 1], label: "PE1"}
  P1: {at: [3.6, 0], label: "P1"}
  P2: {at: [5.6, 0], label: "P2"}
  P3: {at: [3.6, 2], label: "P3"}
  P4: {at: [5.6, 2], label: "P4"}
  PE2: {at: [7.4, 1], label: "PE2"}
  CE2: {at: [9.2, 1], kind: host, label: "CE2"}
links:
  - {a: CE1, b: PE1}
  - {a: PE1, b: P1, label: "10"}
  - {a: P1, b: P2, label: "10"}
  - {a: P2, b: PE2, label: "10"}
  - {a: PE1, b: P3, label: "20"}
  - {a: P3, b: P4, label: "20"}
  - {a: P4, b: PE2, label: "20"}
  - {a: P1, b: P3, label: "10"}
  - {a: P2, b: P4, label: "10"}
  - {a: PE2, b: CE2}
frames:
  - {label: "IS-IS CORE (level 2)", nodes: [PE1, P1, P2, P3, P4, PE2]}
:::

From PE1 to PE2, the top path (PE1, P1, P2, PE2) costs 30 and the bottom path (PE1, P3, P4, PE2) costs 60. The IGP keeps
only the shortest, so everything PE1 sends towards PE2 takes the top path.

```console
RP/0/RP0/CPU0:PE1#show route 172.16.2.0/24
...
Routing entry for 172.16.2.0/24
  Known via "isis CORE", distance 115, metric 30, type level-2
  Installed Nov 23 09:27:26.520 for 00:03:33
  Routing Descriptor Blocks
    10.0.13.3, from 10.255.0.2, via GigabitEthernet0/0/0/0
      Route metric is 30
  No advertising protos.
```

Now suppose PE1 has two flows for PE2, one of 10 Mbps and one of 95 Mbps, and each link may be given at most 100 Mbps.
Together they are 105 Mbps, which does not fit on one path, and a second path is sitting there with nothing on it. The
IGP sends both along the top. It knows each link's metric and nothing about how full the link is.

### 1.2 What came before: moving the IGP metric

The old tool is the metric. Raise P1→P2 from 10 to 100 and the top path costs 120. But a metric cannot say which flow it
means: it changes the shortest path of every destination that crossed that link, on every router. P1 itself now reaches
its directly connected neighbor P2 through P3 and P4, at a cost of 40.

On this board it also creates a tie: four different paths from PE1 to PE2 now cost 60. One changed number has produced
four answers, and there is still no way to say "the 95 Mbps flow goes here and the 10 Mbps flow goes there".

### 1.3 The answer: compute the path at the head end, per tunnel

MPLS TE lets the router at the start of a path (the **head end**) choose a path for each tunnel, under conditions such
as "needs 95 Mbps". It takes four parts.

- **Link information**: the IGP carries each link's bandwidth, TE metric and attributes to every router (sections 2.1
  to 2.4).
- **Path computation**: the head end runs CSPF over that information (sections 2.5 and 2.6).
- **Signalling**: RSVP sets up the chosen path hop by hop, with labels, and reserves the bandwidth
  ([next page](g2-m15-rsvp-tunnel.html)).
- **Steering**: traffic is sent into the tunnel (the same page).

This page covers the first two. Turning them on adds information to the IGP and moves no packets.

## 2. How it works

This section follows one link, in one direction: P1→P2, from P1's configuration to PE1's path computation.

### 2.1 What TE needs to know about a link

For a shortest path, a link is one number. For TE it takes more.

| Information | What the head end does with it |
|---|---|
| Maximum reservable bandwidth | Knows how much may be reserved on this link at all |
| Unreserved bandwidth, per priority | Knows how much is still free ([priorities](g4-m15-constraints.html)) |
| TE metric | Adds it up to compare paths |
| Attributes (affinity) | Includes or avoids links by their attributes ([affinity](g4-m15-constraints.html)) |
| Interface and neighbor addresses | Names each hop of the computed path |
| TE router ID | Has one stable address for each router |

All of this is per direction. P1→P2 and P2→P1 are two separate entries, each advertised by the router the direction
leaves from. A reservation from P1 to P2 takes nothing from P2 to P1.

### 2.2 IS-IS: sub-TLVs in TLV 22, and TLV 134

The original IS-IS neighbor entry, TLV 2, has a 6-bit metric (0 to 63) and a fixed layout with no room for anything else.
RFC 5305 adds **TLV 22** (extended IS reachability), with a 3-octet metric followed by space for **sub-TLVs**. This is
the *wide metric* that `metric-style wide` selects, and TE depends on it: the TE information has nowhere else to go.

This is P1's LSP as PE1 holds it, showing the entry for the link to P2 (excerpt).

```console
RP/0/RP0/CPU0:PE1#show isis database verbose P1.00-00
...
P1.00-00              0x00000008   0x0696        1132 /1200         0/0/0
  Area Address:   49.0001
  LSP MTU:        1492
  NLPID:          0xcc
  Router ID:      10.255.0.3
  IP Address:     10.255.0.3
  Hostname:       P1
...
  Metric: 10         IS-Extended P2.00
    Local Interface ID: 4, Remote Interface ID: 3
    Interface IP Address: 10.0.34.3
    Neighbor IP Address: 10.0.34.4
    Affinity: 0x00000000
    Physical BW: 1000000 kbits/sec, 125000000 bytes/sec
    Reservable Global pool BW: 100000 kbits/sec
    Global Pool BW Unreserved:
      [0]: 100000   kbits/sec          [1]: 100000   kbits/sec
      [2]: 100000   kbits/sec          [3]: 100000   kbits/sec
      [4]: 100000   kbits/sec          [5]: 100000   kbits/sec
      [6]: 100000   kbits/sec          [7]: 100000   kbits/sec
    Admin. Weight: 10
...
```

The lines correspond to the RFC like this.

| Line in the output | TLV or sub-TLV | Meaning |
|---|---|---|
| `Router ID:` | TLV 134 | The TE router ID |
| `Metric: 10  IS-Extended P2.00` | TLV 22 | The neighbor and the IGP metric; everything below is inside it |
| `Local Interface ID`, `Remote Interface ID` | sub-TLV 4 (RFC 5307) | Identifiers of the two ends of the link |
| `Affinity` | sub-TLV 3 | The link's attribute flags |
| `Interface IP Address` | sub-TLV 6 | This end's address |
| `Neighbor IP Address` | sub-TLV 8 | The far end's address |
| `Physical BW` | sub-TLV 9 | The link's maximum bandwidth |
| `Reservable Global pool BW` | sub-TLV 10 | The most that may be reserved |
| `Global Pool BW Unreserved` | sub-TLV 11 | What is still free, one value per priority 0 to 7 |
| `Admin. Weight` | sub-TLV 18 | The TE metric |

The bandwidth sub-TLVs travel in bytes per second; the display converts them to kbit/s, and `Physical BW` shows both. The
eight unreserved values are all 100000 here because nothing has been reserved yet.

The reservable value may be larger than the link. The RFC allows it, for oversubscription. On this board the IOS XE
routers report a physical bandwidth of 10 Mbps and offer 100 Mbps for reservation, because 100 Mbps is the number they
were given. CSPF reads the advertised figure. It has never met the interface.

### 2.3 OSPF: Type 10 opaque LSAs

OSPF carries the same information in a different container: a **Type 10 opaque LSA** (area scope) with Opaque Type 1
(RFC 3630). Each LSA holds one top-level TLV, either the router address (TLV 1) or one link (TLV 2), and the link's
details are sub-TLVs. The bandwidths are in bytes per second here too, so 12500000 below is 100 Mbps.

```console
RP/0/RP0/CPU0:PE1#show ospf database opaque-area adv-router 10.255.0.3
...
    Link connected to Point-to-Point network
      Link ID : 10.255.0.1
      (all bandwidths in bytes/sec)
      Interface Address : 10.0.13.3
      Neighbor Address : 10.0.13.1
      Admin Metric : 10
      Maximum bandwidth : 125000000
      Maximum reservable bandwidth global: 12500000
...
```

The TE topology and CSPF work the same way above either IGP. The OSPF TLV numbers are in the
[appendix](g8-m15-appendix.html); lab XRT-18 uses IS-IS.

### 2.4 The TE topology: eight links, sixteen entries

Each router collects the TE information from the LSPs into a table of its own, the **TE topology**. This is what CSPF
reads, and it is separate from the routing table. Here is PE1's own part of it (excerpt).

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng topology brief
...
My_System_id: 0100.0000.0001.00 (IS-IS CORE level-2)
...
IGP Id: 0100.0000.0001.00, MPLS TE Id: 10.255.0.1 Router Node  (IS-IS CORE level-2)
 Interface Addresses:  10.255.0.1

  Link[0]:Point-to-Point, Nbr IGP Id:0100.0000.0003.00, Nbr Node Id:3, gen:8
      Frag Id:0, Intf Address:10.0.13.1, Intf Id:6
      Nbr Intf Address:10.0.13.3, Nbr Intf Id:3
      TE Metric:10, IGP Metric:10
...
      Attribute Flags: 0x0
...
      Physical BW:1000000 (kbps), Max Reservable BW Global:100000 (kbps)
...
  Link[1]:Point-to-Point, Nbr IGP Id:0100.0000.0005.00, Nbr Node Id:5, gen:9
      Frag Id:0, Intf Address:10.0.15.1, Intf Id:7
      Nbr Intf Address:10.0.15.5, Nbr Intf Id:1
      TE Metric:20, IGP Metric:20
...
```

The board has eight links, and the topology has 16 `Link[…]` entries: PE1 and PE2 list two each, and P1 to P4 three each.
Each entry is one direction, as in section 2.1. Eight links, sixteen entries, and nobody has miscounted.

`TE Metric` and `IGP Metric` are equal because no TE metric has been set. Until one is, the TE metric is the IGP metric.

### 2.5 CSPF: remove what does not fit, then take the shortest

**CSPF** (constrained shortest path first) runs on the head end, for the head end's own tunnels. The routers further
along the path compute nothing: they are told the path. CSPF works in two steps.

1. **Prune**: for this tunnel, remove every link that fails a constraint, such as too little unreserved bandwidth at the
   tunnel's setup priority, or the wrong attributes.
2. **Shortest path**: run an ordinary SPF over what is left, adding up the TE metric.

The result is a list of hops, which is handed to RSVP. Take the flows of section 1.1. A 10 Mbps tunnel already runs along
the top path, so PE1→P1, P1→P2 and P2→PE2 each have at most 90 Mbps left, and a new tunnel asks for 95 Mbps.

:::topo
nodes:
  PE1: {at: [0, 1], label: "PE1"}
  P1: {at: [2.2, 0], label: "P1"}
  P2: {at: [4.6, 0], label: "P2"}
  P3: {at: [2.2, 2], label: "P3"}
  P4: {at: [4.6, 2], label: "P4"}
  PE2: {at: [6.8, 1], label: "PE2"}
links:
  - {a: PE1, b: P1, style: dashed, label: "removed\n≤ 90 left"}
  - {a: P1, b: P2, style: dashed, label: "removed\n≤ 90 left"}
  - {a: P2, b: PE2, style: dashed, label: "removed\n≤ 90 left"}
  - {a: PE1, b: P3, label: "20"}
  - {a: P3, b: P4, label: "20"}
  - {a: P4, b: PE2, label: "20"}
  - {a: P1, b: P3, label: "10"}
  - {a: P2, b: P4, label: "10"}
:::

With those three gone, the only way from PE1 to PE2 is PE1, P3, P4, PE2, with a weight of 60, and CSPF takes it. The IGP
would not have sent this traffic there.

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 2 detail
...
    Admin:    up Oper:   up   Path:  valid   Signalling: connected

    path option 10,  type dynamic  (Basis for Setup, path weight 60)
      Accumulative metrics: TE 60 IGP 60 Delay 900000
...
    Bandwidth:    95000 kbps (CT0) Priority:  7  7 Affinity: 0x0/0xffff
    Metric Type: TE (global)
...
          Strict, 10.0.15.5
          Strict, 10.0.56.6
          Strict, 10.0.26.2
          Strict, 10.255.0.2
```

Ask for something no link can give, and pruning removes every link. A 200 Mbps tunnel on this board, where each link
offers 100, leaves SPF with nothing to run on. PE2 has not gone anywhere; there is just no link left to reach it by.

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 9 detail
...
Name: tunnel-te9  Destination: 10.255.0.2  Ifhandle:0x2c
  Signalled-Name: PE1_t9
  Status:
    Admin:    up Oper: down   Path: not valid   Signalling: Down

    path option 10,  type dynamic
    Last PCALC Error: Mon Nov 23 09:38:24 2026
      Info: No path to destination, 10.255.0.2 (node unreachable)
```

When several paths have the same weight, a tiebreaker picks one. The tunnel's detail shows
`Tiebreaker: Min-fill (default)`. The Cisco documents checked for this unit do not spell out the order of the
comparisons, so this page does not state one.

### 2.6 The TE metric and the IGP metric

By default CSPF adds up the **TE metric**. It is a separate number from the IGP metric, carried in sub-TLV 18, and it can
be set per link with `admin-weight`. Setting it changes TE paths and leaves the IGP's routes alone, which is the reason
for having two numbers.

Give P1→P2 a TE metric of 100, and the IGP still sees 10. `show mpls traffic-eng topology path` asks what CSPF would
choose now, without building a tunnel. This is its answer for 10 Mbps to PE2.

```console
Path Setup to 10.255.0.2:
bw 10000 (CT0), min_bw 100000, metric: 60
Accumulated Metrics: TE: 60, IGP: 60, Delay: 900000
Accumulated Biased Metrics: TE: 60, IGP: 60, Delay: 900000
Node hop count 3
Hop0:10.0.15.5
Hop1:10.0.56.6
Hop2:10.0.26.2
Hop3:10.255.0.2
```

A tunnel can ask for the IGP metric instead, with `path-selection metric igp`. It then goes back to the top path. Its
`path weight` is 30, counted in the IGP metric, while the same path adds up to 120 in the TE metric.

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 1 detail
...
    path option 10,  type dynamic  (Basis for Setup, path weight 30)
      Accumulative metrics: TE 120 IGP 30 Delay 900000
...
    Metric Type: IGP (interface)
```

A tunnel that is already up does not move merely because a metric changed. It stayed on its old path with a weight of
120 while the command above was answering 60, until it was reoptimized ([Choosing the path](g4-m15-constraints.html)).

## 3. Configuring it in IOS XR

### 3.1 The IOS XR configuration

Each router gets four blocks, and they act on one link's information in this order: ① how much may be reserved, ② make
the interface a TE link, ③ have IS-IS carry the information, ④ name the router. PE1 then uses the result in CSPF.

The figure follows the entry for P1→P2 from P1 to PE1. The numbers match the notes of the configuration examples in this
section and the next. Rest the pointer on a number in the figure (or tap it on a phone) to see that part of the
configuration.

:::walk
legend: "How P1's settings become the entry for P1 → P2 at PE1, and how CSPF uses it for a 95 Mbps tunnel while a 10 Mbps tunnel is on the top path. Blue numbers: the configuration blocks."
rows:
  - panel: P1
    sub: advertises the direction P1 → P2
    items:
      - ref: 1
        head: "**How much may be reserved** `rsvp`"
        say: ["`bandwidth 100000` under the interface → sub-TLVs 10 and 11"]
      - ref: 2
        head: "**Make it a TE link** `mpls traffic-eng`"
        say: ["The interface listed here gets a TE metric and attributes → sub-TLVs 18 and 3"]
      - ref: 3
        head: "**Have IS-IS carry it** `mpls traffic-eng level-2-only`"
        say: ["The sub-TLVs go into TLV 22 of the level 2 LSP (wide metrics)"]
      - ref: 4
        head: "**Name the router** `mpls traffic-eng router-id Loopback0`"
        say: ["10.255.0.3 goes into TLV 134"]
  - wire:
      - "[[LSP P1.00-00]] _flooded to every router in level 2"
      - "[[TLV 134  10.255.0.3]] [[TLV 22  P2  TE 10  100M]]"
  - panel: PE1
    sub: the head end
    items:
      - say: ["~TE topology: 6 routers and 16 one-way links, this one among them"]
      - ref: 1
        head: "**CSPF, step 1: remove what does not fit** (95 Mbps asked)"
        match:
          - ["PE1→P1", false, "at most 90 left: removed"]
          - ["P1→P2", false, "at most 90 left: removed"]
          - ["P2→PE2", false, "at most 90 left: removed"]
          - ["PE1→P3, P3→P4, P4→PE2", true, "95 fits: stays"]
      - say: ["~CSPF, step 2: SPF over what is left, by TE metric", "~PE1 → P3 → P4 → PE2, weight 60"]
  - {wire: "[[10.0.15.5  10.0.56.6  10.0.26.2  10.255.0.2]] _the hops, handed to RSVP"}
  - aside: "Without ③ (IS-IS carries no TE information from P1)"
    say: ["~P1's links do not reach PE1's TE topology, and CSPF cannot use them"]
  - aside: "If the tunnel asks for more than ① allows (200 Mbps)"
    say: ["~Every link is removed → `No path to destination, 10.255.0.2 (node unreachable)`"]
:::

P1 has three core interfaces, so each list has three entries. The other IOS XR routers are the same with their own
interfaces. `rsvp` and `mpls traffic-eng` are separate blocks, and each needs the interface listed.

:::config fold P1 — three core links as TE links, 100 Mbps reservable on each
rsvp                                          ## ① How much may be reserved, per interface, in kbit/s
 interface GigabitEthernet0/0/0/0
  bandwidth 100000
 !
 interface GigabitEthernet0/0/0/1
  bandwidth 100000
 !
 interface GigabitEthernet0/0/0/2
  bandwidth 100000
 !
!
mpls traffic-eng                              ## ② The interfaces listed here become TE links
 interface GigabitEthernet0/0/0/0
 !
 interface GigabitEthernet0/0/0/1
 !
 interface GigabitEthernet0/0/0/2
 !
!
router isis CORE
 address-family ipv4 unicast
  metric-style wide                           ## ③ Use TLV 22 (already there on this board)
  mpls traffic-eng level-2-only               ## ③ Carry the TE information in the level 2 LSP
  mpls traffic-eng router-id Loopback0        ## ④ The TE router ID (TLV 134)
 !
!
:::

The TE metric and the metric type of section 2.6 are one line each. `admin-weight` goes on the interface the direction
leaves from, and `path-selection metric` goes on the tunnel.

:::config P1 and PE1 — a TE metric for one direction, and a tunnel that uses the IGP metric
mpls traffic-eng
 interface GigabitEthernet0/0/0/1
  admin-weight 100                            ## On P1: the TE metric of P1→P2. The IGP metric stays 10
 !
!
interface tunnel-te1
 path-selection metric igp                    ## On PE1: this tunnel adds up the IGP metric instead
!
:::

:::drill xr-m15-1 xr-m15-2 xr-m15-12

### 3.2 The IOS XE configuration

IOS XE puts more under the interface. `mpls traffic-eng tunnels` appears twice, once globally and once on each interface,
the RSVP bandwidth is an interface command, and the IS-IS commands sit directly under `router isis`.

:::config fold P3 — the same four blocks on IOS XE
mpls traffic-eng tunnels                      ## ② Enable TE on the router
!
interface Ethernet0/0
 mpls traffic-eng tunnels                     ## ② Make this interface a TE link
 ip rsvp bandwidth 100000                     ## ① How much may be reserved, in kbit/s
!
interface Ethernet0/1
 mpls traffic-eng tunnels                     ## ②
 ip rsvp bandwidth 100000                     ## ①
!
interface Ethernet0/2
 mpls traffic-eng tunnels                     ## ②
 ip rsvp bandwidth 100000                     ## ①
!
router isis CORE
 metric-style wide                            ## ③ Use TLV 22 (already there on this board)
 mpls traffic-eng router-id Loopback0         ## ④ The TE router ID (TLV 134)
 mpls traffic-eng level-2                     ## ③ Carry the TE information in the level 2 LSP
!
:::

| What | IOS XR | IOS XE |
|---|---|---|
| Reservable bandwidth | `rsvp` → `interface …` → `bandwidth 100000` | `ip rsvp bandwidth 100000` on the interface |
| TE on the link | `mpls traffic-eng` → `interface …` | `mpls traffic-eng tunnels` globally and on the interface |
| IS-IS carries TE | `mpls traffic-eng level-2-only` in the address family | `mpls traffic-eng level-2` under `router isis` |
| TE router ID | `mpls traffic-eng router-id Loopback0` in the address family | `mpls traffic-eng router-id Loopback0` under `router isis` |
| TE metric of a link | `admin-weight` under `mpls traffic-eng` → `interface …` | `mpls traffic-eng administrative-weight` on the interface |

### 3.3 Reading the output

**`show rsvp interface`**: what each interface may reserve (`MaxBW`) and what is reserved now (`Allocated`). On IOS XE
the command is `show ip rsvp interface`.

```console
RP/0/RP0/CPU0:PE1#show rsvp interface
...
Interface                 MaxBW (bps)  MaxFlow (bps) Allocated (bps)      MaxSub (bps)
------------------------- ------------ ------------- -------------------- -------------
GigabitEthernet0/0/0/0           100M           100M             0 (  0%)            0
GigabitEthernet0/0/0/1           100M           100M             0 (  0%)            0
P3#show ip rsvp interface
interface    rsvp       allocated  i/f max  flow max sub max  VRF
Et0/0        ena        0          100M     100M     0
Et0/1        ena        0          100M     100M     0
Et0/2        ena        0          100M     100M     0
```

**`show mpls traffic-eng link-management summary`**: whether this router is advertising its TE links. PE1 has two links,
both flooded, and two IGP neighbors.

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng link-management summary
...
  System Information::
      Links Count         : 2 (Maximum Links Supported 800)
      Flooding System     : enabled
      IGP Areas Count     : 1

  IGP Areas
  ----------

  IGP Area[1]:: IS-IS CORE level 2
      Flooding Protocol   : IS-IS
      Flooding Status     : flooded
      Periodic Flooding   : enabled (every 180 seconds)
      Flooded Links       : 2
      IGP System ID       : 0100.0000.0001
      MPLS TE Router ID   : 10.255.0.1
      IGP Neighbors       : 2
```

**`show mpls traffic-eng topology brief`**: the table CSPF reads. Count the routers (`MPLS TE Id`) and the `Link[…]`
entries, and read each link's metrics and bandwidths. This is one of P3's links, from PE1. `Physical BW` is 10 Mbps and
`Max Reservable BW Global` is 100 Mbps, as in section 2.2.

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng topology brief
...
IGP Id: 0100.0000.0005.00, MPLS TE Id: 10.255.0.5 Router Node  (IS-IS CORE level-2)
...
  Link[0]:Point-to-Point, Nbr IGP Id:0100.0000.0001.00, Nbr Node Id:1, gen:18
      Frag Id:0, Intf Address:10.0.15.5, Intf Id:0
      Nbr Intf Address:10.0.15.1, Nbr Intf Id:0
      TE Metric:20, IGP Metric:20
...
      Physical BW:10000 (kbps), Max Reservable BW Global:100000 (kbps)
```

| Command | What to look at |
|---|---|
| `show rsvp interface` (IOS XE: `show ip rsvp interface`) | `MaxBW`, `Allocated` |
| `show mpls traffic-eng link-management summary` | `Flooding Status`, `Flooded Links`, `MPLS TE Router ID` |
| `show mpls traffic-eng topology brief` | The six `MPLS TE Id` values, 16 `Link[…]` entries, `TE Metric`, `Max Reservable BW Global` |
| `show isis database verbose <LSP>` | `Router ID`, and the sub-TLV lines under each `IS-Extended` |
| `show mpls traffic-eng topology path destination <address> bandwidth <kbps>` | What CSPF would choose now: `metric`, and the `Hop` lines |

:::try
See the TE metric move a path without moving the IGP. Do it after Task M15-1, and put the metric back at the end.

1. On PE1, run `show mpls traffic-eng topology path destination 10.255.0.2 bandwidth 1000`, and note `metric` and the hops.
2. On P1, under `mpls traffic-eng`, `interface GigabitEthernet0/0/0/1`, configure `admin-weight 100` and commit.
3. After about 15 seconds, run the same command on PE1, and `show route 10.255.0.2/32` as well. The CSPF answer changes;
   the IGP route does not.
4. On P1, remove it with `no admin-weight` and commit.
:::

### 3.4 Pitfalls

- **Two blocks for one link (IOS XR)**: the bandwidth is under `rsvp` and the TE link is under `mpls traffic-eng`, and
  each lists its interfaces separately.
- **Narrow metrics**: TLV 2 has no place for sub-TLVs. TE needs `metric-style wide`, which this lab already has.
- **One end only**: each direction is advertised by the router it leaves from. Configure only P1, and the direction
  P2→P1 is missing from the TE topology.
- **Reservable is not capacity**: `Max Reservable BW Global` is the number you configured, and it can be larger than the
  speed of the link (P3's links show 10 Mbps physical and 100 Mbps reservable).
- **Units**: `bandwidth` and `ip rsvp bandwidth` are in kbit/s. The OSPF LSA display is in bytes per second.
- **Two metrics**: `admin-weight` moves TE paths only. If a tunnel's `path weight` looks wrong, check `Metric Type` and
  compare `TE Metric` with `IGP Metric`.
- **`Unsupported` on IOS XE**: in P3's `show isis database verbose`, each of P1's links ends with the line
  `Sub TLV code: 252 (Unsupported)`. The TE topology on P3 is complete all the same: six routers, 16 entries.
- **Computed is not signalled**: `show mpls traffic-eng topology path` is a question. A tunnel already up stays where it
  is until it is reoptimized.

Do Task M15-1 in lab **XRT-18**. As the lab starts, the core runs IS-IS only: no TE, no RSVP and no tunnels.

<p class="tolab"><a href="/_learn?id=XRT-18">Open lab XRT-18 in the workspace</a> — <a href="g1-m15-practice.html">Task M15-1</a></p>

:::note
The output on this page was taken on a board with the same routers, addresses and IS-IS metrics as XRT-18, with 100 Mbps
reservable on every link (IOS XRv 9000 26.1.1 on PE1; IOS XRd 26.1.1 on PE2, P1 and P2; IOS XE 17.15, IOL, on P3 and P4).
The OSPF output in section 2.3 is from the same board with OSPF in place of IS-IS, and shows the direction P1→PE1.
The 95 Mbps tunnel in section 2.5: a 10 Mbps tunnel was on the top path, and a 5 Mbps tunnel from P3 also crossed P1→P2
(15 Mbps allocated there). Configured just after the 10 Mbps tunnel had been moved back to the top path, it first reported
`No path to destination, 10.255.0.2 (bw)` and was up about a minute later; the cause of that delay was not determined.
The four-way tie and P1's cost of 40 in section 1.2 are arithmetic on the board's metrics; the IGP metric was not changed
on the device. The `Path Setup` output in section 2.6 was computed for 10 Mbps with the TE metric of P1→P2 at 100.
Sources: RFC 5305 (TLV 22, TLV 134, sub-TLVs 3, 6, 8, 9, 10, 11 and 18, their units, the fallback to the default metric,
reservable bandwidth above the link bandwidth for oversubscription); RFC 5307 (sub-TLV 4); RFC 3630 (Type 10, Opaque
Type 1, one top-level TLV per LSA, the Router Address and Link TLVs); the MPLS Configuration Guide for Cisco ASR 9000
Series Routers, IOS XR 24.x and 26.x, "Implementing MPLS Traffic Engineering" (path calculation at the head end from
flooded information, enabling TE on interfaces); the ASR 9000 MPLS Command Reference (the TE metric as the default path
selection metric); the MPLS Configuration Guide, Cisco IOS XE 17.x, "MPLS Traffic Engineering and Enhancements"
(`metric-style wide`, `mpls traffic-eng level-2`, `mpls traffic-eng router-id`, `mpls traffic-eng tunnels`,
`ip rsvp bandwidth`); the Cisco IOS MPLS Command Reference (`mpls traffic-eng administrative-weight`, which was also run on P3 and appeared in its LSP).
All checked in November 2026.
The following come from measurements: the IOS XR IS-IS commands as configured, the LSP contents on both platforms, the
16 entries of the TE topology, the pruned and unreachable cases, and a tunnel staying on its path until reoptimized.
Which output line corresponds to which TLV or sub-TLV was worked out by matching the RFC definitions with the field names
and values; the devices do not print the numbers.
Where the documents are silent: no Cisco document checked gives the order of CSPF's tie-breaking comparisons, and
`Tiebreaker: Min-fill (default)` is what the device displays. The content of the sub-TLV that IOS XE reports as
252 was not examined.
:::
