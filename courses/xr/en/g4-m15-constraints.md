# M15 — Choosing the path: constraints, priority and reoptimization

This page gives CSPF its conditions: which hops a tunnel must take, how much bandwidth it needs, which links it must
stay off, and who gives way when there is not enough room.

It covers 3.2 of the blueprint, and Tasks M15-3 and M15-4 of lab XRT-18 use it. CSPF itself is on
[The TE foundation](g0-m15-igp-cspf.html), signalling is on [Building a tunnel](g2-m15-rsvp-tunnel.html), and protection
against failures is on [Fast Reroute](g6-m15-frr.html).

## 1. What it is good for

### 1.1 The problem: one shortest path, several different requests

The core of XRT-18 has six routers running IS-IS level 2. The top path, PE1 → P1 → P2 → PE2, has a metric of 30. The
bottom path, PE1 → P3 → P4 → PE2, has a metric of 60. The links P1–P3 and P2–P4 join the two. In this page's examples
every core link can reserve 100 Mbps; the lab's tasks use other values.

:::topo
nodes:
  CE1: {at: [0, 1], kind: host, label: "CE1"}
  PE1: {at: [1.8, 1], label: "PE1 (headend, XRv 9000)"}
  P1: {at: [3.8, 0], label: "P1 (XRd)"}
  P2: {at: [6, 0], label: "P2 (XRd)"}
  P3: {at: [3.8, 2], label: "P3 (IOS XE)"}
  P4: {at: [6, 2], label: "P4 (IOS XE)"}
  PE2: {at: [8, 1], label: "PE2 (XRd)"}
  CE2: {at: [9.8, 1], kind: host, label: "CE2"}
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
:::

With the IGP alone, traffic from PE1 to PE2 takes the top path, and the bottom path has nothing to do. The IGP has no way
of expressing any of the following.

- **A tunnel needs 95 Mbps.** P1→P2 already has 15 Mbps reserved, so 85 Mbps are left.
- **One link is to be kept clear.** P1→P2 is going into maintenance, but only some of the tunnels should leave it.
- **One tunnel matters more.** When room runs out, it should get in, and something else should give way.
- **The network changes.** The best path when a tunnel came up may not be the best path an hour later.

### 1.2 What came before: moving the IGP metric

Raising the IS-IS metric of P1→P2 does move traffic. It moves everything that crosses that link, for every destination,
on every router, and there is no way to say "only this customer". IS-IS also takes no interest in how much of a link is
in use. To SPF, a full link and an empty link with the same metric are the same link.

### 1.3 The answer: give the headend the conditions

A TE tunnel's headend computes the path itself, so the conditions can be set per tunnel.

- **Explicit paths and path options** (2.1): name the hops, and keep a fallback.
- **Bandwidth** (2.2): links without enough room are removed from the calculation.
- **Affinity** (2.3): links with a given color are avoided.
- **TE metric** (2.4): a second metric, read only by TE.
- **Setup and hold priority** (2.5): decide who gives way.
- **Reoptimization** (2.6): look for a better path later, and move to it with the old LSP still up.

There is one catch. The headend calculates from what the IGP has told it, and the IGP does not report every change in
bandwidth at once (2.7).

## 2. How it works

This page follows tunnels from PE1 to PE2: tunnel-te1 (10 Mbps), tunnel-te2 (95 Mbps) and tunnel-te3 (95 Mbps with a
higher priority). P3 also has a 5 Mbps tunnel to PE2 through P1 and P2, which is why P1→P2 starts with 15 Mbps reserved.

### 2.1 Explicit paths and the order of path options

A dynamic path option leaves the choice to CSPF. An **explicit path** lists the hops instead. `strict` means that the
listed hop must be directly connected to the hop before it. The path VIA-P3-P4 has three strict hops, each written as the
far-end address of a link: 10.0.15.5 (P3), 10.0.56.6 (P4) and 10.0.26.2 (PE2).

A tunnel can hold several path options. They are numbered, and the lower number is tried first. With option 5 (the
explicit path) and option 10 (dynamic), te1 uses the bottom path while it can, and falls back to a dynamic path when it
cannot.

A running LSP does not move just because a lower number was added. It waits for a reoptimization. Move it with
`mpls traffic-eng reoptimize <tunnel number>`, then check `In-use path-option` (section 3.3). This is after option 5 was
added to te1 and the reoptimization was run. te1 carries CE1's traffic through autoroute, and the labels now appear at P3
and P4.

```console
RP/0/RP0/CPU0:PE1#mpls traffic-eng reoptimize 1
CE1#traceroute 172.16.2.1 source 172.16.1.1 probe 1 timeout 2
Type escape sequence to abort.
Tracing the route to 172.16.2.1
VRF info: (vrf in name/id, vrf out name/id)
  1 172.16.1.254 5 msec
  2 10.0.15.5 [MPLS: Label 17 Exp 0] 4 msec
  3 10.0.56.6 [MPLS: Label 16 Exp 0] 3 msec
  4 10.0.26.2 3 msec
  5 172.16.2.1 5 msec
```

### 2.2 Bandwidth: a link without room is removed whole

CSPF first removes the links that fail a condition, then runs the shortest-path calculation on what is left. For
bandwidth, a link is removed when its unreserved bandwidth, at the tunnel's setup priority, is less than the tunnel asks
for. A tunnel is not split across two paths to make it fit.

P1→P2 has te1's 10 Mbps and P3's 5 Mbps on it.

```console
RP/0/RP0/CPU0:P1#show rsvp interface GigabitEthernet0/0/0/1
...
Interface                 MaxBW (bps)  MaxFlow (bps) Allocated (bps)      MaxSub (bps) 
------------------------- ------------ ------------- -------------------- -------------
GigabitEthernet0/0/0/1           100M           100M           15M ( 15%)            0 
```

A 95 Mbps te2 does not fit in the remaining 85 Mbps, so P1→P2 is gone from its calculation, and te2 settles on the bottom
path with a path weight of 60.

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 2 detail
...
    Admin:    up Oper:   up   Path:  valid   Signalling: connected
    path option 10,  type dynamic  (Basis for Setup, path weight 60)
      Accumulative metrics: TE 60 IGP 60 Delay 900000 
...
    Bandwidth:    95000 kbps (CT0) Priority:  7  7 Affinity: 0x0/0xffff
...
          Strict, 10.0.15.5
          Strict, 10.0.56.6
          Strict, 10.0.26.2
          Strict, 10.255.0.2
```

When nothing fits, the tunnel stays down. A 200 Mbps tunnel is larger than what any link here can reserve, so every link
is removed.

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

`Last PCALC Error` is the first line to read on a tunnel that is down. Here the reason reads `node unreachable`, and for
te2 above it read `bw`. Either way CSPF found no path. The tunnel is administratively up and goes nowhere.

### 2.3 Affinity: link colors and the mask

Each link carries a 32-bit attribute value, usually called its **color**, set with `attribute-flags` and advertised by
the IGP. A tunnel has an **affinity** value and a **mask**. For every bit that is 1 in the mask, the link's bit must equal
the tunnel's bit. Bits that are 0 in the mask are not looked at.

| Link color | Default tunnel `0x0/0xffff` | Tunnel `0x0/0x1` | Tunnel `0x0/0x10000` |
|---|---|---|---|
| none (`0x0`) | Usable | Usable | Usable |
| `0x1` | **Avoided** | **Avoided** | Usable |
| `0x10000` | Usable | Usable | **Avoided** |

The column for the default tunnel is the trap. The default is `0x0/0xffff`: the low 16 bits must all be 0. So a tunnel with no affinity
configured still avoids any link with a color in the low 16 bits. Painting a link for the sake of one tunnel moves the
others as well, and none of them were consulted.

A tunnel with the default affinity moved like this as the color on P1→P2 changed.

| Color on P1→P2 | `Accumulative metrics` | Path |
|---|---|---|
| none | `TE 30 IGP 30` | Top |
| `0x1` | `TE 60 IGP 60` | Bottom |
| removed | `TE 30 IGP 30` | Top |
| `0x10000` | `TE 30 IGP 30` | Top |

To keep other tunnels on the link, use a bit outside the default mask, and put that bit in the mask of only the tunnel
that should avoid it. With `0x10000` on P1→P2, a tunnel with `affinity 0x0 mask 0x10000` took the bottom path
(`TE 60 IGP 60`). The default tunnel in the table, under the same color, stayed on top.

A color belongs to **one direction** of a link. It is set on P1's interface, so it describes P1→P2 and nothing else.
PE2's te1, with the default affinity, still uses P2→P1 on its way back.

```console
RP/0/RP0/CPU0:PE1#show isis database verbose P1.00-00
...
  Metric: 10         IS-Extended P2.00
    Local Interface ID: 4, Remote Interface ID: 3
    Interface IP Address: 10.0.34.3
    Neighbor IP Address: 10.0.34.4
    Affinity: 0x00000001
...
RP/0/RP0/CPU0:PE1#show isis database verbose P2.00-00
...
  Metric: 10         IS-Extended P1.00
    Local Interface ID: 3, Remote Interface ID: 4
    Interface IP Address: 10.0.34.4
    Neighbor IP Address: 10.0.34.3
    Affinity: 0x00000000
...
RP/0/RP0/CPU0:PE2#show mpls traffic-eng tunnels 1 detail
...
      Accumulative metrics: TE 30 IGP 30 Delay 900000 
...
    Bandwidth:    10000 kbps (CT0) Priority:  7  7 Affinity: 0x0/0xffff
...
          Strict, 10.0.24.4
          Strict, 10.0.34.3
          Strict, 10.0.13.1
          Strict, 10.255.0.1
```

Adding an affinity to a tunnel that is already up does not move it. The LSP stays on the colored link until a
reoptimization, and only then goes around it.

### 2.4 TE metric and IGP metric

Each link has two metrics. The **TE metric** equals the IGP metric until `admin-weight` changes it, and only CSPF reads
it. CSPF uses the TE metric by default (`Metric Type: TE (global)`). `path-selection metric igp` makes one tunnel use the
IGP metric instead.

With `admin-weight 100` on P1→P2, the IS-IS metric stays 10 and the TE metric becomes 100.

```console
RP/0/RP0/CPU0:PE1#show isis database verbose P1.00-00
...
  Metric: 10         IS-Extended P2.00
...
    Admin. Weight: 100
```

| Path | TE metric | IGP metric |
|---|---|---|
| Top (PE1 → P1 → P2 → PE2) | 10 + 100 + 10 = 120 | 30 |
| Bottom (PE1 → P3 → P4 → PE2) | 60 | 60 |

By the TE metric CSPF now prefers the bottom path. `show mpls traffic-eng topology path destination <address> bandwidth
<kbps>` shows what it would choose at this moment. The IGP's own routes did not change: P3 still reaches P2 through P1,
with a metric of 20.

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
P3#show ip route 10.255.0.4
...
  Known via "isis", distance 115, metric 20, type level-2
  Redistributing via isis CORE
  * 10.0.35.3, from 10.255.0.4, 00:01:56 ago, via Ethernet0/1
      Route metric is 20, traffic share count is 1
```

With `path-selection metric igp`, the same tunnel takes the top path. The path weight is now the IGP's 30, and the TE
metric of 120 is carried along unused.

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 1 detail
...
    path option 10,  type dynamic  (Basis for Setup, path weight 30)
      Accumulative metrics: TE 120 IGP 30 Delay 900000 
...
    Metric Type: IGP (interface)
...
          Strict, 10.0.13.3
          Strict, 10.0.34.4
          Strict, 10.0.24.2
          Strict, 10.255.0.2
```

If a tunnel stays put after a metric change, compare it with what `show mpls traffic-eng topology path` says CSPF would
choose now.

### 2.5 Setup and hold priority, and preemption

A tunnel has two priorities from 0 to 7, and **0 is the highest**. The default is 7 7. The **setup priority** is used when
the LSP comes up and decides whom it can push out. The **hold priority** is how firmly it keeps its place afterwards. A new
LSP can preempt an existing one when its setup value is numerically lower than the other's hold value.

The IGP advertises eight values of unreserved bandwidth per link, one for each priority. A reservation lowers the values
from its own hold priority downwards. With only a 10 Mbps LSP held at 7 on P1→P2, only `[7]` drops, and a tunnel with a
setup priority of 3 reads `[3]`, where the link still looks empty.

```console
P3#show isis database verbose P1.00-00
...
      [0]:   100000 kbits/sec, [1]:   100000 kbits/sec
...
      [6]:   100000 kbits/sec, [7]:    90000 kbits/sec
```

Now add te3: 95 Mbps at priority 3 3, with te1 (10 Mbps) and P3's tunnel (5 Mbps) on the top path and te2 (95 Mbps) on the
bottom, all at 7 7. te3 takes the top path. te1 is preempted, and P3's tunnel stays: 95 + 5 is exactly 100 Mbps.

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 3 detail
...
    Admin:    up Oper:   up   Path:  valid   Signalling: connected
    path option 10,  type dynamic  (Basis for Setup, path weight 30)
      Accumulative metrics: TE 30 IGP 30 Delay 900000 
    Bandwidth:    95000 kbps (CT0) Priority:  3  3 Affinity: 0x0/0xffff
...
          Strict, 10.0.13.3
          Strict, 10.0.34.4
          Strict, 10.0.24.2
          Strict, 10.255.0.2
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 1 detail
...
    Admin:    up Oper: down   Path: not valid   Signalling: Down
    path option 10,  type dynamic 
    Last PCALC Error: Mon Nov 23 09:39:09 2026
      Info: No path to destination, 10.255.0.2 (bw)
...
      Info: [4] PathErr(2,5)-(Error: Admin (2), Suberror: flow preempted (5)) at 10.0.24.4
    Bandwidth:    10000 kbps (CT0) Priority:  7  7 Affinity: 0x0/0xffff
...
P3#show mpls traffic-eng tunnels Tunnel1 brief
...
P3_t1                            10.255.0.2       -         Et0/1     up/up      
```

Reading te1's lines: `[4]` is the LSP that received the error (Instance 4), `PathErr(2,5)` is error code 2, subcode 5,
`flow preempted`, and `at 10.0.24.4` is the node that reported it, P2's address towards PE2. The `(bw)` line is te1's own
attempt to come back: the top path is full, the bottom has 5 Mbps left, and te1 needs 10. Once te3 and te2 were removed,
te1 came back on the top path.

The setup value cannot be numerically lower than the hold value. Otherwise two LSPs with the same pair could each push the
other out. IOS XR refuses it at commit, and IOS XE refuses it on the line. Both call 3 "higher" than 5, since a lower
number is a higher priority.

```console
RP/0/RP0/CPU0:PE1(config-if)#priority 3 5
RP/0/RP0/CPU0:PE1(config-if)#commit
...
% Failed to commit one or more configuration items during a pseudo-atomic operation. All changes made have been reverted. Please issue 'show configuration failed [inheritance]' from this session to view the errors
RP/0/RP0/CPU0:PE1(config-if)#show configuration failed
...
interface tunnel-te7
 priority 3 5
!!% Invalid or corrupt data was supplied to TE: Setup priority may not be higher than hold priority
!
end
P3(config-if)#tunnel mpls traffic-eng priority 3 5
% Setup priority (3) may not be higher than hold priority (5)
```

### 2.6 Reoptimization and make-before-break

A tunnel whose path still works stays on it, even after a better one has appeared. **Reoptimization** is the headend
calculating again and moving if the result is better. It runs periodically (every 3600 seconds by default; 0 turns it
off) and on demand with `mpls traffic-eng reoptimize`, for all tunnels or for one.

The move is **make-before-break**: the headend signals the new LSP while the old one keeps its resources, and removes the
old LSP once the new one is up. So that the two do not count twice on a link they share, RSVP-TE reserves in the
**shared explicit** style, `SE` in the output. `DPort` is the tunnel ID and `Sport` the LSP ID.

```console
P3#show ip rsvp reservation
To              From            Pro DPort Sport Next Hop        I/F      Fi Serv BPS
10.255.0.2      10.255.0.1      0   1     3     10.0.56.6       Et0/2    SE LOAD 10M
10.255.0.2      10.255.0.5      0   1     1     10.0.35.3       Et0/1    SE LOAD 5M
```

The tunnel detail records why the last reoptimization happened.

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 1 detail
...
  Reopt Trigger: CLI request, Reopt Reason: better cumulative metric
```

### 2.7 When a bandwidth change is advertised

CSPF reads the bandwidth that the IGP has advertised, and a change in reservation is not advertised every time. It is
advertised when the share of the link in use crosses a **threshold**. The default thresholds are coarse at the low end and
fine near full.

```console
RP/0/RP0/CPU0:P1#show mpls traffic-eng link-management bandwidth-allocation interface GigabitEthernet0/0/0/1
...
      Up Thresholds       : 15 30 45 60 75 80 85 90 95 96 97 98 99 100 (default)
      Down Thresholds     : 100 99 98 97 96 95 90 85 80 75 60 45 30 15 (default)
```

There is also a periodic advertisement, every 180 seconds on IOS XR and every 60 seconds on this IOS XE.

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng link-management summary
...
      Flooding Status     : flooded
      Periodic Flooding   : enabled (every 180 seconds)
...
P3#show mpls traffic-eng link-management summary
...
    Periodic Flooding:    enabled (every 60 seconds, next in 6 seconds)
```

This is what P3 saw of `[7]` on P1→P2 as the reservation was raised step by step from 10%.

| Reservation | Crosses a threshold? | What P3 saw |
|---|---|---|
| 11% | No | Still 90000 after 39 seconds |
| 12% | No | Still 90000 after 40 seconds |
| 13% | No | 87000 after 22 seconds |
| 16% | Yes (15) | 84000 after 2 seconds |

The change to 13% arrived without crossing anything, and which advertisement carried it was not established. The firm
part is the contrast: a change that crosses a threshold arrives at once, and one that does not may take a while.

Until then the headend calculates with the old value. It can pick a path that no longer has the room, and the router on
the path, which knows its own reservations, can refuse it. The headend was not wrong, only out of date.

To advertise at once, IOS XR has the EXEC command `mpls traffic-eng link-management flood`, and the thresholds can be
changed with `flooding thresholds` under `mpls traffic-eng interface`.

## 3. Configuring it in IOS XR

### 3.1 The configuration

The configuration is eight blocks on two routers, and they act on one tunnel in this order. ③ and ⑤ on P1 put a color and
a TE metric on a link, ahead of time. On PE1, ① sets the order of the path options, ⑦ decides which bandwidth values are
read, ② and ④ remove links, and ⑥ chooses among what is left. ⑧ looks again later.

The figure follows tunnel-te3 as it is computed and set up, in the situation of section 2.5. The numbers match the notes
of the configuration examples below. Rest the pointer on a number in the figure (or tap it on a phone) to see that part
of the configuration.

:::walk
legend: "PE1 computes and sets up tunnel-te3 (95 Mbps, priority 3 3). The top path carries te1 (10 Mbps) and P3's tunnel (5 Mbps), and te2 (95 Mbps) is on the bottom path, all at 7 7. Blue numbers: the configuration blocks."
rows:
  - panel: P1
    sub: advertises its links (ahead of time)
    items:
      - ref: 3
        head: "**Link color** `attribute-flags 0x1`"
        say: ["For the P1→P2 direction only. Not set in this example"]
      - ref: 5
        head: "**TE metric** `admin-weight 100`"
        say: ["The IGP metric stays 10. Not set in this example"]
  - {wire: "[[IS-IS LSP  color  TE metric  unreserved per priority]] _into every router's TE topology"}
  - panel: PE1
    sub: the headend (CSPF)
    items:
      - ref: 1
        head: "**Path options in order** `path-option 10 dynamic`"
        say: ["te3 has one option. With several, the lower number goes first"]
      - ref: 7
        head: "**Which value to read** `priority 3 3`"
        say: ["Setup priority 3 reads the unreserved bandwidth at [3]"]
      - ref: 2
        head: "**Remove links without room** `signalled-bandwidth 95000`"
        match:
          - ["P1→P2  [3] = 100 Mbps", true, "stays: the others hold at 7"]
          - ["P3→P4  [3] = 100 Mbps", true, "stays"]
      - ref: 4
        head: "**Remove links by color** `affinity 0x0 mask 0x1`"
        say: ["te3 has the default 0x0/0xffff, and no link here has a color"]
      - ref: 6
        head: "**Compare what is left** `path-selection metric igp`"
        say: ["te3 keeps the default, the TE metric: top 30, bottom 60 → the top path"]
  - {wire: "[[Path  P1 P2 PE2  95 Mbps  setup 3  hold 3]] _along the top path"}
  - {node: P2, say: ["^te1 (hold 7) gives way to te3 (setup 3)", "~The error is reported from 10.0.24.4"]}
  - {wire: "[[PathErr(2,5)  flow preempted]] _back to te1's headend, PE1"}
  - panel: PE1
    sub: after the setup
    items:
      - say: ["+te3 is up on the top path, weight 30", "^te1 is down: (bw), no path has 10 Mbps left"]
      - ref: 8
        head: "**Look again later** `reoptimize 1800`"
        say: ["Calculates again each period. A new LSP comes up before the old one goes"]
  - aside: "Without ⑦ (te3 at the default 7 7)"
    say: ["~It reads [7]: 85 Mbps on P1→P2, 5 Mbps on P3→P4 → both removed, no path, and te1 stays"]
  - aside: "With ③ on P1→P2"
    say: ["~A tunnel with the default 0x0/0xffff removes P1→P2 as well, without having asked to"]
:::

PE1 gets the explicit path and the two path options, in order.

:::config fold PE1 — the explicit path first, a dynamic path as the fallback
explicit-path name VIA-P3-P4                                ## ① The list of hops
 index 10 next-address strict ipv4 unicast 10.0.15.5        ## ① P3's address on the link from PE1
 index 20 next-address strict ipv4 unicast 10.0.56.6        ## ① P4's address on the link from P3
 index 30 next-address strict ipv4 unicast 10.0.26.2        ## ① PE2's address on the link from P4
!
interface tunnel-te1
 path-option 5 explicit name VIA-P3-P4                      ## ① Tried first
 path-option 10 dynamic                                     ## ① Used when option 5 cannot be set up
!
:::

A tunnel that asks for bandwidth.

:::config fold PE1 — a tunnel that needs 95 Mbps
interface tunnel-te2
 ipv4 unnumbered Loopback0
 destination 10.255.0.2
 signalled-bandwidth 95000                                  ## ② In kbps. Links without this much are removed
 path-option 10 dynamic
!
:::

The color goes on the link, and the affinity on the tunnel. This first pair uses a bit inside the default mask, so tunnels
with the default affinity avoid the link too.

:::config fold P1 — a color on one direction of the link
mpls traffic-eng
 interface GigabitEthernet0/0/0/1                           ## P1's interface towards P2
  attribute-flags 0x1                                       ## ③ Describes P1→P2 only
 !
!
:::

:::config fold PE1 — a tunnel that avoids that color
interface tunnel-te1
 affinity 0x0 mask 0x1                                      ## ④ This bit must be 0 on the link
!
:::

With a bit outside the default mask, only the tunnel that names it avoids the link.

:::config fold P1 and PE1 — a color that only one tunnel avoids
mpls traffic-eng
 interface GigabitEthernet0/0/0/1
  attribute-flags 0x10000                                   ## Outside the default mask 0xffff
 !
!
interface tunnel-te1
 affinity 0x0 mask 0x10000                                  ## Only this tunnel looks at the bit
!
:::

The TE metric goes on the link, and the choice of metric on the tunnel.

:::config P1 — a TE metric that differs from the IGP metric
mpls traffic-eng
 interface GigabitEthernet0/0/0/1
  admin-weight 100                                          ## ⑤ TE metric of P1→P2. The IS-IS metric stays 10
 !
!
:::

:::config PE1 — this tunnel chooses by the IGP metric
interface tunnel-te1
 path-selection metric igp                                  ## ⑥ The default is the TE metric
!
:::

The priority, and the period of reoptimization.

:::config fold PE1 — a tunnel that can preempt others
interface tunnel-te3
 ipv4 unnumbered Loopback0
 destination 10.255.0.2
 signalled-bandwidth 95000
 priority 3 3                                               ## ⑦ Setup 3, hold 3. 0 is the highest
 path-option 10 dynamic
!
:::

:::config fold PE1 — look for better paths every 30 minutes
mpls traffic-eng
 reoptimize 1800                                            ## ⑧ In seconds. Default 3600; 0 turns it off
!
:::

:::drill xr-m15-5 xr-m15-6 xr-m15-7 xr-m15-13 xr-m15-14

### 3.2 The same in IOS XE

IOS XE puts most of this on the tunnel interface under `tunnel mpls traffic-eng`, and the link settings on the physical
interface under `mpls traffic-eng`. An explicit path is `ip explicit-path`, and a `next-address` without a keyword is
strict. This is P3 as a headend.

:::config P3 (IOS XE) — an explicit path, bandwidth and priority on a tunnel
ip explicit-path name VIA-P4 enable                         ## The list of hops
 next-address 10.0.56.6                                     ## P4's address on the link from P3
 next-address 10.0.26.2                                     ## PE2's address on the link from P4
!
interface Tunnel1
 ip unnumbered Loopback0
 tunnel mode mpls traffic-eng
 tunnel destination 10.255.0.2
 tunnel mpls traffic-eng bandwidth 5000                     ## In kbps
 tunnel mpls traffic-eng priority 5 3                       ## Setup 5, hold 3
 tunnel mpls traffic-eng path-option 5 explicit name VIA-P4 ## Tried first
 tunnel mpls traffic-eng path-option 10 dynamic             ## The fallback
!
:::

| What | IOS XR | IOS XE |
|---|---|---|
| Explicit path | `explicit-path name <name>`, then `index <n> next-address strict ipv4 unicast <address>` | `ip explicit-path name <name> enable`, then `next-address <address>` |
| Path option | `path-option 5 explicit name <name>` | `tunnel mpls traffic-eng path-option 5 explicit name <name>` |
| Bandwidth | `signalled-bandwidth 95000` | `tunnel mpls traffic-eng bandwidth 95000` |
| Link color | `attribute-flags 0x1` under `mpls traffic-eng interface` | `mpls traffic-eng attribute-flags 0x1` on the interface |
| Affinity | `affinity 0x0 mask 0x1` | `tunnel mpls traffic-eng affinity 0x0 mask 0x1` |
| TE metric | `admin-weight 100` under `mpls traffic-eng interface` | `mpls traffic-eng administrative-weight 100` on the interface |
| Choice of metric | `path-selection metric igp` | `tunnel mpls traffic-eng path-selection metric igp` |
| Priority | `priority 3 3` | `tunnel mpls traffic-eng priority 3 3` |
| Periodic reoptimization | `reoptimize 1800` under `mpls traffic-eng` | `mpls traffic-eng reoptimize timers frequency 1800` |
| Reoptimize now | `mpls traffic-eng reoptimize [<tunnel>]` | `mpls traffic-eng reoptimize` |

### 3.3 Reading the output

**`show mpls traffic-eng tunnels <n> detail`**: most of this page can be read from here (excerpt).

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 1 detail
...
    path option 10,  type dynamic  (Basis for Setup, path weight 30)
      Accumulative metrics: TE 30 IGP 30 Delay 900000 
...
    Bandwidth:    10000 kbps (CT0) Priority:  7  7 Affinity: 0x0/0xffff
    Metric Type: TE (global)
    Path Selection:
      Tiebreaker: Min-fill (default)
...
    Instance: 2, Signaling Area: IS-IS CORE level-2
    In-use path-option: 10
...
          Strict, 10.0.13.3
          Strict, 10.0.34.4
          Strict, 10.0.24.2
          Strict, 10.255.0.2
```

- `path weight`: the total of the metric the path was chosen by.
- `Accumulative metrics`: the path's total in both metrics, whichever was used to choose it.
- `Priority: 7 7`: setup, then hold.
- `Affinity: 0x0/0xffff`: affinity value / mask. This is the default.
- `Metric Type`: `TE (global)` or `IGP (interface)`.
- `In-use path-option`: the option the current LSP was set up from.
- `Strict, …`: the hops of the current LSP.

An error line outlives the error. This is te1 after it came back: it is up, and the preemption is still on display.

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 1 detail
...
    Admin:    up Oper:   up   Path:  valid   Signalling: connected
    path option 10,  type dynamic  (Basis for Setup, path weight 30)
      Accumulative metrics: TE 30 IGP 30 Delay 900000 
      Info: [4] PathErr(2,5)-(Error: Admin (2), Suberror: flow preempted (5)) at 10.0.24.4
```

| Command | What to look at |
|---|---|
| `show mpls traffic-eng tunnels <n> detail` | The state, `Last PCALC Error`, the constraints, the metrics, `In-use path-option`, the hops, `Reopt Reason` |
| `show mpls traffic-eng topology path destination <address> bandwidth <kbps>` | The path CSPF would choose now; without `affinity` it ignores colors (section 3.4) |
| `show isis database verbose <LSP>` | What is advertised per link: `Affinity`, `Admin. Weight`, unreserved bandwidth `[0]` to `[7]` |
| `show rsvp interface <interface>` | What is reserved on the link now (`Allocated`) |
| `show mpls traffic-eng link-management bandwidth-allocation interface <interface>` | The thresholds |
| `show ip rsvp reservation` (IOS XE) | The reservations through this router, with their style (`SE`) |

### 3.4 Pitfalls

- **The default mask**: a tunnel with no affinity has `0x0/0xffff` and avoids every color in the low 16 bits. To leave
  those tunnels alone, use a bit from `0x10000` up.
- **The query ignores colors**: given no `affinity`, `show mpls traffic-eng topology path` computes with `Affinity: 0x0/0x0`
  and keeps colored links in the path. Writing `affinity 0x0 mask 0xffff` also gives `0x0/0x0`. To see whether a tunnel with
  no affinity can use a link, bring up such a tunnel and read it.
- **A color has a direction**: `attribute-flags` on P1's interface describes P1→P2 only.
- **Removing an affinity**: `no affinity` alone gives `% Incomplete command.`, and the line stays. Write the values too
  (`no affinity 0x0 mask 0x1`).
- **Adding a path option and stopping there**: do not assume the running LSP has moved. Reoptimize, then read
  `In-use path-option`.
- **Setup below hold**: `priority 3 5` is refused on both IOS XR and IOS XE.
- **A preempted tunnel**: it stays down while no path has room, and its display gives `PathErr(2,5)`, then `(bw)`.
- **An old error line**: `PathErr` stays in the display after the tunnel has recovered. Read `Oper` first.
- **A stale bandwidth value**: a change that crosses no threshold may not have reached the headend yet.
- **The TE metric is not the IGP metric**: `admin-weight` moves tunnels and leaves IGP routes where they were.
- **Ties**: do not build on which of two equal paths CSPF takes.

Do Tasks M15-3 and M15-4 in lab **XRT-18**.

<p class="tolab"><a href="/_learn?id=XRT-18">Open lab XRT-18 in the workspace</a> — <a href="g5-m15-practice-3.html">Tasks M15-3 and M15-4</a></p>

:::note
The output and the behavior on this page were taken on a board with the same wiring, addresses and metrics as XRT-18
(IOS XRv 9000 26.1.1 on PE1; IOS XRd 26.1.1 on P1, P2 and PE2; IOS XE 17.15, IOL, on P3, P4, CE1 and CE2), with 100 Mbps
reservable on each core link.
Sources: MPLS Configuration Guide for Cisco ASR 9000 Series Routers, IOS XR 7.11.x and 26.x, "Implementing MPLS Traffic
Engineering" (make-before-break, flooding triggers, path option switchover). MPLS Command Reference for Cisco ASR 9000
Series Routers and for Cisco NCS 5500 Series (`affinity`, `attribute-flags`, `admin-weight`, `flooding thresholds`,
`link-management timers periodic-flooding`, `mpls traffic-eng link-management flood`, `mpls traffic-eng reoptimize`,
`reoptimize`, `priority`). Cisco IOS Multiprotocol Label Switching Command Reference (`tunnel mpls traffic-eng affinity`,
`path-option`, `path-selection metric`, `priority`, `mpls traffic-eng attribute-flags`, `administrative-weight`,
`reoptimize timers frequency`). MPLS Traffic Engineering Path Calculation and Setup Configuration Guide, IOS XE 16.12.
RFC 2205, RFC 3209 and RFC 5305. All checked in November 2026.
The following come from measurements: the paths and metrics of each tunnel; the preemption and its error lines; the
refusal of `priority 3 5` on both platforms; the color on one direction only; the default affinity's avoidance of `0x1`
and not of `0x10000`; the thresholds, the periodic intervals and the table in section 2.7.
Also measured (IOS XRd 26.1.1; the display is the same on IOS XRv 9000 26.1.1): `topology path` without `affinity` computed
with `0x0/0x0` and kept a link colored `0x1` in the path; with `affinity 0x0 mask 0xffff` it displayed `0x0/0x0` and returned
the same path; `mask 0x4ffff` and `mask 0x40000` worked as displayed.
Two events whose cause was not established: te2, created right after te1 had moved off the bottom path, first failed with
`No path to destination, 10.255.0.2 (bw)` and came up about a minute later; and a reoptimization run 10 seconds after the TE
metric changed did not move the tunnel once, while a run 12 seconds after, for that tunnel alone, did.
Also measured: with `0x10000` on P1→P2, an up tunnel given `affinity 0x0 mask 0x10000` stayed on that link for the 40
seconds it was watched, and moved at `mpls traffic-eng reoptimize`; a running LSP stayed on its path for 25 seconds after a lower path option was added and moved at the
reoptimization; an affinity is removed by writing its values; on IOS XE (P3), the whole example in section 3.2 came up on
option 5, and `administrative-weight` appeared in the LSP.
Not measured: the EXEC flood changing a value; changing the thresholds. In IOS XE, `affinity` and `attribute-flags` were not
run on this board, and `path-selection metric` and `reoptimize timers frequency` were accepted by the CLI but their effect
was not observed.
Where the documents and the device differ or are silent: the NCS 5500 command reference gives the default up thresholds
as 5, 30, 45, 60, 75, 80, 85, 90, 95, 97, 98, 99, 100, while IOS XRd 26.1.1 displays
15 30 45 60 75 80 85 90 95 96 97 98 99 100 as its default; section 2.7 shows the device's list. The order in which CSPF
breaks ties was not found in the documents.
:::
